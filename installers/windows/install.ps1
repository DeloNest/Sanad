# مثبّت سند لويندوز بنقرة واحدة (بدون الحاجة إلى Docker)
$ErrorActionPreference = "Stop"

Write-Host "=== تثبيت سند (Sanad v2.0) على ويندوز ===" -ForegroundColor Cyan

$InstallDir = "$env:LOCALAPPDATA\Sanad"
$DataDir = "$InstallDir\data"
$ExportsDir = "$InstallDir\exports"
New-Item -ItemType Directory -Force -Path $InstallDir, $DataDir, $ExportsDir | Out-Null

# 1. نسخ ملفات الخادم وواجهة الويب المبنية
$RepoRoot = Resolve-Path "$PSScriptRoot\..\.."
Copy-Item -Recurse -Force "$RepoRoot\server" "$InstallDir\server"
if (Test-Path "$RepoRoot\web\dist") {
    New-Item -ItemType Directory -Force -Path "$InstallDir\web" | Out-Null
    Copy-Item -Recurse -Force "$RepoRoot\web\dist" "$InstallDir\web\dist"
}
Copy-Item -Force "$PSScriptRoot\sanad_tray.py" "$InstallDir\sanad_tray.py"

# 2. تهيئة بيئة Python عبر uv
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "تثبيت مدير الحزم uv..."
    irm https://astral.sh/uv/install.ps1 | iex
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}
Set-Location "$InstallDir\server"
uv sync --frozen

# 3. توليد مفاتيح التشفير تلقائياً عند أول تثبيت
$EnvFile = "$InstallDir\server\.env"
if (-not (Test-Path $EnvFile)) {
    $EncKey = -join ((1..32) | ForEach-Object { "{0:x2}" -f (Get-Random -Maximum 256) })
    $Pepper = -join ((1..32) | ForEach-Object { "{0:x2}" -f (Get-Random -Maximum 256) })
    @"
APP_ENV=production
EMBEDDED_WORKER=true
AUTO_INIT_DB=true
DATABASE_URL=sqlite+aiosqlite:///$($DataDir.Replace('\','/'))/secretary.db
EXPORTS_DIR=$($ExportsDir.Replace('\','/'))
ENC_KEY=$EncKey
PEPPER=$Pepper
TIMEZONE=Asia/Riyadh
"@ | Set-Content -Encoding UTF8 $EnvFile
}

# 4. تسجيل مهمة بدء التشغيل التلقائي مع ويندوز (خدمة خلفية + أيقونة Tray)
$PythonW = "$InstallDir\server\.venv\Scripts\pythonw.exe"
$Action = New-ScheduledTaskAction -Execute $PythonW -Argument "`"$InstallDir\sanad_tray.py`"" -WorkingDirectory "$InstallDir\server"
$Trigger = New-ScheduledTaskTrigger -AtLogOn
Register-ScheduledTask -TaskName "SanadAssistantCore" -Action $Action -Trigger $Trigger -Force | Out-Null

# 5. تشغيل النواة وفتح معالج الإعداد في المتصفح
Start-Process -FilePath $PythonW -ArgumentList "`"$InstallDir\sanad_tray.py`"" -WorkingDirectory "$InstallDir\server"
Start-Sleep -Seconds 3
Start-Process "http://127.0.0.1:8000"
Write-Host "تم التثبيت بنجاح! سند يعمل الآن على http://127.0.0.1:8000" -ForegroundColor Green
