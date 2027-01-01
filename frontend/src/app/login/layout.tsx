import type { Metadata } from "next";

const title = "ورود و ثبت‌نام در تریدمون";
const description =
  "وارد حساب تریدمون شوید تا به تحلیل بازار، کارت‌های سیگنال، ابزارهای مدیریت ریسک، شبیه‌سازی دمو (Paper) و ربات معامله‌گر نیمه‌خودکار نوبیتکس دسترسی پیدا کنید.";

export const metadata: Metadata = {
  title,
  description,
  keywords: [
    "ورود تریدمون",
    "ثبت‌نام تریدمون",
    "تحلیل بازار",
    "کارت سیگنال",
    "مدیریت ریسک",
    "شبیه‌سازی دمو",
    "ربات معامله‌گر نوبیتکس",
  ],
  alternates: { canonical: "/login" },
  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
      "max-video-preview": -1,
      "max-image-preview": "large",
      "max-snippet": -1,
    },
  },
  openGraph: {
    title,
    description,
    url: "/login",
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

export default function LoginLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
