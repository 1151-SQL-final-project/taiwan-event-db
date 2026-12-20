@echo off
rem Tandian launcher: starts the website and opens the browser.
rem First time (no .python / .venv yet) it runs the one-click setup (tools\setup.ps1) instead.
rem Keep this file ASCII-only; all messages are printed by tools\start.py / tools\setup.ps1.
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
title Tandian
if exist ".python\python.exe" (
  ".python\python.exe" tools\start.py %*
) else if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" tools\start.py %*
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\setup.ps1"
)
if errorlevel 1 pause
exit /b
