
"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Clock,
  Bot,
  User,
  LogOut,
  LayoutDashboard,
  ShieldCheck,
  House,
  LogIn,
  ChevronDown,
} from "lucide-react";

import { HelpPanel } from "./HelpPanel";
import { NotificationCenter } from "./NotificationCenter";
import { getUser, getToken, removeToken } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { motion, AnimatePresence } from "framer-motion";
import { AnimatedLogo } from "@/components/ui/animated-logo";

// استایل مشترک دکمه‌های هدر
const HEADER_BTN_CLASS =
  "flex items-center justify-center gap-1.5 h-9 rounded-xl border border-white/5 bg-white/5 text-[11px] font-medium text-gray-300 transition-all duration-200 hover:bg-white/10 hover:border-white/10 hover:text-white";

// ترجمه نام پلن‌ها
function getPlanName(plan: string) {
  const map: Record<string, string> = {
    "1_month": "یک ماهه",
    "3_months": "سه ماهه",
    "6_months": "شش ماهه",
    "12_months": "یک ساله",
    free: "رایگان",
    monthly: "ماهانه",
  };

  return map[plan] || plan;
}

// بررسی اعتبار تاریخ
function isValidDate(value: string | Date) {
  const date = new Date(value);
  return !Number.isNaN(date.getTime());
}

type HeaderUser = NonNullable<ReturnType<typeof getUser>>;
type SubscriptionData = { status?: string; end_date?: string; plan?: string } | null;
type BotSubscriptionData = { active?: boolean; status?: string; end_date?: string } | null;

// کامپوننت هدر
export function Header() {
  const router = useRouter();

  const [isAccountOpen, setIsAccountOpen] = useState(false);
  const [user, setUserData] = useState<HeaderUser | null>(null);
  const [subData, setSubData] = useState<SubscriptionData>(null);
  const [botSubData, setBotSubData] = useState<BotSubscriptionData>(null);
  const [accountLoaded, setAccountLoaded] = useState(false);

  const dropdownRef = useRef<HTMLDivElement>(null);
  const accountRequestIdRef = useRef(0);
  const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

  // وضعیت ورود را بعد از بارگذاری کلاینت بررسی می‌کنیم
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const [now, setNow] = useState<number | null>(null);

  useEffect(() => {
    const updateNow = () => setNow(Date.now());
    updateNow();
    const timer = window.setInterval(updateNow, 60_000);
    return () => window.clearInterval(timer);
  }, []);

  // دریافت و به‌روزرسانی اطلاعات حساب
  const loadAccountData = useCallback(() => {
    const requestId = ++accountRequestIdRef.current;
    const token = getToken();
    const currentUser = getUser();

    setIsLoggedIn(!!token);
    setUserData(currentUser);

    if (!token || !currentUser) {
      setSubData(null);
      setBotSubData(null);
      setAccountLoaded(true);
      return;
    }

    try {
      const storedSubscription = localStorage.getItem("trademun_subscription");
      const parsedSubscription = storedSubscription ? JSON.parse(storedSubscription) : null;
      setSubData(parsedSubscription && typeof parsedSubscription === "object" ? parsedSubscription : null);
    } catch {
      setSubData(null);
    }

    setAccountLoaded(false);

    // Refresh subscription entitlements from the server; ignore responses from a previous account/session.
    void fetch(`${apiUrl}/subscription/my`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    }).then(async (response) => {
      if (!response.ok) throw new Error("subscription_status_unavailable");
      return response.json();
    }).then((payload) => {
      if (requestId !== accountRequestIdRef.current || getToken() !== token) return;
      setSubData(payload?.subscription ?? null);
      setBotSubData(payload?.trading_bot_subscription ?? null);
      setAccountLoaded(true);
    }).catch(() => {
      if (requestId !== accountRequestIdRef.current || getToken() !== token) return;
      setBotSubData({ status: "unavailable" });
      setAccountLoaded(true);
    });
  }, [apiUrl]);

  // بارگذاری اولیه و همگام‌سازی اطلاعات
  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (active) loadAccountData();
    });

    const handleFocus = () => {
      loadAccountData();
    };

    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        loadAccountData();
      }
    };

    const handleStorage = (event: StorageEvent) => {
      if (
        event.key === "trademun_subscription" ||
        event.key === "trademun_token" ||
        event.key === null
      ) {
        loadAccountData();
      }
    };

    window.addEventListener("focus", handleFocus);
    window.addEventListener("trademun-auth-changed", handleFocus);
    window.addEventListener("storage", handleStorage);

    document.addEventListener(
      "visibilitychange",
      handleVisibilityChange
    );

    return () => {
      active = false;
      window.removeEventListener("focus", handleFocus);
      window.removeEventListener("trademun-auth-changed", handleFocus);
      window.removeEventListener("storage", handleStorage);

      document.removeEventListener(
        "visibilitychange",
        handleVisibilityChange
      );
    };
  }, [loadAccountData]);

  // بستن منو با کلیک خارج از آن
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setIsAccountOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);

    return () => {
      document.removeEventListener(
        "mousedown",
        handleClickOutside
      );
    };
  }, []);

  // رفتن به داشبورد
  const handleGoToDashboard = () => {
    setIsAccountOpen(false);
    router.push("/dashboard");
  };

  // رفتن به پنل مدیریت
  const handleGoToAdmin = () => {
    setIsAccountOpen(false);
    router.push("/admin");
  };

  // ورود
  const handleLogin = () => {
    setIsAccountOpen(false);
    router.push("/login");
  };

  // خروج
  const handleLogout = () => {
    removeToken();

    setIsLoggedIn(false);
    setUserData(null);
    setSubData(null);
    setBotSubData(null);
    setIsAccountOpen(false);

    router.push("/login");
  };

  // بررسی اطلاعات اشتراک
  const hasActiveSubscription =
    subData?.status === "active" &&
    !!subData?.end_date &&
    isValidDate(subData.end_date) &&
    now !== null &&
    new Date(subData.end_date).getTime() > now;

  const subscriptionEndDateValue = subData?.end_date;
  const subscriptionEndDate = hasActiveSubscription && subscriptionEndDateValue
    ? new Date(subscriptionEndDateValue)
    : null;
  const botSubscriptionEndDate = botSubData?.end_date;
  const botSubscriptionActive = botSubData?.active === true;
  const botSubscriptionReserved = botSubData?.status === "reserved";

  return (
    <header className="tm-glass-header sticky top-0 z-50 w-full border-b transition-all duration-300">
      <div className="container mx-auto flex h-16 items-center justify-between px-4">

        {/* لوگو */}
        <Link
          href="/"
          className="group flex items-center gap-3 transition-opacity hover:opacity-90"
        >
          <AnimatedLogo
            width={50}
            height={50}
            imgWidth={40}
            imgHeight={40}
            src="/icon-192.png"
            showParticles={true}
          />

          <div className="flex flex-col justify-center leading-none">
            <span className="font-display text-[18px] font-bold leading-none text-white transition-colors group-hover:text-[#d6ad60]">
              تریدمون
            </span>

            <p className="mt-1 text-[10px] font-medium tracking-[0.03em] leading-none text-[#d6ad60]/90">
              Trademun.ir
            </p>
          </div>
        </Link>

        {/* ابزارها */}
        <div className="flex items-center gap-2">
          {/* راهنما - فقط برای کاربران واردشده */}
          {isLoggedIn && (
            <div className="hidden md:flex md:order-1">
              <HelpPanel />
            </div>
          )}
          <div className="order-2 md:order-0">
            <NotificationCenter />
          </div>

          {/* حساب کاربری */}
          <div
            className="relative order-3 hidden md:block"
            ref={dropdownRef}
          >
            <button
              type="button"
              onClick={() => setIsAccountOpen((prev) => !prev)}
              className={`${HEADER_BTN_CLASS} px-3`}
            >
              <User className="h-3.5 w-3.5 text-[#d6ad60]/80" />

              <span>حساب کاربری</span>

              <ChevronDown
                className={`h-3 w-3 transition-transform duration-200 ${
                  isAccountOpen ? "rotate-180" : ""
                }`}
              />
            </button>

            <AnimatePresence>
              {isAccountOpen && (
                <motion.div
                  initial={{
                    opacity: 0,
                    y: 8,
                    scale: 0.96,
                  }}
                  animate={{
                    opacity: 1,
                    y: 0,
                    scale: 1,
                  }}
                  exit={{
                    opacity: 0,
                    y: 8,
                    scale: 0.96,
                  }}
                  transition={{
                    duration: 0.15,
                    ease: "easeOut",
                  }}
                  className="absolute left-0 z-50 mt-2 w-64 rounded-xl border border-white/10 bg-[#051118] p-3 shadow-2xl"
                >
                  {isLoggedIn && user ? (
                    <div className="space-y-3">

                      {/* اطلاعات کاربر */}
                      <div className="flex items-center gap-3 border-b border-white/5 pb-3">

                        <div className="flex h-10 w-10 items-center justify-center rounded-full border border-[#d6ad60]/30 bg-[#d6ad60]/10">
                          <User className="h-5 w-5 text-[#d6ad60]" />
                        </div>

                        <div className="min-w-0 flex-1">

                          <p className="truncate text-[12px] font-bold text-white">
                            {user.full_name || "کاربر تریدمون"}
                          </p>

                          <p className="num mt-0.5 truncate text-[10px] text-gray-400 font-mono dir-ltr">
                            {user.phone}
                          </p>

                          {/* وضعیت اشتراک */}
                          {user.is_admin ? (
                            <p className="mt-1 flex items-center gap-1 text-[9px] text-[#d6ad60]/80">
                              <ShieldCheck className="h-3 w-3" />
                              دسترسی نامحدود (مدیر)
                            </p>
                          ) : !accountLoaded ? (
                            <p className="mt-1 text-[9px] text-gray-500">
                              در حال بررسی اشتراک...
                            </p>
                          ) : hasActiveSubscription ? (
                            <p className="mt-1 flex items-center gap-1 text-[9px] text-gray-500">
                              <Clock className="h-3 w-3" />

                              اشتراک: {getPlanName(subData?.plan ?? "free")} تا{" "}

                              {new Intl.DateTimeFormat("fa-IR").format(
                                subscriptionEndDate as Date
                              )}
                            </p>
                          ) : (
                            <p className="mt-1 flex items-center gap-1 text-[9px] text-slate-400">
                              <Clock className="h-3 w-3" />
                              اشتراک حرفه‌ای فعال نیست
                            </p>
                          )}
                          {!user.is_admin && accountLoaded && (
                            <p className={`mt-1 flex items-center gap-1 text-[9px] ${botSubscriptionActive ? "text-emerald-300" : botSubscriptionReserved ? "text-amber-200" : "text-slate-500"}`}>
                              <Bot className="h-3 w-3" />
                              {botSubData?.status === "unavailable"
                                ? "وضعیت دسترسی ربات دریافت نشد"
                                : botSubscriptionActive
                                  ? `دسترسی نسخه دمو تا ${botSubscriptionEndDate ? new Intl.DateTimeFormat("fa-IR").format(new Date(botSubscriptionEndDate)) : "نامشخص"} فعال است`
                                  : botSubscriptionReserved
                                    ? "تمدید دسترسی نسخه دمو رزرو شده است"
                                    : "دسترسی نسخه دمو فعال نیست"}
                            </p>
                          )}

                        </div>
                      </div>

                      {/* دکمه‌های حساب */}
                      <div className="space-y-1.5">
                        <Button
                          onClick={handleGoToDashboard}
                          className="h-9 w-full justify-start gap-2 bg-gradient-to-l from-[#c89a49] to-[#e2c17e] text-[12px] font-bold text-[#101827] hover:opacity-90"
                        >
                          <LayoutDashboard className="h-4 w-4" />
                          رفتن به داشبورد
                        </Button>

                        <Button
                          onClick={() => { setIsAccountOpen(false); router.push("/trading-bot"); }}
                          variant="outline"
                          className="h-9 w-full justify-start gap-2 border-[#d6ad60]/25 bg-[#d6ad60]/[0.06] text-[12px] font-bold text-[#e2c17e] hover:bg-[#d6ad60]/10"
                        >
                          <Bot className="h-4 w-4" />
                          مرکز ربات معامله‌گر
                        </Button>

                        <Button
                          onClick={() => {
                            setIsAccountOpen(false);
                            router.push("/");
                          }}
                          variant="outline"
                          className="h-9 w-full justify-start gap-2 border-white/10 text-[12px] font-bold text-gray-300 hover:bg-white/10 hover:text-white"
                        >
                          <House className="h-4 w-4" />
                          صفحه اصلی
                        </Button>


                        {user.is_admin && (
                          <Button
                            onClick={handleGoToAdmin}
                            variant="outline"
                            className="h-9 w-full justify-start gap-2 border-[#d6ad60]/30 text-[12px] font-bold text-[#d6ad60] hover:bg-[#d6ad60]/10"
                          >
                            <ShieldCheck className="h-4 w-4" />
                            پنل مدیریت
                          </Button>
                        )}

                        <Button
                          onClick={handleLogout}
                          variant="destructive"
                          className="h-9 w-full justify-start gap-2 text-[12px] font-bold"
                        >
                          <LogOut className="h-4 w-4" />
                          خروج از حساب
                        </Button>

                      </div>
                    </div>
                  ) : (
                    <div className="space-y-3 text-center">

                      <p className="text-[11px] text-gray-400 leading-relaxed">
                        برای استفاده از امکانات حساب، لطفاً وارد شوید یا حساب رایگان بسازید.
                      </p>

                      <Button
                        onClick={handleLogin}
                        className="h-9 w-full gap-2 bg-gradient-to-l from-[#c89a49] to-[#e2c17e] text-[12px] font-bold text-[#101827] hover:opacity-90"
                      >
                        <LogIn className="h-4 w-4" />
                        ورود / ثبت‌نام
                      </Button>
                      <Button
                        onClick={() => { setIsAccountOpen(false); router.push("/trading-bot"); }}
                        variant="outline"
                        className="h-9 w-full justify-center gap-2 border-[#d6ad60]/25 bg-[#d6ad60]/[0.06] text-[12px] font-bold text-[#e2c17e] hover:bg-[#d6ad60]/10"
                      >
                        <Bot className="h-4 w-4" />
                        معرفی ربات معامله‌گر
                      </Button>

                    </div>
                  )}
                </motion.div>
              )}
            </AnimatePresence>
          </div>

        </div>
      </div>
    </header>
  );
}
