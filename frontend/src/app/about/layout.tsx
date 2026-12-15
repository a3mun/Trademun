import type { Metadata } from "next";

const title = "درباره تریدمون | تحلیل بازار و ربات معامله‌گر";
const description = "آشنایی با تریدمون؛ پلتفرم تحلیل بازارهای مالی، پایش سیگنال‌ها و ربات معامله‌گر نوبیتکس با مدیریت ریسک و امکان بررسی معاملات آزمایشی.";

export const metadata: Metadata = {
  title,
  description,
  keywords: ["تریدمون", "تحلیل بازار", "ربات معامله‌گر نوبیتکس", "مدیریت ریسک", "سیگنال رمزارز"],
  alternates: { canonical: "/about" },
  openGraph: { title, description, url: "/about", type: "website", locale: "fa_IR", siteName: "تریدمون" },
};

export default function AboutLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
