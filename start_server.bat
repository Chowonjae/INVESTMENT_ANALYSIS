@echo off
:: Investment Analysis Agent 서버 시작 스크립트
:: 기존 프로세스를 종료하고 새로 시작합니다.

set PORT=8003

echo [*] Killing existing processes on port %PORT%...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :%PORT% ^| findstr LISTENING') do (
    taskkill /F /PID %%a >nul 2>&1
    echo     Killed PID %%a
)
timeout /t 2 /nobreak >nul

echo [*] Starting Investment Analysis Agent on port %PORT%...
echo     Log file: logs\app.log
echo     URL: http://localhost:%PORT%
echo.

.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port %PORT% --reload
