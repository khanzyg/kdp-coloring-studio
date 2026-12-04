@echo off
setlocal EnableExtensions
cd /d "%~dp0.."

rem ---- 1. Find Python 3.9+ (ASCII only, CRLF line endings) ----
set "PY="
where python >nul 2>nul
if not errorlevel 1 set "PY=python"
if not defined PY (
  where py >nul 2>nul
  if not errorlevel 1 set "PY=py -3"
)
if not defined PY goto no_python

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
if errorlevel 1 goto old_python

rem ---- 2. Hand everything to the Python launcher ----
rem      (all console output, tunnel, token and cleanup live in launch_office.py)
%PY% "%~dp0launch_office.py" %*
if errorlevel 1 pause
exit /b 0

:no_python
echo.
echo [X] Python 3.9 or newer is required.
echo     Install it from https://www.python.org/downloads/
echo     and check "Add Python to PATH" during setup.
echo.
start "" https://www.python.org/downloads/
pause
exit /b 1

:old_python
echo.
echo [X] Your Python is too old. Please install 3.9 or newer.
%PY% --version
echo.
echo     Note: the Microsoft Store alias "python" can also cause this.
echo     Install from https://www.python.org/downloads/ and check "Add Python to PATH".
echo.
start "" https://www.python.org/downloads/
pause
exit /b 1
