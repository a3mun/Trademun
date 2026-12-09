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
        <svg className="tm-footer-neural" viewBox="0 0 900 500" preserveAspectRatio="none" aria-hidden="true">
          <g className="tm-footer-neural-facets">
            <path d="M35 80 L145 35 L245 100 L135 165 Z" />
            <path d="M145 35 L265 25 L355 95 L245 100 Z" />
            <path d="M245 100 L355 95 L445 45 L535 120 Z" />
            <path d="M355 95 L445 45 L565 35 L535 120 Z" />
            <path d="M535 120 L565 35 L700 70 L650 165 Z" />
            <path d="M650 165 L700 70 L850 120 L770 220 Z" />
            <path d="M35 80 L135 165 L75 285 L20 210 Z" />
            <path d="M135 165 L245 100 L300 235 L185 285 Z" />
            <path d="M245 100 L355 95 L410 225 L300 235 Z" />
            <path d="M355 95 L535 120 L510 260 L410 225 Z" />
            <path d="M535 120 L650 165 L620 290 L510 260 Z" />
            <path d="M650 165 L770 220 L850 120 L875 300 L740 355 Z" />
            <path d="M75 285 L185 285 L235 420 L95 455 Z" />
            <path d="M185 285 L300 235 L365 390 L235 420 Z" />
            <path d="M300 235 L410 225 L475 390 L365 390 Z" />
            <path d="M410 225 L510 260 L620 290 L475 390 Z" />
            <path d="M620 290 L740 355 L875 300 L805 455 L650 430 Z" />
          </g>
          <g className="tm-footer-neural-links">
            <path d="M20 210 L35 80 L145 35 L265 25 L445 45 L565 35 L700 70 L850 120 L875 300 L805 455 L650 430 L475 390 L365 390 L235 420 L95 455 L20 210" />
            <path d="M35 80 L135 165 L245 100 L355 95 L535 120 L650 165 L770 220 L875 300" />
            <path d="M75 285 L185 285 L300 235 L410 225 L510 260 L620 290 L740 355 L805 455" />
            <path d="M135 165 L75 285 L95 455 M245 100 L185 285 L235 420 M355 95 L300 235 L365 390 M445 45 L410 225 L475 390 M535 120 L510 260 L475 390 M650 165 L620 290 L650 430 M770 220 L740 355 L805 455" />
            <path d="M145 35 L135 165 L185 285 M265 25 L245 100 L300 235 M565 35 L535 120 L510 260 M700 70 L650 165 L620 290 M850 120 L770 220 L740 355" />
          </g>
          <g className="tm-footer-neural-pulses">
            <path d="M20 210 L35 80 L145 35 L265 25 L445 45 L565 35 L700 70 L850 120 L875 300" />
            <path d="M35 80 L135 165 L245 100 L355 95 L535 120 L650 165 L770 220 L875 300" />
            <path d="M75 285 L185 285 L300 235 L410 225 L510 260 L620 290 L740 355 L805 455" />
          </g>
          <g className="tm-footer-neural-nodes">
            <circle cx="20" cy="210" r="2"/><circle cx="35" cy="80" r="2.4"/><circle cx="145" cy="35" r="2.2"/>
            <circle cx="135" cy="165" r="2"/><circle cx="265" cy="25" r="2.2"/><circle cx="245" cy="100" r="2.5"/>
            <circle cx="75" cy="285" r="2"/><circle cx="185" cy="285" r="2.2"/><circle cx="355" cy="95" r="2.3"/>
            <circle cx="300" cy="235" r="2"/><circle cx="445" cy="45" r="2.4"/><circle cx="410" cy="225" r="2"/>
            <circle cx="565" cy="35" r="2.2"/><circle cx="535" cy="120" r="2.5"/><circle cx="510" cy="260" r="2"/>
            <circle cx="700" cy="70" r="2.4"/><circle cx="650" cy="165" r="2"/><circle cx="620" cy="290" r="2.4"/>
            <circle cx="850" cy="120" r="2.2"/><circle cx="770" cy="220" r="2"/><circle cx="740" cy="355" r="2.4"/>
            <circle cx="875" cy="300" r="2.2"/><circle cx="805" cy="455" r="2.5"/><circle cx="650" cy="430" r="2"/>
            <circle cx="475" cy="390" r="2.4"/><circle cx="365" cy="390" r="2"/><circle cx="235" cy="420" r="2.4"/>
            <circle cx="95" cy="455" r="2"/>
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