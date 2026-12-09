"""منبع واحد نمادهای بازار جهانی و رمزارزهای مشترک با نوبیتکس."""
from __future__ import annotations

import logging
import threading
import time
from typing import Any

from core.contracts import SYMBOLS
from core.nobitex_fetcher import NOBITEX_SYMBOLS

logger = logging.getLogger(__name__)

_BASE_GLOBAL_SYMBOLS = [
    {"ticker": "BTC-USD", "name": "بیت‌کوین / تتر (جهانی)", "source": "forex", "type": "کریپتو", "biquote": "BTCUSDT"},
    {"ticker": "BTCUSD-USD", "name": "بیت‌کوین / دلار آمریکا", "source": "forex", "type": "کریپتو", "biquote": "BTCUSD"},
    {"ticker": "XAU-USD", "name": "انس طلا", "source": "forex", "type": "کالا", "biquote": "XAUUSD"},
    {"ticker": "XAG-USD", "name": "انس نقره", "source": "forex", "type": "کالا", "biquote": "XAGUSD"},
    {"ticker": "UKOIL-USD", "name": "نفت برنت", "source": "forex", "type": "کالا", "biquote": "UKOIL"},
    {"ticker": "USOIL-USD", "name": "نفت WTI", "source": "forex", "type": "کالا", "biquote": "USOIL"},
    {"ticker": "DXY-USD", "name": "شاخص دلار", "source": "forex", "type": "شاخص", "biquote": "DXY"},
    {"ticker": "US500-USD", "name": "S&P 500", "source": "forex", "type": "شاخص", "biquote": "US500"},
    {"ticker": "US30-USD", "name": "داوجونز", "source": "forex", "type": "شاخص", "biquote": "US30"},
    {"ticker": "USTEC-USD", "name": "نزدک ۱۰۰", "source": "forex", "type": "شاخص", "biquote": "USTEC"},
    {"ticker": "EUR-USD", "name": "یورو/دلار", "source": "forex", "type": "فارکس", "biquote": "EURUSD"},
    {"ticker": "DE30-USD", "name": "شاخص دکس آلمان", "source": "forex", "type": "شاخص", "biquote": "DE30"},
]
_FALLBACK_SHARED = {
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT",
    "DOGEUSDT", "ADAUSDT", "AVAXUSDT", "LINKUSDT", "DOTUSDT",
    "BCHUSDT", "LTCUSDT", "TRXUSDT", "SHIBUSDT", "UNIUSDT",
    "SUIUSDT", "ARBUSDT", "PEPEUSDT", "AAVEUSDT", "PAXGUSDT",
    "XAUTUSDT", "ATOMUSDT", "FILUSDT", "APTUSDT", "OPUSDT",
    "INJUSDT", "SEIUSDT", "TIAUSDT", "STXUSDT", "IMXUSDT",
}
_CACHE_LOCK = threading.Lock()
_CACHE_AT = 0.0
_CACHE_SHARED: tuple[str, ...] = ()
_CACHE_TTL_SUCCESS = 6 * 60 * 60
_CACHE_TTL_FAILURE = 10 * 60


def _catalog_symbols(payload: Any) -> set[str]:
    records: Any = payload
    if isinstance(payload, dict):
        records = None
        for key in ("items", "symbols", "data", "results"):
            candidate = payload.get(key)
            if isinstance(candidate, (list, dict)):
                records = candidate
                break
        if records is None:
            records = payload
    if isinstance(records, dict):
        iterable = [({"name": key, **value} if isinstance(value, dict) else key) for key, value in records.items()]
    elif isinstance(records, list):
        iterable = records
    else:
        return set()
    found: set[str] = set()
    for item in iterable:
        if isinstance(item, str):
            symbol = item.strip().upper()
        elif isinstance(item, dict):
            symbol = str(item.get("symbol") or item.get("name") or item.get("ticker") or "").strip().upper()
            item_type = str(item.get("type") or "").strip().lower()
            if item_type and item_type not in {"crypto", "cryptocurrency"}:
                continue
        else:
            continue
        if symbol.endswith("USDT") and symbol[:-4].isalnum():
            found.add(symbol)
    return found


def _get_shared_biquote_symbols() -> tuple[str, ...]:
    global _CACHE_AT, _CACHE_SHARED
    now = time.monotonic()
    with _CACHE_LOCK:
        ttl = _CACHE_TTL_SUCCESS if _CACHE_SHARED else _CACHE_TTL_FAILURE
        if _CACHE_AT and now - _CACHE_AT < ttl:
            return _CACHE_SHARED
        nobitex_pairs = {
            str(pair).upper()
            for pair in NOBITEX_SYMBOLS.values()
            if str(pair).upper().endswith("USDT")
        }
        try:
            import requests
            response = requests.get(
                "https://biquote.io/api/symbols",
                params={"type": "Crypto", "quotedWithinDays": 7},
                headers={"Accept": "application/json", "User-Agent": "Trademun/2.1"},
                timeout=2.5,
            )
            response.raise_for_status()
            shared = _catalog_symbols(response.json()).intersection(nobitex_pairs)
            if not shared:
                raise ValueError("Biquote returned no matching Nobitex USDT pairs")
            _CACHE_SHARED = tuple(sorted(shared, key=lambda value: (value != "BTCUSDT", value)))
        except Exception as exc:
            logger.debug("[GlobalSymbols] Biquote catalog unavailable; using verified fallback: %s", exc)
            _CACHE_SHARED = tuple(sorted(_FALLBACK_SHARED.intersection(nobitex_pairs), key=lambda value: (value != "BTCUSDT", value)))
        _CACHE_AT = now
        return _CACHE_SHARED


def _ticker_map() -> dict[str, str]:
    reverse: dict[str, str] = {}
    shared = set(_get_shared_biquote_symbols())
    for ticker, biquote_symbol in NOBITEX_SYMBOLS.items():
        pair = str(biquote_symbol).upper()
        if pair in shared and str(ticker).upper().endswith("-USD"):
            reverse.setdefault(pair, str(ticker).upper())
    return reverse


def get_global_market_symbols() -> list[dict[str, str]]:
    """فهرست بازار جهانی؛ فقط نمادهای مشترک و قابل نگاشت نمایش داده می‌شوند."""
    items = [{key: value for key, value in item.items() if key != "biquote"} for item in _BASE_GLOBAL_SYMBOLS]
    known = {item["ticker"] for item in items}
    reverse = _ticker_map()
    for pair in _get_shared_biquote_symbols():
        ticker = reverse.get(pair)
        if not ticker or ticker in known or ticker == "BTC-USD":
            continue
        base = ticker[:-4]
        name = SYMBOLS.get(ticker) or f"{base} / تتر"
        items.append({"ticker": ticker, "name": name, "source": "forex", "type": "کریپتو"})
        known.add(ticker)
    return items


def get_global_symbol_map() -> dict[str, str]:
    mapping = {item["ticker"]: item["biquote"] for item in _BASE_GLOBAL_SYMBOLS}
    for pair, ticker in _ticker_map().items():
        mapping[ticker] = pair
    return mapping


def get_global_subscription_symbols() -> list[str]:
    return list(dict.fromkeys(get_global_symbol_map().values()))
