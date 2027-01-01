import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "سرویس موقتاً در دسترس نیست | تریدمون",
  robots: {
    index: false,
    follow: false,
    googleBot: { index: false, follow: false, noimageindex: true },
  },
};

export default function MaintenanceLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
