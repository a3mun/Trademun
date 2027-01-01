"use client";

import { useEffect, useState, useMemo, useRef } from "react";
import { useRouter } from "next/navigation";
import { getUser, getToken, removeToken } from "@/lib/auth";
import { Header } from "@/components/layout/Header";
import { Footer } from "@/components/layout/Footer";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { motion, AnimatePresence } from "framer-motion";
import { api } from "@/lib/api";
import AdminAnalyticsPanel from "@/components/admin/AdminAnalyticsPanel";
import { BLOG_POSTS } from "@/lib/blogPosts";
import { 
  User as UserIcon, Wallet as WalletIcon, ShieldCheck, Lock as LockIcon, 
  Clock as ClockIcon, History as HistoryIcon, Receipt as ReceiptIcon, Activity, Server,
  Download as DownloadIcon, X as XIcon, ShieldAlert, Trash2, DollarSign, UserCheck , BookOpen, Copy, Check, ExternalLink
} from "lucide-react";
import {  DialogClose } from "@/components/ui/dialog";

import {
  LogOut,
  CheckCircle2,
  XCircle,
  CreditCard,
  Users,
  Clock,
  Globe,
  Monitor,
  Download,
  History,
  ArrowUpDown,
  Home,
  Crown,
  TrendingUp,
  Bell,
  X,
  UserPlus,
  Wrench,
  AlertTriangle,
  MessageSquare,
  Database,
  Search,
  Pencil,
  Wallet,
  Lock,
  RefreshCw,
  UserX,
  Bot,
  UserCheck2,
  Hourglass,
  Target,
  ChevronDown,
  Save,
  RotateCcw,
  CheckCircle,
  BarChart3,
} from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useAdminNotifications } from "@/hooks/useAdminNotifications";
import Link from "next/link";
import { RestoreGuide } from "@/components/admin/RestoreGuide";
// 🔴 فاز ۱۴.۹.۱۲ — راستی‌آزمایی
import { BacktestStats } from "@/components/backtest/BacktestStats";
import { NotificationBroadcastPanel } from "@/components/admin/NotificationBroadcastPanel";
import { TradingBotDiagnosticsPanel } from "@/components/admin/TradingBotDiagnosticsPanel";

const getPlanNameFa = (plan: string) => {
  const map: Record<string, string> = {
    "1_month": "یک ماهه",
    "3_months": "سه ماهه",
    "6_months": "شش ماهه",
    "12_months": "یک ساله",
    "trading_bot_1_month": "اشتراک یک‌ماهه ربات معامله‌گر",
    "bundle_1_month_bot": "اشتراک یک‌ماهه + ربات معامله‌گر",
    "bundle_3_months_bot": "اشتراک سه‌ماهه + ربات معامله‌گر",
    "bundle_6_months_bot": "اشتراک شش‌ماهه + ربات معامله‌گر",
    "bundle_12_months_bot": "اشتراک یک‌ساله + ربات معامله‌گر",
    free: "رایگان",
    monthly: "ماهانه",
    "بدون اشتراک": "بدون اشتراک",
    "نامحدود (مدیر)": "نامحدود (مدیر)",
    refund: "عودت وجه",
    no_change: "بدون تغییر (فقط عودت وجه)",
  };
  return map[plan] || plan || "نامشخص";
};



const formatFaDate = (iso: string | null) => {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleDateString("fa-IR");
  } catch {
    return "—";
  }
};

const formatFaDateTime = (iso: string | null) => {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("fa-IR", {
      dateStyle: "short",
      timeStyle: "short",
    });
  } catch {
    return "—";
  }
};

const statusDot = (status: string) => {
  switch (status) {
    case "active":
      return "bg-green-500";
    case "free_active":
      return "bg-yellow-500";
    case "expired":
      return "bg-red-500";
    case "reserved":
      return "bg-yellow-500";
    case "free":
      return "bg-red-500/60";
    case "admin":
      return "bg-blue-500";
    default:
      return "bg-gray-500";
  }
};

const paymentMethodLabel = (m: string | null | undefined) => {
  if (!m) return "—";
  if (m === "zibal") return "درگاه زیبال";
  if (m === "card") return "کارت به کارت";
  if (m === "refund") return "عودت وجه";
  return m;
};

const paymentStatusBadge = (s: string) => {
  switch (s) {
    case "approved":
      return {
        text: "تایید شده",
        color: "text-green-400 bg-green-500/10 border-green-500/30",
      };
    case "pending":
      return {
        text: "در حال بررسی",
        color: "text-yellow-400 bg-yellow-500/10 border-yellow-500/30",
      };
    case "needs_review":
      return {
        text: "نیازمند بررسی دستی",
        color: "text-orange-300 bg-orange-500/10 border-orange-500/30",
      };
    case "rejected":
      return {
        text: "رد شده",
        color: "text-red-400 bg-red-500/10 border-red-500/30",
      };
    case "refunded":
      return {
        text: "عودت شده",
        color: "text-purple-400 bg-purple-500/10 border-purple-500/30",
      };
    default:
      return { text: s, color: "text-gray-400 bg-white/5 border-white/10" };
  }
};

function AdminPagination({ page, total, pageSize, onPageChange, onPageSizeChange }: {
  page: number; total: number; pageSize: number;
  onPageChange: (page: number) => void;
  onPageSizeChange: (size: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (total <= 0) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/10 bg-[#0b151f] px-3 py-2.5 text-xs">
      <span className="text-gray-400">نمایش {((page - 1) * pageSize + 1).toLocaleString("fa-IR")} تا {Math.min(page * pageSize, total).toLocaleString("fa-IR")} از {total.toLocaleString("fa-IR")}</span>
      <div className="flex items-center gap-2">
        <label className="text-gray-500">تعداد در صفحه</label>
        <select value={pageSize} onChange={(e) => { onPageSizeChange(Number(e.target.value)); onPageChange(1); }} className="h-8 rounded-md border border-white/10 bg-black/30 px-2 text-white">
          {[10, 20, 50].map((n) => <option key={n} value={n}>{n}</option>)}
        </select>
        <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => onPageChange(page - 1)} className="h-8 border-white/10">قبلی</Button>
        <span className="min-w-[74px] text-center text-gray-300">صفحه {page.toLocaleString("fa-IR")} از {pages.toLocaleString("fa-IR")}</span>
        <Button size="sm" variant="outline" disabled={page >= pages} onClick={() => onPageChange(page + 1)} className="h-8 border-white/10">بعدی</Button>
      </div>
    </div>
  );
}

type TabKey =
  | "users"
  | "payments"
  | "transactions"
  | "tools"
  | "analytics"
  | "zibal"
  | "refunds"
  | "verification"
  | "pricing"
  | "broadcasts"
  | "trading_bot"
| "blog";


// 🔴 تابع تشخیص دستگاه و مرورگر
const parseUserAgent = (ua: string) => {
  if (!ua || ua === "نامشخص") return { device: "نامشخص", browser: "نامشخص" };
  
  let device = "💻 دسکتاپ";
  let os = "ویندوز";
  if (/iPhone|iPad|iPod/i.test(ua)) { device = "📱 موبایل"; os = "iOS"; }
  else if (/Android/i.test(ua)) { device = "📱 موبایل"; os = "Android"; }
  else if (/Mac OS X/i.test(ua)) { device = "💻 مک"; os = "macOS"; }
  else if (/Linux/i.test(ua)) { device = "💻 لینوکس"; os = "لینوکس"; }
  else if (/Windows NT 10/i.test(ua)) { device = "💻 ویندوز"; os = "ویندوز ۱۰"; }
  else if (/Windows NT/i.test(ua)) { device = "💻 ویندوز"; os = "ویندوز"; }

  let browser = "نامشخص";
  if (/Chrome/i.test(ua) && !/Edge|OPR/i.test(ua)) browser = "Chrome";
  else if (/Firefox/i.test(ua)) browser = "Firefox";
  else if (/Safari/i.test(ua) && !/Chrome/i.test(ua)) browser = "Safari";
  else if (/Edge/i.test(ua)) browser = "Edge";

  return { device, browser: `${browser} (${os})` };
};

const formatBytes = (bytes: number | null | undefined) => {
  if (bytes == null || !Number.isFinite(Number(bytes))) return "نامشخص";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = Number(bytes), unit = 0;
  while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit++; }
  return `${value.toFixed(unit === 0 ? 0 : 1)} ${units[unit]}`;
};

const formatDuration = (seconds: number | null | undefined) => {
  if (seconds == null) return "نامشخص";
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  return days ? `${days} روز و ${hours} ساعت` : `${hours} ساعت و ${Math.floor((seconds % 3600) / 60)} دقیقه`;
};


export default function AdminPage() {
  const router = useRouter();
  const [user, setUserData] = useState<any>(null);
  const [activeTab, setActiveTab] = useState<TabKey>("users");
  const [copiedBlogSlug, setCopiedBlogSlug] = useState<string | null>(null);
  const [payments, setPayments] = useState<any[]>([]);
  const [transactions, setTransactions] = useState<any[]>([]);
  const [refunds, setRefunds] = useState<any[]>([]);
  const [pendingCount, setPendingCount] = useState<number>(0);
  const [ticketStats, setTicketStats] = useState<any>(null);
  const [usersList, setUsersList] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [sortConfig, setSortConfig] = useState<{
    key: string;
    direction: "asc" | "desc";
  } | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [txSearchQuery, setTxSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<
    "all" | "active" | "expired" | "inactive"
  >("all");
  const [stats, setStats] = useState<any>(null);
  const [trafficStats, setTrafficStats] = useState<any>(null);
  const [footerVersion, setFooterVersion] = useState("V2.1.02");
  const [footerUpdateDate, setFooterUpdateDate] = useState("۱۴۰۵/۰۹/۱۸");
  const [footerSettingsLoading, setFooterSettingsLoading] = useState(false);
  const [footerSettingsSaving, setFooterSettingsSaving] = useState(false);
  const trafficDaily: Array<{ date: string; page_views: number }> =
    Array.isArray(trafficStats?.daily) ? trafficStats.daily : [];
  const maxTrafficViews = Math.max(1, ...trafficDaily.map((day) => Number(day.page_views) || 0));
  const trafficViews7d = trafficDaily.reduce((total, day) => total + (Number(day.page_views) || 0), 0);
  const trafficAverage7d = trafficDaily.length ? Math.round(trafficViews7d / trafficDaily.length) : 0;

  // 🔴 فاز ۱۴.۹.۱۲ — کنترل آمار نمایشی
  const [siteStats, setSiteStats] = useState<any>(null);
  const [inputWinRate, setInputWinRate] = useState<string>("");
  const [inputDirAcc, setInputDirAcc] = useState<string>("");
  const [inputTotalSignals, setInputTotalSignals] = useState<string>("");
  const [overrideSaving, setOverrideSaving] = useState(false);
  const [selectedUser, setSelectedUser] = useState<any>(null);
  const [userDetails, setUserDetails] = useState<any>(null);
  const [selectedSubscriptionId, setSelectedSubscriptionId] = useState<string>("");
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [adjustDays, setAdjustDays] = useState<number>(0);
  const [basePrice, setBasePrice] = useState<number>(390000); // 🔴 قیمت پایه یک ماهه
  const [sendSmsPlan, setSendSmsPlan] = useState(false);
  const [sendSmsDays, setSendSmsDays] = useState(false);
  const [inputWinRateDict, setInputWinRateDict] = useState<Record<string, string>>({});
  const [inputDirAccDict, setInputDirAccDict] = useState<Record<string, string>>({});
  const [newPasswordForUser, setNewPasswordForUser] = useState("");
  const [extStats, setExtStats] = useState<any>(null);
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);
  const [newUserPhone, setNewUserPhone] = useState("");
  const [newUserName, setNewUserName] = useState("");
  const [newUserPlan, setNewUserPlan] = useState("1_month");
  const [newUserDays, setNewUserDays] = useState(30);
  const [newUserSendSms, setNewUserSendSms] = useState(true);
  const [isMaintenance, setIsMaintenance] = useState(false);
  const [maintenanceLoading, setMaintenanceLoading] = useState(false);
  // 🔴 وضعیت نمایش آمار عمومی
  const [isStatsHidden, setIsStatsHidden] = useState(false);
  const [statsToggleLoading, setStatsToggleLoading] = useState(false);
  const [isConfirmOpen, setIsConfirmOpen] = useState(false);
   // 🔴 Stateهای تب مدیریت قیمت‌ها
  const [pricingPlans, setPricingPlans] = useState<any[]>([]);
  const [pricingLoading, setPricingLoading] = useState(false);
  const [pricingSaving, setPricingSaving] = useState(false);
  const [subscriptionSalesSettings, setSubscriptionSalesSettings] = useState({
    new_customer_purchases_enabled: true,
    bot_addon_sales_enabled: true,
    gateway_temporarily_disabled: false,
    card_to_card_temporarily_disabled: false,
  });
  const [subscriptionSalesLoading, setSubscriptionSalesLoading] = useState(false);
  const [confirmAction, setConfirmAction] = useState<{
    type: "delete" | "admin" | "action" | "delete_backups";
    id?: number;
    endpoint?: string;
    message: string;
    backupNames?: string[];
  } | null>(null);
  const [deleteHard, setDeleteHard] = useState(false);

  const [isNoteModalOpen, setIsNoteModalOpen] = useState(false);
  const [noteAction, setNoteAction] = useState<{
    type: "approve" | "reject";
    id: number;
  } | null>(null);
  const [noteText, setNoteText] = useState("");
  const [noteLoading, setNoteLoading] = useState(false);

  const [isTxDetailOpen, setIsTxDetailOpen] = useState(false);
  const [selectedTx, setSelectedTx] = useState<any>(null);
  const [txNewAmount, setTxNewAmount] = useState<number>(0);
  const [txNewStatus, setTxNewStatus] = useState<string>("pending");
  const [txNewNote, setTxNewNote] = useState<string>("");
  const [txSendSms, setTxSendSms] = useState(true);
  const [txDetailLoading, setTxDetailLoading] = useState(false);
  const [newExpiryDate, setNewExpiryDate] = useState("");
  const [isRefundModalOpen, setIsRefundModalOpen] = useState(false);
  const [refundAmount, setRefundAmount] = useState(0);
  const [refundNote, setRefundNote] = useState("");
  const [refundLoading, setRefundLoading] = useState(false);
  const [refundApprovalTarget, setRefundApprovalTarget] = useState<any>(null);
  const [refundApprovalNote, setRefundApprovalNote] = useState("");
  const [refundApprovalLoading, setRefundApprovalLoading] = useState(false);
  const [pendingRefundCount, setPendingRefundCount] = useState(0);
  const seenRefundIdsRef = useRef<Set<number> | null>(null);
  const [usersPage, setUsersPage] = useState(1);
  const [usersPageSize, setUsersPageSize] = useState(20);
  const [paymentsPage, setPaymentsPage] = useState(1);
  const [paymentsPageSize, setPaymentsPageSize] = useState(10);
  const [transactionsPage, setTransactionsPage] = useState(1);
  const [transactionsPageSize, setTransactionsPageSize] = useState(20);
  const [refundsPage, setRefundsPage] = useState(1);
  const [refundsPageSize, setRefundsPageSize] = useState(10);

  const [notifications, setNotifications] = useState<any[]>([]);
  const [backups, setBackups] = useState<any[]>([]);
  const [selectedBackups, setSelectedBackups] = useState<string[]>([]);
  const [backupLoading, setBackupLoading] = useState(false);
  const [systemHealth, setSystemHealth] = useState<any>(null);
  const [systemHealthLoading, setSystemHealthLoading] = useState(false);
  const [systemHealthError, setSystemHealthError] = useState("");
  const [cacheCleanupLoading, setCacheCleanupLoading] = useState(false);
  const [cacheCleanupReport, setCacheCleanupReport] = useState<any>(null);

  const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
  const token = getToken();
  const cacheChartItems = [
    { label: "داده بازار", value: Number(systemHealth?.caches?.market_data || 0), color: "bg-sky-400" },
    { label: "تحلیل", value: Number(systemHealth?.caches?.analysis || 0), color: "bg-violet-400" },
    { label: "قیمت‌ها", value: Number(systemHealth?.caches?.quotes || 0), color: "bg-amber-400" },
    { label: "کش منفی", value: Number(systemHealth?.caches?.total || 0), color: "bg-rose-400" },
  ];
  const cacheChartMax = Math.max(1, ...cacheChartItems.map((item) => item.value));

  const fetchTicketStats = async () => {
    try {
      const res = await fetch(`${apiUrl}/admin/tickets/stats`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) setTicketStats(await res.json());
    } catch {}
  };

  const fetchMaintenanceStatus = async () => {
    try {
      const res = await fetch(`${apiUrl}/admin/maintenance`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const data = await res.json();
        setIsMaintenance(data.is_maintenance);
      }
    } catch {}
  };

  const fetchBackups = async () => {
    try {
      const res = await fetch(`${apiUrl}/admin/backups`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const data = await res.json();
        setBackups(data.items || []);
      }
    } catch {}
  };

  const fetchSystemHealth = async (quiet = false) => {
    if (!quiet) setSystemHealthLoading(true);
    try {
      const res = await fetch(`${apiUrl}/admin/system-health`, {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "دریافت وضعیت سیستم ناموفق بود");
      setSystemHealth(data);
      setSystemHealthError("");
    } catch (err: any) {
      setSystemHealthError(err.message || "ارتباط با سرویس مانیتورینگ برقرار نشد");
    } finally {
      if (!quiet) setSystemHealthLoading(false);
    }
  };

  
  const handleSafeMemoryCleanup = async () => {
    if (!window.confirm("فقط ورودی‌های منقضی‌شده کش پاک می‌شوند؛ داده‌های فعال و پردازش‌های در حال اجرا حفظ خواهند شد. ادامه می‌دهید؟")) return;
    setCacheCleanupLoading(true);
    try {
      const res = await fetch(`${apiUrl}/admin/memory/cleanup`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "پاک‌سازی ناموفق بود");
      setCacheCleanupReport(data);
      await fetchSystemHealth(true);
    } catch (err: any) {
      alert(err.message || "خطا در پاک‌سازی حافظه");
    } finally {
      setCacheCleanupLoading(false);
    }
  };

  const fetchTrafficStats = async () => {
    try {
      const res = await fetch(apiUrl + "/admin/traffic-stats", {
        headers: { Authorization: "Bearer " + token },
        cache: "no-store",
      });
      if (res.ok) setTrafficStats(await res.json());
    } catch {}
  };

  const fetchFooterSettings = async () => {
    setFooterSettingsLoading(true);
    try {
      const res = await fetch(`${apiUrl}/admin/footer-settings`, {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "دریافت تنظیمات فوتر ناموفق بود");
      setFooterVersion(data.version || "V2.1.02");
      setFooterUpdateDate(data.update_date || "۱۴۰۵/۰۹/۱۸");
    } catch (err: any) {
      alert(err.message || "خطا در دریافت تنظیمات فوتر");
    } finally {
      setFooterSettingsLoading(false);
    }
  };

  const saveFooterSettings = async () => {
    setFooterSettingsSaving(true);
    try {
      const res = await fetch(`${apiUrl}/admin/footer-settings`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ version: footerVersion, update_date: footerUpdateDate }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "ذخیره تنظیمات فوتر ناموفق بود");
      setFooterVersion(data.version);
      setFooterUpdateDate(data.update_date);
      alert("تنظیمات نسخه و تاریخ فوتر ذخیره شد.");
    } catch (err: any) {
      alert(err.message || "خطا در ذخیره تنظیمات فوتر");
    } finally {
      setFooterSettingsSaving(false);
    }
  };

  const fetchStats = async () => {
    try {
      const res = await fetch(`${apiUrl}/admin/dashboard-stats`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) setStats(await res.json());
    } catch {}
    void fetchTrafficStats();
    void fetchFooterSettings();
  };


const fetchSiteStats = async () => {
  try {
    const res = await fetch(`${apiUrl}/admin/site-stats`, {
      headers: { Authorization: `Bearer ${token}` },
    });

    if (res.ok) {
      const data = await res.json();
      setSiteStats(data);
      setIsStatsHidden(data.is_hidden === true);
    }
  } catch (err) {
    console.error("خطا در دریافت وضعیت آمار:", err);
  }
};

  

  // 🔴 دریافت قیمت‌ها از بک‌اند
const fetchPricing = async () => {
  setPricingLoading(true);
  try {
    const res = await fetch(`${apiUrl}/admin/pricing`);
    if (res.ok) {
      const data = await res.json();
      
      // 🔴 استخراج قیمت پایه از پلن یک ماهه
      if (data["1_month"]) {
        setBasePrice(data["1_month"].old_price || data["1_month"].price);
      }

      const formatted = Object.entries(data).map(([id, v]: [string, any]) => ({
        id,
        title: id === "1_month" ? "یک ماهه" : id === "3_months" ? "سه ماهه" : id === "6_months" ? "شش ماهه" : id === "12_months" ? "یک ساله" : "اشتراک یک‌ماهه ربات معامله‌گر",
        price: v.price,
        oldPrice: v.old_price,
        discount: v.discount,
        days: id === "1_month" || id === "trading_bot_1_month" ? 30 : id === "3_months" ? 90 : id === "6_months" ? 180 : 365,
        popular: v.popular,
        temporarilyDisabled: Boolean(v.temporarily_disabled),
        isAddon: Boolean(v.is_addon),
      }));
      setPricingPlans(formatted);
    }
  } catch (err) {
    console.error(err);
  } finally {
    setPricingLoading(false);
  }
};
  
// 🔴 محاسبه خودکار قیمت‌ها بر اساس قیمت پایه
const recalcPrices = (base: number, currentPlans: any[]) => {
  return currentPlans.map((plan) => {
    if (plan.id === "trading_bot_1_month") return { ...plan, oldPrice: 550000, discount: plan.price === 0 ? 100 : Math.max(0, Math.round(((550000 - plan.price) / 550000) * 100)) };
    // محاسبه قیمت قبلی (بدون تخفیف) بر اساس ضریب
    let multiplier = 1;
    if (plan.id === "3_months") multiplier = 3;
    if (plan.id === "6_months") multiplier = 6;
    if (plan.id === "12_months") multiplier = 12;
    
    const calculatedOldPrice = base * multiplier;
    
    // محاسبه درصد تخفیف
    let discount = 0;
    if (calculatedOldPrice > 0 && plan.price < calculatedOldPrice) {
      discount = Math.round(((calculatedOldPrice - plan.price) / calculatedOldPrice) * 100);
    }
    
    return {
      ...plan,
      oldPrice: calculatedOldPrice,
      discount: discount,
    };
  });
};

  const fetchSubscriptionSalesSettings = async () => {
    setSubscriptionSalesLoading(true);
    try {
      const response = await fetch(`${apiUrl}/admin/subscription-sales`, {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "دریافت تنظیمات فروش ناموفق بود.");
      setSubscriptionSalesSettings({
        new_customer_purchases_enabled: payload.new_customer_purchases_enabled !== false,
        bot_addon_sales_enabled: payload.bot_addon_sales_enabled !== false,
        gateway_temporarily_disabled: payload?.gateway_temporarily_disabled === true,
        card_to_card_temporarily_disabled: payload?.card_to_card_temporarily_disabled === true,
      });
    } catch (error) {
      alert(error instanceof Error ? error.message : "دریافت تنظیمات فروش ناموفق بود.");
    } finally { setSubscriptionSalesLoading(false); }
  };

  const updateSubscriptionSalesSetting = async (
    key: "gateway_temporarily_disabled" | "card_to_card_temporarily_disabled" | "new_customer_purchases_enabled" | "bot_addon_sales_enabled",
    value: boolean,
  ) => {
    setSubscriptionSalesLoading(true);
    try {
      const response = await fetch(`${apiUrl}/admin/subscription-sales`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ [key]: value }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "ذخیره تنظیمات فروش ناموفق بود.");
      setSubscriptionSalesSettings({
        new_customer_purchases_enabled: payload.new_customer_purchases_enabled === true,
        bot_addon_sales_enabled: payload.bot_addon_sales_enabled === true,
        gateway_temporarily_disabled: payload?.gateway_temporarily_disabled === true,
        card_to_card_temporarily_disabled: payload?.card_to_card_temporarily_disabled === true,
      });
    } catch (error) {
      alert(error instanceof Error ? error.message : "ذخیره تنظیمات فروش ناموفق بود.");
    } finally { setSubscriptionSalesLoading(false); }
  };

  // 🔴 ذخیره قیمت‌ها به بک‌اند
  const savePricing = async () => {
    setPricingSaving(true);
    try {
      const res = await fetch(`${apiUrl}/admin/pricing/update`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(
          pricingPlans.map((p) => ({
            plan_id: p.id,
            price: p.price,
            old_price: p.oldPrice,
            discount: p.discount,
            popular: p.popular,
            temporarily_disabled: Boolean(p.temporarilyDisabled),
          }))
        ),
      });
      if (!res.ok) throw new Error("خطا در ذخیره");
      alert("✅ قیمت‌ها با موفقیت ذخیره شدند");
    } catch (err: any) {
      alert(err.message);
    } finally {
      setPricingSaving(false);
    }
  };


  const saveOverride = async (key: string, value: number) => {
  if (value < 0 || value > 100) {
      alert("مقدار باید بین ۰ تا ۱۰۰ باشد");
      return;
    }
    setOverrideSaving(true);
    try {
      const res = await fetch(`${apiUrl}/admin/site-stats/override`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ key, value }),
      });
      if (!res.ok) throw new Error("خطا در ذخیره");
      await fetchSiteStats();
    } catch (err: any) {
      alert(err.message);
    } finally {
      setOverrideSaving(false);
    }
  };



const toggleStatsVisibility = async () => {
  setStatsToggleLoading(true);

  try {
    const newState = !isStatsHidden;

    const res = await fetch(
      `${apiUrl}/admin/site-stats/toggle-visibility`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ hidden: newState }),
      }
    );

    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      throw new Error(data.detail || "خطا در تغییر وضعیت نمایش آمار");
    }

    await fetchSiteStats();

  } catch (err: any) {
    alert(err.message || "خطای نامشخص");
  } finally {
    setStatsToggleLoading(false);
  }
};
  


const handleDeleteSub = async (subId: number) => {
  if (!selectedUser) return;
  if (!confirm("این اشتراک حذف شود؟ (این عمل در تاریخچه تغییرات ثبت می‌شود)")) return;
  
  try {
    const res = await fetch(`${apiUrl}/admin/users/${selectedUser.id}/subscriptions/${subId}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "خطا در حذف");
    
    alert(data.message);
    
    // رفرش جزئیات کاربر
    const detailsRes = await fetch(`${apiUrl}/admin/users/${selectedUser.id}/details`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (detailsRes.ok) {
      const details = await detailsRes.json();
      setUserDetails(details);
      setSelectedSubscriptionId(String(details.subscriptions?.[0]?.id ?? ""));
    }
  } catch (err: any) {
    alert(err.message);
  }
};
  


  useEffect(() => {
    fetch(`${apiUrl}/admin/payments`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) => res.json())
      .then((data) => setPendingCount((data.items || []).length))
      .catch(() => {});
    fetchTicketStats();
    fetchBackups();
    fetchMaintenanceStatus();
    fetchStats();
    fetchSiteStats();
  }, [apiUrl, token]);
      
  useEffect(() => {
    if (activeTab !== "tools") return;
    fetchSystemHealth();
    const timer = setInterval(() => fetchSystemHealth(true), 30000);
    return () => clearInterval(timer);
  }, [activeTab, apiUrl, token]);

  useEffect(() => {
    const u = getUser();
    if (!u || !u.is_admin) {
      router.replace("/login");
      return;
    }
    setUserData(u);
    fetchData();
    if (activeTab === "verification") fetchSiteStats();
    if (activeTab === "pricing") { fetchPricing(); void fetchSubscriptionSalesSettings(); } // pricing and sales controls
  }, [router, activeTab]);
  
  const fetchData = async () => {
    setLoading(true);
    try {
      if (activeTab === "payments") {
        const res = await fetch(`${apiUrl}/admin/payments`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        const data = await res.json();
        if (res.ok) {
          setPayments(data.items || []);
          setPendingCount((data.items || []).length);
        }
      } else if (activeTab === "transactions" || activeTab === "zibal") {
        const res = await fetch(`${apiUrl}/admin/all-transactions`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        const data = await res.json();
        if (res.ok) setTransactions(data.items || []);
      } else if (activeTab === "users") {
        const res = await fetch(`${apiUrl}/admin/users`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        const data = await res.json();
        if (res.ok) setUsersList(data.items || []);
      } else if (activeTab === "refunds") {
        const res = await fetch(`${apiUrl}/admin/refunds`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        const data = await res.json();
        if (res.ok) setRefunds(data.items || []);
      } else if (activeTab === "pricing") {
        // 🔴 فراخوانی تابع دریافت قیمت‌ها هنگام باز شدن تب
        await fetchPricing();
      }
      fetchStats();
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };
  
  const { connected } = useAdminNotifications((n) => {
    setNotifications((prev) => [n, ...prev].slice(0, 5));
    fetchData();
    if (n.type === "new_ticket" || n.type === "ticket_reply") fetchTicketStats();
    if (n.type === "new_refund") {
      if (n.id != null) {
        if (seenRefundIdsRef.current === null) seenRefundIdsRef.current = new Set<number>();
        seenRefundIdsRef.current.add(Number(n.id));
      }
      fetchStats();
      fetch(`${apiUrl}/admin/refunds`, { headers: { Authorization: `Bearer ${token}` } }).then((r) => r.ok ? r.json() : null).then((d) => { if (d) setRefunds(d.items || []); }).catch(() => {});
    }
  });

  // پایش سبک درخواست‌های عودت؛ حتی اگر رویداد WebSocket سمت سرور ارسال نشود،
  // درخواست تازه در پنل مدیر با اعلان و شمارنده مشخص می‌شود.
  useEffect(() => {
    let alive = true;
    const checkRefunds = async () => {
      try {
        const res = await fetch(`${apiUrl}/admin/refunds/notification-summary`, { headers: { Authorization: `Bearer ${token}` }, cache: "no-store" });
        if (!res.ok) return;
        const data = await res.json();
        if (!alive) return;
        const items = data.items || [];
        setPendingRefundCount(Number(data.pending_count || 0));
        const currentIds = new Set<number>(items.map((r: any) => Number(r.id)));
        if (seenRefundIdsRef.current === null) {
          seenRefundIdsRef.current = currentIds;
        } else {
          const fresh = items.filter((r: any) => !seenRefundIdsRef.current!.has(Number(r.id)));
          if (fresh.length) {
            setNotifications((prev) => [
              ...fresh.slice(0, 3).map((r: any) => ({ type: "new_refund", message: `درخواست عودت جدید — ${Number(r.refund_amount || 0).toLocaleString("fa-IR")} تومان`, user_phone: r.user_phone, id: r.id })),
              ...prev,
            ].slice(0, 5));
            fetchStats();
          }
          seenRefundIdsRef.current = currentIds;
        }
      } catch {}
    };
    checkRefunds();
    const timer = setInterval(checkRefunds, 20000);
    return () => { alive = false; clearInterval(timer); };
  }, [apiUrl, token, activeTab]);

  const dismissNotification = (idx: number) =>
    setNotifications((prev) => prev.filter((_, i) => i !== idx));

  useEffect(() => {
    if (notifications.length === 0) return;
    const timers = notifications.map((_, idx) =>
      setTimeout(() => dismissNotification(idx), 15000)
    );
    return () => timers.forEach((t) => clearTimeout(t));
  }, [notifications.length]);

  const filteredUsers = usersList.filter((u) => {
    const matchSearch =
      u.phone.includes(searchQuery) ||
      (u.full_name && u.full_name.includes(searchQuery));
    if (!matchSearch) return false;

    if (statusFilter === "active") return u.is_active_sub || u.is_admin;
    if (statusFilter === "expired") return !u.is_active_sub && !u.is_admin;
    if (statusFilter === "inactive") return u.is_active === false;
    return true;
  });

  const sortedUsers = [...filteredUsers].sort((a, b) => {
    if (!sortConfig) return 0;
    const { key, direction } = sortConfig;
    const aVal = a[key] ?? "";
    const bVal = b[key] ?? "";
    if (aVal < bVal) return direction === "asc" ? -1 : 1;
    if (aVal > bVal) return direction === "asc" ? 1 : -1;
    return 0;
  });

  const filteredTransactions = useMemo(() => {
    if (!txSearchQuery.trim()) return transactions;
    const q = txSearchQuery.toLowerCase();
    return transactions.filter(
      (t) =>
        (t.user_phone || "").includes(q) ||
        (t.plan || "").toLowerCase().includes(q) ||
        (t.status || "").toLowerCase().includes(q) ||
        (t.id || "").toLowerCase().includes(q) ||
        (t.payment_method || "").toLowerCase().includes(q) ||
        (t.admin_note || "").toLowerCase().includes(q) ||
        (t.receipt_note || "").toLowerCase().includes(q)
    );
  }, [transactions, txSearchQuery]);

  const paginatedUsers = useMemo(() => sortedUsers.slice((usersPage - 1) * usersPageSize, usersPage * usersPageSize), [sortedUsers, usersPage, usersPageSize]);
  const paginatedPayments = useMemo(() => payments.slice((paymentsPage - 1) * paymentsPageSize, paymentsPage * paymentsPageSize), [payments, paymentsPage, paymentsPageSize]);
  const paginatedTransactions = useMemo(() => filteredTransactions.slice((transactionsPage - 1) * transactionsPageSize, transactionsPage * transactionsPageSize), [filteredTransactions, transactionsPage, transactionsPageSize]);
  const paginatedRefunds = useMemo(() => refunds.slice((refundsPage - 1) * refundsPageSize, refundsPage * refundsPageSize), [refunds, refundsPage, refundsPageSize]);
  const zibalTransactions = useMemo(() => transactions.filter((t) => t.payment_method === "zibal"), [transactions]);
  const zibalApproved = useMemo(() => zibalTransactions.filter((t) => t.status === "approved"), [zibalTransactions]);
  const zibalPending = useMemo(() => zibalTransactions.filter((t) => t.status === "pending"), [zibalTransactions]);
  const zibalRejected = useMemo(() => zibalTransactions.filter((t) => t.status === "rejected"), [zibalTransactions]);
  const zibalApprovedAmount = useMemo(() => zibalApproved.reduce((sum, t) => sum + Number(t.amount || 0), 0), [zibalApproved]);

  const requestSort = (key: string) => {
    let direction: "asc" | "desc" = "asc";
    if (
      sortConfig &&
      sortConfig.key === key &&
      sortConfig.direction === "asc"
    )
      direction = "desc";
    setSortConfig({ key, direction });
  };

  const openUserDetails = async (u: any) => {
    setSelectedUser(u);
    setIsModalOpen(true);
    setUserDetails(null);
    setExtStats(null);
    setSelectedSubscriptionId("");
    setAdjustDays(0);
    setNewPasswordForUser("");
    try {
      const res = await fetch(`${apiUrl}/admin/users/${u.id}/details`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await res.json();
      if (res.ok) {
        setUserDetails(data);
        setSelectedSubscriptionId(String(data.subscriptions?.[0]?.id ?? ""));
      }

      fetch(`${apiUrl}/admin/users/${u.id}/extension-stats`, {
        headers: { Authorization: `Bearer ${token}` },
      })
        .then((res) => (res.ok ? res.json() : null))
        .then((stats) => setExtStats(stats))
        .catch(console.error);
    } catch (err) {
      console.error(err);
    }
  };


  const requestConfirm = (
    type: "delete" | "admin" | "action" | "delete_backups",
    message: string,
    id?: number,
    endpoint?: string,
    backupNames?: string[]
  ) => {
    setConfirmAction({ type, id, endpoint, message, backupNames });
    setIsConfirmOpen(true);
  };

  const executeAction = async () => {
    if (!confirmAction) return;
    setIsConfirmOpen(false);
    try {
      if (confirmAction.type === "delete" && confirmAction.id) {
        const res = await fetch(
          `${apiUrl}/admin/users/${confirmAction.id}?hard_delete=${deleteHard}`,
          {
            method: "DELETE",
            headers: { Authorization: `Bearer ${token}` },
          }
        );
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail);
        alert(data.message);
        setIsModalOpen(false);
        fetchData();
      } else if (
        confirmAction.type === "delete_backups" &&
        confirmAction.backupNames
      ) {
        const res = await fetch(`${apiUrl}/admin/backups/delete`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({ names: confirmAction.backupNames }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail);
        alert(data.message);
        setSelectedBackups([]);
        fetchBackups();
      } else if (confirmAction.endpoint) {
        const res = await fetch(`${apiUrl}${confirmAction.endpoint}`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail);
        alert(data.message);

        if (selectedUser) {
          try {
            const detailsRes = await fetch(
              `${apiUrl}/admin/users/${selectedUser.id}/details`,
              { headers: { Authorization: `Bearer ${token}` } }
            );
            const detailsData = await detailsRes.json();
            if (detailsRes.ok) setUserDetails(detailsData);
          } catch (e) {
            console.error(e);
          }
        }

        fetchData();
      }
    } catch (err: any) {
      alert(err.message);
    }
  };

  const handleAction = async (
    id: number,
    endpoint: string,
    confirmMsg: string
  ) => {
    requestConfirm("action", confirmMsg, id, endpoint);
  };

  const handleChangePlan = (plan: string) => {
    requestConfirm(
      "action",
      `پلن کاربر به ${getPlanNameFa(plan)} تغییر کند؟`,
      selectedUser.id,
      `/admin/users/${selectedUser.id}/change-plan?plan=${plan}&send_sms=${sendSmsPlan}`
    );
  };

  const handleAdjustDays = () => {
    if (!selectedUser) return;
    if (!selectedSubscriptionId && (userDetails?.subscriptions?.length || 0) > 0) {
      alert("ابتدا اشتراک موردنظر را انتخاب کنید");
      return;
    }
    if (!adjustDays) {
      alert("تعداد روز باید غیرصفر باشد");
      return;
    }
    requestConfirm(
      "action",
      `تعداد ${adjustDays} روز به اشتراک شماره ${selectedSubscriptionId} اضافه/کم شود؟`,
      selectedUser.id,
      `/admin/users/${selectedUser.id}/adjust-days?days=${adjustDays}${selectedSubscriptionId ? `&sub_id=${selectedSubscriptionId}` : ""}&send_sms=${sendSmsDays}`
    );
  };

  const handleSetExpiryDate = async () => {
    if (!selectedUser || !newExpiryDate) return;
    if (!selectedSubscriptionId && (userDetails?.subscriptions?.length || 0) > 0) {
      alert("ابتدا اشتراک موردنظر را انتخاب کنید");
      return;
    }
    if (!/^\d{4}\/\d{2}\/\d{2}$/.test(newExpiryDate)) {
      alert("فرمت تاریخ باید به صورت ۱۴۰۵/۰۸/۱۷ باشد");
      return;
    }
    try {
      const token = localStorage.getItem("trademun_token");
      const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
      
      const res = await fetch(`${apiUrl}/admin/users/${selectedUser.id}/set-expiry-date`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          new_date_jalali: newExpiryDate,
          send_sms: sendSmsDays,
          sub_id: selectedSubscriptionId ? Number(selectedSubscriptionId) : null,
        }),
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "خطا در تغییر تاریخ");

      alert(data.message || "تاریخ با موفقیت تغییر کرد");
      setNewExpiryDate("");
      // Refresh both the user list and the selected user's subscription history.
      const detailsRes = await fetch(
        `${apiUrl}/admin/users/${selectedUser.id}/details`,
        { headers: { Authorization: `Bearer ${token}` } }
      );
      if (detailsRes.ok) setUserDetails(await detailsRes.json());
      await fetchData();
      
    } catch (err: any) {
      alert(err.message);
    }
  };
  
  const handleResetPassword = () => {
    if (!newPasswordForUser || newPasswordForUser.length < 6)
      return alert("رمز جدید باید حداقل ۶ حرف باشد");
    requestConfirm(
      "action",
      "رمز عبور کاربر ریست شود؟",
      selectedUser.id,
      `/admin/users/${selectedUser.id}/reset-password?new_password=${newPasswordForUser}`
    );
  };

  const handleActivateUser = () => {
    requestConfirm(
      "action",
      "کاربر فعال شود؟",
      selectedUser.id,
      `/admin/users/${selectedUser.id}/activate`
    );
  };

  const handleDeleteUser = async () => {
    try {
      const res = await fetch(
        `${apiUrl}/admin/users/${selectedUser.id}/ticket-count`,
        { headers: { Authorization: `Bearer ${token}` } }
      );
      const data = await res.json();

      if (data.count > 0) {
        if (
          !confirm(
            `⚠️ این کاربر ${data.count} تیکت دارد. با حذف کاربر، تمام تیکت‌ها و پیام‌های آن‌ها هم پاک می‌شوند. مطمئنی؟`
          )
        )
          return;
      }

      requestConfirm(
        "delete",
        deleteHard
          ? "کاربر و تمام داده‌های مرتبط برای همیشه حذف شوند؟"
          : "کاربر غیرفعال شود؟ (قابل بازگشت)",
        selectedUser.id
      );
    } catch {
      requestConfirm(
        "delete",
        deleteHard
          ? "کاربر و تمام داده‌های مرتبط برای همیشه حذف شوند؟"
          : "کاربر غیرفعال شود؟ (قابل بازگشت)",
        selectedUser.id
      );
    }
  };

  const handleAddUser = async () => {
    if (!newUserPhone || newUserPhone.length < 11)
      return alert("شماره موبایل نامعتبر است");
    try {
      const res = await fetch(
        `${apiUrl}/admin/users/add?phone=${newUserPhone}&full_name=${newUserName}&plan=${newUserPlan}&days=${newUserDays}&send_sms=${newUserSendSms}`,
        { method: "POST", headers: { Authorization: `Bearer ${token}` } }
      );
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail);
      alert(data.message);
      setIsAddModalOpen(false);
      setNewUserPhone("");
      setNewUserName("");
      fetchData();
    } catch (err: any) {
      alert(err.message);
    }
  };

  const toggleMaintenance = async (enable: boolean) => {
    if (enable && !confirm("آیا مطمئنید؟ سایت برای همه کاربران غیرفعال می‌شود."))
      return;
    setMaintenanceLoading(true);
    try {
      const res = await fetch(
        `${apiUrl}/admin/maintenance/${enable ? "enable" : "disable"}`,
        {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
        }
      );
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail);
      setIsMaintenance(enable);
      alert(data.message);
    } catch (err: any) {
      alert(err.message);
    } finally {
      setMaintenanceLoading(false);
    }
  };

  const handleBackup = async () => {
    setBackupLoading(true);
    try {
      const res = await fetch(`${apiUrl}/admin/backup`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.detail || "خطا در بک‌آپ");
      }

      alert(
        `✅ بک‌آپ "${data.name}" با موفقیت ساخته شد.\n\nحجم: ${(data.size / 1024).toFixed(1)} KB`
      );
      fetchBackups();
    } catch (err: any) {
      console.error("Backup error:", err);
      alert(err.message || "خطا در بک‌آپ");
    } finally {
      setBackupLoading(false);
    }
  };

  const handleExcel = async () => {
    try {
      const res = await fetch(`${apiUrl}/admin/users/excel`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("خطا");
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `trademun-users-${new Date().toISOString().slice(0, 19).replace(/:/g, "-")}.xlsx`;
      a.click();
    } catch (err) {
      alert("خطا");
    }
  };

  const handleTxExcel = async () => {
    try {
      const res = await fetch(`${apiUrl}/admin/transactions/excel`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("خطا");
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `trademun-transactions-${new Date().toISOString().slice(0, 19).replace(/:/g, "-")}.xlsx`;
      a.click();
    } catch (err) {
      alert("خطا در خروجی اکسل");
    }
  };

  const openTxDetail = (tx: any) => {
    setSelectedTx(tx);
    setTxNewAmount(tx.amount || 0);
    setTxNewStatus(tx.status);
    setTxNewNote(tx.admin_note || "");
    setTxSendSms(true);
    setIsTxDetailOpen(true);
  };

  const saveTxDetail = async () => {
    if (!selectedTx) return;
    setTxDetailLoading(true);
    try {
      if (txNewAmount !== selectedTx.amount) {
        await fetch(
          `${apiUrl}/admin/transactions/${selectedTx.id}/amount?amount=${txNewAmount}`,
          {
            method: "PATCH",
            headers: { Authorization: `Bearer ${token}` },
          }
        );
      }

      if (txNewStatus !== selectedTx.status) {
        await fetch(
          `${apiUrl}/admin/transactions/${selectedTx.id}/status?new_status=${txNewStatus}&send_sms=${txSendSms}`,
          {
            method: "PATCH",
            headers: { Authorization: `Bearer ${token}` },
          }
        );
      }

      if (txNewNote !== selectedTx.admin_note) {
        await fetch(
          `${apiUrl}/admin/transactions/${selectedTx.id}/note`,
          {
            method: "PATCH",
            headers: {
              "Content-Type": "application/json",
              Authorization: `Bearer ${token}`,
            },
            body: JSON.stringify({ admin_note: txNewNote }),
          }
        );
      }

      alert("تغییرات با موفقیت ذخیره شد");
      setIsTxDetailOpen(false);
      fetchData();
    } catch (err: any) {
      alert(err.message);
    } finally {
      setTxDetailLoading(false);
    }
  };

  const handleApproveWithNote = async () => {
    if (!noteAction) return;
    setNoteLoading(true);
    try {
      const res = await fetch(
        `${apiUrl}/admin/payments/${noteAction.id}/${noteAction.type}`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({ admin_note: noteText }),
        }
      );
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "خطا");
      alert(data.message);
      setIsNoteModalOpen(false);
      setNoteText("");
      fetchData();
    } catch (err: any) {
      alert(err.message);
    } finally {
      setNoteLoading(false);
    }
  };

  const handleCreateRefund = async () => {
    if (!selectedUser) return;
    if (!selectedSubscriptionId) {
      alert("ابتدا اشتراک موردنظر برای عودت را انتخاب کنید");
      return;
    }
    if (refundAmount <= 0) {
      alert("مبلغ عودت باید بیشتر از صفر باشد");
      return;
    }
    setRefundLoading(true);
    try {
      const res = await fetch(
        `${apiUrl}/admin/users/${selectedUser.id}/refund`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            sub_id: Number(selectedSubscriptionId),
            new_plan: "no_change",
            refund_amount: refundAmount,
            admin_note: refundNote || undefined,
          }),
        }
      );
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "خطا");
      alert(data.message);
      setIsRefundModalOpen(false);
      setIsModalOpen(false);
      fetchData();
    } catch (err: any) {
      alert(err.message);
    } finally {
      setRefundLoading(false);
    }
  };

  const handleApproveRefund = async () => {
    if (!refundApprovalTarget || refundApprovalLoading) return;
    setRefundApprovalLoading(true);
    try {
      const res = await fetch(
        `${apiUrl}/admin/refunds/${refundApprovalTarget.id}/approve`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({ admin_note: refundApprovalNote.trim() }),
        }
      );
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "تایید عودت ناموفق بود");
      setRefundApprovalTarget(null);
      setRefundApprovalNote("");
      alert(data.message);
      fetchData();
    } catch (err: any) {
      alert(err.message);
    } finally {
      setRefundApprovalLoading(false);
    }
  };

  const toggleBackupSelection = (name: string) => {
    setSelectedBackups((prev) =>
      prev.includes(name) ? prev.filter((n) => n !== name) : [...prev, name]
    );
  };

  const toggleAllBackups = () => {
    if (selectedBackups.length === backups.length) {
      setSelectedBackups([]);
    } else {
      setSelectedBackups(backups.map((b) => b.name));
    }
  };

  if (!user)
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#030712] text-white">
        در حال بارگذاری...
      </div>
    );

  const activeUsersCount = usersList.filter(
    (u) => u.is_active_sub || u.is_admin
  ).length;

  return (
    <div data-responsive-scope="admin" className="flex min-h-screen min-w-0 flex-col bg-[#030712] text-white">
      <div className="pointer-events-none fixed left-4 right-4 top-20 z-[100] flex flex-col gap-2 sm:left-auto sm:right-4 sm:w-96">
        <AnimatePresence>
          {notifications.map((n, idx) => (
            <motion.div
              key={idx}
              initial={{ opacity: 0, x: 50 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: 50 }}
              onClick={() => { if (n.type === "new_refund") setActiveTab("refunds"); }}
              className={`pointer-events-auto flex items-start gap-3 rounded-xl border bg-[#0b151f] p-4 shadow-lg backdrop-blur-sm ${n.type === "new_refund" ? "cursor-pointer border-purple-400/60 shadow-purple-950/40" : "border-[#d6ad60]/40"}`}
            >
              <div
                className={`rounded-lg p-2 ${
                  n.type === "new_refund" ? "bg-purple-500/20" : n.type === "new_user" ? "bg-blue-500/20" : "bg-[#d6ad60]/20"
                }`}
              >
                <Bell
                  className={`h-5 w-5 ${
                    n.type === "new_refund" ? "text-purple-300" : n.type === "new_user" ? "text-blue-400" : "text-[#d6ad60]"
                  }`}
                />
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-bold text-white">
                  {n.message || "نوتیف جدید"}
                </p>
                {n.user_phone && (
                  <p className="dir-ltr mt-1 font-mono text-xs text-gray-400">
                    {n.user_phone}
                  </p>
                )}
              </div>
              <button
                onClick={() => dismissNotification(idx)}
                className="text-gray-400 transition-colors hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>

      <Header />
      <main className="container mx-auto w-full min-w-0 max-w-6xl flex-1 space-y-5 p-4 py-8">
        {/* ═══ هدر ═══ */}
        <div className="flex flex-col items-center justify-between gap-4 sm:flex-row">
          <div className="flex items-center gap-3">
            <div className="rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/10 p-2 shadow-sm">
              <Crown className="h-6 w-6 text-[#d6ad60]" />
            </div>
            <div>
              <h1 className="font-display text-2xl font-bold text-white">
                اتاق فرمان
              </h1>
              <p className="flex items-center gap-2 text-sm text-gray-400">
                خوش آمدید، {user.full_name || "مدیر"}
                <span className="ml-2 flex items-center gap-1 text-[10px]">
                  <span
                    className={`h-2 w-2 rounded-full ${
                      connected ? "animate-pulse bg-green-500" : "bg-red-500"
                    }`}
                  />
                  {connected ? "متصل" : "قطع"}
                </span>
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link href="/">
              <Button
                variant="outline"
                size="sm"
                className="gap-2 border-white/10 text-gray-300 hover:bg-[#0b151f] hover:text-white"
              >
                <Home className="h-4 w-4" />
                صفحه اصلی
              </Button>
            </Link>
            <Button
              variant="destructive"
              size="sm"
              onClick={() => {
                removeToken();
                router.replace("/login");
              }}
              className="gap-2"
            >
              <LogOut className="h-4 w-4" />
              خروج
            </Button>
          </div>
        </div>

        {/* ═══ ردیف ۱: ۴ کارت اصلی ═══ */}
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 sm:gap-4">
          <button
            onClick={() => setActiveTab("users")}
            className="flex items-center gap-2 rounded-xl border border-white/10 bg-[#0b151f] p-3 text-right shadow-sm transition-all hover:border-[#d6ad60]/40 hover:bg-[#111f2b] sm:gap-4 sm:p-4"
          >
            <div className="rounded-xl bg-[#d6ad60]/10 p-2 text-[#d6ad60] sm:p-3">
              <Users className="h-4 w-4 sm:h-6 sm:w-6" />
            </div>
            <div>
              <p className="text-[10px] text-gray-400 sm:text-xs">کل کاربران</p>
              <p className="text-lg font-bold text-white sm:text-2xl">
                {usersList.length}
              </p>
            </div>
          </button>

          <button
            onClick={() => setActiveTab("users")}
            className="flex items-center gap-2 rounded-xl border border-white/10 bg-[#0b151f] p-3 text-right shadow-sm transition-all hover:border-[#d6ad60]/40 hover:bg-[#111f2b] sm:gap-4 sm:p-4"
          >
            <div className="rounded-xl bg-green-500/10 p-2 text-green-400 sm:p-3">
              <TrendingUp className="h-4 w-4 sm:h-6 sm:w-6" />
            </div>
            <div>
              <p className="text-[10px] text-gray-400 sm:text-xs">
                کاربران فعال
              </p>
              <p className="text-lg font-bold text-white sm:text-2xl">
                {activeUsersCount}
              </p>
            </div>
          </button>

          <button
            onClick={() => setActiveTab("payments")}
            className="relative flex items-center gap-2 rounded-xl border border-white/10 bg-[#0b151f] p-3 text-right shadow-sm transition-all hover:border-[#d6ad60]/40 hover:bg-[#111f2b] sm:gap-4 sm:p-4"
          >
            {/* 🔴 نشانگر تعداد */}
            {pendingCount > 0 && (
              <div className="absolute right-0 top-0 flex h-12 w-12 items-start justify-end rounded-bl-full bg-[#d6ad60]/10 p-1.5 sm:h-16 sm:w-16 sm:p-2">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#d6ad60] sm:h-2 sm:w-2"></span>
              </div>
            )}
            <div className="rounded-xl bg-yellow-500/10 p-2 text-yellow-400 sm:p-3">
              <CreditCard className="h-4 w-4 sm:h-6 sm:w-6" />
            </div>
            <div>
              <p className="text-[10px] text-gray-400 sm:text-xs">درخواست‌های در حال بررسی</p>
              <p className="text-lg font-bold text-white sm:text-2xl">{pendingCount}</p>
            </div>
          </button>

          <Link href="/admin/tickets">
            <div className="group relative flex w-full cursor-pointer items-center gap-2 overflow-hidden rounded-xl border border-white/10 bg-[#0b151f] p-3 text-right shadow-sm transition-all hover:border-[#d6ad60]/40 hover:bg-[#111f2b] sm:gap-4 sm:p-4">
              {ticketStats?.unread_count > 0 && (
                <div className="absolute right-0 top-0 flex h-12 w-12 items-start justify-end rounded-bl-full bg-[#d6ad60]/10 p-1.5 sm:h-16 sm:w-16 sm:p-2">
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#d6ad60] sm:h-2 sm:w-2"></span>
                </div>
              )}
              <div className="rounded-xl bg-blue-500/10 p-2 text-blue-400 transition-transform group-hover:scale-110 sm:p-3">
                <MessageSquare className="h-4 w-4 sm:h-6 sm:w-6" />
              </div>
              <div className="flex-1">
                <p className="text-[10px] text-gray-400 sm:text-xs">تیکت‌ها</p>
                <div className="mt-0.5 flex items-center gap-1.5 sm:gap-2">
                  <p className="text-lg font-bold text-white sm:text-2xl">
                    {ticketStats?.open_count || 0}{" "}
                    <span className="text-[10px] font-normal text-gray-500 sm:text-sm">
                      باز
                    </span>
                  </p>
                  {ticketStats?.unread_count > 0 && (
                    <span className="rounded-full bg-[#d6ad60] px-1.5 py-0.5 text-[8px] font-bold text-[#101827] sm:text-[10px]">
                      {ticketStats.unread_count} جدید
                    </span>
                  )}
                </div>
              </div>
            </div>
          </Link>
        </div>

        {/* ═══ ردیف ۲: ۴ کارت مالی ═══ */}
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 sm:gap-4">
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.5 }}
            className="flex items-center gap-2 rounded-xl border border-white/10 bg-[#0b151f] p-3 text-right shadow-sm sm:gap-4 sm:p-4"
          >
            <div className="rounded-xl bg-green-500/10 p-2 text-green-400 sm:p-3">
              <TrendingUp className="h-4 w-4 sm:h-6 sm:w-6" />
            </div>
            <div>
              <p className="text-[10px] text-gray-400 sm:text-xs">درآمد کل</p>
              <p
                className="text-sm font-bold text-white sm:text-xl"
                dir="ltr"
              >
                {(stats?.total_revenue || 0).toLocaleString("fa-IR")}
                <span className="mr-1 text-[8px] text-gray-500 sm:text-[10px]">
                  تومان
                </span>
              </p>
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.6 }}
            className="flex items-center gap-2 rounded-xl border border-white/10 bg-[#0b151f] p-3 text-right shadow-sm sm:gap-4 sm:p-4"
          >
            <div className="rounded-xl bg-purple-500/10 p-2 text-purple-400 sm:p-3">
              <RefreshCw className="h-4 w-4 sm:h-6 sm:w-6" />
            </div>
            <div>
              <p className="text-[10px] text-gray-400 sm:text-xs">جمع عودت‌ها</p>
              <p
                className="text-sm font-bold text-white sm:text-xl"
                dir="ltr"
              >
                {(stats?.total_refunded || 0).toLocaleString("fa-IR")}
                <span className="mr-1 text-[8px] text-gray-500 sm:text-[10px]">
                  تومان
                </span>
              </p>
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.7 }}
            className="flex items-center gap-2 rounded-xl border border-white/10 bg-[#0b151f] p-3 text-right shadow-sm sm:gap-4 sm:p-4"
          >
            <div className="rounded-xl bg-blue-500/10 p-2 text-blue-400 sm:p-3">
              <DollarSign className="h-4 w-4 sm:h-6 sm:w-6" />
            </div>
            <div>
              <p className="text-[10px] text-gray-400 sm:text-xs">
                درآمد خالص
              </p>
              <p
                className="text-sm font-bold text-white sm:text-xl"
                dir="ltr"
              >
                {(stats?.net_revenue || 0).toLocaleString("fa-IR")}
                <span className="mr-1 text-[8px] text-gray-500 sm:text-[10px]">
                  تومان
                </span>
              </p>
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.8 }}
            onClick={() => setActiveTab("refunds")}
            className="flex cursor-pointer items-center gap-2 rounded-xl border border-amber-500/20 bg-amber-500/5 p-3 text-right shadow-sm transition hover:border-amber-400/50 sm:gap-4 sm:p-4"
          >
            <div className="rounded-xl bg-yellow-500/10 p-2 text-yellow-400 sm:p-3">
              <Hourglass className="h-4 w-4 sm:h-6 sm:w-6" />
            </div>
            <div>
              <p className="text-[10px] text-gray-400 sm:text-xs">
                درخواست‌های عودت
              </p>
              <p className="text-lg font-bold text-white sm:text-xl">
                {Math.max(pendingRefundCount, stats?.pending_refunds || 0)}
                <span className="mr-1 text-[8px] text-gray-500 sm:text-[10px]">
                  مورد
                </span>
              </p>
            </div>
          </motion.div>
        </div>

        {/* ═══ تب‌ها ═══ */}
        <motion.div 
          className="relative border-b border-white/10 pb-2"
          drag="x"
          dragConstraints={{ left: 0, right: 0 }}
          dragElastic={0.1}
          onDragEnd={(e, { offset }) => {
            const swipe = offset.x;
            if (swipe < -50) {
              // سوایپ به چپ
              const tabs: TabKey[] = ["users", "payments", "transactions", "tools", "broadcasts", "verification", "trading_bot", "blog"];
              const idx = tabs.indexOf(activeTab);
              if (idx < tabs.length - 1) setActiveTab(tabs[idx + 1]);
            } else if (swipe > 50) {
              // سوایپ به راست
              const tabs: TabKey[] = ["users", "payments", "transactions", "tools", "broadcasts", "verification", "trading_bot", "blog"];
              const idx = tabs.indexOf(activeTab);
              if (idx > 0) setActiveTab(tabs[idx - 1]);
            }
          }}
        ></motion.div>

          <div className="flex w-full gap-1 overflow-x-auto whitespace-nowrap scroll-smooth px-2 pb-1 [scrollbar-width:none] md:w-auto">
            <Button
              variant={activeTab === "users" ? "default" : "ghost"}
              onClick={() => setActiveTab("users")}
              className={`shrink-0 gap-2 ${
                activeTab === "users"
                  ? "bg-[#d6ad60] text-[#101827] hover:bg-[#d6ad60]/90"
                  : "text-gray-400 hover:bg-white/5 hover:text-white"
              }`}
            >
              <Users className="h-4 w-4" />
              <span className="hidden sm:inline">کاربران</span>
            </Button>
            <Button
              variant={activeTab === "payments" ? "default" : "ghost"}
              onClick={() => setActiveTab("payments")}
              className={`relative shrink-0 gap-2 ${
                activeTab === "payments"
                  ? "bg-[#d6ad60] text-[#101827] hover:bg-[#d6ad60]/90"
                  : "text-gray-400 hover:bg-white/5 hover:text-white"
              }`}
            >
              {pendingCount > 0 && (
                <span className="absolute -top-1 -right-1 flex h-3 w-3 items-center justify-center rounded-full bg-red-500 text-[8px] font-bold text-white shadow-sm">
                  {pendingCount}
                </span>
              )}
              <CreditCard className="h-4 w-4" />
              <span className="hidden sm:inline">در حال بررسی</span>
            </Button>
            <Button
              variant={activeTab === "transactions" ? "default" : "ghost"}
              onClick={() => setActiveTab("transactions")}
              className={`shrink-0 gap-2 ${
                activeTab === "transactions"
                  ? "bg-[#d6ad60] text-[#101827] hover:bg-[#d6ad60]/90"
                  : "text-gray-400 hover:bg-white/5 hover:text-white"
              }`}
            >
              <History className="h-4 w-4" />
              <span className="hidden sm:inline">تراکنش‌ها</span>
            </Button>
            <Button
              variant={activeTab === "refunds" ? "default" : "ghost"}
              onClick={() => setActiveTab("refunds")}
              className={`shrink-0 gap-2 ${
                activeTab === "refunds"
                  ? "bg-[#d6ad60] text-[#101827] hover:bg-[#d6ad60]/90"
                  : "text-gray-400 hover:bg-white/5 hover:text-white"
              }`}
            >
              <RefreshCw className="h-4 w-4" />
              <span className="hidden sm:inline">عودت‌ها</span>
              {pendingRefundCount > 0 && <span className="absolute -top-1 -left-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-purple-500 px-1 text-[9px] font-bold text-white">{pendingRefundCount > 99 ? "99+" : pendingRefundCount}</span>}
            </Button>
            <Button
              variant="ghost"
              onClick={() => { setTransactionsPage(1); setActiveTab("zibal"); }}
              className={`shrink-0 gap-2 ${
                activeTab === "zibal"
                  ? "bg-[#d6ad60] text-[#101827] hover:bg-[#d6ad60]/90"
                  : "text-gray-400 hover:bg-white/5 hover:text-white"
              }`}
            >
              <Wallet className="h-4 w-4" />
              <span className="hidden sm:inline">زیبال</span>
            </Button>

     <Link href="/admin/tickets">
       <Button
        variant="ghost" className="shrink-0 gap-2 text-gray-400 hover:bg-[#0b151f] hover:text-white">
                <MessageSquare className="h-4 w-4" />
                <span className="hidden sm:inline">تیکت‌ها</span>
            </Button>
            </Link>

            <Button
              variant={activeTab === "tools" ? "default" : "ghost"}
              onClick={() => setActiveTab("tools")}
              className={`shrink-0 gap-2 ${
                activeTab === "tools"
                  ? "bg-[#d6ad60] text-[#101827] hover:bg-[#d6ad60]/90"
                  : "text-gray-400 hover:bg-white/5 hover:text-white"
              }`}
            >
              <Wrench className="h-4 w-4" />
              <span className="hidden sm:inline">ابزارها</span>
            </Button>
            <Button
              variant={activeTab === "analytics" ? "default" : "ghost"}
              onClick={() => setActiveTab("analytics")}
              className={"shrink-0 gap-2 " + (activeTab === "analytics" ? "bg-[#d6ad60] text-[#101827] hover:bg-[#d6ad60]/90" : "text-gray-400 hover:bg-white/5 hover:text-white")}
            >
              <BarChart3 className="h-4 w-4" />
              <span className="hidden sm:inline">آمار</span>
            </Button>
            <Button
              variant={activeTab === "broadcasts" ? "default" : "ghost"}
              onClick={() => setActiveTab("broadcasts")}
              className={"shrink-0 gap-2 " + (activeTab === "broadcasts" ? "bg-[#d6ad60] text-[#101827] hover:bg-[#d6ad60]/90" : "text-gray-400 hover:bg-white/5 hover:text-white")}
            >
              <Bell className="h-4 w-4" />
              <span className="hidden sm:inline">پیام عمومی</span>
            </Button>

            {/* 🔴 فاز ۱۴.۹.۱۲ — راستی‌آزمایی */}
            <Button
              variant={activeTab === "verification" ? "default" : "ghost"}
              onClick={() => setActiveTab("verification")}
              className={`shrink-0 gap-2 ${
                activeTab === "verification"
                  ? "bg-[#d6ad60] text-[#101827] hover:bg-[#d6ad60]/90"
                  : "text-gray-400 hover:bg-white/5 hover:text-white"
              }`}
            >
              <Target className="h-4 w-4" />
              <span className="hidden sm:inline">راستی‌آزمایی</span>
            </Button>

            <Button
              variant={activeTab === "pricing" ? "default" : "ghost"}
              onClick={() => setActiveTab("pricing")}
              className={`shrink-0 gap-2 ${
                activeTab === "pricing"
                  ? "bg-[#d6ad60] text-[#101827] hover:bg-[#d6ad60]/90"
                  : "text-gray-400 hover:bg-white/5 hover:text-white"
              }`}
            >
              <DollarSign className="h-4 w-4" />
              <span className="hidden sm:inline">مدیریت قیمت‌ها</span>
            </Button>
            <Button
              variant={activeTab === "trading_bot" ? "default" : "ghost"}
              onClick={() => setActiveTab("trading_bot")}
              className={`shrink-0 gap-2 ${activeTab === "trading_bot" ? "bg-[#d6ad60] text-[#101827] hover:bg-[#d6ad60]/90" : "text-gray-400 hover:bg-white/5 hover:text-white"}`}
            >
              <Bot className="h-4 w-4" />
              <span className="hidden sm:inline">پایش ربات</span>
            </Button>
            <Button variant={activeTab === "blog" ? "default" : "ghost"} onClick={() => setActiveTab("blog")} className={`shrink-0 gap-2 ${activeTab === "blog" ? "bg-[#d6ad60] text-[#101827] hover:bg-[#d6ad60]/90" : "text-gray-400 hover:bg-white/5 hover:text-white"}`}><BookOpen className="h-4 w-4" /><span className="hidden sm:inline">بلاگ</span></Button>

          </div>

        {activeTab === "trading_bot" && <TradingBotDiagnosticsPanel />}

        {/* ═══ تب users ═══ */}
        {activeTab === "users" && (
          <div className="space-y-4">
            <div className="flex flex-col justify-between gap-2 sm:flex-row">
              <div className="flex flex-1 flex-col gap-2 sm:flex-row">
                <div className="relative flex-1">
                  <Search className="absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-500" />
                  <Input
                    placeholder="جستجوی شماره یا نام..."
                    value={searchQuery}
                    onChange={(e) => { setSearchQuery(e.target.value); setUsersPage(1); }}
                    className="h-11 rounded-xl border-white/10 bg-[#0b151f] pl-4 pr-10 text-white"
                  />
                </div>
                <select
                  value={statusFilter}
                  onChange={(e) => { setStatusFilter(e.target.value as any); setUsersPage(1); }}
                  className="h-11 rounded-xl border border-white/10 bg-[#0b151f] px-4 text-sm text-white"
                >
                  <option value="all">همه ({usersList.length})</option>
                  <option value="active">فعال ({activeUsersCount})</option>
                  <option value="expired">
                    منقضی ({usersList.length - activeUsersCount})
                  </option>
                  <option value="inactive">
                    غیرفعال (
                    {usersList.filter((u) => u.is_active === false).length})
                  </option>
                </select>
              </div>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setIsAddModalOpen(true)}
                  className="h-11 gap-2 border-green-500/30 px-4 text-green-400 hover:bg-green-500/10"
                >
                  <UserPlus className="h-4 w-4" />
                  افزودن
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleExcel}
                  className="h-11 gap-2 border-green-500/30 px-4 text-green-400 hover:bg-green-500/10"
                >
                  <Download className="h-4 w-4" />
                  اکسل
                </Button>
              </div>
            </div>
            {loading ? (
              <p className="py-4 text-center text-gray-400">در حال دریافت...</p>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-white/10 bg-[#0b151f] shadow-sm backdrop-blur-sm">
                <table className="w-full text-right text-sm">
                  <thead className="bg-[#0b151f] text-gray-400">
                    <tr>
                      <th
                        className="cursor-pointer px-3 py-3 font-medium hover:text-[#d6ad60]"
                        onClick={() => requestSort("phone")}
                      >
                        شماره{" "}
                        {sortConfig?.key === "phone" && (
                          <ArrowUpDown className="inline h-3 w-3" />
                        )}
                      </th>
                      <th
                        className="cursor-pointer px-3 py-3 font-medium hover:text-[#d6ad60]"
                        onClick={() => requestSort("full_name")}
                      >
                        نام{" "}
                        {sortConfig?.key === "full_name" && (
                          <ArrowUpDown className="inline h-3 w-3" />
                        )}
                      </th>
                      <th className="px-3 py-3 font-medium">نقش</th>
                      <th
                        className="cursor-pointer px-3 py-3 font-medium hover:text-[#d6ad60]"
                        onClick={() => requestSort("plan")}
                      >
                        پلن{" "}
                        {sortConfig?.key === "plan" && (
                          <ArrowUpDown className="inline h-3 w-3" />
                        )}
                      </th>
                      <th
                        className="cursor-pointer px-3 py-3 font-medium hover:text-[#d6ad60]"
                        onClick={() => requestSort("end_date")}
                      >
                        اعتبار{" "}
                        {sortConfig?.key === "end_date" && (
                          <ArrowUpDown className="inline h-3 w-3" />
                        )}
                      </th>
                      <th
                        className="cursor-pointer px-3 py-3 font-medium hover:text-[#d6ad60]"
                        onClick={() => requestSort("last_seen_at")}
                      >
                        آخرین حضور{" "}
                        {sortConfig?.key === "last_seen_at" && (
                          <ArrowUpDown className="inline h-3 w-3" />
                        )}
                      </th>
                      <th
                        className="cursor-pointer px-3 py-3 font-medium hover:text-[#d6ad60]"
                        onClick={() => requestSort("created_at")}
                      >
                        عضویت{" "}
                        {sortConfig?.key === "created_at" && (
                          <ArrowUpDown className="inline h-3 w-3" />
                        )}
                      </th>
                      <th className="px-3 py-3 font-medium">عملیات</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {sortedUsers.length === 0 ? (
                      <tr>
                        <td
                          colSpan={8}
                          className="py-8 text-center text-gray-400"
                        >
                          کاربری یافت نشد.
                        </td>
                      </tr>
                    ) : (
                      paginatedUsers.map((u) => (
                        <tr
                          key={u.id}
                          className="transition-colors hover:bg-[#0b151f]"
                        >
                          <td className="px-3 py-3">
                            <div className="flex items-center gap-2">
                              <span className="dir-ltr font-mono text-xs font-bold text-white">
                                {u.phone}
                              </span>
                            </div>
                          </td>
                          <td className="px-3 py-3 text-xs text-gray-300">
                            {u.full_name}
                          </td>
                          <td className="px-3 py-3">
                            {u.is_admin ? (
                              <span className="flex w-fit items-center gap-1 rounded bg-green-500/10 px-2 py-1 text-[10px] font-bold text-green-400">
                                <ShieldAlert className="h-3 w-3" /> مدیر
                              </span>
                            ) : u.is_active === false ? (
                              <span className="flex w-fit items-center gap-1 rounded bg-gray-500/10 px-2 py-1 text-[10px] font-bold text-gray-500">
                                <span className="h-2 w-2 rounded-full bg-gray-500" />{" "}
                                غیرفعال
                              </span>
                            ) : (
                              <span className="text-[10px] text-gray-400">
                                کاربر
                              </span>
                            )}
                          </td>
                          <td className="px-3 py-3">
                            <span className="rounded bg-[#d6ad60]/10 px-2 py-1 text-[10px] font-bold text-[#d6ad60]">
                              {getPlanNameFa(u.plan)}
                            </span>
                          </td>
                          <td className="px-3 py-3">
                            <div className="flex items-center gap-2">
                              <span
                                className={`h-2 w-2 rounded-full ${statusDot(u.sub_status)}`}
                              />
                              <span className="text-[10px] text-gray-400">
                                {u.is_admin ? "نامحدود" : formatFaDate(u.end_date)}
                              </span>
                            </div>
                          </td>
                          <td className="px-3 py-3 text-[10px] text-gray-400">
                            {u.last_seen_at ? (
                              u.online_today ? (
                                <span className="font-semibold text-emerald-300">امروز · {formatFaDateTime(u.last_seen_at)}</span>
                              ) : formatFaDateTime(u.last_seen_at)
                            ) : "—"}
                          </td>
                          <td className="px-3 py-3 text-[10px] text-gray-400">
                            {formatFaDate(u.created_at)}
                          </td>
                          <td className="px-3 py-3">
                            <div className="flex items-center gap-2">
                              {u.extension_downloaded && (
                                <span
                                  title="افزونه را دانلود کرده"
                                  className="flex h-5 w-5 items-center justify-center rounded-full bg-green-500/20 text-green-400"
                                >
                                  <CheckCircle2 className="h-3 w-3" />
                                </span>
                              )}
                              {u.trading_bot_active && (
                                <span title="اشتراک ربات فعال دارد" className="flex h-5 w-5 items-center justify-center rounded-full bg-[#d6ad60]/15 text-[#e2c17e]">
                                  <Bot className="h-3.5 w-3.5" />
                                </span>
                              )}
                              <Button
                                size="sm"
                                variant="outline"
                                className="h-7 gap-1 border-white/10 text-[10px] text-gray-300 hover:bg-white/10 hover:text-white"
                                onClick={() => openUserDetails(u)}
                              >
                                <History className="h-3 w-3" /> جزئیات
                              </Button>
                            </div>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            )}
            <AdminPagination page={usersPage} total={sortedUsers.length} pageSize={usersPageSize} onPageChange={setUsersPage} onPageSizeChange={setUsersPageSize} />
          </div>
        )}

        {/* ═══ تب payments ═══ */}
        {activeTab === "payments" && (
          <div className="space-y-4">
            {loading ? (
              <p className="py-4 text-center text-gray-400">در حال دریافت...</p>
            ) : payments.length === 0 ? (
              <div className="rounded-xl border border-white/10 bg-[#0b151f] py-10 text-center text-gray-400 backdrop-blur-sm">
                هیچ درخواستی نیست.
              </div>
            ) : (
              paginatedPayments.map((p) => (
                <motion.div
                  key={p.id}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="flex flex-col items-start justify-between gap-4 rounded-xl border border-white/10 bg-[#0b151f] p-4 shadow-lg backdrop-blur-sm transition-colors hover:border-[#d6ad60]/30 md:flex-row md:items-center"
                >
                  <div className="w-full space-y-3">
                    <div className="flex flex-wrap items-center gap-3">
                      <span className="dir-ltr rounded bg-white/10 px-2 py-1 font-mono text-base font-bold text-white">
                        {p.user_phone}
                      </span>
                      <span className="rounded-full bg-[#d6ad60]/10 px-3 py-1 text-xs font-bold text-[#d6ad60]">
                        {getPlanNameFa(p.plan)}
                      </span>
                      {p.status === "needs_review" && (
                        <span className="rounded-full border border-orange-500/30 bg-orange-500/10 px-2 py-1 text-[10px] font-bold text-orange-300">
                          نیازمند بررسی دستی
                        </span>
                      )}
                      <span className="flex items-center gap-1 text-xs text-gray-400">
                        <Clock className="h-3 w-3" />{" "}
                        {new Date(p.created_at).toLocaleString("fa-IR")}
                      </span>
                    </div>
                    <div className="grid grid-cols-1 gap-2 rounded-lg border border-white/5 bg-black/20 p-3 text-xs text-gray-400 sm:grid-cols-2">
                      <div className="flex items-center gap-2">
                        <UserCheck className="h-4 w-4 text-blue-400" />
                        <span>نام: {p.full_name}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <Clock className="h-4 w-4 text-yellow-400" />
                        <span>زمان واریز: {p.payment_time}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <Globe className="h-4 w-4 text-orange-400" />
                        <span className="dir-ltr font-mono">{p.ip_address}</span>
                      </div>
                      <div className="flex items-center gap-2 truncate">
                        <Monitor className="h-4 w-4 text-purple-400" />
                        <span className="truncate" title={p.user_agent}>
                          {p.user_agent}
                        </span>
                      </div>
                    </div>
                    {p.receipt_note && (
                      <div className="rounded-lg border border-yellow-500/20 bg-yellow-500/10 p-2 text-xs text-yellow-400">
                        <strong>توضیحات کاربر:</strong> {p.receipt_note}
                      </div>
                    )}
                    {p.status === "needs_review" && p.admin_note && (
                      <div className="rounded-lg border border-orange-500/20 bg-orange-500/10 p-2 text-xs leading-5 text-orange-200">
                        <strong>علت بررسی دستی:</strong> {p.admin_note}
                      </div>
                    )}
                  </div>
                  {p.status === "needs_review" ? (
                    <div className="w-full shrink-0 rounded-lg border border-orange-500/20 bg-orange-500/5 p-3 text-xs leading-5 text-orange-200 md:w-64">
                      تا زمان تطبیق مبلغ با سابقه درگاه، تأیید یا رد خودکار از این بخش غیرفعال است. جزئیات در تاریخچه تراکنش‌ها قابل مشاهده است.
                    </div>
                  ) : (
                    <div className="flex w-full shrink-0 gap-2 border-t border-white/10 pt-2 md:w-auto md:border-r md:border-t-0 md:pl-4 md:pt-0">
                      <Button
                        size="sm"
                        className="flex-1 gap-1 bg-green-600 text-white hover:bg-green-700 md:flex-none"
                        onClick={() => {
                          setNoteAction({ type: "approve", id: p.id });
                          setIsNoteModalOpen(true);
                        }}
                      >
                        <CheckCircle2 className="h-4 w-4" /> تایید
                      </Button>
                      <Button
                        size="sm"
                        variant="destructive"
                        className="flex-1 gap-1 md:flex-none"
                        onClick={() => {
                          setNoteAction({ type: "reject", id: p.id });
                          setIsNoteModalOpen(true);
                        }}
                      >
                        <XCircle className="h-4 w-4" /> رد
                      </Button>
                    </div>
                  )}
                </motion.div>
              ))
            )}
            <AdminPagination page={paymentsPage} total={payments.length} pageSize={paymentsPageSize} onPageChange={setPaymentsPage} onPageSizeChange={setPaymentsPageSize} />
          </div>
        )}

        {/* ═══ تب transactions ═══ */}
        {activeTab === "transactions" && (
          <div className="space-y-4">
            <div className="flex flex-col justify-between gap-2 sm:flex-row">
              <div className="relative flex-1">
                <Search className="absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-500" />
                <Input
                  placeholder="جستجو در شماره، پلن، وضعیت، روش پرداخت..."
                  value={txSearchQuery}
                  onChange={(e) => { setTxSearchQuery(e.target.value); setTransactionsPage(1); }}
                  className="h-11 rounded-xl border-white/10 bg-[#0b151f] pl-4 pr-10 text-white"
                />
              </div>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleTxExcel}
                  className="h-11 gap-2 border-green-500/30 px-4 text-green-400 hover:bg-green-500/10"
                >
                  <Download className="h-4 w-4" />
                  اکسل
                </Button>
              </div>
            </div>

            {loading ? (
              <p className="py-4 text-center text-gray-400">در حال دریافت...</p>
            ) : filteredTransactions.length === 0 ? (
              <div className="rounded-xl border border-white/10 bg-[#0b151f] py-10 text-center text-gray-400 backdrop-blur-sm">
                هیچ تراکنشی نیست.
              </div>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-white/10 bg-[#0b151f] shadow-sm backdrop-blur-sm">
                <table className="w-full text-right text-sm">
                  <thead className="bg-[#0b151f] text-gray-400">
                    <tr>
                      <th className="px-3 py-3 font-medium">شناسه</th>
                      <th className="px-3 py-3 font-medium">کاربر</th>
                      <th className="px-3 py-3 font-medium">پلن</th>
                      <th className="px-3 py-3 font-medium">روش پرداخت</th>
                      <th className="px-3 py-3 font-medium">مبلغ</th>
                      <th className="px-3 py-3 font-medium">وضعیت</th>
                      <th className="px-3 py-3 font-medium">تاریخ درخواست</th>
                      <th className="px-3 py-3 font-medium">تاریخ تایید</th>
                      <th className="px-3 py-3 font-medium">یادداشت</th>
                      <th className="px-3 py-3 font-medium">عملیات</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {paginatedTransactions.map((t) => {
                      const st = paymentStatusBadge(t.status);
                      const MethodIcon =
                        t.payment_method === "zibal"
                          ? Wallet
                          : t.payment_method === "refund"
                            ? RefreshCw
                            : CreditCard;
                      const isRefund =
                        t.payment_method === "refund" || t.plan === "refund";
                      return (
                        <tr
                          key={t.id}
                          className="transition-colors hover:bg-[#0b151f]"
                        >
                          <td className="px-3 py-3 font-mono text-[10px] text-gray-500">
                            {t.id}
                          </td>
                          <td className="dir-ltr px-3 py-3 font-mono text-xs text-white">
                            {t.user_phone}
                          </td>
                          <td
                            className={`px-3 py-3 text-xs ${isRefund ? "font-bold text-purple-400" : "text-gray-300"}`}
                          >
                            <div className="flex flex-col items-start gap-1">
                              <span>{getPlanNameFa(t.plan)}</span>
                              {t.payment_method === "refund" && (
                                <span className="rounded-md border border-purple-500/25 bg-purple-500/10 px-1.5 py-0.5 text-[9px] font-semibold text-purple-300">عودت وجه توسط مدیر</span>
                              )}
                            </div>
                          </td>
                          <td className="px-3 py-3">
                            <span className="inline-flex items-center gap-1 text-[10px] text-gray-300">
                              <MethodIcon className="h-3 w-3" />{" "}
                              {paymentMethodLabel(t.payment_method)}
                            </span>
                          </td>
                          <td
                            className="px-3 py-3 text-xs font-bold text-white"
                            dir="ltr"
                          >
                            {(t.amount || 0).toLocaleString("fa-IR")}
                            <span className="mr-1 text-[9px] text-gray-500">
                              تومان
                            </span>
                          </td>
                          <td className="px-3 py-3">
                            <span
                              className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${st.color}`}
                            >
                              {st.text}
                            </span>
                          </td>
                          <td className="px-3 py-3 text-[10px] text-gray-400">
                            {formatFaDateTime(t.created_at)}
                          </td>
                          <td className="px-3 py-3 text-[10px] text-gray-400">
                            {t.reviewed_at ? formatFaDateTime(t.reviewed_at) : "—"}
                          </td>
                          <td
                            className="max-w-[150px] truncate px-3 py-3 text-[10px] text-gray-400"
                            title={t.admin_note}
                          >
                            {t.admin_note || "—"}
                          </td>
                          <td className="px-3 py-3">
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => openTxDetail(t)}
                              className="h-7 gap-1 border-[#d6ad60]/30 text-[10px] text-[#d6ad60] hover:bg-[#d6ad60]/10"
                            >
                              <Pencil className="h-3 w-3" /> ویرایش / جزئیات
                            </Button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            <AdminPagination page={transactionsPage} total={filteredTransactions.length} pageSize={transactionsPageSize} onPageChange={setTransactionsPage} onPageSizeChange={setTransactionsPageSize} />
          </div>
        )}

        {/* ═══ تب refunds ═══ */}
        {activeTab === "refunds" && (
          <div className="space-y-3">
            {loading ? (
              <p className="py-4 text-center text-gray-400">در حال دریافت...</p>
            ) : refunds.length === 0 ? (
              <div className="rounded-xl border border-white/10 bg-[#0b151f] py-10 text-center text-gray-400 backdrop-blur-sm">
                هیچ درخواست عودتی نیست.
              </div>
            ) : (
              paginatedRefunds.map((r) => (
                <motion.div
                  key={r.id}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  className={`flex flex-col items-start justify-between gap-3 rounded-xl border bg-[#0b151f] p-4 shadow-lg md:flex-row md:items-center ${r.status === "pending" ? "border-purple-400/70 bg-purple-950/20 shadow-purple-950/30 ring-1 ring-purple-500/20" : "border-purple-500/20"}`}
                >
                  <div className="w-full min-w-0 flex-1 space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <div className="rounded-lg border border-purple-500/25 bg-purple-500/15 p-1.5">
                        <RefreshCw className="h-3.5 w-3.5 text-purple-400" />
                      </div>
                      <span className="dir-ltr font-mono text-sm font-bold text-white">
                        {r.user_phone}
                      </span>
                      <span className="rounded-full border border-white/10 bg-white/5 px-2 py-0.5 text-[10px] font-mono text-gray-300" dir="ltr">
                        {r.reference_code || `RF-${String(r.id).padStart(6, "0")}`}
                      </span>
                      {r.subscription_id && (
                        <span className="rounded-full border border-blue-500/20 bg-blue-500/10 px-2 py-0.5 text-[10px] font-mono text-blue-300" dir="ltr">
                          SUB-{String(r.subscription_id).padStart(6, "0")}
                        </span>
                      )}
                      <span className="rounded-full border border-purple-500/25 bg-purple-500/10 px-2 py-0.5 text-[10px] font-bold text-purple-300">
                        درخواست عودت وجه توسط کاربر
                      </span>
                      <span className="rounded-full bg-[#d6ad60]/10 px-2 py-0.5 text-[10px] font-bold text-[#d6ad60]">
                        {getPlanNameFa(r.old_plan)} → {getPlanNameFa(r.new_plan)}
                      </span>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${
                          r.status === "refunded"
                            ? "border-purple-500/30 bg-purple-500/10 text-purple-400"
                            : r.status === "rejected"
                              ? "border-red-500/30 bg-red-500/10 text-red-400"
                              : "border-yellow-500/30 bg-yellow-500/10 text-yellow-400"
                        }`}
                      >
                        {r.status === "refunded"
                          ? "✓ عودت شده"
                          : r.status === "rejected"
                            ? "✗ رد شده"
                            : "⏳ در حال بررسی"}
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-3 text-[10px] text-gray-400">
                      <span>
                        مبلغ عودت:{" "}
                        <b className="text-purple-400" dir="ltr">
                          {r.refund_amount.toLocaleString("fa-IR")} تومان
                        </b>
                      </span>
                      <span>
                        تاریخ:{" "}
                        <b className="text-white">
                          {formatFaDateTime(r.created_at)}
                        </b>
                      </span>
                    </div>
                    {r.admin_note && (
                      <div className="rounded border border-yellow-500/20 bg-yellow-500/10 p-1.5 text-[10px] text-yellow-400">
                        <b>توضیح ثبت اولیه:</b> {r.admin_note}
                      </div>
                    )}
                  </div>

                  {r.status === "pending" && (
                    <div className="flex w-full shrink-0 gap-2 border-t border-white/10 pt-2 md:w-auto md:border-r md:border-t-0 md:pl-3 md:pt-0">
                      <Button
                        size="sm"
                        onClick={() => {
                          setRefundApprovalTarget(r);
                          setRefundApprovalNote("");
                        }}
                        className="h-8 flex-1 gap-1 bg-purple-600 text-xs text-white hover:bg-purple-700 md:flex-none"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> تایید
                      </Button>
                      <Button
                        size="sm"
                        variant="destructive"
                        onClick={() => {
                          setConfirmAction({
                            type: "action",
                            message: "رد درخواست عودت؟",
                            endpoint: `/admin/refunds/${r.id}/reject`,
                          });
                          setIsConfirmOpen(true);
                        }}
                        className="h-8 flex-1 gap-1 text-xs md:flex-none"
                      >
                        <XCircle className="h-3.5 w-3.5" /> رد
                      </Button>
                    </div>
                  )}
                </motion.div>
              ))
            )}
            <AdminPagination page={refundsPage} total={refunds.length} pageSize={refundsPageSize} onPageChange={setRefundsPage} onPageSizeChange={setRefundsPageSize} />
          </div>
        )}

        {/* ═══ تب زیبال: گزارش و جمع‌بندی تراکنش‌های درگاه ═══ */}
        {activeTab === "zibal" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div><h3 className="text-sm font-bold text-white">گزارش تراکنش‌های زیبال</h3><p className="mt-1 text-[10px] text-gray-500">اطلاعات از تراکنش‌های ثبت‌شده در سیستم خوانده می‌شود؛ این گزارش جایگزین تسویه‌حساب رسمی در پنل زیبال نیست.</p></div>
              <Button variant="outline" size="sm" onClick={() => fetchData()} className="h-8 gap-2 border-white/10 text-gray-300"><RotateCcw className="h-3.5 w-3.5"/> بروزرسانی</Button>
            </div>
            <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
              {[{label:"کل تراکنش‌های زیبال",value:zibalTransactions.length,unit:"تراکنش"},{label:"موفق / تاییدشده",value:zibalApproved.length,unit:"تراکنش"},{label:"در انتظار بررسی",value:zibalPending.length,unit:"تراکنش"},{label:"ردشده",value:zibalRejected.length,unit:"تراکنش"}].map((item) => (
                <div key={item.label} className="rounded-xl border border-white/10 bg-[#0b151f] p-4"><p className="text-[10px] text-gray-400">{item.label}</p><p className="mt-2 text-xl font-bold text-white">{item.value.toLocaleString("fa-IR")} <span className="text-[10px] font-normal text-gray-500">{item.unit}</span></p></div>
              ))}
            </div>
            <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-4"><p className="text-[10px] text-emerald-300">مجموع مبالغ تراکنش‌های تاییدشده زیبال (ناخالص)</p><p className="mt-1 text-2xl font-bold text-white">{zibalApprovedAmount.toLocaleString("fa-IR")} <span className="text-xs font-normal text-gray-400">تومان</span></p><p className="mt-1 text-[10px] text-gray-500">کارمزد، مبلغ تسویه‌شده و مغایرت بانکی در داده‌های موجود ثبت نشده‌اند و در این عدد کسر نشده‌اند.</p></div>
            {zibalTransactions.length === 0 ? <div className="rounded-xl border border-white/10 bg-[#0b151f] py-10 text-center text-gray-400">تراکنشی با روش پرداخت زیبال ثبت نشده است.</div> : (
              <div className="overflow-x-auto rounded-xl border border-white/10 bg-[#0b151f]"><table className="w-full text-right text-sm"><thead className="text-gray-400"><tr><th className="px-3 py-3">شناسه</th><th className="px-3 py-3">کاربر</th><th className="px-3 py-3">مبلغ</th><th className="px-3 py-3">وضعیت</th><th className="px-3 py-3">کد پیگیری زیبال</th><th className="px-3 py-3">تاریخ</th><th className="px-3 py-3">جزئیات</th></tr></thead><tbody className="divide-y divide-white/5">{zibalTransactions.slice((transactionsPage - 1) * transactionsPageSize, transactionsPage * transactionsPageSize).map((t) => { const st = paymentStatusBadge(t.status); return <tr key={t.id}><td className="px-3 py-3 font-mono text-xs" dir="ltr">{t.id}</td><td className="px-3 py-3 font-mono text-xs" dir="ltr">{t.user_phone}</td><td className="px-3 py-3 text-xs font-bold">{Number(t.amount || 0).toLocaleString("fa-IR")} تومان</td><td className="px-3 py-3"><span className={`rounded-full border px-2 py-0.5 text-[10px] ${st.color}`}>{st.text}</span></td><td className="px-3 py-3 font-mono text-xs" dir="ltr">{t.zibal_track_id || t.zibal_ref_id || "—"}</td><td className="px-3 py-3 text-[10px] text-gray-400">{formatFaDateTime(t.created_at)}</td><td className="px-3 py-3"><Button size="sm" variant="outline" onClick={() => openTxDetail(t)} className="h-7 border-white/10 text-[10px]">مشاهده</Button></td></tr>; })}</tbody></table></div>
            )}
            <AdminPagination page={transactionsPage} total={zibalTransactions.length} pageSize={transactionsPageSize} onPageChange={setTransactionsPage} onPageSizeChange={setTransactionsPageSize} />
          </div>
        )}

        {/* ═══ تب tools ═══ */}
        {activeTab === "tools" && (
          <div className="space-y-4">
            

            <section className="rounded-xl border border-white/10 bg-[#0b151f] p-4 shadow-sm">
              <div className="mb-3">
                <h3 className="text-sm font-bold text-[#d6ad60]">مدیریت نسخه و تاریخ انتشار</h3>
                <p className="mt-1 text-[10px] text-gray-500">این اطلاعات پس از ذخیره از طریق API در فوتر سایت نمایش داده می‌شوند و برای تغییر آن‌ها نیازی به انتشار مجدد فرانت‌اند نیست.</p>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <label htmlFor="footer-version" className="text-xs text-gray-300">شماره نسخه نرم‌افزار</label>
                  <Input
                    id="footer-version"
                    value={footerVersion}
                    onChange={(e) => setFooterVersion(e.target.value)}
                    placeholder="مثلاً V2.1.02"
                    dir="ltr"
                    className="border-white/10 bg-black/20 text-left"
                    disabled={footerSettingsLoading || footerSettingsSaving}
                  />
                </div>
                <div className="space-y-1.5">
                  <label htmlFor="footer-update-date" className="text-xs text-gray-300">تاریخ انتشار / به‌روزرسانی</label>
                  <Input
                    id="footer-update-date"
                    value={footerUpdateDate}
                    onChange={(e) => setFooterUpdateDate(e.target.value)}
                    placeholder="مثلاً ۱۴۰۵/۰۹/۱۸"
                    className="border-white/10 bg-black/20"
                    disabled={footerSettingsLoading || footerSettingsSaving}
                  />
                </div>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <Button
                  size="sm"
                  onClick={saveFooterSettings}
                  disabled={footerSettingsLoading || footerSettingsSaving || !footerVersion.trim() || !footerUpdateDate.trim()}
                  className="gap-2 bg-[#d6ad60] font-semibold text-[#101827] hover:bg-[#d6ad60]/90"
                >
                  <Save className="h-3.5 w-3.5" />
                  {footerSettingsSaving ? "در حال ذخیره..." : "ذخیره تغییرات"}
                </Button>
                <span className="text-[10px] text-gray-500">
                  {footerSettingsLoading ? "در حال دریافت مقادیر فعلی..." : "مقادیر فعلی فوتر هنگام بارگذاری خوانده می‌شوند."}
                </span>
              </div>
            </section>

            <div className="rounded-xl border border-white/10 bg-[#0b151f] p-4 shadow-sm backdrop-blur-sm">
              <div className="mb-4 flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
                <h3 className="flex items-center gap-2 text-base font-bold text-[#d6ad60]">
                  <Database className="h-5 w-5" /> بک‌آپ
                </h3>
                <div className="flex w-full flex-wrap gap-2 sm:w-auto">
                  <Button
                    onClick={handleBackup}
                    disabled={backupLoading}
                    size="sm"
                    className="gap-1 bg-[#d6ad60] font-bold text-[#101827] hover:bg-[#d6ad60]/90"
                  >
                    {backupLoading ? (
                      "..."
                    ) : (
                      <>
                        <Download className="h-3 w-3" /> بک‌آپ جدید
                      </>
                    )}
                  </Button>
                  <RestoreGuide backups={backups} />
                </div>
              </div>
              {backups.length === 0 ? (
                <p className="py-2 text-center text-xs text-gray-500">
                  هنوز بک‌آپی ساخته نشده.
                </p>
              ) : (
                <div className="max-h-48 space-y-1.5 overflow-y-auto pr-1">
                  <label className="mb-1 flex cursor-pointer items-center gap-2 text-[10px] text-gray-500">
                    <input
                      type="checkbox"
                      checked={
                        selectedBackups.length === backups.length &&
                        backups.length > 0
                      }
                      onChange={toggleAllBackups}
                      className="accent-[#d6ad60]"
                    />
                    انتخاب همه
                  </label>
                  {backups.map((b) => (
                    <div
                      key={b.name}
                      className={`flex items-center justify-between gap-2 rounded-lg border ${
                        selectedBackups.includes(b.name)
                          ? "border-[#d6ad60]/50 bg-[#d6ad60]/10"
                          : "border-white/5 bg-white/5"
                      } px-3 py-2`}
                    >
                      <div className="flex min-w-0 flex-1 items-center gap-2">
                        <input
                          type="checkbox"
                          checked={selectedBackups.includes(b.name)}
                          onChange={() => toggleBackupSelection(b.name)}
                          className="h-3 w-3 accent-[#d6ad60]"
                        />
                        <p className="dir-ltr truncate text-[11px] text-gray-300">
                          {b.name}
                        </p>
                      </div>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="h-6 w-6 p-0 text-gray-400 hover:text-[#d6ad60]"
                        onClick={async () => {
                          try {
                            const res = await fetch(
                              `${apiUrl}/admin/backups/${b.name}/download`,
                              {
                                headers: {
                                  Authorization: `Bearer ${token}`,
                                },
                              }
                            );
                            if (!res.ok) throw new Error("دانلود ناموفق");
                            const blob = await res.blob();
                            const url = window.URL.createObjectURL(blob);
                            const a = document.createElement("a");
                            a.href = url;
                            a.download = b.name;
                            a.click();
                            window.URL.revokeObjectURL(url);
                          } catch (err: any) {
                            alert(err.message || "خطا در دانلود");
                          }
                        }}
                      >
                        <Download className="h-3 w-3" />
                      </Button>
                    </div>
                  ))}
                  {selectedBackups.length > 0 && (
                    <Button
                      size="sm"
                      variant="destructive"
                      onClick={() =>
                        requestConfirm(
                          "delete_backups",
                          `${selectedBackups.length} بک‌آپ انتخاب شده حذف شوند؟`,
                          undefined,
                          undefined,
                          selectedBackups
                        )
                      }
                      className="mt-2 h-7 w-full gap-1 text-[10px]"
                    >
                      <Trash2 className="h-3 w-3" /> حذف انتخاب شده‌ها
                    </Button>
                  )}
                </div>
              )}
            </div>
            <div className="rounded-xl border border-white/10 bg-[#0b151f] p-4 shadow-sm backdrop-blur-sm">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <ShieldAlert
                    className={`h-5 w-5 ${isMaintenance ? "text-red-400" : "text-green-400"}`}
                  />
                  <div>
                    <h3 className="text-sm font-bold text-white">
                      حالت تعمیرات
                    </h3>
                    <p
                      className={`text-[10px] ${isMaintenance ? "text-red-400" : "text-green-400"}`}
                    >
                      {isMaintenance ? "سایت در حال تعمیرات است" : "سایت فعال است"}
                    </p>
                  </div>
                </div>
                <Button
                  onClick={() => toggleMaintenance(!isMaintenance)}
                  disabled={maintenanceLoading}
                  size="sm"
                  className={`gap-1 font-bold ${
                    isMaintenance
                      ? "bg-green-500 text-white hover:bg-green-600"
                      : "bg-red-500 text-white hover:bg-red-600"
                  }`}
                >
                  {maintenanceLoading
                    ? "..."
                    : isMaintenance
                      ? "خروج از تعمیرات"
                      : "فعال‌سازی"}
                </Button>
              </div>
            </div>
            <div className="rounded-xl border border-white/10 bg-[#0b151f] p-4 shadow-sm">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="flex items-center gap-2 text-sm font-bold text-[#d6ad60]">
                    <Activity className="h-4 w-4" /> مرکز پایش سلامت TradeMun
                  </h3>
                  <p className="mt-1 text-[10px] text-gray-500">اطلاعات فقط‌خواندنی؛ بروزرسانی خودکار هر ۳۰ ثانیه</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="outline" onClick={handleSafeMemoryCleanup} disabled={cacheCleanupLoading} className="h-8 gap-2 border-emerald-500/30 text-xs text-emerald-300">
                    <RefreshCw className={`h-3.5 w-3.5 ${cacheCleanupLoading ? "animate-spin" : ""}`} />
                    {cacheCleanupLoading ? "در حال پاک‌سازی..." : "پاک‌سازی امن حافظه"}
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => fetchSystemHealth()} disabled={systemHealthLoading} className="h-8 gap-2 border-white/10 text-xs">
                    <RefreshCw className={`h-3.5 w-3.5 ${systemHealthLoading ? "animate-spin" : ""}`} /> بروزرسانی
                  </Button>
                </div>
              </div>
              {cacheCleanupReport && (
                <div className="mb-3 rounded-lg border border-emerald-500/20 bg-emerald-500/5 p-3 text-xs text-gray-300">
                  <p className="font-bold text-emerald-300">{cacheCleanupReport.message}</p>
                  <p className="mt-1">تعداد ورودی‌های منقضی پاک‌شده: <b>{cacheCleanupReport.cache?.total_removed ?? 0}</b> · اشیای جمع‌آوری‌شده: <b>{cacheCleanupReport.garbage_collected ?? 0}</b></p>
                  <p className="mt-1 text-gray-400">حافظه پردازش قبل: {formatBytes(cacheCleanupReport.process_rss_before_bytes)} · بعد: {formatBytes(cacheCleanupReport.process_rss_after_bytes)}</p>
                  <p className="mt-1 text-[10px] text-gray-500">کاهش RSS تضمین‌شده نیست؛ آزادسازی حافظه به مدیریت حافظه پایتون و سیستم‌عامل بستگی دارد.</p>
                </div>
              )}
              {systemHealthError && (
                <div className="mb-3 rounded-lg border border-red-500/20 bg-red-500/10 p-3 text-xs text-red-300">{systemHealthError}</div>
              )}
              {!systemHealth && systemHealthLoading ? (
                <div className="py-8 text-center text-xs text-gray-500">در حال دریافت اطلاعات سیستم...</div>
              ) : systemHealth ? (
                <>
                  <div className="mb-3 grid grid-cols-2 gap-2 lg:grid-cols-3 xl:grid-cols-6">
                    {[
                      { key: "api", label: "API", value: systemHealth.checks?.api?.ok, detail: "سرویس فعلی" },
                      { key: "database", label: "دیتابیس", value: systemHealth.checks?.database?.ok, detail: systemHealth.checks?.database?.ok ? "پاسخ SELECT 1 موفق" : "اتصال ناموفق" },
                      { key: "disk", label: "فضای دیسک", value: systemHealth.checks?.disk?.ok, detail: `${formatBytes(systemHealth.disk?.free_bytes)} آزاد` },
                      { key: "backup", label: "بک‌آپ", value: systemHealth.checks?.backup?.ok, detail: systemHealth.backups?.latest_name ? `آخرین بک‌آپ: ${formatDuration(systemHealth.backups?.latest_age_seconds)}` : "بک‌آپ ثبت نشده" },
                      { key: "scheduler", label: "Scheduler", value: systemHealth.checks?.scheduler?.ok, detail: systemHealth.scheduler?.last_job_id ? `آخرین کار: ${systemHealth.scheduler.last_job_id}` : "هنوز heartbeat دریافت نشده" },
                      { key: "notifications", label: "تنظیمات پیام‌رسان", value: systemHealth.checks?.notifications?.ok, detail: `تلگرام: ${systemHealth.notifications?.telegram_configured ? "تنظیم" : "تنظیم‌نشده"} · بله: ${systemHealth.notifications?.bale_configured ? "تنظیم" : "تنظیم‌نشده"} · ارسال: ${systemHealth.notifications?.sending_enabled ? "فعال" : "خاموش"}` },
                    ].map((item) => (
                      <div key={item.key} className={`rounded-lg border p-3 ${item.value ? "border-emerald-500/20 bg-emerald-500/5" : "border-amber-500/20 bg-amber-500/5"}`}>
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-bold text-white">{item.label}</span>
                          <span className={`h-2 w-2 rounded-full ${item.value ? "bg-emerald-400" : "bg-amber-400"}`} />
                        </div>
                        <p className={`mt-2 text-[11px] font-semibold ${item.value ? "text-emerald-300" : "text-amber-300"}`}>{item.value ? "سالم" : "نیازمند بررسی"}</p>
                        <p className="mt-1 truncate text-[9px] text-gray-500">{item.detail}</p>
                      </div>
                    ))}
                  </div>
                  <div className="mb-3 rounded-lg border border-white/5 bg-black/20 p-3">
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <div>
                        <h4 className="text-xs font-bold text-gray-200">نمودار توزیع ورودی‌های کش</h4>
                        <p className="mt-1 text-[9px] text-gray-500">مقایسه تعداد ورودی‌های فعلی؛ این نمودار روند تاریخی نیست.</p>
                      </div>
                      <span className="text-[10px] text-gray-400">۴ بخش</span>
                    </div>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      {cacheChartItems.map((item) => (
                        <div key={item.label}>
                          <div className="mb-1 flex items-center justify-between gap-2 text-[10px]">
                            <span className="text-gray-400">{item.label}</span>
                            <b className="text-white">{item.value.toLocaleString("fa-IR")}</b>
                          </div>
                          <div className="h-2 overflow-hidden rounded-full bg-white/10">
                            <div className={`h-full rounded-full ${item.color} transition-all duration-500`} style={{ width: `${Math.min(100, (item.value / cacheChartMax) * 100)}%` }} />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    <div className="rounded-lg border border-white/5 bg-black/20 p-3">
                      <div className="mb-3 flex items-center gap-2 text-xs font-bold text-gray-200"><Server className="h-4 w-4 text-blue-300"/> منابع محیط اجرا</div>
                      <div className="space-y-3 text-[10px]">
                        <div>
                          <div className="mb-1 flex justify-between gap-2 text-gray-400"><span>حافظه {systemHealth.memory?.scope === "container" ? "(کانتینر)" : "(میزبان)"}</span><span className="text-white">{systemHealth.memory?.percent == null ? "نامشخص" : `${systemHealth.memory.percent}٪`} · {formatBytes(systemHealth.memory?.used_bytes)} / {formatBytes(systemHealth.memory?.limit_bytes)}</span></div>
                          <div className="h-1.5 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-sky-400" style={{width: `${Math.min(100, Math.max(0, Number(systemHealth.memory?.percent || 0)))}%`}} /></div>
                        </div>
                        <div>
                          <div className="mb-1 flex justify-between gap-2 text-gray-400"><span>فضای دیسک محیط API</span><span className="text-white">{systemHealth.disk?.percent ?? "—"}٪ · {formatBytes(systemHealth.disk?.free_bytes)} آزاد</span></div>
                          <div className="h-1.5 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-violet-400" style={{width: `${Math.min(100, Math.max(0, Number(systemHealth.disk?.percent || 0)))}%`}} /></div>
                        </div>
                        <div className="flex flex-wrap justify-between gap-2 text-gray-400"><span>مصرف حافظه پردازش API</span><b className="text-white">{formatBytes(systemHealth.process?.rss_bytes)}</b></div>
                        <div className="flex flex-wrap justify-between gap-2 text-gray-400"><span>تعداد هسته قابل مشاهده</span><b className="text-white">{systemHealth.host?.cpu_count ?? "—"}</b></div>
                        <div className="flex flex-wrap justify-between gap-2 text-gray-400"><span>ورودی‌های کش (داده / تحلیل / قیمت / منفی)</span><b className="text-white">{systemHealth.caches ? [systemHealth.caches.market_data, systemHealth.caches.analysis, systemHealth.caches.quotes, systemHealth.caches.total].join(" / ") : "—"}</b></div>
                      </div>
                    </div>
                    <div className="rounded-lg border border-white/5 bg-black/20 p-3">
                      <div className="mb-3 flex items-center gap-2 text-xs font-bold text-gray-200"><Clock className="h-4 w-4 text-amber-300"/> وضعیت و نگهداری</div>
                      <div className="space-y-2 text-[10px]">
                        <div className="flex justify-between gap-2 text-gray-400"><span>مدت روشن بودن میزبان</span><b className="text-white">{formatDuration(systemHealth.host?.uptime_seconds)}</b></div>
                        <div className="flex justify-between gap-2 text-gray-400"><span>Load average (۱ / ۵ / ۱۵ دقیقه)</span><b className="text-white" dir="ltr">{systemHealth.host?.load_average?.map((v: number) => v.toFixed(2)).join(" / ") || "—"}</b></div>
                        <div className="flex justify-between gap-2 text-gray-400"><span>حالت تعمیرات</span><b className={systemHealth.maintenance ? "text-red-300" : "text-emerald-300"}>{systemHealth.maintenance ? "فعال" : "غیرفعال"}</b></div>
                        <div className="flex justify-between gap-2 text-gray-400"><span>آخرین heartbeat Scheduler</span><b className="text-white">{systemHealth.scheduler?.heartbeat_age_seconds == null ? "نامشخص" : formatDuration(systemHealth.scheduler.heartbeat_age_seconds)} پیش</b></div>
                        <div className="flex justify-between gap-2 text-gray-400"><span>آخرین اجرای Scheduler</span><b className="text-white">{systemHealth.scheduler?.last_job_id || "—"} · {formatFaDateTime(systemHealth.scheduler?.last_job_at)}</b></div>
                        <div className="flex justify-between gap-2 text-gray-400"><span>وضعیت آخرین کار</span><b className={systemHealth.scheduler?.last_job_status === "error" ? "text-red-300" : "text-emerald-300"}>{systemHealth.scheduler?.last_job_status === "error" ? "خطا" : systemHealth.scheduler?.last_job_status === "success" ? "موفق" : "نامشخص"}</b></div>
                        <div className="border-t border-white/5 pt-2 text-gray-400">نوبت‌های بعدی:</div>
                        {(systemHealth.scheduler?.jobs || []).filter((job: any) => job.id !== "scheduler_heartbeat" && job.next_run_time).slice(0, 4).map((job: any) => (
                          <div key={job.id} className="flex justify-between gap-2 text-gray-500"><span>{job.id}</span><b className="text-gray-300">{formatFaDateTime(job.next_run_time)}</b></div>
                        ))}


                        <div className="flex justify-between gap-2 text-gray-400"><span>تعداد بک‌آپ‌ها</span><b className="text-white">{Number(systemHealth.backups?.count || 0).toLocaleString("fa-IR")}</b></div>
                        <div className="flex justify-between gap-2 text-gray-400"><span>حجم کل بک‌آپ‌ها</span><b className="text-white">{formatBytes(systemHealth.backups?.total_bytes)}</b></div>
                        <div className="border-t border-white/5 pt-2 text-gray-500">آخرین بررسی: {formatFaDateTime(systemHealth.checked_at)}</div>
                      </div>
                    </div>
                  </div>
                  <p className="mt-3 rounded-lg border border-sky-500/10 bg-sky-500/5 p-2 text-[9px] leading-5 text-sky-200/70">{systemHealth.scope_note}</p>
                </>
              ) : (
                <div className="py-6 text-center text-xs text-gray-500">اطلاعات پایش در دسترس نیست.</div>
              )}
            </div>
            <div className="rounded-xl border border-white/10 bg-[#0b151f] p-4 shadow-sm">
              <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-[#d6ad60]"><Wrench className="h-4 w-4"/> ابزارهای عملیاتی امن</h3>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <div className="rounded-lg border border-white/5 bg-black/20 p-3">
                  <p className="text-xs font-semibold text-white">بررسی اتصال دیتابیس</p>
                  <p className="mt-1 text-[10px] text-gray-500">در هر بار بروزرسانی، کوئری سبک SELECT 1 اجرا می‌شود.</p>
                </div>
                <div className="rounded-lg border border-white/5 bg-black/20 p-3">
                  <p className="text-xs font-semibold text-white">کنترل بک‌آپ</p>
                  <p className="mt-1 text-[10px] text-gray-500">سن آخرین فایل بک‌آپ و فضای اشغال‌شده در همین بخش نمایش داده می‌شود.</p>
                </div>
              </div>
            </div>
          </div>
        )}

        {activeTab === "broadcasts" && <NotificationBroadcastPanel />}

        {/* ═══ تب verification ═══ */}
        {activeTab === "analytics" && <AdminAnalyticsPanel token={token} />}

        {activeTab === "verification" && (
          <div className="space-y-4">
            
            {/* ۱. آمار کامل و اصلی (موضوع اصلی) - کشویی */}
            <details className="group rounded-xl border border-white/10 bg-[#0b151f] shadow-sm backdrop-blur-sm [&_summary::-webkit-details-marker]:hidden" open>
              <summary className="flex cursor-pointer items-center justify-between p-4">
                <h3 className="flex items-center gap-2 text-sm font-bold text-[#d6ad60]">
                  <CheckCircle className="h-4 w-4" />
                  آمار کامل و تاریخچه راستی‌آزمایی
                </h3>
                <ChevronDown className="h-4 w-4 text-gray-400 transition-transform group-open:rotate-180" />
              </summary>
              <div className="border-t border-white/10 p-4">
                <BacktestStats />
              </div>
            </details>

{/* ۲. کنترل نمایش آمار عمومی */}
            <div className="rounded-xl border border-[#d6ad60]/30 bg-[#0b151f] shadow-sm p-4">
              <h3 className="flex items-center gap-2 text-sm font-bold text-[#d6ad60] mb-3">
                <Target className="h-4 w-4" />
                نمایش آمار عمومی
              </h3>
              <p className="mb-4 text-[10px] leading-relaxed text-gray-400">
                اگر غیرفعال باشد، کاربران به جای دیدن آمار، پیام «در حال بررسی و بهینه‌سازی داده‌های راستی‌آزمایی» را مشاهده می‌کنند.
              </p>
              
              <div className="flex items-center justify-between rounded-lg border border-white/10 bg-black/20 p-3">
                <span className="text-xs font-medium text-white">
                  {isStatsHidden ? "غیرفعال (نمایش پیام بررسی جهت آنالیز و همچنین عدم نمایش آمار برای کاربران )" : "فعال (نمایش آمار واقعی برای همه کاربزان فعال است)"}
                </span>
                <Button 
                  onClick={toggleStatsVisibility} 
                  disabled={statsToggleLoading}
                  className={`h-8 px-4 text-xs font-bold ${isStatsHidden ? "bg-green-600 hover:bg-green-700" : "bg-red-600 hover:bg-red-700"}`}
                >
                  {statsToggleLoading ? "در حال تغییر..." : isStatsHidden ? "فعال‌سازی" : "غیرفعال‌سازی"}
                </Button>
              </div>
            </div>

          </div>
        )}

        {activeTab === "pricing" && (
          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-[#d6ad60] flex items-center gap-2">
                <DollarSign className="h-5 w-5" /> مدیریت قیمت‌های اشتراک
              </h2>
              <div className="flex gap-2">
                <Button variant="outline" onClick={fetchPricing} disabled={pricingLoading} className="border-white/10 text-gray-300 hover:bg-[#0b151f]">
                  <RotateCcw className={`h-4 w-4 ${pricingLoading ? "animate-spin" : ""}`} /> بازخوانی
                </Button>
                <Button type="button" onClick={savePricing} disabled={pricingSaving || pricingLoading} className="h-11 min-w-[154px] rounded-xl bg-[#c6a15b] px-5 font-extrabold text-[#101827] shadow-[0_3px_0_#8f6e36] transition-all hover:-translate-y-0.5 hover:bg-[#e0bd79] hover:shadow-[0_4px_0_#8f6e36] active:translate-y-0 active:shadow-none disabled:cursor-not-allowed disabled:opacity-60">
                  <Save className="h-4 w-4" /> {pricingSaving ? "در حال ذخیره..." : "ثبت قیمت‌ها"}
                </Button>
              </div>
            </div>

            <div className="rounded-xl border border-white/[0.08] bg-[#0b151f] p-4 sm:p-5">
              <div className="mb-3">
                <h3 className="text-sm font-bold text-white">کنترل موقت فروش</h3>
                <p className="mt-1 text-[10px] leading-5 text-gray-400">این گزینه‌ها فقط خرید عمومی را کنترل می‌کنند؛ اشتراک‌های فعال و دسترسی کاربران فعلی قطع نمی‌شود.</p>
              </div>
              <div className="grid gap-3 md:grid-cols-2">
                <div className="flex items-center justify-between gap-3 rounded-lg border border-white/[0.06] bg-black/15 p-3">
                  <div>
                    <p className="text-xs font-semibold text-white">غیرفعال کردن موقت درگاه</p>
                    <p className="mt-1 text-[9px] leading-5 text-gray-500">توقف موقت پرداخت آنلاین زیبال در صفحه اشتراک‌ها</p>
                  </div>
                  <Button type="button" size="sm" variant="outline" disabled={subscriptionSalesLoading}
                    onClick={() => void updateSubscriptionSalesSetting("gateway_temporarily_disabled", !subscriptionSalesSettings.gateway_temporarily_disabled)}
                    className={subscriptionSalesSettings.gateway_temporarily_disabled ? "tm-pill-disabled shrink-0 border border-red-500/40 bg-red-500/20 text-red-300" : "tm-pill-active shrink-0 border border-emerald-400/25 bg-emerald-400/10 text-emerald-300"}>
                    {subscriptionSalesSettings.gateway_temporarily_disabled ? "غیرفعال شده" : "فعال (عادی)"}
                  </Button>
                </div>
                <div className="flex items-center justify-between gap-3 rounded-lg border border-white/[0.06] bg-black/15 p-3">
                  <div>
                    <p className="text-xs font-semibold text-white">غیرفعال کردن موقت کارت به کارت</p>
                    <p className="mt-1 text-[9px] leading-5 text-gray-500">توقف موقت ثبت فیش کارت به کارت در صفحه اشتراک‌ها</p>
                  </div>
                  <Button type="button" size="sm" variant="outline" disabled={subscriptionSalesLoading}
                    onClick={() => void updateSubscriptionSalesSetting("card_to_card_temporarily_disabled", !subscriptionSalesSettings.card_to_card_temporarily_disabled)}
                    className={subscriptionSalesSettings.card_to_card_temporarily_disabled ? "tm-pill-disabled shrink-0 border border-red-500/40 bg-red-500/20 text-red-300" : "tm-pill-active shrink-0 border border-emerald-400/25 bg-emerald-400/10 text-emerald-300"}>
                    {subscriptionSalesSettings.card_to_card_temporarily_disabled ? "غیرفعال شده" : "فعال (عادی)"}
                  </Button>
                </div>
              </div>
              {subscriptionSalesLoading && <p className="mt-2 text-[9px] text-slate-500">در حال دریافت یا ذخیره تنظیمات فروش...</p>}
            </div>

            <div className="rounded-xl border border-white/5 bg-[#0b151f] p-4 sm:p-6">
              {/* 🔴 فیلد قیمت پایه یک ماهه */}
              <div className="mb-6 rounded-xl border border-[#d6ad60]/30 bg-[#d6ad60]/5 p-4">
                <label className="text-xs font-bold text-[#d6ad60] mb-2 block">
                  قیمت پایه (یک ماهه - بدون تخفیف)
                </label>
                <Input
                  type="number"
                  min={0}
                  step={1000}
                  value={basePrice}
                  onWheel={(e) => { e.preventDefault(); e.stopPropagation(); e.currentTarget.blur(); }}
                  onKeyDown={(e) => { if (e.key === "ArrowUp" || e.key === "ArrowDown") e.preventDefault(); }}
                  onChange={(e) => {
                    const newBase = Math.max(0, Number(e.target.value) || 0);
                    setBasePrice(newBase);
                    // 🔴 محاسبه مجدد همه قیمت‌های قبلی بر اساس قیمت پایه جدید
                    setPricingPlans(recalcPrices(newBase, pricingPlans));
                  }}
                  className="h-11 w-full max-w-xs appearance-none bg-black/40 border-[#d6ad60]/30 text-white text-base font-bold tabular-nums dir-ltr"
                  dir="ltr"
                />
                <p className="text-[10px] text-gray-400 mt-2">
                  با تغییر این عدد، قیمت قبلی پلن‌های اصلی به‌صورت خودکار محاسبه می‌شود. قیمت ربات مستقل است و از این عدد تأثیر نمی‌گیرد.
                </p>
                <p className="mt-2 text-[10px] leading-5 text-amber-200/80">
                  قیمت صفر به معنی فعال‌سازی رایگان و بدون انتقال به درگاه پرداخت است.
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {pricingPlans.map((plan, idx) => (
                  <div key={plan.id} className={`rounded-xl border bg-black/20 p-4 space-y-3 ${plan.temporarilyDisabled ? "border-red-500/40" : "border-white/5"}`}>
                    <div className="flex items-center justify-between">
                      <h3 className="text-sm font-bold text-gray-200">{plan.title} ({plan.days} روز)</h3>
                      {plan.isAddon && <span className="rounded-full border border-emerald-400/20 bg-emerald-400/10 px-2 py-1 text-[9px] font-bold text-emerald-300">افزونه ربات</span>}
                      {plan.popular && (
                        <span className="bg-[#d6ad60] text-[#030712] text-[9px] font-bold px-2 py-0.5 rounded-full">پرفروش</span>
                      )}
                      {plan.temporarilyDisabled && (
                        <span className="rounded-full border border-red-500/40 bg-red-500/20 px-2 py-0.5 text-[9px] font-bold text-red-300">غیرفعال موقت</span>
                      )}
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="text-[10px] text-gray-400 mb-1 block">قیمت فعلی (تومان)</label>
                        <Input
                          type="number"
                          min={0}
                          step={1000}
                          value={plan.price}
                          onWheel={(e) => { e.preventDefault(); e.stopPropagation(); e.currentTarget.blur(); }}
                          onKeyDown={(e) => { if (e.key === "ArrowUp" || e.key === "ArrowDown") e.preventDefault(); }}
                          onChange={(e) => {
                            const newPlans = [...pricingPlans];
                            newPlans[idx].price = Math.max(0, Number(e.target.value) || 0);
                            // محاسبه مجدد تخفیف
                            const p = newPlans[idx];
                            if (p.oldPrice > 0 && p.price < p.oldPrice) {
                              p.discount = Math.round(((p.oldPrice - p.price) / p.oldPrice) * 100);
                            } else {
                              p.discount = 0;
                            }
                            setPricingPlans(newPlans);
                          }}
                          className="h-10 appearance-none bg-black/40 border-white/15 text-white text-sm font-semibold tabular-nums dir-ltr"
                          dir="ltr"
                        />
                      </div>
                      <div>
                        <label className="text-[10px] text-gray-400 mb-1 block">قیمت قبلی (خودکار)</label>
                        <Input
                          type="number"
                          value={plan.oldPrice}
                          disabled
                          className="h-9 bg-black/20 border-white/5 text-gray-400 text-sm dir-ltr cursor-not-allowed"
                          dir="ltr"
                        />
                      </div>
                    </div>

                    <div className="flex items-center justify-between rounded-lg bg-[#d6ad60]/10 px-3 py-2">
                      <span className="text-[10px] text-gray-400">درصد تخفیف:</span>
                      <span className="text-sm font-bold text-[#d6ad60]">{plan.discount}٪</span>
                    </div>

                    <div className="flex flex-wrap items-center gap-4">
                      <div className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        id={`popular-${plan.id}`}
                        checked={plan.popular}
                        onChange={(e) => {
                          const newPlans = [...pricingPlans];
                          newPlans.forEach((p, i) => { if (i !== idx) p.popular = false; });
                          newPlans[idx].popular = e.target.checked;
                          setPricingPlans(newPlans);
                        }}
                        className="accent-[#d6ad60]"
                      />
                      <label htmlFor={`popular-${plan.id}`} className="text-xs text-gray-400 cursor-pointer">
                        نمایش به عنوان «پیشنهاد ویژه»
                      </label>
                    </div>
                      <div className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          id={`temp-disabled-${plan.id}`}
                          checked={Boolean(plan.temporarilyDisabled)}
                          onChange={(e) => {
                            const newPlans = [...pricingPlans];
                            newPlans[idx].temporarilyDisabled = e.target.checked;
                            setPricingPlans(newPlans);
                          }}
                          className="accent-red-500"
                        />
                        <label htmlFor={`temp-disabled-${plan.id}`} className="text-xs text-red-300 cursor-pointer">
                          غیرفعال موقت
                        </label>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </motion.div>
        )}

        {activeTab === "blog" && (<div className="rounded-2xl border border-white/10 bg-[#0b151f] p-4 sm:p-6"><div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-white/10 pb-4"><div className="flex flex-wrap items-center gap-3"><h2 className="flex items-center gap-2 text-lg font-bold text-white"><BookOpen className="h-5 w-5 text-[#d6ad60]" />بلاگ تریدمون</h2><span className="rounded-full border border-[#d6ad60]/30 bg-[#d6ad60]/10 px-2.5 py-0.5 text-xs font-medium text-[#d6ad60]"><span dir="ltr" className="tabular-nums">{BLOG_POSTS.length}</span> مقاله</span></div><a href="/blog" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-white transition hover:border-[#d6ad60]/40 hover:bg-[#d6ad60]/10 hover:text-[#d6ad60]"><ExternalLink className="h-3.5 w-3.5" />مشاهده صفحه بلاگ</a></div><div className="grid grid-cols-1 gap-3 md:grid-cols-2">{BLOG_POSTS.map((post) => (<div key={post.slug} className="flex flex-col justify-between gap-3 rounded-xl border border-white/10 bg-black/25 p-4"><div className="space-y-2"><div className="flex flex-wrap items-center justify-between gap-2"><span className="rounded-full border border-white/10 bg-white/5 px-2.5 py-0.5 text-[11px] font-medium text-slate-300">{post.category}</span><span className="text-xs text-slate-400"><span dir="ltr" className="tabular-nums">{post.readingTimeMinutes}</span> دقیقه</span></div><h3 className="text-sm font-semibold text-white">{post.title}</h3><p dir="ltr" className="truncate font-mono text-xs text-slate-400">{post.slug}</p></div><div className="flex items-center gap-2 pt-1"><a href={`/blog/${post.slug}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-white transition hover:border-[#d6ad60]/40 hover:bg-[#d6ad60]/10 hover:text-[#d6ad60]"><ExternalLink className="h-3.5 w-3.5" />باز کردن</a><button type="button" onClick={() => { const fullUrl = `${typeof window !== "undefined" ? window.location.origin : ""}/blog/${post.slug}`; navigator.clipboard?.writeText(fullUrl); setCopiedBlogSlug(post.slug); setTimeout(() => setCopiedBlogSlug((prev) => (prev === post.slug ? null : prev)), 2000); }} className="inline-flex items-center gap-1.5 rounded-lg border border-[#d6ad60]/30 bg-[#d6ad60]/10 px-3 py-1.5 text-xs font-medium text-[#d6ad60] transition hover:bg-[#d6ad60]/20">{copiedBlogSlug === post.slug ? <><Check className="h-3.5 w-3.5" />کپی شد</> : <><Copy className="h-3.5 w-3.5" />کپی لینک</>}</button></div></div>))}</div></div>)}


      </main>

      {/* ═══ مودال افزودن کاربر ═══ */}
      <Dialog open={isAddModalOpen} onOpenChange={setIsAddModalOpen}>
        <DialogContent className="border-white/10 bg-[#0b151f] text-white">
          <DialogHeader>
            <DialogTitle className="text-[#d6ad60]">
              افزودن کاربر جدید
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-4 py-4">
            <div>
              <label className="text-xs text-gray-400">شماره موبایل</label>
              <Input
                value={newUserPhone}
                onChange={(e) => setNewUserPhone(e.target.value)}
                className="mt-1 border-white/10 bg-black/30"
                dir="ltr"
              />
            </div>
            <div>
              <label className="text-xs text-gray-400">نام</label>
              <Input
                value={newUserName}
                onChange={(e) => setNewUserName(e.target.value)}
                className="mt-1 border-white/10 bg-black/30"
              />
            </div>
            <div>
              <label className="text-xs text-gray-400">پلن</label>
              <select
                value={newUserPlan}
                onChange={(e) => setNewUserPlan(e.target.value)}
                className="mt-1 h-10 w-full rounded-md border-white/10 bg-black/30 px-2 text-sm"
              >
                <option value="free">رایگان</option>
                <option value="1_month">یک ماهه</option>
                <option value="3_months">سه ماهه</option>
                <option value="6_months">شش ماهه</option>
                <option value="12_months">یک ساله</option>
              </select>
            </div>
            <div>
              <label className="text-xs text-gray-400">مدت (روز)</label>
              <Input
                type="number"
                value={newUserDays}
                onChange={(e) => setNewUserDays(Number(e.target.value))}
                className="mt-1 border-white/10 bg-black/30"
              />
            </div>
            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                id="sendSmsAdd"
                checked={newUserSendSms}
                onChange={(e) => setNewUserSendSms(e.target.checked)}
                className="accent-[#d6ad60]"
              />
              <label htmlFor="sendSmsAdd" className="text-xs text-gray-400">
                ارسال پیامک اطلاع‌رسانی
              </label>
            </div>
            <Button
              onClick={handleAddUser}
              className="w-full bg-[#d6ad60] text-[#101827] hover:bg-[#d6ad60]/90"
            >
              ثبت کاربر
            </Button>
          </div>
        </DialogContent>
      </Dialog>


      {/* ═══ مودال جزئیات کاربر ═══ */}
{/* ═══ مودال جزئیات کاربر ═══ */}
<Dialog open={isModalOpen} onOpenChange={setIsModalOpen}>
  <DialogContent 
    className="max-h-[95vh] w-[95vw] overflow-y-auto border-white/10 bg-[#030712] p-0 gap-0 text-white shadow-lg"
    style={{ maxWidth: "1200px" }}
  >
    {/* هدر ثابت (Sticky) */}
    <DialogHeader className="sticky top-0 z-20 bg-[#030712]/95 backdrop-blur border-b border-white/10 px-4 py-4 sm:px-6 flex flex-row items-center justify-between">
      <DialogTitle className="flex items-center gap-2 text-lg font-bold text-[#d6ad60]">
        <UserCheck className="h-5 w-5" /> 
        <span className="dir-ltr">{selectedUser?.phone}</span>
        {userDetails?.user?.full_name && (
          <span className="text-sm font-normal text-gray-400">({userDetails.user.full_name})</span>
        )}
      </DialogTitle>
      <DialogClose className="rounded-full p-1.5 text-gray-400 hover:bg-white/10 hover:text-white transition-colors">
        <XIcon className="h-5 w-5" />
      </DialogClose>
    </DialogHeader>

    {userDetails ? (
      <div className="p-4 sm:p-6 space-y-5">
        
        {/* ─── ردیف اول: ۳ کارت بالا ─── */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          
          {/* ۱. مشخصات کاربر */}
          <div className="rounded-xl border border-white/5 bg-[#0b151f] p-4 shadow-sm flex flex-col justify-between h-[240px]">
            <div>
              <h3 className="mb-3 text-sm font-bold text-gray-200 flex items-center gap-2">
                <UserIcon className="h-4 w-4 text-[#d6ad60]" /> مشخصات کاربر
              </h3>
              <div className="space-y-2.5 text-[11px]">

                <div className="flex justify-between items-center border-b border-white/5 pb-1.5">
                  <span className="text-gray-400">آخرین ورود:</span>
                  <span className="dir-ltr text-gray-300">{formatFaDateTime(userDetails.user.last_login)}</span>
                </div>
                <div className="flex justify-between items-center border-b border-white/5 pb-1.5">
                  <span className="text-gray-400">آخرین حضور:</span>
                  <span className={`dir-ltr ${userDetails.user.last_seen_at ? "text-emerald-300" : "text-gray-500"}`}>{formatFaDateTime(userDetails.user.last_seen_at)}</span>
                </div>
                <div className="flex justify-between items-center border-b border-white/5 pb-1.5">
                  <span className="text-gray-400">آی‌پی:</span>
                  <div className="flex items-center gap-2">
                    <span className="dir-ltr font-mono text-gray-300 bg-[#0b151f] px-2 py-0.5 rounded">{userDetails.user.last_ip || "نامشخص"}</span>
                    {userDetails.user.last_ip && (
                      <button onClick={() => navigator.clipboard.writeText(userDetails.user.last_ip)} className="text-[10px] text-[#d6ad60] hover:text-white transition-colors" title="کپی آی‌پی">کپی</button>
                    )}
                  </div>
                </div>
              </div>
            </div>
            <div className="flex flex-col gap-1 border-t border-white/5 pt-2 text-[10px]">
              <span className="text-gray-400">مرورگر و دستگاه:</span>
              <span className="text-gray-300 bg-[#0b151f] px-2 py-1 rounded dir-ltr break-all">
                {parseUserAgent(userDetails.user.last_user_agent).device} / {parseUserAgent(userDetails.user.last_user_agent).browser}
              </span>
            </div>
          </div>

          {/* ۲. وضعیت مالی */}
          <div className="rounded-xl border border-white/5 bg-[#0b151f] p-4 shadow-sm flex flex-col h-[240px]">
            <h3 className="mb-3 text-sm font-bold text-gray-200 flex items-center gap-2">
              <WalletIcon className="h-4 w-4 text-[#d6ad60]" /> وضعیت مالی
            </h3>
            <div className="flex-1 flex flex-col justify-center gap-2.5">
              <div className="rounded-xl border border-green-500/20 bg-green-500/5 p-2 flex justify-between items-center">
                <span className="text-[10px] text-green-400 font-medium">جمع پرداختی‌ها:</span>
                <span className="text-xs font-bold text-green-400 dir-ltr">{(userDetails.total_paid || 0).toLocaleString("fa-IR")}</span>
              </div>
              <div className="rounded-xl border border-purple-500/20 bg-purple-500/5 p-2 flex justify-between items-center">
                <span className="text-[10px] text-purple-400 font-medium">جمع عودت‌ها:</span>
                <span className="text-xs font-bold text-purple-400 dir-ltr">{(userDetails.total_refunded || 0).toLocaleString("fa-IR")}</span>
              </div>
              <div className="rounded-xl border border-blue-500/20 bg-blue-500/5 p-2 flex justify-between items-center">
                <span className="text-[10px] text-blue-400 font-medium">مانده خالص:</span>
                <span className="text-xs font-bold text-blue-400 dir-ltr">{(userDetails.net_balance || 0).toLocaleString("fa-IR")}</span>
              </div>
            </div>
          </div>

          {/* ۳. تغییرات دستی ادمین */}
          <div className="rounded-xl border border-white/5 bg-[#0b151f] p-4 shadow-sm flex flex-col h-[240px]">
            <h3 className="mb-2 text-sm font-bold text-yellow-500 flex items-center gap-2">
              <HistoryIcon className="h-4 w-4" /> تغییرات ادمین
            </h3>
            <div className="flex-1 overflow-y-auto pr-1 space-y-2">
              {!userDetails.subscription_logs || userDetails.subscription_logs.length === 0 ? (
                <div className="h-full flex items-center justify-center text-xs text-gray-500">تغییری ثبت نشده.</div>
              ) : (
                userDetails.subscription_logs.map((log: any) => (
                  <div key={log.id} className="flex flex-col gap-1 rounded-lg border border-white/5 bg-black/20 p-2 text-[10px]">
                    <span className="font-bold text-gray-200 leading-tight">{log.description}</span>
                    <div className="flex justify-between items-center text-[9px] text-gray-400 mt-0.5">
                      <span>{log.admin_phone}</span>
                      <span className="dir-ltr">{formatFaDateTime(log.created_at)}</span>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

        {/* ─── ردیف دوم: مدیریت اشتراک ─── */}
        <div className="rounded-xl border border-white/5 bg-[#0b151f] p-4 sm:p-4 shadow-sm">
          <h3 className="mb-4 text-sm font-bold text-[#d6ad60] flex items-center gap-2">
            <ShieldCheck className="h-4 w-4" /> مدیریت اشتراک
          </h3>
          
          <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
            {/* کارت اول: تغییر پلن */}
            <div className="rounded-xl border border-white/5 bg-black/15 p-3">
              <h4 className="mb-2 text-[11px] font-bold text-gray-300">تغییر/ رزرو  پلن:</h4>
              <div className="flex flex-wrap items-center gap-2">
                <Button size="sm" variant="outline" className="h-8 border-white/10 text-gray-300 hover:bg-[#0b151f] hover:text-white text-xs" onClick={() => handleChangePlan("free")}>
                  دوره رایگان
                </Button>
                {["1_month", "3_months", "6_months", "12_months"].map((plan) => (
                  <Button key={plan} size="sm" variant="outline" className="h-8 border-white/10 text-gray-300 hover:bg-[#0b151f] hover:text-white text-xs" onClick={() => handleChangePlan(plan)}>
                    {getPlanNameFa(plan)}
                  </Button>
                ))}
                <div className="flex items-center gap-2 mr-2">
                  <input type="checkbox" id="sendSmsPlan" checked={sendSmsPlan} onChange={(e) => setSendSmsPlan(e.target.checked)} className="accent-[#d6ad60] h-3.5 w-3.5 cursor-pointer" />
                  <label htmlFor="sendSmsPlan" className="text-[10px] text-gray-400 cursor-pointer">ارسال پیامک</label>
                </div>
              </div>
            </div>

            {/* ردیف دوم: انتخاب اشتراک هدف و تنظیم روزها/تاریخ */}
            <div className="rounded-xl border border-white/5 bg-black/15 p-3">
              <div className="mb-3 max-w-sm">
                <h4 className="mb-2 text-[11px] font-bold text-gray-300">اشتراک موردنظر برای ویرایش:</h4>
                <select
                  value={selectedSubscriptionId}
                  onChange={(e) => setSelectedSubscriptionId(e.target.value)}
                  className="h-9 w-full rounded-md border border-white/10 bg-black/30 px-2 text-xs text-white"
                >
                  <option value="">انتخاب اشتراک...</option>
                  {(userDetails?.subscriptions || []).map((item: any) => (
                    <option key={item.id} value={String(item.id)}>
                      #{item.id} - {getPlanNameFa(item.plan)} ({formatFaDate(item.start)} تا {formatFaDate(item.end)})
                    </option>
                  ))}
                </select>
                <p className="mt-1 text-[10px] text-gray-500">تغییر روز یا تاریخ فقط روی همین اشتراک اعمال می‌شود.</p>
              </div>
              <div className="flex flex-wrap items-end gap-3 sm:gap-5">
              
              <div>
                <h4 className="mb-2 text-[11px] font-bold text-gray-300">تغییر روز پایان اشتراک:</h4>
                <div className="flex items-center gap-2">
                  <Input type="number" placeholder="30" value={adjustDays || ""} onChange={(e) => setAdjustDays(Number(e.target.value))} className="h-8 w-24 border-white/10 bg-black/30 text-white text-xs" />
                  <Button size="sm" variant="outline" onClick={handleAdjustDays} className="h-8 gap-1 border-white/10 text-gray-300 hover:bg-[#0b151f] hover:text-white text-xs">اعمال</Button>
                </div>
              </div>

              <div>
                <h4 className="mb-2 text-[11px] font-bold text-gray-300">تنظیم تاریخ پایان اشتراک:</h4>
                <div className="flex items-center gap-2">
                  <Input type="text" placeholder="1405/11/25" value={newExpiryDate} onChange={(e) => setNewExpiryDate(e.target.value)} className="h-8 w-28 border-white/10 bg-black/30 text-white text-xs text-left dir-ltr" />
                  <Button size="sm" variant="outline" onClick={handleSetExpiryDate} className="h-8 gap-1 border-white/10 text-gray-300 hover:bg-[#0b151f] hover:text-white text-xs">اعمال</Button>
                </div>
              </div>

              <div className="pb-1.5 md:pb-1">
                <div className="flex items-center gap-2">
                  <input type="checkbox" id="sendSmsDays" checked={sendSmsDays} onChange={(e) => setSendSmsDays(e.target.checked)} className="accent-[#d6ad60] h-3.5 w-3.5 cursor-pointer" />
                  <label htmlFor="sendSmsDays" className="text-[10px] text-gray-400 cursor-pointer">ارسال پیامک</label>
                </div>
              </div>
              </div>
            </div>
          </div>
        </div>

        {/* ─── ردیف سوم: تاریخچه‌ها ─── */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="rounded-xl border border-white/5 bg-[#0b151f] p-4 shadow-sm">
            <h3 className="mb-3 text-sm font-bold text-gray-200 flex items-center gap-2">
              <ClockIcon className="h-4 w-4 text-[#d6ad60]" /> تاریخچه اشتراک‌ها
            </h3>
            <div className="max-h-[300px] overflow-y-auto pr-1">
              {userDetails.subscriptions.length === 0 ? (
                <p className="text-xs text-gray-500">سابقه‌ای یافت نشد.</p>
              ) : (
                <table className="w-full text-right text-[11px]">
                  <thead>
                    <tr className="border-b border-white/10 text-gray-400">
                      <th className="pb-2 font-medium">پلن</th>
                      <th className="pb-2 font-medium">شروع</th>
                      <th className="pb-2 font-medium">پایان</th>
                      <th className="pb-2 font-medium">وضعیت</th>
                      <th className="pb-2 font-medium">عملیات</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {userDetails.subscriptions.map((s: any) => {
                      const now = new Date();
                      const endDate = s.end ? new Date(s.end) : null;
                      const startDate = s.start ? new Date(s.start) : null;

                      let realStatus = "expired";
                      if (endDate && endDate <= now) {
                        realStatus = "expired";
                      } else if (
                        s.status === "reserved" ||
                        (startDate && startDate > now)
                      ) {
                        realStatus = "reserved";
                      } else if (s.status === "active" && (!endDate || endDate > now)) {
                        realStatus = "active";
                      }

                      return (
                        <tr key={s.id}>
                          <td className="py-2 font-bold text-gray-200">{getPlanNameFa(s.plan)}</td>
                          <td className="py-2 text-gray-400 dir-ltr">{formatFaDate(s.start)}</td>
                          <td className="py-2 text-gray-400 dir-ltr">{s.end ? formatFaDate(s.end) : "نامحدود"}</td>
                          <td className="py-2">
                            <span className={`inline-block rounded px-1.5 py-0.5 text-[9px] font-bold ${
                              realStatus === "active"
                                ? "bg-green-500/10 text-green-400 border border-green-500/20"
                                : realStatus === "reserved"
                                  ? "bg-yellow-500/10 text-yellow-400 border border-yellow-500/20"
                                  : "bg-red-500/10 text-red-400 border border-red-500/20"
                            }`}>
                              {realStatus === "active" ? "فعال" : realStatus === "reserved" ? "رزرو" : "منقضی"}
                            </span>
                          </td>
                            <td className="py-2">
                              <button
                                onClick={() => handleDeleteSub(s.id)}
                                className="text-[9px] text-red-400 hover:text-red-300 underline"
                                title="حذف این اشتراک"
                              >
                                حذف
                              </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              )}
            </div>
          </div>

          <div className="rounded-xl border border-white/5 bg-[#0b151f] p-4 shadow-sm">
            <h3 className="mb-3 text-sm font-bold text-gray-200 flex items-center gap-2">
              <ReceiptIcon className="h-4 w-4 text-[#d6ad60]" /> تاریخچه پرداخت‌ها
            </h3>
            <div className="max-h-[220px] overflow-y-auto pr-1 space-y-2">
              {userDetails.payments.length === 0 ? <p className="text-xs text-gray-500">ندارد</p> : (
                userDetails.payments.map((p: any) => {
                  const isRefund = p.payment_method === "refund" || p.plan === "refund";
                  return (
                    <div key={p.id} className={`flex items-center justify-between rounded-lg border p-2 text-[11px] ${isRefund ? "border-purple-500/20 bg-purple-500/5" : "border-white/5 bg-black/20"}`}>
                      <div className="flex items-center gap-2">
                        <div className="flex flex-col gap-1">
                          <span className={`font-bold ${isRefund ? "text-purple-400" : "text-gray-200"}`}>{getPlanNameFa(p.plan)}</span>
                          {isRefund && <span className="text-[9px] text-purple-300">عودت وجه توسط مدیر</span>}
                        </div>
                        <span className="text-[10px] text-gray-400 dir-ltr">{p.amount.toLocaleString("fa-IR")}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className={`rounded-full border px-1.5 py-0.5 text-[9px] font-bold ${p.status === "approved" ? "border-green-500/30 text-green-400" : p.status === "pending" ? "border-yellow-500/30 text-yellow-400" : "border-red-500/30 text-red-400"}`}>
                          {p.status === "approved" ? "تایید" : p.status === "pending" ? "در انتظار" : "رد"}
                        </span>
                        <span className="text-[9px] text-gray-400 dir-ltr">{formatFaDate(p.created_at)}</span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>

        {/* ─── ردیف چهارم: امنیت، حذف و افزونه ─── */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          
          {/* امنیت و دسترسی */}
          <div className="rounded-xl border border-white/5 bg-[#0b151f] p-4 shadow-sm space-y-3">
            <h3 className="text-sm font-bold text-gray-200 flex items-center gap-2"><LockIcon className="h-4 w-4 text-[#d6ad60]" /> امنیت</h3>
            <div>
              <h4 className="mb-1 text-[10px] text-gray-400">ریست رمز:</h4>
              <div className="flex gap-2">
                <Input type="text" placeholder="رمز جدید" value={newPasswordForUser} onChange={(e) => setNewPasswordForUser(e.target.value)} className="h-7 flex-1 border-white/10 bg-black/30 text-[10px] text-left dir-ltr" />
                <Button size="sm" variant="outline" onClick={handleResetPassword} className="h-7 border-white/10 text-gray-300 hover:bg-[#0b151f] hover:text-white text-[10px]">ثبت</Button>
              </div>
            </div>
            
            {!userDetails.user.is_active ? (
              <div className="pt-2 border-t border-white/5">
                <Button size="sm" variant="outline" onClick={handleActivateUser} className="h-7 w-full gap-1 border-green-500/20 text-green-400 text-[10px]"><UserCheck2 className="h-3 w-3" /> فعال‌سازی کاربر</Button>
              </div>
            ) : user.phone === "09129630901" && (
              <div className="pt-2 border-t border-white/5">
                {selectedUser.is_admin ? (
                  selectedUser.phone !== "09129630901" && (
                    <Button size="sm" variant="destructive" onClick={() => handleAction(selectedUser.id, `/admin/users/${selectedUser.id}/remove-admin`, "لغو دسترسی؟")} className="h-7 w-full gap-1 text-[10px]"><ShieldAlert className="h-3 w-3" /> لغو ادمین</Button>
                  )
                ) : (
                  <Button size="sm" variant="outline" onClick={() => handleAction(selectedUser.id, `/admin/users/${selectedUser.id}/make-admin`, "ارتقا به مدیر؟")} className="h-7 w-full gap-1 border-orange-500/20 text-orange-400 text-[10px]"><ShieldAlert className="h-3 w-3" /> ارتقا به مدیر</Button>
                )}
              </div>
            )}
          </div>

          {/* منطقه خطر */}
          <div className="rounded-xl border border-red-500/20 bg-red-500/5 p-4 shadow-sm space-y-2">
            <h3 className="text-sm font-bold text-red-400 flex items-center gap-2"><Trash2 className="h-4 w-4" /> منطقه خطر</h3>
            <Button size="sm" variant="outline" onClick={() => setIsRefundModalOpen(true)} className="h-7 w-full gap-1 border-red-500/20 text-red-400 hover:bg-red-500/10 text-[10px]"><DollarSign className="h-3 w-3" /> ثبت عودت</Button>
            <div className="flex items-center gap-2">
              <input type="checkbox" id="deleteHard" checked={deleteHard} onChange={(e) => setDeleteHard(e.target.checked)} className="accent-red-500 h-3 w-3 cursor-pointer" />
              <label htmlFor="deleteHard" className="text-[9px] text-red-400 cursor-pointer">حذف کامل</label>
            </div>
            <Button size="sm" variant="destructive" onClick={handleDeleteUser} className="h-7 w-full gap-1 text-[10px]"><Trash2 className="h-3 w-3" /> حذف / غیر فعال‌سازی کاربر</Button>
          </div>

          {/* آمار افزونه */}
          <div className="rounded-xl border border-white/5 bg-[#0b151f] p-4 shadow-sm">
            <h3 className="mb-2 text-sm font-bold text-gray-200 flex items-center gap-2"><DownloadIcon className="h-4 w-4 text-[#d6ad60]" /> آمار افزونه</h3>
            {extStats ? (
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-2">
                  <div className="rounded-lg border border-white/5 bg-black/30 p-2">
                    <p className="text-[10px] text-gray-400">کل دانلودها</p>
                    <p className="mt-1 text-lg font-bold text-white">{(extStats.total_downloads || 0).toLocaleString("fa-IR")}</p>
                  </div>
                  <div className="rounded-lg border border-white/5 bg-black/30 p-2">
                    <p className="text-[10px] text-gray-400">IPهای متمایز ثبت‌شده</p>
                    <p className="mt-1 text-lg font-bold text-[#d6ad60]">{(extStats.unique_ip_count || 0).toLocaleString("fa-IR")}</p>
                  </div>
                </div>
                <p className="text-[9px] leading-5 text-gray-500">تعداد IP شاخص تقریبیِ اشتراک‌گذاری است و معادل تعداد افراد نیست؛ چند دستگاه ممکن است IP مشترک داشته باشند.</p>
                <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
                  {(extStats.logs || []).length === 0 ? (
                    <p className="rounded-lg border border-white/5 bg-black/20 p-3 text-center text-[10px] text-gray-500">هنوز سابقه دانلودی ثبت نشده است.</p>
                  ) : extStats.logs.map((log: any) => {
                    const parsed = parseUserAgent(log.user_agent || "");
                    return (
                      <div key={log.id} className="rounded-lg border border-white/5 bg-black/20 p-2.5 text-[10px]">
                        <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono font-bold text-[#d6ad60]" dir="ltr">{log.ip_address || "IP نامشخص"}</span>
                          <span className="text-gray-500">{formatFaDateTime(log.downloaded_at)}</span>
                        </div>
                        <div className="flex flex-wrap gap-x-3 gap-y-1 text-gray-300">
                          <span>{parsed.device}</span><span>{parsed.browser}</span>
                        </div>
                        <p className="mt-1 break-all text-[9px] leading-4 text-gray-500" dir="ltr">{log.user_agent || "User-Agent ثبت نشده"}</p>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : <p className="text-xs text-gray-500">در حال دریافت تاریخچه دانلود...</p>}
          </div>
        </div>
      </div>
    ) : (
      <div className="flex justify-center py-20">
        <div className="h-10 w-10 animate-spin rounded-full border-b-2 border-t-2 border-[#d6ad60]"></div>
      </div>
    )}

    <div className="sticky bottom-0 bg-[#030712]/95 backdrop-blur border-t border-white/10 px-4 py-3 sm:px-6 flex justify-end z-20">
      <DialogClose className="border border-white/10 text-gray-300 hover:bg-[#0b151f] hover:text-white h-8 px-4 rounded-md text-xs transition-colors">
        بستن
      </DialogClose>
    </div>
  </DialogContent>
</Dialog>




      {/* ═══ مودال یادداشت ═══ */}
      <Dialog open={isNoteModalOpen} onOpenChange={setIsNoteModalOpen}>
        <DialogContent className="max-w-md border-white/10 bg-[#0b151f] text-white">
          <DialogHeader>
            <DialogTitle className="text-[#d6ad60]">
              {noteAction?.type === "approve" ? "تایید پرداخت" : "رد پرداخت"}
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-4 py-2">
            <p className="text-sm text-gray-400">
              لطفاً دلیل{" "}
              {noteAction?.type === "approve" ? "تایید" : "رد"} را وارد کنید
              (اختیاری):
            </p>
            <textarea
              value={noteText}
              onChange={(e) => setNoteText(e.target.value)}
              placeholder="مثلاً: مبلغ کمتر واریز شده بود..."
              className="h-24 w-full rounded-md border border-white/10 bg-black/30 p-2 text-sm text-white"
            />
            <div className="flex gap-2">
              <Button
                variant="outline"
                onClick={() => setIsNoteModalOpen(false)}
                className="flex-1 border-white/10 text-gray-300"
              >
                لغو
              </Button>
              <Button
                onClick={handleApproveWithNote}
                disabled={noteLoading}
                className={`flex-1 ${noteAction?.type === "approve" ? "bg-green-600" : "bg-red-600"} text-white`}
              >
                {noteLoading ? "..." : "تایید نهایی"}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      {/* ═══ مودال تراکنش ═══ */}
      <Dialog open={isTxDetailOpen} onOpenChange={setIsTxDetailOpen}>
        <DialogContent className="max-w-lg border-white/10 bg-[#0b151f] text-white">
          <DialogHeader>
            <DialogTitle className="text-[#d6ad60]">
              جزئیات و ویرایش تراکنش
            </DialogTitle>
          </DialogHeader>
          {selectedTx && (
            <div className="space-y-4 py-2">
              <div className="space-y-1.5 rounded-lg border border-white/5 bg-black/30 p-3 text-xs">
                <div className="flex justify-between">
                  <span className="text-gray-400">کاربر:</span>
                  <span className="dir-ltr font-mono text-white">
                    {selectedTx.user_phone}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-400">پلن:</span>
                  <span className="text-white">
                    {getPlanNameFa(selectedTx.plan)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-400">روش پرداخت:</span>
                  <span className="text-white">
                    {paymentMethodLabel(selectedTx.payment_method)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-400">تاریخ درخواست:</span>
                  <span className="text-white">
                    {formatFaDateTime(selectedTx.created_at)}
                  </span>
                </div>

                {selectedTx?.zibal_ref_id && (
                  <div className="flex justify-between text-xs">
                    <span className="text-gray-400">شماره پیگیری:</span>
                    <span className="font-mono text-[#d6ad60]" dir="ltr">
                      {selectedTx.zibal_ref_id}
                    </span>
                  </div>
                )}

                {selectedTx.payment_time && (
                  <div className="flex justify-between">
                    <span className="text-gray-400">زمان واریز:</span>
                    <span className="text-white">
                      {selectedTx.payment_time}
                    </span>
                  </div>
                )}
                {selectedTx.receipt_note && (
                  <div className="flex justify-between">
                    <span className="text-gray-400">توضیحات کاربر:</span>
                    <span className="text-white">
                      {selectedTx.receipt_note}
                    </span>
                  </div>
                )}
              </div>

              <div className="space-y-3">
                <div>
                  <label className="mb-1 block text-xs text-gray-400">
                    مبلغ (تومان)
                  </label>
                  <Input
                    type="number"
                    value={txNewAmount}
                    onChange={(e) => setTxNewAmount(Number(e.target.value))}
                    disabled={selectedTx?.payment_method === "zibal"}  // 🔴 غیرفعال برای زیبال
                    className="border-white/10 bg-black/30 text-white"
                    dir="ltr"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs text-gray-400">
                    وضعیت
                  </label>
                  <select
                    value={txNewStatus}
                    onChange={(e) => setTxNewStatus(e.target.value)}

                    className="h-10 w-full rounded-md border-white/10 bg-black/30 px-2 text-sm"
                  >
                    <option value="pending">در حال بررسی</option>
                    <option value="approved">تایید شده</option>
                    <option value="rejected">رد شده</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs text-gray-400">
                    یادداشت ادمین
                  </label>
                  <textarea
                    value={txNewNote}
                    onChange={(e) => setTxNewNote(e.target.value)}
                    placeholder="دلیل تغییر..."
                    className="h-24 w-full rounded-md border border-white/10 bg-black/30 p-2 text-sm text-white"
                  />
                </div>
              </div>

              <div className="flex gap-2 pt-2">
                <Button
                  variant="outline"
                  onClick={() => setIsTxDetailOpen(false)}
                  className="flex-1 border-white/10 text-gray-300"
                >
                  لغو
                </Button>
                <Button
                  onClick={saveTxDetail}
                  disabled={txDetailLoading}
                  className="flex-1 bg-[#d6ad60] font-bold text-[#101827]"
                >
                  {txDetailLoading ? "..." : "ذخیره تغییرات"}
                </Button>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>

      {/* ═══ مودال عودت ═══ */}
      <Dialog open={isRefundModalOpen} onOpenChange={setIsRefundModalOpen}>
        <DialogContent className="max-w-md border-white/10 bg-[#0b151f] text-white">
          <DialogHeader>
            <DialogTitle className="text-[#d6ad60]">
              ثبت درخواست عودت
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-4 py-2">
            <div>
              <label className="mb-1 block text-xs text-gray-400">
                عودت وجه برای کدام اشتراک ثبت می‌شود؟
              </label>
              <select
                value={selectedSubscriptionId}
                onChange={(e) => setSelectedSubscriptionId(e.target.value)}
                className="h-10 w-full rounded-md border border-white/10 bg-black/30 px-2 text-sm text-white"
              >
                <option value="">انتخاب اشتراک...</option>
                {(userDetails?.subscriptions || []).filter((item: any) => item.plan !== "free").map((item: any) => (
                  <option key={item.id} value={String(item.id)}>
                    #{item.id} - {getPlanNameFa(item.plan)} ({formatFaDate(item.start)} تا {formatFaDate(item.end)}){item.status === "reserved" ? " - رزرو شده" : item.status === "active" ? " - فعال" : " - " + (item.status || "")}
                  </option>
                ))}
              </select>
              <p className="mt-1 text-[10px] text-gray-500">
                سوابق عودت دقیقاً به همین اشتراک متصل می‌شود؛ حتی اگر اشتراک رزرو شده باشد.
              </p>
            </div>
            <div>
              <label className="mb-1 block text-xs text-gray-400">
                مبلغ عودت (تومان)
              </label>
              <Input
                type="number"
                value={refundAmount || ""}
                onChange={(e) => setRefundAmount(Number(e.target.value))}
                className="border-white/10 bg-black/30 text-white"
                dir="ltr"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-gray-400">
                توضیحات (مثلاً شماره کارت)
              </label>
              <textarea
                value={refundNote}
                onChange={(e) => setRefundNote(e.target.value)}
                placeholder="شماره کارت: ..."
                className="h-24 w-full rounded-md border border-white/10 bg-black/30 p-2 text-sm text-white"
              />
            </div>
            <div className="flex gap-2 pt-2">
              <Button
                variant="outline"
                onClick={() => setIsRefundModalOpen(false)}
                className="flex-1 border-white/10 text-gray-300"
              >
                لغو
              </Button>
              <Button
                onClick={handleCreateRefund}
                disabled={refundLoading || !selectedSubscriptionId || refundAmount <= 0}
                className="flex-1 bg-[#d6ad60] font-bold text-[#101827]"
              >
                {refundLoading ? "..." : "ثبت درخواست"}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      {/* ═══ مودال تایید و توضیح مستقل عودت وجه ═══ */}
      <Dialog
        open={!!refundApprovalTarget}
        onOpenChange={(open) => {
          if (!open && !refundApprovalLoading) {
            setRefundApprovalTarget(null);
            setRefundApprovalNote("");
          }
        }}
      >
        <DialogContent className="max-w-md border-purple-500/20 bg-[#0b151f] text-white">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-purple-300">
              <CheckCircle2 className="h-5 w-5" /> تایید نهایی عودت وجه
            </DialogTitle>
          </DialogHeader>
          {refundApprovalTarget && (
            <div className="space-y-3 py-2">
              <div className="rounded-lg border border-purple-500/20 bg-purple-500/5 p-3 text-xs">
                <div className="flex justify-between gap-3"><span className="text-gray-400">کد پیگیری</span><b className="font-mono text-purple-300" dir="ltr">{refundApprovalTarget.reference_code || `RF-${String(refundApprovalTarget.id).padStart(6, "0")}`}</b></div>
                <div className="mt-2 flex justify-between gap-3"><span className="text-gray-400">اشتراک مورد عودت</span><b className="font-mono text-blue-300" dir="ltr">{refundApprovalTarget.subscription_id ? `SUB-${String(refundApprovalTarget.subscription_id).padStart(6, "0")}` : "شناسه ثبت نشده"}</b></div>
                <div className="mt-2 flex justify-between gap-3"><span className="text-gray-400">مبلغ</span><b className="text-white">{Number(refundApprovalTarget.refund_amount || 0).toLocaleString("fa-IR")} تومان</b></div>
                <div className="mt-2 flex justify-between gap-3"><span className="text-gray-400">کاربر</span><b dir="ltr">{refundApprovalTarget.user_phone}</b></div>
              </div>
              {refundApprovalTarget.admin_note && (
                <div className="rounded-lg border border-yellow-500/20 bg-yellow-500/5 p-3 text-xs">
                  <div className="mb-1 font-bold text-yellow-300">توضیح ثبت اولیه درخواست</div>
                  <p className="leading-6 text-gray-300">{refundApprovalTarget.admin_note}</p>
                </div>
              )}
              <div>
                <label className="mb-1 block text-xs font-bold text-gray-300">توضیح مستقل مدیر هنگام تایید</label>
                <textarea
                  value={refundApprovalNote}
                  onChange={(e) => setRefundApprovalNote(e.target.value)}
                  placeholder="مثلاً عودت به کارت ثبت‌شده انجام شد..."
                  className="min-h-24 w-full rounded-lg border border-white/10 bg-black/30 p-3 text-sm text-white outline-none focus:border-purple-400"
                />
                <p className="mt-1 text-[10px] leading-5 text-gray-500">این توضیح جدا از توضیح ثبت اولیه ذخیره می‌شود و در سوابق تراکنش عودت همین کد پیگیری نمایش داده خواهد شد.</p>
              </div>
              <div className="flex gap-2 pt-1">
                <Button variant="outline" disabled={refundApprovalLoading} onClick={() => setRefundApprovalTarget(null)} className="flex-1 border-white/10 text-gray-300">انصراف</Button>
                <Button disabled={refundApprovalLoading} onClick={handleApproveRefund} className="flex-1 bg-purple-600 font-bold text-white hover:bg-purple-700">{refundApprovalLoading ? "در حال ثبت..." : "تایید و ثبت عودت"}</Button>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>

      {/* ═══ مودال تایید ═══ */}
      <Dialog open={isConfirmOpen} onOpenChange={setIsConfirmOpen}>
        <DialogContent className="max-w-md border-white/10 bg-[#0b151f] text-white">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-[#d6ad60]">
              <AlertTriangle className="h-5 w-5" /> تایید عملیات
            </DialogTitle>
          </DialogHeader>
          <p className="py-4 text-sm text-gray-300">{confirmAction?.message}</p>
          <div className="flex justify-end gap-2">
            <Button
              variant="outline"
              onClick={() => setIsConfirmOpen(false)}
              className="border-white/10 text-gray-300"
            >
              لغو
            </Button>
            <Button
              onClick={executeAction}
              className={
                confirmAction?.type === "delete_backups"
                  ? "bg-red-500 text-white hover:bg-red-600"
                  : "bg-[#d6ad60] text-[#101827] hover:bg-[#d6ad60]/90"
              }
            >
              تایید
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <Footer />
    </div>
  );
}
