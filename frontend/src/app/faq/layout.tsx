import type { Metadata } from "next";

const title = "سؤالات متداول";
const description =
  "پاسخ پرسش‌های متداول درباره تریدمون؛ تحلیل بازارهای مالی، کارت‌های سیگنال، جدول چندتایم‌فریمی، مدیریت ریسک، شبیه‌سازی معاملات آزمایشی (دمو) و ربات معامله‌گر نیمه‌خودکار نوبیتکس.";

export const metadata: Metadata = {
  title,
  description,
  keywords: [
    "سؤالات متداول تریدمون",
    "تریدمون",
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
  alternates: { canonical: "/faq" },
  openGraph: {
    title: "سؤالات متداول تریدمون",
    description,
    url: "/faq",
    type: "website",
    locale: "fa_IR",
    siteName: "تریدمون",
  },
  twitter: {
    card: "summary_large_image",
    title: "سؤالات متداول تریدمون",
    description,
  },
};

export default function FAQLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
