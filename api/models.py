"""
api/models.py
مدل‌های دیتابیس — SQLModel
============================================================
نسخه ۳.۰ · فاز ۱۴.۷.۱
🔴 تغییرات:
  • + strategy (فاز C)
  • + tp_levels_json (TP پله‌ای)
  • + tp_hit_level (کدام TP لمس شد)
  • + timeout_planned_min (برای دیباگ)
"""

from datetime import datetime, timezone, date
from typing import Optional
from sqlmodel import Field, SQLModel
from sqlalchemy import UniqueConstraint
from datetime import datetime, timezone


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SignalLog(SQLModel, table=True):
    __tablename__ = "signals_log"
    id: Optional[int] = Field(default=None, primary_key=True)
    timestamp: datetime = Field(default_factory=_utcnow, index=True)
    ticker: str = Field(index=True)
    name: str = ""
    source: str = Field(default="nobitex", index=True)
    signal: str = Field(index=True)
    direction: str = "neutral"
    confidence: int = 0
    consensus: str = "neutral"
    regime: str = "range"
    price: float = 0.0
    sl: Optional[float] = None
    tp: Optional[float] = None
    sl_tp_type: Optional[str] = None
    rr: Optional[float] = None
    tf: str = Field(default="۵ دقیقه", index=True)
    market_type: str = "futures"
    risk_profile: str = "aggressive"
    strategy: str = Field(default="swing", index=True)
    result: Optional[str] = Field(default=None, index=True)
    result_time: Optional[datetime] = None
    exit_price: Optional[float] = None
    expired: bool = False
    had_trap: bool = False
    trap_type: Optional[str] = None
    dedup_key: Optional[str] = Field(default=None, index=True)
    rr_net: Optional[float] = None
    fee_pct: Optional[float] = None
    fee_ratio: Optional[float] = None
    breakeven_pct: Optional[float] = None
    is_worthwhile: Optional[bool] = None
    timeframe_viable: Optional[bool] = None
    rr_decay_pct: Optional[float] = None
    execution_cost_json: Optional[str] = None
    trade_side_irt: bool = False
    orderbook_available: bool = False
    expired_at_price: Optional[float] = None
    expired_pnl_pct: Optional[float] = None
    expired_bias: Optional[str] = None
    trend_correct: Optional[bool] = None
    is_weak: bool = Field(default=False, index=True)
    exit_reason: Optional[str] = Field(default=None, index=True)
    trend_predicted_at_entry: Optional[str] = Field(default=None, index=True)
    winning_group: Optional[str] = None
    pump_score: Optional[float] = None
    dump_score: Optional[float] = None
    pump_warning: Optional[str] = None
    pump_type: Optional[str] = None
    suggested_entry: Optional[float] = None
    suggested_entry_method: Optional[str] = None
    suggested_entry_distance_pct: Optional[float] = None
    tp_levels_json: Optional[str] = None
    tp_hit_level: Optional[int] = Field(default=None, index=True)
    timeout_planned_min: Optional[int] = None


class User(SQLModel, table=True):
    __tablename__ = "users"
    id: Optional[int] = Field(default=None, primary_key=True)
    phone: str = Field(unique=True, index=True)
    full_name: Optional[str] = None
    email: Optional[str] = None
    hashed_password: Optional[str] = None
    is_active: bool = Field(default=True)
    is_admin: bool = Field(default=False)
    created_at: datetime = Field(default_factory=_utcnow)
    last_login: Optional[datetime] = None
    last_ip: Optional[str] = None
    last_user_agent: Optional[str] = None
    last_seen_at: Optional[datetime] = None


class TradingBotCredential(SQLModel, table=True):
    """One encrypted exchange credential per user/provider; no secret readback."""
    __tablename__ = "trading_bot_credentials"
    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_bot_credential_user_provider"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    provider: str = Field(default="nobitex", max_length=32, index=True)
    public_key: str = Field(max_length=512)
    encrypted_private_key: str = Field(max_length=8192)
    key_fingerprint: Optional[str] = Field(default=None, max_length=128)
    permissions_json: str = Field(default="[]", max_length=512)
    status: str = Field(default="pending", max_length=24, index=True)
    last_verified_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)
    revoked_at: Optional[datetime] = None


class SiteSetting(SQLModel, table=True):
    """Small persistent key/value settings managed by administrators."""
    __tablename__ = "site_settings"

    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(max_length=64, unique=True, index=True)
    value: str = Field(max_length=128)
    updated_by: Optional[str] = None
    updated_at: datetime = Field(default_factory=_utcnow)


class SiteTrafficDaily(SQLModel, table=True):
    """Aggregated page views per Tehran calendar day; no visitor identifiers."""
    __tablename__ = "site_traffic_daily"
    visit_date: date = Field(primary_key=True)
    page_views: int = Field(default=0)


class OTPCode(SQLModel, table=True):
    __tablename__ = "otp_codes"
    id: Optional[int] = Field(default=None, primary_key=True)
    phone: str = Field(index=True)
    code: str
    expires_at: datetime
    used: bool = Field(default=False)
    created_at: datetime = Field(default_factory=_utcnow)
