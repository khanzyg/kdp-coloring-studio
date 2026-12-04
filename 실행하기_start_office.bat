@echo off
chcp 65001 >nul 2>&1
title 뭉치 PC 협업 사무실 - 원클릭 실행
echo.
echo   뭉치 PC 협업 사무실을 시작합니다...
echo   (scripts\start_office_bridge.bat 를 그대로 실행합니다)
echo.
call "%~dp0scripts\start_office_bridge.bat" %*
