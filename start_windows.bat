@echo off
REM Startet das Programm direkt (ohne exe zu bauen). Braucht Python 3.10+.
cd /d "%~dp0"
if not exist .venv (python -m venv .venv && .venv\Scripts\pip install -r requirements.txt)
.venv\Scripts\python run.py
