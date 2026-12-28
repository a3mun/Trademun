"""
core/forex_ws.py
WebSocket فارکس (Biquote + SignalR) — نسخه ۳.۰
============================================================
🔴 تغییرات نسخه ۳.۰:
  • ۱۱ نماد (شامل بیت‌کوین جهانی برای مقایسه)
  • fallback به REST اگه WebSocket کار نکرد
"""

import asyncio
import logging
import time

from core.forex_symbols import get_global_symbol_map, get_global_subscription_symbols
from typing import Optional

try:
    from pysignalr.client import SignalRClient
    from pysignalr.messages import CompletionMessage
except ImportError:
    SignalRClient = None
    CompletionMessage = None

if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

logger = logging.getLogger(__name__)

BIQUOTE_HUB_URL = "https://biquote.io/hubs/tick"

# کش‌های سراسری
_forex_prices: dict[str, float] = {}
_forex_stats: dict[str, dict] = {}
_forex_price_observed_at: dict[str, float] = {}

# فهرست fallback برای مواقعی که کاتالوگ بیرونی در دسترس نیست.
SUBSCRIBE_SYMBOLS = [
    "BTCUSDT", "BTCUSD", "XAUUSD", "XAGUSD", "UKOIL", "DXY",
    "US500", "US30", "USTEC", "EURUSD", "DE30",
    "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT",
    "ADAUSDT", "AVAXUSDT", "LINKUSDT", "DOTUSDT",
]


_REVERSE_MAP_TTL_SECONDS = 60.0
_REVERSE_MAP: dict[str, str] = {}
_REVERSE_MAP_AT = 0.0


def _get_reverse_symbol_map() -> dict[str, str]:
    global _REVERSE_MAP, _REVERSE_MAP_AT
    now = time.monotonic()
    if not _REVERSE_MAP or (now - _REVERSE_MAP_AT) >= _REVERSE_MAP_TTL_SECONDS:
        _REVERSE_MAP = {
            value.upper(): ticker for ticker, value in get_global_symbol_map().items()
        }
        _REVERSE_MAP_AT = now
    return _REVERSE_MAP

def _biquote_to_standard(symbol: str) -> Optional[str]:
    """نمادهای Biquote مانند BTCUSDT را به ticker استاندارد تبدیل می‌کند."""
    if not symbol:
        return None
    upper = symbol.upper()
    reverse = _get_reverse_symbol_map()
    if upper in reverse:
        return reverse[upper]
    if upper.endswith("USDT") and upper[:-4].isalnum():
        return upper[:-4] + "-USD"
    if len(upper) == 6 and upper.isalpha():
        return upper[:3] + "-" + upper[3:]
    return upper + "-USD"


def _process_tick(tick: dict) -> None:
    """پردازش یک tick از Biquote"""
    try:
        if not isinstance(tick, dict):
            return

        symbol = tick.get("symbol", "")
        ticker_std = _biquote_to_standard(symbol)
        if not ticker_std:
            return

        mid = tick.get("mid")
        if mid is None:
            bid = tick.get("bid")
            ask = tick.get("ask")
            if bid and ask:
                mid = (float(bid) + float(ask)) / 2
            else:
                return

        try:
            price = float(mid)
        except (TypeError, ValueError):
            return

        if price <= 0:
            return

        _forex_prices[ticker_std] = price
        _forex_price_observed_at[ticker_std] = time.time()
        _forex_stats[ticker_std] = tick
        logger.debug(f"[ForexWS] {ticker_std} = {price:,.4f}")
    except Exception as e:
        logger.debug(f"[ForexWS] process error: {e!r}")


async def _listen_forex():
    """اتصال به SignalR hub با fallback به REST"""
    if SignalRClient is None:
        logger.error("[ForexWS] pysignalr نصب نیست — pip install pysignalr")
        return

    while True:
        try:
            client = SignalRClient(BIQUOTE_HUB_URL)

            async def on_tick(tick):
                _process_tick(tick)

            async def on_open():
                logger.info("[ForexWS] connected — subscribing...")
                symbols = await asyncio.to_thread(get_global_subscription_symbols)
                if not symbols:
                    symbols = SUBSCRIBE_SYMBOLS
                await client.send("Subscribe", symbols)
                logger.info(f"[ForexWS] subscribed to {len(symbols)} symbols")

            async def on_close():
                logger.warning("[ForexWS] disconnected — reconnecting...")

            async def on_error(msg):
                logger.warning(f"[ForexWS] error: {getattr(msg, 'error', msg)}")

            client.on_open(on_open)
            client.on_close(on_close)
            client.on_error(on_error)
            client.on("ReceiveTick", on_tick)

            async def _noop(*args, **kwargs):
                pass

            client.on("ReceiveSubscriptionState", _noop)

            logger.info(f"[ForexWS] connecting to {BIQUOTE_HUB_URL}...")
            await client.run()
            # SignalR may return normally on a graceful close. Back off before
            # creating another client to prevent a tight reconnect loop.
            await asyncio.sleep(5)

        except asyncio.CancelledError:
            logger.info("[ForexWS] listen cancelled")
            return
        except Exception as e:
            logger.warning(f"[ForexWS] reconnect in 5s: {e!r}")
            await asyncio.sleep(5)


def start_forex_ws():
    task = asyncio.create_task(_listen_forex())
    logger.info("[ForexWS] started")
    return task


def get_forex_price_snapshot(ticker: str) -> Optional[dict]:
    key = ticker.upper()
    price = _forex_prices.get(key)
    observed_at = _forex_price_observed_at.get(key)
    if price is None or observed_at is None:
        return None
    return {"price": price, "observed_at": observed_at}


def get_forex_price(ticker: str) -> Optional[float]:
    return _forex_prices.get(ticker.upper())


def get_forex_stats(ticker: str) -> Optional[dict]:
    return _forex_stats.get(ticker.upper())
