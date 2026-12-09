"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { getToken, getUser } from "@/lib/auth";

type PriceAlert = {
  id: string;
  ticker: string;
  source: string;
  tickerName: string;
  condition: "above" | "below";
  targetPrice: number;
  createdAt: number;
};

const STORAGE_KEY = "trademun_price_alerts_v1";
const CHECK_INTERVAL_MS = 15_000;

function getAccountStorageKey() {
  const user = getUser();
  const identity = String(user?.id ?? user?.phone ?? "local");
  return `${STORAGE_KEY}:${identity}`;
}

export function PriceAlertMonitor() {
  const [alerts, setAlerts] = useState<PriceAlert[]>([]);
  const [storageKey, setStorageKey] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const loadAlerts = () => {
      setLoaded(false);
      const token = getToken();
      const user = getUser();
      if (!token || !user) {
        setAlerts([]);
        setStorageKey(null);
        setLoaded(true);
        return;
      }

      const key = getAccountStorageKey();
      setStorageKey(key);
      try {
        const raw = window.localStorage.getItem(key);
        const parsed = raw ? JSON.parse(raw) : [];
        const normalized: PriceAlert[] = [];
        const counts = new Map<string, number>();
        const symbols = new Set<string>();

        if (Array.isArray(parsed)) {
          for (const item of parsed) {
            if (!item || typeof item.id !== "string" || typeof item.ticker !== "string" ||
              typeof item.source !== "string" || (item.condition !== "above" && item.condition !== "below") ||
              !Number.isFinite(item.targetPrice) || item.targetPrice <= 0) continue;

            const symbol = item.ticker.toUpperCase();
            if (!user?.is_admin && !symbols.has(symbol) && symbols.size >= 5) continue;
            const count = counts.get(symbol) || 0;
            if (!user?.is_admin && count >= 2) continue;
            symbols.add(symbol);
            counts.set(symbol, count + 1);
            normalized.push(item as PriceAlert);
          }
        }
        setAlerts(normalized);
      } catch {
        setAlerts([]);
      } finally {
        setLoaded(true);
      }
    };

    loadAlerts();
    window.addEventListener("trademun-auth-changed", loadAlerts);
    window.addEventListener("storage", loadAlerts);
    window.addEventListener("trademun-price-alerts-changed", loadAlerts);
    return () => {
      window.removeEventListener("trademun-auth-changed", loadAlerts);
      window.removeEventListener("storage", loadAlerts);
      window.removeEventListener("trademun-price-alerts-changed", loadAlerts);
    };
  }, []);

  useEffect(() => {
    if (!loaded || !storageKey) return;
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(alerts));
    } catch {
      setNotice("ذخیره هشدارهای قیمت در این مرورگر امکان‌پذیر نیست.");
    }
  }, [alerts, loaded, storageKey]);

  useEffect(() => {
    if (!notice) return;
    const timeout = window.setTimeout(() => setNotice(""), 6000);
    return () => window.clearTimeout(timeout);
  }, [notice]);

  useEffect(() => {
    if (!loaded || !storageKey || !alerts.length) return;
    let active = true;
    let checking = false;

    const checkAlerts = async () => {
      if (!active || checking || !getToken()) return;
      checking = true;
      try {
        const pairs = new Map<string, { ticker: string; source: string }>();
        for (const alert of alerts) {
          const key = `${alert.ticker.toUpperCase()}|${alert.source}`;
          pairs.set(key, { ticker: alert.ticker, source: alert.source });
        }

        const quotes = await Promise.all(
          Array.from(pairs.entries()).map(async ([key, pair]) => {
            try {
              const response = await api.get("/analyze/quote", { params: pair });
              const price = Number(response.data?.price);
              return Number.isFinite(price) && price > 0 ? [key, price] as const : null;
            } catch {
              return null;
            }
          }),
        );

        if (!active) return;
        const quoteMap = new Map(quotes.filter((item): item is readonly [string, number] => item !== null));
        const triggered = alerts.filter((alert) => {
          const price = quoteMap.get(`${alert.ticker.toUpperCase()}|${alert.source}`);
          if (price == null) return false;
          return alert.condition === "above" ? price >= alert.targetPrice : price <= alert.targetPrice;
        });

        if (!triggered.length) return;
        const persistedResults = await Promise.allSettled(triggered.map((alert) => {
          const triggeredPrice = quoteMap.get(`${alert.ticker.toUpperCase()}|${alert.source}`) || alert.targetPrice;
          return api.post("/notifications/price-alert", {
            alert_id: alert.id,
            ticker: alert.ticker,
            ticker_name: alert.tickerName || alert.ticker,
            source: alert.source,
            condition: alert.condition,
            target_price: alert.targetPrice,
            triggered_price: triggeredPrice,
          });
        }));
        const persistedAlerts = triggered.filter((_, index) => persistedResults[index].status === "fulfilled");
        if (!persistedAlerts.length) {
          setNotice("هشدار فعال شد، اما ثبت آن در مرکز اعلان‌ها انجام نشد؛ هشدار همچنان فعال می‌ماند.");
          return;
        }

        const ids = new Set(persistedAlerts.map((alert) => alert.id));
        const remainingAlerts = alerts.filter((alert) => !ids.has(alert.id));
        setAlerts(remainingAlerts);
        try {
          window.localStorage.setItem(storageKey, JSON.stringify(remainingAlerts));
          window.dispatchEvent(new Event("trademun-price-alerts-changed"));
        } catch {
          // رویداد سمت سرور ثبت شده است؛ خطای ذخیره محلی نباید اعلان را حذف کند.
        }

        const message = persistedAlerts.map((alert) => {
          const price = quoteMap.get(`${alert.ticker.toUpperCase()}|${alert.source}`) || alert.targetPrice;
          return `${alert.tickerName || alert.ticker}: ${new Intl.NumberFormat("en-US", { maximumFractionDigits: 8 }).format(price)}`;
        }).join(" | ");
        setNotice(`هشدار قیمت فعال شد: ${message}`);

        if ("Notification" in window && Notification.permission === "granted") {
          try {
            new Notification("هشدار قیمت تریدمون", {
              body: message,
              icon: "/icon-192.png",
              tag: `trademun-price-alert-${Date.now()}`,
            });
          } catch {
            // اعلان مرکز و اعلان درون صفحه مستقل از اعلان سیستم هستند.
          }
        }
      } finally {
        checking = false;
      }
    };

    void checkAlerts();
    const interval = window.setInterval(() => void checkAlerts(), CHECK_INTERVAL_MS);
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") void checkAlerts();
    };
    document.addEventListener("visibilitychange", onVisibilityChange);

    return () => {
      active = false;
      window.clearInterval(interval);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [alerts, loaded, storageKey]);

  if (!notice) return null;
  return (
    <div role="status" aria-live="polite" className="fixed bottom-20 left-4 z-[95] max-w-[min(90vw,28rem)] rounded-xl border border-[#d6ad60]/25 bg-[#051118] px-4 py-3 text-xs leading-6 text-slate-200 shadow-xl">
      {notice}
    </div>
  );
}
