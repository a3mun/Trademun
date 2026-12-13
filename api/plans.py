"""
api/plans.py
تعریف پلن‌های اشتراک — فاز ۱۲
"""

from datetime import datetime, timezone, timedelta


def calculate_new_end_date(
    current_end_date: datetime | None, days_to_add: int
) -> datetime:
    """
    محاسبه تاریخ انقضای جدید.

    - اگر اشتراک فعاله (تاریخ انقضا > الان): از تاریخ انقضا اضافه می‌شه.
    - اگر اشتراک منقضی شده یا نداره: از همین الان اضافه می‌شه.
    - همیشه ساعت ۲۳:۵۹:۵۹ روز آخر تموم می‌شه.
    """
    now = datetime.now(timezone.utc)

    # تعیین نقطه شروع
    if current_end_date and current_end_date > now:
        # اشتراک فعاله: از تاریخ انقضای فعلی اضافه کن
        start_date = current_end_date
    else:
        # اشتراک منقضی شده یا نداره: از الان اضافه کن
        start_date = now

    # محاسبه تاریخ پایان (روز + ساعت 23:59:59)
    new_end = start_date + timedelta(days=days_to_add)

    # تنظیم ساعت به 23:59:59
    new_end = new_end.replace(hour=23, minute=59, second=59, microsecond=0)

    return new_end


BOT_ADDON_PLAN_ID = "trading_bot_1_month"


PLANS = {
    # 🔴 پلن رایگان ۳ روزه (برای ادمین)
    "free": {
        "id": "free",
        "title": "دوره آشنایی (۳ روز رایگان)",
        "price": 0,
        "old_price": 0,
        "days": 3,
    },
    "1_month": {
        "id": "1_month",
        "title": "اشتراک یک ماهه",
        "price": 390000,
        "old_price": 590000,
        "days": 30,
    },
    "3_months": {
        "id": "3_months",
        "title": "اشتراک سه ماهه",
        "price": 1050000,
        "old_price": 1770000,
        "days": 90,
    },
    "6_months": {
        "id": "6_months",
        "title": "اشتراک شش ماهه",
        "price": 1870000,
        "old_price": 3540000,
        "days": 180,
    },
    "12_months": {
        "id": "12_months",
        "title": "اشتراک یک ساله",
        "price": 3270000,
        "old_price": 7080000,
        "days": 365,
    },
    BOT_ADDON_PLAN_ID: {
        "id": BOT_ADDON_PLAN_ID,
        "title": "اشتراک یک‌ماهه ربات معامله‌گر",
        "price": 0,
        "old_price": 550000,
        "discount": 100,
        "days": 30,
        "requires_base_subscription": True,
        "is_addon": True,
    },
}


# Bundles are checkout identifiers only; they are not editable catalog products.
BOT_BUNDLE_PLAN_MAP = {
    "bundle_1_month_bot": "1_month",
    "bundle_3_months_bot": "3_months",
    "bundle_6_months_bot": "6_months",
    "bundle_12_months_bot": "12_months",
}
for bundle_id, base_plan_id in BOT_BUNDLE_PLAN_MAP.items():
    base_plan = PLANS[base_plan_id]
    bot_plan = PLANS[BOT_ADDON_PLAN_ID]
    PLANS[bundle_id] = {
        "id": bundle_id,
        "title": f"{base_plan['title']} + ربات معامله‌گر",
        "price": int(base_plan["price"]) + int(bot_plan["price"]),
        "old_price": int(base_plan["old_price"]) + int(bot_plan["old_price"]),
        "days": int(base_plan["days"]),
        "is_bundle": True,
        "base_plan_id": base_plan_id,
        "includes_bot_addon": True,
    }
