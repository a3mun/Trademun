"use client";

import { useState } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { 
  Copy, CheckCircle2, Terminal, AlertTriangle, Settings, BookOpen, Activity, 
  RotateCcw, X, ShieldAlert, Database, FileText, Server, FolderOpen,
  PowerOff, Power
} from "lucide-react";

const PROJECT_DIR = "/opt/trademun";
const BACKUP_DIR = `${PROJECT_DIR}/data/backups`;

// ─── دکمه کپی ───
function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const handleCopy = () => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };
  return (
    <button 
      onClick={handleCopy} 
      className="absolute top-2 right-2 rounded-md bg-black/50 p-1.5 text-gray-400 hover:bg-black/80 hover:text-[#d6ad60] transition-colors"
      title="کپی"
    >
      {copied ? <CheckCircle2 className="h-3.5 w-3.5 text-green-500" /> : <Copy className="h-3.5 w-3.5" />}
    </button>
  );
}

// ─── باکس کد ───
function CodeBox({ children, title }: { children: string; title?: string }) {
  return (
    <div className="relative">
      {title && <div className="text-[11px] font-bold text-gray-500 mb-1.5">{title}</div>}
      <div className="relative">
        <pre className="bg-black/40 border border-white/10 rounded-lg p-3 pl-10 text-[11px] text-green-400 whitespace-pre-wrap break-all leading-relaxed dir-ltr" dir="ltr">
          {children}
        </pre>
        <CopyButton text={children} />
      </div>
    </div>
  );
}

// ─── تب ۱: راهنمای بازیابی (فقط SSH) ───
function RestoreTab({ backups }: { backups: any[] }) {
  const [selectedBackup, setSelectedBackup] = useState("");

  const sshCommand = "ssh trademun";
  const stopCommand = `cd ${PROJECT_DIR} && docker compose stop api scheduler`;
  const serverFilePath = `${BACKUP_DIR}/${selectedBackup || "YOUR_BACKUP.sql.gz"}`;
  const verifyCommand = `gzip -t ${serverFilePath} && ls -lh ${serverFilePath}`;
  const restoreCommand = `gunzip -c ${serverFilePath} | docker compose exec -T postgres psql -U trademun -d trademun`;
  const startCommand = `docker compose start api scheduler`;
  const healthCommand = `curl -s http://127.0.0.1:8000/health`;

  return (
    <div className="space-y-4">
      <div className="flex items-start gap-2 rounded-xl border border-yellow-500/20 bg-yellow-500/5 p-3 text-xs text-yellow-400 leading-relaxed">
        <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
        <span>
          بازیابی دیتابیس فقط از طریق SSH انجام می‌شود. این کار برای امنیت و جلوگیری از خطاهای Connection Pool ضروری است.
          <strong> حتماً قبل از شروع، حالت تعمیرات را فعال کنید.</strong>
        </span>
      </div>

      <div>
        <label className="text-xs font-bold text-gray-400 mb-1.5 block">۱. انتخاب فایل بک‌آپ:</label>
        <select
          value={selectedBackup}
          onChange={(e) => setSelectedBackup(e.target.value)}
          className="w-full h-10 rounded-lg bg-black/30 border border-white/10 text-sm px-3 text-white focus:border-[#d6ad60] outline-none"
        >
          <option value="">-- انتخاب کنید --</option>
          {backups.map((b) => (
            <option key={b.name} value={b.name}>{b.name}</option>
          ))}
        </select>
        {selectedBackup && (
          <>
            <div className="mt-2 rounded-lg border border-blue-500/20 bg-blue-500/5 p-2 text-[10px] text-blue-400 flex items-start gap-1.5">
              <FolderOpen className="h-3 w-3 shrink-0 mt-0.5" />
              <span>
                مسیر فایل روی سرور: <code className="bg-black/40 px-1 rounded dir-ltr" dir="ltr">{serverFilePath}</code>
              </span>
            </div>
            <div className="mt-2">
              <CodeBox title="اعتبارسنجی فایل انتخاب‌شده؛ پیش از توقف سرویس‌ها">{verifyCommand}</CodeBox>
            </div>
          </>
        )}
      </div>

      <div className="space-y-4">
        <div>
          <div className="flex items-center gap-2 text-sm font-bold text-[#d6ad60] mb-2">
            <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[#d6ad60]/20 text-[10px]">۲</span> 
            <Terminal className="h-4 w-4" /> اتصال به سرور (SSH)
          </div>
          <p className="text-[10px] text-gray-400 mb-2">
            در <strong>PowerShell ویندوز</strong> (نه SSH سرور) این دستور را بزنید:
          </p>
          <CodeBox>{sshCommand}</CodeBox>
        </div>

        <div>
          <div className="flex items-center gap-2 text-sm font-bold text-[#d6ad60] mb-2">
            <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[#d6ad60]/20 text-[10px]">۳</span> 
            <PowerOff className="h-4 w-4" /> توقف سرویس‌ها (در SSH)
          </div>
          <p className="text-[10px] text-gray-400 mb-2">
            داخل SSH سرور، این دستور را بزنید تا API و Scheduler متوقف شوند (برای جلوگیری از قفل دیتابیس):
          </p>
          <CodeBox>{stopCommand}</CodeBox>
        </div>

        <div>
          <div className="flex items-center gap-2 text-sm font-bold text-[#d6ad60] mb-2">
            <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[#d6ad60]/20 text-[10px]">۴</span> 
            <Database className="h-4 w-4" /> بازیابی دیتابیس (در SSH)
          </div>
          <p className="text-[10px] text-gray-400 mb-2">
            داخل SSH سرور، این دستور را بزنید:
          </p>
          <CodeBox>{restoreCommand}</CodeBox>
          <p className="text-[10px] text-gray-500 mt-1.5">
            ⏱️ این مرحله ممکن است چند دقیقه طول بکشد. صبر کنید تا تمام شود.
          </p>
        </div>

        <div>
          <div className="flex items-center gap-2 text-sm font-bold text-[#d6ad60] mb-2">
            <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[#d6ad60]/20 text-[10px]">۵</span> 
            <Power className="h-4 w-4" /> روشن کردن مجدد سرویس‌ها (در SSH)
          </div>
          <p className="text-[10px] text-gray-400 mb-2">
            داخل SSH سرور، این دستور را بزنید:
          </p>
          <CodeBox>{startCommand}</CodeBox>
        </div>

        <div>
          <div className="flex items-center gap-2 text-sm font-bold text-[#d6ad60] mb-2">
            <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[#d6ad60]/20 text-[10px]">۶</span> 
            <CheckCircle2 className="h-4 w-4" /> بررسی سلامت
          </div>
          <CodeBox>{healthCommand}</CodeBox>
          <p className="text-[10px] text-gray-500 mt-1.5">
            اگر پاسخ <code className="bg-black/40 px-1 rounded">{"{\"ok\":true}"}</code> بود، بازیابی موفق بوده است.
          </p>
        </div>
      </div>
    </div>
  );
}

// ─── تب ۲: تست SSH ───
function SSHTestsTab() {
  return (
    <div className="space-y-4 text-sm text-gray-300">
      <p className="text-xs text-gray-400 leading-relaxed">دستورات زیر برای تست سلامت سرور و دیتابیس از طریق SSH است.</p>
      
      <CodeBox title="تست سلامت API">{`curl -s http://127.0.0.1:8000/health`}</CodeBox>
      <CodeBox title="تست سلامت سایت">{`curl -sI https://trademun.ir | head -3`}</CodeBox>
      <CodeBox title="وضعیت کانتینرها">{`cd ${PROJECT_DIR} && docker compose ps`}</CodeBox>
      <CodeBox title="لاگ API (۳۰ خط آخر)">{`cd ${PROJECT_DIR} && docker compose logs api --tail 30`}</CodeBox>
      <CodeBox title="لاگ Scheduler">{`cd ${PROJECT_DIR} && docker compose logs scheduler --tail 30`}</CodeBox>
      <CodeBox title="تعداد کاربران">{`cd ${PROJECT_DIR} && docker compose exec -T postgres psql -U trademun -d trademun -c "SELECT COUNT(*) FROM users;"`}</CodeBox>
      <CodeBox title="تعداد سیگنال‌ها">{`cd ${PROJECT_DIR} && docker compose exec -T postgres psql -U trademun -d trademun -c "SELECT COUNT(*) FROM signals_log;"`}</CodeBox>
      <CodeBox title="تعداد تیکت‌ها">{`cd ${PROJECT_DIR} && docker compose exec -T postgres psql -U trademun -d trademun -c "SELECT COUNT(*) FROM tickets;"`}</CodeBox>
    </div>
  );
}

// ─── تب ۳: بررسی وضعیت اضطراری ───
function EmergencyTab() {
  return (
    <div className="space-y-4 text-sm text-gray-300">
      <div className="flex items-start gap-2 rounded-xl border border-red-500/20 bg-red-500/5 p-3 text-xs text-red-400 leading-relaxed">
        <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
        <span>این بخش برای تشخیص اولیه است، نه اجرای ری‌استارت یا بازیابی خودکار. پیش از هر تغییر، وضعیت سرویس‌ها و لاگ‌ها را بررسی کنید. از حذف Volume، توقف کل پروژه یا پاک‌سازی Imageها خودداری کنید.</span>
      </div>
      <CodeBox title="بک‌آپ فوری PostgreSQL؛ بدون دستور حذف یا پاک‌سازی">{`cd ${PROJECT_DIR} && mkdir -p data/backups && set -o pipefail && docker compose exec -T postgres pg_dump -U trademun -d trademun | gzip > data/backups/Trademun_Backup_emergency_$(date +%Y%m%d_%H%M%S).sql.gz`}</CodeBox>
      <CodeBox title="وضعیت سرویس‌ها">{`cd ${PROJECT_DIR} && docker compose ps`}</CodeBox>
      <CodeBox title="سلامت API">{`curl --fail --silent --show-error http://127.0.0.1:8000/health`}</CodeBox>
      <CodeBox title="لاگ API">{`cd ${PROJECT_DIR} && docker compose logs api --tail 80`}</CodeBox>
      <CodeBox title="لاگ Scheduler">{`cd ${PROJECT_DIR} && docker compose logs scheduler --tail 80`}</CodeBox>
      <CodeBox title="بررسی Image مشترک API و Scheduler">{`docker inspect trademun-api --format '{{.Image}}' && docker inspect trademun-scheduler --format '{{.Image}}'`}</CodeBox>
      <CodeBox title="بررسی فضای دیسک و Docker">{`df -h && docker system df`}</CodeBox>
      <div className="rounded-xl border border-yellow-500/20 bg-yellow-500/5 p-3 text-xs text-yellow-400 leading-relaxed"><strong>توقف و بازیابی:</strong> ری‌استارت کل Docker، حذف Imageها، پاک‌سازی اجباری Cache و بازیابی دیتابیس را از این تب اجرا نکنید. در صورت نیاز به تغییر سرویس یا بازیابی، ابتدا علت را از روی لاگ‌ها مشخص کنید و طبق راهنمای انتشار و بازیابی پروژه، با نسخه پشتیبان تأییدشده و مجوز صریح اقدام کنید.</div>
    </div>
  );
}
// ─── تب ۴: انتشار و نگهداری امن ───
function OptimizationTab() {
  return (
    <div className="space-y-4 text-sm text-gray-300">
      <p className="text-xs text-gray-400 leading-relaxed">دستورات زیر فقط پس از تأیید شاخه و Commit مقصد و بررسی وضعیت سرور اجرا شوند. روش عادی انتشار، اسکریپت کنترل‌شده deploy.sh است.</p>
      <CodeBox title="ساخت Image مشترک Backend">{`cd ${PROJECT_DIR} && docker compose build api`}</CodeBox>
      <CodeBox title="به‌روزرسانی هم‌زمان API و Scheduler">{`cd ${PROJECT_DIR} && docker compose up -d api scheduler`}</CodeBox>
      <CodeBox title="ساخت و به‌روزرسانی Frontend">{`cd ${PROJECT_DIR} && docker compose up -d --build frontend`}</CodeBox>
      <CodeBox title="Build بدون Cache؛ فقط برای تغییر Dockerfile یا requirements.txt">{`cd ${PROJECT_DIR} && docker compose build --no-cache api && docker compose up -d api scheduler`}</CodeBox>
      <CodeBox title="بررسی یکسان بودن Image API و Scheduler">{`docker inspect trademun-api --format '{{.Image}}' && docker inspect trademun-scheduler --format '{{.Image}}'`}</CodeBox>
      <CodeBox title="بررسی سلامت API">{`curl --fail --silent --show-error http://127.0.0.1:8000/health`}</CodeBox>
      <CodeBox title="بررسی RAM و Swap">{`free -h`}</CodeBox>
      <CodeBox title="بررسی فضای دیسک و Docker">{`df -h && docker system df`}</CodeBox>
      <div className="rounded-xl border border-yellow-500/20 bg-yellow-500/5 p-3 text-xs text-yellow-400 leading-relaxed"><strong>قواعد مهم:</strong> با تغییر Backend، API و Scheduler باید از Image یکسان به‌روزرسانی شوند. در صورت تغییر Frontend، آن را نیز Build کنید. برای تغییرات مدل دیتابیس یا docker-compose.yml انتشار خودکار انجام ندهید. از docker compose down --rmi all، حذف Volumeها و پاک‌سازی اجباری Image/Build Cache استفاده نکنید. Cache و Imageهای نسخه قبلی برای Rollback ارزش دارند؛ پاک‌سازی فقط یک عملیات مستقل و پس از بررسی سلامت و فضای دیسک است.</div>
    </div>
  );
}
// ─── تب ۵: راهنمای مدیر ───
function AdminGuideTab() {
  return (
    <div className="space-y-5 text-sm text-gray-300 leading-relaxed">
      <div className="rounded-xl border border-[#d6ad60]/20 bg-[#d6ad60]/5 p-3 text-xs text-[#d6ad60]">راهنمای استفاده از بخش‌های مدیریتی تریدمون؛ اطلاعات ورود و دسترسی محرمانه در این راهنما درج نمی‌شود.</div>
      <section><h4 className="font-bold text-[#d6ad60] mb-1.5 flex items-center gap-1.5"><FileText className="h-4 w-4" /> ورود و سطح دسترسی</h4><p>با حساب مدیر مجاز و روش احراز هویت فعال وارد سایت شوید و از منوی حساب کاربری، پنل مدیریت را باز کنید. دسترسی به عملیات حساس مانند حذف بک‌آپ و بازیابی، به سطح دسترسی مدیر اصلی محدود است.</p></section>
      <section><h4 className="font-bold text-[#d6ad60] mb-1.5 flex items-center gap-1.5"><Server className="h-4 w-4" /> کاربران</h4><p>در تب «کاربران» می‌توانید کاربران را جست‌وجو و اطلاعات حساب و اشتراک را بررسی کنید، کاربر جدید بسازید، پلن یا تاریخ انقضا را مدیریت کنید و در صورت نیاز خروجی اکسل بگیرید. فایل خروجی شامل اطلاعات حساس کاربران است؛ آن را فقط در محل امن نگه دارید و برای دیگران ارسال نکنید.</p></section>
      <section><h4 className="font-bold text-[#d6ad60] mb-1.5 flex items-center gap-1.5"><FileText className="h-4 w-4" /> پرداخت‌ها، تراکنش‌ها و عودت وجه</h4><p>در تب «در حال بررسی» درخواست‌های پرداخت نیازمند رسیدگی را بررسی کنید. تب «تراکنش‌ها» و بخش «زیبال» برای مشاهده سوابق پرداخت درگاه هستند. در تب «عودت‌ها»، جزئیات درخواست را بررسی و سپس درباره تأیید یا رد آن تصمیم بگیرید؛ پیش از تأیید، مبلغ، کاربر و وضعیت تراکنش را تطبیق دهید.</p></section>
      <section><h4 className="font-bold text-[#d6ad60] mb-1.5 flex items-center gap-1.5"><BookOpen className="h-4 w-4" /> تیکت‌ها و پیام عمومی</h4><p>در بخش «تیکت‌ها» درخواست‌های پشتیبانی را پیگیری و پاسخ دهید. در تب «پیام عمومی» پیام‌های اطلاع‌رسانی برای کاربران ارسال می‌شود؛ متن، مخاطب و زمان ارسال را پیش از انتشار دوباره بررسی کنید.</p></section>
      <section><h4 className="font-bold text-[#d6ad60] mb-1.5 flex items-center gap-1.5"><Database className="h-4 w-4" /> مدیریت قیمت‌ها و راستی‌آزمایی</h4><p>در تب «مدیریت قیمت‌ها» مقادیر و پلن‌های تعریف‌شده را با دقت بازبینی و ذخیره کنید. بخش «راستی‌آزمایی» آمار و سوابق عملکرد سیگنال‌ها را نمایش می‌دهد؛ تغییر آمار نمایشی را با نتایج واقعی اشتباه نگیرید.</p></section>
      <section><h4 className="font-bold text-[#d6ad60] mb-1.5 flex items-center gap-1.5"><Activity className="h-4 w-4" /> بازدید و وضعیت کاربران</h4><p>در ابتدای تب «ابزارها»، تعداد کاربران دارای فعالیت ثبت‌شده در پنج دقیقه اخیر، بازدید صفحات امروز و دیروز و روند هفت‌روزه نمایش داده می‌شود. این آمار تجمیعی است و برای حفظ حریم خصوصی، شناسه بازدیدکننده و IP در این گزارش ارائه نمی‌شود.</p></section>
      <section><h4 className="font-bold text-[#d6ad60] mb-1.5 flex items-center gap-1.5"><ShieldAlert className="h-4 w-4" /> حالت تعمیرات</h4><p>از کنترل حالت تعمیرات فقط هنگام قطعی برنامه‌ریزی‌شده یا عملیات حساس استفاده کنید. فعال‌سازی آن دسترسی کاربران عادی به سایت را محدود می‌کند؛ پس از پایان کار، وضعیت را بررسی و سایت را دوباره فعال کنید. برای هر Build معمولی نیازی به فعال‌کردن حالت تعمیرات نیست.</p></section>
      <section><h4 className="font-bold text-[#d6ad60] mb-1.5 flex items-center gap-1.5"><Database className="h-4 w-4" /> بک‌آپ و بازیابی</h4><p>دکمه «بک‌آپ جدید» یک نسخه فشرده از دیتابیس ایجاد می‌کند. می‌توانید زمان و اندازه فایل‌ها را ببینید و نسخه موردنیاز را دانلود کنید. حذف بک‌آپ برگشت‌پذیر نیست؛ نسخه‌های لازم و یک کپی خارج از سرور را حفظ کنید. حذف گروهی به دسترسی مدیر اصلی نیاز دارد.</p><p className="mt-1">بازیابی PostgreSQL از پنل انجام نمی‌شود و فقط از طریق SSH امکان‌پذیر است. پیش از بازیابی، فایل دقیق را انتخاب و با gzip -t اعتبارسنجی کنید، یک بک‌آپ تازه از وضعیت فعلی بگیرید و بدانید که بازیابی می‌تواند داده‌های موجود را تغییر دهد.</p></section>
      <section><h4 className="font-bold text-[#d6ad60] mb-1.5 flex items-center gap-1.5"><Activity className="h-4 w-4" /> پایش سلامت و پاک‌سازی امن حافظه</h4><p>مرکز پایش، وضعیت API، اتصال دیتابیس با پرس‌وجوی فقط‌خواندنی، فضای دیسک، حافظه، سن آخرین بک‌آپ، وضعیت و آخرین اجرای Scheduler و تنظیمات پیام‌رسان‌ها را نشان می‌دهد. وضعیت زرد یا نامشخص نیازمند بررسی لاگ‌هاست و به‌تنهایی اثبات خرابی نیست.</p><p className="mt-1">دکمه «پاک‌سازی امن حافظه» فقط ورودی‌های منقضی‌شده کش را حذف می‌کند و داده‌های فعال و کارهای در حال اجرا را هدف قرار نمی‌دهد. کاهش مصرف RAM تضمین‌شده نیست.</p></section>
      <section><h4 className="font-bold text-[#d6ad60] mb-1.5 flex items-center gap-1.5"><Terminal className="h-4 w-4" /> انتشار و نگهداری سرور</h4><p>پیش از انتشار، شاخه و Commit تأییدشده، وضعیت فایل‌های سرور و نتیجه تست‌ها را بررسی کنید. روش معمول، اجرای کنترل‌شده deploy.sh روی نسخه تأییدشده است؛ از Reset اجباری شاخه سرور استفاده نکنید. هر تغییر Backend باید API و Scheduler را با Image یکسان به‌روزرسانی کند؛ در صورت تغییر Frontend، آن سرویس نیز باید Build شود.</p><p className="mt-1">پس از انتشار، سلامت API، وضعیت کانتینرها، لاگ‌ها و یکسان‌بودن Image API و Scheduler را بررسی کنید و سپس تست مرورگر دسکتاپ و موبایل را انجام دهید. از docker compose down --rmi all، حذف Volumeها و پاک‌سازی اجباری Imageها استفاده نکنید.</p></section>
      <div className="rounded-xl border border-yellow-500/20 bg-yellow-500/5 p-3 text-xs text-yellow-400 leading-relaxed"><strong>نکات امنیتی:</strong> رمز، کد یک‌بارمصرف، توکن و فایل خروجی کاربران را در چت یا کانال عمومی ارسال نکنید. عملیات حذف، بازیابی دیتابیس یا تغییر زیرساخت را بدون نسخه پشتیبان معتبر، بررسی مقصد و تأیید صریح انجام ندهید.</div>
    </div>
  );
}
// ─── کامپوننت اصلی ───
export function RestoreGuide({ backups }: { backups: any[] }) {
  const [isOpen, setIsOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<"restore" | "ssh" | "emergency" | "optimization" | "guide">("restore");

  const tabs = [
    { id: "restore", label: "راهنمای بازیابی", icon: RotateCcw },
    { id: "ssh", label: "تست SSH", icon: Terminal },
    { id: "emergency", label: "اضطراری", icon: AlertTriangle },
    { id: "optimization", label: "بهینه‌سازی", icon: Settings },
    { id: "guide", label: "راهنمای مدیر", icon: BookOpen },
  ];

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <Button 
        variant="outline" 
        onClick={() => setIsOpen(true)}
        className="gap-2 border-[#d6ad60]/30 text-[#d6ad60] hover:bg-[#d6ad60]/10"
      >
        <BookOpen className="h-4 w-4" /> راهنمای مدیر
      </Button>
      
      <DialogContent className="max-w-2xl max-h-[90vh] p-0 bg-[#051118] border-white/10 text-white gap-0 [&>button]:hidden">
        
        <DialogHeader className="flex flex-row items-center justify-between p-4 sm:p-5 border-b border-white/10 space-y-0">
          <DialogTitle className="text-[#d6ad60] flex items-center gap-2 text-base sm:text-lg">
            <BookOpen className="h-5 w-5" /> راهنمای جامع مدیر
          </DialogTitle>
          <button 
            onClick={() => setIsOpen(false)} 
            className="rounded-lg p-2 text-gray-400 hover:bg-white/10 hover:text-white transition-colors"
          >
            <X className="h-5 w-5" />
          </button>
        </DialogHeader>

        <div className="flex flex-wrap gap-1 border-b border-white/10 p-3">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              className={`flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-bold transition-colors ${
                activeTab === tab.id 
                  ? "bg-[#d6ad60] text-[#101827]" 
                  : "text-gray-400 hover:text-white hover:bg-white/5"
              }`}
            >
              <tab.icon className="h-3.5 w-3.5" />
              {tab.label}
            </button>
          ))}
        </div>

        <div className="p-4 sm:p-5 overflow-y-auto max-h-[60vh]">
          {activeTab === "restore" && <RestoreTab backups={backups} />}
          {activeTab === "ssh" && <SSHTestsTab />}
          {activeTab === "emergency" && <EmergencyTab />}
          {activeTab === "optimization" && <OptimizationTab />}
          {activeTab === "guide" && <AdminGuideTab />}
        </div>
      </DialogContent>
    </Dialog>
  );
}