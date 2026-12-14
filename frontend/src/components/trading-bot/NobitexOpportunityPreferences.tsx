"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Check, Loader2, ShieldCheck } from "lucide-react";
import { Input } from "@/components/ui/input";
import { getToken } from "@/lib/auth";

type Market = { symbol: string; ticker: string };
const CORE_SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT"] as const;
const MAX_SYMBOLS = 40;
const MAX_CUSTOM_SYMBOLS = 34;
const MAX_ANALYSIS_ATTEMPTS = 40;

type Preferences = {
  mode: "paper";
  symbols: string[];
  timeframes: string[];
  direction: "long" | "short" | "both";
  strategy: "swing";
  analysis_risk_profile: "aggressive";
  execution_authorized: false;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const TIMEFRAMES = [
  { value: "۱ دقیقه", label: "1 دقیقه" },
  { value: "۵ دقیقه", label: "5 دقیقه" },
  { value: "۱۵ دقیقه", label: "15 دقیقه" },
  { value: "۳۰ دقیقه", label: "30 دقیقه" },
  { value: "۱ ساعت", label: "1 ساعت" },
  { value: "روزانه", label: "روزانه" },
];

type NobitexOpportunityPreferencesProps = { sessionId: number | null; onRegisterSave?: (save: () => Promise<boolean>, reset: () => void, dirty: boolean, valid: boolean) => void; onBackgroundScanStateChange?: (enabled: boolean, workerEnabled: boolean) => void };

export function NobitexOpportunityPreferences({ sessionId, onRegisterSave, onBackgroundScanStateChange }: NobitexOpportunityPreferencesProps) {
  const [markets, setMarkets] = useState<Market[]>([]);
  const [requiredSymbols, setRequiredSymbols] = useState<string[]>([...CORE_SYMBOLS]);
  const [unavailableRequiredSymbols, setUnavailableRequiredSymbols] = useState<string[]>([]);
  const [preferences, setPreferences] = useState<Preferences | null>(null);
  const [savedPreferences, setSavedPreferences] = useState<Preferences | null>(null);
  const [marketSearch, setMarketSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [backgroundScanEnabled, setBackgroundScanEnabled] = useState(false);
  const [backgroundScanWorkerEnabled, setBackgroundScanWorkerEnabled] = useState(false);
  const [backgroundScanLastAt, setBackgroundScanLastAt] = useState<string | null>(null);
  const [backgroundScanLastStatus, setBackgroundScanLastStatus] = useState<string | null>(null);
  const [backgroundScanSaving, setBackgroundScanSaving] = useState(false);

  const headers = useMemo(() => {
    const value = new Headers();
    const token = getToken();
    if (token) {
      value.set("Authorization", `Bearer ${token}`);
      value.set("Content-Type", "application/json");
    }
    return value;
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      if (!sessionId) {
        setLoading(false);
        setPreferences(null);
        setSavedPreferences(null);
        setBackgroundScanEnabled(false);
        setBackgroundScanWorkerEnabled(false);
        setError("");
        return;
      }
      setLoading(true);
      setError("");
      if (!headers.get("Authorization")) {
        setLoading(false);
        setError("برای دریافت تنظیمات وارد حساب شوید.");
        return;
      }
      try {
        const response = await fetch(`${API_URL}/trading-bot/paper/opportunity-preferences`, { headers, cache: "no-store" });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          const detail = payload.detail;
          if (detail === "no_required_favourite_margin_markets_available") {
            throw new Error("در حال حاضر هیچ‌یک از نمادهای اصلی تریدمون در بازار تعهدی فعال و قابل تحلیل نوبیتکس نیست.");
          }
          throw new Error(detail || "دریافت فهرست بازارهای تعهدی ناموفق بود.");
        }
        if (!cancelled) {
          setMarkets(Array.isArray(payload.available_markets) ? payload.available_markets : []);
          setRequiredSymbols(Array.isArray(payload.required_symbols) ? payload.required_symbols : []);
          setUnavailableRequiredSymbols(Array.isArray(payload.unavailable_required_symbols) ? payload.unavailable_required_symbols : []);
          setPreferences(payload.preferences as Preferences);
          setSavedPreferences(payload.preferences as Preferences);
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
  }, [headers, sessionId]);

  useEffect(() => {
    onBackgroundScanStateChange?.(backgroundScanEnabled, backgroundScanWorkerEnabled);
  }, [backgroundScanEnabled, backgroundScanWorkerEnabled, onBackgroundScanStateChange]);

  const toggleBackgroundScan = async () => {
    if (!backgroundScanWorkerEnabled && !backgroundScanEnabled) {
      setError("سرویس پایش خودکار در این محیط خاموش است؛ ابتدا Worker پایش فرصت‌ها را در سرور فعال کنید.");
      return;
    }
    setBackgroundScanSaving(true);
    setError("");
    setNotice("");
    try {
      const nextActive = !backgroundScanEnabled;
      const response = await fetch(`${API_URL}/trading-bot/paper/opportunity-background-scan`, {
        method: "PUT",
        headers,
        body: JSON.stringify({ active: nextActive }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "تغییر وضعیت پایش خودکار انجام نشد.");
      setBackgroundScanEnabled(payload.background_scan_enabled === true);
      setBackgroundScanWorkerEnabled(payload.background_scan_worker_enabled === true);
      setBackgroundScanLastAt(typeof payload.background_scan_last_scan_at === "string" ? payload.background_scan_last_scan_at : null);
      setBackgroundScanLastStatus(typeof payload.background_scan_last_scan_status === "string" ? payload.background_scan_last_scan_status : null);
      setNotice(nextActive
        ? "پایش خودکار فرصت‌ها فعال شد؛ چرخه بعدی حداکثر تا 10 دقیقه دیگر اجرا می‌شود. هیچ موقعیتی خودکار ثبت نمی‌شود."
        : "پایش خودکار فرصت‌ها متوقف شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "تغییر وضعیت پایش خودکار انجام نشد.");
    } finally {
      setBackgroundScanSaving(false);
    }
  };

  const customSymbolCount = preferences?.symbols.filter((symbol) => !requiredSymbols.includes(symbol)).length || 0;
  const scanWorkload = (preferences?.symbols.length || 0) * (preferences?.timeframes.length || 0);
  const maxSelectableSymbols = Math.min(
    MAX_SYMBOLS,
    Math.floor(MAX_ANALYSIS_ATTEMPTS / Math.max(1, preferences?.timeframes.length || 1)),
  );
  const workloadExceeded = scanWorkload > MAX_ANALYSIS_ATTEMPTS;
  const preferencesValid = Boolean(preferences
    && preferences.symbols.length >= requiredSymbols.length
    && preferences.symbols.length <= maxSelectableSymbols
    && customSymbolCount <= MAX_CUSTOM_SYMBOLS
    && requiredSymbols.every((symbol) => preferences.symbols.includes(symbol))
    && preferences.timeframes.length >= 1
    && !workloadExceeded
    && markets.length > 0);

  const toggleSymbol = (symbol: string) => {
    setPreferences((current) => {
      if (!current) return current;
      if (requiredSymbols.includes(symbol)) return current;
      const selected = current.symbols.includes(symbol)
        ? current.symbols.filter((item) => item !== symbol)
        : [...current.symbols, symbol];
      const customCount = selected.filter((item) => !(CORE_SYMBOLS as readonly string[]).includes(item)).length;
      if (selected.length > MAX_SYMBOLS || customCount > MAX_CUSTOM_SYMBOLS || selected.length > Math.floor(MAX_ANALYSIS_ATTEMPTS / Math.max(1, current.timeframes.length))) return current;
      return { ...current, symbols: selected };
    });
  };

  const toggleTimeframe = (timeframe: string) => {
    setPreferences((current) => {
      if (!current) return current;
      const selected = current.timeframes.includes(timeframe)
        ? current.timeframes.filter((item) => item !== timeframe)
        : [...current.timeframes, timeframe];
      return selected.length ? { ...current, timeframes: selected } : current;
    });
  };



  const save = useCallback(async (): Promise<boolean> => {
    if (!preferences || !headers.get("Authorization")) return false;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/opportunity-preferences`, {
        method: "PUT",
        headers,
        body: JSON.stringify({ symbols: preferences.symbols, timeframes: preferences.timeframes, direction: preferences.direction }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "ذخیره تنظیمات انجام نشد.");
      setPreferences(payload.preferences as Preferences);
      setSavedPreferences(payload.preferences as Preferences);
      setNotice("تنظیمات بازار ذخیره شد.");
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "ذخیره تنظیمات انجام نشد.");
      return false;
    } finally {
      setSaving(false);
    }
  }, [preferences, headers]);

  const preferencesDirty = Boolean(preferences && savedPreferences && (
    JSON.stringify(preferences.symbols) !== JSON.stringify(savedPreferences.symbols) ||
    JSON.stringify(preferences.timeframes) !== JSON.stringify(savedPreferences.timeframes) ||
    preferences.direction !== savedPreferences.direction
  ));

  const reset = useCallback(() => { if (savedPreferences) setPreferences(savedPreferences); setError(""); setNotice(""); }, [savedPreferences]);
  useEffect(() => { onRegisterSave?.(save, reset, preferencesDirty, preferencesValid); }, [onRegisterSave, save, reset, preferencesDirty, preferencesValid]);

  return (
    <div className="mt-3 rounded-xl border border-white/[0.08] bg-[#0a141e] p-3">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-bold text-white">تنظیمات اسکن</p>
          <p className="mt-1 text-xs text-slate-400">انتخاب نمادها، بازه تحلیل و جهت‌های مجاز</p>
        </div>
        <span className="rounded-full border border-emerald-500/20 bg-emerald-500/[0.06] px-2 py-1 text-[11px] font-bold text-emerald-300">نوبیتکس فعال</span>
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
          <div className="mb-4 rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/[0.045] p-3">
            <p className="mb-2 text-sm font-bold text-white">تایم‌فریم تحلیل</p>
            <div className="grid grid-cols-3 gap-2 sm:flex sm:flex-wrap">
              {TIMEFRAMES.map((tf) => {
                const checked = preferences.timeframes.includes(tf.value);
                return <button key={tf.value} type="button" onClick={() => toggleTimeframe(tf.value)}
                  className={`min-h-10 rounded-lg border px-2 py-2 text-xs font-semibold ${checked ? "border-[#d6ad60]/35 bg-[#d6ad60]/[0.08] text-[#e2c17e]" : "border-white/[0.07] text-slate-400"}`}
                  aria-pressed={checked}>{tf.label}</button>;
              })}
            </div>
            <p className={`mt-2 text-[11px] ${workloadExceeded ? "text-amber-300" : "text-slate-500"}`}>
              بار هر اسکن: <b className="font-mono" dir="ltr">{scanWorkload} / 40</b> بررسی؛ سقف برای کنترل فشار سرور اعمال شده است.
            </p>
          </div>
          <div className="mb-3">
            <div className="mb-2 flex items-center justify-between">
              <p className="text-xs font-bold text-slate-200">نمادهای منتخب</p>
              <span className="font-mono text-xs text-slate-400" dir="ltr">{preferences.symbols.length} / {maxSelectableSymbols}</span>
            </div>
            {markets.length ? (
              <>
                <p className="mb-2 text-[10px] font-semibold text-slate-400">نمادهای اصلی تریدمون · بازارهای فهرست‌شده و قابل تحلیل</p>
                <div className="mb-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
                  {CORE_SYMBOLS.map((symbol) => {
                    const active = requiredSymbols.includes(symbol);
                    return (
                      <div key={symbol} className={`flex min-w-0 items-center justify-between gap-2 rounded-lg border px-2 py-2 font-mono text-xs ${active ? "border-[#d6ad60]/35 bg-[#d6ad60]/[0.08] text-white" : "border-amber-500/20 bg-amber-500/[0.04] text-amber-200"}`} dir="ltr">
                        <span>{symbol}</span>{active ? <Check className="h-3.5 w-3.5 shrink-0 text-[#e2c17e]" /> : <span className="text-[9px]">تأییدنشده</span>}
                      </div>
                    );
                  })}
                </div>
                {unavailableRequiredSymbols.length > 0 && (
                  <p className="mb-3 rounded-lg border border-amber-500/15 bg-amber-500/[0.04] px-3 py-2 text-[10px] leading-5 text-amber-200">
                    فعلاً {unavailableRequiredSymbols.join("، ")} در فهرست بازارهای تعهدی قابل تأیید نیستند؛ فعلاً از اسکن کنار گذاشته شده‌اند و سایر نمادهای فهرست‌شده بررسی می‌شوند.
                  </p>
                )}
                <div className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                    <p className="text-[11px] font-bold text-slate-200">افزودن نماد دلخواه</p>
                    <span className="font-mono text-[10px] text-slate-400" dir="ltr">{customSymbolCount} / {MAX_CUSTOM_SYMBOLS}</span>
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
                        const customLimitReached = !checked && (customSymbolCount >= MAX_CUSTOM_SYMBOLS || preferences.symbols.length >= maxSelectableSymbols);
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
            <p className="mt-2 text-[11px] leading-5 text-slate-500">نمادهای اصلی قابل حذف نیستند؛ سایر نمادهای پشتیبانی‌شده را می‌توانید جست‌وجو و اضافه کنید.</p>
            <p className="mt-1 text-[10px] leading-5 text-slate-500"></p>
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
          <div className="mb-3 rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="min-w-0">
                <p className="text-xs font-bold text-white">پایش خودکار فرصت‌ها</p>
                <p className="mt-1 text-[11px] leading-5 text-slate-400">هر 10 دقیقه بازار را بررسی می‌کند؛ فقط فرصت را پیدا می‌کند و هیچ موقعیتی ثبت نمی‌کند.</p>
              </div>
              <button type="button" onClick={() => void toggleBackgroundScan()} disabled={(!backgroundScanWorkerEnabled && !backgroundScanEnabled) || backgroundScanSaving || loading} className={backgroundScanEnabled ? "min-h-9 rounded-lg border border-emerald-400/25 bg-emerald-400/10 px-3 text-xs font-bold text-emerald-200 disabled:opacity-50" : "min-h-9 rounded-lg border border-[#d6ad60]/25 bg-[#d6ad60]/10 px-3 text-xs font-bold text-[#e2c17e] disabled:opacity-50"}>
                {backgroundScanSaving ? "در حال ذخیره…" : backgroundScanEnabled ? "توقف پایش" : "فعال‌سازی پایش"}
              </button>
            </div>
            <p className="mt-2 text-[10px] leading-5 text-slate-500">
              {!backgroundScanWorkerEnabled ? (backgroundScanEnabled ? "Worker سرور خاموش است؛ پایش اجرا نمی‌شود. برای پاک‌کردن وضعیت فعال، «توقف پایش» را بزنید." : "سرویس پایش در این محیط خاموش است؛ با روشن‌کردن Worker، این گزینه در دسترس قرار می‌گیرد.") : backgroundScanEnabled ? "پایش فعال است؛ ثبت معامله همچنان فقط با تأیید شما انجام می‌شود." : "پایش خاموش است؛ برای بررسی فوری از دکمه «بررسی فرصت‌ها» استفاده کنید."}
              {backgroundScanLastAt ? " · آخرین بررسی: " + new Date(backgroundScanLastAt).toLocaleString("fa-IR-u-nu-latn") : ""}
              {backgroundScanLastStatus ? " · وضعیت: " + (backgroundScanLastStatus === "completed" ? "موفق" : backgroundScanLastStatus === "failed" ? "ناموفق" : backgroundScanLastStatus) : ""}
            </p>
          </div>
          <p className="mb-3 rounded-lg border border-white/[0.06] bg-[#101d2a] px-3 py-2 text-[11px] leading-5 text-slate-400">پایش خودکار فقط تحلیل است؛ «ورود خودکار» گزینه‌ای جداگانه است و برای ثبت هر موقعیت همچنان می‌توانید تأیید دستی را نگه دارید.</p>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-3">
            <p className={`text-[11px] ${preferencesDirty ? "text-amber-200" : "text-slate-400"}`}>{preferencesDirty ? "تغییرات ذخیره‌نشده؛ از دکمه ذخیره همه تنظیمات استفاده کنید." : "تنظیمات پایش ذخیره شده است."}</p>
            {saving && <Loader2 className="h-3.5 w-3.5 animate-spin text-[#d6ad60]" />}
          </div>
        </>
      ) : null}
      {error && <p role="alert" className="mt-2 text-xs text-rose-300">{error}</p>}
      {notice && <p role="status" aria-live="polite" className="mt-2 flex items-center gap-1 text-xs text-emerald-300"><ShieldCheck className="h-3.5 w-3.5" />{notice}</p>}
    </div>
  );
}
