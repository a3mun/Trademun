import Image from "next/image";
import Link from "next/link";
import { ThemeToggle } from "@/components/layout/ThemeToggle";

const NAV_LINKS = [
  { href: "/", label: "صفحه اصلی" },
  { href: "/blog", label: "بلاگ" },
  { href: "/trading-bot", label: "ربات معامله‌گر" },
  { href: "/subscription", label: "اشتراک‌ها" },
  { href: "/faq", label: "سوالات متداول" },
] as const;

const FOOTER_LINKS = [
  { href: "/", label: "صفحه اصلی" },
  { href: "/blog", label: "بلاگ تریدمون" },
  { href: "/trading-bot", label: "ربات معامله‌گر" },
  { href: "/subscription", label: "اشتراک‌ها" },
  { href: "/about", label: "درباره ما" },
  { href: "/faq", label: "سوالات متداول" },
  { href: "/contact", label: "تماس با ما" },
  { href: "/extension/guide", label: "افزونه راهنمای جهت بازار" },
] as const;

export function BlogHeader() {
  return (
    <header
      dir="rtl"
      className="tm-blog-header sticky top-0 z-40 border-b border-slate-200/80 bg-[#f8f6f2]/95 backdrop-blur"
    >
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <Link
          href="/"
          className="flex shrink-0 items-center gap-2.5 text-[#0f172a] transition-opacity hover:opacity-85"
        >
          <Image
            src="/icon-192.png"
            alt="لوگوی تریدمون"
            width={36}
            height={36}
            className="h-9 w-9 rounded-xl object-contain"
          />
          <span className="flex items-center gap-2">
            <span className="text-lg font-extrabold tracking-tight text-[#0f172a]">
              تریدمون
            </span>
            <span className="rounded-md border border-[#d6ad60]/40 bg-[#d6ad60]/15 px-2 py-0.5 text-[11px] font-bold text-[#8a6a28]">
              بلاگ
            </span>
          </span>
        </Link>

        <nav
          aria-label="منوی اصلی"
          className="hidden items-center gap-1 md:flex"
        >
          {NAV_LINKS.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="rounded-lg px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-white hover:text-[#0f172a]"
            >
              {item.label}
            </Link>
          ))}
        </nav>
        <div className="flex shrink-0 items-center gap-2">
         <ThemeToggle /> 
        <Link
          href="/login"
          className="hidden sm:inline-flex shrink-0 rounded-xl bg-[#0f172a] px-3.5 py-2 text-xs font-bold text-[#d6ad60] transition-colors hover:bg-slate-800 sm:px-4 sm:text-sm"
        >
          ورود به تریدمون
        </Link> </div>
      </div>

      <nav
        aria-label="منوی موبایل"
        className="flex items-center gap-4 overflow-x-auto border-t border-slate-200/70 bg-[#f8f6f2] px-4 pb-2.5 pt-1 text-sm whitespace-nowrap [scrollbar-width:none] [&::-webkit-scrollbar]:hidden md:hidden"
      >
        {NAV_LINKS.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className="shrink-0 whitespace-nowrap rounded-lg px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-white hover:text-[#0f172a]"
          >
            {item.label}
          </Link>
        ))}
      </nav>
    </header>
  );
}

export function BlogFooter() {
  return (
    <footer
      dir="rtl"
      className="border-t border-slate-200 bg-white text-slate-700"
    >
      <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
        <div className="grid gap-8 md:grid-cols-12">
          <div className="space-y-3 md:col-span-5">
            <Link
              href="/"
              className="inline-flex items-center gap-2.5 text-[#0f172a]"
            >
              <Image
                src="/icon-192.png"
                alt="لوگوی تریدمون"
                width={40}
                height={40}
                className="h-10 w-10 rounded-xl object-contain"
              />
              <span className="text-xl font-extrabold tracking-tight text-[#0f172a]">
                تریدمون
              </span>
            </Link>
            <p className="max-w-sm text-sm leading-relaxed text-slate-600">
                       پلتفرم تحلیل هوشمند بازارهای مالی، مدیریت ریسک و ربات معامله‌گر
            </p>
            <p className="text-xs font-medium text-[#8a6a28]">معامله هوشمند، از اینجا شروع می‌شه!</p>
          </div>

          <div className="md:col-span-4">
            <h2 className="mb-3 text-sm font-bold text-[#0f172a]">
              دسترسی سریع
            </h2>
            <ul className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
              {FOOTER_LINKS.map((item) => (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    className="text-slate-600 transition-colors hover:text-[#0f172a]"
                  >
                    {item.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          <div className="md:col-span-3">
            <div className="rounded-2xl border border-[#d6ad60]/30 bg-[#f8f6f2] p-4">
              <p className="mb-1.5 text-xs font-bold text-[#8a6a28]">
                سلب مسئولیت آموزشی
              </p>
              <p className="text-xs leading-relaxed text-slate-600">
                محتوای بلاگ صرفاً آموزشی است و تضمین سود یا توصیه قطعی خرید و
                فروش محسوب نمی‌شود.
              </p>
            </div>
          </div>
        </div>

        <div className="mt-8 border-t border-slate-200 pt-5 text-center text-xs text-slate-500">
         <p>طراحی و توسعه: آسمون | © ۱۴۰۵ تریدمون</p>
          <p className="mt-1" dir="ltr">Designed by Asemun · © 2026 Trademun</p>
        </div>
      </div>
    </footer>
  );
}
