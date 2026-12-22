"use client";

import { useEffect, useRef, useState } from "react";
import { useAppStore } from "@/store/useAppStore";
import { sourceSupportsAnalysis, sourceSupportsPair } from "@/lib/sources";
import type { AnalyzeResponse } from "@/lib/types";
import { getToken } from "@/lib/auth";
import { handleAuthFailure, isAccessBlocked } from "@/lib/api";

// Prices are streamed independently. Analysis is candle-based, so one
// grouped refresh per minute is sufficient; backend per-timeframe TTLs prevent
// unnecessary recomputation for higher timeframes.
const ANALYSIS_REFRESH_MS = 60_000;
const VALID_TIMEFRAMES = new Set([
  "۱ دقیقه", "۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت", "روزانه",
]);

export function useDataLoop(enabled = true) {
  const ticker = useAppStore((state) => state.ticker);
  const tickerName = useAppStore((state) => state.tickerName);
  const source = useAppStore((state) => state.source);
  const timeframe = useAppStore((state) => state.timeframe);
  // Selecting a table row must not tear down an in-flight multi-timeframe stream.
  // A selection change is coalesced into an immediate refresh after the active stream.
  const timeframeRef = useRef(timeframe);
  const pendingRefreshRef = useRef(false);
  const refreshRef = useRef<((force?: boolean) => void) | null>(null);
  useEffect(() => {
    timeframeRef.current = timeframe;
    // Keep the active stream intact, but immediately request a fresh prioritized
    // analysis for the latest selected timeframe when that stream has completed.
    refreshRef.current?.(true);
  }, [timeframe]);
  const marketType = useAppStore((state) => state.marketType);
  const riskProfile = useAppStore((state) => state.riskProfile);
  const strategy = useAppStore((state) => state.strategy);
  const setTfData = useAppStore((state) => state.setTfData);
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
    if (
      !enabled ||
      !getToken() ||
      !ticker ||
      !sourceSupportsAnalysis(source) ||
      !sourceSupportsPair(source, ticker)
    ) return;

    let cancelled = false;

    const fetchStream = async (force = false) => {
      // 🔒 بدون ورود، یا وقتی اشتراک تمام شده، درخواست نفرست
      if (!getToken() || isAccessBlocked() || document.visibilityState !== "visible") return;
      if (cancelled) return;
      // Never overlap streams. A timeframe change is not dropped: coalesce
      // repeated selections into one refresh for the latest timeframe.
      if (fetchingRef.current) {
        if (force) pendingRefreshRef.current = true;
        return;
      }

      const controller = new AbortController();
      abortRef.current = controller;
      fetchingRef.current = true;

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
            ticker, source, timeframe: timeframeRef.current,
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
          if (done || cancelled) break;

          buffer += decoder.decode(value, { stream: true });
          // 🔴 پشتیبانی از \n\n و \r\n\r\n
          const lines = buffer.split(/\r?\n\r?\n/);
          buffer = lines.pop() || "";

          for (const line of lines) {
            const trimmed = line.trim();
            if (trimmed.startsWith("data: ")) {
              const dataStr = trimmed.slice(6).trim();
              if (dataStr === "[DONE]") {
                return; // خروج از کل تابع تا finally اجرا شود
              }
              try {
                const parsed = JSON.parse(dataStr);
                for (const [tf, value] of Object.entries(parsed)) {
                  if (!VALID_TIMEFRAMES.has(tf) || !value || typeof value !== "object") continue;
                  const data = value as AnalyzeResponse;
                  if (
                    data.ok !== true ||
                    data.ticker !== ticker ||
                    data.source !== source ||
                    data.timeframe !== tf ||
                    data.market_type !== marketType ||
                    data.risk_profile !== riskProfile ||
                    data.strategy !== strategy ||
                    data.analysis_available === false ||
                    !Number.isFinite(data.price) ||
                    data.price <= 0 ||
                    !Number.isFinite(data.confidence) ||
                    data.confidence < 0 ||
                    data.confidence > 100 ||
                    !["long", "short", "neutral"].includes(data.direction)
                  ) continue;
                  setTfData(tf, data);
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
        // فقط همان درخواستی که مالک قفل است می‌تواند آن را آزاد کند.
        // پاسخ دیررسِ درخواست لغوشده نباید قفل درخواست جدید را باز کند.
        if (abortRef.current === controller) {
          abortRef.current = null;
          fetchingRef.current = false;
          if (pendingRefreshRef.current && !cancelled) {
            pendingRefreshRef.current = false;
            window.setTimeout(() => {
              if (!cancelled) fetchStream();
            }, 0);
          }
        }
      }
    };

    refreshRef.current = fetchStream;
    fetchStream();
    const timerId = setInterval(fetchStream, ANALYSIS_REFRESH_MS);

    const handleVisibility = () => {
      if (document.visibilityState === "visible" && !cancelled) fetchStream();
    };
    document.addEventListener("visibilitychange", handleVisibility);

    return () => {
      cancelled = true;
      clearInterval(timerId);
      document.removeEventListener("visibilitychange", handleVisibility);
      const activeController = abortRef.current;
      activeController?.abort();
      pendingRefreshRef.current = false;
      if (refreshRef.current === fetchStream) refreshRef.current = null;
      if (abortRef.current === activeController) {
        abortRef.current = null;
        fetchingRef.current = false;
      }
    };
  }, [enabled, ticker, tickerName, source, marketType, riskProfile, strategy, setTfData, authVersion]);
}