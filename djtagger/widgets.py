"""Bausteine der Oberfläche: Tabellenmodell, Tag-Editor, Player, Vorlagen."""
from __future__ import annotations

import os
import re
from contextlib import contextmanager

from PySide6.QtCore import (Qt, QAbstractTableModel, QModelIndex, QSortFilterProxyModel, QUrl,
                            Signal, QTimer)
from PySide6.QtGui import QPixmap, QFont, QColor
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QPlainTextEdit, QComboBox,
    QPushButton, QLabel, QSlider, QGroupBox, QScrollArea, QListWidget, QListWidgetItem,
    QDialog, QDialogButtonBox, QMessageBox, QFileDialog, QCheckBox, QStyle, QSizePolicy,
)

from .tagio import FIELDS, FIELD_LABEL, FIELD_HELP, Track

SHORTCUT_HELP = """<b>Vorhören direkt im Programm</b> – funktioniert in der Songliste und in den Fenstern
Duplikate / Fehlende Tags / Online-Suche (nicht während du in ein Textfeld schreibst):<br><br>
<table cellspacing="4">
<tr><td><b>Leertaste</b></td><td>markierten Song vorhören / Pause</td></tr>
<tr><td><b>Strg+P</b></td><td>Play / Pause – klappt auch beim Tippen in Feldern</td></tr>
<tr><td><b>Enter</b> (Ziffernblock)</td><td>markierten Song von vorne abspielen</td></tr>
<tr><td><b>↑ / ↓</b></td><td>vorheriger / nächster Song (mit „Auto-Vorhören“ läuft er sofort)</td></tr>
<tr><td><b>Strg+↑ / Strg+↓</b></td><td>vorheriger / nächster Song und sofort abspielen</td></tr>
<tr><td><b>← / →</b></td><td>10 Sekunden zurück / vor</td></tr>
<tr><td><b>Umschalt+← / →</b></td><td>30 Sekunden zurück / vor</td></tr>
<tr><td><b>1 … 9</b></td><td>auf 10 % … 90 % des Songs springen (5 = Mitte)</td></tr>
<tr><td><b>0</b></td><td>an den Anfang springen</td></tr>
<tr><td><b>Esc</b></td><td>Stopp</td></tr>
<tr><td><b>+ / −</b></td><td>lauter / leiser</td></tr>
</table><br>
Auf dem Mac jeweils <b>Cmd</b> statt Strg. Vorlagen weiterhin mit Strg+1 … 9."""


# ---------------------------------------------------------------------------
# Spalten der Hauptliste
# ---------------------------------------------------------------------------
INFO_COLUMNS = {"file": "Datei", "bitrate": "Bitrate", "duration": "Dauer", "path": "Ordner"}
COLUMN_ORDER = ["file", "artist", "title", "subtitle", "album", "genre", "year", "bpm", "key",
                "comment", "grouping", "rating", "mood", "energy", "remixer", "label", "albumartist",
                "track", "disc", "composer", "isrc", "copyright", "lyrics", "bitrate", "duration", "path"]
COLUMN_LABEL = {**FIELD_LABEL, **INFO_COLUMNS}

DJ_GENRES = ["Pop", "Dance", "House", "Deep House", "Tech House", "Techno", "EDM", "Electro",
             "Hip-Hop", "R&B", "Rock", "Classic Rock", "Schlager", "Deutschpop", "Party",
             "Latin", "Reggaeton", "Soul", "Funk", "Disco", "80er", "90er", "2000er", "Charts",
             "Oldies", "Jazz", "Lounge", "Chillout", "Volksmusik", "Rap", "Dancehall", "Afrobeats"]


def resolve_template_value(value: str, track: Track) -> str:
    """{leer} löscht, {comment}/{genre}/... werden durch bisherigen Inhalt ersetzt."""
    if value.strip().lower() == "{leer}":
        return ""
    def rep(m):
        key = m.group(1).lower()
        return track.get(key)
    out = re.sub(r"\{([a-zA-Z]+)\}", rep, value)
    return re.sub(r"\s{2,}", " ", out).strip()


class TrackModel(QAbstractTableModel):
    edited = Signal(object, str, str)  # track, key, value

    def __init__(self):
        super().__init__()
        self.tracks: list[Track] = []
        self.playing_path = ""

    def set_playing(self, path):
        self.playing_path = path
        self.refresh()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.tracks)

    def columnCount(self, parent=QModelIndex()):
        return len(COLUMN_ORDER)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return COLUMN_LABEL[COLUMN_ORDER[section]]
        if orientation == Qt.Horizontal and role == Qt.ToolTipRole:
            return FIELD_HELP.get(COLUMN_ORDER[section], "")
        return None

    def _value(self, t: Track, key: str):
        if key == "file":
            return t.filename
        if key == "bitrate":
            return f"{t.bitrate}{' VBR' if t.vbr else ''}" if t.bitrate else ""
        if key == "duration":
            return t.duration_str()
        if key == "path":
            return os.path.dirname(t.path)
        if key == "rating":
            r = t.get("rating")
            return "★" * int(r) if r.isdigit() else r
        return t.get(key)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        t = self.tracks[index.row()]
        key = COLUMN_ORDER[index.column()]
        if role == Qt.DisplayRole:
            v = self._value(t, key)
            if key == "file" and t.path == self.playing_path:
                v = "▶ " + v
            return v.replace("\n", " ") if isinstance(v, str) else v
        if role == Qt.FontRole and t.path == self.playing_path:
            f = QFont(); f.setBold(True)
            return f
        if role == Qt.EditRole:
            return t.get(key)
        if role == Qt.UserRole:  # Sortierschlüssel
            if key == "bitrate":
                return t.bitrate
            if key == "duration":
                return t.length
            if key in ("bpm", "year", "rating", "track", "energy"):
                m = re.match(r"\d+(\.\d+)?", t.get(key))
                return float(m.group()) if m else -1.0
            return str(self._value(t, key)).lower()
        if role == Qt.ToolTipRole:
            tip = t.path
            if t.error:
                tip += f"\nFEHLER: {t.error}"
            return tip
        if role == Qt.ForegroundRole and t.error:
            return QColor("#d33")
        return None

    def flags(self, index):
        f = super().flags(index)
        if COLUMN_ORDER[index.column()] not in INFO_COLUMNS:
            f |= Qt.ItemIsEditable
        return f

    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.EditRole or not index.isValid():
            return False
        t = self.tracks[index.row()]
        key = COLUMN_ORDER[index.column()]
        if str(value) == t.get(key):
            return False
        self.edited.emit(t, key, str(value))
        return True

    def set_tracks(self, tracks):
        self.beginResetModel()
        self.tracks = tracks
        self.endResetModel()

    def refresh(self):
        if self.tracks:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.tracks) - 1, len(COLUMN_ORDER) - 1))


class TrackFilter(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.words: list[str] = []
        self.only_paths: set | None = None
        self.setSortRole(Qt.UserRole)

    def set_text(self, text: str):
        self.words = [w for w in text.lower().split() if w]
        self.invalidateFilter()

    def set_only(self, paths):
        self.only_paths = set(paths) if paths is not None else None
        self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        t = self.sourceModel().tracks[row]
        if self.only_paths is not None and t.path not in self.only_paths:
            return False
        if not self.words:
            return True
        hay = (t.path + " " + " ".join(t.tags.values())).lower()
        return all(w in hay for w in self.words)


# ---------------------------------------------------------------------------
# Tag-Editor
# ---------------------------------------------------------------------------
class TagEditor(QWidget):
    saveRequested = Signal(dict)
    coverRequested = Signal(object)     # bytes|None, mime
    templateRequested = Signal(dict)    # Felder für neue Vorlage
    pickerRequested = Signal()          # Kürzel-Auswahl öffnen

    DIFFERENT = "<verschiedene Werte>"

    def __init__(self):
        super().__init__()
        self.widgets: dict = {}
        self.dirty: set = set()
        self._loading = False
        self.tracks: list[Track] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.header = QLabel("Keine Datei ausgewählt")
        self.header.setWordWrap(True)
        f = self.header.font(); f.setBold(True); self.header.setFont(f)
        outer.addWidget(self.header)
        self.info = QLabel("")
        self.info.setStyleSheet("color: gray;")
        self.info.setWordWrap(True)
        outer.addWidget(self.info)

        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        inner = QWidget(); lay = QVBoxLayout(inner)
        groups = {}
        self.group_boxes = {}
        self.field_group = {}
        pick = QPushButton("🏷 Kürzel wählen …  (Strg+K)")
        pick.setToolTip("Album-Kürzel (+CH+RX+), Kommentar-Wörter und Label (#PRT) per Häkchen setzen")
        pick.setStyleSheet("font-weight:bold; padding:6px;")
        pick.clicked.connect(self.pickerRequested.emit)
        lay.addWidget(pick)
        for key, label, _frame, group, help_ in FIELDS:
            self.field_group[key] = group
            if group not in groups:
                box = QGroupBox({"Basis": "Basis-Tags", "DJ": "DJ-Tags", "Details": "Weitere Tags"}[group])
                form = QFormLayout(box)
                form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
                groups[group] = form
                self.group_boxes[group] = box
                lay.addWidget(box)
            if key in ("comment", "lyrics"):
                w = QPlainTextEdit(); w.setFixedHeight(54 if key == "comment" else 90)
                w.textChanged.connect(lambda k=key: self._mark(k))
            elif key == "genre":
                w = QComboBox(); w.setEditable(True); w.addItems(DJ_GENRES)
                w.setInsertPolicy(QComboBox.NoInsert)
                w.currentTextChanged.connect(lambda _t, k=key: self._mark(k))
            elif key == "rating":
                w = QComboBox(); w.addItems(["", "0", "1 ★", "2 ★★", "3 ★★★", "4 ★★★★", "5 ★★★★★"])
                w.currentIndexChanged.connect(lambda _i, k=key: self._mark(k))
            else:
                w = QLineEdit()
                w.textEdited.connect(lambda _t, k=key: self._mark(k))
            w.setToolTip(help_)
            self.widgets[key] = w
            groups[group].addRow(label + ":", w)
        self.forms = groups

        # Cover
        cover_box = QGroupBox("Cover")
        cl = QHBoxLayout(cover_box)
        self.cover = QLabel("kein Cover"); self.cover.setFixedSize(110, 110)
        self.cover.setAlignment(Qt.AlignCenter); self.cover.setStyleSheet("border:1px solid #888;")
        cl.addWidget(self.cover)
        cb = QVBoxLayout()
        b1 = QPushButton("Cover laden…"); b1.clicked.connect(self._load_cover)
        b2 = QPushButton("Cover entfernen"); b2.clicked.connect(lambda: self.coverRequested.emit((None, None)))
        cb.addWidget(b1); cb.addWidget(b2); cb.addStretch()
        cl.addLayout(cb); cl.addStretch()
        lay.addWidget(cover_box)
        lay.addStretch()
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        btns = QHBoxLayout()
        self.save_btn = QPushButton("Speichern  (Strg+S)")
        self.save_btn.setStyleSheet("font-weight:bold;")
        self.save_btn.clicked.connect(self._save)
        reset = QPushButton("Zurücksetzen"); reset.clicked.connect(lambda: self.load(self.tracks))
        tpl = QPushButton("Als Vorlage…"); tpl.clicked.connect(self._as_template)
        tpl.setToolTip("Aktuell eingetragene Werte als neue Vorlage speichern")
        btns.addWidget(self.save_btn); btns.addWidget(reset); btns.addWidget(tpl)
        outer.addLayout(btns)
        self.setEnabled(False)

    # -- Hilfen -------------------------------------------------------------
    def _get(self, key) -> str:
        w = self.widgets[key]
        if isinstance(w, QPlainTextEdit):
            return w.toPlainText()
        if key == "rating":
            i = w.currentIndex()
            return "" if i <= 0 else str(i - 1)
        if isinstance(w, QComboBox):
            return w.currentText()
        return w.text()

    def _set(self, key, value, placeholder=""):
        w = self.widgets[key]
        if isinstance(w, QPlainTextEdit):
            w.setPlainText(value); w.setPlaceholderText(placeholder)
        elif key == "rating":
            w.setCurrentIndex(int(value) + 1 if value.isdigit() and int(value) <= 5 else 0)
        elif isinstance(w, QComboBox):
            w.setEditText(value)
            if w.lineEdit():
                w.lineEdit().setPlaceholderText(placeholder)
        else:
            w.setText(value); w.setPlaceholderText(placeholder)

    def _mark(self, key):
        if self._loading:
            return
        self.dirty.add(key)
        self.widgets[key].setStyleSheet("background:#fff6c2; color:black;")

    def set_visible_fields(self, keys):
        """Nur die Felder der aktiven Ansicht zeigen."""
        keys = set(keys)
        for key, w in self.widgets.items():
            self.forms[self.field_group[key]].setRowVisible(w, key in keys)
        for g, box in self.group_boxes.items():
            box.setVisible(any(k in keys for k, gg in self.field_group.items() if gg == g))

    def set_genres(self, genres):
        w = self.widgets["genre"]
        cur = w.currentText()
        self._loading = True
        w.clear(); w.addItems(sorted(set(DJ_GENRES) | set(genres), key=str.lower))
        w.setEditText(cur)
        self._loading = False

    def load(self, tracks: list[Track], cover: tuple | None = None):
        self._loading = True
        self.tracks = tracks
        self.dirty.clear()
        self.setEnabled(bool(tracks))
        for key, w in self.widgets.items():
            w.setStyleSheet("")
            vals = {t.get(key) for t in tracks}
            if len(vals) == 1:
                self._set(key, vals.pop())
            elif not vals:
                self._set(key, "")
            else:
                self._set(key, "", self.DIFFERENT)
        if not tracks:
            self.header.setText("Keine Datei ausgewählt"); self.info.setText("")
        elif len(tracks) == 1:
            t = tracks[0]
            self.header.setText(t.filename)
            self.info.setText(f"{t.bitrate} kbit/s{' VBR' if t.vbr else ''} · {t.sample_rate/1000:.1f} kHz · "
                              f"{t.duration_str()} · {t.size/1048576:.1f} MB\n{os.path.dirname(t.path)}"
                              + (f"\nFEHLER: {t.error}" if t.error else ""))
        else:
            self.header.setText(f"{len(tracks)} Dateien ausgewählt")
            self.info.setText("Nur geänderte (gelb markierte) Felder werden in alle Dateien geschrieben.")
        if cover and cover[0]:
            pm = QPixmap(); pm.loadFromData(cover[0])
            self.cover.setPixmap(pm.scaled(108, 108, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.cover.setPixmap(QPixmap())
            self.cover.setText("kein Cover" if len(tracks) <= 1 else "–")
        self._loading = False

    def _save(self):
        if not self.dirty:
            return
        self.saveRequested.emit({k: self._get(k) for k in self.dirty})

    def _as_template(self):
        fields = {}
        for key in self.widgets:
            v = self._get(key)
            if v.strip() and (len(self.tracks) == 1 or key in self.dirty
                              or len({t.get(key) for t in self.tracks}) == 1):
                fields[key] = v
        self.templateRequested.emit(fields)

    def _load_cover(self):
        path, _ = QFileDialog.getOpenFileName(self, "Cover wählen", "", "Bilder (*.jpg *.jpeg *.png)")
        if path:
            with open(path, "rb") as f:
                data = f.read()
            mime = "image/png" if path.lower().endswith(".png") else "image/jpeg"
            self.coverRequested.emit((data, mime))


# ---------------------------------------------------------------------------
# Vorlagen
# ---------------------------------------------------------------------------
class TemplateDialog(QDialog):
    def __init__(self, parent, template: dict | None = None):
        super().__init__(parent)
        self.setWindowTitle("Vorlage bearbeiten")
        self.resize(460, 640)
        template = template or {"name": "", "fields": {}}
        lay = QVBoxLayout(self)
        hint = QLabel("Leere Felder bleiben beim Anwenden <b>unverändert</b>.<br>"
                      "<b>{leer}</b> löscht ein Feld. Platzhalter wie <b>{comment}</b>, <b>{genre}</b>, "
                      "<b>{grouping}</b> setzen den bisherigen Inhalt ein – z. B. Kommentar "
                      "„{comment} Hochzeit“ hängt „Hochzeit“ an.")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        form = QFormLayout()
        self.name = QLineEdit(template.get("name", ""))
        form.addRow("<b>Name der Vorlage:</b>", self.name)
        self.edits = {}
        for key, label, _f, _g, help_ in FIELDS:
            e = QLineEdit(template.get("fields", {}).get(key, ""))
            e.setToolTip(help_)
            if key == "rating":
                e.setPlaceholderText("0–5")
            self.edits[key] = e
            form.addRow(label + ":", e)
        box = QWidget(); box.setLayout(form)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(box)
        lay.addWidget(sc)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok); bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _ok(self):
        if not self.name.text().strip():
            QMessageBox.warning(self, "Name fehlt", "Bitte gib der Vorlage einen Namen.")
            return
        self.accept()

    def result_template(self):
        return {"name": self.name.text().strip(),
                "fields": {k: e.text() for k, e in self.edits.items() if e.text().strip()}}


class TemplatePanel(QWidget):
    applyRequested = Signal(dict)

    def __init__(self, store):
        super().__init__()
        self.store = store
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        info = QLabel("Vorlage auswählen und auf die markierten Songs anwenden "
                      "(Doppelklick oder Strg+1 … Strg+9).")
        info.setWordWrap(True)
        lay.addWidget(info)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _i: self.apply_current())
        lay.addWidget(self.list, 1)
        self.preview = QLabel(""); self.preview.setWordWrap(True)
        self.preview.setStyleSheet("color: gray;")
        self.list.currentRowChanged.connect(self._show_preview)
        lay.addWidget(self.preview)
        row1 = QHBoxLayout()
        apply_btn = QPushButton("Auf Auswahl anwenden"); apply_btn.setStyleSheet("font-weight:bold;")
        apply_btn.clicked.connect(self.apply_current)
        row1.addWidget(apply_btn)
        lay.addLayout(row1)
        row2 = QHBoxLayout()
        for text, fn in (("Neu", self.new), ("Bearbeiten", self.edit), ("Löschen", self.delete),
                         ("▲", lambda: self.move(-1)), ("▼", lambda: self.move(1))):
            b = QPushButton(text); b.clicked.connect(fn); row2.addWidget(b)
        lay.addLayout(row2)
        self.reload()

    def reload(self):
        row = self.list.currentRow()
        self.list.clear()
        for i, t in enumerate(self.store.templates):
            prefix = f"Strg+{i + 1}:  " if i < 9 else ""
            self.list.addItem(QListWidgetItem(prefix + t["name"]))
        if self.store.templates:
            self.list.setCurrentRow(max(0, min(row, len(self.store.templates) - 1)))

    def _show_preview(self, row):
        if 0 <= row < len(self.store.templates):
            f = self.store.templates[row]["fields"]
            self.preview.setText("<br>".join(f"<b>{FIELD_LABEL.get(k, k)}:</b> {v}" for k, v in f.items())
                                 or "(leer)")
        else:
            self.preview.setText("")

    def apply_current(self):
        self.apply_index(self.list.currentRow())

    def apply_index(self, i):
        if 0 <= i < len(self.store.templates):
            self.applyRequested.emit(self.store.templates[i])

    def new(self, fields=None):
        dlg = TemplateDialog(self, {"name": "", "fields": fields or {}})
        if dlg.exec():
            self.store.templates.append(dlg.result_template())
            self.store.save_templates(); self.reload()
            self.list.setCurrentRow(len(self.store.templates) - 1)

    def edit(self):
        i = self.list.currentRow()
        if 0 <= i < len(self.store.templates):
            dlg = TemplateDialog(self, self.store.templates[i])
            if dlg.exec():
                self.store.templates[i] = dlg.result_template()
                self.store.save_templates(); self.reload()

    def delete(self):
        i = self.list.currentRow()
        if 0 <= i < len(self.store.templates):
            if QMessageBox.question(self, "Löschen", f"Vorlage „{self.store.templates[i]['name']}“ löschen?") \
                    == QMessageBox.Yes:
                del self.store.templates[i]
                self.store.save_templates(); self.reload()

    def move(self, d):
        i = self.list.currentRow(); j = i + d
        t = self.store.templates
        if 0 <= i < len(t) and 0 <= j < len(t):
            t[i], t[j] = t[j], t[i]
            self.store.save_templates(); self.reload(); self.list.setCurrentRow(j)


# ---------------------------------------------------------------------------
# Player zum Vorhören
# ---------------------------------------------------------------------------
class PlayerBar(QWidget):
    trackChanged = Signal(str)   # Pfad des gerade geladenen Songs ("" = keiner)

    def __init__(self, store):
        super().__init__()
        self.store = store
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.audio.setVolume(store.settings.get("volume", 80) / 100)
        self.current = ""
        self._pending_pct = None
        self._dragging = False

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        st = self.style()
        self.play_btn = QPushButton(); self.play_btn.setIcon(st.standardIcon(QStyle.SP_MediaPlay))
        self.play_btn.setToolTip("Abspielen / Pause (Leertaste oder Strg+P)")
        self.play_btn.clicked.connect(self.toggle)
        stop = QPushButton(); stop.setIcon(st.standardIcon(QStyle.SP_MediaStop)); stop.clicked.connect(self.stop)
        stop.setToolTip("Stopp (Esc)")
        back = QPushButton("−10 s"); back.setToolTip("10 Sekunden zurück (←, mit Umschalt 30 s)"); back.clicked.connect(lambda: self.skip(-10000))
        fwd = QPushButton("+10 s"); fwd.setToolTip("10 Sekunden vor (→, mit Umschalt 30 s)"); fwd.clicked.connect(lambda: self.skip(10000))
        jump = QPushButton("Mitte"); jump.setToolTip("Zur Mitte des Songs springen (Taste 5)")
        jump.clicked.connect(lambda: self.player.setPosition(self.player.duration() // 2))
        for b in (self.play_btn, stop, back, fwd, jump):
            lay.addWidget(b)
        self.title = QLabel("–"); self.title.setMinimumWidth(180)
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay.addWidget(self.title, 2)
        self.slider = QSlider(Qt.Horizontal); self.slider.setRange(0, 0)
        self.slider.sliderPressed.connect(lambda: setattr(self, "_dragging", True))
        self.slider.sliderReleased.connect(self._seek)
        lay.addWidget(self.slider, 4)
        self.time = QLabel("0:00 / 0:00"); lay.addWidget(self.time)
        lay.addWidget(QLabel("🔊"))
        self.vol = QSlider(Qt.Horizontal); self.vol.setRange(0, 100); self.vol.setFixedWidth(90)
        self.vol.setValue(store.settings.get("volume", 80))
        self.vol.valueChanged.connect(self._volume)
        lay.addWidget(self.vol)
        self.autoplay = QCheckBox("Auto-Vorhören")
        self.autoplay.setToolTip("Beim Anklicken eines Songs sofort abspielen")
        self.autoplay.setChecked(store.settings.get("autoplay", False))
        self.autoplay.toggled.connect(lambda v: store.settings.__setitem__("autoplay", v))
        lay.addWidget(self.autoplay)
        keys = QPushButton("⌨ Tasten")
        keys.setToolTip("Alle Tastenkürzel zum Vorhören anzeigen")
        keys.clicked.connect(lambda: QMessageBox.information(self, "Tastenkürzel", SHORTCUT_HELP))
        lay.addWidget(keys)

        self.player.positionChanged.connect(self._pos)
        self.player.durationChanged.connect(self._dur)
        self.player.playbackStateChanged.connect(self._state)
        self.player.errorOccurred.connect(lambda _e, msg: self.title.setText("Fehler: " + msg))

    @staticmethod
    def _fmt(ms):
        s = int(ms / 1000); return f"{s // 60}:{s % 60:02d}"

    def play(self, track: Track, from_preview_point=True):
        self.current = track.path
        self.trackChanged.emit(track.path)
        self.title.setText(f"{track.get('artist') or ''} – {track.get('title') or track.filename}")
        pct = self.store.settings.get("preview_start", 30) if from_preview_point else 0
        self._pending_pct = pct / 100 if pct else None
        self.player.setSource(QUrl.fromLocalFile(track.path))
        self.player.play()

    def toggle(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        elif self.current:
            self.player.play()

    def stop(self):
        self.player.stop()

    def skip(self, ms):
        self.player.setPosition(max(0, self.player.position() + ms))

    def jump_percent(self, pct):
        """Springt auf x % des Songs (0 = Anfang) und spielt weiter."""
        if not self.current:
            return
        d = self.player.duration()
        if d > 0:
            self.player.setPosition(int(d * pct / 100))
        else:
            self._pending_pct = pct / 100 if pct else None
        if self.player.playbackState() != QMediaPlayer.PlayingState:
            self.player.play()

    def is_playing(self):
        return self.player.playbackState() == QMediaPlayer.PlayingState

    @contextmanager
    def released(self, paths):
        """Datei freigeben (Windows sperrt sonst die gerade gespielte Datei)."""
        paths = set(paths)
        moved = {}   # alter Pfad -> neuer Pfad (falls die Datei umbenannt wird)
        if self.current and self.current in paths:
            pos = self.player.position()
            was_playing = self.player.playbackState() == QMediaPlayer.PlayingState
            path = self.current
            self.player.stop()
            self.player.setSource(QUrl())
            try:
                yield moved
            finally:
                path = moved.get(path, path)
                if os.path.exists(path):
                    self.current = path
                    self.trackChanged.emit(path)
                    self._pending_pct = None
                    self.player.setSource(QUrl.fromLocalFile(path))
                    QTimer.singleShot(150, lambda: self.player.setPosition(pos))
                    if was_playing:
                        self.player.play()
                else:
                    self.current = ""
                    self.title.setText("–")
                    self.trackChanged.emit("")
        else:
            yield moved

    def _seek(self):
        self._dragging = False
        self.player.setPosition(self.slider.value())

    def _pos(self, p):
        d = self.player.duration()
        if self._pending_pct and d > 0:
            # Startpunkt erst setzen, wenn die Datei wirklich läuft (sonst ignoriert Qt den Sprung)
            pct, self._pending_pct = self._pending_pct, None
            self.player.setPosition(int(d * pct))
            return
        if not self._dragging:
            self.slider.setValue(p)
        self.time.setText(f"{self._fmt(p)} / {self._fmt(self.player.duration())}")

    def _dur(self, d):
        self.slider.setRange(0, d)

    def _state(self, s):
        icon = QStyle.SP_MediaPause if s == QMediaPlayer.PlayingState else QStyle.SP_MediaPlay
        self.play_btn.setIcon(self.style().standardIcon(icon))

    def _volume(self, v):
        self.audio.setVolume(v / 100)
        self.store.settings["volume"] = v
