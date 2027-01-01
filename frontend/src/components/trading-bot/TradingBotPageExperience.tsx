"use client";

import { useCallback, useState, type ReactNode } from "react";
import { TradingBotAccessGate } from "@/components/trading-bot/TradingBotAccessGate";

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
          {children}
        </div>
      )}
      <section id="bot-access" dir="rtl" aria-labelledby="bot-access-title" data-access-resolved={accessResolved} className="scroll-mt-24 space-y-3">
        {!accessReady && (
          <div className="text-center">
            <p className="text-[10px] font-bold text-[#d6ad60]">ورود و دسترسی</p>
            <h2 id="bot-access-title" className="mt-1 text-lg font-black text-white">دسترسی به مرکز ربات معامله‌گر</h2>
            <p className="mt-1 text-xs text-slate-500">ربات دو حالت حساب دمو و حساب اصلی دارد؛ معاملات دمو قابل اجرا هستند و حساب اصلی برای مشاهده اطلاعات و آماده‌سازی تنظیمات مستقل در دسترس است، اما اجرای سفارش واقعی غیرفعال است.</p>
          </div>
        )}
        <TradingBotAccessGate onReadyChange={handleAccessChange} />
      </section>
    </>
  );
}
