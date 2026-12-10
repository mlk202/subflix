@echo off
setlocal
title SUBFLIX
cd /d "%~dp0.."

if not exist ".venv\Scripts\python.exe" (
  echo [SUBFLIX] The virtual environment was not found in %CD%\.venv
  echo [SUBFLIX] Follow the setup steps in README.md first.
  pause
  exit /b 1
)

rem If SUBFLIX is already running, just open the console.
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:8000/health | Out-Null; exit 0 } catch { exit 1 }"
if %errorlevel%==0 (
  start "" "http://localhost:8000/app/"
  exit /b 0
)

rem Load local settings such as NTFY_TOPIC from .env
if exist ".env" (
  for /f "usebackq eol=# tokens=1,* delims==" %%a in (".env") do set "%%a=%%b"
)

echo [SUBFLIX] Getting the latest version...
git pull --ff-only || echo [SUBFLIX] Could not update, starting the current version.

echo [SUBFLIX] Starting. The console opens in your browser.
echo [SUBFLIX] Keep this window open while you use SUBFLIX. Close it to stop.
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for ($i = 0; $i -lt 30; $i++) { try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 http://127.0.0.1:8000/health | Out-Null; Start-Process 'http://localhost:8000/app/'; break } catch { Start-Sleep 1 } }"
".venv\Scripts\python.exe" -m uvicorn app.main:app

echo.
echo [SUBFLIX] Stopped.
pause
