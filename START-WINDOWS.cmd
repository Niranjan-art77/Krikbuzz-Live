@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -m venv .venv
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
echo.
echo Krikbuzz Live is starting. Your browser will open at http://localhost:8080.
echo Leave this window open while using the match centre.
start "" /min powershell -NoProfile -Command "Start-Sleep -Seconds 3; Start-Process 'http://localhost:8080'"
".venv\Scripts\python.exe" server.py
if errorlevel 1 goto fail
goto done
:fail
echo Setup or server startup failed. Copy the error shown above.
:done
pause
