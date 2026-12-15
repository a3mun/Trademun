"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Bot, CalendarClock, Link2, ShieldCheck, Layers3 } from "lucide-react";
import { getToken } from "@/lib/auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type Props = {
  subscriptionActive: boolean;
  subscriptionReserved?: boolean;
  subscriptionEndDate?: string | null;
  isAdmin?: boolean;
};

type Summary = {
  connection: "connected" | "disconnected" | "unknown";
  openPositions: number | null;
  currentEquity: string | null;
  realizedPnl: string | null;
  sessionStatus: string | null;
};

function remainingDays(endDate?: string | null) {
  if (!endDate) return null;
  const end = new Date(endDate).getTime();
  if (!Number.isFinite(end)) return null;
  return Math.max(0, Math.ceil((end - Date.now()) / 86_400_000));
}

export function TradingBotOverview({
  subscriptionActive,
  subscriptionReserved = false,
  subscriptionEndDate,
  isAdmin = false,
}: Props) {
  const [summary, setSummary] = useState<Summary>({
    connection: "unknown",
    openPositions: null,
    currentEquity: null,
    realizedPnl: null,
    sessionStatus: null,
  });
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);

  const refresh = useCallback(async () => {
    const token = getToken();
    if (!token) {
      setSummary({ connection: "disconnected", openPositions: null, currentEquity: null, realizedPnl: null, sessionStatus: null });
      setLoading(false);
      return;
    }
    try {
      const headers = { Authorization: `Bearer ${token}` };
      const [connectionResponse, sessionResponse] = await Promise.all([
        fetch(`${API_URL}/trading-bot/connection`, { headers, cache: "no-store" }),
        fetch(`${API_URL}/trading-bot/paper/session`, { headers, cache: "no-store" }),
      ]);
      if (!connectionResponse.ok || !sessionResponse.ok) throw new Error("summary_unavailable");
      const [connectionPayload, sessionPayload] = await Promise.all([
        connectionResponse.json(),
        sessionResponse.json(),
      ]);
      const connection = connectionPayload.connection;
      const session = sessionPayload.session;
      setSummary({
        connection: connection?.connected === true ? "connected" : "disconnected",
        openPositions: typeof session?.open_positions_count === "number" ? session.open_positions_count : 0,
        currentEquity: session?.current_equity != null ? String(session.current_equity) : null,
        realizedPnl: session?.realized_pnl != null ? String(session.realized_pnl) : null,
        sessionStatus: typeof session?.status === "string" ? session.status : null,
      });
      setLoadError(false);
    } catch {
      setLoadError(true);
      setSummary((current) => ({ ...current, connection: "unknown" }));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void refresh();
    }, 60_000);
    const onVisible = () => {
      if (document.visibilityState === "visible") void refresh();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [refresh]);

  const days = remainingDays(subscriptionEndDate);
  const subscriptionLabel = isAdmin
    ? "دسترسی مدیر"
    : subscriptionActive
      ? "فعال"
      : subscriptionReserved
        ? "رزروشده"
        : "غیرفعال";
  const connectionLabel = loading
    ? "در حال بررسی"
    : summary.connection === "connected"
      ? "اطلاعات اتصال ثبت شده"
      : summary.connection === "disconnected"
        ? "متصل نیست"
        : "نامشخص";
  const connectionTone = summary.connection === "connected"
    ? "text-emerald-300"
    : summary.connection === "disconnected"
      ? "text-amber-200"
      : "text-slate-400";
  const formatUsdt = (value: string | null) => {
    if (value === null || !Number.isFinite(Number(value))) return "—";
    return new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(Number(value));
  };
  const pnlTone = summary.realizedPnl === null ? "text-slate-400" : Number(summary.realizedPnl) > 0 ? "text-emerald-300" : Number(summary.realizedPnl) < 0 ? "text-red-300" : "text-white";

  return (
    <section className="mx-auto w-full max-w-4xl rounded-2xl border border-[#d6ad60]/20 bg-[#101923] p-4 text-right shadow-[0_8px_24px_rgba(0,0,0,0.16)] sm:p-6" dir="rtl">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-white/[0.07] pb-4">
        <div className="flex items-center gap-3">
          <span className="flex h-12 w-12 items-center justify-center rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/[0.08] text-[#e2c17e]">
            <Bot className="h-6 w-6" />
          </span>
          <div>
            <h2 className="text-base font-black text-white sm:text-lg">خلاصه ربات معامله‌گر</h2>
            <p className="mt-1 text-xs leading-6 text-slate-400">وضعیت کلی اشتراک، اتصال صرافی و حساب دمو</p>
          </div>
        </div>
        <span className={`rounded-lg border px-3 py-1.5 text-xs font-bold ${subscriptionActive || isAdmin ? "border-emerald-500/20 bg-emerald-500/10 text-emerald-300" : subscriptionReserved ? "border-amber-400/20 bg-amber-400/10 text-amber-200" : "border-white/10 bg-white/[0.04] text-slate-300"}`}>
          اشتراک {subscriptionLabel}
        </span>
      </div>

      <div className="grid grid-cols-1 gap-2.5 py-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="rounded-xl border border-white/[0.07] bg-[#0b1520] p-3">
          <div className="flex items-center gap-2 text-[11px] text-slate-400"><Link2 className="h-4 w-4 text-[#d6ad60]" /> وضعیت اتصال نوبیتکس</div>
          <p className={`mt-2 text-sm font-bold ${connectionTone}`}>{connectionLabel}</p>
          <p className="mt-1 text-[10px] leading-5 text-slate-500">وضعیت ثبت اتصال در تریدمون</p>
        </div>
        <div className="rounded-xl border border-white/[0.07] bg-[#0b1520] p-3">
          <div className="flex items-center gap-2 text-[11px] text-slate-400"><Layers3 className="h-4 w-4 text-[#d6ad60]" /> موقعیت‌های باز دمو</div>
          <p className="mt-2 font-mono text-lg font-black tabular-nums text-white" dir="ltr">{loading || summary.openPositions === null ? "—" : summary.openPositions}</p>
          <p className="mt-1 text-[10px] leading-5 text-slate-500">{summary.sessionStatus === "active" ? "حساب دمو فعال است" : summary.sessionStatus === "stopped" ? "حساب دمو متوقف است" : "وضعیت حساب دمو"}</p>
        </div>
        <div className="rounded-xl border border-white/[0.07] bg-[#0b1520] p-3">
          <div className="flex items-center gap-2 text-[11px] text-slate-400"><ShieldCheck className="h-4 w-4 text-[#d6ad60]" /> ارزش فعلی حساب دمو</div>
          <p className="mt-2 font-mono text-sm font-bold tabular-nums text-white" dir="ltr">{loading ? "—" : formatUsdt(summary.currentEquity)} <span className="text-[10px] text-[#e2c17e]">USDT</span></p>
          <p className="mt-1 text-[10px] leading-5 text-slate-500">بر اساس آخرین وضعیت ثبت‌شده حساب</p>
        </div>
        <div className="rounded-xl border border-white/[0.07] bg-[#0b1520] p-3">
          <div className="flex items-center gap-2 text-[11px] text-slate-400"><Layers3 className="h-4 w-4 text-[#d6ad60]" /> سود/زیان تحقق‌یافته</div>
          <p className={`mt-2 font-mono text-sm font-bold tabular-nums ${pnlTone}`} dir="ltr">{loading ? "—" : formatUsdt(summary.realizedPnl)} <span className="text-[10px] text-[#e2c17e]">USDT</span></p>
          <p className="mt-1 text-[10px] leading-5 text-slate-500">نتیجه موقعیت‌های بسته‌شده دمو</p>
        </div>
        <div className="rounded-xl border border-white/[0.07] bg-[#0b1520] p-3">
          <div className="flex items-center gap-2 text-[11px] text-slate-400"><CalendarClock className="h-4 w-4 text-[#d6ad60]" /> زمان باقی‌مانده اشتراک ربات</div>
          <p className="mt-2 text-sm font-bold text-white">{isAdmin ? "نامحدود" : days === null ? subscriptionReserved ? "رزروشده" : subscriptionActive ? "فعال" : "—" : days > 0 ? `${days} روز` : "پایان‌یافته"}</p>
          <p className="mt-1 text-[10px] leading-5 text-slate-500">{subscriptionEndDate ? `پایان: ${new Date(subscriptionEndDate).toLocaleDateString("fa-IR-u-nu-latn")}` : "بر اساس وضعیت اشتراک ثبت‌شده"}</p>
        </div>
      </div>

      {loadError && <p role="status" className="mb-3 text-[11px] leading-5 text-amber-200">دریافت بخشی از وضعیت ربات موقتاً ممکن نشد؛ برای جزئیات کامل وارد صفحه ربات شوید.</p>}

      <div className="flex flex-col items-stretch justify-between gap-3 border-t border-white/[0.07] pt-4 sm:flex-row sm:items-center">
        <p className="flex items-center gap-2 text-[11px] leading-6 text-slate-400"><ShieldCheck className="h-4 w-4 shrink-0 text-emerald-300" /> معاملات در وضعیت فعلی دمو هستند و سفارش واقعی ثبت نمی‌شود.</p>
        <Link href="/trading-bot" className="inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-[#c6a15b] px-5 text-xs font-black text-[#101827] transition-colors hover:bg-[#d6ad60]">
          ورود به صفحه ربات معامله‌گر <ArrowLeft className="h-4 w-4" />
        </Link>
      </div>
    </section>
  );
}
