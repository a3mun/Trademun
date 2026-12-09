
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


  const { data } = useSignalData();

  const { ticker, source } = useAppStore();

  useEffect(() => {
    const token = getToken();
    const user = getUser();

    if (!token || !user) {
      setIsLoggedIn(false);
      setHasAccess(false);
      setIsChecking(false);
      return;
    }

    setIsLoggedIn(true);
    setIsChecking(true);

    if (user.is_admin) {
      clearAccessBlock();
      setHasAccess(true);
      setIsChecking(false);
      return;
    }

    const apiUrl =
      process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

    fetch(`${apiUrl}/subscription/my`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) => res.json())
      .then((data) => {
        const sub = data.subscription;
        const endDate = sub?.end_date ? new Date(sub.end_date) : null;
        const now = new Date();

        const isExpired = endDate
          ? endDate.getTime() < now.getTime()
          : false;

        if (sub && sub.status === "active" && !isExpired) {
          clearAccessBlock();
          setHasAccess(true);

          localStorage.setItem(
            "trademun_subscription",
            JSON.stringify(sub)
          );
        } else {
          blockAccessFor(5 * 60_000);
          setHasAccess(false);
          localStorage.removeItem("trademun_subscription");
        }
      })
      .catch(() => {
        blockAccessFor(60_000);
        setHasAccess(false);
        localStorage.removeItem("trademun_subscription");
      })
      .finally(() => {
        setIsChecking(false);
      });
  }, []);

  const coherent = sourceSupportsPair(source, ticker);

  if (isChecking) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#051118]">
        <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-[#d6ad60]" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background">
      <Header />
      <section aria-labelledby="home-seo-title" className="border-b border-white/[0.06] bg-[#08141c]">
        <div className="container mx-auto grid gap-4 px-4 py-5 sm:py-7 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-center lg:gap-8">
          <div className="min-w-0">
            <p className="mb-2 text-[10px] font-bold tracking-[0.12em] text-[#d6ad60] sm:text-xs">سامانه پایش و تحلیل بازارهای مالی</p>
            <h1 id="home-seo-title" className="max-w-3xl text-xl font-black leading-relaxed text-white sm:text-2xl lg:text-3xl">تریدمون؛ پلتفرم هوشمند پایش و تحلیل بازارهای مالی</h1>
            <p className="mt-2 max-w-3xl text-xs leading-7 text-slate-300 sm:text-sm">
              تریدمون بازار رمزارزها، فارکس، طلا و بورس تهران را در یک محیط یکپارچه پایش می‌کند. قیمت‌های لحظه‌ای، مقایسه صرافی‌ها، عمق بازار، شاخص ترس و طمع و سطوح حمایت و مقاومت برای آشنایی و بررسی بازار در دسترس هستند؛ تحلیل‌های پیشرفته و سیگنال‌های اختصاصی پس از ورود و داشتن دسترسی معتبر ارائه می‌شوند.
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Link href="/about" className="inline-flex min-h-9 items-center rounded-lg border border-white/10 px-3 text-[11px] font-semibold text-slate-200 transition-colors hover:border-[#d6ad60]/40 hover:text-[#e2c17e]">آشنایی با تریدمون</Link>
              <Link href="/subscription" className="inline-flex min-h-9 items-center rounded-lg bg-[#c6a15b] px-3 text-[11px] font-bold text-[#101720] transition-colors hover:bg-[#d0ad6c]">مشاهده پلن‌ها و اشتراک</Link>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-2 text-[10px] sm:text-[11px] lg:w-64 lg:grid-cols-1">
            <div className="rounded-xl border border-white/[0.07] bg-white/[0.025] p-3"><p className="font-bold text-[#e2c17e]">بازارهای تحت پوشش</p><p className="mt-1 leading-5 text-slate-400">رمزارز، فارکس، طلا و بورس تهران</p></div>
            <div className="rounded-xl border border-white/[0.07] bg-white/[0.025] p-3"><p className="font-bold text-[#e2c17e]">ابزارهای پایش</p><p className="mt-1 leading-5 text-slate-400">قیمت زنده، عمق بازار و ابزارهای مدیریت ریسک</p></div>
          </div>
        </div>
      </section>
      <StickyMiniHeader />

      <div className="w-full overflow-hidden">
        <Marquee />
      </div>

      <div className="container mx-auto flex flex-col lg:flex-row gap-6 px-4 py-4 sm:py-6">
        <Sidebar />

        <main className="min-w-0 flex-1 space-y-4 sm:space-y-6">
          {isLoggedIn && !hasAccess && (
            <div className="rounded-xl border border-amber-400/20 bg-amber-400/5 px-4 py-3 text-sm text-amber-100">
              اشتراک شما به پایان رسیده است. برای فعال‌سازی دوباره امکانات اختصاصی، <Link href="/subscription" className="font-bold underline underline-offset-4">تمدید اشتراک</Link> را انتخاب کنید.
            </div>
          )}
          <SymbolSelector />
          <WatchlistCard />

          <div className="grid grid-cols-1 lg:grid-cols-2 items-start gap-4 sm:gap-6">

            {/* ستون چپ */}
            <div className="contents lg:flex lg:flex-col lg:gap-4 lg:min-w-0">

              <div className="order-1 lg:order-none min-w-0">
                {hasAccess ? <SignalCard /> : <GuestSignalPreview isLoggedIn={isLoggedIn} />}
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
                {hasAccess ? <TFTable /> : <GuestTimeframePreview isLoggedIn={isLoggedIn} />}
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
                  <PriceComparison />
                </CollapsibleSection>
              </div>

              <div className="order-11 lg:order-none min-w-0">
                <CollapsibleSection
                  id="position-calculator"
                  title="ماشین‌حساب سود و ضرر"
                  icon={<Calculator className="h-4 w-4" />}
                  subtitle="مدیریت سرمایه، حجم معامله و محاسبه سود و زیان"
                >
                  <PositionSizeCalculator />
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
