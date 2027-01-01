"""
core/nobitex_ws.py
WebSocket نوبیتکس (Centrifugo) — نسخه ۸.۰ (نهایی)
============================================================
🔴 چرا: REST API نوبیتکس ۷-۸ ثانیه تأخیر داره.
   WebSocket نوبیتکس قیمت رو لحظه‌ای push می‌کنه.

نسخه ۸.۰ — فاز ۱۶.۵ (نهایی):
  • کانال `public:orderbook-{SYMBOL}` برای Bid/Ask و عمق قابل معامله
  • کانال `public:trades-{SYMBOL}` برای آخرین معامله با زمان واقعی معامله
  • زمان آخرین معامله و زمان آخرین تغییر دفتر سفارش جدا نگه داشته می‌شوند
  • `/10` برای IRT (نوبیتکس ریالی می‌دهد)
  • logging دقیق برای دیباگ
"""

import asyncio
import logging
import threading
import time
import json
import os
from pathlib import Path

import requests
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
NOBITEX_REST_ORDERBOOK_ALL_URL = "https://apiv2.nobitex.ir/v3/orderbook/all"
NOBITEX_REST_ORDERBOOK_REFRESH_SECONDS = 5.0
NOBITEX_REST_ORDERBOOK_TIMEOUT = (2, 3)
NOBITEX_REST_ORDERBOOK_STALE_SECONDS = 15.0
NOBITEX_SHARED_ORDERBOOK_SNAPSHOT_PATH = Path(
    os.getenv("NOBITEX_SHARED_ORDERBOOK_SNAPSHOT_PATH", "data/nobitex_orderbook_shared_snapshot.json")
)
NOBITEX_SHARED_ORDERBOOK_SNAPSHOT_MAX_AGE_SECONDS = 15.0

# کش‌های سراسری
_nobitex_prices: dict[str, float] = {}
_nobitex_price_observed_at: dict[str, datetime] = {}
_nobitex_price_timestamp_sources: dict[str, str] = {}
_nobitex_book_observed_at: dict[str, datetime] = {}
_nobitex_book_received_at: dict[str, datetime] = {}
_nobitex_book_timestamp_sources: dict[str, str] = {}
_nobitex_market_stats: dict[str, dict] = {}
_nobitex_best_quotes: dict[str, dict] = {}
_nobitex_book_transport_sources: dict[str, str] = {}
_nobitex_acknowledged_channels: set[str] = set()
_nobitex_logged_active_channels: set[str] = set()
_nobitex_subscription_lock = threading.Lock()
_nobitex_rest_refresh_lock = threading.Lock()
_nobitex_rest_refresh_last_attempt = 0.0
_nobitex_cache_lock = threading.Lock()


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
    "public:orderbook-BNBUSDT",
]

# Public trades carry the exchange timestamp of each actual trade.
SUBSCRIBE_TRADES_CHANNELS = [
    channel.replace("public:orderbook-", "public:trades-")
    for channel in SUBSCRIBE_ORDERBOOK_CHANNELS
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
    "public:market-stats-BNBUSDT",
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


def _clear_nobitex_symbol_cache(exchange_symbol: str) -> None:
    """Drop cached quote state when a non-static dynamic symbol is unsubscribed."""
    ticker = _nobitex_to_standard(exchange_symbol)
    if not ticker:
        return
    with _nobitex_cache_lock:
        _nobitex_prices.pop(ticker, None)
        _nobitex_price_observed_at.pop(ticker, None)
        _nobitex_price_timestamp_sources.pop(ticker, None)
        _nobitex_book_observed_at.pop(ticker, None)
        _nobitex_book_received_at.pop(ticker, None)
        _nobitex_book_timestamp_sources.pop(ticker, None)
        _nobitex_book_transport_sources.pop(ticker, None)
        _nobitex_market_stats.pop(ticker, None)
        _nobitex_best_quotes.pop(ticker, None)


def _process_publication(channel: str, data: dict, *, transport_source: str = "websocket") -> None:
    """پردازش پیام منتشرشده از کانال (orderbook یا market-stats)"""
    try:
        if not isinstance(data, dict):
            return

        # ─── کانال public trades → آخرین معامله با زمان واقعی معامله ───
        if channel.startswith("public:trades-"):
            symbol = channel.replace("public:trades-", "")
            ticker_std = _nobitex_to_standard(symbol)
            if not ticker_std:
                return
            try:
                price = float(data.get("price"))
                trade_time_ms = float(data.get("time"))
                if (
                    not (price > 0 and price < float("inf"))
                    or not (trade_time_ms > 0 and trade_time_ms < float("inf"))
                ):
                    return
                observed_at = datetime.fromtimestamp(
                    trade_time_ms / 1000.0, tz=timezone.utc
                )
            except (OverflowError, OSError, TypeError, ValueError):
                return

            if ticker_std.endswith("-IRT"):
                price /= 10.0
            with _nobitex_cache_lock:
                previous_trade_at = _nobitex_price_observed_at.get(ticker_std)
                # Centrifugo publications can be delayed or replayed. Never let an
                # older exchange trade roll the process-local quote cache backwards.
                if previous_trade_at is not None and observed_at < previous_trade_at:
                    return
                _nobitex_prices[ticker_std] = price
                _nobitex_price_observed_at[ticker_std] = observed_at
                _nobitex_price_timestamp_sources[ticker_std] = "exchange_trade_time"
            if logger.isEnabledFor(logging.DEBUG):
                logger.debug(
                    "[NobitexWS] %s trade=%s at=%s",
                    ticker_std, price, observed_at.isoformat(),
                )
            return

        # ─── کانال orderbook → فقط قیمت‌های قابل معامله و spread ───
        if channel.startswith("public:orderbook-"):
            symbol = channel.replace("public:orderbook-", "")
            ticker_std = _nobitex_to_standard(symbol)
            if not ticker_std:
                return

            received_at = datetime.now(timezone.utc)
            observed_at = received_at
            timestamp_source = "received_at"
            raw_last_update = data.get("lastUpdate")
            try:
                last_update_ms = float(raw_last_update)
                if last_update_ms > 0 and last_update_ms < float("inf"):
                    observed_at = datetime.fromtimestamp(
                        last_update_ms / 1000.0, tz=timezone.utc
                    )
                    timestamp_source = "exchange_last_update"
            except (OverflowError, OSError, TypeError, ValueError):
                pass

            best_bid = best_ask = mid = spread_pct = None
            normalized_bids = normalized_asks = None
            try:
                # Official Nobitex semantics: bids are buys, asks are sells.
                # A crossed or malformed book is rejected, never side-swapped.
                from core.orderbook import normalize_orderbook

                book = normalize_orderbook(ticker_std, "nobitex", data, depth=20)
                if book:
                    divisor = 10.0 if ticker_std.endswith("-IRT") else 1.0
                    best_bid = float(book["best_bid"]) / divisor
                    best_ask = float(book["best_ask"]) / divisor
                    mid = float(book["mid"]) / divisor
                    spread_pct = float(book["spread_pct"])
                    normalized_bids = [
                        {"price": float(level["price"]) / divisor, "quantity": float(level["quantity"])}
                        for level in book["bids"]
                    ]
                    normalized_asks = [
                        {"price": float(level["price"]) / divisor, "quantity": float(level["quantity"])}
                        for level in book["asks"]
                    ]
                    if not (0 < best_bid < best_ask and mid > 0):
                        best_bid = best_ask = mid = spread_pct = None
                        normalized_bids = normalized_asks = None
            except (ArithmeticError, KeyError, TypeError, ValueError):
                pass

            with _nobitex_cache_lock:
                previous_book_at = _nobitex_book_observed_at.get(ticker_std)
                previous_book_source = _nobitex_book_timestamp_sources.get(ticker_std)
                previous_transport = _nobitex_book_transport_sources.get(ticker_std)
                if best_bid is None or best_ask is None:
                    return
                if timestamp_source == "received_at" and previous_book_source == "exchange_last_update":
                    return
                if previous_book_at is not None and previous_book_source == timestamp_source:
                    if observed_at < previous_book_at:
                        return
                    if observed_at == previous_book_at and previous_transport == "websocket" and transport_source == "rest_snapshot":
                        return
                _nobitex_book_observed_at[ticker_std] = observed_at
                _nobitex_book_received_at[ticker_std] = received_at
                _nobitex_book_timestamp_sources[ticker_std] = timestamp_source
                _nobitex_book_transport_sources[ticker_std] = transport_source

                _nobitex_best_quotes[ticker_std] = {
                    "best_bid": best_bid,
                    "best_ask": best_ask,
                    "mid": mid,
                    "spread_pct": spread_pct,
                    "bids": normalized_bids,
                    "asks": normalized_asks,
                }
            if logger.isEnabledFor(logging.DEBUG):
                logger.debug(
                    "[NobitexWS] %s bid=%s ask=%s (orderbook)",
                    ticker_std, best_bid, best_ask,
                )
            return

        # ─── کانال market-stats → change_pct ───
        if channel.startswith("public:market-stats-"):
            symbol = channel.replace("public:market-stats-", "")
            ticker_std = _nobitex_to_standard(symbol)
            if not ticker_std:
                return

            # فقط stats رو ذخیره کن — قیمت همچنان از orderbook میاد
            with _nobitex_cache_lock:
                _nobitex_market_stats[ticker_std] = data
            if logger.isEnabledFor(logging.DEBUG):
                logger.debug("[NobitexWS] %s stats updated", ticker_std)
            return

    except Exception as e:
        logger.debug("[NobitexWS] process error: %r", e)


class _NobitexClientEventHandler(ClientEventHandler):
    """مدیریت رویدادهای سطح کلاینت"""

    async def on_connected(self, ctx: ConnectedContext) -> None:
        logger.info(f"[NobitexWS] connected — client={getattr(ctx, 'client', '?')}")

    async def on_disconnected(self, ctx) -> None:
        logger.warning(f"[NobitexWS] disconnected — code={getattr(ctx, 'code', '?')}")

    async def on_error(self, ctx) -> None:
        error = getattr(ctx, "error", None)
        logger.warning(
            "[NobitexWS] error — code=%s type=%s",
            getattr(ctx, "code", None), type(error).__name__,
        )


class _StatsHandler(SubscriptionEventHandler):
    """Process market publications and expose bounded trade-subscription diagnostics."""

    def __init__(self, channel: str, *, dynamic: bool = False):
        self.channel = channel
        self.dynamic = dynamic
        self._first_trade_publication_logged = False
        self._first_trade_publication_warning_logged = False
        self._last_orderbook_diag_at = 0.0
        self._last_orderbook_diag_received_at = None
        self._last_orderbook_diag_fingerprint = None

    def _is_active_trade_channel(self) -> bool:
        if not self.channel.startswith("public:trades-"):
            return False
        exchange_symbol = self.channel.removeprefix("public:trades-")
        with _nobitex_dynamic_symbols_lock:
            return exchange_symbol in _nobitex_dynamic_symbols

    async def on_subscribed(self, ctx) -> None:
        with _nobitex_subscription_lock:
            _nobitex_acknowledged_channels.add(self.channel)
            # Dynamic subscriptions are active by definition. Preserve the
            # established trade log contract even before the next symbol sync.
            if self.channel.startswith("public:trades-") and (
                self.dynamic or self.channel in _active_nobitex_channels()
            ) and self.channel not in _nobitex_logged_active_channels:
                logger.info("[NobitexWS] active trade channel subscribed: %s", self.channel)
                _nobitex_logged_active_channels.add(self.channel)
        _log_active_subscription_acknowledgements()

    async def on_subscribing(self, ctx) -> None:
        if self.dynamic or self.channel in _active_nobitex_channels():
            if self.channel.startswith("public:trades-"):
                logger.info("[NobitexWS] active trade channel subscribing/reconnecting: %s code=%s reason=%s", self.channel, getattr(ctx, "code", None), getattr(ctx, "reason", None))
            else:
                logger.info("[NobitexWS] active channel subscribing/reconnecting: %s code=%s reason=%s", self.channel, getattr(ctx, "code", None), getattr(ctx, "reason", None))

    async def on_error(self, ctx) -> None:
        error_type = type(getattr(ctx, "error", None)).__name__
        if self.channel.startswith("public:trades-"):
            logger.warning("[NobitexWS] trade channel subscription error: %s code=%s error=%s", self.channel, getattr(ctx, "code", None), error_type)
        elif self.channel.startswith("public:orderbook-"):
            logger.warning("[NobitexWS] orderbook channel subscription error: %s code=%s error=%s", self.channel, getattr(ctx, "code", None), error_type)

    async def on_publication(self, ctx: PublicationContext) -> None:
        try:
            data = ctx.pub.data
            is_trade_channel = self.channel.startswith("public:trades-")
            is_orderbook_channel = self.channel.startswith("public:orderbook-")
            exchange_symbol = self.channel.removeprefix("public:trades-") if is_trade_channel else self.channel.removeprefix("public:orderbook-") if is_orderbook_channel else ""
            ticker_std = _nobitex_to_standard(exchange_symbol) if exchange_symbol else None
            with _nobitex_dynamic_symbols_lock:
                symbol_is_active = exchange_symbol in _nobitex_dynamic_symbols
            with _nobitex_cache_lock:
                previous_book_at = _nobitex_book_observed_at.get(ticker_std) if is_orderbook_channel and ticker_std else None
            is_active_trade = is_trade_channel and (self.dynamic or symbol_is_active)
            with _nobitex_cache_lock:
                previous_trade_at = (
                    _nobitex_price_observed_at.get(ticker_std) if is_active_trade and ticker_std else None
                )
            _process_publication(self.channel, data)
            if is_orderbook_channel and symbol_is_active:
                received_mono = time.monotonic()
                fingerprint = (
                    data.get("lastUpdate"),
                    repr(data.get("bids")),
                    repr(data.get("asks")),
                )
                previous_received_mono = self._last_orderbook_diag_received_at
                receipt_interval = (
                    received_mono - previous_received_mono
                    if previous_received_mono is not None else None
                )
                content_changed = fingerprint != self._last_orderbook_diag_fingerprint
                if received_mono - self._last_orderbook_diag_at >= 10.0:
                    raw_last_update = data.get("lastUpdate")
                    exchange_age = None
                    try:
                        exchange_age = time.time() - float(raw_last_update) / 1000.0
                    except (TypeError, ValueError, OverflowError):
                        pass
                    logger.info(
                        "[NobitexWS] orderbook publication diagnostic: channel=%s exchange_age_seconds=%s receipt_interval_seconds=%s content_changed=%s last_update=%s",
                        self.channel,
                        round(exchange_age, 3) if exchange_age is not None else "unknown",
                        round(receipt_interval, 3) if receipt_interval is not None else "first",
                        content_changed,
                        raw_last_update,
                    )
                    self._last_orderbook_diag_at = received_mono
                self._last_orderbook_diag_received_at = received_mono
                self._last_orderbook_diag_fingerprint = fingerprint
            if is_orderbook_channel and symbol_is_active and not self._first_trade_publication_logged:
                with _nobitex_cache_lock:
                    observed_book_at = _nobitex_book_observed_at.get(ticker_std)
                    transport = _nobitex_book_transport_sources.get(ticker_std)
                if observed_book_at is not None and observed_book_at != previous_book_at:
                    age = (datetime.now(timezone.utc) - observed_book_at).total_seconds()
                    logger.info("[NobitexWS] first orderbook publication processed: %s age=%.1fs transport=%s", self.channel, age, transport or "unknown")
                    self._first_trade_publication_logged = True
                elif not self._first_trade_publication_warning_logged:
                    logger.warning("[NobitexWS] first orderbook publication did not update quote cache: %s", self.channel)
                    self._first_trade_publication_warning_logged = True
            if is_active_trade and not self._first_trade_publication_logged:
                with _nobitex_cache_lock:
                    observed_at = _nobitex_price_observed_at.get(ticker_std)
                if observed_at is not None and observed_at != previous_trade_at:
                    age_seconds = (datetime.now(timezone.utc) - observed_at).total_seconds()
                    if -5 <= age_seconds <= 60:
                        logger.info(
                            "[NobitexWS] first trade publication processed: %s age=%.1fs",
                            self.channel, age_seconds,
                        )
                    else:
                        logger.warning(
                            "[NobitexWS] first trade publication has stale exchange time: %s age=%.1fs",
                            self.channel, age_seconds,
                        )
                    self._first_trade_publication_logged = True
                elif not self._first_trade_publication_warning_logged:
                    payload_keys = sorted(data.keys())[:8] if isinstance(data, dict) else []
                    logger.warning(
                        "[NobitexWS] first trade publication did not update quote cache: %s keys=%s",
                        self.channel, payload_keys,
                    )
                    self._first_trade_publication_warning_logged = True
        except Exception as e:
            logger.debug("[NobitexWS] handler error (%s): %r", self.channel, e)


async def _disconnect_nobitex_client(client) -> None:
    """Release a client after a terminal disconnect, error, or shutdown."""
    disconnect = getattr(client, "disconnect", None)
    if callable(disconnect):
        try:
            await disconnect()
        except Exception as exc:
            logger.debug("[NobitexWS] client cleanup failed: %s", type(exc).__name__)


def _static_nobitex_ws_channels(*, include_static_channels: bool = True) -> list[str]:
    if not include_static_channels:
        return []
    return (
        SUBSCRIBE_ORDERBOOK_CHANNELS
        + SUBSCRIBE_TRADES_CHANNELS
        + SUBSCRIBE_STATS_CHANNELS
    )


async def _listen_nobitex(*, include_static_channels: bool = True):
    """Follow the SDK reconnect state; optionally subscribe only active paper symbols."""
    reconnect_delay = 5
    while True:
        client = None
        with _nobitex_subscription_lock:
            _nobitex_acknowledged_channels.clear()
            _nobitex_logged_active_channels.clear()
        try:
            client = Client(
                address=NOBITEX_WS_URL,
                events=_NobitexClientEventHandler(),
            )

            subscriptions = []
            all_channels = _static_nobitex_ws_channels(
                include_static_channels=include_static_channels
            )
            static_channels = set(all_channels)
            subscribed_channels = set(static_channels)
            dynamic_subscriptions = {}
            for channel in all_channels:
                handler = _StatsHandler(channel)
                sub = client.new_subscription(channel, handler)
                subscriptions.append(sub)

            await client.connect()
            # The SDK owns transient reconnects. on_connected logs success; the
            # outer loop only watches for a terminally disconnected state.

            for sub in subscriptions:
                await sub.subscribe()
            logger.info(
                f"[NobitexWS] subscribed to %d static channels",
                len(subscriptions),
            )

            # Reconcile the bounded active paper-position universe. Unsubscribe
            # closed markets so symbol churn cannot exhaust the channel budget.
            while True:
                await asyncio.sleep(2)
                client_state = getattr(client, "state", None)
                state_value = getattr(client_state, "value", client_state)
                if state_value is not None:
                    connected = state_value == "connected"
                    if connected:
                        reconnect_delay = 5
                    terminally_disconnected = state_value == "disconnected"
                else:
                    # Compatibility for lightweight test doubles without SDK state.
                    connected = getattr(client, "connected", True)
                    if connected:
                        reconnect_delay = 5
                    terminally_disconnected = not connected
                if terminally_disconnected:
                    # Only terminal state=disconnected should create a new client.
                    break
                if not connected:
                    # Let Centrifuge finish its own reconnect before changing subscriptions.
                    continue
                desired_channels = _dynamic_nobitex_ws_channels()
                for channel in sorted(desired_channels - subscribed_channels):
                    handler = _StatsHandler(channel, dynamic=True)
                    sub = client.new_subscription(channel, handler)
                    try:
                        await sub.subscribe()
                    except Exception as exc:
                        logger.warning(
                            "[NobitexWS] dynamic subscribe failed for %s: %s",
                            channel, type(exc).__name__,
                        )
                        try:
                            client.remove_subscription(sub)
                        except Exception:
                            pass
                        continue
                    dynamic_subscriptions[channel] = sub
                    subscribed_channels.add(channel)
                    if not channel.startswith("public:trades-"):
                        logger.info("[NobitexWS] dynamically subscribed: %s", channel)
                _log_active_subscription_acknowledgements()
                try:
                    await asyncio.to_thread(refresh_nobitex_orderbooks_rest)
                except Exception as exc:
                    logger.warning("[NobitexWS] REST orderbook refresh task failed: %s", type(exc).__name__)

                for channel in sorted(set(dynamic_subscriptions) - desired_channels):
                    sub = dynamic_subscriptions.pop(channel)
                    await sub.unsubscribe()
                    client.remove_subscription(sub)
                    subscribed_channels.discard(channel)
                    with _nobitex_subscription_lock:
                        _nobitex_acknowledged_channels.discard(channel)
                        _nobitex_logged_active_channels.discard(channel)
                    exchange_symbol = channel.rsplit("-", 1)[-1]
                    if not any(
                        active_channel.endswith(f"-{exchange_symbol}")
                        for active_channel in dynamic_subscriptions
                    ):
                        _clear_nobitex_symbol_cache(exchange_symbol)
                    logger.info("[NobitexWS] dynamically unsubscribed: %s", channel)

            await _disconnect_nobitex_client(client)
            logger.info("[NobitexWS] reconnect scheduled in %ss after terminal disconnect", reconnect_delay)
            await asyncio.sleep(reconnect_delay)
            reconnect_delay = min(reconnect_delay * 2, 60)

        except asyncio.CancelledError:
            if client is not None:
                await _disconnect_nobitex_client(client)
            logger.info("[NobitexWS] listen cancelled")
            return
        except Exception as e:
            if client is not None:
                await _disconnect_nobitex_client(client)
            logger.warning(
                "[NobitexWS] reconnect in %ss after error=%s",
                reconnect_delay, type(e).__name__,
            )
            await asyncio.sleep(reconnect_delay)
            reconnect_delay = min(reconnect_delay * 2, 60)


_background_ws_thread: threading.Thread | None = None
_background_ws_loop: asyncio.AbstractEventLoop | None = None
_background_ws_task: asyncio.Task | None = None
_background_ws_ready = threading.Event()
_background_ws_stop_requested = threading.Event()
_background_ws_lock = threading.Lock()

# Symbols held by active paper positions. The scheduler refreshes this set;
# the WS loop subscribes to their orderbook and trade channels dynamically.
_nobitex_dynamic_symbols: set[str] = set()
_nobitex_dynamic_symbols_lock = threading.Lock()
_MAX_DYNAMIC_WS_SYMBOLS = 200
_dynamic_ws_symbol_cursor = 0


def _nobitex_exchange_symbol(ticker: str) -> Optional[str]:
    value = str(ticker or "").strip().upper().replace("_", "").replace("-", "")
    if value.endswith("USDT") and len(value) > 4:
        return value
    if value.endswith("USD") and len(value) > 3:
        return value[:-3] + "USDT"
    if value.endswith("IRT") and len(value) > 3:
        return value
    return None


def set_nobitex_ws_symbols(tickers) -> int:
    """Set one fair, bounded page of the active paper-position symbol universe.

    When the universe exceeds the channel budget, consecutive refreshes walk
    through sorted pages instead of permanently favoring the first symbols.
    A short final page is kept short; the next refresh wraps to the beginning.
    """
    global _dynamic_ws_symbol_cursor
    normalized = sorted({
        symbol for ticker in (tickers or [])
        if (symbol := _nobitex_exchange_symbol(ticker)) is not None
    })
    with _nobitex_dynamic_symbols_lock:
        if len(normalized) <= _MAX_DYNAMIC_WS_SYMBOLS:
            selected = set(normalized)
            _dynamic_ws_symbol_cursor = 0
        else:
            start = _dynamic_ws_symbol_cursor % len(normalized)
            page = normalized[start:start + _MAX_DYNAMIC_WS_SYMBOLS]
            selected = set(page)
            _dynamic_ws_symbol_cursor = (start + len(page)) % len(normalized)
        _nobitex_dynamic_symbols.clear()
        _nobitex_dynamic_symbols.update(selected)
    return len(selected)


def _dynamic_nobitex_ws_channels() -> set[str]:
    with _nobitex_dynamic_symbols_lock:
        symbols = tuple(_nobitex_dynamic_symbols)
    channels = set()
    for symbol in symbols:
        channels.add(f"public:orderbook-{symbol}")
        channels.add(f"public:trades-{symbol}")
    return channels



def _active_nobitex_exchange_symbols() -> set[str]:
    with _nobitex_dynamic_symbols_lock:
        return set(_nobitex_dynamic_symbols)


def _active_nobitex_channels() -> set[str]:
    return {f"{prefix}{symbol}" for symbol in _active_nobitex_exchange_symbols() for prefix in ("public:orderbook-", "public:trades-")}

def _read_shared_orderbook_snapshot(
    max_age_seconds: float = NOBITEX_SHARED_ORDERBOOK_SNAPSHOT_MAX_AGE_SECONDS,
) -> Optional[dict]:
    """Read cross-process /v3/orderbook/all payload if fresh and valid."""
    path = NOBITEX_SHARED_ORDERBOOK_SNAPSHOT_PATH
    try:
        if not path.is_file():
            return None
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None
        written_at = float(raw.get("written_at_epoch") or 0.0)
        age = time.time() - written_at
        if age < 0 or age > max_age_seconds:
            return None
        payload = raw.get("payload")
        if not isinstance(payload, dict) or payload.get("status") != "ok":
            return None
        return payload
    except Exception:
        return None


def _write_shared_orderbook_snapshot(payload: dict) -> None:
    """Atomically publish /v3/orderbook/all payload for sibling processes."""
    if not isinstance(payload, dict) or payload.get("status") != "ok":
        return
    path = NOBITEX_SHARED_ORDERBOOK_SNAPSHOT_PATH
    tmp_path = path.with_suffix(f".{os.getpid()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        body = json.dumps(
            {"written_at_epoch": time.time(), "payload": payload},
            separators=(",", ":"),
        )
        tmp_path.write_text(body, encoding="utf-8")
        os.replace(tmp_path, path)
    except Exception as exc:
        logger.debug("[NobitexWS] shared snapshot write skipped: %s", type(exc).__name__)
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except Exception:
            pass

    
def refresh_nobitex_orderbooks_rest(symbols=None, *, force: bool = False) -> dict:
    """Bootstrap/recover active books from Nobitex's public v3 bulk endpoint."""
    global _nobitex_rest_refresh_last_attempt
    selected = {str(item).strip().upper().replace("-", "").replace("_", "") for item in (symbols if symbols is not None else _active_nobitex_exchange_symbols()) if item}
    selected = {item for item in selected if _nobitex_to_standard(item)}
    if not selected:
        return {"status": "no_active_symbols", "requested": 0, "updated": 0}
    now = datetime.now(timezone.utc)
    with _nobitex_cache_lock:
        stale = set()
        for symbol in selected:
            ticker = _nobitex_to_standard(symbol)
            observed = _nobitex_book_observed_at.get(ticker)
            timestamp_source = _nobitex_book_timestamp_sources.get(ticker)
            # Already-bootstrapped WS books tolerate 15s quiet periods before bulk /v3/orderbook/all fallback to save bandwidth while preserving instant WS updates and immediate bootstrap for new/missing symbols.
            if (
                timestamp_source != "exchange_last_update"
                or observed is None
                or (now - observed).total_seconds() > NOBITEX_REST_ORDERBOOK_STALE_SECONDS
                or (now - observed).total_seconds() < 0
            ):
                stale.add(symbol)
    if not stale:
        return {"status": "books_fresh", "requested": len(selected), "updated": 0}
    with _nobitex_rest_refresh_lock:
        mono = time.monotonic()
        if not force and mono - _nobitex_rest_refresh_last_attempt < NOBITEX_REST_ORDERBOOK_REFRESH_SECONDS:
            return {"status": "rate_limited", "requested": len(stale), "updated": 0}
        _nobitex_rest_refresh_last_attempt = mono
        payload = _read_shared_orderbook_snapshot() if not force else None
        from_shared = payload is not None
        if payload is None:
            try:
                response = requests.get(NOBITEX_REST_ORDERBOOK_ALL_URL, timeout=NOBITEX_REST_ORDERBOOK_TIMEOUT, headers={"Accept": "application/json", "Accept-Encoding": "gzip, deflate"})
                response.raise_for_status()
                payload = response.json()
            except Exception as exc:
                logger.warning("[NobitexWS] REST orderbook bootstrap failed: %s", type(exc).__name__)
                return {"status": "request_failed", "requested": len(stale), "updated": 0}
            if not isinstance(payload, dict) or payload.get("status") != "ok":
                logger.warning("[NobitexWS] REST orderbook bootstrap returned invalid payload")
                return {"status": "invalid_payload", "requested": len(stale), "updated": 0}
            _write_shared_orderbook_snapshot(payload)
        updated = 0
        for symbol in sorted(stale):
            book = payload.get(symbol)
            if not isinstance(book, dict):
                continue
            before = get_nobitex_price_snapshot(_nobitex_to_standard(symbol))
            _process_publication(f"public:orderbook-{symbol}", book, transport_source="rest_snapshot")
            after = get_nobitex_price_snapshot(_nobitex_to_standard(symbol))
            if isinstance(after, dict) and after.get("book_timestamp_source") == "exchange_last_update" and after.get("book_transport_source") == "rest_snapshot":
                # Receipt timestamps and transport metadata change on every REST
                # response. Count only a changed exchange book, not a new receipt.
                book_fields = ("book_observed_at", "best_bid", "best_ask", "bids", "asks")
                before_book = tuple(before.get(field) for field in book_fields) if isinstance(before, dict) else None
                after_book = tuple(after.get(field) for field in book_fields)
                if after_book != before_book:
                    updated += 1
        logger.info("[NobitexWS] REST orderbook bootstrap complete: requested=%d updated=%d", len(stale), updated)
        return {"status": "ok", "requested": len(stale), "updated": updated}


def _log_active_subscription_acknowledgements() -> None:
    active = _active_nobitex_exchange_symbols()
    with _nobitex_subscription_lock:
        acknowledged = set(_nobitex_acknowledged_channels)
        for symbol in sorted(active):
            for prefix in ("public:orderbook-", "public:trades-"):
                channel = prefix + symbol
                if channel in acknowledged and channel not in _nobitex_logged_active_channels:
                    if prefix == "public:trades-":
                        logger.info("[NobitexWS] active trade channel subscribed: %s", channel)
                    else:
                        logger.info("[NobitexWS] active channel subscription acknowledged: %s", channel)
                    _nobitex_logged_active_channels.add(channel)


def get_nobitex_ws_subscription_status(tickers) -> dict[str, int]:
    symbols = {symbol for ticker in (tickers or []) if (symbol := _nobitex_exchange_symbol(ticker)) is not None}
    with _nobitex_subscription_lock:
        acked = set(_nobitex_acknowledged_channels)
    return {
        "active_symbols": len(symbols),
        "orderbook_acknowledged": sum(1 for symbol in symbols if f"public:orderbook-{symbol}" in acked),
        "trade_acknowledged": sum(1 for symbol in symbols if f"public:trades-{symbol}" in acked),
    }


def get_nobitex_execution_snapshot_diagnostic(ticker: str, *, max_book_age_seconds: float = 5.0, now: datetime | None = None) -> dict:
    """Return a bounded reason when an executable orderbook is unavailable."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        return {"reason": "clock_timezone_missing"}
    snap = get_nobitex_price_snapshot(ticker)
    if not isinstance(snap, dict):
        return {"reason": "book_missing"}
    if snap.get("book_timestamp_source") != "exchange_last_update":
        return {"reason": "exchange_timestamp_missing", "snapshot": snap}
    raw_at = snap.get("book_observed_at")
    if not raw_at:
        return {"reason": "book_timestamp_missing", "snapshot": snap}
    try:
        book_at = datetime.fromisoformat(str(raw_at).replace("Z", "+00:00"))
    except (TypeError, ValueError, OverflowError):
        return {"reason": "book_timestamp_invalid", "snapshot": snap}
    if book_at.tzinfo is None or book_at.utcoffset() is None:
        return {"reason": "book_timestamp_timezone_missing", "snapshot": snap}
    current_utc = current.astimezone(timezone.utc)
    age = (current_utc - book_at.astimezone(timezone.utc)).total_seconds()
    received_age = None
    raw_received_at = snap.get("book_received_at")
    if raw_received_at:
        try:
            received_at = datetime.fromisoformat(str(raw_received_at).replace("Z", "+00:00"))
            if received_at.tzinfo is not None and received_at.utcoffset() is not None:
                received_age = (current_utc - received_at.astimezone(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            received_age = None
    if age < 0:
        return {"reason": "book_timestamp_in_future", "book_age_seconds": age, "book_received_age_seconds": received_age, "snapshot": snap}
    if age > max_book_age_seconds:
        return {"reason": "book_stale", "book_age_seconds": age, "book_received_age_seconds": received_age, "snapshot": snap}
    bids, asks = snap.get("bids"), snap.get("asks")
    if not isinstance(bids, list) or not isinstance(asks, list) or not bids or not asks:
        return {"reason": "book_depth_missing", "book_age_seconds": age, "snapshot": snap}
    try:
        bid, ask = float(snap.get("best_bid")), float(snap.get("best_ask"))
        if not (0 < bid < ask):
            return {"reason": "book_crossed_or_invalid", "book_age_seconds": age, "snapshot": snap}
    except (TypeError, ValueError, OverflowError):
        return {"reason": "best_bid_ask_invalid", "book_age_seconds": age, "snapshot": snap}
    return {"reason": None, "book_age_seconds": age, "book_received_age_seconds": received_age, "snapshot": snap}


def start_nobitex_ws():
    """Start the WebSocket task on the caller's running asyncio loop."""
    task = asyncio.create_task(_listen_nobitex())
    logger.info("[NobitexWS] started on current event loop")
    return task


def start_nobitex_ws_background_thread(*, include_static_channels: bool = True):
    """Start a dedicated event loop for standalone workers without an asyncio loop.

    FastAPI keeps the full public market feed. The Scheduler can opt into a
    dynamic-only feed so it subscribes only to symbols with open paper positions.
    """
    global _background_ws_thread
    with _background_ws_lock:
        if _background_ws_thread is not None and _background_ws_thread.is_alive():
            return _background_ws_thread
        _background_ws_ready.clear()
        _background_ws_stop_requested.clear()

        def _run():
            global _background_ws_loop, _background_ws_task, _background_ws_thread
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            task = loop.create_task(
                _listen_nobitex(include_static_channels=include_static_channels),
                name="nobitex-ws-listener",
            )
            with _background_ws_lock:
                _background_ws_loop = loop
                _background_ws_task = task
                _background_ws_ready.set()
            if _background_ws_stop_requested.is_set():
                task.cancel()
            try:
                try:
                    loop.run_until_complete(task)
                except asyncio.CancelledError:
                    pass
            finally:
                pending = asyncio.all_tasks(loop)
                for pending_task in pending:
                    pending_task.cancel()
                if pending:
                    loop.run_until_complete(
                        asyncio.gather(*pending, return_exceptions=True)
                    )
                loop.close()
                with _background_ws_lock:
                    if _background_ws_loop is loop:
                        _background_ws_loop = None
                        _background_ws_task = None
                    if _background_ws_thread is threading.current_thread():
                        _background_ws_thread = None
                    _background_ws_ready.clear()

        thread = threading.Thread(
            target=_run,
            name="nobitex-ws-scheduler",
            daemon=True,
        )
        _background_ws_thread = thread
        thread.start()
        logger.info("[NobitexWS] started dedicated scheduler thread")
        return thread


def stop_nobitex_ws_background_thread(*, timeout: float = 5.0) -> bool:
    """Cancel and join the standalone Nobitex WS loop during worker shutdown."""
    if not isinstance(timeout, (int, float)) or not 0 < timeout <= 30:
        raise ValueError("invalid_nobitex_ws_shutdown_timeout")
    _background_ws_stop_requested.set()
    with _background_ws_lock:
        thread = _background_ws_thread
    if thread is None:
        return True
    if thread is threading.current_thread():
        return False
    _background_ws_ready.wait(timeout=timeout)
    with _background_ws_lock:
        loop = _background_ws_loop
        task = _background_ws_task
    if loop is not None and loop.is_running() and task is not None and not task.done():
        try:
            loop.call_soon_threadsafe(task.cancel)
        except RuntimeError:
            pass
    thread.join(timeout=timeout)
    if thread.is_alive():
        logger.warning("[NobitexWS] background thread did not stop before timeout")
        return False
    return True


def get_nobitex_price(ticker: str) -> Optional[float]:
    with _nobitex_cache_lock:
        return _nobitex_prices.get(ticker.upper())


def get_nobitex_price_snapshot(ticker: str) -> Optional[dict]:
    """Return last trade plus normalized executable best bid/ask and UTC time."""
    key = ticker.upper()
    with _nobitex_cache_lock:
        price = _nobitex_prices.get(key)
        price_observed_at = _nobitex_price_observed_at.get(key)
        book_observed_at = _nobitex_book_observed_at.get(key)
        book_received_at = _nobitex_book_received_at.get(key)
        observed_at = book_observed_at or price_observed_at
        if observed_at is None:
            return None
        quote = _nobitex_best_quotes.get(key, {})
        timestamp_source = (
            _nobitex_book_timestamp_sources.get(key)
            if book_observed_at is not None
            else _nobitex_price_timestamp_sources.get(key, "received_at")
        )
        price_timestamp_source = _nobitex_price_timestamp_sources.get(key)
        book_timestamp_source = _nobitex_book_timestamp_sources.get(key)
        bids = [dict(level) for level in quote.get("bids", [])] if quote.get("bids") else None
        asks = [dict(level) for level in quote.get("asks", [])] if quote.get("asks") else None
        best_bid = quote.get("best_bid")
        best_ask = quote.get("best_ask")
        mid = quote.get("mid")
        spread_pct = quote.get("spread_pct")
    return {
        "price": price,
        "observed_at": observed_at.isoformat(),
        "timestamp_source": timestamp_source,
        "price_observed_at": price_observed_at.isoformat() if price_observed_at is not None else None,
        "price_timestamp_source": price_timestamp_source,
        "book_observed_at": book_observed_at.isoformat() if book_observed_at is not None else None,
        "book_received_at": book_received_at.isoformat() if book_received_at is not None else None,
        "book_timestamp_source": book_timestamp_source,
        "book_transport_source": _nobitex_book_transport_sources.get(key),
        "best_bid": best_bid,
        "best_ask": best_ask,
        "mid": mid,
        "spread_pct": spread_pct,
        "bids": bids,
        "asks": asks,
    }


def get_nobitex_execution_snapshot(
    ticker: str,
    *,
    max_book_age_seconds: float = 5.0,
    max_trade_age_seconds: float = 5.0,
    now: datetime | None = None,
) -> Optional[dict]:
    """Return a fresh executable book and independent last-trade evidence.

    The book timestamp and trade timestamp are validated independently. This
    helper is process-local and never performs a REST request or invents a
    receive timestamp for an exchange trade.
    """
    if (
        not isinstance(max_book_age_seconds, (int, float))
        or max_book_age_seconds <= 0
        or max_book_age_seconds > 30
        or not isinstance(max_trade_age_seconds, (int, float))
        or max_trade_age_seconds <= 0
        or max_trade_age_seconds > 30
    ):
        return None
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        return None
    current = current.astimezone(timezone.utc)
    snapshot = get_nobitex_price_snapshot(ticker)
    if not isinstance(snapshot, dict):
        return None
    try:
        # Receipt time alone does not prove that an exchange snapshot is current.
        # Nobitex documents lastUpdate as the exchange-side Unix-ms timestamp.
        if snapshot.get("book_timestamp_source") != "exchange_last_update":
            return None
        book_at = datetime.fromisoformat(str(snapshot["book_observed_at"]).replace("Z", "+00:00"))
        if book_at.tzinfo is None or book_at.utcoffset() is None:
            return None
        book_age = (current - book_at.astimezone(timezone.utc)).total_seconds()
        bids, asks = snapshot.get("bids"), snapshot.get("asks")
        best_bid, best_ask = float(snapshot["best_bid"]), float(snapshot["best_ask"])
        if (
            book_age < 0
            or book_age > max_book_age_seconds
            or not isinstance(bids, list)
            or not isinstance(asks, list)
            or not bids
            or not asks
            or not (0 < best_bid < best_ask)
            or float(bids[0]["price"]) != best_bid
            or float(asks[0]["price"]) != best_ask
        ):
            return None
        # Trade evidence is independent from the executable order book.
        # A quiet market may have no recent trade while the book keeps updating.
        # The fresh exchange-timestamped executable book can trigger both TP and
        # SL; a fresh trade is only additional stop evidence, never a prerequisite.
        trade_at_raw = snapshot.get("price_observed_at")
        trade_age = None
        trade_is_fresh = False
        trade_stale_reason = "trade_timestamp_missing"
        if trade_at_raw and snapshot.get("price_timestamp_source") == "exchange_trade_time":
            try:
                trade_at = datetime.fromisoformat(str(trade_at_raw).replace("Z", "+00:00"))
                if trade_at.tzinfo is not None and trade_at.utcoffset() is not None:
                    trade_age = (current - trade_at.astimezone(timezone.utc)).total_seconds()
                    trade_is_fresh = 0 <= trade_age <= max_trade_age_seconds
                    trade_stale_reason = (
                        None if trade_is_fresh
                        else "trade_timestamp_in_future" if trade_age < 0
                        else "trade_too_old"
                    )
                else:
                    trade_stale_reason = "trade_timestamp_timezone_missing"
            except (TypeError, ValueError, OverflowError):
                trade_stale_reason = "trade_timestamp_invalid"
        elif trade_at_raw:
            trade_stale_reason = "trade_timestamp_source_untrusted"
        return {
            **snapshot,
            "book_age_seconds": book_age,
            "trade_age_seconds": trade_age,
            "trade_is_fresh": trade_is_fresh,
            "trade_stale_reason": trade_stale_reason,
        }
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


def get_nobitex_stats(ticker: str) -> Optional[dict]:
    with _nobitex_cache_lock:
        stats = _nobitex_market_stats.get(ticker.upper())
        return dict(stats) if isinstance(stats, dict) else stats
