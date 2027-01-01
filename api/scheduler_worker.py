"""
api/scheduler_worker.py
سرویس مستقل Scheduler (جدا از FastAPI) — نسخه ۸.۰ · فاز ۱۵
============================================================
🔴 تغییرات فاز ۱۵ (کم‌فشار + دقیق):
  • چرخه ترکیبی: اسکالپ ۱ ساعته، سوئینگ ۲ ساعته، پوزیشن ۴ ساعته.
  • راستی‌آزمایی هر ۵ دقیقه (فقط برای سیگنال‌های تایم‌آوت شده).
  • بدون همزمانی اسکن‌ها.
"""

import logging
import json
import os
import time
import tempfile
import threading
import signal
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import Any

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.events import (
    EVENT_JOB_ERROR,
    EVENT_JOB_EXECUTED,
    EVENT_JOB_MISSED,
    EVENT_JOB_MAX_INSTANCES,
    EVENT_SCHEDULER_STARTED,
)
from services.payment_cleanup import cleanup_stale_zibal_payments

# ایمپورت‌های پایه
from api.config import settings
from api.scheduler import check_pending_signals
from services.analyzer_service import analyze, analyze_multi_tf

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

_PERIODIC_WORKER_LOG_INTERVAL_SECONDS = 300.0
_PERIODIC_WORKER_ERROR_LOG_INTERVAL_SECONDS = 60.0
_periodic_worker_last_summary_at: dict[str, float] = {}
_periodic_worker_last_error_at: dict[str, float] = {}


def _should_log_periodic_worker_cycle(
    worker: str,
    stats: dict,
    *,
    meaningful_keys: tuple[str, ...],
    error_keys: tuple[str, ...] = ("errors",),
    now_monotonic: float | None = None,
) -> bool:
    """Suppress quiet cycle logs; keep meaningful transitions and sampled errors."""
    current = time.monotonic() if now_monotonic is None else float(now_monotonic)
    if any(int(stats.get(key) or 0) > 0 for key in meaningful_keys):
        _periodic_worker_last_summary_at[worker] = current
        return True
    if any(int(stats.get(key) or 0) > 0 for key in error_keys):
        previous_error = _periodic_worker_last_error_at.get(worker)
        if previous_error is None or current - previous_error >= _PERIODIC_WORKER_ERROR_LOG_INTERVAL_SECONDS:
            _periodic_worker_last_error_at[worker] = current
            _periodic_worker_last_summary_at[worker] = current
            return True
        return False
    previous = _periodic_worker_last_summary_at.get(worker)
    if previous is None or current - previous >= _PERIODIC_WORKER_LOG_INTERVAL_SECONDS:
        _periodic_worker_last_summary_at[worker] = current
        return True
    return False


_QUOTE_WORKER_LOG_INTERVAL_SECONDS = 300.0
_QUOTE_WORKER_ERROR_LOG_INTERVAL_SECONDS = 60.0
_quote_worker_last_summary_at: float | None = None
_quote_worker_last_error_at: float | None = None


def _should_log_paper_quote_worker_cycle(
    stats: dict, *, now_monotonic: float | None = None
) -> bool:
    """Rate-limit 2-second quote-worker summaries while keeping fills/errors visible."""
    global _quote_worker_last_summary_at, _quote_worker_last_error_at
    current = time.monotonic() if now_monotonic is None else float(now_monotonic)
    meaningful = any(
        int(stats.get(key) or 0) > 0
        for key in ("fills", "closed_positions", "partial_stops", "partial_take_profits", "stop_latches")
    )
    if meaningful:
        _quote_worker_last_summary_at = current
        if stats.get("errors"):
            _quote_worker_last_error_at = current
        return True
    if int(stats.get("errors") or 0) > 0:
        if (
            _quote_worker_last_error_at is None
            or current - _quote_worker_last_error_at >= _QUOTE_WORKER_ERROR_LOG_INTERVAL_SECONDS
        ):
            _quote_worker_last_error_at = current
            _quote_worker_last_summary_at = current
            return True
        return False
    if (
        _quote_worker_last_summary_at is None
        or current - _quote_worker_last_summary_at >= _QUOTE_WORKER_LOG_INTERVAL_SECONDS
    ):
        _quote_worker_last_summary_at = current
        return True
    return False


# ═══════════════════════════════════════════════════════════
# لیست نمادها
# ═══════════════════════════════════════════════════════════
FIXED_SYMBOLS = [
    # ─── nobitex ───
    {"ticker": "BTC-IRT", "name": "بیت‌کوین (تومان)", "source": "nobitex"},
    {"ticker": "BTC-USD", "name": "بیت‌کوین (USDT)", "source": "nobitex"},
    {"ticker": "XAUT-IRT", "name": "تتر گلد (تومان)", "source": "nobitex"},
    {"ticker": "PAXG-USD", "name": "پکس گلد (USDT)", "source": "nobitex"},
    {"ticker": "PAXG-IRT", "name": "پکس گلد (تومان)", "source": "nobitex"},
    {"ticker": "SOL-USD", "name": "سولانا", "source": "nobitex"},
    {"ticker": "XRP-USD", "name": "ریپل", "source": "nobitex"},
    {"ticker": "DOGE-USD", "name": "دوج‌کوین", "source": "nobitex"},
    {"ticker": "ETH-USD", "name": "اتریوم", "source": "nobitex"},
    # ─── bitpin ───
    {"ticker": "BTC_IRT", "name": "بیت‌کوین (تومان)", "source": "bitpin"},
    {"ticker": "BTC_USDT", "name": "بیت‌کوین (USDT)", "source": "bitpin"},
    {"ticker": "PAXG_IRT", "name": "پکس گلد (تومان)", "source": "bitpin"},
    {"ticker": "PAXG_USDT", "name": "پکس گلد (USDT)", "source": "bitpin"},
    {"ticker": "SOL_USDT", "name": "سولانا", "source": "bitpin"},
    {"ticker": "XRP_USDT", "name": "ریپل", "source": "bitpin"},
    {"ticker": "DOGE_USDT", "name": "دوج‌کوین", "source": "bitpin"},
    {"ticker": "ETH_USDT", "name": "اتریوم", "source": "bitpin"},
    # ─── wallex ───
    {"ticker": "BTC-TMN", "name": "بیت‌کوین (تومان)", "source": "wallex"},
    {"ticker": "BTC-USDT", "name": "بیت‌کوین (USDT)", "source": "wallex"},
    {"ticker": "PAXG-TMN", "name": "پکس گلد (تومان)", "source": "wallex"},
    {"ticker": "PAXG-USDT", "name": "پکس گلد (USDT)", "source": "wallex"},
    {"ticker": "SOL-USDT", "name": "سولانا", "source": "wallex"},
    {"ticker": "XRP-USDT", "name": "ریپل", "source": "wallex"},
    {"ticker": "DOGE-USDT", "name": "دوج‌کوین", "source": "wallex"},
    {"ticker": "ETH-USDT", "name": "اتریوم", "source": "wallex"},
]


def is_irt(ticker: str) -> bool:
    """تشخیص اینکه آیا نماد تومانی است یا خیر"""
    upper = ticker.upper()
    return "-IRT" in upper or "-TMN" in upper or "_IRT" in upper


# ═══════════════════════════════════════════════════════════
# تسک‌های اسکن
# ═══════════════════════════════════════════════════════════


def run_scalp_scan():
    """اسکن اسکالپ — هر ۱ ساعت"""
    logger.info("[Scan:Scalp] شروع...")
    symbols = [
        s
        for s in FIXED_SYMBOLS
        if s["source"] in ("nobitex", "bitpin") and not is_irt(s["ticker"])
    ]
    tfs = ["۱ دقیقه", "۵ دقیقه"]

    count = 0
    for sym in symbols:
        for tf in tfs:
            try:
                analyze(
                    ticker=sym["ticker"],
                    source=sym["source"],
                    tf_name=tf,
                    market_type="futures",
                    risk_profile="aggressive",
                    strategy="scalp",
                    ticker_name=sym["name"],
                    skip_record=False,
                )
                count += 1
            except Exception as e:
                logger.debug(f"[Scan:Scalp] {sym['ticker']} {tf}: {e!r}")
    logger.info(f"[Scan:Scalp] ✅ {count} تحلیل انجام شد.")


def run_swing_scan():
    """اسکن سوئینگ — هر ۲ ساعت؛ ثبت با امتیاز نهایی مشترک MTF."""
    logger.info("[Scan:Swing] شروع...")
    symbols = [s for s in FIXED_SYMBOLS if s["source"] in ("nobitex", "bitpin")]
    profiles = (
        ("aggressive", ["۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه"], "agg"),
        ("conservative", ["۱ ساعت", "روزانه"], "cons"),
    )

    count = 0
    for sym in symbols:
        for risk_profile, timeframes, profile_tag in profiles:
            try:
                results = analyze_multi_tf(
                    ticker=sym["ticker"],
                    source=sym["source"],
                    tf_list=timeframes,
                    market_type="futures",
                    risk_profile=risk_profile,
                    strategy="swing",
                    ticker_name=sym["name"],
                )
                count += len(results or {})
            except Exception as e:
                logger.debug("[Scan:Swing:%s] %s: %r", profile_tag, sym["ticker"], e)
    logger.info(f"[Scan:Swing] ✅ {count} تحلیل انجام شد.")

def run_position_scan():
    """اسکن پوزیشن — هر ۴ ساعت"""
    logger.info("[Scan:Position] شروع...")
    symbols = [
        s for s in FIXED_SYMBOLS if s["source"] in ("nobitex", "bitpin", "wallex")
    ]
    tfs = ["۱ ساعت", "روزانه"]

    count = 0
    for sym in symbols:
        for tf in tfs:
            try:
                analyze(
                    ticker=sym["ticker"],
                    source=sym["source"],
                    tf_name=tf,
                    market_type="futures",
                    risk_profile="conservative",
                    strategy="position",
                    ticker_name=sym["name"],
                    skip_record=False,
                )
                count += 1
            except Exception as e:
                logger.debug(f"[Scan:Position] {sym['ticker']} {tf}: {e!r}")
    logger.info(f"[Scan:Position] ✅ {count} تحلیل انجام شد.")
_last_backup_status: dict[str, Any] = {
    "ok": None,
    "timestamp": None,
    "archive": None,
    "error": None,
}

_last_maintenance_status: dict[str, Any] = {
    "timestamp": None,
    "alerts_expired": 0,
    "alert_reads_removed": 0,
    "paper_scan_removed": 0,
    "paper_disabled_removed": 0,
    "signals_pruned": 0,
}

def auto_backup():
    """Create one verified daily database backup; retain archives for 60 days."""
    from api.config import BASE_DIR
    from api.database import engine, is_sqlite
    from services.backup import create_compressed_database_backup

    tehran_tz = ZoneInfo("Asia/Tehran")
    timestamp = datetime.now(tehran_tz).strftime("%Y%m%d_%H%M%S")
    backup_dir = BASE_DIR / "data" / "backups"
    try:
        archive_path = create_compressed_database_backup(
            BASE_DIR, backup_dir, engine, is_sqlite, timestamp
        )
        cutoff = datetime.now(tehran_tz).timestamp() - (60 * 86400)
        removed = 0
        cleanup_failures = 0
        for old_backup in backup_dir.glob("Trademun_Backup_*.gz"):
            if old_backup == archive_path:
                continue
            try:
                if old_backup.stat().st_mtime < cutoff:
                    old_backup.unlink()
                    sidecar = old_backup.with_name(old_backup.name + ".sha256")
                    if sidecar.exists():
                        sidecar.unlink()
                    removed += 1
            except OSError:
                cleanup_failures += 1
        if cleanup_failures:
            logger.warning("[AutoBackup] retention cleanup incomplete: %s file(s)", cleanup_failures)
        _last_backup_status.update(
            ok=True, timestamp=timestamp, archive=archive_path.name, error=None
        )
    except Exception as exc:
        # Keep one concise failure record; the scheduler status stores the error class too.
        logger.error("[AutoBackup] failed (%s)", type(exc).__name__)
        _last_backup_status.update(
            ok=False, timestamp=timestamp, archive=None, error=type(exc).__name__
        )




def run_nightly_cache_maintenance():
    """Purge expired disposable caches during the Tehran low-traffic window."""
    if _last_backup_status.get("ok") is False:
        logger.warning(
            "[NightlyCacheMaintenance] skipped: latest auto_backup failed (error=%s)",
            _last_backup_status.get("error"),
        )
        return
    from sqlalchemy import and_, delete, or_
    from sqlmodel import Session, select
    from api.database import engine
    from api.models import SignalLog, TradingBotPaperEvent
    from services.cache import cleanup_expired_caches
    from services.shared_analysis_cache import cleanup_expired_shared_analysis_cache

    current = datetime.now(timezone.utc)
    try:
        with Session(engine) as db:
            shared_removed = cleanup_expired_shared_analysis_cache(db, now=current)
            bot_result = db.execute(
                delete(TradingBotPaperEvent).where(
                    TradingBotPaperEvent.event_type == "opportunity_shared_cache",
                    TradingBotPaperEvent.created_at < current - timedelta(hours=6),
                )
            )
            bot_removed = int(bot_result.rowcount or 0)
            from api.models import AppNotification, NotificationRead
            alert_cutoff = current - timedelta(hours=24)
            expired_alert_ids = list(
                db.exec(
                    select(AppNotification.id).where(
                        AppNotification.kind == "price_alert",
                        AppNotification.is_active.is_(True),
                        AppNotification.created_at < alert_cutoff,
                    )
                ).all()
            )
            alert_reads_removed = 0
            alerts_expired = 0
            if expired_alert_ids:
                read_del = db.execute(
                    delete(NotificationRead).where(
                        NotificationRead.notification_id.in_(expired_alert_ids)
                    )
                )
                alert_reads_removed = int(read_del.rowcount or 0)
                for alert_row in db.exec(
                    select(AppNotification).where(AppNotification.id.in_(expired_alert_ids))
                ).all():
                    alert_row.is_active = False
                    alert_row.expires_at = current
                    db.add(alert_row)
                    alerts_expired += 1
            paper_scan_removed = int(
                db.execute(
                    delete(TradingBotPaperEvent).where(
                        TradingBotPaperEvent.event_type == "paper_auto_entry_scan",
                        TradingBotPaperEvent.created_at < current - timedelta(days=7),
                    )
                ).rowcount or 0
            )
            paper_disabled_removed = int(
                db.execute(
                    delete(TradingBotPaperEvent).where(
                        TradingBotPaperEvent.event_type == "paper_auto_entry_disabled",
                        TradingBotPaperEvent.created_at < current - timedelta(days=30),
                    )
                ).rowcount or 0
            )
            # Keep at least the latest 1000 SignalLog records; never delete pending signals (result is None).
            signal_retention_max = 1000
            signal_batch_size = 200
            signals_pruned = 0
            cutoff_row = db.exec(
                select(SignalLog.timestamp, SignalLog.id)
                .order_by(SignalLog.timestamp.desc(), SignalLog.id.desc())
                .offset(signal_retention_max - 1)
                .limit(1)
            ).first()
            if cutoff_row is not None:
                cutoff_ts, cutoff_id = cutoff_row
                while True:
                    prunable_ids = list(
                        db.exec(
                            select(SignalLog.id)
                            .where(
                                SignalLog.result.is_not(None),
                                or_(
                                    SignalLog.timestamp < cutoff_ts,
                                    and_(
                                        SignalLog.timestamp == cutoff_ts,
                                        SignalLog.id < cutoff_id,
                                    ),
                                ),
                            )
                            .order_by(SignalLog.timestamp.asc(), SignalLog.id.asc())
                            .limit(signal_batch_size)
                        ).all()
                    )
                    if not prunable_ids:
                        break
                    batch_result = db.execute(
                        delete(SignalLog).where(SignalLog.id.in_(prunable_ids))
                    )
                    signals_pruned += int(batch_result.rowcount or 0)
            db.commit()
            _last_maintenance_status.update(
                {
                    "timestamp": current.isoformat(),
                    "alerts_expired": alerts_expired,
                    "alert_reads_removed": alert_reads_removed,
                    "paper_scan_removed": paper_scan_removed,
                    "paper_disabled_removed": paper_disabled_removed,
                    "signals_pruned": signals_pruned,
                }
            )
        local_report = cleanup_expired_caches()
        logger.info(
            "[NightlyCacheMaintenance] expired_rows_removed=%s bot_cache_rows_removed=%s local_cache_entries_removed=%s alerts_expired=%s alert_reads_removed=%s paper_scan_removed=%s paper_disabled_removed=%s signals_pruned=%s",
            shared_removed,
            bot_removed,
            local_report["total_removed"],
            alerts_expired,
            alert_reads_removed,
            paper_scan_removed,
            paper_disabled_removed,
            signals_pruned,
        )
    except Exception as exc:
        logger.error(
            "[NightlyCacheMaintenance] failed: %s",
            type(exc).__name__,
            exc_info=True,
        )

_status_file_lock = threading.Lock()
_PAPER_WORKER_JOB_INTERVALS = {"trading_bot_paper_position_manager": 60, "trading_bot_paper_quote_exit_manager": 2, "trading_bot_paper_auto_entry": 300, "trading_bot_opportunity_scanner": 600}


def write_scheduler_status(scheduler, event=None):
    """Persist a small, secret-free scheduler heartbeat for admin monitoring."""
    from api.config import BASE_DIR

    status_path = BASE_DIR / "data" / "scheduler_status.json"
    with _status_file_lock:
        status_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            current = json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else {}
        except (OSError, ValueError):
            current = {}

        now = datetime.now(timezone.utc).isoformat()
        current["heartbeat_at"] = now
        if (
            event is not None
            and getattr(event, "job_id", None)
            and event.job_id != "scheduler_heartbeat"
        ):
            current["last_job_id"] = event.job_id
            current["last_job_at"] = now
            event_code = getattr(event, "code", None)
            skipped_reason = (
                "misfire" if event_code == EVENT_JOB_MISSED
                else "max_instances" if event_code == EVENT_JOB_MAX_INSTANCES
                else None
            )
            exception = getattr(event, "exception", None)
            current["last_job_status"] = (
                "error" if exception is not None
                else "skipped" if skipped_reason
                else "success"
            )
            current["last_job_error"] = type(exception).__name__ if exception else None
            current["last_job_skip_reason"] = skipped_reason
        scheduled_jobs = {job.id: job for job in scheduler.get_jobs()}
        current["jobs"] = [{"id": job.id, "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None} for job in scheduled_jobs.values()]
        worker_jobs = current.setdefault("worker_jobs", {})
        for job_id, interval_seconds in _PAPER_WORKER_JOB_INTERVALS.items():
            state = worker_jobs.setdefault(job_id, {})
            state["enabled"] = job_id in scheduled_jobs
            state["interval_seconds"] = interval_seconds
            state["next_run_at"] = scheduled_jobs[job_id].next_run_time.isoformat() if job_id in scheduled_jobs and scheduled_jobs[job_id].next_run_time else None
            if event is not None and getattr(event, "job_id", None) == job_id:
                event_code = getattr(event, "code", None)
                skipped_reason = (
                    "misfire" if event_code == EVENT_JOB_MISSED
                    else "max_instances" if event_code == EVENT_JOB_MAX_INSTANCES
                    else None
                )
                exception = getattr(event, "exception", None)
                if skipped_reason:
                    state["last_skipped_at"] = now
                    state["last_skipped_reason"] = skipped_reason
                else:
                    state["last_completed_at"] = now
                    state["last_status"] = "error" if exception is not None else "success"
                    state["last_error"] = type(exception).__name__ if exception is not None else None
        current["last_backup"] = dict(_last_backup_status)
        current["last_maintenance"] = dict(_last_maintenance_status)
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=status_path.parent,
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_path = tmp_file.name
                tmp_file.write(json.dumps(current, ensure_ascii=False))
            os.replace(tmp_path, status_path)
            tmp_path = None
        finally:
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass


def scheduler_status_listener(event):
    try:
        write_scheduler_status(scheduler_instance, event)
    except Exception as exc:
        logger.warning("[SchedulerStatus] Could not update heartbeat: %s", type(exc).__name__)


def write_worker_cycle_stats(job_id: str, stats: dict, *, status: str = "success", last_error: str | None = None) -> None:
    """Persist bounded, non-sensitive cycle counters for admin diagnostics."""
    from api.config import BASE_DIR

    allowed_keys = (
        "sessions_seen", "positions_seen", "processed", "skipped",
        "orders_seen", "reconciled", "unresolved",
        "enabled", "created", "blocked", "deferred",
        "skip_no_new_closed_candles", "skip_stale_closed_candles", "duplicates", "expired_positions",
        "positions_closed", "take_profit_fills", "blocked_cost_profile",
        "daily_baseline_errors", "errors", "ambiguous_intrabar",
        "fills", "closed_positions", "partial_stops", "partial_take_profits",
        "stale_quotes", "stale_trades", "ambiguous", "blocked_depth",
        "stop_latches", "active_symbols", "subscribed_symbols",
        "symbol_universe_overflow", "orderbook_subscriptions_acknowledged",
        "trade_subscriptions_acknowledged", "stale_quote_missing_book",
        "stale_quote_missing_timestamp", "stale_quote_future_timestamp",
        "stale_quote_stale_book", "stale_quote_invalid_depth", "stale_quote_invalid_book",
        "rest_orderbook_refresh_updated", "rest_orderbook_refresh_failures",
    )
    safe_stats = {}
    for key in allowed_keys:
        try:
            safe_stats[key] = max(0, int(stats.get(key) or 0))
        except (TypeError, ValueError, OverflowError):
            safe_stats[key] = 0

    status_path = BASE_DIR / "data" / "scheduler_status.json"
    with _status_file_lock:
        status_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            payload = json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else {}
        except (OSError, ValueError, TypeError):
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        worker_jobs = payload.setdefault("worker_jobs", {})
        if not isinstance(worker_jobs, dict):
            worker_jobs = {}
            payload["worker_jobs"] = worker_jobs
        state = worker_jobs.setdefault(job_id, {})
        if not isinstance(state, dict):
            state = {}
            worker_jobs[job_id] = state
        state["last_cycle_at"] = datetime.now(timezone.utc).isoformat()
        state["last_cycle_status"] = status if status in ("success", "error") else "unknown"
        state["last_cycle_stats"] = safe_stats
        if status == "error" and last_error:
            state["last_cycle_error"] = str(last_error)[:120]
        elif status == "success":
            state["last_cycle_error"] = None
        raw_quote_at = stats.get("last_quote_observed_at")
        if isinstance(raw_quote_at, str):
            try:
                parsed_quote_at = datetime.fromisoformat(raw_quote_at.replace("Z", "+00:00"))
                if parsed_quote_at.tzinfo is not None and parsed_quote_at.utcoffset() is not None:
                    state["last_quote_observed_at"] = parsed_quote_at.astimezone(timezone.utc).isoformat()
            except ValueError:
                pass
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=status_path.parent,
                suffix=".tmp", delete=False,
            ) as tmp_file:
                tmp_path = tmp_file.name
                tmp_file.write(json.dumps(payload, ensure_ascii=False))
            os.replace(tmp_path, status_path)
            tmp_path = None
        finally:
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass


scheduler_instance = None


def _handle_scheduler_sigterm(signum, _frame):
    """Route container SIGTERM through finally-based resource cleanup."""
    raise SystemExit(128 + int(signum))


_scheduler_metrics_last_logged_at = 0.0


def scheduler_heartbeat():
    global _scheduler_metrics_last_logged_at
    try:
        from api.process_metrics import read_process_rss_bytes

        current_monotonic = time.monotonic()
        if current_monotonic - _scheduler_metrics_last_logged_at >= 60.0:
            rss_bytes = read_process_rss_bytes()
            if rss_bytes is not None:
                logger.info(
                    "[ProcessMemory] service=scheduler rss_mb=%.1f",
                    rss_bytes / (1024 * 1024),
                )
            from api.database import get_pool_metrics
            pool_metrics = get_pool_metrics()
            pool_level = (
                logging.WARNING if pool_metrics["overflow"] > 0 else logging.INFO
            )
            logger.log(
                pool_level,
                "[DatabasePool] service=scheduler size=%d checked_in=%d checked_out=%d overflow=%d",
                pool_metrics["size"], pool_metrics["checked_in"],
                pool_metrics["checked_out"], pool_metrics["overflow"],
            )
            _scheduler_metrics_last_logged_at = current_monotonic

        from api.cache_metrics import take_shared_cache_metrics_snapshot
        cache_metrics = take_shared_cache_metrics_snapshot()
        if cache_metrics:
            logger.info(
                "[SharedCacheMetrics] service=scheduler window=5m metrics=%s",
                cache_metrics,
            )
        write_scheduler_status(scheduler_instance)
    except Exception as exc:
        logger.warning("[SchedulerStatus] Heartbeat failed: %s", type(exc).__name__)


def run_main_order_reconciliation_cycle():
    """Read-only reconciliation of at most one Main OCO ledger order per minute."""
    from sqlmodel import Session
    from api.database import engine
    from api.routers.trading_bot import (
        reconcile_main_order_oco,
        reconcile_main_order_position,
    )
    from services.trading_bot_main_reconciler import process_next_main_order_reconciliation

    try:
        with Session(engine) as db:
            stats = process_next_main_order_reconciliation(
                db,
                reconcile_entry_fn=reconcile_main_order_position,
                reconcile_oco_fn=reconcile_main_order_oco,
            )
        cycle_status = (
            "error"
            if int(stats.get("errors") or 0) > 0 or int(stats.get("unresolved") or 0) > 0
            else "success"
        )
        write_worker_cycle_stats(
            "trading_bot_main_order_reconciler",
            stats,
            status=cycle_status,
            last_error=(
                str(stats.get("last_error_code") or "main_order_reconciliation_required")
                if cycle_status == "error"
                else None
            ),
        )
        if cycle_status == "error":
            logger.warning(
                "[MainOrderReconciler] unresolved=%s errors=%s code=%s",
                int(stats.get("unresolved") or 0),
                int(stats.get("errors") or 0),
                str(stats.get("last_error_code") or "main_order_reconciliation_required")[:80],
            )
    except Exception:
        write_worker_cycle_stats(
            "trading_bot_main_order_reconciler",
            {"orders_seen": 0, "reconciled": 0, "unresolved": 1, "errors": 1},
            status="error",
            last_error="main_order_reconciler_cycle_failed",
        )
        logger.exception("[MainOrderReconciler] cycle failed")


def run_paper_position_management():
    """Manage exits for persisted paper positions only; never opens a new position."""
    from sqlmodel import Session
    from api.database import engine
    from services.trading_bot_paper_worker import process_open_paper_positions

    stats = None
    try:
        with Session(engine) as db:
            stats = process_open_paper_positions(db, max_sessions=50, max_positions_per_session=100)
        cycle_status = "error" if int(stats.get("errors") or 0) > 0 or int(stats.get("daily_baseline_errors") or 0) > 0 else "success"
        raw_error_code = str(stats.get("last_error_code") or "").strip()
        safe_error_code = "".join(ch for ch in raw_error_code if ch.isalnum() or ch in "_:-")[:80]
        cycle_error = (
            "daily_baseline_errors"
            if int(stats.get("daily_baseline_errors") or 0) > 0
            else (
                (safe_error_code or "position_cycle_errors")
                if int(stats.get("errors") or 0) > 0
                else None
            )
        )
        write_worker_cycle_stats("trading_bot_paper_position_manager", stats, status=cycle_status, last_error=cycle_error)
        if _should_log_periodic_worker_cycle(
            "paper_position",
            stats,
            meaningful_keys=("positions_closed", "take_profit_fills", "expired_positions", "ambiguous_intrabar"),
            error_keys=("errors", "daily_baseline_errors", "blocked_cost_profile"),
        ):
            level = logging.WARNING if any(
                int(stats.get(key) or 0) > 0
                for key in ("errors", "daily_baseline_errors", "blocked_cost_profile")
            ) else logging.INFO
            logger.log(level, "[PaperWorker] cycle summary: %s", stats)
        if int(stats.get("errors") or 0) > 0 or int(stats.get("daily_baseline_errors") or 0) > 0:
            raise RuntimeError("paper_position_cycle_reported_errors")
    except Exception as exc:
        if stats is None:
            try:
                write_worker_cycle_stats(
                    "trading_bot_paper_position_manager",
                    {"errors": 1},
                    status="error",
                    last_error=type(exc).__name__,
                )
            except Exception as status_exc:
                logger.warning(
                    "[PaperWorker] could not persist failure status: %s",
                    type(status_exc).__name__,
                )
        if _should_log_periodic_worker_cycle(
            "paper_position", {"errors": 1},
            meaningful_keys=(), error_keys=("errors",),
        ):
            logger.error("[PaperWorker] cycle failed: %s", type(exc).__name__, exc_info=True)
        raise

_ws_thread = None


def _ensure_nobitex_ws_thread() -> bool:
    """Restart the Nobitex WebSocket background thread if startup failed or it exited."""
    global _ws_thread
    if _ws_thread is not None and _ws_thread.is_alive():
        return True
    try:
        from core.nobitex_ws import start_nobitex_ws_background_thread

        thread = start_nobitex_ws_background_thread(include_static_channels=False)
        if thread is None or not thread.is_alive():
            raise RuntimeError("Nobitex WebSocket background thread is not alive")
        _ws_thread = thread
        logger.info("[NobitexWS] scheduler feed thread is active")
        return True
    except Exception as exc:
        logger.warning(
            "[NobitexWS] scheduler feed restart failed: %s",
            type(exc).__name__,
            exc_info=True,
        )
        return False


def _sync_nobitex_ws_feed(active_symbols: int) -> bool:
    """Keep the Scheduler feed only while open paper positions need live quotes."""
    global _ws_thread
    if active_symbols > 0:
        return _ensure_nobitex_ws_thread()
    if _ws_thread is None or not _ws_thread.is_alive():
        return True
    try:
        from core.nobitex_ws import stop_nobitex_ws_background_thread

        stopped = stop_nobitex_ws_background_thread(timeout=2.0)
        if stopped:
            _ws_thread = None
            logger.info("[NobitexWS] scheduler dynamic feed stopped: no open paper positions")
        else:
            logger.warning("[NobitexWS] scheduler dynamic feed did not stop cleanly")
        return stopped
    except Exception as exc:
        logger.warning(
            "[NobitexWS] scheduler feed stop failed: %s",
            type(exc).__name__,
            exc_info=True,
        )
        return False


def run_paper_quote_exit_management():
    """Run the read-only WebSocket quote/depth exit manager."""
    from sqlmodel import Session
    from api.database import engine
    from services.trading_bot_paper_worker import process_nobitex_quote_exits

    started_at = time.monotonic()
    stats = None
    try:
        with Session(engine) as db:
            stats = process_nobitex_quote_exits(db, max_sessions=20, max_positions_per_session=50)
        _sync_nobitex_ws_feed(int(stats.get("active_symbols") or 0))
        cycle_status = "error" if int(stats.get("errors") or 0) > 0 else "success"
        write_worker_cycle_stats(
            "trading_bot_paper_quote_exit_manager", stats, status=cycle_status,
            last_error=("quote_exit_cycle_errors" if cycle_status == "error" else None),
        )
        elapsed_ms = (time.monotonic() - started_at) * 1000
        if _should_log_paper_quote_worker_cycle(stats):
            level = logging.WARNING if int(stats.get("errors") or 0) else logging.INFO
            logger.log(
                level,
                "[PaperQuoteWorker] cycle complete: %s duration_ms=%.1f",
                stats, elapsed_ms,
            )
        if int(stats.get("errors") or 0) > 0:
            raise RuntimeError("paper_quote_exit_cycle_reported_errors")
    except Exception as exc:
        if stats is None:
            try:
                write_worker_cycle_stats(
                    "trading_bot_paper_quote_exit_manager",
                    {"errors": 1},
                    status="error",
                    last_error=type(exc).__name__,
                )
            except Exception as status_exc:
                logger.warning(
                    "[PaperQuoteWorker] could not persist failure status: %s",
                    type(status_exc).__name__,
                )
        if _should_log_paper_quote_worker_cycle({"errors": 1}):
            logger.error(
                "[PaperQuoteWorker] cycle failed: %s",
                type(exc).__name__,
                exc_info=True,
            )
        raise


def run_paper_opportunity_scan_cycle():
    """Discover Nobitex opportunities for opted-in sessions; never opens positions."""
    from sqlmodel import Session
    from api.database import engine
    from services.trading_bot_background_scanner import process_background_opportunity_scans

    started_at = time.monotonic()
    stats = None
    try:
        with Session(engine) as db:
            stats = process_background_opportunity_scans(db, max_sessions=20)
        cycle_status = "error" if int(stats.get("errors") or 0) > 0 else "success"
        write_worker_cycle_stats(
            "trading_bot_opportunity_scanner",
            stats,
            status=cycle_status,
            last_error=("opportunity_scan_cycle_errors" if cycle_status == "error" else None),
        )
        logger.info(
            "[OpportunityScanner] cycle complete: %s duration_ms=%.1f",
            stats, (time.monotonic() - started_at) * 1000,
        )
        if cycle_status == "error":
            raise RuntimeError("paper_opportunity_scan_cycle_reported_errors")
    except Exception as exc:
        if stats is None:
            try:
                write_worker_cycle_stats(
                    "trading_bot_opportunity_scanner",
                    {"errors": 1},
                    status="error",
                    last_error=type(exc).__name__,
                )
            except Exception as status_exc:
                logger.warning(
                    "[OpportunityScanner] could not persist failure status: %s",
                    type(status_exc).__name__,
                )
        logger.error("[OpportunityScanner] cycle failed: %s", type(exc).__name__, exc_info=True)
        raise


def _paper_auto_entry_worker_enabled() -> bool:
    """Read the deployment switch from the same .env-backed settings as the API."""
    return bool(settings.TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED)


def run_paper_auto_entry_cycle():
    """Create paper positions only for sessions that explicitly enabled auto-entry."""
    from sqlmodel import Session
    from api.database import engine
    from services.trading_bot_paper_auto_worker import process_paper_auto_entries

    started_at = time.monotonic()
    stats = None
    logger.info("[PaperAutoEntry] cycle started")
    try:
        with Session(engine) as db:
            stats = process_paper_auto_entries(db, max_sessions=20)
        cycle_status = "error" if int(stats.get("errors") or 0) > 0 else "success"
        write_worker_cycle_stats(
            "trading_bot_paper_auto_entry", stats, status=cycle_status,
                last_error=("auto_entry_cycle_errors" if cycle_status == "error" else None),
        )
        logger.info(
            "[PaperAutoEntry] cycle complete: %s duration_ms=%.1f",
            stats, (time.monotonic() - started_at) * 1000,
        )
        if cycle_status == "error":
            raise RuntimeError("paper_auto_entry_cycle_reported_errors")
    except Exception as exc:
        if stats is None:
            try:
                write_worker_cycle_stats(
                    "trading_bot_paper_auto_entry", {"errors": 1}, status="error",
                    last_error=type(exc).__name__,
                )
            except Exception as status_exc:
                logger.warning(
                    "[PaperAutoEntry] could not persist failure status: %s",
                    type(status_exc).__name__,
                )
        logger.error("[PaperAutoEntry] cycle failed: %s", type(exc).__name__, exc_info=True)
        raise

def run_market_status_report():
    """Send the 4-hour market status snapshot to Telegram and Bale."""
    try:
        from services.notifier import notify_market_status

        result = notify_market_status()
        logger.info(
            "[MarketStatus] result skipped=%s telegram=%s bale=%s",
            result.get("skipped"),
            result.get("telegram"),
            result.get("bale"),
        )
        return result
    except Exception as exc:
        logger.warning("[MarketStatus] scheduler job failed: %s", type(exc).__name__)
        return {"skipped": "error", "telegram": False, "bale": False}


def main():
    logger.info("🚀 Scheduler worker starting | PID=%s", os.getpid())
    global scheduler_instance, _ws_thread
    scheduler = BlockingScheduler(timezone="UTC")
    scheduler_instance = scheduler

    # ═══════════════════════════════════════════════════════════
    # چرخه ترکیبی
    # ═══════════════════════════════════════════════════════════

    # ۱. اسکالپ (هر ۱ ساعت، دقیقه 0)
    scheduler.add_job(
        run_scalp_scan,
        CronTrigger(minute="0"),
        id="scan_scalp",
        max_instances=1,
        coalesce=True,
    )

    # ۲. سوئینگ (هر ۲ ساعت، دقیقه 15)
    scheduler.add_job(
        run_swing_scan,
        CronTrigger(minute="15", hour="*/2"),
        id="scan_swing",
        max_instances=1,
        coalesce=True,
    )

    # ۳. پوزیشن (هر ۴ ساعت، دقیقه 30)
    scheduler.add_job(
        run_position_scan,
        CronTrigger(minute="30", hour="*/4"),
        id="scan_position",
        max_instances=1,
        coalesce=True,
    )

    # ۴. راستی‌آزمایی (هر 5 دقیقه — فقط سیگنال‌های تایم‌آوت شده)
    scheduler.add_job(
        check_pending_signals,
        IntervalTrigger(minutes=5),
        id="backtest_check",
        max_instances=1,
        coalesce=True,
        kwargs={"trigger": "scheduler"},
    )


    # Background discovery is separate from auto-entry and is observation-only.
    # Both the deployment-level switch and per-session user opt-in are required.
    opportunity_scanner_enabled = settings.TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED
    if opportunity_scanner_enabled:
        scheduler.add_job(
            run_paper_opportunity_scan_cycle,
            IntervalTrigger(minutes=10),
            id="trading_bot_opportunity_scanner",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=120,
        )
        logger.warning(
            "[OpportunityScanner] ENABLED: bounded analysis-only scans; "
            "per-session opt-in required; no paper entries or exchange orders"
        )
    else:
        logger.info(
            "[OpportunityScanner] disabled "
            "(TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED=false)"
        )

    # Paper workers are available by default; actual entries still require explicit per-user opt-in.
    # No live order API exists in this worker.
    paper_auto_entry_worker_enabled = _paper_auto_entry_worker_enabled()
    paper_position_worker_requested = bool(
        settings.TRADING_BOT_PAPER_POSITION_WORKER_ENABLED
    )
    if paper_auto_entry_worker_enabled and not paper_position_worker_requested:
        logger.error(
            "[PaperAutoEntry] not scheduled: TRADING_BOT_PAPER_POSITION_WORKER_ENABLED "
            "must also be true so open paper positions are managed"
        )
        paper_auto_entry_worker_enabled = False
    if paper_auto_entry_worker_enabled:
        scheduler.add_job(
            run_paper_auto_entry_cycle,
            IntervalTrigger(minutes=5),
            id="trading_bot_paper_auto_entry",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=300,
            next_run_time=datetime.now(timezone.utc) + timedelta(seconds=15),
        )
        logger.warning(
            "[PaperAutoEntry] ENABLED: automatic simulated entries only; "
            "requires per-user opt-in and never submits live orders"
        )
    else:
        logger.info("[PaperAutoEntry] disabled (TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED=false)")

    # Paper position manager runs by default and only manages existing paper positions.
    # It never opens new positions or submits exchange orders.
    paper_worker_enabled = bool(settings.TRADING_BOT_PAPER_POSITION_WORKER_ENABLED)
    if paper_worker_enabled:
        # Start a dynamic-only feed after the quote worker discovers open
        # positions. With no open positions, the Scheduler keeps no WS connection.
        scheduler.add_job(
            run_paper_position_management,
            IntervalTrigger(minutes=1),
            id="trading_bot_paper_position_manager",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=30,
        )
        scheduler.add_job(
            run_paper_quote_exit_management,
            IntervalTrigger(seconds=2),
            id="trading_bot_paper_quote_exit_manager",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=5,
        )
        logger.warning(
            "[PaperWorker] ENABLED: managing existing paper positions only; "
            "new entries and live orders remain disabled"
        )
    else:
        logger.info("[PaperWorker] disabled (TRADING_BOT_PAPER_POSITION_WORKER_ENABLED=false)")

    # Read-only Main OCO reconciliation: one ledger order per minute, no exchange writes.
    scheduler.add_job(
        run_main_order_reconciliation_cycle,
        IntervalTrigger(minutes=1),
        id="trading_bot_main_order_reconciler",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=30,
    )

    # پایش سبک Scheduler؛ بدون تغییر در زمان‌بندی اسکن‌ها
    scheduler.add_job(
        scheduler_heartbeat,
        IntervalTrigger(seconds=60),
        id="scheduler_heartbeat",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_listener(
        scheduler_status_listener,
        EVENT_JOB_EXECUTED | EVENT_JOB_ERROR | EVENT_JOB_MISSED | EVENT_JOB_MAX_INSTANCES | EVENT_SCHEDULER_STARTED,
    )

    # Disposable-cache cleanup at 03:20 Tehran; live market and position workers stay active.
    scheduler.add_job(
        run_nightly_cache_maintenance,
        CronTrigger(hour=4, minute=0, timezone=ZoneInfo("Asia/Tehran")),
        id="nightly_cache_maintenance",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
    )

    # بک‌آپ خودکار هر روز ساعت ۰۴:۳۰ به وقت تهران
    scheduler.add_job(
        auto_backup,
        CronTrigger(hour=3, minute=0, timezone=ZoneInfo("Asia/Tehran")),
        id="auto_backup",
        max_instances=1,
        coalesce=True,
    )

    # توی بخش jobs:
    scheduler.add_job(
        cleanup_stale_zibal_payments, "interval", minutes=5, id="cleanup_zibal_payments", max_instances=1, coalesce=True
    )

    scheduler.add_job(
        run_market_status_report,
        CronTrigger(minute="5", hour="*/4", timezone=ZoneInfo("Asia/Tehran")),
        id="market_status_report",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=600,
    )

    logger.info("✅ Registered jobs: %s", [j.id for j in scheduler.get_jobs()])
    logger.info("⏰ Scheduler worker is running. Press Ctrl+C to stop.")

    previous_sigterm_handler = signal.getsignal(signal.SIGTERM)
    signal.signal(signal.SIGTERM, _handle_scheduler_sigterm)
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("👋 Scheduler worker stopping")
        raise
    finally:
        # Drain scheduled jobs before releasing shared process resources.
        try:
            if getattr(scheduler, "running", False):
                scheduler.shutdown(wait=True)
        except Exception as exc:
            logger.warning(
                "[Scheduler] shutdown failed: %s", type(exc).__name__, exc_info=True,
            )

        # The standalone scheduler owns a dedicated WS event-loop thread and
        # its own SQLAlchemy pool; both must be released on every exit path.
        try:
            from core.nobitex_ws import stop_nobitex_ws_background_thread

            if not stop_nobitex_ws_background_thread(timeout=5.0):
                logger.warning("[NobitexWS] scheduler feed did not stop cleanly")
        except Exception as exc:
            logger.warning(
                "[NobitexWS] scheduler feed cleanup failed: %s",
                type(exc).__name__,
                exc_info=True,
            )
        try:
            from api.database import engine

            engine.dispose()
        except Exception as exc:
            logger.warning(
                "[Database] scheduler engine disposal failed: %s",
                type(exc).__name__,
                exc_info=True,
            )
        _ws_thread = None
        scheduler_instance = None
        signal.signal(signal.SIGTERM, previous_sigterm_handler)


if __name__ == "__main__":
    main()
