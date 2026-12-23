# Trademun — AI quick context

**اول بخوانید:** `AGENTS.md` و `docs/AI_HANDOFF_MASTER_FA.md`. سپس `docs/AI_HANDOFF_CURRENT_FA.md`.

- مخزن: https://github.com/a3mun/Trademun
- شاخه کاری مجاز فعلی (باید از GitHub دوباره تأیید شود): `fix/paper-quote-exit-local-worker`
- آخرین SHA دارای تغییر کد با CI سبز: `7e4287066e5fa66fa0fb18553bbe7e2ba4886174`؛ بعد از آن فقط مستندات handoff اصلاح شده‌اند. SHA زنده را fetch کنید؛ commit مستنداتی به‌تنهایی CI کد را اجرا نمی‌کند.
- آخرین کامیت شناخته‌شده کد سرور برای مقایسه: `d6dec8f2e849dd35810f039cff6a2db5fd2de208`؛ نام شاخه سرور از آن قابل استنتاج نیست.
- PR #18 باز و Draft است؛ base فعلی `feature/trading-bot-nobitex-v1`. merge/retarget/close/Ready ممنوع بدون اجازه مستقل.
- Issue #17 پیگیری Stop Loss؛ Runtime هنوز اثبات نشده.
- آخرین CI ثبت‌شده برای HEAD بالا: Trading bot foundation validation و Graphify هر دو success؛ جزئیات و لینک در `docs/AI_HANDOFF_MASTER_FA.md`.
- محدودیت اصلی: فقط GitHub/GitHub Actions؛ هیچ ابزار یا تست محلی، پروژه/DB دوم، restart سرویس، تغییر main/Production، merge/deploy یا سفارش واقعی Nobitex.
- هدف محصول: دستیار تحلیل بازار Trademun و ربات حساب آزمایشی مبتنی بر موتور رسمی تحلیل؛ حساب واقعی READ-only و بدون سفارش/برداشت/انتقال.
- نقشه فایل‌ها، تاریخچه چت‌های 1 تا 37، تصمیم‌های محصول، مسیر سرویس‌ها و چک‌لیست‌های باز در Master Handoff است.
- اسناد فنی تخصصی: `docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md`, `docs/TRADING_BOT_ROADMAP_FA.md`, `docs/TRADING_BOT_PAPER_TRADING_SPEC_FA.md`, `docs/TRADING_BOT_ACCOUNTING_FA.md`, `docs/trading-bot/ENGINEERING_LOG.md`.
- برای هر موضوع، فایل/تابع و تست را در GitHub همان ref پیدا کنید؛ هر ادعای موفقیت را به CI همان SHA مستند کنید. CI سبز اثبات Runtime نیست.
