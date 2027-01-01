import type { MetadataRoute } from "next";

const SITE_URL = "https://trademun.ir";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      {
        userAgent: "*",
        // Disallow /api/, /dashboard, and /admin while keeping all public pages including /login and static assets crawlable and indexable.
        allow: [
          "/",
          "/login",
          "/about",
          "/contact",
          "/faq",
          "/subscription",
          "/extension/guide",
          "/trading-bot",
          "/blog",
          "/_next/static/",
        ],
        disallow: ["/api/", "/dashboard", "/admin"],
      },
    ],
    sitemap: `${SITE_URL}/sitemap.xml`,
    host: SITE_URL,
  };
}
