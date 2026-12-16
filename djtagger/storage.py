"""Einstellungen, Vorlagen und Papierkorb – alles portabel neben dem Programm."""
from __future__ import annotations

import csv
import json
import os
import shutil
import sys
from datetime import datetime

APP_NAME = "DJ MP3 Tagger"


def app_dir() -> str:
    if getattr(sys, "frozen", False):
        exe = os.path.dirname(os.path.abspath(sys.executable))
        # macOS: .../DJ MP3 Tagger.app/Contents/MacOS -> Ordner neben der .app
        if sys.platform == "darwin" and exe.endswith(os.path.join("Contents", "MacOS")):
            exe = os.path.abspath(os.path.join(exe, "..", "..", ".."))
        return exe
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def data_dir() -> str:
    """Portabel: Ordner 'DJ-MP3-Tagger-Daten' neben dem Programm.
    Falls dort nicht beschreibbar (z. B. Programme-Ordner), im Benutzerprofil."""
    d = os.path.join(app_dir(), "DJ-MP3-Tagger-Daten")
    try:
        os.makedirs(d, exist_ok=True)
        test = os.path.join(d, ".schreibtest")
        with open(test, "w") as f:
            f.write("ok")
        os.remove(test)
        return d
    except OSError:
        d = os.path.join(os.path.expanduser("~"), ".dj-mp3-tagger")
        os.makedirs(d, exist_ok=True)
        return d


DEFAULT_SETTINGS = {
    "last_folder": "",
    "trash_dir": "",               # leer = "_Papierkorb" im geladenen Musikordner
    "id3_version": 3,              # 3 = ID3v2.3 (beste Kompatibilität mit DJ-Software)
    "itunes_country": "DE",
    "use_musicbrainz": True,
    "lookup_only_empty": True,
    "duration_tol": 5,
    "ignore_mix": False,
    "autoplay": False,
    "preview_start": 30,           # Vorhören startet bei x % des Songs (0 = Anfang)
    "genre_map": "",               # Zeilen "Dance=House"
    # Eigene Ansichten: welche Tags (Spalten + Editor-Felder) eingeblendet werden, in dieser Reihenfolge
    "views": {
        "Kevin": ["file", "artist", "title", "album", "comment", "label", "genre", "year", "bpm", "key",
                  "rating", "bitrate", "duration"],
        "Alle Tags": ["file", "artist", "title", "subtitle", "album", "genre", "year", "bpm", "key",
                      "comment", "grouping", "rating", "mood", "energy", "remixer", "label", "albumartist",
                      "track", "disc", "composer", "isrc", "copyright", "lyrics", "bitrate", "duration", "path"],
    },
    "active_view": "Kevin",
    "cover_on_save": False,        # beim Speichern immer dasselbe Cover einbetten
    "cover_path": "",
    "rename_on_save": True,        # Datei beim Speichern umbenennen
    "rename_pattern": "{artist} - {title}",
    "update_repo": "",             # GitHub "besitzer/repo" für Updates (leer = Wert aus version.py)
    "update_auto": True,           # beim Start nach Updates suchen
    "update_skip": "",             # diese Version nicht mehr anbieten
    "serato_sync": True,           # beim Umbenennen Serato-Datenbank + Crates mit anpassen
    "serato_dir": "",              # leer = automatisch (Musik/_Serato_ bzw. _Serato_ auf dem Laufwerk)
    "suggest_threshold": 50,
    "suggest_online": True,
    "volume": 80,
}


class Store:
    def __init__(self):
        self.dir = data_dir()
        self.settings_path = os.path.join(self.dir, "einstellungen.json")
        self.templates_path = os.path.join(self.dir, "vorlagen.json")
        self.settings = dict(DEFAULT_SETTINGS)
        self.settings.update(self._load(self.settings_path, {}))
        self.templates: list[dict] = self._load(self.templates_path, None)
        if self.templates is None:
            self.templates = [
                {"name": "Beispiel: Sektempfang", "fields": {"grouping": "Sektempfang", "mood": "Chill"}},
                {"name": "Beispiel: Party-Kracher", "fields": {"grouping": "Party", "rating": "5",
                                                              "comment": "{comment} Party"}},
            ]
            self.save_templates()

    @staticmethod
    def _load(path, default):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default

    def save_settings(self):
        with open(self.settings_path, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, indent=2, ensure_ascii=False)

    def save_templates(self):
        with open(self.templates_path, "w", encoding="utf-8") as f:
            json.dump(self.templates, f, indent=2, ensure_ascii=False)

    def genre_map(self) -> dict:
        m = {}
        for line in (self.settings.get("genre_map") or "").splitlines():
            if "=" in line:
                a, b = line.split("=", 1)
                if a.strip() and b.strip():
                    m[a.strip().lower()] = b.strip()
        return m

    def trash_dir(self, music_folder: str) -> str:
        d = self.settings.get("trash_dir") or ""
        if not d:
            base = music_folder or os.path.expanduser("~")
            d = os.path.join(base, "_Papierkorb")
        return d


LOG_NAME = "_papierkorb_protokoll.csv"


def move_to_trash(path: str, trash_dir: str, base_dir: str, reason: str) -> str:
    """Verschiebt eine Datei in den Papierkorb-Ordner (Unterordner bleiben erhalten)."""
    os.makedirs(trash_dir, exist_ok=True)
    try:
        rel = os.path.relpath(path, base_dir) if base_dir else os.path.basename(path)
        if rel.startswith(".."):
            rel = os.path.basename(path)
    except ValueError:  # anderes Laufwerk (Windows)
        rel = os.path.basename(path)
    dest = os.path.join(trash_dir, rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    stem, ext = os.path.splitext(dest)
    n = 1
    while os.path.exists(dest):
        dest = f"{stem} ({n}){ext}"
        n += 1
    shutil.move(path, dest)
    log = os.path.join(trash_dir, LOG_NAME)
    new = not os.path.exists(log)
    with open(log, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        if new:
            w.writerow(["Zeitpunkt", "Grund", "Originalpfad", "Papierkorbpfad"])
        w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), reason, path, dest])
    return dest


def restore_from_trash(trash_dir: str) -> tuple[int, int]:
    """Stellt alle noch im Papierkorb liegenden Dateien wieder her. -> (ok, fehler)"""
    log = os.path.join(trash_dir, LOG_NAME)
    if not os.path.exists(log):
        return 0, 0
    with open(log, encoding="utf-8-sig") as f:
        rows = list(csv.reader(f, delimiter=";"))
    header, rows = rows[0], rows[1:]
    ok = err = 0
    remaining = []
    for row in rows:
        if len(row) < 4:
            continue
        orig, cur = row[2], row[3]
        if not os.path.exists(cur):
            continue
        try:
            target = orig
            stem, ext = os.path.splitext(orig)
            n = 1
            while os.path.exists(target):
                target = f"{stem} (wiederhergestellt {n}){ext}"
                n += 1
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.move(cur, target)
            ok += 1
        except OSError:
            err += 1
            remaining.append(row)
    with open(log, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(header)
        w.writerows(remaining)
    return ok, err
