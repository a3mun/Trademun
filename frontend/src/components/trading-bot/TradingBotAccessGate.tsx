"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Clock3, LockKeyhole, RefreshCw, ShieldCheck } from "lucide-react";
import { getToken, getUser } from "@/lib/auth";
import { TradingBotPanel } from "@/components/trading-bot/TradingBotPanel";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
type GateState = "loading" | "guest" | "subscription_required" | "ready" | "error";

export function TradingBotAccessGate({ onReadyChange }: { onReadyChange?: (ready: boolean, resolved: boolean) => void }) {
  const [state, setState] = useState<GateState>("loading");
  const [expiry, setExpiry] = useState<string | null>(null);

  const checkAccess = useCallback(async () => {
    const token = getToken();
    if (!token) {
      setState("guest");
      return;
    }
    if (getUser()?.is_admin) {
      setState("ready");
      setExpiry(null);
      return;
    }
    setState("loading");
    try {
      const response = await fetch(`${API_URL}/subscription/my`, {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
      if (response.status === 401) {
        setState("guest");
        return;
      }
      if (response.status === 403) {
        setState("subscription_required");
        return;
      }
      if (!response.ok) throw new Error("subscription_status_unavailable");
      const payload = await response.json();
      const subscription = payload?.subscription;
      const now = Date.now();
      const start = subscription?.start_date ? new Date(subscription.start_date).getTime() : 0;
      const end = subscription?.end_date ? new Date(subscription.end_date).getTime() : 0;
      const active = subscription?.status === "active"
        && subscription?.plan !== "free"
        && (!start || start <= now)
        && end > now;
      if (active) {
        setExpiry(subscription.end_date);
        setState("ready");
      } else {
        setExpiry(null);
        setState("subscription_required");
      }
    } catch {
      setState("error");
    }
  }, []);

  useEffect(() => {
    onReadyChange?.(state === "ready", state !== "loading");
  }, [state, onReadyChange]);

  useEffect(() => {
    const initialCheck = window.setTimeout(() => { void checkAccess(); }, 0);
    const handleFocus = () => { void checkAccess(); };
    window.addEventListener("focus", handleFocus);
    window.addEventListener("trademun-auth-changed", handleFocus);
    return () => {
      window.clearTimeout(initialCheck);
      window.removeEventListener("focus", handleFocus);
      window.removeEventListener("trademun-auth-changed", handleFocus);
    };
  }, [checkAccess]);

  if (state === "ready") {
    return (
      <div>
        {expiry && <p className="mb-3 flex items-center justify-end gap-2 text-[10px] text-slate-400"><Clock3 className="h-3.5 w-3.5" />دسترسی اشتراکی تا {new Date(expiry).toLocaleDateString("fa-IR")}</p>}
        <TradingBotPanel />
      </div>
    );
  }

  return (
    <section className="mx-auto max-w-3xl rounded-2xl border border-[#d6ad60]/20 bg-[#101923] p-5 text-center sm:p-8" dir="rtl" aria-live="polite">
      <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl border border-[#d6ad60]/25 bg-[#d6ad60]/[0.08] text-[#e2c17e]">
        {state === "loading" ? <RefreshCw className="h-6 w-6 animate-spin" /> : state === "guest" ? <LockKeyhole className="h-6 w-6" /> : state === "error" ? <RefreshCw className="h-6 w-6" /> : <ShieldCheck className="h-6 w-6" />}
      </span>
      <h2 className="mt-4 text-lg font-black text-white">
        {state === "loading" ? "در حال بررسی دسترسی" : state === "guest" ? "ورود به مرکز ربات معامله‌گر" : state === "error" ? "بررسی اشتراک انجام نشد" : "فعال‌سازی دسترسی ربات"}
      </h2>
      <p className="mx-auto mt-2 max-w-xl text-xs leading-7 text-slate-400">
        {state === "loading"
          ? "وضعیت ورود و اعتبار اشتراک حساب شما در حال بررسی است."
          : state === "guest"
            ? "توضیحات و امکانات ربات برای همه قابل مشاهده است؛ برای اتصال حساب نوبیتکس و استفاده از مرکز کنترل، ابتدا وارد حساب کاربری شوید."
            : state === "error"
              ? "ارتباط با سرویس اشتراک برقرار نشد. پس از بررسی اتصال، دوباره تلاش کنید."
              : "دسترسی ربات هزینه جداگانه ندارد و همراه با اشتراک فعال پنل تریدمون ارائه می‌شود. برای استفاده از مرکز کنترل، یکی از اشتراک‌های پولی پنل باید فعال باشد."}
      </p>
      <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
        {state === "guest" && <Link href="/login" className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#c6a15b] px-5 text-xs font-bold text-[#101827] hover:bg-[#d6ad60]">ورود / ثبت‌نام <ArrowLeft className="h-4 w-4" /></Link>}
        {state === "subscription_required" && <Link href="/subscription" className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#c6a15b] px-5 text-xs font-bold text-[#101827] hover:bg-[#d6ad60]">مشاهده اشتراک پنل <ArrowLeft className="h-4 w-4" /></Link>}
        {state === "error" && <button type="button" onClick={() => void checkAccess()} className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#c6a15b] px-5 text-xs font-bold text-[#101827] hover:bg-[#d6ad60]">تلاش دوباره <RefreshCw className="h-4 w-4" /></button>}
        <Link href="/dashboard" className="inline-flex h-10 items-center rounded-xl border border-white/10 px-5 text-xs font-bold text-slate-200 hover:bg-white/[0.05]">حساب کاربری</Link>
      </div>
    </section>
  );
}
