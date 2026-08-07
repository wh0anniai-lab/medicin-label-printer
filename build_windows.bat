@echo off
chcp 65001 > nul
setlocal enabledelayedexpansion

rem ============================================================
rem  통조제 라벨 출력 - Windows 빌드 스크립트
rem   1) 가상환경 생성
rem   2) 의존성 설치
rem   3) 테스트 실행
rem   4) PyInstaller 빌드
rem   5) dist 폴더에 실행 파일 + data/config 배치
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
    echo [오류] Python 을 찾을 수 없습니다.
    echo         https://www.python.org/downloads/ 에서 Python 3.12 를 설치하고
    echo         설치 화면에서 "Add python.exe to PATH" 를 반드시 체크하세요.
    goto :fail
)
echo 사용할 Python: %PY%
%PY% --version

echo.
echo [1/5] 가상환경(.venv) 준비 중...
if not exist ".venv\Scripts\python.exe" (
    %PY% -m venv .venv
    if errorlevel 1 (
        echo [오류] 가상환경을 만들지 못했습니다.
        goto :fail
    )
)
set VPY=.venv\Scripts\python.exe

echo.
echo [2/5] 의존성 설치 중...
"%VPY%" -m pip install --upgrade pip
"%VPY%" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [오류] 패키지 설치에 실패했습니다. 인터넷 연결을 확인하세요.
    goto :fail
)

echo.
echo [3/5] 테스트 실행 중...
"%VPY%" -m pytest
if errorlevel 1 (
    echo [오류] 테스트가 실패했습니다. 빌드를 중단합니다.
    goto :fail
)

echo.
echo [4/5] PyInstaller 빌드 중... (몇 분 걸릴 수 있습니다)
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"
"%VPY%" -m PyInstaller --noconfirm --clean label_printer.spec
if errorlevel 1 (
    echo [오류] 빌드에 실패했습니다.
    goto :fail
)

echo.
echo [5/5] data / config 폴더 배치 중...
set OUT=dist\통조제라벨출력
if not exist "%OUT%" (
    echo [오류] 출력 폴더를 찾을 수 없습니다: %OUT%
    goto :fail
)
xcopy /e /i /y "config" "%OUT%\config" > nul
xcopy /e /i /y "data"   "%OUT%\data"   > nul
if not exist "%OUT%\logs" mkdir "%OUT%\logs"
if exist "README.md" copy /y "README.md" "%OUT%\README.md" > nul

echo.
echo ============================================================
echo  빌드 완료
echo  실행 파일: %OUT%\통조제라벨출력.exe
echo.
echo  배포할 때는 "%OUT%" 폴더 전체를 복사하세요.
echo  data\usage, data\drugs 폴더의 엑셀 파일과
echo  config\settings.json 은 나중에 직접 교체할 수 있습니다.
echo ============================================================
echo.
pause
exit /b 0

:fail
echo.
echo 빌드를 완료하지 못했습니다. 위 메시지를 확인해 주세요.
echo.
pause
exit /b 1
