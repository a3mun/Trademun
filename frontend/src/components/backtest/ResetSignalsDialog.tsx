"use client";

import { useState } from "react";
import { AlertTriangle, Loader2, Trash2, KeyRound, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { api } from "@/lib/api";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSuccess: (deleted: number) => void;
}

const RESET_START = "2026-12-02T00:00:00Z";

export function ResetSignalsDialog({ open, onOpenChange, onSuccess }: Props) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {open && (
        <ResetDialogBody
          onClose={() => onOpenChange(false)}
          onSuccess={onSuccess}
        />
      )}
    </Dialog>
  );
}

function ResetDialogBody({
  onClose,
  onSuccess,
}: {
  onClose: () => void;
  onSuccess: (deleted: number) => void;
}) {
  const [passcode, setPasscode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<{
    start_at: string;
    end_at: string;
    matched: number;
    preserved_before: number;
    preserved_after: number;
  } | null>(null);

  const passOk = passcode.trim().length >= 8;

  const handlePreview = async () => {
    if (!passOk) {
      setError("کلید ادمین را وارد کنید");
      return;
    }
    setBusy(true);
    setError("");
    setPreview(null);
    try {
      const res = await api.get("/backtest/reset/preview", {
        params: { start_at: RESET_START, end_at: new Date().toISOString() },
        headers: { "X-API-Key": passcode.trim() },
      });
      setPreview(res.data);
    } catch (e: unknown) {
      const err = e as { response?: { status?: number; data?: { detail?: string } } };
      setError(err.response?.data?.detail || "دریافت پیش‌نمایش ناموفق بود");
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async () => {
    if (!preview || !passOk) return;
    setBusy(true);
    setError("");
    try {
      const res = await api.delete("/backtest/reset", {
        params: {
          start_at: preview.start_at,
          end_at: preview.end_at,
          expected_count: preview.matched,
        },
        headers: { "X-API-Key": passcode.trim() },
      });
      onSuccess(res.data?.deleted ?? 0);
      onClose();
    } catch (e: unknown) {
      const err = e as { response?: { status?: number; data?: { detail?: string } } };
      setError(err.response?.data?.detail || "حذف انجام نشد؛ دوباره پیش‌نمایش بگیرید");
      setPreview(null);
    } finally {
      setBusy(false);
    }
  };

  return (
    <DialogContent className="sm:max-w-md">
      <DialogHeader>
        <DialogTitle className="flex items-center gap-2 text-destructive">
          <AlertTriangle className="h-4 w-4" />
          پاک‌سازی محدود سیگنال‌ها
        </DialogTitle>
        <DialogDescription>
          فقط سیگنال‌های ثبت‌شده از ابتدای ۲ دسامبر ۲۰۲۶ تا زمان پیش‌نمایش انتخاب می‌شوند.
          سوابق تا پایان ۱ دسامبر دست‌نخورده می‌مانند.
        </DialogDescription>
      </DialogHeader>

      <div className="space-y-3">
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3 text-xs">
          <div className="mb-1 flex items-center gap-2 font-semibold text-emerald-400">
            <ShieldCheck className="h-4 w-4" /> محدوده محافظت‌شده
          </div>
          <p className="text-muted-foreground">هیچ رکوردی پیش از 2026-12-02 قابل حذف نیست. این عملیات فقط جدول سیگنال‌ها را هدف می‌گیرد.</p>
        </div>

        <div>
          <label htmlFor="reset-passcode" className="mb-1 flex items-center gap-1 text-xs font-medium">
            <KeyRound className="h-3 w-3" /> کلید ادمین سرور
          </label>
          <Input
            id="reset-passcode"
            type="password"
            dir="ltr"
            autoComplete="off"
            value={passcode}
            onChange={(e) => { setPasscode(e.target.value); setError(""); setPreview(null); }}
            placeholder="••••••••••••"
            disabled={busy}
          />
        </div>

        {preview && (
          <div className="rounded-lg border border-border p-3 text-xs space-y-2">
            <p className="font-semibold">پیش‌نمایش قبل از حذف</p>
            <div className="flex justify-between"><span>رکوردهای مشمول حذف</span><strong>{preview.matched.toLocaleString("fa-IR")}</strong></div>
            <div className="flex justify-between"><span>سوابق حفظ‌شده قبل از بازه</span><strong>{preview.preserved_before.toLocaleString("fa-IR")}</strong></div>
            <div className="flex justify-between"><span>رکوردهای بعد از پایان بازه</span><strong>{preview.preserved_after.toLocaleString("fa-IR")}</strong></div>
            <p className="text-muted-foreground" dir="ltr">{preview.start_at} — {preview.end_at}</p>
            <p className="text-destructive font-medium">برای حذف همین تعداد رکورد، تأیید نهایی را بزنید.</p>
          </div>
        )}

        {error && <p role="alert" className="rounded-md border border-destructive/30 bg-destructive/5 p-2 text-[11px] text-destructive">⚠️ {error}</p>}

        <DialogFooter className="gap-2">
          <Button variant="outline" onClick={onClose} disabled={busy}>انصراف</Button>
          {!preview ? (
            <Button onClick={handlePreview} disabled={busy || !passOk}>
              {busy ? <><Loader2 className="h-3.5 w-3.5 animate-spin" /> در حال بررسی...</> : "نمایش تعداد و بازه"}
            </Button>
          ) : (
            <Button variant="destructive" onClick={handleReset} disabled={busy}>
              {busy ? <><Loader2 className="h-3.5 w-3.5 animate-spin" /> در حال حذف...</> : <><Trash2 className="h-3.5 w-3.5" /> تأیید حذف {preview.matched.toLocaleString("fa-IR")} سیگنال</>}
            </Button>
          )}
        </DialogFooter>
      </div>
    </DialogContent>
  );
}
