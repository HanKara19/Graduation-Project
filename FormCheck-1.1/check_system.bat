@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" (
  echo The app is not installed yet. Run install_windows.bat first.
  pause
  exit /b 1
)
call ".venv\Scripts\activate.bat"
if errorlevel 1 exit /b 1
set "CAM=0"
set /p CAM=Camera number to test [0]: 
python -m formcheck doctor --camera "%CAM%"
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
