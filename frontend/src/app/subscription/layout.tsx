import type { Metadata } from "next";

const title = "خرید اشتراک تریدمون و ربات معامله‌گر";
const description = "قیمت و شرایط اشتراک حرفه‌ای تریدمون و اشتراک یک‌ماهه ربات معامله‌گر نوبیتکس؛ اشتراک ربات در حال حاضر با تخفیف ۱۰۰٪ رایگان است و برای فعال‌سازی به اشتراک حرفه‌ای نیاز دارد.";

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

const botOfferSchema = {
  "@context": "https://schema.org",
  "@type": "Product",
  name: "اشتراک یک‌ماهه ربات معامله‌گر تریدمون",
  description: "اشتراک ۳۰روزه ربات معامله‌گر نوبیتکس؛ قیمت مرجع ۵۵۰٬۰۰۰ تومان در ماه و در حال حاضر با تخفیف ۱۰۰٪ رایگان. فعال‌سازی و تمدید به اشتراک حرفه‌ای تریدمون نیاز دارد.",
  brand: { "@type": "Brand", name: "تریدمون" },
  offers: {
    "@type": "Offer",
    url: "https://trademun.ir/subscription",
    price: "0",
    priceCurrency: "IRR",
    availability: "https://schema.org/InStock",
  },
};

export default function SubscriptionLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(botOfferSchema) }} />
      {children}
    </>
  );
}
