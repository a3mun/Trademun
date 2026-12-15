"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  FileText,
  AlertTriangle,
  CheckCircle2,
  CircleHelp,
  KeyRound,
  Loader2,
  LockKeyhole,
  RefreshCw,
  Settings2,
  ShieldCheck,
  Unplug,
  Wallet,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { getToken } from "@/lib/auth";
import { NobitexOpportunityPreferences } from "./NobitexOpportunityPreferences";

type Connection = {
  connected: boolean;
  provider?: string;
  status?: string;
  public_key_masked?: string | null;
  key_fingerprint?: string | null;
  permissions?: string[];
  last_verified_at?: string | null;
};

type WalletTransferRow = {
  id: number;
  currency: string;
  amount: string;
  source_wallet: "spot" | "margin";
  destination_wallet: "spot" | "margin";
  status: string;
  error_code: string | null;
  exchange_transfer_id: string | null;
  reconciled: boolean;
  created_at: string | null;
};

type WalletRow = {
  currency: string;
  type: "spot" | "margin";
  active_balance: string | null;
  blocked_balance: string | null;
  total_balance: string | null;
  value_toman: string;
  unit_label: string;
  display_active_balance: string | null;
  display_blocked_balance: string | null;
  display_total_balance: string | null;
};

type WalletTotals = { spot: string; margin: string; total: string; valuation_complete: string };
type WalletTotalsUsdt = { spot_active_usdt: string | null; margin_active_usdt: string | null; total_active_usdt: string | null; total_usdt: string | null; margin_usdt_valuation_complete: string; usdt_valuation_complete: string };
type AccountValueChange = {
  available: boolean;
  reason?: string | null;
  daily_change_toman?: string | null;
  daily_change_percent?: string | null;
  baseline_at?: string | null;
  latest_at?: string | null;
  is_profit: false;
};

type MarginPositionRow = {
  id: string; srcCurrency: string; dstCurrency: string; side: string; status: string;
  collateral?: string | null; leverage?: string | null; entryPrice?: string | null;
  liquidationPrice?: string | null; unrealizedPNL?: string | null; unrealizedPNLPercent?: string | null;
  extensionFee?: string | null; openedAt?: string | null; expirationDate?: string | null;
};

type PaperSession = {
  id: number;
  status: "active" | "stopped";
  initial_equity: string;
  current_equity: string;
  realized_pnl: string;
  unrealized_pnl: string;
  equity_currency: "USDT";
  started_at?: string | null;
  stopped_at?: string | null;
  capital_source?: { mode?: string; wallet_percentage?: string; wallet_active_balance_usdt?: string; margin_wallet_active_balance_usdt?: string; snapshot_at?: string };
  execution_authorized: false;
};

type PaperPositionRow = {
  id: number;
  symbol: string;
  timeframe: string;
  side: string;
  status: string;
  realized_pnl: string;
  unrealized_pnl: string;
  net_equity_pnl: string;
  opened_at?: string | null;
  closed_at?: string | null;
  entry_price?: string | null;
  stop_loss?: string | null;
  remaining_quantity?: string | null;
  margin_usdt?: string | null;
  leverage?: string | null;
  take_profits?: string[];
  breakeven_activated?: boolean;
  live_mark_price?: string | null;
  live_mark_at?: string | null;
  live_mark_source?: "nobitex_websocket" | null;
  live_unrealized_pnl_estimate?: string | null;
  live_net_equity_pnl_estimate?: string | null;
};

type PaperEventRow = {
  id: number;
  position_id: number | null;
  event_type: string;
  payload: Record<string, unknown>;
  created_at: string | null;
};

type PaperCostLedgerEvent = {
  id: number;
  position_id: number | null;
  event_kind: "evidence_snapshot" | "verified_charge";
  cost_type: string;
  amount: string | null;
  currency: string | null;
  source: string;
  verification_reference: string | null;
  occurred_at: string | null;
  observed_at: string | null;
  evidence: Record<string, unknown>;
  created_at: string | null;
};
type PaperCostLedgerSummary = {
  returned_count: number;
  snapshot_count: number;
  charge_count: number;
  has_verified_charge_records: boolean;
  reconciliation_required: boolean;
};

type PaperDailyRiskStatus = {
  available: boolean;
  tehran_date: string;
  daily_start_equity_usdt: string | null;
  current_equity_usdt: string;
  daily_change_usdt: string | null;
  daily_change_pct: string | null;
  daily_loss_pct: string | null;
  paper_kill_switch_active: boolean;
  paper_auto_entry_enabled: boolean;
  paper_position_worker_enabled: boolean;
  paper_auto_entry_worker_enabled: boolean;
};

type PaperExecutionCosts = {
  fee_rate: string;
  exit_slippage_rate: string;
  renewal_fee_per_candle: "0";
  cost_source: "user_estimate";
  user_confirmed: true;
  execution_authorized: false;
};
type PaperExecutionCostDraft = {
  fee_pct: string;
  exit_slippage_pct: string;
};

type PaperRiskSettings = {
  risk_profile: "conservative" | "aggressive";
  allocation_usdt: string;
  max_margin_per_trade_usdt: string;
  max_margin_per_trade_pct: string;
  risk_per_trade_pct: string;
  max_daily_loss_pct: string;
  max_concurrent_positions: number;
  max_daily_trades: number;
  max_leverage: number;
  move_stop_to_breakeven_after_tp1: boolean;
  enabled: false;
  execution_authorized: false;
};
type PaperRiskDraft = Omit<PaperRiskSettings, "enabled" | "execution_authorized">;
type PaperRiskPreview = {
  notional_usdt: string;
  margin_required_usdt: string;
  quantity: string;
  risk_budget_usdt: string;
  estimated_stop_loss_usdt: string;
  execution_ready: false;
  position_created: false;
  execution_authorized: false;
};

type PaperCloseQuote = {
  best_bid: string;
  best_ask: string;
  mid_price: string;
  estimated_average_exit_price: string;
  requested_quantity: string;
  estimated_filled_quantity: string;
  estimated_unfilled_quantity: string;
  depth_complete: boolean;
  estimated_net_realized_pnl_usdt: string;
  estimated_exit_fee_usdt: string;
  estimated_exit_slippage_usdt: string;
  observed_at: string;
  quote_max_age_seconds: number;
  execution_authorized: false;
  live_order_submitted: false;
};

type PaperReport = {
  closed_trades: number;
  open_positions: number;
  wins: number;
  losses: number;
  win_rate_pct: string | null;
  net_closed_pnl: string;
  expectancy_per_closed_trade: string | null;
  profit_factor: string | null;
  max_drawdown_usdt: string;
  max_drawdown_pct: string;
  simulated_fill_fees: string;
  simulated_fill_slippage: string;
  execution_authorized: false;
};

type PaperOpportunity = {
  ticker: string;
  market_symbol: string;
  timeframe: string;
  direction: "long" | "short";
  regime: string;
  strategy: string;
  risk_profile: string;
  confidence: number;
  price: number;
  stop_loss: number;
  take_profit: number;
  rr_net: number;
  screening_score: number | null;
  screening_reasons?: string[];
  historical_evidence: {
    match_level: string;
    sample_sufficient: boolean;
    used_for_blocking: boolean;
    signals: number;
    decided: number;
    win_rate_pct: number | null;
    signal_success_rate_pct: number | null;
    avg_planned_rr_net: number | null;
    realized_net_r_sample: number;
    net_expectancy_r: number | null;
    profit_factor: number | null;
    max_drawdown_r: number | null;
    shrunk_signal_success_rate_pct: number | null;
  };
  execution_authorized: false;
};
type PaperOpportunityResult = {
  ranked_candidates: PaperOpportunity[];
  blocked_candidates: PaperOpportunity[];
  candidate_count: number;
  screenable_count: number;
  blocked_count: number;
  analysis_errors: { symbol: string; reason: string }[];
  analysis_attempt_count: number;
  historical_sample_size: number;
  historical_requested_sample_size: number;
  historical_benchmark_source: "production_server" | "local_database" | "local_fallback";
  cached?: boolean;
  shared_analysis_cached?: boolean;
  scan_at?: string;
  analysis_configuration: {
    provider: string; requested_source: string; market_type: string;
    risk_profile: string; strategy: string; symbols: string[];
    analyzer_timeframes: string[]; execution_mode: string;
  };
  analysis_diagnostics: {
    symbol: string;
    timeframe: string;
    reason: string;
    engine?: {
      direction?: string | null;
      signal?: string | null;
      score?: number;
      adx?: number;
      votes_long?: number;
      votes_short?: number;
      votes_neutral?: number;
      required_votes?: number;
      adx_ok?: boolean;
      ticker?: string; timeframe?: string; source?: string;
      source_requested?: string; source_used?: string; market_type?: string;
      risk_profile?: string; strategy?: string; strategy_used?: string;
      is_fallback?: boolean; analysis_result_missing?: boolean;
      explanation?: string;
      engine_reasons?: string[];
    };
  }[];
  execution_authorized: false;
};

type MarginPoolRow = {
  currency?: string | null;
  capacity?: string | null;
  filled_capacity?: string | null;
  available_capacity?: string | null;
  status?: string;
  active?: boolean;
};

type MarginMarketRow = {
  symbol: string;
  market_supported: boolean;
  market_active?: boolean | null;
  buy_enabled?: boolean | null;
  sell_enabled?: boolean | null;
  pool_status?: string;
  pool_available_capacity?: string | null;
  daily_position_fee_rate?: string | null;
  buy_position_fee_rate?: string | null;
  sell_position_fee_rate?: string | null;
  public_market_gate_passed?: boolean;
  user_delegation_verified?: boolean;
  user_tradeable?: boolean;
  user_tradeable_sides?: string[];
  user_max_leverage_by_side?: { buy?: string | null; sell?: string | null };
  delegation_status?: string;
  execution_authorized?: boolean;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

function normalizeUsdtAmount(raw: string): string | null {
  const digits = raw
    .trim()
    .replace(/[۰-۹]/g, (digit) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(digit)))
    .replace(/[٠-٩]/g, (digit) => String("٠١٢٣٤٥٦٧٨٩".indexOf(digit)));
  const normalized = digits
    .replace(/[٬,]/g, "")
    .replace(/٫/g, ".")
    .replace(/\s/g, "");
  if (!/^\d{1,12}(\.\d{1,8})?$/.test(normalized)) return null;
  const numeric = Number(normalized);
  return Number.isFinite(numeric) && numeric > 0 ? normalized : null;
}

function normalizeRatePercent(raw: string, maximum: number): string | null {
  const digits = raw.trim()
    .replace(/[۰-۹]/g, (digit) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(digit)))
    .replace(/[٠-٩]/g, (digit) => String("٠١٢٣٤٥٦٧٨٩".indexOf(digit)));
  const normalized = digits.replace(/[٬,]/g, "").replace(/٫/g, ".").replace(/\s/g, "");
  if (!/^\d{1,2}(\.\d{1,6})?$/.test(normalized)) return null;
  const number = Number(normalized);
  return Number.isFinite(number) && number >= 0 && number <= maximum ? normalized : null;
}

function percentToRate(percent: string): string {
  return (Number(percent) / 100).toFixed(10).replace(/\.?0+$/, "") || "0";
}

function displayDailyRate(rate: string | null | undefined): string {
  if (rate === null || rate === undefined || rate.trim() === "") return "نامشخص";
  const value = Number(rate);
  if (!Number.isFinite(value) || value < 0) return "نامشخص";
  return `${(value * 100).toFixed(4).replace(/\.?0+$/, "")}%`;
}

function errorText(detail: unknown): string {
  const code = typeof detail === "string" ? detail : "";
  const messages: Record<string, string> = {
    nobitex_not_connected: "ابتدا حساب نوبیتکس را متصل کنید.",
    invalid_public_key: "کلید عمومی معتبر نیست.",
    private_key_required: "کلید خصوصی الزامی است.",
    nobitex_private_key_invalid: "قالب کلید خصوصی معتبر نیست.",
    nobitex_private_key_missing: "کلید اتصال کامل نیست؛ دوباره اتصال نوبیتکس را ثبت کنید.",
    nobitex_connection_failed: "اتصال به نوبیتکس برقرار نشد؛ وضعیت اتصال را بررسی کنید.",
    nobitex_ed25519_private_key_must_be_32_bytes: "طول کلید خصوصی با قالب Ed25519 سازگار نیست.",
    nobitex_request_timeout: "پاسخ نوبیتکس در زمان مقرر دریافت نشد.",
    nobitex_network_error: "ارتباط با نوبیتکس برقرار نشد.",
    nobitex_invalid_json_response: "پاسخ دریافتی از نوبیتکس معتبر نیست.",
    invalid_permissions: "مجوز انتخاب‌شده معتبر نیست.",
    read_permission_required: "کلید API باید مجوز فقط‌خواندنی READ داشته باشد.",
    unsupported_permission_requested: "در این مرحله فقط مجوز READ پشتیبانی می‌شود.",
    credential_encryption_not_configured: "رمزنگاری امن در سرور هنوز پیکربندی نشده است.",
    credential_encryption_unavailable: "سرویس رمزنگاری موقتاً در دسترس نیست.",
    credential_decryption_failed: "اطلاعات اتصال قابل خواندن نیست؛ اتصال نوبیتکس را دوباره ثبت کنید.",
    nobitex_key_verification_failed: "اعتبارسنجی کلید نوبیتکس ناموفق بود.",
    nobitex_request_rejected: "نوبیتکس درخواست را نپذیرفت؛ کلید و دسترسی آن را بررسی کنید.",
    paper_candidate_not_available: "در بررسی تازه، برای این نماد و بازه زمانی سیگنال قابل ثبت پیدا نشد.",
    paper_market_not_publicly_available: "بازار این نماد در نوبیتکس فعلاً برای معامله در دسترس نیست.",
    paper_orderbook_snapshot_stale: "اطلاعات سفارش‌های بازار به‌روز نیست؛ دوباره تلاش کنید.",
    insufficient_orderbook_depth: "تعداد سفارش‌های موجود برای مبلغ انتخاب‌شده کافی نیست.",
    paper_execution_cost_profile_required: "ابتدا برآورد کارمزد و اختلاف احتمالی قیمت را در تنظیمات ذخیره کنید.",
    paper_execution_cost_profile_invalid: "مقادیر هزینه‌های معامله معتبر نیستند؛ آن‌ها را بررسی کنید.",
    paper_risk_settings_required: "ابتدا محدودیت‌های سرمایه و زیان را ذخیره کنید.",
    paper_risk_settings_invalid: "محدودیت‌های سرمایه و زیان معتبر نیستند؛ مقادیر را بررسی کنید.",
    aggregate_open_risk_exceeds_daily_loss_limit: "با این تعداد معامله، مجموع زیان احتمالی از سقف روزانه بیشتر می‌شود؛ درصد زیان هر معامله یا تعداد معاملات باز را کاهش دهید.",
    allocation_exceeds_paper_equity: "بودجه کل معاملات با سرمایه اولیه حساب سازگار نیست. تنظیمات ریسک را دوباره ذخیره کنید تا بودجه به سرمایه اولیه محدود شود؛ برای اصلاح این مورد نیازی به بستن موقعیت‌ها نیست.",
    per_trade_margin_exceeds_allocation: "مبلغ کنارگذاشته‌شده برای هر معامله از بودجه معاملات بیشتر است؛ درصد آن را کاهش دهید.",
    per_trade_margin_pct_out_of_range: "سهم سرمایه هر معامله باید بین ۰٫۱ تا ۱۰۰ درصد باشد.",
    risk_per_trade_out_of_range: "ریسک هر معامله باید بین ۰٫۱ تا ۲ درصد باشد.",
    daily_loss_limit_out_of_range: "حداکثر زیان روزانه باید بین ۰٫۵ تا ۱۰ درصد سرمایه باشد.",
    leverage_outside_risk_profile: "اهرم انتخاب‌شده با پروفایل ریسک سازگار نیست؛ پروفایل یا اهرم را تغییر دهید.",
    invalid_risk_profile: "پروفایل ریسک معتبر نیست.",
    invalid_allocation_usdt: "سرمایه اختصاصی باید عددی مثبت و معتبر باشد.",
    invalid_max_margin_per_trade_pct: "درصد مارجین هر معامله معتبر نیست.",
    invalid_risk_per_trade_pct: "درصد زیان هر معامله معتبر نیست.",
    invalid_max_daily_loss_pct: "درصد حد زیان روزانه معتبر نیست.",
    invalid_max_leverage: "اهرم انتخاب‌شده معتبر نیست.",
    invalid_breakeven_stop_setting: "تنظیم انتقال حد ضرر معتبر نیست.",
    concurrent_position_limit_out_of_range: "حداکثر معاملات باز باید بین ۱ تا ۵ باشد.",
    daily_trade_limit_out_of_range: "حداکثر ورود روزانه باید بین ۱ تا ۲۰ باشد.",
    trading_bot_subscription_required: "برای استفاده از مرکز ربات، اشتراک اختصاصی ربات لازم است.",
    trading_bot_addon_required: "اشتراک یک‌ماهه ربات برای حساب شما فعال نیست.",
    invalid_wallet_percentage: "درصد واردشده معتبر نیست؛ عددی بین ۰٫۱ تا ۱۰۰ وارد کنید.",
    wallet_percentage_out_of_range: "درصد سرمایه باید بین ۰٫۱ تا ۱۰۰ باشد.",
    margin_wallet_usdt_valuation_incomplete: "ارزش موجودی قابل استفاده نوبیتکس کامل دریافت نشد؛ موجودی را تازه‌سازی کنید یا مبلغ ثابت وارد کنید.",
    wallet_available_equity_zero: "موجودی قابل استفاده برای ساخت حساب آزمایشی کافی نیست.",
    wallet_equity_out_of_range: "مبلغ محاسبه‌شده خارج از محدوده مجاز است.",
    wallet_available_equity_below_precision: "مبلغ محاسبه‌شده بسیار کم است؛ درصد بیشتری انتخاب کنید.",
    paper_session_creation_failed: "ساخت حساب آزمایشی در سرور انجام نشد؛ کمی بعد دوباره تلاش کنید.",
    active_paper_session_exists: "یک حساب آزمایشی فعال دارید؛ برای تغییر سرمایه ابتدا آن را متوقف کنید.",
    active_paper_session_required: "ابتدا یک حساب آزمایشی فعال ایجاد کنید.",
    initial_equity_required: "مبلغ سرمایه اولیه را وارد کنید.",
    invalid_initial_equity: "سرمایه اولیه باید عددی مثبت و معتبر باشد.",
    paper_provider_not_enabled: "این روش اتصال در حال حاضر پشتیبانی نمی‌شود.",
    paper_user_not_found: "حساب کاربری پیدا نشد؛ دوباره وارد شوید.",
    paper_session_not_active: "این حساب آزمایشی فعال نیست؛ صفحه را تازه‌سازی کنید.",
    paper_session_config_invalid: "تنظیمات حساب آزمایشی معتبر نیست؛ صفحه را تازه‌سازی کنید.",
    no_required_favourite_margin_markets_available: "در حال حاضر هیچ‌یک از نمادهای اصلی تریدمون در بازار تعهدی فعال نوبیتکس قابل بررسی نیست.",
    required_favourite_margin_markets_unavailable: "یک یا چند نماد اصلی فعلاً در دسترس نیستند؛ فهرست بازارها را تازه‌سازی کنید.",
    nobitex_market_universe_unavailable: "دریافت فهرست بازارهای تعهدی نوبیتکس موقتاً ممکن نیست؛ کمی بعد دوباره تلاش کنید.",
    nobitex_market_catalog_unavailable: "اطلاعات بازارهای تعهدی نوبیتکس کامل نیست؛ فرصت‌ها فعلاً قابل بررسی نیستند.",
    wallet_snapshot_unavailable: "دریافت موجودی کیف‌پول ناموفق بود؛ اتصال نوبیتکس را تازه‌سازی کنید و دوباره تلاش کنید.",
    nobitex_api_key_invalid: "کلید اتصال نوبیتکس معتبر نیست یا دسترسی خواندن موجودی ندارد.",
    wallet_balance_unavailable: "دریافت موجودی کیف‌پول ممکن نشد؛ اتصال نوبیتکس را بررسی کنید.",
    position_snapshot_unavailable: "دریافت موقعیت‌های تعهدی از نوبیتکس ناموفق بود؛ دوباره تلاش کنید.",
    nobitex_market_metadata_unavailable: "اطلاعات بازارهای تعهدی از نوبیتکس دریافت نشد؛ کمی بعد دوباره تلاش کنید.",
    paper_entry_kill_switch_active: "کلید توقف ورودهای آزمایشی فعال است.",
    paper_auto_entry_active_manual_entry_blocked: "ورود خودکار فعال است؛ ابتدا آن را متوقف کنید تا ثبت دستی دوباره فعال شود.",
    paper_auto_entry_no_candidate: "در این چرخه فرصت واجد شرایط مطابق تنظیمات حساب پیدا نشد.",
    paper_bot_subscription_inactive: "اشتراک ربات فعال نیست؛ ورود خودکار برای این حساب متوقف شده است.",
    paper_position_worker_not_enabled: "مدیر اجرای آزمایشی موقعیت‌ها را در محیط محلی فعال نکرده است.",
    paper_auto_entry_worker_not_enabled: "Worker ورود خودکار در محیط محلی فعال نیست.",
    paper_kill_switch_active: "ابتدا کلید توقف ورودهای جدید را بردارید.",
    paper_auto_entry_prerequisites_invalid: "تنظیمات ریسک، هزینه یا فهرست نمادهای مجاز کامل و معتبر نیست.",
    paper_position_already_open: "برای این نماد یک موقعیت آزمایشی باز دارید؛ ابتدا همان موقعیت را ببندید.",
    paper_position_not_open: "این موقعیت قبلاً بسته شده یا دیگر باز نیست.",
    paper_close_orderbook_depth_unavailable: "برای بستن موقعیت، عمق سفارش کافی در دسترس نیست.",

  };
  if (code.startsWith("paper_entry_blocked:")) {
    return "این فرصت با محدودیت‌های فعلی حساب شما سازگار نیست و ثبت نشد. تنظیمات حساب را بررسی کنید.";
  }
  if (code.startsWith("تعداد درخواست زیاد است")) {
    return `${code}؛ برای اسکن بعدی تا پایان زمان اعلام‌شده صبر کنید.`;
  }
  return messages[code] || "درخواست کامل نشد. اتصال و دسترسی API را بررسی کنید و کمی بعد دوباره تلاش کنید؛ اگر مشکل ادامه داشت، زمان خطا را برای پشتیبانی بفرستید.";
}


function analysisReasonLabel(reason: string): string {
  const labels: Record<string, string> = {
    analysis_unavailable: "تحلیل یا داده این بازه در دسترس نبود",
    wrong_source: "داده از منبع درخواستی نوبیتکس نبود",
    fallback_data: "داده جایگزین استفاده شده بود و پذیرفته نشد",
    invalid_confidence: "مقدار اطمینان تحلیل معتبر نبود",
    no_directional_signal: "سیگنال جهت‌دار خرید یا فروش وجود نداشت",
    not_worthwhile_after_costs: "نسبت فرصت پس از هزینه‌ها مناسب نبود",
    timeframe_not_viable: "تایم‌فریم از فیلتر اعتبار عبور نکرد",
    invalid_trade_levels: "قیمت ورود، حدضرر یا هدف معتبر نبود",
    non_positive_net_rr: "نسبت سود به زیان خالص مثبت نبود",
    invalid_long_geometry: "چیدمان قیمت ورود، حدضرر و هدف برای خرید نامعتبر بود",
    invalid_short_geometry: "چیدمان قیمت ورود، حدضرر و هدف برای فروش نامعتبر بود",
  };
  return labels[reason] || reason;
}


function historicalMatchLabel(level: string): string {
  const labels: Record<string, string> = {
    exact: "تطبیق دقیق نماد، تایم‌فریم، اطمینان، جهت و رژیم",
    symbol_timeframe_confidence_direction_regime: "نماد، تایم‌فریم، اطمینان، جهت و رژیم",
    symbol_timeframe_confidence: "نماد، تایم‌فریم و اطمینان",
    symbol_timeframe: "نماد و تایم‌فریم",
    timeframe_confidence: "تایم‌فریم و اطمینان",
    timeframe: "تایم‌فریم",
    strategy: "استراتژی",
    overall: "آمار کلی",
    unavailable: "بدون سابقه هم‌گروه",
  };
  return labels[level] || "گروه عمومی";
}


function screeningReasonLabel(reason: string): string {
  const labels: Record<string, string> = {
    insufficient_historical_sample: "کمتر از ۲۰ سیگنال تاریخی هم‌گروه",
    insufficient_realized_outcome_sample: "کمتر از ۲۰ نتیجه تحقق‌یافته معتبر",
    historical_net_expectancy_unavailable: "امید ریاضی خالص تاریخی موجود نیست",
    historical_net_expectancy_not_positive: "امید ریاضی خالص تاریخی مثبت نیست",
    historical_profit_factor_unavailable: "ضریب سودآوری تاریخی موجود نیست",
    historical_profit_factor_below_threshold: "نسبت سود به زیان تاریخی کمتر از ۱ است",
    historical_drawdown_unavailable: "داده افت سرمایه تاریخی موجود نیست",
    historical_win_rate_unavailable: "نرخ برد تاریخی موجود نیست",
    historical_win_rate_below_threshold: "نرخ برد تاریخی کمتر از حداقل ۵۰٪ است",
    candidate_net_rr_below_threshold: "نسبت سود به زیان خالص کمتر از ۱ است",
    historical_planned_rr_unavailable: "نسبت سود به زیان تاریخی موجود نیست",
    historical_planned_rr_below_threshold: "نسبت سود به زیان تاریخی کمتر از ۱ است",
    candidate_direction_unavailable: "جهت معامله مشخص نیست",
    candidate_regime_unavailable: "رژیم بازار مشخص نیست",
    candidate_strategy_unavailable: "استراتژی تحلیل مشخص نیست",
    candidate_risk_profile_unavailable: "پروفایل ریسک مشخص نیست",
  };
  return labels[reason] || reason;
}

function displayAmount(value: string | null, maxFractionDigits = 3): string {
  if (value === null || value === undefined || value === "") return "—";
  const normalized = value.trim();
  if (!/^-?\d+(\.\d+)?$/.test(normalized)) return "—";
  const negative = normalized.startsWith("-");
  const unsigned = negative ? normalized.slice(1) : normalized;
  const [rawInteger, rawFraction = ""] = unsigned.split(".");
  const digits = Math.max(0, Math.min(6, maxFractionDigits));
  let integer = rawInteger || "0";
  let fraction = rawFraction.slice(0, digits).padEnd(digits, "0");
  if (rawFraction.length > digits && rawFraction[digits] >= "5") {
    const scaled = (integer + fraction).split("");
    let carry = 1;
    for (let index = scaled.length - 1; index >= 0 && carry; index -= 1) {
      const next = Number(scaled[index]) + carry;
      scaled[index] = String(next % 10);
      carry = next >= 10 ? 1 : 0;
    }
    if (carry) scaled.unshift("1");
    const rounded = scaled.join("");
    integer = digits ? rounded.slice(0, -digits) || "0" : rounded;
    fraction = digits ? rounded.slice(-digits).padStart(digits, "0") : "";
  }
  integer = integer.replace(/^0+(?=\d)/, "");
  fraction = fraction.replace(/0+$/, "");
  const grouped = integer.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return `${negative && (integer !== "0" || fraction) ? "-" : ""}${grouped}${fraction ? `.${fraction}` : ""}`;
}

function WalletCard({ wallet }: { wallet: WalletRow }) {
  return (
    <div className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3 sm:p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <span className="font-mono text-sm font-bold uppercase text-white" dir="ltr">
          {wallet.currency === "RLS" ? "تومان" : wallet.currency}
        </span>
        <span className={`rounded-full border px-2 py-1 text-[10px] font-bold ${wallet.type === "spot" ? "border-sky-400/20 bg-sky-400/10 text-sky-300" : "border-[#d6ad60]/20 bg-[#d6ad60]/10 text-[#e2c17e]"}`}>
          {wallet.type === "spot" ? "اسپات" : "تعهدی"}
        </span>
      </div>
      <div className="grid grid-cols-3 gap-2 text-center">
        <div className="min-w-0">
          <p className="text-[10px] text-slate-500 sm:text-[11px]">موجودی آزاد</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-white sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_active_balance ?? wallet.active_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
        <div className="min-w-0 border-x border-white/[0.07] px-1">
          <p className="text-[10px] text-slate-500 sm:text-[11px]">مسدود</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-slate-300 sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_blocked_balance ?? wallet.blocked_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
        <div className="min-w-0">
          <p className="text-[10px] text-slate-500 sm:text-[11px]">کل موجودی</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-[#e2c17e] sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_total_balance ?? wallet.total_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
      </div>
      <div className="mt-3 flex items-center justify-between border-t border-white/[0.07] pt-2">
        <span className="text-[11px] text-slate-500">ارزش تقریبی به تومان</span>
        <span className="text-xs font-black text-[#e2c17e]" dir="ltr">{displayAmount(wallet.value_toman, 0)} تومان</span>
      </div>
    </div>
  );
}

export function TradingBotPanel() {
  const [activeBotView, setActiveBotView] = useState<"dashboard" | "settings" | "trading" | "reports" | "main">("dashboard");
  const [connection, setConnection] = useState<Connection | null>(null);
  const [wallets, setWallets] = useState<WalletRow[]>([]);
  const [walletTotals, setWalletTotals] = useState<WalletTotals | null>(null);
  const [walletTotalsUsdt, setWalletTotalsUsdt] = useState<WalletTotalsUsdt | null>(null);
  const [walletSnapshotAt, setWalletSnapshotAt] = useState<string | null>(null);
  const [accountValueChange, setAccountValueChange] = useState<AccountValueChange | null>(null);
  const [marginMarkets, setMarginMarkets] = useState<MarginMarketRow[]>([]);
  const [marginPools, setMarginPools] = useState<MarginPoolRow[]>([]);
  const [positions, setPositions] = useState<MarginPositionRow[]>([]);
  const [paperSession, setPaperSession] = useState<PaperSession | null>(null);
  const [paperPositions, setPaperPositions] = useState<PaperPositionRow[]>([]);
  const [paperEvents, setPaperEvents] = useState<PaperEventRow[]>([]);
  const [newOpportunityAlert, setNewOpportunityAlert] = useState<string | null>(null);
  const paperEventSeen = useRef<{ sessionId: number | null; ids: Set<number> }>({ sessionId: null, ids: new Set() });
  const [paperCostEvents, setPaperCostEvents] = useState<PaperCostLedgerEvent[]>([]);
  const [paperCostEventsLoading, setPaperCostEventsLoading] = useState(false);
  const [paperCostSummary, setPaperCostSummary] = useState<PaperCostLedgerSummary | null>(null);
  const [paperReport, setPaperReport] = useState<PaperReport | null>(null);
  const [paperOpportunities, setPaperOpportunities] = useState<PaperOpportunityResult | null>(null);
  const [paperOpportunityLoading, setPaperOpportunityLoading] = useState(false);
  const paperOpportunityRequest = useRef(false);
  const [paperReportLoading, setPaperReportLoading] = useState(false);
  const [paperEquity, setPaperEquity] = useState("1000");
  const [paperEquityMode, setPaperEquityMode] = useState<"fixed" | "wallet_pct">("fixed");
  const [paperWalletPercentage, setPaperWalletPercentage] = useState("50");
  const [paperLoading, setPaperLoading] = useState(false);
  const [paperPositionsLoading, setPaperPositionsLoading] = useState(false);
  const [paperExecutionCosts, setPaperExecutionCosts] = useState<PaperExecutionCosts | null>(null);
  const [paperExecutionCostDraft, setPaperExecutionCostDraft] = useState<PaperExecutionCostDraft>({ fee_pct: "0.13", exit_slippage_pct: "0.05" });
  const [paperExecutionCostSaving, setPaperExecutionCostSaving] = useState(false);
  const [paperEntryLoading, setPaperEntryLoading] = useState<string | null>(null);
  const [paperDailyRisk, setPaperDailyRisk] = useState<PaperDailyRiskStatus | null>(null);
  const [paperKillSwitchSaving, setPaperKillSwitchSaving] = useState(false);
  const [paperAutoEntrySaving, setPaperAutoEntrySaving] = useState(false);
  const [paperCloseLoading, setPaperCloseLoading] = useState<number | null>(null);
  const paperCloseRequests = useRef(new Set<number>());
  const paperCloseIdempotencyKeys = useRef(new Map<number, string>());
  const paperEntryRequests = useRef(new Set<string>());
  const paperEntryIdempotencyKeys = useRef(new Map<string, string>());
  const [paperRiskSettings, setPaperRiskSettings] = useState<PaperRiskSettings | null>(null);
  const [confirmation, setConfirmation] = useState<{ title: string; description: string; confirmLabel: string; onConfirm: () => Promise<void> } | null>(null);
  const [confirmationLoading, setConfirmationLoading] = useState(false);
  const [paperRiskSettingsPersisted, setPaperRiskSettingsPersisted] = useState(false);
  const [paperRiskDraft, setPaperRiskDraft] = useState<PaperRiskDraft>({
    risk_profile: "conservative", allocation_usdt: "1000", max_margin_per_trade_usdt: "100", max_margin_per_trade_pct: "10",
    risk_per_trade_pct: "0.5", max_daily_loss_pct: "3", max_concurrent_positions: 5,
    max_daily_trades: 5, max_leverage: 3, move_stop_to_breakeven_after_tp1: true,
  });
  const [paperRiskSaving, setPaperRiskSaving] = useState(false);
  const [paperRiskPreview, setPaperRiskPreview] = useState<{ key: string; data: PaperRiskPreview } | null>(null);
  const [paperRiskPreviewLoading, setPaperRiskPreviewLoading] = useState<string | null>(null);
  const [publicKey, setPublicKey] = useState("");
  const [privateKey, setPrivateKey] = useState("");
  const [allowWalletTransfer, setAllowWalletTransfer] = useState(false);
  const [transferAmount, setTransferAmount] = useState("");
  const [transferSource, setTransferSource] = useState<"spot" | "margin">("spot");
  const [transferConfirmed, setTransferConfirmed] = useState(false);
  const [transferConfirmationPhrase, setTransferConfirmationPhrase] = useState("");
  const [transferHistory, setTransferHistory] = useState<WalletTransferRow[]>([]);
  const [transferEnabled, setTransferEnabled] = useState(false);
  const [transferLoading, setTransferLoading] = useState(false);
  const [transferHistoryLoading, setTransferHistoryLoading] = useState(false);
  const [transferPendingReconciliation, setTransferPendingReconciliation] = useState(false);
  const [transferIdempotencyKey, setTransferIdempotencyKey] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [connecting, setConnecting] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);
  const [walletLoading, setWalletLoading] = useState(false);
  const [marketLoading, setMarketLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const paperRiskDraftDirty = !paperRiskSettingsPersisted || !paperRiskSettings
    || paperRiskDraft.risk_profile !== paperRiskSettings.risk_profile
    || paperRiskDraft.allocation_usdt !== paperRiskSettings.allocation_usdt
    || paperRiskDraft.max_margin_per_trade_usdt !== paperRiskSettings.max_margin_per_trade_usdt
    || paperRiskDraft.max_margin_per_trade_pct !== paperRiskSettings.max_margin_per_trade_pct
    || paperRiskDraft.risk_per_trade_pct !== paperRiskSettings.risk_per_trade_pct
    || paperRiskDraft.max_daily_loss_pct !== paperRiskSettings.max_daily_loss_pct
    || paperRiskDraft.max_concurrent_positions !== paperRiskSettings.max_concurrent_positions
    || paperRiskDraft.max_daily_trades !== paperRiskSettings.max_daily_trades
    || paperRiskDraft.max_leverage !== paperRiskSettings.max_leverage
    || paperRiskDraft.move_stop_to_breakeven_after_tp1 !== paperRiskSettings.move_stop_to_breakeven_after_tp1;

  const token = getToken();
  // Stable identity prevents callback/effect churn and repeated API requests.
  const authHeaders = useMemo(
    (): Record<string, string> =>
      token ? { Authorization: `Bearer ${token}` } : {},
    [token]
  );
  const paperSessionId = paperSession?.id ?? null;
  const paperSessionActive = paperSession?.status === "active";
  const hasWalletTransferPermission =
    connection?.connected === true && connection.permissions?.includes("WALLET_TRANSFER") === true;

  const loadWallets = useCallback(async () => {
    if (!token) return;
    setWalletLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/account/wallets`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setWallets(Array.isArray(payload.wallets) ? payload.wallets : []);
      setWalletTotals(payload.wallet_totals_toman && typeof payload.wallet_totals_toman === "object" ? payload.wallet_totals_toman as WalletTotals : null);
      setWalletTotalsUsdt(payload.wallet_totals_usdt && typeof payload.wallet_totals_usdt === "object" ? payload.wallet_totals_usdt as WalletTotalsUsdt : null);
      setWalletSnapshotAt(typeof payload.fetched_at === "string" ? payload.fetched_at : null);
      setAccountValueChange(payload.account_value_change_today && typeof payload.account_value_change_today === "object" ? payload.account_value_change_today as AccountValueChange : null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موجودی کیف‌پول‌ها انجام نشد.");
    } finally {
      setWalletLoading(false);
    }
  }, [token, authHeaders]);

  const loadTransferHistory = useCallback(async (hasPermission: boolean) => {
    if (!token || !hasPermission) {
      setTransferHistory([]);
      setTransferEnabled(false);
      setTransferPendingReconciliation(false);
      return;
    }
    setTransferHistoryLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/account/transfers`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const rows = Array.isArray(payload.transfers) ? payload.transfers as WalletTransferRow[] : [];
      setTransferHistory(rows);
      setTransferEnabled(payload.enabled === true);
      const unresolved = rows.some((item) => item.status === "pending" || item.status === "unknown");
      setTransferPendingReconciliation(unresolved);
      if (!unresolved) setTransferIdempotencyKey(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت تاریخچه انتقال‌ها انجام نشد.");
    } finally {
      setTransferHistoryLoading(false);
    }
  }, [token, authHeaders]);

  const loadPositions = useCallback(async () => {
    if (!token) return;
    try {
      const response = await fetch(`${API_URL}/trading-bot/account/positions`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPositions(Array.isArray(payload.positions) ? payload.positions : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موقعیت‌های باز انجام نشد.");
    }
  }, [token, authHeaders]);



  const loadPaperSession = useCallback(async () => {
    if (!token) return;
    setPaperLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/session`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const nextSession = payload.session && typeof payload.session === "object" ? payload.session as PaperSession : null;
      setPaperSession(nextSession);
      if (!nextSession) {
        setPaperPositions([]);
        setPaperEvents([]);
        setPaperCostEvents([]);
        setPaperCostSummary(null);
        setPaperReport(null);
        setPaperOpportunities(null);
        setPaperRiskSettings(null);
        setPaperExecutionCosts(null);
        setPaperDailyRisk(null);
        setPaperExecutionCostDraft({ fee_pct: "0.13", exit_slippage_pct: "0.05" });
        setPaperRiskSettingsPersisted(false);
        setPaperRiskPreview(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت حساب آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  }, [token, authHeaders]);

  const loadPaperRiskSettings = useCallback(async () => {
    if (!token || !paperSessionId || !paperSessionActive) return;
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/risk-settings`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const settings = payload.risk_settings as PaperRiskSettings;
      setPaperRiskSettings(settings);
      setPaperRiskSettingsPersisted(payload.persisted === true);
      setPaperRiskDraft({
        risk_profile: settings.risk_profile,
        allocation_usdt: settings.allocation_usdt,
        max_margin_per_trade_usdt: settings.max_margin_per_trade_usdt,
        max_margin_per_trade_pct: settings.max_margin_per_trade_pct,
        risk_per_trade_pct: settings.risk_per_trade_pct,
        max_daily_loss_pct: settings.max_daily_loss_pct,
        max_concurrent_positions: settings.max_concurrent_positions,
        max_daily_trades: settings.max_daily_trades,
        max_leverage: settings.max_leverage,
        move_stop_to_breakeven_after_tp1: settings.move_stop_to_breakeven_after_tp1,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت تنظیمات ریسک انجام نشد.");
    }
  }, [token, authHeaders, paperSessionId, paperSessionActive]);

  const loadPaperDailyRisk = useCallback(async () => {
    if (!token || !paperSessionId) return;
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/risk-status?session_id=${paperSessionId}`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperDailyRisk(payload.daily_risk as PaperDailyRiskStatus);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت ریسک روزانه انجام نشد.");
    }
  }, [token, authHeaders, paperSessionId]);

  const setPaperAutoEntry = async (active: boolean, confirmed = false) => {
    if (!token || !paperSession || paperSession.status !== "active" || paperAutoEntrySaving) return;
    if (!confirmed) {
      setConfirmation({ title: active ? "فعال‌سازی ورود خودکار آزمایشی" : "غیرفعال‌سازی ورود خودکار", description: active ? "در صورت فعال بودن تنظیمات لازم در سرور، ربات می‌تواند فرصت‌های معتبر را بدون تأیید جداگانه هر موقعیت در حساب آزمایشی ثبت کند. این گزینه هیچ سفارش واقعی ارسال نمی‌کند و همچنان محدودیت‌های ریسک اعمال می‌شوند." : "ورودهای خودکار جدید غیرفعال می‌شوند؛ مدیریت معاملات آزمایشی باز ادامه دارد.", confirmLabel: active ? "فعال‌سازی ورود خودکار" : "غیرفعال‌سازی", onConfirm: async () => { setConfirmation(null); await setPaperAutoEntry(active, true); } });
      return;
    }
    if (active && (!connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperDailyRisk?.paper_kill_switch_active || !paperDailyRisk?.paper_position_worker_enabled || !paperDailyRisk?.paper_auto_entry_worker_enabled)) {
      setError("برای فعال‌سازی، اتصال READ، تنظیمات ریسک و هزینه ذخیره‌شده، خاموش‌بودن کلید توقف و فعال‌بودن هر دو Worker محلی لازم است.");
      return;
    }
    setPaperAutoEntrySaving(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/auto-entry`, {
        method: "PUT",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ active }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      await loadPaperDailyRisk();
      setNotice(active
        ? "ورود خودکار آزمایشی فعال شد؛ اجرای آن به فعال بودن هر دو worker ورود خودکار و مدیریت موقعیت نیاز دارد؛ هیچ سفارش واقعی ثبت نمی‌شود."
        : "ورود خودکار آزمایشی غیرفعال شد؛ مدیریت موقعیت‌های باز ادامه دارد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "تغییر وضعیت ورود خودکار انجام نشد.");
    } finally {
      setPaperAutoEntrySaving(false);
    }
  };

  const setPaperKillSwitch = async (active: boolean, confirmed = false) => {
    if (!token || !paperSession || paperSession.status !== "active" || paperKillSwitchSaving) return;
    if (!confirmed) {
      setConfirmation({ title: active ? "توقف ورودهای جدید" : "ادامه ورودهای جدید", description: active ? "ثبت موقعیت‌های جدید در حساب آزمایشی متوقف می‌شود؛ موقعیت‌های باز همچنان طبق قواعد مدیریت می‌شوند." : "کلید توقف برداشته می‌شود و ورودهای دستی دوباره امکان‌پذیر خواهند بود؛ محدودیت‌های ریسک پابرجا هستند.", confirmLabel: active ? "توقف ورودهای جدید" : "ادامه ورودها", onConfirm: async () => { setConfirmation(null); await setPaperKillSwitch(active, true); } });
      return;
    }
    setPaperKillSwitchSaving(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/kill-switch`, {
        method: "PUT",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ active }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      await loadPaperDailyRisk();
      setNotice(active
        ? "ورودهای جدید آزمایشی متوقف شدند؛ مدیریت موقعیت‌های باز ادامه دارد."
        : "توقف ورودهای آزمایشی برداشته شد؛ سایر کنترل‌های ریسک همچنان الزامی‌اند.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "تغییر کلید توقف انجام نشد.");
    } finally {
      setPaperKillSwitchSaving(false);
    }
  };

  const loadPaperExecutionCosts = useCallback(async () => {
    if (!token || !paperSessionId || !paperSessionActive) return;
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/execution-costs`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const costs = payload.execution_costs as PaperExecutionCosts | null;
      setPaperExecutionCosts(costs);
      setPaperExecutionCostDraft(costs ? {
        fee_pct: (Number(costs.fee_rate) * 100).toString(),
        exit_slippage_pct: (Number(costs.exit_slippage_rate) * 100).toString(),
      } : { fee_pct: "0.13", exit_slippage_pct: "0.05" });
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت فرض هزینه اجرا انجام نشد.");
    }
  }, [token, authHeaders, paperSessionId, paperSessionActive]);

  const savePaperExecutionCosts = async () => {
    if (!token || !paperSession || paperSession.status !== "active" || paperExecutionCostSaving) return;
    const feePct = normalizeRatePercent(paperExecutionCostDraft.fee_pct, 10);
    const exitPct = normalizeRatePercent(paperExecutionCostDraft.exit_slippage_pct, 5);
    if (feePct === null || exitPct === null) {
      setError("کارمزد باید بین صفر تا ۱۰٪ و اختلاف احتمالی قیمت هنگام خروج بین صفر تا ۵٪ باشد.");
      return;
    }
    setPaperExecutionCostSaving(true);
    setError("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/execution-costs`, {
        method: "PUT",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({
          fee_rate: percentToRate(feePct),
          exit_slippage_rate: percentToRate(exitPct),
        }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperExecutionCosts(payload.execution_costs as PaperExecutionCosts);
      setNotice("برآورد هزینه معاملات آزمایشی ذخیره شد؛ این اعداد تخمینی هستند و نرخ قطعی صرافی نیستند.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "ذخیره فرض هزینه اجرا انجام نشد.");
    } finally {
      setPaperExecutionCostSaving(false);
    }
  };

  const savePaperRiskSettings = async () => {
    if (!token || !paperSession || paperSession.status !== "active" || paperRiskSaving) return;
    setPaperRiskSaving(true);
    setError("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/risk-settings`, {
        method: "PUT", headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ ...paperRiskDraft, allocation_usdt: paperSession.initial_equity }), cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const normalizedSettings = payload.risk_settings as PaperRiskSettings;
      setPaperRiskSettings(normalizedSettings);
      setPaperRiskDraft((current) => ({ ...current, allocation_usdt: normalizedSettings.allocation_usdt, max_margin_per_trade_usdt: normalizedSettings.max_margin_per_trade_usdt, max_margin_per_trade_pct: normalizedSettings.max_margin_per_trade_pct }));
      setPaperRiskSettingsPersisted(true);
      setNotice("محدودیت‌های مدیریت ریسک حساب آزمایشی ذخیره شد؛ اجرای خودکار همچنان غیرفعال است.");
      setPaperRiskPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "ذخیره تنظیمات ریسک انجام نشد.");
    } finally { setPaperRiskSaving(false); }
  };

  const closePaperPosition = async (item: PaperPositionRow, confirmed = false) => {
    if (!token || !paperSession || paperSession.status !== "active" || item.status !== "open" || paperCloseLoading !== null) return;
    if (paperCloseRequests.current.has(item.id)) return;
    if (!confirmed) {
      paperCloseRequests.current.add(item.id);
      setPaperCloseLoading(item.id);
      setError("");
      try {
        const response = await fetch(`${API_URL}/trading-bot/paper/positions/${item.id}/close-preview`, {
          method: "GET",
          headers: authHeaders,
          cache: "no-store",
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(errorText(payload.detail));
        const quote = payload.quote as PaperCloseQuote;
        const pnl = Number(quote.estimated_net_realized_pnl_usdt);
        const pnlText = `${pnl >= 0 ? "+" : ""}${displayAmount(quote.estimated_net_realized_pnl_usdt, 4)} USDT`;
        const fillText = quote.depth_complete
          ? `کل حجم باقی‌مانده (${displayAmount(quote.estimated_filled_quantity, 6)}) در عمق فعلی قابل اجراست.`
          : `عمق فعلی فقط ${displayAmount(quote.estimated_filled_quantity, 6)} از ${displayAmount(quote.requested_quantity, 6)} را پوشش می‌دهد؛ ${displayAmount(quote.estimated_unfilled_quantity, 6)} باقی می‌ماند.`;
        const observed = new Date(quote.observed_at).toLocaleTimeString("fa-IR");
        setConfirmation({
          title: "برآورد قیمت بستن موقعیت دمو",
          description: `برای ${item.symbol} · ${item.timeframe}، قیمت میانگین تخمینی اجرای فوری بر اساس عمق دفتر سفارش: ${displayAmount(quote.estimated_average_exit_price, 6)} USDT. بهترین قیمت خرید/فروش بازار: ${displayAmount(quote.best_bid, 6)} / ${displayAmount(quote.best_ask, 6)} · قیمت میانی: ${displayAmount(quote.mid_price, 6)}. سود/زیان خالص تخمینی پس از بستن مقدار قابل اجرا: ${pnlText}. کارمزد خروج: ${displayAmount(quote.estimated_exit_fee_usdt, 5)} USDT · لغزش تخمینی: ${displayAmount(quote.estimated_exit_slippage_usdt, 5)} USDT. ${fillText} قیمت برآورد در ${observed} دریافت شده و تضمین قیمت نیست؛ هنگام تأیید، دفتر سفارش دوباره خوانده می‌شود و قیمت نهایی ممکن است تغییر کند. این دکمه اجرای فوری شبیه‌سازی‌شده در عمق بازار است، نه سفارش Limit با قیمت ثابت؛ هیچ سفارش واقعی به نوبیتکس ارسال نمی‌شود.`,
          confirmLabel: "تأیید بستن در قیمت بازار",
          onConfirm: async () => { setConfirmation(null); await closePaperPosition(item, true); },
        });
      } catch (err) {
        setError(err instanceof Error ? err.message : "دریافت برآورد قیمت بستن موقعیت انجام نشد.");
      } finally {
        paperCloseRequests.current.delete(item.id);
        setPaperCloseLoading(null);
      }
      return;
    }
    paperCloseRequests.current.add(item.id);
    const idempotencyKey = paperCloseIdempotencyKeys.current.get(item.id) || crypto.randomUUID();
    paperCloseIdempotencyKeys.current.set(item.id, idempotencyKey);
    setPaperCloseLoading(item.id);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/positions/${item.id}/close`, {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ idempotency_key: idempotencyKey }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      paperCloseIdempotencyKeys.current.delete(item.id);
      setNotice(payload.closed
        ? "موقعیت آزمایشی با عمق قابل‌مشاهده بسته شد؛ هیچ سفارش واقعی ارسال نشد."
        : `بخشی از موقعیت آزمایشی بسته شد؛ مقدار باقی‌مانده: ${payload.remaining_quantity}. برای ادامه دوباره اقدام کنید.`);
      await Promise.all([loadPaperSession(), loadPaperPositions(), loadPaperEvents(), loadPaperReport(), loadPaperDailyRisk()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "بستن موقعیت آزمایشی انجام نشد.");
    } finally {
      paperCloseRequests.current.delete(item.id);
      setPaperCloseLoading(null);
    }
  };

  const openPaperOpportunity = async (item: PaperOpportunity, confirmed = false) => {
    if (!token || !paperSession || paperSession.status !== "active") {
      setError("برای ثبت موقعیت، ابتدا یک حساب آزمایشی فعال ایجاد کنید.");
      return;
    }
    if (paperDailyRisk?.paper_auto_entry_enabled) {
      setError("ورود خودکار Paper فعال است؛ برای جلوگیری از تداخل، ثبت دستی تا زمان توقف ورود خودکار غیرفعال است.");
      return;
    }
    if (!paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts) {
      setError("پیش از ثبت موقعیت، تنظیمات ریسک و برآورد هزینه را ذخیره کنید.");
      return;
    }
    if (paperEntryLoading) return;
    if (!connection?.connected) {
      setError("برای کنترل محدودیت حساب، ابتدا اتصال READ نوبیتکس را برقرار کنید.");
      return;
    }
    const key = `${item.market_symbol}-${item.timeframe}`;
    if (paperEntryRequests.current.has(key)) return;
    if (!confirmed) {
      const sizing = await previewPaperOpportunity(item);
      if (!sizing) return;
      setConfirmation({
        title: "تأیید ثبت معامله آزمایشی",
        description: `${item.market_symbol} · ${item.timeframe} · ${item.direction === "long" ? "خرید (Long)" : "فروش (Short)"} · اهرم ${paperRiskSettings.max_leverage}x. قیمت تحلیلی: ${displayAmount(String(item.price), 4)} · حد ضرر: ${displayAmount(String(item.stop_loss), 4)} · هدف: ${displayAmount(String(item.take_profit), 4)}. حجم اسمی محاسبه‌شده: ${displayAmount(sizing.notional_usdt, 4)} USDT · مارجین تخمینی درگیر: ${displayAmount(sizing.margin_required_usdt, 4)} USDT (سقف مارجین: ${displayAmount(paperRiskSettings.max_margin_per_trade_usdt, 4)} USDT) · بودجه زیان تا حد ضرر: ${displayAmount(sizing.risk_budget_usdt, 4)} USDT. سقف مارجین هدف تضمین‌شده نیست؛ اگر حد ضرر دورتر باشد، حجم برای رعایت سقف ریسک کاهش می‌یابد. سرور هنگام ثبت، قیمت/عمق بازار و حجم نهایی را دوباره محاسبه می‌کند؛ مقدار نهایی ممکن است تغییر کند. فقط شبیه‌سازی است؛ هیچ سفارش یا انتقال واقعی ارسال نمی‌شود.`,
        confirmLabel: "تأیید و ثبت آزمایشی",
        onConfirm: async () => { setConfirmation(null); await openPaperOpportunity(item, true); },
      });
      return;
    }
    paperEntryRequests.current.add(key);
    const idempotencyKey = paperEntryIdempotencyKeys.current.get(key) || crypto.randomUUID();
    paperEntryIdempotencyKeys.current.set(key, idempotencyKey);
    setPaperEntryLoading(key);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/positions/open`, {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({
          market_symbol: item.market_symbol,
          timeframe: item.timeframe,
          leverage: paperRiskSettings.max_leverage,
          idempotency_key: idempotencyKey,
        }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      paperEntryIdempotencyKeys.current.delete(key);
      setActiveBotView("trading");
      setNotice(payload.duplicate
        ? `درخواست ${item.market_symbol} قبلاً ثبت شده است؛ موقعیت تکراری ساخته نشد. شناسه موقعیت: #${payload.position_id ?? "—"}.`
        : `موقعیت آزمایشی ${item.market_symbol} · ${item.timeframe} با شناسه #${payload.position_id ?? "—"} ثبت شد. موقعیت در بخش «موقعیت‌های ثبت‌شده در حساب دمو» نمایش داده می‌شود؛ هیچ سفارش واقعی ارسال نشد.`);
      await Promise.all([loadPaperSession(), loadPaperPositions(), loadPaperEvents(), loadPaperReport(), loadPaperDailyRisk()]);
      window.requestAnimationFrame(() => window.requestAnimationFrame(() => document.getElementById("bot-paper-positions")?.scrollIntoView({ behavior: "smooth", block: "start" })));
    } catch (err) {
      setError(err instanceof Error ? err.message : "ثبت موقعیت آزمایشی انجام نشد.");
    } finally {
      paperEntryRequests.current.delete(key);
      setPaperEntryLoading(null);
    }
  };

  const previewPaperOpportunity = async (item: PaperOpportunity): Promise<PaperRiskPreview | null> => {
    if (!token || !paperSession || !paperRiskSettings || paperRiskPreviewLoading) return null;
    const key = `${item.market_symbol}-${item.timeframe}`;
    setPaperRiskPreviewLoading(key);
    setError("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/risk-preview`, {
        method: "POST", headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ side: item.direction, entry_price: String(item.price), stop_loss: String(item.stop_loss), leverage: paperRiskSettings.max_leverage }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const preview = payload.preview as PaperRiskPreview;
      setPaperRiskPreview({ key, data: preview });
      return preview;
    } catch (err) {
      setError(err instanceof Error ? err.message : "محاسبه حجم آزمایشی انجام نشد.");
      return null;
    } finally { setPaperRiskPreviewLoading(null); }
  };

  const loadPaperPositions = useCallback(async (silent = false) => {
    if (!token || !paperSessionId) return;
    if (!silent) setPaperPositionsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/positions?session_id=${paperSessionId}&limit=50`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperPositions(Array.isArray(payload.positions) ? payload.positions : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موقعیت‌های آزمایشی انجام نشد.");
    } finally {
      if (!silent) setPaperPositionsLoading(false);
    }
  }, [token, authHeaders, paperSessionId]);

  const loadPaperEvents = useCallback(async () => {
    if (!token || !paperSessionId) return;
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/events?session_id=${paperSessionId}&limit=30`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const events = Array.isArray(payload.events) ? payload.events as PaperEventRow[] : [];
      if (paperEventSeen.current.sessionId !== paperSessionId) {
        paperEventSeen.current = { sessionId: paperSessionId, ids: new Set(events.map((event) => event.id)) };
      } else {
        const unseen = events.filter((event) => event.event_type === "opportunity_detected" && !paperEventSeen.current.ids.has(event.id));
        if (unseen.length > 0) {
          const firstCandidate = unseen[0].payload?.candidate;
          const candidate = firstCandidate && typeof firstCandidate === "object"
            ? firstCandidate as Record<string, unknown>
            : {};
          const symbol = typeof candidate.market_symbol === "string" ? candidate.market_symbol : "بازار";
          const timeframe = typeof candidate.timeframe === "string" ? candidate.timeframe : "";
          setNewOpportunityAlert(
            unseen.length === 1
              ? "فرصت تازه شناسایی شد: " + symbol + (timeframe ? " · " + timeframe : "") + ". جزئیات را بررسی کنید."
              : unseen.length + " فرصت تازه شناسایی شد؛ جزئیات را در بخش فرصت‌ها بررسی کنید."
          );
        }
        for (const event of events) paperEventSeen.current.ids.add(event.id);
      }
      setPaperEvents(events);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت رویدادهای ربات انجام نشد.");
    }
  }, [token, authHeaders, paperSessionId]);

  const loadPaperCostEvents = useCallback(async () => {
    if (!token || !paperSessionId) return;
    setPaperCostEventsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/cost-events?session_id=${paperSessionId}&limit=50`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperCostEvents(Array.isArray(payload.events) ? payload.events as PaperCostLedgerEvent[] : []);
      setPaperCostSummary(payload.summary && typeof payload.summary === "object" ? payload.summary as PaperCostLedgerSummary : null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت دفتر مالی آزمایشی انجام نشد.");
    } finally {
      setPaperCostEventsLoading(false);
    }
  }, [token, authHeaders, paperSessionId]);

  const loadPaperReport = useCallback(async () => {
    if (!token || !paperSessionId) return;
    setPaperReportLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/report?session_id=${paperSessionId}`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperReport(payload.report && typeof payload.report === "object" ? payload.report as PaperReport : null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت گزارش عملکرد آزمایشی انجام نشد.");
    } finally {
      setPaperReportLoading(false);
    }
  }, [token, authHeaders, paperSessionId]);

  const startPaperSession = async (confirmed = false) => {
    if (!token) return;
    const amount = paperEquityMode === "fixed" ? normalizeUsdtAmount(paperEquity) : null;
    const percentage = Number(paperWalletPercentage);
    if (paperEquityMode === "fixed" && !amount) {
      setError("سرمایه آزمایشی باید یک عدد مثبت به USDT باشد.");
      return;
    }
    if (paperEquityMode === "wallet_pct" && (!Number.isFinite(percentage) || percentage < 0.1 || percentage > 100 || !walletTotalsUsdt?.margin_active_usdt || walletTotalsUsdt.margin_usdt_valuation_complete !== "true")) {
      setError("برای تخصیص درصدی، موجودی فعال با ارزش‌گذاری کامل USDT و درصد معتبر لازم است؛ ابتدا کیف‌پول را به‌روزرسانی کنید.");
      return;
    }
    const estimatedEquity = paperEquityMode === "wallet_pct"
      ? (Number(walletTotalsUsdt?.margin_active_usdt) * percentage / 100).toFixed(4)
      : amount;
    if (!confirmed) {
      const description = paperEquityMode === "wallet_pct"
        ? `سرمایه آزمایشی حساب برابر ${paperWalletPercentage}٪ از موجودی فعال کیف‌پول تعهدی نوبیتکس خواهد بود؛ کیف‌پول اسپات در محاسبه وارد نمی‌شود. برآورد بر اساس آخرین snapshot: ${estimatedEquity} USDT از ${walletTotalsUsdt?.margin_active_usdt} USDT (زمان دریافت: ${walletSnapshotAt ? new Date(walletSnapshotAt).toLocaleString("fa-IR") : "نامشخص"}). سرور پیش از ایجاد حساب موجودی را دوباره می‌خواند؛ اگر ارزش‌گذاری کامل نباشد، درخواست رد می‌شود. هیچ وجهی منتقل نمی‌شود.`
        : `یک حساب آزمایشی مستقل با سرمایه اولیه ${amount} USDT ایجاد می‌شود. این مبلغ فقط برای بررسی آزمایشی است و از کیف‌پول نوبیتکس برداشت یا منتقل نمی‌شود.`;
      setConfirmation({ title: "ایجاد حساب آزمایشی", description: description + " اجرای خودکار نیز فعال نخواهد شد.", confirmLabel: "ایجاد حساب آزمایشی", onConfirm: async () => { setConfirmation(null); await startPaperSession(true); } });
      return;
    }
    setPaperLoading(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/session`, {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify(paperEquityMode === "wallet_pct" ? { initial_equity_mode: "wallet_pct", wallet_percentage: paperWalletPercentage, equity_currency: "USDT" } : { initial_equity_mode: "fixed", initial_equity: amount, equity_currency: "USDT" }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail === "active_paper_session_exists" ? "یک حساب آزمایشی فعال دارید." : errorText(payload.detail));
      setPaperSession(payload.session as PaperSession);
      setPaperPositions([]);
      setNotice("حساب آزمایشی ایجاد شد؛ هنوز پردازش خودکار معاملات فعال نشده است.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "ایجاد حساب آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  };

  const stopPaperSession = async (confirmed = false) => {
    if (!token || !paperSession || paperSession.status !== "active") return;
    if (!confirmed) {
      setConfirmation({ title: "توقف حساب آزمایشی", description: "با توقف حساب، امکان ثبت موقعیت جدید غیرفعال می‌شود. موقعیت‌های باز باید ابتدا بسته شوند؛ این اقدام هیچ سفارش واقعی ارسال نمی‌کند.", confirmLabel: "توقف حساب آزمایشی", onConfirm: async () => { setConfirmation(null); await stopPaperSession(true); } });
      return;
    }
    setPaperLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/session/${paperSession.id}/stop`, {
        method: "POST",
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail === "paper_session_has_open_positions" ? "تا وقتی موقعیت آزمایشی باز دارید، نشست متوقف نمی‌شود." : errorText(payload.detail));
      setPaperSession(payload.session as PaperSession);
      setNotice("حساب آزمایشی متوقف شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "توقف حساب آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  };

  const loadPaperOpportunities = async () => {
    if (!token) {
      setError("نشست کاربری معتبر نیست؛ دوباره وارد حساب شوید.");
      return;
    }
    if (!paperSession || paperSession.status !== "active") {
      setError("برای بررسی فرصت‌ها، ابتدا یک حساب آزمایشی فعال ایجاد کنید.");
      return;
    }
    if (paperOpportunityRequest.current) return;
    paperOpportunityRequest.current = true;
    setPaperOpportunityLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/opportunities`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = payload.detail;
        throw new Error(detail === "active_paper_session_required"
          ? "ابتدا حساب آزمایشی فعال ایجاد کنید."
          : errorText(detail));
      }
      setPaperOpportunities(payload as PaperOpportunityResult);
      setNotice("بررسی فرصت‌ها تکمیل شد؛ این فهرست فقط غربال‌گری تحلیلی است و معامله‌ای ایجاد نکرده است.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "بررسی فرصت‌های آزمایشی انجام نشد.");
    } finally {
      paperOpportunityRequest.current = false;
      setPaperOpportunityLoading(false);
    }
  };

  const loadMarginMarkets = useCallback(async () => {
    if (!token) return;
    setMarketLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/account/margin-markets`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setMarginMarkets(Array.isArray(payload.markets) ? payload.markets : []);
      setMarginPools(Array.isArray(payload.pools) ? payload.pools : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "بررسی بازارهای تعهدی انجام نشد.");
    } finally {
      setMarketLoading(false);
    }
  }, [token, authHeaders]);

  const loadConnection = useCallback(async () => {
    if (!token) {
      setLoading(false);
      setError("نشست کاربری معتبر نیست؛ دوباره وارد حساب شوید.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/connection`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const current = payload.connection as Connection;
      setConnection(current);
      if (current?.connected) {
        void loadWallets();
        void loadPositions();
        void loadTransferHistory(current.permissions?.includes("WALLET_TRANSFER") === true);
      } else {
        setWallets([]);
        setWalletTotals(null);
        setWalletTotalsUsdt(null);
        setWalletSnapshotAt(null);
        setAccountValueChange(null);
        setPositions([]);
        void loadTransferHistory(false);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت اتصال انجام نشد.");
    } finally {
      setLoading(false);
    }
  }, [token, authHeaders, loadWallets, loadPositions, loadTransferHistory]);

  useEffect(() => {
    let cancelled = false;
    void Promise.resolve().then(() => {
      if (cancelled) return;
      void loadConnection();
      void loadPaperSession();
    });
    return () => { cancelled = true; };
  }, [loadConnection, loadPaperSession]);

  useEffect(() => {
    if (!paperSessionId) return;
    let cancelled = false;
    void Promise.resolve().then(() => {
      if (cancelled) return;
      void loadPaperPositions();
      void loadPaperEvents();
      void loadPaperCostEvents();
      void loadPaperReport();
      void loadPaperRiskSettings();
      void loadPaperExecutionCosts();
      void loadPaperDailyRisk();
    });
    return () => { cancelled = true; };
  }, [paperSessionId, loadPaperPositions, loadPaperEvents, loadPaperCostEvents, loadPaperReport, loadPaperRiskSettings, loadPaperExecutionCosts, loadPaperDailyRisk]);

  useEffect(() => {
    if (!paperSessionId) return;
    // Do not poll event history while the tab is hidden; refresh immediately
    // when the user returns so the visible audit trail stays current.
    const refreshVisibleEvents = () => {
      if (document.visibilityState === "visible") {
        void loadPaperEvents();
        void loadPaperCostEvents();
      }
    };
    const timer = window.setInterval(refreshVisibleEvents, 15000);
    document.addEventListener("visibilitychange", refreshVisibleEvents);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshVisibleEvents);
    };
  }, [paperSessionId, loadPaperEvents, loadPaperCostEvents]);

  // Refresh marks only while the page is visible; a 10-second cadence avoids unnecessary background API traffic.
  useEffect(() => {
    if (!paperSessionId || paperSession?.status !== "active") return;
    const refreshVisiblePositions = () => {
      if (document.visibilityState === "visible") void loadPaperPositions(true);
    };
    const timer = window.setInterval(refreshVisiblePositions, 10000);
    document.addEventListener("visibilitychange", refreshVisiblePositions);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshVisiblePositions);
    };
  }, [paperSessionId, paperSession?.status, loadPaperPositions]);

  const handleConnect = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!publicKey.trim() || !privateKey) {
      setError("کلید عمومی و کلید خصوصی هر دو الزامی هستند.");
      return;
    }
    if (!token) {
      setError("نشست کاربری معتبر نیست؛ دوباره وارد حساب شوید.");
      return;
    }
    setConfirmation({
      title: "تأیید اتصال نوبیتکس",
      description: allowWalletTransfer
        ? "کلید با مجوزهای READ و WALLET_TRANSFER ثبت می‌شود. READ فقط موجودی و موقعیت‌ها را می‌خواند؛ WALLET_TRANSFER فقط انتقال داخلی بین کیف‌پول‌های خود حساب را ممکن می‌کند و برداشت خارجی یا معامله را فعال نمی‌کند. این مجوز را فقط اگر واقعاً برای تست لازم دارید انتخاب کنید."
        : "کلید فقط با مجوز READ ثبت می‌شود تا موجودی و موقعیت‌ها خوانده شوند. هیچ مجوز معامله، برداشت یا انتقال وجه درخواست نمی‌شود.",
      confirmLabel: allowWalletTransfer ? "تأیید اتصال با انتقال داخلی" : "تأیید اتصال فقط‌خواندنی",
      onConfirm: async () => { setConfirmation(null); await connectNobitex(); },
    });
  };

  const connectNobitex = async () => {
    if (!token) return;
    setConnecting(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/connection`, {
        method: "PUT",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({
          public_key: publicKey.trim(),
          private_key: privateKey,
          permissions: allowWalletTransfer ? ["READ", "WALLET_TRANSFER"] : ["READ"],
        }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const connected = payload.connection as Connection;
      setConnection(connected);
      void loadWallets();
      void loadPositions();
      void loadTransferHistory(connected.permissions?.includes("WALLET_TRANSFER") === true);
      setPublicKey("");
      setWallets([]);
      setWalletTotals(null);
      setWalletTotalsUsdt(null);
      setWalletSnapshotAt(null);
      setAccountValueChange(null);
      setMarginMarkets([]);
      setNotice("حساب نوبیتکس با موفقیت اعتبارسنجی و متصل شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "اتصال حساب انجام نشد.");
    } finally {
      // Never persist the private key in browser storage or leave it in the form.
      setPrivateKey("");
      setConnecting(false);
    }
  };

  const performDisconnect = async () => {
    if (!token) return;
    setDisconnecting(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/connection`, {
        method: "DELETE",
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setConnection(payload.connection as Connection);
      setWallets([]);
      setWalletTotals(null);
      setWalletTotalsUsdt(null);
      setWalletSnapshotAt(null);
      setPositions([]);
      setMarginMarkets([]);
      void loadTransferHistory(false);
      setPrivateKey("");
      setPublicKey("");
      setNotice("اتصال قطع شد و اطلاعات کلید از رکورد فعال پاک شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "قطع اتصال انجام نشد.");
    } finally {
      setDisconnecting(false);
    }
  };

  const handleDisconnect = async () => {
    if (!token) return;
    setConfirmation({ title: "قطع اتصال نوبیتکس", description: "اتصال حساب قطع و کلید ذخیره‌شده در تریدمون از رکورد فعال حذف می‌شود. حساب آزمایشی و سوابق آن حذف نمی‌شوند.", confirmLabel: "قطع اتصال", onConfirm: async () => { setConfirmation(null); await performDisconnect(); } });
  };

  const handleWalletTransfer = async (confirmed = false) => {
    if (!token || !connection?.permissions?.includes("WALLET_TRANSFER")) {
      setError("برای انتقال داخلی باید مجوز WALLET_TRANSFER روی کلید نوبیتکس فعال باشد.");
      return;
    }
    if (transferPendingReconciliation) {
      setError("یک انتقال با نتیجه نامشخص وجود دارد؛ تا تطبیق آن انتقال جدید انجام ندهید.");
      return;
    }
    const normalizedAmount = normalizeUsdtAmount(transferAmount);
    if (!normalizedAmount) {
      setError("مبلغ USDT معتبر وارد کنید.");
      return;
    }
    if (!transferConfirmed || transferConfirmationPhrase.trim() !== "انتقال داخلی") {
      setError("تأیید انتقال و عبارت «انتقال داخلی» الزامی است.");
      return;
    }
    if (!confirmed) {
      setConfirmation({ title: "تأیید نهایی انتقال داخلی", description: `انتقال ${normalizedAmount} USDT از کیف‌پول ${transferSource === "spot" ? "اسپات" : "تعهدی"} به کیف‌پول ${transferSource === "spot" ? "تعهدی" : "اسپات"} انجام می‌شود. انتقال فقط بین کیف‌پول‌های خود حساب نوبیتکس است، برداشت خارجی نیست؛ با این حال موجودی قابل‌استفاده را تغییر می‌دهد. در صورت نامشخص بودن نتیجه، انتقال مجدد انجام ندهید تا تطبیق شود.`, confirmLabel: "تأیید انتقال", onConfirm: async () => { setConfirmation(null); await handleWalletTransfer(true); } });
      return;
    }
    const idempotencyKey = transferIdempotencyKey || crypto.randomUUID();
    setTransferIdempotencyKey(idempotencyKey);
    setTransferLoading(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/account/transfers`, {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({
          currency: "usdt",
          amount: normalizedAmount,
          source_wallet: transferSource,
          destination_wallet: transferSource === "spot" ? "margin" : "spot",
          idempotency_key: idempotencyKey,
          confirmed: true,
          confirmation_phrase: "انتقال داخلی",
        }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = payload.detail;
        const code = typeof detail === "object" && detail !== null ? detail.code : detail;
        const existingStatus = typeof detail === "object" && detail !== null ? detail.status : null;
        const ambiguous = response.status >= 500
          || code === "transfer_outcome_unknown_reconcile_before_retry"
          || (code === "transfer_requires_reconciliation" && (existingStatus === "pending" || existingStatus === "unknown"));
        if (ambiguous) {
          setTransferPendingReconciliation(true);
          setNotice("نتیجه انتقال هنوز قطعی نیست. موجودی هر دو کیف‌پول را بررسی کنید و درخواست را تکرار نکنید.");
          void loadTransferHistory(hasWalletTransferPermission);
          void loadWallets();
          return;
        }
        setTransferIdempotencyKey(null);
        setError(errorText(detail));
        return;
      }
      setTransferIdempotencyKey(null);
      setTransferPendingReconciliation(false);
      setTransferAmount("");
      setTransferConfirmed(false);
      setTransferConfirmationPhrase("");
      setNotice("نوبیتکس انتقال داخلی را پذیرفت. برای تطبیق نهایی، موجودی هر دو کیف‌پول را تازه‌سازی کنید.");
      await Promise.all([loadTransferHistory(hasWalletTransferPermission), loadWallets()]);
    } catch {
      // A browser/network failure after dispatch is ambiguous: retain the same
      // idempotency key and block new transfers until history is reconciled.
      setTransferPendingReconciliation(true);
      setNotice("ارتباط هنگام انتقال قطع شد؛ نتیجه نامشخص است. درخواست را دوباره ارسال نکنید و موجودی/تاریخچه را بررسی کنید.");
      void loadTransferHistory(hasWalletTransferPermission);
    } finally {
      setTransferLoading(false);
    }
  };

  const groupedWallets = useMemo(() => ({
    spot: wallets.filter((wallet) => wallet.type === "spot"),
    margin: wallets.filter((wallet) => wallet.type === "margin"),
  }), [wallets]);

  return (
    <section id="bot-center-panel" data-trading-bot="true" data-bot-view={activeBotView} className="tm-bot-shell space-y-4 sm:space-y-5" dir="rtl">
      <div className="relative overflow-hidden rounded-2xl border border-[#d6ad60]/20 bg-[#101d28] p-4 sm:p-6">
        <div className="pointer-events-none absolute -left-12 -top-16 h-44 w-44 rounded-full border border-[#d6ad60]/10" />
        <div className="relative flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-[#d6ad60]/25 bg-[#d6ad60]/10 text-[#e2c17e]">
            <BotIcon />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-black text-white sm:text-lg">ربات معامله‌گر تریدمون</h2>
              <span className="rounded-full border border-sky-400/20 bg-sky-400/10 px-2 py-1 text-[9px] font-bold text-sky-300">حساب آزمایشی · نوبیتکس</span>
            </div>
            <p className="mt-2 max-w-3xl text-[11px] leading-6 text-slate-300 sm:text-xs">
              موجودی حساب را ببینید، فرصت‌های تعهدی را با موتور تحلیل تریدمون بررسی کنید و معاملات را فقط در حساب آزمایشی مدیریت کنید. سفارش واقعی و برداشت خارجی غیرفعال‌اند.
            </p>
          </div>
        </div>
      </div>

      <div className="tm-bot-overview">
        <div className="tm-bot-overview-head">
          <div>
            <p className="tm-bot-eyebrow">مرکز کنترل تریدمون</p>
            <h3 className="tm-bot-overview-title">وضعیت ربات در یک نگاه</h3>
            <p className="tm-bot-overview-copy">
              {connection?.connected
                ? paperSession?.status === "active"
                  ? "حساب متصل است و محیط شبیه‌سازی آماده بررسی فرصت‌هاست."
                  : "حساب نوبیتکس متصل است؛ برای شروع، حساب آزمایشی را از بخش مدیریت ربات فعال کنید."
                : "برای دیدن موجودی و بررسی شرایط حساب، ابتدا اتصال امن نوبیتکس را انجام دهید."}
            </p>
          </div>
          <span className={`tm-bot-status ${connection?.connected ? "is-connected" : "is-disconnected"}`}>
            <span className="tm-bot-status-dot" />
            {connection?.connected ? "نوبیتکس متصل" : "حساب متصل نیست"}
          </span>
        </div>
        <div className="tm-bot-overview-grid">
          <div className="tm-bot-metric">
            <span className="tm-bot-metric-label">ارزش تقریبی کل دارایی</span>
            <strong className="tm-bot-metric-value" dir="ltr">
              {walletTotals ? `${displayAmount(walletTotals.total, 0)} تومان` : "—"}
            </strong>
            <span className="tm-bot-metric-hint">{wallets.length ? `${wallets.length} ردیف موجودی از نوبیتکس` : "پس از دریافت موجودی نمایش داده می‌شود"}</span>
          </div>
          <div className="tm-bot-metric">
            <span className="tm-bot-metric-label">وضعیت محیط ربات</span>
            <strong className="tm-bot-metric-value">{paperSession?.status === "active" ? "حساب آزمایشی فعال" : paperSession?.status === "stopped" ? "نشست متوقف" : "هنوز شروع نشده"}</strong>
            <span className="tm-bot-metric-hint">معامله واقعی و برداشت غیرفعال است</span>
          </div>
          <div className="tm-bot-metric">
            <span className="tm-bot-metric-label">معاملات باز در نوبیتکس</span>
            <strong className="tm-bot-metric-value">{positions.length.toLocaleString("fa-IR")}</strong>
            <span className="tm-bot-metric-hint">اطلاعات فقط‌خواندنی حساب</span>
          </div>
        </div>
        <div className="tm-bot-overview-actions">
          <p>{connection?.connected ? "اطلاعات حساب فقط هنگام درخواست شما تازه‌سازی می‌شود." : "اتصال فقط‌خواندنی برای مشاهده امن اطلاعات کافی است."}</p>
          <Button type="button" onClick={() => void loadWallets()} disabled={!connection?.connected || walletLoading} variant="outline" className="tm-bot-refresh">
            {walletLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
            به‌روزرسانی موجودی
          </Button>
        </div>
      </div>

      {activeBotView === "dashboard" && (
        <section data-bot-section="demo-summary" className="rounded-2xl border border-white/[0.08] bg-[#0b1620] p-4" aria-labelledby="bot-recent-demo-title">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 id="bot-recent-demo-title" className="text-sm font-bold text-white">آخرین معاملات آزمایشی</h3>
              <p className="mt-1 text-[10px] text-slate-500">نتایج این بخش فقط در حساب آزمایشی ثبت می‌شوند و با معاملات واقعی صرافی تفاوت دارند.</p>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-[9px] text-slate-500">باز: {paperPositions.filter((item) => item.status === "open").length} · بسته: {paperPositions.filter((item) => item.status === "closed").length}</span>
              <Button type="button" variant="outline" onClick={() => setActiveBotView("trading")} className="h-8 border-white/10 px-3 text-[10px] text-slate-200">مشاهده همه</Button>
            </div>
          </div>
          {paperPositions.filter((item) => item.status === "open").length === 0 ? (
            <p className="rounded-lg border border-dashed border-white/10 p-3 text-[10px] text-slate-500">
              {paperSession ? "در حال حاضر موقعیت آزمایشی بازی ندارید؛ تعداد معاملات بسته‌شده در خلاصه بالا مشخص است." : "پس از ایجاد حساب آزمایشی، موقعیت‌های باز اینجا نمایش داده می‌شوند."}
            </p>
          ) : (
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {paperPositions.filter((item) => item.status === "open").slice(0, 3).map((item) => (
                <div key={item.id} className="rounded-xl border border-white/[0.06] bg-black/10 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-white" dir="ltr">{item.symbol}</span>
                    <span className={item.status === "open" ? "rounded-full bg-emerald-500/10 px-2 py-1 text-[9px] text-emerald-300" : "rounded-full bg-white/[0.06] px-2 py-1 text-[9px] text-slate-400"}>{item.status === "open" ? "باز" : "بسته"}</span>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5"><span className="text-[9px] text-slate-500">{item.timeframe}</span><span className={`rounded-md border px-2 py-0.5 text-[9px] font-bold ${item.side === "long" ? "border-emerald-400/25 bg-emerald-400/10 text-emerald-300" : "border-rose-400/25 bg-rose-400/10 text-rose-300"}`}>{item.side === "long" ? "خرید" : "فروش"}</span></div>
                  <p className="mt-2 text-[9px] text-slate-500">سود و زیان خالص</p>
                  <p className="font-mono text-sm font-bold text-white" dir="ltr">{displayAmount(item.live_net_equity_pnl_estimate ?? item.net_equity_pnl, 3)} USDT</p>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      <div role="tablist" aria-label="بخش‌های ربات معامله‌گر" className="grid grid-cols-2 gap-2 rounded-xl border border-white/[0.08] bg-[#0b1620] p-1.5 sm:grid-cols-5">
        {([
          { id: "dashboard", label: "داشبورد", icon: Wallet },
          { id: "settings", label: "تنظیمات", icon: Settings2 },
          { id: "trading", label: "معاملات آزمایشی", icon: Activity },
          { id: "main", label: "معاملات اسپات", icon: LockKeyhole },
          { id: "reports", label: "گزارش‌ها", icon: FileText },
        ] as const).map((tab) => {
          const Icon = tab.icon;
          return (
            <button key={tab.id} type="button" role="tab" id={`bot-tab-${tab.id}`} aria-controls="bot-view-content" aria-selected={activeBotView === tab.id} onClick={() => setActiveBotView(tab.id)}
              className={`flex min-h-11 items-center justify-center gap-2 rounded-lg px-2 text-xs font-bold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60] ${activeBotView === tab.id ? "bg-[#c6a15b] text-[#111720]" : "text-slate-400 hover:bg-white/[0.05] hover:text-white"}`}>
              <Icon className="h-3.5 w-3.5" /> {tab.label}
            </button>
          );
        })}
      </div>
      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-red-500/20 bg-red-500/[0.07] p-2.5 text-[11px] leading-5 text-red-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
          <span>{error}</span>
        </div>
      )}
      {notice && (
        <div role="status" className="flex items-start gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/[0.07] p-2.5 text-[11px] leading-5 text-emerald-200">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
          <span>{notice}</span>
        </div>
      )}
      {newOpportunityAlert && (
        <div role="status" aria-live="polite" className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/[0.06] p-2.5 text-[11px] text-emerald-100">
          <span className="flex min-w-0 items-center gap-2"><CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-300" />{newOpportunityAlert}</span>
          <div className="flex shrink-0 items-center gap-2">
            <Button type="button" onClick={() => document.getElementById("bot-opportunities")?.scrollIntoView({ behavior: "smooth", block: "center" })} className="h-8 bg-emerald-500/15 px-3 text-[11px] text-emerald-100 hover:bg-emerald-500/25">مشاهده فرصت‌ها</Button>
            <Button type="button" variant="ghost" onClick={() => setNewOpportunityAlert(null)} className="h-8 px-2 text-[11px] text-slate-400">بستن</Button>
          </div>
        </div>
      )}

      <style>{`
        [data-trading-bot="true"][data-bot-view="dashboard"] [data-bot-section="paper-engine"],
        [data-trading-bot="true"][data-bot-view="dashboard"] [data-bot-section="market-check"] { display: none !important; }

        [data-trading-bot="true"][data-bot-view="main"] [data-bot-section] { display: none !important; }

        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="demo-summary"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="account"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="paper-engine-heading"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="wallets"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="paper-positions"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="cost-ledger"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="events"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="opportunities"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="report"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="market-check"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="setup-guide"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="session-setup"] { display: none !important; }

        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="demo-summary"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="advanced-settings"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="account"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="wallets"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="preferences"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="risk"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="costs"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="cost-ledger"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="events"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="report"] { display: none !important; }

        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="demo-summary"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="advanced-settings"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="account"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="paper-engine-heading"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="paper-session-summary"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="wallets"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="preferences"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="risk"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="costs"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="cost-ledger"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="events"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="paper-positions"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="opportunities"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="market-check"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="setup-guide"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="session-setup"] { display: none !important; }

        [data-trading-bot="true"][data-bot-view="dashboard"] [data-bot-section="spot-coming-soon"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="spot-coming-soon"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="spot-coming-soon"] { display: none !important; }
      `}</style>

      <div id="bot-view-content" role="tabpanel" tabIndex={0} aria-labelledby={`bot-tab-${activeBotView}`}>
      {activeBotView === "main" && (
        <section className="rounded-2xl border border-amber-500/20 bg-amber-500/[0.04] p-5 sm:p-6" aria-labelledby="bot-main-locked-title">
          <div className="flex items-start gap-3">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-amber-500/20 bg-amber-500/[0.06] text-amber-200"><LockKeyhole className="h-5 w-5" /></span>
            <div>
              <h3 id="bot-main-locked-title" className="text-sm font-bold text-white">معاملات اسپات · در حال توسعه</h3>
              <p className="mt-2 text-xs leading-7 text-slate-300">زیرساخت اسپات به‌صورت مستقل از معاملات تعهدی طراحی می‌شود: کیف‌پول اسپات، سفارش‌ها، پرشدن جزئی، کارمزد، لغو سفارش، دفتر معاملات و محاسبه سود و زیان جداگانه. در این مرحله فقط حساب آزمایشی تعهدی فعال است.</p>
              <p className="mt-2 text-[11px] leading-6 text-amber-200/80">تا تکمیل مدل سفارش و تطبیق موجودی، این بخش فقط نمای توسعه است؛ هیچ سفارش واقعی اسپات یا تعهدی ارسال نمی‌شود.</p>
            </div>
          </div>
        </section>
      )}
      {activeBotView === "settings" && !paperSession && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-sky-400/15 bg-sky-400/[0.04] p-3">
          <p className="text-[11px] leading-6 text-sky-100">برای دسترسی به تنظیمات پیشرفته، ابتدا یک حساب دمو بسازید. پس از ساخت حساب، تنظیمات ریسک و هزینه در همین تب نمایش داده می‌شوند.</p>
          <Button type="button" onClick={() => setActiveBotView("trading")} className="h-8 bg-[#c6a15b] px-3 text-[10px] font-bold text-[#101827]">ساخت حساب دمو</Button>
        </div>
      )}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <div data-bot-section="account" className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
          <div className="mb-4 flex items-center justify-between gap-2">
            <h3 id="bot-connect" className="flex items-center gap-2 text-sm font-bold text-white">
              <KeyRound className="h-4 w-4 text-[#d6ad60]" />
              اتصال حساب نوبیتکس
            </h3>
            {loading ? (
              <Loader2 className="h-4 w-4 animate-spin text-slate-500" />
            ) : connection?.connected ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/20 bg-emerald-500/10 px-2 py-1 text-[10px] font-bold text-emerald-300">
                <CheckCircle2 className="h-3 w-3" /> متصل
              </span>
            ) : (
              <span className="rounded-full border border-white/10 bg-white/[0.04] px-2 py-1 text-[10px] text-slate-400">متصل نیست</span>
            )}
          </div>

          {connection?.connected ? (
            <div className="space-y-4">
              <div className="rounded-xl border border-emerald-500/15 bg-emerald-500/[0.05] p-3">
                <p className="text-[10px] text-slate-400">کلید عمومی متصل</p>
                <p className="mt-1 font-mono text-sm text-white" dir="ltr">{connection.public_key_masked || "••••"}</p>
                <p className="mt-2 text-[10px] text-slate-500">
                  مجوزهای ثبت‌شده: {(connection.permissions || ["READ"]).join("، ")}
                </p>
                {connection.last_verified_at && (
                  <p className="mt-1 text-[10px] text-slate-500">
                    آخرین اعتبارسنجی: {new Date(connection.last_verified_at).toLocaleString("fa-IR")}
                  </p>
                )}
              </div>
              <div className="flex flex-col gap-2 sm:flex-row">
                <Button type="button" onClick={() => void loadWallets()} disabled={walletLoading} variant="outline" className="flex-1 border-white/10 text-white hover:bg-white/5">
                  {walletLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
                  به‌روزرسانی موجودی
                </Button>
                <Button type="button" onClick={() => void handleDisconnect()} disabled={disconnecting} variant="destructive" className="flex-1">
                  {disconnecting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Unplug className="h-4 w-4" />}
                  قطع اتصال
                </Button>
              </div>
              {connection.permissions?.includes("WALLET_TRANSFER") ? (
                <div className="space-y-3 rounded-xl border border-amber-400/15 bg-amber-400/[0.035] p-3">
                  <div>
                    <h4 className="text-[11px] font-bold text-amber-100">انتقال داخلی بین کیف‌پول‌ها</h4>
                    <p className="mt-1 text-[9px] leading-5 text-slate-400">فقط USDT بین اسپات و تعهدی حساب خودتان؛ هیچ برداشت خارجی یا انتقال خودکار انجام نمی‌شود.</p>
                  </div>
                  {transferEnabled ? (transferPendingReconciliation ? (
                    <div className="rounded-lg border border-amber-400/25 bg-amber-400/[0.08] p-3 text-[10px] leading-6 text-amber-100">
                      یک انتقال با نتیجه نامشخص یا در انتظار تطبیق ثبت شده است. درخواست جدید مسدود است؛ ابتدا موجودی و سابقه نوبیتکس را بررسی کنید. همان درخواست را دوباره ارسال نکنید.
                    </div>
                  ) : (
                    <div className="grid gap-2 sm:grid-cols-2">
                      <div>
                        <label className="mb-1 block text-[9px] text-slate-400">کیف‌پول مبدأ</label>
                        <select
                          value={transferSource}
                          onChange={(event) => setTransferSource(event.target.value as "spot" | "margin")}
                          className="h-9 w-full rounded-lg border border-white/10 bg-[#09131d] px-2 text-[10px] text-white"
                        >
                          <option value="spot">اسپات</option>
                          <option value="margin">تعهدی</option>
                        </select>
                      </div>
                      <div>
                        <label className="mb-1 block text-[9px] text-slate-400">کیف‌پول مقصد</label>
                        <div className="flex h-9 items-center rounded-lg border border-white/10 bg-[#09131d] px-2 text-[10px] text-slate-300">
                          {transferSource === "spot" ? "تعهدی" : "اسپات"}
                        </div>
                      </div>
                      <div>
                        <label htmlFor="bot-transfer-amount" className="mb-1 block text-[9px] text-slate-400">مبلغ انتقال (USDT)</label>
                        <Input
                          id="bot-transfer-amount"
                          value={transferAmount}
                          onChange={(event) => setTransferAmount(event.target.value)}
                          inputMode="decimal"
                          dir="ltr"
                          placeholder="10.00"
                          className="h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white"
                        />
                      </div>
                      <div>
                        <label htmlFor="bot-transfer-confirmation" className="mb-1 block text-[9px] text-slate-400">برای تأیید بنویسید: انتقال داخلی</label>
                        <Input
                          id="bot-transfer-confirmation"
                          value={transferConfirmationPhrase}
                          onChange={(event) => setTransferConfirmationPhrase(event.target.value)}
                          autoComplete="off"
                          className="h-9 border-white/10 bg-[#09131d] text-xs text-white"
                          placeholder="انتقال داخلی"
                        />
                      </div>
                      <label className="sm:col-span-2 flex items-start gap-2 text-[9px] leading-5 text-slate-400">
                        <input
                          type="checkbox"
                          checked={transferConfirmed}
                          onChange={(event) => setTransferConfirmed(event.target.checked)}
                          className="mt-1 accent-[#d6ad60]"
                        />
                        مبلغ و جهت انتقال را بررسی کرده‌ام و این انتقال داخلی را شخصاً تأیید می‌کنم.
                      </label>
                      {transferSource === "margin" && positions.length > 0 && (
                        <p className="sm:col-span-2 text-[9px] text-amber-200">به دلیل وجود موقعیت تعهدی باز، انتقال از تعهدی به اسپات توسط سرور مسدود خواهد شد.</p>
                      )}
                      <Button
                        type="button"
                        onClick={() => void handleWalletTransfer()}
                        disabled={transferLoading || !transferAmount.trim() || !transferConfirmed || transferConfirmationPhrase.trim() !== "انتقال داخلی"}
                        className="sm:col-span-2 h-9 bg-[#c6a15b] text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]"
                      >
                        {transferLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                        تأیید و انتقال داخلی USDT
                      </Button>
                    </div>
                  )) : (
                    <div className="rounded-lg border border-sky-400/15 bg-sky-400/[0.04] p-3 text-[10px] leading-6 text-sky-100">
                      مجوز انتقال داخلی روی کلید ثبت شده است، اما اجرای انتقال تا پایان اعتبارسنجی testnet توسط تیم توسعه غیرفعال نگه داشته شده است. در این مرحله فقط مشاهده موجودی و موقعیت‌ها فعال است.
                    </div>
                  )}
                  <div className="border-t border-white/[0.07] pt-2">
                    <div className="mb-2 flex items-center justify-between">
                      <span className="text-[9px] font-semibold text-slate-300">تاریخچه انتقال‌ها</span>
                      <button type="button" onClick={() => void loadTransferHistory(hasWalletTransferPermission)} disabled={transferHistoryLoading} className="text-[9px] text-slate-400 hover:text-white">بروزرسانی</button>
                    </div>
                    {transferHistory.length === 0
                      ? <p className="text-[9px] text-slate-500">هنوز انتقالی ثبت نشده است.</p>
                      : <div className="space-y-1.5">
                          {transferHistory.slice(0, 5).map((item) => (
                            <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white/[0.025] px-2.5 py-2 text-[9px]">
                              <span className="font-mono text-slate-200" dir="ltr">{item.amount} USDT</span>
                              <span className="text-slate-400">{item.source_wallet === "spot" ? "اسپات" : "تعهدی"} ← {item.destination_wallet === "spot" ? "اسپات" : "تعهدی"}</span>
                              <span className={item.status === "completed" ? "text-emerald-300" : item.status === "failed" ? "text-rose-300" : "text-amber-200"}>
                                {item.status === "completed" ? "پذیرفته‌شده" : item.status === "failed" ? "ناموفق" : item.status === "unknown" ? "نیازمند تطبیق" : "در انتظار"}
                              </span>
                              <time className="text-slate-500" dir="ltr">{item.created_at ? new Date(item.created_at).toLocaleString("fa-IR") : "—"}</time>
                            </div>
                          ))}
                        </div>}
                  </div>
                </div>
              ) : (
                <div className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-3 text-[9px] leading-5 text-slate-500">
                  اتصال فعلی فقط مجوز READ دارد. برای فعال‌کردن انتقال داخلی، اتصال را قطع و هنگام اتصال مجدد گزینه WALLET_TRANSFER را آگاهانه انتخاب کنید. این مجوز برداشت خارجی ایجاد نمی‌کند.
                </div>
              )}
            </div>
          ) : (
            <form onSubmit={handleConnect} className="space-y-3">
              <div>
                <label htmlFor="nobitex-public-key" className="mb-1.5 block text-[11px] font-medium text-slate-300">کلید عمومی اتصال</label>
                <Input
                  id="nobitex-public-key"
                  value={publicKey}
                  onChange={(event) => setPublicKey(event.target.value)}
                  autoComplete="off"
                  spellCheck={false}
                  dir="ltr"
                  placeholder="Public Key"
                  className="h-10 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white"
                />
              </div>
              <div>
                <label htmlFor="nobitex-private-key" className="mb-1.5 block text-[11px] font-medium text-slate-300">کلید خصوصی اتصال</label>
                <Input
                  id="nobitex-private-key"
                  type="password"
                  value={privateKey}
                  onChange={(event) => setPrivateKey(event.target.value)}
                  autoComplete="new-password"
                  spellCheck={false}
                  dir="ltr"
                  placeholder="Private Key"
                  className="h-10 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white"
                />
              </div>
              <div className="rounded-xl border border-sky-400/15 bg-sky-400/[0.05] p-3 text-[10px] leading-6 text-slate-300">
                <div className="mb-1 flex items-center gap-1.5 font-bold text-sky-300">
                  <ShieldCheck className="h-3.5 w-3.5" /> دسترسی موردنیاز
                </div>
                مجوز <bdi className="font-mono text-white">READ</bdi> برای مشاهده موجودی و موقعیت‌ها لازم است. مجوز معامله و برداشت خارجی هرگز برای این اتصال درخواست نمی‌شود.
                <span className="mt-1 block">انتقال داخلی به‌صورت پیش‌فرض غیرفعال است؛ فقط در صورت انتخاب مجوز اختیاری زیر، انتقال USDT بین کیف‌پول‌های داخلی با تأیید جداگانه شما ممکن می‌شود.</span>
                <span className="mt-1 block">اگر هنگام اتصال با خطای محدودیت IP روبه‌رو شدید، راهنمای رسمی نوبیتکس را بررسی کنید یا با پشتیبانی تریدمون تماس بگیرید.</span>
                <a href="https://apidocs.nobitex.ir/api_key/api-key-guide" target="_blank" rel="noreferrer" className="mt-1 inline-block font-semibold text-sky-300 underline underline-offset-2">راهنمای رسمی ساخت API Key</a>
              </div>
              <label className="flex items-start gap-2 rounded-lg border border-white/10 bg-white/[0.02] p-2.5 text-[10px] leading-5 text-slate-300">
                <input
                  type="checkbox"
                  checked={allowWalletTransfer}
                  onChange={(event) => setAllowWalletTransfer(event.target.checked)}
                  className="mt-1 accent-[#d6ad60]"
                />
                <span>
                  مجوز اختیاری <bdi className="font-mono text-amber-200">WALLET_TRANSFER</bdi> را فعال می‌کنم؛ فقط انتقال USDT بین کیف‌پول‌های داخلی اسپات و تعهدی، با تأیید مجدد در هر انتقال. برداشت به آدرس خارجی و معامله خودکار مجاز نمی‌شود.
                </span>
              </label>
              <Button type="submit" disabled={connecting || loading || !publicKey.trim() || !privateKey} className="h-10 w-full bg-[#c6a15b] font-bold text-[#030712] hover:bg-[#d0ad6c]">
                {connecting ? <Loader2 className="h-4 w-4 animate-spin" /> : <LockKeyhole className="h-4 w-4" />}
                اعتبارسنجی و اتصال امن
              </Button>
              <p className="text-[10px] leading-5 text-slate-500">
                کلید خصوصی فقط برای اعتبارسنجی و رمزنگاری سمت سرور ارسال می‌شود؛ در مرورگر ذخیره نمی‌شود و پس از ارسال از فرم پاک می‌شود.
              </p>
            </form>
          )}
        </div>

        <div data-bot-section="wallets" className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
          <div className="mb-3 flex items-center gap-2">
            <Wallet className="h-4 w-4 text-[#d6ad60]" />
            <h3 id="bot-wallets" className="text-sm font-bold text-white">موجودی کیف‌پول‌ها</h3>
          </div>
          {connection?.connected && walletTotals && (
            <div className="mb-4 grid grid-cols-3 gap-2">
              {([
                { key: "total", label: "ارزش کل" },
                { key: "spot", label: "اسپات" },
                { key: "margin", label: "تعهدی" },
              ] as const).map((item) => (
                <div key={item.key} className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-2.5 text-center">
                  <p className="text-[9px] text-slate-500">{item.label}</p>
                  <p className="mt-1 break-all text-xs font-black text-[#e2c17e]" dir="ltr">{displayAmount(walletTotals[item.key], 0)}</p>
                  <p className="text-[9px] text-slate-500">تومان</p>
                </div>
              ))}
            </div>
          )}
          {connection?.connected && accountValueChange && (
            <div className="mb-4 rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-[10px] font-semibold text-slate-300">تغییر ارزش حساب امروز</p>
                  <p className="mt-1 text-[9px] text-slate-500">مقایسه با اولین ثبت موفق موجودی در امروز</p>
                </div>
                {accountValueChange.available ? (
                  <div className="text-left" dir="ltr">
                    <p className={`text-sm font-black ${Number(accountValueChange.daily_change_toman) >= 0 ? "text-emerald-300" : "text-red-300"}`}>
                      {Number(accountValueChange.daily_change_toman) > 0 ? "+" : ""}{displayAmount(accountValueChange.daily_change_toman ?? null, 0)} تومان
                    </p>
                    <p className="text-[10px] text-slate-400">{Number(accountValueChange.daily_change_percent) > 0 ? "+" : ""}{displayAmount(accountValueChange.daily_change_percent ?? null, 2)}%</p>
                  </div>
                ) : (
                  <span className="text-[10px] text-slate-500">برای محاسبه تغییر روزانه، ثبت بعدی موجودی لازم است.</span>
                )}
              </div>
              <p className="mt-2 border-t border-white/[0.06] pt-2 text-[9px] leading-5 text-amber-200/80">
                این عدد تغییر ارزش کیف‌پول است، نه سود قطعی معامله؛ تا زمان اتصال تاریخچه واریز، برداشت و معاملات، اثر جریان‌های مالی از آن کسر نشده است.
              </p>
            </div>
          )}
          {connection?.connected && walletTotals?.valuation_complete === "false" && (
            <p className="mb-3 rounded-lg border border-amber-400/15 bg-amber-400/[0.05] p-2 text-[9px] leading-5 text-amber-200">
              قیمت لحظه‌ای بعضی دارایی‌ها دریافت نشد؛ ارزش کل فقط جمع دارایی‌های قیمت‌گذاری‌شده است.
            </p>
          )}
          {!connection?.connected ? (
            <div className="flex min-h-40 flex-col items-center justify-center rounded-xl border border-dashed border-white/10 bg-[#0b1620] px-4 text-center">
              <CircleHelp className="mb-2 h-6 w-6 text-slate-500" />
              <p className="text-xs text-slate-400">برای مشاهده موجودی، ابتدا حساب نوبیتکس را متصل کنید.</p>
            </div>
          ) : walletLoading && wallets.length === 0 ? (
            <div className="flex min-h-40 items-center justify-center">
              <Loader2 className="h-5 w-5 animate-spin text-[#d6ad60]" />
            </div>
          ) : wallets.length === 0 ? (
            <div className="flex min-h-40 items-center justify-center rounded-xl border border-dashed border-white/10 bg-[#0b1620] px-4 text-center text-xs text-slate-500">
              دارایی با ارزش بیش از ۱٬۰۰۰ تومان برای نمایش وجود ندارد.
            </div>
          ) : (
            <div className="space-y-4">
              {(["spot", "margin"] as const).map((type) => {
                const rows = groupedWallets[type];
                return (
                  <div key={type}>
                    <div className="mb-2 flex items-center justify-between">
                      <h4 className="text-[11px] font-bold text-slate-300">{type === "spot" ? "کیف‌پول اسپات" : "کیف‌پول تعهدی"}</h4>
                      <span className="text-[9px] text-slate-500">{rows.length} ارز</span>
                    </div>
                    {rows.length ? (
                      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                        {rows.map((wallet) => <WalletCard key={`${wallet.type}-${wallet.currency}`} wallet={wallet} />)}
                      </div>
                    ) : (
                      <p className="rounded-lg bg-[#0b1620] p-3 text-[10px] text-slate-500">موردی در این کیف‌پول برنگشت.</p>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      <div data-bot-section="paper-engine" className="rounded-2xl border border-[#d6ad60]/20 bg-[#101923] p-4 sm:p-5">
        <div data-bot-section="paper-engine-heading" className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 id="bot-paper" className="text-sm font-bold text-white">حساب آزمایشی</h3>
            <p className="mt-1 text-[10px] leading-5 text-slate-400">سرمایه فرضی به USDT؛ بدون سفارش واقعی و بدون انتقال وجه.</p>
          </div>
          <span className="rounded-full border border-sky-400/20 bg-sky-400/10 px-2 py-1 text-[9px] font-bold text-sky-300">بدون پول واقعی</span>
        </div>
        <div data-bot-section="setup-guide" className="mt-3 rounded-xl border border-sky-400/15 bg-sky-400/[0.035] p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-[11px] font-bold text-sky-100">شروع سریع؛ فقط ۳ قدم</p>
              <p className="mt-1 text-[9px] leading-5 text-slate-400">برای شروع لازم نیست با تنظیمات پیچیده آشنا باشید. ابتدا اتصال امن، سپس حساب آزمایشی و در پایان تنظیم هزینه و ریسک.</p>
            </div>
            <span className="rounded-full border border-white/[0.08] px-2 py-1 text-[9px] text-slate-400">راهنمای مبتدی</span>
          </div>
          <div className="mt-3 grid gap-2 sm:grid-cols-3">
            <div className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-[#09131d]/70 p-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${connection?.connected ? "bg-emerald-500/15 text-emerald-300" : "bg-white/[0.07] text-slate-300"}`}>{connection?.connected ? <CheckCircle2 className="h-3.5 w-3.5" /> : "۱"}</span>
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">اتصال امن نوبیتکس</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{connection?.connected ? (connection.permissions?.includes("WALLET_TRANSFER") ? "اتصال با مجوز مشاهده و انتقال داخلی برقرار است؛ انتقال فقط با تأیید جداگانه انجام می‌شود." : "اتصال فقط‌خواندنی برقرار است.") : "اتصال فقط برای مشاهده اطلاعات حساب است؛ امکان معامله یا برداشت وجود ندارد."}</p></div>
            </div>
            <div className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-[#09131d]/70 p-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${paperSession ? "bg-emerald-500/15 text-emerald-300" : "bg-white/[0.07] text-slate-300"}`}>{paperSession ? <CheckCircle2 className="h-3.5 w-3.5" /> : "۲"}</span>
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">ساخت حساب آزمایشی</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{paperSession ? "حساب آزمایشی شما آماده است." : "سرمایه آزمایشی را تعیین کنید؛ پول واقعی جابه‌جا نمی‌شود."}</p></div>
            </div>
            <div className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-[#09131d]/70 p-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${paperExecutionCosts && paperRiskSettings ? "bg-emerald-500/15 text-emerald-300" : "bg-white/[0.07] text-slate-300"}`}>{paperExecutionCosts && paperRiskSettings ? <CheckCircle2 className="h-3.5 w-3.5" /> : "۳"}</span>
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">هزینه و حد ریسک</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{paperExecutionCosts && paperRiskSettings ? "فرض هزینه و محدودیت ریسک ذخیره شده است." : "تنظیمات اولیه را یک‌بار ذخیره کنید؛ در صورت نیاز می‌توانید بعداً جزئیات را تغییر دهید."}</p></div>
            </div>
          </div>
          <p className="mt-2 text-[9px] leading-5 text-slate-500">مقادیر اولیه با محدودیت‌های محافظه‌کارانه تنظیم شده‌اند. ورود خودکار به‌صورت پیش‌فرض خاموش است؛ در صورت آماده‌بودن Workerها می‌توانید آن را جداگانه برای حساب دمو فعال کنید.</p>
        </div>
        <div data-bot-section="preferences" data-bot-settings="true" className="mt-4 rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
          <h4 className="mb-3 text-xs font-bold text-white">تنظیمات پایش و انتخاب نمادها</h4>
          <NobitexOpportunityPreferences />
        </div>
        {paperLoading && !paperSession ? (
          <div className="mt-4 flex min-h-16 items-center justify-center"><Loader2 className="h-5 w-5 animate-spin text-[#d6ad60]" /></div>
        ) : !paperSession ? (
          <div data-bot-section="session-setup" className="mt-4 rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
            <p className="text-[11px] leading-6 text-slate-300">برای ساخت حساب آزمایشی، سرمایه آزمایشی موردنظر را وارد کنید. این مبلغ از کیف‌پول واقعی کسر نمی‌شود.</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button type="button" size="sm" variant={paperEquityMode === "fixed" ? "default" : "outline"} onClick={() => setPaperEquityMode("fixed")} className={paperEquityMode === "fixed" ? "h-8 bg-[#c6a15b] text-[#111720]" : "h-8 border-white/10 text-slate-300"}>سرمایه ثابت</Button>
              <Button type="button" size="sm" variant={paperEquityMode === "wallet_pct" ? "default" : "outline"} onClick={() => setPaperEquityMode("wallet_pct")} className={paperEquityMode === "wallet_pct" ? "h-8 bg-[#c6a15b] text-[#111720]" : "h-8 border-white/10 text-slate-300"}>درصد از کیف‌پول تعهدی</Button>
            </div>
            <div className="mt-3 flex flex-col gap-2 sm:flex-row">
              <div className="flex-1">
                {paperEquityMode === "fixed" ? (
                  <label htmlFor="paper-equity" className="mb-1 block text-[10px] text-slate-400">سرمایه اولیه آزمایشی (USDT)
                    <Input id="paper-equity" inputMode="decimal" value={paperEquity} onChange={(event) => setPaperEquity(event.target.value)} dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" placeholder="1000" />
                  </label>
                ) : (
                  <label htmlFor="paper-wallet-pct" className="mb-1 block text-[10px] text-slate-400">درصد از موجودی فعال کیف‌پول تعهدی
                    <Input id="paper-wallet-pct" inputMode="decimal" value={paperWalletPercentage} onChange={(event) => setPaperWalletPercentage(event.target.value)} dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" placeholder="50" />
                  </label>
                )}
              </div>
              <Button type="button" onClick={() => void startPaperSession()} disabled={paperLoading || (paperEquityMode === "fixed" ? !paperEquity.trim() : (!walletTotalsUsdt?.margin_active_usdt || walletTotalsUsdt.margin_usdt_valuation_complete !== "true"))} className="mt-auto h-10 bg-[#c6a15b] font-bold text-[#030712] hover:bg-[#d0ad6c]">
                {paperLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : null} ایجاد حساب آزمایشی
              </Button>
            </div>
            {paperEquityMode === "wallet_pct" ? <p className="mt-2 text-[10px] leading-5 text-slate-400">موجودی فعال کیف‌پول تعهدی قابل ارزش‌گذاری: <b className="font-mono text-white" dir="ltr">{walletTotalsUsdt?.margin_active_usdt ? displayAmount(walletTotalsUsdt.margin_active_usdt, 4) : "—"} USDT</b> · کیف‌پول اسپات محاسبه نمی‌شود. برآورد سرمایه آزمایشی: <b className="font-mono text-[#e2c17e]" dir="ltr">{walletTotalsUsdt?.margin_active_usdt && Number.isFinite(Number(paperWalletPercentage)) ? displayAmount(String(Number(walletTotalsUsdt.margin_active_usdt) * Number(paperWalletPercentage) / 100), 4) : "—"} USDT</b>. سرور پیش از ساخت حساب موجودی تعهدی را دوباره می‌خواند.</p> : <p className="mt-2 text-[10px] text-slate-500">سرمایه پیشنهادی اولیه ۱۰۰۰ USDT است؛ این مبلغ از کیف‌پول واقعی برداشت یا منتقل نمی‌شود.</p>}
            <p className="mt-1 text-[10px] text-slate-500">داده‌های بازار از منبع عمومی نوبیتکس دریافت می‌شوند؛ اجرای خودکار غیرفعال است.</p>
          </div>
        ) : (
          <div className="mt-4 space-y-3">
            <div data-bot-section="paper-session-summary" className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {[
                { label: "سرمایه اولیه", value: paperSession.initial_equity },
                { label: "ارزش حساب", value: paperSession.current_equity },
                { label: "سود/زیان تحقق‌یافته", value: paperSession.realized_pnl },
                { label: "سود/زیان شناور", value: paperSession.unrealized_pnl },
              ].map((item) => <div key={item.label} className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3"><p className="text-[9px] text-slate-500">{item.label}</p><p className="mt-1 break-all font-mono text-xs font-bold text-white" dir="ltr">{displayAmount(item.value, 3)} USDT</p></div>)}
            </div>
            <div data-bot-section="paper-session-summary" className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-[10px] text-slate-500">وضعیت: {paperSession.status === "active" ? "فعال" : "متوقف"} · شناسه #{paperSession.id}</p>
              <p className="w-full text-[9px] text-slate-500">{paperSession.capital_source?.mode === "wallet_pct" ? `سرمایه بر مبنای ${paperSession.capital_source.wallet_percentage ?? "—"}٪ موجودی فعال کیف‌پول (${paperSession.capital_source.wallet_active_balance_usdt ? displayAmount(paperSession.capital_source.wallet_active_balance_usdt, 4) : "—"} USDT) در زمان ${paperSession.capital_source.snapshot_at ? new Date(paperSession.capital_source.snapshot_at).toLocaleString("fa-IR") : "ثبت نامشخص"} محاسبه شده است؛ بدون انتقال وجه.` : "سرمایه اولیه با مبلغ ثابت تعیین شده است."}</p>
              <div className="flex gap-2">
                <Button type="button" variant="outline" onClick={() => { void loadPaperSession(); void loadPaperPositions(); void loadPaperReport(); }} disabled={paperLoading || paperPositionsLoading || paperReportLoading} className="h-9 border-white/10 text-xs text-white"><RefreshCw className="h-3.5 w-3.5" /> تازه‌سازی حساب دمو</Button>
                {paperSession.status === "active" && <Button type="button" variant="destructive" onClick={() => void stopPaperSession()} disabled={paperLoading || paperPositions.some((item) => item.status === "open")} title={paperPositions.some((item) => item.status === "open") ? "برای توقف حساب، ابتدا همه موقعیت‌های باز آزمایشی را ببندید." : "ثبت موقعیت جدید متوقف می‌شود."} className="h-9 text-xs">توقف حساب آزمایشی</Button>}
              </div>
            </div>
            {paperSession.status === "stopped" && (
              <div data-bot-section="session-setup" className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
                <p className="text-[10px] leading-5 text-slate-300">سرمایه اولیه پس از شروع حساب قابل تغییر نیست تا سابقه سود و زیان دقیق بماند. برای تغییر آن، همه موقعیت‌های باز را ببندید، حساب را متوقف کنید و حساب جدید بسازید؛ سوابق حساب قبلی حفظ می‌شوند.</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button type="button" size="sm" variant={paperEquityMode === "fixed" ? "default" : "outline"} onClick={() => setPaperEquityMode("fixed")} className={paperEquityMode === "fixed" ? "h-8 bg-[#c6a15b] text-[#111720]" : "h-8 border-white/10 text-slate-300"}>سرمایه ثابت</Button>
                  <Button type="button" size="sm" variant={paperEquityMode === "wallet_pct" ? "default" : "outline"} onClick={() => setPaperEquityMode("wallet_pct")} className={paperEquityMode === "wallet_pct" ? "h-8 bg-[#c6a15b] text-[#111720]" : "h-8 border-white/10 text-slate-300"}>درصد از کیف‌پول تعهدی</Button>
                </div>
                <div className="mt-3 flex flex-col gap-2 sm:flex-row">
                  <div className="flex-1">
                    {paperEquityMode === "fixed" ? (
                      <label htmlFor="paper-equity-next" className="mb-1 block text-[10px] text-slate-400">سرمایه اولیه آزمایشی (USDT)
                        <Input id="paper-equity-next" inputMode="decimal" value={paperEquity} onChange={(event) => setPaperEquity(event.target.value)} dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" placeholder="1000" />
                      </label>
                    ) : (
                      <label htmlFor="paper-wallet-pct-next" className="mb-1 block text-[10px] text-slate-400">درصد موجودی فعال کیف‌پول تعهدی
                        <Input id="paper-wallet-pct-next" inputMode="decimal" value={paperWalletPercentage} onChange={(event) => setPaperWalletPercentage(event.target.value)} dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" placeholder="50" />
                      </label>
                    )}
                  </div>
                  <Button type="button" onClick={() => void startPaperSession()} disabled={paperLoading || (paperEquityMode === "fixed" ? !paperEquity.trim() : (!walletTotalsUsdt?.margin_active_usdt || walletTotalsUsdt.margin_usdt_valuation_complete !== "true"))} className="mt-auto h-10 bg-[#c6a15b] font-bold text-[#030712] hover:bg-[#d0ad6c]">
                    {paperLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : null} ایجاد حساب آزمایشی جدید
                  </Button>
                </div>
                {paperEquityMode === "wallet_pct" && <p className="mt-2 text-[10px] leading-5 text-slate-400">موجودی فعال تعهدی قابل ارزش‌گذاری: <b className="font-mono text-white" dir="ltr">{walletTotalsUsdt?.margin_active_usdt ? displayAmount(walletTotalsUsdt.margin_active_usdt, 4) : "—"} USDT</b> · سرمایه آزمایشی جدید: <b className="font-mono text-[#e2c17e]" dir="ltr">{walletTotalsUsdt?.margin_active_usdt && Number.isFinite(Number(paperWalletPercentage)) ? displayAmount(String(Number(walletTotalsUsdt.margin_active_usdt) * Number(paperWalletPercentage) / 100), 4) : "—"} USDT</b>. سرور موجودی را پیش از ایجاد نشست دوباره می‌خواند.</p>}
              </div>
            )}
            {paperSession.status === "active" && <p className="rounded-lg border border-amber-400/15 bg-amber-400/[0.04] p-2 text-[10px] leading-5 text-amber-100/80">{paperDailyRisk?.paper_auto_entry_enabled ? (!paperDailyRisk.paper_position_worker_enabled || !paperDailyRisk.paper_auto_entry_worker_enabled ? "اجازه ورود خودکار ذخیره شده، اما تنظیمات Worker محلی فعال نیست؛ در این وضعیت هیچ موقعیت خودکاری ساخته نمی‌شود." : paperDailyRisk.paper_kill_switch_active ? "ورود خودکار روشن است، اما کلید توقف فعال شده و ورودهای جدید متوقف‌اند؛ مدیریت موقعیت‌های باز ادامه دارد." : "ورود خودکار شبیه‌سازی فعال است؛ موقعیت‌های جدید بدون تأیید جداگانه و فقط در دفتر Paper ثبت می‌شوند. برای توقف فوری ورودهای جدید از کلید توقف استفاده کنید. هیچ سفارش واقعی ارسال نمی‌شود.") : "ورود خودکار خاموش است؛ موقعیت‌ها فقط پس از تأیید شما ثبت می‌شوند. هیچ سفارش واقعی ارسال نمی‌شود."}</p>}
            {paperSession.status === "active" && (
              <details data-bot-section="advanced-settings" open={activeBotView === "settings" || !paperRiskSettings || !paperExecutionCosts} className="rounded-xl border border-slate-700/70 bg-[#101923]">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-3 p-4 text-sm font-bold text-white transition-colors hover:bg-white/[0.025] marker:hidden">
                  تنظیمات پیشرفته
                  <span className="mr-2 rounded-md border border-[#d6ad60]/20 bg-[#d6ad60]/[0.06] px-2 py-1 text-[9px] font-normal text-[#e2c17e]">باز کردن / بستن</span>
                  <span className="mr-2 text-[9px] font-normal text-slate-500">برای شروع، مقادیر اولیه کافی است؛ فقط در صورت نیاز تغییر دهید.</span>
                </summary>
                <div className="space-y-4 border-t border-slate-700/60 p-4">
              <div data-bot-section="risk" className="rounded-xl border border-slate-700/70 bg-[#121e29] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="min-w-0"><h4 id="bot-risk" className="text-sm font-bold text-white">سبک تصمیم‌گیری و مدیریت ریسک</h4><p className="mt-1 text-[10px] leading-5 text-slate-400">انتخاب محتاطانه یا جسورانه، هم آستانه‌های تحلیل Swing و هم محدوده اهرم مجاز را تعیین می‌کند.</p><p className="mt-1 text-[10px] text-slate-400">{paperDailyRisk?.available ? `زیان امروز: ${displayAmount(paperDailyRisk.daily_loss_pct, 2)}٪` : "گزارش زیان روزانه هنوز از سرویس پایش دریافت نشده است."}</p></div>
                  <span className={`rounded-full border px-2.5 py-1 text-[10px] font-bold ${paperDailyRisk?.paper_auto_entry_enabled ? "border-amber-400/30 bg-amber-400/10 text-amber-200" : "border-sky-400/25 bg-sky-400/[0.07] text-sky-200"}`}>{!paperDailyRisk ? "در حال دریافت وضعیت اجرا" : paperDailyRisk.paper_auto_entry_enabled ? "حالت خودکار دمو فعال" : "حالت نیمه‌خودکار · تأیید شما لازم است"}</span>
                  <Button type="button" variant="outline" onClick={() => void setPaperKillSwitch(!paperDailyRisk?.paper_kill_switch_active)} disabled={paperKillSwitchSaving} className={`h-8 border-white/10 px-2 text-[9px] ${paperDailyRisk?.paper_kill_switch_active ? "border-red-500/30 bg-red-500/10 text-red-300" : "text-slate-300"}`}>{paperDailyRisk?.paper_kill_switch_active ? "ورودها متوقف‌اند · ادامه" : "توقف ورودهای جدید"}</Button>
                  {paperDailyRisk?.paper_auto_entry_enabled ? (
                    <Button type="button" variant="outline" onClick={() => void setPaperAutoEntry(false)} disabled={paperAutoEntrySaving} className="h-8 border-red-500/30 bg-red-500/10 px-2 text-[9px] text-red-200">توقف ورود خودکار</Button>
                  ) : paperDailyRisk?.paper_position_worker_enabled && paperDailyRisk?.paper_auto_entry_worker_enabled ? (
                    <Button type="button" onClick={() => void setPaperAutoEntry(true)} disabled={paperAutoEntrySaving || !connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperDailyRisk?.paper_kill_switch_active} className="h-8 bg-[#c6a15b] px-2 text-[9px] font-bold text-[#111720]">فعال‌سازی حالت خودکار دمو</Button>
                  ) : (
                    <span className="rounded-lg border border-white/[0.07] px-2 py-1.5 text-[9px] text-slate-500">ورود خودکار فقط در محیط آزمایشیِ آماده فعال می‌شود</span>
                  )}
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <label className="text-[9px] text-slate-400">مبنای تصمیم‌گیری ربات
                    <select value={paperRiskDraft.risk_profile} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, risk_profile: e.target.value as PaperRiskDraft["risk_profile"], max_leverage: e.target.value === "aggressive" ? 5 : 3 }))} className="mt-1 h-9 w-full rounded-lg border border-white/10 bg-[#09131d] px-2 text-xs text-white"><option value="conservative">سوئینگ محتاطانه</option><option value="aggressive">سوئینگ جسورانه</option></select>
                  </label>
                  <label className="text-[9px] text-slate-400">ضریب مجاز
                    <select value={paperRiskDraft.max_leverage} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_leverage: Number(e.target.value) }))} className="mt-1 h-9 w-full rounded-lg border border-white/10 bg-[#09131d] px-2 text-xs text-white">{(paperRiskDraft.risk_profile === "conservative" ? [1,2,3] : [3,4,5]).map((v) => <option key={v} value={v}>{v}x</option>)}</select>
                  </label>
                  <div className="rounded-lg border border-slate-700/70 bg-[#0b1520] p-2.5"><p className="text-[9px] text-slate-400">بودجه کل معاملات (USDT)</p><p className="mt-1 font-mono text-sm font-bold text-white" dir="ltr">{paperSession ? displayAmount(paperSession.initial_equity, 4) : "—"}</p><p className="mt-1 text-[9px] leading-5 text-slate-500">کل سرمایه اولیه حساب؛ به‌صورت خودکار مدیریت می‌شود و قابل افزایش نیست.</p></div>
                  <label className="text-[9px] text-slate-400">حداکثر مارجین هر معامله (%)<Input value={paperRiskDraft.max_margin_per_trade_pct} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_margin_per_trade_pct: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /><span className="mt-1 block text-[9px] text-slate-500">سقف {Number.isFinite(Number(paperRiskDraft.allocation_usdt)) && Number.isFinite(Number(paperRiskDraft.max_margin_per_trade_pct)) ? displayAmount(String(Number(paperRiskDraft.allocation_usdt) * Number(paperRiskDraft.max_margin_per_trade_pct) / 100), 4) : "—"} USDT؛ حجم نهایی ممکن است به‌دلیل حد ضرر و سقف ریسک کمتر باشد.</span></label>
                  <label className="text-[9px] text-slate-400">بودجه ریسک هر معامله (% سرمایه)<Input value={paperRiskDraft.risk_per_trade_pct} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, risk_per_trade_pct: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /><span className="mt-1 block text-[9px] leading-5 text-slate-500">اگر حد ضرر فعال شود، زیان برآوردی پیش از کارمزد و لغزش حداکثر تا این درصد سرمایه است؛ این عدد سهم مارجین نیست. برای مثال ۰٫۵٪ از حساب ۱۰ تتر برابر ۰٫۰۵ تتر ریسک است. سقف سامانه ۲٪ است.</span></label>
                  <label className="text-[9px] text-slate-400">حداکثر زیان روزانه (%)<Input value={paperRiskDraft.max_daily_loss_pct} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_daily_loss_pct: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">حداکثر معاملات باز<Input type="number" min={1} max={5} value={paperRiskDraft.max_concurrent_positions} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_concurrent_positions: Number(e.target.value) }))} dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">حداکثر شروع معامله در روز (بستن معامله محاسبه نمی‌شود)<Input type="number" min={1} max={20} value={paperRiskDraft.max_daily_trades} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_daily_trades: Number(e.target.value) }))} dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                </div>
                <label className="mt-3 flex items-start gap-2 rounded-lg border border-white/[0.07] bg-white/[0.02] p-2.5 text-[10px] leading-5 text-slate-300">
                  <input
                    type="checkbox"
                    checked={paperRiskDraft.move_stop_to_breakeven_after_tp1}
                    onChange={(event) => setPaperRiskDraft((value) => ({ ...value, move_stop_to_breakeven_after_tp1: event.target.checked }))}
                    className="mt-1 accent-[#d6ad60]"
                  />
                  <span>
                    پس از رسیدن قیمت به هدف اول سود، حد ضرر با درنظرگرفتن کارمزدها به نقطه سربه‌سر منتقل شود.
                    <span className="block text-[9px] text-slate-500">این تغییر پس از تأیید بسته‌شدن بازه زمانی مربوط به هدف اول انجام می‌شود تا ترتیب حرکت قیمت حدس زده نشود.</span>
                  </span>
                </label>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2"><p className="text-[9px] text-slate-500">{paperRiskDraftDirty ? "پس از تغییر، تنظیمات را ذخیره کنید تا پیش‌نمایش فعال شود." : "زیان احتمالی هر معامله حداکثر ۲٪ · زیان روزانه ۰٫۵ تا ۱۰٪ · حداکثر ۵ موقعیت هم‌زمان · حداکثر ۲۰ ورود روزانه؛ بستن موقعیت از سهمیه ورود کم نمی‌کند. مجموع بودجه ریسک موقعیت‌های هم‌زمان نباید از حد زیان روزانه بیشتر شود."}</p><Button type="button" onClick={() => void savePaperRiskSettings()} disabled={paperRiskSaving} className="h-9 bg-[#c6a15b] text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]">{paperRiskSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null} ذخیره محدودیت‌ها</Button></div>
                {paperRiskPreview && <div className="mt-3 rounded-lg border border-sky-400/15 bg-sky-400/[0.04] p-2 text-[10px]"><p className="font-bold text-sky-200">آخرین محاسبه حجم · بدون ثبت معامله</p><div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4"><span className="text-slate-400">مبلغ معامله: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.notional_usdt, 3)} USDT</b></span><span className="text-slate-400">مارجین درگیر: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.margin_required_usdt, 3)} USDT</b></span><span className="text-slate-400">سقف زیان محاسباتی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.risk_budget_usdt, 3)} USDT</b></span><span className="text-slate-400">زیان احتمالی تا حد ضرر: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.estimated_stop_loss_usdt, 3)} USDT</b></span><span className="text-slate-400">مقدار دارایی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.quantity, 6)}</b></span></div></div>}
              </div>
            <div data-bot-section="costs" className="rounded-xl border border-slate-700/70 bg-[#121e29] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="text-sm font-bold text-white">برآورد هزینه معاملات آزمایشی</h4>
                  <p className="mt-1 text-[9px] text-slate-500">مقدار پیش‌فرض کارمزد هر خرید یا فروش ۰٫۱۳٪ است؛ در صورت تفاوت با حساب نوبیتکس، آن را اصلاح کنید.</p>
                </div>
                {paperExecutionCosts && <span className="text-[9px] text-emerald-300">ذخیره‌شده · برآورد کاربر</span>}
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2">
                <label className="text-[9px] text-slate-400">کارمزد هر خرید یا فروش (%)
                  <Input value={paperExecutionCostDraft.fee_pct} onChange={(e) => setPaperExecutionCostDraft((v) => ({ ...v, fee_pct: e.target.value }))} inputMode="decimal" dir="ltr" placeholder="0.13" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" />
                </label>
                <label className="text-[9px] text-slate-400">اختلاف احتمالی قیمت هنگام خروج (%)
                  <Input value={paperExecutionCostDraft.exit_slippage_pct} onChange={(e) => setPaperExecutionCostDraft((v) => ({ ...v, exit_slippage_pct: e.target.value }))} inputMode="decimal" dir="ltr" placeholder="مثلاً 0.05" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" />
                </label>
              </div>
              <div className="mt-3 rounded-lg border border-[#d6ad60]/15 bg-[#d6ad60]/[0.04] p-3">
                <p className="text-[10px] font-bold text-[#e2c17e]">برآورد مجموع هزینه خرید و فروش</p>
                <p className="mt-1 text-sm font-black text-white" dir="ltr">
                  {Number.isFinite(Number(paperExecutionCostDraft.fee_pct)) && Number.isFinite(Number(paperExecutionCostDraft.exit_slippage_pct))
                    ? `${(Number(paperExecutionCostDraft.fee_pct) * 2 + Number(paperExecutionCostDraft.exit_slippage_pct)).toFixed(3)}٪`
                    : "—"}
                </p>
                <p className="mt-1 text-[9px] leading-5 text-slate-400">
                  این عدد مجموع کارمزد خرید، کارمزد فروش و اختلاف احتمالی قیمت هنگام خروج است. اختلاف قیمت هنگام ورود نیز با توجه به سفارش‌های موجود در بازار برآورد می‌شود.
                </p>
              </div>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <p className="max-w-2xl text-[9px] leading-5 text-amber-200/70">کارمزد واقعی ممکن است با توجه به سطح حساب و نوع سفارش شما متفاوت باشد؛ نرخ دقیق را از نوبیتکس بررسی کنید. اختلاف قیمت هنگام اجرا تخمینی است. هزینه‌های اضافی احتمالی بازار تعهدی در این برآورد لحاظ نشده‌اند؛ بنابراین سود و زیان نهایی ممکن است متفاوت باشد. این تنظیمات هیچ معامله‌ای را به‌صورت خودکار ثبت نمی‌کند.</p>
                <Button type="button" onClick={() => void savePaperExecutionCosts()} disabled={paperExecutionCostSaving} className="h-9 bg-[#c6a15b] text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]">{paperExecutionCostSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null} ذخیره فرض هزینه‌ها</Button>
              </div>
              <div className="mt-2 flex flex-wrap gap-3 text-[9px] text-slate-500">
                <a href="https://nobitex.company/pricing/" target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-[#e2c17e]">جدول رسمی کارمزد نوبیتکس</a>
                <a href="https://nobitx.com/help/discover/position/how-are-fees-and-pool-share-of-commitment-position-profits-calculated/" target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-[#e2c17e]">روش محاسبه هزینه تمدید تعهدی</a>
              </div>
            </div>
                </div>
              </details>
            )}
            <div data-bot-section="paper-positions" className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2"><div><h4 id="bot-paper-positions" className="text-[11px] font-bold text-slate-200">موقعیت‌های ثبت‌شده در حساب دمو</h4><p className="mt-1 text-[9px] text-slate-500">ورودهای تأییدشده همراه شناسه، وضعیت و نتیجه در این فهرست نگهداری می‌شوند.</p></div><span className="text-[9px] text-slate-500">{paperPositions.length} مورد</span></div>
              {paperPositionsLoading ? <Loader2 className="h-4 w-4 animate-spin text-[#d6ad60]" /> : paperPositions.length === 0 ? <p className="text-[10px] text-slate-500">پس از تأیید ثبت، هر موقعیت در همین بخش با شناسه و وضعیت باز یا بسته نمایش داده می‌شود.</p> : <div className="space-y-2">{paperPositions.map((item) => (
                <article key={item.id} className="rounded-xl border border-white/[0.08] bg-[#101b26] p-3 sm:p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold text-white" dir="ltr">#{item.id} · {item.symbol}</span>
                        <span className="rounded-md border border-white/10 px-2 py-0.5 text-[9px] text-slate-300">{item.status === "open" ? "باز" : "بسته"}</span>
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5"><span className="text-[10px] text-slate-400">{item.timeframe}</span><span className={`rounded-md border px-2 py-0.5 text-[9px] font-bold ${item.side === "long" ? "border-emerald-400/25 bg-emerald-400/10 text-emerald-300" : "border-rose-400/25 bg-rose-400/10 text-rose-300"}`}>{item.side === "long" ? "خرید" : "فروش"}</span></div>
                    </div>
                    <div className="min-w-[130px] text-left">
                      <p className="text-[9px] text-slate-500">{item.status === "open" ? "سود/زیان خالص تخمینی" : "سود/زیان خالص تحقق‌یافته"}</p>
                      <p className={`font-mono text-sm font-bold ${Number(item.live_net_equity_pnl_estimate ?? item.net_equity_pnl) >= 0 ? "text-emerald-300" : "text-rose-300"}`} dir="ltr">
                        {displayAmount(item.live_net_equity_pnl_estimate ?? item.net_equity_pnl, 3)} USDT
                      </p>
                      <p className="mt-0.5 text-[9px] text-slate-500">{item.live_mark_price ? "قیمت زنده" : "آخرین قیمت پردازش‌شده"}</p>
                    </div>
                  </div>
                  <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                    <div className="rounded-lg border border-white/[0.06] bg-[#0b1520] px-2.5 py-2.5"><p className="text-[9px] text-slate-500">قیمت ورود</p><p className="mt-1 font-mono text-[11px] text-slate-200" dir="ltr">{item.entry_price ? displayAmount(item.entry_price, 4) : "—"}</p></div>
                    <div className="rounded-lg bg-black/15 px-2.5 py-2"><p className="text-[9px] text-slate-500">قیمت فعلی</p><p className="mt-1 font-mono text-[11px] text-slate-200" dir="ltr">{item.live_mark_price ? displayAmount(item.live_mark_price, 4) : "—"}</p></div>
                    <div className="rounded-lg bg-black/15 px-2.5 py-2"><p className="text-[9px] text-slate-500">مارجین درگیر</p><p className="mt-1 font-mono text-[11px] text-slate-200" dir="ltr">{item.margin_usdt ? displayAmount(item.margin_usdt, 3) : "—"} USDT</p></div>
                    <div className="rounded-lg bg-black/15 px-2.5 py-2"><p className="text-[9px] text-slate-500">اهرم</p><p className="mt-1 font-mono text-[11px] text-slate-200" dir="ltr">{item.leverage ?? "—"}x</p></div>
                  </div>
                  <details className="mt-3 rounded-lg border border-white/[0.06] bg-black/10 px-3 py-2">
                    <summary className="cursor-pointer text-[10px] font-semibold text-slate-300">جزئیات موقعیت و سابقه اجرا</summary>
                    <div className="mt-2 grid grid-cols-2 gap-x-3 gap-y-2 text-[10px] sm:grid-cols-3">
                      <span className="text-slate-500">حد ضرر: <b className="font-mono text-slate-200" dir="ltr">{item.stop_loss ? displayAmount(item.stop_loss, 4) : "—"}</b></span>
                      <span className="text-slate-500">اهداف: <b className="font-mono text-slate-200" dir="ltr">{item.take_profits?.length ? item.take_profits.map((target) => displayAmount(target, 4)).join(" / ") : "—"}</b></span>
                      <span className="text-slate-500">سود/زیان قطعی: <b className="font-mono text-slate-200" dir="ltr">{displayAmount(item.realized_pnl, 3)}</b></span>
                      <span className="text-slate-500">سود/زیان شناور: <b className="font-mono text-slate-200" dir="ltr">{displayAmount(item.unrealized_pnl, 3)}</b></span>
                      <span className="text-slate-500">حجم باقی‌مانده: <b className="font-mono text-slate-200" dir="ltr">{item.remaining_quantity ? displayAmount(item.remaining_quantity, 6) : "—"}</b></span>
                      <span className="text-slate-500">زمان ثبت: <b className="font-mono text-slate-200" dir="ltr">{item.opened_at ? new Date(item.opened_at).toLocaleString("fa-IR") : "—"}</b></span>
                      <span className="text-slate-500">آخرین قیمت: <b className="font-mono text-slate-200" dir="ltr">{item.live_mark_at ? new Date(item.live_mark_at).toLocaleTimeString("fa-IR") : "—"}</b></span>
                    </div>
                  </details>
                  {item.status === "open" && (
                    <div className="mt-3 flex justify-end">
                      <Button type="button" variant="destructive" onClick={() => void closePaperPosition(item)} disabled={paperCloseLoading !== null} className="h-9 px-4 text-[10px]">
                        {paperCloseLoading === item.id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                        بستن موقعیت دمو
                      </Button>
                    </div>
                  )}
                </article>
              ))}</div>}
            </div>
            <div data-bot-section="cost-ledger" className="overflow-hidden rounded-xl border border-[#d6ad60]/20 bg-[#0b1620] p-3 sm:p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="h-2 w-2 rounded-full bg-[#d6ad60]" />
                    <h4 className="text-xs font-bold text-white">شفافیت مالی و دفتر هزینه‌ها</h4>
                  </div>
                  <p className="mt-1 text-[10px] leading-5 text-slate-400">هزینه‌های ثبت‌شده جدا از سود و زیان معاملات نگهداری می‌شوند و بدون تأیید، از آن کسر نمی‌شوند.</p>
                </div>
              </div>
              <div className="mt-3 grid grid-cols-3 gap-2">
                <div className="rounded-lg border border-white/[0.06] bg-black/15 p-2">
                  <p className="text-[9px] text-slate-500">کل رویدادهای دریافتی</p>
                  <p className="mt-1 font-mono text-lg font-bold text-white" dir="ltr">{paperCostSummary?.returned_count ?? paperCostEvents.length}</p>
                </div>
                <div className="rounded-lg border border-white/[0.06] bg-black/15 p-2">
                  <p className="text-[9px] text-slate-500">ثبت وضعیت</p>
                  <p className="mt-1 font-mono text-lg font-bold text-sky-200" dir="ltr">{paperCostSummary?.snapshot_count ?? 0}</p>
                </div>
                <div className="rounded-lg border border-white/[0.06] bg-black/15 p-2">
                  <p className="text-[9px] text-slate-500">هزینه دارای مرجع</p>
                  <p className="mt-1 font-mono text-lg font-bold text-amber-200" dir="ltr">{paperCostSummary?.charge_count ?? 0}</p>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-2 rounded-lg border border-amber-300/10 bg-amber-300/[0.04] px-3 py-2">
                <ShieldCheck className="h-4 w-4 shrink-0 text-amber-200" />
                <p className="text-[9px] leading-5 text-amber-100/80">
                  {paperCostSummary?.reconciliation_required
                    ? "هزینه‌های ثبت‌شده باید پیش از محاسبه سود و زیان نهایی با گردش واقعی صرافی تطبیق داده شوند."
                    : "هنوز هزینه‌ای با مرجع مستقل ثبت نشده؛ نرخ تمدید و سهم استخر به‌صورت تخمینی از سود کسر نمی‌شوند."}
                </p>
              </div>
              <div className="mt-3 space-y-1.5">
                {paperCostEventsLoading && paperCostEvents.length === 0
                  ? <div className="flex items-center gap-2 py-3 text-[10px] text-slate-400"><Loader2 className="h-3.5 w-3.5 animate-spin" /> دریافت دفتر مالی...</div>
                  : paperCostEvents.length === 0
                    ? <p className="rounded-lg border border-dashed border-white/10 p-3 text-[10px] text-slate-500">هنوز هزینه‌ای برای این حساب ثبت نشده است.</p>
                    : paperCostEvents.map((event) => (
                      <div key={event.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/[0.05] bg-white/[0.02] px-2.5 py-2">
                        <div className="min-w-0 flex-1">
                          <p className="text-[10px] font-semibold text-slate-200">
                            {event.event_kind === "evidence_snapshot" ? "ثبت وضعیت هزینه‌ها" : "هزینه دارای مرجع"}
                            <span className="mr-2 text-slate-400">{event.event_kind === "evidence_snapshot" ? "بررسی وضعیت" : "جزئیات هزینه"}</span>
                          </p>
                          <p className="mt-0.5 break-all text-[9px] text-slate-500">
                            {event.amount && event.currency ? <span className="font-mono text-amber-100" dir="ltr">{displayAmount(event.amount, 8)} {event.currency} · </span> : null}
                            ثبت‌شده در تریدمون
                            {event.verification_reference ? ` · مرجع: ${event.verification_reference}` : ""}
                            
                          </p>
                        </div>
                        <time className="font-mono text-[9px] text-slate-500" dir="ltr">{event.observed_at ? new Date(event.observed_at).toLocaleString("fa-IR") : "—"}</time>
                      </div>
                    ))}
              </div>
              <p className="mt-2 text-[9px] text-slate-600">این دفتر فقط خواندنی است. ثبت رویداد به‌تنهایی به معنی برداشت وجه یا تأیید نهایی صرافی نیست.</p>
            </div>
            <div data-bot-section="events" className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-2 flex items-center justify-between gap-2">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-200">سوابق فعالیت ربات</h4>
                  <p className="mt-1 text-[9px] text-slate-500">سوابق فعالیت ربات؛ به‌روزرسانی خودکار هر ۱۵ ثانیه</p>
                </div>
              </div>
              {paperEvents.length === 0
                ? <p className="rounded-lg border border-dashed border-white/10 p-3 text-[10px] text-slate-500">هنوز رویدادی برای این نشست ثبت نشده است.</p>
                : <div className="max-h-64 space-y-1.5 overflow-y-auto">
                    {paperEvents.map((event) => {
                      const payload = event.payload || {};
                      const candidate = payload.candidate && typeof payload.candidate === "object"
                        ? payload.candidate as Record<string, unknown>
                        : {};
                      const symbol = typeof payload.symbol === "string" ? payload.symbol
                        : typeof candidate.market_symbol === "string" ? candidate.market_symbol : "";
                      const timeframe = typeof payload.timeframe === "string" ? payload.timeframe
                        : typeof candidate.timeframe === "string" ? candidate.timeframe : "";
                      const fills = typeof payload.fill_count === "number" ? payload.fill_count : null;
                      const scanned = typeof payload.candidate_count === "number" ? payload.candidate_count : null;
                      const screenable = typeof payload.screenable_count === "number" ? payload.screenable_count : null;
                      const errorCode = typeof payload.error_code === "string" ? payload.error_code : "";
                      const activeState = typeof payload.active === "boolean" ? payload.active : null;
                      const autoEntryCreated = typeof payload.created === "boolean" ? payload.created : null;
                      const stopLoss = typeof payload.stop_loss === "string" ? payload.stop_loss : "";
                      const breakevenActivated = payload.breakeven_activated === true;
                      const riskSettings = payload.risk_settings && typeof payload.risk_settings === "object"
                        ? payload.risk_settings as Record<string, unknown>
                        : {};
                      const maxPositions = typeof riskSettings.max_concurrent_positions === "number"
                        ? riskSettings.max_concurrent_positions
                        : null;
                      const riskProfile = typeof riskSettings.risk_profile === "string"
                        ? riskSettings.risk_profile
                        : "";
                      const allocation = typeof riskSettings.allocation_usdt === "string"
                        ? riskSettings.allocation_usdt
                        : "";
                      const leverageCap = typeof riskSettings.max_leverage === "number"
                        ? riskSettings.max_leverage
                        : null;
                      const breakevenPreference = typeof riskSettings.move_stop_to_breakeven_after_tp1 === "boolean"
                        ? riskSettings.move_stop_to_breakeven_after_tp1
                        : null;
                      const riskPerTrade = typeof riskSettings.risk_per_trade_pct === "string"
                        ? riskSettings.risk_per_trade_pct
                        : "";
                      const blockedReasons = Array.isArray(payload.screening_reasons ?? payload.blocked_reasons)
                        ? ((payload.screening_reasons ?? payload.blocked_reasons) as unknown[]).filter((item): item is string => typeof item === "string").slice(0, 5)
                        : [];
                      const title = event.event_type === "candle_update" ? "به‌روزرسانی قیمت"
                        : event.event_type === "paper_entry" ? "ورود آزمایشی"
                        : event.event_type === "paper_manual_close" ? "بستن دستی آزمایشی"
                        : event.event_type === "opportunity_scan" ? "بررسی فرصت‌های بازار"
                        : event.event_type === "opportunity_detected" ? "فرصت جدید شناسایی شد"
                        : event.event_type === "opportunity_scan_error" ? "خطا در بررسی فرصت‌ها"
                        : event.event_type === "opportunity_scan_toggled" ? "تغییر بررسی خودکار"
                        : event.event_type === "paper_entry_rejected" ? "ورود مسدودشده"
                        : event.event_type === "worker_error" ? "خطا در بررسی خودکار"
                        : event.event_type === "worker_blocked" ? "توقف ایمن بررسی"
                        : event.event_type === "risk_settings_updated" ? "تغییر تنظیمات ریسک"
                        : event.event_type === "paper_auto_entry_toggled" ? "تغییر ورود خودکار"
                        : event.event_type === "paper_auto_entry_scan" ? "چرخه ورود خودکار Paper"
                        : event.event_type === "paper_kill_switch_toggled" ? "تغییر توقف ورودهای جدید"
                        : event.event_type === "paper_session_started" ? "شروع حساب آزمایشی"
                        : event.event_type === "paper_session_stopped" ? "توقف حساب آزمایشی"
                        : "رویداد ثبت‌شده";
                      return (
                        <div key={event.id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-lg border border-white/[0.05] bg-white/[0.02] px-2.5 py-2">
                          <div className="min-w-0 flex-1">
                            <p className="text-[10px] font-semibold text-slate-200">{title}{symbol ? <span className="mr-2 font-mono text-slate-400" dir="ltr">{symbol}</span> : null}</p>
                            <p className="mt-0.5 text-[9px] text-slate-500">{timeframe}{typeof candidate.direction === "string" ? ` · ${candidate.direction === "long" ? "لانگ" : candidate.direction === "short" ? "شورت" : candidate.direction}` : ""}{typeof candidate.confidence === "number" ? ` · امتیاز تحلیل ${candidate.confidence}٪` : ""}{fills !== null ? ` · ${fills} معامله آزمایشی` : ""}{scanned !== null ? ` · ${scanned} نماد بررسی‌شده، ${screenable ?? 0} قابل بررسی` : ""}{errorCode ? ` · ${errorText(errorCode)}` : ""}{activeState !== null ? ` · ${activeState ? "فعال" : "غیرفعال"}` : ""}{autoEntryCreated !== null ? ` · ${autoEntryCreated ? "موقعیت ثبت شد" : "ورودی ثبت نشد"}` : ""}{maxPositions !== null ? ` · حداکثر معاملات باز: ${maxPositions}` : ""}{riskProfile ? ` · ${riskProfile === "conservative" ? "محتاطانه" : "ریسک‌پذیر"}` : ""}{allocation ? ` · تخصیص: ${allocation} USDT` : ""}{leverageCap !== null ? ` · ضریب: ${leverageCap}x` : ""}{breakevenPreference !== null ? ` · انتقال حد ضرر پس از هدف اول: ${breakevenPreference ? "روشن" : "خاموش"}` : ""}{riskPerTrade ? ` · ریسک معامله: ${riskPerTrade}%` : ""}{stopLoss ? ` · حد ضرر: ${stopLoss}` : ""}{breakevenActivated ? " · انتقال حد ضرر به سر‌به‌سر فعال شد" : ""}{blockedReasons.length ? ` · ${blockedReasons.join("، ")}` : ""}{event.position_id ? ` · موقعیت #${event.position_id}` : ""}</p>
                          </div>
                          <time className="font-mono text-[9px] text-slate-500" dir="ltr">{event.created_at ? new Date(event.created_at).toLocaleString("fa-IR") : "—"}</time>
                        </div>
                      );
                    })}
                  </div>}
            </div>
            <div data-bot-section="opportunities" className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 id="bot-opportunities" className="text-[11px] font-bold text-slate-200">فرصت‌های معاملاتی نوبیتکس</h4>
                  <p className="mt-1 text-[10px] text-slate-500">بررسی نمادها و بازه‌های زمانی انتخابی شما؛ ثبت هر معامله فقط با تأیید شما و بدون استفاده از پول واقعی انجام می‌شود</p>
                  <p className="mt-1 text-[10px] leading-5 text-slate-400">پس از انتخاب «ثبت در حساب دمو»، سرور شرایط ورود را همان لحظه بررسی می‌کند؛ درخواست در صف انتظار باقی نمی‌ماند. اگر پذیرفته شود موقعیت در فهرست موقعیت‌های ثبت‌شده نمایش داده می‌شود و در صورت رد، علت آن اعلام خواهد شد.</p>
                  {!connection?.connected && <p className="mt-2 rounded-lg border border-sky-400/15 bg-sky-400/[0.04] px-3 py-2 text-[10px] leading-5 text-sky-100">بررسی و اسکن تحلیل بازار بدون اتصال API امکان‌پذیر است؛ برای ثبت موقعیت در حساب دمو، اتصال فقط‌خواندنی (READ) نوبیتکس لازم است.</p>}
                </div>
                <button type="button" onClick={(event) => { event.preventDefault(); void loadPaperOpportunities(); }} disabled={paperOpportunityLoading || paperSession.status !== "active"} className="inline-flex h-10 items-center gap-2 rounded-lg border border-[#d6ad60]/40 bg-[#d6ad60]/10 px-4 text-[11px] font-bold text-[#f0d89f] shadow-sm transition-colors hover:bg-[#d6ad60]/15 disabled:cursor-not-allowed disabled:opacity-50">
                  {paperOpportunityLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                  اسکن فرصت‌های بازار
                </button>
              </div>
              {paperOpportunities ? (
                <>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-center sm:grid-cols-4">
                    <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-[10px] text-slate-500">بازه‌های زمانی بررسی‌شده</p><p className="mt-1 font-mono text-sm text-white">{paperOpportunities.analysis_attempt_count}</p></div>
                    <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-[10px] text-slate-500">سیگنال‌های پیدا شده</p><p className="mt-1 font-mono text-sm text-white">{paperOpportunities.candidate_count}</p></div>
                    <div className="rounded-lg border border-emerald-500/10 p-2"><p className="text-[10px] text-slate-500">قابل بررسی</p><p className="mt-1 font-mono text-sm text-emerald-300">{paperOpportunities.screenable_count}</p></div>
                    <div className="rounded-lg border border-amber-500/10 p-2"><p className="text-[10px] text-slate-500">فعلاً قابل ثبت نیست</p><p className="mt-1 font-mono text-sm text-amber-200">{paperOpportunities.blocked_count}</p></div>
                  </div>
                  <p className="mt-2 text-[11px] leading-5 text-slate-400">
                    بررسی بر اساس نمادها و بازه‌های زمانی انتخاب‌شده شما انجام شده است.
                  </p>
                  <p className="mt-1 text-[11px] leading-5 text-slate-400">
                    مرجع آماری: <b className="text-white">{paperOpportunities.historical_benchmark_source === "production_server" ? "گزارش تجمیعی سرور تریدمون" : paperOpportunities.historical_benchmark_source === "local_fallback" ? "سرور در دسترس نبود؛ داده محلی" : "داده محلی"}</b>
                    {" · "}نمونه آماری: <b className="font-mono text-white" dir="ltr">{paperOpportunities.historical_sample_size} / {paperOpportunities.historical_requested_sample_size}</b>
                    {" · "}این آمار فقط برای مرتب‌سازی فرصت‌هاست و به معنی احتمال موفقیت یا تضمین سود نیست.
                    {paperOpportunities.cached ? " · نتیجه بازیابی‌شده از اسکن اخیر" : ""}
                  </p>
                  {paperOpportunities.ranked_candidates.length ? (
                    <div className="mt-3 space-y-2">
                      {paperOpportunities.ranked_candidates.map((item) => (
                        <div key={`${item.ticker}-${item.timeframe}`} className="rounded-xl border border-white/[0.08] bg-[#101b26] p-3">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-mono text-xs font-bold text-white" dir="ltr">{item.market_symbol || item.ticker}</span>
                              <span className="text-[10px] text-slate-500">{item.timeframe}</span>
                              <span className={`rounded-md border px-2 py-0.5 text-[9px] font-bold ${item.direction === "long" ? "border-emerald-400/25 bg-emerald-400/10 text-emerald-300" : "border-rose-400/25 bg-rose-400/10 text-rose-300"}`}>{item.direction === "long" ? "خرید" : "فروش"}</span>
                            </div>
                            <span title="امتیاز رتبه‌بندی تاریخی از ۱۰۰ است؛ احتمال موفقیت یا درصد اطمینان سیگنال نیست." className="cursor-help text-[10px] text-slate-300">امتیاز: {item.screening_score ?? "—"} / ۱۰۰</span>
                          </div>
                          <div className="mt-2 flex flex-wrap justify-end gap-2">
                            <button type="button" onClick={(event) => { event.preventDefault(); void openPaperOpportunity(item); }} disabled={!connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperDailyRisk?.paper_auto_entry_enabled || paperEntryLoading !== null || paperRiskPreviewLoading !== null || paperPositions.filter((position) => position.status === "open").length >= (paperRiskSettings?.max_concurrent_positions ?? 5)} className="inline-flex h-7 items-center gap-1 rounded-md bg-[#c6a15b] px-2 text-[10px] font-bold text-[#030712] transition-colors hover:bg-[#d0ad6c] disabled:cursor-not-allowed disabled:opacity-50">{paperEntryLoading === `${item.market_symbol}-${item.timeframe}` ? <><Loader2 className="h-3 w-3 animate-spin" /> در حال ثبت...</> : paperRiskPreviewLoading === `${item.market_symbol}-${item.timeframe}` ? <><Loader2 className="h-3 w-3 animate-spin" /> محاسبه حجم...</> : "ثبت در حساب دمو"}</button>
                          </div>
                          {paperRiskPreview?.key === `${item.market_symbol}-${item.timeframe}` && <p className="mt-1 text-right text-[10px] text-sky-200">پیش‌نمایش حجم در بخش مدیریت سرمایه نمایش داده شده است.</p>}
                          <div className="mt-3 grid grid-cols-2 gap-2 text-[10px] sm:grid-cols-5">
                            <div className="rounded-lg border border-white/[0.06] bg-[#0b1520] p-2"><p className="text-slate-500">ورود تحلیلی</p><p className="mt-1 font-mono font-semibold text-white" dir="ltr">{displayAmount(String(item.price), 3)}</p></div>
                            <div className="rounded-lg border border-rose-400/10 bg-[#0b1520] p-2"><p className="text-slate-500">حد ضرر</p><p className="mt-1 font-mono font-semibold text-rose-200" dir="ltr">{displayAmount(String(item.stop_loss), 3)}</p></div>
                            <div className="rounded-lg border border-emerald-400/10 bg-[#0b1520] p-2"><p className="text-slate-500">هدف اول</p><p className="mt-1 font-mono font-semibold text-emerald-200" dir="ltr">{displayAmount(String(item.take_profit), 3)}</p></div>
                            <div className="rounded-lg border border-white/[0.06] bg-[#0b1520] p-2"><p className="text-slate-500">اطمینان</p><p className="mt-1 font-semibold text-white">{item.confidence}٪</p></div>
                            <div className="rounded-lg border border-white/[0.06] bg-[#0b1520] p-2"><p className="text-slate-500">RR خالص</p><p className="mt-1 font-mono font-semibold text-white" dir="ltr">{displayAmount(String(item.rr_net), 2)}</p></div>
                          </div>
                          <p className="mt-2 text-[10px] leading-5 text-slate-500">{item.historical_evidence.match_level === "unavailable" ? "شواهد تاریخی هم‌گروه در دسترس نیست" : <>نتایج قطعی: <b className="text-slate-300">{item.historical_evidence.decided} از {item.historical_evidence.signals}</b> · داده خالص معتبر: <b className="text-slate-300">{item.historical_evidence.realized_net_r_sample}</b> · {item.historical_evidence.sample_sufficient ? "نمونه کافی" : "نمونه محدود"}</>}</p>
                          <details className="mt-2 rounded-lg border border-white/[0.06] bg-black/10 px-3 py-2">
                            <summary className="cursor-pointer text-[11px] font-medium text-slate-300">جزئیات سابقه و کیفیت آماری</summary>
                            <p className="mt-2 text-[11px] leading-6 text-slate-400">
                              امتیاز رتبه‌بندی، احتمال موفقیت نیست و از ترکیب نرخ موفقیت تعدیل‌شده (۴۰٪)، نسبت سود به زیان (۲۵٪)، امید ریاضی (۲۰٪)، Profit Factor (۱۰٪) و افت سرمایه (۵٪) ساخته می‌شود. · سطح تطبیق سابقه: {historicalMatchLabel(item.historical_evidence.match_level)} · برد از کل سیگنال‌ها: {item.historical_evidence.signal_success_rate_pct === null ? "—" : `${displayAmount(String(item.historical_evidence.signal_success_rate_pct), 1)}٪`} · برد در نتایج قطعی: {item.historical_evidence.win_rate_pct === null ? "—" : `${displayAmount(String(item.historical_evidence.win_rate_pct), 1)}٪`} · {item.regime === "range" ? "بازار رنج" : item.regime === "trend" ? "بازار روندی" : item.regime}
                              {" · "}{item.strategy === "swing" ? "سوئینگ" : item.strategy}
                              {" · "}{item.risk_profile === "conservative" ? "ریسک محافظه‌کار" : "ریسک تهاجمی"}
                              {" · "}R:R برنامه‌ریزی‌شده: {item.historical_evidence.avg_planned_rr_net === null ? "—" : displayAmount(String(item.historical_evidence.avg_planned_rr_net), 2)}
                              {" · "}امید R پس از کارمزد رفت‌وبرگشت: {item.historical_evidence.net_expectancy_r === null ? "—" : `${displayAmount(String(item.historical_evidence.net_expectancy_r), 2)}R`}
                              {" · "}PF: {item.historical_evidence.profit_factor === null ? "—" : displayAmount(String(item.historical_evidence.profit_factor), 2)}
                              {" · "}افت سرمایه تاریخی: {item.historical_evidence.max_drawdown_r === null ? "—" : `${displayAmount(String(item.historical_evidence.max_drawdown_r), 2)}R`}
                            </p>
                          </details>
                        </div>
                      ))}
                    </div>
                  ) : <p className="mt-3 text-[11px] text-slate-500">{paperOpportunities.candidate_count === 0 ? "در این بررسی سیگنال مناسبی پیدا نشد. جزئیات بررسی را در گزارش زیر ببینید." : "سیگنال‌ها اطلاعات کافی برای بررسی نهایی نداشتند؛ دوباره بازار را بررسی کنید."}</p>}
                  {paperOpportunities.blocked_candidates.length > 0 && (
                    <details className="mt-3 rounded-lg border border-amber-500/10 bg-amber-500/[0.025] p-3">
                      <summary className="cursor-pointer text-xs font-semibold text-amber-100/90">مواردی که فعلاً شرایط ثبت را ندارند · {paperOpportunities.blocked_candidates.length}</summary>
                      <div className="max-h-44 space-y-2 overflow-y-auto">
                        {paperOpportunities.blocked_candidates.map((item) => (
                          <div key={`${item.market_symbol}-${item.timeframe}`} className="border-b border-white/[0.05] pb-2 last:border-0 last:pb-0">
                            <p className="font-mono text-[10px] text-slate-300" dir="ltr">{item.market_symbol || item.ticker} · {item.timeframe}</p>
                            <p className="mt-1 text-[10px] leading-5 text-amber-100/70">{(item.screening_reasons || []).map(screeningReasonLabel).join("، ") || "از فیلتر نهایی عبور نکرد"}</p>
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                  {paperOpportunities.analysis_diagnostics.length > 0 && (
                    <details className="mt-3 rounded-lg border border-white/[0.07] bg-black/10 p-3">
                      <summary className="cursor-pointer text-xs font-semibold text-slate-300">جزئیات بررسی سیگنال‌ها · {paperOpportunities.analysis_diagnostics.length} مورد · {paperOpportunities.shared_analysis_cached ? "از کش مشترک" : `${paperOpportunities.analysis_attempt_count} بررسی تازه`}</summary>
                      <div className="max-h-52 space-y-1 overflow-y-auto">
                        {paperOpportunities.analysis_diagnostics.map((item, index) => (
                          <div key={`${item.symbol}-${item.timeframe}-${index}`} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-white/[0.04] py-1 last:border-0">
                            <span className="font-mono text-[10px] text-slate-300" dir="ltr">{item.symbol} · {item.timeframe}</span>
                            <span className="text-[10px] text-amber-200/80">{analysisReasonLabel(item.reason)}</span>
                            {item.engine && (
                              <div className="w-full text-[10px] leading-5 text-slate-400">
                                <span dir="ltr">
                                  {item.engine.source_requested || "nobitex"}{item.engine.source_used && item.engine.source_used !== item.engine.source_requested ? " → " + item.engine.source_used : ""} · {item.engine.market_type || "futures"} · {item.engine.risk_profile || "aggressive"} · {item.engine.strategy_used || item.engine.strategy || "swing"}
                                </span>
                                <span className="mr-2" dir="ltr">
                                  {item.engine.direction || "—"} · {item.engine.signal || "—"} · score {item.engine.score ?? "—"} · ADX {item.engine.adx ?? "—"} · votes {item.engine.votes_long ?? 0}/{item.engine.votes_short ?? 0}/{item.engine.votes_neutral ?? 0}
                                  {item.engine.required_votes !== undefined ? ` · required ${item.engine.required_votes}` : ""}
                                </span>
                                {item.engine.is_fallback === true && <span className="mr-2 text-amber-200">· داده از منبع جایگزین است؛ برای ربات تعهدی پذیرفته نمی‌شود</span>}
                                {item.engine.analysis_result_missing === true && <span className="mr-2 text-amber-200">· خروجی تحلیل تولید نشده؛ لاگ API علت را ثبت می‌کند</span>}
                                {item.engine.adx_ok === false && <span className="mr-2 text-amber-200">· ADX زیر حد لازم</span>}
                                {item.engine.explanation && <p className="text-slate-500">{item.engine.explanation}</p>}
                                {item.engine.engine_reasons?.length ? <p className="text-slate-500">{item.engine.engine_reasons.join("، ")}</p> : null}
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                  <p className="mt-2 text-[11px] leading-5 text-amber-200/80">رتبه فقط شاخص غربال‌گری است، نه احتمال سود یا تضمین بازدهی. با انتخاب «ثبت موقعیت آزمایشی»، تحلیل، محدودیت حساب، عمق بازار و ریسک دوباره بررسی می‌شود؛ هیچ سفارش واقعی ارسال نمی‌شود.</p>
                  {paperOpportunities.analysis_errors.length > 0 && <p className="mt-1 text-[10px] text-slate-500">خطای کلی تحلیل: {paperOpportunities.analysis_errors.map((item) => item.symbol).join("، ")}</p>}
                </>
              ) : <p className="mt-3 text-[11px] text-slate-500">برای مشاهده فرصت‌های غربال‌شده، دکمه بررسی فرصت‌ها را بزنید.</p>}
            </div>
            <div data-bot-section="report" className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-3 flex items-center justify-between gap-2">
                <div><h4 id="bot-report" className="text-[11px] font-bold text-slate-200">گزارش عملکرد حساب آزمایشی</h4><p className="mt-1 text-[10px] text-slate-500">خلاصه نتایج در این بخش؛ سوابق رویدادها و دفتر هزینه‌ها در نمای داشبورد قرار دارند.</p></div>
                {paperReportLoading && <Loader2 className="h-3.5 w-3.5 animate-spin text-[#d6ad60]" />}
              </div>
              {paperReport ? (
                <>
                  <div className="mb-3 rounded-lg border border-white/[0.06] bg-black/10 p-3">
                    <div className="mb-2 flex items-center justify-between text-[10px]">
                      <span className="text-slate-400">ترکیب معاملات بسته‌شده</span>
                      <span className="font-mono text-slate-300" dir="ltr">{paperReport.closed_trades} trades</span>
                    </div>
                    {paperReport.closed_trades > 0 ? (
                      <>
                        <svg viewBox="0 0 300 24" role="img" aria-label={`برد ${paperReport.wins} معامله و باخت ${paperReport.losses} معامله`} className="h-6 w-full" preserveAspectRatio="none">
                          <rect x="0" y="4" width="300" height="16" rx="8" fill="#263445" />
                          <rect x="0" y="4" width={300 * paperReport.wins / Math.max(1, paperReport.closed_trades)} height="16" rx="8" fill="#34d399" />
                          {paperReport.losses > 0 && <rect x={300 * paperReport.wins / Math.max(1, paperReport.closed_trades)} y="4" width={300 * paperReport.losses / Math.max(1, paperReport.closed_trades)} height="16" rx="8" fill="#f87171" />}
                        </svg>
                        <div className="mt-2 flex flex-wrap justify-between gap-2 text-[10px]">
                          <span className="text-emerald-300">برد: {paperReport.wins}</span>
                          <span className="text-red-300">باخت: {paperReport.losses}</span>
                          <span className="text-slate-500">بدون نتیجه قطعی: {Math.max(0, paperReport.closed_trades - paperReport.wins - paperReport.losses)}</span>
                        </div>
                      </>
                    ) : <p className="text-[10px] text-slate-500">پس از بسته‌شدن نخستین معامله، نمودار نتایج نمایش داده می‌شود.</p>}
                  </div>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {[
                      { label: "معاملات بسته‌شده", value: String(paperReport.closed_trades) },
                      { label: "نرخ برد", value: paperReport.win_rate_pct === null ? "—" : `${displayAmount(paperReport.win_rate_pct, 2)}٪` },
                      { label: "Profit Factor", value: paperReport.profit_factor === null ? "—" : displayAmount(paperReport.profit_factor, 4) },
                      { label: "حداکثر افت سرمایه", value: `${displayAmount(paperReport.max_drawdown_usdt, 3)} USDT` },
                    ].map((item) => <div key={item.label} className="rounded-lg border border-white/[0.06] p-2"><p className="text-[9px] text-slate-500">{item.label}</p><p className="mt-1 font-mono text-xs font-bold text-white" dir="ltr">{item.value}</p></div>)}
                  </div>
                  <div className="mt-2 grid grid-cols-2 gap-2 text-[10px]">
                    <p className="text-slate-400">میانگین سود یا زیان هر معامله: <b className="font-mono text-white" dir="ltr">{paperReport.expectancy_per_closed_trade === null ? "—" : `${displayAmount(paperReport.expectancy_per_closed_trade, 4)} USDT`}</b></p>
                    <p className="text-slate-400">کارمزد ثبت‌شده: <b className="font-mono text-white" dir="ltr">{displayAmount(paperReport.simulated_fill_fees, 4)} USDT</b></p>
                  </div>
                  <p className="mt-2 text-[9px] leading-5 text-amber-200/70">افت سرمایه فعلاً از معاملات بسته‌شده بازسازی می‌شود و هنوز نمودار افت لحظه‌ای درون معامله نیست؛ نتایج صرفاً شبیه‌سازی‌اند.</p>
                </>
              ) : <p className="text-[10px] text-slate-500">گزارش پس از ثبت معاملات آزمایشی محاسبه می‌شود.</p>}
            </div>
          </div>
        )}
      </div>

      <div data-bot-section="market-check" className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-bold text-white">
              <ShieldCheck className="h-4 w-4 text-[#d6ad60]" />
              بررسی بازارهای تعهدی حساب
            </h3>
            <p className="mt-1 text-[10px] leading-5 text-slate-500">
              وضعیت بازار، ظرفیت استخر و محدودیت اهرم حساب برای نمادهای منتخب؛ فقط خواندنی.
              <span className="mt-1 block text-[#e2c17e]">فهرست ربات در این مرحله فقط جفت‌های USDT را بررسی می‌کند؛ موجودی ریالی جداگانه ارزش‌گذاری می‌شود و تبدیل یا انتقال خودکار وجه انجام نمی‌شود.</span>
            </p>
          </div>
          <Button
            type="button"
            onClick={() => void loadMarginMarkets()}
            disabled={!token || marketLoading}
            variant="outline"
            className="h-9 shrink-0 border-white/10 text-xs text-white hover:bg-white/5"
          >
            {marketLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            بررسی بازارها
          </Button>
        </div>

        {marginPools.length > 0 && (
          <div className="mt-4 rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="text-[11px] font-semibold text-slate-200">استخرهای مشارکت فعال</p>
                <p className="mt-1 text-[9px] text-slate-500">اطلاعات عمومی نقدینگی؛ مستقل از فهرست بازارها و محدودیت وکالت حساب</p>
              </div>
              <span className="rounded-md bg-emerald-500/10 px-2 py-1 text-[9px] text-emerald-300">{marginPools.filter((pool) => pool.active).length} استخر فعال</span>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
              {marginPools.map((pool, index) => (
                <div key={`${pool.currency || "unknown"}-${index}`} className="rounded-lg border border-white/[0.06] bg-black/10 px-2.5 py-2">
                  <div className="flex items-center justify-between gap-1">
                    <p className="font-mono text-[11px] font-bold text-white" dir="ltr">{pool.currency || "—"}</p>
                    <span className={pool.status === "inactive" ? "text-[8px] text-amber-300" : "text-[8px] text-emerald-300"}>{pool.status === "inactive" ? "غیرفعال" : pool.status === "exhausted" ? "فعال · ظرفیت تکمیل" : "فعال"}</span>
                  </div>
                  <p className="mt-1 text-[9px] text-slate-400">ظرفیت آزاد</p>
                  <p className={pool.active ? "font-mono text-[10px] text-emerald-300" : "font-mono text-[10px] text-amber-300"} dir="ltr">{pool.available_capacity ?? "نامشخص"}</p>
                  <p className="mt-1 text-[8px] text-slate-600" dir="ltr">{pool.filled_capacity ?? "—"} / {pool.capacity ?? "—"}</p>
                </div>
              ))}
            </div>
          </div>
        )}
        {!connection?.connected && marginMarkets.length === 0 ? (
          <p className="mt-3 rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-500">
            بازارها و استخرهای عمومی بدون اتصال API قابل مشاهده‌اند؛ برای بررسی سقف وکالت حساب، اتصال READ لازم است.
          </p>
        ) : marginMarkets.length === 0 ? (
          <p className="mt-3 rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-500">
            {marketLoading ? "در حال دریافت وضعیت بازارها و محدودیت حساب..." : "برای دریافت وضعیت نمادهای منتخب، دکمه بررسی بازارها را بزنید."}
          </p>
        ) : (
          <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {marginMarkets.map((market) => {
              const sides = market.user_tradeable_sides || [];
              const bothSidesDisabled = market.buy_enabled === false && market.sell_enabled === false;
              const status = !market.market_supported
                ? "این نماد در فهرست بازارهای تعهدی نوبیتکس نیست"
                : market.market_active !== true
                ? "بازار در حال حاضر برای ورود جدید فعال نیست"
                : bothSidesDisabled
                ? "هر دو سمت خرید و فروش برای ورود جدید غیرفعال‌اند"
                : market.pool_status === "inactive"
                ? "استخر متناظر صراحتاً غیرفعال است؛ نوبیتکس ورود جدید را در این وضعیت نمی‌پذیرد"
                : market.delegation_status === "read_failed"
                ? "دریافت محدودیت وکالت حساب ناموفق بود؛ ورود تا بررسی مجدد مسدود است"
                : market.delegation_status === "not_connected"
                ? "بازار در فهرست عمومی فعال است؛ برای تأیید سقف وکالت، اتصال READ لازم است"
                : market.user_delegation_verified && market.user_tradeable
                ? "بازار فعال و محدودیت وکالت حساب تأیید شد"
                : market.user_delegation_verified
                ? "سقف وکالت قابل‌استفاده این حساب کافی نیست"
                : "محدودیت وکالت حساب تأیید نشده است";
              return (
                <div key={market.symbol} className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-white" dir="ltr">{market.symbol}</span>
                    <span className={`rounded-full px-2 py-1 text-[9px] font-bold ${market.user_tradeable ? "bg-emerald-500/10 text-emerald-300" : "bg-white/[0.05] text-slate-400"}`}>
                      {market.user_tradeable ? "شرایط اولیه تأیید شد" : "ورود تأیید نشد"}
                    </span>
                  </div>
                  <p className="mt-2 text-[10px] leading-5 text-slate-400">{status}</p>
                  {sides.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {sides.map((side) => (
                        <span key={side} className="rounded-md border border-[#d6ad60]/15 bg-[#d6ad60]/[0.06] px-2 py-1 text-[9px] text-[#e2c17e]">
                          {side === "buy" ? "خرید" : "فروش"} تا {market.user_max_leverage_by_side?.[side as "buy" | "sell"] || "—"}x
                        </span>
                      ))}
                    </div>
                  )}
                  {(market.daily_position_fee_rate || market.buy_position_fee_rate || market.sell_position_fee_rate) && (
                    <div className="mt-2 rounded-lg border border-white/[0.06] bg-white/[0.02] p-2">
                      <p className="text-[9px] text-slate-400">نرخ روزانه اعلام‌شده تمدید</p>
                      <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-[10px] font-semibold text-slate-200" dir="ltr">
                        {market.buy_position_fee_rate
                          ? <span>BUY: {displayDailyRate(market.buy_position_fee_rate)}</span>
                          : null}
                        {market.sell_position_fee_rate
                          ? <span>SELL: {displayDailyRate(market.sell_position_fee_rate)}</span>
                          : null}
                        {!market.buy_position_fee_rate && !market.sell_position_fee_rate
                          ? <span>{displayDailyRate(market.daily_position_fee_rate)}</span>
                          : null}
                      </div>
                      <p className="mt-1 text-[9px] leading-5 text-slate-500">
                        مبلغ هر تمدید ۸ساعته از این درصد به‌تنهایی قابل محاسبه نیست و به ظرفیت استخر و نرخ زمان تمدید وابسته است.
                      </p>
                    </div>
                  )}
                  <p className="mt-2 text-[9px] text-slate-500">
                    {market.pool_status === "inactive"
                      ? "استخر متناظر غیرفعال گزارش شده است؛ طبق قواعد نوبیتکس ورود جدید مسدود می‌ماند، اما موقعیت‌های باز قابل مدیریت‌اند."
                      : market.pool_status === "exhausted"
                      ? "استخر هنوز فعال است اما ظرفیت عمومی آن پر گزارش شده؛ اگر delegation باقی‌مانده حساب شما مثبت باشد، ظرفیت از قبل تخصیص‌یافته می‌تواند قابل استفاده باشد."
                      : market.pool_status === "active"
                      ? "استخر متناظر ظرفیت آزاد دارد؛ سقف نهایی ورود همچنان از delegation limit حساب و کنترل ریسک تعیین می‌شود."
                      : "ظرفیت دقیق استخر در داده عمومی مشخص نیست؛ این ابهام مانع تحلیل نمی‌شود و ظرفیت ورود با پاسخ تازه delegation حساب بررسی خواهد شد."}
                  </p>
                  <p className="mt-2 text-[9px] text-slate-600">ثبت سفارش واقعی: غیرفعال</p>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-amber-400/15 bg-amber-400/[0.04] p-3 text-[11px] leading-6 text-amber-100/80">
        <p className="font-bold text-amber-200">نکته مهم درباره امنیت حساب</p>
        <p className="mt-1">در نسخه فعلی، ربات فقط معاملات آزمایشی را در تریدمون ثبت می‌کند و هیچ سفارش واقعی، برداشت خارجی یا انتقال خودکار انجام نمی‌دهد. انتقال داخلی بین کیف‌پول‌های خودتان، در صورت فعال‌بودن مجوز جداگانه WALLET_TRANSFER، فقط با تأیید صریح شما ممکن است. برای اتصال صرفاً خواندنی، فقط مجوز READ را انتخاب کنید.</p>
      </div>

      <Dialog open={confirmation !== null} onOpenChange={(open) => { if (!open && !confirmationLoading) setConfirmation(null); }}>
        <DialogContent className="max-w-md border border-[#d6ad60]/25 bg-[#101923] text-white">
          <DialogHeader className="pl-0">
            <DialogTitle className="flex items-center gap-2 text-sm font-bold text-white"><AlertTriangle className="h-5 w-5 text-amber-200" />{confirmation?.title}</DialogTitle>
            <DialogDescription className="pt-2 text-xs leading-6 text-slate-300">{confirmation?.description}</DialogDescription>
          </DialogHeader>
          <DialogFooter className="border-white/10 bg-[#0b1620]">
            <Button type="button" variant="outline" disabled={confirmationLoading} onClick={() => setConfirmation(null)} className="h-10 border-white/10 text-xs text-slate-200">انصراف</Button>
            <Button type="button" disabled={confirmationLoading} onClick={async () => { if (!confirmation) return; setConfirmationLoading(true); try { await confirmation.onConfirm(); } finally { setConfirmationLoading(false); } }} className="h-10 bg-[#c6a15b] text-xs font-bold text-[#111720] hover:bg-[#d0ad6c]">{confirmationLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : null}{confirmation?.confirmLabel}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      </div>
    </section>
  );
}

function BotIcon() {
  return <Wallet className="h-5 w-5" />;
}
