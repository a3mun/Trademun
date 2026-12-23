# تحویل جاری پروژه Trademun

> برای تحویل کامل، تاریخچه تصمیم‌ها، نقشه فایل‌ها و چک‌لیست‌ها ابتدا `docs/AI_HANDOFF_MASTER_FA.md` را بخوانید. این سند فقط snapshot جاری است و باید از GitHub به‌روز شود.

## وضعیت ثبت‌شده در 2026-12-23
- مخزن: https://github.com/a3mun/Trademun
- شاخه کاری مجاز: `fix/paper-quote-exit-local-worker`
- آخرین SHA کد دارای CI کامل سبز: `7e4287066e5fa66fa0fb18553bbe7e2ba4886174` (۶/۶ Job). HEAD پیش از اصلاحات این ممیزی `050ceeab4b98842b64d979f3dd174ca12036e7a9` بود و اجرای کامل Workflow روی آن به‌طور کامل سبز نشده است؛ اجرای لغوشده را موفق محسوب نکنید. HEAD نهایی را پس از ثبت اصلاحات از GitHub fetch کنید.
- آخرین کامیت شناخته‌شده کد سرور برای مقایسه: `d6dec8f2e849dd35810f039cff6a2db5fd2de208`. نام شاخه سرور را حدس نزنید.
- PR #18 باز و Draft با base فعلی `feature/trading-bot-nobitex-v1`؛ بدون مجوز مستقل تغییر نکند.
- Issue #17 پیگیری Stop Loss؛ باز و ناتمام.
- وضعیت CI: آخرین اجرای کامل سبز برای کد SHA بالا ثبت شده است؛ اجرای مستنداتی `51393240037` روی HEAD پیش از اصلاحات لغو شد و Graphify همان commit موفق بود. پس از اصلاحات این ممیزی، نتیجه Workflow جدید را فقط از Actions همان SHA بخوانید.
- CI سبز، Runtime سرور یا رفع قطعی Stop Loss را اثبات نمی‌کند.

## محدودیت‌های مالک
- فقط GitHub و GitHub Actions؛ لوکال صرفاً مشاهده.
- ممنوعیت ساخت/اجرای ابزار محلی، پروژه دوم، DB دوم/QA، فایل/پوشه موقت یا تستی.
- هیچ Worker/API/Scheduler یا سرویس محلی/سرور اجرا، متوقف یا restart نشود.
- هیچ تغییر در main، Production، سرور، دیتابیس واقعی، env یا سرویس‌ها.
- هیچ merge/deploy، تغییر base/وضعیت PR، reset/rebase/force-push یا branch create/delete بدون مجوز جداگانه.
- هیچ سفارش واقعی، برداشت یا انتقال Nobitex؛ `execution_authorized=false`.
- شماره کارت `api/config.py` بنا بر تأیید مالک عمدی است؛ دست نزنید.

## کارهای باز
1. Issue #17: اثبات مسیر Stop Loss از feed و freshness تا trigger/latch، close، partial fill، retry و persistence؛ Runtime هنوز اثبات نشده.
2. بررسی Worker مستقل: AutoEntry فقط با فلگ صریح و scope نشست مجاز؛ خروج موقعیت باز مستقل از AutoEntry/Kill Switch ادامه یابد.
3. بازبینی API/DB pool، limiter، single-flight و timeout/retry.
4. هم‌راستایی منبع داده کارت سیگنال و جدول تایم‌فریم؛ hook `useDataLoop` و کش canonical را بررسی کنید.
5. اهرم نیم‌پله‌ای، قواعد بازار/سمت، notional در برابر collateral، fee/slippage/PnL و محدودیت Funding.
6. Branch protection خاموش است و از اتصال فعلی قابل تغییر نیست؛ انتخاب LICENSE و اسکن جامع Secret در تاریخچه Git نیز باز هستند. سناریوهای Browser/E2E رابط باید در GitHub Actions پوشش داده شوند.

## مسیر خواندن
1. `AGENTS.md`
2. `docs/AI_HANDOFF_MASTER_FA.md`
3. `docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md`
4. `docs/TRADING_BOT_ROADMAP_FA.md`
5. `docs/TRADING_BOT_PAPER_TRADING_SPEC_FA.md` و `docs/TRADING_BOT_ACCOUNTING_FA.md`
6. `docs/trading-bot/ENGINEERING_LOG.md`
7. برای انتشار فقط مطالعه: `docs/PRODUCTION_DEPLOYMENT_FA.md` و `docs/DEPLOYMENT_OPERATIONS_FA.md`
