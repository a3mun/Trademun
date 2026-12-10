"use client";

/**
 * CryptoIcon — لوگوی کریپتو + آیکون‌های اختصاصی فارکس/کالا/شاخص
 * ============================================================
 * نسخه ۳.۰ — فاز ۱۶.۶
 *
 * ═══ تغییرات ═══
 *   • افزودن آیکون‌های اختصاصی برای نمادهای فارکس (طلا، نقره، نفت، شاخص‌ها)
 *   • نمایش ساده لوگوی اصلی بدون افکت نئونی
 */

import { useState } from "react";
import { 
  Coins, Gem, Droplet, DollarSign, BarChart3, 
  TrendingUp, Landmark, Banknote, CircleDollarSign
} from "lucide-react";
import {
  getCryptoIconUrl,
  isCryptoTicker,
} from "@/lib/crypto-icons";

interface Props {
  ticker: string;
  size?: "sm" | "md" | "lg";
  className?: string;
  alt?: string;
  priority?: boolean;
}

const SIZE_CLASSES = {
  sm: "h-4 w-4 text-[8px]",
  md: "h-5 w-5 text-[9px]",
  lg: "h-6 w-6 text-[11px]",
};

// ═══ آیکون‌های اختصاصی برای نمادهای فارکس/کالا/شاخص ═══
const FOREX_ICON_MAP: Record<string, React.ReactNode> = {
  "XAU-USD": <Coins className="h-full w-full text-[#d6ad60]" />,           // طلا
  "XAG-USD": <Coins className="h-full w-full text-slate-300" />,           // نقره
  "USOIL-USD": <Droplet className="h-full w-full text-slate-500" />,       // نفت WTI
  "UKOIL-USD": <Droplet className="h-full w-full text-amber-700" />,       // نفت برنت
  "DXY-USD": <DollarSign className="h-full w-full text-green-500" />,      // شاخص دلار
  "US500-USD": <BarChart3 className="h-full w-full text-blue-500" />,      // S&P 500
  "US30-USD": <TrendingUp className="h-full w-full text-indigo-500" />,    // داوجونز
  "USTEC-USD": <BarChart3 className="h-full w-full text-purple-500" />,    // ناسداک
  "EUR-USD": <Landmark className="h-full w-full text-sky-400" />,          // یورو
  "GC=F": <Coins className="h-full w-full text-[#d6ad60]" />,              // (در صورتی که استفاده شد)
};

export function CryptoIcon({
  ticker,
  size = "sm",
  className = "",
  alt,
  priority = false,
}: Props) {
  const [errored, setErrored] = useState(false);

  if (!ticker) return null;

  // ۱. بررسی اینکه آیا نماد فارکس/کالا است؟ (با آیکون اختصاصی)
  const forexIcon = FOREX_ICON_MAP[ticker];
  if (forexIcon) {
    return (
      <div
        className={`${SIZE_CLASSES[size]} shrink-0 flex items-center justify-center ${className}`}
        title={alt || ticker}
      >
        {forexIcon}
      </div>
    );
  }

  // ۲. اگر کریپتو بود
  if (isCryptoTicker(ticker)) {
    const base = ticker.split("-")[0];
    const firstChar = base[0]?.toUpperCase() || "?";
    const sizeClass = SIZE_CLASSES[size];

    if (errored) {
      return (
        <div
          className={`${sizeClass} shrink-0 flex items-center justify-center font-semibold text-muted-foreground ${className}`}
          aria-label={alt || ticker}
          title={base}
        >
          {firstChar}
        </div>
      );
    }

    return (
      <img
        src={getCryptoIconUrl(ticker)}
        alt={alt || ticker}
        className={`${sizeClass} shrink-0 object-contain ${className}`}
        width={size === "sm" ? 16 : size === "md" ? 20 : 24}
        height={size === "sm" ? 16 : size === "md" ? 20 : 24}
        loading={priority ? "eager" : "lazy"}
        decoding="async"
        fetchPriority={priority ? "high" : "auto"}
        onError={() => setErrored(true)}
      />
    );
  }

  // ۳. اگر نه کریپتو بود و نه فارکس، null برگردان
  return null;
}