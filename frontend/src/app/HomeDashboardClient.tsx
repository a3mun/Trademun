
"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { getToken, getUser } from "@/lib/auth";
import { blockAccessFor, clearAccessBlock } from "@/lib/api";
import {
  Brain,
  MessageSquare,
  Landmark,
  Search,
  CheckCircle2,
  Wallet,
  Calculator,
  Calendar,
  BarChart3,
} from "lucide-react";

import { TradingPsychologyBanner } from "@/components/signal/TradingPsychologyBanner";
import { Header } from "@/components/layout/Header";
import { Marquee } from "@/components/layout/Marquee";
import { Sidebar } from "@/components/layout/Sidebar";
import { Footer } from "@/components/layout/Footer";
import { SymbolSelector } from "@/components/signal/SymbolSelector";
import { FearGreed } from "@/components/signal/FearGreed";
import { OrderBookPanel } from "@/components/signal/OrderBookPanel";
import { WatchlistCard } from "@/components/signal/WatchlistCard";
import { SupportResistance } from "@/components/signal/SupportResistance";

import { useSignalData } from "@/hooks/useSignalData";
import { useDataLoop } from "@/lib/hooks/useDataLoop";
import { useAppStore } from "@/store/useAppStore";
import { sourceSupportsPair } from "@/lib/sources";
import { StickyMiniHeader } from "@/components/layout/StickyMiniHeader";
import { CollapsibleSection } from "@/components/ui/collapsible-section";
import { GuestSignalPreview, GuestTimeframePreview, LockedFeaturePrompt } from "@/components/public/GuestPreviews";

// نمایش هنگام دریافت فایل هر بخش
const SectionChunkLoading = () => (
  <div className="p-5 text-center text-xs text-slate-400">
    در حال بارگذاری بخش...
  </div>
);

// کامپوننت‌های دارای داده تحلیلی فقط پس از احراز دسترسی دانلود می‌شوند.
const SignalCard = dynamic(
  () => import("@/components/signal/SignalCard").then((mod) => mod.SignalCard),
  { loading: SectionChunkLoading }
);

const TFTable = dynamic(
  () => import("@/components/signal/TFTable").then((mod) => mod.TFTable),
  { loading: SectionChunkLoading }
);

// بارگذاری تنبل کامپوننت‌های داخل منوهای کشویی

const AIAnalysis = dynamic(
  () =>
    import("@/components/signal/AIAnalysis").then(
      (mod) => mod.AIAnalysis
    ),
  { loading: SectionChunkLoading }
);

const DeepAnalysis = dynamic(
  () =>
    import("@/components/signal/DeepAnalysis").then(
      (mod) => mod.DeepAnalysis
    ),
  { loading: SectionChunkLoading }
);

const FundamentalAnalysisPlaceholder = dynamic(
  () =>
    import("@/components/signal/FundamentalAnalysisPlaceholder").then(
      (mod) => mod.FundamentalAnalysisPlaceholder
    ),
  { loading: SectionChunkLoading }
);

const Scanner = dynamic(
  () =>
    import("@/components/scan/Scanner").then(
      (mod) => mod.Scanner
    ),
  { loading: SectionChunkLoading }
);

const Checklist = dynamic(
  () =>
    import("@/components/signal/Checklist").then(
      (mod) => mod.Checklist
    ),
  { loading: SectionChunkLoading }
);

const PriceComparison = dynamic(
  () =>
    import("@/components/signal/PriceComparison").then(
      (mod) => mod.PriceComparison
    ),
  { loading: SectionChunkLoading }
);

const PositionSizeCalculator = dynamic(
  () =>
    import("@/components/signal/PositionSizeCalculatorPlaceholder").then(
      (mod) => mod.PositionSizeCalculatorPlaceholder
    ),
  { loading: SectionChunkLoading }
);

const EconomicCalendarPlaceholder = dynamic(
  () =>
    import("@/components/signal/EconomicCalendarPlaceholder").then(
      (mod) => mod.EconomicCalendarPlaceholder
    ),
  { loading: SectionChunkLoading }
);

const StatisticsBox = dynamic(
  () =>
    import("@/components/signal/StatisticsBox").then(
      (mod) => mod.StatisticsBox
    ),
  { loading: SectionChunkLoading }
);

export default function HomeDashboardClient() {

  const [isChecking, setIsChecking] = useState(false);
  const [hasAccess, setHasAccess] = useState(false);
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const [activeBotUntil, setActiveBotUntil] = useState<string | null>(null);


  const { data } = useSignalData();

  // Keep the signal card and timeframe table on one validated analysis stream.
  // Guests and accounts without active access never start background analysis.
  useDataLoop(hasAccess);

  const ticker = useAppStore((state) => state.ticker);
  const source = useAppStore((state) => state.source);

  useEffect(() => {
    let cancelled = false;
    let requestId = 0;

    const refreshAccess = () => {
      const currentRequestId = ++requestId;
      const token = getToken();
      const user = getUser();

      if (!token || !user) {
        setIsLoggedIn(false);
        setHasAccess(false);
        setActiveBotUntil(null);
        setIsChecking(false);
        return;
      }

      setIsLoggedIn(true);
      setIsChecking(true);

      if (user.is_admin) {
        clearAccessBlock();
        setHasAccess(true);
        setActiveBotUntil(null);
        setIsChecking(false);
        return;
      }

      const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

      void fetch(`${apiUrl}/subscription/my`, {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      })
        .then((response) => {
          if (!response.ok) {
            if (response.status === 401 || response.status === 403) {
              throw new Error("subscription_access_denied");
            }
            throw new Error("subscription_status_unavailable");
          }
          return response.json();
        })
        .then((data) => {
          if (cancelled || currentRequestId !== requestId || getToken() !== token) return;

          const sub = data.subscription;
          const botSubscription = data.trading_bot_subscription;
          const endDate = sub?.end_date ? new Date(sub.end_date) : null;
          const hasValidEndDate = endDate !== null && Number.isFinite(endDate.getTime());
          const hasActiveSubscription =
            sub?.status === "active" &&
            hasValidEndDate &&
            endDate!.getTime() > Date.now();

          if (hasActiveSubscription) {
            clearAccessBlock();
            setHasAccess(true);
            setActiveBotUntil(null);
            try {
              localStorage.setItem("trademun_subscription", JSON.stringify(sub));
            } catch {
              // Subscription access must not depend on browser storage availability.
            }
          } else {
            blockAccessFor(5 * 60_000);
            setHasAccess(false);
            const botEndDate = typeof botSubscription?.end_date === "string"
              ? new Date(botSubscription.end_date)
              : null;
            setActiveBotUntil(
              botSubscription?.active === true &&
              botEndDate !== null &&
              Number.isFinite(botEndDate.getTime()) &&
              botEndDate.getTime() > Date.now()
                ? botSubscription.end_date
                : null
            );
            try {
              localStorage.removeItem("trademun_subscription");
            } catch {
              // Access state is enforced in memory even when browser storage is unavailable.
            }
          }
        })
        .catch((error) => {
          if (cancelled || currentRequestId !== requestId || getToken() !== token) return;

          // A temporary network/server failure must not unmount analysis that
          // was already authorized. Only an explicit auth/access denial closes it.
          const accessDenied =
            error instanceof Error && error.message === "subscription_access_denied";
          if (accessDenied) {
            blockAccessFor(60_000);
            setHasAccess(false);
            setActiveBotUntil(null);
            try {
              localStorage.removeItem("trademun_subscription");
            } catch {
              // Ignore browser storage failures while closing access.
            }
          }
        })
        .finally(() => {
          if (!cancelled && currentRequestId === requestId && getToken() === token) {
            setIsChecking(false);
          }
        });
    };

    const handleStorage = (event: StorageEvent) => {
      if (event.key === "trademun_token" || event.key === "trademun_subscription" || event.key === null) {
        refreshAccess();
      }
    };
    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible") refreshAccess();
    };

    refreshAccess();
    window.addEventListener("trademun-auth-changed", refreshAccess);
    window.addEventListener("focus", refreshAccess);
    window.addEventListener("storage", handleStorage);
    document.addEventListener("visibilitychange", handleVisibilityChange);

    return () => {
      cancelled = true;
      requestId += 1;
      window.removeEventListener("trademun-auth-changed", refreshAccess);
      window.removeEventListener("focus", refreshAccess);
      window.removeEventListener("storage", handleStorage);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, []);

  const coherent = sourceSupportsPair(source, ticker);

  return (
    <div data-responsive-scope="market" className="min-h-screen min-w-0 bg-background">
      <Header />
      <h1 className="sr-only">تریدمون؛ پلتفرم هوشمند پایش و تحلیل بازارهای مالی</h1>
      <StickyMiniHeader />

      <div className="w-full overflow-hidden">
        <Marquee />
      </div>

      <div className="container mx-auto flex flex-col lg:flex-row gap-6 px-4 py-4 sm:py-6">
        <Sidebar />

        <main className="min-w-0 flex-1 space-y-4 sm:space-y-6">
          {isLoggedIn && !hasAccess && (
            <div className="rounded-xl border border-amber-400/20 bg-amber-400/5 px-4 py-3 text-sm text-amber-100">
              اشتراک حرفه‌ای شما فعال نیست. برای استفاده دوباره از امکانات اختصاصی، <Link href="/subscription" className="font-bold underline underline-offset-4">تمدید اشتراک</Link> را انتخاب کنید.
              {activeBotUntil && (
                <span className="mt-2 block">دسترسی ربات معامله‌گر شما تا {new Date(activeBotUntil).toLocaleDateString("fa-IR")} فعال می‌ماند. برای تمدید بعدی ربات، ابتدا اشتراک حرفه‌ای را تمدید کنید. <Link href="/trading-bot" className="font-bold underline underline-offset-4">ورود به ربات</Link></span>
              )}
            </div>
          )}
          <SymbolSelector />
          <WatchlistCard />

          <div className="grid grid-cols-1 lg:grid-cols-2 items-start gap-4 sm:gap-6">

            {/* ستون چپ */}
            <div className="contents lg:flex lg:flex-col lg:gap-4 lg:min-w-0">

              <div className="order-1 lg:order-none min-w-0">
                {hasAccess ? <SignalCard /> : isChecking ? <SectionChunkLoading /> : <GuestSignalPreview isLoggedIn={isLoggedIn} />}
              </div>

              <div className="order-4 lg:order-none min-w-0">
                <OrderBookPanel />
              </div>

              <div className="order-4 lg:order-none min-w-0">
                <TradingPsychologyBanner />
              </div>

              <div className="order-5 lg:order-none min-w-0">
                <CollapsibleSection
                  id="ai-analysis"
                  title="مشاور هوشمند"
                  icon={<Brain className="h-4 w-4" />}
                  subtitle="تحلیل و بررسی با هوش مصنوعی"
                >
                    {hasAccess ? <AIAnalysis /> : <LockedFeaturePrompt label="مشاور هوشمند" isLoggedIn={isLoggedIn} />}
                </CollapsibleSection>
              </div>

              <div className="order-6 lg:order-none min-w-0">
                <CollapsibleSection
                  id="deep-analysis"
                  title="تحلیل تکنیکال"
                  icon={<MessageSquare className="h-4 w-4" />}
                  subtitle="بررسی عمیق سیگنال"
                >
                  {hasAccess ? <DeepAnalysis /> : <LockedFeaturePrompt label="تحلیل تکنیکال" isLoggedIn={isLoggedIn} />}
                </CollapsibleSection>
              </div>

              <div className="order-8 lg:order-none min-w-0">
                <CollapsibleSection
                  id="fundamental-analysis"
                  title="تحلیل بنیادین (فاندامنتال)"
                  icon={<Landmark className="h-4 w-4" />}
                  subtitle="بررسی عوامل اقتصادی و محرک‌های بازار - به زودی"
                >
                  {hasAccess ? <FundamentalAnalysisPlaceholder /> : <LockedFeaturePrompt label="تحلیل بنیادین" isLoggedIn={isLoggedIn} />}
                </CollapsibleSection>
              </div>

              <div className="order-9 lg:order-none min-w-0">
                {coherent ? (
                  <CollapsibleSection
                    id="scanner"
                    title="اسکنر فرصت‌ها"
                    icon={<Search className="h-4 w-4" />}
                    subtitle="شناسایی فرصت‌های بازار"
                  >
                      {hasAccess ? <Scanner /> : <LockedFeaturePrompt label="اسکنر فرصت‌ها" isLoggedIn={isLoggedIn} />}
                  </CollapsibleSection>
                ) : (
                  <div className="rounded-lg border border-yellow-500/20 bg-yellow-500/5 p-3 text-[11px] text-yellow-500">
                    اسکنر برای این جفت (صرافی و نماد) در دسترس نیست.
                  </div>
                )}
              </div>
            </div>

            {/* ستون راست */}
            <div className="contents lg:flex lg:flex-col lg:gap-4 lg:min-w-0">

              <div className="order-2 lg:order-none min-w-0">
                {hasAccess ? <TFTable /> : isChecking ? <SectionChunkLoading /> : <GuestTimeframePreview isLoggedIn={isLoggedIn} />}
              </div>

              <div className="order-3 lg:order-none min-w-0">
                <div className="grid grid-cols-2 gap-3 sm:gap-4 min-w-0">
                  <FearGreed />
                  <SupportResistance />
                </div>
              </div>

              <div className="order-7 lg:order-none min-w-0">
                <CollapsibleSection
                  id="checklist"
                  title="چک‌لیست اندیکاتورها"
                  icon={<CheckCircle2 className="h-4 w-4" />}
                  subtitle="بررسی نهایی وضعیت اندیکاتورها"
                >
                  {hasAccess ? (data ? <Checklist data={data.checklist} /> : <SectionChunkLoading />) : <LockedFeaturePrompt label="چک‌لیست اندیکاتورها" isLoggedIn={isLoggedIn} />}
                </CollapsibleSection>
              </div>

              <div className="order-10 lg:order-none min-w-0">
                <CollapsibleSection
                  id="price-comparison"
                  title="مقایسه قیمت صرافی‌ها"
                  icon={<Wallet className="h-4 w-4" />}
                  subtitle="مقایسه قیمت لحظه‌ای ۴ صرافی"
                >
                  {isLoggedIn ? <PriceComparison /> : <LockedFeaturePrompt label="مقایسه قیمت صرافی‌ها" isLoggedIn={isLoggedIn} />}
                </CollapsibleSection>
              </div>

              <div className="order-11 lg:order-none min-w-0">
                <CollapsibleSection
                  id="position-calculator"
                  title="ماشین‌حساب سود و ضرر"
                  icon={<Calculator className="h-4 w-4" />}
                  subtitle="مدیریت سرمایه، حجم معامله و محاسبه سود و زیان"
                >
                  {isLoggedIn ? <PositionSizeCalculator /> : <LockedFeaturePrompt label="ماشین‌حساب سود و ضرر" isLoggedIn={isLoggedIn} />}
                </CollapsibleSection>
              </div>

              <div className="order-12 lg:order-none min-w-0">
                <CollapsibleSection
                  id="economic-calendar"
                  title="تقویم اقتصادی فارکس"
                  icon={<Calendar className="h-4 w-4" />}
                  subtitle="رویدادهای مهم اقتصاد جهان"
                >
                  {hasAccess ? <EconomicCalendarPlaceholder /> : <LockedFeaturePrompt label="تقویم اقتصادی فارکس" isLoggedIn={isLoggedIn} />}
                </CollapsibleSection>
              </div>

              <div className="order-13 lg:order-none min-w-0">
                <CollapsibleSection
                  id="statistics"
                  title="آمار عملکرد"
                  icon={<BarChart3 className="h-4 w-4" />}
                  subtitle="خلاصه عملکرد و دقت پیش‌بینی"
                >
                  {hasAccess ? <StatisticsBox /> : <LockedFeaturePrompt label="آمار عملکرد" isLoggedIn={isLoggedIn} />}
                </CollapsibleSection>
              </div>

            </div>
          </div>
        </main>
      </div>

      <Footer />
    </div>
  );
}
