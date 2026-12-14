"use client";

import { useCallback, useState, type ReactNode } from "react";
import { TradingBotAccessGate } from "@/components/trading-bot/TradingBotAccessGate";
import { LockKeyhole } from "lucide-react";

export function TradingBotPageExperience({ children }: { children: ReactNode }) {
  const [accessReady, setAccessReady] = useState(false);
  const [accessResolved, setAccessResolved] = useState(false);
  const handleAccessChange = useCallback((ready: boolean, resolved: boolean) => {
    setAccessReady(ready);
    setAccessResolved(resolved);
  }, []);

  return (
    <>
      {!accessReady && accessResolved && (
        <div className="space-y-4">
          <div role="tablist" aria-label="بخش‌های مرکز ربات" className="grid grid-cols-2 gap-2 rounded-xl border border-white/[0.08] bg-[#0b1620] p-1.5 sm:grid-cols-4">
            <button type="button" role="tab" aria-selected="true" className="min-h-10 rounded-lg bg-[#c6a15b] px-3 text-xs font-bold text-[#111720]">معرفی عمومی</button>
            {["داشبورد ربات", "نسخه دمو", "گزارش عملکرد"].map((label) => (
              <button key={label} type="button" role="tab" aria-selected="false" disabled className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border border-white/[0.06] px-3 text-xs font-semibold text-slate-500 disabled:cursor-not-allowed">
                <LockKeyhole className="h-3.5 w-3.5" />
                {label}
              </button>
            ))}
          </div>
          {children}
        </div>
      )}
      <section id="bot-access" aria-labelledby="bot-access-title" data-access-resolved={accessResolved} className="scroll-mt-24 space-y-3">
        {!accessReady && (
          <div className="text-center">
            <p className="text-[10px] font-bold text-[#d6ad60]">ورود و دسترسی</p>
            <h2 id="bot-access-title" className="mt-1 text-lg font-black text-white">دسترسی به مرکز ربات معامله‌گر</h2>
            <p className="mt-1 text-xs text-slate-500">نسخه دمو برای ارزیابی عملکرد در دسترس است؛ نسخه معاملات اصلی پس از تکمیل آزمون‌های امنیتی و فعال‌سازی رسمی ارائه می‌شود.</p>
          </div>
        )}
        <TradingBotAccessGate onReadyChange={handleAccessChange} />
      </section>
    </>
  );
}
