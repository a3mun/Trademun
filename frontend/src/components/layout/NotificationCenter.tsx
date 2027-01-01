"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Bell, CheckCheck, Megaphone, TrendingUp, X, Clock3, Trash2 } from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { getToken } from "@/lib/auth";

type NotificationItem = {
  id: number;
  title: string;
  body: string;
  kind: "broadcast" | "price_alert" | string;
  severity: string;
  created_at: string;
  is_read: boolean;
};

function formatDate(value: string) {
  try {
    return new Intl.DateTimeFormat("fa-IR", { dateStyle: "short", timeStyle: "short" }).format(new Date(value));
  } catch {
    return "—";
  }
}

export function NotificationCenter() {
  const [loggedIn, setLoggedIn] = useState(false);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unread, setUnread] = useState(0);
  const [activeTab, setActiveTab] = useState<"site" | "personal">("site");
  const [permission, setPermission] = useState<NotificationPermission | "unsupported">("default");
  const [announcement, setAnnouncement] = useState<NotificationItem | null>(null);
  const lastIdsRef = useRef<Set<number> | null>(null);
  const loadingRef = useRef(false);

  const loadNotifications = useCallback(async (detectNew = true, systemNotify = true) => {
    if (!getToken()) {
      lastIdsRef.current = null;
      return;
    }
    if (!lastIdsRef.current && detectNew) lastIdsRef.current = new Set();
    if (loadingRef.current) return;
    loadingRef.current = true;
    try {
      const response = await api.get("/notifications", { params: { limit: 50 } });
      const nextItems: NotificationItem[] = response.data?.items || [];
      const nextIds = new Set(nextItems.map((item) => item.id));
      if (detectNew && lastIdsRef.current) {
        const freshItems = nextItems.filter((item) => !lastIdsRef.current?.has(item.id) && !item.is_read);
        if (freshItems.length) {
          setAnnouncement(freshItems[0]);
          if (systemNotify && "Notification" in window && Notification.permission === "granted") {
            for (const fresh of freshItems) {
              try {
                new Notification(fresh.title, { body: fresh.body, icon: "/icon-192.png", tag: "trademun-notification-" + fresh.id });
              } catch {}
            }
          }
        }
      }
      lastIdsRef.current = nextIds;
      setItems(nextItems);
      setUnread(Number(response.data?.unread_count) || 0);
    } catch {
      // خطای مرکز اعلان نباید مانع نمایش بقیه هدر شود.
    } finally {
      loadingRef.current = false;
    }
  }, []);

  useEffect(() => {
    const onFocus = () => void loadNotifications(true);
    const onNotificationsUpdated = () => void loadNotifications(true, true);
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") void loadNotifications(true);
    };
    const onAuthChange = () => {
      lastIdsRef.current = null;
      const authenticated = Boolean(getToken());
      setLoggedIn(authenticated);
      if (authenticated) {
        void loadNotifications(false, false);
      } else {
        setItems([]);
        setUnread(0);
      }
    };
    const initializationTimer = window.setTimeout(() => {
      const authenticated = Boolean(getToken());
      setLoggedIn(authenticated);
      setPermission("Notification" in window ? Notification.permission : "unsupported");
      if (authenticated) void loadNotifications(false, false);
    }, 0);
    lastIdsRef.current = null;
    // بارگذاری اولیه پس از مقداردهی وضعیت مرورگر انجام می‌شود.
    const interval = window.setInterval(() => {
      if (document.visibilityState === "visible") void loadNotifications(true);
    }, 30000);
    window.addEventListener("focus", onFocus);
    window.addEventListener("trademun-auth-changed", onAuthChange);
    window.addEventListener("trademun-notifications-updated", onNotificationsUpdated);
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      window.clearInterval(interval);
      window.clearTimeout(initializationTimer);
      window.removeEventListener("focus", onFocus);
      window.removeEventListener("trademun-auth-changed", onAuthChange);
      window.removeEventListener("trademun-notifications-updated", onNotificationsUpdated);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [loadNotifications]);

  useEffect(() => {
    if (!announcement) return;
    const timeout = window.setTimeout(() => setAnnouncement(null), 9000);
    return () => window.clearTimeout(timeout);
  }, [announcement]);

  const markRead = async (id: number) => {
    try {
      await api.post("/notifications/" + id + "/read");
      const wasUnread = items.some((item) => item.id === id && !item.is_read);
      setItems((current) => current.map((item) => item.id === id ? { ...item, is_read: true } : item));
      if (wasUnread) setUnread((count) => Math.max(0, count - 1));
    } catch {}
  };

  const markAllRead = async () => {
    try {
      await api.post("/notifications/read-all");
      setItems((current) => current.map((item) => ({ ...item, is_read: true })));
      setUnread(0);
    } catch {}
  };

  const deletePersonalNotification = async (id: number) => {
    try {
      await api.delete("/notifications/" + id);
      setItems((current) => current.filter((item) => item.id !== id));
      setUnread((count) => Math.max(0, count - (items.some((item) => item.id === id && !item.is_read) ? 1 : 0)));
    } catch {
      // حذف ناموفق نباید اعلان را از فهرست محلی پنهان کند.
    }
  };

  const enableBrowserNotifications = async () => {
    if (!("Notification" in window)) {
      setPermission("unsupported");
      return;
    }
    try {
      const result = await Notification.requestPermission();
      setPermission(result);
      if (result === "granted") {
        new Notification("اعلان‌های تریدمون فعال شد", {
          body: "اطلاعیه‌های تریدمون و هشدارهای شخصی را هنگام بازبودن سایت دریافت می‌کنید.",
          icon: "/icon-192.png",
          tag: "trademun-notifications-enabled",
        });
      }
    } catch {
      setPermission("denied");
    }
  };

  if (!loggedIn) return null;

  return (
    <>
      <Sheet open={open} onOpenChange={(value) => { setOpen(value); if (value) void loadNotifications(false); }}>
        <SheetTrigger className="relative flex h-9 w-9 items-center justify-center rounded-xl border border-white/10 bg-[#051118] text-gray-300 transition-colors hover:border-[#d6ad60]/30 hover:text-[#d6ad60]" aria-label="مرکز اعلان‌ها">
          <Bell className="h-4 w-4" />
          {unread > 0 && <span className="absolute -right-1 -top-1 flex h-[17px] min-w-[17px] items-center justify-center rounded-full bg-red-500 px-1 text-[9px] font-bold text-white">{unread > 99 ? "99+" : unread}</span>}
        </SheetTrigger>
        <SheetContent side="left" className="w-full overflow-y-auto border-white/10 bg-[#051118] text-white sm:max-w-md">
          <SheetHeader className="border-b border-white/10 pb-4">
            <SheetTitle className="flex items-center justify-between gap-2 text-[#d6ad60]">
              <span className="flex items-center gap-2"><Bell className="h-4 w-4" /> مرکز اعلان‌ها</span>
              <Button type="button" size="sm" variant="ghost" disabled={unread === 0} onClick={markAllRead} className="h-8 gap-1 text-xs text-gray-300 hover:bg-white/5">
                <CheckCheck className="h-3.5 w-3.5" /> خواندن همه
              </Button>
            </SheetTitle>
          </SheetHeader>
          {permission === "default" && (
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/10 bg-[#051118] p-3">
              <p className="text-[11px] leading-5 text-gray-400">برای دریافت اعلان مرورگر هنگام بازبودن سایت، مجوز را فعال کنید.</p>
              <Button type="button" size="sm" onClick={() => void enableBrowserNotifications()} className="h-8 bg-[#d6ad60] text-[10px] font-bold text-[#07111f] hover:bg-[#e1bd78]">فعال‌سازی اعلان مرورگر</Button>
            </div>
          )}
          {permission === "denied" && <p className="mt-3 text-[10px] leading-5 text-gray-500">مجوز اعلان مرورگر غیرفعال است؛ اعلان‌ها همچنان در مرکز اعلان‌های سایت ذخیره می‌شوند.</p>}
          <div className="grid grid-cols-2 gap-2 border-b border-white/10 py-3">
            <button type="button" onClick={() => setActiveTab("site")} className={"rounded-lg px-3 py-2 text-xs font-bold transition-colors " + (activeTab === "site" ? "bg-[#d6ad60] text-[#07111f]" : "bg-white/5 text-gray-400 hover:text-white")}>
              اعلان‌های تریدمون
              <span className="mr-1 opacity-70">({items.filter((item) => item.kind === "broadcast").length})</span>
            </button>
            <button type="button" onClick={() => setActiveTab("personal")} className={"rounded-lg px-3 py-2 text-xs font-bold transition-colors " + (activeTab === "personal" ? "bg-[#d6ad60] text-[#07111f]" : "bg-white/5 text-gray-400 hover:text-white")}>
              هشدارهای شخصی
              <span className="mr-1 opacity-70">({items.filter((item) => item.kind === "price_alert").length})</span>
            </button>
          </div>
          <div className="space-y-2 py-4">
            {(() => {
              const visibleItems = items.filter((item) => activeTab === "site" ? item.kind === "broadcast" : item.kind === "price_alert");
              if (visibleItems.length === 0) {
                return <div className="rounded-xl border border-white/10 bg-[#051118] px-4 py-10 text-center text-sm text-gray-400">{activeTab === "site" ? "هنوز اطلاعیه‌ای از طرف تریدمون منتشر نشده است." : "هنوز هشدار شخصی ثبت نکرده‌اید."}</div>;
              }
              return visibleItems.map((item) => (
                <article key={item.id} className={"rounded-xl border p-3 transition-colors " + (item.is_read ? "border-white/5 bg-[#051118]/70" : "border-[#d6ad60]/25 bg-[#051118]")}>
                  <button type="button" onClick={() => void markRead(item.id)} className="w-full text-right">
                    <div className="mb-2 flex items-center justify-between gap-2">
                      <span className="flex min-w-0 items-center gap-2 text-sm font-bold text-white">
                        {item.kind === "broadcast" ? <Megaphone className="h-4 w-4 shrink-0 text-[#d6ad60]" /> : <TrendingUp className="h-4 w-4 shrink-0 text-emerald-400" />}
                        <span className="truncate">{item.title}</span>
                      </span>
                      {!item.is_read && <span className="h-2 w-2 shrink-0 rounded-full bg-red-400" />}
                    </div>
                    <p className="whitespace-pre-wrap text-xs leading-6 text-gray-300">{item.body}</p>
                    <span className="mt-2 flex flex-wrap items-center gap-2 text-[10px] text-gray-500">
                      <span className="flex items-center gap-1"><Clock3 className="h-3 w-3" />{formatDate(item.created_at)}</span>
                      {item.severity === "critical" && <span className="rounded border border-red-500/25 px-1.5 py-0.5 text-red-400">ضروری</span>}
                      {item.severity === "important" && <span className="rounded border border-[#d6ad60]/25 px-1.5 py-0.5 text-[#d6ad60]">مهم</span>}
                    </span>
                  </button>
                  {item.kind === "price_alert" && (
                    <div className="mt-2 flex justify-end border-t border-white/5 pt-2">
                      <Button type="button" size="sm" variant="ghost" onClick={() => void deletePersonalNotification(item.id)} className="h-7 gap-1 px-2 text-[10px] text-gray-400 hover:text-red-400">
                        <Trash2 className="h-3 w-3" /> حذف هشدار
                      </Button>
                    </div>
                  )}
                </article>
              ));
            })()}
          </div>
        </SheetContent>
      </Sheet>

      <AnimatePresence>
        {announcement && (
          <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} className={"fixed left-3 right-3 top-20 z-[120] mx-auto flex max-w-xl items-start gap-3 rounded-xl border bg-[#051118] p-3 shadow-2xl sm:left-auto sm:right-4 " + (announcement.severity === "critical" ? "border-red-500/40" : "border-[#d6ad60]/30")} role="status" aria-live="polite">
            {announcement.kind === "broadcast" ? <Megaphone className="mt-0.5 h-4 w-4 shrink-0 text-[#d6ad60]" /> : <TrendingUp className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />}
            <div className="min-w-0 flex-1">
              <p className="text-sm font-bold text-white">{announcement.title}</p>
              <p className="mt-1 max-h-24 overflow-y-auto whitespace-pre-wrap text-xs leading-5 text-gray-300">{announcement.body}</p>
              <button type="button" onClick={() => { setOpen(true); void markRead(announcement.id); setAnnouncement(null); }} className="mt-2 text-xs font-bold text-[#d6ad60]">مشاهده در مرکز اعلان‌ها</button>
            </div>
            <button type="button" onClick={() => setAnnouncement(null)} aria-label="بستن اعلان" className="rounded p-1 text-gray-500 hover:text-white"><X className="h-4 w-4" /></button>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
