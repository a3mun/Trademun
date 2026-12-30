import React, { useState } from "react";

export type RiskProfileId = "conservative" | "balanced" | "aggressive";

export interface RiskProfilePreset {
  id: RiskProfileId;
  stopIndex: 0 | 1 | 2;
  label: string;
  maxLeverage: number;
  riskPerTradePct: number;
  maxDailyLossPct: number;
}

export const RISK_PROFILE_PRESETS: readonly RiskProfilePreset[] = [
  {
    id: "conservative",
    stopIndex: 0,
    label: "محتاط",
    maxLeverage: 3,
    riskPerTradePct: 0.5,
    maxDailyLossPct: 3,
  },
  {
    id: "balanced",
    stopIndex: 1,
    label: "متعادل",
    maxLeverage: 4,
    riskPerTradePct: 1.5,
    maxDailyLossPct: 6,
  },
  {
    id: "aggressive",
    stopIndex: 2,
    label: "جسورتر",
    maxLeverage: 10,
    riskPerTradePct: 2.5,
    maxDailyLossPct: 10,
  },
] as const;

export interface RiskProfileSliderProps {
  value?: RiskProfileId;
  onChange: (profile: RiskProfileId, presetValues: RiskProfilePreset) => void;
  autoLeverage?: boolean;
  onAutoLeverageChange?: (enabled: boolean) => void;
  advancedOpenDefault?: boolean;
  children?: React.ReactNode;
}

export const RiskProfileSlider: React.FC<RiskProfileSliderProps> = ({
  value = "balanced",
  onChange,
  autoLeverage,
  onAutoLeverageChange,
  advancedOpenDefault = false,
  children,
}) => {
  const [advancedOpen, setAdvancedOpen] = useState<boolean>(advancedOpenDefault);

  const activePreset =
    RISK_PROFILE_PRESETS.find((preset) => preset.id === value) ?? RISK_PROFILE_PRESETS[1];
  const progressPct = (activePreset.stopIndex / 2) * 100;

  const handleSelectPreset = (preset: RiskProfilePreset) => {
    onChange(preset.id, preset);
  };

  const handleRangeChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const idx = Number(event.target.value);
    const nextPreset = RISK_PROFILE_PRESETS[idx] ?? RISK_PROFILE_PRESETS[1];
    handleSelectPreset(nextPreset);
  };

  return (
    <div
      dir="rtl"
      className="rounded-xl border border-[#d6ad60]/25 bg-[#0f1115] p-4 text-[#f3efe6] shadow-sm"
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold text-[#f3efe6]">پروفایل ریسک</span>
        <div
          dir="ltr"
          className="inline-flex items-center gap-1.5 rounded-full border border-[#d6ad60]/35 bg-[#191d24] px-3 py-1 text-xs font-medium text-[#d6ad60] tabular-nums"
        >
          <span>{activePreset.maxLeverage}x</span>
          <span className="text-[#d6ad60]/40">·</span>
          <span dir="rtl" className="text-[#d8d1c2]">
            ریسک{" "}
            <span dir="ltr" className="font-semibold text-[#f3efe6] tabular-nums">
              {activePreset.riskPerTradePct}%
            </span>
          </span>
          <span className="text-[#d6ad60]/40">·</span>
          <span dir="rtl" className="text-[#d8d1c2]">
            ضرر روزانه{" "}
            <span dir="ltr" className="font-semibold text-[#f3efe6] tabular-nums">
              {activePreset.maxDailyLossPct}%
            </span>
          </span>
        </div>
      </div>

      {/* 3-stop visual slider */}
      <div dir="ltr" className="relative px-1 py-2">
        <div className="relative h-2 w-full rounded-full bg-[#242a35]">
          <div
            className="absolute left-0 top-0 h-2 rounded-full bg-[#d6ad60] transition-all duration-150"
            style={{ width: `${progressPct}%` }}
          />
          <input
            type="range"
            min={0}
            max={2}
            step={1}
            value={activePreset.stopIndex}
            onChange={handleRangeChange}
            aria-label="پروفایل ریسک"
            className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
          />
          <div
            className="pointer-events-none absolute top-1/2 h-5 w-5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-[#0f1115] bg-[#d6ad60] shadow-[0_0_0_3px_rgba(214,173,96,0.22)] transition-all duration-150"
            style={{ left: `${progressPct}%` }}
          />
        </div>

        <div className="mt-3 grid grid-cols-3 gap-2">
          {RISK_PROFILE_PRESETS.map((preset) => {
            const isActive = preset.id === activePreset.id;
            return (
              <button
                key={preset.id}
                type="button"
                dir="rtl"
                onClick={() => handleSelectPreset(preset)}
                className={`flex flex-col items-center gap-1 rounded-lg border px-2 py-2 text-center transition ${
                  isActive
                    ? "border-[#d6ad60]/60 bg-[#d6ad60]/12 text-[#f3efe6]"
                    : "border-[#2a313e] bg-[#151820] text-[#b4bac6] hover:border-[#d6ad60]/35 hover:text-[#f3efe6]"
                }`}
              >
                <span className="text-xs font-semibold">{preset.label}</span>
                <span
                  dir="ltr"
                  className={`text-[11px] tabular-nums ${
                    isActive ? "text-[#d6ad60]" : "text-[#8b93a3]"
                  }`}
                >
                  {preset.maxLeverage}x · {preset.riskPerTradePct}% · {preset.maxDailyLossPct}%
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* 1-line helper */}
      <p className="mt-2.5 text-xs leading-relaxed text-[#a8b0bf]">
        ریسک هر موقعیت: بیشترین ضرر مجاز در صورت فعال شدن حد ضرر یک معامله است.
      </p>

      {/* Optional auto-leverage toggle and ceiling note */}
      {typeof autoLeverage === "boolean" && (
        <div className="mt-3 flex items-start justify-between gap-3 rounded-lg border border-[#2a313e] bg-[#14171f] px-3 py-2.5">
          <div className="space-y-0.5">
            <div className="text-xs font-medium text-[#f3efe6]">اهرم خودکار</div>
            <p className="text-[11px] leading-relaxed text-[#9ea6b5]">
              در صورت فعال بودن، اهرم خودکار همواره محدود به سقف پروفایل انتخاب‌شده (
              <span dir="ltr" className="font-semibold text-[#d6ad60] tabular-nums">
                {activePreset.maxLeverage}x
              </span>
              ) باقی می‌ماند.
            </p>
          </div>
          {onAutoLeverageChange && (
            <button
              type="button"
              role="switch"
              aria-checked={autoLeverage}
              onClick={() => onAutoLeverageChange(!autoLeverage)}
              className={`relative mt-0.5 h-5 w-9 shrink-0 rounded-full transition ${
                autoLeverage ? "bg-[#d6ad60]" : "bg-[#2c3340]"
              }`}
            >
              <span
                className={`absolute top-0.5 h-4 w-4 rounded-full bg-[#0f1115] transition-all ${
                  autoLeverage ? "right-0.5" : "left-0.5"
                }`}
              />
            </button>
          )}
        </div>
      )}

      {/* Collapsed-by-default advanced settings disclosure */}
      {children !== undefined && (
        <div className="mt-3 border-t border-[#232833] pt-3">
          <button
            type="button"
            aria-expanded={advancedOpen}
            onClick={() => setAdvancedOpen((prev) => !prev)}
            className="flex w-full items-center justify-between text-xs font-medium text-[#c9d0dc] transition hover:text-[#d6ad60]"
          >
            <span>تنظیمات پیشرفته (دستی)</span>
            <span className="text-[10px] text-[#8b93a3]">{advancedOpen ? "▲" : "▼"}</span>
          </button>
          {advancedOpen && <div className="mt-3">{children}</div>}
        </div>
      )}
    </div>
  );
};

export default RiskProfileSlider;
