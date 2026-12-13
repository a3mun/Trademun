"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Bot, CheckCircle2, Clock3, ShieldAlert, ArrowLeft } from "lucide-react";
import { getToken } from "@/lib/auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type BotSummary = {
  connected: boolean | null;
  paperActive: boolean | null;
  scannerEnabled: boolean | null;
  activeExchangePositions: number | null;
  activePaperPositions: number | null;
  loading: boolean;
};

export function TradingBotDashboardCard({
  subscriptionStatus,
  subscriptionEndDate,
  subscriptionActive,
}: {
  subscriptionStatus: string;
  subscriptionEndDate: string | null;
  subscriptionActive: boolean;
}) {
  const [status, setStatus] = useState<BotSummary>({
    connected: null,
    paperActive: null,
    scannerEnabled: null,
    activeExchangePositions: null,
    activePaperPositions: null,
    loading: true,
  });

  useEffect(() => {
    let cancelled = false;
    const token = getToken();
    if (!token || !subscriptionActive) {
      setStatus({ connected: false, paperActive: false, scannerEnabled: false, activeExchangePositions: null, activePaperPositions: 0, loading: false });
      return;
    }
    const headers = { Authorization: `Bearer ${token}` };
    Promise.all([
      fetch(`${API_URL}/trading-bot/connection`, { headers, cache: "no-store" })
        .then((response) => response.ok ? response.json() : null)
        .catch(() => null),
      fetch(`${API_URL}/trading-bot/paper/session`, { headers, cache: "no-store" })
        .then((response) => response.ok ? response.json() : null)
        .catch(() => null),
      fetch(`${API_URL}/trading-bot/paper/opportunity-preferences`, { headers, cache: "no-store" })
        .then((response) => response.ok ? response.json() : null)
        .catch(() => null),
      fetch(`${API_URL}/trading-bot/account/positions`, { headers, cache: "no-store" })
        .then((response) => response.ok ? response.json() : null)
        .catch(() => null),
    ]).then(async ([connectionPayload, sessionPayload, preferencesPayload, positionsPayload]) => {
      if (cancelled) return;
      const paperSessionId = sessionPayload?.session?.id;
      let activePaperPositions: number | null = paperSessionId ? null : 0;
      if (paperSessionId) {
        try {
          const response = await fetch(`${API_URL}/trading-bot/paper/positions?session_id=${encodeURIComponent(String(paperSessionId))}&status_filter=open&limit=100`, { headers, cache: "no-store" });
          const payload = response.ok ? await response.json() : null;
          activePaperPositions = Array.isArray(payload?.positions) ? payload.positions.filter((position: any) => position?.status === "open").length : null;
        } catch { activePaperPositions = null; }
      }
      if (cancelled) return;
      setStatus({
        connected: connectionPayload ? connectionPayload?.connection?.connected === true : null,
        paperActive: sessionPayload ? sessionPayload?.session?.status === "active" : null,
        scannerEnabled: preferencesPayload
          ? preferencesPayload.background_scan_enabled === true && preferencesPayload.background_scan_worker_enabled === true
          : null,
        activeExchangePositions: Array.isArray(positionsPayload?.positions)
          ? positionsPayload.positions.filter((position: any) => position?.status === "Open").length
          : null,
        activePaperPositions,
        loading: false,
      });
    });
    return () => { cancelled = true; };
  }, [subscriptionActive]);

  const botLabel = !subscriptionActive
    ? "برای فعال شدن، اشتراک پنل لازم است"
    : status.loading
    ? "در حال بررسی وضعیت ربات"
    : status.connected === null
      ? "وضعیت اتصال در دسترس نیست"
      : status.connected && status.paperActive === null
        ? "وضعیت نشست شبیه‌سازی دریافت نشد"
        : status.connected && status.paperActive && status.scannerEnabled === true
          ? "پایش خودکار فرصت‌ها فعال"
          : status.connected && status.paperActive && status.scannerEnabled === false
            ? "نشست Paper فعال · پایش خودکار خاموش"
            : status.connected && status.paperActive
              ? "نشست Paper فعال · وضعیت پایش نامشخص"
              : status.connected
                ? "حساب متصل؛ نشست آماده راه‌اندازی"
                : "اتصال نوبیتکس انجام نشده";
  const subscriptionDate = subscriptionEndDate
    ? `تا ${new Date(subscriptionEndDate).toLocaleDateString("fa-IR")}`
    : subscriptionActive ? "اعتبار نامحدود" : "";

  return (
    <Link
      href="/trading-bot"
      className="group flex min-h-[112px] items-center gap-3 rounded-2xl border border-[#d6ad60]/25 bg-[#111a24] p-4 transition-colors hover:border-[#d6ad60]/45 hover:bg-[#141f2a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60]"
      aria-label="ورود به صفحه مستقل ربات معامله‌گر"
    >
      <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/[0.08] text-[#e2c17e]">
        <Bot className="h-5 w-5" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-bold text-white">ربات معامله‌گر</span>
          <span className="rounded-full border border-sky-400/20 bg-sky-400/[0.07] px-2 py-0.5 text-[9px] font-semibold text-sky-200">فقط شبیه‌سازی</span>
        </span>
        <span className="mt-1 flex items-center gap-1.5 text-[10px] text-slate-300">
          {status.connected && status.paperActive && status.scannerEnabled === true
            ? <CheckCircle2 className="h-3 w-3 text-emerald-300" />
            : <ShieldAlert className="h-3 w-3 text-amber-300" />}
          {botLabel}
        </span>
        <span className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-slate-500">
          <span className="inline-flex items-center gap-1"><Clock3 className="h-3 w-3" />اشتراک پنل: {subscriptionStatus}{subscriptionDate ? ` · ${subscriptionDate}` : ""}</span>
          <span>موقعیت باز ربات: {status.activePaperPositions === null ? "نامشخص" : status.activePaperPositions.toLocaleString("fa-IR")}</span>
          <span>موقعیت تعهدی نوبیتکس: {status.activeExchangePositions === null ? "نامشخص" : status.activeExchangePositions.toLocaleString("fa-IR")}</span>
        </span>
      </span>
      <span className="flex shrink-0 items-center gap-1 text-[10px] font-bold text-[#e2c17e]">
        ورود
        <ArrowLeft className="h-4 w-4 transition-transform group-hover:-translate-x-1" />
      </span>
    </Link>
  );
}
