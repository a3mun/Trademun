# راهنمای سریع پروژه و تحویل کار به عامل هوش مصنوعی

> مرجع شروع سریع برای ChatGPT، Codex، Claude Code و هر عامل توسعه دیگر. این سند وضعیت را در 2026-12-16 ثبت می‌کند. در صورت تعارض، وضعیت زنده GitHub و سپس کد/تست‌های همان SHA بر متن تاریخی مقدم است.

## 1) نقطه شروع و منابع حقیقت

- مخزن اصلی: https://github.com/a3mun/Trademun
- وب‌سایت: https://trademun.ir/
- API عمومی: https://api.trademun.ir/
- شاخه پایدار: `main`
- آخرین Commit تأییدشده Production در این گزارش: `ff97d66b57cd58441d7644c7b08392cd08b42ff6`
- مسیر لوکال ویندوز: `C:\Users\asemu\Desktop\TradeYar Asemun`
- مسیر Production: `/opt/trademun`؛ ورود با `ssh trademun`
- برای هر کار، ابتدا `AGENTS.md` را بخوانید؛ برای نقشه کلی `docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md`؛ برای تصمیم‌ها `docs/TRADING_BOT_ROADMAP_FA.md`؛ برای قوانین مالی Paper `docs/TRADING_BOT_PAPER_TRADING_SPEC_FA.md`؛ برای دیپلوی `docs/DEPLOYMENT_OPERATIONS_FA.md`.
- این سند خلاصه است، نه جایگزین فایل‌های بالا یا بررسی SHA فعلی.

## 2) معماری سطح بالا

- Backend: Python، FastAPI، SQLModel/SQLAlchemy، PostgreSQL.
- Frontend: Next.js 16، React، TypeScript، رابط فارسی RTL.
- اجرا: Docker Compose شامل `api`، `scheduler`، `frontend`، `postgres`، `caddy`.
- API و Scheduler از Image مشترک استفاده می‌کنند؛ پس از هر انتشار باید Image ID واقعی هر دو دقیقاً برابر باشد.
- بازارها و منابع داده: Nobitex، Bitpin، Wallex، Tabdeal، TSETMC و Biquote.
- تحلیل اصلی بازار در موتور Trademun است؛ اسکنر ربات نباید موتور تحلیل مستقل یا سیگنال ساختگی بسازد.
- تست بار HTTP/WebSocket با Grafana k6 در مخزن/پروژه جداگانه `C:\Users\asemu\trademun-loadtest` انجام شده است: `smoke.js`، `stage1.js`، `stage2.js` و `ws-test.js`. نتیجه تاریخی ثبت‌شده: 172/172 check، صفر خطای HTTP؛ این نتیجه جایگزین تست مجدد روی نسخه جدید نیست.

## 3) وضعیت Production در 2026-12-15

- Deploy Commit: `ff97d66b57cd58441d7644c7b08392cd08b42ff6` روی `main`.
- بکاپ انتشار: `/opt/trademun/backups/20261215-150733`.
- لاگ Deploy: `/var/log/trademun-deploy-20261215-150730.log`.
- API و Scheduler هر دو Running/Healthy و Image ID مشترک: `sha256:a0188f4f8c53380c012be1bbb6f2dfa19ca332bbf752dee96772fe739599ff93`.
- Frontend Running؛ PostgreSQL و API healthy؛ Caddy و Scheduler و Frontend فعال.
- Public API health، وب‌سایت و Frontend محلی HTTP 200؛ Compose و Caddy validation موفق.
- Audit نهایی: 30 PASS، 0 FAIL، 2 WARN؛ Maintenance flag در بررسی نهایی وجود نداشت. فایل قدیمی `.env.backup-20261215-082922` عمداً حفظ شده و نباید بدون بررسی بکاپ جدید حذف شود.
- فلگ‌های سرور در آخرین بررسی: `TRADING_BOT_PAPER_POSITION_WORKER_ENABLED=true` و `TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED=true`.
- این شواهد، موفقیت فنی Deploy را نشان می‌دهند؛ آزمون پذیرش دستی UI و رفتار ربات توسط مالک محصول هنوز باید تکمیل و نتیجه‌اش ثبت شود.

## 4) مرزهای قطعی امنیت ربات

- ربات فعلاً فقط حساب‌خوانی و Paper Trading است.
- رکورد Credential بررسی‌شده: Nobitex، scope برابر `READ`؛ کلید خصوصی باید رمز‌شده باقی بماند و هرگز در UI/API/log/issue/README چاپ نشود.
- هیچ سفارش واقعی، برداشت، انتقال وجه یا scopeهای `TRADE`، `WITHDRAW` و `WALLET_TRANSFER` را فعال نکنید.
- فلگ Worker روی سرور به‌تنهایی به معنی مجاز بودن AutoEntry برای همه کاربران نیست؛ ورود خودکار Paper نیازمند opt-in صریح کاربر و تمام guardهای ریسک است.
- موقعیت واقعی Nobitex فقط خواندنی است و باید از موقعیت Paper داخلی جدا بماند.
- هیچ‌گاه برای رفع مشکل، داده Production، جدول سیگنال‌ها، موقعیت‌ها یا Volumeها را پاک/بازسازی نکنید.
- Paper نتیجه شبیه‌سازی است؛ PnL آن تضمین اجرای واقعی یا سودآوری نیست.

## 5) وضعیت فعلی ربات و ادامه کار

- قابلیت‌های Bot، داشبورد، اتصال رمزنگاری‌شده READ، snapshot کیف‌پول، اسکن فرصت، دفتر رویداد و موتور Paper در مسیر اصلی محصول پیاده‌سازی شده‌اند.
- AutoEntry و مدیریت موقعیت Paper در Production از طریق Workerها قابل اجرا هستند، اما پذیرش محصولی/عملکردی نهایی هنوز با آزمون دستی مالک محصول انجام می‌شود.
- مالک محصول ابتدا رفتار خودکار، صحت داده بازار، یافتن سیگنال‌های 15m/1h، ثبت event، بازشدن/مدیریت/بسته‌شدن موقعیت Paper، هزینه‌ها و مصرف منابع را دستی بررسی می‌کند.
- تا دریافت گزارش آن آزمون، تغییرات تازه Bot یا Deploy انجام ندهید؛ یافته‌ها را دسته‌بندی کنید، سپس در یک شاخه تازه از `main` اصلاحات را انجام دهید و با CI و بازبینی کامل به `main` برگردانید.
- شاخه کاری بعدی پس از پاک‌سازی باید دقیقاً `feature/trading-bot-nobitex-v1` باشد و از HEAD تازه `main` ساخته شود؛ شاخه‌های قدیمی هم‌نام/موازی نباید مبنای توسعه شوند.

## 6) شاخه‌ها و PRهای شناخته‌شده در زمان تحویل

در snapshot بررسی‌شده 8 شاخه وجود داشت: `main` و 7 شاخه فرعی. PR #12 برای رویه دیپلوی امن باز است؛ PR #10 با عنوان shared scan/cache و UX دمو باز و Draft است و روی شاخه قدیمی `feature/trading-bot-nobitex-v1` بنا شده است.

**مهم:** PR #10 شامل تغییرات مستقل در اسکن، کش مشترک PostgreSQL، تایم‌فریم/پروفایل تحلیل، کاتالوگ بازار و تست‌های مرتبط است. پیش از حذف شاخه‌های آن، تغییراتش باید با `main` مقایسه و تصمیم‌گیری شود؛ حذف شاخه یا بستن PR بدون این بررسی می‌تواند کد و تست‌های هنوز ادغام‌نشده را از دسترس خارج کند. مقایسه ساده branch با main به دلیل squash merge قبلی، اختلاف تاریخی بزرگی نشان می‌دهد؛ merge کورکورانه ممنوع است.

### فهرست بررسی نسخه بعدی — موارد قدیمیِ عمداً منتقل‌نشده

Issue پیگیری: https://github.com/a3mun/Trademun/issues/14

- نسخه سالم فعلی مبنای محصول است؛ کد نیمه‌تمام شاخه‌های اشتباه/قدیمی، از جمله PR #10، به‌صورت مستقیم merge یا cherry-pick نمی‌شود.
- کش مشترک تحلیل، TTL و invalidation، single-flight/قفل PostgreSQL، تفکیک کش عمومی و شخصی‌سازی‌شده و کنترل cache stampede باید از نظر صحت و تازگی داده بازطراحی و تست شوند.
- اسکن 15m/1h، علت صفرشدن کاندیداها، استفاده از موتور canonical، کاتالوگ بازار و سقف بار تحلیل چندکاربره بررسی شوند.
- هم‌زمانی Workerها، duplicate entry/event، بازیابی پس از restart/timeout و fairness بین کاربران تست شوند.
- sizing، ریسک تجمیعی، fee/slippage/funding و event ledger معاملات Paper بازبینی شوند.
- تست بار چندکاربره و HTTP/WebSocket با Grafana k6 و سنجش درخواست‌های Nobitex، latency، cache hit/miss، CPU/RAM و DB load انجام شود.
- اجرای این برنامه فقط پس از پذیرش دستی نسخه فعلی و روی شاخه تازه `feature/trading-bot-nobitex-v1` ساخته‌شده از `main` انجام می‌شود؛ هر بخش قدیمی باید جداگانه بررسی و در صورت نیاز بازطراحی شود.
- این فهرست مجوز Deploy یا فعال‌سازی معامله واقعی نیست؛ READ-only و Paper-only پابرجاست.


## 7) دیپلوی امن

- راهنمای اصلی: `docs/DEPLOYMENT_OPERATIONS_FA.md` و `docs/PRODUCTION_DEPLOYMENT_FA.md`.
- اسکریپت نسخه‌بندی‌شده: `scripts/safe_production_deploy.sh`؛ تا زمان تکمیل تست‌های ایزوله گاردها و اجرای موفق `--check` روی سرور، آن را ابزار نهایی Production فرض نکنید.
- دستور پایه پس از Merge و نصب کنترل‌شده روی سرور:
  ```bash
  cd /opt/trademun
  git fetch --no-tags origin main
  TARGET_SHA="$(git rev-parse origin/main)"
  bash scripts/safe_production_deploy.sh --check "$TARGET_SHA"
  ```
- اجرای `--apply` فقط پس از CI سبز همان SHA، بازبینی تغییرات و تأیید صریح انجام شود.
- تغییرات Schema/Migration، Docker Compose، Dockerfile، Caddy، شبکه و Volume نیازمند طرح مجزا و بکاپ معتبر هستند.
- ممنوع: `docker compose down --rmi all`، حذف Volume، `git reset --hard` روی سرور، پاک‌سازی runtime data، Deploy موازی یا Rollback دیتابیس بدون طرح.
- بکاپ PostgreSQL و runtime/env باید پیش از تغییر ساخته و قابلیت خواندن/restore آن بررسی شود؛ Secretها هرگز وارد Git نشوند.

## 8) سیاست Cache و پهنای باند

- Deploy عادی باید Docker layer cache را حفظ کند؛ اسکریپت جدید فقط با تغییر `Dockerfile` ریشه یا `requirements.txt` از `--no-cache` استفاده می‌کند.
- Build فقط برای سرویس‌های تغییرکرده؛ پاک‌سازی خودکار Docker builder/image/system cache و Volume ممنوع.
- Cache CDN/Arvan را بعد از هر Deploy سراسری Purge نکنید؛ فقط URLهای stale را پس از بررسی Headerها هدفمند پاک کنید. API خصوصی با `no-store` در Cache عمومی قرار نگیرد.
- مصرف ۳۴/۱۰۰ گیگابایت ماهانه بدون گزارش تفکیکی علت مشخصی ندارد؛ سهم CDN/egress، Docker pulls، API/WebSocket و assetها باید جداگانه بررسی شود.

## 9) Graphify؛ نقشه دانش زنده کد

- ابزار نصب‌شده در پروژه **Graphify** است (پکیج `graphifyy`)، نه Grafana. Grafana k6 ابزار جداگانه تست بار است.
- مهارت پروژه: `.codex/skills/graphify/SKILL.md`؛ دستورالعمل‌ها در `AGENTS.md`.
- اگر `graphify-out/graph.json` موجود است، پیش از جست‌وجوی خام کد برای سؤال معماری اجرا کنید:
  `graphify query "<question>"`
- برای رابطه دو جزء:
  `graphify path "<A>" "<B>"`
  و برای توضیح یک مفهوم:
  `graphify explain "<concept>"`
- پس از تغییر کد:
  `graphify update .`
- روی Windows برای نقشه زنده محلی:
  `./scripts/dev/graphify-watch.ps1`
  این دستور watcher را اجرا می‌کند و تا زمان توقف ترمینال فعال می‌ماند.
- در صورت نیاز به به‌روزرسانی خودکار پس از commit:
  `graphify hook install`؛ وضعیت:
  `graphify hook status`.
- پوشه `graphify-out/` در `.gitignore` است؛ بنابراین خروجی کامل Graphify به‌طور خودکار داخل Git ذخیره نمی‌شود. Workflow گراف را به‌عنوان Artifact در GitHub Actions نگه می‌دارد (۹۰ روز). اجرای موفق PR #12: https://github.com/a3mun/Trademun/actions/runs/49659122011؛ Artifact حدود ۸۸۷ کیلوبایت و تاریخ انقضا ۲۰۲۷/۰۳/۱۵ دارد. مستندات معماری/تحویل در Git ماندگارند. برای نگهداری دائمی خروجی گراف، باید سیاست جداگانه نسخه‌بندی/آرشیو تصویب شود.
- Graphify را روی Production server نصب یا اجرا نکنید؛ فقط محیط توسعه/CI.

## 10) روش کار مورد انتظار از هر عامل هوش مصنوعی

1. ابتدا `AGENTS.md` و این سند را بخوان؛ سپس Graphify را query کن (اگر graph موجود است).
2. SHA و branch واقعی GitHub را بخوان؛ به خلاصه چت یا branch محلی قدیمی اعتماد نکن.
3. قبل از تغییر، وضعیت فایل‌ها و تست‌های مرتبط را بررسی کن؛ فقط همان لایه لازم را تغییر بده.
4. منطق محصول را حفظ کن؛ تست رگرسیون برای هر اصلاح اضافه کن.
5. بعد از تغییر کد، تست Backend، Frontend، CI و `graphify update .` را اجرا کن.
6. README، نقشه معماری، Roadmap و این handoff را در صورت تغییر وضعیت به‌روز کن.
7. ابتدا PR به `main`؛ Merge فقط پس از CI سبز و تأیید؛ Deploy Production فقط با مجوز جداگانه.
8. هیچ Secret، داده شخصی کاربر یا محتوای `.env` را در مستندات/گزارش‌ها قرار نده.

## 11) کار بعدی در شروع نشست بعد

1. وضعیت PR #12 و CI آخرین SHA را بررسی کنید؛ اسکریپت Deploy را از نظر تست گاردها کامل کنید.
2. تغییرات اختصاصی PR #10 را به‌صورت دقیق با محتوای `main` تطبیق دهید؛ بخش‌های تکراری squash‌شده را دوباره وارد نکنید.
3. نتیجه تست دستی Production توسط مالک محصول را دریافت کنید؛ فعلاً Deploy تازه نکنید.
4. پس از تعیین تکلیف PR #10، همه شاخه‌های فرعی را فقط وقتی حذف کنید که تغییرات منحصربه‌فردشان یا ادغام شده یا صریحاً کنار گذاشته شده باشد.
5. سپس فقط `main` باقی بماند؛ شاخه کاری آینده `feature/trading-bot-nobitex-v1` را از HEAD تازه `main` بسازید.
