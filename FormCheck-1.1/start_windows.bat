@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" (
  echo The app is not installed yet. Run install_windows.bat first.
  pause
  exit /b 1
)
call ".venv\Scripts\activate.bat"
if errorlevel 1 exit /b 1
echo Starting FormCheck at http://127.0.0.1:5000  - close this window to stop it.
python -m formcheck app
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
exit /b %RC%
