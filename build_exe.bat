@echo off
rem Builds dist\DesktopPets.exe: a single file you can run on any Windows PC, no Python needed.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (py -3 -m venv .venv || python -m venv .venv)
.venv\Scripts\python -m pip install -r requirements.txt pyinstaller
.venv\Scripts\pyinstaller --noconfirm --onefile --windowed --name DesktopPets --add-data "pets;pets" --add-data "chevron.svg;." pets.py
echo.
echo Done: dist\DesktopPets.exe
pause
