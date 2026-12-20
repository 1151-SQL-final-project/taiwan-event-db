@echo off
rem One-click environment setup (B.1) and launcher: downloads a private Python into .python, installs packages,
rem installs the Access Database Engine if this PC has no Access driver, then starts the website.
rem Run it again later to start the website: finished steps are skipped (about 10 seconds).
rem Keep this file ASCII-only; all messages are printed by tools\setup.ps1 (UTF-8).
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
title Tandian
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\setup.ps1" %*
if errorlevel 1 pause
exit /b
