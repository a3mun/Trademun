"use client";

import { useEffect, useRef, useState } from "react";
import { useAppStore } from "@/store/useAppStore";
import { sourceSupportsPair } from "@/lib/sources";
import type { AnalyzeResponse } from "@/lib/types";
import { getToken } from "@/lib/auth";
import { handleAuthFailure, isAccessBlocked } from "@/lib/api";
import { STRATEGY_TIMEFRAMES } from "@/lib/thresholds";

const POLL_BY_TF: Record<string, number> = {
  "۱ دقیقه": 10_000, "۵ دقیقه": 15_000, "۱۵ دقیقه": 20_000,
  "۳۰ دقیقه": 30_000, "۱ ساعت": 45_000, "روزانه": 60_000,
};

export function useDataLoop(enabled: boolean) {
  const { ticker, tickerName, source, timeframe, marketType, riskProfile, strategy, setTfData, getTfData } = useAppStore();
  const fetchingRef = useRef(false);
  const authTokenRef = useRef<string | null>(null);
  const [authVersion, setAuthVersion] = useState(0);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    authTokenRef.current = getToken();
    const handleAuthChanged = () => {
      const nextToken = getToken();
      if (nextToken !== authTokenRef.current) {
        authTokenRef.current = nextToken;
        setAuthVersion((value) => value + 1);
      }
    };
    const handleStorage = (event: StorageEvent) => {
      if (event.key === "trademun_token" || event.key === null) handleAuthChanged();
    };
    window.addEventListener("trademun-auth-changed", handleAuthChanged);
    window.addEventListener("storage", handleStorage);
    return () => {
      window.removeEventListener("trademun-auth-changed", handleAuthChanged);
      window.removeEventListener("storage", handleStorage);
    };
  }, []);

  useEffect(() => {
    if (!enabled || !getToken() || !ticker || !sourceSupportsPair(source, ticker)) return;

    let cancelled = false;

    const fetchStream = async () => {
      // 🔒 بدون ورود، یا وقتی اشتراک تمام شده، درخواست نفرست
      if (!getToken() || isAccessBlocked()) return;
      // Do not abort healthy analysis streams on polling/visibility ticks.
      // Dependency changes still abort through the effect cleanup below.
      if (fetchingRef.current || cancelled) return;

      const controller = new AbortController();
      abortRef.current = controller;
      fetchingRef.current = true;
      const reqTicker = ticker, reqSource = source, reqTimeframe = timeframe, reqMarketType = marketType, reqRiskProfile = riskProfile, reqStrategy = strategy;
      
      // 🔴 timeout سخت — برای tsetmc کمی کوتاه‌تر
      const timeoutMs = source === "tsetmc" ? 15_000 : 25_000;
      const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

      try {
        const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
        const token = getToken();
        const response = await fetch(`${apiUrl}/analyze/multi-stream`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
          },
          signal: controller.signal,
          body: JSON.stringify({
            ticker, source, timeframe,
            market_type: marketType, risk_profile: riskProfile,
            strategy, ticker_name: tickerName,
          }),
        });

        if (!response.ok) {
          if (response.status === 401 || response.status === 403) {
            let detail: unknown;
            try {
              detail = (await response.clone().json())?.detail;
            } catch {
              /* پاسخ JSON نبود */
            }
            if (cancelled) return;
            handleAuthFailure(response.status, detail);
          }
          throw new Error(`HTTP ${response.status}`);
        }
        if (!response.body) throw new Error("No stream body");

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done || cancelled) {
            if (cancelled) await reader.cancel().catch(() => {});
            break;
          }

          buffer += decoder.decode(value, { stream: true });
          // 🔴 پشتیبانی از \n\n و \r\n\r\n
          const lines = buffer.split(/\r?\n\r?\n/);
          buffer = lines.pop() || "";

          for (const line of lines) {
            const trimmed = line.trim();
            if (trimmed.startsWith("data: ")) {
              const dataStr = trimmed.slice(6).trim();
              if (dataStr === "[DONE]") {
                await reader.cancel().catch(() => {});
                return; // خروج از کل تابع تا finally اجرا شود
              }
              try {
                const parsed = JSON.parse(dataStr);
                for (const [tf, data] of Object.entries(parsed)) {
                  if (cancelled) break;
                  const cacheKey = `${reqTicker}|${reqSource}|${tf}|${reqMarketType}|${reqRiskProfile}|${reqStrategy}|priority=${reqTimeframe}`;
                  const update = data as AnalyzeResponse & { __partial_update?: boolean };
                  if (update.__partial_update) {
                    const existing = getTfData(tf, 300_000);
                    if (!existing) continue;
                    const patch = Object.fromEntries(
                      Object.entries(update).filter(([key]) => key !== "__partial_update")
                    ) as Partial<AnalyzeResponse>;
                    setTfData(tf, { ...existing, ...patch }, cacheKey);
                  } else {
                    setTfData(tf, update, cacheKey);
                  }
                }
              } catch {}
            }
          }
        }
      } catch (err) {
        const e = err as Error;
        if (e?.name === "AbortError") {
          console.debug("[useDataLoop] abort (timeout/cleanup)");
        } else if (e?.message?.includes("Failed to fetch")) {
          console.debug("[useDataLoop] network interrupted");
        } else {
          console.warn("[useDataLoop] stream failed:", err);
        }
      } finally {
        clearTimeout(timeoutId);
        // 🔴 همیشه قفل را آزاد کن
        if (abortRef.current === controller) { abortRef.current = null; fetchingRef.current = false; }
      }
    };

    const interval = POLL_BY_TF[timeframe] || 20_000;
    const strategyTimeframes = STRATEGY_TIMEFRAMES[strategy as keyof typeof STRATEGY_TIMEFRAMES] ?? STRATEGY_TIMEFRAMES.swing;
    const hasFreshStrategyCache = strategyTimeframes.every((tf) => getTfData(tf, 9_000) !== null);
    // Returning to a recently viewed market should reuse its complete cache instead
    // of immediately repeating the same multi-timeframe request.
    const debounceTimer = hasFreshStrategyCache ? null : setTimeout(fetchStream, 180);
    const timerId = setInterval(() => {
      if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
      fetchStream();
    }, interval);

    const handleVisibility = () => {
      if (document.visibilityState === "visible" && !cancelled) fetchStream();
    };
    document.addEventListener("visibilitychange", handleVisibility);

    return () => {
      cancelled = true;
      clearInterval(timerId);
      if (debounceTimer !== null) clearTimeout(debounceTimer);
      document.removeEventListener("visibilitychange", handleVisibility);
      abortRef.current?.abort();
      abortRef.current = null;
      fetchingRef.current = false;
    };
  }, [enabled, ticker, tickerName, source, timeframe, marketType, riskProfile, strategy, setTfData, getTfData, authVersion]);
}
