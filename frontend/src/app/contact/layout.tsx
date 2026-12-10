import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "تماس با ما",
  description: "راه‌های ارتباط با تیم تریدمون، دریافت پشتیبانی و پیگیری پرسش‌های مربوط به حساب و اشتراک.",
  alternates: { canonical: "/contact" },
  openGraph: { title: "تماس با تریدمون", description: "راه‌های ارتباط و پشتیبانی تریدمون.", url: "/contact", type: "website" },
};

export default function ContactLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
