@echo off
chcp 65001 > nul
setlocal

rem ============================================================
rem  통조제 라벨 출력 - Windows 실행 스크립트 (테스트용)
rem   exe 를 만들지 않고 소스에서 바로 실행합니다.
rem   처음 실행할 때만 가상환경 생성 + 패키지 설치를 하고,
rem   그 다음부터는 바로 프로그램이 뜹니다.
rem ============================================================

cd /d "%~dp0"

rem --- 사용할 Python 찾기 (3.12 우선, 없으면 설치된 Python 3) ---
set "PY="
py -3.12 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY=py -3.12"
if not defined PY (
    py -3 -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
    python -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PY=python"
)
if not defined PY (
    echo.
    echo [오류] Python 을 찾을 수 없습니다.
    echo        https://www.python.org/downloads/ 에서 Python 3.12 를 설치하고
    echo        설치 화면에서 "Add python.exe to PATH" 를 반드시 체크하세요.
    goto :fail
)

set VPY=.venv\Scripts\python.exe

if not exist "%VPY%" (
    echo.
    echo [준비] 처음 실행이라 가상환경을 만듭니다. 몇 분 걸릴 수 있습니다...
    %PY% -m venv .venv
    if errorlevel 1 (
        echo [오류] 가상환경을 만들지 못했습니다.
        goto :fail
    )
    "%VPY%" -m pip install --upgrade pip
    "%VPY%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [오류] 패키지 설치에 실패했습니다. 인터넷 연결을 확인하세요.
        goto :fail
    )
    echo [준비] 완료.
)

echo.
echo 프로그램을 실행합니다...
"%VPY%" main.py
if errorlevel 1 (
    echo.
    echo [오류] 프로그램이 비정상 종료되었습니다. logs\app.log 를 확인해 주세요.
    goto :fail
)
exit /b 0

:fail
echo.
pause
exit /b 1
