import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import BlogIllustration from "@/components/blog/BlogIllustration";
import { BlogHeader } from "@/components/blog/BlogChrome"; import { Footer } from "@/components/layout/Footer";
import {
  BLOG_POSTS,
  getBlogPostBySlug,
  getRelatedBlogPosts,
} from "@/lib/blogPosts";

const SITE_URL = "https://trademun.ir";

interface BlogPostPageProps {
  params: Promise<{ slug: string }>;
}

export function generateStaticParams() {
  return BLOG_POSTS.map((post) => ({
    slug: post.slug,
  }));
}

export async function generateMetadata({
  params,
}: BlogPostPageProps): Promise<Metadata> {
  const { slug } = await params;
  const post = getBlogPostBySlug(slug);

  if (!post) {
    return {
      title: "مقاله یافت نشد | بلاگ تریدمون",
      robots: { index: false, follow: false },
    };
  }

  const canonicalPath = `/blog/${post.slug}`;
  const articleUrl = `${SITE_URL}${canonicalPath}`;

  return {
    title: post.seoTitle,
    description: post.description,
    keywords: post.keywords,
    alternates: {
      canonical: canonicalPath,
    },
    robots: {
      index: true,
      follow: true,
      googleBot: {
        index: true,
        follow: true,
        "max-video-preview": -1,
        "max-image-preview": "large",
        "max-snippet": -1,
      },
    },
    openGraph: {
      title: post.seoTitle,
      description: post.description,
      url: articleUrl,
      siteName: "Trademun",
      locale: "fa_IR",
      type: "article",
      publishedTime: post.publishedAt,
      modifiedTime: post.updatedAt,
    },
    twitter: {
      card: "summary_large_image",
      title: post.seoTitle,
      description: post.description,
    },
  };
}

export default async function BlogPostPage({ params }: BlogPostPageProps) {
  const { slug } = await params;
  const post = getBlogPostBySlug(slug);

  if (!post) {
    notFound();
  }

  const relatedPosts = getRelatedBlogPosts(post);
  const articleUrl = `${SITE_URL}/blog/${post.slug}`;

  const jsonLd = {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "Article",
        headline: post.title,
        description: post.description,
        datePublished: post.publishedAt,
        dateModified: post.updatedAt,
        inLanguage: "fa-IR",
        articleSection: post.category,
        keywords: post.keywords.join(", "),
        mainEntityOfPage: {
          "@type": "WebPage",
          "@id": articleUrl,
        },
        author: {
          "@type": "Organization",
          name: "Trademun",
          url: SITE_URL,
        },
        publisher: {
          "@type": "Organization",
          name: "Trademun",
          url: SITE_URL,
        },
      },
      {
        "@type": "BreadcrumbList",
        itemListElement: [
          {
            "@type": "ListItem",
            position: 1,
            name: "خانه",
            item: SITE_URL,
          },
          {
            "@type": "ListItem",
            position: 2,
            name: "بلاگ",
            item: `${SITE_URL}/blog`,
          },
          {
            "@type": "ListItem",
            position: 3,
            name: post.title,
            item: articleUrl,
          },
        ],
      },
      {
        "@type": "FAQPage",
        mainEntity: post.faq.map((item) => ({
          "@type": "Question",
          name: item.question,
          acceptedAnswer: {
            "@type": "Answer",
            text: item.answer,
          },
        })),
      },
    ],
  };

  return (
    <div dir="rtl" className="min-h-screen bg-[#f8f6f2] text-slate-900">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />
      <BlogHeader />

      <div className="border-b border-slate-200/80 bg-white/80 backdrop-blur">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
          <nav
            aria-label="مسیر راهنما"
            className="flex flex-wrap items-center gap-2 text-xs text-slate-600"
          >
            <Link href="/" className="transition-colors hover:text-[#0f172a]">
              خانه
            </Link>
            <span aria-hidden="true" className="text-slate-300">
              /
            </span>
            <Link
              href="/blog"
              className="transition-colors hover:text-[#0f172a]"
            >
              بلاگ
            </Link>
            <span aria-hidden="true" className="text-slate-300">
              /
            </span>
            <span className="font-medium text-[#0f172a]">{post.category}</span>
          </nav>

          <Link
            href="/blog"
            className="inline-flex items-center gap-1.5 rounded-full border border-slate-200/80 bg-[#f8f6f2] px-3.5 py-1.5 text-xs font-medium text-[#0f172a] transition-colors hover:border-[#d6ad60]"
          >
            <span aria-hidden="true">→</span>
            <span>همه مقالات بلاگ</span>
          </Link>
        </div>
      </div>

      <article className="mx-auto max-w-3xl px-4 py-8 sm:px-6 sm:py-12">
        <header className="mb-8">
          <div className="mb-4 flex flex-wrap items-center gap-3 text-xs text-slate-600">
            <span className="inline-flex items-center rounded-full border border-[#d6ad60]/50 bg-white px-3 py-1 font-semibold text-[#0f172a]">
              {post.category}
            </span>
            <span className="tabular-nums">
              زمان مطالعه:{" "}
              <span dir="ltr" className="font-semibold text-slate-800">
                {post.readingTimeMinutes}
              </span>{" "}
              دقیقه
            </span>
            <span aria-hidden="true" className="text-slate-300">
              |
            </span>
            <span className="tabular-nums">
              انتشار:{" "}
              <time dateTime={post.publishedAt} dir="ltr">
                {post.publishedAt}
              </time>
            </span>
            {post.updatedAt !== post.publishedAt && (
              <>
                <span aria-hidden="true" className="text-slate-300">
                  |
                </span>
                <span className="tabular-nums">
                  بروزرسانی:{" "}
                  <time dateTime={post.updatedAt} dir="ltr">
                    {post.updatedAt}
                  </time>
                </span>
              </>
            )}
          </div>

          <h1 className="text-2xl font-extrabold leading-snug tracking-tight text-[#0f172a] sm:text-4xl sm:leading-tight">
            {post.title}
          </h1>

          <p className="mt-4 text-[15.5px] leading-8 text-slate-600 sm:text-base">
            {post.excerpt}
          </p>
        </header>

        <div className="mb-8">
          <BlogIllustration
            variant={post.svgVariant}
            title={post.title}
            className="w-full rounded-2xl border border-slate-200/80 shadow-sm"
          />
        </div>

        <section
          aria-label="نکات کلیدی مقاله"
          className="mb-10 rounded-2xl border border-slate-200/80 border-r-4 border-r-[#d6ad60] bg-white p-5 shadow-sm sm:p-6"
        >
          <h2 className="mb-3 text-base font-bold text-[#0f172a] sm:text-lg">
            نکات کلیدی مقاله
          </h2>
          <ul className="space-y-2.5 text-sm leading-7 text-slate-700 sm:text-[15px]">
            {post.keyTakeaways.map((point) => (
              <li key={point} className="flex items-start gap-2.5">
                <span
                  className="mt-2.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[#d6ad60]"
                  aria-hidden="true"
                />
                <span>{point}</span>
              </li>
            ))}
          </ul>
        </section>

        <div className="space-y-9">
          {post.sections.map((section, idx) => (
            <div key={section.heading}>
              <section>
              <h2 className="mb-3 text-xl font-bold leading-snug text-[#0f172a] sm:text-2xl">
                {section.heading}
              </h2>
              <div className="space-y-4 text-[15.5px] leading-8 text-slate-700 sm:text-base">
                {section.paragraphs.map((paragraph) => (
                  <p key={paragraph}>{paragraph}</p>
                ))}
              </div>
              {section.bullets && section.bullets.length > 0 && (
                <ul className="mt-4 space-y-2.5 rounded-xl border border-slate-200/80 bg-white p-4 text-[15px] leading-7 text-slate-700 sm:p-5">
                  {section.bullets.map((bullet) => (
                    <li key={bullet} className="flex items-start gap-2.5">
                      <span
                        className="mt-2.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[#0f172a]"
                        aria-hidden="true"
                      />
                      <span>{bullet}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
              {idx === 1 && (
                <aside
                  aria-label="نکته کاربردی تریدمون"
                  className="my-8 rounded-2xl border border-[#d6ad60]/40 bg-[#fdfaf2] p-5 sm:p-6"
                >
                  <div className="mb-2 inline-flex items-center gap-2 text-xs font-semibold text-[#9a7328]">
                    <span
                      className="h-1.5 w-1.5 rounded-full bg-[#d6ad60]"
                      aria-hidden="true"
                    />
                    <span>نکته کاربردی تریدمون</span>
                  </div>
                  <p className="text-sm leading-7 text-slate-700 sm:text-[15px]">
                    اگر از تصمیم‌گیری عجولانه بین شلوغی چارت، کانال‌های شلوغ تلگرام و نگرانی از لیکوئیدشدن خسته شده‌اید، می‌توانید همین فرآیند را با کارت سیگنال ساختاریافته، جدول چندتایم‌فریمی و شبیه‌ساز دمو روی تریدمون تمرین کنید.
                  </p>
                  <div className="mt-4 flex flex-wrap items-center gap-3">
                    <Link
                      href={post.cta.primaryHref}
                      className="inline-flex items-center justify-center rounded-xl border border-[#0f172a] bg-[#0f172a] px-4 py-2 text-xs font-semibold text-[#f8f6f2] transition hover:bg-[#1e293b] sm:text-sm"
                    >
                      {post.cta.primaryLabel}
                    </Link>
                    <Link
                      href="/faq"
                      className="text-xs font-medium text-slate-600 underline decoration-slate-300 underline-offset-4 transition hover:text-[#0f172a] sm:text-sm"
                    >
                      سوالات متداول
                    </Link>
                  </div>
                </aside>
              )}
            </div>
          ))}
        </div>

        {post.faq.length > 0 && (
          <section aria-label="سوالات متداول" className="mt-12">
            <h2 className="mb-4 text-xl font-bold text-[#0f172a] sm:text-2xl">
              سوالات متداول
            </h2>
            <div className="space-y-3">
              {post.faq.map((item) => (
                <div
                  key={item.question}
                  className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm"
                >
                  <h3 className="text-base font-bold text-[#0f172a]">
                    {item.question}
                  </h3>
                  <p className="mt-2 text-sm leading-7 text-slate-600 sm:text-[15px]">
                    {item.answer}
                  </p>
                </div>
              ))}
            </div>
          </section>
        )}

        <aside className="mt-12 rounded-2xl border border-[#d6ad60]/50 bg-[#fdfaf2] p-6 text-slate-900 shadow-sm sm:p-8">
          <div className="mb-2 inline-flex items-center gap-2 text-xs font-semibold text-[#d6ad60]">
            <span
              className="h-1.5 w-1.5 rounded-full bg-[#d6ad60]"
              aria-hidden="true"
            />
            <span>تریدمون</span>
          </div>
          <h2 className="text-xl font-bold text-[#0f172a] sm:text-2xl">
            {post.cta.title}
          </h2>
          <p className="mt-2.5 max-w-2xl text-sm leading-7 text-[#334155] sm:text-[15px]">
            {post.cta.description}
          </p>
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <Link
              href={post.cta.primaryHref}
              className="inline-flex items-center justify-center rounded-xl bg-[#d6ad60] px-5 py-2.5 text-sm font-bold text-[#0f172a] transition-colors hover:bg-[#e1be79]"
            >
              {post.cta.primaryLabel}
            </Link>
            <Link
              href={post.cta.secondaryHref}
              className="inline-flex items-center justify-center rounded-xl border border-slate-300 bg-white px-5 py-2.5 text-sm font-medium text-slate-900 transition-colors hover:bg-slate-50"
            >
              {post.cta.secondaryLabel}
            </Link>
          </div>
        </aside>

        {relatedPosts.length > 0 && (
          <section aria-label="مقالات مرتبط" className="mt-12">
            <h2 className="mb-4 text-xl font-bold text-[#0f172a] sm:text-2xl">
              مقالات مرتبط
            </h2>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {relatedPosts.map((related) => (
                <Link
                  key={related.slug}
                  href={`/blog/${related.slug}`}
                  className="flex h-full flex-col justify-between rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm transition-all hover:border-[#d6ad60] hover:shadow-md"
                >
                  <div>
                    <span className="inline-flex items-center rounded-full bg-[#f8f6f2] px-2.5 py-0.5 text-[11px] font-semibold text-[#0f172a]">
                      {related.category}
                    </span>
                    <h3 className="mt-2.5 text-sm font-bold leading-6 text-[#0f172a]">
                      {related.title}
                    </h3>
                  </div>
                  <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-2.5 text-xs text-slate-500 tabular-nums">
                    <span>
                      <span dir="ltr">{related.readingTimeMinutes}</span> دقیقه
                    </span>
                    <span className="font-semibold text-[#0f172a]">
                      مطالعه ←
                    </span>
                  </div>
                </Link>
              ))}
            </div>
          </section>
        )}

        <footer className="mt-10 rounded-xl border border-slate-200/80 bg-white/70 px-4 py-3.5 text-xs leading-6 text-slate-500">
          سلب مسئولیت آموزشی: محتوای این مقاله صرفاً جنبه آموزشی و تحلیلی دارد و به هیچ عنوان توصیه مستقیم خرید یا فروش نیست. فعالیت در بازارهای مالی همراه با ریسک است و هیچ سود قطعی تضمین نمی‌شود.
        </footer>
      </article>
     <Footer />
    </div>
  );
}
