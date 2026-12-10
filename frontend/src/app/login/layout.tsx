import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "ورود به حساب کاربری",
  description: "ورود یا ثبت‌نام در تریدمون؛ دسترسی به پایش بازارهای مالی، قیمت‌های لحظه‌ای، تحلیل تکنیکال، ابزارهای مدیریت ریسک و امکانات حساب کاربری.",
  alternates: { canonical: "/login" },
  robots: { index: true, follow: true, googleBot: { index: true, follow: true } },
};

export default function LoginLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
