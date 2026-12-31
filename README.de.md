# sjj-rocksmith

[English](README.md) | [Magyar](README.hu.md) | **Deutsch**

Die Lieder des Liederbuchs „Singt voller Freude für Jehova“ → MusicXML → Rocksmith 2014 CDLC: für jedes Lied
verschiedene Lead-, Rhythmus- und Bassgitarren-Arrangements (jeweils mehrere Varianten) und Gesang, synchronisiert mit
den Aufnahmen durch von Hand getappte Toneinsätze. Das Programm selbst darf frei weitergegeben werden; das
Liederbuchmaterial, das es herunterlädt, und alles, was daraus erzeugt wird, ist nur für den persönlichen Gebrauch.

## Voraussetzungen

| | Minimum | Empfohlen |
|---|---|---|
| Betriebssystem | Windows 10 oder 11, 64 Bit | Windows 11 |
| Prozessor | 4 Kerne | 6 oder mehr Kerne |
| Arbeitsspeicher | 8 GB | 16 GB oder mehr |
| Freier Speicherplatz | 12 GB (Minimum-Paket) | 45 GB (alle 17 Pakete), auf einer SSD |
| Grafikkarte | nicht nötig | NVIDIA-Karte: beschleunigt das Herauslösen der Bassspuren |
| Internet | für die Installation und die Downloads | |
| Spiel | Rocksmith 2014 Remastered, für Custom DLC vorbereitet (siehe „Rocksmith für Custom DLC vorbereiten“) | |

**Speicherplatz und Zeit.** Alle 164 Lieder mit allen 17 Paketen (2788 `.psarc`-Dateien) in einer Sprache brauchen
**37 GB** und waren auf einem PC mit Intel Core i5-12400F, 32 GB RAM und NVIDIA GTX 1050 Ti in **80 Minuten** fertig. 39
Minuten davon entfallen auf das Herauslösen der Bassspuren, das ohne Grafikkarte mehrere Stunden dauert. Die erste
Installation und die Downloads dauerten zusätzlich etwa 7 Minuten; das hängt von der Internetverbindung ab.

**Platz und Zeit hängen von der Zahl der Lieder und Pakete ab, beides lässt sich verringern:**

- **Weniger Lieder:** In der Liederliste kannst du einzeln auswählen, welche Lieder erstellt werden.
- **Weniger Pakete:** Der Knopf **Minimum** im Fenster „⚙ Packages“ lässt pro Lied ein einziges Paket übrig, mit den
  einfachen Lead-, Rhythmus- und Bass-Arrangements. Alle 164 Lieder brauchen dann etwa **8 GB**, und das lange Herauslösen
  der Bassspuren (Demucs) entfällt.
- Du kannst jederzeit erweitern: Der nächste START erstellt nur die fehlenden Dateien.

Eine neue Programmversion erstellt alles neu in einem neuen Ordner. Den alten Ordner `data/V<Version>/` kannst du löschen,
wenn du ihn nicht mehr brauchst.

## Was das Programm erzeugt

![Was das Programm enthält und was es auf deinem eigenen Computer erzeugt](docs/overview.de.png)

Das Release-Zip enthält nur den Programmcode und die von Hand erstellten Tap-Dateien (Zeitpunkte der Toneinsätze,
keine Musik und kein Text). Das Liederbuch-PDF, die Publikationsdatei und die Aufnahmen lädt jeder Benutzer selbst von
jw.org herunter, und daraus werden die Noten und die Rocksmith-Dateien auf dem eigenen Computer erzeugt (Quelle des
Diagramms: [`docs/overview.de.puml`](docs/overview.de.puml)). Das EPUB des Liederbuchs liefert den Text der gesungenen
Zeilen; der „Fallback Web Page Reader“ liest den Text nur für die wenigen Lieder von ihrer öffentlichen jw.org-Seite,
die das EPUB nicht enthält oder mit falschem Zeilenumbruch bietet.

**Bilder der Fenster.** Zu jedem Fenster des Programms gibt es ein beschriftetes Bild (eine HTML-Datei: im Browser
öffnen, GitHub zeigt nur ihren Quelltext; mit der Maus auf die roten Zahlen zeigen oder sie anklicken) und eine Seite,
die sagt, was jeder Teil tut (das Bild zeigt die englischen Beschriftungen des Programms, die Erklärungen sind deutsch):

* die Vereinbarung zur persönlichen Nutzung: [beschriftetes Bild](https://liptga.github.io/sjj-rocksmith/docs/wireframe-agreement.de.html), [was jeder Teil tut](docs/wireframe-agreement.de.md);
* das Hauptfenster: [beschriftetes Bild](https://liptga.github.io/sjj-rocksmith/docs/wireframe-main.de.html), [was jeder Teil tut](docs/wireframe-main.de.md);
* das Tap-Fenster und die Tap-Kalibrierung: [beschriftetes Bild](https://liptga.github.io/sjj-rocksmith/docs/wireframe-tapping.de.html), [was jeder Teil tut](docs/wireframe-tapping.de.md);
* der Paket-Editor: [beschriftetes Bild](https://liptga.github.io/sjj-rocksmith/docs/package-editor-wireframe.de.html), [was jeder Teil tut](docs/package-editor-wireframe.de.md);
* [die Standardpakete und ihre Töne](https://liptga.github.io/sjj-rocksmith/docs/default-packages.de.html) (die Pakete, die mit dem Programm kommen, im Detail).

## Haftungsausschluss

- **Keine Verbindung zu jw.org.** Diese Software steht in keiner rechtlichen Verbindung zu jw.org oder zu Jehovas
  Zeugen im Allgemeinen. jw.org trägt keinerlei Verantwortung für das Programm oder für die damit erzeugten Dateien.
- **Über die Entwicklung.** Wer dieses Projekt entwickelt, gehört zu Jehovas Zeugen und arbeitet in der
  Softwareentwicklung, aber die in diesem Projekt verwendeten Technologien sind nicht das eigene Fachgebiet.
- **Vibe Coding.** Das Projekt wurde vollständig mit Claude Code geschrieben (KI-gestütztes „Vibe Coding“): Der Code
  wurde unter der Anleitung des Entwicklers von der KI erzeugt, nicht von Hand geschrieben.

## Lizenz

[PolyForm Noncommercial License 1.0.0 mit Zusatzbedingungen](LICENSE.de.md): frei für jede
nichtkommerzielle Nutzung, Änderung und Weitergabe; keine kommerzielle Nutzung. Für die Tap-Dateien gilt sie nicht:
Sie sind gemeinfrei (CC0 1.0). Das von jw.org heruntergeladene
Material, die erzeugten Dateien und Aufnahmen aus dem Spiel dürfen nicht verbreitet werden. **Das gilt ausdrücklich auch
für CustomsForge: Die erzeugten DLC-Dateien (`.psarc`) dürfen auch dort weder hochgeladen noch geteilt werden**, ebenso
wenig auf anderen Seiten für Custom Songs. Wer den Code in etwas
weitergibt, das mit Material von jw.org arbeitet, muss das ebenfalls sagen. Für jedes andere urheberrechtlich
geschützte Werk, das mit dem Code verwendet wird, ist der Nutzer verantwortlich. Das Programm zeigt
dieselben Bedingungen (und einen Link zur vollständigen Lizenz) bei jedem Start.

## Download

Lade `sjj-rocksmith-<Version>.zip` vom [neuesten Release](https://github.com/liptga/sjj-rocksmith/releases/latest) herunter
(nicht die „Source code“-Archive), entpacke es
an einen beliebigen Ort und doppelklicke auf `start.cmd` (siehe „Benutzung“). Was sich in jedem Release geändert hat:
[`CHANGELOG.md`](CHANGELOG.md). Der entpackte Ordner enthält diesen Text als `README.html` (`README.hu.html`,
`README.de.html`) zum Öffnen im Browser; im Zip ist jedes Dokument eine HTML-Seite statt der Markdown-Datei, und die Links
funktionieren ohne Internet.

## Rocksmith für Custom DLC vorbereiten

Die erzeugten Lieder sind Custom DLC (CDLC). Rocksmith 2014 Remastered lädt solche Dateien nicht von sich aus: Das Spiel
muss zuerst dafür vorbereitet werden. **Diese Schritte muss jeder auf dem eigenen Computer ausführen**, sonst erscheinen
die Lieder nicht im Spiel. Das Programm nimmt dir das nicht ab. Die aktuelle Anleitung für dein System (PC oder Mac)
findest du auf [CustomsForge](https://customsforge.com/). Nutze die Seite nur für die Anleitungen und Werkzeuge: Die
erzeugten DLC-Dateien dürfen auch dort nicht geteilt werden (siehe „Lizenz“).

## Eingangsmaterial (nicht im Repository)

Die Noten und Aufnahmen sind urheberrechtlich geschützt und daher nicht Teil des Repositorys (`data/` und die
Audiodateien stehen in `.gitignore`). Jeder lädt sie selbst von jw.org herunter:

| Datei | Wo |
|---|---|
| das Liederbuch-PDF jeder Sprache (Englisch: die Großdruck-Ausgabe) | `data/sjjls_H.pdf`, `sjjls_E.pdf`, `sjjls_X.pdf` |
| Aufnahmen der Lieder als MP3 (`sjjm_H_###.mp3`, die ungarischen Aufnahmen, siehe „Welche Aufnahme“) | `data/mp3/` (`python tools/download_mp3.py`) |
| JW-Library-Publikationsdatei (die SVG-Notengrafiken der Lead Sheets und die Liedtitel) | `data/jwpub/sjj_H.jwpub`, `sjj_E.jwpub`, `sjj_X.jwpub` (wird automatisch heruntergeladen, `sjj_config.json`: `jwpub.<lang>.url`) |
| der genaue gedruckte Text jeder gesungenen Zeile (aus dem EPUB des Liederbuchs, ein Download pro Sprache) | `data/mp3/sjjm_<lang>_NNN_text.json` (vom Schritt `text` aus `data/epub/sjj_<lang>.epub` geschrieben; `sjj_config.json`: `text`) |
| derselbe Text für die wenigen Lieder, die das EPUB nicht enthält oder mit falschem Zeilenumbruch bietet (der „Fallback Web Page Reader“: von der öffentlichen jw.org-Seite des Liedes gelesen, Lied für Lied) | dieselbe `data/mp3/sjjm_<lang>_NNN_text.json` (`sjj_config.json`: `text.page_songs` und die im EPUB fehlenden Lieder) |
| Tap-Dateien: ein Tap pro Toneinsatz eines Liedes | `data/mp3/sjjm_H_NNN_marks.txt` (kommen mit dem Programm, siehe „Tappen“; diese kleinen Textdateien liegen im Repository, wie die Hash- und Beat-Straffheits-Dateien daneben) |
| Beat-Straffheit jeder Aufnahme (0-100: wie straff / knackig ihr Beat ist) | `data/mp3/sjjm_H_NNN_beat.json` (kommen mit dem Programm, siehe „Beat-Straffheit“) |

## Programmversion und erzeugte Dateien

Die eigene Version des Programms steht in einer einfachen `VERSION`-Datei im Wurzelverzeichnis des Repositorys
(im Fenstertitel zu sehen). Alles, was das Programm *erzeugt* - im Gegensatz zu dem, was es herunterlädt (das PDF, das jwpub,
die Aufnahmen), oder dem, was du von Hand erstellst (die Tap-Dateien) -, wird nicht direkt unter `data/`, sondern
unter `data/V<Version>/` geschrieben: MusicXML, die gelernten Glyphen-Wörterbücher, die Rocksmith-Arrangements, die
Tap-Debug-Seiten, die Android-APK und die gebauten `.psarc`-Pakete (deren Dateinamen ebenfalls die Version tragen,
vor dem Suffix `_p`: `<Name>_V<Version>_p.psarc` - Rocksmith listet nur ein PC-Paket, dessen Name auf `_p.psarc` endet).
Auch der Titel des Hauptfensters zeigt die Version. Wird `VERSION` erhöht, bleiben die erzeugten Dateien einer
früheren Version unangetastet auf der Festplatte, und alle folgenden Schritte erzeugen frische Ausgaben im neuen
Versionsverzeichnis; `make_all.py` und `sjj_gui.py` schauen immer nur im Verzeichnis der *aktuellen* Version nach,
was schon erledigt ist.

## So funktioniert es

1. **Noten**: Das PDF ist ein Sibelius-Export; `tools/sjj_extract.py` liest die Glyphen der Notenschrift und die
   Vektorlinien (keine Bilderkennung) und schreibt MusicXML (`data/V<Version>/musicxml_<lang>`). `tools/validate.py`
   und der Integrationstest prüfen es gegen das PDF.
   Dieselben Noten lassen sich stattdessen auch aus der **JW-Library-Publikation** lesen: Ihre SVGs
   (`tools/svg_score.py`) sind dieselben Seitengrafiken, nur ist der Text in Umrissformen umgewandelt; eine Glyphe
   wird daher an der Form ihres Umrisses erkannt (ein Wörterbuch `data/V<Version>/svg_glyphs.json`, aus den PDFs
   gelernt: `python tools/svg_score.py learn`), und danach läuft derselbe Extraktor darauf
   (`python tools/svg_score.py extract data/jwpub/sjj_H.jwpub -o out --jobs 4`). Für die Lieder 1-151 muss das
   Ergebnis in allen drei Ausgaben dem PDF-Weg entsprechen (`tests/test_integration_svg.py`).
2. **Text**: Das EPUB des Liederbuchs (`sjj_<lang>.epub`, von jw.org zum Download angeboten) enthält den genauen gedruckten Text jeder gesungenen Zeile (der Schritt `text` lädt es einmal pro Sprache und speichert die Zeilen pro Lied zwischen; die wenigen Lieder, die im EPUB fehlen, ungarisch 159-164, sowie das ungarische Lied 35, dessen Zeilenumbruch im EPUB vom gedruckten Lied abweicht, kommen von ihrer öffentlichen Seite, Konfiguration `text.page_songs`).
   `tools/jwpub_paragraph_notes.py` ordnet jede Zeile den Noten zu
   (`data/V<Version>/rs/<lang>/NNN/NNN_paragraph_notes.json`); derselbe Abgleich ist die Qualitätsprüfung der
   Extraktion.
3. **Timing**: Die Toneinsätze jedes Liedes wurden nach Gehör getappt (ein Tap pro unterschiedlichem Einsatz, in
   Gesangsreihenfolge; die Tap-Dateien kommen mit dem Programm). Die Taps werden Zeile für Zeile den Noten
   zugeordnet, verirrte Taps werden aus ihren Nachbarn repariert, und das Schlagraster der Darbietung läuft genau
   durch jede getappte Note (`sjjrs/taps.py`, `tap_fix.py`, `tapsync.py`).
4. **Arrangements**: Lead-, Rhythmus-, einfache Rhythmus-, Bass- und Gesangs-XML für Rocksmith, das Audio,
   Prüfdateien (`tools/sjj_rs.py`); Pakete mit `tools/build_dlc.py`.

Warum das Timing getappt und nicht aus dem Audio geschätzt wird (Chroma-DTW, ein Karaoke-Video, neuronale
Notenerkennung usw.): siehe `docs/technicalDecisions.md`, wo alles festgehalten ist, was ausprobiert wurde.

## Schnellstart: alles mit einem Befehl

**Windows-Fenster (`start.cmd`)**: prüft Python, installiert die Pakete und öffnet `tools/sjj_gui.py`
([beschriftetes Bild des Fensters](https://liptga.github.io/sjj-rocksmith/docs/wireframe-main.de.html), [was jeder Teil tut](docs/wireframe-main.de.md)). Seine linke
Seite, von oben nach unten:

* Vereinbarung zur persönlichen Nutzung (bei jedem Start; sie öffnet sich in der Sprache von Windows, wenn diese Ungarisch oder Deutsch ist, sonst auf Englisch, und eine Auswahlliste schaltet zwischen Englisch, Ungarisch und Deutsch um; [beschriftetes Bild](https://liptga.github.io/sjj-rocksmith/docs/wireframe-agreement.de.html),
  [was jeder Teil tut](docs/wireframe-agreement.de.md));
* **Requirements**: Wwise, .NET SDK, Git, Smart App Control (Mindestversionen, ein Infodialog mit Installationshilfe -
  anklickbare Links, ein Copy-Knopf pro Befehl - und eine Auswahl ihres Speicherorts); optionale Zeilen für ein
  Java-17-21-JDK und das Android SDK 36, die nur zum Bauen der Android-Tap-App nötig sind; und eine optionale Zeile für das Demucs-Python (siehe unten);
  solange etwas fehlt, das es installieren kann, zeigt ein Knopf **Install missing...** (`tools/install_requirements.py`),
  was er woher herunterladen würde, hakt die nötigen Punkte und Demucs an und installiert die angehakten selbst (die Liste unten);
* **Language** (die drei in einer Zeile; ein ✔ oder ✘ hinter jeder zeigt, ob ihre Ressourcen heruntergeladen sind - mit der Maus darüberfahren);
* **Download resources** (PDF, JW-Library-Datei, Aufnahmen, Liedtexte) und daneben **Generate Arrangement Preview**: richtet nur die ausgewählten Lieder anhand ihrer Taps neu aus und baut die Arrangement-Vorschauen
  neu (`make_all.py --to-step align`), ohne die langsamen Prüfungen und das Packen - um direkt nach dem Korrigieren
  von Taps noch einmal hineinzuhören;
* **⚙ Packages**: der Paket-Editor (siehe unten „Farben“), daneben die Kontrollkästchen **Package for** PC / Mac, darunter das
  Kontrollkästchen **Short-scale bass**;
* **START** (das ganze `make_all.py` für die ausgewählten Lieder) und **Open Rocksmith folder**; START und Generate
  Arrangement Preview sind aktiv, sobald alle Ressourcen heruntergeladen sind und mindestens ein Lied ausgewählt ist;
* **Playing Arrangement Preview**: ein Player mit Pause, Fortsetzen und Spulen für die Arrangement-Vorschau der Zeile, deren
  Abspielsymbol angeklickt wurde; die Auswahlliste wechselt an derselben Stelle zur Arrangement-Vorschau eines anderen
  Arrangements. Er spielt die Aufnahme und die Stimme (Metronom + synthetisiertes Instrument) zusammen ab, jede mit
  eigener Lautstärke (0 - 100 %, wird gemerkt): Dreh die Aufnahme leiser, um das Arrangement besser zu hören.

Die Liederliste rechts (jede zweite Zeile gestreift) hat statt Auswahlknöpfen ein dreistufiges Kontrollkästchen in
der Kopfzeile (alle / keine / teilweise) und die Spalten **Tap File** (✔ / ✘; ein Klick öffnet das Tap-Fenster, siehe
„Tappen“), **Play**, **#**, eine **Paket**spalte pro eingestelltem Paket (standardmäßig Blue / Orange / Yellow / Red / Purple / Brown / Green / Teal / White / Lavender / Khaki / Olive / Pink / Mint / Coral / Lime / Slate: ein farbiges Quadrat, wo das Lied dieses Paket hat; ein Klick zeigt ein Fenster, wie jedes
Arrangement - Lead, Bonus Lead, Rhythm, Bonus Rhythm, Bass, Bonus Bass, Vocal - entstanden ist), Title, **Arrangements** (`N*Name`), Status, Problems und **Debug** (die eigene
Tap-Debug-Seite des Liedes). Ein Lied, dessen Tap-Datei geändert wurde, nachdem seine Arrangements erstellt wurden
(`sjj_rs.py` speichert den sha256 der Tap-Datei in `NNN_report.json`, `sjjrs/taphash.py`), wird als noch nicht
gebaut angezeigt. Unter der Liste übertragen **Export zip** / **Import zip** die Tap-Dateien zur Android-App und
zurück; der Knopf **Build** daneben baut die Android-Tap-App (siehe „Tappen“; ist sie gebaut, heißt er
**Show**). Die Konsole unten zeigt das Protokoll; der Fortschrittsbalken
darüber zeigt den laufenden Schritt, den Prozentsatz der gesamten Arbeit, die vergangene Zeit und eine grobe Schätzung der Restzeit. Alles,
was die Konsole zeigt, wird mit Uhrzeit auch in `data/logs/` gespeichert (eine Datei pro Start, die neuesten 20 bleiben): Wenn
etwas schiefgeht, hänge die neueste Datei an deine Meldung an. Der Pfad deines Benutzerordners ist darin durch `~` ersetzt. `start.cmd --cli 136 12-20` führt `make_all.py` ohne Fenster aus.

Auf einem frischen Windows-Rechner (Python 3.11+; findet `start.cmd` keines, bietet es an, Python 3.14 mit winget zu
installieren, und auch winget selbst, wo es fehlt; vorher zeigt es die Befehle, die es ausführen würde). Der Requirements-Kasten des Fensters prüft jede dieser Voraussetzungen und zeigt unter seinem Info-Symbol
dieselbe Anleitung. Sein Knopf **Install missing...** erledigt all das selbst (`python tools/install_requirements.py
--list` gibt dasselbe aus): mit winget .NET, Git, die Visual-C++-Laufzeitbibliotheken, das JDK und Python 3.11; die DirectX-9-Laufzeit von Microsoft; das
Android SDK von Google, ohne Android Studio (mit dem Häkchen akzeptierst du die Lizenz des Android SDK); die
Demucs-venv. Nur Wwise selbst (seine Lizenz; es öffnet die Download-Seiten) bleibt Handarbeit. DLC Builder selbst ist nicht nötig: Die Pakete werden mit seinen aus dem Quellcode kompilierten Bibliotheken
gebaut (siehe „Die Pakete im Stapel bauen“).

1. Von Hand ist nichts zu installieren: `start.cmd` legt seine eigene Python-Umgebung an (der Ordner `.venv`) und installiert
   die Pakete selbst dort hinein (einige hundert Megabyte, einmal; erneut nur, wenn sich `requirements.txt` ändert). Das
   Löschen von `.venv` erzwingt eine saubere Neuinstallation. Wer die Skripte direkt ausführt (`python tools/...`, die Tests),
   installiert weiterhin mit `pip install -r requirements.txt` in ein Python seiner Wahl.
2. Installiere das .NET 10 SDK (10.0.402 oder neuer): `winget install Microsoft.DotNet.SDK.10`
   (oder mit dem Installationsprogramm von https://dotnet.microsoft.com/download/dotnet/10.0).
3. Installiere Git: `winget install Git.Git` (oder https://git-scm.com/download/win); der erste Lauf klont damit
   Rocksmith2014.NET.
4. Installiere Wwise 2021.1 oder neuer, höchstens 2023 (die Versionen, die DLC Builder unterstützt; getestet mit
   2021.1.0.7575). Die Rocksmith-Audiokonvertierung verwendet es. Weder Wwise noch sein Launcher hat ein winget-Paket:
   1. zuerst die Visual-C++-Laufzeitbibliotheken, die Wwise braucht; der Launcher installiert sie nicht:
      `winget install Microsoft.VCRedist.2013.x64 Microsoft.VCRedist.2013.x86 Microsoft.VCRedist.2015+.x64`
      (das ebenfalls nötige .NET Framework 4 ist Teil von Windows 10 und 11), und die DirectX-9-Laufzeit vom Juni 2010
      (Wwise braucht ihre `d3dx9_43.dll`, die Windows nicht hat; das winget-Paket `Microsoft.DirectX` installiert sie
      nicht): lade
      https://download.microsoft.com/download/8/4/A/84A35BF1-DAFE-4AE8-82AF-AD2AE20B6B14/directx_Jun2010_redist.exe
      herunter, führe es aus, entpacke es in einen leeren Ordner und starte dort `DXSETUP.exe`;
   2. den Audiokinetic Launcher von https://www.audiokinetic.com/download/ (ein kostenloses Konto ist nötig) und darin
      Wwise (das Windows-Authoring-Tool); oder ohne Konto das „DLC Builder bundle“ (Wwise 2021.1.0.7575) von
      CustomsForges Ignition, https://ignition4.customsforge.com/tools/wwise (nicht von Audiokinetic; die Lizenz von
      Audiokinetic akzeptierst du auf der Seite);
   3. starte Wwise einmal.
5. Optional, nur zum Bauen der Android-Tap-App: ein Java-17-21-JDK (`winget install Microsoft.OpenJDK.17` oder Eclipse Temurin 17
   von https://adoptium.net) und das Android SDK mit der Plattform „Android 16.0 (API 36)“ und den „Android SDK
   Build-Tools 36“ (Android Studio, https://developer.android.com/studio: einmal starten, dann More Actions > SDK Manager).
6. Optional, nur für die Bass-Arrangements aus der Aufnahme: die Demucs-venv (siehe unten den Absatz „Beat-Straffheit“).
7. `python tools/make_all.py` (die Tap-Dateien aller Lieder kommen mit dem Programm; „Tappen“ beschreibt, wie man
   eine korrigiert)

Die **intelligente App-Steuerung** (Smart App Control, Windows 11; manche frisch installierten Rechner haben sie) darf
nicht *Ein* sein: Sie blockiert jedes Programm und jede DLL, die weder signiert noch der Microsoft-Cloud bekannt ist, und
die Pipeline führt solche aus. `tools/RsBuild` wird vom Schritt `setup` auf deinem eigenen Rechner kompiliert (unsigniert,
und genau diese Datei führt sonst niemand aus, sie wird also nie „bekannt“), und Wwise ist auch nicht
signiert; mit eingeschalteter intelligenter App-Steuerung scheitern die Schritte `setup` / `build`. Windows-Sicherheit >
App- & Browsersteuerung > Einstellungen für intelligente App-Steuerung: *Evaluierung* blockiert noch nichts, *Ein*
blockiert; wähle *Aus*. Auf älteren Windows-11-Versionen lässt sie sich nur durch Neuinstallation von Windows wieder
einschalten. Der Anforderungsbereich des Fensters hat eine Zeile Smart App Control: rot, solange sie eingeschaltet ist.

`make_all.py` liest `sjj_config.json` und führt für die ungarische Ausgabe der Reihe nach Folgendes aus (jeder
Schritt wird übersprungen, wenn sein Ergebnis schon vorhanden ist, sodass der Lauf unterbrochen und wiederholt werden
kann):

| Schritt | Was | Ergebnis |
|---|---|---|
| `setup` | prüft Python-Pakete, .NET SDK, Wwise; klont Rocksmith2014.NET nach `data/rs2014net/`; baut `tools/RsBuild` | |
| `pdf` | lädt das Liederbuch-PDF herunter | `data/sjjls_H.pdf` |
| `jwpub` | lädt die JW-Library-Publikation herunter (Notengrafiken der Lead Sheets, Liedtitel) | `data/jwpub/sjj_H.jwpub` |
| `extract` | PDF zu MusicXML | `data/V<Version>/musicxml_H/` |
| `mp3` | lädt die 164 Aufnahmen (151 Lieder + 13 Leadsheets) und die Zeilenmarken von der jw.org-Medien-API herunter | `data/mp3/` |
| `text` | liest die gedruckten Zeilen jedes Liedes aus dem EPUB der Sprache (einmal geladen; die wenigen dort fehlenden Lieder kommen von ihrer öffentlichen Seite; zwischengespeichert, die Dateien sind gitignored) | `data/mp3/sjjm_H_NNN_text.json` |
| `beat` | die Beat-Straffheit der Aufnahmen ohne aktuelle `_beat.json` (entfällt, wenn alle da sind - sie kommen mit dem Programm) | `data/mp3/sjjm_H_NNN_beat.json` |
| `taps` | meldet, welche Lieder eine Tap-Datei haben (die anderen überspringen die nächsten Schritte) | |
| `align` | legt die Noten anhand der Taps auf die Aufnahme; schreibt Lead- / Rhythmus- / einfache Rhythmus- / Bass- / Gesangs-XML, Audio, Prüfdateien; danach die Tap-Debug-Seiten (`tap_check.py`, ein Fehler dort warnt nur). Unveränderte Lieder werden ausgelassen; nach einer Änderung der Pakete entsteht nur das Neue | `data/V<Version>/rs/H/NNN/`, `RESULTS.md`, `data/V<Version>/tap_check/H/NNN/index.html` |
| `check` | Strukturprüfung und die eigene Arrangement-Prüfung von DLC Builder für jedes erzeugte Arrangement | |
| `build` | `.rs2dlc`-Projekte und die Rocksmith-Pakete | `data/V<Version>/dlc/H/*.psarc` |

Die fertigen Pakete werden pro Sprache in einen Ordner verschoben, `data/V<Version>/dlc/<lang>/` (`dlc/H/` für die
ungarische Ausgabe; Config `rocksmith.dlc_dir`), ihre Dateinamen mit der Programmversion versehen
(`<Name>_V<Version>_p.psarc`); kopiere alle `.psarc`-Dateien von dort in den `dlc`-Ordner von Rocksmith 2014
(das Spiel muss Custom DLC laden können, siehe „Rocksmith für Custom DLC vorbereiten“).
Die Pakete werden für die gewählten Plattformen gebaut: PC (`_p.psarc`, Standard) und/oder Mac (`_m.psarc`) - die
Kontrollkästchen **Package for** neben dem Knopf ⚙ Packages (START braucht mindestens eines), `--platforms pc,mac` bei `make_all.py` /
`build_dlc.py` oder `rocksmith.platforms` in `sjj_config.json`. Mac-Pakete wurden im Spiel nicht getestet. Ein weiteres Kontrollkästchen darunter, **Short-scale bass** (standardmäßig aus; `--bass-short-scale` bei `make_all.py`, `rocksmith.bass_short_scale` in `sjj_config.json`), ist für einen Bass mit kurzer Mensur: die Bassstimmen werden dann für eine Hand gegriffen, die auch unterhalb des 7. Bundes vier Bünde umfasst (bei langer Mensur drei), und die Stimmen mit Fingersatz (`bass_melody_expr`, `bass_arp`, `bass_walk_expr`, `bass_arp_expr`, `bass_arp_high`, `bass_arp_high_expr`) schreiben dort einen Finger pro Bund statt Simandls 1-2-4. Sie bestimmt auch die Bundgrenze der hohen Arpeggien (`bass_arp_high`, `bass_arp_high_expr`): 19 Bünde bei kurzer Mensur, sonst 21. Das ⓘ-Symbol neben dem Kontrollkästchen erklärt das alles im Fenster (ein Tooltip beim Darüberfahren, ein kleines Fenster beim Klick). Ein
Paket, das schon in diesem Ordner liegt und neuer als die Dateien seines Projekts ist, wird nicht erneut gebaut (das
wird pro Paket entschieden, nach einer Änderung im Paket-Editor werden also nur die geänderten Pakete gebaut). Schließe
DLC Builder, während der Build läuft.

    python tools/make_all.py 136 12-20                 # nur einige Lieder
    python tools/make_all.py --from-step align         # ab einem Schritt neu (auch --to-step); --force wiederholt Downloads / Extraktion
    python tools/make_all.py --lang H E                # mehr Sprachen (siehe Hinweis unten)

**Einstellungen: `sjj_config.json`.** Die Links der Liederbuch-PDFs (`scores`) und der JW-Library-Dateien (`jwpub`),
die Medien-API, die die Aufnahmen auflistet (`recordings.api`), der Rocksmith2014.NET-Klon (`rocksmith`). Der optionale Eintrag `rocksmith.jobs` legt fest,
wie viele Lieder gleichzeitig erzeugt / gebaut werden (Standard: siehe unten *Parallelisierung und Laufzeit*); senke ihn, bis auf 1, wenn dem
Computer der Speicher ausgeht oder gleichzeitige Builds fehlschlagen. Schlägt ein Download fehl, hält das Skript mit einer Meldung an, die den zu aktualisierenden
Eintrag nennt (jw.org ändert die Dateilinks von Zeit zu Zeit; die aktuellen stehen auf den in `source_page`
genannten Seiten); fertige Dateien bleiben erhalten, also einfach erneut ausführen. Ein PDF kann auch von Hand in
`data/` gelegt werden.

**Parallelisierung und Laufzeit.** Jedes Werkzeug, das mehrere Lieder oder Dateien gleichzeitig bearbeitet
(`sjj_rs.py`, `tap_check.py`, der `.psarc`-Build, `beat_tightness.py`, `svg_score.py`, die Auswertungswerkzeuge), holt sich
die Zahl der Prozesse an einer einzigen Stelle, `config.default_jobs()`: aus der Einstellung `rocksmith.jobs` der
`sjj_config.json`, wenn sie gesetzt ist; sonst logische Prozessoren x 1,5, aber nicht mehr, als der noch freie Speicher
erlaubt (1000 MB je Prozess: unter Windows freier RAM + Auslagerungsdatei, unter Linux / WSL verfügbarer RAM + freier
Swap; unter macOS wird der Speicher nicht geprüft), und mindestens 1. Ein `--jobs N` auf der Kommandozeile überschreibt
beides. Ein vollständiger Lauf (`make_all.py`, ungarische Ausgabe, alle 164 Lieder, die 17 Standardpakete = 2788
`.psarc`-Dateien, die eingecheckten Beat-Dateien, ein leeres `data/V<Version>/`) dauerte **80 Min.** auf einem
PC mit Intel Core i5-12400F (6 Kerne, 12 logische Prozessoren), 32 GB RAM und NVIDIA GeForce GTX 1050 Ti (4 GB): 2 Min.
für die Vorbereitung und die Noten, 39 Min. für die Bassspuren der Aufnahmen (Demucs auf der GPU), 27 Min. für die
Arrangements und ihre Vorschauen, 5 Min. für die Prüfungen und 7,5 Min. für die Pakete. (Aus dem Protokoll eines Laufs der
Version 1.7.0 gemessen; die Installation der Voraussetzungen, 5 Min., und die Downloads, 2 Min., sind nicht enthalten.)

Hinweis zum Englischen: `scores.E` zeigt auf die Großdruckausgabe `sjjls_E.pdf` (die einzige mit
Gitarren-Akkordsymbolen, die der Extraktor und die Rhythmusstimmen brauchen); die Voreinstellung von `languages` ist
nur `["H"]` - füge dort `"E"` (oder das deutsche `"X"`) hinzu oder gib `--lang H E X` an, um auch die anderen
Ausgaben zu bauen. Die Tap-Dateien der Leadsheets (152-164), die nicht genau auf die Noten einer anderen Ausgabe
passen (z. B. hat das deutsche Lied 156 eine Note mehr), werden über die Position in den Noten darauf abgebildet, und
das Lied wird als „check“ markiert. Die Tap-Dateien sind für jede Ausgabe die ungarischen (siehe „Welche Aufnahme“).
Jede Aufnahme hat eine Hash-Datei `data/mp3/sjjm_H_###.mp3.sha256` (im Repository, die mp3s nicht): Ändert sich je
eine mp3, warnen `sjj_rs.py`, `tap_check.py` und `download_mp3.py`, dass die Taps womöglich nicht mehr passen
(`python tools/mp3_hashes.py --check`; `--update` akzeptiert eine neue Aufnahme, nachdem die Taps erneut geprüft
wurden).

**Beat-Straffheit.** `data/mp3/sjjm_H_NNN_beat.json` (im Repository) bewertet von 0 bis 100, wie straff / knackig der
Beat einer Aufnahme ist (`tools/beat_tightness.py`: zwei Methoden, die harmonisch/perkussive Trennung von librosa und
die Schlagzeugspur des Demucs-Modells; der Wert ist der höhere der beiden). Auf weichen Aufnahmen ohne Schlagzeug
kommen die Taps später als auf knackigen, deshalb verwendet die Tap-Kalibrierung
diesen Wert. Die Datei speichert den SHA-256 der mp3: Ändert sich eine Aufnahme, analysiert der Schritt `beat` von
`make_all.py` sie erneut, und dafür braucht es Demucs (PyTorch, etwa 1 GB, nicht in `requirements.txt`) in einer
eigenen venv; deren Python ist `beat.python` in `sjj_config.json`:

    py -3.11 -m venv .venv_demucs
    .venv_demucs/Scripts/python -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
    .venv_demucs/Scripts/python -m pip install demucs librosa soundfile

Mit einer NVIDIA-Karte ist die CUDA-Version von PyTorch etwa fünfmal schneller: in der zweiten Zeile `cu126` statt `cpu`.
Ohne sie hält der Schritt mit diesen Zeilen an, solange ein Lied keine aktuelle Beat-Datei hat; die neuen `_beat.json`-Dateien
committen.

Derselbe Demucs-Lauf behält auch die **Bassspur** der Aufnahme (`beat.bass_stem` in `sjj_config.json`, standardmäßig wahr;
`data/mp3/sjjm_H_NNN_bass.flac` + `.json`, von git ignoriert, wird nie ausgeliefert): daraus entstehen `bass_stem`,
`rhythm_stembass`, `bass_arp_expr` und `bass_arp_high_expr` in jedem Lied, dessen gedruckter Bass auf die Bassgitarre passt. Eine Aufnahme mit aktueller Beat-Datei
braucht einen weiteren Nur-Bass-Lauf (etwa 25 s pro Audiominute auf der CPU, für das ganze Buch einige Stunden, einmal).
Ohne das venv und ohne veraltete Beat-Datei warnt der Schritt nur vor den fehlenden Spuren und läuft weiter; diesen
Liedern fehlen nur diese vier Varianten. Der Requirements-Kasten des Fensters hat eine optionale **Demucs**-Zeile (sie
liefert: die Beat-Dateien und die Bassspuren; ohne sie: Lieder ohne Spuren und keine neue Beat-Analyse); ein dort gewähltes
Python erreicht die Pipeline über die Umgebungsvariable `SJJ_BEAT_PYTHON`.

## Welche Aufnahme

**Entscheidung (2026-11-03): Vorerst werden für jede Ausgabe die ungarischen Aufnahmen und die darauf erstellten
Taps verwendet.**
Die Aufnahmen sind *nicht* in jeder Sprache identisch, wie früher angenommen. Vergleicht man die Längen, die die
jw.org-Medien-API meldet, mit den ungarischen: Die englischen Aufnahmen weichen in 138 von 151 Liedern ab (bis zu
5,5 s, meist 1-3 s länger, z. B. Lied 1: +1,65 s, Lied 19: +3,0 s), die deutschen in 39 von 151 (bis zu 2,5 s; die
Lieder 162 und 164 sind nach der API-Länge gleich; die ungarische Datei von 164 ist länger, 330 s gegenüber 270 s,
aber das gemeinsame Audio ist identisch). Die ungarischen Aufnahmen von 162 und 164 haben in der API keine Marken:
`jwpub_paragraph_notes.fallback_markers` verwendet die der gleich langen englischen oder deutschen Aufnahme (die,
die besser zur Tap-Datei passt). Keine Datei hat in zwei Sprachen dieselbe Prüfsumme. Die Tap-Dateien enthalten
absolute Zeiten in der ungarischen Aufnahme; würden die Aufnahmen auf eine andere Sprache umgestellt, verschöben sich
die Taps der Lieder 1-107 um Sekunden. Eine Tap-Datei gehört daher zu der Aufnahme, auf der sie getappt wurde
(`sjjm_H_NNN`). Die Sprachauswahl der Android-App ändert nur die Titel und den Liedtext, nie das Audio. Ein Lied, das
auf dem Audio einer anderen Sprache getappt wurde (z. B. 162 und 164, mit dem deutschen Text getappt), ist nur
deshalb verwendbar, weil seine Länge der ungarischen gleicht. Mögliche spätere Änderung: eine Aufnahme und Tap-Datei
pro Sprache (`sjjm_<lang>_NNN_marks.txt`); dafür müssten die Lieder für jede Sprache neu getappt werden.

## Tappen

Die Toneinsätze eines Liedes werden einmal nach Gehör getappt und in `data/mp3/sjjm_H_NNN_marks.txt` gespeichert
(`  N  mm:ss.mmm  (s.sss s)` pro Tap). Die Regeln:

* **ein Tap pro unterschiedlichem Toneinsatz**, in Gesangsreihenfolge, über die ganze Aufnahme (jede Strophe, jeder
  Refrain);
* zwei Silben auf derselben Position (ein zusammengezogenes „s a“) werden einmal getappt;
* ein instrumentales Vorspiel oder Zwischenspiel wird nicht getappt;
* ein überzähliger Tap in einer Zeile wird automatisch repariert (der, der das Timing verdirbt, fällt weg); ein
  **fehlender** Tap ist ein Fehler, der die Zeile nennt, und das Lied muss neu getappt werden.

Zwei Werkzeuge:

* **PC**: das Tap-Fenster des Hauptfensters (`start.cmd`): Klicke in der Spalte **Tap File** eines Liedes auf ✔ / ✘
  ([beschriftetes Bild des Tap- und des Kalibrierungsfensters](https://liptga.github.io/sjj-rocksmith/docs/wireframe-tapping.de.html),
  [was jeder Teil tut](docs/wireframe-tapping.de.md)).
  Ein Lied ohne Taps öffnet sich am Anfang; ein Lied mit Taps fragt zuerst: **Continue** (2 s vor dem letzten Tap),
  **Edit** (am Anfang), **Start over** oder Cancel. Es ist der Tap-Bildschirm des Telefons (Spektrogramm mit der
  grünen „Jetzt“-Linie, die Taps als Linien, ein Klicken bei früheren Taps, der Liedtext, ein Suchbalken, dieselben
  Bearbeitungsknöpfe) plus eine **Speed**-Auswahl. Während der Wiedergabe ist **die Leertaste oder ein Mausklick** auf
  das Bild ein Tap (die hörbare Position, mit ausgeglichener Ausgabelatenz); im Stillstand bewegt man sich durch
  Ziehen oder mit dem Mausrad durch das Lied. Nichts wird automatisch gespeichert: **Save** schreibt die Tap-Datei und
  schließt das Fenster, **◀ Back** / Escape / der Schließen-Knopf schließen es ohne Speichern (mit Rückfrage, wenn
  sich etwas geändert hat).
  **Tap-Kalibrierung** (zuerst auf jeder Audioausgabe): vor dem ersten Tap-Fenster auf einer Ausgabe (Lautsprecher,
  Kopfhörer, Bluetooth-Headset ...), die noch keine Kalibrierung hat, öffnet sich das Kalibrierfenster: vier kurze
  Stücke (etwa 4 Minuten), jedes auf demselben Tap-Bildschirm vom Anfang an durchgetappt: Play (oder Space) und sofort
  tappen; jedes Stück lässt sich mit seiner Nummerntaste beliebig oft neu beginnen. Sind alle Stücke fertig, zeigt es deine Tap-Verzögerung in ms (positiv = du tappst nach dem Ton) mit ihrem
  Standardfehler und den Zahlen je Stück; **Save** speichert sie für diese Ausgabe in `data/tap_calibration.json`
  (nur wenn sie gut genug ist, sonst **Repeat failing pieces**). Das Tap-Fenster prüft die Ausgabe vor jedem Play und
  verlangt eine Kalibrierung, wenn auf eine Ausgabe ohne gewechselt wurde. Der Knopf **Calibration** neben dem Tap
  File-Hinweis listet die gespeicherten Kalibrierungen und kalibriert die aktuelle Ausgabe. **Jeder Tap wird
  korrigiert gespeichert**, mit der Kalibrierung der Ausgabe, auf der er gemacht wurde (die Tap-Dateien enthalten die
  wahren Notenanfänge): hängt deine Verzögerung deutlich davon ab, wie knackig der Beat ist, mit dem eigenen Wert des
  Lieds (seiner Beat-Straffheit, `calibration/song_beat_scores.json`), sonst mit der einen Verzögerung der Ausgabe.
  Der Fenstertitel zeigt die verwendete Korrektur.
* **Android**: `android/` ist eine kleine App (`hu.sjj.tapmarker`, ohne Abhängigkeiten), die die Aufnahmen
  herunterlädt, sie in jeder Geschwindigkeit von 0,1 bis 1,0 mit geringer Latenz abspielt, die Tap-Zeit aus dem
  Touch-Ereignis nimmt, die Tap-Datei speichert (beim Anhalten und am Ende; eine vorhandene Datei wird wieder
  geladen: nach dem letzten Tap fortsetzen, neu beginnen oder bearbeiten: das Lied im Stillstand ziehen, der Tap
  unter der Linie lässt sich um 10/50 ms verschieben oder löschen, allein / mit allen späteren / alle; frühere Taps
  klicken während der Wiedergabe) und ein Zip aller Tap-Dateien teilt (**Export zip** / **Import zip** des Fensters,
  neben dem Tap-File-Hinweis, schreiben und lesen dasselbe Zip auf dem PC; der Import fragt vorher und sagt, wie viele
  Tap-Dateien er überschreibt). Die Sprachauswahl (Ungarisch / Englisch / Deutsch) stellt die Liedtitel und den
  Liedtext ein: Download holt das Liederbuch-EPUB dieser Sprache (eine Datei; fehlende Lieder werden von ihrer Seite gelesen, etwa 1 s Abstand, und ein fehlender Text wird auch beim Öffnen des Liedes geholt) und seine Absatzmarken, und der Tap-Bildschirm zeigt den
  vorherigen, den aktuellen und den nächsten gedruckten Absatz über einem Fortschritts- / Suchbalken (Aufnahmen und
  Tap-Dateien bleiben die ungarischen). Die App hat dieselbe **Tap-Kalibrierung** wie der PC, je Audioausgabe
  (eingebauter Lautsprecher, Kabel- oder Bluetooth-Kopfhörer ...): das erste TAP (full screen) oder ein Play auf einer
  Ausgabe ohne Kalibrierung öffnet den Kalibrierbildschirm mit denselben vier Stücken; der Ergebnisdialog zeigt die
  Tap-Verzögerung, **Save** speichert sie in der App; der Knopf **Calibration** des Hauptbildschirms listet die
  gespeicherten Kalibrierungen und kalibriert neu. Die Taps werden wie am PC korrigiert gespeichert (eine ältere APK, deren
  Calibration-Liste nicht "saved corrected" sagt, speichert sie unkorrigiert: nicht mehr damit tappen). Bauen: ein Java-17-21-JDK und das Android SDK 36 (optionale Zeilen im
  Requirements-Kasten des Fensters), dann der Knopf **Build** neben „Android Tap app:“ unter der Liederliste oder
  `python tools/build_apk.py` (`JAVA_HOME` / `ANDROID_HOME` gesetzt); die APK ist
  `data/V<Version>/apk/sjj_tap_marker_V<Version>.apk` und wird einmal pro Programmversion gebaut (`--force` baut
  sie neu).

Nach dem Tappen schreibt **`python tools/tap_check.py N`** (oder `--with-marks` für jedes getappte Lied; der Schritt
`align` von `make_all.py` führt es selbst für die Lieder aus, die er ausrichtet)
`data/V<Version>/tap_check/H/NNN/index.html` (der Debug-Link des Fensters, auf Englisch): die reparierten Taps, eine
Notenkarte pro Zeile, mp3-Ausschnitte pro Zeile und Arrangement-Vorschauen mit der synthetisierten Melodie und dem Bass über der
Aufnahme. Der breite Player oben auf der Seite spielt außerdem die Vorschau jedes Arrangements zusammen mit der
Aufnahme ab, jede mit eigener Lautstärke (der Browser nutzt zwei getrennte Player, sie können also um einige zehn
Millisekunden auseinanderlaufen; der Arrangement-Vorschau-Player des Fensters ist samplegenau). Hör sie dir an; korrekte Taps gehen unverändert in `sjj_rs.py`.

Wie gut ist eine Tap-Datei? `sjj_rs.py` meldet (`NNN_report.json`, `RESULTS.md`): wie viele Taps korrigiert wurden,
ein mögliches Ritardando am Ende einer Zeile und eine leichte Audioprüfung (fallen die Noten auf Einsätze der
Aufnahme? gibt es eine konstante Verschiebung von einer Zehntelsekunde oder mehr, also eine Tap-Latenz?). Ein Lied
mit „check“ ist ein Anhören wert.

**Kalibriermaterial** (für die Tap-Kalibrierung): der Ordner
`calibration/` enthält vier kurze Stücke, die die Tap-Apps abspielen - alle allgemein bekannt und gemeinfrei: der
Morsecode von SOS, Beethovens Für Elise (langsam und weich), seine Ode an die Freude (mit Wirbeln der kleinen Trommel)
und ein Menuett von Petzold -, jedes als MP3 mit einer genau bekannten Referenz-Tap-Datei (`cal_NN_<name>_marks.txt`),
die Liste `calibration.json` (Titel, was getappt wird, Tempo, Beat-Straffheit) und die Quellen und Lizenzen in
`LICENSES.md`. Alles ist eigene Synthese (kein Audio von jw.org) und liegt im Repository; `python tools/make_calibration.py` erzeugt es
bytegenau neu (nur für die Entwicklung: `pip install mido`, `pip install --no-deps tinysoundfont` und die SoundFont
GeneralUser GS, siehe den Modul-Docstring).

## Benutzung

**Der normale Weg: das Fenster.** Doppelklicke auf `start.cmd` (oder starte es aus einer Konsole) und gehe das
Fenster von oben nach unten durch (alle Bedienelemente siehe „Schnellstart“):

1. akzeptiere die Vereinbarung zur persönlichen Nutzung;
2. behebe, was der Kasten **Requirements** rot markiert (sein ⓘ-Knopf erklärt die Installation);
3. wähle die Sprache (**Language**) und drücke **Download resources** (einmalig; es dauert eine Weile);
4. wähle die Lieder aus, wähle unter **Package for** (neben ⚙ Packages) PC und/oder Mac (mindestens eines) und drücke **START**, dann **Open Rocksmith folder**, und kopiere die `.psarc`-Dateien in
   den `dlc`-Ordner von Rocksmith 2014.

Die Tap-Dateien aller Lieder kommen mit dem Programm, es muss also nichts getappt werden. Zwei optionale Schritte:

* **Ein Lied erweist sich als ungenau**: Korrigiere seine Taps im Tap-Fenster (Klick auf ✔ in der Spalte
  **Tap File**, siehe „Tappen“) oder auf dem Telefon (danach **Import zip**). Das kann jeder; bitte schick die
  Korrektur an den Entwickler: Drücke **Export zip** und hänge das Zip an ein neues Issue unter
  https://github.com/liptga/sjj-rocksmith/issues an.
* **Das Timing ohne Rocksmith anhören** (nach einer Tap-Korrektur oder aus Neugier): Wähle die Lieder aus, drücke
  **Generate Arrangement Preview**, dann das Abspielsymbol einer Zeile: die Aufnahme mit den synthetisierten Stimmen darüber (mit den
  Lautstärken **Recording** und **Part** des Players).

**Über die Kommandozeile** (was das Fenster ausführt, Schritt für Schritt; für Entwicklung und Fehlersuche):

    pip install -r requirements.txt                                      # enthält ein mitgeliefertes ffmpeg (OGG/MP3-Kodierung)
    python tools/sjj_extract.py data/sjjls_H.pdf -o data/V<version>/musicxml_H   # die Noten extrahieren (Windows: set PYTHONUTF8=1)
    python tools/sjj_extract.py data/sjjls_E.pdf -o data/V<version>/musicxml_E   # englische Ausgabe
    python tools/sjj_extract.py data/sjjls_X.pdf -o data/V<version>/musicxml_X   # deutsche Ausgabe
    python tools/validate.py data/sjjls_H.pdf data/V<version>/musicxml_H         # Prüfung gegen das PDF
    python tools/compare_editions.py data/V<version>/musicxml_E data/V<version>/musicxml_H   # Note-für-Note-Abgleich der Ausgaben
    python tools/download_mp3.py                                         # Aufnahmen der Lieder 1-164 nach data/mp3
    python tools/tap_check.py 24                                         # Bericht zu einem getappten Lied
    python tools/sjj_rs.py 24 1-23                                       # Rocksmith-Dateien der getappten Lieder (data/V<version>/rs/H/)
    python tools/sjj_rs.py --all --jobs 4                                # alle Lieder mit Taps; die anderen werden aufgelistet
    python tools/check_rs.py data/V<version>/rs/H                        # Strukturprüfung der erzeugten XML-Dateien
    python tools/build_dlc.py 24                                         # Rocksmith-Pakete (.psarc) ausgewählter Lieder

Unter Windows braucht die ungarische Extraktion `PYTHONUTF8=1` (Konsolenkodierung).

## Was `sjj_rs.py` erzeugt

Für jedes getappte Lied, in `data/V<Version>/rs/<lang>/<NNN>/` (die Liednummer steht in jedem Titel vorn, z. B.
`136 - <Liedtitel>`):

| Datei | Inhalt |
|---|---|
| `NNN_lead.xml` | Leadgitarre: die Oberstimme der rechten Hand (die Melodie) |
| `NNN_rhythm.xml` | Rhythmusgitarre mit den Akkorden wie gedruckt (Slash-Akkorde, Septimen, sus, add9 ...), ein Anschlag pro Schlag |
| `NNN_rhythm_simple.xml` | Rhythmusgitarre mit einfachen Dur- / Moll-Dreiklängen; der Kapodaster, mit dem die Akkorde am leichtesten sind, wird vorgeschlagen |
| `NNN_rhythm_power.xml` | Rhythmusgitarre mit Powerchords (Grundton, Quinte, Oktave) auf den Grundtönen der gedruckten Akkorde, ein Anschlag pro Schlag |
| `NNN_rhythm_finger.xml` | Rhythmusgitarre im Fingerstyle: der gedruckte Akkord (mit dem Kapo von `rhythm`) als Arpeggio, die Basssaite zuerst, Wechselbass auf Schlag 3 eines 4/4-Takts |
| `NNN_bass.xml` | Bass, eine Oktave tiefer (der übliche Bassklang); Töne unter dem tiefen E gehen eine Oktave hoch. Entfällt, wo mehr als 30 % der Töne verschoben würden |
| `NNN_bass_high.xml` | Bass wie notiert; der seltene Ton unter dem tiefen E geht eine Oktave hoch |
| `NNN_bass_chords_low.xml`, `NNN_bass_chords.xml` | wie `bass` / `bass_high`, plus die Quinten und Oktaven der linken Hand zusammen gespielt (nur wo es welche gibt) |
| `NNN_bass_melody.xml` | die Melodie (Oberstimme der rechten Hand) als Basssolo, so tief, wie sie auf das Instrument passt |
| `NNN_bass_melody_chords.xml` | dasselbe mit den Quinten und Oktaven unter der Melodie, die die rechte Hand hat (nur wo es welche gibt) |
| `NNN_bass_dropd.xml` | wie `bass`, die tiefe Saite auf D gestimmt (nur wo Drop D mindestens zwei verschobene Töne spart) |
| `NNN_bass_walk.xml` | eine Basslinie aus den Akkordsymbolen: Grundton, Quinte, Grundton, und auf dem letzten Schlag vor einem Akkordwechsel der Annäherungston (ein Halbton zum nächsten Grundton) |
| `NNN_bass_boomchick.xml` | Two-Beat-Bass aus den Akkordsymbolen: der Grundton auf Schlag 1, die Quinte auf Schlag 3, nichts dazwischen (die Basshälfte des Boom-Chick; die Quinte unter dem Grundton, wo sie passt; 3/4: nur Schlag 1, Grundton und Quinte Takt für Takt im Wechsel) |
| `NNN_bass_arp.xml` | Arpeggio-Bass aus den Akkordsymbolen: der Akkord in einen Ton pro Schlag zerlegt (4/4: Grundton, Quinte, Oktave, Quinte; 3/4: Grundton, Quinte, Oktave; 6/8: ein Ton pro Achtel, Grundton, Quinte, Oktave, die Terz eine Oktave höher, Oktave, Quinte), mit dem Finger jedes Tons |
| `NNN_bass_walk_expr.xml` | `bass_walk`, wie ein Spieler ihn ausschmückt: wo der Grundton des nächsten Akkords ein, zwei Stufen entfernt liegt, wird der Leitton-Schlag zu zwei Achteln oder (vor einem langen Abschnittswechsel) zu einer Triole aus Skalentönen, als Hammer-on / Pull-off gespielt, dazu ab und zu ein Slide hinauf in einen Akkordgrundton (höchstens einer in vier Takten), ein Finger pro Bund |
| `NNN_bass_arp_expr.xml` | mit getrennter Bassspur: die Töne von `bass_arp` (Grundton, Quinte, Oktave, in der Reihenfolge seines Musters) auf dem Rhythmus, den der Bass der Aufnahme in jedem Takt spielt (wie `bass_stem`), sodass das Arpeggio nicht mehr aus vier gleichen Vierteln besteht; Slides aufwärts zwischen Akkordtönen und Hammer-ons / Pull-offs, wo zwei benachbarte Akkordtöne auf einer Saite 1-4 Bünde auseinander liegen (höchstens einer in drei Takten), Fall-offs an Abschnittsenden |
| `NNN_bass_arp_high.xml` | `bass_arp` eine Oktave höher: in der tiefsten Oktave verschwimmen Grundton und Quinte, eine Oktave höher singt das Arpeggio. Ein Ton über dem 21. Bund (19. mit **Short-scale bass**) geht eine Oktave hinunter |
| `NNN_bass_arp_high_expr.xml` | `bass_arp_expr` eine Oktave höher, mit derselben Bundgrenze (nur mit getrennter Bassspur); einige lange Töne als natürliche Flageoletts |
| `NNN_lead_expr.xml` | die Melodie mit Hammer-ons und Pull-offs auf den gebundenen Tönen und den Melismen (mehrere Töne auf einer Silbe), Slides, wo ein Sänger gleiten würde (ein Sprung aufwärts auf einen wichtigen Ton, höchstens einer pro gedruckter Zeile), einem Fall-off (ein Slide ohne Zielton den Hals hinunter) auf dem letzten Ton vor jedem Abschnittswechsel und am Ende des Liedes, ein Finger pro Bund, Vibrato auf langen Tönen. Beispiellieder: Slide 132, 137, 60, 19, 44; Fall-off 60, 141, 27, 137, 9; Pull-off 74. Einige lange Töne (höchstens einer pro gedruckter Zeile, fünf pro Lied) klingen als natürliche Flageoletts derselben Tonhöhe. |
| `NNN_rhythm_arp.xml` | die Fingerstyle-Stimme als Arpeggio-Griffe, mit dem Finger jedes gezupften Tons |
| `NNN_rhythm_pattern.xml` | die gedruckten Akkorde mit einem Anschlagmuster pro Taktart (4/4: D-DU-UDU, 3/4: D-DUDU, 6/8: D-UD-U; gedruckte Rhythmus-Schrägstriche haben Vorrang), Aufschläge nur auf den oberen Saiten, Schlag 1 betont; das Intro nennt das Muster |
| `NNN_rhythm_full.xml` | die gedruckten Akkorde in den vollen Griffen der Akkordbücher (benachbarte Saiten, der Basston unten), liegen bleibende Finger beim Akkordwechsel; ein sus / add9, der sich in seinen Dreiklang auflöst, wird als Hammer-on / Pull-off gespielt |
| `NNN_rhythm_boomchick.xml` | Boom-Chick: der Basston des Griffs auf Schlag 1, die Quinte auf Schlag 3, auf den anderen Schlägen die oberen Saiten angeschlagen |
| `NNN_rhythm_triads.xml` | die drei Töne jedes Akkords auf den G-H-E-Saiten, jeweils in der Umkehrung, die der vorigen am nächsten liegt |
| `NNN_rhythm_voices_simple.xml` | die beiden Mittelstimmen der Noten, Alt und Tenor (bei Leadsheets erzeugt, siehe unten), als Zweiklang-Griff, je Schlag gehalten; er wechselt nur auf einem Schlag oder bei einem Akkordwechsel |
| `NNN_rhythm_voices.xml` | Alt und Tenor wie notiert (bei Leadsheets erzeugt), jede Note (auch Durchgangsnoten, eine Stimme kann sich allein bewegen); eine einzelne Stimme oder ein Unisono ist eine einzelne Note |
| `NNN_rhythm_voices_bass.xml` | Alt, Tenor und die Bassstimme der Noten (bei Leadsheets: die erzeugten Stimmen und der Hymnenbass) auf den tiefen Saiten, jede Note; wo der Griff nicht in eine Hand passt, geht der Bass eine Oktave höher oder fällt weg |
| `NNN_bass_melody_expr.xml` | das Bass-Melodiesolo mit demselben Ausdruck: Hammer-ons und Pull-offs auf den gebundenen Tönen und Melismen, Slides, Fall-offs, Vibrato auf langen Tönen, Simandl-Fingersatz (1-2-4) in den tiefen Lagen. Beispiellieder: Slide 132, 119, 136, 48, 60; Fall-off 20, 27, 60, 141, 2; Pull-off 74; in manchen Liedern ein langer Ton als natürliches Flageolett |
| `NNN_bass_expr.xml` | `bass` mit Ausdruck: Hammer-ons und Pull-offs auf den gebundenen Tönen der Bassstimme, Slides aufwärts auf einen Akkordgrundton auf dem Taktanfang (höchstens einer pro gedruckter Zeile), ein Fall-off am Ende jedes Abschnitts, ein Finger pro Bund. Beispiellieder: Hammer-on 10, 59, 1, 50, 63; Pull-off 15, 97, 28, 16, 32; Slide 23, 69, 61, 148, 5; Fall-off 27, 10, 20, 29, 30 |
| `NNN_bass_high_expr.xml` | derselbe Ausdruck auf `bass_high` (der Bass wie notiert); einige lange Töne als natürliche Flageoletts, wie bei `lead_expr` |
| `NNN_bass_hymn.xml` | in jedem Lied: eine Choral-Basslinie aus Melodie und Akkordsymbolen (bei jedem Wechsel der Basston des Akkords, dazwischen Akkord- und Durchgangstöne, in Gegenbewegung zur Melodie); bei den vierstimmigen Liedern eine oft glattere Alternative zum gedruckten Bass (Lieder 2, 3, 11, 12: 89, 60, 41, 39 große Sprünge gedruckt, 25, 17, 17, 13 im Hymn-Bass) |
| `NNN_bass_stem.xml` | in jedem Lied, dessen Bassspur der Aufnahme getrennt wurde (der Schritt `beat`, Demucs; `tools/bass_stem.py`): der Rhythmus, den der Bass der Aufnahme in jedem Takt spielt, auf den Tonhöhen des gedruckten Basses (bei Leadsheets und wo der gedruckte Bass zu tief liegt, in 17 Liedern: des Hymn-Basses) |
| `NNN_rhythm_bassline.xml` | eine **Gitarrenkopie** von `bass` (die Töne der Bassstimme eine Oktave höher, neu auf allen sechs Gitarrensaiten gegriffen, in den Bünden 0-4, wo die Töne es erlauben; so entsteht jede Gitarrenkopie; hier als Rhythmusstimme, die Basslinie als Begleitung) |
| `NNN_rhythm_bassline_dropd.xml` | eine Gitarrenkopie von `bass_dropd` (eine Oktave über dem Bass), Drop D: die tiefe E-Saite auf D gestimmt; nur wo Drop D genug Töne spart |
| `NNN_rhythm_bassline_chords.xml` | eine Gitarrenkopie von `bass_chords_low`: die Basslinie mit Quinten und Oktaven als Doppelgriffe |
| `NNN_rhythm_walk.xml` | eine Gitarrenkopie von `bass_walk`: die Laufbasslinie als Rhythmus |
| `NNN_rhythm_walk_expr.xml` | eine Gitarrenkopie von `bass_walk_expr`: die Laufbasslinie mit ihren Verzierungen, Hammer-ons / Pull-offs und Slides als Rhythmus |
| `NNN_rhythm_walk_comp.xml` | Jazz-Begleitung: die Laufbasslinie auf den tiefen Saiten der Gitarre (Bünde 0-4) auf den Schlägen 1 und 3, ein kurzer Akkordanschlag (drei Töne des Akkords auf den Saiten G-H-E, höchstens fünf Bünde vom Basston entfernt) auf 2 und 4, weil eine Laufbasslinie allein auf der Gitarre dünn klingt |
| `NNN_rhythm_hymnbass.xml` | in jedem Lied: eine Gitarrenkopie von `bass_hymn`, der Choralbass |
| `NNN_rhythm_stembass.xml` | mit getrennter Bassspur (die meisten Lieder): eine Gitarrenkopie von `bass_stem`, der Rhythmus des Basses der Aufnahme |
| `NNN_lead_low.xml` | eine Gitarrenkopie von `bass_melody` als **Lead** (eine Melodie ist Lead): die Melodie eine Oktave tiefer |
| `NNN_lead_low_expr.xml` | eine Gitarrenkopie von `bass_melody_expr` als Lead: die ausdrucksvolle Melodie eine Oktave tiefer, ein Finger pro Bund (Gitarre); die Flageoletts der Quelle werden als normale Töne gespielt (im tiefen Gitarrengriff gibt es keine in gleicher Tonhöhe) |
| `NNN_rhythm_bassline_expr.xml` | eine Gitarrenkopie von `bass_expr` (die ausdrucksvolle Basslinie, eine Oktave höher) |
| `NNN_lead_melody_chords.xml` | die Melodie von `lead` in ihrer eigenen Oktave mit der Quinte oder Oktave, die die rechte Hand des Basses unter einem Melodieton beginnt, als Doppelgriff (bei Leadsheets der Akkordgrundton, einmal pro Akkord); eigene Grifflage-Suche auf der Gitarrenstimmung |
| `NNN_lead_melody_chords_low.xml` | eine Gitarrenkopie von `bass_melody_chords` als Lead: die Melodie tief mit den Doppelgriffen |
| `NNN_rhythm_travis.xml` | Travis-Picking: der Daumen wechselt auf jedem Schlag zwischen den zwei tiefsten Saiten des Griffs, die Finger zupfen dazwischen synkopierte Töne auf den oberen Saiten (mitunter zusammen mit dem Daumen, als Pinch) |
| `NNN_rhythm_carter.xml` | Carter-Stil: Basston des Griffs, Anschlag, Wechselbass, Anschlag; vor einem Akkordwechsel ein kurzer Skalenlauf (2-4 Töne) auf den tiefen Saiten zum Basston des nächsten Akkords (höchstens bei jedem dritten Wechsel) |
| `NNN_rhythm_roll.xml` | Banjo-Rolls: Achtel über die Daumensaite und die zwei oberen Saiten des Griffs, der Forward Roll (Gruppierung 3-3-2), der Backward Roll im letzten Takt eines Akkords, der zwei Takte oder länger dauert |
| `NNN_rhythm_chug.xml` | Rock: Powerchords in gleichmäßigen Achteln, mit dem Handballen gedämpft (Palm Mute); der erste Anschlag jedes Akkords und jedes Takts offen und betont |
| `NNN_rhythm_bossa.xml` | Bossa-nova-Begleitung: Daumenbass auf 1 und 3 (der Grundton, dann der Wechselbass), dazwischen der Akkord auf den synkopierten Achteln (eine zweitaktige Figur; im 3/4 eine Jazzwalzer-Figur) |
| `NNN_rhythm_bossa_expr.xml` | `rhythm_bossa`, wie ein Spieler es färbt: hin und wieder auf dem letzten Schlag der nächste Akkord einen Halbton höher (selten tiefer), in den er hineinrutscht, und hier und da eine sanfte 6, 9 oder große 7, die sich nie mit der Melodie reibt |
| `NNN_rhythm_ska.xml` | der Ska-Skank: kurze, abgestoppte Upstroke-Dreiklänge nur neben dem Schlag - bei schnellen Liedern auf jedem Offbeat, bei langsamen auf 2 und 4 (nach dem Tempo der Aufnahme) |
| `NNN_rhythm_funk.xml` | der Funk-„Chicken Scratch“: kurze akzentuierte Akkordschläge auf wenigen synkopierten Sechzehnteln, dazwischen mit der Greifhand gedämpfte Scratches, dichter in der zweiten Hälfte eines Abschnitts und im Refrain (bei schnellen Liedern Achtel) |
| `NNN_rhythm_harmonics.xml` | natürliche Flageoletts: die Akkordtöne als Flageoletts am 12., 7., 5. und 4. / 9. Bund, pro Akkord zwei oder drei benachbarte Saiten an einem Bund gehalten; wo das nicht geht, ein einzelnes Flageolett |
| `NNN_rhythm_arp_expr.xml` | `rhythm_arp` mit Fingerstyle-Verzierungen: ein Hammer-on von einem Skalenton in einen Akkordton, ein Pull-off zurück, ein Slide in einen Ton beim Akkordwechsel, Vibrato auf dem letzten langen Ton eines Abschnitts (höchstens jeden zweiten Takt); hin und wieder klingt eine abschließende Leersaite als ihr Flageolett am 12. Bund |
| `NNN_lead_harmony.xml` | die Melodie mit der diatonischen Terz darunter als Doppelgriff (die Sexte darunter, wo die Terz nicht greifbar ist): Country-Terzen und -Sexten |
| `NNN_lead_ska.xml` | die Terzen und Sexten von `lead_harmony` kurz gespielt wie von einer Ska-Bläsergruppe (staccato); der letzte Ton einer Zeile, lange Töne und Fermaten werden gehalten |
| `NNN_lead_chord_melody.xml` | Akkordmelodie: oben die Melodie, unter jedem Melodieton, der auf einem Schlag oder einem Akkordwechsel beginnt, zwei oder drei Akkordtöne |
| `NNN_lead_descant.xml` | eine Oberstimme (Diskant): eine erzeugte zweite Stimme über der Melodie, meist längere Töne in Gegenbewegung, Akkordtöne auf den Schlägen, keine Quint- oder Oktavparallelen |
| `NNN_lead_tremolo.xml` | die Melodie mit Tremolo-Picking auf ihren langen Tönen (zwei Schläge oder mehr, in zusammengesetzten Taktarten eine punktierte Viertel, und die Fermaten): Mandolinenstil |
| `NNN_lead_fills.xml` | die Melodie mit kurzen pentatonischen Licks (3-6 Achtel, Hammer-ons / Pull-offs), wo eine Zeile auf einem langen Ton endet, in die nächste Zeile hinein (Call and Response) |
| `NNN_bass_eighths.xml` | der Grundton des Akkords in gleichmäßigen Achteln: die Grundlage des Rockbasses, die leichteste Basslinie überhaupt |
| `NNN_bass_octaves.xml` | Oktavbass: Grundton und Oktave abwechselnd in Achteln (Disco / Pop), im Oktavgriff zwei Saiten und zwei Bünde höher |
| `NNN_bass_octaves_expr.xml` | `bass_octaves` belebt: Ghost-Oktaven, Halbton-Annäherungen, kurze Läufe in die nächste Zeile, wo die Melodie ruht, hin und wieder ein Slide in den ersten Ton eines Abschnitts, Fall-offs |
| `NNN_bass_bossa.xml` | der Bossa-nova-Bass: Grundton (punktierte Viertel), Quinte (übergebundene Achtel), Quinte, Grundton |
| `NNN_bass_bossa_expr.xml` | `bass_bossa`, das sich dem neuen Basston von einem Halbton aus nähert und hin und wieder hineinrutscht |
| `NNN_bass_slap.xml` | der Oktavbass mit Slap (der Grundton, Daumen) und Pop (die Oktave, Finger) gespielt |
| `NNN_bass_slap_expr.xml` | ein Funk-Slap-and-Pop-Groove in Sechzehnteln mit Dead Notes und Pausen, dichter in der zweiten Hälfte und im Refrain, kurze Fills, wo die Melodie ruht, hin und wieder ein Hammer-on von der kleinen zur großen Terz (bei schnellen Liedern Achtel) |
| `NNN_bass_melody_octaves.xml` | die Bassmelodie mit ihrer oberen Oktave als Doppelgriff auf jedem Ton, im eigenen Rhythmus (kurze gebundene Töne bleiben einzeln) |
| `NNN_bass_melody_octaves_expr.xml` | dasselbe, sparsam mit einem Slide des ganzen Griffs, Hammer-ons und Pull-offs auf einzelnen Melisma-Tönen; am gehaltenen Zeilenende zuerst der tiefe Ton, dann antwortet die Oktave |
| `NNN_bass_melody_slap.xml` | die Melodie mit dem Daumen geslappt; nach einem langen oder betonten Ton wird die obere Oktave gepoppt |
| `NNN_bass_melody_slap_expr.xml` | die Slap-Melodie funkiger: Ghost-Notes, kurze Pops, Auftakte und gepoppte Antworten in den Pausen, ein Slide in den Abschnitt und ein Fall-off am Ende |
| `NNN_vocals.xml` | der Liedtext, Silbe für Silbe (langes ő / ű wird als ö / ü geschrieben; der Rocksmith-Schrift fehlen sie); das stille Intro listet auf, welche Arrangements das Paket hat, jedes mit dem Musikstil seines Tons (z. B. „Bass: Melodie solo / 60s soul pop“; das zweite Arrangement eines Instruments als „Lead2“, „Rhythmus2“, „Bass2“); ist das Intro dafür zu kurz, fällt zuerst die Paketüberschrift weg. `NNN_vocals_<Ordner>.xml` für die anderen Pakete |
| `NNN.ogg` | die Aufnahme mit einer vorangestellten Stille (das Audio für DLC Builder: dieses verwenden, nicht die MP3) |
| `NNN_check_recording.mp3` | die Aufnahme, einmal pro Lied |
| `NNN_check_lead.mp3` ... | Metronom (Betonung auf dem Taktstrich) + eine synthetisierte Stimme, ohne die Aufnahme, aber auf deren Zeitachse: zusammen mit `NNN_check_recording.mp3` abspielen und anhören, ob sie passt |
| `NNN_beatmap.csv`, `NNN_report.json`, `NNN_paragraph_notes.json` | Schlaglinien; Struktur, Tap- und Timing-Maße, Kapo-Vorschlag, Warnungen; der Abgleich von Text und Noten |

**Techniken.** Neben Hammer-ons, Pull-offs, Slides, Fall-offs und Vibrato nutzen die Arrangements Palm Mute (`rhythm_chug`), natürliche Flageoletts (`rhythm_harmonics`, am 12., 7., 5., 4. und 9. Bund, und selten als Verzierung der ausdrucksvollen Stimmen; ein Flageolett am 7. Bund hat kein Sustain, wie DLC Builder es verlangt), Tremolo-Picking (`lead_tremolo`), Slap / Pop (`bass_slap`, `bass_slap_expr`), Akkord-Slides (`rhythm_bossa_expr`) und die Dämpfung mit der Greifhand (die Dead Notes von `bass_slap_expr`, die Scratch-Anschläge von `rhythm_funk`); die Arrangement-Vorschau spielt sie, und `tools/check_rs.py` prüft sie nach den Regeln von DLC Builder.

**Fingernummern.** Jede gegriffene Einzelnote jedes Arrangements zeigt den spielenden Finger (auf der Gitarre ein Finger je Bund, auf dem Bass, wo die Stimme es verlangt, Simandl); Akkorde und Arpeggien zeigen die Finger ihrer Griffe.

Die Struktur einer Darbietung ist: [Intro] + die Strophen wie gesungen. Das Intro ist immer still: Takte und
Schlaglinien sind da, keine Noten, und der Liedtext listet Wort für Wort auf, welche Arrangements das Paket hat (so
viele Zeilen, wie passen). Zwischen zwei Strophen wird der letzte Akkord gehalten; eine lange Lücke (mehr als drei
Takte) wird als mögliches Zwischenspiel gemeldet (die Lieder 17, 57, 81 haben echte).
`RESULTS.md`, `summary.md` / `summary.json` und `index.html` (eine Ebene höher) zeigen, wie jedes Lied geworden ist
(gut, zu prüfen, noch keine Taps, fehlgeschlagen); das HTML hat Player für die Prüfdateien.

In DLC Builder die XML-Dateien als Arrangements hinzufügen (Lead, Rhythm, Rhythm (das zweite ist als
Bonus-Arrangement markiert), Bass, Vocals) und `NNN.ogg` als Audio verwenden. Jedes Arrangement eines Pakets spielt einen Ton
des Tonkatalogs (siehe „Farben“), der in der Paketeinstellung pro Arrangement ausgeschrieben ist; jede Variante hat
einen voreingestellten Ton für einen neuen Eintrag. Mit Kapodaster folgt das XML der
Rocksmith-Regel: Leersaiten sind Bund 0, gegriffene Töne sind absolute Bundnummern; der `<capo>`-Wert ist die
Kapo-Position.

**Farben.** Das Spiel hat pro Instrument nur einen Haupt- und einen Bonusplatz, die sich leicht unterscheiden
lassen, daher sind die Arrangements auf mehrere vollständige Songs je Nummer (Pakete) verteilt, eines je Stil,
unterschieden durch die Farbe des Covers (und ein Wort im Titel). Jedes Paket hat einen Namen, eine eigene Farbe und je
Instrument eine geordnete Liste von Arrangements; ein Arrangement ist eine Variante *und* ein Ton. Der Standardsatz
(`tools/sjjrs/packages_default.json`, 17 Pakete; `Variante:Ton`, zuerst Haupt und Bonus, dann die Reserven; ausführlich,
mit dem Tonkatalog und der Zahl der Lieder je Eintrag: [die Standardpakete und ihre Töne](https://liptga.github.io/sjj-rocksmith/docs/default-packages.de.html)):

| Paket | Lead | Rhythmus | Bass | Ordner / DLC-Schlüssel / Titel (H) |
|---|---|---|---|---|
| Blue | `lead:lead_clean` | `rhythm:rhythm_clean`, `rhythm_simple:guitar_acoustic` | `bass:bass_default`, `bass_high:bass_pick`, `bass_hymn:bass_vintage` | `NNN/`, `sjjhNNN`, kein Zusatz |
| Orange | `lead_expr:lead_warm` | `rhythm_pattern:guitar_acoustic`, `rhythm_full:guitar_12string` | `bass_expr:bass_default`, `bass_high_expr:bass_round`, `bass_high:bass_default` | `NNN/orange/`, `sjjhNNNo`, " [akusztikus]" |
| Yellow | `lead:guitar_fingerpick` | `rhythm_voices:guitar_fingerpick`, `rhythm_voices_simple:guitar_acoustic`, `rhythm_voices_bass:lead_jazz` | `bass_hymn:bass_vintage`, `bass_dropd:bass_default`, `bass:bass_default` | `NNN/yellow/`, `sjjhNNNy`, " [kórus]" |
| Red | `lead_harmony:guitar_chorus` | `rhythm_voices_bass:guitar_tremolo`, `rhythm_hymnbass:rhythm_clean`, `rhythm_voices:guitar_fingerpick` | `bass_chords:bass_round`, `bass_chords_low:bass_pick`, `bass_hymn:bass_vintage` | `NNN/red/`, `sjjhNNNr`, " [orgona]" |
| Purple | `lead_melody_chords_low:lead_drive`, `lead_low:lead_jazz` | `rhythm_bassline:rhythm_clean`, `rhythm_bassline_dropd:rhythm_clean`, `rhythm_hymnbass:rhythm_clean` | `bass_melody:bass_mellow`, `bass_melody_expr:bass_chorus` | `NNN/purple/`, `sjjhNNNp`, " [cserélt szerepek]" |
| Brown | `lead_low_expr:lead_warm` | `rhythm_stembass:rhythm_clean`, `rhythm_bassline_expr:rhythm_clean`, `rhythm_hymnbass:rhythm_clean` | `bass_stem:bass_default`, `bass_arp_expr:bass_round`, `bass_hymn:bass_vintage`, `bass_arp:bass_round` | `NNN/brown/`, `sjjhNNNb`, " [felvétel]" |
| Green | `lead_fills:lead_blues` | `rhythm_power:rhythm_crunch`, `rhythm_chug:rhythm_crunch` | `bass_octaves:bass_default`, `bass_slap:bass_round`, `bass_eighths:bass_pick` | `NNN/green/`, `sjjhNNNg`, " [rock]" |
| Teal | `lead_melody_chords:lead_drive` | `rhythm_bassline_chords:rhythm_crunch`, `rhythm_power:rhythm_crunch` | `bass_melody_octaves:bass_pick`, `bass_melody_octaves_expr:bass_chorus`, `bass_melody_chords:bass_pick`, `bass_octaves:bass_default` | `NNN/teal/`, `sjjhNNNt`, " [oktávok]" |
| White | `lead_expr:lead_echo` | `rhythm_finger:guitar_fingerpick`, `rhythm_arp:guitar_12string` | `bass_arp:bass_round`, `bass_arp_high:bass_round` | `NNN/white/`, `sjjhNNNw`, " [fingerstyle]" |
| Lavender | `lead_descant:lead_clean` | `rhythm_arp_expr:guitar_fingerpick`, `rhythm_harmonics:guitar_chorus` | `bass_arp_high_expr:bass_chorus`, `bass_melody_chords:bass_pick`, `bass_arp_high:bass_round`, `bass_melody:bass_mellow` | `NNN/lavender/`, `sjjhNNNv`, " [kamarazene]" |
| Khaki | `lead_harmony:lead_twang` | `rhythm_travis:guitar_fingerpick`, `rhythm_carter:guitar_acoustic`, `rhythm_boomchick:rhythm_clean` | `bass_walk:bass_vintage`, `bass_walk_expr:bass_vintage`, `bass_boomchick:bass_twobeat` | `NNN/khaki/`, `sjjhNNNa`, " [country]" |
| Olive | `lead_tremolo:lead_tremolo` | `rhythm_roll:guitar_12string`, `rhythm_boomchick:rhythm_clean` | `bass_boomchick:bass_twobeat`, `bass_walk:bass_vintage` | `NNN/olive/`, `sjjhNNNe`, " [bluegrass]" |
| Pink | `lead_low:lead_jazz` | `rhythm_walk:lead_jazz`, `rhythm_walk_comp:lead_jazz`, `rhythm_walk_expr:lead_jazz` | `bass_walk_expr:bass_vintage`, `bass_walk:bass_vintage` | `NNN/pink/`, `sjjhNNNm`, " [dzsessz]" |
| Mint | `lead_chord_melody:lead_jazz` | `rhythm_bossa:lead_jazz`, `rhythm_bossa_expr:lead_jazz` | `bass_bossa:bass_mellow`, `bass_bossa_expr:bass_mellow`, `bass_boomchick:bass_twobeat` | `NNN/mint/`, `sjjhNNNn`, " [bossa nova]" |
| Coral | `lead_ska:lead_twang` | `rhythm_ska:rhythm_clean`, `rhythm_walk_expr:lead_jazz`, `rhythm_walk:lead_jazz` | `bass_walk_expr:bass_vintage`, `bass_eighths:bass_pick`, `bass_walk:bass_vintage` | `NNN/coral/`, `sjjhNNNc`, " [ska]" |
| Lime | `lead_fills:lead_echo` | `rhythm_funk:rhythm_clean`, `rhythm_triads:guitar_chorus` | `bass_slap_expr:bass_round`, `bass_octaves_expr:bass_default` | `NNN/lime/`, `sjjhNNNi`, " [funk]" |
| Slate | `lead_ska:lead_clean` | `rhythm_funk:rhythm_clean`, `rhythm_ska:rhythm_clean` | `bass_melody_slap:bass_round`, `bass_melody_slap_expr:bass_round`, `bass_slap:bass_round` | `NNN/slate/`, `sjjhNNNl`, " [slap]" |

Jedes Standardpaket enthält in allen 164 Liedern **eine Lead-, zwei Rhythmus- und zwei Bassstimmen**: fünf, mehr
erlaubt Rocksmith 2014 Remastered in einem Paket nicht (der Gesang zählt nicht; mit sechs stürzt es beim Verlassen des
Songs ab oder versteckt eines). Je Paket und Instrument kommen die ersten Arrangements, die das Lied hat, in den Song
(Haupt, dann Bonus); ein fehlendes wird übersprungen, so dass das nächste nachrückt (kein `bass`: die nächste Reserve;
`bass_stem` nur mit getrennter Bassspur). Ein eigenes Paket mit mehr als fünf Arrangements lässt einen Bonus weg,
wählbar im Paketeditor (**Over 5 arrangements, drop the bonus of**).

**Gleichwertige Arrangements.** Zwei Arrangements eines Instruments (Lead- und Rhythmuspfad sind beide Gitarre) sind
gleichwertig, wenn Töne, Zeiten, Haltedauern, Techniken, Fingersatz und Akkordgriffe gleich sind; der Ton zählt nicht.
Jede Erzeugung vergleicht, was sie gerade geschrieben hat, und behält je Gruppe nur das erste (Reihenfolge der Registry,
also das schlichte vor seinem `_expr`). Nennt ein Paket ein gestrichenes, tritt das behaltene als Reserve an seine
Stelle; ein Paket spielt nie dasselbe Arrangement zweimal, auch nicht mit zwei Tönen. Der Songbericht und `summary.md`
listen die gestrichenen, und jedes unterschiedliche Arrangement eines Liedes ist in mindestens einem seiner Pakete
(geprüft; sonst bekommt das Lied den Status "prüfen").

Die Pakete dieser Version haben neue Arrangement-IDs, daher beginnen die Statistiken des Spiels (Punkte, Mastery) bei
null: lösche vor dem Kopieren die alten Pakete des Programms aus dem `dlc`-Ordner des Spiels.

**Töne.** Der Tonkatalog ist in das Programm eingebaut: 22 Töne, 15 für Gitarre (Lead und Rhythmus) und 7 für Bass, in
der Lautstärke aufeinander abgestimmt, sodass kein Arrangement viel leiser ist als der Rest des Liedes. Das Intro des
Gesangs nennt den Ton jedes Arrangements (z. B. „clean“, „akustisch, gezupft“).

| # | Ton | Klang | Stil |
|---|---|---|---|
| 1 | `lead_clean` | cleane Melodie | Indie-Pop |
| 2 | `lead_warm` | warm, clean | Southern Rock der 70er |
| 3 | `lead_drive` | singender Overdrive | Latin Rock der 70er |
| 4 | `lead_echo` | clean mit sanftem Echo | Poprock der 80er |
| 5 | `lead_tremolo` | clean mit Tremolo | Folk Rock der 60er |
| 6 | `lead_blues` | warmer Blues-Lead | Blues der 60er |
| 7 | `lead_twang` | heller Twang | Soul der 70er |
| 8 | `lead_jazz` | dunkler Jazz-Clean | Jazzrock |
| 9 | `rhythm_clean` | cleaner E-Gitarren-Anschlag | Reggae der 70er |
| 10 | `rhythm_crunch` | Crunch | Hard Rock der 70er |
| 11 | `guitar_acoustic` | angeschlagene Akustikgitarre | Folk Rock der 60er |
| 12 | `guitar_12string` | 12-saitige Akustikgitarre | Grunge der 90er |
| 13 | `guitar_fingerpick` | gezupfte Akustikgitarre | Indie-Pop |
| 14 | `guitar_chorus` | cleaner Chorus | New Wave der 80er |
| 15 | `guitar_tremolo` | cleanes Tremolo | Swamp Rock der 60er |
| 16 | `bass_default` | runder Fingerbass | Soft Rock der 70er |
| 17 | `bass_vintage` | Vintage-Röhrenbass | Country Rock der 70er |
| 18 | `bass_mellow` | weicher, warmer Bass | Soul-Pop der 60er |
| 19 | `bass_pick` | druckvoller Plektrumbass | Alternative Rock der 90er |
| 20 | `bass_chorus` | Bass-Chorus | New Wave der 80er |
| 21 | `bass_twobeat` | knapper, druckvoller Two-Beat-Bass | Folk Rock der 70er |
| 22 | `bass_round` | runder, offener Bass | Pop Rock der 80er |

**Paketeinstellung und -Editor** ([beschriftetes Bild](https://liptga.github.io/sjj-rocksmith/docs/package-editor-wireframe.de.html),
[was jeder Teil tut](docs/package-editor-wireframe.de.md)). Die Aufteilung ist eine Einstellungsdatei: die eigene
`data/packages.json` (Pfad: `rocksmith.packages_file` in `sjj_config.json`; rechnerspezifisch, wird nicht
weitergegeben) oder, wenn sie fehlt, der eingebaute Standard. Sie enthält nur die Pakete (beliebig viele, mindestens
eines: Name, Farbe, Ordner, DLC-Schlüssel-Suffix, Titelzusatz und Intro-Überschrift pro Ausgabe, die geordneten Lead- /
Rhythmus- / Bass-Arrangements mit ihren Tönen); eine Datei eines anderen
Schemas wird abgelehnt (gelöscht kommen die Standardpakete zurück). Der Knopf **⚙ Packages** des Fensters öffnet den Editor: Pakete
hinzufügen, entfernen und umordnen, einem Paket einen Namen und eine beliebige Farbe geben (ein Klick auf das
Farbrechteck öffnet die Farbauswahl; zwei Pakete dürfen weder denselben Namen noch fast dieselbe Farbe haben, und ein
neues Paket lässt sich erst mit beidem speichern), Varianten und Töne in die Listen ziehen (jede Zeile zeigt ihren Ton,
grau, wenn es der eigene Standardton der Variante ist; ein Info-Knopf erklärt jede Variante und jeden Ton) oder auf den
Standard zurücksetzen. **Save as...** sichert die eigene Aufteilung in eine Datei freier Wahl, **Load...** holt eine
solche Datei in den Editor zurück (wirksam wird sie mit Save). Jede Liste sagt, in wie vielen Liedern der gewählten Sprache sie zwei Arrangements ergibt, jede
Zeile, in wie vielen Liedern sie verwendet wird. **Beim Speichern** listet der Editor die geänderten Pakete auf (neu,
entfernt, Farbe, ein Ton, die Arrangements, die Texte) und löscht nach einer Frage nur deren erzeugte Dateien
(Projekte, Cover, Gesangs-XML und Pakete, alle Sprachen); haben sich nur die Namen oder die Reihenfolge geändert, wird
nichts gelöscht. Der nächste START erzeugt nur das Fehlende neu: die anderen Pakete und die gemeinsamen
Arrangement-Dateien bleiben erhalten. Eine von Hand bearbeitete Datei wird genauso berücksichtigt (die Lieder werden
aufgefrischt, nur geänderte Dateien neu geschrieben, nur die Pakete neu gebaut, deren Dateien sich geändert haben).
Jeder Paketordner hat sein eigenes DLC-Builder-Projekt (`NNNg.rs2dlc` ...), das auf die Dateien eine Ebene höher
zeigt. Die Pakete teilen sich die Lead-, Rhythmus- und Gesangs-XML-Dateien, aber jedes Arrangement bekommt pro Paket
eine eigene ID (`make_projects.ids`): Rocksmith ordnet Arrangements über alle installierten Pakete hinweg nach ihrer
ID zu, daher zeigte eine gemeinsame ID den Gesang nur eines Pakets.

### Lieder 152-164: Leadsheets (ein Notensystem)

Die Lieder 152-164 sind keine zweihändigen Klaviersätze, sondern eine Melodie mit zwei Akkordzeilen
(`data/V<Version>/musicxml_lead_<lang>/`, gelesen von `tools/leadsheet.py`). Es gibt keine rechte und linke Hand,
daher werden die Arrangements wie folgt erzeugt (`SongScore.is_lead_sheet`).

| Arrangement | Aus einem Leadsheet |
|---|---|
| `lead` | die Melodie (die einzige Stimme), wie überall |
| `rhythm`, `rhythm_simple` | die klingenden Akkorde (die untere Akkordzeile). Der Kapo ist der, den das Blatt **druckt** (`Kápó a 3. érintőn`, `Capo fret 3`, `Capo 3. Bund`: die obere Zeile enthält die damit zu spielenden Griffe), auch wenn der berechnete beste Kapo ein anderer ist; der Griff ist der allgemeine für diesen Akkord und Kapo, die gedruckten Griffe selbst werden nicht gelesen. Ein Lied, das zwei Kapos druckt (156), bekommt den, der am besten zu seinen Akkorden passt. Ohne gedruckten Kapo wird wie bei den anderen Liedern der berechnete beste Kapo (0-5) verwendet |
| `rhythm_power` | Powerchords auf den Akkordgrundtönen (ohne Kapo) |
| `rhythm_finger` | das Arpeggio des gedruckten Akkords mit dem Kapo von `rhythm` |
| `bass`, `bass_high` | es gibt keine linke Hand, daher wird aus den Akkordsymbolen eine **Pseudo-Linke-Hand** gebildet (`arrange.chord_bass_notes`): der Basston jedes Akkords (der Grundton, bei einem Slash-Akkord sein Basston), in jedem Takt neu angeschlagen. `bass` legt ihn so, dass er eine Oktave tiefer in E1-D#2 liegt (die tiefe E-Saite); `bass_high` in A1-G#2 (auf 17 Bünden wird nichts verschoben) |
| `bass_chords_low`, `bass_chords` | dieselbe Pseudo-Linke-Hand mit der Oktave über jedem Basston und, wo sie ein Akkordton ist, der Quinte, zusammen gespielt, wenn der Griff passt (je eine Saite, innerhalb von 3 Bünden) |
| `bass_melody` | die Melodie als Basssolo, so tief, wie sie passt (wie überall) |
| `bass_melody_chords` | das Melodiesolo mit dem Grundton des Akkordsymbols darunter, wo er eine Quinte oder eine Oktave unter der Melodie liegt (die Melodie auf der Quinte oder dem Grundton des Akkords), auf der ersten solchen Note jedes Akkords (`arrange._lead_sheet_under`): Es gibt keine rechte Hand, aus der die Quinten / Oktaven kämen |
| `bass_dropd` | **wird nicht erzeugt**: Der Pseudo-Bass fällt nie unter das tiefe E, daher brächte Drop D nichts |
| `rhythm_voices_simple`, `rhythm_voices`, `rhythm_voices_bass` | es gibt keine gedruckten Mittelstimmen, daher werden ein Alt und ein Tenor zwischen Melodie und Hymnenbass **erzeugt** (`tools/sjjrs/hymnvoices.py`): Sie schlagen mit der Melodie und dem Bass an, und eine Suche wählt die Akkordtöne (dazwischen Durchgangstöne) mit der Stimmführung eines Chorals: enge Lage, kleine Schritte, keine Kreuzungen, wenige Quint- und Oktavparallelen. Ihre Tabellen und Gewichte sind an Alt und Tenor der Lieder 1-151 gemessen, nur mit deren Melodie und Akkorden (Leave-one-out): etwa 40 % der gedruckten Mittelstimmennoten bekommen dieselbe Tonklasse. `rhythm_voices_bass` spielt den Hymnenbass darunter |
| `bass_walk` | die Walking-Line aus den Akkordsymbolen, wie überall |
| `bass_boomchick`, `bass_arp` | der Two-Beat- und der Arpeggio-Bass aus den Akkordsymbolen, wie überall |
| `bass_walk_expr`, `bass_arp_high`, `rhythm_walk_comp`, `rhythm_walk_expr` | aus den Akkordsymbolen, wie überall (`bass_arp_expr` und `bass_arp_high_expr` brauchen eine Bassspur) |
| die Stil-Arrangements (`rhythm_travis` ... `rhythm_arp_expr`, `lead_harmony` ... `lead_fills`, `bass_eighths` ... `bass_slap` sowie `lead_ska`, `rhythm_ska`, `rhythm_funk`, `rhythm_bossa_expr`, `bass_bossa_expr`, `bass_octaves_expr`, `bass_slap_expr`) | aus den Akkordsymbolen und der Melodie, wie überall |
| `vocals` | der Liedtext auf den Noten, jede Strophe (nacheinander gedruckte Strophen zählen als eigene Musikteile) |

Jedes Paket wird in jedem Lied gebaut, und wo ein anderer Bass fehlt, ist `bass_hymn` die Reserve.
**Rhythmus-Slashes** (die rautenförmigen Notenköpfe in Teilen ohne Text, z. B. Lieder 153, 154, 157) werden als
Pausen ins MusicXML geschrieben, jede mit einer `slash`-Anweisung, sodass sie nie als gesungene Noten zählen (es gibt
keinen Tap für sie). Die Rhythmusstimmen (`rhythm`, `rhythm_simple`, `rhythm_power`) schlagen dort **auf den
Slashes** an statt auf jedem Schlag (der Akkord wird weiterhin angeschlagen, wo er wechselt); `rhythm_finger` behält
sein Arpeggio.

## Die Pakete im Stapel bauen

DLC Builder hat keine Kommandozeile, daher ist `tools/RsBuild` ein kleines Konsolenprogramm auf Basis der
[Rocksmith2014.NET](https://github.com/iminashi/Rocksmith2014.NET)-Bibliotheken (die auch DLC Builder verwendet). Es
tut, was der Release Build von DLC Builder für PC tut: Wwise-Audiokonvertierung, automatische Lautstärke, dynamische
Schwierigkeitsstufen, Standard-Töne, Showlights, Packen. `tools/make_projects.py` schreibt das DLC-Builder-Projekt
(`NNN.rs2dlc`) jedes Liedes, und `tools/build_dlc.py` führt beides aus und sammelt die Pakete in
`data/V<Version>/dlc/<lang>/`, ihre Dateinamen mit der Programmversion versehen (`<Name>_V<Version>_p.psarc`: die
Version steht vor `_p`, dem Suffix, das Rocksmith braucht; `_m.psarc` für Mac, mit `--platforms pc,mac`, standardmäßig nur PC). Pakete, die neuer als die Dateien ihres Projekts sind,
werden übersprungen, sodass ein unterbrochener Lauf wiederholt werden kann. Einmalige Einrichtung:

1. .NET 10 SDK (`winget install Microsoft.DotNet.SDK.10`)
2. Rocksmith2014.NET (https://github.com/iminashi/Rocksmith2014.NET): der Setup-Schritt holt den in `sjj_config.json`
   festgelegten Commit (`rocksmith2014net_commit`) nach `data/rs2014net/Rocksmith2014.NET` (der versionsunabhängige Teil
   von `data/`, im Ordner des Programms; `rocksmith2014net_dir` oder die Umgebungsvariable `RS2014NET` legt ihn woanders
   hin) und warnt, wenn ein vorhandener Klon auf einem anderen Commit steht
3. Wwise 2021.1-2023 installiert, mit seinen Visual-C++-Laufzeitbibliotheken (siehe „Schnellstart“; einmal starten,
   damit die Audiokonvertierung funktioniert)

Die `.psarc`-Dateien gehören in den `dlc`-Ordner von Rocksmith. Die `.rs2dlc`-Projekte lassen sich auch in DLC
Builder öffnen (sonst wird er nicht gebraucht: sein neuestes Windows-Installationsprogramm liegt auf
https://github.com/iminashi/Rocksmith2014.NET/releases; DLC Builder 3.5 läuft mit der .NET-8-Laufzeit, die das .NET 10 SDK
nicht enthält: `winget install Microsoft.DotNet.Runtime.8`). `dotnet tools/RsBuild/bin/Release/net10.0/RsBuild.dll --list <Paket>` listet den Inhalt eines Pakets.

## Tests

    pip install pytest pytest-cov pytest-xdist mido markdown-it-py   # markdown-it-py: nur für tools/make_release.py
    python tests/run_coverage.py                         # die ganze Suite + Abdeckungsprüfung (etwa 3 Minuten)
    python -m pytest -m "not slow and not real_data"     # nur die schnellen Tests (etwa 30 s)
    python -m pytest tests/test_integration_score.py -m real_data   # Noten und Text der ungarischen, englischen und deutschen Ausgabe (etwa 2,5 Minuten)

**Abdeckungsziele** (in `pyproject.toml`, `[tool.sjj.coverage]`, durchgesetzt von `tests/run_coverage.py`):
mindestens **90 % Zeilen-** und **80 % Zweig**abdeckung von `tools/` (der Python-Code; `tools/RsBuild` ist F# und
wird nicht gemessen). Aktuell: 99,6 % / 98,7 %. Die Android-App hat dieselben Ziele (aus denselben
`pyproject.toml`-Einträgen gelesen), siehe unten.

* Die Logik wird mit einem kleinen synthetischen Lied (mit music21 gebautes MusicXML), synthetischen
  Absatz-Noten-Zuordnungen und Tap-Listen sowie Sinuston-Audio getestet, sodass die Pipeline, die Rocksmith-Dateien
  und die Skripte ohne urheberrechtlich geschütztes Material durchlaufen werden. Netzwerk-, `dotnet`- und
  `ffmpeg`-Aufrufe der Skripte werden durch Fakes ersetzt; die Tk-Fenster (`sjj_gui.py`, das Tap-Fenster von
  `tap_marker.py`) laufen verborgen, mit einem Fake-Audiostrom.
* `tests/test_integration_svg.py` (`real_data`, etwa 10 Minuten) extrahiert die Lieder 1-151 aus den jwpub-SVGs in
  allen drei Ausgaben und verlangt MusicXML, das mit dem PDF-Weg identisch ist; `tests/test_svg_score.py` testet den
  SVG-Leser an synthetischen SVGs.
* `tests/test_extract_pdf.py` und `tests/test_integration_score.py` (`real_data`) verwenden die echten PDFs, die
  JW-Library-Dateien und die Zeilenmarken, heruntergeladen / extrahiert in den gitignorierten Ordner `testData/`
  (fehlende Dateien werden dorthin heruntergeladen, fehlendes MusicXML dorthin extrahiert) - nie in das echte
  `data/`, das die Pipeline selbst verwendet, sodass ein Testlauf nie mit deinen eigenen erzeugten Dateien kollidieren
  oder von ihnen verwirrt werden kann. Der Integrationstest prüft für **alle drei Ausgaben (H, E, X)** die Extraktion
  gegen das PDF, den jwpub-Text gegen die Noten, die Strophen gegeneinander, dass jede gesungene Note zu genau einer
  Zeile gehört (sodass ein Tap pro Einsatz wohldefiniert ist) und dass die Ausgaben dieselbe Musik enthalten.
  `testData/` bleibt zwischen den Läufen erhalten, sodass die langsamen Download- / Extraktions- / Lernschritte nur
  einmal stattfinden; lösche es jederzeit, um einen sauberen Neulauf zu erzwingen. Die Abdeckungszahlen schließen
  diese Tests ein.

### Installationstest (Windows Sandbox)

Was der Rechner eines neuen Benutzers durchläuft - `start.cmd` bietet Python an (und winget, das in der Sandbox fehlt), die `.venv`, und
`tools/install_requirements.py` (der Knopf **Install missing...** des Fensters) - wird auf einem frischen Windows in der
[Windows Sandbox](https://learn.microsoft.com/windows/security/application-security/application-isolation/windows-sandbox/) getestet:

    python tools/make_release.py --no-git                  # das zu testende Zip: dist/sjj-rocksmith-<Version>.zip
    python tests/sandbox/run_sandbox.py                     # installiert dotnet git wwise (Standard)
    python tests/sandbox/run_sandbox.py --items dotnet git wwise jdk demucs   # auch die optionalen

Das Sandbox-Fenster öffnet sich und arbeitet von selbst (`tests/sandbox/bootstrap.ps1`: Entpacken,
`start.cmd --cli --help` mit der Antwort „Y“, die Installationen, die Anforderungs-Suchfunktionen des Fensters); das Skript
wartet, gibt jeden Schritt und jede Anforderungszeile aus, schließt die Sandbox und endet mit 0, wenn jeder Schritt
gelang und die Zeile jedes installierten Punkts grün ist. Wwise selbst bleibt immer rot (seine Lizenz akzeptierst du
selbst; nur seine Visual-C++- und DirectX-Laufzeiten werden installiert, die DirectX-Laufzeit prüft eine eigene Zeile des
Tests). Die Protokolle jedes Laufs bleiben in `testData/sandbox/<Zeit>/out/`. Die Administrator-Rückfragen sind in
der Sandbox abgeschaltet (niemand ist da, der sie bestätigt), ebenso die intelligente App-Steuerung (auch ein echter
Benutzer muss sie ausschalten, siehe oben; in der Sandbox ließ ihr Evaluierungsmodus außerdem die Signaturprüfung jedes
MSI-Pakets 2 Minuten warten).

Voraussetzungen: Windows 10/11 **Pro oder Enterprise** mit eingeschalteter Windows-Sandbox-Funktion (als Administrator:
`Enable-WindowsOptionalFeature -Online -FeatureName Containers-DisposableClientVM -All`, dann ein Neustart;
Virtualisierung im BIOS aktiviert), Internet, etwa 10 GB freier Speicher und 8 GB Arbeitsspeicher für die Sandbox. Es
läuft immer nur eine Sandbox; sie hat keine GPU, daher wird der CUDA-Zweig der Demucs-Installation nicht getestet. Nicht
Teil von `run_coverage.py` (seine eigenen Unit-Tests, `tests/test_run_sandbox.py`, schon).

### Tests der Android-App

    cd android
    ./gradlew coverageCheck        # JDK 17: Unit-Tests (Robolectric + JUnit 4) + JaCoCo, schlägt unter den obigen Zielen fehl
    ./gradlew testDebugUnitTest    # nur die Tests

Die Tests (`android/app/src/test/`) laufen auf der JVM mit Robolectric: Die Activity wird aufgebaut und
durchgeklickt, der Player-Thread läuft auf dem Shadow-`AudioTrack`, `decode()` auf dem Shadow-`MediaExtractor` /
`MediaCodec` (der „Codec“ reicht PCM durch), der EPUB-/Seiten-Textparser und sein Cache sind echt, jw.org ist ein Fake-
`URLStreamHandler`, und der Downloads-Provider des Zip-Exports ist ein Fake-`ContentProvider`. Der HTML-Bericht ist
`android/app/build/reports/jacoco/coverageReport/html/index.html`. Aktuell: 99,8 % Zeilen / 97,6 % Zweige
(168 Tests, etwa 35 s).

### Mutationstests

    tests/run_mutation.sh                # Linux / WSL; braucht ein venv mit requirements.txt, mido, pytest-xdist, mutmut>=3
    tests/run_mutation.sh "sjjrs.tapsync*"   # nur einige Mutanten
    FRESH=1 tests/run_mutation.sh        # ein voller Lauf von vorn (etwa 4,5 Stunden)
    cd android && ./gradlew mutationTest # die Android-App (PIT; -PpitClasses=hu.sjj.tapmarker.WebText* für eine Klasse)

`run_mutation.sh` kopiert das Projekt nach `~/sjj-mut` (mutmut will `src/`), mutiert jedes Modul von `tools/`, führt
die schnellen Tests gegen jeden Mutanten aus und gibt die Überlebenden aus (die `real_data`-Tests laufen nicht mit,
daher erscheint Code, den nur sie prüfen - vor allem `sjj_extract.py` -, als "no tests").
`python tests/mutation_report.py --mutmut-dir ~/sjj-mut` (in WSL) macht aus beiden Ergebnissen
`docs/mutation-report.md` und eine Arbeitsliste kleiner Schritte, `docs/mutation-steps/`, die
`tests/mutation_agents.py` mit Claude-Agenten ohne Oberfläche abarbeiten kann; die erledigte Liste wird gelöscht (die
von 2026-11: 211 Schritte, siehe die Git-Historie). Nicht tötbare Mutanten werden dauerhaft in
`docs/mutation-equivalent.md` festgehalten, damit ein späterer Bericht sie nicht erneut aufführt.

Was WSL braucht (verwendet wird Ubuntu 24.04): Python 3.12 mit einem venv unter `~/venv` (`VENV=` für ein anderes) mit
`requirements.txt`, `mido`, `pytest`, `pytest-xdist` und `mutmut>=3`, dazu Xvfb (`sudo apt install xvfb xauth`). Die
GUI-Tests öffnen echte Tk-Fenster; das Skript führt mutmut unter `xvfb-run` aus, einer Anzeige ohne Fenstermanager, auf
der Fenstergrößen und -positionen exakt sind. Ohne Xvfb öffnen sie sich auf der Anzeige von WSLg, deren Fenstermanager
die Fenster unter der Last eines Mutationslaufs verspätet platziert und skaliert; dann werden die Tests, die
Fenstergeometrie messen, ausgelassen (das Skript meldet es). Zwei Tests funktionieren nur auf dem Windows-Desktop und
werden immer ausgelassen: der Release-Test des echten Git-Checkouts und der maximierte Fensterzustand.

## Ein Release erstellen

    python tools/make_release.py              # dist/sjj-rocksmith-<version>.zip und der Tag v<version>
    python tools/make_release.py --no-git     # nur das Zip bauen, um es anzusehen

Schreibe zuerst den Abschnitt `## <Version>` der `CHANGELOG.md` und committe alles: Das Skript hält an bei einem unsauberen
Arbeitsverzeichnis, einer fehlenden Release-Notiz oder einer Version, die schon ihr Zip oder ihren Tag hat; erhöhe
daher für jedes Release `VERSION`. Das Zip enthält nur von git verfolgte Dateien: den Python-Code, den die Skripte von
start.cmd importieren oder starten (keine Tests, keine Entwicklungshelfer wie `render.py`), die Android-Quellen ohne
ihre Tests, die verfolgten Dateien von `data/` (Tap-Dateien, Hashes der Aufnahmen), `start.cmd`, `requirements.txt`,
`VERSION`, `sjj_config.json`, die Lizenz und diese README mit ihren Übersetzungen (jedes Dokument als HTML-Seite), dem Übersichtsdiagramm und den
beschrifteten Bildern der Fenster (`docs/wireframe-*`, `docs/package-editor-wireframe.*`, `docs/default-packages.*`) sowie die
Release-Notizen. Es wird nichts gepusht: `git push --follow-tags`.

## Mitmachen

Hilfe ist in vier Bereichen willkommen. Issues und Pull Requests gehen an
[github.com/liptga/sjj-rocksmith](https://github.com/liptga/sjj-rocksmith/issues).

* **Tap-Dateien korrigieren.** In einigen Liedern sind einzelne Stellen in Rocksmith zu früh oder zu spät: die Taps sind
  dort ungenau. Korrigieren lassen sie sich im Tap-Fenster des PC-Programms oder in der Android-App (siehe
  [Tappen](#tappen); **Edit** öffnet eine vorhandene Tap-Datei, mit `tools/tap_check.py` lässt sich das Ergebnis anhören).
  Die korrigierten Tap-Dateien (`data/mp3/sjjm_H_NNN_marks.txt`, oder **Export zip** der App bzw. des Fensters) bitte
  gezippt in einem GitHub-Issue oder als Pull Request einreichen. Wenn ich die Korrekturen geprüft habe, kommen sie in
  die nächste Version.
* **Ein Review des Python-Codes**, wenn du professionell in Python programmierst. Erkenntnisse bitte als Pull Request oder
  als Issue in freiem Text einreichen. Das Projekt ist ein Vibe-Coding-Projekt (mit Claude Code geschrieben), hält sich
  aber an messbare Maßstäbe: die Tests decken 99,6 % der Zeilen und 98,7 % der Verzweigungen von `tools/` ab (das
  erzwungene Minimum ist 90 % / 80 %, siehe [Tests](#tests)); das Mutation Testing hat 97,9 % von 29 051 Mutanten des
  Python-Codes und 95,6 % der Mutanten der Android-App getötet, die Überlebenden wurden seitdem abgearbeitet
  ([Mutationstests](#mutationstests)); ein lokaler SonarQube-Scan fand keine Bugs, keine Schwachstellen und keine
  Security Hotspots, und seine 465 Code Smells wurden alle abgearbeitet. Ganz schlecht kann der Code also hoffentlich
  nicht sein.
* **Ein musikalisches Review der Arrangements**, wenn du Musiker bist: falsch gelesene Noten, musikalisch unlogische
  Stellen, Verbesserungsideen, für jede Instrumentenstimme. Am besten als GitHub-Issue in normaler Sprache: welches
  Lied, welches Arrangement, welcher Takt und welche Note darin, und was daran falsch ist oder was du stattdessen
  spielen würdest. Bitte wegen des Urheberrechts **keine Bilder der Noten oder des Liedtextes** in ein Issue stellen:
  Lied-, Takt- und Notennummer genügen.
* **Weitere Sprachen.** Das Programm kennt die ungarische, englische und deutsche Ausgabe; wenn jemand eine weitere
  Sprache möchte, kann sie auf Wunsch aufgenommen werden. Bitte ein GitHub-Issue mit der Sprache eröffnen und, wenn du
  mithelfen magst (Texte prüfen, Tappen, Testen), das dazuschreiben.

Ich versuche, Issues schnell zu bearbeiten; wie schnell, hängt davon ab, wie viele es sind und wie viel Zeit ich habe.

## Weitere Dokumente

* `docs/technicalDecisions.md` - alles, was versucht wurde, um die Noten mit den Aufnahmen abzugleichen, und warum
  das Timing getappt wird; der gelöschte Code liegt nur in der privaten Git-Historie des Entwicklers.
* `docs/android-tap-marker.md` - die Android-Tap-App: Bildschirme, Tap-Dateiformat, wie ihre Dateien auf den PC
  gelangen.
* `CLAUDE.md` - kurze Karte des Projekts für den Coding-Assistenten; die Details pro Bereich stehen in seinen Skills
  (`.claude/skills/<Bereich>/SKILL.md`).
