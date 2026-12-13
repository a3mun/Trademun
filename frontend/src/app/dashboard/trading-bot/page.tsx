import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, Bot, Settings2, Activity, ShieldCheck } from "lucide-react";
import { Header } from "@/components/layout/Header";
import { TradingBotPanel } from "@/components/trading-bot/TradingBotPanel";

export const metadata: Metadata = {
  title: "ربات معامله‌گر | تریدمون",
  robots: { index: false, follow: false },
};

export default function TradingBotPage() {
  return (
    <div data-responsive-scope="dashboard" className="min-h-screen bg-[#030712] text-white" dir="rtl">
      <Header />
      <main className="container mx-auto w-full max-w-7xl space-y-5 px-4 py-5 sm:px-6 sm:py-7 lg:px-8">
        <Link href="/dashboard" className="inline-flex min-h-10 items-center gap-2 rounded-lg px-2 text-xs text-slate-400 transition-colors hover:bg-white/[0.04] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60]">
          <ArrowRight className="h-4 w-4" />
          بازگشت به حساب کاربری
        </Link>
        <header className="rounded-2xl border border-[#d6ad60]/20 bg-[#111a24] p-4 sm:p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3">
              <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border border-[#d6ad60]/25 bg-[#d6ad60]/[0.08] text-[#e2c17e]"><Bot className="h-6 w-6" /></span>
              <div>
                <p className="text-[10px] font-semibold text-[#d6ad60]">TRADEMUN · NOBITEX</p>
                <h1 className="mt-1 text-xl font-black text-white sm:text-2xl">مرکز کنترل ربات معامله‌گر</h1>
                <p className="mt-2 max-w-2xl text-xs leading-6 text-slate-400">پایش فرصت‌ها، مدیریت حساب آزمایشی، تنظیم سرمایه و بررسی سوابق در یک فضای مستقل.</p>
              </div>
            </div>
            <span className="inline-flex w-fit items-center gap-2 rounded-full border border-sky-400/20 bg-sky-400/[0.06] px-3 py-2 text-[10px] font-bold text-sky-200">
              <ShieldCheck className="h-3.5 w-3.5" /> حالت Paper · بدون سفارش واقعی
            </span>
          </div>
          <nav aria-label="دسترسی سریع ربات" className="mt-5 grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
            <a href="#bot-opportunities" className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border border-[#d6ad60]/25 bg-[#d6ad60]/[0.08] px-3 text-xs font-bold text-[#e2c17e] hover:bg-[#d6ad60]/[0.14]"><Activity className="h-3.5 w-3.5" /> عملیات و فرصت‌ها</a>
            <a href="#bot-connect" className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border border-white/10 bg-white/[0.025] px-3 text-xs text-slate-300 hover:bg-white/[0.06]"><Settings2 className="h-3.5 w-3.5" /> اتصال و تنظیمات</a>
            <a href="#bot-risk" className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border border-white/10 bg-white/[0.025] px-3 text-xs text-slate-300 hover:bg-white/[0.06]"><ShieldCheck className="h-3.5 w-3.5" /> مدیریت ریسک</a>
          </nav>
        </header>
        <TradingBotPanel />
      </main>
    </div>
  );
}
