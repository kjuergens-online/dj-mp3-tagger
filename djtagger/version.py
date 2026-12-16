"""Programmversion und Update-Quelle.

Neue Version veröffentlichen:
  1. VERSION hier erhöhen (z. B. "1.4.0")
  2. committen und ein Tag setzen:  git tag v1.4.0  &&  git push --tags
  3. GitHub baut Windows- und Mac-Version und veröffentlicht sie als Release.
  4. Das Programm meldet beim nächsten Start: „Update verfügbar“.
"""

VERSION = "1.3.0"

# GitHub-Repository, aus dessen Releases Updates geladen werden ("besitzer/repo").
# Leer = Update-Funktion zeigt einen Hinweis statt zu suchen. Kann auch in den Einstellungen gesetzt werden.
UPDATE_REPO = "kjuergens-online/dj-mp3-tagger"
