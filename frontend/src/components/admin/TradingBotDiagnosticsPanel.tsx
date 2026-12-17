"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, Download, RefreshCw, ShieldCheck, Copy, Search } from "lucide-react";
import { getToken } from "@/lib/auth";
import { Button } from "@/components/ui/button";

type EventRow = { event_id:number; event_key:string; event_type:string; user_id:number; session_id:number; position_id:number|null; created_at:string|null; payload:Record<string,unknown> };
type Report = {
 diagnostic_schema_version:number; generated_at:string; window_hours:number; truncated:boolean;
 summary:{active_sessions:number;open_positions:number;closed_positions_in_window:number;users_in_recent_sessions:number;events_in_window_returned:number;fills_in_window:number;cost_events_in_window:number;worker_errors:number;worker_blocked:number;entry_rejections:number;opportunity_scans:number;gross_realized_pnl_usdt:string;session_realized_pnl_usdt:string;net_realized_pnl_usdt:string;session_unrealized_pnl_usdt:string;net_unrealized_pnl_usdt:string;simulated_fill_fees_usdt:string;simulated_fill_slippage_usdt:string;events_by_type:Record<string,number>};
 sessions:Array<Record<string,unknown>>; user_summaries:Array<Record<string,unknown>>;
 open_positions:Array<Record<string,unknown>>; recent_closed_positions:Array<Record<string,unknown>>;
 fills:Array<Record<string,unknown>>; events:EventRow[]; security:Record<string,boolean>
};
const labels:Record<string,string>={worker_error:"خطای پردازش",worker_blocked:"توقف ایمن",paper_entry:"ورود دمو",paper_manual_close:"بستن دستی",paper_entry_rejected:"ورود ردشده",opportunity_scan:"اسکن فرصت‌ها",paper_auto_entry_toggled:"تغییر ورود خودکار",paper_kill_switch_toggled:"تغییر کلید توقف",candle_update:"به‌روزرسانی کندل",risk_settings_updated:"تغییر ریسک"};
const fmt=(v:string|null)=>v?new Date(v).toLocaleString("fa-IR"):"—";
const json=(v:unknown)=>JSON.stringify(v,null,2) ?? "null";
const fmtUsdt=(value:unknown)=>{
 const number=Number(value);
 if(!Number.isFinite(number))return "—";
 const digits=Math.abs(number)>0&&Math.abs(number)<0.01?3:2;
 return new Intl.NumberFormat("en-US",{minimumFractionDigits:digits,maximumFractionDigits:digits}).format(number);
};

export function TradingBotDiagnosticsPanel(){
 const [hours,setHours]=useState(24),[report,setReport]=useState<Report|null>(null),[loading,setLoading]=useState(false),[error,setError]=useState(""),[query,setQuery]=useState(""),[kind,setKind]=useState("all"),[notice,setNotice]=useState(""),[eventsPage,setEventsPage]=useState(0);
 const load=useCallback(async()=>{
  const token=getToken(); if(!token){setError("نشست مدیر معتبر نیست.");return;}
  setLoading(true);setError("");
  try{const base=process.env.NEXT_PUBLIC_API_URL||"http://127.0.0.1:8000";
   const res=await fetch(`${base}/admin/trading-bot/diagnostics?hours=${hours}&limit=300`,{headers:{Authorization:`Bearer ${token}`},cache:"no-store"});
   const data=await res.json().catch(()=>({}));if(!res.ok)throw new Error(data.detail||"دریافت گزارش ناموفق بود.");setReport(data);
  }catch(e){setError(e instanceof Error?e.message:"دریافت گزارش ناموفق بود.");}finally{setLoading(false);}
 },[hours]);
 useEffect(()=>{void Promise.resolve().then(load);},[load]);
 useEffect(()=>{
  const timer=window.setInterval(()=>{if(document.visibilityState==="visible")void load();},60000);
  return ()=>window.clearInterval(timer);
 },[load]);
 const rows=useMemo(()=> (report?.events||[]).filter(e=>{
  if(kind!=="all"&&e.event_type!==kind)return false;const q=query.trim().toLowerCase();return !q||[e.user_id,e.session_id,e.position_id,e.event_type,e.event_key,json(e.payload)].some(v=>String(v??"").toLowerCase().includes(q));
 }),[report,kind,query]);
 const pageSize=10;
 const pageCount=Math.max(1,Math.ceil(rows.length/pageSize));
 const pagedRows=rows.slice(eventsPage*pageSize,(eventsPage+1)*pageSize);
 const exportJson=()=>{if(!report)return;const url=URL.createObjectURL(new Blob([json(report)],{type:"application/json;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download=`trademun-bot-diagnostics-${new Date().toISOString().slice(0,10)}.json`;a.click();URL.revokeObjectURL(url);setNotice("گزارش JSON آماده شد.");};
 const copy=async()=>{if(!report)return;try{await navigator.clipboard.writeText(json(report));setNotice("گزارش کپی شد.");}catch{setError("کپی ممکن نشد؛ خروجی JSON را دریافت کنید.");}};
 type SummaryCountKey = Exclude<keyof Report["summary"], "events_by_type" | "session_realized_pnl_usdt" | "session_unrealized_pnl_usdt">;
 const cards: Array<[string, SummaryCountKey]>=[["نشست‌های فعال","active_sessions"],["موقعیت‌های باز","open_positions"],["کاربران فعال","users_in_recent_sessions"],["خطاهای Worker","worker_errors"],["توقف‌های ایمن","worker_blocked"],["Fillهای ثبت‌شده","fills_in_window"],["معاملات بسته‌شده","closed_positions_in_window"],["ورودهای ردشده","entry_rejections"],["اسکن فرصت‌ها","opportunity_scans"]];
 return <div dir="rtl" className="space-y-4 text-right">
  <section className="rounded-2xl border border-white/10 bg-[#0b151f] p-4">
   <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="flex items-center gap-2 text-base font-bold text-white"><Activity className="h-5 w-5 text-[#d6ad60]"/> پایش عملکرد ربات معامله‌گر</h2><p className="mt-1 text-xs leading-6 text-slate-400">گزارش عملیاتی Paper Trading همه کاربران؛ شامل خطاها، توقف‌های ایمن، موقعیت‌ها و تنظیمات غیرمحرمانه.</p></div>
    <div className="flex flex-wrap gap-2"><select value={hours} onChange={e=>{setHours(Number(e.target.value));setEventsPage(0);}} className="h-9 rounded-lg border border-white/10 bg-[#101d2a] px-3 text-xs text-white"><option value={6}>۶ ساعت</option><option value={24}>۲۴ ساعت</option><option value={72}>۳ روز</option><option value={168}>۷ روز</option></select><Button size="sm" variant="outline" onClick={()=>void load()} disabled={loading} className="border-white/10"><RefreshCw className="ml-1 h-3.5 w-3.5"/>به‌روزرسانی</Button><Button size="sm" onClick={exportJson} disabled={!report} className="bg-[#d6ad60] text-[#101827]"><Download className="ml-1 h-3.5 w-3.5"/>خروجی JSON</Button><Button size="sm" variant="outline" onClick={()=>void copy()} disabled={!report} className="border-white/10"><Copy className="ml-1 h-3.5 w-3.5"/>کپی</Button></div>
   </div>{report?<p className="mt-2 text-[10px] text-slate-500">آخرین دریافت: {fmt(report.generated_at)} · نسخه گزارش {report.diagnostic_schema_version||1}</p>:null}
   {report?.truncated?<p className="mt-2 rounded-lg border border-amber-400/20 bg-amber-400/5 p-2 text-[11px] text-amber-200">تعداد رکوردها به سقف خروجی رسیده؛ بازه کوتاه‌تری انتخاب کنید.</p>:null}
  </section>
  {error?<p role="alert" className="rounded-xl border border-rose-400/20 bg-rose-400/5 p-3 text-xs text-rose-200">{error}</p>:null}
  {notice?<p role="status" className="rounded-xl border border-emerald-400/20 bg-emerald-400/5 p-3 text-xs text-emerald-200">{notice}</p>:null}
  <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">{cards.map(([label,key])=><div key={key} className="rounded-xl border border-white/10 bg-[#0b151f] p-3"><p className="text-[10px] text-slate-400">{label}</p><p className="mt-1 font-mono text-xl font-bold text-white" dir="ltr">{report?.summary?.[key]??"—"}</p></div>)}</div>
  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
   {[
    ["سود ناخالص تحقق‌یافته",report?.summary.gross_realized_pnl_usdt],
    ["سود خالص تحقق‌یافته",report?.summary.net_realized_pnl_usdt],
    ["کارمزد Fillها",report?.summary.simulated_fill_fees_usdt],
    ["لغزش Fillها",report?.summary.simulated_fill_slippage_usdt],
   ].map(([label,value])=><div key={label} className="rounded-xl border border-white/10 bg-[#0b151f] p-3"><p className="text-[10px] text-slate-400">{label}</p><p className="mt-1 font-mono text-sm font-bold text-white" dir="ltr">{fmtUsdt(value??"0")} USDT</p></div>)}
  </div>
  <p className="rounded-lg border border-white/10 bg-[#0b151f] px-3 py-2 text-[10px] text-slate-400">سود تحقق‌یافته نشست‌های گزارش: <b className="font-mono text-slate-200" dir="ltr">{fmtUsdt(report?.summary?.session_realized_pnl_usdt)} USDT</b> · سود باز: <b className="font-mono text-slate-200" dir="ltr">{fmtUsdt(report?.summary?.session_unrealized_pnl_usdt)} USDT</b></p>
  <section className="rounded-2xl border border-white/10 bg-[#0b151f] p-4"><div className="mb-3 flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-bold text-white">رویدادها و خطاهای اخیر</h3><span className="text-[10px] text-slate-500">{rows.length.toLocaleString("fa-IR")} رکورد</span></div>
   <div className="mb-3 grid gap-2 sm:grid-cols-[1fr_180px]"><div className="relative"><Search className="absolute right-3 top-2.5 h-4 w-4 text-slate-500"/><input value={query} onChange={e=>{setQuery(e.target.value);setEventsPage(0);}} placeholder="جستجوی کاربر، نشست، نماد یا علت خطا" className="h-9 w-full rounded-lg border border-white/10 bg-[#101d2a] pr-9 pl-3 text-xs text-white"/></div><select value={kind} onChange={e=>{setKind(e.target.value);setEventsPage(0);}} className="h-9 rounded-lg border border-white/10 bg-[#101d2a] px-3 text-xs text-white"><option value="all">همه رویدادها</option>{Object.entries(labels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></div>
   {loading&&!report?<p className="py-8 text-center text-xs text-slate-400">در حال دریافت گزارش…</p>:rows.length===0?<p className="rounded-lg bg-[#101d2a] p-4 text-center text-xs text-slate-500">در این بازه رویدادی ثبت نشده است.</p>:<div className="space-y-2">{pagedRows.map(e=>{const p=e.payload||{};const fail=e.event_type==="worker_error";const config=(p.analysis_configuration||{}) as Record<string,unknown>;const symbols=Array.isArray(config.symbols)?config.symbols.join(", "):"—";const frames=Array.isArray(config.analyzer_timeframes)?config.analyzer_timeframes.join(", "):"—";const scanSummary=e.event_type==="opportunity_scan"?`نامزد ${String(p.candidate_count??0)} · قابل بررسی ${String(p.screenable_count??0)} · مسدود ${String(p.blocked_count??0)} · خطا ${String(p.analysis_error_count??0)}`:String(p.error_code??p.stage??p.reason??"—");const displaySymbol=String(p.symbol??p.market_symbol??(e.event_type==="opportunity_scan"?symbols:"—"));const displayFrame=String(p.timeframe??(e.event_type==="opportunity_scan"?frames:"—"));return <details key={e.event_id} className="rounded-xl border border-white/[0.07] bg-[#101d2a] p-3"><summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-2"><div><span className={`rounded-md px-2 py-1 text-[10px] font-bold ${fail?"bg-rose-400/10 text-rose-200":e.event_type==="worker_blocked"?"bg-amber-400/10 text-amber-200":"bg-sky-400/10 text-sky-200"}`}>{labels[e.event_type]||e.event_type}</span><p className="mt-2 text-[10px] text-slate-400">کاربر {e.user_id} · نشست {e.session_id} · موقعیت {e.position_id??"—"} · {displaySymbol} · {displayFrame}</p></div><div className="text-left text-[10px] text-slate-400">{fmt(e.created_at)}<p className="mt-1 text-slate-300">{scanSummary}</p></div></summary><pre className="mt-3 max-h-80 overflow-auto rounded-lg bg-black/30 p-3 text-left text-[10px] leading-5 text-slate-300" dir="ltr">{json(e)}</pre></details>})}</div>}
   {rows.length>pageSize?<div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.07] pt-3"><span className="text-[10px] text-slate-400">صفحه {eventsPage+1} از {pageCount} · نمایش {eventsPage*pageSize+1} تا {Math.min((eventsPage+1)*pageSize,rows.length)} از {rows.length} رویداد</span><div className="flex items-center gap-2"><Button size="sm" variant="outline" disabled={eventsPage===0} onClick={()=>setEventsPage(page=>Math.max(0,page-1))} className="h-8 border-white/10 px-3 text-[10px]">قبلی</Button><Button size="sm" variant="outline" disabled={eventsPage>=pageCount-1} onClick={()=>setEventsPage(page=>Math.min(pageCount-1,page+1))} className="h-8 border-white/10 px-3 text-[10px]">بعدی</Button></div></div>:null}
  </section>
  <section className="rounded-2xl border border-white/10 bg-[#0b151f] p-4"><h3 className="mb-3 text-sm font-bold text-white">سلامت ربات به تفکیک کاربر</h3><div className="overflow-x-auto"><table className="w-full min-w-[620px] text-right text-[10px]"><thead className="text-slate-500"><tr><th className="p-2">شناسه کاربر</th><th className="p-2">نشست فعال</th><th className="p-2">موقعیت باز</th><th className="p-2">خطای Worker</th><th className="p-2">ورود ردشده</th><th className="p-2">اسکن</th><th className="p-2">معامله بسته</th><th className="p-2">Fill</th><th className="p-2">سود ناخالص</th><th className="p-2">سود خالص</th><th className="p-2">سود باز خالص</th><th className="p-2">کارمزد</th><th className="p-2">لغزش</th><th className="p-2">کل رویدادها</th></tr></thead><tbody>{(report?.user_summaries||[]).map((u)=><tr key={String(u.user_id)} className="border-t border-white/[0.07] text-slate-300"><td className="p-2 font-mono" dir="ltr">{String(u.user_id)}</td><td className="p-2">{String(u.active_sessions??0)}</td><td className="p-2">{String(u.open_positions??0)}</td><td className="p-2 text-rose-200">{String(u.worker_errors??0)}</td><td className="p-2 text-amber-200">{String(u.entry_rejections??0)}</td><td className="p-2">{String(u.opportunity_scans??0)}</td><td className="p-2">{String(u.closed_positions??0)}</td><td className="p-2">{String(u.fills??0)}</td><td className="p-2 font-mono" dir="ltr">{fmtUsdt(u.gross_realized_pnl_usdt??"0")}</td><td className="p-2 font-mono" dir="ltr">{fmtUsdt(u.net_realized_pnl_usdt??"0")}</td><td className="p-2 font-mono" dir="ltr">{fmtUsdt(u.unrealized_pnl_usdt??"0")}</td><td className="p-2 font-mono" dir="ltr">{fmtUsdt(u.simulated_fill_fees_usdt??"0")}</td><td className="p-2 font-mono" dir="ltr">{fmtUsdt(u.simulated_fill_slippage_usdt??"0")}</td><td className="p-2">{String(u.events??0)}</td></tr>)}</tbody></table></div>{!report?.user_summaries?.length?<p className="text-xs text-slate-500">داده‌ای برای تفکیک کاربران وجود ندارد.</p>:null}</section>
  <section className="rounded-2xl border border-white/10 bg-[#0b151f] p-4"><h3 className="mb-3 text-sm font-bold text-white">نشست‌های ربات</h3><div className="space-y-2">{(report?.sessions||[]).map((s)=><div key={String(s.session_id)} className="grid gap-2 rounded-lg border border-white/[0.07] bg-[#101d2a] p-3 text-[10px] sm:grid-cols-4"><div><p className="text-slate-500">کاربر / نشست</p><p className="mt-1 font-mono text-slate-200" dir="ltr">{String(s.user_id)} / {String(s.session_id)}</p></div><div><p className="text-slate-500">وضعیت</p><p className="mt-1 text-slate-200">{String(s.status)}</p></div><div><p className="text-slate-500">ارزش فعلی / سود تحقق‌یافته</p><p className="mt-1 font-mono text-slate-200" dir="ltr">{fmtUsdt(s.current_equity)} / {fmtUsdt(s.realized_pnl)}</p></div><div><p className="text-slate-500">آخرین به‌روزرسانی</p><p className="mt-1 text-slate-200">{fmt(s.updated_at as string|null)}</p></div></div>)}</div></section>
  <p className="flex items-start gap-2 text-[10px] leading-5 text-slate-500"><ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0"/> کلید API، رمز عبور، اطلاعات تماس و دسترسی سفارش واقعی در گزارش قرار نمی‌گیرد.</p>
 </div>;
}
