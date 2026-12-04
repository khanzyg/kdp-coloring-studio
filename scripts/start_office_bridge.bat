@echo off
chcp 65001 >nul 2>&1
setlocal EnableExtensions
title 뭉치 PC 협업 사무실 - 실행
cd /d "%~dp0.."

set "PORT=%~1"
if "%PORT%"=="" set "PORT=8765"
set "TOKEN_FILE=.office_bridge.token"
set "TUNNEL_FILE=.office_bridge.tunnel"
set "SERVER_LOG=.office_bridge_server.log"
set "TUNNEL_LOG=.office_bridge_tunnel.log"

echo.
echo ============================================================
echo    뭉치 PC 협업 사무실 브리지 - 원클릭 세팅
echo ============================================================
echo.

rem ---------- 1. Python 찾기 ----------
set "PY="
where python >nul 2>nul && set "PY=python"
if "%PY%"=="" ( where py >nul 2>nul && set "PY=py -3" )
if "%PY%"=="" (
  echo [X] Python 3.9 이상이 필요합니다.
  echo     https://www.python.org/downloads/ 에서 설치하고
  echo     설치 화면에서 "Add Python to PATH" 를 꼭 체크하세요.
  echo.
  pause
  exit /b 1
)
%PY% -c "import sys;sys.exit(0 if sys.version_info>=(3,9) else 1)" >nul 2>nul
if errorlevel 1 (
  echo [X] Python 버전이 낮습니다. 3.9 이상으로 업데이트해 주세요.
  %PY% --version
  pause
  exit /b 1
)
echo [1/4] Python 확인 OK  ^(%PY%^)

rem ---------- 2. 이전 실행 정리 ----------
taskkill /FI "WINDOWTITLE eq Mungchi Office Bridge*" /T /F >nul 2>nul
taskkill /FI "WINDOWTITLE eq Mungchi Tunnel*" /T /F >nul 2>nul
if exist "%TOKEN_FILE%" del /q "%TOKEN_FILE%" >nul 2>nul
if exist "%TUNNEL_FILE%" del /q "%TUNNEL_FILE%" >nul 2>nul
if exist "%TUNNEL_LOG%" del /q "%TUNNEL_LOG%" >nul 2>nul

rem ---------- 3. 서버 기동 ----------
echo [2/4] 브리지 서버를 켜는 중...  ^(포트 %PORT%^)
start "Mungchi Office Bridge" /min cmd /c "%PY% scripts\pc_office_server.py --port %PORT% > %SERVER_LOG% 2>&1"

set /a TRIES=0
:wait_token
if exist "%TOKEN_FILE%" goto got_token
set /a TRIES+=1
if %TRIES% GEQ 60 goto no_server
timeout /t 1 /nobreak >nul
goto wait_token

:no_server
echo [X] 서버가 뜨지 않았습니다. 아래 로그를 확인해 주세요.
echo     %CD%\%SERVER_LOG%
echo.
type "%SERVER_LOG%"
pause
exit /b 1

:got_token
set /p TOKEN=<"%TOKEN_FILE%"
echo       서버 OK - 토큰을 받았습니다.
echo       대시보드: http://localhost:%PORT%/

rem ---------- 4. cloudflared ----------
set "CF=cloudflared"
where cloudflared >nul 2>nul && goto have_cf
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\cloudflared.exe" (
  set "PATH=%PATH%;%LOCALAPPDATA%\Microsoft\WinGet\Links"
  goto have_cf
)
echo.
echo [3/4] cloudflared 가 없습니다. 자동 설치를 시도합니다.
where winget >nul 2>nul
if errorlevel 1 goto manual_cf
echo       winget install -e --id Cloudflare.cloudflared
winget install -e --id Cloudflare.cloudflared --accept-package-agreements --accept-source-agreements
set "PATH=%PATH%;%LOCALAPPDATA%\Microsoft\WinGet\Links"
where cloudflared >nul 2>nul && goto have_cf
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\cloudflared.exe" goto have_cf
goto manual_cf

:manual_cf
echo.
echo [!] cloudflared 자동 설치가 안 됐습니다. 한 줄만 직접 실행해 주세요:
echo       winget install -e --id Cloudflare.cloudflared
echo     설치 후 이 창을 닫고 start_office_bridge.bat 를 다시 실행하면 됩니다.
echo     ^(터널 없이도 PC 안에서는 http://localhost:%PORT% 로 대시보드가 열립니다^)
set "NO_TUNNEL=1"
goto banner

:have_cf
echo [3/4] cloudflared OK - 터널을 여는 중...
start "Mungchi Tunnel" /min cmd /c "cloudflared tunnel --url http://localhost:%PORT% > %TUNNEL_LOG% 2>&1"

set /a TRIES=0
:wait_tunnel
if not exist "%TUNNEL_LOG%" goto tunnel_retry
findstr /C:"trycloudflare.com" "%TUNNEL_LOG%" >nul 2>nul && goto got_tunnel
:tunnel_retry
set /a TRIES+=1
if %TRIES% GEQ 60 goto tunnel_fail
timeout /t 1 /nobreak >nul
goto wait_tunnel

:tunnel_fail
echo [!] 터널 주소를 못 받았습니다. 로그를 확인하세요: %TUNNEL_LOG%
echo     PC 안에서는 http://localhost:%PORT% 로 쓸 수 있습니다.
echo.
type "%TUNNEL_LOG%"
set "NO_TUNNEL=1"
goto banner

:got_tunnel
set "TUNNEL="
for /f "usebackq delims=" %%U in (`powershell -NoProfile -Command "(Select-String -Path '%TUNNEL_LOG%' -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' -AllMatches).Matches.Value ^| Select-Object -First 1"`) do set "TUNNEL=%%U"
if "%TUNNEL%"=="" (
  for /f "tokens=2" %%U in ('findstr /R /C:"https://[a-z0-9-]*\.trycloudflare\.com" "%TUNNEL_LOG%"') do set "TUNNEL=%%U"
)
if not "%TUNNEL%"=="" > "%TUNNEL_FILE%" echo %TUNNEL%

:banner
echo.
echo [4/4] 대시보드를 브라우저로 엽니다...
start "" "http://localhost:%PORT%/"
timeout /t 2 /nobreak >nul

echo.
echo ============================================================
echo    준비 완료! 뭉치에게 아래 두 줄만 붙여넣으세요
echo ============================================================
echo.
if "%NO_TUNNEL%"=="" (
  echo    주소 : %TUNNEL%
) else (
  echo    주소 : ^(터널 없음 - PC 안에서만 사용 가능^)
  echo           winget install -e --id Cloudflare.cloudflared
)
echo    토큰 : %TOKEN%
echo.
echo ------------------------------------------------------------
echo    PC 대시보드 : http://localhost:%PORT%/
echo    이 창을 닫거나 Ctrl+C 를 누르면 서버와 터널이 꺼집니다.
echo ------------------------------------------------------------
echo.
echo    [보안] 토큰은 이 PC 안에만 저장되고 30초마다 바뀌지 않습니다.
echo           화면 공유 시 토큰이 보이지 않게 주의하세요.
echo.
echo    서버 로그 : %CD%\%SERVER_LOG%
echo    터널 로그 : %CD%\%TUNNEL_LOG%
echo.
pause

rem ---------- 종료 ----------
echo 브리지 서버와 터널을 종료합니다...
taskkill /FI "WINDOWTITLE eq Mungchi Office Bridge*" /T /F >nul 2>nul
taskkill /FI "WINDOWTITLE eq Mungchi Tunnel*" /T /F >nul 2>nul
if exist "%TOKEN_FILE%" del /q "%TOKEN_FILE%" >nul 2>nul
echo 종료했습니다. 창을 닫아 주세요.
timeout /t 2 /nobreak >nul
endlocal
