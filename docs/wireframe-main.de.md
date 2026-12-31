# Hauptfenster - Wireframe und Abläufe

[English](wireframe-main.md) | [Magyar](wireframe-main.hu.md) | **Deutsch**

Der Wireframe ist `docs/wireframe-main.de.html` (im Browser öffnen; über einer roten Markierung schweben oder sie
anklicken zeigt ihre Anmerkung, die zwei Schaltflächen über dem Fenster schalten es zwischen „Resources downloaded“ und
„Before the download“ um). Diese Datei beschreibt, was jeder Teil davon tut. Der Code ist `App` in `tools/sjj_gui.py`,
mit der Liedliste in `tools/sjjgui/songtable.py`, dem Panel für die Arrangement-Vorschau in `tools/sjjgui/playerpanel.py`, den
Prüfungen der Voraussetzungen in `tools/sjjgui/requirements.py`, den Zeileninhalten in `tools/sjjgui/songs.py` und den
Dialogen in `tools/sjjgui/dialogs.py`. Die Beschriftungen des Fensters zeigt der Wireframe so, wie das Programm sie
(englisch) ausgibt.

## Bildschirmablauf

1. **Vereinbarung -> Voraussetzungen -> Sprache -> Download resources -> Liedliste -> START -> Open Rocksmith folder.**
   Bei jedem Start kommt zuerst die Vereinbarung zur persönlichen Nutzung ([wireframe-agreement.de.html](https://liptga.github.io/sjj-rocksmith/docs/wireframe-agreement.de.html));
   lehnt man sie ab, endet das Programm. Dann werden die Voraussetzungen geprüft; sind alle nötigen erfüllt, werden die
   Sprachschaltflächen aktiviert (die zuletzt gewählte Sprache wird wiederhergestellt). Eine Sprache, deren Material
   noch nicht heruntergeladen ist, aktiviert nur „Download resources“; ist es da, erscheint die Liedliste, START baut
   die ausgewählten Lieder und „Open Rocksmith folder“ zeigt die fertigen Pakete, die in den `dlc`-Ordner des Spiels
   kopiert werden.

## Anmerkungen zum Fenster

2. **Titel und Fenstergröße** - „sjj-rocksmith (V&lt;version&gt;)“. Das Fenster ist beim ersten Mal 1280 x 760; Position,
   Größe und maximierter Zustand werden beim Schließen gespeichert und beim nächsten Start wiederhergestellt
   (`place_window` / `save_window`, Schlüssel `main`). Die Mindestgröße folgt den Bedienelementen: der obere Teil ist nie
   niedriger, als die linke Spalte braucht, die Liedliste nie schmaler als 500 px, die Konsole nie niedriger als drei
   Zeilen.
3. **Voraussetzungen** - eine Zeile pro Voraussetzung: Audiokinetic Wwise, .NET SDK, Git (DLC Builder selbst wird nicht
   gebraucht). Ein grünes ✔ und der Name mit der gefundenen Version, oder ein rotes ✘ und was nicht stimmt („not
   found“, „too old“, „too new“, „version unknown“, jeweils mit der nötigen Version). Die letzte nötige Zeile, **Smart
   App Control**, ist eine Windows-Einstellung, kein Programm: erfüllt, wenn sie aus ist, im Evaluierungsmodus ist oder
   es sie auf diesem Windows nicht gibt, rot, wenn sie an ist (sie würde den Paketbauer blockieren; ihre Info sagt,
   warum und wie man sie ausschaltet). Jedes Ergebnis wird auch in die Konsole geschrieben. Solange eine Zeile rot ist,
   die `tools/install_requirements.py` installieren kann, steht unten im Kasten eine Schaltfläche **Install
   missing...**: sie listet jeden solchen Punkt auf, mit dem, was sie herunterlädt, woher und wie groß (die nötigen und
   Demucs angekreuzt, die anderen optionalen nicht), und installiert die angekreuzten in der Konsole; danach werden die
   Zeilen erneut geprüft. Wwise selbst (das eigene Audiokinetic-Konto des Benutzers) installiert sie nie; das Android
   SDK (ohne Android Studio) nur, wenn es angekreuzt ist, womit seine Lizenz akzeptiert wird.
4. **Android app (optional)** - die Zeilen für das Java JDK und das Android SDK (build-tools), unter einem grauen
   Label. Sie werden nur zum Bauen der Android-Tap-App gebraucht; eine fehlende blockiert nie die Rocksmith-Pipeline
   (ihr Text endet auf „- optional, only for the Android app“, und die Konsole sagt, dass die App nicht gebaut werden
   kann).
   **Recording's bass (optional)** - die Zeile Demucs (Python venv): die `python.exe` von `beat.python` (oder eine mit
   der Schaltfläche gewählte), die demucs, librosa und soundfile importieren kann. Ohne sie entfallen die Bass-Arrangements
   der Aufnahme (`bass_stem`, `rhythm_stembass`); ihr Infotext erklärt Demucs, die Installationszeilen (CPU und CUDA)
   und was ohne sie fehlt. START wartet nie darauf; ein gewähltes Python erreicht die Pipeline als `SJJ_BEAT_PYTHON`.
5. **Info-Schaltfläche ⓘ** - nur bei einer Zeile, die nicht erfüllt ist. Öffnet den Infodialog der Voraussetzung
   (Anmerkung 24).
6. **Sprache** - Ungarisch, Englisch, Deutsch in einer Zeile. Deaktiviert, bis jede nötige Voraussetzung erfüllt ist.
   Die Wahl stoppt den Arrangement-Vorschau-Player, wenn sich die Sprache ändert, merkt sich die Wahl und zeigt die Liedliste dieser
   Sprache (oder den Zustand „nicht heruntergeladen“).
7. **Download-Markierungen** - hinter jeder Sprache ein grünes ✔ (alles Material dieser Sprache ist heruntergeladen)
   oder ein rotes ✘; ein Tooltip beim Darüberfahren sagt, welches: „All resources of this language are downloaded.“ oder
   „Not (completely) downloaded yet: press "Download resources".“
8. **Download resources** | **Generate Arrangement Preview** (eine Zeile) - die erste führt `make_all.py` vom Schritt `pdf` bis
   `jwpub` aus (das Liederbuch-PDF und die JW-Library-Datei) und dann von `mp3` bis `text` (die Aufnahmen, ihre
   Metadaten und die Liedtexte); fertige Dateien bleiben erhalten, ein fehlgeschlagener Download lässt sich also einfach
   neu starten. Die zweite richtet nur die ausgewählten Lieder neu an ihren Tap-Dateien aus und baut das Audio der
   Arrangement-Vorschau neu (`make_all.py --to-step align`), ohne die langsamen Prüfungen und das Verpacken: zum erneuten Anhören
   direkt nach der Korrektur einer Tap-Datei. Braucht das Material und mindestens ein ausgewähltes Lied.
9. **⚙ Packages** und **Package for** (eine Zeile) - ⚙ Packages öffnet den modalen Paket-Editor
   ([package-editor-wireframe.de.html](https://liptga.github.io/sjj-rocksmith/docs/package-editor-wireframe.de.html)); seine Abdeckungstexte stammen aus den
   erzeugten Berichten der gewählten Sprache. Das Speichern eines geänderten Layouts löscht nur die erzeugten Dateien
   der geänderten Pakete, schreibt die Paketdatei des Benutzers und baut die Paketspalten neu auf (Anmerkung 18).
   Deaktiviert, solange ein Job, das Tap-Fenster oder eine Kalibrierung läuft. Package for: PC und/oder Mac (die Pakete
   `_p.psarc` / `_m.psarc`), wird gemerkt. START braucht mindestens eins.
9a. **Short-scale bass** - für einen Bass mit kurzer Mensur (standardmäßig aus, wird gemerkt, grau, solange ein Job
   läuft; `make_all.py --bass-short-scale`): die Bassstimmen werden für eine Hand gegriffen, die auch unterhalb des 7.
   Bundes vier Bünde überspannt (sonst drei), und die mit Fingersatz (`bass_melody_expr`, `bass_arp`) schreiben dort einen
   Finger pro Bund statt Simandls 1-2-4; die hohen Arpeggios gehen bis zum 19. Bund (sonst bis zum 21.). Das Symbol ⓘ
   daneben erklärt das (Tooltip beim Darüberfahren, ein kleines Fenster mit Close bei Klick, Enter, Leertaste oder F1).
   Eine Änderung erzeugt die Lieder neu.

11. **START** | **Open Rocksmith folder** (eine Zeile) - START führt die ganze Pipeline aus (`make_all.py --lang=<lang>
    --platforms=<platforms> <songs>`: Noten, Ausrichtung an den Taps, Prüfungen, Rocksmith-Pakete) für die ausgewählten
    Lieder. Braucht das Material, mindestens ein ausgewähltes Lied und eine Plattform (sonst ein Meldungsfenster,
    Anmerkung 26). Fertige Schritte werden übersprungen, es entsteht also nur, was fehlt oder sich geändert hat. Open
    Rocksmith folder öffnet `data/V<version>/dlc/<lang>/` im Explorer; aktiviert, wenn dort eine `.psarc` liegt. Nach
    einem erfolgreichen START sagt die Konsole, wo die Pakete sind.
13. **Playing Arrangement Preview** - das Abspielsymbol einer Liedzeile (Anmerkung 17) spielt die Lead-Arrangement-Vorschau ab; das Label
    zeigt Nummer und Titel des Liedes, eine Auswahlliste die Vorschau jedes Arrangements des Liedes (eine Wahl wechselt
    die Spur an derselben Stelle und behält den Pausenzustand), zwei Lautstärkeregler (0 - 100 %, je mit einem
    Lautsprechersymbol): **Recording** (zuerst 70 %) und **Part** (das Metronom und das synthetisierte Instrument, zuerst
    100 %), die sofort wirken, beim Spurwechsel bleiben und gemerkt werden - die Stimme lauter und die Aufnahme leiser
    stellen, um das Arrangement besser zu hören, oder die Stimme auf 0, um nur die Aufnahme zu hören -, dann die Zeit,
    eine Suchleiste, Pause / Weiter und Stopp. Spurliste, Suchleiste und Schaltflächen sind deaktiviert, solange nichts
    spielt. Ein von einer älteren Version erzeugtes Lied hat keine eigene Aufnahmedatei: seine Spur spielt allein.
14. **Build** / **Show** (unter der Liedliste, zwischen „Android Tap app:“ und Export zip) - baut die Android-Tap-App
    einmal pro Programmversion (`tools/build_apk.py`, in `data/V<version>/apk/`) und öffnet ihren Ordner. Build ist
    aktiviert, wenn das optionale JDK und das Android SDK gefunden werden (im Wireframe deaktiviert: das JDK fehlt). Ist
    die App gebaut, heißt die Schaltfläche Show, braucht keine Werkzeuge und öffnet nur den Ordner.

### Die Liedliste

Eine Zeile pro Lied (1-164) der gewählten Sprache. Die Zeilenfarbe ist ihr Status: grün `ok`, orange `check`, rot
`error`, grau `no taps`, lila `stale taps`; jede zweite Zeile hat einen grauen Hintergrund.

15. **Kontrollkästchen-Spalte** - mit welchen Liedern START und Generate Arrangement Preview arbeiten (zuerst alle, pro Sprache
    gemerkt). Die Kopfzeile ist ein Kontrollkästchen mit drei Zuständen (☐ keins, ☑ alle, ⊟ einige); ein Klick wählt
    alle aus oder hebt die Auswahl auf, wenn alle ausgewählt sind. Ausgegraut, solange ein Job läuft.
16. **Tap File** - ✔, wenn das Lied eine Tap-Datei hat, ✘, wenn nicht; ein Klick (Handcursor) öffnet das Tap-Fenster
    des Liedes: die Aufnahme wird im Hintergrund geladen, dann wird Continue / Edit / Start over gefragt, wenn es schon
    Taps gibt. Bei einem Audioausgang ohne Tap-Kalibrierung öffnet sich zuerst das Kalibrierfenster. Siehe den
    Wireframe zum Tappen ([wireframe-tapping.de.html](https://liptga.github.io/sjj-rocksmith/docs/wireframe-tapping.de.html)). Die Liste wird aktualisiert, wenn
    das Tap-Fenster schließt.
17. **Play** - ▶, wenn die Arrangement-Vorschau des Liedes existiert (nicht bei veralteten Taps); ein Klick spielt sie im Panel ab
    (Anmerkung 13).
18. **Paketspalten** - eine Spalte pro konfiguriertem Paket, in der Reihenfolge der Konfiguration, mit dem Namen des
    Pakets als Kopf (der Wireframe zeigt den eingebauten Standardsatz: Blue, Orange, Yellow, Red, Purple, Brown, Green, Teal, White, Lavender, Khaki, Olive, Pink, Mint, Coral, Lime, Slate). Eine Zelle zeigt das der Farbe des Pakets nächstliegende farbige Unicode-Quadrat, wenn die
    `.psarc` dieses Pakets für das Lied im DLC-Ordner liegt (leer bei veralteten Taps). Ein Klick auf ein Quadrat
    (Handcursor) öffnet das Paket-Popup (Anmerkung 25).
19. **Title, Arrangements, Status, Problems** - der Titel (im Wireframe Platzhalter), die Arrangement-Anzahlen aus dem
    Bericht des Liedes („lead, 9*rhythm, 8*bass, vocal“: die Varianten, die die Pipeline gebaut hat), der Status und die
    Gründe eines Status `check` / `error` / `no taps` / `stale taps`. Title und Problems dehnen sich mit dem Fenster; die
    Liste scrollt seitwärts, wenn sie schmaler ist als ihre Spalten.
20. **Debug** - „open“, wenn die Tap-Prüfseite des Liedes existiert; ein Klick öffnet sie im Browser.
21. **Unter der Liste** - der Hinweis „Click ✔ / ✘ in the Tap File column ...“, **Calibration** (listet die gespeicherten
    Tap-Kalibrierungen pro Audioausgang auf und kalibriert den aktuellen; Wireframe zum Tappen) und „Android Tap app:“
    **Export zip** (jede Tap-Datei in die Wurzel einer Zip-Datei, vorher ein Dateidialog) / **Import zip** (die
    Tap-Dateien in der Wurzel einer Zip-Datei, nach der Bestätigung aus Anmerkung 27).

### Konsole

22. **Trenner** - durch Ziehen teilt man die Höhe zwischen dem oberen Teil und der Konsole auf; ein schrumpfendes Fenster
    nimmt der Konsole nur bis zu ihren drei Zeilen Höhe weg.
23. **Konsole** - jede Meldung des Fensters (Ergebnisse der Voraussetzungen, welcher Job läuft, wo das Ergebnis liegt)
    und die Ausgabe der Kommandozeilenwerkzeuge, die es startet und die als eigene Prozesse nacheinander laufen. Solange
    ein Job läuft, ist das Fenster beschäftigt: alle Schaltflächen außer den Info-Schaltflächen, die Sprach- und
    Plattformwahl und die Kontrollkästchen sind deaktiviert; die Liste aktualisiert sich alle 5 s selbst. Der Text wird mit
    Uhrzeit auch in `data/logs/sjj_<Datum>_<Zeit>.log` gespeichert (`tools/sjjgui/logfile.py`); nach einem fehlgeschlagenen Job
    nennt die Konsole die Datei.

## Dialoge

24. **Info zur Voraussetzung** (`InfoDialog`, 620 x 440, Titel = Name der Voraussetzung) - die Statuszeile fett, die
    Installationshilfe (Links öffnen sich im Browser, jede Befehlszeile hat eine Schaltfläche Copy, die sie kopiert und
    1,5 s lang „Copied“ zeigt), **Choose location...** (nicht bei der Zeile Smart App Control; ein Datei- oder
    Ordnerdialog; ein gewählter Pfad wird gemerkt und die Voraussetzungen werden erneut geprüft), **Check again** und
    **Close**.
25. **Paket-Popup** (`PackagePopup`, 560 x 360, Titel „&lt;name&gt; package“) - „Song N - title“, der Name des Pakets,
    dann jedes Arrangement, das dieses Paket für das Lied spielt (Lead, Bonus Lead, Rhythm, Bonus Rhythm, Bass, Bonus
    Bass, mit der Beschreibung seiner Variante) und Vocal; die Beschriftungen sind fett. **Close**.

### Meldungsfenster

26. **Nothing selected** (START oder Generate Arrangement Preview ohne ausgewähltes Lied) und **No platform** (START ohne PC
    oder Mac).
27. **Export / Import** - Export: ein Speichern-Dialog (Standard `sjj_tap_files_<date>_<time>.zip` in Downloads), dann
    ein Infofenster, wenn es keine Tap-Dateien gibt, oder ein Fehlerfenster, wenn die Zip-Datei nicht geschrieben
    werden kann. Import: ein Öffnen-Dialog, ein Fehlerfenster bei einer unlesbaren Zip-Datei, ein Infofenster, wenn
    ihre Wurzel keine Tap-Datei enthält, sonst die Ja / Nein-Frage, wie viele vorhandene Tap-Dateien überschrieben
    werden (und wie viele davon abweichen).
28. **Packages** - nach dem Speichern im Paket-Editor, wenn einige erzeugte Dateien eines geänderten Pakets nicht
    gelöscht werden konnten (in Benutzung); das Speichern geht weiter.
29. **Song N** - das Lied lässt sich nicht zum Tappen öffnen (fehlende oder nicht dekodierbare Aufnahme); der Fehler
    wird auch protokolliert.
30. **Quit** - Schließen des Fensters, während ein Job läuft: Ja stoppt den ganzen Prozessbaum des Jobs und schließt das
    Fenster, Nein lässt es offen. Ein offenes Tap- oder Kalibrierfenster fragt zuerst nach seinen ungespeicherten Taps.
31. **Install missing requirements** (`InstallDialog`, 680 x 560, der Button **Install missing...**) - je fehlende, vom Programm
    installierbare Voraussetzung ein Kontrollkästchen, mit dem, was geladen wird, woher und wie groß; die erforderlichen und
    Demucs sind angehakt, die anderen optionalen (Java JDK, Android SDK) nicht. Darunter ein Hinweis, dass alles ohne
    weitere Fragen installiert wird (winget akzeptiert die Lizenzen, manche Installer verlangen Administratorrechte, für Wwise
    selbst braucht man ein eigenes Konto, das Anhaken des Android SDK akzeptiert dessen Lizenz). **Install** (deaktiviert,
    solange nichts angehakt ist) führt die Installation in der Konsole aus und prüft die Voraussetzungen erneut; **Cancel**.

## Kein urheberrechtlich geschützter Inhalt

Jeder Liedtitel im Wireframe ist ein Platzhalter („Song title 001“, ...), und die Statustexte sind die des Programms
selbst. Er enthält keinen Liedtext und keinen Text, kein Logo und kein Bild von jw.org; `tests/test_wireframes.py`
prüft das für jeden Wireframe.

---

Ändert sich der Wireframe, müssen alle drei Sprachen angepasst werden: `wireframe-main.html`, `.hu.html`, `.de.html`
und die zugehörigen `.md`-, `.hu.md`- und `.de.md`-Dateien.

## Fortschrittsbalken

32. **Fortschrittsbalken** - eine Zeile über der Konsole, über die volle Breite des Fensters, für jede Arbeit von
    **Download resources**, **Generate Arrangement Preview** und **START** (und der Installer). Links: was das Programm
    gerade tut, z. B. "Step 10/12: Arrangements from the taps - song 62 (60/164)"; der gefüllte Teil und die Prozentzahl
    zeigen, wie viel der GESAMTEN Arbeit der Schaltfläche fertig ist; rechts: wie lange sie schon läuft und, ab einigen
    Prozent, eine grobe Schätzung der Restzeit. Die Kommandozeilenwerkzeuge melden ihren Fortschritt mit
    `##PROGRESS <Anteil> <Text>`-Zeilen auf ihrer Ausgabe (`tools/sjjrs/progress.py`), die der `JobRunner` aus dem
    Konsolentext nimmt; ein Werkzeug bildet seinen eigenen Fortschritt auf den Teil des Balkens ab, den sein Elternprozess
    ihm gab (`SJJ_PROGRESS_RANGE`). Jedes Werkzeug zählt die Lieder, die es erledigen muss, daher ist der Balken innerhalb
    eines Schritts genau; die Anteile der Schritte sind aus einem gemessenen vollständigen Lauf geschätzt (`STEP_FIXED`,
    `STEP_PER_SONG` in `tools/make_all.py`). Von der Kommandozeile gestartet schreiben die Werkzeuge keine solchen Zeilen.
