"use client";

import { useEffect, useState } from "react";
import { ArrowLeft, Bot, Layers3 } from "lucide-react";
import { getToken } from "@/lib/auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type PaperSessionSummary = {
  status: "active" | "stopped" | string;
  selected_account_mode: "paper" | "main" | string;
  open_positions_count: number;
};

type Props = {
  subscriptionLoaded: boolean;
  subscriptionActive: boolean;
  subscriptionReserved?: boolean;
  subscriptionStatus?: string | null;
  subscriptionEndDate?: string | null;
  onOpen: () => void;
};

function localizedError(detail: unknown, status?: number) {
  if (status === 401 || status === 403) return "برای مشاهده وضعیت ربات وارد حساب شوید.";
  if (typeof detail === "string" && /[آ-ی]/.test(detail)) return detail;
  if (detail && typeof detail === "object" && "code" in detail) {
    const code = String((detail as { code?: unknown }).code || "");
    if (code === "trading_bot_subscription_required" || code === "trading_bot_addon_required") {
      return "اشتراک ربات برای این حساب فعال نیست.";
    }
  }
  return "وضعیت ربات فعلاً دریافت نشد.";
}

export function TradingBotDashboardCard({
  subscriptionLoaded,
  subscriptionActive,
  subscriptionReserved = false,
  onOpen,
}: Props) {
  const [paperSession, setPaperSession] = useState<PaperSessionSummary | null>(null);
  const [mainOpenPositions, setMainOpenPositions] = useState<number | null>(null);
  const [nobitexBalance, setNobitexBalance] = useState<string | number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [guest, setGuest] = useState(false);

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
          setMainOpenPositions(null);
          setNobitexBalance(null);
          setGuest(true);
          setError("");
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
        if (!response.ok) throw new Error(localizedError(payload.detail, response.status));
        if (!cancelled) {
          const nextSession = payload.session ?? null;
          setPaperSession(nextSession);
          try {
            const balanceResponse = await fetch(`${API_URL}/trading-bot/account/balances`, {
              headers: { Authorization: `Bearer ${token}` },
              cache: "no-store",
            });
            if (balanceResponse.ok) {
              const balancePayload = await balanceResponse.json().catch(() => ({}));
              const rawBalance = (balancePayload as { margin_active_usdt?: unknown })?.margin_active_usdt;
              if (
                typeof rawBalance === "number" ||
                (typeof rawBalance === "string" && rawBalance.trim() !== "")
              ) {
                setNobitexBalance(rawBalance);
              } else {
                setNobitexBalance(null);
              }
            } else {
              setNobitexBalance(null);
            }
          } catch {
            setNobitexBalance(null);
          }
          if (nextSession?.selected_account_mode === "main") {
            const positionsResponse = await fetch(`${API_URL}/trading-bot/account/positions`, {
              headers: { Authorization: `Bearer ${token}` },
              cache: "no-store",
            });
            if (positionsResponse.ok) {
              const positionsPayload = await positionsResponse.json().catch(() => ({}));
              const rows = Array.isArray(positionsPayload.positions) ? positionsPayload.positions : [];
              setMainOpenPositions(rows.filter((item: { status?: string }) => ["active", "open"].includes(String(item.status || "").toLowerCase())).length);
            } else {
              setMainOpenPositions(null);
            }
          } else {
            setMainOpenPositions(null);
          }
          setError("");
          setGuest(false);
        }
      } catch (err) {
        if (!cancelled) {
          const message = err instanceof Error ? err.message : "";
          setError(/[آ-ی]/.test(message) ? message : "وضعیت ربات فعلاً دریافت نشد.");
        }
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
  const executionLabel = guest
    ? "برای مشاهده وضعیت وارد شوید"
    : loading
      ? "در حال دریافت وضعیت"
      : error
        ? "وضعیت فعلاً در دسترس نیست"
        : !paperSession
          ? "حساب دمو هنوز ساخته نشده"
          : selectedMain
            ? "حساب اصلی · نیمه‌خودکار با تأیید دستی"
            : paperSession.status === "active"
              ? "حساب دمو فعال"
              : "حساب دمو متوقف";

  const subscriptionLabel = !subscriptionLoaded
    ? "در حال بررسی"
    : subscriptionActive
      ? "فعال"
      : subscriptionReserved
        ? "رزروشده"
        : "غیرفعال";

  return (
    <button
      type="button"
      dir="rtl" onClick={onOpen}
      aria-label="رفتن به تب ربات معامله‌گر"
      className="group flex min-h-[84px] w-full flex-col justify-between rounded-xl border border-[#d6ad60]/20 bg-[#08151f] p-3 text-right transition-colors hover:border-[#d6ad60]/40 hover:bg-[#0b1b27] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60]"
    >
      <span className="flex min-w-0 items-center gap-2">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#d6ad60]/20 bg-[#d6ad60]/[0.08] text-[#e2c17e]">
          <Bot className="h-4 w-4" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-xs font-bold text-white">ربات معامله‌گر</span>
          <span className="mt-1 block truncate text-[10px] leading-4 text-slate-400">{executionLabel}</span>
        </span>
        <ArrowLeft className="h-4 w-4 shrink-0 text-slate-300 transition-transform group-hover:-translate-x-1" />
      </span>
      <span className="mt-2 flex w-full flex-wrap items-center justify-between gap-2 border-t border-white/[0.07] pt-2">
        <span className="flex min-w-0 items-center gap-1.5 text-[10px] text-slate-400">
          <Layers3 className={`h-3 w-3 shrink-0 ${selectedMain ? "text-[#e2c17e]" : "text-[#d6ad60]"}`} />
          <span className="truncate">{selectedMain ? "موقعیت‌های باز اصلی" : "موقعیت‌های باز دمو"}</span>
          <b className="font-mono tabular-nums text-white" dir="ltr">{loading || guest || error ? "—" : selectedMain ? mainOpenPositions ?? "—" : paperSession?.open_positions_count ?? 0}</b>
        </span>
        <span className={`shrink-0 rounded-md border px-2 py-1 text-[9px] font-bold ${subscriptionActive ? "border-emerald-500/20 bg-emerald-500/10 text-emerald-300" : subscriptionReserved ? "border-amber-400/20 bg-amber-400/10 text-amber-200" : "border-white/10 bg-white/[0.04] text-slate-300"}`}>
          {subscriptionLabel}
        </span>
      </span>
      <span className="mt-2 flex w-full flex-wrap items-center gap-1.5 border-t border-white/[0.06] pt-2 text-[10px]">
        <span className="inline-flex items-center gap-1 rounded-md border border-[#d6ad60]/25 bg-slate-900/80 px-2 py-0.5 text-slate-300 tabular-nums">
          <span className="font-bold text-[#e2c17e]">دمو:</span>
          <span>
            {guest || loading || error || !paperSession ? "—" : paperSession.status === "active" ? "فعال" : "متوقف"}
            {guest || loading || error ? "" : ` (${paperSession?.open_positions_count ?? 0})`}
          </span>
        </span>
        <span className="inline-flex items-center gap-1 rounded-md border border-[#d6ad60]/25 bg-slate-900/80 px-2 py-0.5 text-slate-300 tabular-nums">
          <span className="font-bold text-[#d6ad60]">اصلی (نوبیتکس):</span>
          <span>
            {guest || loading || error ? "—" : "نیمه‌خودکار با تأیید دستی"}
            {!guest && !loading && !error && mainOpenPositions !== null ? ` (${mainOpenPositions})` : ""}
          </span>
        </span>
      </span>
      <span className="mt-1.5 flex w-full items-center justify-between gap-2 border-t border-white/[0.06] pt-1.5 text-[10px]">
        <span className="font-bold text-slate-300">موجودی نوبیتکس:</span>
        <span dir="ltr" className="font-mono tabular-nums text-[#e2c17e]">
          {nobitexBalance !== null ? `${nobitexBalance} USDT` : "—"}
        </span>
      </span>
      {error && !guest ? <span role="status" className="mt-1 block text-right text-[9px] leading-4 text-amber-200">{error}</span> : null}
    </button>
  );
}
