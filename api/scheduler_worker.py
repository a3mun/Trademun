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
import os
import gzip
import shutil
import sqlite3
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from services.payment_cleanup import cleanup_stale_zibal_payments

# ایمپورت‌های پایه
from api.config import settings
from api.scheduler import check_pending_signals
from services.analyzer_service import analyze

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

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
    """اسکن سوئینگ — هر ۲ ساعت"""
    logger.info("[Scan:Swing] شروع...")
    symbols = [s for s in FIXED_SYMBOLS if s["source"] in ("nobitex", "bitpin")]
    aggressive_tfs = ["۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه"]
    conservative_tfs = ["۱ ساعت", "روزانه"]

    count = 0
    for sym in symbols:
        for tf in aggressive_tfs:
            try:
                analyze(
                    ticker=sym["ticker"],
                    source=sym["source"],
                    tf_name=tf,
                    market_type="futures",
                    risk_profile="aggressive",
                    strategy="swing",
                    ticker_name=sym["name"],
                    skip_record=False,
                )
                count += 1
            except Exception as e:
                logger.debug(f"[Scan:Swing:agg] {sym['ticker']} {tf}: {e!r}")
        for tf in conservative_tfs:
            try:
                analyze(
                    ticker=sym["ticker"],
                    source=sym["source"],
                    tf_name=tf,
                    market_type="futures",
                    risk_profile="conservative",
                    strategy="swing",
                    ticker_name=sym["name"],
                    skip_record=False,
                )
                count += 1
            except Exception as e:
                logger.debug(f"[Scan:Swing:cons] {sym['ticker']} {tf}: {e!r}")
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


def auto_backup():
    """بک‌آپ خودکار روزانه؛ نگهداری حداکثر ۶۰ روز."""
    from api.database import engine, BASE_DIR

    tehran_tz = ZoneInfo("Asia/Tehran")
    timestamp = datetime.now(tehran_tz).strftime("%Y%m%d_%H%M%S")
    backup_dir = BASE_DIR / "data" / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    is_sqlite_db = engine.url.drivername.startswith("sqlite")

    raw_path = None
    gz_path = None
    try:
        if is_sqlite_db:
            db_path = BASE_DIR / "data" / "trademun.db"
            if not db_path.exists():
                raise FileNotFoundError(f"SQLite database not found: {db_path}")
            raw_path = backup_dir / f"temp_auto_{timestamp}.db"
            # SQLite online backup API produces a consistent snapshot while writes continue.
            source_db = sqlite3.connect(str(db_path))
            target_db = sqlite3.connect(str(raw_path))
            try:
                source_db.backup(target_db)
            finally:
                target_db.close()
                source_db.close()
            ext = "db"
        else:
            raw_path = backup_dir / f"temp_auto_{timestamp}.sql"
            user = engine.url.username
            dbname = engine.url.database
            cmd = ["pg_dump", "-U", str(user)]
            if engine.url.host:
                cmd += ["-h", str(engine.url.host)]
            if engine.url.port:
                cmd += ["-p", str(engine.url.port)]
            cmd.append(str(dbname))
            env = os.environ.copy()
            if engine.url.password:
                env["PGPASSWORD"] = str(engine.url.password)
            with open(raw_path, "wb") as dump_out:
                result = subprocess.run(
                    cmd, stdout=dump_out, env=env, timeout=900, check=False
                )
            if result.returncode != 0:
                raise RuntimeError("pg_dump failed")
            ext = "sql"

        gz_path = backup_dir / f"Trademun_Backup_{timestamp}.{ext}.gz"
        with open(raw_path, "rb") as f_in:
            with gzip.open(gz_path, "wb") as f_out:
                shutil.copyfileobj(f_in, f_out)
        if not gz_path.exists() or gz_path.stat().st_size == 0:
            raise RuntimeError("Backup archive is empty")

        raw_path.unlink(missing_ok=True)

        # Remove only Trademun backup archives older than 60 days, and only after
        # a new backup has been written successfully.
        cutoff = datetime.now(tehran_tz).timestamp() - (60 * 86400)
        removed = 0
        for old_backup in backup_dir.glob("Trademun_Backup_*.gz"):
            if old_backup == gz_path:
                continue
            try:
                if old_backup.stat().st_mtime < cutoff:
                    old_backup.unlink()
                    removed += 1
            except OSError as cleanup_error:
                logger.warning(
                    "[AutoBackup] Could not remove old backup %s: %s",
                    old_backup.name,
                    cleanup_error,
                )

        logger.info(
            "[AutoBackup] ✅ Backup created: %s | old backups removed: %s",
            gz_path.name,
            removed,
        )
    except Exception as e:
        logger.error(f"[AutoBackup] ❌ خطا: {e}", exc_info=True)
        if raw_path and raw_path.exists():
            raw_path.unlink(missing_ok=True)
        if gz_path and gz_path.exists():
            gz_path.unlink(missing_ok=True)


def main():
    logger.info("🚀 Scheduler worker starting | PID=%s", os.getpid())
    scheduler = BlockingScheduler(timezone="UTC")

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

    # بک‌آپ خودکار هر روز ساعت ۰۴:۳۰ به وقت تهران
    scheduler.add_job(
        auto_backup,
        CronTrigger(hour=4, minute=30, timezone=ZoneInfo("Asia/Tehran")),
        id="auto_backup",
        max_instances=1,
        coalesce=True,
    )

    # توی بخش jobs:
    scheduler.add_job(
        cleanup_stale_zibal_payments, "interval", minutes=5, id="cleanup_zibal_payments"
    )

    logger.info("✅ Registered jobs: %s", [j.id for j in scheduler.get_jobs()])
    logger.info("⏰ Scheduler worker is running. Press Ctrl+C to stop.")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("👋 Scheduler worker stopping")
        raise


if __name__ == "__main__":
    main()
