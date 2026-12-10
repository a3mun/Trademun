"use client";

import { useEffect, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import {
  Settings,
  Check,
  Lock,
  Sparkles,
  TrendingUp,
  Building2,
  Target,
  Wallet,
  Zap,
  Shield,
} from "lucide-react";
import { useAppStore } from "@/store/useAppStore";
import { SOURCE_BY_KEY } from "@/lib/sources";
import { useIsTouchDevice } from "@/lib/hooks/useDeviceType";
import { InfoToast } from "@/components/ui/info-toast";
import type { Timeframe, Source } from "@/lib/types";

const EXCHANGES_MAJOR: { name: string; logo: string; value: Source }[] = [
  { name: "نوبیتکس", logo: "/logos/nobitex.png", value: "nobitex" },
  { name: "بیت‌پین", logo: "/logos/bitpin.png", value: "bitpin" },
  { name: "والکس", logo: "/logos/wallex.png", value: "wallex" },
  { name: "تبدیل", logo: "/logos/tabdeal.png", value: "tabdeal" },
  { name: "بورس تهران", logo: "/logos/tsetmc.png", value: "tsetmc" },
  { name: "فارکس", logo: "/logos/biquote.png", value: "forex" },
];

const EXCHANGES_COMING_SOON = [
  { name: "رمزینکس", logo: "/logos/ramzinex.png" },
  { name: "توبیت", logo: "/logos/toobit.png" },
  { name: "بینگ‌ایکس", logo: "/logos/bingx.png" },
  { name: "بیت۲۴", logo: "/logos/bit24.png" },
];

const EXCHANGES_GOLD = [
  { name: "آلفا گلد", logo: "/logos/alfagold.png" },
  { name: "دریا گلد", logo: "/logos/daryagold.png" },
];

const TIMEFRAMES: Timeframe[] = [
  "۱ دقیقه", "۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت", "روزانه",
];

const TF_ALLOWED_BY_STRATEGY: Record<string, Timeframe[]> = {
  scalp: ["۱ دقیقه", "۵ دقیقه"],
  swing: TIMEFRAMES,
  position: ["۳۰ دقیقه", "۱ ساعت", "روزانه"],
};

const STRATEGIES = [
  {
    key: "scalp" as const,
    icon: Sparkles,
    label: "اسکالپ",
    hint: "سریع",
    tooltip: "⚡ اسکالپ: نوسان‌گیری سریع (۱-۵ دقیقه)\n🔒 فقط با فیوچرز + جسورانه",
  },
  {
    key: "swing" as const,
    icon: TrendingUp,
    label: "سوئینگ",
    hint: "میان‌مدت",
    tooltip: "🌊 سوئینگ: معاملات میان‌مدت\n✓ انعطاف‌پذیر — هر بازاری",
  },
  {
    key: "position" as const,
    icon: Building2,
    label: "پوزیشن",
    hint: "بلندمدت",
    tooltip: "🏛 پوزیشن: سرمایه‌گذاری بلندمدت\n✓ ۳۰ دقیقه تا روزانه",
  },
];

export function SettingsPanel() {
  const {
    ticker,
    source,
    timeframe,
    marketType,
    riskProfile,
    strategy,
    setSource,
    setTimeframe,
    setMarketType,
    setRiskProfile,
    setStrategy,
    forceSelectSymbol,
  } = useAppStore();

  const isTouch = useIsTouchDevice();
  const [toast, setToast] = useState<string | null>(null);

  // Repair previously persisted Wallex + scalp settings so valid rows remain selectable.
  useEffect(() => {
    if (source !== "wallex" || strategy !== "scalp") return;
    setStrategy("swing");
    if (!["۱ ساعت", "روزانه"].includes(timeframe)) {
      setTimeframe("۱ ساعت");
    }
  }, [source, strategy, timeframe, setStrategy, setTimeframe]);

  const isTsetmc = Boolean(ticker) && ticker.charCodeAt(0) > 127;
  const selectedMeta = SOURCE_BY_KEY[source];
  const isWallex = selectedMeta?.value === "wallex";
  const isTabdeal = selectedMeta?.value === "tabdeal";
  const sourceUnsupportedTfs = selectedMeta?.unsupportedTfs || [];

  const allowedTfs = TF_ALLOWED_BY_STRATEGY[strategy] || TIMEFRAMES;
  const validStrategyTfs = allowedTfs.filter(
    (tf) => !sourceUnsupportedTfs.includes(tf) && !isTabdeal
  );
  const isSpotLocked = strategy === "scalp";
  const isConservativeLocked = strategy === "scalp";

  const handleStrategyClick = (
    key: "scalp" | "swing" | "position",
    tooltip: string
  ) => {
    if (isTsetmc && key === "scalp") {
      if (isTouch) setToast("بورس تهران: اسکالپ معنی ندارد — سوئینگ یا پوزیشن");
      return;
    }
    if (isWallex && key === "scalp") {
      setToast("والکس فقط تایم‌فریم یک ساعت و روزانه دارد؛ سوئینگ یا پوزیشن را انتخاب کنید.");
      return;
    }
    setStrategy(key);
    if (isTouch) setToast(tooltip);
  };

  const handleSourceChange = (newSource: Source) => {
    const currentSource = source;

    if (newSource === "tsetmc") {
      forceSelectSymbol("فولاد", "فولاد", "tsetmc");
    } else if (newSource === "forex") {
      forceSelectSymbol("XAU-USD", "انس طلا", "forex");
    } else {
      const wasSpecial = currentSource === "tsetmc" || currentSource === "forex";
      if (wasSpecial) {
        forceSelectSymbol("BTC-USD", "بیت‌کوین", newSource);
      } else {
        setSource(newSource);
      }
    }

    if (newSource === "wallex") {
      // Wallex فقط تایم‌فریم‌های یک‌ساعت و روزانه را پشتیبانی می‌کند؛
      // ورود با تنظیم قبلی اسکالپ نباید همه ردیف‌های جدول را غیرفعال کند.
      if (strategy === "scalp") setStrategy("swing");
      if (
        strategy === "scalp" ||
        SOURCE_BY_KEY.wallex?.unsupportedTfs?.includes(timeframe)
      ) {
        setTimeframe("۱ ساعت");
      }
    }
  };

  const strategyLabel = STRATEGIES.find((s) => s.key === strategy)?.label || "";
  const marketLabel = marketType === "spot" ? "اسپات" : "فیوچرز";
  const riskLabel = riskProfile === "aggressive" ? "جسورانه" : "محافظانه";

  return (
    <>
      <InfoToast message={toast} onClose={() => setToast(null)} />

      <Card className="text-sm border-white/5 bg-[#051118] shadow-xl">
        <CardHeader className="px-3 py-1 pb-1.5 border-b border-white/5">
          <CardTitle className="flex items-center gap-2 text-sm font-display text-gray-100">
            <Settings className="h-4 w-4 text-[#d6ad60]" />
            تنظیمات
          </CardTitle>
          <div className="mt-0.5 flex flex-wrap items-center gap-1">
            <span className="rounded border border-[#d6ad60]/30 bg-[#d6ad60]/10 px-1.5 py-0.5 text-[7px] font-extrabold text-[#d6ad60]">
              {isTsetmc ? "تحلیل روزانه" : strategyLabel}
            </span>
            <span className="rounded border border-white/5 bg-white/5 px-1.5 py-0.5 text-[7px] font-extrabold text-gray-300">
              {marketLabel}
            </span>
            <span className="rounded border border-white/5 bg-white/5 px-1.5 py-0.5 text-[7px] font-extrabold text-gray-300">
              {riskLabel}
            </span>
            <span className="rounded border border-white/5 bg-white/5 px-1.5 py-0.5 text-[7px] font-extrabold text-gray-300">
              {timeframe}
            </span>
          </div>
        </CardHeader>
        <CardContent className="space-y-2 px-2 pb-3 pt-0">
          {/* ═══ ۱. صرافی ═══ */}
          <div className="space-y-1.5">
            <label className="text-[10px] font-medium text-gray-400">
              صرافی
            </label>
            <div className="grid grid-cols-3 gap-1.5">
              {EXCHANGES_MAJOR.map((s) => {
                const isActive = source === s.value;
                const hasNote = Boolean(
                  SOURCE_BY_KEY[s.value]?.note ||
                    SOURCE_BY_KEY[s.value]?.unsupportedTfs?.length
                );
                const textColor = isActive ? "text-[#101827]" : "text-gray-300";

                const inner = (
                  <>
                    {isActive && (
                      <span className="absolute -top-1 -right-1 flex h-3 w-3 items-center justify-center rounded-full bg-[#10b981] text-white shadow-sm z-10">
                        <Check className="h-1.5 w-1.5" strokeWidth={4} />
                      </span>
                    )}
                    <img
                      src={s.logo}
                      alt={s.name}
                      className={`h-4 w-4 object-contain ${
                        isActive ? "" : "opacity-80"
                      }`}
                    />
                    <span className={`text-[10px] font-extrabold ${textColor}`}>
                      {s.name}
                    </span>
                  </>
                );

                const btnClass = `relative flex flex-col items-center justify-center gap-0.5 rounded-lg border py-1.5 px-1 transition-all ${
                  isActive
                    ? "border-[#d6ad60]/50 bg-gradient-to-b from-[#e8c67a] to-[#c4984d] text-[#101827] shadow-[0_2px_10px_rgba(214,173,96,0.3)]"
                    : "border-white/5 bg-white/5 hover:bg-white/10 active:scale-95"
                }`;

                if (!hasNote) {
                  return (
                    <button
                      key={s.value}
                      onClick={() => handleSourceChange(s.value)}
                      className={btnClass}
                    >
                      {inner}
                    </button>
                  );
                }

                return (
                  <Tooltip key={s.value}>
                    <TooltipTrigger
                      render={
                        <button
                          onClick={() => handleSourceChange(s.value)}
                          className={btnClass}
                        />
                      }
                    >
                      {inner}
                    </TooltipTrigger>
                    <TooltipContent>
                      <p className="text-[10px]">
                        {SOURCE_BY_KEY[s.value]?.note}
                      </p>
                    </TooltipContent>
                  </Tooltip>
                );
              })}
            </div>
          </div>

          {/* ═══ ۲. به‌زودی ═══ */}
          <div className="flex items-center gap-1.5 text-[8px] text-gray-500">
            <span className="shrink-0">به‌زودی:</span>
            <div className="flex flex-wrap items-center gap-1">
              {EXCHANGES_COMING_SOON.map((s, i) => {
                const isRemoved = "isRemoved" in s && s.isRemoved;
                const reason =
                  "reason" in s
                    ? (s as { reason: string }).reason
                    : `${s.name} — به‌زودی`;

                return (
                  <Tooltip key={i}>
                    <TooltipTrigger
                      render={
                        <div
                          className={`flex items-center gap-0.5 rounded border px-1 py-0.5 ${
                            isRemoved
                              ? "border-red-500/20 bg-red-500/5 opacity-60"
                              : "border-dashed border-white/5 bg-white/5 opacity-70"
                          }`}
                        />
                      }
                    >
                      <img
                        src={s.logo}
                        alt={s.name}
                        className="h-2.5 w-2.5 object-contain grayscale"
                      />
                      <span
                        className={`text-[7px] font-bold ${
                          isRemoved
                            ? "text-red-400/70 line-through"
                            : "text-gray-400"
                        }`}
                      >
                        {s.name}
                      </span>
                    </TooltipTrigger>
                    <TooltipContent>
                      <p className="text-[10px]">{reason}</p>
                    </TooltipContent>
                  </Tooltip>
                );
              })}
            </div>
          </div>

          {/* ═══ ۳. انس طلا ═══ */}
          <div className="flex items-center justify-between gap-2 rounded-md border border-[#d6ad60]/20 bg-[#d6ad60]/5 px-2 py-1.5">
            <div className="flex items-center gap-1.5">
              <div className="flex items-center gap-1.5">
                {EXCHANGES_GOLD.map((s, i) => (
                  <div key={i} className="flex items-center gap-0.5">
                    <img
                      src={s.logo}
                      alt={s.name}
                      className="h-3.5 w-3.5 object-contain"
                    />
                    <span className="text-[7px] text-[#d6ad60]/80 font-bold">
                      {s.name}
                    </span>
                  </div>
                ))}
              </div>
            </div>
            <span className="text-[7px] text-gray-500 whitespace-nowrap font-bold">
              فقط با نصب افزونه کروم
            </span>
          </div>

          {/* ═══ هشدارها ═══ */}
          {isWallex && (
            <p className="rounded-md border border-amber-500/20 bg-amber-500/5 px-2 py-1 text-[8px] text-amber-400">
              ⚠️ والکس: فقط ۱ ساعت و روزانه
            </p>
          )}
          {isTabdeal && (
            <p className="rounded-md border border-sky-500/20 bg-sky-500/5 px-2 py-1 text-[8px] leading-4 text-sky-300">
              تبدیل: فقط قیمت زنده و عمق بازار؛ تحلیل و سیگنال ارائه نمی‌شود.
            </p>
          )}
          {!isTsetmc && selectedMeta?.unsupportedTfs?.length && !isWallex && (
            <p className="rounded-md border border-yellow-500/20 bg-yellow-500/5 px-2 py-1 text-[8px] text-yellow-500">
              ℹ️ بدون {selectedMeta.unsupportedTfs.join("، ")}
            </p>
          )}

          {!isTsetmc && (
            <>
          {/* ═══ ۴. استراتژی ═══ */}
          <div className="space-y-1.5">
            <label className="flex items-center justify-between text-[10px] font-medium text-gray-400">
              <span className="flex items-center gap-1">
                <Target className="h-3 w-3 text-[#d6ad60]" />
                استراتژی
              </span>
              <span className="text-[8px] text-[#d6ad60]/70">
                {isTabdeal
                  ? "تحلیل ندارد"
                  : isWallex && strategy === "scalp"
                    ? "اسکالپ پشتیبانی نمی‌شود"
                    : `${validStrategyTfs.length} TF معتبر`}
              </span>
            </label>
            <div className="grid grid-cols-3 gap-1.5">
              {STRATEGIES.map((s) => {
                const isActive = strategy === s.key;
                const isLocked = (isTsetmc || isWallex) && s.key === "scalp";
                const Icon = s.icon;

                return (
                  <Tooltip key={s.key}>
                    <TooltipTrigger
                      render={
                        <button
                          onClick={() => handleStrategyClick(s.key, s.tooltip)}
                          className={`relative rounded-lg border py-1.5 px-1 transition-all active:scale-95 ${
                            isActive
                              ? "border-[#d6ad60]/50 bg-gradient-to-b from-[#e8c67a] to-[#c4984d] text-[#101827] shadow-[0_2px_10px_rgba(214,173,96,0.3)]"
                              : "border-white/5 bg-white/5 text-gray-300 hover:bg-white/10"
                          } ${isLocked ? "opacity-60" : ""}`}
                        />
                      }
                    >
                      <div className="flex min-h-5 items-center justify-center gap-1">
                        <Icon className="h-3 w-3 shrink-0" />
                        <span className="text-[9px] font-extrabold">
                          {s.label}
                        </span>
                        {isLocked && (
                          <Lock className="h-2.5 w-2.5 shrink-0 opacity-80" />
                        )}
                      </div>
                    </TooltipTrigger>
                    <TooltipContent>
                      <p className="text-[10px] whitespace-pre-line">
                        {isWallex && s.key === "scalp"
                          ? "والکس فقط تایم‌فریم یک ساعت و روزانه دارد؛ اسکالپ در این منبع قابل استفاده نیست."
                          : s.tooltip}
                      </p>
                    </TooltipContent>
                  </Tooltip>
                );
              })}
            </div>
          </div>
            </>
          )}

          {/* ═══ ۵. نوع بازار ═══ */}
          <div className="space-y-1.5">
            <label className="text-[10px] font-medium text-gray-400">
              نوع بازار
            </label>
            <div className="grid grid-cols-2 gap-1.5">
              <Button
                size="sm"
                onClick={() => setMarketType("spot")}
                disabled={isSpotLocked}
                className={`h-8 text-[10px] font-extrabold rounded-lg transition-all flex items-center justify-center gap-1.5 ${
                  marketType === "spot"
                    ? "bg-gradient-to-b from-[#e8c67a] to-[#c4984d] text-[#101827] border-none shadow-[0_2px_10px_rgba(214,173,96,0.3)] hover:opacity-90"
                    : "border border-white/5 text-gray-300 hover:bg-white/10 bg-white/5"
                } ${isSpotLocked ? "opacity-40 cursor-not-allowed" : ""}`}
              >
                <Wallet className="h-3 w-3" />
                اسپات
              </Button>
              <Button
                size="sm"
                onClick={() => setMarketType("futures")}
                disabled={isTsetmc}
                className={`h-8 text-[10px] font-extrabold rounded-lg transition-all flex items-center justify-center gap-1.5 ${
                  marketType === "futures"
                    ? "bg-gradient-to-b from-[#e8c67a] to-[#c4984d] text-[#101827] border-none shadow-[0_2px_10px_rgba(214,173,96,0.3)] hover:opacity-90"
                    : "border border-white/5 text-gray-300 hover:bg-white/10 bg-white/5"
                } ${isTsetmc ? "opacity-40 cursor-not-allowed" : ""}`}
              >
                <TrendingUp className="h-3 w-3" />
                فیوچرز
              </Button>
            </div>
          </div>

          {/* ═══ ۶. پروفایل ریسک ═══ */}
          <div className="space-y-1.5">
            <label className="text-[10px] font-medium text-gray-400">
              پروفایل ریسک
            </label>
            <div className="grid grid-cols-2 gap-1.5">
              <Button
                size="sm"
                onClick={() => setRiskProfile("aggressive")}
                className={`h-8 text-[10px] font-extrabold rounded-lg transition-all flex items-center justify-center gap-1.5 ${
                  riskProfile === "aggressive"
                    ? "bg-gradient-to-b from-[#e8c67a] to-[#c4984d] text-[#101827] border-none shadow-[0_2px_10px_rgba(214,173,96,0.3)] hover:opacity-90"
                    : "border border-white/5 text-gray-300 hover:bg-white/10 bg-white/5"
                }`}
              >
                <Zap className="h-3 w-3" />
                جسورانه
              </Button>
              <Button
                size="sm"
                onClick={() => setRiskProfile("conservative")}
                disabled={isConservativeLocked}
                className={`h-8 text-[10px] font-extrabold rounded-lg transition-all flex items-center justify-center gap-1.5 ${
                  riskProfile === "conservative"
                    ? "bg-gradient-to-b from-[#e8c67a] to-[#c4984d] text-[#101827] border-none shadow-[0_2px_10px_rgba(214,173,96,0.3)] hover:opacity-90"
                    : "border border-white/5 text-gray-300 hover:bg-white/10 bg-white/5"
                } ${isConservativeLocked ? "opacity-40 cursor-not-allowed" : ""}`}
              >
                <Shield className="h-3 w-3" />
                محتاطانه
              </Button>
            </div>
          </div>

          {/* ═══ ۷. تایم‌فریم ═══ */}
          <div className="space-y-1.5">
            <label className="text-[10px] font-medium text-gray-400">
              تایم‌فریم
            </label>
            <div className="grid grid-cols-3 gap-1.5">
              {TIMEFRAMES.map((tf) => {
                const isActive = timeframe === tf;
                const isTsetmcLocked = isTsetmc && tf !== "روزانه";
                const isSourceLocked = isTabdeal || sourceUnsupportedTfs.includes(tf);
                const isStrategyLocked = !allowedTfs.includes(tf);
                const isDisabled = isTsetmcLocked || isSourceLocked || isStrategyLocked;

                return (
                  <Tooltip key={tf}>
                    <TooltipTrigger
                      render={
                        <button
                          onClick={() => !isDisabled && setTimeframe(tf)}
                          disabled={isDisabled}
                          className={`rounded-lg border py-1.5 text-[10px] font-extrabold transition-all ${
                            isActive
                              ? "border-[#d6ad60]/50 bg-gradient-to-b from-[#e8c67a] to-[#c4984d] text-[#101827] shadow-[0_2px_10px_rgba(214,173,96,0.3)]"
                              : "border-white/5 bg-white/5 text-gray-300 hover:bg-white/10"
                          } ${
                            isDisabled
                              ? "opacity-30 cursor-not-allowed"
                              : "active:scale-95"
                          }`}
                        />
                      }
                    >
                      {tf}
                    </TooltipTrigger>
                    {isDisabled && (
                      <TooltipContent>
                        <p className="text-[10px]">
                          {isTsetmcLocked
                            ? "بورس تهران فقط روزانه"
                            : isTabdeal
                              ? "تبدیل: تحلیل تایم‌فریم ارائه نمی‌شود"
                              : isSourceLocked && isWallex
                                ? "والکس: فقط یک ساعت و روزانه معتبرند"
                                : isSourceLocked
                                  ? "این تایم‌فریم برای منبع انتخاب‌شده معتبر نیست"
                                  : `با «${
                                      STRATEGIES.find((s) => s.key === strategy)
                                        ?.label
                                    }» سازگار نیست`}
                        </p>
                      </TooltipContent>
                    )}
                  </Tooltip>
                );
              })}
            </div>
          </div>
        </CardContent>
      </Card>
    </>
  );
}