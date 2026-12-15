import type { Metadata } from "next";
import HomeDashboardClient from "./HomeDashboardClient";

const HOME_TITLE = "تریدمون | تحلیل هوشمند بازارهای مالی";
const HOME_DESCRIPTION =
  "تریدمون پلتفرم پایش و تحلیل بازارهای رمزارز، فارکس، طلا و بورس تهران است؛ با قیمت لحظه‌ای، ابزارهای مدیریت ریسک و ربات معامله‌گر نوبیتکس برای بررسی معاملات آزمایشی.";

export const metadata: Metadata = {
  title: HOME_TITLE,
  description: HOME_DESCRIPTION,
  alternates: { canonical: "/" },
  keywords: ["تحلیل بازارهای مالی", "پایش بازار ارز دیجیتال", "تحلیل تکنیکال", "قیمت لحظه‌ای رمزارز", "تحلیل فارکس و طلا", "بورس تهران", "مدیریت ریسک معاملات", "ربات معامله‌گر نوبیتکس", "اشتراک ربات معامله‌گر", "تریدمون"],
  robots: { index: true, follow: true },
  openGraph: {
    type: "website",
    locale: "fa_IR",
    url: "/",
    title: HOME_TITLE,
    description: HOME_DESCRIPTION,
    images: [{ url: "/og-image.jpg", width: 1200, height: 630, alt: "تریدمون؛ تحلیل هوشمند بازارهای مالی" }],
  },
  twitter: {
    card: "summary_large_image",
    title: HOME_TITLE,
    description: HOME_DESCRIPTION,
    images: ["/og-image.jpg"],
  },
};

export default function HomePage() {
  return <HomeDashboardClient />;
}
