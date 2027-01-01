"use client";

import { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { ArrowLeft, Loader2, LockKeyhole, RefreshCw, ShieldCheck } from "lucide-react";
import { getToken, getUser } from "@/lib/auth";
const TradingBotPanel = dynamic(
  () => import("@/components/trading-bot/TradingBotPanel").then((module) => module.TradingBotPanel),
  {
    ssr: false,
    loading: () => (
      <div className="flex min-h-40 items-center justify-center rounded-2xl border border-white/[0.08] bg-[#101923] text-xs text-slate-400" dir="rtl">
        <Loader2 className="ml-2 h-4 w-4 animate-spin" />
        در حال آماده‌سازی مرکز ربات...
      </div>
    ),
  }
);

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
type GateState = "loading" | "guest" | "base_required" | "addon_required" | "bot_reserved" | "ready" | "error";

interface SubscriptionAccessRecord {
  plan: string;
  status: string;
  start_date: string | null;
  end_date: string | null;
}

interface TradingBotSubscriptionAccessRecord {
  active: boolean;
  status: string;
  start_date: string | null;
  end_date: string | null;
}

interface SubscriptionStatusResponse {
  is_admin: boolean;
  subscription: SubscriptionAccessRecord;
  trading_bot_subscription: TradingBotSubscriptionAccessRecord;
}

function isActiveSubscription(subscription: SubscriptionAccessRecord | null | undefined): boolean {
  if (!subscription || subscription.status !== "active" || subscription.plan === "free") return false;
  const now = Date.now();
  const start = subscription.start_date ? new Date(subscription.start_date).getTime() : 0;
  const end = subscription.end_date ? new Date(subscription.end_date).getTime() : 0;
  return (!start || start <= now) && end > now;
}

export function TradingBotAccessGate({ onReadyChange, returnPath = "/trading-bot" }: { onReadyChange?: (ready: boolean, resolved: boolean) => void; returnPath?: string }) {
  const [state, setState] = useState<GateState>("loading");
  const [expiry, setExpiry] = useState<string | null>(null);
  const [baseActive, setBaseActive] = useState(false);
  const [reservedStart, setReservedStart] = useState<string | null>(null);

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
        setExpiry(null);
        setBaseActive(false);
        setState("guest");
        return;
      }
      if (!response.ok) throw new Error("subscription_status_unavailable");

      const payload = (await response.json()) as SubscriptionStatusResponse;
      const isAdmin = payload?.is_admin === true;
      const base = isAdmin || isActiveSubscription(payload?.subscription);
      const bot = payload?.trading_bot_subscription;
      const botActive = isAdmin || bot?.active === true;
      setBaseActive(base);

      if (botActive) {
        setExpiry(typeof bot.end_date === "string" ? bot.end_date : null);
        setReservedStart(null);
        setState("ready");
      } else if (bot?.status === "reserved") {
        setExpiry(typeof bot.end_date === "string" ? bot.end_date : null);
        setReservedStart(typeof bot.start_date === "string" ? bot.start_date : null);
        setState("bot_reserved");
      } else {
        setExpiry(null);
        setReservedStart(null);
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
            دسترسی ربات تا {new Date(expiry).toLocaleDateString("fa-IR-u-nu-latn")} فعال است.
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
    : state === "bot_reserved" ? "تمدید اشتراک ربات از قبل رزرو شده است"
    : state === "base_required" ? "ابتدا اشتراک حرفه‌ای را فعال کنید"
    : "دسترسی ربات را فعال کنید";
  const description = state === "loading" ? "وضعیت حساب شما در حال بررسی است."
    : state === "guest" ? "برای اتصال حساب نوبیتکس و استفاده از امکانات، ابتدا وارد حساب تریدمون شوید. معرفی ربات و شرایط استفاده را بدون ورود هم می‌توانید ببینید."
    : state === "error" ? "دریافت وضعیت حساب با مشکل روبه‌رو شد. اتصال اینترنت را بررسی کنید و دوباره تلاش کنید."
    : state === "bot_reserved" ? "تمدید ربات قبلاً ثبت شده است و امکان ثبت سفارش تکراری وجود ندارد. دسترسی رزروشده از " + (reservedStart ? new Date(reservedStart).toLocaleDateString("fa-IR-u-nu-latn") : "تاریخ شروع ثبت‌شده") + " فعال می‌شود."
    : state === "base_required" ? "برای خرید یا تمدید ربات، باید اشتراک حرفه‌ای فعال داشته باشید. دسترسی ربات مستقل از مدت پلن حرفه‌ای، هر بار 30 روز فعال می‌شود."
    : "اشتراک حرفه‌ای شما فعال است. برای خرید یا تمدید ربات، دسترسی 30 روزه را جداگانه فعال کنید. حساب دمو و تنظیمات حساب اصلی مستقل‌اند؛ حساب اصلی فعلاً فقط برای مشاهده اطلاعات و آماده‌سازی تنظیمات است و اجرای سفارش واقعی غیرفعال می‌ماند.";

  return (
    <section className="mx-auto max-w-3xl rounded-2xl border border-[#d6ad60]/20 bg-[#101923] p-5 text-center sm:p-8" dir="rtl" aria-live="polite">
      <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl border border-[#d6ad60]/25 bg-[#d6ad60]/[0.08] text-[#e2c17e]">
        {state === "loading" ? <RefreshCw className="h-6 w-6 animate-spin" /> : state === "guest" || state === "base_required" ? <LockKeyhole className="h-6 w-6" /> : <ShieldCheck className="h-6 w-6" />}
      </span>
      <h2 className="mt-4 text-lg font-black text-white">{title}</h2>
      <p className="mx-auto mt-2 max-w-xl text-xs leading-7 text-slate-400">{description}</p>
      <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
        {state === "guest" && <Link href={`/login?next=${encodeURIComponent(returnPath)}`} className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#c6a15b] px-5 text-xs font-bold text-[#101827] hover:bg-[#d6ad60]">ورود یا ساخت حساب <ArrowLeft className="h-4 w-4" /></Link>}
        {(state === "base_required" || state === "addon_required") && <Link href="/subscription?product=trading_bot_1_month" className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#c6a15b] px-5 text-xs font-bold text-[#101827] hover:bg-[#d6ad60]">{state === "base_required" ? "انتخاب پلن حرفه‌ای و دسترسی 30 روزه ربات" : "فعال‌سازی ربات · 30 روز"} <ArrowLeft className="h-4 w-4" /></Link>}
        {state === "error" && <button type="button" onClick={() => void checkAccess()} className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#c6a15b] px-5 text-xs font-bold text-[#101827] hover:bg-[#d6ad60]">تلاش دوباره <RefreshCw className="h-4 w-4" /></button>}
        <Link href={state === "bot_reserved" ? "/subscription?product=trading_bot_1_month" : returnPath} className="inline-flex h-10 items-center rounded-xl border border-white/10 px-5 text-xs font-bold text-slate-200 hover:bg-white/[0.05]">{state === "bot_reserved" ? "مشاهده وضعیت اشتراک" : "حساب کاربری"}</Link>
      </div>
    </section>
  );
}
