"""Request-scoped diagnostics for market-data acquisition and user-facing errors."""

from contextvars import ContextVar
from typing import Any

_DATA_DIAGNOSTICS: ContextVar[dict[str, Any] | None] = ContextVar(
    "trademun_data_diagnostics", default=None
)

_FOREX_MESSAGES = {
    "provider_unavailable": "اتصال‌دهنده منبع قیمت فارکس در این محیط در دسترس نیست.",
    "unsupported_symbol": "این نماد در منبع قیمت بازار جهانی پشتیبانی نمی‌شود.",
    "unsupported_timeframe": "این تایم‌فریم برای منبع قیمت بازار جهانی پشتیبانی نمی‌شود.",
    "provider_request_failed": "ارتباط با سرویس قیمت بازار جهانی برقرار نشد؛ سرویس یا شبکه منبع پاسخ نداد.",
    "no_candles": "منبع قیمت پاسخ داد، اما برای این نماد و تایم‌فریم کندلی برنگرداند.",
    "invalid_payload": "ساختار داده دریافتی از منبع قیمت معتبر نیست.",
    "stale_candles": "آخرین کندل دریافتی قدیمی است؛ برای جلوگیری از تحلیل قیمت کهنه، نتیجه نمایش داده نشد.",
    "insufficient_candles": "تعداد کندل‌های معتبر و بسته‌شده برای این تایم‌فریم کافی نیست.",
    "candle_parse_failed": "پردازش کندل‌های دریافتی از منبع قیمت ناموفق بود.",
    "negative_cache": "دریافت داده این نماد اخیراً ناموفق بوده است؛ چند لحظه بعد دوباره تلاش کنید.",
    "timeframe_mismatch": "بازه زمانی کندل‌های دریافتی با تایم‌فریم درخواستی مطابقت ندارد.",
    "invalid_ohlc": "مقادیر قیمت کندل‌های دریافتی معتبر نیستند.",
    "no_usable_candles": "هیچ کندل معتبر و تازه‌ای از منبع قیمت دریافت نشد.",
    "ready": "کندل‌های تازه دریافت شدند، اما موتور تحلیل نتوانست خروجی معتبری بسازد.",
}


def begin_data_diagnostics() -> dict[str, Any]:
    """Start an isolated diagnostics record for the current API request."""
    state: dict[str, Any] = {}
    _DATA_DIAGNOSTICS.set(state)
    return state


def record_data_diagnostic(
    source: str,
    reason: str,
    *,
    only_if_unset: bool = False,
    **details: Any,
) -> None:
    """Update the current request's mutable diagnostic record, if one exists."""
    state = _DATA_DIAGNOSTICS.get()
    if state is None:
        return
    if only_if_unset and state.get("reason"):
        return
    state.update({"source": source, "reason": reason, **details})


def get_data_diagnostics() -> dict[str, Any]:
    """Return a safe snapshot of the current request's diagnostics."""
    state = _DATA_DIAGNOSTICS.get()
    return dict(state) if state else {}


def forex_data_error_message(diagnostics: dict[str, Any] | None = None) -> str:
    """Map the last forex acquisition failure to a clear Persian API message."""
    state = diagnostics if diagnostics is not None else get_data_diagnostics()
    reason = state.get("reason") if isinstance(state, dict) else None
    return _FOREX_MESSAGES.get(
        reason,
        "تحلیل انجام نشد؛ داده تازه و کافی از منبع بازار جهانی دریافت نشد.",
    )
