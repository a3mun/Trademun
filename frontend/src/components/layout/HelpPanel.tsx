
"use client";

import { useState } from "react";
import {
  HelpCircle,
  Zap,
  BarChart3,
  Shield,
  Sparkles,
  Layers,
  AlertTriangle,
  TrendingUp,
  Brain,
  Target,
  Filter,
  CheckCircle2,
  Globe,
  ChevronDown,
  BookOpen,
  Coins,
  CalendarDays,
  Calculator,
} from "lucide-react";
import {
  Sheet,
  SheetContent,
  SheetTrigger,
} from "@/components/ui/sheet";

// ═══════════════════════════════════════════════════════════
// ساختار بخش‌های راهنما
// ═══════════════════════════════════════════════════════════

const GOLD = "h-4 w-4 text-[#d6ad60]";

const SECTIONS = [
  {
    icon: <Zap className={GOLD} />,
    title: "شروع سریع",
    content: [
      "نماد را انتخاب کنید و منبع داده، تایم‌فریم و استراتژی را مشخص کنید.",
      "پس از دریافت داده، کارت سیگنال و جدول تایم‌فریم‌ها را بررسی کنید.",
      "برای دسترسی سریع به نمادهای موردعلاقه، ستاره واچ‌لیست را فعال کنید.",
    ],
  },
  {
    icon: <Coins className={GOLD} />,
    title: "بازارها و منابع داده",
    content: [
      "رمزارز: نوبیتکس، بیت‌پین و والکس برای تحلیل؛ تبدیل برای قیمت و عمق بازار.",
      "فارکس و کالا: داده‌های منبع Biquote؛ بورس تهران: نمادهای پشتیبانی‌شده در TSETMC.",
      "قیمت منابع مختلف ممکن است به‌دلیل تفاوت نقدینگی و زمان دریافت یکسان نباشد.",
    ],
  },
  {
    icon: <TrendingUp className={GOLD} />,
    title: "استراتژی و تایم‌فریم",
    content: [
      "اسکالپ برای نوسان‌های کوتاه‌مدت، سوئینگ برای بازه میان‌مدت و پوزیشن برای روندهای بلندمدت‌تر است.",
      "تایم‌فریم را متناسب با استراتژی انتخاب کنید؛ ترکیب نامتناسب می‌تواند برداشت نادرستی ایجاد کند.",
      "هیچ استراتژی یا تایم‌فریمی به‌تنهایی نتیجه معامله را تضمین نمی‌کند.",
    ],
  },
  {
    icon: <Target className={GOLD} />,
    title: "خواندن سیگنال",
    content: [
      "جهت سیگنال، قیمت ورود، حد ضرر و اهداف را همراه با وضعیت داده‌ها بررسی کنید.",
      "سطوح اطمینان: خنثی ۰–۲۴، ضعیف ۲۵–۴۹، معمولی ۵۰–۶۹، قوی ۷۰–۸۴ و طلایی ۸۵–۱۰۰.",
      "«دور» و «در حال تشکیل» وضعیت آمادگی سیگنال‌اند، نه سطح عددی اطمینان.",
      "اطمینان الگوریتمی احتمال موفقیت قطعی یا تضمین سود نیست.",
    ],
  },
  {
    icon: <Shield className={GOLD} />,
    title: "مدیریت ریسک",
    content: [
      "پیش از ورود، حد ضرر و میزان زیان قابل‌تحمل را مشخص کنید.",
      "حجم معامله را با سرمایه و درصد ریسک هماهنگ کنید؛ در معاملات اهرمی، اهرم ریسک واقعی را حذف نمی‌کند.",
      "در زمان نوسان شدید یا انتشار خبر مهم، از تصمیم‌گیری عجولانه خودداری کنید.",
    ],
  },
  {
    icon: <Brain className={GOLD} />,
    title: "موتور تحلیل و شاخص‌ها",
    content: [
      "موتور تحلیل ۲۵ شاخص را در پنج گروه مومنتوم، روند، نوسان، حجم و ساختار بررسی می‌کند.",
      "وزن گروه‌ها با توجه به استراتژی و شرایط بازار تغییر می‌کند؛ همه شاخص‌ها در تمام نمادها فعال نیستند.",
      "چک‌لیست، تحلیل تکنیکال و مشاور هوشمند برای مشاهده جزئیات بیشتر در دسترس‌اند.",
    ],
    indicatorGroups: [
      { name: "مومنتوم", icon: "↗", indicators: ["RSI", "Stochastic", "Williams %R", "CCI", "ROC"] },
      { name: "روند", icon: "⌁", indicators: ["EMA 200", "MACD", "ADX", "Supertrend", "Ichimoku"] },
      { name: "نوسان", icon: "≈", indicators: ["Bollinger", "ATR", "Keltner", "Donchian", "StdDev"] },
      { name: "حجم", icon: "▥", indicators: ["OBV", "CVD", "Delta", "CMF", "MFI", "Absorption"] },
      { name: "ساختار", icon: "⌗", indicators: ["Pivot Points", "Swing High/Low", "Fibonacci", "Support / Resistance"] },
    ],
  },
  {
    icon: <BookOpen className={GOLD} />,
    title: "ابزارهای تکمیلی",
    content: [
      "عمق بازار، حمایت و مقاومت و شاخص ترس و طمع برای شناخت بهتر وضعیت بازار هستند.",
      "اسکنر فرصت‌ها نمادهای واجد شرایط را بررسی می‌کند و به اشتراک فعال نیاز دارد.",
      "ماشین‌حساب مدیریت سرمایه و مقایسه قیمت صرافی‌ها پس از ورود به حساب قابل استفاده‌اند.",
      "تقویم اقتصادی برای اطلاع از رویدادهاست و به‌تنهایی سیگنال خرید یا فروش صادر نمی‌کند.",
    ],
  },
];

// ═══════════════════════════════════════════════════════════
// محتوای راهنما برای BottomNav موبایل
// ═══════════════════════════════════════════════════════════

export function HelpContent() {
  return (
    <div className="space-y-4">
      <div className="text-center">
        <h2 className="text-lg font-bold text-[#d6ad60] font-display">
          راهنمای تریدمون
        </h2>
        <p className="text-xs text-muted-foreground mt-1">
          راهنمای کوتاه امکانات و نحوه استفاده
        </p>
      </div>

      <div className="space-y-3">
        {SECTIONS.map((section, idx) => (
          <HelpSection
            key={section.title}
            section={section}
            defaultOpen={idx === 0}
          />
        ))}
      </div>

      <div className="rounded-lg border border-[#d6ad60]/20 bg-[#d6ad60]/5 p-3 text-center">
        <p className="text-xs text-muted-foreground">
          تریدمون | معامله هوشمند از اینجا شروع می‌شه!
        </p>
        <p className="mt-1 text-[10px] text-muted-foreground/70 leading-relaxed">
          ⚠️ تریدمون ابزار تحلیل داده‌های بازار و ارائه اطلاعات و سیگنال‌های
          کمکیه. خروجی تحلیل‌ها قطعی نیست و تضمینی برای سودآوری وجود نداره.
          مسئولیت بررسی شرایط، تصمیم‌گیری و نتایج معاملات بر عهده کاربره.
        </p>
      </div>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════
// HelpSection — بخش کشویی
// ═══════════════════════════════════════════════════════════

function HelpSection({
  section,
  defaultOpen = false,
}: {
  section: {
    icon: React.ReactNode;
    title: string;
    content: string[];
    indicatorGroups?: Array<{
      name: string;
      icon: string;
      indicators: string[];
    }>;
  };
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);

  return (
    <div className="rounded-lg border border-white/5 bg-[#051118] overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center justify-between gap-2 p-3 text-right transition-colors hover:bg-[#d6ad60]/5"
        aria-expanded={open}
      >
        <div className="flex items-center gap-2 min-w-0 flex-1">
          {section.icon}
          <h3 className="text-sm font-bold truncate text-gray-200">
            {section.title}
          </h3>
        </div>

        <ChevronDown
          className={`h-4 w-4 shrink-0 transition-transform ${
            open ? "rotate-180 text-[#d6ad60]" : "text-gray-500"
          }`}
        />
      </button>

      {open && (
        <div className="px-3 pb-3 space-y-3 border-t border-white/5 pt-3">
          {section.indicatorGroups?.map((group) => (
            <div key={group.name} className="space-y-1.5">
              <div className="flex items-center gap-1.5">
                <span className="text-[11px]">{group.icon}</span>
                <span className="text-xs font-bold text-gray-200">
                  {group.name}
                </span>
                <span className="num text-[8.5px] text-gray-500">
                  ({group.indicators.length})
                </span>
              </div>

              <div className="flex flex-wrap gap-1">
                {group.indicators.map((ind) => (
                  <span
                    key={ind}
                    className="inline-flex items-center rounded-md border border-[#d6ad60]/20 bg-[#d6ad60]/5 px-1.5 py-0.5 text-[10px] font-medium text-[#d6ad60]/90"
                  >
                    {ind}
                  </span>
                ))}
              </div>
            </div>
          ))}

          {section.content.length > 0 && (
            <ul className="space-y-1.5 pt-1 text-xs text-gray-300 list-disc pr-4">
              {section.content.map((item, i) => (
                <li key={i} className="leading-6">
                  {item}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════
// HelpPanel — برای دسکتاپ (Sheet کنار صفحه)
// ═══════════════════════════════════════════════════════════

export function HelpPanel() {
  const [open, setOpen] = useState(false);

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger className="flex items-center justify-center gap-1.5 h-9 rounded-xl border border-white/5 bg-white/5 text-xs font-medium text-gray-300 transition-all duration-200 hover:bg-white/10 hover:border-white/10 hover:text-white px-3">
        <HelpCircle className="h-3.5 w-3.5 text-[#d6ad60]/80" />
        <span>راهنما</span>
      </SheetTrigger>

      <SheetContent
        side="left"
        className="w-full max-w-md overflow-y-auto sm:w-96 bg-[#030712] border-white/10"
      >
        <div className="mt-6">
          <HelpContent />
        </div>
      </SheetContent>
    </Sheet>
  );
}
