# أداة التحديث الآمن التلقائي لنسخة سند على ويندوز (مع نسخ احتياطي وRollback تلقائي)
$ErrorActionPreference = "Stop"

$Repo = "DeloNest/Sanad"
$InstallDir = "$env:LOCALAPPDATA\Sanad"
$DataDir = "$InstallDir\data"
$BackupDir = "$InstallDir\backups"

Write-Host "=== التحقق من تحديثات سند (Windows) ===" -ForegroundColor Cyan

$Release = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/releases/latest" -Headers @{ Accept = "application/vnd.github+json" }
$Tag = $Release.tag_name
$Asset = $Release.assets | Where-Object { $_.name -like "Sanad-windows-*.zip" } | Select-Object -First 1

if (-not $Asset) {
    Write-Error "لم يتم العثور على حزمة ويندوز في الإصدار $Tag"
    exit 1
}

Write-Host "تم العثور على الإصدار: $Tag ($($Asset.name))" -ForegroundColor Green

$TmpDir = Join-Path $env:TEMP "sanad_update_$Tag"
if (Test-Path $TmpDir) { Remove-Item -Recurse -Force $TmpDir }
New-Item -ItemType Directory -Force -Path $TmpDir, $BackupDir | Out-Null

$ZipPath = Join-Path $TmpDir $Asset.name
Write-Host "جاري تنزيل التحديث..."
Invoke-WebRequest -Uri $Asset.browser_download_url -OutFile $ZipPath
Expand-Archive -Path $ZipPath -DestinationPath $TmpDir -Force

# 1. أخذ نسخة احتياطية كاملة لقاعدة البيانات قبل التحديث
$DbPath = "$DataDir\secretary.db"
$PythonExe = "$InstallDir\server\.venv\Scripts\python.exe"
if ((Test-Path $DbPath) -and (Test-Path "$TmpDir\scripts\safe_update.py")) {
    $Ts = Get-Date -Format "yyyyMMdd_HHmmss"
    Copy-Item "$DbPath" "$BackupDir\secretary_$Ts.db" -Force
    Write-Host "تم حفظ نسخة احتياطية: $BackupDir\secretary_$Ts.db" -ForegroundColor Yellow
}

# 2. إيقاف عملية سند الحالية بهدوء
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*sanad_tray.py*" -or $_.CommandLine -like "*app.main:app*" } | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
}
Start-Sleep -Seconds 2

# 3. تحديث الملفات مع الحفاظ على .env والبيانات
$EnvBackup = $null
if (Test-Path "$InstallDir\server\.env") {
    $EnvBackup = Get-Content -Raw "$InstallDir\server\.env"
}

Copy-Item -Recurse -Force "$TmpDir\server\*" "$InstallDir\server\"
if (Test-Path "$TmpDir\web\dist") {
    New-Item -ItemType Directory -Force -Path "$InstallDir\web" | Out-Null
    Copy-Item -Recurse -Force "$TmpDir\web\dist" "$InstallDir\web\"
}
if (Test-Path "$TmpDir\installers\windows\sanad_tray.py") {
    Copy-Item -Force "$TmpDir\installers\windows\sanad_tray.py" "$InstallDir\sanad_tray.py"
}
if (Test-Path "$TmpDir\installers\windows\update.ps1") {
    Copy-Item -Force "$TmpDir\installers\windows\update.ps1" "$InstallDir\update.ps1"
}
if ($EnvBackup) {
    Set-Content -Path "$InstallDir\server\.env" -Value $EnvBackup -Encoding UTF8
}

# 4. تحديث الاعتماديات وتشغيل الترحيل الآمن مع Rollback عند الفشل
Set-Location "$InstallDir\server"
uv sync --frozen
if (Test-Path $DbPath) {
    & $PythonExe "$TmpDir\scripts\safe_update.py" "$DbPath" "$BackupDir"
}

# 5. إعادة تشغيل سند
$PythonW = "$InstallDir\server\.venv\Scripts\pythonw.exe"
Start-Process -FilePath $PythonW -ArgumentList "`"$InstallDir\sanad_tray.py`"" -WorkingDirectory "$InstallDir\server"
Start-Sleep -Seconds 3
Remove-Item -Recurse -Force $TmpDir -ErrorAction SilentlyContinue

Write-Host "تم تحديث سند بنجاح إلى الإصدار $Tag!" -ForegroundColor Green
