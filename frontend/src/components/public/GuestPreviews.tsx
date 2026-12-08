"use client";

import Link from "next/link";
import { Lock, LogIn, RadioTower } from "lucide-react";
import { useAppStore } from "@/store/useAppStore";
import { useWebSocket } from "@/lib/hooks/useWebSocket";
import { formatNumber } from "@/lib/display";

export function GuestSignalPreview({ isLoggedIn = false }: { isLoggedIn?: boolean }) {
  const { ticker, tickerName, source } = useAppStore();
  const { quote, status } = useWebSocket();
  const currentQuote = quote && quote.ticker === ticker && quote.source === source ? quote : null;

  return (
    <section className="relative overflow-hidden rounded-2xl border border-[#d6ad60]/20 bg-gradient-to-br from-[#071923] via-[#051118] to-[#0b1422] p-5 shadow-xl">
      <div className="pointer-events-none absolute -left-16 -top-20 h-48 w-48 rounded-full bg-cyan-400/10 blur-3xl" />
      <div className="relative flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="mb-2 flex items-center gap-2 text-xs text-cyan-300"><RadioTower className="h-4 w-4" /> قیمت لحظه‌ای بازار</div>
          <h2 className="text-lg font-bold text-white">{tickerName || ticker}</h2>
          <p className="mt-1 text-[11px] text-slate-400" dir="ltr">{ticker} · {source}</p>
        </div>
        <div className="text-left" dir="ltr">
          <div className="text-2xl font-black tabular-nums text-white">{currentQuote ? formatNumber(currentQuote.price) : "—"}</div>
          <div className={`mt-1 text-xs tabular-nums ${(currentQuote?.change_pct || 0) >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
            {currentQuote ? `${currentQuote.change_pct > 0 ? "+" : ""}${currentQuote.change_pct.toFixed(2)}%` : status === "connected" ? "در انتظار قیمت..." : "در حال اتصال به بازار..."}
          </div>
        </div>
      </div>
      <div className="relative mt-5 rounded-xl border border-white/10 bg-black/20 p-4">
        <div className="mb-3 flex items-center gap-2 text-sm font-bold text-slate-200"><Lock className="h-4 w-4 text-[#d6ad60]" /> تحلیل و سیگنال اختصاصی</div>
        <p className="text-xs leading-7 text-slate-400">{isLoggedIn ? "اشتراک شما فعال نیست. برای خرید یا تمدید اشتراک اقدام کنید." : "برای مشاهده سیگنال‌ها، درصد اطمینان، نقاط ورود و خروج و تحلیل تایم‌فریم‌ها وارد حساب کاربری شوید. شروع دسترسی آزمایشی ۳ روزه پس از ثبت‌نام."}</p>
        <Link href={isLoggedIn ? "/subscription" : "/login"} className="mt-3 inline-flex items-center gap-2 rounded-lg bg-gradient-to-l from-[#c89a49] to-[#e2c17e] px-4 py-2 text-xs font-bold text-[#101827] transition hover:brightness-110"><LogIn className="h-4 w-4" /> {isLoggedIn ? "خرید یا تمدید اشتراک" : "ورود و شروع رایگان"}</Link>
      </div>
    </section>
  );
}

export function GuestTimeframePreview({ isLoggedIn = false }: { isLoggedIn?: boolean }) {
  const rows = ["۱ دقیقه", "۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت", "روزانه"];
  return (
    <section className="h-[400px] rounded-xl border border-white/10 bg-[#051118] p-4">
      <h3 className="text-sm font-bold text-slate-200">تحلیل بر اساس تایم‌فریم</h3>
      <p className="mt-1 text-[10px] text-slate-500">نمایش قیمت زنده آزاد است؛ اطلاعات تحلیلی فقط برای کاربران واردشده نمایش داده می‌شود.</p>
      <div className="mt-5 space-y-2">
        {rows.map((row) => <div key={row} className="flex items-center justify-between rounded-lg border border-white/5 bg-white/[0.025] px-3 py-3 text-xs"><span className="text-slate-300">{row}</span><span className="flex items-center gap-1 text-slate-500"><Lock className="h-3 w-3" /> {isLoggedIn ? "اشتراک فعال نیست" : "برای مشاهده تحلیل وارد شوید"}</span></div>)}
      </div>
      <Link href={isLoggedIn ? "/subscription" : "/login"} className="mt-4 inline-flex text-xs font-bold text-[#e2c17e] underline underline-offset-4">{isLoggedIn ? "خرید یا تمدید اشتراک" : "۳ روز دسترسی آزمایشی"}</Link>
    </section>
  );
}

export function LockedFeaturePrompt({ label = "این امکان", isLoggedIn = false }: { label?: string; isLoggedIn?: boolean }) {
  return (
    <div className="flex min-h-[130px] flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-[#d6ad60]/20 bg-[#d6ad60]/[0.025] p-5 text-center">
      <Lock className="h-5 w-5 text-[#d6ad60]" />
      <p className="text-xs font-bold text-slate-200">{label} {isLoggedIn ? "با اشتراک فعال در دسترس است" : "برای کاربران واردشده فعال است"}</p>
      <p className="text-[10px] leading-6 text-slate-500">{isLoggedIn ? "اشتراک شما به پایان رسیده یا فعال نیست. برای خرید یا تمدید اقدام کنید." : "برای مشاهده و استفاده، وارد شوید و ۳ روز رایگان تجربه کنید."}</p>
      <Link href={isLoggedIn ? "/subscription" : "/login"} className="rounded-lg border border-[#d6ad60]/30 px-4 py-2 text-[11px] font-bold text-[#e2c17e] transition hover:bg-[#d6ad60]/10">{isLoggedIn ? "خرید یا تمدید اشتراک" : "ورود به نرم‌افزار"}</Link>
    </div>
  );
}
