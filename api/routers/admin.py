"""
api/routers/admin.py
"""

import logging
import shutil
import io
import subprocess
import os
import gzip
import threading
import time
import sys
import re
import gc
import json
from decimal import Decimal, InvalidOperation
from api.models import SignalLog, SiteStatsOverride, SiteSetting, User, SiteTrafficDaily, SiteTrafficSourceDaily, SiteTrafficVisitorDaily
from fastapi import Body
from datetime import datetime, timezone
from api.plans import BOT_ADDON_PLAN_ID, BOT_BUNDLE_PLAN_MAP, PLANS, calculate_new_end_date
from sqlalchemy import func
from pathlib import Path
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import jdatetime
from services.subscription_service import (
    activate_or_reserve_subscription,
    sync_subscription_status,
)
from typing import Optional
from pydantic import BaseModel
from sqlalchemy import text
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from fastapi.responses import FileResponse, StreamingResponse
from sqlmodel import Session, select

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from api.config import BASE_DIR, settings
from api.database import get_session, engine, is_sqlite
from api.auth import is_valid_phone, normalize_phone, require_admin
from api.models import (
    User,
    Subscription,
    PaymentRequest,
    TradingBotPaperSession,
    TradingBotPaperPosition,
    TradingBotPaperEvent,
    TradingBotPaperFill,
    TradingBotPaperCostEvent,
    Ticket,
    TicketMessage,
    RefundRequest,
    ExtensionDownloadLog,
    SubscriptionLog,
)
from api.plans import PLANS
from services.sms import send_subscription_activated_sms
from services.backup import is_valid_backup_filename, resolve_backup_file

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin"])


def _to_jalali_str(dt: datetime | None, include_time: bool = False) -> str:
    """تبدیل تاریخ میلادی به شمسی (تهران)"""
    if not dt:
        return "—"
    try:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        tehran_dt = dt.astimezone(ZoneInfo("Asia/Tehran"))
        j = jdatetime.datetime.fromgregorian(datetime=tehran_dt)
        if include_time:
            return j.strftime("%Y/%m/%d %H:%M")
        return j.strftime("%Y/%m/%d")
    except Exception:
        return "—"


MAINTENANCE_FLAG = BASE_DIR / "data" / "maintenance.flag"


def _main_admin_phone() -> str | None:
    """اولین شماره معتبر در ADMIN_PHONES مدیر اصلی است؛ در نبود آن دسترسی مسدود می‌ماند."""
    configured = (settings.ADMIN_PHONES or "").split(",")
    for item in configured:
        phone = normalize_phone(item.strip())
        if is_valid_phone(phone):
            return phone
    return None


def _is_main_admin(user: User | None) -> bool:
    primary_phone = _main_admin_phone()
    return bool(
        user
        and primary_phone
        and normalize_phone(user.phone) == primary_phone
    )


def _require_main_admin(admin: User) -> None:
    """محدودسازی عملیات حساس به مدیر اصلی؛ در نبود تنظیم معتبر fail-closed است."""
    if not _is_main_admin(admin):
        raise HTTPException(
            status_code=403, detail="این عملیات فقط در اختیار مدیر اصلی است"
        )


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _subscription_status_for_dates(
    sub: Subscription, now: datetime | None = None
) -> str:
    now = _as_utc(now or datetime.now(timezone.utc))
    start = _as_utc(sub.start_date)
    end = _as_utc(sub.end_date)
    if end and end <= now:
        return "expired"
    if start and start > now:
        return "reserved"
    if sub.status == "reserved":
        return "reserved" if start and start > now else "active"
    if sub.status == "expired":
        # Legacy adjust-days could mark all active rows expired while their
        # valid date interval remained in the future.
        return "active" if (end is not None and end > now) else "expired"
    if sub.status != "active":
        return "expired"
    return "active"


def _representative_subscription_from_rows(
    rows: list[Subscription], now: datetime | None = None
) -> Subscription | None:
    """Prefer a valid active subscription over a newer reservation."""
    now = _as_utc(now or datetime.now(timezone.utc))
    base_rows = [s for s in rows if s.plan != BOT_ADDON_PLAN_ID]
    active = [
        s
        for s in base_rows
        if s.status == "active"
        and (_as_utc(s.start_date) is None or _as_utc(s.start_date) <= now)
        and (_as_utc(s.end_date) is None or _as_utc(s.end_date) > now)
    ]
    paid_active = [s for s in active if s.plan != "free"]
    if paid_active:
        active = paid_active
    if active:
        return max(active, key=lambda s: (_as_utc(s.start_date) or now, s.id or 0))
    recoverable_expired = [
        s
        for s in base_rows
        if s.status == "expired"
        and (_as_utc(s.start_date) is None or _as_utc(s.start_date) <= now)
        and _as_utc(s.end_date) is not None
        and _as_utc(s.end_date) > now
    ]
    if recoverable_expired:
        return max(
            recoverable_expired, key=lambda s: (_as_utc(s.start_date) or now, s.id or 0)
        )
    due_reserved = [
        s
        for s in base_rows
        if s.status == "reserved"
        and (_as_utc(s.start_date) is None or _as_utc(s.start_date) <= now)
        and (_as_utc(s.end_date) is None or _as_utc(s.end_date) > now)
    ]
    if due_reserved:
        return min(
            due_reserved, key=lambda s: (_as_utc(s.start_date) or now, s.id or 0)
        )
    reserved = [
        s
        for s in base_rows
        if s.status == "reserved"
        and (_as_utc(s.start_date) or now) > now
        and (_as_utc(s.end_date) is None or _as_utc(s.end_date) > now)
    ]
    if reserved:
        return min(reserved, key=lambda s: (_as_utc(s.start_date) or now, s.id or 0))
    return max(
        base_rows,
        key=lambda s: (
            _as_utc(s.created_at) or datetime.min.replace(tzinfo=timezone.utc),
            s.id or 0,
        ),
        default=None,
    )


def _get_representative_subscription(
    session: Session, user_id: int, now: datetime | None = None
) -> Subscription | None:
    rows = session.exec(
        select(Subscription).where(Subscription.user_id == user_id)
    ).all()
    return _representative_subscription_from_rows(rows, now)


def _calc_sub_status(sub: Subscription | None, is_admin: bool) -> tuple[str, bool]:
    if is_admin:
        return "admin", True
    if not sub:
        return "free", False
    status = _subscription_status_for_dates(sub)
    if status == "reserved":
        return "reserved", False
    if status != "active":
        return "expired", False
    if sub.plan == "free":
        return "free_active", True
    return "active", True


def _resolve_target_subscription(
    session: Session, user_id: int, sub_id: int | None
) -> Subscription | None:
    if sub_id is not None:
        sub = session.get(Subscription, sub_id)
        if not sub or sub.user_id != user_id:
            raise HTTPException(status_code=404, detail="اشتراک موردنظر یافت نشد")
        return sub

    rows = session.exec(
        select(Subscription).where(Subscription.user_id == user_id)
    ).all()
    if len(rows) > 1:
        raise HTTPException(
            status_code=400,
            detail="برای جلوگیری از تغییر اشتباه، شناسه اشتراک موردنظر را مشخص کنید",
        )
    return rows[0] if rows else None


# ═══════════════════════════════════════════════════════════
# حالت تعمیرات (Maintenance Mode)
# ═══════════════════════════════════════════════════════════
@router.get("/maintenance")
async def get_maintenance_status(admin: User = Depends(require_admin)):
    return {"is_maintenance": MAINTENANCE_FLAG.exists()}


@router.post("/maintenance/enable")
async def enable_maintenance(admin: User = Depends(require_admin)):
    _require_main_admin(admin)
    MAINTENANCE_FLAG.parent.mkdir(parents=True, exist_ok=True)
    MAINTENANCE_FLAG.touch()
    return {"ok": True, "message": "حالت تعمیرات فعال شد."}


@router.post("/maintenance/disable")
async def disable_maintenance(admin: User = Depends(require_admin)):
    _require_main_admin(admin)
    if MAINTENANCE_FLAG.exists():
        MAINTENANCE_FLAG.unlink()
    return {"ok": True, "message": "حالت تعمیرات غیرفعال شد."}


# ═══════════════════════════════════════════════════════════
# وضعیت سیستم و مانیتورینگ فقط‌خواندنی (بدون نیاز به سرویس خارجی)
# ═══════════════════════════════════════════════════════════
@router.get("/system-health")
async def get_system_health(
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    """گزارش سبک سلامت API، دیتابیس، حافظه و دیسک؛ فقط‌خواندنی."""

    def read_int(path: str):
        try:
            value = Path(path).read_text().strip()
            return int(value) if value and value != "max" else None
        except (OSError, ValueError):
            return None

    # اولویت با محدودیت واقعی کانتینر در cgroup v2 است.
    mem_limit = read_int("/sys/fs/cgroup/memory.max")
    mem_used = read_int("/sys/fs/cgroup/memory.current")
    if mem_limit is None:
        mem_limit = read_int("/sys/fs/cgroup/memory/memory.limit_in_bytes")
        mem_used = read_int("/sys/fs/cgroup/memory/memory.usage_in_bytes")

    if mem_limit is None or mem_limit > (1 << 60):
        try:
            meminfo = Path("/proc/meminfo").read_text()
            values = {
                key: int(value) * 1024
                for key, value in re.findall(
                    r"^(MemTotal|MemAvailable):\s+(\d+)\s+kB", meminfo, re.M
                )
            }
            mem_limit = values.get("MemTotal")
            mem_used = (
                max(0, mem_limit - values.get("MemAvailable", mem_limit))
                if mem_limit is not None
                else None
            )
            memory_scope = "host"
        except OSError:
            memory_scope = "unavailable"
    else:
        memory_scope = "container"

    if "memory_scope" not in locals():
        memory_scope = "container"

    disk = shutil.disk_usage("/")
    db_ok = False
    db_error = None
    try:
        session.execute(text("SELECT 1"))
        db_ok = True
    except Exception as exc:
        db_error = type(exc).__name__
        session.rollback()

    process_rss = None
    try:
        status_text = Path("/proc/self/status").read_text()
        match = re.search(r"^VmRSS:\s+(\d+)\s+kB", status_text, re.M)
        if match:
            process_rss = int(match.group(1)) * 1024
    except OSError:
        pass

    uptime_seconds = None
    try:
        uptime_seconds = float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        pass

    try:
        load_average = list(os.getloadavg())
    except (AttributeError, OSError):
        load_average = None

    backup_dir = BASE_DIR / "data" / "backups"
    backup_files = (
        list(backup_dir.glob("Trademun_Backup_*.gz")) if backup_dir.exists() else []
    )
    latest_backup = max(
        backup_files, key=lambda item: item.stat().st_mtime, default=None
    )
    latest_backup_age = (
        max(0, int(time.time() - latest_backup.stat().st_mtime))
        if latest_backup
        else None
    )

    scheduler_status = None
    scheduler_status_path = BASE_DIR / "data" / "scheduler_status.json"
    try:
        if scheduler_status_path.is_file():
            scheduler_status = json.loads(scheduler_status_path.read_text(encoding="utf-8"))
            heartbeat = datetime.fromisoformat(scheduler_status["heartbeat_at"])
            if heartbeat.tzinfo is None:
                heartbeat = heartbeat.replace(tzinfo=timezone.utc)
            scheduler_status["heartbeat_age_seconds"] = max(
                0, int((datetime.now(timezone.utc) - heartbeat).total_seconds())
            )
            scheduler_status["healthy"] = scheduler_status["heartbeat_age_seconds"] <= 180
        else:
            scheduler_status = {"healthy": False, "heartbeat_age_seconds": None, "jobs": []}
    except (OSError, ValueError, KeyError, TypeError):
        scheduler_status = {"healthy": False, "heartbeat_age_seconds": None, "jobs": []}

    notification_channels = {
        "telegram_configured": bool(settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID),
        "bale_configured": bool(settings.BALE_BOT_TOKEN and settings.BALE_CHAT_ID),
        "sending_enabled": str(settings.DISABLE_NOTIFICATIONS).lower() not in ("1", "true", "yes", "on"),
    }

    try:
        from services.cache import (
            data_cache, analysis_cache, quote_cache, negative_cache_stats
        )
        cache_stats = {
            "market_data": data_cache.size(),
            "analysis": analysis_cache.size(),
            "quotes": quote_cache.size(),
            **negative_cache_stats(),
        }
    except Exception:
        cache_stats = None

    checks = {
        "api": {"ok": True, "label": "API"},
        "database": {"ok": db_ok, "label": "دیتابیس", "error": db_error},
        "disk": {"ok": disk.free > 512 * 1024 * 1024, "label": "فضای دیسک"},
        "backup": {
            "ok": latest_backup_age is not None and latest_backup_age < 7 * 86400,
            "label": "بک‌آپ",
        },
        "scheduler": {"ok": bool(scheduler_status and scheduler_status.get("healthy")), "label": "Scheduler"},
        "notifications": {"ok": notification_channels["telegram_configured"] and notification_channels["bale_configured"] and notification_channels["sending_enabled"], "label": "تنظیمات پیام‌رسان‌ها"},
    }
    return {
        "ok": db_ok and checks["disk"]["ok"],
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "maintenance": MAINTENANCE_FLAG.exists(),
        "checks": checks,
        "memory": {
            "used_bytes": mem_used,
            "limit_bytes": mem_limit,
            "percent": (
                round(mem_used * 100 / mem_limit, 1)
                if mem_used is not None and mem_limit
                else None
            ),
            "scope": memory_scope,
        },
        "disk": {
            "total_bytes": disk.total,
            "used_bytes": disk.used,
            "free_bytes": disk.free,
            "percent": round(disk.used * 100 / disk.total, 1) if disk.total else None,
        },
        "process": {"rss_bytes": process_rss},
        "caches": cache_stats,
        "scheduler": scheduler_status,
        "notifications": notification_channels,
        "host": {
            "uptime_seconds": (
                int(uptime_seconds) if uptime_seconds is not None else None
            ),
            "load_average": load_average,
            "cpu_count": os.cpu_count(),
        },
        "backups": {
            "count": len(backup_files),
            "latest_name": latest_backup.name if latest_backup else None,
            "latest_age_seconds": latest_backup_age,
            "total_bytes": sum(item.stat().st_size for item in backup_files),
        },
        "scope_note": "شاخص‌های حافظه/دیسک و load بر اساس محیطی هستند که API در آن اجرا می‌شود؛ وضعیت سایر کانتینرها و CPU لحظه‌ای از این endpoint قابل مشاهده نیست.",
    }


@router.post("/memory/cleanup")
async def cleanup_expired_memory(admin: User = Depends(require_admin)):
    """Remove expired cache entries only; preserve active caches and running work."""
    _require_main_admin(admin)

    def read_memory():
        try:
            status = Path("/proc/self/status").read_text()
            match = re.search(r"^VmRSS:\s+(\d+)\s+kB", status, re.M)
            return int(match.group(1)) * 1024 if match else None
        except OSError:
            return None

    before_rss = read_memory()
    from services.cache import cleanup_expired_caches

    cache_report = cleanup_expired_caches()
    collected = gc.collect()
    after_rss = read_memory()
    return {
        "ok": True,
        "message": "فقط ورودی‌های منقضی‌شده پاک‌سازی شدند؛ داده‌های فعال دست‌نخورده ماندند.",
        "cache": cache_report,
        "garbage_collected": collected,
        "process_rss_before_bytes": before_rss,
        "process_rss_after_bytes": after_rss,
        "rss_change_bytes": (
            after_rss - before_rss
            if before_rss is not None and after_rss is not None else None
        ),
    }


# ═══════════════════════════════════════════════════════════
# ۱. بک‌آپ
# ═══════════════════════════════════════════════════════════
@router.get("/backup")
async def backup_database(admin: User = Depends(require_admin)):
    _require_main_admin(admin)
    from services.backup import create_compressed_database_backup

    now_tehran = datetime.now(ZoneInfo("Asia/Tehran"))
    timestamp = now_tehran.strftime("%Y%m%d_%H%M%S")
    backup_dir = BASE_DIR / "data" / "backups"
    try:
        archive_path = create_compressed_database_backup(
            BASE_DIR, backup_dir, engine, is_sqlite, timestamp
        )
        return {
            "ok": True,
            "name": archive_path.name,
            "size": archive_path.stat().st_size,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as exc:
        logger.exception("Manual database backup failed")
        raise HTTPException(status_code=500, detail=f"خطای بک‌آپ: {type(exc).__name__}")


@router.post("/backups/restore")
async def restore_backup(
    file: UploadFile = File(...), admin: User = Depends(require_admin)
):
    _require_main_admin(admin)
    from api.database import is_sqlite
    import gzip, shutil, os, threading, time, sys

    if not is_sqlite:
        raise HTTPException(
            status_code=400,
            detail="بازیابی روی سرور (PostgreSQL) از پنل ادمین غیرفعال است. لطفاً از راهنمای SSH استفاده کنید.",
        )

    content = await file.read()
    raw_data = gzip.decompress(content)
    db_path = BASE_DIR / "data" / "trademun.db"

    if db_path.exists():
        shutil.copy2(db_path, BASE_DIR / "data" / "trademun_before_restore.db")
    with open(db_path, "wb") as f:
        f.write(raw_data)

    def restart():
        time.sleep(2)
        sys.exit(1)

    threading.Thread(target=restart, daemon=True).start()

    return {"ok": True, "message": "بازیابی SQLite انجام شد."}


# ═══════════════════════════════════════════════════════════
# ۳. لیست و حذف بک‌آپ‌ها
# ═══════════════════════════════════════════════════════════
@router.get("/backups")
async def list_backups(admin: User = Depends(require_admin)):
    _require_main_admin(admin)
    backup_dir = BASE_DIR / "data" / "backups"
    files = []
    if backup_dir.is_dir():
        for item in backup_dir.iterdir():
            if not is_valid_backup_filename(item.name) or item.is_symlink():
                continue
            try:
                resolved = resolve_backup_file(backup_dir, item.name)
                stat_result = resolved.stat()
            except (OSError, ValueError):
                continue
            files.append(
                {
                    "name": item.name,
                    "size": stat_result.st_size,
                    "created_at": datetime.fromtimestamp(stat_result.st_mtime).isoformat(),
                }
            )
    files.sort(key=lambda x: x["created_at"], reverse=True)
    return {"ok": True, "items": files}


@router.get("/backups/{name}/download")
async def download_backup(name: str, admin: User = Depends(require_admin)):
    _require_main_admin(admin)
    backup_dir = BASE_DIR / "data" / "backups"
    try:
        file_path = resolve_backup_file(backup_dir, name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="فایل یافت نشد")
    except (OSError, ValueError):
        raise HTTPException(status_code=400, detail="نام یا مسیر فایل بک‌آپ نامعتبر است")
    return FileResponse(
        path=file_path,
        filename=name,
        media_type="application/gzip",
    )


class DeleteBackupsRequest(BaseModel):
    names: list[str]


@router.post("/backups/delete")
async def delete_backups(
    req: DeleteBackupsRequest, admin: User = Depends(require_admin)
):
    _require_main_admin(admin)
    backup_dir = BASE_DIR / "data" / "backups"
    if not req.names:
        return {"ok": True, "message": "هیچ بک‌آپی انتخاب نشده است", "deleted": []}
    if len(req.names) > 100:
        raise HTTPException(status_code=400, detail="حداکثر ۱۰۰ فایل در هر درخواست مجاز است")

    # Validate every requested file before deleting anything (all-or-nothing).
    if len(set(req.names)) != len(req.names):
        raise HTTPException(status_code=400, detail="نام فایل تکراری است")
    try:
        files_to_delete = [
            (name, resolve_backup_file(backup_dir, name)) for name in req.names
        ]
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="یکی از فایل‌های بک‌آپ یافت نشد")
    except (OSError, ValueError):
        raise HTTPException(status_code=400, detail="نام یا مسیر فایل بک‌آپ نامعتبر است")

    deleted = []
    for name, file_path in files_to_delete:
        file_path.unlink()
        deleted.append(name)
    return {"ok": True, "message": f"{len(deleted)} بک‌آپ حذف شد", "deleted": deleted}


# ═══════════════════════════════════════════════════════════
# ۴. افزودن دستی کاربر
# ═══════════════════════════════════════════════════════════
@router.post("/users/add")
async def add_user_manually(
    phone: str,
    full_name: str,
    plan: str = "free",
    days: int = 0,
    send_sms: bool = True,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    if plan == BOT_ADDON_PLAN_ID or plan in BOT_BUNDLE_PLAN_MAP:
        raise HTTPException(status_code=400, detail="افزونه ربات را نمی‌توان به‌عنوان پلن پایه دستی ثبت کرد")

    existing = session.exec(select(User).where(User.phone == phone)).first()
    if existing:
        raise HTTPException(
            status_code=400, detail="کاربری با این شماره قبلاً ثبت‌نام کرده است."
        )

    now = datetime.now(timezone.utc)
    new_user = User(phone=phone, full_name=full_name, created_at=now, is_active=True)
    session.add(new_user)
    session.commit()
    session.refresh(new_user)

    if plan != "free" and days > 0:
        plan_info = PLANS.get(plan)
        if not plan_info:
            raise HTTPException(status_code=400, detail="پلن نامعتبر است")
        end_date = now + timedelta(days=days)
        sub = Subscription(
            user_id=new_user.id,
            plan=plan,
            start_date=now,
            end_date=end_date,
            status="active",
        )
        session.add(sub)
        session.commit()
        if send_sms:
            try:
                send_subscription_activated_sms(phone, plan_info["title"], end_date)
            except Exception:
                pass

    return {"ok": True, "message": f"کاربر {phone} با موفقیت اضافه شد."}


# ═══════════════════════════════════════════════════════════
# ۵. خروجی اکسل
# ═══════════════════════════════════════════════════════════
@router.get("/users/excel")
async def export_users_excel(
    admin: User = Depends(require_admin), session: Session = Depends(get_session)
):
    users = session.exec(select(User)).all()
    wb = Workbook()
    ws = wb.active
    ws.title = "کاربران تریدمون"
    ws.sheet_view.rightToLeft = True
    headers = [
        "شماره موبایل",
        "نام",
        "ایمیل",
        "رمز (فعال/غیرفعال)",
        "نقش",
        "تاریخ عضویت",
        "آخرین ورود",
        "آخرین IP",
        "پلن فعلی",
        "تاریخ انقضا",
        "وضعیت",
        "تاریخچه پلن‌ها",
        "تاریخچه پرداخت‌ها",
    ]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(name="Arial", bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="14213D")
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for u in users:
        sub = _get_representative_subscription(session, u.id)
        subs = session.exec(
            select(Subscription)
            .where(Subscription.user_id == u.id)
            .order_by(Subscription.created_at.asc())
        ).all()
        payments = session.exec(
            select(PaymentRequest)
            .where(PaymentRequest.user_id == u.id)
            .order_by(PaymentRequest.created_at.asc())
        ).all()
        status_text, _ = _calc_sub_status(sub, u.is_admin)
        status_fa = {
            "active": "فعال",
            "expired": "منقضی",
            "free_active": "رایگان (فعال)",
            "free": "بدون اشتراک",
            "admin": "مدیر",
        }.get(status_text, "نامشخص")
        subs_history = " | ".join(
            [
                f"{s.plan} ({_to_jalali_str(s.start_date)} تا {_to_jalali_str(s.end_date) if s.end_date else 'نامحدود'})"
                for s in subs
            ]
        )
        pay_history = " | ".join(
            [
                f"{p.plan} ({p.amount} تومان، {p.status}, {_to_jalali_str(p.created_at)})"
                for p in payments
            ]
        )
        ws.append(
            [
                u.phone,
                u.full_name or "نامشخص",
                u.email or "ثبت نشده",
                "تعیین شده" if u.hashed_password else "تعیین نشده",
                "مدیر" if u.is_admin else "کاربر",
                _to_jalali_str(u.created_at),
                _to_jalali_str(u.last_login, include_time=True),
                u.last_ip or "نامشخص",
                "نامحدود" if u.is_admin else (sub.plan if sub else "بدون اشتراک"),
                (
                    "نامحدود"
                    if u.is_admin
                    else (
                        _to_jalali_str(sub.end_date)
                        if sub and sub.end_date
                        else "نامشخص"
                    )
                ),
                status_fa,
                subs_history or "ندارد",
                pay_history or "ندارد",
            ]
        )
    for column in ws.columns:
        max_length = max(len(str(cell.value or "")) for cell in column)
        ws.column_dimensions[get_column_letter(column[0].column)].width = min(
            max(max_length + 4, 14), 35
        )
    ws.row_dimensions[1].height = 28
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    timestamp = datetime.now().strftime("%Y-%m-%d")
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="trademun-users-{timestamp}.xlsx"'
        },
    )


# ═══════════════════════════════════════════════════════════
# ۶. لیست کاربران
# ═══════════════════════════════════════════════════════════
@router.get("/users")
async def list_users(
    admin: User = Depends(require_admin), session: Session = Depends(get_session)
):
    from api.models import ExtensionDownloadLog
    from sqlalchemy import func

    users = session.exec(select(User).order_by(User.created_at.desc())).all()
    user_ids = [u.id for u in users if u.id is not None]
    subscriptions_by_user: dict[int, list[Subscription]] = {}
    download_counts: dict[int, int] = {}
    if user_ids:
        all_subscriptions = session.exec(
            select(Subscription).where(Subscription.user_id.in_(user_ids))
        ).all()
        for sub_row in all_subscriptions:
            subscriptions_by_user.setdefault(sub_row.user_id, []).append(sub_row)
        download_rows = session.exec(
            select(ExtensionDownloadLog.user_id, func.count())
            .where(ExtensionDownloadLog.user_id.in_(user_ids))
            .group_by(ExtensionDownloadLog.user_id)
        ).all()
        download_counts = {
            int(uid): int(count) for uid, count in download_rows if uid is not None
        }

    result = []
    now = datetime.now(timezone.utc)
    tehran_today = now.astimezone(ZoneInfo("Asia/Tehran")).date()
    for u in users:
        last_seen = u.last_seen_at
        if last_seen is not None and last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=timezone.utc)
        online_today = (
            last_seen is not None
            and last_seen.astimezone(ZoneInfo("Asia/Tehran")).date() == tehran_today
        )
        user_subscriptions = subscriptions_by_user.get(u.id, [])
        bot_active = any(
            row.plan == BOT_ADDON_PLAN_ID
            and row.status == "active"
            and row.end_date is not None
            and (row.start_date is None or (row.start_date.replace(tzinfo=timezone.utc) if row.start_date.tzinfo is None else row.start_date) <= now)
            and (row.end_date.replace(tzinfo=timezone.utc) if row.end_date.tzinfo is None else row.end_date) > now
            for row in user_subscriptions
        )
        sub = _representative_subscription_from_rows(
            subscriptions_by_user.get(u.id, [])
        )
        status_text, is_active = _calc_sub_status(sub, u.is_admin)
        has_downloaded = download_counts.get(u.id, 0) > 0

        result.append(
            {
                "id": u.id,
                "phone": u.phone,
                "full_name": u.full_name or "نامشخص",
                "is_admin": u.is_admin,
                "created_at": u.created_at.isoformat() if u.created_at else None,
                "last_login": u.last_login.isoformat() if u.last_login else None,
                "last_seen_at": u.last_seen_at.isoformat() if u.last_seen_at else None,
                "online_today": online_today,
                "last_ip": u.last_ip or "نامشخص",
                "last_user_agent": u.last_user_agent or "نامشخص",
                "plan": (
                    "نامحدود (مدیر)"
                    if u.is_admin
                    else (sub.plan if sub else "بدون اشتراک")
                ),
                "end_date": (
                    None
                    if u.is_admin
                    else (sub.end_date.isoformat() if sub and sub.end_date else None)
                ),
                "sub_status": status_text,
                "is_active_sub": is_active,
                "extension_downloaded": has_downloaded,
                "trading_bot_active": bool(u.is_admin or bot_active),
                "is_active": u.is_active,
            }
        )

    return {"ok": True, "items": result}


# ═══════════════════════════════════════════════════════════
# ۷. جزئیات کاربر
# ═══════════════════════════════════════════════════════════
@router.get("/users/{user_id}/details")
async def get_user_details(
    user_id: int,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")

    if sync_subscription_status(session, user_id):
        session.commit()

    subs = session.exec(
        select(Subscription)
        .where(Subscription.user_id == user_id)
        .order_by(Subscription.created_at.desc())
    ).all()
    subs_list = [
        {
            "id": s.id,
            "plan": s.plan,
            "start": s.start_date.isoformat(),
            "end": s.end_date.isoformat() if s.end_date else None,
            "status": s.status,
        }
        for s in subs
    ]

    payments = session.exec(
        select(PaymentRequest)
        .where(PaymentRequest.user_id == user_id)
        .order_by(PaymentRequest.created_at.desc())
    ).all()

    # 🔴 دریافت قیمت‌های جدید از جدول PricingSettings
    pricing_settings = session.exec(select(PricingSettings)).all()
    pricing_map = {s.plan_id: s.price for s in pricing_settings}

    # 🔴 محاسبه جمع‌بندی مالی
    total_paid = sum(
        p.amount
        for p in payments
        if p.status == "approved" and p.payment_method != "refund"
    )
    total_refunded = sum(
        p.amount
        for p in payments
        if p.status == "approved" and p.payment_method == "refund"
    )
    net_balance = total_paid - total_refunded

    pay_list = [
        {
            "id": p.id,
            "plan": p.plan,
            "amount": p.amount,
            "status": p.status,
            "payment_method": p.payment_method,
            "created_at": p.created_at.isoformat(),
            "note": p.receipt_note,
            # 🔴 استفاده از قیمت جدید (اگر در جدول نبود، از PLANS قدیمی)
            "plan_price": p.plan_price_at_purchase
            or pricing_map.get(p.plan, PLANS.get(p.plan, {}).get("price", 0)),
            "zibal_ref_id": p.zibal_ref_id,  # 🔴 اضافه شد
            "zibal_track_id": p.zibal_track_id,  # 🔴 اضافه شد
        }
        for p in payments
    ]

    subscription_logs = session.exec(
        select(SubscriptionLog)
        .where(SubscriptionLog.user_id == user_id)
        .order_by(SubscriptionLog.created_at.desc())
    ).all()

    return {
        "ok": True,
        "user": {
            "id": user.id,
            "phone": user.phone,
            "full_name": user.full_name,
            "created_at": user.created_at.isoformat(),
            "last_login": user.last_login.isoformat() if user.last_login else None,
            "last_seen_at": user.last_seen_at.isoformat() if user.last_seen_at else None,
            "last_ip": user.last_ip,
            "last_user_agent": user.last_user_agent,
            "is_active": user.is_active,
        },
        "subscriptions": subs_list,
        "payments": pay_list,
        "total_paid": total_paid,
        "total_refunded": total_refunded,
        "net_balance": net_balance,
        "subscription_logs": [
            {
                "id": log.id,
                "admin_phone": log.admin_phone,
                "action_type": log.action_type,
                "description": log.description,
                "created_at": log.created_at.isoformat(),
            }
            for log in subscription_logs
        ],
    }


# ═══════════════════════════════════════════════════════════
# ۸. تغییر پلن دستی (با منطق جدید تاریخ)
# ═══════════════════════════════════════════════════════════
@router.post("/users/{user_id}/change-plan")
async def change_user_plan(
    user_id: int,
    plan: str,
    send_sms: bool = True,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")
    if user.is_admin:
        raise HTTPException(status_code=400, detail="مدیران اشتراک دائمی دارند")

    plan_info = PLANS.get(plan)
    if not plan_info or plan == BOT_ADDON_PLAN_ID or plan in BOT_BUNDLE_PLAN_MAP:
        raise HTTPException(status_code=400, detail="برای تغییر پلن پایه، یک پلن حرفه‌ای معتبر انتخاب کنید")

    now = datetime.now(timezone.utc)
    sync_subscription_status(session, user.id, now)
    rows = session.exec(
        select(Subscription)
        .where(Subscription.user_id == user.id)
        .where(Subscription.status.in_(["active", "reserved"]))
    ).all()
    future_rows = [
        row
        for row in rows
        if row.plan not in {"free", BOT_ADDON_PLAN_ID}
        and _as_utc(row.end_date) is not None
        and _as_utc(row.end_date) > now
    ]
    last_sub = (
        max(future_rows, key=lambda row: _as_utc(row.end_date)) if future_rows else None
    )
    new_start = _as_utc(last_sub.end_date) if last_sub else now
    new_end = (new_start + timedelta(days=int(plan_info["days"]))).replace(
        hour=23, minute=59, second=59, microsecond=0
    )

    new_sub = Subscription(
        user_id=user.id,
        plan=plan,
        start_date=new_start,
        end_date=new_end,
        status="reserved" if new_start > now else "active",
    )
    try:
        session.add(new_sub)
        session.commit()
        session.refresh(new_sub)
    except Exception:
        session.rollback()
        raise

    if send_sms and new_sub.status == "active":
        try:
            send_subscription_activated_sms(
                user.phone, plan_info["title"], new_sub.end_date
            )
        except Exception:
            logger.exception("Failed to send subscription activation SMS")

    message = "رزرو شد" if new_sub.status == "reserved" else "فعال شد"
    return {"ok": True, "message": f"پلن {plan_info['title']} برای کاربر {message}"}


@router.delete("/users/{user_id}/subscriptions/{sub_id}")
async def delete_user_subscription(
    user_id: int,
    sub_id: int,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    """حذف فیزیکی اشتراک انتخاب‌شده با حفظ سوابق مالی و درخواست‌های عودت."""
    sub = session.get(Subscription, sub_id)
    if not sub or sub.user_id != user_id:
        raise HTTPException(status_code=404, detail="اشتراک یافت نشد")

    plan_title = PLANS.get(sub.plan, {}).get("title", sub.plan)
    description = (
        f"حذف اشتراک #{sub.id} - {plan_title} "
        f"(از {_to_jalali_str(sub.start_date)} تا {_to_jalali_str(sub.end_date)})"
    )
    log = SubscriptionLog(
        user_id=user_id,
        admin_phone=admin.phone,
        action_type="manual_sub_delete",
        description=description[:255],
    )

    try:
        # Keep refund rows and their original subscription identity, but detach
        # the FK before deleting the subscription row.
        refund_rows = session.exec(
            select(RefundRequest).where(RefundRequest.subscription_id == sub_id)
        ).all()
        for refund in refund_rows:
            if refund.subscription_id_snapshot is None:
                refund.subscription_id_snapshot = sub_id
            refund.subscription_id = None
            session.add(refund)

        session.flush()
        session.add(log)
        session.delete(sub)
        session.commit()
    except Exception:
        session.rollback()
        raise

    return {
        "ok": True,
        "message": "اشتراک حذف شد؛ سوابق پرداخت، درخواست‌های عودت و لاگ حذف حفظ شدند",
    }


# ═══════════════════════════════════════════════════════════
# ۹. تنظیم دستی روزها (با منطق جدید تاریخ)
# ═══════════════════════════════════════════════════════════
@router.post("/users/{user_id}/adjust-days")
async def adjust_user_days(
    user_id: int,
    days: int,
    sub_id: int | None = None,
    send_sms: bool = True,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")
    if user.is_admin:
        raise HTTPException(status_code=400, detail="مدیران اشتراک دائمی دارند")
    if days == 0:
        raise HTTPException(status_code=400, detail="تعداد روز باید غیرصفر باشد")

    sub = _resolve_target_subscription(session, user_id, sub_id)
    now = datetime.now(timezone.utc)
    if sub is None:
        sub = Subscription(
            user_id=user_id,
            plan="free",
            start_date=now,
            end_date=now,
            status="expired",
        )

    current_end = _as_utc(sub.end_date)
    if days > 0:
        base = current_end if current_end and current_end > now else now
        new_end = calculate_new_end_date(base, days)
    else:
        base = current_end or now
        new_end = base + timedelta(days=days)
        new_end = new_end.replace(hour=23, minute=59, second=59, microsecond=0)

    sub.end_date = new_end
    sub_start = _as_utc(sub.start_date)
    sub.status = (
        "expired"
        if new_end <= now or (sub_start is not None and new_end <= sub_start)
        else "reserved" if sub_start and sub_start > now else "active"
    )

    try:
        session.add(sub)
        session.flush()
        action = "افزایش" if days > 0 else "کاهش"
        log = SubscriptionLog(
            user_id=user_id,
            admin_phone=admin.phone,
            action_type="manual_date_adjust",
            description=f"{action} {abs(days)} روز برای اشتراک #{sub.id}",
        )
        session.add(log)
        session.commit()
    except Exception:
        session.rollback()
        raise

    if send_sms:
        try:
            send_subscription_activated_sms(
                user.phone, f"تغییر اعتبار ({days} روز)", sub.end_date
            )
        except Exception:
            logger.exception("Failed to send subscription adjustment SMS")

    return {"ok": True, "message": f"تاریخ پایان اشتراک #{sub.id} به‌روزرسانی شد"}


@router.post("/users/{user_id}/set-expiry-date")
async def set_user_expiry_date(
    user_id: int,
    new_date_jalali: str = Body(...),
    send_sms: bool = Body(False),
    sub_id: int | None = Body(None),
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    """تنظیم تاریخ پایان اشتراک مشخص‌شده با تاریخ شمسی."""
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")
    if user.is_admin:
        raise HTTPException(status_code=400, detail="مدیران اشتراک دائمی دارند")

    try:
        from jdatetime import datetime as jdatetime_cls

        parts = (
            new_date_jalali.strip()
            .translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
            .split("/")
        )
        if len(parts) != 3:
            raise ValueError("فرمت تاریخ باید YYYY/MM/DD باشد")
        jy, jm, jd = (int(part) for part in parts)
        gdate = jdatetime_cls(jy, jm, jd).togregorian()
        new_end = (
            gdate.replace(hour=23, minute=59, second=59, microsecond=0)
            .replace(tzinfo=ZoneInfo("Asia/Tehran"))
            .astimezone(timezone.utc)
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"تاریخ نامعتبر: {exc}")

    sub = _resolve_target_subscription(session, user_id, sub_id)
    now = datetime.now(timezone.utc)
    if sub is None:
        sub = Subscription(
            user_id=user_id,
            plan="free",
            start_date=now,
            end_date=new_end,
            status="active" if new_end > now else "expired",
        )
    else:
        sub.end_date = new_end
        start_date = _as_utc(sub.start_date)
        sub.status = (
            "expired"
            if new_end <= now or (start_date is not None and new_end <= start_date)
            else "reserved" if start_date and start_date > now else "active"
        )

    try:
        session.add(sub)
        session.flush()
        log = SubscriptionLog(
            user_id=user_id,
            admin_phone=admin.phone,
            action_type="manual_date_set",
            description=f"تنظیم تاریخ پایان اشتراک #{sub.id} به {new_date_jalali}"[
                :255
            ],
        )
        session.add(log)
        session.commit()
    except Exception:
        session.rollback()
        raise

    if send_sms:
        try:
            send_subscription_activated_sms(user.phone, "تغییر تاریخ انقضا", new_end)
        except Exception:
            logger.exception("Failed to send subscription expiry SMS")

    return {
        "ok": True,
        "message": f"تاریخ پایان اشتراک #{sub.id} به {new_date_jalali} تغییر یافت",
    }


# ═══════════════════════════════════════════════════════════
# ۱۰. مدیریت دسترسی‌ها و حذف کاربر
# ═══════════════════════════════════════════════════════════
@router.post("/users/{user_id}/make-admin")
async def make_user_admin(
    user_id: int,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    _require_main_admin(admin)
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")
    user.is_admin = True
    session.add(user)
    session.commit()
    return {"ok": True, "message": f"کاربر {user.phone} به مدیر ارتقا یافت"}


@router.post("/users/{user_id}/remove-admin")
async def remove_user_admin(
    user_id: int,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    _require_main_admin(admin)
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")
    if _is_main_admin(user):
        raise HTTPException(status_code=400, detail="نمی‌توانید ادمین اصلی را حذف کنید")
    user.is_admin = False
    session.add(user)
    session.commit()
    return {"ok": True, "message": f"دسترسی ادمین {user.phone} گرفته شد"}


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: int,
    hard_delete: bool = False,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    _require_main_admin(admin)

    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")
    if _is_main_admin(user):
        raise HTTPException(status_code=400, detail="نمی‌توانید ادمین اصلی را حذف کنید")

    if not hard_delete:
        user.is_active = False
        session.add(user)
        session.commit()
        return {"ok": True, "message": "کاربر غیرفعال شد (قابل بازگشت)."}

    # حذف کامل در یک تراکنش؛ در صورت هر خطا همه تغییرات rollback می‌شوند.
    from api.models import ExtensionToken

    try:
        # 1) وابستگی مستقیم RefundRequest به Subscription باید قبل از اشتراک حذف شود.
        refund_requests = session.exec(
            select(RefundRequest).where(RefundRequest.user_id == user_id)
        ).all()
        for item in refund_requests:
            session.delete(item)

        # 2) پیام‌های تیکت‌های متعلق به کاربر، سپس خود تیکت‌ها.
        user_tickets = session.exec(
            select(Ticket).where(Ticket.user_id == user_id)
        ).all()
        ticket_ids = [ticket.id for ticket in user_tickets if ticket.id is not None]

        if ticket_ids:
            ticket_messages = session.exec(
                select(TicketMessage).where(TicketMessage.ticket_id.in_(ticket_ids))
            ).all()
            for message in ticket_messages:
                session.delete(message)

        # TicketMessage.sender_id نیز FK به users.id است.
        # پیام‌هایی که این کاربر فرستاده، حتی اگر در تیکت دیگری باشند،
        # نباید بعد از حذف کاربر باقی بمانند.
        sent_messages = session.exec(
            select(TicketMessage).where(TicketMessage.sender_id == user_id)
        ).all()
        sent_ids = {message.id for message in sent_messages}
        for message in sent_messages:
            session.delete(message)

        for ticket in user_tickets:
            session.delete(ticket)

        # 3) سایر جدول‌های دارای FK به کاربر.
        for model in (
            Subscription,
            PaymentRequest,
            ExtensionToken,
            ExtensionDownloadLog,
            SubscriptionLog,
        ):
            records = session.exec(select(model).where(model.user_id == user_id)).all()
            for record in records:
                session.delete(record)

        # اجرای DELETEها پیش از حذف کاربر و سپس commit واحد.
        session.flush()
        session.delete(user)
        session.commit()

        return {
            "ok": True,
            "message": "کاربر و تمام داده‌های وابسته با موفقیت حذف شدند.",
        }

    except Exception:
        session.rollback()
        logger.exception("Hard delete failed for user_id=%s", user_id)
        raise HTTPException(
            status_code=500,
            detail="حذف کامل کاربر انجام نشد؛ تمام تغییرات برگشت داده شدند. لاگ سرور را بررسی کنید.",
        )


# ═══════════════════════════════════════════════════════════
# ۱۱. پرداخت‌ها و تراکنش‌ها
# ═══════════════════════════════════════════════════════════
@router.get("/payments")
async def list_payments(
    admin: User = Depends(require_admin), session: Session = Depends(get_session)
):
    payments = session.exec(
        select(PaymentRequest)
        .where(PaymentRequest.status.in_(["pending", "needs_review"]))
        .order_by(PaymentRequest.created_at.desc())
    ).all()
    payment_user_ids = list({p.user_id for p in payments if p.user_id is not None})
    users_by_id = (
        {
            u.id: u
            for u in session.exec(
                select(User).where(User.id.in_(payment_user_ids))
            ).all()
        }
        if payment_user_ids
        else {}
    )
    result = []
    for p in payments:
        user = users_by_id.get(p.user_id)
        result.append(
            {
                "id": p.id,
                "user_phone": user.phone if user else "ناشناس",
                "user_joined_at": (
                    user.created_at.isoformat() if user and user.created_at else None
                ),
                "user_last_login": (
                    user.last_login.isoformat() if user and user.last_login else None
                ),
                "plan": p.plan,
                "amount": p.amount or 0,
                "status": p.status,
                "admin_note": p.admin_note,
                "zibal_track_id": p.zibal_track_id,
                "payment_method": p.payment_method or "card",
                "receipt_note": p.receipt_note,
                "created_at": p.created_at.isoformat(),
                "ip_address": p.ip_address or "نامشخص",
                "user_agent": p.user_agent or "نامشخص",
                "full_name": p.full_name or "نامشخص",
                "payment_time": p.payment_time or "نامشخص",
            }
        )
    return {"ok": True, "items": result}


# 🔴 اندپوینت جدید برای همه تراکنش‌ها (شامل رد شده‌ها)
@router.get("/all-transactions")
async def list_all_transactions_merged(
    admin: User = Depends(require_admin), session: Session = Depends(get_session)
):
    payments = session.exec(
        select(PaymentRequest).order_by(PaymentRequest.created_at.desc())
    ).all()

    # 🔴 دریافت قیمت‌های جدید از جدول PricingSettings
    pricing_settings = session.exec(select(PricingSettings)).all()
    pricing_map = {s.plan_id: s.price for s in pricing_settings}

    payment_user_ids = list({p.user_id for p in payments if p.user_id is not None})
    users_by_id = (
        {
            u.id: u
            for u in session.exec(
                select(User).where(User.id.in_(payment_user_ids))
            ).all()
        }
        if payment_user_ids
        else {}
    )
    result = []
    for p in payments:
        user = users_by_id.get(p.user_id)

        # 🔴 استفاده از قیمت جدید (اگر در جدول نبود، از PLANS قدیمی)
        current_price = p.plan_price_at_purchase or pricing_map.get(
            p.plan, PLANS.get(p.plan, {}).get("price", 0)
        )

        result.append(
            {
                "id": f"pay_{p.id}",
                "source": "payment_request",
                "stage_label": (
                    "عودت وجه توسط مدیر" if p.payment_method == "refund" else None
                ),
                "user_phone": user.phone if user else "ناشناس",
                "plan": p.plan,
                "plan_price": current_price,  # 🔴 قیمت به‌روز شده
                "amount": p.amount or 0,
                "payment_method": p.payment_method or "card",
                "status": p.status,
                "created_at": p.created_at.isoformat() if p.created_at else None,
                "reviewed_at": p.reviewed_at.isoformat() if p.reviewed_at else None,
                "reviewed_by": p.reviewed_by,
                "receipt_note": p.receipt_note,
                "payment_time": p.payment_time,
                "admin_note": p.admin_note,
                "full_name": p.full_name,
                "zibal_ref_id": p.zibal_ref_id,  # 🔴 اضافه شد
                "zibal_track_id": p.zibal_track_id,  # 🔴 اضافه شد
            }
        )
    return {"ok": True, "items": result}


# 🔴 اندپوینت جدید برای ویرایش مبلغ توسط ادمین


@router.patch("/transactions/{tx_id}/amount")
async def update_transaction_amount(
    tx_id: str,
    amount: int,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    _require_main_admin(admin)

    if not tx_id.startswith("pay_"):
        raise HTTPException(400, "شناسه نامعتبر")

    try:
        pid = int(tx_id.removeprefix("pay_"))
    except ValueError:
        raise HTTPException(400, "شناسه تراکنش نامعتبر است")

    if amount < 0:
        raise HTTPException(400, "مبلغ نمی‌تواند منفی باشد")

    p = session.exec(
        select(PaymentRequest).where(PaymentRequest.id == pid).with_for_update()
    ).first()

    if not p:
        raise HTTPException(404, "تراکنش یافت نشد")

    if p.payment_method == "refund" or p.plan == "refund":
        raise HTTPException(400, "ویرایش مبلغ تراکنش عودت وجه مجاز نیست")

    if p.status == "approved":
        raise HTTPException(409, "مبلغ تراکنش تأییدشده قابل ویرایش نیست")

    old_note = p.admin_note or ""
    edit_note = "مبلغ توسط مدیر ویرایش شد"
    p.admin_note = f"{old_note} | {edit_note}" if old_note else edit_note
    p.amount = amount

    session.add(p)
    session.commit()

    return {
        "ok": True,
        "message": "مبلغ ویرایش شد",
        "id": tx_id,
        "amount": amount,
    }


# 🔴 اندپوینت جدید برای اکسل تراکنش‌ها
@router.get("/transactions/excel")
async def export_transactions_excel(
    admin: User = Depends(require_admin), session: Session = Depends(get_session)
):
    payments = session.exec(
        select(PaymentRequest).order_by(PaymentRequest.created_at.desc())
    ).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "تراکنش‌ها"
    ws.sheet_view.rightToLeft = True

    headers = [
        "شناسه",
        "شماره کاربر",
        "پلن",
        "روش پرداخت",
        "مبلغ (تومان)",
        "وضعیت",
        "تاریخ ثبت",
        "بررسی توسط",
        "یادداشت ادمین",
    ]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(name="Arial", bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="14213D")
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for p in payments:
        user = session.get(User, p.user_id)
        status_fa = {
            "pending": "در انتظار",
            "approved": "تایید شده",
            "rejected": "رد شده",
        }.get(p.status, p.status)
        method_fa = {"zibal": "درگاه زیبال", "card": "کارت به کارت"}.get(
            p.payment_method, p.payment_method or "نامشخص"
        )
        ws.append(
            [
                f"pay_{p.id}",
                user.phone if user else "ناشناس",
                PLANS.get(p.plan, {}).get("title", p.plan),
                method_fa,
                p.amount or 0,
                status_fa,
                _to_jalali_str(p.created_at, include_time=True),
                p.reviewed_by or "—",
                p.admin_note or "",
            ]
        )

    for column in ws.columns:
        max_length = max(len(str(cell.value or "")) for cell in column)
        ws.column_dimensions[get_column_letter(column[0].column)].width = min(
            max(max_length + 4, 14), 35
        )

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    timestamp = datetime.now().strftime("%Y-%m-%d")
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="trademun-transactions-{timestamp}.xlsx"'
        },
    )


@router.post("/payments/{payment_id}/approve")
async def approve_payment(
    payment_id: int,
    admin_note: str = Body(None, embed=True),
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    payment = session.exec(
        select(PaymentRequest).where(PaymentRequest.id == payment_id).with_for_update()
    ).first()
    if not payment:
        raise HTTPException(404, "تراکنش یافت نشد")
    if payment.status != "pending":
        raise HTTPException(409, "این پرداخت قبلاً بررسی شده است")
    user = session.get(User, payment.user_id)
    if not user:
        raise HTTPException(404, "کاربر یافت نشد")

    # 🔴 استفاده از تابع مشترک
    activation = activate_or_reserve_subscription(session, user.id, payment.plan)

    if not activation["ok"]:
        raise HTTPException(status_code=400, detail=activation["error"])

    payment.status = "approved"
    payment.reviewed_at = datetime.now(timezone.utc)
    payment.reviewed_by = admin.phone
    payment.admin_note = admin_note
    session.add(payment)
    session.commit()

    try:
        send_subscription_activated_sms(
            user.phone,
            activation["plan_info"]["title"],
            activation["new_sub_end"],
        )
    except Exception:
        pass

    msg = "اشتراک رزرو شد" if activation["is_reserved"] else "اشتراک فعال شد"
    return {"ok": True, "message": f"پرداخت تایید و {msg}"}


@router.post("/payments/{payment_id}/reject")
async def reject_payment(
    payment_id: int,
    admin_note: str = Body(None, embed=True),  # 🔴 embed=True
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    payment = session.exec(
        select(PaymentRequest).where(PaymentRequest.id == payment_id).with_for_update()
    ).first()
    if not payment:
        raise HTTPException(404, "تراکنش یافت نشد")
    if payment.status != "pending":
        raise HTTPException(409, "این پرداخت قبلاً بررسی شده است")
    payment.status = "rejected"
    payment.reviewed_at = datetime.now(timezone.utc)
    payment.reviewed_by = admin.phone
    payment.admin_note = admin_note  # 🔴 ذخیره یادداشت
    session.add(payment)
    session.commit()
    return {"ok": True, "message": "پرداخت رد شد"}


@router.get("/users/{user_id}/ticket-count")
async def get_user_ticket_count(
    user_id: int,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    """تعداد تیکت‌های کاربر (برای هشدار حذف)"""
    count = session.exec(
        select(func.count()).select_from(Ticket).where(Ticket.user_id == user_id)
    ).one()
    return {"count": count}


@router.get("/maintenance/public")
async def get_public_maintenance_status():
    return {"is_maintenance": MAINTENANCE_FLAG.exists()}


@router.post("/users/{user_id}/reset-password")
async def reset_user_password(
    user_id: int,
    new_password: str,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    _require_main_admin(admin)
    from api.auth import get_password_hash

    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")

    user.hashed_password = get_password_hash(new_password)
    session.add(user)
    session.commit()
    return {"ok": True, "message": "رمز عبور کاربر با موفقیت تغییر یافت"}


# ═══════════════════════════════════════════════════════════
# 🔴 آمار دانلود افزونه
# ═══════════════════════════════════════════════════════════
@router.get("/users/{user_id}/extension-stats")
async def get_extension_stats(
    user_id: int,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    from api.models import ExtensionDownloadLog
    from sqlalchemy import func

    if not session.get(User, user_id):
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")

    # تعداد رویدادهای دانلود و IPهای متمایز ثبت‌شده
    total = session.exec(
        select(func.count())
        .select_from(ExtensionDownloadLog)
        .where(ExtensionDownloadLog.user_id == user_id)
    ).one()
    unique_ip_count = session.exec(
        select(func.count(func.distinct(ExtensionDownloadLog.ip_address)))
        .where(ExtensionDownloadLog.user_id == user_id)
        .where(ExtensionDownloadLog.ip_address.is_not(None))
        .where(ExtensionDownloadLog.ip_address != "")
    ).one()

    # تاریخچه کامل دانلودها؛ مستقل از آنلاین/آفلاین بودن کاربر
    logs = session.exec(
        select(ExtensionDownloadLog)
        .where(ExtensionDownloadLog.user_id == user_id)
        .order_by(ExtensionDownloadLog.downloaded_at.desc())
    ).all()

    return {
        "total_downloads": total or 0,
        "unique_ip_count": unique_ip_count or 0,
        "logs": [
            {
                "id": log.id,
                "downloaded_at": log.downloaded_at.isoformat(),
                "ip_address": log.ip_address,
                "user_agent": log.user_agent,
            }
            for log in logs
        ],
    }


@router.get("/extension-logs")
async def get_extension_logs(
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    from api.models import ExtensionDownloadLog

    logs = session.exec(
        select(ExtensionDownloadLog)
        .order_by(ExtensionDownloadLog.downloaded_at.desc())
        .limit(100)
    ).all()

    result = []
    for log in logs:
        user = session.get(User, log.user_id)
        result.append(
            {
                "id": log.id,
                "user_phone": user.phone if user else "ناشناس",
                "user_name": user.full_name if user else "-",
                "downloaded_at": log.downloaded_at.isoformat(),
                "ip_address": log.ip_address,
                "user_agent": log.user_agent,
            }
        )
    return {"items": result}


# ═══════════════════════════════════════════════════════════
# 🔴 اندپوینت جدید: تغییر وضعیت تراکنش توسط ادمین
# ═══════════════════════════════════════════════════════════


@router.patch("/transactions/{tx_id}/status")
async def update_transaction_status(
    tx_id: str,
    new_status: str,
    send_sms: bool = False,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    if not tx_id.startswith("pay_"):
        raise HTTPException(400, "شناسه نامعتبر")

    try:
        pid = int(tx_id.removeprefix("pay_"))
    except ValueError:
        raise HTTPException(400, "شناسه تراکنش نامعتبر است")

    if new_status not in {"pending", "approved", "rejected"}:
        raise HTTPException(400, "وضعیت جدید نامعتبر است")

    p = session.exec(
        select(PaymentRequest).where(PaymentRequest.id == pid).with_for_update()
    ).first()

    if not p:
        raise HTTPException(404, "تراکنش یافت نشد")

    if p.status == new_status:
        return {"ok": True, "message": "وضعیت تراکنش تغییری نکرد"}

    # تغییر وضعیت تراکنش هیچ اثری روی اشتراک کاربر ندارد.
    p.status = new_status

    if new_status == "pending":
        p.reviewed_at = None
        p.reviewed_by = None
    else:
        p.reviewed_at = datetime.now(timezone.utc)
        p.reviewed_by = admin.phone

    session.add(p)
    session.commit()

    messages = {
        "pending": "تراکنش به انتظار بررسی بازگشت",
        "approved": "تراکنش تأیید شد",
        "rejected": "تراکنش رد شد",
    }

    return {"ok": True, "message": messages[new_status]}


# ═══════════════════════════════════════════════════════════
# 🔴 اندپوینت جدید: لاگ تغییرات تراکنش
# ═══════════════════════════════════════════════════════════
@router.get("/transactions/{tx_id}/logs")
async def get_transaction_logs(
    tx_id: str,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    # فعلاً یه لاگ ساده برمی‌گردونیم (چون جدول جداگانه نداریم)
    return {"logs": []}


@router.patch("/transactions/{tx_id}/note")
async def update_transaction_note(
    tx_id: str,
    admin_note: str = Body(..., embed=True),
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    if tx_id.startswith("pay_"):
        pid = int(tx_id.replace("pay_", ""))
        p = session.get(PaymentRequest, pid)
        if not p:
            raise HTTPException(404, "تراکنش یافت نشد")

        p.admin_note = admin_note
        session.add(p)
        session.commit()
        return {"ok": True, "message": "یادداشت ذخیره شد"}
    raise HTTPException(400, "شناسه نامعتبر")


# ═══════════════════════════════════════════════════════════
# 🔴 مدیریت عودت وجه (توسط ادمین)
# ═══════════════════════════════════════════════════════════
@router.post("/users/{user_id}/refund")
async def create_refund_request(
    user_id: int,
    sub_id: int = Body(...),
    new_plan: str = Body("no_change"),
    refund_amount: int = Body(...),
    admin_note: str = Body(None),
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(404, "کاربر یافت نشد")
    if refund_amount <= 0:
        raise HTTPException(400, "مبلغ عودت باید بیشتر از صفر باشد")

    # وضعیت اشتراک‌ها را همگام می‌کنیم، اما هدف عودت را فقط از شناسه
    # صریح انتخاب‌شده می‌خوانیم؛ نه از آخرین/نماینده‌ترین اشتراک کاربر.
    if sync_subscription_status(session, user_id):
        session.flush()
    sub = session.exec(
        select(Subscription).where(
            Subscription.id == sub_id,
            Subscription.user_id == user_id,
        )
    ).first()

    if not sub:
        raise HTTPException(404, "اشتراک انتخاب‌شده برای این کاربر یافت نشد")
    if sub.plan == "free":
        raise HTTPException(400, "برای پلن رایگان امکان ثبت عودت وجود ندارد")

    # 🔴 فقط درخواست عودت ثبت می‌شه (تغییر پلن دستی توسط ادمین انجام شده)
    req = RefundRequest(
        user_id=user_id,
        subscription_id=sub.id,
        old_plan=sub.plan,
        new_plan=new_plan,
        refund_amount=refund_amount,
        admin_note=admin_note,
        status="pending",
    )
    session.add(req)

    # ثبت درخواست و لاگ در یک تراکنش تا نیمه‌کاره باقی نماند
    log = SubscriptionLog(
        user_id=user_id,
        admin_phone=admin.phone,
        action_type="refund",
        description=f"ثبت درخواست عودت {refund_amount:,} تومان (از {sub.plan} به {new_plan})",
    )
    session.add(log)
    session.commit()

    return {"ok": True, "message": f"درخواست عودت برای اشتراک شماره {sub.id} ثبت شد"}


@router.get("/refunds/notification-summary")
async def refund_notification_summary(
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    """Small polling payload for the admin bell; avoids loading full refund history."""
    pending_count = (
        session.exec(
            select(func.count())
            .select_from(RefundRequest)
            .where(RefundRequest.status == "pending")
        ).one()
        or 0
    )
    latest = session.exec(
        select(RefundRequest)
        .where(RefundRequest.status == "pending")
        .order_by(RefundRequest.created_at.desc())
        .limit(20)
    ).all()
    owner_ids = list(
        {request.user_id for request in latest if request.user_id is not None}
    )
    owners_by_id = (
        {
            owner.id: owner
            for owner in session.exec(select(User).where(User.id.in_(owner_ids))).all()
        }
        if owner_ids
        else {}
    )
    items = []
    for request in latest:
        owner = owners_by_id.get(request.user_id)
        items.append(
            {
                "id": request.id,
                "user_phone": owner.phone if owner else "ناشناس",
                "refund_amount": request.refund_amount or 0,
                "created_at": (
                    request.created_at.isoformat() if request.created_at else None
                ),
            }
        )
    return {"ok": True, "pending_count": int(pending_count), "items": items}


@router.get("/refunds")
async def list_refunds(
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    reqs = session.exec(
        select(RefundRequest).order_by(RefundRequest.created_at.desc())
    ).all()
    refund_user_ids = list({r.user_id for r in reqs if r.user_id is not None})
    users_by_id = (
        {
            u.id: u
            for u in session.exec(
                select(User).where(User.id.in_(refund_user_ids))
            ).all()
        }
        if refund_user_ids
        else {}
    )
    result = []
    for r in reqs:
        user = users_by_id.get(r.user_id)
        result.append(
            {
                "id": r.id,
                "reference_code": f"RF-{r.id:06d}",
                "subscription_id": r.subscription_id
                or getattr(r, "subscription_id_snapshot", None),
                "user_phone": user.phone if user else "ناشناس",
                "old_plan": r.old_plan,
                "new_plan": r.new_plan,
                "refund_amount": r.refund_amount,
                "admin_note": r.admin_note,
                "status": r.status,
                "stage_label": "درخواست عودت وجه توسط کاربر",
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "processed_at": r.processed_at.isoformat() if r.processed_at else None,
                "processed_by": r.processed_by,
            }
        )

    return {"ok": True, "items": result}


@router.post("/refunds/{req_id}/approve")
async def approve_refund(
    req_id: int,
    admin_note: str = Body("", embed=True),
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    _require_main_admin(admin)
    req = session.exec(
        select(RefundRequest).where(RefundRequest.id == req_id).with_for_update()
    ).first()
    if not req or req.status != "pending":
        raise HTTPException(404, "درخواست یافت نشد یا قبلاً رسیدگی شده است")

    req.status = "refunded"
    req.processed_at = datetime.now(timezone.utc)
    req.processed_by = admin.phone
    session.add(req)

    # کد پیگیری مشترک بدون افزودن ستون/جدول جدید؛ در درخواست و تراکنش عودت تکرار می‌شود.
    reference_code = f"RF-{req.id:06d}"
    subscription_id = req.subscription_id or getattr(
        req, "subscription_id_snapshot", None
    )
    subscription_code = (
        f"SUB-{subscription_id:06d}" if subscription_id else "SUB-نامشخص"
    )
    review_note = (admin_note or "").strip()
    transaction_note = (
        f"کد پیگیری: {reference_code} | اشتراک: {subscription_code} | "
        f"توضیح رسیدگی مدیر: {review_note or '—'}"
    )

    # توضیح ثبت اولیه RefundRequest.admin_note دست‌نخورده می‌ماند؛
    # توضیح مستقل تایید مدیر فقط روی تراکنش مالی ذخیره می‌شود.
    new_payment = PaymentRequest(
        user_id=req.user_id,
        plan="refund",
        amount=req.refund_amount,
        status="approved",
        payment_method="refund",
        admin_note=transaction_note,
        created_at=datetime.now(timezone.utc),
        reviewed_at=datetime.now(timezone.utc),
        reviewed_by=admin.phone,
    )
    session.add(new_payment)
    session.commit()
    return {"ok": True, "message": "عودت وجه تایید شد"}


@router.post("/refunds/{req_id}/reject")
async def reject_refund(
    req_id: int,
    admin_note: str = Body(None, embed=True),
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    _require_main_admin(admin)
    req = session.exec(
        select(RefundRequest).where(RefundRequest.id == req_id).with_for_update()
    ).first()
    if not req or req.status != "pending":
        raise HTTPException(404, "درخواست یافت نشد یا قبلاً رسیدگی شده است")

    req.status = "rejected"
    req.processed_at = datetime.now(timezone.utc)
    req.processed_by = admin.phone
    req.admin_note = admin_note or req.admin_note
    session.add(req)
    session.commit()
    return {"ok": True, "message": "درخواست عودت رد شد"}


# ═══════════════════════════════════════════════════════════
# 🔴 آمار کلی پنل ادمین
# ═══════════════════════════════════════════════════════════

class FooterSettingsUpdate(BaseModel):
    version: str
    update_date: str


FOOTER_DEFAULTS = {
    "version": "V2.1.02",
    "update_date": "۱۴۰۵/۰۹/۱۸",
}


@router.get("/footer-settings")
async def get_footer_settings(session: Session = Depends(get_session)):
    """Public, read-only footer metadata; values are persisted in the database."""
    rows = session.exec(
        select(SiteSetting).where(SiteSetting.key.in_(FOOTER_DEFAULTS.keys()))
    ).all()
    stored = {row.key: row.value for row in rows}
    return {
        "version": stored.get("version") or FOOTER_DEFAULTS["version"],
        "update_date": stored.get("update_date") or FOOTER_DEFAULTS["update_date"],
    }


@router.post("/footer-settings")
async def update_footer_settings(
    req: FooterSettingsUpdate,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    version = req.version.strip()
    update_date = req.update_date.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,31}", version):
        raise HTTPException(status_code=400, detail="قالب شماره نسخه معتبر نیست")
    if not re.fullmatch(r"[0-9۰-۹]{4}/[0-9۰-۹]{2}/[0-9۰-۹]{2}", update_date):
        raise HTTPException(status_code=400, detail="تاریخ باید به‌شکل سال/ماه/روز وارد شود")

    for key, value in (("version", version), ("update_date", update_date)):
        row = session.exec(select(SiteSetting).where(SiteSetting.key == key)).first()
        if row:
            row.value = value
            row.updated_by = admin.phone
            row.updated_at = datetime.now(timezone.utc)
        else:
            row = SiteSetting(key=key, value=value, updated_by=admin.phone)
        session.add(row)

    session.commit()
    return {"ok": True, "version": version, "update_date": update_date}


@router.get("/traffic-stats")
async def get_traffic_stats(
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    """Return coarse site traffic totals; no visitor-level records are exposed."""
    tehran_today = datetime.now(ZoneInfo("Asia/Tehran")).date()
    tehran_yesterday = tehran_today - timedelta(days=1)
    today_row = session.get(SiteTrafficDaily, tehran_today)
    yesterday_row = session.get(SiteTrafficDaily, tehran_yesterday)

    # Seven-day aggregate trend; no visitor-level or identifying data is queried.
    trend_start = tehran_today - timedelta(days=6)
    trend_rows = session.exec(
        select(SiteTrafficDaily)
        .where(SiteTrafficDaily.visit_date >= trend_start)
        .where(SiteTrafficDaily.visit_date <= tehran_today)
        .order_by(SiteTrafficDaily.visit_date)
    ).all()
    trend_by_date = {row.visit_date: int(row.page_views or 0) for row in trend_rows}
    daily = [
        {
            "date": (trend_start + timedelta(days=offset)).isoformat(),
            "page_views": trend_by_date.get(trend_start + timedelta(days=offset), 0),
        }
        for offset in range(7)
    ]

    return {
        "ok": True,
        "page_views_today": int(today_row.page_views if today_row else 0),
        "page_views_yesterday": int(yesterday_row.page_views if yesterday_row else 0),
        "date": tehran_today.isoformat(),
        "daily": daily,
        "page_views_last_7_days": sum(day["page_views"] for day in daily),
    }


def _pct_delta(current: int, previous: int):
    if previous <= 0:
        return None
    return round(((current - previous) / previous) * 100.0, 1)


@router.get("/analytics")
async def get_admin_analytics(
    days: int = Query(default=7, ge=7, le=30),
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    """Lightweight privacy-safe admin analytics with period-over-period comparison."""
    tehran_today = datetime.now(ZoneInfo("Asia/Tehran")).date()
    tehran_yesterday = tehran_today - timedelta(days=1)
    curr_start = tehran_today - timedelta(days=days - 1)
    prev_end = curr_start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=days - 1)

    today_row = session.get(SiteTrafficDaily, tehran_today)
    yesterday_row = session.get(SiteTrafficDaily, tehran_yesterday)

    pv_rows = session.exec(
        select(SiteTrafficDaily)
        .where(SiteTrafficDaily.visit_date >= prev_start)
        .where(SiteTrafficDaily.visit_date <= tehran_today)
    ).all()
    pv_by_date = {row.visit_date: int(row.page_views or 0) for row in pv_rows}

    vis_by_date: dict = {}
    has_visitor_tracking_data = False
    try:
        vis_rows = session.exec(
            select(SiteTrafficVisitorDaily)
            .where(SiteTrafficVisitorDaily.visit_date >= prev_start)
            .where(SiteTrafficVisitorDaily.visit_date <= tehran_today)
        ).all()
        has_visitor_tracking_data = len(vis_rows) > 0
        for row in vis_rows:
            bucket = vis_by_date.setdefault(row.visit_date, {"member": 0, "guest": 0})
            if row.is_member:
                bucket["member"] += 1
            else:
                bucket["guest"] += 1
    except Exception:
        vis_by_date = {}

    def _build_series(start_date):
        series = []
        for offset in range(days):
            d = start_date + timedelta(days=offset)
            vb = vis_by_date.get(d, {"member": 0, "guest": 0})
            member_c = int(vb["member"])
            guest_c = int(vb["guest"])
            series.append(
                {
                    "date": d.isoformat(),
                    "page_views": int(pv_by_date.get(d, 0)),
                    "unique_visitors": member_c + guest_c,
                    "member_visitors": member_c,
                    "guest_visitors": guest_c,
                }
            )
        return series

    daily = _build_series(curr_start)
    previous_daily = _build_series(prev_start)

    def _sum_period(series, start_date, end_date):
        return {
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
            "page_views": sum(item["page_views"] for item in series),
            "unique_visitors": sum(item["unique_visitors"] for item in series),
            "member_visitors": sum(item["member_visitors"] for item in series),
            "guest_visitors": sum(item["guest_visitors"] for item in series),
        }

    current_period = _sum_period(daily, curr_start, tehran_today)
    previous_period = _sum_period(previous_daily, prev_start, prev_end)

    source_totals = {"direct": 0, "google": 0, "search": 0, "social": 0, "referral": 0}
    sources_map: dict = {}
    has_source_tracking_data = False
    try:
        src_rows = session.exec(
            select(SiteTrafficSourceDaily)
            .where(SiteTrafficSourceDaily.visit_date >= curr_start)
            .where(SiteTrafficSourceDaily.visit_date <= tehran_today)
        ).all()
        has_source_tracking_data = len(src_rows) > 0
        for row in src_rows:
            cat = str(row.source_category or "referral").lower()
            host = str(row.source_host or "direct").lower()
            cnt = int(row.visits or 0)
            if cat not in source_totals:
                source_totals[cat] = 0
            source_totals[cat] += cnt
            key = (cat, host)
            sources_map[key] = sources_map.get(key, 0) + cnt
    except Exception:
        sources_map = {}

    sources = sorted(
        (
            {"category": cat, "host": host, "visits": visits}
            for (cat, host), visits in sources_map.items()
        ),
        key=lambda item: item["visits"],
        reverse=True,
    )[:20]

    today_vb = vis_by_date.get(tehran_today, {"member": 0, "guest": 0})
    total_registered_users = int(session.exec(select(func.count()).select_from(User)).one() or 0)

    return {
        "ok": True,
        "days": days,
        "date": tehran_today.isoformat(),
        "has_visitor_tracking_data": has_visitor_tracking_data,
        "has_source_tracking_data": has_source_tracking_data,
        "summary": {
            "page_views_today": int(today_row.page_views if today_row else 0),
            "page_views_yesterday": int(yesterday_row.page_views if yesterday_row else 0),
            "unique_visitors_today": int(today_vb["member"] + today_vb["guest"]),
            "member_visitors_today": int(today_vb["member"]),
            "guest_visitors_today": int(today_vb["guest"]),
            "total_registered_users": total_registered_users,
        },
        "current_period": current_period,
        "previous_period": previous_period,
        "deltas": {
            "page_views_pct": _pct_delta(current_period["page_views"], previous_period["page_views"]),
            "unique_visitors_pct": _pct_delta(current_period["unique_visitors"], previous_period["unique_visitors"]),
            "member_visitors_pct": _pct_delta(current_period["member_visitors"], previous_period["member_visitors"]),
        },
        "daily": daily,
        "previous_daily": previous_daily,
        "source_totals": source_totals,
        "sources": sources,
    }

@router.get("/dashboard-stats")
async def get_dashboard_stats(
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    from api.models import PaymentRequest, RefundRequest
    from sqlalchemy import func

    # درآمد کل (فقط پرداخت‌های تایید شده و غیر refund)
    total_revenue = (
        session.exec(
            select(func.sum(PaymentRequest.amount))
            .where(PaymentRequest.status == "approved")
            .where(PaymentRequest.payment_method != "refund")
        ).one()
        or 0
    )

    # جمع عودت‌ها (تایید شده)
    total_refunded = (
        session.exec(
            select(func.sum(PaymentRequest.amount))
            .where(PaymentRequest.status == "approved")
            .where(PaymentRequest.payment_method == "refund")
        ).one()
        or 0
    )

    # درآمد خالص
    net_revenue = total_revenue - total_refunded

    # تعداد درخواست‌های عودت pending
    pending_refunds = (
        session.exec(
            select(func.count())
            .select_from(RefundRequest)
            .where(RefundRequest.status == "pending")
        ).one()
        or 0
    )

    return {
        "ok": True,
        "total_revenue": total_revenue,
        "total_refunded": total_refunded,
        "net_revenue": net_revenue,
        "pending_refunds": pending_refunds,
    }


@router.post("/users/{user_id}/activate")
async def activate_user(
    user_id: int,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    _require_main_admin(admin)
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")

    user.is_active = True
    session.add(user)
    session.commit()
    return {"ok": True, "message": f"کاربر {user.phone} فعال شد"}


# ═══════════════════════════════════════════════════════════
# 🎯 سایت آمار — کنترل نمایشی (فاز ۱۴.۹.۱۲)
# ═══════════════════════════════════════════════════════════
from pydantic import BaseModel as _PydanticBase
from services.backtest_service import get_site_stats as _get_site_stats


class SiteStatsOverrideRequest(_PydanticBase):
    key: str
    value: float


@router.get("/site-stats")
async def admin_get_site_stats(
    _admin=Depends(require_admin),
    session: Session = Depends(get_session),
):
    data = _get_site_stats()

    override = session.exec(
        select(SiteStatsOverride).where(SiteStatsOverride.key == "is_hidden")
    ).first()

    data["is_hidden"] = bool(override.is_hidden) if override else False

    return {"ok": True, **data}


@router.post("/site-stats/override")
async def admin_set_site_stats_override(
    req: SiteStatsOverrideRequest,
    current_user=Depends(require_admin),
    session: Session = Depends(get_session),
):
    allowed_keys = [
        "win_rate",
        "direction_accuracy",
        "total_signals",
        "win_rate_scalp",
        "direction_accuracy_scalp",
        "win_rate_swing",
        "direction_accuracy_swing",
        "win_rate_position",
        "direction_accuracy_position",
    ]
    if req.key not in allowed_keys:
        raise HTTPException(status_code=400, detail="کلید نامعتبر")
    if req.value < 0 or req.value > 100:
        raise HTTPException(status_code=400, detail="مقدار باید بین ۰ تا ۱۰۰ باشد")
    existing = session.exec(
        select(SiteStatsOverride).where(SiteStatsOverride.key == req.key)
    ).first()
    if existing:
        existing.value = req.value
        existing.updated_by = current_user.phone
        session.add(existing)
    else:
        session.add(
            SiteStatsOverride(
                key=req.key, value=req.value, updated_by=current_user.phone
            )
        )
    session.commit()
    return {"ok": True, "key": req.key, "value": req.value}


from api.models import PricingSettings  # به importها اضافه کن


class SiteStatsVisibilityRequest(BaseModel):
    hidden: bool


@router.post("/site-stats/toggle-visibility")
async def toggle_site_stats_visibility(
    req: SiteStatsVisibilityRequest,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    override = session.exec(
        select(SiteStatsOverride).where(SiteStatsOverride.key == "is_hidden")
    ).first()

    if not override:
        override = SiteStatsOverride(
            key="is_hidden",
            value=0.0,
            is_hidden=req.hidden,
            updated_by=admin.phone,
            updated_at=datetime.now(timezone.utc),
        )
    else:
        override.is_hidden = req.hidden
        override.updated_by = admin.phone
        override.updated_at = datetime.now(timezone.utc)

    session.add(override)
    session.commit()

    return {"ok": True, "is_hidden": req.hidden}


# ─── خواندن قیمت‌ها (برای صفحه اشتراک) ───
# ─── کنترل موقت فروش اشتراک‌ها ───
SUBSCRIPTION_SALES_DEFAULTS = {
    "new_customer_purchases_enabled": "true",
    "bot_addon_sales_enabled": "true",
}


class SubscriptionSalesSettingsUpdate(BaseModel):
    new_customer_purchases_enabled: Optional[bool] = None
    bot_addon_sales_enabled: Optional[bool] = None
    gateway_temporarily_disabled: Optional[bool] = None
    card_to_card_temporarily_disabled: Optional[bool] = None


@router.get("/subscription-sales")
async def get_subscription_sales_settings(
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    rows = session.exec(
        select(SiteSetting).where(SiteSetting.key.in_(SUBSCRIPTION_SALES_DEFAULTS.keys()))
    ).all()
    stored = {row.key: row.value for row in rows}
    if "bot_addon_sales_enabled" not in stored:
        legacy = session.exec(
            select(SiteSetting).where(SiteSetting.key == "trading_bot_sales_enabled")
        ).first()
        if legacy is not None:
            stored["bot_addon_sales_enabled"] = legacy.value
    payment_rows = session.exec(
        select(SiteSetting).where(
            SiteSetting.key.in_(["gateway_temporarily_disabled", "card_to_card_temporarily_disabled"])
        )
    ).all()
    payment_stored = {row.key: row.value for row in payment_rows}
    plan_rows = session.exec(
        select(SiteSetting).where(SiteSetting.key.startswith("plan_temporarily_disabled:"))
    ).all()
    disabled_plan_ids = sorted(
        row.key[len("plan_temporarily_disabled:"):]
        for row in plan_rows
        if row.value is not None and row.value.strip().lower() in {"true", "1", "on", "yes"}
    )
    return {
        **{
            key: stored.get(key, default).strip().lower() not in {"false", "0", "off", "no"}
            for key, default in SUBSCRIPTION_SALES_DEFAULTS.items()
        },
        "gateway_temporarily_disabled": (
            payment_stored.get("gateway_temporarily_disabled", "false").strip().lower()
            in {"true", "1", "on", "yes"}
        ),
        "card_to_card_temporarily_disabled": (
            payment_stored.get("card_to_card_temporarily_disabled", "false").strip().lower()
            in {"true", "1", "on", "yes"}
        ),
        "disabled_plan_ids": disabled_plan_ids,
    }


@router.post("/subscription-sales")
async def update_subscription_sales_settings(
    req: SubscriptionSalesSettingsUpdate,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    values = {}
    if req.new_customer_purchases_enabled is not None:
        values["new_customer_purchases_enabled"] = "true" if req.new_customer_purchases_enabled else "false"
    if req.bot_addon_sales_enabled is not None:
        values["bot_addon_sales_enabled"] = "true" if req.bot_addon_sales_enabled else "false"
    if req.gateway_temporarily_disabled is not None:
        values["gateway_temporarily_disabled"] = "true" if req.gateway_temporarily_disabled else "false"
    if req.card_to_card_temporarily_disabled is not None:
        values["card_to_card_temporarily_disabled"] = "true" if req.card_to_card_temporarily_disabled else "false"
    now = datetime.now(timezone.utc)
    for key, value in values.items():
        row = session.exec(select(SiteSetting).where(SiteSetting.key == key)).first()
        if row is None:
            row = SiteSetting(key=key, value=value, updated_by=admin.phone, updated_at=now)
        else:
            row.value = value
            row.updated_by = admin.phone
            row.updated_at = now
        session.add(row)
    session.add(SubscriptionLog(
        user_id=admin.id,
        admin_phone=admin.phone,
        action_type="subscription_sales_settings",
        description="; ".join(f"{key}={value}" for key, value in values.items()) or "no_changes",
    ))
    session.commit()
    updated = await get_subscription_sales_settings(admin=admin, session=session)
    return {"ok": True, **updated}


@router.get("/pricing")
async def get_pricing_settings(session: Session = Depends(get_session)):
    """Public catalog; product metadata comes from PLANS and prices from admin settings."""
    settings_rows = session.exec(select(PricingSettings)).all()
    saved = {row.plan_id: row for row in settings_rows}
    disabled_rows = session.exec(
        select(SiteSetting).where(SiteSetting.key.startswith("plan_temporarily_disabled:"))
    ).all()
    disabled_plans = {
        row.key[len("plan_temporarily_disabled:"):]: (
            row.value is not None and row.value.strip().lower() in {"true", "1", "on", "yes"}
        )
        for row in disabled_rows
    }
    result = {}
    for plan_id, plan in PLANS.items():
        if plan_id == "free" or plan.get("is_bundle"):
            continue
        row = saved.get(plan_id)
        price = int(row.price) if row is not None else int(plan.get("price", 0))
        old_price = int(row.old_price) if row is not None else int(plan.get("old_price", 0))
        discount = int(row.discount) if row is not None else int(plan.get("discount", 0))
        if old_price > 0 and price == 0:
            discount = 100
        result[plan_id] = {
            "id": plan_id,
            "title": plan.get("title", plan_id),
            "days": int(plan.get("days", 30)),
            "price": price,
            "old_price": old_price,
            "discount": max(0, min(100, discount)),
            "popular": bool(row.popular) if row is not None else False,
            "requires_base_subscription": bool(plan.get("requires_base_subscription", False)),
            "is_addon": bool(plan.get("is_addon", False)),
            "temporarily_disabled": bool(disabled_plans.get(plan_id, False)),
        }
    return result


# ─── ذخیره قیمت‌ها (فقط برای ادمین) ───
class PricingUpdateItem(BaseModel):
    plan_id: str
    price: int
    old_price: int
    discount: int
    popular: bool
    temporarily_disabled: bool = False


@router.post("/pricing/update")
async def update_pricing_settings(
    items: list[PricingUpdateItem],
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    allowed_plan_ids = set(PLANS) - {"free"} - set(BOT_BUNDLE_PLAN_MAP)
    seen_plan_ids = set()
    for item in items:
        if item.plan_id not in allowed_plan_ids:
            raise HTTPException(status_code=400, detail="پلن قیمت‌گذاری نامعتبر است")
        if item.plan_id in seen_plan_ids:
            raise HTTPException(status_code=400, detail="پلن تکراری در درخواست قیمت‌گذاری")
        if item.price < 0 or item.old_price < 0 or not 0 <= item.discount <= 100:
            raise HTTPException(status_code=400, detail="قیمت و تخفیف باید معتبر و غیرمنفی باشند")
        seen_plan_ids.add(item.plan_id)

    for item in items:
        discount = 100 if item.price == 0 and item.old_price > 0 else item.discount
        existing = session.exec(
            select(PricingSettings).where(PricingSettings.plan_id == item.plan_id)
        ).first()
        if existing:
            existing.price = item.price
            existing.old_price = item.old_price
            existing.discount = discount
            existing.popular = item.popular
            existing.updated_at = datetime.now(timezone.utc)
            session.add(existing)
        else:
            session.add(
                PricingSettings(
                    plan_id=item.plan_id,
                    price=item.price,
                    old_price=item.old_price,
                    discount=discount,
                    popular=item.popular,
                )
            )
        disable_key = f"plan_temporarily_disabled:{item.plan_id}"
        disable_val = "true" if item.temporarily_disabled else "false"
        disable_row = session.exec(
            select(SiteSetting).where(SiteSetting.key == disable_key)
        ).first()
        if disable_row is None:
            session.add(
                SiteSetting(
                    key=disable_key,
                    value=disable_val,
                    updated_by=admin.phone,
                    updated_at=datetime.now(timezone.utc),
                )
            )
        else:
            disable_row.value = disable_val
            disable_row.updated_by = admin.phone
            disable_row.updated_at = datetime.now(timezone.utc)
            session.add(disable_row)
    session.commit()
    return {"ok": True, "message": "قیمت‌ها با موفقیت به‌روزرسانی شدند"}


class TradingBotSalesToggle(BaseModel):
    enabled: bool


@router.get("/trading-bot-sales")
async def get_trading_bot_sales_status(session: Session = Depends(get_session)):
    row = session.exec(select(SiteSetting).where(SiteSetting.key == "trading_bot_sales_enabled")).first()
    enabled = row is None or str(row.value).strip().lower() not in {"0", "false", "off", "disabled"}
    return {"ok": True, "enabled": enabled}


@router.put("/trading-bot-sales")
async def update_trading_bot_sales_status(
    body: TradingBotSalesToggle,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    row = session.exec(select(SiteSetting).where(SiteSetting.key == "trading_bot_sales_enabled")).first()
    if row is None:
        row = SiteSetting(key="trading_bot_sales_enabled", value="true")
    row.value = "true" if body.enabled else "false"
    row.updated_by = str(admin.id)
    row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    return {"ok": True, "enabled": body.enabled}




def _safe_bot_diagnostic_value(value, *, depth: int = 0):
    """Bound and redact event payloads before exposing admin diagnostic exports."""
    if depth > 5:
        return "[depth-limited]"
    if isinstance(value, dict):
        cleaned = {}
        for key, item in list(value.items())[:80]:
            name = str(key)
            lowered = name.lower()
            if any(part in lowered for part in ("secret", "token", "password", "private_key", "credential", "api_key", "user_id")):
                continue
            cleaned[name[:80]] = _safe_bot_diagnostic_value(item, depth=depth + 1)
        return cleaned
    if isinstance(value, list):
        return [_safe_bot_diagnostic_value(item, depth=depth + 1) for item in value[:100]]
    if isinstance(value, str):
        return value[:1000]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)[:300]


def _paper_position_diagnostic_state(raw_state: str) -> dict:
    """Expose only the deterministic paper-position fields needed for debugging."""
    try:
        state = json.loads(raw_state or "{}")
    except (TypeError, ValueError, json.JSONDecodeError):
        return {"state_parse_error": True}
    if not isinstance(state, dict):
        return {"state_parse_error": True}
    allowed = (
        "side", "entry_price", "quantity", "remaining_quantity", "stop_loss",
        "take_profits", "entry_fee_remaining", "realized_gross_pnl",
        "realized_fees", "renewal_fees", "executed_take_profits",
        "margin_usdt", "initial_margin_usdt", "leverage", "risk_profile",
        "move_stop_to_breakeven_after_tp1", "breakeven_activated",
        "cost_profile_snapshot", "last_candle_closed_at",
    )
    return {
        key: _safe_bot_diagnostic_value(state[key])
        for key in allowed if key in state
    }


def _diagnostic_decimal(value) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("0")
    return number if number.is_finite() else Decimal("0")


_PAPER_WORKER_DIAGNOSTIC_JOBS = {
    "trading_bot_paper_position_manager": ("مدیریت موقعیت‌های باز", 180),
    "trading_bot_paper_quote_exit_manager": ("پایش لحظه‌ای حد سود و ضرر", 30),
    "trading_bot_paper_auto_entry": ("ورود خودکار دمو", 900),
    "trading_bot_opportunity_scanner": ("بررسی فرصت‌ها", 1800),
}


def _paper_worker_runtime_status(now: datetime) -> dict:
    """Read the shared Scheduler heartbeat and per-job completion timestamps."""
    status_path = BASE_DIR / "data" / "scheduler_status.json"
    try:
        payload = json.loads(status_path.read_text(encoding="utf-8"))
        heartbeat = datetime.fromisoformat(payload["heartbeat_at"])
        if heartbeat.tzinfo is None:
            heartbeat = heartbeat.replace(tzinfo=timezone.utc)
        heartbeat_age = max(0, int((now - heartbeat.astimezone(timezone.utc)).total_seconds()))
        scheduler_status = {"status": "healthy" if heartbeat_age <= 180 else "stale", "heartbeat_at": heartbeat.isoformat(), "age_seconds": heartbeat_age}
        scheduled_ids = {str(item.get("id")) for item in payload.get("jobs", []) if isinstance(item, dict) and item.get("id")}
        recorded_workers = payload.get("worker_jobs")
        if not isinstance(recorded_workers, dict):
            recorded_workers = {}
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        scheduler_status = {"status": "unknown", "heartbeat_at": None, "age_seconds": None}
        scheduled_ids = set()
        recorded_workers = {}

    workers = {}
    for job_id, (label, stale_after_seconds) in _PAPER_WORKER_DIAGNOSTIC_JOBS.items():
        recorded = recorded_workers.get(job_id)
        if not isinstance(recorded, dict):
            recorded = {}
        enabled = job_id in scheduled_ids and recorded.get("enabled") is not False
        last_completed_at = recorded.get("last_completed_at")
        last_age_seconds = None
        if isinstance(last_completed_at, str):
            try:
                completed = datetime.fromisoformat(last_completed_at)
                if completed.tzinfo is None:
                    completed = completed.replace(tzinfo=timezone.utc)
                last_age_seconds = max(0, int((now - completed.astimezone(timezone.utc)).total_seconds()))
            except ValueError:
                last_age_seconds = None
        if scheduler_status["status"] == "unknown":
            status = "unknown"
        elif not enabled:
            status = "disabled"
        elif last_age_seconds is None:
            status = "waiting"
        elif recorded.get("last_status") == "error":
            status = "error"
        elif last_age_seconds > stale_after_seconds:
            status = "stale"
        else:
            status = "healthy"
        raw_cycle_stats = recorded.get("last_cycle_stats")
        cycle_stats = None
        if isinstance(raw_cycle_stats, dict):
            cycle_stats = {}
            for key in (
                "sessions_seen", "positions_seen", "processed", "skipped",
                "skip_no_new_closed_candles", "duplicates", "expired_positions",
                "positions_closed", "take_profit_fills", "blocked_cost_profile",
                "daily_baseline_errors", "errors", "ambiguous_intrabar",
                "fills", "closed_positions", "partial_stops", "partial_take_profits",
                "stale_quotes", "stale_trades", "ambiguous", "blocked_depth",
                "stop_latches", "active_symbols", "subscribed_symbols",
                "symbol_universe_overflow",
            ):
                try:
                    cycle_stats[key] = max(0, min(1_000_000, int(raw_cycle_stats.get(key) or 0)))
                except (TypeError, ValueError, OverflowError):
                    continue
        workers[job_id] = {
            "label": label, "enabled": enabled, "status": status,
            "last_completed_at": last_completed_at, "age_seconds": last_age_seconds,
            "interval_seconds": recorded.get("interval_seconds"),
            "last_error": recorded.get("last_error"),
            "last_cycle_at": recorded.get("last_cycle_at"),
            "last_cycle_status": recorded.get("last_cycle_status"),
            "last_cycle_stats": cycle_stats,
        }
    return {"scheduler": scheduler_status, "workers": workers}

@router.get("/trading-bot/diagnostics")
def get_trading_bot_diagnostics(
    hours: int = 24,
    limit: int = 200,
    _admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    """Return a bounded, secret-redacted, AI-friendly operational report for paper bot."""
    hours = max(1, min(int(hours), 168))
    limit = max(10, min(int(limit), 500))
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=hours)

    sessions = session.exec(
        select(TradingBotPaperSession)
        .where(
            (TradingBotPaperSession.status == "active")
            | (TradingBotPaperSession.updated_at >= since)
        )
        .order_by(TradingBotPaperSession.updated_at.desc())
        .limit(limit)
    ).all()
    user_ids = sorted({row.user_id for row in sessions})
    events = session.exec(
        select(TradingBotPaperEvent)
        .where(TradingBotPaperEvent.created_at >= since)
        .order_by(TradingBotPaperEvent.created_at.desc())
        .limit(limit)
    ).all()
    positions = session.exec(
        select(TradingBotPaperPosition)
        .where(TradingBotPaperPosition.status == "open")
        .order_by(TradingBotPaperPosition.updated_at.desc())
        .limit(limit)
    ).all()
    closed_positions = session.exec(
        select(TradingBotPaperPosition)
        .where(
            TradingBotPaperPosition.status == "closed",
            TradingBotPaperPosition.closed_at >= since,
        )
        .order_by(TradingBotPaperPosition.closed_at.desc())
        .limit(limit)
    ).all()
    fills = session.exec(
        select(TradingBotPaperFill)
        .where(TradingBotPaperFill.created_at >= since)
        .order_by(TradingBotPaperFill.created_at.desc())
        .limit(limit)
    ).all()

    event_counts = session.exec(
        select(TradingBotPaperEvent.event_type, func.count(TradingBotPaperEvent.id))
        .where(TradingBotPaperEvent.created_at >= since)
        .group_by(TradingBotPaperEvent.event_type)
    ).all()
    user_event_counts = session.exec(
        select(
            TradingBotPaperEvent.user_id,
            TradingBotPaperEvent.event_type,
            func.count(TradingBotPaperEvent.id),
        )
        .where(TradingBotPaperEvent.created_at >= since)
        .group_by(TradingBotPaperEvent.user_id, TradingBotPaperEvent.event_type)
    ).all()
    user_open_counts = session.exec(
        select(TradingBotPaperPosition.user_id, func.count(TradingBotPaperPosition.id))
        .where(TradingBotPaperPosition.status == "open")
        .group_by(TradingBotPaperPosition.user_id)
    ).all()
    user_active_session_counts = session.exec(
        select(TradingBotPaperSession.user_id, func.count(TradingBotPaperSession.id))
        .where(TradingBotPaperSession.status == "active")
        .group_by(TradingBotPaperSession.user_id)
    ).all()
    user_closed_counts = session.exec(
        select(TradingBotPaperPosition.user_id, func.count(TradingBotPaperPosition.id))
        .where(TradingBotPaperPosition.status == "closed", TradingBotPaperPosition.closed_at >= since)
        .group_by(TradingBotPaperPosition.user_id)
    ).all()
    user_fill_counts = session.exec(
        select(TradingBotPaperFill.user_id, func.count(TradingBotPaperFill.id))
        .where(TradingBotPaperFill.created_at >= since)
        .group_by(TradingBotPaperFill.user_id)
    ).all()
    fill_count = session.exec(
        select(func.count(TradingBotPaperFill.id))
        .where(TradingBotPaperFill.created_at >= since)
    ).one()
    cost_event_count = session.exec(
        select(func.count(TradingBotPaperCostEvent.id))
        .where(TradingBotPaperCostEvent.created_at >= since)
    ).one()

    active_session_count = session.exec(
        select(func.count(TradingBotPaperSession.id))
        .where(TradingBotPaperSession.status == "active")
    ).one()
    open_position_count = session.exec(
        select(func.count(TradingBotPaperPosition.id))
        .where(TradingBotPaperPosition.status == "open")
    ).one()
    closed_position_count = session.exec(
        select(func.count(TradingBotPaperPosition.id))
        .where(TradingBotPaperPosition.status == "closed", TradingBotPaperPosition.closed_at >= since)
    ).one()

    per_user = {}
    for user_id, event_type, count in user_event_counts:
        item = per_user.setdefault(int(user_id), {
            "user_id": int(user_id), "events": 0, "worker_errors": 0,
            "worker_blocked": 0, "entry_rejections": 0, "opportunity_scans": 0,
        })
        item["events"] += int(count)
        if event_type == "worker_error":
            item["worker_errors"] += int(count)
        elif event_type == "worker_blocked":
            item["worker_blocked"] += int(count)
        elif event_type == "paper_entry_rejected":
            item["entry_rejections"] += int(count)
        elif event_type == "opportunity_scan":
            item["opportunity_scans"] += int(count)
    for user_id, count in user_open_counts:
        per_user.setdefault(int(user_id), {"user_id": int(user_id), "events": 0, "worker_errors": 0, "worker_blocked": 0, "entry_rejections": 0})["open_positions"] = int(count)
    for user_id, count in user_active_session_counts:
        per_user.setdefault(int(user_id), {"user_id": int(user_id), "events": 0, "worker_errors": 0, "worker_blocked": 0, "entry_rejections": 0})["active_sessions"] = int(count)
    for user_id, count in user_closed_counts:
        per_user.setdefault(int(user_id), {"user_id": int(user_id), "events": 0, "worker_errors": 0, "worker_blocked": 0, "entry_rejections": 0})["closed_positions"] = int(count)
    for user_id, count in user_fill_counts:
        per_user.setdefault(int(user_id), {"user_id": int(user_id), "events": 0, "worker_errors": 0, "worker_blocked": 0, "entry_rejections": 0})["fills"] = int(count)
    for row in sessions:
        item = per_user.setdefault(int(row.user_id), {
            "user_id": int(row.user_id), "events": 0, "worker_errors": 0,
            "worker_blocked": 0, "entry_rejections": 0, "opportunity_scans": 0,
        })
        item["realized_pnl_usdt"] = item.get("realized_pnl_usdt", Decimal("0")) + _diagnostic_decimal(row.realized_pnl)
        item["unrealized_pnl_usdt"] = item.get("unrealized_pnl_usdt", Decimal("0")) + _diagnostic_decimal(row.unrealized_pnl)

    gross_realized_pnl_total = Decimal("0")
    net_realized_pnl_total = Decimal("0")
    for row in [*positions, *closed_positions]:
        item = per_user.setdefault(int(row.user_id), {
            "user_id": int(row.user_id), "events": 0, "worker_errors": 0,
            "worker_blocked": 0, "entry_rejections": 0, "opportunity_scans": 0,
        })
        state = _paper_position_diagnostic_state(row.state_json)
        gross_realized = _diagnostic_decimal(state.get("realized_gross_pnl"))
        net_realized = _diagnostic_decimal(row.realized_pnl)
        gross_realized_pnl_total += gross_realized
        net_realized_pnl_total += net_realized
        item["gross_realized_pnl_usdt"] = item.get("gross_realized_pnl_usdt", Decimal("0")) + gross_realized
        item["net_realized_pnl_usdt"] = item.get("net_realized_pnl_usdt", Decimal("0")) + net_realized

    simulated_fill_fees_total = Decimal("0")
    simulated_fill_slippage_total = Decimal("0")
    for row in fills:
        item = per_user.setdefault(int(row.user_id), {
            "user_id": int(row.user_id), "events": 0, "worker_errors": 0,
            "worker_blocked": 0, "entry_rejections": 0, "opportunity_scans": 0,
        })
        fee = _diagnostic_decimal(row.fee)
        slippage = _diagnostic_decimal(row.slippage)
        simulated_fill_fees_total += fee
        simulated_fill_slippage_total += slippage
        item["simulated_fill_fees_usdt"] = item.get("simulated_fill_fees_usdt", Decimal("0")) + fee
        item["simulated_fill_slippage_usdt"] = item.get("simulated_fill_slippage_usdt", Decimal("0")) + slippage

    for item in per_user.values():
        item.setdefault("open_positions", 0)
        item.setdefault("active_sessions", 0)
        item.setdefault("closed_positions", 0)
        item.setdefault("fills", 0)
        item.setdefault("opportunity_scans", 0)
        item.setdefault("gross_realized_pnl_usdt", Decimal("0"))
        item.setdefault("net_realized_pnl_usdt", Decimal("0"))
        item.setdefault("simulated_fill_fees_usdt", Decimal("0"))
        item.setdefault("simulated_fill_slippage_usdt", Decimal("0"))
        item["realized_pnl_usdt"] = format(item.get("realized_pnl_usdt", Decimal("0")), "f")
        item["unrealized_pnl_usdt"] = format(item.get("unrealized_pnl_usdt", Decimal("0")), "f")
        item["gross_realized_pnl_usdt"] = format(item["gross_realized_pnl_usdt"], "f")
        item["net_realized_pnl_usdt"] = format(item["net_realized_pnl_usdt"], "f")
        item["simulated_fill_fees_usdt"] = format(item["simulated_fill_fees_usdt"], "f")
        item["simulated_fill_slippage_usdt"] = format(item["simulated_fill_slippage_usdt"], "f")
    diagnostic_user_ids = sorted(per_user)
    diagnostic_users = session.exec(
        select(User).where(User.id.in_(diagnostic_user_ids))
    ).all() if diagnostic_user_ids else []
    user_number_by_id = {
        int(row.id): str(row.phone or "").strip() or "ثبت‌نشده"
        for row in diagnostic_users
    }
    for user_id, item in per_user.items():
        item["user_number"] = user_number_by_id.get(int(user_id), "ثبت‌نشده")
    user_summaries = sorted(({key: value for key, value in item.items() if key != "user_id"} for item in per_user.values()), key=lambda item: (item["worker_errors"] + item["entry_rejections"], item["events"]), reverse=True)

    event_rows = []
    for row in events:
        try:
            payload = json.loads(row.payload_json or "{}")
        except (TypeError, ValueError, json.JSONDecodeError):
            payload = {"payload_parse_error": True}
        event_rows.append({
            "event_id": row.id,
            "event_key": row.event_key,
            "event_type": row.event_type,
            "user_number": user_number_by_id.get(int(row.user_id), "ثبت‌نشده"),
            "session_id": row.session_id,
            "position_id": row.position_id,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "payload": _safe_bot_diagnostic_value(payload),
        })

    session_rows = []
    for row in sessions:
        try:
            config = json.loads(row.config_json or "{}")
        except (TypeError, ValueError, json.JSONDecodeError):
            config = {}
        safe_config = {}
        if isinstance(config, dict):
            for key in ("risk_settings", "opportunity_preferences", "paper_execution_costs", "paper_auto_entry_enabled", "mode", "selected_account_mode"):
                if key in config:
                    safe_config[key] = _safe_bot_diagnostic_value(config[key])
        session_rows.append({
            "session_id": row.id,
            "user_number": user_number_by_id.get(int(row.user_id), "ثبت‌نشده"),
            "provider": row.provider,
            "status": row.status,
            "initial_equity": row.initial_equity,
            "current_equity": row.current_equity,
            "realized_pnl": row.realized_pnl,
            "unrealized_pnl": row.unrealized_pnl,
            "started_at": row.started_at.isoformat() if row.started_at else None,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            "config": safe_config,
        })

    closed_position_rows = [{
        "position_id": row.id,
        "session_id": row.session_id,
        "symbol": row.symbol,
        "timeframe": row.timeframe,
        "side": row.side,
        "realized_pnl": row.realized_pnl,
        "unrealized_pnl": row.unrealized_pnl,
        "net_equity_pnl": row.net_equity_pnl,
        "opened_at": row.opened_at.isoformat() if row.opened_at else None,
        "closed_at": row.closed_at.isoformat() if row.closed_at else None,
        "state": _paper_position_diagnostic_state(row.state_json),
    } for row in closed_positions]

    fill_rows = [{
        "fill_id": row.id,
        "session_id": row.session_id,
        "position_id": row.position_id,
        "reason": row.reason,
        "price": row.price,
        "quantity": row.quantity,
        "fee": row.fee,
        "slippage": row.slippage,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in fills]

    position_rows = [{
        "position_id": row.id,
        "session_id": row.session_id,
        "symbol": row.symbol,
        "timeframe": row.timeframe,
        "side": row.side,
        "status": row.status,
        "realized_pnl": row.realized_pnl,
        "unrealized_pnl": row.unrealized_pnl,
        "net_equity_pnl": row.net_equity_pnl,
        "opened_at": row.opened_at.isoformat() if row.opened_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "state": _paper_position_diagnostic_state(row.state_json),
    } for row in positions]

    return {
        "ok": True,
        "diagnostic_schema_version": 1,
        "generated_at": now.isoformat(),
        "window_hours": hours,
        "worker_status": _paper_worker_runtime_status(now),
        "truncated": any(len(rows) >= limit for rows in (events, sessions, positions, closed_positions, fills)),
        "summary": {
            "active_sessions": int(active_session_count or 0),
            "open_positions": int(open_position_count or 0),
            "closed_positions_in_window": int(closed_position_count or 0),
            "users_in_recent_sessions": len(user_ids),
            "events_in_window_returned": len(event_rows),
            "fills_in_window": int(fill_count or 0),
            "cost_events_in_window": int(cost_event_count or 0),
            "worker_errors": sum(int(count) for event_type, count in event_counts if event_type == "worker_error"),
            "worker_blocked": sum(int(count) for event_type, count in event_counts if event_type == "worker_blocked"),
            "opportunity_scans": sum(int(count) for event_type, count in event_counts if event_type == "opportunity_scan"),
            "entry_rejections": sum(int(count) for event_type, count in event_counts if event_type == "paper_entry_rejected"),
            "gross_realized_pnl_usdt": format(gross_realized_pnl_total, "f"),
            "session_realized_pnl_usdt": format(sum((_diagnostic_decimal(row.realized_pnl) for row in sessions), Decimal("0")), "f"),
            "net_realized_pnl_usdt": format(net_realized_pnl_total, "f"),
            "session_unrealized_pnl_usdt": format(sum((_diagnostic_decimal(row.unrealized_pnl) for row in sessions), Decimal("0")), "f"),
            "net_unrealized_pnl_usdt": format(sum((_diagnostic_decimal(row.unrealized_pnl) for row in sessions), Decimal("0")), "f"),
            "simulated_fill_fees_usdt": format(simulated_fill_fees_total, "f"),
            "simulated_fill_slippage_usdt": format(simulated_fill_slippage_total, "f"),
            "events_by_type": {str(event_type): int(count) for event_type, count in event_counts},
        },
        "sessions": session_rows,
        "user_summaries": user_summaries,
        "open_positions": position_rows,
        "recent_closed_positions": closed_position_rows,
        "fills": fill_rows,
        "events": event_rows,
        "security": {
            "live_orders_enabled": False,
            "withdrawals_enabled": False,
            "credentials_included": False,
            "personal_contact_data_included": True,
            "user_numbers_included": True,
            "internal_user_ids_exposed": False,
            "payloads_redacted": True,
        },
    }


@router.delete("/site-stats/override/{key}")
async def admin_delete_site_stats_override(
    key: str,
    _admin=Depends(require_admin),
    session: Session = Depends(get_session),
):
    existing = session.exec(
        select(SiteStatsOverride).where(SiteStatsOverride.key == key)
    ).first()
    if existing:
        session.delete(existing)
        session.commit()
    return {"ok": True, "deleted": key}
