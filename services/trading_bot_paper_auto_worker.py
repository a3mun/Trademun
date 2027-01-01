"""Opt-in automatic paper-entry worker.

The worker scans a bounded shared candidate set, then calls the same guarded
entry service used by the user-confirmed semi-automatic UI. It is paper-only.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlmodel import Session, select
from sqlalchemy.exc import IntegrityError

from api.config import settings
from api.models import TradingBotPaperEvent, TradingBotPaperPosition, TradingBotPaperSession, User
from services.trading_bot_paper_entry import (
    PaperEntryError,
    create_confirmed_paper_entry,
)
from services.trading_bot_opportunity_selector import rank_opportunity_candidates
from services.trading_bot_signal_benchmark import load_opportunity_signal_report
from services.trading_bot_signal_provider import analyze_bot_symbol
from services.subscription_service import get_current_bot_subscription
from services.trading_bot_opportunity_preferences import (
    DEFAULT_SYMBOLS,
    MAX_SELECTED_SYMBOLS,
    MAX_SELECTED_TIMEFRAMES,
    ALLOWED_TIMEFRAMES,
    RETIRED_SYMBOLS,
)
from core.nobitex_fetcher import get_nobitex_symbols_map

logger = logging.getLogger(__name__)

_DEFAULT_TIMEFRAMES = ("۱۵ دقیقه", "۱ ساعت")
_MAX_ANALYSIS_ATTEMPTS_PER_CYCLE = 60


def _candidate_cache_for_profiles(
    profiles: set[str],
    symbols_by_profile: dict[str, set[str]] | None = None,
    timeframes_by_profile: dict[str, set[str]] | None = None,
    errors_by_profile: dict[str, list[dict[str, str]]] | None = None,
    diagnostics_by_profile: dict[str, dict[str, Any]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Analyze selected Nobitex symbols and retain bounded rejection diagnostics."""
    symbol_map = {
        str(market).upper(): str(ticker).upper()
        for ticker, market in get_nobitex_symbols_map().items()
        if isinstance(ticker, str) and isinstance(market, str)
        and market.upper().endswith("USDT") and market.upper() not in RETIRED_SYMBOLS
    }
    cache: dict[str, list[dict[str, Any]]] = {}
    for profile in sorted(profiles):
        candidates: list[dict[str, Any]] = []
        selected_symbols = (symbols_by_profile or {}).get(profile) or set(DEFAULT_SYMBOLS)
        selected_timeframes = (timeframes_by_profile or {}).get(profile) or set(_DEFAULT_TIMEFRAMES)
        diagnostics: dict[str, Any] = {
            "requested_symbol_count": len(selected_symbols),
            "mapped_symbol_count": 0,
            "analysis_attempt_count": 0,
            "timeframe_attempt_count": 0,
            "unmapped_symbol_count": 0,
            "unmapped_symbols": [],
            "engine_candidate_count": 0,
            "accepted_candidate_count": 0,
            "analysis_exception_count": 0,
            "rejected_by_reason": {},
            "rejected_preview": [],
        }
        for market_symbol in sorted(selected_symbols):
            ticker = symbol_map.get(str(market_symbol).upper())
            if not ticker:
                diagnostics["unmapped_symbol_count"] += 1
                if len(diagnostics["unmapped_symbols"]) < 5:
                    diagnostics["unmapped_symbols"].append(str(market_symbol)[:24])
                continue
            diagnostics["mapped_symbol_count"] += 1
            diagnostics["analysis_attempt_count"] += 1
            diagnostics["timeframe_attempt_count"] += len(selected_timeframes)
            try:
                result = analyze_bot_symbol(
                    ticker,
                    timeframes=sorted(selected_timeframes),
                    # Analysis profile is selected independently from execution risk.
                    risk_profile=profile,
                    strategy="swing",
                )
                if not isinstance(result, dict):
                    diagnostics["analysis_exception_count"] += 1
                    continue
                rejected = result.get("rejected", [])
                if isinstance(rejected, list):
                    for item in rejected:
                        if not isinstance(item, dict):
                            continue
                        reason = str(item.get("reason") or "unspecified_rejection")[:80]
                        counts = diagnostics["rejected_by_reason"]
                        counts[reason] = counts.get(reason, 0) + 1
                        if len(diagnostics["rejected_preview"]) < 10:
                            diagnostics["rejected_preview"].append({
                                "symbol": str(market_symbol)[:24],
                                "timeframe": str(item.get("timeframe") or "")[:24],
                                "reason": reason,
                            })
                rows = result.get("candidates", [])
                if not isinstance(rows, list):
                    continue
                diagnostics["engine_candidate_count"] += len(rows)
                for row in rows:
                    if (
                        isinstance(row, dict)
                        and row.get("ticker") == ticker
                        and row.get("source") == "nobitex"
                        and row.get("market_type") == "futures"
                        and row.get("execution_authorized") is False
                        and str(row.get("timeframe") or "") in selected_timeframes
                        and row.get("risk_profile") == profile
                        and row.get("strategy") == "swing"
                        and row.get("direction") in {"long", "short"}
                    ):
                        candidates.append({**row, "market_symbol": market_symbol})
            except Exception as exc:
                diagnostics["analysis_exception_count"] += 1
                logger.warning(
                    "[PaperAutoEntry] analysis unavailable symbol=%s profile=%s error=%s",
                    market_symbol, profile, type(exc).__name__,
                )
                if errors_by_profile is not None:
                    errors_by_profile.setdefault(profile, []).append({
                        "symbol": market_symbol,
                        "reason": "analysis_unavailable",
                    })
        diagnostics["accepted_candidate_count"] = len(candidates)
        if diagnostics_by_profile is not None:
            diagnostics_by_profile[profile] = diagnostics
        cache[profile] = candidates
    return cache


def process_paper_auto_entries(
    db: Session,
    *,
    max_sessions: int = 20,
    session_ids: set[int] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Attempt at most one top-ranked candidate per explicitly enabled user session."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        return {"sessions_seen": 0, "enabled": 0, "created": 0, "duplicates": 0, "blocked": 0, "errors": 1}
    current = current.astimezone(timezone.utc)
    if session_ids is not None and (
        not session_ids
        or any(not isinstance(value, int) or isinstance(value, bool) or value <= 0 for value in session_ids)
    ):
        raise ValueError("invalid_auto_entry_session_scope")
    stats: dict[str, Any] = {
        "sessions_seen": 0, "enabled": 0, "created": 0,
        "duplicates": 0, "blocked": 0, "errors": 0, "deferred": 0,
    }

    sessions = db.exec(
        select(TradingBotPaperSession)
        .join(User, User.id == TradingBotPaperSession.user_id)
        .where(
            TradingBotPaperSession.status == "active",
            TradingBotPaperSession.provider == "nobitex",
            User.is_active.is_(True),
            *(
                [TradingBotPaperSession.id.in_(sorted(session_ids))]
                if session_ids is not None else []
            ),
        )
        .order_by(
            TradingBotPaperSession.updated_at.asc(),
            TradingBotPaperSession.id.asc(),
        )
        .limit(500)
    ).all()
    enabled_sessions: list[tuple[TradingBotPaperSession, dict[str, Any], str, str]] = []
    rotated_sessions = 0
    for row in sessions:
        stats["sessions_seen"] += 1
        try:
            config = json.loads(row.config_json or "{}")
            user = db.get(User, row.user_id)
            if user is None or not user.is_active:
                stats["blocked"] += 1
                row.updated_at = current
                db.add(row)
                rotated_sessions += 1
                continue
            auto_entry_enabled = (
                isinstance(config, dict)
                and row.status == "active"
                and config.get("selected_account_mode", "paper") == "paper"
                and config.get("paper_auto_entry_enabled") is not False
            )
            if (
                auto_entry_enabled
                and not user.is_admin
                and get_current_bot_subscription(db, user.id, current) is None
            ):
                config["paper_auto_entry_enabled"] = False
                config["paper_auto_entry_disabled_reason"] = "bot_subscription_inactive"
                row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
                db.add(TradingBotPaperEvent(
                    user_id=row.user_id,
                    session_id=row.id,
                    position_id=None,
                    event_key=f"paper-auto-entry-entitlement:{row.id}:{int(current.timestamp())}",
                    event_type="paper_auto_entry_disabled",
                    payload_json=json.dumps({
                        "reason": "bot_subscription_inactive",
                        "execution_authorized": False,
                    }, separators=(",", ":"), sort_keys=True),
                    created_at=current,
                ))
                try:
                    db.commit()
                except IntegrityError:
                    db.rollback()
                stats["blocked"] += 1
                row.updated_at = current
                db.add(row)
                rotated_sessions += 1
                continue
            if not auto_entry_enabled:
                # Rotate disabled sessions too, otherwise the first 500 rows
                # can permanently hide eligible sessions with higher IDs.
                row.updated_at = current
                db.add(row)
                rotated_sessions += 1
                continue
            risk = config.get("risk_settings")
            costs = config.get("paper_execution_costs")
            if (
                config.get("mode") != "paper"
                or config.get("execution_authorized") is not False
                or not isinstance(risk, dict)
                or not isinstance(costs, dict)
                or costs.get("cost_source") != "user_estimate"
                or costs.get("user_confirmed") is not True
                or config.get("paper_kill_switch_active") is True
            ):
                stats["blocked"] += 1
                # Rotate invalid/disabled configurations too; otherwise a
                # bounded first-500 scan can starve valid sessions forever.
                row.updated_at = current
                db.add(row)
                rotated_sessions += 1
                continue
            execution_risk_profile = str(risk.get("risk_profile") or "conservative").lower()
            preferences = config.get("opportunity_preferences")
            legacy_default_timeframes = ["۳۰ دقیقه", "۱ ساعت", "روزانه"]
            if isinstance(preferences, dict) and preferences.get("timeframes") == legacy_default_timeframes:
                preferences = {**preferences, "timeframes": list(_DEFAULT_TIMEFRAMES)}
                config["opportunity_preferences"] = preferences
                row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
                row.updated_at = current
                db.add(row)
                db.commit()
                logger.info(
                    "[PaperAutoEntry] Migrated legacy scanner timeframes (session_id=%s)",
                    row.id,
                )
            # Analysis profile is selected in opportunity preferences;
            # execution risk remains separate in risk_settings.
            analysis_profile = str(
                preferences.get("analysis_risk_profile", "aggressive")
                if isinstance(preferences, dict) else "aggressive"
            ).strip().lower()
            if (
                execution_risk_profile not in {"conservative", "aggressive", "high_leverage"}
                or analysis_profile not in {"conservative", "aggressive"}
                or not isinstance(preferences, dict)
                or not isinstance(preferences.get("symbols"), list)
                or not preferences.get("symbols")
                or not isinstance(preferences.get("timeframes"), list)
                or not preferences.get("timeframes")
                or preferences.get("direction", "both") not in {"long", "short", "both"}
            ):
                stats["blocked"] += 1
                row.updated_at = current
                db.add(row)
                rotated_sessions += 1
                continue
            selected_symbols = {str(value).upper() for value in preferences["symbols"] if isinstance(value, str)}
            selected_timeframes = {str(value) for value in preferences["timeframes"] if isinstance(value, str)}
            if (
                not 1 <= len(selected_symbols) <= MAX_SELECTED_SYMBOLS
                or not 1 <= len(selected_timeframes) <= MAX_SELECTED_TIMEFRAMES
                or any(timeframe not in ALLOWED_TIMEFRAMES for timeframe in selected_timeframes)
                or len(selected_symbols) != len(preferences["symbols"])
                or len(selected_timeframes) != len(preferences["timeframes"])
            ):
                stats["blocked"] += 1
                row.updated_at = current
                db.add(row)
                rotated_sessions += 1
                continue
            last_scan = str(config.get("paper_auto_entry_last_scan_at") or "")
            enabled_sessions.append((row, config, analysis_profile, last_scan))
            stats["enabled"] += 1
        except (TypeError, ValueError, json.JSONDecodeError):
            stats["blocked"] += 1
            row.updated_at = current
            db.add(row)
            rotated_sessions += 1

    if rotated_sessions:
        # Persist the scan rotation in one transaction, not one commit per
        # disabled session (which could cause hundreds of writes per cycle).
        db.commit()

    # Persistent round-robin ordering prevents the oldest user IDs from
    # monopolizing the bounded worker batch.
    enabled_sessions.sort(key=lambda item: (
        item[3],
        item[0].updated_at.isoformat() if item[0].updated_at else "",
        item[0].id or 0,
    ))
    session_limit = max(1, min(int(max_sessions), 50))
    selected_sessions: list[tuple[TradingBotPaperSession, dict[str, Any], str, str]] = []
    profiles = set()
    symbols_by_profile: dict[str, set[str]] = {}
    timeframes_by_profile: dict[str, set[str]] = {}
    deferred_sessions = 0
    for item in enabled_sessions:
        row, config, profile, _last_scan = item
        preferences = config.get("opportunity_preferences") or {}
        session_symbols = {str(value).upper() for value in preferences.get("symbols", [])}
        session_timeframes = set(preferences.get("timeframes", []))
        next_symbols = symbols_by_profile.get(profile, set()) | session_symbols
        next_timeframes = timeframes_by_profile.get(profile, set()) | session_timeframes
        projected_attempts = sum(
            len(next_symbols if key == profile else values)
            * len(next_timeframes if key == profile else timeframes_by_profile.get(key, set()))
            for key, values in {**symbols_by_profile, profile: next_symbols}.items()
        )
        if len(selected_sessions) >= session_limit or projected_attempts > _MAX_ANALYSIS_ATTEMPTS_PER_CYCLE:
            # Rotate the DB batch cursor, but keep the actual scan watermark
            # unchanged so this user is prioritized in a later analysis cycle.
            row.updated_at = current
            db.add(row)
            deferred_sessions += 1
            continue
        selected_sessions.append(item)
        profiles.add(profile)
        symbols_by_profile[profile] = next_symbols
        timeframes_by_profile[profile] = next_timeframes
    if deferred_sessions:
        stats["deferred"] = deferred_sessions
        db.commit()
    enabled_sessions = selected_sessions

    if not enabled_sessions:
        return stats

    from services.trading_bot_shared_analysis_cache import (
        get_or_compute_shared_analysis,
        shared_analysis_cache_key,
    )
    candidates_by_profile: dict[str, list[dict[str, Any]]] = {}
    analysis_errors_by_profile: dict[str, list[dict[str, str]]] = {}
    analysis_diagnostics_by_profile: dict[str, dict[str, Any]] = {}
    for profile in sorted(profiles):
        owner_session = next(
            (item[0] for item in enabled_sessions if item[2] == profile),
            None,
        )
        if owner_session is None:
            continue
        selected_symbols = symbols_by_profile.get(profile, set())
        selected_timeframes = timeframes_by_profile.get(profile, set())
        cache_key = shared_analysis_cache_key(
            provider="nobitex",
            market_type="futures",
            symbols=sorted(selected_symbols),
            timeframes=sorted(selected_timeframes),
            risk_profile=profile,
            strategy="swing",
        )
        def compute_profile_analysis(
            profile: str = profile,
            selected_symbols: set[str] = selected_symbols,
            selected_timeframes: set[str] = selected_timeframes,
        ) -> dict[str, Any]:
            errors: dict[str, list[dict[str, str]]] = {}
            diagnostics: dict[str, dict[str, Any]] = {}
            candidates = _candidate_cache_for_profiles(
                {profile},
                {profile: selected_symbols},
                {profile: selected_timeframes},
                errors,
                diagnostics,
            )
            return {
                "candidates": candidates.get(profile, []),
                "analysis_errors": errors.get(profile, []),
                "analysis_diagnostics": diagnostics.get(profile, {}),
            }

        shared_payload, _cache_hit = get_or_compute_shared_analysis(
            db,
            user_id=owner_session.user_id,
            session_id=owner_session.id,
            cache_key=cache_key,
            compute=compute_profile_analysis,
            ttl_seconds=60,
        )
        candidates_by_profile[profile] = shared_payload.get("candidates", [])
        analysis_errors_by_profile[profile] = shared_payload.get("analysis_errors", [])
        analysis_diagnostics_by_profile[profile] = shared_payload.get("analysis_diagnostics", {})
        stats["errors"] += len(analysis_errors_by_profile[profile])
    try:
        evidence, benchmark_source = load_opportunity_signal_report(
            db,
            remote_url=settings.TRADING_BOT_BENCHMARK_URL,
            api_key=settings.TRADING_BOT_BENCHMARK_API_KEY or settings.ADMIN_API_KEY,
        )
    except Exception as exc:
        logger.error("[PaperAutoEntry] historical evidence unavailable error=%s", type(exc).__name__)
        stats["errors"] += len(enabled_sessions)
        return stats

    report_meta = evidence.get("meta", {}) if isinstance(evidence, dict) else {}
    historical_sample_size = int(report_meta.get("sample_size") or 0)
    historical_requested_sample_size = int(report_meta.get("requested_sample_size") or 500)
    ranked_by_profile: dict[str, list[dict[str, Any]]] = {}
    for profile, candidates in candidates_by_profile.items():
        ranked = rank_opportunity_candidates(
            candidates,
            evidence,
            min_group_samples=20,
        )
        ranked_by_profile[profile] = ranked["ranked_candidates"]

    candidate_specific_blocks = {
        "paper_candidate_not_available",
        "paper_market_closed_weekend",
        "unsupported_paper_market",
        "unsupported_paper_timeframe",
        "paper_market_not_listed",
        "paper_market_inactive",
        "paper_market_status_unknown",
        "paper_market_leverage_unknown",
        "exceeds_nobitex_market_max_leverage",
        "requested_leverage_exceeds_user_limit",
        "market_side_not_verified",
        "paper_symbol_not_selected",
        "paper_timeframe_not_selected",
        "paper_direction_not_selected",
        "paper_candidate_failed_historical_screen",
        "paper_candidate_direction_invalid",
        "paper_candidate_direction_changed",
        "paper_take_profit_ladder_unavailable",
        "paper_market_not_publicly_available",
        "paper_orderbook_snapshot_stale",
        "insufficient_orderbook_depth",
        "paper_account_delegation_capacity_exceeded",
        "paper_account_delegation_failed",
        "paper_position_already_open",
        "paper_position_size_too_small",
        "paper_depth_fill_reconciliation_failed",
        "leverage_or_delegation_capacity_unavailable", "paper_tp_ladder_net_reward_not_positive",
    }
    for row, config, profile, _last_scan in enabled_sessions:
        try:
            open_rows = db.exec(
                select(TradingBotPaperPosition).where(
                    TradingBotPaperPosition.user_id == row.user_id,
                    TradingBotPaperPosition.session_id == row.id,
                    TradingBotPaperPosition.status == "open",
                )
            ).all()
            open_markets = {str(position.symbol).upper() for position in open_rows}

            ranked = ranked_by_profile.get(profile, [])
            preferences = config.get("opportunity_preferences") or {}
            selected_symbols = {str(value).upper() for value in preferences.get("symbols", []) if isinstance(value, str)}
            selected_timeframes = {str(value) for value in preferences.get("timeframes", []) if isinstance(value, str)}
            selected_direction = preferences.get("direction", "both")
            symbol_matched = [
                candidate for candidate in ranked
                if str(candidate.get("market_symbol") or "").upper() in selected_symbols
            ]
            timeframe_matched = [
                candidate for candidate in symbol_matched
                if str(candidate.get("timeframe") or "") in selected_timeframes
            ]
            direction_matched = [
                candidate for candidate in timeframe_matched
                if selected_direction == "both" or candidate.get("direction") == selected_direction
            ]
            candidates = [
                candidate for candidate in direction_matched
                if str(candidate.get("market_symbol") or "").upper() not in open_markets
            ]
            filter_counts = {
                "symbol_not_selected": len(ranked) - len(symbol_matched),
                "timeframe_not_selected": len(symbol_matched) - len(timeframe_matched),
                "direction_not_selected": len(timeframe_matched) - len(direction_matched),
                "market_already_open": len(direction_matched) - len(candidates),
                "eligible": len(candidates),
            }
            session_created = False
            session_duplicate = False
            blocked_reasons: list[str] = []
            attempted_candidates: list[dict[str, Any]] = []
            ranked_direction_counts = {
                "long": sum(1 for item in ranked if str(item.get("direction") or "").lower() == "long"),
                "short": sum(1 for item in ranked if str(item.get("direction") or "").lower() == "short"),
                "other": sum(1 for item in ranked if str(item.get("direction") or "").lower() not in {"long", "short"}),
            }
            candidate_direction_counts = {
                "long": sum(1 for item in candidates if str(item.get("direction") or "").lower() == "long"),
                "short": sum(1 for item in candidates if str(item.get("direction") or "").lower() == "short"),
                "other": sum(1 for item in candidates if str(item.get("direction") or "").lower() not in {"long", "short"}),
            }
            candidate_preview = [
                {
                    "market_symbol": str(item.get("market_symbol") or "")[:24],
                    "timeframe": str(item.get("timeframe") or "")[:24],
                    "direction": str(item.get("direction") or "unknown")[:12],
                    "confidence": item.get("confidence"),
                    "screening_score": item.get("screening_score"),
                    "risk_profile": str(item.get("risk_profile") or profile)[:16],
                }
                for item in ranked[:5]
            ]
            error_code = ""
            analysis_errors = analysis_errors_by_profile.get(profile, [])
            if not candidates:
                stats["blocked"] += 1
                error_code = "paper_auto_entry_analysis_unavailable" if analysis_errors else "paper_auto_entry_no_candidate"

            for candidate in candidates[:_MAX_ANALYSIS_ATTEMPTS_PER_CYCLE]:
                attempt = {
                    "market_symbol": str(candidate.get("market_symbol") or "")[:24],
                    "timeframe": str(candidate.get("timeframe") or "")[:24],
                    "direction": str(candidate.get("direction") or "unknown")[:12],
                    "analysis_profile": profile,
                }
                attempted_candidates.append(attempt)
                fingerprint = str(candidate.get("analysis_fingerprint") or "")
                if not fingerprint:
                    fingerprint = "|".join(
                        str(candidate.get(key) or "")
                        for key in ("ticker", "timeframe", "direction", "price", "stop_loss", "take_profit")
                    )
                candidate_direction = str(candidate.get("direction") or "").strip().lower()
                raw_key = (
                    f"{row.id}|{candidate.get('market_symbol')}|{candidate.get('timeframe')}|"
                    f"{profile}|{candidate_direction}|{fingerprint}"
                )
                idempotency_key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
                try:
                    result = create_confirmed_paper_entry(
                        db,
                        user_id=row.user_id,
                        session_id=row.id,
                        market_symbol=str(candidate["market_symbol"]),
                        timeframe=str(candidate["timeframe"]),
                        leverage=config["risk_settings"]["max_leverage"],
                        idempotency_key=idempotency_key,
                        auto_entry=True,
                        expected_direction=candidate_direction,
                        analysis_risk_profile=profile,
                        now=current,
                    )
                    if result.get("duplicate"):
                        error_code = ""
                        attempt["outcome"] = "duplicate"
                        stats["duplicates"] += 1
                        session_duplicate = True
                        break
                    if result.get("created"):
                        error_code = ""
                        attempt["outcome"] = "created"
                        stats["created"] += 1
                        session_created = True
                        break
                    attempt["outcome"] = "not_created"
                except PaperEntryError as exc:
                    reason = str(exc)
                    attempt["outcome"] = "blocked"
                    attempt["reason"] = reason[:120]
                    blocked_reasons.append(reason[:100])
                    reason_code = reason.split(":", 1)[0]
                    error_code = reason_code[:80]
                    stats["blocked"] += 1
                    logger.info(
                        "[PaperAutoEntry] blocked session=%s market=%s reason=%s",
                        row.id, candidate.get("market_symbol"), reason[:120],
                    )
                    if reason_code in candidate_specific_blocks:
                        continue
                    break

            # Refresh first: entry processing may have committed a daily
            # baseline. Preserve it while updating the round-robin watermark.
            row = db.exec(select(TradingBotPaperSession).where(TradingBotPaperSession.id == row.id).with_for_update()).first() or row
            latest_config = json.loads(row.config_json or "{}")
            if isinstance(latest_config, dict):
                latest_config["paper_auto_entry_last_scan_at"] = current.isoformat()
                row.config_json = json.dumps(latest_config, separators=(",", ":"), sort_keys=True)
                row.updated_at = current
                db.add(row)
            scan_event_key = f"paper-auto-entry-scan:{row.id}:{int(current.timestamp() // 300)}"
            existing_scan = db.exec(
                select(TradingBotPaperEvent).where(
                    TradingBotPaperEvent.user_id == row.user_id,
                    TradingBotPaperEvent.event_key == scan_event_key,
                )
            ).first()
            if existing_scan is None:
                db.add(TradingBotPaperEvent(
                    user_id=row.user_id,
                    session_id=row.id,
                    position_id=None,
                    event_key=scan_event_key,
                    event_type="paper_auto_entry_scan",
                    payload_json=json.dumps({
                        "candidate_count": len(candidates),
                        "screenable_count": len(ranked),
                        "analysis_profile": profile,
                        "direction_filter": selected_direction,
                        "ranked_direction_counts": ranked_direction_counts,
                        "candidate_direction_counts": candidate_direction_counts,
                        "candidate_preview": candidate_preview,
                        "attempted_candidates": attempted_candidates,
                        "filter_counts": filter_counts,
                        "analysis_error_count": len(analysis_errors),
                        "analysis_errors": analysis_errors[:5],
                        "analysis_diagnostics": analysis_diagnostics_by_profile.get(profile, {}),
                        "historical_benchmark_source": benchmark_source,
                        "historical_sample_size": historical_sample_size,
                        "historical_requested_sample_size": historical_requested_sample_size,
                        "created": session_created,
                        "duplicate": session_duplicate,
                        "error_code": error_code,
                        "blocked_reasons": blocked_reasons[:5],
                        "execution_authorized": False,
                    }, separators=(",", ":"), sort_keys=True),
                    created_at=current,
                ))
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
        except Exception as exc:
            try:
                db.rollback()
            except Exception:
                pass
            stats["errors"] += 1
            logger.error(
                "[PaperAutoEntry] failed session=%s error=%s",
                row.id, type(exc).__name__, exc_info=True,
            )
    return stats
