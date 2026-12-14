import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "داشبورد کاربری",
  // Keep private account pages out of search while allowing crawlers to follow public links.
  robots: {
    index: false,
    follow: true,
    googleBot: { index: false, follow: true },
  },
};

export default function DashboardLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
