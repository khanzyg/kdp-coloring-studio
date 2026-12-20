@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || goto fail
where powershell.exe >nul 2>&1 || goto fail
set "MIG_PACK=%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath $env:MIG_PACK -File -Recurse -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue"
rem setup_server prints the Korean UAC notice immediately before elevation.
echo Setup will continue in the administrator window.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_server.ps1" %*
set "rc=%errorlevel%"
echo Check the result in the administrator window and setup_state.json.
for %%A in (%*) do if /i "%%~A"=="-NoPause" exit /b %rc%
for %%A in (%*) do if /i "%%~A"=="-DryRun" exit /b %rc%
pause
exit /b %rc%
:fail
echo Windows PowerShell or pack directory unavailable.
pause
exit /b 1
