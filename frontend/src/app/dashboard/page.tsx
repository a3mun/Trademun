
"use client";

import { useEffect, useState, useMemo, useRef } from "react";
import { useRouter } from "next/navigation";
import { getUser, getToken, removeToken, setUser } from "@/lib/auth";
import { Header } from "@/components/layout/Header";
import { Footer } from "@/components/layout/Footer";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { motion, AnimatePresence } from "framer-motion";
import { InstallAppCard } from "@/components/pwa/InstallAppCard";
import {
  LogOut, CheckCircle2, Pencil, MessageSquare,
  Home, Mail, Lock, User as UserIcon, Crown, Clock, Zap,
  Download, BookOpen, Gift, AlertTriangle, ArrowRight,
  Puzzle, Hourglass, Wallet, CreditCard, History, XCircle,
  Receipt, LayoutDashboard, UserCircle, RefreshCw, Calendar,
  TrendingUp, CalendarDays, Bot, Eye, EyeOff, Trash2
} from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import Link from "next/link";
import { TradingBotDashboardCard } from "@/components/trading-bot/TradingBotDashboardCard";


const getPlanNameFa = (plan: string) => {
  const map: Record<string, string> = {
    free: "پلن آشنایی رایگان",
    "1_month": "اشتراک یک ماهه",
    "3_months": "اشتراک سه ماهه",
    "6_months": "اشتراک شش ماهه",
    "12_months": "اشتراک یک ساله",
    "trading_bot_1_month": "اشتراک یک‌ماهه ربات معامله‌گر",
    "bundle_1_month_bot": "اشتراک یک‌ماهه + دسترسی دمو ربات (۱ ماه)",
    "bundle_3_months_bot": "اشتراک سه‌ماهه + دسترسی دمو ربات (۳ ماه)",
    "bundle_6_months_bot": "اشتراک شش‌ماهه + دسترسی دمو ربات (۶ ماه)",
    "bundle_12_months_bot": "اشتراک یک‌ساله + دسترسی دمو ربات (۱۲ ماه)",
    "نامحدود (مدیر)": "نامحدود (مدیر)",
    refund: "عودت وجه",
    no_change: "بدون تغییر (فقط عودت وجه)",
  };
  return map[plan] || plan || "نامشخص";
};

const getPaymentStatus = (status: string) => {
  switch (status) {
    case "approved":
      return {
        text: "تایید شده",
        color: "text-green-400",
        bg: "bg-green-500/10",
        border: "border-green-500/30",
        icon: CheckCircle2,
      };
    case "pending":
      return {
        text: "در حال بررسی",
        color: "text-yellow-400",
        bg: "bg-yellow-500/10",
        border: "border-yellow-500/30",
        icon: Hourglass,
      };
    case "rejected":
      return {
        text: "رد شده",
        color: "text-red-400",
        bg: "bg-red-500/10",
        border: "border-red-500/30",
        icon: XCircle,
      };
    case "refunded":
      return {
        text: "عودت شده",
        color: "text-purple-400",
        bg: "bg-purple-500/10",
        border: "border-purple-500/30",
        icon: RefreshCw,
      };
    default:
      return {
        text: status,
        color: "text-gray-400",
        bg: "bg-white/5",
        border: "border-white/10",
        icon: History,
      };
  }
};

const getPaymentMethodFa = (method: string | null | undefined) => {
  if (!method) return "—";
  if (method === "zibal") return "درگاه زیبال";
  if (method === "card") return "کارت به کارت";
  if (method === "refund") return "عودت وجه";
  return method;
};

const PENDING_KEY = "trademun_pending_request";
const EXTENSION_VERSION = "7.5.0";
const EXTENSION_UPDATED_AT = "1405/09/12";

type TabKey = "dashboard" | "financial" | "account" | "bot";

export default function DashboardPage() {
  const router = useRouter();

  const [user, setUserData] = useState<any>(null);
  const [sub, setSub] = useState<any>(null);
  const [botSub, setBotSub] = useState<any>(null);
  const [allSubs, setAllSubs] = useState<any[]>([]);
  const [ticketStats, setTicketStats] = useState<any>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [transactions, setTransactions] = useState<any[]>([]);
  const [txLoading, setTxLoading] = useState(true);
  const [subsLoading, setSubsLoading] = useState(true);

  const [activeTab, setActiveTab] = useState<TabKey>("dashboard");
  const [swipeDirection, setSwipeDirection] = useState<1 | -1>(1);

  const [isEditOpen, setIsEditOpen] = useState(false);
  const [newName, setNewName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [editLoading, setEditLoading] = useState(false);
  const [hasPassword, setHasPassword] = useState(false);
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [showRemovePasswordConfirm, setShowRemovePasswordConfirm] = useState(false);

  const [isUserTxDetailOpen, setIsUserTxDetailOpen] = useState(false);
  const [selectedUserTx, setSelectedUserTx] = useState<any>(null);

  const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
  const token = getToken();

  // تشخیص درخواست در حال بررسی
  const hasPendingTransaction = useMemo(() => {
    return transactions.some(
      (tx) => tx.status === "pending" && tx.payment_method !== "refund"
    );
  }, [transactions]);

  const pendingTransaction = useMemo(() => {
    return transactions.find(
      (tx) => tx.status === "pending" && tx.payment_method !== "refund"
    );
  }, [transactions]);

  // کنترل سوایپ
  const touchStartX = useRef<number | null>(null);
  const touchStartY = useRef<number | null>(null);
  const touchEndX = useRef<number | null>(null);
  const touchEndY = useRef<number | null>(null);
  const swipeAllowed = useRef(false);

  const minSwipeDistance = 100;
  const maxVerticalDistance = 70;

  const resetTouch = () => {
    touchStartX.current = null;
    touchStartY.current = null;
    touchEndX.current = null;
    touchEndY.current = null;
    swipeAllowed.current = false;
  };

  useEffect(() => {
    const u = getUser();

    if (!u) {
      router.replace("/login");
      return;
    }

    setUserData(u);
    setNewName(u.full_name || "");
    setNewEmail(u.email || "");

    fetch(`${apiUrl}/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data && data.user) {
          setUser(data.user);
          setUserData(data.user);
          setHasPassword(!!data.user.has_password);
        }
      })
      .catch(console.error);

    fetch(`${apiUrl}/subscription/my`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) => res.json())
      .then((data) => {
        setSub(data.subscription);
        setBotSub(data.trading_bot_subscription || null);

        if (
          data.subscription?.status === "active" &&
          typeof window !== "undefined"
        ) {
          localStorage.removeItem(PENDING_KEY);
        }
      })
      .catch((err) => console.error(err));

    fetch(`${apiUrl}/tickets/stats`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) =>
        res.ok
          ? res.json()
          : {
              open_count: 0,
              closed_count: 0,
              unread_count: 0,
              total_count: 0,
            }
      )
      .then((data) => setTicketStats(data))
      .catch(() =>
        setTicketStats({
          open_count: 0,
          closed_count: 0,
          unread_count: 0,
          total_count: 0,
        })
      );

    fetch(`${apiUrl}/subscription/history`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) => (res.ok ? res.json() : { items: [] }))
      .then((data) => setAllSubs(data.items || []))
      .catch(() => setAllSubs([]))
      .finally(() => setSubsLoading(false));

    fetch(`${apiUrl}/subscription/my-transactions`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) => (res.ok ? res.json() : { items: [] }))
      .then((data) => setTransactions(data.items || []))
      .catch(() => setTransactions([]))
      .finally(() => setTxLoading(false));
  }, [router, apiUrl, token]);

  // به‌روزرسانی وضعیت اشتراک هر ۶۰ ثانیه
  useEffect(() => {
    if (!token) return;

    const refreshSubscription = async () => {
      try {
        const [currentRes, historyRes] = await Promise.all([
          fetch(`${apiUrl}/subscription/my`, {
            headers: { Authorization: `Bearer ${token}` },
            cache: "no-store",
          }),
          fetch(`${apiUrl}/subscription/history`, {
            headers: { Authorization: `Bearer ${token}` },
            cache: "no-store",
          }),
        ]);

        if (currentRes.ok) {
          const currentData = await currentRes.json();
          setSub(currentData.subscription || null);
          setBotSub(currentData.trading_bot_subscription || null);
        }

        if (historyRes.ok) {
          const historyData = await historyRes.json();
          setAllSubs(historyData.items || []);
        }
      } catch {
        // حفظ آخرین وضعیت در صورت خطای موقت شبکه
      }
    };

    const timer = window.setInterval(refreshSubscription, 60000);
    return () => window.clearInterval(timer);
  }, [apiUrl, token]);

  // به‌روزرسانی تراکنش‌ها هر ۳۰ ثانیه
  useEffect(() => {
    if (!token) return;

    const interval = setInterval(() => {
      fetch(`${apiUrl}/subscription/my-transactions`, {
        headers: { Authorization: `Bearer ${token}` },
      })
        .then((res) => (res.ok ? res.json() : { items: [] }))
        .then((data) => setTransactions(data.items || []))
        .catch(() => {});
    }, 30000);

    return () => clearInterval(interval);
  }, [apiUrl, token]);

  const handleLogout = () => {
    removeToken();
    router.replace("/login");
  };

  const handleDownload = async () => {
    if (!token) {
      setDownloadError("لطفاً ابتدا وارد حساب کاربری خود شوید.");
      return;
    }

    try {
      const res = await fetch(`${apiUrl}/extension/download`, {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });

      if (!res.ok) {
        const data = await res.json();
        setDownloadError(
          data.detail || "برای دانلود افزونه، نیاز به اشتراک حرفه‌ای (Pro) دارید."
        );
        return;
      }

      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");

      a.href = url;
      a.download = "trademun-extension.zip";
      a.click();

      window.URL.revokeObjectURL(url);
    } catch {
      setDownloadError("خطا در ارتباط با سرور");
    }
  };

  const handleUpdateProfile = async () => {
    if (!newName || newName.length < 2) {
      return alert("نام باید حداقل ۲ حرف باشد");
    }

    if (newPassword) {
      if (newPassword.length < 6) {
        return alert("رمز جدید باید حداقل ۶ حرف باشد");
      }

      if (newPassword !== confirmPassword) {
        return alert("رمز جدید و تکرار آن مطابقت ندارند");
      }
    }

    setEditLoading(true);

    try {
      const res = await fetch(`${apiUrl}/auth/me`, {
        method: "PUT",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          full_name: newName,
          email: newEmail || undefined,
          new_password: newPassword || undefined,
        }),
      });

      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.detail || "خطا در ذخیره");
      }

      setUser(data.user);
      setUserData(data.user);
      setHasPassword(!!data.user.has_password);
      setIsEditOpen(false);
      setNewPassword("");
      setConfirmPassword("");
      setShowNewPassword(false);
      setShowConfirmPassword(false);
      setShowRemovePasswordConfirm(false);
    } catch (err: any) {
      alert(err.message);
    } finally {
      setEditLoading(false);
    }
  };

  const handleRemovePassword = async () => {
    setEditLoading(true);

    try {
      const res = await fetch(`${apiUrl}/auth/password`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        throw new Error(data.detail || "حذف رمز عبور انجام نشد");
      }

      setHasPassword(false);
      setNewPassword("");
      setConfirmPassword("");
      setShowNewPassword(false);
      setShowConfirmPassword(false);
      setShowRemovePasswordConfirm(false);

      if (user) {
        setUser({ ...user, has_password: false });
        setUserData({ ...user, has_password: false });
      }
    } catch (err: any) {
      alert(err.message || "خطا در حذف رمز عبور");
    } finally {
      setEditLoading(false);
    }
  };

  const subStatus = useMemo(() => {
    if (!sub) {
      return { active: false, text: "نامشخص", daysLeft: null };
    }

    const now = new Date();
    const startDate = sub.start_date ? new Date(sub.start_date) : null;
    const endDate = sub.end_date ? new Date(sub.end_date) : null;
    const isExpired = endDate ? endDate.getTime() <= now.getTime() : false;

    const isReserved =
      !isExpired &&
      (sub.status === "reserved" ||
        (startDate !== null && startDate.getTime() > now.getTime()));

    if (isReserved) {
      const daysUntilStart = startDate
        ? Math.max(
            0,
            Math.ceil(
              (startDate.getTime() - now.getTime()) / (1000 * 60 * 60 * 24)
            )
          )
        : null;

      return {
        active: false,
        text: "در انتظار شروع",
        daysLeft: daysUntilStart,
      };
    }

    if (sub.status === "active" && !isExpired) {
      const daysLeft = endDate
        ? Math.ceil(
            (endDate.getTime() - now.getTime()) / (1000 * 60 * 60 * 24)
          )
        : null;

      return { active: true, text: "فعال", daysLeft };
    }

    return { active: false, text: "منقضی", daysLeft: 0 };
  }, [sub]);

  const { activeSubs, reservedSubs, expiredSubs } = useMemo(() => {
    const now = new Date();
    const active: any[] = [];
    const reserved: any[] = [];
    const expired: any[] = [];

    allSubs.forEach((s) => {
      const endDate = s.end_date ? new Date(s.end_date) : null;
      const startDate = s.start_date ? new Date(s.start_date) : null;
      const isExpired = !!endDate && endDate.getTime() <= now.getTime();

      const isReserved =
        !isExpired &&
        (s.status === "reserved" ||
          (startDate !== null && startDate.getTime() > now.getTime()));

      if (isExpired || s.status === "expired") {
        expired.push(s);
      } else if (isReserved) {
        reserved.push(s);
      } else if (s.status === "active") {
        active.push(s);
      } else {
        expired.push(s);
      }
    });

    return {
      activeSubs: active,
      reservedSubs: reserved,
      expiredSubs: expired,
    };
  }, [allSubs]);

  // شروع لمس: اگر کاربر روی فرم یا کنترل تعاملی است، سوایپ غیرفعال می‌شود.
  const handleTouchStart = (e: React.TouchEvent<HTMLDivElement>) => {
    const target = e.target;

    if (!(target instanceof HTMLElement)) {
      resetTouch();
      return;
    }

    const interactiveElement = target.closest(
      [
        "input",
        "textarea",
        "select",
        "button",
        "a",
        "[role='button']",
        "[role='dialog']",
        "[contenteditable='true']",
        "[data-no-swipe]",
      ].join(",")
    );

    if (
      interactiveElement ||
      isEditOpen ||
      isUserTxDetailOpen ||
      downloadError
    ) {
      resetTouch();
      return;
    }

    const touch = e.touches[0];

    if (!touch) {
      resetTouch();
      return;
    }

    touchStartX.current = touch.clientX;
    touchStartY.current = touch.clientY;
    touchEndX.current = touch.clientX;
    touchEndY.current = touch.clientY;
    swipeAllowed.current = true;
  };

  // ثبت موقعیت لمس در حین حرکت
  const handleTouchMove = (e: React.TouchEvent<HTMLDivElement>) => {
    if (!swipeAllowed.current) return;

    const touch = e.touches[0];

    if (!touch) return;

    touchEndX.current = touch.clientX;
    touchEndY.current = touch.clientY;
  };

  // تشخیص سوایپ فقط در صورت حرکت افقی واضح
  const handleTouchEnd = (e: React.TouchEvent<HTMLDivElement>) => {
    if (
      !swipeAllowed.current ||
      touchStartX.current === null ||
      touchStartY.current === null
    ) {
      resetTouch();
      return;
    }

    const touch = e.changedTouches[0];

    const endX = touch?.clientX ?? touchEndX.current;
    const endY = touch?.clientY ?? touchEndY.current;

    if (endX === null || endY === null) {
      resetTouch();
      return;
    }

    const deltaX = touchStartX.current - endX;
    const deltaY = Math.abs(touchStartY.current - endY);

    const isHorizontalSwipe =
      Math.abs(deltaX) >= minSwipeDistance &&
      deltaY <= maxVerticalDistance &&
      Math.abs(deltaX) > deltaY * 1.5;

    if (isHorizontalSwipe) {
      const tabs: TabKey[] = ["dashboard", "financial", "account"];
      const currentIndex = tabs.indexOf(activeTab);

      if (deltaX > 0 && currentIndex > 0) {
        setSwipeDirection(-1);
        setActiveTab(tabs[currentIndex - 1]);
      } else if (deltaX < 0 && currentIndex < tabs.length - 1) {
        setSwipeDirection(1);
        setActiveTab(tabs[currentIndex + 1]);
      }
    }

    resetTouch();
  };

  if (!user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#030712] text-white">
        <div className="h-10 w-10 animate-spin rounded-full border-b-2 border-t-2 border-[#d6ad60]" />
      </div>
    );
  }

  const displayName = user.full_name || user.phone;

  const slideVariants = {
    enter: (dir: number) => ({
      x: dir > 0 ? 60 : -60,
      opacity: 0,
    }),
    center: { x: 0, opacity: 1 },
    exit: (dir: number) => ({
      x: dir > 0 ? -60 : 60,
      opacity: 0,
    }),
  };

  const slideTransition = {
    duration: 0.28,
    ease: [0.32, 0.72, 0, 1] as [number, number, number, number],
    opacity: { duration: 0.2 },
  };

  return (
    <div data-responsive-scope="dashboard" className="relative isolate flex min-h-screen min-w-0 flex-col overflow-hidden bg-[#030712] text-white">
      <Header />

      <main className="container mx-auto w-full min-w-0 max-w-6xl flex-1 space-y-5 px-4 py-5 sm:space-y-6 sm:px-6 sm:py-7 lg:px-8">
        {/* هدر خوش‌آمدگویی */}
        <motion.div
          initial={{ opacity: 0, y: -16 }}
          animate={{ opacity: 1, y: 0 }}
          className="relative overflow-hidden rounded-2xl border border-[#d6ad60]/14 bg-[#111a24] px-4 py-4 shadow-[0_8px_24px_rgba(0,0,0,0.20)] sm:px-5 sm:py-5"
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -left-8 -top-20 h-64 w-64 rounded-full border border-[#d6ad60]/10 shadow-[0_0_0_24px_rgba(214,173,96,0.025),0_0_0_52px_rgba(214,173,96,0.018)]"
          />

          <div className="relative z-10 flex items-center justify-between gap-4">
            <div className="flex min-w-0 flex-1 items-center gap-4">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl border border-[#e7c77e]/35 bg-[#242a30] text-xl font-black text-[#f0d493] shadow-sm sm:h-12 sm:w-12 sm:text-xl">
                {(displayName || "ت").toString().trim().charAt(0)}
              </div>

              <div className="min-w-0">
                <p className="mb-1.5 text-[10px] font-bold tracking-[0.22em] text-[#d6ad60] sm:text-xs">
                  حساب کاربری
                </p>
                <h1 className="truncate text-lg font-bold tracking-tight text-white sm:text-2xl">
                  {displayName}
                </h1>
                <p className="mt-1.5 hidden text-xs text-slate-400 sm:block">
                  به تریدمون خوش آمدید
                </p>
              </div>
            </div>

            <div className="relative z-10 flex shrink-0 gap-2">
              <Link href="/">
                <Button
                  variant="outline"
                  size="icon"
                  className="h-10 w-10 rounded-xl border-white/10 bg-white/[0.06] text-gray-200 shadow-lg backdrop-blur hover:border-[#d6ad60]/40 hover:bg-white/10 sm:h-11 sm:w-11"
                >
                  <Home className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
                </Button>
              </Link>

              <Button
                variant="destructive"
                size="icon"
                onClick={handleLogout}
                className="h-10 w-10 rounded-xl shadow-lg sm:h-11 sm:w-11"
              >
                <LogOut className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
              </Button>
            </div>
          </div>
        </motion.div>

        {/* هشدار در انتظار تایید */}
        <AnimatePresence>
          {hasPendingTransaction && (
            <motion.div
              initial={{ opacity: 0, y: -8, height: 0 }}
              animate={{ opacity: 1, y: 0, height: "auto" }}
              exit={{ opacity: 0, y: -8, height: 0 }}
              className="overflow-hidden"
            >
              <div className="flex items-start gap-2.5 rounded-xl border border-yellow-500/20 bg-yellow-500/5 p-3 sm:gap-3 sm:rounded-2xl sm:p-4">
                <div className="shrink-0 rounded-lg bg-yellow-500/10 p-1.5 sm:p-2">
                  <Hourglass className="h-4 w-4 animate-pulse text-yellow-500 sm:h-5 sm:w-5" />
                </div>

                <div className="flex-1">
                  <p className="text-xs font-bold text-yellow-500 sm:text-sm">
                    درخواست اشتراک شما در حال بررسی است
                  </p>
                  <p className="mt-0.5 text-[10px] leading-relaxed text-gray-400 sm:mt-1 sm:text-[11px]">
                    {pendingTransaction?.payment_method === "zibal"
                      ? "پرداخت شما در درگاه در حال بررسی است و حداکثر ۱۵ دقیقه دیگه وضعیت آن مشخص می‌شه."
                      : "تیم پشتیبانی ظرف ۲۴ ساعت آینده درخواست شما را بررسی می‌کند."}
                  </p>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* تب‌ها */}
        <div role="tablist" aria-label="بخش‌های داشبورد" className="grid grid-cols-2 gap-1.5 rounded-2xl border border-white/[0.09] bg-[#0c141e]/90 p-2 shadow-[0_5px_16px_rgba(0,0,0,0.16)] backdrop-blur-xl sm:grid-cols-4 sm:gap-2.5 sm:p-2.5">
          <div className="col-span-2 grid grid-cols-2 gap-1.5 sm:col-span-3 sm:grid-cols-3 sm:gap-2.5">
          {[
            { id: "dashboard", label: "داشبورد", icon: LayoutDashboard },
            { id: "financial", label: "مالی", icon: Receipt },
            { id: "account", label: "حساب کاربری", icon: UserCircle },
          ].map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            const tabsArr: TabKey[] = ["dashboard", "financial", "account", "bot"];
            const currentIndex = tabsArr.indexOf(activeTab);
            const tabIndex = tabsArr.indexOf(tab.id as TabKey);

            return (
              <button
                type="button"
                role="tab"
                id={`dashboard-tab-${tab.id}`}
                aria-selected={isActive}
                aria-controls={`dashboard-panel-${tab.id}`}
                key={tab.id}
                onClick={() => {
                  setSwipeDirection(tabIndex > currentIndex ? 1 : -1);
                  setActiveTab(tab.id as TabKey);
                }}
                className={`flex min-h-11 items-center justify-center gap-2 rounded-xl px-2 py-3 text-[11px] font-bold transition-all duration-300 sm:min-h-12 sm:px-3 sm:text-[13px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60] focus-visible:ring-offset-2 focus-visible:ring-offset-[#0c141e] ${
                  isActive
                    ? "bg-[#c6a15b] text-[#111720] shadow-[0_3px_10px_rgba(0,0,0,0.18)]"
                    : "text-slate-400 hover:bg-white/[0.07] hover:text-white"
                }`}
              >
                <Icon className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
                <span>{tab.label}</span>
              </button>
            );
          })}
          </div>
          <button
            type="button"
            role="tab"
            id="dashboard-tab-bot"
            aria-selected={activeTab === "bot"}
            aria-controls="dashboard-panel-bot"
            onClick={() => { setSwipeDirection(1); setActiveTab("bot"); }}
            className={`col-span-2 flex min-h-11 items-center justify-center gap-2 rounded-xl px-2 py-3 text-[11px] font-bold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60] sm:col-span-1 sm:min-h-12 sm:px-3 sm:text-[13px] ${activeTab === "bot" ? "bg-[#c6a15b] text-[#111720]" : "border border-[#d6ad60]/25 bg-[#d6ad60]/[0.07] text-[#e2c17e] hover:bg-[#d6ad60]/[0.13]"}`}
          >
            <Bot className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
            <span>ربات معامله‌گر</span>
          </button>
        </div>

        {/* محتوای تب‌ها */}
        <div
          onTouchStart={handleTouchStart}
          onTouchMove={handleTouchMove}
          onTouchEnd={handleTouchEnd}
          onTouchCancel={resetTouch}
          className="touch-pan-y"
        >
          <AnimatePresence
            mode="wait"
            custom={swipeDirection}
            initial={false}
          >
            {/* تب داشبورد */}
            {activeTab === "dashboard" && (
              <motion.div
                role="tabpanel"
                id="dashboard-panel-dashboard"
                aria-labelledby="dashboard-tab-dashboard"
                tabIndex={0}
                key="dashboard"
                custom={swipeDirection}
                variants={slideVariants}
                initial="enter"
                animate="center"
                exit="exit"
                transition={slideTransition}
                className="space-y-4 sm:space-y-5"
              >
                {/* خلاصه وضعیت و دسترسی‌های پرتکرار */}
                <section aria-label="خلاصه حساب کاربری" className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <Link href="/subscription" className="group flex min-h-[104px] items-center gap-3 rounded-2xl border border-[#d6ad60]/15 bg-[#111a24] p-4 transition-colors hover:border-[#d6ad60]/35 hover:bg-[#141f2a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60]">
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#d6ad60]/15 bg-[#d6ad60]/[0.07] text-[#d6ad60]"><Crown className="h-5 w-5" /></span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[10px] text-slate-400">وضعیت اشتراک</span>
                      <span className="mt-1 block text-sm font-bold text-white">{sub ? `${subStatus.text}${reservedSubs.length > 0 ? " (دارای رزرو)" : ""}` : "بدون اشتراک ثبت‌شده"}</span>
                      <span className="mt-1 block text-[10px] text-slate-500">
                        {subStatus.active && subStatus.daysLeft != null
                          ? `${subStatus.daysLeft} روز باقی‌مانده`
                          : subStatus.text === "در انتظار شروع"
                          ? "اشتراک رزروشده شما هنوز شروع نشده است"
                          : "مشاهده پلن‌ها و جزئیات دسترسی"}
                      </span>
                    </span>
                    <ArrowRight className="h-4 w-4 shrink-0 text-slate-500 transition-transform group-hover:-translate-x-1" />
                  </Link>

                  <button type="button" onClick={() => { setSwipeDirection(1); setActiveTab("bot"); }} className="group flex min-h-[104px] items-center gap-3 rounded-2xl border border-[#d6ad60]/20 bg-[#111a24] p-4 text-right transition-colors hover:border-[#d6ad60]/40 hover:bg-[#141f2a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60]">
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#d6ad60]/15 bg-[#d6ad60]/[0.07] text-[#d6ad60]"><Bot className="h-5 w-5" /></span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[10px] text-slate-400">اشتراک ربات معامله‌گر</span>
                      <span className="mt-1 block text-sm font-bold text-white">
                        {user?.is_admin ? "دسترسی مدیر" : botSub?.active ? "فعال" : sub?.status === "active" && sub?.plan !== "free" ? "آماده فعال‌سازی" : "نیازمند اشتراک حرفه‌ای"}
                      </span>
                      <span className="mt-1 block text-[10px] text-slate-500">
                        {botSub?.active && botSub?.end_date
                          ? "فعال تا " + new Date(botSub.end_date).toLocaleDateString("fa-IR-u-nu-latn") + (sub?.status === "active" && sub?.plan !== "free" ? "" : " · تمدید با اشتراک حرفه‌ای")
                          : sub?.status === "active" && sub?.plan !== "free"
                            ? "فعال‌سازی نسخه دمو · ۳۰ روز"
                            : "انتخاب پلن حرفه‌ای و افزودن ربات"}
                      </span>
                    </span>
                    <ArrowRight className="h-4 w-4 shrink-0 text-slate-500 transition-transform group-hover:-translate-x-1" />
                  </button>

                  <Link href="/dashboard/tickets" className="group flex min-h-[104px] items-center gap-3 rounded-2xl border border-white/[0.08] bg-[#101923] p-4 transition-colors hover:border-[#d6ad60]/25 hover:bg-[#141f2a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60]">
                    <span className="relative flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-white/10 bg-white/[0.04] text-[#d6ad60]">
                      <MessageSquare className="h-5 w-5" />
                      {ticketStats?.unread_count > 0 && <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-500 px-1 text-[9px] font-bold text-white">{ticketStats.unread_count}</span>}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[10px] text-slate-400">پشتیبانی</span>
                      <span className="mt-1 block text-sm font-bold text-white">{ticketStats ? `${ticketStats.open_count || 0} درخواست باز` : "در حال دریافت وضعیت"}</span>
                      <span className="mt-1 block text-[10px] text-slate-500">
                        {ticketStats?.unread_count > 0 ? `${ticketStats.unread_count} پیام خوانده‌نشده` : "مشاهده و پیگیری درخواست‌ها"}
                      </span>
                    </span>
                    <ArrowRight className="h-4 w-4 shrink-0 text-slate-500 transition-transform group-hover:-translate-x-1" />
                  </Link>

                  <button type="button" onClick={() => { setSwipeDirection(1); setActiveTab("financial"); }} className="group flex min-h-[104px] items-center gap-3 rounded-2xl border border-white/[0.08] bg-[#101923] p-4 text-right transition-colors hover:border-[#d6ad60]/25 hover:bg-[#141f2a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60]">
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-white/10 bg-white/[0.04] text-[#d6ad60]"><Receipt className="h-5 w-5" /></span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[10px] text-slate-400">تراکنش‌های مالی</span>
                      <span className="mt-1 block text-sm font-bold text-white">{txLoading ? "در حال دریافت..." : `${transactions.length} تراکنش`}</span>
                      <span className="mt-1 block text-[10px] text-slate-500">{hasPendingTransaction ? "یک درخواست در انتظار بررسی است" : "مشاهده پرداخت‌ها و سوابق"}</span>
                    </span>
                    <ArrowRight className="h-4 w-4 shrink-0 text-slate-500 transition-transform group-hover:-translate-x-1" />
                  </button>
                </section>

                {/* بنر اشتراک */}
                {sub && (
                  <div className="relative overflow-hidden rounded-2xl border border-[#d6ad60]/16 bg-[#111a24] p-4 shadow-[0_8px_24px_rgba(0,0,0,0.18)] sm:p-5">
                    <div className="absolute -right-10 -top-10 p-4 opacity-5" />

                    <div className="relative z-10 flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center sm:gap-4">
                      <div className="flex items-center gap-2.5 sm:gap-3">
                        <div className="shrink-0 rounded-xl border border-[#d6ad60]/14 bg-[#d6ad60]/[0.07] p-2.5 sm:p-3">
                          {sub.plan === "free" ? (
                            <Gift className="h-5 w-5 text-[#d6ad60] sm:h-6 sm:w-6" />
                          ) : (
                            <Crown className="h-5 w-5 text-[#d6ad60] sm:h-6 sm:w-6" />
                          )}
                        </div>

                        <div>
                          <div className="flex items-center gap-2">
                            <h2 className="text-sm font-bold text-white sm:text-base">
                              {getPlanNameFa(sub.plan)}
                            </h2>

                            <span
                              className={`inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[9px] font-bold sm:px-2 sm:text-[10px] ${
                                subStatus.active
                                  ? "border border-green-500/20 bg-green-500/10 text-green-400"
                                  : subStatus.text === "در انتظار شروع"
                                  ? "border border-yellow-500/20 bg-yellow-500/10 text-yellow-400"
                                  : "border border-red-500/20 bg-red-500/10 text-red-400"
                              }`}
                            >
                              <span
                                className={`h-1 w-1 rounded-full sm:h-1.5 sm:w-1.5 ${
                                  subStatus.active
                                    ? "animate-pulse bg-green-500"
                                    : subStatus.text === "در انتظار شروع"
                                    ? "bg-yellow-500"
                                    : "bg-red-500"
                                }`}
                              />
                              {subStatus.text}
                            </span>
                          </div>

                          <div className="mt-1 flex flex-wrap items-center gap-2 text-[10px] text-gray-400 sm:mt-1.5 sm:gap-3 sm:text-[11px]">
                            <span className="flex items-center gap-1">
                              <Calendar className="h-2.5 w-2.5 sm:h-3 sm:w-3" />
                              شروع:{" "}
                              {sub.start_date
                                ? new Date(sub.start_date).toLocaleDateString("fa-IR")
                                : "—"}
                            </span>

                            <span className="flex items-center gap-1">
                              <CalendarDays className="h-2.5 w-2.5 sm:h-3 sm:w-3" />
                              پایان:{" "}
                              {sub.end_date
                                ? new Date(sub.end_date).toLocaleDateString("fa-IR")
                                : "نامحدود"}
                            </span>

                            {subStatus.daysLeft != null && subStatus.daysLeft > 0 && (
                              <span className="flex items-center gap-1 font-bold text-[#d6ad60]">
                                <TrendingUp className="h-2.5 w-2.5 sm:h-3 sm:w-3" />
                                {subStatus.daysLeft} روز
                              </span>
                            )}
                          </div>
                        </div>
                      </div>

                      <Link href="/subscription" className="w-full sm:w-auto sm:min-w-[130px]">
                        <Button className="h-10 w-full gap-2 bg-[#c6a15b] px-5 text-sm font-bold text-[#030712] shadow-none hover:bg-[#d0ad6c] sm:h-11">
                          <Zap className="h-4 w-4" />
                          {subStatus.active
                            ? "تمدید اشتراک"
                            : subStatus.text === "در انتظار شروع"
                            ? "مشاهده اشتراک"
                            : "خرید اشتراک"}
                        </Button>
                      </Link>
                    </div>
                  </div>
                )}

                {/* کارت افزونه */}
                <div className="group relative overflow-hidden rounded-2xl border border-white/[0.09] bg-[#101923] p-4 shadow-[0_6px_20px_rgba(0,0,0,0.16)] sm:p-5">
                  <div className="pointer-events-none absolute right-0 top-0 h-40 w-40 rounded-bl-full bg-[#d6ad60]/[0.035] blur-2xl" />

                  <div className="relative flex flex-col items-start justify-between gap-3 sm:gap-4 md:flex-row md:items-center">
                    <div className="flex w-full items-start gap-2.5 sm:gap-3 md:min-w-0 md:flex-1">
                      <div className="shrink-0 rounded-xl border border-[#d6ad60]/14 bg-[#d6ad60]/[0.07] p-2 text-[#d6ad60] sm:p-3">
                        <Puzzle className="h-4 w-4 sm:h-6 sm:w-6" />
                      </div>

                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="text-xs font-bold text-white sm:text-base">
                            افزونه کروم تریدمون
                          </p>
                        </div>

                        <p className="mt-1 text-[10px] leading-relaxed text-gray-400 sm:text-xs">
                          تحلیل لحظه‌ای <b className="text-gray-200">XAU/USD</b> در صرافی‌های دریا گلد و آلفا گلد.
                        </p>

                        <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[8px] text-gray-500 sm:mt-2 sm:text-[10px]">
                          <span className="inline-flex items-center gap-1.5">
                            <span className="rounded border border-[#d6ad60]/14 bg-[#d6ad60]/[0.07] px-1.5 py-0.5 font-mono text-[9px] font-bold text-[#d6ad60] sm:px-2 sm:text-[10px]">
                              v.{EXTENSION_VERSION}
                            </span>
                            <span className="text-gray-500">نسخه</span>
                          </span>

                          <span className="text-gray-700">·</span>

                          <span className="inline-flex items-center gap-1.5">
                            <span className="rounded border border-white/10 bg-white/5 px-1.5 py-0.5 font-mono text-[9px] font-bold text-gray-400 sm:px-2 sm:text-[10px]">
                              {EXTENSION_UPDATED_AT}
                            </span>
                            <span className="text-gray-500">آخرین آپدیت</span>
                          </span>
                        </div>
                      </div>
                    </div>

                    <div className="flex w-full flex-row gap-2 md:w-auto md:shrink-0">
                      <Link href="/extension/guide" className="flex-1 md:flex-none">
                        <Button
                          variant="outline"
                          className="h-9 w-full gap-1.5 whitespace-nowrap border-white/10 px-3 text-[11px] text-gray-300 hover:border-[#d6ad60]/40 hover:bg-white/5 sm:h-10 sm:gap-2 sm:px-4 sm:text-sm md:w-auto"
                        >
                          <BookOpen className="h-3.5 w-3.5 shrink-0 sm:h-4 sm:w-4" />
                          راهنما
                        </Button>
                      </Link>

                      <Button
                        onClick={handleDownload}
                        className="h-9 w-full flex-1 gap-1.5 whitespace-nowrap bg-[#c6a15b] px-3 text-[11px] font-bold text-[#030712] shadow-none hover:bg-[#d0ad6c] sm:h-10 sm:gap-2 sm:px-4 sm:text-sm md:w-auto md:flex-none"
                      >
                        <Download className="h-3.5 w-3.5 shrink-0 sm:h-4 sm:w-4" />
                        دانلود
                      </Button>
                    </div>
                  </div>
                </div>

                {/* کارت نصب اپ */}
                <InstallAppCard />
              </motion.div>
            )}

            {/* تب مالی */}
            {activeTab === "bot" && (
              <motion.div
                role="tabpanel"
                id="dashboard-panel-bot"
                aria-labelledby="dashboard-tab-bot"
                tabIndex={0}
                key="bot"
                custom={swipeDirection}
                variants={slideVariants}
                initial="enter"
                animate="center"
                exit="exit"
                transition={slideTransition}
                className="space-y-4 sm:space-y-5"
              >
                <section className="rounded-2xl border border-white/[0.08] bg-[#101923] p-4 sm:p-5">
                  <h2 className="text-base font-black text-white">قابلیت‌های تریدمون</h2>
                  <p className="mt-1 text-xs leading-6 text-slate-400">وضعیت دسترسی و میان‌بر ابزارهای اصلی حساب شما در یک نگاه.</p>
                  <div className="mt-4">
                    <TradingBotDashboardCard
                      subscriptionStatus={user?.is_admin ? "دسترسی نامحدود مدیر" : botSub?.active ? "فعال" : botSub?.status === "reserved" ? "رزرو شده" : botSub?.status === "expired" ? "منقضی شده" : botSub?.status === "not_purchased" ? "خریداری نشده" : "نامشخص"}
                      subscriptionStartDate={botSub?.status === "reserved" ? botSub?.start_date || null : null}
                      subscriptionEndDate={botSub?.end_date || null}
                      subscriptionActive={user?.is_admin === true || botSub?.active === true}
                    />
                  </div>
                  <div className="mt-3 flex flex-col gap-3 rounded-2xl border border-white/[0.08] bg-[#0b1620] p-4 sm:flex-row sm:items-center">
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-sky-400/20 bg-sky-400/[0.06] text-sky-200"><Puzzle className="h-5 w-5" /></span>
                    <div className="min-w-0 flex-1">
                      <h3 className="text-sm font-bold text-white">افزونه مرورگر تریدمون</h3>
                      <p className="mt-1 text-[11px] leading-6 text-slate-400">دسترسی سریع به ابزارهای تحلیل تریدمون از مرورگر؛ وضعیت دریافت و نصب از بخش افزونه‌ها قابل پیگیری است.</p>
                    </div>
                    <button type="button" onClick={handleDownload} className="min-h-10 shrink-0 rounded-xl border border-white/15 px-4 text-xs font-bold text-slate-200 transition-colors hover:bg-white/[0.06]">دریافت افزونه</button>
                  </div>
                </section>
              </motion.div>
            )}

            {activeTab === "financial" && (
              <motion.div
                role="tabpanel"
                id="dashboard-panel-financial"
                aria-labelledby="dashboard-tab-financial"
                tabIndex={0}
                key="financial"
                custom={swipeDirection}
                variants={slideVariants}
                initial="enter"
                animate="center"
                exit="exit"
                transition={slideTransition}
                className="grid grid-cols-1 gap-4 sm:gap-5 lg:grid-cols-2"
              >
                {/* ستون تراکنش‌ها */}
                <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 shadow-[0_6px_20px_rgba(0,0,0,0.16)] sm:p-5">
                  <div className="mb-3 flex items-center justify-between sm:mb-4">
                    <h2 className="font-display flex items-center gap-2 text-sm font-semibold text-white sm:text-base">
                      <Receipt className="h-4 w-4 text-[#d6ad60] sm:h-5 sm:w-5" />
                      تراکنش‌های مالی
                    </h2>

                    <span className="rounded-full border border-white/10 bg-white/5 px-1.5 py-0.5 text-[9px] text-gray-500 sm:px-2 sm:text-[10px]">
                      {transactions.length}
                    </span>
                  </div>

                  {txLoading ? (
                    <div className="flex justify-center py-6 sm:py-8">
                      <div className="h-5 w-5 animate-spin rounded-full border-b-2 border-t-2 border-[#d6ad60] sm:h-6 sm:w-6" />
                    </div>
                  ) : transactions.length === 0 ? (
                    <div className="rounded-2xl border border-white/[0.08] bg-[#09131d] py-6 text-center sm:py-8">
                      <History className="mx-auto mb-2 h-7 w-7 text-gray-600 sm:h-8 sm:w-8" />
                      <p className="text-xs text-gray-400 sm:text-sm">
                        هنوز تراکنشی ثبت نکرده‌اید.
                      </p>
                    </div>
                  ) : (
                    <div className="max-h-[500px] space-y-1.5 overflow-y-auto pr-1 sm:space-y-2">
                      {transactions.map((tx: any) => {
                        const st = getPaymentStatus(tx.status);
                        const StatusIcon = st.icon;
                        const MethodIcon =
                          tx.payment_method === "zibal"
                            ? Wallet
                            : tx.payment_method === "refund"
                            ? RefreshCw
                            : CreditCard;

                        const isRefund =
                          tx.payment_method === "refund" || tx.plan === "refund";

                        const cardBg = isRefund
                          ? "border-purple-500/20 bg-purple-500/5"
                          : "border-white/5 bg-black/20 hover:border-[#d6ad60]/14";

                        return (
                          <div
                            key={tx.id}
                            className={`flex cursor-pointer items-center justify-between gap-2 rounded-xl border p-2.5 transition-colors sm:gap-3 sm:p-3 ${cardBg}`}
                            onClick={() => {
                              setSelectedUserTx(tx);
                              setIsUserTxDetailOpen(true);
                            }}
                          >
                            <div className="flex min-w-0 flex-1 items-center gap-2 sm:gap-3">
                              <div
                                className={`shrink-0 rounded-lg p-1.5 sm:p-2 ${
                                  isRefund
                                    ? "bg-purple-500/10"
                                    : st.bg + " " + st.border
                                }`}
                              >
                                <StatusIcon
                                  className={`h-3.5 w-3.5 sm:h-4 sm:w-4 ${
                                    isRefund ? "text-purple-400" : st.color
                                  }`}
                                />
                              </div>

                              <div className="min-w-0 flex-1">
                                <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
                                  <p
                                    className={`text-[11px] font-bold sm:text-xs ${
                                      isRefund ? "text-purple-400" : "text-white"
                                    }`}
                                  >
                                    {getPlanNameFa(tx.plan)}
                                  </p>

                                  <span
                                    className={`rounded-full px-1 py-0.5 text-[8px] font-bold sm:px-1.5 sm:text-[9px] ${
                                      isRefund
                                        ? "border-purple-500/20 bg-purple-500/10 text-purple-400"
                                        : st.bg + " " + st.color + " " + st.border
                                    }`}
                                  >
                                    {st.text}
                                  </span>
                                </div>

                                {isRefund && (
                                  <p className="mt-1 text-[9px] font-medium text-purple-300">
                                    {tx.stage_label ||
                                      (tx.source === "refund_request"
                                        ? "درخواست عودت وجه توسط کاربر"
                                        : "عودت وجه توسط مدیر")}
                                  </p>
                                )}

                                <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[9px] text-gray-400 sm:mt-1 sm:gap-3 sm:text-[10px]">
                                  <span className="flex items-center gap-1">
                                    <MethodIcon className="h-2.5 w-2.5 sm:h-3 sm:w-3" />
                                    {getPaymentMethodFa(tx.payment_method)}
                                  </span>

                                  <span className="flex items-center gap-1">
                                    <Clock className="h-2.5 w-2.5 sm:h-3 sm:w-3" />
                                    {new Date(tx.created_at).toLocaleDateString("fa-IR")}
                                  </span>
                                </div>
                              </div>
                            </div>

                            <div className="shrink-0 text-left">
                              <p
                                className={`text-[11px] font-bold sm:text-sm ${
                                  isRefund ? "text-purple-400" : "text-white"
                                }`}
                                dir="ltr"
                              >
                                {(tx.amount || 0).toLocaleString("fa-IR")}
                                <span className="mr-1 text-[8px] text-gray-400 sm:text-[10px]">
                                  ت
                                </span>
                              </p>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                {/* ستون تاریخچه اشتراک */}
                <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 shadow-[0_6px_20px_rgba(0,0,0,0.16)] sm:p-5">
                  <h2 className="font-display mb-3 flex items-center gap-2 text-sm font-semibold text-white sm:mb-4 sm:text-base">
                    <Crown className="h-4 w-4 text-[#d6ad60] sm:h-5 sm:w-5" />
                    تاریخچه اشتراک
                  </h2>

                  {subsLoading ? (
                    <div className="flex justify-center py-6 sm:py-8">
                      <div className="h-5 w-5 animate-spin rounded-full border-b-2 border-t-2 border-[#d6ad60] sm:h-6 sm:w-6" />
                    </div>
                  ) : allSubs.length === 0 ? (
                    <div className="rounded-2xl border border-white/[0.08] bg-[#09131d] py-8 text-center">
                      <Crown className="mx-auto mb-2 h-8 w-8 text-gray-600 sm:h-10 sm:w-10" />
                      <p className="mb-3 text-xs text-gray-400">
                        هنوز اشتراکی نخریده‌اید.
                      </p>
                      <Link href="/subscription">
                        <Button className="h-9 gap-2 bg-[#c6a15b] text-xs font-bold text-[#030712] hover:bg-[#d0ad6c]">
                          <Zap className="h-3.5 w-3.5" />
                          خرید اشتراک
                        </Button>
                      </Link>
                    </div>
                  ) : (
                    <div className="max-h-[500px] space-y-3 overflow-y-auto pr-1 sm:space-y-4">
                      {/* اشتراک‌های فعال */}
                      {activeSubs.length > 0 && (
                        <div>
                          <h3 className="mb-1.5 flex items-center gap-1.5 text-[10px] font-bold text-green-400 sm:mb-2 sm:text-xs">
                            <CheckCircle2 className="h-3 w-3 sm:h-3.5 sm:w-3.5" />
                            فعال ({activeSubs.length})
                          </h3>

                          <div className="space-y-1.5 sm:space-y-2">
                            {activeSubs.map((s: any) => {
                              const endDate = s.end_date
                                ? new Date(s.end_date)
                                : null;

                              const daysLeft = endDate
                                ? Math.ceil(
                                    (endDate.getTime() - new Date().getTime()) /
                                      (1000 * 60 * 60 * 24)
                                  )
                                : null;

                              return (
                                <div
                                  key={s.id}
                                  className="rounded-xl border border-green-500/20 bg-green-500/5 p-2.5 sm:p-3"
                                >
                                  <div className="flex items-center justify-between gap-2 sm:gap-3">
                                    <div className="flex items-center gap-2 sm:gap-3">
                                      <div className="shrink-0 rounded-lg bg-green-500/10 p-1.5 sm:p-2">
                                        <Crown className="h-3.5 w-3.5 text-green-400 sm:h-4 sm:w-4" />
                                      </div>

                                      <div>
                                        <p className="text-[11px] font-bold text-white sm:text-sm">
                                          {getPlanNameFa(s.plan)}
                                        </p>

                                        <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[9px] text-gray-400 sm:mt-1 sm:gap-2 sm:text-[10px]">
                                          <span>
                                            {s.start_date
                                              ? new Date(s.start_date).toLocaleDateString("fa-IR")
                                              : "—"}
                                          </span>
                                          <span>تا</span>
                                          <span>
                                            {s.end_date
                                              ? new Date(s.end_date).toLocaleDateString("fa-IR")
                                              : "نامحدود"}
                                          </span>
                                        </div>
                                      </div>
                                    </div>

                                    <div className="shrink-0 text-left">
                                      {daysLeft != null && daysLeft > 0 && (
                                        <p className="text-[9px] font-bold text-[#d6ad60] sm:text-[10px]">
                                          {daysLeft} روز
                                        </p>
                                      )}
                                    </div>
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      )}

                      {/* اشتراک‌های رزرو شده */}
                      {reservedSubs.length > 0 && (
                        <div>
                          <h3 className="mb-1.5 flex items-center gap-1.5 text-[10px] font-bold text-yellow-400 sm:mb-2 sm:text-xs">
                            <Hourglass className="h-3 w-3 sm:h-3.5 sm:w-3.5" />
                            در انتظار شروع ({reservedSubs.length})
                          </h3>

                          <div className="space-y-1.5 sm:space-y-2">
                            {reservedSubs.map((s: any) => (
                              <div
                                key={s.id}
                                className="rounded-xl border border-yellow-500/20 bg-yellow-500/5 p-2.5 sm:p-3"
                              >
                                <div className="flex items-center justify-between gap-2 sm:gap-3">
                                  <div className="flex items-center gap-2 sm:gap-3">
                                    <div className="shrink-0 rounded-lg bg-yellow-500/10 p-1.5 sm:p-2">
                                      <Hourglass className="h-3.5 w-3.5 text-yellow-400 sm:h-4 sm:w-4" />
                                    </div>

                                    <div>
                                      <p className="text-[11px] font-bold text-white sm:text-sm">
                                        {getPlanNameFa(s.plan)}
                                      </p>

                                      <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[9px] text-gray-400 sm:mt-1 sm:gap-2 sm:text-[10px]">
                                        <span>
                                          {s.start_date
                                            ? new Date(s.start_date).toLocaleDateString("fa-IR")
                                            : "—"}
                                        </span>
                                        <span>تا</span>
                                        <span>
                                          {s.end_date
                                            ? new Date(s.end_date).toLocaleDateString("fa-IR")
                                            : "نامحدود"}
                                        </span>
                                      </div>
                                    </div>
                                  </div>

                                  <span className="inline-block rounded-full border border-yellow-500/20 bg-yellow-500/10 px-1.5 py-0.5 text-[8px] font-bold text-yellow-300 sm:px-2 sm:text-[10px]">
                                    {s.is_paid ? "رزرو (پرداخت شده)" : "رزرو"}
                                  </span>
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      {/* اشتراک‌های منقضی */}
                      {expiredSubs.length > 0 && (
                        <div>
                          <h3 className="mb-1.5 flex items-center gap-1.5 text-[10px] font-bold text-gray-400 sm:mb-2 sm:text-xs">
                            <XCircle className="h-3 w-3 sm:h-3.5 sm:w-3.5" />
                            منقضی شده ({expiredSubs.length})
                          </h3>

                          <div className="space-y-1.5 sm:space-y-2">
                            {expiredSubs.map((s: any) => (
                              <div
                                key={s.id}
                                className="rounded-2xl border border-white/[0.08] bg-[#09131d] p-2.5 sm:p-3"
                              >
                                <div className="flex items-center justify-between gap-2 sm:gap-3">
                                  <div className="flex items-center gap-2 sm:gap-3">
                                    <div className="shrink-0 rounded-lg bg-white/5 p-1.5 sm:p-2">
                                      <XCircle className="h-3.5 w-3.5 text-gray-500 sm:h-4 sm:w-4" />
                                    </div>

                                    <div>
                                      <p className="text-[11px] font-bold text-gray-300 sm:text-sm">
                                        {getPlanNameFa(s.plan)}
                                      </p>

                                      <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[9px] text-gray-500 sm:mt-1 sm:gap-2 sm:text-[10px]">
                                        <span>
                                          {s.start_date
                                            ? new Date(s.start_date).toLocaleDateString("fa-IR")
                                            : "—"}
                                        </span>
                                        <span>تا</span>
                                        <span>
                                          {s.end_date
                                            ? new Date(s.end_date).toLocaleDateString("fa-IR")
                                            : "نامحدود"}
                                        </span>
                                      </div>
                                    </div>
                                  </div>

                                  <span className="inline-block rounded-full border border-red-500/20 bg-red-500/10 px-1.5 py-0.5 text-[8px] font-bold text-red-400 sm:px-2 sm:text-[10px]">
                                    منقضی
                                  </span>
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </motion.div>
            )}


            {/* تب حساب کاربری */}
            {activeTab === "account" && (
              <motion.div
                role="tabpanel"
                id="dashboard-panel-account"
                aria-labelledby="dashboard-tab-account"
                tabIndex={0}
                key="account"
                custom={swipeDirection}
                variants={slideVariants}
                initial="enter"
                animate="center"
                exit="exit"
                transition={slideTransition}
                className="space-y-4 sm:space-y-5"
              >
                <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 shadow-[0_6px_20px_rgba(0,0,0,0.16)] sm:p-5">
                  <div className="mb-3 flex items-center justify-between sm:mb-4">
                    <h2 className="font-display flex items-center gap-2 text-sm font-semibold text-white sm:text-base">
                      <UserIcon className="h-4 w-4 text-[#d6ad60] sm:h-5 sm:w-5" />
                      اطلاعات حساب
                    </h2>

                    <Dialog open={isEditOpen} onOpenChange={setIsEditOpen}>
                      <button
                        onClick={() => setIsEditOpen(true)}
                        className="inline-flex h-7 items-center justify-center gap-1.5 rounded-lg border border-white/10 bg-transparent px-2 text-[9px] font-medium text-gray-300 transition-colors hover:bg-white/5 hover:text-white sm:h-8 sm:px-3 sm:text-xs"
                      >
                        <Pencil className="h-3 w-3 sm:h-3.5 sm:w-3.5" />
                        ویرایش
                      </button>

                      <DialogContent className="border-white/10 bg-[#081923] text-white sm:max-w-[425px]">
                        <DialogHeader>
                          <DialogTitle className="text-base text-[#d6ad60] sm:text-lg">
                            ویرایش پروفایل
                          </DialogTitle>
                        </DialogHeader>

                        <div className="space-y-3 pt-3 sm:space-y-4 sm:pt-4">
                          <div>
                            <label className="mb-1 block text-xs text-gray-400 sm:text-sm">
                              نام نمایشی
                            </label>
                            <Input
                              value={newName}
                              onChange={(e) => setNewName(e.target.value)}
                              placeholder="نام جدید"
                              className="border-white/10 bg-black/30 text-sm"
                            />
                          </div>

                          <div>
                            <label className="mb-1 block text-xs text-gray-400 sm:text-sm">
                              ایمیل
                            </label>
                            <Input
                              value={newEmail}
                              onChange={(e) => setNewEmail(e.target.value)}
                              placeholder="example@email.com"
                              dir="ltr"
                              className="border-white/10 bg-black/30 text-center text-sm"
                            />
                          </div>

                          <div className="space-y-2 border-t border-white/10 pt-3 sm:space-y-3 sm:pt-4">
                            <h3 className="text-xs font-bold text-[#d6ad60] sm:text-sm">
                              تغییر رمز عبور
                            </h3>

                            <div>
                              <label className="mb-1 block text-xs text-gray-400 sm:text-sm">
                                رمز جدید
                              </label>
                              <div className="relative">
                                <Input
                                  type={showNewPassword ? "text" : "password"}
                                  autoComplete="new-password"
                                  value={newPassword}
                                  onChange={(e) => setNewPassword(e.target.value)}
                                  placeholder="حداقل ۶ حرف"
                                  dir="ltr"
                                  className="border-white/10 bg-black/30 pl-10 text-center text-sm"
                                />
                                <button
                                  type="button"
                                  onClick={() => setShowNewPassword((value) => !value)}
                                  aria-label={showNewPassword ? "مخفی کردن رمز جدید" : "نمایش رمز جدید"}
                                  aria-pressed={showNewPassword}
                                  className="absolute left-3 top-1/2 -translate-y-1/2 rounded-md p-1 text-gray-400 hover:bg-white/5 hover:text-[#d6ad60] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60]"
                                >
                                  {showNewPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                                </button>
                              </div>
                            </div>

                            <div>
                              <label className="mb-1 block text-xs text-gray-400 sm:text-sm">
                                تکرار رمز
                              </label>
                              <div className="relative">
                                <Input
                                  type={showConfirmPassword ? "text" : "password"}
                                  autoComplete="new-password"
                                  value={confirmPassword}
                                  onChange={(e) => setConfirmPassword(e.target.value)}
                                  placeholder="تکرار رمز"
                                  dir="ltr"
                                  className="border-white/10 bg-black/30 pl-10 text-center text-sm"
                                />
                                <button
                                  type="button"
                                  onClick={() => setShowConfirmPassword((value) => !value)}
                                  aria-label={showConfirmPassword ? "مخفی کردن تکرار رمز" : "نمایش تکرار رمز"}
                                  aria-pressed={showConfirmPassword}
                                  className="absolute left-3 top-1/2 -translate-y-1/2 rounded-md p-1 text-gray-400 hover:bg-white/5 hover:text-[#d6ad60] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60]"
                                >
                                  {showConfirmPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                                </button>
                              </div>
                            </div>

                            <p className="text-[10px] leading-5 text-gray-500">
                              برای امنیت، رمز ذخیره‌شده قابل بازیابی یا نمایش نیست؛ علامت چشم فقط مقدار جدیدی را که وارد می‌کنی نشان می‌دهد.
                            </p>

                            {hasPassword && (
                              <div className="space-y-2 rounded-xl border border-rose-500/15 bg-rose-500/[0.035] p-3">
                                <Button
                                  type="button"
                                  variant="outline"
                                  onClick={() => setShowRemovePasswordConfirm((value) => !value)}
                                  disabled={editLoading}
                                  className="h-9 w-full gap-2 border-rose-500/25 text-[11px] text-rose-300 hover:bg-rose-500/10 hover:text-rose-200"
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                  حذف رمز و استفاده فقط از پیامک
                                </Button>

                                {showRemovePasswordConfirm && (
                                  <div role="alert" className="space-y-2 rounded-lg border border-rose-500/20 bg-black/20 p-3">
                                    <p className="text-[10px] leading-5 text-rose-200">
                                      با تأیید، ورود با رمز عبور غیرفعال می‌شود. برای ورودهای بعدی باید کد پیامکی دریافت کنی.
                                    </p>
                                    <div className="flex gap-2">
                                      <Button
                                        type="button"
                                        onClick={handleRemovePassword}
                                        disabled={editLoading}
                                        className="h-8 flex-1 bg-rose-600 text-[10px] font-bold text-white hover:bg-rose-500"
                                      >
                                        {editLoading ? "در حال حذف..." : "تأیید حذف رمز"}
                                      </Button>
                                      <Button
                                        type="button"
                                        variant="outline"
                                        onClick={() => setShowRemovePasswordConfirm(false)}
                                        disabled={editLoading}
                                        className="h-8 flex-1 border-white/15 text-[10px] text-gray-300"
                                      >
                                        انصراف
                                      </Button>
                                    </div>
                                  </div>
                                )}
                              </div>
                            )}

                            {!hasPassword && (
                              <p className="text-[10px] leading-5 text-emerald-300/80">
                                ورود پیامکی فعال است؛ در صورت تمایل می‌توانی با وارد کردن رمز جدید، ورود با رمز را هم فعال کنی.
                              </p>
                            )}
                          </div>

                          <Button
                            onClick={handleUpdateProfile}
                            disabled={editLoading}
                            className="h-10 w-full bg-[#c6a15b] text-sm font-bold text-[#030712] hover:bg-[#d0ad6c] sm:h-11"
                          >
                            {editLoading ? "در حال ذخیره..." : "ذخیره تغییرات"}
                          </Button>
                        </div>
                      </DialogContent>
                    </Dialog>
                  </div>

                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 sm:gap-3">
                    {[
                      {
                        icon: UserIcon,
                        label: "نام",
                        value: user.full_name || "ثبت نشده",
                        isLtr: false,
                      },
                      {
                        icon: Mail,
                        label: "ایمیل",
                        value: user.email || "ثبت نشده",
                        isLtr: true,
                      },
                      {
                        icon: Lock,
                        label: "رمز عبور",
                        value: hasPassword ? "تعیین شده" : "تعیین نشده",
                        color: hasPassword ? "text-green-400" : "text-yellow-400",
                      },
                      {
                        icon: UserIcon,
                        label: "موبایل",
                        value: user.phone,
                        isLtr: true,
                        isMono: true,
                      },
                    ].map((item, i) => (
                      <div
                        key={i}
                        className="flex items-center gap-2 rounded-2xl border border-white/[0.08] bg-white/[0.045] p-2 sm:gap-3 sm:p-3"
                      >
                        <div className="shrink-0 rounded-lg bg-[#d6ad60]/[0.07] p-1.5 text-[#d6ad60] sm:p-2">
                          <item.icon className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
                        </div>

                        <div className="flex min-w-0 flex-col">
                          <p className="text-xs text-gray-400 sm:text-sm">
                            {item.label}
                          </p>
                          <p
                            className={`truncate text-xs sm:text-sm ${
                              item.color || "text-white"
                            } ${item.isLtr ? "dir-ltr" : ""} ${
                              item.isMono ? "font-mono" : ""
                            }`}
                          >
                            {item.value}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        {/* کارت تیکت پشتیبانی */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="pt-2"
        >
          <Link href="/dashboard/tickets">
            <div className="group relative flex items-center justify-between overflow-hidden rounded-2xl border border-[#d6ad60]/14 bg-[#081923] p-3 shadow-xl transition-all hover:border-[#d6ad60]/50 sm:p-4">
              <div className="pointer-events-none absolute right-0 top-0 h-24 w-24 rounded-bl-full bg-[#d6ad60]/[0.04] blur-xl" />

              <div className="relative z-10 flex items-center gap-2.5 sm:gap-3">
                <div className="relative shrink-0 rounded-xl bg-[#d6ad60] p-2 text-[#030712] shadow-lg sm:p-2.5">
                  <MessageSquare className="h-4 w-4 sm:h-5 sm:w-5" />

                  {ticketStats?.unread_count > 0 && (
                    <span className="absolute -right-1 -top-1 flex h-3.5 w-3.5 animate-pulse items-center justify-center rounded-full bg-red-500 text-[8px] font-bold text-white sm:h-4 sm:w-4 sm:text-[9px]">
                      {ticketStats.unread_count}
                    </span>
                  )}
                </div>

                <div>
                  <p className="text-xs font-bold text-white sm:text-sm">
                    تیکت پشتیبانی
                  </p>
                  <p className="mt-0.5 text-xs text-gray-400 sm:text-sm">
                    {ticketStats?.open_count > 0
                      ? `${ticketStats.open_count} تیکت باز داری`
                      : "پاسخگویی سریع به سوالات"}
                  </p>
                </div>
              </div>

              <ArrowRight className="relative z-10 h-3.5 w-3.5 text-[#d6ad60] transition-transform group-hover:-translate-x-1 sm:h-4 sm:w-4" />
            </div>
          </Link>
        </motion.div>
      </main>

      <Footer />

      {/* پنجره خطای دانلود */}
      <AnimatePresence>
        {downloadError && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
            onClick={() => setDownloadError(null)}
          >
            <motion.div
              initial={{ scale: 0.9, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.9, opacity: 0 }}
              className="w-full max-w-sm rounded-2xl border border-red-500/20 bg-[#081923] p-6 text-center shadow-2xl"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-red-500/10">
                <AlertTriangle className="h-8 w-8 text-red-500" />
              </div>

              <h3 className="mb-2 text-lg font-bold text-white">
                خطا در دانلود
              </h3>

              <p className="mb-6 text-sm leading-relaxed text-gray-400">
                {downloadError}
              </p>

              <div className="flex gap-2">
                <Link href="/subscription" className="flex-1">
                  <Button className="w-full bg-[#c6a15b] text-sm font-bold text-[#030712] hover:bg-[#d0ad6c]">
                    ارتقا اشتراک
                  </Button>
                </Link>

                <Button
                  variant="outline"
                  onClick={() => setDownloadError(null)}
                  className="flex-1 border-white/20 text-sm text-white hover:bg-white/10"
                >
                  بستن
                </Button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* مدال جزئیات تراکنش */}
      <Dialog
        open={isUserTxDetailOpen}
        onOpenChange={setIsUserTxDetailOpen}
      >
        <DialogContent className="max-w-md border-white/10 bg-[#081923] text-white">
          <DialogHeader>
            <DialogTitle className="text-[#d6ad60]">
              جزئیات تراکنش
            </DialogTitle>
          </DialogHeader>

          {selectedUserTx && (
            <div className="space-y-3 py-2">
              <div className="flex justify-between text-xs">
                <span className="text-gray-400">پلن:</span>
                <span className="font-bold text-white">
                  {getPlanNameFa(selectedUserTx.plan)}
                </span>
              </div>

              <div className="flex justify-between text-xs">
                <span className="text-gray-400">مبلغ اصلی پلن:</span>
                <span className="font-bold text-[#d6ad60]" dir="ltr">
                  {selectedUserTx.plan_price
                    ? selectedUserTx.plan_price.toLocaleString("fa-IR")
                    : "—"}{" "}
                  تومان
                </span>
              </div>

              <div className="flex justify-between text-xs">
                <span className="text-gray-400">مبلغ پرداختی شما:</span>
                <span className="font-bold text-white" dir="ltr">
                  {(selectedUserTx.amount || 0).toLocaleString("fa-IR")} تومان
                </span>
              </div>

              {selectedUserTx.zibal_ref_id && (
                <div className="flex justify-between text-xs">
                  <span className="text-gray-400">شماره پیگیری:</span>
                  <span className="font-mono text-[#d6ad60]" dir="ltr">
                    {selectedUserTx.zibal_ref_id}
                  </span>
                </div>
              )}

              {(selectedUserTx.source === "refund_request" ||
                selectedUserTx.payment_method === "refund") && (
                <div className="rounded-xl border border-purple-500/20 bg-purple-500/10 p-3 text-xs text-purple-200">
                  <div className="mb-2 font-bold text-purple-300">
                    {selectedUserTx.stage_label ||
                      (selectedUserTx.source === "refund_request"
                        ? "درخواست عودت وجه توسط کاربر"
                        : "عودت وجه توسط مدیر")}
                  </div>

                  {selectedUserTx.reference_code && (
                    <div className="flex justify-between">
                      <span>کد پیگیری مشترک:</span>
                      <b className="font-mono text-purple-300" dir="ltr">
                        {selectedUserTx.reference_code}
                      </b>
                    </div>
                  )}

                  {selectedUserTx.subscription_id && (
                    <div className="flex justify-between">
                      <span>شناسه اشتراک:</span>
                      <b className="font-mono text-blue-300" dir="ltr">
                        SUB-{String(selectedUserTx.subscription_id).padStart(6, "0")}
                      </b>
                    </div>
                  )}

                  {selectedUserTx.subscription_code && (
                    <div className="flex justify-between">
                      <span>شناسه اشتراک:</span>
                      <b className="font-mono text-blue-300" dir="ltr">
                        {selectedUserTx.subscription_code}
                      </b>
                    </div>
                  )}

                  <div className="flex justify-between">
                    <span>وضعیت عودت:</span>
                    <b className="text-white">
                      {selectedUserTx.status === "pending"
                        ? "در حال بررسی"
                        : selectedUserTx.status === "refunded" ||
                          selectedUserTx.status === "approved"
                        ? "عودت شده"
                        : "رد شده"}
                    </b>
                  </div>

                  {selectedUserTx.old_plan && (
                    <div className="mt-1">
                      پلن قبلی: <b>{getPlanNameFa(selectedUserTx.old_plan)}</b>
                    </div>
                  )}

                  {selectedUserTx.new_plan && (
                    <div className="mt-1">
                      پلن جدید: <b>{getPlanNameFa(selectedUserTx.new_plan)}</b>
                    </div>
                  )}

                  {selectedUserTx.processed_at && (
                    <div className="mt-1">
                      تاریخ رسیدگی:{" "}
                      <b>
                        {new Date(selectedUserTx.processed_at).toLocaleString("fa-IR")}
                      </b>
                    </div>
                  )}

                  {selectedUserTx.admin_note && (
                    <div className="mt-2 border-t border-purple-500/20 pt-2">
                      <b>
                        {selectedUserTx.source === "refund_request"
                          ? "توضیح ثبت اولیه درخواست:"
                          : "توضیح رسیدگی مدیر:"}
                      </b>{" "}
                      {selectedUserTx.admin_note}
                    </div>
                  )}
                </div>
              )}

              <div className="flex justify-between text-xs">
                <span className="text-gray-400">وضعیت:</span>
                <span
                  className={`font-bold ${
                    getPaymentStatus(selectedUserTx.status).color
                  }`}
                >
                  {getPaymentStatus(selectedUserTx.status).text}
                </span>
              </div>

              <div className="flex justify-between text-xs">
                <span className="text-gray-400">روش پرداخت:</span>
                <span className="text-white">
                  {getPaymentMethodFa(selectedUserTx.payment_method)}
                </span>
              </div>

              <div className="flex justify-between text-xs">
                <span className="text-gray-400">تاریخ درخواست:</span>
                <span className="text-white">
                  {new Date(selectedUserTx.created_at).toLocaleString("fa-IR")}
                </span>
              </div>

              {selectedUserTx.payment_time && (
                <div className="flex justify-between text-xs">
                  <span className="text-gray-400">زمان واریز:</span>
                  <span className="text-white">
                    {selectedUserTx.payment_time}
                  </span>
                </div>
              )}

              {selectedUserTx.receipt_note && (
                <div className="rounded border border-blue-500/20 bg-blue-500/10 p-2 text-xs text-blue-400">
                  <span className="font-bold">توضیحات شما:</span>{" "}
                  {selectedUserTx.receipt_note}
                </div>
              )}

              {selectedUserTx.admin_note && !selectedUserTx.type && (
                <div className="rounded border border-yellow-500/20 bg-yellow-500/10 p-2 text-xs text-yellow-500">
                  <span className="font-bold">دلیل ادمین:</span>{" "}
                  {selectedUserTx.admin_note}
                </div>
              )}

              <div className="flex gap-2 pt-2">
                <Button
                  variant="outline"
                  onClick={() => setIsUserTxDetailOpen(false)}
                  className="flex-1 border-white/10 text-gray-300"
                >
                  بستن
                </Button>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
