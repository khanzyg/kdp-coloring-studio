@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === AI 협업 사무실 (Electron 셸) ===
if not exist node_modules (
  echo 처음 실행입니다. Electron 을 설치합니다 ^(인터넷 필요, 1~3분^)...
  call npm install || goto :fail
)
call npm start
goto :eof
:fail
echo.
echo 설치에 실패했습니다. Node.js 20.18+ 가 설치되어 있는지 확인하세요: node -v
pause
