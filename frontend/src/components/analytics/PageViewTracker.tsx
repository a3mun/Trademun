"use client";

import { useEffect, useRef } from "react";
import { usePathname } from "next/navigation";
import { getToken, getUser } from "@/lib/auth";

export function PageViewTracker() {
  const pathname = usePathname();
  const lastTrackedPath = useRef<string | null>(null);

  useEffect(() => {
    if (!pathname || pathname.startsWith("/admin") || lastTrackedPath.current === pathname) return;
    lastTrackedPath.current = pathname;

    const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
    fetch(apiUrl + "/analytics/page-view", {
      method: "POST",
      keepalive: true,
      cache: "no-store",
    }).catch(() => {
      // Analytics must never interrupt page navigation or user workflows.
    });
  }, [pathname]);

  useEffect(() => {
    const checkDailyPresence = () => {
      const token = getToken();
      const user = getUser();
      if (!token || !user) return;

      const identity = user.id ?? user.phone;
      if (identity === undefined || identity === null) return;
      const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

      const parts = new Intl.DateTimeFormat("en-US", {
        timeZone: "Asia/Tehran",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
      }).formatToParts(new Date());
      const part = (type: string) => parts.find((item) => item.type === type)?.value ?? "";
      const tehranDate = `${part("year")}-${part("month")}-${part("day")}`;
      const key = `trademun_presence_${identity}`;

      try {
        const marker = localStorage.getItem(key);
        if (marker === `done:${tehranDate}`) return;
        if (marker?.startsWith(`pending:${tehranDate}:`)) {
          const startedAt = Number(marker.split(":")[2]);
          if (Number.isFinite(startedAt) && Date.now() - startedAt < 60_000) return;
        }
        localStorage.setItem(key, `pending:${tehranDate}:${Date.now()}`);
      } catch {
        return;
      }

      fetch(apiUrl + "/auth/me", {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      }).then((response) => {
        if (!response.ok) throw new Error("presence_check_failed");
        localStorage.setItem(key, `done:${tehranDate}`);
      }).catch(() => {
        try { localStorage.removeItem(key); } catch { /* ignore storage errors */ }
      });
    };

    checkDailyPresence();
    window.addEventListener("trademun-auth-changed", checkDailyPresence);
    return () => window.removeEventListener("trademun-auth-changed", checkDailyPresence);
  }, [pathname]);

  return null;
}
