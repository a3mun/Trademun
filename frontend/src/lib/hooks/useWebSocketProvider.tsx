"use client";

import { getToken } from "@/lib/auth";
import { usePathname } from "next/navigation";
import { handleAuthFailure } from "@/lib/api";

/**
 * useWebSocketProvider — اتصال WebSocket مرکزی
 * ============================================================
 * نسخه ۲.۱ · فاز ۱۶.۵
 *
 * 🔴 تغییرات نسخه ۲.۱:
 *   • رفع باگ closure در sendSubscribe (استفاده از useRef)
 *   • استفاده از NEXT_PUBLIC_WS_URL در صورت وجود
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useAppStore } from "@/store/useAppStore";

// ═══ Types ═══
export interface QuoteData {
  ticker: string;
  price: number;
  change_pct: number;
  source: string;
  /** Server delivery time; not a substitute for the exchange trade time. */
  updated_at?: number;
  observed_at?: string | null;
  age_seconds?: number | null;
  is_stale?: boolean;
  price_type?: string | null;
  market_status?: string | null;
}

export interface OrderBookData {
  ok: boolean;
  ticker: string;
  source: string;
  imbalance: number;
  spread_pct: number;
  best_bid?: number | null;
  best_ask?: number | null;
  updated_at?: number;
  pressure_fa: string;
  has_bid_wall: boolean;
  has_ask_wall: boolean;
  wall?: {
    side: string;
    price: number;
    quantity: number;
    ratio: number;
  } | null;
  execution_cost?: {
    fee_pct: number;
    spread_cost_pct: number;
    slippage_pct: number;
    total_pct: number;
  };
}

export type WSStatus =
  | "idle"
  | "connecting"
  | "connected"
  | "reconnecting"
  | "disconnected";

interface WSContextValue {
  quote: QuoteData | null;
  orderbook: OrderBookData | null;
  status: WSStatus;
}

const WSContext = createContext<WSContextValue>({
  quote: null,
  orderbook: null,
  status: "idle",
});

// ═══ Backoff ═══
const BACKOFF_STEPS = [1000, 2000, 4000, 8000, 16000, 30000];
const PING_INTERVAL = 25_000;

// ═══ WS URL ═══
function buildWsUrl(): string {
  // اگر متغیر NEXT_PUBLIC_WS_URL تنظیم شده باشد، از آن استفاده کن
  if (process.env.NEXT_PUBLIC_WS_URL) {
    return process.env.NEXT_PUBLIC_WS_URL;
  }
  // در غیر این صورت از NEXT_PUBLIC_API_URL بساز
  const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
  const wsBase = apiUrl.replace(/^http/, "ws");
  return `${wsBase}/api/ws/live`;
}

// ═══ Provider ═══
export function WebSocketProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const ticker = useAppStore((state) => state.ticker);
  const tickerName = useAppStore((state) => state.tickerName);
  const source = useAppStore((state) => state.source);
  const timeframe = useAppStore((state) => state.timeframe);
  const marketType = useAppStore((state) => state.marketType);
  const riskProfile = useAppStore((state) => state.riskProfile);
  const strategy = useAppStore((state) => state.strategy);
  
  const [quote, setQuote] = useState<QuoteData | null>(null);
  const [orderbook, setOrderbook] = useState<OrderBookData | null>(null);
  const [status, setStatus] = useState<WSStatus>("idle");

  // Central freshness gate: every page consuming this context sees only a recent quote.
  useEffect(() => {
    if (!quote) return;
    const expireIfStale = () => {
      const updatedAt = quote.updated_at;
      const ageMs = typeof updatedAt === "number"
        ? Date.now() - updatedAt * 1000
        : Number.POSITIVE_INFINITY;
      if (
        quote.is_stale === true ||
        !Number.isFinite(ageMs) ||
        ageMs < -5_000 ||
        ageMs > 60_000
      ) {
        setQuote((current) =>
          current?.updated_at === updatedAt ? null : current
        );
      }
    };
    expireIfStale();
    const timer = setInterval(expireIfStale, 1_000);
    return () => clearInterval(timer);
  }, [quote]);

  const wsRef = useRef<WebSocket | null>(null);
  const authTokenRef = useRef<string | null>(null);
  const pingTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const backoffIdxRef = useRef(0);
  const mountedRef = useRef(false);
  const connectRef = useRef<() => void>(() => undefined);

  // ─── ticker فعلی برای فیلتر پیام‌ها ───
  const tickerRef = useRef(ticker);
  const sourceRef = useRef(source);
  useEffect(() => {
    tickerRef.current = ticker;
  }, [ticker]);
  useEffect(() => {
    sourceRef.current = source;
  }, [source]);

  // ─── ارسال subscribe ───
  const sendSubscribe = useCallback(
    (ws: WebSocket) => {
      if (ws.readyState !== WebSocket.OPEN) return;
      ws.send(
        JSON.stringify({
          type: "subscribe",
          ticker,
          source,
          timeframe,
          market_type: marketType,
          risk_profile: riskProfile,
          ticker_name: tickerName,
          strategy, // 🔴 فاز ۱۶.۵ — پاس دادن strategy تا بک‌اند هم‌خوان با TFTable تحلیل کنه
        })
      );
    },
    [ticker, source, timeframe, marketType, riskProfile, tickerName, strategy]
  );
  
  // 🔴 رفع باگ: نگهداری آخرین نسخه از sendSubscribe در یک Ref
  const sendSubscribeRef = useRef(sendSubscribe);
  useEffect(() => {
    sendSubscribeRef.current = sendSubscribe;
  }, [sendSubscribe]);

  // ─── اتصال ───
  const connect = useCallback(() => {
    if (!mountedRef.current) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) return;
    if (wsRef.current?.readyState === WebSocket.CONNECTING) return;

    // مهمان به کانال قیمت عمومی متصل می‌شود؛ بک‌اند برای او فقط quote می‌فرستد.
    const token = getToken();
    authTokenRef.current = token;
    if (!token && pathname !== "/") {
      setStatus("disconnected");
      return;
    }

    setStatus(backoffIdxRef.current === 0 ? "connecting" : "reconnecting");

    const url = buildWsUrl();
    let ws: WebSocket;
    try {
      ws = token
        ? new WebSocket(url, ["bearer", token])
        : new WebSocket(url);
    } catch {
      setStatus("disconnected");
      return;
    }
    wsRef.current = ws;

    ws.onopen = () => {
      if (!mountedRef.current) {
        ws.close();
        return;
      }
      backoffIdxRef.current = 0;
      setStatus("connected");

      // 🔴 استفاده از آخرین نسخه sendSubscribe از Ref
      sendSubscribeRef.current(ws);

      if (pingTimerRef.current) clearInterval(pingTimerRef.current);
      pingTimerRef.current = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "ping" }));
        }
      }, PING_INTERVAL);
    };

    ws.onmessage = (e) => {
      if (!mountedRef.current) return;
      try {
        const msg = JSON.parse(e.data);
        const currentTicker = tickerRef.current;
        const currentSource = sourceRef.current;

        if (msg.type === "quote") {
          if (msg.data?.ticker && msg.data.ticker !== currentTicker) return;
          if (msg.data?.source && msg.data.source !== currentSource) return;
          const updatedAt = Number(msg.data?.updated_at);
          const ageMs = Date.now() - updatedAt * 1000;
          // Ignore stale/invalid deliveries without erasing the last known-good quote.
          // The freshness gate expires it after 60s; consumers must not treat it as live.
          if (
            msg.data?.is_stale === true ||
            typeof msg.data?.price !== "number" ||
            !Number.isFinite(msg.data.price) ||
            msg.data.price <= 0 ||
            !Number.isFinite(updatedAt) ||
            ageMs < -5_000 ||
            ageMs > 10_000
          ) {
            return;
          }
          setQuote(msg.data);
        } else if (msg.type === "orderbook") {
          // The server always tags snapshots with their instrument identity.
          // Missing metadata is not safe to associate with the current selection.
          if (msg.data?.ticker !== currentTicker || msg.data?.source !== currentSource) return;
          const imbalance = msg.data?.imbalance;
          const spreadPct = msg.data?.spread_pct;
          const updatedAt = Number(msg.data?.updated_at);
          const ageMs = Date.now() - updatedAt * 1000;
          if (
            typeof imbalance !== "number" ||
            !Number.isFinite(imbalance) ||
            imbalance < 0 ||
            imbalance > 1 ||
            typeof spreadPct !== "number" ||
            !Number.isFinite(spreadPct) ||
            spreadPct < 0 ||
            !Number.isFinite(updatedAt) ||
            ageMs < -5_000 ||
            ageMs > 15_000
          ) return;
          setOrderbook(msg.data);
        }
        // 🔴 فاز ۱۶.۵ — handler سیگنال حذف شد
        // دلیل: WS signal باعث باگ close/open loop و تناقض با TFTable می‌شد.
        // حالا SignalCard خودش analyze_multi polling می‌کنه (هم‌خوان با TFTable).
      } catch {
        // JSON نامعتبر → نادیده
      }
    };
    
    ws.onclose = (ev) => {
      if (pingTimerRef.current) {
        clearInterval(pingTimerRef.current);
        pingTimerRef.current = null;
      }
      if (!mountedRef.current) return;

      // 🔒 قفل دسترسی: ۴۴۰۱ = ورود لازم · ۴۴۰۳ = اشتراک لازم
      if (ev.code === 4401 || ev.code === 4403) {
        handleAuthFailure(
          ev.code === 4401 ? 401 : 403,
          ev.code === 4403 ? "SUBSCRIPTION_REQUIRED" : ""
        );
        setStatus("disconnected");
        reconnectTimerRef.current = setTimeout(() => {
          if (mountedRef.current) connectRef.current();
        }, 30000);
        return;
      }

      const wasClean =
        ws.readyState === WebSocket.CLOSED && backoffIdxRef.current === 0;

      if (wasClean) {
        reconnectTimerRef.current = setTimeout(() => {
          if (mountedRef.current) connectRef.current();
        }, 100);
      } else {
        const idx = Math.min(backoffIdxRef.current, BACKOFF_STEPS.length - 1);
        const delay = BACKOFF_STEPS[idx];
        backoffIdxRef.current = idx + 1;

        setStatus("reconnecting");
        reconnectTimerRef.current = setTimeout(() => {
          if (mountedRef.current) connectRef.current();
        }, delay);
      }
    };
  }, [pathname]); // reconnect public quote channel only on homepage; auth users keep full channel

  // onclose can schedule reconnect before React replaces the callback.
  // Keep the latest callback in a ref to avoid a forward reference/old closure.
  useEffect(() => {
    connectRef.current = connect;
  }, [connect]);

  // ═══ mount: باز کردن اتصال ═══
  useEffect(() => {
    mountedRef.current = true;
    const initialConnectTimer = window.setTimeout(() => {
      connectRef.current();
    }, 0);

    const handleAuthChanged = () => {
      const nextToken = getToken();
      if (nextToken === authTokenRef.current) return;
      authTokenRef.current = nextToken;
      const current = wsRef.current;
      if (current && current.readyState < WebSocket.CLOSING) {
        current.close(4001, "authentication changed");
      } else if (mountedRef.current) {
        connect();
      }
    };
    const handleStorage = (event: StorageEvent) => {
      if (event.key === "trademun_token" || event.key === null) handleAuthChanged();
    };
    window.addEventListener("trademun-auth-changed", handleAuthChanged);
    window.addEventListener("storage", handleStorage);

    return () => {
      window.removeEventListener("trademun-auth-changed", handleAuthChanged);
      window.removeEventListener("storage", handleStorage);
      mountedRef.current = false;
      window.clearTimeout(initialConnectTimer);
      if (pingTimerRef.current) clearInterval(pingTimerRef.current);
      if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
      if (wsRef.current) {
        try {
          wsRef.current.close();
        } catch {
          // نادیده
        }
        wsRef.current = null;
      }
    };
  }, [connect]);

  // ═══ تغییر تنظیمات: subscribe جدید (بدون پاک کردن quote) ═══
  // 🔴 فاز ۱۶.۹ — quote فقط وقتی پاک می‌شه که ticker یا source عوض شه
  // دلیل: تغییر TF نباید باعث پرش قیمت بشه
  const prevTickerSourceRef = useRef<string>("");
  useEffect(() => {
    const currentKey = `${ticker}:${source}`;
    const changed = prevTickerSourceRef.current !== currentKey;
    prevTickerSourceRef.current = currentKey;

    // Never retain a quote/orderbook from the previous instrument, even while reconnecting.
    if (changed) {
      setQuote(null);
      setOrderbook(null);
    }

    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;

    // ارسال subscribe جدید با نسخه به‌روز از sendSubscribe
    sendSubscribeRef.current(ws);
  }, [sendSubscribe, ticker, source]);
  

  // Analysis polling is owned by the access-gated HomeDashboardClient.
  // Keep this provider focused on live quotes/order-book transport.
  const contextValue = useMemo(
    () => ({ quote, orderbook, status }),
    [quote, orderbook, status]
  );

  return (
    <WSContext.Provider value={contextValue}>
      {children}
    </WSContext.Provider>
  );

}

// ═══ Hook مصرف‌کننده ═══
export function useWebSocket(): WSContextValue {
  return useContext(WSContext);
}