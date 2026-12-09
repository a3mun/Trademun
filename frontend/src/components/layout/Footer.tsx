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
            {/* One active central hexagon. */}
            <g className="tm-footer-core">
              <path d="M600.0 122.0 L624.2 136.0 L624.2 164.0 L600.0 178.0 L575.8 164.0 L575.8 136.0 Z" />
            </g>

            {/* Six gold hexagons form a true honeycomb ring: shared edges, no overlaps. */}
            <g className="tm-footer-ring-gold">
              <path d="M600.0 66.0 L624.2 80.0 L624.2 108.0 L600.0 122.0 L575.8 108.0 L575.8 80.0 Z M648.5 94.0 L672.7 108.0 L672.7 136.0 L648.5 150.0 L624.3 136.0 L624.3 108.0 Z M648.5 150.0 L672.7 164.0 L672.7 192.0 L648.5 206.0 L624.3 192.0 L624.3 164.0 Z M600.0 178.0 L624.2 192.0 L624.2 220.0 L600.0 234.0 L575.8 220.0 L575.8 192.0 Z M551.5 150.0 L575.7 164.0 L575.7 192.0 L551.5 206.0 L527.3 192.0 L527.3 164.0 Z M551.5 94.0 L575.7 108.0 L575.7 136.0 L551.5 150.0 L527.3 136.0 L527.3 108.0 Z" />
            </g>

            {/* Twelve smaller graphite hexagons sit farther out with clear spacing. */}
            <g className="tm-footer-ring-outer">
              <path d="M600.0 18.0 L617.3 28.0 L617.3 48.0 L600.0 58.0 L582.7 48.0 L582.7 28.0 Z M656.0 33.0 L673.3 43.0 L673.3 63.0 L656.0 73.0 L638.7 63.0 L638.7 43.0 Z M697.0 74.0 L714.3 84.0 L714.3 104.0 L697.0 114.0 L679.7 104.0 L679.7 84.0 Z M712.0 130.0 L729.3 140.0 L729.3 160.0 L712.0 170.0 L694.7 160.0 L694.7 140.0 Z M697.0 186.0 L714.3 196.0 L714.3 216.0 L697.0 226.0 L679.7 216.0 L679.7 196.0 Z M656.0 227.0 L673.3 237.0 L673.3 257.0 L656.0 267.0 L638.7 257.0 L638.7 237.0 Z M600.0 242.0 L617.3 252.0 L617.3 272.0 L600.0 282.0 L582.7 272.0 L582.7 252.0 Z M544.0 227.0 L561.3 237.0 L561.3 257.0 L544.0 267.0 L526.7 257.0 L526.7 237.0 Z M503.0 186.0 L520.3 196.0 L520.3 216.0 L503.0 226.0 L485.7 216.0 L485.7 196.0 Z M488.0 130.0 L505.3 140.0 L505.3 160.0 L488.0 170.0 L470.7 160.0 L470.7 140.0 Z M503.0 74.0 L520.3 84.0 L520.3 104.0 L503.0 114.0 L485.7 104.0 L485.7 84.0 Z M544.0 33.0 L561.3 43.0 L561.3 63.0 L544.0 73.0 L526.7 63.0 L526.7 43.0 Z" />
            </g>

            {/* Fine radial links bridge the rings without crossing the hexagon cells. */}
            <g className="tm-footer-neural-links">
              <path d="M600 66 L600 58 M672.7 108 L679.7 104 M672.7 192 L679.7 196 M600 234 L600 242 M527.3 192 L520.3 196 M527.3 108 L520.3 104" />
            </g>

            {/* Signal activity starts in the core and travels into the gold ring. */}
            <path className="tm-footer-neural-pulses" d="M600.0 122.0 L624.2 136.0 L624.2 164.0 L600.0 178.0 L575.8 164.0 L575.8 136.0 Z" />
            <path className="tm-footer-ring-pulses" d="M600.0 66.0 L624.2 80.0 L624.2 108.0 L600.0 122.0 L575.8 108.0 L575.8 80.0 Z M648.5 94.0 L672.7 108.0 L672.7 136.0 L648.5 150.0 L624.3 136.0 L624.3 108.0 Z M648.5 150.0 L672.7 164.0 L672.7 192.0 L648.5 206.0 L624.3 192.0 L624.3 164.0 Z M600.0 178.0 L624.2 192.0 L624.2 220.0 L600.0 234.0 L575.8 220.0 L575.8 192.0 Z M551.5 150.0 L575.7 164.0 L575.7 192.0 L551.5 206.0 L527.3 192.0 L527.3 164.0 Z M551.5 94.0 L575.7 108.0 L575.7 136.0 L551.5 150.0 L527.3 136.0 L527.3 108.0 Z" />

            <g className="tm-footer-neural-nodes">
              <circle cx="600" cy="122" r="2.8" /><circle cx="624.2" cy="136" r="2.3" />
              <circle cx="624.2" cy="164" r="2.3" /><circle cx="600" cy="178" r="2.8" />
              <circle cx="575.8" cy="164" r="2.3" /><circle cx="575.8" cy="136" r="2.3" />
              <circle cx="600" cy="66" r="2" /><circle cx="642.2" cy="80" r="1.8" />
              <circle cx="672.7" cy="108" r="1.8" /><circle cx="672.7" cy="192" r="1.8" />
              <circle cx="642.2" cy="220" r="1.8" /><circle cx="600" cy="234" r="2" />
              <circle cx="557.8" cy="220" r="1.8" /><circle cx="527.3" cy="192" r="1.8" />
              <circle cx="527.3" cy="108" r="1.8" /><circle cx="557.8" cy="80" r="1.8" />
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