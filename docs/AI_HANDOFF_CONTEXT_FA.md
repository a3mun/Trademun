# راهنمای سریع پروژه و تحویل کار به عامل هوش مصنوعی

> مرجع شروع سریع برای ChatGPT، Codex، Claude Code و هر عامل توسعه دیگر. وضعیت شاخه و مستندات در 2026-12-22 بازبینی شده است؛ اطلاعات Production در بخش 3 همچنان snapshot تاریخی 2026-12-15 است و فقط SHA آخرین نسخه تأییدشده بعداً به‌روزرسانی شده است. در صورت تعارض، وضعیت زنده GitHub و سپس کد/تست‌های همان SHA بر متن تاریخی مقدم است.

## 1) نقطه شروع و منابع حقیقت

- مخزن اصلی: https://github.com/a3mun/Trademun
- وب‌سایت: https://trademun.ir/
- API عمومی: https://api.trademun.ir/
- شاخه پایدار: `main`
- آخرین کامیت شناخته‌شده کد روی سرور: `d6dec8f2e849dd35810f039cff6a2db5fd2de208`. این SHA مرجع مقایسه است و نام شاخه سرور از آن استنتاج نمی‌شود؛ هیچ دسترسی یا تغییری روی سرور مجاز نیست.
- مسیر لوکال ویندوز: `C:\Users\asemu\Desktop\TradeYar Asemun`
- مسیر Production: `/opt/trademun`؛ ورود با `ssh trademun`
- برای هر کار، ابتدا `AGENTS.md` را بخوانید؛ برای نقشه کلی `docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md`؛ برای تصمیم‌ها `docs/TRADING_BOT_ROADMAP_FA.md`؛ برای قوانین موتور Paper `docs/TRADING_BOT_PAPER_TRADING_SPEC_FA.md` و فرمول‌های PnL/تطبیق `docs/TRADING_BOT_ACCOUNTING_FA.md`؛ برای دیپلوی `docs/DEPLOYMENT_OPERATIONS_FA.md`.
- این سند خلاصه است، نه جایگزین فایل‌های بالا یا بررسی SHA فعلی.

## 2) معماری سطح بالا

- Backend: Python، FastAPI، SQLModel/SQLAlchemy، PostgreSQL.
- Frontend: Next.js 16، React، TypeScript، رابط فارسی RTL.
- اجرا: Docker Compose شامل `api`، `scheduler`، `frontend`، `postgres`، `caddy`.
- API و Scheduler از Image مشترک استفاده می‌کنند؛ پس از هر انتشار باید Image ID واقعی هر دو دقیقاً برابر باشد.
- بازارها و منابع داده: Nobitex، Bitpin، Wallex، Tabdeal، TSETMC و Biquote.
- تحلیل اصلی بازار در موتور Trademun است؛ اسکنر ربات نباید موتور تحلیل مستقل یا سیگنال ساختگی بسازد.
- تست بار HTTP/WebSocket با Grafana k6 در مخزن/پروژه جداگانه `C:\Users\asemu\trademun-loadtest` انجام شده است: `smoke.js`، `stage1.js`، `stage2.js` و `ws-test.js`. نتیجه تاریخی ثبت‌شده: 172/172 check، صفر خطای HTTP؛ این نتیجه جایگزین تست مجدد روی نسخه جدید نیست.

## 3) وضعیت تاریخی Production در 2026-12-15

- آخرین کامیت شناخته‌شده کد روی سرور: `d6dec8f2e849dd35810f039cff6a2db5fd2de208`. نام شاخه‌ای که سرور از آن استفاده می‌کند از این SHA قابل استنتاج نیست. کامیت `ff97d66b57cd58441d7644c7b08392cd08b42ff6` فقط سابقه انتشار قدیمی است.
- بکاپ انتشار: `/opt/trademun/backups/20261215-150733`.
- لاگ Deploy: `/var/log/trademun-deploy-20261215-150730.log`.
- API و Scheduler هر دو Running/Healthy و Image ID مشترک: `sha256:a0188f4f8c53380c012be1bbb6f2dfa19ca332bbf752dee96772fe739599ff93`.
- Frontend Running؛ PostgreSQL و API healthy؛ Caddy و Scheduler و Frontend فعال.
- Public API health، وب‌سایت و Frontend محلی HTTP 200؛ Compose و Caddy validation موفق.
- Audit نهایی: 30 PASS، 0 FAIL، 2 WARN؛ Maintenance flag در بررسی نهایی وجود نداشت. فایل قدیمی `.env.backup-20261215-082922` عمداً حفظ شده و نباید بدون بررسی بکاپ جدید حذف شود.
- فلگ‌های سرور در آخرین بررسی: `TRADING_BOT_PAPER_POSITION_WORKER_ENABLED=true` و `TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED=true`.
- این شواهد، موفقیت فنی Deploy را نشان می‌دهند؛ آزمون پذیرش دستی UI و رفتار ربات توسط مالک محصول هنوز باید تکمیل و نتیجه‌اش ثبت شود.

## 4) مرزهای قطعی امنیت ربات

- هیچ ابزار آزمایشی، پروژه دوم، دیتابیس دوم/QA یا فایل/پوشه موقت در لوکال ایجاد یا اجرا نشود؛ تمام کار و اعتبارسنجی فقط در GitHub/GitHub Actions است.

- ربات فعلاً فقط حساب‌خوانی و Paper Trading است.
- Credential نوبیتکس باید فقط در سرور رمز‌شده نگهداری شود و هرگز در UI/API/log/issue/README چاپ نشود. در اتصال فعلی، READ هنگام اتصال بررسی می‌شود؛ scope انتخابی TRADE فقط ذخیره می‌شود و تا دریافت پاسخ نوشتنی صرافی قابل تأیید نیست. هیچ route فعلی سفارش واقعی ارسال نمی‌کند.
- هیچ سفارش واقعی، برداشت یا انتقال وجهی ارسال/فعال نکنید و `execution_authorized` را false نگه دارید. انتخاب و ذخیره scopeهای `READ` و `TRADE` در اتصال حساب به‌تنهایی اجرای سفارش را فعال نمی‌کند؛ هیچ route فعلی سفارش واقعی ارسال نمی‌کند. `WITHDRAW` و `WALLET_TRANSFER` خارج از دامنه‌اند.
- فلگ Worker روی سرور به‌تنهایی به معنی مجاز بودن AutoEntry برای همه کاربران نیست؛ ورود خودکار Paper نیازمند opt-in صریح کاربر و تمام guardهای ریسک است.
- موقعیت واقعی Nobitex فقط خواندنی است و باید از موقعیت Paper داخلی جدا بماند.
- هیچ‌گاه برای رفع مشکل، داده Production، جدول سیگنال‌ها، موقعیت‌ها یا Volumeها را پاک/بازسازی نکنید.
- Paper نتیجه شبیه‌سازی است؛ PnL آن تضمین اجرای واقعی یا سودآوری نیست.

## 5) وضعیت شاخه توسعه و ادامه کار — 2026-12-23

- شاخه کاری مجاز فعلی: `fix/paper-quote-exit-local-worker`. HEAD را همیشه از GitHub بخوانید؛ به SHAهای ثابت در این سند اتکا نکنید. مرجع مقایسه با سرور فقط کامیت `d6dec8f2e849dd35810f039cff6a2db5fd2de208` است.
- PR #18 با base برابر `feature/trading-bot-nobitex-v1` باز و Draft است؛ head آن شاخه مجاز `fix/paper-quote-exit-local-worker` است. این PR نباید بدون اجازه جداگانه retarget یا merge شود.
- پنل ربات شش نمای اصلی دارد: وضعیت ربات، تنظیمات ربات، معاملات دمو، معاملات اصلی، گزارش‌ها و راهنما. راهنمای کلی/دمو/اصلی و گزارش دمو/اصلی زیرنماهای همان بخش‌ها هستند.
- تنظیمات در یک نمای واحد قرار دارند: کارت «انتخاب حساب و روش ورود» و کارت «اتصال حساب نوبیتکس» در ردیف نخست و کنار هم؛ تنظیمات اختصاصی حساب فعال در ادامه. حساب دمو و اصلی ذخیره‌سازی مستقل دارند.
- تنظیمات اصلی اکنون از نظر ساختار با دمو هم‌تراز شده‌اند: سرمایه، سقف مارجین، پروفایل ریسک، اهرم نیم‌پله‌ای، ریسک هر موقعیت، حد زیان روزانه، تعداد موقعیت هم‌زمان، سقف ورود روزانه، هزینه‌ها، نمادها، جهت، استراتژی و تایم‌فریم‌ها.
- کلید توقف امن در ابتدای تنظیمات، ورودهای جدید را متوقف و AutoEntry را خاموش می‌کند؛ موقعیت‌های باز برای اجرای حد ضرر/خروج مدیریت می‌شوند. روشن‌کردن دوباره فقط ورود دستی را مجاز می‌کند؛ AutoEntry نیازمند انتخاب جداگانه است.
- حساب اصلی برای مشاهده اطلاعات نوبیتکس و آماده‌سازی تنظیمات مستقل در دسترس است؛ هیچ سفارش واقعی، برداشت یا انتقال وجه در نسخه فعلی فعال نیست.
- FAQ، راهنمای درون پنل، صفحه معرفی ربات، Access Gate، نقشه معماری، مشخصات Paper و Roadmap با رفتار فعلی هم‌راستا شده‌اند.
- Workflowهای commit کد `2cc5d7b` موفق بوده‌اند و هر پنج بررسی اصلی برای HEAD مستنداتی `b9df9c1` نیز موفق شده‌اند. هر commit جدید مستنداتی باید CI همان HEAD را دوباره سبز کند؛ این نتیجه جای آزمون پذیرش دستی و بررسی وضعیت سرور را نمی‌گیرد. این نتیجه جای آزمون پذیرش دستی و بررسی وضعیت سرور را نمی‌گیرد.
- آزمون پذیرش دستی مالک محصول همچنان لازم است: صحت قیمت و داده بازار، کشف سیگنال‌های 15m/1h، خرید/فروش، سقف اهرم و محدودیت هر نماد، حداقل ارزش اسمی بازار در صورت اعلام نوبیتکس، محاسبه مارجین/ریسک/هزینه، lifecycle موقعیت، kill switch، مدیریت خروج و بازیابی Workerها.
- تغییرات محلی کاربر در `frontend/AGENTS.md` را هنگام pull/checkout هرگز reset، stash یا حذف نکنید.

## 6) شاخه‌ها و PR جاری

- شاخه پایدار: `main`؛ Production همچنان روی commit ثبت‌شده در بخش 3 است.
- شاخه کاری: `feature/trading-bot-nobitex-v1`.
- PR جاری: [#16 — Fix paper candle catch-up and API worker recycling](https://github.com/a3mun/Trademun/pull/16)؛ وضعیت در آخرین بررسی Open و Draft بود.
- تغییرات این شاخه باید فقط در همین PR بررسی شوند؛ Merge تنها پس از CI سبز روی HEAD نهایی، بازبینی مالی/امنیتی و پذیرش محصولی مجاز است.
- PRهای قدیمی و Issue #14 فقط سابقه و فهرست نیازهای قبلی‌اند؛ کد شاخه‌های قدیمی را بدون بررسی SHA و تست، cherry-pick یا merge نکنید.
- هیچ‌یک از تغییرات این شاخه مجوز Merge، Deploy یا فعال‌سازی سفارش واقعی نیستند.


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

1. SHA زنده شاخه `feature/trading-bot-nobitex-v1` و نتیجه Workflowهای همان SHA را دوباره بررسی کنید؛ نتیجه سبز commit قبلی برای commit جدید کافی نیست.
2. تمام READMEها، FAQ، HelpPanel، صفحه معرفی ربات و راهنماهای Paper/نوبیتکس را با کد همان SHA تطبیق دهید؛ متن قدیمی یا تکراری را بدون حذف تاریخچه فنی، اصلاح یا به‌عنوان سند تاریخی علامت‌گذاری کنید.
3. پس از CI سبز، مرورگر دسکتاپ و موبایل را روی همه شش نمای اصلی و زیرنمای راهنما/گزارش اجرا کنید؛ به‌ویژه دو کارت بالای تنظیمات، parity دمو/اصلی، اسلایدرهای ریسک/اهرم و توقف امن.
4. آزمون پذیرش Paper روی سیگنال‌های 15m/1h، خرید/فروش، حداقل ارزش اسمی بازار، sizing، PnL، هزینه‌ها، SL/TP و بازیابی Worker را ثبت کنید.
5. PR #16 را فقط پس از تأیید کامل و با اجازه صریح آماده Merge کنید؛ Merge و Deploy دو تصمیم جدا هستند. معاملات واقعی، برداشت و انتقال وجه همچنان غیرفعال بمانند.
