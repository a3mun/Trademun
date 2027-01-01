"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Lock, ShieldCheck, X } from "lucide-react";
import { Button } from "@/components/ui/button";

export interface MainDryRunPreflightSummary {
  account_preflight_passed?: boolean;
  order_book_checked?: boolean;
  order_book_blocker?: string | null;
  final_risk_checked?: boolean;
  final_risk_blocker?: string | null;
  ready_for_manual_review?: boolean;
  execution_authorized?: boolean;
  live_orders_enabled?: boolean;
}

export interface MainOrderDryRunModalProps {
  open: boolean;
  onClose: () => void;
  symbol?: string | null;
  direction?: "long" | "short" | null;
  entryPrice?: string | number | null;
  leverage?: string | number | null;
  positionSize?: string | number | null;
  notionalUsdt?: string | number | null;
  requiredMarginUsdt?: string | number | null;
  availableMarginUsdt?: string | number | null;
  minNotionalUsdt?: string | number | null;
  insufficientMargin?: boolean;
  stopLoss?: string | number | null;
  takeProfits?: Array<string | number | null> | null;
  feeRatePerSidePct?: number;
  preflight?: MainDryRunPreflightSummary | null;
  dryRunStatus?: string | null;
  gateBlocker?: string | null;
  loading?: boolean;
  error?: string | null;
  executionAuthorized?: boolean;
  liveOrdersEnabled?: boolean;
  orderSubmitted?: boolean;
  onConfirmManualEntry?: () => void;
  submitting?: boolean;
}

const BLOCKER_LABELS_FA: Record<string, string> = {
  order_book_snapshot_missing: "اسنپ‌شات دفتر سفارش موجود نیست",
  order_book_snapshot_invalid: "ساختار اسنپ‌شات دفتر سفارش نامعتبر است",
  order_book_max_age_invalid: "آستانه تازگی دفتر سفارش نامعتبر است",
  order_book_timestamp_invalid: "زمان ثبت دفتر سفارش نامعتبر است",
  order_book_snapshot_stale: "اسنپ‌شات دفتر سفارش قدیمی است",
  order_book_crossed_or_invalid: "قیمت خرید و فروش دفتر سفارش هم‌پوشان یا نامعتبر است",
  order_book_depth_unavailable: "عمق بالای دفتر سفارش در دسترس نیست",
  order_book_depth_insufficient: "نقدشوندگی بالای دفتر سفارش کافی نیست",
  final_risk_estimate_missing: "برآورد ریسک نهایی ارائه نشده است",
  final_risk_estimate_invalid: "ساختار برآورد ریسک نهایی نامعتبر است",
  final_risk_inputs_invalid: "ورودی‌های محاسبه ریسک نهایی نامعتبر است",
  final_risk_fee_rate_invalid: "نرخ کارمزد مرجع نامعتبر است",
  final_risk_stop_loss_orientation_invalid: "جهت حد ضرر نسبت به قیمت ورود نامعتبر است",
  final_risk_margin_exceeded: "مارجین لازم بیشتر از ظرفیت مجاز است",
  final_risk_per_trade_exceeded: "ریسک معامله بیشتر از سقف مجاز هر معامله است",
  final_risk_daily_loss_exceeded: "ریسک معامله از سقف زیان روزانه عبور می‌کند",
  main_entry_price_drift_exceeded: "قیمت بازار بیش از حد مجاز (slippage_rate، پیش‌فرض 0.05٪) از قیمت ورود فاصله گرفته است؛ پیش‌نمایش را تازه‌سازی کنید یا حد لغزش را در تنظیمات بررسی کنید.",
};

function formatDisplayValue(value: string | number | null | undefined, suffix = ""): string {
  if (value === null || value === undefined) return "—";
  const text = String(value).trim();
  if (!text) return "—";
  if (suffix.toUpperCase() === "USDT") {
    const numeric = Number(text);
    if (Number.isFinite(numeric)) {
      const formatted = new Intl.NumberFormat("en-US", {
        minimumFractionDigits: 3,
        maximumFractionDigits: 3,
      }).format(numeric);
      return formatted + " USDT";
    }
  }
  return suffix ? `${text} ${suffix}` : text;
}

function blockerLabel(code: string | null | undefined): string | null {
  if (!code) return null;
  return BLOCKER_LABELS_FA[code] ?? code;
}

function CheckRow({
  preflightKey,
  label,
  passed,
  note,
}: {
  preflightKey: string;
  label: string;
  passed: boolean;
  note?: string | null;
}) {
  return (
    <div
      data-preflight-key={preflightKey}
      className="flex items-start justify-between gap-3 rounded-lg border border-white/[0.06] bg-[#0b1822] px-3 py-2.5"
    >
      <div className="min-w-0">
        <p className="text-xs font-semibold text-slate-200">{label}</p>
        {note ? <p className="mt-0.5 text-[10px] leading-4 text-amber-200/90">{note}</p> : null}
      </div>
      <span
        className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-bold ${
          passed
            ? "border-emerald-400/25 bg-emerald-500/10 text-emerald-300"
            : "border-amber-400/25 bg-amber-500/10 text-amber-200"
        }`}
      >
        {passed ? <CheckCircle2 className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
        {passed ? "تأیید شده" : "در انتظار"}
      </span>
    </div>
  );
}

export default function MainOrderDryRunModal({
  open,
  onClose,
  symbol,
  direction,
  entryPrice,
  leverage,
  positionSize,
  notionalUsdt,
  requiredMarginUsdt,
  availableMarginUsdt = null,
  minNotionalUsdt = null,
  insufficientMargin = false,
  stopLoss,
  takeProfits,
  feeRatePerSidePct = 0.13,
  preflight,
  dryRunStatus,
  gateBlocker,
  loading = false,
  error,
  executionAuthorized = false,
  liveOrdersEnabled = false,
  orderSubmitted = false,
  onConfirmManualEntry,
  submitting = false,
}: MainOrderDryRunModalProps) {
  const [manualConfirmed, setManualConfirmed] = useState(false);
  useEffect(() => {
    setManualConfirmed(false);
    if (!open) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const accountPassed = preflight?.account_preflight_passed === true;
  const orderBookPassed = preflight?.order_book_checked === true;
  const finalRiskPassed = preflight?.final_risk_checked === true;
  const readyForReview = preflight?.ready_for_manual_review === true;
  const availableNum =
    availableMarginUsdt !== null && availableMarginUsdt !== undefined && String(availableMarginUsdt).trim() !== ""
      ? Number(availableMarginUsdt)
      : null;
  const requiredNum =
    requiredMarginUsdt !== null && requiredMarginUsdt !== undefined && String(requiredMarginUsdt).trim() !== ""
      ? Number(requiredMarginUsdt)
      : null;
  const hasMarginShortfall =
    insufficientMargin ||
    (availableNum !== null &&
      Number.isFinite(availableNum) &&
      requiredNum !== null &&
      Number.isFinite(requiredNum) &&
      requiredNum > availableNum);
  const marginShortfallUsdt =
    availableNum !== null &&
    Number.isFinite(availableNum) &&
    requiredNum !== null &&
    Number.isFinite(requiredNum) &&
    requiredNum > availableNum
      ? (requiredNum - availableNum).toFixed(3)
      : null;
  const canSubmitLive = Boolean(
    executionAuthorized && liveOrdersEnabled && preflight?.ready_for_manual_review && onConfirmManualEntry,
  );
  const submitEnabled = canSubmitLive && manualConfirmed && !submitting && !orderSubmitted && !hasMarginShortfall;
  const roundTripFeePct = (feeRatePerSidePct * 2).toFixed(2);
  const sideLabel = direction === "long" ? "خرید" : direction === "short" ? "فروش" : "—";
  const sideClass =
    direction === "long"
      ? "bg-emerald-500/10 text-emerald-300"
      : direction === "short"
        ? "bg-rose-500/10 text-rose-300"
        : "bg-white/[0.06] text-slate-300";

  const tpLegs = [
    { label: "TP1", allocation: "50%", price: takeProfits?.[0] ?? null },
    { label: "TP2", allocation: "30%", price: takeProfits?.[1] ?? null },
    { label: "TP3", allocation: "20%", price: takeProfits?.[2] ?? null },
  ];

  const preflightRows = [
    {
      key: "account_preflight_passed",
      label: "پیش‌بررسی حساب و محدودیت‌های صرافی",
      passed: accountPassed,
      note: null,
    },
    {
      key: "order_book_checked",
      label: "تازگی و عمق دفتر سفارش",
      passed: orderBookPassed,
      note: !orderBookPassed ? blockerLabel(preflight?.order_book_blocker) : null,
    },
    {
      key: "final_risk_checked",
      label: "بررسی ریسک نهایی و کارمزد",
      passed: finalRiskPassed,
      note: !finalRiskPassed ? blockerLabel(preflight?.final_risk_blocker) : null,
    },
    {
      key: "ready_for_manual_review",
      label: "آمادگی برای بازبینی دستی کاربر",
      passed: readyForReview,
      note: null,
    },
  ];

  const statusLabel =
    dryRunStatus === "dry_run_ready"
      ? "پیش‌نمایش آماده بررسی"
      : dryRunStatus === "preflight_blocked"
        ? "پیش‌بررسی متوقف شد"
        : dryRunStatus
          ? dryRunStatus
          : null;
  const gateBlockerNote = blockerLabel(gateBlocker);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center overflow-hidden bg-black/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="main-dry-run-modal-title"
      dir="rtl"
      onClick={onClose}
    >
      <div
        className="flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-[#d6ad60]/25 bg-[#0b1722] text-slate-100 shadow-[0_24px_64px_rgba(0,0,0,0.55)]"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex shrink-0 items-start justify-between gap-3 border-b border-white/[0.08] bg-[linear-gradient(180deg,rgba(214,173,96,0.06)_0%,rgba(11,23,34,0)_100%)] p-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3 id="main-dry-run-modal-title" className="text-sm font-black text-white sm:text-base">
                  {executionAuthorized && liveOrdersEnabled
  ? "تأیید دستی و ارسال معامله اصلی (نیمه‌خودکار)"
  : "پیش‌نمایش تأیید دستی معامله اصلی (Dry-Run)"}
              </h3>
<span
  className={
    executionAuthorized && liveOrdersEnabled
      ? "inline-flex items-center gap-1.5 rounded-full border border-emerald-400/25 bg-emerald-400/10 px-2.5 py-0.5 text-[10px] font-bold text-emerald-200"
      : "inline-flex items-center gap-1.5 rounded-full border border-amber-400/25 bg-amber-400/10 px-2.5 py-0.5 text-[10px] font-bold text-amber-200"
  }
>
                <Lock className="h-3 w-3" />
{executionAuthorized && liveOrdersEnabled
  ? "ارسال با تأیید دستی فعال"
  : "بدون ارسال سفارش واقعی"}
              </span>
            </div>
            <p className="mt-1 text-[11px] leading-5 text-slate-400">
{executionAuthorized && liveOrdersEnabled
  ? "سفارش واقعی فقط پس از بررسی نهایی و کلیک شما روی تأیید دستی ارسال می‌شود."
  : "این صفحه فقط یک شبیه‌سازی read-only برای بررسی پارامترها و پیش‌بررسی ایمنی است."}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="بستن پیش‌نمایش"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-white/[0.08] text-slate-400 transition-colors hover:bg-white/[0.06] hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4 sm:p-5">
          {loading ? (
            <div className="rounded-lg border border-white/[0.08] bg-[#101d2a] px-3 py-2 text-[11px] text-slate-300">
              در حال محاسبه پیش‌نمایش فقط‌خواندنی…
            </div>
          ) : error ? (
            <div className="rounded-lg border border-rose-400/25 bg-rose-500/10 px-3 py-2 text-[11px] text-rose-200">
              {error}
            </div>
          ) : statusLabel ? (
            <div
              className={`rounded-lg border px-3 py-2 text-[11px] ${
                dryRunStatus === "dry_run_ready"
                  ? "border-emerald-400/25 bg-emerald-500/10 text-emerald-200"
                  : dryRunStatus === "preflight_blocked"
                    ? "border-amber-400/25 bg-amber-500/10 text-amber-200"
                    : "border-white/[0.08] bg-[#101d2a] text-slate-200"
              }`}
            >
              <span className="font-bold">{statusLabel}</span>
              {gateBlockerNote ? (
                <span className="mr-2 text-[10px] opacity-90">({gateBlockerNote})</span>
              ) : null}
            </div>
          ) : null}
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <div className="min-w-0 rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
              <p className="text-[10px] text-slate-400">نماد</p>
              <p className="mt-1 font-mono text-sm font-bold text-white" dir="ltr">
                {formatDisplayValue(symbol)}
              </p>
            </div>
            <div className="min-w-0 rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
              <p className="text-[10px] text-slate-400">جهت معامله</p>
              <span className={`mt-1 inline-flex rounded px-2 py-0.5 text-xs font-bold ${sideClass}`}>
                {sideLabel}
              </span>
            </div>
            <div className="min-w-0 rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
              <p className="text-[10px] text-slate-400">قیمت ورود</p>
              <p className="mt-1 font-mono text-sm font-bold tabular-nums text-white" dir="ltr">
                {formatDisplayValue(entryPrice)}
              </p>
            </div>
            <div className="min-w-0 rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
              <p className="text-[10px] text-slate-400">اهرم</p>
              <p className="mt-1 font-mono text-sm font-bold tabular-nums text-[#e2c17e]" dir="ltr">
                {leverage !== null && leverage !== undefined ? `${leverage}x` : "—"}
              </p>
            </div>
            <div className="min-w-0 rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
              <p className="text-[10px] text-slate-400">حجم / ارزش اسمی (Notional)</p>
              <p className="mt-1 max-w-full overflow-x-auto whitespace-nowrap font-mono text-xs font-bold tabular-nums text-white" dir="ltr">
                {formatDisplayValue(positionSize)} / {formatDisplayValue(notionalUsdt, "USDT")}
              </p>
            </div>
            <div className="min-w-0 rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
              <p className="text-[10px] text-slate-400">مارجین لازم سفارش</p>
              <p className="mt-1 max-w-full overflow-x-auto whitespace-nowrap font-mono text-sm font-bold tabular-nums text-white" dir="ltr">
                {formatDisplayValue(requiredMarginUsdt, "USDT")}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <div
              className={`min-w-0 rounded-xl border p-3 ${
                hasMarginShortfall
                  ? "border-amber-400/35 bg-amber-500/10"
                  : "border-white/[0.07] bg-[#101d2a]"
              }`}
            >
              <p className="text-[10px] text-slate-400">مارجین آزاد حساب</p>
              <p
                className={`mt-1 max-w-full overflow-x-auto whitespace-nowrap font-mono text-sm font-bold tabular-nums ${
                  hasMarginShortfall ? "text-amber-300" : "text-white"
                }`}
                dir="ltr"
              >
                {formatDisplayValue(availableMarginUsdt, "USDT")}
              </p>
            </div>
            <div className="min-w-0 rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
              <p className="text-[10px] text-slate-400">حداقل ارزش سفارش (Min Notional)</p>
              <p className="mt-1 max-w-full overflow-x-auto whitespace-nowrap font-mono text-sm font-bold tabular-nums text-white" dir="ltr">
                {formatDisplayValue(minNotionalUsdt, "USDT")}
              </p>
            </div>
          </div>

          {hasMarginShortfall ? (
            <div className="rounded-xl border border-rose-400/30 bg-rose-500/10 px-3 py-2.5 text-[11px] leading-5 text-amber-100">
              <span className="font-bold text-rose-200">
                موجودی آزاد مارجین کمتر از مارجین موردنیاز این سفارش است
                {marginShortfallUsdt ? ` (کسری: ${marginShortfallUsdt} USDT)` : ""}
                {" — سفارش واقعی ارسال نمی‌شود."}
              </span>
            </div>
          ) : null}

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <div className="min-w-0 rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
              <p className="text-[10px] text-slate-400">کارمزد مرجع رفت‌وبرگشت</p>
              <p className="mt-1 font-mono text-sm font-bold tabular-nums text-[#e2c17e]" dir="ltr">
                {feeRatePerSidePct.toFixed(2)}% / side · {roundTripFeePct}% total
              </p>
              <p className="mt-1 text-[10px] text-slate-500">محاسبه بر مبنای نرخ مرجع نوبیتکس (بدون هزینه تمدید)</p>
            </div>
            <div className="min-w-0 rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
              <p className="text-[10px] text-slate-400">حد ضرر (Stop Loss)</p>
              <p className="mt-1 font-mono text-sm font-bold tabular-nums text-rose-300" dir="ltr">
                {formatDisplayValue(stopLoss)}
              </p>
              <p className="mt-1 text-[10px] text-slate-500">برنامه‌ریزی خروج محافظتی سه‌پله‌ای OCO پس از تطبیق ورود</p>
            </div>
          </div>

          <div className="rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
            <p className="mb-2 text-xs font-bold text-white">پلن حد سود سه‌پله‌ای (TP1 / TP2 / TP3)</p>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {tpLegs.map((leg) => (
                <div key={leg.label} className="min-w-0 rounded-lg border border-white/[0.06] bg-[#0b1822] p-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-emerald-300" dir="ltr">
                      {leg.label}
                    </span>
                    <span className="rounded bg-emerald-500/10 px-1.5 py-0.5 font-mono text-[10px] font-bold tabular-nums text-emerald-200" dir="ltr">
                      {leg.allocation}
                    </span>
                  </div>
                  <p className="mt-1.5 font-mono text-xs font-bold tabular-nums text-white" dir="ltr">
                    {formatDisplayValue(leg.price)}
                  </p>
                </div>
              ))}
            </div>
          </div>

          <div className="space-y-2 rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[#d6ad60]" />
              <p className="text-xs font-bold text-white">چک‌لیست پیش‌بررسی ایمنی</p>
            </div>
            {preflightRows.map((row) => (
              <CheckRow
                key={row.key}
                preflightKey={row.key}
                label={row.label}
                passed={row.passed}
                note={row.note}
              />
            ))}
          </div>

          <div
            data-guard="liabilityInOrder == 0"
            className="rounded-xl border border-amber-400/20 bg-amber-400/[0.05] p-3 text-[11px] leading-5 text-amber-100/90"
          >
            <p className="font-bold text-amber-200/90">محافظ سفارش‌های باز و رزرو تعهد</p>
            <p className="mt-1">
              پیش از ثبت هرگونه OCO محافظتی در حساب اصلی، صرافی باید نبود سفارش بستنِ قبلی را تأیید کند؛ در غیر این صورت عملیات متوقف می‌شود.
            </p>
          </div>
        </div>

        <div className="flex shrink-0 flex-col gap-2 border-t border-white/[0.08] bg-[#07131c] p-4 sm:flex-row sm:items-center sm:justify-between">
          {canSubmitLive ? (
            <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-[#d6ad60]/30 bg-[#d6ad60]/10 px-3 py-2 text-[11px] font-medium text-amber-100">
              <input
                type="checkbox"
                checked={manualConfirmed}
                onChange={(event) => setManualConfirmed(event.target.checked)}
                disabled={submitting}
                className="h-3.5 w-3.5 accent-[#d6ad60]"
              />
              <span>این سفارش واقعی را پس از بررسی قیمت، حجم، کارمزد و حد ضرر به‌صورت دستی تأیید می‌کنم{!manualConfirmed ? <span className="mt-0.5 block text-[10px] font-normal text-amber-200/80">حالت نیمه‌خودکار فعال است — برای ارسال دستی، تیک تأیید را بزنید</span> : null}</span>
            </label>
          ) : (
          <p className="text-[10px] leading-4 text-slate-400">
            {(!executionAuthorized || !liveOrdersEnabled) ? (<><span>حالت نیمه‌خودکار غیرفعال است (برای فعال‌سازی در محیط تست: TRADEMUN_LIVE_SEMI_AUTO_ENABLED=true)</span><span className="mt-0.5 block text-[9px] text-slate-500">اجرای واقعی قفل است تا تأیید نهایی مالک — فقط پیش‌نمایش</span></>) : "حالت نیمه‌خودکار فعال است — ابتدا یک فرصت معاملاتی را برای تکمیل پیش‌بررسی انتخاب کنید"}
          </p>
          )}
          <div className="flex flex-wrap items-center justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose} className="h-9 border-white/15 px-4 text-xs text-slate-200 hover:bg-white/[0.06]">
              بستن
            </Button>
            {submitEnabled ? (
              <Button
                type="button"
                onClick={onConfirmManualEntry}
                className="h-9 border border-[#d6ad60]/40 bg-[#d6ad60] px-4 text-xs font-bold text-[#0b1722] hover:bg-[#e1bc74]"
              >
                {submitting ? "در حال ارسال…" : "تأیید و ارسال سفارش واقعی"}
              </Button>
            ) : (
            <Button
              type="button"
              disabled
              aria-disabled="true"
              className="h-9 cursor-not-allowed border border-amber-400/25 bg-amber-500/10 px-4 text-xs font-bold text-amber-200/80 opacity-75"
            >
              <Lock className="ml-1.5 h-3.5 w-3.5" />
              تأیید و ارسال سفارش واقعی
            </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
