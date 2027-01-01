# راهنمای ایمن بازیابی PostgreSQL — Trademun

این راهنما برای بازیابی اضطراری و بررسی Backup است؛ اجرای آن روی Production بدون تأیید صریح مالک ممنوع است. هیچ‌یک از مراحل زیر نباید به دیتابیس اصلی یا داده کاربران متصل شود.

## قالب‌های Backup

در پروژه دو مسیر Backup وجود دارد:

1. Backup زمان‌بندی‌شده سرویس `services/backup.py`: خروجی SQL فشرده‌شده با gzip و فایل SHA-256.
2. Backup قبل از Deploy در `scripts/safe_production_deploy.sh`: آرشیو PostgreSQL با فرمت custom که با `pg_restore` قابل خواندن است.

این دو فرمت را با ابزار یکدیگر بازیابی نکنید.

## کنترل قبل از بازیابی

برای هر آرشیو:

- فایل Backup و فایل checksum باید از همان نوبت Backup باشند.
- checksum را پیش از هر عملیات بررسی کنید.
- برای SQL فشرده، سلامت gzip را نیز بررسی کنید.
- برای آرشیو custom، فهرست آرشیو را با `pg_restore --list` بررسی کنید.
- مقصد بازیابی باید یک PostgreSQL ایزوله و جدا از Production باشد.
- رمز عبور را در Git، دستور قابل ذخیره در Shell History یا لاگ قرار ندهید؛ از `PGPASSFILE` یا Secret Manager استفاده کنید.

## بازیابی SQL فشرده‌شده

نمونه زیر فقط برای یک مقصد ایزوله است. نام دیتابیس مقصد را با یک دیتابیس موقتِ مخصوص بازیابی جایگزین کنید؛ هرگز نام دیتابیس Production را وارد نکنید.

```bash
export PGHOST="<isolated-postgres-host>"
export PGPORT="5432"
export PGUSER="<restore-user>"
export PGPASSFILE="/secure/path/pgpass"
chmod 600 "$PGPASSFILE"
DUMP_GZ="/secure/backup/trademun.sql.gz"
SHA_FILE="${DUMP_GZ}.sha256"
RESTORE_DB="trademun_restore_verify"

sha256sum -c "${SHA_FILE}"
gzip -t "${DUMP_GZ}"
createdb --template=template0 "${RESTORE_DB}"
gunzip -c "${DUMP_GZ}" | sed '/^SET transaction_timeout = 0;$/d' | psql -v ON_ERROR_STOP=1 -d "${RESTORE_DB}"
psql -tAc "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';" -d "${RESTORE_DB}"
```

## بازیابی آرشیو custom

```bash
export PGHOST="<isolated-postgres-host>"
export PGPORT="5432"
export PGUSER="<restore-user>"
export PGPASSFILE="/secure/path/pgpass"
chmod 600 "$PGPASSFILE"
DUMP_CUSTOM="/secure/backup/postgres.dump"
SHA_FILE="${DUMP_CUSTOM}.sha256"
RESTORE_DB="trademun_restore_verify"

sha256sum -c "${SHA_FILE}"
pg_restore --list "${DUMP_CUSTOM}" >/dev/null
createdb --template=template0 "${RESTORE_DB}"
pg_restore --no-owner --no-privileges --file=- "${DUMP_CUSTOM}" | sed '/^SET transaction_timeout = 0;$/d' | psql -v ON_ERROR_STOP=1 -d "${RESTORE_DB}"
psql -tAc "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';" -d "${RESTORE_DB}"
```

## معیار پذیرش

- checksum باید بدون خطا تأیید شود.
- آرشیو custom باید توسط `pg_restore --list` خوانده شود.
- بازیابی باید با `ON_ERROR_STOP=1` یا `--exit-on-error` کامل شود.
- تعداد جدول‌های `public` در مقصد باید با مبدأ برابر باشد.
- برای تأیید عملیاتی، جدول‌های کلیدی و تعداد رکوردهای مورد انتظار نیز با snapshot مبدأ مقایسه شوند.
- تا پیش از تأیید این موارد، Backup قابل اتکا برای Restore محسوب نمی‌شود.

## اثبات در CI

Workflow پروژه در یک سرویس PostgreSQL موقت و مستقل، هر دو فرمت SQL-gzip و custom را می‌سازد، SHA-256 را بررسی می‌کند، به دیتابیس‌های جداگانه بازیابی می‌کند و تعداد جدول‌های مبدأ و مقصد را مقایسه می‌کند. این تست به Production وصل نمی‌شود و دیتابیس محلی/QA جدیدی ایجاد نمی‌کند.

اجرای Restore روی Production، حذف دیتابیس، جایگزینی داده یا تغییر سرویس نیازمند تأیید جداگانه مالک، Backup تازه و برنامه بازگشت است.
