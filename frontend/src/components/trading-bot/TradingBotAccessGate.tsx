"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, LockKeyhole, RefreshCw, ShieldCheck } from "lucide-react";
import { getToken, getUser } from "@/lib/auth";
import { TradingBotPanel } from "@/components/trading-bot/TradingBotPanel";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
type GateState = "loading" | "guest" | "base_required" | "addon_required" | "ready" | "error";

function isActiveSubscription(subscription: any): boolean {
  if (!subscription || subscription.status !== "active" || subscription.plan === "free") return false;
  const now = Date.now();
  const start = subscription.start_date ? new Date(subscription.start_date).getTime() : 0;
  const end = subscription.end_date ? new Date(subscription.end_date).getTime() : 0;
  return (!start || start <= now) && end > now;
}

export function TradingBotAccessGate({ onReadyChange }: { onReadyChange?: (ready: boolean, resolved: boolean) => void }) {
  const [state, setState] = useState<GateState>("loading");
  const [expiry, setExpiry] = useState<string | null>(null);
  const [baseActive, setBaseActive] = useState(false);

  const checkAccess = useCallback(async () => {
    const token = getToken();
    if (!token) {
      setState("guest");
      setExpiry(null);
      setBaseActive(false);
      return;
    }
    if (getUser()?.is_admin) {
      setState("ready");
      setExpiry(null);
      setBaseActive(true);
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
      if (!response.ok) throw new Error("subscription_status_unavailable");

      const payload = await response.json();
      const base = isActiveSubscription(payload?.subscription);
      const bot = payload?.trading_bot_subscription;
      const botActive = bot?.active === true;
      setBaseActive(base);

      if (botActive) {
        setExpiry(typeof bot.end_date === "string" ? bot.end_date : null);
        setState("ready");
      } else {
        setExpiry(null);
        setState(base ? "addon_required" : "base_required");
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
        {expiry && (
          <div className="mb-3 flex flex-wrap items-center justify-end gap-2 text-[10px] text-slate-400">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-300" />
            دسترسی ربات تا {new Date(expiry).toLocaleDateString("fa-IR")} فعال است.
            {!baseActive && <span className="text-amber-200">برای تمدید بعدی، اشتراک حرفه‌ای باید فعال باشد.</span>}
          </div>
        )}
        <TradingBotPanel />
      </div>
    );
  }

  const title = state === "loading" ? "در حال بررسی دسترسی"
    : state === "guest" ? "ورود به مرکز ربات"
    : state === "error" ? "بررسی دسترسی انجام نشد"
    : state === "base_required" ? "ابتدا اشتراک حرفه‌ای را فعال کنید"
    : "اشتراک ربات را فعال کنید";
  const description = state === "loading" ? "وضعیت حساب شما در حال بررسی است."
    : state === "guest" ? "برای استفاده از امکانات ربات، ابتدا وارد حساب کاربری خود شوید. توضیحات و شرایط استفاده برای همه قابل مشاهده است."
    : state === "error" ? "در حال حاضر دریافت وضعیت اشتراک ممکن نیست. دوباره تلاش کنید."
    : state === "base_required" ? "برای فعال‌سازی ربات، ابتدا باید یکی از اشتراک‌های حرفه‌ای تریدمون را داشته باشید. پس از فعال‌شدن اشتراک، می‌توانید دسترسی ربات را جداگانه فعال کنید."
    : "اشتراک حرفه‌ای شما فعال است. اشتراک یک‌ماهه ربات را فعال کنید؛ در حال حاضر با تخفیف ۱۰۰٪ و بدون پرداخت ارائه می‌شود.";

  return (
    <section className="mx-auto max-w-3xl rounded-2xl border border-[#d6ad60]/20 bg-[#101923] p-5 text-center sm:p-8" dir="rtl" aria-live="polite">
      <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl border border-[#d6ad60]/25 bg-[#d6ad60]/[0.08] text-[#e2c17e]">
        {state === "loading" ? <RefreshCw className="h-6 w-6 animate-spin" /> : state === "guest" || state === "base_required" ? <LockKeyhole className="h-6 w-6" /> : <ShieldCheck className="h-6 w-6" />}
      </span>
      <h2 className="mt-4 text-lg font-black text-white">{title}</h2>
      <p className="mx-auto mt-2 max-w-xl text-xs leading-7 text-slate-400">{description}</p>
      <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
        {state === "guest" && <Link href="/login?next=%2Ftrading-bot" className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#c6a15b] px-5 text-xs font-bold text-[#101827] hover:bg-[#d6ad60]">ورود / ثبت‌نام <ArrowLeft className="h-4 w-4" /></Link>}
        {(state === "base_required" || state === "addon_required") && <Link href="/subscription?product=trading_bot_1_month" className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#c6a15b] px-5 text-xs font-bold text-[#101827] hover:bg-[#d6ad60]">{state === "base_required" ? "مشاهده اشتراک حرفه‌ای" : "فعال‌سازی اشتراک ربات"} <ArrowLeft className="h-4 w-4" /></Link>}
        {state === "error" && <button type="button" onClick={() => void checkAccess()} className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#c6a15b] px-5 text-xs font-bold text-[#101827] hover:bg-[#d6ad60]">تلاش دوباره <RefreshCw className="h-4 w-4" /></button>}
        <Link href="/dashboard" className="inline-flex h-10 items-center rounded-xl border border-white/10 px-5 text-xs font-bold text-slate-200 hover:bg-white/[0.05]">حساب کاربری</Link>
      </div>
    </section>
  );
}
