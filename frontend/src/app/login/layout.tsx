import type { Metadata } from "next";

const title = "ورود و ثبت‌نام در تریدمون";
const description = "وارد حساب تریدمون شوید و به امکانات تحلیل بازار، سیگنال‌ها و ابزارهای مدیریت ریسک دسترسی پیدا کنید. معرفی ربات معامله‌گر نوبیتکس و شرایط اشتراک آن نیز در دسترس است.";

export const metadata: Metadata = {
  title,
  description,
  keywords: ["ورود تریدمون", "ثبت‌نام تریدمون", "تحلیل بازار", "ربات معامله‌گر نوبیتکس"],
  alternates: { canonical: "/login" },
  robots: { index: false, follow: true, googleBot: { index: false, follow: true } },
  openGraph: { title, description, url: "/login", type: "website", locale: "fa_IR", siteName: "تریدمون" },
};

export default function LoginLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
