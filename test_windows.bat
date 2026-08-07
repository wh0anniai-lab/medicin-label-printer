@echo off
chcp 65001 > nul
setlocal

rem ============================================================
rem  통조제 라벨 출력 - 테스트 실행 스크립트
rem   run_windows.bat 을 먼저 한 번 실행해 두어야 합니다.
rem ============================================================

cd /d "%~dp0"

set VPY=.venv\Scripts\python.exe
if not exist "%VPY%" (
    echo [오류] 가상환경이 없습니다. run_windows.bat 을 먼저 실행하세요.
    pause
    exit /b 1
)

"%VPY%" -m pytest -v
echo.
pause
