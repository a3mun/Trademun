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
  unrealizedPNL?: string | null;
  unrealizedPNLPercent?: string | null;
  extensionFee?: string | null;
  marginRatio?: string | null;
  openedAt?: string | null;
};

type Props = {
  position: ExternalNobitexPosition | null;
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

  const symbol = `${position.srcCurrency}/${position.dstCurrency}`;
  const isShort = ["short", "sell"].includes(String(position.side).toLowerCase());
  const pnl = Number(String(position.unrealizedPNL ?? "").replace(/[−–]/g, "-"));
  const pnlPercent = Number(String(position.unrealizedPNLPercent ?? "").replace(/[−–]/g, "-"));
  const pnlKnown = position.unrealizedPNL != null && Number.isFinite(pnl);
  const percentKnown = position.unrealizedPNLPercent != null && Number.isFinite(pnlPercent);

  return (
    <>
      <div className="fixed inset-0 z-[70] flex items-center justify-center overflow-y-auto bg-black/75 p-3" role="dialog" aria-modal="true" aria-labelledby="external-position-review-title" dir="rtl">
        <section className="my-auto w-full max-w-lg rounded-2xl border border-white/10 bg-[#0b1822] p-4 shadow-2xl">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-[10px] text-slate-400">بررسی بستن موقعیت خارج از ربات</p>
              <h2 id="external-position-review-title" className="mt-1 text-base font-bold text-white" dir="ltr">{symbol}</h2>
              <p className="mt-1 text-[11px] text-slate-400">شناسه موقعیت: <bdi dir="ltr" className="font-mono">{position.id}</bdi></p>
            </div>
            <button type="button" onClick={onClose} aria-label="بستن پنجره" className="rounded-lg border border-white/10 p-2 text-slate-400 hover:text-white"><X className="h-4 w-4" /></button>
          </div>

          <div className="mt-4 grid grid-cols-2 gap-2 text-[11px]">
            <div className="rounded-lg bg-[#122330] p-3"><p className="text-slate-400">جهت</p><b className={isShort ? "mt-1 block text-rose-300" : "mt-1 block text-emerald-300"}>{isShort ? "فروش" : "خرید"}</b></div>
            <div className="rounded-lg bg-[#122330] p-3"><p className="text-slate-400">اهرم</p><b className="mt-1 block font-mono text-white" dir="ltr">{value(position.leverage)}x</b></div>
            <div className="rounded-lg bg-[#122330] p-3"><p className="text-slate-400">وثیقه</p><b className="mt-1 block font-mono text-white" dir="ltr">{value(position.collateral)} {position.dstCurrency}</b></div>
            <div className="rounded-lg bg-[#122330] p-3"><p className="text-slate-400">تعهد</p><b className="mt-1 block font-mono text-white" dir="ltr">{value(position.liability)} {position.dstCurrency}</b></div>
            <div className="rounded-lg bg-[#122330] p-3"><p className="text-slate-400">قیمت ورود</p><b className="mt-1 block font-mono text-white" dir="ltr">{value(position.entryPrice)}</b></div>
            <div className="rounded-lg bg-[#122330] p-3"><p className="text-slate-400">قیمت بازار</p><b className="mt-1 block font-mono text-white" dir="ltr">{value(position.markPrice)}</b></div>
            <div className="rounded-lg bg-[#122330] p-3"><p className="text-slate-400">لیکوییدیشن</p><b className="mt-1 block font-mono text-white" dir="ltr">{value(position.liquidationPrice)}</b></div>
            <div className="rounded-lg bg-[#122330] p-3"><p className="text-slate-400">نسبت مارجین</p><b className="mt-1 block font-mono text-white" dir="ltr">{value(position.marginRatio)}</b></div>
          </div>

          <div className="mt-3 rounded-xl border border-white/10 bg-[#101d2a] p-3">
            <p className="text-[11px] text-slate-400">سود و زیان محقق‌نشده اعلامی نوبیتکس</p>
            <div className="mt-1 flex flex-wrap items-baseline justify-between gap-2">
              <b className={pnlKnown ? pnl >= 0 ? "font-mono text-lg text-emerald-300" : "font-mono text-lg text-rose-300" : "font-mono text-lg text-slate-300"} dir="ltr">{pnlKnown ? `${pnl > 0 ? "+" : ""}${pnl.toFixed(3)} ${position.dstCurrency}` : "نامشخص"}</b>
              <b className={percentKnown ? pnlPercent >= 0 ? "font-mono text-sm text-emerald-300" : "font-mono text-sm text-rose-300" : "font-mono text-sm text-slate-400"} dir="ltr">{percentKnown ? `${pnlPercent > 0 ? "+" : ""}${pnlPercent.toFixed(2)}%` : "—"}</b>
            </div>
            <p className="mt-2 text-[10px] leading-5 text-amber-200/90">این اعداد برآورد لحظه‌ای گزارش‌شده توسط نوبیتکس‌اند، نه سود قطعی بستن. مبلغ نهایی به قیمت اجرای واقعی، حجم پرشده و کارمزد خروج بستگی دارد. هزینه تمدید ثبت‌شده: <bdi dir="ltr" className="font-mono">{value(position.extensionFee)} {position.dstCurrency}</bdi>.</p>
          </div>

          <div className="mt-3 flex items-start gap-2 rounded-lg border border-amber-400/20 bg-amber-400/[0.05] p-3 text-[10px] leading-5 text-amber-100">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <p>برای فعال‌شدن ارسال، باید پیش‌نمایش تازه مقدار آزاد، قیمت قابل اجرا و عمق سفارش از سمت سرور تکمیل شود. تا آن زمان این پنجره فقط اطلاعات موقعیت را نمایش می‌دهد و هیچ سفارشی ارسال نمی‌کند.</p>
          </div>

          <div className="mt-4 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button type="button" variant="outline" onClick={onClose} className="h-10 border-white/10">انصراف</Button>
            <Button type="button" disabled={!canClose || submitting} onClick={() => setConfirmFullClose(true)} className="h-10 bg-[#c6a15b] font-bold text-[#111720] hover:bg-[#d0ad6c] disabled:opacity-50">"پیش‌نمایش اجرای سفارش تکمیل نشده"</Button>
          </div>
        </section>
      </div>

      {confirmFullClose ? (
        <div className="fixed inset-0 z-[80] flex items-center justify-center bg-black/80 p-3" role="alertdialog" aria-modal="true" aria-labelledby="external-position-confirm-title" dir="rtl">
          <section className="w-full max-w-md rounded-2xl border border-rose-400/20 bg-[#101d2a] p-4 shadow-2xl">
            <div className="flex items-center gap-2 text-rose-200"><AlertTriangle className="h-5 w-5" /><h3 id="external-position-confirm-title" className="font-bold">تأیید نهایی بستن موقعیت</h3></div>
            <p className="mt-3 text-xs leading-6 text-slate-300">این موقعیت خارج از ربات تریدمون و مستقیماً در حساب نوبیتکس باز شده است. درخواست بستن کامل آن یک عملیات واقعی و غیرقابل برگشت در صرافی است. تا تکمیل پیش‌نمایش قیمت و مقدار، امکان ارسال این درخواست از این پنجره فعال نیست.</p>
            <label className="mt-3 flex cursor-pointer items-start gap-2 rounded-lg border border-white/10 bg-black/15 p-3 text-[11px] leading-5 text-slate-200">
              <input type="checkbox" checked={confirmExternal} onChange={(event) => setConfirmExternal(event.target.checked)} className="mt-1 h-4 w-4 accent-[#c6a15b]" />
              تأیید می‌کنم این موقعیت خارج از تریدمون باز شده و می‌خواهم آن را در نوبیتکس ببندم.
            </label>
            <div className="mt-4 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <Button type="button" variant="outline" disabled={submitting} onClick={() => setConfirmFullClose(false)} className="h-10 border-white/10">بازگشت</Button>
              <Button type="button" disabled={!confirmExternal || !canClose || submitting} onClick={() => void onConfirm(position)} className="h-10 bg-rose-600 font-bold text-white hover:bg-rose-500 disabled:opacity-50">"ارسال تا تکمیل پیش‌نمایش غیرفعال است"</Button>
            </div>
          </section>
        </div>
      ) : null}
    </>
  );
}
