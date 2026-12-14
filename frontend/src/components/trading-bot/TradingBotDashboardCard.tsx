"use client";

import Link from "next/link";
import { ArrowLeft, Bot } from "lucide-react";

export function TradingBotDashboardCard() {
  return (
    <section className="flex flex-col gap-3 rounded-xl border border-[#d6ad60]/20 bg-[#08151f] p-3 sm:flex-row sm:items-center sm:justify-between" aria-labelledby="dashboard-bot-summary">
      <div className="flex min-w-0 items-center gap-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-[#d6ad60]/20 bg-[#d6ad60]/[0.08] text-[#e2c17e]">
          <Bot className="h-5 w-5" />
        </span>
        <div className="min-w-0">
          <h3 id="dashboard-bot-summary" className="text-sm font-bold text-white">مرکز ربات معامله‌گر</h3>
          <p className="mt-1 text-xs text-slate-400">موجودی، فرصت‌های بازار، موقعیت‌ها و گزارش‌ها را یکجا مدیریت کنید.</p>
        </div>
      </div>
      <Link href="/trading-bot" className="inline-flex min-h-10 shrink-0 items-center justify-center gap-2 rounded-lg bg-[#c6a15b] px-4 text-xs font-bold text-[#101827] transition-colors hover:bg-[#d6ad60] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60]">
        ورود به ربات <ArrowLeft className="h-4 w-4" />
      </Link>
    </section>
  );
}
