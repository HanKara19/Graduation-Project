@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" (
  echo The app is not installed yet. Run install_windows.bat first.
  pause
  exit /b 1
)
call ".venv\Scripts\activate.bat"
if errorlevel 1 exit /b 1
set "EXP=experiment"
set /p EXP=Experiment folder [experiment]: 
echo Put the recordings in "%EXP%\videos". The annotation tool opens at http://127.0.0.1:5001
python -m formcheck lab --dir "%EXP%"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
exit /b %RC%
