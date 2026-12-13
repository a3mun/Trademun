import type { MetadataRoute } from "next";

const SITE_URL = "https://trademun.ir";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      {
        userAgent: "*",
        // صفحات دارای noindex باید قابل خزش بمانند تا موتور جست‌وجو دستور را بخواند.
        // اطلاعات خصوصی با احراز هویت محافظت می‌شوند، نه با robots.txt.
        allow: ["/", "/login", "/about", "/contact", "/faq", "/subscription", "/extension/guide", "/dashboard/trading-bot"],
        disallow: ["/api/"],
      },
    ],
    sitemap: `${SITE_URL}/sitemap.xml`,
    host: SITE_URL,
  };
}
