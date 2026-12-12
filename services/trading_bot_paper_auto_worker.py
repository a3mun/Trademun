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

from api.models import TradingBotPaperPosition, TradingBotPaperSession, User
from services.trading_bot_paper_entry import (
    PaperEntryError,
    create_confirmed_paper_entry,
)
from services.trading_bot_opportunity_selector import rank_opportunity_candidates
from services.trading_bot_signal_analytics import load_recent_verified_signal_report
from services.trading_bot_signal_provider import analyze_bot_symbol

logger = logging.getLogger(__name__)

_SYMBOLS = {
    "BTC-USD": "BTCUSDT",
    "ETH-USD": "ETHUSDT",
    "SOL-USD": "SOLUSDT",
    "XRP-USD": "XRPUSDT",
    "XAUT-USD": "XAUTUSDT",
    "PAXG-USD": "PAXGUSDT",
}
_TIMEFRAMES = ("۱۵ دقیقه", "۱ ساعت")


def _candidate_cache_for_profiles(
    profiles: set[str],
) -> dict[str, list[dict[str, Any]]]:
    cache: dict[str, list[dict[str, Any]]] = {}
    for profile in sorted(profiles):
        candidates: list[dict[str, Any]] = []
        for ticker, market_symbol in _SYMBOLS.items():
            try:
                result = analyze_bot_symbol(
                    ticker,
                    timeframes=_TIMEFRAMES,
                    risk_profile=profile,
                    strategy="swing",
                )
                rows = result.get("candidates", [])
                if not isinstance(rows, list):
                    continue
                for row in rows:
                    if (
                        isinstance(row, dict)
                        and row.get("ticker") == ticker
                        and row.get("source") == "nobitex"
                        and row.get("market_type") == "futures"
                        and row.get("execution_authorized") is False
                    ):
                        candidates.append({**row, "market_symbol": market_symbol})
            except Exception as exc:
                logger.warning(
                    "[PaperAutoEntry] analysis unavailable symbol=%s profile=%s error=%s",
                    market_symbol, profile, type(exc).__name__,
                )
        cache[profile] = candidates
    return cache


def process_paper_auto_entries(
    db: Session,
    *,
    max_sessions: int = 20,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Attempt at most one top-ranked candidate per explicitly enabled user session."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        return {"sessions_seen": 0, "enabled": 0, "created": 0, "duplicates": 0, "blocked": 0, "errors": 1}
    current = current.astimezone(timezone.utc)
    stats: dict[str, Any] = {
        "sessions_seen": 0, "enabled": 0, "created": 0,
        "duplicates": 0, "blocked": 0, "errors": 0,
    }

    sessions = db.exec(
        select(TradingBotPaperSession)
        .join(User, User.id == TradingBotPaperSession.user_id)
        .where(
            TradingBotPaperSession.status == "active",
            TradingBotPaperSession.provider == "nobitex",
            User.is_active.is_(True),
        )
        .order_by(
            TradingBotPaperSession.updated_at.asc(),
            TradingBotPaperSession.id.asc(),
        )
        .limit(500)
    ).all()
    enabled_sessions: list[tuple[TradingBotPaperSession, dict[str, Any], str, str]] = []
    profiles: set[str] = set()
    rotated_sessions = 0
    for row in sessions:
        stats["sessions_seen"] += 1
        try:
            config = json.loads(row.config_json or "{}")
            if not isinstance(config, dict) or config.get("paper_auto_entry_enabled") is not True:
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
            profile = str(risk.get("risk_profile") or "conservative").lower()
            if profile not in {"conservative", "aggressive"}:
                stats["blocked"] += 1
                row.updated_at = current
                db.add(row)
                rotated_sessions += 1
                continue
            last_scan = str(config.get("paper_auto_entry_last_scan_at") or "")
            enabled_sessions.append((row, config, profile, last_scan))
            profiles.add(profile)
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
    enabled_sessions.sort(key=lambda item: (item[3], item[0].id))
    enabled_sessions = enabled_sessions[: max(1, min(int(max_sessions), 50))]

    if not enabled_sessions:
        return stats

    candidates_by_profile = _candidate_cache_for_profiles(profiles)
    try:
        evidence = load_recent_verified_signal_report(
            db, sample_size=500, min_group_samples=20
        )
    except Exception as exc:
        logger.error("[PaperAutoEntry] historical evidence unavailable error=%s", type(exc).__name__)
        stats["errors"] += len(enabled_sessions)
        return stats

    ranked_by_profile: dict[str, list[dict[str, Any]]] = {}
    for profile, candidates in candidates_by_profile.items():
        ranked = rank_opportunity_candidates(
            candidates,
            evidence,
            min_group_samples=20,
            min_win_rate_pct=50.0,
            min_planned_rr_net=1.0,
        )
        ranked_by_profile[profile] = ranked["ranked_candidates"]

    candidate_specific_blocks = {
        "paper_candidate_not_available",
        "paper_candidate_failed_historical_screen",
        "paper_candidate_direction_invalid",
        "paper_take_profit_ladder_unavailable",
        "paper_market_not_publicly_available",
        "paper_orderbook_snapshot_stale",
        "insufficient_orderbook_depth",
        "paper_account_delegation_capacity_exceeded",
        "paper_account_delegation_failed",
        "paper_position_already_open",
        "paper_position_size_too_small",
        "paper_depth_fill_reconciliation_failed",
        "leverage_or_delegation_capacity_unavailable",
        "market_side_disabled",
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
            candidates = [
                candidate for candidate in ranked
                if str(candidate.get("market_symbol") or "").upper() not in open_markets
            ]
            if not candidates:
                stats["blocked"] += 1

            for candidate in candidates[:3]:
                fingerprint = str(candidate.get("analysis_fingerprint") or "")
                if not fingerprint:
                    fingerprint = "|".join(
                        str(candidate.get(key) or "")
                        for key in ("ticker", "timeframe", "direction", "price", "stop_loss", "take_profit")
                    )
                raw_key = f"{row.id}|{candidate.get('market_symbol')}|{candidate.get('timeframe')}|{fingerprint}"
                idempotency_key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
                try:
                    result = create_confirmed_paper_entry(
                        db,
                        user_id=row.user_id,
                        market_symbol=str(candidate["market_symbol"]),
                        timeframe=str(candidate["timeframe"]),
                        leverage=int(config["risk_settings"]["max_leverage"]),
                        idempotency_key=idempotency_key,
                        auto_entry=True,
                        now=current,
                    )
                    if result.get("duplicate"):
                        stats["duplicates"] += 1
                        break
                    if result.get("created"):
                        stats["created"] += 1
                        break
                except PaperEntryError as exc:
                    reason = str(exc)
                    stats["blocked"] += 1
                    logger.info(
                        "[PaperAutoEntry] blocked session=%s market=%s reason=%s",
                        row.id, candidate.get("market_symbol"), reason[:120],
                    )
                    if reason in candidate_specific_blocks:
                        continue
                    break

            # Refresh first: entry processing may have committed a daily
            # baseline. Preserve it while updating the round-robin watermark.
            db.refresh(row)
            latest_config = json.loads(row.config_json or "{}")
            if isinstance(latest_config, dict):
                latest_config["paper_auto_entry_last_scan_at"] = current.isoformat()
                row.config_json = json.dumps(latest_config, separators=(",", ":"), sort_keys=True)
                row.updated_at = current
                db.add(row)
                db.commit()
        except Exception as exc:
            stats["errors"] += 1
            logger.error(
                "[PaperAutoEntry] failed session=%s error=%s",
                row.id, type(exc).__name__, exc_info=True,
            )
    return stats
