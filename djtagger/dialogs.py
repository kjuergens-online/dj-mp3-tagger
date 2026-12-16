"""Dialoge: Duplikate, Unvollständige Tags, Online-Suche, Einstellungen."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont, QColor, QBrush
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QPushButton, QCheckBox, QSpinBox,
    QTreeWidget, QTreeWidgetItem, QTableWidget, QTableWidgetItem, QHeaderView, QRadioButton,
    QProgressBar, QLineEdit, QComboBox, QPlainTextEdit, QFileDialog, QDialogButtonBox, QMessageBox,
    QGroupBox, QAbstractItemView,
)

from .dupes import find_duplicates, find_incomplete, quality_text
from .lookup import lookup_track
from .tagio import FIELD_LABEL


def _size(n):
    return f"{n / 1048576:.1f} MB"


# ---------------------------------------------------------------------------
class DuplicatesDialog(QDialog):
    def __init__(self, main, tracks):
        super().__init__(main)
        self.main = main
        self.tracks = tracks
        self.setWindowTitle("Duplikate finden")
        self.resize(1150, 650)
        s = main.store.settings
        lay = QVBoxLayout(self)

        opts = QHBoxLayout()
        opts.addWidget(QLabel("Gleiche Länge (± Sekunden):"))
        self.tol = QSpinBox(); self.tol.setRange(0, 60); self.tol.setValue(int(s.get("duration_tol", 5)))
        self.tol.setToolTip("0 = Länge egal. Mit Toleranz werden z. B. Radio Edit und Extended Mix NICHT verwechselt.")
        opts.addWidget(self.tol)
        self.ignore_mix = QCheckBox("Mix-Versionen gleich behandeln (Extended / Radio Edit / Remix)")
        self.ignore_mix.setChecked(bool(s.get("ignore_mix", False)))
        opts.addWidget(self.ignore_mix)
        go = QPushButton("Suchen"); go.clicked.connect(self.search)
        opts.addWidget(go); opts.addStretch()
        lay.addLayout(opts)

        lay.addWidget(QLabel("Erkannt wird über Interpret + Titel (ohne Groß-/Kleinschreibung, „feat.“, "
                             "„Original Mix“). Die beste Datei (Bitrate → Samplerate → Tags → Cover) ist "
                             "mit ★ markiert. <b>Angehakte</b> Dateien wandern in den Papierkorb. "
                             "Vorhören: Datei markieren + <b>Leertaste</b> (oder Doppelklick), Ziffern 1–9 springen im Song."))

        self.tree = QTreeWidget()
        self.tree.setColumnCount(8)
        self.tree.setHeaderLabels(["Papierkorb", "Datei", "Interpret", "Titel", "Qualität", "Dauer", "Größe", "Ordner"])
        self.tree.itemDoubleClicked.connect(self._play)
        self.tree.itemChanged.connect(lambda *_: self._count())
        h = self.tree.header()
        h.setSectionResizeMode(QHeaderView.Interactive)
        for i, w in enumerate((110, 260, 150, 200, 210, 55, 70, 300)):
            self.tree.setColumnWidth(i, w)
        lay.addWidget(self.tree, 1)

        bottom = QHBoxLayout()
        self.summary = QLabel("")
        bottom.addWidget(self.summary); bottom.addStretch()
        b_all = QPushButton("Alle schlechteren markieren"); b_all.clicked.connect(lambda: self._mark(True))
        b_none = QPushButton("Nichts markieren"); b_none.clicked.connect(lambda: self._mark(False))
        self.go_btn = QPushButton("Markierte in Papierkorb verschieben")
        self.go_btn.setStyleSheet("font-weight:bold;")
        self.go_btn.clicked.connect(self.execute)
        close = QPushButton("Schließen"); close.clicked.connect(self.accept)
        for b in (b_all, b_none, self.go_btn, close):
            bottom.addWidget(b)
        lay.addLayout(bottom)
        self.search()

    def search(self):
        s = self.main.store.settings
        s["duration_tol"] = self.tol.value(); s["ignore_mix"] = self.ignore_mix.isChecked()
        groups = find_duplicates(self.tracks, self.tol.value(), self.ignore_mix.isChecked())
        self.tree.blockSignals(True)
        self.tree.clear()
        bold = QFont(); bold.setBold(True)
        for n, g in enumerate(groups, 1):
            best = g[0]
            parent = QTreeWidgetItem([f"Gruppe {n}", f"{best.get('artist')} – {best.get('title')}",
                                      "", "", f"{len(g)} Dateien"])
            parent.setFirstColumnSpanned(False)
            parent.setFont(1, bold)
            parent.setFlags(Qt.ItemIsEnabled)
            self.tree.addTopLevelItem(parent)
            for i, t in enumerate(g):
                it = QTreeWidgetItem(["" if i else "★ beste", t.filename, t.get("artist"), t.get("title"),
                                      quality_text(t), t.duration_str(), _size(t.size), os.path.dirname(t.path)])
                it.setData(0, Qt.UserRole, t)
                it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
                it.setCheckState(0, Qt.Checked if i else Qt.Unchecked)
                it.setToolTip(1, t.path)
                if i == 0:
                    for c in range(8):
                        it.setForeground(c, QBrush(QColor("#2a8a2a")))
                parent.addChild(it)
            parent.setExpanded(True)
        self.tree.blockSignals(False)
        self.groups = groups
        self._count()
        if not groups:
            self.summary.setText("Keine Duplikate gefunden. 🎉")

    def _children(self):
        for i in range(self.tree.topLevelItemCount()):
            p = self.tree.topLevelItem(i)
            for j in range(p.childCount()):
                yield p, p.child(j)

    def _mark(self, on):
        self.tree.blockSignals(True)
        for p, c in self._children():
            first = p.indexOfChild(c) == 0
            c.setCheckState(0, Qt.Checked if (on and not first) else Qt.Unchecked)
        self.tree.blockSignals(False)
        self._count()

    def _count(self):
        checked = [c for _p, c in self._children() if c.checkState(0) == Qt.Checked]
        size = sum(c.data(0, Qt.UserRole).size for c in checked)
        self.summary.setText(f"{len(self.groups)} Duplikat-Gruppen · {len(checked)} Dateien markieren "
                             f"({_size(size)})")

    def current_track(self):
        it = self.tree.currentItem()
        return it.data(0, Qt.UserRole) if it else None

    def _play(self, item, _col):
        t = item.data(0, Qt.UserRole)
        if t:
            self.main.player.play(t)

    def execute(self):
        # Sicherheit: nie alle Dateien einer Gruppe löschen
        for i in range(self.tree.topLevelItemCount()):
            p = self.tree.topLevelItem(i)
            if p.childCount() and all(p.child(j).checkState(0) == Qt.Checked for j in range(p.childCount())):
                QMessageBox.warning(self, "Achtung", f"In {p.text(0)} sind ALLE Dateien markiert. "
                                    "Mindestens eine muss bleiben.")
                return
        tracks = [c.data(0, Qt.UserRole) for _p, c in self._children() if c.checkState(0) == Qt.Checked]
        if not tracks:
            return
        if QMessageBox.question(self, "Papierkorb", f"{len(tracks)} Dateien in den Papierkorb-Ordner verschieben?\n\n"
                                f"{self.main.trash_dir()}") != QMessageBox.Yes:
            return
        self.main.move_to_trash(tracks, "Duplikat")
        self.tracks = list(self.main.model.tracks)
        self.search()


# ---------------------------------------------------------------------------
class IncompleteDialog(QDialog):
    CHECK_FIELDS = ["comment", "album", "genre", "year", "artist", "title", "bpm", "key", "grouping"]

    def __init__(self, main, tracks):
        super().__init__(main)
        self.main = main
        self.tracks = tracks
        self.setWindowTitle("Fehlende Tags prüfen")
        self.resize(1000, 620)
        lay = QVBoxLayout(self)
        box = QGroupBox("Welche Felder prüfen?")
        bl = QHBoxLayout(box)
        self.checks = {}
        for k in self.CHECK_FIELDS:
            c = QCheckBox(FIELD_LABEL[k]); c.setChecked(k in ("comment", "album", "genre"))
            self.checks[k] = c; bl.addWidget(c)
        lay.addWidget(box)
        mode = QHBoxLayout()
        self.any = QRadioButton("mindestens ein Feld leer"); self.any.setChecked(True)
        self.all = QRadioButton("alle gewählten Felder leer")
        go = QPushButton("Prüfen"); go.clicked.connect(self.search)
        mode.addWidget(self.any); mode.addWidget(self.all); mode.addWidget(go); mode.addStretch()
        lay.addLayout(mode)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Auswahl", "Datei", "Interpret", "Titel", "Fehlt"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.cellDoubleClicked.connect(lambda r, _c: self.main.player.play(self.rows[r][0]))
        lay.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        self.summary = QLabel(""); bottom.addWidget(self.summary); bottom.addStretch()
        for text, fn in (("Alle", lambda: self._mark(True)), ("Keine", lambda: self._mark(False)),
                         ("In Hauptliste anzeigen", self.show_in_main),
                         ("Genre/Jahr online ermitteln", self.lookup),
                         ("Markierte in Papierkorb", self.trash), ("Schließen", self.accept)):
            b = QPushButton(text); b.clicked.connect(fn); bottom.addWidget(b)
        lay.addLayout(bottom)
        self.rows = []
        self.search()

    def search(self):
        fields = [k for k, c in self.checks.items() if c.isChecked()]
        if not fields:
            return
        self.tracks = list(self.main.model.tracks)
        self.rows = find_incomplete(self.tracks, fields, "any" if self.any.isChecked() else "all")
        self.table.setRowCount(len(self.rows))
        for r, (t, empty) in enumerate(self.rows):
            chk = QTableWidgetItem(); chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            chk.setCheckState(Qt.Unchecked)
            self.table.setItem(r, 0, chk)
            for c, v in enumerate((t.filename, t.get("artist"), t.get("title"),
                                   ", ".join(FIELD_LABEL[e] for e in empty)), 1):
                self.table.setItem(r, c, QTableWidgetItem(v))
        self.summary.setText(f"{len(self.rows)} von {len(self.tracks)} Dateien betroffen")

    def current_track(self):
        r = self.table.currentRow()
        return self.rows[r][0] if 0 <= r < len(self.rows) else None

    def _checked(self):
        return [self.rows[r][0] for r in range(self.table.rowCount())
                if self.table.item(r, 0).checkState() == Qt.Checked]

    def _mark(self, on):
        for r in range(self.table.rowCount()):
            self.table.item(r, 0).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def show_in_main(self):
        sel = self._checked() or [t for t, _e in self.rows]
        self.main.show_only([t.path for t in sel], f"{len(sel)} Dateien mit fehlenden Tags")
        self.accept()

    def lookup(self):
        sel = self._checked() or [t for t, _e in self.rows]
        if sel:
            LookupDialog(self.main, sel).exec()
            self.search()

    def trash(self):
        sel = self._checked()
        if not sel:
            QMessageBox.information(self, "Nichts markiert", "Bitte zuerst Dateien anhaken (oder „Alle“).")
            return
        if QMessageBox.question(self, "Papierkorb", f"{len(sel)} Dateien in den Papierkorb-Ordner verschieben?\n\n"
                                f"{self.main.trash_dir()}") == QMessageBox.Yes:
            self.main.move_to_trash(sel, "Tags fehlen")
            self.search()


# ---------------------------------------------------------------------------
class LookupWorker(QThread):
    progress = Signal(int, int, object, object)   # i, n, track, result

    def __init__(self, tracks, country, use_mb, genre_map):
        super().__init__()
        self.tracks, self.country, self.use_mb, self.genre_map = tracks, country, use_mb, genre_map
        self.cancel = False

    def run(self):
        n = len(self.tracks)
        for i, t in enumerate(self.tracks):
            if self.cancel:
                break
            try:
                res = lookup_track(t, self.country, self.use_mb, self.genre_map)
            except Exception as e:
                res = {"genre": "", "year": "", "source": f"Fehler: {e}", "match": ""}
            self.progress.emit(i + 1, n, t, res)


class LookupDialog(QDialog):
    def __init__(self, main, tracks):
        super().__init__(main)
        self.main = main
        s = main.store.settings
        self.setWindowTitle("Genre & Erscheinungsjahr online ermitteln")
        self.resize(1150, 620)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Quellen: iTunes/Apple Music (Genre) und MusicBrainz (Original-Erscheinungsjahr). "
                             "Vorschläge kannst du vor dem Speichern per Doppelklick ändern."))
        self.bar = QProgressBar(); lay.addWidget(self.bar)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(["Übernehmen", "Datei", "Interpret – Titel", "Genre bisher",
                                              "Genre NEU", "Jahr bisher", "Jahr NEU", "Quelle / Treffer"])
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.Stretch)
        for i, w in enumerate((85, 220, 240, 110, 130, 75, 75)):
            self.table.setColumnWidth(i, w)
        lay.addWidget(self.table, 1)
        bottom = QHBoxLayout()
        self.only_empty = QCheckBox("Nur leere Felder füllen (vorhandene Tags nicht überschreiben)")
        self.only_empty.setChecked(bool(s.get("lookup_only_empty", True)))
        bottom.addWidget(self.only_empty); bottom.addStretch()
        self.stop_btn = QPushButton("Stopp"); self.stop_btn.clicked.connect(self._stop)
        self.apply_btn = QPushButton("Markierte speichern"); self.apply_btn.setStyleSheet("font-weight:bold;")
        self.apply_btn.clicked.connect(self.apply)
        close = QPushButton("Schließen"); close.clicked.connect(self.reject)
        for b in (self.stop_btn, self.apply_btn, close):
            bottom.addWidget(b)
        lay.addLayout(bottom)
        self.rows = []
        self.worker = LookupWorker(tracks, s.get("itunes_country", "DE"), s.get("use_musicbrainz", True),
                                   main.store.genre_map())
        self.worker.progress.connect(self._result)
        self.worker.finished.connect(lambda: self.stop_btn.setEnabled(False))
        self.bar.setRange(0, len(tracks))
        self.worker.start()

    def _result(self, i, n, t, res):
        self.bar.setValue(i)
        self.bar.setFormat(f"{i} / {n}")
        if not res:
            res = {"genre": "", "year": "", "source": "nicht gefunden", "match": ""}
        r = self.table.rowCount()
        self.table.insertRow(r)
        found = bool(res.get("genre") or res.get("year"))
        chk = QTableWidgetItem(); chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
        chk.setCheckState(Qt.Checked if found else Qt.Unchecked)
        self.table.setItem(r, 0, chk)
        vals = [t.filename, f"{t.get('artist')} – {t.get('title')}", t.get("genre"), res.get("genre", ""),
                t.get("year"), res.get("year", ""), f"{res.get('source', '')}  {res.get('match', '')}".strip()]
        for c, v in enumerate(vals, 1):
            it = QTableWidgetItem(v)
            if c not in (4, 6):
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            else:
                it.setBackground(QBrush(QColor("#e8f5e9"))); it.setForeground(QBrush(QColor("black")))
            self.table.setItem(r, c, it)
        self.rows.append(t)

    def current_track(self):
        r = self.table.currentRow()
        return self.rows[r] if 0 <= r < len(self.rows) else None

    def _stop(self):
        self.worker.cancel = True

    def apply(self):
        only_empty = self.only_empty.isChecked()
        self.main.store.settings["lookup_only_empty"] = only_empty
        jobs = []
        for r, t in enumerate(self.rows):
            if self.table.item(r, 0).checkState() != Qt.Checked:
                continue
            changes = {}
            g, y = self.table.item(r, 4).text().strip(), self.table.item(r, 6).text().strip()
            if g and (not only_empty or not t.get("genre")):
                changes["genre"] = g
            if y and (not only_empty or not t.get("year")):
                changes["year"] = y
            if changes:
                jobs.append((t, changes))
        if not jobs:
            QMessageBox.information(self, "Nichts zu tun", "Keine neuen Werte zum Speichern.")
            return
        self.main.write_many(jobs)
        QMessageBox.information(self, "Fertig", f"{len(jobs)} Dateien aktualisiert.")
        self.accept()

    def done(self, r):
        self.worker.cancel = True
        self.worker.wait(15000)
        super().done(r)


# ---------------------------------------------------------------------------
class SettingsDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        s = main.store.settings
        self.setWindowTitle("Einstellungen")
        self.resize(700, 880)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        row = QHBoxLayout()
        self.trash = QLineEdit(s.get("trash_dir", ""))
        self.trash.setPlaceholderText("leer = Ordner „_Papierkorb“ im Musikordner")
        b = QPushButton("…"); b.clicked.connect(self._pick)
        row.addWidget(self.trash); row.addWidget(b)
        form.addRow("Papierkorb-Ordner:", row)
        self.id3 = QComboBox(); self.id3.addItems(["ID3v2.3 (empfohlen für Rekordbox/Serato/Windows)", "ID3v2.4"])
        self.id3.setCurrentIndex(0 if s.get("id3_version", 3) == 3 else 1)
        form.addRow("Tag-Version beim Speichern:", self.id3)
        self.country = QComboBox(); self.country.addItems(["DE", "AT", "CH", "US", "GB"])
        self.country.setEditable(True); self.country.setCurrentText(s.get("itunes_country", "DE"))
        form.addRow("iTunes-Land (Genre-Namen):", self.country)
        self.mb = QCheckBox("MusicBrainz für Original-Erscheinungsjahr nutzen (langsamer, 1 Song/Sek.)")
        self.mb.setChecked(bool(s.get("use_musicbrainz", True)))
        form.addRow("", self.mb)
        self.preview = QSpinBox(); self.preview.setRange(0, 90); self.preview.setSuffix(" %")
        self.preview.setValue(int(s.get("preview_start", 30)))
        form.addRow("Vorhören startet bei:", self.preview)
        lay.addLayout(form)

        save_box = QGroupBox("Beim Speichern")
        sf = QFormLayout(save_box)
        self.rename = QCheckBox("Datei umbenennen nach Muster")
        self.rename.setChecked(bool(s.get("rename_on_save", True)))
        self.pattern = QLineEdit(s.get("rename_pattern", "{artist} - {title}"))
        self.pattern.setToolTip("{artist} = Interpret, {title} = Titel. Ergebnis z. B. „Avicii - Levels.mp3“")
        rr = QHBoxLayout(); rr.addWidget(self.rename); rr.addWidget(self.pattern)
        sf.addRow(rr)
        self.cover_on = QCheckBox("Immer dieses Cover einbetten:")
        self.cover_on.setChecked(bool(s.get("cover_on_save", False)))
        self.cover_path = QLineEdit(s.get("cover_path", ""))
        self.cover_path.setPlaceholderText("Bild wählen (JPG oder PNG, z. B. dein Logo)")
        cb = QPushButton("…"); cb.clicked.connect(self._pick_cover)
        cr = QHBoxLayout(); cr.addWidget(self.cover_on); cr.addWidget(self.cover_path); cr.addWidget(cb)
        sf.addRow(cr)
        lay.addWidget(save_box)

        ser_box = QGroupBox("Serato DJ")
        sl = QFormLayout(ser_box)
        self.serato_sync = QCheckBox("Beim Umbenennen Serato-Datenbank und Crates automatisch anpassen")
        self.serato_sync.setChecked(bool(s.get("serato_sync", True)))
        sl.addRow(self.serato_sync)
        self.serato_dir = QLineEdit(s.get("serato_dir", ""))
        self.serato_dir.setPlaceholderText("leer = automatisch (Musik\\_Serato_ bzw. _Serato_ auf dem Laufwerk der Musik)")
        sb = QPushButton("…"); sb.clicked.connect(self._pick_serato)
        chk = QPushButton("Serato prüfen"); chk.clicked.connect(self._check_serato)
        chk.setToolTip("Zeigt, ob deine Serato-Bibliothek gefunden wird und deine Songs darin wiedererkannt werden. Ändert nichts.")
        sr = QHBoxLayout(); sr.addWidget(self.serato_dir); sr.addWidget(sb); sr.addWidget(chk)
        sl.addRow("_Serato_-Ordner:", sr)
        lay.addWidget(ser_box)

        upd_box = QGroupBox("Updates")
        ul = QFormLayout(upd_box)
        from .version import VERSION, UPDATE_REPO
        self.upd_repo = QLineEdit(s.get("update_repo", "") or UPDATE_REPO)
        self.upd_repo.setPlaceholderText("GitHub-Repository, z. B. kjuergens-online/dj-mp3-tagger")
        ul.addRow(f"Version {VERSION} – Update-Quelle:", self.upd_repo)
        self.upd_auto = QCheckBox("Beim Start automatisch nach Updates suchen")
        self.upd_auto.setChecked(bool(s.get("update_auto", True)))
        ul.addRow(self.upd_auto)
        lay.addWidget(upd_box)

        auto_box = QGroupBox("Auto-Tagging")
        af = QHBoxLayout(auto_box)
        af.addWidget(QLabel("Vorschlagen ab Sicherheit:"))
        self.thr = QSpinBox(); self.thr.setRange(20, 95); self.thr.setSuffix(" %")
        self.thr.setValue(int(s.get("suggest_threshold", 50)))
        af.addWidget(self.thr)
        b_cat = QPushButton("Kürzel-Katalog bearbeiten …"); b_cat.clicked.connect(self._catalog)
        b_reset = QPushButton("Gelerntes löschen"); b_reset.clicked.connect(self._reset_learning)
        af.addWidget(b_cat); af.addWidget(b_reset); af.addStretch()
        lay.addWidget(auto_box)
        lay.addWidget(QLabel("<b>Genre-Übersetzung</b> für die Online-Suche (eine Zeile pro Regel, "
                             "z. B. <i>Dance=House</i> oder <i>Hip-Hop/Rap=Hip-Hop</i>):"))
        self.gmap = QPlainTextEdit(s.get("genre_map", ""))
        self.gmap.setPlaceholderText("Dance=House\nHip-Hop/Rap=Hip-Hop\nAlternative=Rock\nSinger/Songwriter=Pop")
        lay.addWidget(self.gmap, 1)
        lay.addWidget(QLabel(f"Daten-Ordner (Vorlagen, Einstellungen):\n{main.store.dir}"))
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._save); bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _pick_cover(self):
        path, _ = QFileDialog.getOpenFileName(self, "Standard-Cover wählen", "", "Bilder (*.jpg *.jpeg *.png)")
        if path:
            self.cover_path.setText(path); self.cover_on.setChecked(True)

    def _pick_serato(self):
        d = QFileDialog.getExistingDirectory(self, "_Serato_-Ordner wählen")
        if d:
            self.serato_dir.setText(d)

    def _check_serato(self):
        from . import serato
        paths = [t.path for t in self.main.model.tracks]
        if not paths:
            QMessageBox.information(self, "Serato prüfen", "Bitte zuerst deinen Musikordner öffnen.")
            return
        self.setCursor(Qt.WaitCursor)
        try:
            text = serato.diagnose(paths, self.serato_dir.text().strip())
        finally:
            self.unsetCursor()
        QMessageBox.information(self, "Serato prüfen", text)

    def _catalog(self):
        from .autotag_ui import CatalogDialog
        CatalogDialog(self, self.main.catalog).exec()

    def _reset_learning(self):
        if QMessageBox.question(self, "Gelerntes löschen",
                                f"Alles Gelernte ({self.main.learner.size} Songs) löschen?\n"
                                "Beim nächsten Einlesen lernt das Programm wieder aus deinen getaggten Songs.") \
                == QMessageBox.Yes:
            self.main.learner.reset()

    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "Papierkorb-Ordner wählen")
        if d:
            self.trash.setText(d)

    def _save(self):
        s = self.main.store.settings
        s["trash_dir"] = self.trash.text().strip()
        s["id3_version"] = 3 if self.id3.currentIndex() == 0 else 4
        s["itunes_country"] = self.country.currentText().strip().upper() or "DE"
        s["use_musicbrainz"] = self.mb.isChecked()
        s["preview_start"] = self.preview.value()
        s["genre_map"] = self.gmap.toPlainText()
        s["rename_on_save"] = self.rename.isChecked()
        s["rename_pattern"] = self.pattern.text().strip() or "{artist} - {title}"
        s["cover_on_save"] = self.cover_on.isChecked() and bool(self.cover_path.text().strip())
        s["cover_path"] = self.cover_path.text().strip()
        s["suggest_threshold"] = self.thr.value()
        s["serato_sync"] = self.serato_sync.isChecked()
        s["update_repo"] = self.upd_repo.text().strip()
        s["update_auto"] = self.upd_auto.isChecked()
        s["serato_dir"] = self.serato_dir.text().strip()
        self.main.store.save_settings()
        self.accept()
