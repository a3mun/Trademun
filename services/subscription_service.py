"""
Shared subscription lifecycle and activation/reservation logic.

All timestamps are stored as UTC-aware datetimes. A subscription is considered
current only when its persisted state and date window agree.
"""
import logging
import math
from datetime import datetime, timezone, timedelta

from sqlmodel import Session, select

from api.models import Subscription, User
from api.plans import BOT_ADDON_PLAN_ID, BOT_BUNDLE_PLAN_MAP, PLANS

logger = logging.getLogger(__name__)


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def sync_subscription_status(
    session: Session,
    user_id: int,
    now: datetime | None = None,
) -> bool:
    """
    Reconcile elapsed subscriptions, due reservations and legacy inconsistent
    rows for one user.

    Legacy repair: the old admin adjust-days endpoint could mark every active
    row expired while leaving its future date range intact. If no valid active
    row exists, the most recently-started expired row whose date window still
    covers now is restored to active. This does not reactivate genuinely
    expired rows because their end date is already past.
    """
    now = _utc(now or datetime.now(timezone.utc))
    rows = session.exec(
        select(Subscription)
        .where(Subscription.user_id == user_id)
        .order_by(Subscription.start_date.asc(), Subscription.created_at.asc())
    ).all()

    changed = False
    for sub in rows:
        start = _utc(sub.start_date)
        end = _utc(sub.end_date)

        if sub.status == "active":
            if start and start > now:
                sub.status = "reserved"
                changed = True
            elif end and end <= now:
                sub.status = "expired"
                changed = True
        elif sub.status == "reserved":
            if (end and end <= now) or (start and end and end <= start):
                sub.status = "expired"
                changed = True
        elif sub.status == "expired":
            # Repair a future-dated row incorrectly expired by the old
            # "expire all active subscriptions" admin logic.
            if start and start > now and end and end > start:
                sub.status = "reserved"
                changed = True

    active = [
        s for s in rows
        if s.plan != BOT_ADDON_PLAN_ID
        and s.status == "active"
        and (_utc(s.start_date) is None or _utc(s.start_date) <= now)
        and (_utc(s.end_date) is None or _utc(s.end_date) > now)
    ]

    if not active:
        recoverable_expired = [
            s for s in rows
            if s.plan != BOT_ADDON_PLAN_ID
            and s.status == "expired"
            and (_utc(s.start_date) is None or _utc(s.start_date) <= now)
            and _utc(s.end_date) is not None
            and _utc(s.end_date) > now
            and (
                _utc(s.start_date) is None
                or _utc(s.end_date) > _utc(s.start_date)
            )
        ]
        if recoverable_expired:
            recoverable_expired.sort(
                key=lambda s: (_utc(s.start_date) or now, s.id or 0),
                reverse=True,
            )
            recoverable_expired[0].status = "active"
            changed = True
        else:
            due_reserved = [
                s for s in rows
                if s.plan != BOT_ADDON_PLAN_ID
                and s.status == "reserved"
                and (_utc(s.start_date) is None or _utc(s.start_date) <= now)
                and (_utc(s.end_date) is None or _utc(s.end_date) > now)
            ]
            if due_reserved:
                due_reserved.sort(
                    key=lambda s: (_utc(s.start_date) or now, s.id or 0)
                )
                due_reserved[0].status = "active"
                changed = True

    due_bot_reserved = [
        sub for sub in rows
        if sub.plan == BOT_ADDON_PLAN_ID
        and sub.status == "reserved"
        and (_utc(sub.start_date) is None or _utc(sub.start_date) <= now)
        and (_utc(sub.end_date) is None or _utc(sub.end_date) > now)
    ]
    if due_bot_reserved:
        due_bot_reserved.sort(key=lambda sub: (_utc(sub.start_date) or now, sub.id or 0))
        due_bot_reserved[0].status = "active"
        changed = True

    if changed:
        session.add_all(rows)
        session.flush()
    return changed


def get_current_paid_subscription(
    session: Session,
    user_id: int,
    now: datetime | None = None,
) -> Subscription | None:
    """Return the valid paid subscription covering the current instant."""
    now = _utc(now or datetime.now(timezone.utc))
    rows = session.exec(
        select(Subscription)
        .where(Subscription.user_id == user_id)
        .where(Subscription.status == "active")
    ).all()
    candidates = [
        sub for sub in rows
        if sub.plan not in {"free", BOT_ADDON_PLAN_ID}
        and sub.end_date is not None
        and (_utc(sub.start_date) is None or _utc(sub.start_date) <= now)
        and _utc(sub.end_date) > now
    ]
    return max(candidates, key=lambda sub: _utc(sub.end_date)) if candidates else None


def get_current_bot_subscription(
    session: Session,
    user_id: int,
    now: datetime | None = None,
    *,
    commit: bool = False,
) -> Subscription | None:
    """Return the active bot add-on entitlement, independent of base-plan expiry."""
    now = _utc(now or datetime.now(timezone.utc))
    rows = session.exec(
        select(Subscription)
        .where(Subscription.user_id == user_id)
        .where(Subscription.plan == BOT_ADDON_PLAN_ID)
        .where(Subscription.status.in_(["active", "reserved"]))
        .order_by(Subscription.start_date.asc(), Subscription.created_at.asc())
    ).all()
    changed = False
    for sub in rows:
        start = _utc(sub.start_date)
        end = _utc(sub.end_date)
        if sub.status == "active" and start is not None and start > now:
            sub.status = "reserved"
            changed = True
        elif sub.status == "active" and (end is None or end <= now):
            sub.status = "expired"
            changed = True

    active = [
        sub for sub in rows
        if sub.status == "active"
        and sub.end_date is not None
        and (_utc(sub.start_date) is None or _utc(sub.start_date) <= now)
        and _utc(sub.end_date) > now
    ]
    current = max(active, key=lambda sub: _utc(sub.end_date)) if active else None
    if current is None:
        due = [
            sub for sub in rows
            if sub.status == "reserved"
            and sub.end_date is not None
            and (_utc(sub.start_date) is None or _utc(sub.start_date) <= now)
            and _utc(sub.end_date) > now
        ]
        if due:
            due.sort(key=lambda sub: (_utc(sub.start_date) or now, sub.id or 0))
            current = due[0]
            current.status = "active"
            changed = True

    if changed:
        session.flush()
        if commit:
            session.commit()
    return current


def activate_or_reserve_bot_subscription(
    session: Session,
    user_id: int,
    *,
    days: int | None = None,
) -> dict:
    """Activate or queue bot access for the selected term; a valid base subscription is required."""
    plan_info = PLANS[BOT_ADDON_PLAN_ID]
    user = session.exec(
        select(User).where(User.id == user_id).with_for_update()
    ).first()
    if not user:
        return {"ok": False, "error": "کاربر یافت نشد", "reason": "user_not_found"}

    now = datetime.now(timezone.utc)
    sync_subscription_status(session, user_id, now)
    if get_current_paid_subscription(session, user_id, now) is None:
        return {
            "ok": False,
            "error": "برای فعال‌سازی یا تمدید ربات، اشتراک حرفه‌ای فعال لازم است.",
            "reason": "base_subscription_required",
        }

    rows = session.exec(
        select(Subscription)
        .where(Subscription.user_id == user_id)
        .where(Subscription.plan == BOT_ADDON_PLAN_ID)
        .order_by(Subscription.start_date.asc(), Subscription.created_at.asc())
    ).all()
    existing_reserved = next(
        (
            sub for sub in rows
            if sub.status == "reserved"
            and (_utc(sub.end_date) is None or _utc(sub.end_date) > now)
        ),
        None,
    )
    if existing_reserved:
        return {
            "ok": False,
            "error": "تمدید ربات از قبل ثبت شده است.",
            "reason": "bot_subscription_already_reserved",
        }

    current = get_current_bot_subscription(session, user_id, now)
    is_reserved = current is not None
    start = _utc(current.end_date) if current is not None else now
    plan_days = max(1, min(int(days or plan_info.get("days") or 30), 365))
    new_end = (start + timedelta(days=plan_days)).replace(
        hour=23, minute=59, second=59, microsecond=0
    )
    if (new_end - now).total_seconds() > 365 * 86400:
        return {
            "ok": False,
            "error": "مدت دسترسی ربات نمی‌تواند بیش از یک سال تمدید شود.",
            "reason": "bot_subscription_365_limit",
        }

    new_sub = Subscription(
        user_id=user_id,
        plan=BOT_ADDON_PLAN_ID,
        start_date=start,
        end_date=new_end,
        status="reserved" if is_reserved else "active",
    )
    session.add(new_sub)
    session.flush()
    return {
        "ok": True,
        "new_sub_end": new_end,
        "is_reserved": is_reserved,
        "plan_info": plan_info,
        "subscription_id": new_sub.id,
    }


def activate_or_reserve_subscription(
    session: Session,
    user_id: int,
    plan: str,
) -> dict:
    """
    Add a paid subscription:
    - reserve after the end of the current valid paid subscription;
    - otherwise activate immediately;
    - reject a second unconsumed reservation;
    - enforce the 365-day cap against exact remaining duration.

    The function does not commit; the payment caller commits the payment and
    subscription together.
    """
    plan_info = PLANS.get(plan)
    if not plan_info:
        return {"ok": False, "error": "پلن نامعتبر است", "reason": "invalid_plan"}
    if plan in BOT_BUNDLE_PLAN_MAP:
        if get_current_paid_subscription(session, user_id) is not None:
            return {
                "ok": False,
                "error": "برای افزودن ربات به اشتراک فعال، گزینه دسترسی دمو را جداگانه انتخاب کنید.",
                "reason": "bundle_requires_new_base_subscription",
            }
        base_plan_id = BOT_BUNDLE_PLAN_MAP[plan]
        base_activation = activate_or_reserve_subscription(session, user_id, base_plan_id)
        if not base_activation.get("ok"):
            return base_activation
        bot_activation = activate_or_reserve_bot_subscription(
            session, user_id, days=int(PLANS[base_plan_id]["days"])
        )
        if not bot_activation.get("ok"):
            session.rollback()
            return bot_activation
        return {
            "ok": True,
            "new_sub_end": base_activation.get("new_sub_end"),
            "is_reserved": bool(base_activation.get("is_reserved")),
            "plan_info": plan_info,
            "subscription_id": base_activation.get("subscription_id"),
            "bot_subscription_id": bot_activation.get("subscription_id"),
            "bot_subscription_end": bot_activation.get("new_sub_end"),
            "bot_is_reserved": bool(bot_activation.get("is_reserved")),
        }
    if plan == BOT_ADDON_PLAN_ID:
        return activate_or_reserve_bot_subscription(session, user_id)

    # Serialize concurrent approvals for the same account on PostgreSQL.
    user = session.exec(
        select(User).where(User.id == user_id).with_for_update()
    ).first()
    if not user:
        return {"ok": False, "error": "کاربر یافت نشد", "reason": "user_not_found"}

    now = datetime.now(timezone.utc)
    sync_subscription_status(session, user_id, now)

    rows = session.exec(
        select(Subscription)
        .where(Subscription.user_id == user_id)
        .order_by(Subscription.end_date.desc(), Subscription.created_at.desc())
    ).all()

    existing_reserved = next(
        (
            s for s in rows
            if s.plan != BOT_ADDON_PLAN_ID
            and s.status == "reserved"
            and (_utc(s.end_date) is None or _utc(s.end_date) > now)
        ),
        None,
    )
    if existing_reserved:
        return {
            "ok": False,
            "error": "شما یک اشتراک رزرو دارید. ابتدا آن را مصرف کنید یا با پشتیبانی تماس بگیرید.",
            "reason": "already_reserved",
        }

    current_sub = get_current_paid_subscription(session, user_id, now)

    is_reserved = False
    if current_sub:
        end = _utc(current_sub.end_date)
        remaining_days = max(0, math.ceil((end - now).total_seconds() / 86400))
        plan_days = int(plan_info.get("days") or 0)
        if remaining_days + plan_days > 365:
            return {
                "ok": False,
                "error": (
                    f"مجموع اشتراک شما بیش از ۳۶۵ روز می‌شود "
                    f"(فعلی: {remaining_days} روز + جدید: {plan_days} روز)"
                ),
                "reason": "365_limit",
            }

        new_start = end
        new_end = new_start + timedelta(days=plan_days)
        new_end = new_end.replace(hour=23, minute=59, second=59, microsecond=0)
        new_sub = Subscription(
            user_id=user_id,
            plan=plan,
            start_date=new_start,
            end_date=new_end,
            status="reserved",
        )
        is_reserved = True
    else:
        plan_days = int(plan_info.get("days") or 0)
        new_start = now
        new_end = (now + timedelta(days=plan_days)).replace(
            hour=23, minute=59, second=59, microsecond=0
        )
        new_sub = Subscription(
            user_id=user_id,
            plan=plan,
            start_date=new_start,
            end_date=new_end,
            status="active",
        )

    session.add(new_sub)
    session.flush()
    return {
        "ok": True,
        "new_sub_end": new_end,
        "is_reserved": is_reserved,
        "plan_info": plan_info,
        "subscription_id": new_sub.id,
    }
