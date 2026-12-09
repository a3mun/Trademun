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
        <svg className="tm-footer-neural" viewBox="0 0 1200 300" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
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
            {/* Core: one clear hexagonal neuron with a visible signal path. */}
            <g className="tm-footer-core">
              <path d="M600 118 L628 134 L628 166 L600 182 L572 166 L572 134 Z" />
            </g>

            {/* First ring: six separate gold hexagons, edge-to-edge without overlap. */}
            <g className="tm-footer-ring-gold">
              <path d="M600 70 L628 86 L628 118 L600 134 L572 118 L572 86 Z" />
              <path d="M642 94 L670 110 L670 142 L642 158 L614 142 L614 110 Z" />
              <path d="M642 142 L670 158 L670 190 L642 206 L614 190 L614 158 Z" />
              <path d="M600 166 L628 182 L628 214 L600 230 L572 214 L572 182 Z" />
              <path d="M558 142 L586 158 L586 190 L558 206 L530 190 L530 158 Z" />
              <path d="M558 94 L586 110 L586 142 L558 158 L530 142 L530 110 Z" />
            </g>

            {/* Second ring: smaller, pale graphite hexagons with progressively softer edges. */}
            <g className="tm-footer-ring-outer">
              <path d="M600 22 L620 33.5 L620 56.5 L600 68 L580 56.5 L580 33.5 Z" />
              <path d="M684 46 L704 57.5 L704 80.5 L684 92 L664 80.5 L664 57.5 Z" />
              <path d="M726 94 L746 105.5 L746 128.5 L726 140 L706 128.5 L706 105.5 Z" />
              <path d="M726 142 L746 153.5 L746 176.5 L726 188 L706 176.5 L706 153.5 Z" />
              <path d="M684 190 L704 201.5 L704 224.5 L684 236 L664 224.5 L664 201.5 Z" />
              <path d="M600 214 L620 225.5 L620 248.5 L600 260 L580 248.5 L580 225.5 Z" />
              <path d="M516 190 L536 201.5 L536 224.5 L516 236 L496 224.5 L496 201.5 Z" />
              <path d="M474 142 L494 153.5 L494 176.5 L474 188 L454 176.5 L454 153.5 Z" />
              <path d="M474 94 L494 105.5 L494 128.5 L474 140 L454 128.5 L454 105.5 Z" />
              <path d="M516 46 L536 57.5 L536 80.5 L516 92 L496 80.5 L496 57.5 Z" />
              <path d="M642 46 L662 57.5 L662 80.5 L642 92 L622 80.5 L622 57.5 Z" />
              <path d="M558 214 L578 225.5 L578 248.5 L558 260 L538 248.5 L538 225.5 Z" />
            </g>

            {/* Connections are independent of cell outlines, so no doubled or crossed hexagons. */}
            <g className="tm-footer-neural-links">
              <path d="M600 118 L600 102 M628 134 L642 126 M628 166 L642 174 M600 182 L600 198 M572 166 L558 174 M572 134 L558 126" />
              <path d="M600 70 L600 22 M670 110 L684 92 M670 190 L684 190 M600 230 L600 260 M530 190 L516 190 M530 110 L516 92" />
              <path d="M642 94 L684 46 M642 206 L684 236 M558 206 L516 236 M558 94 L516 46 M726 118 L790 118 M726 164 L790 164 M474 118 L410 118 M474 164 L410 164" />
            </g>

            {/* Animated electrical flow remains concentrated in the core and first ring. */}
            <path className="tm-footer-neural-pulses" d="M600 118 L628 134 L628 166 L600 182 L572 166 L572 134 Z" />
            <path className="tm-footer-ring-pulses" d="M600 70 L628 86 L628 118 L600 134 L572 118 L572 86 Z M642 94 L670 110 L670 142 L642 158 L614 142 L614 110 Z" />

            <g className="tm-footer-neural-nodes">
              <circle cx="600" cy="118" r="2.8" /><circle cx="628" cy="134" r="2.3" />
              <circle cx="628" cy="166" r="2.3" /><circle cx="600" cy="182" r="2.8" />
              <circle cx="572" cy="166" r="2.3" /><circle cx="572" cy="134" r="2.3" />
              <circle cx="600" cy="70" r="2.2" /><circle cx="642" cy="94" r="2" />
              <circle cx="642" cy="142" r="2" /><circle cx="600" cy="166" r="2.2" />
              <circle cx="558" cy="142" r="2" /><circle cx="558" cy="94" r="2" />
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