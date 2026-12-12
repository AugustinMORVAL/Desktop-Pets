@echo off
rem Desktop Pets - first run sets up a private Python environment, then starts the pets with no console.
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (
  echo Setting up Desktop Pets ^(one time^)...
  py -3 -m venv .venv || python -m venv .venv || (echo Python 3.10 or newer is required: https://www.python.org/downloads/ & pause & exit /b 1)
  .venv\Scripts\python -m pip install --upgrade pip >nul
  .venv\Scripts\python -m pip install -r requirements.txt || (pause & exit /b 1)
)
start "" .venv\Scripts\pythonw.exe pets.py
