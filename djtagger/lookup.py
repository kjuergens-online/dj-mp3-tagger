"""Genre und Erscheinungsjahr online ermitteln (iTunes + MusicBrainz, ohne API-Schlüssel)."""
from __future__ import annotations

import json
import re
import ssl
import time
import urllib.parse
import urllib.request
from difflib import SequenceMatcher

from .dupes import norm_artist, norm_title, artist_title_from_filename

try:
    import certifi
    _SSL = ssl.create_default_context(cafile=certifi.where())
except Exception:  # pragma: no cover
    _SSL = ssl.create_default_context()

USER_AGENT = "DJ-MP3-Tagger/1.0 ( https://github.com/ )"
_last_mb = 0.0


def _get_json(url: str, timeout: float = 12.0):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout, context=_SSL) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _sim(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        return 0.9
    return SequenceMatcher(None, a, b).ratio()


def _year(s: str) -> str:
    m = re.match(r"(\d{4})", s or "")
    return m.group(1) if m else ""


def itunes_lookup(artist: str, title: str, country: str = "DE"):
    term = f"{artist} {title}".strip()
    url = "https://itunes.apple.com/search?" + urllib.parse.urlencode(
        {"term": term, "entity": "song", "limit": 15, "country": country or "DE"})
    data = _get_json(url)
    na, nt = norm_artist(artist), norm_title(title, True)
    best, best_score = None, 0.0
    good = []
    for r in data.get("results", []):
        sa = _sim(na, norm_artist(r.get("artistName", ""))) if na else 0.7
        st = _sim(nt, norm_title(r.get("trackName", ""), True))
        score = sa * 0.45 + st * 0.55
        if score >= 0.85:
            good.append(r)
        if score > best_score:
            best, best_score = r, score
    if best and best_score >= 0.75:
        return {"genre": best.get("primaryGenreName", ""),
                "year": _year(best.get("releaseDate", "")),
                "match": f"{best.get('artistName')} – {best.get('trackName')}",
                "score": best_score,
                # alle Fassungen dieses Songs bei Apple: explicit / cleaned / notExplicit
                "explicitness": sorted({r.get("trackExplicitness", "") for r in (good or [best])} - {""})}
    return None


def musicbrainz_lookup(artist: str, title: str):
    global _last_mb
    wait = 1.1 - (time.time() - _last_mb)  # MusicBrainz erlaubt 1 Anfrage/Sekunde
    if wait > 0:
        time.sleep(wait)
    _last_mb = time.time()
    clean_title = re.sub(r'["\\]', " ", title)
    clean_artist = re.sub(r'["\\]', " ", artist)
    q = f'recording:"{clean_title}"'
    if clean_artist.strip():
        q += f' AND artist:"{clean_artist}"'
    url = "https://musicbrainz.org/ws/2/recording/?" + urllib.parse.urlencode(
        {"query": q, "fmt": "json", "limit": 15})
    data = _get_json(url)
    na, nt = norm_artist(artist), norm_title(title, True)
    years, genres = [], {}
    match = ""
    for rec in data.get("recordings", []):
        if rec.get("score", 0) < 80:
            continue
        credit = " ".join(c.get("name", "") for c in rec.get("artist-credit", []) if isinstance(c, dict))
        if na and _sim(na, norm_artist(credit)) < 0.75:
            continue
        if _sim(nt, norm_title(rec.get("title", ""), True)) < 0.8:
            continue
        y = _year(rec.get("first-release-date", ""))
        if y:
            years.append(y)
            match = match or f"{credit} – {rec.get('title')}"
        for tag in rec.get("tags", []) or []:
            genres[tag["name"]] = genres.get(tag["name"], 0) + tag.get("count", 1)
    if not years and not genres:
        return None
    genre = max(genres, key=genres.get).title() if genres else ""
    return {"genre": genre, "year": min(years) if years else "", "match": match}


def lookup_track(track, country: str = "DE", use_mb: bool = True, genre_map: dict | None = None):
    """Ergebnis: dict(genre, year, source, match) oder None."""
    artist, title = track.get("artist"), track.get("title")
    if not title:
        fa, ft = artist_title_from_filename(track.path)
        artist, title = artist or fa, ft
    if not title:
        return None
    result = {"genre": "", "year": "", "source": "", "match": ""}
    errors = []
    try:
        it = itunes_lookup(artist, title, country)
    except Exception as e:
        it, _ = None, errors.append(f"iTunes: {e}")
    if it:
        result.update(genre=it["genre"], year=it["year"], source="iTunes", match=it["match"],
                      explicitness=it.get("explicitness", []))
    if use_mb:
        try:
            mb = musicbrainz_lookup(artist, title)
        except Exception as e:
            mb, _ = None, errors.append(f"MusicBrainz: {e}")
        if mb:
            # Frühestes Jahr = meist das Original-Erscheinungsjahr
            years = [y for y in (result["year"], mb["year"]) if y]
            if years:
                result["year"] = min(years)
            if not result["genre"] and mb["genre"]:
                result["genre"] = mb["genre"]
            result["source"] = "+".join(s for s in (result["source"], "MusicBrainz") if s)
            result["match"] = result["match"] or mb["match"]
    if genre_map and result["genre"]:
        result["genre"] = genre_map.get(result["genre"].lower(), result["genre"])
    if not result["genre"] and not result["year"] and not result.get("explicitness"):
        if errors:
            result["source"] = "Fehler: " + "; ".join(errors)
            return result
        return None
    return result
