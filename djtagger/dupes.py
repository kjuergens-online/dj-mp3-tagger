"""Duplikat-Erkennung und Qualitätsvergleich."""
from __future__ import annotations

import os
import re
import unicodedata

from .tagio import Track

_FEAT = re.compile(r"\s*[\(\[]?\s*\b(feat\.?|ft\.?|featuring)\b.*?([\)\]]|$)", re.I)
_BRACKETS = re.compile(r"[\(\[][^\)\]]*[\)\]]")
_MIXWORDS = re.compile(r"\b(mix|edit|remix|version|rmx|bootleg|mashup|dub|vip|rework|remaster(ed)?|extended|radio|club|intro|outro|clean|dirty|explicit|acapella|instrumental)\b", re.I)
_ORIGINAL = re.compile(r"[\(\[]\s*(original mix|original|album version|radio version)\s*[\)\]]", re.I)
_NONALNUM = re.compile(r"[^a-z0-9]+")


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = text.replace("&", " and ").replace("ß", "ss")
    return _NONALNUM.sub(" ", text).strip()


def norm_artist(artist: str) -> str:
    a = _FEAT.sub("", artist or "")
    a = re.split(r"\s*(,|;| x | vs\.? | and | & | und )\s*", a, maxsplit=1, flags=re.I)[0]
    return norm(a)


def norm_title(title: str, ignore_mix: bool) -> str:
    t = _FEAT.sub(" ", title or "")
    t = _ORIGINAL.sub(" ", t)
    if ignore_mix:
        t = _BRACKETS.sub(" ", t)
        t = re.sub(r"\s-\s.*$", " ", t)  # "Titel - Radio Edit"
    return norm(t)


def artist_title_from_filename(path: str) -> tuple[str, str]:
    name = os.path.splitext(os.path.basename(path))[0]
    name = re.sub(r"^\s*\d{1,3}\s*[-_.]\s*", "", name)  # Tracknummer vorne
    if " - " in name:
        a, t = name.split(" - ", 1)
        return a, t
    return "", name


def track_key(t: Track, ignore_mix: bool) -> tuple[str, str]:
    artist, title = t.get("artist"), t.get("title")
    if not title:
        fa, ft = artist_title_from_filename(t.path)
        artist = artist or fa
        title = ft
    title_n = norm_title(title, ignore_mix)
    if t.get("subtitle") and not ignore_mix:
        title_n += " " + norm(t.get("subtitle"))
    return norm_artist(artist), title_n.strip()


def quality_key(t: Track):
    """Je größer, desto besser."""
    return (
        0 if t.error else 1,
        round(t.bitrate / 16),            # Bitrate (in 16-kbit-Stufen)
        1 if t.sample_rate >= 44100 else 0,
        t.channels,
        t.tag_score(),
        1 if t.has_cover else 0,
        round(t.length),
        t.size,
    )


def quality_text(t: Track) -> str:
    parts = [f"{t.bitrate} kbit/s{' VBR' if t.vbr else ''}",
             f"{t.sample_rate / 1000:.1f} kHz",
             f"{t.tag_score()}/8 Tags"]
    if t.has_cover:
        parts.append("Cover")
    if t.error:
        parts.append("DEFEKT")
    return ", ".join(parts)


def find_duplicates(tracks: list[Track], duration_tol: float = 5.0, ignore_mix: bool = False):
    """Liefert Liste von Gruppen (Listen von Tracks, beste zuerst)."""
    buckets: dict[tuple, list[Track]] = {}
    for t in tracks:
        a, ti = track_key(t, ignore_mix)
        if not ti:
            continue
        buckets.setdefault((a, ti), []).append(t)

    groups = []
    for items in buckets.values():
        if len(items) < 2:
            continue
        if duration_tol and duration_tol > 0:
            items.sort(key=lambda x: x.length)
            cluster = [items[0]]
            for it in items[1:]:
                if it.length - cluster[-1].length <= duration_tol:
                    cluster.append(it)
                else:
                    if len(cluster) > 1:
                        groups.append(cluster)
                    cluster = [it]
            if len(cluster) > 1:
                groups.append(cluster)
        else:
            groups.append(items)

    for g in groups:
        g.sort(key=quality_key, reverse=True)
    groups.sort(key=lambda g: (g[0].get("artist").lower(), g[0].get("title").lower()))
    return groups


def find_incomplete(tracks: list[Track], fields: list[str], mode: str = "any"):
    """mode 'any' = mindestens ein Feld leer, 'all' = alle Felder leer."""
    result = []
    for t in tracks:
        empty = [f for f in fields if not t.get(f).strip()]
        if (mode == "any" and empty) or (mode == "all" and len(empty) == len(fields)):
            result.append((t, empty))
    return result
