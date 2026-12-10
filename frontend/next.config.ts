import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: false,
  output: "standalone",
  allowedDevOrigins: ["192.168.1.7"],

  experimental: {
    optimizePackageImports: [
      "lucide-react",
      "framer-motion",
      "recharts",
      "@radix-ui/react-icons",
    ],
  },

  compress: true,

  compiler: {
    removeConsole: process.env.NODE_ENV === "production",
  },

  // ParsHost CDN: cache public page shells and static assets only.
  async headers() {
    return [
      {
        source: "/_next/static/:path*",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=31536000, s-maxage=31536000, immutable",
          },
        ],
      },
      {
        source: "/sw.js",
        headers: [
          {
            key: "Cache-Control",
            value: "no-cache, no-store, must-revalidate",
          },
        ],
      },
      ...["/about", "/faq", "/contact", "/extension/guide"].map((source) => ({
        source,
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=0, s-maxage=300, stale-while-revalidate=3600",
          },
          {
            key: "CDN-Cache-Control",
            value: "public, max-age=300, stale-while-revalidate=3600",
          },
        ],
      })),
      {
        source: "/",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=0, s-maxage=300, stale-while-revalidate=3600",
          },
          {
            key: "CDN-Cache-Control",
            value: "public, max-age=300, stale-while-revalidate=3600",
          },
          {
            key: "Surrogate-Control",
            value: "max-age=300, stale-while-revalidate=3600",
          },
        ],
      },
      ...[
        "/fonts/:path*",
        "/images/:path*",
        "/icons/:path*",
        "/crypto-icons/:path*",
        "/logos/:path*",
      ].map((source) => ({
        source,
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=86400, s-maxage=604800, stale-while-revalidate=86400",
          },
        ],
      })),
      ...[
        "/og-image.jpg",
        "/favicon.ico",
        "/manifest.json",
        "/icon-148.png",
        "/icon-192.png",
        "/icon-512-login.png",
        "/icon-512-pwa.png",
        "/icon-512.png",
        "/file.svg",
        "/globe.svg",
        "/next.svg",
        "/vercel.svg",
        "/window.svg",
      ].map((source) => ({
        source,
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=86400, s-maxage=604800, stale-while-revalidate=86400",
          },
        ],
      })),
      ...[
        "/login",
        "/dashboard",
        "/dashboard/:path*",
        "/admin",
        "/admin/:path*",
        "/subscription",
        "/subscription/:path*",
        "/payment-result",
      ].map((source) => ({
        source,
        headers: [
          {
            key: "Cache-Control",
            value: "private, no-store, max-age=0, must-revalidate",
          },
        ],
      })),
    ];
  },
};

export default nextConfig;
