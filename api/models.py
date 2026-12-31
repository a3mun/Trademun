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
from sqlalchemy import DateTime, UniqueConstraint, event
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
    # 🔴 فاز C — استراتژی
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

    # 🔴 فاز B — Pump/Dump
    pump_score: Optional[float] = None
    dump_score: Optional[float] = None
    pump_warning: Optional[str] = None
    pump_type: Optional[str] = None

    # 🔴 فاز B — Suggested Entry
    suggested_entry: Optional[float] = None
    suggested_entry_method: Optional[str] = None
    suggested_entry_distance_pct: Optional[float] = None

    # 🔴 فاز ۱۴.۷.۱ — TP Ladder در DB
    tp_levels_json: Optional[str] = None
    # JSON: {"tp1": ..., "tp2": ..., "tp3": ...}

    tp_hit_level: Optional[int] = Field(default=None, index=True)
    # 1 = TP1 لمس شد، 2 = TP2، 3 = TP3، None = هیچ‌کدام

    timeout_planned_min: Optional[int] = None
    # چقدر timeout برنامه‌ریزی شده بود (برای دیباگ)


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
    last_seen_at: Optional[datetime] = None
    last_ip: Optional[str] = None
    last_user_agent: Optional[str] = None

 
class TradingBotCredential(SQLModel, table=True):
    """One encrypted exchange credential per user/provider; no secret readback."""
    __tablename__ = "trading_bot_credentials"
    __table_args__ = (
        UniqueConstraint("user_id", "provider", name="uq_bot_credential_user_provider"),
    )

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


class TradingBotMainSettings(SQLModel, table=True):
    """User-owned live-account settings, isolated from paper session config."""
    __tablename__ = "trading_bot_main_settings"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_bot_main_settings_user"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    settings_json: str = Field(default="{}")
    updated_at: datetime = Field(default_factory=_utcnow)


class TradingBotMainOrder(SQLModel, table=True):
    """Durable, user-scoped lifecycle for one explicitly confirmed main order."""

    __tablename__ = "trading_bot_main_orders"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_bot_main_order_user_idempotency"),
        UniqueConstraint("user_id", "client_reference", name="uq_bot_main_order_user_reference"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    idempotency_key: str = Field(max_length=128)
    client_reference: str = Field(max_length=64)
    market_symbol: str = Field(max_length=24, index=True)
    timeframe: str = Field(max_length=32)
    direction: str = Field(max_length=8)
    leverage: str = Field(max_length=16)
    state: str = Field(default="awaiting_confirmation", max_length=32, index=True)
    request_json: str = Field(default="{}")
    response_json: Optional[str] = None
    confirmation_hash: Optional[str] = Field(default=None, max_length=128)
    confirmation_expires_at: Optional[datetime] = None
    entry_order_id: Optional[int] = Field(default=None, index=True)
    position_id: Optional[int] = Field(default=None, index=True)
    exit_orders_json: str = Field(default="[]")
    last_error_code: Optional[str] = Field(default=None, max_length=96)
    submitted_at: Optional[datetime] = None
    last_reconciled_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=_utcnow, index=True)
    updated_at: datetime = Field(default_factory=_utcnow)


class TradingBotMainOrderEvent(SQLModel, table=True):
    """Append-only audit events for main-account order and protection lifecycle."""

    __tablename__ = "trading_bot_main_order_events"

    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: int = Field(foreign_key="trading_bot_main_orders.id", index=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    event_type: str = Field(max_length=64, index=True)
    payload_json: str = Field(default="{}")
    created_at: datetime = Field(default_factory=_utcnow, index=True)


class TradingBotEquitySnapshot(SQLModel, table=True):
    """Periodic read-only wallet equity snapshots for daily account-value tracking."""
    __tablename__ = "trading_bot_equity_snapshots"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    captured_at: datetime = Field(default_factory=_utcnow, index=True)
    tehran_date: str = Field(max_length=10, index=True)
    spot_toman: str = Field(max_length=48)
    margin_toman: str = Field(max_length=48)
    total_toman: str = Field(max_length=48)
    valuation_complete: bool = Field(default=False, index=True)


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
class SiteTrafficVisitorDaily(SQLModel, table=True):
    """Daily unique visitor counter per Tehran day using salted non-reversible hashes."""
    __tablename__ = "site_traffic_visitor_daily"
    visit_date: date = Field(primary_key=True)
    visitor_hash: str = Field(primary_key=True, max_length=64)
    is_member: bool = Field(default=False, index=True)
    first_seen_at: datetime = Field(default_factory=datetime.utcnow)
    
class SiteTrafficSourceDaily(SQLModel, table=True):
    """Daily aggregated traffic source/referrer counts per Tehran day."""
    __tablename__ = "site_traffic_source_daily"
    visit_date: date = Field(primary_key=True)
    source_category: str = Field(primary_key=True, max_length=16)
    source_host: str = Field(primary_key=True, max_length=64)
    visits: int = Field(default=0)
    
class OTPCode(SQLModel, table=True):
    __tablename__ = "otp_codes"
    id: Optional[int] = Field(default=None, primary_key=True)
    phone: str = Field(index=True)
    code: str
    expires_at: datetime
    used: bool = Field(default=False)
    attempts: int = Field(default=0)
    created_at: datetime = Field(default_factory=_utcnow)


class Subscription(SQLModel, table=True):
    __tablename__ = "subscriptions"
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    plan: str = "free"
    start_date: datetime = Field(default_factory=_utcnow)
    end_date: Optional[datetime] = None
    status: str = "active"
    created_at: datetime = Field(default_factory=_utcnow)


class PaymentRequest(SQLModel, table=True):
    __tablename__ = "payment_requests"
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    amount: int = 0
    plan: str = "1_month"
    status: str = "pending"
    payment_method: Optional[str] = "card"
    receipt_note: Optional[str] = None
    admin_note: Optional[str] = None
    reviewed_by: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    full_name: Optional[str] = None
    payment_time: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow)
    reviewed_at: Optional[datetime] = None
    plan_price_at_purchase: Optional[int] = None  # 🔴 فیلد جدید
    zibal_track_id: Optional[str] = None  # 🔴 جدید: شناسه تراکنش زیبال
    zibal_ref_id: Optional[str] = None  # 🔴 جدید: شماره پیگیری زیبال


class Ticket(SQLModel, table=True):
    __tablename__ = "tickets"
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    subject: str = Field(max_length=200)
    status: str = Field(default="open", index=True)
    created_at: datetime = Field(default_factory=_utcnow, index=True)
    updated_at: datetime = Field(default_factory=_utcnow)
    closed_at: Optional[datetime] = None
    closed_by: Optional[str] = None


class TicketMessage(SQLModel, table=True):
    __tablename__ = "ticket_messages"
    id: Optional[int] = Field(default=None, primary_key=True)
    ticket_id: int = Field(foreign_key="tickets.id", index=True)
    sender_id: int = Field(foreign_key="users.id", index=True)
    is_admin: bool = Field(default=False)
    message: str
    attachment_path: Optional[str] = Field(default=None)
    attachment_name: Optional[str] = Field(default=None)
    is_read: bool = Field(default=False, index=True)
    created_at: datetime = Field(default_factory=_utcnow, index=True)


class ExtensionToken(SQLModel, table=True):
    __tablename__ = "extension_tokens"
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    token_hash: str = Field(index=True)
    expires_at: datetime
    created_at: datetime = Field(default_factory=_utcnow)


class ExtensionDownloadLog(SQLModel, table=True):
    __tablename__ = "extension_download_logs"
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    downloaded_at: datetime = Field(default_factory=_utcnow, index=True)
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None


class RefundRequest(SQLModel, table=True):
    __tablename__ = "refund_requests"
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    # Nullable so an admin can physically delete a subscription while keeping
    # the financial/refund record. The original identifier is retained below.
    subscription_id: Optional[int] = Field(
        default=None, foreign_key="subscriptions.id", index=True
    )
    subscription_id_snapshot: Optional[int] = Field(default=None, index=True)
    old_plan: str
    new_plan: str
    refund_amount: int = 0
    admin_note: Optional[str] = None
    status: str = "pending"
    created_at: datetime = Field(default_factory=_utcnow, index=True)
    processed_at: Optional[datetime] = None
    processed_by: Optional[str] = None


class SiteStatsOverride(SQLModel, table=True):
    __tablename__ = "site_stats_overrides"

    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True)
    value: float = Field(default=0.0)
    is_hidden: bool = Field(default=False)
    updated_by: Optional[str] = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SubscriptionLog(SQLModel, table=True):
    """لاگ تغییرات دستی ادمین روی اشتراک کاربران"""

    __tablename__ = "subscription_logs"
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    admin_phone: str = Field(max_length=20)
    action_type: str = Field(
        max_length=50
    )  # manual_plan_change, manual_date_adjust, refund
    description: str = Field(max_length=255)
    created_at: datetime = Field(default_factory=_utcnow, index=True)


class PricingSettings(SQLModel, table=True):
    __tablename__ = "pricing_settings"
    id: Optional[int] = Field(default=None, primary_key=True)
    plan_id: str = Field(unique=True, index=True)  # e.g., "1_month", "3_months"
    price: int = 0
    old_price: int = 0
    discount: int = 0
    popular: bool = False
    updated_at: datetime = Field(default_factory=_utcnow)


class AppNotification(SQLModel, table=True):
    """اعلان شخصی یا پیام عمومی مدیر."""
    __tablename__ = "notifications"

    id: Optional[int] = Field(default=None, primary_key=True)
    # user_id=None یعنی پیام عمومی برای همه کاربران
    user_id: Optional[int] = Field(default=None, foreign_key="users.id", index=True)
    title: str = Field(max_length=180)
    body: str
    kind: str = Field(default="broadcast", index=True)
    severity: str = Field(default="info")
    payload_json: Optional[str] = None
    dedupe_key: Optional[str] = Field(default=None, unique=True, index=True)
    is_active: bool = Field(default=True, index=True)
    created_by_user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    created_at: datetime = Field(default_factory=_utcnow, index=True)
    expires_at: Optional[datetime] = None


class NotificationRead(SQLModel, table=True):
    """وضعیت خوانده‌شدن هر اعلان برای هر کاربر."""
    __tablename__ = "notification_reads"
    __table_args__ = (
        UniqueConstraint("notification_id", "user_id", name="uq_notification_read_user"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    notification_id: int = Field(foreign_key="notifications.id", index=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    read_at: datetime = Field(default_factory=_utcnow)

class TradingBotPaperSession(SQLModel, table=True):
    """User-isolated paper-trading account/session; never connected to live orders."""
    __tablename__ = "trading_bot_paper_sessions"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    provider: str = Field(default="nobitex", max_length=32, index=True)
    status: str = Field(default="active", max_length=16, index=True)
    initial_equity: str = Field(max_length=48)
    current_equity: str = Field(max_length=48)
    realized_pnl: str = Field(default="0", max_length=48)
    unrealized_pnl: str = Field(default="0", max_length=48)
    config_json: str = Field(default="{}")
    started_at: datetime = Field(default_factory=_utcnow, index=True)
    stopped_at: Optional[datetime] = None
    updated_at: datetime = Field(default_factory=_utcnow)


class TradingBotPaperPosition(SQLModel, table=True):
    """Serialized deterministic paper-engine state, scoped to its owner."""
    __tablename__ = "trading_bot_paper_positions"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    session_id: int = Field(foreign_key="trading_bot_paper_sessions.id", index=True)
    symbol: str = Field(max_length=32, index=True)
    timeframe: str = Field(default="5m", max_length=16)
    side: str = Field(max_length=8)
    status: str = Field(default="open", max_length=16, index=True)
    state_json: str
    realized_pnl: str = Field(default="0", max_length=48)
    unrealized_pnl: str = Field(default="0", max_length=48)
    net_equity_pnl: str = Field(default="0", max_length=48)
    opened_at: datetime = Field(default_factory=_utcnow, index=True)
    updated_at: datetime = Field(default_factory=_utcnow)
    closed_at: Optional[datetime] = None


class TradingBotPaperFill(SQLModel, table=True):
    """Immutable simulated fills; unique per position and source event."""
    __tablename__ = "trading_bot_paper_fills"
    __table_args__ = (
        UniqueConstraint("position_id", "event_key", name="uq_paper_fill_position_event"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    session_id: int = Field(foreign_key="trading_bot_paper_sessions.id", index=True)
    position_id: int = Field(foreign_key="trading_bot_paper_positions.id", index=True)
    event_key: str = Field(max_length=180)
    reason: str = Field(max_length=24)
    price: str = Field(max_length=48)
    quantity: str = Field(max_length=48)
    fee: str = Field(max_length=48)
    slippage: str = Field(max_length=48)
    created_at: datetime = Field(default_factory=_utcnow, index=True)


class TradingBotPaperEvent(SQLModel, table=True):
    """Idempotent paper-engine event ledger, isolated by user."""
    __tablename__ = "trading_bot_paper_events"
    __table_args__ = (
        UniqueConstraint("user_id", "event_key", name="uq_paper_event_user_key"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    session_id: int = Field(foreign_key="trading_bot_paper_sessions.id", index=True)
    position_id: Optional[int] = Field(default=None, foreign_key="trading_bot_paper_positions.id", index=True)
    event_key: str = Field(max_length=180)
    event_type: str = Field(max_length=32, index=True)
    payload_json: str
    created_at: datetime = Field(default_factory=_utcnow, index=True)




class SharedAnalysisLeaseLock(SQLModel, table=True):
    """Cross-process single-flight lease; computation never runs in a DB transaction."""
    __tablename__ = "shared_analysis_lease_locks"
    __table_args__ = (
        UniqueConstraint("cache_key", name="uq_shared_analysis_lease_key"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    cache_key: str = Field(max_length=64)
    lock_token: str = Field(max_length=64)
    expires_at: datetime = Field(sa_type=DateTime(timezone=True), index=True)
    updated_at: datetime = Field(default_factory=_utcnow, sa_type=DateTime(timezone=True))


class TradingBotPaperCostEvent(SQLModel, table=True):
    """Append-only evidence/verified-charge ledger; never mutates paper PnL by itself."""
    __tablename__ = "trading_bot_paper_cost_events"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_paper_cost_user_key"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    session_id: int = Field(foreign_key="trading_bot_paper_sessions.id", index=True)
    position_id: Optional[int] = Field(
        default=None, foreign_key="trading_bot_paper_positions.id", index=True
    )
    idempotency_key: str = Field(max_length=180)
    event_kind: str = Field(max_length=24, index=True)
    cost_type: str = Field(max_length=32, index=True)
    amount: Optional[str] = Field(default=None, max_length=48)
    currency: Optional[str] = Field(default=None, max_length=16)
    source: str = Field(max_length=64)
    verification_reference: Optional[str] = Field(default=None, max_length=180)
    occurred_at: Optional[datetime] = None
    observed_at: datetime = Field(index=True)
    evidence_json: str
    payload_sha256: str = Field(max_length=64)
    created_at: datetime = Field(default_factory=_utcnow, index=True)


@event.listens_for(TradingBotPaperCostEvent, "before_update")
def _reject_paper_cost_event_update(mapper, connection, target):
    raise ValueError("paper_cost_events_are_immutable")


@event.listens_for(TradingBotPaperCostEvent, "before_delete")
def _reject_paper_cost_event_delete(mapper, connection, target):
    raise ValueError("paper_cost_events_are_immutable")



class SharedAnalysisCacheEntry(SQLModel, table=True):
    """Short-lived cross-process cache for public market analysis results."""

    __tablename__ = "shared_analysis_cache_entries"

    cache_key: str = Field(primary_key=True, max_length=64)
    payload_json: str
    expires_at: datetime = Field(sa_type=DateTime(timezone=True), index=True)
    updated_at: datetime = Field(default_factory=_utcnow, sa_type=DateTime(timezone=True), index=True)
