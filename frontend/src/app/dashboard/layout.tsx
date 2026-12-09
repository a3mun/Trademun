import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "داشبورد کاربری",
  robots: { index: false, follow: false },
};

export default function DashboardLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
