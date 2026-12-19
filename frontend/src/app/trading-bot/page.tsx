import type { Metadata } from "next";
import Link from "next/link";
import { Activity, ArrowLeft, Bot, LockKeyhole, ShieldCheck, Wallet } from "lucide-react";
import { Header } from "@/components/layout/Header";
import { Footer } from "@/components/layout/Footer";
import { TradingBotPageExperience } from "@/components/trading-bot/TradingBotPageExperience";

const SITE_URL = "https://trademun.ir";
const PAGE_URL = `${SITE_URL}/trading-bot`;
const PAGE_DESCRIPTION = "ربات معامله‌گر تریدمون فرصت‌های بازار تعهدی نوبیتکس را با موتور تحلیل تریدمون بررسی می‌کند و ابزارهای مدیریت سرمایه، کنترل ریسک و شبیه‌سازی معاملات را در حساب دمو ارائه می‌دهد. ورود خودکار دمو فقط با فعال‌سازی صریح کاربر و سرویس‌های لازم سرور انجام می‌شود؛ حساب اصلی برای مشاهده اطلاعات و آماده‌سازی تنظیمات در دسترس است؛ اجرای سفارش واقعی فعلاً غیرفعال است.";

export const metadata: Metadata = {
  title: "ربات معامله‌گر نوبیتکس | بررسی فرصت‌ها و مدیریت ریسک",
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
    "بررسی فرصت‌های بازار تعهدی نوبیتکس با موتور تحلیل تریدمون",
    "انتخاب نمادهای قابل تحلیل و بازارهای تعهدی پشتیبانی‌شده",
    "بررسی تایم‌فریم‌های تحلیلی و رتبه‌بندی فرصت‌ها",
    "مدیریت سرمایه و محدودیت ریسک",
    "حساب دمو با ثبت سوابق و گزارش عملکرد؛ حساب اصلی فقط مشاهده و تنظیمات مستقل، بدون اجرای سفارش",
    "اتصال امن کلید API با مجوز خواندن",
  ],
  provider: { "@type": "Organization", name: "تریدمون", url: SITE_URL },
};

const features = [
  { icon: Activity, title: "فرصت‌ها از تحلیل تریدمون", copy: "ربات از همان تحلیل‌ها و سیگنال‌های تریدمون استفاده می‌کند؛ سیگنال جداگانه و متفاوتی نمی‌سازد." },
  { icon: Wallet, title: "حساب دمو و مدیریت ریسک", copy: "در حساب دمو، رفتار ربات و نتیجه ورود و خروج را بدون جابه‌جایی پول واقعی بررسی کنید؛ حساب اصلی برای مشاهده و آماده‌سازی تنظیمات است و سفارش واقعی ارسال نمی‌کند." },
  { icon: ShieldCheck, title: "اتصال محدود و قابل بررسی", copy: "اتصال دمو فقط با مجوز خواندن (READ) انجام می‌شود. سوابق پایش و معاملات شبیه‌سازی‌شده در تریدمون قابل پیگیری است." },
];

export default function TradingBotPage() {
  return (
    <div data-responsive-scope="dashboard" className="min-h-screen bg-[#030712] text-white" dir="rtl">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredData) }} />
      <Header />
      <main className="container mx-auto w-full max-w-7xl space-y-6 px-4 py-6 sm:px-6 sm:py-9 lg:px-8">
        <TradingBotPageExperience>
        <section className="relative overflow-hidden rounded-3xl border border-[#d6ad60]/20 bg-[#101923] p-5 sm:p-9">
          <div className="pointer-events-none absolute -left-20 -top-20 h-64 w-64 rounded-full border border-[#d6ad60]/10" />
          <div className="relative grid gap-6 lg:grid-cols-[minmax(0,1.3fr)_minmax(260px,0.7fr)] lg:items-center">
            <div>
              <p className="text-[10px] font-bold tracking-[0.18em] text-[#d6ad60]">TRADEMUN · NOBITEX</p>
              <h1 className="mt-3 max-w-3xl text-2xl font-black leading-[1.7] text-white sm:text-4xl">ربات معامله‌گر تریدمون؛ بررسی فرصت‌های بازار</h1>
              <p className="mt-3 max-w-2xl text-sm leading-8 text-slate-300">{PAGE_DESCRIPTION}</p>
              <div className="mt-5 flex flex-wrap gap-2">
                <a href="#bot-access" className="inline-flex h-11 items-center gap-2 rounded-xl bg-[#c6a15b] px-5 text-xs font-black text-[#101827] transition-colors hover:bg-[#d6ad60] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white">ورود به مرکز ربات <ArrowLeft className="h-4 w-4" /></a>
                <Link href="/subscription" className="inline-flex h-11 items-center gap-2 rounded-xl border border-white/15 bg-white/[0.03] px-5 text-xs font-bold text-white transition-colors hover:bg-white/[0.07]">مشاهده اشتراک‌ها</Link>
              </div>
            </div>
            <div className="rounded-2xl border border-[#d6ad60]/15 bg-[#07111b]/75 p-4 sm:p-5">
              <div className="flex items-center gap-3">
                <span className="flex h-12 w-12 items-center justify-center rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/[0.08] text-[#e2c17e]"><Bot className="h-6 w-6" /></span>
                <div><p className="text-sm font-bold text-white">همه‌چیز در یک صفحه</p><p className="mt-1 text-[10px] text-slate-400">ویژه بررسی فرصت‌های نوبیتکس</p></div>
              </div>
              <div className="mt-4 space-y-2 text-[11px] leading-6 text-slate-300">
                <p className="flex items-start gap-2"><ShieldCheck className="mt-1 h-4 w-4 shrink-0 text-emerald-300" /> نسخه فعلی برای ارزیابی در حساب دمو و با سرمایه فرضی طراحی شده است.</p>
                <p className="flex items-start gap-2"><LockKeyhole className="mt-1 h-4 w-4 shrink-0 text-[#e2c17e]" /> حساب اصلی برای مشاهده و تنظیمات در دسترس است؛ سفارش واقعی، برداشت و انتقال وجه در این نسخه غیرفعال‌اند.</p>
                <p className="flex items-start gap-2"><Activity className="mt-1 h-4 w-4 shrink-0 text-sky-300" /> برای شروع، پلن حرفه‌ای و اشتراک یک‌ماهه ربات لازم است؛ اگر پلن حرفه‌ای دارید، ربات را جداگانه فعال می‌کنید.</p>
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
            <li className="rounded-xl bg-white/[0.025] p-3"><b className="text-[#e2c17e]">۱. ورود و اشتراک</b><p className="mt-1 text-slate-400">اگر اشتراک حرفه‌ای ندارید، یکی از پلن‌ها را انتخاب کنید و ربات را به همان سفارش اضافه کنید؛ اگر دارید، ربات را جداگانه انتخاب کنید. قیمت و تخفیف به‌روز اشتراک ربات در صفحه اشتراک نمایش داده می‌شود.</p></li>
            <li className="rounded-xl bg-white/[0.025] p-3"><b className="text-[#e2c17e]">۲. اتصال امن نوبیتکس</b><p className="mt-1 text-slate-400">برای اتصال حساب دمو، مجوز فقط‌خواندنی (READ) کافی است. هیچ مجوز ثبت سفارش یا برداشت درخواست نمی‌شود.</p></li>
            <li className="rounded-xl bg-white/[0.025] p-3"><b className="text-[#e2c17e]">۳. بررسی و ارزیابی</b><p className="mt-1 text-slate-400">نمادهای موردنظر را انتخاب کنید و نتیجه ورود و خروج در حساب دمو را بررسی کنید.</p></li>
          </ol>
          <p className="mt-4 border-t border-white/[0.06] pt-3 text-[10px] leading-6 text-amber-100/70">هشدار ریسک: بررسی فرصت‌ها با درخواست دستی کاربر انجام می‌شود؛ ورود خودکار دمو گزینه‌ای جداگانه است و فقط با فعال‌سازی صریح کاربر و سرویس‌های لازم سرور اجرا می‌شود. سود تضمین نمی‌شود. شرایط بازار ممکن است ناگهانی از الگوهای تحلیلی خارج شود؛ معاملات تعهدی می‌توانند باعث از دست رفتن بخشی یا تمام سرمایه شوند و پذیرش ریسک پیش از استفاده الزامی است. در حال حاضر فقط معاملات دمو قابل اجرا هستند؛ حساب اصلی صرفاً مشاهده و تنظیمات مستقل دارد و هیچ سفارش واقعی از ربات ارسال نمی‌شود.</p>
        </section>

        </TradingBotPageExperience>
      </main>
      <Footer />
    </div>
  );
}
