import type { Metadata } from "next";

const title = "درباره تریدمون | تحلیل بازار و ربات معامله‌گر";
const description =
  "آشنایی با تریدمون؛ پلتفرم کامل تحلیل بازارهای مالی، کارت‌های سیگنال، جدول چندتایم‌فریمی، مدیریت ریسک، شبیه‌سازی معاملات آزمایشی (دمو) و ربات معامله‌گر نیمه‌خودکار نوبیتکس.";

export const metadata: Metadata = {
  title,
  description,
  keywords: [
    "تریدمون",
    "تحلیل بازار",
    "ربات معامله‌گر نوبیتکس",
    "معاملات آزمایشی",
    "مدیریت ریسک",
    "سیگنال رمزارز",
  ],
  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
    },
  },
  alternates: { canonical: "/about" },
  openGraph: {
    title,
    description,
    url: "/about",
    type: "website",
    locale: "fa_IR",
    siteName: "تریدمون",
  },
  twitter: {
    card: "summary_large_image",
    title,
    description,
  },
};

export default function AboutLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
