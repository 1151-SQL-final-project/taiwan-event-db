@echo off
chcp 950 >nul
rem 清除「啟動探點.bat」執行時產生的檔案：.venv、api\.secret_key、__pycache__。
rem 資料庫 db\events.accdb 與商家上傳的圖片 web\uploads 會保留。
rem 這個檔案用 Big5（cp950）存檔，開頭先切到 950 字碼頁，中文訊息才不會變亂碼。
rem 加上 /y 參數就不詢問、直接清除（自動測試用）。
cd /d "%~dp0"
title 清除探點啟動資料
if /i "%~1"=="/y" goto clean
echo 這會刪除「啟動探點.bat」執行時產生的檔案：
echo   .venv            Python 虛擬環境與套件（約 60 MB）
echo   api\.secret_key  登入用的金鑰
echo   __pycache__      Python 程式快取
echo 資料庫 db\events.accdb 會保留。
echo.
echo 請先關閉探點的黑色視窗（網站），再按任意鍵開始清除；不想清除請直接關掉這個視窗。
pause >nul

:clean
if exist ".venv" rmdir /s /q ".venv"
if exist "api\.secret_key" del /f /q "api\.secret_key"
for /d /r %%d in (__pycache__) do if exist "%%d" rmdir /s /q "%%d"
if exist "db\events.laccdb" del /f /q "db\events.laccdb"
echo.
if exist ".venv" goto failed
echo 清除完成。之後要再使用，雙擊「啟動探點.bat」會重新建立。
if /i not "%~1"=="/y" pause
exit /b 0

:failed
echo .venv 沒有刪乾淨，探點的網站可能還開著：請關掉黑色視窗後，再執行一次這個檔案。
if /i not "%~1"=="/y" pause
exit /b 1
