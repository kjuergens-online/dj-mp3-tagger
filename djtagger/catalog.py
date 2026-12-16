"""Kevins Kürzel-System (aus „MP3 Übersicht“).

Album:      +CH+RX+      (Kürzel immer mit genau einem + dazwischen, vorne und hinten ein +)
Kommentar:  90er Discofox MITSING   (Wörter mit Leerzeichen getrennt)
Label:      #WUP #PRT    (mit Leerzeichen getrennt)
"""
from __future__ import annotations

import json
import re

# group, field, code, Beschreibung, Stichwörter, auch im Titel suchen
_DEFAULT = [
    # --- Musikrichtung -> Album ------------------------------------------------
    ("Musikrichtung", "album", "CH", "Charts", "charts, top 40", False),
    ("Musikrichtung", "album", "HHD", "Hip-Hop Deutsch", "deutscher hip hop, hip hop deutsch", False),
    ("Musikrichtung", "album", "HH", "Hip-Hop", "hip hop, hip-hop, rap, r&b, rnb", False),
    ("Musikrichtung", "album", "DR", "Deutsch Rap", "deutschrap, deutsch rap, german rap", False),
    ("Musikrichtung", "album", "HHO", "Hip-Hop Oldschool", "old school, oldschool", False),
    ("Musikrichtung", "album", "LM", "Latino Music / Reggaeton", "latin, latino, reggaeton, salsa, bachata, urbano", False),
    ("Musikrichtung", "album", "DA", "Dance Clubbing / Mainstream (poppig)", "dance, edm, eurodance", False),
    ("Musikrichtung", "album", "LD", "Lounge / Deep House", "lounge, deep house, chillout, chill out", False),
    ("Musikrichtung", "album", "HO", "House", "house", False),
    ("Musikrichtung", "album", "TH", "Tech House", "tech house", False),
    ("Musikrichtung", "album", "FH", "Future House", "future house", False),
    ("Musikrichtung", "album", "BR", "Big Room", "big room", False),
    ("Musikrichtung", "album", "AH", "Afro House", "afro house, amapiano", False),
    ("Musikrichtung", "album", "AB", "Afrobeats", "afrobeats, afrobeat, afro pop", False),
    ("Musikrichtung", "album", "DB", "Drum & Bass / Dubstep", "drum and bass, drum & bass, dnb, dubstep", False),
    ("Musikrichtung", "album", "TR", "Trap", "trap", False),
    ("Musikrichtung", "album", "SL", "Klassische Schlager (z. B. Roland Kaiser)", "schlager", False),
    ("Musikrichtung", "album", "SC", "Schlager Clubbig / Neuer Schlager", "neuer schlager, discofox schlager, pop schlager", False),
    ("Musikrichtung", "album", "ST", "Schlager Trance (z. B. Tream, Finch, HBz)", "schlager trance, schlagertrance", False),
    ("Musikrichtung", "album", "BM", "Ballermann", "ballermann, mallorca, malle", True),
    ("Musikrichtung", "album", "AS", "Apres Ski", "apres ski, après ski, apres-ski, après-ski", True),
    ("Musikrichtung", "album", "OL", "Oldies", "oldies", False),
    ("Musikrichtung", "album", "PR", "Party Rock", "rock, hard rock, alternative, punk", False),
    ("Musikrichtung", "album", "CR", "Classic Rock", "classic rock", False),
    ("Musikrichtung", "album", "FS", "Freestyle", "freestyle", False),
    ("Musikrichtung", "album", "NW", "Neue Deutsche Welle", "neue deutsche welle, ndw", False),
    ("Musikrichtung", "album", "TN", "Trance / Techno", "trance, techno", False),
    ("Musikrichtung", "album", "HU", "Hands Up (140 BPM)", "hands up", False),
    ("Musikrichtung", "album", "HT", "Happy Techno (z. B. Anne Kaffeekanne, 140 BPM mit Gesang)", "happy techno", False),
    ("Musikrichtung", "album", "HS", "Hardstyle", "hardstyle", False),
    ("Musikrichtung", "album", "HC", "Hardcore Techno", "hardcore", False),
    ("Musikrichtung", "album", "AF", "All time Favorites", "", False),
    ("Musikrichtung", "album", "AC", "All Time Clubbing", "", False),
    ("Musikrichtung", "album", "TRU", "Transition Up", "", False),
    ("Musikrichtung", "album", "TRD", "Transition Down", "", False),
    ("Musikrichtung", "album", "RX", "Remixes", "remix, rmx, bootleg, rework, flip, vip mix, club mix, extended remix", True),
    ("Musikrichtung", "album", "MU", "Mashups", "mashup, mash up, mash-up", True),
    ("Musikrichtung", "album", "KC", "Primetime Song Favorites Kevin Christens", "", False),
    # --- Feld Album (Zusatz) ---------------------------------------------------
    ("Album-Zusatz", "album", "S", "Sommerliche Songs", "summer, sommer", True),
    ("Album-Zusatz", "album", "F", "Funky Music", "funk, funky", False),
    ("Album-Zusatz", "album", "HZ", "Hochzeitstitel", "wedding, hochzeit", True),
    ("Album-Zusatz", "album", "P", "Partysong (Mambo No. 5 / Macarena etc.)", "", False),
    ("Album-Zusatz", "album", "B", "Balladen", "ballad, ballade, balladen", False),
    ("Album-Zusatz", "album", "M", "? (in der Übersicht abgeschnitten – bitte ergänzen)", "", False),
    # --- Feld Kommentar --------------------------------------------------------
    ("Kommentar", "comment", "2020er", "Jahrzehnt 2020er", "", False),
    ("Kommentar", "comment", "2010er", "Jahrzehnt 2010er", "", False),
    ("Kommentar", "comment", "2000er", "Jahrzehnt 2000er", "", False),
    ("Kommentar", "comment", "90er", "Jahrzehnt 90er", "", False),
    ("Kommentar", "comment", "80er", "Jahrzehnt 80er", "", False),
    ("Kommentar", "comment", "70er", "Jahrzehnt 70er", "", False),
    ("Kommentar", "comment", "2000s", "Remix aus dem Jahrzehnt 2000er", "", False),
    ("Kommentar", "comment", "90s", "Remix aus dem Jahrzehnt 90er", "", False),
    ("Kommentar", "comment", "80s", "Remix aus dem Jahrzehnt 80er", "", False),
    ("Kommentar", "comment", "70s", "Remix aus dem Jahrzehnt 70er", "", False),
    ("Kommentar", "comment", "XMAS", "Weihnachtslieder", "christmas, xmas, weihnacht, weihnachten, santa, jingle bells, holiday", True),
    ("Kommentar", "comment", "Discofox", "Lieder für Discofox", "discofox, disco fox", False),
    ("Kommentar", "comment", "Wasen", "Lieder, die man auf dem Wasen spielen kann", "wasen, oktoberfest, wiesn", True),
    ("Kommentar", "comment", "Kinderdisco", "Lieder für Kinderdisco", "kinderdisco, kinderlieder, kinder familie, children", False),
    ("Kommentar", "comment", "MITSING", "Lieder zum Mitsingen", "", False),
    ("Kommentar", "comment", "CLEAN", "Clean-Version (ohne Schimpfwörter)", "clean version, clean edit, radio clean, clean", True),
    ("Kommentar", "comment", "EXPLICIT", "Explicit (Schimpfwörter / derbe Texte)", "explicit version, explicit, dirty version, dirty edit", True),
    ("Kommentar", "comment", "TANZ", "Mo… (in der Übersicht abgeschnitten – bitte ergänzen)", "", False),
    # --- Feld Label ------------------------------------------------------------
    ("Label", "label", "#SMO", "Smooth", "", False),
    ("Label", "label", "#WUP", "WarmUp", "", False),
    ("Label", "label", "#MID", "Middle", "", False),
    ("Label", "label", "#PRT", "Primetime", "", False),
    ("Label", "label", "#CDN", "Cool Down", "", False),
    ("Label", "label", "#END", "Schlusslied", "", False),
]

GROUPS = ["Musikrichtung", "Album-Zusatz", "Kommentar", "Label"]
FIELD_OF_GROUP = {"Musikrichtung": "album", "Album-Zusatz": "album", "Kommentar": "comment", "Label": "label"}
MANAGED_FIELDS = ("album", "comment", "label")

_DECADE_ER = re.compile(r"^(\d{2,4})er$", re.I)
_DECADE_S = re.compile(r"^(\d{1,3}0)s$", re.I)


def default_entries():
    return [{"group": g, "field": f, "code": c, "desc": d,
             "keywords": [k.strip() for k in kw.split(",") if k.strip()], "title": t}
            for g, f, c, d, kw, t in _DEFAULT]


class Catalog:
    def __init__(self, path: str):
        self.path = path
        self.entries = None
        try:
            with open(path, encoding="utf-8") as f:
                self.entries = json.load(f)
        except Exception:
            pass
        if not self.entries:
            self.entries = default_entries()
            self.save()
        else:
            self._add_missing(("2000er", "2000s", "CLEAN", "EXPLICIT"))
        self._index()

    def _add_missing(self, codes):
        """Neue Standard-Kürzel in einen schon gespeicherten Katalog einfügen (an der richtigen Stelle)."""
        have = {e["code"].lower() for e in self.entries}
        defaults = default_entries()
        changed = False
        for code in codes:
            if code.lower() in have:
                continue
            i = next(i for i, e in enumerate(defaults) if e["code"] == code)
            new = defaults[i]
            nxt = defaults[i + 1]["code"].lower() if i + 1 < len(defaults) else None
            pos = next((j for j, e in enumerate(self.entries) if e["code"].lower() == nxt), len(self.entries))
            self.entries.insert(pos, new)
            changed = True
        if changed:
            self.save()

    def save(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.entries, f, indent=1, ensure_ascii=False)
        self._index()

    def _index(self):
        self.by_field = {fld: [e for e in self.entries if e["field"] == fld] for fld in MANAGED_FIELDS}
        self.order = {fld: {e["code"].lower(): i for i, e in enumerate(self.by_field[fld])} for fld in MANAGED_FIELDS}
        self.canon = {fld: {e["code"].lower(): e["code"] for e in self.by_field[fld]} for fld in MANAGED_FIELDS}

    def entry(self, field, code):
        for e in self.by_field.get(field, []):
            if e["code"].lower() == code.lower():
                return e
        return None

    def decade_tokens(self):
        er = {m.group(1): e["code"] for e in self.by_field["comment"] if (m := _DECADE_ER.match(e["code"]))}
        s = {m.group(1): e["code"] for e in self.by_field["comment"] if (m := _DECADE_S.match(e["code"]))}
        return er, s

    # ------------------------------------------------------------------ Lesen
    def parse(self, field: str, value: str) -> tuple[list[str], list[str]]:
        """-> (bekannte Kürzel, sonstiger Text) für album/comment/label."""
        value = value or ""
        if field == "album":
            parts = [p.strip() for p in value.split("+")]
            if "+" not in value:
                parts = [value.strip()] if value.strip() else []
            known, other = [], []
            for p in parts:
                if not p:
                    continue
                c = self.canon["album"].get(p.lower())
                if c:
                    known.append(c)
                elif re.fullmatch(r"[A-Z0-9]{1,5}", p) and "+" in value:
                    known.append(p)          # unbekanntes, aber gültiges Kürzel behalten
                else:
                    other.append(p)
            return _uniq(known), other
        known, other = [], []
        for tok in value.split():
            c = self.canon[field].get(tok.lower())
            (known if c else other).append(c or tok)
        return _uniq(known), other

    def codes_of(self, track) -> dict:
        return {f: self.parse(f, track.get(f))[0] for f in MANAGED_FIELDS}

    # ------------------------------------------------------------------ Schreiben
    def compose(self, field: str, codes: list[str], other: list[str] | None = None) -> str:
        order = self.order[field]
        codes = sorted(_uniq(codes), key=lambda c: (order.get(c.lower(), 999), c))
        if field == "album":
            if not codes:
                return " ".join(other or [])
            return "+" + "+".join(codes) + "+"          # immer genau ein + dazwischen
        return " ".join(list(other or []) + codes)

    def merged(self, track, field: str, add: list[str] = (), remove: list[str] = ()) -> str:
        codes, other = self.parse(field, track.get(field))
        rm = {r.lower() for r in remove}
        codes = [c for c in codes if c.lower() not in rm] + list(add)
        if field == "album" and codes:
            other = []   # Albumfeld enthält bei dir nur Kürzel
        return self.compose(field, codes, other)

    def label(self, field, code):
        return f"+{code}+" if field == "album" else code


def _uniq(seq):
    seen, out = set(), []
    for s in seq:
        if s.lower() not in seen:
            seen.add(s.lower()); out.append(s)
    return out
