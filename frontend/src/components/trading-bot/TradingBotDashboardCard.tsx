"use client";

import { useEffect, useState } from "react";
import { ArrowLeft, Bot } from "lucide-react";
import { getToken } from "@/lib/auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type PaperSessionSummary = {
  status: "active" | "stopped" | string;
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
  subscriptionActive,
  subscriptionStatus = null,
  subscriptionEndDate = null,
  onOpen,
}: Props) {
  const [paperSession, setPaperSession] = useState<PaperSessionSummary | null>(null);
  const [remainingDays, setRemainingDays] = useState<number | null>(null);

  useEffect(() => {
    const id = window.setTimeout(() => {
      if (!subscriptionEndDate) {
        setRemainingDays(null);
        return;
      }
      const endMs = new Date(subscriptionEndDate).getTime();
      if (Number.isNaN(endMs)) {
        setRemainingDays(null);
        return;
      }
      const diff = Math.ceil((endMs - Date.now()) / (1000 * 60 * 60 * 24));
      setRemainingDays(Math.max(0, diff));
    }, 0);
    return () => window.clearTimeout(id);
  }, [subscriptionEndDate]);

  useEffect(() => {
    let cancelled = false;
    const token = getToken();
    if (!token) return;

    const load = async () => {
      if (document.visibilityState !== "visible") return;
      try {
        const response = await fetch(`${API_URL}/trading-bot/paper/session`, {
          headers: { Authorization: `Bearer ${token}` },
          cache: "no-store",
        });
        if (!response.ok) return;
        const payload = await response.json().catch(() => ({}));
        if (!cancelled) {
          setPaperSession(payload.session ?? null);
        }
      } catch {
        // Ignore transient status fetch errors on dashboard card
      }
    };

    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  const isActive = subscriptionActive || paperSession?.status === "active";
  const isAdmin =
    (subscriptionStatus || "").toLowerCase() === "admin" ||
    (subscriptionStatus || "").toLowerCase() === "special";

  const subtitle = isAdmin
    ? "دسترسی ویژه"
    : subscriptionEndDate && remainingDays !== null
      ? `${remainingDays} روز باقی‌مانده`
      : isActive && !subscriptionEndDate
        ? "نامحدود"
        : "مشاهده وضعیت ربات";

  return (
    <button
      type="button"
      dir="rtl"
      onClick={onOpen}
      aria-label="رفتن به تب ربات معامله‌گر"
      className="group flex min-h-[84px] w-full items-center gap-3 rounded-xl border border-[#d6ad60]/20 bg-[#08151f] px-4 py-3 text-right transition-colors hover:border-[#d6ad60]/40 hover:bg-[#0b1b27] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60]"
    >
      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-[#d6ad60]/20 bg-[#d6ad60]/[0.08] text-[#e2c17e]">
        <Bot className="h-5 w-5" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-xs text-slate-400">ربات معامله‌گر</span>
        <span
          className={`mt-0.5 block text-sm font-bold ${isActive ? "text-emerald-400" : "text-slate-300"}`}
        >
          {isActive ? "فعال" : "غیرفعال"}
        </span>
        <span className="mt-0.5 block truncate text-[11px] text-slate-400">{subtitle}</span>
      </span>
      <ArrowLeft className="h-4 w-4 shrink-0 text-slate-400 transition-transform group-hover:-translate-x-1" />
    </button>
  );
}
