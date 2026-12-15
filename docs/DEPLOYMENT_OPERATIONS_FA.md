# رویه استاندارد انتشار امن Trademun

> وضعیت: رویه عملیاتی و ثبت تجربه انتشار 2026-12-15. این سند جایگزین تأیید صریح Commit مقصد، نسخه پشتیبان معتبر یا بررسی سلامت Production نیست.

## هدف
هر انتشار باید با یک مسیر ثابت، قابل ممیزی و مستقل از لپ‌تاپ انجام شود. اجرا روی سرور است؛ قطع SSH یا خاموش‌شدن لپ‌تاپ نباید فرایند را متوقف کند. فعال بودن PID به‌تنهایی به معنی موفقیت انتشار نیست.

## منابع معتبر
- راهنمای جامع: [PRODUCTION_DEPLOYMENT_FA.md](./PRODUCTION_DEPLOYMENT_FA.md)
- ممیزی فقط‌خواندنی: [scripts/deploy_audit.sh](../scripts/deploy_audit.sh)
- اسکریپت عمومی موجود deploy.sh یک به‌روزرسانی Fast-forward مبتنی بر upstream است؛ به‌تنهایی جایگزین اسکریپت Guarded Production Deploy نیست و نباید بدون تکمیل بکاپ، Migration gate، Rollback و گزارش ممیزی به‌عنوان مسیر انتشار کامل استفاده شود.

## قواعد ثابت
1. انتشار فقط با SHA کامل Commit تأییدشده همان انتشار انجام شود.
2. قبل از هر تغییری، Lock بررسی شود؛ دو انتشار هم‌زمان ممنوع است.
3. وضعیت Git، فایل‌های ناشناخته و تغییرات سرور بررسی شوند. فقط استثناهای مشخص و تأییدشده مجازند؛ هرگز تمام untrackedها را نادیده نگیرید.
4. شناسه Image فعلی API و Scheduler باید پیش از Build یکسان باشد. پس از Build نیز هر دو باید دقیقاً یک Image ID داشته باشند.
5. اعتبارسنجی docker compose config باید موفق باشد.
6. بکاپ PostgreSQL، فایل‌های runtime و env با دسترسی محدود، و Git bundle پیش از هر تغییر Production تهیه و اعتبارسنجی شوند. هیچ Secret یا بکاپی وارد Git نشود.
7. تغییرات Schema/Migration، Compose، شبکه، Volume یا Caddy دروازه بازبینی مستقل دارند.
8. Buildها ترتیبی باشند تا فشار RAM/CPU کنترل شود.
9. تغییرات Backend با Image مشترک و به‌روزرسانی هماهنگ API و Scheduler منتشر شوند. Frontend فقط در صورت تغییر مرتبط Build شود.
10. Health Check، Image ID، وضعیت سرویس‌ها، لاگ‌ها، ممیزی فقط‌خواندنی و Smoke Test ثبت شوند.
11. Rollback فقط طبق طرح بررسی‌شده و با توجه به سازگاری Schema انجام شود؛ تعویض Image به‌تنهایی Rollback دیتابیس نیست.
12. پاک‌سازی Image، Cache، Volume یا داده runtime جزو انتشار خودکار نیست.

## روند استاندارد هر انتشار

### A. پیش از اجرا
- SHA کامل مقصد و شاخه انتشار را از PR تأییدشده بردارید.
- CI الزامی همان Commit را بررسی کنید؛ تست‌های قدیمی یا شاخه دیگر معتبر نیستند.
- اختلاف Commit فعلی سرور تا مقصد را مرور کنید.
- تغییرات Migration، Compose، Dockerfile، وابستگی‌ها، Caddy و Frontend را دسته‌بندی کنید.
- وضعیت API/Scheduler، فضای دیسک، Maintenance Flag، فلگ‌های Worker و بکاپ‌های قبلی را بررسی کنید.
- فلگ‌های Paper automation فقط مطابق تأیید صریح همان انتشار حفظ شوند. مجوز READ، TRADE، WITHDRAW و Internal Transfer مستقل‌اند. هیچ انتشار UI یا Backend مجوز معامله واقعی ایجاد نمی‌کند.

### B. اجرای مستقل از لپ‌تاپ
پس از تأیید Preflight و وجود اسکریپت Guarded Deploy معتبر روی سرور، اجرا را با nohup و لاگ مستقل آغاز کنید:

    nohup /root/trademun-safe-deploy.sh \
      </dev/null >/var/log/trademun-deploy-launch.log 2>&1 &
    DEPLOY_PID=$!

این الگو اتصال ترمینال را جدا می‌کند؛ پایداری در برابر Restart یا خاموش‌شدن خود سرور را تضمین نمی‌کند. قبل از بستن لپ‌تاپ، وجود PID، درخت فرایند، نادیده‌گرفتن SIGHUP و پیشرفت لاگ را بررسی کنید. اجرای مجدد اسکریپت یا Restart دستی کانتینرها هنگام انتشار ممنوع است.

### C. پایش
- لاگ اختصاصی همان اجرای انتشار را دنبال کنید؛ در صورت وجود چند Deploy، لاگ را تصادفی انتخاب نکنید.
- مرحله جاری را مشخص کنید: Backup، Migration gate، Git fast-forward، Backend build، API/Scheduler rollout، Frontend build/rollout، Caddy validation، audit.
- اگر فرایند متوقف شد یا خطا داد، قبل از Retry آخرین مرحله موفق، وضعیت کانتینرها، Git SHA و بکاپ‌ها را بررسی کنید.
- هنگام Build یا Rollout، فرمان Deploy موازی یا docker compose down اجرا نکنید.

### D. تأیید نهایی
حداقل شواهد لازم:
- HEAD سرور دقیقاً برابر SHA تأییدشده باشد.
- API و Scheduler هر دو Running و دارای Image ID یکسان باشند.
- Health endpoint داخلی API موفق باشد.
- Frontend و Caddy سالم و قابل دسترس باشند.
- PostgreSQL آماده پاسخ‌گویی باشد.
- لاگ‌ها فاقد خطای بحرانی یا restart loop باشند.
- deploy_audit.sh با TRADEMUN_EXPECTED_COMMIT برابر SHA مقصد اجرا شود؛ PASS/WARN/FAIL ثبت شود.
- سابقه signals_log نسبت به Baseline قبل از Deploy بدون تغییر ناخواسته باشد.
- Smoke Testهای کلیدی دسکتاپ و موبایل انجام شوند.
- گزارش شامل SHA، بکاپ، Migration، Image IDها، Health Check، Audit، تست‌ها و ریسک‌های باقی‌مانده باشد.

## ثبت اجرای 2026-12-15

### مقصد انتشار
- مخزن: a3mun/Trademun
- شاخه مقصد: main
- Commit مصوب: ff97d66b57cd58441d7644c7b08392cd08b42ff6
- PR ادغام‌شده: [#11](https://github.com/a3mun/Trademun/pull/11)
- CI: یازده بررسی موفق روی PR head؛ SHA نهایی مقصد باید جداگانه تطبیق داده شود.

### شواهد ثبت‌شده هنگام شروع
- اجرای سرور با PID برابر 4006819 و لاگ /var/log/trademun-deploy-20261215-150730.log.
- اسکریپت Guarded روی سرور به Commit هدف ff97d66 اصلاح و Syntax آن بررسی شد.
- فایل بکاپ محیط .env.backup-20261215-082922 به‌صورت موردی و با کنترل regular-file بودن حفظ شد؛ استثنای عمومی برای untrackedها ایجاد نشد.
- بکاپ انتشار در /opt/trademun/backups/20261215-150733 ساخته و طبق لاگ اعتبارسنجی شد؛ شامل بکاپ PostgreSQL، runtime و Git bundle.
- Migration تاریخچه Refund قبلاً کامل اعمال شده بود و اجرای مجدد SQL انجام نشد.
- نصب وابستگی‌های Python موفق شد و Export Image بک‌اند آغاز شد.
- وضعیت Workerهای Paper در زمان Preflight: TRADING_BOT_PAPER_POSITION_WORKER_ENABLED=true و TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED=true. این مقادیر صرفاً وضعیت همان محیط در زمان انتشارند و مجوز فعال‌سازی برای انتشارهای آینده نیستند.

### وضعیت نهایی انتشار
هنگام ثبت این سند، شواهد نهایی Rollout، Health Check، Image IDهای API/Scheduler، Frontend و ممیزی پس از انتشار هنوز دریافت نشده‌اند. بنابراین انتشار 2026-12-15 «در حال اجرا / نتیجه نهایی تأییدنشده» است. پس از دریافت خروجی نهایی، همین بخش فقط با شواهد واقعی تکمیل شود.

## کارهای مهندسی لازم برای ساده‌سازی دائمی
- [ ] انتقال منطق Guarded Deploy از اسکریپت عملیاتی /root/trademun-safe-deploy.sh به اسکریپت نسخه‌بندی‌شده در مخزن، پس از بازبینی کامل؛ هیچ Secret یا مقدار مختص محیط در آن قرار نگیرد.
- [ ] استفاده از ورودی واحد با SHA اجباری؛ عدم استفاده از git pull بدون قفل‌کردن مقصد دقیق.
- [ ] یکپارچه‌سازی Preflight، Backup، Migration gate، Build، Rollout، Health Check، Audit و گزارش خروجی.
- [ ] تست خودکار Bash syntax، ShellCheck و تست‌های ایزوله گاردها؛ تست‌ها نباید به Production وصل شوند.
- [ ] حالت --check فقط‌خواندنی و حالت اجرای صریح با SHA تأییدشده.
- [ ] گزارش خلاصه شامل مسیر لاگ و Backup، SHA، مراحل موفق/ناموفق و وضعیت سرویس‌ها.
- [ ] Lock با flock و قابلیت اجرا مستقل از SSH.
- [ ] Smoke Test مرورگر به‌عنوان تأیید محصول؛ Health Check به‌تنهایی کافی نیست.

**قاعده:** تا تکمیل کارهای بالا و اعتبارسنجی CI، اسکریپت موجود سرور «استاندارد نهایی و دائمی» محسوب نمی‌شود.
