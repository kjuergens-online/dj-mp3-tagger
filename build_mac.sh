#!/bin/bash
# Baut die Mac-Version: dist/DJ MP3 Tagger.app (+ ZIP)
# Voraussetzung: Python 3.10+ (python.org oder Homebrew)
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --clean --windowed --name "DJ MP3 Tagger" \
  --osx-bundle-identifier de.djkevinchristens.mp3tagger run.py
cd dist && ditto -c -k --keepParent "DJ MP3 Tagger.app" "DJ-MP3-Tagger-Mac.zip"
echo "Fertig! dist/DJ MP3 Tagger.app (und dist/DJ-MP3-Tagger-Mac.zip)"
