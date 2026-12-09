@echo off
rem Water Buddy launcher: sets up a local Python environment on the first run,
rem then starts the app with no console window. Extra options are passed on,
rem e.g.  "Start Water Buddy.cmd" --test
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    echo First run: setting up Water Buddy. This can take a few minutes...
    py -3 -m venv .venv || python -m venv .venv
    if errorlevel 1 (
        echo Could not create the Python environment. Install Python 3.11+ from python.org and try again.
        pause
        exit /b 1
    )
    ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo Package installation failed. Check your internet connection and try again.
        pause
        exit /b 1
    )
)

start "" ".venv\Scripts\pythonw.exe" water_buddy.py %*
