@echo off
cd /d "%~dp0"
echo === Ember Launcher: building EXE ===
python --version >nul 2>&1 || (echo Python not found. Install it from python.org and tick "Add Python to PATH". & pause & exit /b 1)
python -m pip install --upgrade pip pyinstaller minecraft-launcher-lib requests || (echo pip failed & pause & exit /b 1)
set ICON=
if exist ember.ico set ICON=--icon ember.ico
set MUSIC=
if exist ember_music.mp3 (set MUSIC=--add-data "ember_music.mp3;.") else (echo WARNING: ember_music.mp3 not found, music will not be included)
python -m PyInstaller --noconfirm --onefile --windowed --name "Ember Launcher" %ICON% %MUSIC% --collect-all minecraft_launcher_lib ember_launcher.py || (echo Build failed & pause & exit /b 1)
echo.
echo Done: dist\Ember Launcher.exe
pause