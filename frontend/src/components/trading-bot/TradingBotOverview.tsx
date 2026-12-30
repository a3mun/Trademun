"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Bot, CalendarClock, Link2, Layers3, ShieldCheck, Wallet } from "lucide-react";
import { getToken } from "@/lib/auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type Summary = {
  connection: "connected" | "disconnected" | "unknown";
  accountMode: "paper" | "main";
  paperOpenPositions: number | null;
  paperCurrentEquity: string | null;
  paperRealizedPnl: string | null;
  mainOpenPositions: number | null;
  mainTotalAssets: string | null;
  sessionStatus: string | null;
};

type Props = {
  subscriptionActive: boolean;
  subscriptionReserved?: boolean;
  subscriptionEndDate?: string | null;
  isAdmin?: boolean;
};

const emptySummary: Summary = {
  connection: "unknown",
  accountMode: "paper",
  paperOpenPositions: null,
  paperCurrentEquity: null,
  paperRealizedPnl: null,
  mainOpenPositions: null,
  mainTotalAssets: null,
  sessionStatus: null,
};

function remainingDays(endDate?: string | null) {
  if (!endDate) return null;
  const end = new Date(endDate).getTime();
  if (!Number.isFinite(end)) return null;
  return Math.max(0, Math.ceil((end - Date.now()) / 86_400_000));
}

function formatUsdt(value: string | null) {
  if (value === null || !Number.isFinite(Number(value))) return "—";
  return new Intl.NumberFormat("en-US", { minimumFractionDigits: 3, maximumFractionDigits: 3 }).format(Number(value));
}

export function TradingBotOverview({
  subscriptionActive,
  subscriptionReserved = false,
  subscriptionEndDate,
  isAdmin = false,
}: Props) {
  const [summary, setSummary] = useState<Summary>(emptySummary);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [guest, setGuest] = useState(false);
  const [accountRefreshCooldown, setAccountRefreshCooldown] = useState(false);
  const accountRefreshLastAt = useRef(0);
  const accountRefreshTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const refresh = useCallback(async (includeAccountSnapshot = false) => {
    if (includeAccountSnapshot) {
      const now = Date.now();
      if (now - accountRefreshLastAt.current < 30_000) return;
      accountRefreshLastAt.current = now;
      setAccountRefreshCooldown(true);
      if (accountRefreshTimer.current) clearTimeout(accountRefreshTimer.current);
      accountRefreshTimer.current = setTimeout(() => setAccountRefreshCooldown(false), 30_000);
    }
    const token = getToken();
    if (!token) {
      setGuest(true);
      setSummary({ ...emptySummary, connection: "disconnected" });
      setLoading(false);
      return;
    }
    setLoading(true);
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
      const next: Summary = {
        ...emptySummary,
        connection: connection?.connected === true ? "connected" : "disconnected",
        accountMode: session?.selected_account_mode === "main" ? "main" : "paper",
        paperOpenPositions: typeof session?.open_positions_count === "number" ? session.open_positions_count : 0,
        paperCurrentEquity: session?.current_equity != null ? String(session.current_equity) : null,
        paperRealizedPnl: session?.realized_pnl != null ? String(session.realized_pnl) : null,
        sessionStatus: typeof session?.status === "string" ? session.status : null,
      };
      if (includeAccountSnapshot && next.connection === "connected" && next.accountMode === "main") {
        const [walletResponse, positionsResponse] = await Promise.all([
          fetch(`${API_URL}/trading-bot/account/wallets`, { headers, cache: "no-store" }),
          fetch(`${API_URL}/trading-bot/account/positions`, { headers, cache: "no-store" }),
        ]);
        if (walletResponse.ok) {
          const walletPayload = await walletResponse.json();
          const total = walletPayload.wallet_totals_usdt?.total_active_usdt;
          next.mainTotalAssets = total == null ? null : String(total);
        }
        if (positionsResponse.ok) {
          const positionsPayload = await positionsResponse.json();
          const rows = Array.isArray(positionsPayload.positions) ? positionsPayload.positions : [];
          next.mainOpenPositions = rows.filter((item: { status?: string }) =>
            ["active", "open"].includes(String(item.status || "").toLowerCase())
          ).length;
        }
      }
      setSummary(next);
      setLoadError(false);
      setGuest(false);
    } catch {
      setLoadError(true);
      setSummary((current) => ({ ...current, connection: "unknown" }));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => () => {
    if (accountRefreshTimer.current) clearTimeout(accountRefreshTimer.current);
  }, []);

  useEffect(() => {
    // The summary loads lightweight Trademun state automatically. Private exchange
    // snapshots are fetched only after an explicit user refresh.
    void refresh();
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
      ? "متصل"
      : summary.connection === "disconnected"
        ? "متصل نیست"
        : "نامشخص";
  const connectionTone = summary.connection === "connected"
    ? "text-emerald-300"
    : summary.connection === "disconnected"
      ? "text-amber-200"
      : "text-slate-400";
  const metricCard = "min-w-0 rounded-lg border border-[#d6ad60]/10 bg-[#07111f] p-3";
  const metricLabel = "text-[10px] leading-4 text-slate-400";
  const metricValue = "mt-1 max-w-full overflow-x-auto whitespace-nowrap font-mono text-sm font-bold tabular-nums text-white";

  return (
    <section className="mx-auto w-full max-w-4xl rounded-2xl border border-[#d6ad60]/15 bg-[#051118] p-3 text-right shadow-[0_8px_24px_rgba(0,0,0,0.16)] sm:p-4" dir="rtl">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.07] pb-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#d6ad60]/20 bg-[#d6ad60]/[0.08] text-[#e2c17e]">
            <Bot className="h-4 w-4" />
          </span>
          <div className="min-w-0">
            <h2 className="text-sm font-black text-white">خلاصه ربات معامله‌گر</h2>
            <p className="mt-0.5 text-[10px] leading-4 text-slate-400">وضعیت حساب، اتصال و اشتراک</p>
          </div>
        </div>
        <span className={`rounded-md border px-2 py-1 text-[10px] font-bold ${subscriptionActive || isAdmin ? "border-emerald-500/20 bg-emerald-500/10 text-emerald-300" : subscriptionReserved ? "border-amber-400/20 bg-amber-400/10 text-amber-200" : "border-white/10 bg-white/[0.04] text-slate-300"}`}>
          اشتراک {subscriptionLabel}
        </span>
        <button type="button" onClick={() => void refresh(true)} disabled={loading || guest || summary.accountMode !== "main" || accountRefreshCooldown} className="rounded-md border border-[#d6ad60]/25 bg-[#d6ad60]/[0.08] px-2.5 py-1.5 text-[10px] font-semibold text-[#e2c17e] disabled:opacity-40">
          {loading ? "در حال دریافت…" : accountRefreshCooldown ? "۳۰ ثانیه فاصله" : "به‌روزرسانی حساب"}
        </button>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2 text-[10px]">
        <span className="text-slate-400">اتصال نوبیتکس</span>
        <b className={connectionTone}>{guest ? "ورود لازم است" : connectionLabel}</b>
        <span className="mx-1 hidden h-3 w-px bg-white/10 sm:block" />
        <span className="text-slate-400">حساب انتخاب‌شده</span>
        <b className={`rounded-full border px-2 py-0.5 ${summary.accountMode === "main" ? "border-amber-400/25 bg-amber-400/15 text-amber-200" : "border-sky-400/25 bg-sky-400/15 text-sky-200"}`}>{summary.accountMode === "main" ? "اصلی" : "دمو"}</b>
        <span className="mr-auto flex items-center gap-1 text-slate-400"><CalendarClock className="h-3 w-3" />{isAdmin ? "نامحدود" : days === null ? subscriptionReserved ? "رزروشده" : subscriptionActive ? "فعال" : "—" : days > 0 ? `${days} روز باقی‌مانده` : "پایان‌یافته"}</span>
      </div>

      <div className="mt-3 space-y-3">
        <div>
          <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-bold text-slate-200"><Wallet className="h-3.5 w-3.5 text-[#d6ad60]" /> حساب اصلی نوبیتکس</div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            <div className={metricCard}>
              <p className={metricLabel}>ارزش کل دارایی</p>
              <p className={metricValue} dir="ltr">{loading ? "—" : formatUsdt(summary.mainTotalAssets)} <span className="text-[9px] text-[#e2c17e]">USDT</span></p>
            </div>
            <div className={metricCard}>
              <p className={metricLabel}>موقعیت تعهدی باز</p>
              <p className={metricValue} dir="ltr">{loading || summary.mainOpenPositions === null ? "—" : summary.mainOpenPositions}</p>
            </div>
            <div className={`${metricCard} col-span-2 sm:col-span-1`}>
              <p className={metricLabel}>وضعیت اجرا</p>
              <p className="mt-1 truncate text-xs font-bold text-amber-200">فقط‌خواندنی</p>
            </div>
          </div>
        </div>

        <div>
          <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-bold text-slate-200"><Layers3 className="h-3.5 w-3.5 text-[#d6ad60]" /> حساب دمو</div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            <div className={metricCard}>
              <p className={metricLabel}>ارزش فعلی حساب</p>
              <p className={metricValue} dir="ltr">{loading ? "—" : formatUsdt(summary.paperCurrentEquity)} <span className="text-[9px] text-[#e2c17e]">USDT</span></p>
            </div>
            <div className={metricCard}>
              <p className={metricLabel}>سود تحقق‌یافته</p>
              <p className={`mt-1 max-w-full overflow-x-auto whitespace-nowrap font-mono text-sm font-bold tabular-nums ${summary.paperRealizedPnl === null ? "text-slate-400" : Number(summary.paperRealizedPnl) > 0 ? "text-emerald-300" : Number(summary.paperRealizedPnl) < 0 ? "text-red-300" : "text-white"}`} dir="ltr">{loading ? "—" : formatUsdt(summary.paperRealizedPnl)} <span className="text-[9px] text-[#e2c17e]">USDT</span></p>
            </div>
            <div className={`${metricCard} col-span-2 sm:col-span-1`}>
              <p className={metricLabel}>موقعیت باز</p>
              <p className={metricValue} dir="ltr">{loading || summary.paperOpenPositions === null ? "—" : summary.paperOpenPositions}</p>
            </div>
          </div>
        </div>
      </div>

      {loadError && <p role="status" className="mt-2 text-[10px] leading-5 text-amber-200">دریافت بخشی از اطلاعات ممکن نشد؛ اتصال را بررسی کنید یا صفحه ربات را باز کنید.</p>}

      <div className="mt-3 flex flex-col justify-between gap-2 border-t border-white/[0.07] pt-3 sm:flex-row sm:items-center">
        <p className="flex items-center gap-1.5 text-[10px] leading-5 text-slate-400"><ShieldCheck className="h-3.5 w-3.5 shrink-0 text-emerald-300" /> معاملات اصلی هنوز فقط‌خواندنی‌اند؛ سفارش واقعی ارسال نمی‌شود.</p>
        <Link href="/trading-bot" className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-[#d6ad60] px-4 text-[11px] font-black text-[#101827] transition-colors hover:bg-[#d6ad60]">
          ورود به صفحه ربات <ArrowLeft className="h-3.5 w-3.5" />
        </Link>
      </div>
    </section>
  );
}
