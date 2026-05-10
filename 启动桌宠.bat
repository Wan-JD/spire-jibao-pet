@echo off
setlocal
cd /d "%~dp0"

echo ================================================
echo   STS2 Jibao Desktop Pet Advisor
echo ================================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python was not found. Please install Python 3.8+ first.
    pause
    exit /b 1
)

echo [1/3] Installing/checking Python dependencies...
python -m pip install -r requirements.txt -q --disable-pip-version-check
if errorlevel 1 (
    echo [ERROR] Dependency installation failed.
    pause
    exit /b 1
)

echo [2/3] Running environment check...
python main.py --check
if errorlevel 1 (
    echo [ERROR] Environment check failed. See messages above.
    pause
    exit /b 1
)

if /I "%~1"=="--check" (
    echo.
    echo Check passed. GUI launch skipped because --check was provided.
    exit /b 0
)

echo [3/3] Launching desktop pet...
python main.py
if errorlevel 1 (
    echo [ERROR] Desktop pet exited with an error.
    pause
    exit /b 1
)

echo.
echo Desktop pet exited.
pause