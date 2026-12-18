@echo off
chcp 65001 >nul
cd /d "%~dp0"
title WakeUp
where py >nul 2>nul
if errorlevel 1 (
  echo Python 3 is not installed. Install Python from https://www.python.org/downloads/
  pause
  exit /b 1
)
echo Installing required packages (first run only)...
py -3 -m pip install --user -r requirements.txt
if errorlevel 1 (
  echo Package installation failed. Check your internet connection and Python installation.
  pause
  exit /b 1
)
echo Starting WakeUp...
py -3 -m streamlit run streamlit_app.py
pause
