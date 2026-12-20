# 一鍵環境建置（由「一鍵環境建置.bat」執行）：在 Windows 上準備好執行探點需要的一切，然後啟動網站。
# 之後每次要開網站也是執行它：已經建置好的步驟會跳過，約 10 秒就會啟動。
#
# 會做的事（已經做過的會跳過）：
#   1. 下載 Python 3.12 免安裝版（python.org 官方 embeddable 版）到專題資料夾的 .python\
#      不安裝到系統、不改 PATH、不寫登錄檔；位元數跟著 Office（沒有 Office 用 64 位元）
#   2. 安裝執行網站需要的套件到 .python\ 裡（不留下載快取）
#   3. 檢查 Access 資料庫驅動程式；沒有的話下載並安裝 Microsoft Access Database Engine 2016
#      （需要系統管理員權限，會跳出 Windows 的確認視窗），並記錄「是這個腳本裝的」，一鍵環境復原時會移除
#   4. 啟動網站並用瀏覽器打開（-NoStart：只建置，不啟動；-NoBrowser：不打開瀏覽器；-Port 8001：指定連接埠）
# 下載的檔案和紀錄放在 .setup\，一鍵環境復原（tools\restore.ps1）會依紀錄把環境還原到建置前。
# 第一次建置時先把資料庫備份到 .setup\events.before-setup.accdb（資料夾裡平常只有一個資料庫），
# 一鍵環境復原用它把資料庫還原成建置前的樣子，再連同 .setup 一起刪掉。
# 這個檔案用 UTF-8（含 BOM）存檔，Windows PowerShell 5.1 才讀得懂中文。
param([switch]$NoStart, [switch]$NoBrowser, [int]$Port = 0)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"  # 不顯示下載進度條，下載快很多
[Console]::OutputEncoding = [Text.Encoding]::UTF8
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Root = Split-Path -Parent $PSScriptRoot
$SetupDir = Join-Path $Root ".setup"
$Downloads = Join-Path $SetupDir "downloads"
$PyDir = Join-Path $Root ".python"
$Py = Join-Path $PyDir "python.exe"
$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"  # 開發時自己建的虛擬環境（有就沿用，不另外下載 Python）
$PyVersion = "3.12.10"

function Step($msg) { Write-Host ""; Write-Host "▶ $msg" -ForegroundColor Cyan }
function Ok($msg) { Write-Host "✓ $msg" -ForegroundColor Green }
function Fail($msg, $fix) {
    Write-Host ""; Write-Host "✗ $msg" -ForegroundColor Red
    if ($fix) { Write-Host "  → $fix" }
    Write-Host "  詳細說明見「環境建置說明.md」。"
    exit 1
}
function Download($url, $file) {
    New-Item -ItemType Directory -Force -Path $Downloads | Out-Null
    $path = Join-Path $Downloads $file
    if (-not (Test-Path $path)) {
        Write-Host "  下載 $url"
        try { Invoke-WebRequest -Uri $url -OutFile "$path.part" -UseBasicParsing; Move-Item "$path.part" $path -Force }
        catch { Remove-Item "$path.part" -ErrorAction SilentlyContinue; Fail "下載失敗：$url" "請確認有網路，再執行一次" }
    }
    return $path
}

# Office 的位元數（32 或 64）；沒有 Office 回傳 $null。和 tools\check_env.py 的判斷方式相同
function Get-OfficeBits {
    $c2r = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Office\ClickToRun\Configuration" -ErrorAction SilentlyContinue
    if ($c2r.Platform -eq "x64") { return 64 }
    if ($c2r.Platform -eq "x86") { return 32 }
    foreach ($ver in "16.0", "15.0", "14.0") {
        foreach ($base in "HKLM:\SOFTWARE\Microsoft", "HKLM:\SOFTWARE\WOW6432Node\Microsoft") {
            $k = Get-ItemProperty "$base\Office\$ver\Outlook" -ErrorAction SilentlyContinue
            if ($k.Bitness -eq "x64") { return 64 }
            if ($k.Bitness -eq "x86") { return 32 }
        }
    }
    return $null
}

Write-Host "探點 一鍵環境建置" -ForegroundColor Cyan
Write-Host "專題資料夾：$Root"
New-Item -ItemType Directory -Force -Path $SetupDir | Out-Null
$dbFile = Join-Path $Root "db\events.accdb"
$dbBackup = Join-Path $SetupDir "events.before-setup.accdb"
if (-not (Test-Path $dbBackup)) {
    if (Test-Path $dbFile) {
        Copy-Item $dbFile $dbBackup  # 啟動網站會改到資料庫（自動下架、註冊、收藏），先留一份建置前的
    } elseif (-not (Test-Path (Join-Path $SetupDir "created_db.txt"))) {
        # 建置前沒有資料庫（繳交版已附上，不會發生）：記下來，一鍵環境復原時刪掉產生的資料庫
        Set-Content -Path (Join-Path $SetupDir "created_db.txt") -Value "資料庫由一鍵環境建置產生" -Encoding UTF8
    }
}

# ---- 1. Python 免安裝版 ----
if (Test-Path $Py) {
    Ok "Python 已經準備好（.python）"
} elseif (Test-Path $VenvPy) {
    $Py = $VenvPy
    Ok "沿用既有的虛擬環境（.venv）"
} else {
    $officeBits = Get-OfficeBits
    $arch = if ($officeBits -eq 32) { "win32" } else { "amd64" }
    Step "下載 Python $PyVersion 免安裝版（$arch，配合 Office 的位元數：$(if ($officeBits) { "$officeBits 位元" } else { '沒有 Office，用 64 位元' })）"
    $zip = Download "https://www.python.org/ftp/python/$PyVersion/python-$PyVersion-embed-$arch.zip" "python-$PyVersion-embed-$arch.zip"
    Expand-Archive -Path $zip -DestinationPath $PyDir -Force
    # 免安裝版預設不載入 site-packages：打開 import site，套件才找得到
    $pth = Get-ChildItem $PyDir -Filter "python*._pth" | Select-Object -First 1
    $lines = (Get-Content $pth.FullName) -replace "^#\s*import site", "import site"
    if ($lines -notcontains "Lib\site-packages") { $lines = @("Lib\site-packages") + $lines }
    [IO.File]::WriteAllLines($pth.FullName, $lines)
    Step "安裝 pip"
    $getPip = Download "https://bootstrap.pypa.io/get-pip.py" "get-pip.py"
    & $Py $getPip --no-cache-dir --no-warn-script-location --disable-pip-version-check | Out-Host
    if ($LASTEXITCODE -ne 0) { Remove-Item $PyDir -Recurse -Force; Fail "安裝 pip 失敗" "請確認有網路，再執行一次" }
    Ok "Python $PyVersion（$arch）已放在 .python"
}

# ---- 2. 套件，3. Access 驅動程式 ----
# start.py --check-only：裝好執行需要的套件，再檢查驅動程式（有：0；沒有：3）
Step "安裝執行需要的套件、檢查 Access 資料庫驅動程式"
& $Py (Join-Path $Root "tools\start.py") --check-only | Out-Host
$check = $LASTEXITCODE
if ($check -eq 3) {
    $bits = [int](& $Py -c "import struct; print(struct.calcsize('P') * 8)")
    $file = if ($bits -eq 64) { "accessdatabaseengine_X64.exe" } else { "accessdatabaseengine.exe" }
    Step "這台電腦沒有 Access 資料庫驅動程式，安裝 Microsoft Access Database Engine 2016（$bits 位元，約 80 MB）"
    $exe = Download "https://download.microsoft.com/download/3/5/C/35C84C36-661A-44E6-9324-8786B8DBE231/$file" $file
    Write-Host "  Windows 會詢問是否允許變更，請按「是」"
    try { $p = Start-Process -FilePath $exe -ArgumentList "/quiet", "/norestart" -Verb RunAs -Wait -PassThru }
    catch { Fail "沒有取得系統管理員權限，Access 資料庫驅動程式沒有安裝" "再執行一次，Windows 詢問時按「是」" }
    Set-Content -Path (Join-Path $SetupDir "installed_ace.txt") -Value "$bits 位元，$(Get-Date -Format 'yyyy/MM/dd HH:mm') 由一鍵環境建置安裝" -Encoding UTF8
    & $Py (Join-Path $Root "tools\start.py") --check-only | Out-Host
    $check = $LASTEXITCODE
    if ($check -eq 3) {
        Fail "安裝後還是找不到 Access 資料庫驅動程式（安裝程式結束代碼 $($p.ExitCode)）" `
             "多半是電腦裡已經有另一種位元數的 Office 元件；請安裝和 Office 同位元數的 Access Database Engine"
    }
}
if ($check -ne 0) { Fail "套件安裝或環境檢查失敗（見上方訊息）" "請確認有網路，再執行一次" }
Ok "環境建置完成"

# ---- 4. 啟動網站 ----
if ($NoStart) { exit 0 }
Step "啟動網站（關掉這個視窗就會停止網站；之後要再開，再雙擊一次「一鍵環境建置.bat」）"
$startArgs = @((Join-Path $Root "tools\start.py"))
if ($NoBrowser) { $startArgs += "--no-browser" }
if ($Port) { $startArgs += "--port", "$Port" }
& $Py @startArgs
exit $LASTEXITCODE
