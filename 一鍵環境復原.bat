@echo off
rem One-click environment restore (B.2): stops the website and puts this PC and folder back to the
rem state before the one-click setup (see tools\restore.ps1). Add /y to skip the question.
rem Keep this file ASCII-only; all messages are printed by tools\restore.ps1 (UTF-8).
cd /d "%~dp0"
chcp 65001 >nul
title Tandian restore
if /i "%~1"=="/y" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\restore.ps1" -Yes
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\restore.ps1"
)
set CODE=%errorlevel%
if /i not "%~1"=="/y" pause
exit /b %CODE%
