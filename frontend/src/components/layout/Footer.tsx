"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import Script from "next/script";
import { AnimatedLogo } from "@/components/ui/animated-logo";
import { getToken, getUser } from "@/lib/auth";
import {
  AlertTriangle,
  Send,
  MessageCircle,
  Info,
  HelpCircle,
  Phone,
  Ticket,
} from "lucide-react";

const VERSION = "V2.1.02";
const UPDATE_DATE = "۱۴۰۵/۰۹/۱۸";
const DISCLAIMER_KEY = "trademun_disclaimer_seen";

const quickLinks = [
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
        className="flex h-14 w-24 shrink-0 items-center justify-center rounded-xl border border-white/10 bg-white p-1 transition-transform hover:scale-105"
        >
        <img
          src="/logos/zibal-logo.png"
          alt="زیبال"
          className="max-h-10 max-w-full object-contain"
        />
      </a>


      {/* اینماد */}
      <a
        referrerPolicy="origin"
        target="_blank"
        href="https://trustseal.enamad.ir/?id=8340385&Code=jUOINjWjTAjOBPnz52mIxW9RrL578POs"
        title="نماد اعتماد الکترونیکی"
        className="flex h-14 w-24 shrink-0 items-center justify-center rounded-xl border border-white/10 bg-white p-2 transition-transform hover:scale-105"
      >
        <img
          referrerPolicy="origin"
          src="https://trustseal.enamad.ir/logo.aspx?id=8340385&Code=jUOINjWjTAjOBPnz52mIxW9RrL578POs"
          alt="نماد اعتماد الکترونیکی"
          style={{ cursor: "pointer" }}
          className="max-h-10 max-w-full object-contain"
          {...{ code: "jUOINjWjTAjOBPnz52mIxW9RrL578POs" }}
        />
      </a>

    </div>
  );
}




// ═══════════════════════════════════════════════════════════
// CopyrightInfo
// ═══════════════════════════════════════════════════════════
function CopyrightInfo({ year }: { year: string }) {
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
          <span className="font-semibold text-[#d6ad60]" dir="ltr">{VERSION}</span>
        </span>
        <span className="mx-1 text-gray-600">·</span>
        <span>به‌روزرسانی {UPDATE_DATE}</span>
      </div>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════
// Footer
// ═══════════════════════════════════════════════════════════
export function Footer() {
  const [showDisclaimer, setShowDisclaimer] = useState(false);
  const [dontShowAgain, setDontShowAgain] = useState(false);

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
            className="w-full max-w-md rounded-2xl border border-[#d6ad60]/30 bg-[#051118] p-5 shadow-2xl sm:p-6"
          >
            <div className="mb-4 flex items-center gap-3">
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
        <svg className="tm-footer-neural" viewBox="0 0 1200 300" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
          <defs>
            <radialGradient id="tm-footer-fade">
              <stop offset="0%" stopColor="white" stopOpacity=".96" />
              <stop offset="34%" stopColor="white" stopOpacity=".72" />
              <stop offset="72%" stopColor="white" stopOpacity=".22" />
              <stop offset="100%" stopColor="black" stopOpacity="0" />
            </radialGradient>
            <mask id="tm-footer-network-mask">
              <rect width="1200" height="300" fill="url(#tm-footer-fade)" />
            </mask>
          </defs>
          <g mask="url(#tm-footer-network-mask)">
            <g className="tm-footer-neural-facets">
              <path d="M600 78 L663 114 L663 186 L600 222 L537 186 L537 114 Z" />
              <path d="M600 105 L639 127.5 L639 172.5 L600 195 L561 172.5 L561 127.5 Z" />
              <path d="M561 127.5 L510 98 L459 127.5 L459 172.5 L561 172.5 Z" />
              <path d="M639 127.5 L690 98 L741 127.5 L741 172.5 L639 172.5 Z" />
              <path d="M600 105 L570 57 L600 27 L630 57 Z" />
              <path d="M600 195 L570 243 L600 273 L630 243 Z" />
              <path d="M459 127.5 L408 98 L357 127.5 L357 172.5 L459 172.5 Z" />
              <path d="M741 127.5 L792 98 L843 127.5 L843 172.5 L741 172.5 Z" />
              <path d="M510 98 L480 57 L510 27 L540 57 Z" />
              <path d="M690 98 L660 57 L690 27 L720 57 Z" />
              <path d="M510 202 L480 243 L510 273 L540 243 Z" />
              <path d="M690 202 L660 243 L690 273 L720 243 Z" />
            </g>
            <g className="tm-footer-neural-links">
              <path d="M600 78 L663 114 L663 186 L600 222 L537 186 L537 114 Z" />
              <path d="M600 78 L600 27 M663 114 L741 127.5 M663 186 L741 172.5 M600 222 L600 273 M537 186 L459 172.5 M537 114 L459 127.5" />
              <path d="M600 105 L639 127.5 L639 172.5 L600 195 L561 172.5 L561 127.5 Z" />
              <path d="M561 127.5 L510 98 L459 127.5 L459 172.5 L561 172.5" />
              <path d="M639 127.5 L690 98 L741 127.5 L741 172.5 L639 172.5" />
              <path d="M600 105 L570 57 L600 27 L630 57 Z M600 195 L570 243 L600 273 L630 243 Z" />
              <path d="M459 127.5 L408 98 L357 127.5 L357 172.5 L459 172.5" />
              <path d="M741 127.5 L792 98 L843 127.5 L843 172.5 L741 172.5" />
              <path d="M510 98 L480 57 L510 27 L540 57 M690 98 L660 57 L690 27 L720 57" />
              <path d="M510 202 L480 243 L510 273 L540 243 M690 202 L660 243 L690 273 L720 243" />
              <path d="M357 127.5 L306 105 L255 135 M843 127.5 L894 105 L945 135" />
              <path d="M408 98 L357 57 L306 75 M792 98 L843 57 L894 75" />
              <path d="M408 202 L357 243 L306 225 M792 202 L843 243 L894 225" />
            </g>
            <path className="tm-footer-neural-pulses" d="M561 127.5 L600 105 L639 127.5 L639 172.5 L600 195 L561 172.5 Z" />
            <g className="tm-footer-neural-nodes">
              <circle cx="600" cy="78" r="2.5" /><circle cx="663" cy="114" r="2.2" />
              <circle cx="663" cy="186" r="2.2" /><circle cx="600" cy="222" r="2.5" />
              <circle cx="537" cy="186" r="2.2" /><circle cx="537" cy="114" r="2.2" />
              <circle cx="600" cy="105" r="2.2" /><circle cx="639" cy="127.5" r="1.9" />
              <circle cx="639" cy="172.5" r="1.9" /><circle cx="600" cy="195" r="2.2" />
              <circle cx="561" cy="172.5" r="1.9" /><circle cx="561" cy="127.5" r="1.9" />
              <circle cx="510" cy="98" r="1.8" /><circle cx="459" cy="127.5" r="1.7" />
              <circle cx="459" cy="172.5" r="1.7" /><circle cx="690" cy="98" r="1.8" />
              <circle cx="741" cy="127.5" r="1.7" /><circle cx="741" cy="172.5" r="1.7" />
              <circle cx="600" cy="27" r="1.6" /><circle cx="600" cy="273" r="1.6" />
              <circle cx="357" cy="127.5" r="1.5" /><circle cx="357" cy="172.5" r="1.5" />
              <circle cx="843" cy="127.5" r="1.5" /><circle cx="843" cy="172.5" r="1.5" />
              <circle cx="255" cy="135" r="1.3" /><circle cx="945" cy="135" r="1.3" />
            </g>
          </g>
        </svg>
        <div className="container relative z-10 mx-auto px-4 py-4 md:py-5">
          {/* ═══════ موبایل ═══════ */}
          <div className="flex flex-col items-center gap-3 text-center md:hidden">
            <Link href="/" className="block">
              <AnimatedLogo
                width={116}
                height={72}
                imgWidth={102}
                imgHeight={64}
              />
            </Link>

            <p className="text-[11px] font-medium leading-relaxed">
              <span className="text-white/90">
                معامله هوشمند، از اینجا شروع می‌شه!
              </span>{" "}
              <span className="text-[#d6ad60]">تریدمون نشه؟</span>
            </p>

            {/* دسترسی سریع */}
            <div className="grid w-full max-w-sm grid-cols-2 gap-2">
              {quickLinks.map(({ href, label, icon: Icon }) => (
                <Link
                  key={href}
                  href={href}
                  className="flex min-h-10 items-center justify-center gap-2 rounded-lg border border-white/5 bg-white/[0.03] px-2 py-2 text-[11px] text-gray-300 transition-colors hover:border-[#d6ad60]/40 hover:bg-[#d6ad60]/5 hover:text-[#d6ad60]"
                >
                  <Icon className="h-3.5 w-3.5 text-[#d6ad60]/80" />
                  {label}
                </Link>
              ))}
            </div>

            {/* شبکه‌های اجتماعی */}
            <div className="flex w-full max-w-sm gap-2">
              {socialLinks.map(({ href, label, icon: Icon }) => (
                <a
                  key={href}
                  href={href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex min-h-10 flex-1 items-center justify-center gap-2 rounded-lg border border-white/5 bg-white/[0.03] px-3 py-2 text-[11px] text-gray-300 transition-colors hover:border-[#d6ad60]/40 hover:bg-[#d6ad60]/5 hover:text-[#d6ad60]"
                >
                  <Icon className="h-3.5 w-3.5 text-[#d6ad60]/80" />
                  {label}
                </a>
              ))}
            </div>

            {/* 🔴 نمادهای اعتماد */}
            <TrustBadges />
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

            {/* ستون ۲: دسترسی سریع */}
            <div className="col-span-3 space-y-3 pt-3">
              <h4 className="mb-4 text-xs font-bold text-[#d6ad60]">
                دسترسی سریع
              </h4>
              {quickLinks.slice(0, 3).map(({ href, label, icon: Icon }) => (
                <Link
                  key={href}
                  href={href}
                  className="flex items-center gap-2 text-[11px] text-gray-300 transition-colors hover:text-[#d6ad60]"
                >
                  <Icon className="h-3.5 w-3.5 text-[#d6ad60]/70" />
                  <span>{label}</span>
                </Link>
              ))}
            </div>

            {/* ستون ۳: کانال‌ها و پشتیبانی */}
            <div className="col-span-3 space-y-3 pt-3">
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
                <span>پشتیبانی (تیکت)</span>
              </Link>
            </div>

            {/* ستون ۴: نمادهای اعتماد */}
            <div className="col-span-2 flex items-start justify-center pt-4">
              <TrustBadges />
            </div>
          </div>

          {/* کپی‌رایت */}
          <div className="mt-3 border-t border-white/5 pt-3">
            <CopyrightInfo year={year} />
          </div>
        </div>
      </footer>
    </>
  );
}