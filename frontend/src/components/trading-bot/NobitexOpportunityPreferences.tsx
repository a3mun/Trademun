"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Check, Loader2, ShieldCheck } from "lucide-react";
import { Input } from "@/components/ui/input";
import { getToken } from "@/lib/auth";

type Market = { symbol: string; ticker: string };
const DEFAULT_SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT", "XAUTUSDT"] as const;
const MAX_SYMBOLS = 10;
const MAX_TIMEFRAMES = 3;
const MAX_ANALYSIS_ATTEMPTS = MAX_SYMBOLS * MAX_TIMEFRAMES;

type Preferences = {
  mode: "paper";
  symbols: string[];
  timeframes: string[];
  direction: "long" | "short" | "both";
  strategy: "swing";
  analysis_risk_profile: "aggressive" | "conservative";
  execution_authorized: false;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const TIMEFRAMES = [
    { value: "۵ دقیقه", label: "5m" },
  { value: "۱۵ دقیقه", label: "15m" },
  { value: "۳۰ دقیقه", label: "30m" },
  { value: "۱ ساعت", label: "1h" },
  ];

type Props = {
  sessionId: number | null;
  onRegisterSave?: (save: () => Promise<boolean>, reset: () => void, dirty: boolean, valid: boolean) => void;
};

export function NobitexOpportunityPreferences({ sessionId, onRegisterSave }: Props) {
  const [markets, setMarkets] = useState<Market[]>([]);
  const [defaultSymbols, setDefaultSymbols] = useState<string[]>([...DEFAULT_SYMBOLS]);
  const [preferences, setPreferences] = useState<Preferences | null>(null);
  const [savedPreferences, setSavedPreferences] = useState<Preferences | null>(null);
  const [marketSearch, setMarketSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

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
      // Never carry a previous session's preferences into a newly selected
      // session, including when the new session's market lookup fails.
      setPreferences(null);
      setSavedPreferences(null);
      setMarkets([]);
      setMarketSearch("");
      if (!sessionId) {
        setLoading(false);
        setPreferences(null);
        setSavedPreferences(null);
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
        if (!response.ok) throw new Error(payload.detail || "دریافت فهرست بازارهای تعهدی ناموفق بود.");
        if (!cancelled) {
          const loadedPreferences = payload.preferences as Preferences;
          setMarkets(Array.isArray(payload.available_markets) ? payload.available_markets : []);
          setDefaultSymbols(Array.isArray(payload.default_symbols) ? payload.default_symbols : [...DEFAULT_SYMBOLS]);
          setPreferences(loadedPreferences);
          setSavedPreferences(loadedPreferences);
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

  const availableSymbols = useMemo(() => new Set(markets.map((market) => market.symbol.toUpperCase())), [markets]);
  const selectedTimeframeCount = preferences?.timeframes.length || 0;
  const scanWorkload = (preferences?.symbols.length || 0) * selectedTimeframeCount;
  const maxSelectableSymbols = Math.min(MAX_SYMBOLS, Math.floor(MAX_ANALYSIS_ATTEMPTS / Math.max(1, selectedTimeframeCount)));
  const timeframeLimitReached = selectedTimeframeCount >= MAX_TIMEFRAMES;
  const workloadExceeded = scanWorkload > MAX_ANALYSIS_ATTEMPTS;
  const unavailableDefaultSymbols = defaultSymbols.filter((symbol) => !availableSymbols.has(symbol));
  const preferencesValid = Boolean(preferences
    && preferences.symbols.length >= 1
    && preferences.symbols.length <= maxSelectableSymbols
    && preferences.timeframes.length >= 1
    && preferences.timeframes.length <= MAX_TIMEFRAMES
    && !workloadExceeded
    && markets.length > 0
    && preferences.symbols.every((symbol) => availableSymbols.has(symbol)));

  const toggleSymbol = (symbol: string) => {
    setPreferences((current) => {
      if (!current) return current;
      const selected = current.symbols.includes(symbol)
        ? current.symbols.filter((item) => item !== symbol)
        : [...current.symbols, symbol];
      if (selected.length < 1 || selected.length > MAX_SYMBOLS
        || selected.length > Math.floor(MAX_ANALYSIS_ATTEMPTS / Math.max(1, current.timeframes.length))) return current;
      return { ...current, symbols: selected };
    });
  };

  const toggleTimeframe = (timeframe: string) => {
    setPreferences((current) => {
      if (!current) return current;
      const selected = current.timeframes.includes(timeframe)
        ? current.timeframes.filter((item) => item !== timeframe)
        : [...current.timeframes, timeframe];
      if (selected.length < 1 || selected.length > MAX_TIMEFRAMES) return current;
      return { ...current, timeframes: selected };
    });
  };

  const save = useCallback(async (): Promise<boolean> => {
    if (!preferences || !headers.get("Authorization")) return false;
    if (!preferencesValid) {
      setError("نمادها یا بازه‌های زمانی انتخاب‌شده با بازارهای فعال نوبیتکس سازگار نیستند؛ انتخاب‌ها را اصلاح کنید.");
      return false;
    }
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
          analysis_risk_profile: preferences.analysis_risk_profile,
        }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "ذخیره تنظیمات انجام نشد.");
      setPreferences(payload.preferences as Preferences);
      setSavedPreferences(payload.preferences as Preferences);
      setNotice("تنظیمات موتور تحلیل و نمادها ذخیره شد.");
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "ذخیره تنظیمات انجام نشد.");
      return false;
    } finally {
      setSaving(false);
    }
  }, [preferences, preferencesValid, headers]);

  const preferencesDirty = Boolean(preferences && savedPreferences && (
    JSON.stringify(preferences.symbols) !== JSON.stringify(savedPreferences.symbols)
    || JSON.stringify(preferences.timeframes) !== JSON.stringify(savedPreferences.timeframes)
    || preferences.direction !== savedPreferences.direction
    || preferences.analysis_risk_profile !== savedPreferences.analysis_risk_profile
  ));
  const reset = useCallback(() => {
    if (savedPreferences) setPreferences(savedPreferences);
    setError("");
    setNotice("");
  }, [savedPreferences]);

  useEffect(() => {
    onRegisterSave?.(save, reset, preferencesDirty, preferencesValid);
  }, [onRegisterSave, save, reset, preferencesDirty, preferencesValid]);

  const toggleDisabled = (symbol: string) => !preferences
    || (preferences.symbols.includes(symbol) && preferences.symbols.length <= 1)
    || (!preferences.symbols.includes(symbol) && preferences.symbols.length >= maxSelectableSymbols);

  return (
    <div dir="rtl" className="mt-3 rounded-xl border border-white/[0.08] bg-[#0a141e] p-3">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-bold text-white">تنظیمات موتور تحلیل تریدمون</p>
          <p className="mt-1 text-xs text-slate-400">انتخاب سبک تحلیل Swing، نمادها، بازه زمانی و جهت معامله</p>
        </div>
        <span className="rounded-full border border-emerald-500/20 bg-emerald-500/[0.06] px-2 py-1 text-[11px] font-bold text-emerald-300">نوبیتکس</span>
      </div>
      {loading ? (
        <div className="flex items-center gap-2 py-4 text-[11px] text-slate-400"><Loader2 className="h-4 w-4 animate-spin" /> دریافت بازارهای تعهدی فعال نوبیتکس...</div>
      ) : preferences ? (
        <>
          <div className="mb-3 rounded-lg border border-white/[0.07] bg-white/[0.025] px-3 py-2">
            <p className="text-xs font-medium text-slate-200">
              تحلیل <b className="font-mono text-[#e2c17e]" dir="ltr">Swing {preferences.analysis_risk_profile === "aggressive" ? "Aggressive" : "Conservative"}</b> · {preferences.symbols.length} نماد · {preferences.timeframes.length} تایم‌فریم · {preferences.direction === "both" ? "خرید و فروش" : preferences.direction === "long" ? "فقط خرید" : "فقط فروش"}
            </p>
          </div>

          <section className="mb-4 rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/[0.045] p-3">
            <p className="mb-2 text-sm font-bold text-white">سبک تحلیل Swing</p>
            <div className="grid grid-cols-2 gap-2">
              {([{ value: "aggressive", label: "سوئینگ جسورانه", description: "فرصت‌های بیشتر با حساسیت پذیرش بالاتر" }, { value: "conservative", label: "سوئینگ محتاطانه", description: "فیلتر سخت‌گیرانه‌تر و انتخاب محدودتر" }] as const).map((item) => {
                const selected = preferences.analysis_risk_profile === item.value;
                return <button key={item.value} type="button" aria-pressed={selected} onClick={() => setPreferences((current) => current ? { ...current, analysis_risk_profile: item.value } : current)} className={`min-h-16 rounded-lg border p-3 text-right transition-colors ${selected ? "border-[#d6ad60]/50 bg-[#d6ad60]/15 text-[#f1d69b] shadow-[inset_0_0_0_1px_rgba(214,173,96,.12)]" : "border-white/[0.08] bg-[#101d2a] text-slate-300 hover:border-white/20"}`}>
                  <span className="block text-xs font-bold">{item.label}</span>
                  <span className="mt-1 block text-[10px] leading-4 text-slate-400">{item.description}</span>
                </button>;
              })}
            </div>
            <p className="mt-2 text-[10px] leading-5 text-slate-400">این انتخاب موتور تولید و فیلتر سیگنال را تغییر می‌دهد؛ تنظیمات ریسک معامله همچنان جداگانه حجم و مارجین ورود دمو را کنترل می‌کند.</p>
          </section>

          <section className="mb-4 rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
            <p className="mb-2 text-sm font-bold text-white">تایم‌فریم تحلیل</p>
            <div className="grid grid-cols-3 gap-2 sm:flex sm:flex-wrap">
              {TIMEFRAMES.map((tf) => {
                const checked = preferences.timeframes.includes(tf.value);
                const disabled = (checked && preferences.timeframes.length <= 1) || (!checked && timeframeLimitReached);
                return (
                  <button key={tf.value} type="button" onClick={() => toggleTimeframe(tf.value)} disabled={disabled}
                    className={`min-h-11 rounded-lg border px-2 py-2 text-xs font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-35 ${checked ? "border-[#d6ad60]/35 bg-[#d6ad60]/[0.08] text-[#e2c17e]" : "border-white/[0.07] text-slate-400"}`}
                    aria-pressed={checked}>{tf.label}</button>
                );
              })}
            </div>
            <p className="mt-2 text-[11px] text-slate-500">حداقل 1 و حداکثر 3 تایم‌فریم؛ 1 دقیقه و روزانه موقتاً غیرفعال‌اند. پیش‌فرض: 15 دقیقه و 1 ساعت.</p>
          </section>

          <section className="mb-3">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm font-bold text-white">نمادهای منتخب</p>
              <span className="font-mono text-xs text-slate-400" dir="ltr">{preferences.symbols.length} / {maxSelectableSymbols}</span>
            </div>
            <p className="mb-2 text-[10px] leading-5 text-slate-400">حداقل 1 و حداکثر 10 نماد. هفت نماد منتخب تریدمون، از جمله تترگلد (XAUTUSDT)، به‌صورت پیش‌فرض انتخاب شده‌اند؛ انتخاب هر نماد به فعال‌بودن بازار تعهدی آن در نوبیتکس بستگی دارد.</p>
            <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
              {defaultSymbols.map((symbol) => {
                const available = availableSymbols.has(symbol);
                const checked = preferences.symbols.includes(symbol);
                return (
                  <button key={symbol} type="button" onClick={() => toggleSymbol(symbol)} disabled={(!available && !checked) || toggleDisabled(symbol)}
                    aria-pressed={checked}
                    className={`flex min-h-11 min-w-0 items-center justify-between gap-2 rounded-lg border px-2 py-2 font-mono text-xs transition disabled:cursor-not-allowed disabled:opacity-35 ${checked ? "border-[#d6ad60]/35 bg-[#d6ad60]/[0.08] text-white" : "border-white/[0.07] text-slate-400"}`} dir="ltr">
                    <span>{symbol}</span>
                    {checked ? <Check className="h-3.5 w-3.5 shrink-0 text-[#e2c17e]" /> : <span className="text-[9px] text-slate-500">{available ? "افزودن" : "غیرفعال"}</span>}
                  </button>
                );
              })}
            </div>
            {unavailableDefaultSymbols.length > 0 && (
              <p className="mb-3 rounded-lg border border-amber-500/15 bg-amber-500/[0.04] px-3 py-2 text-[10px] leading-5 text-amber-200">
                این نمادهای پیش‌فرض فعلاً در بازار تعهدی فعال نوبیتکس نیستند و قابل انتخاب نیستند: {unavailableDefaultSymbols.join("، ")}.
              </p>
            )}
            <div className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <p className="text-[11px] font-bold text-slate-200">افزودن نماد دیگر از بازارهای نوبیتکس</p>
                <span className="font-mono text-[10px] text-slate-400" dir="ltr">{preferences.symbols.length} / {maxSelectableSymbols}</span>
              </div>
              <Input value={marketSearch} onChange={(event) => setMarketSearch(event.target.value)} placeholder="جست‌وجوی نماد؛ مثل XAUTUSDT یا ADAUSDT" aria-label="جست‌وجوی نمادهای قابل افزودن" dir="ltr" className="h-10 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white placeholder:text-slate-600" />
              {!marketSearch.trim() && <p className="mt-2 text-[10px] text-slate-500">برای کوتاه ماندن این بخش، نمادهای دیگر پس از جست‌وجو نمایش داده می‌شوند.</p>}
              <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
                {markets
                  .filter((item) => !defaultSymbols.includes(item.symbol) && item.symbol !== "PAXGUSDT" && item.symbol !== "TONUSDT")
                  .filter((item) => {
                    const query = marketSearch.trim().toUpperCase();
                    return query && (item.symbol.includes(query) || item.ticker.toUpperCase().includes(query));
                  })
                  .sort((a, b) => Number(preferences.symbols.includes(b.symbol)) - Number(preferences.symbols.includes(a.symbol)) || a.symbol.localeCompare(b.symbol))
                  .slice(0, 12)
                  .map((market) => {
                    const checked = preferences.symbols.includes(market.symbol);
                    const disabled = (checked && preferences.symbols.length <= 1) || (!checked && preferences.symbols.length >= maxSelectableSymbols);
                    return (
                      <button key={market.symbol} type="button" onClick={() => toggleSymbol(market.symbol)} disabled={disabled}
                        className={`flex min-h-11 min-w-0 items-center justify-between gap-2 rounded-lg border px-2 py-2 text-left font-mono text-xs transition disabled:cursor-not-allowed ${checked ? "border-[#d6ad60]/35 bg-[#d6ad60]/[0.08] text-white" : "border-white/[0.07] bg-white/[0.02] text-slate-400"} ${disabled ? "opacity-40" : ""}`}
                        aria-pressed={checked} dir="ltr">
                        <span>{market.symbol}</span>
                        {checked && <Check className="h-3.5 w-3.5 shrink-0 text-[#e2c17e]" />}
                      </button>
                    );
                  })}
              </div>
              {marketSearch.trim() && !markets.some((item) => !defaultSymbols.includes(item.symbol) && item.symbol !== "PAXGUSDT" && item.symbol !== "TONUSDT" && (item.symbol.includes(marketSearch.trim().toUpperCase()) || item.ticker.toUpperCase().includes(marketSearch.trim().toUpperCase()))) && (
                <p className="mt-2 text-[10px] text-slate-500">نمادی با این عبارت در بازارهای تعهدی قابل بررسی پیدا نشد.</p>
              )}
            </div>
          </section>

          <section className="mb-3">
            <p className="mb-2 text-xs font-bold text-slate-200">جهت مجاز فرصت‌ها</p>
            <div className="grid grid-cols-3 gap-2">
              {([{ value: "both", label: "خرید و فروش" }, { value: "long", label: "فقط خرید" }, { value: "short", label: "فقط فروش" }] as const).map((item) => (
                <button key={item.value} type="button" onClick={() => setPreferences((current) => current ? { ...current, direction: item.value } : current)}
                  className={`min-h-11 rounded-lg border px-2 py-2 text-xs ${preferences.direction === item.value ? "border-[#d6ad60]/35 bg-[#d6ad60]/[0.08] text-[#e2c17e]" : "border-white/[0.07] text-slate-400"}`}
                  aria-pressed={preferences.direction === item.value}>{item.label}</button>
              ))}
            </div>
          </section>

          <p className="mb-3 rounded-lg border border-white/[0.06] bg-[#101d2a] px-3 py-2 text-[11px] leading-5 text-slate-400">
            برای کنترل فشار سرور، حداکثر 30 بررسی در هر چرخه انجام می‌شود (10 نماد × 3 تایم‌فریم). تحلیل فقط با درخواست «بررسی فرصت‌ها» اجرا می‌شود.
          </p>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-3">
            <p className={`text-[11px] ${preferencesDirty ? "text-amber-200" : "text-slate-400"}`}>{preferencesDirty ? "تغییرات ذخیره‌نشده؛ از دکمه ذخیره همه تنظیمات استفاده کنید." : "تنظیمات تحلیل ذخیره شده است."}</p>
            {saving && <Loader2 className="h-3.5 w-3.5 animate-spin text-[#d6ad60]" />}
          </div>
        </>
      ) : null}
      {error && <p role="alert" className="mt-2 rounded-lg border border-rose-400/25 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">{error}</p>}
      {notice && <p role="status" aria-live="polite" className="mt-2 flex items-center gap-1.5 rounded-lg border border-emerald-400/25 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200"><ShieldCheck className="h-3.5 w-3.5 shrink-0" />{notice}</p>}
    </div>
  );
}
