import type { Metadata } from "next";

const title = "خرید اشتراک تریدمون و ربات معامله‌گر";
const description = "شرایط خرید اشتراک حرفه‌ای تریدمون و دسترسی ۳۰روزه ربات معامله‌گر نوبیتکس؛ قیمت و تخفیف به‌روز هر پلن در صفحه اشتراک نمایش داده می‌شود.";

export const metadata: Metadata = {
  title,
  description,
  keywords: [
    "خرید اشتراک تریدمون",
    "اشتراک حرفه‌ای تریدمون",
    "اشتراک ربات معامله‌گر",
    "ربات معامله‌گر نوبیتکس",
    "قیمت ربات ترید",
    "تحلیل بازار رمزارز",
  ],
  alternates: { canonical: "/subscription" },
  openGraph: {
    title,
    description,
    url: "/subscription",
    type: "website",
    locale: "fa_IR",
    siteName: "تریدمون",
  },
  twitter: { card: "summary_large_image", title, description },
};

const subscriptionPageSchema = {
  "@context": "https://schema.org",
  "@type": "WebPage",
  name: title,
  description,
  url: "https://trademun.ir/subscription",
  about: {
    "@type": "Service",
    name: "اشتراک حرفه‌ای تریدمون و ربات معامله‌گر",
    provider: { "@type": "Organization", name: "تریدمون", url: "https://trademun.ir" },
  },
};

export default function SubscriptionLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(subscriptionPageSchema) }} />
      {children}
    </>
  );
}
