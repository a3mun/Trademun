"use client";

import { useEffect, useMemo, useState } from "react";
import { Check, Loader2, PauseCircle, PlayCircle, Save, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { getToken } from "@/lib/auth";

type Market = { symbol: string; ticker: string };
const CORE_SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT", "XAUTUSDT"] as const;
const MAX_SYMBOLS = 10;
const MAX_TIMEFRAMES = 3;

type Preferences = {
  mode: "paper";
  symbols: string[];
  timeframes: string[];
  direction: "long" | "short" | "both";
  strategy: "swing";
  analysis_risk_profile: "conservative" | "aggressive";
  execution_authorized: false;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const TIMEFRAMES = [
  { value: "۱ دقیقه", label: "۱ دقیقه" },
  { value: "۵ دقیقه", label: "۵ دقیقه" },
  { value: "۱۵ دقیقه", label: "۱۵ دقیقه" },
  { value: "۳۰ دقیقه", label: "۳۰ دقیقه" },
  { value: "۱ ساعت", label: "۱ ساعت" },
  { value: "روزانه", label: "روزانه" },
];

export function NobitexOpportunityPreferences() {
  const [markets, setMarkets] = useState<Market[]>([]);
  const [requiredSymbols, setRequiredSymbols] = useState<string[]>([...CORE_SYMBOLS]);
  const [unavailableRequiredSymbols, setUnavailableRequiredSymbols] = useState<string[]>([]);
  const [preferences, setPreferences] = useState<Preferences | null>(null);
  const [marketSearch, setMarketSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [backgroundScanEnabled, setBackgroundScanEnabled] = useState(false);
  const [backgroundScanWorkerEnabled, setBackgroundScanWorkerEnabled] = useState(false);
  const [backgroundScanLastAt, setBackgroundScanLastAt] = useState<string | null>(null);
  const [backgroundScanLastStatus, setBackgroundScanLastStatus] = useState<string | null>(null);
  const [scanToggleBusy, setScanToggleBusy] = useState(false);

  const headers = useMemo(() => {
    const token = getToken();
    return token ? { Authorization: `Bearer ${token}`, "Content-Type": "application/json" } : {};
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      if (!headers.Authorization) {
        setLoading(false);
        setError("برای دریافت تنظیمات وارد حساب شوید.");
        return;
      }
      try {
        const response = await fetch(`${API_URL}/trading-bot/paper/opportunity-preferences`, { headers, cache: "no-store" });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          const detail = payload.detail;
          if (detail === "no_active_margin_markets_available") {
            throw new Error("در حال حاضر هیچ‌یک از نمادهای اصلی تریدمون در بازار تعهدی فعال و قابل تحلیل نوبیتکس نیست.");
          }
          throw new Error(detail || "دریافت فهرست بازارهای تعهدی ناموفق بود.");
        }
        if (!cancelled) {
          setMarkets(Array.isArray(payload.available_markets) ? payload.available_markets : []);
          setRequiredSymbols(Array.isArray(payload.required_symbols) ? payload.required_symbols : []);
          setUnavailableRequiredSymbols(Array.isArray(payload.unavailable_required_symbols) ? payload.unavailable_required_symbols : []);
          setPreferences(payload.preferences as Preferences);
          setBackgroundScanEnabled(payload.background_scan_enabled === true);
          setBackgroundScanWorkerEnabled(payload.background_scan_worker_enabled === true);
          setBackgroundScanLastAt(typeof payload.background_scan_last_scan_at === "string" ? payload.background_scan_last_scan_at : null);
          setBackgroundScanLastStatus(typeof payload.background_scan_last_scan_status === "string" ? payload.background_scan_last_scan_status : null);
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "دریافت تنظیمات ناموفق بود.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => { cancelled = true; };
  }, [headers]);

  const customSymbolCount = preferences?.symbols.filter((symbol) => !requiredSymbols.includes(symbol)).length || 0;
  const scanWorkload = (preferences?.symbols.length || 0) * (preferences?.timeframes.length || 0);
  const workloadExceeded = scanWorkload > 30;

  const toggleSymbol = (symbol: string) => {
    setPreferences((current) => {
      if (!current) return current;
      const selected = current.symbols.includes(symbol)
        ? current.symbols.filter((item) => item !== symbol)
        : [...current.symbols, symbol];
      if (selected.length < 1 || selected.length > MAX_SYMBOLS) return current;
      return { ...current, symbols: selected };
    });
  };

  const toggleTimeframe = (timeframe: string) => {
    setPreferences((current) => {
      if (!current) return current;
      const selected = current.timeframes.includes(timeframe)
        ? current.timeframes.filter((item) => item !== timeframe)
        : [...current.timeframes, timeframe];
      return selected.length >= 1 && selected.length <= MAX_TIMEFRAMES ? { ...current, timeframes: selected } : current;
    });
  };

  const toggleBackgroundScan = async () => {
    if (!headers.Authorization) return;
    setScanToggleBusy(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/opportunity-background-scan`, {
        method: "PUT",
        headers,
        body: JSON.stringify({ active: !backgroundScanEnabled }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "تغییر وضعیت اسکن خودکار انجام نشد.");
      setBackgroundScanEnabled(payload.background_scan_enabled === true);
      setBackgroundScanWorkerEnabled(payload.background_scan_worker_enabled === true);
      setBackgroundScanLastAt(typeof payload.background_scan_last_scan_at === "string" ? payload.background_scan_last_scan_at : null);
      setBackgroundScanLastStatus(typeof payload.background_scan_last_scan_status === "string" ? payload.background_scan_last_scan_status : null);
      setNotice(payload.background_scan_enabled
        ? payload.background_scan_worker_enabled
          ? "درخواست پایش فعال شد؛ سرویس سرور آماده اجرای اسکن‌های دوره‌ای است."
          : "درخواست پایش ذخیره شد؛ اجرای دوره‌ای تا فعال‌شدن سرویس زمان‌بندی سرور شروع نمی‌شود."
        : "درخواست پایش پس‌زمینه غیرفعال شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "تغییر وضعیت اسکن خودکار انجام نشد.");
    } finally {
      setScanToggleBusy(false);
    }
  };

  const save = async () => {
    if (!preferences || !headers.Authorization) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/opportunity-preferences`, {
        method: "PUT",
        headers,
        body: JSON.stringify({
          symbols: preferences.symbols,
          timeframes: preferences.timeframes,
          direction: preferences.direction,
        }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "ذخیره تنظیمات انجام نشد.");
      setPreferences(payload.preferences as Preferences);
      setBackgroundScanWorkerEnabled(payload.background_scan_worker_enabled === true);
      setBackgroundScanLastAt(typeof payload.background_scan_last_scan_at === "string" ? payload.background_scan_last_scan_at : null);
      setBackgroundScanLastStatus(typeof payload.background_scan_last_scan_status === "string" ? payload.background_scan_last_scan_status : null);
      setNotice("تنظیمات اسکن ذخیره شد؛ موتور تحلیل تریدمون بدون تغییر باقی می‌ماند.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "ذخیره تنظیمات انجام نشد.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mt-3 rounded-xl border border-white/[0.08] bg-[#0a141e] p-3">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-bold text-white">تنظیمات اسکن</p>
          <p className="mt-1 text-xs text-slate-400">بازارها، بازه تحلیل و جهت‌های مجاز در حالت دمو</p>
        </div>
        <span className="rounded-full border border-emerald-500/20 bg-emerald-500/[0.06] px-2 py-1 text-[11px] font-bold text-emerald-300">نوبیتکس فعال</span>
      </div>
      <div className="mb-3 grid grid-cols-2 gap-2">
        <div className="rounded-lg border border-emerald-500/20 bg-emerald-500/[0.06] px-3 py-2">
          <p className="text-xs font-bold text-emerald-300">دمو · فعال</p>
          <p className="mt-1 text-[11px] text-slate-500">شبیه‌سازی بدون سفارش واقعی</p>
        </div>
        <div className="rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2 opacity-60" aria-disabled="true">
          <p className="text-xs font-bold text-slate-400">عملیاتی واقعی · قفل</p>
          <p className="mt-1 text-[11px] text-slate-600">پس از تکمیل مجوز و آزمون ایمنی</p>
        </div>
      </div>
      <div className="mb-3 flex flex-wrap gap-2" role="group" aria-label="صرافی‌های پشتیبانی‌شده">
        <span className="rounded-lg border border-[#d6ad60]/30 bg-[#d6ad60]/10 px-3 py-2 text-xs font-bold text-[#e2c17e]" aria-current="true">نوبیتکس</span>
        <span className="rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-xs text-slate-500" aria-disabled="true">والکس · به‌زودی</span>
        <span className="rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-xs text-slate-500" aria-disabled="true">بیت‌پین · به‌زودی</span>
      </div>
      {loading ? (
        <div className="flex items-center gap-2 py-4 text-[11px] text-slate-400"><Loader2 className="h-4 w-4 animate-spin" /> دریافت بازارهای تعهدی فعال نوبیتکس...</div>
      ) : preferences ? (
        <>
          <div className="mb-3 rounded-lg border border-white/[0.07] bg-white/[0.025] px-3 py-2">
            <p className="text-xs font-medium text-slate-200">در این چرخه: <b className="font-mono text-white" dir="ltr">{preferences.symbols.length}</b> نماد · <b className="font-mono text-white" dir="ltr">{preferences.timeframes.length}</b> تایم‌فریم · {preferences.direction === "both" ? "لانگ و شورت" : preferences.direction === "long" ? "فقط لانگ" : "فقط شورت"}</p>
          </div>
          <div className="mb-3">
            <div className="mb-2 flex items-center justify-between">
              <p className="text-xs font-bold text-slate-200">نمادهای منتخب</p>
              <span className="font-mono text-xs text-slate-400" dir="ltr">{preferences.symbols.length} / {MAX_SYMBOLS}</span>
            </div>
            {markets.length ? (
              <>
                <p className="mb-2 text-[10px] font-semibold text-slate-400">۷ نماد پیش‌فرض · قابل انتخاب و حذف</p>
                <div className="mb-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
                  {CORE_SYMBOLS.map((symbol) => {
                    const active = preferences.symbols.includes(symbol);
                    const unavailable = !markets.some((market) => market.symbol === symbol);
                    const disabled = unavailable || (active ? preferences.symbols.length <= 1 : preferences.symbols.length >= MAX_SYMBOLS);
                    return (
                      <button key={symbol} type="button" onClick={() => toggleSymbol(symbol)} disabled={disabled}
                        className={`flex min-w-0 items-center justify-between gap-2 rounded-lg border px-2 py-2 font-mono text-xs transition disabled:cursor-not-allowed disabled:opacity-40 ${active ? "border-[#d6ad60]/35 bg-[#d6ad60]/[0.08] text-white" : "border-white/[0.07] bg-white/[0.02] text-slate-400"}`} dir="ltr" aria-pressed={active}>
                        <span>{symbol}</span>{active ? <Check className="h-3.5 w-3.5 shrink-0 text-[#e2c17e]" /> : <span className="text-[9px] text-slate-500">افزودن</span>}
                      </button>
                    );
                  })}
                </div>
                {unavailableRequiredSymbols.length > 0 && (
                  <p className="mb-3 rounded-lg border border-amber-500/15 bg-amber-500/[0.04] px-3 py-2 text-[10px] leading-5 text-amber-200">
                    فعلاً {unavailableRequiredSymbols.join("، ")} در فهرست بازارهای تعهدی فعال نیستند؛ می‌توانید از میان سایر بازارهای فعال انتخاب کنید.
                  </p>
                )}
                <div className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                    <p className="text-[11px] font-bold text-slate-200">افزودن نماد دلخواه</p>
                    <span className="font-mono text-[10px] text-slate-400" dir="ltr">{preferences.symbols.length} / {MAX_SYMBOLS}</span>
                  </div>
                  <Input value={marketSearch} onChange={(event) => setMarketSearch(event.target.value)} placeholder="جست‌وجوی نماد؛ مثل ADAUSDT" aria-label="جست‌وجوی نمادهای قابل افزودن" dir="ltr" className="h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white placeholder:text-slate-600" />
                  {!marketSearch.trim() && <p className="mt-2 text-[10px] text-slate-500">برای کوتاه ماندن این بخش، نمادها فقط پس از جست‌وجو نمایش داده می‌شوند.</p>}
                  <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {markets
                      .filter((item) => !(CORE_SYMBOLS as readonly string[]).includes(item.symbol) && item.symbol !== "PAXGUSDT")
                      .filter((item) => {
                        const query = marketSearch.trim().toUpperCase();
                        return !query || item.symbol.includes(query) || item.ticker.toUpperCase().includes(query);
                      })
                      .sort((a, b) => Number(preferences.symbols.includes(b.symbol)) - Number(preferences.symbols.includes(a.symbol)) || a.symbol.localeCompare(b.symbol))
                      .slice(0, marketSearch.trim() ? 12 : 0)
                      .map((market) => {
                        const checked = preferences.symbols.includes(market.symbol);
                        const customLimitReached = !checked && preferences.symbols.length >= MAX_SYMBOLS;
                        return (
                          <button key={market.symbol} type="button" onClick={() => toggleSymbol(market.symbol)} disabled={customLimitReached}
                            className={`flex min-w-0 items-center justify-between gap-2 rounded-lg border px-2 py-2 text-left font-mono text-xs transition disabled:cursor-not-allowed ${checked ? "border-[#d6ad60]/35 bg-[#d6ad60]/[0.08] text-white" : "border-white/[0.07] bg-white/[0.02] text-slate-400"} ${customLimitReached ? "opacity-40" : ""}`}
                            aria-pressed={checked} dir="ltr">
                            <span>{market.symbol}</span>
                            {checked && <Check className="h-3.5 w-3.5 shrink-0 text-[#e2c17e]" />}
                          </button>
                        );
                      })}
                  </div>
                  {markets.filter((item) => !(CORE_SYMBOLS as readonly string[]).includes(item.symbol) && item.symbol !== "PAXGUSDT").filter((item) => {
                    const query = marketSearch.trim().toUpperCase();
                    return query && (item.symbol.includes(query) || item.ticker.toUpperCase().includes(query));
                  }).length === 0 && marketSearch.trim() && <p className="mt-2 text-[10px] text-slate-500">نمادی با این عبارت در بازارهای تعهدی قابل بررسی پیدا نشد.</p>}
                </div>
              </>
            ) : <p className="rounded-lg border border-amber-500/15 p-3 text-xs text-amber-200">در حال حاضر بازار تعهدی فهرست‌شده با نگاشت تحلیل تریدمون پیدا نشد.</p>}
            <p className="mt-2 text-[11px] leading-5 text-slate-500">۷ نماد اصلی شامل XAUT/USDT ثابت هستند؛ حداکثر ۳ نماد دیگر انتخاب کنید. PAXG در این فهرست نیست.</p>
            <p className="mt-1 text-[10px] leading-5 text-slate-500">شناسایی فرصت به معنی امکان ورود نیست؛ ظرفیت استخر و محدودیت حساب پیش از هر موقعیت آزمایشی جداگانه بررسی می‌شود.</p>
          </div>
          <div className="mb-3">
            <p className="mb-2 text-xs font-bold text-slate-200">بازه‌های تحلیل Swing</p>
            <div className="flex flex-wrap gap-2">
              {TIMEFRAMES.map((tf) => {
                const checked = preferences.timeframes.includes(tf.value);
                return <button key={tf.value} type="button" onClick={() => toggleTimeframe(tf.value)}
                  className={`rounded-lg border px-3 py-2 text-xs ${checked ? "border-[#d6ad60]/35 bg-[#d6ad60]/[0.08] text-[#e2c17e]" : "border-white/[0.07] text-slate-400"}`}
                  aria-pressed={checked}>{tf.label}</button>;
              })}
            </div>
            <p className={`mt-2 text-[11px] ${workloadExceeded ? "text-amber-300" : "text-slate-500"}`}>
              بار هر اسکن: <b className="font-mono" dir="ltr">{scanWorkload} / 30</b> بررسی؛ سقف برای کنترل فشار سرور اعمال شده است.
            </p>
          </div>
          <div className="mb-3">
            <p className="mb-2 text-xs font-bold text-slate-200">جهت مجاز فرصت‌ها</p>
            <div className="grid grid-cols-3 gap-2">
              {([{ value: "both", label: "لانگ و شورت" }, { value: "long", label: "فقط لانگ" }, { value: "short", label: "فقط شورت" }] as const).map((item) => (
                <button key={item.value} type="button" onClick={() => setPreferences((current) => current ? { ...current, direction: item.value } : current)}
                  className={`rounded-lg border px-2 py-2 text-xs ${preferences.direction === item.value ? "border-[#d6ad60]/35 bg-[#d6ad60]/[0.08] text-[#e2c17e]" : "border-white/[0.07] text-slate-400"}`}
                  aria-pressed={preferences.direction === item.value}>{item.label}</button>
              ))}
            </div>
          </div>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-white/[0.07] bg-white/[0.02] p-3">
            <div>
              <p className="text-xs font-bold text-slate-100">پایش دوره‌ای فرصت‌ها</p>
              <p className="mt-1 text-[11px] leading-5 text-slate-400">هر ۱۰ دقیقه؛ حداکثر ۵ نشست و ۳۰ بررسی برای هر نشست. فقط اسکن و ثبت رویداد است و موقعیت باز نمی‌کند؛ ورود خودکار دمو تنظیم جداگانه‌ای در بخش مدیریت ریسک دارد.</p>
              <p className={`mt-1 text-[11px] leading-5 ${backgroundScanWorkerEnabled ? "text-emerald-300" : "text-amber-300"}`}>{backgroundScanWorkerEnabled ? "سرویس زمان‌بندی سرور آماده است." : "سرویس زمان‌بندی سرور فعلاً غیرفعال است؛ فعال‌سازی این گزینه فقط درخواست شما را ذخیره می‌کند."}</p>
              <p className="mt-1 text-[11px] leading-5 text-slate-400">{backgroundScanLastStatus === "completed" ? "آخرین اسکن موفق" : backgroundScanLastStatus === "failed" ? "آخرین اسکن با خطا پایان یافت" : backgroundScanLastStatus === "market_unavailable" ? "فهرست بازارها در آخرین تلاش در دسترس نبود" : backgroundScanLastStatus === "configuration_error" ? "تنظیمات اسکن نیازمند بررسی است" : "هنوز اسکن پس‌زمینه‌ای ثبت نشده"}{backgroundScanLastAt ? " · " + new Date(backgroundScanLastAt).toLocaleString("fa-IR") : ""}</p>
            </div>
            <Button type="button" onClick={() => void toggleBackgroundScan()} disabled={scanToggleBusy || saving}
              variant="outline" className={`h-8 border-white/10 text-xs ${backgroundScanEnabled ? "text-emerald-300" : "text-slate-300"}`}>
              {scanToggleBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : backgroundScanEnabled ? <PauseCircle className="h-3.5 w-3.5" /> : <PlayCircle className="h-3.5 w-3.5" />}
              {backgroundScanEnabled ? "لغو درخواست" : "ثبت درخواست پایش"}
            </Button>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-3">
            <p className="text-[11px] text-slate-400">دمو · Swing · پروفایل از مدیریت ریسک · بدون سفارش واقعی</p>
            <Button type="button" onClick={() => void save()} disabled={saving || preferences.symbols.length < 1 || preferences.symbols.length > MAX_SYMBOLS || preferences.timeframes.length < 1 || preferences.timeframes.length > MAX_TIMEFRAMES || workloadExceeded || markets.length === 0}
              className="h-8 bg-[#d6ad60] text-xs font-bold text-[#17212b] hover:bg-[#e2c17e]">
              {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
              ذخیره تنظیمات
            </Button>
          </div>
        </>
      ) : null}
      {error && <p role="alert" className="mt-2 text-xs text-rose-300">{error}</p>}
      {notice && <p role="status" aria-live="polite" className="mt-2 flex items-center gap-1 text-xs text-emerald-300"><ShieldCheck className="h-3.5 w-3.5" />{notice}</p>}
    </div>
  );
}
