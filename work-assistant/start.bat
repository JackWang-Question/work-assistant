@echo off
chcp 65001 > nul
echo ========================================
echo   Work Assistant Startup Script
echo ========================================
echo.

REM Check virtual environment
if not exist ".venv\Scripts\activate.bat" (
    echo [WARN] Virtual environment not found, creating...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create venv
        pause
        exit /b 1
    )
)

REM Activate venv
call .venv\Scripts\activate.bat

REM Check dependencies
echo [CHECK] Checking dependencies...
pip show fastapi > nul 2>&1
if errorlevel 1 (
    echo [INSTALL] Installing dependencies...
    pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies
        pause
        exit /b 1
    )
)

REM Check .env
if not exist ".env" (
    echo [WARN] .env file not found, please configure environment variables
)

REM Create required directories
if not exist "logs" mkdir logs
if not exist "uploads" mkdir uploads
if not exist ".cache" mkdir .cache

echo.
echo [START] Starting backend service...
start "Work Assistant Backend" cmd /c "uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000"

echo [WAIT] Waiting for backend to initialize...
timeout /t 5 /nobreak > nul

echo [START] Starting frontend service...
start "Work Assistant Frontend" cmd /c "streamlit run frontend/app.py --server.headless true"

echo.
echo ========================================
echo   Services started:
echo   - Frontend:  http://localhost:8501
echo   - API Docs:  http://localhost:8000/docs
echo   - Health:    http://localhost:8000/health
echo ========================================
echo.
echo Press any key to close this window (services will keep running)
pause > nul