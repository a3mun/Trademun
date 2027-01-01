import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "داشبورد کاربری",
  // Keep private account pages out of search engines.
  robots: {
    index: false,
    follow: false,
    googleBot: { index: false, follow: false },
  },
};

export default function DashboardLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
