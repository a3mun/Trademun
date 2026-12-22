
"use client";

import { useEffect, useRef, useState } from "react";
import { Search, Loader2, Star, X } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useAppStore } from "@/store/useAppStore";
import type { SymbolItem, Source } from "@/lib/types";
import { CryptoIcon } from "@/components/ui/crypto-icon";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

const POPULAR_CRYPTO: SymbolItem[] = [
  { ticker: "BTC-USD", name: "بیت‌کوین / تتر", source: "nobitex" },
  { ticker: "USDT-IRT", name: "تتر (تومان)", source: "nobitex" },
  { ticker: "BTC-IRT", name: "بیت‌کوین / تومان", source: "nobitex" },
  { ticker: "XAUT-USD", name: "تتر گلد", source: "nobitex" },
  { ticker: "PAXG-USD", name: "پکس گلد", source: "nobitex" },
  { ticker: "SOL-USD", name: "سولانا", source: "nobitex" },
  { ticker: "XRP-USD", name: "ریپل", source: "nobitex" },
  { ticker: "DOGE-USD", name: "دوج‌کوین", source: "nobitex" },
  { ticker: "ETH-USD", name: "اتریوم", source: "nobitex" },
  { ticker: "BNB-USD", name: "بایننس", source: "nobitex" },
];

const POPULAR_FOREX: SymbolItem[] = [
  { ticker: "BTC-USD", name: "بیت‌کوین / تتر", source: "forex", type: "کریپتو" },
  { ticker: "BTCUSD-USD", name: "بیت‌کوین / دلار", source: "forex", type: "کریپتو" },
  { ticker: "XAU-USD", name: "انس طلا", source: "forex", type: "کالا" },
  { ticker: "XAG-USD", name: "انس نقره", source: "forex", type: "کالا" },
  { ticker: "UKOIL-USD", name: "نفت برنت", source: "forex", type: "کالا" },
  { ticker: "DXY-USD", name: "شاخص دلار", source: "forex", type: "شاخص" },
  { ticker: "US500-USD", name: "S&P 500", source: "forex", type: "شاخص" },
  { ticker: "US30-USD", name: "داوجونز", source: "forex", type: "شاخص" },
  { ticker: "USTEC-USD", name: "نزدک ۱۰۰", source: "forex", type: "شاخص" },
  { ticker: "EUR-USD", name: "یورو/دلار", source: "forex", type: "فارکس" },
];

const POPULAR_IRAN_STOCKS: SymbolItem[] = [
  { ticker: "فولاد", name: "فولاد", source: "tsetmc" },
  { ticker: "فارس", name: "فارس", source: "tsetmc" },
  { ticker: "وتجارت", name: "وتجارت", source: "tsetmc" },
  { ticker: "خساپا", name: "خساپا", source: "tsetmc" },
  { ticker: "خودرو", name: "خودرو", source: "tsetmc" },
  { ticker: "طلا", name: "طلا", source: "tsetmc" },
  { ticker: "نقرابی", name: "نقرابی", source: "tsetmc" },
  { ticker: "عیار", name: "عیار", source: "tsetmc" },
  { ticker: "توان", name: "صندوق اهرمی توان", source: "tsetmc" },
  { ticker: "کیان", name: "صندوق سهامی کیان", source: "tsetmc" },
];

const FOREX_SET = new Set([
  "BTC-USD",
  "BTCUSD-USD",
  "XAU-USD",
  "XAG-USD",
  "UKOIL-USD",
  "DXY-USD",
  "US500-USD",
  "US30-USD",
  "USTEC-USD",
  "EUR-USD",
  "DE30-USD",
]);

function isTickerForex(ticker: string): boolean {
  return FOREX_SET.has(ticker);
}

// نماد متنی ارز دیجیتال، بدون لوگو
function getCryptoSymbol(ticker: string): string {
  const base = ticker.split("-")[0]?.toUpperCase() || ticker.toUpperCase();

  const aliases: Record<string, string> = {
    USDT: "USDT",
    BTC: "BTC",
    BTCUSD: "BTC/USD",
    XAUT: "XAU",
    PAXG: "PAXG",
    SOL: "SOL",
    XRP: "XRP",
    DOGE: "DOGE",
    ETH: "ETH",
    BNB: "BNB",
  };

  return aliases[base] || base.slice(0, 5);
}

// جایگاه ثابت نماد برای یکسان‌ماندن ارتفاع کارت‌ها
function SymbolMark({
  ticker,
  variant = "crypto",
}: {
  ticker: string;
  variant?: "crypto" | "stock";
}) {
  const label =
    variant === "stock"
      ? ticker.slice(0, 3)
      : ticker === "BTC-IRT"
        ? "BTC-IRT"
        : getCryptoSymbol(ticker);

  return (
    <div
      className={`flex h-6 min-w-8 max-w-12 shrink-0 items-center justify-center rounded-md border px-1 text-[9px] font-bold leading-none ${
        variant === "stock"
          ? "border-white/10 bg-white/5 text-gray-300"
          : "border-[#d6ad60]/15 bg-[#d6ad60]/10 text-[#d6ad60]"
      }`}
    >
      <span className="truncate">{label}</span>
    </div>
  );
}

function getCanonicalSymbolName(item: SymbolItem): string {
  if (item.ticker === "BTC-IRT") return "بیت‌کوین / تومان";
  if (item.ticker === "BTC-USD") return "بیت‌کوین / تتر";
  if (item.ticker === "BTCUSD-USD") return "بیت‌کوین / دلار";
  return item.name;
}

function normalize(text: string): string {
  return text
    .trim()
    .replace(/\u200c/g, "")
    .replace(/\s+/g, "")
    .replace(/ي/g, "ی")
    .replace(/ك/g, "ک")
    .toLowerCase();
}

type TabType = "crypto" | "forex" | "iran_stocks";

export function SymbolSelector() {
  const {
    ticker,
    source,
    watchlist,
    addToWatchlist,
    removeFromWatchlist,
    forceSelectSymbol,
  } = useAppStore();

  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SymbolItem[]>([]);
  const [searching, setSearching] = useState(false);
  const [showDropdown, setShowDropdown] = useState(false);
  const [allOpen, setAllOpen] = useState(false);
  const [allItems, setAllItems] = useState<SymbolItem[]>([]);
  const [allQuery, setAllQuery] = useState("");
  const [allLoading, setAllLoading] = useState(false);
  const [allLoaded, setAllLoaded] = useState(false);
  const [allError, setAllError] = useState(false);

  const hasSearchQuery = query.trim().length >= 2;
  const visibleResults = hasSearchQuery ? results : [];

  const activeTab: TabType =
    source === "forex"
      ? "forex"
      : source === "tsetmc"
        ? "iran_stocks"
        : "crypto";

  const dropdownRef = useRef<HTMLDivElement>(null);
  const allSymbolsRequestRef = useRef(0);

  const currentList =
    activeTab === "crypto"
      ? POPULAR_CRYPTO
      : activeTab === "forex"
        ? POPULAR_FOREX
        : POPULAR_IRAN_STOCKS;

  const activeTabLabel =
    activeTab === "crypto" ? "ارز دیجیتال" : activeTab === "forex" ? "بازار جهانی" : "بورس تهران";

  const openAllSymbols = async () => {
    setAllOpen(true);
    setAllQuery("");
    if (allLoaded || allLoading) return;
    const requestId = ++allSymbolsRequestRef.current;
    const requestedTab = activeTab;
    setAllLoading(true);
    setAllError(false);
    try {
      const response =
        requestedTab === "crypto"
          ? await api.get("/symbols", { params: { source: "nobitex" } })
          : requestedTab === "forex"
            ? await api.get("/symbols/forex")
            : await api.get("/symbols/iran-stocks");
      if (requestId !== allSymbolsRequestRef.current) return;
      const items = Array.isArray(response.data?.items) ? response.data.items : [];
      const unique = new Map<string, SymbolItem>();
      for (const item of items as SymbolItem[]) {
        unique.set(`${item.source}:${item.ticker}`, item);
      }
      setAllItems(Array.from(unique.values()));
      setAllLoaded(true);
    } catch {
      if (requestId === allSymbolsRequestRef.current) setAllError(true);
    } finally {
      if (requestId === allSymbolsRequestRef.current) setAllLoading(false);
    }
  };

  const filteredAllItems = allItems.filter((item) => {
    const q = normalize(allQuery);
    return !q || normalize(item.name).includes(q) || normalize(item.ticker).includes(q);
  });

  const [settledSearchQuery, setSettledSearchQuery] = useState<string | null>(null);
  const searching = query.trim().length >= 2 && settledSearchQuery !== query;

  // جستجوی زنده
  useEffect(() => {
    if (query.trim().length < 2) return;

    let cancelled = false;

    const timer = setTimeout(() => {
      api
        .get("/symbols/search", {
          params: { q: query.trim(), limit: 15 },
        })
        .then((res) => {
          if (cancelled) return;
          const q = normalize(query);

          const filtered = (res.data.items || []).filter(
            (item: SymbolItem) =>
              normalize(item.name).includes(q) ||
              normalize(item.ticker).includes(q)
          );

          setResults(filtered);
          setShowDropdown(true);
        })
        .catch(() => {
          if (!cancelled) setResults([]);
        })
        .finally(() => {
          if (!cancelled) setSettledSearchQuery(query);
        });
    }, 300);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query]);

  useEffect(() => {
    const handleClick = (e: MouseEvent) => {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(e.target as Node)
      ) {
        setShowDropdown(false);
      }
    };

    document.addEventListener("mousedown", handleClick);

    return () => document.removeEventListener("mousedown", handleClick);
  }, []);

  const handleSelect = (item: SymbolItem) => {
    const itemName = getCanonicalSymbolName(item);
    const isIranianStock = !item.ticker[0]?.match(/[A-Za-z]/);
    const finalSource = (isIranianStock ? "tsetmc" : item.source) as Source;

    if (
      !allOpen && (item.source === "nobitex" ||
      item.source === "bitpin" ||
      item.source === "wallex" ||
      item.source === "tabdeal")
    ) {
      const currentSource = useAppStore.getState().source;

      if (currentSource !== "forex" && currentSource !== "tsetmc") {
        forceSelectSymbol(item.ticker, itemName, currentSource);
        setQuery("");
        setResults([]);
        setShowDropdown(false);
        setAllOpen(false);
        return;
      }
    }

    forceSelectSymbol(item.ticker, itemName, finalSource);
    setQuery("");
    setResults([]);
    setShowDropdown(false);
    setAllOpen(false);
  };

  const handleTabChange = (tab: TabType) => {
    allSymbolsRequestRef.current += 1;
    setAllLoading(false);
    setAllLoaded(false);
    setAllItems([]);
    setAllQuery("");
    if (tab === "forex") {
      forceSelectSymbol("BTC-USD", "بیت‌کوین / تتر", "forex");
    } else if (tab === "crypto") {
      forceSelectSymbol("BTC-USD", "بیت‌کوین / تتر", "nobitex");
    } else if (tab === "iran_stocks" && POPULAR_IRAN_STOCKS.length > 0) {
      const s = POPULAR_IRAN_STOCKS[0];
      forceSelectSymbol(s.ticker, s.name, "tsetmc");
    }
  };

  const handleManualSubmit = () => {
    if (!query.trim()) return;

    const rawTicker = query.trim().toUpperCase();
    const tk = rawTicker === "BTCUSD" ? "BTCUSD-USD" : rawTicker;
    const isIranianStock = !tk[0]?.match(/[A-Za-z]/);

    const finalSource: Source = isIranianStock
      ? "tsetmc"
      : isTickerForex(tk)
        ? "forex"
        : (source as Source);

    forceSelectSymbol(tk, tk, finalSource);

    setQuery("");
    setResults([]);
    setShowDropdown(false);
  };

  // نمایش نماد مناسب در نتایج جستجو
  const renderSearchMark = (item: SymbolItem) => {
    if (item.source === "forex") {
      return <CryptoIcon ticker={item.ticker} size="sm" />;
    }

    if (item.source === "tsetmc") {
      return <SymbolMark ticker={item.ticker} variant="stock" />;
    }

    return <SymbolMark ticker={item.ticker} />;
  };

  return (
    <div className="space-y-2">
      {/* جستجو */}
      <div className="relative" ref={dropdownRef}>
        <div className="flex gap-2">
          <div className="relative flex-1">
            {hasSearchQuery && searching ? (
              <Loader2 className="absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 animate-spin text-gray-400" />
            ) : (
              <Search className="absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
            )}

            <Input
              placeholder="جستجو: BTC، BTCUSD، فولاد، XAU، EURUSD..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleManualSubmit()}
              onFocus={() => results.length > 0 && setShowDropdown(true)}
              className="h-8 border-white/5 bg-[#051118] pr-9 text-xs text-gray-200 placeholder:text-gray-500"
            />
          </div>

          <Button
            onClick={handleManualSubmit}
            size="sm"
            className="h-8 bg-[#d6ad60] px-3 text-xs text-[#07111f] hover:bg-[#d6ad60]/90"
          >
            جستجو
          </Button>
        </div>

        {hasSearchQuery && showDropdown && visibleResults.length > 0 && (
          <div className="absolute left-0 right-0 top-full z-50 mt-1 max-h-80 overflow-y-auto rounded-lg border border-white/5 bg-[#051118] shadow-lg">
            {visibleResults.map((item) => {
              const inWatchlist = watchlist.some(
                (w) => w.ticker === item.ticker
              );

              return (
                <div
                  key={`${item.source}-${item.ticker}`}
                  className="flex w-full items-center justify-between gap-2 border-b border-white/5 px-3 py-2 text-xs transition-colors last:border-b-0 hover:bg-white/5"
                >
                  <button
                    onClick={() => handleSelect(item)}
                    className="flex flex-1 items-center gap-2 text-right"
                  >
                    {renderSearchMark(item)}

                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <p className="truncate font-medium text-gray-200">
                          {getCanonicalSymbolName(item)}
                        </p>

                        {item.source === "forex" && (
                          <span className="text-[7px] font-medium text-gray-500">
                            Biquote
                          </span>
                        )}
                      </div>

                      <p className="num truncate text-[10px] text-gray-500">
                        {item.ticker}
                      </p>
                    </div>
                  </button>

                  <button
                    onClick={(e) => {
                      e.stopPropagation();

                      if (inWatchlist) {
                        removeFromWatchlist(item.ticker);
                      } else {
                        addToWatchlist(item.ticker, getCanonicalSymbolName(item), item.source);
                      }
                    }}
                    className={`rounded p-1 ${
                      inWatchlist
                        ? "text-[#d6ad60]"
                        : "text-gray-500 hover:text-[#d6ad60]"
                    }`}
                  >
                    <Star
                      className={`h-3.5 w-3.5 ${
                        inWatchlist ? "fill-current" : ""
                      }`}
                    />
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* بخش نمادها */}
      <div className="overflow-hidden rounded-xl border border-white/5 bg-[#051118] shadow-sm">
        {/* تب‌ها */}
        <div className="flex gap-1 border-b border-white/5 bg-white/5 p-1">
          {(
            [
              { key: "crypto", label: "ارز دیجیتال" },
              { key: "forex", label: "بازار جهانی" },
              { key: "iran_stocks", label: "بورس تهران" },
            ] as { key: TabType; label: string }[]
          ).map((tab) => (
            <button
              key={tab.key}
              onClick={() => handleTabChange(tab.key)}
              className={`relative flex-1 rounded-lg py-1 text-[12px] font-bold transition-all duration-300 ${
                activeTab === tab.key
                  ? "bg-[#d6ad60] text-[#07111f] border border-[#d6ad60]/70"
                  : "text-gray-400 hover:bg-white/5 hover:text-gray-200"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* گرید نمادها */}
        <div className="p-1.5 sm:p-2">
          <div className="grid grid-cols-5 gap-1 sm:grid-cols-10 sm:gap-1.5">
            {currentList.map((item) => {
              const isActive =
                ticker === item.ticker &&
                ((activeTab === "crypto" && source !== "forex" && source !== "tsetmc") ||
                  (activeTab === "forex" && source === "forex") ||
                  (activeTab === "iran_stocks" && source === "tsetmc"));

              return (
                <button
                  key={item.ticker}
                  onClick={() => handleSelect(item)}
                  className={`group relative flex min-h-[52px] min-w-0 flex-col items-center justify-center gap-0 overflow-hidden rounded-lg border px-0.5 py-1 text-center transition-colors duration-150 sm:min-h-[58px] sm:gap-0.5 sm:rounded-xl sm:px-1 sm:py-1 ${
                    isActive
                      ? "border-[#d6ad60]/55 bg-[#d6ad60]/10 text-[#d6ad60] ring-1 ring-[#d6ad60]/20"
                      : "border-white/5 bg-white/5 text-gray-300 hover:border-white/20 hover:bg-white/10 hover:text-gray-100"
                  }`}
                >

                  {isActive && (
                    <div className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-[#d6ad60]" />
                  )}

                  {/* ارز دیجیتال: نماد متنی، بازار جهانی: آیکون، بورس: نشان متنی */}
                  {activeTab === "crypto" ? (
                    <CryptoIcon
                      ticker={item.ticker}
                      size="sm"
                      priority
                      className={`transition-transform duration-300 ${
                        isActive ? "scale-100 sm:scale-110" : "sm:group-hover:scale-110"
                      }`}
                    />
                  ) : activeTab === "forex" ? (
                    <div className="flex h-6 items-center justify-center">
                      <CryptoIcon
                        ticker={item.ticker}
                        size="sm"
                        className={`transition-transform duration-300 ${
                          isActive ? "scale-110" : "group-hover:scale-110"
                        }`}
                      />
                    </div>
                  ) : (
                    <SymbolMark ticker={item.ticker} variant="stock" />
                  )}

                  <span
                    className={`line-clamp-2 w-full min-w-0 whitespace-normal break-words text-[8px] leading-[1.05] sm:text-[10px] sm:leading-tight ${
                      isActive ? "font-bold" : "font-medium"
                    }`}
                  >
                    {item.name.split(" / ").map((part, index) => (
                      <span key={`${item.ticker}-${index}`} className={index === 0 ? "text-[8px] sm:text-[10px]" : "text-[7px] leading-tight sm:text-[9px]"}>
                        {index > 0 ? ` / ${part}` : part}
                      </span>
                    ))}
                  </span>
                </button>
              );
            })}
          </div>
          <div className="mt-2 flex justify-end">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={openAllSymbols}
              className="h-7 gap-1 px-2 text-[11px] text-[#d6ad60] hover:bg-[#d6ad60]/10 hover:text-[#e8c783]"
            >
              مشاهده همه نمادها
              <span className="text-[10px] text-gray-500">({activeTabLabel})</span>
            </Button>
          </div>
        </div>
      </div>

      <Dialog open={allOpen} onOpenChange={setAllOpen}>
        <DialogContent showCloseButton={false} className="w-[min(94vw,560px)] max-w-[560px] gap-3 border border-white/10 bg-[#051118] text-gray-100 sm:rounded-2xl">
          <button
            type="button"
            onClick={() => setAllOpen(false)}
            aria-label="بستن پنجره نمادها"
            className="absolute left-3 top-3 z-10 flex h-8 w-8 items-center justify-center rounded-lg text-gray-400 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#d6ad60]"
          >
            <X className="h-4 w-4" />
          </button>
          <DialogHeader className="pl-10 text-right">
            <DialogTitle className="text-base font-bold text-white">همه نمادهای {activeTabLabel}</DialogTitle>
            <DialogDescription className="text-xs leading-6 text-gray-400">
              فقط نمادهایی نمایش داده می‌شوند که منبع داده آن‌ها در تریدمون پشتیبانی می‌شود.
            </DialogDescription>
          </DialogHeader>

          <div className="relative">
            <Search className="absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-500" />
            <Input
              value={allQuery}
              onChange={(event) => setAllQuery(event.target.value)}
              placeholder="جستجو در همه نمادها..."
              className="h-10 border-white/10 bg-[#030712] pr-9 text-sm text-gray-100 placeholder:text-gray-500"
              autoComplete="off"
            />
          </div>

          <div className="custom-scrollbar max-h-[58vh] min-h-[180px] overflow-y-auto rounded-lg border border-white/5 bg-[#030712]/60">
            {allLoading ? (
              <div className="flex h-40 items-center justify-center gap-2 text-sm text-gray-400">
                <Loader2 className="h-4 w-4 animate-spin" />
                در حال دریافت فهرست نمادها...
              </div>
            ) : allError ? (
              <div className="p-6 text-center text-sm text-gray-400">
                دریافت فهرست نمادها انجام نشد. دوباره پنجره را باز کنید.
              </div>
            ) : filteredAllItems.length ? (
              filteredAllItems.map((item) => (
                <button
                  key={`${item.source}-${item.ticker}`}
                  type="button"
                  onClick={() => handleSelect(item)}
                  className="flex w-full items-center gap-3 border-b border-white/5 px-3 py-2.5 text-right transition-colors last:border-b-0 hover:bg-white/5 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#d6ad60]"
                >
                  {renderSearchMark(item)}
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium text-gray-200">{getCanonicalSymbolName(item)}</span>
                    <span className="num mt-0.5 block truncate text-[11px] text-gray-500" dir="ltr">{item.ticker}</span>
                  </span>
                  <span className="shrink-0 text-[10px] text-gray-500">
                    {item.source === "forex" ? "جهانی" : item.source === "tsetmc" ? "بورس" : item.source === "nobitex" ? "کریپتو" : item.source}
                  </span>
                </button>
              ))
            ) : (
              <div className="p-6 text-center text-sm text-gray-500">نمادی با این عبارت پیدا نشد.</div>
            )}
          </div>
          <div className="text-left text-[11px] text-gray-500">
            {allLoaded ? `${filteredAllItems.length.toLocaleString("en-US")} نماد` : ""}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
