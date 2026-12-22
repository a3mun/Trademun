
"use client";

import { useEffect, useState } from "react";
import { Activity, Layers } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useAppStore } from "@/store/useAppStore";
import { sourceSupportsPair } from "@/lib/sources";
import { useWebSocket } from "@/lib/hooks/useWebSocket";
import { api } from "@/lib/api";

const OB_SOURCES = new Set(["nobitex", "bitpin", "wallex", "tabdeal"]);

interface OBData {
  ticker?: string;
  source?: string;
  imbalance: number;
  spread_pct: number;
  pressure_fa: string;
  wall?: {
    side: "bid" | "ask";
    price: number;
    ratio: number;
  } | null;
  updated_at?: number;
  receivedAt?: number;
}

export function OrderBookPanel() {
  const { ticker, source } = useAppStore();
  const { orderbook: wsData } = useWebSocket();

  const [data, setData] = useState<OBData | null>(null);
  const [settledKey, setSettledKey] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 5_000);
    return () => window.clearInterval(timer);
  }, []);

  const supported =
    OB_SOURCES.has(source) && sourceSupportsPair(source, ticker);
  const requestKey = `${source}:${ticker}`;
  const loading = supported && settledKey !== requestKey;

  // دریافت اطلاعات API هنگام تغییر نماد یا صرافی
  useEffect(() => {
    let cancelled = false;

    if (!supported) return;

    api
      .get(`/orderbook/${ticker}`, {
        params: { source, depth: 20 },
      })
      .then((res) => {
        if (cancelled) return;

        const imbalance = Number(res.data?.imbalance);
        const spreadPct = Number(res.data?.spread_pct);
        if (
          res.data?.ok &&
          res.data?.ticker === ticker &&
          res.data?.source === source &&
          Number.isFinite(imbalance) &&
          imbalance >= 0 &&
          imbalance <= 1 &&
          Number.isFinite(spreadPct) &&
          spreadPct >= 0
        ) {
          setData((current) => {
            const currentAgeMs = current
              ? typeof current.updated_at === "number"
                ? Date.now() - current.updated_at * 1000
                : current.receivedAt != null
                  ? Date.now() - current.receivedAt
                  : Number.POSITIVE_INFINITY
              : Number.POSITIVE_INFINITY;
            const currentIsFresh =
              currentAgeMs >= -5_000 && currentAgeMs <= 30_000;
            return currentIsFresh
              ? current
              : { ...res.data, imbalance, spread_pct: spreadPct, ticker, source, receivedAt: Date.now() };
          });
        }
      })
      .catch(() => {
        if (!cancelled) setData(null);
      })
      .finally(() => {
        if (!cancelled) setSettledKey(requestKey);
      });

    return () => {
      cancelled = true;
    };
  }, [ticker, source, supported, requestKey]);

  // دریافت داده WebSocket فقط برای منبع پشتیبانی‌شده
  useEffect(() => {
    if (!supported || !wsData) return;

    const nextData = wsData as OBData;

    if (
      nextData.ticker !== ticker ||
      nextData.source !== source ||
      typeof nextData.imbalance !== "number" ||
      typeof nextData.spread_pct !== "number" ||
      !Number.isFinite(nextData.imbalance) ||
      !Number.isFinite(nextData.spread_pct) ||
      nextData.imbalance < 0 ||
      nextData.imbalance > 1 ||
      nextData.spread_pct < 0
    ) {
      return;
    }

    // Synchronize the validated WebSocket order-book snapshot.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setData({ ...nextData, ticker, source, receivedAt: Date.now() });
  }, [wsData, supported, ticker, source]);

  const dataAgeMs = data
    ? typeof data.updated_at === "number"
      ? now - data.updated_at * 1000
      : data.receivedAt != null
        ? now - data.receivedAt
        : Number.POSITIVE_INFINITY
    : Number.POSITIVE_INFINITY;
  const dataMatchesCurrent = data?.ticker === ticker && data?.source === source;
  const dataIsFresh = dataMatchesCurrent && dataAgeMs >= -5_000 && dataAgeMs <= 30_000;

  // حالت بدون داده یا داده قدیمی
  if (!supported || !data || !dataIsFresh) {
    return (
      <Card className="h-[160px] min-h-[160px] flex flex-col overflow-hidden border-white/10 bg-[#051118] shadow-xl">
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-1.5 text-sm text-gray-300">
            <Layers className="h-4 w-4 text-[#d6ad60]" />
            عمق بازار
          </CardTitle>
        </CardHeader>

        <CardContent className="flex-1 flex items-center justify-center pb-3">
          <p className="text-center text-[11px] text-gray-500">
            {!supported
              ? "داده‌ای برای این صرافی موجود نیست"
              : loading
                ? "در حال دریافت اطلاعات بازار..."
                : data
                  ? "اطلاعات عمق بازار به‌روز نیست"
                  : "اطلاعات عمق بازار در دسترس نیست"}
          </p>
        </CardContent>
      </Card>
    );
  }

  // محاسبات فشار خرید و فروش
  const imb = Math.max(0, Math.min(1, data.imbalance));
  const imbPct = Math.round(imb * 100);

  const isBuy = imb > 0.55;
  const isSell = imb < 0.45;

  const label = isBuy
    ? "فشار خرید"
    : isSell
      ? "فشار فروش"
      : "تعادل";

  const valueColor = isBuy
    ? "#4ade80"
    : isSell
      ? "#f87171"
      : "#cbd5e1";

  const barColor = isBuy
    ? "rgba(74, 222, 128, 0.65)"
    : isSell
      ? "rgba(248, 113, 113, 0.65)"
      : "rgba(148, 163, 184, 0.65)";

  const liq =
    data.spread_pct < 0.1
      ? "عالی"
      : data.spread_pct < 0.3
        ? "خوب"
        : data.spread_pct < 0.6
          ? "متوسط"
          : "ضعیف";

  const liqColor =
    liq === "عالی" || liq === "خوب"
      ? "text-emerald-400"
      : liq === "متوسط"
        ? "text-amber-300"
        : "text-rose-400";

  return (
    <Card className="h-[160px] flex flex-col border-white/10 bg-[#051118] shadow-xl">
      <CardHeader className="shrink-0 px-3 pb-0 pt-2">
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-1.5 text-sm text-gray-300">
            <Layers className="h-4 w-4 text-[#d6ad60]" />
            عمق بازار
          </CardTitle>

          <span className="flex items-center gap-1 rounded-md border border-white/[0.08] bg-white/[0.04] px-2 py-1 text-[10px] font-medium text-gray-400">
            <Activity className="h-3 w-3" />
            {label}
          </span>
        </div>
      </CardHeader>

      <CardContent className="flex min-h-0 flex-1 flex-col justify-evenly gap-0.5 px-3 pb-1.5 pt-1">
        {/* فشار خرید و فروش */}
        <div className="flex shrink-0 items-center gap-2">
          <span
            className="num shrink-0 text-xl font-bold leading-none tabular-nums"
            style={{ color: valueColor }}
          >
            {imbPct}%
          </span>

          <div className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-white/[0.06]">
            <div
              className="absolute inset-y-0 right-0 rounded-full transition-all duration-500"
              style={{
                width: `${imbPct}%`,
                background: barColor,
              }}
            />
          </div>
        </div>

        {/* راهنمای نوار */}
        <div className="flex shrink-0 justify-between text-[9px] leading-none text-gray-500">
          <span>فروش</span>
          <span>تعادل</span>
          <span>خرید</span>
        </div>

        {/* اطلاعات تکمیلی */}
        <div className="grid w-full min-w-0 shrink-0 grid-cols-3 gap-0.5 text-[9px]">
          <div className="min-w-0 rounded-md border border-white/[0.07] bg-[#08141d] px-0.5 py-0.5 text-center shadow-[inset_1px_1px_2px_rgba(0,0,0,0.28),inset_-1px_-1px_2px_rgba(255,255,255,0.025)]">
            <p className="mb-0 truncate text-[clamp(7px,1.9vw,8px)] leading-tight text-gray-500">اسپرد</p>
            <p className="num truncate text-[clamp(8px,2.2vw,9px)] font-bold leading-tight text-gray-200 tabular-nums">
              {data.spread_pct.toFixed(3)}%
            </p>
          </div>

          <div className="min-w-0 rounded-md border border-white/[0.06] bg-white/[0.035] px-1 py-0.5 text-center">
            <p className="mb-0 truncate text-[clamp(7px,1.9vw,8px)] leading-tight text-gray-500">نقدینگی</p>
            <p className={`truncate text-[clamp(8px,2.2vw,9px)] font-bold leading-tight ${liqColor}`}>{liq}</p>
          </div>

          <div className="min-w-0 rounded-md border border-white/[0.06] bg-white/[0.035] px-1 py-0.5 text-center">
            <p className="mb-0 truncate text-[clamp(7px,1.9vw,8px)] leading-tight text-gray-500">دیوار سفارش</p>
            <p className="truncate text-[clamp(8px,2.2vw,9px)] font-bold leading-tight text-gray-200">
              {data.wall
                ? data.wall.side === "bid"
                  ? "خرید"
                  : "فروش"
                : "—"}
            </p>
          </div>
        </div>

      </CardContent>
    </Card>
  );
}
