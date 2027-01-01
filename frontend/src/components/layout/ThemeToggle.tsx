"use client";

import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";

type Theme = "dark" | "light";

function getThemeConfig(): { key: string; defaultTheme: Theme } {
  const isBlog = typeof window !== "undefined" && window.location.pathname.startsWith("/blog");
  return {
    key: isBlog ? "trademun-blog-theme" : "trademun-theme",
    defaultTheme: isBlog ? "light" : "dark",
  };
}

function readInitialTheme(): Theme {
  if (typeof window === "undefined") return "dark";
  const { key, defaultTheme } = getThemeConfig();
  try {
    const stored = window.localStorage.getItem(key);
    if (stored === "light" || stored === "dark") return stored;
  } catch {
    // ignore storage errors
  }
  return defaultTheme;
}

function syncDocumentTheme(next: Theme) {
  document.documentElement.setAttribute("data-theme", next);
  document.documentElement.classList.toggle("light", next === "light");
  document.documentElement.classList.toggle("dark", next === "dark");
  const color = next === "light" ? "#f8f6f2" : "#07111a";
  let meta = document.querySelector('meta[name="theme-color"]');
  if (!meta) {
    meta = document.createElement("meta");
    meta.setAttribute("name", "theme-color");
    document.head.appendChild(meta);
  }
  meta.setAttribute("content", color);
}

function applyTheme(next: Theme) {
  syncDocumentTheme(next);
  try {
    const { key } = getThemeConfig();
    window.localStorage.setItem(key, next);
  } catch {
    // ignore storage errors
  }
}

export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>("dark");
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    const initial = readInitialTheme();
    syncDocumentTheme(initial);
    setTheme(initial);
    setMounted(true);
  }, []);

  const handleToggle = () => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    setTheme(next);
    applyTheme(next);
  };

  return (
    <button
      type="button"
      onClick={handleToggle}
      aria-label={"\u062a\u063a\u06cc\u06cc\u0631 \u062a\u0645 \u0631\u0648\u0634\u0646 \u06cc\u0627 \u062a\u06cc\u0631\u0647"}
      title={"\u062a\u063a\u06cc\u06cc\u0631 \u062a\u0645"}
      className="tm-theme-toggle inline-flex h-9 w-9 items-center justify-center rounded-xl border border-white/10 bg-white/5 text-[#d6ad60] transition-colors hover:bg-white/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60]/60"
    >
      {mounted && theme === "light" ? (
        <Moon className="h-4 w-4" aria-hidden="true" />
      ) : (
        <Sun className="h-4 w-4" aria-hidden="true" />
      )}
    </button>
  );
}

export default ThemeToggle;
