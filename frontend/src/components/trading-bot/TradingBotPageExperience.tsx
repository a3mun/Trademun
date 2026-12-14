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
      {!accessReady && children}
      <section id="bot-access" aria-labelledby="bot-access-title" data-access-resolved={accessResolved} className="scroll-mt-24 space-y-3">
        {!accessReady && (
          <div className="text-center">
            <p className="text-[10px] font-bold text-[#d6ad60]">ورود و دسترسی</p>
            <h2 id="bot-access-title" className="mt-1 text-lg font-black text-white">دسترسی به مرکز ربات معامله‌گر</h2>
            <p className="mt-1 text-xs text-slate-500">اگر اشتراک حرفه‌ای ندارید، یک پلن را انتخاب کنید و ربات را به همان سفارش اضافه کنید؛ در غیر این صورت، ربات را جداگانه فعال کنید.</p>
          </div>
        )}
        <TradingBotAccessGate onReadyChange={handleAccessChange} />
      </section>
    </>
  );
}
