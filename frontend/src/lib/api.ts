// frontend/src/lib/api.ts
import axios, { AxiosError } from "axios";
import { getToken, removeToken } from "@/lib/auth";

export const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000",
  timeout: 120000,
});

let accessBlockedUntil = 0;

export function isAccessBlocked(): boolean {
  return Date.now() < accessBlockedUntil;
}

export function blockAccessFor(durationMs = 60_000): void {
  accessBlockedUntil = Date.now() + Math.max(0, durationMs);
}

export function clearAccessBlock(): void {
  accessBlockedUntil = 0;
}

export function handleAuthFailure(status: number, detail?: unknown): boolean {
  if (typeof window === "undefined") return false;
  if (!getToken()) return false;

  const message = typeof detail === "string" ? detail.trim() : "";
  const path = window.location.pathname;

  // Only explicit JWT/session failures invalidate the user's session.
  // Feature-specific 401 responses (for example X-API-Key/admin gates) must
  // never clear a valid user token.
  const isSessionFailure = new Set([
    "لطفاً وارد شوید",
    "توکن نامعتبر است",
    "توکن نامعتبر یا منقضی شده است",
    "کاربر یافت نشد",
  ]).has(message);

  if (status === 401 && isSessionFailure) {
    removeToken();
    if (!path.startsWith("/login")) window.location.href = "/login";
    return true;
  }
  if (status === 403 && message.startsWith("SUBSCRIPTION_REQUIRED")) {
    blockAccessFor(60_000);
    return true;
  }
  return false;
}

// 🔒 فاز ۱۷.۹۲ — پیام‌های دوستانه‌ی فارسی برای خطاهای HTTP.
const FRIENDLY_ERROR_MESSAGES: Record<number, string> = {
  400: "درخواست نامعتبر است. لطفاً ورودی‌ها را بررسی کنید.",
  401: "لطفاً دوباره وارد حساب کاربری خود شوید.",
  403: "شما به این بخش دسترسی ندارید.",
  404: "موردی یافت نشد.",
  429: "تعداد درخواست‌ها زیاد است. لطفاً کمی صبر کنید.",
  500: "خطایی رخ داد. لطفاً بعداً تلاش کنید.",
  502: "سرور موقتاً در دسترس نیست. لطفاً بعداً تلاش کنید.",
  503: "سرویس موقتاً در دسترس نیست. لطفاً بعداً تلاش کنید.",
};

export function extractErrorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const status = err.response?.status;
    const detail = (err.response?.data as { detail?: unknown } | undefined)?.detail;

    if (status && status >= 500) {
      return FRIENDLY_ERROR_MESSAGES[status] ?? FRIENDLY_ERROR_MESSAGES[500];
    }

    if (status && typeof detail === "string" && detail.trim().length > 0) {
      return detail;
    }

    if (status && FRIENDLY_ERROR_MESSAGES[status]) {
      return FRIENDLY_ERROR_MESSAGES[status];
    }

    if (!err.response) {
      return "ارتباط با سرور برقرار نشد. اتصال اینترنت خود را بررسی کنید.";
    }
  }

  return "خطایی رخ داد. لطفاً بعداً تلاش کنید.";
}

api.interceptors.request.use((config) => {
  const token = getToken();
  if (token && !config.headers.Authorization) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (err: AxiosError) => {
    const url: string = err.config?.url || "";
    const status: number | undefined = err.response?.status;

    if (status && !url.includes("/auth/") && !url.includes("/backtest/reset")) {
      handleAuthFailure(status, (err.response?.data as { detail?: unknown })?.detail);
    }

    err.message = extractErrorMessage(err);

    if (status !== 404 && !url.includes("/analyze")) {
      console.warn(`[API Error] ${url || "Unknown URL"} - status=${status ?? "network"} - ${err.message}`);
    }
    return Promise.reject(err);
  }
);
const inFlightGets = new Map<string, Promise<unknown>>();
const rawGet = api.get.bind(api);

// Non-reversible, synchronous dual 32-bit digest so different auth tokens never share
// an in-flight GET Promise while never placing raw tokens in keys, logs, or errors.
function tokenFingerprint(token: string): string {
  let h1 = 0x811c9dc5;
  let h2 = 0x01000193 ^ token.length;
  for (let i = 0; i < token.length; i++) {
    const ch = token.charCodeAt(i);
    h1 ^= ch;
    h1 = Math.imul(h1, 0x01000193);
    h2 ^= ch + (i + 1) * 31;
    h2 = Math.imul(h2, 0x85ebca6b);
    h2 ^= h2 >>> 13;
  }
  return `t${token.length}_${(h1 >>> 0).toString(16).padStart(8, "0")}${(h2 >>> 0).toString(16).padStart(8, "0")}`;
}

function stableSerialize(value: unknown): string {
  if (value === undefined) return "";
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (value instanceof URLSearchParams) {
    const entries = Array.from(value.entries()).sort(([a, av], [b, bv]) =>
      a === b ? av.localeCompare(bv) : a.localeCompare(b)
    );
    return JSON.stringify(entries);
  }
  if (Array.isArray(value)) {
    return `[${value.map((item) => (item === undefined ? "null" : stableSerialize(item))).join(",")}]`;
  }
  const entries = Object.entries(value as Record<string, unknown>)
    .filter(([, v]) => v !== undefined)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([k, v]) => `${JSON.stringify(k)}:${stableSerialize(v)}`);
  return `{${entries.join(",")}}`;
}

function extractEffectiveAuthToken(headers: unknown): string | null {
  if (headers && typeof headers === "object") {
    const raw =
      typeof (headers as { toJSON?: () => Record<string, unknown> }).toJSON === "function"
        ? (headers as { toJSON: () => Record<string, unknown> }).toJSON()
        : (headers as Record<string, unknown>);
    for (const [key, value] of Object.entries(raw)) {
      if (key.toLowerCase() === "authorization" && typeof value === "string" && value.trim()) {
        return value.trim();
      }
    }
  }
  const stored = getToken();
  return stored && stored.trim() ? `Bearer ${stored.trim()}` : null;
}

function normalizedNonAuthHeadersKey(headers: unknown): string {
  if (!headers || typeof headers !== "object") return "";
  const raw =
    typeof (headers as { toJSON?: () => Record<string, unknown> }).toJSON === "function"
      ? (headers as { toJSON: () => Record<string, unknown> }).toJSON()
      : (headers as Record<string, unknown>);
  const filtered: Record<string, string> = {};
  for (const [key, value] of Object.entries(raw)) {
    const lower = key.toLowerCase();
    if (lower === "authorization") continue;
    if (value !== undefined && value !== null) {
      filtered[lower] = String(value);
    }
  }
  return stableSerialize(filtered);
}

export function buildGetDedupKey(url: string, config?: Parameters<typeof rawGet>[1]): string {
  const method = (config?.method || "GET").toUpperCase();
  const baseURL = config?.baseURL ?? api.defaults.baseURL ?? "";
  const authToken = extractEffectiveAuthToken(config?.headers);
  const authTag = authToken ? `auth:${tokenFingerprint(authToken)}` : "anon";
  const paramsKey = stableSerialize(config?.params);
  const headersKey = normalizedNonAuthHeadersKey(config?.headers);
  return `${method}|${baseURL}|${url}|${paramsKey}|${headersKey}|${authTag}`;
}

api.get = ((url: string, config?: Parameters<typeof rawGet>[1]) => {
  const shouldDedupe = !config?.signal && (!config?.responseType || config.responseType === "json");
  if (!shouldDedupe) {
    return rawGet(url, config);
  }
  const key = buildGetDedupKey(url, config);
  const existing = inFlightGets.get(key);
  if (existing) {
    return existing as ReturnType<typeof rawGet>;
  }
  const promise = rawGet(url, config).finally(() => {
    if (inFlightGets.get(key) === promise) {
      inFlightGets.delete(key);
    }
  });
  inFlightGets.set(key, promise);
  return promise;
}) as typeof api.get;


export default api;
