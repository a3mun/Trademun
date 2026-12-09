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
              <stop offset="0%" stopColor="white" stopOpacity=".72" />
              <stop offset="48%" stopColor="white" stopOpacity=".46" />
              <stop offset="82%" stopColor="white" stopOpacity=".14" />
              <stop offset="100%" stopColor="black" stopOpacity="0" />
            </radialGradient>
            <mask id="tm-footer-network-mask">
              <rect width="1200" height="300" fill="url(#tm-footer-fade)" />
            </mask>
          </defs>
          <g className="tm-footer-brain-field" mask="url(#tm-footer-network-mask)">
            {/* Symmetrical, orderly neural web: warm core fading into quiet outer branches. */}
            <g className="tm-footer-zone-outer">
              <path d="M600 150 C565 130 540 112 510 94 C482 77 454 82 426 98 M600 150 C565 170 540 188 510 206 C482 223 454 218 426 202" />
              <path d="M600 150 C635 130 660 112 690 94 C718 77 746 82 774 98 M600 150 C635 170 660 188 690 206 C718 223 746 218 774 202" />
              <path d="M510 94 C488 112 480 132 462 150 C480 168 488 188 510 206 M690 94 C712 112 720 132 738 150 C720 168 712 188 690 206" />
              <path d="M426 98 C442 116 442 134 462 150 C442 166 442 184 426 202 M774 98 C758 116 758 134 738 150 C758 166 758 184 774 202" />
            </g>
            <g className="tm-footer-zone-mid">
              <path d="M600 150 C570 126 548 108 526 92 C505 77 486 82 470 96 M600 150 C570 174 548 192 526 208 C505 223 486 218 470 204" />
              <path d="M600 150 C630 126 652 108 674 92 C695 77 714 82 730 96 M600 150 C630 174 652 192 674 208 C695 223 714 218 730 204" />
              <path d="M526 92 C518 112 516 132 500 150 C516 168 518 188 526 208 M674 92 C682 112 684 132 700 150 C684 168 682 188 674 208" />
              <path d="M470 96 C488 112 486 132 500 150 C486 168 488 188 470 204 M730 96 C712 112 714 132 700 150 C714 168 712 188 730 204" />
            </g>
            <g className="tm-footer-zone-gold">
              <path d="M600 150 C580 132 570 116 560 102 C548 88 532 91 526 104 M600 150 C580 168 570 184 560 198 C548 212 532 209 526 196" />
              <path d="M600 150 C620 132 630 116 640 102 C652 88 668 91 674 104 M600 150 C620 168 630 184 640 198 C652 212 668 209 674 196" />
              <path d="M560 102 C552 120 552 136 540 150 C552 164 552 180 560 198 M640 102 C648 120 648 136 660 150 C648 164 648 180 640 198" />
              <path d="M526 104 C538 120 532 136 540 150 C532 164 538 180 526 196 M674 104 C662 120 668 136 660 150 C668 164 662 180 674 196" />
            </g>
            <g className="tm-footer-zone-core">
              <path d="M600 150 C586 139 582 126 580 116 C578 105 590 98 600 94 C610 98 622 105 620 116 C618 126 614 139 600 150 Z" />
              <path d="M600 150 C586 161 582 174 580 184 C578 195 590 202 600 206 C610 202 622 195 620 184 C618 174 614 161 600 150 Z" />
              <path d="M580 116 C588 128 588 139 600 150 C612 139 612 128 620 116 M580 184 C588 172 588 161 600 150 C612 161 612 172 620 184" />
              <path d="M600 94 C594 112 594 132 600 150 C606 132 606 112 600 94 M600 206 C594 188 594 168 600 150 C606 168 606 188 600 206" />
            </g>
            <g className="tm-footer-zone-nodes">
              <circle cx="600" cy="150" r="4.2" />
              <circle cx="580" cy="116" r="2.8" /><circle cx="620" cy="116" r="2.8" />
              <circle cx="580" cy="184" r="2.8" /><circle cx="620" cy="184" r="2.8" />
              <circle cx="560" cy="102" r="2.5" /><circle cx="640" cy="102" r="2.5" />
              <circle cx="560" cy="198" r="2.5" /><circle cx="640" cy="198" r="2.5" />
              <circle cx="526" cy="104" r="2.2" /><circle cx="674" cy="104" r="2.2" />
              <circle cx="526" cy="196" r="2.2" /><circle cx="674" cy="196" r="2.2" />
              <circle cx="500" cy="150" r="2" /><circle cx="700" cy="150" r="2" />
              <circle cx="470" cy="96" r="1.7" /><circle cx="730" cy="96" r="1.7" />
              <circle cx="470" cy="204" r="1.7" /><circle cx="730" cy="204" r="1.7" />
              <circle cx="426" cy="98" r="1.4" /><circle cx="774" cy="98" r="1.4" />
              <circle cx="426" cy="202" r="1.4" /><circle cx="774" cy="202" r="1.4" />
            </g>
            <g className="tm-footer-brain-signals">
              <path d="M470 96 C488 112 486 132 500 150 C516 168 518 188 526 208 C548 192 570 174 600 150 C630 126 652 108 674 92" />
              <path d="M470 204 C488 188 486 168 500 150 C516 132 518 112 526 92 C548 108 570 126 600 150 C630 174 652 192 674 208" />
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