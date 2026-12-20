# 在一台乾淨的 Windows 上測一鍵環境建置與一鍵環境復原（B.4）：
#   建置前的狀態 → 一鍵環境建置 → 使用網站（登入、看通知、註冊）→ 一鍵環境復原 → 檢查有沒有留下任何東西
# 用法：powershell -ExecutionPolicy Bypass -File tests\windows_setup_test.ps1 -Target C:\test\SpotGo -Log C:\test\log
#   Target：解壓縮後的專題資料夾（建議先複製一份，測完會被還原）；Log：結果放這裡（result.txt 最後一行是 PASS 或 FAIL）
# GitHub Actions（.github/workflows/windows-setup.yml）和虛擬機測試都用這個腳本。
param([Parameter(Mandatory)][string]$Target, [Parameter(Mandatory)][string]$Log, [int]$Port = 8000)

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
New-Item -ItemType Directory -Force -Path $Log | Out-Null
$Result = Join-Path $Log "result.txt"
function Say($m) { $line = "$(Get-Date -Format HH:mm:ss) $m"; Write-Host $line; Add-Content -Path $Result -Value $line -Encoding UTF8 }
function Snapshot { Get-ChildItem $Target -Recurse -Force | ForEach-Object { $_.FullName.Substring($Target.Length) } | Sort-Object }
function AccessDrivers { @(Get-OdbcDriver -ErrorAction SilentlyContinue | Where-Object Name -like "*accdb*" | ForEach-Object { "$($_.Name) [$($_.Platform)]" }) }
function AceProducts {
    @(Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*", "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*" -ErrorAction SilentlyContinue |
      Where-Object { $_.DisplayName -like "*Access database engine*" -or $_.DisplayName -like "Microsoft Office*" -or $_.DisplayName -like "Microsoft 365*" } |
      ForEach-Object DisplayName | Sort-Object -Unique)
}
function PythonOnPath { @(Get-Command python, py -ErrorAction SilentlyContinue | ForEach-Object Source) -join ", " }
$problems = @()

$os = Get-CimInstance Win32_OperatingSystem
Say "== 建置前 =="
Say "Windows：$($os.Caption)（$($os.Version)，$($os.OSArchitecture)）"
Say "系統裡的 Python：$(PythonOnPath)"
$driversBefore = AccessDrivers; $productsBefore = AceProducts
Say "Access 驅動程式：$($driversBefore -join '；')"
Say "Office／Access Database Engine：$($productsBefore -join '；')"
$pipCacheBefore = Test-Path "$env:LOCALAPPDATA\pip\Cache"
Say "pip 下載快取資料夾：$pipCacheBefore"
$before = Snapshot
Say "專題資料夾檔案數：$($before.Count)；附資料庫：$(Test-Path "$Target\db\events.accdb")（沒有的話一鍵環境建置會自己產生）"

Say "== 一鍵環境建置（第一次）=="
$sw = [Diagnostics.Stopwatch]::StartNew()
cmd /c "`"$Target\一鍵環境建置.bat`" -NoStart < NUL" 2>&1 | Out-File "$Log\setup_output.txt" -Encoding utf8
$code = $LASTEXITCODE
Say "結束代碼 $code，花了 $([int]$sw.Elapsed.TotalSeconds) 秒（完整輸出：setup_output.txt）"
if ($code -ne 0) { $problems += "一鍵環境建置結束代碼 $code" }
if (-not (Test-Path "$Target\.python\python.exe")) { $problems += "一鍵環境建置後沒有 .python\python.exe" }
Say "Python：$(Test-Path "$Target\.python\python.exe")；.setup：$((Get-ChildItem "$Target\.setup" -Recurse -Name -ErrorAction SilentlyContinue) -join ', ')"
Say "Access 驅動程式：$((AccessDrivers) -join '；')"
Say "Office／Access Database Engine：$((AceProducts) -join '；')"

Say "== 再次雙擊一鍵環境建置：啟動網站 =="
$sw = [Diagnostics.Stopwatch]::StartNew()
$launcher = Start-Process cmd.exe -ArgumentList "/c `"`"$Target\一鍵環境建置.bat`" -NoBrowser -Port $Port < NUL`"" -WorkingDirectory $Target `
    -RedirectStandardOutput "$Log\start_output.txt" -RedirectStandardError "$Log\start_error.txt" -PassThru -WindowStyle Hidden
$site = $null
foreach ($i in 1..300) {
    try { $site = Invoke-RestMethod "http://127.0.0.1:$Port/api/events?page_size=1" -TimeoutSec 3; break } catch { Start-Sleep 2 }
}
if ($site) {
    Say "網站可用（$([int]$sw.Elapsed.TotalSeconds) 秒）：上架中活動 $($site.total) 場"
    try {
        $page = Invoke-WebRequest "http://127.0.0.1:$Port/" -UseBasicParsing
        Say "首頁 HTTP $($page.StatusCode)，標題是探點：$($page.Content -like '*<title>*探點*')"
        $login = Invoke-RestMethod "http://127.0.0.1:$Port/api/auth/login" -Method Post -ContentType "application/json; charset=utf-8" `
            -Body ([Text.Encoding]::UTF8.GetBytes('{"email":"student@example.com","password":"test1234"}'))
        $notes = Invoke-RestMethod "http://127.0.0.1:$Port/api/notifications" -Headers @{ Authorization = "Bearer $($login.token)" }
        Say "示範同學登入成功：$([bool]$login.token)；通知 $(@($notes.items).Count) 則（未讀 $($notes.unread)）"
        $reg = Invoke-RestMethod "http://127.0.0.1:$Port/api/auth/register" -Method Post -ContentType "application/json; charset=utf-8" `
            -Body ([Text.Encoding]::UTF8.GetBytes('{"name":"乾淨環境測試","email":"clean-test@example.com","password":"password123","role":1}'))
        Say "註冊新帳號（寫入資料庫）：$([bool]$reg.token)"
        $stats = Invoke-RestMethod "http://127.0.0.1:$Port/api/stats"
        Say "數據頁 API 正常：$([bool]$stats)"
    } catch { $problems += "使用網站時出錯：$($_.Exception.Message)"; Say "！使用網站時出錯：$($_.Exception.Message)" }
} else {
    $problems += "網站 10 分鐘內沒有啟動"
    Say "！網站沒有啟動（見 start_output.txt）"
}

Say "== 一鍵環境復原（網站還開著，讓腳本自己停止）=="
cmd /c "`"$Target\一鍵環境復原.bat`" /y < NUL" 2>&1 | Out-File "$Log\restore_output.txt" -Encoding utf8
$code = $LASTEXITCODE
Say "結束代碼 $code（完整輸出：restore_output.txt）"
if ($code -ne 0) { $problems += "一鍵環境復原結束代碼 $code" }
Start-Sleep 3
$stillRunning = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($Target, [StringComparison]::OrdinalIgnoreCase) })
Say "網站程式還在執行：$($stillRunning.Count) 個"
if ($stillRunning) { $problems += "復原後還有程式在執行" }

Say "== 復原後檢查 =="
$after = Snapshot
$extra = @(Compare-Object $before $after | Where-Object SideIndicator -eq "=>" | ForEach-Object InputObject)
$missing = @(Compare-Object $before $after | Where-Object SideIndicator -eq "<=" | ForEach-Object InputObject)
Say "多出來的檔案：$(if ($extra) { $extra -join ', ' } else { '沒有' })"
Say "少掉的檔案：$(if ($missing) { $missing -join ', ' } else { '沒有' })"
if ($extra) { $problems += "復原後多出檔案" }
if ($missing) { $problems += "復原後少了檔案" }
$driversAfter = AccessDrivers; $productsAfter = AceProducts
Say "Access 驅動程式：$($driversAfter -join '；')（建置前：$($driversBefore -join '；')）"
Say "Office／Access Database Engine：$($productsAfter -join '；')（建置前：$($productsBefore -join '；')）"
if (($driversAfter -join '|') -ne ($driversBefore -join '|')) { $problems += "Access 驅動程式和建置前不同" }
if (($productsAfter -join '|') -ne ($productsBefore -join '|')) { $problems += "安裝的程式和建置前不同" }
Say "系統裡的 Python：$(PythonOnPath)"
$pipCacheAfter = Test-Path "$env:LOCALAPPDATA\pip\Cache"
Say "pip 下載快取資料夾：$pipCacheAfter（建置前：$pipCacheBefore）"
if ($pipCacheAfter -and -not $pipCacheBefore) { $problems += "留下 pip 下載快取" }

Say "== 結果：$(if ($problems) { 'FAIL' } else { 'PASS' }) =="
$problems | ForEach-Object { Say "  問題：$_" }
if ($problems) { exit 1 } else { exit 0 }
