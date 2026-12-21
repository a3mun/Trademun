"""
api/main.py
FastAPI app — نقطه ورود
============================================================
🔴 فاز ۱۰.۹.۴: Scheduler به سرویس مستقل (scheduler_worker) منتقل شد.
"""

import logging
import time as _time
from collections import OrderedDict

from fastapi.responses import JSONResponse
from fastapi import Request
from fastapi.exceptions import RequestValidationError

from api.routers import analyze, backtest, orderbook, scan, symbols
from api.routers import auth as auth_router
from api.routers import ws as ws_router
from api.routers import extension
from api.routers import analyze, backtest, orderbook, scan, symbols, share
from contextlib import asynccontextmanager
from fastapi import Request
from sqlmodel import Session
from api.database import engine
from api.models import User
from sqlalchemy import update, or_
from datetime import datetime, timezone, timedelta
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
from api.routers import economic_calendar
from api.routers import analytics
from api.config import settings
from api.database import init_db, migrate_db
from api.process_metrics import read_process_rss_bytes
from api.routers import admin, subscription
from api.routers import admin_ws
from api.routers import notifications as notifications_router
from api.routers import tickets
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from api.routers import ai
from api.routers import trading_bot as trading_bot_router

# ═══════════════════════════════════════════════════════════
# Logging
# ═══════════════════════════════════════════════════════════
logging.basicConfig(
    level=logging.INFO if settings.DEBUG else logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# Avoid a synchronous database write on every authenticated API request.
# The database predicate remains as a cross-process guard; this local cache
# prevents repeated round-trips within the normal single-worker deployment.
_LAST_SEEN_WRITE_INTERVAL_SECONDS = 60.0
_LAST_SEEN_CACHE_MAX_ENTRIES = 10000
_last_seen_write_at: OrderedDict[str, float] = OrderedDict()


def _should_persist_last_seen(subject: str, *, now: float | None = None) -> bool:
    current = _time.monotonic() if now is None else now
    previous = _last_seen_write_at.get(subject)
    if previous is not None and current - previous < _LAST_SEEN_WRITE_INTERVAL_SECONDS:
        _last_seen_write_at.move_to_end(subject)
        return False
    _last_seen_write_at[subject] = current
    _last_seen_write_at.move_to_end(subject)
    while len(_last_seen_write_at) > _LAST_SEEN_CACHE_MAX_ENTRIES:
        _last_seen_write_at.popitem(last=False)
    return True


_process_memory_logger = logging.getLogger("trademun.process_memory")
_process_memory_logger.setLevel(logging.INFO)


# ═══════════════════════════════════════════════════════════
# Lifespan (فقط DB)
# ═══════════════════════════════════════════════════════════
@asynccontextmanager
async def lifespan(app: FastAPI):
    startup_started = _time.perf_counter()
    logger.info(f"🚀 {settings.APP_NAME} v{settings.APP_VERSION} در حال شروع...")
    init_started = _time.perf_counter()
    init_db()
    logger.info("[Startup] init_db completed in %.1fms", (_time.perf_counter() - init_started) * 1000)
    migration_started = _time.perf_counter()
    migrate_db()
    logger.info("[Startup] migrate_db completed in %.1fms", (_time.perf_counter() - migration_started) * 1000)
    logger.info("[Startup] database ready; elapsed_ms=%.1f", (_time.perf_counter() - startup_started) * 1000)

    # 🔴 فاز ۱۶.۳ — pre-warm cache به صورت async (جلوگیری از بلاک شدن startup)
    import asyncio

    async def _safe_prewarm_async():
        try:
            from services.analyzer_service import prewarm_cache

            # اجرا در threadpool (چون sync هست)
            loop = asyncio.get_event_loop()
            prewarm_started = _time.perf_counter()
            await loop.run_in_executor(None, prewarm_cache)
            logger.info(
                "[Prewarm] cache warmed in %.1fms",
                (_time.perf_counter() - prewarm_started) * 1000,
            )
        except Exception as e:
            logger.warning(f"[Prewarm] خطا: {e!r}")

    # Keep every lifespan-owned task so shutdown can cancel and await it.
    background_tasks: list[asyncio.Task] = []
    app.state.background_tasks = background_tasks
    background_tasks.append(
        asyncio.create_task(_safe_prewarm_async(), name="trademun-cache-prewarm")
    )

    async def _monitor_process_memory():
        while True:
            rss_bytes = read_process_rss_bytes()
            if rss_bytes is not None:
                _process_memory_logger.info(
                    "[ProcessMemory] service=api rss_mb=%.1f",
                    rss_bytes / (1024 * 1024),
                )
            try:
                from services.cache import (
                    analysis_cache, data_cache, negative_cache_stats, quote_cache,
                )
                negative = negative_cache_stats()
                _process_memory_logger.info(
                    "[ProcessCache] service=api data=%d analysis=%d quote=%d negative=%d",
                    data_cache.size(), analysis_cache.size(), quote_cache.size(),
                    int(negative.get("total") or 0),
                )
            except Exception as cache_error:
                _process_memory_logger.debug(
                    "[ProcessCache] metrics unavailable: %s", type(cache_error).__name__,
                )
            await asyncio.sleep(300)

    background_tasks.append(
        asyncio.create_task(_monitor_process_memory(), name="trademun-api-rss-monitor")
    )

    # 🔴 فاز ۱۶.۴ — شروع WebSocket تبدیل
    try:
        from core.tabdeal_ws import start_tabdeal_ws

        background_tasks.append(start_tabdeal_ws())
        logger.info("✅ Tabdeal WebSocket started")
    except Exception as e:
        logger.warning(f"[TabdealWS] failed: {e}")

    # 🔴 فاز ۱۶.۵ — شروع WebSocket نوبیتکس (قیمت لحظه‌ای)
    try:
        from core.nobitex_ws import start_nobitex_ws

        background_tasks.append(start_nobitex_ws())
        logger.info("✅ Nobitex WebSocket started")
    except Exception as e:
        logger.warning(f"[NobitexWS] failed: {e}")

    # 🔴 فاز ۱۶.۵ — شروع WebSocket بیت‌پین
    try:
        from core.bitpin_ws import start_bitpin_ws

        background_tasks.append(start_bitpin_ws())
        logger.info("✅ Bitpin WebSocket started")
    except Exception as e:
        logger.warning(f"[BitpinWS] failed: {e}")

    # 🔴 فاز ۱۶.۵ — شروع WebSocket والکس
    try:
        from core.wallex_ws import start_wallex_ws

        background_tasks.append(start_wallex_ws())
        logger.info("✅ Wallex WebSocket started")
    except Exception as e:
        logger.warning(f"[WallexWS] failed: {e}")

    # 🔴 فاز ۱۶.۵ — شروع WebSocket فارکس (Biquote)
    try:
        from core.forex_ws import start_forex_ws

        background_tasks.append(start_forex_ws())
        logger.info("✅ Forex WebSocket started")
    except Exception as e:
        logger.warning(f"[ForexWS] failed: {e}")

    try:
        yield
    finally:
        # Stop client producers and shared WS loops before the event loop closes.
        try:
            from services.ws_manager import ws_manager

            await ws_manager.shutdown()
        except Exception as e:
            logger.warning(f"[WS] shutdown cleanup failed: {e!r}")

        # Stop long-lived exchange WebSocket/prewarm tasks as well.
        for task in background_tasks:
            if not task.done():
                task.cancel()
        if background_tasks:
            await asyncio.gather(*background_tasks, return_exceptions=True)
        app.state.background_tasks = []
        logger.info("👋 خداحافظ")


# ═══════════════════════════════════════════════════════════
# WebSocket sub-app
# ═══════════════════════════════════════════════════════════
ws_app = FastAPI()
ws_app.include_router(ws_router.router)


# ═══════════════════════════════════════════════════════════
# App اصلی (فقط یک بار تعریف — تکراری حذف شد)
# ═══════════════════════════════════════════════════════════
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="دستیار هوشمند تحلیل و مانیتورینگ بازار — Trademun",
    lifespan=lifespan,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
)


@app.middleware("http")
async def update_last_seen(request: Request, call_next):
    # 🔴 آپدیت last_seen_at در هر درخواستی که توکن داره
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        try:
            from api.auth import decode_token
            from api.models import User
            from sqlalchemy import update, or_
            from datetime import datetime, timezone, timedelta

            token = auth_header.split(" ")[1]
            payload = decode_token(token)
            if payload and "sub" in payload:
                phone = str(payload["sub"])
                if _should_persist_last_seen(phone):
                    now = datetime.now(timezone.utc)
                    with Session(engine) as session:
                        result = session.exec(
                            update(User)
                            .where(User.phone == phone)
                            .where(
                                or_(
                                    User.last_seen_at.is_(None),
                                    User.last_seen_at < now - timedelta(seconds=60),
                                )
                            )
                            .values(last_seen_at=now)
                        )
                        if result.rowcount:
                            session.commit()
        except Exception as e:
            logger.warning(
                "[LastSeen] persistence skipped: %s", type(e).__name__, exc_info=True,
            )

    response = await call_next(request)
    return response


# ⬅️ سرو کردن فایل‌های تیکت
_tickets_dir = Path("data/tickets")
_tickets_dir.mkdir(parents=True, exist_ok=True)
app.mount("/data/tickets", StaticFiles(directory=str(_tickets_dir)), name="tickets")

# ⚠️ پوشه data/backups به صورت عمومی mount نمی‌شه — فقط از endpoint امن /admin/backups/{name}/download


@app.exception_handler(RequestValidationError)
async def request_validation_handler(request: Request, exc: RequestValidationError):
    # Trading-bot requests contain API private keys. Never echo validation input.
    if request.url.path.startswith("/trading-bot/"):
        return JSONResponse(
            status_code=422,
            content={"detail": "درخواست نامعتبر است"},
        )
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors()},
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"[Global Exception] {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "خطای داخلی سرور. لطفاً بعداً تلاش کنید."},
        headers={
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "*",
            "Access-Control-Allow-Headers": "*",
        },
    )


# ═══════════════════════════════════════════════════════════
# CORS
# ═══════════════════════════════════════════════════════════
_cors_origins = list(settings.CORS_ORIGINS) if settings.CORS_ORIGINS else []
for _dev in ("http://localhost:3000", "http://127.0.0.1:3000"):
    if _dev not in _cors_origins:
        _cors_origins.append(_dev)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-TradingBot-Error-Reference"],
)

# ⬅️ استخراج IP واقعی از هدرهای Caddy
app.add_middleware(ProxyHeadersMiddleware, trusted_hosts="*")


# ═══════════════════════════════════════════════════════════
# Routers
# ═══════════════════════════════════════════════════════════
app.include_router(analyze.router)
app.include_router(symbols.router)
app.include_router(scan.router)
app.include_router(backtest.router)
app.include_router(orderbook.router)
app.include_router(auth_router.router)
app.include_router(subscription.router)
app.include_router(admin.router)
app.include_router(admin_ws.router)
app.include_router(notifications_router.router)
app.include_router(tickets.router)
app.include_router(extension.router)
app.include_router(share.router)
app.include_router(ai.router)
app.include_router(economic_calendar.router)
app.include_router(analytics.router)
app.include_router(trading_bot_router.router)

# ═══════════════════════════════════════════════════════════
# Mount WebSocket
# ═══════════════════════════════════════════════════════════
app.mount("/api", ws_app)


# ═══════════════════════════════════════════════════════════
# Health Check
# ═══════════════════════════════════════════════════════════
@app.get("/", tags=["Health"])
async def root():
    return {
        "ok": True,
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "phase": "فاز ۱۰.۹.۴ — Scheduler Worker",
    }


@app.get("/health", tags=["Health"])
async def health():
    return {"ok": True, "status": "healthy"}
