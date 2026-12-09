
"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Clock,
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

// نمایش ساعت تهران
function ClockDisplay() {
  const [time, setTime] = useState("");

  useEffect(() => {
    const tick = () => {
      const now = new Date();

      setTime(
        new Intl.DateTimeFormat("en-GB", {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
          hour12: false,
          timeZone: "Asia/Tehran",
        }).format(now)
      );
    };

    tick();

    const id = window.setInterval(tick, 1000);

    return () => window.clearInterval(id);
  }, []);

  return (
    <div className={`${HEADER_BTN_CLASS} h-8 gap-1 px-1.5 md:h-9 md:gap-1.5 md:px-3 cursor-default`}>
      <Clock className="h-3 w-3 md:h-3.5 md:w-3.5 text-[#d6ad60]/80" />

      <span
        className="num tabular-nums text-[10px] text-gray-200 md:text-[11px]"
        style={{ fontFamily: "monospace" }}
      >
        <span className="md:hidden">{time ? time.slice(0, 5) : "--:--"}</span>
        <span className="hidden md:inline">{time || "--:--:--"}</span>
      </span>

      <span className="hidden text-[9px] text-gray-500 md:inline">TEH</span>
    </div>
  );
}

// بررسی اعتبار تاریخ
function isValidDate(value: string | Date) {
  const date = new Date(value);
  return !Number.isNaN(date.getTime());
}

// کامپوننت هدر
export function Header() {
  const router = useRouter();

  const [isAccountOpen, setIsAccountOpen] = useState(false);
  const [user, setUserData] = useState<any>(null);
  const [subData, setSubData] = useState<any>(null);
  const [accountLoaded, setAccountLoaded] = useState(false);

  const dropdownRef = useRef<HTMLDivElement>(null);

  // وضعیت ورود را بعد از بارگذاری کلاینت بررسی می‌کنیم
  const [isLoggedIn, setIsLoggedIn] = useState(false);

  // دریافت و به‌روزرسانی اطلاعات حساب
  const loadAccountData = useCallback(() => {
    const token = getToken();
    const currentUser = getUser();

    setIsLoggedIn(!!token);
    setUserData(currentUser);

    if (!token || !currentUser) {
      setSubData(null);
      setAccountLoaded(true);
      return;
    }

    try {
      const storedSubscription = localStorage.getItem(
        "trademun_subscription"
      );

      if (storedSubscription) {
        const parsedSubscription = JSON.parse(storedSubscription);

        setSubData(
          parsedSubscription &&
            typeof parsedSubscription === "object"
            ? parsedSubscription
            : null
        );
      } else {
        setSubData(null);
      }
    } catch {
      setSubData(null);
    }

    setAccountLoaded(true);
  }, []);

  // بارگذاری اولیه و همگام‌سازی اطلاعات
  useEffect(() => {
    loadAccountData();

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
    setIsAccountOpen(false);

    router.push("/login");
  };

  // بررسی اطلاعات اشتراک
  const hasActiveSubscription =
    subData?.status === "active" &&
    !!subData?.end_date &&
    isValidDate(subData.end_date);

  const subscriptionEndDate = hasActiveSubscription
    ? new Date(subData.end_date)
    : null;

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

                              اشتراک: {getPlanName(subData.plan)} تا{" "}

                              {new Intl.DateTimeFormat("fa-IR").format(
                                subscriptionEndDate!
                              )}
                            </p>
                          ) : (
                            <p className="mt-1 flex items-center gap-1 text-[9px] text-red-400/80">
                              <Clock className="h-3 w-3" />
                              اشتراک: منقضی شده
                            </p>
                          )}

                        </div>
                      </div>

                      {/* دکمه‌های حساب */}
                      <div className="space-y-1.5">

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

                        <Button
                          onClick={handleGoToDashboard}
                          className="h-9 w-full justify-start gap-2 bg-gradient-to-l from-[#c89a49] to-[#e2c17e] text-[12px] font-bold text-[#101827] hover:opacity-90"
                        >
                          <LayoutDashboard className="h-4 w-4" />
                          رفتن به داشبورد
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

                    </div>
                  )}
                </motion.div>
              )}
            </AnimatePresence>
          </div>

          {/* ساعت؛ در موبایل قبل از زنگوله و در دسکتاپ بعد از حساب */}
          <div className="order-first md:order-4">
            <ClockDisplay />
          </div>

        </div>
      </div>
    </header>
  );
}
