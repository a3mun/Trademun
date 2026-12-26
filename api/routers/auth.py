"""
api/routers/auth.py
ورود و ثبت‌نام با OTP + ورود با رمز عبور
"""

import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException, Request, Body
from sqlmodel import Session, select
from passlib.context import CryptContext

from api.auth import (
    create_access_token,
    generate_otp,
    get_current_user,
    is_admin_phone,
    is_valid_phone,
    normalize_phone,
    save_otp,
    verify_otp,
    verify_password,
    get_password_hash,
)
from api.config import settings
from api.database import get_session
from api.deps import rate_limit, rate_limit_for
from api.models import Subscription, User
from api.schemas import (
    SendOTPRequest,
    SendOTPResponse,
    TokenResponse,
    UserRead,
    VerifyOTPRequest,
    UpdateProfileRequest,
)
from services.sms import send_otp_sms

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/send-otp", response_model=SendOTPResponse)
async def send_otp(
    req: SendOTPRequest, request: Request, session: Session = Depends(get_session)
):
    phone = normalize_phone(req.phone)
    if not is_valid_phone(phone):
        raise HTTPException(status_code=400, detail="شماره نامعتبر")
    # Per-number protection prevents repeated sends; the IP ceiling catches
    # scripts rotating through many phone numbers without penalizing normal use.
    rate_limit(f"otp:{phone}", limit=3, window_sec=300)
    rate_limit_for(request, "otp_send_ip", limit=20, window_sec=600)
    code = generate_otp()
    save_otp(session, phone, code, ttl_seconds=300)
    sent = send_otp_sms(phone, code)
    if not sent:
        raise HTTPException(status_code=503, detail="ارسال پیامک ناموفق بود")
    return SendOTPResponse(retry_after=60)


@router.post("/verify-otp", response_model=TokenResponse)
async def verify_otp_endpoint(
    req: VerifyOTPRequest, request: Request, session: Session = Depends(get_session)
):
    phone = normalize_phone(req.phone)
    if not is_valid_phone(phone):
        raise HTTPException(status_code=400, detail="شماره نامعتبر")
    rate_limit(f"verify:{phone}", limit=10, window_sec=300)
    if not verify_otp(session, phone, req.code):
        raise HTTPException(status_code=401, detail="کد نامعتبر")

    user = session.exec(select(User).where(User.phone == phone)).first()
    is_new = user is None
    now = datetime.now(timezone.utc)
    ip = request.client.host if request.client else "نامشخص"
    user_agent = request.headers.get("user-agent", "نامشخص")
    admin_by_config = is_admin_phone(phone)

    if user is None:
        # ساخت کاربر جدید + پلن رایگان
        user = User(
            phone=phone,
            is_active=True,
            is_admin=admin_by_config,
            last_login=now,
            last_ip=ip,
            last_user_agent=user_agent,
        )
        session.add(user)
        session.commit()
        session.refresh(user)

        sub = Subscription(
            user_id=user.id,
            plan="free",
            start_date=now,
            end_date=now + timedelta(days=settings.FREE_PLAN_DAYS),
            status="active",
        )
        session.add(sub)
        session.commit()

        # 🔴 فاز ۱۶.۳ — پیامک اطلاع‌رسانی به ادمین (فقط برای کاربر جدید)
        try:
            from services.sms import send_new_user_sms

            send_new_user_sms(phone)
        except Exception as e:
            logger.warning(f"[SMS] اطلاع‌رسانی به ادمین ناموفق: {e}")

        try:
            from api.routers.admin_ws import notify_admins

            await notify_admins(
                {
                    "type": "new_user",
                    "id": user.id,
                    "user_phone": phone,
                    "full_name": user.full_name or "نامشخص",
                    "message": f"👤 کاربر جدید ثبت‌نام کرد: {phone}",
                }
            )
        except Exception as e:
            logger.warning(f"[Notify] WebSocket admin failed: {e}")

    else:
        # نقش ادمین کاربران موجود فقط از مسیر مدیریت نقش توسط مدیر اصلی تغییر می‌کند.
        # ورود مجدد با OTP نباید مدیر دوم را به کاربر عادی تنزل دهد یا نقش حذف‌شده را برگرداند.
        user.last_login = now
        user.last_ip = ip
        user.last_user_agent = user_agent
        session.add(user)
        session.commit()
        session.refresh(user)

    token = create_access_token(user.phone, is_admin=bool(user.is_admin))
    return TokenResponse(
        access_token=token,
        user=UserRead.model_validate(user, from_attributes=True),
        is_new_user=is_new,
    )


# ═══════════════════════════════════════════════════════════
# 🔴 اندپوینت جدید: ورود با رمز عبور
# ═══════════════════════════════════════════════════════════
@router.post("/login", response_model=TokenResponse)
async def login_with_password(
    request: Request,
    phone: str = Body(...),
    password: str = Body(...),
    session: Session = Depends(get_session),
):
    phone = normalize_phone(phone)
    # 🔒 جلوگیری از حدس زدن رمز (هم بر اساس شماره، هم IP)
    rate_limit(f"login:{phone}", limit=10, window_sec=300)
    rate_limit_for(request, "login_ip", limit=30, window_sec=300)
    user = session.exec(select(User).where(User.phone == phone)).first()

    if (
        not user
        or not user.hashed_password
        or not verify_password(password, user.hashed_password)
    ):
        raise HTTPException(status_code=401, detail="شماره یا رمز عبور اشتباه است")

    token = create_access_token(user.phone, is_admin=user.is_admin)

    return TokenResponse(
        access_token=token,
        user=UserRead.model_validate(user, from_attributes=True),
        is_new_user=False,
    )


@router.get("/me")
async def me(
    user: User = Depends(get_current_user), session: Session = Depends(get_session)
):
    # ثبت حضور فقط در اولین درخواست موفق هر روز تقویمی تهران.
    # درخواست‌های بعدی همان روز فقط مقدار را می‌خوانند و هیچ UPDATE ندارند.
    now_utc = datetime.now(timezone.utc)
    tehran_today = now_utc.astimezone(ZoneInfo("Asia/Tehran")).date()
    last_seen = user.last_seen_at
    if last_seen is not None and last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=timezone.utc)
    if last_seen is None or last_seen.astimezone(ZoneInfo("Asia/Tehran")).date() != tehran_today:
        user.last_seen_at = now_utc
        session.add(user)
        session.commit()
        session.refresh(user)

    return {
        "ok": True,
        "user": {
            "id": user.id,
            "phone": user.phone,
            "full_name": user.full_name,
            "email": user.email,
            "is_active": user.is_active,
            "is_admin": user.is_admin,
            "created_at": user.created_at.isoformat(),
            "has_password": bool(user.hashed_password),
            "last_seen_at": (
                user.last_seen_at.isoformat() if user.last_seen_at else None
            ),
        },
    }


@router.put("/me")
async def update_profile(
    req: UpdateProfileRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """آپدیت نام نمایشی، ایمیل و رمز عبور (بدون نیاز به رمز فعلی)"""
    if req.full_name is not None:
        user.full_name = req.full_name

    if req.email is not None:
        if req.email and ("@" not in req.email or "." not in req.email):
            raise HTTPException(status_code=400, detail="ایمیل نامعتبر است")
        user.email = req.email

    if req.new_password:
        if len(req.new_password) < 6:
            raise HTTPException(
                status_code=400, detail="رمز جدید باید حداقل ۶ حرف باشد"
            )

        # 🔴 ذخیره رمز جدید (بدون نیاز به رمز فعلی)
        user.hashed_password = get_password_hash(req.new_password)

    session.add(user)
    session.commit()
    session.refresh(user)

    # 🔴 برگردوندن has_password بعد از ویرایش
    return {
        "ok": True,
        "user": {
            "id": user.id,
            "phone": user.phone,
            "full_name": user.full_name,
            "email": user.email,
            "is_active": user.is_active,
            "is_admin": user.is_admin,
            "created_at": user.created_at.isoformat(),
            "has_password": bool(user.hashed_password),
        },
    }




@router.delete("/password")
async def remove_password(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Remove the optional password credential; SMS OTP login remains available."""
    rate_limit(f"password_remove:{user.id}", limit=3, window_sec=3600)

    if user.hashed_password:
        user.hashed_password = None
        session.add(user)
        session.commit()
        session.refresh(user)

    return {
        "ok": True,
        "message": "رمز عبور حذف شد؛ ورود بعدی از طریق پیامک انجام می‌شود.",
        "has_password": bool(user.hashed_password),
    }
