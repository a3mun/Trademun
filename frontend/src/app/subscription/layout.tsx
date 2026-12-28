import type { Metadata } from "next";

const title = "اشتراک‌های تریدمون | انتخاب پلن مناسب";
const description =
  "پلن‌های اشتراک تریدمون را مقایسه کنید و امکانات تحلیل هوشمند بازار، پایش فرصت‌ها و دستیار معاملاتی را بشناسید.";

export const metadata: Metadata = {
  title,
  description,
  alternates: { canonical: "/subscription" },
  openGraph: {
    title,
    description,
    url: "https://trademun.ir/subscription",
    type: "website",
  },
};

export default function SubscriptionLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
