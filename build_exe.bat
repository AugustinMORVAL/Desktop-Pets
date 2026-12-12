@echo off
rem Builds dist\DesktopPets\DesktopPets.exe: a folder you can run on any Windows PC, no Python needed (keep the folder together).
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (py -3 -m venv .venv || python -m venv .venv)
.venv\Scripts\python -m pip install -r requirements.txt pyinstaller
rem cut every pet's frames now, so the .exe never has to on first launch
.venv\Scripts\python extract_frames.py || (pause & exit /b 1)
.venv\Scripts\pyinstaller --noconfirm --onedir --windowed --name DesktopPets --add-data "pets;pets" --add-data "chevron.svg;." pets.py
echo.
echo Done: dist\DesktopPets\DesktopPets.exe (keep the whole DesktopPets folder together)
pause
