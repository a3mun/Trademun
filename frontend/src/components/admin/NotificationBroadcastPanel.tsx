"use client";

import { useCallback, useEffect, useState } from "react";
import { Bell, Megaphone, RefreshCw, Send, Power, PowerOff, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

type Broadcast = {
  id: number;
  title: string;
  body: string;
  severity: "info" | "important" | "critical";
  is_active: boolean;
  created_at: string;
  read_count: number;
  recipients_count: number;
};

export function NotificationBroadcastPanel() {
  const [items, setItems] = useState<Broadcast[]>([]);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [severity, setSeverity] = useState<Broadcast["severity"]>("info");
  const [loading, setLoading] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [deleteConfirmId, setDeleteConfirmId] = useState<number | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const response = await api.get("/admin/notifications/broadcasts");
      setItems(response.data?.items || []);
    } catch {
      setError("دریافت پیام‌های عمومی ناموفق بود.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const requestPublish = () => {
    setError("");
    setMessage("");
    if (title.trim().length < 3 || body.trim().length < 3) {
      setError("عنوان و متن پیام باید کامل باشند.");
      return;
    }
    setConfirming(true);
  };

  const publish = async () => {
    setError("");
    setMessage("");
    setPublishing(true);
    try {
      await api.post("/admin/notifications/broadcasts", { title: title.trim(), body: body.trim(), severity });
      window.dispatchEvent(new Event("trademun-notifications-updated"));
      setTitle("");
      setBody("");
      setConfirming(false);
      setMessage("پیام برای همه کاربران منتشر شد.");
      await load();
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "انتشار پیام ناموفق بود.");
    } finally {
      setPublishing(false);
    }
  };

  const toggle = async (item: Broadcast) => {
    setError("");
    try {
      await api.patch("/admin/notifications/broadcasts/" + item.id, { is_active: !item.is_active });
      await load();
    } catch {
      setError("تغییر وضعیت پیام انجام نشد.");
    }
  };

  const remove = async (item: Broadcast) => {
    setError("");
    setMessage("");
    setDeletingId(item.id);
    try {
      await api.delete("/admin/notifications/broadcasts/" + item.id);
      window.dispatchEvent(new Event("trademun-notifications-updated"));
      setDeleteConfirmId(null);
      setMessage("پیام عمومی حذف شد.");
      await load();
    } catch {
      setError("حذف پیام عمومی انجام نشد.");
    } finally {
      setDeletingId(null);
    }
  };

  const date = (value: string) => {
    try { return new Date(value).toLocaleString("fa-IR", { dateStyle: "short", timeStyle: "short" }); }
    catch { return "—"; }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-bold text-[#d6ad60]"><Megaphone className="h-5 w-5" /> پیام عمومی</h2>
          <p className="mt-1 text-xs leading-5 text-gray-400">پیام منتشرشده در مرکز اعلان تمام کاربران نمایش داده می‌شود و اعلان خوانده‌نشده در هدر مشخص خواهد بود.</p>
        </div>
        <Button type="button" variant="outline" onClick={() => void load()} disabled={loading} className="gap-2 border-white/10 text-gray-300 hover:bg-white/5">
          <RefreshCw className={"h-4 w-4 " + (loading ? "animate-spin" : "")} /> بازخوانی
        </Button>
      </div>
      <section className="space-y-3 rounded-xl border border-white/10 bg-[#051118] p-4">
        <h3 className="flex items-center gap-2 text-sm font-bold text-white"><Bell className="h-4 w-4 text-[#d6ad60]" /> انتشار اطلاعیه جدید</h3>
        <label className="block space-y-1.5 text-xs text-gray-300">
          عنوان پیام
          <Input value={title} onChange={(event) => setTitle(event.target.value)} disabled={confirming || publishing} maxLength={180} placeholder="عنوان کوتاه و روشن" className="border-white/10 bg-[#07111f] text-white" />
        </label>
        <label className="block space-y-1.5 text-xs text-gray-300">
          متن پیام
          <textarea value={body} onChange={(event) => setBody(event.target.value)} disabled={confirming || publishing} maxLength={4000} rows={5} placeholder="متن اطلاعیه برای همه کاربران..." className="w-full resize-y rounded-md border border-white/10 bg-[#07111f] p-3 text-sm leading-6 text-white outline-none focus:border-[#d6ad60]/50" />
        </label>
        <label className="block max-w-xs space-y-1.5 text-xs text-gray-300">
          اهمیت پیام
          <select value={severity} onChange={(event) => setSeverity(event.target.value as Broadcast["severity"])} disabled={confirming || publishing} className="h-10 w-full rounded-md border border-white/10 bg-[#07111f] px-3 text-sm text-white">
            <option value="info">عادی</option>
            <option value="important">مهم</option>
            <option value="critical">ضروری</option>
          </select>
        </label>
        {error && <p role="alert" className="text-xs text-red-400">{error}</p>}
        {message && <p role="status" className="text-xs text-emerald-400">{message}</p>}
        <div className="flex justify-end">
          {!confirming ? (
            <Button type="button" onClick={requestPublish} disabled={publishing || loading} className="gap-2 bg-[#d6ad60] font-bold text-[#07111f] hover:bg-[#e1bd78]">
              <Send className="h-4 w-4" /> بررسی و ادامه
            </Button>
          ) : (
            <div className="w-full space-y-3 rounded-lg border border-[#d6ad60]/25 bg-[#d6ad60]/5 p-3">
              <p className="text-xs leading-6 text-[#d6ad60]">این پیام برای تمام کاربران فعال منتشر می‌شود و در مرکز اعلان‌های آن‌ها باقی می‌ماند. محتوای زیر را بررسی و تأیید کنید:</p>
              <div className="space-y-1 rounded-lg border border-white/10 bg-[#07111f] p-3">
                <p className="text-sm font-bold text-white">{title}</p>
                <p className="max-h-24 overflow-y-auto whitespace-pre-wrap text-xs leading-5 text-gray-300">{body}</p>
                <p className="text-[10px] text-gray-500">اهمیت: {severity === "critical" ? "ضروری" : severity === "important" ? "مهم" : "عادی"}</p>
              </div>
              <div className="flex flex-wrap justify-end gap-2">
                <Button type="button" variant="ghost" disabled={publishing} onClick={() => setConfirming(false)} className="h-9 text-xs text-gray-300">انصراف</Button>
                <Button type="button" onClick={() => void publish()} disabled={publishing || loading} className="h-9 gap-2 bg-[#d6ad60] text-xs font-bold text-[#07111f] hover:bg-[#e1bd78]">
                  <Send className="h-4 w-4" /> {publishing ? "در حال انتشار..." : "تأیید و انتشار"}
                </Button>
              </div>
            </div>
          )}
        </div>
      </section>
      <section className="space-y-3">
        <h3 className="text-sm font-bold text-white">تاریخچه پیام‌ها</h3>
        {items.length === 0 ? (
          <div className="rounded-xl border border-white/10 bg-[#051118] p-6 text-center text-xs text-gray-400">{loading ? "در حال دریافت..." : "هنوز پیام عمومی منتشر نشده است."}</div>
        ) : items.map((item) => (
          <article key={item.id} className="space-y-2 rounded-xl border border-white/10 bg-[#051118] p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0 flex-1">
                <h4 className="text-sm font-bold text-white">{item.title}</h4>
                <p className="mt-1 whitespace-pre-wrap text-xs leading-6 text-gray-300">{item.body}</p>
              </div>
              <span className={"rounded-md border px-2 py-1 text-[10px] " + (item.is_active ? "border-emerald-500/20 text-emerald-400" : "border-white/10 text-gray-500")}>{item.is_active ? "منتشرشده" : "غیرفعال"}</span>
            </div>
            {deleteConfirmId === item.id && (
              <div
                role="group"
                aria-labelledby={`broadcast-delete-confirm-${item.id}`}
                className="rounded-lg border border-red-500/25 bg-red-500/5 p-3"
              >
                <p id={`broadcast-delete-confirm-${item.id}`} className="text-xs leading-6 text-red-200">
                  پیام «{item.title}» حذف شود؟ این کار قابل بازگشت نیست.
                </p>
                <div className="mt-2 flex flex-wrap justify-end gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    disabled={deletingId === item.id}
                    onClick={() => setDeleteConfirmId(null)}
                    className="h-8 text-xs text-gray-300"
                  >
                    انصراف
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={deletingId === item.id}
                    onClick={() => void remove(item)}
                    className="h-8 border-red-500/30 text-xs text-red-300 hover:bg-red-500/10"
                  >
                    {deletingId === item.id ? "در حال حذف..." : "تأیید حذف"}
                  </Button>
                </div>
              </div>
            )}
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/5 pt-2 text-[10px] text-gray-500">
              <span>{date(item.created_at)} · مشاهده‌شده توسط {item.read_count.toLocaleString("fa-IR")} از {item.recipients_count.toLocaleString("fa-IR")} کاربر</span>
              <div className="flex items-center gap-2">
                <Button type="button" size="sm" variant="outline" disabled={deletingId === item.id || deleteConfirmId === item.id} onClick={() => void toggle(item)} className="h-8 gap-1 border-white/10 text-xs text-gray-300">
                  {item.is_active ? <PowerOff className="h-3.5 w-3.5" /> : <Power className="h-3.5 w-3.5" />}
                  {item.is_active ? "غیرفعال‌کردن" : "فعال‌کردن"}
                </Button>
                <Button type="button" size="sm" variant="outline" disabled={deletingId === item.id || deleteConfirmId === item.id} onClick={() => { setError(""); setMessage(""); setDeleteConfirmId(item.id); }} className="h-8 gap-1 border-red-500/25 text-xs text-red-300 hover:bg-red-500/10">
                  <Trash2 className="h-3.5 w-3.5" />
                  {deletingId === item.id ? "در حال حذف..." : "حذف"}
                </Button>
              </div>
            </div>
          </article>
        ))}
      </section>
    </div>
  );
}
