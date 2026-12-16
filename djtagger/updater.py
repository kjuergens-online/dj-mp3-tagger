"""Updates direkt aus dem Programm: neue Version auf GitHub suchen, herunterladen, austauschen, neu starten.

Die Daten (Vorlagen, Kürzel-Katalog, Lernspeicher, Einstellungen) liegen im Ordner
„DJ-MP3-Tagger-Daten“ neben dem Programm und werden beim Update nicht angefasst.
"""
from __future__ import annotations

import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import urllib.request

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTextBrowser,
                               QProgressBar, QMessageBox, QApplication)

from .lookup import _SSL
from .version import VERSION

UA = {"User-Agent": "DJ-MP3-Tagger-Updater", "Accept": "application/vnd.github+json"}


def parse_version(v: str) -> tuple:
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - len(nums[:3]))


def is_newer(remote: str, local: str = VERSION) -> bool:
    return parse_version(remote) > parse_version(local)


def asset_keyword() -> tuple[str, str]:
    """Welche Release-Datei passt zu diesem Rechner? -> (Stichwort, Endung)"""
    if sys.platform.startswith("win"):
        return "Windows", ".exe"
    if sys.platform == "darwin":
        arm = platform.machine().lower() in ("arm64", "aarch64")
        return ("Mac-AppleSilicon" if arm else "Mac-Intel"), ".zip"
    return "Linux", ""


def latest_release(repo: str) -> dict | None:
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest", headers=UA)
    with urllib.request.urlopen(req, timeout=15, context=_SSL) as r:
        rel = json.loads(r.read().decode("utf-8"))
    key, ext = asset_keyword()
    assets = rel.get("assets", [])
    pick = lambda k: next((a for a in assets if k.lower() in a["name"].lower() and a["name"].lower().endswith(ext)), None)
    asset = pick(key)
    if asset is None and key == "Mac-AppleSilicon":
        asset = pick("Mac-Intel")   # läuft auf M1–M4 über Rosetta, bis die Apple-Silicon-Datei da ist
    return {"version": rel.get("tag_name", "").lstrip("vV"), "notes": rel.get("body") or "",
            "name": rel.get("name") or rel.get("tag_name", ""), "page": rel.get("html_url", ""),
            "url": asset["browser_download_url"] if asset else "", "size": asset["size"] if asset else 0,
            "asset": asset["name"] if asset else ""}


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_bundle() -> str:
    """Pfad der laufenden .exe bzw. .app"""
    exe = os.path.abspath(sys.executable)
    if sys.platform == "darwin" and ".app/Contents/MacOS" in exe:
        return exe.split(".app/Contents/MacOS")[0] + ".app"
    return exe


# ---------------------------------------------------------------------------
class CheckWorker(QThread):
    done = Signal(object, str)   # info | None, fehler

    def __init__(self, repo):
        super().__init__()
        self.repo = repo

    def run(self):
        try:
            self.done.emit(latest_release(self.repo), "")
        except Exception as exc:
            self.done.emit(None, str(exc))


class DownloadWorker(QThread):
    progress = Signal(int, int)
    done = Signal(str, str)      # pfad, fehler

    def __init__(self, url, target):
        super().__init__()
        self.url, self.target = url, target
        self.cancel = False

    def run(self):
        try:
            req = urllib.request.Request(self.url, headers={"User-Agent": UA["User-Agent"]})
            with urllib.request.urlopen(req, timeout=30, context=_SSL) as r, open(self.target, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                got = 0
                while not self.cancel:
                    chunk = r.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    self.progress.emit(got, total)
            if self.cancel:
                os.remove(self.target)
                self.done.emit("", "abgebrochen")
            else:
                self.done.emit(self.target, "")
        except Exception as exc:
            self.done.emit("", str(exc))


# ---------------------------------------------------------------------------
def install_and_restart(downloaded: str) -> None:
    """Tauscht das Programm nach dem Beenden aus und startet die neue Version."""
    pid = os.getpid()
    target = app_bundle()
    tmpdir = tempfile.mkdtemp(prefix="djtagger-update-")
    if sys.platform.startswith("win"):
        bat = os.path.join(tmpdir, "update.bat")
        with open(bat, "w", encoding="utf-8") as f:   # chcp 65001: Umlaute in Pfaden (z. B. „Müller“)
            f.write(f"""@echo off
chcp 65001 >nul
:warte
tasklist /FI "PID eq {pid}" 2>nul | find "{pid}" >nul
if not errorlevel 1 (
  timeout /t 1 /nobreak >nul
  goto warte
)
set /a versuche=0
:kopiere
copy /Y "{downloaded}" "{target}" >nul
if errorlevel 1 (
  set /a versuche+=1
  if %versuche% lss 20 (
    timeout /t 1 /nobreak >nul
    goto kopiere
  )
)
del "{downloaded}" >nul 2>&1
start "" "{target}"
(goto) 2>nul & del "%~f0"
""")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
        subprocess.Popen(["cmd", "/c", bat], creationflags=flags, close_fds=True)
    elif sys.platform == "darwin":
        sh = os.path.join(tmpdir, "update.sh")
        with open(sh, "w") as f:
            f.write(f"""#!/bin/bash
while kill -0 {pid} 2>/dev/null; do sleep 1; done
mkdir -p "{tmpdir}/neu"
ditto -x -k "{downloaded}" "{tmpdir}/neu"
NEW=$(find "{tmpdir}/neu" -maxdepth 2 -name "*.app" | head -n 1)
if [ -n "$NEW" ]; then
  rm -rf "{target}.alt"
  mv "{target}" "{target}.alt"
  mv "$NEW" "{target}" && rm -rf "{target}.alt" || mv "{target}.alt" "{target}"
  xattr -cr "{target}" 2>/dev/null
fi
open "{target}"
rm -rf "{tmpdir}"
""")
        os.chmod(sh, 0o755)
        subprocess.Popen(["/bin/bash", sh], start_new_session=True, close_fds=True)
    else:
        raise RuntimeError("Automatisches Ersetzen wird auf diesem System nicht unterstützt.")
    QApplication.instance().quit()


class UpdateDialog(QDialog):
    def __init__(self, parent, info: dict):
        super().__init__(parent)
        self.info = info
        self.setWindowTitle("Update verfügbar")
        self.resize(560, 460)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"<h3>Neue Version {info['version']} ist da</h3>"
                             f"Du hast Version {VERSION}. Deine Vorlagen, Kürzel und das Gelernte bleiben erhalten."))
        notes = QTextBrowser(); notes.setOpenExternalLinks(True)
        notes.setMarkdown(info["notes"] or "_Keine Beschreibung._")
        lay.addWidget(QLabel("<b>Was ist neu:</b>")); lay.addWidget(notes, 1)
        self.bar = QProgressBar(); self.bar.hide(); lay.addWidget(self.bar)
        self.hint = QLabel(""); self.hint.setWordWrap(True); lay.addWidget(self.hint)
        row = QHBoxLayout(); row.addStretch()
        self.later = QPushButton("Später"); self.later.clicked.connect(self.reject)
        self.go = QPushButton("Jetzt installieren und neu starten"); self.go.setStyleSheet("font-weight:bold;")
        self.go.clicked.connect(self.start)
        row.addWidget(self.later); row.addWidget(self.go)
        lay.addLayout(row)
        if not frozen():
            self.go.setEnabled(False)
            self.hint.setText("Du startest das Programm aus dem Quellcode (start_windows.bat / start_mac.command). "
                              "Bitte die neue Version von der Release-Seite laden: " + info["page"])
        elif not info["url"]:
            self.go.setEnabled(False)
            self.hint.setText("Für dieses System liegt im Release keine passende Datei. " + info["page"])
        self.worker = None

    def start(self):
        self.go.setEnabled(False); self.later.setText("Abbrechen")
        self.bar.show()
        ext = os.path.splitext(self.info["asset"])[1] or ".bin"
        target = os.path.join(tempfile.gettempdir(), f"DJ-MP3-Tagger-{self.info['version']}{ext}")
        self.worker = DownloadWorker(self.info["url"], target)
        self.worker.progress.connect(self._progress)
        self.worker.done.connect(self._done)
        self.worker.start()

    def _progress(self, got, total):
        total = total or self.info.get("size") or 0
        if total:
            self.bar.setRange(0, total); self.bar.setValue(got)
            self.bar.setFormat(f"{got / 1048576:.1f} / {total / 1048576:.1f} MB")

    def _done(self, path, err):
        if err:
            QMessageBox.warning(self, "Update", f"Download fehlgeschlagen: {err}")
            self.go.setEnabled(True); self.later.setText("Später")
            return
        if self.info.get("size") and os.path.getsize(path) != self.info["size"]:
            QMessageBox.warning(self, "Update", "Download unvollständig – bitte nochmal versuchen.")
            self.go.setEnabled(True)
            return
        self.hint.setText("Programm wird beendet, aktualisiert und neu gestartet …")
        QApplication.processEvents()
        parent = self.parent()
        if parent is not None:
            parent.prepare_for_update()
        try:
            install_and_restart(path)
        except Exception as exc:
            QMessageBox.warning(self, "Update", f"Installation nicht möglich: {exc}")

    def reject(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel = True
            self.worker.wait(5000)
        super().reject()
