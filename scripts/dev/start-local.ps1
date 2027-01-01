#requires -Version 5.1
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$python = Join-Path $root ".venv\Scripts\python.exe"
$frontend = Join-Path $root "frontend"

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "محیط مجازی پروژه پیدا نشد: .venv\Scripts\python.exe"
}
if (-not (Test-Path -LiteralPath (Join-Path $frontend "package.json") -PathType Leaf)) {
    throw "پوشه frontend معتبر نیست."
}
if (-not (Test-Path -LiteralPath (Join-Path $frontend "node_modules") -PathType Container)) {
    throw "وابستگی‌های فرانت‌اند نصب نیستند؛ این اسکریپت چیزی نصب نمی‌کند."
}

function Get-ConfiguredDatabaseUrl {
    if (-not [string]::IsNullOrWhiteSpace($env:DATABASE_URL)) {
        return $env:DATABASE_URL.Trim().Trim('"').Trim("'")
    }

    $envFile = Join-Path $root ".env"
    if (Test-Path -LiteralPath $envFile -PathType Leaf) {
        foreach ($line in Get-Content -LiteralPath $envFile) {
            if ($line -match '^\s*DATABASE_URL\s*=\s*(.*?)\s*$') {
                return $Matches[1].Trim().Trim('"').Trim("'")
            }
        }
    }
    return $null
}

$databaseUrl = Get-ConfiguredDatabaseUrl
if ([string]::IsNullOrWhiteSpace($databaseUrl)) {
    $databasePath = Join-Path $root "data\trademun.db"
    if (-not (Test-Path -LiteralPath $databasePath -PathType Leaf)) {
        throw "DATABASE_URL تنظیم نشده و دیتابیس SQLite موجود هم پیدا نشد؛ برای جلوگیری از ساخت دیتابیس جدید، اجرا متوقف شد."
    }
    $databaseKind = "SQLite"
    $databaseDisplay = $databasePath
}
elseif ($databaseUrl.StartsWith("sqlite:", [System.StringComparison]::OrdinalIgnoreCase)) {
    $sqlitePath = ($databaseUrl -replace '^sqlite:(///|//|/)', '').Split("?")[0]
    $sqlitePath = [System.Uri]::UnescapeDataString($sqlitePath)
    if ($sqlitePath -match '^/[A-Za-z]:/') {
        $sqlitePath = $sqlitePath.Substring(1)
    }

    if ($sqlitePath -match '^[A-Za-z]:[/\\]') {
        $databasePath = $sqlitePath -replace '/', '\'
    }
    elseif ($sqlitePath.StartsWith("/") -or $sqlitePath.StartsWith("\\")) {
        throw "مسیر SQLite شبکه‌ای یا غیرمحلی پذیرفته نمی‌شود."
    }
    else {
        $databasePath = Join-Path $root $sqlitePath
    }

    if (-not (Test-Path -LiteralPath $databasePath -PathType Leaf)) {
        throw "فایل SQLite موجود نیست؛ برای جلوگیری از ساخت دیتابیس جدید، اجرا متوقف شد."
    }
    $databaseKind = "SQLite"
    $databaseDisplay = $databasePath
}
else {
    try {
        $databaseUri = [System.Uri]$databaseUrl
    }
    catch {
        throw "DATABASE_URL قابل تشخیص نیست؛ اجرا برای جلوگیری از اتصال اشتباه متوقف شد."
    }

    $databaseHost = $databaseUri.Host.TrimStart('[').TrimEnd(']')
    if ($databaseHost -notin @("localhost", "127.0.0.1", "::1")) {
        throw "DATABASE_URL به میزبان غیرمحلی اشاره می‌کند؛ اجرای Scheduler روی دیتابیس راه‌دور ممنوع است."
    }
    $databaseKind = "PostgreSQL"
    $databaseDisplay = $databaseHost + ":" + $databaseUri.Port
}

Write-Host "مقصد دیتابیس محلی تشخیص داده شد: $databaseKind ($databaseDisplay)"
$confirmation = Read-Host "برای تأیید اینکه این دیتابیس Production نیست، کلمه LOCAL را وارد کنید"
if ($confirmation -cne "LOCAL") {
    throw "اجرا لغو شد."
}

function Test-ListeningPort {
    param([int]$Port)

    if (Get-Command Get-NetTCPConnection -ErrorAction SilentlyContinue) {
        $listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($listener) {
            return $true
        }
    }

    $netstatOutput = netstat -ano -p tcp 2>$null
    return [bool]($netstatOutput | Select-String -Pattern "[:.]$Port\s+.*LISTENING")
}

function Start-ConsoleWindow {
    param(
        [string]$Title,
        [string]$WorkingDirectory,
        [string]$Command
    )

    $safeDirectory = $WorkingDirectory.Replace("'", "''")
    $fullCommand = '$Host.UI.RawUI.WindowTitle = ''' + $Title + '''; Set-Location -LiteralPath ''' + $safeDirectory + '''; ' + $Command
    Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-EncodedCommand", ([Convert]::ToBase64String([System.Text.Encoding]::Unicode.GetBytes($fullCommand)))) -WorkingDirectory $WorkingDirectory | Out-Null
}

$pythonQuoted = $python.Replace("'", "''")

function Test-ApiHealthy {
    try {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:8001/openapi.json" -UseBasicParsing -TimeoutSec 3
        return $response.StatusCode -eq 200
    }
    catch {
        return $false
    }
}

if (Test-ListeningPort -Port 8001) {
    if (Test-ApiHealthy) {
        Write-Host "API: از قبل سالم و در حال اجراست؛ نمونه تکراری ساخته نشد."
    }
    else {
        throw "پورت 8001 اشغال است اما API سالم پاسخ نمی‌دهد؛ پنجره قدیمی Uvicorn را با Ctrl+C متوقف کنید و دوباره اجرا کنید."
    }
}
else {
    Start-ConsoleWindow -Title "Trademun API" -WorkingDirectory $root -Command "& '$pythonQuoted' -m uvicorn api.main:app --host 127.0.0.1 --port 8001"
    $apiReady = $false
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        Start-Sleep -Seconds 1
        if (Test-ApiHealthy) {
            $apiReady = $true
            break
        }
    }
    if (-not $apiReady) {
        throw "API در ۲۰ ثانیه آماده نشد؛ خطای پنجره Trademun API را بررسی کنید. Scheduler شروع نشد."
    }
    Write-Host "API: اجرا شد و پاسخ سلامت معتبر است."
}

$existingScheduler = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    $_.Name -in @("python.exe", "pythonw.exe") -and $_.CommandLine -match '(?i)api\.scheduler_worker'
})
if ($existingScheduler.Count -gt 0) {
    Write-Host "Scheduler: از قبل اجراست؛ پردازش تکراری ساخته نشد."
}
else {
    Start-ConsoleWindow -Title "Trademun Paper Scheduler" -WorkingDirectory $root -Command "& '$pythonQuoted' -m api.scheduler_worker"
    Write-Host "Scheduler: پنجره اجرای Worker اصلی باز شد."
}

if (Test-ListeningPort -Port 3000) {
    try {
        $frontendHealth = Invoke-WebRequest -Uri "http://127.0.0.1:3000/trading-bot" -UseBasicParsing -TimeoutSec 3
        if ($frontendHealth.StatusCode -ne 200) {
            throw "Frontend health check returned $($frontendHealth.StatusCode)"
        }
        Write-Host "Frontend: از قبل سالم و در حال اجراست؛ نمونه تکراری ساخته نشد."
    }
    catch {
        throw "پورت 3000 اشغال است اما فرانت‌اند سالم پاسخ نمی‌دهد؛ پنجره قدیمی Next.js را با Ctrl+C متوقف کنید و دوباره اجرا کنید."
    }
}
else {
    Start-ConsoleWindow -Title "Trademun Frontend" -WorkingDirectory $frontend -Command '$env:NEXT_PUBLIC_API_URL=''http://127.0.0.1:8001''; npm run dev'
    Write-Host "Frontend: پنجره اجرا باز شد."
}

Write-Host ""
Write-Host "اجرا کامل شد. این اسکریپت دیتابیس یا سرویس PostgreSQL ایجاد/راه‌اندازی نمی‌کند و هیچ پکیجی نصب نمی‌کند."
Write-Host "برای توقف هر سرویس، در پنجره همان سرویس Ctrl+C بزنید."
Write-Host "Scheduler فقط ورودهای دمو مجازشده توسط نشست کاربر را بررسی می‌کند؛ سفارش واقعی اجرا نمی‌شود."
