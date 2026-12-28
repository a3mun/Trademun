"""
api/routers/symbols.py
Endpointهای نمادها — نسخه ۱۶.۹
============================================================
🔴 تغییرات:
  • افزودن جستجوی فارکس (XAU-USD, XAG-USD, ...)
  • فیلتر GC=F و نمادهای Yahoo
"""

import logging
import time
from urllib.parse import quote

from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool

from api.deps import rate_limit_for
from api.schemas import SymbolItem, SymbolsResponse
from core.contracts import POPULAR_SYMBOLS, SYMBOLS
from core.nobitex_fetcher import NOBITEX_SYMBOLS
from services.data_service import get_iran_prices
from core.forex_symbols import get_global_market_symbols

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/symbols", tags=["Symbols"])


# فهرست بازار جهانی از کاتالوگ مشترک Biquote و نوبیتکس ساخته می‌شود.
def _is_bad_symbol(ticker: str) -> bool:
    if not ticker:
        return True
    return "=" in ticker or ticker.startswith("^")


def _normalize(s: str) -> str:
    return (
        (s or "")
        .strip()
        .replace("\u200c", "")
        .replace("ي", "ی")
        .replace("ك", "ک")
        .replace(" ", "")
        .lower()
    )


# ═══════════════════════════════════════════════════════════
# GET /symbols — همه نمادها
# ═══════════════════════════════════════════════════════════
@router.get("", response_model=SymbolsResponse)
async def list_symbols(request: Request, source: str = ""):
    rate_limit_for(request, "symbols_list", limit=120, window_sec=60)
    items = []

    if source == "nobitex":
        # کاتالوگ واقعی بازار نوبیتکس؛ شامل تمام جفت‌های فعال fetcher، نه فقط نمادهای منتخب UI.
        for ticker, pair in NOBITEX_SYMBOLS.items():
            if _is_bad_symbol(ticker):
                continue
            name = SYMBOLS.get(ticker)
            if not name:
                name = ticker.replace("-IRT", " / تومان").replace("-USD", " / تتر")
            items.append(SymbolItem(ticker=ticker, name=name, source="nobitex"))
        return SymbolsResponse(total=len(items), items=items)

    for ticker, name in SYMBOLS.items():
        if _is_bad_symbol(ticker):
            continue
        if source == "global" and "-IRT" in ticker:
            continue
        src = "nobitex" if ticker in NOBITEX_SYMBOLS else "global"
        items.append(SymbolItem(ticker=ticker, name=name, source=src))

    return SymbolsResponse(total=len(items), items=items)


# ═══════════════════════════════════════════════════════════
# GET /symbols/popular
# ═══════════════════════════════════════════════════════════
@router.get("/popular", response_model=SymbolsResponse)
async def popular_symbols(request: Request):
    rate_limit_for(request, "symbols_popular", limit=120, window_sec=60)
    items = []
    for ticker, name, source in POPULAR_SYMBOLS:
        if _is_bad_symbol(ticker):
            continue
        items.append(
            SymbolItem(
                ticker=ticker,
                name=name,
                source=source,
                emoji=name.split()[0] if name else "",
            )
        )
    return SymbolsResponse(total=len(items), items=items)


# ═══════════════════════════════════════════════════════════
# GET /symbols/search — جستجو (کریپتو + بورس + فارکس)
# ═══════════════════════════════════════════════════════════
@router.get("/search")
async def search_symbols(
    request: Request,
    q: str = "",
    limit: int = Query(default=15, ge=1, le=50),
):
    if not q or len(q.strip()) < 2:
        return {"ok": True, "total": 0, "items": []}

    rate_limit_for(request, "symbols_search", limit=120, window_sec=60)

    try:
        return await run_in_threadpool(_search_sync, q, limit)
    except Exception as e:
        logger.error(f"[Symbols] search crashed: {e!r}", exc_info=True)
        return {"ok": False, "total": 0, "items": []}


_TSETMC_QUERY_CACHE: dict[str, tuple[float, list[tuple[str, str]]]] = {}


def _search_tsetmc_live(query: str) -> list[tuple[str, str]]:
    """جستجوی تکمیلی در API رسمی TSETMC؛ فقط وقتی فهرست محلی نتیجه ندارد."""
    normalized = _normalize(query)
    now = time.monotonic()
    cached = _TSETMC_QUERY_CACHE.get(normalized)
    if cached and now - cached[0] < 600:
        return cached[1]
    results: list[tuple[str, str]] = []
    try:
        import requests
        url = "https://cdn.tsetmc.com/api/Instrument/GetInstrumentSearch/" + quote(query.strip(), safe="")
        response = requests.get(url, headers={"User-Agent": "Mozilla/5.0 Trademun/2.1", "Accept": "application/json"}, timeout=2.5)
        response.raise_for_status()
        payload = response.json()
        instruments = payload.get("instrumentSearch", []) if isinstance(payload, dict) else []
        seen: set[str] = set()
        for instrument in instruments:
            symbol = str(instrument.get("lVal18AFC") or "").strip()
            name = str(instrument.get("lVal30") or symbol).strip()
            if not symbol or symbol in seen or _is_bad_symbol(symbol):
                continue
            try:
                from core.market_lists import _is_valid_stock_symbol
                if not _is_valid_stock_symbol(symbol):
                    continue
            except Exception:
                if symbol.endswith("ح") or symbol[-1:].isdigit():
                    continue
            seen.add(symbol)
            results.append((symbol, name))
    except Exception as exc:
        logger.debug("[Symbols] live TSETMC lookup unavailable: %s", exc)
    if len(_TSETMC_QUERY_CACHE) > 256:
        _TSETMC_QUERY_CACHE.clear()
    _TSETMC_QUERY_CACHE[normalized] = (now, results)
    return results


def _search_sync(q: str, limit: int) -> dict:
    query = _normalize(q)
    results: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def _add(ticker, name, source, item_type=None):
        if _is_bad_symbol(ticker):
            return
        key = (ticker, source)
        if key in seen:
            return
        seen.add(key)
        item = {"ticker": ticker, "name": name, "source": source}
        if item_type:
            item["type"] = item_type
        results.append(item)

    # ═══ ۱. فارکس (لیست ثابت) — اولویت اول ═══
    for it in get_global_market_symbols():
        if len(results) >= limit:
            break
        if query in _normalize(it["name"]) or query in _normalize(it["ticker"]):
            _add(it["ticker"], it["name"], "forex", it.get("type"))

    # ═══ ۲. SYMBOLS ═══
    for ticker, name in SYMBOLS.items():
        if len(results) >= limit:
            break
        if _is_bad_symbol(ticker):
            continue
        if query in _normalize(ticker) or query in _normalize(name):
            src = "nobitex" if ("-USD" in ticker or "-IRT" in ticker) else "global"
            _add(ticker, name, src)

    # ═══ ۳. TSETMC ═══
    if len(results) < limit:
        try:
            from core.market_lists import get_iran_stock_map

            for symbol, name in get_iran_stock_map().items():
                if len(results) >= limit:
                    break
                if query in _normalize(symbol) or query in _normalize(name):
                    _add(symbol, f"{symbol} — {name}", "tsetmc")
        except Exception:
            logger.warning("[Symbols] TSETMC search failed", exc_info=True)

    # ═══ ۳.۵ جستجوی مستقل TSETMC ═══
    has_tsetmc_match = any(item.get("source") == "tsetmc" for item in results)
    is_persian_query = any("\u0600" <= char <= "\u06FF" for char in q)
    known_crypto_query = False
    if not has_tsetmc_match and len(results) < limit:
        try:
            from core.nobitex_fetcher import NOBITEX_SYMBOLS
            known_crypto_query = any(
                query in _normalize(ticker) or query in _normalize(pair)
                for ticker, pair in NOBITEX_SYMBOLS.items()
            )
        except Exception:
            pass
        is_short_ascii_query = q.strip().isascii() and q.strip().isalnum() and len(q.strip()) <= 8
        if is_persian_query or (is_short_ascii_query and not known_crypto_query):
            for symbol, name in _search_tsetmc_live(q):
                if len(results) >= limit:
                    break
                _add(symbol, f"{symbol} — {name}", "tsetmc", "بورس تهران")

    # ═══ ۴. نوبیتکس ═══
    if len(results) < limit:
        try:
            from core.nobitex_fetcher import NOBITEX_SYMBOLS

            for ticker, nb_sym in NOBITEX_SYMBOLS.items():
                if len(results) >= limit:
                    break
                if _is_bad_symbol(ticker):
                    continue
                if query in _normalize(ticker) or query in _normalize(nb_sym):
                    display = ticker.replace("-IRT", "/تومان").replace("-USD", "/USDT")
                    _add(ticker, display, "nobitex")
        except Exception:
            logger.warning("[Symbols] Nobitex search failed", exc_info=True)

    return {"ok": True, "total": len(results), "items": results}


# ═══════════════════════════════════════════════════════════
# GET /symbols/forex — لیست کامل فارکس
# ═══════════════════════════════════════════════════════════
@router.get("/forex")
async def list_forex(request: Request):
    rate_limit_for(request, "symbols_forex", limit=120, window_sec=60)
    items = await run_in_threadpool(get_global_market_symbols)
    return {"ok": True, "total": len(items), "items": items}


# ═══════════════════════════════════════════════════════════
# GET /symbols/iran-stocks
# ═══════════════════════════════════════════════════════════
@router.get("/iran-stocks")
async def iran_stocks(request: Request):
    rate_limit_for(request, "symbols_iran_stocks", limit=120, window_sec=60)
    popular_stocks = [
        {"ticker": "فولاد", "name": "فولاد مبارکه", "source": "tsetmc"},
        {"ticker": "فملی", "name": "ملی صنایع مس", "source": "tsetmc"},
        {"ticker": "شپنا", "name": "پالایش نفت اصفهان", "source": "tsetmc"},
        {"ticker": "شتران", "name": "پالایش نفت تهران", "source": "tsetmc"},
        {"ticker": "شبندر", "name": "پالایش نفت بندرعباس", "source": "tsetmc"},
        {"ticker": "خودرو", "name": "ایران خودرو", "source": "tsetmc"},
        {"ticker": "خساپا", "name": "سایپا", "source": "tsetmc"},
        {"ticker": "وبملت", "name": "بانک ملت", "source": "tsetmc"},
        {"ticker": "وتجارت", "name": "بانک تجارت", "source": "tsetmc"},
        {"ticker": "وبصادر", "name": "بانک صادرات", "source": "tsetmc"},
        {"ticker": "توان", "name": "صندوق اهرمی توان", "source": "tsetmc"},
        {"ticker": "کیان", "name": "صندوق سهامی کیان", "source": "tsetmc"},
        {"ticker": "همراه", "name": "همراه اول", "source": "tsetmc"},
        {"ticker": "اخابر", "name": "مخابرات ایران", "source": "tsetmc"},
        {"ticker": "فارس", "name": "پتروشیمی خلیج فارس", "source": "tsetmc"},
        {"ticker": "نوری", "name": "پتروشیمی نوری", "source": "tsetmc"},
        {"ticker": "شستا", "name": "سرمایه‌گذاری تأمین اجتماعی", "source": "tsetmc"},
        {"ticker": "وغدیر", "name": "سرمایه‌گذاری غدیر", "source": "tsetmc"},
        {"ticker": "کگل", "name": "گل‌گهر", "source": "tsetmc"},
        {"ticker": "ذوب", "name": "ذوب‌آهن اصفهان", "source": "tsetmc"},
        {"ticker": "پارسان", "name": "گسترش نفت و گاز پارسیان", "source": "tsetmc"},
        {"ticker": "طلا", "name": "صندوق کالای پارسیان", "source": "tsetmc"},
        {"ticker": "عیار", "name": "صندوق طلای عیار", "source": "tsetmc"},
        {"ticker": "اهرم", "name": "صندوق اهرمی کاریزما", "source": "tsetmc"},
    ]
    seen = {item["ticker"] for item in popular_stocks}
    try:
        from core.market_lists import get_iran_stock_map, _is_valid_stock_symbol
        for ticker, name in get_iran_stock_map().items():
            if len(popular_stocks) >= 300:
                break
            if ticker in seen or not _is_valid_stock_symbol(ticker):
                continue
            popular_stocks.append({"ticker": ticker, "name": name, "source": "tsetmc"})
            seen.add(ticker)
    except Exception:
        logger.debug("[Symbols] local TSETMC catalog unavailable", exc_info=True)
    return {"ok": True, "total": len(popular_stocks), "items": popular_stocks}


# ═══════════════════════════════════════════════════════════
# GET /symbols/sources
# ═══════════════════════════════════════════════════════════
@router.get("/sources")
async def list_sources(request: Request):
    rate_limit_for(request, "symbols_sources", limit=120, window_sec=60)
    from core.sources import get_all_sources_info

    items = get_all_sources_info()
    return {
        "ok": True,
        "total": len(items),
        "items": items,
        "active_count": sum(1 for i in items if i["active"]),
        "planned_count": sum(1 for i in items if i["planned"]),
    }


# ═══════════════════════════════════════════════════════════
# GET /symbols/iran-prices
# ═══════════════════════════════════════════════════════════
@router.get("/iran-prices")
async def iran_prices(request: Request):
    rate_limit_for(request, "iran_prices", limit=30, window_sec=60)
    return await run_in_threadpool(get_iran_prices)
