"""
api/main.py
FastAPI app — نقطه ورود
============================================================
🔴 فاز ۱۰.۹.۴: Scheduler به سرویس مستقل (scheduler_worker) منتقل شد.
"""

import logging
import time as _time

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
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
from api.routers import economic_calendar
from api.routers import analytics
from api.config import settings
from api.database import get_pool_metrics, init_db, migrate_db
from api.process_metrics import read_process_rss_bytes
from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError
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
_startup_logger = logging.getLogger("trademun.startup")
_startup_logger.setLevel(logging.INFO)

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
    _startup_logger.info("[Startup] init_db completed in %.1fms", (_time.perf_counter() - init_started) * 1000)
    migration_started = _time.perf_counter()
    migrate_db()
    _startup_logger.info("[Startup] migrate_db completed in %.1fms", (_time.perf_counter() - migration_started) * 1000)
    _startup_logger.info("[Startup] database ready; elapsed_ms=%.1f", (_time.perf_counter() - startup_started) * 1000)

    # 🔴 فاز ۱۶.۳ — pre-warm cache به صورت async (جلوگیری از بلاک شدن startup)
    import asyncio

    # Dockerfile configures one Uvicorn worker; share one admission limit across API analysis routes.
    app.state.analysis_semaphore = asyncio.Semaphore(3)

    async def _safe_prewarm_async():
        try:
            from services.analyzer_service import prewarm_cache

            # اجرا در threadpool (چون sync هست)
            loop = asyncio.get_event_loop()
            prewarm_started = _time.perf_counter()
            await loop.run_in_executor(None, prewarm_cache)
            _startup_logger.info(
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
                from api.cache_metrics import take_shared_cache_metrics_snapshot
                cache_metrics = take_shared_cache_metrics_snapshot()
                if cache_metrics:
                    _process_memory_logger.info(
                        "[SharedCacheMetrics] service=api windows=5m metrics=%s",
                        cache_metrics,
                    )
                pool_metrics = get_pool_metrics()
                pool_level = (
                    logging.WARNING if pool_metrics["overflow"] > 0 else logging.INFO
                )
                _process_memory_logger.log(
                    pool_level,
                    "[DatabasePool] service=api size=%d checked_in=%d checked_out=%d overflow=%d",
                    pool_metrics["size"], pool_metrics["checked_in"],
                    pool_metrics["checked_out"], pool_metrics["overflow"],
                )
            except Exception as cache_error:
                _process_memory_logger.debug(
                    "[ProcessCache] metrics unavailable: %s", type(cache_error).__name__,
                )
            await asyncio.sleep(60)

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


@app.exception_handler(SQLAlchemyTimeoutError)
async def database_pool_timeout_handler(request: Request, exc: SQLAlchemyTimeoutError):
    """Fail fast with a retryable response when the API DB pool is saturated."""
    logger.warning(
        "[DatabasePool] connection checkout timed out for path=%s",
        request.url.path,
    )
    return JSONResponse(
        status_code=503,
        content={"detail": "database_busy_try_again"},
        headers={"Retry-After": "5"},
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
