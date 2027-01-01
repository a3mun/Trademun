"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, X } from "lucide-react";
import { Button } from "@/components/ui/button";

export type ExternalNobitexPosition = {
  id: string;
  srcCurrency: string;
  dstCurrency: string;
  side: string;
  collateral?: string | null;
  leverage?: string | null;
  entryPrice?: string | null;
  markPrice?: string | null;
  liquidationPrice?: string | null;
  liability?: string | null;
  totalAsset?: string | null;
  marginRatio?: string | null;
  delegatedAmount?: string | null;
  unrealizedPNL?: string | null;
  unrealizedPNLPercent?: string | null;
  extensionFee?: string | null;
  openedAt?: string | null;
};

export type ExternalPositionCloseQuote = {
  position_id: number;
  symbol: string;
  side: string;
  close_side: "buy" | "sell";
  amount: string;
  price: string;
  orderbook_observed_at: string;
  orderbook_age_ms: number;
  depth_quantity_at_price: string;
  unrealized_pnl?: string | null;
  unrealized_pnl_percent?: string | null;
  extension_fee?: string | null;
  full_close: boolean;
  price_source: "nobitex_orderbook_best_bid_ask";
};

type Props = {
  position: ExternalNobitexPosition | null;
  quote: ExternalPositionCloseQuote | null;
  previewLoading: boolean;
  previewError: string | null;
  canClose: boolean;
  submitting: boolean;
  onClose: () => void;
  onConfirm: (position: ExternalNobitexPosition) => Promise<void>;
};

function value(raw?: string | null): string {
  return raw == null || raw.trim() === "" ? "—" : raw;
}

export default function ExternalPositionCloseDialog({
  position,
  quote,
  previewLoading,
  previewError,
  canClose,
  submitting,
  onClose,
  onConfirm,
}: Props) {
  const [confirmExternal, setConfirmExternal] = useState(false);
  const [confirmFullClose, setConfirmFullClose] = useState(false);

  useEffect(() => {
    setConfirmExternal(false);
    setConfirmFullClose(false);
  }, [position?.id]);

  if (!position) return null;

  const symbol = position.srcCurrency + "/" + position.dstCurrency;
  const isShort = ["short", "sell"].includes(String(position.side).toLowerCase());
  const pnlRaw = quote?.unrealized_pnl ?? position.unrealizedPNL;
  const pnlPercentRaw = quote?.unrealized_pnl_percent ?? position.unrealizedPNLPercent;
  const pnl = Number(String(pnlRaw ?? "").replace(/[−–]/g, "-"));
  const pnlPercent = Number(String(pnlPercentRaw ?? "").replace(/[−–]/g, "-"));
  const pnlKnown = pnlRaw != null && Number.isFinite(pnl);
  const percentKnown = pnlPercentRaw != null && Number.isFinite(pnlPercent);

  return (
    <>
      <div className="fixed inset-0 z-[70] flex items-center justify-center overflow-y-auto bg-black/75 p-3" role="dialog" aria-modal="true" aria-labelledby="external-position-review-title" dir="rtl">
        <section className="my-auto w-full max-w-lg rounded-2xl border border-white/10 bg-[#0b1822] p-3 shadow-2xl sm:p-4">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-[11px] text-slate-400">بررسی بستن موقعیت خارج از ربات</p>
              <h2 id="external-position-review-title" className="mt-1 text-base font-bold text-white" dir="ltr">{symbol}</h2>
              <p className="mt-1 text-[11px] text-slate-400">شناسه موقعیت: <bdi dir="ltr" className="font-mono">{position.id}</bdi></p>
            </div>
            <button type="button" onClick={onClose} aria-label="بستن پنجره" className="rounded-lg border border-white/10 p-2 text-slate-400 hover:text-white"><X className="h-4 w-4" /></button>
          </div>

          <div className="mt-3 grid grid-cols-2 gap-2 text-[11px] sm:grid-cols-4">
            <div className="rounded-lg bg-[#122330] p-2"><p className="text-slate-400">جهت</p><b className={isShort ? "mt-1 block text-rose-300" : "mt-1 block text-emerald-300"}>{isShort ? "فروش" : "خرید"}</b></div>
            <div className="rounded-lg bg-[#122330] p-2"><p className="text-slate-400">اهرم</p><b className="mt-1 block font-mono text-white" dir="ltr">{value(position.leverage)}x</b></div>
            <div className="rounded-lg bg-[#122330] p-2"><p className="text-slate-400">وثیقه</p><b className="mt-1 block font-mono text-white" dir="ltr">{value(position.collateral)} {position.dstCurrency}</b></div>
            <div className="rounded-lg bg-[#122330] p-2"><p className="text-slate-400">تعهد</p><b className="mt-1 block font-mono text-white" dir="ltr">{value(position.liability ?? position.delegatedAmount)} {position.dstCurrency}</b></div>
            <div className="rounded-lg bg-[#122330] p-2"><p className="text-slate-400">قیمت ورود</p><b className="mt-1 block font-mono text-white" dir="ltr">{value(position.entryPrice)}</b></div>
            <div className="rounded-lg bg-[#122330] p-2"><p className="text-slate-400">قیمت بازار</p><b className="mt-1 block font-mono text-white" dir="ltr">{value(position.markPrice)}</b></div>
            <div className="rounded-lg bg-[#122330] p-2"><p className="text-slate-400">لیکوییدیشن</p><b className="mt-1 block font-mono text-white" dir="ltr">{value(position.liquidationPrice)}</b></div>
            <div className="rounded-lg bg-[#122330] p-2"><p className="text-slate-400">نسبت مارجین</p><b className="mt-1 block font-mono text-white" dir="ltr">{value(position.marginRatio)}</b></div>
          </div>

          <div className="mt-3 rounded-xl border border-white/10 bg-[#101d2a] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-[11px] text-slate-400">سود و زیان محقق‌نشده اعلامی نوبیتکس</p>
              <b className={pnlKnown ? pnl >= 0 ? "font-mono text-sm text-emerald-300" : "font-mono text-sm text-rose-300" : "font-mono text-sm text-slate-300"} dir="ltr">{pnlKnown ? (pnl > 0 ? "+" : "") + pnl.toFixed(3) + " " + position.dstCurrency : "نامشخص"}</b>
            </div>
            <p className="mt-1 text-[10px] text-slate-400" dir="ltr">{percentKnown ? (pnlPercent > 0 ? "+" : "") + pnlPercent.toFixed(2) + "%" : "—"} · هزینه تمدید: {value(quote?.extension_fee ?? position.extensionFee)} {position.dstCurrency}</p>
            <p className="mt-2 text-[10px] leading-5 text-amber-200/90">این عدد برآورد نوبیتکس است، نه سود قطعی خروج. نتیجه نهایی به قیمت اجرا و کارمزد بستگی دارد.</p>
          </div>

          <div className="mt-3 rounded-xl border border-[#d6ad60]/20 bg-[#101d2a] p-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-bold text-white">قیمت سفارش خروج از دفتر سفارش</p>
              {previewLoading ? <span className="text-[10px] text-slate-400">در حال دریافت…</span> : quote ? <span className="text-[10px] text-emerald-300">دریافت شد</span> : <span className="text-[10px] text-slate-400">در انتظار بررسی</span>}
            </div>
            {quote ? (
              <div className="mt-2 grid grid-cols-2 gap-2 text-[11px]">
                <div className="rounded-lg bg-black/15 p-2"><p className="text-slate-400">قیمت Limit خروج</p><b className="mt-1 block font-mono text-sm text-[#e2c17e]" dir="ltr">{quote.price}</b></div>
                <div className="rounded-lg bg-black/15 p-2"><p className="text-slate-400">مقدار قابل بستن</p><b className="mt-1 block font-mono text-sm text-white" dir="ltr">{quote.amount}</b></div>
              </div>
            ) : null}
            {previewError ? <p className="mt-2 rounded-lg border border-rose-400/15 bg-rose-400/[0.05] p-2 text-[11px] leading-5 text-rose-200">{previewError}</p> : null}
            <p className="mt-2 text-[10px] leading-5 text-slate-400">برای موقعیت خرید از بهترین Bid و برای موقعیت فروش از بهترین Ask استفاده می‌شود. اگر قیمت تا لحظه تأیید تغییر کند، سرور سفارش را رد می‌کند تا دوباره قیمت بررسی شود.</p>
            {quote ? <p className="mt-1 text-[10px] text-slate-500">زمان داده دفتر سفارش: <bdi dir="ltr" className="font-mono">{new Date(quote.orderbook_observed_at).toLocaleTimeString("fa-IR-u-nu-latn")}</bdi> · عمق همان قیمت: <bdi dir="ltr" className="font-mono">{quote.depth_quantity_at_price}</bdi></p> : null}
          </div>

          <div className="mt-3 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button type="button" variant="outline" onClick={onClose} className="h-10 border-white/10">انصراف</Button>
            <Button type="button" disabled={!canClose || previewLoading || submitting} onClick={() => setConfirmFullClose(true)} className="h-10 bg-[#c6a15b] font-bold text-[#111720] hover:bg-[#d0ad6c] disabled:opacity-50">{previewLoading ? "در حال بررسی قیمت…" : "بررسی و تأیید بستن"}</Button>
          </div>
        </section>
      </div>

      {confirmFullClose ? (
        <div className="fixed inset-0 z-[80] flex items-center justify-center bg-black/80 p-3" role="alertdialog" aria-modal="true" aria-labelledby="external-position-confirm-title" dir="rtl">
          <section className="w-full max-w-md rounded-2xl border border-rose-400/20 bg-[#101d2a] p-4 shadow-2xl">
            <div className="flex items-center gap-2 text-rose-200"><AlertTriangle className="h-5 w-5" /><h3 id="external-position-confirm-title" className="font-bold">تأیید نهایی بستن موقعیت</h3></div>
            <p className="mt-3 text-xs leading-6 text-slate-300">این موقعیت خارج از ربات تریدمون باز شده است. سفارش خروج با قیمت <bdi dir="ltr" className="font-mono text-[#e2c17e]">{quote?.price ?? "—"}</bdi> و مقدار <bdi dir="ltr" className="font-mono">{quote?.amount ?? "—"}</bdi> در نوبیتکس ثبت می‌شود. قیمت و مقدار در لحظه ارسال دوباره بررسی خواهند شد.</p>
            <label className="mt-3 flex cursor-pointer items-start gap-2 rounded-lg border border-white/10 bg-black/15 p-3 text-[11px] leading-5 text-slate-200">
              <input type="checkbox" checked={confirmExternal} onChange={(event) => setConfirmExternal(event.target.checked)} className="mt-1 h-4 w-4 accent-[#c6a15b]" />
              تأیید می‌کنم این موقعیت خارج از تریدمون باز شده و می‌خواهم آن را در نوبیتکس ببندم.
            </label>
            <div className="mt-4 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <Button type="button" variant="outline" disabled={submitting} onClick={() => setConfirmFullClose(false)} className="h-10 border-white/10">بازگشت</Button>
              <Button type="button" disabled={!confirmExternal || !canClose || submitting} onClick={() => void onConfirm(position)} className="h-10 bg-rose-600 font-bold text-white hover:bg-rose-500 disabled:opacity-50">{submitting ? "در حال ثبت سفارش…" : "ثبت سفارش خروج"}</Button>
            </div>
          </section>
        </div>
      ) : null}
    </>
  );
}
