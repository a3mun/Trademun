"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Activity, ArrowLeft, Bot, Layers3, RefreshCw, ShieldCheck } from "lucide-react";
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
};

export function TradingBotDashboardCard({
  subscriptionLoaded,
  subscriptionActive,
  subscriptionReserved = false,
  subscriptionStatus = null,
  subscriptionEndDate = null,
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

  const autoEntryLabel = error
    ? "نامشخص"
    : !paperSession
      ? "—"
    : selectedMain
      ? "غیرفعال · حساب اصلی قفل است"
      : paperSession.paper_auto_entry_enabled
        ? paperSession.paper_auto_entry_worker_enabled
          ? "ورود خودکار دمو فعال"
          : "تنظیم کاربر روشن؛ Worker سرور خاموش"
        : "ورود با تأیید شما";

  const positionWorkerLabel = error
    ? "وضعیت نامشخص"
    : !paperSession
      ? "—"
    : paperSession.paper_position_worker_enabled
      ? "مدیریت موقعیت دمو فعال"
      : "مدیریت موقعیت دمو خاموش";

  const subscriptionLabel = !subscriptionLoaded
    ? "در حال بررسی..."
    : subscriptionActive
      ? "فعال"
      : subscriptionReserved
        ? "رزروشده"
        : "غیرفعال";

  return (
    <section className="rounded-2xl border border-[#d6ad60]/20 bg-[#08151f] p-4 sm:p-5" aria-labelledby="dashboard-bot-summary">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex min-w-0 items-center gap-3">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/[0.08] text-[#e2c17e]">
            <Bot className="h-5 w-5" />
          </span>
          <div className="min-w-0">
            <h3 id="dashboard-bot-summary" className="text-sm font-bold text-white">مرکز ربات معامله‌گر</h3>
            <p className="mt-1 text-xs text-slate-400">وضعیت اشتراک، اجرای دمو و موقعیت‌های باز</p>
          </div>
        </div>
        <Link href="/trading-bot" className="inline-flex min-h-10 shrink-0 items-center justify-center gap-2 rounded-lg bg-[#c6a15b] px-4 text-xs font-bold text-[#101827] transition-colors hover:bg-[#d6ad60] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60]">
          ورود به ربات <ArrowLeft className="h-4 w-4" />
        </Link>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
        <div className="rounded-xl border border-white/[0.07] bg-[#0b1822] p-3">
          <p className="text-[10px] text-slate-400">اشتراک ربات</p>
          <p className={`mt-1 text-sm font-bold ${subscriptionActive ? "text-emerald-300" : subscriptionReserved ? "text-amber-200" : "text-slate-200"}`}>{subscriptionLabel}</p>
          {subscriptionEndDate && subscriptionActive && <p className="mt-1 text-[9px] text-slate-500">تا {new Date(subscriptionEndDate).toLocaleDateString("fa-IR-u-nu-latn")}</p>}
        </div>
        <div className="rounded-xl border border-white/[0.07] bg-[#0b1822] p-3">
          <p className="flex items-center gap-1 text-[10px] text-slate-400"><Activity className="h-3 w-3" /> اجرای فعلی</p>
          <p className="mt-1 text-xs font-bold leading-5 text-white">{executionLabel}</p>
        </div>
        <div className="rounded-xl border border-white/[0.07] bg-[#0b1822] p-3">
          <p className="flex items-center gap-1 text-[10px] text-slate-400"><Layers3 className="h-3 w-3" /> موقعیت‌های باز دمو</p>
          <p className="mt-1 font-mono text-lg font-bold tabular-nums text-white" dir="ltr">{loading || error ? "—" : paperSession?.open_positions_count ?? 0}</p>
        </div>
        <div className="rounded-xl border border-white/[0.07] bg-[#0b1822] p-3">
          <p className="flex items-center gap-1 text-[10px] text-slate-400"><ShieldCheck className="h-3 w-3" /> شیوه فعالیت</p>
          <p className="mt-1 text-xs font-bold leading-5 text-white">{autoEntryLabel}</p>
          <p className="mt-1 text-[9px] text-slate-500">{positionWorkerLabel}</p>
        </div>
      </div>

      {error && <p role="status" className="mt-3 rounded-lg border border-amber-400/15 bg-amber-400/[0.04] px-3 py-2 text-[10px] leading-5 text-amber-200">{error}</p>}
      <p className="mt-3 flex items-center gap-1.5 text-[10px] leading-5 text-slate-500">
        <RefreshCw className="h-3 w-3 shrink-0" />
        وضعیت هر ۶۰ ثانیه تازه می‌شود. موقعیت‌های باز فقط در دفتر دمو ثبت می‌شوند؛ هیچ سفارش واقعی به نوبیتکس ارسال نشده است.
      </p>
    </section>
  );
}
