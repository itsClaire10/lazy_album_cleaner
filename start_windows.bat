@echo off
rem Lazy Album Cleaner - double-click to start on Windows.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py") else (set "PY=python")
echo Checking required packages. The first time may take a few minutes...
%PY% -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Package installation failed.
  echo Please make sure Python 3.10 or newer is installed and added to PATH.
  pause
  exit /b 1
)
echo.
echo Starting the app. A browser window will open.
echo To stop the app, close this window.
%PY% -m streamlit run app.py
pause
