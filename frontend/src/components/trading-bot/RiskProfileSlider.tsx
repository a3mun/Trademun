"use client";

import React, { useState } from "react";
import { ChevronDown, Shield, Zap } from "lucide-react";

export type RiskProfileId = "conservative" | "balanced" | "aggressive";

export interface RiskProfilePreset {
  id: RiskProfileId;
  stopIndex: number;
  label: string;
  maxLeverage: number;
  riskPerTradePct: number;
  maxDailyLossPct: number;
}

export const RISK_STEP_PRESETS: readonly RiskProfilePreset[] = [
  { id: "conservative", stopIndex: 1, label: "محتاط", maxLeverage: 1, riskPerTradePct: 0.4, maxDailyLossPct: 2.0 },
  { id: "conservative", stopIndex: 2, label: "محتاط", maxLeverage: 2, riskPerTradePct: 0.5, maxDailyLossPct: 2.5 },
  { id: "conservative", stopIndex: 3, label: "محتاط", maxLeverage: 3, riskPerTradePct: 0.6, maxDailyLossPct: 3.0 },
  { id: "balanced", stopIndex: 4, label: "متعادل", maxLeverage: 4, riskPerTradePct: 1.0, maxDailyLossPct: 4.5 },
  { id: "balanced", stopIndex: 5, label: "متعادل", maxLeverage: 5, riskPerTradePct: 1.25, maxDailyLossPct: 5.5 },
  { id: "aggressive", stopIndex: 6, label: "جسور", maxLeverage: 6, riskPerTradePct: 1.5, maxDailyLossPct: 6.5 },
  { id: "aggressive", stopIndex: 7, label: "جسور", maxLeverage: 7, riskPerTradePct: 1.75, maxDailyLossPct: 7.5 },
  { id: "aggressive", stopIndex: 8, label: "جسور", maxLeverage: 8, riskPerTradePct: 2.0, maxDailyLossPct: 8.5 },
  { id: "aggressive", stopIndex: 9, label: "جسور", maxLeverage: 9, riskPerTradePct: 2.25, maxDailyLossPct: 9.5 },
  { id: "aggressive", stopIndex: 10, label: "جسور", maxLeverage: 10, riskPerTradePct: 2.5, maxDailyLossPct: 10.0 },
] as const;

export const RISK_PROFILE_PRESETS: readonly RiskProfilePreset[] = [
  RISK_STEP_PRESETS[2],
  RISK_STEP_PRESETS[4],
  RISK_STEP_PRESETS[9],
] as const;

export function getRiskStepPreset(step: number): RiskProfilePreset {
  const clamped = Math.min(10, Math.max(1, Math.round(Number.isFinite(step) ? step : 5)));
  return RISK_STEP_PRESETS[clamped - 1];
}

export function clampRiskPerTradePct(
  riskPerTradePct: number,
  maxDailyLossPct: number,
  maxConcurrentPositions: number,
  maxRiskPerTradePct: number = 2.5,
): number {
  const safeConcurrent = Math.max(
    1,
    Math.min(8, Math.round(Number.isFinite(maxConcurrentPositions) ? maxConcurrentPositions : 4)),
  );
  const safeDailyLoss = Math.max(
    0.5,
    Math.min(10.0, Number.isFinite(maxDailyLossPct) ? maxDailyLossPct : 5.5),
  );
  const safeMaxRisk = Number.isFinite(maxRiskPerTradePct) && maxRiskPerTradePct >= 0.1 ? maxRiskPerTradePct : 2.5;
  const maxAllowedRisk = Math.floor((safeDailyLoss / safeConcurrent) * 100) / 100;
  const clamped = Math.min(riskPerTradePct, maxAllowedRisk, safeMaxRisk);
  return Math.max(0.1, Math.round(clamped * 100) / 100);
}

export interface RiskProfileSliderProps {
  value?: RiskProfileId;
  leverageStep?: number;
  symbolMaxLeverage?: number | null;
  maxConcurrentPositions?: number;
  onChange: (profile: RiskProfileId, presetValues: RiskProfilePreset) => void;
  autoLeverage?: boolean;
  onAutoLeverageChange?: (enabled: boolean) => void;
  advancedOpenDefault?: boolean;
  children?: React.ReactNode;
  onSaveAdvanced?: () => void;
  advancedSaving?: boolean;
  advancedSaveLabel?: string;
  maxRiskPerTradePct?: number;
}

export const RiskProfileSlider: React.FC<RiskProfileSliderProps> = ({
  value = "balanced",
  leverageStep,
  symbolMaxLeverage = null,
  maxConcurrentPositions,
  onChange,
  autoLeverage = false,
  onAutoLeverageChange,
  advancedOpenDefault = false,
  children,
  onSaveAdvanced,
  advancedSaving = false,
  advancedSaveLabel = "تأیید و ذخیره تنظیمات پیشرفته",
  maxRiskPerTradePct = 2.5,
}) => {
  const [advancedOpen, setAdvancedOpen] = useState(advancedOpenDefault);

  const fallbackStep = value === "conservative" ? 3 : value === "aggressive" ? 10 : 5;
  const activeStep = Math.min(
    10,
    Math.max(1, Math.round(Number.isFinite(leverageStep) ? Number(leverageStep) : fallbackStep)),
  );
  const activePreset = getRiskStepPreset(activeStep);
  const effectiveLeverage =
    symbolMaxLeverage !== null && Number.isFinite(symbolMaxLeverage) && symbolMaxLeverage > 0
      ? Math.min(activePreset.maxLeverage, symbolMaxLeverage)
      : activePreset.maxLeverage;
  const effectiveRiskPerTradePct =
    typeof maxConcurrentPositions === "number" && Number.isFinite(maxConcurrentPositions)
      ? clampRiskPerTradePct(
          activePreset.riskPerTradePct,
          activePreset.maxDailyLossPct,
          maxConcurrentPositions,
        maxRiskPerTradePct,
        )
      : activePreset.riskPerTradePct;
  const isCappedBySymbol =
    symbolMaxLeverage !== null &&
    Number.isFinite(symbolMaxLeverage) &&
    symbolMaxLeverage > 0 &&
    activePreset.maxLeverage > symbolMaxLeverage;

  const handleStepChange = (nextStep: number) => {
    const preset = getRiskStepPreset(nextStep);
    const safeRisk =
      typeof maxConcurrentPositions === "number" && Number.isFinite(maxConcurrentPositions)
        ? clampRiskPerTradePct(preset.riskPerTradePct, preset.maxDailyLossPct, maxConcurrentPositions, maxRiskPerTradePct)
        : preset.riskPerTradePct;
    onChange(preset.id, { ...preset, riskPerTradePct: safeRisk });
  };

  return (
    <div className="rounded-xl border border-[#d6ad60]/20 bg-[#0b131d]/90 p-3.5 sm:p-4 text-slate-100">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Shield className="h-4 w-4 text-[#d6ad60]" />
          <span className="text-sm font-bold text-white">سطح ریسک و اهرم</span>
          <span
            className="rounded-full border border-[#d6ad60]/30 bg-[#d6ad60]/10 px-2 py-0.5 text-[11px] font-semibold text-[#e2c17e]"
          >
            {activePreset.label}
          </span>
        </div>
        <div className="flex items-baseline gap-1.5 font-mono tabular-nums" dir="ltr">
          <span className="text-xl font-bold text-[#e2c17e]">{effectiveLeverage}×</span>
          {isCappedBySymbol ? (
            <span className="rounded border border-amber-400/30 bg-amber-400/10 px-1.5 py-0.5 text-[10px] font-sans text-amber-200" dir="rtl">
              سقف این نماد {symbolMaxLeverage}×
            </span>
          ) : null}
        </div>
      </div>

      <div className="mt-3">
        <input
          type="range"
          min={1}
          max={10}
          step={1}
          value={activeStep}
          onChange={(e) => handleStepChange(Number(e.target.value))}
          aria-label="اسلایدر سطح ریسک 1 تا 10"
          className="h-2 w-full cursor-pointer accent-[#d6ad60]"
        />
        <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-400">
          <button
            type="button"
            onClick={() => handleStepChange(3)}
            className={activePreset.id === "conservative" ? "font-bold text-[#e2c17e]" : "hover:text-slate-200"}
          >
            محتاط (1–3×)
          </button>
          <button
            type="button"
            onClick={() => handleStepChange(5)}
            className={activePreset.id === "balanced" ? "font-bold text-[#e2c17e]" : "hover:text-slate-200"}
          >
            متعادل (4–5×)
          </button>
          <button
            type="button"
            onClick={() => handleStepChange(10)}
            className={activePreset.id === "aggressive" ? "font-bold text-[#e2c17e]" : "hover:text-slate-200"}
          >
            جسور (6–10×)
          </button>
        </div>
      </div>

      <div className="mt-3 grid grid-cols-3 gap-2 text-center">
        <div className="rounded-lg border border-white/[0.06] bg-white/[0.025] px-2 py-2">
          <p className="text-[10px] text-slate-400">سقف اهرم</p>
          <p className="mt-0.5 font-mono text-sm font-bold tabular-nums text-white" dir="ltr">
            {activePreset.maxLeverage}×
          </p>
        </div>
        <div className="rounded-lg border border-white/[0.06] bg-white/[0.025] px-2 py-2">
          <p className="text-[10px] text-slate-400">ریسک هر موقعیت</p>
          <p className="mt-0.5 font-mono text-sm font-bold tabular-nums text-[#e2c17e]" dir="ltr">
            {effectiveRiskPerTradePct}%
          </p>
        </div>
        <div className="rounded-lg border border-white/[0.06] bg-white/[0.025] px-2 py-2">
          <p className="text-[10px] text-slate-400">حد زیان روزانه</p>
          <p className="mt-0.5 font-mono text-sm font-bold tabular-nums text-white" dir="ltr">
            {activePreset.maxDailyLossPct}%
          </p>
        </div>
      </div>

      <p className="mt-2.5 text-[11px] leading-5 text-slate-400">
        ریسک هر موقعیت یعنی حداکثر درصد زیان مجاز سرمایه تا حد ضرر (با درنظرگرفتن کارمزد).
      </p>

      {onAutoLeverageChange ? (
        <label className="mt-3 flex cursor-pointer items-center justify-between gap-3 rounded-lg border border-white/[0.07] bg-white/[0.02] px-3 py-2 text-xs">
          <span className="flex items-center gap-1.5 text-slate-200">
            <Zap className="h-3.5 w-3.5 text-[#d6ad60]" />
            <span>اهرم خودکار (حداکثر تا سقف {activePreset.maxLeverage}×)</span>
          </span>
          <input
            type="checkbox"
            checked={autoLeverage}
            onChange={(e) => onAutoLeverageChange(e.target.checked)}
            className="h-4 w-4 accent-[#d6ad60]"
          />
        </label>
      ) : null}

      {children ? (
        <div className="mt-3 border-t border-white/[0.06] pt-2.5">
          <button
            type="button"
            onClick={() => setAdvancedOpen((prev) => !prev)}
            aria-expanded={advancedOpen}
            className="flex w-full items-center justify-between rounded-lg px-1 py-1 text-xs font-medium text-slate-300 transition hover:text-[#e2c17e]"
          >
            <span>تنظیمات پیشرفته (دستی)</span>
            <ChevronDown
              className={`h-4 w-4 transition-transform ${advancedOpen ? "rotate-180 text-[#d6ad60]" : "text-slate-400"}`}
            />
          </button>
          {advancedOpen ? (<><div className="mt-2.5 space-y-3">{children}</div>
            {onSaveAdvanced ? (
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-2.5">
                <span className="text-[11px] text-slate-400">
                  تغییرات دستی منحنی پیش‌فرض اسلایدر 10‌پله‌ای را تغییر نمی‌دهد.
                </span>
                <button
                  type="button"
                  onClick={onSaveAdvanced}
                  disabled={advancedSaving}
                  className="rounded-lg bg-[#d6ad60] px-3.5 py-2 text-xs font-bold text-[#0b131d] transition hover:bg-[#e2c17e] disabled:opacity-60"
                >
                  {advancedSaving ? "در حال ذخیره..." : advancedSaveLabel}
                </button>
              </div>
            ) : null}
          </>) : null}
        </div>
      ) : null}
    </div>
  );
};

export default RiskProfileSlider;
