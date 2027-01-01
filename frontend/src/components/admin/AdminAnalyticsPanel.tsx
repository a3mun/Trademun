"use client";

import { useCallback, useEffect, useState } from "react";
import { BarChart3, Globe, RefreshCw, TrendingDown, TrendingUp, Users } from "lucide-react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface DailyPoint {
  date: string;
  page_views: number;
  unique_visitors: number;
  member_visitors: number;
  guest_visitors: number;
}

interface PeriodSummary {
  start: string;
  end: string;
  page_views: number;
  unique_visitors: number;
  member_visitors: number;
  guest_visitors: number;
}

interface SourceRow {
  category: string;
  host: string;
  visits: number;
}

interface AdminAnalyticsPayload {
  ok: boolean;
  days: number;
  date: string;
  has_visitor_tracking_data: boolean;
  has_source_tracking_data: boolean;
  summary: {
    page_views_today: number;
    page_views_yesterday: number;
    unique_visitors_today: number;
    member_visitors_today: number;
    guest_visitors_today: number;
    total_registered_users: number;
  };
  current_period: PeriodSummary;
  previous_period: PeriodSummary;
  deltas: {
    page_views_pct: number | null;
    unique_visitors_pct: number | null;
    member_visitors_pct: number | null;
  };
  daily: DailyPoint[];
  previous_daily: DailyPoint[];
  source_totals: Record<string, number>;
  sources: SourceRow[];
}

const SOURCE_LABELS: Record<string, string> = {
  google: "گوگل",
  search: "موتورهای جستجو",
  social: "شبکه‌های اجتماعی",
  referral: "لینک سایت‌های دیگر",
  direct: "ورود مستقیم",
};

function shortDate(iso: string): string {
  const parts = iso.split("-");
  return parts.length === 3 ? `${parts[1]}/${parts[2]}` : iso;
}

function DeltaBadge({ value }: { value: number | null }) {
  if (value === null || !Number.isFinite(value)) {
    return (
      <span className="rounded-md border border-white/10 bg-white/[0.04] px-1.5 py-0.5 text-[10px] font-medium text-slate-400">
        —
      </span>
    );
  }
  const positive = value >= 0;
  return (
    <span
      dir="ltr"
      className={`inline-flex items-center gap-0.5 rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-bold tabular-nums ${
        positive
          ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
          : "border-rose-500/30 bg-rose-500/10 text-rose-300"
      }`}
    >
      {positive ? <TrendingUp className="h-3 w-3" /> : <TrendingDown className="h-3 w-3" />}
      {positive ? "+" : ""}
      {value.toFixed(1)}%
    </span>
  );
}

export default function AdminAnalyticsPanel({ token }: { token: string | null }) {
  const [days, setDays] = useState<7 | 30>(7);
  const [data, setData] = useState<AdminAnalyticsPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback(
    async (targetDays: 7 | 30) => {
      if (!token) return;
      setLoading(true);
      setError(null);
      try {
        const res = await fetch(`${API_URL}/admin/analytics?days=${targetDays}`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        const json = (await res.json()) as AdminAnalyticsPayload;
        setData(json);
      } catch {
        setError("دریافت آمار انجام نشد. لطفاً دوباره تلاش کنید.");
      } finally {
        setLoading(false);
      }
    },
    [token],
  );

  useEffect(() => {
    void loadAnalytics(days);
  }, [days, loadAnalytics]);

  const daily = data?.daily ?? [];
  const prevDaily = data?.previous_daily ?? [];
  const maxPageViews = Math.max(
    1,
    ...daily.map((d) => d.page_views),
    ...prevDaily.map((d) => d.page_views),
  );
  const maxVisitors = Math.max(1, ...daily.map((d) => d.unique_visitors));
  const totalSources = Object.values(data?.source_totals ?? {}).reduce((a, b) => a + b, 0);

  return (
    <div className="space-y-4" dir="rtl">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/[0.08] bg-[#101d2a] p-4">
        <div className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#d6ad60]/30 bg-[#d6ad60]/10 text-[#d6ad60]">
            <BarChart3 className="h-5 w-5" />
          </span>
          <div>
            <h2 className="text-sm font-bold text-white sm:text-base">آمار بازدید و کاربران</h2>
            <p className="text-[11px] text-slate-400">
              تجمیع روزانه بر اساس ساعت تهران · بدون ذخیره IP خام یا داده ساختگی
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex rounded-lg border border-white/10 bg-[#0b131d] p-0.5">
            {([7, 30] as const).map((option) => (
              <button
                key={option}
                type="button"
                onClick={() => setDays(option)}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                  days === option
                    ? "bg-[#d6ad60] text-[#0b131d]"
                    : "text-slate-300 hover:text-white"
                }`}
              >
                {option} روزه
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => void loadAnalytics(days)}
            disabled={loading}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-white/10 bg-[#0b131d] px-3 text-xs text-slate-200 transition hover:border-[#d6ad60]/40 hover:text-[#e2c17e] disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            به‌روزرسانی
          </button>
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
          {error}
        </div>
      ) : null}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-xl border border-white/[0.08] bg-[#101d2a] p-3.5">
          <p className="text-[11px] text-slate-400">بازدید امروز</p>
          <p className="mt-1 font-mono text-2xl font-bold tabular-nums text-white" dir="ltr">
            {data ? data.summary.page_views_today.toLocaleString("en-US") : "—"}
          </p>
          <p className="mt-1 text-[10px] text-slate-400">
            دیروز:{" "}
            <span className="font-mono tabular-nums" dir="ltr">
              {data ? data.summary.page_views_yesterday.toLocaleString("en-US") : "—"}
            </span>
          </p>
        </div>

        <div className="rounded-xl border border-white/[0.08] bg-[#101d2a] p-3.5">
          <p className="text-[11px] text-slate-400">کاربران بازدیدکننده امروز</p>
          <p className="mt-1 font-mono text-2xl font-bold tabular-nums text-[#e2c17e]" dir="ltr">
            {data ? data.summary.unique_visitors_today.toLocaleString("en-US") : "—"}
          </p>
          <p className="mt-1 text-[10px] text-slate-400">
            {data && !data.has_visitor_tracking_data
              ? "در حال شروع جمع‌آوری"
              : "تجمیع یکتا (هش‌شده)"}
          </p>
        </div>

        <div className="rounded-xl border border-white/[0.08] bg-[#101d2a] p-3.5">
          <p className="text-[11px] text-slate-400">کاربران عضو بازدیدکننده</p>
          <p className="mt-1 font-mono text-2xl font-bold tabular-nums text-emerald-300" dir="ltr">
            {data ? data.summary.member_visitors_today.toLocaleString("en-US") : "—"}
          </p>
          <p className="mt-1 text-[10px] text-slate-400">
            کل ثبت‌نام‌کرده:{" "}
            <span className="font-mono tabular-nums text-slate-200" dir="ltr">
              {data ? data.summary.total_registered_users.toLocaleString("en-US") : "—"}
            </span>
          </p>
        </div>

        <div className="rounded-xl border border-white/[0.08] bg-[#101d2a] p-3.5">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[11px] text-slate-400">بازدید {days} روز اخیر</p>
            <DeltaBadge value={data?.deltas.page_views_pct ?? null} />
          </div>
          <p className="mt-1 font-mono text-2xl font-bold tabular-nums text-white" dir="ltr">
            {data ? data.current_period.page_views.toLocaleString("en-US") : "—"}
          </p>
          <p className="mt-1 text-[10px] text-slate-400">
            دوره قبل:{" "}
            <span className="font-mono tabular-nums" dir="ltr">
              {data ? data.previous_period.page_views.toLocaleString("en-US") : "—"}
            </span>
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-white/[0.08] bg-[#101d2a] p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-xs font-bold text-white">نمودار مقایسه دوره‌ای بازدید ({days} روزه)</h3>
            <div className="flex items-center gap-3 text-[10px] text-slate-400">
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-sm bg-[#d6ad60]" /> دوره فعلی
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-sm bg-slate-600" /> دوره قبل
              </span>
            </div>
          </div>
          <div className="flex h-40 items-end gap-1.5 overflow-x-auto pb-1" dir="ltr">
            {daily.map((point, idx) => {
              const prev = prevDaily[idx]?.page_views ?? 0;
              const currH = Math.max(2, Math.round((point.page_views / maxPageViews) * 100));
              const prevH = Math.max(2, Math.round((prev / maxPageViews) * 100));
              return (
                <div key={point.date} className="flex min-w-[20px] flex-1 flex-col items-center gap-1">
                  <div className="flex h-28 w-full items-end justify-center gap-0.5">
                    <div
                      title={`قبل: ${prev}`}
                      style={{ height: `${prevH}%` }}
                      className="w-1/2 rounded-t bg-slate-600/70"
                    />
                    <div
                      title={`${point.date}: ${point.page_views}`}
                      style={{ height: `${currH}%` }}
                      className="w-1/2 rounded-t bg-[#d6ad60]"
                    />
                  </div>
                  <span className="font-mono text-[9px] text-slate-500">{shortDate(point.date)}</span>
                </div>
              );
            })}
          </div>
        </div>

        <div className="rounded-2xl border border-white/[0.08] bg-[#101d2a] p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-bold text-white">
              <Users className="h-4 w-4 text-[#d6ad60]" />
              مقایسه کاربران ثبت‌نام‌کرده و غیرعضو
            </h3>
            <div className="flex items-center gap-3 text-[10px] text-slate-400">
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-sm bg-emerald-400" /> عضو
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-sm bg-slate-400" /> غیرعضو
              </span>
            </div>
          </div>
          {!data || !data.has_visitor_tracking_data ? (
            <div className="flex h-40 items-center justify-center rounded-xl border border-dashed border-white/10 bg-[#0b131d]/60 px-4 text-center text-xs leading-6 text-slate-400">
              ثبت تفکیک کاربران عضو و غیرعضو از زمان استقرار این نسخه شروع می‌شود. هیچ داده ساختگی نمایش داده نمی‌شود.
            </div>
          ) : (
            <div className="flex h-40 items-end gap-1.5 overflow-x-auto pb-1" dir="ltr">
              {daily.map((point) => {
                const memberH = Math.round((point.member_visitors / maxVisitors) * 100);
                const guestH = Math.round((point.guest_visitors / maxVisitors) * 100);
                return (
                  <div key={point.date} className="flex min-w-[20px] flex-1 flex-col items-center gap-1">
                    <div className="flex h-28 w-full flex-col justify-end gap-[1px]">
                      {guestH > 0 ? (
                        <div
                          title={`غیرعضو: ${point.guest_visitors}`}
                          style={{ height: `${guestH}%` }}
                          className="w-full rounded-t bg-slate-400/80"
                        />
                      ) : null}
                      {memberH > 0 ? (
                        <div
                          title={`عضو: ${point.member_visitors}`}
                          style={{ height: `${memberH}%` }}
                          className={`w-full bg-emerald-400/90 ${guestH === 0 ? "rounded-t" : ""}`}
                        />
                      ) : null}
                      {guestH === 0 && memberH === 0 ? (
                        <div className="h-[2px] w-full bg-white/10" />
                      ) : null}
                    </div>
                    <span className="font-mono text-[9px] text-slate-500">{shortDate(point.date)}</span>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      <div className="rounded-2xl border border-white/[0.08] bg-[#101d2a] p-4">
        <div className="mb-3 flex items-center justify-between gap-2">
          <h3 className="flex items-center gap-1.5 text-xs font-bold text-white">
            <Globe className="h-4 w-4 text-[#d6ad60]" />
            ورودی از لینک، سایت‌ها و گوگل ({days} روز اخیر)
          </h3>
          <span className="font-mono text-[11px] text-slate-400" dir="ltr">
            {totalSources.toLocaleString("en-US")}
          </span>
        </div>

        {!data || !data.has_source_tracking_data ? (
          <div className="rounded-xl border border-dashed border-white/10 bg-[#0b131d]/60 px-4 py-6 text-center text-xs leading-6 text-slate-400">
            ثبت منبع ورودی (گوگل، شبکه‌های اجتماعی، لینک سایت‌ها و مستقیم) از این نسخه شروع به جمع‌آوری می‌کند.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="space-y-2.5">
              {Object.entries(data.source_totals).map(([category, count]) => {
                const pct = totalSources > 0 ? Math.round((count / totalSources) * 100) : 0;
                return (
                  <div key={category} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-slate-200">{SOURCE_LABELS[category] ?? category}</span>
                      <span className="font-mono tabular-nums text-slate-300" dir="ltr">
                        {count.toLocaleString("en-US")} ({pct}%)
                      </span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-white/[0.06]">
                      <div
                        className="h-full rounded-full bg-[#d6ad60]"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-right text-xs">
                <thead className="border-b border-white/[0.08] text-[10px] text-slate-400">
                  <tr>
                    <th className="py-2 font-medium">منبع</th>
                    <th className="py-2 font-medium">دسته</th>
                    <th className="py-2 text-left font-medium">بازدید</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.05]">
                  {data.sources.map((src) => (
                    <tr key={`${src.category}-${src.host}`}>
                      <td className="py-2 font-mono text-[11px] text-slate-200" dir="ltr">
                        {src.host}
                      </td>
                      <td className="py-2 text-[11px] text-slate-400">
                        {SOURCE_LABELS[src.category] ?? src.category}
                      </td>
                      <td className="py-2 text-left font-mono text-[11px] tabular-nums text-[#e2c17e]" dir="ltr">
                        {src.visits.toLocaleString("en-US")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
