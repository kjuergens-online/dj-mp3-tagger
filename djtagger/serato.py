"""Serato DJ anbinden: Pfade nach dem Umbenennen nachziehen und Crates anlegen.

Serato merkt sich jeden Song über seinen Dateipfad:
  * bis Serato DJ 3.x:  _Serato_/database V2  und  _Serato_/Subcrates/*.crate
  * ab Serato DJ 4.0 / 5: zusätzlich SQLite-Datenbanken: master.sqlite
                        (macOS: ~/Library/Application Support/Serato/Library,
                         Windows: %LOCALAPPDATA%\\Serato\\Library) und je Laufwerk
                        _Serato_/Library/location.sqlite
Wird eine Datei umbenannt, ändert dieses Modul den Pfad in ALLEN diesen Dateien.
Vorher wird jede Datei gesichert (Ordner „_DJ-MP3-Tagger-Sicherung“).

Die Formate sind von Serato nicht offiziell beschrieben. Deshalb arbeitet der SQLite-Teil
ohne feste Tabellennamen: Er sucht in allen Textspalten nach dem alten Pfad (bzw. Ordner +
Dateiname) und ersetzt nur genau diesen Dateinamen. Serato muss dabei geschlossen sein.
"""
from __future__ import annotations

import glob
import os
import shutil
import sqlite3
import struct
import subprocess
import sys
import unicodedata
import urllib.parse
from datetime import datetime

BACKUP_DIR = "_DJ-MP3-Tagger-Sicherung"


# ---------------------------------------------------------------------------
# Orte finden
# ---------------------------------------------------------------------------
def _volume_root(path: str) -> str:
    path = os.path.abspath(path)
    if sys.platform.startswith("win"):
        drive, _ = os.path.splitdrive(path)
        return drive + "\\"
    if sys.platform == "darwin" and path.startswith("/Volumes/"):
        parts = path.split("/")
        return "/".join(parts[:3]) + "/"
    return "/"


def _home_drive_root():
    return _volume_root(os.path.expanduser("~"))


def legacy_dir_for(path: str, override: str = "") -> str:
    """_Serato_-Ordner, der für eine Musikdatei zuständig ist."""
    if override:
        return override
    root = _volume_root(path)
    if os.path.normcase(root) == os.path.normcase(_home_drive_root()):
        return os.path.join(os.path.expanduser("~"), "Music", "_Serato_")
    return os.path.join(root, "_Serato_")


def sqlite_files(legacy_dirs=()) -> list[str]:
    """Serato-4/5-Datenbanken: zentral (master.sqlite …) und je Laufwerk (_Serato_/Library/location.sqlite)."""
    found = []
    for d in legacy_dirs:
        found += glob.glob(os.path.join(d, "Library", "*.sqlite"))
    if sys.platform.startswith("win"):
        base = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local")), "Serato", "Library")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support/Serato/Library")
    else:
        base = os.path.expanduser("~/.serato/Library")
    found += glob.glob(os.path.join(base, "*.sqlite"))
    out, seen = [], set()
    for p in found:
        key = os.path.normcase(os.path.abspath(p))
        if os.path.isfile(p) and key not in seen:
            seen.add(key); out.append(p)
    return out


def serato_running() -> bool:
    try:
        if sys.platform.startswith("win"):
            out = subprocess.run(["tasklist"], capture_output=True, text=True, timeout=8,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        else:
            out = subprocess.run(["ps", "-axo", "comm"], capture_output=True, text=True, timeout=8).stdout
        return "serato dj" in out.lower()
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Pfad-Vergleich (unabhängig von / oder \\, Groß/klein, Unicode-Form, file://)
# ---------------------------------------------------------------------------
def _canon(s: str) -> str:
    if s.lower().startswith("file:"):
        s = urllib.parse.unquote(urllib.parse.urlparse(s).path)
    s = unicodedata.normalize("NFC", s).replace("\\", "/")
    return s.rstrip("/").casefold()


def _parts(path: str) -> list[str]:
    return [p for p in _canon(os.path.abspath(path)).split("/") if p and not p.endswith(":")]


class RenameMap:
    """Alte -> neue Pfade; erkennt den alten Pfad in jeder Schreibweise (absolut, relativ zum Laufwerk …)."""

    def __init__(self, renames: list[tuple[str, str]]):
        self.items = []
        for old, new in renames:
            op = _parts(old)
            self.items.append({"old": old, "new": new, "parts": op,
                               "old_name": os.path.basename(old), "new_name": os.path.basename(new),
                               "dir_parts": op[:-1]})
        self.by_name = {}
        for it in self.items:
            self.by_name.setdefault(it["parts"][-1], []).append(it)

    def match_path(self, value: str):
        """Ist value (ein gespeicherter Pfad) einer der alten Pfade? Mindestens Ordner + Dateiname müssen passen."""
        if not isinstance(value, str) or len(value) < 5:
            return None
        vp = [p for p in _canon(value).split("/") if p and not p.endswith(":")]
        if len(vp) < 2:
            return None
        for it in self.by_name.get(vp[-1], []):
            if it["parts"][-len(vp):] == vp:
                return it
        return None

    def match_dir(self, value: str) -> list:
        if not isinstance(value, str) or not value:
            return []
        vp = [p for p in _canon(value).split("/") if p and not p.endswith(":")]
        if not vp:
            return []
        return [it for it in self.items if it["dir_parts"][-len(vp):] == vp]

    @staticmethod
    def replace_name(value: str, it) -> str:
        """Nur den Dateinamen am Ende austauschen – Schreibweise des Rests bleibt wie in Serato."""
        old_name, new_name = it["old_name"], it["new_name"]
        if value.lower().startswith("file:"):
            enc_old = urllib.parse.quote(unicodedata.normalize("NFC", old_name))
            for cand in (urllib.parse.quote(old_name), enc_old, old_name):
                if value.casefold().endswith(cand.casefold()):
                    return value[: len(value) - len(cand)] + urllib.parse.quote(new_name)
        for cand in {old_name, unicodedata.normalize("NFC", old_name), unicodedata.normalize("NFD", old_name)}:
            if value.casefold().endswith(cand.casefold()):
                return value[: len(value) - len(cand)] + new_name
        return value


# ---------------------------------------------------------------------------
# Sicherung
# ---------------------------------------------------------------------------
class Backup:
    def __init__(self):
        self.stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.done = set()

    def save(self, path: str):
        if path in self.done or not os.path.exists(path):
            return
        parent = os.path.dirname(path)
        if os.path.basename(parent) in ("Subcrates", "Crates"):   # nicht in den Crate-Ordner legen
            folder = os.path.join(os.path.dirname(parent), BACKUP_DIR, self.stamp, os.path.basename(parent))
        else:
            folder = os.path.join(parent, BACKUP_DIR, self.stamp)
        os.makedirs(folder, exist_ok=True)
        shutil.copy2(path, os.path.join(folder, os.path.basename(path)))
        for extra in ("-wal", "-shm"):
            if os.path.exists(path + extra):
                shutil.copy2(path + extra, os.path.join(folder, os.path.basename(path) + extra))
        self.done.add(path)


# ---------------------------------------------------------------------------
# Altes Serato-Format (database V2, .crate): Tag(4) + Länge(4, big endian) + Daten
# ---------------------------------------------------------------------------
def parse_records(data: bytes):
    out, i = [], 0
    while i + 8 <= len(data):
        tag = data[i:i + 4].decode("latin-1")
        (length,) = struct.unpack(">I", data[i + 4:i + 8])
        payload = data[i + 8:i + 8 + length]
        i += 8 + length
        out.append([tag, parse_records(payload) if tag.startswith("o") else payload])
    return out


def build_records(records) -> bytes:
    out = bytearray()
    for tag, val in records:
        payload = build_records(val) if isinstance(val, list) else val
        out += tag.encode("latin-1") + struct.pack(">I", len(payload)) + payload
    return bytes(out)


def _u16(s: str) -> bytes:
    return s.encode("utf-16-be")


def _patch_legacy_file(path: str, rmap: RenameMap, backup: Backup) -> int:
    try:
        with open(path, "rb") as f:
            data = f.read()
        recs = parse_records(data)
    except Exception:
        return 0
    changed = 0

    def walk(records):
        nonlocal changed
        for rec in records:
            tag, val = rec
            if isinstance(val, list):
                walk(val)
            elif tag in ("pfil", "ptrk"):
                try:
                    s = val.decode("utf-16-be")
                except UnicodeDecodeError:
                    continue
                it = rmap.match_path(s)
                if it:
                    rec[1] = _u16(rmap.replace_name(s, it))
                    changed += 1

    walk(recs)
    # Dateinamen-Felder (tfil) im selben Track-Eintrag nachziehen
    for rec in recs:
        if rec[0] == "otrk" and isinstance(rec[1], list):
            p = next((v for t, v in rec[1] if t in ("pfil", "ptrk") and isinstance(v, bytes)), None)
            if p is None:
                continue
            try:
                pstr = p.decode("utf-16-be")
            except UnicodeDecodeError:
                continue
            for sub in rec[1]:
                if sub[0] == "tfil" and isinstance(sub[1], bytes):
                    try:
                        name = sub[1].decode("utf-16-be")
                    except UnicodeDecodeError:
                        continue
                    for it in rmap.items:
                        if name.casefold() == it["old_name"].casefold() and \
                                pstr.casefold().endswith(it["new_name"].casefold()):
                            sub[1] = _u16(it["new_name"]); changed += 1
    if changed:
        backup.save(path)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(build_records(recs))
        os.replace(tmp, path)
    return changed


# ---------------------------------------------------------------------------
# Serato 4 (SQLite) – ohne feste Tabellennamen
# ---------------------------------------------------------------------------
def _text_tables(con):
    for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        cols = con.execute(f'PRAGMA table_info("{name}")').fetchall()
        textcols = [c[1] for c in cols if (c[2] or "").upper() in ("", "TEXT", "VARCHAR", "STRING", "CHAR")
                    or "CHAR" in (c[2] or "").upper() or "TEXT" in (c[2] or "").upper()]
        if textcols:
            yield name, textcols


def _scan_sqlite(path: str, rmap: RenameMap, write: bool, backup: Backup | None) -> int:
    uri = "file:" + urllib.parse.quote(path.replace("\\", "/")) + ("" if write else "?mode=ro")
    con = sqlite3.connect(uri, uri=True, timeout=3)
    changed = 0
    try:
        updates = []
        for table, cols in _text_tables(con):
            q_cols = ", ".join(f'"{c}"' for c in cols)
            try:
                rows = con.execute(f'SELECT rowid, {q_cols} FROM "{table}"').fetchall()
            except sqlite3.OperationalError:
                continue   # Tabelle ohne rowid
            for row in rows:
                rowid, vals = row[0], row[1:]
                new_vals = {}
                hit_items = []
                for c, v in zip(cols, vals):
                    it = rmap.match_path(v) if isinstance(v, str) else None
                    if it:
                        new_vals[c] = rmap.replace_name(v, it); hit_items.append(it)
                # Ordner und Dateiname in getrennten Spalten
                if not hit_items:
                    dir_items = [it for c, v in zip(cols, vals) for it in rmap.match_dir(v)]
                    if dir_items:
                        for c, v in zip(cols, vals):
                            for it in dir_items:
                                if isinstance(v, str) and _canon(v) == _canon(it["old_name"]):
                                    new_vals[c] = it["new_name"]; hit_items.append(it)
                else:   # zusätzlich reine Dateinamen-Spalte im selben Datensatz
                    for c, v in zip(cols, vals):
                        for it in hit_items:
                            if c not in new_vals and isinstance(v, str) and _canon(v) == _canon(it["old_name"]):
                                new_vals[c] = it["new_name"]
                if new_vals:
                    updates.append((table, rowid, new_vals))
        changed = len(updates)
        if write and updates:
            if backup:
                backup.save(path)
            with con:
                for table, rowid, new_vals in updates:
                    sets = ", ".join(f'"{c}" = ?' for c in new_vals)
                    con.execute(f'UPDATE "{table}" SET {sets} WHERE rowid = ?', [*new_vals.values(), rowid])
    finally:
        con.close()
    return changed


# ---------------------------------------------------------------------------
# Öffentliche Funktionen
# ---------------------------------------------------------------------------
def update_paths(renames: list[tuple[str, str]], legacy_override: str = "") -> dict:
    """Pfade in allen Serato-Dateien nachziehen. Serato muss geschlossen sein.
    Rückgabe: {"files": {datei: anzahl}, "errors": [...], "backup": stempel}"""
    rmap = RenameMap(renames)
    backup = Backup()
    report = {"files": {}, "errors": [], "backup": backup.stamp}
    legacy_dirs = sorted({legacy_dir_for(new, legacy_override) for _old, new in renames})
    targets = []
    for d in legacy_dirs:
        targets.append(os.path.join(d, "database V2"))
        targets += sorted(glob.glob(os.path.join(d, "Subcrates", "*.crate")))
        targets += sorted(glob.glob(os.path.join(d, "Crates", "*.crate")))
    for t in targets:
        if os.path.isfile(t):
            try:
                n = _patch_legacy_file(t, rmap, backup)
                if n:
                    report["files"][t] = n
            except Exception as exc:
                report["errors"].append(f"{t}: {exc}")
    for db in sqlite_files(legacy_dirs):
        try:
            n = _scan_sqlite(db, rmap, True, backup)
            if n:
                report["files"][db] = n
        except Exception as exc:
            report["errors"].append(f"{db}: {exc}")
    return report


def diagnose(sample_paths: list[str], legacy_override: str = "") -> str:
    """Prüft, ob Serato gefunden wird und ob deine Songs darin wiedererkannt werden (ändert nichts)."""
    lines = []
    sample = sample_paths[:3000]
    rmap = RenameMap([(p, p) for p in sample])
    lines.append("Serato läuft gerade: " + ("JA – bitte vor dem Umbenennen schließen" if serato_running() else "nein"))
    dirs = sorted({legacy_dir_for(p, legacy_override) for p in sample}) or [legacy_dir_for(os.path.expanduser("~"))]
    for d in dirs:
        db = os.path.join(d, "database V2")
        crates = glob.glob(os.path.join(d, "Subcrates", "*.crate"))
        if not os.path.isdir(d):
            lines.append(f"✗ Kein Serato-Ordner gefunden: {d}")
            continue
        lines.append(f"✓ Serato-Ordner: {d}  ({len(crates)} Crates)")
        if os.path.isfile(db):
            found = set()
            try:
                with open(db, "rb") as f:
                    for tag, val in parse_records(f.read()):
                        if tag == "otrk":
                            for t2, v2 in val:
                                if t2 == "pfil":
                                    it = rmap.match_path(v2.decode("utf-16-be", "replace"))
                                    if it:
                                        found.add(it["old"])
                lines.append(f"   database V2: {len(found)} von {len(sample)} geladenen Songs wiedererkannt")
            except Exception as exc:
                lines.append(f"   database V2 nicht lesbar: {exc}")
    dbs = sqlite_files(dirs)
    if not dbs:
        lines.append("Serato-4/5-Datenbank (master.sqlite / location.sqlite): nicht gefunden")
    for db in dbs:
        try:
            n = _scan_sqlite(db, rmap, False, None)
            lines.append(f"✓ {db}: {n} Einträge passen zu deinen geladenen Songs")
        except Exception as exc:
            lines.append(f"✗ {os.path.basename(db)} nicht lesbar: {exc}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Crate schreiben (z. B. für die Wunschliste eines Brautpaars)
# ---------------------------------------------------------------------------
def _crate_path_style(serato_dir: str) -> str:
    """Schreibweise bestehender Crates übernehmen (/ oder \\)."""
    for c in glob.glob(os.path.join(serato_dir, "Subcrates", "*.crate"))[:20]:
        try:
            with open(c, "rb") as f:
                for tag, val in parse_records(f.read()):
                    if tag == "otrk":
                        for t2, v2 in val:
                            if t2 == "ptrk":
                                return "\\" if "\\" in v2.decode("utf-16-be", "replace") else "/"
        except Exception:
            continue
    return "/"


def _crate_rel(path: str, sep: str) -> str:
    root = _volume_root(path)
    rel = os.path.abspath(path)[len(root):]
    return rel.replace("\\", "/").replace("/", sep)


def safe_crate_name(name: str) -> str:
    for ch in '<>:"/\\|?*%':
        name = name.replace(ch, " ")
    return " ".join(name.split()).strip(". ") or "Wunschliste"


def write_crate(name: str, paths: list[str], parent: str = "Wunschlisten", legacy_override: str = "") -> list[str]:
    """Legt einen Serato-Crate an (bei Songs auf mehreren Laufwerken je Laufwerk einen). -> geschriebene Dateien"""
    by_dir = {}
    for p in paths:
        by_dir.setdefault(legacy_dir_for(p, legacy_override), []).append(p)
    written = []
    crate_name = (safe_crate_name(parent) + "%%" if parent else "") + safe_crate_name(name)
    for d, ps in by_dir.items():
        sub = os.path.join(d, "Subcrates")
        os.makedirs(sub, exist_ok=True)
        sep = _crate_path_style(d)
        recs = [["vrsn", _u16("1.0/Serato ScratchLive Crate")],
                ["osrt", [["tvcn", _u16("song")], ["brev", b"\x00"]]]]
        for col in ("song", "artist", "album", "bpm", "key", "comment", "length"):
            recs.append(["ovct", [["tvcn", _u16(col)], ["tvcw", _u16("0")]]])
        for p in ps:
            recs.append(["otrk", [["ptrk", _u16(_crate_rel(p, sep))]]])
        if parent:
            parent_file = os.path.join(sub, safe_crate_name(parent) + ".crate")
            if not os.path.exists(parent_file):
                with open(parent_file, "wb") as f:
                    f.write(build_records(recs[:2 + 7]))
        target = os.path.join(sub, crate_name + ".crate")
        if os.path.exists(target):
            Backup().save(target)
        with open(target, "wb") as f:
            f.write(build_records(recs))
        written.append(target)
    return written


def write_m3u(path: str, tracks) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        for t in tracks:
            f.write(f"#EXTINF:{int(t.length)},{t.get('artist')} - {t.get('title')}\n{t.path}\n")
