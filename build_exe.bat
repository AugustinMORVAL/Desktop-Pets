@echo off
rem Builds dist\DesktopPets\DesktopPets.exe: a folder you can run on any Windows PC, no Python needed (keep the folder together).
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (py -3 -m venv .venv || python -m venv .venv)
.venv\Scripts\python -m pip install -r requirements.txt pyinstaller
rem cut every pet's frames now, so the .exe never has to on first launch
.venv\Scripts\python src\extract_frames.py || (pause & exit /b 1)
.venv\Scripts\pyinstaller --noconfirm --onedir --windowed --name DesktopPets --icon assets\icon.ico --add-data "assets;assets" --add-data ".agents\skills\desktop-companion-sprite-sheet;.agents\skills\desktop-companion-sprite-sheet" src\pets.py
echo.
echo Done: dist\DesktopPets\DesktopPets.exe (keep the whole DesktopPets folder together)
rem with Inno Setup installed (jrsoftware.org), also pack that folder into dist\DesktopPets-Setup.exe
set "ISCC="
where iscc >nul 2>nul && set "ISCC=iscc"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC goto :end
for /f "usebackq delims=" %%v in (`.venv\Scripts\python -c "import runpy; print(runpy.run_path('src/version.py')['__version__'])"`) do set "VERSION=%%v"
"%ISCC%" /Q "/DAppVersion=%VERSION%" installer\DesktopPets.iss || (pause & exit /b 1)
echo Installer: dist\DesktopPets-Setup.exe
:end
pause
