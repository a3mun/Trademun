import type { Metadata } from "next";
import BlogIndexClient from "@/components/blog/BlogIndexClient";
import { BLOG_CATEGORIES, BLOG_POSTS } from "@/lib/blogPosts";
import { BlogHeader } from "@/components/blog/BlogChrome";
import { Footer } from "@/components/layout/Footer";
const SITE_URL = "https://trademun.ir";
const BLOG_URL = `${SITE_URL}/blog`;

export const metadata: Metadata = {
  title: "بلاگ تریدمون | آموزش تحلیل، مدیریت ریسک، روانشناسی و ربات معامله‌گر",
  description:
    "مقالات تخصصی و کاربردی درباره سیگنال ارز دیجیتال، نوبیتکس، ربات معامله‌گر نیمه‌خودکار، مدیریت ریسک، روانشناسی معامله‌گری، فارکس و بورس تهران (TSETMC) در بلاگ تریدمون.",
  keywords: [
    "بلاگ تریدمون",
    "آموزش ترید",
    "سیگنال ارز دیجیتال",
    "نوبیتکس",
    "ربات معامله‌گر نیمه‌خودکار",
    "مدیریت ریسک",
    "روانشناسی معامله‌گری",
    "تحلیل فارکس",
    "بورس تهران",
    "TSETMC",
  ],
  alternates: {
    canonical: "/blog",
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
    title: "بلاگ تریدمون | آموزش تحلیل، مدیریت ریسک، روانشناسی و ربات معامله‌گر",
    description:
      "مقالات تخصصی و کاربردی درباره سیگنال ارز دیجیتال، نوبیتکس، ربات معامله‌گر نیمه‌خودکار، مدیریت ریسک، روانشناسی معامله‌گری، فارکس و بورس تهران (TSETMC).",
    url: BLOG_URL,
    siteName: "Trademun",
    locale: "fa_IR",
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "بلاگ تریدمون | آموزش تحلیل، مدیریت ریسک، روانشناسی و ربات معامله‌گر",
    description:
      "راهنماهای کاربردی تحلیل کریپتو، نوبیتکس، ربات نیمه‌خودکار، مدیریت ریسک، روانشناسی، فارکس و بورس تهران.",
  },
};

export default function BlogPage() {
  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "Blog",
    name: "بلاگ تریدمون",
    description:
      "مرجع مقالات آموزشی تریدمون درباره تحلیل و سیگنال، نوبیتکس و ربات معامله‌گر، مدیریت ریسک، روانشناسی معامله‌گری و بازارهای مالی.",
    url: BLOG_URL,
    inLanguage: "fa-IR",
    publisher: {
      "@type": "Organization",
      name: "Trademun",
      url: SITE_URL,
    },
    blogPost: BLOG_POSTS.map((post) => ({
      "@type": "BlogPosting",
      headline: post.title,
      description: post.description,
      url: `${SITE_URL}/blog/${post.slug}`,
      mainEntityOfPage: `${SITE_URL}/blog/${post.slug}`,
      datePublished: post.publishedAt,
      dateModified: post.updatedAt,
      articleSection: post.category,
      inLanguage: "fa-IR",
    })),
  };

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />
      <BlogHeader />
      <BlogIndexClient posts={BLOG_POSTS} categories={BLOG_CATEGORIES} />
      <Footer />
    </>
  );
}
