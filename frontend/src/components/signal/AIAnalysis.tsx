
"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Sparkles,
  Loader2,
  AlertCircle,
  Check,
  Copy,
  ClipboardCopy,
  Bot,
  ArrowUpRight,
  Info,
  History,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useSignalData } from "@/hooks/useSignalData";

// تنظیمات
const MAX_HISTORY = 5;
const HISTORY_TTL = 24 * 60 * 60 * 1000;
const DAILY_LIMIT = 10;

type CachedAnalysis = {
  id: string;
  data: string;
  response: string;
  symbol: string;
  createdAt: string;
};

type DailyUsage = {
  date: string;
  count: number;
};

interface AIAnalysisProps {
  userId?: string;
  symbol?: string;
}

// تاریخ روز بر اساس UTC
function getUTCDate() {
  return new Date().toISOString().slice(0, 10);
}

// استخراج نام نماد از اطلاعات تحلیل
function getSymbolFromData(data: unknown): string {
  if (!data || typeof data !== "object") {
    return "نماد فعلی";
  }

  const obj = data as Record<string, unknown>;

  const candidates = [
    obj.symbol,
    obj.ticker,
    obj.pair,
    obj.symbol_name,
    obj.market,
    obj.asset,
  ];

  for (const value of candidates) {
    if (
      typeof value === "string" &&
      value.trim().length > 0
    ) {
      return value.trim().toUpperCase();
    }
  }

  // بررسی اطلاعات تو در تو
  for (const key of ["meta", "info", "market_data"]) {
    const nested = obj[key];

    if (nested && typeof nested === "object") {
      const result = getSymbolFromData(nested);

      if (result !== "نماد فعلی") return result;
    }
  }

  return "نماد فعلی";
}

// سهمیه روزانه
function getDailyUsage(key: string): DailyUsage {
  try {
    const saved = localStorage.getItem(key);

    if (saved) {
      const usage: DailyUsage = JSON.parse(saved);

      if (
        usage.date === getUTCDate() &&
        Number.isInteger(usage.count) &&
        usage.count >= 0
      ) {
        return usage;
      }
    }
  } catch (error) {
    console.error("[AI Usage]", error);
  }

  return {
    date: getUTCDate(),
    count: 0,
  };
}

// ذخیره تاریخچه
function saveHistory(
  key: string,
  items: CachedAnalysis[]
) {
  try {
    localStorage.setItem(
      key,
      JSON.stringify(items.slice(0, MAX_HISTORY))
    );
  } catch (error) {
    console.error("[AI History]", error);
  }
}

// اعتبارسنجی و پاک‌سازی تاریخچه یک‌روزه
function cleanHistory(items: unknown): CachedAnalysis[] {
  if (!Array.isArray(items)) return [];

  const now = Date.now();

  return items
    .filter((item): item is CachedAnalysis => {
      if (
        !item ||
        typeof item.id !== "string" ||
        typeof item.data !== "string" ||
        typeof item.response !== "string" ||
        typeof item.symbol !== "string" ||
        typeof item.createdAt !== "string"
      ) {
        return false;
      }

      const timestamp = new Date(item.createdAt).getTime();

      return (
        Number.isFinite(timestamp) &&
        timestamp <= now &&
        now - timestamp < HISTORY_TTL
      );
    })
    .sort(
      (a, b) =>
        new Date(b.createdAt).getTime() -
        new Date(a.createdAt).getTime()
    )
    .slice(0, MAX_HISTORY);
}

// تاریخ فارسی
function formatDate(date: string) {
  return new Date(date).toLocaleString("fa-IR", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

// نمایش امن Markdown ساده
function renderInlineMarkdown(text: string) {
  const tokens = text.split(
    /(\*\*[^*]+\*\*|__[^_]+__|\*[^*]+\*|_[^_]+_)/g
  );

  return tokens.map((token, index) => {
    if (
      (token.startsWith("**") && token.endsWith("**")) ||
      (token.startsWith("__") && token.endsWith("__"))
    ) {
      return (
        <strong
          key={index}
          className="font-bold text-gray-100"
        >
          {token.slice(2, -2)}
        </strong>
      );
    }

    if (
      (token.startsWith("*") && token.endsWith("*")) ||
      (token.startsWith("_") && token.endsWith("_"))
    ) {
      return (
        <em
          key={index}
          className="italic text-gray-200"
        >
          {token.slice(1, -1)}
        </em>
      );
    }

    return <span key={index}>{token}</span>;
  });
}

// نمایش ساختار متن تحلیل AI

function renderAIResponse(response: string) {
  const lines = response.split(/\r?\n/);

  const firstContentIndex = lines.findIndex(
    (line) => line.trim().length > 0
  );

  return lines.map((rawLine, index) => {
    const line = rawLine.trim();

    if (!line) {
      return <div key={index} className="h-1" />;
    }

    // حذف نشانه‌های Markdown از ابتدا و انتهای تیتر
    const cleanHeading = line
      .replace(/^#{1,3}\s*/, "")
      .replace(/^(?:\*\*|__|\*|_)([\s\S]*?)(?:\*\*|__|\*|_)$/, "$1")
      .trim();

    // عنوان اصلی گزارش
    if (index === firstContentIndex) {
      return (
        <h3
          key={index}
          className="
            mb-5
            text-[15px] sm:text-base
            font-bold
            leading-8
            text-[#e7c477]
          "
        >
          {renderInlineMarkdown(cleanHeading)}
        </h3>
      );
    }

    // تشخیص تیترهای بخش‌ها با یا بدون Markdown
    const isSectionHeading =
      /^(بخش\s*[۰-۹0-9]+\s*[:：].+)$/.test(cleanHeading);

    const isMarkdownHeading =
      /^#{1,3}\s+/.test(line);

    if (isSectionHeading || isMarkdownHeading) {
      return (
        <h4
          key={index}
          className="
            mt-3 mb-1
            border-r-[3px] border-[#d6ad60]
            pr-3 py-1
            text-[13px] sm:text-sm
            font-bold
            leading-8
            text-[#e7c477]
          "
        >
          {renderInlineMarkdown(cleanHeading)}
        </h4>
      );
    }

    // لیست‌ها
    const bullet = line.match(/^(?:[-*+]\s+)(.+)$/);

    if (bullet) {
      return (
        <div
          key={index}
          className="flex items-start gap-2 pr-1"
        >
          <span className="mt-[13px] h-1.5 w-1.5 shrink-0 rounded-full bg-[#d6ad60]" />

          <p className="min-w-0 flex-1">
            {renderInlineMarkdown(bullet[1])}
          </p>
        </div>
      );
    }

    // متن عادی
    return (
      <p key={index}>
        {renderInlineMarkdown(line)}
      </p>
    );
  });
}


const CHAT_SERVICES = [
  {
    id: "deepseek",
    name: "DeepSeek",
    icon: "🐋",
    url: "https://chat.deepseek.com/",
    note: "بدون VPN · رایگان",
    vpnRequired: false,
  },
  {
    id: "chatgpt",
    name: "ChatGPT",
    icon: "🤖",
    url: "https://chat.openai.com/",
    note: "بدون VPN · رایگان",
    vpnRequired: false,
  },
  {
    id: "gemini",
    name: "Gemini",
    icon: "✨",
    url: "https://gemini.google.com/app",
    note: "نیاز به VPN",
    vpnRequired: true,
  },
  {
    id: "claude",
    name: "Claude",
    icon: "🎭",
    url: "https://claude.ai/",
    note: "نیاز به VPN",
    vpnRequired: true,
  },
  {
    id: "groq",
    name: "Groq",
    icon: "⚡",
    url: "https://console.groq.com/playground",
    note: "نیاز به VPN",
    vpnRequired: true,
  },
] as const;

export function AIAnalysis({
  userId = "guest",
  symbol: symbolProp,
}: AIAnalysisProps) {
  const { data } = useSignalData();

  const aiExport = data?.ai_export || "";

  // اولویت با نمادی است که صریحاً از والد دریافت می‌شود
  const currentSymbol =
    symbolProp?.trim().toUpperCase() ||
    getSymbolFromData(data);

  // ذخیره مستقل برای هر کاربر
  const namespace = encodeURIComponent(userId);

  const historyKey = `ai-history-v2-${namespace}`;
  const usageKey = `ai-usage-v2-${namespace}`;

  const [aiLoading, setAiLoading] = useState(false);
  const [aiResult, setAiResult] = useState("");
  const [aiError, setAiError] = useState("");

  const [copied, setCopied] = useState(false);
  const [copiedResult, setCopiedResult] = useState(false);
  const [showChatServices, setShowChatServices] = useState(false);

  const [recentAnalyses, setRecentAnalyses] =
    useState<CachedAnalysis[]>([]);

  const [selectedId, setSelectedId] = useState<string | null>(
    null
  );

  const [historyLoaded, setHistoryLoaded] = useState(false);

  // بارگذاری تاریخچه کاربر
  useEffect(() => {
    setHistoryLoaded(false);
    setAiResult("");
    setSelectedId(null);

    try {
      const saved = localStorage.getItem(historyKey);

      const parsed = saved ? JSON.parse(saved) : [];

      const cleaned = cleanHistory(parsed);

      setRecentAnalyses(cleaned);

      saveHistory(historyKey, cleaned);
    } catch (error) {
      console.error("[AI History Load]", error);
      setRecentAnalyses([]);
    } finally {
      setHistoryLoaded(true);
    }
  }, [historyKey]);

  // کپی داده خام
  const handleCopyRaw = useCallback(async () => {
    if (!aiExport) return;

    try {
      await navigator.clipboard.writeText(aiExport);

      setCopied(true);
      setShowChatServices(true);

      setTimeout(() => setCopied(false), 3000);
    } catch (error) {
      console.error("[Copy]", error);
    }
  }, [aiExport]);

  // کپی نتیجه
  const handleCopyResult = useCallback(async () => {
    if (!aiResult) return;

    try {
      await navigator.clipboard.writeText(aiResult);

      setCopiedResult(true);

      setTimeout(() => setCopiedResult(false), 3000);
    } catch (error) {
      console.error("[Copy Result]", error);
    }
  }, [aiResult]);

  // انتخاب یا بستن تحلیل قبلی
  const handleViewHistory = (item: CachedAnalysis) => {
    if (selectedId === item.id) {
      setAiResult("");
      setSelectedId(null);
      setCopiedResult(false);
      return;
    }

    setAiResult(item.response);
    setAiError("");
    setCopiedResult(false);
    setSelectedId(item.id);
  };

  // تحلیل هوشمند
  const handleAiAnalyze = async () => {
    if (!aiExport) {
      setAiError("داده‌ای برای تحلیل نیست — چند لحظه صبر کن.");
      return;
    }

    if (aiLoading || !historyLoaded) return;

    setAiError("");
    setAiResult("");
    setSelectedId(null);

    // ۱. بررسی کش قبل از مصرف سهمیه
    const cached = recentAnalyses.find(
      (item) => item.data === aiExport
    );

    if (cached) {
      handleViewHistory(cached);
      return;
    }

    // ۲. بررسی محدودیت روزانه
    const usage = getDailyUsage(usageKey);

    if (usage.count >= DAILY_LIMIT) {
      setAiError(
        "محدودیت موقت روزانه استفاده از تحلیل هوشمند برای حساب کاربری شما به پایان رسیده است. لطفاً ساعت ۰۳:۳۰ بامداد به وقت ایران (۰۰:۰۰ UTC) مجدداً مراجعه کنید."
      );
      return;
    }

    setAiLoading(true);

    try {
      // ۳. درخواست به API
      const res = await api.post<{
        ok: boolean;
        response: string;
        error?: string;
      }>(
        "/ai",
        { data: aiExport },
        { timeout: 60000 }
      );

      if (!res.data.ok || !res.data.response) {
        throw new Error(
          res.data.error || "خطا در تحلیل هوشمند"
        );
      }

      const response = res.data.response;

      // ۴. ثبت درخواست موفق
      const latestUsage = getDailyUsage(usageKey);

      const updatedUsage: DailyUsage = {
        date: getUTCDate(),
        count: latestUsage.count + 1,
      };

      try {
        localStorage.setItem(
          usageKey,
          JSON.stringify(updatedUsage)
        );
      } catch (error) {
        console.error("[AI Usage Save]", error);
      }

      // ۵. ساخت رکورد تاریخچه
      const newAnalysis: CachedAnalysis = {
        id: crypto.randomUUID(),
        data: aiExport,
        response,
        symbol: currentSymbol,
        createdAt: new Date().toISOString(),
      };

      const updatedHistory = cleanHistory([
        newAnalysis,
        ...recentAnalyses.filter(
          (item) => item.data !== aiExport
        ),
      ]);

      setRecentAnalyses(updatedHistory);

      saveHistory(historyKey, updatedHistory);

      setAiResult(response);
      setSelectedId(newAnalysis.id);

    } catch (error: unknown) {
      const msg =
        (
          error as {
            response?: {
              data?: {
                detail?: string;
              };
            };
          }
        )?.response?.data?.detail ||
        (error as Error)?.message ||
        "مشکلی در دریافت تحلیل پیش آمد.";

      setAiError(msg);

      // خطا سهمیه مصرف نمی‌کند
    } finally {
      setAiLoading(false);
    }
  };

  return (
    <div className="space-y-4">

      {/* تحلیل هوشمند */}
      <div className="space-y-3 rounded-xl border border-[#d6ad60]/20 bg-[#051118] p-4 shadow-xl">

        {/* عنوان */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="rounded-lg bg-[#d6ad60]/10 p-1.5 text-[#d6ad60]">
              <Sparkles className="h-4 w-4" />
            </div>

          <div className="flex items-center gap-2">
            <span className="text-sm font-bold text-gray-100">
              تحلیل با هوش مصنوعی
            </span>

            <span className="
              rounded-full
              border border-amber-400/20
              bg-amber-400/10
              px-2 py-0.5
              text-[9px]
              font-medium
              text-amber-300
              whitespace-nowrap
            ">
              در حال توسعه
            </span>
          </div>

          </div>

          <span className="text-[10px] text-gray-500">
            Cloudflare AI
          </span>
        </div>

        <p className="text-[11px] leading-relaxed text-gray-400">
          داده‌های تکنیکال این نماد به صورت خودکار به هوش مصنوعی
          ارسال می‌شود و یک تحلیل جامع از روند، نقطه ورود،
          حمایت و مقاومت و مدیریت ریسک دریافت می‌کنید.
        </p>

        {/* دکمه تحلیل */}
        <Button
          onClick={handleAiAnalyze}
          disabled={
            aiLoading ||
            !aiExport ||
            !historyLoaded
          }
          className="h-10 w-full bg-gradient-to-l from-[#c89a49] to-[#e2c17e] font-bold text-[#101827] transition-all hover:opacity-90"
        >
          {aiLoading ? (
            <>
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              در حال تحلیل...
            </>
          ) : (
            <>
              <Sparkles className="mr-2 h-4 w-4" />
              دریافت تحلیل هوشمند
            </>
          )}
        </Button>

        {/* تاریخچه */}
        {historyLoaded && recentAnalyses.length > 0 && (
          <div className="space-y-1.5 pt-2">

            <div className="flex items-center justify-between pb-1">
              <div className="flex items-center gap-1.5">
                <History className="h-3.5 w-3.5 text-[#d6ad60]" />

                <span className="text-[11px] font-bold text-gray-300">
                  تحلیل‌های اخیر
                </span>
              </div>

              <span className="text-[9px] text-gray-500">
                نگهداری ۱ روزه
              </span>
            </div>

            {recentAnalyses.map((item) => {
              const isSelected = selectedId === item.id;

              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleViewHistory(item)}
                  aria-pressed={isSelected}
                  className={`
                    flex min-h-[36px] w-full items-center justify-between gap-2
                    rounded-md border px-2.5 py-1.5
                    text-right transition-all
                    ${
                      isSelected
                        ? "border-[#d6ad60]/70 bg-[#d6ad60]/10 shadow-[inset_0_0_0_1px_rgba(214,173,96,0.12)]"
                        : "border-white/5 bg-black/20 hover:border-white/15 hover:bg-white/[0.03]"
                    }
                  `}
                >
                  <div className="flex min-w-0 items-center gap-2">

                    <span
                      className={`
                        flex h-5 w-5 shrink-0 items-center justify-center
                        rounded text-[9px] font-bold
                        ${
                          isSelected
                            ? "bg-[#d6ad60] text-[#101827]"
                            : "bg-white/5 text-gray-500"
                        }
                      `}
                    >
                      {isSelected ? (
                        <Check className="h-3 w-3" />
                      ) : (
                        <Bot className="h-3 w-3" />
                      )}
                    </span>

                    <span
                      className={`truncate text-[10px] font-semibold ${
                        isSelected
                          ? "text-[#e2c17e]"
                          : "text-gray-300"
                      }`}
                    >
                      {item.symbol}
                    </span>

                    <span className="text-[9px] text-gray-600">
                      {formatDate(item.createdAt)}
                    </span>

                  </div>

                  <span
                    className={`shrink-0 text-[9px] ${
                      isSelected
                        ? "text-[#e2c17e]"
                        : "text-gray-600"
                    }`}
                  >
                    {isSelected ? "انتخاب‌شده" : "مشاهده"}
                  </span>

                </button>
              );
            })}
          </div>
        )}

        {/* خطا */}
        {aiError && (
          <div className="flex items-start gap-2 rounded-lg border border-red-500/20 bg-red-500/5 p-3">
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-400" />

            <p className="text-[10px] leading-relaxed text-red-300">
              {aiError}
            </p>
          </div>
        )}

        {/* نتیجه تحلیل - طراحی یکپارچه و بدون کارت تو در تو */}
        {aiResult && (
          <div className="mt-3 min-w-0 border-t border-white/[0.07] pt-3">

            {/* سربرگ نتیجه */}
            <div className="mb-3 flex items-center justify-between gap-2">
              <div className="flex min-w-0 items-center gap-2">
                <Bot className="h-4 w-4 shrink-0 text-[#d6ad60]" />

                <span className="text-xs font-bold text-gray-200">
                  تحلیل هوش مصنوعی
                </span>

                {selectedId && (
                  <span className="text-[9px] text-[#d6ad60]">
                    · ذخیره‌شده
                  </span>
                )}
              </div>

              <button
                type="button"
                onClick={handleCopyResult}
                className="flex shrink-0 items-center gap-1 text-[10px] text-gray-500 transition-colors hover:text-[#e7c477]"
              >
                {copiedResult ? (
                  <Check className="h-3 w-3 text-green-500" />
                ) : (
                  <Copy className="h-3 w-3" />
                )}

                {copiedResult ? "کپی شد" : "کپی متن"}
              </button>
            </div>

            {/* متن تحلیل */}
            <div
              dir="rtl"
              className="
                custom-scrollbar
                max-h-[480px]
                min-w-0
                overflow-x-hidden
                overflow-y-auto
                px-3 py-1
              "
              style={{
                scrollbarGutter: "stable",
                scrollbarWidth: "thin",
                scrollbarColor: "#8c6b36 transparent",
              }}
            >
              <div
                dir="rtl"
                className="
                  min-w-0
                  space-y-1
                  whitespace-pre-wrap
                  break-words
                  text-justify
                  text-[12px]
                  leading-8
                  text-gray-300
                  sm:text-[13px]
                  sm:leading-8
                "
              >
                {renderAIResponse(aiResult)}
              </div>
            </div>

          </div>
        )}
      </div>

      {/* کپی داده خام */}
      <div className="space-y-3 rounded-xl border border-white/5 bg-[#051118] p-4 shadow-xl">

        <div className="flex items-center gap-2">
          <div className="rounded-lg bg-white/5 p-1.5 text-gray-400">
            <ClipboardCopy className="h-4 w-4" />
          </div>

          <span className="text-sm font-bold text-gray-100">
            کپی داده‌های خام
          </span>
        </div>

        <p className="text-[11px] leading-relaxed text-gray-400">
          اگر ترجیح می‌دهید از هوش مصنوعی دیگری استفاده کنید،
          می‌توانید داده‌های کامل تحلیل را کپی کرده و در سرویس‌های
          زیر پیست کنید.
        </p>

        <Button
          onClick={handleCopyRaw}
          disabled={!aiExport}
          variant="default"
          className={`h-10 w-full border font-bold transition-colors ${
            copied
              ? "border-green-500/30 bg-green-500/10 text-green-400"
              : "border-[#d6ad60] bg-[#d6ad60] text-[#07111f] hover:border-[#e6c27d] hover:bg-[#e6c27d] disabled:border-[#d6ad60]/30 disabled:bg-[#d6ad60]/30 disabled:text-[#07111f]/60"
          }`}
        >
          {copied ? (
            <>
              <Check className="mr-2 h-4 w-4" />
              کپی شد — حالا در چت پیست کنید
            </>
          ) : (
            <>
              <Copy className="mr-2 h-4 w-4" />
              کپی داده‌های خام
            </>
          )}
        </Button>

        {showChatServices && (
          <div className="space-y-2 pt-2">

            <p className="text-[10px] font-bold text-gray-500">
              👇 یکی از سرویس‌های زیر را انتخاب کنید:
            </p>

            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {CHAT_SERVICES.map((svc) => (
                <a
                  key={svc.id}
                  href={svc.url}
                  target="_blank"
                  rel="noreferrer"
                  className="group relative flex flex-col items-start gap-1 rounded-lg border border-white/5 bg-black/20 p-2 transition-colors hover:border-[#d6ad60]/30 hover:bg-white/5"
                >
                  {svc.vpnRequired && (
                    <span className="absolute -right-1.5 -top-1.5 rounded-full bg-orange-500/90 px-1.5 py-0.5 text-[8px] font-bold text-white shadow-sm">
                      VPN
                    </span>
                  )}

                  <div className="flex w-full items-center gap-1.5">
                    <span className="text-sm">
                      {svc.icon}
                    </span>

                    <span className="text-[11px] font-bold text-gray-200">
                      {svc.name}
                    </span>

                    <ArrowUpRight className="ml-auto h-3 w-3 text-gray-500 group-hover:text-[#d6ad60]" />
                  </div>

                  <p
                    className={`text-[8px] ${
                      svc.vpnRequired
                        ? "text-orange-400/80"
                        : "text-green-400/80"
                    }`}
                  >
                    {svc.note}
                  </p>
                </a>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* توضیحات */}
      <div className="flex items-start gap-1.5 px-1">
        <Info className="mt-0.5 h-3 w-3 shrink-0 text-gray-600" />

        <p className="text-justify text-[9px] leading-relaxed text-gray-500">
          تحلیل‌های هوش مصنوعی صرفاً جنبه کمکی دارند و جایگزین
          تحلیل شخصی شما نیستند. تصمیم نهایی با خودتان است.
        </p>
      </div>

    </div>
  );
}
