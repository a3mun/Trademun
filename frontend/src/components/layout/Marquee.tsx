
"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import { api } from "@/lib/api";
import { formatNumber } from "@/lib/display";

interface PriceItem {
  name: string;
  price: number | null;
  unit: string;
  change?: "up" | "down" | null;
}

const INITIAL_ITEMS: PriceItem[] = [
  { name: "دلار آزاد", price: null, unit: "تومان", change: null },
  { name: "طلای ۱۸ عیار", price: null, unit: "تومان", change: null },
  { name: "سکه امامی", price: null, unit: "تومان", change: null },
  { name: "انس جهانی", price: null, unit: "دلار", change: null },
  { name: "نفت برنت", price: null, unit: "دلار", change: null },
];

const MARKETS = [
  { name: "توکیو", tz: "Asia/Tokyo", open: 0, close: 9, weekend: ["Sat", "Sun"] },
  { name: "لندن", tz: "Europe/London", open: 8, close: 17, weekend: ["Sat", "Sun"] },
  { name: "نیویورک", tz: "America/New_York", open: 13, close: 22, weekend: ["Sat", "Sun"] },
  { name: "بورس", tz: "Asia/Tehran", open: 5.5, close: 9, weekend: ["Thu", "Fri"] },
  { name: "صندوق طلا", tz: "Asia/Tehran", open: 8.5, close: 14.5, weekend: ["Thu", "Fri"] },
];

function useIranTime() {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);

  return now;
}

const TEHRAN_OFFSET_MIN = 3 * 60 + 30;

function convertToTehran(gmtHour: number): string {
  const targetH = Math.floor(gmtHour);
  const targetM = Math.round((gmtHour % 1) * 60);

  let totalMin = targetH * 60 + targetM + TEHRAN_OFFSET_MIN;
  totalMin = ((totalMin % 1440) + 1440) % 1440;

  const tH = Math.floor(totalMin / 60);
  const tM = totalMin % 60;

  return `${String(tH).padStart(2, "0")}:${String(tM).padStart(2, "0")}`;
}

function getMarketSessionStatus(now: Date) {
  const utcH = now.getUTCHours();
  const utcDay = now.getUTCDay();

  if (utcDay === 0 || utcDay === 6) {
    return { label: "📅 آخر هفته", color: "text-gray-500" };
  }

  if (13 <= utcH && utcH < 17) {
    return { label: "🔥 لندن + نیویورک", color: "text-orange-400" };
  }

  if (8 <= utcH && utcH < 9) {
    return { label: "⚡ توکیو + لندن", color: "text-yellow-400" };
  }

  if (0 <= utcH && utcH < 8) {
    return { label: "🌙 بازار آسیا", color: "text-blue-400" };
  }

  return { label: "🕜 زمان عادی بازار", color: "text-gray-400" };
}

function TickerItem({ item }: { item: PriceItem }) {
  const decimals =
    item.name === "نفت برنت" || item.name === "انس جهانی" ? 2 : 0;

  return (
    <div className="flex items-center gap-2.5 px-3 shrink-0" dir="rtl">
      <span className="text-[10px] text-gray-500 font-medium whitespace-nowrap">
        {item.name}
      </span>

      <span
        className={`num text-[12px] font-bold flex items-center gap-1 ${
          item.change === "up"
            ? "text-green-400/90"
            : item.change === "down"
              ? "text-red-400/90"
              : "text-gray-200"
        }`}
      >
        {item.price !== null
          ? formatNumber(item.price, { maxDecimals: decimals })
          : "—"}

        {item.change === "up" && (
          <span className="text-[9px]">▲</span>
        )}

        {item.change === "down" && (
          <span className="text-[9px]">▼</span>
        )}
      </span>

      <span className="shrink-0 text-[8px] leading-none text-gray-500/80">
        {item.unit}
      </span>

      <span className="text-[#d6ad60]/20 px-1 text-[8px]">
        ◆
      </span>
    </div>
  );
}

function PriceTicker({ items }: { items: PriceItem[] }) {
  return (
    <div className="relative w-full overflow-hidden py-1" dir="ltr">
      <div className="pointer-events-none absolute inset-y-0 right-0 w-20 bg-gradient-to-l from-[#051118] to-transparent z-10" />
      <div className="pointer-events-none absolute inset-y-0 left-0 w-20 bg-gradient-to-r from-[#051118] to-transparent z-10" />

      <div className="ticker-track flex w-max flex-nowrap">
        <div className="ticker-group flex shrink-0 flex-nowrap">
          {items.map((item) => (
            <TickerItem key={item.name} item={item} />
          ))}
        </div>

        <div
          className="ticker-group flex shrink-0 flex-nowrap"
          aria-hidden="true"
        >
          {items.map((item) => (
            <TickerItem key={item.name} item={item} />
          ))}
        </div>

        <div
          className="ticker-group flex shrink-0 flex-nowrap"
          aria-hidden="true"
        >
          {items.map((item) => (
            <TickerItem key={item.name} item={item} />
          ))}
        </div>
      </div>

      <style jsx>{`
        .ticker-track {
          animation: ticker-scroll 40s linear infinite;
          will-change: transform;
        }

        .ticker-track:hover {
          animation-play-state: paused;
        }

        @keyframes ticker-scroll {
          from {
            transform: translateX(0);
          }

          to {
            transform: translateX(-33.33%);
          }
        }

        @media (max-width: 767px) {
          .ticker-track {
            animation-duration: 15s;
          }
        }

        @media (prefers-reduced-motion: reduce) {
          .ticker-track {
            animation: none;
          }
        }
      `}</style>
    </div>
  );
}

export function Marquee() {
  const [items, setItems] = useState<PriceItem[]>(INITIAL_ITEMS);
  const now = useIranTime();

  const prevPricesRef = useRef<Record<string, number>>({});
  const lastDirectionRef = useRef<
    Record<string, "up" | "down" | null>
  >({});

  const requestInProgressRef = useRef(false);

  const fetchPrices = useCallback(async () => {
    if (requestInProgressRef.current) return;

    requestInProgressRef.current = true;

    try {
      const res = await api.get("/symbols/iran-prices");
      const payload = res.data as {
        prices?: Record<string, unknown>;
        data?: { prices?: Record<string, unknown> } | Record<string, unknown>;
      };
      const nestedData = payload?.data;
      const p: Record<string, unknown> = (
        payload?.prices ??
        (nestedData && "prices" in nestedData
          ? nestedData.prices
          : nestedData) ??
        {}
      ) as Record<string, unknown>;

      const asPrice = (value: unknown): number | null => {
        if (typeof value === "number") {
          return Number.isFinite(value) && value > 0 ? value : null;
        }
        if (typeof value !== "string") return null;
        const normalized = value
          .replace(/[۰-۹]/g, (digit) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(digit)))
          .replace(/[٠-٩]/g, (digit) => String("٠١٢٣٤٥٦٧٨٩".indexOf(digit)))
          .replace(/[٬،,\s]/g, "");
        const parsed = Number(normalized);
        return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
      };

      const rawList = [
        { name: "دلار آزاد", price: asPrice(p.dollar), unit: "تومان" },
        { name: "طلای ۱۸ عیار", price: asPrice(p.geram18), unit: "تومان" },
        { name: "سکه امامی", price: asPrice(p.sekee), unit: "تومان" },
        { name: "انس جهانی", price: asPrice(p.ons), unit: "دلار" },
        { name: "نفت برنت", price: asPrice(p.brent), unit: "دلار" },
      ];

      setItems((currentItems) =>
        currentItems.map((current) => {
          const incoming = rawList.find(
            (item) => item.name === current.name
          );

          const value = incoming?.price;

          // اگر API برای یک قیمت داده معتبر نفرستاد،
          // مقدار قبلی و رنگ آن حفظ شود.
          if (typeof value !== "number" || !Number.isFinite(value) || value <= 0) {
            return current;
          }

          const previous = prevPricesRef.current[current.name];

          let change = lastDirectionRef.current[current.name] ?? null;

          if (previous !== undefined && value !== previous) {
            change = value > previous ? "up" : "down";
            lastDirectionRef.current[current.name] = change;
          }

          prevPricesRef.current[current.name] = value;

          return {
            ...current,
            price: value,
            change,
          };
        })
      );
    } catch {
      // در خطای موقت API، اطلاعات قبلی پاک نمی‌شوند.
    } finally {
      requestInProgressRef.current = false;
    }
  }, []);

  useEffect(() => {
    let mounted = true;

    const initialTimer = setTimeout(() => {
      if (mounted) fetchPrices();
    }, 1000);

    const intervalId = setInterval(() => {
      if (mounted) fetchPrices();
    }, 60000);

    return () => {
      mounted = false;
      clearTimeout(initialTimer);
      clearInterval(intervalId);
    };
  }, [fetchPrices]);

  const marketStatus = (mk: (typeof MARKETS)[number]) => {
    const utcH = now.getUTCHours();
    const utcM = now.getUTCMinutes();
    const utcTm = utcH * 60 + utcM;

    const localDay = now.toLocaleString("en-US", {
      timeZone: mk.tz,
      weekday: "short",
    });

    const fmtClose = convertToTehran(mk.close);
    const fmtOpen = convertToTehran(mk.open);

    if (mk.weekend.includes(localDay)) {
      return { isOpen: false, isHoliday: true, time: "" };
    }

    const isOpen =
      utcTm >= mk.open * 60 && utcTm < mk.close * 60;

    return {
      isOpen,
      isHoliday: false,
      time: isOpen ? `تا ${fmtClose}` : `از ${fmtOpen}`,
    };
  };

  const sessionStatus = getMarketSessionStatus(now);

  return (
    <div className="w-full overflow-hidden border-b border-white/5 bg-[#051118]/80 backdrop-blur-md shadow-sm">
      <div className="flex flex-wrap items-center justify-center gap-x-2 gap-y-1 px-2 py-1 border-b border-white/5 md:flex-nowrap md:gap-x-7">
        {MARKETS.map((mk) => {
          const st = marketStatus(mk);

          return (
            <div
              key={mk.name}
              className="flex items-center gap-1.5 shrink-0 py-0.5"
            >
              <span className="text-[10px] md:text-[11px] font-medium text-gray-400">
                {mk.name}
              </span>

              {st.isHoliday ? (
                <span className="text-[9px] md:text-[10px] font-bold text-orange-400/80">
                  تعطیل
                </span>
              ) : (
                <span className="relative flex h-1.5 w-1.5">
                  {st.isOpen && (
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-green-400 opacity-75" />
                  )}

                  <span
                    className={`relative inline-flex rounded-full h-1.5 w-1.5 ${
                      st.isOpen ? "bg-green-500" : "bg-slate-600"
                    }`}
                  />
                </span>
              )}

              {st.time && (
                <span
                  className="hidden md:inline num text-[9px] text-gray-500/80"
                  dir="ltr"
                >
                  {st.time}
                </span>
              )}
            </div>
          );
        })}

        <span className="text-white/10 hidden md:inline">|</span>

        <div
          className={`shrink-0 text-[9px] md:text-[10px] font-bold ${sessionStatus.color}`}
        >
          {sessionStatus.label}
        </div>
      </div>

      <PriceTicker items={items} />
    </div>
  );
}
