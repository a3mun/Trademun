"""
api/config.py
تنظیمات مرکزی API
"""

from pathlib import Path
import logging
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ─── App ───
    APP_NAME: str = "Trademun API"
    APP_VERSION: str = "6.0.0"
    DEBUG: bool = False
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    DATABASE_URL: str = f"sqlite:///{DATA_DIR / 'trademun.db'}"

    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "https://trademun.ir",
        "https://www.trademun.ir",
        "https://trademun.pages.dev",
    ]

    SCHEDULER_ENABLED: bool = True
    BACKTEST_INTERVAL_MINUTES: int = 5
    CACHE_TTL_ANALYZE: int = 60
    CACHE_TTL_SCAN: int = 300

    NOBITEX_API_KEY: str = ""
    NOBITEX_SECRET_KEY: str = ""

    # Master key for per-user trading-bot credential encryption.
    # Generate 32 random bytes and URL-safe-base64 encode them out of band.
    # Never commit the value or print it in logs.
    TRADING_BOT_ENCRYPTION_KEY: str = ""
    # Deployment-level gate for user-opted-in, analysis-only opportunity scans.
    TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED: bool = False
    # Paper position management is available by default; new entries still require per-user opt-in.
    TRADING_BOT_PAPER_POSITION_WORKER_ENABLED: bool = True
    # Automatic demo entries are scheduled by default; each session still requires explicit opt-in.
    TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED: bool = True
    # Optional HTTPS URL for aggregate verified Trademun signals from the production API.
    # Keep empty on production; configure only on isolated local/dev instances.
    TRADING_BOT_BENCHMARK_URL: str = ""
    # Optional dedicated key for the remote benchmark endpoint; falls back to ADMIN_API_KEY.
    TRADING_BOT_BENCHMARK_API_KEY: str = ""

    # ─── تلگرام ───
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""
    TELEGRAM_API_BASE: str = "https://api.telegram.org"

    # ─── بله ───
    BALE_BOT_TOKEN: str = ""
    BALE_CHAT_ID: str = ""

    DISABLE_NOTIFICATIONS: str = "false"  # یا bool = False
    NOTIFY_MIN_CONFIDENCE_SCALP: int = 50
    NOTIFY_MIN_CONFIDENCE_SWING: int = 60
    NOTIFY_MIN_CONFIDENCE_POSITION: int = 68
    NOTIFY_STRONG_BYPASS_SCALP: int = 65
    NOTIFY_STRONG_BYPASS_SWING: int = 75
    NOTIFY_STRONG_BYPASS_POSITION: int = 80
    NOTIFY_WEAK_SIGNAL_MIN_CONFIDENCE: int = 65
    NOTIFY_HIGH_RISK_TRAP_MIN_CONFIDENCE: int = 85
    NOTIFY_MIN_RR: float = 1.2
    NOTIFY_MIN_RR_NET: float = 0.5
    MARKET_STATUS_NOTIFY_ENABLED: bool = True

    ADMIN_API_KEY: str = ""

    # 🔒 قفل دسترسی API/WebSocket (ورود + اشتراک معتبر یا دوره رایگان).
    # پیش‌فرض روشن (fail-closed): اگر .env گم شد یا ست نشد، API باز نمی‌ماند.
    # برای توسعه‌ی لوکال بدون ورود، صراحتاً ENFORCE_AUTH=false بگذارید.
    ENFORCE_AUTH: bool = True

    JWT_SECRET: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7
    ADMIN_PHONES: str = ""

    FARAZ_API_KEY: str = ""
    FARAZ_PATTERN_CODE: str = ""
    FARAZ_PATTERN_NEW_USER: str = "4eoqoCFhwJ"
    FARAZ_SENDER: str = "+983000505"
    FREE_PLAN_DAYS: int = 3

    CONTACT_TELEGRAM: str = "asemun_1993"
    CONTACT_BALE: str = "asemun_1993"
    CARD_NUMBER: str = "5859-4710-1084-0910"

    # 🔴 تنظیمات زیبال
    ZIBAL_MERCHANT: str
    ZIBAL_CALLBACK_URL: str = "https://api.trademun.ir/subscription/verify-zibal"
    FRONTEND_URL: str = "https://trademun.ir"

    @model_validator(mode="after")
    def _check_jwt_secret(self):
        weak = self.JWT_SECRET == "change-me-in-production" or len(self.JWT_SECRET) < 32
        if weak:
            msg = "JWT_SECRET ضعیف/پیش‌فرض است. با `openssl rand -hex 32` یک مقدار قوی در .env بگذارید."
            if self.DEBUG:
                logging.getLogger(__name__).warning("⚠️ " + msg)
            else:
                raise ValueError(msg)
        return self


settings = Settings()
