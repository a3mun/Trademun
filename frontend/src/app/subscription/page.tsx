"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { motion } from "framer-motion";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

import {
  ArrowRight,
  Check,
  CheckCircle2,
  Copy,
  ShieldCheck,
  Zap,
  Gift,
  CreditCard,
  Wallet,
  Sparkles,
  Clock,
  Info,
  LayoutDashboard,
  AlertTriangle,
  XCircle,
  RefreshCw,
  TrendingUp,
  BarChart3,
  BrainCircuit,
  ScanSearch,
  Activity,
  CandlestickChart,
  Globe2,
  Layers3,
  Database,
  Puzzle,
  Ticket,
  LockKeyhole,
  ChevronLeft,
  Bot,
} from "lucide-react";

import { Header } from "@/components/layout/Header";
import { PublicFooter } from "@/components/layout/PublicFooter";
import { getToken, getUser } from "@/lib/auth";

const CARD_NUMBER = "5859-4710-1084-0910";
const CARD_HOLDER = "";
const PENDING_KEY = "trademun_pending_request";

type PaymentMethod = "zibal" | "card";

type Plan = {
  id: string;
  title: string;
  price: number | string;
  oldPrice: number | string;
  discount: number;
  days: number;
  popular: boolean;
  requiresBaseSubscription?: boolean;
  isAddon?: boolean;
  temporarilyDisabled?: boolean;
};

const BOT_ADDON_PLAN_ID = "trading_bot_1_month";

const PLAN_TITLES: Record<string, string> = {
  "1_month": "یک‌ماهه",
  "3_months": "سه‌ماهه",
  "6_months": "شش‌ماهه",
  "12_months": "یک‌ساله",
  "1_year": "یک‌ساله",
  "trading_bot_1_month": "ربات معامله‌گر · یک‌ماهه",
};

const PLAN_DAYS: Record<string, number> = {
  "1_month": 30,
  "3_months": 90,
  "6_months": 180,
  "12_months": 365,
  "1_year": 365,
  "trading_bot_1_month": 30,
};

const numberFormat = new Intl.NumberFormat("en-US");

function formatPrice(value: unknown) {
  const number = Number(value);

  if (!Number.isFinite(number) || number < 0) {
    return "—";
  }

  return numberFormat.format(number);
}

function getDiscountPercent(plan: Plan | undefined): number {
  if (!plan) return 0;
  const oldPrice = Number(plan.oldPrice);
  const price = Number(plan.price);
  if (Number.isFinite(oldPrice) && Number.isFinite(price) && oldPrice > 0) {
    return oldPrice > price ? Math.round(((oldPrice - price) / oldPrice) * 100) : 0;
  }
  const explicit = Number(plan.discount);
  return Number.isFinite(explicit) ? Math.max(0, Math.min(100, Math.round(explicit))) : 0;
}

function formatPriceLabel(value: unknown): string {
  const amount = Number(value);
  if (!Number.isFinite(amount) || amount < 0) return "—";
  return amount === 0 ? "رایگان" : formatPrice(amount) + " تومان";
}

function getPlanTitle(id: string) {
  return PLAN_TITLES[id] || id.replace(/_/g, " ");
}

function getPlanDays(id: string) {
  return PLAN_DAYS[id] || 30;
}

const featureGroups = [
  {
    title: "تحلیل بازارهای مالی",
    description: "بررسی بازارهای مختلف از یک محیط واحد",
    icon: CandlestickChart,
    features: [
      "تحلیل تکنیکال رمزارزها در صرافی‌های ایرانی",
      "تحلیل فارکس، طلا، نفت و شاخص‌ها",
      "تحلیل تکنیکال بورس تهران",
      "مقایسه قیمت صرافی‌ها",
      "بررسی عمق بازار",
      "تحلیل بنیادین بازار (به‌زودی)",
    ],
  },
  {
    title: "سیگنال و ابزارهای معاملاتی",
    description: "ابزارهایی برای بررسی دقیق‌تر موقعیت‌های معاملاتی",
    icon: Activity,
    features: [
      "کارت سیگنال و جدول تایم‌فریم‌ها",
      "سیگنال‌های زنده بازار",
      "سناریوهای پیش‌روی بازار",
      "نقاط حمایت و مقاومت",
      "چک‌لیست اندیکاتورها",
      "شاخص ترس و طمع بازار",
      "آمار عملکرد سیگنال‌ها",
    ],
  },
  {
    title: "هوش مصنوعی و تحلیل هوشمند",
    description: "ابزارهای هوشمند برای کمک به بررسی بازار",
    icon: BrainCircuit,
    features: [
      "اسکنر فرصت‌های معاملاتی",
      "مشاوره هوشمند با استفاده از هوش مصنوعی",
      "کپی و دریافت داده‌های خام",
    ],
  },
  {
    title: "مرکز ربات معامله‌گر",
    description: "پایش فرصت‌های تعهدی نوبیتکس با موتور تحلیل تریدمون و مدیریت هوشمند موقعیت‌ها",
    icon: Bot,
    features: [
      "اتصال امن به حساب نوبیتکس و پایش اطلاعات بازار",
      "شناسایی و رتبه‌بندی فرصت‌ها با موتور تحلیل تریدمون",
      "محاسبه هوشمند حجم، مارجین و حدود ریسک",
      "مدیریت موقعیت‌ها، پایش لحظه‌ای و گزارش عملکرد",
    ],
  },
  {
    title: "افزونه‌ها و ابزارهای جانبی",
    description: "ابزارهای تکمیلی در کنار امکانات تریدمون",
    icon: Puzzle,
    features: [
      "افزونه کروم دریا گلد",
      "افزونه کروم آلفا گلد",
      "ثبت درخواست افزونه سفارشی از طریق تیکت پشتیبانی",
    ],
  },
];

export default function SubscriptionPage() {
  const router = useRouter();

  const [selectedPlan, setSelectedPlan] = useState("3_months");
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("zibal");
  const [paymentTime, setPaymentTime] = useState("");
  const [note, setNote] = useState("");

  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);
  const [copied, setCopied] = useState(false);

  const [isConfirmOpen, setIsConfirmOpen] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isErrorOpen, setIsErrorOpen] = useState(false);

  const [plans, setPlans] = useState<Plan[]>([]);
  const [plansLoading, setPlansLoading] = useState(true);
  const [plansError, setPlansError] = useState(false);
  const [baseSubscriptionActive, setBaseSubscriptionActive] = useState(false);
  const [subscriptionStatusLoading, setSubscriptionStatusLoading] = useState(true);
  const [subscriptionStatusError, setSubscriptionStatusError] = useState(false);
  const [botSubscriptionActive, setBotSubscriptionActive] = useState(false);
  const [botSalesEnabled, setBotSalesEnabled] = useState(true);
  const [newCustomerSalesEnabled, setNewCustomerSalesEnabled] = useState(true);
  const [hasPaidSubscriptionHistory, setHasPaidSubscriptionHistory] = useState(false);
  const [botCustomerHistory, setBotCustomerHistory] = useState(false);
  const [botSubscriptionReserved, setBotSubscriptionReserved] = useState(false);
  const [botSubscriptionStart, setBotSubscriptionStart] = useState<string | null>(null);
  const [botSubscriptionEnd, setBotSubscriptionEnd] = useState<string | null>(null);
  const [freeActivated, setFreeActivated] = useState(false);
  const [includeBotAddon, setIncludeBotAddon] = useState(false);
  const [freeActivatedBot, setFreeActivatedBot] = useState(false);
  const [gatewayTemporarilyDisabled, setGatewayTemporarilyDisabled] = useState(false);
  const [cardToCardTemporarilyDisabled, setCardToCardTemporarilyDisabled] = useState(false);
  const [disabledPlanIds, setDisabledPlanIds] = useState<string[]>([]);

  const copyTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const apiUrl =
    process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

  const token = getToken();

  const selectedPlanData = plans.find(
    (plan) => plan.id === selectedPlan
  );
  const botAddonPlan = plans.find((plan) => plan.isAddon);
  const isBundledSelection = Boolean(includeBotAddon && !baseSubscriptionActive && selectedPlanData && !selectedPlanData.isAddon);
  const botTermMonths = 1;
  const bundledBotPrice = Number(botAddonPlan?.price ?? 0) * botTermMonths;
  const checkoutTotalPrice = Number(selectedPlanData?.price ?? 0) +
    (isBundledSelection ? bundledBotPrice : 0);

  const isPlanTemporarilyDisabled = useCallback(
    (planId: string) => {
      if (disabledPlanIds.includes(planId)) return true;
      const matchedPlan = plans.find((plan) => plan.id === planId);
      return matchedPlan?.temporarilyDisabled === true;
    },
    [disabledPlanIds, plans]
  );
  const botPlanTemporarilyDisabled = isPlanTemporarilyDisabled(BOT_ADDON_PLAN_ID);
  const selectedPlanTemporarilyDisabled = isPlanTemporarilyDisabled(selectedPlan);
  const selectedCheckoutTemporarilyDisabled = selectedPlanTemporarilyDisabled || (includeBotAddon && botPlanTemporarilyDisabled);
  const bothPaymentMethodsDisabled = gatewayTemporarilyDisabled && cardToCardTemporarilyDisabled;
  const selectedPaymentMethodDisabled = (paymentMethod === "zibal" && gatewayTemporarilyDisabled) || (paymentMethod === "card" && cardToCardTemporarilyDisabled);
  const isFreeSelected = checkoutTotalPrice === 0;

  useEffect(() => {
    if (paymentMethod === "zibal" && gatewayTemporarilyDisabled && !cardToCardTemporarilyDisabled) {
      setPaymentMethod("card");
    } else if (paymentMethod === "card" && cardToCardTemporarilyDisabled && !gatewayTemporarilyDisabled) {
      setPaymentMethod("zibal");
    }
  }, [paymentMethod, gatewayTemporarilyDisabled, cardToCardTemporarilyDisabled]);

  useEffect(() => {
    if (includeBotAddon && botPlanTemporarilyDisabled) {
      setIncludeBotAddon(false);
    }
  }, [includeBotAddon, botPlanTemporarilyDisabled]);

  const loadPlans = useCallback(async () => {
    setPlansLoading(true);
    setPlansError(false);

    try {
      const response = await fetch(`${apiUrl}/admin/pricing`, {
        cache: "no-store",
      });

      if (!response.ok) {
        throw new Error("دریافت اطلاعات قیمت‌گذاری ناموفق بود.");
      }

      const data = await response.json();
      try {
        const salesResponse = await fetch(`${apiUrl}/subscription/sales-status`, { cache: "no-store" });
        const salesPayload = salesResponse.ok ? await salesResponse.json() : null;
        setBotSalesEnabled(salesPayload?.bot_addon_sales_enabled !== false);
        setNewCustomerSalesEnabled(salesPayload?.new_customer_purchases_enabled !== false);
        setGatewayTemporarilyDisabled(salesPayload?.gateway_temporarily_disabled === true);
        setCardToCardTemporarilyDisabled(salesPayload?.card_to_card_temporarily_disabled === true);
        setDisabledPlanIds(Array.isArray(salesPayload?.disabled_plan_ids) ? salesPayload.disabled_plan_ids : []);
      } catch {
        setBotSalesEnabled(true);
        setNewCustomerSalesEnabled(true);
      }

      if (!data || typeof data !== "object" || Array.isArray(data)) {
        throw new Error("ساختار اطلاعات قیمت‌گذاری معتبر نیست.");
      }

      const formatted: Plan[] = Object.entries(data).map(
        ([id, value]: [string, any]) => ({
          id,
          title: getPlanTitle(id),
          price: value?.price ?? 0,
          oldPrice: value?.old_price ?? 0,
          discount: Number(value?.discount ?? 0) || 0,
          days: getPlanDays(id),
          popular: Boolean(value?.popular),
          requiresBaseSubscription: Boolean(value?.requires_base_subscription),
          isAddon: Boolean(value?.is_addon),
          temporarilyDisabled: Boolean(value?.temporarily_disabled),
        })
      );

      setPlans(formatted);

      if (formatted.length > 0) {
        setSelectedPlan((current) => {
          if (formatted.some((plan) => plan.id === current)) {
            return current;
          }

          return (
            formatted.find((plan) => plan.popular)?.id ||
            formatted[0].id
          );
        });
      }
    } catch (error) {
      console.error("Subscription pricing error:", error);
      setPlansError(true);
    } finally {
      setPlansLoading(false);
    }
  }, [apiUrl]);

  useEffect(() => {
    if (
      typeof window !== "undefined" &&
      localStorage.getItem(PENDING_KEY) === "true"
    ) {
      setSuccess(true);
    }

    const searchParams = new URLSearchParams(window.location.search);
    const requestedProduct = searchParams.get("product");
    const requestedPlan = searchParams.get("plan");
    loadPlans();

    const isAdmin = getUser()?.is_admin === true;
    if (!token && requestedPlan && PLAN_DAYS[requestedPlan]) {
      setSelectedPlan(requestedPlan);
    }
    if (requestedProduct === "trading_bot_1_month" && !token) {
      if (!requestedPlan || !PLAN_DAYS[requestedPlan]) setSelectedPlan("1_month");
      setIncludeBotAddon(true);
    }
    if (isAdmin) setBaseSubscriptionActive(true);
    if (token) {
      fetch(apiUrl + "/subscription/my", { headers: { Authorization: "Bearer " + token }, cache: "no-store" })
        .then(async (response) => {
          if (!response.ok) {
            setSubscriptionStatusError(true);
            return;
          }
          const payload = await response.json();
          setHasPaidSubscriptionHistory(payload?.has_paid_subscription_history === true);
          const base = payload?.subscription;
          const now = Date.now();
          const baseStart = base?.start_date ? new Date(base.start_date).getTime() : 0;
          const baseEnd = base?.end_date ? new Date(base.end_date).getTime() : 0;
          const baseActive = isAdmin || Boolean(base?.status === "active" && base?.plan !== "free" && (!baseStart || baseStart <= now) && baseEnd > now);
          setBaseSubscriptionActive(baseActive);
          const bot = payload?.trading_bot_subscription;
          const botActive = bot?.active === true;
          const botReserved = bot?.status === "reserved";
          setBotSubscriptionActive(botActive);
          setBotCustomerHistory(bot?.has_history === true);
          setBotSubscriptionReserved(botReserved);
          setBotSubscriptionStart(typeof bot?.start_date === "string" ? bot.start_date : null);
          setBotSubscriptionEnd(typeof bot?.end_date === "string" ? bot.end_date : null);
          if (requestedProduct === "trading_bot_1_month") {
            if (baseActive && !botActive && !botReserved) {
              setSelectedPlan("trading_bot_1_month");
              setIncludeBotAddon(false);
            } else if (!baseActive) {
              setSelectedPlan(requestedPlan && PLAN_DAYS[requestedPlan] ? requestedPlan : "1_month");
              setIncludeBotAddon(!botReserved);
            }
          }
        }).catch(() => setSubscriptionStatusError(true))
        .finally(() => setSubscriptionStatusLoading(false));
    } else {
      setSubscriptionStatusLoading(false);
    }

    return () => {
      if (copyTimeoutRef.current) {
        clearTimeout(copyTimeoutRef.current);
      }
    };
  }, [loadPlans, token, apiUrl]);

  const showError = (message: string) => {
    setErrorMessage(message);
    setIsErrorOpen(true);
  };

  const copyCard = async () => {
    try {
      await navigator.clipboard.writeText(
        CARD_NUMBER.replace(/-/g, "")
      );

      setCopied(true);

      if (copyTimeoutRef.current) {
        clearTimeout(copyTimeoutRef.current);
      }

      copyTimeoutRef.current = setTimeout(() => {
        setCopied(false);
      }, 2000);
    } catch {
      showError(
        "کپی شماره کارت انجام نشد. لطفاً شماره کارت را به‌صورت دستی کپی کنید."
      );
    }
  };

  const openConfirm = () => {
    if (!token) {
      const returnParams = new URLSearchParams();
      returnParams.set("plan", selectedPlan);
      if (includeBotAddon || selectedPlanData?.isAddon) {
        returnParams.set("product", "trading_bot_1_month");
      }
      const returnPath = "/subscription?" + returnParams.toString();
      router.push("/login?next=" + encodeURIComponent(returnPath));
      return;
    }

    if (!selectedPlanData) {
      showError("لطفاً ابتدا یک اشتراک معتبر انتخاب کنید.");
      return;
    }
    if (selectedPlanData.requiresBaseSubscription && !baseSubscriptionActive) {
      showError("برای فعال‌سازی ربات، ابتدا باید یکی از اشتراک‌های حرفه‌ای تریدمون را تهیه کنید.");
      return;
    }
    const isBotPurchase = selectedPlanData.isAddon || isBundledSelection;
    if (!newCustomerSalesEnabled && !hasPaidSubscriptionHistory && getUser()?.is_admin !== true) {
      showError("ثبت خرید برای مشتریان جدید موقتاً متوقف شده است. این محدودیت روی اشتراک‌های فعال و تمدید مشتریان قبلی اعمال نمی‌شود.");
      return;
    }
    if (isBotPurchase && !botSalesEnabled && !botCustomerHistory) {
      showError("فروش افزونه ربات موقتاً متوقف شده است؛ دسترسی مشتریان فعلی حفظ می‌شود.");
      return;
    }
    if ((selectedPlanData.requiresBaseSubscription || includeBotAddon) && botSubscriptionReserved) {
      showError("تمدید ربات از قبل رزرو شده است و امکان ثبت سفارش تکراری وجود ندارد.");
      return;
    }
    if (selectedPlanData.requiresBaseSubscription && botSubscriptionActive) {
      showError("اشتراک ربات شما در حال حاضر فعال است.");
      return;
    }
    if (includeBotAddon && (!botAddonPlan || selectedPlanData.isAddon)) {
      showError("برای افزودن ربات، ابتدا یکی از پلن‌های حرفه‌ای را انتخاب کنید.");
      return;
    }

    if (
      !Number.isFinite(checkoutTotalPrice) ||
      checkoutTotalPrice < 0
    ) {
      showError(
        "قیمت این اشتراک در حال حاضر معتبر نیست. لطفاً کمی بعد دوباره تلاش کنید."
      );
      return;
    }

    if (selectedCheckoutTemporarilyDisabled) {
      showError("اشتراک انتخاب‌شده موقتاً غیرفعال است و در حال حاضر امکان خرید آن وجود ندارد.");
      return;
    }
    if (!isFreeSelected && bothPaymentMethodsDisabled) {
      showError("هر دو روش پرداخت موقتاً غیرفعال هستند. لطفاً کمی بعد دوباره تلاش کنید.");
      return;
    }
    if (!isFreeSelected && selectedPaymentMethodDisabled) {
      showError("روش پرداخت انتخاب‌شده موقتاً غیرفعال است. لطفاً روش پرداخت دیگری انتخاب کنید.");
      return;
    }

    setIsConfirmOpen(true);
  };

  // منطق اصلی پرداخت حفظ شده است.
  const executePayment = async () => {
    setIsConfirmOpen(false);

    const checkoutPlanId = isBundledSelection
      ? `bundle_${selectedPlan}_bot`
      : selectedPlan;
    const checkoutPrice = checkoutTotalPrice;
    const isZeroPrice = checkoutPrice === 0;
    if (selectedCheckoutTemporarilyDisabled) {
      showError("اشتراک انتخاب‌شده موقتاً غیرفعال است و در حال حاضر امکان خرید آن وجود ندارد.");
      return;
    }
    if (!isZeroPrice && bothPaymentMethodsDisabled) {
      showError("هر دو روش پرداخت موقتاً غیرفعال هستند. لطفاً کمی بعد دوباره تلاش کنید.");
      return;
    }
    if (!isZeroPrice && selectedPaymentMethodDisabled) {
      showError("روش پرداخت انتخاب‌شده موقتاً غیرفعال است. لطفاً روش پرداخت دیگری انتخاب کنید.");
      return;
    }
    if (!isZeroPrice && paymentMethod === "card" && !paymentTime.trim()) {
      showError(
        "لطفاً زمان واریز را وارد کنید (مثال: 1404/10/25 - 16:42)"
      );
      return;
    }

    setLoading(true);

    try {
      const endpoint = isZeroPrice
        ? "/subscription/activate-free"
        : paymentMethod === "zibal"
          ? "/subscription/pay/zibal"
          : "/subscription/request";

      const res = await fetch(`${apiUrl}${endpoint}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          plan: checkoutPlanId,
          receipt_note: note,
          payment_time:
            paymentMethod === "zibal" ? "online" : paymentTime,
          payment_method: paymentMethod,
          amount: checkoutPrice,
          plan_price_at_purchase: checkoutPrice,
        }),
      });

      const data = await res.json();

      if (!res.ok) {
        const code = typeof data?.detail === "string" ? data.detail : "";
        const paymentMessages: Record<string, string> = {
          base_subscription_required: "برای فعال‌سازی ربات، ابتدا اشتراک حرفه‌ای تریدمون را تهیه کنید.",
          bot_subscription_already_active: "اشتراک ربات شما در حال حاضر فعال است.",
          bot_subscription_already_reserved: "تمدید اشتراک ربات از قبل ثبت شده است.",
          already_reserved: "یک اشتراک رزروشده در حساب شما وجود دارد؛ پس از شروع یا پایان آن می‌توانید اشتراک جدید تهیه کنید.",
          "365_limit": "با خرید این پلن، مجموع مدت اشتراک شما از سقف ۳۶۵ روز بیشتر می‌شود.",
          bot_subscription_365_limit: "مدت دسترسی ربات از سقف مجاز تمدید بیشتر می‌شود.",
          bundle_requires_new_base_subscription: "اشتراک حرفه‌ای شما فعال است؛ برای افزودن ربات، دسترسی ربات را جداگانه انتخاب کنید.",
          pending_payment_request_exists: "یک درخواست پرداخت در حال بررسی دارید؛ ابتدا وضعیت همان درخواست را پیگیری کنید.",
          new_customer_purchases_paused: "ثبت خرید برای مشتریان جدید موقتاً متوقف شده است؛ مشتریان دارای سابقه خرید می‌توانند تمدید کنند.",
          bot_addon_sales_paused: "فروش افزونه ربات موقتاً متوقف شده است؛ دسترسی مشتریان فعلی حفظ می‌شود.",
          plan_requires_payment: "قیمت این اشتراک تغییر کرده است؛ صفحه را تازه‌سازی کنید و روش پرداخت را انتخاب کنید.",
          free_plan_use_activation_endpoint: "این اشتراک رایگان است و باید بدون ورود به درگاه فعال شود؛ صفحه را تازه‌سازی کنید.",
        };
        if (res.status === 403 && code && !paymentMessages[code]) {
          throw new Error(code);
        }
        throw new Error(paymentMessages[code] || (code && /[\u0600-\u06FF]/.test(code) ? code : "ثبت درخواست انجام نشد. لطفاً وضعیت اشتراک و درخواست‌های قبلی خود را بررسی کنید."));
      }

      if (!isZeroPrice && paymentMethod === "zibal" && data.payment_url) {
        window.location.href = data.payment_url;
      } else {
        if (!isZeroPrice && typeof window !== "undefined") {
          localStorage.setItem(PENDING_KEY, "true");
        }
        setFreeActivated(isZeroPrice);
        setFreeActivatedBot(isZeroPrice && (selectedPlanData?.requiresBaseSubscription || isBundledSelection));
        setSuccess(true);
        if (isZeroPrice && (selectedPlanData?.requiresBaseSubscription || isBundledSelection)) {
          setBotSubscriptionActive(true);
          if (typeof data.bot_subscription_end === "string") setBotSubscriptionEnd(data.bot_subscription_end);
          else if (typeof data.end_date === "string" && selectedPlanData?.requiresBaseSubscription) setBotSubscriptionEnd(data.end_date);
        }
        if (isZeroPrice && !selectedPlanData?.isAddon) setBaseSubscriptionActive(true);
      }
    } catch (err: any) {
      showError(
        err?.message || "ارتباط با سرور برقرار نشد. لطفاً دوباره تلاش کنید."
      );
    } finally {
      setLoading(false);
    }
  };

  const isCardPayment = paymentMethod === "card" && checkoutTotalPrice > 0;

  return (
    <div
      data-responsive-scope="subscription"
      className="flex min-h-screen min-w-0 flex-col overflow-hidden bg-[#030712] text-white"
      dir="rtl"
    >
      <Header />

      <main className="relative flex-1">
        {/* پس‌زمینه تزئینی */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-[520px] overflow-hidden"
        >
        </div>

        <div className="relative mx-auto w-full max-w-6xl px-4 pb-16 pt-5 sm:px-6 sm:pt-8 lg:px-8">
          {!newCustomerSalesEnabled && !hasPaidSubscriptionHistory && getUser()?.is_admin !== true && (
            <div role="status" className="mb-4 rounded-xl border border-amber-400/20 bg-amber-400/[0.05] p-3 text-xs leading-6 text-amber-100/90">
              پذیرش مشتریان جدید موقتاً متوقف است. کاربران دارای سابقه اشتراک پولی می‌توانند تمدید کنند؛ اشتراک‌های فعال تحت تأثیر این تنظیم قرار نمی‌گیرند.
            </div>
          )}
          {!botSalesEnabled && !botCustomerHistory && (
            <div role="status" className="mb-4 rounded-xl border border-amber-400/20 bg-amber-400/[0.05] p-3 text-xs leading-6 text-amber-100/90">
              فروش افزونه ربات موقتاً متوقف است. این محدودیت دسترسی کاربران دارای اشتراک ربات را قطع نمی‌کند.
            </div>
          )}
          {/* بازگشت */}
          <div className="mb-7">
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-2 rounded-full border border-white/[0.08] bg-white/[0.035] px-3.5 py-2 text-xs text-gray-400 transition hover:border-[#d6ad60]/30 hover:bg-white/[0.07] hover:text-white"
            >
              <ArrowRight className="h-3.5 w-3.5" />
              بازگشت
            </Link>
          </div>

          {/* هدر اصلی و سئو */}
          <motion.section
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5 }}
            className="mx-auto mb-9 max-w-3xl text-center"
          >
            <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-[#d6ad60]/20 bg-[#d6ad60]/[0.07] px-3.5 py-1.5 text-[11px] font-medium text-[#e5c786]">
              <Sparkles className="h-3.5 w-3.5" />
              تجربه حرفه‌ای تحلیل بازار
            </div>

            <h1 className="text-2xl font-black leading-[1.7] tracking-tight text-white sm:text-3xl md:text-4xl">
              با دیدی دقیق‌تر،
              <span className="text-[#d6ad60]"> هوشمندتر معامله کنید</span>
            </h1>

            <p className="mx-auto mt-4 max-w-2xl text-sm leading-8 text-gray-400 sm:text-[15px]">
              تریدمون مجموعه‌ای از ابزارهای تحلیل تکنیکال، بررسی بازارهای
              مالی، سیگنال‌ها و ابزارهای هوشمند را در یک محیط یکپارچه
              در اختیار شما قرار می‌دهد. امکانات را تجربه کنید و متناسب
              با مدت استفاده‌تان اشتراک حرفه‌ای تهیه کنید.
            </p>

            <div className="mt-6 flex flex-wrap items-center justify-center gap-x-5 gap-y-3 text-[11px] text-gray-400">
              <span className="flex items-center gap-1.5">
                <ShieldCheck className="h-4 w-4 text-[#d6ad60]" />
                پرداخت امن
              </span>
              <span className="flex items-center gap-1.5">
                <Activity className="h-4 w-4 text-[#d6ad60]" />
                ابزارهای متنوع بازار
              </span>
              <span className="flex items-center gap-1.5">
                <Zap className="h-4 w-4 text-[#d6ad60]" />
                دسترسی یکپارچه
              </span>
            </div>
          </motion.section>

          {/* پیشنهاد سه روز رایگان */}
          <motion.section
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.08 }}
            className="relative mb-7 rounded-2xl border border-emerald-400/20 bg-[#0d1b2d] p-4 sm:p-5"
          >

            <div className="relative flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-start gap-3.5">
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-emerald-400/20 bg-emerald-400/10">
                  <Gift className="h-5 w-5 text-emerald-300" />
                </div>

                <div>
                  <div className="mb-1 flex flex-wrap items-center gap-2">
                    <h2 className="text-sm font-bold text-white sm:text-base">
                      ۳ روز رایگان برای شروع
                    </h2>
                    <span className="rounded-full border border-emerald-400/20 bg-emerald-400/10 px-2.5 py-0.5 text-[11px] font-bold text-emerald-300">
                      بدون پرداخت اولیه
                    </span>
                  </div>

                  <p className="max-w-xl text-xs leading-6 text-gray-400">
                    بعد از ثبت‌نام، سه روز فرصت دارید امکانات فعال
                    تریدمون را تجربه کنید و با فضای ابزارها و تحلیل‌ها
                    آشنا شوید.
                  </p>
                </div>
              </div>

              <Link
                href="/dashboard"
                className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl border border-emerald-400/20 bg-emerald-400/10 px-4 py-2.5 text-xs font-bold text-emerald-200 transition hover:bg-emerald-400/15"
              >
                شروع رایگان
                <ChevronLeft className="h-4 w-4" />
              </Link>
            </div>
          </motion.section>

          {/* امکانات */}
          <section className="mb-10">
            <div className="mb-5 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <p className="mb-1 text-[11px] font-bold tracking-wider text-[#d6ad60]">
                  امکانات تریدمون
                </p>
                <h2 className="text-lg font-extrabold text-white sm:text-xl">
                  ابزارهای موردنیاز بازار، در یک جا
                </h2>
              </div>

              <p className="text-[11px] text-gray-500">
                امکانات فعال در دوره آشنایی نیز قابل تجربه هستند.
              </p>
            </div>

            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
              {featureGroups.map((group, index) => {
                const Icon = group.icon;

                return (
                  <motion.div
                    key={group.title}
                    initial={{ opacity: 0, y: 16 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.12 + index * 0.07 }}
                    className="rounded-2xl border border-white/[0.07] bg-[#08121e]/90 p-4 transition duration-300 hover:border-[#d6ad60]/25 hover:bg-[#0b1926]"
                  >
                    <div className="mb-4 flex items-center gap-3">
                      <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#d6ad60]/15 bg-[#d6ad60]/[0.08]">
                        <Icon className="h-5 w-5 text-[#d6ad60]" />
                      </div>

                      <div>
                        <h3 className="text-sm font-bold text-white">
                          {group.title}
                        </h3>
                        <p className="mt-1 text-[11px] text-gray-500">
                          {group.description}
                        </p>
                      </div>
                    </div>

                    <div className="space-y-2.5 border-t border-white/[0.06] pt-4">
                      {group.features.map((feature) => (
                        <div
                          key={feature}
                          className="flex items-start gap-2 text-xs leading-5 text-gray-300"
                        >
                          <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                          <span>{feature}</span>
                        </div>
                      ))}
                    </div>
                  </motion.div>
                );
              })}
            </div>


          </section>

          {/* انتخاب اشتراک */}
          <motion.section
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.18 }}
            className="mb-8"
            id="subscription-plans"
          >
            <div className="mb-5 text-center">
              <p className="mb-1 text-[11px] font-bold tracking-wider text-[#d6ad60]">
                اشتراک حرفه‌ای
              </p>

              <h2 className="text-xl font-black text-white sm:text-2xl">
                مدت اشتراک خود را انتخاب کنید
              </h2>

              <p className="mt-2 text-xs leading-6 text-gray-500">
                یک اشتراک، دسترسی به مجموعه امکانات حرفه‌ای تریدمون
              </p>
            </div>

            <div className="rounded-2xl border border-[#d6ad60]/30 bg-[#0d1b2d] p-4 sm:p-6">
              <p className="mb-4 text-[11px] leading-6 text-gray-400">
                اگر اشتراک حرفه‌ای فعال دارید، ربات را به‌تنهایی انتخاب کنید؛ اگر ندارید، ربات را به یکی از پلن‌های حرفه‌ای در همان سفارش اضافه کنید.
              </p>
              <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex items-center gap-3">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/10">
                    <Zap className="h-5 w-5 text-[#d6ad60]" />
                  </div>

                  <div>
                    <h3 className="text-base font-extrabold text-[#e5c786]">
                      اشتراک حرفه‌ای تریدمون
                    </h3>
                    <p className="mt-1 text-[11px] text-gray-500">
                      دسترسی به امکانات حرفه‌ای در طول مدت اشتراک
                    </p>
                  </div>
                </div>

                <span className="flex w-fit items-center gap-1.5 rounded-full border border-[#d6ad60]/20 bg-[#d6ad60]/[0.08] px-3 py-1.5 text-[11px] font-bold text-[#e5c786]">
                  <Sparkles className="h-3 w-3" />
                  پلن اصلی و افزونه ربات
                </span>
              </div>

              {subscriptionStatusError && (
                <div className="mb-4 rounded-xl border border-amber-400/20 bg-amber-400/[0.05] p-3 text-xs text-amber-200">
                  وضعیت اشتراک دریافت نشد؛ برای جلوگیری از ثبت سفارش اشتباه، خرید موقتاً غیرفعال است. صفحه را تازه‌سازی کنید.
                </div>
              )}
              {subscriptionStatusLoading && (
                <p className="mb-4 text-[11px] text-gray-500">در حال بررسی وضعیت اشتراک حساب...</p>
              )}
              {plansLoading ? (
                <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                  {[1, 2, 3, 4].map((item) => (
                    <div
                      key={item}
                      className="h-32 animate-pulse rounded-xl border border-white/[0.06] bg-white/[0.035]"
                    />
                  ))}
                </div>
              ) : plansError ? (
                <div className="rounded-xl border border-red-400/15 bg-red-400/[0.04] p-5 text-center">
                  <AlertTriangle className="mx-auto mb-2 h-6 w-6 text-red-400" />
                  <p className="text-xs text-gray-300">
                    دریافت قیمت اشتراک‌ها با مشکل مواجه شد.
                  </p>
                  <Button
                    onClick={loadPlans}
                    variant="outline"
                    className="mt-3 h-9 border-white/10 text-xs text-gray-200 hover:bg-white/5"
                  >
                    <RefreshCw className="ml-2 h-3.5 w-3.5" />
                    تلاش مجدد
                  </Button>
                </div>
              ) : plans.length === 0 ? (
                <div className="rounded-xl border border-white/[0.07] bg-black/20 p-5 text-center">
                  <Info className="mx-auto mb-2 h-6 w-6 text-gray-500" />
                  <p className="text-xs text-gray-400">
                    در حال حاضر گزینه‌ای برای خرید اشتراک موجود نیست.
                  </p>
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  {plans.filter((plan) => !plan.isAddon).map((plan) => {
                    const isSelected = selectedPlan === plan.id;
                    const hasDiscount =
                      Number(plan.discount) > 0;
                    const hasOldPrice =
                      Number(plan.oldPrice) > Number(plan.price);
                    const isBotAddon = Boolean(plan.isAddon);
                    const isTemporarilyDisabled = isPlanTemporarilyDisabled(plan.id);
                    const isBotLocked = isBotAddon && (botSubscriptionActive || botSubscriptionReserved || (!botSalesEnabled && !botCustomerHistory));
                    const isDisabled = isBotLocked || isTemporarilyDisabled;

                    return (
                      <button
                        key={plan.id}
                        type="button"
                        aria-pressed={isSelected}
                        disabled={isDisabled}
                        onClick={() => setSelectedPlan(plan.id)}
                        className={`relative flex min-h-[142px] flex-col items-center rounded-xl p-3 text-center transition-all duration-200 sm:items-stretch sm:p-4 sm:text-right ${
                          isTemporarilyDisabled
                            ? "cursor-not-allowed border border-red-500/50 bg-[#0d1724]/70 opacity-85"
                            : isSelected
                              ? "border border-[#d6ad60] bg-[#d6ad60]/[0.09] ring-1 ring-[#d6ad60]/20"
                            : isBotAddon
                              ? "border border-[#d6ad60]/30 bg-[#d6ad60]/[0.045] hover:border-[#d6ad60]/60 hover:bg-[#d6ad60]/[0.08]"
                              : "border border-white/[0.07] bg-black/20 hover:border-[#d6ad60]/30 hover:bg-white/[0.035]"
                        }`}
                      >
                        {isBotAddon && (
                          <span className="mb-2 flex w-fit items-center justify-center gap-1 rounded-full border border-emerald-400/20 bg-emerald-400/10 px-2 py-1 text-[10px] font-extrabold text-emerald-300">
                            {!botSalesEnabled && !botCustomerHistory ? "جذب جدید متوقف است" : botSubscriptionActive ? "فعال" : botSubscriptionReserved ? "رزرو شده" : Number(plan.price) === 0 ? "۱۰۰٪ تخفیف · رایگان" : getDiscountPercent(plan) > 0 ? getDiscountPercent(plan) + "٪ تخفیف" : "۳۰ روز"}
                          </span>
                        )}
                        {isTemporarilyDisabled && (
                          <span className="absolute -top-2.5 right-3 flex items-center gap-1 rounded-full border border-red-500/40 bg-red-500/20 px-2.5 py-0.5 text-[10px] font-extrabold text-red-300">
                            غیرفعال موقت
                          </span>
                        )}
                        {!isTemporarilyDisabled && plan.popular && (
                          <span className="absolute -top-2.5 right-3 flex items-center gap-1 rounded-full bg-[#d6ad60] px-2.5 py-1 text-[10px] font-extrabold text-[#07111f] shadow-lg">
                            <Sparkles className="h-2.5 w-2.5" />
                            پرفروش
                          </span>
                        )}

                        <div className="mb-3 flex w-full items-center justify-center gap-1 sm:justify-between">
                          <span className="flex min-w-0 items-center gap-2">
                            {isBotAddon && <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-[#d6ad60]/25 bg-[#d6ad60]/[0.09] text-[#e5c786]"><Bot className="h-4 w-4" /></span>}
                            <span className={`text-xs font-bold sm:text-sm ${isSelected || isBotAddon ? "text-[#e5c786]" : "text-white"}`}>{plan.title}</span>
                          </span>

                          {isSelected && (
                            <span className="flex h-4 w-4 items-center justify-center rounded-full bg-[#d6ad60]">
                              <Check className="h-2.5 w-2.5 text-[#07111f]" />
                            </span>
                          )}
                        </div>

                        {isBotAddon && (
                          <p className="mb-3 text-[11px] leading-5 text-slate-400">دسترسی به بررسی فرصت‌های نوبیتکس، مدیریت سرمایه، کنترل ریسک و گزارش عملکرد معاملات.</p>
                        )}
                        <div className="mt-auto">
                          <div className="flex flex-wrap items-baseline justify-center gap-1 sm:justify-start">
                            <span dir="ltr" className="text-base font-black tabular-nums text-white sm:text-lg">
                              {isBotAddon && Number(plan.price) === 0 ? "رایگان" : formatPrice(plan.price)}
                            </span>
                            <span className="text-[10px] text-gray-500">
                              {isBotAddon && Number(plan.price) === 0 ? "برای ۳۰ روز" : "تومان"}
                            </span>
                          </div>

                          {hasOldPrice && (
                            <p className="mt-1 text-[11px] text-gray-500 line-through">
                              {formatPrice(plan.oldPrice)} تومان
                            </p>
                          )}

                          {hasDiscount && !isBotAddon && (
                            <span className="mt-2 inline-flex rounded-md border border-emerald-400/15 bg-emerald-400/[0.07] px-2 py-1 text-[10px] font-bold text-emerald-300">
                              {formatPrice(plan.discount)}٪ تخفیف
                            </span>
                          )}
                          {isBotAddon && (
                            <p className="mt-2 text-[10px] leading-5 text-emerald-200">
                              {botSubscriptionActive
                                ? botSubscriptionEnd ? "فعال تا " + new Date(botSubscriptionEnd).toLocaleDateString("fa-IR") : "دسترسی نامحدود مدیر"
                                : botSubscriptionReserved
                                  ? "رزرو شده از " + (botSubscriptionStart ? new Date(botSubscriptionStart).toLocaleDateString("fa-IR") : "تاریخ ثبت‌شده") + (botSubscriptionEnd ? " تا " + new Date(botSubscriptionEnd).toLocaleDateString("fa-IR") : "")
                                  : "نیازمند اشتراک حرفه‌ای فعال"}
                            </p>
                          )}
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}

              {botAddonPlan && !plansLoading && !plansError && (
                <div className={`mt-6 rounded-2xl border p-4 sm:p-5 ${botPlanTemporarilyDisabled ? "border-red-500/50 bg-[#0d1724]/70 opacity-85" : "border-[#d6ad60]/30 bg-[#08121e]"}`}>
                <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] pb-3">
                  <div className="flex items-center gap-3">
                    <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border ${botPlanTemporarilyDisabled ? "border-red-500/40 bg-red-500/10 text-red-300" : "border-[#d6ad60]/25 bg-[#d6ad60]/10 text-[#d6ad60]"}`}>
                      <Bot className="h-5 w-5" />
                    </div>
                    <div>
                      <h3 className={`text-sm font-extrabold sm:text-base ${botPlanTemporarilyDisabled ? "text-red-200" : "text-[#e5c786]"}`}>ربات معامله‌گر تریدمون (افزونه مجزا)</h3>
                      <p className="mt-0.5 text-[11px] text-gray-400">پایش فرصت‌های نوبیتکس، مدیریت ریسک و کنترل هوشمند موقعیت‌ها · <span dir="ltr" className="tabular-nums">30</span> روز</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {botPlanTemporarilyDisabled && (
                      <span className="rounded-full border border-red-500/40 bg-red-500/20 px-2.5 py-1 text-[10px] font-extrabold text-red-300">غیرفعال موقت</span>
                    )}
                    <span dir="ltr" className="text-sm font-black tabular-nums text-white sm:text-base">{formatPriceLabel(botAddonPlan.price)}</span>
                  </div>
                </div>
                <label className={`flex items-start gap-3 rounded-xl border p-3.5 transition ${botPlanTemporarilyDisabled ? "cursor-not-allowed border-red-500/30 bg-red-500/[0.04]" : "cursor-pointer border-[#d6ad60]/20 bg-[#d6ad60]/[0.04] hover:border-[#d6ad60]/40"}`}>
                  <input
                    type="checkbox"
                    checked={includeBotAddon}
                    onChange={(event) => setIncludeBotAddon(event.target.checked)}
                    disabled={botPlanTemporarilyDisabled || (!botSalesEnabled && !botCustomerHistory) || subscriptionStatusLoading || subscriptionStatusError || botSubscriptionReserved}
                    className="mt-1 h-4 w-4 accent-emerald-400"
                  />
                  <span className="min-w-0 flex-1">
                    <span className="flex flex-wrap items-center gap-2 text-xs font-bold text-white">
                      افزودن دسترسی ربات · ۳۰ روز
                      <span className="rounded-full bg-emerald-400/10 px-2 py-1 text-[10px] font-extrabold text-emerald-300">
                        {!botSalesEnabled && !botCustomerHistory ? "جذب جدید متوقف است" : Number(botAddonPlan.price) === 0 ? "رایگان · ۱۰۰٪ تخفیف" : getDiscountPercent(botAddonPlan) > 0 ? getDiscountPercent(botAddonPlan) + "٪ تخفیف" : "۳۰ روز"}
                      </span>
                    </span>
                    <span className="mt-1 block text-[11px] leading-6 text-gray-400">
                      {(!botSalesEnabled && !botCustomerHistory)
                        ? "خرید ربات برای کاربران جدید موقتاً متوقف شده است؛ کاربران دارای سابقه می‌توانند تمدید کنند."
                        : botSubscriptionReserved
                        ? "تمدید ربات قبلاً ثبت شده است و در تاریخ شروع رزروشده فعال می‌شود؛ امکان افزودن دوباره آن به سفارش وجود ندارد."
                        : Number(botAddonPlan.price) === 0
                          ? "دسترسی ربات برای ۳۰ روز فعال می‌شود؛ مستقل از مدت اشتراک حرفه‌ای."
                          : "هزینه دسترسی ربات فقط برای ۳۰ روز محاسبه می‌شود."}
                      {!botSubscriptionReserved && Number(botAddonPlan.oldPrice) > Number(botAddonPlan.price) && " قیمت قبلی " + formatPrice(botAddonPlan.oldPrice) + " تومان بود."}
                      {!botSubscriptionReserved && " برای خرید این گزینه باید یکی از پلن‌های حرفه‌ای را هم انتخاب کنید."}
                    </span>
                    {botSubscriptionActive && botSubscriptionEnd && (
                      <span className="mt-1 block text-[11px] text-amber-200">
                        دسترسی فعلی ربات تا {new Date(botSubscriptionEnd).toLocaleDateString("fa-IR")} فعال است؛ حتی اگر اشتراک حرفه‌ای زودتر تمام شود، ربات تا پایان این ۳۰ روز کار می‌کند. برای تمدید بعدی، اشتراک حرفه‌ای فعال لازم است.
                      </span>
                    )}
                  </span>
                </label>
                <div className="mt-3 grid grid-cols-1 gap-2 border-t border-white/[0.06] pt-3 text-[11px] text-gray-300 sm:grid-cols-2">
                  <div className="flex items-center gap-1.5"><Check className="h-3.5 w-3.5 shrink-0 text-[#d6ad60]" /><span>پایش فرصت‌های معاملاتی نوبیتکس</span></div>
                  <div className="flex items-center gap-1.5"><Check className="h-3.5 w-3.5 shrink-0 text-[#d6ad60]" /><span>محاسبه هوشمند حجم و مارجین</span></div>
                  <div className="flex items-center gap-1.5"><Check className="h-3.5 w-3.5 shrink-0 text-[#d6ad60]" /><span>کنترل ریسک و حد ضرر خودکار</span></div>
                  <div className="flex items-center gap-1.5"><Check className="h-3.5 w-3.5 shrink-0 text-[#d6ad60]" /><span>گزارش لحظه‌ای عملکرد موقعیت‌ها</span></div>
                </div>
                </div>
              )}

              {selectedPlanData && !plansLoading && !plansError && (
                <div className="mt-4 flex flex-col gap-3 rounded-xl border border-white/[0.06] bg-black/20 p-3.5 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex items-center gap-2 text-xs text-gray-400">
                    <Clock className="h-4 w-4 text-[#d6ad60]" />
                    مدت این اشتراک:
                    <span className="font-bold text-white">
                      {numberFormat.format(selectedPlanData.days)} روز
                    </span>
                  </div>

                  <div className="flex items-center justify-between gap-2 sm:justify-end">
                    <span className="text-[11px] text-gray-500">
                      مبلغ قابل پرداخت
                    </span>
                    <span className="text-sm font-extrabold text-[#e5c786]">
                      {formatPriceLabel(checkoutTotalPrice)}
                    </span>
                  </div>
                  {isBundledSelection && (
                    <p className="text-[11px] text-emerald-200">دسترسی ربات برای ۳۰ روز به این سفارش افزوده می‌شود؛ مستقل از مدت اشتراک حرفه‌ای.</p>
                  )}
                </div>
              )}
            </div>
          </motion.section>

          {/* پرداخت */}
          <motion.section
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.22 }}
            className="overflow-hidden rounded-2xl border border-white/[0.08] bg-[#08121e] shadow-xl shadow-black/20"
            id="payment"
          >
            <div className="border-b border-white/[0.06] px-4 py-4 sm:px-6">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#d6ad60]/10">
                  <ShieldCheck className="h-5 w-5 text-[#d6ad60]" />
                </div>

                <div>
                  <h2 className="text-sm font-bold text-white">
                    تکمیل خرید اشتراک
                  </h2>
                  <p className="mt-1 text-[11px] text-gray-500">
                    روش پرداخت موردنظر خود را انتخاب کنید.
                  </p>
                </div>
              </div>
            </div>

            <div className="p-4 sm:p-6">
              {success ? (
                <div className="flex flex-col items-center gap-4 py-7">
                  <div className="flex h-16 w-16 items-center justify-center rounded-full border border-emerald-400/20 bg-emerald-400/10">
                    <CheckCircle2 className="h-8 w-8 text-emerald-400" />
                  </div>

                  <div className="max-w-md text-center">
                    <h3 className="text-base font-extrabold text-white">
                      {freeActivated ? (selectedPlanData?.isAddon ? "اشتراک رایگان ربات فعال شد" : "اشتراک شما فعال شد") : "درخواست شما با موفقیت ثبت شد"}
                    </h3>

                    <p className="mt-2 text-xs leading-7 text-gray-400">
                      {freeActivated
                        ? (selectedPlanData?.isAddon ? "دسترسی یک‌ماهه ربات برای حساب شما فعال شد. می‌توانید وارد مرکز ربات شوید." : "اشتراک انتخاب‌شده برای حساب شما فعال شد.")
                        : isBundledSelection
                          ? "درخواست پرداخت برای پلن حرفه‌ای و اشتراک ربات ثبت شد؛ پس از تأیید، هر دو دسترسی فعال می‌شوند."
                          : selectedPlanData?.isAddon
                            ? "درخواست اشتراک ربات ثبت شد؛ پس از تأیید پرداخت، دسترسی فعال می‌شود."
                            : "درخواست شما برای بررسی ثبت شده است. پس از تأیید، اشتراک فعال می‌شود و از طریق داشبورد و پیامک مطلع خواهید شد."}
                    </p>
                  </div>

                  {!freeActivated && <div className="w-full max-w-md rounded-xl border border-[#d6ad60]/15 bg-[#d6ad60]/[0.05] p-3 text-center">
                    <p className="flex items-center justify-center gap-2 text-[11px] text-gray-400">
                      <Clock className="h-3.5 w-3.5 text-[#d6ad60]" />
                      زمان بررسی درخواست معمولاً کمتر از ۲۴ ساعت است.
                    </p>
                  </div>}

                  <div className="mt-2 flex w-full max-w-md flex-col gap-2 sm:flex-row">
                    <Link href={freeActivatedBot ? "/trading-bot" : "/dashboard"} className="flex-1">
                      <Button className="h-11 w-full gap-2 bg-[#d6ad60] text-sm font-bold text-[#07111f] hover:opacity-90">
                        <LayoutDashboard className="h-4 w-4" />
                        {freeActivatedBot ? "ورود به مرکز ربات" : "رفتن به داشبورد"}
                      </Button>
                    </Link>

                    <Link href="/" className="flex-1">
                      <Button
                        variant="outline"
                        className="h-11 w-full border-white/10 text-sm text-gray-300 hover:bg-white/5"
                      >
                        بازگشت به خانه
                      </Button>
                    </Link>
                  </div>
                </div>
              ) : !token ? (
                <div className="mx-auto max-w-lg rounded-xl border border-white/[0.07] bg-black/20 p-5 text-center sm:p-7">
                  <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-[#d6ad60]/10">
                    <LockKeyhole className="h-5 w-5 text-[#d6ad60]" />
                  </div>

                  <h3 className="text-sm font-bold text-white">
                    یک قدم تا شروع تجربه تریدمون
                  </h3>

                  <p className="mx-auto mt-2 max-w-sm text-xs leading-6 text-gray-400">
                    برای خرید اشتراک یا شروع دوره سه‌روزه رایگان،
                    ابتدا وارد حساب کاربری شوید یا ثبت‌نام کنید.
                  </p>

                  <div className="mt-5 flex flex-col justify-center gap-2 sm:flex-row">
                    <Link href="/login">
                      <Button className="h-11 w-full bg-[#d6ad60] px-7 text-sm font-bold text-[#07111f] hover:opacity-90 sm:w-auto">
                        ثبت‌نام و شروع رایگان
                      </Button>
                    </Link>

                    <Link href="/login">
                      <Button
                        variant="outline"
                        className="h-11 w-full border-white/10 px-7 text-sm text-gray-300 hover:bg-white/5 sm:w-auto"
                      >
                        ورود به حساب
                      </Button>
                    </Link>
                  </div>
                </div>
              ) : (
                <>
                  <div className="mb-4">
                    <h3 className="mb-1 text-xs font-bold text-gray-200">
                      {checkoutTotalPrice === 0 ? "فعال‌سازی بدون پرداخت" : "روش پرداخت را انتخاب کنید"}
                    </h3>
                    <p className="text-[11px] text-gray-500">
                      {checkoutTotalPrice === 0 ? "برای این گزینه مبلغی دریافت نمی‌شود و به درگاه پرداخت منتقل نخواهید شد." : "پس از انتخاب روش پرداخت، جزئیات سفارش را تأیید کنید."}
                    </p>
                  </div>

                  {checkoutTotalPrice > 0 && <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <button
                      type="button"
                      aria-pressed={paymentMethod === "zibal"}
                      disabled={gatewayTemporarilyDisabled}
                      onClick={() => setPaymentMethod("zibal")}
                      className={`relative flex min-h-[112px] items-start gap-3 rounded-xl border px-4 pb-3 pt-10 text-right transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60] ${
                        gatewayTemporarilyDisabled
                          ? "cursor-not-allowed border-red-500/40 bg-[#0d1724]/70 opacity-65"
                          : paymentMethod === "zibal"
                            ? "border-[#d6ad60]/70 bg-[#d6ad60]/[0.07] ring-1 ring-[#d6ad60]/20"
                            : "border-white/[0.07] bg-black/20 hover:border-white/15"
                      }`}
                    >
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#d6ad60]/10">
                        <Wallet className="h-5 w-5 text-[#d6ad60]" />
                      </div>

                      {gatewayTemporarilyDisabled ? (
                        <span className="absolute left-3 top-3 rounded-full border border-red-500/40 bg-red-500/20 px-2 py-1 text-[10px] font-bold text-red-300">غیرفعال</span>
                      ) : (
                        <span className="absolute left-3 top-3 rounded-full border border-emerald-400/20 bg-emerald-400/10 px-2 py-1 text-[10px] font-bold text-emerald-300">فعال‌سازی آنی</span>
                      )}
                      <div className="min-w-0 flex-1">
                        <p className="text-xs font-bold text-white">
                          پرداخت آنلاین
                        </p>
                        <p className="mt-1 text-[11px] text-gray-500">
                          از طریق درگاه زیبال
                        </p>
                      </div>

                      <span aria-hidden="true" className={`absolute right-3 top-3 flex h-5 w-5 items-center justify-center rounded-full border transition ${paymentMethod === "zibal" ? "border-[#d6ad60] bg-[#d6ad60] text-[#111720]" : "border-white/20 bg-black/20 text-transparent"}`}><Check className="h-3.5 w-3.5" /></span>
                    </button>

                    <button
                      type="button"
                      aria-pressed={paymentMethod === "card"}
                      disabled={cardToCardTemporarilyDisabled}
                      onClick={() => setPaymentMethod("card")}
                      className={`relative flex min-h-[112px] items-start gap-3 rounded-xl border px-4 pb-3 pt-10 text-right transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60] ${
                        cardToCardTemporarilyDisabled
                          ? "cursor-not-allowed border-red-500/40 bg-[#0d1724]/70 opacity-65"
                          : paymentMethod === "card"
                            ? "border-[#d6ad60]/70 bg-[#d6ad60]/[0.07] ring-1 ring-[#d6ad60]/20"
                            : "border-white/[0.07] bg-black/20 hover:border-white/15"
                      }`}
                    >
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#d6ad60]/10">
                        <CreditCard className="h-5 w-5 text-[#d6ad60]" />
                      </div>

                      {cardToCardTemporarilyDisabled ? (
                        <span className="absolute left-3 top-3 rounded-full border border-red-500/40 bg-red-500/20 px-2 py-1 text-[10px] font-bold text-red-300">غیرفعال</span>
                      ) : (
                        <span className="absolute left-3 top-3 rounded-full border border-amber-400/20 bg-amber-400/10 px-2 py-1 text-[10px] font-bold text-amber-200">فعال‌سازی تا ۲۴ ساعت</span>
                      )}
                      <div className="min-w-0 flex-1">
                        <p className="text-xs font-bold text-white">
                          کارت‌به‌کارت
                        </p>
                        <p className="mt-1 text-[11px] text-gray-500">
                          بررسی و فعال‌سازی حداکثر تا ۲۴ ساعت
                        </p>
                      </div>

                      <span aria-hidden="true" className={`absolute right-3 top-3 flex h-5 w-5 items-center justify-center rounded-full border transition ${paymentMethod === "card" ? "border-[#d6ad60] bg-[#d6ad60] text-[#111720]" : "border-white/20 bg-black/20 text-transparent"}`}><Check className="h-3.5 w-3.5" /></span>
                    </button>
                  </div>}

                  <div className="mt-5 rounded-xl border border-white/[0.06] bg-black/20 p-4">
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <span className="text-xs text-gray-400">
                        خلاصه سفارش
                      </span>
                      <span className="rounded-full bg-[#d6ad60]/10 px-2.5 py-1 text-[10px] font-bold text-[#d6ad60]">
                        {isBundledSelection ? "اشتراک حرفه‌ای + ربات" : selectedPlanData?.isAddon ? "اشتراک ربات معامله‌گر" : "اشتراک حرفه‌ای"}
                      </span>
                    </div>

                    <div className="space-y-2 text-xs">
                      {isBundledSelection ? (
                        <>
                          <div className="flex items-center justify-between gap-3">
                            <span className="text-gray-400">{selectedPlanData?.title || "اشتراک حرفه‌ای"}</span>
                            <span className="font-bold text-white">{formatPriceLabel(selectedPlanData?.price)}</span>
                          </div>
                          <div className="flex items-center justify-between gap-3">
                            <span className="text-gray-400">دسترسی ربات · ۳۰ روز</span>
                            <span className="font-bold text-white">{formatPriceLabel(bundledBotPrice)}</span>
                          </div>
                        </>
                      ) : (
                        <div className="flex items-center justify-between gap-3">
                          <span className="text-gray-400">{selectedPlanData?.title || "مدت اشتراک"}</span>
                          <span className="font-bold text-white">{selectedPlanData ? formatPriceLabel(checkoutTotalPrice) : "—"}</span>
                        </div>
                      )}
                    </div>

                    <div className="my-3 border-t border-dashed border-white/[0.08]" />

                    <div className="flex items-center justify-between gap-3">
                      <span className="text-xs font-bold text-gray-300">مبلغ نهایی</span>
                      <span className="text-lg font-black text-[#e5c786]">{selectedPlanData ? formatPriceLabel(checkoutTotalPrice) : "—"}</span>
                    </div>
                  </div>

                  {(selectedCheckoutTemporarilyDisabled || (!isFreeSelected && (bothPaymentMethodsDisabled || selectedPaymentMethodDisabled))) && (
                    <div role="alert" className="mt-4 rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs leading-6 text-red-200">
                      {selectedCheckoutTemporarilyDisabled
                        ? "اشتراک انتخاب‌شده موقتاً غیرفعال است و در حال حاضر امکان خرید آن وجود ندارد."
                        : bothPaymentMethodsDisabled
                          ? "هر دو روش پرداخت موقتاً غیرفعال هستند. لطفاً کمی بعد دوباره تلاش کنید."
                          : "روش پرداخت انتخاب‌شده موقتاً غیرفعال است. لطفاً روش پرداخت دیگری انتخاب کنید."}
                    </div>
                  )}

                  <Button
                    onClick={openConfirm}
                    disabled={
                      loading ||
                      plansLoading ||
                      plansError ||
                      subscriptionStatusLoading ||
                      subscriptionStatusError ||
                      !selectedPlanData ||
                      selectedCheckoutTemporarilyDisabled ||
                      (!isFreeSelected && (bothPaymentMethodsDisabled || selectedPaymentMethodDisabled))
                    }
                    className="mt-4 h-12 w-full bg-[#d6ad60] text-sm font-extrabold text-[#07111f]  transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {loading
                      ? "در حال پردازش..."
                      : checkoutTotalPrice === 0 ? "فعال‌سازی رایگان اشتراک" : `ادامه و تأیید خرید ${selectedPlanData?.title || ""}`}
                    <ChevronLeft className="mr-2 h-4 w-4" />
                  </Button>

                  <p className="mt-3 flex items-center justify-center gap-1.5 text-center text-[11px] text-gray-500">
                    <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                    {checkoutTotalPrice === 0 ? "فعال‌سازی بدون پرداخت و بدون ورود به درگاه انجام می‌شود." : "اطلاعات پرداخت شما از طریق مسیر امن پرداخت پردازش می‌شود."}
                  </p>
                </>
              )}
            </div>
          </motion.section>

          {/* توضیح تکمیلی */}
          <section className="mt-8 rounded-xl border border-white/[0.05] bg-white/[0.02] p-4 sm:p-5">
            <div className="flex items-start gap-3">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#d6ad60]" />
              <div>
                <h2 className="text-xs font-bold text-gray-300">
                  درباره اشتراک تریدمون
                </h2>
                <p className="mt-1 text-[11px] leading-7 text-gray-500">
                  تریدمون ابزارهایی برای تحلیل تکنیکال بازار رمزارزها،
                  فارکس و بورس تهران، بررسی سیگنال‌ها، مشاهده عمق بازار
                  و استفاده از ابزارهای هوشمند ارائه می‌کند. اطلاعات و
                  تحلیل‌های این پلتفرم جنبه کمکی و تحلیلی دارند و به‌تنهایی
                  تضمین‌کننده نتیجه معاملات نیستند.
                </p>
              </div>
            </div>
          </section>
        </div>
      </main>

      <PublicFooter />

      {/* دیالوگ تأیید خرید */}
      <Dialog open={isConfirmOpen} onOpenChange={setIsConfirmOpen}>
        <DialogContent className="max-h-[90vh] max-w-md overflow-y-auto border-white/10 bg-[#08121e] text-white">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-[#e5c786]">
              <ShieldCheck className="h-5 w-5" />
              تأیید نهایی خرید
            </DialogTitle>
          </DialogHeader>

          {selectedPlanData && (
            <div className="space-y-4 py-2">
              <div className="rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/[0.06] p-4 text-center">
                <p className="text-[11px] text-gray-400">
                  اشتراک انتخاب‌شده
                </p>

                <p className="mt-1 text-lg font-extrabold text-white">
                  {isBundledSelection ? selectedPlanData.title + " + ربات معامله‌گر" : selectedPlanData.title}
                </p>

                <p className="mt-2 text-2xl font-black text-[#e5c786]">
                  {formatPriceLabel(checkoutTotalPrice)}
                </p>
              </div>

              {checkoutTotalPrice > 0 && paymentMethod === "zibal" && (
                <div className="space-y-2">
                  <div className="rounded-lg border border-amber-400/15 bg-amber-400/[0.05] p-3 text-[11px] leading-6 text-amber-200">
                    <div className="flex items-start gap-2">
                      <AlertTriangle className="mt-1 h-3.5 w-3.5 shrink-0" />
                      <span>
                        برای بازشدن صحیح درگاه پرداخت، لطفاً وی‌پی‌ان خود
                        را خاموش کنید.
                      </span>
                    </div>
                  </div>

                  <div className="rounded-lg border border-blue-400/15 bg-blue-400/[0.05] p-3 text-[11px] leading-6 text-blue-200">
                    <div className="flex items-start gap-2">
                      <Info className="mt-1 h-3.5 w-3.5 shrink-0" />
                      <span>
                        پس از تکمیل پرداخت، به‌طور خودکار به سایت
                        بازمی‌گردید.
                      </span>
                    </div>
                  </div>

                  <div className="rounded-lg border border-orange-400/15 bg-orange-400/[0.05] p-3 text-[11px] leading-6 text-orange-200">
                    <div className="flex items-start gap-2">
                      <Clock className="mt-1 h-3.5 w-3.5 shrink-0" />
                      <span>
                        در صورت پرداخت ناموفق، مبلغ معمولاً تا ۷۲ ساعت
                        توسط بانک عودت داده می‌شود. در صورت بروز مشکل،
                        تیکت پشتیبانی ثبت کنید.
                      </span>
                    </div>
                  </div>
                </div>
              )}

              {isCardPayment && (
                <div className="space-y-3">
                  <div className="rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/[0.05] p-4">
                    <p className="mb-2 text-center text-[11px] text-gray-400">
                      اطلاعات کارت مقصد
                    </p>

                    <p
                      dir="ltr"
                      className="text-center font-mono text-base font-bold tracking-wider text-white"
                    >
                      {CARD_NUMBER}
                    </p>


                    <div className="mt-3 flex justify-center">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={copyCard}
                        className="h-8 gap-1.5 rounded-full border-white/10 px-4 text-[11px] text-[#e5c786] hover:bg-[#d6ad60]/10"
                      >
                        {copied ? (
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                        ) : (
                          <Copy className="h-3.5 w-3.5" />
                        )}
                        {copied ? "کپی شد" : "کپی شماره کارت"}
                      </Button>
                    </div>
                  </div>

                  <div>
                    <label className="mb-1.5 block text-[11px] text-gray-400">
                      زمان واریز <span className="text-red-400">*</span>
                    </label>

                    <Input
                      placeholder="1404/10/25 - 16:42"
                      value={paymentTime}
                      onChange={(e) => setPaymentTime(e.target.value)}
                      className="h-10 border-white/[0.08] bg-black/30 text-center text-sm text-white placeholder:text-gray-600"
                      dir="ltr"
                    />
                  </div>

                  <div>
                    <label className="mb-1.5 block text-[11px] text-gray-400">
                      کد پیگیری (اختیاری)
                    </label>

                    <Input
                      placeholder="کد پیگیری تراکنش"
                      value={note}
                      onChange={(e) => setNote(e.target.value)}
                      className="h-10 border-white/[0.08] bg-black/30 text-center text-sm text-white placeholder:text-gray-600"
                    />
                  </div>

                  <p className="rounded-lg border border-blue-400/10 bg-blue-400/[0.04] p-3 text-[11px] leading-6 text-gray-400">
                    پس از ثبت درخواست، اطلاعات واریز توسط پشتیبانی بررسی
                    می‌شود و پس از تأیید، اشتراک شما فعال خواهد شد.
                  </p>
                </div>
              )}

              <div className="flex gap-2 pt-1">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setIsConfirmOpen(false)}
                  className="h-11 flex-1 border-white/10 text-xs text-gray-300 hover:bg-white/5"
                >
                  بازگشت
                </Button>

                <Button
                  type="button"
                  onClick={executePayment}
                  disabled={
                    loading ||
                    (paymentMethod === "card" && !paymentTime.trim())
                  }
                  className="h-11 flex-1 bg-[#d6ad60] text-xs font-extrabold text-[#07111f] hover:opacity-90 disabled:opacity-50"
                >
                  {loading
                    ? "در حال پردازش..."
                    : paymentMethod === "zibal"
                      ? "تأیید و پرداخت"
                      : "تأیید و ثبت درخواست"}
                </Button>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>

      {/* دیالوگ خطا */}
      <Dialog open={isErrorOpen} onOpenChange={setIsErrorOpen}>
        <DialogContent className="max-w-md border-white/10 bg-[#08121e] text-white">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-red-400">
              <XCircle className="h-5 w-5" />
              خطا در انجام درخواست
            </DialogTitle>
          </DialogHeader>

          <div className="space-y-4 py-2">
            <p className="text-sm leading-7 text-gray-300">
              {errorMessage}
            </p>

            <div className="rounded-lg border border-blue-400/15 bg-blue-400/[0.05] p-3 text-[11px] leading-6 text-blue-200">
              اگر مشکل ادامه داشت، می‌توانید از طریق تیکت پشتیبانی
              با ما در ارتباط باشید.
            </div>

            <div className="flex gap-2">
              <Link href="/dashboard/tickets" className="flex-1">
                <Button className="h-10 w-full bg-[#d6ad60] text-xs font-bold text-[#07111f]">
                  ثبت تیکت پشتیبانی
                </Button>
              </Link>

              <Button
                variant="outline"
                onClick={() => setIsErrorOpen(false)}
                className="h-10 flex-1 border-white/10 text-xs text-gray-300 hover:bg-white/5"
              >
                بستن
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
