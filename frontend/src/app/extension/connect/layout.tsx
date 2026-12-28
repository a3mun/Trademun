import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "اتصال افزونه تریدمون",
  robots: {
    index: false,
    follow: false,
    googleBot: { index: false, follow: false, noimageindex: true },
  },
};

export default function ExtensionConnectLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
