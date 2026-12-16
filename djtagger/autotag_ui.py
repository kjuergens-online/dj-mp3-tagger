"""Oberfläche für Auto-Tagging, Kürzel-Auswahl, Kürzel-Katalog und eigene Ansichten."""
from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QCheckBox, QSpinBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QProgressBar, QGroupBox, QScrollArea, QWidget,
    QDialogButtonBox, QMessageBox, QAbstractItemView, QComboBox, QListWidget, QListWidgetItem,
    QInputDialog,
)

from .catalog import GROUPS, FIELD_OF_GROUP, MANAGED_FIELDS, default_entries
from .lookup import lookup_track

SUG_COLS = [("file", "Datei"), ("song", "Interpret – Titel"), ("album", "Album (Kürzel)"),
            ("comment", "Kommentar"), ("label", "Label"), ("genre", "Genre"), ("year", "Jahr"),
            ("conf", "Sicherheit")]
EDIT_COLS = {"album", "comment", "label", "genre", "year"}
FIELD_NAMES = {"album": "Album", "comment": "Kommentar", "label": "Label", "genre": "Genre", "year": "Jahr"}


# ---------------------------------------------------------------------------
class SuggestWorker(QThread):
    result = Signal(object)
    progress = Signal(int, int)

    def __init__(self, tracks, suggester, online, only_empty, country, use_mb, genre_map, explicit=False):
        super().__init__()
        self.explicit = explicit
        self.genre_year = True
        self.tracks, self.suggester = tracks, suggester
        self.online, self.only_empty = online, only_empty
        self.country, self.use_mb, self.genre_map = country, use_mb, genre_map
        self.cancel = False

    def run(self):
        n = len(self.tracks)
        for i, t in enumerate(self.tracks):
            if self.cancel:
                break
            online = None
            need = not self.only_empty or not t.get("genre") or not t.get("year") or self.explicit
            if self.online and need:
                try:
                    online = lookup_track(t, self.country, self.use_mb and self.genre_year, self.genre_map)
                except Exception:
                    online = None
                if online and not self.genre_year:   # nur Clean/Explicit gewünscht
                    online = {"explicitness": online.get("explicitness", []), "source": online.get("source", ""),
                              "match": online.get("match", "")}
            try:
                s = self.suggester.suggest(t, online, self.only_empty)
                self.result.emit(s)
            except Exception as exc:  # ein kaputter Song soll nicht alles stoppen
                print("Vorschlag-Fehler", t.path, exc)
            self.progress.emit(i + 1, n)


class SuggestDialog(QDialog):
    def __init__(self, main, tracks):
        super().__init__(main)
        self.main = main
        self.tracks = tracks
        self.rows = []          # Suggestion-Objekte, parallel zur Tabelle
        st = main.store.settings
        self.setWindowTitle("Auto-Tagging – Vorschläge")
        self.resize(1400, 720)
        lay = QVBoxLayout(self)

        info = QLabel(f"<b>{len(tracks)} Songs</b> werden analysiert. Gelernt aus <b>{main.learner.size}</b> "
                      "bereits getaggten Songs – je mehr du speicherst, desto besser werden die Vorschläge.<br>"
                      "Grün = neuer Vorschlag. Zellen per Doppelklick ändern, <b>K</b> öffnet die Kürzel-Auswahl, "
                      "<b>Leertaste</b> hört den Song vor. Maus über eine Zelle zeigt die Begründung.")
        info.setWordWrap(True)
        lay.addWidget(info)

        opts = QHBoxLayout()
        self.online = QCheckBox("Genre && Jahr online ermitteln")
        self.online.setChecked(st.get("suggest_online", True))
        self.only_empty = QCheckBox("Genre/Jahr nur füllen, wenn leer")
        self.only_empty.setChecked(st.get("lookup_only_empty", True))
        self.explicit = QCheckBox("Clean/Explicit prüfen (online)")
        self.explicit.setToolTip("Fragt bei Apple nach, ob es den Song als „explicit“ (Schimpfwörter) gibt.\n"
                                 "Ergebnis landet als CLEAN oder EXPLICIT im Kommentar.")
        self.explicit.setChecked(st.get("suggest_explicit", True))
        opts.addWidget(self.online); opts.addWidget(self.explicit); opts.addWidget(self.only_empty)
        opts.addWidget(QLabel("Vorschlagen ab Sicherheit:"))
        self.thr = QSpinBox(); self.thr.setRange(20, 95); self.thr.setSuffix(" %")
        self.thr.setValue(int(st.get("suggest_threshold", 50)))
        opts.addWidget(self.thr)
        self.start_btn = QPushButton("Neu analysieren"); self.start_btn.clicked.connect(self.start)
        opts.addWidget(self.start_btn); opts.addStretch()
        lay.addLayout(opts)
        self.bar = QProgressBar(); lay.addWidget(self.bar)

        self.table = QTableWidget(0, len(SUG_COLS))
        self.table.setHorizontalHeaderLabels([c[1] for c in SUG_COLS])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.table.verticalHeader().hide()
        for i, w in enumerate((230, 260, 150, 200, 90, 120, 60, 80)):
            self.table.setColumnWidth(i, w)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.itemChanged.connect(self._edited)
        lay.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        self.summary = QLabel(""); bottom.addWidget(self.summary); bottom.addStretch()
        for text, fn, bold in (("🏷 Kürzel wählen… (K)", self.pick, False),
                               ("✗ Ausgewählte verwerfen", self.discard, False),
                               ("✓ Ausgewählte speichern", self.save_selected, True),
                               ("✓✓ Alle speichern", self.save_all, True),
                               ("Schließen", self.reject, False)):
            b = QPushButton(text); b.clicked.connect(fn)
            if bold:
                b.setStyleSheet("font-weight:bold;")
            bottom.addWidget(b)
        lay.addLayout(bottom)
        self.worker = None
        self.start()

    # ------------------------------------------------------------------
    def current_track(self):
        r = self.table.currentRow()
        return self.rows[r].track if 0 <= r < len(self.rows) else None

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_K and e.modifiers() == Qt.NoModifier and \
                self.table.state() != QAbstractItemView.EditingState:
            self.pick(); return
        super().keyPressEvent(e)

    def start(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel = True; self.worker.wait()
        st = self.main.store.settings
        st["suggest_online"] = self.online.isChecked()
        st["suggest_explicit"] = self.explicit.isChecked()
        st["lookup_only_empty"] = self.only_empty.isChecked()
        st["suggest_threshold"] = self.thr.value()
        self.main.suggester.threshold = self.thr.value() / 100
        self.rows.clear(); self.table.setRowCount(0)
        self.skipped = 0
        self.bar.setRange(0, len(self.tracks)); self.bar.setValue(0)
        self.worker = SuggestWorker(self.tracks, self.main.suggester,
                                    self.online.isChecked() or self.explicit.isChecked(),
                                    self.only_empty.isChecked(), st.get("itunes_country", "DE"),
                                    st.get("use_musicbrainz", True), self.main.store.genre_map(),
                                    explicit=self.explicit.isChecked())
        self.worker.genre_year = self.online.isChecked()
        self.worker.result.connect(self._add)
        self.worker.progress.connect(self._progress)
        self.worker.start()

    def _progress(self, i, n):
        self.bar.setValue(i); self.bar.setFormat(f"{i} / {n} analysiert")
        self._summary()

    def _summary(self):
        self.summary.setText(f"{len(self.rows)} Vorschläge offen · {self.skipped} Songs ohne neue Vorschläge")

    def _add(self, s):
        if not s.changed:
            self.skipped += 1
            return
        self.table.blockSignals(True)
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.rows.append(s)
        self._fill_row(r)
        self.table.blockSignals(False)

    def _fill_row(self, r):
        s = self.rows[r]
        t = s.track
        bold = QFont(); bold.setBold(True)
        for c, (key, _label) in enumerate(SUG_COLS):
            if key == "file":
                it = QTableWidgetItem(t.filename); it.setToolTip(t.path)
            elif key == "song":
                it = QTableWidgetItem(f"{t.get('artist')} – {t.get('title')}")
                ideas = s.reasons.get("ideen")
                if ideas:
                    it.setToolTip("Weitere Ideen (unter der Schwelle): " + ", ".join(ideas))
            elif key == "conf":
                it = QTableWidgetItem(f"{int(s.confidence * 100)} %" if s.confidence else "–")
            else:
                it = QTableWidgetItem(s.new[key])
                tip = [f"bisher: {s.old[key] or '(leer)'}"] + s.reasons.get(key, [])
                it.setToolTip("\n".join(tip))
                if s.new[key] != s.old[key]:
                    it.setBackground(QBrush(QColor("#d7f5d7"))); it.setForeground(QBrush(QColor("black")))
                    it.setFont(bold)
            if key not in EDIT_COLS:
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, c, it)

    def _edited(self, item):
        key = SUG_COLS[item.column()][0]
        if key in EDIT_COLS and 0 <= item.row() < len(self.rows):
            s = self.rows[item.row()]
            val = item.text().strip()
            if key == "album" and val:   # Schreibweise +A+B+ erzwingen
                codes, other = self.main.catalog.parse("album", val if "+" in val else "+" + val.replace(" ", "+") + "+")
                val = self.main.catalog.compose("album", codes, other)
            s.new[key] = val
            self.table.blockSignals(True); self._fill_row(item.row()); self.table.blockSignals(False)

    def _selected_rows(self):
        return sorted({i.row() for i in self.table.selectedIndexes()})

    def pick(self):
        r = self.table.currentRow()
        if not 0 <= r < len(self.rows):
            return
        s = self.rows[r]
        dlg = TagPickerDialog(self, self.main.catalog, [{f: s.new[f] for f in MANAGED_FIELDS}],
                              title=s.track.filename)
        if dlg.exec():
            s.new.update(dlg.results()[0])
            self.table.blockSignals(True); self._fill_row(r); self.table.blockSignals(False)

    def _remove(self, rows):
        for r in sorted(rows, reverse=True):
            self.table.removeRow(r)
            del self.rows[r]
        self._summary()

    def _save(self, rows):
        jobs, done = [], []
        for r in rows:
            s = self.rows[r]
            changes = {k: s.new[k] for k in s.new if s.new[k] != s.old[k]}
            if changes:
                jobs.append((s.track, changes))
            # Teile des Vorschlags, die du vor dem Speichern entfernt hast, gelten als verworfen
            dropped = [t for t in s.suggested
                       if t.split(":", 1)[1].lower() not in s.new[t.split(":", 1)[0]].lower()]
            if dropped:
                self.main.learner.reject(s.feats, dropped)
            done.append(r)
        if jobs:
            self.main.write_many(jobs)
        self._remove(done)

    def save_selected(self):
        rows = self._selected_rows()
        if rows:
            self._save(rows)

    def save_all(self):
        if not self.rows:
            return
        if QMessageBox.question(self, "Alle speichern", f"Alle {len(self.rows)} Vorschläge speichern?") \
                == QMessageBox.Yes:
            self._save(list(range(len(self.rows))))

    def discard(self):
        rows = self._selected_rows()
        for r in rows:
            s = self.rows[r]
            if s.suggested:
                self.main.learner.reject(s.feats, s.suggested)
        self.main.learner.save()
        self._remove(rows)

    def done(self, r):
        if self.worker:
            self.worker.cancel = True
            self.worker.wait(15000)
        self.main.learner.save()
        self.main.store.save_settings()
        super().done(r)


# ---------------------------------------------------------------------------
class TagPickerDialog(QDialog):
    """Kürzel per Häkchen wählen – für einen oder viele Songs (Teil-Häkchen = bleibt wie es ist)."""

    def __init__(self, parent, catalog, values: list[dict], title=""):
        super().__init__(parent)
        self.catalog, self.values = catalog, values
        self.setWindowTitle("Kürzel wählen" + (f" – {title}" if title else
                                               f" – {len(values)} Songs" if len(values) > 1 else ""))
        self.resize(1250, 780)
        lay = QVBoxLayout(self)
        if len(values) > 1:
            lay.addWidget(QLabel("■ = bei einem Teil der Songs gesetzt (bleibt unverändert, außer du klickst es an)."))
        self.boxes = {}
        inner = QWidget(); il = QVBoxLayout(inner)
        for g in GROUPS:
            entries = [e for e in catalog.entries if e["group"] == g]
            if not entries:
                continue
            box = QGroupBox(f"{g}  →  Feld {FIELD_NAMES[FIELD_OF_GROUP[g]]}")
            grid = QGridLayout(box)
            cols = 3 if len(entries) > 12 else 2
            fld = FIELD_OF_GROUP[g]
            for i, e in enumerate(entries):
                cb = QCheckBox(f"{catalog.label(fld, e['code'])}  {e['desc']}".replace("&", "&&"))
                cb.setToolTip(e["desc"])
                have = [e["code"].lower() in {c.lower() for c in catalog.parse(fld, v.get(fld, ""))[0]}
                        for v in values]
                if all(have):
                    cb.setCheckState(Qt.Checked)
                elif any(have):
                    cb.setTristate(True); cb.setCheckState(Qt.PartiallyChecked)
                cb.stateChanged.connect(self._preview)
                self.boxes[(fld, e["code"])] = cb
                grid.addWidget(cb, i // cols, i % cols)
            il.addWidget(box)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(inner)
        lay.addWidget(sc, 1)
        self.prev = QLabel(); self.prev.setStyleSheet("font-family: monospace; font-size: 13px;")
        lay.addWidget(self.prev)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._preview()

    def results(self) -> list[dict]:
        out = []
        for v in self.values:
            new = {}
            for fld in MANAGED_FIELDS:
                codes, other = self.catalog.parse(fld, v.get(fld, ""))
                low = {c.lower() for c in codes}
                for (f, code), cb in self.boxes.items():
                    if f != fld:
                        continue
                    st = cb.checkState()
                    if st == Qt.Checked and code.lower() not in low:
                        codes.append(code)
                    elif st == Qt.Unchecked and code.lower() in low:
                        codes = [c for c in codes if c.lower() != code.lower()]
                if fld == "album" and codes:
                    other = []
                new[fld] = self.catalog.compose(fld, codes, other)
            out.append(new)
        return out

    def _preview(self, *_):
        r = self.results()[0]
        self.prev.setText("Album: " + (r["album"] or "–") + "     Kommentar: " + (r["comment"] or "–")
                          + "     Label: " + (r["label"] or "–")
                          + ("   (Vorschau 1. Song)" if len(self.values) > 1 else ""))


# ---------------------------------------------------------------------------
class CatalogDialog(QDialog):
    COLS = ["Bereich", "Kürzel", "Beschreibung", "Stichwörter (Komma-getrennt)", "auch im Titel suchen"]

    def __init__(self, parent, catalog):
        super().__init__(parent)
        self.catalog = catalog
        self.setWindowTitle("Kürzel-Katalog bearbeiten")
        self.resize(1100, 700)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Hier pflegst du deine Kürzel. <b>Stichwörter</b> sind Starthilfen für die Vorschläge: "
                             "Sie werden im Genre und im Ordnernamen gesucht (bei Häkchen auch im Titel). "
                             "Album-Kürzel ohne + eintragen (z. B. CH)."))
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        for i, w in enumerate((130, 80, 320)):
            self.table.setColumnWidth(i, w)
        lay.addWidget(self.table, 1)
        for e in catalog.entries:
            self._add_row(e)
        row = QHBoxLayout()
        for text, fn in (("Zeile hinzufügen", lambda: self._add_row(None)), ("Zeile löschen", self._del),
                         ("Auf Standard aus „MP3 Übersicht“ zurücksetzen", self._reset)):
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._save); bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _add_row(self, e):
        e = e or {"group": "Musikrichtung", "code": "", "desc": "", "keywords": [], "title": False}
        r = self.table.rowCount(); self.table.insertRow(r)
        cb = QComboBox(); cb.addItems(GROUPS); cb.setCurrentText(e["group"])
        self.table.setCellWidget(r, 0, cb)
        self.table.setItem(r, 1, QTableWidgetItem(e["code"]))
        self.table.setItem(r, 2, QTableWidgetItem(e["desc"]))
        self.table.setItem(r, 3, QTableWidgetItem(", ".join(e.get("keywords", []))))
        chk = QTableWidgetItem(); chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
        chk.setCheckState(Qt.Checked if e.get("title") else Qt.Unchecked)
        self.table.setItem(r, 4, chk)
        if e is not None and not e["code"]:
            self.table.scrollToBottom(); self.table.setCurrentCell(r, 1)

    def _del(self):
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)

    def _reset(self):
        if QMessageBox.question(self, "Zurücksetzen", "Alle Kürzel auf den Stand der „MP3 Übersicht“ zurücksetzen?") \
                == QMessageBox.Yes:
            self.table.setRowCount(0)
            for e in default_entries():
                self._add_row(e)

    def _save(self):
        entries, seen = [], set()
        for r in range(self.table.rowCount()):
            g = self.table.cellWidget(r, 0).currentText()
            code = (self.table.item(r, 1).text() if self.table.item(r, 1) else "").strip().strip("+")
            if not code:
                continue
            fld = FIELD_OF_GROUP[g]
            if fld == "label" and not code.startswith("#"):
                code = "#" + code
            if (fld, code.lower()) in seen:
                QMessageBox.warning(self, "Doppelt", f"Das Kürzel {code} gibt es zweimal.")
                return
            seen.add((fld, code.lower()))
            entries.append({"group": g, "field": fld, "code": code,
                            "desc": self.table.item(r, 2).text().strip() if self.table.item(r, 2) else "",
                            "keywords": [k.strip() for k in (self.table.item(r, 3).text() if self.table.item(r, 3)
                                                             else "").split(",") if k.strip()],
                            "title": self.table.item(r, 4).checkState() == Qt.Checked})
        entries.sort(key=lambda e: GROUPS.index(e["group"]))
        self.catalog.entries = entries
        self.catalog.save()
        self.accept()


# ---------------------------------------------------------------------------
class ViewDialog(QDialog):
    """Eigene Ansichten: welche Tags (Spalten und Editor-Felder) eingeblendet werden – und in welcher Reihenfolge."""

    def __init__(self, main, column_order, column_label):
        super().__init__(main)
        self.main = main
        self.column_order, self.column_label = column_order, column_label
        st = main.store.settings
        self.views = {k: list(v) for k, v in st["views"].items()}
        self.setWindowTitle("Ansichten bearbeiten")
        self.resize(520, 680)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Ansicht:"))
        self.combo = QComboBox(); self.combo.addItems(list(self.views))
        self.combo.setCurrentText(st.get("active_view", next(iter(self.views))))
        self.combo.currentTextChanged.connect(self._load)
        top.addWidget(self.combo, 1)
        for text, fn in (("Neu…", self._new), ("Umbenennen…", self._rename), ("Löschen", self._delete)):
            b = QPushButton(text); b.clicked.connect(fn); top.addWidget(b)
        lay.addLayout(top)
        lay.addWidget(QLabel("Häkchen = wird angezeigt (Liste und Tag-Editor).\nReihenfolge per Ziehen mit der Maus."))
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        lay.addWidget(self.list, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._save); bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._current = None
        self._load(self.combo.currentText())

    def _store_current(self):
        if self._current is not None and self._current in self.views:
            keys = []
            for i in range(self.list.count()):
                it = self.list.item(i)
                if it.checkState() == Qt.Checked:
                    keys.append(it.data(Qt.UserRole))
            self.views[self._current] = keys

    def _load(self, name):
        self._store_current()
        self._current = name
        self.list.clear()
        shown = self.views.get(name, [])
        for k in shown + [k for k in self.column_order if k not in shown]:
            it = QListWidgetItem(self.column_label[k])
            it.setData(Qt.UserRole, k)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled)
            it.setCheckState(Qt.Checked if k in shown else Qt.Unchecked)
            self.list.addItem(it)

    def _new(self):
        name, ok = QInputDialog.getText(self, "Neue Ansicht", "Name der Ansicht:")
        if ok and name.strip() and name.strip() not in self.views:
            self._store_current()
            self.views[name.strip()] = list(self.views.get(self._current, []))
            self.combo.addItem(name.strip()); self.combo.setCurrentText(name.strip())

    def _rename(self):
        old = self.combo.currentText()
        name, ok = QInputDialog.getText(self, "Umbenennen", "Neuer Name:", text=old)
        if ok and name.strip() and name.strip() not in self.views:
            self._store_current()
            self.views = {(name.strip() if k == old else k): v for k, v in self.views.items()}
            self._current = name.strip()
            self.combo.blockSignals(True)
            self.combo.setItemText(self.combo.currentIndex(), name.strip())
            self.combo.blockSignals(False)

    def _delete(self):
        if len(self.views) <= 1:
            return
        name = self.combo.currentText()
        del self.views[name]
        self._current = None
        self.combo.removeItem(self.combo.currentIndex())

    def _save(self):
        self._store_current()
        st = self.main.store.settings
        st["views"] = self.views
        st["active_view"] = self.combo.currentText()
        self.main.store.save_settings()
        self.accept()
