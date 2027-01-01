"use client";

/**
 * SignalHistory — تاریخچه سیگنال‌ها
 * ============================================================
 * نسخه ۶.۰ · فاز ۱۰.۱۰
 * 
 * ═══ تغییرات ═══
 *   • نمایش دقیق exit_reason (TP / SL / Timeout)
 *   • هماهنگی با معیارهای جدید (نرخ برد و دقت جهت)
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Clock,
  AlertTriangle,
  TrendingUp,
  TrendingDown,
  Minus,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { signalColor, formatNumber } from "@/lib/display";
import type { SignalHistoryItem } from "@/lib/types";
import { getSignalStatus, getSignalStatusLabel } from "@/lib/thresholds";
import { CryptoIcon } from "@/components/ui/crypto-icon";

const SOURCE_MAP: Record<string, { label: string; color: string }> = {
  nobitex: { label: "نوبیتکس", color: "text-purple-400" },
  bitpin: { label: "بیت‌پین", color: "text-green-400" },
  wallex: { label: "والکس", color: "text-blue-400" },
  tabdeal: { label: "تبدیل", color: "text-orange-400" },
  tsetmc: { label: "بورس", color: "text-emerald-400" },
};

const TF_DURATION_MIN: Record<string, number> = {
  "۱ دقیقه": 1, "۵ دقیقه": 5, "۱۵ دقیقه": 15, "۳۰ دقیقه": 30, "۱ ساعت": 60, "روزانه": 1440,
};

const MAX_CANDLES_FUTURES = 5;
const MAX_CANDLES_SPOT = 10;

function getTimeoutMin(tf: string, marketType: string): number {
  const durationMin = TF_DURATION_MIN[tf] || 5;
  const nCandles = marketType === "futures" ? MAX_CANDLES_FUTURES : MAX_CANDLES_SPOT;
  return durationMin * nCandles;
}

function parseUtc(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  const hasTz = /(Z|[+-]\d{2}:?\d{2})$/.test(iso);
  const d = new Date(hasTz ? iso : `${iso}Z`);
  return Number.isFinite(d.getTime()) ? d : null;
}

function toJalali(iso: string): string {
  const d = parseUtc(iso);
  if (!d) return "—";
  try {
    return new Intl.DateTimeFormat("fa-IR", {
      month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    }).format(d);
  } catch { return "—"; }
}

function timeLeftMin(
  iso: string,
  tf: string,
  marketType: string,
  result: string | null,
  timeoutPlannedMin?: number | null,
): number {
  if (result) return -1;
  const start = parseUtc(iso);
  if (!start) return -1;
  const timeoutMin =
    typeof timeoutPlannedMin === "number" && timeoutPlannedMin > 0
      ? timeoutPlannedMin
      : getTimeoutMin(tf, marketType);
  const diff = start.getTime() + timeoutMin * 60 * 1000 - Date.now();
  return Math.floor(diff / 60000);
}

function formatTimeLeft(min: number): string {
  if (min < 0) return "منقضی";
  if (min < 60) return `${min} د`;
  const hr = Math.floor(min / 60);
  const m = min % 60;
  if (hr < 24) return `${hr}h ${m}m`;
  return `${Math.floor(hr / 24)} روز`;
}

const STATUS_TABS = [
  { key: "all", label: "همه" },
  { key: "pending", label: "⏳" },
  { key: "win", label: "✅" },
  { key: "loss", label: "❌" },
  { key: "expired", label: "⏰" },
];

const TF_TABS = [
  { key: "", label: "همه TF" },
  { key: "۱ دقیقه", label: "۱m" },
  { key: "۵ دقیقه", label: "۵m" },
  { key: "۱۵ دقیقه", label: "۱۵m" },
  { key: "۳۰ دقیقه", label: "۳۰m" },
  { key: "۱ ساعت", label: "۱h" },
  { key: "روزانه", label: "۱d" },
];

interface Props {
  source?: string;
  profile?: string;
  tf?: string;
}

function urgencyScore(timeLeft: number): number {
  if (timeLeft < 0) return 0;
  if (timeLeft < 10) return 1000;
  if (timeLeft < 30) return 500;
  if (timeLeft < 60) return 200;
  if (timeLeft < 180) return 50;
  if (timeLeft < 720) return 10;
  return 1;
}

export function SignalHistory({ source = "", profile = "" }: Props) {
  const [items, setItems] = useState<SignalHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("all");
  const [tf, setTf] = useState("");
  const [visibleCount, setVisibleCount] = useState(10);

  const silentFetch = useCallback(async () => {
    try {
      const res = await api.get("/backtest/history", {
        params: { limit: 200, status, source, risk_profile: profile, tf },
      });
      setItems(res.data.items || []);
      setError("");
    } catch {
      setError("دریافت تاریخچه ناموفق بود");
    }
  }, [status, source, profile, tf]);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const res = await api.get("/backtest/history", {
          params: { limit: 200, status, source, risk_profile: profile, tf },
        });
        if (cancelled) return;
        setItems(res.data.items || []);
        setError("");
      } catch {
        if (cancelled) return;
        setItems([]);
        setError("دریافت تاریخچه ناموفق بود");
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    load();
    return () => { cancelled = true; };
  }, [status, source, profile, tf]);

  useEffect(() => {
    const id = setInterval(silentFetch, 15000);
    return () => clearInterval(id);
  }, [silentFetch]);

  const sortedItems = useMemo(() => {
    const arr = [...items];
    arr.sort((a, b) => {
      const aPending = !a.result && !a.expired;
      const bPending = !b.result && !b.expired;

      if (aPending && !bPending) return -1;
      if (!aPending && bPending) return 1;

      if (aPending && bPending) {
        const aLeft = timeLeftMin(a.timestamp, a.tf, a.market_type, a.result, a.timeout_planned_min);
        const bLeft = timeLeftMin(b.timestamp, b.tf, b.market_type, b.result, b.timeout_planned_min);
        const aUrgency = urgencyScore(aLeft);
        const bUrgency = urgencyScore(bLeft);
        if (aUrgency !== bUrgency) return bUrgency - aUrgency;
        const at = parseUtc(a.timestamp)?.getTime() ?? 0;
        const bt = parseUtc(b.timestamp)?.getTime() ?? 0;
        return bt - at;
      }

      const bt = parseUtc(b.timestamp)?.getTime() ?? 0;
      const at = parseUtc(a.timestamp)?.getTime() ?? 0;
      return bt - at;
    });
    return arr;
  }, [items]);

  const pendingCount = items.filter((i) => !i.result && !i.expired).length;

  const resultBadge = (r: SignalHistoryItem) => {
    // نرمال‌سازی برای جلوگیری از خطا/عدم تطابق در مقادیر خالی یا حروف متفاوت
    const exitReason = String(r.exit_reason ?? "").trim().toLowerCase();
    if (exitReason === "tp1_hit") {
      return <Badge className="bg-emerald-600 text-[9px]">✅ هدف اول (TP1)</Badge>;
    }
    if (exitReason === "tp_hit") {
      return <Badge className="bg-green-600 text-[9px]">✅ هدف کامل (TP)</Badge>;
    }
    if (exitReason === "sl_hit") {
      return <Badge className="bg-red-600 text-[9px]">❌ باخت (SL)</Badge>;
    }
    if (exitReason === "structure_invalidated") {
      return <Badge className="bg-red-500/20 text-red-400 border-red-500/30 text-[9px]">نقض ساختار</Badge>;
    }
    if (exitReason === "timeout") {
      if (r.expired_bias === "win") {
        return <Badge className="bg-green-500/20 text-green-400 border-green-500/30 text-[9px]">⏰ جهت درست</Badge>;
      }
      if (r.expired_bias === "loss") {
        return <Badge className="bg-red-500/20 text-red-400 border-red-500/30 text-[9px]">⏰ جهت غلط</Badge>;
      }
      return <Badge variant="secondary" className="text-[9px]">⏸ خنثی</Badge>;
    }
    
    // حالت‌های قدیمی (پشتیبانی عقب‌رو)
    if (r.result === "win") return <Badge className="bg-green-600 text-[9px]">✅ برد</Badge>;
    if (r.result === "loss") return <Badge className="bg-red-600 text-[9px]">❌ باخت</Badge>;
    if (r.expired) return <Badge variant="secondary" className="text-[9px]">⏰ منقضی</Badge>;
    
    return <Badge variant="outline" className="text-[9px] text-yellow-500">⏳ انتظار</Badge>;
  };

  return (
    <div className="space-y-2">
      <div className="grid grid-cols-5 gap-1">
        {STATUS_TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => { setVisibleCount(10); setStatus(t.key); }}
            className={`rounded-md border py-1 text-[9px] font-medium transition-all ${
              status === t.key ? "border-primary bg-primary/10 text-primary" : "border-border text-muted-foreground hover:bg-muted/50"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-7 gap-1">
        {TF_TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => { setVisibleCount(10); setTf(t.key); }}
            className={`rounded-md border py-1 text-[8px] font-medium transition-all ${
              tf === t.key ? "border-primary bg-primary/10 text-primary" : "border-border text-muted-foreground hover:bg-muted/50"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="text-[9px] text-muted-foreground text-left">
        {pendingCount > 0 ? (
          <span className="text-yellow-500">{pendingCount} سیگنال در انتظار</span>
        ) : (
          <span>{items.length} سیگنال</span>
        )}
      </div>

      <div className="space-y-2">
        {error && (
          <p role="alert" className="rounded-md border border-destructive/30 bg-destructive/5 p-2 text-[11px] text-destructive">⚠️ {error}</p>
        )}

        {!loading && !error && items.length === 0 && (
          <p className="py-4 text-center text-[11px] text-muted-foreground">سیگنالی با این فیلتر پیدا نشد</p>
        )}

        {loading && Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-16 w-full" />)}

        {!loading && sortedItems.slice(0, visibleCount).map((r) => {
            const src = SOURCE_MAP[r.source] || { label: r.source, color: "text-muted-foreground" };
            const hasResult = Boolean(r.result);
            const isPending = !hasResult && !r.expired;
            const leftMin = isPending ? timeLeftMin(r.timestamp, r.tf, r.market_type, r.result, r.timeout_planned_min) : -1;

            const DirectionIcon = r.direction === "long" ? TrendingUp : r.direction === "short" ? TrendingDown : Minus;
            const isFutures = r.market_type === "futures";

            return (
              <div key={r.id} className="rounded-lg border border-border/40 bg-muted/10 p-2.5">
                <div className="flex items-center justify-between mb-1.5 gap-2">
                  <div className="flex items-center gap-1.5 min-w-0 flex-1">
                    <CryptoIcon ticker={r.ticker} size="sm" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs font-bold">{r.name}</p>
                      <div className="flex items-center gap-1">
                        <span className="num text-[9px] text-muted-foreground">{r.ticker}</span>
                        <Badge variant="outline" className={`num gap-0.5 border py-0 text-[8px] ${isFutures ? "border-purple-500/30 text-purple-400" : "border-sky-500/30 text-sky-400"}`}>
                          {isFutures ? "📈" : "💵"}
                        </Badge>
                        {r.had_trap && r.trap_type && (
                          <Badge className="bg-orange-600/20 text-orange-400 text-[8px] border-orange-500/30">
                            <AlertTriangle className="h-2 w-2" />
                          </Badge>
                        )}
                      </div>
                    </div>
                  </div>
                  {resultBadge(r)}
                </div>

                <div className="flex items-center justify-between text-[10px] mb-1">
                  <span className="flex items-center gap-1">
                    <DirectionIcon className={`h-3 w-3 ${signalColor(r.signal)}`} />
                    <span className={`font-medium ${signalColor(r.signal)}`}>{getSignalStatus(r.signal, r.direction) === "active" ? r.signal.replace(/LONG/g, "خرید").replace(/SHORT/g, "فروش") : getSignalStatusLabel(getSignalStatus(r.signal, r.direction))}</span>
                    <span className={`num text-[9px] ${signalColor(r.signal)}`}>({r.confidence}/100)</span>
                  </span>
                  <div className="flex items-center gap-2">
                    <span className="num text-muted-foreground">ورود: {formatNumber(r.price)}</span>
                    {r.exit_price != null && (
                      <>
                        <span className="text-muted-foreground/50">→</span>
                        <span className={`num font-medium ${String(r.exit_reason ?? "").trim().toLowerCase().startsWith("tp") ? "text-green-500" : String(r.exit_reason ?? "").trim().toLowerCase() === "sl_hit" ? "text-red-500" : "text-yellow-500"}`}>
                          خروج: {formatNumber(r.exit_price)}
                        </span>
                      </>
                    )}
                  </div>
                </div>

                {(r.rr_net != null || r.rr != null) && (
                  <div className="flex items-center justify-between text-[9px] mb-1">
                    <span className="text-blue-500">R:R خالص <span className="num font-bold">{r.rr_net != null ? r.rr_net.toFixed(2) : r.rr != null ? r.rr.toFixed(2) : "—"}</span></span>
                    {r.fee_pct != null && <span className="num text-muted-foreground">کارمزد {r.fee_pct.toFixed(2)}%</span>}
                  </div>
                )}

                <div className="flex items-center justify-between text-[9px] text-muted-foreground">
                  <div className="flex items-center gap-2">
                    <span className={src.color}>● {src.label}</span>
                    <span>·</span>
                    <span>{r.tf}</span>
                  </div>
                  <div className="flex items-center gap-1">
                    <Clock className="h-2.5 w-2.5" />
                    <span>{toJalali(r.timestamp)}</span>
                    {isPending && leftMin >= 0 && (
                      <>
                        <span>·</span>
                        <span className={leftMin < 10 ? "text-red-500 font-bold" : "text-yellow-500"}>{formatTimeLeft(leftMin)}</span>
                      </>
                    )}
                  </div>
                </div>
              </div>
            );
          })}

        {!loading && sortedItems.length > visibleCount && (
          <button onClick={() => setVisibleCount((c) => c + 10)} className="w-full rounded-md border border-border py-1.5 text-[10px] text-muted-foreground transition-colors hover:bg-muted/50">
            نمایش {Math.min(10, sortedItems.length - visibleCount)} مورد بیشتر ({visibleCount} از {sortedItems.length})
          </button>
        )}
      </div>
    </div>
  );
}