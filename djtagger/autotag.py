"""Automatische Vorschläge für Album-Kürzel, Kommentar, Label, Genre und Jahr – mit Lernfunktion.

So funktioniert es
------------------
1. Regeln: Stichwörter im Genre, im Ordnernamen und (bei Remix, XMAS …) im Titel,
   dazu das Jahrzehnt aus dem Erscheinungsjahr (90er bzw. bei Remixen 90s).
2. Lernen: Aus jedem Song, der bereits deine Kürzel trägt, merkt sich das Programm,
   welche Kürzel zu welchem Interpreten, Ordner, Genre, Jahrzehnt, BPM-Bereich und
   zu welchen anderen Kürzeln gehören. Je mehr du taggst, desto treffsicherer
   werden die Vorschläge. Verworfene Vorschläge senken die Sicherheit beim nächsten Mal.
3. Beides wird zu einer Sicherheit (0–100 %) verrechnet. Ab der Schwelle (Standard 50 %)
   wird ein Kürzel vorgeschlagen.
"""
from __future__ import annotations

import json
import os
import re
import threading

from .catalog import Catalog, MANAGED_FIELDS
from .dupes import norm, norm_artist, norm_title, artist_title_from_filename

# Gewicht und Mindestanzahl je Merkmal
FEATURE_TYPES = {
    "s": (1.00, 1, "gleicher Song"),
    "a": (0.85, 1, "Interpret"),
    "d": (0.75, 2, "Ordner"),
    "g": (0.60, 2, "Genre"),
    "c": (0.60, 2, "Kürzel"),
    "r": (0.50, 2, "Remix"),
    "y": (0.40, 3, "Jahrzehnt"),
    "b": (0.30, 3, "BPM"),
    "w": (0.30, 3, "Titelwort"),
}
GENRE_FEATURES = {"s", "a"}
_STOP = {"the", "and", "with", "from", "feat", "remix", "edit", "radio", "version", "original", "extended",
         "club", "mix", "your", "this", "that", "love", "dich", "mich", "nicht", "eine", "einer", "oder"}
_GENERIC_DIRS = {"musik", "music", "mp3", "mp3s", "downloads", "desktop", "users", "volumes", "dj", "songs"}

RULE_WEIGHT = {"folder": 0.80, "genre": 0.60, "title": 0.75, "decade": 0.95}
RULE_NAME = {"folder": "Ordner", "genre": "Genre", "title": "Titel"}


def _year_of(value: str) -> int | None:
    m = re.search(r"(19|20)\d{2}", value or "")
    return int(m.group()) if m else None


def _dirs(path: str, root: str = "") -> list[str]:
    folder = os.path.normpath(os.path.dirname(path))
    if root:
        try:
            rel = os.path.relpath(folder, os.path.normpath(root))
            folder = "" if rel == "." else (rel if not rel.startswith("..") else folder)
        except ValueError:
            pass
    parts = [p for p in folder.split(os.sep) if p]
    out = []
    for p in reversed(parts[-3:]):
        n = norm(p)
        if n and n not in _GENERIC_DIRS and not n.startswith("papierkorb"):
            out.append(n)
    return out[:2]


def _artist_title(track):
    artist, title = track.get("artist"), track.get("title")
    if not title:
        fa, ft = artist_title_from_filename(track.path)
        artist, title = artist or fa, ft
    return artist, title


class Learner:
    def __init__(self, data_dir: str, catalog: Catalog):
        self.path = os.path.join(data_dir, "lernspeicher.json")
        self.catalog = catalog
        self.examples: dict[str, dict] = {}
        self.rejections: list = []
        self.lock = threading.RLock()   # Vorschläge laufen im Hintergrund
        self.root = ""                  # Musikordner (Ordner darüber zählen nicht als Merkmal)
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            self.examples = d.get("examples", {})
            self.rejections = d.get("rejections", [])
        except Exception:
            pass
        self._rebuild()

    # ------------------------------------------------------------------ Merkmale
    def features(self, track, year=None, genre=None, album_codes=None, with_codes=True) -> list[str]:
        artist, title = _artist_title(track)
        f = []
        a = norm_artist(artist)
        if a:
            f.append("a:" + a)
            t = norm_title(title, False)
            if t:
                f.append(f"s:{a}|{t}")
        g = genre if genre is not None else track.get("genre")
        for part in re.split(r"[/;,]", g or ""):
            if norm(part):
                f.append("g:" + norm(part))
        for d in _dirs(track.path, self.root):
            f.append("d:" + d)
        y = _year_of(year if year is not None else track.get("year"))
        if y:
            f.append(f"y:{y // 10 * 10}")
        try:
            bpm = float(track.get("bpm").replace(",", "."))
            if bpm > 0:
                f.append(f"b:{int(bpm // 10 * 10)}")
        except ValueError:
            pass
        words = [w for w in norm(title).split() if len(w) >= 4 and w not in _STOP]
        f.extend("w:" + w for w in words[:6])
        if self.is_remix(track):
            f.append("r:1")
        if with_codes:
            codes = album_codes if album_codes is not None else self.catalog.parse("album", track.get("album"))[0]
            f.extend("c:" + c.upper() for c in codes)
        return list(dict.fromkeys(f))

    def targets(self, track) -> list[str]:
        t = []
        for fld in MANAGED_FIELDS:
            t.extend(f"{fld}:{c}" for c in self.catalog.parse(fld, track.get(fld))[0])
        if track.get("genre"):
            t.append("genre:" + track.get("genre"))
        return t

    def is_remix(self, track) -> bool:
        text = norm(" ".join((track.get("title"), track.get("subtitle"), os.path.basename(track.path))))
        e = self.catalog.entry("album", "RX")
        kws = [norm(k) for k in (e["keywords"] if e else ["remix"])]
        return any(f" {k} " in f" {text} " for k in kws if k)

    # ------------------------------------------------------------------ Lernen
    def _rebuild(self):
        self.counts: dict[str, list] = {}
        self.tcount: dict[str, int] = {}
        for ex in self.examples.values():
            self._add(ex["f"], ex["t"], +1)
        for feats, _rej in self.rejections:
            for f in feats:
                self.counts.setdefault(f, [0, {}])[0] += 1

    def _add(self, feats, targets, sign):
        for t in targets:
            self.tcount[t] = self.tcount.get(t, 0) + sign
        for f in feats:
            ent = self.counts.setdefault(f, [0, {}])
            ent[0] += sign
            for t in targets:
                # Kürzel-Merkmale nur für andere Felder/Kürzel nutzen
                if f.startswith("c:") and t == "album:" + f[2:]:
                    continue
                ent[1][t] = ent[1].get(t, 0) + sign
                if ent[1][t] <= 0:
                    del ent[1][t]

    def observe(self, track) -> bool:
        """Song als Lernbeispiel übernehmen (nur wenn er deine Kürzel trägt)."""
        with self.lock:
            return self._observe(track)

    def _observe(self, track) -> bool:
        targets = self.targets(track)
        old = self.examples.pop(track.path, None)
        if old:
            self._add(old["f"], old["t"], -1)
        if not any(t.split(":", 1)[0] in MANAGED_FIELDS for t in targets):
            return False
        feats = self.features(track)
        self.examples[track.path] = {"f": feats, "t": targets}
        self._add(feats, targets, +1)
        return True

    def forget(self, path):
        with self.lock:
            old = self.examples.pop(path, None)
            if old:
                self._add(old["f"], old["t"], -1)

    def rename(self, old_path, new_path):
        with self.lock:
            if old_path in self.examples:
                self.examples[new_path] = self.examples.pop(old_path)

    def reject(self, feats, rejected_targets):
        """Verworfener Vorschlag: diese Merkmale sprachen NICHT für die Kürzel."""
        with self.lock:
            self.rejections.append([feats, rejected_targets])
            self.rejections = self.rejections[-5000:]
            for f in feats:
                self.counts.setdefault(f, [0, {}])[0] += 1

    def reset(self):
        self.examples, self.rejections = {}, []
        self._rebuild()
        self.save()

    def save(self):
        tmp = self.path + ".tmp"
        with self.lock:
            data = json.dumps({"examples": self.examples, "rejections": self.rejections}, ensure_ascii=False)
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp, self.path)

    @property
    def size(self):
        return len(self.examples)

    # ------------------------------------------------------------------ Bewerten
    def learned_scores(self, feats, only_prefix=None) -> dict:
        with self.lock:
            return self._learned_scores(feats, only_prefix)

    def _learned_scores(self, feats, only_prefix=None) -> dict:
        prod, reasons = {}, {}
        n_ex = max(1, len(self.examples))
        for f in feats:
            ent = self.counts.get(f)
            if not ent:
                continue
            typ = f.split(":", 1)[0]
            w, min_n, name = FEATURE_TYPES.get(typ, (0.3, 3, typ))
            n = ent[0]
            if n < min_n:
                continue
            conf = n / (n + 1)
            for t, c in ent[1].items():
                if only_prefix and not t.startswith(only_prefix):
                    continue
                if t.startswith("genre:") and typ not in GENRE_FEATURES:
                    continue
                # nur zählen, was dieses Merkmal ÜBER dem Durchschnitt deiner Sammlung hat
                prior = min(0.95, self.tcount.get(t, 0) / n_ex)
                lift = max(0.0, (c / n - prior) / (1 - prior)) if not t.startswith("genre:") else c / n
                contrib = w * conf * lift
                if contrib < 0.05:
                    continue
                prod[t] = prod.get(t, 1.0) * (1 - contrib)
                label = f.split(":", 1)[1].split("|")[0] if typ != "s" else ""
                reasons.setdefault(t, []).append((contrib, f"{name}{' „' + label + '“' if label else ''}: {c}/{n}"))
        return {t: (1 - p, [r for _c, r in sorted(reasons[t], reverse=True)[:3]]) for t, p in prod.items()}


class Suggestion:
    def __init__(self, track):
        self.track = track
        self.old = {k: track.get(k) for k in ("album", "comment", "label", "genre", "year")}
        self.new = dict(self.old)
        self.scores: dict[str, tuple] = {}      # "album:CH" -> (score, [Gründe])
        self.reasons: dict[str, list[str]] = {}  # Feld -> Gründe (für Tooltip)
        self.feats: list[str] = []
        self.suggested: list[str] = []          # neu vorgeschlagene Ziele
        self.confidence = 0.0
        self.online = ""
        self.explicitness: list[str] = []

    @property
    def changed(self):
        return any(self.new[k] != self.old[k] for k in self.new)


class Suggester:
    def __init__(self, catalog: Catalog, learner: Learner, threshold=0.5):
        self.catalog, self.learner, self.threshold = catalog, learner, threshold

    # -- Regeln --------------------------------------------------------------
    def _keyword_rules(self, track, genre_text) -> dict:
        title_raw = " ".join(x for x in (track.get("title"), track.get("subtitle")) if x) or \
            os.path.splitext(os.path.basename(track.path))[0]
        genre_parts = [norm(p) for p in re.split(r"[/;,]", genre_text or "") if norm(p)]
        sources = [("genre", norm(genre_text), genre_text, ["g:" + g for g in genre_parts])]
        sources += [("folder", d, d, ["d:" + d]) for d in _dirs(track.path, self.learner.root)]
        sources.append(("title", norm(title_raw), title_raw[:40], []))
        out = {}
        for src, text, shown, feats in sources:
            if not text:
                continue
            hits = []
            for e in self.catalog.entries:
                if src == "title" and not e.get("title"):
                    continue
                for kw in e.get("keywords", []):
                    k = norm(kw)
                    if k and f" {k} " in f" {text} ":
                        hits.append((k, e))
            for k, e in hits:
                # spezifischeres Stichwort gewinnt („deep house“ schlägt „house“)
                if any(k != k2 and f" {k} " in f" {k2} " for k2, _e in hits):
                    continue
                t = f"{e['field']}:{e['code']}"
                w = RULE_WEIGHT[src] * self._agreement(feats, t)
                if w >= 0.05:
                    out.setdefault(t, []).append((w, f"{RULE_NAME[src]} „{shown}“ enthält „{k}“"))
        return out

    def _agreement(self, feats, target) -> float:
        """Hast du bei diesem Genre/Ordner bisher anders getaggt? Dann zählt die Regel weniger."""
        factor = 1.0
        with self.learner.lock:
            for f in feats:
                ent = self.learner.counts.get(f)
                if ent and ent[0] >= 3:
                    factor = min(factor, (ent[1].get(target, 0) + 1) / (ent[0] + 1))
        return factor

    def suggest(self, track, online: dict | None = None, only_empty=True) -> Suggestion:
        s = Suggestion(track)
        cat = self.catalog
        # Genre & Jahr ------------------------------------------------------
        if online:
            s.explicitness = online.get("explicitness", []) or []
            s.online = f"{online.get('source', '')} {online.get('match', '')}".strip()
            if online.get("genre") and (not only_empty or not s.old["genre"]):
                s.new["genre"] = online["genre"]
                s.reasons.setdefault("genre", []).append(f"online: {s.online}")
            if online.get("year") and (not only_empty or not _year_of(s.old["year"])):
                s.new["year"] = online["year"]
                s.reasons.setdefault("year", []).append(f"online: {s.online}")
        feats0 = self.learner.features(track, year=s.new["year"], genre=s.new["genre"], with_codes=False)
        if not s.new["genre"]:
            g = self.learner.learned_scores(feats0, "genre:")
            if g:
                t, (sc, why) = max(g.items(), key=lambda kv: kv[1][0])
                if sc >= max(self.threshold, 0.6):
                    s.new["genre"] = t.split(":", 1)[1]
                    s.reasons.setdefault("genre", []).append("gelernt: " + "; ".join(why))

        # Stufe 1: Album + Kommentar ----------------------------------------
        combined = self._combine(track, s, feats0, ("album:", "comment:"))
        existing = cat.codes_of(track)
        add = {f: [] for f in MANAGED_FIELDS}
        for t, (sc, why) in combined.items():
            fld, code = t.split(":", 1)
            if fld in ("album", "comment") and sc >= self.threshold and code.lower() not in \
                    {c.lower() for c in existing[fld]}:
                add[fld].append((sc, code, why))
        # Jahrzehnt: genau eins, und nur wenn noch keins drinsteht
        er, ss = cat.decade_tokens()
        decade_codes = {c.lower() for c in list(er.values()) + list(ss.values())}
        if any(c.lower() in decade_codes for c in existing["comment"]):
            add["comment"] = [a for a in add["comment"] if a[1].lower() not in decade_codes]
        else:
            dec = sorted([a for a in add["comment"] if a[1].lower() in decade_codes], reverse=True)[:1]
            add["comment"] = [a for a in add["comment"] if a[1].lower() not in decade_codes] + dec

        # CLEAN und EXPLICIT schließen sich aus – nur das sicherere behalten
        ce = {"clean", "explicit"}
        has_ce = [c for c in existing["comment"] if c.lower() in ce]
        ce_add = sorted([a for a in add["comment"] if a[1].lower() in ce], reverse=True)
        add["comment"] = [a for a in add["comment"] if a[1].lower() not in ce] + \
            ([] if has_ce else ce_add[:1])

        # Stufe 2: Label (nutzt auch die Album-Kürzel als Merkmal) ----------
        album_codes = existing["album"] + [c for _s, c, _w in add["album"]]
        feats = self.learner.features(track, year=s.new["year"], genre=s.new["genre"], album_codes=album_codes)
        s.feats = feats
        if not existing["label"]:
            lab = self._combine(track, s, feats, ("label:",))
            best = sorted(((sc, t.split(":", 1)[1], why) for t, (sc, why) in lab.items()
                           if sc >= self.threshold), reverse=True)[:1]
            add["label"] = best

        for fld in MANAGED_FIELDS:
            if add[fld]:
                s.new[fld] = cat.merged(track, fld, add=[c for _s, c, _w in add[fld]])
                for sc, code, why in add[fld]:
                    s.suggested.append(f"{fld}:{code}")
                    s.reasons.setdefault(fld, []).append(
                        f"{cat.label(fld, code)} {int(sc * 100)} % – " + "; ".join(why[:3]))
        scs = [sc for fld in MANAGED_FIELDS for sc, _c, _w in add[fld]]
        s.confidence = min(scs) if scs else 0.0
        # weitere Ideen unter der Schwelle (nur zur Info)
        ideas = sorted(((sc, t) for t, (sc, _w) in combined.items()
                        if 0.25 <= sc < self.threshold), reverse=True)[:4]
        if ideas:
            s.reasons.setdefault("ideen", []).extend(
                f"{cat.label(*t.split(':', 1))} {int(sc * 100)} %" for sc, t in ideas)
        return s

    def _combine(self, track, s, feats, prefixes) -> dict:
        learned = {t: v for t, v in self.learner.learned_scores(feats).items() if t.startswith(prefixes)}
        rules = {t: v for t, v in self._keyword_rules(track, s.new["genre"]).items() if t.startswith(prefixes)}
        # Jahrzehnt-Regel
        if "comment:" in prefixes:
            y = _year_of(s.new["year"])
            if y:
                er, ss = self.catalog.decade_tokens()
                key2, key4 = f"{y % 100 // 10 * 10:02d}", str(y // 10 * 10)
                remix = self.learner.is_remix(track)
                s_code = (ss.get(key4) or ss.get(key2)) if remix else None
                code = s_code or er.get(key4) or er.get(key2)
                if code:
                    why = f"Jahr {y}" + (" + Remix" if s_code else "")
                    rules.setdefault("comment:" + code, []).append((RULE_WEIGHT["decade"], why))
        # Clean / Explicit aus Apple-Daten
        if "comment:" in prefixes and s.explicitness:
            ex = set(s.explicitness)
            title = norm(" ".join((track.get("title"), track.get("subtitle"), os.path.basename(track.path))))
            says_clean = any(f" {k} " in f" {title} " for k in ("clean", "radio edit", "radio version"))
            code = None
            if says_clean and "cleaned" in ex:
                code, why = "CLEAN", "Apple: Clean-Fassung, Datei heißt Clean/Radio Edit"
            elif "explicit" in ex and not says_clean:
                code, why = "EXPLICIT", "Apple: Song ist als „explicit“ markiert"
            elif ex == {"cleaned"}:
                code, why = "CLEAN", "Apple: nur Clean-Fassung bekannt"
            if code and self.catalog.entry("comment", code):
                rules.setdefault("comment:" + code, []).append((0.9, why))
        out = {}
        for t in set(learned) | set(rules):
            prod, why = 1.0, []
            if t in learned:
                prod *= 1 - learned[t][0]
                why += ["gelernt: " + r for r in learned[t][1]]
            for w, r in rules.get(t, []):
                prod *= 1 - w
                why.append(r)
            out[t] = (1 - prod, why)
        return out
