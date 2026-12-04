@echo off
rem Mungchi PC Office Bridge - double-click launcher (ASCII only, CRLF)
setlocal
if not exist "%~dp0scripts\start_office_bridge.bat" (
  echo [X] scripts\start_office_bridge.bat was not found.
  echo     Please extract the whole zip, keeping the scripts folder.
  pause
  exit /b 1
)
call "%~dp0scripts\start_office_bridge.bat" %*
if errorlevel 1 pause
exit /b 0
