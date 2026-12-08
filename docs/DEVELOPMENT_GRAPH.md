# نقشه دانش پروژه با Graphify

Graphify ابزار توسعه محلی برای ساخت نقشه ارتباط فایل‌ها، ماژول‌ها، توابع و مستندات پروژه است. خروجی گراف در محیط توسعه نگهداری می‌شود و نباید روی VPS تولید اجرا شود.

## نصب روی Windows / PowerShell

پیش‌نیاز: Python 3.11.5 تا 3.14 و uv.

```powershell
uv tool install "graphifyy[watch]"
graphify install --project --platform codex
```

## ساخت نقشه اولیه

از ریشه مخزن اجرا کنید:

```powershell
graphify . --code-only
```

## اجرای watcher

```powershell
./scripts/dev/graphify-watch.ps1
```

Watcher تغییرات فایل‌های کد را با debounce پردازش می‌کند و نقشه کد را به‌روز می‌کند. این حالت عمداً `--code-only` است تا بدون API key و بدون ارسال مستندات یا تصاویر پروژه به سرویس بیرونی اجرا شود؛ برای تحلیل معنایی مستندات باید جداگانه و با انتخاب صریح کاربر اجرا شود.

خروجی‌های محلی در `graphify-out/` قرار می‌گیرند و به Git اضافه نمی‌شوند. این ابزار فقط برای توسعه و تحلیل معماری است و بخشی از runtime یا Docker Production نیست.

منبع رسمی: https://github.com/Graphify-Labs/graphify


## GitHub و Codex

GitHub Actions به‌صورت خودکار Graphify را نصب می‌کند، Skill پروژه را در `.codex/skills/graphify/` نگه می‌دارد و راهنمای `AGENTS.md` را به‌روزرسانی می‌کند. در هر تغییر کد، گراف code-only ساخته و به‌صورت Artifact با نام `trademun-graphify-map` برای ۱۴ روز نگهداری می‌شود. این مسیر بدون کلید LLM و بدون ارسال فایل‌های مستندات/تصاویر اجرا می‌شود.
