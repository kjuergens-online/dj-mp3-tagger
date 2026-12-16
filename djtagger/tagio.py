"""Lesen und Schreiben von MP3-Tags (ID3) mit mutagen."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from mutagen.mp3 import MP3, BitrateMode
from mutagen.id3 import (
    ID3, ID3NoHeaderError, Frames, TXXX, COMM, USLT, POPM, APIC, TCON, TDRC,
)

# ---------------------------------------------------------------------------
# Alle Felder, die das Programm kennt.
# (key, Anzeigename, ID3-Frame, Gruppe, Erklärung)
# ---------------------------------------------------------------------------
FIELDS = [
    ("title",       "Titel",              "TIT2", "Basis", "Songtitel"),
    ("artist",      "Interpret",          "TPE1", "Basis", "Künstler / Artist"),
    ("album",       "Album",              "TALB", "Basis", "Album bzw. Release"),
    ("albumartist", "Album-Interpret",    "TPE2", "Basis", "Album Artist (wichtig für Sortierung in Compilations)"),
    ("genre",       "Genre",              "TCON", "Basis", "Musikrichtung"),
    ("year",        "Jahr",               "TDRC", "Basis", "Erscheinungsjahr (oder Datum JJJJ-MM-TT)"),
    ("track",       "Track-Nr.",          "TRCK", "Basis", "z. B. 3 oder 3/12"),
    ("disc",        "CD-Nr.",             "TPOS", "Basis", "z. B. 1/2"),
    ("comment",     "Kommentar",          "COMM", "DJ", "Kommentar – wird in Rekordbox, Serato, Traktor, VirtualDJ angezeigt"),
    ("bpm",         "BPM",                "TBPM", "DJ", "Tempo in Beats pro Minute"),
    ("key",         "Tonart (Key)",       "TKEY", "DJ", "Initial Key, z. B. 8A, Am, 11B"),
    ("grouping",    "Gruppierung",        "TIT1", "DJ", "Content Group – gut für eigene Kategorien (z. B. Sektempfang, Eröffnungstanz)"),
    ("mood",        "Stimmung",           "TXXX:MOOD", "DJ", "Mood, z. B. Chill, Party, Romantisch"),
    ("energy",      "Energie",            "TXXX:EnergyLevel", "DJ", "Energie-Level 1–10 (wie Mixed In Key)"),
    ("rating",      "Bewertung (0–5)",    "POPM", "DJ", "Sterne-Bewertung 0–5"),
    ("subtitle",    "Mix / Version",      "TIT3", "Details", "z. B. Extended Mix, Radio Edit"),
    ("remixer",     "Remixer",            "TPE4", "Details", "Remixer / Bearbeiter"),
    ("composer",    "Komponist",          "TCOM", "Details", "Komponist"),
    ("label",       "Label",              "TPUB", "DJ", "Einsatz im Set: #SMO #WUP #MID #PRT #CDN #END"),
    ("isrc",        "ISRC",               "TSRC", "Details", "Internationaler Aufnahme-Code"),
    ("copyright",   "Copyright",          "TCOP", "Details", "Copyright-Vermerk"),
    ("lyrics",      "Songtext",           "USLT", "Details", "Songtext (Lyrics)"),
]
FIELD_KEYS = [f[0] for f in FIELDS]
FIELD_LABEL = {f[0]: f[1] for f in FIELDS}
FIELD_FRAME = {f[0]: f[2] for f in FIELDS}
FIELD_HELP = {f[0]: f[4] for f in FIELDS}

# Bewertung <-> POPM (übliche Windows-Media-Player-Skala)
_POPM_EMAIL = "Windows Media Player 9 Series"
_STARS_TO_POPM = {0: 0, 1: 1, 2: 64, 3: 128, 4: 196, 5: 255}


def popm_to_stars(value: int) -> int:
    if value <= 0:
        return 0
    if value < 32:
        return 1
    if value < 96:
        return 2
    if value < 160:
        return 3
    if value < 224:
        return 4
    return 5


@dataclass
class Track:
    path: str
    tags: dict = field(default_factory=dict)
    bitrate: int = 0          # kbit/s
    vbr: bool = False
    sample_rate: int = 0
    length: float = 0.0       # Sekunden
    channels: int = 0
    size: int = 0
    has_cover: bool = False
    error: str = ""

    @property
    def filename(self) -> str:
        return os.path.basename(self.path)

    def get(self, key: str) -> str:
        return self.tags.get(key, "") or ""

    def tag_score(self) -> int:
        """Wie viele wichtige Felder sind gefüllt?"""
        keys = ("title", "artist", "album", "genre", "year", "comment", "bpm", "key")
        return sum(1 for k in keys if self.get(k).strip())

    def duration_str(self) -> str:
        m, s = divmod(int(round(self.length)), 60)
        return f"{m}:{s:02d}"


def _text(frame) -> str:
    try:
        return " / ".join(str(t) for t in frame.text if str(t).strip())
    except Exception:
        return str(frame)


def read_track(path: str) -> Track:
    t = Track(path=path)
    try:
        t.size = os.path.getsize(path)
        audio = MP3(path)
        info = audio.info
        t.bitrate = int(round((info.bitrate or 0) / 1000))
        t.vbr = info.bitrate_mode in (BitrateMode.VBR, BitrateMode.ABR)
        t.sample_rate = info.sample_rate or 0
        t.length = float(info.length or 0)
        t.channels = info.channels or 0
        tags = audio.tags
        if tags is None:
            return t
        for key, frame_id in FIELD_FRAME.items():
            value = ""
            if key == "comment":
                comms = tags.getall("COMM")
                # Bevorzugt Kommentar ohne Beschreibung (den lesen DJ-Programme)
                best = [c for c in comms if not c.desc] or [
                    c for c in comms if not c.desc.lower().startswith(("itun", "songs-db"))]
                if best:
                    value = _text(best[0])
            elif key == "lyrics":
                ly = tags.getall("USLT")
                if ly:
                    value = str(ly[0].text)
            elif key == "rating":
                pops = tags.getall("POPM")
                if pops:
                    value = str(popm_to_stars(pops[0].rating))
            elif key == "genre":
                fr = tags.get("TCON")
                if fr is not None:
                    value = " / ".join(g for g in fr.genres if g.strip())
            elif frame_id.startswith("TXXX:"):
                desc = frame_id[5:].lower()
                for fr in tags.getall("TXXX"):
                    if fr.desc.lower() == desc:
                        value = _text(fr)
                        break
            else:
                fr = tags.get(frame_id)
                if fr is not None:
                    value = _text(fr)
            if value:
                t.tags[key] = value.strip()
        t.has_cover = bool(tags.getall("APIC"))
    except Exception as exc:  # defekte Datei
        t.error = str(exc)
    return t


def _load_id3(path: str) -> ID3:
    try:
        return ID3(path)
    except ID3NoHeaderError:
        return ID3()


def write_tags(path: str, changes: dict, id3_version: int = 3, cover: tuple | None = None) -> None:
    """changes: {key: neuer Wert}. Leerer Wert = Feld löschen. cover=(bytes, mime) ersetzt das Cover."""
    tags = _load_id3(path)
    if cover and cover[0]:
        tags.delall("APIC")
        tags.add(APIC(encoding=3, mime=cover[1] or "image/jpeg", type=3, desc="Cover", data=cover[0]))
    for key, value in changes.items():
        value = (value or "").strip()
        frame_id = FIELD_FRAME[key]
        if key == "comment":
            # alle Kommentare ohne Beschreibung entfernen, andere behalten
            keep = [c for c in tags.getall("COMM") if c.desc]
            tags.delall("COMM")
            for c in keep:
                tags.add(c)
            if value:
                tags.add(COMM(encoding=3, lang="eng", desc="", text=[value]))
        elif key == "lyrics":
            tags.delall("USLT")
            if value:
                tags.add(USLT(encoding=3, lang="eng", desc="", text=value))
        elif key == "rating":
            tags.delall("POPM")
            try:
                stars = max(0, min(5, int(float(value)))) if value else 0
            except ValueError:
                stars = 0
            if stars:
                tags.add(POPM(email=_POPM_EMAIL, rating=_STARS_TO_POPM[stars], count=0))
        elif frame_id.startswith("TXXX:"):
            desc = frame_id[5:]
            for fr in list(tags.getall("TXXX")):
                if fr.desc.lower() == desc.lower():
                    tags.delall("TXXX:" + fr.desc)
            if value:
                tags.add(TXXX(encoding=3, desc=desc, text=[value]))
        else:
            tags.delall(frame_id)
            if frame_id == "TDRC":
                # alte v2.3-Jahresfelder mit entfernen
                for old in ("TYER", "TDAT", "TIME", "TORY"):
                    tags.delall(old)
            if value:
                cls = Frames[frame_id]
                if frame_id == "TCON":
                    parts = [p.strip() for p in value.replace(";", "/").split("/") if p.strip()]
                    tags.add(TCON(encoding=3, text=parts or [value]))
                elif frame_id == "TDRC":
                    tags.add(TDRC(encoding=3, text=[value]))
                else:
                    tags.add(cls(encoding=3, text=[value]))
    tags.save(path, v2_version=id3_version)


def read_cover(path: str):
    """Gibt (bytes, mime) des Covers zurück oder (None, None)."""
    try:
        tags = ID3(path)
        pics = tags.getall("APIC")
        if pics:
            front = [p for p in pics if p.type == 3] or pics
            return front[0].data, front[0].mime
    except Exception:
        pass
    return None, None


def write_cover(path: str, data: bytes | None, mime: str = "image/jpeg", id3_version: int = 3) -> None:
    tags = _load_id3(path)
    tags.delall("APIC")
    if data:
        tags.add(APIC(encoding=3, mime=mime, type=3, desc="Cover", data=data))
    tags.save(path, v2_version=id3_version)


def scan_folder(folder: str, exclude: list[str] | None = None):
    """Liefert alle MP3-Pfade unterhalb von folder (rekursiv)."""
    exclude_norm = [os.path.normcase(os.path.abspath(e)) for e in (exclude or []) if e]
    for root, dirs, files in os.walk(folder):
        nroot = os.path.normcase(os.path.abspath(root))
        if any(nroot == e or nroot.startswith(e + os.sep) for e in exclude_norm):
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if f.lower().endswith(".mp3") and not f.startswith("._"):
                yield os.path.join(root, f)


_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def target_filename(track, pattern: str = "{artist} - {title}") -> str | None:
    """Neuer Dateiname nach Muster, z. B. „Avicii - Levels.mp3“. None, wenn Interpret/Titel fehlen."""
    artist, title = track.get("artist").strip(), track.get("title").strip()
    if not artist or not title:
        return None
    name = pattern.replace("{artist}", artist).replace("{title}", title)
    name = _ILLEGAL.sub("", name).replace("\n", " ")
    name = re.sub(r"\s+", " ", name).strip().rstrip(". ")
    return (name[:180] or None) and name[:180] + ".mp3"


def rename_track_file(path: str, new_name: str) -> str:
    """Benennt die Datei um (bei Namensgleichheit mit (2), (3) …). Gibt den neuen Pfad zurück."""
    folder = os.path.dirname(path)
    target = os.path.join(folder, new_name)
    if os.path.normcase(target) == os.path.normcase(path):
        if target != path:                      # nur Groß-/Kleinschreibung anders
            tmp = path + ".umbenennen.tmp"
            os.rename(path, tmp); os.rename(tmp, target)
        return target
    stem, ext = os.path.splitext(target)
    n = 2
    while os.path.exists(target):
        target = f"{stem} ({n}){ext}"
        n += 1
    os.rename(path, target)
    return target
