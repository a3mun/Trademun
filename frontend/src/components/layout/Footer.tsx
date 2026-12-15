"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import Script from "next/script";
import { AnimatedLogo } from "@/components/ui/animated-logo";
import { getToken, getUser } from "@/lib/auth";
import { api } from "@/lib/api";
import {
  AlertTriangle,
  Send,
  MessageCircle,
  Info,
  HelpCircle,
  Phone,
  Ticket,
  Home,
  Bot,
  X,
} from "lucide-react";

const DEFAULT_VERSION = "V2.1.02";
const DEFAULT_UPDATE_DATE = "۱۴۰۵/۰۹/۱۸";
const DISCLAIMER_KEY = "trademun_disclaimer_seen";

const quickLinks = [
  { href: "/", label: "صفحه اصلی", icon: Home },
  { href: "/trading-bot", label: "ربات معامله‌گر", icon: Bot },
  { href: "/about", label: "درباره ما", icon: Info },
  { href: "/contact", label: "تماس با ما", icon: Phone },
  { href: "/faq", label: "سوالات متداول", icon: HelpCircle },
  { href: "/dashboard/tickets", label: "ثبت تیکت", icon: Ticket },
];

const socialLinks = [
  { href: "https://t.me/trademun", label: "تلگرام", icon: Send },
  { href: "https://ble.ir/trademun", label: "بله", icon: MessageCircle },
];

// ═══════════════════════════════════════════════════════════
// TrustBadges — زیبال + اینماد
// ═══════════════════════════════════════════════════════════


function TrustBadges() {
  return (
    <div className="flex flex-row items-center justify-center gap-3">
      {/* زیبال */}
      <a
        href="https://gateway.zibal.ir/trustMe/trademun.ir"
        target="_blank"
        rel="noopener noreferrer"
        title="تأییدیه پرداخت زیبال"
        className="flex h-10 w-16 shrink-0 items-center justify-center rounded-lg border border-white/10 bg-white p-1 transition-transform hover:scale-105 sm:h-14 sm:w-24 sm:rounded-xl"
        >
        <img
          src="/logos/zibal-logo.png"
          alt="زیبال"
          className="max-h-7 max-w-full object-contain sm:max-h-10"
        />
      </a>


      {/* اینماد */}
      <a
        referrerPolicy="origin"
        target="_blank"
        href="https://trustseal.enamad.ir/?id=8340385&Code=jUOINjWjTAjOBPnz52mIxW9RrL578POs"
        title="نماد اعتماد الکترونیکی"
        className="flex h-10 w-16 shrink-0 items-center justify-center rounded-lg border border-white/10 bg-white p-1.5 transition-transform hover:scale-105 sm:h-14 sm:w-24 sm:rounded-xl sm:p-2"
      >
        <img
          referrerPolicy="origin"
          src="https://trustseal.enamad.ir/logo.aspx?id=8340385&Code=jUOINjWjTAjOBPnz52mIxW9RrL578POs"
          alt="نماد اعتماد الکترونیکی"
          style={{ cursor: "pointer" }}
          className="max-h-7 max-w-full object-contain sm:max-h-10"
          {...{ code: "jUOINjWjTAjOBPnz52mIxW9RrL578POs" }}
        />
      </a>

    </div>
  );
}




// ═══════════════════════════════════════════════════════════
// CopyrightInfo
// ═══════════════════════════════════════════════════════════
function CopyrightInfo({ year, version, updateDate }: { year: string; version: string; updateDate: string }) {
  return (
    <div className="flex flex-col items-center gap-1 text-center text-gray-400">
      <span className="text-[10px] sm:text-[11px]">
        طراحی و توسعه: <span className="font-medium text-[#d6ad60]">آسمون</span>
        {" "}| © {year} تریدمون
      </span>

      <span className="text-[8px] text-gray-500" dir="ltr">
        Designed by Asemun · © 2026 Trademun
      </span>

      <div
        className="mt-1 flex flex-wrap items-center justify-center gap-1 border-t border-white/5 px-3 pt-1.5 text-[9px] text-gray-500 sm:text-[10px]"
        dir="rtl"
      >
        <span>
          نسخه نرم‌افزار{" "}
          <span className="font-semibold text-[#d6ad60]" dir="ltr">{version}</span>
        </span>
        <span className="mx-1 text-gray-600">·</span>
        <span>به‌روزرسانی {updateDate}</span>
      </div>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════
// Footer
// ═══════════════════════════════════════════════════════════
export function Footer() {
  const [footerSettings, setFooterSettings] = useState({
    version: DEFAULT_VERSION,
    update_date: DEFAULT_UPDATE_DATE,
  });
  const [showDisclaimer, setShowDisclaimer] = useState(false);
  const [dontShowAgain, setDontShowAgain] = useState(false);

  useEffect(() => {
    let active = true;
    api.get("/admin/footer-settings", { headers: { "Cache-Control": "no-cache" } })
      .then(({ data }) => {
        if (!active) return;
        setFooterSettings({
          version: typeof data?.version === "string" && data.version.trim() ? data.version : DEFAULT_VERSION,
          update_date: typeof data?.update_date === "string" && data.update_date.trim() ? data.update_date : DEFAULT_UPDATE_DATE,
        });
      })
      .catch(() => {
        // Keep the release labels' defaults if the API is temporarily unavailable.
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let timer: number | undefined;
    const syncDisclaimer = () => {
      if (timer) window.clearTimeout(timer);
      setShowDisclaimer(false);
      setDontShowAgain(false);

      const token = getToken();
      const user = getUser();
      if (!token || !user) return;

      const identity = String(user.id ?? user.phone ?? "account");
      const key = `${DISCLAIMER_KEY}:${identity}`;
      if (localStorage.getItem(key) || sessionStorage.getItem(key)) return;
      timer = window.setTimeout(() => setShowDisclaimer(true), 900);
    };

    syncDisclaimer();
    window.addEventListener("trademun-auth-changed", syncDisclaimer);
    window.addEventListener("focus", syncDisclaimer);
    return () => {
      if (timer) window.clearTimeout(timer);
      window.removeEventListener("trademun-auth-changed", syncDisclaimer);
      window.removeEventListener("focus", syncDisclaimer);
    };
  }, []);

  const acceptDisclaimer = () => {
    const user = getUser();
    if (user) {
      const identity = String(user.id ?? user.phone ?? "account");
      const key = `${DISCLAIMER_KEY}:${identity}`;
      if (dontShowAgain) localStorage.setItem(key, "1");
      else sessionStorage.setItem(key, "1");
    }
    setShowDisclaimer(false);
  };

  const year = new Intl.DateTimeFormat("fa-IR", { year: "numeric" }).format(
    new Date()
  );

  return (
    <>
      {/* ═══════════════ هشدار مهم (مودال) ═══════════════ */}
      {showDisclaimer && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center bg-[#051118]/85 p-4 backdrop-blur-sm"
          role="presentation"
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="footer-disclaimer-title"
            className="relative w-full max-w-md rounded-2xl border border-[#d6ad60]/30 bg-[#051118] p-5 shadow-2xl sm:p-6"
          >
            <button
              type="button"
              onClick={acceptDisclaimer}
              aria-label="بستن پنجره"
              className="absolute left-3 top-3 inline-flex h-8 w-8 items-center justify-center rounded-lg text-gray-400 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60]"
            >
              <X className="h-4 w-4" />
            </button>
            <div className="mb-4 flex items-center gap-3 pl-10">
              <div className="rounded-full bg-[#d6ad60]/15 p-2">
                <AlertTriangle className="h-5 w-5 text-[#d6ad60]" />
              </div>
              <h3
                id="footer-disclaimer-title"
                className="text-base font-bold text-white"
              >
                توجه مهم
              </h3>
            </div>

            <div className="space-y-3 text-sm leading-7 text-gray-300">
              <p>
                تریدمون ابزار پایش و تحلیل بازار است و خروجی‌های آن ممکن است با خطا یا تأخیر همراه باشند. هیچ تحلیل یا سیگنالی توصیه قطعی سرمایه‌گذاری یا تضمین سود نیست.
              </p>
              <p>
                پیش از هر معامله، اطلاعات بازار را بررسی کنید، حد ضرر و حجم مناسب را در نظر بگیرید و فقط بر اساس ارزیابی شخصی خود تصمیم بگیرید. مسئولیت تصمیم و نتیجه معامله بر عهده شماست.
              </p>
            </div>

            <label
              htmlFor="dontShowAgain"
              className="mt-4 flex cursor-pointer items-center gap-2 text-[11px] text-gray-400"
            >
              <input
                type="checkbox"
                id="dontShowAgain"
                checked={dontShowAgain}
                onChange={(e) => setDontShowAgain(e.target.checked)}
                className="h-4 w-4 cursor-pointer accent-[#d6ad60]"
              />
              دیگر نمایش داده نشود
            </label>

            <button
              onClick={acceptDisclaimer}
              className="mt-4 w-full rounded-lg bg-[#d6ad60] px-4 py-3 text-sm font-bold text-[#101827] transition-colors hover:bg-[#e2c17e]"
            >
              متوجه شدم
            </button>
          </div>
        </div>
      )}

      {/* ═══════════════ فوتر ═══════════════ */}
      <footer className="tm-glass-footer tm-compact-footer relative isolate mt-6 overflow-hidden border-t">

        <div className="container relative z-10 mx-auto px-3 py-2.5 sm:px-4 sm:py-4 md:py-5">
          {/* ═══════ موبایل ═══════ */}
          <div className="grid w-full grid-cols-4 items-stretch gap-1 text-center md:hidden">
            <Link href="/" className="col-span-4 flex justify-center">
              <AnimatedLogo
                width={100}
                height={58}
                imgWidth={90}
                imgHeight={54}
              />
            </Link>

            <p className="col-span-4 w-full text-center text-[10px] font-medium leading-snug">
              <span className="text-white/90">
                معامله هوشمند، از اینجا شروع می‌شه!
              </span>{" "}
              <span className="text-[#d6ad60]">تریدمون نشه؟</span>
            </p>

            {/* هشت لینک در دو ردیف چهار‌تایی */}
            {quickLinks.map(({ href, label, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                className="flex min-h-[44px] min-w-0 flex-col items-center justify-center gap-0.5 rounded-md border border-white/5 bg-white/[0.03] px-0.5 py-1 text-[8px] leading-3 text-gray-300 transition-colors hover:border-[#d6ad60]/40 hover:bg-[#d6ad60]/5 hover:text-[#d6ad60]"
              >
                <Icon className="h-3 w-3 shrink-0 text-[#d6ad60]/80" />
                <span className="line-clamp-2">{label}</span>
              </Link>
            ))}
            {socialLinks.map(({ href, label, icon: Icon }) => (
              <a
                key={href}
                href={href}
                target="_blank"
                rel="noopener noreferrer"
                className="flex min-h-[44px] min-w-0 flex-col items-center justify-center gap-0.5 rounded-md border border-white/5 bg-white/[0.03] px-0.5 py-1 text-[8px] leading-3 text-gray-300 transition-colors hover:border-[#d6ad60]/40 hover:bg-[#d6ad60]/5 hover:text-[#d6ad60]"
              >
                <Icon className="h-3 w-3 shrink-0 text-[#d6ad60]/80" />
                <span className="line-clamp-2">{label}</span>
              </a>
            ))}

            {/* نمادهای اعتماد */}
            <div className="col-span-4 flex w-full justify-center"><TrustBadges /></div>
          </div>

          {/* ═══════ دسکتاپ ═══════ */}
          <div className="hidden items-start gap-8 md:grid md:grid-cols-12">
            {/* ستون ۱: لوگو و شعار */}
            <div className="col-span-4 flex flex-col items-start gap-1">
              <Link href="/" className="block">
                <AnimatedLogo
                  width={132}
                  height={86}
                  imgWidth={116}
                  imgHeight={76}
                />
              </Link>
              <p className="text-[11px] font-medium leading-7">
                <span className="text-white/90">
                معامله هوشمند، از اینجا شروع می‌شه!
              </span>{" "}
              <span className="text-[#d6ad60]">تریدمون نشه؟</span>
            
              </p>
            </div>

            {/* ستون ۲: دسترسی سریع در دو بخش کنار هم */}
            <div className="col-span-4 grid grid-cols-2 gap-5 pt-3">
              <div className="space-y-3">
                <h4 className="mb-4 text-xs font-bold text-[#d6ad60]">
                  دسترسی سریع
                </h4>
                {quickLinks.slice(0, 3).map(({ href, label, icon: Icon }) => (
                  <Link
                    key={href}
                    href={href}
                    className="flex items-center gap-2 text-[11px] text-gray-300 transition-colors hover:text-[#d6ad60]"
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0 text-[#d6ad60]/70" />
                    <span>{label}</span>
                  </Link>
                ))}
              </div>
              <div className="space-y-3">
                <h4 className="mb-4 text-xs font-bold text-[#d6ad60]">
                  راهنما و ارتباط
                </h4>
                {quickLinks.slice(3, 5).map(({ href, label, icon: Icon }) => (
                  <Link
                    key={href}
                    href={href}
                    className="flex items-center gap-2 text-[11px] text-gray-300 transition-colors hover:text-[#d6ad60]"
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0 text-[#d6ad60]/70" />
                    <span>{label}</span>
                  </Link>
                ))}
              </div>
            </div>

            {/* ستون ۳: کانال‌ها و پشتیبانی */}
            <div className="col-span-2 space-y-3 pt-3">
              <h4 className="mb-4 text-xs font-bold text-[#d6ad60]">
                کانال‌ها و پشتیبانی
              </h4>
              {socialLinks.map(({ href, label, icon: Icon }) => (
                <a
                  key={href}
                  href={href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-2 text-[11px] text-gray-300 transition-colors hover:text-[#d6ad60]"
                >
                  <Icon className="h-3.5 w-3.5 text-[#d6ad60]/70" />
                  <span>کانال {label}</span>
                </a>
              ))}
              <Link
                href="/dashboard/tickets"
                className="flex items-center gap-2 text-[11px] text-gray-300 transition-colors hover:text-[#d6ad60]"
              >
                <Ticket className="h-3.5 w-3.5 text-[#d6ad60]/70" />
                <span>ثبت تیکت پشتیبانی</span>
              </Link>
            </div>

            {/* ستون ۴: نمادهای اعتماد */}
            <div className="col-span-2 flex items-start justify-center pt-4">
              <TrustBadges />
            </div>
          </div>

          {/* کپی‌رایت */}
          <div className="mt-2 border-t border-white/5 pt-2 sm:mt-3 sm:pt-3">
            <CopyrightInfo year={year} version={footerSettings.version} updateDate={footerSettings.update_date} />
          </div>
        </div>
      </footer>
    </>
  );
}