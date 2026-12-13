import type { Metadata } from "next";
import Link from "next/link";
import { Activity, ArrowLeft, Bot, LockKeyhole, ShieldCheck, Wallet } from "lucide-react";
import { Header } from "@/components/layout/Header";
import { Footer } from "@/components/layout/Footer";
import { TradingBotAccessGate } from "@/components/trading-bot/TradingBotAccessGate";

const SITE_URL = "https://trademun.ir";
const PAGE_URL = `${SITE_URL}/trading-bot`;
const PAGE_DESCRIPTION = "با مرکز ربات معامله‌گر تریدمون، فرصت‌های بازار تعهدی نوبیتکس را با موتور تحلیل تریدمون پایش کنید؛ مدیریت ریسک، حساب شبیه‌سازی Paper و گزارش قابل بررسی، بدون ارسال سفارش واقعی.";

export const metadata: Metadata = {
  title: "ربات معامله‌گر نوبیتکس | پایش هوشمند و مدیریت ریسک",
  description: PAGE_DESCRIPTION,
  alternates: { canonical: PAGE_URL },
  robots: { index: true, follow: true, googleBot: { index: true, follow: true, "max-image-preview": "large", "max-snippet": -1 } },
  openGraph: {
    type: "website",
    url: PAGE_URL,
    siteName: "تریدمون",
    locale: "fa_IR",
    title: "ربات معامله‌گر تریدمون برای نوبیتکس",
    description: PAGE_DESCRIPTION,
    images: [{ url: `${SITE_URL}/og-image.jpg`, width: 1200, height: 630, alt: "ربات معامله‌گر تریدمون برای نوبیتکس" }],
  },
  twitter: { card: "summary_large_image", title: "ربات معامله‌گر تریدمون برای نوبیتکس", description: PAGE_DESCRIPTION, images: [`${SITE_URL}/og-image.jpg`] },
};

const structuredData = {
  "@context": "https://schema.org",
  "@type": "SoftwareApplication",
  name: "ربات معامله‌گر تریدمون",
  alternateName: "Trademun Trading Bot",
  applicationCategory: "FinanceApplication",
  operatingSystem: "Web",
  inLanguage: "fa-IR",
  url: PAGE_URL,
  description: PAGE_DESCRIPTION,
  featureList: [
    "پایش فرصت‌های بازار تعهدی نوبیتکس با موتور تحلیل تریدمون",
    "انتخاب ۷ نماد محبوب ثابت و افزودن حداکثر ۳ نماد دلخواه",
    "پایش تایم‌فریم‌های تحلیلی و رتبه‌بندی فرصت‌ها",
    "مدیریت سرمایه و محدودیت ریسک",
    "حساب شبیه‌سازی Paper و دفتر رویداد قابل بررسی",
    "اتصال امن کلید API با مجوز خواندن",
  ],
  provider: { "@type": "Organization", name: "تریدمون", url: SITE_URL },
};

const features = [
  { icon: Activity, title: "تحلیل بر پایه موتور تریدمون", copy: "فرصت‌ها با همان موتور تحلیل و قواعد تأیید سیگنال تریدمون بررسی می‌شوند؛ ربات سیگنال مستقل و موازی تولید نمی‌کند." },
  { icon: Wallet, title: "مدیریت ریسک و حساب آزمایشی", copy: "سرمایه فرضی، اندازه موقعیت، اهرم، هزینه‌ها و محدودیت زیان در محیط Paper قابل ارزیابی هستند." },
  { icon: ShieldCheck, title: "کنترل و ثبت رویدادها", copy: "اتصال نوبیتکس با حداقل مجوز لازم انجام می‌شود و رویدادهای اسکن و معاملات آزمایشی برای بررسی بعدی ثبت می‌شوند." },
];

export default function TradingBotPage() {
  return (
    <div data-responsive-scope="dashboard" className="min-h-screen bg-[#030712] text-white" dir="rtl">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredData) }} />
      <Header />
      <main className="container mx-auto w-full max-w-7xl space-y-6 px-4 py-6 sm:px-6 sm:py-9 lg:px-8">
        <section className="relative overflow-hidden rounded-3xl border border-[#d6ad60]/20 bg-[linear-gradient(135deg,#14202a_0%,#0b141e_55%,#101923_100%)] p-5 sm:p-9">
          <div className="pointer-events-none absolute -left-20 -top-20 h-64 w-64 rounded-full border border-[#d6ad60]/10" />
          <div className="relative grid gap-6 lg:grid-cols-[minmax(0,1.3fr)_minmax(260px,0.7fr)] lg:items-center">
            <div>
              <p className="text-[10px] font-bold tracking-[0.18em] text-[#d6ad60]">TRADEMUN · NOBITEX</p>
              <h1 className="mt-3 max-w-3xl text-2xl font-black leading-[1.7] text-white sm:text-4xl">ربات معامله‌گر تریدمون؛ پایش فرصت‌ها با مدیریت ریسک</h1>
              <p className="mt-3 max-w-2xl text-sm leading-8 text-slate-300">{PAGE_DESCRIPTION}</p>
              <div className="mt-5 flex flex-wrap gap-2">
                <a href="#bot-access" className="inline-flex h-11 items-center gap-2 rounded-xl bg-[#c6a15b] px-5 text-xs font-black text-[#101827] transition-colors hover:bg-[#d6ad60] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white">ورود به مرکز ربات <ArrowLeft className="h-4 w-4" /></a>
                <Link href="/subscription" className="inline-flex h-11 items-center gap-2 rounded-xl border border-white/15 bg-white/[0.03] px-5 text-xs font-bold text-white transition-colors hover:bg-white/[0.07]">مشاهده اشتراک‌ها</Link>
              </div>
            </div>
            <div className="rounded-2xl border border-[#d6ad60]/15 bg-[#07111b]/75 p-4 sm:p-5">
              <div className="flex items-center gap-3">
                <span className="flex h-12 w-12 items-center justify-center rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/[0.08] text-[#e2c17e]"><Bot className="h-6 w-6" /></span>
                <div><p className="text-sm font-bold text-white">مرکز کنترل مستقل</p><p className="mt-1 text-[10px] text-slate-400">ویژه پایش بازار تعهدی نوبیتکس</p></div>
              </div>
              <div className="mt-4 space-y-2 text-[11px] leading-6 text-slate-300">
                <p className="flex items-start gap-2"><ShieldCheck className="mt-1 h-4 w-4 shrink-0 text-emerald-300" /> حالت فعلی فقط شبیه‌سازی Paper است.</p>
                <p className="flex items-start gap-2"><LockKeyhole className="mt-1 h-4 w-4 shrink-0 text-[#e2c17e]" /> سفارش واقعی و برداشت خارجی غیرفعال‌اند.</p>
                <p className="flex items-start gap-2"><Activity className="mt-1 h-4 w-4 shrink-0 text-sky-300" /> دسترسی عملیاتی پس از ورود و تأیید اشتراک فعال نمایش داده می‌شود.</p>
              </div>
            </div>
          </div>
        </section>

        <section aria-labelledby="bot-features-title" className="grid gap-3 md:grid-cols-3">
          <h2 id="bot-features-title" className="sr-only">امکانات ربات معامله‌گر تریدمون</h2>
          {features.map(({ icon: Icon, title, copy }) => (
            <article key={title} className="rounded-2xl border border-white/[0.08] bg-[#0c1620] p-4 sm:p-5">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#d6ad60]/15 bg-[#d6ad60]/[0.06] text-[#e2c17e]"><Icon className="h-5 w-5" /></span>
              <h3 className="mt-3 text-sm font-bold text-white">{title}</h3>
              <p className="mt-2 text-xs leading-7 text-slate-400">{copy}</p>
            </article>
          ))}
        </section>

        <section className="rounded-2xl border border-white/[0.08] bg-[#0b141e] p-4 sm:p-6">
          <h2 className="text-base font-black text-white">فرایند استفاده از ربات</h2>
          <ol className="mt-3 grid gap-3 text-xs leading-7 text-slate-300 sm:grid-cols-3">
            <li className="rounded-xl bg-white/[0.025] p-3"><b className="text-[#e2c17e]">۱. ورود و اشتراک</b><p className="mt-1 text-slate-400">با حساب کاربری وارد شوید؛ دسترسی ربات بدون هزینه جداگانه و همراه با اشتراک فعال پنل تریدمون ارائه می‌شود.</p></li>
            <li className="rounded-xl bg-white/[0.025] p-3"><b className="text-[#e2c17e]">۲. اتصال امن نوبیتکس</b><p className="mt-1 text-slate-400">کلید API را با حداقل مجوز READ متصل کنید؛ کلید معامله و برداشت خارجی لازم نیست.</p></li>
            <li className="rounded-xl bg-white/[0.025] p-3"><b className="text-[#e2c17e]">۳. پایش و ارزیابی</b><p className="mt-1 text-slate-400">نمادها و ریسک را تنظیم کنید و نتایج را در حساب آزمایشی و دفتر رویداد بررسی کنید.</p></li>
          </ol>
          <p className="mt-4 border-t border-white/[0.06] pt-3 text-[10px] leading-6 text-amber-100/70">هشدار ریسک: این ابزار توصیه مالی یا تضمین سود نیست. بازار تعهدی می‌تواند به زیان سریع و لیکوئیدشدن منجر شود. در این نسخه فقط محیط شبیه‌سازی فعال است و هیچ سفارش واقعی از ربات ارسال نمی‌شود.</p>
        </section>

        <section id="bot-access" aria-labelledby="bot-access-title" className="scroll-mt-24 space-y-3">
          <div className="text-center">
            <p className="text-[10px] font-bold text-[#d6ad60]">ACCOUNT ACCESS</p>
            <h2 id="bot-access-title" className="mt-1 text-lg font-black text-white">دسترسی به مرکز کنترل ربات</h2>
            <p className="mt-1 text-xs text-slate-500">دسترسی عملیاتی ربات همراه با اشتراک فعال پنل ارائه می‌شود و هزینه اشتراک جداگانه‌ای برای ربات ندارد.</p>
          </div>
          <TradingBotAccessGate />
        </section>
      </main>
      <Footer />
    </div>
  );
}
