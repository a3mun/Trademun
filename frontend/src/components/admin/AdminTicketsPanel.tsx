"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { ChevronDown, ChevronUp, Loader2, MessageSquare, RefreshCw, Search, Send, X } from "lucide-react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface TicketStats {
  total_count: number;
  open_count: number;
  closed_count: number;
  unread_count: number;
}

interface TicketRow {
  id: number;
  subject: string;
  status: string;
  priority?: string;
  user_id?: number;
  username?: string;
  user_phone?: string;
  unread_by_admin?: boolean;
  created_at?: string;
  updated_at?: string;
}

interface TicketMessage {
  id: number;
  sender_role?: string;
  is_admin?: boolean;
  message?: string;
  content?: string;
  body?: string;
  created_at?: string;
}

interface TicketDetail extends TicketRow {
  messages?: TicketMessage[];
}

function formatDateFa(raw?: string): string {
  if (!raw) return "—";
  try {
    const dt = new Date(raw);
    if (Number.isNaN(dt.getTime())) return raw;
    return new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
      timeZone: "Asia/Tehran",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).format(dt);
  } catch {
    return raw;
  }
}

export default function AdminTicketsPanel({ token }: { token: string | null }) {
  const [filter, setFilter] = useState<"all" | "open" | "closed">("open");
  const [search, setSearch] = useState("");
  const [stats, setStats] = useState<TicketStats | null>(null);
  const [tickets, setTickets] = useState<TicketRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<TicketDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [replyText, setReplyText] = useState("");
  const [actionBusy, setActionBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const loadList = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const headers = { Authorization: `Bearer ${token}` };
      const [listRes, statsRes] = await Promise.all([
        fetch(`${API_URL}/admin/tickets?status=${filter}`, { headers }),
        fetch(`${API_URL}/admin/tickets/stats`, { headers }),
      ]);
      if (listRes.ok) {
        const listJson = await listRes.json();
        const rows = Array.isArray(listJson) ? listJson : listJson?.tickets ?? [];
        setTickets(rows);
      } else {
        throw new Error(`HTTP ${listRes.status}`);
      }
      if (statsRes.ok) {
        const statsJson = (await statsRes.json()) as TicketStats;
        setStats(statsJson);
      }
    } catch {
      setError("دریافت لیست تیکت‌ها انجام نشد.");
    } finally {
      setLoading(false);
    }
  }, [token, filter]);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  const loadDetail = useCallback(
    async (ticketId: number) => {
      if (!token) return;
      setDetailLoading(true);
      setFeedback(null);
      try {
        const res = await fetch(`${API_URL}/admin/tickets/${ticketId}`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const json = (await res.json()) as TicketDetail;
        setDetail(json);
      } catch {
        setFeedback("دریافت جزئیات این تیکت انجام نشد.");
      } finally {
        setDetailLoading(false);
      }
    },
    [token],
  );

  const toggleTicket = (ticketId: number) => {
    if (expandedId === ticketId) {
      setExpandedId(null);
      setDetail(null);
      setReplyText("");
      setFeedback(null);
      return;
    }
    setExpandedId(ticketId);
    setReplyText("");
    setDetail(null);
    void loadDetail(ticketId);
  };

  const handleReply = async (ticketId: number) => {
    if (!token || !replyText.trim() || actionBusy) return;
    setActionBusy(true);
    setFeedback(null);
    try {
      const res = await fetch(`${API_URL}/admin/tickets/${ticketId}/reply`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ message: replyText.trim() }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setReplyText("");
      setFeedback("پاسخ با موفقیت ثبت شد.");
      await loadDetail(ticketId);
      await loadList();
    } catch {
      setFeedback("ارسال پاسخ ناموفق بود.");
    } finally {
      setActionBusy(false);
    }
  };

  const handleToggleStatus = async (ticket: TicketRow) => {
    if (!token || actionBusy) return;
    const isClosed = ticket.status === "closed";
    setActionBusy(true);
    setFeedback(null);
    try {
      const endpoint = isClosed ? "reopen" : "close";
      const res = await fetch(`${API_URL}/admin/tickets/${ticket.id}/${endpoint}`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setFeedback(isClosed ? "تیکت دوباره باز شد." : "تیکت بسته شد.");
      await loadDetail(ticket.id);
      await loadList();
    } catch {
      setFeedback("تغییر وضعیت تیکت انجام نشد.");
    } finally {
      setActionBusy(false);
    }
  };

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return tickets;
    return tickets.filter(
      (t) =>
        String(t.id).includes(q) ||
        (t.subject || "").toLowerCase().includes(q) ||
        (t.username || "").toLowerCase().includes(q) ||
        (t.user_phone || "").toLowerCase().includes(q),
    );
  }, [tickets, search]);

  return (
    <div className="space-y-4" dir="rtl">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/[0.08] bg-[#101d2a] p-4">
        <div className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#d6ad60]/30 bg-[#d6ad60]/10 text-[#d6ad60]">
            <MessageSquare className="h-5 w-5" />
          </span>
          <div>
            <h2 className="text-sm font-bold text-white sm:text-base">مدیریت تیکت‌های پشتیبانی</h2>
            <p className="text-[11px] text-slate-400">
              نمایش و پاسخ‌دهی درون‌صفحه‌ای بدون خروج از پنل ادمین
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => void loadList()}
          disabled={loading}
          className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-white/10 bg-[#0b131d] px-3 text-xs text-slate-200 transition hover:border-[#d6ad60]/40 hover:text-[#e2c17e] disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          به‌روزرسانی
        </button>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-xl border border-white/[0.08] bg-[#101d2a] p-3.5">
          <p className="text-[11px] text-slate-400">کل تیکت‌ها</p>
          <p className="mt-1 font-mono text-2xl font-bold tabular-nums text-white" dir="ltr">
            {stats ? stats.total_count : "—"}
          </p>
        </div>
        <div className="rounded-xl border border-white/[0.08] bg-[#101d2a] p-3.5">
          <p className="text-[11px] text-slate-400">باز</p>
          <p className="mt-1 font-mono text-2xl font-bold tabular-nums text-[#e2c17e]" dir="ltr">
            {stats ? stats.open_count : "—"}
          </p>
        </div>
        <div className="rounded-xl border border-white/[0.08] bg-[#101d2a] p-3.5">
          <p className="text-[11px] text-slate-400">بسته</p>
          <p className="mt-1 font-mono text-2xl font-bold tabular-nums text-slate-300" dir="ltr">
            {stats ? stats.closed_count : "—"}
          </p>
        </div>
        <div className="rounded-xl border border-white/[0.08] bg-[#101d2a] p-3.5">
          <p className="text-[11px] text-slate-400">خوانده‌نشده</p>
          <p className="mt-1 font-mono text-2xl font-bold tabular-nums text-emerald-300" dir="ltr">
            {stats ? stats.unread_count : "—"}
          </p>
        </div>
      </div>

      <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex rounded-lg border border-white/10 bg-[#0b131d] p-0.5 self-start">
          {(
            [
              ["open", "باز"],
              ["closed", "بسته"],
              ["all", "همه"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setFilter(key)}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                filter === key
                  ? "bg-[#d6ad60] text-[#0b131d]"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="relative w-full sm:w-72">
          <Search className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="جستجو با شماره، موضوع یا نام کاربر..."
            className="h-9 w-full rounded-lg border border-white/10 bg-[#0b131d] pr-9 pl-3 text-xs text-white placeholder:text-slate-500 focus:border-[#d6ad60]/50 focus:outline-none"
          />
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
          {error}
        </div>
      ) : null}

      {loading && tickets.length === 0 ? (
        <div className="flex items-center justify-center gap-2 rounded-2xl border border-white/[0.08] bg-[#101d2a] py-10 text-xs text-slate-400">
          <Loader2 className="h-4 w-4 animate-spin text-[#d6ad60]" />
          در حال دریافت تیکت‌ها...
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-white/10 bg-[#101d2a]/60 py-10 text-center text-xs text-slate-400">
          تیکتی در این فیلتر یافت نشد.
        </div>
      ) : (
        <div className="space-y-2.5">
          {filtered.map((ticket) => {
            const isExpanded = expandedId === ticket.id;
            const isClosed = ticket.status === "closed";
            return (
              <div
                key={ticket.id}
                className={`overflow-hidden rounded-xl border transition ${
                  isExpanded
                    ? "border-[#d6ad60]/40 bg-[#101d2a]"
                    : "border-white/[0.08] bg-[#101d2a] hover:border-white/20"
                }`}
              >
                <button
                  type="button"
                  onClick={() => toggleTicket(ticket.id)}
                  className="flex w-full flex-wrap items-center justify-between gap-2 p-3.5 text-right"
                >
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-[11px] font-bold text-[#e2c17e]" dir="ltr">
                        #{ticket.id}
                      </span>
                      <span className="truncate text-sm font-semibold text-white">
                        {ticket.subject}
                      </span>
                      {ticket.unread_by_admin ? (
                        <span className="rounded-full bg-[#d6ad60]/20 px-2 py-0.5 text-[10px] font-bold text-[#e2c17e]">
                          جدید
                        </span>
                      ) : null}
                    </div>
                    <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
                      <span>{ticket.username || ticket.user_phone || `کاربر ${ticket.user_id ?? ""}`}</span>
                      <span dir="ltr" className="font-mono tabular-nums">
                        {formatDateFa(ticket.updated_at || ticket.created_at)}
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                        isClosed
                          ? "border border-white/10 bg-white/[0.05] text-slate-300"
                          : "border border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                      }`}
                    >
                      {isClosed ? "بسته" : "باز"}
                    </span>
                    {isExpanded ? (
                      <ChevronUp className="h-4 w-4 text-[#d6ad60]" />
                    ) : (
                      <ChevronDown className="h-4 w-4 text-slate-400" />
                    )}
                  </div>
                </button>

                {isExpanded ? (
                  <div className="border-t border-white/[0.08] bg-[#0b131d]/70 p-3.5 sm:p-4">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-bold text-slate-200">
                        گفتگو و پاسخ به تیکت #{ticket.id}
                      </span>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => void handleToggleStatus(ticket)}
                          disabled={actionBusy}
                          className="rounded-lg border border-white/10 bg-white/[0.04] px-2.5 py-1 text-[11px] text-slate-200 transition hover:border-[#d6ad60]/40 hover:text-[#e2c17e] disabled:opacity-50"
                        >
                          {isClosed ? "بازگشایی تیکت" : "بستن تیکت"}
                        </button>
                        <button
                          type="button"
                          onClick={() => toggleTicket(ticket.id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-white/10 px-2.5 py-1 text-[11px] text-slate-400 transition hover:text-white"
                        >
                          <X className="h-3.5 w-3.5" />
                          بستن
                        </button>
                      </div>
                    </div>

                    {detailLoading ? (
                      <div className="flex items-center gap-2 py-4 text-xs text-slate-400">
                        <Loader2 className="h-4 w-4 animate-spin text-[#d6ad60]" />
                        در حال بارگذاری پیام‌ها...
                      </div>
                    ) : (
                      <div className="space-y-2.5">
                        <div className="max-h-72 space-y-2 overflow-y-auto pl-1">
                          {(detail?.messages ?? []).length === 0 ? (
                            <p className="text-xs text-slate-400">پیامی ثبت نشده است.</p>
                          ) : (
                            (detail?.messages ?? []).map((msg) => {
                              const fromAdmin = Boolean(msg.is_admin || msg.sender_role === "admin");
                              return (
                                <div
                                  key={msg.id}
                                  className={`rounded-xl border p-3 text-xs leading-6 ${
                                    fromAdmin
                                      ? "border-[#d6ad60]/25 bg-[#d6ad60]/[0.08] text-slate-100"
                                      : "border-white/[0.08] bg-[#101d2a] text-slate-200"
                                  }`}
                                >
                                  <div className="mb-1 flex items-center justify-between text-[10px] text-slate-400">
                                    <span className={fromAdmin ? "font-bold text-[#e2c17e]" : ""}>
                                      {fromAdmin ? "پشتیبانی (ادمین)" : "کاربر"}
                                    </span>
                                    <span dir="ltr" className="font-mono tabular-nums">
                                      {formatDateFa(msg.created_at)}
                                    </span>
                                  </div>
                                  <p className="whitespace-pre-wrap break-words">
                                    {msg.message || msg.content || msg.body || ""}
                                  </p>
                                </div>
                              );
                            })
                          )}
                        </div>

                        {feedback ? (
                          <p className="text-[11px] text-[#e2c17e]">{feedback}</p>
                        ) : null}

                        <div className="flex flex-col gap-2 sm:flex-row">
                          <textarea
                            rows={2}
                            value={replyText}
                            onChange={(e) => setReplyText(e.target.value)}
                            placeholder="پاسخ خود را بنویسید..."
                            className="flex-1 rounded-lg border border-white/10 bg-[#101d2a] p-2.5 text-xs text-white placeholder:text-slate-500 focus:border-[#d6ad60]/50 focus:outline-none"
                          />
                          <button
                            type="button"
                            onClick={() => void handleReply(ticket.id)}
                            disabled={actionBusy || !replyText.trim()}
                            className="inline-flex h-10 shrink-0 items-center justify-center gap-1.5 self-end rounded-lg bg-[#d6ad60] px-4 text-xs font-bold text-[#0b131d] transition hover:bg-[#e2c17e] disabled:opacity-50"
                          >
                            {actionBusy ? (
                              <Loader2 className="h-4 w-4 animate-spin" />
                            ) : (
                              <Send className="h-4 w-4" />
                            )}
                            ارسال پاسخ
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                ) : null}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
