# Tap-Fenster und Tap-Kalibrierung - Wireframe und Abläufe

[English](wireframe-tapping.md) | [Magyar](wireframe-tapping.hu.md) | **Deutsch**

Der Wireframe ist `docs/wireframe-tapping.de.html` (im Browser öffnen; über einer roten Markierung schweben oder sie
anklicken zeigt ihre Anmerkung, die zwei Schaltflächen über dem Tap-Fenster schalten es zwischen „angehalten“ und
„spielt“ um). Diese Datei beschreibt, was jeder Teil davon tut. Der Code ist `TapWindow`, `ButtonDialog` und
`choose_start` in `tools/tap_marker.py`, `CalibrationWindow`, `OutputGuard` und `CalibrationsDialog` in
`tools/tap_calibration.py`, die Regeln der Tap-Liste in `tools/sjjrs/tapedit.py` und die Berechnung des Versatzes in
`tools/sjjrs/calibration.py`; die Seite des Hauptfensters ist `App.open_tap_window` / `App.calibrate` /
`App.show_calibrations` in `tools/sjj_gui.py`. Der Hintergrund steht im Skill `tap-marking-checks`.
Die Beschriftungen der Fenster zeigt der Wireframe so, wie das Programm sie (englisch)
ausgibt.

## Wie das Tappen funktioniert

Der Benutzer hört die Aufnahme eines Liedes und tappt jeden Toneinsatz nach Gehör (Leertaste oder Maustaste). Die Taps
sind das Timing der Rocksmith-Arrangements des Liedes: die Pipeline legt die Noten der Partitur auf sie
(`sjjrs.taps`, `sjjrs.plan`). Ein Tap erhält die Position, die im Moment des Tastendrucks **hörbar** war, nicht die
Position, die der Audio-Callback erreicht hat: die DAC-Zeiten des Streams werden pro Puffer protokolliert und
interpoliert (`sjjrs.playpos.heard_position`), und unter Windows wird auch die Zeit abgezogen, die das Tastenereignis
in der Warteschlange von Tk gewartet hat. Darüber hinaus wird die eigene Reaktionsverzögerung des Benutzers am
aktuellen Audioausgang abgezogen: sie ergibt sich aus der gespeicherten **Kalibrierung** des Ausgangs und dem
Beat-Straffheits-Wert des Liedes (`calibration/song_beat_scores.json`) (`calibration.tap_offset_ms`). Die gespeicherte
Tap-Datei enthält daher absolute Toneinsätze. Derselbe Tap-Bildschirm existiert in der Android-App
(`docs/android-tap-marker.md`); beide bearbeiten eine Tap-Datei nach denselben Regeln.

**Versehentliche Taps** werden in diesem Fenster nicht korrigiert. Ein Tap, der näher als 20 ms an einem vorhandenen
liegt, wird als Doppeltap ignoriert (`tapedit.DOUBLE_TAP_S`); alles andere bleibt so, wie getappt wurde. Die Reparatur
geschieht später in der Pipeline (`sjjrs.tap_fix`): innerhalb einer gesungenen Zeile ist das Tempo fast konstant, ein Tap,
der weit von der Geraden durch die Taps seiner Nachbarn (nach Partiturposition) liegt, wird daher durch den Wert dieser
Geraden ersetzt; ein später Tap auf der letzten Note einer Zeile wird nur gemeldet (es könnte ein Ritardando sein), und
eine Datei mit genau einem überzähligen Tap verliert diesen Tap. `tools/tap_check.py` meldet, wie gut das Ergebnis zur
Aufnahme passt. Ein fehlender Tap oder mehrere überzählige müssen hier von Hand korrigiert werden.

## Das Tap-Fenster (Anmerkungen 1-18)

1. **Titel** - „Tap song N: <title>“; bei einem kalibrierten Ausgang ergänzt er sich nach dem ersten Play um „(taps
   corrected by -38 ms, <output>)“: die von jedem Tap abgezogene Korrektur und der Ausgang (`outputdev`-Schlüssel
   `<host API>: <device>`), zu dem sie gehört. Das Fenster ist ein modales `tk.Toplevel`, beim ersten Mal 1200 x 800,
   mindestens 800 x 500.
2. **Erste Schaltflächenzeile** - **&#x25C0; Back** (schließen ohne Speichern, Anmerkung 18), **Play / Stop**, **Save**
   (Anmerkung 14), **Click: on / off** (ein kurzer 1,8-kHz-Klick bei jedem früheren Tap während des Spielens,
   standardmäßig an: so hört der Benutzer, ob die Taps auf den Noten sitzen) und die Skala **Speed** von 0,1 bis 1,0 in
   Schritten von 0,05. Eine niedrigere Geschwindigkeit ändert auch die Tonhöhe (einfaches Resampling); die Taps bleiben
   trotzdem exakt, da die Position nach der Wanduhr berechnet wird. Play kurz vor dem Ende beginnt von vorn; am Ende des
   Liedes stoppt die Wiedergabe und die Position geht an den Anfang zurück.
3. **Zweite Zeile** - **Continue** (spielt ab 2 s vor dem letzten Tap), **Start over** (fragt, Anmerkung 16, löscht dann
   jeden Tap und spielt von vorn), **&#x23EE; / &#x23ED;** (zum vorigen / nächsten Tap), **Delete** (die Taps des Bereichs,
   Anmerkung 7).
4. **Das Bild** - das Spektrogramm der Aufnahme (im Wireframe eine allgemeine Zeichnung), in Kacheln zerlegt, die einmal
   gezeichnet und beim Scrollen nur verschoben werden. Im angehaltenen Zustand bewegen Ziehen oder das Mausrad (0,25 s
   pro Schritt) die Position; ein Maustastendruck beim Spielen ist ein Tap.
5. **Die grüne „Jetzt“-Linie** - ein Drittel von links; über die Fensterbreite sind sechs Sekunden des Liedes sichtbar. Was
   unter der Linie liegt, wird gerade gehört.
6. **Tap-Linien** - jeder Tap ist eine graue Linie. Im angehaltenen Zustand ist der Tap, der der Jetzt-Linie innerhalb
   von 0,5 s am nächsten liegt, **ausgewählt** (dick, gelb): der Bereich „this“ wirkt auf ihn.
7. **Bereich und Verschieben** - „Scope: this“ schaltet zwischen `this` (der ausgewählte Tap), `this+next` (er und jeder
   spätere Tap) und `all` um. &minus;50 / &minus;10 / +10 / +50 verschieben die Taps des Bereichs um so viele
   Millisekunden; ein verschobener Tap überholt nie seine Nachbarn. Delete mit `this` löscht sofort; bei den anderen
   Bereichen fragt es zuerst („5 taps will be deleted. Are you sure?“). Ohne ausgewählten Tap zeigt eine
   Bereichsbearbeitung in der Hinweiszeile „Drag the view so that a tap lies on the green line.“
8. **Hinweiszeile** - gelber Text unter den Schaltflächen für 2 s, z. B. „Editing works only while playback is stopped.“,
   wenn beim Spielen eine Bearbeitungsschaltfläche gedrückt wird (der Zustand „spielt“ des Wireframes).
9. **Infofeld** - die Anzahl der Taps, die Position (mm:ss.mmm), „&#x25B6; #87“ für den ausgewählten Tap (nur im
   angehaltenen Zustand) und die letzten drei Taps im Zeilenformat der Tap-Datei.
10. **Textzeilen** - die vorige, die aktuelle (fett, weiß) und die nächste Zeile des Liedes an der Position, aus den
    Zeilenmarkern von jw.org und den Liedtexten der GUI-Sprache (hier Platzhalter-Silben). Ohne Markerdaten: „(no
    paragraph sync data for this song)“; ohne Text: „(no lyrics text for this song)“.
11. **Suchleiste** - zeigt die Position; Ziehen pausiert die Wiedergabe, die beim Loslassen an der neuen Position
    weiterspielt.
12. **Fenstergröße** - Position, Größe und maximierter Zustand werden gemerkt (`tap` in den GUI-Einstellungen). Solange
    das Fenster offen ist, läuft das Programm mit hoher Priorität und einem 1-ms-Timer, damit das Scrollen flüssig bleibt.
13. **Tastatur** - die Leertaste ist an jedes Element des Fensters gebunden und drückt nie eine fokussierte
    Schaltfläche: beim Spielen ist sie ein Tap, im angehaltenen Zustand bewirkt sie nichts. Escape = &#x25C0; Back.
14. **Save** - stoppt die Wiedergabe, schreibt `data/mp3/sjjm_H_NNN_marks.txt` (immer die Tap-Datei der ungarischen
    Aufnahme, die jede Ausgabe verwendet) und schließt; das Hauptfenster aktualisiert seine Liedliste und protokolliert
    „Song N: tap file saved (K taps).“. Nichts wird automatisch gespeichert (anders als beim Handy).
15. **Ein Lied mit Taps öffnen** (`choose_start`) - „Song N: K taps / Last tap: ...“ mit **Continue** (öffnet 2 s vor
    dem letzten Tap), **Edit** (öffnet am Anfang), **Start over** (fragt „All K taps will be deleted (the file changes
    only when you press Save). Are you sure?“, Delete / Cancel; die Taps werden nur im Fenster gelöscht) und **Cancel**
    (nicht geöffnet). Ein Lied ohne Taps öffnet sich ohne Rückfrage am Anfang.
16. **Fragen bei Start over / Delete** - `ButtonDialog`: eine kleine modale Frage mit eigenen Schaltflächenbeschriftungen
    (die erste hat den Fokus; Schließen oder Escape = keine Wahl).
17. **Schließen-Schaltfläche** - dasselbe wie &#x25C0; Back.
18. **Verwerfen-Frage** - &#x25C0; Back, Escape oder die Schließen-Schaltfläche fragt bei geänderten Taps „Discard the
    changes of song N?“ (Discard / Cancel); ohne Änderungen schließt sich das Fenster sofort und das Hauptfenster
    protokolliert „Song N: closed without saving.“.

## Zuerst kalibrieren (Anmerkungen 19-20)

Wie spät ein Tap landet, hängt vom Benutzer und vom Audioausgang (seiner Latenz) ab; deshalb wird jeder Ausgang einmal
kalibriert und das Ergebnis pro Ausgang gespeichert (`data/tap_calibration.json`, Schlüssel `<host API>: <device name>`).

19. **Aus dem Hauptfenster** - ein Klick auf eine Tap-File-Markierung liest zuerst den aktuellen Ausgang; hat er keine
    Kalibrierung, sagt die Konsole das, das Kalibrierfenster öffnet sich, und nach einer gespeicherten Kalibrierung
    öffnet sich das Lied wie gewohnt (eine abgebrochene öffnet nichts).
20. **Aus Play im Tap-Fenster** - jedes Play liest den Ausgang neu (ein Ausgang kann sich ändern, während das Fenster
    offen ist, z. B. wenn Kopfhörer eingesteckt werden). Bei einem Ausgang ohne Kalibrierung spielt nichts, und die Frage
    „Audio output changed“ bietet **Calibrate** (öffnet das Kalibrierfenster über dem Tap-Fenster; danach bekommt das
    Tap-Fenster seinen modalen Fokus zurück und Play funktioniert) oder **Cancel** an.

## Das Kalibrierfenster (Anmerkungen 21-28)

Derselbe Tap-Bildschirm, mit dem Ablauf der Kalibrierung anstelle der Bearbeitungsschaltflächen. Das Material ist
`calibration/` (`tools/make_calibration.py`): eine Klickspur und drei kurze Orchesterstücke mit exakt bekannten
Toneinsätzen (ihre `_marks.txt`), jedes mit seinem Beat-Straffheits-Wert. Die Taps werden roh aufgezeichnet (nur die
Verzögerung in der Warteschlange von Tk wird abgezogen).

21. **Schaltflächen** - **&#x25C0; Cancel** (Anmerkung 27), **&#x25B6; Tap / Stop** (Stop verwirft den Durchgang),
    **Again** (startet das aktuelle Stück neu) und die Stückschaltflächen **1..4**: `[n]` ist das Stück auf dem
    Bildschirm, ein &#x2713; kennzeichnet ein Stück mit Ergebnis. Jedes Stück kann beliebig oft wiederholt werden.
22. **Ein Stück tappen** - Leertaste oder &#x25B6; Tap startet das Stück von Anfang an, und jeder Tap zählt sofort (kein
    Hördurchgang); die Geschwindigkeit ist 1,00, der Klick ist aus, das Bild lässt sich nicht ziehen und die Suchleiste
    zeigt nur den Fortschritt. Ein Stück, das sein Ende erreicht, behält seine Taps als Ergebnis, und das nächste Stück
    ohne Ergebnis kommt an die Reihe.
23. **Textzeilen** - „Piece n of 4 (beat tightness b)“, „(done - tap it again to replace it)“, sobald es ein Ergebnis
    hat, der Titel des Stücks und was zu tappen ist („Tap every note of the melody (clarinet) - Space or a mouse
    button, from the start to the end.“).
24. **Ergebnis** - hat jedes Stück ein Ergebnis, zeigt der Bildschirm den Ausgang, „Your tap delay: +38 ms“ (positiv:
    der Benutzer tappt nach der Note), den Standardfehler und die Anzahl der zugeordneten Taps, und pro Stück seinen
    Beat-Wert, die Taps, zugeordnete / Referenznoten, die Abdeckung, den medianen Versatz, MAD, SE und ob es gültig ist.
25. **Gut oder nicht** - gut = jedes Stück gültig (mindestens 80 % seiner Noten zugeordnet und ein MAD von höchstens
    40 ms) und ein Standardfehler von höchstens 5 ms: „The calibration is good. Save stores it for this output.“.
    Sonst wird der Grund in Gelb angezeigt (der Wireframe zeigt unten eine solche Zeile als Beispiel) und Save ist
    deaktiviert. Folgen die Versätze der Stücke ihrer Beat-Straffheit, zeigt die Zeile „The delay depends on the beat
    tightness: ...“ die für Lieder verwendete Anpassung.
26. **Ergebnisschaltflächen** - **Repeat failing pieces** (oder „Repeat all pieces“, wenn keins durchgefallen ist, der
    Fehler aber zu groß ist; nur sichtbar, wenn nicht gut) verwirft diese Ergebnisse und geht sie noch einmal durch;
    **Back to the pieces** kehrt mit allen behaltenen Ergebnissen zurück; **Save** speichert die Kalibrierung für den
    Ausgang und schließt (das Hauptfenster protokolliert „Tap calibration saved for ...“); **Cancel** (Anmerkung 27).
27. **Abbruchfrage** - sobald etwas getappt wurde, fragen &#x25C0; Cancel / Cancel / die Schließen-Schaltfläche „Cancel the
    calibration? Its taps are lost.“ (Cancel calibration / Go on).
28. **Ausgang während der Kalibrierung gewechselt** - die Kalibrierung gehört zu einem Ausgang: die Ergebnisse werden
    verworfen und sie beginnt für den neuen Ausgang wieder bei Stück 1. Lässt sich das Material nicht laden, sagt ein
    Fehlerfenster das, und nichts öffnet sich.

## Die Schaltfläche Calibration (Anmerkung 29)

29. **Tap calibrations** (`CalibrationsDialog`, die Schaltfläche „Calibration“ des Hauptfensters neben dem Tap-File-Hinweis) -
    erklärt, warum es Kalibrierungen gibt, nennt den aktuellen Ausgang und listet jede gespeicherte Kalibrierung dieses
    Computers auf (Output, Tap delay, SE, Date; die Zeile des aktuellen Ausgangs fett). **Calibrate the current output**
    schließt die Liste und öffnet das Kalibrierfenster; **Close** / Escape schließen sie.

## Kein urheberrechtlich geschützter Inhalt

Der Liedtitel ist ein Platzhalter („Song title 012“), die Textzeilen sind Platzhalter-Silben, die Bilder sind allgemeine
Zeichnungen (kein Spektrogramm einer echten Aufnahme), und die Namen der Ausgänge sind Beispiele. Die Titel der
Kalibrierstücke sind das eigene Material des Programms (`calibration/`, dafür synthetisierte gemeinfreie Melodien).
`tests/test_wireframes.py` prüft das für jeden Wireframe.

---

Ändert sich der Wireframe, müssen alle drei Sprachen angepasst werden: `wireframe-tapping.html`, `.hu.html`,
`.de.html` und die zugehörigen `.md`-, `.hu.md`- und `.de.md`-Dateien.
