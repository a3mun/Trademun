import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "راهنمای افزونه کروم تریدمون",
  description:
    "راهنمای نصب، اتصال و استفاده از افزونه کروم تریدمون برای پایش و تحلیل XAU/USD در دریا گلد و آلفا گلد.",
  alternates: { canonical: "/extension/guide" },
  openGraph: {
    title: "راهنمای افزونه کروم تریدمون",
    description:
      "آموزش نصب و استفاده از افزونه کروم تریدمون برای پایش بازار طلا.",
    url: "/extension/guide",
    type: "article",
  },
};

export default function ExtensionGuideLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
