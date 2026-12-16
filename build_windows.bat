@echo off
REM Baut die portable Windows-Version: dist\DJ-MP3-Tagger.exe
REM Voraussetzung: Python 3.10+ von python.org (Haken bei "Add to PATH" setzen)
cd /d "%~dp0"
python -m venv .venv || goto :error
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller || goto :error
pyinstaller --noconfirm --clean --onefile --windowed --name "DJ-MP3-Tagger" run.py || goto :error
echo.
echo Fertig! Die portable Datei liegt in: dist\DJ-MP3-Tagger.exe
pause
exit /b 0
:error
echo Es ist ein Fehler aufgetreten.
pause
exit /b 1
