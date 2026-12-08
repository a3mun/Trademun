"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";

export function PageViewTracker() {
  const pathname = usePathname();

  useEffect(() => {
    if (!pathname || pathname.startsWith("/admin")) return;

    const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
    fetch(apiUrl + "/analytics/page-view", {
      method: "POST",
      keepalive: true,
      cache: "no-store",
    }).catch(() => {
      // Analytics must never interrupt page navigation or user workflows.
    });
  }, [pathname]);

  return null;
}
