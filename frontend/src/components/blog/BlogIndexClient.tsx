"use client";

import { useState } from "react";
import Link from "next/link";
import type { BlogPost } from "@/lib/blogPosts";
import BlogIllustration from "@/components/blog/BlogIllustration";

interface BlogIndexClientProps {
  posts: BlogPost[];
  categories: readonly string[];
}

const ALL_CATEGORY = "همه مقالات";

export default function BlogIndexClient({
  posts,
  categories,
}: BlogIndexClientProps) {
  const [selectedCategory, setSelectedCategory] = useState<string>(ALL_CATEGORY);

  const filterItems = [ALL_CATEGORY, ...categories];
  const isShowingAll = selectedCategory === ALL_CATEGORY;

  const filteredPosts = isShowingAll
    ? posts
    : posts.filter((post) => post.category === selectedCategory);

  const featuredPost = isShowingAll ? filteredPosts[0] : undefined;
  const gridPosts = isShowingAll ? filteredPosts.slice(1) : filteredPosts;

  return (
    <div dir="rtl" className="min-h-screen bg-[#f8f6f2] text-slate-900">
      <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-12 lg:py-14">
        <header className="mb-8 sm:mb-10">
          <div className="mb-5 flex items-center justify-between gap-4">
            <Link
              href="/"
              className="inline-flex items-center gap-2 rounded-full border border-slate-200/80 bg-white px-4 py-2 text-xs font-medium text-slate-700 shadow-sm transition-colors hover:border-[#d6ad60] hover:text-[#0f172a]"
            >
              <span aria-hidden="true">→</span>
              <span>بازگشت به صفحه اصلی</span>
            </Link>
            <span className="text-xs font-medium text-slate-500 tabular-nums">
              <span dir="ltr">{filteredPosts.length}</span> مقاله آموزشی
            </span>
          </div>

          <div className="rounded-2xl border border-slate-200/80 bg-white px-6 py-8 shadow-sm sm:px-10 sm:py-10">
            <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-[#d6ad60]/40 bg-[#f8f6f2] px-3 py-1 text-xs font-semibold text-[#0f172a]">
              <span className="h-1.5 w-1.5 rounded-full bg-[#d6ad60]" aria-hidden="true" />
              <span>مرجع آموزش و تحلیل تریدمون</span>
            </div>
            <h1 className="text-3xl font-extrabold tracking-tight text-[#0f172a] sm:text-4xl">
              بلاگ تریدمون
            </h1>
            <p className="mt-3 max-w-3xl text-sm leading-7 text-slate-600 sm:text-base sm:leading-8">
              مجموعه‌ای کاربردی از راهنماهای تحلیل تکنیکال، مدیریت ریسک، روانشناسی معامله‌گری، کار با نوبیتکس و ربات نیمه‌خودکار و بررسی تحلیلی بازارهای کریپتو، فارکس و بورس تهران.
            </p>
          </div>
        </header>

        <nav
          aria-label="فیلتر دسته‌بندی مقالات"
          className="mb-8 flex flex-wrap items-center gap-2"
        >
          {filterItems.map((category) => {
            const active = selectedCategory === category;
            return (
              <button
                key={category}
                type="button"
                onClick={() => setSelectedCategory(category)}
                aria-pressed={active}
                className={
                  active
                    ? "rounded-full border border-[#0f172a] bg-[#0f172a] px-4 py-2 text-xs font-semibold text-[#f8f6f2] shadow-sm transition-colors sm:text-sm"
                    : "rounded-full border border-slate-200/80 bg-white px-4 py-2 text-xs font-medium text-slate-700 transition-colors hover:border-[#d6ad60] hover:text-[#0f172a] sm:text-sm"
                }
              >
                {active && (
                  <span
                    className="ml-1.5 inline-block h-1.5 w-1.5 rounded-full bg-[#d6ad60] align-middle"
                    aria-hidden="true"
                  />
                )}
                {category}
              </button>
            );
          })}
        </nav>

        {featuredPost && (
          <section aria-label="مقاله ویژه" className="mb-10">
            <article className="grid grid-cols-1 items-center gap-6 overflow-hidden rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm transition-shadow hover:shadow-md lg:grid-cols-12 lg:gap-8 lg:p-7">
              <div className="lg:col-span-6">
                <Link href={`/blog/${featuredPost.slug}`} className="block">
                  <BlogIllustration
                    variant={featuredPost.svgVariant}
                    title={featuredPost.title}
                    className="w-full rounded-xl border border-slate-200/80"
                  />
                </Link>
              </div>
              <div className="flex flex-col justify-between lg:col-span-6">
                <div>
                  <div className="mb-3 flex flex-wrap items-center gap-2.5">
                    <span className="inline-flex items-center rounded-full border border-[#d6ad60]/50 bg-[#f8f6f2] px-3 py-1 text-xs font-semibold text-[#0f172a]">
                      مقاله ویژه
                    </span>
                    <span className="inline-flex items-center rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
                      {featuredPost.category}
                    </span>
                  </div>
                  <h2 className="text-xl font-bold leading-snug text-[#0f172a] sm:text-2xl">
                    <Link
                      href={`/blog/${featuredPost.slug}`}
                      className="transition-colors hover:text-[#8a6a2a]"
                    >
                      {featuredPost.title}
                    </Link>
                  </h2>
                  <p className="mt-3 text-sm leading-7 text-slate-600 sm:text-[15px]">
                    {featuredPost.excerpt}
                  </p>
                </div>
                <div className="mt-6 flex flex-wrap items-center justify-between gap-4 border-t border-slate-100 pt-4">
                  <div className="flex items-center gap-4 text-xs text-slate-500 tabular-nums">
                    <span>
                      زمان مطالعه:{" "}
                      <span dir="ltr" className="font-semibold text-slate-700">
                        {featuredPost.readingTimeMinutes}
                      </span>{" "}
                      دقیقه
                    </span>
                    <span aria-hidden="true" className="text-slate-300">
                      |
                    </span>
                    <time dateTime={featuredPost.publishedAt} dir="ltr">
                      {featuredPost.publishedAt}
                    </time>
                  </div>
                  <Link
                    href={`/blog/${featuredPost.slug}`}
                    className="inline-flex items-center gap-2 rounded-xl bg-[#0f172a] px-5 py-2.5 text-xs font-semibold text-[#f8f6f2] transition-colors hover:bg-slate-800 sm:text-sm"
                  >
                    <span>مطالعه مقاله</span>
                    <span aria-hidden="true" className="text-[#d6ad60]">
                      ←
                    </span>
                  </Link>
                </div>
              </div>
            </article>
          </section>
        )}

        <section aria-label="فهرست مقالات">
          {gridPosts.length === 0 ? (
            <div className="rounded-2xl border border-slate-200/80 bg-white p-10 text-center text-sm text-slate-600">
              مقاله‌ای در این دسته‌بندی یافت نشد.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
              {gridPosts.map((post) => (
                <article
                  key={post.slug}
                  className="flex h-full flex-col overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm transition-shadow hover:shadow-md"
                >
                  <Link href={`/blog/${post.slug}`} className="block p-3 pb-0">
                    <BlogIllustration
                      variant={post.svgVariant}
                      title={post.title}
                      className="w-full rounded-xl border border-slate-200/80"
                    />
                  </Link>
                  <div className="flex flex-1 flex-col p-5">
                    <div className="mb-2.5 flex items-center justify-between gap-2">
                      <span className="inline-flex items-center rounded-full bg-[#f8f6f2] px-2.5 py-1 text-[11px] font-semibold text-[#0f172a] ring-1 ring-[#d6ad60]/35">
                        {post.category}
                      </span>
                      <time
                        dateTime={post.publishedAt}
                        dir="ltr"
                        className="text-[11px] text-slate-500 tabular-nums"
                      >
                        {post.publishedAt}
                      </time>
                    </div>
                    <h2 className="text-base font-bold leading-7 text-[#0f172a]">
                      <Link
                        href={`/blog/${post.slug}`}
                        className="transition-colors hover:text-[#8a6a2a]"
                      >
                        {post.title}
                      </Link>
                    </h2>
                    <p className="mt-2 line-clamp-3 flex-1 text-xs leading-6 text-slate-600 sm:text-sm">
                      {post.excerpt}
                    </p>
                    <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-xs">
                      <span className="text-slate-500 tabular-nums">
                        <span dir="ltr">{post.readingTimeMinutes}</span> دقیقه
                      </span>
                      <Link
                        href={`/blog/${post.slug}`}
                        className="inline-flex items-center gap-1 font-semibold text-[#0f172a] transition-colors hover:text-[#8a6a2a]"
                      >
                        <span>مطالعه مقاله</span>
                        <span aria-hidden="true" className="text-[#d6ad60]">
                          ←
                        </span>
                      </Link>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <aside className="mt-12 rounded-2xl border border-slate-200/80 bg-white p-6 shadow-sm sm:p-8">
          <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
            <div className="max-w-2xl">
              <div className="mb-2 inline-flex items-center gap-2 text-xs font-semibold text-[#8a6a2a]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#d6ad60]" aria-hidden="true" />
                <span>آشنایی با ابزارهای تریدمون</span>
              </div>
              <h2 className="text-lg font-bold text-[#0f172a] sm:text-xl">
                تحلیل ساختارمند را در کنار مدیریت ریسک بررسی کنید
              </h2>
              <p className="mt-2 text-sm leading-7 text-slate-600">
                می‌توانید امکانات ربات نیمه‌خودکار، جزئیات پلن‌های اشتراک و فضای کاربری تریدمون را مشاهده کنید. هیچ تحلیلی تضمین‌کننده سود نیست و تصمیم نهایی معامله با شماست.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <Link
                href="/trading-bot"
                className="inline-flex items-center justify-center rounded-xl bg-[#0f172a] px-4 py-2.5 text-xs font-semibold text-[#f8f6f2] transition-colors hover:bg-slate-800 sm:text-sm"
              >
                ربات تریدمون
              </Link>
              <Link
                href="/subscription"
                className="inline-flex items-center justify-center rounded-xl border border-[#d6ad60] bg-[#f8f6f2] px-4 py-2.5 text-xs font-semibold text-[#0f172a] transition-colors hover:bg-[#efe9dc] sm:text-sm"
              >
                اشتراک‌ها
              </Link>
              <Link
                href="/login"
                className="inline-flex items-center justify-center rounded-xl border border-slate-200/80 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 transition-colors hover:border-slate-300 hover:text-[#0f172a] sm:text-sm"
              >
                ورود به پنل
              </Link>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
