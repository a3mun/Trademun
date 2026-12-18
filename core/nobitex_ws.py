"""
core/nobitex_ws.py
WebSocket نوبیتکس (Centrifugo) — نسخه ۸.۰ (نهایی)
============================================================
🔴 چرا: REST API نوبیتکس ۷-۸ ثانیه تأخیر داره.
   WebSocket نوبیتکس قیمت رو لحظه‌ای push می‌کنه.

نسخه ۸.۰ — فاز ۱۶.۵ (نهایی):
  • کانال `public:orderbook-{SYMBOL}` (هر ۱ ثانیه پیام)
  • قیمت = `lastTradePrice` (دقیقاً همون «آخرین معامله» در پنل نوبیتکس)
  • `/10` برای IRT (نوبیتکس ریالی می‌ده)
  • logging دقیق برای دیباگ
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional

from centrifuge import (
    Client,
    ClientEventHandler,
    ConnectedContext,
    SubscriptionEventHandler,
    PublicationContext,
)

# 🔴 تنظیم logging — فقط اگر قبلاً تنظیم نشده باشه
if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

logger = logging.getLogger(__name__)

NOBITEX_WS_URL = "wss://ws.nobitex.ir/connection/websocket"

# کش‌های سراسری
_nobitex_prices: dict[str, float] = {}
_nobitex_price_observed_at: dict[str, datetime] = {}
_nobitex_price_timestamp_sources: dict[str, str] = {}
_nobitex_book_observed_at: dict[str, datetime] = {}
_nobitex_book_timestamp_sources: dict[str, str] = {}
_nobitex_market_stats: dict[str, dict] = {}
_nobitex_best_quotes: dict[str, dict] = {}


# 🔴 کانال‌های اردربوک — سریع‌تر از market-stats (برای قیمت)
SUBSCRIBE_ORDERBOOK_CHANNELS = [
    "public:orderbook-BTCIRT",
    "public:orderbook-BTCUSDT",
    "public:orderbook-ETHIRT",
    "public:orderbook-ETHUSDT",
    "public:orderbook-USDTIRT",
    "public:orderbook-PAXGIRT",
    "public:orderbook-PAXGUSDT",
    "public:orderbook-XAUTIRT",
    "public:orderbook-XAUTUSDT",
    "public:orderbook-SOLUSDT",
    "public:orderbook-XRPUSDT",
    "public:orderbook-DOGEUSDT",
]

# 🔴 کانال‌های market-stats — برای change_pct (دقیق، ولی آهسته‌تر)
SUBSCRIBE_STATS_CHANNELS = [
    "public:market-stats-BTCIRT",
    "public:market-stats-BTCUSDT",
    "public:market-stats-ETHIRT",
    "public:market-stats-ETHUSDT",
    "public:market-stats-USDTIRT",
    "public:market-stats-PAXGIRT",
    "public:market-stats-PAXGUSDT",
    "public:market-stats-XAUTIRT",
    "public:market-stats-XAUTUSDT",
    "public:market-stats-SOLUSDT",
    "public:market-stats-XRPUSDT",
    "public:market-stats-DOGEUSDT",
]


def _nobitex_to_standard(symbol: str) -> Optional[str]:
    """BTCIRT → BTC-IRT | BTCUSDT → BTC-USD"""
    if not symbol:
        return None
    upper = symbol.upper()
    if upper.endswith("IRT"):
        return upper[:-3] + "-IRT"
    if upper.endswith("USDT"):
        return upper[:-4] + "-USD"
    return None


def _process_publication(channel: str, data: dict) -> None:
    """پردازش پیام منتشرشده از کانال (orderbook یا market-stats)"""
    try:
        if not isinstance(data, dict):
            return

        # ─── کانال orderbook → قیمت ───
        if channel.startswith("public:orderbook-"):
            symbol = channel.replace("public:orderbook-", "")
            ticker_std = _nobitex_to_standard(symbol)
            if not ticker_std:
                return

            last_price = data.get("lastTradePrice")
            price = None
            if last_price is not None:
                try:
                    parsed_price = float(last_price)
                    if parsed_price > 0 and parsed_price < float("inf"):
                        price = parsed_price
                except (TypeError, ValueError):
                    price = None

            # Nobitex `lastTradePrice` is in rial for IRT markets.
            if price is not None and ticker_std.endswith("-IRT"):
                price = price / 10.0

            best_bid = best_ask = mid = spread_pct = None
            try:
                # The public orderbook payload contains bids/asks as [price, volume].
                # Reuse the same normalization as REST so Nobitex's occasional
                # bid/ask label reversal cannot corrupt side-specific exit marks.
                from core.orderbook import normalize_orderbook

                book = normalize_orderbook(ticker_std, "nobitex", data, depth=20)
                if book:
                    divisor = 10.0 if ticker_std.endswith("-IRT") else 1.0
                    best_bid = float(book["best_bid"]) / divisor
                    best_ask = float(book["best_ask"]) / divisor
                    mid = float(book["mid"]) / divisor
                    spread_pct = float(book["spread_pct"])
                    if not (0 < best_bid <= best_ask and mid > 0):
                        best_bid = best_ask = mid = spread_pct = None
            except (ArithmeticError, KeyError, TypeError, ValueError):
                # Last trade remains available if the orderbook snapshot is malformed.
                pass

            # A book-only publication is still useful for executable marks.
            # Do not replace a previously observed last trade with a missing one.
            if price is None and (best_bid is None or best_ask is None):
                return

            received_at = datetime.now(timezone.utc)
            observed_at = received_at
            timestamp_source = "received_at"
            raw_last_update = data.get("lastUpdate")
            try:
                last_update_ms = float(raw_last_update)
                if last_update_ms > 0 and last_update_ms < float("inf"):
                    observed_at = datetime.fromtimestamp(last_update_ms / 1000.0, tz=timezone.utc)
                    timestamp_source = "exchange_last_update"
            except (OverflowError, OSError, TypeError, ValueError):
                # Older payloads may omit lastUpdate; receipt time is a fallback,
                # not proof that the exchange book itself was freshly updated.
                pass
            if price is not None:
                _nobitex_prices[ticker_std] = price
                _nobitex_price_observed_at[ticker_std] = observed_at
                _nobitex_price_timestamp_sources[ticker_std] = timestamp_source

            if best_bid is not None and best_ask is not None:
                _nobitex_book_observed_at[ticker_std] = observed_at
                _nobitex_book_timestamp_sources[ticker_std] = timestamp_source
            else:
                _nobitex_book_observed_at.pop(ticker_std, None)
                _nobitex_book_timestamp_sources.pop(ticker_std, None)

            _nobitex_best_quotes[ticker_std] = {
                "best_bid": best_bid,
                "best_ask": best_ask,
                "mid": mid,
                "spread_pct": spread_pct,
            }
            logger.debug(
                f"[NobitexWS] {ticker_std} last={price if price is not None else 'unavailable'} "
                f"bid={best_bid} ask={best_ask} (orderbook)"
            )
            return

        # ─── کانال market-stats → change_pct ───
        if channel.startswith("public:market-stats-"):
            symbol = channel.replace("public:market-stats-", "")
            ticker_std = _nobitex_to_standard(symbol)
            if not ticker_std:
                return

            # فقط stats رو ذخیره کن — قیمت همچنان از orderbook میاد
            _nobitex_market_stats[ticker_std] = data
            logger.debug(f"[NobitexWS] {ticker_std} stats updated")
            return

    except Exception as e:
        logger.debug(f"[NobitexWS] process error: {e!r}")


class _NobitexClientEventHandler(ClientEventHandler):
    """مدیریت رویدادهای سطح کلاینت"""

    async def on_connected(self, ctx: ConnectedContext) -> None:
        logger.info(f"[NobitexWS] connected — client={getattr(ctx, 'client', '?')}")

    async def on_disconnected(self, ctx) -> None:
        logger.warning(f"[NobitexWS] disconnected — code={getattr(ctx, 'code', '?')}")

    async def on_error(self, ctx) -> None:
        logger.warning(f"[NobitexWS] error — {getattr(ctx, 'error', ctx)}")


class _StatsHandler(SubscriptionEventHandler):
    """Handler برای کانال orderbook"""

    def __init__(self, channel: str):
        self.channel = channel

    async def on_publication(self, ctx: PublicationContext) -> None:
        try:
            data = ctx.pub.data
            _process_publication(self.channel, data)
        except Exception as e:
            logger.debug(f"[NobitexWS] handler error ({self.channel}): {e!r}")


async def _listen_nobitex():
    """حلقه‌ی اتصال با reconnect خودکار"""
    while True:
        try:
            client = Client(
                address=NOBITEX_WS_URL,
                events=_NobitexClientEventHandler(),
            )

            subscriptions = []
            all_channels = SUBSCRIBE_ORDERBOOK_CHANNELS + SUBSCRIBE_STATS_CHANNELS
            for channel in all_channels:
                handler = _StatsHandler(channel)
                sub = client.new_subscription(channel, handler)
                subscriptions.append(sub)

            await client.connect()
            logger.info(f"[NobitexWS] connected to {NOBITEX_WS_URL}")

            for sub in subscriptions:
                await sub.subscribe()
            logger.info(
                f"[NobitexWS] subscribed to {len(subscriptions)} channels "
                f"({len(SUBSCRIBE_ORDERBOOK_CHANNELS)} orderbook + "
                f"{len(SUBSCRIBE_STATS_CHANNELS)} market-stats)"
            )

            # SDK خودش ping/pong و reconnect رو مدیریت می‌کنه
            while True:
                await asyncio.sleep(30)
                if not getattr(client, "connected", True):
                    logger.warning("[NobitexWS] client disconnected — reconnecting")
                    break

        except asyncio.CancelledError:
            logger.info("[NobitexWS] listen cancelled")
            return
        except Exception as e:
            logger.warning(f"[NobitexWS] reconnect in 5s: {e!r}")
            await asyncio.sleep(5)


def start_nobitex_ws():
    """شروع WebSocket در پس‌زمینه (از lifespan صدا زده می‌شه)"""
    task = asyncio.create_task(_listen_nobitex())
    logger.info("[NobitexWS] started")
    return task


def get_nobitex_price(ticker: str) -> Optional[float]:
    return _nobitex_prices.get(ticker.upper())


def get_nobitex_price_snapshot(ticker: str) -> Optional[dict]:
    """Return last trade plus normalized executable best bid/ask and UTC time."""
    key = ticker.upper()
    price = _nobitex_prices.get(key)
    price_observed_at = _nobitex_price_observed_at.get(key)
    book_observed_at = _nobitex_book_observed_at.get(key)
    observed_at = book_observed_at or price_observed_at
    if observed_at is None:
        return None
    quote = _nobitex_best_quotes.get(key, {})
    return {
        "price": price,
        "observed_at": observed_at.isoformat(),
        "timestamp_source": (
            _nobitex_book_timestamp_sources.get(key)
            if book_observed_at is not None
            else _nobitex_price_timestamp_sources.get(key, "received_at")
        ),
        "price_observed_at": price_observed_at.isoformat() if price_observed_at is not None else None,
        "price_timestamp_source": _nobitex_price_timestamp_sources.get(key),
        "book_observed_at": book_observed_at.isoformat() if book_observed_at is not None else None,
        "book_timestamp_source": _nobitex_book_timestamp_sources.get(key),
        "best_bid": quote.get("best_bid"),
        "best_ask": quote.get("best_ask"),
        "mid": quote.get("mid"),
        "spread_pct": quote.get("spread_pct"),
    }


def get_nobitex_stats(ticker: str) -> Optional[dict]:
    return _nobitex_market_stats.get(ticker.upper())
