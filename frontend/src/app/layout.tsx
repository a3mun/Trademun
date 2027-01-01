import type { Metadata, Viewport } from "next";
import { Vazirmatn, Lalezar } from "next/font/google";
import { TooltipProvider } from "@/components/ui/tooltip";
import { WebSocketProvider } from "@/lib/hooks/useWebSocket";
import { SignalDataProvider } from "@/hooks/useSignalData";
import "./globals.css";
import { BottomNav } from "@/components/ui/bottom-nav";
import { MaintenanceGuard } from "@/components/layout/MaintenanceGuard";
import { PageViewTracker } from "@/components/analytics/PageViewTracker";
import { PriceAlertMonitor } from "@/components/signal/PriceAlertMonitor";
import { PWAServiceWorker } from "@/components/layout/PWAServiceWorker";
import { NavigationProgress } from "@/components/layout/NavigationProgress";

const vazirmatn = Vazirmatn({
  subsets: ["arabic", "latin"],
  variable: "--font-vazirmatn",
  display: "swap",
  weight: ["400", "500", "700", "900"],
});

const lalezar = Lalezar({
  subsets: ["arabic", "latin"],
  variable: "--font-lalezar",
  display: "swap",
  weight: "400",
});

const SITE_URL = "https://trademun.ir";
const OG_IMAGE = `${SITE_URL}/og-image.jpg`;

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),

  title: {
    default: "تریدمون | تحلیل هوشمند بازارهای مالی",
    template: "%s | تریدمون",
  },
  description:
    "تریدمون پلتفرم پایش و تحلیل بازارهای مالی است؛ قیمت‌های لحظه‌ای، مقایسه صرافی‌ها و ابزارهای عمومی بدون ورود در دسترس‌اند و تحلیل‌ها، سیگنال‌ها، مدیریت ریسک، معاملات آزمایشی (دمو) و ربات معامله‌گر نوبیتکس پس از ورود و با دسترسی مناسب ارائه می‌شوند.",
  keywords: [
    "تریدمون",
    "Trademun",
    "تحلیل بازارهای مالی",
    "سیگنال ارز دیجیتال",
    "ربات معامله‌گر نوبیتکس",
    "معاملات آزمایشی",
    "معامله دمو",
    "مدیریت ریسک",
    "مقایسه قیمت صرافی‌ها",
    "تحلیل طلا و فارکس",
    "بورس تهران",
  ],
  applicationName: "تریدمون",
  authors: [{ name: "Trademun" }],
  creator: "Trademun",
  publisher: "Trademun",

  // Canonical را در metadata هر صفحه تعیین کنید؛ canonical سراسری باعث
  // می‌شود همه صفحات به صفحه اصلی canonical شوند.
  openGraph: {
    type: "website",
    locale: "fa_IR",
    siteName: "تریدمون",
    title: "تریدمون | تحلیل هوشمند بازارهای مالی",
    description:
      "قیمت لحظه‌ای و ابزارهای عمومی بازار بدون ورود؛ تحلیل و سیگنال اختصاصی پس از ورود به تریدمون.",
    images: [
      {
        url: OG_IMAGE,
        width: 1200,
        height: 630,
        alt: "تریدمون؛ تحلیل هوشمند بازارهای مالی",
      },
    ],
  },

  twitter: {
    card: "summary_large_image",
    title: "تریدمون | تحلیل هوشمند بازارهای مالی",
    description:
      "قیمت لحظه‌ای بازار و ابزارهای عمومی تریدمون؛ تحلیل اختصاصی با ورود به حساب کاربری.",
    images: [OG_IMAGE],
  },

  manifest: "/manifest.json",
  appleWebApp: {
    capable: true,
    statusBarStyle: "black-translucent",
    title: "Trademun",
  },
  icons: {
    icon: "/icon-148.png",
    apple: "/icon-148.png",
  },

  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
      "max-video-preview": -1,
      "max-image-preview": "large",
      "max-snippet": -1,
    },
  },
};

export const viewport: Viewport = {
  themeColor: "#0a0e1a",
  width: "device-width",
  initialScale: 1,
  // بزرگ‌نمایی را برای دسترس‌پذیری کاربران غیرفعال نکنید.
  userScalable: true,
};

const structuredData = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "Organization",
      "@id": `${SITE_URL}/#organization`,
      name: "تریدمون",
      alternateName: "Trademun",
      url: SITE_URL,
      logo: {
        "@type": "ImageObject",
        url: `${SITE_URL}/icon-148.png`,
      },
    },
    {
      "@type": "WebSite",
      "@id": `${SITE_URL}/#website`,
      url: SITE_URL,
      name: "تریدمون",
      alternateName: "Trademun",
      inLanguage: "fa-IR",
      publisher: { "@id": `${SITE_URL}/#organization` },
    },
    {
      "@type": "WebApplication",
      "@id": `${SITE_URL}/#webapp`,
      name: "تریدمون",
      alternateName: "Trademun",
      url: SITE_URL,
      applicationCategory: "FinanceApplication",
      operatingSystem: "Web",
      inLanguage: "fa-IR",
      description: "پلتفرم پایش و تحلیل بازارهای رمزارز، فارکس، طلا و بورس تهران با قیمت لحظه‌ای و ابزارهای بررسی بازار.",
      featureList: [
        "پایش قیمت لحظه‌ای بازارهای مالی",
        "مقایسه قیمت صرافی‌ها",
        "نمایش عمق بازار",
        "نمایش شاخص ترس و طمع",
        "بررسی سطوح حمایت و مقاومت",
        "تحلیل و سیگنال اختصاصی برای کاربران دارای دسترسی",
        "ربات معامله‌گر نوبیتکس با پشتیبانی از معاملات آزمایشی (دمو) و کنترل کاربر",
        "جدول چندتایم‌فریمی و مدیریت ریسک معاملات",
      ],
      publisher: { "@id": `${SITE_URL}/#organization` },
    },
  ],
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="fa"
      dir="rtl"
      className={`dark ${vazirmatn.variable} ${lalezar.variable}`}
      data-theme="dark"
      suppressHydrationWarning
    >
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html:
              'try{var isBlog=location.pathname.indexOf("/blog")===0;var key=isBlog?"trademun-blog-theme":"trademun-theme";var def=isBlog?"light":"dark";var t=localStorage.getItem(key);if(t!=="light"&&t!=="dark"){t=def;}document.documentElement.setAttribute("data-theme",t);document.documentElement.classList.toggle("light",t==="light");document.documentElement.classList.toggle("dark",t==="dark");}catch(e){document.documentElement.setAttribute("data-theme","dark");}',
          }}
        />
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredData) }}
        />
      </head>
      <body className="font-sans antialiased bg-background text-foreground">
        <NavigationProgress />
        <div className="relative z-10 min-h-screen">
          <MaintenanceGuard>
            <WebSocketProvider>
              <SignalDataProvider>
                <TooltipProvider>
                  {children}
                  <PageViewTracker />
                  <BottomNav />
                  <PriceAlertMonitor />
                  <PWAServiceWorker />
                </TooltipProvider>
              </SignalDataProvider>
            </WebSocketProvider>
          </MaintenanceGuard>
        </div>
      </body>
    </html>
  );
}
