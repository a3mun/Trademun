import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "سؤالات متداول",
  description: "پاسخ پرسش‌های متداول درباره امکانات تریدمون، بازارهای پشتیبانی‌شده، دوره آزمایشی، سیگنال‌ها و اشتراک.",
  alternates: { canonical: "/faq" },
  openGraph: { title: "سؤالات متداول تریدمون", description: "راهنمای استفاده و پاسخ پرسش‌های کاربران تریدمون.", url: "/faq", type: "website" },
};

export default function FAQLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
