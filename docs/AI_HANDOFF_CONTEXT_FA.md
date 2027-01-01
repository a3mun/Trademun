> **وضعیت معتبر انتشار — 2027-01-02:** نسخه Production روی شاخه `fix/paper-quote-exit-local-worker` و SHA `c64e0f6e49aab0ad656e1ea80648a407298738e3` منتشر شده است. چهار فلگ Paper Position، Paper Auto Entry، Opportunity Scan و Live Semi-Auto در Production فعال‌اند. حساب اصلی فقط با تأیید جداگانه هر سفارش مجاز است؛ برداشت و انتقال وجه غیرفعال‌اند. اجرای واقعی سفارش یا صحت کامل runtime صرفاً با این Deploy اثبات نشده است. مرجع کامل: [گزارش انتشار](RELEASE_STATUS_2027-01-02_FA.md). وضعیت‌های قدیمی‌تر تاریخی‌اند.

# راهنمای تاریخی تحویل پروژه Trademun

> **این سند دیگر نقطه شروع عامل نیست.** برای وضعیت جاری، تاریخچه فشرده گفتگوهای 1 تا 37، محدودیت‌های قطعی مالک، نقشه فایل‌ها و چک‌لیست‌های باز، فقط از `docs/AI_HANDOFF_MASTER_FA.md` شروع کنید. سپس `docs/AI_HANDOFF_CURRENT_FA.md` و `AGENTS.md` را بخوانید.

این سند حاوی snapshotهای تاریخی شاخه‌ها، PRها، CI و Production است. ممکن است نام شاخه، شماره PR، SHA یا دستورهای آن منقضی شده باشند. هیچ‌یک از دستورهای محلی/Graphify/تست/QA داخل نسخه تاریخی این سند مجوز اجرا نیستند؛ مالک فقط GitHub و GitHub Actions را مجاز کرده است.

## مرجع‌های فعلی
- مخزن: https://github.com/a3mun/Trademun
- شاخه کاری مجاز: `fix/paper-quote-exit-local-worker`؛ HEAD را از GitHub fetch کنید.
- آخرین کامیت شناخته‌شده کد سرور برای مقایسه: `d6dec8f2e849dd35810f039cff6a2db5fd2de208`؛ نام شاخه سرور از این SHA قابل استنتاج نیست.
- PR #18 باز و Draft با base `feature/trading-bot-nobitex-v1`؛ بدون مجوز مستقل تغییر نکند.
- Issue #17 پیگیری Stop Loss است.
- هیچ تغییری در main، سرور، Production، DB واقعی، env یا سرویس‌ها؛ هیچ merge/deploy؛ هیچ سفارش واقعی/برداشت/انتقال Nobitex.
- شماره کارت `api/config.py` بنا بر تأیید مالک عمدی است؛ تغییر نکند.

## اسناد تخصصی
- `docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md`: نقشه کد و مسیرهای لایه‌ای.
- `docs/TRADING_BOT_ROADMAP_FA.md`: تاریخچه فازها و تصمیم‌های محصول.
- `docs/TRADING_BOT_PAPER_TRADING_SPEC_FA.md`: قرارداد حساب آزمایشی.
- `docs/TRADING_BOT_ACCOUNTING_FA.md`: محاسبات مالی.
- `docs/trading-bot/ENGINEERING_LOG.md`: یادداشت مهندسی؛ تاریخچه و snapshotهای آن باید با کد جاری تطبیق داده شوند.
- `docs/PRODUCTION_DEPLOYMENT_FA.md` و `docs/DEPLOYMENT_OPERATIONS_FA.md`: فقط مطالعه و فقط با مجوز مستقل انتشار.

## نکته
در تعارض بین این سند و Master Handoff، Master Handoff و وضعیت زنده GitHub مقدم است.