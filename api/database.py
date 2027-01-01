"""
api/database.py
اتصال دیتابیس + session
============================================================
نسخه ۳.۰ · فاز ۱۴.۷.۱
🔴 تغییرات:
  • + strategy, tp_levels_json, tp_hit_level, timeout_planned_min
  • migration idempotent برای SQLite و Postgres
"""

import logging

from sqlalchemy import create_engine, inspect, text, MetaData, Table, UniqueConstraint
from sqlalchemy.schema import CreateTable, CreateIndex
from sqlmodel import Session, SQLModel

from api.config import settings

logger = logging.getLogger(__name__)

is_sqlite = settings.DATABASE_URL.startswith("sqlite")

if is_sqlite:
    engine = create_engine(
        settings.DATABASE_URL,
        connect_args={"check_same_thread": False},
        echo=False,
    )
else:
    engine = create_engine(
        settings.DATABASE_URL,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=10,
        pool_recycle=1800,
        connect_args={
            "options": (
                "-c idle_in_transaction_session_timeout=30000 "
                "-c statement_timeout=30000 "
                "-c lock_timeout=10000"
            )
        },
        echo=False,
    )


def get_session():
    """FastAPI dependency — session per request."""
    with Session(engine) as session:
        yield session


def get_pool_metrics() -> dict[str, int]:
    """Return bounded SQLAlchemy pool counters for periodic operational diagnostics."""
    pool = engine.pool

    def read_counter(name: str) -> int:
        value = getattr(pool, name, 0)
        try:
            return int(value() if callable(value) else value)
        except (TypeError, ValueError):
            return 0

    return {
        "size": read_counter("size"),
        "checked_in": read_counter("checkedin"),
        "checked_out": read_counter("checkedout"),
        "overflow": read_counter("overflow"),
    }


def init_db():
    """ایجاد جداول اگر وجود نداشته باشن."""
    from api.models import SignalLog  # noqa

    SQLModel.metadata.create_all(engine)
    logger.info(f"✅ دیتابیس آماده ({'sqlite' if is_sqlite else 'postgres'})")


# ═══ جدول refund_requests ═══
try:
    with engine.begin() as conn:
        if is_sqlite:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS refund_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    subscription_id INTEGER NOT NULL,
                    old_plan VARCHAR,
                    new_plan VARCHAR,
                    refund_amount INTEGER DEFAULT 0,
                    admin_note VARCHAR,
                    status VARCHAR DEFAULT 'pending',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    processed_at TIMESTAMP,
                    processed_by VARCHAR
                );
            """))
        else:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS refund_requests (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    subscription_id INTEGER NOT NULL REFERENCES subscriptions(id),
                    old_plan VARCHAR,
                    new_plan VARCHAR,
                    refund_amount INTEGER DEFAULT 0,
                    admin_note VARCHAR,
                    status VARCHAR DEFAULT 'pending',
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                    processed_at TIMESTAMP WITH TIME ZONE,
                    processed_by VARCHAR
                );
            """))
    logger.info("[Migration] ✅ جدول refund_requests آماده است")
except Exception as e:
    logger.warning(f"[Migration] refund_requests: {e}")


def _add_missing_columns_sqlite(inspector, conn):
    """migration برای SQLite — ستون‌های کاربران و signallog."""
    existing_tables = set(inspector.get_table_names())
    if "otp_codes" in existing_tables:
        otp_columns = {col["name"] for col in inspector.get_columns("otp_codes")}
        if "attempts" not in otp_columns:
            conn.execute(
                text("ALTER TABLE otp_codes ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0")
            )
            logger.info("  + ستون otp_codes.attempts اضافه شد")

    if "users" in existing_tables:
        user_columns = {col["name"] for col in inspector.get_columns("users")}
        if "last_seen_at" not in user_columns:
            conn.execute(text("ALTER TABLE users ADD COLUMN last_seen_at DATETIME"))
            logger.info("  + ستون users.last_seen_at اضافه شد")

    if "signals_log" not in existing_tables:
        return

    existing_cols = {col["name"] for col in inspector.get_columns("signals_log")}
    new_columns = [
        ("rr_net", "REAL"),
        ("fee_pct", "REAL"),
        ("fee_ratio", "REAL"),
        ("breakeven_pct", "REAL"),
        ("is_worthwhile", "INTEGER"),
        ("timeframe_viable", "INTEGER"),
        ("rr_decay_pct", "REAL"),
        ("execution_cost_json", "TEXT"),
        ("orderbook_available", "INTEGER DEFAULT 0"),
        ("trade_side_irt", "INTEGER DEFAULT 0"),
        ("trend_correct", "INTEGER"),
        ("expired_at_price", "REAL"),
        ("expired_pnl_pct", "REAL"),
        ("expired_bias", "TEXT"),
        ("is_weak", "INTEGER DEFAULT 0"),
        ("exit_reason", "TEXT"),
        ("trend_predicted_at_entry", "TEXT"),
        ("winning_group", "TEXT"),
        # فاز B — Pump/Dump
        ("pump_score", "REAL"),
        ("dump_score", "REAL"),
        ("pump_warning", "TEXT"),
        ("pump_type", "TEXT"),
        # فاز B — Suggested Entry
        ("suggested_entry", "REAL"),
        ("suggested_entry_method", "TEXT"),
        ("suggested_entry_distance_pct", "REAL"),
        # 🔴 فاز ۱۴.۷.۱ — استراتژی و TP Ladder
        ("strategy", "VARCHAR DEFAULT 'swing'"),
        ("tp_levels_json", "TEXT"),
        ("tp_hit_level", "INTEGER"),
        ("timeout_planned_min", "INTEGER"),
    ]

    # 🔴 فاز ۱۶.۶ — ستون‌های جدول payment_requests در SQLite
    if "payment_requests" in inspector.get_table_names():
        existing_pay_cols = {
            col["name"] for col in inspector.get_columns("payment_requests")
        }
        pay_new_columns = [
            ("full_name", "VARCHAR"),
            ("payment_time", "VARCHAR"),
            ("payment_method", "VARCHAR"),
            ("plan_price_at_purchase", "INTEGER"),
            ("zibal_track_id", "VARCHAR"),
            ("zibal_ref_id", "VARCHAR"),
        ]

        for col_name, col_type in pay_new_columns:
            if col_name not in existing_pay_cols:
                try:
                    conn.execute(
                        text(
                            f"ALTER TABLE payment_requests ADD COLUMN {col_name} {col_type}"
                        )
                    )
                    logger.info(f"  + ستون payment_requests.{col_name} اضافه شد")
                except Exception as e:
                    logger.debug(f"  - ستون payment_requests.{col_name}: {e}")

    # 🔴 فاز ۱۶.۷ — ستون is_hidden در جدول site_stats_overrides (SQLite)
    if "site_stats_overrides" in inspector.get_table_names():
        existing_stats_cols = {
            col["name"] for col in inspector.get_columns("site_stats_overrides")
        }
        if "is_hidden" not in existing_stats_cols:
            try:
                conn.execute(
                    text(
                        "ALTER TABLE site_stats_overrides ADD COLUMN is_hidden BOOLEAN DEFAULT FALSE"
                    )
                )
                logger.info("  + ستون site_stats_overrides.is_hidden اضافه شد")
            except Exception as e:
                logger.debug(f"  - ستون site_stats_overrides.is_hidden: {e}")

    for col_name, col_type in new_columns:
        if col_name not in existing_cols:
            try:
                conn.execute(
                    text(f"ALTER TABLE signals_log ADD COLUMN {col_name} {col_type}")
                )
                logger.info(f"  + ستون {col_name} اضافه شد")
            except Exception as e:
                logger.debug(f"  - ستون {col_name}: {e}")


def _add_missing_columns_postgres(inspector, conn):
    """migration برای PostgreSQL"""
    try:
        conn.execute(text("SET LOCAL lock_timeout = '5000ms'"))
    except Exception as exc:
        logger.warning("postgres_migration_step_failed: %s", exc)
    existing_tables = set(inspector.get_table_names())

    if "otp_codes" in existing_tables:
        otp_columns = {col["name"] for col in inspector.get_columns("otp_codes")}
        if "attempts" not in otp_columns:
            conn.execute(
                text(
                    "ALTER TABLE otp_codes ADD COLUMN IF NOT EXISTS "
                    "attempts INTEGER NOT NULL DEFAULT 0"
                )
            )

    if "signals_log" in existing_tables:
        cols = {col["name"] for col in inspector.get_columns("signals_log")}
        signallog_cols = [
            ("rr_net", "DOUBLE PRECISION"),
            ("fee_pct", "DOUBLE PRECISION"),
            ("fee_ratio", "DOUBLE PRECISION"),
            ("breakeven_pct", "DOUBLE PRECISION"),
            ("is_worthwhile", "BOOLEAN"),
            ("timeframe_viable", "BOOLEAN"),
            ("rr_decay_pct", "DOUBLE PRECISION"),
            ("execution_cost_json", "TEXT"),
            ("orderbook_available", "BOOLEAN DEFAULT FALSE"),
            ("trade_side_irt", "BOOLEAN DEFAULT FALSE"),
            ("trend_correct", "BOOLEAN"),
            ("expired_at_price", "DOUBLE PRECISION"),
            ("expired_pnl_pct", "DOUBLE PRECISION"),
            ("expired_bias", "VARCHAR"),
            ("is_weak", "BOOLEAN DEFAULT FALSE"),
            ("exit_reason", "VARCHAR"),
            ("trend_predicted_at_entry", "VARCHAR"),
            ("winning_group", "VARCHAR"),
            # فاز B — Pump/Dump
            ("pump_score", "DOUBLE PRECISION"),
            ("dump_score", "DOUBLE PRECISION"),
            ("pump_warning", "VARCHAR"),
            ("pump_type", "VARCHAR"),
            # فاز B — Suggested Entry
            ("suggested_entry", "DOUBLE PRECISION"),
            ("suggested_entry_method", "VARCHAR"),
            ("suggested_entry_distance_pct", "DOUBLE PRECISION"),
            # 🔴 فاز ۱۴.۷.۱
            ("strategy", "VARCHAR DEFAULT 'swing'"),
            ("tp_levels_json", "TEXT"),
            ("tp_hit_level", "INTEGER"),
            ("timeout_planned_min", "INTEGER"),
        ]
        for col_name, col_type in signallog_cols:
            if col_name not in cols:
                try:
                    conn.execute(
                        text(
                            f"ALTER TABLE signals_log ADD COLUMN IF NOT EXISTS {col_name} {col_type}"
                        )
                    )
                except Exception as exc:
                    logger.warning("postgres_migration_step_failed: %s", exc)

    if "users" in existing_tables:
        cols = {col["name"] for col in inspector.get_columns("users")}
        for col_name, col_type in [
            ("email", "VARCHAR"),
            ("hashed_password", "VARCHAR"),
            ("last_seen_at", "TIMESTAMP WITH TIME ZONE"),
        ]:
            if col_name not in cols:
                try:
                    conn.execute(
                        text(
                            f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {col_name} {col_type}"
                        )
                    )
                except Exception as exc:
                    logger.warning("postgres_migration_step_failed: %s", exc)

    if "payment_requests" in existing_tables:
        cols = {col["name"] for col in inspector.get_columns("payment_requests")}
        pay_cols = [
            ("full_name", "VARCHAR"),
            ("payment_time", "VARCHAR"),
            ("payment_method", "VARCHAR"),
            ("plan_price_at_purchase", "INTEGER"),
            ("zibal_track_id", "VARCHAR"),
            ("zibal_ref_id", "VARCHAR"),
        ]
        for col_name, col_type in pay_cols:
            if col_name not in cols:
                try:
                    conn.execute(
                        text(
                            f"ALTER TABLE payment_requests ADD COLUMN IF NOT EXISTS {col_name} {col_type}"
                        )
                    )
                except Exception as exc:
                    logger.warning("postgres_migration_step_failed: %s", exc)

    # 🔴 فاز ۱۶.۷ — ستون is_hidden در جدول site_stats_overrides (PostgreSQL)
    if "site_stats_overrides" in existing_tables:
        cols = {col["name"] for col in inspector.get_columns("site_stats_overrides")}
        if "is_hidden" not in cols:
            try:
                conn.execute(
                    text(
                        "ALTER TABLE site_stats_overrides ADD COLUMN IF NOT EXISTS is_hidden BOOLEAN DEFAULT FALSE"
                    )
                )
                logger.info("  + ستون site_stats_overrides.is_hidden اضافه شد")
            except Exception as e:
                logger.debug(f"  - ستون site_stats_overrides.is_hidden: {e}")



def _migrate_signal_dedup(conn):
    """Allow one active row per dedup_key; closed/expired history remains reusable."""
    from api.models import SignalLog
    inspector = inspect(conn)
    if "signals_log" not in inspector.get_table_names():
        return

    expired_predicate = "expired = 0" if is_sqlite else "expired = FALSE"
    index_sql = (
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_signals_log_open_dedup_key "
        "ON signals_log (dedup_key) "
        f"WHERE result IS NULL AND {expired_predicate} AND dedup_key IS NOT NULL"
    )

    if not is_sqlite:
        # Create the replacement protection before dropping the legacy constraint.
        conn.execute(text(index_sql))
        conn.execute(text(
            "ALTER TABLE signals_log "
            "DROP CONSTRAINT IF EXISTS uq_signals_log_dedup_key"
        ))
        logger.info("[Migration] active-only signal dedup index ready (PostgreSQL)")
        return

    unique_constraints = inspector.get_unique_constraints("signals_log")
    has_legacy_unique = any(
        "dedup_key" in (constraint.get("column_names") or [])
        for constraint in unique_constraints
    )

    if has_legacy_unique:
        # SQLite cannot DROP a table-level UNIQUE constraint. Reflect the live
        # schema so extra/legacy columns are preserved during the table rebuild.
        for table_name in inspector.get_table_names():
            if table_name == "signals_log":
                continue
            for fk in inspector.get_foreign_keys(table_name):
                if fk.get("referred_table") == "signals_log":
                    raise RuntimeError(
                        f"SQLite table {table_name} references signals_log; "
                        "refusing an unsafe table rebuild."
                    )

        reflected_table = Table("signals_log", MetaData(), autoload_with=conn)
        legacy_constraints = [
            constraint
            for constraint in reflected_table.constraints
            if isinstance(constraint, UniqueConstraint)
            and {column.name for column in constraint.columns} == {"dedup_key"}
        ]
        if not legacy_constraints:
            raise RuntimeError(
                "SQLite reported a dedup unique constraint but it could not be "
                "reflected safely; refusing to alter signals_log."
            )
        for constraint in legacy_constraints:
            reflected_table.constraints.remove(constraint)

        temp_metadata = MetaData()
        temp_table = reflected_table.to_metadata(
            temp_metadata, name="_signals_log_dedup_rebuild"
        )
        conn.execute(CreateTable(temp_table))
        quoted_columns = ", ".join(
            conn.dialect.identifier_preparer.quote(column.name)
            for column in reflected_table.columns
        )
        conn.execute(text(
            f"INSERT INTO _signals_log_dedup_rebuild ({quoted_columns}) "
            f"SELECT {quoted_columns} FROM signals_log"
        ))
        conn.execute(text("DROP TABLE signals_log"))
        conn.execute(text(
            "ALTER TABLE _signals_log_dedup_rebuild RENAME TO signals_log"
        ))

        # Recreate all reflected lookup indexes after the table swap.
        for index in reflected_table.indexes:
            conn.execute(CreateIndex(index))

    conn.execute(text(index_sql))
    logger.info("[Migration] active-only signal dedup index ready (SQLite)")

def migrate_db():
    """migration برای هر دو دیتابیس"""
    try:
        inspector = inspect(engine)
        if is_sqlite:
            with engine.connect() as conn:
                _add_missing_columns_sqlite(inspector, conn)
                conn.commit()
            logger.info("✅ migration برای SQLite انجام شد")
        else:
            with engine.connect() as conn:
                _add_missing_columns_postgres(inspector, conn)
                conn.commit()
            logger.info("✅ migration برای PostgreSQL انجام شد")
    except Exception as e:
        logger.warning(f"[Database] migration: {e}")

    # This migration is a hard requirement for the recorder's ON CONFLICT target.
    # Fail startup rather than silently running with a schema that rejects inserts.
    try:
        with engine.begin() as conn:
            _migrate_signal_dedup(conn)
    except Exception as e:
        logger.critical(
            "[Database] critical signal dedup migration failed: %s", e,
            exc_info=True,
        )
        raise

    # ═══ جدول subscription_logs ═══
    try:
        with engine.begin() as conn:
            if is_sqlite:
                conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS subscription_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        admin_phone VARCHAR NOT NULL,
                        action_type VARCHAR NOT NULL,
                        description VARCHAR NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """))
            else:
                conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS subscription_logs (
                        id SERIAL PRIMARY KEY,
                        user_id INTEGER NOT NULL REFERENCES users(id),
                        admin_phone VARCHAR NOT NULL,
                        action_type VARCHAR NOT NULL,
                        description VARCHAR NOT NULL,
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
                    );
                """))
        logger.info("[Migration] ✅ جدول subscription_logs آماده است")
    except Exception as e:
        logger.warning(f"[Migration] subscription_logs: {e}")

    # ═══ جدول pricing_settings ═══
    try:
        with engine.begin() as conn:
            if is_sqlite:
                conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS pricing_settings (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        plan_id VARCHAR NOT NULL UNIQUE,
                        price INTEGER DEFAULT 0,
                        old_price INTEGER DEFAULT 0,
                        discount INTEGER DEFAULT 0,
                        popular INTEGER DEFAULT 0,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """))
            else:
                conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS pricing_settings (
                        id SERIAL PRIMARY KEY,
                        plan_id VARCHAR NOT NULL UNIQUE,
                        price INTEGER DEFAULT 0,
                        old_price INTEGER DEFAULT 0,
                        discount INTEGER DEFAULT 0,
                        popular BOOLEAN DEFAULT FALSE,
                        updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
                    );
                """))
        logger.info("[Migration] ✅ جدول pricing_settings آماده است")
    except Exception as e:
        logger.warning(f"[Migration] pricing_settings: {e}")


# ═══ جدول extension_tokens ═══
try:
    with engine.begin() as conn:
        if is_sqlite:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS extension_tokens (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    token_hash VARCHAR NOT NULL,
                    expires_at TIMESTAMP NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """))
        else:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS extension_tokens (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    token_hash VARCHAR NOT NULL,
                    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
                );
            """))
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_extension_tokens_hash ON extension_tokens(token_hash);"
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_extension_tokens_user ON extension_tokens(user_id);"
            )
        )
    logger.info("[Migration] ✅ جدول extension_tokens آماده است")
except Exception as e:
    logger.warning(f"[Migration] extension_tokens: {e}")

# ═══ جدول site_stats_overrides ═══
try:
    with engine.begin() as conn:
        if is_sqlite:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS site_stats_overrides (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    key VARCHAR NOT NULL UNIQUE,
                    value REAL DEFAULT 0.0,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_by VARCHAR
                );
            """))
        else:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS site_stats_overrides (
                    id SERIAL PRIMARY KEY,
                    key VARCHAR NOT NULL UNIQUE,
                    value DOUBLE PRECISION DEFAULT 0.0,
                    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                    updated_by VARCHAR
                );
            """))
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_site_stats_key ON site_stats_overrides(key);"
            )
        )
    logger.info("[Migration] ✅ جدول site_stats_overrides آماده است")
except Exception as e:
    logger.warning(f"[Migration] site_stats_overrides: {e}")
