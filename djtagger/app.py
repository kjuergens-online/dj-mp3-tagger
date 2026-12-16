"""Hauptfenster von DJ MP3 Tagger."""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import Qt, QThread, Signal, QEvent, QTimer, QUrl
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QTableView, QLineEdit,
    QTabWidget, QToolBar, QFileDialog, QMessageBox, QLabel, QPushButton, QProgressDialog, QMenu,
    QAbstractItemView, QPlainTextEdit, QTextEdit, QComboBox, QAbstractSpinBox,
)

from .tagio import (read_track, write_tags, write_cover, read_cover, scan_folder, Track,
                    target_filename, rename_track_file)
from .storage import Store, move_to_trash, restore_from_trash, APP_NAME
from .widgets import (TrackModel, TrackFilter, TagEditor, TemplatePanel, PlayerBar, COLUMN_ORDER,
                      COLUMN_LABEL, resolve_template_value)
from .dialogs import DuplicatesDialog, IncompleteDialog, LookupDialog, SettingsDialog
from .catalog import Catalog, MANAGED_FIELDS
from . import serato
from .wishlist import WishlistDialog
from .version import VERSION, UPDATE_REPO
from . import updater
from .autotag import Learner, Suggester
from .autotag_ui import SuggestDialog, TagPickerDialog, ViewDialog
import os.path as _osp



class ScanWorker(QThread):
    progress = Signal(int, int)
    done = Signal(list)

    def __init__(self, folders, files, exclude):
        super().__init__()
        self.folders, self.files, self.exclude = folders, files, exclude
        self.cancel = False

    def run(self):
        paths = list(self.files)
        for f in self.folders:
            paths.extend(scan_folder(f, self.exclude))
        out = []
        for i, p in enumerate(paths):
            if self.cancel:
                break
            out.append(read_track(p))
            if i % 25 == 0:
                self.progress.emit(i, len(paths))
        self.done.emit(out)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.store = Store()
        self.catalog = Catalog(_osp.join(self.store.dir, "kuerzel.json"))
        self.learner = Learner(self.store.dir, self.catalog)
        self.suggester = Suggester(self.catalog, self.learner,
                                   self.store.settings.get("suggest_threshold", 50) / 100)
        self.music_root = self.store.settings.get("last_folder", "")
        self.learner.root = self.music_root
        self.setWindowTitle(f"{APP_NAME} {VERSION}")
        self.resize(1500, 880)
        self.setAcceptDrops(True)

        self.model = TrackModel()
        self.model.edited.connect(self._inline_edit)
        self.proxy = TrackFilter(); self.proxy.setSourceModel(self.model)

        # --- Liste ---------------------------------------------------------
        left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(0, 0, 0, 0)
        sr = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("Suchen in Titel, Interpret, Genre, Kommentar, Ordner …  (Strg+F)")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.proxy.set_text)
        sr.addWidget(self.search)
        self.only_label = QLabel(""); self.only_label.setStyleSheet("color:#c60; font-weight:bold;")
        self.only_btn = QPushButton("Filter aufheben"); self.only_btn.clicked.connect(lambda: self.show_only(None))
        self.only_btn.hide()
        sr.addWidget(self.only_label); sr.addWidget(self.only_btn)
        ll.addLayout(sr)

        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditKeyPressed | QAbstractItemView.SelectedClicked)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setDefaultSectionSize(22)
        self.table.verticalHeader().hide()
        self.table.doubleClicked.connect(self._double_click)
        self.table.selectionModel().selectionChanged.connect(self._selection_changed)
        hh = self.table.horizontalHeader()
        hh.setSectionsMovable(True)
        hh.setContextMenuPolicy(Qt.CustomContextMenu)
        hh.customContextMenuRequested.connect(self._header_menu)
        widths = {"file": 260, "artist": 160, "title": 200, "album": 150, "genre": 100, "year": 50,
                  "bpm": 50, "key": 85, "comment": 200, "grouping": 110, "rating": 70, "bitrate": 70,
                  "duration": 50, "path": 250}
        for i, k in enumerate(COLUMN_ORDER):
            hh.resizeSection(i, widths.get(k, 110))
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._table_menu)
        ll.addWidget(self.table, 1)

        # --- rechte Seite -------------------------------------------------
        self.editor = TagEditor()
        self.editor.saveRequested.connect(self._save_editor)
        self.editor.coverRequested.connect(self._set_cover)
        self.editor.pickerRequested.connect(self.pick_codes)
        self.editor.templateRequested.connect(lambda f: (self.tabs.setCurrentIndex(1), self.templates.new(f)))
        self.templates = TemplatePanel(self.store)
        self.templates.applyRequested.connect(self.apply_template)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.editor, "Tags bearbeiten")
        self.tabs.addTab(self.templates, "Vorlagen")
        self.tabs.setMinimumWidth(380)

        split = QSplitter(); split.addWidget(left); split.addWidget(self.tabs)
        split.setStretchFactor(0, 3); split.setStretchFactor(1, 1)
        split.setSizes([1080, 420])

        self.player = PlayerBar(self.store)
        self.player.trackChanged.connect(self.model.set_playing)
        central = QWidget(); cl = QVBoxLayout(central); cl.setContentsMargins(6, 4, 6, 4)
        cl.addWidget(split, 1); cl.addWidget(self.player)
        self.setCentralWidget(central)

        self._build_toolbar()
        self._shortcuts()
        self.apply_view()
        if self.store.settings.get("update_auto", True) and self.update_repo():
            QTimer.singleShot(2500, lambda: self.check_updates(manual=False))
        self.statusBar().showMessage("Ordner mit MP3s öffnen oder Dateien/Ordner ins Fenster ziehen.")

    # ------------------------------------------------------------------
    def _build_toolbar(self):
        tb = QToolBar("Werkzeuge"); tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(tb)

        def act(text, fn, tip="", key=None):
            a = QAction(text, self); a.triggered.connect(fn); a.setToolTip(tip or text)
            if key:
                a.setShortcut(key)
            tb.addAction(a)
            return a

        act("📂 Ordner öffnen", self.open_folder, "Musikordner laden (inkl. Unterordner)", QKeySequence.Open)
        act("➕ Ordner dazu", self.add_folder, "Weiteren Ordner zur Liste hinzufügen")
        act("🔄 Neu laden", self.rescan, "Alle Ordner neu einlesen", QKeySequence("F5"))
        tb.addSeparator()
        act("👯 Duplikate", self.find_dupes, "Doppelte Songs finden, die schlechtere in den Papierkorb")
        act("❓ Fehlende Tags", self.find_incomplete, "Songs ohne Kommentar / Album / Genre finden")
        act("🌐 Genre && Jahr", self.lookup, "Genre und Erscheinungsjahr online suchen und eintragen")
        tb.addSeparator()
        act("🧠 Vorschläge", self.suggest,
            "Album-Kürzel, Kommentar, Label, Genre und Jahr automatisch vorschlagen – lernt mit", QKeySequence("Ctrl+T"))
        act("💍 Wunschliste", self.wishlist, "Wunschliste (z. B. vom Brautpaar) mit deiner Sammlung abgleichen")
        act("🏷 Kürzel", self.pick_codes, "Kürzel per Häkchen für die markierten Songs setzen")
        tb.addSeparator()
        act("🗑 Löschen", self.trash_selected, "Markierte Songs in den Papierkorb-Ordner verschieben")
        act("♻ Wiederherstellen", self.restore, "Alle Dateien aus dem Papierkorb-Ordner zurückholen")
        act("📁 Papierkorb", self.open_trash, "Papierkorb-Ordner öffnen")
        tb.addSeparator()
        tb.addWidget(QLabel("  Ansicht: "))
        self.view_combo = QComboBox()
        self.view_combo.setToolTip("Eigene Ansicht wählen: welche Tags eingeblendet werden")
        self.view_combo.currentTextChanged.connect(self._switch_view)
        tb.addWidget(self.view_combo)
        act("👁 Ansichten", self.edit_views, "Eigene Ansichten anlegen: welche Tags angezeigt werden")
        tb.addSeparator()
        act("⚙ Einstellungen", self.open_settings)
        act("⬆ Updates", lambda: self.check_updates(manual=True), "Nach einer neuen Programmversion suchen")
        act("ℹ Hilfe", self.help)

    def _shortcuts(self):
        QShortcut(QKeySequence.Save, self, activated=self.editor._save)
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.pick_codes)
        QShortcut(QKeySequence.Find, self, activated=lambda: (self.search.setFocus(), self.search.selectAll()))
        # Play/Pause, das überall funktioniert – auch beim Tippen und in den Dialogen
        pp = QShortcut(QKeySequence("Ctrl+P"), self, activated=self._space)
        pp.setContext(Qt.ApplicationShortcut)
        # alle übrigen Vorhör-Tasten laufen über den Ereignisfilter (keyfilter)
        QApplication.instance().installEventFilter(self)
        dl = QShortcut(QKeySequence.Delete, self.table, activated=self.trash_selected)
        dl.setContext(Qt.WidgetShortcut)
        if sys.platform == "darwin":  # Mac-Tastatur: Rückschritt-Taste
            bs = QShortcut(QKeySequence(Qt.Key_Backspace), self.table, activated=self.trash_selected)
            bs.setContext(Qt.WidgetShortcut)
        for i in range(9):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, activated=lambda i=i: self.templates.apply_index(i))
        QShortcut(QKeySequence("Ctrl+Right"), self, activated=lambda: self.player.skip(10000))
        QShortcut(QKeySequence("Ctrl+Left"), self, activated=lambda: self.player.skip(-10000))

    # ------------------------------------------------------------------ tastatur
    def _typing(self) -> bool:
        """True, wenn gerade in ein Textfeld geschrieben wird – dann Tasten nicht abfangen."""
        fw = QApplication.focusWidget()
        if isinstance(fw, (QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox)):
            return True
        if isinstance(fw, QComboBox) and fw.isEditable():
            return True
        view = fw if isinstance(fw, QAbstractItemView) else None
        return bool(view and view.state() == QAbstractItemView.EditingState)

    def _context_track(self):
        """Song, der im aktiven Fenster markiert ist (Hauptliste oder Dialog)."""
        win = QApplication.activeWindow()
        if win is not None and win is not self and hasattr(win, "current_track"):
            return win.current_track()
        sel = self.selected_tracks()
        return sel[0] if sel else None

    def eventFilter(self, obj, ev):
        if ev.type() != QEvent.KeyPress or self._typing():
            return False
        win = QApplication.activeWindow()
        in_dialog = win is not None and win is not self
        if in_dialog and not hasattr(win, "current_track"):
            return False
        key = ev.key()
        mods = ev.modifiers() & ~Qt.KeypadModifier
        p = self.player
        if mods == Qt.NoModifier:
            if key == Qt.Key_Space:
                self._space(); return True
            if key == Qt.Key_Enter:  # Enter auf dem Ziffernblock
                t = self._context_track()
                if t:
                    p.play(t, from_preview_point=False)
                return True
            if Qt.Key_1 <= key <= Qt.Key_9 and p.current:
                p.jump_percent((key - Qt.Key_0) * 10); return True
            if key == Qt.Key_0 and p.current:
                p.jump_percent(0); return True
            if key == Qt.Key_Left and p.current and not in_dialog:
                p.skip(-10000); return True
            if key == Qt.Key_Right and p.current and not in_dialog:
                p.skip(10000); return True
            if key == Qt.Key_Escape and not in_dialog:
                p.stop(); return True
            if key in (Qt.Key_Plus, Qt.Key_Minus):
                p.vol.setValue(p.vol.value() + (5 if key == Qt.Key_Plus else -5)); return True
        elif mods == Qt.ShiftModifier:
            if key == Qt.Key_Left and p.current:
                p.skip(-30000); return True
            if key == Qt.Key_Right and p.current:
                p.skip(30000); return True
            if key == Qt.Key_Plus:
                p.vol.setValue(p.vol.value() + 5); return True
        elif mods == Qt.ControlModifier and not in_dialog:
            if key in (Qt.Key_Down, Qt.Key_Up):
                self._step(1 if key == Qt.Key_Down else -1); return True
        return False

    def _step(self, d):
        """Nächsten / vorherigen Song markieren und sofort vorhören."""
        rows = self.proxy.rowCount()
        if not rows:
            return
        cur = self.table.currentIndex()
        r = 0 if not cur.isValid() else max(0, min(rows - 1, cur.row() + d))
        self.table.selectRow(r)
        self.table.scrollTo(self.proxy.index(r, 0))
        t = self.model.tracks[self.proxy.mapToSource(self.proxy.index(r, 0)).row()]
        if t.path != self.player.current or not self.player.is_playing():
            self.player.play(t)

    # ------------------------------------------------------------------ laden
    def open_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Musikordner öffnen", self.music_root or os.path.expanduser("~"))
        if d:
            self.music_root = d
            self.store.settings["last_folder"] = d
            self.store.settings["extra_folders"] = []
            self._scan([d], [], replace=True)

    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Ordner hinzufügen", self.music_root or os.path.expanduser("~"))
        if d:
            if not self.music_root:
                self.music_root = d
                self.store.settings["last_folder"] = d
            else:
                self.store.settings.setdefault("extra_folders", []).append(d)
            self._scan([d], [], replace=False)

    def rescan(self):
        folders = [f for f in [self.music_root] + self.store.settings.get("extra_folders", []) if f and os.path.isdir(f)]
        if folders:
            self._scan(folders, [], replace=True)

    def _scan(self, folders, files, replace):
        exclude = [self.trash_dir()]
        self.worker = ScanWorker(folders, files, exclude)
        dlg = QProgressDialog("MP3s werden eingelesen …", "Abbrechen", 0, 0, self)
        dlg.setWindowModality(Qt.WindowModal); dlg.setMinimumDuration(300)
        dlg.canceled.connect(lambda: setattr(self.worker, "cancel", True))
        self.worker.progress.connect(lambda i, n: (dlg.setMaximum(n), dlg.setValue(i),
                                                   dlg.setLabelText(f"MP3s werden eingelesen … {i} / {n}")))

        def finished(tracks):
            dlg.close()
            if replace:
                all_tracks = tracks
            else:
                known = {t.path for t in self.model.tracks}
                all_tracks = self.model.tracks + [t for t in tracks if t.path not in known]
            self.model.set_tracks(all_tracks)
            self.editor.set_genres({t.get("genre") for t in all_tracks if t.get("genre")})
            self.learner.root = self.music_root
            learned = sum(1 for t in all_tracks if not t.error and self.learner.observe(t))
            self.learner.save()
            errors = sum(1 for t in all_tracks if t.error)
            self.statusBar().showMessage(f"{len(all_tracks)} MP3s geladen · {learned} getaggte Songs gelernt" +
                                         (f" · {errors} defekte Dateien (rot)" if errors else ""))
            self.store.save_settings()

        self.worker.done.connect(finished)
        self.worker.start()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        folders, files = [], []
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if os.path.isdir(p):
                folders.append(p)
            elif p.lower().endswith(".mp3"):
                files.append(p)
        if not self.music_root and folders:
            self.music_root = folders[0]
            self.store.settings["last_folder"] = folders[0]
        if folders or files:
            self._scan(folders, files, replace=False)

    # ------------------------------------------------------------------ auswahl
    def selected_tracks(self) -> list[Track]:
        rows = self.table.selectionModel().selectedRows()
        return [self.model.tracks[self.proxy.mapToSource(r).row()] for r in rows]

    def _selection_changed(self, *_):
        tracks = self.selected_tracks()
        cover = read_cover(tracks[0].path) if len(tracks) == 1 else None
        self.editor.load(tracks, cover)
        if len(tracks) == 1 and self.player.autoplay.isChecked():
            self.player.play(tracks[0])

    def _double_click(self, index):
        key = COLUMN_ORDER[index.column()]
        t = self.model.tracks[self.proxy.mapToSource(index).row()]
        if key in ("file", "bitrate", "duration", "path"):
            self.player.play(t)
        else:
            self.table.edit(index)

    def _space(self):
        t = self._context_track()
        if t and t.path != self.player.current:
            self.player.play(t)
        else:
            self.player.toggle()

    def show_only(self, paths, label=""):
        self.proxy.set_only(paths)
        self.only_label.setText(label if paths is not None else "")
        self.only_btn.setVisible(paths is not None)

    # ------------------------------------------------------------------ schreiben
    def _save_cover(self):
        """Standard-Cover aus den Einstellungen (wird bei jedem Speichern eingebettet)."""
        st = self.store.settings
        path = st.get("cover_path", "")
        if not st.get("cover_on_save") or not path:
            return None
        try:
            with open(path, "rb") as f:
                return f.read(), ("image/png" if path.lower().endswith(".png") else "image/jpeg")
        except OSError:
            return None

    def write_many(self, jobs):
        """jobs: Liste von (Track, {key: wert}). Schreibt Tags, Standard-Cover, benennt um und lernt."""
        st = self.store.settings
        v = int(st.get("id3_version", 3))
        cover = self._save_cover()
        rename = st.get("rename_on_save", True)
        pattern = st.get("rename_pattern", "{artist} - {title}") or "{artist} - {title}"
        errors, renamed = [], 0
        if rename:
            state = self._serato_ready([(t, {**t.tags, **c}) for t, c in jobs], pattern)
            if state == "cancel":
                return
            rename = state == "ok"
        renames = []
        with self.player.released([t.path for t, _c in jobs]) as moved:
            for t, changes in jobs:
                try:
                    write_tags(t.path, changes, v, cover=cover)
                    fresh = read_track(t.path)
                    t.tags, t.has_cover, t.error = fresh.tags, fresh.has_cover, fresh.error
                    if rename:
                        name = target_filename(t, pattern)
                        if name and name != t.filename:
                            old = t.path
                            t.path = rename_track_file(old, name)
                            moved[old] = t.path
                            self.learner.rename(old, t.path)
                            renames.append((old, t.path))
                            renamed += 1
                    self.learner.observe(t)
                except Exception as exc:
                    errors.append(f"{t.filename}: {exc}")
        self.learner.save()
        serato_msg = self._serato_update(renames)
        self.model.refresh()
        self.editor.set_genres({t.get("genre") for t in self.model.tracks if t.get("genre")})
        self._selection_changed()
        if errors:
            QMessageBox.warning(self, "Fehler beim Speichern",
                                f"{len(errors)} Dateien konnten nicht gespeichert werden:\n\n" + "\n".join(errors[:20]))
        else:
            self.statusBar().showMessage(f"{len(jobs)} Dateien gespeichert" +
                                         (f", {renamed} umbenannt" if renamed else "") + serato_msg +
                                         (", Standard-Cover gesetzt" if cover else ""), 8000)

    def _save_editor(self, changes):
        tracks = self.editor.tracks
        if tracks and changes:
            self.write_many([(t, dict(changes)) for t in tracks])

    def _inline_edit(self, track, key, value):
        self.write_many([(track, {key: value})])

    def apply_template(self, template):
        tracks = self.selected_tracks()
        if not tracks:
            QMessageBox.information(self, "Keine Auswahl", "Bitte zuerst Songs in der Liste markieren.")
            return
        fields = template.get("fields", {})
        jobs = [(t, {k: resolve_template_value(v, t) for k, v in fields.items()}) for t in tracks]
        self.write_many(jobs)
        self.statusBar().showMessage(f"Vorlage „{template['name']}“ auf {len(tracks)} Songs angewendet", 6000)

    def _set_cover(self, payload):
        data, mime = payload
        tracks = self.editor.tracks
        if not tracks:
            return
        v = int(self.store.settings.get("id3_version", 3))
        with self.player.released([t.path for t in tracks]):
            for t in tracks:
                try:
                    write_cover(t.path, data, mime or "image/jpeg", v)
                    t.has_cover = bool(data)
                except Exception as exc:
                    QMessageBox.warning(self, "Fehler", f"{t.filename}: {exc}")
        self._selection_changed()

    # ------------------------------------------------------------------ papierkorb
    def trash_dir(self):
        return self.store.trash_dir(self.music_root)

    def move_to_trash(self, tracks, reason):
        trash = self.trash_dir()
        errors = []
        moved = set()
        with self.player.released([t.path for t in tracks]):
            for t in tracks:
                try:
                    move_to_trash(t.path, trash, self.music_root, reason)
                    moved.add(t.path)
                    self.learner.forget(t.path)
                except Exception as exc:
                    errors.append(f"{t.filename}: {exc}")
        self.model.set_tracks([t for t in self.model.tracks if t.path not in moved])
        self.learner.save()
        self.statusBar().showMessage(f"{len(moved)} Dateien in den Papierkorb verschoben: {trash}", 8000)
        if errors:
            QMessageBox.warning(self, "Fehler", "\n".join(errors[:20]))

    def trash_selected(self):
        tracks = self.selected_tracks()
        if tracks and QMessageBox.question(
                self, "Papierkorb", f"{len(tracks)} Songs in den Papierkorb-Ordner verschieben?\n\n{self.trash_dir()}") \
                == QMessageBox.Yes:
            self.move_to_trash(tracks, "manuell")

    def restore(self):
        trash = self.trash_dir()
        if QMessageBox.question(self, "Wiederherstellen",
                                f"Alle Dateien aus\n{trash}\nan ihren ursprünglichen Ort zurückverschieben?") \
                != QMessageBox.Yes:
            return
        ok, err = restore_from_trash(trash)
        QMessageBox.information(self, "Wiederherstellen", f"{ok} Dateien wiederhergestellt" +
                                (f", {err} Fehler" if err else "") + ".\nDie Liste wird neu eingelesen.")
        if ok:
            self.rescan()

    def open_trash(self):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        d = self.trash_dir()
        os.makedirs(d, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    # ------------------------------------------------------------------ werkzeuge
    def _need_tracks(self):
        if not self.model.tracks:
            QMessageBox.information(self, "Keine Songs", "Bitte zuerst einen Musikordner öffnen.")
            return False
        return True

    def find_dupes(self):
        if self._need_tracks():
            DuplicatesDialog(self, list(self.model.tracks)).exec()

    def find_incomplete(self):
        if self._need_tracks():
            IncompleteDialog(self, list(self.model.tracks)).exec()

    def lookup(self):
        if not self._need_tracks():
            return
        tracks = self.selected_tracks()
        if len(tracks) <= 1:
            missing = [t for t in self.model.tracks if not t.get("genre") or not t.get("year")]
            box = QMessageBox(self)
            box.setWindowTitle("Genre & Jahr ermitteln")
            box.setText(f"Für welche Songs soll gesucht werden?\n\n"
                        f"• Markierte Songs: {len(tracks)}\n• Songs ohne Genre oder Jahr: {len(missing)}")
            b_sel = box.addButton("Markierte", QMessageBox.AcceptRole) if tracks else None
            b_miss = box.addButton("Ohne Genre/Jahr", QMessageBox.AcceptRole)
            box.addButton("Abbrechen", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() == b_miss:
                tracks = missing
            elif not (b_sel and box.clickedButton() == b_sel):
                return
        if tracks:
            LookupDialog(self, tracks).exec()

    # ------------------------------------------------------------------ spalten / menüs
    def _view_keys(self):
        st = self.store.settings
        views = st.get("views") or {}
        return views.get(st.get("active_view"), next(iter(views.values()), COLUMN_ORDER))

    def apply_view(self):
        """Aktive Ansicht anwenden: Spalten (sichtbar + Reihenfolge) und Felder im Tag-Editor."""
        st = self.store.settings
        self.view_combo.blockSignals(True)
        self.view_combo.clear(); self.view_combo.addItems(list(st["views"]))
        if st.get("active_view") not in st["views"]:
            st["active_view"] = next(iter(st["views"]))
        self.view_combo.setCurrentText(st["active_view"])
        self.view_combo.blockSignals(False)
        keys = [k for k in self._view_keys() if k in COLUMN_ORDER]
        hh = self.table.horizontalHeader()
        for i, k in enumerate(COLUMN_ORDER):
            self.table.setColumnHidden(i, k not in keys)
        for visual, k in enumerate(keys):
            logical = COLUMN_ORDER.index(k)
            hh.moveSection(hh.visualIndex(logical), visual)
        self.editor.set_visible_fields(keys)

    def _switch_view(self, name):
        if name and name in self.store.settings["views"]:
            self.store.settings["active_view"] = name
            self.apply_view()
        if self.store.settings.get("update_auto", True) and self.update_repo():
            QTimer.singleShot(2500, lambda: self.check_updates(manual=False))

    def edit_views(self):
        if ViewDialog(self, COLUMN_ORDER, COLUMN_LABEL).exec():
            self.apply_view()
        if self.store.settings.get("update_auto", True) and self.update_repo():
            QTimer.singleShot(2500, lambda: self.check_updates(manual=False))

    def _header_menu(self, pos):
        menu = QMenu(self)
        shown = set(self._view_keys())
        menu.addAction(f"Ansicht „{self.store.settings['active_view']}“ – Spalten:").setEnabled(False)
        for k in COLUMN_ORDER:
            a = menu.addAction(COLUMN_LABEL[k]); a.setCheckable(True); a.setChecked(k in shown)
            a.toggled.connect(lambda on, k=k: self._toggle_col(k, on))
        menu.addSeparator()
        menu.addAction("Ansichten bearbeiten …", self.edit_views)
        menu.exec(self.table.horizontalHeader().mapToGlobal(pos))

    def _toggle_col(self, key, on):
        st = self.store.settings
        keys = list(self._view_keys())
        if on and key not in keys:
            keys.append(key)
        elif not on and key in keys:
            keys.remove(key)
        st["views"][st["active_view"]] = keys
        self.apply_view()
        if self.store.settings.get("update_auto", True) and self.update_repo():
            QTimer.singleShot(2500, lambda: self.check_updates(manual=False))

    # ------------------------------------------------------------------ Auto-Tagging
    def suggest(self):
        if not self._need_tracks():
            return
        tracks = self.selected_tracks()
        if len(tracks) <= 1:
            untagged = [t for t in self.model.tracks if not t.error and not self.catalog.codes_of(t)["album"]]
            box = QMessageBox(self)
            box.setWindowTitle("Vorschläge erstellen")
            box.setText(f"Für welche Songs sollen Vorschläge erstellt werden?\n\n"
                        f"• Markierte Songs: {len(tracks)}\n• Songs ohne Album-Kürzel: {len(untagged)}\n"
                        f"• Alle Songs: {len(self.model.tracks)}")
            b_sel = box.addButton("Markierte", QMessageBox.AcceptRole) if tracks else None
            b_un = box.addButton("Ohne Album-Kürzel", QMessageBox.AcceptRole)
            b_all = box.addButton("Alle", QMessageBox.AcceptRole)
            box.addButton("Abbrechen", QMessageBox.RejectRole)
            box.exec()
            c = box.clickedButton()
            if c == b_un:
                tracks = untagged
            elif c == b_all:
                tracks = list(self.model.tracks)
            elif not (b_sel and c == b_sel):
                return
        if tracks:
            SuggestDialog(self, tracks).exec()

    def pick_codes(self):
        tracks = self.selected_tracks()
        if not tracks:
            QMessageBox.information(self, "Keine Auswahl", "Bitte zuerst Songs in der Liste markieren.")
            return
        dlg = TagPickerDialog(self, self.catalog, [{f: t.get(f) for f in MANAGED_FIELDS} for t in tracks],
                              title=tracks[0].filename if len(tracks) == 1 else "")
        if dlg.exec():
            jobs = []
            for t, new in zip(tracks, dlg.results()):
                ch = {f: v for f, v in new.items() if v != t.get(f)}
                if ch:
                    jobs.append((t, ch))
            if jobs:
                self.write_many(jobs)

    def rename_files(self, tracks):
        pattern = self.store.settings.get("rename_pattern", "{artist} - {title}") or "{artist} - {title}"
        n, skipped = 0, 0
        if self._serato_ready([(t, t.tags) for t in tracks], pattern) != "ok":
            return
        renames = []
        with self.player.released([t.path for t in tracks]) as moved:
            for t in tracks:
                name = target_filename(t, pattern)
                if not name:
                    skipped += 1
                    continue
                if name != t.filename:
                    try:
                        old = t.path
                        t.path = rename_track_file(old, name)
                        moved[old] = t.path
                        self.learner.rename(old, t.path)
                        renames.append((old, t.path))
                        n += 1
                    except OSError as exc:
                        QMessageBox.warning(self, "Fehler", f"{t.filename}: {exc}")
        self.learner.save()
        serato_msg = self._serato_update(renames)
        self.model.refresh()
        self.statusBar().showMessage(f"{n} Dateien umbenannt" + serato_msg +
                                     (f", {skipped} ohne Interpret/Titel übersprungen" if skipped else ""), 8000)

    # ------------------------------------------------------------------ Serato
    def _serato_ready(self, items, pattern) -> str:
        """Vor dem Umbenennen: Serato muss geschlossen sein, sonst überschreibt es die Änderungen."""
        if not self.store.settings.get("serato_sync", True):
            return "ok"
        will = False
        for t, tags in items:
            probe = Track(path=t.path, tags=dict(tags))
            name = target_filename(probe, pattern)
            if name and name != t.filename:
                will = True
                break
        if not will:
            return "ok"
        while serato.serato_running():
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Warning)
            box.setWindowTitle("Serato ist geöffnet")
            box.setText("Serato DJ läuft gerade.\n\nDamit umbenannte Songs in Serato und in deinen Crates "
                        "nicht verloren gehen, bitte Serato schließen und dann „Erneut prüfen“ klicken.")
            b_retry = box.addButton("Erneut prüfen", QMessageBox.AcceptRole)
            b_skip = box.addButton("Speichern ohne Umbenennen", QMessageBox.DestructiveRole)
            box.addButton("Abbrechen", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() == b_retry:
                continue
            return "norename" if box.clickedButton() == b_skip else "cancel"
        return "ok"

    def _serato_update(self, renames) -> str:
        if not renames or not self.store.settings.get("serato_sync", True):
            return ""
        try:
            rep = serato.update_paths(renames, self.store.settings.get("serato_dir", ""))
        except Exception as exc:
            QMessageBox.warning(self, "Serato", f"Serato-Datenbank konnte nicht angepasst werden:\n{exc}")
            return ""
        if rep["errors"]:
            QMessageBox.warning(self, "Serato", "Einige Serato-Dateien konnten nicht angepasst werden:\n\n" +
                                "\n".join(rep["errors"][:10]) + "\n\nSicherung: Ordner „_DJ-MP3-Tagger-Sicherung“.")
        n = sum(rep["files"].values())
        return f", Serato: {n} Einträge in {len(rep['files'])} Dateien angepasst" if rep["files"] else \
            ", Serato: keine Einträge gefunden"

    # ------------------------------------------------------------------ Updates
    def update_repo(self):
        return (self.store.settings.get("update_repo") or UPDATE_REPO or "").strip().strip("/")

    def check_updates(self, manual=False):
        repo = self.update_repo()
        if not repo:
            if manual:
                QMessageBox.information(self, "Updates", f"Du hast Version {VERSION}.\n\nEs ist noch keine Update-Quelle "
                                        "eingetragen (Einstellungen → Updates → GitHub-Repository).")
            return
        self._upd_worker = updater.CheckWorker(repo)
        self._upd_worker.done.connect(lambda info, err: self._update_result(info, err, manual))
        self._upd_worker.start()
        if manual:
            self.statusBar().showMessage("Suche nach Updates …", 4000)

    def _update_result(self, info, err, manual):
        if err or not info:
            if manual:
                QMessageBox.warning(self, "Updates", f"Update-Prüfung fehlgeschlagen:\n{err or 'keine Antwort'}")
            return
        if not updater.is_newer(info["version"]):
            if manual:
                QMessageBox.information(self, "Updates", f"Du hast die aktuelle Version ({VERSION}).")
            return
        if not manual and self.store.settings.get("update_skip") == info["version"]:
            return
        dlg = updater.UpdateDialog(self, info)
        if not dlg.exec() and not manual:
            self.store.settings["update_skip"] = info["version"]   # nicht bei jedem Start erneut fragen
            self.store.save_settings()

    def prepare_for_update(self):
        self.player.stop()
        self.player.player.setSource(QUrl())
        self.learner.save()
        self.store.save_settings()

    def wishlist(self):
        if self._need_tracks():
            WishlistDialog(self).exec()

    def open_settings(self):
        if SettingsDialog(self).exec():
            self.suggester.threshold = self.store.settings.get("suggest_threshold", 50) / 100

    def _table_menu(self, pos):
        tracks = self.selected_tracks()
        if not tracks:
            return
        menu = QMenu(self)
        menu.addAction("▶ Vorhören", lambda: self.player.play(tracks[0]))
        menu.addAction("▶ Von Anfang an abspielen", lambda: self.player.play(tracks[0], False))
        menu.addSeparator()
        menu.addAction("🏷 Kürzel wählen …  (Strg+K)", self.pick_codes)
        menu.addAction("🧠 Vorschläge für Auswahl", lambda: SuggestDialog(self, tracks).exec())
        sub = menu.addMenu("Vorlage anwenden")
        for t in self.store.templates:
            sub.addAction(t["name"], lambda t=t: self.apply_template(t))
        menu.addAction("🌐 Genre && Jahr online ermitteln", lambda: LookupDialog(self, tracks).exec())
        menu.addSeparator()
        menu.addAction("✏ Umbenennen nach „Interpret - Titel“", lambda: self.rename_files(tracks))
        menu.addAction("Im Ordner zeigen", lambda: self._reveal(tracks[0].path))
        menu.addAction("🗑 In Papierkorb verschieben", self.trash_selected)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _reveal(self, path):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        import subprocess
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        elif sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    def help(self):
        QMessageBox.information(self, "Hilfe", HELP_TEXT)

    def closeEvent(self, e):
        self.store.save_settings()
        super().closeEvent(e)


HELP_TEXT = """<b>DJ MP3 Tagger – Kurzanleitung</b><br><br>
<b>Laden:</b> „Ordner öffnen“ oder Ordner/Dateien ins Fenster ziehen.<br>
<b>Vorhören direkt im Programm:</b> Song markieren und <b>Leertaste</b> drücken (oder Doppelklick auf den Dateinamen). Startet bei 30 % des Songs (änderbar in den Einstellungen). ↑/↓ nächster Song, ←/→ 10 s, Ziffern 1–9 springen auf 10–90 %, Esc stoppt. Alle Tasten: Button „⌨ Tasten“ unten rechts.<br>
<b>Tags ändern:</b> rechts im Editor (gelb = geändert, Strg+S speichert) – auch mehrere Songs auf einmal. Oder direkt in der Liste: Zelle markieren und F2 drücken bzw. nochmal klicken. Während du tippst, sind die Vorhör-Tasten aus – Play/Pause geht dann mit Strg+P.<br>
<b>Auto-Tagging (🧠 Vorschläge, Strg+T):</b> schlägt Album-Kürzel (+CH+RX+), Kommentar (90er, Discofox …), Label (#PRT …), Genre und Jahr vor. Speichern, verwerfen oder alle speichern. Das Programm lernt aus allen Songs, die deine Kürzel tragen, und aus verworfenen Vorschlägen.<br>
<b>Kürzel wählen (Strg+K):</b> Kürzel per Häkchen setzen – auch für viele Songs auf einmal.<br>
<b>Ansicht:</b> oben rechts eigene Ansichten wählen/anlegen – bestimmt, welche Tags in Liste und Editor zu sehen sind.<br>
<b>Beim Speichern</b> wird die Datei in „Interpret - Titel.mp3“ umbenannt und (falls eingestellt) immer dasselbe Cover eingebettet.<br>
<b>Wunschliste:</b> Liste vom Brautpaar einfügen → zeigt, was du hast, was fehlt und was nur als Remix da ist. Daraus direkt einen Serato-Crate oder eine M3U-Playlist erstellen.<br>
<b>Serato:</b> Beim Umbenennen werden Serato-Datenbank und Crates automatisch angepasst (Serato vorher schließen). Einstellungen → „Serato prüfen“ zeigt, ob alles gefunden wird.<br>
<b>Vorlagen:</b> Reiter „Vorlagen“. Leere Felder bleiben unverändert, {leer} löscht, {comment} setzt den alten Inhalt ein. Strg+1…9 wendet Vorlage 1…9 an.<br>
<b>Spalten:</b> Rechtsklick auf die Spaltenüberschrift blendet Spalten ein/aus.<br>
<b>Duplikate:</b> findet gleiche Songs, markiert die schlechtere Version, verschiebt sie in den Papierkorb.<br>
<b>Fehlende Tags:</b> findet Songs ohne Kommentar, Album, Genre … – anzeigen, online ergänzen oder in den Papierkorb.<br>
<b>Papierkorb:</b> Es wird nie endgültig gelöscht. Dateien landen im Ordner „_Papierkorb“ (mit Protokoll) und können wiederhergestellt werden.<br>
<b>Wichtig:</b> Nach dem Taggen in Rekordbox/Serato/Traktor die Tags neu einlesen lassen (z. B. Rekordbox: „Tag-Informationen neu laden“).
"""


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    w = MainWindow()
    w.show()
    if w.music_root and os.path.isdir(w.music_root):
        w.rescan()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
