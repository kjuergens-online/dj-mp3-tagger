"""Programmversion und Update-Quelle.

Neue Version veröffentlichen:
  1. VERSION hier erhöhen (z. B. "1.4.0") und in CHANGELOG.md einen Abschnitt "## 1.4.0" anlegen
  2. hochladen (Push auf main)
  3. GitHub baut Windows- und Mac-Version und veröffentlicht sie automatisch als Release v1.4.0.
  4. Das Programm meldet beim nächsten Start: „Update verfügbar“.
"""

VERSION = "1.3.0"

# GitHub-Repository, aus dessen Releases Updates geladen werden ("besitzer/repo").
# Leer = Update-Funktion zeigt einen Hinweis statt zu suchen. Kann auch in den Einstellungen gesetzt werden.
UPDATE_REPO = "kjuergens-online/dj-mp3-tagger"
