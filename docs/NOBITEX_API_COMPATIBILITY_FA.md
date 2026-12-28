# ممیزی سازگاری API نوبیتکس

**تاریخ بررسی:** ۲۸ دسامبر ۲۰۲۶  
**مخزن:** `a3mun/Trademun`  
**دامنه:** فقط خواندن کد و مستندات رسمی؛ هیچ درخواست سفارش، پرداخت، برداشت یا انتقال وجه ارسال نشده است.

## نتیجه اجرایی

- اردربوک عمومی باید فقط از مسیر `GET /v3/orderbook/SYMBOL` یا `GET /v3/orderbook/all` خوانده شود. مسیر قدیمی `/v2/orderbook` از کد فعال حذف شده و در صورت شکست V3، سیستم fail-closed می‌کند.
- مسیرهای Margin که در کلاینت پیاده‌سازی شده‌اند با مسیرهای مستندشده نوبیتکس هم‌خوانی دارند: `/margin/markets/list`، `/margin/orders/add`، `/positions/list`، `/positions/:id:/status` و `/positions/:id:/close`.
- وجود API Key به‌تنهایی به معنی تأیید سازگاری امضای Ed25519 با همه endpointها نیست. مستندات endpointهای حساب و معامله هنوز نمونه‌های Token دارند و پشتیبانی دقیق API Key برای همه مسیرهای خواندن/نوشتن با یک درخواست واقعی یا پاسخ رسمی endpoint-specific اثبات نشده است.
- متدهای ارسال سفارش در `NobitexApiKeyClient` وجود دارند، اما مسیرهای API ربات فعلاً آن‌ها را به اجرای زنده متصل نمی‌کنند. هیچ سفارش واقعی مجاز یا اجرا نشده است.

## تطبیق مسیرها

| قابلیت | مسیر موجود در کد | نتیجه بررسی |
|---|---|---|
| اردربوک عمومی | `GET /v3/orderbook/{symbol}` | مسیر رسمی؛ بدون Token؛ سقف مستند ۳۰۰ درخواست در دقیقه |
| اردربوک یک‌جای بازارها | `GET /v3/orderbook/all` | مسیر مورد استفاده WebSocket/REST fallback |
| فهرست کیف پول | `GET /users/wallets/list` | در کلاینت پیاده‌سازی شده؛ پشتیبانی API Key برای این endpoint نیازمند تأیید رسمی است |
| کیف پول قدیمی | `GET /v2/wallets` | fallback خواندنی؛ در صورت خطا، داده معتبر فرض نمی‌شود |
| موجودی | `POST /users/wallets/balance` | در allowlist خواندن؛ سازگاری API Key در حساب واقعی هنوز تست نشده |
| بازارهای تعهدی | `GET /margin/markets/list` | مسیر با مستندات رسمی هم‌خوان است |
| فهرست موقعیت‌ها | `GET /positions/list` | مسیر با مستندات رسمی هم‌خوان است |
| وضعیت موقعیت | `GET /positions/{id}/status` | مسیر با مستندات رسمی هم‌خوان است |
| ثبت سفارش تعهدی | `POST /margin/orders/add` | مسیر رسمی؛ فقط در allowlist Trade کلاینت |
| بستن موقعیت | `POST /positions/{id}/close` | مسیر رسمی؛ فقط در allowlist Trade کلاینت |
| لغو سفارش | `POST /market/orders/update-status` | در allowlist Trade کلاینت |
| سفارش Spot | `POST /market/orders/add` | عمداً در کلاینت فعال نشده است |
| برداشت و انتقال وجه | endpointهای برداشت/انتقال | در allowlist وجود ندارند و در محصول ممنوع‌اند |

## احراز هویت و محدودیت اثبات

کلاینت `services/nobitex_api_key_client.py` از هدرهای API Key و امضای Ed25519 با Timestamp، متد HTTP، مسیر به‌همراه query و بدنه درخواست استفاده می‌کند. تست‌های فعلی این امضا و allowlist را با پاسخ‌های mock بررسی می‌کنند؛ این تست‌ها اثبات نمی‌کنند که تمام endpointهای حساب و معامله در سمت نوبیتکس برای API Key فعال هستند.

مستندات رسمی API Key جدا از مثال‌های Token در مستندات هر endpoint است. تا وقتی سازگاری endpoint-specific به‌صورت رسمی یا با تست صرفاً خواندنی تأیید نشده، نباید خطای دسترسی را با تغییر به Token، افزودن مجوز برداشت، یا دور زدن allowlist حل کرد.

## کنترل‌های ایمنی باقی‌مانده

- کلید حساب فقط با مجوزهای Read و Trade استفاده شود؛ مجوز Withdraw لازم نیست و نباید فعال شود.
- انتقال داخلی وجه در تریدمون وجود ندارد؛ جابه‌جایی وجه فقط دستی در پنل نوبیتکس.
- هیچ retry خودکاری برای درخواست نوشتنیِ با نتیجه نامعلوم انجام نشود؛ ابتدا وضعیت سفارش از روی شناسه آن reconcile شود.
- سقف اهرم و سایر سقف‌های ریسک تغییر نمی‌کنند.
- معامله خودکار واقعی ساخته یا فعال نمی‌شود.
- قبل از هرگونه فعال‌سازی معامله دستی، سازگاری امضای API Key با endpointهای نوشتنی باید جداگانه تأیید شود.

## منابع رسمی

- [مستندات اطلاعات بازار و اردربوک V3](https://github.com/nobitex/docs-api/blob/master/source/includes/_market_data.md)
- [مستندات بازار تعهدی و موقعیت‌ها](https://github.com/nobitex/docs-api/blob/master/source/includes/_position.md)
- [راهنمای API Key نوبیتکس](https://apidocs.nobitex.ir/api_key/api-key-guide)
- [Issue رسمی درباره عدم پشتیبانی مسیر قدیمی V2 اردربوک](https://github.com/nobitex/docs-api/issues/324)
- [مخزن مستندات رسمی API](https://github.com/nobitex/docs-api)

## Live trading
- All write methods in `NobitexApiKeyClient` are hard-disabled in code until explicit owner approval. Even with READ+TRADE permissions, no order, close, or cancel request is sent.
- The official public API reference currently does not confirm Ed25519 authentication for the write endpoints; the related documentation question remains unanswered. Read-only compatibility must be validated separately.
