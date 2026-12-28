"""
services/payment_cleanup.py
پاکسازی تراکنش‌های pending زیبال که بعد از ۱۵ دقیقه تایید نشدن
"""

import logging
from datetime import datetime, timezone, timedelta
from sqlmodel import Session, select

from api.database import engine
from api.models import PaymentRequest

logger = logging.getLogger(__name__)


def cleanup_stale_zibal_payments():
    """Reconcile stale Zibal payments without approving an unverified amount."""
    with Session(engine) as session:
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(minutes=15)

        # Lock only stale rows so the callback and cleanup cannot both
        # activate the same payment. New pending payments remain unblocked.
        cutoff_naive = cutoff.replace(tzinfo=None)
        stale = session.exec(
            select(PaymentRequest)
            .where(PaymentRequest.payment_method == "zibal")
            .where(PaymentRequest.status == "pending")
            .where(PaymentRequest.created_at < cutoff_naive)
            .with_for_update(skip_locked=True)
        ).all()

        cleaned = 0
        for pr in stale:
            # 🔴 created_at ممکنه timezone نداشته باشه (SQLite)
            created = pr.created_at
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)

            if created < cutoff:
                # 🔴 قبل از reject، با زیبال چک کن که آیا واقعاً پرداخت شده یا نه
                from services.payment_zibal import verify_payment

                if pr.zibal_track_id:
                    result = verify_payment(pr.zibal_track_id)
                    if result.get("transient"):
                        logger.warning(
                            f"[Cleanup] خطای موقت در تایید تراکنش {pr.id}؛ در وضعیت pending باقی می‌ماند: {result.get('error')}"
                        )
                        continue
                    if result["ok"]:
                        gateway_amount = result.get("amount")
                        if gateway_amount is None:
                            pr.status = "needs_review"
                            pr.admin_note = "مبلغ تاییدشده از درگاه نامشخص است؛ نیازمند بررسی ادمین"
                            session.add(pr)
                            cleaned += 1
                            continue
                        try:
                            expected_toman = int(pr.amount or 0)
                            paid_rial = int(gateway_amount)
                        except (TypeError, ValueError, OverflowError):
                            expected_toman = 0
                            paid_rial = 0
                        expected_rial = expected_toman * 10
                        if expected_rial <= 0 or paid_rial != expected_rial:
                            pr.status = "needs_review"
                            pr.admin_note = (
                                "عدم تطابق مبلغ پرداخت؛ "
                                f"مبلغ مورد انتظار={expected_rial} ریال، مبلغ درگاه={gateway_amount!r} ریال"
                            )
                            session.add(pr)
                            cleaned += 1
                            continue
                        # 🔴 پرداخت واقعاً موفق بوده ولی کال‌بک نرسیده!
                        logger.warning(
                            f"[Cleanup] تراکنش {pr.id} واقعاً پرداخت شده ولی pending مونده. "
                            f"Ref: {result.get('ref_id')}"
                        )
                        pr.status = "approved"
                        pr.zibal_ref_id = str(result.get("ref_id") or pr.zibal_track_id)
                        pr.admin_note = "تایید خودکار توسط cleanup (کال‌بک نرسیده بود)"
                        # 🔴 فعال‌سازی اشتراک
                        from services.subscription_service import (
                            activate_or_reserve_subscription,
                        )

                        activation = activate_or_reserve_subscription(
                            session, pr.user_id, pr.plan
                        )
                        if not activation["ok"]:
                            logger.error(
                                f"[Cleanup] فعال‌سازی ناموفق برای {pr.id}: {activation['error']}"
                            )
                            pr.status = "needs_review"
                            pr.admin_note = "پرداخت تایید شد اما فعال‌سازی اشتراک ناموفق بود؛ نیازمند بررسی ادمین"
                        session.add(pr)
                        cleaned += 1
                        continue

                # 🔴 پرداخت واقعاً انجام نشده بود
                pr.status = "rejected"
                pr.admin_note = "پرداخت در درگاه زیبال تایید نشد (بیش از ۱۵ دقیقه)"
                session.add(pr)
                cleaned += 1

        if cleaned:
            session.commit()
            logger.info(f"[Cleanup] {cleaned} تراکنش pending زیبال پردازش شد")
