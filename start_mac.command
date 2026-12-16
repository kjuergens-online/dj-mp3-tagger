#!/bin/bash
# Startet das Programm direkt (Doppelklick im Finder). Braucht Python 3.10+.
cd "$(dirname "$0")"
if [ ! -d .venv ]; then python3 -m venv .venv && .venv/bin/pip install -r requirements.txt; fi
.venv/bin/python run.py
