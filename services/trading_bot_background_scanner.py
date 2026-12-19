"""Bounded background opportunity scanner for active Nobitex paper sessions.

This module only runs Trademun's existing analysis engine and persists scan
observations. It never creates paper positions or invokes exchange order APIs.
"""
from __future__ import annotations

import hashlib
import json
import logging

import requests
from datetime import datetime, timezone
from typing import Any

from sqlmodel import Session, select

from api.config import settings
from api.models import TradingBotPaperEvent, TradingBotPaperSession, User
from services.nobitex_margin_market_catalog import fetch_public_margin_market_catalog
from services.trading_bot_opportunity_preferences import (
    OpportunityPreferencesError,
    available_nobitex_margin_symbols,
    default_opportunity_preferences,
    validate_opportunity_preferences,
)
from services.trading_bot_signal_provider import analyze_bot_symbol

logger = logging.getLogger(__name__)
MAX_SESSIONS_PER_CYCLE = 5
MAX_ANALYSIS_ATTEMPTS_PER_SESSION = 30
SESSION_LOOKBACK_LIMIT = 500


def _safe_config(raw: str) -> dict[str, Any] | None:
    try:
        value = json.loads(raw or "{}")
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _candidate_fingerprint(candidate: dict[str, Any]) -> str:
    # Include instrument and timeframe even if the analyzer fingerprint only
    # represents candle/indicator state; symbols must never dedupe each other.
    stable = {
        "ticker": candidate.get("ticker"),
        "market_symbol": candidate.get("market_symbol"),
        "timeframe": candidate.get("timeframe"),
        "direction": candidate.get("direction"),
        "analysis_fingerprint": candidate.get("analysis_fingerprint"),
        "price": candidate.get("price"),
        "stop_loss": candidate.get("stop_loss"),
        "take_profit": candidate.get("take_profit"),
    }
    raw = json.dumps(stable, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def process_background_opportunity_scans(
    db: Session,
    *,
    max_sessions: int = MAX_SESSIONS_PER_CYCLE,
    now: datetime | None = None,
) -> dict[str, int]:
    """Scan a bounded round-robin batch of explicitly enabled paper sessions."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        return {"sessions_seen": 0, "enabled": 0, "scanned": 0, "candidates": 0, "market_side_blocked": 0, "new_opportunities": 0, "errors": 1}
    current = current.astimezone(timezone.utc)
    stats = {
        "sessions_seen": 0,
        "enabled": 0,
        "scanned": 0,
        "candidates": 0,
        "market_side_blocked": 0,
        "new_opportunities": 0,
        "errors": 0,
    }

    rows = db.exec(
        select(TradingBotPaperSession)
        .join(User, User.id == TradingBotPaperSession.user_id)
        .where(
            TradingBotPaperSession.status == "active",
            TradingBotPaperSession.provider == "nobitex",
            User.is_active.is_(True),
        )
        .order_by(TradingBotPaperSession.updated_at.asc(), TradingBotPaperSession.id.asc())
        .limit(SESSION_LOOKBACK_LIMIT)
    ).all()
    eligible: list[tuple[TradingBotPaperSession, dict[str, Any], str]] = []
    rotated_sessions = 0
    for row in rows:
        stats["sessions_seen"] += 1
        config = _safe_config(row.config_json)
        if (
            config is None
            or config.get("opportunity_background_scan_enabled") is not True
            or config.get("mode") != "paper"
            or config.get("selected_account_mode", "paper") != "paper"
            or config.get("execution_authorized") is not False
        ):
            # Rotate inactive or malformed sessions so the bounded 500-row
            # lookback cannot permanently starve later opted-in users.
            row.updated_at = current
            db.add(row)
            rotated_sessions += 1
            continue
        last_scan = str(config.get("opportunity_background_last_scan_at") or "")
        eligible.append((row, config, last_scan))
    if rotated_sessions:
        db.commit()
    eligible.sort(key=lambda item: (item[2], item[0].id or 0))
    batch = eligible[: max(1, min(int(max_sessions), MAX_SESSIONS_PER_CYCLE))]
    stats["enabled"] = len(eligible)
    if not batch:
        return stats

    selected_profiles: dict[int, tuple[list[dict[str, Any]], list[str], str, str]] = {}

    for row, config, _last_scan in batch:
        try:
            with requests.Session() as public_session:
                catalog = fetch_public_margin_market_catalog(
                    session=public_session,
                    cache_key="public",
                )
            markets = available_nobitex_margin_symbols(catalog)
            market_by_symbol = {
                item["symbol"]: item for item in markets if isinstance(item, dict)
            }
        except Exception as exc:
            logger.warning(
                "[OpportunityScanner] market universe unavailable user=%s error=%s",
                row.user_id, type(exc).__name__,
            )
            stats["errors"] += 1
            config["opportunity_background_last_scan_at"] = current.isoformat()
            config["opportunity_background_last_scan_status"] = "market_unavailable"
            config["opportunity_background_last_error"] = "market_universe_unavailable"
            row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
            row.updated_at = current
            db.add(row)
            db.commit()
            continue

        try:
            saved = config.get("opportunity_preferences")
            preferences = (
                validate_opportunity_preferences(saved, available_symbols=markets, allow_legacy=True)
                if isinstance(saved, dict)
                else default_opportunity_preferences(markets)
            )
            selected = [
                market_by_symbol[symbol]
                for symbol in preferences["symbols"]
                if symbol in market_by_symbol
            ]
            if not selected:
                raise OpportunityPreferencesError("no_selected_active_markets")
            attempts = len(selected) * len(preferences["timeframes"])
            if attempts > MAX_ANALYSIS_ATTEMPTS_PER_SESSION:
                raise OpportunityPreferencesError("analysis_workload_limit_exceeded")
            selected_profiles[row.id] = (selected, list(preferences["timeframes"]), preferences["direction"], preferences.get("analysis_risk_profile", "aggressive"))
        except Exception as exc:
            stats["errors"] += 1
            _persist_scan_failure(db, row, config, current, str(exc)[:100])
    if not selected_profiles:
        return stats

    from services.trading_bot_signal_benchmark import load_opportunity_signal_report
    from services.trading_bot_opportunity_selector import rank_opportunity_candidates

    try:
        evidence, benchmark_source = load_opportunity_signal_report(
            db,
            remote_url=settings.TRADING_BOT_BENCHMARK_URL,
            api_key=settings.TRADING_BOT_BENCHMARK_API_KEY or settings.ADMIN_API_KEY,
        )
    except Exception as exc:
        logger.warning("[OpportunityScanner] benchmark unavailable error=%s", type(exc).__name__)
        evidence, benchmark_source = {}, "local_fallback"
    report_meta = evidence.get("meta", {}) if isinstance(evidence, dict) else {}
    historical_sample_size = int(report_meta.get("sample_size") or 0)
    historical_requested_sample_size = int(report_meta.get("requested_sample_size") or 500)

    for row, config, _last_scan in batch:
        if row.id not in selected_profiles:
            continue
        selected, timeframes, direction_filter, analysis_risk_profile = selected_profiles[row.id]
        from services.trading_bot_shared_analysis_cache import (
            get_or_compute_shared_analysis,
            shared_analysis_cache_key,
        )

        try:
            cache_key = shared_analysis_cache_key(
                provider="nobitex",
                market_type="futures",
                symbols=[market["symbol"] for market in selected],
                timeframes=timeframes,
                risk_profile=analysis_risk_profile,
                strategy="swing",
            )

            def compute_market_analysis() -> dict[str, Any]:
                found: list[dict[str, Any]] = []
                diagnostics: list[dict[str, Any]] = []
                errors: list[dict[str, str]] = []
                for market in selected:
                    ticker = market["ticker"]
                    symbol = market["symbol"]
                    try:
                        result = analyze_bot_symbol(
                            ticker,
                            timeframes=timeframes,
                            risk_profile=analysis_risk_profile,
                            strategy="swing",
                        )
                        for candidate in result.get("candidates", []):
                            if (
                                isinstance(candidate, dict)
                                and candidate.get("ticker") == ticker
                                and candidate.get("source") == "nobitex"
                                and candidate.get("market_type") == "futures"
                                and candidate.get("execution_authorized") is False
                            ):
                                # Discovery is analysis-only. Exchange-side availability
                                # is checked by the entry guard, not used to erase a
                                # valid Trademun signal from the scan result.
                                found.append({**candidate, "market_symbol": symbol})
                        for rejected in result.get("rejected", []):
                            if isinstance(rejected, dict) and rejected.get("timeframe") in timeframes:
                                diagnostics.append({
                                    "symbol": symbol,
                                    "timeframe": rejected.get("timeframe"),
                                    "reason": str(rejected.get("reason") or "analysis_rejected")[:80],
                                })
                    except Exception as exc:
                        logger.warning(
                            "[OpportunityScanner] analysis failed session=%s symbol=%s error=%s",
                            row.id, symbol, type(exc).__name__,
                        )
                        errors.append({"symbol": symbol, "reason": "analysis_unavailable"})
                        diagnostics.extend({
                            "symbol": symbol,
                            "timeframe": timeframe,
                            "reason": "analysis_unavailable",
                        } for timeframe in timeframes)
                return {
                    "candidates": found,
                    "analysis_diagnostics": diagnostics,
                    "analysis_errors": errors,
                }

            market_analysis, shared_analysis_cached = get_or_compute_shared_analysis(
                db,
                user_id=row.user_id,
                session_id=row.id,
                cache_key=cache_key,
                compute=compute_market_analysis,
                ttl_seconds=60,
            )
            market_by_symbol = {str(item.get("symbol") or "").upper(): item for item in selected}
            annotated_candidates: list[dict[str, Any]] = []
            for candidate in market_analysis["candidates"]:
                market_symbol = str(candidate.get("market_symbol") or "").upper()
                market_info = market_by_symbol.get(market_symbol)
                direction = str(candidate.get("direction") or "").lower()
                side_key = "buy_enabled" if direction == "long" else "sell_enabled" if direction == "short" else ""
                side_enabled = bool(market_info and side_key and market_info.get(side_key) is True)
                annotated_candidates.append({
                    **candidate,
                    "market_side_enabled": side_enabled,
                    "market_side_reason": None if side_enabled else "market_side_disabled",
                })
            candidates = [
                candidate for candidate in annotated_candidates
                if direction_filter == "both" or candidate.get("direction") == direction_filter
            ]
            diagnostics = market_analysis["analysis_diagnostics"]
            errors = market_analysis["analysis_errors"]

            ranked = rank_opportunity_candidates(candidates, evidence, min_group_samples=20)
            ranked_candidates = [
                item for item in ranked.get("ranked_candidates", [])
                if isinstance(item, dict)
            ]
            ranked_direction_counts = {
                "long": sum(1 for item in ranked_candidates if str(item.get("direction") or "").lower() == "long"),
                "short": sum(1 for item in ranked_candidates if str(item.get("direction") or "").lower() == "short"),
                "other": sum(1 for item in ranked_candidates if str(item.get("direction") or "").lower() not in {"long", "short"}),
            }
            market_side_blocked_candidates = [
                item for item in ranked_candidates
                if item.get("market_side_enabled") is False
            ]
            market_side_blocked_count = len(market_side_blocked_candidates)
            market_side_blocked_direction_counts = {
                "long": sum(1 for item in market_side_blocked_candidates if str(item.get("direction") or "").lower() == "long"),
                "short": sum(1 for item in market_side_blocked_candidates if str(item.get("direction") or "").lower() == "short"),
            }
            scan_payload = {
                "scan_cache_version": 9,
                "scan_source": "background",
                "provider": "nobitex",
                "market_type": "futures",
                "analysis_configuration": {
                    "provider": "nobitex",
                    "requested_source": "nobitex",
                    "market_type": "futures",
                    "risk_profile": analysis_risk_profile,
                    "risk_profile_scope": "analysis_engine",
                    "strategy": "swing",
                    "symbols": [market["symbol"] for market in selected],
                    "analyzer_timeframes": timeframes,
                    "direction_filter": direction_filter,
                    "selected_symbol_count": len(selected),
                    "selected_timeframe_count": len(timeframes),
                    "execution_mode": "paper_only",
                },
                "candidate_count": ranked["candidate_count"],
                "screenable_count": ranked["screenable_count"],
                "ranked_direction_counts": ranked_direction_counts,
                "market_side_blocked_count": market_side_blocked_count,
                "market_side_blocked_direction_counts": market_side_blocked_direction_counts,
                "blocked_count": ranked["blocked_count"],
                "analysis_attempt_count": 0 if shared_analysis_cached else len(selected) * len(timeframes),
                "shared_analysis_cached": shared_analysis_cached,
                "analysis_error_count": len(errors),
                "analysis_diagnostics": diagnostics,
                "analysis_errors": errors,
                "historical_benchmark_source": benchmark_source,
                "historical_sample_size": historical_sample_size,
                "historical_requested_sample_size": historical_requested_sample_size,
                "scan_at": current.isoformat(),
                "ranked_candidates": ranked["ranked_candidates"],
                "blocked_candidates": ranked["blocked_candidates"],
                "execution_authorized": False,
                "positions_created": 0,
                "exchange_orders_submitted": 0,
            }
            scan_key = f"opportunity-background-scan:{row.id}:{int(current.timestamp() * 1000000)}"
            db.add(TradingBotPaperEvent(
                user_id=row.user_id,
                session_id=row.id,
                event_type="opportunity_scan",
                event_key=scan_key[:180],
                payload_json=json.dumps(scan_payload, separators=(",", ":"), sort_keys=True),
                created_at=current,
            ))
            for candidate in ranked["ranked_candidates"]:
                if not isinstance(candidate, dict):
                    continue
                fingerprint = _candidate_fingerprint(candidate)
                detected_key = f"opportunity-detected:{row.id}:{hashlib.sha256(fingerprint.encode()).hexdigest()}"
                existing = db.exec(
                    select(TradingBotPaperEvent.id).where(
                        TradingBotPaperEvent.user_id == row.user_id,
                        TradingBotPaperEvent.event_key == detected_key,
                    ).limit(1)
                ).first()
                if existing is not None:
                    continue
                detected_payload = {
                    "fingerprint": fingerprint,
                    "candidate": candidate,
                    "first_detected_at": current.isoformat(),
                    "source": "background",
                    "execution_authorized": False,
                    "positions_created": 0,
                    "exchange_orders_submitted": 0,
                }
                db.add(TradingBotPaperEvent(
                    user_id=row.user_id,
                    session_id=row.id,
                    event_type="opportunity_detected",
                    event_key=detected_key[:180],
                    payload_json=json.dumps(detected_payload, separators=(",", ":"), sort_keys=True),
                    created_at=current,
                ))
                stats["new_opportunities"] += 1
            config["opportunity_background_last_scan_at"] = current.isoformat()
            config["opportunity_background_last_scan_status"] = "completed"
            row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
            row.updated_at = current
            db.add(row)
            db.commit()
            stats["scanned"] += 1
            stats["candidates"] += int(ranked["candidate_count"])
            stats["market_side_blocked"] += market_side_blocked_count
        except Exception as exc:
            db.rollback()
            stats["errors"] += 1
            logger.error(
                "[OpportunityScanner] session scan failed session=%s error=%s",
                row.id, type(exc).__name__, exc_info=True,
            )
            try:
                db.refresh(row)
                failed_config = _safe_config(row.config_json) or {}
                failed_config["opportunity_background_last_scan_at"] = current.isoformat()
                failed_config["opportunity_background_last_scan_status"] = "failed"
                failed_config["opportunity_background_last_error"] = type(exc).__name__
                row.config_json = json.dumps(failed_config, separators=(",", ":"), sort_keys=True)
                row.updated_at = current
                db.add(row)
                db.commit()
            except Exception:
                db.rollback()
    return stats


def _persist_scan_failure(
    db: Session,
    row: TradingBotPaperSession,
    config: dict[str, Any],
    current: datetime,
    reason: str,
) -> None:
    try:
        config["opportunity_background_last_scan_at"] = current.isoformat()
        config["opportunity_background_last_scan_status"] = "configuration_error"
        config["opportunity_background_last_error"] = reason[:100]
        row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
        row.updated_at = current
        db.add(row)
        db.commit()
        db.add(TradingBotPaperEvent(
            user_id=row.user_id,
            session_id=row.id,
            event_type="opportunity_scan_error",
            event_key=f"opportunity-scan-error:{row.id}:{int(current.timestamp() * 1000000)}"[:180],
            payload_json=json.dumps({
                "reason": reason[:100],
                "execution_authorized": False,
            }, separators=(",", ":"), sort_keys=True),
            created_at=current,
        ))
        db.commit()
    except Exception:
        db.rollback()
