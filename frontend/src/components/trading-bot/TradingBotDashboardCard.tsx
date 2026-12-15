"use client";

import { useEffect, useState } from "react";

import { ArrowLeft, Bot, Layers3 } from "lucide-react";
import { getToken } from "@/lib/auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type PaperSessionSummary = {
  status: "active" | "stopped" | string;
  selected_account_mode: "paper" | "main" | string;
  paper_auto_entry_enabled: boolean;
  open_positions_count: number;
  paper_position_worker_enabled: boolean;
  paper_auto_entry_worker_enabled: boolean;
};

type Props = {
  subscriptionLoaded: boolean;
  subscriptionActive: boolean;
  subscriptionReserved?: boolean;
  subscriptionStatus?: string | null;
  subscriptionEndDate?: string | null;
  onOpen: () => void;
};

export function TradingBotDashboardCard({
  subscriptionLoaded,
  subscriptionActive,
  subscriptionReserved = false,
  subscriptionStatus = null,
  subscriptionEndDate = null,
  onOpen,
}: Props) {
  const [paperSession, setPaperSession] = useState<PaperSessionSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    let requestInFlight = false;
    const token = getToken();

    const load = async () => {
      if (requestInFlight || document.visibilityState !== "visible") return;
      requestInFlight = true;
      if (!token) {
        if (!cancelled) {
          setPaperSession(null);
          setError("برای مشاهده وضعیت ربات وارد حساب شوید.");
          setLoading(false);
        }
        requestInFlight = false;
        return;
      }
      try {
        const response = await fetch(`${API_URL}/trading-bot/paper/session`, {
          headers: { Authorization: `Bearer ${token}` },
          cache: "no-store",
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(payload.detail || "دریافت وضعیت حساب دمو ناموفق بود.");
        if (!cancelled) {
          setPaperSession(payload.session ?? null);
          setError("");
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "دریافت وضعیت ربات ناموفق بود.");
      } finally {
        requestInFlight = false;
        if (!cancelled) setLoading(false);
      }
    };

    void load();
    const refreshWhenVisible = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", refreshWhenVisible);
    const interval = window.setInterval(refreshWhenVisible, 60_000);
    return () => {
      cancelled = true;
      document.removeEventListener("visibilitychange", refreshWhenVisible);
      window.clearInterval(interval);
    };
  }, []);

  const selectedMain = paperSession?.selected_account_mode === "main";
  const executionLabel = loading
    ? "در حال دریافت وضعیت..."
    : error
      ? "وضعیت حساب در دسترس نیست"
      : !paperSession
      ? "حساب دمو ایجاد نشده"
      : selectedMain
        ? "نمای اصلی انتخاب شده · اجرای واقعی قفل است"
        : paperSession.status === "active"
          ? "حساب دمو در حال اجرا"
          : "حساب دمو متوقف است";

  const subscriptionLabel = !subscriptionLoaded
    ? "در حال بررسی..."
    : subscriptionActive
      ? "فعال"
      : subscriptionReserved
        ? "رزروشده"
        : "غیرفعال";

  return (
    <button type="button" onClick={onOpen} aria-label="رفتن به تب ربات معامله‌گر"
      className="group w-full rounded-2xl border border-[#d6ad60]/20 bg-[#08151f] p-4 text-right transition-colors hover:border-[#d6ad60]/40 hover:bg-[#0b1b27] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60] sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/[0.08] text-[#e2c17e]"><Bot className="h-5 w-5" /></span>
          <span className="min-w-0">
            <span className="block text-sm font-bold text-white">ربات معامله‌گر</span>
            <span className="mt-1 block text-xs leading-5 text-slate-400">{executionLabel}</span>
          </span>
        </div>
        <span className="flex shrink-0 items-center gap-3">
          <span className={`rounded-lg border px-2.5 py-1.5 text-[11px] font-bold ${subscriptionActive ? "border-emerald-500/20 bg-emerald-500/10 text-emerald-300" : subscriptionReserved ? "border-amber-400/20 bg-amber-400/10 text-amber-200" : "border-white/10 bg-white/[0.04] text-slate-300"}`}>اشتراک {subscriptionLabel}</span>
          <ArrowLeft className="h-4 w-4 text-slate-500 transition-transform group-hover:-translate-x-1" />
        </span>
      </div>
      <div className="mt-3 flex items-center gap-2 border-t border-white/[0.07] pt-3 text-xs text-slate-400">
        <Layers3 className="h-3.5 w-3.5 text-[#d6ad60]" /><span>موقعیت‌های باز دمو:</span>
        <b className="font-mono tabular-nums text-white" dir="ltr">{loading || error ? "—" : paperSession?.open_positions_count ?? 0}</b>
        <span className="mr-auto text-[10px] text-slate-500">مشاهده جزئیات ربات</span>
      </div>
      {error && <span role="status" className="mt-2 block text-[10px] leading-5 text-amber-200">{error}</span>}
    </button>
  );
}
