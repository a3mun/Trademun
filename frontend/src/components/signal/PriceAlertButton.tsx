"use client";

import { useEffect, useMemo, useState } from "react";
import { Bell, Trash2 } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { getUser } from "@/lib/auth";

type PriceAlert = {
  id: string;
  ticker: string;
  source: string;
  tickerName: string;
  condition: "above" | "below";
  targetPrice: number;
  createdAt: number;
};

const STORAGE_KEY = "trademun_price_alerts_v1";
const MAX_SYMBOLS = 5;
const MAX_ALERTS_PER_SYMBOL = 2;

function formatPrice(value: number) {
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 8 }).format(value);
}

export function PriceAlertButton({
  ticker,
  tickerName,
  source,
  currentPrice,
}: {
  ticker: string;
  tickerName: string;
  source: string;
  currentPrice: number;
}) {
  const [open, setOpen] = useState(false);
  const [alerts, setAlerts] = useState<PriceAlert[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [storageKey, setStorageKey] = useState<string | null>(null);
  const [condition, setCondition] = useState<"above" | "below">("above");
  const [targetPrice, setTargetPrice] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(""), 6000);
    return () => window.clearTimeout(timer);
  }, [notice]);

  const symbolKey = `${ticker.toUpperCase()}|${source}`;
  const tickerAlerts = useMemo(
    () => alerts.filter((alert) => alert.ticker.toUpperCase() === ticker.toUpperCase()),
    [alerts, ticker],
  );
  const sourceAlerts = useMemo(
    () => tickerAlerts.filter((alert) => alert.source === source),
    [tickerAlerts, source],
  );
  const trackedSymbols = useMemo(
    () => new Set(alerts.map((alert) => alert.ticker.toUpperCase())),
    [alerts],
  );

  useEffect(() => {
    const loadAlerts = () => {
      setLoaded(false);
      setAlerts([]);
      const user = getUser();
      const identity = String(user?.id ?? user?.phone ?? "local");
      const key = `${STORAGE_KEY}:${identity}`;
      setStorageKey(key);
      try {
        const raw = window.localStorage.getItem(key);
        const parsed = raw ? JSON.parse(raw) : [];
        const normalized: PriceAlert[] = [];
        const counts = new Map<string, number>();
        const symbols = new Set<string>();
        if (Array.isArray(parsed)) {
          for (const item of parsed) {
            if (!item || typeof item.id !== "string" || typeof item.ticker !== "string" ||
              typeof item.source !== "string" || (item.condition !== "above" && item.condition !== "below") ||
              !Number.isFinite(item.targetPrice) || item.targetPrice <= 0) continue;
            const itemKey = item.ticker.toUpperCase();
            if (!symbols.has(itemKey) && symbols.size >= MAX_SYMBOLS) continue;
            const count = counts.get(itemKey) || 0;
            if (count >= MAX_ALERTS_PER_SYMBOL) continue;
            symbols.add(itemKey);
            counts.set(itemKey, count + 1);
            normalized.push(item as PriceAlert);
          }
        }
        setAlerts(normalized);
      } catch {
        setAlerts([]);
      } finally {
        setLoaded(true);
      }
    };
    loadAlerts();
    window.addEventListener("trademun-auth-changed", loadAlerts);
    return () => window.removeEventListener("trademun-auth-changed", loadAlerts);
  }, []);

  useEffect(() => {
    if (!loaded || !storageKey) return;
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(alerts));
    } catch {
      setNotice("ذخیره هشدارها در این مرورگر امکان‌پذیر نیست.");
    }
  }, [alerts, loaded, storageKey]);

  useEffect(() => {
    if (!loaded || !Number.isFinite(currentPrice) || currentPrice <= 0) return;
    const triggered = sourceAlerts.filter((alert) =>
      alert.condition === "above"
        ? currentPrice >= alert.targetPrice
        : currentPrice <= alert.targetPrice
    );
    if (!triggered.length) return;

    const triggeredIds = new Set(triggered.map((alert) => alert.id));
    setAlerts((previous) => previous.filter((alert) => !triggeredIds.has(alert.id)));

    const message = triggered
      .map((alert) => `${alert.tickerName}: قیمت به ${formatPrice(currentPrice)} رسید.`)
      .join(" ");
    setNotice(message);

    if ("Notification" in window && Notification.permission === "granted") {
      try {
        new Notification("هشدار قیمت تریدمون", {
          body: message,
          icon: "/icon-192.png",
          tag: `trademun-price-${symbolKey}`,
        });
      } catch {
        // هشدار داخل صفحه همچنان نمایش داده می‌شود.
      }
    }
  }, [currentPrice, loaded, sourceAlerts, symbolKey]);

  const saveAlert = async () => {
    setError("");
    const target = Number(targetPrice);
    if (!Number.isFinite(target) || target <= 0) {
      setError("یک قیمت معتبر و بزرگ‌تر از صفر وارد کنید.");
      return;
    }
    if (tickerAlerts.length >= MAX_ALERTS_PER_SYMBOL) {
      setError("برای هر نماد حداکثر دو هشدار می‌توانید ثبت کنید.");
      return;
    }
    if (!trackedSymbols.has(ticker.toUpperCase()) && trackedSymbols.size >= MAX_SYMBOLS) {
      setError("هم‌زمان می‌توانید برای حداکثر پنج نماد هشدار فعال داشته باشید.");
      return;
    }
    if (tickerAlerts.some((alert) => alert.source === source && alert.condition === condition && alert.targetPrice === target)) {
      setError("این هشدار قبلاً برای نماد انتخاب‌شده ثبت شده است.");
      return;
    }
    if (currentPrice > 0 && condition === "above" && target <= currentPrice) {
      setError("برای هشدار صعودی، قیمت هدف باید بالاتر از قیمت فعلی باشد.");
      return;
    }
    if (currentPrice > 0 && condition === "below" && target >= currentPrice) {
      setError("برای هشدار نزولی، قیمت هدف باید پایین‌تر از قیمت فعلی باشد.");
      return;
    }

    let permissionMessage = "";
    if ("Notification" in window && Notification.permission === "default") {
      try {
        const permission = await Notification.requestPermission();
        permissionMessage = permission === "granted"
          ? "اعلان مرورگر فعال شد."
          : "هشدار ذخیره شد؛ برای اعلان سیستمی، مجوز اعلان مرورگر را فعال کنید.";
      } catch {
        permissionMessage = "هشدار ذخیره شد؛ اعلان سیستمی در این مرورگر در دسترس نیست.";
      }
    } else if (!( "Notification" in window) || Notification.permission !== "granted") {
      permissionMessage = "هشدار ذخیره شد؛ اعلان درون صفحه فعال است.";
    } else {
      permissionMessage = "هشدار ذخیره شد.";
    }

    setAlerts((previous) => [...previous, {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      ticker,
      source,
      tickerName,
      condition,
      targetPrice: target,
      createdAt: Date.now(),
    }]);
    setTargetPrice("");
    setNotice(permissionMessage);
  };

  const removeAlert = (id: string) => {
    setAlerts((previous) => previous.filter((alert) => alert.id !== id));
  };

  return (
    <>
      <button
        type="button"
        onClick={() => { setOpen(true); setError(""); }}
        aria-label="تنظیم هشدار قیمت"
        title="هشدار قیمت"
        className={`relative rounded-md p-1 transition-colors ${tickerAlerts.length ? "text-[#d6ad60]" : "text-muted-foreground hover:text-[#d6ad60]"}`}
      >
        <Bell className="h-3.5 w-3.5" />
        {tickerAlerts.length > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-3 w-3 items-center justify-center rounded-full bg-[#d6ad60] text-[8px] font-bold text-[#07111f]">
            {tickerAlerts.length}
          </span>
        )}
      </button>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-sm border border-white/10 bg-[#051118] text-white">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-base text-[#d6ad60]">
              <Bell className="h-4 w-4" />
              هشدار قیمت {tickerName || ticker}
            </DialogTitle>
          </DialogHeader>

          <div className="space-y-3">
            <div className="rounded-lg border border-white/10 bg-black/10 p-3 text-xs text-slate-300">
              قیمت فعلی: <span className="num font-bold text-white" dir="ltr">{currentPrice > 0 ? formatPrice(currentPrice) : "—"}</span>
              <span className="mt-1 block text-[11px] text-slate-500">حداکثر دو هشدار برای هر نماد و پنج نماد به‌صورت هم‌زمان.</span>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <button type="button" onClick={() => setCondition("above")} className={`rounded-lg border px-3 py-2 text-xs transition-colors ${condition === "above" ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-300" : "border-white/10 text-slate-400"}`}>
                رسیدن به بالای قیمت
              </button>
              <button type="button" onClick={() => setCondition("below")} className={`rounded-lg border px-3 py-2 text-xs transition-colors ${condition === "below" ? "border-red-500/50 bg-red-500/10 text-red-300" : "border-white/10 text-slate-400"}`}>
                رسیدن به زیر قیمت
              </button>
            </div>

            <label className="block space-y-1.5 text-xs text-slate-300">
              قیمت هدف
              <input
                type="number"
                inputMode="decimal"
                min="0"
                step="any"
                value={targetPrice}
                onChange={(event) => setTargetPrice(event.target.value)}
                placeholder="قیمت موردنظر را وارد کنید"
                className="h-11 w-full rounded-lg border border-white/10 bg-[#030712] px-3 text-left text-sm text-white outline-none transition-colors focus:border-[#d6ad60]/60"
                dir="ltr"
              />
            </label>

            {tickerAlerts.length > 0 && (
              <div className="space-y-2">
                <p className="text-xs font-semibold text-slate-300">هشدارهای فعال این نماد</p>
                {tickerAlerts.map((alert) => (
                  <div key={alert.id} className="flex items-center justify-between gap-2 rounded-lg border border-white/10 px-3 py-2 text-xs">
                    <span className="text-slate-300">{alert.source !== source ? <small className="ml-1 text-slate-500">{alert.source}</small> : null}{alert.condition === "above" ? "بالاتر از" : "پایین‌تر از"} <b className="num text-white" dir="ltr">{formatPrice(alert.targetPrice)}</b></span>
                    <button type="button" onClick={() => removeAlert(alert.id)} aria-label="حذف هشدار" className="rounded p-1 text-slate-500 hover:text-red-400">
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}

            {error && <p role="alert" className="text-xs text-red-400">{error}</p>}
            {notice && <p role="status" className="text-xs leading-5 text-emerald-300">{notice}</p>}

            <div className="flex gap-2 pt-1">
              <Button type="button" onClick={saveAlert} disabled={!loaded || !ticker} className="flex-1 bg-[#d6ad60] text-sm font-bold text-[#07111f] hover:bg-[#e1bd78]">
                ثبت هشدار
              </Button>
              <Button type="button" variant="outline" onClick={() => setOpen(false)} className="border-white/15 text-sm text-slate-300 hover:bg-white/5">
                بستن
              </Button>
            </div>
            <p className="text-[10px] leading-5 text-slate-500">
              هشدارها روی همین مرورگر ذخیره می‌شوند و تا زمانی که صفحه تریدمون باز باشد، قیمت زنده را بررسی می‌کنند. برای اعلان هنگام بسته‌بودن سایت، زیرساخت اعلان وب (Push) باید جداگانه فعال شود.
            </p>
          </div>
        </DialogContent>
      </Dialog>
      {notice && (
        <div role="status" aria-live="polite" className="fixed bottom-20 left-4 z-[90] max-w-[min(90vw,24rem)] rounded-xl border border-[#d6ad60]/25 bg-[#051118] px-4 py-3 text-xs leading-6 text-slate-200 shadow-xl">
          {notice}
        </div>
      )}
    </>
  );
}
