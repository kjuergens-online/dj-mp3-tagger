# DJ MP3 Tagger

**Download:** fertige Programme für Windows und Mac unter [Releases](https://github.com/kjuergens-online/dj-mp3-tagger/releases/latest).

Portables Programm für Windows und macOS: MP3s vorhören, taggen, Duplikate aufräumen, fehlende Tags finden und Genre + Erscheinungsjahr automatisch ermitteln.

## Funktionen

| Funktion | Was passiert |
|---|---|
| **Ordner öffnen / reinziehen** | Liest alle MP3s inkl. Unterordner ein (der Papierkorb-Ordner wird übersprungen). |
| **Vorhören im Programm** | Eingebauter Player, kein externes Programm nötig. Song markieren und **Leertaste** drücken. Er startet bei 30 % (einstellbar). Mit Pfeiltasten und Ziffern springst du durch den Song (siehe Tastenkürzel). Der laufende Song ist in der Liste mit ▶ markiert. „Auto-Vorhören“ spielt jeden angeklickten Song sofort. Funktioniert auch in den Fenstern Duplikate, Fehlende Tags und Online-Suche. |
| **Tags bearbeiten** | Rechts im Editor, auch für viele Songs gleichzeitig (nur gelb markierte Felder werden geschrieben). Oder direkt in der Liste: Zelle anklicken und F2 drücken. Strg+S speichert. Cover laden/entfernen. |
| **Vorlagen** | Reiter „Vorlagen“: beliebig viele Vorlagen anlegen, z. B. „Sektempfang“, „Eröffnungstanz“, „Party“. Strg+1 … Strg+9 wenden Vorlage 1–9 auf die markierten Songs an. |
| **Duplikate finden** | Erkennung über Interpret + Titel (ignoriert Groß-/Kleinschreibung, „feat.“, „Original Mix“) und gleiche Länge (± 5 s). Die beste Datei wird behalten (Bitrate → Samplerate → Anzahl Tags → Cover), die schlechteren werden markiert und in den Papierkorb verschoben. |
| **Fehlende Tags** | Findet Songs ohne Kommentar / Album / Genre (weitere Felder wählbar). Danach: in der Liste anzeigen, online ergänzen oder in den Papierkorb verschieben. |
| **Genre & Jahr ermitteln** | Sucht online bei iTunes/Apple Music (Genre) und MusicBrainz (Original-Erscheinungsjahr). Kein Konto und kein API-Schlüssel nötig. Du siehst alle Vorschläge vor dem Speichern und kannst sie ändern. |
| **Papierkorb** | Es wird **nie endgültig gelöscht**. Dateien landen im Ordner `_Papierkorb` im Musikordner (Unterordner bleiben erhalten, mit Protokoll-CSV). „Papierkorb wiederherstellen“ holt alles zurück. |

## Dein Kürzel-System (aus „MP3 Übersicht“)

| Feld | Format | Beispiel |
|---|---|---|
| **Album** | Musikrichtung + Album-Zusatz, immer genau ein + dazwischen | `+CH+RX+` = Charts im Remix, `+SC+HZ+` |
| **Kommentar** | Wörter mit Leerzeichen | `90er Discofox MITSING` |
| **Label** | Einsatz im Set | `#WUP` `#MID` `#PRT` `#CDN` `#END` `#SMO` |
| **Genre / Jahr** | normal | `Schlager`, `2004` |

Alle Kürzel stehen im **Kürzel-Katalog** (Einstellungen → „Kürzel-Katalog bearbeiten“). Dort kannst du Kürzel ergänzen, umbenennen und Stichwörter hinterlegen.
Zwei Einträge waren in deiner Übersicht abgeschnitten und sollten dort ergänzt werden: **+M+** und **TANZ** („Mo…“).

## 🧠 Vorschläge (Auto-Tagging) – Strg+T

1. Songs markieren (oder „Ohne Album-Kürzel“ wählen) → **🧠 Vorschläge**.
2. Das Programm schlägt Album-Kürzel, Kommentar, Label, Genre und Jahr vor. Grün bedeutet neu. Fährst du mit der Maus über eine Zelle, siehst du die Begründung (z. B. „Interpret Andrea Berg: 2/2“).
3. Zellen kannst du per Doppelklick ändern. Mit **K** öffnest du die Kürzel-Auswahl, mit der **Leertaste** hörst du den Song vor.
4. **✓ Ausgewählte speichern**, **✗ Ausgewählte verwerfen** oder **✓✓ Alle speichern**.

**So entsteht ein Vorschlag:**
* **Regeln:** Stichwörter im Genre, im Ordnernamen und (bei Remix, XMAS, Apres Ski …) im Titel. Das Jahrzehnt kommt aus dem Jahr: 1994 wird zu `90er`, 2005 zu `2000er`, ein Remix eines 90er- bzw. 2000er-Songs zu `90s` bzw. `2000s`.
* **Lernen:** Jeder Song mit deinen Kürzeln ist ein Lernbeispiel. Das Programm merkt sich, welche Kürzel zu welchem Interpreten, Ordner, Genre, Jahrzehnt, BPM-Bereich und zu welchen anderen Kürzeln gehören. Das Label (#PRT …) lernt es auch aus deinen Album-Kürzeln.
* Was du **speicherst**, wird sofort gelernt. Was du **verwirfst** (oder vor dem Speichern wieder entfernst), zählt beim nächsten Mal weniger.
* Deine Gewohnheiten schlagen die Standardregeln. Wenn du Schlager immer als +SC+ taggst, wird kein +SL+ mehr vorgeschlagen.
* Der Lernspeicher (`lernspeicher.json`) liegt im Daten-Ordner neben dem Programm und wandert so mit auf jeden Rechner.

## 🏷 Kürzel wählen – Strg+K

Alle Kürzel als Häkchen, gruppiert nach Feld. Das funktioniert auch für viele Songs gleichzeitig: Ein ■ bedeutet, dass das Kürzel nur bei einem Teil der Songs gesetzt ist. Lässt du das ■ stehen, bleibt es dort, wie es ist.

## 👁 Eigene Ansichten

Oben in der Werkzeugleiste wählst du die **Ansicht**. Unter **👁 Ansichten** legst du eigene an: Häkchen bestimmen, welche Tags in der Liste **und** im Tag-Editor zu sehen sind, und mit der Maus ziehst du sie in die gewünschte Reihenfolge. Mitgeliefert sind die Ansichten „Kevin“ (Album, Kommentar, Label, Genre, Jahr, BPM, Key …) und „Alle Tags“. Ein Rechtsklick auf eine Spaltenüberschrift blendet Spalten in der aktiven Ansicht schnell ein oder aus.

## Beim Speichern (Einstellungen)

* **Umbenennen:** Jede gespeicherte Datei heißt danach `Interpret - Titel.mp3`. Bei Namensgleichheit wird ` (2)` angehängt. Das Muster ist änderbar. Bestehende Dateien benennst du per Rechtsklick → „Umbenennen nach Interpret - Titel“ um.
* **Standard-Cover:** Wähle einmal ein Bild (z. B. dein Logo). Danach bekommt jede Datei beim Speichern genau dieses Cover.
* Läuft ein Song gerade im Player, spielt er nach dem Speichern und Umbenennen einfach weiter.

## Clean / Explicit

Im Vorschlagsfenster „Clean/Explicit prüfen (online)“ anhaken. Das Programm fragt bei Apple nach, ob es den Song als „explicit“ (Schimpfwörter, derbe Texte) gibt, und schlägt dann **EXPLICIT** oder **CLEAN** für den Kommentar vor:
* Song ist bei Apple „explicit“ → `EXPLICIT`
* Dateiname/Titel sagt „Clean“ oder „Radio Edit“ und Apple kennt eine Clean-Fassung → `CLEAN`
* Songs ohne derben Text bekommen nichts.

Apple weiß nicht, welche Fassung du als Datei hast. Bei wichtigen Songs lohnt sich kurzes Vorhören (Leertaste).

## 💍 Wunschliste abgleichen

1. **💍 Wunschliste** → Liste einfügen (eine Zeile pro Song, z. B. „Helene Fischer - Atemlos“). Reihenfolge, Nummerierung und kleine Tippfehler sind egal. Alternativ eine .txt/.csv/.m3u-Datei laden.
2. **Abgleichen** zeigt pro Wunsch: ✓ vorhanden · ≈ nur andere Version (z. B. nur ein Remix) · ? unsicher · ✗ fehlt. Dazu siehst du deine Kürzel (Album, Kommentar, Label).
3. Bei mehreren Treffern wählst du die gewünschte Version im Aufklappmenü. **Leertaste** = vorhören.
4. **📦 Serato-Crate erstellen** legt einen Crate unter „Wunschlisten“ an (Serato vorher schließen). Außerdem: fehlende Songs kopieren, als CSV oder als M3U-Playlist speichern.

Spotify- oder Apple-Music-Links kann das Programm nicht lesen. Bitte als „Interpret - Titel“ einfügen.

## Serato: Umbenennen ohne verlorene Songs

Serato merkt sich jeden Song über seinen Dateipfad. Benennt das Programm eine Datei um, passt es automatisch auch an:
* `_Serato_/database V2` (Serato-Bibliothek bis Version 3.x, wird von Serato 4 weiter mitgeführt)
* alle Crates in `_Serato_/Subcrates`
* die Datenbanken von Serato 4 und 5: `master.sqlite` (Windows: `%LOCALAPPDATA%\Serato\Library`, Mac: `~/Library/Application Support/Serato/Library`) und `location.sqlite` im `_Serato_\Library`-Ordner jedes Laufwerks

Smart Crates arbeiten mit Regeln statt Pfaden und brauchen keine Änderung.

**Wichtig:**
* **Serato muss geschlossen sein.** Läuft Serato, fragt das Programm nach („Erneut prüfen“ / „Speichern ohne Umbenennen“ / „Abbrechen“).
* **Vor dem ersten Mal:** Einstellungen → **„Serato prüfen“**. Dort siehst du, ob der Serato-Ordner gefunden wird und wie viele deiner Songs darin wiedererkannt werden. Es wird dabei nichts geändert.
* **Sicherung:** Vor jeder Änderung wird die Serato-Datei in den Ordner `_DJ-MP3-Tagger-Sicherung` kopiert (im `_Serato_`-Ordner bzw. im Serato-Library-Ordner, mit Datum und Uhrzeit). Zum Zurückholen: Serato schließen und die gesicherte Datei an ihren alten Platz zurückkopieren.
* Liegt die Musik auf einer externen Festplatte, nutzt das Programm den `_Serato_`-Ordner auf dieser Festplatte. Ein anderer Ort kann in den Einstellungen eingetragen werden.
* Das Format der Serato-4/5-Datenbanken ist von Serato nicht offiziell beschrieben. Das Programm ersetzt dort nur exakt den alten Dateinamen bei Einträgen, deren Ordner passt. Falls ein Song in Serato trotzdem rot erscheint: in Serato **Files → „Relocate Lost Files“** oder die Sicherung zurückspielen.
* Nach dem Taggen in Serato **„Rescan ID3 Tags“**, damit Serato die neuen Tags anzeigt.

## ⬆ Updates direkt im Programm

* Beim Start sucht das Programm nach einer neuen Version (abschaltbar in den Einstellungen). Manuell geht es mit **⬆ Updates**.
* Gibt es eine neue Version, zeigt ein Fenster, was neu ist. **„Jetzt installieren und neu starten“** lädt die passende Datei (Windows bzw. Mac Apple Silicon/Intel), beendet das Programm, tauscht es aus und startet die neue Version.
* **Vorlagen, Kürzel-Katalog, Lernspeicher und Einstellungen bleiben erhalten**, denn sie liegen im Ordner `DJ-MP3-Tagger-Daten` neben dem Programm.
* Wählst du „Später“, wird diese Version beim Start nicht erneut angeboten. Über **⬆ Updates** bekommst du sie trotzdem.
* **Mac:** Die App vorher in den Ordner „Programme“ (oder einen eigenen Ordner) verschieben. Aus „Downloads“ heraus kann macOS das Austauschen blockieren.
* **Windows:** Nach einem Update kann SmartScreen einmal nachfragen („Weitere Informationen“ → „Trotzdem ausführen“).
* Wird das Programm per `start_windows.bat` / `start_mac.command` aus dem Quellcode gestartet, wird nur auf die Release-Seite verwiesen.

### Neue Version veröffentlichen (für dich bzw. wer das Programm pflegt)

Die Updates kommen aus den **Releases eines GitHub-Repositorys**. Die Update-Quelle `kjuergens-online/dj-mp3-tagger` ist bereits eingetragen (`djtagger/version.py` → `UPDATE_REPO`). Das Repository muss **öffentlich** sein, sonst kann das Programm ohne Anmeldung nicht nachsehen.

1. In `djtagger/version.py` die `VERSION` erhöhen (z. B. `1.4.0`).
2. In `CHANGELOG.md` einen Abschnitt `## 1.4.0` mit den Neuerungen anlegen. Er erscheint im Update-Fenster.
3. Hochladen (auf den Branch `main`).
4. GitHub baut Windows- und Mac-Version (ca. 10 Minuten) und veröffentlicht sie automatisch als Release `v1.4.0`, weil es diese Version noch nicht gibt. Ab dann meldet jedes installierte Programm „Update verfügbar“. Ohne neue Versionsnummer wird nur zur Probe gebaut, aber nichts veröffentlicht.

## Alle Tags in der Übersicht

Rechtsklick auf eine Spaltenüberschrift blendet Spalten ein oder aus.

| Feld | ID3-Frame | Hinweis für DJs |
|---|---|---|
| Titel | TIT2 | |
| Interpret | TPE1 | |
| Album | TALB | |
| Album-Interpret | TPE2 | wichtig bei Compilations |
| Genre | TCON | mehrere mit „/“ trennen |
| Jahr | TDRC / TYER | Erscheinungsjahr |
| Track-Nr. / CD-Nr. | TRCK / TPOS | |
| **Kommentar** | COMM | wird in Rekordbox, Serato, Traktor und VirtualDJ angezeigt |
| **BPM** | TBPM | |
| **Tonart (Key)** | TKEY | z. B. 8A / Am |
| **Gruppierung** | TIT1 | ideal für eigene Kategorien (Sektempfang, Dinner, Party …) |
| **Stimmung** | TXXX:MOOD | |
| **Energie** | TXXX:EnergyLevel | 1–10, wie bei Mixed In Key |
| **Bewertung** | POPM | 0–5 Sterne |
| Mix / Version | TIT3 | Extended Mix, Radio Edit … |
| Remixer | TPE4 | |
| Komponist | TCOM | |
| **Label** | TPUB | dein Set-Einsatz: #WUP #PRT … |
| ISRC | TSRC | |
| Copyright | TCOP | |
| Songtext | USLT | |
| Cover | APIC | |

## Vorlagen: Platzhalter

* Leeres Feld = bleibt unverändert
* `{leer}` = Feld löschen
* `{comment}`, `{genre}`, `{grouping}` … = bisherigen Inhalt einsetzen.
  Beispiel: Kommentar `{comment} Hochzeit` hängt „Hochzeit“ an den vorhandenen Kommentar an.

## Programm starten bzw. bauen

### Am einfachsten: automatisch über GitHub (kein Python nötig)
1. Diesen Ordner in ein (privates) GitHub-Repository hochladen.
2. Im Repository auf **Actions** gehen. Der Build startet automatisch.
3. Nach ca. 5–10 Minuten unter **Artifacts** herunterladen:
   * `DJ-MP3-Tagger-Windows` → **DJ-MP3-Tagger.exe** (eine einzige Datei, portabel, z. B. auf einen USB-Stick)
   * `DJ-MP3-Tagger-Mac-AppleSilicon` (M1–M4) bzw. `…-Intel` → **DJ MP3 Tagger.app**

### Selbst bauen
* **Windows:** Python 3.10+ von python.org installieren (Haken bei „Add to PATH“). Dann `build_windows.bat` doppelklicken → `dist\DJ-MP3-Tagger.exe`
* **Mac:** Im Terminal `./build_mac.sh` ausführen → `dist/DJ MP3 Tagger.app`

### Ohne Bauen direkt starten
`start_windows.bat` bzw. `start_mac.command` (braucht Python 3.10+).

### Hinweise
* **Portabel:** Vorlagen und Einstellungen liegen im Ordner `DJ-MP3-Tagger-Daten` direkt neben dem Programm. Nimm den Ordner mit, dann hast du deine Vorlagen auf jedem Rechner.
* **Mac, erster Start:** Die App ist nicht von Apple signiert. Beim ersten Mal Rechtsklick → „Öffnen“ → „Öffnen“. Falls „beschädigt“ angezeigt wird, im Terminal ausführen: `xattr -cr "/Pfad/zu/DJ MP3 Tagger.app"`
* **Windows SmartScreen:** „Weitere Informationen“ → „Trotzdem ausführen“.
* **Tag-Version:** Standard ist ID3v2.3, weil Rekordbox, Serato und Windows damit am besten klarkommen. Umstellbar in den Einstellungen.
* **DJ-Software:** Nach dem Taggen die Tags in Rekordbox, Serato oder Traktor neu einlesen lassen (Rekordbox: Tracks markieren → Rechtsklick → „Tag-Informationen neu laden“).
* **Genre-Übersetzung** (Einstellungen): Apple-Genres in deine eigenen umbenennen, z. B. `Dance=House`, `Hip-Hop/Rap=Hip-Hop`.
* **Vorher sichern:** Vor der ersten großen Aktion eine Sicherung der Musiksammlung machen.

## Tastenkürzel

**Vorhören** (in der Songliste und in den Dialogen; während du in ein Textfeld tippst, sind diese Tasten aus):

| Taste | Aktion |
|---|---|
| **Leertaste** | markierten Song vorhören / Pause |
| **Strg+P** | Play / Pause – funktioniert immer, auch beim Tippen |
| Enter (Ziffernblock) | markierten Song von vorne abspielen |
| ↑ / ↓ | vorheriger / nächster Song (mit „Auto-Vorhören“ läuft er sofort) |
| Strg+↑ / Strg+↓ | vorheriger / nächster Song **und sofort abspielen** |
| ← / → | 10 Sekunden zurück / vor |
| Umschalt+← / → | 30 Sekunden zurück / vor |
| 1 … 9 | auf 10 % … 90 % des Songs springen (5 = Mitte) |
| 0 | an den Anfang springen |
| Esc | Stopp |
| + / − | lauter / leiser |

**Bearbeiten:**

| Taste | Aktion |
|---|---|
| Strg+S | Tags speichern |
| Strg+T | Vorschläge (Auto-Tagging) |
| Strg+K | Kürzel wählen |
| Strg+1 … 9 | Vorlage 1–9 anwenden |
| Strg+F | Suchen |
| F2 | Zelle in der Liste bearbeiten |
| Entf (Mac: Rückschritt) | markierte Songs in den Papierkorb |
| F5 | Neu einlesen |

Auf dem Mac jeweils **Cmd** statt Strg. Alle Kürzel zeigt auch der Button „⌨ Tasten“ unten rechts im Programm.
