"use client";

/**
 * SignalCard — کارت سیگنال (نسخه نهایی · UI Overhaul)
 * ============================================================
 * 🔴 تغییرات:
 *   • حذف پیام‌های شلوغ (هزینه، زمان بازار، رای‌گیری رنگی)
 *   • بج‌های مینیمال و تک‌رنگ
 *   • استفاده از min-h برای جلوگیری از پرش در صورت وجود پیام هشدار
 *   • حفظ ارتفاع پایه با flex-1
 */

import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import {
  Target, Shield, Percent, Star, AlertTriangle, Share2, Loader2,
} from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { api } from "@/lib/api";
import { useAppStore } from "@/store/useAppStore";
import { useAnalysisCapability } from "@/lib/hooks/useAnalysisCapability";
import { useWebSocket } from "@/lib/hooks/useWebSocket";
import { SOURCE_BY_KEY, sourceSupportsAnalysis, sourceSupportsPair } from "@/lib/sources";
import { AnalysisUnavailable } from "@/components/signal/AnalysisUnavailable";
import { Sparkline } from "@/components/ui/sparkline";
import { CryptoIcon } from "@/components/ui/crypto-icon";
import { PriceAlertButton } from "@/components/signal/PriceAlertButton";
import type { AnalyzeResponse } from "@/lib/types";
import { CopyableNumber } from "@/components/ui/copyable-number";
import { getConfidenceLevel, isSignalActive } from "@/lib/thresholds";
import { formatNumber } from "@/lib/display";

// ═══════════════════════════════════════════════════════════
// ثابت‌های استایل
// ═══════════════════════════════════════════════════════════
function getSignalPillStyle(direction: string, confLevel: string, isActive: boolean, statusText: string) {
  if (direction === "neutral") {
    return "border-transparent bg-transparent text-muted-foreground/30";
  }

  const isLong = direction === "long";

  // 🔴 حالت دور (خیلی کم‌رنگ)
  if (statusText === "دور") {
    return isLong 
      ? "border-green-500/10 bg-transparent text-green-400/20" 
      : "border-red-500/10 bg-transparent text-red-400/20";
  }

  // 🔴 حالت در حال تشکیل (کم‌رنگ‌تر از فعال)
  if (statusText === "در حال تشکیل") {
    return isLong 
      ? "border-green-500/20 bg-transparent text-green-400/30" 
      : "border-red-500/20 bg-transparent text-red-400/30";
  }

  // 🔴 حالت فعال (پررنگ)
  if (isActive) {
    switch (confLevel) {
      case "golden":
        return "border-[#d6ad60] bg-[#d6ad60]/10 text-[#d6ad60]";
      case "strong":
        return isLong ? "border-green-500/40 bg-green-500/5 text-green-400/90" : "border-red-500/40 bg-red-500/5 text-red-400/90";
      case "normal":
        return isLong ? "border-green-500/30 bg-green-500/5 text-green-400/70" : "border-red-500/30 bg-red-500/5 text-red-400/70";
      case "weak":
        return isLong ? "border-green-500/20 bg-transparent text-green-400/50" : "border-red-500/20 bg-transparent text-red-400/50";
      default:
        return "border-transparent bg-transparent text-muted-foreground/50";
    }
  }

  return "border-transparent bg-transparent text-muted-foreground/50";
}

function playGoldenBeep() {
  try {
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const now = ctx.currentTime;
    const notes = [523.25, 659.25, 783.99];
    notes.forEach((freq, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      const startAt = now + i * 0.12;
      gain.gain.setValueAtTime(0, startAt);
      gain.gain.linearRampToValueAtTime(0.06, startAt + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, startAt + 0.15);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(startAt);
      osc.stop(startAt + 0.18);
    });
    setTimeout(() => ctx.close().catch(() => {}), 1000);
  } catch (e) {
    console.debug("[Audio] beep failed:", e);
  }
}

const TRAP_LABELS: Record<string, string> = {
  bull_trap: "تله صعودی", bear_trap: "تله نزولی", fake_breakout: "شکست جعلی", exhaustion: "خستگی روند",
};

const TF_TO_SHORT: Record<string, string> = {
  "۱ دقیقه": "1m", "۵ دقیقه": "5m", "۱۵ دقیقه": "15m", "۳۰ دقیقه": "30m", "۱ ساعت": "1h", "روزانه": "1d",
};

function tfShort(tf: string): string { return TF_TO_SHORT[tf] || tf; }

function matchesAnalysisRequest(
  data: AnalyzeResponse,
  expected: {
    ticker: string;
    source: string;
    timeframe: string;
    marketType: string;
    riskProfile: string;
    strategy: string;
  },
): boolean {
  return (
    data?.ok === true &&
    data.ticker === expected.ticker &&
    data.source === expected.source &&
    data.timeframe === expected.timeframe &&
    data.market_type === expected.marketType &&
    data.risk_profile === expected.riskProfile &&
    data.strategy === expected.strategy &&
    data.analysis_available !== false &&
    Number.isFinite(data.price) &&
    data.price > 0 &&
    Number.isFinite(data.confidence) &&
    data.confidence >= 0 &&
    data.confidence <= 100 &&
    ["long", "short", "neutral"].includes(data.direction)
  );
}

// 🔴 تابع ترجمه سیگنال‌ها به فارسی
function translateSignal(signal: string) {
  if (!signal) return "";
  return signal
    .replace(/LONG/g, "خرید")
    .replace(/SHORT/g, "فروش")
    .replace(/ضعیف/g, "Weak")
    .replace(/قوی/g, "Strong");
}

function getEnglishSignal(signal: string) {
  if (!signal) return "";
  return signal
    .replace(/LONG/g, "LONG")
    .replace(/SHORT/g, "SHORT")
    .replace(/خرید/g, "LONG")
    .replace(/فروش/g, "SHORT")
    .replace(/ضعیف/g, "Weak")
    .replace(/قوی/g, "Strong");
}

// ═══════════════════════════════════════════════════════════
// کامپوننت
// ═══════════════════════════════════════════════════════════
export function SignalCard() {
  const ticker = useAppStore((state) => state.ticker);
  const tickerName = useAppStore((state) => state.tickerName);
  const source = useAppStore((state) => state.source);
  const timeframe = useAppStore((state) => state.timeframe);
  const marketType = useAppStore((state) => state.marketType);
  const riskProfile = useAppStore((state) => state.riskProfile);
  const strategy = useAppStore((state) => state.strategy);
  const watchlist = useAppStore((state) => state.watchlist);
  const addToWatchlist = useAppStore((state) => state.addToWatchlist);
  const removeFromWatchlist = useAppStore((state) => state.removeFromWatchlist);
  const getTfData = useAppStore((state) => state.getTfData);
  const setTfData = useAppStore((state) => state.setTfData);

  const capability = useAnalysisCapability(source);
  const sourceLabel = SOURCE_BY_KEY[source]?.label;
  const isTabdealSource = source === "tabdeal" || sourceLabel === "تبدیل";
  const isWallexSource = source === "wallex" || sourceLabel === "والکس";
  const { quote, orderbook, status: wsStatus } = useWebSocket();

  // Subscribe only to this timeframe's entry; other timeframe updates
  // are consumed by TFTable and should not rerender the signal card.
  const currentTfEntry = useAppStore((state) => state.tfDataCache[state.timeframe] || null);

  const isSourceAnalysisUnsupported =
    !sourceSupportsAnalysis(source) || isTabdealSource ||
    (isWallexSource && !["۱ ساعت", "روزانه"].includes(timeframe));
  const data: AnalyzeResponse | null = isSourceAnalysisUnsupported || !currentTfEntry ? null : getTfData(timeframe);

  const [retryKey, setRetryKey] = useState(0);
  const [analysisRequestState, setAnalysisRequestState] = useState<{
    key: string;
    status: "success" | "error";
    error: string | null;
  } | null>(null);
  const analysisRequestKey = JSON.stringify([
    ticker, source, timeframe, marketType, riskProfile, strategy, tickerName, retryKey,
  ]);
  const canRequestAnalysis = Boolean(ticker) &&
    (sourceSupportsPair(source, ticker) || source === "tsetmc") &&
    !isSourceAnalysisUnsupported;
  const currentAnalysisRequest = analysisRequestState?.key === analysisRequestKey
    ? analysisRequestState
    : null;
  const loading = canRequestAnalysis && !data &&
    currentAnalysisRequest?.status !== "error" && currentAnalysisRequest?.status !== "success";
  const error = !data && currentAnalysisRequest?.status === "error"
    ? currentAnalysisRequest.error
    : null;
  const [sharing, setSharing] = useState(false);
  const [priceFlash, setPriceFlash] = useState<"up" | "down" | null>(null);
  const [bidFlash, setBidFlash] = useState<"up" | "down" | null>(null);
  const [askFlash, setAskFlash] = useState<"up" | "down" | null>(null);
  const [polledQuoteState, setPolledQuoteState] = useState<{
    key: string;
    price: number;
    receivedAt: number;
    isStale: boolean;
    priceType: string | null;
    marketStatus: string | null;
  } | null>(null);
  const quoteKey = JSON.stringify([source, ticker]);
  const polledQuote = polledQuoteState?.key === quoteKey ? polledQuoteState : null;
  const [brentPrice, setBrentPrice] = useState<number | null>(null);
  const sparklineKey = JSON.stringify([
    ticker, source, timeframe, strategy, capability.planned, isSourceAnalysisUnsupported,
  ]);
  const [sparklineState, setSparklineState] = useState<{ key: string; series: number[] } | null>(null);
  const sparklineSeries = sparklineState?.key === sparklineKey ? sparklineState.series : [];
  const [now, setNow] = useState<Date>(() => new Date());

  const prevPriceRef = useRef<number | null>(null);
  const prevBidRef = useRef<number | null>(null);
  const prevAskRef = useRef<number | null>(null);
  const cardRef = useRef<HTMLDivElement>(null);
  const lastGoldenKeyRef = useRef<string>("");
  const [lastKnownPriceState, setLastKnownPriceState] = useState<{ key: string; price: number } | null>(null);

  // ═══ fetch تحلیل ═══
  useEffect(() => {
    if (!canRequestAnalysis || getTfData(timeframe)) return;

    let cancelled = false;
    const waitMs = source === "tsetmc" ? 15_000 : 30_000;
    const timeoutId = window.setTimeout(() => {
      if (cancelled) return;
      setAnalysisRequestState({
        key: analysisRequestKey,
        status: "error",
        error: source === "tsetmc"
          ? "قیمت زنده مستقل از تحلیل دریافت می‌شود؛ آماده‌سازی تحلیل بورس بیشتر از حد معمول زمان برد."
          : "داده‌ی این نماد در این تایم‌فریم در دسترس نیست",
      });
    }, waitMs);

    api.post<AnalyzeResponse>("/analyze", {
      ticker, source, timeframe, market_type: marketType,
      risk_profile: riskProfile, strategy, ticker_name: tickerName || ticker,
    })
      .then((res) => {
        if (cancelled) return;
        window.clearTimeout(timeoutId);
        if (!matchesAnalysisRequest(res.data, { ticker, source, timeframe, marketType, riskProfile, strategy })) {
          setAnalysisRequestState({
            key: analysisRequestKey,
            status: "error",
            error: "پاسخ تحلیل با نماد یا تنظیمات فعلی مطابقت ندارد.",
          });
          return;
        }
        setTfData(timeframe, res.data);
        setAnalysisRequestState({ key: analysisRequestKey, status: "success", error: null });
      })
      .catch((err) => {
        if (cancelled) return;
        window.clearTimeout(timeoutId);
        const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
        let msg = "تحلیل ناموفق بود";
        if (typeof detail === "string") msg = detail;
        else if (Array.isArray(detail) && detail.length > 0) {
          const first = detail[0] as { msg?: string } | undefined;
          msg = first?.msg || msg;
        }
        setAnalysisRequestState({ key: analysisRequestKey, status: "error", error: msg });
      });

    return () => {
      cancelled = true;
      window.clearTimeout(timeoutId);
    };
  }, [analysisRequestKey, canRequestAnalysis, ticker, source, timeframe, marketType, riskProfile, strategy, tickerName, getTfData, setTfData]);

  // تحلیل سایت می‌تواند از کندل در حال تشکیل استفاده کند و تا بسته‌شدن آن تغییر کند.
  // تصمیم ورود ربات دمو مسیر جداگانه‌ای دارد و بر پایه کندل بسته و داده اجرایی تازه است.
  useEffect(() => {
    if (!data || !ticker || !source) return;

    const refreshIntervals: Record<string, number> = {
      "۱ دقیقه": 60_000,
      "۵ دقیقه": 120_000,
      "۱۵ دقیقه": 300_000,
      "۳۰ دقیقه": 600_000,
      "۱ ساعت": 900_000,
      "روزانه": 1_800_000,
    };
    const intervalMs = refreshIntervals[timeframe] || 120_000;
    let cancelled = false;
    let refreshing = false;

    const refreshAnalysis = async () => {
      if (cancelled || refreshing || document.visibilityState !== "visible") return;
      refreshing = true;
      try {
        const response = await api.post<AnalyzeResponse>("/analyze", {
          ticker,
          source,
          timeframe,
          market_type: marketType,
          risk_profile: riskProfile,
          strategy,
          ticker_name: tickerName || ticker,
        });
        if (
          !cancelled &&
          matchesAnalysisRequest(response.data, { ticker, source, timeframe, marketType, riskProfile, strategy })
        ) setTfData(timeframe, response.data);
      } catch {
        // در خطای موقت، آخرین تحلیل معتبر روی کارت باقی می‌ماند.
      } finally {
        refreshing = false;
      }
    };

    const intervalId = window.setInterval(refreshAnalysis, intervalMs);
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") void refreshAnalysis();
    };
    document.addEventListener("visibilitychange", onVisibilityChange);

    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [data, ticker, source, timeframe, marketType, riskProfile, strategy, tickerName, setTfData]);

  // ═══ polling قیمت ═══
  useEffect(() => {
    if (!ticker || !source || (!sourceSupportsPair(source, ticker) && source !== "tsetmc")) return;
    let cancelled = false;
    let fetching = false;
    const fetchQuote = async () => {
      if (cancelled || fetching || document.visibilityState !== "visible") return;
      fetching = true;
      try {
        const res = await api.get("/analyze/quote", { params: { ticker, source }, timeout: 10000 });
        if (
          !cancelled &&
          res.data?.ticker === ticker &&
          res.data?.source === source &&
          typeof res.data?.price === "number" &&
          Number.isFinite(res.data.price) &&
          res.data.price > 0
        ) {
          setPolledQuoteState({ key: quoteKey, price: res.data.price, receivedAt: Date.now(), isStale: res.data.is_stale === true, priceType: res.data.price_type ?? null, marketStatus: res.data.market_status ?? null });
          setLastKnownPriceState((previous) =>
            previous?.key === quoteKey && previous.price === res.data.price
              ? previous
              : { key: quoteKey, price: res.data.price },
          );
        }
      } catch {
        // آخرین قیمت معتبر حفظ می‌شود؛ خطای کوتاه‌مدت نباید کارت را متوقف کند.
      } finally {
        fetching = false;
      }
    };
    fetchQuote();
    const id = setInterval(fetchQuote, 15000);
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") void fetchQuote();
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      cancelled = true;
      clearInterval(id);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [ticker, source, quoteKey]);
  


  // دریافت قیمت نفت برنت از همان منبع نوار بالای سایت
  useEffect(() => {
    let cancelled = false;

    const fetchBrentPrice = async () => {
      try {
        const res = await api.get("/symbols/iran-prices");
        const value = res.data?.prices?.brent;

        if (
          !cancelled &&
          typeof value === "number" &&
          Number.isFinite(value) &&
          value > 0
        ) {
          setBrentPrice(value);
        }
      } catch {
        // در خطای موقت، آخرین قیمت معتبر حفظ می‌شود.
      }
    };

    fetchBrentPrice();

    const intervalId = setInterval(fetchBrentPrice, 60000);

    return () => {
      cancelled = true;
      clearInterval(intervalId);
    };
  }, []);



  // ═══ Sparkline ═══
  useEffect(() => {
    if (!ticker || isSourceAnalysisUnsupported || capability.planned || !sourceSupportsPair(source, ticker)) return;
    let cancelled = false;
    api.get<{ ok: boolean; close_series: number[]; price: number }>("/analyze/sparkline", { params: { ticker, source, timeframe } })
      .then((res) => {
        if (cancelled) return;
        setSparklineState({ key: sparklineKey, series: res.data.close_series || [] });
        if (res.data.price && res.data.price > 0 && prevPriceRef.current === null) {
          prevPriceRef.current = res.data.price;
        }
      })
      .catch(() => { if (!cancelled) setSparklineState({ key: sparklineKey, series: [] }); });
    return () => { cancelled = true; };
  }, [ticker, source, timeframe, strategy, capability.planned, isSourceAnalysisUnsupported, sparklineKey]);

  // ═══ reset ═══
  useEffect(() => {
    prevPriceRef.current = null;
    lastGoldenKeyRef.current = "";
  }, [strategy, ticker, timeframe, marketType, riskProfile]);

  useEffect(() => {
    prevPriceRef.current = null;
    prevBidRef.current = null;
    prevAskRef.current = null;
  }, [ticker, source]);

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 10_000);
    return () => clearInterval(t);
  }, []);

  // ═══ livePrice ═══
  const liveFallbackPrice = data?.price ?? 0;
  const analysisReferencePrice = data?.signal_entry_price ?? liveFallbackPrice;
  const quoteMatchesCurrent =
    quote != null &&
    Number.isFinite(quote.price) &&
    quote.price > 0 &&
    quote.ticker === ticker &&
    quote.source === source;
  const quoteDeliveryAgeMs = typeof quote?.updated_at === "number"
    ? now.getTime() - quote.updated_at * 1000
    : Number.POSITIVE_INFINITY;
  const websocketQuoteIsFresh =
    quoteMatchesCurrent &&
    quote?.is_stale !== true &&
    quoteDeliveryAgeMs >= -5_000 &&
    quoteDeliveryAgeMs <= 10_000;
  const polledQuoteAgeMs = polledQuote ? now.getTime() - polledQuote.receivedAt : Number.POSITIVE_INFINITY;
  const polledQuoteIsFresh =
    polledQuote !== null &&
    Number.isFinite(polledQuote.price) &&
    polledQuote.price > 0 &&
    !polledQuote.isStale &&
    polledQuoteAgeMs >= 0 &&
    polledQuoteAgeMs <= 20_000;
  // TSETMC's last recorded trade/closing price remains useful while the market is closed.
  // Keep it explicitly stale so the UI labels it as the last recorded price, never live.
  const tsetmcLastPriceAvailable =
    source === "tsetmc" &&
    polledQuote !== null &&
    Number.isFinite(polledQuote.price) &&
    polledQuote.price > 0 &&
    polledQuote.isStale;
  // Only fresh quotes feed alerts and live calculations.
  const livePrice = websocketQuoteIsFresh
    ? quote!.price
    : polledQuoteIsFresh
      ? polledQuote!.price
      : 0;

  // Preserve a recent last-known-good value for display during short data interruptions.
  // This value is explicitly stale and is never passed to PriceAlertButton.
  const retainedWebSocketPriceAvailable =
    quoteMatchesCurrent &&
    quote!.price > 0 &&
    Number.isFinite(quoteDeliveryAgeMs) &&
    quoteDeliveryAgeMs >= -5_000 &&
    quoteDeliveryAgeMs <= 60_000;
  const retainedPolledPriceAvailable =
    polledQuote !== null &&
    Number.isFinite(polledQuote.price) &&
    polledQuote.price > 0 &&
    polledQuoteAgeMs >= 0 &&
    polledQuoteAgeMs <= 60_000;
  // Keep the last usable display value for this instrument, matching the stable
  // pre-freshness-gating behavior. It is display-only; livePrice remains freshness-gated.
  const lastKnownDisplayPrice =
    lastKnownPriceState?.key === quoteKey
      ? lastKnownPriceState.price
      : 0;
  const displayPrice = livePrice > 0
    ? livePrice
    : retainedWebSocketPriceAvailable
      ? quote!.price
      : tsetmcLastPriceAvailable || retainedPolledPriceAvailable
        ? polledQuote!.price
        : lastKnownDisplayPrice > 0
          ? lastKnownDisplayPrice
          : liveFallbackPrice > 0
            ? liveFallbackPrice
            : 0;
  const displayPriceIsStale = displayPrice > 0 && livePrice <= 0;

  // تغییر رنگ فقط برای قیمت‌های خرید و فروش؛ قیمت تحلیل همیشه خاکستری می‌ماند.
  useEffect(() => {
    const isCurrent = orderbook?.ticker === ticker && orderbook?.source === source &&
      typeof orderbook.updated_at === "number" && Date.now() - orderbook.updated_at * 1000 <= 12_000;
    if (!isCurrent) {
      prevBidRef.current = null;
      prevAskRef.current = null;
      return;
    }

    const bid = typeof orderbook.best_bid === "number" && orderbook.best_bid > 0 ? orderbook.best_bid : null;
    const ask = typeof orderbook.best_ask === "number" && orderbook.best_ask > 0 ? orderbook.best_ask : null;
    if (bid !== null && prevBidRef.current !== null && bid !== prevBidRef.current) {
      setBidFlash(bid > prevBidRef.current ? "up" : "down");
    }
    if (ask !== null && prevAskRef.current !== null && ask !== prevAskRef.current) {
      setAskFlash(ask > prevAskRef.current ? "up" : "down");
    }
    if (bid !== null) prevBidRef.current = bid;
    if (ask !== null) prevAskRef.current = ask;

    const timer = window.setTimeout(() => {
      setBidFlash(null);
      setAskFlash(null);
    }, 650);
    return () => window.clearTimeout(timer);
  }, [orderbook?.best_bid, orderbook?.best_ask, orderbook?.updated_at, orderbook?.ticker, orderbook?.source, ticker, source]);

  // ═══ flash سبز/قرمز ═══
  useEffect(() => {
    if (!livePrice || livePrice <= 0) return;
    const prev = prevPriceRef.current;
    if (prev != null && prev !== livePrice) {
      const dir = livePrice > prev ? "up" : "down";
      setPriceFlash(dir);
      prevPriceRef.current = livePrice;
      const flashTimer = setTimeout(() => setPriceFlash(null), 400);
      return () => { clearTimeout(flashTimer); };
    }
    prevPriceRef.current = livePrice;
  }, [livePrice]);

  // ═══ Sparkline آخرین نقطه ═══
  useEffect(() => {
    if (!livePrice || livePrice <= 0) return;
    const TF_TO_MS: Record<string, number> = {
      "۱ دقیقه": 60_000, "۵ دقیقه": 300_000, "۱۵ دقیقه": 900_000,
      "۳۰ دقیقه": 1_800_000, "۱ ساعت": 3_600_000, "روزانه": 86_400_000,
    };
    const intervalMs = TF_TO_MS[timeframe] || 60_000;
    const updateSparkline = () => {
      setSparklineState((prev) => {
        if (!prev || prev.key !== sparklineKey || prev.series.length < 2) return prev;
        const next = [...prev.series];
        next[next.length - 1] = livePrice;
        return { ...prev, series: next };
      });
    };
    updateSparkline();
    const id = setInterval(updateSparkline, intervalMs);
    return () => clearInterval(id);
  }, [livePrice, timeframe, sparklineKey]);

  // ═══ beep ═══
  const isDirForBeep = data?.direction === "long" || data?.direction === "short";
  const confLevelForBeep = getConfidenceLevel(data?.confidence || 0, isDirForBeep);

  useEffect(() => {
    if (confLevelForBeep !== "golden" || !data) return;
    const goldenKey = `${data.ticker}|${data.timeframe}|${data.signal}|${data.confidence}`;
    if (lastGoldenKeyRef.current === goldenKey) return;
    lastGoldenKeyRef.current = goldenKey;
    const t = setTimeout(() => playGoldenBeep(), 300);
    return () => clearTimeout(t);
  }, [confLevelForBeep, data]);

  // ═══ share ═══
  const handleShare = async () => {
    if (!cardRef.current || sharing || !data) return;
    setSharing(true);
    try {
      let captionText = `تحلیل ${data.name || data.ticker} از Trademun\n🔗 trademun.ir`;
      try {
        const captionRes = await api.post<{ ok: boolean; caption: string }>("/share/caption", {
          ticker: data.ticker, name: data.name, source: data.source_used || data.source,
          tf: data.timeframe, signal: data.signal, direction: data.direction,
          confidence: data.confidence, strategy: data.strategy, market_type: data.market_type,
          risk_profile: data.risk_profile, price: analysisReferencePrice, sl: data.sl, tp: data.tp,
          rr: data.rr, rr_net: data.rr_net, tp_levels: data.tp_levels, traps: data.traps,
        });
        if (captionRes.data.ok && captionRes.data.caption) captionText = captionRes.data.caption;
      } catch (e) { console.warn("خطا در گرفتن کپشن", e); }

      const { toBlob } = await import("html-to-image");
      const blob = await toBlob(cardRef.current, { backgroundColor: "#0a0e1a", pixelRatio: 2, cacheBust: true });
      if (!blob) throw new Error("toBlob failed");
      const fileName = `trademun-${data.ticker}-${Date.now()}.png`;
      const file = new File([blob], fileName, { type: "image/png" });
      const isMobile = /Mobi|Android|iPhone|iPad/i.test(navigator.userAgent);
      const nav = navigator as Navigator & { canShare?: (d: { files: File[]; text?: string }) => boolean };
      if (isMobile && typeof nav.share === "function" && typeof nav.canShare === "function" && nav.canShare({ files: [file], text: captionText })) {
        try { await nav.share({ files: [file], title: `سیگنال ${data.ticker}`, text: captionText }); return; }
        catch (err) { if ((err as Error)?.name === "AbortError") return; }
      }
      const link = document.createElement("a");
      link.download = fileName;
      const url = URL.createObjectURL(blob);
      link.href = url; document.body.appendChild(link); link.click(); document.body.removeChild(link); URL.revokeObjectURL(url);
      try { await navigator.clipboard.writeText(captionText); } catch (clipErr) { console.warn(clipErr); }
    } catch (err) { console.error("[Share] خطا:", err); }
    finally { setSharing(false); }
  };

  // ═══════════════════════════════════════════════════════════
  // حالت‌های نمایش
  // ═══════════════════════════════════════════════════════════
  if (capability.planned) {
    return (
      <div className="h-[360px] sm:h-[408px]">
        <AnalysisUnavailable message={capability.message} suggestion={capability.suggestion} alternatives={[]} variant="planned" compact />
      </div>
    );
  }

  if (!data) {
    return (
      <Card className="relative z-10 flex h-[360px] flex-col gap-0 overflow-hidden border border-border/40 bg-[#051118] sm:h-[408px]">
        <CardContent className="flex h-full min-h-0 flex-col justify-between overflow-hidden p-4">
          <div className="flex items-start justify-between gap-3">
            <div className="flex min-w-0 items-center gap-2">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-white/10 bg-white/5 text-[10px] font-bold text-[#d6ad60]">{ticker.slice(0, 5)}</div>
              <div className="min-w-0">
                <p className="truncate text-sm font-bold text-white">{tickerName || ticker}</p>
                <p className="mt-1 text-[10px] text-gray-500">{SOURCE_BY_KEY[source]?.label || source} · {timeframe}</p>
              </div>
            </div>
            <div className="shrink-0 text-left">
              <p className="text-[10px] text-gray-500">قیمت</p>
              <p className={"num mt-1 text-xl font-bold tabular-nums " + (priceFlash === "up" ? "text-green-400" : priceFlash === "down" ? "text-red-400" : "text-white")} dir="ltr">{displayPrice > 0 ? formatNumber(displayPrice) : "—"}</p>
            </div>
          </div>
          {isSourceAnalysisUnsupported ? (
            <div className="space-y-3 rounded-lg border border-white/10 bg-black/10 p-4">
              <p className="text-sm font-semibold text-gray-200">تحلیل برای این منبع ارائه نمی‌شود.</p>
              <p className="text-xs leading-6 text-gray-400">
                {isTabdealSource
                  ? "تبدیل در تریدمون فقط قیمت زنده و عمق بازار را ارائه می‌کند؛ هیچ تحلیل یا سیگنالی از صرافی دیگر جایگزین نمی‌شود."
                  : "در والکس فقط تایم‌فریم‌های یک ساعت و روزانه تحلیل می‌شوند؛ بازه‌های کوتاه‌تر پشتیبانی نمی‌شوند."}
              </p>
            </div>
          ) : loading ? (
            <div className="space-y-3">
              <div className="flex items-center gap-2 text-xs text-gray-400"><Loader2 className="h-3.5 w-3.5 animate-spin text-[#d6ad60]" /> قیمت لحظه‌ای مستقل از تحلیل دریافت می‌شود؛ تحلیل در پس‌زمینه در حال بارگذاری است.</div>
              <div className="grid grid-cols-2 gap-2"><Skeleton className="h-12 w-full" /><Skeleton className="h-12 w-full" /></div>
              <Skeleton className="h-[60px] w-full rounded-md" />
              <div className="grid grid-cols-3 gap-1.5"><Skeleton className="h-12 w-full" /><Skeleton className="h-12 w-full" /><Skeleton className="h-12 w-full" /></div>
            </div>
          ) : (
            <div className="space-y-3 rounded-lg border border-white/10 bg-black/10 p-4">
              <p className="text-sm font-semibold text-gray-200">تحلیل در حال حاضر آماده نیست.</p>
              <p className="text-xs leading-6 text-gray-400">
                {isWallexSource
                  ? "والکس در حال حاضر برای این نماد تحلیل و سیگنال ارائه نمی‌کند؛ قیمت زنده در صورت پشتیبانی مستقل نمایش داده می‌شود."
                  : !sourceSupportsPair(source, ticker) && source !== "tsetmc"
                    ? "منبع داده انتخاب‌شده این نماد را پشتیبانی نمی‌کند؛ منبع مناسب را انتخاب کنید."
                    : error || "داده تحلیلی این نماد هنوز دریافت نشده است؛ قیمت زنده مستقل از تحلیل نمایش داده می‌شود."}
              </p>
              {!isWallexSource && !isTabdealSource && (sourceSupportsPair(source, ticker) || source === "tsetmc") && (
                <button type="button" onClick={() => setRetryKey((value) => value + 1)} className="rounded-lg border border-[#d6ad60]/30 px-3 py-2 text-xs font-bold text-[#d6ad60] transition-colors hover:bg-[#d6ad60]/10">تلاش دوباره برای دریافت تحلیل</button>
              )}
            </div>
          )}
          <p className="text-[10px] text-gray-600">قیمت زنده مستقل از وضعیت دریافت تحلیل به‌روزرسانی می‌شود.</p>
        </CardContent>
      </Card>
    );
  }

  if (error) {
    return (
      <div className="h-[360px] sm:h-[408px]">
        <AnalysisUnavailable message="تحلیل برای این نماد در دسترس نیست" suggestion={error} variant="no-data" compact />
      </div>
    );
  }

  // ═══ محاسبات نمایش ═══
  const sl = data.sl;
  const tp = data.tp;
  const rr = data.rr;
  const displayChange = quote != null ? quote.change_pct : null;

  const requestedMeta = SOURCE_BY_KEY[source];
  const usedSource = data.source_used ?? source;
  const usedMeta = SOURCE_BY_KEY[usedSource] ?? requestedMeta;
  const isFallback = Boolean(data.is_fallback) && usedSource !== source;
  const isAnalysisUnavailable = isTabdealSource || data.analysis_available === false;

  const isDirectional = !isAnalysisUnavailable && (data.direction === "long" || data.direction === "short");
  const confidenceLevel = getConfidenceLevel(isAnalysisUnavailable ? 0 : data.confidence || 0, isDirectional);
  const isActiveSignal = !isAnalysisUnavailable && isSignalActive(data.confidence || 0, data.direction || "neutral", data.signal || "", strategy, riskProfile);
  const hasThreeTargets = isActiveSignal && data.tp_levels?.tp1 != null && data.tp_levels?.tp2 != null && data.tp_levels?.tp3 != null;
  const inWatchlist = watchlist.some((w) => w.ticker === ticker);

  const isCFDSymbol = data.ticker === "UKOIL-USD" || data.ticker === "USOIL-USD";

  const activeTraps: string[] = [];
  const trapReasons: string[] = [];
  const traps = data.traps || {};
  for (const [key, val] of Object.entries(traps)) {
    const v = val as { active?: boolean; reason?: string } | null;
    if (v && v.active) {
      activeTraps.push(key);
      if (v.reason) trapReasons.push(v.reason);
    }
  }
  const trapLabel = activeTraps.map((k) => TRAP_LABELS[k] || k).join(" · ");

  // Keep the outer card height fixed; reclaim chart space only when a notice is present.
  const hasCardNotice = isAnalysisUnavailable || isFallback || isCFDSymbol || activeTraps.length > 0;
  // Give neutral / non-active analysis a little more chart breathing room without changing card height.
  const sparklineHeight = isActiveSignal ? (hasCardNotice ? 46 : 70) : (hasCardNotice ? 46 : 64);

  const wsConnected = wsStatus === "connected";
  const series = sparklineSeries.length >= 2 ? sparklineSeries : data.close_series && data.close_series.length >= 2 ? data.close_series : null;
  // 🔴 تشخیص وضعیت متن برای هماهنگی با جدول
  let cardStatusText = "فعال";
  if (!isActiveSignal) {
    if (data.signal?.includes("در حال تشکیل") || (data.confidence || 0) >= 25) {
      cardStatusText = "در حال تشکیل";
    } else if (data.signal?.includes("دور") || (data.confidence || 0) >= 10) {
      cardStatusText = "دور";
    } else {
      cardStatusText = "خنثی";
    }
  }

  const signalPillClass = getSignalPillStyle(data.direction || "neutral", confidenceLevel, isActiveSignal, cardStatusText);
  
  // ═══════════════════════════════════════════════════════════
  // رندر اصلی
  // ═══════════════════════════════════════════════════════════
  return (
    <div ref={cardRef} data-signal-card className="relative h-auto min-h-[360px] sm:h-[408px]">
      
      <Card className={`relative z-10 flex h-auto min-h-full flex-col gap-0 overflow-visible border border-white/10 bg-[#051118] shadow-[0_10px_24px_rgba(0,0,0,0.20)] transition-all sm:h-full sm:overflow-hidden ${confidenceLevel === "golden" ? "border-[#d6ad60]/40" : ""}`}>
        
        {/* هدر کارت */}
        <div className="flex shrink-0 items-center justify-between gap-1 px-3 pt-1 pb-0.5">
          <div className="flex min-w-0 flex-1 items-center gap-1">
            <CryptoIcon ticker={data.ticker} size="sm" />
            <p className="min-w-0 line-clamp-2 break-words text-[11px] font-bold leading-tight sm:text-sm">{data.name}</p>
          </div>
          <div className="flex shrink-0 items-center gap-1">
            <Tooltip>
              <TooltipTrigger>
                <span className={`flex items-center gap-0.5 rounded px-1 py-0.5 text-[8px] ${wsConnected ? "text-[#d6ad60]" : "text-muted-foreground"}`}>
                  {wsConnected ? <span className="h-1.5 w-1.5 rounded-full bg-[#d6ad60] animate-pulse" /> : <span className="h-1.5 w-1.5 rounded-full bg-muted-foreground" />}
                </span>
              </TooltipTrigger>
              <TooltipContent><p className="text-[10px]">{wsConnected ? "اتصال زنده فعال" : "اتصال زنده قطع است"}</p></TooltipContent>
            </Tooltip>
            {!isAnalysisUnavailable && (
              <button onClick={handleShare} disabled={sharing} className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-white/5 hover:text-[#d6ad60] disabled:opacity-50 sm:h-8 sm:w-8">
                {sharing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Share2 className="h-3.5 w-3.5" />}
              </button>
            )}
            <button onClick={() => inWatchlist ? removeFromWatchlist(ticker) : addToWatchlist(ticker, tickerName || ticker, source)} className={`inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg transition-colors hover:bg-white/5 sm:h-8 sm:w-8 ${inWatchlist ? "text-[#d6ad60]" : "text-muted-foreground hover:text-[#d6ad60]"}`}>
              <Star className={`h-3.5 w-3.5 ${inWatchlist ? "fill-current" : ""}`} />
            </button>
            <PriceAlertButton ticker={ticker} tickerName={tickerName || ticker} source={source} currentPrice={livePrice} />
          </div>
        </div>

        {/* زیرنویس هدر (تک‌رنگ) */}
        <div className="mt-0 flex shrink-0 flex-wrap items-center gap-x-1.5 gap-y-0.5 px-3 pb-0.5 text-[9px] leading-3 text-muted-foreground">
          <span className="num font-medium">{data.ticker}</span>
          <span className="text-border">|</span>
          <span className="num">{tfShort(data.timeframe)}</span>
          <span className="text-border">|</span>
          <span>{data.market_type === "futures" ? "فیوچرز" : "اسپات"}</span>
          <span className="text-border">|</span>
          <span>{riskProfile === "aggressive" ? "جسورانه" : "محتاطانه"}</span>
          <span className="text-border">|</span>
          <span>{source === "forex" ? "فارکس" : requestedMeta?.label}</span>
          <Tooltip>
            <TooltipTrigger>
              <span className="cursor-help text-[8px] text-muted-foreground underline decoration-dotted">تحلیل زنده</span>
            </TooltipTrigger>
            <TooltipContent className="max-w-[240px]">
              <p className="text-[10px] leading-relaxed">
                تحلیل سایت ممکن است تا بسته‌شدن کندل تغییر کند. ربات برای تصمیم ورود از کندل بسته و داده اجرایی تازه استفاده می‌کند.
              </p>
            </TooltipContent>
          </Tooltip>
          
          {/* 🔴 بج اخطار تله (منتقل شده به اینجا) */}
          {activeTraps.length > 0 && (
            <Tooltip>
              <TooltipTrigger>
                <div className="flex items-center gap-1 rounded border border-red-500/30 bg-red-500/10 px-1 py-0.5">
                  <AlertTriangle className="h-2.5 w-2.5 shrink-0 text-red-500" />
                  <span className="text-[8px] font-bold text-red-500">تله - شکست جعلی</span>
                </div>
              </TooltipTrigger>
              <TooltipContent className="max-w-xs">
                <p className="text-[10px] leading-relaxed">احتمال {trapLabel}: {trapReasons.join(" | ")}</p>
              </TooltipContent>
            </Tooltip>
          )}
        </div>

        {/* بدنه کارت */}
        <CardContent className={`flex min-h-0 flex-none flex-col overflow-visible px-3 pt-1 pb-2 sm:flex-1 sm:overflow-hidden ${hasThreeTargets ? "space-y-1" : "space-y-1.5"}`}>
          
          <div className="shrink-0">

            {isCFDSymbol && (
              <div className="rounded-md bg-muted/20 px-2 py-0 text-[9px] text-muted-foreground mb-0.5">
                ℹ️ قیمت نمایش‌داده‌شده بر اساس CFD بازار فارکس است و ممکن است با بازار اصلی اختلاف داشته باشد.
                {data.ticker === "UKOIL-USD" && brentPrice !== null && (
                  <span className="font-bold text-[#d6ad60]">
                    {" "}(نفت برنت: {formatNumber(brentPrice, { maxDecimals: 2 })} دلار)
                  </span>
                )}
              </div>
            )}


            {isAnalysisUnavailable ? (
              <p className="rounded-md border border-border/30 bg-muted/20 px-2 py-0.5 text-[9px] leading-tight text-muted-foreground mb-0.5">
                ℹ️ تبدیل فقط قیمت زنده و عمق بازار را ارائه می‌کند؛ تحلیل و سیگنال مستقل ندارد.
              </p>
            ) : isFallback && (
              <p className="rounded-md border border-border/30 bg-muted/20 px-2 py-0.5 text-[9px] leading-tight text-muted-foreground mb-0.5">
                ℹ️ قیمت از {requestedMeta?.label} — تحلیل بر اساس {usedMeta?.label}.
              </p>
            )}



            {/* قیمت و سیگنال */}
            <div className={`rounded-lg border border-border/25 bg-muted/10 px-2.5 ${isActiveSignal ? "py-1.5" : "py-1.5"}`}>
              <div className="tm-signal-price-row flex min-w-0 items-center justify-between gap-1 sm:gap-2">
                <div className="flex w-[58px] min-w-0 shrink-0 flex-col items-start gap-0.5 sm:w-auto sm:min-w-[80px]">
                  {isAnalysisUnavailable ? (
                    <span className="text-[9px] font-medium text-muted-foreground">قیمت زنده</span>
                  ) : (
                    <span className={`text-[10px] font-bold ${data.direction === "long" ? "text-green-500" : data.direction === "short" ? "text-red-500" : "text-muted-foreground"}`}>
                      {data.direction === "long" ? "▲ صعودی" : data.direction === "short" ? "▼ نزولی" : "● خنثی"}
                    </span>
                  )}
                  {displayChange != null && displayChange !== 0 && (
                    <span className={`num text-[9px] font-medium ${displayChange >= 0 ? "text-green-500" : "text-red-500"}`}>
                      {displayChange >= 0 ? "▲" : "▼"} {Math.abs(displayChange).toFixed(2)}%
                    </span>
                  )}
                </div>

                <p
                  title="قیمت"
                  aria-label="قیمت"
                  className={`tm-signal-price num min-w-0 flex-1 text-center text-[clamp(1.1rem,4.8vw,1.65rem)] font-bold leading-tight tracking-tight tabular-nums transition-colors duration-300 sm:text-3xl ${priceFlash === "up" ? "text-green-500" : priceFlash === "down" ? "text-red-500" : "text-foreground"}`}
                >
                  {displayPrice > 0 ? formatNumber(displayPrice) : "—"}
                </p>


                {!isAnalysisUnavailable && (
                <div className="flex w-[72px] min-w-0 shrink-0 flex-row items-center justify-end gap-0.5 sm:w-auto sm:min-w-[90px] sm:gap-2">
                  {/* باکس سیگنال دو خطی (بزرگ‌تر) */}
                  <div className={`tm-signal-pill inline-flex max-w-full flex-col items-center justify-center rounded-md border px-1 py-0.5 sm:px-3 sm:py-1 ${signalPillClass}`}>
                    {/* انگلیسی بالا */}
                    <p className="whitespace-nowrap text-[10px] font-bold leading-none uppercase tracking-wide sm:text-[12px] sm:tracking-wider">
                      {isActiveSignal 
                        ? getEnglishSignal(data.signal).replace("خرید", "LONG").replace("فروش", "SHORT")
                        : "NEUTRAL"}
                    </p>
                    {/* فارسی پایین (کوچیک‌تر) */}
                    <p className="mt-0.5 whitespace-nowrap text-[8px] font-medium leading-none opacity-80 sm:text-[9px]">
                      {isActiveSignal 
                        ? translateSignal(data.signal).replace("Weak", "ضعیف").replace("Strong", "قوی")
                        : cardStatusText === "در حال تشکیل" 
                          ? "در حال تشکیل" 
                          : cardStatusText === "دور" 
                            ? "دور" 
                            : "خنثی"}
                    </p>
                  </div>
                  
                  {/* امتیاز ترکیبی تحلیل؛ احتمال موفقیت معامله نیست */}
                  <div className="flex shrink-0 flex-col items-center justify-center">
                     <p
                       title="این عدد امتیاز ترکیبی شاخص‌های تحلیل است، نه درصد احتمال موفقیت معامله."
                       aria-label={`امتیاز تحلیلی ${data.confidence} از 100؛ نه احتمال موفقیت`}
                       className="num whitespace-nowrap text-[8px] font-bold text-muted-foreground/80 sm:text-[9px]"
                     >
                       {data.confidence}/100
                     </p>
                  </div>
                </div>
                )}
              </div>
              {!isAnalysisUnavailable && analysisReferencePrice > 0 && (
                <div className="mt-1 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-[9px] leading-none text-muted-foreground/80">
                  <span>
                    تحلیل: <span className="num font-medium text-muted-foreground" dir="ltr">{formatNumber(analysisReferencePrice)}</span>
                  </span>
                  {(() => {
                    const orderbookIsCurrent =
                      orderbook?.ticker === ticker &&
                      orderbook?.source === source &&
                      typeof orderbook.updated_at === "number" &&
                      now.getTime() - orderbook.updated_at * 1000 <= 12_000 &&
                      orderbook.best_bid != null &&
                      orderbook.best_ask != null &&
                      orderbook.best_bid > 0 &&
                      orderbook.best_ask > orderbook.best_bid;
                    return orderbookIsCurrent ? (
                      <>
                        <span>
                          خرید: <span className={`num font-medium transition-colors duration-300 ${bidFlash === "up" ? "text-green-500/40" : bidFlash === "down" ? "text-red-500/40" : "text-muted-foreground"}`} dir="ltr">{formatNumber(orderbook.best_bid!)}</span>
                        </span>
                        <span>
                          فروش: <span className={`num font-medium transition-colors duration-300 ${askFlash === "up" ? "text-green-500/40" : askFlash === "down" ? "text-red-500/40" : "text-muted-foreground"}`} dir="ltr">{formatNumber(orderbook.best_ask!)}</span>
                        </span>
                      </>
                    ) : null;
                  })()}
                </div>
              )}
            </div>
          </div>

          {/* نمودار فقط برای منبع دارای داده کندلی مستقل */}
          {!isAnalysisUnavailable && (
          <div className="shrink-0">
            {series ? (
              <Sparkline data={series} height={sparklineHeight} showArea showDot sl={sl} tp={tp} entry={analysisReferencePrice} color={data.signal.includes("LONG") || data.signal.includes("صعودی") ? "green" : data.signal.includes("SHORT") || data.signal.includes("نزولی") ? "red" : "neutral"} />
            ) : (
              <div className="relative flex items-center justify-center overflow-hidden rounded-md bg-muted/10" style={{ height: sparklineHeight }}>
                <Loader2 className="h-3 w-3 animate-spin text-muted-foreground" />
              </div>
            )}
          </div>
          )}

          {/* SL / RR / TP */}
          {!isAnalysisUnavailable && (
          <div className={`grid grid-cols-3 gap-2 shrink-0 ${hasThreeTargets ? "min-h-[44px]" : "min-h-[52px]"}`}>
            {sl != null && tp != null ? (
              <>
                <div className="flex flex-col items-center justify-center rounded-md border border-border/20 bg-muted/5 px-1.5 py-1">
                  <div className="flex items-center gap-0.5 text-[8px] text-muted-foreground"><Shield className="h-2.5 w-2.5" />حد ضرر</div>
                  <div className="mt-0.5 text-[10px] font-bold text-red-500/90"><CopyableNumber value={sl} /></div>
                </div>
                <div className="flex flex-col items-center justify-center rounded-md border border-border/20 bg-muted/5 px-1.5 py-1">
                  <div className="flex items-center gap-0.5 text-[8px] text-muted-foreground"><Percent className="h-2.5 w-2.5" />R:R</div>
                  <p className="num mt-0.5 text-[11px] font-bold text-foreground">
                    {data.rr_net != null ? data.rr_net.toFixed(2) : rr != null ? rr.toFixed(2) : "—"}
                  </p>
                </div>
                <div className="flex flex-col items-center justify-center rounded-md border border-border/20 bg-muted/5 px-1.5 py-1">
                  <div className="flex items-center gap-0.5 text-[8px] text-muted-foreground"><Target className="h-2.5 w-2.5" />هدف نهایی</div>
                  <div className="mt-0.5 text-[10px] font-bold text-green-500/90"><CopyableNumber value={tp} /></div>
                </div>
              </>
            ) : (
              <div className="col-span-3 flex items-center justify-center rounded-md border border-border/20 bg-muted/5 py-2">
                 <p className="text-[9px] text-muted-foreground">بدون سیگنال - اطلاعات کافی برای SL/TP موجود نیست، لطفا تایم فریم دیگری انتخب نمایید.</p>
              </div>
            )}
          </div>
          )}

          {/* نقطه ورود و خروج پله‌ای */}
          {!isAnalysisUnavailable && (data.suggested_entry || data.tp_levels?.tp1) && (
            <div className="grid h-auto min-h-0 grid-cols-1 gap-1.5 shrink-0 sm:h-[82px] sm:min-h-[82px] sm:grid-cols-2">
              {data.suggested_entry && data.direction !== "neutral" ? (
                <div className="flex min-h-[42px] flex-row items-center justify-between rounded-md border border-border/20 bg-muted/5 px-2 py-1 sm:h-full">
                  <span className="text-[9px] font-bold text-[#d6ad60]">نقطه ورود</span>
                  <div className="text-[12px] font-bold leading-none text-foreground sm:text-[14px]">
                    <CopyableNumber value={data.suggested_entry} />
                  </div>
                </div>
              ) : <div/>}

              {data.tp_levels && data.tp_levels.tp1 != null ? (
                <div className="flex min-h-[62px] flex-col justify-center rounded-md border border-border/20 bg-muted/5 px-2 py-1 sm:h-full sm:min-h-0 sm:overflow-hidden">
                  <div className="flex h-[14px] shrink-0 items-center justify-center">
                    <span className="text-[9px] font-bold text-muted-foreground">خروج پله‌ای</span>
                  </div>
                  <div className="mt-0.5 grid min-h-0 grid-cols-1 gap-0">
                    {[{ label: "TP1", value: data.tp_levels.tp1 }, { label: "TP2", value: data.tp_levels.tp2 }, { label: "TP3", value: data.tp_levels.tp3 }]
                      .filter(({ value }) => value != null)
                      .map(({ label, value }) => (
                        <div key={label} className="flex h-[16px] min-h-[16px] items-center justify-between gap-1 border-b border-white/[0.035] px-1 leading-none last:border-0">
                          <span className="text-[8px] font-medium text-muted-foreground">{label}</span>
                          <span className="num whitespace-nowrap text-[9px] font-bold text-foreground"><CopyableNumber value={value!} /></span>
                        </div>
                      ))}
                  </div>
                </div>
              ) : <div/>}
            </div>
          )}

        </CardContent>

        {/* فوتر کارت (mt-auto برای چسبیدن به پایین در صورت وجود فضای خالی) */}
        <div className="flex items-center justify-between border-t border-border/20 px-3 py-0.5 text-[9px] shrink-0 mt-auto">
          <div className="flex items-center gap-1.5 flex-row-reverse">
            <Image src="/icon-192.png" alt="trademun" width={14} height={14} className="h-3.5 w-3.5 opacity-70 grayscale" />
            <span className="shrink-0 text-muted-foreground/60" style={{ fontFamily: "monospace", letterSpacing: "0.3px" }}>
              trademun.ir
            </span>
          </div>

          <span className="num flex shrink-0 items-center gap-1 text-muted-foreground/60" style={{ fontFamily: "monospace" }}>
            <span>
              {(() => {
                const parts = new Intl.DateTimeFormat("fa-IR-u-nu-latn", {
                  year: "numeric", month: "2-digit", day: "2-digit", timeZone: "Asia/Tehran",
                }).formatToParts(now);
                return parts.map((p) => p.value).join("");
              })()}
            </span>
            <span className="text-muted-foreground/30">·</span>
            <span className="text-muted-foreground/80">
              {new Intl.DateTimeFormat("en-GB", {
                hour: "2-digit", minute: "2-digit", second: "2-digit",
                hour12: false, timeZone: "Asia/Tehran",
              }).format(now)}
            </span>
          </span>
        </div>
      </Card>
    </div>
  );
}