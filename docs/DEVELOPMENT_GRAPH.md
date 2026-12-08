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
graphify .
```

## اجرای watcher

```powershell
./scripts/dev/graphify-watch.ps1
```

Watcher تغییرات فایل‌های کد را با debounce پردازش می‌کند و graph.json و GRAPH_REPORT.md را به‌روز می‌کند. تغییرات مستندات ممکن است به اجرای دستی `graphify --update` نیاز داشته باشند.

خروجی‌های محلی در `graphify-out/` قرار می‌گیرند و به Git اضافه نمی‌شوند. این ابزار فقط برای توسعه و تحلیل معماری است و بخشی از runtime یا Docker Production نیست.

منبع رسمی: https://github.com/Graphify-Labs/graphify
