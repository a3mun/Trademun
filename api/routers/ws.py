"""
api/routers/ws.py
WebSocket endpoint — /api/ws/live
============================================================
نسخه ۱.۰ · فاز ۷

═══ پروتکل ═══

Client → Server:
    {"type": "subscribe", "ticker": "BTC-USD", "source": "nobitex",
     "market_type": "futures", "risk_profile": "aggressive",
     "timeframe": "۵ دقیقه", "ticker_name": "بیت‌کوین"}
    {"type": "unsubscribe"}
    {"type": "ping"}

Server → Client:
    {"type": "quote", "data": {"price": 4152.0, "change_pct": 0.24, ...}}
    {"type": "orderbook", "data": {...}}
    {"type": "signal", "data": {...}}
    {"type": "subscribed", "data": {...}}
    {"type": "unsubscribed"}
    {"type": "pong"}
    {"type": "error", "message": "..."}

═══ نرخ ارسال ═══

    quote     → هر ۱ ثانیه
    orderbook → هر ۳ ثانیه
    signal    → هر ۳۰ ثانیه (فقط اگه fingerprint تغییر کرد)

═══ مقاومت در برابر خطا ═══

  • کلاینت قطع بشه → producerها خودکار kill می‌شن
  • صرافی جواب نده → skip اون دور
  • JSON نامعتبر → پیام error، ادامه می‌ده
"""

import logging
import asyncio
from collections import defaultdict

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool

from api.deps import ws_access_code
from api.config import settings

from services.ws_manager import ws_manager

logger = logging.getLogger(__name__)
_public_connection_counts: dict[str, int] = defaultdict(int)
_public_connection_lock = asyncio.Lock()
MAX_PUBLIC_CONNECTIONS_PER_IP = 5
router = APIRouter(prefix="/ws", tags=["WebSocket"])


@router.websocket("/live")
async def ws_live(ws: WebSocket):
    """
    اتصال WebSocket زنده.

    ═══ مثال کلاینت (JS) ═══

        const ws = new WebSocket("ws://localhost:8000/api/ws/live");
        ws.onopen = () => {
          ws.send(JSON.stringify({
            type: "subscribe",
            ticker: "BTC-USD",
            source: "nobitex",
            market_type: "futures",
            risk_profile: "aggressive",
            timeframe: "۵ دقیقه",
            ticker_name: "بیت‌کوین"
          }));
        };
        ws.onmessage = (e) => {
          const msg = JSON.parse(e.data);
          // msg.type: quote | orderbook | signal | ...
        };

    ═══ نکات ═══

    • به محض اتصال، هیچ داده‌ای فرستاده نمی‌شه. باید ``subscribe`` بزنی.
    • تغییر نماد → فقط یه ``subscribe`` جدید بفرست، producerها
      خودکار ری‌استارت می‌شن.
    • heartbeat: هر ۳۰ ثانیه ``ping`` بفرست.
    """
    # 🔒 توکن از طریق subprotocol می‌آید: new WebSocket(url, ["bearer", token])
    # (توکن در URL نمی‌ماند تا در لاگ‌ها ثبت نشود). با ENFORCE_AUTH=false فقط
    # subprotocol پذیرفته می‌شود و محدودیتی اعمال نمی‌شود.
    offered = [
        p.strip()
        for p in (ws.headers.get("sec-websocket-protocol") or "").split(",")
        if p.strip()
    ]
    subprotocol = "bearer" if "bearer" in offered else None
    token = next((p for p in offered if p != "bearer"), "")

    public_quotes_only = not bool(token)
    if token:
        code = await run_in_threadpool(ws_access_code, token)
        if code == 4403:
            # توکن معتبر ولی اشتراک غیرفعال: قیمت عمومی مجاز است، داده تحلیل نه.
            public_quotes_only = True
        elif code:
            await ws.accept(subprotocol=subprotocol)
            await ws.close(code=code)  # 4401 = توکن نامعتبر
            return
    elif settings.ENFORCE_AUTH:
        # مهمان فقط به کانال قیمت عمومی دسترسی دارد؛ producer سیگنال و عمق بازار اجرا نمی‌شود.
        public_quotes_only = True

    client_ip = ws.client.host if ws.client else "unknown"
    if public_quotes_only:
        async with _public_connection_lock:
            if _public_connection_counts[client_ip] >= MAX_PUBLIC_CONNECTIONS_PER_IP:
                await ws.close(code=4429)
                return
            _public_connection_counts[client_ip] += 1

    conn = None
    try:
        conn = await ws_manager.connect(
            ws, subprotocol=subprotocol, public_quotes_only=public_quotes_only
        )
        while True:
            raw = await ws.receive_text()
            await ws_manager.handle_message(conn, raw)
    except WebSocketDisconnect:
        if conn:
            logger.debug(f"[WS] کلاینت {conn.id} خودش قطع کرد")
    except Exception as e:
        logger.warning(f"[WS] خطا در {conn.id if conn else 'pending'}: {e!r}")
    finally:
        if conn:
            await ws_manager.disconnect(conn)
        if public_quotes_only:
            async with _public_connection_lock:
                _public_connection_counts[client_ip] = max(
                    0, _public_connection_counts[client_ip] - 1
                )
                if _public_connection_counts[client_ip] == 0:
                    _public_connection_counts.pop(client_ip, None)
