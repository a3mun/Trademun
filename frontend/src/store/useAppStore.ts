import { create } from "zustand";
import { persist } from "zustand/middleware";
import type {
  AnalyzeResponse,
  MarketType,
  RiskProfile,
  Source,
  Timeframe,
} from "@/lib/types";

import { sourceSupportsPair } from "@/lib/sources";

interface WatchlistItem {
  ticker: string;
  name: string;
  source: string;
}

interface WsSignal {
  ticker: string;
  timeframe: string;
  source: string;
  data: unknown;
  receivedAt: number;
}

export type Strategy = "scalp" | "swing" | "position";

interface TfCacheEntry {
  data: AnalyzeResponse;
  fetchedAt: number;
  key: string;
}

// 🔴 فاز ۱۶.۹ — TTL از ۱۲۰s به ۳۰۰s
// دلیل: useDataLoop برای TF بالا هر ۴۵-۶۰s آپدیت می‌کنه؛
// TTL=۱۲۰s باعث می‌شد بین دو آپدیت، getTfData=null بشه و کارت پرش کنه.
// ⚠️ فقط روی data (تحلیل) اثر داره، نه روی livePrice.
const TF_CACHE_TTL_MS = 300_000;
const MAX_TF_CACHE_ENTRIES = 96;

// BTC-USD بین بازار کریپتو و جهانی مشترک است؛ منبع انتخاب‌شده باید تعیین‌کننده باشد.
// نمادهای اختصاصی جهانی در این مجموعه هستند تا BTC در حالت نوبیتکس اشتباه route نشود.
const FOREX_TICKERS = new Set([
  "XAU-USD", "XAG-USD", "USOIL-USD", "UKOIL-USD",
  "DXY-USD", "US500-USD", "US30-USD", "USTEC-USD",
  "EUR-USD", "DE30-USD",
]);

function buildCacheKey(
  ticker: string,
  source: string,
  tf: string,
  marketType: string,
  riskProfile: string,
  strategy: string
): string {
  // Analysis results are per timeframe; the selected display timeframe must
  // never change the cache identity or invalidate other timeframe results.
  return `${ticker}|${source}|${tf}|${marketType}|${riskProfile}|${strategy}`;
}

interface AppState {
  source: Source;
  ticker: string;
  tickerName: string;
  timeframe: Timeframe;
  marketType: MarketType;
  riskProfile: RiskProfile;
  strategy: Strategy;
  watchlist: WatchlistItem[];

  wsSignal: WsSignal | null;
  setWsSignal: (sig: WsSignal | null) => void;

  tfDataCache: Record<string, TfCacheEntry>;
  setTfData: (tf: string, data: AnalyzeResponse, explicitKey?: string) => void;
  getTfData: (tf: string, maxAgeMs?: number) => AnalyzeResponse | null;
  invalidateTfCache: () => void;

  mobileSheet: "settings" | "help" | "account" | null;
  setMobileSheet: (s: "settings" | "help" | "account" | null) => void;

  setSource: (s: Source) => void;
  setTicker: (t: string, name?: string) => void;
  selectSymbol: (ticker: string, name: string, source: Source) => void;
  // 🔴 اکشن جدید: انتخاب اجباری نماد (برای تب‌ها و کلیک روی آیتم‌ها)
  forceSelectSymbol: (ticker: string, name: string, source: Source) => void;
  setTimeframe: (t: Timeframe) => void;
  setMarketType: (m: MarketType) => void;
  setRiskProfile: (r: RiskProfile) => void;
  setStrategy: (s: Strategy) => void;
  addToWatchlist: (ticker: string, name: string, source: string) => void;
  removeFromWatchlist: (ticker: string) => void;
  reset: () => void;
}

const DEFAULTS = {
  source: "nobitex" as Source,
  ticker: "BTC-USD",
  tickerName: "بیت‌کوین (USDT)",
  timeframe: "۱۵ دقیقه" as Timeframe,
  marketType: "futures" as MarketType,
  riskProfile: "aggressive" as RiskProfile,
  strategy: "swing" as Strategy,
  watchlist: [] as WatchlistItem[],
  wsSignal: null as WsSignal | null,
  tfDataCache: {} as Record<string, TfCacheEntry>,
  mobileSheet: null as "settings" | "help" | "account" | null,
};

function isTsetmcTicker(ticker: string): boolean {
  return Boolean(ticker) && ticker.charCodeAt(0) > 127;
}

function isForexTicker(ticker: string): boolean {
  return FOREX_TICKERS.has(ticker);
}

export const useAppStore = create<AppState>()(
  persist(
    (set, get) => ({
      ...DEFAULTS,

      // ─── cache ───
      setTfData: (tf, data, explicitKey) => {
        const state = get();
        const currentKey = buildCacheKey(
          state.ticker,
          state.source,
          tf,
          state.marketType,
          state.riskProfile,
          state.strategy
        );
        if (explicitKey !== undefined && explicitKey !== currentKey) return;
        const key = explicitKey ?? currentKey;
        const fetchedAt = Date.now();
        set((prev) => {
          const entries = {
            ...prev.tfDataCache,
            [key]: { data, fetchedAt, key },
          };
          const retained = Object.entries(entries)
            .filter(([, entry]) => fetchedAt - entry.fetchedAt <= TF_CACHE_TTL_MS)
            .sort(([, left], [, right]) => right.fetchedAt - left.fetchedAt)
            .slice(0, MAX_TF_CACHE_ENTRIES);
          return { tfDataCache: Object.fromEntries(retained) };
        });
      },
      getTfData: (tf, maxAgeMs = TF_CACHE_TTL_MS) => {
        const state = get();
        const expectedKey = buildCacheKey(
          state.ticker,
          state.source,
          tf,
          state.marketType,
          state.riskProfile,
          state.strategy,
          state.timeframe
        );
        const entry = state.tfDataCache[expectedKey];
        if (!entry || entry.key !== expectedKey) return null;
        if (Date.now() - entry.fetchedAt > Math.min(maxAgeMs, TF_CACHE_TTL_MS)) return null;
        return entry.data;
      },
      invalidateTfCache: () => set({ tfDataCache: {} }),

      // ─── Source ───
      setSource: (source) => {
        const state = get();
        const currentSource = state.source as string;
        const newSource = source as string;
        if (currentSource === newSource) return;

        // Crypto ↔ Global changes the data source, not the user's analysis settings.
        if (newSource === "forex" || currentSource === "forex") {
          set({
            source,
            ticker: "BTC-USD",
            tickerName: "بیت‌کوین (USDT)",
            marketType: "futures" as MarketType,
            wsSignal: null,
          });
          return;
        }

        set({ source, wsSignal: null });
      },

      // ─── انتخاب نماد با منطق هوشمند (keepCurrentSource) ───
      // این برای جستجوی دستی و ورود ticker خالیه
      setTicker: (ticker, tickerName) => {
        const finalName = tickerName || ticker;

        if (isTsetmcTicker(ticker)) {
          set({
            ticker,
            tickerName: finalName,
            source: "tsetmc" as Source,
            marketType: "spot" as MarketType,
            timeframe: "روزانه" as Timeframe,
            strategy: "swing" as Strategy,
            wsSignal: null,
          });
        } else if (isForexTicker(ticker)) {
          set({
            ticker,
            tickerName: finalName,
            source: "forex" as Source,
            marketType: "futures" as MarketType,
            wsSignal: null,
          });
        } else {
          set({ ticker, tickerName: finalName, wsSignal: null });
        }
      },

      selectSymbol: (ticker, tickerName, source) => {
        if (isTsetmcTicker(ticker)) {
          set({
            ticker,
            tickerName,
            source: "tsetmc" as Source,
            marketType: "spot" as MarketType,
            timeframe: "روزانه" as Timeframe,
            strategy: "swing" as Strategy,
            wsSignal: null,
          });
        } else if (isForexTicker(ticker) || source === "forex") {
          set({
            ticker,
            tickerName: tickerName || ticker,
            source: "forex" as Source,
            marketType: "futures" as MarketType,
            wsSignal: null,
          });
        } else {
          // کریپتو: اگر source فعلی از این نماد پشتیبانی می‌کنه، نگهش دار
          const currentSource = get().source as string;
          const wasSpecialSource =
            currentSource === "tsetmc" || currentSource === "xaus";

          const keepCurrentSource = sourceSupportsPair(currentSource, ticker);
          const finalSource = keepCurrentSource ? currentSource : source;

          set({
            ticker,
            tickerName,
            source: finalSource as Source,
            wsSignal: null,
            ...(wasSpecialSource
              ? {
                  marketType: "futures" as MarketType,
                  timeframe: "۱۵ دقیقه" as Timeframe,
                  strategy: "swing" as Strategy,
                }
              : {}),
          });
        }
      },

      // 🔴 جدید: انتخاب اجباری — همیشه source صریح رو ست می‌کنه
      // برای کلیک روی آیتم‌های لیست و تغییر تب استفاده می‌شه
      // 🔴 جدید: انتخاب اجباری — همیشه source صریح رو ست می‌کنه
      // برای کلیک روی آیتم‌های لیست و تغییر تب استفاده می‌شه
      forceSelectSymbol: (ticker, tickerName, source) => {
        const currentSource = get().source as string;
        const wasTsetmc = currentSource === "tsetmc";
        const willBeForex = isForexTicker(ticker) || source === "forex";
        const willBeTsetmc = isTsetmcTicker(ticker) || source === "tsetmc";

        if (willBeTsetmc) {
          set({
            ticker,
            tickerName,
            source: "tsetmc" as Source,
            marketType: "spot" as MarketType,
            timeframe: "روزانه" as Timeframe,
            strategy: "swing" as Strategy,
            wsSignal: null,
          });
        } else if (willBeForex) {
          // Crypto ↔ Global keeps strategy, timeframe and risk profile unchanged.
          set({
            ticker,
            tickerName: tickerName || ticker,
            source: "forex" as Source,
            marketType: "futures" as MarketType,
            ...(wasTsetmc
              ? {
                  timeframe: "۱ ساعت" as Timeframe,
                  strategy: "swing" as Strategy,
                }
              : {}),
            wsSignal: null,
          });
        } else {
          // Leaving Tehran market starts with its compatible defaults; Crypto ↔ Global
          // otherwise keeps the user's analysis settings.
          const leavingTsetmc = wasTsetmc;
          set({
            ticker,
            tickerName,
            source,
            marketType: "futures" as MarketType,
            ...(leavingTsetmc
              ? {
                  timeframe: "۱۵ دقیقه" as Timeframe,
                  strategy: "swing" as Strategy,
                }
              : {}),
            wsSignal: null,
          });
        }
      },
      
      // ─── تنظیمات ───
      setTimeframe: (timeframe) => {
        const updates: Partial<AppState> = { timeframe };
        const currentStrategy = get().strategy;

        if (
          currentStrategy === "scalp" &&
          !["۱ دقیقه", "۵ دقیقه"].includes(timeframe)
        )
          updates.strategy = "swing";
        if (
          currentStrategy === "position" &&
          !["۳۰ دقیقه", "۱ ساعت", "روزانه"].includes(timeframe)
        )
          updates.strategy = "swing";

        set(updates);
      },

      setMarketType: (marketType) => {
        const updates: Partial<AppState> = { marketType };
        const currentStrategy = get().strategy;
        if (marketType === "spot" && currentStrategy === "scalp")
          updates.strategy = "swing";
        set(updates);
      },

      setRiskProfile: (riskProfile) => {
        const updates: Partial<AppState> = { riskProfile };
        const currentStrategy = get().strategy;
        if (riskProfile === "conservative" && currentStrategy === "scalp")
          updates.strategy = "swing";
        set(updates);
      },

      setStrategy: (strategy) => {
        const updates: Partial<AppState> = { strategy, wsSignal: null };
        const currentTf = get().timeframe;

        if (strategy === "scalp") {
          updates.marketType = "futures";
          updates.riskProfile = "aggressive";
          if (!["۱ دقیقه", "۵ دقیقه"].includes(currentTf))
            updates.timeframe = "۵ دقیقه";
        } else if (strategy === "position") {
          if (!["۳۰ دقیقه", "۱ ساعت", "روزانه"].includes(currentTf))
            updates.timeframe = "روزانه";
        }
        set(updates);
      },

      setWsSignal: (wsSignal) => set({ wsSignal }),
      setMobileSheet: (mobileSheet) => set({ mobileSheet }),

      addToWatchlist: (ticker, name, source) => {
        const current = get().watchlist;
        if (
          current.some((w) => w.ticker === ticker) ||
          current.length >= 20
        )
          return;
        set({ watchlist: [...current, { ticker, name, source }] });
      },
      removeFromWatchlist: (ticker) =>
        set({
          watchlist: get().watchlist.filter((w) => w.ticker !== ticker),
        }),
      reset: () => set(DEFAULTS),
    }),
    {
      name: "trademun-store",
      version: 14, // مهاجرت پیش‌فرض نمادها و تنظیمات منابع
      migrate: (persistedState: unknown, version: number) => {
        const previousState =
          persistedState !== null && typeof persistedState === "object"
            ? (persistedState as Partial<AppState>)
            : {};
        const migrated = { ...DEFAULTS, ...previousState };
        if (version < 11 && migrated.source === "nobitex" && migrated.ticker === "USDT-IRT") {
          migrated.ticker = "BTC-USD";
          migrated.tickerName = "بیت‌کوین (USDT)";
        }
        if (version < 12 && migrated.source === "forex" && migrated.ticker === "BTC-USD") {
          migrated.ticker = "XAU-USD";
          migrated.tickerName = "انس طلا";
        }
        if (version < 13 && migrated.source === "wallex" && migrated.strategy === "scalp") {
          migrated.strategy = "swing";
          if (!["۱ ساعت", "روزانه"].includes(migrated.timeframe)) {
            migrated.timeframe = "۱ ساعت";
          }
        }
        if (version < 14 && migrated.source === "forex") {
          migrated.ticker = "BTC-USD";
          migrated.tickerName = "بیت‌کوین (USDT)";
        }
        return migrated;
      },
      partialize: (state) => ({
        source: state.source,
        ticker: state.ticker,
        tickerName: state.tickerName,
        timeframe: state.timeframe,
        marketType: state.marketType,
        riskProfile: state.riskProfile,
        strategy: state.strategy,
        watchlist: state.watchlist,
      }),
    }
  )
);
