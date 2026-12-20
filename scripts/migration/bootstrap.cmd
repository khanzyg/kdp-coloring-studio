@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || goto fail
where powershell.exe >nul 2>&1 || goto fail
set "MIG_PACK=%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath $env:MIG_PACK -File -Recurse -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_server.ps1" %*
set "rc=%errorlevel%"
if not "%rc%"=="0" pause
exit /b %rc%
:fail
echo Windows PowerShell or pack directory unavailable.
pause
exit /b 1
