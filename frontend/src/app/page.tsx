import type { Metadata } from "next";
import HomeDashboardClient from "./HomeDashboardClient";

const HOME_TITLE = "پلتفرم پایش و تحلیل هوشمند بازارهای مالی";
const HOME_DESCRIPTION =
  "تریدمون پلتفرم پایش و تحلیل بازارهای رمزارز، فارکس، طلا و بورس تهران است؛ با قیمت لحظه‌ای، مقایسه صرافی‌ها و ابزارهای بررسی بازار و مدیریت ریسک.";

export const metadata: Metadata = {
  title: HOME_TITLE,
  description: HOME_DESCRIPTION,
  alternates: { canonical: "/" },
  keywords: ["تحلیل بازارهای مالی", "پایش بازار ارز دیجیتال", "تحلیل تکنیکال", "قیمت لحظه‌ای رمزارز", "تحلیل فارکس و طلا", "بورس تهران", "مدیریت ریسک معاملات", "تریدمون"],
  robots: { index: true, follow: true },
  openGraph: {
    type: "website",
    locale: "fa_IR",
    url: "/",
    title: "تریدمون | پایش و تحلیل هوشمند بازارهای مالی",
    description: HOME_DESCRIPTION,
    images: [{ url: "/og-image.jpg", width: 1200, height: 630, alt: "تریدمون؛ پلتفرم پایش و تحلیل بازارهای مالی" }],
  },
  twitter: {
    card: "summary_large_image",
    title: "تریدمون | پایش و تحلیل هوشمند بازارهای مالی",
    description: HOME_DESCRIPTION,
    images: ["/og-image.jpg"],
  },
};

export default function HomePage() {
  return <HomeDashboardClient />;
}
