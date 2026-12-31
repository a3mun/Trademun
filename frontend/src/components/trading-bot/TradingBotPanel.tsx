"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  FileText,
  AlertTriangle,
  Check,
  CheckCircle2,
  CircleHelp,
  KeyRound,
  Loader2,
  LockKeyhole,
  RefreshCw,
  Settings2,
  Save,
  ShieldCheck,
  Unplug,
  Wallet,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { getToken } from "@/lib/auth";
import { NobitexOpportunityPreferences } from "./NobitexOpportunityPreferences";
import MainOrderDryRunModal from "./MainOrderDryRunModal";
import RiskProfileSlider, { clampRiskPerTradePct, type RiskProfileId } from "./RiskProfileSlider";
import ExternalPositionCloseDialog, { type ExternalNobitexPosition, type ExternalPositionCloseQuote } from "./ExternalPositionCloseDialog";
import type { MainDryRunPreflightSummary } from "./MainOrderDryRunModal";
import { api } from "@/lib/api";

function formatJalaliTehran(raw?: string | null): string {
  if (!raw) return "—";
  try {
    const dt = new Date(raw);
    if (Number.isNaN(dt.getTime())) return String(raw);
    return new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
      timeZone: "Asia/Tehran",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).format(dt);
  } catch {
    return String(raw);
  }
}

function formatTradeDuration(openedRaw?: string | null, closedRaw?: string | null): string {
  if (!openedRaw || !closedRaw) return "—";
  try {
    const start = new Date(openedRaw).getTime();
    const end = new Date(closedRaw).getTime();
    if (Number.isNaN(start) || Number.isNaN(end) || end < start) return "—";
    const totalMinutes = Math.floor((end - start) / 60_000);
    if (totalMinutes < 60) return `${totalMinutes}د`;
    const totalHours = Math.floor(totalMinutes / 60);
    const remMin = totalMinutes % 60;
    if (totalHours < 24) return remMin > 0 ? `${totalHours}س ${remMin}د` : `${totalHours}س`;
    const days = Math.floor(totalHours / 24);
    const remHours = totalHours % 24;
    return remHours > 0 ? `${days}روز ${remHours}س` : `${days}روز`;
  } catch {
    return "—";
  }
}
const NOBITEX_SYMBOL_MAP: Record<string, string> = {
  BITCOINTETHER: "BTC/USDT",
  ETHEREUMTETHER: "ETH/USDT",
  SOLANATETHER: "SOL/USDT",
  RIPPLETETHER: "XRP/USDT",
  CARDANOTETHER: "ADA/USDT",
  DOGECOINTETHER: "DOGE/USDT",
  TRON: "TRX",
  XAUTTETHER: "XAUT/USDT",
};

function formatNobitexSymbol(raw?: string | null): string {
  const s = (raw ?? "").trim().toUpperCase();
  if (!s) return "—";
  if (NOBITEX_SYMBOL_MAP[s]) return NOBITEX_SYMBOL_MAP[s];
  if (s.endsWith("TETHER")) {
    const base = s.slice(0, -6);
    return base ? base + "/USDT" : s;
  }
  if (s.endsWith("IRT") || s.endsWith("RLS")) {
    const base = s.slice(0, -3);
    return base ? base + "/IRT" : s;
  }
  return s;
}

function formatNobitexOrderSide(raw?: string | null): { label: "خرید" | "فروش" | string; cls: string } {
  const s = (raw ?? "").trim().toLowerCase();
  if (s === "buy") {
    return { label: "خرید", cls: "border-emerald-400/25 bg-emerald-400/10 text-emerald-300" };
  }
  if (s === "sell") {
    return { label: "فروش", cls: "border-rose-400/25 bg-rose-400/10 text-rose-300" };
  }
  return { label: raw?.trim() || "—", cls: "border-white/10 bg-white/[0.04] text-slate-300" };
}

function formatNobitexOrderType(raw?: string | null): string {
  const s = (raw ?? "").trim().toLowerCase();
  switch (s) {
    case "limit":
      return "محدود";
    case "market":
      return "بازار";
    case "stop_limit":
      return "استاپ‌لیمیت";
    case "stop_market":
      return "استاپ‌مارکت";
    case "oco":
      return "OCO";
    default:
      return raw?.trim() || "—";
  }
}

function formatNobitexOrderStatus(raw?: string | null): string {
  const s = (raw ?? "").trim().toLowerCase();
  switch (s) {
    case "active":
      return "فعال";
    case "partial":
    case "partially_filled":
      return "بخشی انجام‌شده";
    case "done":
    case "filled":
      return "انجام‌شده";
    case "canceled":
    case "cancelled":
      return "لغوشده";
    default:
      return raw?.trim() || "—";
  }
}

function formatNobitexPositionStatus(raw?: string | null): { label: string; cls: string } {
  const v = String(raw || "").trim().toLowerCase();
  if (v === "closed" || v === "done" || v === "settled") {
    return { label: "بسته‌شده", cls: "border-emerald-500/25 bg-emerald-500/10 text-emerald-300" };
  }
  if (v === "liquidated" || v === "liquidation") {
    return { label: "لیکوییدشده", cls: "border-rose-500/25 bg-rose-500/10 text-rose-300" };
  }
  if (v === "open" || v === "active") {
    return { label: "باز", cls: "border-[#d6ad60]/30 bg-[#d6ad60]/10 text-[#e2c17e]" };
  }
  return { label: v || "—", cls: "border-white/10 bg-white/5 text-slate-300" };
}

function formatOrderPrice(raw?: string | number | null): string {
  if (raw === null || raw === undefined || raw === "") return "—";
  const num = typeof raw === "number" ? raw : Number(String(raw).replace(/,/g, ""));
  if (!Number.isFinite(num)) return String(raw);
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 8 }).format(num);
}

function isBotOcoOrder(order: Record<string, unknown>): boolean {
  if (order.is_bot === true || order.oco === true) return true;
  const execution = typeof order.execution === "string" ? order.execution.trim().toLowerCase() : "";
  const type = typeof order.type === "string" ? order.type.trim().toLowerCase() : "";
  if (execution.includes("oco") || type.includes("oco")) return true;
  const cidRaw =
    typeof order.clientOrderId === "string"
      ? order.clientOrderId
      : typeof order.client_order_id === "string"
        ? order.client_order_id
        : "";
  const cid = cidRaw.trim().toLowerCase();
  return cid.startsWith("trademun") || cid.startsWith("tm_") || cid.startsWith("tm-") || cid.startsWith("oco");
}

type Connection = {
  connected: boolean;
  provider?: string;
  status?: string;
  public_key_masked?: string | null;
  key_fingerprint?: string | null;
  permissions?: string[];
  last_verified_at?: string | null;
};

type WalletTotalsUsdt = { spot_usdt?: string | null; margin_usdt?: string | null; total_usdt?: string | null; spot_active_usdt?: string | null; margin_active_usdt: string | null; total_active_usdt: string | null; spot_blocked_usdt?: string | null; margin_blocked_usdt?: string | null; total_blocked_usdt?: string | null; spot_usdt_valuation_complete?: string; margin_usdt_valuation_complete: string; usdt_valuation_complete: string };
type WalletTotals = { spot: string | null; margin: string | null; total: string | null; spot_active: string | null; margin_active: string | null; total_active: string | null; spot_blocked: string | null; margin_blocked: string | null; total_blocked: string | null; spot_usdt: string | null; margin_usdt: string | null; total_usdt: string | null; spot_active_usdt: string | null; margin_active_usdt: string | null; total_active_usdt: string | null; spot_blocked_usdt: string | null; margin_blocked_usdt: string | null; total_blocked_usdt: string | null; spot_usdt_valuation_complete: string; margin_usdt_valuation_complete: string; usdt_valuation_complete: string; valuation_complete: string };
type MarginPositionRow = {
  id: string; srcCurrency: string; dstCurrency: string; side: string; status: string;
  source?: "nobitex_external"; attributed_to_trademun?: false;
  collateral?: string | null; leverage?: string | null; entryPrice?: string | null;
  liquidationPrice?: string | null; markPrice?: string | null;
  marginRatio?: string | null; delegatedAmount?: string | null; liability?: string | null; totalAsset?: string | null;
  extensionFee?: string | null; unrealizedPNL?: string | null; unrealizedPNLPercent?: string | null; openedAt?: string | null; expirationDate?: string | null;
};

type MainTradingSettings = {
  mode: "semi_auto";
  allocation_usdt: string;
  allocation_mode: "fixed" | "wallet_pct";
  wallet_percentage: string | null;
  wallet_active_balance_usdt?: string | null;
  wallet_snapshot_at?: string | null;
  max_margin_per_trade_usdt: string;
  max_margin_per_trade_mode: "fixed" | "percentage";
  max_margin_per_trade_pct: string | null;
  risk_per_trade_pct: string;
  max_daily_loss_pct: string;
  max_concurrent_positions: number | "";
  max_daily_trades: number | "";
  max_leverage: number | "";
  risk_profile: "conservative" | "aggressive" | "high_leverage";
  risk_acknowledged: boolean;
  fee_rate: string;
  slippage_rate: string;
  symbols: string[];
  timeframes: string[];
  direction: "long" | "short" | "both";
  analysis_risk_profile: "conservative" | "aggressive";
  move_stop_to_breakeven_after_tp1: boolean;
  manual_approval_required: true;
  live_orders_enabled: false;
  withdrawals_enabled: false;
  execution_authorized: false;
};

type PaperSession = {
  id: number;
  status: "active" | "stopped";
  selected_account_mode?: "paper" | "main";
  paper_auto_entry_enabled?: boolean;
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

type PaperPositionCounts = { open: number; closed: number; total: number };

type PaperPositionRow = {
  id: number;
  symbol: string;
  timeframe: string;
  side: string;
  status: string;
  realized_pnl: string;
  unrealized_pnl: string;
  net_equity_pnl: string;
  unrealized_exit_fee_estimate?: string | null;
  unrealized_exit_slippage_estimate?: string | null;
  paper_fee_rate?: string | null;
  paper_exit_slippage_rate?: string | null;
  opened_at?: string | null;
  closed_at?: string | null;
  duration_seconds?: number | null;
  duration_hours?: string | null;
  renewal_periods_elapsed?: number | null;
  renewal_fee_model_supported?: boolean;
  renewal_fee_included?: boolean;
  net_pnl_scope?: "simulated_fills_excluding_renewal" | string;
  entry_price?: string | null;
  exit_price?: string | null;
  closed_quantity?: string | null;
  quantity?: string | null;
  entry_fee_simulated?: string | null;
  fill_fees_simulated?: string | null;
  fill_slippage_simulated?: string | null;
  gross_pnl_recomputed_from_fills?: string | null;
  net_pnl_recomputed_from_fills_excluding_renewal?: string | null;
  reconciliation_delta_vs_stored_realized_pnl?: string | null;
  reconciliation_status?: "matched" | "mismatch" | "insufficient_fill_data" | string;
  fill_data_complete?: boolean;
  fill_count?: number;
  entry_mode?: "manual" | "automatic" | null;
  close_reason?: "take_profit" | "stop_loss" | "manual_close" | "expired" | null;
  stop_loss?: string | null;
  remaining_quantity?: string | null;
  margin_usdt?: string | null;
  initial_margin_usdt?: string | null;
  leverage?: string | null;
  take_profits?: string[];
  take_profit_progress?: { index: number; filled_quantity: string; target_quantity: string; status: "pending" | "partial" | "complete" }[];
  breakeven_activated?: boolean;
  live_mark_price?: string | null;
  live_last_trade_price?: string | null;
  live_mark_at?: string | null;
  live_mark_timestamp_source?: "exchange_last_update" | "received_at" | null;
  live_mark_status?: "fresh" | "stale" | "waiting" | "unavailable" | "invalid";
  live_mark_age_seconds?: number | null;
  live_mark_source?: "best_bid" | "best_ask" | "last_trade_fallback" | null;
  live_exit_fee_estimate?: string | null;
  live_exit_slippage_estimate?: string | null;
  live_unrealized_pnl_estimate?: string | null;
  live_net_equity_pnl_estimate?: string | null;
  level_estimates?: { kind: "stop_loss" | "take_profit"; index: number | null; price: string; net_pnl: string; pnl_pct: string; exit_fee: string; exit_slippage: string }[];
};

export function formatClosedPositionReason(
  item: Pick<PaperPositionRow, "close_reason" | "take_profit_progress" | "breakeven_activated">
): string {
  if (item.close_reason === "take_profit") return "حد سود";
  if (item.close_reason === "manual_close") return "بستن دستی";
  if (item.close_reason === "expired") return "پایان مهلت";
  if (item.close_reason === "stop_loss") {
    const progress = Array.isArray(item.take_profit_progress) ? item.take_profit_progress : [];
    const hitIndexes = progress
      .filter((tp) => tp.status === "complete" || tp.status === "partial")
      .map((tp) => tp.index)
      .filter((idx) => Number.isFinite(idx) && idx > 0);
    if (hitIndexes.length > 0) {
      return `حد ضرر TP${Math.max(...hitIndexes)}`;
    }
    if (item.breakeven_activated) {
      return "حد ضرر TP1";
    }
    return "حد ضرر";
  }
  return "نامشخص";
}

const WORKER_RUNTIME_PRESENTATION: Record<string, { label: string; tone: string }> = {
  healthy: { label: "در حال اجرا", tone: "text-emerald-300" },
  waiting: { label: "در انتظار اولین چرخه", tone: "text-slate-300" },
  stale: { label: "بدون چرخه تازه", tone: "text-amber-200" },
  disabled: { label: "زمان‌بندی خاموش", tone: "text-slate-400" },
  error: { label: "خطای چرخه", tone: "text-rose-300" },
  unknown: { label: "نامشخص", tone: "text-slate-400" },
};

function getWorkerRuntimePresentation(status?: string | null) {
  return WORKER_RUNTIME_PRESENTATION[status || "unknown"] || WORKER_RUNTIME_PRESENTATION.unknown;
}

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
  total_count: number;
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
  paper_scheduler_runtime_status?: "healthy" | "stale" | "unknown";
  paper_position_worker_runtime_status?: "healthy" | "stale" | "waiting" | "disabled" | "error" | "unknown";
  paper_quote_exit_worker_runtime_status?: "healthy" | "stale" | "waiting" | "disabled" | "error" | "unknown";
  paper_quote_exit_worker_last_completed_at?: string | null;
  paper_last_quote_observed_at?: string | null;
  paper_auto_entry_worker_runtime_status?: "healthy" | "stale" | "waiting" | "disabled" | "error" | "unknown";
  paper_auto_entry_worker_last_completed_at?: string | null;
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
  risk_profile: "conservative" | "aggressive" | "high_leverage";
  allocation_usdt: string;
  max_margin_per_trade_usdt: string;
  max_margin_per_trade_pct: string;
  max_margin_per_trade_mode: "percentage" | "fixed";
  risk_per_trade_pct: string;
  max_daily_loss_pct: string;
  max_concurrent_positions: number;
  max_daily_trades: number;
  max_leverage: number;
  risk_acknowledged: boolean;
  risk_disclaimer_accepted: boolean;
  move_stop_to_breakeven_after_tp1: boolean;
  enabled: false;
  execution_authorized: false;
};
type PaperRiskDraft = Omit<PaperRiskSettings, "enabled" | "execution_authorized" | "max_concurrent_positions" | "max_daily_trades"> & { max_concurrent_positions: number | ""; max_daily_trades: number | "" };
type PaperRiskPreview = {
  margin_required_usdt: string;
  market_rules_checked?: boolean;
  options_min_order_reference_usdt?: string | null;
  margin_min_notional_usdt?: string | null;
  market_minimum_enforced?: boolean;
  market_minimum_status?: string | null;
  min_order_notional_usdt?: string | null;
  order_minimum_passed?: boolean | null;
  minimum_shortfall_usdt?: string | null;
  quantity: string;
  risk_budget_usdt: string;
  estimated_stop_loss_usdt: string;
  estimated_price_loss_usdt?: string;
  estimated_entry_fee_usdt?: string;
  estimated_exit_fee_usdt?: string;
  estimated_total_cost_usdt?: string;
  estimated_stop_loss_margin_pct?: string;
  risk_budget_utilization_pct?: string;
  requested_leverage?: number;
  effective_leverage?: number;
  market_max_leverage?: string;
  personal_limits_checked?: boolean;
  delegation_limit?: string | null;
  delegation_limit_unit?: string | null;
  committed_margin_usdt?: string;
  remaining_allocation_usdt?: string;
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
  auditable_closed_trades: number;
  unreconciled_closed_trades: number;
  mismatched_closed_trades: number;
  open_positions: number;
  wins: number;
  losses: number;
  win_rate_pct: string | null;
  net_closed_pnl: string;
  initial_equity: string | null;
  current_equity: string | null;
  unrealized_pnl: string | null;
  net_open_equity_pnl: string | null;
  open_equity_contribution: string | null;
  account_values_complete: boolean;
  expectancy_per_closed_trade: string | null;
  profit_factor: string | null;
  max_drawdown_usdt: string | null;
  max_drawdown_pct: string | null;
  drawdown_available: boolean;
  period_return_available: boolean;
  period_start_equity: string | null;
  period_boundary_complete: boolean;
  period_boundary_trade_count: number;
  period_fill_count: number;
  period_costs_complete: boolean;
  simulated_fill_cost_scope: string;
  closed_trade_pnl_scope: string;
  renewal_fees_detected: string | null;
  renewal_fee_scope_complete: boolean;
  open_fill_data_complete: boolean;
  simulated_fill_fees: string | null;
  simulated_fill_slippage: string | null;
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
  market_side_enabled?: boolean;
  market_side_reason?: string | null;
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
  market_side_blocked_count: number;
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

type MainOpportunityCandidate = {
  market_symbol: string;
  ticker: string;
  timeframe: string;
  direction: "long" | "short";
  screening_score?: number;
  confidence?: number;
  price?: string | number | null;
  entry_price?: string | number | null;
  stop_loss?: string | number | null;
  take_profit?: string | number | null;
  rr_net?: string | number | null;
  market_side_enabled: boolean;
  market_max_leverage?: string | null;
  account_preflight_required: boolean;
};

type MainRiskPreviewResult = {
  preview_at?: string;
  account_preflight: {
    market_symbol: string;
    direction: "long" | "short";
    requested_leverage: string;
    market_max_leverage: string;
    free_margin_usdt: string;
    committed_position_collateral_usdt: string;
    remaining_configured_allocation_usdt: string;
    max_margin_for_next_trade_usdt: string;
    open_positions: number;
    max_concurrent_positions: number;
    open_margin_orders: number;
    delegation_limit: string;
    delegation_limit_unit: string;
    account_preflight_passed: boolean;
    checks: Record<string, boolean>;
  };
  risk_preview: {
    risk_budget_usdt: string;
    estimated_stop_loss_usdt: string;
      margin_required_usdt: string;
    quantity: string;
    quantity_currency: string;
    estimated_risk_budget_utilization_pct: string;
    estimated_stop_loss_margin_pct: string;
    estimated_entry_fee_usdt: string;
    estimated_stop_exit_fee_usdt: string;
    take_profit_estimates: Array<{
      label: string;
      target_price: string;
      estimated_net_pnl_usdt: string;
      estimated_net_return_on_margin_pct: string;
    }>;
    daily_loss_guard_checked: boolean;
    order_book_checked: boolean;
    entry_depth_checked: boolean;
    exit_depth_checked: boolean;
    entry_average_fill_price: string;
    entry_depth_filled_quantity: string;
    entry_depth_levels_consumed: number;
    observed_entry_slippage_rate: string;
    entry_slippage_exceeds_setting: boolean;
    orderbook_spread_pct: string;
    depth_limited: boolean;
    visible_depth_quantity: string;
    max_visible_depth_utilization_pct: string;
    funding_or_renewal_fee_included: boolean;
    ready_for_manual_review: false;
    execution_authorized: false;
  };
  market_daily_position_fee_rate?: string | null;
  live_order_submitted: false;
  funds_reserved: false;
};

type MainOrderReviewResponse = {
  order_id: number;
  client_reference: string;
  state: "review_required";
  created: boolean;
  confirmation_available: false;
  execution_authorized: false;
  live_order_submitted: false;
};

type MarketCalendarStatus = {
  observed_at: string;
  markets: Array<{ symbol: string; reference_market: string; is_closed: boolean; closure_reason: string | null }>;
  quote_freshness_checked: false;
};

type MainOpportunityResult = {
  scan_at: string;
  analysis_configuration: {
    symbols: string[];
    analyzer_timeframes: string[];
    direction_filter: string;
    risk_profile: string;
    strategy: string;
    max_leverage: number;
  };
  ranked_candidates: MainOpportunityCandidate[];
  blocked_candidates: MainOpportunityCandidate[];
  candidate_count: number;
  screenable_count: number;
  blocked_count: number;
  analysis_errors: { symbol: string; reason: string }[];
  execution_authorized: false;
};

type MarginMarketRow = {
  symbol: string;
  ticker: string;
  market_supported: boolean;
  market_active?: boolean | null;
  buy_enabled?: boolean | null;
  sell_enabled?: boolean | null;
  max_leverage?: string | null;
  daily_position_fee_rate?: string | null;
  buy_position_fee_rate?: string | null;
  sell_position_fee_rate?: string | null;
  pool_status?: "active" | "active_capacity_unknown" | "exhausted" | "inactive" | "unknown";
  pool_available_capacity?: string | null;
  matching_pool_count?: number;
  public_market_gate_passed?: boolean;
  execution_authorized?: boolean;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const MAIN_DEFAULT_SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT", "XAUTUSDT"] as const;
const MAIN_SUPPORTED_TIMEFRAMES = ["۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت"] as const;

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

const toRiskProfileId = (value: "conservative" | "aggressive" | "high_leverage"): RiskProfileId =>
  value === "conservative" ? "conservative" : value === "high_leverage" ? "aggressive" : "balanced";
const fromRiskProfileId = (value: RiskProfileId): "conservative" | "aggressive" | "high_leverage" =>
  value === "conservative" ? "conservative" : value === "aggressive" ? "high_leverage" : "aggressive";

function networkAwareError(error: unknown, fallback: string): string {
  if (error instanceof TypeError && /failed to fetch|networkerror|load failed|network error/i.test(error.message)) {
    return "ارتباط با سرور تریدمون برقرار نشد؛ وضعیت اتصال نوبیتکس و حساب دمو تغییر نکرده است. چند لحظه بعد دوباره تلاش کنید.";
  }
  if (error instanceof Error) {
    const message = error.message.trim();
    if (!message) return fallback;
    if (/[\u0600-\u06FF]/.test(message)) return message;
    const translated = errorText(message);
    return translated.startsWith("عملیات کامل نشد؛") ? fallback : translated;
  }
  if (typeof error === "string" && error.trim()) {
    const translated = errorText(error.trim());
    return translated.startsWith("عملیات کامل نشد؛") ? fallback : translated;
  }
  if (typeof error === "object" && error !== null) {
    const detail = (error as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof detail === "string" && detail.trim()) {
      const translated = errorText(detail.trim());
      return translated.startsWith("عملیات کامل نشد؛") ? fallback : translated;
    }
  }
  return fallback;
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
    unsupported_permission_requested: "یکی از مجوزهای انتخاب‌شده پشتیبانی نمی‌شود؛ مجوزها را مطابق فهرست نوبیتکس انتخاب کنید.",
    nobitex_user_inactive: "حساب نوبیتکس غیرفعال است یا دسترسی آن محدود شده است.",
    nobitex_authentication_failed: "احراز هویت API Key در نوبیتکس ناموفق بود؛ کلید و زمان سیستم را بررسی کنید.",
    credential_encryption_not_configured: "رمزنگاری امن در سرور هنوز پیکربندی نشده است.",
    credential_encryption_unavailable: "سرویس رمزنگاری موقتاً در دسترس نیست.",
    credential_decryption_failed: "اطلاعات اتصال قابل خواندن نیست؛ اتصال نوبیتکس را دوباره ثبت کنید.",
    nobitex_key_verification_failed: "اعتبارسنجی کلید نوبیتکس ناموفق بود.",
    nobitex_request_rejected: "نوبیتکس درخواست را نپذیرفت؛ وضعیت کلید و مجوزهای انتخاب‌شده را در پنل صرافی بررسی کنید.",
    paper_candidate_not_available: "در بررسی تازه، برای این نماد و بازه زمانی سیگنال قابل ثبت پیدا نشد.",
    paper_account_mode_inactive: "حساب دمو فعال نیست؛ برای ثبت موقعیت، حساب دمو را انتخاب کنید.",
    invalid_max_margin_per_trade_mode: "روش تعیین وجه تضمین هر معامله معتبر نیست.",
    paper_market_not_publicly_available: "وضعیت عمومی بازار برای ثبت موقعیت تأیید نشد؛ اطلاعات بازار را تازه‌سازی کنید.",
    paper_market_not_listed: "این نماد در فهرست بازارهای تعهدی نوبیتکس وجود ندارد.",
    paper_market_inactive: "بازار این نماد در نوبیتکس غیرفعال است.",
    paper_market_status_unknown: "وضعیت فعال بودن این بازار از نوبیتکس تأیید نشد.",
    paper_market_not_available: "این نماد در فهرست بازارهای فعال نوبیتکس پیدا نشد؛ فهرست بازارها را تازه‌سازی کنید.",
    paper_market_leverage_unknown: "سقف اهرم این نماد از نوبیتکس قابل تأیید نیست.",
    paper_market_metadata_unavailable: "اطلاعات بازار نوبیتکس برای محاسبه حجم کامل دریافت نشد؛ دوباره تلاش کنید.",
    paper_exchange_constraints_unavailable: "محدودیت‌های اجرای این بازار از نوبیتکس دریافت نشد؛ ثبت موقعیت متوقف شد.",
    market_side_not_verified: "فعال بودن جهت خرید یا فروش این نماد از نوبیتکس تأیید نشد.",
    paper_user_delegation_capacity_exceeded: "ظرفیت وکالت حساب نوبیتکس برای حجم این موقعیت کافی نیست.",
    paper_order_below_exchange_minimum: "حداقل مبلغ سفارش تعهدی 0.5 USDT است و حجم محاسبه‌شده به این حداقل نمی‌رسد.",
    paper_market_closed_reference: "بازار مرجع XAUT بسته است؛ ورود جدید متوقف شد.",
    main_market_closed_reference: "بازار مرجع XAUT بسته است؛ بررسی متوقف شد.",
    main_market_data_stale_or_unavailable: "داده تازه بازار در دسترس نیست؛ ورود متوقف شد.",
    exchange_orderbook_timestamp_missing_or_invalid: "زمان دفتر سفارش معتبر نیست؛ ورود متوقف شد.",
    exchange_orderbook_timestamp_in_future: "زمان دفتر سفارش نامعتبر است؛ ورود متوقف شد.",
    exceeds_nobitex_max_leverage: "اهرم درخواستی از سقف عمومی نوبیتکس بیشتر است.",
    exceeds_nobitex_market_max_leverage: "اهرم انتخابی از سقف مجاز همین نماد در نوبیتکس بیشتر است.",
    market_side_disabled: "جهت خرید یا فروش انتخاب‌شده در این بازار غیرفعال است.",
    requested_leverage_exceeds_user_limit: "اهرم انتخابی از سقفی که در تنظیمات ریسک تعیین کرده‌اید بیشتر است.",
    high_leverage_acknowledgement_required: "برای اهرم بالاتر از 5.5 برابر، پذیرش جداگانه ریسک الزامی است.",
    paper_orderbook_snapshot_stale: "اطلاعات سفارش‌های بازار به‌روز نیست؛ دوباره تلاش کنید.",
    paper_market_data_stale_or_unavailable: "کندل تازه در دسترس نیست؛ ورود متوقف شد.",
    paper_entry_price_drift_exceeded: "قیمت از محدوده سیگنال فاصله گرفته؛ ورود متوقف شد.",
    main_entry_price_drift_exceeded: "قیمت بازار بیش از حد مجاز (slippage_rate، پیش‌فرض 0.05٪) از قیمت ورود فاصله گرفته است؛ پیش‌نمایش را تازه‌سازی کنید یا حد لغزش را در تنظیمات بررسی کنید.",
    paper_entry_price_outside_signal_range: "قیمت از محدوده ورود سیگنال خارج شده است.",
    paper_signal_reference_geometry_invalid: "قیمت مرجع، حدضرر و حدسود سیگنال با هم سازگار نیستند؛ ورود متوقف شد.",
    insufficient_orderbook_depth: "عمق سفارش برای حجم انتخابی کافی نیست.",
    paper_execution_cost_profile_required: "ابتدا برآورد کارمزد و اختلاف احتمالی قیمت را در تنظیمات ذخیره کنید.",
    main_margin_exceeds_allocation: "حداکثر مارجین هر موقعیت نمی‌تواند از بودجه معاملات اصلی بیشتر باشد.",
    main_risk_per_trade_out_of_range: "ریسک هر موقعیت اصلی باید بین 0.1 تا 2 درصد باشد.",
    main_daily_loss_out_of_range: "حد زیان روزانه معاملات اصلی باید بین 0.5 تا 10 درصد باشد.",
    main_concurrent_position_limit_out_of_range: "حداکثر 8 موقعیت می‌تواند هم‌زمان باز باشد.",
    main_daily_entry_limit_out_of_range: "تعداد ورودهای جدید روزانه باید بین 1 تا 10 باشد.",
    main_leverage_limit_out_of_range: "حداکثر اهرم معاملات اصلی بین 1 تا 10 است.",
    main_leverage_half_step_required: "اهرم باید با گام‌های 0.5 انتخاب شود؛ مانند 2.5x.",
    leverage_half_step_required: "اهرم انتخابی باید در گام‌های 0.5 باشد.",
    invalid_leverage_half_step: "اهرم باید در گام‌های 0.5 و بین 1 تا 10 باشد.",
    invalid_main_risk_profile: "پروفایل ریسک معاملات اصلی معتبر نیست.",
    main_leverage_outside_risk_profile: "اهرم انتخاب‌شده با بازه پروفایل ریسک سازگار نیست.",
    main_high_leverage_acknowledgement_required: "برای اهرم 6 تا 10، تأیید صریح ریسک اهرم بالا الزامی است.",
    invalid_main_risk_acknowledgement: "تأیید ریسک باید به‌صورت معتبر ثبت شود.",
    main_aggregate_risk_exceeds_daily_loss: "مجموع ریسک موقعیت‌های هم‌زمان از حد زیان روزانه بیشتر است.",
    invalid_main_symbols: "فهرست نمادها نامعتبر یا دارای موارد تکراری است.",
    invalid_main_timeframes: "بازه‌های تحلیل نامعتبر یا تکراری هستند.",
    invalid_main_direction: "جهت مجاز معاملات اصلی معتبر نیست.",
    invalid_main_analysis_risk_profile: "پروفایل تحلیل سوئینگ معتبر نیست.",
    invalid_main_breakeven_setting: "تنظیم انتقال حد ضرر به نقطه سربه‌سر معتبر نیست.",
    manual_order_approval_must_remain_enabled: "تأیید دستی سفارش‌های اصلی قابل غیرفعال‌کردن نیست.",
    main_integer_limits_required: "سقف تعداد موقعیت، ورود روزانه و اهرم باید عدد صحیح باشد.",
    invalid_max_margin_per_trade_usdt: "حداکثر مارجین هر موقعیت باید عددی مثبت و معتبر باشد.",
    invalid_fee_rate: "نرخ کارمزد هر سمت معتبر نیست؛ نمونه نرخ پایه 0.0013 است.",
    invalid_slippage_rate: "نرخ لغزش قیمت معتبر نیست؛ مقدار باید بین صفر تا 0.05 باشد.",

    paper_execution_cost_profile_invalid: "مقادیر هزینه‌های معامله معتبر نیستند؛ آن‌ها را بررسی کنید.",
    trade_timestamp_missing: "زمان آخرین معامله دریافت نشده است.",
    trade_too_old: "زمان آخرین معامله قدیمی است.",
    last_trade_unavailable_or_stale: "قیمت آخرین معامله تازه نیست.",
    paper_risk_settings_required: "ابتدا محدودیت‌های سرمایه و زیان را ذخیره کنید.",
    paper_risk_settings_invalid: "محدودیت‌های سرمایه و زیان معتبر نیستند؛ مقادیر را بررسی کنید.",
    aggregate_open_risk_exceeds_daily_loss_limit: "ریسک موقعیت‌های باز از سقف زیان روزانه بیشتر است.",
    allocation_exceeds_paper_equity: "بودجه از سرمایه اولیه دمو بیشتر است؛ ابتدا موقعیت‌ها را ببندید.",
    per_trade_margin_exceeds_allocation: "مبلغ کنارگذاشته‌شده برای هر معامله از بودجه معاملات بیشتر است؛ درصد آن را کاهش دهید.",
    per_trade_margin_pct_out_of_range: "سهم سرمایه هر معامله باید بین 0.1 تا 100 درصد باشد.",
    risk_per_trade_out_of_range: "ریسک هر معامله باید بین 0.1 تا 2 درصد باشد.",
    daily_loss_limit_out_of_range: "حداکثر زیان روزانه باید بین 0.5 تا 10 درصد سرمایه باشد.",
    leverage_outside_risk_profile: "اهرم انتخاب‌شده با پروفایل ریسک سازگار نیست؛ پروفایل یا اهرم را تغییر دهید.",
    invalid_risk_profile: "پروفایل ریسک معتبر نیست.",
    invalid_allocation_usdt: "سرمایه اختصاصی باید عددی مثبت و معتبر باشد.",
    invalid_max_margin_per_trade_pct: "درصد وجه تضمین هر معامله معتبر نیست.",
    invalid_risk_per_trade_pct: "درصد زیان هر معامله معتبر نیست.",
    invalid_max_daily_loss_pct: "درصد حد زیان روزانه معتبر نیست.",
    invalid_max_leverage: "اهرم انتخاب‌شده معتبر نیست.",
    invalid_breakeven_stop_setting: "تنظیم انتقال حد ضرر معتبر نیست.",
    concurrent_position_limit_out_of_range: "تعداد موقعیت‌های هم‌زمان از محدوده مجاز حساب خارج است؛ سقف مجاز را در تنظیمات حساب بررسی کنید.",
    daily_trade_limit_out_of_range: "تعداد ورودهای روزانه از محدوده مجاز حساب خارج است؛ سقف مجاز را در تنظیمات حساب بررسی کنید.",
    trading_bot_subscription_required: "برای استفاده از مرکز ربات، اشتراک اختصاصی ربات لازم است.",
    trading_bot_addon_required: "اشتراک یک‌ماهه ربات برای حساب شما فعال نیست.",
    invalid_wallet_percentage: "درصد واردشده معتبر نیست؛ عددی بین 0.1 تا 100 وارد کنید.",
    wallet_percentage_out_of_range: "درصد سرمایه باید بین 0.1 تا 100 باشد.",
    margin_wallet_usdt_valuation_incomplete: "ارزش موجودی قابل استفاده نوبیتکس کامل دریافت نشد؛ موجودی را تازه‌سازی کنید یا مبلغ ثابت وارد کنید.",
    wallet_available_equity_zero: "موجودی قابل استفاده برای ساخت حساب دمو کافی نیست.",
    wallet_equity_out_of_range: "مبلغ محاسبه‌شده خارج از محدوده مجاز است.",
    wallet_available_equity_below_precision: "مبلغ محاسبه‌شده بسیار کم است؛ درصد بیشتری انتخاب کنید.",
    paper_session_creation_failed: "ساخت حساب دمو در سرور انجام نشد؛ کمی بعد دوباره تلاش کنید.",
    active_paper_session_exists: "یک حساب دمو فعال دارید؛ برای تغییر سرمایه ابتدا آن را متوقف کنید.",
    active_paper_session_required: "ابتدا یک حساب دمو فعال ایجاد کنید.",
    initial_equity_required: "مبلغ سرمایه اولیه را وارد کنید.",
    invalid_initial_equity: "سرمایه اولیه باید عددی مثبت و معتبر باشد.",
    paper_provider_not_enabled: "این روش اتصال در حال حاضر پشتیبانی نمی‌شود.",
    paper_user_not_found: "حساب کاربری پیدا نشد؛ دوباره وارد شوید.",
    paper_session_not_active: "این حساب دمو فعال نیست؛ صفحه را تازه‌سازی کنید.",
    paper_session_config_invalid: "تنظیمات حساب دمو معتبر نیست؛ صفحه را تازه‌سازی کنید.",
    no_required_favourite_margin_markets_available: "در حال حاضر هیچ‌یک از نمادهای اصلی تریدمون در بازار تعهدی فعال نوبیتکس قابل بررسی نیست.",
    required_favourite_margin_markets_unavailable: "یک یا چند نماد اصلی فعلاً در دسترس نیستند؛ فهرست بازارها را تازه‌سازی کنید.",
    nobitex_market_universe_unavailable: "دریافت فهرست بازارهای تعهدی نوبیتکس موقتاً ممکن نیست؛ کمی بعد دوباره تلاش کنید.",
    nobitex_market_catalog_unavailable: "اطلاعات بازارهای تعهدی نوبیتکس کامل نیست؛ فرصت‌ها فعلاً قابل بررسی نیستند.",
    wallet_snapshot_unavailable: "دریافت موجودی کیف‌پول ناموفق بود؛ اتصال نوبیتکس را تازه‌سازی کنید و دوباره تلاش کنید.",
    nobitex_api_key_invalid: "کلید اتصال نوبیتکس معتبر نیست یا دسترسی خواندن موجودی ندارد.",
    wallet_balance_unavailable: "دریافت موجودی ناموفق بود؛ اتصال نوبیتکس را بررسی کنید.",
    position_snapshot_unavailable: "دریافت موقعیت‌های تعهدی از نوبیتکس ناموفق بود؛ دوباره تلاش کنید.",
    main_settings_required: "ابتدا تنظیمات معاملات اصلی را ذخیره کنید.",
    main_settings_require_review: "تنظیمات اصلی را بازبینی و دوباره ذخیره کنید.",
    main_market_selection_requires_update: "این بازار دیگر در فهرست فعال نوبیتکس نیست؛ نمادها را در تنظیمات تازه‌سازی کنید.",
    main_symbol_not_selected: "این نماد در تنظیمات حساب اصلی انتخاب نشده است.",
    main_direction_not_selected: "این جهت معامله در تنظیمات حساب اصلی مجاز نیست.",
    main_market_inactive: "بازار انتخاب‌شده در نوبیتکس فعال نیست.",
    main_market_status_unknown: "وضعیت فعال بودن بازار از نوبیتکس مشخص نیست؛ بررسی متوقف شد.",
    main_liquidity_pool_inactive: "استخر نقدینگی این بازار غیرفعال است.",
    main_margin_wallet_status_unknown: "پاسخ کیف‌پول تعهدی وضعیت معتبر ندارد.",
    main_positions_status_unknown: "پاسخ موقعیت‌های باز وضعیت معتبر ندارد.",
    main_positions_incomplete: "فهرست موقعیت‌های باز کامل نیست؛ بررسی متوقف شد.",
    main_delegation_status_unknown: "پاسخ سقف وکالت از نوبیتکس معتبر نیست.",
    main_market_side_disabled: "جهت خرید یا فروش این بازار در نوبیتکس غیرفعال است.",
    main_market_leverage_unknown: "سقف اهرم این بازار از نوبیتکس قابل تأیید نیست.",
    requested_leverage_exceeds_market_limit: "اهرم انتخابی از سقف مجاز این بازار بیشتر است.",
    main_margin_wallet_unavailable: "اطلاعات کیف‌پول تعهدی دریافت نشد.",
    main_margin_usdt_balance_ambiguous: "موجودی تتر کیف‌پول تعهدی قابل تشخیص نیست.",
    main_margin_free_balance_unknown: "موجودی آزاد تتر مشخص نیست؛ بررسی متوقف شد.",
    main_positions_unavailable: "فهرست موقعیت‌های باز دریافت نشد.",
    main_position_collateral_unknown: "وجه تضمین موقعیت‌های باز مشخص نیست؛ بررسی متوقف شد.",
    main_open_orders_unknown: "وضعیت سفارش‌های باز مشخص نیست.",
    main_delegation_limit_unavailable: "سقف وکالت این بازار از نوبیتکس دریافت نشد.",
    main_delegation_limit_unknown: "سقف وکالت این اهرم مشخص نیست؛ اهرم پایین‌تر را بررسی کنید.",
    main_delegation_limit_exhausted: "ظرفیت وکالت کافی نیست؛ اهرم پایین‌تر یا ظرفیت آزاد لازم است.",
    main_account_preflight_unavailable: "داده‌های بررسی حساب کامل نیست؛ دوباره تلاش کنید.",
    main_candidate_no_longer_valid: "سیگنال از زمان اسکن تغییر کرده یا دیگر معتبر نیست؛ دوباره فرصت‌ها را بررسی کنید.",
    main_risk_preview_unavailable: "محاسبه حجم و سود و زیان با داده‌های تازه کامل نشد؛ دوباره تلاش کنید.",
    main_account_preflight_blocked: "محدودیت حساب مانع این معامله است؛ موجودی و سفارش‌ها را بررسی کنید.",
    main_open_margin_orders_present: "سفارش تعهدی باز وجود دارد؛ ابتدا وضعیت آن را در نوبیتکس بررسی کنید.",
    main_allocation_exhausted: "بودجه اختصاص‌یافته به معاملات اصلی با موقعیت‌های باز مصرف شده است.",
    main_margin_capacity_exhausted: "موجودی آزاد یا سقف وجه تضمین برای معامله جدید کافی نیست.",
    main_position_capacity_exhausted: "سقف تعداد موقعیت‌های هم‌زمان تکمیل شده است.",
    main_take_profit_levels_unavailable: "اهداف سود معتبر برای محاسبه خالص در دسترس نیستند.",
    main_risk_budget_exceeded: "محاسبه محافظه‌کارانه از بودجه ریسک مجاز عبور کرد و متوقف شد.",
    main_timeframe_not_selected: "این تایم‌فریم در تنظیمات حساب اصلی انتخاب نشده است.",
    main_orderbook_depth_insufficient: "عمق سفارش برای حجم محاسبه‌شده کافی نیست.",
    main_orderbook_slippage_not_converged: "لغزش قیمت در عمق سفارش پایدار نشد؛ برای جلوگیری از برآورد نادرست محاسبه متوقف شد.",
    main_position_close_has_open_orders: "برای این موقعیت سفارش خروج باز وجود دارد؛ ابتدا وضعیت آن سفارش‌ها را در نوبیتکس بررسی کنید.",
    main_position_close_depth_insufficient: "حجم کامل موقعیت در بهترین قیمت دفتر سفارش موجود نیست.",
    main_position_close_quote_changed: "قیمت یا مقدار موقعیت تغییر کرده است؛ پیش‌نمایش تازه بگیرید.",
    main_position_close_quote_stale: "اطلاعات دفتر سفارش قدیمی است؛ دوباره تلاش کنید.",
    main_position_close_market_data_unavailable: "داده بازار برای محاسبه قیمت خروج در دسترس نیست.",
    main_position_close_market_unsupported: "بازار این موقعیت برای بستن از تریدمون پشتیبانی نمی‌شود.",
    main_position_close_preview_required: "ابتدا پیش‌نمایش تازه بستن موقعیت را دریافت کنید.",

    orderbook_unavailable: "دفتر سفارش تازه نوبیتکس دریافت نشد.",
    orderbook_wrong_source: "منبع دفتر سفارش با بازار انتخاب‌شده مطابقت ندارد.",
    nobitex_market_metadata_unavailable: "اطلاعات بازارهای تعهدی از نوبیتکس دریافت نشد؛ کمی بعد دوباره تلاش کنید.",
    paper_entry_kill_switch_active: "کلید توقف ورودهای دمو فعال است.",
    paper_entry_unexpected_failure: "ثبت موقعیت کامل نشد؛ در صورت تکرار، زمان خطا را برای پشتیبانی بفرستید.",
    paper_daily_risk_baseline_unavailable: "مبنای محاسبه ریسک روزانه در دسترس نیست؛ اطلاعات حساب دمو را تازه‌سازی کنید.",
    paper_session_mode_not_safe: "حساب دمو در حالت ایمن نیست؛ پیش از ثبت موقعیت، وضعیت حساب را بررسی کنید.",
    paper_symbol_not_selected: "این نماد در فهرست نمادهای مجاز حساب انتخاب نشده است.",
    paper_timeframe_not_selected: "این تایم‌فریم در تنظیمات پایش بازار انتخاب نشده است.",
    paper_candidate_direction_invalid: "جهت سیگنال برای ثبت موقعیت معتبر نیست.",
    paper_candidate_direction_changed: "جهت تحلیل تازه با فرصت اسکن‌شده متفاوت بود؛ برای جلوگیری از ثبت موقعیت ناهم‌جهت، این فرصت رد شد.",
    paper_expected_direction_required: "جهت فرصت اسکن‌شده همراه درخواست ورود ارسال نشده است؛ این چرخه ورود خودکار متوقف شد.",
    paper_analysis_profile_changed: "پروفایل تحلیل از زمان اسکن تغییر کرده است؛ فرصت قدیمی برای ورود استفاده نشد.",
    paper_analysis_profile_invalid: "پروفایل تحلیل ذخیره‌شده معتبر نیست؛ تنظیمات فرصت‌ها را دوباره ذخیره کنید.",
    paper_direction_preference_invalid: "تنظیم جهت‌های مجاز معامله معتبر نیست.",
    paper_direction_not_selected: "این جهت معامله در تنظیمات حساب مجاز نیست.",
    paper_position_size_too_small: "حجم محاسبه‌شده صفر یا نامعتبر است؛ قیمت، حد ضرر، ریسک و وجه تضمین را بازبینی کنید.",
    paper_allocation_exhausted: "کل بودجه تخصیص‌یافته در موقعیت‌های باز قبلی مصرف شده است؛ پس از آزادشدن مارجین می‌توانید موقعیت جدید ثبت کنید.",
    paper_take_profit_ladder_unavailable: "اهداف سود معتبر برای این سیگنال در دسترس نیستند.",
    paper_depth_fill_reconciliation_failed: "قیمت و عمق سفارش در لحظه ثبت با هم سازگار نبودند؛ بازار را دوباره بررسی کنید.",
    paper_equity_unavailable: "ارزش جاری حساب دمو در دسترس نیست.",
    daily_loss_baseline_unavailable: "مبنای محاسبه زیان روزانه در دسترس نیست؛ کمی بعد دوباره تلاش کنید.",
    paper_auto_entry_active_manual_entry_blocked: "ورود خودکار فعال است؛ ابتدا آن را متوقف کنید تا ثبت دستی دوباره فعال شود.",
    paper_auto_entry_no_candidate: "در این چرخه فرصت واجد شرایطی پیدا نشد.",
    paper_bot_subscription_inactive: "اشتراک ربات فعال نیست؛ ورود خودکار متوقف شد.",
    paper_position_worker_not_enabled: "مدیریت خودکار معاملات باز در سرور فعال نیست.",
    paper_auto_entry_worker_not_enabled: "ورود خودکار به معاملات دمو در سرور فعال نیست.",
    
    paper_kill_switch_active: "ابتدا کلید توقف ورودهای جدید را بردارید.",
    paper_auto_entry_prerequisites_invalid: "تنظیمات ریسک، هزینه یا فهرست نمادهای مجاز کامل و معتبر نیست.",
    insufficient_target_price_depth: "قیمت هدف لمس شده، اما حجم کافی در دفتر سفارش برای اجرای کامل هدف وجود ندارد.",
    target_quantity_below_amount_precision: "مقدار این مرحله از حد دقت مجاز بازار کمتر است؛ موقعیت بدون ثبت معاملهٔ ساختگی باز می‌ماند.",
    target_quantity_below_exchange_minimum: "ارزش این حد سود جزئی کمتر از حداقل مشاهده‌شده 0.5 USDT است؛ حد سود نهایی می‌تواند کل مانده موقعیت را تسویه کند.",
    position_market_amount_step_invalid: "گام مجاز مقدار معامله برای این نماد معتبر نیست؛ محاسبهٔ خروج متوقف شد.",
    stop_and_take_profit_both_triggered: "حد سود و ضرر هم‌زمان دیده شدند؛ برای جلوگیری از ثبت نتیجه حدسی، خروج متوقف شد.",
    stop_triggered_but_no_executable_depth: "حد ضرر فعال شده اما در دفتر سفارش حجم قابل‌اجرای کافی وجود ندارد.",
    paper_position_already_open: "برای این نماد یک موقعیت دمو باز دارید؛ ابتدا همان موقعیت را ببندید.",
    stop_loss_geometry_invalid: "حد ضرر این سیگنال نسبت به جهت و قیمت ورود معتبر نیست؛ این فرصت برای ثبت کنار گذاشته شد.",
    paper_position_not_open: "این موقعیت قبلاً بسته شده یا دیگر باز نیست.",
    paper_close_orderbook_depth_unavailable: "برای بستن موقعیت، عمق سفارش کافی در دسترس نیست.",

  };
  if (code.startsWith("paper_account_margin_constraint:")) {
    return "اهرم یا ظرفیت وکالت این حساب برای این نماد و جهت معامله در نوبیتکس تأیید نشد؛ اهرم پایین‌تر یا ظرفیت آزاد را بررسی کنید.";
  }
  if (code.startsWith("paper_entry_blocked:")) {
    const reasonMessages: Record<string, string> = {
      paper_allocation_exceeded: "مجموع مارجین موقعیت‌های باز و موقعیت جدید از بودجه تخصیص‌یافته بیشتر می‌شود.",
      allocation_exceeded: "مجموع مارجین موقعیت‌های باز و موقعیت جدید از بودجه تخصیص‌یافته بیشتر می‌شود.",
      paper_equity_insufficient: "موجودی جاری برای مارجین موقعیت جدید کافی نیست.",
      available_equity: "موجودی جاری برای مارجین موقعیت جدید کافی نیست.",
      per_trade_margin_exceeded: "مارجین پیشنهادی از سقف هر معامله بیشتر است.",
      concurrent_position_limit_reached: "سقف موقعیت‌های هم‌زمان حساب تکمیل شده است؛ یکی از موقعیت‌های باز را ببندید یا سقف مجاز حساب را در تنظیمات بررسی کنید.",
      daily_trade_limit_reached: "سقف تعداد ورود روزانه تکمیل شده است.",
      daily_loss_limit_reached: "حداکثر زیان روزانه حساب فعال شده است.",
      requested_leverage_exceeds_user_limit: "اهرم درخواستی از سقف مجاز حساب بیشتر است.",
      leverage: "اهرم درخواستی از سقف مجاز حساب بیشتر است.",
      mandatory_stop_loss_missing: "حد ضرر معتبر برای این موقعیت وجود ندارد.",
      stop_loss: "حد ضرر معتبر برای این موقعیت وجود ندارد.",
      market_data_not_fresh: "داده بازار به‌روز نیست.",
      market_data: "داده بازار به‌روز نیست.",
      market_not_enabled: "بازار در حال حاضر برای این جهت فعال نیست.",
      market_status: "بازار در حال حاضر برای این جهت فعال نیست.",
      paper_entry_kill_switch_active: "کلید توقف ورودهای جدید فعال است.",
      kill_switch: "کلید توقف ورودهای جدید فعال است.",
    };
    const reasons = code.slice("paper_entry_blocked:".length).split(",")
      .map((reason) => reasonMessages[reason] || reason)
      .filter(Boolean);
    return reasons.length
      ? "ثبت موقعیت انجام نشد: " + reasons.join("؛ ")
      : "ثبت موقعیت با محدودیت‌های فعلی حساب امکان‌پذیر نیست؛ تنظیمات ریسک را بررسی کنید.";
  }
  if (code.startsWith("تعداد درخواست زیاد است")) {
    return `${code}؛ پس از پایان زمان اعلام‌شده دوباره تلاش کنید.`;
  }
  return messages[code] || "عملیات کامل نشد؛ این خطا لزوماً مربوط به اتصال نوبیتکس نیست. چند لحظه بعد دوباره تلاش کنید و در صورت تکرار، زمان خطا را برای پشتیبانی ثبت کنید.";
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


const BOT_TIMEFRAME_LABELS: Record<string, string> = {
  "۵ دقیقه": "5m",
  "۱۵ دقیقه": "15m",
  "۳۰ دقیقه": "30m",
  "۱ ساعت": "1h",
};

function formatBotTimeframe(value?: string | null): string {
  return value ? BOT_TIMEFRAME_LABELS[value] || value : "—";
}

function historicalMatchLabel(level: string): string {
  const labels: Record<string, string> = {
    exact: "همخوانی نماد، بازه زمانی، اطمینان و جهت معامله",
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
    insufficient_historical_sample: "کمتر از 20 سیگنال تاریخی هم‌گروه",
    insufficient_realized_outcome_sample: "کمتر از 20 نتیجه تحقق‌یافته معتبر",
    historical_net_expectancy_unavailable: "میانگین سود مورد انتظار خالص تاریخی موجود نیست",
    historical_net_expectancy_not_positive: "میانگین سود مورد انتظار خالص تاریخی مثبت نیست",
    historical_profit_factor_unavailable: "ضریب سودآوری تاریخی موجود نیست",
    historical_profit_factor_below_threshold: "نسبت سود به زیان تاریخی کمتر از 1 است",
    historical_drawdown_unavailable: "داده افت سرمایه تاریخی موجود نیست",
    historical_win_rate_unavailable: "نرخ رسیدن به هدف در سوابق موجود نیست",
    historical_win_rate_below_threshold: "نرخ رسیدن به هدف در سوابق کمتر از حداقل 50٪ است",
    candidate_net_rr_below_threshold: "نسبت سود به زیان خالص کمتر از 1 است",
    historical_planned_rr_unavailable: "نسبت سود به زیان تاریخی موجود نیست",
    historical_planned_rr_below_threshold: "نسبت سود به زیان تاریخی کمتر از 1 است",
    candidate_direction_unavailable: "جهت معامله مشخص نیست",
    candidate_regime_unavailable: "رژیم بازار مشخص نیست",
    candidate_strategy_unavailable: "استراتژی تحلیل مشخص نیست",
    candidate_risk_profile_unavailable: "پروفایل ریسک مشخص نیست",
  };
  return labels[reason] || reason;
}

function autoEntryReasonLabel(reason: string): string {
  const code = reason.trim();
  if (!code) return "دلیل ورود خودکار ثبت نشده است.";
  if (/[آ-ی]/.test(code)) return code;

  const filterLabels: Record<string, string> = {
    direction_not_selected: "جهت معامله در تنظیمات حساب مجاز نیست.",
    symbol_not_selected: "نماد در فهرست نمادهای مجاز حساب انتخاب نشده است.",
    timeframe_not_selected: "این تایم‌فریم در تنظیمات پایش بازار انتخاب نشده است.",
    market_already_open: "برای این نماد موقعیت دمو باز دارید.",
  };
  if (filterLabels[code]) return filterLabels[code];

  const screeningLabel = screeningReasonLabel(code);
  if (screeningLabel !== code) return screeningLabel;

  const analysisLabel = analysisReasonLabel(code);
  if (analysisLabel !== code) return analysisLabel;

  return errorText(code);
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

function displayUsdtAmount(value: string | number | null | undefined): string {
  const formatted = displayAmount(value === null || value === undefined ? null : String(value), 3);
  if (formatted === "—") return formatted;
  const [integer, fraction = ""] = formatted.split(".");
  return `${integer}.${fraction.padEnd(3, "0")}`;
}

function displayUsdtPnl(value: string | number | null | undefined): string {
  const formatted = displayUsdtAmount(value);
  return Number(value) > 0 ? `+${formatted}` : formatted;
}

function displayCurrencyAmount(value: string | null | undefined, currency: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return String(currency || "").toUpperCase() === "USDT" ? displayUsdtAmount(value) : value;
}

function displayExchangePrice(value: string | null | undefined): string {
  if (value === null || value === undefined || value.trim() === "") return "—";
  const match = value.trim().replace(/,/g, "").match(/^([+-]?)(\d+)(?:\.(\d+))?$/);
  if (!match) return "—";
  const [, sign, rawInteger, rawFraction = ""] = match;
  const integer = rawInteger.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const fraction = rawFraction.replace(/0+$/, "");
  return `${sign}${integer}${fraction ? `.${fraction}` : ""}`;
}

function displayPnlPercent(pnl: string | null | undefined, margin: string | null | undefined): string {
  const profit = Number(pnl);
  const base = Number(margin);
  if (!Number.isFinite(profit) || !Number.isFinite(base) || base <= 0) return "—";
  const percent = (profit / base) * 100;
  return `${percent > 0 ? "+" : ""}${percent.toFixed(2)}٪`;
}

function getPriceLevelProgress(
  side: string,
  entryValue: string | null | undefined,
  markValue: string | null | undefined,
  levelValue: string | null | undefined,
  kind: "target" | "stop",
): number | null {
  const entry = Number(entryValue);
  const mark = Number(markValue);
  const level = Number(levelValue);
  if (![entry, mark, level].every(Number.isFinite) || entry <= 0 || mark <= 0 || level <= 0) return null;
  const normalizedSide = String(side).toLowerCase();
  if (normalizedSide !== "long" && normalizedSide !== "short") return null;
  let span = 0;
  let moved = 0;
  if (kind === "target") {
    span = normalizedSide === "long" ? level - entry : entry - level;
    moved = normalizedSide === "long" ? mark - entry : entry - mark;
  } else {
    span = normalizedSide === "long" ? entry - level : level - entry;
    moved = normalizedSide === "long" ? entry - mark : mark - entry;
  }
  if (span <= 0) return null;
  return Math.max(0, Math.min(100, (moved / span) * 100));
}

function pnlToneClass(value: string | null | undefined): string {
  const amount = Number(value);
  if (!Number.isFinite(amount) || amount === 0) return "text-slate-200";
  return amount > 0 ? "text-emerald-300" : "text-rose-300";
}

function displayPnl(value: string | null | undefined, maxFractionDigits = 3): string {
  const formatted = displayAmount(value ?? null, maxFractionDigits);
  return Number(value) > 0 ? `+${formatted}` : formatted;
}

export function TradingBotPanel() {
  const [activeBotView, setActiveBotView] = useState<"dashboard" | "settings" | "trading" | "reports" | "guide" | "main">("dashboard"); const [pendingTabSwitch, setPendingTabSwitch] = useState<"dashboard" | "settings" | "trading" | "reports" | "guide" | "main" | null>(null); const [tradeHistoryFilter, setTradeHistoryFilter] = useState<"all" | "today" | "week" | "month">("all"); const [selectedTradeIds, setSelectedTradeIds] = useState<string[]>([]);
  const [reportsSubtab, setReportsSubtab] = useState<"demo" | "main">("demo");
  const [paperPositionDisplayMode, setPaperPositionDisplayMode] = useState<"table" | "cards">("table");
  const [mainPositionDisplayMode, setMainPositionDisplayMode] = useState<"table" | "cards">("table");
  const [guideSubtab, setGuideSubtab] = useState<"general" | "demo" | "main">("general");
  const [activeAccountMode, setActiveAccountMode] = useState<"paper" | "main">("paper");
  const [mainAutoLeverage, setMainAutoLeverage] = useState(false);
  const [paperAutoLeverage, setPaperAutoLeverage] = useState(false);
  const [savedMainAutoLeverage, setSavedMainAutoLeverage] = useState(false);
  const [savedPaperAutoLeverage, setSavedPaperAutoLeverage] = useState(false);
  const mainAutoLeverageDirty = mainAutoLeverage !== savedMainAutoLeverage;
  const paperAutoLeverageDirty = paperAutoLeverage !== savedPaperAutoLeverage;

  useEffect(() => { const timer = window.setTimeout(() => {
    try {
      const storedMain = window.localStorage.getItem("trademun_main_auto_leverage");
      if (storedMain !== null) {
        const value = storedMain === "true";
        setMainAutoLeverage(value);
        setSavedMainAutoLeverage(value);
      }
      const storedPaper = window.localStorage.getItem("trademun_paper_auto_leverage");
      if (storedPaper !== null) {
        const value = storedPaper === "true";
        setPaperAutoLeverage(value);
        setSavedPaperAutoLeverage(value);
      }
    } catch {
      // Ignore storage access errors
    } }, 0); return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    const behavior = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
    window.scrollTo({ top: 0, behavior });
  }, [activeBotView, reportsSubtab, guideSubtab]);

  const [connection, setConnection] = useState<Connection | null>(null);
  const [walletTotalsUsdt, setWalletTotalsUsdt] = useState<WalletTotalsUsdt | null>(null);
  const [walletTotals, setWalletTotals] = useState<WalletTotals | null>(null);
  const [walletSnapshotAt, setWalletSnapshotAt] = useState<string | null>(null);
  const [marginMarkets, setMarginMarkets] = useState<MarginMarketRow[]>([]);
  const [positions, setPositions] = useState<MarginPositionRow[]>([]);
  const [positionsLoaded, setPositionsLoaded] = useState(false);
  const [positionsLoadError, setPositionsLoadError] = useState(false);
  const [positionsHasNext, setPositionsHasNext] = useState(false);
  const [selectedExternalClosePosition, setSelectedExternalClosePosition] = useState<ExternalNobitexPosition | null>(null);
  const [externalCloseQuote, setExternalCloseQuote] = useState<ExternalPositionCloseQuote | null>(null);
  const [externalClosePreviewLoading, setExternalClosePreviewLoading] = useState(false);
  const [externalCloseSubmitting, setExternalCloseSubmitting] = useState(false);
  const [externalCloseError, setExternalCloseError] = useState<string | null>(null);

  const externalCloseRequestId = useRef(0);

  const [mainPositionSort, setMainPositionSort] = useState<{ key: "symbol" | "side" | "collateral" | "leverage" | "liquidationPrice"; direction: "asc" | "desc" }>({ key: "symbol", direction: "asc" });
  const [paperSession, setPaperSession] = useState<PaperSession | null>(null);
  const [mainSettings, setMainSettings] = useState<MainTradingSettings | null>(null);
  const [mainSettingsDraft, setMainSettingsDraft] = useState<MainTradingSettings | null>(null);
  const [mainSymbolSearch, setMainSymbolSearch] = useState("");
  const [mainSettingsSaving, setMainSettingsSaving] = useState(false);
  const [mainSettingsConfigured, setMainSettingsConfigured] = useState(false);
  const [mainOpportunities, setMainOpportunities] = useState<MainOpportunityResult | null>(null);
  const [marketCalendarStatus, setMarketCalendarStatus] = useState<MarketCalendarStatus | null>(null);
  const [mainOpportunityLoading, setMainOpportunityLoading] = useState(false);
  const [mainPreflightResults, setMainPreflightResults] = useState<Record<string, MainRiskPreviewResult>>({});
  const [mainPreflightLoadingKey, setMainPreflightLoadingKey] = useState<string | null>(null);
  const [mainOrderReviewDrafts, setMainOrderReviewDrafts] = useState<Record<string, MainOrderReviewResponse>>({});
  const [mainOrderReviewSavingKey, setMainOrderReviewSavingKey] = useState<string | null>(null);
  const mainOrderReviewRequests = useRef(new Set<string>());
  const mainOrderReviewIdempotencyKeys = useRef(new Map<string, string>());
  const [mainDryRunOpen, setMainDryRunOpen] = useState(false);
  const [mainDryRunLoading, setMainDryRunLoading] = useState(false);
  const [mainDryRunError, setMainDryRunError] = useState<string | null>(null);
  const [mainDryRunData, setMainDryRunData] = useState<Record<string, unknown> | null>(null); const [mainGateStatus, setMainGateStatus] = useState<{ execution_authorized?: boolean; live_orders_enabled?: boolean; mode?: string; manual_approval_required?: boolean; withdrawals_enabled?: boolean; trade_allowlist_locked?: boolean; } | null>(null); useEffect(() => { if (activeAccountMode !== "main") return; let cancelled = false; api.get<{ execution_authorized?: boolean; live_orders_enabled?: boolean; mode?: string; manual_approval_required?: boolean; withdrawals_enabled?: boolean; trade_allowlist_locked?: boolean; }>("/trading-bot/main/gate-status").then((res) => { if (!cancelled) setMainGateStatus(res.data ?? null); }).catch(() => { if (!cancelled) setMainGateStatus(null); }); return () => { cancelled = true; }; }, [activeAccountMode]);
  const [mainEntrySubmitting, setMainEntrySubmitting] = useState(false);
  const mainEntryIdempotencyKeys = useRef(new Map<string, string>());
  const [mainOpenOrders, setMainOpenOrders] = useState<Array<{ order_id?: string | number | null; symbol?: string; side?: string; type?: string; price?: string; amount?: string; matched_amount?: string; status?: string; created_at?: string | null; }>>([]);
  const [mainTradeHistory, setMainTradeHistory] = useState<Array<{ position_id?: string | number | null; symbol?: string; side?: string; leverage?: string; entry_price?: string; exit_price?: string; amount?: string; collateral?: string; realized_pnl?: string; is_estimated_pnl?: boolean; status?: string; opened_at?: string | null; closed_at?: string | null; }>>([]); const [tradeFilterNowMs, setTradeFilterNowMs] = useState<number>(0); const filteredMainTradeHistory = useMemo(() => { if (tradeHistoryFilter === "all" || tradeFilterNowMs === 0) return mainTradeHistory; const todayStart = new Date(tradeFilterNowMs); todayStart.setHours(0, 0, 0, 0); const cutoff = tradeHistoryFilter === "today" ? todayStart.getTime() : tradeHistoryFilter === "month" ? tradeFilterNowMs - 30 * 24 * 60 * 60 * 1000 : tradeFilterNowMs - 7 * 24 * 60 * 60 * 1000; return mainTradeHistory.filter((trade) => { if (!trade.closed_at) return false; const ts = new Date(trade.closed_at).getTime(); return Number.isFinite(ts) && ts >= cutoff; }); }, [mainTradeHistory, tradeHistoryFilter, tradeFilterNowMs]); const tradeHistoryFilteredPnl = useMemo(() => filteredMainTradeHistory.reduce((sum, trade) => { const v = Number(trade.realized_pnl); return Number.isFinite(v) ? sum + v : sum; }, 0), [filteredMainTradeHistory]); const tradeHistorySelectedPnl = useMemo(() => filteredMainTradeHistory.reduce((sum, trade, idx) => { const rowId = String(trade.position_id ?? idx); if (!selectedTradeIds.includes(rowId)) return sum; const v = Number(trade.realized_pnl); return Number.isFinite(v) ? sum + v : sum; }, 0), [filteredMainTradeHistory, selectedTradeIds]); const allFilteredTradesSelected = filteredMainTradeHistory.length > 0 && filteredMainTradeHistory.every((trade, idx) => selectedTradeIds.includes(String(trade.position_id ?? idx)));
  const [mainReportsScope, setMainReportsScope] = useState<"bot" | "nobitex">("bot");
  const [selectedMainCandidate, setSelectedMainCandidate] = useState<MainOpportunityCandidate | null>(null);

  useEffect(() => {
    if (activeAccountMode !== "main") return;
    let cancelled = false;
    api.get("/trading-bot/main/open-orders").then((res) => {
      if (!cancelled) setMainOpenOrders(Array.isArray(res?.data?.orders) ? res.data.orders : []);
    }).catch(() => {
      if (!cancelled) setMainOpenOrders([]);
    });
    api.get("/trading-bot/main/trade-history").then((res) => {
      if (!cancelled) setMainTradeHistory(Array.isArray(res?.data?.trades) ? res.data.trades : []);
    }).catch(() => {
      if (!cancelled) setMainTradeHistory([]);
    });
    return () => {
      cancelled = true;
    };
  }, [activeAccountMode]);

  const handleConfirmMainManualEntry = async () => {
    if (
      mainGateStatus?.execution_authorized !== true ||
      mainGateStatus?.live_orders_enabled !== true
    ) {
      return;
    }
    const reviewedPlan =
      mainDryRunData && typeof mainDryRunData.plan === "object" && mainDryRunData.plan !== null
        ? (mainDryRunData.plan as Record<string, unknown>)
        : null;
    const reviewedPreflight =
      mainDryRunData && typeof mainDryRunData.preflight === "object" && mainDryRunData.preflight !== null
        ? (mainDryRunData.preflight as Record<string, unknown>)
        : null;
    if (!reviewedPlan || reviewedPreflight?.ready_for_manual_review !== true) {
      return;
    }
    const preferredCandidate = selectedMainCandidate ?? (mainOpportunities?.ranked_candidates ?? [])[0] ?? null;
    const symbol = preferredCandidate?.market_symbol ?? (typeof reviewedPlan.symbol === "string" ? reviewedPlan.symbol : "");
    const direction = preferredCandidate?.direction ?? reviewedPlan.direction;
    const entryPrice = Number(preferredCandidate?.entry_price ?? preferredCandidate?.price ?? reviewedPlan.entry_price);
    const stopLoss = Number(preferredCandidate?.stop_loss ?? reviewedPlan.stop_loss);
    const leverage = Number(reviewedPlan.leverage);
    const marginUsdt = Number(reviewedPlan.margin_usdt);
    if (
      !symbol ||
      (direction !== "long" && direction !== "short") ||
      !Number.isFinite(entryPrice) ||
      !Number.isFinite(stopLoss) ||
      !Number.isFinite(leverage) ||
      !Number.isFinite(marginUsdt)
    ) {
      return;
    }
    const payload: Record<string, unknown> = {
      symbol,
      side: direction,
      entry_price: entryPrice,
      stop_loss: stopLoss,
      leverage,
      margin_usdt: marginUsdt,
      take_profits: Array.isArray(reviewedPlan.take_profits)
        ? reviewedPlan.take_profits.map((value) => Number(value))
        : undefined,
      manual_approval_confirmed: true,
    };
    const idempotencyScope = [
      symbol,
      direction,
      String(entryPrice),
      String(stopLoss),
      String(leverage),
      String(marginUsdt),
    ].join(":");
    let idempotencyKey = mainEntryIdempotencyKeys.current.get(idempotencyScope);
    if (!idempotencyKey) {
      idempotencyKey = crypto.randomUUID();
      mainEntryIdempotencyKeys.current.set(idempotencyScope, idempotencyKey);
    }
    payload.idempotency_key = idempotencyKey;

    setMainEntrySubmitting(true);
    setMainDryRunError(null);
    try {
      const response = await api.post<Record<string, unknown>>(
        "/trading-bot/main/manual-entry",
        payload,
      );
      const result = response.data ?? null;
      if (
        result?.order_submitted !== true ||
        result?.status === "entry_canceled_unfilled"
      ) {
        mainEntryIdempotencyKeys.current.delete(idempotencyScope);
      }
      setMainDryRunData({
        ...(mainDryRunData ?? {}),
        ...(result ?? {}),
        plan: reviewedPlan,
      });
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "خطا در ارسال سفارش واقعی";
      setMainDryRunError(message);
    } finally {
      setMainEntrySubmitting(false);
    }
  };

  const dryRunPlan =
    mainDryRunData && typeof mainDryRunData.plan === "object" && mainDryRunData.plan !== null
      ? (mainDryRunData.plan as Record<string, unknown>)
      : null;

  const openMainDryRunPreview = async (selectedCandidate?: MainOpportunityCandidate) => {
    if (selectedCandidate) setSelectedMainCandidate(selectedCandidate);
    setMainDryRunOpen(true);
    setMainDryRunError(null);
    const candidate = selectedCandidate ?? (mainOpportunities?.ranked_candidates ?? []).find(
      (item) =>
        Boolean(item.market_symbol) &&
        (item.direction === "long" || item.direction === "short") &&
        item.entry_price !== null &&
        item.entry_price !== undefined &&
        String(item.entry_price).trim() !== "" &&
        item.stop_loss !== null &&
        item.stop_loss !== undefined &&
        String(item.stop_loss).trim() !== "",
    );
    if (!candidate) {
      setMainDryRunData(null);
      return;
    }
    const payload: Record<string, unknown> = {
      symbol: candidate.market_symbol,
      side: candidate.direction,
      entry_price: candidate.entry_price ?? candidate.price,
      stop_loss: candidate.stop_loss,
      leverage:
        mainSettings?.max_leverage !== undefined && mainSettings?.max_leverage !== ""
          ? Number(mainSettings.max_leverage)
          : 1,
      margin_usdt:
        mainSettings?.max_margin_per_trade_usdt !== undefined &&
        mainSettings?.max_margin_per_trade_usdt !== ""
          ? Number(mainSettings.max_margin_per_trade_usdt)
          : 10,
      use_live_read_only_snapshot: Boolean(connection?.connected),
    };
    setMainDryRunLoading(true);
    try {
      const response = await api.post<Record<string, unknown>>(
        "/trading-bot/main/dry-run-preview",
        payload,
      );
      setMainDryRunData(response.data ?? null);
    } catch (err) {
      setMainDryRunData(null);
      const message =
        err instanceof Error ? err.message : "خطا در دریافت پیش‌نمایش فقط‌خواندنی";
      setMainDryRunError(message);
    } finally {
      setMainDryRunLoading(false);
    }
  };
  
  const [paperPositions, setPaperPositions] = useState<PaperPositionRow[]>([]);
  const [paperExportLoading, setPaperExportLoading] = useState(false);
  const [paperClosedPage, setPaperClosedPage] = useState(0);
  const [paperClosedSort, setPaperClosedSort] = useState<{ key: "symbol" | "opened_at" | "closed_at" | "side" | "net_equity_pnl"; direction: "asc" | "desc" }>({ key: "closed_at", direction: "desc" });
  const [paperPositionCounts, setPaperPositionCounts] = useState<PaperPositionCounts>({ open: 0, closed: 0, total: 0 });
  const [paperEvents, setPaperEvents] = useState<PaperEventRow[]>([]);
  const [newOpportunityAlert, setNewOpportunityAlert] = useState<string | null>(null);
  const paperEventSeen = useRef<{ sessionId: number | null; ids: Set<number> }>({ sessionId: null, ids: new Set() });
  const [paperCostEvents, setPaperCostEvents] = useState<PaperCostLedgerEvent[]>([]);
  const [paperCostEventsLoading, setPaperCostEventsLoading] = useState(false);
  const [paperCostHasMore, setPaperCostHasMore] = useState(false);
  const [paperCostNextBeforeId, setPaperCostNextBeforeId] = useState<number | null>(null);
  const [paperCostSummary, setPaperCostSummary] = useState<PaperCostLedgerSummary | null>(null);
  const [paperReport, setPaperReport] = useState<PaperReport | null>(null);
  const [paperOpportunities, setPaperOpportunities] = useState<PaperOpportunityResult | null>(null);
  const paperOpportunityScanAt = useRef<string | null>(null);
  const [paperOpportunityLoading, setPaperOpportunityLoading] = useState(false);
  const paperOpportunityRequest = useRef(false);
  const [paperReportLoading, setPaperReportLoading] = useState(false);
  const [paperEquity, setPaperEquity] = useState("1000");
  const [paperEquityMode, setPaperEquityMode] = useState<"fixed" | "wallet_pct">("fixed");
  const [paperWalletPercentage, setPaperWalletPercentage] = useState("50");
  const [paperLoading, setPaperLoading] = useState(false);
  const [paperPositionsLoading, setPaperPositionsLoading] = useState(false);
  const paperPositionsRequestInFlight = useRef(false);
  const paperEventsRequestInFlight = useRef(false);
  const paperReportRequestInFlight = useRef(false);
  const [paperExecutionCosts, setPaperExecutionCosts] = useState<PaperExecutionCosts | null>(null);
  const [paperExecutionCostDraft, setPaperExecutionCostDraft] = useState<PaperExecutionCostDraft>({ fee_pct: "0.13", exit_slippage_pct: "0.05" });
  const [paperExecutionCostSaving, setPaperExecutionCostSaving] = useState(false);
  const [paperEntryLoading, setPaperEntryLoading] = useState<string | null>(null);
  const [paperDailyRisk, setPaperDailyRisk] = useState<PaperDailyRiskStatus | null>(null);
  const [paperKillSwitchSaving, setPaperKillSwitchSaving] = useState(false);
  const [paperAutoEntrySaving, setPaperAutoEntrySaving] = useState(false);
  const paperAutoEntryRequestInFlight = useRef(false);
  const [paperCloseLoading, setPaperCloseLoading] = useState<number | null>(null);
  const paperCloseRequests = useRef(new Set<number>());
  const paperCloseIdempotencyKeys = useRef(new Map<number, string>());
  const paperEntryRequests = useRef(new Set<string>());
  const paperEntryIdempotencyKeys = useRef(new Map<string, string>());
  const [paperRiskSettings, setPaperRiskSettings] = useState<PaperRiskSettings | null>(null);
  const [paperMaxConcurrentPositionsLimit, setPaperMaxConcurrentPositionsLimit] = useState(5);
  const [paperMaxDailyTradesLimit, setPaperMaxDailyTradesLimit] = useState(10);
  const [confirmation, setConfirmation] = useState<{ title: string; description: string; confirmLabel: string; onConfirm: () => Promise<void> } | null>(null);
  const [confirmationLoading, setConfirmationLoading] = useState(false);
  const [paperRiskSettingsPersisted, setPaperRiskSettingsPersisted] = useState(false);
  const [paperRiskDraft, setPaperRiskDraft] = useState<PaperRiskDraft>({
    risk_profile: "conservative", allocation_usdt: "1000", max_margin_per_trade_usdt: "100", max_margin_per_trade_pct: "10", max_margin_per_trade_mode: "percentage",
    risk_per_trade_pct: "1", max_daily_loss_pct: "3", max_concurrent_positions: 2,
    max_daily_trades: 10, max_leverage: 3, risk_acknowledged: false, risk_disclaimer_accepted: false, move_stop_to_breakeven_after_tp1: true,
  });
  const [paperRiskSaving, setPaperRiskSaving] = useState(false);
  const [settingsSaving, setSettingsSaving] = useState(false);
  const [opportunitySave, setOpportunitySave] = useState<{ save: () => Promise<boolean>; reset: () => void; dirty: boolean; valid: boolean } | null>(null);
  const [paperRiskPreview, setPaperRiskPreview] = useState<{ key: string; data: PaperRiskPreview } | null>(null);
  const [paperRiskPreviewLoading, setPaperRiskPreviewLoading] = useState<string | null>(null);
  const [publicKey, setPublicKey] = useState("");
  const [privateKey, setPrivateKey] = useState("");
  const [loading, setLoading] = useState(true);
  const [connecting, setConnecting] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);
  const [walletLoading, setWalletLoading] = useState(false);
  const walletRequestInFlight = useRef(false);
  const walletLastRequestAt = useRef(0);
  const positionsRequestInFlight = useRef(false);
  const positionsLastRequestAt = useRef(0);
  const marketRequestInFlight = useRef(false);
  const marketLastRequestAt = useRef(0);
  const [marketLoading, setMarketLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const mainSettingsDraftDirty = !mainSettingsConfigured || !mainSettings || !mainSettingsDraft
    || JSON.stringify(mainSettingsDraft) !== JSON.stringify(mainSettings);
  const mainAllocationPreviewUsdt = mainSettingsDraft ? (mainSettingsDraft.allocation_mode === "wallet_pct"
    ? Number(walletTotalsUsdt?.margin_active_usdt) * Number(mainSettingsDraft.wallet_percentage) / 100
    : Number(mainSettingsDraft.allocation_usdt)) : NaN;
  const mainMarginPreviewUsdt = mainSettingsDraft ? (mainSettingsDraft.max_margin_per_trade_mode === "percentage"
    ? mainAllocationPreviewUsdt * Number(mainSettingsDraft.max_margin_per_trade_pct) / 100
    : Number(mainSettingsDraft.max_margin_per_trade_usdt)) : NaN;

  const mainAggregateRiskPct = mainSettingsDraft ? Number(mainSettingsDraft.risk_per_trade_pct) * Number(mainSettingsDraft.max_concurrent_positions) : NaN;

  const paperRiskDraftDirty = !paperRiskSettingsPersisted || !paperRiskSettings
    || paperRiskDraft.risk_profile !== paperRiskSettings.risk_profile
    || Number(paperRiskDraft.allocation_usdt) !== Number(paperRiskSettings.allocation_usdt)
    || Number(paperRiskDraft.max_margin_per_trade_usdt) !== Number(paperRiskSettings.max_margin_per_trade_usdt)
    || (paperRiskDraft.max_margin_per_trade_pct === null || paperRiskSettings.max_margin_per_trade_pct === null ? paperRiskDraft.max_margin_per_trade_pct !== paperRiskSettings.max_margin_per_trade_pct : Number(paperRiskDraft.max_margin_per_trade_pct) !== Number(paperRiskSettings.max_margin_per_trade_pct))
    || paperRiskDraft.max_margin_per_trade_mode !== paperRiskSettings.max_margin_per_trade_mode
    || Number(paperRiskDraft.risk_per_trade_pct) !== Number(paperRiskSettings.risk_per_trade_pct)
    || Number(paperRiskDraft.max_daily_loss_pct) !== Number(paperRiskSettings.max_daily_loss_pct)
    || Number(paperRiskDraft.max_concurrent_positions) !== Number(paperRiskSettings.max_concurrent_positions)
    || Number(paperRiskDraft.max_daily_trades) !== Number(paperRiskSettings.max_daily_trades)
    || Number(paperRiskDraft.max_leverage) !== Number(paperRiskSettings.max_leverage)
    || paperRiskDraft.risk_acknowledged !== paperRiskSettings.risk_acknowledged
    || paperRiskDraft.risk_disclaimer_accepted !== paperRiskSettings.risk_disclaimer_accepted
    || paperRiskDraft.move_stop_to_breakeven_after_tp1 !== paperRiskSettings.move_stop_to_breakeven_after_tp1;

  const paperExecutionCostsSaved = !!paperExecutionCosts
    && paperExecutionCostDraft.fee_pct === (Number(paperExecutionCosts.fee_rate) * 100).toString()
    && paperExecutionCostDraft.exit_slippage_pct === (Number(paperExecutionCosts.exit_slippage_rate) * 100).toString();
  const paperAutoEntryPrerequisites = [
    { key: "risk", label: "تنظیمات ریسک", ready: paperRiskSettingsPersisted && !!paperRiskSettings && !paperRiskDraftDirty },
    { key: "costs", label: "فرض هزینه‌ها", ready: paperExecutionCostsSaved },
    { key: "kill", label: "کلید توقف", ready: !!paperDailyRisk && paperDailyRisk.paper_kill_switch_active !== true },
    { key: "workers", label: "مدیریت معاملات باز", ready: paperDailyRisk?.paper_position_worker_enabled === true },
  ];

  const token = getToken();
  // Stable identity prevents callback/effect churn and repeated API requests.
  const authHeaders = useMemo(
    (): Record<string, string> =>
      token ? { Authorization: `Bearer ${token}` } : {},
    [token]
  );
  const paperSessionId = paperSession?.id ?? null;
  const paperSessionActive = paperSession?.status === "active";
  const paperCostEventsSessionRef = useRef<number | null>(paperSessionId);
  const paperCostEventsRef = useRef<PaperCostLedgerEvent[]>([]);
  const paperCostEventsRequestInFlight = useRef<number | null>(null);

  useEffect(() => {
    paperCostEventsSessionRef.current = paperSessionId;
    paperCostEventsRef.current = [];
    paperCostEventsRequestInFlight.current = null;
    let cancelled = false;
    queueMicrotask(() => {
      if (cancelled) return;
      setPaperCostEvents([]);
      setPaperCostEventsLoading(false);
      setPaperCostHasMore(false);
      setPaperCostNextBeforeId(null);
      setPaperCostSummary(null);
    });
    return () => {
      cancelled = true;
    };
  }, [paperSessionId]);


  const loadMainSettings = useCallback(async () => {
    if (!token) return;
    try {
      const response = await fetch(`${API_URL}/trading-bot/main/settings`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok || !payload.settings || typeof payload.settings !== "object") throw new Error(errorText(payload.detail));
      const saved = payload.settings as MainTradingSettings;
      const legacyRiskProfile = Number(saved.max_leverage) >= 6 ? "high_leverage" : Number(saved.max_leverage) >= 4 ? "aggressive" : "conservative";
      const storedSymbols = Array.isArray(saved.symbols) ? saved.symbols : [];
      const normalizedSymbols = Array.from(new Set(
        storedSymbols.filter((value): value is string =>
          typeof value === "string" && /^[A-Za-z0-9]{4,24}$/.test(value.trim())
        ).map((value) => value.trim().toUpperCase())
      )).slice(0, 10);
      const safeSymbols = normalizedSymbols.length ? normalizedSymbols : [...MAIN_DEFAULT_SYMBOLS];
      const legacySymbolsNeedRepair = !Array.isArray(saved.symbols)
        || JSON.stringify(storedSymbols) !== JSON.stringify(safeSymbols);
      const storedTimeframes = Array.isArray(saved.timeframes) ? saved.timeframes : [];
      const normalizedTimeframes = Array.from(new Set(
        storedTimeframes.filter((value): value is string =>
          typeof value === "string" && MAIN_SUPPORTED_TIMEFRAMES.includes(value as typeof MAIN_SUPPORTED_TIMEFRAMES[number])
        )
      )).slice(0, 3);
      const safeTimeframes = normalizedTimeframes.length ? normalizedTimeframes : ["۱۵ دقیقه", "۱ ساعت"];
      const legacyTimeframesNeedRepair = !Array.isArray(saved.timeframes)
        || JSON.stringify(storedTimeframes) !== JSON.stringify(safeTimeframes);
      const displaySettings: MainTradingSettings = {
        ...saved,
        allocation_usdt: saved.allocation_usdt ?? "1000",
        allocation_mode: saved.allocation_mode ?? "fixed",
        wallet_percentage: saved.wallet_percentage ?? "50",
        max_margin_per_trade_usdt: saved.max_margin_per_trade_usdt ?? "100",
        max_margin_per_trade_mode: saved.max_margin_per_trade_mode ?? (saved.max_margin_per_trade_pct ? "percentage" : "fixed"),
        max_margin_per_trade_pct: saved.max_margin_per_trade_pct ?? null,
        risk_per_trade_pct: saved.risk_per_trade_pct ?? "1",
        max_daily_loss_pct: saved.max_daily_loss_pct ?? "3",
        max_concurrent_positions: saved.max_concurrent_positions ?? 2,
        max_daily_trades: saved.max_daily_trades ?? 10,
        max_leverage: saved.max_leverage ?? 3,
        risk_profile: saved.risk_profile ?? legacyRiskProfile,
        risk_acknowledged: saved.risk_acknowledged === true,
        fee_rate: (Number(saved.fee_rate ?? "0.0013") * 100).toString(),
        slippage_rate: (Number(saved.slippage_rate ?? "0.0005") * 100).toString(),
        symbols: safeSymbols,
        timeframes: safeTimeframes,
        direction: saved.direction ?? "both",
        analysis_risk_profile: saved.analysis_risk_profile ?? "aggressive",
        move_stop_to_breakeven_after_tp1: saved.move_stop_to_breakeven_after_tp1 !== false,
        manual_approval_required: true,
        live_orders_enabled: false,
        withdrawals_enabled: false,
        execution_authorized: false,
      };
      setMainSettings(displaySettings);
      setMainSettingsDraft(displaySettings);
      const legacySettingsNeedRepair = legacyTimeframesNeedRepair || legacySymbolsNeedRepair;
      setMainSettingsConfigured(payload.configured === true && !legacySettingsNeedRepair);
      if (payload.configured === true && legacySettingsNeedRepair) {
        setNotice("نمادها یا بازه‌های زمانی قدیمی و نامعتبر اصلاح شدند؛ انتخاب‌ها را بررسی و تنظیمات را ذخیره کنید.");
      }
    } catch (err) {
      setError(networkAwareError(err, "دریافت تنظیمات معاملات اصلی انجام نشد."));
    }
  }, [token, authHeaders]);

  const loadMainOpportunities = useCallback(async () => {
    if (!token || mainOpportunityLoading) return;
    setMainOpportunityLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/main/opportunities`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setMainOpportunities(payload as MainOpportunityResult);
      const found = Array.isArray(payload.ranked_candidates) ? payload.ranked_candidates.length : 0;
      setNewOpportunityAlert(found ? `${found} فرصت تازه برای معاملات اصلی شناسایی شد؛ جزئیات را در صفحه معاملات اصلی بررسی کنید.` : null);
      setMainPreflightResults({});
    } catch (err) {
      setError(networkAwareError(err, "بررسی فرصت‌های حساب اصلی انجام نشد."));
    } finally {
      setMainOpportunityLoading(false);
    }
  }, [token, authHeaders, mainOpportunityLoading]);

  const preflightMainOpportunity = async (item: MainOpportunityCandidate) => {
    if (!token || !mainSettingsConfigured || !mainSettings || mainPreflightLoadingKey) return;
    const marketLeverage = Number(item.market_max_leverage);
    const requestedLeverage = Number(mainSettings.max_leverage);
    if (!Number.isFinite(marketLeverage) || marketLeverage < 1) {
      setError(errorText("main_market_leverage_unknown"));
      return;
    }
    // Nobitex may expose fractional leverage ceilings; preserve the
    // exchange value exactly instead of rounding it down to a whole number.
    const marketLeverageLimit = marketLeverage;
    if (requestedLeverage > marketLeverageLimit) {
      setError(`اهرم درخواستی ${requestedLeverage} برابر است، اما سقف مجاز نماد ${item.market_symbol} در نوبیتکس ${marketLeverageLimit} برابر است. اهرم تنظیمات را کاهش دهید یا نماد دیگری انتخاب کنید.`);
      return;
    }
    const key = `${item.market_symbol}-${item.timeframe}-${item.direction}`;
    setMainPreflightLoadingKey(key);
    setError("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/main/risk-preview`, {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({
          market_symbol: item.market_symbol,
          timeframe: item.timeframe,
          direction: item.direction,
          leverage: requestedLeverage,
        }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setMainPreflightResults((current) => ({ ...current, [key]: { ...(payload as MainRiskPreviewResult), preview_at: payload.preview_at } }));
    } catch (err) {
      setError(networkAwareError(err, "محاسبه حجم و سود و زیان انجام نشد."));
    } finally {
      setMainPreflightLoadingKey(null);
    }
  };


  const prepareMainOrderReview = async (item: MainOpportunityCandidate) => {
    if (!token || !mainSettingsConfigured || !mainSettings) return;
    const key = item.market_symbol + "-" + item.timeframe + "-" + item.direction;
    const preview = mainPreflightResults[key];
    if (!preview?.account_preflight?.account_preflight_passed || !preview.risk_preview?.entry_depth_checked) {
      setError("ابتدا باید پیش‌بررسی حساب و عمق ورود با موفقیت انجام شود.");
      return;
    }
    if (mainOrderReviewRequests.current.has(key)) return;
    mainOrderReviewRequests.current.add(key);
    setMainOrderReviewSavingKey(key);
    setError("");
    let idempotencyKey = mainOrderReviewIdempotencyKeys.current.get(key);
    if (!idempotencyKey) {
      idempotencyKey = window.crypto.randomUUID();
      mainOrderReviewIdempotencyKeys.current.set(key, idempotencyKey);
    }
    try {
      const response = await fetch(API_URL + "/trading-bot/main/orders/prepare", {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json", "Idempotency-Key": idempotencyKey },
        body: JSON.stringify({
          market_symbol: item.market_symbol,
          timeframe: item.timeframe,
          direction: item.direction,
          leverage: Number(mainSettings.max_leverage),
        }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const saved = payload as MainOrderReviewResponse;
      if (!Number.isInteger(saved.order_id) || saved.state !== "review_required" || saved.confirmation_available !== false || saved.execution_authorized !== false || saved.live_order_submitted !== false) {
        throw new Error("پاسخ ثبت برگه بررسی معتبر نیست.");
      }
      setMainOrderReviewDrafts((current) => ({ ...current, [key]: saved }));
      mainOrderReviewIdempotencyKeys.current.delete(key);
      setNotice("برگه بررسی " + item.market_symbol + " با شناسه #" + saved.order_id + " ذخیره شد؛ هنوز هیچ سفارش یا تأییدی ثبت نشده است.");
    } catch (err) {
      setError(networkAwareError(err, "ذخیره برگه بررسی سفارش انجام نشد."));
    } finally {
      mainOrderReviewRequests.current.delete(key);
      setMainOrderReviewSavingKey(null);
    }
  };

  const saveMainSettings = async (): Promise<boolean> => {
    if (!token || !mainSettingsDraft || mainSettingsSaving) return false;
    if (!mainSettingsDraftDirty && mainAutoLeverageDirty) {
      try {
        window.localStorage.setItem("trademun_main_auto_leverage", String(mainAutoLeverage));
      } catch {
        // Ignore storage access errors
      }
      setSavedMainAutoLeverage(mainAutoLeverage);
      setNotice("تنظیمات اهرم خودکار معاملات اصلی ذخیره شد."); return true;
    }
    const leverageRange = mainSettingsDraft.risk_profile === "conservative" ? [1, 3] : mainSettingsDraft.risk_profile === "aggressive" ? [3, 5.5] : [6, 10];
    const integerLimitsValid = Number.isFinite(Number(mainSettingsDraft.max_leverage)) && Math.abs(Number(mainSettingsDraft.max_leverage) * 2 - Math.round(Number(mainSettingsDraft.max_leverage) * 2)) < 1e-8 && Number(mainSettingsDraft.max_leverage) >= leverageRange[0] && Number(mainSettingsDraft.max_leverage) <= leverageRange[1]
      && Number.isInteger(Number(mainSettingsDraft.max_concurrent_positions)) && Number(mainSettingsDraft.max_concurrent_positions) >= 1 && Number(mainSettingsDraft.max_concurrent_positions) <= 8
      && Number.isInteger(Number(mainSettingsDraft.max_daily_trades)) && Number(mainSettingsDraft.max_daily_trades) >= 1 && Number(mainSettingsDraft.max_daily_trades) <= 15;
    if (!integerLimitsValid) { setError("اهرم با پروفایل ریسک انتخاب‌شده سازگار نیست؛ سقف موقعیت‌ها باید 1 تا 8 و ورود روزانه 1 تا 15 باشد."); return false; }
    if (mainSettingsDraft.symbols.length < 1 || mainSettingsDraft.symbols.length > 10 || new Set(mainSettingsDraft.symbols).size !== mainSettingsDraft.symbols.length) { setError("برای هماهنگی با اسکن دمو، بین 1 تا 10 نماد یکتا انتخاب کنید."); return false; }
    if (mainSettingsDraft.timeframes.length < 1 || mainSettingsDraft.timeframes.length > 3 || new Set(mainSettingsDraft.timeframes).size !== mainSettingsDraft.timeframes.length) { setError("بین 1 تا 3 بازه زمانی یکتا انتخاب کنید."); return false; }
    const feePct = normalizeRatePercent(mainSettingsDraft.fee_rate, 10);
    const slippagePct = normalizeRatePercent(mainSettingsDraft.slippage_rate, 5);
    if (feePct === null || slippagePct === null) { setError("کارمزد هر سمت باید بین صفر تا 10٪ و لغزش خروج بین صفر تا 5٪ باشد."); return false; }
    const riskPerTrade = Number(mainSettingsDraft.risk_per_trade_pct);
    const dailyLossLimit = Number(mainSettingsDraft.max_daily_loss_pct);
    if (!Number.isFinite(riskPerTrade) || riskPerTrade < 0.1 || riskPerTrade > 2.5) { setError("ریسک هر موقعیت اصلی باید بین 0.1 تا 2.5 درصد باشد."); return false; }
    if (!Number.isFinite(dailyLossLimit) || dailyLossLimit < 0.5 || dailyLossLimit > 10 || riskPerTrade * Number(mainSettingsDraft.max_concurrent_positions) > dailyLossLimit) { setError("حد زیان روزانه باید بین 0.5 تا 10 درصد باشد و مجموع ریسک موقعیت‌های هم‌زمان را پوشش دهد."); return false; }
    if (mainSettingsDraft.risk_profile === "high_leverage" && mainSettingsDraft.risk_acknowledged !== true) { setError("برای انتخاب اهرم 6 تا 10، تأیید ریسک اهرم بالا الزامی است."); return false; }
    setMainSettingsSaving(true);
    setError("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/main/settings`, {
        method: "PUT",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({
          allocation_usdt: mainSettingsDraft.allocation_usdt,
          allocation_mode: mainSettingsDraft.allocation_mode,
          wallet_percentage: mainSettingsDraft.allocation_mode === "wallet_pct" ? mainSettingsDraft.wallet_percentage : null,
          max_margin_per_trade_usdt: mainSettingsDraft.max_margin_per_trade_usdt,
          max_margin_per_trade_mode: mainSettingsDraft.max_margin_per_trade_mode,
          max_margin_per_trade_pct: mainSettingsDraft.max_margin_per_trade_mode === "percentage" ? mainSettingsDraft.max_margin_per_trade_pct : null,
          risk_per_trade_pct: mainSettingsDraft.risk_per_trade_pct,
          max_daily_loss_pct: mainSettingsDraft.max_daily_loss_pct,
          max_concurrent_positions: Number(mainSettingsDraft.max_concurrent_positions),
          max_daily_trades: Number(mainSettingsDraft.max_daily_trades),
          max_leverage: Number(mainSettingsDraft.max_leverage),
          risk_profile: mainSettingsDraft.risk_profile,
          risk_acknowledged: mainSettingsDraft.risk_acknowledged,
          fee_rate: percentToRate(mainSettingsDraft.fee_rate),
          slippage_rate: percentToRate(mainSettingsDraft.slippage_rate),
          symbols: mainSettingsDraft.symbols,
          timeframes: mainSettingsDraft.timeframes,
          direction: mainSettingsDraft.direction,
          analysis_risk_profile: mainSettingsDraft.analysis_risk_profile,
          move_stop_to_breakeven_after_tp1: mainSettingsDraft.move_stop_to_breakeven_after_tp1,
          manual_approval_required: true,
        }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const saved = payload.settings as MainTradingSettings;
      const displaySettings = { ...saved, risk_profile: saved.risk_profile ?? "conservative", risk_acknowledged: saved.risk_acknowledged === true, fee_rate: (Number(saved.fee_rate) * 100).toString(), slippage_rate: (Number(saved.slippage_rate) * 100).toString() };
      setMainSettings(displaySettings);
      setMainSettingsDraft(displaySettings);
      setMainSettingsConfigured(true);
      setMainPreflightResults({});
      try {
        window.localStorage.setItem("trademun_main_auto_leverage", String(mainAutoLeverage));
      } catch {
        // Ignore storage access errors
      }
      setSavedMainAutoLeverage(mainAutoLeverage);
      setNotice("تنظیمات مستقل معاملات اصلی ذخیره شد؛ اجرای سفارش فقط با فعال‌بودن مجوز نیمه‌خودکار و تأیید مستقیم شما ممکن است."); return true;
    } catch (err) {
      setError(networkAwareError(err, "ذخیره تنظیمات معاملات اصلی انجام نشد.")); return false;
    } finally {
      setMainSettingsSaving(false);
    }
  };

  const loadWallets = useCallback(async () => {
    const now = Date.now();
    if (!token || walletRequestInFlight.current || now - walletLastRequestAt.current < 30_000) return;
    walletRequestInFlight.current = true;
    walletLastRequestAt.current = now;
    setWalletLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/account/wallets`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setWalletTotalsUsdt(payload.wallet_totals_usdt && typeof payload.wallet_totals_usdt === "object" ? payload.wallet_totals_usdt as WalletTotalsUsdt : null);
      setWalletTotals(payload.wallet_totals && typeof payload.wallet_totals === "object" ? payload.wallet_totals as WalletTotals : null);
      setWalletSnapshotAt(typeof payload.fetched_at === "string" ? payload.fetched_at : null);
      setMainPreflightResults({});
    } catch (err) {
      setError(networkAwareError(err, "دریافت موجودی کیف‌پول‌ها انجام نشد."));
    } finally {
      walletRequestInFlight.current = false;
      setWalletLoading(false);
    }
  }, [token, authHeaders]);

  const loadPositions = useCallback(async () => {
    const now = Date.now();
    if (!token || positionsRequestInFlight.current || now - positionsLastRequestAt.current < 30_000) return;
    positionsRequestInFlight.current = true;
    positionsLastRequestAt.current = now;
    try {
      const response = await fetch(`${API_URL}/trading-bot/account/positions`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      setPositions(Array.isArray(payload.positions) ? payload.positions : []);
      setMainPreflightResults({});
      setPositionsLoaded(true);
      setPositionsLoadError(false);
      setPositionsHasNext(payload.has_next === true);
    } catch (err) {
      setPositionsLoadError(true);
      setError(networkAwareError(err, "دریافت موقعیت‌های باز انجام نشد."));
    } finally {
      positionsRequestInFlight.current = false;
    }
  }, [token, authHeaders]);




  const openExternalPositionClose = async (position: ExternalNobitexPosition) => {
    const requestId = ++externalCloseRequestId.current;
    setSelectedExternalClosePosition(position);
    setExternalCloseQuote(null);
    setExternalCloseError(null);
    setExternalClosePreviewLoading(true);
    try {
      const response = await api.get<{ quote: ExternalPositionCloseQuote }>(
        `/trading-bot/main/positions/${encodeURIComponent(position.id)}/close-preview`,
      );
      if (requestId === externalCloseRequestId.current) setExternalCloseQuote(response.data.quote ?? null);
    } catch (err) {
      if (requestId === externalCloseRequestId.current) setExternalCloseError(networkAwareError(err, "دریافت قیمت خروج از دفتر سفارش انجام نشد."));
    } finally {
      if (requestId === externalCloseRequestId.current) setExternalClosePreviewLoading(false);
    }
  };

  const dismissExternalPositionClose = () => {
    externalCloseRequestId.current += 1;
    setSelectedExternalClosePosition(null);
    setExternalCloseQuote(null);
    setExternalCloseError(null);
    setExternalClosePreviewLoading(false);
  };

  const confirmExternalPositionClose = async (position: ExternalNobitexPosition) => {
    if (!externalCloseQuote || externalCloseSubmitting) return;
    setExternalCloseSubmitting(true);
    setExternalCloseError(null);
    try {
      const response = await api.post("/trading-bot/main/close-position", {
        position_id: Number(position.id),
        symbol: externalCloseQuote.symbol,
        amount: externalCloseQuote.amount,
        price: externalCloseQuote.price,
        manual_approval_confirmed: true,
      });
      if (response.data?.ok !== true || response.data?.status !== ["close", "position", "submitted"].join("_")) {
        throw new Error("نتیجه ثبت سفارش خروج از نوبیتکس تأیید نشد.");
      }
      setNotice("سفارش خروج در نوبیتکس ثبت شد؛ وضعیت موقعیت را پس از تطبیق تازه کنید.");
      setSelectedExternalClosePosition(null);
      setExternalCloseQuote(null);
      positionsLastRequestAt.current = 0;
      await loadPositions();
    } catch (err) {
      setExternalCloseError(networkAwareError(err, "ثبت سفارش خروج انجام نشد."));
    } finally {
      setExternalCloseSubmitting(false);
    }
  };

  const selectAccountMode = async (mode: "paper" | "main") => {
    if (!token || activeAccountMode === mode) return;
    const switchingToMain = mode === "main";
    setConfirmation({
      title: switchingToMain ? "رفتن به حساب اصلی؟" : "بازگشت به حساب دمو؟",
      description: switchingToMain
        ? "با این تغییر، ورودهای جدید دمو متوقف می‌شوند و مدیریت موقعیت‌های باز دمو ادامه پیدا می‌کند. در حساب اصلی، فقط مسیر نیمه‌خودکار با پیش‌بررسی تازه و تأیید مستقیم شما مجاز است؛ ورود خودکار بدون تأیید و برداشت وجه فعال نیست. تنظیم قبلی ورود خودکار دمو حفظ می‌شود."
        : paperSession?.status === "active"
          ? "به محیط دمو برمی‌گردید. تنظیم قبلی ورود خودکار حفظ شده است؛ اگر قبلاً خودکار بوده، ورودهای دمو دوباره طبق همان تنظیم ادامه پیدا می‌کنند."
          : "حساب دمو فعال ندارید. برای استفاده از آن باید ابتدا یک نشست دمو ایجاد کنید.",
      confirmLabel: switchingToMain ? "تأیید و رفتن به اصلی" : "تأیید و بازگشت به دمو",
      onConfirm: async () => {
        setConfirmation(null);
        if (mode === "main" || paperSession?.status === "active") {
          await persistAccountMode(mode);
        } else {
          setActiveAccountMode("paper");
          setNotice("برای استفاده از معاملات دمو ابتدا از بخش تنظیمات، حساب دمو را ایجاد کنید.");
        }
      },
    });
  };

  const persistAccountMode = async (mode: "paper" | "main") => {
    try {
      if (paperSession?.status === "active") {
        const response = await fetch(`${API_URL}/trading-bot/paper/account-mode`, {
          method: "PUT",
          headers: { ...authHeaders, "Content-Type": "application/json" },
          body: JSON.stringify({ mode }),
          cache: "no-store",
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(errorText(payload.detail));
        if (typeof payload.paper_auto_entry_enabled === "boolean") {
          setPaperDailyRisk((current) => current ? { ...current, paper_auto_entry_enabled: payload.paper_auto_entry_enabled } : current);
        }
      }
      setActiveAccountMode(mode);
      if (mode === "paper") {
        void loadPaperSession(true);
        void loadPaperDailyRisk();
      }
      setNotice(mode === "paper" ? "حساب دمو انتخاب شد." : "حساب اصلی انتخاب شد؛ ورود و بستن سفارش فقط طبق مجوز نیمه‌خودکار و با تأیید مستقیم شما انجام می‌شود.");
    } catch (err) {
      setError(networkAwareError(err, "تغییر نوع معاملات انجام نشد."));
    }
  };

  const loadPaperSession = useCallback(async (silent = false) => {
    if (!token) return;
    if (!silent) setPaperLoading(true);
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/session`, { headers: authHeaders, cache: "no-store" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const nextSession = payload.session && typeof payload.session === "object" ? payload.session as PaperSession : null;
      setPaperSession(nextSession);
      if (nextSession) {
        const nextMode = nextSession.selected_account_mode === "main" ? "main" : "paper";
        setActiveAccountMode(nextMode);
        setReportsSubtab(nextMode === "paper" ? "demo" : "main");
        setGuideSubtab(nextMode === "paper" ? "demo" : "main");
      }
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
      setError(networkAwareError(err, "دریافت وضعیت حساب دمو انجام نشد."));
    } finally {
      if (!silent) setPaperLoading(false);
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
      setPaperMaxConcurrentPositionsLimit(Math.max(1, Math.min(10, Number(payload.max_allowed_concurrent_positions) || 5)));
      setPaperMaxDailyTradesLimit(Math.max(1, Math.min(20, Number(payload.max_allowed_daily_trades) || 10)));
      setPaperRiskSettingsPersisted(payload.persisted === true);
      setPaperRiskDraft({
        risk_profile: settings.risk_profile,
        allocation_usdt: settings.allocation_usdt,
        max_margin_per_trade_usdt: settings.max_margin_per_trade_usdt,
        max_margin_per_trade_pct: settings.max_margin_per_trade_pct,
        max_margin_per_trade_mode: settings.max_margin_per_trade_mode ?? (settings.max_margin_per_trade_pct ? "percentage" : "fixed"),
        risk_per_trade_pct: settings.risk_per_trade_pct,
        max_daily_loss_pct: settings.max_daily_loss_pct,
        max_concurrent_positions: settings.max_concurrent_positions,
        max_daily_trades: settings.max_daily_trades,
        max_leverage: settings.max_leverage,
        risk_acknowledged: settings.risk_acknowledged === true,
        risk_disclaimer_accepted: settings.risk_disclaimer_accepted === true,
        move_stop_to_breakeven_after_tp1: settings.move_stop_to_breakeven_after_tp1,
      });
    } catch (err) {
      setError(networkAwareError(err, "دریافت تنظیمات ریسک انجام نشد."));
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
      setError(networkAwareError(err, "دریافت وضعیت ریسک روزانه انجام نشد."));
    }
  }, [token, authHeaders, paperSessionId]);

  const setPaperAutoEntry = async (active: boolean, confirmed = false) => {
    if (!token || !paperSession || paperSession.status !== "active" || paperAutoEntrySaving || paperAutoEntryRequestInFlight.current) return;
    if (paperDailyRisk && paperDailyRisk.paper_auto_entry_enabled === active) return;
    if (!confirmed) {
      setConfirmation({ title: active ? "فعال‌سازی ورود خودکار دمو" : "غیرفعال‌سازی ورود خودکار", description: active ? "در صورت فعال بودن تنظیمات لازم در سرور، ربات می‌تواند فرصت‌های معتبر را بدون تأیید جداگانه هر موقعیت در حساب دمو ثبت کند. این گزینه هیچ سفارش واقعی ارسال نمی‌کند و همچنان محدودیت‌های ریسک اعمال می‌شوند." : "ورودهای خودکار جدید غیرفعال می‌شوند؛ مدیریت معاملات دمو باز ادامه دارد.", confirmLabel: active ? "فعال‌سازی ورود خودکار" : "غیرفعال‌سازی", onConfirm: async () => { setConfirmation(null); await setPaperAutoEntry(active, true); } });
      return;
    }
    if (active) {
      const missing = paperAutoEntryPrerequisites.filter((item) => !item.ready).map((item) => item.key);
      if (missing.length) {
        const guidance: Record<string, string> = {
          risk: "تنظیمات ریسک را ذخیره کن",
          costs: "فرض کارمزد و لغزش را ذخیره کن",
          kill: paperDailyRisk ? "کلید توقف ورودهای جدید را خاموش کن" : "وضعیت حساب را تازه‌سازی کن",
          workers: "سرویس مدیریت معاملات باز باید توسط مدیر سرور فعال باشد",
        };
        setError(`ورود خودکار هنوز آماده نیست: ${missing.map((key) => guidance[key]).join("؛ ")}.`);
        return;
      }
    }
    paperAutoEntryRequestInFlight.current = true;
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
        ? "تنظیم ورود خودکار دمو ذخیره شد؛ ثبت خودکار با فعال‌بودن مدیریت معاملات باز در سرور و رعایت شروط ریسک انجام می‌شود؛ سفارش واقعی نیز ارسال نمی‌شود."
        : "ورود خودکار دمو غیرفعال شد؛ مدیریت موقعیت‌های باز ادامه دارد.");
    } catch (err) {
      setError(networkAwareError(err, "تغییر وضعیت ورود خودکار انجام نشد."));
    } finally {
      paperAutoEntryRequestInFlight.current = false;
      setPaperAutoEntrySaving(false);
    }
  };

  const stopPaperBotSafely = async (confirmed = false) => {
    if (!token || !paperSession || paperSession.status !== "active" || paperKillSwitchSaving || paperAutoEntrySaving) return;
    if (!confirmed) {
      setConfirmation({ title: "توقف امن ورودهای ربات دمو", description: "ورود خودکار غیرفعال و کلید توقف ورودهای جدید فعال می‌شود. هیچ موقعیت تازه‌ای ثبت نخواهد شد؛ اما مدیریت معاملات باز روشن می‌ماند تا حد ضرر و خروج‌ها طبق قواعد ادامه پیدا کنند. این کار موقعیت‌های باز را نمی‌بندد و هیچ سفارش واقعی ارسال نمی‌کند.", confirmLabel: "توقف ورودهای جدید", onConfirm: async () => { setConfirmation(null); await stopPaperBotSafely(true); } });
      return;
    }
    setPaperKillSwitchSaving(true);
    setPaperAutoEntrySaving(true);
    setError("");
    try {
      const stopResponse = await fetch(`${API_URL}/trading-bot/paper/kill-switch`, { method: "PUT", headers: { ...authHeaders, "Content-Type": "application/json" }, body: JSON.stringify({ active: true }), cache: "no-store" });
      const stopPayload = await stopResponse.json().catch(() => ({}));
      if (!stopResponse.ok) throw new Error(errorText(stopPayload.detail));
      const autoResponse = await fetch(`${API_URL}/trading-bot/paper/auto-entry`, { method: "PUT", headers: { ...authHeaders, "Content-Type": "application/json" }, body: JSON.stringify({ active: false }), cache: "no-store" });
      await loadPaperDailyRisk();
      if (!autoResponse.ok) throw new Error("کلید توقف فعال شد و ورودهای جدید مسدودند، اما خاموش‌کردن مجوز ورود خودکار کامل نشد. وضعیت را تازه‌سازی کنید.");
      setNotice("ربات دمو متوقف شد: ورودهای جدید مسدود و ورود خودکار خاموش است. مدیریت موقعیت‌های باز برای اجرای حد ضرر و خروج‌ها روشن می‌ماند.");
    } catch (err) {
      await loadPaperDailyRisk();
      setError(networkAwareError(err, "توقف امن ربات کامل نشد؛ وضعیت را تازه‌سازی کنید."));
    } finally {
      setPaperKillSwitchSaving(false);
      setPaperAutoEntrySaving(false);
    }
  };

  const setPaperKillSwitch = async (active: boolean, confirmed = false) => {
    if (!token || !paperSession || paperSession.status !== "active" || paperKillSwitchSaving) return;
    if (!confirmed) {
      setConfirmation({ title: active ? "توقف ورودهای جدید" : "ادامه ورودهای جدید", description: active ? "ثبت موقعیت‌های جدید در حساب دمو متوقف می‌شود؛ موقعیت‌های باز همچنان طبق قواعد مدیریت می‌شوند." : "کلید توقف برداشته می‌شود و ورودهای دستی دوباره امکان‌پذیر خواهند بود؛ محدودیت‌های ریسک پابرجا هستند.", confirmLabel: active ? "توقف ورودهای جدید" : "ادامه ورودها", onConfirm: async () => { setConfirmation(null); await setPaperKillSwitch(active, true); } });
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
        ? "ورودهای جدید دمو متوقف شدند؛ مدیریت موقعیت‌های باز ادامه دارد."
        : "توقف ورودهای دمو برداشته شد؛ سایر کنترل‌های ریسک همچنان الزامی‌اند.");
    } catch (err) {
      setError(networkAwareError(err, "تغییر کلید توقف انجام نشد."));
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
      setError(networkAwareError(err, "دریافت فرض هزینه اجرا انجام نشد."));
    }
  }, [token, authHeaders, paperSessionId, paperSessionActive]);

  const savePaperExecutionCosts = async (): Promise<boolean> => {
    if (!token || !paperSession || paperSession.status !== "active" || paperExecutionCostSaving) return false;
    const feePct = normalizeRatePercent(paperExecutionCostDraft.fee_pct, 10);
    const exitPct = normalizeRatePercent(paperExecutionCostDraft.exit_slippage_pct, 5);
    if (feePct === null || exitPct === null) {
      setError("کارمزد باید بین صفر تا 10٪ و اختلاف احتمالی قیمت هنگام خروج بین صفر تا 5٪ باشد.");
      return false;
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
      setNotice("برآورد هزینه معاملات دمو ذخیره شد؛ این اعداد تخمینی هستند و نرخ قطعی صرافی نیستند.");
      return true;
    } catch (err) {
      setError(networkAwareError(err, "ذخیره فرض هزینه اجرا انجام نشد."));
      return false;
    } finally {
      setPaperExecutionCostSaving(false);
    }
  };

  const savePaperRiskSettings = async (): Promise<boolean> => {
    if (!token || !paperSession || paperSession.status !== "active" || paperRiskSaving) return false;
    const paperIntegerLimitsValid = Number.isInteger(Number(paperRiskDraft.max_concurrent_positions)) && Number(paperRiskDraft.max_concurrent_positions) >= 1 && Number(paperRiskDraft.max_concurrent_positions) <= paperMaxConcurrentPositionsLimit
      && Number.isInteger(Number(paperRiskDraft.max_daily_trades)) && Number(paperRiskDraft.max_daily_trades) >= 1 && Number(paperRiskDraft.max_daily_trades) <= paperMaxDailyTradesLimit;
    if (!paperIntegerLimitsValid) { setError(`موقعیت‌های هم‌زمان باید بین 1 تا ${paperMaxConcurrentPositionsLimit} و ورود روزانه بین 1 تا ${paperMaxDailyTradesLimit} باشد.`); return false; }
    const rawRisk = Number(paperRiskDraft.risk_per_trade_pct); const rawPositions = Number(paperRiskDraft.max_concurrent_positions); const safeRisk = clampRiskPerTradePct(rawRisk, 10, rawPositions, 2.0); const derivedDailyLossPct = Math.round(Math.max(0.5, Math.min(10, safeRisk * rawPositions)) * 100) / 100;
    if (!Number.isFinite(derivedDailyLossPct) || derivedDailyLossPct > 10.0001) { setError("با این ریسک و تعداد موقعیت، سقف زیان لازم از محدودیت 10٪ حساب بیشتر می‌شود. ریسک هر موقعیت یا تعداد موقعیت‌ها را کاهش دهید."); return false; }
    setPaperRiskSaving(true);
    setError("");
    try {
      const marginPayload = paperRiskDraft.max_margin_per_trade_mode === "percentage"
        ? {
            ...paperRiskDraft,
            risk_per_trade_pct: String(safeRisk), max_daily_loss_pct: String(derivedDailyLossPct),
            max_concurrent_positions: Number(paperRiskDraft.max_concurrent_positions),
            max_daily_trades: Number(paperRiskDraft.max_daily_trades),
            max_margin_per_trade_usdt: (Number(paperRiskDraft.allocation_usdt) * Number(paperRiskDraft.max_margin_per_trade_pct) / 100).toFixed(8),
          }
        : {
            ...paperRiskDraft,
            risk_per_trade_pct: String(safeRisk), max_daily_loss_pct: String(derivedDailyLossPct),
            max_concurrent_positions: Number(paperRiskDraft.max_concurrent_positions),
            max_daily_trades: Number(paperRiskDraft.max_daily_trades),
            max_margin_per_trade_pct: null,
          };
      const response = await fetch(`${API_URL}/trading-bot/paper/risk-settings`, {
        method: "PUT", headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify(marginPayload), cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const normalizedSettings = payload.risk_settings as PaperRiskSettings;
      setPaperRiskSettings(normalizedSettings);
      setPaperMaxConcurrentPositionsLimit(Math.max(1, Math.min(10, Number(payload.max_allowed_concurrent_positions) || 5)));
      setPaperMaxDailyTradesLimit(Math.max(1, Math.min(20, Number(payload.max_allowed_daily_trades) || 10)));
      setPaperRiskDraft({ risk_profile: normalizedSettings.risk_profile, allocation_usdt: normalizedSettings.allocation_usdt, max_margin_per_trade_usdt: normalizedSettings.max_margin_per_trade_usdt, max_margin_per_trade_pct: normalizedSettings.max_margin_per_trade_pct, max_margin_per_trade_mode: normalizedSettings.max_margin_per_trade_pct ? "percentage" : "fixed", risk_per_trade_pct: normalizedSettings.risk_per_trade_pct, max_daily_loss_pct: normalizedSettings.max_daily_loss_pct, max_concurrent_positions: normalizedSettings.max_concurrent_positions, max_daily_trades: normalizedSettings.max_daily_trades, max_leverage: normalizedSettings.max_leverage, risk_acknowledged: normalizedSettings.risk_acknowledged, risk_disclaimer_accepted: normalizedSettings.risk_disclaimer_accepted, move_stop_to_breakeven_after_tp1: normalizedSettings.move_stop_to_breakeven_after_tp1 });
      setPaperRiskSettingsPersisted(true);
      setNotice("محدودیت‌های مدیریت ریسک حساب دمو ذخیره شد؛ اجرای خودکار همچنان غیرفعال است.");
      setPaperRiskPreview(null);
      return true;
    } catch (err) {
      setError(networkAwareError(err, "ذخیره تنظیمات ریسک انجام نشد."));
      return false;
    } finally { setPaperRiskSaving(false); }
  };

  const registerOpportunitySave = useCallback((save: () => Promise<boolean>, reset: () => void, dirty: boolean, valid: boolean) => {
    setOpportunitySave((current) => current?.save === save && current.reset === reset && current.dirty === dirty && current.valid === valid ? current : { save, reset, dirty, valid });
  }, []);

  const paperExecutionCostDraftDirty = !paperExecutionCosts
    || Number(paperExecutionCostDraft.fee_pct) !== Number((Number(paperExecutionCosts.fee_rate) * 100).toFixed(6))
    || Number(paperExecutionCostDraft.exit_slippage_pct) !== Number((Number(paperExecutionCosts.exit_slippage_rate) * 100).toFixed(6));
  const settingsDirty = paperRiskDraftDirty || paperExecutionCostDraftDirty || opportunitySave?.dirty === true || paperAutoLeverageDirty; const demoDirty = paperSession !== null && paperRiskSettings !== null && paperExecutionCosts !== null && settingsDirty; const mainDirty = mainSettingsDraft !== null && (mainSettingsDraftDirty || mainAutoLeverageDirty); const requestBotTabSwitch = (nextTab: "dashboard" | "settings" | "trading" | "reports" | "guide" | "main") => { if (nextTab === activeBotView) return; const hasUnsaved = activeBotView === "settings" && (activeAccountMode === "main" ? mainDirty : demoDirty); if (hasUnsaved) { setPendingTabSwitch(nextTab); return; } if (nextTab === "reports") setReportsSubtab(activeAccountMode === "paper" ? "demo" : "main"); setActiveBotView(nextTab); };

  const discardAllBotSettings = () => {
    if (paperRiskSettings) setPaperRiskDraft({
      risk_profile: paperRiskSettings.risk_profile, allocation_usdt: paperRiskSettings.allocation_usdt,
      max_margin_per_trade_usdt: paperRiskSettings.max_margin_per_trade_usdt, max_margin_per_trade_pct: paperRiskSettings.max_margin_per_trade_pct,
      max_margin_per_trade_mode: paperRiskSettings.max_margin_per_trade_mode ?? "percentage",
      risk_per_trade_pct: paperRiskSettings.risk_per_trade_pct, max_daily_loss_pct: paperRiskSettings.max_daily_loss_pct,
      max_concurrent_positions: paperRiskSettings.max_concurrent_positions, max_daily_trades: paperRiskSettings.max_daily_trades,
      max_leverage: paperRiskSettings.max_leverage, risk_acknowledged: paperRiskSettings.risk_acknowledged, risk_disclaimer_accepted: paperRiskSettings.risk_disclaimer_accepted,
      move_stop_to_breakeven_after_tp1: paperRiskSettings.move_stop_to_breakeven_after_tp1,
    });
    if (paperExecutionCosts) setPaperExecutionCostDraft({
      fee_pct: (Number(paperExecutionCosts.fee_rate) * 100).toString(),
      exit_slippage_pct: (Number(paperExecutionCosts.exit_slippage_rate) * 100).toString(),
    });
    opportunitySave?.reset();
    setPaperAutoLeverage(savedPaperAutoLeverage);
    setError("");
    setNotice("تغییرات ذخیره‌نشده کنار گذاشته شد.");
  };

  const saveAllBotSettings = async (): Promise<boolean> => {
    if (!paperSession || paperSession.status !== "active" || settingsSaving) return false;
    setSettingsSaving(true);
    setError("");
    setNotice("");
    try {
      const riskOk = paperRiskDraftDirty ? await savePaperRiskSettings() : true;
      if (!riskOk) return false;
      const costsOk = paperExecutionCostDraftDirty ? await savePaperExecutionCosts() : true;
      if (!costsOk) return false;
      // Risk and cost settings can be saved independently; preferences are optional
      // when their panel is not mounted (there is no unsaved child draft to persist).
      const preferencesOk = opportunitySave ? (opportunitySave.dirty ? await opportunitySave.save() : true) : true;
      if (!preferencesOk) return false;
      try {
        window.localStorage.setItem("trademun_paper_auto_leverage", String(paperAutoLeverage));
      } catch {
        // Ignore storage access errors
      }
      setSavedPaperAutoLeverage(paperAutoLeverage);
      setNotice("همه تنظیمات ریسک، هزینه و پایش با موفقیت ذخیره شدند."); return true;
    } finally {
      setSettingsSaving(false);
    }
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
        const pnlText = `${pnl >= 0 ? "+" : ""}${displayUsdtAmount(quote.estimated_net_realized_pnl_usdt)} USDT`;
        const quantityText = quote.depth_complete
          ? `کل حجم ${displayAmount(quote.estimated_filled_quantity, 6)} قابل بستن است.`
          : `فعلاً ${displayAmount(quote.estimated_filled_quantity, 6)} از ${displayAmount(quote.requested_quantity, 6)} قابل بستن است؛ باقی‌مانده باز می‌ماند.`;
        setConfirmation({
          title: `بستن ${item.symbol} · ${item.timeframe}`,
          description: `قیمت تقریبی خروج: ${displayAmount(quote.estimated_average_exit_price, 6)} USDT\nسود/زیان تخمینی این بخش: ${pnlText}\n${quantityText}\n\nاین فقط شبیه‌سازی است؛ سفارش واقعی به نوبیتکس ارسال نمی‌شود. قیمت نهایی ممکن است هنگام تأیید تغییر کند.`,
          confirmLabel: "تأیید بستن موقعیت",
          onConfirm: async () => { setConfirmation(null); await closePaperPosition(item, true); },
        });
      } catch (err) {
        setError(networkAwareError(err, "دریافت برآورد قیمت بستن موقعیت انجام نشد."));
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
        ? "موقعیت دمو با عمق قابل‌مشاهده بسته شد؛ هیچ سفارش واقعی ارسال نشد."
        : `بخشی از موقعیت دمو بسته شد؛ مقدار باقی‌مانده: ${payload.remaining_quantity}. برای ادامه دوباره اقدام کنید.`);
      await Promise.all([loadPaperSession(), loadPaperPositions(), loadPaperEvents(), loadPaperCostEvents(), loadPaperReport(), loadPaperDailyRisk()]);
    } catch (err) {
      setError(networkAwareError(err, "بستن موقعیت دمو انجام نشد."));
    } finally {
      paperCloseRequests.current.delete(item.id);
      setPaperCloseLoading(null);
    }
  };

  const openPaperOpportunity = async (item: PaperOpportunity, confirmed = false, confirmedPreview?: PaperRiskPreview) => {
    if (activeAccountMode !== "paper") return;
    if (item.market_side_enabled === false) {
      setError("سیگنال تریدمون پیدا شده، اما جهت خرید یا فروش این بازار در نوبیتکس فعال نیست؛ ثبت موقعیت برای این جهت مسدود است.");
      return;
    }
    if (!token || !paperSession || paperSession.status !== "active") {
      setError("برای ثبت موقعیت، ابتدا یک حساب دمو فعال ایجاد کنید.");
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
    const key = `${item.market_symbol}-${item.timeframe}`;
    if (paperEntryRequests.current.has(key)) return;
    let preview = confirmedPreview ?? null;
    if (!confirmed) {
      preview = await previewPaperOpportunity(item);
      if (!preview) return;
    } else if (!preview) {
      return;
    }
    if (!confirmed && (preview.market_minimum_enforced !== true || preview.order_minimum_passed !== true)) {
      setError("حجم محاسبه‌شده به حداقل سفارش تعهدی 0.5 USDT نمی‌رسد؛ تا اصلاح بودجه یا ریسک، ثبت این موقعیت ممکن نیست.");
      return;
    }
    if (!confirmed) {
      const remainingAfterEntry = preview.remaining_allocation_usdt == null
        ? null
        : Math.max(0, Number(preview.remaining_allocation_usdt) - Number(preview.margin_required_usdt));
      setConfirmation({
        title: "تأیید ثبت معامله دمو",
        description: `${item.market_symbol} · ${item.timeframe} · ${item.direction === "long" ? "خرید" : "فروش"} · اهرم درخواستی ${preview.requested_leverage ?? paperRiskSettings.max_leverage}x، اهرم قابل‌استفاده برای این نماد ${preview.effective_leverage ?? paperRiskSettings.max_leverage}x. ${preview.personal_limits_checked ? "محدودیت حساب نوبیتکس نیز بررسی شد." : "سقف عمومی بازار بررسی شد؛ محدودیت شخصی حساب در این پیش‌نمایش تأیید نشده است."} وجه تضمین پایه (برآورد): ${displayUsdtAmount(preview.margin_required_usdt)} USDT · ${preview.market_minimum_enforced ? `حداقل مبلغ سفارش تعهدی ${displayUsdtAmount(preview.margin_min_notional_usdt ?? "0.5")} USDT است.` : "حداقل مبلغ سفارش تعهدی در پیش‌نمایش مشخص نشد."} · زیان برآوردی تا حد ضرر: ${displayUsdtAmount(preview.estimated_stop_loss_usdt)} USDT.${remainingAfterEntry == null ? "" : ` بودجه تخصیص پس از این ورود: ${displayUsdtAmount(remainingAfterEntry)} USDT.`} اندازه موقعیت با توجه به ریسک و وجه تضمین پایه مصرف‌شده قبلی به‌صورت خودکار محاسبه شد. سرور پیش از ثبت، تحلیل تازه، سرمایه، ریسک و عمق بازار را دوباره کنترل می‌کند. فقط شبیه‌سازی است؛ هیچ سفارش واقعی ارسال نمی‌شود.`,
        confirmLabel: "تأیید و ثبت دمو",
        onConfirm: async () => { setConfirmation(null); await openPaperOpportunity(item, true, preview!); },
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
      if (!response.ok) {
        const message = errorText(payload.detail);
        const reference = response.headers.get("X-TradingBot-Error-Reference");
        const occurredAt = new Date().toLocaleString("fa-IR-u-nu-latn");
        throw new Error(reference
          ? `${message} شناسه پیگیری: ${reference} · زمان: ${occurredAt}`
          : message);
      }
      paperEntryIdempotencyKeys.current.delete(key);
      setActiveBotView("trading");
      setNotice(payload.duplicate
        ? `درخواست ${item.market_symbol} قبلاً ثبت شده است؛ موقعیت تکراری ساخته نشد. شناسه موقعیت: #${payload.position_id ?? "—"}.`
        : `موقعیت دمو ${item.market_symbol} · ${item.timeframe} با شناسه #${payload.position_id ?? "—"} ثبت شد. موقعیت در بخش «معاملات ← موقعیت‌های ثبت‌شده» نمایش داده می‌شود؛ هیچ سفارش واقعی ارسال نشد.`);
      await Promise.all([loadPaperSession(), loadPaperPositions(), loadPaperEvents(), loadPaperCostEvents(), loadPaperReport(), loadPaperDailyRisk()]);
      window.requestAnimationFrame(() => window.requestAnimationFrame(() => document.getElementById("bot-paper-positions")?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" })));
    } catch (err) {
      setError(networkAwareError(err, "ثبت موقعیت دمو انجام نشد."));
    } finally {
      paperEntryRequests.current.delete(key);
      setPaperEntryLoading(null);
    }
  };

  const previewPaperOpportunity = async (item: PaperOpportunity): Promise<PaperRiskPreview | null> => {
    if (activeAccountMode !== "paper" || !token || !paperSession || paperSession.status !== "active" || !paperRiskSettings || paperRiskDraftDirty || paperRiskPreviewLoading) return null;
    const key = `${item.market_symbol}-${item.timeframe}`;
    setPaperRiskPreviewLoading(key);
    setError("");
    try {
      const response = await fetch(`${API_URL}/trading-bot/paper/risk-preview`, {
        method: "POST", headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({
          market_symbol: item.market_symbol,
          side: item.direction,
          entry_price: String(item.price),
          stop_loss: String(item.stop_loss),
          leverage: paperRiskSettings.max_leverage,
        }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = payload.detail;
        const validation = Array.isArray(detail)
          ? detail.map((item) => typeof item?.loc?.join === "function" ? `${item.loc.join(".")}: ${item.msg ?? "invalid"}` : "invalid request").join("؛ ")
          : errorText(detail);
        throw new Error(`محاسبه حجم انجام نشد: ${validation}`);
      }
      const preview = payload.preview as PaperRiskPreview;
      setPaperRiskPreview({ key, data: preview });
      return preview;
    } catch (err) {
      setError(networkAwareError(err, "محاسبه حجم دمو انجام نشد."));
      return null;
    } finally { setPaperRiskPreviewLoading(null); }
  };

  const exportPaperPositionsExcel = async () => {
    if (!token || !paperSessionId || paperExportLoading) return;
    setPaperExportLoading(true);
    setError("");
    try {
      const response = await fetch(
        `${API_URL}/trading-bot/paper/positions/export?session_id=${paperSessionId}`,
        { headers: authHeaders, cache: "no-store" }
      );
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(errorText(payload.detail) || "خروجی اکسل دریافت نشد.");
      }
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "trademun-paper-closed-trades.xlsx";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.URL.revokeObjectURL(url);
      setNotice("گزارش معاملات بسته‌شده دمو با موفقیت آماده شد.");
    } catch (err) {
      setError(networkAwareError(err, "ساخت خروجی اکسل انجام نشد."));
    } finally {
      setPaperExportLoading(false);
    }
  };

  const loadPaperPositions = useCallback(async (silent = false, includeClosed = !silent) => {
    if (!token || !paperSessionId || paperPositionsRequestInFlight.current) return;
    paperPositionsRequestInFlight.current = true;
    if (!silent) setPaperPositionsLoading(true);
    try {
      const sortKey = paperClosedSort.key;
      const base = `${API_URL}/trading-bot/paper/positions?session_id=${paperSessionId}&limit=10`;
      const shouldLoadClosed = includeClosed;
      const openRequest = fetch(`${base}&status_filter=open&offset=0&sort_by=updated_at&sort_direction=desc`, { headers: authHeaders, cache: "no-store" });
      const closedRequest = shouldLoadClosed
        ? fetch(`${base}&status_filter=closed&offset=${paperClosedPage * 10}&sort_by=${sortKey}&sort_direction=${paperClosedSort.direction}`, { headers: authHeaders, cache: "no-store" })
        : Promise.resolve(null);
      const [openResponse, closedResponse] = await Promise.all([openRequest, closedRequest]);
      const openPayload = await openResponse.json().catch(() => ({}));
      const closedPayload = closedResponse ? await closedResponse.json().catch(() => ({})) : null;
      if (!openResponse.ok) throw new Error(errorText(openPayload.detail));
      if (closedResponse && !closedResponse.ok) throw new Error(errorText(closedPayload?.detail));
      const openRows = Array.isArray(openPayload.positions) ? openPayload.positions : [];
      if (closedPayload) {
        const closedRows = Array.isArray(closedPayload.positions) ? closedPayload.positions : [];
        setPaperPositions([...openRows, ...closedRows]);
      } else {
        setPaperPositions((current) => [...openRows, ...current.filter((item) => item.status === "closed")]);
      }
      const counts = openPayload.counts ?? closedPayload?.counts;
      if (counts && typeof counts === "object") {
        setPaperPositionCounts({
          open: Math.max(0, Number(counts.open) || 0),
          closed: Math.max(0, Number(counts.closed) || 0),
          total: Math.max(0, Number(counts.total) || 0),
        });
      }
    } catch (err) {
      setPaperPositions((current) => current.map((item) => item.status === "open" ? {
        ...item,
        live_mark_price: null,
        live_last_trade_price: null,
        live_mark_at: null,
        live_mark_source: null,
        live_mark_timestamp_source: null,
        live_mark_status: "waiting",
        live_mark_age_seconds: null,
        live_exit_fee_estimate: null,
        live_exit_slippage_estimate: null,
        live_unrealized_pnl_estimate: null,
        live_net_equity_pnl_estimate: null,
      } : item));
      setError(networkAwareError(err, "دریافت موقعیت‌های دمو انجام نشد."));
    } finally {
      paperPositionsRequestInFlight.current = false;
      if (!silent) setPaperPositionsLoading(false);
    }
  }, [token, authHeaders, paperSessionId, paperClosedPage, paperClosedSort]);

  const loadPaperEvents = useCallback(async () => {
    if (!token || !paperSessionId || paperEventsRequestInFlight.current) return;
    paperEventsRequestInFlight.current = true;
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
      const backgroundScan = events.find((event) => event.event_type === "opportunity_scan" && event.payload?.scan_source === "background");
      const backgroundPayload = backgroundScan?.payload as unknown as PaperOpportunityResult | undefined;
      const backgroundScanAt = typeof backgroundPayload?.scan_at === "string"
        ? backgroundPayload.scan_at
        : backgroundScan?.created_at || null;
      const incomingScanTime = backgroundScanAt ? Date.parse(backgroundScanAt) : Number.NaN;
      const currentScanTime = paperOpportunityScanAt.current ? Date.parse(paperOpportunityScanAt.current) : Number.NaN;
      if (backgroundPayload && Number.isFinite(incomingScanTime) && (!Number.isFinite(currentScanTime) || incomingScanTime > currentScanTime)) {
        setPaperOpportunities(backgroundPayload);
        paperOpportunityScanAt.current = backgroundScanAt;
      }
      setPaperEvents(events);
    } catch (err) {
      setError(networkAwareError(err, "دریافت رویدادهای ربات انجام نشد."));
    } finally {
      paperEventsRequestInFlight.current = false;
    }
  }, [token, authHeaders, paperSessionId]);

  const loadPaperCostEvents = useCallback(async (append = false) => {
    const requestedSessionId = paperSessionId;
    if (!token || !requestedSessionId || paperCostEventsRequestInFlight.current === requestedSessionId) return;
    if (append && paperCostNextBeforeId === null) return;
    paperCostEventsRequestInFlight.current = requestedSessionId;
    setPaperCostEventsLoading(true);
    try {
      const cursor = append ? `&before_id=${paperCostNextBeforeId}` : "";
      const response = await fetch(`${API_URL}/trading-bot/paper/cost-events?session_id=${requestedSessionId}&limit=50${cursor}`, {
        headers: authHeaders,
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      if (paperCostEventsSessionRef.current !== requestedSessionId) return;
      const nextEvents = Array.isArray(payload.events) ? payload.events as PaperCostLedgerEvent[] : [];
      const merged = new Map<number, PaperCostLedgerEvent>();
      for (const item of paperCostEventsRef.current) merged.set(item.id, item);
      for (const item of nextEvents) merged.set(item.id, item);
      const mergedEvents = [...merged.values()].sort((left, right) => right.id - left.id);
      paperCostEventsRef.current = mergedEvents;
      setPaperCostEvents(mergedEvents);
      const nextSummary = payload.summary && typeof payload.summary === "object"
        ? payload.summary as PaperCostLedgerSummary
        : null;
      setPaperCostSummary(nextSummary);
      if (nextSummary && Number.isFinite(nextSummary.total_count)) {
        const hasMore = mergedEvents.length < nextSummary.total_count;
        setPaperCostHasMore(hasMore);
        setPaperCostNextBeforeId(hasMore ? mergedEvents[mergedEvents.length - 1]?.id ?? null : null);
      } else {
        setPaperCostHasMore(payload.has_more === true);
        setPaperCostNextBeforeId(typeof payload.next_before_id === "number" ? payload.next_before_id : null);
      }
    } catch (err) {
      if (paperCostEventsSessionRef.current === requestedSessionId) {
        setError(networkAwareError(err, "دریافت دفتر مالی دمو انجام نشد."));
      }
    } finally {
      if (paperCostEventsRequestInFlight.current === requestedSessionId) {
        paperCostEventsRequestInFlight.current = null;
        if (paperCostEventsSessionRef.current === requestedSessionId) setPaperCostEventsLoading(false);
      }
    }
  }, [token, authHeaders, paperSessionId, paperCostNextBeforeId]);

  const loadPaperReport = useCallback(async () => {
    if (!token || !paperSessionId || paperReportRequestInFlight.current) return;
    paperReportRequestInFlight.current = true;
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
      setError(networkAwareError(err, "دریافت گزارش عملکرد دمو انجام نشد."));
    } finally {
      paperReportRequestInFlight.current = false;
      setPaperReportLoading(false);
    }
  }, [token, authHeaders, paperSessionId]);

  const startPaperSession = async (confirmed = false) => {
    if (!token) return;
    const amount = paperEquityMode === "fixed" ? normalizeUsdtAmount(paperEquity) : null;
    const percentage = Number(paperWalletPercentage);
    if (paperEquityMode === "fixed" && !amount) {
      setError("سرمایه دمو باید یک عدد مثبت به USDT باشد.");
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
        ? `سرمایه دمو حساب برابر ${paperWalletPercentage}٪ از موجودی فعال کیف‌پول تعهدی نوبیتکس خواهد بود؛ کیف‌پول اسپات در محاسبه وارد نمی‌شود. برآورد بر اساس آخرین snapshot: ${displayUsdtAmount(estimatedEquity)} USDT از ${displayUsdtAmount(walletTotalsUsdt?.margin_active_usdt)} USDT (زمان دریافت: ${walletSnapshotAt ? new Date(walletSnapshotAt).toLocaleString("fa-IR-u-nu-latn") : "نامشخص"}). سرور پیش از ایجاد حساب موجودی را دوباره می‌خواند؛ اگر ارزش‌گذاری کامل نباشد، درخواست رد می‌شود. هیچ وجهی منتقل نمی‌شود.`
        : `یک حساب دمو مستقل با سرمایه اولیه ${displayUsdtAmount(amount)} USDT ایجاد می‌شود. این مبلغ فقط برای بررسی دمو است و از کیف‌پول نوبیتکس برداشت یا منتقل نمی‌شود.`;
      setConfirmation({ title: "ایجاد حساب دمو", description: description + " اجرای خودکار نیز فعال نخواهد شد.", confirmLabel: "ایجاد حساب دمو", onConfirm: async () => { setConfirmation(null); await startPaperSession(true); } });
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
      if (!response.ok) throw new Error(payload.detail === "active_paper_session_exists" ? "یک حساب دمو فعال دارید." : errorText(payload.detail));
      setPaperSession(payload.session as PaperSession);
      setPaperPositions([]);
      setNotice("حساب دمو ایجاد شد؛ هنوز پردازش خودکار معاملات فعال نشده است.");
    } catch (err) {
      setError(networkAwareError(err, "ایجاد حساب دمو انجام نشد."));
    } finally {
      setPaperLoading(false);
    }
  };

  const stopPaperSession = async (confirmed = false) => {
    if (!token || !paperSession || paperSession.status !== "active") return;
    if (!confirmed) {
      setConfirmation({ title: "توقف حساب دمو", description: "با توقف حساب، امکان ثبت موقعیت جدید غیرفعال می‌شود. موقعیت‌های باز باید ابتدا بسته شوند؛ این اقدام هیچ سفارش واقعی ارسال نمی‌کند.", confirmLabel: "توقف حساب دمو", onConfirm: async () => { setConfirmation(null); await stopPaperSession(true); } });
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
      if (!response.ok) throw new Error(payload.detail === "paper_session_has_open_positions" ? "تا وقتی موقعیت دمو باز دارید، نشست متوقف نمی‌شود." : errorText(payload.detail));
      setPaperSession(payload.session as PaperSession);
      await Promise.all([loadPaperEvents(), loadPaperCostEvents(), loadPaperReport(), loadPaperDailyRisk()]);
      setNotice("حساب دمو متوقف شد.");
    } catch (err) {
      setError(networkAwareError(err, "توقف حساب دمو انجام نشد."));
    } finally {
      setPaperLoading(false);
    }
  };

  const loadPaperOpportunities = async () => {
    if (activeAccountMode !== "paper") return;
    if (!token) {
      setError("نشست کاربری معتبر نیست؛ دوباره وارد حساب شوید.");
      return;
    }
    if (!paperSession || paperSession.status !== "active") {
      setError("برای بررسی فرصت‌ها، ابتدا یک حساب دمو فعال ایجاد کنید.");
      return;
    }
    if (paperOpportunityRequest.current) return;
    paperOpportunityRequest.current = true;
    setPaperRiskPreview(null);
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
          ? "ابتدا حساب دمو فعال ایجاد کنید."
          : errorText(detail));
      }
      setPaperOpportunities(payload as PaperOpportunityResult);
      paperOpportunityScanAt.current = typeof payload.scan_at === "string" ? payload.scan_at : new Date().toISOString();
      setNotice("بررسی فرصت‌ها تکمیل شد؛ این فهرست فقط غربال‌گری تحلیلی است و معامله‌ای ایجاد نکرده است.");
    } catch (err) {
      setError(networkAwareError(err, "بررسی فرصت‌های دمو انجام نشد."));
    } finally {
      paperOpportunityRequest.current = false;
      setPaperOpportunityLoading(false);
    }
  };

  const loadMarginMarkets = useCallback(async () => {
    const now = Date.now();
    if (!token || marketRequestInFlight.current || now - marketLastRequestAt.current < 60_000) return;
    marketRequestInFlight.current = true;
    marketLastRequestAt.current = now;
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
      setError(networkAwareError(err, "بررسی بازارهای تعهدی انجام نشد."));
    } finally {
      marketRequestInFlight.current = false;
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
      if (!current?.connected) {
        setWalletTotalsUsdt(null);
        setWalletSnapshotAt(null);
        setPositions([]);
        setPositionsLoaded(false);
        setPositionsLoadError(false);
        setPositionsHasNext(false);
        }
    } catch (err) {
      setError(networkAwareError(err, "دریافت وضعیت اتصال انجام نشد."));
    } finally {
      setLoading(false);
    }
  }, [token, authHeaders]);

  useEffect(() => {
    let cancelled = false;
    void Promise.resolve().then(() => {
      if (cancelled) return;
      void loadConnection();
      void loadPaperSession();
      void loadMainSettings();
    });
    return () => { cancelled = true; };
  }, [loadConnection, loadPaperSession, loadMainSettings]);

  useEffect(() => {
    if (!token || activeAccountMode !== "paper") return;
    let cancelled = false;
    const loadCalendar = async () => {
      try {
        const response = await fetch(`${API_URL}/trading-bot/market-calendar`, {
          headers: authHeaders,
          cache: "no-store",
        });
        const payload = await response.json().catch(() => ({}));
        if (response.ok && !cancelled) setMarketCalendarStatus(payload as MarketCalendarStatus);
      } catch {
        // Calendar notice is informational; entry guards remain authoritative on the server.
      }
    };
    void loadCalendar();
    const refreshVisibleCalendar = () => {
      if (document.visibilityState === "visible") void loadCalendar();
    };
    const timer = window.setInterval(refreshVisibleCalendar, 60_000);
    document.addEventListener("visibilitychange", refreshVisibleCalendar);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshVisibleCalendar);
    };
  }, [token, authHeaders, activeAccountMode]);

  useEffect(() => {
    if (!paperSessionId || activeAccountMode !== "paper" || !["dashboard", "trading", "reports"].includes(activeBotView)) return;
    void loadPaperPositions(false, activeBotView !== "dashboard");
  }, [paperSessionId, activeAccountMode, activeBotView, loadPaperPositions]);

  useEffect(() => {
    if (!paperSessionId || activeAccountMode !== "paper") return;
    let cancelled = false;
    void Promise.resolve().then(() => {
      if (cancelled) return;
      if (activeBotView === "dashboard") {
        void loadPaperReport();
        void loadPaperDailyRisk();
      } else if (activeBotView === "trading") {
        void loadPaperEvents();
        void loadPaperRiskSettings();
        void loadPaperExecutionCosts();
        void loadPaperDailyRisk();
      } else if (activeBotView === "reports") {
        void loadPaperReport();
        void loadPaperCostEvents();
      } else if (activeBotView === "settings") {
        void loadPaperRiskSettings();
        void loadPaperExecutionCosts();
        void loadPaperDailyRisk();
      }
    });
    return () => { cancelled = true; };
  }, [paperSessionId, activeAccountMode, activeBotView, loadPaperEvents, loadPaperCostEvents, loadPaperReport, loadPaperRiskSettings, loadPaperExecutionCosts, loadPaperDailyRisk]);

  useEffect(() => {
    if (!paperSessionId || activeAccountMode !== "paper" || paperSession?.status !== "active" || !["dashboard", "trading"].includes(activeBotView)) return;
    const refreshSessionSummary = () => {
      if (document.visibilityState === "visible") void loadPaperSession(true);
    };
    const timer = window.setInterval(refreshSessionSummary, 30000);
    document.addEventListener("visibilitychange", refreshSessionSummary);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshSessionSummary);
    };
  }, [paperSessionId, paperSession?.status, activeAccountMode, activeBotView, loadPaperSession]);

  useEffect(() => {
    const needsWalletSnapshot = (
      activeBotView === "settings"
      && (activeAccountMode === "main" || paperEquityMode === "wallet_pct")
    ) || (
      activeAccountMode === "main"
      && (activeBotView === "dashboard" || activeBotView === "main")
    );
    if (!connection?.connected || !needsWalletSnapshot) return;
    const refreshAccountSnapshot = () => {
      if (document.visibilityState !== "visible" || walletRequestInFlight.current) return;
      void loadWallets();
      if (activeAccountMode === "main") void loadPositions();
    };
    // Load one snapshot when entering the relevant view; subsequent refreshes are manual.
    refreshAccountSnapshot();
  }, [connection?.connected, activeAccountMode, activeBotView, paperEquityMode, loadWallets, loadPositions]);

  useEffect(() => {
    if (!paperSessionId || activeAccountMode !== "paper" || paperSession?.status !== "active" || activeBotView !== "trading") return;
    const refreshActivity = () => {
      if (document.visibilityState !== "visible") return;
      void loadPaperEvents();
    };
    const timer = window.setInterval(refreshActivity, 30000);
    document.addEventListener("visibilitychange", refreshActivity);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshActivity);
    };
  }, [paperSessionId, paperSession?.status, activeAccountMode, activeBotView, loadPaperEvents]);

  useEffect(() => {
    if (activeAccountMode !== "paper" || !["dashboard", "reports"].includes(activeBotView) || !paperSessionId || paperSession?.status !== "active") return;
    const refreshReportDetails = () => {
      if (document.visibilityState !== "visible") return;
      void loadPaperReport();
      if (activeBotView === "reports") void loadPaperCostEvents();
    };
    const timer = window.setInterval(refreshReportDetails, activeBotView === "reports" ? 60000 : 300000);
    document.addEventListener("visibilitychange", refreshReportDetails);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshReportDetails);
    };
  }, [activeBotView, activeAccountMode, paperSessionId, paperSession?.status, loadPaperCostEvents, loadPaperReport]);

  // Refresh marks only while the page is visible; a 15-second cadence limits API traffic.
  useEffect(() => {
    if (!paperSessionId || activeAccountMode !== "paper" || paperSession?.status !== "active" || !["dashboard", "trading"].includes(activeBotView)) return;
    const refreshVisiblePositions = () => {
      if (document.visibilityState === "visible") void loadPaperPositions(true);
    };
    const timer = window.setInterval(refreshVisiblePositions, 15000);
    document.addEventListener("visibilitychange", refreshVisiblePositions);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshVisiblePositions);
    };
  }, [paperSessionId, paperSession?.status, activeAccountMode, activeBotView, loadPaperPositions]);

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
    await connectNobitex();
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
          permissions: ["READ", "TRADE"],
        }),
        cache: "no-store",
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(payload.detail));
      const connected = payload.connection as Connection;
      setConnection(connected);
      setPublicKey("");
      setWalletTotalsUsdt(null);
      setWalletSnapshotAt(null);
      setMarginMarkets([]);
      setNotice("اتصال نوبیتکس برقرار شد؛ وضعیت مجوز سفارش اصلی را در بخش وضعیت ربات بررسی کنید.");
    } catch (err) {
      setError(networkAwareError(err, "اتصال حساب انجام نشد."));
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

      setWalletTotalsUsdt(null);
      setWalletSnapshotAt(null);
      setPositions([]);
      setMarginMarkets([]);
      setPrivateKey("");
      setPublicKey("");
      setNotice("اتصال قطع شد و اطلاعات کلید از رکورد فعال پاک شد.");
    } catch (err) {
      setError(networkAwareError(err, "قطع اتصال انجام نشد."));
    } finally {
      setDisconnecting(false);
    }
  };

  const handleDisconnect = async () => {
    if (!token) return;
    setConfirmation({ title: "قطع اتصال نوبیتکس", description: "اتصال حساب قطع و کلید ذخیره‌شده در تریدمون از رکورد فعال حذف می‌شود. حساب دمو و سوابق آن حذف نمی‌شوند.", confirmLabel: "قطع اتصال", onConfirm: async () => { setConfirmation(null); await performDisconnect(); } });
  };

  const dashboardOpenPaperPositions = paperPositions.filter((item) => item.status === "open");
  const displayedPaperPositions = activeBotView === "reports"
    ? paperPositions.filter((item) => item.status === "closed")
    : dashboardOpenPaperPositions;
  const pagedClosedPaperPositions = paperPositions.filter((item) => item.status === "closed");
  const setClosedSort = (key: typeof paperClosedSort.key) => {
    setPaperClosedSort((current) => ({
      key,
      direction: current.key === key && current.direction === "desc" ? "asc" : "desc",
    }));
    setPaperClosedPage(0);
  };
  const sortedMainPositions = useMemo(() => {
    const rows = positions.filter((item) => ["active", "open"].includes(String(item.status).toLowerCase()));
    const key = mainPositionSort.key;
    return rows.sort((a, b) => {
      const value = (item: MarginPositionRow): string | number => {
        if (key === "symbol") return `${item.srcCurrency}/${item.dstCurrency}`;
        if (key === "side") return String(item.side || "");
        return Number(item[key] ?? Number.NEGATIVE_INFINITY);
      };
      const left = value(a);
      const right = value(b);
      const comparison = typeof left === "string" && typeof right === "string"
        ? left.localeCompare(right)
        : Number(left) - Number(right);
      return mainPositionSort.direction === "asc" ? comparison : -comparison;
    });
  }, [positions, mainPositionSort]);
  const parseExchangePnl = (raw: string | null | undefined): number | null => {
    if (raw == null) return null;
    // Nobitex examples may use the Unicode minus sign (U+2212), which Number() rejects.
    const value = Number(String(raw).replace(/[−–]/g, "-").trim());
    return Number.isFinite(value) ? value : null;
  };
  const externalPositionPnlPercent = (item: MarginPositionRow): number | null => {
    // Use the exchange-reported ROI; never infer net PnL from price × leverage.
    return parseExchangePnl(item.unrealizedPNLPercent);
  };
  const externalPositionPnlAmount = (item: MarginPositionRow): number | null => (
    parseExchangePnl(item.unrealizedPNL)
  );
  const formatExternalPnlAmount = (value: number, currency?: string): string => (
    String(currency || "").toUpperCase() === "USDT"
      ? displayUsdtAmount(value)
      : Math.abs(value) < 1 ? value.toFixed(3) : value.toFixed(2)
  );
  const toggleMainPositionSort = (key: typeof mainPositionSort.key) => {
    setMainPositionSort((current) => ({
      key,
      direction: current.key === key && current.direction === "desc" ? "asc" : "desc",
    }));
  };
  const dashboardLiveMarksComplete = !paperPositionsLoading && dashboardOpenPaperPositions.every(
    (item) => item.live_mark_price !== null && item.live_mark_price !== undefined
      && item.live_net_equity_pnl_estimate !== null && item.live_net_equity_pnl_estimate !== undefined
      && (item.live_mark_source === "best_bid" || item.live_mark_source === "best_ask")
  );
  const dashboardHasLivePositionMarks = dashboardLiveMarksComplete && dashboardOpenPaperPositions.length > 0;
  const dashboardPersistedNetOpenPnl = dashboardOpenPaperPositions.reduce(
    (total, item) => total + Number(item.net_equity_pnl || 0) - Number(item.realized_pnl || 0),
    0,
  );
  const dashboardSessionNetOpenPnl = paperSession
    ? Number(paperSession.current_equity) - Number(paperSession.initial_equity) - Number(paperSession.realized_pnl)
    : 0;
  const dashboardUnrealizedPnl = !paperSession
    ? 0
    : dashboardLiveMarksComplete
      ? dashboardOpenPaperPositions.reduce(
          (total, item) => total + Number(item.live_net_equity_pnl_estimate || 0) - Number(item.realized_pnl || 0),
          0,
        )
      : !paperPositionsLoading
        ? dashboardPersistedNetOpenPnl
        : Number.isFinite(dashboardSessionNetOpenPnl) ? dashboardSessionNetOpenPnl : 0;
  const dashboardEquityEstimate = paperSession
    ? dashboardLiveMarksComplete
      ? Number(paperSession.current_equity) + dashboardUnrealizedPnl - dashboardPersistedNetOpenPnl
      : Number(paperSession.current_equity)
    : null;
  const dashboardTotalPnl = paperSession && dashboardEquityEstimate !== null
    ? dashboardEquityEstimate - Number(paperSession.initial_equity)
    : null;
  const dashboardTotalPnlPercent = paperSession && dashboardTotalPnl !== null && Number(paperSession.initial_equity) > 0
    ? (dashboardTotalPnl / Number(paperSession.initial_equity)) * 100
    : null;
  const reportReturnPct = paperReport?.period_return_available === true
    && paperReport.period_start_equity != null
    && Number(paperReport.period_start_equity) > 0
    ? (Number(paperReport.net_closed_pnl) / Number(paperReport.period_start_equity)) * 100
    : null;

  const dashboardMetrics = [
    { label: "معاملات بسته‌شده ربات", value: activeAccountMode === "paper" && paperReport ? String(paperReport.closed_trades) : "—", note: activeAccountMode === "paper" ? paperReport ? paperReport.auditable_closed_trades + " معامله قابل بررسی از " + paperReport.closed_trades : "گزارش هنوز دریافت نشده است" : "پس از فعال‌سازی و ثبت معاملات واقعی نمایش داده می‌شود", tone: "text-white", unit: "" },
    { label: "نرخ برد ربات", value: activeAccountMode === "paper" && paperReport?.win_rate_pct != null ? displayAmount(paperReport.win_rate_pct, 2) + "٪" : "—", note: activeAccountMode === "paper" ? "فقط معاملات بسته‌شده و قابل بررسی" : "هنوز سابقه واقعی ربات وجود ندارد", tone: activeAccountMode === "paper" && paperReport?.win_rate_pct != null ? "text-emerald-300" : "text-slate-400", unit: "" },
    { label: "سود/زیان معاملات بسته در ۳۰ روز", value: activeAccountMode === "paper" && paperReport && paperReport.auditable_closed_trades > 0 ? displayUsdtPnl(paperReport.net_closed_pnl) : "—", note: activeAccountMode !== "paper" ? "پس از ثبت معاملات واقعی ربات" : paperReport && paperReport.auditable_closed_trades > 0 ? "کل چرخه معاملات بسته‌شده · پس از کارمزد اجرا، بدون هزینه تمدید" : paperReport && paperReport.closed_trades > 0 ? "سوابق بسته‌شده نیازمند تطبیق هستند" : "هنوز معامله بسته‌شده قابل بررسی ندارید", tone: activeAccountMode === "paper" && paperReport && paperReport.auditable_closed_trades > 0 ? pnlToneClass(paperReport.net_closed_pnl) : "text-slate-400", unit: activeAccountMode === "paper" && paperReport && paperReport.auditable_closed_trades > 0 ? "USDT" : "" },
    { label: "بازده کل سرمایه", value: activeAccountMode === "paper" && dashboardTotalPnlPercent !== null ? displayPnl(String(dashboardTotalPnlPercent), 2) + "٪" : "—", note: activeAccountMode === "paper" ? dashboardHasLivePositionMarks ? "بازده نسبت به سرمایه اولیه، با احتساب موقعیت‌های باز" : "بر اساس ارزش ثبت‌شده؛ قیمت زنده همه موقعیت‌ها در دسترس نیست" : "تا شروع معاملات واقعی قابل محاسبه نیست", tone: activeAccountMode === "paper" && dashboardTotalPnlPercent !== null ? pnlToneClass(String(dashboardTotalPnlPercent)) : "text-slate-400", unit: "" },
  ];

  const closedReferenceMarkets = marketCalendarStatus?.markets.filter(
    (market) => market.symbol === "XAUTUSDT" && market.is_closed,
  ) ?? [];
  const referenceClosureLabel = closedReferenceMarkets.some((market) => market.closure_reason === "global_market_holiday")
    ? "تعطیلی رسمی"
    : closedReferenceMarkets.some((market) => market.closure_reason === "daily_maintenance")
      ? "وقفه روزانه"
      : "تعطیلی هفتگی";

  return (
    <section id="bot-center-panel" data-trading-bot="true" data-bot-view={activeBotView} data-bot-settings-tab={activeAccountMode === "paper" ? "demo" : "main"} data-bot-reports-tab={reportsSubtab} data-bot-guide-tab={guideSubtab} data-bot-account-mode={activeAccountMode} className="tm-bot-shell space-y-4 sm:space-y-5" dir="rtl">
      <div className="relative overflow-hidden rounded-2xl border border-[#d6ad60]/20 bg-[#0b1722] bg-[linear-gradient(180deg,rgba(214,173,96,0.06)_0%,rgba(7,19,28,0)_65%)] p-4 sm:p-5">
        <div className="pointer-events-none absolute -left-16 -top-20 h-48 w-48 rounded-full border border-[#d6ad60]/[0.08]" />
        <div className="relative flex items-start gap-3.5">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-[#d6ad60]/30 bg-[#d6ad60]/12 text-[#e2c17e] shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]">
            <BotIcon />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-black tracking-tight text-white sm:text-lg">ربات معامله‌گر تریدمون</h2>
              <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[10px] font-bold ${activeAccountMode === "paper" ? "border-sky-400/25 bg-sky-400/10 text-sky-200" : "border-amber-400/25 bg-amber-400/10 text-amber-200"}`}><span className={`h-1.5 w-1.5 rounded-full ${activeAccountMode === "paper" ? "bg-sky-300" : "bg-amber-300"}`} />{activeAccountMode === "paper" ? "حساب دمو" : "حساب اصلی"}</span>
              <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[10px] font-bold ${
                activeAccountMode === "main"
                  ? "border-amber-400/25 bg-amber-400/10 text-amber-200"
                  : paperDailyRisk?.paper_auto_entry_enabled
                    ? paperDailyRisk.paper_position_worker_enabled && paperDailyRisk.paper_auto_entry_worker_enabled && !paperDailyRisk.paper_kill_switch_active
                      ? "border-emerald-400/25 bg-emerald-400/10 text-emerald-200"
                      : "border-amber-400/25 bg-amber-400/10 text-amber-200"
                    : "border-sky-400/25 bg-sky-400/10 text-sky-200"
              }`}><span className={`h-1.5 w-1.5 rounded-full ${activeAccountMode === "main" ? "bg-amber-300" : paperDailyRisk?.paper_auto_entry_enabled ? paperDailyRisk.paper_position_worker_enabled && paperDailyRisk.paper_auto_entry_worker_enabled && !paperDailyRisk.paper_kill_switch_active ? "bg-emerald-300" : "bg-amber-300" : "bg-sky-300"}`} />
                {activeAccountMode === "main"
                  ? "اجرای واقعی غیرفعال"
                  : paperDailyRisk?.paper_auto_entry_enabled
                    ? paperDailyRisk.paper_position_worker_enabled && paperDailyRisk.paper_auto_entry_worker_enabled && !paperDailyRisk.paper_kill_switch_active
                      ? "ورود خودکار تنظیم شده"
                      : "خودکار · متوقف"
                    : "معاملات نیمه‌خودکار"}
              </span>
            </div>
            <p className="mt-1.5 max-w-3xl text-[11px] leading-5 text-slate-400">
              موجودی، فرصت‌ها، ریسک و عملکرد معاملات را مدیریت کنید.
            </p>
          </div>
        </div>
      </div>

      {activeAccountMode === "paper" && closedReferenceMarkets.length > 0 && (
        <div role="status" aria-live="polite" className="rounded-md border border-amber-400/15 bg-amber-400/[0.04] px-2.5 py-1.5 text-[10px] leading-4 text-amber-100">
          XAUT بسته است · ورود جدید متوقف شد ({referenceClosureLabel}).
        </div>
      )}

      {error && (
        <div role="alert" aria-live="assertive" className="sticky top-2 z-50 flex items-start justify-between gap-3 rounded-xl border border-rose-400/25 bg-[#351d25] p-3 text-xs leading-6 text-rose-100 shadow-[0_12px_32px_rgba(0,0,0,0.35)]">
          <span className="flex min-w-0 items-start gap-2"><AlertTriangle className="mt-1 h-4 w-4 shrink-0 text-rose-300" />{error}</span>
          <button type="button" onClick={() => setError("")} aria-label="بستن پیام خطا" className="min-h-9 shrink-0 rounded-md px-3 py-1.5 text-rose-100 hover:bg-white/10">بستن</button>
        </div>
      )}
      {notice && (
        <div role="status" aria-live="polite" className="sticky top-2 z-40 flex items-start justify-between gap-3 rounded-xl border border-emerald-400/20 bg-[#173329] p-3 text-xs leading-6 text-emerald-100 shadow-[0_12px_32px_rgba(0,0,0,0.28)]">
          <span className="flex min-w-0 items-start gap-2"><CheckCircle2 className="mt-1 h-4 w-4 shrink-0 text-emerald-300" />{notice}</span>
          <button type="button" onClick={() => setNotice("")} aria-label="بستن پیام" className="shrink-0 rounded-md px-2 py-1 text-emerald-100 hover:bg-white/10">بستن</button>
        </div>
      )}
      {newOpportunityAlert && (
        <div role="status" aria-live="polite" className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/[0.06] p-3 text-xs text-emerald-100">
          <span className="flex min-w-0 items-center gap-2"><CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-300" />{newOpportunityAlert}</span>
          <div className="flex shrink-0 items-center gap-2">
            <Button type="button" onClick={() => document.getElementById(newOpportunityAlert.includes("معاملات اصلی") ? "bot-main-opportunities" : "bot-opportunities")?.scrollIntoView({ behavior: "smooth", block: "center" })} className="h-8 bg-emerald-500/15 px-3 text-xs text-emerald-100 hover:bg-emerald-500/25">مشاهده فرصت‌ها</Button>
            <Button type="button" variant="ghost" onClick={() => setNewOpportunityAlert(null)} className="h-8 px-2 text-xs text-slate-400">بستن</Button>
          </div>
        </div>
      )}

      <div role="tablist" aria-label="بخش‌های ربات معامله‌گر" className="sticky top-[4.25rem] z-40 -mx-1 flex overflow-x-auto gap-1.5 [scrollbar-width:none] rounded-xl border border-white/[0.08] bg-[#0b1822]/95 backdrop-blur-sm p-1.5 shadow-[0_8px_22px_rgba(0,0,0,.24)] sm:mx-0 sm:grid sm:grid-cols-5 sm:gap-2">
        {([
          { id: "dashboard", label: "وضعیت ربات", icon: Wallet },
          { id: "settings", label: "تنظیمات ربات", icon: Settings2 },
          { id: activeAccountMode === "paper" ? "trading" : "main", label: "معاملات", icon: Activity },
          { id: "reports", label: "گزارش‌ها", icon: FileText },
          { id: "guide", label: "راهنما", icon: CircleHelp },
        ] as const).map((tab) => {
          const Icon = tab.icon;
          return (
            <button key={tab.id} type="button" role="tab" id={`bot-tab-${tab.id}`} aria-controls="bot-view-content" aria-selected={activeBotView === tab.id} onClick={() => requestBotTabSwitch(tab.id)} className={`flex min-h-11 min-w-0 shrink-0 items-center justify-center gap-1 rounded-lg px-3 text-[11px] font-bold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#d6ad60] sm:min-h-11 sm:gap-2 sm:px-1 sm:text-xs ${activeBotView === tab.id ? "bg-[#d6ad60] text-[#111720] shadow-[inset_0_1px_0_rgba(255,255,255,0.28)]" : "text-slate-400 hover:bg-white/[0.05] hover:text-white"} disabled:cursor-not-allowed disabled:opacity-35`}>
              <Icon className="h-3.5 w-3.5 shrink-0" /> <span className="whitespace-nowrap">{tab.label}</span>
            </button>
          );
        })}
      </div>
      {activeBotView === "dashboard" && (
        <div data-bot-section="dashboard-overview" className="flex flex-col gap-3">{(() => { const rawWr = activeAccountMode === "paper" && paperReport?.win_rate_pct != null ? Number(paperReport.win_rate_pct) : NaN; const hasWr = Number.isFinite(rawWr); const wrPct = hasWr ? Math.max(0, Math.min(100, rawWr)) : 0; const gaugeDash = `${((wrPct / 100) * 94.25).toFixed(2)} 94.25`; const startEq = activeAccountMode === "paper" ? Number(paperDailyRisk?.daily_start_equity_usdt) : NaN; const curEq = activeAccountMode === "paper" ? Number(paperDailyRisk?.current_equity_usdt) : NaN; const mainTotalPnl = activeAccountMode === "main" ? mainTradeHistory.reduce((acc, t) => acc + (Number.isFinite(Number(t.realized_pnl)) && String(t.realized_pnl ?? "").trim() !== "" ? Number(t.realized_pnl) : 0), 0) : 0; const eqDelta = activeAccountMode === "paper" ? (Number.isFinite(startEq) && Number.isFinite(curEq) ? curEq - startEq : 0) : (mainTradeHistory.length > 0 ? mainTotalPnl : 0); const sparkPts = eqDelta > 0 ? "4,24 28,22 52,18 76,14 96,10 116,6" : eqDelta < 0 ? "4,8 28,11 52,15 76,19 96,23 116,26" : "4,16 32,16 60,16 88,16 116,16"; const lossLimit = activeAccountMode === "paper" ? (Number(paperRiskSettings?.max_daily_loss_pct) > 0 ? Number(paperRiskSettings?.max_daily_loss_pct) : 5.5) : (Number(mainSettings?.max_daily_loss_pct) > 0 ? Number(mainSettings?.max_daily_loss_pct) : 5.5); const lossUsedRaw = activeAccountMode === "paper" && paperDailyRisk?.daily_loss_pct != null ? Number(paperDailyRisk.daily_loss_pct) : 0; const lossUsed = Number.isFinite(lossUsedRaw) && lossUsedRaw > 0 ? lossUsedRaw : 0; const lossRatio = Math.min(100, (lossUsed / lossLimit) * 100); const activeSlots = activeAccountMode === "paper" ? paperPositionCounts.open : mainOpenOrders.length; const slotLimit = activeAccountMode === "paper" ? (Number(paperRiskSettings?.max_concurrent_positions) > 0 ? Number(paperRiskSettings?.max_concurrent_positions) : 4) : (Number(mainSettings?.max_concurrent_positions) > 0 ? Number(mainSettings?.max_concurrent_positions) : 4); const filledBars = Math.min(4, activeSlots); return (<div data-bot-section="dashboard-svg-strip" className="mt-1 grid w-full min-w-0 grid-cols-2 gap-3 lg:grid-cols-4"><div className="flex items-center justify-between gap-3 rounded-xl border border-white/[0.08] bg-[#101d2a] p-3"><div className="min-w-0"><p className="text-[10px] font-medium text-slate-400">نرخ برد</p><p className="mt-1 font-mono text-sm font-bold tabular-nums text-[#e2c17e]" dir="ltr">{hasWr ? `${wrPct.toFixed(1)}%` : "—"}</p><p className="mt-0.5 text-[9px] text-slate-500">{activeAccountMode === "paper" ? "عملکرد دمو" : "گزارش حساب"}</p></div><svg viewBox="0 0 40 40" className="h-10 w-10 shrink-0 -rotate-90" aria-hidden="true"><circle cx="20" cy="20" r="15" fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="4" /><circle cx="20" cy="20" r="15" fill="none" stroke="#d6ad60" strokeWidth="4" strokeLinecap="round" strokeDasharray={gaugeDash} /></svg></div><div className="flex items-center justify-between gap-3 rounded-xl border border-white/[0.08] bg-[#101d2a] p-3"><div className="min-w-0"><p className="text-[10px] font-medium text-slate-400">روند سرمایه</p><p className="mt-1 font-mono text-sm font-bold tabular-nums text-white" dir="ltr">{activeAccountMode === "paper" ? (Number.isFinite(curEq) ? `${curEq.toFixed(2)}` : "—") : mainTradeHistory.length > 0 ? `${mainTotalPnl >= 0 ? "+" : ""}${mainTotalPnl.toFixed(2)}` : "—"}</p><p className="mt-0.5 text-[9px] text-slate-500">{activeAccountMode === "paper" ? (eqDelta > 0 ? "صعودی امروز" : eqDelta < 0 ? "کاهشی امروز" : "بدون تغییر") : mainTradeHistory.length === 0 ? "هنوز معامله بسته‌شده‌ای ثبت نشده" : eqDelta > 0 ? "سود کل تحقق‌یافته" : eqDelta < 0 ? "زیان کل تحقق‌یافته" : "بدون تغییر"}</p></div><svg viewBox="0 0 120 32" className="h-8 w-24 shrink-0" aria-hidden="true"><polyline fill="none" stroke={eqDelta > 0 ? "#6ee7b7" : eqDelta < 0 ? "#fda4af" : "#d6ad60"} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" points={sparkPts} /></svg></div><div className="flex flex-col justify-between rounded-xl border border-white/[0.08] bg-[#101d2a] p-3"><div className="flex items-center justify-between gap-2"><p className="text-[10px] font-medium text-slate-400">مصرف حد زیان روزانه</p><span className="font-mono text-[10px] tabular-nums text-[#e2c17e]" dir="ltr">{lossUsed.toFixed(1)}% / {lossLimit.toFixed(1)}%</span></div><div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-white/[0.08]"><div className="h-full rounded-full bg-[#d6ad60] transition-all" style={{ width: `${lossRatio.toFixed(1)}%` }} /></div><p className="mt-1.5 text-[9px] text-slate-500">سقف پیش‌فرض 5.5% · کنترل ریسک فعال</p></div><div className="flex flex-col justify-between rounded-xl border border-white/[0.08] bg-[#101d2a] p-3"><div className="flex items-center justify-between gap-2"><p className="text-[10px] font-medium text-slate-400">اسلات‌های فعال</p><span className="font-mono text-[10px] tabular-nums text-[#e2c17e]" dir="ltr">{activeSlots} / {slotLimit} (max 8)</span></div><div className="mt-2 flex items-end gap-1.5">{[0, 1, 2, 3].map((barIdx) => (<span key={barIdx} className={`h-2.5 flex-1 rounded-sm ${barIdx < filledBars ? "bg-[#d6ad60]" : "bg-white/[0.08]"}`} />))}</div><p className="mt-1.5 text-[9px] text-slate-500">تایم‌فریم پیش‌فرض: 15m / 1h</p></div></div>); })()}
          <section data-bot-section="dashboard-activity" className="rounded-2xl border border-white/[0.08] bg-[#101d2a] p-3 sm:p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-white">وضعیت و کنترل ربات</h3>
                <p className="mt-1 text-[11px] text-slate-400">وضعیت اتصال و مجوزهای ثبت‌شده حساب</p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="inline-flex rounded-lg border border-white/[0.08] bg-[#07131c] p-1" role="group" aria-label="انتخاب حالت حساب">
                  <button type="button" aria-pressed={activeAccountMode === "paper"} onClick={() => void selectAccountMode("paper")} className={`min-h-10 rounded-md px-3.5 text-[11px] font-bold transition-colors ${activeAccountMode === "paper" ? "border border-sky-400/25 bg-sky-400/12 text-sky-200" : "border border-transparent text-slate-400 hover:text-white"}`}>دمو</button>
                  <button type="button" aria-pressed={activeAccountMode === "main"} onClick={() => void selectAccountMode("main")} className={`min-h-10 rounded-md px-3.5 text-[11px] font-bold transition-colors ${activeAccountMode === "main" ? "border border-amber-400/25 bg-amber-400/12 text-amber-200" : "border border-transparent text-slate-400 hover:text-white"}`}>اصلی</button>
                </div>
                <button type="button" onClick={() => setActiveBotView("settings")} className="min-h-9 rounded-lg border border-[#d6ad60]/20 px-3 text-xs font-semibold text-[#e2c17e] transition-colors hover:bg-[#d6ad60]/10">تنظیمات</button>
              </div>
            </div>
            {activeAccountMode === "paper" ? (
              <>
                <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-5">
                  <div className="rounded-lg border border-white/[0.06] bg-[#0b1822] p-2.5"><p className="text-[10px] text-slate-400">حساب دمو</p><p className={`mt-1 text-xs font-bold ${paperSession?.status === "active" ? "text-emerald-300" : "text-amber-200"}`}>{!paperSession ? "ایجاد نشده" : paperSession.status === "active" ? "فعال" : "متوقف"}</p></div>
                  <div className="rounded-lg border border-white/[0.06] bg-[#0b1822] p-2.5"><p className="text-[10px] text-slate-400">روش ورود</p><p className="mt-1 text-xs font-bold text-white">{paperDailyRisk?.paper_auto_entry_enabled ? "خودکار دمو" : "با تأیید شما"}</p></div>
                  <div title="سلامت چرخه مدیریت کندلی و چرخه خروج مبتنی بر دفتر سفارش با هم بررسی می‌شود." className="rounded-lg border border-white/[0.06] bg-[#0b1822] p-2.5"><p className="text-[10px] text-slate-400">مدیریت معاملات باز</p><p className={`mt-1 text-xs font-bold ${getWorkerRuntimePresentation(paperDailyRisk?.paper_position_worker_runtime_status).tone}`}>{getWorkerRuntimePresentation(paperDailyRisk?.paper_position_worker_runtime_status).label}</p></div>
                  <div title="چرخه قیمت و دفتر سفارش نوبیتکس باید مرتب تازه شود." className="rounded-lg border border-white/[0.06] bg-[#0b1822] p-2.5">
                    <p className="text-[10px] text-slate-400">خروج لحظه‌ای</p>
                    <p className={`mt-1 text-xs font-bold ${getWorkerRuntimePresentation(paperDailyRisk?.paper_quote_exit_worker_runtime_status).tone}`}>{getWorkerRuntimePresentation(paperDailyRisk?.paper_quote_exit_worker_runtime_status).label}</p>
                    <p className="mt-1 text-[9px] text-slate-500">{paperDailyRisk?.paper_last_quote_observed_at ? `آخرین قیمت: ${new Date(paperDailyRisk.paper_last_quote_observed_at).toLocaleTimeString("fa-IR-u-nu-latn")}` : "هنوز قیمت معتبر ثبت نشده"}</p>
                  </div>
                  <div title="سلامت واقعی Scheduler و آخرین چرخه ورود خودکار از فایل وضعیت مشترک خوانده می‌شود." className="rounded-lg border border-white/[0.06] bg-[#0b1822] p-2.5"><p className="text-[10px] text-slate-400">ورود خودکار سرور</p><p className={`mt-1 text-xs font-bold ${getWorkerRuntimePresentation(paperDailyRisk?.paper_auto_entry_worker_runtime_status).tone}`}>{getWorkerRuntimePresentation(paperDailyRisk?.paper_auto_entry_worker_runtime_status).label}</p></div>
                </div>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/[0.07] bg-[#0b1822] p-3">
                  <div className="min-w-0"><p className="text-xs font-bold text-white">{paperDailyRisk?.paper_kill_switch_active ? "ورودهای جدید متوقف‌اند" : paperDailyRisk?.paper_auto_entry_enabled ? "ورود خودکار دمو انتخاب شده است" : "ربات در حالت تأیید دستی است"}</p><p className="mt-1 text-[10px] leading-5 text-slate-400">توقف امن فقط ورودهای تازه را مسدود می‌کند؛ مدیریت حد ضرر و خروج موقعیت‌های باز ادامه دارد.</p></div>
                  <Button type="button" variant="destructive" onClick={() => void stopPaperBotSafely()} disabled={!paperSessionActive || paperKillSwitchSaving || paperAutoEntrySaving || (paperDailyRisk?.paper_kill_switch_active === true && paperDailyRisk?.paper_auto_entry_enabled !== true)} className="h-10 shrink-0 px-4 text-xs font-bold">{paperKillSwitchSaving || paperAutoEntrySaving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}توقف ورودهای جدید</Button>
                </div>
              </>
            ) : (
              <>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-400/15 bg-amber-400/[0.04] p-3">
                  <div><p className="text-xs font-bold text-white">حساب اصلی · نیمه‌خودکار</p><p className="mt-1 text-[11px] leading-5 text-slate-400">{mainGateStatus?.execution_authorized === true && mainGateStatus?.live_orders_enabled === true ? "هر سفارش پس از بررسی، با تأیید شما ارسال می‌شود." : mainGateStatus ? "اتصال برقرار است؛ مجوز سفارش قفل است." : "در حال بررسی مجوز اجرای حساب اصلی…"}</p></div>
                  <div className="flex flex-wrap items-center gap-2"><button type="button" onClick={() => { void openMainDryRunPreview(); }} className="border border-[#d6ad60]/40 bg-[#d6ad60]/10 text-[#e2c17e] hover:bg-[#d6ad60]/15 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors">پیش‌نمایش تأیید دستی (Dry-Run)</button>
                    <span className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-[10px] font-bold ${connection?.connected ? "border-emerald-400/20 bg-emerald-500/10 text-emerald-300" : "border-rose-400/20 bg-rose-500/10 text-rose-300"}`}><span className={`h-1.5 w-1.5 rounded-full ${connection?.connected ? "bg-emerald-300" : "bg-rose-300"}`} />{connection?.connected ? "اتصال برقرار" : "اتصال برقرار نیست"}</span></div>
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-2 rounded-xl border border-[#d6ad60]/20 bg-[#0b1822]/70 px-3 py-2 text-[11px]"><span className="inline-flex items-center gap-1 rounded-full border border-[#d6ad60]/25 bg-[#101d2a] px-2.5 py-0.5 text-slate-300"><span className="text-slate-400">مجوز اجرا:</span><span className={mainGateStatus?.execution_authorized === true ? "font-semibold text-emerald-300" : "font-semibold text-[#e2c17e]"}>{mainGateStatus?.execution_authorized === true ? "مجاز" : "قفل"}</span></span><span className="inline-flex items-center gap-1 rounded-full border border-[#d6ad60]/25 bg-[#101d2a] px-2.5 py-0.5 text-slate-300"><span className="text-slate-400">سفارش واقعی:</span><span className={mainGateStatus?.live_orders_enabled === true ? "font-semibold text-emerald-300" : "font-semibold text-[#e2c17e]"}>{mainGateStatus?.live_orders_enabled === true ? "فعال" : "غیرفعال"}</span></span><span className="inline-flex items-center gap-1 rounded-full border border-[#d6ad60]/25 bg-[#101d2a] px-2.5 py-0.5 text-slate-300"><span className="text-slate-400">برداشت:</span><span className={mainGateStatus?.withdrawals_enabled === true ? "font-semibold text-emerald-300" : "font-semibold text-[#e2c17e]"}>{mainGateStatus?.withdrawals_enabled === true ? "مجاز" : "مسدود"}</span></span><span className="inline-flex items-center gap-1 rounded-full border border-[#d6ad60]/25 bg-[#101d2a] px-2.5 py-0.5 text-slate-300"><span className="text-slate-400">حالت:</span><span className="font-semibold text-[#e2c17e]">{mainGateStatus ? (mainGateStatus.mode === "semi_auto" && mainGateStatus.manual_approval_required !== false ? "نیمه‌خودکار + تأیید دستی" : "—") : "نیمه‌خودکار + تأیید دستی"}</span></span><span className="inline-flex items-center gap-1 rounded-full border border-[#d6ad60]/25 bg-[#101d2a] px-2.5 py-0.5 text-slate-300"><span className="text-slate-400">لیست مجاز:</span><span className="font-semibold text-[#e2c17e]">{mainGateStatus ? (mainGateStatus.trade_allowlist_locked === false ? "باز" : "قفل") : "—"}</span></span></div> {paperSession?.status === "active" && <p className="mt-2 rounded-md border border-white/[0.06] bg-[#0b1822] px-2.5 py-1.5 text-[10px] leading-4 text-slate-400">اسکن و ورود دمو متوقف است؛ پایش خروج موقعیت‌های باز دمو ادامه دارد.</p>}
              </>
            )}
          </section>

          <section data-bot-section="dashboard-monitoring" className="rounded-2xl border border-white/[0.08] bg-[#101d2a] p-3 sm:p-4">
            <div className="mb-3 flex items-center gap-2">
              <Activity className="h-4 w-4 text-[#d6ad60]" />
              <div>
                <h3 className="text-sm font-bold text-white">پایش فعالیت ربات</h3>
                <p className="mt-0.5 text-[10px] text-slate-500">آخرین داده‌های ثبت‌شده؛ بدون نمایش مرحله ساختگی برای اسکن</p>
              </div>
            </div>
            {activeAccountMode === "paper" ? (
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <div className="min-w-0 rounded-xl border border-white/[0.06] bg-[#0b1822] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-[11px] font-semibold text-slate-300">مدیریت موقعیت‌های باز</p>
                    <span className={paperDailyRisk?.paper_position_worker_enabled ? "rounded-md bg-emerald-500/10 px-2 py-1 text-[9px] text-emerald-300" : "rounded-md bg-amber-500/10 px-2 py-1 text-[9px] text-amber-200"}>{paperDailyRisk ? paperDailyRisk.paper_position_worker_enabled ? "در تنظیمات فعال" : "در تنظیمات خاموش" : "نامشخص"}</span>
                  </div>
                  <p className="mt-2 font-mono text-lg font-bold tabular-nums text-white" dir="ltr">{paperPositionsLoading ? "—" : paperPositionCounts.open}</p>
                  <p className="mt-0.5 text-[10px] text-slate-500">موقعیت باز برای پایش · این وضعیت به‌تنهایی سلامت لحظه‌ای سرویس را تأیید نمی‌کند.</p>
                </div>
                <div className="min-w-0 rounded-xl border border-white/[0.06] bg-[#0b1822] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-[11px] font-semibold text-slate-300">آخرین نتیجه اسکن فرصت‌ها</p>
                    <span className={paperDailyRisk?.paper_kill_switch_active ? "rounded-md bg-amber-500/10 px-2 py-1 text-[9px] text-amber-200" : "rounded-md bg-white/[0.05] px-2 py-1 text-[9px] text-slate-400"}>{paperDailyRisk?.paper_kill_switch_active ? "ورود جدید متوقف" : paperDailyRisk?.paper_auto_entry_enabled ? "ورود خودکار انتخاب شده" : "ورود با تأیید"}</span>
                  </div>
                  {paperOpportunities ? (
                    <>
                      <p className="mt-2 font-mono text-lg font-bold tabular-nums text-white" dir="ltr">{paperOpportunities.screenable_count} / {paperOpportunities.candidate_count}</p>
                      <p className="mt-0.5 text-[10px] text-slate-500">فرصت قابل بررسی از کل نامزدها · مسدود: {paperOpportunities.blocked_count}</p>
                      <p className="mt-1 text-[9px] text-slate-500">{paperOpportunities.scan_at ? new Date(paperOpportunities.scan_at).toLocaleString("fa-IR-u-nu-latn") : "زمان اسکن ثبت نشده"}</p>
                    </>
                  ) : <p className="mt-2 text-xs text-slate-400">هنوز نتیجه اسکن در این نشست دریافت نشده است.</p>}
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <div className="min-w-0 rounded-xl border border-white/[0.06] bg-[#0b1822] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-[11px] font-semibold text-slate-300">موقعیت‌های باز نوبیتکس</p>
                    <span className="shrink-0 rounded-md bg-white/[0.05] px-2 py-1 text-[9px] text-slate-400">خارج از ربات</span>
                  </div>
                  <p className="mt-2 font-mono text-lg font-bold tabular-nums text-white" dir="ltr">{positionsLoaded && !positionsLoadError ? sortedMainPositions.length : "—"}</p>
                  <p className="mt-0.5 text-[10px] text-slate-500">موقعیت‌های شخصی حساب؛ خارج از عملکرد ربات</p>
                </div>
                <div className="min-w-0 rounded-xl border border-white/[0.06] bg-[#0b1822] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-[11px] font-semibold text-slate-300">آخرین بررسی فرصت‌های اصلی</p>
                    <span className={`shrink-0 rounded-md px-2 py-1 text-[9px] ${mainGateStatus?.execution_authorized === true && mainGateStatus?.live_orders_enabled === true ? "bg-emerald-500/10 text-emerald-300" : "bg-amber-500/10 text-amber-200"}`}>{mainGateStatus?.execution_authorized === true && mainGateStatus?.live_orders_enabled === true ? "تأیید دستی" : "اجرای سفارش قفل"}</span>
                  </div>
                  {mainOpportunities ? (
                    <>
                      <p className="mt-2 font-mono text-lg font-bold tabular-nums text-white" dir="ltr">{mainOpportunities.screenable_count} / {mainOpportunities.candidate_count}</p>
                      <p className="mt-0.5 text-[10px] text-slate-500">فرصت قابل بررسی از کل نامزدها · مسدود: {mainOpportunities.blocked_count}</p>
                      <p className="mt-1 text-[9px] text-slate-500">{mainOpportunities.scan_at ? new Date(mainOpportunities.scan_at).toLocaleString("fa-IR-u-nu-latn") : "زمان بررسی ثبت نشده"}</p>
                    </>
                  ) : <p className="mt-2 text-xs text-slate-400">هنوز نتیجه بررسی در این نشست دریافت نشده است.</p>}
                </div>
              </div>
            )}
          </section>

          <section data-bot-section="dashboard-kpis" className="rounded-2xl border border-white/[0.08] bg-[#101d2a] p-3 sm:p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-white">{activeAccountMode === "paper" ? "سرمایه و عملکرد حساب دمو" : "وضعیت حساب اصلی"}</h3>
                <p className="mt-1 text-[11px] text-slate-400">
                  {activeAccountMode === "paper"
                    ? "تمام اعداد از دفتر شبیه‌سازی تریدمون محاسبه می‌شوند؛ سفارش واقعی ارسال نمی‌شود."
                    : "اطلاعات حساب از نوبیتکس خوانده می‌شود؛ موقعیت‌ها به معاملات ربات منتسب نیستند."}
                </p>
              </div>
              <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] font-semibold ${activeAccountMode === "paper" ? "border-sky-400/20 bg-sky-400/[0.06] text-sky-200" : "border-amber-400/20 bg-amber-400/[0.06] text-amber-200"}`}><span className={`h-1.5 w-1.5 rounded-full ${activeAccountMode === "paper" ? "bg-sky-300" : "bg-amber-300"}`} />
                {activeAccountMode === "paper" ? "Paper Trading · دمو" : mainGateStatus?.execution_authorized === true && mainGateStatus?.live_orders_enabled === true ? "Nobitex · نیمه‌خودکار" : "Nobitex · مشاهده حساب"}
              </span>
            </div>
            <div className="mb-3 grid grid-cols-1 gap-2 sm:grid-cols-3" aria-label="سرمایه و بازده حساب">
              <div className="flex min-h-[96px] min-w-0 flex-col justify-between rounded-xl border border-white/[0.07] bg-[#0b1822] p-3.5 shadow-[inset_0_1px_0_rgba(255,255,255,0.03)] transition-colors hover:border-white/[0.12]">
                <p className="text-[10px] text-slate-400">{activeAccountMode === "paper" ? "سرمایه اولیه دمو" : "مبنای عملکرد ربات"}</p>
                <p className="mt-1 max-w-full overflow-x-auto whitespace-nowrap font-mono text-base font-extrabold tracking-tight sm:text-lg tabular-nums text-white" dir="ltr">{activeAccountMode === "paper" && paperSession ? displayUsdtAmount(paperSession.initial_equity) + " USDT" : "—"}</p>
                <p className="mt-1 text-[9px] leading-4 text-slate-500">{activeAccountMode === "paper" ? "سرمایه شروع نشست" : "پس از شروع معاملات واقعی ثبت می‌شود"}</p>
              </div>
              <div className="flex min-h-[96px] min-w-0 flex-col justify-between rounded-xl border border-white/[0.07] bg-[#0b1822] p-3.5 shadow-[inset_0_1px_0_rgba(255,255,255,0.03)] transition-colors hover:border-white/[0.12]">
                <p className="text-[10px] text-slate-400">{activeAccountMode === "paper" ? (dashboardHasLivePositionMarks ? "ارزش برآوردی حساب" : "ارزش ثبت‌شده حساب") : "موجودی فعال کیف‌پول تعهدی"}</p>
                <p className="mt-1 max-w-full overflow-x-auto whitespace-nowrap font-mono text-base font-extrabold tracking-tight sm:text-lg tabular-nums text-white" dir="ltr">{activeAccountMode === "paper" && paperSession ? displayUsdtAmount(dashboardEquityEstimate ?? Number(paperSession.current_equity)) + " USDT" : activeAccountMode === "main" && walletTotalsUsdt?.margin_active_usdt != null ? displayUsdtAmount(walletTotalsUsdt.margin_active_usdt) + " USDT" : "—"}</p>
                <p className="mt-1 text-[9px] leading-4 text-slate-500">{activeAccountMode === "paper" ? "شامل اثر موقعیت‌های باز، در صورت وجود قیمت معتبر" : "موجودی حساب است؛ سود ربات محسوب نمی‌شود"}</p>
              </div>
              <div className="flex min-h-[96px] min-w-0 flex-col justify-between rounded-xl border border-white/[0.07] bg-[#0b1822] p-3.5 shadow-[inset_0_1px_0_rgba(255,255,255,0.03)] transition-colors hover:border-white/[0.12]">
                <p className="text-[10px] text-slate-400">{activeAccountMode === "paper" ? (dashboardHasLivePositionMarks ? "سود/زیان برآوردی کل حساب" : "سود/زیان ثبت‌شده حساب") : "سود/زیان ربات"}</p>
                <p className={activeAccountMode === "paper" && dashboardTotalPnl !== null ? pnlToneClass(String(dashboardTotalPnl)) + " mt-1 max-w-full overflow-x-auto whitespace-nowrap font-mono text-base font-extrabold tracking-tight sm:text-lg tabular-nums" : "mt-1 max-w-full overflow-x-auto whitespace-nowrap font-mono text-base font-extrabold tracking-tight sm:text-lg tabular-nums text-slate-400"} dir="ltr">{activeAccountMode === "paper" && dashboardTotalPnl !== null ? displayUsdtPnl(dashboardTotalPnl) + " USDT" : "—"}</p>
                <p className={activeAccountMode === "paper" && dashboardTotalPnlPercent !== null ? pnlToneClass(String(dashboardTotalPnlPercent)) + " mt-1 font-mono text-[10px] font-semibold tabular-nums" : "mt-1 font-mono text-[10px] font-semibold tabular-nums text-slate-500"} dir="ltr">{activeAccountMode === "paper" && dashboardTotalPnlPercent !== null ? displayPnl(String(dashboardTotalPnlPercent), 2) + "٪ بازده کل" : "تا شروع معاملات واقعی قابل محاسبه نیست"}</p>
              </div>
            </div>
            <div className="grid grid-cols-1 min-[420px]:grid-cols-2 gap-2 md:grid-cols-4" aria-label="شاخص‌های اصلی حساب">
              {dashboardMetrics.map((item) => (
                <div key={item.label} className="flex min-h-[104px] min-w-0 flex-col justify-between rounded-xl border border-white/[0.06] bg-[#0b1822] px-3 py-3 transition-colors hover:border-white/[0.12] shadow-[inset_0_1px_0_rgba(255,255,255,0.025)]">
                  <p className="text-[10px] leading-4 text-slate-400">{item.label}</p>
                  <p className={`mt-2 max-w-full overflow-x-auto whitespace-nowrap font-mono text-base font-bold tabular-nums sm:text-lg ${item.tone}`} dir="ltr">
                    {item.value}{item.unit ? <span className="mr-1 text-[9px] font-medium text-[#e2c17e]">{item.unit}</span> : null}
                  </p>
                  <p className="mt-2 text-[10px] leading-4 text-slate-500">{item.note}</p>
                </div>
              ))}
            </div>
            {activeAccountMode === "main" ? (
              <p className="mt-2 rounded-lg border border-amber-400/15 bg-amber-400/[0.04] px-3 py-2 text-[10px] leading-5 text-amber-100/80">
                موقعیت‌های خارجی از عملکرد ربات جدا هستند؛ گزارش ربات فقط سفارش‌های ثبت و تطبیق‌شده تریدمون را شامل می‌شود.
              </p>
            ) : paperReport?.renewal_fee_scope_complete === false ? (
              <p className="mt-2 text-[10px] leading-4 text-slate-500">هزینه تمدید در سود/زیان خالص بالا لحاظ نشده است؛ اطلاعات تسویه آن کامل نیست.</p>
            ) : null}
          </section>

          {activeAccountMode === "paper" ? null : (
                    <section data-bot-section="wallet-details" className="rounded-2xl border border-white/[0.08] bg-[#101d2a] p-3 sm:p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div><h3 className="text-sm font-bold text-white">کیف‌پول نوبیتکس</h3><p className="mt-1 text-[10px] text-slate-400">موجودی اسپات، تعهدی و مجموع کل به تومان و USDT · به‌روزرسانی دستی{walletSnapshotAt ? ` · آخرین دریافت: ${new Date(walletSnapshotAt).toLocaleTimeString("fa-IR-u-nu-latn")}` : ""}</p></div>
              <button type="button" onClick={() => { void loadWallets(); if (activeAccountMode === "main") void loadPositions(); }} disabled={walletLoading || !connection?.connected} className="rounded-lg border border-[#d6ad60]/20 bg-[#d6ad60]/[0.08] px-3 py-2 text-xs font-semibold text-[#e2c17e] disabled:opacity-40">{walletLoading ? "در حال دریافت…" : "به‌روزرسانی"}</button>
            </div>
            {connection?.connected && walletTotals ? <div className="mt-3 grid grid-cols-3 gap-2">
              {([
                {key:"spot",label:"کیف‌پول اسپات",toman:walletTotals.spot,usdt:walletTotalsUsdt?.spot_usdt,activeToman:walletTotals.spot_active,activeUsdt:walletTotalsUsdt?.spot_active_usdt,blockedToman:walletTotals.spot_blocked,blockedUsdt:walletTotalsUsdt?.spot_blocked_usdt,complete:walletTotals.spot_usdt_valuation_complete},
                {key:"margin",label:"کیف‌پول تعهدی",toman:walletTotals.margin,usdt:walletTotalsUsdt?.margin_usdt,activeToman:walletTotals.margin_active,activeUsdt:walletTotalsUsdt?.margin_active_usdt,blockedToman:walletTotals.margin_blocked,blockedUsdt:walletTotalsUsdt?.margin_blocked_usdt,complete:walletTotals.margin_usdt_valuation_complete},
                {key:"total",label:"جمع کل دو کیف‌پول",toman:walletTotals.total,usdt:walletTotalsUsdt?.total_usdt,activeToman:walletTotals.total_active,activeUsdt:walletTotalsUsdt?.total_active_usdt,blockedToman:walletTotals.total_blocked,blockedUsdt:walletTotalsUsdt?.total_blocked_usdt,complete:walletTotals.valuation_complete},
              ]).map((wallet) => <div key={wallet.key} className="min-w-0 rounded-xl border border-[#d6ad60]/15 bg-[#0b1620] p-2 sm:p-3">
                <div className="flex min-w-0 flex-col items-start gap-1 sm:flex-row sm:items-center sm:justify-between"><h4 className="min-w-0 break-words text-[10px] font-bold text-white sm:text-xs">{wallet.label}</h4>{wallet.complete === "true" ? <span className="whitespace-nowrap text-[8px] text-emerald-300 sm:text-[9px]">به‌روز</span> : wallet.complete === "false" ? <span className="whitespace-nowrap text-[8px] text-amber-200 sm:text-[9px]">ارزش‌گذاری ناقص</span> : <span className="whitespace-nowrap text-[8px] text-slate-400 sm:text-[9px]">وضعیت نامشخص</span>}</div>
                <div className="mt-2 space-y-2">
                  {([{label:"موجودی فعال",toman:wallet.activeToman,usdt:wallet.activeUsdt},{label:"موجودی مسدود",toman:wallet.blockedToman,usdt:wallet.blockedUsdt},{label:"مجموع",toman:wallet.toman,usdt:wallet.usdt}]).map((row) => <div key={row.label} className="flex min-w-0 flex-col items-start gap-0.5 border-b border-white/[0.05] pb-1.5 last:border-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between">
                    <span className="text-[10px] text-slate-400">{row.label}</span>
                    <div className="text-left"><p className="font-mono tabular-nums text-white text-[10px] font-bold sm:text-xs" dir="ltr">{row.usdt == null ? "—" : displayUsdtAmount(row.usdt)} <span className="text-[9px] text-[#e2c17e]">USDT</span></p><p className="font-mono tabular-nums text-[9px] text-slate-400 sm:text-[10px]" dir="ltr">{row.toman == null ? "—" : displayAmount(String(row.toman),0)} <span>تومان</span></p></div>
                  </div>)}
                </div>
              </div>)}
            </div> : <p className="mt-3 rounded-lg border border-dashed border-white/10 p-3 text-xs text-slate-400">{connection?.connected ? "در انتظار دریافت اطلاعات کیف‌پول…" : "برای مشاهده موجودی، اتصال نوبیتکس را برقرار کنید."}</p>}
            {connection?.connected && walletTotalsUsdt?.usdt_valuation_complete === "false" ? <p className="mt-2 rounded-lg border border-amber-400/15 bg-amber-400/[0.05] p-2 text-[10px] leading-5 text-amber-200">قیمت لحظه‌ای بعضی دارایی‌ها دریافت نشد؛ ارزش کل فقط جمع دارایی‌های قیمت‌گذاری‌شده است.</p> : null}
          </section>
          )}

          {activeAccountMode === "paper" ? (
            <section data-bot-section="dashboard-positions" className="rounded-2xl border border-white/[0.08] bg-[#101d2a] p-3 sm:p-4">
              <div className="flex flex-wrap items-center justify-between gap-2"><div><h3 className="text-sm font-bold text-white">موقعیت‌های باز دمو</h3><p className="mt-1 text-[10px] text-slate-400">نمایش موقعیت‌های دفتر شبیه‌سازی</p></div><button type="button" onClick={() => setActiveBotView("trading")} className="rounded-lg border border-white/10 px-3 py-2 text-[10px] font-semibold text-slate-300">جزئیات معاملات</button></div>
              {paperPositionsLoading ? <p className="mt-3 rounded-lg bg-[#0b1822] p-3 text-xs text-slate-400">در حال دریافت موقعیت‌ها…</p> : dashboardOpenPaperPositions.length ? (
                <div className="mt-3 grid grid-cols-1 gap-1.5 sm:grid-cols-2 xl:grid-cols-3">
                  {dashboardOpenPaperPositions.slice(0, 5).map((item) => {
                    const pnl = item.live_net_equity_pnl_estimate ?? item.net_equity_pnl;
                    const margin = item.initial_margin_usdt ?? item.margin_usdt;
                    return <div key={item.id} className="min-w-0 rounded-lg border border-white/[0.07] bg-gradient-to-br from-[#132536] to-[#0b1823] p-3 shadow-[inset_0_1px_0_rgba(255,255,255,.035)]">
                      <div className="flex items-center justify-between gap-2"><span className="truncate font-mono text-xs font-bold text-white" dir="ltr">{item.symbol}</span><span className={`shrink-0 rounded px-1.5 py-0.5 text-[9px] font-bold ${item.side === "long" ? "bg-emerald-500/10 text-emerald-300" : "bg-rose-500/10 text-rose-300"}`}><span className={item.side === "long" ? "font-bold text-emerald-300" : "font-bold text-rose-300"}>{item.side === "long" ? "خرید" : "فروش"}</span></span></div>
                      <div className="mt-1.5 flex items-start justify-between gap-2"><div className="min-w-0"><p className="text-[9px] text-slate-500">{formatBotTimeframe(item.timeframe)} · {item.leverage ?? "—"}x</p><p className="mt-1 text-[10px] leading-5 text-slate-300">وجه تضمین <span className="font-mono" dir="ltr">{margin ? displayUsdtAmount(margin) : "—"} USDT</span></p></div><div className="shrink-0 text-left"><p className={`font-mono text-xs font-bold ${pnlToneClass(pnl)}`} dir="ltr">{displayUsdtPnl(pnl)} USDT</p><p className={`mt-0.5 font-mono text-[9px] ${pnlToneClass(pnl)}`} dir="ltr">{displayPnlPercent(pnl, margin)}</p></div></div>
                    </div>;
                  })}
                </div>
              ) : <p className="mt-3 rounded-lg border border-dashed border-white/10 p-3 text-xs text-slate-400">{paperSession ? "در حال حاضر موقعیت بازی وجود ندارد." : "پس از ایجاد حساب دمو، موقعیت‌ها اینجا نمایش داده می‌شوند."}</p>}
            </section>
          ) : (
            <>
              <section data-bot-section="dashboard-positions" className="rounded-2xl border border-white/[0.08] bg-[#101d2a] p-3 sm:p-4">
                <div className="flex flex-wrap items-center justify-between gap-2"><div><h3 className="text-sm font-bold text-white">موقعیت‌های باز حساب نوبیتکس</h3><p className="mt-1 text-[10px] text-slate-400">موقعیت‌های خارجی حساب؛ در آمار عملکرد ربات محاسبه نمی‌شوند.</p></div><button type="button" onClick={() => setActiveBotView("main")} className="rounded-lg border border-white/10 px-3 py-2 text-[10px] font-semibold text-slate-300">جزئیات حساب</button></div>
                {positionsLoadError ? <p className="mt-3 rounded-lg border border-rose-400/15 bg-rose-400/[0.04] p-3 text-xs text-rose-200">دریافت موقعیت‌ها ناموفق بود؛ دوباره تلاش کنید.</p> : !positionsLoaded ? <p className="mt-3 rounded-lg bg-[#0b1822] p-3 text-xs text-slate-400">در حال دریافت موقعیت‌ها…</p> : sortedMainPositions.length ? (
                  <div className="mt-3 grid grid-cols-1 gap-1.5 sm:grid-cols-2 xl:grid-cols-3">
                    {sortedMainPositions.slice(0, 6).map((item) => {
                      const pnl = externalPositionPnlAmount(item);
                      const pnlPct = externalPositionPnlPercent(item);
                      const isShort = item.side === "short" || item.side === "sell";
                      return <div key={item.id} className="min-w-0 rounded-lg border border-white/[0.07] bg-gradient-to-br from-[#132536] to-[#0b1823] p-3 shadow-[inset_0_1px_0_rgba(255,255,255,.035)]">
                        <div className="flex items-center justify-between gap-2"><span className="truncate font-mono text-xs font-bold text-white" dir="ltr">{item.srcCurrency}/{item.dstCurrency}</span><span className={`shrink-0 rounded px-1.5 py-0.5 text-[9px] font-bold ${isShort ? "bg-rose-500/10 text-rose-300" : "bg-emerald-500/10 text-emerald-300"}`}>{isShort ? "فروش" : "خرید"}</span></div>
                        <div className="mt-1.5 flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <p className="text-[9px] text-slate-500">اهرم {item.leverage ?? "—"}x · ورود <span className="font-mono" dir="ltr">{item.entryPrice ?? "—"}</span></p>
                            <p className="mt-1 text-[10px] leading-5 text-slate-300">وثیقه <span className="font-mono" dir="ltr">{item.collateral ?? "—"}</span> · لیکویید <span className="font-mono" dir="ltr">{item.liquidationPrice ?? "—"}</span></p>
                          </div>
                          <div className="shrink-0 text-left">
                            <p className={`font-mono text-xs font-bold ${pnl === null ? "text-slate-400" : pnlToneClass(String(pnl))}`} dir="ltr">{pnl === null ? "—" : `${pnl > 0 ? "+" : ""}${formatExternalPnlAmount(pnl, item.dstCurrency)} ${String(item.dstCurrency || "").toUpperCase()}`}</p>
                            {pnlPct === null ? null : <p className={`mt-0.5 font-mono text-[9px] ${pnl === null ? "text-slate-400" : pnlToneClass(String(pnl))}`} dir="ltr">({pnlPct > 0 ? "+" : ""}{pnlPct.toFixed(2)}%)</p>}
                          </div>
                        </div>
                      </div>;
                    })}
                  </div>
                ) : <p className="mt-3 rounded-lg border border-dashed border-white/10 p-3 text-xs text-slate-400">موقعیت تعهدی بازی در حساب دریافت نشد.</p>}
              </section>
            </>
          )}

          {activeAccountMode === "main" ? (
            <section data-bot-section="dashboard-performance" className="rounded-2xl border border-white/[0.08] bg-[#101d2a] p-3 sm:p-4">
              <h3 className="text-sm font-bold text-white">عملکرد معاملات منتسب به ربات</h3>
              <p className="mt-2 rounded-lg border border-dashed border-white/10 p-3 text-xs leading-5 text-slate-400">گزارش عملکرد اصلی پس از فعال‌سازی اجرای واقعی نمایش داده می‌شود (جزئیات در تب راهنما).</p>
            </section>
          ) : null}
        </div>
      )}

      <style>{`
        @media (max-width: 640px) {
          .main-positions-table table { min-width: 0 !important; table-layout: fixed; width: 100%; }
          .main-positions-table th, .main-positions-table td { padding: .35rem .3rem !important; font-size: 9px !important; white-space: normal !important; overflow-wrap: anywhere; }
          .main-positions-table th:nth-child(1), .main-positions-table td:nth-child(1),
          .main-positions-table th:nth-child(2), .main-positions-table td:nth-child(2),
          .main-positions-table th:nth-child(7), .main-positions-table td:nth-child(7),
          .main-positions-table th:nth-child(11), .main-positions-table td:nth-child(11),
          .main-positions-table th:nth-child(12), .main-positions-table td:nth-child(12),
          .main-positions-table th:nth-child(13), .main-positions-table td:nth-child(13),
          .main-positions-table th:nth-child(14), .main-positions-table td:nth-child(14) { display:none; }
          .closed-paper-table table { min-width: 0 !important; table-layout: fixed; width: 100%; }
          .closed-paper-table th, .closed-paper-table td { padding: .35rem .3rem !important; font-size: 9px !important; white-space: normal !important; overflow-wrap: anywhere; }
          .closed-paper-table th:nth-child(1), .closed-paper-table td:nth-child(1),
          .closed-paper-table th:nth-child(3), .closed-paper-table td:nth-child(3),
          .closed-paper-table th:nth-child(4), .closed-paper-table td:nth-child(4),
          .closed-paper-table th:nth-child(8), .closed-paper-table td:nth-child(8),
          .closed-paper-table th:nth-child(9), .closed-paper-table td:nth-child(9),
          .closed-paper-table th:nth-child(12), .closed-paper-table td:nth-child(12),
          .closed-paper-table th:nth-child(13), .closed-paper-table td:nth-child(13),
          .closed-paper-table th:nth-child(14), .closed-paper-table td:nth-child(14),
          .closed-paper-table th:nth-child(15), .closed-paper-table td:nth-child(15),
          .closed-paper-table th:nth-child(18), .closed-paper-table td:nth-child(18) { display:none; }
        }
        [data-trading-bot="true"] [data-bot-section]:not([data-bot-section="paper-engine-heading"]) {
          border-color: rgba(214,173,96,0.13);
          box-shadow: inset 0 1px 0 rgba(255,255,255,0.025), 0 6px 18px rgba(0,0,0,0.12);
        }
        [data-trading-bot="true"] [class~="bg-[#182a3b]"],
        [data-trading-bot="true"] [class~="bg-[#142232]"] { background-color: #08151f !important; }
        [data-trading-bot="true"] [class~="bg-[#101d2a]"],
        [data-trading-bot="true"] [class~="bg-[#09131d]"] { background-color: #0b1822 !important; }
        [data-trading-bot="true"] [class~="border-white/[0.08]"],
        [data-trading-bot="true"] [class~="border-white/[0.07]"] { border-color: rgba(214,173,96,0.12) !important; }
        [data-trading-bot="true"] button:focus-visible,
        [data-trading-bot="true"] input:focus-visible,
        [data-trading-bot="true"] select:focus-visible { outline: 2px solid rgba(214,173,96,.7); outline-offset: 2px; }
        [data-trading-bot="true"] input:not([type="checkbox"]),
        [data-trading-bot="true"] select {
          box-shadow: inset 2px 2px 5px rgba(0,0,0,0.22), inset -1px -1px 2px rgba(255,255,255,0.025);
        }

        [data-trading-bot="true"][data-bot-view="dashboard"] [data-bot-section] { display: none !important; }
        [data-trading-bot="true"][data-bot-view="dashboard"] [data-bot-section="dashboard-overview"],
        [data-trading-bot="true"][data-bot-view="dashboard"] [data-bot-section="dashboard-overview"] [data-bot-section] { display: block !important; }
        [data-trading-bot="true"][data-bot-view="dashboard"] [data-bot-section="dashboard-overview"] { display: flex !important; flex-direction: column; gap: .75rem; }

        [data-trading-bot="true"][data-bot-view="main"] [data-bot-section] { display: none !important; }
        [data-trading-bot="true"][data-bot-view="guide"] [data-bot-section] { display: none !important; }
        [data-trading-bot="true"] [data-bot-section="setup-guide"] { display: none !important; }
        [data-trading-bot="true"] label { min-width: 0; line-height: 1.55; }
        [data-trading-bot="true"] input:not([type="checkbox"]), [data-trading-bot="true"] select { min-width: 0; max-width: 100%; }
        [data-trading-bot="true"] [dir="ltr"] { font-variant-numeric: tabular-nums; }
        [data-trading-bot="true"] table thead th { white-space: normal !important; overflow-wrap: break-word; word-break: normal; hyphens: none; line-height: 1.4; vertical-align: middle; max-width: 10rem; min-width: 4.5rem; }
        [data-trading-bot="true"] table thead th button { white-space: normal; text-align: center; justify-content: center; line-height: 1.35; }
        [data-trading-bot="true"] [class~="text-[9px]"],
        [data-trading-bot="true"] [class~="text-[10px]"] { font-size: .6875rem !important; line-height: 1rem !important; }
        @media (max-width: 640px) { [data-trading-bot="true"] [data-bot-section] { border-radius: 14px; } [data-trading-bot="true"] [data-bot-section="settings-save"] { top: 7.5rem; padding: .65rem; gap: .5rem; } [data-trading-bot="true"] [data-bot-section="settings-save"] > div { flex: 1 1 100%; } [data-trading-bot="true"] [data-bot-section="settings-save"] button { min-height: 2.5rem; flex: 1 1 auto; } }


        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="dashboard-overview"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="dashboard-overview"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="dashboard-overview"],
        [data-trading-bot="true"][data-bot-view="main"] [data-bot-section="dashboard-overview"],
        [data-trading-bot="true"][data-bot-view="guide"] [data-bot-section="dashboard-overview"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="paper-engine-heading"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="paper-positions"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="cost-ledger"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="events"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="opportunities"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="report"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="setup-guide"],
        [data-trading-bot="true"][data-bot-view="settings"] [data-bot-section="session-setup"] { display: none !important; }

        [data-trading-bot="true"][data-bot-view="dashboard"] [data-bot-section="settings-save"],
[data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="settings-save"],
[data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="settings-save"],
[data-trading-bot="true"][data-bot-view="main"] [data-bot-section="settings-save"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="advanced-settings"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="account"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="mode-selector"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="preferences"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="risk"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="costs"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="cost-ledger"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="events"],
        [data-trading-bot="true"][data-bot-view="trading"] [data-bot-section="report"] { display: none !important; }

        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="advanced-settings"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="account"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="paper-engine-heading"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="paper-session-summary"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="paper-session-controls"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="preferences"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="risk"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="costs"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="cost-ledger"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="events"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="paper-positions"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="opportunities"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="setup-guide"],
        [data-trading-bot="true"][data-bot-view="reports"] [data-bot-section="session-setup"] { display: none !important; }

        [data-trading-bot="true"]:not([data-bot-view="settings"]) [data-bot-section="setup-cards"] { display: none !important; }
        /* Active account configuration is selected by account mode, not shown together. */
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="main"] [data-bot-section="paper-engine"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="main"] [data-bot-section="risk"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="main"] [data-bot-section="costs"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="main"] [data-bot-section="settings-save"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="main"] [data-bot-section="advanced-settings"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="main"] [data-bot-section="paper-session-summary"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="main"] [data-bot-section="paper-session-controls"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="main"] [data-bot-section="preferences"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="main"] [data-bot-section="session-setup"] { display: none !important; }
        [data-trading-bot="true"][data-bot-view="reports"][data-bot-reports-tab="general"] [data-bot-section] { display: none !important; }
        [data-trading-bot="true"][data-bot-view="reports"][data-bot-reports-tab="demo"] [data-bot-section]:not([data-bot-section="paper-engine"]):not([data-bot-section="report"]):not([data-bot-section="cost-ledger"]):not([data-bot-section="events"]):not([data-bot-section="paper-positions"]) { display: none !important; }
         [data-trading-bot="true"][data-bot-view="reports"][data-bot-reports-tab="demo"] [data-bot-section="paper-engine"],
         [data-trading-bot="true"][data-bot-view="reports"][data-bot-reports-tab="demo"] [data-bot-section="paper-positions"],
         [data-trading-bot="true"][data-bot-view="reports"][data-bot-reports-tab="demo"] [data-bot-section="report"],
         [data-trading-bot="true"][data-bot-view="reports"][data-bot-reports-tab="demo"] [data-bot-section="cost-ledger"],
         [data-trading-bot="true"][data-bot-view="reports"][data-bot-reports-tab="demo"] [data-bot-section="events"] { display: block !important; }
        [data-trading-bot="true"][data-bot-view="reports"][data-bot-reports-tab="main"] [data-bot-section] { display: none !important; }
        /* Account-specific settings are selected by the active mode, never by a separate settings tab. */
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="paper"] [data-bot-section="paper-engine"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="paper"] [data-bot-section="paper-engine-heading"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="paper"] [data-bot-section="risk"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="paper"] [data-bot-section="costs"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="paper"] [data-bot-section="preferences"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="paper"] [data-bot-section="settings-save"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="paper"] [data-bot-section="advanced-settings"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="paper"] [data-bot-section="session-setup"],
        [data-trading-bot="true"][data-bot-view="settings"][data-bot-account-mode="paper"] [data-bot-section="paper-session-controls"] { display: block !important; }
        /* Demo and main settings share the same outer card geometry and surface tokens. */
        [data-bot-section="main-settings"], [data-bot-section="paper-engine"], [data-bot-section="advanced-settings"], [data-bot-section="preferences"] { border-radius:1rem!important; border-color:rgba(255,255,255,.08)!important; background-color:#101d2a!important; min-width:0; }
        [data-bot-section="main-settings"] .rounded-xl.border, [data-bot-section="paper-engine"] .rounded-xl.border, [data-bot-section="advanced-settings"] .rounded-xl.border, [data-bot-section="preferences"] .rounded-xl.border, [data-bot-section="costs"].rounded-xl.border { min-width:0; border-radius:.75rem; }
        [data-bot-section="main-settings"] > .grid > .rounded-xl.border,
        [data-bot-section="advanced-settings"] [data-bot-section="risk"] .grid > .space-y-3 > .rounded-xl.border,
        [data-bot-section="costs"].rounded-xl.border { min-height:100%; padding:.75rem!important; border-radius:.75rem!important; }
      `}</style>

      {activeBotView === "guide" && (
        <nav aria-label="زیر‌بخش‌های راهنمای ربات" className="grid grid-cols-2 gap-2 rounded-xl border border-white/[0.08] bg-[#101d2a] p-2">
          {([{id:"general",label:"راهنمای کلی"},{id:activeAccountMode === "paper" ? "demo" : "main",label:activeAccountMode === "paper" ? "راهنمای دمو" : "راهنمای حساب اصلی"}] as const).map((item) => {
            const selected = guideSubtab === item.id;
            return <button key={item.id} type="button" aria-pressed={selected} onClick={() => setGuideSubtab(item.id)} className={`min-h-10 rounded-lg border px-3 py-2 text-xs font-bold transition-colors ${selected ? "border-[#d6ad60]/40 bg-[#d6ad60] text-[#111720]" : "border-white/[0.08] bg-[#182a3b] text-slate-300 hover:bg-[#20364a]"}`}>{item.label}</button>;
          })}
        </nav>
      )}
      {activeBotView === "reports" && (
        <div className="rounded-xl border border-white/[0.08] bg-[#101d2a] px-3 py-2 text-xs font-bold text-slate-200">
          {activeAccountMode === "paper" ? "گزارش عملکرد حساب دمو" : "گزارش عملکرد حساب اصلی"}
        </div>
      )}
      {activeBotView === "reports" && reportsSubtab === "main" && (
        <section className="rounded-2xl border border-white/[0.08] bg-[#101d2a] p-3 sm:p-4" aria-labelledby="bot-main-report-title">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div><h3 id="bot-main-report-title" className="text-sm font-bold text-white">گزارش معاملات اصلی</h3><p className="mt-1 text-[11px] text-slate-400">گزارش فقط از معاملات واقعی تأییدشده نوبیتکس ساخته می‌شود.</p></div>
            <span className={`rounded-full border px-3 py-1.5 text-[11px] font-bold ${mainGateStatus?.execution_authorized === true && mainGateStatus?.live_orders_enabled === true ? "border-sky-400/20 bg-sky-400/[0.06] text-sky-200" : "border-amber-400/20 bg-amber-400/[0.06] text-amber-200"}`}>{mainGateStatus?.execution_authorized === true && mainGateStatus?.live_orders_enabled === true ? "در انتظار اولین معامله ربات" : "مجوز سفارش قفل است"}</span>
          </div>
          <div className="mt-3 inline-flex rounded-xl border border-white/[0.08] bg-[#0b1822] p-1">
            <button type="button" onClick={() => setMainReportsScope("bot")} className={`rounded-lg px-3 py-1.5 text-[11px] font-semibold transition-colors ${mainReportsScope === "bot" ? "bg-[#d6ad60]/20 text-[#e2c17e]" : "text-slate-400 hover:text-white"}`}>معاملات رباتی</button>
            <button type="button" onClick={() => setMainReportsScope("nobitex")} className={`rounded-lg px-3 py-1.5 text-[11px] font-semibold transition-colors ${mainReportsScope === "nobitex" ? "bg-[#d6ad60]/20 text-[#e2c17e]" : "text-slate-400 hover:text-white"}`}>همه معاملات نوبیتکس</button>
          </div>
          {mainReportsScope === "bot" ? (
          <>
          <div className="mt-3 grid grid-cols-1 min-[420px]:grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-4" aria-label="شاخص‌های عملکرد حساب اصلی">
            {["معاملات بسته‌شده", "نرخ برد", "سود/زیان خالص", "میانگین سود هر معامله", "ضریب سودآوری", "حداکثر افت سرمایه"].map((label) => (
              <div key={label} className="flex min-h-[96px] min-w-0 flex-col justify-between rounded-xl border border-white/[0.07] bg-[#0b1822] p-3">
                <p className="text-[10px] leading-4 text-slate-400">{label}</p>
                <p className="mt-2 font-mono text-sm font-bold text-slate-500" dir="ltr">—</p>
                <p className="mt-1 text-[9px] leading-4 text-slate-500">پس از ثبت معاملات واقعی</p>
              </div>
            ))}
          </div>
          <div className="mt-3">
            <p className="mb-2 text-[10px] font-semibold text-slate-400">هزینه‌های اجرای واقعی</p>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {["کارمزد واقعی", "اختلاف قیمت اجرا", "هزینه تمدید"].map((label) => (
                <div key={label} className="min-w-0 rounded-xl border border-white/[0.06] bg-[#0b1822] p-3">
                  <p className="text-[10px] text-slate-400">{label}</p>
                  <p className="mt-2 font-mono text-sm font-bold text-slate-500" dir="ltr">—</p>
                </div>
              ))}
            </div>
          </div>
          <div className="mt-3 rounded-xl border border-dashed border-white/[0.09] bg-[#0b1822] p-4 text-center">
            <p className="text-xs font-semibold text-slate-200">هنوز معامله واقعی در ربات ثبت نشده است.</p>
            <p className="mt-1 text-[11px] leading-5 text-slate-500">تا ثبت و تطبیق معاملات واقعی، سود، زیان و عملکرد حساب با عدد ساختگی نمایش داده نمی‌شود.</p>
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px] text-slate-500"><span>بازه‌های گزارش: 3، 7 و 30 روز · از ابتدا</span><span>تعداد سیگنال: 10 تا 100 مورد آخر</span></div>
        </>
          ) : (
            <div className="mt-3 rounded-2xl border border-white/[0.08] bg-[#101d2a] p-3 sm:p-4">
              <div className="mb-3 flex flex-wrap items-center gap-1.5" role="group" aria-label="فیلتر تاریخ معاملات">{([{ id: "all", label: "همه" }, { id: "today", label: "امروز" }, { id: "week", label: "7 روز اخیر" }, { id: "month", label: "30 روز اخیر" }] as const).map((pill) => (<button key={pill.id} type="button" onClick={() => { setTradeFilterNowMs(Date.now()); setTradeHistoryFilter(pill.id); setSelectedTradeIds([]); }} className={`rounded-full border px-3 py-1 text-[11px] font-semibold transition-colors ${tradeHistoryFilter === pill.id ? "border-[#d6ad60] bg-[#d6ad60] text-[#111720]" : "border-white/[0.08] bg-[#0b1822] text-slate-300 hover:border-[#d6ad60]/40 hover:text-white"}`}>{pill.label}</button>))}</div>{filteredMainTradeHistory.length === 0 ? (
                <p className="text-xs text-slate-400">معامله تکمیل‌شده‌ای در نوبیتکس یافت نشد.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-right text-xs">
                    <thead className="border-b border-white/[0.08] text-[10px] text-slate-400">
                      <tr>
                        <th className="py-2 pl-2 w-8"><input type="checkbox" aria-label="انتخاب همه معاملات" checked={allFilteredTradesSelected} onChange={(e) => setSelectedTradeIds(e.target.checked ? filteredMainTradeHistory.map((t, i) => String(t.position_id ?? i)) : [])} className="h-3.5 w-3.5 rounded border-white/20 bg-[#0b1822] accent-[#d6ad60]" /></th><th className="py-2 pl-2 font-medium">نماد</th>
                        <th className="py-2 px-2 font-medium">جهت</th>
                        <th className="py-2 px-2 font-medium">اهرم</th>
                        <th className="py-2 px-2 font-medium">ورود</th>
                        <th className="py-2 px-2 font-medium">خروج</th>
                        <th className="py-2 px-2 font-medium">حجم</th>
                        <th className="py-2 px-2 font-medium">سود/زیان</th>
                        <th className="py-2 px-2 font-medium whitespace-nowrap">تاریخ بازشدن</th><th className="py-2 px-2 font-medium whitespace-nowrap">مدت</th><th className="py-2 px-2 font-medium whitespace-nowrap">تاریخ بسته‌شدن</th><th className="py-2 pr-2 font-medium">وضعیت</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/[0.05]">
                      {filteredMainTradeHistory.map((trade, idx) => {
                        const side = formatNobitexOrderSide(trade.side);
                        const status = formatNobitexPositionStatus(trade.status);
                        const rawPnl = trade.realized_pnl;
                        const hasPnl = rawPnl !== null && rawPnl !== undefined && String(rawPnl).trim() !== "";
                        const numPnl = hasPnl ? Number(rawPnl) : NaN;
                        const pnlCls = !hasPnl
                          ? "text-slate-400"
                          : Number.isFinite(numPnl) && numPnl > 0
                            ? "text-emerald-300"
                            : Number.isFinite(numPnl) && numPnl < 0
                              ? "text-rose-300"
                              : "text-slate-200";
                        return (
                          <tr key={String(trade.position_id ?? idx)} className="odd:bg-white/[0.015] transition-colors hover:bg-white/[0.04]"><td className="py-2 pl-2 w-8"><input type="checkbox" aria-label={`انتخاب معامله ${formatNobitexSymbol(trade.symbol)}`} checked={selectedTradeIds.includes(String(trade.position_id ?? idx))} onChange={(e) => { const rowId = String(trade.position_id ?? idx); setSelectedTradeIds((prev) => e.target.checked ? (prev.includes(rowId) ? prev : [...prev, rowId]) : prev.filter((id) => id !== rowId)); }} className="h-3.5 w-3.5 rounded border-white/20 bg-[#0b1822] accent-[#d6ad60]" /></td>
                            <td className="py-2 pl-2 font-mono tabular-nums text-white" dir="ltr">{formatNobitexSymbol(trade.symbol)}</td>
                            <td className="py-2 px-2 whitespace-nowrap"><span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[10px] font-semibold ${side.cls}`}>{side.label}</span></td>
                            <td className="py-2 px-2 font-mono tabular-nums text-slate-300" dir="ltr">{trade.leverage ?? "—"}×</td>
                            <td className="py-2 px-2 font-mono tabular-nums text-slate-200" dir="ltr">{formatOrderPrice(trade.entry_price)}</td>
                            <td className="py-2 px-2 font-mono tabular-nums text-slate-200" dir="ltr">{formatOrderPrice(trade.exit_price)}</td>
                            <td className="py-2 px-2 font-mono tabular-nums text-slate-200" dir="ltr">{trade.amount && String(trade.amount).trim() !== "" ? trade.amount : "—"}</td>
                            <td className={`py-2 px-2 font-mono tabular-nums ${pnlCls}`} dir="ltr">{hasPnl ? (<>{trade.is_estimated_pnl === true ? <span className="text-slate-400">≈ </span> : null}{rawPnl}</>) : "—"}</td>
                            <td className="py-2 px-2 whitespace-nowrap text-[11px] tabular-nums text-slate-300" dir="ltr">{formatJalaliTehran(trade.opened_at)}</td><td className="py-2 px-2 whitespace-nowrap text-[11px] tabular-nums text-slate-300">{formatTradeDuration(trade.opened_at, trade.closed_at)}</td><td className="py-2 px-2 whitespace-nowrap text-[11px] tabular-nums text-slate-300" dir="ltr">{formatJalaliTehran(trade.closed_at)}</td><td className="py-2 pr-2 whitespace-nowrap"><span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[10px] font-semibold ${status.cls}`}>{status.label}</span></td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table><div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/[0.08] bg-[#0b1822] px-3 py-2 text-[11px] text-slate-300"><div className="flex flex-wrap items-center gap-3"><span><span className="text-slate-400">تعداد فیلترشده:</span> <strong className="font-mono tabular-nums text-white" dir="ltr">{filteredMainTradeHistory.length}</strong></span><span><span className="text-slate-400">جمع سود/زیان دوره:</span> <strong className={`font-mono tabular-nums ${tradeHistoryFilteredPnl > 0 ? "text-emerald-300" : tradeHistoryFilteredPnl < 0 ? "text-rose-300" : "text-slate-200"}`} dir="ltr">{tradeHistoryFilteredPnl > 0 ? "+" : ""}{tradeHistoryFilteredPnl.toFixed(4)}</strong></span></div><div className="flex flex-wrap items-center gap-3"><span><span className="text-slate-400">تعداد انتخاب‌شده:</span> <strong className="font-mono tabular-nums text-[#e2c17e]" dir="ltr">{selectedTradeIds.length}</strong></span><span><span className="text-slate-400">جمع سود/زیان انتخابی:</span> <strong className={`font-mono tabular-nums ${tradeHistorySelectedPnl > 0 ? "text-emerald-300" : tradeHistorySelectedPnl < 0 ? "text-rose-300" : "text-[#e2c17e]"}`} dir="ltr">{tradeHistorySelectedPnl > 0 ? "+" : ""}{tradeHistorySelectedPnl.toFixed(4)}</strong></span></div></div>
                </div>
              )}
            </div>
          )}
        </section>
      )}
      <div className="grid grid-cols-1 items-start gap-2">
        <div data-bot-section="setup-cards" className="grid grid-cols-1 items-stretch gap-2 lg:grid-cols-2">
        <section data-bot-section="mode-selector" className="flex h-full min-w-0 flex-col rounded-xl border border-[#d6ad60]/15 bg-[#051118] p-2.5 sm:p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-xs font-bold text-white sm:text-sm">فعال‌سازی ربات</h3>
            <span className="rounded-md border border-white/[0.08] bg-[#0b1822] px-2 py-1 text-[10px] text-slate-400">{activeAccountMode === "paper" ? "حساب دمو" : "حساب اصلی"}</span>
          </div>
          <div className="mt-2 grid grid-cols-2 gap-1.5 rounded-lg bg-[#0b1822] p-1">
            <button type="button" aria-pressed={activeAccountMode === "paper"} onClick={() => void selectAccountMode("paper")} className={`min-h-9 rounded-md px-2 py-1.5 text-[11px] font-bold transition-colors sm:text-xs ${activeAccountMode === "paper" ? "bg-[#d6ad60] text-[#111720]" : "text-slate-400 hover:bg-white/[0.04]"}`}>دمو</button>
            <button type="button" aria-pressed={activeAccountMode === "main"} onClick={() => void selectAccountMode("main")} className={`min-h-9 rounded-md px-2 py-1.5 text-[11px] font-bold transition-colors sm:text-xs ${activeAccountMode === "main" ? "bg-[#d6ad60] text-[#111720]" : "text-slate-400 hover:bg-white/[0.04]"}`}>اصلی</button>
          </div>
          <div className="mt-2 rounded-lg border border-white/[0.07] bg-[#07111f] p-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-[11px] font-semibold text-slate-200">شیوه ورود</p>
              {activeAccountMode === "main" ? <span className="rounded-md bg-white/[0.05] px-2 py-1 text-[9px] text-slate-400">تأیید دستی</span> : <span className={`rounded-md px-2 py-1 text-[9px] ${paperDailyRisk?.paper_auto_entry_enabled ? "bg-emerald-500/10 text-emerald-300" : "bg-white/[0.05] text-slate-400"}`}>{paperDailyRisk?.paper_auto_entry_enabled ? "خودکار" : "نیمه‌خودکار"}</span>}
            </div>
            <div className="mt-2 grid grid-cols-2 gap-1.5">
              <button type="button" aria-pressed={activeAccountMode === "paper" && paperDailyRisk?.paper_auto_entry_enabled === false} disabled={activeAccountMode !== "paper" || !paperSession || paperSession.status !== "active" || paperAutoEntrySaving || paperDailyRisk?.paper_auto_entry_enabled === false} onClick={() => void setPaperAutoEntry(false)} className={`min-h-9 w-full rounded-md border px-2 py-1.5 text-[10px] font-bold leading-4 sm:text-[11px] ${activeAccountMode === "main" ? "cursor-not-allowed border-white/[0.07] bg-white/[0.025] text-slate-500 opacity-45" : paperDailyRisk?.paper_auto_entry_enabled === false ? "border-[#d6ad60] bg-[#d6ad60] text-[#111720] disabled:opacity-100" : "border-[#d6ad60]/30 bg-[#d6ad60]/[0.06] text-[#e2c17e] hover:bg-[#d6ad60]/10 disabled:opacity-40"}`}>نیمه‌خودکار</button>
              <button type="button" aria-pressed={activeAccountMode === "paper" && paperDailyRisk?.paper_auto_entry_enabled === true} disabled={activeAccountMode !== "paper" || !paperSession || paperSession.status !== "active" || paperAutoEntrySaving || paperDailyRisk?.paper_auto_entry_enabled === true} onClick={() => void setPaperAutoEntry(true)} className={`min-h-9 w-full rounded-md border px-2 py-1.5 text-[10px] font-bold leading-4 sm:text-[11px] ${activeAccountMode === "main" ? "cursor-not-allowed border-white/[0.07] bg-white/[0.025] text-slate-500 opacity-45" : paperDailyRisk?.paper_auto_entry_enabled === true ? "border-[#d6ad60] bg-[#d6ad60] text-[#111720] disabled:opacity-100" : "border-[#d6ad60]/30 bg-[#d6ad60]/[0.06] text-[#e2c17e] hover:bg-[#d6ad60]/10 disabled:opacity-40"}`}>خودکار</button>
            </div>
            <p className="mt-2 text-[10px] leading-4 text-slate-500">{activeAccountMode === "main" ? (mainGateStatus?.execution_authorized === true && mainGateStatus?.live_orders_enabled === true ? "هر سفارش اصلی با تأیید شما ارسال می‌شود." : mainGateStatus ? "مجوز ارسال سفارش فعال نیست." : "در حال بررسی مجوز حساب…") : paperDailyRisk?.paper_auto_entry_enabled ? "ورود خودکار دمو فعال است." : "ورود پس از تأیید شما انجام می‌شود."}</p>
          </div>
          <div className="mt-2 flex min-w-0 items-center justify-between gap-2 rounded-lg border border-white/[0.07] bg-[#0b1822] px-2.5 py-2" aria-live="polite">
            <div className="min-w-0">
              <p className="text-[10px] font-semibold text-slate-200">وضعیت ورودهای جدید</p>
              <p className="mt-0.5 text-[10px] leading-4 text-slate-500">{activeAccountMode === "main" ? (mainGateStatus?.execution_authorized === true && mainGateStatus?.live_orders_enabled === true ? "آماده · با تأیید دستی" : "مجوز سفارش غیرفعال") : !paperSession || paperSession.status !== "active" ? "ابتدا حساب دمو را فعال کنید" : paperDailyRisk?.paper_kill_switch_active ? "متوقف" : paperDailyRisk?.paper_auto_entry_enabled ? "فعال · ورود خودکار" : "فعال · با تأیید شما"}</p>
            </div>
            <Button type="button" variant="outline" onClick={() => void (paperDailyRisk?.paper_kill_switch_active ? setPaperKillSwitch(false) : stopPaperBotSafely())} disabled={activeAccountMode !== "paper" || !paperSession || paperSession.status !== "active" || paperKillSwitchSaving || paperAutoEntrySaving || !paperDailyRisk} className={`h-8 shrink-0 px-2.5 text-[10px] ${activeAccountMode === "paper" && paperSession?.status === "active" && !paperDailyRisk?.paper_kill_switch_active ? "border-emerald-500/30 text-emerald-200" : "border-white/10 text-slate-300"}`}>
              {paperKillSwitchSaving || paperAutoEntrySaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
              {activeAccountMode === "main" ? "فقط دمو" : !paperSession || paperSession.status !== "active" ? "نیاز به فعال‌سازی" : paperDailyRisk?.paper_kill_switch_active ? "روشن‌کردن" : "توقف"}
            </Button>
          </div>
        </section>
        <div data-bot-section="account" className="flex h-full min-w-0 flex-col rounded-xl border border-[#d6ad60]/15 bg-[#051118] p-2.5 sm:p-3">
          <div className="mb-3 flex items-center justify-between gap-2">
            <h3 id="bot-connect" className="flex items-center gap-2 text-sm font-bold text-white">
              <KeyRound className="h-4 w-4 text-[#d6ad60]" />
              اتصال حساب نوبیتکس
            </h3>
            {loading ? (
              <Loader2 className="h-4 w-4 animate-spin text-slate-400" />
            ) : connection?.connected ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/20 bg-emerald-500/10 px-2 py-1 text-xs font-bold text-emerald-300">
                <CheckCircle2 className="h-3 w-3" /> متصل
              </span>
            ) : (
              <span className="rounded-full border border-white/10 bg-white/[0.04] px-2 py-1 text-xs text-slate-400">متصل نیست</span>
            )}
          </div>

          {connection?.connected ? (
            <div className="flex flex-1 flex-col gap-2">
              <div className="grid grid-cols-1 gap-1.5 rounded-lg border border-emerald-500/15 bg-emerald-500/[0.04] p-2 sm:grid-cols-2">
                <p className="text-[10px] text-slate-400">کلید عمومی</p>
                <p className="mt-1 font-mono text-sm text-white" dir="ltr">{connection.public_key_masked || "••••"}</p>
                <p className="mt-1 text-[10px] text-slate-400">
                  مجوز: {(connection.permissions || ["READ"]).join("، ")}
                </p>
                {connection.last_verified_at && (
                  <p className="mt-1 text-[10px] text-slate-400">
                    اعتبارسنجی: {new Date(connection.last_verified_at).toLocaleString("fa-IR-u-nu-latn")}
                  </p>
                )}
              </div>
              <div className="mt-auto grid grid-cols-2 gap-1.5">
                <Button type="button" onClick={() => void loadWallets()} disabled={walletLoading} variant="outline" className="h-9 min-w-0 border-[#d6ad60]/30 px-2 text-[10px] text-[#e2c17e] hover:bg-[#d6ad60]/10">
                  {walletLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
                  به‌روزرسانی موجودی
                </Button>
                <Button type="button" onClick={() => void handleDisconnect()} disabled={disconnecting} variant="destructive" className="h-9 min-w-0 px-2 text-[10px]">
                  {disconnecting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Unplug className="h-4 w-4" />}
                  قطع اتصال
                </Button>
              </div>

            </div>
          ) : (
            <form onSubmit={handleConnect} className="space-y-3">
              <div className="rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/[0.06] p-3">
                <p className="text-sm font-bold text-[#e2c17e]">راهنمای سریع اتصال</p>
                <p className="mt-1 text-[10px] leading-4 text-slate-300">کلیدهای API را با دسترسی READ و TRADE بسازید؛ دسترسی برداشت لازم نیست.</p>
              </div>
              <div>
                <label htmlFor="nobitex-public-key" className="mb-1.5 block text-xs font-medium text-slate-300">کلید عمومی اتصال</label>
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
                <label htmlFor="nobitex-private-key" className="mb-1.5 block text-xs font-medium text-slate-300">کلید خصوصی اتصال</label>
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
              <div className="rounded-xl border border-sky-400/15 bg-sky-400/[0.05] p-2 text-[10px] leading-4 text-slate-300">
                <div className="mb-1 flex items-center gap-1.5 font-bold text-sky-300">
                  <ShieldCheck className="h-3.5 w-3.5" /> کدام دسترسی‌ها لازم است؟
                </div>
                <p>دسترسی‌های <bdi dir="ltr" className="font-mono text-white">READ</bdi> و <bdi dir="ltr" className="font-mono text-white">TRADE</bdi> لازم‌اند؛ <bdi dir="ltr" className="font-mono text-white">WITHDRAW</bdi> را فعال نکنید.</p>
                <p className="mt-1">IP مجاز سرور: <bdi dir="ltr" className="rounded bg-black/30 px-2 py-1 font-mono text-white">185.128.139.24</bdi></p>
                <p className="mt-1">انتقال وجه فقط از پنل نوبیتکس و توسط خودتان انجام می‌شود.</p>
                <a href="https://apidocs.nobitex.ir/api_key/api-key-guide" target="_blank" rel="noreferrer" className="mt-2 inline-block font-semibold text-sky-300 underline underline-offset-2">مشاهده راهنمای رسمی نوبیتکس</a>
              </div>
              
              <Button type="submit" disabled={connecting || loading || !publicKey.trim() || !privateKey} className="h-10 w-full bg-[#c6a15b] font-bold text-[#030712] hover:bg-[#d0ad6c]">
                {connecting ? <Loader2 className="h-4 w-4 animate-spin" /> : <LockKeyhole className="h-4 w-4" />}
                اعتبارسنجی و اتصال امن
              </Button>
              <p className="text-xs leading-5 text-slate-400">
                کلید خصوصی فقط برای اعتبارسنجی و رمزنگاری سمت سرور ارسال می‌شود؛ در مرورگر ذخیره نمی‌شود و پس از ارسال از فرم پاک می‌شود.
              </p>
            </form>
          )}
        </div>
        </div>

      {activeBotView === "settings" && activeAccountMode === "main" && mainSettingsDraft && (
        <section data-bot-section="main-settings" className="overflow-hidden rounded-2xl border border-white/[0.08] bg-[#101d2a] p-3 sm:p-4">
          <div className="flex flex-col items-stretch gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="min-w-0">
              <h3 className="text-sm font-bold text-white">تنظیمات معاملات اصلی</h3>
              <p className="mt-1 text-[10px] leading-4 text-slate-400">ثبت هر سفارش با تأیید شماست.</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full border border-sky-400/20 bg-sky-400/[0.06] px-2 py-1 text-[10px] font-bold text-sky-200">Swing · نیمه‌خودکار</span>
              <span className={mainSettingsConfigured ? "rounded-full border border-emerald-500/20 bg-emerald-500/[0.06] px-2 py-1 text-[11px] text-emerald-200" : "rounded-full border border-amber-500/20 bg-amber-500/[0.06] px-2 py-1 text-[11px] text-amber-200"}>{mainSettingsConfigured ? "تنظیمات ذخیره‌شده" : "نیازمند تنظیم اولیه"}</span>
              <Button size="sm" data-bot-action="main-settings-top-save" onClick={() => void saveMainSettings()} disabled={mainSettingsSaving || !mainDirty}>{mainSettingsSaving ? "در حال ذخیره..." : "ذخیره تنظیمات"}</Button>
            </div>
          </div>
          <div className="mt-3 grid grid-cols-1 gap-2 lg:grid-cols-2">
            <div className="rounded-xl border border-white/[0.07] bg-[#0d1b27] p-3 sm:col-span-2 lg:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-2"><div><p className="text-xs font-bold text-white">سرمایه معاملات اصلی</p></div><span className="text-[10px] text-slate-500">بدون انتقال وجه</span></div>
              <div className="mt-3 grid grid-cols-1 gap-2 min-[380px]:grid-cols-2">
                <Button type="button" size="sm" variant={mainSettingsDraft.allocation_mode === "fixed" ? "default" : "outline"} onClick={() => setMainSettingsDraft(v => v ? ({...v, allocation_mode:"fixed"}) : v)} className={mainSettingsDraft.allocation_mode === "fixed" ? "h-8 bg-[#c6a15b] text-[#111720]" : "h-8 border-white/10 text-slate-300"}>سرمایه ثابت</Button>
                <Button type="button" size="sm" variant={mainSettingsDraft.allocation_mode === "wallet_pct" ? "default" : "outline"} onClick={() => setMainSettingsDraft(v => v ? ({...v, allocation_mode:"wallet_pct"}) : v)} className={mainSettingsDraft.allocation_mode === "wallet_pct" ? "h-8 bg-[#c6a15b] text-[#111720]" : "h-8 border-white/10 text-slate-300"}>درصد از کیف‌پول تعهدی</Button>
              </div>
              <div className="mt-2 grid grid-cols-1 gap-2">
                {mainSettingsDraft.allocation_mode === "fixed" ? (
                  <label className="text-xs text-slate-400">بودجه معاملات اصلی (USDT)<Input value={mainSettingsDraft.allocation_usdt} onChange={(e) => setMainSettingsDraft(v => v ? ({...v, allocation_usdt:e.target.value}) : v)} inputMode="decimal" dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white"/></label>
                ) : (
                  <label className="text-xs text-slate-400">درصد موجودی فعال کیف‌پول تعهدی<Input value={mainSettingsDraft.wallet_percentage ?? "50"} onChange={(e) => setMainSettingsDraft(v => v ? ({...v, wallet_percentage:e.target.value}) : v)} inputMode="decimal" dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" placeholder="50"/></label>
                )}
                <div className="rounded-lg border border-white/[0.06] bg-[#09131d] p-3">
                  <p className="text-[10px] text-slate-400">{mainSettingsDraft.allocation_mode === "wallet_pct" ? "برآورد سرمایه بر اساس آخرین موجودی نوبیتکس" : "سرمایه اختصاص‌یافته"}</p>
                  <p className="mt-1 font-mono text-sm font-bold text-[#e2c17e]" dir="ltr">{mainSettingsDraft.allocation_mode === "wallet_pct" ? (walletTotalsUsdt?.margin_active_usdt && Number.isFinite(Number(mainSettingsDraft.wallet_percentage)) ? displayUsdtAmount(Number(walletTotalsUsdt.margin_active_usdt) * Number(mainSettingsDraft.wallet_percentage) / 100) : "—") : displayUsdtAmount(mainSettingsDraft.allocation_usdt)} USDT</p>
                  {mainSettingsDraft.allocation_mode === "wallet_pct" ? <p className="mt-1 text-[10px] text-slate-500">از {walletTotalsUsdt?.margin_active_usdt ? displayUsdtAmount(walletTotalsUsdt.margin_active_usdt) : "—"} USDT موجودی فعال تعهدی · {mainSettingsDraft.wallet_percentage || "0"}٪</p> : null}
                </div>
              </div>
              {mainSettingsDraft.allocation_mode === "wallet_pct" ? <>
                
                {walletTotalsUsdt?.margin_usdt_valuation_complete !== "true" ? <p className="mt-2 rounded-lg border border-amber-400/15 bg-amber-400/[0.05] p-2 text-[10px] leading-5 text-amber-200">برای تعیین درصدی سرمایه، موجودی تعهدی باید به‌طور کامل قیمت‌گذاری شده باشد؛ ابتدا کیف‌پول را به‌روزرسانی کنید.</p> : null}
                {walletTotalsUsdt?.margin_active_usdt && mainMarginPreviewUsdt > mainAllocationPreviewUsdt ? <p className="mt-2 rounded-lg border border-amber-400/15 bg-amber-400/[0.05] p-2 text-[10px] leading-5 text-amber-200">حداکثر مارجین هر موقعیت از سرمایه انتخاب‌شده بیشتر است؛ مقدار مارجین هر موقعیت را کاهش دهید یا درصد سرمایه را افزایش دهید.</p> : null}
              </> : null}
            </div>
            <div className="rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
              <p className="text-xs font-bold text-slate-200">سقف وجه تضمین هر موقعیت</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <Button type="button" size="sm" variant={mainSettingsDraft.max_margin_per_trade_mode === "fixed" ? "default" : "outline"} onClick={() => setMainSettingsDraft(v => v ? ({...v, max_margin_per_trade_mode:"fixed"}) : v)} className={mainSettingsDraft.max_margin_per_trade_mode === "fixed" ? "h-8 bg-[#c6a15b] text-[#111720]" : "h-8 border-white/10 text-slate-300"}>مبلغ ثابت</Button>
                <Button type="button" size="sm" variant={mainSettingsDraft.max_margin_per_trade_mode === "percentage" ? "default" : "outline"} onClick={() => setMainSettingsDraft(v => v ? ({...v, max_margin_per_trade_mode:"percentage", max_margin_per_trade_pct:v.max_margin_per_trade_pct ?? "10"}) : v)} className={mainSettingsDraft.max_margin_per_trade_mode === "percentage" ? "h-8 bg-[#c6a15b] text-[#111720]" : "h-8 border-white/10 text-slate-300"}>درصدی از سرمایه</Button>
              </div>
              {mainSettingsDraft.max_margin_per_trade_mode === "fixed" ? <label className="mt-3 block text-xs text-slate-400">حداکثر وجه تضمین ثابت (USDT)<Input value={mainSettingsDraft.max_margin_per_trade_usdt} onChange={(e) => setMainSettingsDraft(v => v ? ({...v, max_margin_per_trade_usdt:e.target.value}) : v)} inputMode="decimal" dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white"/></label> : <label className="mt-3 block text-xs text-slate-400">درصد سرمایه برای مارجین هر موقعیت<Input value={mainSettingsDraft.max_margin_per_trade_pct ?? "10"} onChange={(e) => setMainSettingsDraft(v => v ? ({...v, max_margin_per_trade_pct:e.target.value}) : v)} inputMode="decimal" dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" placeholder="10"/></label>}
              <p className="mt-2 text-xs font-semibold text-[#e2c17e]" dir="ltr">{Number.isFinite(mainMarginPreviewUsdt) && mainMarginPreviewUsdt > 0 ? `سقف محاسبه‌شده: ${displayUsdtAmount(mainMarginPreviewUsdt)} USDT` : "مقدار قابل محاسبه نیست"}</p>
              <p className="mt-1 text-[10px] leading-5 text-slate-500">سقف وجه تضمین با بودجه اختصاص‌یافته محاسبه می‌شود؛ سرور هنگام ذخیره آن را دوباره اعتبارسنجی می‌کند.</p>
            </div>
            <RiskProfileSlider
              value={toRiskProfileId(mainSettingsDraft.risk_profile)}
              autoLeverage={mainAutoLeverage}
              onSaveAdvanced={() => void saveMainSettings()}
              advancedSaving={mainSettingsSaving}
              onAutoLeverageChange={setMainAutoLeverage}
              leverageStep={Number(mainSettingsDraft.max_leverage) || 5}
              maxConcurrentPositions={Number(mainSettingsDraft.max_concurrent_positions) || 4}
              onChange={(profile, preset) =>
                setMainSettingsDraft((v) =>
                  v
                    ? {
                        ...v,
                        risk_profile: fromRiskProfileId(profile),
                        max_leverage: preset.maxLeverage,
                        risk_per_trade_pct: String(clampRiskPerTradePct(preset.riskPerTradePct, preset.maxDailyLossPct, Number(v.max_concurrent_positions) || 4)),
                        max_daily_loss_pct: String(preset.maxDailyLossPct),
                        risk_acknowledged: profile === "aggressive" ? false : v.risk_acknowledged,
                      }
                    : v,
                )
              }
            >
            <div className="rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
              <label className="text-xs text-slate-400">میزان ریسک
                <select value={mainSettingsDraft.risk_profile} onChange={(e) => setMainSettingsDraft(v => v ? ({...v, risk_profile:e.target.value as MainTradingSettings["risk_profile"], max_leverage:e.target.value === "high_leverage" ? 6 : e.target.value === "aggressive" ? 5 : 3, risk_acknowledged:false}) : v)} className="mt-1 h-10 w-full rounded-md border border-white/10 bg-[#09131d] px-3 text-xs text-white"><option value="conservative">محتاطانه · 1 تا 3 برابر</option><option value="aggressive">ریسک‌پذیر · 3 تا 5.5 برابر</option><option value="high_leverage">اهرم بالا · 6 تا 10 برابر</option></select>
              </label>
              <div className="mt-3 rounded-lg border border-white/[0.06] bg-[#09131d] p-3 shadow-[inset_2px_2px_6px_rgba(0,0,0,.2),inset_-1px_-1px_5px_rgba(255,255,255,.025)]">
                <div className="flex items-center justify-between gap-2"><span className="text-xs font-bold text-slate-200">اهرم مجاز هر موقعیت</span><b className="font-mono text-lg text-[#e2c17e]" dir="ltr">{mainSettingsDraft.max_leverage}x</b></div>
                <input aria-label="اهرم مجاز معاملات اصلی" type="range" min={mainSettingsDraft.risk_profile === "conservative" ? 1 : mainSettingsDraft.risk_profile === "aggressive" ? 3 : 6} max={mainSettingsDraft.risk_profile === "conservative" ? 3 : mainSettingsDraft.risk_profile === "aggressive" ? 5.5 : 10} step="0.5" value={mainSettingsDraft.max_leverage} onChange={(e) => setMainSettingsDraft(v => v ? ({...v,max_leverage:Number(e.target.value)}) : v)} className="mt-3 h-2 w-full cursor-pointer accent-[#d6ad60]"/>
                <div className="mt-1 flex justify-between text-[10px] text-slate-500" dir="ltr"><span>{mainSettingsDraft.risk_profile === "conservative" ? "1x" : mainSettingsDraft.risk_profile === "aggressive" ? "3x" : "6x"}</span><span>{mainSettingsDraft.risk_profile === "conservative" ? "3x" : mainSettingsDraft.risk_profile === "aggressive" ? "5.5x" : "10x"}</span></div>
                <p className="mt-2 text-[10px] leading-5 text-slate-500">سقف واقعی هر نماد، جهت و ظرفیت حساب نوبیتکس می‌تواند کمتر از این مقدار باشد.</p>
              </div>
            </div>
            <div className="rounded-xl border border-white/[0.06] bg-[#0d1b27] p-3 shadow-[inset_2px_2px_6px_rgba(0,0,0,.16),inset_-1px_-1px_5px_rgba(255,255,255,.02)]">
              <div className="flex items-center justify-between gap-2"><p className="text-xs font-bold text-white">ریسک هر موقعیت</p><b className="font-mono text-lg text-[#e2c17e]" dir="ltr">{mainSettingsDraft.risk_per_trade_pct}%</b></div>
              
              <input aria-label="ریسک هر موقعیت اصلی" type="range" min="0.1" max="2.5" step="0.1" value={Math.min(2.5,Math.max(0.1,Number(mainSettingsDraft.risk_per_trade_pct)||1))} onChange={(e) => setMainSettingsDraft(v => {if(!v)return v;const risk=Number(e.target.value);const required=risk*Number(v.max_concurrent_positions);return {...v,risk_per_trade_pct:e.target.value,max_daily_loss_pct:required<=10?String(Math.max(Number(v.max_daily_loss_pct)||0,required)):v.max_daily_loss_pct};})} className="mt-3 h-2 w-full cursor-pointer accent-[#d6ad60]"/>
              <div className="mt-2 grid grid-cols-4 gap-1.5" dir="ltr">{[0.5,1.5,2,2.5].map(value=><button key={value} type="button" aria-pressed={Number(mainSettingsDraft.risk_per_trade_pct)===value} onClick={()=>setMainSettingsDraft(v=>{if(!v)return v;const required=value*Number(v.max_concurrent_positions);return {...v,risk_per_trade_pct:String(value),max_daily_loss_pct:required<=10?String(Math.max(Number(v.max_daily_loss_pct)||0,required)):v.max_daily_loss_pct};})} className={Number(mainSettingsDraft.risk_per_trade_pct)===value?"rounded-md border border-[#d6ad60] bg-[#d6ad60]/15 px-2 py-1.5 text-xs font-mono text-[#e2c17e]":"rounded-md border border-white/10 bg-black/10 px-2 py-1.5 text-xs font-mono text-slate-400"}>{value}%</button>)}</div>
            </div>
            <div className="rounded-xl border border-white/[0.06] bg-[#101d2a] p-3 shadow-[inset_2px_2px_6px_rgba(0,0,0,.16),inset_-1px_-1px_5px_rgba(255,255,255,.02)]">
              <div className="flex items-center justify-between gap-2"><p className="text-xs font-bold text-white">حد زیان روزانه</p><b className="font-mono text-lg text-[#e2c17e]" dir="ltr">{mainSettingsDraft.max_daily_loss_pct}%</b></div>
              
              <input aria-label="حد زیان روزانه اصلی" type="range" min={Math.min(10,Math.max(0.5,mainAggregateRiskPct||0.5))} max="10" step="0.1" value={Math.min(10,Math.max(0.5,Number(mainSettingsDraft.max_daily_loss_pct)||0.5))} onChange={(e)=>setMainSettingsDraft(v=>v?({...v,max_daily_loss_pct:String(Math.max(Number(e.target.value),mainAggregateRiskPct||0.5))}):v)} className="mt-3 h-2 w-full cursor-pointer accent-[#d6ad60]"/>
              <div className="mt-1 flex justify-between text-[10px] text-slate-500" dir="ltr"><span>{Math.min(10,Math.max(0.5,mainAggregateRiskPct||0.5)).toFixed(1)}%</span><span>10%</span></div>
            </div>
            <div className="rounded-lg border border-sky-400/15 bg-sky-400/[0.035] p-3 text-[11px] leading-5 text-slate-300 sm:col-span-2"><p className="font-semibold text-slate-100">ارتباط محدودیت‌های ریسک</p><p className="mt-1 text-slate-400">ریسک هر معامله × تعداد معاملات هم‌زمان = حداقل سقف زیان روزانه</p><div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2"><div><span className="block text-slate-500">حداقل زیان روزانه لازم</span><b className="font-mono text-white" dir="ltr">{Number.isFinite(mainAggregateRiskPct) ? `${mainAggregateRiskPct.toFixed(2)}%` : "—"}</b></div><div><span className="block text-slate-500">سقف انتخابی شما</span><b className="font-mono text-white" dir="ltr">{mainSettingsDraft.max_daily_loss_pct}%</b></div></div></div>
            <div className="rounded-xl border border-white/[0.06] bg-[#101d2a] p-3 shadow-[inset_2px_2px_6px_rgba(0,0,0,.16),inset_-1px_-1px_5px_rgba(255,255,255,.02)]">
              <div className="flex items-center justify-between gap-2"><p className="text-xs font-bold text-white">حداکثر موقعیت‌های هم‌زمان</p><b className="font-mono text-lg text-[#e2c17e]" dir="ltr">{mainSettingsDraft.max_concurrent_positions}</b></div>
              <input aria-label="حداکثر موقعیت‌های هم‌زمان اصلی" type="range" min="1" max={Math.max(1,Math.min(8,Math.floor(10/Math.max(0.1,Number(mainSettingsDraft.risk_per_trade_pct)||1))))} step="1" value={Math.min(Math.max(1,Math.min(8,Math.floor(10/Math.max(0.1,Number(mainSettingsDraft.risk_per_trade_pct)||1)))),Math.max(1,Number(mainSettingsDraft.max_concurrent_positions)||1))} onChange={(e)=>setMainSettingsDraft(v=>{if(!v)return v;const positions=Number(e.target.value);const required=Number(v.risk_per_trade_pct)*positions;return {...v,max_concurrent_positions:positions,max_daily_loss_pct:required<=10?String(Math.max(Number(v.max_daily_loss_pct)||0,required)):v.max_daily_loss_pct};})} className="mt-3 h-2 w-full cursor-pointer accent-[#d6ad60]"/>
              <p className="mt-1 text-[10px] leading-5 text-slate-500">حداکثر 8 موقعیت؛ سقف قابل انتخاب با توجه به ریسک هر موقعیت محدود می‌شود.</p>
            </div>
            <div className="rounded-xl border border-white/[0.06] bg-[#101d2a] p-3"><label className="text-xs text-slate-400">حداکثر ورود در روز (معامله بسته‌شده از سهمیه کم نمی‌کند)
              <select value={mainSettingsDraft.max_daily_trades} onChange={(e)=>setMainSettingsDraft(v=>v?({...v,max_daily_trades:Number(e.target.value)}):v)} className="mt-1 h-10 w-full rounded-lg border border-white/10 bg-[#09131d] px-3 text-left font-mono text-sm text-white" dir="ltr">{Array.from({length:10},(_,i)=>i+1).map(value=><option key={value} value={value}>{value}</option>)}</select>
            </label></div>
            </RiskProfileSlider>
            {mainSettingsDraft.risk_profile === "high_leverage" ? <label className="mt-3 flex items-start gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2.5 text-xs leading-6 text-rose-100 sm:col-span-2"><input type="checkbox" checked={mainSettingsDraft.risk_acknowledged} onChange={(e) => setMainSettingsDraft(v => v ? ({...v, risk_acknowledged:e.target.checked}) : v)} className="mt-1 accent-[#d6ad60]"/><span>ریسک اهرم 6 تا 10 برابر را می‌پذیرم. تغییر ناگهانی بازار، لغزش قیمت و کمبود نقدشوندگی می‌تواند باعث زیان سنگین یا از دست رفتن کل وجه تضمین شود؛ سود تضمین نمی‌شود.</span></label> : null}
            <div className="rounded-xl border border-white/[0.07] bg-[#101d2a] p-3 sm:col-span-2 lg:col-span-2">
              <div><p className="text-xs font-bold text-slate-200">برآورد هزینه معاملات اصلی</p></div>
              <div className="mt-2 grid grid-cols-1 items-start gap-2 lg:grid-cols-3">
                <label className="text-xs text-slate-400">کارمزد هر سمت (%)<Input value={mainSettingsDraft.fee_rate} onChange={(e) => setMainSettingsDraft(v => v ? ({...v, fee_rate:e.target.value}) : v)} inputMode="decimal" dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white"/></label>
                <label className="text-xs text-slate-400">لغزش احتمالی خروج (%)<Input value={mainSettingsDraft.slippage_rate} onChange={(e) => setMainSettingsDraft(v => v ? ({...v, slippage_rate:e.target.value}) : v)} inputMode="decimal" dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white"/></label>
                <div className="rounded-lg border border-[#d6ad60]/15 bg-[#d6ad60]/[0.04] p-3">
                  <p className="text-xs font-bold text-[#e2c17e]">هزینه رفت‌وبرگشت</p>
                  <p className="mt-1 text-sm font-black text-white" dir="ltr">{Number.isFinite(Number(mainSettingsDraft.fee_rate)) && Number.isFinite(Number(mainSettingsDraft.slippage_rate)) ? `تقریباً ${(Number(mainSettingsDraft.fee_rate) * 2 + Number(mainSettingsDraft.slippage_rate)).toFixed(3)}٪` : "—"}</p>
                  <p className="mt-1 text-[10px] text-slate-500">بدون هزینه تمدید و funding</p>
                </div>
              </div>
            </div>
          </div>
          <div className="mt-3 grid grid-cols-1 gap-2">
            <div className="rounded-xl border border-white/[0.07] bg-[#101d2a] p-3 sm:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs font-bold text-slate-200">نمادهای منتخب</p>
                <Button type="button" onClick={() => void loadMarginMarkets()} disabled={marketLoading} variant="outline" className="h-8 border-white/10 px-2 text-[10px] text-slate-200">{marketLoading ? <Loader2 className="h-3 w-3 animate-spin"/> : <RefreshCw className="h-3 w-3"/>} دریافت نمادهای نوبیتکس</Button>
              </div>
              {(() => {
                const eligible = marginMarkets.filter((market) => market.market_supported && market.market_active === true && (mainSettingsDraft.direction === "long" ? market.buy_enabled === true : mainSettingsDraft.direction === "short" ? market.sell_enabled === true : market.buy_enabled !== false || market.sell_enabled !== false));
                const pinned = eligible.filter((market) => MAIN_DEFAULT_SYMBOLS.includes(market.symbol as typeof MAIN_DEFAULT_SYMBOLS[number]));
                const eligibleSymbols = new Set(eligible.map((market) => market.symbol));
                const query = mainSymbolSearch.trim().toUpperCase();
                const searched = eligible.filter((market) => !MAIN_DEFAULT_SYMBOLS.includes(market.symbol as typeof MAIN_DEFAULT_SYMBOLS[number]) && query && (market.symbol.includes(query) || market.ticker.toUpperCase().includes(query))).slice(0, 20);
                const customSelected = mainSettingsDraft.symbols.filter((symbol) =>
                  !MAIN_DEFAULT_SYMBOLS.includes(symbol as typeof MAIN_DEFAULT_SYMBOLS[number]) || !eligibleSymbols.has(symbol)
                );
                const toggle = (symbol: string, checked: boolean) => setMainSettingsDraft(v => v ? ({...v, symbols: checked ? (v.symbols.includes(symbol) || v.symbols.length >= 10 ? v.symbols : [...v.symbols, symbol]) : v.symbols.filter((item) => item !== symbol)}) : v);
                return <>
                  <p className="mt-2 text-[10px] text-slate-500">حداکثر 10 نماد؛ برای سایر نمادها جست‌وجو کنید.</p>
                  <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
                    {pinned.map((market) => {
                      const selected = mainSettingsDraft.symbols.includes(market.symbol);
                      return <button key={market.symbol} type="button" aria-pressed={selected} onClick={() => toggle(market.symbol,!selected)} className={`flex min-w-0 items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-xs transition-colors ${selected ? "border-[#d6ad60]/35 bg-[#d6ad60]/[0.08] text-white" : "border-white/[0.06] bg-[#09131d] text-slate-400"}`}>
                        <bdi dir="ltr" className="font-mono">{market.symbol}</bdi><span className="shrink-0 text-[9px] text-slate-500">{market.buy_enabled && market.sell_enabled ? "خرید/فروش" : market.buy_enabled ? "خرید" : "فروش"}</span>
                      </button>;
                    })}
                  </div>
                  <div className="mt-3 rounded-xl border border-white/[0.07] bg-[#09131d] p-3">
                    <p className="text-[10px] font-bold text-slate-300">نمادهای انتخاب‌شده خارج از فهرست اصلی یا بازارهای فعال</p>
                    {customSelected.length ? <div className="mt-2 flex flex-wrap gap-2">{customSelected.map((symbol) => <button key={symbol} type="button" onClick={() => toggle(symbol,false)} className="rounded-lg border border-[#d6ad60]/25 bg-[#d6ad60]/[0.06] px-2 py-1.5 font-mono text-[10px] text-[#e2c17e]" dir="ltr">{symbol} ×</button>)}</div> : <p className="mt-1 text-[10px] text-slate-500">هنوز نماد اضافه‌ای انتخاب نشده است.</p>}
                    <Input value={mainSymbolSearch} onChange={(e) => setMainSymbolSearch(e.target.value)} placeholder="جست‌وجوی نماد؛ مثل ADAUSDT" dir="ltr" inputMode="search" className="mt-3 h-9 border-white/10 bg-[#07131c] text-left font-mono text-xs text-white"/>
                    {query ? <div className="mt-2 grid grid-cols-1 gap-2">{searched.map((market) => { const selected = mainSettingsDraft.symbols.includes(market.symbol); return <button key={market.symbol} type="button" aria-pressed={selected} onClick={() => toggle(market.symbol,!selected)} className={`flex min-w-0 items-center justify-between gap-2 rounded-lg border px-2 py-2 text-[10px] font-mono transition-colors ${selected ? "border-[#d6ad60]/35 bg-[#d6ad60]/[0.08] text-white" : "border-white/[0.06] text-slate-400"}`} dir="ltr"><span>{market.symbol}</span>{selected ? <Check className="h-3 w-3 shrink-0 text-[#e2c17e]"/> : null}</button>; })}</div> : <p className="mt-2 text-[10px] text-slate-500">برای نمایش سایر بازارها، نام نماد را جست‌وجو کنید.</p>}
                    {query && searched.length === 0 ? <p className="mt-2 text-[10px] text-slate-500">نماد فعالی با این عبارت پیدا نشد.</p> : null}
                  </div>
                  <p className="mt-2 text-[10px] text-slate-500">تعداد انتخاب‌شده: <bdi dir="ltr">{mainSettingsDraft.symbols.length}</bdi> · حداکثر 10 نماد</p>
                </>;
              })()}

            </div>
            <div className="rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
              <p className="mb-2 text-xs font-bold text-slate-200">جهت مجاز فرصت‌ها</p>
              <div className="grid grid-cols-3 gap-2">
                {([{value:"both",label:"خرید و فروش"},{value:"long",label:"فقط خرید"},{value:"short",label:"فقط فروش"}] as const).map((item) => <button key={item.value} type="button" aria-pressed={mainSettingsDraft.direction === item.value} onClick={() => { const eligible = new Set(marginMarkets.filter((market) => market.market_supported && market.market_active === true && (item.value === "long" ? market.buy_enabled === true : item.value === "short" ? market.sell_enabled === true : market.buy_enabled !== false || market.sell_enabled !== false)).map((market) => market.symbol)); setMainSettingsDraft(v => v ? ({...v, direction:item.value, symbols:marginMarkets.length ? v.symbols.filter((symbol) => eligible.has(symbol)) : v.symbols}) : v); }} className={`min-h-10 rounded-lg border px-2 py-2 text-xs font-semibold transition-colors ${mainSettingsDraft.direction === item.value ? "border-[#d6ad60]/35 bg-[#d6ad60]/[0.08] text-[#e2c17e]" : "border-white/[0.07] text-slate-400"}`}>{item.label}</button>)}
              </div>
            </div>
            <div className="rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/[0.045] p-3">
              <p className="mb-2 text-xs font-bold text-white">سبک تحلیل Swing</p>
              <div className="grid grid-cols-1 gap-2">
                {([{value:"aggressive",label:"سوئینگ جسورانه",description:"فرصت‌های بیشتر با حساسیت پذیرش بالاتر"},{value:"conservative",label:"سوئینگ محتاطانه",description:"فیلتر سخت‌گیرانه‌تر و انتخاب محدودتر"}] as const).map((item) => <button key={item.value} type="button" aria-pressed={mainSettingsDraft.analysis_risk_profile === item.value} onClick={() => setMainSettingsDraft(v => v ? ({...v,analysis_risk_profile:item.value}) : v)} className={`min-h-16 rounded-lg border p-3 text-right transition-colors ${mainSettingsDraft.analysis_risk_profile === item.value ? "border-[#d6ad60]/50 bg-[#d6ad60]/15 text-[#f1d69b]" : "border-white/[0.08] bg-[#101d2a] text-slate-300 hover:border-white/20"}`}>
                  <span className="block text-xs font-bold">{item.label}</span><span className="mt-1 block text-[10px] leading-4 text-slate-400">{item.description}</span>
                </button>)}
              </div>
              
            </div>
          </div>
          <label className="mt-4 flex items-start gap-2 rounded-lg border border-white/[0.07] bg-[#101d2a] p-3 text-xs leading-5 text-slate-300">
            <input type="checkbox" checked={mainSettingsDraft.move_stop_to_breakeven_after_tp1} onChange={(e) => setMainSettingsDraft(v => v ? ({...v, move_stop_to_breakeven_after_tp1:e.target.checked}) : v)} className="mt-1 accent-[#d6ad60]"/>
            <span>پس از رسیدن قیمت به هدف اول، حد ضرر با احتساب کارمزد و لغزش به نقطه سربه‌سر منتقل شود.</span>
          </label>
          <div className="mt-4 rounded-xl border border-white/[0.07] bg-[#101d2a] p-3">
            <p className="text-xs font-bold text-slate-200">تایم‌فریم تحلیل</p>
            <div className="mt-2 grid grid-cols-3 gap-2 sm:flex sm:flex-wrap">
              {([{value:"۵ دقیقه",label:"5m"},{value:"۱۵ دقیقه",label:"15m"},{value:"۳۰ دقیقه",label:"30m"},{value:"۱ ساعت",label:"1h"}] as const).map(({value:tf,label}) => {
                const selected = mainSettingsDraft.timeframes.includes(tf);
                const limitReached = mainSettingsDraft.timeframes.length >= 3 && !selected;
                return <button key={tf} type="button" aria-pressed={selected} disabled={limitReached} onClick={() => setMainSettingsDraft(v => v ? ({...v,timeframes:selected ? v.timeframes.filter(x=>x!==tf) : v.timeframes.length < 3 ? [...v.timeframes,tf] : v.timeframes}) : v)} className={`min-h-10 rounded-lg border px-2 py-2 text-xs font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-35 ${selected ? "border-[#d6ad60]/35 bg-[#d6ad60]/[0.08] text-[#e2c17e]" : "border-white/[0.07] text-slate-400"}`}>{label}</button>;
              })}
            </div>
            <p className="mt-2 text-[10px] text-slate-400">فقط بازه‌های پشتیبانی‌شده موتور تریدمون · 1m و 1d موقتاً قفل · حداکثر 3 بازه · انتخاب فعلی: <bdi dir="ltr" className="font-mono text-[#e2c17e]">{mainSettingsDraft.timeframes.length}/3</bdi></p>
            {!mainSettingsDraft.timeframes.length ? <p className="mt-2 text-[10px] text-amber-300">حداقل یک بازه تحلیل را انتخاب کنید.</p> : null}
          </div>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl md:sticky md:top-20 md:z-20 border border-[#d6ad60]/25 bg-[#142232]/95 p-3 shadow-xl backdrop-blur">
            <div className="min-w-0"><p className="text-xs font-bold text-white">ذخیره تنظیمات حساب اصلی</p></div>
            <div className="flex flex-wrap gap-2">
              <Button type="button" variant="outline" onClick={() => setMainSettingsDraft(mainSettings)} disabled={mainSettingsSaving || !mainSettingsDraftDirty || !mainSettings} className="h-10 border-white/10 px-4 text-xs text-slate-200">انصراف از تغییرات</Button>
              <Button type="button" onClick={() => void saveMainSettings()} disabled={mainSettingsSaving || (!mainSettingsDraftDirty && !mainAutoLeverageDirty) || !mainSettingsDraft.symbols.length || !mainSettingsDraft.timeframes.length || (mainSettingsDraft.allocation_mode === "wallet_pct" && (!connection?.connected || !walletTotalsUsdt?.margin_active_usdt || walletTotalsUsdt.margin_usdt_valuation_complete !== "true" || !Number.isFinite(Number(mainSettingsDraft.wallet_percentage)) || Number(mainSettingsDraft.wallet_percentage) < 0.1 || Number(mainSettingsDraft.wallet_percentage) > 100)) || (mainSettingsDraft.max_margin_per_trade_mode === "percentage" && (!Number.isFinite(Number(mainSettingsDraft.max_margin_per_trade_pct)) || Number(mainSettingsDraft.max_margin_per_trade_pct) < 0.1 || Number(mainSettingsDraft.max_margin_per_trade_pct) > 100)) || !Number.isFinite(mainMarginPreviewUsdt) || mainMarginPreviewUsdt <= 0 || mainMarginPreviewUsdt > mainAllocationPreviewUsdt || (mainSettingsDraft.risk_profile === "high_leverage" && !mainSettingsDraft.risk_acknowledged)} className="h-10 bg-[#d6ad60] px-5 text-xs font-bold text-[#111720] hover:bg-[#e2c17e]">{mainSettingsSaving ? <Loader2 className="h-4 w-4 animate-spin"/> : <Save className="h-4 w-4"/>} ذخیره تنظیمات</Button>
            </div>
          </div>
          <p className="mt-3 rounded-lg border border-amber-500/15 bg-amber-500/[0.05] p-3 text-xs leading-5 text-amber-100">{mainGateStatus?.execution_authorized === true && mainGateStatus?.live_orders_enabled === true ? "ذخیره تنظیمات مجوز سفارش را تغییر نمی‌دهد؛ هر سفارش به تأیید شما نیاز دارد." : "ذخیره تنظیمات مجوز سفارش را تغییر نمی‌دهد؛ برداشت و انتقال وجه غیرفعال است."}</p>
        </section>
      )}
      {activeBotView === "guide" && guideSubtab === "demo" && <section className="rounded-2xl border border-white/[0.08] bg-[#182a3b] p-4"><h3 className="text-sm font-bold text-white">راهنمای معاملات دمو</h3><ol className="mt-3 list-decimal space-y-2 pr-5 text-xs leading-6 text-slate-300"><li>اتصال فقط‌خواندنی نوبیتکس را برقرار و حساب دمو را ایجاد کنید.</li><li>بودجه، مارجین هر موقعیت، ریسک هر معامله، زیان روزانه و سقف موقعیت‌های هم‌زمان را ذخیره کنید.</li><li>ربات فقط از تایم‌فریم‌های موتور تریدمون یعنی 5m، 15m، 30m و 1h استفاده می‌کند؛ 1m و 1d موقتاً قفل‌اند و 4h در موتور فعلی وجود ندارد.</li><li>فرصت‌ها را بررسی کنید؛ ربات حجم و مارجین را خودکار محاسبه می‌کند و سابقه سیگنال‌های بسته‌شده تریدمون را برای رتبه‌بندی همان نماد و تایم‌فریم نشان می‌دهد؛ این سابقه تضمین سود نیست.</li><li>در حالت نیمه‌خودکار، پیش‌نمایش حجم، زیان تا حد ضرر و هزینه‌ها را بررسی و ثبت را تأیید کنید؛ در حالت خودکار، ورود فقط با فعال‌سازی جداگانه و فعال‌بودن سرویس‌های پس‌زمینه سرور انجام می‌شود.</li><li>موقعیت‌ها را پایش و در صورت نیاز ببندید؛ سود و زیان دمو معادل نتیجه واقعی صرافی نیست.</li></ol></section>}
      {activeBotView === "guide" && guideSubtab === "main" && <section className="rounded-2xl border border-white/[0.08] bg-[#182a3b] p-4"><h3 className="text-sm font-bold text-white">راهنمای معاملات اصلی</h3><ol className="mt-3 list-decimal space-y-2 pr-5 text-xs leading-6 text-slate-300"><li>حساب نوبیتکس را متصل کنید تا موجودی و موقعیت‌ها نمایش داده شوند.</li><li>در تنظیمات معاملات اصلی، بودجه، ریسک، اهرم، نمادها و بازه‌های تحلیل را مشخص و ذخیره کنید؛ فقط 5m، 15m، 30m و 1h مجازند. 1m و 1d موقتاً قفل‌اند و 4h در موتور فعلی پشتیبانی نمی‌شود.</li><li>ربات فرصت‌های حساب اصلی را فقط برای بررسی و رتبه‌بندی نمایش می‌دهد؛ سابقه بسته‌شده تریدمون را ابتدا بر اساس همان نماد و تایم‌فریم تطبیق می‌دهد و نمونه و سطح تطبیق را نشان می‌دهد. این آمار تضمین سود یا مجوز سفارش نیست.</li><li>{mainGateStatus?.execution_authorized === true && mainGateStatus?.live_orders_enabled === true ? "ورود و بستن موقعیت اصلی پس از پیش‌بررسی و تأیید مستقیم شما انجام می‌شود؛ ورود خودکار بدون تأیید و برداشت وجه فعال نیست." : "تا وقتی مجوز اجرای سفارش قفل است، این بخش فقط اطلاعات حساب و تنظیمات را نمایش می‌دهد و سفارش واقعی ارسال نمی‌کند."} برداشت وجه و انتقال دارایی پشتیبانی نمی‌شود.</li><li>برای معاملات تعهدی، موجودی موردنیاز را شخصاً در پنل نوبیتکس به کیف‌پول تعهدی منتقل کنید؛ ربات انتقال وجه انجام نمی‌دهد.</li></ol><p className="mt-3 rounded-lg border border-amber-500/15 bg-amber-500/[0.05] p-3 text-xs leading-5 text-amber-100">{mainGateStatus?.execution_authorized === true && mainGateStatus?.live_orders_enabled === true ? "سفارش‌های اصلی فقط با تأیید دستی شما ارسال می‌شوند؛ وضعیت سفارش و موقعیت باید پس از اجرا با نوبیتکس تطبیق داده شود." : "سفارش واقعی تا فعال‌شدن مجوز اجرای حساب اصلی غیرفعال است. ذخیره تنظیمات به‌تنهایی این مجوز را تغییر نمی‌دهد."}</p></section>}
      <div id="bot-view-content" role="tabpanel" tabIndex={0} aria-labelledby={`bot-tab-${activeBotView}`}>
      {activeBotView === "guide" && guideSubtab === "general" && (
        <section className="space-y-4 rounded-2xl border border-white/[0.08] bg-[#182a3b] p-4 sm:p-5" aria-labelledby="bot-guide-title">
          <div>
            <h3 id="bot-guide-title" className="text-base font-black text-white">راهنمای استفاده از ربات معامله‌گر</h3>
            <p className="mt-1 text-xs leading-6 text-slate-400">این راهنما مسیر کار، مفهوم اعداد و محدودیت‌های حساب را توضیح می‌دهد. دمو شبیه‌سازی است؛ معاملات اصلی فقط در صورت فعال‌بودن مجوز اجرا و پس از تأیید دستی هر سفارش انجام می‌شوند.</p>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <article className="rounded-xl border border-white/[0.07] bg-[#0b1620] p-3">
              <h4 className="text-sm font-bold text-white">1. اتصال امن نوبیتکس</h4>
              <p className="mt-1 text-xs leading-6 text-slate-400">برای اتصال حساب اصلی، مجوزهای <bdi className="font-mono text-sky-200">READ</bdi> و <bdi className="font-mono text-sky-200">TRADE</bdi> را فعال کنید. مجوز برداشت لازم نیست. کلید خصوصی در مرورگر ذخیره نمی‌شود.</p>
            </article>
            <article className="rounded-xl border border-white/[0.07] bg-[#0b1620] p-3">
              <h4 className="text-sm font-bold text-white">2. ساخت حساب دمو</h4>
              <p className="mt-1 text-xs leading-6 text-slate-400">سرمایه ثابت یا درصدی از موجودی قابل استفاده کیف‌پول تعهدی را انتخاب کنید. این عدد دفتر شبیه‌سازی است؛ هیچ وجهی برداشت، منتقل یا در نوبیتکس رزرو نمی‌شود.</p>
            </article>
            <article className="rounded-xl border border-white/[0.07] bg-[#0b1620] p-3">
              <h4 className="text-sm font-bold text-white">3. تنظیم پایش بازار</h4>
              <p className="mt-1 text-xs leading-6 text-slate-400">نمادها، تایم‌فریم‌ها و جهت‌های مجاز را انتخاب و ذخیره کنید. انتخاب بیشتر، تعداد تحلیل‌ها و زمان اسکن را افزایش می‌دهد؛ فقط بازارهای تعهدی فعال و قابل نگاشت بررسی می‌شوند.</p>
            </article>
            <article className="rounded-xl border border-white/[0.07] bg-[#0b1620] p-3">
              <h4 className="text-sm font-bold text-white">4. سرمایه و مدیریت ریسک</h4>
              <p className="mt-1 text-xs leading-6 text-slate-400">بودجه معاملات از سرمایه اولیه حساب بیشتر نمی‌شود. وجه تضمین هر معامله می‌تواند مبلغ ثابت یا درصدی از بودجه باشد. ریسک هر معامله، زیان روزانه، سقف موقعیت‌های هم‌زمان، تعداد ورود روزانه و اهرم، محدودیت‌های مستقل‌اند.</p>
            </article>
            <article className="rounded-xl border border-white/[0.07] bg-[#0b1620] p-3">
              <h4 className="text-sm font-bold text-white">5. بررسی و ثبت موقعیت</h4>
              <p className="mt-1 text-xs leading-6 text-slate-400">«بررسی فرصت‌ها» فقط تحلیل می‌کند. در حالت نیمه‌خودکار، با انتخاب «ثبت موقعیت دمو» حجم و مارجین با داده تازه محاسبه و پس از نمایش مبلغ پیشنهادی و زیان تا حد ضرر، با تأیید شما ثبت می‌شود. در حالت خودکار، ورود بدون تأیید جداگانه فقط پس از فعال‌سازی صریح و فعال‌بودن سرویس‌های پس‌زمینه سرور انجام می‌شود. سرور پیش از هر ورود، تحلیل، موجودی، محدودیت‌ها و عمق سفارش را دوباره می‌سنجد.</p>
            </article>
            <article className="rounded-xl border border-white/[0.07] bg-[#0b1620] p-3">
              <h4 className="text-sm font-bold text-white">6. پیگیری سود و زیان</h4>
              <p className="mt-1 text-xs leading-6 text-slate-400">موقعیت‌ها و سود و زیان دمو شبیه‌سازی‌اند. برآورد خروج از دفتر سفارش تازه محاسبه می‌شود؛ در نبود داده معتبر نمایش داده نمی‌شود. کارمزد و لغزش تخمینی‌اند و هزینه تمدید لحاظ نمی‌شود. پس از بسته‌شدن، نتیجه با ثبت معاملات تطبیق داده می‌شود.</p>
            </article>
            <article className="rounded-xl border border-white/[0.07] bg-[#0b1620] p-3">
              <h4 className="text-sm font-bold text-white">7. ورود خودکار</h4>
              <p className="mt-1 text-xs leading-6 text-slate-400">ورود خودکار به‌طور پیش‌فرض خاموش است. برای اجرا باید آن را جداگانه در حساب دمو فعال کنید و هر دو مدیریت معاملات باز و ورود خودکار در سرور روشن باشند. صرفاً ذخیره گزینه بدون آماده‌بودن سرویس‌ها هیچ موقعیتی ثبت نمی‌کند. کلید خاموش‌کردن بالای تنظیمات، ورودهای جدید و ورود خودکار را متوقف می‌کند؛ مدیریت موقعیت‌های باز و اجرای حد ضرر و خروج ادامه می‌یابد. روشن‌کردن دوباره فقط ورود دستی را مجاز می‌کند و برای فعال‌سازی مجدد ورود خودکار باید آن را جداگانه انتخاب کنید. در حالت ورود خودکار، ثبت دستی تا زمان توقف ورود خودکار مسدود می‌شود و محدودیت‌های ریسک برقرار می‌مانند.</p>
            </article>
            <article className="rounded-xl border border-white/[0.07] bg-[#0b1620] p-3">
              <h4 className="text-sm font-bold text-white">8. بررسی سود و هزینه تمدید</h4>
              <p className="mt-1 text-xs leading-6 text-slate-400">سود محاسبه‌شده دوباره از ثبت معاملات دمو با سود ثبت‌شده مقایسه می‌شود. «تأیید شد» یعنی اختلاف در محدوده دقت محاسبات است؛ «نیازمند بررسی» یعنی اختلاف محاسبات باید بررسی شود؛ «اطلاعات کافی نیست» یعنی جزئیات لازم برای بررسی کامل نیست. این بررسی فقط هزینه‌های شبیه‌سازی‌شده را پوشش می‌دهد و رسید کارمزد واقعی صرافی نیست.</p>
              <p className="mt-1 text-xs leading-6 text-slate-400">نوبیتکس نرخ روزانه و مبلغ گزارش‌شده تمدید موقعیت را جداگانه ارائه می‌کند؛ این داده به‌تنهایی مبلغ کسرشده در هر نوبت را ثابت نمی‌کند. تا زمان تأیید مبلغ و مرجع تسویه، هزینه تمدید وارد سود و زیان قطعی نمی‌شود.</p>
            </article>
            <article className="rounded-xl border border-white/[0.07] bg-[#0b1620] p-3">
              <h4 className="text-sm font-bold text-white">9. معاملات اصلی</h4>
              <p className="mt-1 text-xs leading-6 text-slate-400">تنظیمات اصلی مستقل از دمو ذخیره می‌شوند. موجودی و موقعیت‌های واقعی نوبیتکس مستقیماً از صرافی دریافت می‌شوند؛ ورود و بستن موقعیت فقط در صورت فعال‌بودن مجوز اجرا و پس از تأیید دستی شما انجام می‌شود. برداشت وجه و انتقال دارایی پشتیبانی نمی‌شود.</p>
            </article>
          </div>
          <div className="rounded-xl border border-sky-400/15 bg-sky-400/[0.04] p-3">
            <h4 className="text-xs font-bold text-sky-100">واژه‌های مهم</h4>
            <ul className="mt-2 space-y-1 text-xs leading-6 text-slate-300">
              <li><b className="text-white">مارجین:</b> بخشی از سرمایه دمو که برای یک موقعیت کنار گذاشته می‌شود.</li>
              <li><b className="text-white">ریسک هر معامله:</b> زیان برآوردی تا حد ضرر؛ سقف وجه تضمین به‌تنهایی معیار ریسک نیست.</li>
              <li><b className="text-white">امتیاز رتبه‌بندی:</b> ابزار مرتب‌سازی فرصت‌هاست، نه احتمال موفقیت یا تضمین سود.</li>
            </ul>
          </div>
          <div className="rounded-xl border border-amber-400/15 bg-amber-400/[0.04] p-3">
            <h4 className="text-xs font-bold text-amber-100">اگر ثبت موقعیت انجام نشد</h4>
            <p className="mt-1 text-xs leading-6 text-amber-100/80">متن خطا را بخوانید: ممکن است سقف موقعیت‌های باز، بودجه تخصیص‌یافته، موجودی جاری، سقف زیان روزانه، وضعیت بازار یا عمق سفارش مانع ورود شده باشد. فقط خطاهای مربوط به کلید یا دریافت داده کیف‌پول نیازمند بررسی اتصال نوبیتکس‌اند.</p>
          </div>
          <p className="text-[11px] leading-5 text-slate-500">تمام نتایج دمو تخمینی‌اند و عملکرد گذشته یا خروجی موتور تحلیل، سود آینده را تضمین نمی‌کند.</p>
        </section>
      )}
      {activeBotView === "main" && (
        <section className="space-y-3 rounded-2xl border border-white/[0.08] bg-[#182a3b] p-3 sm:p-4" aria-labelledby="bot-main-locked-title">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-amber-500/20 bg-amber-500/[0.06] text-amber-200"><Wallet className="h-4 w-4" /></span>
              <div className="min-w-0">
                <h3 id="bot-main-locked-title" className="text-sm font-bold text-white">حساب اصلی نوبیتکس</h3>
                <p className="mt-0.5 text-[10px] text-slate-400">اطلاعات حساب و موقعیت‌های خارجی · بستن با تأیید</p>
              </div>
            </div>
            <span className={`rounded-md border px-2 py-1 text-[10px] font-bold ${connection?.connected ? "border-emerald-500/20 bg-emerald-500/10 text-emerald-300" : "border-amber-500/20 bg-amber-500/[0.06] text-amber-200"}`}>
              {connection?.connected ? "اتصال برقرار" : "اتصال برقرار نیست"}
            </span>
          </div>

          <section className="mt-3 overflow-hidden rounded-xl border border-[#d6ad60]/20 bg-[#0b1620] p-3 sm:p-4" aria-label="موجودی کیف‌پول تعهدی نوبیتکس">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div><h4 className="text-xs font-bold text-white">موجودی کیف‌پول تعهدی</h4><p className="mt-1 text-[10px] text-slate-400">حساب اصلی · اطلاعات دریافتی از نوبیتکس</p></div>
              <span className={walletTotalsUsdt?.margin_usdt_valuation_complete === "false" ? "rounded-md border border-amber-400/20 bg-amber-400/[0.06] px-2 py-1 text-[10px] text-amber-200" : "rounded-md border border-emerald-500/20 bg-emerald-500/[0.06] px-2 py-1 text-[10px] text-emerald-300"}>{walletTotalsUsdt?.margin_usdt_valuation_complete === "false" ? "ارزش‌گذاری ناقص" : walletTotals ? "دریافت‌شده" : "در انتظار دریافت"}</span>
            </div>
            <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-3">
              <div className="rounded-lg border border-[#d6ad60]/15 bg-black/15 p-3">
                <p className="text-[10px] text-slate-400">موجودی فعال تعهدی</p>
                <p className="mt-1 font-mono text-lg font-black tabular-nums text-[#e2c17e]" dir="ltr">{walletTotalsUsdt?.margin_active_usdt == null ? "—" : displayUsdtAmount(walletTotalsUsdt.margin_active_usdt) + " USDT"}</p>
                <p className="mt-1 font-mono text-[10px] text-slate-400" dir="ltr">{walletTotals?.margin_active == null ? "—" : displayAmount(String(walletTotals.margin_active),0) + " تومان"}</p>
              </div>
              <div className="rounded-lg border border-white/[0.06] bg-black/10 p-3">
                <p className="text-[10px] text-slate-400">موجودی کل تعهدی</p>
                <p className="mt-1 font-mono text-sm font-bold tabular-nums text-white" dir="ltr">{walletTotalsUsdt?.margin_usdt == null ? "—" : displayUsdtAmount(walletTotalsUsdt.margin_usdt) + " USDT"}</p>
                <p className="mt-1 font-mono text-[10px] text-slate-400" dir="ltr">{walletTotals?.margin == null ? "—" : displayAmount(String(walletTotals.margin),0) + " تومان"}</p>
              </div>
              <div className="rounded-lg border border-white/[0.06] bg-black/10 p-3">
                <p className="text-[10px] text-slate-400">موجودی مسدود</p>
                <p className="mt-1 font-mono text-sm font-bold tabular-nums text-white" dir="ltr">{walletTotalsUsdt?.margin_blocked_usdt == null ? "—" : displayUsdtAmount(walletTotalsUsdt.margin_blocked_usdt) + " USDT"}</p>
                <p className="mt-1 font-mono text-[10px] text-slate-400" dir="ltr">{walletTotals?.margin_blocked == null ? "—" : displayAmount(String(walletTotals.margin_blocked),0) + " تومان"}</p>
              </div>
            </div>
          </section>
          <div className="mt-3 rounded-xl border border-white/[0.07] bg-[#0b1822] p-3">
            <h4 className="text-xs font-bold text-white">موقعیت‌های منتسب به تریدمون</h4>
            <p className="mt-2 text-[10px] leading-5 text-slate-400">در این بخش فقط موقعیت‌هایی نمایش داده می‌شوند که با شناسه سفارش و سابقه اجرای قابل بررسی به تریدمون منتسب باشند. موقعیت‌های خارجی نوبیتکس در جدول جداگانه پایین صفحه قرار دارند.</p>
            <div className="mt-2 rounded-lg border border-dashed border-white/10 px-3 py-2 text-[11px] text-slate-500">موقعیت باز تأییدشده توسط تریدمون: 0</div>
          </div>
          <div className="rounded-xl border border-white/[0.07] bg-[#0b1822] p-3">
            <div className="mb-3 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <h4 className="text-xs font-bold text-white">موقعیت‌های باز ثبت‌شده در نوبیتکس (خارج از تریدمون)</h4>
              <div className="flex flex-wrap items-center gap-2">
                <div className="inline-flex rounded-lg border border-white/10 bg-[#09131d] p-1" role="group" aria-label="نحوه نمایش موقعیت‌ها">
                  <button type="button" aria-pressed={mainPositionDisplayMode === "cards"} onClick={() => setMainPositionDisplayMode("cards")} className={mainPositionDisplayMode === "cards" ? "rounded-md bg-[#c6a15b] px-3 py-1.5 text-[10px] font-bold text-[#111720]" : "rounded-md px-3 py-1.5 text-[10px] text-slate-400"}>کارت‌ها</button>
                  <button type="button" aria-pressed={mainPositionDisplayMode === "table"} onClick={() => setMainPositionDisplayMode("table")} className={mainPositionDisplayMode === "table" ? "rounded-md bg-[#c6a15b] px-3 py-1.5 text-[10px] font-bold text-[#111720]" : "rounded-md px-3 py-1.5 text-[10px] text-slate-400"}>جدول</button>
                </div>
                <Button type="button" variant="outline" onClick={() => void loadPositions()} disabled={!connection?.connected || walletLoading} className="h-8 border-white/10 px-2.5 text-[10px] text-slate-200">به‌روزرسانی</Button>
              </div>
            </div>
            <p className="mb-2 text-[10px] leading-5 text-slate-500">موقعیت‌های خارجی در عملکرد ربات محاسبه نمی‌شوند. بستن با قیمت تازه دفتر سفارش و تأیید شما انجام می‌شود.</p>
            {!connection?.connected ? (
              <p className="rounded-lg bg-[#101d2a] p-3 text-[11px] leading-5 text-slate-400">برای مشاهده موقعیت‌های واقعی، ابتدا اتصال نوبیتکس را برقرار کنید.</p>
            ) : positionsLoadError ? (
              <p className="rounded-lg bg-[#101d2a] p-3 text-[11px] leading-5 text-amber-200">دریافت موقعیت‌های نوبیتکس ناموفق بود؛ برای تلاش دوباره به‌روزرسانی را بزنید.</p>
            ) : !positionsLoaded ? (
              <p className="rounded-lg bg-[#101d2a] p-3 text-[11px] leading-5 text-slate-400">در حال دریافت موقعیت‌های نوبیتکس…</p>
            ) : positions.filter((item) => ["active", "open"].includes(String(item.status).toLowerCase())).length === 0 ? (
              <p className="rounded-lg border border-dashed border-white/10 p-3 text-[11px] leading-5 text-slate-400">در حال حاضر موقعیت تعهدی بازی در حساب نوبیتکس دریافت نشد.</p>
            ) : (
              <>
                {mainPositionDisplayMode === "cards" ? <div className="grid grid-cols-1 min-[390px]:grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5">
                  {sortedMainPositions.map((item) => (
                    <article key={item.id} className="min-w-0 rounded-lg border border-white/[0.07] bg-[#101d2a] p-2">
                      <div className="flex items-start justify-between gap-1">
                        <div className="min-w-0">
                          <b className="block truncate font-mono text-[11px] text-white" dir="ltr">{item.srcCurrency}/{item.dstCurrency}</b>
                          <span className="text-[9px] text-slate-500">خارجی · نوبیتکس</span>
                        </div>
                        <span className={["short", "sell"].includes(String(item.side).toLowerCase()) ? "shrink-0 rounded-md bg-rose-500/10 px-1.5 py-1 text-[9px] font-bold text-rose-300" : "shrink-0 rounded-md bg-emerald-500/10 px-1.5 py-1 text-[9px] font-bold text-emerald-300"}>{["short", "sell"].includes(String(item.side).toLowerCase()) ? "فروش" : "خرید"}</span>
                      </div>
                      <div className="mt-2 grid grid-cols-2 gap-1.5 text-[10px]">
                        <p className="min-w-0 rounded-lg bg-black/15 p-1.5 text-slate-500">وثیقه <b className="font-mono text-slate-200" dir="ltr">{displayCurrencyAmount(item.collateral, item.dstCurrency)} {String(item.dstCurrency || "").toUpperCase()}</b></p>
                        <p className="min-w-0 rounded-lg bg-black/15 p-1.5 text-slate-500">اهرم <b className="font-mono text-slate-200" dir="ltr">{item.leverage ?? "—"}x</b></p>
                        <p className="min-w-0 rounded-lg bg-black/15 p-1.5 text-slate-500"><span className="block">قیمت ورود</span><bdi className="mt-1 inline-flex max-w-full whitespace-nowrap font-mono font-semibold tabular-nums text-slate-200 [unicode-bidi:isolate]" dir="ltr">{displayExchangePrice(item.entryPrice)}</bdi></p>
                        <p className="min-w-0 rounded-lg bg-black/15 p-1.5 text-slate-500"><span className="block">قیمت بازار</span><bdi className="mt-1 inline-flex max-w-full whitespace-nowrap font-mono font-semibold tabular-nums text-slate-200 [unicode-bidi:isolate]" dir="ltr">{displayExchangePrice(item.markPrice)}</bdi></p>
                        <p className="col-span-2 min-w-0 rounded-lg bg-black/15 p-1.5 text-slate-500">سود/زیان اعلامی نوبیتکس <b className={`block mt-1 font-mono ${externalPositionPnlPercent(item) === null ? "text-slate-400" : externalPositionPnlPercent(item)! >= 0 ? "text-emerald-300" : "text-rose-300"}`} dir="ltr">{externalPositionPnlAmount(item) === null ? "مبلغ نامشخص" : `${formatExternalPnlAmount(externalPositionPnlAmount(item)!, item.dstCurrency)} ${String(item.dstCurrency || "").toUpperCase()}`} · {externalPositionPnlPercent(item) === null ? "درصد نامشخص" : `${externalPositionPnlPercent(item)! >= 0 ? "+" : ""}${externalPositionPnlPercent(item)!.toFixed(2)}%`}</b></p>
                        <p className="min-w-0 rounded-lg bg-black/15 p-1.5 text-slate-500"><span className="block">لیکوییدیشن</span><bdi className="mt-1 inline-flex max-w-full whitespace-nowrap font-mono font-semibold tabular-nums text-slate-200 [unicode-bidi:isolate]" dir="ltr">{displayExchangePrice(item.liquidationPrice)}</bdi></p>
                        <p className="min-w-0 rounded-lg bg-black/15 p-1.5 text-slate-500">نسبت مارجین <b className="font-mono text-slate-200" dir="ltr">{item.marginRatio ?? "—"}</b></p>
                      </div>
                                            <details className="mt-2 rounded-lg border border-white/[0.06] px-2.5 py-2">
                        <summary className="cursor-pointer text-[10px] text-slate-400">زمان و هزینه تمدید</summary>
                        <div className="mt-2 grid grid-cols-2 gap-2 text-[10px] text-slate-400">
                          <p>شروع: <b className="font-mono text-slate-200" dir="ltr">{item.openedAt ? new Date(item.openedAt).toLocaleString("fa-IR-u-nu-latn") : "—"}</b></p>
                          <p>انقضا: <b className="font-mono text-slate-200" dir="ltr">{item.expirationDate ? new Date(item.expirationDate).toLocaleString("fa-IR-u-nu-latn") : "—"}</b></p>
                          <p>هزینه تمدید: <b className="font-mono text-slate-200" dir="ltr">{displayCurrencyAmount(item.extensionFee, item.dstCurrency)} {String(item.dstCurrency || "").toUpperCase()}</b></p>
                        </div>
                      </details>
                      <Button type="button" variant="outline" onClick={() => void openExternalPositionClose(item)} className="mt-2 h-8 w-full border-rose-400/20 bg-rose-500/[0.05] px-2 text-[10px] font-bold text-rose-200 hover:bg-rose-500/10">بررسی شرایط بستن</Button>
                    </article>
                  ))}
                </div> : null}
                {mainPositionDisplayMode === "table" ? <div className="main-positions-table max-w-full overflow-x-auto rounded-lg border border-white/[0.07]">
                  <table className="w-full min-w-[1480px] table-auto border-collapse text-right text-[11px]">
                    <thead className="bg-[#0b1823] text-slate-400">
                      <tr>
                        <th className="whitespace-nowrap px-3 py-3">منبع</th><th className="whitespace-nowrap px-3 py-3">شناسه</th>
                        {([
                          ["symbol", "نماد"], ["side", "جهت"], ["collateral", "وثیقه"], ["leverage", "اهرم"],
                          ["liquidationPrice", "قیمت لیکوییدیشن"],
                        ] as const).map(([key, label]) => (
                          <th key={key} className="whitespace-nowrap px-3 py-3">
                            <button type="button" onClick={() => toggleMainPositionSort(key)} className="inline-flex items-center gap-1 hover:text-white">
                              {label}{mainPositionSort.key === key ? (mainPositionSort.direction === "asc" ? " ↑" : " ↓") : ""}
                            </button>
                          </th>
                        ))}
                        <th className="whitespace-nowrap px-3 py-3">قیمت ورود</th>
                        <th className="whitespace-nowrap px-3 py-3">قیمت بازار</th>
                        <th className="whitespace-nowrap px-3 py-3">سود/زیان محقق‌نشده اعلامی نوبیتکس</th>
                        <th className="whitespace-nowrap px-3 py-3">نسبت مارجین</th>
                        <th className="whitespace-nowrap px-3 py-3">زمان شروع</th>
                        <th className="whitespace-nowrap px-3 py-3">زمان انقضا</th>
                        <th className="whitespace-nowrap px-3 py-3">هزینه تمدید</th><th className="whitespace-nowrap px-3 py-3">عملیات</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sortedMainPositions.map((item) => (
                        <tr key={item.id} className={`border-t text-slate-200 ${(externalPositionPnlAmount(item) ?? 0) > 0 ? "border-emerald-400/10 bg-emerald-500/[0.035] hover:bg-emerald-500/[0.06]" : (externalPositionPnlAmount(item) ?? 0) < 0 ? "border-rose-400/10 bg-rose-500/[0.035] hover:bg-rose-500/[0.06]" : "border-white/[0.05] hover:bg-white/[0.025]"}`}>
                          <td className="whitespace-nowrap px-3 py-3 text-slate-400">نوبیتکس · خارجی</td><td className="whitespace-nowrap px-3 py-3 font-mono" dir="ltr">{item.id}</td>
                          <td className="whitespace-nowrap px-3 py-3 font-mono font-bold" dir="ltr">{item.srcCurrency}/{item.dstCurrency}</td>
                          <td className="whitespace-nowrap px-3 py-3">{["short", "sell"].includes(String(item.side).toLowerCase()) ? "فروش" : "خرید"}</td>
                          <td className="whitespace-nowrap px-3 py-3 font-mono" dir="ltr">{displayCurrencyAmount(item.collateral, item.dstCurrency)} {String(item.dstCurrency || "").toUpperCase()}</td>
                          <td className="whitespace-nowrap px-3 py-3 font-mono" dir="ltr">{item.leverage ?? "—"}x</td>
                          <td className="whitespace-nowrap px-3 py-3"><bdi className="inline-flex whitespace-nowrap font-mono tabular-nums text-slate-200 [unicode-bidi:isolate]" dir="ltr">{displayExchangePrice(item.liquidationPrice)}</bdi></td>
                                                    <td className="whitespace-nowrap px-3 py-3"><bdi className="inline-flex whitespace-nowrap font-mono tabular-nums text-slate-200 [unicode-bidi:isolate]" dir="ltr">{displayExchangePrice(item.entryPrice)}</bdi></td>
                          <td className="whitespace-nowrap px-3 py-3"><bdi className="inline-flex whitespace-nowrap font-mono font-semibold tabular-nums text-slate-200 [unicode-bidi:isolate]" dir="ltr">{displayExchangePrice(item.markPrice)}</bdi></td>
                          <td className={`whitespace-nowrap px-3 py-3 font-mono font-bold ${externalPositionPnlPercent(item) === null ? "text-slate-400" : externalPositionPnlPercent(item)! >= 0 ? "text-emerald-300" : "text-rose-300"}`}><span className="inline-flex min-w-max items-baseline gap-1 whitespace-nowrap [unicode-bidi:isolate]" dir="ltr"><bdi>{externalPositionPnlAmount(item) === null ? "—" : `${formatExternalPnlAmount(externalPositionPnlAmount(item)!, item.dstCurrency)} ${String(item.dstCurrency || "").toUpperCase()}`}</bdi><bdi>· {externalPositionPnlPercent(item) === null ? "—" : `${externalPositionPnlPercent(item)! >= 0 ? "+" : ""}${externalPositionPnlPercent(item)!.toFixed(2)}%`}</bdi></span></td>
                          <td className="whitespace-nowrap px-3 py-3 font-mono" dir="ltr">{item.marginRatio ?? "—"}</td>
                          <td className="whitespace-nowrap px-3 py-3 font-mono" dir="ltr">{item.openedAt ? new Date(item.openedAt).toLocaleString("fa-IR-u-nu-latn") : "—"}</td>
                          <td className="whitespace-nowrap px-3 py-3 font-mono" dir="ltr">{item.expirationDate ? new Date(item.expirationDate).toLocaleString("fa-IR-u-nu-latn") : "—"}</td>
                          <td className="whitespace-nowrap px-3 py-3 font-mono" dir="ltr">{displayCurrencyAmount(item.extensionFee, item.dstCurrency)} {String(item.dstCurrency || "").toUpperCase()}</td><td className="whitespace-nowrap px-3 py-2"><Button type="button" variant="outline" onClick={() => void openExternalPositionClose(item)} className="h-8 border-rose-400/20 bg-rose-500/[0.05] px-2.5 text-[10px] font-bold text-rose-200 hover:bg-rose-500/10">بستن موقعیت</Button></td>
                          
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div> : null}
              </>
            )}
            {positionsHasNext ? <p className="mt-2 rounded-lg border border-amber-400/15 bg-amber-400/[0.04] p-2 text-[10px] leading-5 text-amber-200">بیش از 500 موقعیت باز در حساب شناسایی شده است؛ برای کنترل بار API، فعلاً 500 مورد اول نمایش داده می‌شود.</p> : null}
          </div>


                    <div id="bot-main-opportunities" className="mt-3 rounded-xl border border-[#d6ad60]/15 bg-[#0b1822] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div><h4 className="text-xs font-bold text-white">فرصت‌های حساب اصلی</h4><p className="mt-1 text-[10px] leading-5 text-slate-400">تحلیل مستقل از دمو؛ این مرحله فقط فرصت‌ها را رتبه‌بندی می‌کند و هنوز سفارش یا پیش‌مجوز معامله‌ای ایجاد نمی‌کند.</p></div>
              <button type="button" onClick={() => void loadMainOpportunities()} disabled={mainOpportunityLoading} className="inline-flex h-9 items-center gap-2 rounded-lg bg-[#c6a15b] px-3 text-xs font-bold text-[#111720] disabled:opacity-50">
                {mainOpportunityLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                بررسی فرصت‌ها
              </button>
            </div>
            {mainOpportunities ? <>
              <div className="mt-3 grid grid-cols-3 gap-2 text-center">
                <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-[10px] text-slate-400">فرصت معتبر</p><p className="mt-1 font-mono text-sm text-emerald-300">{mainOpportunities.screenable_count}</p></div>
                <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-[10px] text-slate-400">مسدود / ردشده</p><p className="mt-1 font-mono text-sm text-amber-200">{mainOpportunities.blocked_count}</p></div>
                <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-[10px] text-slate-400">نمادهای بررسی‌شده</p><p className="mt-1 font-mono text-sm text-white">{mainOpportunities.analysis_configuration.symbols.length}</p></div>
              </div>
              {mainOpportunities.ranked_candidates.length ? <div className="mt-3 space-y-2">
                {mainOpportunities.ranked_candidates.slice(0, 5).map((item) => <div key={`${item.market_symbol}-${item.timeframe}-${item.direction}`} className="rounded-lg border border-emerald-500/10 bg-emerald-500/[0.025] p-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <b className="font-mono text-xs text-white" dir="ltr">{item.market_symbol}</b>
                    <span className="text-[10px] text-slate-400">{formatBotTimeframe(item.timeframe)} · {item.direction === "long" ? "خرید" : "فروش"}</span>
                    <span className="text-[10px] text-emerald-300">رتبه {item.screening_score ?? "—"}/100</span>
                  </div>
                  <div className="mt-2 grid grid-cols-2 gap-2 text-[10px] sm:grid-cols-4">
                    <span className="text-slate-400">قیمت تحلیل: <b className="font-mono text-white" dir="ltr">{item.entry_price ?? item.price ?? "—"}</b></span>
                    <span className="text-slate-400">حد ضرر: <b className="font-mono text-rose-200" dir="ltr">{item.stop_loss ?? "—"}</b></span>
                    <span className="text-slate-400">هدف: <b className="font-mono text-emerald-200" dir="ltr">{item.take_profit ?? "—"}</b></span>
                    <span className="text-slate-400">R/R خالص: <b className="font-mono text-white" dir="ltr">{item.rr_net ?? "—"}</b></span>
                  </div>
                  <p className="mt-2 text-[10px] text-slate-400">سقف مجاز این بازار در نوبیتکس: <b className="font-mono text-white" dir="ltr">{item.market_max_leverage ?? "نامشخص"}×</b> · سقف تنظیمات ریسک: <b className="font-mono text-white" dir="ltr">{mainOpportunities.analysis_configuration.max_leverage}×</b></p>
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                    <p className="text-[9px] leading-5 text-slate-400">این بررسی فقط خواندنی است و هیچ سفارشی ثبت نمی‌کند.</p>
                    <button type="button" onClick={() => void preflightMainOpportunity(item)} disabled={!mainSettingsConfigured || mainPreflightLoadingKey !== null} className="rounded-lg border border-[#d6ad60]/25 bg-[#d6ad60]/[0.08] px-3 py-2 text-[10px] font-semibold text-[#e2c17e] disabled:opacity-40">
                      {mainPreflightLoadingKey === `${item.market_symbol}-${item.timeframe}-${item.direction}` ? "در حال محاسبه…" : "محاسبه حجم و سود/زیان"}
                    </button>
                    <button
                      type="button"
                      onClick={() => void openMainDryRunPreview(item)}
                      className="mt-2 rounded-lg border border-[#d6ad60]/40 bg-[#d6ad60]/10 px-2.5 py-1 text-[10px] font-semibold text-[#e2c17e] transition-colors hover:bg-[#d6ad60]/15"
                    >
                      بررسی و ثبت دستی
                    </button>
                  </div>
                  {!mainSettingsConfigured && <p className="mt-1 text-[9px] text-amber-200/80">برای محاسبه حجم و ریسک، ابتدا تنظیمات حساب اصلی را ذخیره کنید.</p>}
                  {mainPreflightResults[`${item.market_symbol}-${item.timeframe}-${item.direction}`] ? (() => {
                    const result = mainPreflightResults[`${item.market_symbol}-${item.timeframe}-${item.direction}`];
                    return <div className="mt-2 rounded-lg border border-white/[0.07] bg-black/20 p-2">
                      <div className="flex items-center justify-between gap-2">
                        <b className={`text-[10px] ${result.account_preflight.account_preflight_passed ? "text-emerald-300" : "text-amber-200"}`}>{result.account_preflight.account_preflight_passed ? "کنترل اولیه حساب موفق" : "کنترل اولیه حساب ناموفق"}</b>
                        <span className="text-[9px] text-slate-500">اهرم {result.account_preflight.requested_leverage}×</span>
                      </div>
                      <div className="mt-2 grid grid-cols-2 gap-2 text-[9px] sm:grid-cols-5">
                        <span className="text-slate-400">وجه تضمین آزاد: <b className="font-mono text-white" dir="ltr">{displayUsdtAmount(result.account_preflight.free_margin_usdt)} USDT</b></span>
                        <span className="text-slate-400">سقف وجه تضمین: <b className="font-mono text-white" dir="ltr">{displayUsdtAmount(result.account_preflight.max_margin_for_next_trade_usdt)} USDT</b></span>
                        <span className="text-slate-400">پوزیشن: <b className="font-mono text-white" dir="ltr">{result.account_preflight.open_positions}/{result.account_preflight.max_concurrent_positions}</b></span>
                        <span className="text-slate-400">سقف وکالت: <b className="font-mono text-white" dir="ltr">{result.account_preflight.delegation_limit} {result.account_preflight.delegation_limit_unit}</b></span>
                        <span className="text-slate-400">حداکثر اهرم بازار: <b className="font-mono text-white" dir="ltr">{result.account_preflight.market_max_leverage}×</b></span>
                      </div>
                      <div className="mt-3 rounded-lg border border-[#d6ad60]/15 bg-[#d6ad60]/[0.04] p-2">
                        <p className="text-[10px] font-bold text-[#e2c17e]">برآورد حجم و ریسک</p>
                        <div className="mt-2 grid grid-cols-2 gap-2 text-[9px] sm:grid-cols-4">
                          <span className="text-slate-400">حجم: <b className="font-mono text-white" dir="ltr">{result.risk_preview.quantity} {result.risk_preview.quantity_currency}</b></span>
                          <span className="text-slate-400">وجه تضمین موردنیاز: <b className="font-mono text-white" dir="ltr">{displayUsdtAmount(result.risk_preview.margin_required_usdt)} USDT</b></span>
                          <span className="text-slate-400">بودجه ریسک: <b className="font-mono text-white" dir="ltr">{displayUsdtAmount(result.risk_preview.risk_budget_usdt)} USDT</b></span>
                          <span className="text-slate-400">زیان تخمینی حدضرر: <b className="font-mono text-rose-200" dir="ltr">{displayUsdtAmount(result.risk_preview.estimated_stop_loss_usdt)} USDT</b></span>
                          <span className="text-slate-400">مصرف بودجه ریسک: <b className="font-mono text-white" dir="ltr">{result.risk_preview.estimated_risk_budget_utilization_pct}%</b></span>
                          <span className="text-slate-400">زیان نسبت به مارجین: <b className="font-mono text-rose-200" dir="ltr">{result.risk_preview.estimated_stop_loss_margin_pct}%</b></span>
                          <span className="text-slate-400">کارمزد ورود: <b className="font-mono text-white" dir="ltr">{displayUsdtAmount(result.risk_preview.estimated_entry_fee_usdt)} USDT</b></span>
                          <span className="text-slate-400">کارمزد خروج: <b className="font-mono text-white" dir="ltr">{displayUsdtAmount(result.risk_preview.estimated_stop_exit_fee_usdt)} USDT</b></span>
                          <span className="text-slate-400">میانگین اجرای ورود: <b className="font-mono text-white" dir="ltr">{result.risk_preview.entry_average_fill_price}</b></span>
                          <span className="text-slate-400">لغزش واقعی ورود: <b className={`font-mono ${result.risk_preview.entry_slippage_exceeds_setting ? "text-amber-200" : "text-white"}`} dir="ltr">{(Number(result.risk_preview.observed_entry_slippage_rate) * 100).toFixed(4)}%</b></span>
                          <span className="text-slate-400">اسپرد دفتر سفارش: <b className="font-mono text-white" dir="ltr">{result.risk_preview.orderbook_spread_pct}%</b></span>
                          <span className="text-slate-400">عمق قابل‌مشاهده: <b className="font-mono text-white" dir="ltr">{result.risk_preview.visible_depth_quantity} {result.risk_preview.quantity_currency}</b></span>
                          <span className="text-slate-400">سقف مصرف عمق: <b className="font-mono text-white" dir="ltr">{result.risk_preview.max_visible_depth_utilization_pct}%</b></span>
                        </div>
                        <div className="mt-3 space-y-1">
                          {result.risk_preview.take_profit_estimates.map((target) => <div key={target.label} className="flex items-center justify-between gap-2 rounded-md bg-black/20 px-2 py-1.5 text-[9px]">
                            <span className="font-semibold text-slate-300">{target.label} · <bdi dir="ltr" className="font-mono">{target.target_price}</bdi></span>
                            <span className={`font-mono ${Number(target.estimated_net_pnl_usdt) >= 0 ? "text-emerald-300" : "text-rose-300"}`} dir="ltr">{displayUsdtPnl(target.estimated_net_pnl_usdt)} USDT</span>
                            <span className={`font-mono ${Number(target.estimated_net_return_on_margin_pct) >= 0 ? "text-slate-400" : "text-rose-300"}`} dir="ltr">{target.estimated_net_return_on_margin_pct}% مارجین</span>
                          </div>)}
                        </div>
                      </div>
                      {result.risk_preview.depth_limited && <p className="mt-2 text-[9px] text-amber-200">حجم معامله به مقدار قابل‌مشاهده در دفتر سفارش محدود شده است.</p>}
                      {result.risk_preview.entry_slippage_exceeds_setting && <p className="mt-1 text-[9px] text-amber-200">لغزش مشاهده‌شده از فرض تنظیمات بیشتر بود؛ حجم بر اساس لغزش واقعی‌تر دوباره محدود شده است.</p>}
                      <p className="mt-2 text-[9px] text-slate-500">زمان محاسبه: {result.preview_at ? new Date(result.preview_at).toLocaleTimeString("fa-IR-u-nu-latn") : "—"} · کارمزد تمدید روزانه بازار: {result.market_daily_position_fee_rate == null ? "نامشخص" : `${(Number(result.market_daily_position_fee_rate) * 100).toFixed(4)}% در روز`}؛ این هزینه و funding از سود خالص اهداف کسر نشده‌اند، چون مدت نگهداری مشخص نیست. دفتر سفارش خروج در حدضرر، دقت حجم صرافی و زیان تحقق‌یافته روزانه نیز هنوز کنترل نشده‌اند؛ این برآورد مجوز سفارش نیست.</p>
                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                        <p className="text-[9px] text-slate-500">ذخیره فقط یک برگه بررسی غیرقابل‌اجراست؛ تأیید سفارش و ارسال واقعی در دسترس نیست.</p>
                        <Button
                          type="button"
                          onClick={() => void prepareMainOrderReview(item)}
                          disabled={!result.account_preflight.account_preflight_passed || !result.risk_preview.entry_depth_checked || mainOrderReviewSavingKey !== null}
                          className="h-8 bg-[#d6ad60] px-3 text-[10px] font-bold text-[#101827] hover:bg-[#e2c17e] disabled:opacity-40"
                        >
                          {mainOrderReviewSavingKey === (item.market_symbol + "-" + item.timeframe + "-" + item.direction) ? "در حال ذخیره…" : "ذخیره برگه بررسی"}
                        </Button>
                      </div>
                      {mainOrderReviewDrafts[item.market_symbol + "-" + item.timeframe + "-" + item.direction] && (
                        <p className="mt-2 text-[9px] text-emerald-200">
                          برگه بررسی #{mainOrderReviewDrafts[item.market_symbol + "-" + item.timeframe + "-" + item.direction].order_id} ذخیره شده است؛ وضعیت: فقط بررسی، بدون تأیید و بدون سفارش.
                        </p>
                      )}
                    </div>;
                  })() : null}
                </div>)}
              </div> : <p className="mt-3 text-xs text-slate-400">در این اسکن فرصت واجد شرایطی پیدا نشد.</p>}
              {mainOpportunities.analysis_errors.length > 0 && <p className="mt-2 text-[10px] text-amber-200">تحلیل ناموفق: {mainOpportunities.analysis_errors.map((item) => item.symbol).join("، ")}</p>}
              <p className="mt-2 text-[9px] text-slate-500">آخرین بررسی: {mainOpportunities.scan_at ? new Date(mainOpportunities.scan_at).toLocaleString("fa-IR-u-nu-latn") : "—"} · امتیاز رتبه‌بندی احتمال موفقیت یا تضمین سود نیست.</p>
            </> : <p className="mt-3 text-xs text-slate-400">برای تحلیل فرصت‌های بازار بر اساس تنظیمات اصلی، دکمه بررسی فرصت‌ها را بزنید.</p>}
          </div>

          <div className="grid gap-2 sm:grid-cols-2">
            <div className="rounded-xl border border-amber-500/15 bg-amber-500/[0.04] p-3">
              <div className="flex items-center justify-between gap-2">
                <h4 className="text-xs font-bold text-amber-100">ثبت سفارش آزمایشی دستی</h4>
                <span className="rounded-md border border-amber-400/20 px-2 py-1 text-[9px] font-bold text-amber-200">فعلاً قفل</span>
              </div>
              <p className="mt-2 text-[10px] leading-5 text-slate-300">پیش از هرگونه فعال‌سازی آینده، مسیر ثبت و لغو سفارش، حفاظت حد ضرر، سقف مبلغ و تأیید مستقیم شما باید جداگانه آماده و آزموده شوند. فعلاً هیچ سفارشی ارسال نمی‌شود.</p>
              <Button type="button" disabled className="mt-2 h-9 w-full cursor-not-allowed bg-white/[0.06] text-[10px] text-slate-500">ثبت سفارش آزمایشی · غیرفعال</Button>
            </div>
            <div className="rounded-xl border border-white/[0.07] bg-[#0b1822] p-3">
              <h4 className="text-xs font-bold text-white">آماده‌سازی کیف‌پول تعهدی</h4>
              <p className="mt-2 text-[10px] leading-5 text-slate-400">پیش از استفاده از معاملات تعهدی، موجودی موردنیاز را شخصاً در پنل نوبیتکس به کیف‌پول تعهدی منتقل کنید. تریدمون هیچ جابه‌جایی بین کیف‌پول‌ها انجام نمی‌دهد.</p>
              <a href="https://nobitex.ir" target="_blank" rel="noreferrer" className="mt-2 inline-flex h-9 items-center rounded-lg border border-white/10 px-3 text-[10px] font-semibold text-slate-200">ورود به پنل نوبیتکس</a>
            </div>
          </div>
          <p className="text-[10px] leading-5 text-slate-500">خواندن موجودی و موقعیت‌ها مستقل از مسیر اجرای نیمه‌خودکار است. ثبت و بستن سفارش فقط با مجوز اجرا، پیش‌بررسی تازه و تأیید مستقیم شما انجام می‌شود؛ برداشت و انتقال وجه غیرفعال‌اند.</p>
        <div className="rounded-2xl border border-white/[0.08] bg-[#101d2a] p-3 sm:p-4">
            <h4 className="text-xs font-bold text-white">سفارشات باز نوبیتکس</h4>
            {mainOpenOrders.length === 0 ? (
              <p className="mt-2 text-xs text-slate-400">سفارش بازی در نوبیتکس ثبت نشده است.</p>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-right text-xs">
                  <thead className="border-b border-white/[0.08] text-[10px] text-slate-400">
                    <tr>
                      <th className="py-2 pl-2 font-medium">نماد</th>
                      <th className="py-2 px-2 font-medium">سمت</th>
                      <th className="py-2 px-2 font-medium">نوع</th>
                      <th className="py-2 px-2 font-medium">قیمت</th>
                      <th className="py-2 px-2 font-medium">حجم</th>
                      <th className="py-2 px-2 font-medium">انجام‌شده</th>
                      <th className="py-2 px-2 font-medium">وضعیت</th>
                      <th className="py-2 pr-2 font-medium">منبع</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.05]">
                    {mainOpenOrders.map((order, idx) => {
                      const sideMeta = formatNobitexOrderSide(order.side);
                      const isBotOco = isBotOcoOrder(order as Record<string, unknown>);
                      return (
                        <tr key={String(order.order_id ?? idx)}>
                          <td className="py-2 pl-2 font-mono tabular-nums text-white" dir="ltr">{formatNobitexSymbol(order.symbol)}</td>
                          <td className="py-2 px-2">
                            <span className={"inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-medium whitespace-nowrap " + sideMeta.cls}>
                              {sideMeta.label}
                            </span>
                          </td>
                          <td className="py-2 px-2 text-slate-300 whitespace-nowrap">{formatNobitexOrderType(order.type)}</td>
                          <td className="py-2 px-2 font-mono tabular-nums text-slate-200" dir="ltr">{formatOrderPrice(order.price)}</td>
                          <td className="py-2 px-2 font-mono tabular-nums text-slate-200" dir="ltr">{order.amount ?? "-"}</td>
                          <td className="py-2 px-2 font-mono tabular-nums text-slate-200" dir="ltr">{order.matched_amount ?? "-"}</td>
                          <td className="py-2 px-2 text-slate-300 whitespace-nowrap">{formatNobitexOrderStatus(order.status)}</td>
                          <td className="py-2 pr-2">
                            {isBotOco ? (
                              <span className="inline-flex items-center rounded-full border border-[#d6ad60]/40 bg-[#d6ad60]/15 px-2 py-0.5 text-[10px] font-semibold text-[#e6c47e] whitespace-nowrap">
                                ربات · OCO
                              </span>
                            ) : (
                              <span className="inline-flex items-center rounded-full border border-slate-500/30 bg-slate-500/10 px-2 py-0.5 text-[10px] font-medium text-slate-300 whitespace-nowrap">
                                دستی
                              </span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>
      )}
      {activeBotView === "settings" && activeAccountMode === "paper" && !paperSession && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-sky-400/15 bg-sky-400/[0.04] p-3">
          <p className="text-xs leading-6 text-sky-100">برای دسترسی به تنظیمات پیشرفته، ابتدا یک حساب دمو بسازید. پس از ساخت حساب، تنظیمات ریسک و هزینه در همین تب نمایش داده می‌شوند.</p>
          <Button type="button" onClick={() => setActiveBotView("trading")} className="h-8 bg-[#c6a15b] px-3 text-xs font-bold text-[#101827]">ساخت حساب دمو</Button>
        </div>
      )}
        {activeBotView === "settings" && (<div data-bot-section="settings-save" className="lg:col-span-2 sticky top-20 z-20 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/[0.08] bg-[#101d2a]/95 p-3 shadow-lg backdrop-blur">
  <div className="min-w-0">
    <p className="text-xs font-bold text-white">ذخیره یک‌جای تنظیمات</p>
    
  </div>
  <Button type="button" onClick={() => void saveAllBotSettings()} disabled={settingsSaving || paperRiskSaving || paperExecutionCostSaving || !settingsDirty || !paperSession || paperSession.status !== "active" || (opportunitySave !== null && !opportunitySave.valid) || (paperRiskDraft.risk_profile === "high_leverage" && !paperRiskDraft.risk_acknowledged) || normalizeRatePercent(paperExecutionCostDraft.fee_pct, 10) === null || normalizeRatePercent(paperExecutionCostDraft.exit_slippage_pct, 5) === null} className="h-10 bg-[#d6ad60] px-5 text-xs font-bold text-[#111720] hover:bg-[#e2c17e]">
    {settingsSaving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
    ذخیره همه تنظیمات
  </Button>
  <Button type="button" variant="outline" onClick={discardAllBotSettings} disabled={settingsSaving || !settingsDirty} className="h-10 border-white/10 px-4 text-xs text-slate-200">انصراف از تغییرات</Button>
</div>
)}<section data-bot-section="preferences" data-bot-settings="true" className="order-2 lg:col-span-2 mt-3 overflow-hidden rounded-2xl border border-white/[0.08] bg-[#101d2a]">
          <div className="border-b border-white/[0.06] p-4">
            <h3 className="text-sm font-bold text-white">موتور تحلیل و انتخاب نمادها</h3>
            <p className="mt-1 text-[11px] leading-5 text-slate-400">نمادها، تایم‌فریم‌ها و جهت‌های مجاز برای بررسی فرصت‌ها.</p>
          </div>
          <div className="p-3"><NobitexOpportunityPreferences sessionId={paperSession?.status === "active" ? paperSession.id : null} onRegisterSave={registerOpportunitySave} /></div>
        </section>
      </div>

      <div data-bot-section="paper-engine" className="order-1 rounded-2xl border border-white/[0.08] bg-[#101d2a] p-3 sm:p-4">
        <div data-bot-section="paper-engine-heading" className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 id="bot-paper" className="text-sm font-bold text-white">حساب دمو</h3>
            <p className="mt-1 text-xs leading-5 text-slate-400">سرمایه فرضی به USDT؛ بدون سفارش واقعی و بدون انتقال وجه.</p>
          </div>
          <span className="rounded-full border border-sky-400/20 bg-sky-400/10 px-2 py-1 text-[11px] font-bold text-sky-300">بدون پول واقعی</span>
        </div>
        <div data-bot-section="setup-guide" className="mt-3 rounded-xl border border-sky-400/15 bg-sky-400/[0.035] p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-xs font-bold text-sky-100">شروع سریع؛ فقط 3 قدم</p>
              <p className="mt-1 text-[11px] leading-5 text-slate-400">برای شروع لازم نیست با تنظیمات پیچیده آشنا باشید. ابتدا اتصال امن، سپس حساب دمو و در پایان تنظیم هزینه و ریسک.</p>
            </div>
            <span className="rounded-full border border-white/[0.08] px-2 py-1 text-[11px] text-slate-400">راهنمای مبتدی</span>
          </div>
          <div className="mt-3 grid gap-2 sm:grid-cols-3">
            <div className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-[#09131d]/70 p-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${connection?.connected ? "bg-emerald-500/15 text-emerald-300" : "bg-white/[0.07] text-slate-300"}`}>{connection?.connected ? <CheckCircle2 className="h-3.5 w-3.5" /> : "1"}</span>
              <div className="min-w-0"><p className="text-xs font-bold text-white">اتصال امن نوبیتکس</p><p className="mt-1 text-[11px] leading-4 text-slate-400">{connection?.connected ? "اتصال امن برای خواندن موجودی، موقعیت‌ها و محدودیت‌های بازار برقرار است." : "اتصال نوبیتکس برای دریافت اطلاعات حساب و بررسی محدودیت‌های بازار استفاده می‌شود."}</p></div>
            </div>
            <div className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-[#09131d]/70 p-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${paperSession ? "bg-emerald-500/15 text-emerald-300" : "bg-white/[0.07] text-slate-300"}`}>{paperSession ? <CheckCircle2 className="h-3.5 w-3.5" /> : "2"}</span>
              <div className="min-w-0"><p className="text-xs font-bold text-white">ساخت حساب دمو</p><p className="mt-1 text-[11px] leading-4 text-slate-400">{paperSession ? "حساب دمو شما آماده است." : "سرمایه دمو را تعیین کنید؛ پول واقعی جابه‌جا نمی‌شود."}</p></div>
            </div>
            <div className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-[#09131d]/70 p-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${paperExecutionCosts && paperRiskSettings ? "bg-emerald-500/15 text-emerald-300" : "bg-white/[0.07] text-slate-300"}`}>{paperExecutionCosts && paperRiskSettings ? <CheckCircle2 className="h-3.5 w-3.5" /> : "3"}</span>
              <div className="min-w-0"><p className="text-xs font-bold text-white">هزینه و حد ریسک</p><p className="mt-1 text-[11px] leading-4 text-slate-400">{paperExecutionCosts && paperRiskSettings ? "فرض هزینه و محدودیت ریسک ذخیره شده است." : "تنظیمات اولیه را یک‌بار ذخیره کنید؛ در صورت نیاز می‌توانید بعداً جزئیات را تغییر دهید."}</p></div>
            </div>
          </div>
          <p className="mt-2 text-[11px] leading-5 text-slate-400">مقادیر اولیه با محدودیت‌های محافظه‌کارانه تنظیم شده‌اند. ورود خودکار خاموش است و هر موقعیت فقط با تأیید شما ثبت می‌شود.</p>
        </div>
        {paperLoading && !paperSession ? (
          <div className="mt-4 flex min-h-16 items-center justify-center"><Loader2 className="h-5 w-5 animate-spin text-[#d6ad60]" /></div>
        ) : !paperSession ? (
          <div data-bot-section="session-setup" className="mt-4 rounded-xl border border-white/[0.08] bg-[#182a3b] p-3">
            <p className="text-xs leading-6 text-slate-300">برای ساخت حساب دمو، سرمایه دمو موردنظر را وارد کنید. این مبلغ از کیف‌پول واقعی کسر نمی‌شود.</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button type="button" size="sm" variant={paperEquityMode === "fixed" ? "default" : "outline"} onClick={() => setPaperEquityMode("fixed")} className={paperEquityMode === "fixed" ? "h-8 bg-[#c6a15b] text-[#111720]" : "h-8 border-white/10 text-slate-300"}>سرمایه ثابت</Button>
              <Button type="button" size="sm" variant={paperEquityMode === "wallet_pct" ? "default" : "outline"} onClick={() => setPaperEquityMode("wallet_pct")} className={paperEquityMode === "wallet_pct" ? "h-8 bg-[#c6a15b] text-[#111720]" : "h-8 border-white/10 text-slate-300"}>درصد از کیف‌پول تعهدی</Button>
            </div>
            <div className="mt-3 flex flex-col gap-2 sm:flex-row">
              <div className="flex-1">
                {paperEquityMode === "fixed" ? (
                  <label htmlFor="paper-equity" className="mb-1 block text-xs text-slate-400">سرمایه اولیه دمو (USDT)
                    <Input id="paper-equity" inputMode="decimal" value={paperEquity} onChange={(event) => setPaperEquity(event.target.value)} dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" placeholder="1000" />
                  </label>
                ) : (
                  <label htmlFor="paper-wallet-pct" className="mb-1 block text-xs text-slate-400">درصد از موجودی فعال کیف‌پول تعهدی
                    <Input id="paper-wallet-pct" inputMode="decimal" value={paperWalletPercentage} onChange={(event) => setPaperWalletPercentage(event.target.value)} dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" placeholder="50" />
                  </label>
                )}
              </div>
              <Button type="button" onClick={() => void startPaperSession()} disabled={paperLoading || (paperEquityMode === "fixed" ? !paperEquity.trim() : (!walletTotalsUsdt?.margin_active_usdt || walletTotalsUsdt.margin_usdt_valuation_complete !== "true"))} className="mt-auto h-10 bg-[#c6a15b] font-bold text-[#030712] hover:bg-[#d0ad6c]">
                {paperLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : null} ایجاد حساب دمو
              </Button>
            </div>
            {paperEquityMode === "wallet_pct" ? <p className="mt-2 text-xs leading-5 text-slate-400">موجودی فعال کیف‌پول تعهدی قابل ارزش‌گذاری: <b className="font-mono text-white" dir="ltr">{walletTotalsUsdt?.margin_active_usdt ? displayUsdtAmount(walletTotalsUsdt.margin_active_usdt) : "—"} USDT</b> · کیف‌پول اسپات محاسبه نمی‌شود. برآورد سرمایه دمو: <b className="font-mono text-[#e2c17e]" dir="ltr">{walletTotalsUsdt?.margin_active_usdt && Number.isFinite(Number(paperWalletPercentage)) ? displayUsdtAmount(Number(walletTotalsUsdt.margin_active_usdt) * Number(paperWalletPercentage) / 100) : "—"} USDT</b>. سرور پیش از ساخت حساب موجودی تعهدی را دوباره می‌خواند.</p> : <p className="mt-2 text-xs text-slate-400">سرمایه پیشنهادی اولیه 1,000 USDT است؛ این مبلغ از کیف‌پول واقعی برداشت یا منتقل نمی‌شود.</p>}
            <p className="mt-1 text-xs text-slate-400">داده‌های بازار از منبع عمومی نوبیتکس دریافت می‌شوند؛ اجرای خودکار غیرفعال است.</p>
          </div>
        ) : (
          <div className="mt-4 space-y-3">
            <div data-bot-section="paper-session-summary" className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {[
                { label: "سرمایه اولیه", value: paperSession.initial_equity },
                { label: dashboardHasLivePositionMarks ? "ارزش حساب برآوردی زنده" : "ارزش حساب ثبت‌شده", value: String(dashboardEquityEstimate ?? paperSession.current_equity) },
                { label: "سود/زیان تحقق‌یافته", value: paperSession.realized_pnl },
                { label: "سهم خالص موقعیت‌های باز", value: String(dashboardUnrealizedPnl) },
              ].map((item) => <div key={item.label} className="rounded-xl border border-white/[0.08] bg-[#182a3b] p-3"><p className="text-[11px] text-slate-400">{item.label}</p><p className={`mt-1 max-w-full overflow-x-auto whitespace-nowrap font-mono tabular-nums text-xs font-bold ${item.label.startsWith("سود/زیان") ? pnlToneClass(item.value) : "text-white"}`} dir="ltr">{item.label.startsWith("سود/زیان") ? displayUsdtPnl(item.value) : displayUsdtAmount(item.value)} USDT</p></div>)}
            </div>
            <div data-bot-section="paper-session-controls" className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-slate-400">وضعیت: {paperSession.status === "active" ? "فعال" : "متوقف"} · شناسه #{paperSession.id}</p>
              <p className="w-full text-[11px] text-slate-400">{paperSession.capital_source?.mode === "wallet_pct" ? `سرمایه بر مبنای ${paperSession.capital_source.wallet_percentage ?? "—"}٪ موجودی فعال کیف‌پول (${paperSession.capital_source.wallet_active_balance_usdt ? displayUsdtAmount(paperSession.capital_source.wallet_active_balance_usdt) : "—"} USDT) در زمان ${paperSession.capital_source.snapshot_at ? new Date(paperSession.capital_source.snapshot_at).toLocaleString("fa-IR-u-nu-latn") : "ثبت نامشخص"} محاسبه شده است؛ بدون انتقال وجه.` : "سرمایه اولیه با مبلغ ثابت تعیین شده است."}</p>
              <div className="flex gap-2">
                <Button type="button" variant="outline" onClick={() => { void loadPaperSession(); void loadPaperPositions(); void loadPaperReport(); }} disabled={paperLoading || paperPositionsLoading || paperReportLoading} className="h-9 border-white/10 text-xs text-white"><RefreshCw className="h-3.5 w-3.5" /> تازه‌سازی حساب دمو</Button>
                {paperSession.status === "active" && <Button type="button" variant="destructive" onClick={() => void stopPaperSession()} disabled={paperLoading || paperPositions.some((item) => item.status === "open")} title={paperPositions.some((item) => item.status === "open") ? "برای توقف حساب، ابتدا همه موقعیت‌های باز دمو را ببندید." : "ثبت موقعیت جدید متوقف می‌شود."} className="h-9 text-xs">توقف حساب دمو</Button>}
              </div>
            </div>
            {paperSession.status === "stopped" && (
              <div data-bot-section="session-setup" className="rounded-xl border border-white/[0.08] bg-[#182a3b] p-3">
                <p className="text-xs leading-5 text-slate-300">سرمایه اولیه پس از شروع حساب قابل تغییر نیست تا سابقه سود و زیان دقیق بماند. برای تغییر آن، همه موقعیت‌های باز را ببندید، حساب را متوقف کنید و حساب جدید بسازید؛ سوابق حساب قبلی حفظ می‌شوند.</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button type="button" size="sm" variant={paperEquityMode === "fixed" ? "default" : "outline"} onClick={() => setPaperEquityMode("fixed")} className={paperEquityMode === "fixed" ? "h-8 bg-[#c6a15b] text-[#111720]" : "h-8 border-white/10 text-slate-300"}>سرمایه ثابت</Button>
                  <Button type="button" size="sm" variant={paperEquityMode === "wallet_pct" ? "default" : "outline"} onClick={() => setPaperEquityMode("wallet_pct")} className={paperEquityMode === "wallet_pct" ? "h-8 bg-[#c6a15b] text-[#111720]" : "h-8 border-white/10 text-slate-300"}>درصد از کیف‌پول تعهدی</Button>
                </div>
                <div className="mt-3 flex flex-col gap-2 sm:flex-row">
                  <div className="flex-1">
                    {paperEquityMode === "fixed" ? (
                      <label htmlFor="paper-equity-next" className="mb-1 block text-xs text-slate-400">سرمایه اولیه دمو (USDT)
                        <Input id="paper-equity-next" inputMode="decimal" value={paperEquity} onChange={(event) => setPaperEquity(event.target.value)} dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" placeholder="1000" />
                      </label>
                    ) : (
                      <label htmlFor="paper-wallet-pct-next" className="mb-1 block text-xs text-slate-400">درصد موجودی فعال کیف‌پول تعهدی
                        <Input id="paper-wallet-pct-next" inputMode="decimal" value={paperWalletPercentage} onChange={(event) => setPaperWalletPercentage(event.target.value)} dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" placeholder="50" />
                      </label>
                    )}
                  </div>
                  <Button type="button" onClick={() => void startPaperSession()} disabled={paperLoading || (paperEquityMode === "fixed" ? !paperEquity.trim() : (!walletTotalsUsdt?.margin_active_usdt || walletTotalsUsdt.margin_usdt_valuation_complete !== "true"))} className="mt-auto h-10 bg-[#c6a15b] font-bold text-[#030712] hover:bg-[#d0ad6c]">
                    {paperLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : null} ایجاد حساب دمو جدید
                  </Button>
                </div>
                {paperEquityMode === "wallet_pct" && <p className="mt-2 text-xs leading-5 text-slate-400">موجودی فعال تعهدی قابل ارزش‌گذاری: <b className="font-mono text-white" dir="ltr">{walletTotalsUsdt?.margin_active_usdt ? displayUsdtAmount(walletTotalsUsdt.margin_active_usdt) : "—"} USDT</b> · سرمایه دمو جدید: <b className="font-mono text-[#e2c17e]" dir="ltr">{walletTotalsUsdt?.margin_active_usdt && Number.isFinite(Number(paperWalletPercentage)) ? displayUsdtAmount(Number(walletTotalsUsdt.margin_active_usdt) * Number(paperWalletPercentage) / 100) : "—"} USDT</b>. سرور موجودی را پیش از ایجاد نشست دوباره می‌خواند.</p>}
              </div>
            )}
            {paperSession.status === "active" && <p className="rounded-lg border border-amber-400/15 bg-amber-400/[0.04] p-2 text-xs leading-5 text-amber-100/80">{paperDailyRisk?.paper_auto_entry_enabled ? (!paperDailyRisk.paper_position_worker_enabled || !paperDailyRisk.paper_auto_entry_worker_enabled ? "اجازه ورود خودکار ذخیره شده، اما زمان‌بندی لازم در تنظیمات سرور خاموش است." : paperDailyRisk.paper_kill_switch_active ? "کلید توقف فعال است؛ ورودهای جدید متوقف‌اند و مدیریت موقعیت‌های باز ادامه دارد." : paperDailyRisk.paper_scheduler_runtime_status !== "healthy" ? "سرویس زمان‌بندی پاسخ تازه نمی‌دهد؛ تا بازیابی آن ورود خودکار قابل اتکا نیست." : paperDailyRisk.paper_auto_entry_worker_runtime_status === "waiting" ? "سرویس زمان‌بندی فعال است؛ چرخه نخست ورود خودکار هنوز اجرا نشده است." : paperDailyRisk.paper_auto_entry_worker_runtime_status !== "healthy" ? "آخرین چرخه ورود خودکار تازه و موفق نیست؛ وضعیت سرویس را بررسی کنید." : "آخرین چرخه ورود خودکار با موفقیت اجرا شده است. برای توقف ورودهای جدید از کلید توقف استفاده کنید. هیچ سفارش واقعی ارسال نمی‌شود.") : "ورود خودکار خاموش است؛ موقعیت‌ها فقط پس از تأیید شما ثبت می‌شوند. هیچ سفارش واقعی ارسال نمی‌شود."}</p>}
            {paperSession.status === "active" && (
              <section data-bot-section="advanced-settings" className="overflow-hidden rounded-2xl border border-white/[0.08] bg-[#101d2a]">
                <div className="border-b border-white/[0.06] p-4">
                  <h3 className="text-sm font-bold text-white">سرمایه، حجم و مدیریت ریسک</h3>
                  <p className="mt-1 text-[11px] leading-5 text-slate-400">محدودیت سرمایه، اهرم، زیان و تعداد موقعیت‌های هم‌زمان حساب دمو.</p>
                </div>
                <div className="space-y-3 p-3">
              <div data-bot-section="risk" className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div id="bot-risk"><p className="text-[11px] text-slate-400">{paperDailyRisk?.available ? `زیان امروز: ${displayAmount(paperDailyRisk.daily_loss_pct, 2)}٪` : "گزارش زیان روزانه به سرویس پایش سرور وابسته است."}</p></div>
                  {paperRiskSettings && <span className="text-[11px] text-emerald-300">ذخیره‌شده · فقط دمو</span>}
                  
                  {paperDailyRisk?.paper_auto_entry_enabled ? (
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded-lg border border-emerald-400/30 bg-emerald-400/10 px-2 py-1.5 text-[10px] font-bold text-emerald-200">معاملات خودکار فعال</span>
                      <Button type="button" variant="outline" onClick={() => void setPaperAutoEntry(false)} disabled={paperAutoEntrySaving} className="h-9 border-red-500/40 bg-red-500/15 px-3 text-[11px] font-bold text-red-100 hover:bg-red-500/25">توقف معاملات خودکار</Button>
                    </div>
                  ) : (
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded-lg border border-sky-400/30 bg-sky-400/10 px-2 py-1.5 text-[10px] font-bold text-sky-200">حالت نیمه‌خودکار · تأیید هر ورود</span>
                      <Button type="button" onClick={() => void setPaperAutoEntry(true)} disabled={paperAutoEntrySaving} className="h-9 border border-emerald-300/40 bg-emerald-500 px-3 text-[11px] font-black text-[#04140d] shadow-[0_3px_12px_rgba(16,185,129,.18)] hover:bg-emerald-400 disabled:border-white/10 disabled:bg-white/10 disabled:text-slate-500">فعال‌سازی ورود خودکار دمو</Button>
                    </div>
                  )}
                </div>
                <div className="mt-2 flex flex-wrap gap-2 text-[10px]" aria-live="polite">
                  <span className={`rounded-md px-2 py-1 ${paperDailyRisk?.paper_position_worker_enabled ? "bg-emerald-500/10 text-emerald-300" : "bg-amber-500/10 text-amber-200"}`}>مدیریت خودکار معاملات باز: {paperDailyRisk ? (paperDailyRisk.paper_position_worker_enabled ? "روشن" : "خاموش") : "نامشخص"}</span>
                  <span className={`rounded-md px-2 py-1 ${paperDailyRisk?.paper_auto_entry_worker_enabled ? "bg-emerald-500/10 text-emerald-300" : "bg-amber-500/10 text-amber-200"}`}>ورود خودکار به معاملات: {paperDailyRisk ? (paperDailyRisk.paper_auto_entry_worker_enabled ? "روشن" : "خاموش") : "نامشخص"}</span>
                </div>
                {!paperDailyRisk?.paper_auto_entry_enabled && (
                  <div className="mt-2 flex flex-wrap gap-1.5 text-[10px]" aria-live="polite">
                    {paperAutoEntryPrerequisites.map((item) => (
                      <button key={item.key} type="button" onClick={() => {
                        if (item.key === "workers" || item.key === "kill") {
                          setActiveBotView("dashboard");
                          window.setTimeout(() => document.querySelector('[data-bot-section="dashboard-activity"]')?.scrollIntoView({ behavior: "smooth", block: "center" }), 0);
                          return;
                        }
                        document.querySelector(`[data-bot-section="${item.key === "costs" ? "costs" : item.key === "risk" ? "risk" : "paper-engine"}"]`)?.scrollIntoView({ behavior: "smooth", block: "center" });
                      }} className={`rounded-md px-2 py-1 text-right underline-offset-2 hover:underline ${item.ready ? "bg-emerald-500/10 text-emerald-300" : "bg-amber-500/10 text-amber-200"}`}>
                        {item.label}: {item.ready ? "آماده" : "برای تنظیم کلیک کنید"}
                      </button>
                    ))}
                  </div>
                )}
                <RiskProfileSlider
                  value={toRiskProfileId(paperRiskDraft.risk_profile)}
                  autoLeverage={paperAutoLeverage}
                  onSaveAdvanced={() => void saveAllBotSettings()}
                  advancedSaving={paperLoading}
                  onAutoLeverageChange={setPaperAutoLeverage}
                  leverageStep={Number(paperRiskDraft.max_leverage) || 5}
              maxConcurrentPositions={Number(paperRiskDraft.max_concurrent_positions) || 4} maxRiskPerTradePct={2.0}
                  onChange={(profile, preset) =>
                    setPaperRiskDraft((v) => ({
                      ...v,
                      risk_profile: fromRiskProfileId(profile),
                      max_leverage: preset.maxLeverage,
                      risk_per_trade_pct: String(clampRiskPerTradePct(preset.riskPerTradePct, preset.maxDailyLossPct, Number(v.max_concurrent_positions) || 4, 2.0)),
                      max_daily_loss_pct: String(preset.maxDailyLossPct),
                      risk_acknowledged: profile === "aggressive" ? false : v.risk_acknowledged,
                    }))
                  }
                >
                <div className="grid grid-cols-1 items-start gap-3 lg:grid-cols-2">
                  <div className="space-y-3">
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <label className="text-[11px] text-slate-400">پروفایل ریسک
                        <select value={paperRiskDraft.risk_profile} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, risk_profile: e.target.value as PaperRiskDraft["risk_profile"], max_leverage: e.target.value === "high_leverage" ? 6 : e.target.value === "aggressive" ? 5 : 3, risk_acknowledged: false }))} className="mt-1 h-10 w-full rounded-lg border border-white/10 bg-[#09131d] px-3 text-xs text-white"><option value="conservative">محتاطانه · 1 تا 3x</option><option value="aggressive">ریسک‌پذیر · 3 تا 5.5x</option><option value="high_leverage">اهرم بالا · 6 تا 10x</option></select>
                      </label>
                      <label className="text-[11px] text-slate-400">بودجه قابل استفاده (USDT)
                        <Input value={paperRiskDraft.allocation_usdt} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, allocation_usdt: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" />
                        <span className="mt-1 block text-[10px] text-slate-500">سقف: {paperSession ? displayUsdtAmount(paperSession.initial_equity) : "—"} USDT</span>
                      </label>
                    </div>
                    <div className="rounded-xl border border-white/[0.08] bg-[#0d1b27] p-3 sm:p-4">
                      <div className="flex items-center justify-between gap-3">
                        <div><p className="text-xs font-bold text-white">اهرم ثابت موقعیت</p><p className="mt-1 text-[10px] leading-5 text-slate-500">در ورودهای دمو از همین اهرم استفاده می‌شود؛ محدودیت نماد و حساب همچنان بررسی می‌شود.</p></div>
                        <strong className="font-mono text-xl text-[#e2c17e]" dir="ltr">{paperRiskDraft.max_leverage}x</strong>
                      </div>
                      <input aria-label="اهرم مجاز" type="range" min={paperRiskDraft.risk_profile === "conservative" ? 1 : paperRiskDraft.risk_profile === "aggressive" ? 3 : 6} max={paperRiskDraft.risk_profile === "conservative" ? 3 : paperRiskDraft.risk_profile === "aggressive" ? 5.5 : 10} step="0.5" value={paperRiskDraft.max_leverage} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_leverage: Number(e.target.value) }))} className="mt-4 h-2 w-full cursor-pointer accent-[#d6ad60]" />
                      <div className="mt-1 flex justify-between font-mono text-[10px] text-slate-500" dir="ltr"><span>{paperRiskDraft.risk_profile === "conservative" ? "1x" : paperRiskDraft.risk_profile === "aggressive" ? "3x" : "6x"}</span><span>{paperRiskDraft.risk_profile === "conservative" ? "3x" : paperRiskDraft.risk_profile === "aggressive" ? "5.5x" : "10x"}</span></div>
                      <p className="mt-3 rounded-lg bg-white/[0.035] px-3 py-2 text-[10px] leading-5 text-slate-400">اهرم ثابت است و در صورت مغایرت با محدودیت بازار تغییر نمی‌کند (جزئیات در تب راهنما).</p>
                    </div>
                    <div className="rounded-xl border border-white/[0.08] bg-[#0d1b27] p-3">
                      <div className="mb-3 flex flex-wrap items-center justify-between gap-2"><span className="text-xs font-bold text-white">سقف وجه تضمین هر موقعیت</span><div className="inline-flex rounded-lg border border-white/10 bg-black/20 p-1"><button type="button" aria-pressed={paperRiskDraft.max_margin_per_trade_mode === "percentage"} onClick={() => setPaperRiskDraft((v) => ({ ...v, max_margin_per_trade_mode: "percentage" }))} className={`rounded-md px-3 py-1.5 text-[10px] font-bold ${paperRiskDraft.max_margin_per_trade_mode === "percentage" ? "bg-[#d6ad60] text-[#111720]" : "text-slate-400"}`}>درصدی</button><button type="button" aria-pressed={paperRiskDraft.max_margin_per_trade_mode === "fixed"} onClick={() => setPaperRiskDraft((v) => ({ ...v, max_margin_per_trade_mode: "fixed" }))} className={`rounded-md px-3 py-1.5 text-[10px] font-bold ${paperRiskDraft.max_margin_per_trade_mode === "fixed" ? "bg-[#d6ad60] text-[#111720]" : "text-slate-400"}`}>مبلغ ثابت</button></div></div>
                      {paperRiskDraft.max_margin_per_trade_mode === "percentage" ? <label className="text-[11px] text-slate-400">درصد از بودجه معاملات<Input value={paperRiskDraft.max_margin_per_trade_pct} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_margin_per_trade_pct: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" /></label> : <label className="text-[11px] text-slate-400">مبلغ وجه تضمین (USDT)<Input value={paperRiskDraft.max_margin_per_trade_usdt} onChange={(e) => setPaperRiskDraft((v) => ({ ...v, max_margin_per_trade_usdt: e.target.value }))} inputMode="decimal" dir="ltr" className="mt-1 h-10 border-white/10 bg-[#09131d] text-left font-mono text-sm text-white" /></label>}
                      <div className="mt-2 flex items-center justify-between gap-2 text-[11px]"><span className="text-slate-500">سقف وجه تضمین محاسبه‌شده</span><b className="font-mono text-[#e2c17e]" dir="ltr">{paperRiskDraft.max_margin_per_trade_mode === "percentage" ? (paperRiskDraft.allocation_usdt.trim() && paperRiskDraft.max_margin_per_trade_pct.trim() ? displayUsdtAmount(Number(paperRiskDraft.allocation_usdt) * Number(paperRiskDraft.max_margin_per_trade_pct) / 100) : "—") : displayUsdtAmount(paperRiskDraft.max_margin_per_trade_usdt)} USDT</b></div>
                      <p className="mt-2 text-[10px] leading-5 text-slate-500">موتور با توجه به فاصله حد ضرر و ریسک مجاز، مقدار موقعیت را به‌صورت خودکار محاسبه می‌کند.</p>
                    </div>
                  </div>
                  <div className="space-y-3">
                    <div className="rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/[0.045] p-3 sm:p-4">
                      <div className="flex items-center justify-between gap-2"><p className="text-xs font-bold text-white">ریسک هر موقعیت</p><b className="font-mono text-lg text-[#e2c17e]" dir="ltr">{paperRiskDraft.risk_per_trade_pct.trim() ? paperRiskDraft.risk_per_trade_pct + "%" : "—"}</b></div>
                      
                      <input aria-label="ریسک هر موقعیت" type="range" min="0.1" max="2" step="0.1" value={Math.min(2,Math.max(0.1,Number(paperRiskDraft.risk_per_trade_pct)||1))} onChange={(e) => setPaperRiskDraft((v) => {const safeRisk=clampRiskPerTradePct(Number(e.target.value),10,Number(v.max_concurrent_positions)||4,2.0);return {...v,risk_per_trade_pct:String(safeRisk),max_daily_loss_pct:String(Math.round(Math.max(0.5,safeRisk*Number(v.max_concurrent_positions))*100)/100)};})} className="mt-3 h-2 w-full cursor-pointer accent-[#d6ad60]" />
                      <div className="mt-2 grid grid-cols-4 gap-1.5" dir="ltr">{[0.5,1,1.5,2].map((value) => <button key={value} type="button" aria-pressed={Number(paperRiskDraft.risk_per_trade_pct)===value} onClick={() => setPaperRiskDraft((v) => {const safeRisk=clampRiskPerTradePct(value,10,Number(v.max_concurrent_positions)||4,2.0);return {...v,risk_per_trade_pct:String(safeRisk),max_daily_loss_pct:String(Math.round(Math.max(0.5,safeRisk*Number(v.max_concurrent_positions))*100)/100)};})} className={Number(paperRiskDraft.risk_per_trade_pct)===value ? "rounded-md border border-[#d6ad60] bg-[#d6ad60]/15 px-2 py-1.5 text-xs font-mono text-[#e2c17e]" : "rounded-md border border-white/10 bg-black/10 px-2 py-1.5 text-xs font-mono text-slate-400"}>{value}%</button>)}</div>
                      <p className="mt-2 text-[10px] text-slate-500">محدوده مجاز فعلی: 0.1 تا 2.5٪؛ برای شروع 1٪ گزینه متعادل‌تری است.</p>
                    </div>
                    <div className="rounded-xl border border-white/[0.08] bg-[#0d1b27] p-3 sm:p-4">
                      <div className="flex items-center justify-between gap-2"><p className="text-xs font-bold text-white">موقعیت‌های باز هم‌زمان</p><b className="font-mono text-lg text-white" dir="ltr">{paperRiskDraft.max_concurrent_positions === "" ? "—" : paperRiskDraft.max_concurrent_positions}</b></div>
                      <input aria-label="حداکثر موقعیت هم‌زمان" type="range" min="1" max={paperMaxConcurrentPositionsLimit} step="1" value={Math.min(paperMaxConcurrentPositionsLimit,Math.max(1,Number(paperRiskDraft.max_concurrent_positions)||1))} onChange={(e) => setPaperRiskDraft((v) => { const positions = Number(e.target.value); const safeRisk = clampRiskPerTradePct(Number(v.risk_per_trade_pct), 10, positions, 2.0); const floor = Math.round(Math.max(0.5, safeRisk * positions) * 100) / 100; return { ...v, max_concurrent_positions: positions, risk_per_trade_pct: String(safeRisk), max_daily_loss_pct: String(Math.min(10, floor)) }; })} className="mt-3 h-2 w-full cursor-pointer accent-[#d6ad60]" />
                      
                    </div>
                    <div className="rounded-xl border border-white/[0.08] bg-[#0d1b27] p-3 sm:p-4">
                      <p className="text-xs font-bold text-white">سقف زیان روزانه محاسبه‌شده</p>
                      <div className="mt-2 flex items-baseline gap-2"><b className="font-mono text-2xl text-[#e2c17e]" dir="ltr">{paperRiskDraft.risk_per_trade_pct.trim() && paperRiskDraft.max_concurrent_positions !== "" ? (Math.max(0.5,Number(paperRiskDraft.risk_per_trade_pct)*Number(paperRiskDraft.max_concurrent_positions)).toFixed(2) + "%") : "—"}</b><span className="text-[10px] text-slate-400">محاسبه خودکار</span></div>
                      <div className="mt-2 h-2 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-[#d6ad60] transition-all" style={{width:String(Math.min(100,Math.max(0,Number(paperRiskDraft.risk_per_trade_pct)*Number(paperRiskDraft.max_concurrent_positions))/10*100)) + "%"}} /></div>
                      
                    </div>
                    <label className="block rounded-xl border border-white/[0.08] bg-[#0d1b27] p-3 text-[11px] text-slate-400">حداکثر ورود جدید در روز
                      <select value={String(paperRiskDraft.max_daily_trades)} onChange={(e) => setPaperRiskDraft((v) => ({...v,max_daily_trades:Number(e.target.value)}))} dir="ltr" className="mt-1 h-9 w-full rounded-lg border border-white/10 bg-[#09131d] px-3 text-left font-mono text-sm text-white">{Array.from({length:paperMaxDailyTradesLimit},(_,index)=>index+1).map((value)=><option key={value} value={value}>{value}</option>)}</select>
                      <span className="mt-1 block text-[10px] text-slate-500">بستن معامله از سهمیه ورود روزانه کم نمی‌کند؛ سقف این حساب {paperMaxDailyTradesLimit} است.</span>
                    </label>
                  </div>
                </div>
                </RiskProfileSlider>
                {paperRiskDraft.risk_profile === "high_leverage" && (
                  <label className="mt-3 flex items-start gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2.5 text-xs leading-6 text-rose-100">
                    <input type="checkbox" checked={paperRiskDraft.risk_acknowledged} onChange={(event) => setPaperRiskDraft((current) => ({ ...current, risk_acknowledged: event.target.checked }))} className="mt-1 h-4 w-4 shrink-0 accent-amber-400" />
                    <span>ریسک اهرم 6 تا 10 برابر را می‌پذیرم. ربات بازار را پایش و فرصت‌ها را رتبه‌بندی می‌کند؛ تغییر ناگهانی شرایط بازار، لغزش قیمت، کمبود نقدشوندگی یا خروج بازار از الگوی تحلیلی می‌تواند زیان سنگین یا از دست رفتن کل وجه تضمین ایجاد کند. سود تضمین نمی‌شود.</span>
                  </label>
                )}
                <label className="mt-3 flex items-start gap-2 rounded-lg border border-white/[0.07] bg-white/[0.02] p-2.5 text-xs leading-5 text-slate-300">
                  <input
                    type="checkbox"
                    checked={paperRiskDraft.move_stop_to_breakeven_after_tp1}
                    onChange={(event) => setPaperRiskDraft((value) => ({ ...value, move_stop_to_breakeven_after_tp1: event.target.checked }))}
                    className="mt-1 accent-[#d6ad60]"
                  />
                  <span>
                    پس از رسیدن قیمت به هدف اول سود، حد ضرر با درنظرگرفتن کارمزدها به نقطه سربه‌سر منتقل شود.
                    <span className="block text-[11px] text-slate-400">این تغییر پس از تأیید بسته‌شدن بازه زمانی مربوط به هدف اول انجام می‌شود تا ترتیب حرکت قیمت حدس زده نشود.</span>
                  </span>
                </label>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2"><p className="text-[11px] text-slate-400">{paperRiskDraftDirty ? "تغییرات ذخیره نشده‌اند." : "ریسک هر موقعیت 0.1 تا 2٪ · تعداد موقعیت‌ها و سقف زیان روزانه به‌صورت خودکار هماهنگ می‌شوند."}</p><span className="text-[11px] text-slate-400">ذخیره از دکمه بالا یا پایین صفحه</span></div>
                {paperRiskPreview && <div className="mt-3 rounded-lg border border-sky-400/15 bg-sky-400/[0.04] p-2 text-xs"><p className="font-bold text-sky-200">پیش‌نمایش حجم · بدون ثبت معامله</p><div className="mt-2 grid grid-cols-1 gap-2"><span className="text-slate-400">وجه تضمین پایه (برآورد): <b className="font-mono tabular-nums text-white" dir="ltr">{displayUsdtAmount(paperRiskPreview.data.margin_required_usdt)} USDT</b></span><span className="text-slate-400">زیان خالص تا حد ضرر با هزینه‌ها: <b className="font-mono text-white" dir="ltr">{displayUsdtAmount(paperRiskPreview.data.estimated_stop_loss_usdt)} USDT</b></span><span className="text-slate-400">مقدار دارایی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.quantity, 6)}</b></span></div><div className="mt-2 grid grid-cols-1 gap-1 border-t border-sky-400/10 pt-2"><span className="text-slate-400">کارمزد ورود: <b className="font-mono text-white" dir="ltr">{displayUsdtAmount(paperRiskPreview.data.estimated_entry_fee_usdt ?? "0")}</b></span><span className="text-slate-400">کارمزد خروج: <b className="font-mono text-white" dir="ltr">{displayUsdtAmount(paperRiskPreview.data.estimated_exit_fee_usdt ?? "0")}</b></span><span className="text-slate-400">مجموع هزینه تخمینی: <b className="font-mono text-white" dir="ltr">{displayUsdtAmount(paperRiskPreview.data.estimated_total_cost_usdt ?? "0")}</b></span><span className="text-slate-400">درصد بودجه ریسک مصرفی: <b className="font-mono text-white" dir="ltr">{displayAmount(paperRiskPreview.data.risk_budget_utilization_pct ?? "0", 2)}%</b></span></div>{paperRiskPreview.data.market_minimum_enforced ? <p className={`mt-2 text-[10px] leading-5 ${paperRiskPreview.data.order_minimum_passed ? "text-emerald-300" : "text-amber-200"}`}>حداقل مبلغ سفارش تعهدی {displayUsdtAmount(paperRiskPreview.data.margin_min_notional_usdt ?? "0.5")} USDT است. {paperRiskPreview.data.order_minimum_passed ? "حجم فعلی از حداقل عبور کرده است." : `حجم فعلی کمتر از حداقل است؛ کسری ${displayUsdtAmount(paperRiskPreview.data.minimum_shortfall_usdt ?? "0")} USDT. ورود دمو با این اندازه ثبت نمی‌شود.`}</p> : <p className="mt-2 text-[10px] leading-5 text-amber-200">حداقل مبلغ سفارش تعهدی در پیش‌نمایش مشخص نشد.</p>}</div>}
              </div>
            <div data-bot-section="costs" className="rounded-xl border border-white/[0.08] bg-[#101d2a] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="text-xs font-bold text-slate-200">برآورد هزینه معاملات دمو</h4>
                  
                </div>
                {paperExecutionCosts && <span className="text-[11px] text-emerald-300">ذخیره‌شده · برآورد کاربر</span>}
              </div>
              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <label className="text-[11px] text-slate-400">کارمزد هر سمت (خرید یا فروش) (%)
                  <Input value={paperExecutionCostDraft.fee_pct} onChange={(e) => setPaperExecutionCostDraft((v) => ({ ...v, fee_pct: e.target.value }))} inputMode="decimal" dir="ltr" placeholder="0.13" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" />
                </label>
                <label className="text-[11px] text-slate-400">اختلاف احتمالی قیمت هنگام خروج (%)
                  <Input value={paperExecutionCostDraft.exit_slippage_pct} onChange={(e) => setPaperExecutionCostDraft((v) => ({ ...v, exit_slippage_pct: e.target.value }))} inputMode="decimal" dir="ltr" placeholder="مثلاً 0.05" className="mt-1 h-9 border-white/10 bg-[#09131d] text-left font-mono text-xs text-white" />
                </label>
              <div className="rounded-lg border border-[#d6ad60]/15 bg-[#d6ad60]/[0.04] p-2.5">
                <p className="text-xs font-bold text-[#e2c17e]">برآورد کارمزد رفت‌وبرگشت + لغزش خروج</p>
                <p className="mt-1 text-sm font-black text-white" dir="ltr">
                  {Number.isFinite(Number(paperExecutionCostDraft.fee_pct)) && Number.isFinite(Number(paperExecutionCostDraft.exit_slippage_pct))
                    ? `تقریباً ${(Number(paperExecutionCostDraft.fee_pct) * 2 + Number(paperExecutionCostDraft.exit_slippage_pct)).toFixed(3)}٪`
                    : "—"}
                </p>
                <p className="mt-1 text-[10px] text-slate-500">بدون هزینه تمدید و funding</p>
              </div>
              </div>
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                <p className="max-w-2xl text-[10px] text-slate-500">نرخ‌ها برآوردی‌اند؛ هزینه تمدید و funding در محاسبه سود دمو لحاظ نمی‌شوند.</p>
                <span className="text-[11px] text-slate-400">ذخیره از دکمه «ذخیره همه تنظیمات»</span>
              </div>
              <div className="mt-2 flex flex-wrap gap-3 text-[11px] text-slate-400">
                <a href="https://nobitex.company/pricing/" target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-[#e2c17e]">جدول رسمی کارمزد نوبیتکس</a>
              </div>
            </div>
                </div>
              </section>
            )}
            {activeBotView === "settings" && (<div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#d6ad60]/20 bg-[#142232] p-3">
              <div><p className="text-xs font-bold text-white">ذخیره تنظیمات</p><p className="mt-1 text-[10px] text-slate-400">تغییرات ریسک، هزینه و پایش را یک‌جا ذخیره کنید.</p></div>
              <div className="flex gap-2"><Button type="button" onClick={() => void saveAllBotSettings()} disabled={settingsSaving || paperRiskSaving || paperExecutionCostSaving || !settingsDirty || !paperSession || paperSession.status !== "active" || (opportunitySave !== null && !opportunitySave.valid) || (paperRiskDraft.risk_profile === "high_leverage" && !paperRiskDraft.risk_acknowledged) || normalizeRatePercent(paperExecutionCostDraft.fee_pct, 10) === null || normalizeRatePercent(paperExecutionCostDraft.exit_slippage_pct, 5) === null} className="h-10 bg-[#d6ad60] px-5 text-xs font-bold text-[#111720] hover:bg-[#e2c17e]">{settingsSaving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />} ذخیره همه تنظیمات</Button><Button type="button" variant="outline" onClick={discardAllBotSettings} disabled={settingsSaving || !settingsDirty} className="h-10 border-white/10 px-4 text-xs text-slate-200">انصراف</Button></div>
            </div>
            )}<div data-bot-section="paper-positions" className="rounded-xl border border-white/[0.08] bg-[#182a3b] p-3 sm:p-4">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 id="bot-paper-positions" className="text-sm font-bold text-white">{activeBotView === "reports" ? "موقعیت‌های بسته دمو" : "موقعیت‌های باز دمو"}</h4>
                  <p className="mt-1 text-[11px] text-slate-400">{activeBotView === "reports" ? "سوابق موقعیت‌های بسته‌شده و نتیجه نهایی آن‌ها." : "فقط موقعیت‌های فعال نمایش داده می‌شوند؛ سوابق بسته‌شده در گزارش‌ها قرار دارند."}</p>
                </div>
                <div className="flex items-center gap-2">
                  <div className="inline-flex rounded-lg border border-white/10 bg-[#0b1823] p-0.5" role="group" aria-label="نحوه نمایش موقعیت‌ها">
                    <button type="button" aria-pressed={paperPositionDisplayMode === "table"} onClick={() => setPaperPositionDisplayMode("table")} className={paperPositionDisplayMode === "table" ? "rounded-md bg-[#d6ad60] px-2.5 py-1.5 text-[10px] font-bold text-[#111720]" : "rounded-md px-2.5 py-1.5 text-[10px] font-semibold text-slate-400"}>جدول</button>
                    <button type="button" aria-pressed={paperPositionDisplayMode === "cards"} onClick={() => setPaperPositionDisplayMode("cards")} className={paperPositionDisplayMode === "cards" ? "rounded-md bg-[#d6ad60] px-2.5 py-1.5 text-[10px] font-bold text-[#111720]" : "rounded-md px-2.5 py-1.5 text-[10px] font-semibold text-slate-400"}>کارت</button>
                  </div>
                  <span className="text-[11px] text-slate-400">{activeBotView === "reports" ? paperPositionCounts.closed : paperPositionCounts.open} مورد</span>
                  {activeBotView === "reports" && reportsSubtab === "demo" ? (
                    <Button type="button" size="sm" variant="outline" onClick={() => void exportPaperPositionsExcel()} disabled={paperExportLoading || paperPositionCounts.closed === 0} className="h-8 border-[#d6ad60]/25 px-2 text-[10px] text-[#e2c17e]">
                      {paperExportLoading ? <Loader2 className="ml-1 h-3 w-3 animate-spin" /> : null}
                      خروجی Excel
                    </Button>
                  ) : null}
                </div>
              </div>
              {paperPositionsLoading ? (
                <Loader2 className="h-4 w-4 animate-spin text-[#d6ad60]" />
              ) : activeBotView === "reports" ? (
                paperPositionCounts.closed === 0 ? (
                  <p className="rounded-lg border border-dashed border-white/10 p-3 text-xs text-slate-400">هنوز موقعیت بسته‌شده‌ای برای گزارش وجود ندارد.</p>
                ) : (
                  <div className="space-y-3">
                    <div className={paperPositionDisplayMode === "cards" ? "block" : "hidden"}>
                      <div className="flex items-center gap-2">
                        <label className="shrink-0 text-[10px] text-slate-400">مرتب‌سازی</label>
                        <select value={paperClosedSort.key} onChange={(event) => setClosedSort(event.target.value as typeof paperClosedSort.key)} className="h-8 min-w-0 flex-1 rounded-lg border border-white/10 bg-[#0b1823] px-2 text-[10px] text-slate-200">
                          <option value="closed_at">زمان خروج</option>
                          <option value="opened_at">زمان ورود</option>
                          <option value="symbol">نماد</option>
                          <option value="side">جهت</option>
                          <option value="net_equity_pnl">سود/زیان ثبت‌شده</option>
                        </select>
                      </div>
                      {pagedClosedPaperPositions.map((item) => {
                        const margin = Number(item.initial_margin_usdt ?? item.margin_usdt);
                        const recordedPnl = item.net_equity_pnl == null ? Number.NaN : Number(item.net_equity_pnl);
                        const recordedPnlValid = Number.isFinite(recordedPnl);
                        const pnlPct = recordedPnlValid && Number.isFinite(margin) && margin > 0 ? (recordedPnl / margin) * 100 : null;
                        const auditedPnl = item.reconciliation_status === "matched" ? item.net_pnl_recomputed_from_fills_excluding_renewal : null;
                        const fmtDate = (value?: string | null) => value ? new Date(value).toLocaleString("fa-IR-u-nu-latn") : "—";
                        return (
                          <article key={item.id} className={`rounded-xl border p-3 ${!recordedPnlValid ? "border-white/[0.07] bg-[#101d2a]" : recordedPnl > 0 ? "border-emerald-400/15 bg-emerald-500/[0.045]" : recordedPnl < 0 ? "border-rose-400/15 bg-rose-500/[0.045]" : "border-white/[0.07] bg-[#101d2a]"}`}>
                            <div className="flex items-start justify-between gap-2">
                              <div className="min-w-0">
                                <p className="font-mono text-xs font-bold text-white" dir="ltr">{item.symbol} <span className="text-slate-500">#{item.id}</span></p>
                                <p className="mt-1 text-[10px] text-slate-400"><span className={item.side === "long" ? "font-bold text-emerald-300" : "font-bold text-rose-300"}>{item.side === "long" ? "خرید" : "فروش"}</span> · {fmtDate(item.closed_at)} · <span className={item.reconciliation_status === "matched" ? "text-emerald-300" : item.reconciliation_status === "mismatch" ? "text-amber-300" : "text-slate-400"}>{item.reconciliation_status === "matched" ? "تأیید شد" : item.reconciliation_status === "mismatch" ? "اختلاف محاسبات" : item.reconciliation_status === "not_applicable_open" ? "موقعیت باز" : "اطلاعات کافی نیست"}</span></p>
                              </div>
                              <div className="shrink-0 text-left">
                                <p className={`font-mono text-base font-bold tabular-nums ${pnlToneClass(recordedPnlValid ? String(recordedPnl) : null)}`} dir="ltr">{recordedPnlValid ? `${displayUsdtPnl(recordedPnl)} USDT` : "—"}</p>
                                <p className="mt-0.5 text-[10px] text-slate-400" dir="ltr">{pnlPct === null ? "درصد نامشخص" : `${displayAmount(String(pnlPct), 2)}% بازده مارجین`}</p>
                                {auditedPnl != null ? <p className="mt-0.5 text-[9px] text-emerald-300" dir="ltr">بررسی دوباره سود:  {displayUsdtPnl(auditedPnl)} USDT</p> : null}
                              </div>
                            </div>
                            <div className="mt-3 grid grid-cols-2 gap-2 text-[11px] sm:grid-cols-3">
                              <div className="rounded-lg border border-white/[0.05] bg-black/15 px-2 py-1.5"><p className="text-slate-500">وجه تضمین اولیه</p><p className="mt-0.5 font-mono font-semibold text-slate-200" dir="ltr">{Number.isFinite(margin) && margin > 0 ? `${displayUsdtAmount(margin)} USDT` : "—"}</p></div>
                              <div className="rounded-lg border border-white/[0.05] bg-black/15 px-2 py-1.5"><p className="text-slate-500">مدت معامله</p><p className="mt-0.5 font-mono font-semibold text-slate-200" dir="ltr">{item.duration_hours ?? "—"} ساعت</p></div>
                              <div className="rounded-lg border border-white/[0.05] bg-black/15 px-2 py-1.5"><p className="text-slate-500">دلیل خروج</p><p className="mt-0.5 text-slate-200">{formatClosedPositionReason(item)}</p></div>
                              <div className="rounded-lg border border-white/[0.05] bg-black/15 px-2 py-1.5"><p className="text-slate-500">قیمت ورود</p><p className="mt-0.5 font-mono text-slate-200" dir="ltr">{item.entry_price ? displayAmount(item.entry_price, 6) : "—"}</p></div>
                              <div className="rounded-lg border border-white/[0.05] bg-black/15 px-2 py-1.5"><p className="text-slate-500">میانگین خروج</p><p className="mt-0.5 font-mono text-slate-200" dir="ltr">{item.exit_price ? displayAmount(item.exit_price, 6) : "—"}</p></div>
                            </div>
                            <details className="mt-2 rounded-lg border border-white/[0.06] px-2.5 py-2">
                              <summary className="cursor-pointer text-[10px] font-semibold text-slate-400">جزئیات معامله و هزینه‌ها</summary>
                              <div className="mt-2 grid grid-cols-2 gap-2 text-[10px]">
                                <p className="text-slate-500">قیمت ورود: <b className="font-mono text-slate-200" dir="ltr">{item.entry_price ? displayAmount(item.entry_price, 6) : "—"}</b></p>
                                <p className="text-slate-500">اهرم: <b className="font-mono text-slate-200" dir="ltr">{item.leverage ?? "—"}x</b></p>
                                <p className="text-slate-500">حجم بسته: <b className="font-mono text-slate-200" dir="ltr">{item.closed_quantity ? displayAmount(item.closed_quantity, 6) : "—"}</b></p>
                                <p className="text-slate-500">حجم باقی‌مانده: <b className="font-mono text-slate-200" dir="ltr">{item.remaining_quantity ? displayAmount(item.remaining_quantity, 6) : "0"}</b></p>
                                <p className="text-slate-500">وضعیت بررسی سود و زیان: <b className="text-slate-200">{item.reconciliation_status === "matched" ? "تأیید شد" : item.reconciliation_status === "mismatch" ? "نیازمند بررسی" : item.reconciliation_status === "not_applicable_open" ? "موقعیت باز" : "اطلاعات کافی نیست"}</b></p>
                                <p className="text-slate-500">سود/زیان ثبت‌شده: <b className="font-mono text-slate-200" dir="ltr">{displayUsdtPnl(item.net_equity_pnl)} USDT</b></p>
                                <p className="text-slate-500">سود/زیان محاسبه‌شده دوباره: <b className="font-mono text-slate-200" dir="ltr">{item.net_pnl_recomputed_from_fills_excluding_renewal === null || item.net_pnl_recomputed_from_fills_excluding_renewal === undefined ? "—" : `${displayUsdtPnl(item.net_pnl_recomputed_from_fills_excluding_renewal)} USDT`}</b></p>
                                <p className="text-slate-500">اختلاف با دفتر ثبت‌شده: <b className="font-mono text-slate-200" dir="ltr">{item.reconciliation_delta_vs_stored_realized_pnl == null ? "—" : `${displayUsdtPnl(item.reconciliation_delta_vs_stored_realized_pnl)} USDT`}</b></p>
                                <p className="text-slate-500">کارمزد Fill شبیه‌سازی‌شده: <b className="font-mono text-slate-200" dir="ltr">{item.fill_count ? `${displayUsdtAmount(item.fill_fees_simulated ?? "0")} USDT` : "—"}</b></p>
                                <p className="text-slate-500">اختلاف قیمت در اجرای شبیه‌سازی: <b className="font-mono text-slate-200" dir="ltr">{item.fill_slippage_simulated ? displayUsdtAmount(item.fill_slippage_simulated) : "0"} USDT</b></p>
                                <p className="text-slate-500">کارمزد هر سمت: <b className="font-mono text-slate-200" dir="ltr">{item.paper_fee_rate ? displayAmount(String(Number(item.paper_fee_rate) * 100), 3) + "%" : "—"}</b></p>
                                <p className="text-slate-500">لغزش خروج: <b className="font-mono text-slate-200" dir="ltr">{item.paper_exit_slippage_rate ? displayAmount(String(Number(item.paper_exit_slippage_rate) * 100), 3) + "%" : "—"}</b></p>
                                <p className="text-slate-500">حد ضرر: <b className="font-mono text-slate-200" dir="ltr">{item.stop_loss ? displayAmount(item.stop_loss, 6) : "—"}</b></p>
                                <p className="text-slate-500">اهداف سود: <b className="font-mono text-slate-200" dir="ltr">{item.take_profits?.length ? item.take_profits.map((value) => displayAmount(value, 6)).join(" / ") : "—"}</b></p>
                                <p className="text-slate-500">دوره‌های ۸ساعته (بدون کسر هزینه تمدید): <b className="font-mono text-slate-200" dir="ltr">{item.renewal_periods_elapsed ?? "—"}</b></p>
                                <p className="text-slate-500">نوع ورود: <b className="text-slate-200">{item.entry_mode === "automatic" ? "خودکار" : item.entry_mode === "manual" ? "نیمه‌خودکار" : "نامشخص"}</b></p>
                              </div>
                            </details>
                          </article>
                        );
                      })}
                    </div>
                    <div className="mb-2 rounded-lg border border-amber-400/20 bg-amber-400/[0.04] p-3 text-[11px] leading-5 text-amber-100/80">سود و زیان ثبت‌شده با محاسبه دوباره بر اساس جزئیات اجرای معاملات مقایسه می‌شود. «تأیید شد»: اختلاف ناچیز؛ «نیازمند بررسی»: نیازمند بررسی؛ «اطلاعات کافی نیست»: محاسبه نامعتبر. هزینه تمدید در این ارقام نیست و اعداد، کارمزد واقعی نوبیتکس نیستند.</div>
                    <div className={paperPositionDisplayMode === "table" ? "closed-paper-table block max-w-full overflow-x-auto rounded-lg border border-white/[0.07]" : "hidden"}>
                      <table className="w-full min-w-[900px] table-fixed table-auto border-collapse text-right text-[10px]">
                        <thead className="bg-[#0b1823] text-slate-400">
                          <tr>
                            {([
                              ["id", "شناسه"], ["symbol", "نماد"], ["opened_at", "ورود"], ["closed_at", "خروج"],
                              ["side", "جهت"], ["entry_price", "قیمت ورود"], ["exit_price", "میانگین خروج"],
                              ["leverage", "اهرم"], ["initial_margin_usdt", "وجه تضمین اولیه"],
                              ["net_equity_pnl", "سود/زیان ثبت‌شده"], ["return_pct", "بازده مارجین"],
                              ["net_pnl_recomputed_from_fills_excluding_renewal", "سود خالص بازسازی‌شده"],
                              ["fill_fees_simulated", "کارمزد شبیه‌سازی"], ["fill_slippage_simulated", "اختلاف قیمت در اجرای شبیه‌سازی"], ["duration_hours", "مدت معامله"],
                              ["reconciliation_status", "تطبیق"], ["close_reason", "دلیل خروج"], ["entry_mode", "نوع ورود"],
                            ] as const).map(([key, label]) => (
                              <th key={key} className="whitespace-nowrap border-b border-white/[0.07] px-2.5 py-2.5 font-semibold">
                                {((["symbol", "opened_at", "closed_at", "side", "net_equity_pnl"] as readonly string[]).includes(key)) ? (
                                  <button type="button" onClick={() => setClosedSort(key as typeof paperClosedSort.key)} className="inline-flex items-center gap-1 hover:text-white">
                                    {label}{paperClosedSort.key === key ? (paperClosedSort.direction === "asc" ? " ↑" : " ↓") : ""}
                                  </button>
                                ) : label}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {pagedClosedPaperPositions.map((item) => {
                            const fmtDate = (value?: string | null) => value ? new Date(value).toLocaleString("fa-IR-u-nu-latn") : "—";
                            const margin = Number(item.initial_margin_usdt ?? item.margin_usdt);
                            const recordedPnl = item.net_equity_pnl == null ? Number.NaN : Number(item.net_equity_pnl);
                            const returnPct = Number.isFinite(recordedPnl) && Number.isFinite(margin) && margin > 0 ? (recordedPnl / margin) * 100 : null;
                            return (
                              <tr key={item.id} className={`border-b text-slate-200 last:border-0 ${Number.isFinite(recordedPnl) && recordedPnl > 0 ? "border-emerald-400/10 bg-emerald-500/[0.035] hover:bg-emerald-500/[0.06]" : Number.isFinite(recordedPnl) && recordedPnl < 0 ? "border-rose-400/10 bg-rose-500/[0.035] hover:bg-rose-500/[0.06]" : "border-white/[0.05] hover:bg-white/[0.025]"}`}>
                                <td className="whitespace-nowrap px-2.5 py-2.5 font-mono" dir="ltr">#{item.id}</td>
                                <td className="whitespace-nowrap px-2.5 py-2.5 font-mono font-bold" dir="ltr">{item.symbol}</td>
                                <td className="whitespace-nowrap px-2.5 py-2.5 font-mono" dir="ltr">{fmtDate(item.opened_at)}</td>
                                <td className="whitespace-nowrap px-2.5 py-2.5 font-mono" dir="ltr">{fmtDate(item.closed_at)}</td>
                                <td className="whitespace-nowrap px-2.5 py-2.5"><span className={item.side === "long" ? "font-bold text-emerald-300" : "font-bold text-rose-300"}>{item.side === "long" ? "خرید" : "فروش"}</span></td>
                                <td className="whitespace-nowrap px-2.5 py-2.5 font-mono" dir="ltr">{item.entry_price ? displayAmount(item.entry_price, 6) : "—"}</td>
                                <td className="whitespace-nowrap px-2.5 py-2.5 font-mono" dir="ltr">{item.exit_price ? displayAmount(item.exit_price, 6) : "—"}</td>
                                <td className="whitespace-nowrap px-2.5 py-2.5 font-mono" dir="ltr">{item.leverage ? `${item.leverage}x` : "—"}</td>
                                <td className="whitespace-nowrap px-2.5 py-2.5 font-mono" dir="ltr">{Number.isFinite(margin) && margin > 0 ? `${displayUsdtAmount(margin)} USDT` : "—"}</td>
                                <td className="whitespace-nowrap px-2.5 py-2.5 font-mono"><span className={pnlToneClass(item.net_equity_pnl)} dir="ltr">{displayUsdtPnl(item.net_equity_pnl)} USDT</span></td>
                                <td className="whitespace-nowrap px-2.5 py-2.5 font-mono" dir="ltr">{returnPct == null ? "—" : `${displayAmount(String(returnPct), 2)}%`}</td>
                                <td className="whitespace-nowrap px-2.5 py-2.5 font-mono" dir="ltr">{item.net_pnl_recomputed_from_fills_excluding_renewal == null ? "—" : displayUsdtPnl(item.net_pnl_recomputed_from_fills_excluding_renewal)}</td>
                                <td className="whitespace-nowrap px-2.5 py-2.5 font-mono" dir="ltr">{item.fill_fees_simulated == null ? "—" : `${displayUsdtAmount(item.fill_fees_simulated)} USDT`}</td>
                                <td className="whitespace-nowrap px-2.5 py-2.5 font-mono" dir="ltr">{item.fill_slippage_simulated == null ? "—" : `${displayUsdtAmount(item.fill_slippage_simulated)} USDT`}</td>
                                <td className="whitespace-nowrap px-2.5 py-2.5 font-mono" dir="ltr">{item.duration_hours == null ? "—" : `${displayAmount(item.duration_hours, 2)} h`}</td>
                                <td className="whitespace-nowrap px-2.5 py-2.5">
                                  <span className={item.reconciliation_status === "matched" ? "text-emerald-300" : item.reconciliation_status === "mismatch" ? "text-rose-300" : "text-amber-300"}>{item.reconciliation_status === "matched" ? "تأیید شد" : item.reconciliation_status === "mismatch" ? "مغایرت" : "اطلاعات کافی نیست"}</span>
                                </td>
                                <td className="whitespace-nowrap px-2.5 py-2.5">{formatClosedPositionReason(item)}</td>
                                <td className="whitespace-nowrap px-2.5 py-2.5">{item.entry_mode === "automatic" ? "خودکار" : item.entry_mode === "manual" ? "نیمه‌خودکار" : "نامشخص"}</td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                      <span>صفحه {paperClosedPage + 1} از {Math.max(1, Math.ceil(paperPositionCounts.closed / 10))} · نمایش {pagedClosedPaperPositions.length} مورد از {paperPositionCounts.closed} موقعیت بسته‌شده</span>
                      <div className="flex items-center gap-2">
                        <Button type="button" size="sm" variant="outline" disabled={paperClosedPage === 0} onClick={() => setPaperClosedPage((page) => Math.max(0, page - 1))} className="h-8 border-white/10 text-xs text-white">قبلی</Button>
                        <Button type="button" size="sm" variant="outline" disabled={(paperClosedPage + 1) * 10 >= paperPositionCounts.closed} onClick={() => setPaperClosedPage((page) => page + 1)} className="h-8 border-white/10 text-xs text-white">بعدی</Button>
                      </div>
                    </div>
                  </div>
                )
              ) : activeBotView === "trading" ? (
                dashboardOpenPaperPositions.length === 0 ? (
                  <p className="rounded-lg border border-dashed border-white/10 p-3 text-xs text-slate-400">در حال حاضر موقعیت باز دمو ندارید.</p>
                ) : (
                  <div className="space-y-3">
                    <div className={paperPositionDisplayMode === "cards" ? "grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3" : "hidden"}>
                      {dashboardOpenPaperPositions.slice(0, paperRiskSettings?.max_concurrent_positions ?? 5).map((item) => {
                        const pnl = item.live_net_equity_pnl_estimate ?? item.net_equity_pnl;
                        const margin = item.initial_margin_usdt ?? item.margin_usdt;
                        return <article key={item.id} className="min-w-0 rounded-xl border border-slate-500/15 bg-[#101e2b] p-2.5 shadow-[inset_0_1px_0_rgba(255,255,255,.04)]">
                          <div className="flex items-center justify-between gap-2 border-b border-white/[0.06] pb-2"><div className="min-w-0"><p className="truncate font-mono text-xs font-bold text-white" dir="ltr">{item.symbol}</p><p className="mt-0.5 text-[9px] text-slate-500">{formatBotTimeframe(item.timeframe)} · #{item.id}</p></div><span className={item.side === "long" ? "rounded-md bg-emerald-500/10 px-2 py-1 text-[9px] font-bold text-emerald-300" : "rounded-md bg-rose-500/10 px-2 py-1 text-[9px] font-bold text-rose-300"}><span className={item.side === "long" ? "font-bold text-emerald-300" : "font-bold text-rose-300"}>{item.side === "long" ? "خرید" : "فروش"}</span> · {item.leverage ?? "—"}x</span></div>
                          <div className="mt-2 grid grid-cols-2 gap-1.5"><div className="rounded-md bg-[#091722] px-2 py-1.5"><p className="text-[8px] text-slate-500">وجه تضمین</p><p className="mt-0.5 truncate font-mono text-[10px] text-slate-200" dir="ltr">{margin ? displayUsdtAmount(margin) : "—"}</p></div><div className="rounded-md bg-[#091722] px-2 py-1.5"><p className="text-[8px] text-slate-500">سود/زیان</p><p className={`mt-0.5 truncate font-mono text-[10px] font-bold ${pnlToneClass(pnl)}`} dir="ltr">{displayUsdtPnl(pnl)}</p></div></div>
                          <div className="mt-2 grid grid-cols-4 gap-1">{([{ key: "SL", kind: "stop_loss" as const, index: null }, { key: "TP1", kind: "take_profit" as const, index: 1 }, { key: "TP2", kind: "take_profit" as const, index: 2 }, { key: "TP3", kind: "take_profit" as const, index: 3 }] as const).map((level) => { const estimate = item.level_estimates?.find((row) => row.kind === level.kind && row.index === level.index); return <div key={level.key} className={`min-w-0 rounded-md px-1.5 py-1 ${level.kind === "stop_loss" ? "bg-rose-500/[0.07]" : "bg-emerald-500/[0.06]"}`}><p className={`text-[8px] font-bold ${level.kind === "stop_loss" ? "text-rose-300" : "text-emerald-300"}`}>{level.key}</p><p className="mt-0.5 truncate font-mono text-[9px] text-slate-200" dir="ltr">{estimate ? displayAmount(estimate.price, 4) : "—"}</p><p className={`mt-0.5 truncate font-mono text-[8px] ${estimate ? pnlToneClass(estimate.net_pnl) : "text-slate-500"}`} dir="ltr">{estimate ? `${displayUsdtPnl(estimate.net_pnl)} · ${displayAmount(estimate.pnl_pct, 1)}%` : "—"}</p></div>; })}</div>
                          <div className="mt-2 flex items-center justify-between gap-2"><p className={`text-[9px] font-semibold ${pnlToneClass(pnl)}`} dir="ltr">{displayPnlPercent(pnl, margin)} از مارجین</p><Button type="button" size="sm" variant="destructive" onClick={() => void closePaperPosition(item)} disabled={paperCloseLoading !== null} className="h-7 px-2 text-[9px]">{paperCloseLoading === item.id ? <Loader2 className="h-3 w-3 animate-spin" /> : null}بستن</Button></div>
                        </article>;
                      })}
                    </div>
                    <div className={paperPositionDisplayMode === "table" ? "block overflow-x-auto rounded-lg border border-white/[0.07]" : "hidden"}>
                      <table className="w-full min-w-[760px] table-fixed border-collapse text-right text-[10px]">
                        <thead className="bg-[#0b1823] text-slate-400">
                          <tr>
                            <th className="px-2 py-2 leading-4">نماد</th><th className="px-2 py-2 leading-4">تایم‌فریم</th><th className="px-2 py-2 leading-4">جهت</th>
                            <th className="px-2 py-2 leading-4">قیمت<br />ورود</th><th className="px-2 py-2 leading-4">قیمت<br />خروج لحظه‌ای</th>
                            <th className="px-2 py-2 leading-4">اهرم</th><th className="px-2 py-2 leading-4">وجه تضمین</th>
                            <th className="px-2 py-2 leading-4">حد ضرر<br />زیان خالص</th><th className="px-2 py-2 leading-4">TP1<br />سود خالص</th>
                            <th className="px-2 py-2 leading-4">TP2<br />سود خالص</th><th className="px-2 py-2 leading-4">TP3<br />سود خالص</th>
                            <th className="px-2 py-2 leading-4">سود/زیان<br />فعلی</th><th className="px-2 py-2 leading-4">عملیات</th>
                          </tr>
                        </thead>
                        <tbody>
                          {dashboardOpenPaperPositions.map((item) => (
                            <tr key={item.id} className={`border-t text-slate-200 ${Number(item.live_net_equity_pnl_estimate ?? item.net_equity_pnl) > 0 ? "border-emerald-400/10 bg-emerald-500/[0.035] hover:bg-emerald-500/[0.06]" : Number(item.live_net_equity_pnl_estimate ?? item.net_equity_pnl) < 0 ? "border-rose-400/10 bg-rose-500/[0.035] hover:bg-rose-500/[0.06]" : "border-white/[0.05] hover:bg-white/[0.025]"}`}>
                              <td className="whitespace-nowrap px-3 py-3 font-mono font-bold" dir="ltr">{item.symbol}</td>
                              <td className="whitespace-nowrap px-3 py-3 font-mono">{formatBotTimeframe(item.timeframe)}</td>
                              <td className="whitespace-nowrap px-3 py-3"><span className={item.side === "long" ? "font-bold text-emerald-300" : "font-bold text-rose-300"}>{item.side === "long" ? "خرید" : "فروش"}</span></td>
                              <td className="whitespace-nowrap px-3 py-3 font-mono" dir="ltr">{item.entry_price ? displayAmount(item.entry_price, 6) : "—"}</td>
                              <td className="whitespace-nowrap px-2 py-2 font-mono" dir="ltr"><span className="block">{item.live_mark_price ? displayAmount(item.live_mark_price, 6) : item.live_mark_status === "stale" || item.live_mark_status === "waiting" ? "در حال به‌روزرسانی قیمت" : "قیمت فعلاً در دسترس نیست"}</span></td>
                              <td className="whitespace-nowrap px-3 py-3 font-mono" dir="ltr">{item.leverage ?? "—"}x</td>
                              <td className="whitespace-nowrap px-3 py-3 font-mono" dir="ltr">{item.initial_margin_usdt ? displayUsdtAmount(item.initial_margin_usdt) : item.margin_usdt ? displayUsdtAmount(item.margin_usdt) : "—"} USDT</td>
                              <td className="whitespace-nowrap px-2 py-2 font-mono" dir="ltr"><span>{item.stop_loss ? displayAmount(item.stop_loss, 6) : "—"}</span><span className={`mt-0.5 block ${pnlToneClass(item.level_estimates?.find((level) => level.kind === "stop_loss")?.net_pnl)}`}>{item.level_estimates?.find((level) => level.kind === "stop_loss") ? `${displayUsdtPnl(item.level_estimates.find((level) => level.kind === "stop_loss")!.net_pnl)} · ${displayAmount(item.level_estimates.find((level) => level.kind === "stop_loss")!.pnl_pct, 2)}%` : "—"}</span></td>
                              <td className="whitespace-nowrap px-2 py-2 font-mono" dir="ltr">{item.level_estimates?.find((level) => level.kind === "take_profit" && level.index === 1) ? <><span>{displayAmount(item.level_estimates.find((level) => level.kind === "take_profit" && level.index === 1)!.price, 6)}</span><span className="mt-0.5 block text-emerald-300">{displayUsdtPnl(item.level_estimates.find((level) => level.kind === "take_profit" && level.index === 1)!.net_pnl)} · {displayAmount(item.level_estimates.find((level) => level.kind === "take_profit" && level.index === 1)!.pnl_pct, 2)}%</span></> : item.take_profit_progress?.find((level) => level.index === 1)?.status === "complete" ? <span className="text-emerald-300">تکمیل شد</span> : "—"}{item.take_profit_progress?.find((level) => level.index === 1)?.status === "partial" && <span className="mt-0.5 block text-[10px] text-amber-300">بسته‌شده {displayAmount(item.take_profit_progress.find((level) => level.index === 1)!.filled_quantity, 6)} / {displayAmount(item.take_profit_progress.find((level) => level.index === 1)!.target_quantity, 6)}</span>}</td>
                              <td className="whitespace-nowrap px-2 py-2 font-mono" dir="ltr">{item.level_estimates?.find((level) => level.kind === "take_profit" && level.index === 2) ? <><span>{displayAmount(item.level_estimates.find((level) => level.kind === "take_profit" && level.index === 2)!.price, 6)}</span><span className="mt-0.5 block text-emerald-300">{displayUsdtPnl(item.level_estimates.find((level) => level.kind === "take_profit" && level.index === 2)!.net_pnl)} · {displayAmount(item.level_estimates.find((level) => level.kind === "take_profit" && level.index === 2)!.pnl_pct, 2)}%</span></> : item.take_profit_progress?.find((level) => level.index === 2)?.status === "complete" ? <span className="text-emerald-300">تکمیل شد</span> : "—"}{item.take_profit_progress?.find((level) => level.index === 2)?.status === "partial" && <span className="mt-0.5 block text-[10px] text-amber-300">بسته‌شده {displayAmount(item.take_profit_progress.find((level) => level.index === 2)!.filled_quantity, 6)} / {displayAmount(item.take_profit_progress.find((level) => level.index === 2)!.target_quantity, 6)}</span>}</td>
                              <td className="whitespace-nowrap px-2 py-2 font-mono" dir="ltr">{item.level_estimates?.find((level) => level.kind === "take_profit" && level.index === 3) ? <><span>{displayAmount(item.level_estimates.find((level) => level.kind === "take_profit" && level.index === 3)!.price, 6)}</span><span className="mt-0.5 block text-emerald-300">{displayUsdtPnl(item.level_estimates.find((level) => level.kind === "take_profit" && level.index === 3)!.net_pnl)} · {displayAmount(item.level_estimates.find((level) => level.kind === "take_profit" && level.index === 3)!.pnl_pct, 2)}%</span></> : item.take_profit_progress?.find((level) => level.index === 3)?.status === "complete" ? <span className="text-emerald-300">تکمیل شد</span> : "—"}{item.take_profit_progress?.find((level) => level.index === 3)?.status === "partial" && <span className="mt-0.5 block text-[10px] text-amber-300">بسته‌شده {displayAmount(item.take_profit_progress.find((level) => level.index === 3)!.filled_quantity, 6)} / {displayAmount(item.take_profit_progress.find((level) => level.index === 3)!.target_quantity, 6)}</span>}</td>
                              <td className="whitespace-nowrap px-2 py-2 font-mono" dir="ltr">
                                {item.live_net_equity_pnl_estimate != null ? <span className="inline-flex min-w-max items-baseline gap-1 whitespace-nowrap [unicode-bidi:isolate]"><bdi className={pnlToneClass(item.live_net_equity_pnl_estimate)}>{displayUsdtPnl(item.live_net_equity_pnl_estimate)} USDT</bdi><bdi className="text-[9px] text-slate-400">{displayPnlPercent(item.live_net_equity_pnl_estimate, item.initial_margin_usdt ?? item.margin_usdt)}</bdi></span> : <span className="whitespace-nowrap text-[9px] text-amber-300">{item.live_mark_status === "stale" || item.live_mark_status === "waiting" ? "در حال به‌روزرسانی قیمت" : "قیمت فعلاً در دسترس نیست"}</span>}
                              </td>
                              <td className="whitespace-nowrap px-3 py-3">
                                <Button type="button" size="sm" variant="destructive" onClick={() => void closePaperPosition(item)} disabled={paperCloseLoading !== null} className="h-7 px-2 text-[10px]">
                                  {paperCloseLoading === item.id ? <Loader2 className="h-3 w-3 animate-spin" /> : null} بستن
                                </Button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <p className="text-[10px] leading-4 text-slate-500">برآورد خروج بر پایه عمق قابل‌مشاهده است؛ صف و نقدینگی پنهان لحاظ نمی‌شود.</p>
                  </div>
                )
              ) : displayedPaperPositions.length === 0 ? (
                <p className="rounded-lg border border-dashed border-white/10 p-3 text-xs text-slate-400">
                  در حال حاضر موقعیت باز دمو ندارید.
                </p>
              ) : (
                <div className={paperPositionDisplayMode === "cards" ? "grid gap-3 lg:grid-cols-2" : "hidden"}>
                  {displayedPaperPositions.map((item) => (
                    <article key={item.id} className={`relative min-w-0 overflow-hidden rounded-2xl border p-3 shadow-[0_8px_24px_rgba(0,0,0,0.2)] sm:p-4 ${Number(item.live_net_equity_pnl_estimate ?? item.net_equity_pnl) > 0 ? "border-emerald-400/15 bg-emerald-500/[0.045]" : Number(item.live_net_equity_pnl_estimate ?? item.net_equity_pnl) < 0 ? "border-rose-400/15 bg-rose-500/[0.045]" : "border-slate-600/30 bg-[#122333]"}`}>
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="font-mono text-sm font-bold tracking-tight text-white" dir="ltr">{item.symbol} <span className="text-slate-500">#{item.id}</span></p>
                          <p className="mt-1 text-[11px] text-slate-400">{formatBotTimeframe(item.timeframe)} · بازشده: {item.opened_at ? new Date(item.opened_at).toLocaleString("fa-IR-u-nu-latn") : "زمان ثبت نامشخص"}</p>
                        </div>
                        <div className="flex shrink-0 items-center gap-2">
                          <span className={item.side === "long" ? "rounded-md bg-emerald-500/10 px-2.5 py-1 text-[11px] font-bold text-emerald-300" : "rounded-md bg-rose-500/10 px-2.5 py-1 text-[11px] font-bold text-rose-300"}><span className={item.side === "long" ? "font-bold text-emerald-300" : "font-bold text-rose-300"}>{item.side === "long" ? "خرید" : "فروش"}</span></span>
                          <span className={item.status === "open" ? "rounded-md bg-emerald-500/10 px-2.5 py-1 text-[11px] font-bold text-emerald-300" : "rounded-md bg-slate-500/10 px-2.5 py-1 text-[11px] font-bold text-slate-300"}>{item.status === "open" ? "باز" : "بسته"}</span>
                        </div>
                      </div>
                      <div className="mt-3 grid grid-cols-2 gap-2">
                        <div className="rounded-xl border border-white/[0.07] bg-[#0a1722]/70 px-3 py-2">
                          <p className="text-[10px] text-slate-500">قیمت ورود</p>
                          <p className="mt-1 truncate font-mono text-xs font-semibold text-slate-100" dir="ltr">{item.entry_price ? displayAmount(item.entry_price, 5) : "—"}</p>
                        </div>
                        <div className="rounded-xl border border-sky-400/15 bg-sky-400/[0.045] px-3 py-2">
                          <p className="text-[10px] text-slate-500">قیمت خروج لحظه‌ای</p>
                          <p className="mt-1 truncate font-mono text-xs font-semibold text-sky-200" dir="ltr">{item.live_mark_price ? displayAmount(item.live_mark_price, 5) : item.live_mark_status === "stale" || item.live_mark_status === "waiting" ? "در حال به‌روزرسانی قیمت" : "قیمت فعلاً در دسترس نیست"}</p>
                        </div>
                      </div>
                      <div className="mt-3 rounded-xl border border-slate-500/15 bg-[#091722]/75 p-3">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[11px] text-slate-400">{item.live_mark_source === "best_bid" || item.live_mark_source === "best_ask" ? "سود/زیان خالص برآوردی" : item.live_mark_source === "last_trade_fallback" ? "بر اساس آخرین معامله" : "بر اساس آخرین کندل"}</span>
                          <div className="text-left">
                            <span className={`block font-mono text-base font-bold tabular-nums ${pnlToneClass(item.live_net_equity_pnl_estimate ?? item.net_equity_pnl)}`} dir="ltr">{displayUsdtPnl(item.live_net_equity_pnl_estimate ?? item.net_equity_pnl)} USDT</span>
                            <span className={`mt-0.5 block text-[10px] font-semibold ${pnlToneClass(item.live_net_equity_pnl_estimate ?? item.net_equity_pnl)}`} dir="ltr">{displayPnlPercent(item.live_net_equity_pnl_estimate ?? item.net_equity_pnl, item.initial_margin_usdt ?? item.margin_usdt)} از مارجین</span>
                          </div>
                        </div>
                      </div>
                      <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
                        {([{ key: "SL", kind: "stop_loss" as const, index: null, tone: "text-rose-300", surface: "border-rose-400/15 bg-rose-500/[0.055]" }, { key: "TP1", kind: "take_profit" as const, index: 1, tone: "text-emerald-300", surface: "border-emerald-400/15 bg-emerald-500/[0.055]" }, { key: "TP2", kind: "take_profit" as const, index: 2, tone: "text-emerald-300", surface: "border-emerald-400/15 bg-emerald-500/[0.055]" }, { key: "TP3", kind: "take_profit" as const, index: 3, tone: "text-emerald-300", surface: "border-emerald-400/15 bg-emerald-500/[0.055]" }] as const).map((level) => {
                          const estimate = item.level_estimates?.find((row) => row.kind === level.kind && row.index === level.index);
                          const price = estimate?.price ?? (level.kind === "stop_loss" ? item.stop_loss : item.take_profits?.[level.index! - 1]);
                          return <div key={level.key} className={`min-w-0 rounded-xl border ${level.surface} px-2.5 py-2`}>
                            <p className={`text-[10px] font-bold ${level.tone}`}>{level.key}</p>
                            <p className="mt-1 truncate font-mono text-[11px] font-semibold text-slate-100" dir="ltr">{price ? displayAmount(price, 5) : "—"}</p>
                            {estimate ? <><p className={`mt-1 max-w-full overflow-x-auto whitespace-nowrap font-mono text-[11px] font-semibold ${pnlToneClass(estimate.net_pnl)}`} dir="ltr">{displayUsdtPnl(estimate.net_pnl)} USDT</p><p className="mt-0.5 font-mono text-[9px] text-slate-400" dir="ltr">{displayAmount(estimate.pnl_pct, 1)}%</p></> : <p className="mt-1 text-[9px] text-slate-500">برآورد موجود نیست</p>}
                          </div>;
                        })}
                      </div>
                      {item.status === "open" && item.live_mark_price && (
                        <div className="mt-3 rounded-lg border border-white/[0.06] bg-black/15 p-3">
                          <div className="mb-2 flex items-center justify-between gap-2">
                            <span className="text-[11px] font-semibold text-slate-300">پیشرفت قیمت به اهداف و حد ضرر</span>
                            <span className="text-[10px] text-slate-500">بر اساس قیمت خروج تخمینی</span>
                          </div>
                          <div className="space-y-2.5">
                            {(item.take_profits ?? []).map((target, index) => {
                              const progress = getPriceLevelProgress(item.side, item.entry_price, item.live_mark_price, target, "target");
                              return (
                                <div key={`tp-${index}`}>
                                  <div className="mb-1 flex items-center justify-between gap-2 text-[10px]">
                                    <span className="text-slate-400">هدف {index + 1} · {displayAmount(target, 5)}</span>
                                    <b className="font-mono text-emerald-300" dir="ltr">{progress == null ? "—" : `${progress.toFixed(1)}%`}</b>
                                  </div>
                                  <div className="h-1.5 overflow-hidden rounded-full bg-white/[0.08]"><div className="h-full rounded-full bg-emerald-400 transition-[width]" style={{ width: `${progress ?? 0}%` }} /></div>
                                </div>
                              );
                            })}
                            {item.stop_loss && (() => {
                              const progress = getPriceLevelProgress(item.side, item.entry_price, item.live_mark_price, item.stop_loss, "stop");
                              return <div><div className="mb-1 flex items-center justify-between gap-2 text-[10px]"><span className="text-slate-400">نزدیکی به حد ضرر · {displayAmount(item.stop_loss, 5)}</span><b className="font-mono text-rose-300" dir="ltr">{progress == null ? "—" : `${progress.toFixed(1)}%`}</b></div><div className="h-1.5 overflow-hidden rounded-full bg-white/[0.08]"><div className="h-full rounded-full bg-rose-400 transition-[width]" style={{ width: `${progress ?? 0}%` }} /></div></div>;
                            })()}
                          </div>
                        </div>
                      )}
                      <details className="mt-2 rounded-lg border border-white/[0.05] bg-white/[0.015] px-3 py-2">
                        <summary className="cursor-pointer text-[11px] font-medium text-slate-400">جزئیات موقعیت و هزینه‌ها</summary>
                        <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3">
                        <div className="rounded-lg border border-white/[0.05] bg-white/[0.02] p-2"><p className="text-[10px] text-slate-500">قیمت ورود</p><p className="mt-1 font-mono text-xs font-semibold text-slate-100" dir="ltr">{item.entry_price ? displayAmount(item.entry_price, 4) : "—"}</p></div>
                        <div className="rounded-lg border border-white/[0.05] bg-white/[0.02] p-2"><p className="text-[10px] text-slate-500">قیمت آخرین معامله</p><p className="mt-1 font-mono text-xs font-semibold text-slate-100" dir="ltr">{item.live_last_trade_price ? displayAmount(item.live_last_trade_price, 4) : "—"}</p></div>
                        <div className="rounded-lg border border-white/[0.05] bg-white/[0.02] p-2"><p className="text-[10px] text-slate-500">قیمت خروج تخمینی</p><p className="mt-1 font-mono text-xs font-semibold text-slate-100" dir="ltr">{item.live_mark_price ? displayAmount(item.live_mark_price, 4) : "—"}</p></div>
                        <div className="rounded-lg border border-white/[0.05] bg-white/[0.02] p-2"><p className="text-[10px] text-slate-500">آخرین به‌روزرسانی قیمت</p><p className="mt-1 font-mono text-xs font-semibold text-slate-100" dir="ltr">{item.live_mark_at ? new Date(item.live_mark_at).toLocaleTimeString("fa-IR-u-nu-latn") : item.live_mark_status === "stale" || item.live_mark_status === "waiting" ? "در حال به‌روزرسانی" : "قیمت فعلاً در دسترس نیست"}</p></div>
                        <div className="rounded-lg border border-white/[0.05] bg-white/[0.02] p-2"><p className="text-[10px] text-slate-500">حد ضرر</p><p className="mt-1 font-mono text-xs font-semibold text-slate-100" dir="ltr">{item.stop_loss ? displayAmount(item.stop_loss, 4) : "—"}</p></div>
                        <div className="rounded-lg border border-white/[0.05] bg-white/[0.02] p-2"><p className="text-[10px] text-slate-500">اهداف سود</p><p className="mt-1 font-mono text-xs font-semibold text-slate-100" dir="ltr">{item.take_profits?.length ? item.take_profits.map((target) => displayAmount(target, 4)).join(" / ") : "—"}</p></div>
                        <div className="rounded-lg border border-white/[0.05] bg-white/[0.02] p-2"><p className="text-[10px] text-slate-500">وجه تضمین پایه درگیر</p><p className="mt-1 font-mono text-xs font-semibold text-slate-100" dir="ltr">{item.margin_usdt ? displayUsdtAmount(item.margin_usdt) : "—"} USDT</p></div>
                        <div className="rounded-lg border border-white/[0.05] bg-white/[0.02] p-2"><p className="text-[10px] text-slate-500">اهرم</p><p className="mt-1 font-mono text-xs font-semibold text-slate-100" dir="ltr">{item.leverage ?? "—"}x</p></div>
                        <div className="rounded-lg border border-white/[0.05] bg-white/[0.02] p-2"><p className="text-[10px] text-slate-500">سود/زیان قطعی</p><p className={`mt-1 font-mono text-xs font-semibold ${pnlToneClass(item.realized_pnl)}`} dir="ltr">{displayUsdtPnl(item.realized_pnl)} USDT</p></div>
                        <div className="rounded-lg border border-white/[0.05] bg-white/[0.02] p-2"><p className="text-[10px] text-slate-500">سود/زیان شناور خالصِ شبیه‌سازی‌شده در آخرین کندل</p><p className={`mt-1 font-mono text-xs font-semibold ${pnlToneClass(item.unrealized_pnl)}`} dir="ltr">{displayUsdtPnl(item.unrealized_pnl)} USDT</p></div><div className="rounded-lg border border-white/[0.05] bg-white/[0.02] p-2"><p className="text-[10px] text-slate-500">کارمزد تخمینی خروج</p><p className="mt-1 font-mono text-xs font-semibold text-slate-200" dir="ltr">{item.unrealized_exit_fee_estimate == null ? "—" : `${displayUsdtAmount(item.unrealized_exit_fee_estimate)} USDT`}</p></div><div className="rounded-lg border border-white/[0.05] bg-white/[0.02] p-2"><p className="text-[10px] text-slate-500">لغزش تخمینی خروج</p><p className="mt-1 font-mono text-xs font-semibold text-slate-200" dir="ltr">{item.unrealized_exit_slippage_estimate == null ? "—" : `${displayUsdtAmount(item.unrealized_exit_slippage_estimate)} USDT`}</p></div>
                        <div className="rounded-lg border border-white/[0.05] bg-white/[0.02] p-2"><p className="text-[10px] text-slate-500">حجم باقی‌مانده</p><p className="mt-1 font-mono text-xs font-semibold text-slate-100" dir="ltr">{item.remaining_quantity ? displayAmount(item.remaining_quantity, 6) : "—"}</p></div>
                        </div>
                      </details>
                      {item.status === "open" && (
                        <div className="mt-3 flex justify-end">
                          <Button type="button" variant="destructive" onClick={() => void closePaperPosition(item)} disabled={paperCloseLoading !== null} className="h-9 px-4 text-xs">
                            {paperCloseLoading === item.id ? <Loader2 className="h-3 w-3 animate-spin" /> : null}
                            بستن موقعیت دمو
                          </Button>
                        </div>
                      )}
                    </article>
                  ))}
                </div>
              )}
            </div>
            <div data-bot-section="cost-ledger" className="overflow-hidden rounded-xl border border-white/[0.08] bg-[#182a3b] p-3 sm:p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="h-2 w-2 rounded-full bg-[#d6ad60]" />
                    <h4 className="text-xs font-bold text-white">هزینه‌های جانبی حساب دمو</h4>
                  </div>
                  <p className="mt-1 text-xs leading-5 text-slate-400">این بخش فقط هزینه‌هایی را نشان می‌دهد که مدرک قابل بررسی داشته باشند؛ اعداد اینجا جدا از سود و زیان معاملات هستند.</p>
                </div>
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2">
                <div className="rounded-lg border border-white/[0.06] bg-black/15 p-3">
                  <p className="text-[11px] text-slate-400">هزینه تأییدشده</p>
                  <p className="mt-1 text-sm font-bold text-white">{(paperCostSummary?.charge_count ?? 0) > 0 ? `${paperCostSummary?.charge_count} مورد` : "هنوز ثبت نشده"}</p>
                </div>
                <div className="rounded-lg border border-white/[0.06] bg-black/15 p-3">
                  <p className="text-[11px] text-slate-400">وضعیت بررسی</p>
                  <p className="mt-1 text-sm font-bold text-sky-200">{paperCostSummary?.reconciliation_required ? "نیازمند تطبیق" : "موردی برای تطبیق نیست"}</p>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-2 rounded-lg border border-amber-300/10 bg-amber-300/[0.04] px-3 py-2">
                <ShieldCheck className="h-4 w-4 shrink-0 text-amber-200" />
                <p className="text-[11px] leading-5 text-amber-100/80">
                  {paperCostSummary?.reconciliation_required
                    ? "برخی هزینه‌ها مدرک دارند اما هنوز با گردش حساب صرافی تطبیق نهایی نشده‌اند؛ فعلاً از سود و زیان کم نشده‌اند."
                    : "در این نشست هزینه جانبی تأییدشده‌ای ثبت نشده است. این به معنی صفر بودن کارمزدهای معاملاتی نیست؛ کارمزد شبیه‌سازی‌شده در محاسبه هر معامله لحاظ می‌شود."}
                </p>
              </div>
              <div className="mt-3 space-y-1.5">
                {paperCostEventsLoading && paperCostEvents.length === 0
                  ? <div className="flex items-center gap-2 py-3 text-xs text-slate-400"><Loader2 className="h-3.5 w-3.5 animate-spin" /> دریافت دفتر مالی...</div>
                  : paperCostEvents.length === 0
                    ? <p className="rounded-lg border border-dashed border-white/10 p-3 text-xs leading-6 text-slate-400">رویداد هزینه جانبی ثبت نشده است (جزئیات در تب راهنما).</p>
                    : paperCostEvents.map((event) => (
                      <div key={event.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/[0.05] bg-white/[0.02] px-2.5 py-2">
                        <div className="min-w-0 flex-1">
                          <p className="text-xs font-semibold text-slate-200">
                            {event.event_kind === "evidence_snapshot" ? "ثبت وضعیت هزینه‌ها" : "هزینه دارای مرجع"}
                            <span className="mr-2 text-slate-400">{event.event_kind === "evidence_snapshot" ? "بررسی وضعیت" : "جزئیات هزینه"}</span>
                          </p>
                          <p className="mt-0.5 break-all text-[11px] text-slate-400">
                            {event.amount && event.currency ? <span className="font-mono text-amber-100" dir="ltr">{displayAmount(event.amount, 8)} {event.currency} · </span> : null}
                            ثبت‌شده در تریدمون
                            {event.verification_reference ? ` · مرجع: ${event.verification_reference}` : ""}
                            
                          </p>
                        </div>
                        <time className="font-mono text-[11px] text-slate-400" dir="ltr">{event.observed_at ? new Date(event.observed_at).toLocaleString("fa-IR-u-nu-latn") : "—"}</time>
                      </div>
                    ))}
              </div>
              {paperCostHasMore ? (
                <div className="mt-2 flex justify-center">
                  <Button type="button" variant="outline" size="sm" disabled={paperCostEventsLoading} onClick={() => void loadPaperCostEvents(true)} className="h-8 border-white/10 text-[11px] text-slate-300">
                    {paperCostEventsLoading ? <Loader2 className="ml-1 h-3 w-3 animate-spin" /> : null}
                    نمایش رویدادهای قدیمی‌تر
                  </Button>
                </div>
              ) : null}
              <p className="mt-2 text-[11px] text-slate-600">این دفتر فقط خواندنی است. ثبت رویداد به‌تنهایی به معنی برداشت وجه یا تأیید نهایی صرافی نیست.</p>
            </div>
            <div data-bot-section="events" className="rounded-xl border border-white/[0.08] bg-[#182a3b] p-3">
              <div className="mb-2 flex items-center justify-between gap-2">
                <div>
                  <h4 className="text-xs font-bold text-slate-200">سوابق فعالیت ربات</h4>
                  <p className="mt-1 text-[11px] text-slate-400">سوابق فعالیت ربات؛ به‌روزرسانی خودکار هر 15 ثانیه</p>
                </div>
              </div>
              {paperEvents.length === 0
                ? <p className="rounded-lg border border-dashed border-white/10 p-3 text-xs text-slate-400">هنوز رویدادی برای این نشست ثبت نشده است.</p>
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
                      const directionCounts = payload.ranked_direction_counts && typeof payload.ranked_direction_counts === "object"
                        ? payload.ranked_direction_counts as Record<string, unknown>
                        : {};
                      const longCandidates = typeof directionCounts.long === "number" ? directionCounts.long : null;
                      const shortCandidates = typeof directionCounts.short === "number" ? directionCounts.short : null;
                      const errorCode = typeof payload.error_code === "string" ? payload.error_code : "";
                      const activeState = typeof payload.active === "boolean" ? payload.active : null;
                      const autoEntryCreated = typeof payload.created === "boolean" ? payload.created : null;
                      const entryMode = payload.entry_mode === "automatic" ? "automatic" : payload.entry_mode === "manual" ? "manual" : null;
                      const candleFills = Array.isArray(payload.fills) ? payload.fills as Array<Record<string, unknown>> : [];
                      const quoteFillDetails = candleFills.map((fill) => {
                        const price = typeof fill.price === "string" ? fill.price : "";
                        const quantity = typeof fill.quantity === "string" ? fill.quantity : "";
                        const reason = fill.reason === "take_profit" ? "حد سود" : fill.reason === "stop_loss" ? "حد ضرر" : "خروج";
                        return price && quantity ? `${reason} ${quantity} @ ${price}` : "";
                      }).filter(Boolean).join(" · ");
                      const quoteTimestamp = typeof payload.quote_timestamp === "string" ? payload.quote_timestamp : "";
                      const quoteLastTrade = typeof payload.last_trade_price === "string" ? payload.last_trade_price : "";
                      const quoteBestBid = typeof payload.best_bid === "string" ? payload.best_bid : "";
                      const quoteBestAsk = typeof payload.best_ask === "string" ? payload.best_ask : "";
                      const remainingQuantity = typeof payload.remaining_quantity === "string" ? payload.remaining_quantity : "";
                      const quoteTargetPrice = typeof payload.target_price === "string" ? payload.target_price : "";
                      const requestedQuantity = typeof payload.requested_quantity === "string" ? payload.requested_quantity : "";
                      const availableQuantity = typeof payload.available_quantity === "string" ? payload.available_quantity : "";
                      const unfilledQuantity = typeof payload.unfilled_quantity === "string" ? payload.unfilled_quantity : "";
                      const quoteReason = typeof payload.reason === "string" ? errorText(payload.reason) : "";
                      const quoteDataQuality = event.event_type === "quote_data_quality";
                      const tradeAgeSeconds = typeof payload.trade_age_seconds === "number" ? payload.trade_age_seconds : null;
                      const bookAgeSeconds = typeof payload.book_age_seconds === "number" ? payload.book_age_seconds : null;
                      const stopLossWaitsForFreshTrade = payload.stop_loss_waits_for_fresh_trade === true;
                      const candleClosed = payload.closed === true;
                      const ambiguousIntrabar = payload.ambiguous_intrabar === true;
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
                      const title = event.event_type === "quote_exit" ? (candleClosed ? "بستن موقعیت با قیمت لحظه‌ای" : "خروج بخشی از موقعیت با قیمت لحظه‌ای")
                        : event.event_type === "quote_exit_ambiguous" ? "ابهام در خروج لحظه‌ای؛ اجرای معامله متوقف شد"
                        : event.event_type === "quote_exit_blocked" ? "خروج لحظه‌ای به‌دلیل عمق ناکافی متوقف شد"
                        : event.event_type === "candle_update" ? (ambiguousIntrabar ? "ابهام برخورد حد سود و ضرر؛ موقعیت باز ماند" : candleClosed ? "بستن خودکار موقعیت دمو" : candleFills.length ? "مدیریت خودکار موقعیت دمو" : "به‌روزرسانی قیمت")
                        : event.event_type === "paper_entry" ? (entryMode === "automatic" ? "ورود خودکار دمو" : entryMode === "manual" ? "ورود دمو با تأیید شما" : "ورود دمو · نوع ثبت نامشخص")
                        : event.event_type === "paper_manual_close" ? "بستن دمو با تأیید شما"
                        : event.event_type === "opportunity_scan" ? "اسکن پس‌زمینه ثبت‌شده" 
                        : event.event_type === "opportunity_detected" ? "فرصت تازه شناسایی شد"
                        : event.event_type === "opportunity_scan_error" ? "خطا در بررسی فرصت‌ها"
                        : event.event_type === "opportunity_scan_toggled" ? "تغییر وضعیت اسکن پس‌زمینه" 
                        : event.event_type === "paper_entry_rejected" ? "ورود مسدودشده"
                        : event.event_type === "quote_data_quality" ? (event.payload?.issue === "executable_orderbook_unavailable" ? "دفتر سفارش لحظه‌ای در دسترس نبود" : "آخرین معامله قدیمی است (دفتر سفارش فعال)")
                        : event.event_type === "worker_error" ? "خطا در بررسی خودکار"
                        : event.event_type === "worker_blocked" ? "توقف ایمن بررسی"
                        : event.event_type === "risk_settings_updated" ? "تغییر تنظیمات ریسک"
                        : event.event_type === "paper_auto_entry_toggled" ? "تغییر ورود خودکار"
                        : event.event_type === "paper_auto_entry_scan" ? "چرخه ورود خودکار Paper"
                        : event.event_type === "paper_kill_switch_toggled" ? "تغییر توقف ورودهای جدید"
                        : event.event_type === "paper_session_started" ? "شروع حساب دمو"
                        : event.event_type === "paper_session_stopped" ? "توقف حساب دمو"
                        : event.event_type === "paper_execution_costs_updated" ? "به‌روزرسانی برآورد هزینه دمو"
                        : event.event_type === "paper_auto_entry_disabled" ? "توقف موقت ورود خودکار دمو"
                        : event.event_type === "paper_entry_blocked" ? "ورود دمو متوقف شد"
                        : event.event_type === "paper_settings_updated" ? "به‌روزرسانی تنظیمات دمو"
                        : "رویداد ثبت‌شده";
                      return (
                        <div key={event.id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-lg border border-white/[0.05] bg-white/[0.02] px-2.5 py-2">
                          <div className="min-w-0 flex-1">
                            <p className="text-xs font-semibold text-slate-200">{title}{symbol ? <span className="mr-2 font-mono text-slate-400" dir="ltr">{symbol}</span> : null}</p>
                            <p className="mt-0.5 text-[11px] text-slate-400">{timeframe}{typeof candidate.direction === "string" ? ` · ${candidate.direction === "long" ? "خرید" : candidate.direction === "short" ? "فروش" : candidate.direction}` : ""}{typeof candidate.confidence === "number" ? ` · امتیاز تحلیل ${candidate.confidence}٪` : ""}{fills !== null ? ` · ${fills} معامله دمو` : ""}{scanned !== null ? ` · ${scanned} نماد بررسی‌شده، ${screenable ?? 0} قابل بررسی` : ""}{longCandidates !== null || shortCandidates !== null ? ` · فرص رتبه‌بندی‌شده: ${longCandidates ?? 0} خرید / ${shortCandidates ?? 0} فروش` : ""}{errorCode ? ` · ${errorText(errorCode)}` : ""}{activeState !== null ? ` · ${activeState ? "فعال" : "غیرفعال"}` : ""}{autoEntryCreated !== null ? ` · ${autoEntryCreated ? "موقعیت ثبت شد" : "ورودی ثبت نشد"}` : ""}{maxPositions !== null ? ` · حداکثر معاملات باز: ${maxPositions}` : ""}{riskProfile ? ` · ${riskProfile === "conservative" ? "محتاطانه" : "ریسک‌پذیر"}` : ""}{allocation ? ` · تخصیص: ${allocation} USDT` : ""}{leverageCap !== null ? ` · ضریب: ${leverageCap}x` : ""}{breakevenPreference !== null ? ` · انتقال حد ضرر پس از هدف اول: ${breakevenPreference ? "روشن" : "خاموش"}` : ""}{riskPerTrade ? ` · ریسک معامله: ${riskPerTrade}%` : ""}{stopLoss ? ` · حد ضرر: ${stopLoss}` : ""}{quoteLastTrade ? ` · آخرین معامله: ${quoteLastTrade}` : ""}{quoteBestBid ? ` · بهترین خرید: ${quoteBestBid}` : ""}{quoteBestAsk ? ` · بهترین فروش: ${quoteBestAsk}` : ""}{remainingQuantity ? ` · حجم باقی‌مانده: ${remainingQuantity}` : ""}{quoteTargetPrice ? ` · قیمت هدف: ${quoteTargetPrice}` : ""}{requestedQuantity ? ` · حجم هدف: ${requestedQuantity}` : ""}{availableQuantity ? ` · حجم قابل‌اجرا: ${availableQuantity}` : ""}{unfilledQuantity ? ` · حجم تأمین‌نشده: ${unfilledQuantity}` : ""}{quoteFillDetails ? ` · اجرای ثبت‌شده: ${quoteFillDetails}` : ""}{quoteTimestamp ? ` · زمان دفتر سفارش: ${new Date(quoteTimestamp).toLocaleTimeString("fa-IR-u-nu-latn")}` : ""}{quoteReason ? ` · علت: ${quoteReason}` : ""}{quoteDataQuality ? ` · سن معامله: ${tradeAgeSeconds !== null ? Math.round(tradeAgeSeconds)+" ثانیه" : "نامشخص"} · سن دفتر سفارش: ${bookAgeSeconds !== null ? bookAgeSeconds.toFixed(1)+" ثانیه" : "نامشخص"} · حد ضرر: ${stopLossWaitsForFreshTrade ? "منتظر داده تازه" : "بررسی شد"}` : ""}{ambiguousIntrabar ? " · ترتیب واقعی برخورد از OHLC مشخص نبود؛ هیچ Fill حدسی ثبت نشد" : ""}{breakevenActivated ? " · انتقال حد ضرر به سر‌به‌سر فعال شد" : ""}{blockedReasons.length ? ` · ${blockedReasons.map(autoEntryReasonLabel).join("، ")}` : ""}{event.position_id ? ` · موقعیت #${event.position_id}` : ""}</p>
                          </div>
                          <time className="font-mono text-[11px] text-slate-400" dir="ltr">{event.created_at ? new Date(event.created_at).toLocaleString("fa-IR-u-nu-latn") : "—"}</time>
                        </div>
                      );
                    })}
                  </div>}
            </div>
            <div data-bot-section="opportunities" className="rounded-xl border border-white/[0.08] bg-[#182a3b] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 id="bot-opportunities" className="text-xs font-bold text-slate-200">فرصت‌های معاملاتی نوبیتکس</h4>
                  <p className="mt-1 text-xs text-slate-400">بازار فقط با درخواست شما و بر اساس تنظیمات ذخیره‌شده بررسی می‌شود؛ محاسبه حجم و ریسک خودکار است و ثبت هر موقعیت همچنان به تأیید شما نیاز دارد.</p>
                  <p className="mt-1 text-[11px] leading-5 text-slate-400">«بررسی فرصت‌ها» فقط تحلیل را اجرا می‌کند. پس از آن، مبلغ واقعی پیشنهادی را ببینید و برای ثبت موقعیت دمو جداگانه تأیید کنید.</p>
                </div>
                <button type="button" onClick={(event) => { event.preventDefault(); void loadPaperOpportunities(); }} disabled={paperOpportunityLoading || paperSession.status !== "active"} className="inline-flex h-10 min-w-[170px] items-center justify-center gap-2 rounded-xl bg-[#d6ad60] px-4 text-sm font-black text-[#111720] shadow-[0_6px_18px_rgba(0,0,0,0.16)] transition-all hover:-translate-y-0.5 hover:bg-[#e2c17e] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e2c17e] disabled:cursor-not-allowed disabled:opacity-50">
                  {paperOpportunityLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                  بررسی فرصت‌ها
                </button>
              </div>
              {paperOpportunities ? (
                <>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-center sm:grid-cols-5">
                    <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-xs text-slate-400">درخواست تحلیل تازه</p><p className="mt-1 font-mono text-sm text-white">{paperOpportunities.analysis_attempt_count}</p></div>
                    <div className="rounded-lg border border-white/[0.06] p-2"><p className="text-xs text-slate-400">سیگنال‌های پیدا شده</p><p className="mt-1 font-mono text-sm text-white">{paperOpportunities.candidate_count}</p></div>
                    <div className="rounded-lg border border-emerald-500/10 p-2"><p className="text-xs text-slate-400">قابل بررسی</p><p className="mt-1 font-mono text-sm text-emerald-300">{paperOpportunities.screenable_count}</p></div>
                    <div className="rounded-lg border border-amber-500/10 p-2"><p className="text-xs text-slate-400">سمت بازار غیرفعال</p><p className="mt-1 font-mono text-sm text-amber-200">{paperOpportunities.market_side_blocked_count}</p></div>
                    <div className="rounded-lg border border-amber-500/10 p-2"><p className="text-xs text-slate-400">ردشده در فیلترها</p><p className="mt-1 font-mono text-sm text-amber-200">{paperOpportunities.blocked_count}</p></div>
                  </div>
                  <p className="mt-2 text-xs leading-5 text-slate-400">
                    بررسی بر اساس نمادها و بازه‌های زمانی انتخاب‌شده شما انجام شده است.
                  </p>
                  <p className="mt-1 text-xs leading-5 text-slate-400">
                    مرجع آماری: <b className="text-white">{paperOpportunities.historical_benchmark_source === "production_server" ? "گزارش تجمیعی سرور تریدمون" : paperOpportunities.historical_benchmark_source === "local_fallback" ? "سرور در دسترس نبود؛ داده محلی" : "داده محلی"}</b>
                    {" · "}نمونه آماری: <b className="font-mono text-white" dir="ltr">{paperOpportunities.historical_sample_size} / {paperOpportunities.historical_requested_sample_size}</b>
                    {" · "}آمار سیگنال‌های بسته‌شده تریدمون است، نه معاملات اجراشده ربات؛ فقط برای رتبه‌بندی است و تضمین سود نیست.
                    {paperOpportunities.cached ? " · نتیجه از کش اسکن بازیابی شد؛ درخواست تازه‌ای به موتور تحلیل ارسال نشد" : ""}
                  </p>
                  {(paperEntryLoading || paperRiskPreviewLoading) && (
                    <div className="mt-3 rounded-lg border border-amber-400/20 bg-amber-400/[0.045] px-3 py-2 text-xs leading-5 text-amber-100">
                      {paperEntryLoading ? `در حال ثبت موقعیت ${paperEntryLoading.split("-")[0]} هستیم؛ برای جلوگیری از ثبت هم‌زمان، دکمه‌های ثبت دیگر تا پایان این عملیات موقتاً غیرفعال‌اند.` : `در حال محاسبه پیش‌نمایش ${paperRiskPreviewLoading?.split("-")[0]} هستیم؛ محاسبه دیگری هم‌زمان اجرا نمی‌شود.`}
                    </div>
                  )}
                  {paperOpportunities.ranked_candidates.some((item) => !paperPositions.some((position) => position.status === "open" && position.symbol.toUpperCase() === item.market_symbol.toUpperCase())) ? (
                    <div className="mt-3 space-y-2">
                      {paperOpportunities.ranked_candidates
                        .filter((item) => !paperPositions.some((position) => position.status === "open" && position.symbol.toUpperCase() === item.market_symbol.toUpperCase()))
                        .map((item) => (
                        <div key={`${item.ticker}-${item.timeframe}`} className="rounded-lg border border-emerald-500/10 bg-emerald-500/[0.03] p-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-mono text-xs font-bold text-white" dir="ltr">{item.market_symbol || item.ticker}</span>
                            <span className="flex items-center gap-2 text-xs text-slate-400"><span>{formatBotTimeframe(item.timeframe)}</span><span className={item.direction === "long" ? "rounded-md bg-emerald-500/10 px-2 py-0.5 font-bold text-emerald-300" : "rounded-md bg-rose-500/10 px-2 py-0.5 font-bold text-rose-300"}>{item.direction === "long" ? "خرید" : "فروش"}</span></span>
                            <span title="امتیاز رتبه‌بندی تاریخی از 100 است؛ احتمال موفقیت یا درصد اطمینان سیگنال نیست." className="cursor-help text-xs text-emerald-300">امتیاز رتبه‌بندی: {item.screening_score ?? "—"} از 100</span>
                          </div>
                          {item.market_side_enabled === false && <p className="mt-2 w-full rounded-md border border-amber-400/15 bg-amber-400/[0.04] px-2 py-1.5 text-right text-[11px] leading-5 text-amber-200">سیگنال پیدا شده است، اما سمت {item.direction === "long" ? "خرید" : "فروش"} این بازار در نوبیتکس غیرفعال است؛ موقعیت نمایش داده می‌شود ولی ثبت آن ممکن نیست.</p>}
                          <div className="mt-2 flex flex-wrap justify-end gap-2">
                            <button type="button" onClick={(event) => { event.preventDefault(); void openPaperOpportunity(item); }} disabled={item.market_side_enabled === false || !paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperDailyRisk?.paper_auto_entry_enabled || paperEntryLoading !== null || paperRiskPreviewLoading !== null || paperPositions.filter((position) => position.status === "open").length >= (paperRiskSettings?.max_concurrent_positions ?? 5)} title={item.market_side_enabled === false ? "سمت معامله در بازار نوبیتکس فعال نیست" : !paperRiskSettings || paperRiskDraftDirty ? "تنظیمات ریسک را ذخیره کنید" : !paperExecutionCosts ? "برآورد هزینه را ذخیره کنید" : paperDailyRisk?.paper_auto_entry_enabled ? "ابتدا ورود خودکار را متوقف کنید" : paperPositions.filter((position) => position.status === "open").length >= (paperRiskSettings?.max_concurrent_positions ?? 5) ? "سقف موقعیت‌های باز تکمیل شده است" : "ثبت موقعیت دمو"} className="inline-flex min-h-9 items-center gap-1 rounded-md bg-[#c6a15b] px-3 text-xs font-bold text-[#030712] transition-colors hover:bg-[#d0ad6c] disabled:cursor-not-allowed disabled:opacity-50">{paperEntryLoading === `${item.market_symbol}-${item.timeframe}` ? <><Loader2 className="h-3 w-3 animate-spin" /> در حال ثبت...</> : paperRiskPreviewLoading === `${item.market_symbol}-${item.timeframe}` ? <><Loader2 className="h-3 w-3 animate-spin" /> در حال محاسبه...</> : "ثبت موقعیت دمو"}</button>
                            {(!paperRiskSettings || paperRiskDraftDirty || !paperExecutionCosts || paperDailyRisk?.paper_auto_entry_enabled || paperPositions.filter((position) => position.status === "open").length >= (paperRiskSettings?.max_concurrent_positions ?? 5)) && <p className="mt-1 text-right text-xs leading-5 text-amber-200">{!paperRiskSettings || paperRiskDraftDirty ? "ابتدا تنظیمات سرمایه و ریسک را ذخیره کنید." : !paperExecutionCosts ? "برآورد هزینه را ذخیره کنید." : paperDailyRisk?.paper_auto_entry_enabled ? "ابتدا ورود خودکار را متوقف کنید." : `${paperPositions.filter((position) => position.status === "open").length} از ${paperRiskSettings?.max_concurrent_positions ?? 5} موقعیت مجاز باز است؛ برای ورود جدید، سقف را در تنظیمات افزایش دهید یا یک موقعیت را ببندید.`}</p>}
                          </div>
                          {paperRiskPreview?.key === `${item.market_symbol}-${item.timeframe}` && (
                            <div className="mt-3 rounded-xl border border-sky-400/20 bg-sky-400/[0.045] p-3">
                              <p className="text-xs font-bold text-sky-100">حجم پیشنهادی این موقعیت · فقط پیش‌نمایش</p>
                              <div className="mt-2 grid grid-cols-2 gap-3 sm:grid-cols-4">
                                <div><p className="text-[10px] text-slate-400">وجه تضمین پایه (برآورد)</p><p className="mt-1 font-mono tabular-nums text-sm font-bold text-white" dir="ltr">{displayUsdtAmount(paperRiskPreview.data.margin_required_usdt)} USDT</p></div>
                                <div><p className="text-[10px] text-slate-400">زیان تا حد ضرر</p><p className="mt-1 font-mono tabular-nums text-sm font-bold text-white" dir="ltr">{displayUsdtAmount(paperRiskPreview.data.estimated_stop_loss_usdt)} USDT</p></div>
                                <div><p className="text-[10px] text-slate-400">مقدار دارایی</p><p className="mt-1 font-mono tabular-nums text-sm font-bold text-white" dir="ltr">{displayAmount(paperRiskPreview.data.quantity, 6)}</p></div>
                              </div>
                              <p className="mt-2 text-[10px] leading-5 text-slate-400">مقدار نهایی هنگام ثبت، با تحلیل تازه و عمق واقعی دفتر سفارش دوباره محاسبه می‌شود. حداقل مبلغ سفارش صرافی مستقل از وجه تضمین محاسبه می‌شود.</p>
                            </div>
                          )}
                          <div className="mt-2 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                            <span className="text-slate-400">اطمینان: <b className="text-white">{item.confidence}٪</b></span>
                            <span className="text-slate-400">RR خالص: <b className="text-white">{displayAmount(String(item.rr_net), 2)}</b></span>
                            <span className="text-slate-400">ورود تحلیلی: <b className="font-mono text-white" dir="ltr">{displayAmount(String(item.price), 3)}</b></span>
                            <span className="text-slate-400">{item.historical_evidence.match_level === "unavailable" ? "شواهد تاریخی هم‌گروه: در دسترس نیست" : <>نتایج قطعی: <b className="text-white">{item.historical_evidence.decided} از {item.historical_evidence.signals}</b> · نمونه R خالص مدل‌شده: <b className="text-white">{item.historical_evidence.realized_net_r_sample}</b> · {item.historical_evidence.sample_sufficient ? "نمونه کافی" : "نمونه محدود"}</>}</span>
                          </div>
                          <details className="mt-2 rounded-lg border border-white/[0.06] bg-black/10 px-3 py-2">
                            <summary className="cursor-pointer text-xs font-medium text-slate-300">جزئیات سابقه و کیفیت آماری</summary>
                            <p className="mt-2 text-xs leading-6 text-slate-400">
                              امتیاز رتبه‌بندی، احتمال موفقیت نیست و از ترکیب نرخ موفقیت تعدیل‌شده (40٪)، نسبت سود به زیان (25٪)، میانگین سود مورد انتظار (20٪)، نسبت سود کل به زیان کل (10٪) و افت سرمایه (5٪) ساخته می‌شود. · میزان شباهت سوابق: {historicalMatchLabel(item.historical_evidence.match_level)} · رسیدن به هدف از کل سیگنال‌ها: {item.historical_evidence.signal_success_rate_pct === null ? "—" : `${displayAmount(String(item.historical_evidence.signal_success_rate_pct), 1)}٪`} · رسیدن به هدف در نتایج قطعی: {item.historical_evidence.win_rate_pct === null ? "—" : `${displayAmount(String(item.historical_evidence.win_rate_pct), 1)}٪`} · {item.regime === "range" ? "بازار رنج" : item.regime === "trend" ? "بازار روندی" : item.regime}
                              {" · "}{item.strategy === "swing" ? "سوئینگ" : item.strategy}
                              {" · "}{item.risk_profile === "conservative" ? "ریسک محافظه‌کار" : "ریسک تهاجمی"}
                              {" · "}R:R برنامه‌ریزی‌شده: {item.historical_evidence.avg_planned_rr_net === null ? "—" : displayAmount(String(item.historical_evidence.avg_planned_rr_net), 2)}
                              {" · "}امید R پس از هزینه اجرای مدل‌شده: {item.historical_evidence.net_expectancy_r === null ? "—" : `${displayAmount(String(item.historical_evidence.net_expectancy_r), 2)}R`}
                              {" · "}PF: {item.historical_evidence.profit_factor === null ? "—" : displayAmount(String(item.historical_evidence.profit_factor), 2)}
                              {" · "}افت سرمایه تاریخی: {item.historical_evidence.max_drawdown_r === null ? "—" : `${displayAmount(String(item.historical_evidence.max_drawdown_r), 2)}R`}
                            </p>
                          </details>
                        </div>
                      ))}
                    </div>
                  ) : <p className="mt-3 text-xs text-slate-400">{paperOpportunities.candidate_count === 0 ? "در این بررسی سیگنال مناسبی پیدا نشد. جزئیات بررسی را در گزارش زیر ببینید." : "سیگنال‌ها اطلاعات کافی برای بررسی نهایی نداشتند؛ دوباره بازار را بررسی کنید."}</p>}
                  {paperOpportunities.blocked_candidates.length > 0 && (
                    <details className="mt-3 rounded-lg border border-amber-500/10 bg-amber-500/[0.025] p-3">
                      <summary className="cursor-pointer text-xs font-semibold text-amber-100/90">مواردی که فعلاً شرایط ثبت را ندارند · {paperOpportunities.blocked_candidates.length}</summary>
                      <div className="max-h-44 space-y-2 overflow-y-auto">
                        {paperOpportunities.blocked_candidates.map((item) => (
                          <div key={`${item.market_symbol}-${item.timeframe}`} className="border-b border-white/[0.05] pb-2 last:border-0 last:pb-0">
                            <div className="flex flex-wrap items-center justify-between gap-2"><p className="font-mono text-xs text-slate-300" dir="ltr">{item.market_symbol || item.ticker} · {formatBotTimeframe(item.timeframe)}</p>{item.direction && <span className={item.direction === "long" ? "rounded-md bg-emerald-500/10 px-2 py-0.5 text-[11px] font-bold text-emerald-300" : "rounded-md bg-rose-500/10 px-2 py-0.5 text-[11px] font-bold text-rose-300"}>{item.direction === "long" ? "خرید" : "فروش"}</span>}</div>
                            <p className="mt-1 text-xs leading-5 text-amber-100/70">{(item.screening_reasons || []).map(screeningReasonLabel).join("، ") || "از فیلتر نهایی عبور نکرد"}</p>
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                  {paperOpportunities.analysis_diagnostics.length > 0 && (
                    <details className="mt-3 rounded-lg border border-white/[0.07] bg-black/10 p-3">
                      <summary className="cursor-pointer text-xs font-semibold text-slate-300">جزئیات بررسی سیگنال‌ها · {paperOpportunities.analysis_diagnostics.length} مورد از {paperOpportunities.analysis_attempt_count} بررسی</summary>
                      <div className="max-h-52 space-y-1 overflow-y-auto">
                        {paperOpportunities.analysis_diagnostics.map((item, index) => (
                          <div key={`${item.symbol}-${item.timeframe}-${index}`} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-white/[0.04] py-1 last:border-0">
                            <span className="font-mono text-xs text-slate-300" dir="ltr">{item.symbol} · {formatBotTimeframe(item.timeframe)}</span>
                            <span className="text-xs text-amber-200/80">{analysisReasonLabel(item.reason)}</span>
                            {item.engine && (
                              <div className="w-full text-xs leading-5 text-slate-400">
                                <span dir="ltr">
                                  {item.engine.source_requested || "nobitex"}{item.engine.source_used && item.engine.source_used !== item.engine.source_requested ? " → " + item.engine.source_used : ""} · {item.engine.market_type || "futures"} · {item.engine.risk_profile || "aggressive"} · {item.engine.strategy_used || item.engine.strategy || "swing"}
                                </span>
                                <span className="mr-2" dir="ltr">
                                  {item.engine.direction === "long" ? "خرید" : item.engine.direction === "short" ? "فروش" : item.engine.direction || "—"} · {item.engine.signal || "—"} · score {item.engine.score ?? "—"} · ADX {item.engine.adx ?? "—"} · آرا {item.engine.votes_long ?? 0}/{item.engine.votes_short ?? 0}/{item.engine.votes_neutral ?? 0}
                                  {item.engine.required_votes !== undefined ? ` · required ${item.engine.required_votes}` : ""}
                                </span>
                                {item.engine.is_fallback === true && <span className="mr-2 text-amber-200">· داده از منبع جایگزین است؛ برای ربات تعهدی پذیرفته نمی‌شود</span>}
                                {item.engine.analysis_result_missing === true && <span className="mr-2 text-amber-200">· خروجی تحلیل تولید نشده؛ لاگ API علت را ثبت می‌کند</span>}
                                {item.engine.adx_ok === false && <span className="mr-2 text-amber-200">· ADX زیر حد لازم</span>}
                                {item.engine.explanation && <p className="text-slate-400">{item.engine.explanation}</p>}
                                {item.engine.engine_reasons?.length ? <p className="text-slate-400">{item.engine.engine_reasons.join("، ")}</p> : null}
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                  <p className="mt-2 text-xs leading-5 text-amber-200/80">رتبه فقط شاخص غربال‌گری است، نه احتمال سود یا تضمین بازدهی. با انتخاب «ثبت موقعیت دمو»، تحلیل، محدودیت حساب، عمق بازار و ریسک دوباره بررسی می‌شود؛ هیچ سفارش واقعی ارسال نمی‌شود.</p>
                  {paperOpportunities.analysis_errors.length > 0 && <p className="mt-1 text-xs text-slate-400">خطای کلی تحلیل: {paperOpportunities.analysis_errors.map((item) => item.symbol).join("، ")}</p>}
                </>
              ) : <p className="mt-3 text-xs text-slate-400">برای مشاهده فرصت‌های غربال‌شده، دکمه بررسی فرصت‌ها را بزنید.</p>}
            </div>
            <div data-bot-section="report" className="rounded-xl border border-white/[0.08] bg-[#182a3b] p-3">
              <div className="mb-3 flex items-center justify-between gap-2">
                <div><h4 id="bot-report" className="text-xs font-bold text-slate-200">گزارش عملکرد حساب دمو</h4><p className="mt-1 text-xs text-slate-400">بازه گزارش: ۳۰ روز اخیر؛ سوابق رویدادها و دفتر هزینه‌ها در نمای داشبورد قرار دارند.</p></div>
                {paperReportLoading && <Loader2 className="h-3.5 w-3.5 animate-spin text-[#d6ad60]" />}
              </div>
              {paperReport ? (
                <>
                  <div className="mb-3 rounded-lg border border-white/[0.06] bg-black/10 p-3">
                    <div className="mb-2 flex items-center justify-between text-xs">
                      <span className="text-slate-400">ترکیب معاملات بسته‌شده</span>
                      <span className="font-mono text-slate-300" dir="ltr">{paperReport.auditable_closed_trades} / {paperReport.closed_trades} قابل بررسی</span>
                    </div>
                    {paperReport.closed_trades > 0 ? (
                      <>
                        <svg viewBox="0 0 300 24" role="img" aria-label={`برد ${paperReport.wins} معامله و باخت ${paperReport.losses} معامله`} className="h-6 w-full" preserveAspectRatio="none">
                          <rect x="0" y="4" width="300" height="16" rx="8" fill="#263445" />
                          <rect x="0" y="4" width={300 * paperReport.wins / Math.max(1, paperReport.auditable_closed_trades)} height="16" rx="8" fill="#34d399" />
                          {paperReport.losses > 0 && <rect x={300 * paperReport.wins / Math.max(1, paperReport.auditable_closed_trades)} y="4" width={300 * paperReport.losses / Math.max(1, paperReport.auditable_closed_trades)} height="16" rx="8" fill="#f87171" />}
                        </svg>
                        <div className="mt-2 flex flex-wrap justify-between gap-2 text-xs">
                          <span className="text-emerald-300">برد: {paperReport.wins}</span>
                          <span className="text-red-300">باخت: {paperReport.losses}</span>
                          <span className="text-slate-400">بدون نتیجه قطعی: {Math.max(0, paperReport.auditable_closed_trades - paperReport.wins - paperReport.losses)} · موارد نیازمند بررسی: {paperReport.mismatched_closed_trades} · اطلاعات کافی نیست: {Math.max(0, paperReport.unreconciled_closed_trades - paperReport.mismatched_closed_trades)}</span>
                        </div>
                      </>
                    ) : <p className="text-xs text-slate-400">پس از بسته‌شدن نخستین معامله، نمودار نتایج نمایش داده می‌شود.</p>}
                  </div>
                  <div className="grid grid-cols-1 min-[420px]:grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-4" aria-label="شاخص‌های عملکرد">
                    {[
                      { label: "معاملات بسته‌شده", value: String(paperReport.closed_trades), tone: "text-white", note: paperReport.auditable_closed_trades + " قابل بررسی" },
                      { label: "نرخ برد", value: paperReport.win_rate_pct === null ? "—" : displayAmount(paperReport.win_rate_pct, 2) + "٪", tone: paperReport.win_rate_pct === null ? "text-slate-400" : "text-emerald-300", note: "از معاملات قابل بررسی" },
                      { label: "سود/زیان پس از کارمزد اجرا", value: paperReport.auditable_closed_trades === 0 ? "—" : displayUsdtPnl(paperReport.net_closed_pnl) + " USDT", tone: paperReport.auditable_closed_trades === 0 ? "text-slate-400" : pnlToneClass(paperReport.net_closed_pnl), note: paperReport.auditable_closed_trades === 0 ? "هنوز معامله بسته‌شده قابل بررسی ندارید" : "نتیجه کامل چرخه معاملات بسته‌شده در بازه" },
                      { label: "بازده معاملات بسته در ۳۰ روز", value: reportReturnPct === null ? "—" : displayPnl(String(reportReturnPct), 2) + "٪", tone: reportReturnPct === null ? "text-slate-400" : pnlToneClass(String(reportReturnPct)), note: reportReturnPct !== null ? "سود خالص معاملات بسته نسبت به سرمایه ابتدای بازه" : paperReport.auditable_closed_trades === 0 ? "پس از ثبت معامله بسته قابل بررسی" : paperReport.period_boundary_trade_count > 0 ? "معامله‌ای از قبل باز بوده؛ مبنای ابتدای بازه مشخص نیست" : "سرمایه ابتدای بازه یا دامنه هزینه‌ها قابل تأیید نیست" },
                      { label: "میانگین خالص هر معامله", value: paperReport.expectancy_per_closed_trade === null ? "—" : displayUsdtPnl(paperReport.expectancy_per_closed_trade) + " USDT", tone: paperReport.expectancy_per_closed_trade === null ? "text-slate-400" : pnlToneClass(paperReport.expectancy_per_closed_trade), note: "میانگین سود یا زیان معاملات بسته" },
                      { label: "ضریب سودآوری", value: paperReport.profit_factor === null ? "—" : displayAmount(paperReport.profit_factor, 2), tone: "text-white", note: "سود ناخالص ÷ زیان ناخالص" },
                      { label: "بیشترین افت بر اساس معاملات بسته‌شده", value: paperReport.drawdown_available && paperReport.max_drawdown_pct !== null ? displayAmount(paperReport.max_drawdown_pct, 2) + "٪" : "—", tone: "text-white", note: paperReport.drawdown_available && paperReport.max_drawdown_usdt !== null ? displayUsdtAmount(paperReport.max_drawdown_usdt) + " USDT" : paperReport.period_boundary_trade_count > 0 ? "معامله‌ای از قبلِ شروع بازه عبور کرده؛ مبنای دوره نامشخص است" : "داده کافی نیست" },
                    ].map((item) => (
                      <div key={item.label} className="flex min-h-[96px] min-w-0 flex-col justify-between rounded-xl border border-white/[0.07] bg-black/[0.10] p-3">
                        <p className="text-[10px] leading-4 text-slate-400">{item.label}</p>
                        <p className={"mt-2 max-w-full overflow-x-auto whitespace-nowrap font-mono text-base font-bold tabular-nums " + item.tone} dir="ltr">{item.value}</p>
                        <p className="mt-2 text-[10px] leading-4 text-slate-500">{item.note}</p>
                      </div>
                    ))}
                  </div>
                  <div className="mt-3">
                    <p className="mb-2 text-[10px] font-semibold text-slate-400">هزینه‌های اجرای شبیه‌سازی</p>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                      <div className="min-w-0 rounded-xl border border-white/[0.06] bg-black/[0.08] p-3">
                        <p className="text-[10px] text-slate-400">کارمزد Fillهای ۳۰ روز</p>
                        <p className="mt-2 max-w-full overflow-x-auto whitespace-nowrap font-mono text-sm font-bold text-slate-200" dir="ltr">{!paperReport.period_costs_complete ? "داده زمانی کافی نیست" : paperReport.simulated_fill_fees === null ? "—" : displayUsdtAmount(paperReport.simulated_fill_fees) + " USDT"}</p>
                      </div>
                      <div className="min-w-0 rounded-xl border border-white/[0.06] bg-black/[0.08] p-3">
                        <p className="text-[10px] text-slate-400">لغزش ثبت‌شده Fillهای ۳۰ روز</p>
                        <p className="mt-2 max-w-full overflow-x-auto whitespace-nowrap font-mono text-sm font-bold text-slate-200" dir="ltr">{!paperReport.period_costs_complete ? "داده زمانی کافی نیست" : paperReport.simulated_fill_slippage === null ? "—" : displayUsdtAmount(paperReport.simulated_fill_slippage) + " USDT"}</p>
                      </div>
                      <div className="min-w-0 rounded-xl border border-white/[0.06] bg-black/[0.08] p-3">
                        <p className="text-[10px] text-slate-400">هزینه تمدید ثبت‌شده در موقعیت‌ها</p>
                        <p className="mt-2 max-w-full overflow-x-auto whitespace-nowrap text-sm font-bold text-slate-200">{!paperReport.renewal_fee_scope_complete ? "اطلاعات کافی نیست" : paperReport.renewal_fees_detected === null ? "—" : displayUsdtAmount(paperReport.renewal_fees_detected) + " USDT"}</p>
                        <p className="mt-1 text-[10px] leading-4 text-slate-500">از سود گزارش کسر نشده؛ دفتر هزینه جانبی جداگانه است.</p>
                      </div>
                    </div>
                  </div>
                  <p className="mt-3 text-[10px] leading-4 text-slate-500">سود پس از کارمزد اجراست؛ هزینه تمدید و هزینه‌های تطبیق‌نشده جدا هستند. افت فقط از معاملات بسته‌شده محاسبه می‌شود.</p>
                </>
              ) : <p className="text-xs text-slate-400">گزارش پس از ثبت معاملات دمو محاسبه می‌شود.</p>}
            </div>
          </div>
        )}
      </div>

      <Dialog open={confirmation !== null} onOpenChange={(open) => { if (!open && !confirmationLoading) setConfirmation(null); }}>
        <DialogContent className="max-w-md border border-[#d6ad60]/25 bg-[#142232] text-white">
          <DialogHeader className="pl-0">
            <DialogTitle className="flex items-center gap-2 text-sm font-bold text-white"><AlertTriangle className="h-5 w-5 text-amber-200" />{confirmation?.title}</DialogTitle>
            <DialogDescription className="whitespace-pre-line rounded-lg border border-white/[0.06] bg-black/10 p-3 text-xs leading-6 text-slate-200">{confirmation?.description}</DialogDescription>
          </DialogHeader>
          <DialogFooter className="border-white/10 bg-[#182a3b]">
            <Button type="button" variant="outline" disabled={confirmationLoading} onClick={() => setConfirmation(null)} className="h-10 border-white/10 text-xs text-slate-200">انصراف</Button>
            <Button type="button" disabled={confirmationLoading} onClick={async () => { if (!confirmation) return; setConfirmationLoading(true); try { await confirmation.onConfirm(); } finally { setConfirmationLoading(false); } }} className="h-10 bg-[#c6a15b] text-xs font-bold text-[#111720] hover:bg-[#d0ad6c]">{confirmationLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : null}{confirmation?.confirmLabel}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>{pendingTabSwitch !== null && (<div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" role="dialog" aria-modal="true" aria-labelledby="unsaved-tab-guard-title"><div className="w-full max-w-md rounded-2xl border border-[#d6ad60]/35 bg-[#101d2a] p-5 text-right shadow-2xl"><h3 id="unsaved-tab-guard-title" className="text-sm font-bold text-[#e2c17e]">تغییرات ذخیره‌نشده دارید</h3><p className="mt-2 text-xs leading-6 text-slate-300">پیش از خروج از تب تنظیمات، وضعیت تغییرات بخش‌های زیر را مشخص کنید:</p><ul className="mt-2 space-y-1 rounded-lg border border-white/[0.08] bg-[#0b1822] px-3 py-2 text-xs text-slate-200">{mainDirty && <li>• تنظیمات اصلی</li>}{demoDirty && <li>• تنظیمات دمو</li>}{mainAutoLeverageDirty && <li>• اهرم خودکار</li>}</ul><div className="mt-4 flex flex-wrap items-center justify-end gap-2"><Button type="button" variant="outline" disabled={mainSettingsSaving || settingsSaving} onClick={() => setPendingTabSwitch(null)} className="h-9 border-white/15 px-3 text-xs text-slate-200 hover:bg-white/[0.05]">انصراف</Button><Button type="button" variant="outline" disabled={mainSettingsSaving || settingsSaving} onClick={() => { const target = pendingTabSwitch; if (!target) return; if (mainSettingsDraftDirty && mainSettings) setMainSettingsDraft(mainSettings); if (mainAutoLeverageDirty) setMainAutoLeverage(savedMainAutoLeverage); if (settingsDirty) discardAllBotSettings(); setPendingTabSwitch(null); if (target === "reports") setReportsSubtab(activeAccountMode === "paper" ? "demo" : "main"); setActiveBotView(target); }} className="h-9 border-rose-400/30 px-3 text-xs text-rose-200 hover:bg-rose-500/10">نادیده گرفتن تغییرات</Button><Button type="button" disabled={mainSettingsSaving || settingsSaving} onClick={async () => { const target = pendingTabSwitch; if (!target) return; if (mainSettingsDraftDirty || mainAutoLeverageDirty) { const ok = await saveMainSettings(); if (!ok) return; } if (settingsDirty) { const ok = await saveAllBotSettings(); if (!ok) return; } setPendingTabSwitch(null); if (target === "reports") setReportsSubtab(activeAccountMode === "paper" ? "demo" : "main"); setActiveBotView(target); }} className="h-9 bg-[#d6ad60] px-4 text-xs font-bold text-[#111720] hover:bg-[#e2c17e]">ذخیره و ادامه</Button></div></div></div>)}      <ExternalPositionCloseDialog
        position={selectedExternalClosePosition}
        quote={externalCloseQuote}
        previewLoading={externalClosePreviewLoading}
        previewError={externalCloseError}
        canClose={Boolean(externalCloseQuote) && !externalClosePreviewLoading && !externalCloseError}
        submitting={externalCloseSubmitting}
        onClose={dismissExternalPositionClose}
        onConfirm={confirmExternalPositionClose}
      />
          <MainOrderDryRunModal open={mainDryRunOpen} onClose={() => setMainDryRunOpen(false)} symbol={typeof dryRunPlan?.symbol === "string" ? dryRunPlan.symbol : mainSettings?.symbols?.[0] ?? null} direction={dryRunPlan?.direction === "long" || dryRunPlan?.direction === "short" ? dryRunPlan.direction : null} entryPrice={typeof dryRunPlan?.entry_price === "string" || typeof dryRunPlan?.entry_price === "number" ? dryRunPlan.entry_price : null} leverage={typeof dryRunPlan?.leverage === "string" || typeof dryRunPlan?.leverage === "number" ? dryRunPlan.leverage : mainSettings?.max_leverage !== undefined && mainSettings?.max_leverage !== "" ? mainSettings.max_leverage : null} positionSize={typeof dryRunPlan?.position_size === "string" || typeof dryRunPlan?.position_size === "number" ? dryRunPlan.position_size : null} notionalUsdt={typeof dryRunPlan?.notional_usdt === "string" || typeof dryRunPlan?.notional_usdt === "number" ? dryRunPlan.notional_usdt : null} requiredMarginUsdt={typeof dryRunPlan?.required_margin_usdt === "string" || typeof dryRunPlan?.required_margin_usdt === "number" ? dryRunPlan.required_margin_usdt : null} stopLoss={typeof dryRunPlan?.stop_loss === "string" || typeof dryRunPlan?.stop_loss === "number" ? dryRunPlan.stop_loss : null} takeProfits={Array.isArray(dryRunPlan?.take_profits) ? (dryRunPlan.take_profits as Array<string | number | null>) : null} feeRatePerSidePct={0.13} preflight={mainDryRunData && typeof mainDryRunData.preflight === "object" && mainDryRunData.preflight !== null ? (mainDryRunData.preflight as MainDryRunPreflightSummary) : null} dryRunStatus={typeof mainDryRunData?.status === "string" ? mainDryRunData.status : typeof mainDryRunData?.dry_run_status === "string" ? mainDryRunData.dry_run_status : null} gateBlocker={typeof mainDryRunData?.gate_blocker === "string" ? mainDryRunData.gate_blocker : null} loading={mainDryRunLoading} error={mainDryRunError} executionAuthorized={mainGateStatus?.execution_authorized === true} liveOrdersEnabled={mainGateStatus?.live_orders_enabled === true} orderSubmitted={mainDryRunData?.order_submitted === true && mainDryRunData?.status !== "entry_canceled_unfilled"} onConfirmManualEntry={handleConfirmMainManualEntry} submitting={mainEntrySubmitting} availableMarginUsdt={typeof dryRunPlan?.available_margin_usdt === "string" || typeof dryRunPlan?.available_margin_usdt === "number" ? dryRunPlan.available_margin_usdt : (walletTotalsUsdt?.margin_active_usdt ?? null)} minNotionalUsdt={typeof dryRunPlan?.min_notional_usdt === "string" || typeof dryRunPlan?.min_notional_usdt === "number" ? dryRunPlan.min_notional_usdt : null} insufficientMargin={dryRunPlan?.insufficient_margin === true} />
      </div>
    </section>
  );
}

function BotIcon() {
  return <Wallet className="h-5 w-5" />;
}
