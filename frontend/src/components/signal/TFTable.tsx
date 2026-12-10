"use client";

import { useMemo, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import { useAppStore } from "@/store/useAppStore";
import { SOURCE_BY_KEY } from "@/lib/sources";
import { MiniSparkline } from "@/components/ui/sparkline";
import type { AnalyzeResponse, Timeframe } from "@/lib/types";
import {
  getConfidenceLevel, isSignalActive, CONF_BAR_COLOR, type ConfidenceLevel,
} from "@/lib/thresholds";
import { Lock } from "lucide-react";

const TIMEFRAMES: Timeframe[] = [
  "۱ دقیقه", "۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت", "روزانه",
];

const TF_ALLOWED_BY_STRATEGY: Record<string, Timeframe[]> = {
  scalp: ["۱ دقیقه", "۵ دقیقه"],
  swing: TIMEFRAMES,
  position: ["۳۰ دقیقه", "۱ ساعت", "روزانه"],
};

function translateSignal(signal: string) {
  return signal.replace(/LONG/g, "خرید").replace(/SHORT/g, "فروش");
}

function sparkColorFromSignal(signal: string): "green" | "red" | "neutral" {
  if (!signal) return "neutral";
  const s = signal.toUpperCase();
  if (s.includes("LONG") || signal.includes("صعودی") || signal.includes("خرید")) return "green";
  if (s.includes("SHORT") || signal.includes("نزولی") || signal.includes("فروش")) return "red";
  return "neutral";
}

type Direction = "long" | "short" | "neutral";
const ROW_HEIGHT = "h-9 sm:h-[42px]";

/**
 * 🔴 تابع استایل سیگنال (با کلاس‌های کامل Tailwind برای متن)
 */
function getSignalStyle(direction: Direction, confLevel: ConfidenceLevel, isActive: boolean, statusText: string) {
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

export function TFTable() {
  const {
    ticker, source, timeframe, riskProfile, strategy,
    setTimeframe, getTfData, tfDataCache,
  } = useAppStore();

  const [showDisabledHint, setShowDisabledHint] = useState<string | null>(null);

  const isTsetmc = Boolean(ticker) && ticker.charCodeAt(0) > 127;

  const allowedTfs = useMemo(() => {
    if (isTsetmc) return ["روزانه"] as Timeframe[];
    return TF_ALLOWED_BY_STRATEGY[strategy] || TIMEFRAMES;
  }, [strategy, isTsetmc]);
  
  const data = useMemo(() => {
    const cachedData: Record<string, AnalyzeResponse> = {};
    for (const tf of TIMEFRAMES) {
      const c = getTfData(tf);
      if (c) cachedData[tf] = c;
    }
    return cachedData;
  }, [tfDataCache, ticker, source, timeframe, riskProfile, strategy, getTfData]);
  
  const handleRowClick = (tf: string) => {
    if (!allowedTfs.includes(tf as Timeframe)) {
      setShowDisabledHint(tf);
      setTimeout(() => setShowDisabledHint(null), 3000);
      return;
    }
    setTimeframe(tf as Timeframe);
  };

  const sourceMeta = SOURCE_BY_KEY[source];
  const isTabdealSource = source === "tabdeal" || sourceMeta?.label === "تبدیل";
  const isWallexSource = source === "wallex" || sourceMeta?.label === "والکس";

  return (
    <Card className="border-white/10 bg-[#051118] shadow-xl flex flex-col gap-1 h-[360px] overflow-hidden sm:h-[408px]">
      <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2 sm:pb-3">
        <div>
          <CardTitle className="text-sm font-display text-gray-200">تحلیل بر اساس تایم‌فریم</CardTitle>
          <p className="text-[9px] text-gray-500">
            {source === "tabdeal"
              ? "تبدیل: این صرافی در حال حاضر تحلیل ندارد"
              : source === "wallex"
                ? "والکس: فقط تایم‌فریم یک ساعت و روزانه معتبر است"
                : "روی هر ردیف بزن تا تحلیل همان تایم‌فریم باز شود"}
          </p>
        </div>
        {ticker && (
          <div className="flex shrink-0 flex-wrap items-center gap-1.5">
            <span className="rounded-md border border-white/5 bg-white/5 px-2 py-0.5 text-[9px] font-bold text-gray-300" style={{ fontFamily: "monospace" }}>
              {ticker}
            </span>
            {sourceMeta && (
              <span className="rounded-md border border-[#d6ad60]/20 bg-[#d6ad60]/5 px-2 py-0.5 text-[9px] text-[#d6ad60]">
                {sourceMeta.label}
              </span>
            )}
          </div>
        )}
      </CardHeader>

      <CardContent className="flex-1 overflow-hidden px-1 sm:px-3">
        {(source === "tabdeal" || source === "wallex") && (
          <div
            role="status"
            aria-live="polite"
            className={`mb-1.5 flex min-h-7 items-center gap-1.5 rounded-md border px-2 py-1 text-[9px] font-semibold leading-4 ${
              source === "tabdeal"
                ? "border-sky-500/25 bg-sky-500/[0.07] text-sky-200"
                : "border-amber-500/25 bg-amber-500/[0.07] text-amber-200"
            }`}
          >
            <Lock className="h-3 w-3 shrink-0" />
            <span>
              {source === "tabdeal"
                ? "تبدیل: فقط قیمت زنده و عمق بازار؛ هیچ تایم‌فریمی تحلیل یا سیگنال ندارد."
                : "والکس: فقط تایم‌فریم‌های ۱ ساعت و روزانه تحلیل می‌شوند؛ سایر بازه‌ها قفل هستند."}
            </span>
          </div>
        )}
        <Table className="w-full table-fixed">
          <TableHeader>
              <TableRow className="hover:bg-transparent border-b border-white/10">
              <TableHead className="w-[20%] border-b border-white/10 px-1 py-1 text-right text-[9px] text-gray-400 sm:w-[18%] sm:text-[10px]">تایم‌فریم</TableHead>
              <TableHead className="w-[32%] border-b border-white/10 px-1 py-1 text-center text-[9px] text-gray-400 sm:w-[30%] sm:text-[10px]">سیگنال</TableHead>
              <TableHead className="w-[18%] border-b border-white/10 px-1 py-1 text-center text-[9px] text-gray-400 sm:text-[10px]">اطمینان</TableHead>
              <TableHead className="w-[30%] border-b border-white/10 px-1 py-1 text-center text-[9px] text-gray-400 sm:w-[34%] sm:text-[10px]">نمودار</TableHead>
            </TableRow>
          </TableHeader>

          <TableBody>
            {(isTabdealSource || isWallexSource) && (
              <TableRow className="border-b border-white/10 bg-white/[0.025] hover:bg-white/[0.025]">
                <TableCell colSpan={4} className="px-2 py-2 text-center text-[10px] font-semibold leading-5 text-amber-200">
                  <span className="inline-flex items-center justify-center gap-1.5">
                    <Lock className="h-3 w-3 shrink-0" />
                    {isTabdealSource
                      ? "تبدیل فقط قیمت زنده و عمق بازار دارد؛ تحلیل و سیگنال ارائه نمی‌شود."
                      : "والکس فقط تایم‌فریم‌های ۱ ساعت و روزانه را تحلیل می‌کند؛ سایر بازه‌ها پشتیبانی نمی‌شوند."}
                  </span>
                </TableCell>
              </TableRow>
            )}
            {TIMEFRAMES.map((tf) => {
              const row = data[tf];
              const isActive = tf === timeframe;
              const isWallexUnsupported = isWallexSource && !["۱ ساعت", "روزانه"].includes(tf);
              const isAllowed = allowedTfs.includes(tf) && !isWallexUnsupported;
              const isHinting = showDisabledHint === tf;

              if (isTabdealSource) {
                return (
                  <TableRow key={tf} className={`${ROW_HEIGHT} border-white/10 cursor-not-allowed bg-white/[0.015]`}>
                    <TableCell className="text-right text-[10px] font-medium py-0 text-muted-foreground"><span className="inline-flex items-center gap-1"><Lock className="h-2.5 w-2.5" />{tf}</span></TableCell>
                    <TableCell colSpan={3} className="text-center text-[9px] font-medium text-gray-300 py-0">
                      فقط قیمت و عمق بازار؛ تحلیل و سیگنال ارائه نمی‌شود
                    </TableCell>
                  </TableRow>
                );
              }

              if (isWallexUnsupported) {
                return (
                  <TableRow key={tf} className={`${ROW_HEIGHT} border-white/10 cursor-not-allowed bg-white/[0.015]`}>
                    <TableCell className="text-right text-[10px] font-medium py-0 text-muted-foreground"><span className="inline-flex items-center gap-1"><Lock className="h-2.5 w-2.5" />{tf}</span></TableCell>
                    <TableCell colSpan={3} className="text-center text-[9px] font-medium text-gray-300 py-0">
                      تحلیل ندارد؛ والکس فقط ۱ ساعت و روزانه
                    </TableCell>
                  </TableRow>
                );
              }

              if (!isAllowed) {
                return (
                  <TableRow key={tf} onClick={() => handleRowClick(tf)} className={`${ROW_HEIGHT} cursor-not-allowed opacity-40 hover:bg-transparent border-white/10`}>
                    <TableCell className="py-0 text-right text-[10px] font-medium text-muted-foreground sm:text-[11px]">
                      <span className="inline-flex items-center justify-end gap-1"><Lock className="h-2.5 w-2.5 shrink-0" />{tf}</span>
                    </TableCell>
                    <TableCell colSpan={3} className="text-center text-[9px] text-muted-foreground py-0">
                    {isHinting 
                      ? (isTsetmc ? "بورس تهران فقط روزانه" : "برای این استراتژی غیرفعال است")
                      : (isTsetmc ? "غیرفعال برای بورس تهران" : "غیرفعال")
                    }
                  </TableCell>
                  </TableRow>
                );
              }

              if (!row) {
                const isWallexNoAnalysis = isWallexSource;
                return (
                  <TableRow
                    key={tf}
                    className={`${isWallexNoAnalysis ? "cursor-not-allowed opacity-50" : "opacity-60"} ${ROW_HEIGHT} border-white/10`}
                    onClick={isWallexNoAnalysis ? undefined : () => handleRowClick(tf)}
                  >
                    <TableCell className="text-right text-[10px] font-medium py-0 text-muted-foreground">
                      <span className="inline-flex items-center gap-1">
                        {isWallexNoAnalysis && <Lock className="h-2.5 w-2.5" />}
                        {tf}
                      </span>
                    </TableCell>
                    <TableCell colSpan={3} className="text-center text-[9px] font-medium text-gray-400 py-0">
                      {isWallexNoAnalysis
                        ? "برای این تایم‌فریم تحلیل ارائه نمی‌شود"
                        : "هنوز داده‌ای برای این بازه دریافت نشده است"}
                    </TableCell>
                  </TableRow>
                );
              }

              if (row.analysis_available === false) {
                return (
                  <TableRow key={tf} className={`cursor-not-allowed ${ROW_HEIGHT} border-white/10 bg-white/[0.015]`}>
                    <TableCell className="text-right text-[10px] font-medium py-0 text-muted-foreground"><span className="inline-flex items-center gap-1"><Lock className="h-2.5 w-2.5" />{tf}</span></TableCell>
                    <TableCell colSpan={3} className="text-center text-[9px] font-medium text-gray-400 py-0">
                      برای این تایم‌فریم تحلیل ارائه نمی‌شود
                    </TableCell>
                  </TableRow>
                );
              }

              const conf = row.confidence || 0;
              const dirFromBackend: Direction = row.direction === "long" ? "long" : row.direction === "short" ? "short" : "neutral";
              const isActiveSignal = isSignalActive(conf, row.direction || "neutral", row.signal || "", strategy, riskProfile);
              const isDirectional = dirFromBackend === "long" || dirFromBackend === "short";
              const confLevel = getConfidenceLevel(conf, isDirectional);

              // 🔴 تشخیص جهت بر اساس رشته سیگنال برای باکس
              const rawSignal = row.signal || "";
              const rawSignalUpper = rawSignal.toUpperCase();
              let effectiveDirection: Direction = dirFromBackend;
              if (rawSignalUpper.includes("LONG") || rawSignal.includes("خرید") || rawSignal.includes("صعودی")) {
                effectiveDirection = "long";
              } else if (rawSignalUpper.includes("SHORT") || rawSignal.includes("فروش") || rawSignal.includes("نزولی")) {
                effectiveDirection = "short";
              }

              // 🔴 تعیین نوع نمایش سیگنال
              let displaySignal = "خنثی";
              let statusText = "";

              if (isActiveSignal) {
                displaySignal = translateSignal(rawSignal);
                statusText = "فعال";
              } else if (rawSignal.includes("در حال تشکیل") || conf >= 25) {
                displaySignal = "در حال تشکیل";
                statusText = "در حال تشکیل";
              } else if (rawSignal.includes("دور") || conf >= 10) {
                displaySignal = "دور";
                statusText = "دور";
              } else {
                displaySignal = "خنثی";
                statusText = "خنثی";
              }

              // 🔴 تعیین استایل سیگنال
              const sigClass = getSignalStyle(effectiveDirection, confLevel, isActiveSignal, statusText);
              
              // رنگ نوار درصد
              const confStyle = CONF_BAR_COLOR[confLevel];

              // 🔴 نمودار همیشه رنگ خودش رو داره
              const sparkColor = sparkColorFromSignal(rawSignal);

              const rowClass = isActive
                ? "cursor-pointer transition-all duration-200 bg-white/[0.02] border-r-2 border-[#d6ad60]"
                : "cursor-pointer transition-all duration-200 hover:bg-[#d6ad60]/5 border-r-2 border-transparent";

              const goldenMark = (confLevel === "golden" && isActiveSignal) ? "💎 " : "";

              return (
                <TableRow key={tf} onClick={() => handleRowClick(tf)} className={`${rowClass} ${ROW_HEIGHT} border-white/10`}>
                  <TableCell className="text-right text-[10px] sm:text-[11px] font-medium py-0 rounded-r-md">
                    <span className={isActive ? "text-[#d6ad60] font-bold" : "text-gray-300"}>{tf}</span>
                  </TableCell>
                  <TableCell className="text-center py-0">
                    <span className={`inline-flex w-full max-w-[110px] items-center justify-center rounded border px-1 sm:px-1.5 py-0.5 text-[9px] sm:text-[10px] font-bold tracking-wide transition-all duration-300 ${sigClass}`}>
                      {goldenMark}{displaySignal}
                    </span>
                  </TableCell>
                  <TableCell className="text-center py-0">
                    <div className="leading-none flex flex-col items-center justify-center gap-1.5">
                      <div className="num text-[11px] sm:text-[12px] font-bold" style={{ color: isActiveSignal ? confStyle.text : "#475569" }}>
                        {`${conf}%`}
                      </div>
                      <div className="h-1 w-10 sm:w-12 overflow-hidden rounded-full bg-white/5">
                        <div className="h-full rounded-full transition-all duration-500" style={{ width: `${conf}%`, background: isActiveSignal ? confStyle.bar : "#334155", boxShadow: isActiveSignal ? `0 0 8px ${confStyle.bar}` : "none" }} />
                      </div>
                    </div>
                  </TableCell>
                  <TableCell className="text-center px-1 py-0 rounded-l-md">
                    <MiniSparkline data={row.close_series || []} height={22} color={sparkColor} className="mx-auto w-14 sm:w-20 opacity-80" />
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}