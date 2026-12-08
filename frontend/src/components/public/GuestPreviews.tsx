"use client";

import Link from "next/link";
import { Lock, LogIn, RadioTower } from "lucide-react";
import { useAppStore } from "@/store/useAppStore";
import { useWebSocket } from "@/lib/hooks/useWebSocket";
import { formatNumber } from "@/lib/display";

const accessMessage = "برای استفاده از این امکان، لطفاً حساب رایگان بسازید یا وارد شوید.";

export function GuestSignalPreview({ isLoggedIn = false }: { isLoggedIn?: boolean }) {
  const { ticker, tickerName, source } = useAppStore();
  const { quote, status } = useWebSocket();
  const currentQuote = quote && quote.ticker === ticker && quote.source === source ? quote : null;

  return (
    <section className="relative z-10 flex min-h-[400px] flex-col rounded-xl border border-white/10 bg-[#051118] shadow-xl">
      <div className="flex items-center justify-between gap-2 p-3 pb-2">
        <div className="flex min-w-0 items-center gap-2">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-white/10 bg-white/[0.04]"><RadioTower className="h-4 w-4 text-[#d6ad60]" /></div>
          <div className="min-w-0"><h2 className="truncate text-sm font-bold text-white">{tickerName || ticker}</h2><p className="mt-0.5 truncate text-[10px] text-slate-500" dir="ltr">{ticker} · {source}</p></div>
        </div>
        <span className="shrink-0 rounded-md border border-white/10 px-2 py-1 text-[9px] text-slate-400">قیمت زنده</span>
      </div>
      <div className="mx-3 rounded-lg border border-white/10 bg-white/[0.025] px-3 py-3">
        <p className="mb-1 text-[10px] text-slate-500">آخرین قیمت بازار</p>
        <div className="num text-center text-2xl font-bold leading-tight text-white" dir="ltr">{currentQuote ? formatNumber(currentQuote.price) : "—"}</div>
        <p className="mt-1 text-center text-[9px] text-slate-500">{currentQuote ? "قیمت لحظه‌ای" : status === "connected" ? "در انتظار قیمت..." : "در حال اتصال به بازار..."}</p>
      </div>
      <div className="mx-3 mt-2 grid grid-cols-2 gap-2">
        <div className="rounded-md border border-white/10 bg-white/[0.02] px-2 py-2 text-center"><p className="text-[9px] text-slate-500">وضعیت سیگنال</p><p className="mt-1 text-xs font-semibold text-slate-500">—</p></div>
        <div className="rounded-md border border-white/10 bg-white/[0.02] px-2 py-2 text-center"><p className="text-[9px] text-slate-500">اطمینان تحلیل</p><p className="mt-1 text-xs font-semibold text-slate-500">—</p></div>
      </div>
      <div className="mx-3 mt-2 flex h-[60px] items-center justify-center rounded-md border border-white/5 bg-white/[0.015]"><Lock className="h-4 w-4 text-slate-600" /></div>
      <div className="mx-3 mt-2 grid min-h-[48px] grid-cols-3 gap-1.5">
        {["حد ضرر", "نسبت ریسک به بازده", "هدف نهایی"].map((label) => <div key={label} className="flex flex-col items-center justify-center rounded-md border border-white/10 bg-white/[0.02] px-1 py-1"><span className="text-[8px] text-slate-500">{label}</span><span className="mt-1 text-[10px] text-slate-600">—</span></div>)}
      </div>
      <div className="mx-3 mt-2 flex flex-1 items-center justify-center rounded-md border border-dashed border-[#d6ad60]/20 bg-[#d6ad60]/[0.025] px-3 py-3 text-center">
        <div><p className="flex items-center justify-center gap-1.5 text-xs font-bold text-slate-200"><Lock className="h-3.5 w-3.5 text-[#d6ad60]" /> تحلیل و سیگنال اختصاصی</p>
          <p className="mt-1 text-[10px] leading-5 text-slate-400">{isLoggedIn ? "اشتراک شما فعال نیست؛ برای ادامه دسترسی، اشتراک را تهیه یا تمدید کنید." : accessMessage}</p>
          <Link href={isLoggedIn ? "/subscription" : "/login"} className="mt-2 inline-flex items-center gap-1.5 rounded-md border border-[#d6ad60]/30 px-3 py-1.5 text-[10px] font-bold text-[#e2c17e] transition-colors hover:bg-[#d6ad60]/10"><LogIn className="h-3.5 w-3.5" /> {isLoggedIn ? "خرید یا تمدید اشتراک" : "ورود / ثبت‌نام"}</Link>
        </div>
      </div>
      <div className="mt-2 flex items-center justify-between border-t border-white/5 px-3 py-1.5 text-[9px] text-slate-600"><span dir="ltr">trademun.ir</span><span>اطلاعات تحلیلی محافظت‌شده</span></div>
    </section>
  );
}

export function GuestTimeframePreview({ isLoggedIn = false }: { isLoggedIn?: boolean }) {
  const rows = ["۱ دقیقه", "۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت", "روزانه"];
  return (
    <section className="flex h-[400px] flex-col rounded-xl border border-white/10 bg-[#051118] p-3 sm:p-4">
      <div className="flex items-center justify-between gap-2"><h3 className="text-sm font-bold text-slate-200">تحلیل بر اساس تایم‌فریم</h3><Lock className="h-3.5 w-3.5 text-[#d6ad60]" /></div>
      <p className="mt-1 text-[9px] text-slate-500">قیمت زنده آزاد است؛ جزئیات تحلیل برای کاربران دارای دسترسی فعال نمایش داده می‌شود.</p>
      <div className="mt-3 space-y-1.5">{rows.map((row) => <div key={row} className="flex h-9 items-center justify-between rounded-md border border-white/5 bg-white/[0.02] px-2.5 text-[10px]"><span className="font-medium text-slate-300">{row}</span><span className="flex items-center gap-1 text-slate-500"><Lock className="h-3 w-3" /> اطلاعات قفل است</span></div>)}</div>
      <div className="mt-auto flex items-center justify-between gap-2 border-t border-white/5 pt-3"><p className="text-[9px] text-slate-500">{isLoggedIn ? "برای استفاده از تحلیل، اشتراک فعال لازم است." : accessMessage}</p><Link href={isLoggedIn ? "/subscription" : "/login"} className="shrink-0 text-[10px] font-bold text-[#e2c17e] underline underline-offset-4">{isLoggedIn ? "تمدید اشتراک" : "ورود / ثبت‌نام"}</Link></div>
    </section>
  );
}

export function LockedFeaturePrompt({ label = "این امکان", isLoggedIn = false }: { label?: string; isLoggedIn?: boolean }) {
  return (
    <div className="flex min-h-[112px] flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-white/10 bg-white/[0.015] p-4 text-center">
      <Lock className="h-4 w-4 text-[#d6ad60]" /><p className="text-xs font-semibold text-slate-200">{label}</p>
      <p className="max-w-md text-[10px] leading-5 text-slate-400">{isLoggedIn ? "اشتراک شما فعال نیست. برای استفاده از این امکان، اشتراک را تهیه یا تمدید کنید." : accessMessage}</p>
      <Link href={isLoggedIn ? "/subscription" : "/login"} className="inline-flex items-center gap-1.5 rounded-md border border-[#d6ad60]/25 px-3 py-1.5 text-[10px] font-bold text-[#e2c17e] transition-colors hover:bg-[#d6ad60]/10"><LogIn className="h-3 w-3" /> {isLoggedIn ? "خرید یا تمدید اشتراک" : "ورود / ثبت‌نام"}</Link>
    </div>
  );
}
