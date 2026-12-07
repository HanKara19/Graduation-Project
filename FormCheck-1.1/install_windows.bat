@echo off
setlocal
cd /d "%~dp0"
title FormCheck - install
echo FormCheck - installation
echo.
where py >nul 2>nul
if errorlevel 1 (
  echo Python launcher "py" was not found.
  echo Install Python 3.11 or 3.12 from https://www.python.org/downloads/windows/
  echo and tick "Add python.exe to PATH" during installation.
  pause
  exit /b 1
)
set "PYV="
for %%v in (3.12 3.11 3.13 3.10) do (
  if not defined PYV (
    py -%%v -c "import sys" >nul 2>nul && set "PYV=%%v"
  )
)
if not defined PYV (
  echo Python 3.10 - 3.13 is required - 3.11 or 3.12 recommended. MediaPipe may not install on other versions.
  echo Installed versions:
  py -0
  pause
  exit /b 1
)
echo Using Python %PYV%
if not exist ".venv\Scripts\python.exe" (
  py -%PYV% -m venv .venv
  if errorlevel 1 goto :err
)
call ".venv\Scripts\activate.bat"
if errorlevel 1 exit /b 1
python -m pip install --upgrade pip
if errorlevel 1 goto :err
python -m pip install -r requirements.txt
if errorlevel 1 goto :err
echo.
echo Checking the system (the pose model is downloaded now, about 9 MB)...
python -m formcheck doctor --skip-camera
if errorlevel 1 goto :err
echo.
echo Installation finished. Start the app with start_windows.bat
echo Check the webcam with check_system.bat
pause
exit /b 0
:err
echo.
echo Installation failed - see the message above.
echo Common causes: no internet connection, or a Python version MediaPipe does not support.
pause
exit /b 1
