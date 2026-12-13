"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  CircleHelp,
  KeyRound,
  Loader2,
  LockKeyhole,
  RefreshCw,
  ShieldCheck,
  Unplug,
  Wallet,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { getToken } from "@/lib/auth";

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
    nobitex_ed25519_private_key_must_be_32_bytes: "طول کلید خصوصی با قالب Ed25519 سازگار نیست.",
    nobitex_request_timeout: "پاسخ نوبیتکس در زمان مقرر دریافت نشد.",
    nobitex_network_error: "ارتباط با نوبیتکس برقرار نشد.",
    nobitex_invalid_json_response: "پاسخ دریافتی از نوبیتکس معتبر نیست.",
    invalid_permissions: "مجوز انتخاب‌شده معتبر نیست.",
    read_permission_required: "کلید API باید مجوز فقط‌خواندنی READ داشته باشد.",
    unsupported_permission_requested: "در این مرحله فقط مجوز READ پشتیبانی می‌شود.",
    credential_encryption_not_configured: "رمزنگاری امن در سرور هنوز پیکربندی نشده است.",
    credential_encryption_unavailable: "سرویس رمزنگاری موقتاً در دسترس نیست.",
    nobitex_key_verification_failed: "اعتبارسنجی کلید نوبیتکس ناموفق بود.",
    nobitex_request_rejected: "نوبیتکس درخواست را نپذیرفت؛ کلید و دسترسی آن را بررسی کنید.",
    paper_candidate_not_available: "تحلیل تازه برای این نماد و تایم‌فریم سیگنال معتبر ارائه نکرد.",
    paper_market_not_publicly_available: "بازار تعهدی یا ظرفیت استخر این نماد در حال حاضر در دسترس نیست.",
    paper_orderbook_snapshot_stale: "عمق بازار به‌اندازه کافی تازه نیست؛ دوباره تلاش کنید.",
    insufficient_orderbook_depth: "عمق سفارش‌های موجود برای حجم محاسبه‌شده کافی نیست.",
    paper_execution_cost_profile_required: "ابتدا فرض کارمزد و لغزش را در بخش هزینه شبیه‌سازی ذخیره کنید.",
    paper_risk_settings_required: "ابتدا محدودیت‌های مدیریت ریسک را ذخیره کنید.",
    paper_entry_kill_switch_active: "کلید توقف ورودهای آزمایشی فعال است.",
    paper_position_already_open: "برای این نماد یک موقعیت آزمایشی باز دارید؛ ابتدا همان موقعیت را ببندید.",
    paper_position_not_open: "این موقعیت قبلاً بسته شده یا دیگر باز نیست.",
    paper_close_orderbook_depth_unavailable: "برای بستن موقعیت، عمق سفارش کافی در دسترس نیست.",

  };
  if (code.startsWith("paper_entry_blocked:")) {
    return "ورود آزمایشی به‌دلیل عبور نکردن از کنترل‌های ریسک مسدود شد: " + code.slice("paper_entry_blocked:".length);
  }
  if (code.startsWith("تعداد درخواست زیاد است")) {
    return `${code}؛ برای اسکن بعدی تا پایان زمان اعلام‌شده صبر کنید.`;
  }
  return messages[code] || "عملیات انجام نشد. اطلاعات اتصال و دسترسی API را بررسی کنید.";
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
    historical_profit_factor_unavailable: "Profit Factor تاریخی موجود نیست",
    historical_profit_factor_below_threshold: "Profit Factor تاریخی کمتر از ۱ است",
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
          <p className="text-[9px] text-slate-500 sm:text-[10px]">موجودی آزاد</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-white sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_active_balance ?? wallet.active_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
        <div className="min-w-0 border-x border-white/[0.07] px-1">
          <p className="text-[9px] text-slate-500 sm:text-[10px]">مسدود</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-slate-300 sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_blocked_balance ?? wallet.blocked_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
        <div className="min-w-0">
          <p className="text-[9px] text-slate-500 sm:text-[10px]">کل موجودی</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-[#e2c17e] sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_total_balance ?? wallet.total_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
      </div>
      <div className="mt-3 flex items-center justify-between border-t border-white/[0.07] pt-2">
        <span className="text-[10px] text-slate-500">ارزش تقریبی به تومان</span>
        <span className="text-xs font-black text-[#e2c17e]" dir="ltr">{displayAmount(wallet.value_toman, 0)} تومان</span>
      </div>
    </div>
  );
}

export function TradingBotPanel() {
  const [connection, setConnection] = useState<Connection | null>(null);
  const [wallets, setWallets] = useState<WalletRow[]>([]);
  const [walletTotals, setWalletTotals] = useState<WalletTotals | null>(null);
  const [accountValueChange, setAccountValueChange] = useState<AccountValueChange | null>(null);
  const [marginMarkets, setMarginMarkets] = useState<MarginMarketRow[]>([]);
  const [positions, setPositions] = useState<MarginPositionRow[]>([]);
  const [positionsLoading, setPositionsLoading] = useState(false);
  const [paperSession, setPaperSession] = useState<PaperSession | null>(null);
  const [paperPositions, setPaperPositions] = useState<PaperPositionRow[]>([]);
  const [paperEvents, setPaperEvents] = useState<PaperEventRow[]>([]);
  const [paperCostEvents, setPaperCostEvents] = useState<PaperCostLedgerEvent[]>([]);
  const [paperCostSummary, setPaperCostSummary] = useState<PaperCostLedgerSummary | null>(null);
  const [paperCostEventsLoading, setPaperCostEventsLoading] = useState(false);
  const [paperEventsLoading, setPaperEventsLoading] = useState(false);
  const [paperReport, setPaperReport] = useState<PaperReport | null>(null);
  const [paperOpportunities, setPaperOpportunities] = useState<PaperOpportunityResult | null>(null);
  const [paperOpportunityLoading, setPaperOpportunityLoading] = useState(false);
  const paperOpportunityRequest = useRef(false);
  const [paperReportLoading, setPaperReportLoading] = useState(false);
  const [paperEquity, setPaperEquity] = useState("100");
  const [paperLoading, setPaperLoading] = useState(false);
  const [paperPositionsLoading, setPaperPositionsLoading] = useState(false);
  const [paperExecutionCosts, setPaperExecutionCosts] = useState<PaperExecutionCosts | null>(null);
  const [paperExecutionCostDraft, setPaperExecutionCostDraft] = useState<PaperExecutionCostDraft>({ fee_pct: "", exit_slippage_pct: "" });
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
  const [paperRiskSettingsPersisted, setPaperRiskSettingsPersisted] = useState(false);
  const [paperRiskDraft, setPaperRiskDraft] = useState<PaperRiskDraft>({
    risk_profile: "aggressive", allocation_usdt: "100", max_margin_per_trade_usdt: "25",
    risk_per_trade_pct: "1", max_daily_loss_pct: "3", max_concurrent_positions: 2,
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
      setAccountValueChange(payload.account_value_change_today && typeof payload.account_value_change_today === "object" ? payload.account_value_change_today as AccountValueChange : null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موجودی کیف‌پول‌ها انجام نشد.");
    } finally {
      setWalletLoading(false);
    }
  }, [token, authHeaders]);

  const loadTransferHistory = useCallback(async () => {
    if (!token || !connection?.connected || !connection.permissions?.includes("WALLET_TRANSFER")) {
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
  }, [token, authHeaders, connection?.connected, connection?.permissions?.join(",")]);

  const loadPositions = useCallback(async () => {
    if (!token) return;
    setPositionsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/account/positions`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPositions(Array.isArray(payload.positions) ? payload.positions : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موقعیت‌های باز انجام نشد.");
    } finally { setPositionsLoading(false); }
  }, [token, authHeaders]);



  const loadPaperSession = useCallback(async () => {
    if (!token) return;
    setPaperLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/session`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperSession(payload.session && typeof payload.session === "object" ? payload.session as PaperSession : null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت حساب آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  }, [token, authHeaders]);

  const loadPaperRiskSettings = useCallback(async () => {
    if (!token || !paperSession || paperSession.status !== "active") return;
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
  }, [token, authHeaders, paperSession?.id, paperSession?.status]);

  const loadPaperDailyRisk = useCallback(async () => {
    if (!token || !paperSession) return;
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/risk-status?session_id=${paperSession.id}`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperDailyRisk(payload.daily_risk as PaperDailyRiskStatus);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت ریسک روزانه انجام نشد.");
    }
  }, [token, authHeaders, paperSession?.id]);

  const setPaperAutoEntry = async (active: boolean) => {
    if (!token || !paperSession || paperSession.status !== "active" || paperAutoEntrySaving) return;
    if (active && (!connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperDailyRisk?.paper_kill_switch_active)) {
      setError("برای فعال‌سازی ورود خودکار، اتصال READ، تنظیمات ریسک و فرض هزینه ذخیره‌شده لازم است و کلید توقف باید خاموش باشد.");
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
        ? "ورود خودکار Paper فعال شد؛ اجرای آن به فعال بودن هر دو worker ورود خودکار و مدیریت موقعیت نیاز دارد؛ هیچ سفارش واقعی ثبت نمی‌شود."
        : "ورود خودکار Paper غیرفعال شد؛ مدیریت موقعیت‌های باز ادامه دارد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "تغییر وضعیت ورود خودکار انجام نشد.");
    } finally {
      setPaperAutoEntrySaving(false);
    }
  };

  const setPaperKillSwitch = async (active: boolean) => {
    if (!token || !paperSession || paperSession.status !== "active" || paperKillSwitchSaving) return;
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
    if (!token || !paperSession || paperSession.status !== "active") return;
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/execution-costs`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const costs = payload.execution_costs as PaperExecutionCosts | null;
      setPaperExecutionCosts(costs);
      setPaperExecutionCostDraft(costs ? {
        fee_pct: (Number(costs.fee_rate) * 100).toString(),
        exit_slippage_pct: (Number(costs.exit_slippage_rate) * 100).toString(),
      } : { fee_pct: "", exit_slippage_pct: "" });
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت فرض هزینه اجرا انجام نشد.");
    }
  }, [token, authHeaders, paperSession?.id, paperSession?.status]);

  const savePaperExecutionCosts = async () => {
    if (!token || !paperSession || paperSession.status !== "active" || paperExecutionCostSaving) return;
    const feePct = normalizeRatePercent(paperExecutionCostDraft.fee_pct, 10);
    const exitPct = normalizeRatePercent(paperExecutionCostDraft.exit_slippage_pct, 5);
    if (feePct === null || exitPct === null) {
      setError("نرخ کارمزد باید بین صفر تا ۱۰٪ و لغزش خروج بین صفر تا ۵٪ باشد.");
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
      setNotice("فرض هزینه‌های شبیه‌سازی ذخیره شد؛ این مقادیر نرخ برآوردی شما هستند، نه نرخ تأییدشده صرافی.");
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
        body: JSON.stringify(paperRiskDraft), cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperRiskSettings(payload.risk_settings as PaperRiskSettings);
      setPaperRiskSettingsPersisted(true);
      setNotice("محدودیت‌های مدیریت ریسک حساب آزمایشی ذخیره شد؛ اجرای خودکار همچنان غیرفعال است.");
      setPaperRiskPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "ذخیره تنظیمات ریسک انجام نشد.");
    } finally { setPaperRiskSaving(false); }
  };

  const closePaperPosition = async (item: PaperPositionRow) => {
    if (!token || !paperSession || paperSession.status !== "active" || item.status !== "open" || paperCloseLoading !== null) return;
    if (paperCloseRequests.current.has(item.id)) return;
    const confirmed = window.confirm(
      `بستن موقعیت آزمایشی ${item.symbol}؟\n\nاین عملیات فقط در دفتر شبیه‌سازی ثبت می‌شود و هیچ سفارش واقعی به نوبیتکس ارسال نمی‌کند. اگر عمق بازار کافی نباشد، فقط بخش قابل اجرا بسته می‌شود.`
    );
    if (!confirmed) return;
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

  const openPaperOpportunity = async (item: PaperOpportunity) => {
    if (!token || !paperSession || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperEntryLoading) return;
    if (!connection?.connected) {
      setError("برای کنترل محدودیت حساب، ابتدا اتصال READ نوبیتکس را برقرار کنید.");
      return;
    }
    const key = `${item.market_symbol}-${item.timeframe}`;
    if (paperEntryRequests.current.has(key)) return;
    const confirmed = window.confirm(
      `ثبت موقعیت آزمایشی ${item.market_symbol} در تایم‌فریم ${item.timeframe} با اهرم ${paperRiskSettings.max_leverage}x؟\n\nاین عملیات فقط در حساب شبیه‌سازی انجام می‌شود و هیچ سفارش یا انتقال وجه واقعی به نوبیتکس ارسال نمی‌کند.`
    );
    if (!confirmed) return;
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
      setNotice(payload.duplicate
        ? "این درخواست قبلاً ثبت شده است؛ موقعیت تکراری ساخته نشد."
        : "موقعیت آزمایشی پس از بررسی مجدد تحلیل، ریسک و عمق بازار ثبت شد؛ هیچ سفارش واقعی ارسال نشد.");
      await Promise.all([loadPaperSession(), loadPaperPositions(), loadPaperEvents(), loadPaperReport(), loadPaperDailyRisk()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "ثبت موقعیت آزمایشی انجام نشد.");
    } finally {
      paperEntryRequests.current.delete(key);
      setPaperEntryLoading(null);
    }
  };

  const previewPaperOpportunity = async (item: PaperOpportunity) => {
    if (!token || !paperSession || !paperRiskSettings || paperRiskPreviewLoading) return;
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
      setPaperRiskPreview({ key, data: payload.preview as PaperRiskPreview });
    } catch (err) {
      setError(err instanceof Error ? err.message : "محاسبه حجم آزمایشی انجام نشد.");
    } finally { setPaperRiskPreviewLoading(null); }
  };

  const loadPaperPositions = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperPositionsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/positions?session_id=${paperSession.id}&limit=50`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperPositions(Array.isArray(payload.positions) ? payload.positions : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موقعیت‌های آزمایشی انجام نشد.");
    } finally {
      setPaperPositionsLoading(false);
    }
  }, [token, authHeaders, paperSession]);

  const loadPaperEvents = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperEventsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/events?session_id=${paperSession.id}&limit=30`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperEvents(Array.isArray(payload.events) ? payload.events as PaperEventRow[] : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت رویدادهای ربات انجام نشد.");
    } finally {
      setPaperEventsLoading(false);
    }
  }, [token, authHeaders, paperSession]);

  const loadPaperCostEvents = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperCostEventsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/cost-events?session_id=${paperSession.id}&limit=50`, {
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
  }, [token, authHeaders, paperSession]);

  const loadPaperReport = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperReportLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/report?session_id=${paperSession.id}`, {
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
  }, [token, authHeaders, paperSession]);

  const startPaperSession = async () => {
    if (!token) return;
    const amount = normalizeUsdtAmount(paperEquity);
    if (!amount) {
      setError("سرمایه آزمایشی باید یک عدد مثبت به USDT باشد.");
      return;
    }
    setPaperLoading(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/session`, {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ initial_equity: amount, equity_currency: "USDT" }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail === "active_paper_session_exists" ? "یک نشست آزمایشی فعال دارید." : errorText(payload.detail));
      setPaperSession(payload.session as PaperSession);
      setPaperPositions([]);
      setNotice("حساب آزمایشی ایجاد شد؛ هنوز پردازش خودکار معاملات فعال نشده است.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "ایجاد حساب آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  };

  const stopPaperSession = async () => {
    if (!token || !paperSession || paperSession.status !== "active") return;
    if (!window.confirm("نشست آزمایشی متوقف شود؟")) return;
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
      setNotice("نشست آزمایشی متوقف شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "توقف نشست آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  };

  const loadPaperOpportunities = async () => {
    if (!token || !paperSession || paperSession.status !== "active" || paperOpportunityRequest.current) return;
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
      if (!current?.connected) { setWallets([]); setWalletTotals(null); setAccountValueChange(null); }
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت اتصال انجام نشد.");
    } finally {
      setLoading(false);
    }
  }, [token, authHeaders]);

  useEffect(() => {
    void loadConnection();
    void loadPaperSession();
  }, [loadConnection, loadPaperSession]);

  useEffect(() => {
    if (paperSession) {
      void loadPaperPositions();
      void loadPaperEvents();
      void loadPaperCostEvents();
      void loadPaperReport();
      void loadPaperRiskSettings();
      void loadPaperExecutionCosts();
      void loadPaperDailyRisk();
    } else {
      setPaperPositions([]);
      setPaperReport(null);
      setPaperRiskSettings(null);
      setPaperExecutionCosts(null);
      setPaperDailyRisk(null);
      setPaperExecutionCostDraft({ fee_pct: "", exit_slippage_pct: "" });
      setPaperRiskSettingsPersisted(false);
      setPaperRiskPreview(null);
    }
  }, [paperSession?.id, loadPaperPositions, loadPaperEvents, loadPaperCostEvents, loadPaperReport, loadPaperRiskSettings, loadPaperExecutionCosts, loadPaperDailyRisk]);

  useEffect(() => {
    if (!paperSession) {
      setPaperEvents([]);
      return;
    }
    const timer = window.setInterval(() => { void loadPaperEvents(); void loadPaperCostEvents(); }, 15000);
    return () => window.clearInterval(timer);
  }, [paperSession?.id, loadPaperEvents, loadPaperCostEvents]);

  useEffect(() => {
    if (connection?.connected) void loadWallets();
  }, [connection?.connected, loadWallets]);

  useEffect(() => {
    if (!connection?.connected) return;
    void loadPositions();
  }, [connection?.connected, loadPositions]);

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
      setConnection(payload.connection as Connection);
      setPublicKey("");
      setWallets([]);
      setWalletTotals(null);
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

  const handleDisconnect = async () => {
    if (!token || !window.confirm("اتصال نوبیتکس قطع شود؟ کلید ذخیره‌شده در تریدمون پاک خواهد شد.")) return;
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
      setMarginMarkets([]);
      setPrivateKey("");
      setPublicKey("");
      setNotice("اتصال قطع شد و اطلاعات کلید از رکورد فعال پاک شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "قطع اتصال انجام نشد.");
    } finally {
      setDisconnecting(false);
    }
  };

  const handleWalletTransfer = async () => {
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
          void loadTransferHistory();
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
      await Promise.all([loadTransferHistory(), loadWallets()]);
    } catch (err) {
      // A browser/network failure after dispatch is ambiguous: retain the same
      // idempotency key and block new transfers until history is reconciled.
      setTransferPendingReconciliation(true);
      setNotice("ارتباط هنگام انتقال قطع شد؛ نتیجه نامشخص است. درخواست را دوباره ارسال نکنید و موجودی/تاریخچه را بررسی کنید.");
      void loadTransferHistory();
    } finally {
      setTransferLoading(false);
    }
  };

  useEffect(() => {
    if (connection?.connected && connection.permissions?.includes("WALLET_TRANSFER")) {
      void loadTransferHistory();
    } else {
      setTransferHistory([]);
      setTransferPendingReconciliation(false);
      setTransferIdempotencyKey(null);
    }
  }, [connection?.connected, connection?.permissions?.join(","), loadTransferHistory]);

  const groupedWallets = useMemo(() => ({
    spot: wallets.filter((wallet) => wallet.type === "spot"),
    margin: wallets.filter((wallet) => wallet.type === "margin"),
  }), [wallets]);

  return (
    <section data-trading-bot="true" className="tm-bot-shell space-y-4 sm:space-y-5" dir="rtl">
      <div className="relative overflow-hidden rounded-2xl border border-[#d6ad60]/20 bg-[#101d28] p-4 sm:p-6">
        <div className="pointer-events-none absolute -left-12 -top-16 h-44 w-44 rounded-full border border-[#d6ad60]/10" />
        <div className="relative flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-[#d6ad60]/25 bg-[#d6ad60]/10 text-[#e2c17e]">
            <BotIcon />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-black text-white sm:text-lg">ربات معامله‌گر تریدمون</h2>
              <span className="rounded-full border border-sky-400/20 bg-sky-400/10 px-2 py-1 text-[9px] font-bold text-sky-300">مرحله اتصال امن</span>
            </div>
            <p className="mt-2 max-w-3xl text-[11px] leading-6 text-slate-300 sm:text-xs">
              در این مرحله اتصال READ و مشاهده کیف‌پول‌های اسپات و تعهدی فعال است. انتقال داخلی بین همین دو کیف‌پول پس از تأیید testnet و کنترل‌های ایمنی فعال می‌شود؛ برداشت خارجی و ثبت سفارش فعلاً غیرفعال‌اند.
            </p>
          </div>
        </div>
      </div>

      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-red-500/20 bg-red-500/[0.07] p-3 text-xs leading-6 text-red-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
          <span>{error}</span>
        </div>
      )}
      {notice && (
        <div role="status" className="flex items-start gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/[0.07] p-3 text-xs leading-6 text-emerald-200">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
          <span>{notice}</span>
        </div>
      )}

      <div className="tm-bot-overview">
        <div className="tm-bot-overview-head">
          <div>
            <p className="tm-bot-eyebrow">مرکز کنترل تریدمون</p>
            <h3 className="tm-bot-overview-title">وضعیت ربات در یک نگاه</h3>
            <p className="tm-bot-overview-copy">
              {connection?.connected
                ? paperSession?.status === "active"
                  ? "حساب متصل است و محیط شبیه‌سازی آماده بررسی فرصت‌هاست."
                  : "حساب نوبیتکس متصل است؛ برای شروع، نشست آزمایشی را از بخش مدیریت ربات فعال کنید."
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
            <strong className="tm-bot-metric-value">{paperSession?.status === "active" ? "شبیه‌سازی فعال" : paperSession?.status === "stopped" ? "نشست متوقف" : "هنوز شروع نشده"}</strong>
            <span className="tm-bot-metric-hint">معامله واقعی و برداشت غیرفعال است</span>
          </div>
          <div className="tm-bot-metric">
            <span className="tm-bot-metric-label">موقعیت‌های تعهدی نوبیتکس</span>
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

      <nav aria-label="دسترسی سریع بخش‌های ربات" className="tm-bot-nav">
        <a href="#bot-connect">اتصال حساب</a>
        <a href="#bot-wallets">موجودی</a>
        <a href="#bot-nobitex-positions">موقعیت نوبیتکس</a>
        <a href="#bot-paper">کنترل ربات</a>
        <a href="#bot-risk">مدیریت ریسک</a>
        <a href="#bot-opportunities">فرصت‌ها</a>
        <a href="#bot-report">گزارش عملکرد</a>
      </nav>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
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
                <Button type="button" onClick={handleDisconnect} disabled={disconnecting} variant="destructive" className="flex-1">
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
                      <button type="button" onClick={() => void loadTransferHistory()} disabled={transferHistoryLoading} className="text-[9px] text-slate-400 hover:text-white">بروزرسانی</button>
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
                <label htmlFor="nobitex-public-key" className="mb-1.5 block text-[11px] font-medium text-slate-300">کلید عمومی API</label>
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
                <label htmlFor="nobitex-private-key" className="mb-1.5 block text-[11px] font-medium text-slate-300">کلید خصوصی API</label>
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
                <span className="mt-1 block">انتقال داخلی بین کیف‌پول‌های اسپات و تعهدی اختیاری است و فقط با تأیید جداگانه شما انجام می‌شود.</span>
                <span className="mt-1 block">اگر محدودیت IP روی کلید فعال است، IP خروجی سرور API تریدمون باید در فهرست مجاز باشد.</span>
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

        <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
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

      <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
        <div className="mb-3 flex items-center justify-between gap-3">
          <div><h3 id="bot-nobitex-positions" className="text-sm font-bold text-white">موقعیت‌های باز تعهدی</h3><p className="mt-1 text-[10px] text-slate-500">اطلاعات مستقیم از نوبیتکس؛ فقط خواندنی</p></div>
          <Button type="button" onClick={() => void loadPositions()} disabled={!connection?.connected || positionsLoading} variant="outline" className="h-9 border-white/10 text-xs text-white">
            {positionsLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />} به‌روزرسانی
          </Button>
        </div>
        {!connection?.connected ? <p className="rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-500">برای مشاهده موقعیت‌ها ابتدا حساب نوبیتکس را متصل کنید.</p>
        : positionsLoading && positions.length === 0 ? <div className="flex min-h-20 items-center justify-center"><Loader2 className="h-5 w-5 animate-spin text-[#d6ad60]" /></div>
        : positions.length === 0 ? <p className="rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-400">در پاسخ فعلی نوبیتکس موقعیت باز فعالی دریافت نشد. این بخش موجودی کیف‌پول تعهدی را نشان نمی‌دهد.</p>
        : <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">{positions.map((position) => (
          <div key={position.id} className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2"><span className="font-mono text-xs font-bold text-white" dir="ltr">{position.srcCurrency}/{position.dstCurrency}</span><span className="rounded-full bg-emerald-500/10 px-2 py-1 text-[9px] font-bold text-emerald-300">{position.side === "buy" ? "خرید تعهدی" : "فروش تعهدی"} · {position.status}</span></div>
            <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-[10px]">
              <div><span className="text-slate-500">اهرم</span><p className="mt-1 text-white" dir="ltr">{position.leverage ?? "نامشخص"}x</p></div>
              <div><span className="text-slate-500">وجه تضمین</span><p className="mt-1 text-white" dir="ltr">{displayAmount(position.collateral ?? null)} {position.dstCurrency}</p></div>
              <div><span className="text-slate-500">قیمت ورود</span><p className="mt-1 text-white" dir="ltr">{displayAmount(position.entryPrice ?? null)}</p></div>
              <div><span className="text-slate-500">قیمت لیکوئید</span><p className="mt-1 text-amber-200" dir="ltr">{displayAmount(position.liquidationPrice ?? null)}</p></div>
              <div><span className="text-slate-500">سود/زیان شناور</span><p className="mt-1 text-white" dir="ltr">{displayAmount(position.unrealizedPNL ?? null)} {position.dstCurrency}</p></div>
              <div><span className="text-slate-500">درصد سود/زیان</span><p className="mt-1 text-white" dir="ltr">{position.unrealizedPNLPercent ?? "نامشخص"}%</p></div>
              <div><span className="text-slate-500">هزینه تمدید اعلام‌شده</span><p className="mt-1 text-amber-200" dir="ltr">{displayAmount(position.extensionFee ?? null)} {position.dstCurrency}</p></div>
              <div><span className="text-slate-500">تاریخ انقضای موقعیت</span><p className="mt-1 text-white" dir="ltr">{position.expirationDate ?? "نامشخص"}</p></div>
            </div>
          </div>
        ))}</div>}
      </div>

      <div className="rounded-2xl border border-[#d6ad60]/20 bg-[#101923] p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 id="bot-paper" className="text-sm font-bold text-white">حساب آزمایشی (Paper Trading)</h3>
            <p className="mt-1 text-[10px] leading-5 text-slate-400">سرمایه فرضی به USDT؛ بدون سفارش واقعی و بدون انتقال وجه.</p>
          </div>
          <span className="rounded-full border border-sky-400/20 bg-sky-400/10 px-2 py-1 text-[9px] font-bold text-sky-300">فقط شبیه‌سازی</span>
        </div>
        <div className="mt-3 rounded-xl border border-sky-400/15 bg-sky-400/[0.035] p-3">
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
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">اتصال امن نوبیتکس</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{connection?.connected ? "اتصال فقط‌خواندنی برقرار است." : "کلید API با مجوز READ؛ بدون دسترسی معامله و برداشت."}</p></div>
            </div>
            <div className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-[#09131d]/70 p-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${paperSession ? "bg-emerald-500/15 text-emerald-300" : "bg-white/[0.07] text-slate-300"}`}>{paperSession ? <CheckCircle2 className="h-3.5 w-3.5" /> : "۲"}</span>
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">ساخت حساب تمرینی</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{paperSession ? "حساب آزمایشی شما آماده است." : "سرمایه فرضی تعیین کنید؛ پول واقعی جابه‌جا نمی‌شود."}</p></div>
            </div>
            <div className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-[#09131d]/70 p-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${paperExecutionCosts && paperRiskSettings ? "bg-emerald-500/15 text-emerald-300" : "bg-white/[0.07] text-slate-300"}`}>{paperExecutionCosts && paperRiskSettings ? <CheckCircle2 className="h-3.5 w-3.5" /> : "۳"}</span>
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">هزینه و حد ریسک</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{paperExecutionCosts && paperRiskSettings ? "فرض هزینه و محدودیت ریسک ذخیره شده است." : "کارمزد و لغزش را مشخص و سقف ریسک را ذخیره کنید."}</p></div>
            </div>
          </div>
          <p className="mt-2 text-[9px] leading-5 text-slate-500">پیشنهاد شروع: پروفایل محافظه‌کار و اهرم حداکثر ۱ تا ۳ برابر. ورود خودکار به‌صورت پیش‌فرض خاموش می‌ماند.</p>
        </div>
        {paperLoading && !paperSession ? (
          <div className="mt-4 flex min-h-16 items-center justify-center"><Loader2 className="h-5 w-5 animate-spin text-[#d6ad60]" /></div>
        ) : !paperSession ? (
          <div className="mt-4 rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
            <p className="text-[11px] leading-6 text-slate-300">برای ساخت حساب آزمایشی، سرمایه فرضی موردنظر را وارد کنید. این مبلغ از کیف‌پول واقعی کسر نمی‌شود.</p>
            <div className="mt-3 flex flex-col gap-2 sm:flex-row">
              <div className="flex-1">
                <label htmlFor="paper-equity" className="mb-1 block text-[10px] text-slate-400">سرمایه اولیه (USDT)</label>
                <Input id="paper-equity" inputMode="decimal" value={paperEquity} onChange={(event) => setPaperEquity(event.target.value)} dir="ltr" className="h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" placeholder="100" />
              </div>
              <Button type="button" onClick={() => void startPaperSession()} disabled={paperLoading || !paperEquity.trim()} className="mt-auto h-10 bg-[#c6a15b] font-bold text-[#030712] hover:bg-[#d0ad6c]">
                {paperLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : null} ایجاد حساب آزمایشی
              </Button>
            </div>
            <p className="mt-2 text-[10px] text-slate-500">حساب آزمایشی مستقل از کلید API و موجودی واقعی است؛ داده‌های بازار از منبع عمومی نوبیتکس دریافت می‌شوند.</p>
          </div>
        ) : (
          <div className="mt-4 space-y-3">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {[
                { label: "سرمایه اولیه", value: paperSession.initial_equity },
                { label: "ارزش حساب", value: paperSession.current_equity },
                { label: "سود/زیان تحقق‌یافته", value: paperSession.realized_pnl },
                { label: "سود/زیان شناور", value: paperSession.unrealized_pnl },
              ].map((item) => <div key={item.label} className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3"><p className="text-[9px] text-slate-500">{item.label}</p><p className="mt-1 break-all font-mono text-xs font-bold text-white" dir="ltr">{displayAmount(item.value, 3)} USDT</p></div>)}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-[10px] text-slate-500">وضعیت: {paperSession.status === "active" ? "فعال" : "متوقف"} · شناسه #{paperSession.id}</p>
              <div className="flex gap-2">
                <Button type="button" variant="outline" onClick={() => { void loadPaperSession(); void loadPaperPositions(); void loadPaperReport(); }} disabled={paperLoading || paperPositionsLoading || paperReportLoading} className="h-9 border-white/10 text-xs text-white"><RefreshCw className="h-3.5 w-3.5" /> به‌روزرسانی</Button>
                {paperSession.status === "active" && <Button type="button" variant="destructive" onClick={() => void stopPaperSession()} disabled={paperLoading || paperPositions.some((item) => item.status === "open")} className="h-9 text-xs">توقف نشست</Button>}
              </div>
            </div>
            {paperSession.status === "active" && <p className="rounded-lg border border-amber-400/15 bg-amber-400/[0.04] p-2 text-[10px] leading-5 text-amber-100/80">{paperDailyRisk?.paper_auto_entry_enabled ? "ورود خودکار Paper با تنظیمات ذخیره‌شده فعال است؛ اجرای آن به فعال بودن worker زمان‌بندی‌شده در سرور وابسته است. هیچ سفارش واقعی ارسال نمی‌شود." : "ورود خودکار Paper غیرفعال است؛ موقعیت آزمایشی فقط با تأیید شما و پس از بررسی دوباره تحلیل، ریسک و عمق بازار ثبت می‌شود. هیچ سفارش واقعی ارسال نمی‌شود."}</p>}
            {paperSession.status === "active" && (
              <div className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div><h4 id="bot-risk" className="text-[11px] font-bold text-slate-200">مدیریت سرمایه و ریسک</h4><p className="mt-1 text-[9px] text-slate-500">سقف محصول: محافظه‌کار ۱ تا ۳x، تهاجمی ۳ تا ۵x</p><p className="mt-1 text-[9px] text-slate-500">{paperDailyRisk?.available ? `زیان امروز: ${displayAmount(paperDailyRisk.daily_loss_pct, 2)}٪` : "مبنای زیان روزانه با اجرای worker ثبت می‌شود."}</p></div>
                  {paperRiskSettings && <span className="text-[9px] text-emerald-300">ذخیره‌شده · فقط Paper</span>}
                  <Button type="button" variant="outline" onClick={() => void setPaperKillSwitch(!paperDailyRisk?.paper_kill_switch_active)} disabled={paperKillSwitchSaving} className={`h-8 border-white/10 px-2 text-[9px] ${paperDailyRisk?.paper_kill_switch_active ? "border-red-500/30 bg-red-500/10 text-red-300" : "text-slate-300"}`}>{paperDailyRisk?.paper_kill_switch_active ? "ورودها متوقف‌اند · ادامه" : "توقف ورودهای جدید"}</Button>
                  <Button type="button" variant="outline" onClick={() => void setPaperAutoEntry(!paperDailyRisk?.paper_auto_entry_enabled)} disabled={paperAutoEntrySaving || (!paperDailyRisk?.paper_auto_entry_enabled && (!connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperDailyRisk?.paper_kill_switch_active))} className={`h-8 border-white/10 px-2 text-[9px] ${paperDailyRisk?.paper_auto_entry_enabled ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300" : "text-slate-300"}`}>{paperDailyRisk?.paper_auto_entry_enabled ? "ورود خودکار فعال · توقف" : "فعال‌سازی ورود خودکار"}</Button>
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <label className="text-[9px] text-slate-400">پروفایل ریسک اجرایی
                    <select value={paperRiskDraft.risk_profile} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, risk_profile: e.target.value as PaperRiskDraft["risk_profile"], max_leverage: e.target.value === "aggressive" ? 5 : 3 }))} className="mt-1 h-9 w-full rounded-lg border border-white/10 bg-[#09131d] px-2 text-xs text-white"><option value="conservative">محافظه‌کار</option><option value="aggressive">تهاجمی</option></select>
                  </label>
                  <label className="text-[9px] text-slate-400">اهرم مجاز
                    <select value={paperRiskDraft.max_leverage} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_leverage: Number(e.target.value) }))} className="mt-1 h-9 w-full rounded-lg border border-white/10 bg-[#09131d] px-2 text-xs text-white">{(paperRiskDraft.risk_profile === "conservative" ? [1,2,3] : [3,4,5]).map((v) => <option key={v} value={v}>{v}x</option>)}</select>
                  </label>
                  <label className="text-[9px] text-slate-400">سرمایه اختصاصی (USDT)<Input value={paperRiskDraft.allocation_usdt} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, allocation_usdt: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">مارجین هر معامله (USDT)<Input value={paperRiskDraft.max_margin_per_trade_usdt} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_margin_per_trade_usdt: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">ریسک هر معامله (%)<Input value={paperRiskDraft.risk_per_trade_pct} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, risk_per_trade_pct: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">حد زیان روزانه (%)<Input value={paperRiskDraft.max_daily_loss_pct} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_daily_loss_pct: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">موقعیت هم‌زمان<Input type="number" min={1} max={10} value={paperRiskDraft.max_concurrent_positions} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_concurrent_positions: Number(e.target.value) }))} dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">سقف معاملات روزانه<Input type="number" min={1} max={20} value={paperRiskDraft.max_daily_trades} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_daily_trades: Number(e.target.value) }))} dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                </div>
                <label className="mt-3 flex items-start gap-2 rounded-lg border border-white/[0.07] bg-white/[0.02] p-2.5 text-[10px] leading-5 text-slate-300">
                  <input
                    type="checkbox"
                    checked={paperRiskDraft.move_stop_to_breakeven_after_tp1}
                    onChange={(event) => setPaperRiskDraft((value) => ({ ...value, move_stop_to_breakeven_after_tp1: event.target.checked }))}
                    className="mt-1 accent-[#d6ad60]"
                  />
                  <span>
                    پس از برداشت TP1، حد ضرر با درنظرگرفتن کارمزد رفت‌وبرگشت به نقطه سر‌به‌سر منتقل شود.
                    <span className="block text-[9px] text-slate-500">تغییر حد ضرر پس از بسته‌شدن کندل TP1 فعال می‌شود تا ترتیب درون‌کندلی حدس زده نشود.</span>
                  </span>
                </label>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2"><p className="text-[9px] text-slate-500">{paperRiskDraftDirty ? "پس از تغییر، تنظیمات را ذخیره کنید تا پیش‌نمایش فعال شود." : "ریسک هر معامله ۰٫۱ تا ۲٪ · زیان روزانه ۰٫۵ تا ۱۰٪ · حداکثر ۱۰ موقعیت"}</p><Button type="button" onClick={() => void savePaperRiskSettings()} disabled={paperRiskSaving} className="h-9 bg-[#c6a15b] text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]">{paperRiskSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null} ذخیره محدودیت‌ها</Button></div>
                {paperRiskPreview && <div className="mt-3 rounded-lg border border-sky-400/15 bg-sky-400/[0.04] p-2 text-[10px]"><p className="font-bold text-sky-200">پیش‌نمایش حجم · بدون ثبت معامله</p><div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4"><span className="text-slate-400">حجم اسمی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.notional_usdt, 3)} USDT</b></span><span className="text-slate-400">مارجین: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.margin_required_usdt, 3)} USDT</b></span><span className="text-slate-400">ریسک برآوردی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.estimated_stop_loss_usdt, 3)} USDT</b></span><span className="text-slate-400">مقدار دارایی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.quantity, 6)}</b></span></div></div>}
              </div>
            )}
            <div className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-200">فرض هزینه اجرای شبیه‌سازی</h4>
                  <p className="mt-1 text-[9px] text-slate-500">کارمزد هر سمت و لغزش خروج؛ فقط مقادیر برآوردی وارد کنید.</p>
                </div>
                {paperExecutionCosts && <span className="text-[9px] text-emerald-300">ذخیره‌شده · برآورد کاربر</span>}
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2">
                <label className="text-[9px] text-slate-400">کارمزد هر سمت (%)
                  <Input value={paperExecutionCostDraft.fee_pct} onChange={(e) => setPaperExecutionCostDraft((v) => ({ ...v, fee_pct: e.target.value }))} inputMode="decimal" dir="ltr" placeholder="مثلاً 0.1" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" />
                </label>
                <label className="text-[9px] text-slate-400">لغزش خروج (%)
                  <Input value={paperExecutionCostDraft.exit_slippage_pct} onChange={(e) => setPaperExecutionCostDraft((v) => ({ ...v, exit_slippage_pct: e.target.value }))} inputMode="decimal" dir="ltr" placeholder="مثلاً 0.05" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" />
                </label>
              </div>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <p className="max-w-2xl text-[9px] leading-5 text-amber-200/70">نرخ تمدید تعهدی فعلاً در مدل زمانی مستقل پشتیبانی نمی‌شود و صفر فرض می‌ماند؛ برای نمایش دقیق‌تر، نرخ کارمزد را از شرایط حساب خودتان وارد کنید. این تنظیمات اجرای خودکار را فعال نمی‌کند.</p>
                <Button type="button" onClick={() => void savePaperExecutionCosts()} disabled={paperExecutionCostSaving} className="h-9 bg-[#c6a15b] text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]">{paperExecutionCostSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null} ذخیره فرض هزینه‌ها</Button>
              </div>
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-2 flex items-center justify-between"><h4 id="bot-paper-positions" className="text-[11px] font-bold text-slate-200">موقعیت‌های آزمایشی</h4><span className="text-[9px] text-slate-500">{paperPositions.length} مورد</span></div>
              {paperPositionsLoading ? <Loader2 className="h-4 w-4 animate-spin text-[#d6ad60]" /> : paperPositions.length === 0 ? <p className="text-[10px] text-slate-500">هنوز موقعیت آزمایشی ثبت نشده است.</p> : <div className="space-y-2">{paperPositions.map((item) => <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-2 last:border-0"><span className="font-mono text-xs text-white" dir="ltr">{item.symbol} · {item.side}</span><span className="text-[10px] text-slate-400">{item.status === "open" ? "باز" : "بسته"}</span><span className="font-mono text-[10px] text-white" dir="ltr">{displayAmount(item.net_equity_pnl, 3)} USDT</span>{item.status === "open" && <Button type="button" variant="destructive" onClick={() => void closePaperPosition(item)} disabled={paperCloseLoading !== null} className="h-7 px-2 text-[9px]">{paperCloseLoading === item.id ? <Loader2 className="h-3 w-3 animate-spin" /> : null} بستن آزمایشی</Button>}</div>)}</div>}
            </div>
            <div className="overflow-hidden rounded-xl border border-[#d6ad60]/20 bg-gradient-to-br from-[#101d29] via-[#0b1620] to-[#0a121b] p-3 sm:p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="h-2 w-2 rounded-full bg-[#d6ad60]" />
                    <h4 className="text-xs font-bold text-white">شفافیت مالی و دفتر هزینه‌ها</h4>
                  </div>
                  <p className="mt-1 text-[10px] leading-5 text-slate-400">شواهد ثبت‌شده و هزینه‌های دارای مرجع؛ مستقل از دفتر معاملات و بدون کسر خودکار از PnL</p>
                </div>
                <Button type="button" variant="ghost" onClick={() => void loadPaperCostEvents()} disabled={paperCostEventsLoading} className="h-7 px-2 text-[9px] text-slate-300">
                  {paperCostEventsLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />} بروزرسانی
                </Button>
              </div>
              <div className="mt-3 grid grid-cols-3 gap-2">
                <div className="rounded-lg border border-white/[0.06] bg-black/15 p-2">
                  <p className="text-[9px] text-slate-500">کل رویدادهای دریافتی</p>
                  <p className="mt-1 font-mono text-lg font-bold text-white" dir="ltr">{paperCostSummary?.returned_count ?? paperCostEvents.length}</p>
                </div>
                <div className="rounded-lg border border-white/[0.06] bg-black/15 p-2">
                  <p className="text-[9px] text-slate-500">Snapshot شواهد</p>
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
                    ? "هزینه‌های دارای مرجع ثبت شده‌اند؛ تطبیق با گردش واقعی صرافی پیش از ورود به PnL الزامی است."
                    : "هنوز هزینه‌ای با مرجع مستقل ثبت نشده؛ نرخ تمدید و سهم استخر به‌صورت تخمینی از سود کسر نمی‌شوند."}
                </p>
              </div>
              <div className="mt-3 space-y-1.5">
                {paperCostEventsLoading && paperCostEvents.length === 0
                  ? <div className="flex items-center gap-2 py-3 text-[10px] text-slate-400"><Loader2 className="h-3.5 w-3.5 animate-spin" /> دریافت دفتر مالی...</div>
                  : paperCostEvents.length === 0
                    ? <p className="rounded-lg border border-dashed border-white/10 p-3 text-[10px] text-slate-500">دفتر آماده ثبت است؛ هنوز snapshot هزینه یا رویداد مالی برای این نشست دریافت نشده است.</p>
                    : paperCostEvents.map((event) => (
                      <div key={event.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/[0.05] bg-white/[0.02] px-2.5 py-2">
                        <div className="min-w-0 flex-1">
                          <p className="text-[10px] font-semibold text-slate-200">
                            {event.event_kind === "evidence_snapshot" ? "Snapshot شواهد" : "هزینه دارای مرجع"}
                            <span className="mr-2 text-slate-400">{event.cost_type.replace(/_/g, " ")}</span>
                          </p>
                          <p className="mt-0.5 break-all text-[9px] text-slate-500">
                            {event.amount && event.currency ? <span className="font-mono text-amber-100" dir="ltr">{displayAmount(event.amount, 8)} {event.currency} · </span> : null}
                            منبع: {event.source}
                            {event.verification_reference ? ` · مرجع: ${event.verification_reference}` : ""}
                            {event.position_id ? ` · موقعیت #${event.position_id}` : ""}
                          </p>
                        </div>
                        <time className="font-mono text-[9px] text-slate-500" dir="ltr">{event.observed_at ? new Date(event.observed_at).toLocaleString("fa-IR") : "—"}</time>
                      </div>
                    ))}
              </div>
              <p className="mt-2 text-[9px] text-slate-600">این دفتر فقط خواندنی است. ثبت رویداد به‌تنهایی به معنی برداشت وجه یا تأیید نهایی صرافی نیست.</p>
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-2 flex items-center justify-between gap-2">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-200">دفتر رویدادهای ربات</h4>
                  <p className="mt-1 text-[9px] text-slate-500">ثبت زمان‌دار تصمیم‌ها و پردازش‌های شبیه‌سازی؛ به‌روزرسانی خودکار هر ۱۵ ثانیه</p>
                </div>
                <Button type="button" variant="ghost" onClick={() => void loadPaperEvents()} disabled={paperEventsLoading} className="h-7 px-2 text-[9px] text-slate-300">
                  {paperEventsLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : "بروزرسانی"}
                </Button>
              </div>
              {paperEvents.length === 0
                ? <p className="rounded-lg border border-dashed border-white/10 p-3 text-[10px] text-slate-500">هنوز رویدادی برای این نشست ثبت نشده است.</p>
                : <div className="max-h-64 space-y-1.5 overflow-y-auto">
                    {paperEvents.map((event) => {
                      const payload = event.payload || {};
                      const symbol = typeof payload.symbol === "string" ? payload.symbol : "";
                      const timeframe = typeof payload.timeframe === "string" ? payload.timeframe : "";
                      const fills = typeof payload.fill_count === "number" ? payload.fill_count : null;
                      const scanned = typeof payload.candidate_count === "number" ? payload.candidate_count : null;
                      const screenable = typeof payload.screenable_count === "number" ? payload.screenable_count : null;
                      const errorCode = typeof payload.error_code === "string" ? payload.error_code : "";
                      const activeState = typeof payload.active === "boolean" ? payload.active : null;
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
                      const title = event.event_type === "candle_update" ? "به‌روزرسانی کندل"
                        : event.event_type === "paper_entry" ? "ورود آزمایشی"
                        : event.event_type === "paper_manual_close" ? "بستن دستی آزمایشی"
                        : event.event_type === "opportunity_scan" ? "اسکن فرصت‌های بازار"
                        : event.event_type === "paper_entry_rejected" ? "ورود مسدودشده"
                        : event.event_type === "worker_error" ? "خطای پردازش پس‌زمینه"
                        : event.event_type === "worker_blocked" ? "توقف ایمن پردازش"
                        : event.event_type === "risk_settings_updated" ? "تغییر تنظیمات ریسک"
                        : event.event_type === "paper_auto_entry_toggled" ? "تغییر ورود خودکار آزمایشی"
                        : event.event_type === "paper_kill_switch_toggled" ? "تغییر کلید توقف اضطراری"
                        : event.event_type === "paper_session_started" ? "شروع نشست آزمایشی"
                        : event.event_type === "paper_session_stopped" ? "توقف نشست آزمایشی"
                        : event.event_type.replace(/_/g, " ");
                      return (
                        <div key={event.id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-lg border border-white/[0.05] bg-white/[0.02] px-2.5 py-2">
                          <div className="min-w-0 flex-1">
                            <p className="text-[10px] font-semibold text-slate-200">{title}{symbol ? <span className="mr-2 font-mono text-slate-400" dir="ltr">{symbol}</span> : null}</p>
                            <p className="mt-0.5 text-[9px] text-slate-500">{timeframe}{fills !== null ? ` · ${fills} اجرای شبیه‌سازی` : ""}{scanned !== null ? ` · ${scanned} کاندیدا، ${screenable ?? 0} قابل بررسی` : ""}{errorCode ? ` · ${errorCode}` : ""}{activeState !== null ? ` · ${activeState ? "فعال" : "غیرفعال"}` : ""}{maxPositions !== null ? ` · سقف موقعیت: ${maxPositions}` : ""}{riskProfile ? ` · ${riskProfile === "conservative" ? "محافظه‌کار" : "تهاجمی"}` : ""}{allocation ? ` · تخصیص: ${allocation} USDT` : ""}{leverageCap !== null ? ` · اهرم: ${leverageCap}x` : ""}{breakevenPreference !== null ? ` · سر‌به‌سر پس از TP1: ${breakevenPreference ? "روشن" : "خاموش"}` : ""}{riskPerTrade ? ` · ریسک معامله: ${riskPerTrade}%` : ""}{stopLoss ? ` · حد ضرر: ${stopLoss}` : ""}{breakevenActivated ? " · انتقال حد ضرر به سر‌به‌سر فعال شد" : ""}{blockedReasons.length ? ` · ${blockedReasons.join("، ")}` : ""}{event.position_id ? ` · موقعیت #${event.position_id}` : ""}</p>
                          </div>
                          <time className="font-mono text-[9px] text-slate-500" dir="ltr">{event.created_at ? new Date(event.created_at).toLocaleString("fa-IR") : "—"}</time>
                        </div>
                      );
                    })}
                  </div>}
            </div>
            <div className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 id="bot-opportunities" className="text-[11px] font-bold text-slate-200">فرصت‌های تحلیلی بازار تعهدی</h4>
                  <p className="mt-1 text-[10px] text-slate-500">بررسی ۶ نماد USDT در تایم‌فریم‌های ۱۵ دقیقه و ۱ ساعت؛ ورود فقط با تأیید شما و صرفاً در شبیه‌سازی</p>
                </div>
                <Button type="button" onClick={() => void loadPaperOpportunities()} disabled={paperOpportunityLoading || paperSession.status !== "active"} variant="outline" className="h-8 border-white/10 text-[11px] text-white">
                  {paperOpportunityLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                  بررسی فرصت‌ها
                </Button>
              </div>
              {paperOpportunities ? (
                <>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-center sm:grid-cols-4">
                    <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-[10px] text-slate-500">تایم‌فریم بررسی‌شده</p><p className="mt-1 font-mono text-sm text-white">{paperOpportunities.analysis_attempt_count}</p></div>
                    <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-[10px] text-slate-500">سیگنال تولیدشده</p><p className="mt-1 font-mono text-sm text-white">{paperOpportunities.candidate_count}</p></div>
                    <div className="rounded-lg border border-emerald-500/10 p-2"><p className="text-[10px] text-slate-500">قابل بررسی</p><p className="mt-1 font-mono text-sm text-emerald-300">{paperOpportunities.screenable_count}</p></div>
                    <div className="rounded-lg border border-amber-500/10 p-2"><p className="text-[10px] text-slate-500">نیازمند اصلاح داده</p><p className="mt-1 font-mono text-sm text-amber-200">{paperOpportunities.blocked_count}</p></div>
                  </div>
                  <p className="mt-2 text-[11px] leading-5 text-slate-400">
                    تنظیمات واقعی اسکن: <b className="font-mono text-white" dir="ltr">{paperOpportunities.analysis_configuration.requested_source} · {paperOpportunities.analysis_configuration.market_type} · {paperOpportunities.analysis_configuration.risk_profile} · {paperOpportunities.analysis_configuration.strategy}</b>
                  </p>
                  <p className="mt-1 text-[11px] leading-5 text-slate-400">
                    مرجع آماری: <b className="text-white">{paperOpportunities.historical_benchmark_source === "production_server" ? "گزارش تجمیعی سرور تریدمون" : paperOpportunities.historical_benchmark_source === "local_fallback" ? "سرور در دسترس نبود؛ داده محلی" : "داده محلی"}</b>
                    {" · "}نمونه: <b className="font-mono text-white" dir="ltr">{paperOpportunities.historical_sample_size} / {paperOpportunities.historical_requested_sample_size}</b>
                    {" · "}این آمار فقط برای رتبه‌بندی است و شرط اجباری تولید فرصت یا تضمین سود نیست.
                    {paperOpportunities.cached ? " · نتیجه بازیابی‌شده از اسکن اخیر" : ""}
                  </p>
                  {paperOpportunities.ranked_candidates.length ? (
                    <div className="mt-3 space-y-2">
                      {paperOpportunities.ranked_candidates.map((item) => (
                        <div key={`${item.ticker}-${item.timeframe}`} className="rounded-lg border border-emerald-500/10 bg-emerald-500/[0.03] p-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-mono text-xs font-bold text-white" dir="ltr">{item.market_symbol || item.ticker}</span>
                            <span className="text-[10px] text-slate-400">{item.timeframe} · {item.direction === "long" ? "خرید" : "فروش"}</span>
                            <span className="text-[10px] text-emerald-300">امتیاز رتبه‌بندی {item.screening_score ?? "—"}</span>
                          </div>
                          <div className="mt-2 flex flex-wrap justify-end gap-2">
                            <Button type="button" variant="outline" onClick={() => void previewPaperOpportunity(item)} disabled={!paperRiskSettings || paperRiskDraftDirty || paperRiskPreviewLoading !== null} className="h-7 border-white/10 px-2 text-[10px] text-slate-200">{paperRiskPreviewLoading === `${item.market_symbol}-${item.timeframe}` ? <Loader2 className="h-3 w-3 animate-spin" /> : null} محاسبه حجم با مدیریت ریسک</Button>
                            <Button type="button" onClick={() => void openPaperOpportunity(item)} disabled={!connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperEntryLoading !== null} className="h-7 bg-[#c6a15b] px-2 text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]">{paperEntryLoading === `${item.market_symbol}-${item.timeframe}` ? <Loader2 className="h-3 w-3 animate-spin" /> : null} ثبت موقعیت آزمایشی</Button>
                          </div>
                          {paperRiskPreview?.key === `${item.market_symbol}-${item.timeframe}` && <p className="mt-1 text-right text-[10px] text-sky-200">پیش‌نمایش حجم در بخش مدیریت سرمایه نمایش داده شده است.</p>}
                          <div className="mt-2 grid grid-cols-2 gap-2 text-[10px] sm:grid-cols-4">
                            <span className="text-slate-400">اطمینان: <b className="text-white">{item.confidence}٪</b></span>
                            <span className="text-slate-400">RR خالص: <b className="text-white">{displayAmount(String(item.rr_net), 2)}</b></span>
                            <span className="text-slate-400">ورود تحلیلی: <b className="font-mono text-white" dir="ltr">{displayAmount(String(item.price), 3)}</b></span>
                            <span className="text-slate-400">{item.historical_evidence.match_level === "unavailable" ? "شواهد تاریخی هم‌گروه: در دسترس نیست" : <>نتایج قطعی: <b className="text-white">{item.historical_evidence.decided} از {item.historical_evidence.signals}</b> · داده خالص معتبر: <b className="text-white">{item.historical_evidence.realized_net_r_sample}</b> · {item.historical_evidence.sample_sufficient ? "نمونه کافی" : "نمونه محدود"}</>}</span>
                          </div>
                          <p className="mt-1 text-[10px] text-slate-500">
                            سطح تطبیق سابقه: {historicalMatchLabel(item.historical_evidence.match_level)} · برد از کل سیگنال‌ها: {item.historical_evidence.signal_success_rate_pct === null ? "—" : `${displayAmount(String(item.historical_evidence.signal_success_rate_pct), 1)}٪`} · برد در نتایج قطعی: {item.historical_evidence.win_rate_pct === null ? "—" : `${displayAmount(String(item.historical_evidence.win_rate_pct), 1)}٪`} · {item.regime === "range" ? "بازار رنج" : item.regime === "trend" ? "بازار روندی" : item.regime}
                            {" · "}{item.strategy === "swing" ? "سوئینگ" : item.strategy}
                            {" · "}{item.risk_profile === "conservative" ? "ریسک محافظه‌کار" : "ریسک تهاجمی"}
                            {" · "}R:R برنامه‌ریزی‌شده: {item.historical_evidence.avg_planned_rr_net === null ? "—" : displayAmount(String(item.historical_evidence.avg_planned_rr_net), 2)}
                            {" · "}امید R پس از کارمزد رفت‌وبرگشت: {item.historical_evidence.net_expectancy_r === null ? "—" : `${displayAmount(String(item.historical_evidence.net_expectancy_r), 2)}R`}
                            {" · "}PF: {item.historical_evidence.profit_factor === null ? "—" : displayAmount(String(item.historical_evidence.profit_factor), 2)}
                            {" · "}افت سرمایه تاریخی: {item.historical_evidence.max_drawdown_r === null ? "—" : `${displayAmount(String(item.historical_evidence.max_drawdown_r), 2)}R`}
                          </p>
                        </div>
                      ))}
                    </div>
                  ) : <p className="mt-3 text-[11px] text-slate-500">{paperOpportunities.candidate_count === 0 ? "در این اسکن هیچ سیگنال قابل‌قبولی از تحلیل‌گر دریافت نشد؛ علت هر بررسی در گزارش زیر آمده است." : "سیگنال‌های تولیدشده اطلاعات پایه‌ی لازم برای ارزیابی نهایی را نداشتند؛ سابقه تاریخی به‌تنهایی مانع نیست."}</p>}
                  {paperOpportunities.blocked_candidates.length > 0 && (
                    <div className="mt-3 rounded-lg border border-amber-500/10 bg-amber-500/[0.025] p-2">
                      <p className="mb-2 text-[10px] font-bold text-amber-100/80">دلایل نیاز به تکمیل اطلاعات فرصت</p>
                      <div className="max-h-44 space-y-2 overflow-y-auto">
                        {paperOpportunities.blocked_candidates.map((item) => (
                          <div key={`${item.market_symbol}-${item.timeframe}`} className="border-b border-white/[0.05] pb-2 last:border-0 last:pb-0">
                            <p className="font-mono text-[10px] text-slate-300" dir="ltr">{item.market_symbol || item.ticker} · {item.timeframe}</p>
                            <p className="mt-1 text-[10px] leading-5 text-amber-100/70">{(item.screening_reasons || []).map(screeningReasonLabel).join("، ") || "از فیلتر نهایی عبور نکرد"}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                  {paperOpportunities.analysis_diagnostics.length > 0 && (
                    <div className="mt-3 rounded-lg border border-white/[0.07] bg-black/10 p-2">
                      <div className="mb-2 flex items-center justify-between gap-2">
                        <p className="text-[10px] font-bold text-slate-300">گزارش تشخیصی تحلیل</p>
                        <span className="text-[10px] text-slate-500">{paperOpportunities.analysis_diagnostics.length} مورد از {paperOpportunities.analysis_attempt_count} بررسی</span>
                      </div>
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
                    </div>
                  )}
                  <p className="mt-2 text-[10px] leading-5 text-amber-200/70">رتبه فقط شاخص غربال‌گری است، نه احتمال سود یا تضمین بازدهی. با انتخاب «ثبت موقعیت آزمایشی»، تحلیل، محدودیت حساب، عمق بازار و ریسک دوباره بررسی می‌شود؛ هیچ سفارش واقعی ارسال نمی‌شود.</p>
                  {paperOpportunities.analysis_errors.length > 0 && <p className="mt-1 text-[10px] text-slate-500">خطای کلی تحلیل: {paperOpportunities.analysis_errors.map((item) => item.symbol).join("، ")}</p>}
                </>
              ) : <p className="mt-3 text-[11px] text-slate-500">برای مشاهده فرصت‌های غربال‌شده، دکمه بررسی فرصت‌ها را بزنید.</p>}
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-3 flex items-center justify-between gap-2">
                <h4 id="bot-report" className="text-[11px] font-bold text-slate-200">گزارش عملکرد شبیه‌سازی</h4>
                {paperReportLoading && <Loader2 className="h-3.5 w-3.5 animate-spin text-[#d6ad60]" />}
              </div>
              {paperReport ? (
                <>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {[
                      { label: "معاملات بسته‌شده", value: String(paperReport.closed_trades) },
                      { label: "نرخ برد", value: paperReport.win_rate_pct === null ? "—" : `${displayAmount(paperReport.win_rate_pct, 2)}٪` },
                      { label: "Profit Factor", value: paperReport.profit_factor === null ? "—" : displayAmount(paperReport.profit_factor, 4) },
                      { label: "حداکثر افت سرمایه", value: `${displayAmount(paperReport.max_drawdown_usdt, 3)} USDT` },
                    ].map((item) => <div key={item.label} className="rounded-lg border border-white/[0.06] p-2"><p className="text-[9px] text-slate-500">{item.label}</p><p className="mt-1 font-mono text-xs font-bold text-white" dir="ltr">{item.value}</p></div>)}
                  </div>
                  <div className="mt-2 grid grid-cols-2 gap-2 text-[10px]">
                    <p className="text-slate-400">امید ریاضی هر معامله: <b className="font-mono text-white" dir="ltr">{paperReport.expectancy_per_closed_trade === null ? "—" : `${displayAmount(paperReport.expectancy_per_closed_trade, 4)} USDT`}</b></p>
                    <p className="text-slate-400">کارمزد ثبت‌شده: <b className="font-mono text-white" dir="ltr">{displayAmount(paperReport.simulated_fill_fees, 4)} USDT</b></p>
                  </div>
                  <p className="mt-2 text-[9px] leading-5 text-amber-200/70">افت سرمایه فعلاً از معاملات بسته‌شده بازسازی می‌شود و هنوز نمودار افت لحظه‌ای درون معامله نیست؛ نتایج صرفاً شبیه‌سازی‌اند.</p>
                </>
              ) : <p className="text-[10px] text-slate-500">گزارش پس از ثبت معاملات آزمایشی محاسبه می‌شود.</p>}
            </div>
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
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
            disabled={!connection?.connected || marketLoading}
            variant="outline"
            className="h-9 shrink-0 border-white/10 text-xs text-white hover:bg-white/5"
          >
            {marketLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            بررسی بازارها
          </Button>
        </div>

        {!connection?.connected ? (
          <p className="mt-3 rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-500">
            برای بررسی محدودیت حساب، ابتدا نوبیتکس را متصل کنید.
          </p>
        ) : marginMarkets.length === 0 ? (
          <p className="mt-3 rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-500">
            {marketLoading ? "در حال دریافت وضعیت بازارها و محدودیت حساب..." : "برای دریافت وضعیت نمادهای منتخب، دکمه بررسی بازارها را بزنید."}
          </p>
        ) : (
          <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {marginMarkets.map((market) => {
              const sides = market.user_tradeable_sides || [];
              const status = !market.market_supported
                ? "در فهرست بازارهای تعهدی نیست"
                : !market.public_market_gate_passed
                ? "بازار یا ظرفیت استخر در دسترس نیست"
                : market.delegation_status === "read_failed"
                ? "محدودیت حساب دریافت نشد"
                : market.user_delegation_verified && market.user_tradeable
                ? "در این حساب قابل‌دسترسی"
                : market.user_delegation_verified
                ? "ظرفیت این حساب کافی نیست"
                : "محدودیت حساب تأیید نشده";
              return (
                <div key={market.symbol} className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-white" dir="ltr">{market.symbol}</span>
                    <span className={`rounded-full px-2 py-1 text-[9px] font-bold ${market.user_tradeable ? "bg-emerald-500/10 text-emerald-300" : "bg-white/[0.05] text-slate-400"}`}>
                      {market.user_tradeable ? "دسترسی حساب تأیید شد" : "غیرفعال"}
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
                    {market.pool_status === "exhausted"
                      ? "ظرفیت استخر تمام شده؛ هزینه تمدید ممکن است اعمال شود."
                      : market.pool_status === "active"
                      ? "ظرفیت استخر باقی است؛ تمدید ممکن است رایگان باشد."
                      : "وضعیت ظرفیت استخر برای محاسبه هزینه قطعی نیست."}
                  </p>
                  <p className="mt-2 text-[9px] text-slate-600">مجوز اجرای ربات: غیرفعال</p>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-amber-400/15 bg-amber-400/[0.04] p-3 text-[10px] leading-6 text-amber-100/80">
        <p className="font-bold text-amber-200">محدودیت‌های این مرحله</p>
        <ul className="mt-1 list-inside list-disc space-y-0.5">
          <li>این صفحه فقط وضعیت اتصال و موجودی را نمایش می‌دهد.</li>
          <li>هیچ سفارش معاملاتی، انتقال داخلی یا برداشت وجه از این صفحه انجام نمی‌شود.</li>
          <li>برای امنیت حساب، مجوزهای TRADE و WITHDRAW را روی کلید API فعال نکنید.</li>
        </ul>
      </div>
    </section>
  );
}

function BotIcon() {
  return <Wallet className="h-5 w-5" />;
};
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
    nobitex_ed25519_private_key_must_be_32_bytes: "طول کلید خصوصی با قالب Ed25519 سازگار نیست.",
    nobitex_request_timeout: "پاسخ نوبیتکس در زمان مقرر دریافت نشد.",
    nobitex_network_error: "ارتباط با نوبیتکس برقرار نشد.",
    nobitex_invalid_json_response: "پاسخ دریافتی از نوبیتکس معتبر نیست.",
    invalid_permissions: "مجوز انتخاب‌شده معتبر نیست.",
    read_permission_required: "کلید API باید مجوز فقط‌خواندنی READ داشته باشد.",
    unsupported_permission_requested: "در این مرحله فقط مجوز READ پشتیبانی می‌شود.",
    credential_encryption_not_configured: "رمزنگاری امن در سرور هنوز پیکربندی نشده است.",
    credential_encryption_unavailable: "سرویس رمزنگاری موقتاً در دسترس نیست.",
    nobitex_key_verification_failed: "اعتبارسنجی کلید نوبیتکس ناموفق بود.",
    nobitex_request_rejected: "نوبیتکس درخواست را نپذیرفت؛ کلید و دسترسی آن را بررسی کنید.",
    paper_candidate_not_available: "تحلیل تازه برای این نماد و تایم‌فریم سیگنال معتبر ارائه نکرد.",
    paper_market_not_publicly_available: "بازار تعهدی یا ظرفیت استخر این نماد در حال حاضر در دسترس نیست.",
    paper_orderbook_snapshot_stale: "عمق بازار به‌اندازه کافی تازه نیست؛ دوباره تلاش کنید.",
    insufficient_orderbook_depth: "عمق سفارش‌های موجود برای حجم محاسبه‌شده کافی نیست.",
    paper_execution_cost_profile_required: "ابتدا فرض کارمزد و لغزش را در بخش هزینه شبیه‌سازی ذخیره کنید.",
    paper_risk_settings_required: "ابتدا محدودیت‌های مدیریت ریسک را ذخیره کنید.",
    paper_entry_kill_switch_active: "کلید توقف ورودهای آزمایشی فعال است.",
    paper_position_already_open: "برای این نماد یک موقعیت آزمایشی باز دارید؛ ابتدا همان موقعیت را ببندید.",
    paper_position_not_open: "این موقعیت قبلاً بسته شده یا دیگر باز نیست.",
    paper_close_orderbook_depth_unavailable: "برای بستن موقعیت، عمق سفارش کافی در دسترس نیست.",

  };
  if (code.startsWith("paper_entry_blocked:")) {
    return "ورود آزمایشی به‌دلیل عبور نکردن از کنترل‌های ریسک مسدود شد: " + code.slice("paper_entry_blocked:".length);
  }
  if (code.startsWith("تعداد درخواست زیاد است")) {
    return `${code}؛ برای اسکن بعدی تا پایان زمان اعلام‌شده صبر کنید.`;
  }
  return messages[code] || "عملیات انجام نشد. اطلاعات اتصال و دسترسی API را بررسی کنید.";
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
    historical_profit_factor_unavailable: "Profit Factor تاریخی موجود نیست",
    historical_profit_factor_below_threshold: "Profit Factor تاریخی کمتر از ۱ است",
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
          <p className="text-[9px] text-slate-500 sm:text-[10px]">موجودی آزاد</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-white sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_active_balance ?? wallet.active_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
        <div className="min-w-0 border-x border-white/[0.07] px-1">
          <p className="text-[9px] text-slate-500 sm:text-[10px]">مسدود</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-slate-300 sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_blocked_balance ?? wallet.blocked_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
        <div className="min-w-0">
          <p className="text-[9px] text-slate-500 sm:text-[10px]">کل موجودی</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-[#e2c17e] sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_total_balance ?? wallet.total_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
      </div>
      <div className="mt-3 flex items-center justify-between border-t border-white/[0.07] pt-2">
        <span className="text-[10px] text-slate-500">ارزش تقریبی به تومان</span>
        <span className="text-xs font-black text-[#e2c17e]" dir="ltr">{displayAmount(wallet.value_toman, 0)} تومان</span>
      </div>
    </div>
  );
}

export function TradingBotPanel() {
  const [connection, setConnection] = useState<Connection | null>(null);
  const [wallets, setWallets] = useState<WalletRow[]>([]);
  const [walletTotals, setWalletTotals] = useState<WalletTotals | null>(null);
  const [accountValueChange, setAccountValueChange] = useState<AccountValueChange | null>(null);
  const [marginMarkets, setMarginMarkets] = useState<MarginMarketRow[]>([]);
  const [positions, setPositions] = useState<MarginPositionRow[]>([]);
  const [positionsLoading, setPositionsLoading] = useState(false);
  const [paperSession, setPaperSession] = useState<PaperSession | null>(null);
  const [paperPositions, setPaperPositions] = useState<PaperPositionRow[]>([]);
  const [paperEvents, setPaperEvents] = useState<PaperEventRow[]>([]);
  const [paperCostEvents, setPaperCostEvents] = useState<PaperCostLedgerEvent[]>([]);
  const [paperCostSummary, setPaperCostSummary] = useState<PaperCostLedgerSummary | null>(null);
  const [paperCostEventsLoading, setPaperCostEventsLoading] = useState(false);
  const [paperEventsLoading, setPaperEventsLoading] = useState(false);
  const [paperReport, setPaperReport] = useState<PaperReport | null>(null);
  const [paperOpportunities, setPaperOpportunities] = useState<PaperOpportunityResult | null>(null);
  const [paperOpportunityLoading, setPaperOpportunityLoading] = useState(false);
  const paperOpportunityRequest = useRef(false);
  const [paperReportLoading, setPaperReportLoading] = useState(false);
  const [paperEquity, setPaperEquity] = useState("100");
  const [paperLoading, setPaperLoading] = useState(false);
  const [paperPositionsLoading, setPaperPositionsLoading] = useState(false);
  const [paperExecutionCosts, setPaperExecutionCosts] = useState<PaperExecutionCosts | null>(null);
  const [paperExecutionCostDraft, setPaperExecutionCostDraft] = useState<PaperExecutionCostDraft>({ fee_pct: "", exit_slippage_pct: "" });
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
  const [paperRiskSettingsPersisted, setPaperRiskSettingsPersisted] = useState(false);
  const [paperRiskDraft, setPaperRiskDraft] = useState<PaperRiskDraft>({
    risk_profile: "aggressive", allocation_usdt: "100", max_margin_per_trade_usdt: "25",
    risk_per_trade_pct: "1", max_daily_loss_pct: "3", max_concurrent_positions: 2,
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
      setAccountValueChange(payload.account_value_change_today && typeof payload.account_value_change_today === "object" ? payload.account_value_change_today as AccountValueChange : null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موجودی کیف‌پول‌ها انجام نشد.");
    } finally {
      setWalletLoading(false);
    }
  }, [token, authHeaders]);

  const loadTransferHistory = useCallback(async () => {
    if (!token || !connection?.connected || !connection.permissions?.includes("WALLET_TRANSFER")) {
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
  }, [token, authHeaders, connection?.connected, connection?.permissions?.join(",")]);

  const loadPositions = useCallback(async () => {
    if (!token) return;
    setPositionsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/account/positions`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPositions(Array.isArray(payload.positions) ? payload.positions : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موقعیت‌های باز انجام نشد.");
    } finally { setPositionsLoading(false); }
  }, [token, authHeaders]);



  const loadPaperSession = useCallback(async () => {
    if (!token) return;
    setPaperLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/session`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperSession(payload.session && typeof payload.session === "object" ? payload.session as PaperSession : null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت حساب آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  }, [token, authHeaders]);

  const loadPaperRiskSettings = useCallback(async () => {
    if (!token || !paperSession || paperSession.status !== "active") return;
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
  }, [token, authHeaders, paperSession?.id, paperSession?.status]);

  const loadPaperDailyRisk = useCallback(async () => {
    if (!token || !paperSession) return;
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/risk-status?session_id=${paperSession.id}`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperDailyRisk(payload.daily_risk as PaperDailyRiskStatus);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت ریسک روزانه انجام نشد.");
    }
  }, [token, authHeaders, paperSession?.id]);

  const setPaperAutoEntry = async (active: boolean) => {
    if (!token || !paperSession || paperSession.status !== "active" || paperAutoEntrySaving) return;
    if (active && (!connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperDailyRisk?.paper_kill_switch_active)) {
      setError("برای فعال‌سازی ورود خودکار، اتصال READ، تنظیمات ریسک و فرض هزینه ذخیره‌شده لازم است و کلید توقف باید خاموش باشد.");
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
        ? "ورود خودکار Paper فعال شد؛ اجرای آن به فعال بودن هر دو worker ورود خودکار و مدیریت موقعیت نیاز دارد؛ هیچ سفارش واقعی ثبت نمی‌شود."
        : "ورود خودکار Paper غیرفعال شد؛ مدیریت موقعیت‌های باز ادامه دارد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "تغییر وضعیت ورود خودکار انجام نشد.");
    } finally {
      setPaperAutoEntrySaving(false);
    }
  };

  const setPaperKillSwitch = async (active: boolean) => {
    if (!token || !paperSession || paperSession.status !== "active" || paperKillSwitchSaving) return;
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
    if (!token || !paperSession || paperSession.status !== "active") return;
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/execution-costs`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const costs = payload.execution_costs as PaperExecutionCosts | null;
      setPaperExecutionCosts(costs);
      setPaperExecutionCostDraft(costs ? {
        fee_pct: (Number(costs.fee_rate) * 100).toString(),
        exit_slippage_pct: (Number(costs.exit_slippage_rate) * 100).toString(),
      } : { fee_pct: "", exit_slippage_pct: "" });
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت فرض هزینه اجرا انجام نشد.");
    }
  }, [token, authHeaders, paperSession?.id, paperSession?.status]);

  const savePaperExecutionCosts = async () => {
    if (!token || !paperSession || paperSession.status !== "active" || paperExecutionCostSaving) return;
    const feePct = normalizeRatePercent(paperExecutionCostDraft.fee_pct, 10);
    const exitPct = normalizeRatePercent(paperExecutionCostDraft.exit_slippage_pct, 5);
    if (feePct === null || exitPct === null) {
      setError("نرخ کارمزد باید بین صفر تا ۱۰٪ و لغزش خروج بین صفر تا ۵٪ باشد.");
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
      setNotice("فرض هزینه‌های شبیه‌سازی ذخیره شد؛ این مقادیر نرخ برآوردی شما هستند، نه نرخ تأییدشده صرافی.");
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
        body: JSON.stringify(paperRiskDraft), cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperRiskSettings(payload.risk_settings as PaperRiskSettings);
      setPaperRiskSettingsPersisted(true);
      setNotice("محدودیت‌های مدیریت ریسک حساب آزمایشی ذخیره شد؛ اجرای خودکار همچنان غیرفعال است.");
      setPaperRiskPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "ذخیره تنظیمات ریسک انجام نشد.");
    } finally { setPaperRiskSaving(false); }
  };

  const closePaperPosition = async (item: PaperPositionRow) => {
    if (!token || !paperSession || paperSession.status !== "active" || item.status !== "open" || paperCloseLoading !== null) return;
    if (paperCloseRequests.current.has(item.id)) return;
    const confirmed = window.confirm(
      `بستن موقعیت آزمایشی ${item.symbol}؟\n\nاین عملیات فقط در دفتر شبیه‌سازی ثبت می‌شود و هیچ سفارش واقعی به نوبیتکس ارسال نمی‌کند. اگر عمق بازار کافی نباشد، فقط بخش قابل اجرا بسته می‌شود.`
    );
    if (!confirmed) return;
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

  const openPaperOpportunity = async (item: PaperOpportunity) => {
    if (!token || !paperSession || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperEntryLoading) return;
    if (!connection?.connected) {
      setError("برای کنترل محدودیت حساب، ابتدا اتصال READ نوبیتکس را برقرار کنید.");
      return;
    }
    const key = `${item.market_symbol}-${item.timeframe}`;
    if (paperEntryRequests.current.has(key)) return;
    const confirmed = window.confirm(
      `ثبت موقعیت آزمایشی ${item.market_symbol} در تایم‌فریم ${item.timeframe} با اهرم ${paperRiskSettings.max_leverage}x؟\n\nاین عملیات فقط در حساب شبیه‌سازی انجام می‌شود و هیچ سفارش یا انتقال وجه واقعی به نوبیتکس ارسال نمی‌کند.`
    );
    if (!confirmed) return;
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
      setNotice(payload.duplicate
        ? "این درخواست قبلاً ثبت شده است؛ موقعیت تکراری ساخته نشد."
        : "موقعیت آزمایشی پس از بررسی مجدد تحلیل، ریسک و عمق بازار ثبت شد؛ هیچ سفارش واقعی ارسال نشد.");
      await Promise.all([loadPaperSession(), loadPaperPositions(), loadPaperEvents(), loadPaperReport(), loadPaperDailyRisk()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "ثبت موقعیت آزمایشی انجام نشد.");
    } finally {
      paperEntryRequests.current.delete(key);
      setPaperEntryLoading(null);
    }
  };

  const previewPaperOpportunity = async (item: PaperOpportunity) => {
    if (!token || !paperSession || !paperRiskSettings || paperRiskPreviewLoading) return;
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
      setPaperRiskPreview({ key, data: payload.preview as PaperRiskPreview });
    } catch (err) {
      setError(err instanceof Error ? err.message : "محاسبه حجم آزمایشی انجام نشد.");
    } finally { setPaperRiskPreviewLoading(null); }
  };

  const loadPaperPositions = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperPositionsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/positions?session_id=${paperSession.id}&limit=50`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperPositions(Array.isArray(payload.positions) ? payload.positions : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موقعیت‌های آزمایشی انجام نشد.");
    } finally {
      setPaperPositionsLoading(false);
    }
  }, [token, authHeaders, paperSession]);

  const loadPaperEvents = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperEventsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/events?session_id=${paperSession.id}&limit=30`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperEvents(Array.isArray(payload.events) ? payload.events as PaperEventRow[] : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت رویدادهای ربات انجام نشد.");
    } finally {
      setPaperEventsLoading(false);
    }
  }, [token, authHeaders, paperSession]);

  const loadPaperCostEvents = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperCostEventsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/cost-events?session_id=${paperSession.id}&limit=50`, {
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
  }, [token, authHeaders, paperSession]);

  const loadPaperReport = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperReportLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/report?session_id=${paperSession.id}`, {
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
  }, [token, authHeaders, paperSession]);

  const startPaperSession = async () => {
    if (!token) return;
    const amount = normalizeUsdtAmount(paperEquity);
    if (!amount) {
      setError("سرمایه آزمایشی باید یک عدد مثبت به USDT باشد.");
      return;
    }
    setPaperLoading(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/session`, {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ initial_equity: amount, equity_currency: "USDT" }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail === "active_paper_session_exists" ? "یک نشست آزمایشی فعال دارید." : errorText(payload.detail));
      setPaperSession(payload.session as PaperSession);
      setPaperPositions([]);
      setNotice("حساب آزمایشی ایجاد شد؛ هنوز پردازش خودکار معاملات فعال نشده است.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "ایجاد حساب آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  };

  const stopPaperSession = async () => {
    if (!token || !paperSession || paperSession.status !== "active") return;
    if (!window.confirm("نشست آزمایشی متوقف شود؟")) return;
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
      setNotice("نشست آزمایشی متوقف شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "توقف نشست آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  };

  const loadPaperOpportunities = async () => {
    if (!token || !paperSession || paperSession.status !== "active" || paperOpportunityRequest.current) return;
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
      if (!current?.connected) { setWallets([]); setWalletTotals(null); setAccountValueChange(null); }
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت اتصال انجام نشد.");
    } finally {
      setLoading(false);
    }
  }, [token, authHeaders]);

  useEffect(() => {
    void loadConnection();
    void loadPaperSession();
  }, [loadConnection, loadPaperSession]);

  useEffect(() => {
    if (paperSession) {
      void loadPaperPositions();
      void loadPaperEvents();
      void loadPaperCostEvents();
      void loadPaperReport();
      void loadPaperRiskSettings();
      void loadPaperExecutionCosts();
      void loadPaperDailyRisk();
    } else {
      setPaperPositions([]);
      setPaperReport(null);
      setPaperRiskSettings(null);
      setPaperExecutionCosts(null);
      setPaperDailyRisk(null);
      setPaperExecutionCostDraft({ fee_pct: "", exit_slippage_pct: "" });
      setPaperRiskSettingsPersisted(false);
      setPaperRiskPreview(null);
    }
  }, [paperSession?.id, loadPaperPositions, loadPaperEvents, loadPaperCostEvents, loadPaperReport, loadPaperRiskSettings, loadPaperExecutionCosts, loadPaperDailyRisk]);

  useEffect(() => {
    if (!paperSession) {
      setPaperEvents([]);
      return;
    }
    const timer = window.setInterval(() => { void loadPaperEvents(); void loadPaperCostEvents(); }, 15000);
    return () => window.clearInterval(timer);
  }, [paperSession?.id, loadPaperEvents, loadPaperCostEvents]);

  useEffect(() => {
    if (connection?.connected) void loadWallets();
  }, [connection?.connected, loadWallets]);

  useEffect(() => {
    if (!connection?.connected) return;
    void loadPositions();
  }, [connection?.connected, loadPositions]);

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
      setConnection(payload.connection as Connection);
      setPublicKey("");
      setWallets([]);
      setWalletTotals(null);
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

  const handleDisconnect = async () => {
    if (!token || !window.confirm("اتصال نوبیتکس قطع شود؟ کلید ذخیره‌شده در تریدمون پاک خواهد شد.")) return;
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
      setMarginMarkets([]);
      setPrivateKey("");
      setPublicKey("");
      setNotice("اتصال قطع شد و اطلاعات کلید از رکورد فعال پاک شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "قطع اتصال انجام نشد.");
    } finally {
      setDisconnecting(false);
    }
  };

  const handleWalletTransfer = async () => {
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
          void loadTransferHistory();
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
      await Promise.all([loadTransferHistory(), loadWallets()]);
    } catch (err) {
      // A browser/network failure after dispatch is ambiguous: retain the same
      // idempotency key and block new transfers until history is reconciled.
      setTransferPendingReconciliation(true);
      setNotice("ارتباط هنگام انتقال قطع شد؛ نتیجه نامشخص است. درخواست را دوباره ارسال نکنید و موجودی/تاریخچه را بررسی کنید.");
      void loadTransferHistory();
    } finally {
      setTransferLoading(false);
    }
  };

  useEffect(() => {
    if (connection?.connected && connection.permissions?.includes("WALLET_TRANSFER")) {
      void loadTransferHistory();
    } else {
      setTransferHistory([]);
      setTransferPendingReconciliation(false);
      setTransferIdempotencyKey(null);
    }
  }, [connection?.connected, connection?.permissions?.join(","), loadTransferHistory]);

  const groupedWallets = useMemo(() => ({
    spot: wallets.filter((wallet) => wallet.type === "spot"),
    margin: wallets.filter((wallet) => wallet.type === "margin"),
  }), [wallets]);

  return (
    <section data-trading-bot="true" className="tm-bot-shell space-y-4 sm:space-y-5" dir="rtl">
      <div className="relative overflow-hidden rounded-2xl border border-[#d6ad60]/20 bg-[#101d28] p-4 sm:p-6">
        <div className="pointer-events-none absolute -left-12 -top-16 h-44 w-44 rounded-full border border-[#d6ad60]/10" />
        <div className="relative flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-[#d6ad60]/25 bg-[#d6ad60]/10 text-[#e2c17e]">
            <BotIcon />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-black text-white sm:text-lg">ربات معامله‌گر تریدمون</h2>
              <span className="rounded-full border border-sky-400/20 bg-sky-400/10 px-2 py-1 text-[9px] font-bold text-sky-300">مرحله اتصال امن</span>
            </div>
            <p className="mt-2 max-w-3xl text-[11px] leading-6 text-slate-300 sm:text-xs">
              در این مرحله اتصال READ و مشاهده کیف‌پول‌های اسپات و تعهدی فعال است. انتقال داخلی بین همین دو کیف‌پول پس از تأیید testnet و کنترل‌های ایمنی فعال می‌شود؛ برداشت خارجی و ثبت سفارش فعلاً غیرفعال‌اند.
            </p>
          </div>
        </div>
      </div>

      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-red-500/20 bg-red-500/[0.07] p-3 text-xs leading-6 text-red-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
          <span>{error}</span>
        </div>
      )}
      {notice && (
        <div role="status" className="flex items-start gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/[0.07] p-3 text-xs leading-6 text-emerald-200">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
          <span>{notice}</span>
        </div>
      )}

      <div className="tm-bot-overview">
        <div className="tm-bot-overview-head">
          <div>
            <p className="tm-bot-eyebrow">مرکز کنترل تریدمون</p>
            <h3 className="tm-bot-overview-title">وضعیت ربات در یک نگاه</h3>
            <p className="tm-bot-overview-copy">
              {connection?.connected
                ? paperSession?.status === "active"
                  ? "حساب متصل است و محیط شبیه‌سازی آماده بررسی فرصت‌هاست."
                  : "حساب نوبیتکس متصل است؛ برای شروع، نشست آزمایشی را از بخش مدیریت ربات فعال کنید."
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
            <strong className="tm-bot-metric-value">{paperSession?.status === "active" ? "شبیه‌سازی فعال" : paperSession?.status === "stopped" ? "نشست متوقف" : "هنوز شروع نشده"}</strong>
            <span className="tm-bot-metric-hint">معامله واقعی و برداشت غیرفعال است</span>
          </div>
          <div className="tm-bot-metric">
            <span className="tm-bot-metric-label">موقعیت‌های تعهدی نوبیتکس</span>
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

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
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
                <Button type="button" onClick={handleDisconnect} disabled={disconnecting} variant="destructive" className="flex-1">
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
                      <button type="button" onClick={() => void loadTransferHistory()} disabled={transferHistoryLoading} className="text-[9px] text-slate-400 hover:text-white">بروزرسانی</button>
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
                <label htmlFor="nobitex-public-key" className="mb-1.5 block text-[11px] font-medium text-slate-300">کلید عمومی API</label>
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
                <label htmlFor="nobitex-private-key" className="mb-1.5 block text-[11px] font-medium text-slate-300">کلید خصوصی API</label>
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
                <span className="mt-1 block">انتقال داخلی بین کیف‌پول‌های اسپات و تعهدی اختیاری است و فقط با تأیید جداگانه شما انجام می‌شود.</span>
                <span className="mt-1 block">اگر محدودیت IP روی کلید فعال است، IP خروجی سرور API تریدمون باید در فهرست مجاز باشد.</span>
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

        <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
          <div className="mb-3 flex items-center gap-2">
            <Wallet className="h-4 w-4 text-[#d6ad60]" />
            <h3 className="text-sm font-bold text-white">موجودی کیف‌پول‌ها</h3>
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

      <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
        <div className="mb-3 flex items-center justify-between gap-3">
          <div><h3 className="text-sm font-bold text-white">موقعیت‌های باز تعهدی</h3><p className="mt-1 text-[10px] text-slate-500">اطلاعات مستقیم از نوبیتکس؛ فقط خواندنی</p></div>
          <Button type="button" onClick={() => void loadPositions()} disabled={!connection?.connected || positionsLoading} variant="outline" className="h-9 border-white/10 text-xs text-white">
            {positionsLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />} به‌روزرسانی
          </Button>
        </div>
        {!connection?.connected ? <p className="rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-500">برای مشاهده موقعیت‌ها ابتدا حساب نوبیتکس را متصل کنید.</p>
        : positionsLoading && positions.length === 0 ? <div className="flex min-h-20 items-center justify-center"><Loader2 className="h-5 w-5 animate-spin text-[#d6ad60]" /></div>
        : positions.length === 0 ? <p className="rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-400">در پاسخ فعلی نوبیتکس موقعیت باز فعالی دریافت نشد. این بخش موجودی کیف‌پول تعهدی را نشان نمی‌دهد.</p>
        : <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">{positions.map((position) => (
          <div key={position.id} className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2"><span className="font-mono text-xs font-bold text-white" dir="ltr">{position.srcCurrency}/{position.dstCurrency}</span><span className="rounded-full bg-emerald-500/10 px-2 py-1 text-[9px] font-bold text-emerald-300">{position.side === "buy" ? "خرید تعهدی" : "فروش تعهدی"} · {position.status}</span></div>
            <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-[10px]">
              <div><span className="text-slate-500">اهرم</span><p className="mt-1 text-white" dir="ltr">{position.leverage ?? "نامشخص"}x</p></div>
              <div><span className="text-slate-500">وجه تضمین</span><p className="mt-1 text-white" dir="ltr">{displayAmount(position.collateral ?? null)} {position.dstCurrency}</p></div>
              <div><span className="text-slate-500">قیمت ورود</span><p className="mt-1 text-white" dir="ltr">{displayAmount(position.entryPrice ?? null)}</p></div>
              <div><span className="text-slate-500">قیمت لیکوئید</span><p className="mt-1 text-amber-200" dir="ltr">{displayAmount(position.liquidationPrice ?? null)}</p></div>
              <div><span className="text-slate-500">سود/زیان شناور</span><p className="mt-1 text-white" dir="ltr">{displayAmount(position.unrealizedPNL ?? null)} {position.dstCurrency}</p></div>
              <div><span className="text-slate-500">درصد سود/زیان</span><p className="mt-1 text-white" dir="ltr">{position.unrealizedPNLPercent ?? "نامشخص"}%</p></div>
              <div><span className="text-slate-500">هزینه تمدید اعلام‌شده</span><p className="mt-1 text-amber-200" dir="ltr">{displayAmount(position.extensionFee ?? null)} {position.dstCurrency}</p></div>
              <div><span className="text-slate-500">تاریخ انقضای موقعیت</span><p className="mt-1 text-white" dir="ltr">{position.expirationDate ?? "نامشخص"}</p></div>
            </div>
          </div>
        ))}</div>}
      </div>

      <div className="rounded-2xl border border-[#d6ad60]/20 bg-[#101923] p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold text-white">حساب آزمایشی (Paper Trading)</h3>
            <p className="mt-1 text-[10px] leading-5 text-slate-400">سرمایه فرضی به USDT؛ بدون سفارش واقعی و بدون انتقال وجه.</p>
          </div>
          <span className="rounded-full border border-sky-400/20 bg-sky-400/10 px-2 py-1 text-[9px] font-bold text-sky-300">فقط شبیه‌سازی</span>
        </div>
        <div className="mt-3 rounded-xl border border-sky-400/15 bg-sky-400/[0.035] p-3">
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
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">اتصال امن نوبیتکس</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{connection?.connected ? "اتصال فقط‌خواندنی برقرار است." : "کلید API با مجوز READ؛ بدون دسترسی معامله و برداشت."}</p></div>
            </div>
            <div className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-[#09131d]/70 p-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${paperSession ? "bg-emerald-500/15 text-emerald-300" : "bg-white/[0.07] text-slate-300"}`}>{paperSession ? <CheckCircle2 className="h-3.5 w-3.5" /> : "۲"}</span>
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">ساخت حساب تمرینی</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{paperSession ? "حساب آزمایشی شما آماده است." : "سرمایه فرضی تعیین کنید؛ پول واقعی جابه‌جا نمی‌شود."}</p></div>
            </div>
            <div className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-[#09131d]/70 p-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${paperExecutionCosts && paperRiskSettings ? "bg-emerald-500/15 text-emerald-300" : "bg-white/[0.07] text-slate-300"}`}>{paperExecutionCosts && paperRiskSettings ? <CheckCircle2 className="h-3.5 w-3.5" /> : "۳"}</span>
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">هزینه و حد ریسک</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{paperExecutionCosts && paperRiskSettings ? "فرض هزینه و محدودیت ریسک ذخیره شده است." : "کارمزد و لغزش را مشخص و سقف ریسک را ذخیره کنید."}</p></div>
            </div>
          </div>
          <p className="mt-2 text-[9px] leading-5 text-slate-500">پیشنهاد شروع: پروفایل محافظه‌کار و اهرم حداکثر ۱ تا ۳ برابر. ورود خودکار به‌صورت پیش‌فرض خاموش می‌ماند.</p>
        </div>
        {paperLoading && !paperSession ? (
          <div className="mt-4 flex min-h-16 items-center justify-center"><Loader2 className="h-5 w-5 animate-spin text-[#d6ad60]" /></div>
        ) : !paperSession ? (
          <div className="mt-4 rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
            <p className="text-[11px] leading-6 text-slate-300">برای ساخت حساب آزمایشی، سرمایه فرضی موردنظر را وارد کنید. این مبلغ از کیف‌پول واقعی کسر نمی‌شود.</p>
            <div className="mt-3 flex flex-col gap-2 sm:flex-row">
              <div className="flex-1">
                <label htmlFor="paper-equity" className="mb-1 block text-[10px] text-slate-400">سرمایه اولیه (USDT)</label>
                <Input id="paper-equity" inputMode="decimal" value={paperEquity} onChange={(event) => setPaperEquity(event.target.value)} dir="ltr" className="h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" placeholder="100" />
              </div>
              <Button type="button" onClick={() => void startPaperSession()} disabled={paperLoading || !paperEquity.trim()} className="mt-auto h-10 bg-[#c6a15b] font-bold text-[#030712] hover:bg-[#d0ad6c]">
                {paperLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : null} ایجاد حساب آزمایشی
              </Button>
            </div>
            <p className="mt-2 text-[10px] text-slate-500">حساب آزمایشی مستقل از کلید API و موجودی واقعی است؛ داده‌های بازار از منبع عمومی نوبیتکس دریافت می‌شوند.</p>
          </div>
        ) : (
          <div className="mt-4 space-y-3">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {[
                { label: "سرمایه اولیه", value: paperSession.initial_equity },
                { label: "ارزش حساب", value: paperSession.current_equity },
                { label: "سود/زیان تحقق‌یافته", value: paperSession.realized_pnl },
                { label: "سود/زیان شناور", value: paperSession.unrealized_pnl },
              ].map((item) => <div key={item.label} className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3"><p className="text-[9px] text-slate-500">{item.label}</p><p className="mt-1 break-all font-mono text-xs font-bold text-white" dir="ltr">{displayAmount(item.value, 3)} USDT</p></div>)}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-[10px] text-slate-500">وضعیت: {paperSession.status === "active" ? "فعال" : "متوقف"} · شناسه #{paperSession.id}</p>
              <div className="flex gap-2">
                <Button type="button" variant="outline" onClick={() => { void loadPaperSession(); void loadPaperPositions(); void loadPaperReport(); }} disabled={paperLoading || paperPositionsLoading || paperReportLoading} className="h-9 border-white/10 text-xs text-white"><RefreshCw className="h-3.5 w-3.5" /> به‌روزرسانی</Button>
                {paperSession.status === "active" && <Button type="button" variant="destructive" onClick={() => void stopPaperSession()} disabled={paperLoading || paperPositions.some((item) => item.status === "open")} className="h-9 text-xs">توقف نشست</Button>}
              </div>
            </div>
            {paperSession.status === "active" && <p className="rounded-lg border border-amber-400/15 bg-amber-400/[0.04] p-2 text-[10px] leading-5 text-amber-100/80">{paperDailyRisk?.paper_auto_entry_enabled ? "ورود خودکار Paper با تنظیمات ذخیره‌شده فعال است؛ اجرای آن به فعال بودن worker زمان‌بندی‌شده در سرور وابسته است. هیچ سفارش واقعی ارسال نمی‌شود." : "ورود خودکار Paper غیرفعال است؛ موقعیت آزمایشی فقط با تأیید شما و پس از بررسی دوباره تحلیل، ریسک و عمق بازار ثبت می‌شود. هیچ سفارش واقعی ارسال نمی‌شود."}</p>}
            {paperSession.status === "active" && (
              <div className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div><h4 className="text-[11px] font-bold text-slate-200">مدیریت سرمایه و ریسک</h4><p className="mt-1 text-[9px] text-slate-500">سقف محصول: محافظه‌کار ۱ تا ۳x، تهاجمی ۳ تا ۵x</p><p className="mt-1 text-[9px] text-slate-500">{paperDailyRisk?.available ? `زیان امروز: ${displayAmount(paperDailyRisk.daily_loss_pct, 2)}٪` : "مبنای زیان روزانه با اجرای worker ثبت می‌شود."}</p></div>
                  {paperRiskSettings && <span className="text-[9px] text-emerald-300">ذخیره‌شده · فقط Paper</span>}
                  <Button type="button" variant="outline" onClick={() => void setPaperKillSwitch(!paperDailyRisk?.paper_kill_switch_active)} disabled={paperKillSwitchSaving} className={`h-8 border-white/10 px-2 text-[9px] ${paperDailyRisk?.paper_kill_switch_active ? "border-red-500/30 bg-red-500/10 text-red-300" : "text-slate-300"}`}>{paperDailyRisk?.paper_kill_switch_active ? "ورودها متوقف‌اند · ادامه" : "توقف ورودهای جدید"}</Button>
                  <Button type="button" variant="outline" onClick={() => void setPaperAutoEntry(!paperDailyRisk?.paper_auto_entry_enabled)} disabled={paperAutoEntrySaving || (!paperDailyRisk?.paper_auto_entry_enabled && (!connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperDailyRisk?.paper_kill_switch_active))} className={`h-8 border-white/10 px-2 text-[9px] ${paperDailyRisk?.paper_auto_entry_enabled ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300" : "text-slate-300"}`}>{paperDailyRisk?.paper_auto_entry_enabled ? "ورود خودکار فعال · توقف" : "فعال‌سازی ورود خودکار"}</Button>
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <label className="text-[9px] text-slate-400">پروفایل ریسک اجرایی
                    <select value={paperRiskDraft.risk_profile} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, risk_profile: e.target.value as PaperRiskDraft["risk_profile"], max_leverage: e.target.value === "aggressive" ? 5 : 3 }))} className="mt-1 h-9 w-full rounded-lg border border-white/10 bg-[#09131d] px-2 text-xs text-white"><option value="conservative">محافظه‌کار</option><option value="aggressive">تهاجمی</option></select>
                  </label>
                  <label className="text-[9px] text-slate-400">اهرم مجاز
                    <select value={paperRiskDraft.max_leverage} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_leverage: Number(e.target.value) }))} className="mt-1 h-9 w-full rounded-lg border border-white/10 bg-[#09131d] px-2 text-xs text-white">{(paperRiskDraft.risk_profile === "conservative" ? [1,2,3] : [3,4,5]).map((v) => <option key={v} value={v}>{v}x</option>)}</select>
                  </label>
                  <label className="text-[9px] text-slate-400">سرمایه اختصاصی (USDT)<Input value={paperRiskDraft.allocation_usdt} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, allocation_usdt: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">مارجین هر معامله (USDT)<Input value={paperRiskDraft.max_margin_per_trade_usdt} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_margin_per_trade_usdt: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">ریسک هر معامله (%)<Input value={paperRiskDraft.risk_per_trade_pct} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, risk_per_trade_pct: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">حد زیان روزانه (%)<Input value={paperRiskDraft.max_daily_loss_pct} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_daily_loss_pct: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">موقعیت هم‌زمان<Input type="number" min={1} max={10} value={paperRiskDraft.max_concurrent_positions} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_concurrent_positions: Number(e.target.value) }))} dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">سقف معاملات روزانه<Input type="number" min={1} max={20} value={paperRiskDraft.max_daily_trades} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_daily_trades: Number(e.target.value) }))} dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                </div>
                <label className="mt-3 flex items-start gap-2 rounded-lg border border-white/[0.07] bg-white/[0.02] p-2.5 text-[10px] leading-5 text-slate-300">
                  <input
                    type="checkbox"
                    checked={paperRiskDraft.move_stop_to_breakeven_after_tp1}
                    onChange={(event) => setPaperRiskDraft((value) => ({ ...value, move_stop_to_breakeven_after_tp1: event.target.checked }))}
                    className="mt-1 accent-[#d6ad60]"
                  />
                  <span>
                    پس از برداشت TP1، حد ضرر با درنظرگرفتن کارمزد رفت‌وبرگشت به نقطه سر‌به‌سر منتقل شود.
                    <span className="block text-[9px] text-slate-500">تغییر حد ضرر پس از بسته‌شدن کندل TP1 فعال می‌شود تا ترتیب درون‌کندلی حدس زده نشود.</span>
                  </span>
                </label>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2"><p className="text-[9px] text-slate-500">{paperRiskDraftDirty ? "پس از تغییر، تنظیمات را ذخیره کنید تا پیش‌نمایش فعال شود." : "ریسک هر معامله ۰٫۱ تا ۲٪ · زیان روزانه ۰٫۵ تا ۱۰٪ · حداکثر ۱۰ موقعیت"}</p><Button type="button" onClick={() => void savePaperRiskSettings()} disabled={paperRiskSaving} className="h-9 bg-[#c6a15b] text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]">{paperRiskSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null} ذخیره محدودیت‌ها</Button></div>
                {paperRiskPreview && <div className="mt-3 rounded-lg border border-sky-400/15 bg-sky-400/[0.04] p-2 text-[10px]"><p className="font-bold text-sky-200">پیش‌نمایش حجم · بدون ثبت معامله</p><div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4"><span className="text-slate-400">حجم اسمی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.notional_usdt, 3)} USDT</b></span><span className="text-slate-400">مارجین: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.margin_required_usdt, 3)} USDT</b></span><span className="text-slate-400">ریسک برآوردی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.estimated_stop_loss_usdt, 3)} USDT</b></span><span className="text-slate-400">مقدار دارایی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.quantity, 6)}</b></span></div></div>}
              </div>
            )}
            <div className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-200">فرض هزینه اجرای شبیه‌سازی</h4>
                  <p className="mt-1 text-[9px] text-slate-500">کارمزد هر سمت و لغزش خروج؛ فقط مقادیر برآوردی وارد کنید.</p>
                </div>
                {paperExecutionCosts && <span className="text-[9px] text-emerald-300">ذخیره‌شده · برآورد کاربر</span>}
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2">
                <label className="text-[9px] text-slate-400">کارمزد هر سمت (%)
                  <Input value={paperExecutionCostDraft.fee_pct} onChange={(e) => setPaperExecutionCostDraft((v) => ({ ...v, fee_pct: e.target.value }))} inputMode="decimal" dir="ltr" placeholder="مثلاً 0.1" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" />
                </label>
                <label className="text-[9px] text-slate-400">لغزش خروج (%)
                  <Input value={paperExecutionCostDraft.exit_slippage_pct} onChange={(e) => setPaperExecutionCostDraft((v) => ({ ...v, exit_slippage_pct: e.target.value }))} inputMode="decimal" dir="ltr" placeholder="مثلاً 0.05" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" />
                </label>
              </div>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <p className="max-w-2xl text-[9px] leading-5 text-amber-200/70">نرخ تمدید تعهدی فعلاً در مدل زمانی مستقل پشتیبانی نمی‌شود و صفر فرض می‌ماند؛ برای نمایش دقیق‌تر، نرخ کارمزد را از شرایط حساب خودتان وارد کنید. این تنظیمات اجرای خودکار را فعال نمی‌کند.</p>
                <Button type="button" onClick={() => void savePaperExecutionCosts()} disabled={paperExecutionCostSaving} className="h-9 bg-[#c6a15b] text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]">{paperExecutionCostSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null} ذخیره فرض هزینه‌ها</Button>
              </div>
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-2 flex items-center justify-between"><h4 className="text-[11px] font-bold text-slate-200">موقعیت‌های آزمایشی</h4><span className="text-[9px] text-slate-500">{paperPositions.length} مورد</span></div>
              {paperPositionsLoading ? <Loader2 className="h-4 w-4 animate-spin text-[#d6ad60]" /> : paperPositions.length === 0 ? <p className="text-[10px] text-slate-500">هنوز موقعیت آزمایشی ثبت نشده است.</p> : <div className="space-y-2">{paperPositions.map((item) => <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-2 last:border-0"><span className="font-mono text-xs text-white" dir="ltr">{item.symbol} · {item.side}</span><span className="text-[10px] text-slate-400">{item.status === "open" ? "باز" : "بسته"}</span><span className="font-mono text-[10px] text-white" dir="ltr">{displayAmount(item.net_equity_pnl, 3)} USDT</span>{item.status === "open" && <Button type="button" variant="destructive" onClick={() => void closePaperPosition(item)} disabled={paperCloseLoading !== null} className="h-7 px-2 text-[9px]">{paperCloseLoading === item.id ? <Loader2 className="h-3 w-3 animate-spin" /> : null} بستن آزمایشی</Button>}</div>)}</div>}
            </div>
            <div className="overflow-hidden rounded-xl border border-[#d6ad60]/20 bg-gradient-to-br from-[#101d29] via-[#0b1620] to-[#0a121b] p-3 sm:p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="h-2 w-2 rounded-full bg-[#d6ad60]" />
                    <h4 className="text-xs font-bold text-white">شفافیت مالی و دفتر هزینه‌ها</h4>
                  </div>
                  <p className="mt-1 text-[10px] leading-5 text-slate-400">شواهد ثبت‌شده و هزینه‌های دارای مرجع؛ مستقل از دفتر معاملات و بدون کسر خودکار از PnL</p>
                </div>
                <Button type="button" variant="ghost" onClick={() => void loadPaperCostEvents()} disabled={paperCostEventsLoading} className="h-7 px-2 text-[9px] text-slate-300">
                  {paperCostEventsLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />} بروزرسانی
                </Button>
              </div>
              <div className="mt-3 grid grid-cols-3 gap-2">
                <div className="rounded-lg border border-white/[0.06] bg-black/15 p-2">
                  <p className="text-[9px] text-slate-500">کل رویدادهای دریافتی</p>
                  <p className="mt-1 font-mono text-lg font-bold text-white" dir="ltr">{paperCostSummary?.returned_count ?? paperCostEvents.length}</p>
                </div>
                <div className="rounded-lg border border-white/[0.06] bg-black/15 p-2">
                  <p className="text-[9px] text-slate-500">Snapshot شواهد</p>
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
                    ? "هزینه‌های دارای مرجع ثبت شده‌اند؛ تطبیق با گردش واقعی صرافی پیش از ورود به PnL الزامی است."
                    : "هنوز هزینه‌ای با مرجع مستقل ثبت نشده؛ نرخ تمدید و سهم استخر به‌صورت تخمینی از سود کسر نمی‌شوند."}
                </p>
              </div>
              <div className="mt-3 space-y-1.5">
                {paperCostEventsLoading && paperCostEvents.length === 0
                  ? <div className="flex items-center gap-2 py-3 text-[10px] text-slate-400"><Loader2 className="h-3.5 w-3.5 animate-spin" /> دریافت دفتر مالی...</div>
                  : paperCostEvents.length === 0
                    ? <p className="rounded-lg border border-dashed border-white/10 p-3 text-[10px] text-slate-500">دفتر آماده ثبت است؛ هنوز snapshot هزینه یا رویداد مالی برای این نشست دریافت نشده است.</p>
                    : paperCostEvents.map((event) => (
                      <div key={event.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/[0.05] bg-white/[0.02] px-2.5 py-2">
                        <div className="min-w-0 flex-1">
                          <p className="text-[10px] font-semibold text-slate-200">
                            {event.event_kind === "evidence_snapshot" ? "Snapshot شواهد" : "هزینه دارای مرجع"}
                            <span className="mr-2 text-slate-400">{event.cost_type.replace(/_/g, " ")}</span>
                          </p>
                          <p className="mt-0.5 break-all text-[9px] text-slate-500">
                            {event.amount && event.currency ? <span className="font-mono text-amber-100" dir="ltr">{displayAmount(event.amount, 8)} {event.currency} · </span> : null}
                            منبع: {event.source}
                            {event.verification_reference ? ` · مرجع: ${event.verification_reference}` : ""}
                            {event.position_id ? ` · موقعیت #${event.position_id}` : ""}
                          </p>
                        </div>
                        <time className="font-mono text-[9px] text-slate-500" dir="ltr">{event.observed_at ? new Date(event.observed_at).toLocaleString("fa-IR") : "—"}</time>
                      </div>
                    ))}
              </div>
              <p className="mt-2 text-[9px] text-slate-600">این دفتر فقط خواندنی است. ثبت رویداد به‌تنهایی به معنی برداشت وجه یا تأیید نهایی صرافی نیست.</p>
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-2 flex items-center justify-between gap-2">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-200">دفتر رویدادهای ربات</h4>
                  <p className="mt-1 text-[9px] text-slate-500">ثبت زمان‌دار تصمیم‌ها و پردازش‌های شبیه‌سازی؛ به‌روزرسانی خودکار هر ۱۵ ثانیه</p>
                </div>
                <Button type="button" variant="ghost" onClick={() => void loadPaperEvents()} disabled={paperEventsLoading} className="h-7 px-2 text-[9px] text-slate-300">
                  {paperEventsLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : "بروزرسانی"}
                </Button>
              </div>
              {paperEvents.length === 0
                ? <p className="rounded-lg border border-dashed border-white/10 p-3 text-[10px] text-slate-500">هنوز رویدادی برای این نشست ثبت نشده است.</p>
                : <div className="max-h-64 space-y-1.5 overflow-y-auto">
                    {paperEvents.map((event) => {
                      const payload = event.payload || {};
                      const symbol = typeof payload.symbol === "string" ? payload.symbol : "";
                      const timeframe = typeof payload.timeframe === "string" ? payload.timeframe : "";
                      const fills = typeof payload.fill_count === "number" ? payload.fill_count : null;
                      const scanned = typeof payload.candidate_count === "number" ? payload.candidate_count : null;
                      const screenable = typeof payload.screenable_count === "number" ? payload.screenable_count : null;
                      const errorCode = typeof payload.error_code === "string" ? payload.error_code : "";
                      const activeState = typeof payload.active === "boolean" ? payload.active : null;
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
                      const title = event.event_type === "candle_update" ? "به‌روزرسانی کندل"
                        : event.event_type === "paper_entry" ? "ورود آزمایشی"
                        : event.event_type === "paper_manual_close" ? "بستن دستی آزمایشی"
                        : event.event_type === "opportunity_scan" ? "اسکن فرصت‌های بازار"
                        : event.event_type === "paper_entry_rejected" ? "ورود مسدودشده"
                        : event.event_type === "worker_error" ? "خطای پردازش پس‌زمینه"
                        : event.event_type === "worker_blocked" ? "توقف ایمن پردازش"
                        : event.event_type === "risk_settings_updated" ? "تغییر تنظیمات ریسک"
                        : event.event_type === "paper_auto_entry_toggled" ? "تغییر ورود خودکار آزمایشی"
                        : event.event_type === "paper_kill_switch_toggled" ? "تغییر کلید توقف اضطراری"
                        : event.event_type === "paper_session_started" ? "شروع نشست آزمایشی"
                        : event.event_type === "paper_session_stopped" ? "توقف نشست آزمایشی"
                        : event.event_type.replace(/_/g, " ");
                      return (
                        <div key={event.id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-lg border border-white/[0.05] bg-white/[0.02] px-2.5 py-2">
                          <div className="min-w-0 flex-1">
                            <p className="text-[10px] font-semibold text-slate-200">{title}{symbol ? <span className="mr-2 font-mono text-slate-400" dir="ltr">{symbol}</span> : null}</p>
                            <p className="mt-0.5 text-[9px] text-slate-500">{timeframe}{fills !== null ? ` · ${fills} اجرای شبیه‌سازی` : ""}{scanned !== null ? ` · ${scanned} کاندیدا، ${screenable ?? 0} قابل بررسی` : ""}{errorCode ? ` · ${errorCode}` : ""}{activeState !== null ? ` · ${activeState ? "فعال" : "غیرفعال"}` : ""}{maxPositions !== null ? ` · سقف موقعیت: ${maxPositions}` : ""}{riskProfile ? ` · ${riskProfile === "conservative" ? "محافظه‌کار" : "تهاجمی"}` : ""}{allocation ? ` · تخصیص: ${allocation} USDT` : ""}{leverageCap !== null ? ` · اهرم: ${leverageCap}x` : ""}{breakevenPreference !== null ? ` · سر‌به‌سر پس از TP1: ${breakevenPreference ? "روشن" : "خاموش"}` : ""}{riskPerTrade ? ` · ریسک معامله: ${riskPerTrade}%` : ""}{stopLoss ? ` · حد ضرر: ${stopLoss}` : ""}{breakevenActivated ? " · انتقال حد ضرر به سر‌به‌سر فعال شد" : ""}{blockedReasons.length ? ` · ${blockedReasons.join("، ")}` : ""}{event.position_id ? ` · موقعیت #${event.position_id}` : ""}</p>
                          </div>
                          <time className="font-mono text-[9px] text-slate-500" dir="ltr">{event.created_at ? new Date(event.created_at).toLocaleString("fa-IR") : "—"}</time>
                        </div>
                      );
                    })}
                  </div>}
            </div>
            <div className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-200">فرصت‌های تحلیلی بازار تعهدی</h4>
                  <p className="mt-1 text-[10px] text-slate-500">بررسی ۶ نماد USDT در تایم‌فریم‌های ۱۵ دقیقه و ۱ ساعت؛ ورود فقط با تأیید شما و صرفاً در شبیه‌سازی</p>
                </div>
                <Button type="button" onClick={() => void loadPaperOpportunities()} disabled={paperOpportunityLoading || paperSession.status !== "active"} variant="outline" className="h-8 border-white/10 text-[11px] text-white">
                  {paperOpportunityLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                  بررسی فرصت‌ها
                </Button>
              </div>
              {paperOpportunities ? (
                <>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-center sm:grid-cols-4">
                    <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-[10px] text-slate-500">تایم‌فریم بررسی‌شده</p><p className="mt-1 font-mono text-sm text-white">{paperOpportunities.analysis_attempt_count}</p></div>
                    <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-[10px] text-slate-500">سیگنال تولیدشده</p><p className="mt-1 font-mono text-sm text-white">{paperOpportunities.candidate_count}</p></div>
                    <div className="rounded-lg border border-emerald-500/10 p-2"><p className="text-[10px] text-slate-500">قابل بررسی</p><p className="mt-1 font-mono text-sm text-emerald-300">{paperOpportunities.screenable_count}</p></div>
                    <div className="rounded-lg border border-amber-500/10 p-2"><p className="text-[10px] text-slate-500">نیازمند اصلاح داده</p><p className="mt-1 font-mono text-sm text-amber-200">{paperOpportunities.blocked_count}</p></div>
                  </div>
                  <p className="mt-2 text-[11px] leading-5 text-slate-400">
                    تنظیمات واقعی اسکن: <b className="font-mono text-white" dir="ltr">{paperOpportunities.analysis_configuration.requested_source} · {paperOpportunities.analysis_configuration.market_type} · {paperOpportunities.analysis_configuration.risk_profile} · {paperOpportunities.analysis_configuration.strategy}</b>
                  </p>
                  <p className="mt-1 text-[11px] leading-5 text-slate-400">
                    مرجع آماری: <b className="text-white">{paperOpportunities.historical_benchmark_source === "production_server" ? "گزارش تجمیعی سرور تریدمون" : paperOpportunities.historical_benchmark_source === "local_fallback" ? "سرور در دسترس نبود؛ داده محلی" : "داده محلی"}</b>
                    {" · "}نمونه: <b className="font-mono text-white" dir="ltr">{paperOpportunities.historical_sample_size} / {paperOpportunities.historical_requested_sample_size}</b>
                    {" · "}این آمار فقط برای رتبه‌بندی است و شرط اجباری تولید فرصت یا تضمین سود نیست.
                    {paperOpportunities.cached ? " · نتیجه بازیابی‌شده از اسکن اخیر" : ""}
                  </p>
                  {paperOpportunities.ranked_candidates.length ? (
                    <div className="mt-3 space-y-2">
                      {paperOpportunities.ranked_candidates.map((item) => (
                        <div key={`${item.ticker}-${item.timeframe}`} className="rounded-lg border border-emerald-500/10 bg-emerald-500/[0.03] p-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-mono text-xs font-bold text-white" dir="ltr">{item.market_symbol || item.ticker}</span>
                            <span className="text-[10px] text-slate-400">{item.timeframe} · {item.direction === "long" ? "خرید" : "فروش"}</span>
                            <span className="text-[10px] text-emerald-300">امتیاز رتبه‌بندی {item.screening_score ?? "—"}</span>
                          </div>
                          <div className="mt-2 flex flex-wrap justify-end gap-2">
                            <Button type="button" variant="outline" onClick={() => void previewPaperOpportunity(item)} disabled={!paperRiskSettings || paperRiskDraftDirty || paperRiskPreviewLoading !== null} className="h-7 border-white/10 px-2 text-[10px] text-slate-200">{paperRiskPreviewLoading === `${item.market_symbol}-${item.timeframe}` ? <Loader2 className="h-3 w-3 animate-spin" /> : null} محاسبه حجم با مدیریت ریسک</Button>
                            <Button type="button" onClick={() => void openPaperOpportunity(item)} disabled={!connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperEntryLoading !== null} className="h-7 bg-[#c6a15b] px-2 text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]">{paperEntryLoading === `${item.market_symbol}-${item.timeframe}` ? <Loader2 className="h-3 w-3 animate-spin" /> : null} ثبت موقعیت آزمایشی</Button>
                          </div>
                          {paperRiskPreview?.key === `${item.market_symbol}-${item.timeframe}` && <p className="mt-1 text-right text-[10px] text-sky-200">پیش‌نمایش حجم در بخش مدیریت سرمایه نمایش داده شده است.</p>}
                          <div className="mt-2 grid grid-cols-2 gap-2 text-[10px] sm:grid-cols-4">
                            <span className="text-slate-400">اطمینان: <b className="text-white">{item.confidence}٪</b></span>
                            <span className="text-slate-400">RR خالص: <b className="text-white">{displayAmount(String(item.rr_net), 2)}</b></span>
                            <span className="text-slate-400">ورود تحلیلی: <b className="font-mono text-white" dir="ltr">{displayAmount(String(item.price), 3)}</b></span>
                            <span className="text-slate-400">{item.historical_evidence.match_level === "unavailable" ? "شواهد تاریخی هم‌گروه: در دسترس نیست" : <>نتایج قطعی: <b className="text-white">{item.historical_evidence.decided} از {item.historical_evidence.signals}</b> · داده خالص معتبر: <b className="text-white">{item.historical_evidence.realized_net_r_sample}</b> · {item.historical_evidence.sample_sufficient ? "نمونه کافی" : "نمونه محدود"}</>}</span>
                          </div>
                          <p className="mt-1 text-[10px] text-slate-500">
                            سطح تطبیق سابقه: {historicalMatchLabel(item.historical_evidence.match_level)} · برد از کل سیگنال‌ها: {item.historical_evidence.signal_success_rate_pct === null ? "—" : `${displayAmount(String(item.historical_evidence.signal_success_rate_pct), 1)}٪`} · برد در نتایج قطعی: {item.historical_evidence.win_rate_pct === null ? "—" : `${displayAmount(String(item.historical_evidence.win_rate_pct), 1)}٪`} · {item.regime === "range" ? "بازار رنج" : item.regime === "trend" ? "بازار روندی" : item.regime}
                            {" · "}{item.strategy === "swing" ? "سوئینگ" : item.strategy}
                            {" · "}{item.risk_profile === "conservative" ? "ریسک محافظه‌کار" : "ریسک تهاجمی"}
                            {" · "}R:R برنامه‌ریزی‌شده: {item.historical_evidence.avg_planned_rr_net === null ? "—" : displayAmount(String(item.historical_evidence.avg_planned_rr_net), 2)}
                            {" · "}امید R پس از کارمزد رفت‌وبرگشت: {item.historical_evidence.net_expectancy_r === null ? "—" : `${displayAmount(String(item.historical_evidence.net_expectancy_r), 2)}R`}
                            {" · "}PF: {item.historical_evidence.profit_factor === null ? "—" : displayAmount(String(item.historical_evidence.profit_factor), 2)}
                            {" · "}افت سرمایه تاریخی: {item.historical_evidence.max_drawdown_r === null ? "—" : `${displayAmount(String(item.historical_evidence.max_drawdown_r), 2)}R`}
                          </p>
                        </div>
                      ))}
                    </div>
                  ) : <p className="mt-3 text-[11px] text-slate-500">{paperOpportunities.candidate_count === 0 ? "در این اسکن هیچ سیگنال قابل‌قبولی از تحلیل‌گر دریافت نشد؛ علت هر بررسی در گزارش زیر آمده است." : "سیگنال‌های تولیدشده اطلاعات پایه‌ی لازم برای ارزیابی نهایی را نداشتند؛ سابقه تاریخی به‌تنهایی مانع نیست."}</p>}
                  {paperOpportunities.blocked_candidates.length > 0 && (
                    <div className="mt-3 rounded-lg border border-amber-500/10 bg-amber-500/[0.025] p-2">
                      <p className="mb-2 text-[10px] font-bold text-amber-100/80">دلایل نیاز به تکمیل اطلاعات فرصت</p>
                      <div className="max-h-44 space-y-2 overflow-y-auto">
                        {paperOpportunities.blocked_candidates.map((item) => (
                          <div key={`${item.market_symbol}-${item.timeframe}`} className="border-b border-white/[0.05] pb-2 last:border-0 last:pb-0">
                            <p className="font-mono text-[10px] text-slate-300" dir="ltr">{item.market_symbol || item.ticker} · {item.timeframe}</p>
                            <p className="mt-1 text-[10px] leading-5 text-amber-100/70">{(item.screening_reasons || []).map(screeningReasonLabel).join("، ") || "از فیلتر نهایی عبور نکرد"}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                  {paperOpportunities.analysis_diagnostics.length > 0 && (
                    <div className="mt-3 rounded-lg border border-white/[0.07] bg-black/10 p-2">
                      <div className="mb-2 flex items-center justify-between gap-2">
                        <p className="text-[10px] font-bold text-slate-300">گزارش تشخیصی تحلیل</p>
                        <span className="text-[10px] text-slate-500">{paperOpportunities.analysis_diagnostics.length} مورد از {paperOpportunities.analysis_attempt_count} بررسی</span>
                      </div>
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
                    </div>
                  )}
                  <p className="mt-2 text-[10px] leading-5 text-amber-200/70">رتبه فقط شاخص غربال‌گری است، نه احتمال سود یا تضمین بازدهی. با انتخاب «ثبت موقعیت آزمایشی»، تحلیل، محدودیت حساب، عمق بازار و ریسک دوباره بررسی می‌شود؛ هیچ سفارش واقعی ارسال نمی‌شود.</p>
                  {paperOpportunities.analysis_errors.length > 0 && <p className="mt-1 text-[10px] text-slate-500">خطای کلی تحلیل: {paperOpportunities.analysis_errors.map((item) => item.symbol).join("، ")}</p>}
                </>
              ) : <p className="mt-3 text-[11px] text-slate-500">برای مشاهده فرصت‌های غربال‌شده، دکمه بررسی فرصت‌ها را بزنید.</p>}
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-3 flex items-center justify-between gap-2">
                <h4 className="text-[11px] font-bold text-slate-200">گزارش عملکرد شبیه‌سازی</h4>
                {paperReportLoading && <Loader2 className="h-3.5 w-3.5 animate-spin text-[#d6ad60]" />}
              </div>
              {paperReport ? (
                <>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {[
                      { label: "معاملات بسته‌شده", value: String(paperReport.closed_trades) },
                      { label: "نرخ برد", value: paperReport.win_rate_pct === null ? "—" : `${displayAmount(paperReport.win_rate_pct, 2)}٪` },
                      { label: "Profit Factor", value: paperReport.profit_factor === null ? "—" : displayAmount(paperReport.profit_factor, 4) },
                      { label: "حداکثر افت سرمایه", value: `${displayAmount(paperReport.max_drawdown_usdt, 3)} USDT` },
                    ].map((item) => <div key={item.label} className="rounded-lg border border-white/[0.06] p-2"><p className="text-[9px] text-slate-500">{item.label}</p><p className="mt-1 font-mono text-xs font-bold text-white" dir="ltr">{item.value}</p></div>)}
                  </div>
                  <div className="mt-2 grid grid-cols-2 gap-2 text-[10px]">
                    <p className="text-slate-400">امید ریاضی هر معامله: <b className="font-mono text-white" dir="ltr">{paperReport.expectancy_per_closed_trade === null ? "—" : `${displayAmount(paperReport.expectancy_per_closed_trade, 4)} USDT`}</b></p>
                    <p className="text-slate-400">کارمزد ثبت‌شده: <b className="font-mono text-white" dir="ltr">{displayAmount(paperReport.simulated_fill_fees, 4)} USDT</b></p>
                  </div>
                  <p className="mt-2 text-[9px] leading-5 text-amber-200/70">افت سرمایه فعلاً از معاملات بسته‌شده بازسازی می‌شود و هنوز نمودار افت لحظه‌ای درون معامله نیست؛ نتایج صرفاً شبیه‌سازی‌اند.</p>
                </>
              ) : <p className="text-[10px] text-slate-500">گزارش پس از ثبت معاملات آزمایشی محاسبه می‌شود.</p>}
            </div>
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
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
            disabled={!connection?.connected || marketLoading}
            variant="outline"
            className="h-9 shrink-0 border-white/10 text-xs text-white hover:bg-white/5"
          >
            {marketLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            بررسی بازارها
          </Button>
        </div>

        {!connection?.connected ? (
          <p className="mt-3 rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-500">
            برای بررسی محدودیت حساب، ابتدا نوبیتکس را متصل کنید.
          </p>
        ) : marginMarkets.length === 0 ? (
          <p className="mt-3 rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-500">
            {marketLoading ? "در حال دریافت وضعیت بازارها و محدودیت حساب..." : "برای دریافت وضعیت نمادهای منتخب، دکمه بررسی بازارها را بزنید."}
          </p>
        ) : (
          <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {marginMarkets.map((market) => {
              const sides = market.user_tradeable_sides || [];
              const status = !market.market_supported
                ? "در فهرست بازارهای تعهدی نیست"
                : !market.public_market_gate_passed
                ? "بازار یا ظرفیت استخر در دسترس نیست"
                : market.delegation_status === "read_failed"
                ? "محدودیت حساب دریافت نشد"
                : market.user_delegation_verified && market.user_tradeable
                ? "در این حساب قابل‌دسترسی"
                : market.user_delegation_verified
                ? "ظرفیت این حساب کافی نیست"
                : "محدودیت حساب تأیید نشده";
              return (
                <div key={market.symbol} className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-white" dir="ltr">{market.symbol}</span>
                    <span className={`rounded-full px-2 py-1 text-[9px] font-bold ${market.user_tradeable ? "bg-emerald-500/10 text-emerald-300" : "bg-white/[0.05] text-slate-400"}`}>
                      {market.user_tradeable ? "دسترسی حساب تأیید شد" : "غیرفعال"}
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
                    {market.pool_status === "exhausted"
                      ? "ظرفیت استخر تمام شده؛ هزینه تمدید ممکن است اعمال شود."
                      : market.pool_status === "active"
                      ? "ظرفیت استخر باقی است؛ تمدید ممکن است رایگان باشد."
                      : "وضعیت ظرفیت استخر برای محاسبه هزینه قطعی نیست."}
                  </p>
                  <p className="mt-2 text-[9px] text-slate-600">مجوز اجرای ربات: غیرفعال</p>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-amber-400/15 bg-amber-400/[0.04] p-3 text-[10px] leading-6 text-amber-100/80">
        <p className="font-bold text-amber-200">محدودیت‌های این مرحله</p>
        <ul className="mt-1 list-inside list-disc space-y-0.5">
          <li>این صفحه فقط وضعیت اتصال و موجودی را نمایش می‌دهد.</li>
          <li>هیچ سفارش معاملاتی، انتقال داخلی یا برداشت وجه از این صفحه انجام نمی‌شود.</li>
          <li>برای امنیت حساب، مجوزهای TRADE و WITHDRAW را روی کلید API فعال نکنید.</li>
        </ul>
      </div>
    </section>
  );
}

function BotIcon() {
  return <Wallet className="h-5 w-5" />;
};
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
    nobitex_ed25519_private_key_must_be_32_bytes: "طول کلید خصوصی با قالب Ed25519 سازگار نیست.",
    nobitex_request_timeout: "پاسخ نوبیتکس در زمان مقرر دریافت نشد.",
    nobitex_network_error: "ارتباط با نوبیتکس برقرار نشد.",
    nobitex_invalid_json_response: "پاسخ دریافتی از نوبیتکس معتبر نیست.",
    invalid_permissions: "مجوز انتخاب‌شده معتبر نیست.",
    read_permission_required: "کلید API باید مجوز فقط‌خواندنی READ داشته باشد.",
    unsupported_permission_requested: "در این مرحله فقط مجوز READ پشتیبانی می‌شود.",
    credential_encryption_not_configured: "رمزنگاری امن در سرور هنوز پیکربندی نشده است.",
    credential_encryption_unavailable: "سرویس رمزنگاری موقتاً در دسترس نیست.",
    nobitex_key_verification_failed: "اعتبارسنجی کلید نوبیتکس ناموفق بود.",
    nobitex_request_rejected: "نوبیتکس درخواست را نپذیرفت؛ کلید و دسترسی آن را بررسی کنید.",
    paper_candidate_not_available: "تحلیل تازه برای این نماد و تایم‌فریم سیگنال معتبر ارائه نکرد.",
    paper_market_not_publicly_available: "بازار تعهدی یا ظرفیت استخر این نماد در حال حاضر در دسترس نیست.",
    paper_orderbook_snapshot_stale: "عمق بازار به‌اندازه کافی تازه نیست؛ دوباره تلاش کنید.",
    insufficient_orderbook_depth: "عمق سفارش‌های موجود برای حجم محاسبه‌شده کافی نیست.",
    paper_execution_cost_profile_required: "ابتدا فرض کارمزد و لغزش را در بخش هزینه شبیه‌سازی ذخیره کنید.",
    paper_risk_settings_required: "ابتدا محدودیت‌های مدیریت ریسک را ذخیره کنید.",
    paper_entry_kill_switch_active: "کلید توقف ورودهای آزمایشی فعال است.",
    paper_position_already_open: "برای این نماد یک موقعیت آزمایشی باز دارید؛ ابتدا همان موقعیت را ببندید.",
    paper_position_not_open: "این موقعیت قبلاً بسته شده یا دیگر باز نیست.",
    paper_close_orderbook_depth_unavailable: "برای بستن موقعیت، عمق سفارش کافی در دسترس نیست.",

  };
  if (code.startsWith("paper_entry_blocked:")) {
    return "ورود آزمایشی به‌دلیل عبور نکردن از کنترل‌های ریسک مسدود شد: " + code.slice("paper_entry_blocked:".length);
  }
  if (code.startsWith("تعداد درخواست زیاد است")) {
    return `${code}؛ برای اسکن بعدی تا پایان زمان اعلام‌شده صبر کنید.`;
  }
  return messages[code] || "عملیات انجام نشد. اطلاعات اتصال و دسترسی API را بررسی کنید.";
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
    historical_profit_factor_unavailable: "Profit Factor تاریخی موجود نیست",
    historical_profit_factor_below_threshold: "Profit Factor تاریخی کمتر از ۱ است",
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
          <p className="text-[9px] text-slate-500 sm:text-[10px]">موجودی آزاد</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-white sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_active_balance ?? wallet.active_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
        <div className="min-w-0 border-x border-white/[0.07] px-1">
          <p className="text-[9px] text-slate-500 sm:text-[10px]">مسدود</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-slate-300 sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_blocked_balance ?? wallet.blocked_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
        <div className="min-w-0">
          <p className="text-[9px] text-slate-500 sm:text-[10px]">کل موجودی</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-[#e2c17e] sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_total_balance ?? wallet.total_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
      </div>
      <div className="mt-3 flex items-center justify-between border-t border-white/[0.07] pt-2">
        <span className="text-[10px] text-slate-500">ارزش تقریبی به تومان</span>
        <span className="text-xs font-black text-[#e2c17e]" dir="ltr">{displayAmount(wallet.value_toman, 0)} تومان</span>
      </div>
    </div>
  );
}

export function TradingBotPanel() {
  const [connection, setConnection] = useState<Connection | null>(null);
  const [wallets, setWallets] = useState<WalletRow[]>([]);
  const [walletTotals, setWalletTotals] = useState<WalletTotals | null>(null);
  const [accountValueChange, setAccountValueChange] = useState<AccountValueChange | null>(null);
  const [marginMarkets, setMarginMarkets] = useState<MarginMarketRow[]>([]);
  const [positions, setPositions] = useState<MarginPositionRow[]>([]);
  const [positionsLoading, setPositionsLoading] = useState(false);
  const [paperSession, setPaperSession] = useState<PaperSession | null>(null);
  const [paperPositions, setPaperPositions] = useState<PaperPositionRow[]>([]);
  const [paperEvents, setPaperEvents] = useState<PaperEventRow[]>([]);
  const [paperCostEvents, setPaperCostEvents] = useState<PaperCostLedgerEvent[]>([]);
  const [paperCostSummary, setPaperCostSummary] = useState<PaperCostLedgerSummary | null>(null);
  const [paperCostEventsLoading, setPaperCostEventsLoading] = useState(false);
  const [paperEventsLoading, setPaperEventsLoading] = useState(false);
  const [paperReport, setPaperReport] = useState<PaperReport | null>(null);
  const [paperOpportunities, setPaperOpportunities] = useState<PaperOpportunityResult | null>(null);
  const [paperOpportunityLoading, setPaperOpportunityLoading] = useState(false);
  const paperOpportunityRequest = useRef(false);
  const [paperReportLoading, setPaperReportLoading] = useState(false);
  const [paperEquity, setPaperEquity] = useState("100");
  const [paperLoading, setPaperLoading] = useState(false);
  const [paperPositionsLoading, setPaperPositionsLoading] = useState(false);
  const [paperExecutionCosts, setPaperExecutionCosts] = useState<PaperExecutionCosts | null>(null);
  const [paperExecutionCostDraft, setPaperExecutionCostDraft] = useState<PaperExecutionCostDraft>({ fee_pct: "", exit_slippage_pct: "" });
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
  const [paperRiskSettingsPersisted, setPaperRiskSettingsPersisted] = useState(false);
  const [paperRiskDraft, setPaperRiskDraft] = useState<PaperRiskDraft>({
    risk_profile: "aggressive", allocation_usdt: "100", max_margin_per_trade_usdt: "25",
    risk_per_trade_pct: "1", max_daily_loss_pct: "3", max_concurrent_positions: 2,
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
      setAccountValueChange(payload.account_value_change_today && typeof payload.account_value_change_today === "object" ? payload.account_value_change_today as AccountValueChange : null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موجودی کیف‌پول‌ها انجام نشد.");
    } finally {
      setWalletLoading(false);
    }
  }, [token, authHeaders]);

  const loadTransferHistory = useCallback(async () => {
    if (!token || !connection?.connected || !connection.permissions?.includes("WALLET_TRANSFER")) {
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
  }, [token, authHeaders, connection?.connected, connection?.permissions?.join(",")]);

  const loadPositions = useCallback(async () => {
    if (!token) return;
    setPositionsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/account/positions`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPositions(Array.isArray(payload.positions) ? payload.positions : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موقعیت‌های باز انجام نشد.");
    } finally { setPositionsLoading(false); }
  }, [token, authHeaders]);



  const loadPaperSession = useCallback(async () => {
    if (!token) return;
    setPaperLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/session`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperSession(payload.session && typeof payload.session === "object" ? payload.session as PaperSession : null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت حساب آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  }, [token, authHeaders]);

  const loadPaperRiskSettings = useCallback(async () => {
    if (!token || !paperSession || paperSession.status !== "active") return;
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
  }, [token, authHeaders, paperSession?.id, paperSession?.status]);

  const loadPaperDailyRisk = useCallback(async () => {
    if (!token || !paperSession) return;
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/risk-status?session_id=${paperSession.id}`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperDailyRisk(payload.daily_risk as PaperDailyRiskStatus);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت ریسک روزانه انجام نشد.");
    }
  }, [token, authHeaders, paperSession?.id]);

  const setPaperAutoEntry = async (active: boolean) => {
    if (!token || !paperSession || paperSession.status !== "active" || paperAutoEntrySaving) return;
    if (active && (!connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperDailyRisk?.paper_kill_switch_active)) {
      setError("برای فعال‌سازی ورود خودکار، اتصال READ، تنظیمات ریسک و فرض هزینه ذخیره‌شده لازم است و کلید توقف باید خاموش باشد.");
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
        ? "ورود خودکار Paper فعال شد؛ اجرای آن به فعال بودن هر دو worker ورود خودکار و مدیریت موقعیت نیاز دارد؛ هیچ سفارش واقعی ثبت نمی‌شود."
        : "ورود خودکار Paper غیرفعال شد؛ مدیریت موقعیت‌های باز ادامه دارد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "تغییر وضعیت ورود خودکار انجام نشد.");
    } finally {
      setPaperAutoEntrySaving(false);
    }
  };

  const setPaperKillSwitch = async (active: boolean) => {
    if (!token || !paperSession || paperSession.status !== "active" || paperKillSwitchSaving) return;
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
    if (!token || !paperSession || paperSession.status !== "active") return;
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/execution-costs`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const costs = payload.execution_costs as PaperExecutionCosts | null;
      setPaperExecutionCosts(costs);
      setPaperExecutionCostDraft(costs ? {
        fee_pct: (Number(costs.fee_rate) * 100).toString(),
        exit_slippage_pct: (Number(costs.exit_slippage_rate) * 100).toString(),
      } : { fee_pct: "", exit_slippage_pct: "" });
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت فرض هزینه اجرا انجام نشد.");
    }
  }, [token, authHeaders, paperSession?.id, paperSession?.status]);

  const savePaperExecutionCosts = async () => {
    if (!token || !paperSession || paperSession.status !== "active" || paperExecutionCostSaving) return;
    const feePct = normalizeRatePercent(paperExecutionCostDraft.fee_pct, 10);
    const exitPct = normalizeRatePercent(paperExecutionCostDraft.exit_slippage_pct, 5);
    if (feePct === null || exitPct === null) {
      setError("نرخ کارمزد باید بین صفر تا ۱۰٪ و لغزش خروج بین صفر تا ۵٪ باشد.");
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
      setNotice("فرض هزینه‌های شبیه‌سازی ذخیره شد؛ این مقادیر نرخ برآوردی شما هستند، نه نرخ تأییدشده صرافی.");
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
        body: JSON.stringify(paperRiskDraft), cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperRiskSettings(payload.risk_settings as PaperRiskSettings);
      setPaperRiskSettingsPersisted(true);
      setNotice("محدودیت‌های مدیریت ریسک حساب آزمایشی ذخیره شد؛ اجرای خودکار همچنان غیرفعال است.");
      setPaperRiskPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "ذخیره تنظیمات ریسک انجام نشد.");
    } finally { setPaperRiskSaving(false); }
  };

  const closePaperPosition = async (item: PaperPositionRow) => {
    if (!token || !paperSession || paperSession.status !== "active" || item.status !== "open" || paperCloseLoading !== null) return;
    if (paperCloseRequests.current.has(item.id)) return;
    const confirmed = window.confirm(
      `بستن موقعیت آزمایشی ${item.symbol}؟\n\nاین عملیات فقط در دفتر شبیه‌سازی ثبت می‌شود و هیچ سفارش واقعی به نوبیتکس ارسال نمی‌کند. اگر عمق بازار کافی نباشد، فقط بخش قابل اجرا بسته می‌شود.`
    );
    if (!confirmed) return;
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

  const openPaperOpportunity = async (item: PaperOpportunity) => {
    if (!token || !paperSession || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperEntryLoading) return;
    if (!connection?.connected) {
      setError("برای کنترل محدودیت حساب، ابتدا اتصال READ نوبیتکس را برقرار کنید.");
      return;
    }
    const key = `${item.market_symbol}-${item.timeframe}`;
    if (paperEntryRequests.current.has(key)) return;
    const confirmed = window.confirm(
      `ثبت موقعیت آزمایشی ${item.market_symbol} در تایم‌فریم ${item.timeframe} با اهرم ${paperRiskSettings.max_leverage}x؟\n\nاین عملیات فقط در حساب شبیه‌سازی انجام می‌شود و هیچ سفارش یا انتقال وجه واقعی به نوبیتکس ارسال نمی‌کند.`
    );
    if (!confirmed) return;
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
      setNotice(payload.duplicate
        ? "این درخواست قبلاً ثبت شده است؛ موقعیت تکراری ساخته نشد."
        : "موقعیت آزمایشی پس از بررسی مجدد تحلیل، ریسک و عمق بازار ثبت شد؛ هیچ سفارش واقعی ارسال نشد.");
      await Promise.all([loadPaperSession(), loadPaperPositions(), loadPaperEvents(), loadPaperReport(), loadPaperDailyRisk()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "ثبت موقعیت آزمایشی انجام نشد.");
    } finally {
      paperEntryRequests.current.delete(key);
      setPaperEntryLoading(null);
    }
  };

  const previewPaperOpportunity = async (item: PaperOpportunity) => {
    if (!token || !paperSession || !paperRiskSettings || paperRiskPreviewLoading) return;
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
      setPaperRiskPreview({ key, data: payload.preview as PaperRiskPreview });
    } catch (err) {
      setError(err instanceof Error ? err.message : "محاسبه حجم آزمایشی انجام نشد.");
    } finally { setPaperRiskPreviewLoading(null); }
  };

  const loadPaperPositions = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperPositionsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/positions?session_id=${paperSession.id}&limit=50`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperPositions(Array.isArray(payload.positions) ? payload.positions : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موقعیت‌های آزمایشی انجام نشد.");
    } finally {
      setPaperPositionsLoading(false);
    }
  }, [token, authHeaders, paperSession]);

  const loadPaperEvents = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperEventsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/events?session_id=${paperSession.id}&limit=30`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperEvents(Array.isArray(payload.events) ? payload.events as PaperEventRow[] : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت رویدادهای ربات انجام نشد.");
    } finally {
      setPaperEventsLoading(false);
    }
  }, [token, authHeaders, paperSession]);

  const loadPaperCostEvents = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperCostEventsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/cost-events?session_id=${paperSession.id}&limit=50`, {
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
  }, [token, authHeaders, paperSession]);

  const loadPaperReport = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperReportLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/report?session_id=${paperSession.id}`, {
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
  }, [token, authHeaders, paperSession]);

  const startPaperSession = async () => {
    if (!token) return;
    const amount = normalizeUsdtAmount(paperEquity);
    if (!amount) {
      setError("سرمایه آزمایشی باید یک عدد مثبت به USDT باشد.");
      return;
    }
    setPaperLoading(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/session`, {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ initial_equity: amount, equity_currency: "USDT" }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail === "active_paper_session_exists" ? "یک نشست آزمایشی فعال دارید." : errorText(payload.detail));
      setPaperSession(payload.session as PaperSession);
      setPaperPositions([]);
      setNotice("حساب آزمایشی ایجاد شد؛ هنوز پردازش خودکار معاملات فعال نشده است.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "ایجاد حساب آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  };

  const stopPaperSession = async () => {
    if (!token || !paperSession || paperSession.status !== "active") return;
    if (!window.confirm("نشست آزمایشی متوقف شود؟")) return;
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
      setNotice("نشست آزمایشی متوقف شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "توقف نشست آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  };

  const loadPaperOpportunities = async () => {
    if (!token || !paperSession || paperSession.status !== "active" || paperOpportunityRequest.current) return;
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
      if (!current?.connected) { setWallets([]); setWalletTotals(null); setAccountValueChange(null); }
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت اتصال انجام نشد.");
    } finally {
      setLoading(false);
    }
  }, [token, authHeaders]);

  useEffect(() => {
    void loadConnection();
    void loadPaperSession();
  }, [loadConnection, loadPaperSession]);

  useEffect(() => {
    if (paperSession) {
      void loadPaperPositions();
      void loadPaperEvents();
      void loadPaperCostEvents();
      void loadPaperReport();
      void loadPaperRiskSettings();
      void loadPaperExecutionCosts();
      void loadPaperDailyRisk();
    } else {
      setPaperPositions([]);
      setPaperReport(null);
      setPaperRiskSettings(null);
      setPaperExecutionCosts(null);
      setPaperDailyRisk(null);
      setPaperExecutionCostDraft({ fee_pct: "", exit_slippage_pct: "" });
      setPaperRiskSettingsPersisted(false);
      setPaperRiskPreview(null);
    }
  }, [paperSession?.id, loadPaperPositions, loadPaperEvents, loadPaperCostEvents, loadPaperReport, loadPaperRiskSettings, loadPaperExecutionCosts, loadPaperDailyRisk]);

  useEffect(() => {
    if (!paperSession) {
      setPaperEvents([]);
      return;
    }
    const timer = window.setInterval(() => { void loadPaperEvents(); void loadPaperCostEvents(); }, 15000);
    return () => window.clearInterval(timer);
  }, [paperSession?.id, loadPaperEvents, loadPaperCostEvents]);

  useEffect(() => {
    if (connection?.connected) void loadWallets();
  }, [connection?.connected, loadWallets]);

  useEffect(() => {
    if (!connection?.connected) return;
    void loadPositions();
  }, [connection?.connected, loadPositions]);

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
      setConnection(payload.connection as Connection);
      setPublicKey("");
      setWallets([]);
      setWalletTotals(null);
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

  const handleDisconnect = async () => {
    if (!token || !window.confirm("اتصال نوبیتکس قطع شود؟ کلید ذخیره‌شده در تریدمون پاک خواهد شد.")) return;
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
      setMarginMarkets([]);
      setPrivateKey("");
      setPublicKey("");
      setNotice("اتصال قطع شد و اطلاعات کلید از رکورد فعال پاک شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "قطع اتصال انجام نشد.");
    } finally {
      setDisconnecting(false);
    }
  };

  const handleWalletTransfer = async () => {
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
          void loadTransferHistory();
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
      await Promise.all([loadTransferHistory(), loadWallets()]);
    } catch (err) {
      // A browser/network failure after dispatch is ambiguous: retain the same
      // idempotency key and block new transfers until history is reconciled.
      setTransferPendingReconciliation(true);
      setNotice("ارتباط هنگام انتقال قطع شد؛ نتیجه نامشخص است. درخواست را دوباره ارسال نکنید و موجودی/تاریخچه را بررسی کنید.");
      void loadTransferHistory();
    } finally {
      setTransferLoading(false);
    }
  };

  useEffect(() => {
    if (connection?.connected && connection.permissions?.includes("WALLET_TRANSFER")) {
      void loadTransferHistory();
    } else {
      setTransferHistory([]);
      setTransferPendingReconciliation(false);
      setTransferIdempotencyKey(null);
    }
  }, [connection?.connected, connection?.permissions?.join(","), loadTransferHistory]);

  const groupedWallets = useMemo(() => ({
    spot: wallets.filter((wallet) => wallet.type === "spot"),
    margin: wallets.filter((wallet) => wallet.type === "margin"),
  }), [wallets]);

  return (
    <section data-trading-bot="true" className="tm-bot-shell space-y-4 sm:space-y-5" dir="rtl">
      <div className="relative overflow-hidden rounded-2xl border border-[#d6ad60]/20 bg-[#101d28] p-4 sm:p-6">
        <div className="pointer-events-none absolute -left-12 -top-16 h-44 w-44 rounded-full border border-[#d6ad60]/10" />
        <div className="relative flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-[#d6ad60]/25 bg-[#d6ad60]/10 text-[#e2c17e]">
            <BotIcon />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-black text-white sm:text-lg">ربات معامله‌گر تریدمون</h2>
              <span className="rounded-full border border-sky-400/20 bg-sky-400/10 px-2 py-1 text-[9px] font-bold text-sky-300">مرحله اتصال امن</span>
            </div>
            <p className="mt-2 max-w-3xl text-[11px] leading-6 text-slate-300 sm:text-xs">
              در این مرحله اتصال READ و مشاهده کیف‌پول‌های اسپات و تعهدی فعال است. انتقال داخلی بین همین دو کیف‌پول پس از تأیید testnet و کنترل‌های ایمنی فعال می‌شود؛ برداشت خارجی و ثبت سفارش فعلاً غیرفعال‌اند.
            </p>
          </div>
        </div>
      </div>

      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-red-500/20 bg-red-500/[0.07] p-3 text-xs leading-6 text-red-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
          <span>{error}</span>
        </div>
      )}
      {notice && (
        <div role="status" className="flex items-start gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/[0.07] p-3 text-xs leading-6 text-emerald-200">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
          <span>{notice}</span>
        </div>
      )}

      <div className="tm-bot-overview">
        <div className="tm-bot-overview-head">
          <div>
            <p className="tm-bot-eyebrow">مرکز کنترل تریدمون</p>
            <h3 className="tm-bot-overview-title">وضعیت ربات در یک نگاه</h3>
            <p className="tm-bot-overview-copy">
              {connection?.connected
                ? paperSession?.status === "active"
                  ? "حساب متصل است و محیط شبیه‌سازی آماده بررسی فرصت‌هاست."
                  : "حساب نوبیتکس متصل است؛ برای شروع، نشست آزمایشی را از بخش مدیریت ربات فعال کنید."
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
            <strong className="tm-bot-metric-value">{paperSession?.status === "active" ? "شبیه‌سازی فعال" : paperSession?.status === "stopped" ? "نشست متوقف" : "هنوز شروع نشده"}</strong>
            <span className="tm-bot-metric-hint">معامله واقعی و برداشت غیرفعال است</span>
          </div>
          <div className="tm-bot-metric">
            <span className="tm-bot-metric-label">موقعیت‌های تعهدی نوبیتکس</span>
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

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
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
                <Button type="button" onClick={handleDisconnect} disabled={disconnecting} variant="destructive" className="flex-1">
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
                      <button type="button" onClick={() => void loadTransferHistory()} disabled={transferHistoryLoading} className="text-[9px] text-slate-400 hover:text-white">بروزرسانی</button>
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
                <label htmlFor="nobitex-public-key" className="mb-1.5 block text-[11px] font-medium text-slate-300">کلید عمومی API</label>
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
                <label htmlFor="nobitex-private-key" className="mb-1.5 block text-[11px] font-medium text-slate-300">کلید خصوصی API</label>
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
                <span className="mt-1 block">انتقال داخلی بین کیف‌پول‌های اسپات و تعهدی اختیاری است و فقط با تأیید جداگانه شما انجام می‌شود.</span>
                <span className="mt-1 block">اگر محدودیت IP روی کلید فعال است، IP خروجی سرور API تریدمون باید در فهرست مجاز باشد.</span>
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

        <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
          <div className="mb-3 flex items-center gap-2">
            <Wallet className="h-4 w-4 text-[#d6ad60]" />
            <h3 className="text-sm font-bold text-white">موجودی کیف‌پول‌ها</h3>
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

      <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
        <div className="mb-3 flex items-center justify-between gap-3">
          <div><h3 id="bot-nobitex-positions" className="text-sm font-bold text-white">موقعیت‌های باز تعهدی</h3><p className="mt-1 text-[10px] text-slate-500">اطلاعات مستقیم از نوبیتکس؛ فقط خواندنی</p></div>
          <Button type="button" onClick={() => void loadPositions()} disabled={!connection?.connected || positionsLoading} variant="outline" className="h-9 border-white/10 text-xs text-white">
            {positionsLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />} به‌روزرسانی
          </Button>
        </div>
        {!connection?.connected ? <p className="rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-500">برای مشاهده موقعیت‌ها ابتدا حساب نوبیتکس را متصل کنید.</p>
        : positionsLoading && positions.length === 0 ? <div className="flex min-h-20 items-center justify-center"><Loader2 className="h-5 w-5 animate-spin text-[#d6ad60]" /></div>
        : positions.length === 0 ? <p className="rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-400">در پاسخ فعلی نوبیتکس موقعیت باز فعالی دریافت نشد. این بخش موجودی کیف‌پول تعهدی را نشان نمی‌دهد.</p>
        : <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">{positions.map((position) => (
          <div key={position.id} className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2"><span className="font-mono text-xs font-bold text-white" dir="ltr">{position.srcCurrency}/{position.dstCurrency}</span><span className="rounded-full bg-emerald-500/10 px-2 py-1 text-[9px] font-bold text-emerald-300">{position.side === "buy" ? "خرید تعهدی" : "فروش تعهدی"} · {position.status}</span></div>
            <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-[10px]">
              <div><span className="text-slate-500">اهرم</span><p className="mt-1 text-white" dir="ltr">{position.leverage ?? "نامشخص"}x</p></div>
              <div><span className="text-slate-500">وجه تضمین</span><p className="mt-1 text-white" dir="ltr">{displayAmount(position.collateral ?? null)} {position.dstCurrency}</p></div>
              <div><span className="text-slate-500">قیمت ورود</span><p className="mt-1 text-white" dir="ltr">{displayAmount(position.entryPrice ?? null)}</p></div>
              <div><span className="text-slate-500">قیمت لیکوئید</span><p className="mt-1 text-amber-200" dir="ltr">{displayAmount(position.liquidationPrice ?? null)}</p></div>
              <div><span className="text-slate-500">سود/زیان شناور</span><p className="mt-1 text-white" dir="ltr">{displayAmount(position.unrealizedPNL ?? null)} {position.dstCurrency}</p></div>
              <div><span className="text-slate-500">درصد سود/زیان</span><p className="mt-1 text-white" dir="ltr">{position.unrealizedPNLPercent ?? "نامشخص"}%</p></div>
              <div><span className="text-slate-500">هزینه تمدید اعلام‌شده</span><p className="mt-1 text-amber-200" dir="ltr">{displayAmount(position.extensionFee ?? null)} {position.dstCurrency}</p></div>
              <div><span className="text-slate-500">تاریخ انقضای موقعیت</span><p className="mt-1 text-white" dir="ltr">{position.expirationDate ?? "نامشخص"}</p></div>
            </div>
          </div>
        ))}</div>}
      </div>

      <div className="rounded-2xl border border-[#d6ad60]/20 bg-[#101923] p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 id="bot-paper" className="text-sm font-bold text-white">حساب آزمایشی (Paper Trading)</h3>
            <p className="mt-1 text-[10px] leading-5 text-slate-400">سرمایه فرضی به USDT؛ بدون سفارش واقعی و بدون انتقال وجه.</p>
          </div>
          <span className="rounded-full border border-sky-400/20 bg-sky-400/10 px-2 py-1 text-[9px] font-bold text-sky-300">فقط شبیه‌سازی</span>
        </div>
        <div className="mt-3 rounded-xl border border-sky-400/15 bg-sky-400/[0.035] p-3">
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
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">اتصال امن نوبیتکس</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{connection?.connected ? "اتصال فقط‌خواندنی برقرار است." : "کلید API با مجوز READ؛ بدون دسترسی معامله و برداشت."}</p></div>
            </div>
            <div className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-[#09131d]/70 p-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${paperSession ? "bg-emerald-500/15 text-emerald-300" : "bg-white/[0.07] text-slate-300"}`}>{paperSession ? <CheckCircle2 className="h-3.5 w-3.5" /> : "۲"}</span>
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">ساخت حساب تمرینی</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{paperSession ? "حساب آزمایشی شما آماده است." : "سرمایه فرضی تعیین کنید؛ پول واقعی جابه‌جا نمی‌شود."}</p></div>
            </div>
            <div className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-[#09131d]/70 p-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${paperExecutionCosts && paperRiskSettings ? "bg-emerald-500/15 text-emerald-300" : "bg-white/[0.07] text-slate-300"}`}>{paperExecutionCosts && paperRiskSettings ? <CheckCircle2 className="h-3.5 w-3.5" /> : "۳"}</span>
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">هزینه و حد ریسک</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{paperExecutionCosts && paperRiskSettings ? "فرض هزینه و محدودیت ریسک ذخیره شده است." : "کارمزد و لغزش را مشخص و سقف ریسک را ذخیره کنید."}</p></div>
            </div>
          </div>
          <p className="mt-2 text-[9px] leading-5 text-slate-500">پیشنهاد شروع: پروفایل محافظه‌کار و اهرم حداکثر ۱ تا ۳ برابر. ورود خودکار به‌صورت پیش‌فرض خاموش می‌ماند.</p>
        </div>
        {paperLoading && !paperSession ? (
          <div className="mt-4 flex min-h-16 items-center justify-center"><Loader2 className="h-5 w-5 animate-spin text-[#d6ad60]" /></div>
        ) : !paperSession ? (
          <div className="mt-4 rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
            <p className="text-[11px] leading-6 text-slate-300">برای ساخت حساب آزمایشی، سرمایه فرضی موردنظر را وارد کنید. این مبلغ از کیف‌پول واقعی کسر نمی‌شود.</p>
            <div className="mt-3 flex flex-col gap-2 sm:flex-row">
              <div className="flex-1">
                <label htmlFor="paper-equity" className="mb-1 block text-[10px] text-slate-400">سرمایه اولیه (USDT)</label>
                <Input id="paper-equity" inputMode="decimal" value={paperEquity} onChange={(event) => setPaperEquity(event.target.value)} dir="ltr" className="h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" placeholder="100" />
              </div>
              <Button type="button" onClick={() => void startPaperSession()} disabled={paperLoading || !paperEquity.trim()} className="mt-auto h-10 bg-[#c6a15b] font-bold text-[#030712] hover:bg-[#d0ad6c]">
                {paperLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : null} ایجاد حساب آزمایشی
              </Button>
            </div>
            <p className="mt-2 text-[10px] text-slate-500">حساب آزمایشی مستقل از کلید API و موجودی واقعی است؛ داده‌های بازار از منبع عمومی نوبیتکس دریافت می‌شوند.</p>
          </div>
        ) : (
          <div className="mt-4 space-y-3">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {[
                { label: "سرمایه اولیه", value: paperSession.initial_equity },
                { label: "ارزش حساب", value: paperSession.current_equity },
                { label: "سود/زیان تحقق‌یافته", value: paperSession.realized_pnl },
                { label: "سود/زیان شناور", value: paperSession.unrealized_pnl },
              ].map((item) => <div key={item.label} className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3"><p className="text-[9px] text-slate-500">{item.label}</p><p className="mt-1 break-all font-mono text-xs font-bold text-white" dir="ltr">{displayAmount(item.value, 3)} USDT</p></div>)}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-[10px] text-slate-500">وضعیت: {paperSession.status === "active" ? "فعال" : "متوقف"} · شناسه #{paperSession.id}</p>
              <div className="flex gap-2">
                <Button type="button" variant="outline" onClick={() => { void loadPaperSession(); void loadPaperPositions(); void loadPaperReport(); }} disabled={paperLoading || paperPositionsLoading || paperReportLoading} className="h-9 border-white/10 text-xs text-white"><RefreshCw className="h-3.5 w-3.5" /> به‌روزرسانی</Button>
                {paperSession.status === "active" && <Button type="button" variant="destructive" onClick={() => void stopPaperSession()} disabled={paperLoading || paperPositions.some((item) => item.status === "open")} className="h-9 text-xs">توقف نشست</Button>}
              </div>
            </div>
            {paperSession.status === "active" && <p className="rounded-lg border border-amber-400/15 bg-amber-400/[0.04] p-2 text-[10px] leading-5 text-amber-100/80">{paperDailyRisk?.paper_auto_entry_enabled ? "ورود خودکار Paper با تنظیمات ذخیره‌شده فعال است؛ اجرای آن به فعال بودن worker زمان‌بندی‌شده در سرور وابسته است. هیچ سفارش واقعی ارسال نمی‌شود." : "ورود خودکار Paper غیرفعال است؛ موقعیت آزمایشی فقط با تأیید شما و پس از بررسی دوباره تحلیل، ریسک و عمق بازار ثبت می‌شود. هیچ سفارش واقعی ارسال نمی‌شود."}</p>}
            {paperSession.status === "active" && (
              <div className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div><h4 className="text-[11px] font-bold text-slate-200">مدیریت سرمایه و ریسک</h4><p className="mt-1 text-[9px] text-slate-500">سقف محصول: محافظه‌کار ۱ تا ۳x، تهاجمی ۳ تا ۵x</p><p className="mt-1 text-[9px] text-slate-500">{paperDailyRisk?.available ? `زیان امروز: ${displayAmount(paperDailyRisk.daily_loss_pct, 2)}٪` : "مبنای زیان روزانه با اجرای worker ثبت می‌شود."}</p></div>
                  {paperRiskSettings && <span className="text-[9px] text-emerald-300">ذخیره‌شده · فقط Paper</span>}
                  <Button type="button" variant="outline" onClick={() => void setPaperKillSwitch(!paperDailyRisk?.paper_kill_switch_active)} disabled={paperKillSwitchSaving} className={`h-8 border-white/10 px-2 text-[9px] ${paperDailyRisk?.paper_kill_switch_active ? "border-red-500/30 bg-red-500/10 text-red-300" : "text-slate-300"}`}>{paperDailyRisk?.paper_kill_switch_active ? "ورودها متوقف‌اند · ادامه" : "توقف ورودهای جدید"}</Button>
                  <Button type="button" variant="outline" onClick={() => void setPaperAutoEntry(!paperDailyRisk?.paper_auto_entry_enabled)} disabled={paperAutoEntrySaving || (!paperDailyRisk?.paper_auto_entry_enabled && (!connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperDailyRisk?.paper_kill_switch_active))} className={`h-8 border-white/10 px-2 text-[9px] ${paperDailyRisk?.paper_auto_entry_enabled ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300" : "text-slate-300"}`}>{paperDailyRisk?.paper_auto_entry_enabled ? "ورود خودکار فعال · توقف" : "فعال‌سازی ورود خودکار"}</Button>
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <label className="text-[9px] text-slate-400">پروفایل ریسک اجرایی
                    <select value={paperRiskDraft.risk_profile} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, risk_profile: e.target.value as PaperRiskDraft["risk_profile"], max_leverage: e.target.value === "aggressive" ? 5 : 3 }))} className="mt-1 h-9 w-full rounded-lg border border-white/10 bg-[#09131d] px-2 text-xs text-white"><option value="conservative">محافظه‌کار</option><option value="aggressive">تهاجمی</option></select>
                  </label>
                  <label className="text-[9px] text-slate-400">اهرم مجاز
                    <select value={paperRiskDraft.max_leverage} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_leverage: Number(e.target.value) }))} className="mt-1 h-9 w-full rounded-lg border border-white/10 bg-[#09131d] px-2 text-xs text-white">{(paperRiskDraft.risk_profile === "conservative" ? [1,2,3] : [3,4,5]).map((v) => <option key={v} value={v}>{v}x</option>)}</select>
                  </label>
                  <label className="text-[9px] text-slate-400">سرمایه اختصاصی (USDT)<Input value={paperRiskDraft.allocation_usdt} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, allocation_usdt: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">مارجین هر معامله (USDT)<Input value={paperRiskDraft.max_margin_per_trade_usdt} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_margin_per_trade_usdt: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">ریسک هر معامله (%)<Input value={paperRiskDraft.risk_per_trade_pct} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, risk_per_trade_pct: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">حد زیان روزانه (%)<Input value={paperRiskDraft.max_daily_loss_pct} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_daily_loss_pct: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">موقعیت هم‌زمان<Input type="number" min={1} max={10} value={paperRiskDraft.max_concurrent_positions} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_concurrent_positions: Number(e.target.value) }))} dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">سقف معاملات روزانه<Input type="number" min={1} max={20} value={paperRiskDraft.max_daily_trades} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_daily_trades: Number(e.target.value) }))} dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                </div>
                <label className="mt-3 flex items-start gap-2 rounded-lg border border-white/[0.07] bg-white/[0.02] p-2.5 text-[10px] leading-5 text-slate-300">
                  <input
                    type="checkbox"
                    checked={paperRiskDraft.move_stop_to_breakeven_after_tp1}
                    onChange={(event) => setPaperRiskDraft((value) => ({ ...value, move_stop_to_breakeven_after_tp1: event.target.checked }))}
                    className="mt-1 accent-[#d6ad60]"
                  />
                  <span>
                    پس از برداشت TP1، حد ضرر با درنظرگرفتن کارمزد رفت‌وبرگشت به نقطه سر‌به‌سر منتقل شود.
                    <span className="block text-[9px] text-slate-500">تغییر حد ضرر پس از بسته‌شدن کندل TP1 فعال می‌شود تا ترتیب درون‌کندلی حدس زده نشود.</span>
                  </span>
                </label>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2"><p className="text-[9px] text-slate-500">{paperRiskDraftDirty ? "پس از تغییر، تنظیمات را ذخیره کنید تا پیش‌نمایش فعال شود." : "ریسک هر معامله ۰٫۱ تا ۲٪ · زیان روزانه ۰٫۵ تا ۱۰٪ · حداکثر ۱۰ موقعیت"}</p><Button type="button" onClick={() => void savePaperRiskSettings()} disabled={paperRiskSaving} className="h-9 bg-[#c6a15b] text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]">{paperRiskSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null} ذخیره محدودیت‌ها</Button></div>
                {paperRiskPreview && <div className="mt-3 rounded-lg border border-sky-400/15 bg-sky-400/[0.04] p-2 text-[10px]"><p className="font-bold text-sky-200">پیش‌نمایش حجم · بدون ثبت معامله</p><div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4"><span className="text-slate-400">حجم اسمی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.notional_usdt, 3)} USDT</b></span><span className="text-slate-400">مارجین: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.margin_required_usdt, 3)} USDT</b></span><span className="text-slate-400">ریسک برآوردی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.estimated_stop_loss_usdt, 3)} USDT</b></span><span className="text-slate-400">مقدار دارایی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.quantity, 6)}</b></span></div></div>}
              </div>
            )}
            <div className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-200">فرض هزینه اجرای شبیه‌سازی</h4>
                  <p className="mt-1 text-[9px] text-slate-500">کارمزد هر سمت و لغزش خروج؛ فقط مقادیر برآوردی وارد کنید.</p>
                </div>
                {paperExecutionCosts && <span className="text-[9px] text-emerald-300">ذخیره‌شده · برآورد کاربر</span>}
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2">
                <label className="text-[9px] text-slate-400">کارمزد هر سمت (%)
                  <Input value={paperExecutionCostDraft.fee_pct} onChange={(e) => setPaperExecutionCostDraft((v) => ({ ...v, fee_pct: e.target.value }))} inputMode="decimal" dir="ltr" placeholder="مثلاً 0.1" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" />
                </label>
                <label className="text-[9px] text-slate-400">لغزش خروج (%)
                  <Input value={paperExecutionCostDraft.exit_slippage_pct} onChange={(e) => setPaperExecutionCostDraft((v) => ({ ...v, exit_slippage_pct: e.target.value }))} inputMode="decimal" dir="ltr" placeholder="مثلاً 0.05" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" />
                </label>
              </div>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <p className="max-w-2xl text-[9px] leading-5 text-amber-200/70">نرخ تمدید تعهدی فعلاً در مدل زمانی مستقل پشتیبانی نمی‌شود و صفر فرض می‌ماند؛ برای نمایش دقیق‌تر، نرخ کارمزد را از شرایط حساب خودتان وارد کنید. این تنظیمات اجرای خودکار را فعال نمی‌کند.</p>
                <Button type="button" onClick={() => void savePaperExecutionCosts()} disabled={paperExecutionCostSaving} className="h-9 bg-[#c6a15b] text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]">{paperExecutionCostSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null} ذخیره فرض هزینه‌ها</Button>
              </div>
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-2 flex items-center justify-between"><h4 className="text-[11px] font-bold text-slate-200">موقعیت‌های آزمایشی</h4><span className="text-[9px] text-slate-500">{paperPositions.length} مورد</span></div>
              {paperPositionsLoading ? <Loader2 className="h-4 w-4 animate-spin text-[#d6ad60]" /> : paperPositions.length === 0 ? <p className="text-[10px] text-slate-500">هنوز موقعیت آزمایشی ثبت نشده است.</p> : <div className="space-y-2">{paperPositions.map((item) => <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-2 last:border-0"><span className="font-mono text-xs text-white" dir="ltr">{item.symbol} · {item.side}</span><span className="text-[10px] text-slate-400">{item.status === "open" ? "باز" : "بسته"}</span><span className="font-mono text-[10px] text-white" dir="ltr">{displayAmount(item.net_equity_pnl, 3)} USDT</span>{item.status === "open" && <Button type="button" variant="destructive" onClick={() => void closePaperPosition(item)} disabled={paperCloseLoading !== null} className="h-7 px-2 text-[9px]">{paperCloseLoading === item.id ? <Loader2 className="h-3 w-3 animate-spin" /> : null} بستن آزمایشی</Button>}</div>)}</div>}
            </div>
            <div className="overflow-hidden rounded-xl border border-[#d6ad60]/20 bg-gradient-to-br from-[#101d29] via-[#0b1620] to-[#0a121b] p-3 sm:p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="h-2 w-2 rounded-full bg-[#d6ad60]" />
                    <h4 className="text-xs font-bold text-white">شفافیت مالی و دفتر هزینه‌ها</h4>
                  </div>
                  <p className="mt-1 text-[10px] leading-5 text-slate-400">شواهد ثبت‌شده و هزینه‌های دارای مرجع؛ مستقل از دفتر معاملات و بدون کسر خودکار از PnL</p>
                </div>
                <Button type="button" variant="ghost" onClick={() => void loadPaperCostEvents()} disabled={paperCostEventsLoading} className="h-7 px-2 text-[9px] text-slate-300">
                  {paperCostEventsLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />} بروزرسانی
                </Button>
              </div>
              <div className="mt-3 grid grid-cols-3 gap-2">
                <div className="rounded-lg border border-white/[0.06] bg-black/15 p-2">
                  <p className="text-[9px] text-slate-500">کل رویدادهای دریافتی</p>
                  <p className="mt-1 font-mono text-lg font-bold text-white" dir="ltr">{paperCostSummary?.returned_count ?? paperCostEvents.length}</p>
                </div>
                <div className="rounded-lg border border-white/[0.06] bg-black/15 p-2">
                  <p className="text-[9px] text-slate-500">Snapshot شواهد</p>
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
                    ? "هزینه‌های دارای مرجع ثبت شده‌اند؛ تطبیق با گردش واقعی صرافی پیش از ورود به PnL الزامی است."
                    : "هنوز هزینه‌ای با مرجع مستقل ثبت نشده؛ نرخ تمدید و سهم استخر به‌صورت تخمینی از سود کسر نمی‌شوند."}
                </p>
              </div>
              <div className="mt-3 space-y-1.5">
                {paperCostEventsLoading && paperCostEvents.length === 0
                  ? <div className="flex items-center gap-2 py-3 text-[10px] text-slate-400"><Loader2 className="h-3.5 w-3.5 animate-spin" /> دریافت دفتر مالی...</div>
                  : paperCostEvents.length === 0
                    ? <p className="rounded-lg border border-dashed border-white/10 p-3 text-[10px] text-slate-500">دفتر آماده ثبت است؛ هنوز snapshot هزینه یا رویداد مالی برای این نشست دریافت نشده است.</p>
                    : paperCostEvents.map((event) => (
                      <div key={event.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/[0.05] bg-white/[0.02] px-2.5 py-2">
                        <div className="min-w-0 flex-1">
                          <p className="text-[10px] font-semibold text-slate-200">
                            {event.event_kind === "evidence_snapshot" ? "Snapshot شواهد" : "هزینه دارای مرجع"}
                            <span className="mr-2 text-slate-400">{event.cost_type.replace(/_/g, " ")}</span>
                          </p>
                          <p className="mt-0.5 break-all text-[9px] text-slate-500">
                            {event.amount && event.currency ? <span className="font-mono text-amber-100" dir="ltr">{displayAmount(event.amount, 8)} {event.currency} · </span> : null}
                            منبع: {event.source}
                            {event.verification_reference ? ` · مرجع: ${event.verification_reference}` : ""}
                            {event.position_id ? ` · موقعیت #${event.position_id}` : ""}
                          </p>
                        </div>
                        <time className="font-mono text-[9px] text-slate-500" dir="ltr">{event.observed_at ? new Date(event.observed_at).toLocaleString("fa-IR") : "—"}</time>
                      </div>
                    ))}
              </div>
              <p className="mt-2 text-[9px] text-slate-600">این دفتر فقط خواندنی است. ثبت رویداد به‌تنهایی به معنی برداشت وجه یا تأیید نهایی صرافی نیست.</p>
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-2 flex items-center justify-between gap-2">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-200">دفتر رویدادهای ربات</h4>
                  <p className="mt-1 text-[9px] text-slate-500">ثبت زمان‌دار تصمیم‌ها و پردازش‌های شبیه‌سازی؛ به‌روزرسانی خودکار هر ۱۵ ثانیه</p>
                </div>
                <Button type="button" variant="ghost" onClick={() => void loadPaperEvents()} disabled={paperEventsLoading} className="h-7 px-2 text-[9px] text-slate-300">
                  {paperEventsLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : "بروزرسانی"}
                </Button>
              </div>
              {paperEvents.length === 0
                ? <p className="rounded-lg border border-dashed border-white/10 p-3 text-[10px] text-slate-500">هنوز رویدادی برای این نشست ثبت نشده است.</p>
                : <div className="max-h-64 space-y-1.5 overflow-y-auto">
                    {paperEvents.map((event) => {
                      const payload = event.payload || {};
                      const symbol = typeof payload.symbol === "string" ? payload.symbol : "";
                      const timeframe = typeof payload.timeframe === "string" ? payload.timeframe : "";
                      const fills = typeof payload.fill_count === "number" ? payload.fill_count : null;
                      const scanned = typeof payload.candidate_count === "number" ? payload.candidate_count : null;
                      const screenable = typeof payload.screenable_count === "number" ? payload.screenable_count : null;
                      const errorCode = typeof payload.error_code === "string" ? payload.error_code : "";
                      const activeState = typeof payload.active === "boolean" ? payload.active : null;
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
                      const title = event.event_type === "candle_update" ? "به‌روزرسانی کندل"
                        : event.event_type === "paper_entry" ? "ورود آزمایشی"
                        : event.event_type === "paper_manual_close" ? "بستن دستی آزمایشی"
                        : event.event_type === "opportunity_scan" ? "اسکن فرصت‌های بازار"
                        : event.event_type === "paper_entry_rejected" ? "ورود مسدودشده"
                        : event.event_type === "worker_error" ? "خطای پردازش پس‌زمینه"
                        : event.event_type === "worker_blocked" ? "توقف ایمن پردازش"
                        : event.event_type === "risk_settings_updated" ? "تغییر تنظیمات ریسک"
                        : event.event_type === "paper_auto_entry_toggled" ? "تغییر ورود خودکار آزمایشی"
                        : event.event_type === "paper_kill_switch_toggled" ? "تغییر کلید توقف اضطراری"
                        : event.event_type === "paper_session_started" ? "شروع نشست آزمایشی"
                        : event.event_type === "paper_session_stopped" ? "توقف نشست آزمایشی"
                        : event.event_type.replace(/_/g, " ");
                      return (
                        <div key={event.id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-lg border border-white/[0.05] bg-white/[0.02] px-2.5 py-2">
                          <div className="min-w-0 flex-1">
                            <p className="text-[10px] font-semibold text-slate-200">{title}{symbol ? <span className="mr-2 font-mono text-slate-400" dir="ltr">{symbol}</span> : null}</p>
                            <p className="mt-0.5 text-[9px] text-slate-500">{timeframe}{fills !== null ? ` · ${fills} اجرای شبیه‌سازی` : ""}{scanned !== null ? ` · ${scanned} کاندیدا، ${screenable ?? 0} قابل بررسی` : ""}{errorCode ? ` · ${errorCode}` : ""}{activeState !== null ? ` · ${activeState ? "فعال" : "غیرفعال"}` : ""}{maxPositions !== null ? ` · سقف موقعیت: ${maxPositions}` : ""}{riskProfile ? ` · ${riskProfile === "conservative" ? "محافظه‌کار" : "تهاجمی"}` : ""}{allocation ? ` · تخصیص: ${allocation} USDT` : ""}{leverageCap !== null ? ` · اهرم: ${leverageCap}x` : ""}{breakevenPreference !== null ? ` · سر‌به‌سر پس از TP1: ${breakevenPreference ? "روشن" : "خاموش"}` : ""}{riskPerTrade ? ` · ریسک معامله: ${riskPerTrade}%` : ""}{stopLoss ? ` · حد ضرر: ${stopLoss}` : ""}{breakevenActivated ? " · انتقال حد ضرر به سر‌به‌سر فعال شد" : ""}{blockedReasons.length ? ` · ${blockedReasons.join("، ")}` : ""}{event.position_id ? ` · موقعیت #${event.position_id}` : ""}</p>
                          </div>
                          <time className="font-mono text-[9px] text-slate-500" dir="ltr">{event.created_at ? new Date(event.created_at).toLocaleString("fa-IR") : "—"}</time>
                        </div>
                      );
                    })}
                  </div>}
            </div>
            <div className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-200">فرصت‌های تحلیلی بازار تعهدی</h4>
                  <p className="mt-1 text-[10px] text-slate-500">بررسی ۶ نماد USDT در تایم‌فریم‌های ۱۵ دقیقه و ۱ ساعت؛ ورود فقط با تأیید شما و صرفاً در شبیه‌سازی</p>
                </div>
                <Button type="button" onClick={() => void loadPaperOpportunities()} disabled={paperOpportunityLoading || paperSession.status !== "active"} variant="outline" className="h-8 border-white/10 text-[11px] text-white">
                  {paperOpportunityLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                  بررسی فرصت‌ها
                </Button>
              </div>
              {paperOpportunities ? (
                <>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-center sm:grid-cols-4">
                    <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-[10px] text-slate-500">تایم‌فریم بررسی‌شده</p><p className="mt-1 font-mono text-sm text-white">{paperOpportunities.analysis_attempt_count}</p></div>
                    <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-[10px] text-slate-500">سیگنال تولیدشده</p><p className="mt-1 font-mono text-sm text-white">{paperOpportunities.candidate_count}</p></div>
                    <div className="rounded-lg border border-emerald-500/10 p-2"><p className="text-[10px] text-slate-500">قابل بررسی</p><p className="mt-1 font-mono text-sm text-emerald-300">{paperOpportunities.screenable_count}</p></div>
                    <div className="rounded-lg border border-amber-500/10 p-2"><p className="text-[10px] text-slate-500">نیازمند اصلاح داده</p><p className="mt-1 font-mono text-sm text-amber-200">{paperOpportunities.blocked_count}</p></div>
                  </div>
                  <p className="mt-2 text-[11px] leading-5 text-slate-400">
                    تنظیمات واقعی اسکن: <b className="font-mono text-white" dir="ltr">{paperOpportunities.analysis_configuration.requested_source} · {paperOpportunities.analysis_configuration.market_type} · {paperOpportunities.analysis_configuration.risk_profile} · {paperOpportunities.analysis_configuration.strategy}</b>
                  </p>
                  <p className="mt-1 text-[11px] leading-5 text-slate-400">
                    مرجع آماری: <b className="text-white">{paperOpportunities.historical_benchmark_source === "production_server" ? "گزارش تجمیعی سرور تریدمون" : paperOpportunities.historical_benchmark_source === "local_fallback" ? "سرور در دسترس نبود؛ داده محلی" : "داده محلی"}</b>
                    {" · "}نمونه: <b className="font-mono text-white" dir="ltr">{paperOpportunities.historical_sample_size} / {paperOpportunities.historical_requested_sample_size}</b>
                    {" · "}این آمار فقط برای رتبه‌بندی است و شرط اجباری تولید فرصت یا تضمین سود نیست.
                    {paperOpportunities.cached ? " · نتیجه بازیابی‌شده از اسکن اخیر" : ""}
                  </p>
                  {paperOpportunities.ranked_candidates.length ? (
                    <div className="mt-3 space-y-2">
                      {paperOpportunities.ranked_candidates.map((item) => (
                        <div key={`${item.ticker}-${item.timeframe}`} className="rounded-lg border border-emerald-500/10 bg-emerald-500/[0.03] p-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-mono text-xs font-bold text-white" dir="ltr">{item.market_symbol || item.ticker}</span>
                            <span className="text-[10px] text-slate-400">{item.timeframe} · {item.direction === "long" ? "خرید" : "فروش"}</span>
                            <span className="text-[10px] text-emerald-300">امتیاز رتبه‌بندی {item.screening_score ?? "—"}</span>
                          </div>
                          <div className="mt-2 flex flex-wrap justify-end gap-2">
                            <Button type="button" variant="outline" onClick={() => void previewPaperOpportunity(item)} disabled={!paperRiskSettings || paperRiskDraftDirty || paperRiskPreviewLoading !== null} className="h-7 border-white/10 px-2 text-[10px] text-slate-200">{paperRiskPreviewLoading === `${item.market_symbol}-${item.timeframe}` ? <Loader2 className="h-3 w-3 animate-spin" /> : null} محاسبه حجم با مدیریت ریسک</Button>
                            <Button type="button" onClick={() => void openPaperOpportunity(item)} disabled={!connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperEntryLoading !== null} className="h-7 bg-[#c6a15b] px-2 text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]">{paperEntryLoading === `${item.market_symbol}-${item.timeframe}` ? <Loader2 className="h-3 w-3 animate-spin" /> : null} ثبت موقعیت آزمایشی</Button>
                          </div>
                          {paperRiskPreview?.key === `${item.market_symbol}-${item.timeframe}` && <p className="mt-1 text-right text-[10px] text-sky-200">پیش‌نمایش حجم در بخش مدیریت سرمایه نمایش داده شده است.</p>}
                          <div className="mt-2 grid grid-cols-2 gap-2 text-[10px] sm:grid-cols-4">
                            <span className="text-slate-400">اطمینان: <b className="text-white">{item.confidence}٪</b></span>
                            <span className="text-slate-400">RR خالص: <b className="text-white">{displayAmount(String(item.rr_net), 2)}</b></span>
                            <span className="text-slate-400">ورود تحلیلی: <b className="font-mono text-white" dir="ltr">{displayAmount(String(item.price), 3)}</b></span>
                            <span className="text-slate-400">{item.historical_evidence.match_level === "unavailable" ? "شواهد تاریخی هم‌گروه: در دسترس نیست" : <>نتایج قطعی: <b className="text-white">{item.historical_evidence.decided} از {item.historical_evidence.signals}</b> · داده خالص معتبر: <b className="text-white">{item.historical_evidence.realized_net_r_sample}</b> · {item.historical_evidence.sample_sufficient ? "نمونه کافی" : "نمونه محدود"}</>}</span>
                          </div>
                          <p className="mt-1 text-[10px] text-slate-500">
                            سطح تطبیق سابقه: {historicalMatchLabel(item.historical_evidence.match_level)} · برد از کل سیگنال‌ها: {item.historical_evidence.signal_success_rate_pct === null ? "—" : `${displayAmount(String(item.historical_evidence.signal_success_rate_pct), 1)}٪`} · برد در نتایج قطعی: {item.historical_evidence.win_rate_pct === null ? "—" : `${displayAmount(String(item.historical_evidence.win_rate_pct), 1)}٪`} · {item.regime === "range" ? "بازار رنج" : item.regime === "trend" ? "بازار روندی" : item.regime}
                            {" · "}{item.strategy === "swing" ? "سوئینگ" : item.strategy}
                            {" · "}{item.risk_profile === "conservative" ? "ریسک محافظه‌کار" : "ریسک تهاجمی"}
                            {" · "}R:R برنامه‌ریزی‌شده: {item.historical_evidence.avg_planned_rr_net === null ? "—" : displayAmount(String(item.historical_evidence.avg_planned_rr_net), 2)}
                            {" · "}امید R پس از کارمزد رفت‌وبرگشت: {item.historical_evidence.net_expectancy_r === null ? "—" : `${displayAmount(String(item.historical_evidence.net_expectancy_r), 2)}R`}
                            {" · "}PF: {item.historical_evidence.profit_factor === null ? "—" : displayAmount(String(item.historical_evidence.profit_factor), 2)}
                            {" · "}افت سرمایه تاریخی: {item.historical_evidence.max_drawdown_r === null ? "—" : `${displayAmount(String(item.historical_evidence.max_drawdown_r), 2)}R`}
                          </p>
                        </div>
                      ))}
                    </div>
                  ) : <p className="mt-3 text-[11px] text-slate-500">{paperOpportunities.candidate_count === 0 ? "در این اسکن هیچ سیگنال قابل‌قبولی از تحلیل‌گر دریافت نشد؛ علت هر بررسی در گزارش زیر آمده است." : "سیگنال‌های تولیدشده اطلاعات پایه‌ی لازم برای ارزیابی نهایی را نداشتند؛ سابقه تاریخی به‌تنهایی مانع نیست."}</p>}
                  {paperOpportunities.blocked_candidates.length > 0 && (
                    <div className="mt-3 rounded-lg border border-amber-500/10 bg-amber-500/[0.025] p-2">
                      <p className="mb-2 text-[10px] font-bold text-amber-100/80">دلایل نیاز به تکمیل اطلاعات فرصت</p>
                      <div className="max-h-44 space-y-2 overflow-y-auto">
                        {paperOpportunities.blocked_candidates.map((item) => (
                          <div key={`${item.market_symbol}-${item.timeframe}`} className="border-b border-white/[0.05] pb-2 last:border-0 last:pb-0">
                            <p className="font-mono text-[10px] text-slate-300" dir="ltr">{item.market_symbol || item.ticker} · {item.timeframe}</p>
                            <p className="mt-1 text-[10px] leading-5 text-amber-100/70">{(item.screening_reasons || []).map(screeningReasonLabel).join("، ") || "از فیلتر نهایی عبور نکرد"}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                  {paperOpportunities.analysis_diagnostics.length > 0 && (
                    <div className="mt-3 rounded-lg border border-white/[0.07] bg-black/10 p-2">
                      <div className="mb-2 flex items-center justify-between gap-2">
                        <p className="text-[10px] font-bold text-slate-300">گزارش تشخیصی تحلیل</p>
                        <span className="text-[10px] text-slate-500">{paperOpportunities.analysis_diagnostics.length} مورد از {paperOpportunities.analysis_attempt_count} بررسی</span>
                      </div>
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
                    </div>
                  )}
                  <p className="mt-2 text-[10px] leading-5 text-amber-200/70">رتبه فقط شاخص غربال‌گری است، نه احتمال سود یا تضمین بازدهی. با انتخاب «ثبت موقعیت آزمایشی»، تحلیل، محدودیت حساب، عمق بازار و ریسک دوباره بررسی می‌شود؛ هیچ سفارش واقعی ارسال نمی‌شود.</p>
                  {paperOpportunities.analysis_errors.length > 0 && <p className="mt-1 text-[10px] text-slate-500">خطای کلی تحلیل: {paperOpportunities.analysis_errors.map((item) => item.symbol).join("، ")}</p>}
                </>
              ) : <p className="mt-3 text-[11px] text-slate-500">برای مشاهده فرصت‌های غربال‌شده، دکمه بررسی فرصت‌ها را بزنید.</p>}
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-3 flex items-center justify-between gap-2">
                <h4 className="text-[11px] font-bold text-slate-200">گزارش عملکرد شبیه‌سازی</h4>
                {paperReportLoading && <Loader2 className="h-3.5 w-3.5 animate-spin text-[#d6ad60]" />}
              </div>
              {paperReport ? (
                <>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {[
                      { label: "معاملات بسته‌شده", value: String(paperReport.closed_trades) },
                      { label: "نرخ برد", value: paperReport.win_rate_pct === null ? "—" : `${displayAmount(paperReport.win_rate_pct, 2)}٪` },
                      { label: "Profit Factor", value: paperReport.profit_factor === null ? "—" : displayAmount(paperReport.profit_factor, 4) },
                      { label: "حداکثر افت سرمایه", value: `${displayAmount(paperReport.max_drawdown_usdt, 3)} USDT` },
                    ].map((item) => <div key={item.label} className="rounded-lg border border-white/[0.06] p-2"><p className="text-[9px] text-slate-500">{item.label}</p><p className="mt-1 font-mono text-xs font-bold text-white" dir="ltr">{item.value}</p></div>)}
                  </div>
                  <div className="mt-2 grid grid-cols-2 gap-2 text-[10px]">
                    <p className="text-slate-400">امید ریاضی هر معامله: <b className="font-mono text-white" dir="ltr">{paperReport.expectancy_per_closed_trade === null ? "—" : `${displayAmount(paperReport.expectancy_per_closed_trade, 4)} USDT`}</b></p>
                    <p className="text-slate-400">کارمزد ثبت‌شده: <b className="font-mono text-white" dir="ltr">{displayAmount(paperReport.simulated_fill_fees, 4)} USDT</b></p>
                  </div>
                  <p className="mt-2 text-[9px] leading-5 text-amber-200/70">افت سرمایه فعلاً از معاملات بسته‌شده بازسازی می‌شود و هنوز نمودار افت لحظه‌ای درون معامله نیست؛ نتایج صرفاً شبیه‌سازی‌اند.</p>
                </>
              ) : <p className="text-[10px] text-slate-500">گزارش پس از ثبت معاملات آزمایشی محاسبه می‌شود.</p>}
            </div>
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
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
            disabled={!connection?.connected || marketLoading}
            variant="outline"
            className="h-9 shrink-0 border-white/10 text-xs text-white hover:bg-white/5"
          >
            {marketLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            بررسی بازارها
          </Button>
        </div>

        {!connection?.connected ? (
          <p className="mt-3 rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-500">
            برای بررسی محدودیت حساب، ابتدا نوبیتکس را متصل کنید.
          </p>
        ) : marginMarkets.length === 0 ? (
          <p className="mt-3 rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-500">
            {marketLoading ? "در حال دریافت وضعیت بازارها و محدودیت حساب..." : "برای دریافت وضعیت نمادهای منتخب، دکمه بررسی بازارها را بزنید."}
          </p>
        ) : (
          <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {marginMarkets.map((market) => {
              const sides = market.user_tradeable_sides || [];
              const status = !market.market_supported
                ? "در فهرست بازارهای تعهدی نیست"
                : !market.public_market_gate_passed
                ? "بازار یا ظرفیت استخر در دسترس نیست"
                : market.delegation_status === "read_failed"
                ? "محدودیت حساب دریافت نشد"
                : market.user_delegation_verified && market.user_tradeable
                ? "در این حساب قابل‌دسترسی"
                : market.user_delegation_verified
                ? "ظرفیت این حساب کافی نیست"
                : "محدودیت حساب تأیید نشده";
              return (
                <div key={market.symbol} className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-white" dir="ltr">{market.symbol}</span>
                    <span className={`rounded-full px-2 py-1 text-[9px] font-bold ${market.user_tradeable ? "bg-emerald-500/10 text-emerald-300" : "bg-white/[0.05] text-slate-400"}`}>
                      {market.user_tradeable ? "دسترسی حساب تأیید شد" : "غیرفعال"}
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
                    {market.pool_status === "exhausted"
                      ? "ظرفیت استخر تمام شده؛ هزینه تمدید ممکن است اعمال شود."
                      : market.pool_status === "active"
                      ? "ظرفیت استخر باقی است؛ تمدید ممکن است رایگان باشد."
                      : "وضعیت ظرفیت استخر برای محاسبه هزینه قطعی نیست."}
                  </p>
                  <p className="mt-2 text-[9px] text-slate-600">مجوز اجرای ربات: غیرفعال</p>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-amber-400/15 bg-amber-400/[0.04] p-3 text-[10px] leading-6 text-amber-100/80">
        <p className="font-bold text-amber-200">محدودیت‌های این مرحله</p>
        <ul className="mt-1 list-inside list-disc space-y-0.5">
          <li>این صفحه فقط وضعیت اتصال و موجودی را نمایش می‌دهد.</li>
          <li>هیچ سفارش معاملاتی، انتقال داخلی یا برداشت وجه از این صفحه انجام نمی‌شود.</li>
          <li>برای امنیت حساب، مجوزهای TRADE و WITHDRAW را روی کلید API فعال نکنید.</li>
        </ul>
      </div>
    </section>
  );
}

function BotIcon() {
  return <Wallet className="h-5 w-5" />;
};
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
    nobitex_ed25519_private_key_must_be_32_bytes: "طول کلید خصوصی با قالب Ed25519 سازگار نیست.",
    nobitex_request_timeout: "پاسخ نوبیتکس در زمان مقرر دریافت نشد.",
    nobitex_network_error: "ارتباط با نوبیتکس برقرار نشد.",
    nobitex_invalid_json_response: "پاسخ دریافتی از نوبیتکس معتبر نیست.",
    invalid_permissions: "مجوز انتخاب‌شده معتبر نیست.",
    read_permission_required: "کلید API باید مجوز فقط‌خواندنی READ داشته باشد.",
    unsupported_permission_requested: "در این مرحله فقط مجوز READ پشتیبانی می‌شود.",
    credential_encryption_not_configured: "رمزنگاری امن در سرور هنوز پیکربندی نشده است.",
    credential_encryption_unavailable: "سرویس رمزنگاری موقتاً در دسترس نیست.",
    nobitex_key_verification_failed: "اعتبارسنجی کلید نوبیتکس ناموفق بود.",
    nobitex_request_rejected: "نوبیتکس درخواست را نپذیرفت؛ کلید و دسترسی آن را بررسی کنید.",
    paper_candidate_not_available: "تحلیل تازه برای این نماد و تایم‌فریم سیگنال معتبر ارائه نکرد.",
    paper_market_not_publicly_available: "بازار تعهدی یا ظرفیت استخر این نماد در حال حاضر در دسترس نیست.",
    paper_orderbook_snapshot_stale: "عمق بازار به‌اندازه کافی تازه نیست؛ دوباره تلاش کنید.",
    insufficient_orderbook_depth: "عمق سفارش‌های موجود برای حجم محاسبه‌شده کافی نیست.",
    paper_execution_cost_profile_required: "ابتدا فرض کارمزد و لغزش را در بخش هزینه شبیه‌سازی ذخیره کنید.",
    paper_risk_settings_required: "ابتدا محدودیت‌های مدیریت ریسک را ذخیره کنید.",
    paper_entry_kill_switch_active: "کلید توقف ورودهای آزمایشی فعال است.",
    paper_position_already_open: "برای این نماد یک موقعیت آزمایشی باز دارید؛ ابتدا همان موقعیت را ببندید.",
    paper_position_not_open: "این موقعیت قبلاً بسته شده یا دیگر باز نیست.",
    paper_close_orderbook_depth_unavailable: "برای بستن موقعیت، عمق سفارش کافی در دسترس نیست.",

  };
  if (code.startsWith("paper_entry_blocked:")) {
    return "ورود آزمایشی به‌دلیل عبور نکردن از کنترل‌های ریسک مسدود شد: " + code.slice("paper_entry_blocked:".length);
  }
  if (code.startsWith("تعداد درخواست زیاد است")) {
    return `${code}؛ برای اسکن بعدی تا پایان زمان اعلام‌شده صبر کنید.`;
  }
  return messages[code] || "عملیات انجام نشد. اطلاعات اتصال و دسترسی API را بررسی کنید.";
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
    historical_profit_factor_unavailable: "Profit Factor تاریخی موجود نیست",
    historical_profit_factor_below_threshold: "Profit Factor تاریخی کمتر از ۱ است",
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
          <p className="text-[9px] text-slate-500 sm:text-[10px]">موجودی آزاد</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-white sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_active_balance ?? wallet.active_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
        <div className="min-w-0 border-x border-white/[0.07] px-1">
          <p className="text-[9px] text-slate-500 sm:text-[10px]">مسدود</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-slate-300 sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_blocked_balance ?? wallet.blocked_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
        <div className="min-w-0">
          <p className="text-[9px] text-slate-500 sm:text-[10px]">کل موجودی</p>
          <p className="mt-1 break-all text-[11px] font-semibold text-[#e2c17e] sm:text-xs" dir="ltr">
            {displayAmount(wallet.display_total_balance ?? wallet.total_balance, wallet.currency === "RLS" ? 0 : 3)}
          </p>
        </div>
      </div>
      <div className="mt-3 flex items-center justify-between border-t border-white/[0.07] pt-2">
        <span className="text-[10px] text-slate-500">ارزش تقریبی به تومان</span>
        <span className="text-xs font-black text-[#e2c17e]" dir="ltr">{displayAmount(wallet.value_toman, 0)} تومان</span>
      </div>
    </div>
  );
}

export function TradingBotPanel() {
  const [connection, setConnection] = useState<Connection | null>(null);
  const [wallets, setWallets] = useState<WalletRow[]>([]);
  const [walletTotals, setWalletTotals] = useState<WalletTotals | null>(null);
  const [accountValueChange, setAccountValueChange] = useState<AccountValueChange | null>(null);
  const [marginMarkets, setMarginMarkets] = useState<MarginMarketRow[]>([]);
  const [positions, setPositions] = useState<MarginPositionRow[]>([]);
  const [positionsLoading, setPositionsLoading] = useState(false);
  const [paperSession, setPaperSession] = useState<PaperSession | null>(null);
  const [paperPositions, setPaperPositions] = useState<PaperPositionRow[]>([]);
  const [paperEvents, setPaperEvents] = useState<PaperEventRow[]>([]);
  const [paperCostEvents, setPaperCostEvents] = useState<PaperCostLedgerEvent[]>([]);
  const [paperCostSummary, setPaperCostSummary] = useState<PaperCostLedgerSummary | null>(null);
  const [paperCostEventsLoading, setPaperCostEventsLoading] = useState(false);
  const [paperEventsLoading, setPaperEventsLoading] = useState(false);
  const [paperReport, setPaperReport] = useState<PaperReport | null>(null);
  const [paperOpportunities, setPaperOpportunities] = useState<PaperOpportunityResult | null>(null);
  const [paperOpportunityLoading, setPaperOpportunityLoading] = useState(false);
  const paperOpportunityRequest = useRef(false);
  const [paperReportLoading, setPaperReportLoading] = useState(false);
  const [paperEquity, setPaperEquity] = useState("100");
  const [paperLoading, setPaperLoading] = useState(false);
  const [paperPositionsLoading, setPaperPositionsLoading] = useState(false);
  const [paperExecutionCosts, setPaperExecutionCosts] = useState<PaperExecutionCosts | null>(null);
  const [paperExecutionCostDraft, setPaperExecutionCostDraft] = useState<PaperExecutionCostDraft>({ fee_pct: "", exit_slippage_pct: "" });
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
  const [paperRiskSettingsPersisted, setPaperRiskSettingsPersisted] = useState(false);
  const [paperRiskDraft, setPaperRiskDraft] = useState<PaperRiskDraft>({
    risk_profile: "aggressive", allocation_usdt: "100", max_margin_per_trade_usdt: "25",
    risk_per_trade_pct: "1", max_daily_loss_pct: "3", max_concurrent_positions: 2,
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
      setAccountValueChange(payload.account_value_change_today && typeof payload.account_value_change_today === "object" ? payload.account_value_change_today as AccountValueChange : null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موجودی کیف‌پول‌ها انجام نشد.");
    } finally {
      setWalletLoading(false);
    }
  }, [token, authHeaders]);

  const loadTransferHistory = useCallback(async () => {
    if (!token || !connection?.connected || !connection.permissions?.includes("WALLET_TRANSFER")) {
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
  }, [token, authHeaders, connection?.connected, connection?.permissions?.join(",")]);

  const loadPositions = useCallback(async () => {
    if (!token) return;
    setPositionsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/account/positions`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPositions(Array.isArray(payload.positions) ? payload.positions : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موقعیت‌های باز انجام نشد.");
    } finally { setPositionsLoading(false); }
  }, [token, authHeaders]);



  const loadPaperSession = useCallback(async () => {
    if (!token) return;
    setPaperLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/session`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperSession(payload.session && typeof payload.session === "object" ? payload.session as PaperSession : null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت حساب آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  }, [token, authHeaders]);

  const loadPaperRiskSettings = useCallback(async () => {
    if (!token || !paperSession || paperSession.status !== "active") return;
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
  }, [token, authHeaders, paperSession?.id, paperSession?.status]);

  const loadPaperDailyRisk = useCallback(async () => {
    if (!token || !paperSession) return;
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/risk-status?session_id=${paperSession.id}`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperDailyRisk(payload.daily_risk as PaperDailyRiskStatus);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت ریسک روزانه انجام نشد.");
    }
  }, [token, authHeaders, paperSession?.id]);

  const setPaperAutoEntry = async (active: boolean) => {
    if (!token || !paperSession || paperSession.status !== "active" || paperAutoEntrySaving) return;
    if (active && (!connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperDailyRisk?.paper_kill_switch_active)) {
      setError("برای فعال‌سازی ورود خودکار، اتصال READ، تنظیمات ریسک و فرض هزینه ذخیره‌شده لازم است و کلید توقف باید خاموش باشد.");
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
        ? "ورود خودکار Paper فعال شد؛ اجرای آن به فعال بودن هر دو worker ورود خودکار و مدیریت موقعیت نیاز دارد؛ هیچ سفارش واقعی ثبت نمی‌شود."
        : "ورود خودکار Paper غیرفعال شد؛ مدیریت موقعیت‌های باز ادامه دارد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "تغییر وضعیت ورود خودکار انجام نشد.");
    } finally {
      setPaperAutoEntrySaving(false);
    }
  };

  const setPaperKillSwitch = async (active: boolean) => {
    if (!token || !paperSession || paperSession.status !== "active" || paperKillSwitchSaving) return;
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
    if (!token || !paperSession || paperSession.status !== "active") return;
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/execution-costs`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const costs = payload.execution_costs as PaperExecutionCosts | null;
      setPaperExecutionCosts(costs);
      setPaperExecutionCostDraft(costs ? {
        fee_pct: (Number(costs.fee_rate) * 100).toString(),
        exit_slippage_pct: (Number(costs.exit_slippage_rate) * 100).toString(),
      } : { fee_pct: "", exit_slippage_pct: "" });
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت فرض هزینه اجرا انجام نشد.");
    }
  }, [token, authHeaders, paperSession?.id, paperSession?.status]);

  const savePaperExecutionCosts = async () => {
    if (!token || !paperSession || paperSession.status !== "active" || paperExecutionCostSaving) return;
    const feePct = normalizeRatePercent(paperExecutionCostDraft.fee_pct, 10);
    const exitPct = normalizeRatePercent(paperExecutionCostDraft.exit_slippage_pct, 5);
    if (feePct === null || exitPct === null) {
      setError("نرخ کارمزد باید بین صفر تا ۱۰٪ و لغزش خروج بین صفر تا ۵٪ باشد.");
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
      setNotice("فرض هزینه‌های شبیه‌سازی ذخیره شد؛ این مقادیر نرخ برآوردی شما هستند، نه نرخ تأییدشده صرافی.");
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
        body: JSON.stringify(paperRiskDraft), cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperRiskSettings(payload.risk_settings as PaperRiskSettings);
      setPaperRiskSettingsPersisted(true);
      setNotice("محدودیت‌های مدیریت ریسک حساب آزمایشی ذخیره شد؛ اجرای خودکار همچنان غیرفعال است.");
      setPaperRiskPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "ذخیره تنظیمات ریسک انجام نشد.");
    } finally { setPaperRiskSaving(false); }
  };

  const closePaperPosition = async (item: PaperPositionRow) => {
    if (!token || !paperSession || paperSession.status !== "active" || item.status !== "open" || paperCloseLoading !== null) return;
    if (paperCloseRequests.current.has(item.id)) return;
    const confirmed = window.confirm(
      `بستن موقعیت آزمایشی ${item.symbol}؟\n\nاین عملیات فقط در دفتر شبیه‌سازی ثبت می‌شود و هیچ سفارش واقعی به نوبیتکس ارسال نمی‌کند. اگر عمق بازار کافی نباشد، فقط بخش قابل اجرا بسته می‌شود.`
    );
    if (!confirmed) return;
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

  const openPaperOpportunity = async (item: PaperOpportunity) => {
    if (!token || !paperSession || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperEntryLoading) return;
    if (!connection?.connected) {
      setError("برای کنترل محدودیت حساب، ابتدا اتصال READ نوبیتکس را برقرار کنید.");
      return;
    }
    const key = `${item.market_symbol}-${item.timeframe}`;
    if (paperEntryRequests.current.has(key)) return;
    const confirmed = window.confirm(
      `ثبت موقعیت آزمایشی ${item.market_symbol} در تایم‌فریم ${item.timeframe} با اهرم ${paperRiskSettings.max_leverage}x؟\n\nاین عملیات فقط در حساب شبیه‌سازی انجام می‌شود و هیچ سفارش یا انتقال وجه واقعی به نوبیتکس ارسال نمی‌کند.`
    );
    if (!confirmed) return;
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
      setNotice(payload.duplicate
        ? "این درخواست قبلاً ثبت شده است؛ موقعیت تکراری ساخته نشد."
        : "موقعیت آزمایشی پس از بررسی مجدد تحلیل، ریسک و عمق بازار ثبت شد؛ هیچ سفارش واقعی ارسال نشد.");
      await Promise.all([loadPaperSession(), loadPaperPositions(), loadPaperEvents(), loadPaperReport(), loadPaperDailyRisk()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "ثبت موقعیت آزمایشی انجام نشد.");
    } finally {
      paperEntryRequests.current.delete(key);
      setPaperEntryLoading(null);
    }
  };

  const previewPaperOpportunity = async (item: PaperOpportunity) => {
    if (!token || !paperSession || !paperRiskSettings || paperRiskPreviewLoading) return;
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
      setPaperRiskPreview({ key, data: payload.preview as PaperRiskPreview });
    } catch (err) {
      setError(err instanceof Error ? err.message : "محاسبه حجم آزمایشی انجام نشد.");
    } finally { setPaperRiskPreviewLoading(null); }
  };

  const loadPaperPositions = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperPositionsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/positions?session_id=${paperSession.id}&limit=50`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperPositions(Array.isArray(payload.positions) ? payload.positions : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت موقعیت‌های آزمایشی انجام نشد.");
    } finally {
      setPaperPositionsLoading(false);
    }
  }, [token, authHeaders, paperSession]);

  const loadPaperEvents = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperEventsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/events?session_id=${paperSession.id}&limit=30`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPaperEvents(Array.isArray(payload.events) ? payload.events as PaperEventRow[] : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت رویدادهای ربات انجام نشد.");
    } finally {
      setPaperEventsLoading(false);
    }
  }, [token, authHeaders, paperSession]);

  const loadPaperCostEvents = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperCostEventsLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/cost-events?session_id=${paperSession.id}&limit=50`, {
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
  }, [token, authHeaders, paperSession]);

  const loadPaperReport = useCallback(async () => {
    if (!token || !paperSession) return;
    setPaperReportLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/report?session_id=${paperSession.id}`, {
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
  }, [token, authHeaders, paperSession]);

  const startPaperSession = async () => {
    if (!token) return;
    const amount = normalizeUsdtAmount(paperEquity);
    if (!amount) {
      setError("سرمایه آزمایشی باید یک عدد مثبت به USDT باشد.");
      return;
    }
    setPaperLoading(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/session`, {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ initial_equity: amount, equity_currency: "USDT" }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail === "active_paper_session_exists" ? "یک نشست آزمایشی فعال دارید." : errorText(payload.detail));
      setPaperSession(payload.session as PaperSession);
      setPaperPositions([]);
      setNotice("حساب آزمایشی ایجاد شد؛ هنوز پردازش خودکار معاملات فعال نشده است.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "ایجاد حساب آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  };

  const stopPaperSession = async () => {
    if (!token || !paperSession || paperSession.status !== "active") return;
    if (!window.confirm("نشست آزمایشی متوقف شود؟")) return;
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
      setNotice("نشست آزمایشی متوقف شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "توقف نشست آزمایشی انجام نشد.");
    } finally {
      setPaperLoading(false);
    }
  };

  const loadPaperOpportunities = async () => {
    if (!token || !paperSession || paperSession.status !== "active" || paperOpportunityRequest.current) return;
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
      if (!current?.connected) { setWallets([]); setWalletTotals(null); setAccountValueChange(null); }
    } catch (err) {
      setError(err instanceof Error ? err.message : "دریافت وضعیت اتصال انجام نشد.");
    } finally {
      setLoading(false);
    }
  }, [token, authHeaders]);

  useEffect(() => {
    void loadConnection();
    void loadPaperSession();
  }, [loadConnection, loadPaperSession]);

  useEffect(() => {
    if (paperSession) {
      void loadPaperPositions();
      void loadPaperEvents();
      void loadPaperCostEvents();
      void loadPaperReport();
      void loadPaperRiskSettings();
      void loadPaperExecutionCosts();
      void loadPaperDailyRisk();
    } else {
      setPaperPositions([]);
      setPaperReport(null);
      setPaperRiskSettings(null);
      setPaperExecutionCosts(null);
      setPaperDailyRisk(null);
      setPaperExecutionCostDraft({ fee_pct: "", exit_slippage_pct: "" });
      setPaperRiskSettingsPersisted(false);
      setPaperRiskPreview(null);
    }
  }, [paperSession?.id, loadPaperPositions, loadPaperEvents, loadPaperCostEvents, loadPaperReport, loadPaperRiskSettings, loadPaperExecutionCosts, loadPaperDailyRisk]);

  useEffect(() => {
    if (!paperSession) {
      setPaperEvents([]);
      return;
    }
    const timer = window.setInterval(() => { void loadPaperEvents(); void loadPaperCostEvents(); }, 15000);
    return () => window.clearInterval(timer);
  }, [paperSession?.id, loadPaperEvents, loadPaperCostEvents]);

  useEffect(() => {
    if (connection?.connected) void loadWallets();
  }, [connection?.connected, loadWallets]);

  useEffect(() => {
    if (!connection?.connected) return;
    void loadPositions();
  }, [connection?.connected, loadPositions]);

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
      setConnection(payload.connection as Connection);
      setPublicKey("");
      setWallets([]);
      setWalletTotals(null);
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

  const handleDisconnect = async () => {
    if (!token || !window.confirm("اتصال نوبیتکس قطع شود؟ کلید ذخیره‌شده در تریدمون پاک خواهد شد.")) return;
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
      setMarginMarkets([]);
      setPrivateKey("");
      setPublicKey("");
      setNotice("اتصال قطع شد و اطلاعات کلید از رکورد فعال پاک شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "قطع اتصال انجام نشد.");
    } finally {
      setDisconnecting(false);
    }
  };

  const handleWalletTransfer = async () => {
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
          void loadTransferHistory();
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
      await Promise.all([loadTransferHistory(), loadWallets()]);
    } catch (err) {
      // A browser/network failure after dispatch is ambiguous: retain the same
      // idempotency key and block new transfers until history is reconciled.
      setTransferPendingReconciliation(true);
      setNotice("ارتباط هنگام انتقال قطع شد؛ نتیجه نامشخص است. درخواست را دوباره ارسال نکنید و موجودی/تاریخچه را بررسی کنید.");
      void loadTransferHistory();
    } finally {
      setTransferLoading(false);
    }
  };

  useEffect(() => {
    if (connection?.connected && connection.permissions?.includes("WALLET_TRANSFER")) {
      void loadTransferHistory();
    } else {
      setTransferHistory([]);
      setTransferPendingReconciliation(false);
      setTransferIdempotencyKey(null);
    }
  }, [connection?.connected, connection?.permissions?.join(","), loadTransferHistory]);

  const groupedWallets = useMemo(() => ({
    spot: wallets.filter((wallet) => wallet.type === "spot"),
    margin: wallets.filter((wallet) => wallet.type === "margin"),
  }), [wallets]);

  return (
    <section data-trading-bot="true" className="tm-bot-shell space-y-4 sm:space-y-5" dir="rtl">
      <div className="relative overflow-hidden rounded-2xl border border-[#d6ad60]/20 bg-[#101d28] p-4 sm:p-6">
        <div className="pointer-events-none absolute -left-12 -top-16 h-44 w-44 rounded-full border border-[#d6ad60]/10" />
        <div className="relative flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-[#d6ad60]/25 bg-[#d6ad60]/10 text-[#e2c17e]">
            <BotIcon />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-black text-white sm:text-lg">ربات معامله‌گر تریدمون</h2>
              <span className="rounded-full border border-sky-400/20 bg-sky-400/10 px-2 py-1 text-[9px] font-bold text-sky-300">مرحله اتصال امن</span>
            </div>
            <p className="mt-2 max-w-3xl text-[11px] leading-6 text-slate-300 sm:text-xs">
              در این مرحله اتصال READ و مشاهده کیف‌پول‌های اسپات و تعهدی فعال است. انتقال داخلی بین همین دو کیف‌پول پس از تأیید testnet و کنترل‌های ایمنی فعال می‌شود؛ برداشت خارجی و ثبت سفارش فعلاً غیرفعال‌اند.
            </p>
          </div>
        </div>
      </div>

      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-red-500/20 bg-red-500/[0.07] p-3 text-xs leading-6 text-red-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
          <span>{error}</span>
        </div>
      )}
      {notice && (
        <div role="status" className="flex items-start gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/[0.07] p-3 text-xs leading-6 text-emerald-200">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
          <span>{notice}</span>
        </div>
      )}

      <div className="tm-bot-overview">
        <div className="tm-bot-overview-head">
          <div>
            <p className="tm-bot-eyebrow">مرکز کنترل تریدمون</p>
            <h3 className="tm-bot-overview-title">وضعیت ربات در یک نگاه</h3>
            <p className="tm-bot-overview-copy">
              {connection?.connected
                ? paperSession?.status === "active"
                  ? "حساب متصل است و محیط شبیه‌سازی آماده بررسی فرصت‌هاست."
                  : "حساب نوبیتکس متصل است؛ برای شروع، نشست آزمایشی را از بخش مدیریت ربات فعال کنید."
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
            <strong className="tm-bot-metric-value">{paperSession?.status === "active" ? "شبیه‌سازی فعال" : paperSession?.status === "stopped" ? "نشست متوقف" : "هنوز شروع نشده"}</strong>
            <span className="tm-bot-metric-hint">معامله واقعی و برداشت غیرفعال است</span>
          </div>
          <div className="tm-bot-metric">
            <span className="tm-bot-metric-label">موقعیت‌های تعهدی نوبیتکس</span>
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

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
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
                <Button type="button" onClick={handleDisconnect} disabled={disconnecting} variant="destructive" className="flex-1">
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
                      <button type="button" onClick={() => void loadTransferHistory()} disabled={transferHistoryLoading} className="text-[9px] text-slate-400 hover:text-white">بروزرسانی</button>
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
                <label htmlFor="nobitex-public-key" className="mb-1.5 block text-[11px] font-medium text-slate-300">کلید عمومی API</label>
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
                <label htmlFor="nobitex-private-key" className="mb-1.5 block text-[11px] font-medium text-slate-300">کلید خصوصی API</label>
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
                <span className="mt-1 block">انتقال داخلی بین کیف‌پول‌های اسپات و تعهدی اختیاری است و فقط با تأیید جداگانه شما انجام می‌شود.</span>
                <span className="mt-1 block">اگر محدودیت IP روی کلید فعال است، IP خروجی سرور API تریدمون باید در فهرست مجاز باشد.</span>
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

        <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
          <div className="mb-3 flex items-center gap-2">
            <Wallet className="h-4 w-4 text-[#d6ad60]" />
            <h3 className="text-sm font-bold text-white">موجودی کیف‌پول‌ها</h3>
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

      <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
        <div className="mb-3 flex items-center justify-between gap-3">
          <div><h3 className="text-sm font-bold text-white">موقعیت‌های باز تعهدی</h3><p className="mt-1 text-[10px] text-slate-500">اطلاعات مستقیم از نوبیتکس؛ فقط خواندنی</p></div>
          <Button type="button" onClick={() => void loadPositions()} disabled={!connection?.connected || positionsLoading} variant="outline" className="h-9 border-white/10 text-xs text-white">
            {positionsLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />} به‌روزرسانی
          </Button>
        </div>
        {!connection?.connected ? <p className="rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-500">برای مشاهده موقعیت‌ها ابتدا حساب نوبیتکس را متصل کنید.</p>
        : positionsLoading && positions.length === 0 ? <div className="flex min-h-20 items-center justify-center"><Loader2 className="h-5 w-5 animate-spin text-[#d6ad60]" /></div>
        : positions.length === 0 ? <p className="rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-400">در پاسخ فعلی نوبیتکس موقعیت باز فعالی دریافت نشد. این بخش موجودی کیف‌پول تعهدی را نشان نمی‌دهد.</p>
        : <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">{positions.map((position) => (
          <div key={position.id} className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2"><span className="font-mono text-xs font-bold text-white" dir="ltr">{position.srcCurrency}/{position.dstCurrency}</span><span className="rounded-full bg-emerald-500/10 px-2 py-1 text-[9px] font-bold text-emerald-300">{position.side === "buy" ? "خرید تعهدی" : "فروش تعهدی"} · {position.status}</span></div>
            <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-[10px]">
              <div><span className="text-slate-500">اهرم</span><p className="mt-1 text-white" dir="ltr">{position.leverage ?? "نامشخص"}x</p></div>
              <div><span className="text-slate-500">وجه تضمین</span><p className="mt-1 text-white" dir="ltr">{displayAmount(position.collateral ?? null)} {position.dstCurrency}</p></div>
              <div><span className="text-slate-500">قیمت ورود</span><p className="mt-1 text-white" dir="ltr">{displayAmount(position.entryPrice ?? null)}</p></div>
              <div><span className="text-slate-500">قیمت لیکوئید</span><p className="mt-1 text-amber-200" dir="ltr">{displayAmount(position.liquidationPrice ?? null)}</p></div>
              <div><span className="text-slate-500">سود/زیان شناور</span><p className="mt-1 text-white" dir="ltr">{displayAmount(position.unrealizedPNL ?? null)} {position.dstCurrency}</p></div>
              <div><span className="text-slate-500">درصد سود/زیان</span><p className="mt-1 text-white" dir="ltr">{position.unrealizedPNLPercent ?? "نامشخص"}%</p></div>
              <div><span className="text-slate-500">هزینه تمدید اعلام‌شده</span><p className="mt-1 text-amber-200" dir="ltr">{displayAmount(position.extensionFee ?? null)} {position.dstCurrency}</p></div>
              <div><span className="text-slate-500">تاریخ انقضای موقعیت</span><p className="mt-1 text-white" dir="ltr">{position.expirationDate ?? "نامشخص"}</p></div>
            </div>
          </div>
        ))}</div>}
      </div>

      <div className="rounded-2xl border border-[#d6ad60]/20 bg-[#101923] p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold text-white">حساب آزمایشی (Paper Trading)</h3>
            <p className="mt-1 text-[10px] leading-5 text-slate-400">سرمایه فرضی به USDT؛ بدون سفارش واقعی و بدون انتقال وجه.</p>
          </div>
          <span className="rounded-full border border-sky-400/20 bg-sky-400/10 px-2 py-1 text-[9px] font-bold text-sky-300">فقط شبیه‌سازی</span>
        </div>
        <div className="mt-3 rounded-xl border border-sky-400/15 bg-sky-400/[0.035] p-3">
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
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">اتصال امن نوبیتکس</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{connection?.connected ? "اتصال فقط‌خواندنی برقرار است." : "کلید API با مجوز READ؛ بدون دسترسی معامله و برداشت."}</p></div>
            </div>
            <div className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-[#09131d]/70 p-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${paperSession ? "bg-emerald-500/15 text-emerald-300" : "bg-white/[0.07] text-slate-300"}`}>{paperSession ? <CheckCircle2 className="h-3.5 w-3.5" /> : "۲"}</span>
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">ساخت حساب تمرینی</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{paperSession ? "حساب آزمایشی شما آماده است." : "سرمایه فرضی تعیین کنید؛ پول واقعی جابه‌جا نمی‌شود."}</p></div>
            </div>
            <div className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-[#09131d]/70 p-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${paperExecutionCosts && paperRiskSettings ? "bg-emerald-500/15 text-emerald-300" : "bg-white/[0.07] text-slate-300"}`}>{paperExecutionCosts && paperRiskSettings ? <CheckCircle2 className="h-3.5 w-3.5" /> : "۳"}</span>
              <div className="min-w-0"><p className="text-[10px] font-bold text-white">هزینه و حد ریسک</p><p className="mt-1 text-[9px] leading-4 text-slate-500">{paperExecutionCosts && paperRiskSettings ? "فرض هزینه و محدودیت ریسک ذخیره شده است." : "کارمزد و لغزش را مشخص و سقف ریسک را ذخیره کنید."}</p></div>
            </div>
          </div>
          <p className="mt-2 text-[9px] leading-5 text-slate-500">پیشنهاد شروع: پروفایل محافظه‌کار و اهرم حداکثر ۱ تا ۳ برابر. ورود خودکار به‌صورت پیش‌فرض خاموش می‌ماند.</p>
        </div>
        {paperLoading && !paperSession ? (
          <div className="mt-4 flex min-h-16 items-center justify-center"><Loader2 className="h-5 w-5 animate-spin text-[#d6ad60]" /></div>
        ) : !paperSession ? (
          <div className="mt-4 rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
            <p className="text-[11px] leading-6 text-slate-300">برای ساخت حساب آزمایشی، سرمایه فرضی موردنظر را وارد کنید. این مبلغ از کیف‌پول واقعی کسر نمی‌شود.</p>
            <div className="mt-3 flex flex-col gap-2 sm:flex-row">
              <div className="flex-1">
                <label htmlFor="paper-equity" className="mb-1 block text-[10px] text-slate-400">سرمایه اولیه (USDT)</label>
                <Input id="paper-equity" inputMode="decimal" value={paperEquity} onChange={(event) => setPaperEquity(event.target.value)} dir="ltr" className="h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" placeholder="100" />
              </div>
              <Button type="button" onClick={() => void startPaperSession()} disabled={paperLoading || !paperEquity.trim()} className="mt-auto h-10 bg-[#c6a15b] font-bold text-[#030712] hover:bg-[#d0ad6c]">
                {paperLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : null} ایجاد حساب آزمایشی
              </Button>
            </div>
            <p className="mt-2 text-[10px] text-slate-500">حساب آزمایشی مستقل از کلید API و موجودی واقعی است؛ داده‌های بازار از منبع عمومی نوبیتکس دریافت می‌شوند.</p>
          </div>
        ) : (
          <div className="mt-4 space-y-3">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {[
                { label: "سرمایه اولیه", value: paperSession.initial_equity },
                { label: "ارزش حساب", value: paperSession.current_equity },
                { label: "سود/زیان تحقق‌یافته", value: paperSession.realized_pnl },
                { label: "سود/زیان شناور", value: paperSession.unrealized_pnl },
              ].map((item) => <div key={item.label} className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3"><p className="text-[9px] text-slate-500">{item.label}</p><p className="mt-1 break-all font-mono text-xs font-bold text-white" dir="ltr">{displayAmount(item.value, 3)} USDT</p></div>)}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-[10px] text-slate-500">وضعیت: {paperSession.status === "active" ? "فعال" : "متوقف"} · شناسه #{paperSession.id}</p>
              <div className="flex gap-2">
                <Button type="button" variant="outline" onClick={() => { void loadPaperSession(); void loadPaperPositions(); void loadPaperReport(); }} disabled={paperLoading || paperPositionsLoading || paperReportLoading} className="h-9 border-white/10 text-xs text-white"><RefreshCw className="h-3.5 w-3.5" /> به‌روزرسانی</Button>
                {paperSession.status === "active" && <Button type="button" variant="destructive" onClick={() => void stopPaperSession()} disabled={paperLoading || paperPositions.some((item) => item.status === "open")} className="h-9 text-xs">توقف نشست</Button>}
              </div>
            </div>
            {paperSession.status === "active" && <p className="rounded-lg border border-amber-400/15 bg-amber-400/[0.04] p-2 text-[10px] leading-5 text-amber-100/80">{paperDailyRisk?.paper_auto_entry_enabled ? "ورود خودکار Paper با تنظیمات ذخیره‌شده فعال است؛ اجرای آن به فعال بودن worker زمان‌بندی‌شده در سرور وابسته است. هیچ سفارش واقعی ارسال نمی‌شود." : "ورود خودکار Paper غیرفعال است؛ موقعیت آزمایشی فقط با تأیید شما و پس از بررسی دوباره تحلیل، ریسک و عمق بازار ثبت می‌شود. هیچ سفارش واقعی ارسال نمی‌شود."}</p>}
            {paperSession.status === "active" && (
              <div className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div><h4 className="text-[11px] font-bold text-slate-200">مدیریت سرمایه و ریسک</h4><p className="mt-1 text-[9px] text-slate-500">سقف محصول: محافظه‌کار ۱ تا ۳x، تهاجمی ۳ تا ۵x</p><p className="mt-1 text-[9px] text-slate-500">{paperDailyRisk?.available ? `زیان امروز: ${displayAmount(paperDailyRisk.daily_loss_pct, 2)}٪` : "مبنای زیان روزانه با اجرای worker ثبت می‌شود."}</p></div>
                  {paperRiskSettings && <span className="text-[9px] text-emerald-300">ذخیره‌شده · فقط Paper</span>}
                  <Button type="button" variant="outline" onClick={() => void setPaperKillSwitch(!paperDailyRisk?.paper_kill_switch_active)} disabled={paperKillSwitchSaving} className={`h-8 border-white/10 px-2 text-[9px] ${paperDailyRisk?.paper_kill_switch_active ? "border-red-500/30 bg-red-500/10 text-red-300" : "text-slate-300"}`}>{paperDailyRisk?.paper_kill_switch_active ? "ورودها متوقف‌اند · ادامه" : "توقف ورودهای جدید"}</Button>
                  <Button type="button" variant="outline" onClick={() => void setPaperAutoEntry(!paperDailyRisk?.paper_auto_entry_enabled)} disabled={paperAutoEntrySaving || (!paperDailyRisk?.paper_auto_entry_enabled && (!connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperDailyRisk?.paper_kill_switch_active))} className={`h-8 border-white/10 px-2 text-[9px] ${paperDailyRisk?.paper_auto_entry_enabled ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300" : "text-slate-300"}`}>{paperDailyRisk?.paper_auto_entry_enabled ? "ورود خودکار فعال · توقف" : "فعال‌سازی ورود خودکار"}</Button>
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <label className="text-[9px] text-slate-400">پروفایل ریسک اجرایی
                    <select value={paperRiskDraft.risk_profile} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, risk_profile: e.target.value as PaperRiskDraft["risk_profile"], max_leverage: e.target.value === "aggressive" ? 5 : 3 }))} className="mt-1 h-9 w-full rounded-lg border border-white/10 bg-[#09131d] px-2 text-xs text-white"><option value="conservative">محافظه‌کار</option><option value="aggressive">تهاجمی</option></select>
                  </label>
                  <label className="text-[9px] text-slate-400">اهرم مجاز
                    <select value={paperRiskDraft.max_leverage} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_leverage: Number(e.target.value) }))} className="mt-1 h-9 w-full rounded-lg border border-white/10 bg-[#09131d] px-2 text-xs text-white">{(paperRiskDraft.risk_profile === "conservative" ? [1,2,3] : [3,4,5]).map((v) => <option key={v} value={v}>{v}x</option>)}</select>
                  </label>
                  <label className="text-[9px] text-slate-400">سرمایه اختصاصی (USDT)<Input value={paperRiskDraft.allocation_usdt} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, allocation_usdt: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">مارجین هر معامله (USDT)<Input value={paperRiskDraft.max_margin_per_trade_usdt} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_margin_per_trade_usdt: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">ریسک هر معامله (%)<Input value={paperRiskDraft.risk_per_trade_pct} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, risk_per_trade_pct: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">حد زیان روزانه (%)<Input value={paperRiskDraft.max_daily_loss_pct} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_daily_loss_pct: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">موقعیت هم‌زمان<Input type="number" min={1} max={10} value={paperRiskDraft.max_concurrent_positions} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_concurrent_positions: Number(e.target.value) }))} dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                  <label className="text-[9px] text-slate-400">سقف معاملات روزانه<Input type="number" min={1} max={20} value={paperRiskDraft.max_daily_trades} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_daily_trades: Number(e.target.value) }))} dir="ltr" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" /></label>
                </div>
                <label className="mt-3 flex items-start gap-2 rounded-lg border border-white/[0.07] bg-white/[0.02] p-2.5 text-[10px] leading-5 text-slate-300">
                  <input
                    type="checkbox"
                    checked={paperRiskDraft.move_stop_to_breakeven_after_tp1}
                    onChange={(event) => setPaperRiskDraft((value) => ({ ...value, move_stop_to_breakeven_after_tp1: event.target.checked }))}
                    className="mt-1 accent-[#d6ad60]"
                  />
                  <span>
                    پس از برداشت TP1، حد ضرر با درنظرگرفتن کارمزد رفت‌وبرگشت به نقطه سر‌به‌سر منتقل شود.
                    <span className="block text-[9px] text-slate-500">تغییر حد ضرر پس از بسته‌شدن کندل TP1 فعال می‌شود تا ترتیب درون‌کندلی حدس زده نشود.</span>
                  </span>
                </label>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2"><p className="text-[9px] text-slate-500">{paperRiskDraftDirty ? "پس از تغییر، تنظیمات را ذخیره کنید تا پیش‌نمایش فعال شود." : "ریسک هر معامله ۰٫۱ تا ۲٪ · زیان روزانه ۰٫۵ تا ۱۰٪ · حداکثر ۱۰ موقعیت"}</p><Button type="button" onClick={() => void savePaperRiskSettings()} disabled={paperRiskSaving} className="h-9 bg-[#c6a15b] text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]">{paperRiskSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null} ذخیره محدودیت‌ها</Button></div>
                {paperRiskPreview && <div className="mt-3 rounded-lg border border-sky-400/15 bg-sky-400/[0.04] p-2 text-[10px]"><p className="font-bold text-sky-200">پیش‌نمایش حجم · بدون ثبت معامله</p><div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4"><span className="text-slate-400">حجم اسمی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.notional_usdt, 3)} USDT</b></span><span className="text-slate-400">مارجین: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.margin_required_usdt, 3)} USDT</b></span><span className="text-slate-400">ریسک برآوردی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.estimated_stop_loss_usdt, 3)} USDT</b></span><span className="text-slate-400">مقدار دارایی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.quantity, 6)}</b></span></div></div>}
              </div>
            )}
            <div className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-200">فرض هزینه اجرای شبیه‌سازی</h4>
                  <p className="mt-1 text-[9px] text-slate-500">کارمزد هر سمت و لغزش خروج؛ فقط مقادیر برآوردی وارد کنید.</p>
                </div>
                {paperExecutionCosts && <span className="text-[9px] text-emerald-300">ذخیره‌شده · برآورد کاربر</span>}
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2">
                <label className="text-[9px] text-slate-400">کارمزد هر سمت (%)
                  <Input value={paperExecutionCostDraft.fee_pct} onChange={(e) => setPaperExecutionCostDraft((v) => ({ ...v, fee_pct: e.target.value }))} inputMode="decimal" dir="ltr" placeholder="مثلاً 0.1" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" />
                </label>
                <label className="text-[9px] text-slate-400">لغزش خروج (%)
                  <Input value={paperExecutionCostDraft.exit_slippage_pct} onChange={(e) => setPaperExecutionCostDraft((v) => ({ ...v, exit_slippage_pct: e.target.value }))} inputMode="decimal" dir="ltr" placeholder="مثلاً 0.05" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" />
                </label>
              </div>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <p className="max-w-2xl text-[9px] leading-5 text-amber-200/70">نرخ تمدید تعهدی فعلاً در مدل زمانی مستقل پشتیبانی نمی‌شود و صفر فرض می‌ماند؛ برای نمایش دقیق‌تر، نرخ کارمزد را از شرایط حساب خودتان وارد کنید. این تنظیمات اجرای خودکار را فعال نمی‌کند.</p>
                <Button type="button" onClick={() => void savePaperExecutionCosts()} disabled={paperExecutionCostSaving} className="h-9 bg-[#c6a15b] text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]">{paperExecutionCostSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null} ذخیره فرض هزینه‌ها</Button>
              </div>
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-2 flex items-center justify-between"><h4 className="text-[11px] font-bold text-slate-200">موقعیت‌های آزمایشی</h4><span className="text-[9px] text-slate-500">{paperPositions.length} مورد</span></div>
              {paperPositionsLoading ? <Loader2 className="h-4 w-4 animate-spin text-[#d6ad60]" /> : paperPositions.length === 0 ? <p className="text-[10px] text-slate-500">هنوز موقعیت آزمایشی ثبت نشده است.</p> : <div className="space-y-2">{paperPositions.map((item) => <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-2 last:border-0"><span className="font-mono text-xs text-white" dir="ltr">{item.symbol} · {item.side}</span><span className="text-[10px] text-slate-400">{item.status === "open" ? "باز" : "بسته"}</span><span className="font-mono text-[10px] text-white" dir="ltr">{displayAmount(item.net_equity_pnl, 3)} USDT</span>{item.status === "open" && <Button type="button" variant="destructive" onClick={() => void closePaperPosition(item)} disabled={paperCloseLoading !== null} className="h-7 px-2 text-[9px]">{paperCloseLoading === item.id ? <Loader2 className="h-3 w-3 animate-spin" /> : null} بستن آزمایشی</Button>}</div>)}</div>}
            </div>
            <div className="overflow-hidden rounded-xl border border-[#d6ad60]/20 bg-gradient-to-br from-[#101d29] via-[#0b1620] to-[#0a121b] p-3 sm:p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="h-2 w-2 rounded-full bg-[#d6ad60]" />
                    <h4 className="text-xs font-bold text-white">شفافیت مالی و دفتر هزینه‌ها</h4>
                  </div>
                  <p className="mt-1 text-[10px] leading-5 text-slate-400">شواهد ثبت‌شده و هزینه‌های دارای مرجع؛ مستقل از دفتر معاملات و بدون کسر خودکار از PnL</p>
                </div>
                <Button type="button" variant="ghost" onClick={() => void loadPaperCostEvents()} disabled={paperCostEventsLoading} className="h-7 px-2 text-[9px] text-slate-300">
                  {paperCostEventsLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />} بروزرسانی
                </Button>
              </div>
              <div className="mt-3 grid grid-cols-3 gap-2">
                <div className="rounded-lg border border-white/[0.06] bg-black/15 p-2">
                  <p className="text-[9px] text-slate-500">کل رویدادهای دریافتی</p>
                  <p className="mt-1 font-mono text-lg font-bold text-white" dir="ltr">{paperCostSummary?.returned_count ?? paperCostEvents.length}</p>
                </div>
                <div className="rounded-lg border border-white/[0.06] bg-black/15 p-2">
                  <p className="text-[9px] text-slate-500">Snapshot شواهد</p>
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
                    ? "هزینه‌های دارای مرجع ثبت شده‌اند؛ تطبیق با گردش واقعی صرافی پیش از ورود به PnL الزامی است."
                    : "هنوز هزینه‌ای با مرجع مستقل ثبت نشده؛ نرخ تمدید و سهم استخر به‌صورت تخمینی از سود کسر نمی‌شوند."}
                </p>
              </div>
              <div className="mt-3 space-y-1.5">
                {paperCostEventsLoading && paperCostEvents.length === 0
                  ? <div className="flex items-center gap-2 py-3 text-[10px] text-slate-400"><Loader2 className="h-3.5 w-3.5 animate-spin" /> دریافت دفتر مالی...</div>
                  : paperCostEvents.length === 0
                    ? <p className="rounded-lg border border-dashed border-white/10 p-3 text-[10px] text-slate-500">دفتر آماده ثبت است؛ هنوز snapshot هزینه یا رویداد مالی برای این نشست دریافت نشده است.</p>
                    : paperCostEvents.map((event) => (
                      <div key={event.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/[0.05] bg-white/[0.02] px-2.5 py-2">
                        <div className="min-w-0 flex-1">
                          <p className="text-[10px] font-semibold text-slate-200">
                            {event.event_kind === "evidence_snapshot" ? "Snapshot شواهد" : "هزینه دارای مرجع"}
                            <span className="mr-2 text-slate-400">{event.cost_type.replace(/_/g, " ")}</span>
                          </p>
                          <p className="mt-0.5 break-all text-[9px] text-slate-500">
                            {event.amount && event.currency ? <span className="font-mono text-amber-100" dir="ltr">{displayAmount(event.amount, 8)} {event.currency} · </span> : null}
                            منبع: {event.source}
                            {event.verification_reference ? ` · مرجع: ${event.verification_reference}` : ""}
                            {event.position_id ? ` · موقعیت #${event.position_id}` : ""}
                          </p>
                        </div>
                        <time className="font-mono text-[9px] text-slate-500" dir="ltr">{event.observed_at ? new Date(event.observed_at).toLocaleString("fa-IR") : "—"}</time>
                      </div>
                    ))}
              </div>
              <p className="mt-2 text-[9px] text-slate-600">این دفتر فقط خواندنی است. ثبت رویداد به‌تنهایی به معنی برداشت وجه یا تأیید نهایی صرافی نیست.</p>
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-2 flex items-center justify-between gap-2">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-200">دفتر رویدادهای ربات</h4>
                  <p className="mt-1 text-[9px] text-slate-500">ثبت زمان‌دار تصمیم‌ها و پردازش‌های شبیه‌سازی؛ به‌روزرسانی خودکار هر ۱۵ ثانیه</p>
                </div>
                <Button type="button" variant="ghost" onClick={() => void loadPaperEvents()} disabled={paperEventsLoading} className="h-7 px-2 text-[9px] text-slate-300">
                  {paperEventsLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : "بروزرسانی"}
                </Button>
              </div>
              {paperEvents.length === 0
                ? <p className="rounded-lg border border-dashed border-white/10 p-3 text-[10px] text-slate-500">هنوز رویدادی برای این نشست ثبت نشده است.</p>
                : <div className="max-h-64 space-y-1.5 overflow-y-auto">
                    {paperEvents.map((event) => {
                      const payload = event.payload || {};
                      const symbol = typeof payload.symbol === "string" ? payload.symbol : "";
                      const timeframe = typeof payload.timeframe === "string" ? payload.timeframe : "";
                      const fills = typeof payload.fill_count === "number" ? payload.fill_count : null;
                      const scanned = typeof payload.candidate_count === "number" ? payload.candidate_count : null;
                      const screenable = typeof payload.screenable_count === "number" ? payload.screenable_count : null;
                      const errorCode = typeof payload.error_code === "string" ? payload.error_code : "";
                      const activeState = typeof payload.active === "boolean" ? payload.active : null;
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
                      const title = event.event_type === "candle_update" ? "به‌روزرسانی کندل"
                        : event.event_type === "paper_entry" ? "ورود آزمایشی"
                        : event.event_type === "paper_manual_close" ? "بستن دستی آزمایشی"
                        : event.event_type === "opportunity_scan" ? "اسکن فرصت‌های بازار"
                        : event.event_type === "paper_entry_rejected" ? "ورود مسدودشده"
                        : event.event_type === "worker_error" ? "خطای پردازش پس‌زمینه"
                        : event.event_type === "worker_blocked" ? "توقف ایمن پردازش"
                        : event.event_type === "risk_settings_updated" ? "تغییر تنظیمات ریسک"
                        : event.event_type === "paper_auto_entry_toggled" ? "تغییر ورود خودکار آزمایشی"
                        : event.event_type === "paper_kill_switch_toggled" ? "تغییر کلید توقف اضطراری"
                        : event.event_type === "paper_session_started" ? "شروع نشست آزمایشی"
                        : event.event_type === "paper_session_stopped" ? "توقف نشست آزمایشی"
                        : event.event_type.replace(/_/g, " ");
                      return (
                        <div key={event.id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-lg border border-white/[0.05] bg-white/[0.02] px-2.5 py-2">
                          <div className="min-w-0 flex-1">
                            <p className="text-[10px] font-semibold text-slate-200">{title}{symbol ? <span className="mr-2 font-mono text-slate-400" dir="ltr">{symbol}</span> : null}</p>
                            <p className="mt-0.5 text-[9px] text-slate-500">{timeframe}{fills !== null ? ` · ${fills} اجرای شبیه‌سازی` : ""}{scanned !== null ? ` · ${scanned} کاندیدا، ${screenable ?? 0} قابل بررسی` : ""}{errorCode ? ` · ${errorCode}` : ""}{activeState !== null ? ` · ${activeState ? "فعال" : "غیرفعال"}` : ""}{maxPositions !== null ? ` · سقف موقعیت: ${maxPositions}` : ""}{riskProfile ? ` · ${riskProfile === "conservative" ? "محافظه‌کار" : "تهاجمی"}` : ""}{allocation ? ` · تخصیص: ${allocation} USDT` : ""}{leverageCap !== null ? ` · اهرم: ${leverageCap}x` : ""}{breakevenPreference !== null ? ` · سر‌به‌سر پس از TP1: ${breakevenPreference ? "روشن" : "خاموش"}` : ""}{riskPerTrade ? ` · ریسک معامله: ${riskPerTrade}%` : ""}{stopLoss ? ` · حد ضرر: ${stopLoss}` : ""}{breakevenActivated ? " · انتقال حد ضرر به سر‌به‌سر فعال شد" : ""}{blockedReasons.length ? ` · ${blockedReasons.join("، ")}` : ""}{event.position_id ? ` · موقعیت #${event.position_id}` : ""}</p>
                          </div>
                          <time className="font-mono text-[9px] text-slate-500" dir="ltr">{event.created_at ? new Date(event.created_at).toLocaleString("fa-IR") : "—"}</time>
                        </div>
                      );
                    })}
                  </div>}
            </div>
            <div className="rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="text-[11px] font-bold text-slate-200">فرصت‌های تحلیلی بازار تعهدی</h4>
                  <p className="mt-1 text-[10px] text-slate-500">بررسی ۶ نماد USDT در تایم‌فریم‌های ۱۵ دقیقه و ۱ ساعت؛ ورود فقط با تأیید شما و صرفاً در شبیه‌سازی</p>
                </div>
                <Button type="button" onClick={() => void loadPaperOpportunities()} disabled={paperOpportunityLoading || paperSession.status !== "active"} variant="outline" className="h-8 border-white/10 text-[11px] text-white">
                  {paperOpportunityLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                  بررسی فرصت‌ها
                </Button>
              </div>
              {paperOpportunities ? (
                <>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-center sm:grid-cols-4">
                    <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-[10px] text-slate-500">تایم‌فریم بررسی‌شده</p><p className="mt-1 font-mono text-sm text-white">{paperOpportunities.analysis_attempt_count}</p></div>
                    <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-[10px] text-slate-500">سیگنال تولیدشده</p><p className="mt-1 font-mono text-sm text-white">{paperOpportunities.candidate_count}</p></div>
                    <div className="rounded-lg border border-emerald-500/10 p-2"><p className="text-[10px] text-slate-500">قابل بررسی</p><p className="mt-1 font-mono text-sm text-emerald-300">{paperOpportunities.screenable_count}</p></div>
                    <div className="rounded-lg border border-amber-500/10 p-2"><p className="text-[10px] text-slate-500">نیازمند اصلاح داده</p><p className="mt-1 font-mono text-sm text-amber-200">{paperOpportunities.blocked_count}</p></div>
                  </div>
                  <p className="mt-2 text-[11px] leading-5 text-slate-400">
                    تنظیمات واقعی اسکن: <b className="font-mono text-white" dir="ltr">{paperOpportunities.analysis_configuration.requested_source} · {paperOpportunities.analysis_configuration.market_type} · {paperOpportunities.analysis_configuration.risk_profile} · {paperOpportunities.analysis_configuration.strategy}</b>
                  </p>
                  <p className="mt-1 text-[11px] leading-5 text-slate-400">
                    مرجع آماری: <b className="text-white">{paperOpportunities.historical_benchmark_source === "production_server" ? "گزارش تجمیعی سرور تریدمون" : paperOpportunities.historical_benchmark_source === "local_fallback" ? "سرور در دسترس نبود؛ داده محلی" : "داده محلی"}</b>
                    {" · "}نمونه: <b className="font-mono text-white" dir="ltr">{paperOpportunities.historical_sample_size} / {paperOpportunities.historical_requested_sample_size}</b>
                    {" · "}این آمار فقط برای رتبه‌بندی است و شرط اجباری تولید فرصت یا تضمین سود نیست.
                    {paperOpportunities.cached ? " · نتیجه بازیابی‌شده از اسکن اخیر" : ""}
                  </p>
                  {paperOpportunities.ranked_candidates.length ? (
                    <div className="mt-3 space-y-2">
                      {paperOpportunities.ranked_candidates.map((item) => (
                        <div key={`${item.ticker}-${item.timeframe}`} className="rounded-lg border border-emerald-500/10 bg-emerald-500/[0.03] p-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-mono text-xs font-bold text-white" dir="ltr">{item.market_symbol || item.ticker}</span>
                            <span className="text-[10px] text-slate-400">{item.timeframe} · {item.direction === "long" ? "خرید" : "فروش"}</span>
                            <span className="text-[10px] text-emerald-300">امتیاز رتبه‌بندی {item.screening_score ?? "—"}</span>
                          </div>
                          <div className="mt-2 flex flex-wrap justify-end gap-2">
                            <Button type="button" variant="outline" onClick={() => void previewPaperOpportunity(item)} disabled={!paperRiskSettings || paperRiskDraftDirty || paperRiskPreviewLoading !== null} className="h-7 border-white/10 px-2 text-[10px] text-slate-200">{paperRiskPreviewLoading === `${item.market_symbol}-${item.timeframe}` ? <Loader2 className="h-3 w-3 animate-spin" /> : null} محاسبه حجم با مدیریت ریسک</Button>
                            <Button type="button" onClick={() => void openPaperOpportunity(item)} disabled={!connection?.connected || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperEntryLoading !== null} className="h-7 bg-[#c6a15b] px-2 text-[10px] font-bold text-[#030712] hover:bg-[#d0ad6c]">{paperEntryLoading === `${item.market_symbol}-${item.timeframe}` ? <Loader2 className="h-3 w-3 animate-spin" /> : null} ثبت موقعیت آزمایشی</Button>
                          </div>
                          {paperRiskPreview?.key === `${item.market_symbol}-${item.timeframe}` && <p className="mt-1 text-right text-[10px] text-sky-200">پیش‌نمایش حجم در بخش مدیریت سرمایه نمایش داده شده است.</p>}
                          <div className="mt-2 grid grid-cols-2 gap-2 text-[10px] sm:grid-cols-4">
                            <span className="text-slate-400">اطمینان: <b className="text-white">{item.confidence}٪</b></span>
                            <span className="text-slate-400">RR خالص: <b className="text-white">{displayAmount(String(item.rr_net), 2)}</b></span>
                            <span className="text-slate-400">ورود تحلیلی: <b className="font-mono text-white" dir="ltr">{displayAmount(String(item.price), 3)}</b></span>
                            <span className="text-slate-400">{item.historical_evidence.match_level === "unavailable" ? "شواهد تاریخی هم‌گروه: در دسترس نیست" : <>نتایج قطعی: <b className="text-white">{item.historical_evidence.decided} از {item.historical_evidence.signals}</b> · داده خالص معتبر: <b className="text-white">{item.historical_evidence.realized_net_r_sample}</b> · {item.historical_evidence.sample_sufficient ? "نمونه کافی" : "نمونه محدود"}</>}</span>
                          </div>
                          <p className="mt-1 text-[10px] text-slate-500">
                            سطح تطبیق سابقه: {historicalMatchLabel(item.historical_evidence.match_level)} · برد از کل سیگنال‌ها: {item.historical_evidence.signal_success_rate_pct === null ? "—" : `${displayAmount(String(item.historical_evidence.signal_success_rate_pct), 1)}٪`} · برد در نتایج قطعی: {item.historical_evidence.win_rate_pct === null ? "—" : `${displayAmount(String(item.historical_evidence.win_rate_pct), 1)}٪`} · {item.regime === "range" ? "بازار رنج" : item.regime === "trend" ? "بازار روندی" : item.regime}
                            {" · "}{item.strategy === "swing" ? "سوئینگ" : item.strategy}
                            {" · "}{item.risk_profile === "conservative" ? "ریسک محافظه‌کار" : "ریسک تهاجمی"}
                            {" · "}R:R برنامه‌ریزی‌شده: {item.historical_evidence.avg_planned_rr_net === null ? "—" : displayAmount(String(item.historical_evidence.avg_planned_rr_net), 2)}
                            {" · "}امید R پس از کارمزد رفت‌وبرگشت: {item.historical_evidence.net_expectancy_r === null ? "—" : `${displayAmount(String(item.historical_evidence.net_expectancy_r), 2)}R`}
                            {" · "}PF: {item.historical_evidence.profit_factor === null ? "—" : displayAmount(String(item.historical_evidence.profit_factor), 2)}
                            {" · "}افت سرمایه تاریخی: {item.historical_evidence.max_drawdown_r === null ? "—" : `${displayAmount(String(item.historical_evidence.max_drawdown_r), 2)}R`}
                          </p>
                        </div>
                      ))}
                    </div>
                  ) : <p className="mt-3 text-[11px] text-slate-500">{paperOpportunities.candidate_count === 0 ? "در این اسکن هیچ سیگنال قابل‌قبولی از تحلیل‌گر دریافت نشد؛ علت هر بررسی در گزارش زیر آمده است." : "سیگنال‌های تولیدشده اطلاعات پایه‌ی لازم برای ارزیابی نهایی را نداشتند؛ سابقه تاریخی به‌تنهایی مانع نیست."}</p>}
                  {paperOpportunities.blocked_candidates.length > 0 && (
                    <div className="mt-3 rounded-lg border border-amber-500/10 bg-amber-500/[0.025] p-2">
                      <p className="mb-2 text-[10px] font-bold text-amber-100/80">دلایل نیاز به تکمیل اطلاعات فرصت</p>
                      <div className="max-h-44 space-y-2 overflow-y-auto">
                        {paperOpportunities.blocked_candidates.map((item) => (
                          <div key={`${item.market_symbol}-${item.timeframe}`} className="border-b border-white/[0.05] pb-2 last:border-0 last:pb-0">
                            <p className="font-mono text-[10px] text-slate-300" dir="ltr">{item.market_symbol || item.ticker} · {item.timeframe}</p>
                            <p className="mt-1 text-[10px] leading-5 text-amber-100/70">{(item.screening_reasons || []).map(screeningReasonLabel).join("، ") || "از فیلتر نهایی عبور نکرد"}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                  {paperOpportunities.analysis_diagnostics.length > 0 && (
                    <div className="mt-3 rounded-lg border border-white/[0.07] bg-black/10 p-2">
                      <div className="mb-2 flex items-center justify-between gap-2">
                        <p className="text-[10px] font-bold text-slate-300">گزارش تشخیصی تحلیل</p>
                        <span className="text-[10px] text-slate-500">{paperOpportunities.analysis_diagnostics.length} مورد از {paperOpportunities.analysis_attempt_count} بررسی</span>
                      </div>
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
                    </div>
                  )}
                  <p className="mt-2 text-[10px] leading-5 text-amber-200/70">رتبه فقط شاخص غربال‌گری است، نه احتمال سود یا تضمین بازدهی. با انتخاب «ثبت موقعیت آزمایشی»، تحلیل، محدودیت حساب، عمق بازار و ریسک دوباره بررسی می‌شود؛ هیچ سفارش واقعی ارسال نمی‌شود.</p>
                  {paperOpportunities.analysis_errors.length > 0 && <p className="mt-1 text-[10px] text-slate-500">خطای کلی تحلیل: {paperOpportunities.analysis_errors.map((item) => item.symbol).join("، ")}</p>}
                </>
              ) : <p className="mt-3 text-[11px] text-slate-500">برای مشاهده فرصت‌های غربال‌شده، دکمه بررسی فرصت‌ها را بزنید.</p>}
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
              <div className="mb-3 flex items-center justify-between gap-2">
                <h4 className="text-[11px] font-bold text-slate-200">گزارش عملکرد شبیه‌سازی</h4>
                {paperReportLoading && <Loader2 className="h-3.5 w-3.5 animate-spin text-[#d6ad60]" />}
              </div>
              {paperReport ? (
                <>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {[
                      { label: "معاملات بسته‌شده", value: String(paperReport.closed_trades) },
                      { label: "نرخ برد", value: paperReport.win_rate_pct === null ? "—" : `${displayAmount(paperReport.win_rate_pct, 2)}٪` },
                      { label: "Profit Factor", value: paperReport.profit_factor === null ? "—" : displayAmount(paperReport.profit_factor, 4) },
                      { label: "حداکثر افت سرمایه", value: `${displayAmount(paperReport.max_drawdown_usdt, 3)} USDT` },
                    ].map((item) => <div key={item.label} className="rounded-lg border border-white/[0.06] p-2"><p className="text-[9px] text-slate-500">{item.label}</p><p className="mt-1 font-mono text-xs font-bold text-white" dir="ltr">{item.value}</p></div>)}
                  </div>
                  <div className="mt-2 grid grid-cols-2 gap-2 text-[10px]">
                    <p className="text-slate-400">امید ریاضی هر معامله: <b className="font-mono text-white" dir="ltr">{paperReport.expectancy_per_closed_trade === null ? "—" : `${displayAmount(paperReport.expectancy_per_closed_trade, 4)} USDT`}</b></p>
                    <p className="text-slate-400">کارمزد ثبت‌شده: <b className="font-mono text-white" dir="ltr">{displayAmount(paperReport.simulated_fill_fees, 4)} USDT</b></p>
                  </div>
                  <p className="mt-2 text-[9px] leading-5 text-amber-200/70">افت سرمایه فعلاً از معاملات بسته‌شده بازسازی می‌شود و هنوز نمودار افت لحظه‌ای درون معامله نیست؛ نتایج صرفاً شبیه‌سازی‌اند.</p>
                </>
              ) : <p className="text-[10px] text-slate-500">گزارش پس از ثبت معاملات آزمایشی محاسبه می‌شود.</p>}
            </div>
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-white/[0.09] bg-[#101923] p-4 sm:p-5">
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
            disabled={!connection?.connected || marketLoading}
            variant="outline"
            className="h-9 shrink-0 border-white/10 text-xs text-white hover:bg-white/5"
          >
            {marketLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            بررسی بازارها
          </Button>
        </div>

        {!connection?.connected ? (
          <p className="mt-3 rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-500">
            برای بررسی محدودیت حساب، ابتدا نوبیتکس را متصل کنید.
          </p>
        ) : marginMarkets.length === 0 ? (
          <p className="mt-3 rounded-xl border border-dashed border-white/10 bg-[#0b1620] p-3 text-[10px] text-slate-500">
            {marketLoading ? "در حال دریافت وضعیت بازارها و محدودیت حساب..." : "برای دریافت وضعیت نمادهای منتخب، دکمه بررسی بازارها را بزنید."}
          </p>
        ) : (
          <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {marginMarkets.map((market) => {
              const sides = market.user_tradeable_sides || [];
              const status = !market.market_supported
                ? "در فهرست بازارهای تعهدی نیست"
                : !market.public_market_gate_passed
                ? "بازار یا ظرفیت استخر در دسترس نیست"
                : market.delegation_status === "read_failed"
                ? "محدودیت حساب دریافت نشد"
                : market.user_delegation_verified && market.user_tradeable
                ? "در این حساب قابل‌دسترسی"
                : market.user_delegation_verified
                ? "ظرفیت این حساب کافی نیست"
                : "محدودیت حساب تأیید نشده";
              return (
                <div key={market.symbol} className="rounded-xl border border-white/[0.08] bg-[#0b1620] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-white" dir="ltr">{market.symbol}</span>
                    <span className={`rounded-full px-2 py-1 text-[9px] font-bold ${market.user_tradeable ? "bg-emerald-500/10 text-emerald-300" : "bg-white/[0.05] text-slate-400"}`}>
                      {market.user_tradeable ? "دسترسی حساب تأیید شد" : "غیرفعال"}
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
                    {market.pool_status === "exhausted"
                      ? "ظرفیت استخر تمام شده؛ هزینه تمدید ممکن است اعمال شود."
                      : market.pool_status === "active"
                      ? "ظرفیت استخر باقی است؛ تمدید ممکن است رایگان باشد."
                      : "وضعیت ظرفیت استخر برای محاسبه هزینه قطعی نیست."}
                  </p>
                  <p className="mt-2 text-[9px] text-slate-600">مجوز اجرای ربات: غیرفعال</p>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-amber-400/15 bg-amber-400/[0.04] p-3 text-[10px] leading-6 text-amber-100/80">
        <p className="font-bold text-amber-200">محدودیت‌های این مرحله</p>
        <ul className="mt-1 list-inside list-disc space-y-0.5">
          <li>این صفحه فقط وضعیت اتصال و موجودی را نمایش می‌دهد.</li>
          <li>هیچ سفارش معاملاتی، انتقال داخلی یا برداشت وجه از این صفحه انجام نمی‌شود.</li>
          <li>برای امنیت حساب، مجوزهای TRADE و WITHDRAW را روی کلید API فعال نکنید.</li>
        </ul>
      </div>
    </section>
  );
}

function BotIcon() {
  return <Wallet className="h-5 w-5" />;
}
