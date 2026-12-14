"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Bot, CheckCircle2, ShieldAlert, ArrowLeft } from "lucide-react";
import { getToken } from "@/lib/auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type BotSummary = {
  connected: boolean | null;
  paperActive: boolean | null;
  scannerEnabled: boolean | null;
  workerEnabled: boolean | null;
  lastScanStatus: string | null;
  lastScanAt: string | null;
  activeExchangePositions: number | null;
  activePaperPositions: number | null;
  loading: boolean;
};

export function TradingBotDashboardCard({
  subscriptionStatus,
  subscriptionStartDate,
  subscriptionEndDate,
  subscriptionActive,
}: {
  subscriptionStatus: string;
  subscriptionStartDate: string | null;
  subscriptionEndDate: string | null;
  subscriptionActive: boolean;
}) {
  const [status, setStatus] = useState<BotSummary>({
    connected: null, paperActive: null, scannerEnabled: null, workerEnabled: null,
    lastScanStatus: null, lastScanAt: null, activeExchangePositions: null,
    activePaperPositions: null, loading: true,
  });

  useEffect(() => {
    let cancelled = false;
    const token = getToken();
    if (!token || !subscriptionActive) {
      setStatus({
        connected: false, paperActive: false, scannerEnabled: false, workerEnabled: false,
        lastScanStatus: null, lastScanAt: null, activeExchangePositions: null,
        activePaperPositions: null, loading: false,
      });
      return () => { cancelled = true; };
    }
    const headers = { Authorization: `Bearer ${token}` };
    Promise.all([
      fetch(`${API_URL}/trading-bot/connection`, { headers, cache: "no-store" }).then(r => r.ok ? r.json() : null).catch(() => null),
      fetch(`${API_URL}/trading-bot/paper/session`, { headers, cache: "no-store" }).then(r => r.ok ? r.json() : null).catch(() => null),
      fetch(`${API_URL}/trading-bot/paper/opportunity-preferences`, { headers, cache: "no-store" }).then(r => r.ok ? r.json() : null).catch(() => null),
      fetch(`${API_URL}/trading-bot/account/positions`, { headers, cache: "no-store" }).then(r => r.ok ? r.json() : null).catch(() => null),
    ]).then(async ([connectionPayload, sessionPayload, preferencesPayload, positionsPayload]) => {
      if (cancelled) return;
      const sessionId = sessionPayload?.session?.id;
      let activePaperPositions: number | null = sessionId ? null : 0;
      if (sessionId) {
        try {
          const response = await fetch(`${API_URL}/trading-bot/paper/positions?session_id=${encodeURIComponent(String(sessionId))}&status_filter=open&limit=100`, { headers, cache: "no-store" });
          const payload = response.ok ? await response.json() : null;
          activePaperPositions = Array.isArray(payload?.positions) ? payload.positions.filter((p: any) => p?.status === "open").length : null;
        } catch { activePaperPositions = null; }
      }
      if (cancelled) return;
      setStatus({
        connected: connectionPayload ? connectionPayload?.connection?.connected === true : null,
        paperActive: sessionPayload ? sessionPayload?.session?.status === "active" : null,
        scannerEnabled: preferencesPayload ? preferencesPayload.background_scan_enabled === true : null,
        workerEnabled: preferencesPayload ? preferencesPayload.background_scan_worker_enabled === true : null,
        lastScanStatus: typeof preferencesPayload?.background_scan_last_scan_status === "string" ? preferencesPayload.background_scan_last_scan_status : null,
        lastScanAt: typeof preferencesPayload?.background_scan_last_scan_at === "string" ? preferencesPayload.background_scan_last_scan_at : null,
        activeExchangePositions: Array.isArray(positionsPayload?.positions) ? positionsPayload.positions.filter((p: any) => ["active", "open"].includes(String(p?.status || "").trim().toLowerCase())).length : null,
        activePaperPositions,
        loading: false,
      });
    });
    return () => { cancelled = true; };
  }, [subscriptionActive]);

  const scanTime = status.lastScanAt ? Date.parse(status.lastScanAt) : Number.NaN;
  const scanFresh = Number.isFinite(scanTime) && Date.now() >= scanTime && Date.now() - scanTime <= 20 * 60 * 1000;
  const botLabel = subscriptionStatus === "رزرو شده"
    ? "تمدید ربات ثبت شده است؛ دسترسی جدید از " + (subscriptionStartDate ? new Date(subscriptionStartDate).toLocaleDateString("fa-IR") : "تاریخ شروع ثبت‌شده") + " فعال می‌شود."
    : subscriptionStatus === "منقضی شده" ? "اشتراک ربات به پایان رسیده است؛ برای استفاده دوباره آن را تمدید کنید."
    : !subscriptionActive ? "دسترسی نسخه دمو هنوز فعال نشده است؛ وضعیت و شرایط فعال‌سازی را بررسی کنید."
    : status.loading ? "در حال دریافت وضعیت ربات"
    : status.connected === null ? "وضعیت اتصال در دسترس نیست"
    : !status.connected ? "حساب نوبیتکس متصل نیست"
    : status.paperActive === null ? "وضعیت حساب آزمایشی دریافت نشد"
    : !status.paperActive ? "نوبیتکس متصل؛ حساب آزمایشی هنوز ساخته نشده"
    : status.scannerEnabled !== true ? "حساب آزمایشی فعال؛ پایش دوره‌ای خاموش است"
    : status.workerEnabled !== true ? "درخواست پایش ثبت شده؛ سرویس زمان‌بندی غیرفعال است"
    : status.lastScanStatus === "failed" ? "آخرین بررسی با خطا روبه‌رو شده"
    : scanFresh && status.lastScanStatus === "completed" ? "آخرین بررسی فرصت‌ها موفق بوده است"
    : "پایش درخواست شده؛ نتیجه بررسی اخیر تأیید نشده است";
  const expiry = subscriptionEndDate ? new Date(subscriptionEndDate).toLocaleDateString("fa-IR-u-nu-latn") : null;

  return (
    <section className="rounded-2xl border border-[#d6ad60]/25 bg-[#111a24] p-4 sm:p-5" aria-labelledby="dashboard-bot-summary">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start">
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/[0.08] text-[#e2c17e]"><Bot className="h-5 w-5" /></span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 id="dashboard-bot-summary" className="text-sm font-bold text-white">ربات معامله‌گر</h3>
            <span className="rounded-full border border-sky-400/20 bg-sky-400/[0.07] px-2 py-0.5 text-[9px] font-semibold text-sky-200">نسخه دمو</span>
          </div>
          <p className="mt-1 flex items-center gap-1.5 text-[11px] text-slate-300">
            {subscriptionActive ? <CheckCircle2 className="h-3.5 w-3.5 text-emerald-300" /> : <ShieldAlert className="h-3.5 w-3.5 text-amber-300" />}
            {subscriptionActive ? `اشتراک ربات فعال است${expiry ? ` · تا ${expiry}` : ""}` : `وضعیت اشتراک: ${subscriptionStatus}`}
          </p>
          <p className="mt-2 text-[11px] leading-6 text-slate-400">{botLabel}</p>
          <p className="mt-1 text-[10px] leading-5 text-slate-500">نسخه معاملات اصلی پس از تکمیل آزمون‌های امنیتی و فعال‌سازی رسمی ارائه می‌شود.</p>
          <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[10px] text-slate-500">
            <span>موقعیت آزمایشی باز: {status.activePaperPositions === null ? "نامشخص" : status.activePaperPositions.toLocaleString("fa-IR")}</span>
            <span>موقعیت واقعی نوبیتکس: {status.activeExchangePositions === null ? "نامشخص" : status.activeExchangePositions.toLocaleString("fa-IR")}</span>
          </div>
        </div>
        <Link href="/trading-bot" className="inline-flex min-h-10 shrink-0 items-center justify-center gap-2 rounded-xl bg-[#c6a15b] px-4 text-xs font-bold text-[#101827] transition-colors hover:bg-[#d6ad60] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white">
          ورود به مرکز ربات <ArrowLeft className="h-4 w-4" />
        </Link>
      </div>
    </section>
  );
}
