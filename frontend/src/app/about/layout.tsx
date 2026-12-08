import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "درباره تریدمون",
  description: "با تریدمون و ابزارهای تحلیل بازارهای رمزارز، فارکس، طلا و بورس تهران آشنا شوید؛ قیمت لحظه‌ای و امکانات عمومی بدون ورود در دسترس هستند.",
  alternates: { canonical: "/about" },
  openGraph: { title: "درباره تریدمون", description: "معرفی پلتفرم تحلیل و پایش بازارهای مالی تریدمون.", url: "/about", type: "website" },
};

export default function AboutLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
