import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "خرید و تمدید اشتراک",
  description: "مشاهده پلن‌ها و شرایط دسترسی به امکانات اختصاصی تریدمون؛ قیمت لحظه‌ای و ابزارهای عمومی بدون ورود قابل مشاهده‌اند.",
  alternates: { canonical: "/subscription" },
  openGraph: { title: "اشتراک تریدمون", description: "پلن‌ها و شرایط دسترسی به امکانات تریدمون.", url: "/subscription", type: "website" },
};

export default function SubscriptionLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
