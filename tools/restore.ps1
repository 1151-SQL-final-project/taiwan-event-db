# 一鍵環境復原（由「一鍵環境復原.bat」執行）：把電腦和專題資料夾還原到執行一鍵環境建置之前的狀態。
#
# 會做的事：
#   1. 停止還在執行的探點網站（專題資料夾裡的 Python）
#   2. 刪除一鍵環境建置與啟動時產生的檔案：.python（Python 與套件）、.venv、.setup（下載的安裝檔與紀錄）、
#      api\.secret_key（登入金鑰）、所有 __pycache__（程式快取）、web\uploads（網站上傳的圖片）、Access 的 .laccdb 鎖定檔
#   3. 資料庫還原成建置前的樣子（一鍵環境建置第一次執行時備份在 .setup\events.before-setup.accdb）；
#      建置前沒有資料庫的話，刪掉建置時產生的資料庫
#   4. Access Database Engine 是一鍵環境建置裝的，就解除安裝（電腦原本就有的不會動）
#   5. 移除指向這個資料夾的桌面捷徑「探點」、Access 信任位置（建立過才有）
# -Yes：不詢問，直接還原（自動測試用）。
# 這個檔案用 UTF-8（含 BOM）存檔，Windows PowerShell 5.1 才讀得懂中文。
param([switch]$Yes)

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$Root = Split-Path -Parent $PSScriptRoot
$SetupDir = Join-Path $Root ".setup"
function Step($msg) { Write-Host ""; Write-Host "▶ $msg" -ForegroundColor Cyan }
function Ok($msg) { Write-Host "✓ $msg" -ForegroundColor Green }

Write-Host "探點 一鍵環境復原" -ForegroundColor Cyan
Write-Host "專題資料夾：$Root"
if (-not $Yes) {
    Write-Host ""
    Write-Host "會停止探點網站，刪除建置與啟動時產生的檔案（Python、套件、登入金鑰、快取、上傳的圖片），"
    Write-Host "把資料庫還原成建置前的樣子（網站上新增的帳號、收藏、活動都會清除），"
    Write-Host "並解除安裝由一鍵環境建置安裝的 Access Database Engine。"
    $answer = Read-Host "確定要還原嗎？輸入 Y 後按 Enter"
    if ($answer -notin "Y", "y") { Write-Host "已取消，沒有做任何變更。"; exit 0 }
}

# ---- 1. 停止網站 ----
Step "停止探點網站"
$running = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($Root, [StringComparison]::OrdinalIgnoreCase) }
$running | Stop-Process -Force -ErrorAction SilentlyContinue
if ($running) { Start-Sleep -Seconds 2; Ok "已停止 $(@($running).Count) 個程式" } else { Ok "網站沒有在執行" }

# ---- 4. Access Database Engine（要在刪掉 .setup 之前，裡面有安裝紀錄）----
$aceMark = Join-Path $SetupDir "installed_ace.txt"
if (Test-Path $aceMark) {
    Step "解除安裝 Microsoft Access Database Engine 2016（由一鍵環境建置安裝）"
    $keys = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*", "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*"
    $products = Get-ItemProperty $keys -ErrorAction SilentlyContinue |
        Where-Object { $_.DisplayName -like "Microsoft Access database engine 2016*" -and $_.PSChildName -like "{*}" }
    foreach ($prod in $products) {
        Write-Host "  $($prod.DisplayName)：Windows 會詢問是否允許變更，請按「是」"
        try {
            $p = Start-Process msiexec.exe -ArgumentList "/x", $prod.PSChildName, "/quiet", "/norestart" -Verb RunAs -Wait -PassThru
            if ($p.ExitCode -in 0, 3010) { Ok "已解除安裝" } else { Write-Host "  ！解除安裝結束代碼 $($p.ExitCode)" -ForegroundColor Yellow }
        } catch { Write-Host "  ！沒有取得系統管理員權限，沒有解除安裝（可以再執行一次，或到「設定 → 應用程式」移除）" -ForegroundColor Yellow }
    }
    if (-not $products) { Ok "已經不在這台電腦上" }
}

# ---- 3. 資料庫 ----
Step "還原資料庫"
$db = Join-Path $Root "db\events.accdb"
$original = Join-Path $SetupDir "events.before-setup.accdb"
Get-ChildItem (Join-Path $Root "db") -Filter "*.laccdb" -ErrorAction SilentlyContinue | Remove-Item -Force
if (Test-Path $original) {
    Copy-Item $original $db -Force
    Ok "資料庫已還原成建置前的樣子"
} elseif (Test-Path (Join-Path $SetupDir "created_db.txt")) {
    Remove-Item $db -Force -ErrorAction SilentlyContinue
    Ok "已刪除建置時產生的資料庫"
} else {
    Ok "沒有建置前的備份（沒有執行過一鍵環境建置），保留目前的資料庫"
}

# ---- 2. 建置與啟動時產生的檔案 ----
Step "刪除建置與啟動時產生的檔案"
foreach ($rel in ".python", ".venv", ".setup", "api\.secret_key", "web\uploads") {
    $path = Join-Path $Root $rel
    if (Test-Path $path) { Remove-Item $path -Recurse -Force -ErrorAction SilentlyContinue; Write-Host "  刪除 $rel" }
}
Get-ChildItem $Root -Directory -Recurse -Filter "__pycache__" -Force -ErrorAction SilentlyContinue |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

# ---- 5. 桌面捷徑、Access 信任位置 ----
$lnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "探點.lnk"
if (Test-Path $lnk) {
    $target = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk).TargetPath
    if ($target -and $target.StartsWith($Root, [StringComparison]::OrdinalIgnoreCase)) { Remove-Item $lnk -Force; Write-Host "  刪除桌面捷徑「探點」" }
}
$trust = "HKCU:\Software\Microsoft\Office\16.0\Access\Security\Trusted Locations\TaiwanEventDB"
if ((Test-Path $trust) -and ((Get-ItemProperty $trust).Path -like "$Root*")) { Remove-Item $trust -Force; Write-Host "  移除 Access 信任位置" }

# ---- 檢查 ----
$left = @(".python", ".venv", ".setup", "api\.secret_key") | Where-Object { Test-Path (Join-Path $Root $_) }
$left += @(Get-ChildItem $Root -Directory -Recurse -Filter "__pycache__" -Force -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
Write-Host ""
if ($left) {
    Write-Host "✗ 還有檔案沒刪掉（可能被其他程式開著）：" -ForegroundColor Red
    $left | ForEach-Object { Write-Host "  $_" }
    Write-Host "  關掉探點的視窗和 Access 後，再執行一次「一鍵環境復原.bat」。"
    exit 1
}
Ok "還原完成：已回到執行一鍵環境建置之前的狀態"
exit 0
