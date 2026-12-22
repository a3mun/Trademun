"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Lock, LogIn } from "lucide-react";
import { CryptoIcon } from "@/components/ui/crypto-icon";
import { SOURCE_BY_KEY } from "@/lib/sources";
import { useAppStore } from "@/store/useAppStore";
import { useWebSocket } from "@/lib/hooks/useWebSocket";
import { formatNumber } from "@/lib/display";

const accessMessage = (label: string) =>
  `برای مشاهده ${label}، لطفاً حساب رایگان بسازید یا وارد شوید.`;

export function GuestSignalPreview({ isLoggedIn = false }: { isLoggedIn?: boolean }) {
  const { ticker, tickerName, source, timeframe, marketType, riskProfile } = useAppStore();
  const { quote } = useWebSocket();
  const currentQuote = quote && quote.ticker === ticker && quote.source === source ? quote : null;
  const [now, setNow] = useState(() => Date.now());
  const [priceFlash, setPriceFlash] = useState<{ key: string; direction: "up" | "down" } | null>(null);
  const previousPriceRef = useRef<{ key: string; price: number } | null>(null);
  const quoteKey = `${source}:${ticker}`;

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 5_000);
    return () => window.clearInterval(timer);
  }, []);

  const quoteAgeMs = typeof currentQuote?.updated_at === "number"
    ? now - currentQuote.updated_at * 1000
    : Number.POSITIVE_INFINITY;
  const quoteIsFresh =
    currentQuote !== null &&
    currentQuote.is_stale !== true &&
    quoteAgeMs >= -5_000 &&
    quoteAgeMs <= 10_000;
  const quoteCanBeDisplayed =
    currentQuote !== null &&
    Number.isFinite(currentQuote.price) &&
    currentQuote.price > 0 &&
    quoteAgeMs >= -5_000 &&
    quoteAgeMs <= 60_000;
  const displayQuotePrice = quoteCanBeDisplayed ? currentQuote.price : null;

  useEffect(() => {
    const nextPrice = quoteIsFresh ? currentQuote?.price : null;
    if (typeof nextPrice !== "number" || !Number.isFinite(nextPrice) || nextPrice <= 0) return;

    const previous = previousPriceRef.current;
    previousPriceRef.current = { key: quoteKey, price: nextPrice };
    if (!previous || previous.key !== quoteKey || previous.price === nextPrice) return;

    setPriceFlash({ key: quoteKey, direction: nextPrice > previous.price ? "up" : "down" });
    const timeout = window.setTimeout(() => setPriceFlash(null), 400);
    return () => window.clearTimeout(timeout);
  }, [currentQuote?.price, quoteIsFresh, quoteKey]);

  return (
    <section className="relative z-10 flex min-h-[360px] flex-col rounded-xl border border-white/10 bg-[#051118] shadow-xl sm:min-h-[400px]">
      <div className="flex shrink-0 items-center justify-between gap-2 px-2 pt-2">
        <div className="flex min-w-0 items-center gap-1.5">
          <CryptoIcon ticker={ticker} size="sm" />
          <p className="min-w-0 line-clamp-2 break-words text-[11px] font-bold leading-tight text-white sm:text-sm">{tickerName || ticker}</p>
        </div>
        <span className="shrink-0 rounded-md border border-white/10 px-2 py-1 text-[9px] text-slate-400">{quoteIsFresh ? "قیمت زنده" : displayQuotePrice ? "آخرین قیمت" : "قیمت ناموجود"}</span>
      </div>

      <div className="mt-0.5 flex shrink-0 flex-wrap items-center gap-1.5 px-2 text-[10px] text-slate-500">
        <span className="num" dir="ltr">{ticker}</span><span>·</span>
        <span dir="ltr">{({ "۱ دقیقه": "1m", "۵ دقیقه": "5m", "۱۵ دقیقه": "15m", "۳۰ دقیقه": "30m", "۱ ساعت": "1h", "روزانه": "1d" } as Record<string, string>)[timeframe] || timeframe}</span><span>·</span>
        <span>{marketType === "futures" ? "فیوچرز" : "اسپات"}</span><span>·</span>
        <span>{riskProfile === "aggressive" ? "جسورانه" : "محتاطانه"}</span><span>·</span>
        <span>{SOURCE_BY_KEY[source]?.label || source}</span>
      </div>

      <div className="flex flex-1 flex-col space-y-1.5 px-2 pb-1 pt-1.5">
        <div className="shrink-0 rounded-lg border border-white/10 bg-white/[0.035] px-2.5 py-2">
          <div className="flex min-w-0 items-center justify-between gap-1.5">
            <div className="w-[54px] min-w-0 shrink-0 sm:w-auto sm:min-w-[58px]">
              <span className="block text-[9px] text-slate-500">{quoteIsFresh ? "قیمت زنده" : displayQuotePrice ? "آخرین قیمت" : "قیمت ناموجود"}</span>
              <span className="mt-1 block text-[9px] text-slate-600">{quoteIsFresh ? "بازار آنلاین" : "به‌روزرسانی موقتاً متوقف است"}</span>
            </div>
            <p className={`num min-w-0 flex-1 text-center text-[clamp(0.9rem,4vw,1.5rem)] font-bold leading-tight tabular-nums transition-colors duration-300 sm:text-2xl ${priceFlash?.key === quoteKey && priceFlash.direction === "up" ? "text-green-500" : priceFlash?.key === quoteKey && priceFlash.direction === "down" ? "text-red-500" : "text-white"}`} dir="ltr">
              {displayQuotePrice ? formatNumber(displayQuotePrice) : "—"}
            </p>
            <div className="w-[62px] min-w-0 shrink-0 text-center sm:w-auto sm:min-w-[66px]">
              <span className="inline-flex items-center gap-1 rounded-md border border-white/10 px-2 py-1 text-[9px] text-slate-500">
                <Lock className="h-2.5 w-2.5" /> قفل‌شده
              </span>
              <span className="mt-1 block text-[9px] text-slate-600">اطمینان —</span>
            </div>
          </div>
        </div>

        <div className="relative flex h-[60px] shrink-0 items-center justify-center overflow-hidden rounded-md border border-white/10 bg-white/[0.025]">
          <div className="absolute inset-x-4 top-1/2 border-t border-dashed border-white/10" />
          <Lock className="relative h-4 w-4 text-slate-500" />
        </div>

        <div className="grid min-h-[48px] shrink-0 grid-cols-3 gap-1.5">
          {["حد ضرر", "R:R", "هدف نهایی"].map((label) => (
            <div key={label} className="flex flex-col items-center justify-center rounded-md border border-white/10 bg-white/[0.02] px-1 py-1">
              <span className="text-[8px] text-slate-500">{label}</span>
              <span className="num mt-1 text-[10px] text-slate-600">—</span>
            </div>
          ))}
        </div>

        <div className="mt-auto flex min-h-[42px] shrink-0 items-center justify-between gap-2 rounded-md border border-dashed border-[#d6ad60]/25 bg-[#d6ad60]/[0.035] px-2.5 py-2">
          <div className="flex min-w-0 items-center gap-1.5">
            <Lock className="h-3.5 w-3.5 shrink-0 text-[#d6ad60]" />
            <p className="truncate text-[10px] text-slate-300">{isLoggedIn ? "برای مشاهده تحلیل، اشتراک فعال لازم است." : accessMessage("تحلیل و سیگنال اختصاصی")}</p>
          </div>
          <Link href={isLoggedIn ? "/subscription" : "/login"} className="shrink-0 text-[10px] font-bold text-[#e2c17e] underline underline-offset-4">
            {isLoggedIn ? "تمدید اشتراک" : "ورود / ثبت‌نام"}
          </Link>
        </div>
      </div>

      <div className="flex shrink-0 items-center justify-between border-t border-white/5 px-3 py-1 text-[9px] text-slate-600">
        <span dir="ltr">trademun.ir</span><span>اطلاعات تحلیلی محافظت‌شده</span>
      </div>
    </section>
  );
}

export function GuestTimeframePreview({ isLoggedIn = false }: { isLoggedIn?: boolean }) {
  const source = useAppStore((state) => state.source);
  const rows =
    source === "tsetmc"
      ? ["روزانه"]
      : ["۱ دقیقه", "۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت", "روزانه"];

  return (
    <section className="flex h-[360px] flex-col rounded-xl border border-white/10 bg-[#051118] p-2.5 sm:h-[400px] sm:p-3">
      <div className="flex shrink-0 items-center justify-between gap-2 pb-2">
        <div>
          <h3 className="text-sm font-bold text-slate-200">تحلیل بر اساس تایم‌فریم</h3>
          <p className="mt-0.5 text-[9px] text-slate-500">وضعیت تحلیل در بازه‌های زمانی مختلف</p>
        </div>
        <Lock className="h-3.5 w-3.5 shrink-0 text-[#d6ad60]" />
      </div>

      <div className="grid shrink-0 grid-cols-[20%_32%_18%_30%] border-b border-white/10 py-1 text-center text-[9px] text-slate-500 sm:text-[10px]">
        <span className="text-right">تایم‌فریم</span><span>سیگنال</span><span>اطمینان</span><span>نمودار</span>
      </div>

      <div className="flex-1">
        {rows.map((row) => (
          <div key={row} className="grid h-9 grid-cols-[20%_32%_18%_30%] items-center border-b border-white/10 text-center sm:h-[42px]">
            <span className="text-right text-[10px] font-medium text-slate-300 sm:text-[11px]">{row}</span>
            <span className="mx-auto flex items-center gap-1 rounded border border-white/10 px-1.5 py-0.5 text-[9px] text-slate-500">
              <Lock className="h-2.5 w-2.5" /> قفل
            </span>
            <span className="num text-[10px] text-slate-600">—</span>
            <span className="mx-auto flex w-12 items-center justify-center sm:w-16">
              <span className="h-px w-full border-t border-dashed border-slate-700" />
            </span>
          </div>
        ))}
      </div>

      <div className="mt-auto flex shrink-0 items-center justify-between gap-2 border-t border-white/5 pt-2">
        <p className="truncate text-[9px] text-slate-500">
          {isLoggedIn ? "برای مشاهده تحلیل، اشتراک فعال لازم است." : accessMessage("تحلیل تایم‌فریم‌ها")}
        </p>
        <Link href={isLoggedIn ? "/subscription" : "/login"} className="shrink-0 text-[10px] font-bold text-[#e2c17e] underline underline-offset-4">
          {isLoggedIn ? "تمدید اشتراک" : "ورود / ثبت‌نام"}
        </Link>
      </div>
    </section>
  );
}

export function LockedFeaturePrompt({ label, isLoggedIn = false }: { label: string; isLoggedIn?: boolean }) {
  return (
    <div className="flex min-h-[112px] flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-white/10 bg-white/[0.015] p-4 text-center">
      <Lock className="h-4 w-4 text-[#d6ad60]" />
      <p className="text-xs font-semibold text-slate-200">{label}</p>
      <p className="max-w-md text-[10px] leading-5 text-slate-400">
        {isLoggedIn
          ? `برای استفاده از ${label}، اشتراک فعال تهیه یا تمدید کنید.`
          : accessMessage(label)}
      </p>
      <Link href={isLoggedIn ? "/subscription" : "/login"} className="inline-flex items-center gap-1.5 rounded-md border border-[#d6ad60]/25 px-3 py-1.5 text-[10px] font-bold text-[#e2c17e] transition-colors hover:bg-[#d6ad60]/10">
        <LogIn className="h-3 w-3" /> {isLoggedIn ? "خرید یا تمدید اشتراک" : "ورود / ثبت‌نام"}
      </Link>
    </div>
  );
}
