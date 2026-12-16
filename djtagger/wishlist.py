"""Wunschliste (z. B. vom Brautpaar) mit der eigenen Sammlung abgleichen."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QPlainTextEdit, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QComboBox, QFileDialog, QInputDialog,
    QMessageBox, QSplitter, QWidget,
)

from .dupes import norm, norm_artist, norm_title

_SEPARATORS = re.compile(r"\s+[-–—|]\s+|\s+by\s+|\s+von\s+|\t|;", re.I)
_LEAD = re.compile(r"^\s*(\d{1,3}\s*[.):-]\s*|[-•*·]\s*)")

STATUS = {"ok": ("✓ vorhanden", "#d7f5d7"), "version": ("≈ nur andere Version", "#fff1c2"),
          "unsure": ("? unsicher", "#ffe2c2"), "missing": ("✗ fehlt", "#f8d0d0")}


def parse_line(line: str):
    """-> (teil_a, teil_b) – Reihenfolge Interpret/Titel noch unbekannt."""
    line = _LEAD.sub("", line.strip())
    if not line or line.startswith("#"):
        return None
    if "open.spotify.com" in line or "music.apple.com" in line:
        return ("", line)  # Link – kann nicht aufgelöst werden
    parts = [p.strip(" \"'") for p in _SEPARATORS.split(line, maxsplit=1)]
    if len(parts) == 2 and parts[0] and parts[1]:
        return parts[0], parts[1]
    if "," in line:
        a, b = line.split(",", 1)
        return a.strip(), b.strip()
    return "", line.strip(" \"'")


def _sim(a, b):
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        return 0.88 if min(len(a), len(b)) > 3 else 0.6
    return SequenceMatcher(None, a, b).ratio()


class Matcher:
    def __init__(self, tracks, is_remix):
        self.tracks = tracks
        self.is_remix = is_remix
        self.index: dict[str, list] = {}
        self.data = []
        for i, t in enumerate(tracks):
            artist = t.get("artist")
            title = t.get("title")
            if not title:
                from .dupes import artist_title_from_filename
                fa, title = artist_title_from_filename(t.path)
                artist = artist or fa
            nt = norm_title(title, True)
            self.data.append((norm_artist(artist), nt, norm(artist)))
            for w in set(nt.split()):
                if len(w) >= 3:
                    self.index.setdefault(w, []).append(i)

    def match(self, a: str, b: str, limit=6):
        orientations = [(a, b), (b, a)] if a else [("", b)]
        scores = {}
        for artist, title in orientations:
            nt, na = norm_title(title, True), norm_artist(artist)
            cand = set()
            for w in nt.split():
                cand.update(self.index.get(w, []))
            if not cand and na:
                cand = {i for i, d in enumerate(self.data) if d[0] == na}
            for i in cand:
                ta, tt, tfull = self.data[i]
                st = _sim(nt, tt)
                if st < 0.6:
                    continue
                if na:
                    sa = max(_sim(na, ta), _sim(norm(artist), tfull))
                    sc = st * 0.6 + sa * 0.4
                else:
                    sc = st * 0.9
                if sc > scores.get(i, 0):
                    scores[i] = sc
        best = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:limit]
        return [(self.tracks[i], sc) for i, sc in best]

    def status(self, wish_text: str, matches) -> str:
        if not matches:
            return "missing"
        t, sc = matches[0]
        if sc < 0.72:
            return "missing"
        if sc < 0.85:
            return "unsure"
        wish_remix = bool(re.search(r"remix|rmx|edit|bootleg|mashup", wish_text, re.I))
        if self.is_remix(t) and not wish_remix:
            # gibt es unter den guten Treffern eine Original-Version?
            for t2, sc2 in matches:
                if sc2 >= 0.85 and not self.is_remix(t2):
                    return "ok"
            return "version"
        return "ok"


class WishlistDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("Wunschliste abgleichen")
        self.resize(1300, 760)
        lay = QVBoxLayout(self)
        split = QSplitter(Qt.Vertical)

        top = QWidget(); tl = QVBoxLayout(top); tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(QLabel("Wunschliste hier einfügen – <b>eine Zeile pro Song</b>, z. B. „Helene Fischer - Atemlos“ "
                            "oder „Atemlos – Helene Fischer“. Nummerierungen und Aufzählungszeichen werden ignoriert."))
        self.input = QPlainTextEdit()
        self.input.setPlaceholderText("1. Ed Sheeran - Perfect\n2. Atemlos durch die Nacht – Helene Fischer\n"
                                      "3. Mambo No. 5\n…")
        tl.addWidget(self.input)
        row = QHBoxLayout()
        b_file = QPushButton("Aus Datei laden …"); b_file.clicked.connect(self._load_file)
        b_go = QPushButton("Abgleichen"); b_go.setStyleSheet("font-weight:bold;"); b_go.clicked.connect(self.run)
        row.addWidget(b_file); row.addStretch(); row.addWidget(b_go)
        tl.addLayout(row)
        split.addWidget(top)

        bottom = QWidget(); bl = QVBoxLayout(bottom); bl.setContentsMargins(0, 0, 0, 0)
        self.summary = QLabel("")
        bl.addWidget(self.summary)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Wunsch", "Status", "Treffer in deiner Sammlung (Auswahl änderbar)",
                                              "Album", "Kommentar", "Label"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().hide()
        for i, w in enumerate((280, 150, 420, 110, 160, 70)):
            self.table.setColumnWidth(i, w)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        bl.addWidget(self.table, 1)
        btns = QHBoxLayout()
        bl.addWidget(QLabel("<b>Leertaste</b> = markierten Treffer vorhören."))
        for text, fn, bold in (("📋 Fehlende kopieren", self.copy_missing, False),
                               ("💾 Als Liste speichern (CSV)", self.save_csv, False),
                               ("🎵 Als M3U-Playlist speichern", self.save_m3u, False),
                               ("📦 Serato-Crate erstellen", self.make_crate, True),
                               ("Schließen", self.accept, False)):
            b = QPushButton(text); b.clicked.connect(fn)
            if bold:
                b.setStyleSheet("font-weight:bold;")
            btns.addWidget(b)
        bl.addLayout(btns)
        split.addWidget(bottom)
        split.setSizes([230, 530])
        lay.addWidget(split)
        self.rows = []   # (wunsch, status, matches, combo)

    # ------------------------------------------------------------------
    def current_track(self):
        r = self.table.currentRow()
        return self._chosen(r) if 0 <= r < len(self.rows) else None

    def _chosen(self, r):
        wish, status, matches, combo = self.rows[r]
        i = combo.currentIndex() if combo else -1
        return matches[i][0] if 0 <= i < len(matches) else None

    def _load_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Wunschliste laden", "", "Text/CSV (*.txt *.csv *.m3u *.m3u8);;Alle (*)")
        if path:
            for enc in ("utf-8-sig", "cp1252", "latin-1"):
                try:
                    with open(path, encoding=enc) as f:
                        text = f.read()
                    break
                except UnicodeDecodeError:
                    continue
            lines = [l for l in text.splitlines() if l.strip() and not l.startswith("#EXTM3U")]
            lines = [l.split(",", 1)[1] if l.startswith("#EXTINF") and "," in l else l for l in lines]
            lines = [l for l in lines if not l.lower().endswith((".mp3", ".m4a", ".wav", ".flac"))]
            self.input.setPlainText("\n".join(lines))

    def run(self):
        tracks = [t for t in self.main.model.tracks if not t.error]
        if not tracks:
            QMessageBox.information(self, "Keine Songs", "Bitte zuerst deinen Musikordner öffnen.")
            return
        matcher = Matcher(tracks, self.main.learner.is_remix)
        self.table.setRowCount(0)
        self.rows = []
        links = 0
        for line in self.input.toPlainText().splitlines():
            parsed = parse_line(line)
            if not parsed:
                continue
            if "spotify.com" in parsed[1] or "music.apple.com" in parsed[1]:
                links += 1
            a, b = parsed
            matches = matcher.match(a, b)
            status = matcher.status(line, matches)
            r = self.table.rowCount(); self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem(line.strip()))
            text, color = STATUS[status]
            st = QTableWidgetItem(text); st.setBackground(QBrush(QColor(color))); st.setForeground(QBrush(QColor("black")))
            self.table.setItem(r, 1, st)
            combo = None
            if matches and status != "missing":
                combo = QComboBox()
                for t, sc in matches:
                    combo.addItem(f"{int(sc * 100)} %  {t.get('artist')} – {t.get('title')}   [{t.filename}]")
                combo.addItem("— keinen nehmen —")
                combo.currentIndexChanged.connect(lambda _i, r=r: self._fill_tags(r))
                self.table.setCellWidget(r, 2, combo)
            else:
                self.table.setItem(r, 2, QTableWidgetItem(""))
            self.rows.append((line.strip(), status, matches, combo))
            self._fill_tags(r)
        counts = {k: sum(1 for _w, s, _m, _c in self.rows if s == k) for k in STATUS}
        self.summary.setText(f"<b>{len(self.rows)} Wünsche:</b> {counts['ok']} vorhanden · {counts['version']} nur andere "
                             f"Version · {counts['unsure']} unsicher · <b>{counts['missing']} fehlen</b>"
                             + (f"<br>⚠ {links} Streaming-Links können nicht gelesen werden – bitte als "
                                "„Interpret - Titel“ einfügen." if links else ""))

    def _fill_tags(self, r):
        t = self._chosen(r)
        for c, key in ((3, "album"), (4, "comment"), (5, "label")):
            self.table.setItem(r, c, QTableWidgetItem(t.get(key) if t else ""))

    def _chosen_tracks(self):
        out, seen = [], set()
        for r in range(len(self.rows)):
            t = self._chosen(r)
            if t and t.path not in seen:
                seen.add(t.path); out.append(t)
        return out

    def copy_missing(self):
        miss = [w for w, s, _m, _c in self.rows if s == "missing"]
        QGuiApplication.clipboard().setText("\n".join(miss))
        QMessageBox.information(self, "Kopiert", f"{len(miss)} fehlende Songs in die Zwischenablage kopiert.")

    def save_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "Abgleich speichern", "Wunschliste-Abgleich.csv", "CSV (*.csv)")
        if not path:
            return
        import csv
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Wunsch", "Status", "Interpret", "Titel", "Album", "Kommentar", "Label", "Datei"])
            for r, (wish, status, _m, _c) in enumerate(self.rows):
                t = self._chosen(r)
                w.writerow([wish, STATUS[status][0]] + ([t.get("artist"), t.get("title"), t.get("album"),
                                                          t.get("comment"), t.get("label"), t.path] if t else [""] * 6))

    def save_m3u(self):
        from .serato import write_m3u
        tracks = self._chosen_tracks()
        path, _ = QFileDialog.getSaveFileName(self, "Playlist speichern", "Wunschliste.m3u8", "M3U (*.m3u8 *.m3u)")
        if path and tracks:
            write_m3u(path, tracks)

    def make_crate(self):
        from . import serato
        tracks = self._chosen_tracks()
        if not tracks:
            QMessageBox.information(self, "Leer", "Es gibt keine gefundenen Songs für den Crate.")
            return
        name, ok = QInputDialog.getText(self, "Serato-Crate", "Name des Crates (erscheint unter „Wunschlisten“):",
                                        text="Hochzeit ")
        if not ok or not name.strip():
            return
        if serato.serato_running():
            QMessageBox.warning(self, "Serato ist geöffnet",
                                "Bitte Serato schließen – sonst übernimmt Serato den neuen Crate evtl. nicht.\n"
                                "Danach nochmal auf „Serato-Crate erstellen“ klicken.")
            return
        try:
            files = serato.write_crate(name.strip(), [t.path for t in tracks],
                                       legacy_override=self.main.store.settings.get("serato_dir", ""))
        except Exception as exc:
            QMessageBox.warning(self, "Fehler", f"Crate konnte nicht angelegt werden:\n{exc}")
            return
        QMessageBox.information(self, "Crate erstellt",
                                f"Crate „{name.strip()}“ mit {len(tracks)} Songs angelegt:\n\n" + "\n".join(files) +
                                "\n\nBeim nächsten Start von Serato erscheint er unter „Wunschlisten“.")
