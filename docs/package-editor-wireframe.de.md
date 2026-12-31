# Paket-Editor - was jeder Teil tut

[English](package-editor-wireframe.md) | [Magyar](package-editor-wireframe.hu.md) | **Deutsch**

**Revision 2 ist umgesetzt** (2026-11-27); diese Datei und das Bild beschreiben
das echte Fenster (`tools/sjjgui/packageeditor.py`, Modell `tools/sjjgui/packageedit.py`). Die Beschriftungen des
Fensters sowie die Beschreibungen der Varianten und Sounds zeigt das Bild so, wie das Programm sie (englisch) ausgibt.

Das kommentierte Bild des Fensters ist [package-editor-wireframe.de.html](https://liptga.github.io/sjj-rocksmith/docs/package-editor-wireframe.de.html) (im Browser
öffnen - GitHub zeigt nur den Quelltext; über einem „i“ schweben zeigt die Beschreibung einer Variante oder den Stil
eines Sounds, über dem Farbrechteck seinen Hover-Zustand). Diese Datei beschreibt, was jeder Teil davon tut.

Revision 2 (2026-11-26) hat die erste Version in fünf Punkten
geändert:

1. Ein Paket hat einen **Namen** (freier Text, z. B. „Hugó“; die Standardpakete sind nach ihren Farben benannt) und eine
   **freie RGB-Farbe** statt einer von 9 festen Palettenfarben. Die Farbe ist ein großes Rechteck rechts von den
   Eingabefeldern; ein Klick öffnet einen RGB-Farbwähler.
2. **Jede Arrangement-Zeile zeigt ihren Sound**, und der Standard-Paketsatz füllt beide Slots aller drei Instrumente
   jedes Pakets und schreibt für jedes Arrangement einen Sound aus, passend zum Stil des Arrangements (Anmerkung 10). Ein
   Slot-Eintrag ist eine Variante und ein Sound, dieselbe Variante kann also zweimal in einem Slot stehen, mit zwei Sounds.
3. **Ein neuer Sound-Katalog**: 22 nach Klang und Stil beschriebene, untereinander gleich laute Sounds, die die
   handgemachten Sounds ersetzen, von denen einige zu leise waren (Anmerkung 2).
4. Ein **neues Paket muss einen eindeutigen Namen und eine eindeutige Farbe bekommen**; solange es sie nicht hat, lassen
   sich die Änderungen nicht speichern.
5. **Speichern löscht nur die erzeugten Dateien der Pakete, die sich geändert haben**; die anderen bleiben erhalten und
   werden nicht neu gebaut.

## Öffnen und Schließen

- Die Schaltfläche „⚙ Packages“ des Hauptfensters öffnet den Editor als modales `tk.Toplevel` (`transient` +
  `grab_set`), deaktiviert, solange ein Job läuft. Der Editor lädt die wirksame Konfiguration (`data/packages.json`, oder
  den eingebauten Standard, wenn diese Datei fehlt) in eine Bearbeitungskopie; bis Save wird nichts geschrieben.
- Die Fenstergeometrie wird wie die des Hauptfensters gemerkt (`gui_settings.json`).
- Cancel, Escape und die Schließen-Schaltfläche des Fensters verwerfen die Bearbeitungskopie; weicht sie von der
  geladenen Konfiguration ab, kommt zuerst die Frage „Discard your changes?“. Solange ein Paket keinen Namen oder keine
  Farbe hat oder einen Namen oder eine Farbe, die ein anderes Paket hat, ist diese Frage stattdessen die Meldung „nicht
  fertig“ des Bildes: sie nennt das Paket und was ihm fehlt, sagt, dass die Änderungen so nicht gespeichert werden
  können, und fragt, ob sie verworfen werden sollen („Discard and close“ / „Back to the editor“, Letzteres ist der
  Standard; Escape und die Schließen-Schaltfläche der Frage führen zurück zum Editor).

## Anmerkungen

1. **Arrangements (links oben).** Jede Variante der Registry (`sjjrs/variants.py`), gruppiert nach Lead / Rhythm / Bass
   in der Reihenfolge der Registry, jede mit der Nummer ihres eigenen Standardsounds und einem Info-Symbol (Schweben:
   Tooltip; Klick, Enter oder F1: ein kleines Popup mit demselben Text), das die englische Beschreibung der Registry,
   ihre Verfügbarkeitsregel und ihren Standardsound angibt. Die Liste ist nur eine Drag-Quelle; sie ändert sich nie.
2. **Sounds (links unten).** Der Sound-Katalog, nummeriert 1..22 (Gitarrensounds 1-15, Bass-Sounds 16-22), jeder mit
   einer kurzen Beschreibung seines Klangs und einem Info-Symbol. Schweben über dem Symbol zeigt einen Tooltip, ein Klick
   (oder Enter / F1 auf einem ausgewählten Sound) ein kleines Popup, das den Stil des Sounds in wenigen Sätzen beschreibt:
   was die Signalkette tut (Verstärker, Pedale, Hall), wie er klingt und wofür er sich eignet, und zu welchem Liedstil er
   passt (z. B. „Vintage tube bass: a small vintage tube bass amp into a 1x15: warm, woody, short notes with a soft
   attack, the sound of old country and gospel records. Style: 70s country rock.“). Der Text ist die `description` des
   Sounds im Katalog. Zieht man einen Sound auf eine Variantenzeile des Baums, wird der Sound des Pakets für die Variante
   gesetzt; das Ablegen auf eine Variante des anderen Instruments bewirkt nichts (Gitarrensounds passen zu Lead und
   Rhythm, Bass-Sounds zum Bass). Die Seite [die Standardpakete und ihre Sounds](https://liptga.github.io/sjj-rocksmith/docs/default-packages.de.html) (vom
   Ende des Bildes verlinkt) listet jeden Sound mit seiner Signalkette, Volume und Stil (ohne Liednamen). Das `Volume`
   eines Sounds ist ein Gain in dB, den das Spiel auf die Ausgabe des Sounds anwendet, und wie laut ein Sound ist, hängt
   von der ganzen Kette ab (ein cleaner Verstärker bei Gain 1-2 ist viel leiser als ein angezerrter bei gleichem Volume);
   die Volumes des Katalogs halten die Sounds untereinander und gegenüber dem Lied gleich laut, das DLC Builder auf -16
   LUFS normalisiert. Der Spielname des Sounds ist der Katalogname.
3. **Werkzeugleiste.** Add package (hängt ein neues, unfertiges Paket hinter das ausgewählte, siehe Anmerkung 8), Remove
   package (mit Bestätigung; deaktiviert, wenn nur eins übrig ist), Up / Down (verschieben das ausgewählte Paket;
   Paketzeilen lassen sich auch untereinander ziehen), Remove variant (auch Entf und das Kontextmenü), Default tone
   (setzt die ausgewählte Variante auf ihren eigenen Standardsound zurück). Die Anzahl der Pakete steht am rechten Ende.
4. **Paketdetails.** Für das ausgewählte Paket (oder das Paket der ausgewählten Slot- / Variantenzeile):
   - **Name**: ein freier Text, sichtbar im Baum, in der Spaltenüberschrift der Liedtabelle und in den Meldungen des
     Editors. Er muss eindeutig (getrimmt und ohne Beachtung der Groß-/Kleinschreibung verglichen) und nicht leer sein.
     Eine Umbenennung ändert den Ordner und den Dateischlüssel des Pakets nicht (siehe unten), eine Umbenennung allein
     erzeugt also nichts neu.
   - **Farbrechteck**, rechts von den Eingabefeldern, so hoch wie die vier Zeilen: mit der Farbe des Pakets gefüllt, sein
     Hex-Code klein oben. Schweben: ein blauer Rahmen, der Handcursor (`cursor='hand2'`) und der Text „Click to
     change“; ein Klick (oder Space / Enter, wenn es den Tastaturfokus hat) öffnet den Farbwähler (Anmerkung 5).
   - **Title suffix** und **intro heading** für H, E und X, wie bisher.
   - **Over 5 arrangements, drop the bonus of**: ein schreibgeschütztes Dropdown (Lead / Rhythm / Bass, Anmerkung 11) mit
     einem grauen Hinweis daneben.
   - Darunter: der Ordner- / Dateischlüssel des Pakets, schreibgeschützt. Er wird beim ersten Speichern festgelegt: der
     Name in ASCII und Kleinbuchstaben („Hugó“ -> `hugo`, bei Belegung mit angehängter Zahl); sein DLC-Schlüssel-Suffix
     ist das kürzeste unbenutzte Präfix davon, wie bisher. Die Arrangement-IDs leiten sich daraus ab und bleiben daher
     stabil, wenn sich der Name ändert.
   Änderungen gelten, wenn ein Feld den Fokus verliert oder mit Enter, und aktualisieren sofort den Text der Paketzeile.
5. **Farbwähler.** `tkinter.colorchooser.askcolor(initialcolor=..., title='Colour of "<name>"')`, unter Windows der
   System-Farbdialog mit den Feldern Red / Green / Blue (und Hue / Sat / Lum) und dem Spektrum; jede Farbe lässt sich
   wählen. Eine Farbe, die der eines anderen Pakets zu nahe kommt (R, G und B jeweils innerhalb von 24), wird mit einer
   Meldung abgelehnt, die dieses Paket nennt, und der Dialog öffnet sich erneut. Aus der Farbe ergeben sich automatisch
   die Textfarben des Covers (weißer oder dunkler Text nach der Helligkeit der Farbe, der Titeltext ein heller / dunkler
   Ton der Farbe), sie werden also nicht bearbeitet.
6. **Baum (rechts).** Drei Ebenen: Paket (Farbquadrat, Name, die H-Überschrift und das Titelsuffix in der
   Beschreibungsspalte) -> seine drei Instrumenten-Slots Lead, Rhythm, Bass -> die dort abgelegten Varianten, in
   Prioritätsreihenfolge. Die **Spalte Tone zeigt den Sound jeder Variante** (Nummer und Name). Eine Zeile, die den
   eigenen Standardsound ihrer Variante spielt, ist grau, eine, deren Sound für dieses Paket gewählt wurde, schwarz (ein
   `ttk.Treeview` kann keine einzelne Zelle einfärben, deshalb ist die ganze Zeile grau). Dieselbe Variante kann zweimal
   in einem Slot mit zwei Sounds stehen (der Lead-Slot von Blue: `lead` mit `lead_clean` und `lead` mit
   `guitar_12string`); eine Variante, die in einen Slot abgelegt wird, der sie schon hat, wird mit dem nächsten Sound
   ihres Instruments hinzugefügt, den der Slot nicht benutzt. Ein eingeklappter Slot listet seine Varianten in einer
   Zeile mit ihren Soundnummern auf. Die Zeilenfarben wie bisher: die ersten zwei Zeilen eines Slots grün (sie erreichen
   das Lied: Haupt-, Bonus-Arrangement; 1. / 2., wo die Verfügbarkeit bedingt ist), der Rest gelb („Reserve“, rückt auf,
   wenn eine Variante darüber für ein Lied fehlt). Ein leerer Slot steht grau als „(empty - uses the first package's)“.
   **Abdeckung:** nicht jedes Lied hat jede Variante (Lead- und Rhythm-Varianten: alle 164 Lieder; `bass_stem` 4,
   `bass_hymn` 13, `bass_dropd` 70, `bass_chords_low` 131, `bass` 147, `bass_chords` 148, `bass_melody_chords` 161).
   Daher sagt jede Slot-Zeile, bei wie vielen Liedern sie zwei Arrangements liefert („✔ 2 arrangements in all 164
   songs“, die Zeile grün, oder z. B. „⚠ only 1 arrangement in 149 songs“, die Zeile orange), und jede Variantenzeile,
   in wie vielen Liedern sie tatsächlich benutzt wird („used in 149 songs“; eine Reserve, die nie erreicht wird, heißt
   „never used“). Die Zahlen stammen aus den `NNN_report.json` der Lieder in der im Hauptfenster gewählten Sprache (die
   `parts`, die jedes Lied hat) und werden nach jeder Änderung neu berechnet; noch nicht erzeugte Lieder bleiben außen
   vor und werden im Tooltip genannt. Ohne im Hauptfenster gewählte Sprache wird keine Abdeckung gezeigt. Ein Slot, der
   zu kurz kommt, ist eine Warnung, kein Fehler: Save funktioniert weiterhin (das Paket hat dann für diese Lieder ein
   Arrangement weniger oder fällt auf das des ersten Pakets zurück). Der Slot, dessen Bonus das Paket weglässt (Anmerkung
   11), zählt diesen Bonus als fehlend, daher steht mit den Standardwerten beim Lead-Slot der meisten Pakete „⚠ only 1
   arrangement in 164 songs“.
7. **Untere Schaltflächen.** Reset to default (ersetzt die Bearbeitungskopie nach einer Bestätigung durch den
   eingebauten Standard; bis Save wird nichts geschrieben), Load..., Save as..., Cancel, Save (die Standardschaltfläche).
   Save und Save as... sind deaktiviert, solange ein Paket unfertig ist (Anmerkung 8); der Grund steht links von Cancel in
   Rot.
   - **Minimum** ersetzt die Bearbeitungskopie nach einer Bestätigung durch ein einziges Paket mit nur dem einfachen
     Lead-, Rhythmus- und Bass-Arrangement (der Bass auch in der hohen Oktave, die die tiefe ersetzt, wo ein Lied sie nicht hat): eine Datei pro Lied, am wenigsten Speicherplatz und Zeit, und die Bassspuren
     (Demucs) werden nicht gebraucht. Bis Save wird nichts geschrieben.
   - **Load...** ersetzt die Bearbeitungskopie durch eine eigene Paketdatei (nach einer Frage, wenn es ungespeicherte
     Änderungen gibt). Eine Datei, die keine gültige Paketdatei ist, wird mit Angabe des Grundes abgelehnt, und nichts
     ändert sich. Bis Save wird nichts geschrieben, das dann wie üblich die geänderten Pakete auflistet.
   - **Save as...** schreibt die Bearbeitungskopie in eine Datei deiner Wahl, so dass man mehrere Layouts behalten oder
     eins an jemand anderen weitergeben kann. Der Editor bleibt offen, und die Pakete des Programms ändern sich nicht; die
     eigene Datei des Programms (`data/packages.json`) kann nicht gewählt werden, nur Save schreibt sie. Die Sounds stehen
     nicht in der Datei (sie sind eingebaut).
8. **Neues Paket.** Add package fügt „(new package - needs a name and a colour)“ mit einem schraffierten Quadrat ein,
   wählt es aus und setzt den Fokus in sein leeres Feld Name; das Farbrechteck ist schraffiert mit rotem gestricheltem
   Rahmen und lautet „Pick a colour“. Das Eintippen eines Namens füllt die leeren Titelsuffixe („[<name>]“) und
   Überschriften („<name>“) als Ausgangspunkt. Unter dem Namen sagt eine rote Zeile, was noch fehlt ('Name: "green" is
   already used by "Green"', „Colour: not chosen yet“, 'Colour: too close to the colour of "Blue"'). Die Zeile mit dem
   Ordner- / Dateischlüssel zeigt den Schlüssel, den das Paket beim Speichern bekommt. Seine Slots beginnen leer, es
   spielt also die Arrangements des ersten Pakets, bis Varianten abgelegt werden.
9. **Bestätigung beim Speichern**, siehe unten Save.
10. **Der Standard-Paketsatz**: die Tabelle [die Standardpakete und ihre Sounds](https://liptga.github.io/sjj-rocksmith/docs/default-packages.de.html), vom
    Ende des Bildes verlinkt. Siebzehn nach ihren Farben benannte Pakete, eines je Stil (Blue, Orange, Yellow, Red, Purple, Brown, Green, Teal, White, Lavender, Khaki, Olive, Pink, Mint, Coral, Lime, Slate). Jedes listet ein Lead-,
    zwei Rhythm- und zwei Bass-Arrangements (Haupt und Bonus) und danach Reserven, die dort einspringen, wo ein Haupt-
    oder Bonuseintrag für ein Lied nicht gebaut wird oder als gleichwertig mit einem anderen Arrangement des Liedes
    gestrichen wurde. Kein Paket spielt dasselbe Arrangement zweimal: ein Eintrag, der es nur mit anderem Ton
    wiederholen würde, wird übersprungen. Jedes Arrangement hat einen ausgeschriebenen Ton, passend zum Stil der
    Stimme. Jedes Standardpaket baut fünf Arrangements je Lied, so dass keines einen Bonus weglassen muss
    (Anmerkung 11); der Lead-Slot zeigt "only 1 arrangement".
11. **Drop the bonus of** (Paket-Kasten, unter den Intro-Überschriften).
    Rocksmith 2014 Remastered erlaubt höchstens **fünf spielbare Arrangements pro Paket** (der Gesang zählt nicht); bei
    sechs stürzt es beim Verlassen des Liedes ab (Zugriffsverletzung `c0000005`) oder blendet eins in der Liste des
    Liedes aus (bei Lied 11 gesehen). Ein Paket liefert bis zu zwei Arrangements pro Instrument, also sechs; würde ein
    Lied sechs bekommen, lässt das Paket daher das Bonus-Arrangement des hier gewählten Instruments weg: **Lead** (der
    Standard, auch jedes eingebauten Pakets und einer Benutzerdatei ohne die Einstellung), Rhythm oder Bass. Ein
    Haupt-Arrangement wird nie weggelassen; hat das gewählte Instrument in einem Lied nur ein Arrangement, geht der Bonus
    des nächsten Instruments. Die Wahl wird als `drop_bonus` des Pakets gespeichert und ist Teil seines Fingerabdrucks;
    ihre Änderung erzeugt dieses Paket also neu (Grund „the dropped bonus changed“ in der Bestätigung beim Speichern).
    `tools/make_projects.py` weigert sich als Sicherheitsnetz, ein Projekt mit mehr als fünf Arrangements zu schreiben.

## Kontextmenü

Rechtsklick auf eine Variantenzeile: Move up, Move down, Remove from slot (Entf), Set tone (ein Untermenü mit den
nummerierten Sounds des Instruments der Variante), Default tone, About <variant>. Auf einer Paketzeile: Add package,
Remove package, Change colour..., Move up / down. Auf einer Slot-Zeile: Remove all variants of the slot.

## Drag and Drop

- Aus der Arrangement-Liste in den Baum: das Ziel ist die Slot-Zeile, eine Variantenzeile innerhalb eines Slots (fügt
  davor ein) oder eine Paketzeile (hängt an den Slot des Instruments der gezogenen Variante an). Nur der Slot des
  passenden Instruments nimmt eine Variante an: über jeder anderen Zeile zeigt der Cursor „nicht erlaubt“, und das
  Loslassen bewirkt nichts. Eine blaue Einfügelinie zeigt, wo die Variante landet. Eine abgelegte Variante bekommt ihren
  eigenen Standardsound.
- Das Ziehen einer Variantenzeile eines Slots an eine andere Position im selben Slot verschiebt sie; das Ablegen einer
  Variante aus der Liste in einen Slot, der sie schon hat, fügt einen zweiten Eintrag mit einem anderen Sound hinzu
  (Anmerkung 6). Dieselbe Variante kann in beliebig vielen Paketen stehen, in jedem mit einem anderen Sound.
- Innerhalb eines Slots: das Ziehen einer Variantenzeile ordnet sie um (sie behält ihren Sound); das Ablegen in den Slot
  desselben Instruments eines anderen Pakets verschiebt sie dorthin.
- Paketzeilen, die untereinander gezogen werden, ordnen die Pakete um. Die Reihenfolge zählt: das erste Paket ist die
  Quelle des Fallbacks für leere Slots, und die Spalten der Liedtabelle folgen ihr.
- Sounds aus der Sound-Liste auf Variantenzeilen, siehe Anmerkung 2.
- Escape während eines Ziehens bricht es ab.

## Tastatur

Entf entfernt die ausgewählte Variante (bei einer Paketzeile fragt es, ob das Paket entfernt werden soll); Strg+Hoch /
Strg+Runter verschieben die ausgewählte Variante oder das ausgewählte Paket; Enter auf einer Arrangement- / Soundzeile
öffnet ihr Info-Popup; Escape schließt Popups, bricht ein Ziehen ab und bricht dann den Editor ab (nach der Regel
„nicht fertig“).

## Speichern

1. Validierung: mindestens ein Paket; jeder Name nicht leer und eindeutig; jede Farbe gesetzt und keiner anderen zu nahe;
   Ordner und DLC-Schlüssel-Suffixe eindeutig; Titelsuffixe pro Ausgabe eindeutig (der psarc-Dateiname wird aus dem Titel
   gebildet); keine leere Überschrift; das erste Paket hat in jedem der drei Slots mindestens eine Variante. Fehler werden
   in einem Meldungsfenster aufgelistet, das das Paket und das Feld nennt; nichts wird gespeichert.
2. Entspricht das Ergebnis der geladenen Konfiguration, schließt sich das Fenster einfach.
3. Sonst ermittelt der Editor, **welche Pakete sich geändert haben**, durch den Vergleich eines Fingerabdrucks pro Paket
   der geladenen und der bearbeiteten Konfiguration. Der Fingerabdruck eines Pakets umfasst, was in seine erzeugten
   Dateien eingeht: seine Farbe, Titelsuffixe und Überschriften, die Varianten seiner Slots (in Reihenfolge) und den Sound
   jeder, die vollständigen Einstellungen dieser Sounds und die Slots des ersten Pakets für jeden eigenen Slot, der leer
   ist (der Fallback). Nicht darin: der Name und die Reihenfolge der Pakete (sie zeigen sich nur im Editor und in der
   Liedtabelle). Geänderte Pakete sind die neuen, die entfernten und die, deren Fingerabdruck abweicht.
4. Hat sich kein Paket geändert (nur Namen oder die Reihenfolge), wird die Datei ohne Frage geschrieben.
5. Sonst listet die Bestätigung (der Dialog „Package layout changed“ des Bildes) die geänderten Pakete mit dem Grund auf
   (neu, entfernt, Farbe geändert, Sound von <variant> geändert, Arrangements geändert, Texte geändert, Dateischlüssel
   geändert: nach Load möglich), nennt die beibehaltenen und fragt „Save and delete?“ (Cancel führt zum Editor zurück).
6. Save and delete entfernt in jeder Sprache nur die Dateien der geänderten Pakete: pro Lied in `rs/<lang>/NNN/` das
   Projekt des Pakets (`<folder>/NNN<suffix>.rs2dlc`, oder `NNN.rs2dlc` für das Paket im Liedordner), sein Cover
   (`NNN_cover_<folder>.png`) und den Gesang (`NNN_vocals_<folder>.xml`) und seine psarc-Dateien in `dlc/<lang>/` (gefunden
   über das alte Titelsuffix, dieselbe Regel, die die Liedtabelle benutzt). Die Varianten-XMLs und das Prüf-Audio, die die
   Pakete teilen, bleiben erhalten; eine Variante, die vorher kein Paket benutzt hat, erzeugt der nächste START. Leere
   Paket-Unterordner bleiben zurück. Dann wird `data/packages.json` geschrieben und die Paketspalten der Liedtabelle
   werden aktualisiert.
7. Der nächste START erzeugt nur neu, was fehlt oder sich geändert hat: ein Lied, dessen Eingaben sich nur in der
   Paketkonfiguration unterscheiden, wird *aufgefrischt* (die Aufnahme wird nicht erneut konvertiert, jede Stimme wird
   neu gebaut, aber eine Datei, deren Inhalt sich nicht geändert hat, wird nicht neu geschrieben, nur fehlendes
   Prüf-Audio wird erzeugt; der Bericht sagt „refreshed“), und `build_dlc.py` baut nur die Projekte, deren Paket fehlt
   oder älter ist als die Eingaben des Projekts.

## Implementierungshinweise (Tkinter und die Pipeline)

- Layout wie bisher: ein `ttk.PanedWindow` mit dem linken Rahmen (zwei `ttk.Treeview`: Arrangements und Sounds) und dem
  rechten Rahmen (Werkzeugleiste, der Paketbaum als `ttk.Treeview` mit den Spalten `('tone', 'desc')`, die Details als
  `ttk.LabelFrame`); darunter die untere Schaltflächenzeile.
- Bildlaufleisten: der Paketbaum und beide Listen bekommen sich automatisch ausblendende vertikale Bildlaufleisten
  (`sjjgui/autoscroll.py`; als dünner Balken am rechten Rand des Baums gezeichnet), die nur erscheinen, solange ihre
  Zeilen nicht passen; der Baum bekommt darunter auch eine horizontale, wenn seine Spalten nicht mehr passen. Drag and
  Drop funktioniert auch beim Scrollen: die Zielzeile ist `identify_row` des sichtbaren Teils, und ein Ziehen, das
  wenige Pixel am oberen (oder seiner Überschrift) / unteren Rand des Baums gehalten wird, scrollt ihn zeilenweise.
- Das Farbrechteck ist ein `tk.Frame` mit einem `tk.Canvas` (die Farbe, der Hex-Code, der Hinweis, die Schraffur eines
  Pakets ohne Farbe) rechts von den vier Detailzeilen, `cursor='hand2'`; `<Enter>` / `<Leave>` schalten seinen Rahmen um
  und zeigen / verbergen den Hinweis; `<Button-1>`, `<space>` und `<Return>` rufen `colorchooser.askcolor` auf. Das
  Farbquadrat des Baums ist ein `tk.PhotoImage` von 12x12 pro RGB-Wert, nach Hex-Code zwischengespeichert.
- Die Liedtabelle kann in einem `ttk.Treeview` keine einzelnen Zellen einfärben; ihre Paketspalte zeigt in der
  Überschrift den Namen des Pakets und in den Zellen das der RGB-Farbe des Pakets nächstliegende der farbigen
  Unicode-Quadrate (blau, grün, gelb, rot, orange, lila, braun, schwarz, weiß).
- Schema (`sjjrs/packages.py`, `version: 2`): es gibt keine feste Palette; ein Paket hat `name` und `rgb` ([r, g, b])
  statt einer Palettenfarbe; ein Slot ist eine Liste von `{variant, tone}`-Einträgen (keine `tones`-Überschreibungen pro
  Paket), und die Arrangement-IDs eines zweiten Eintrags derselben Variante sind die der Stimme `<variant>#2`; die
  `text` / `title_text` des Covers werden aus `rgb` berechnet. Eine Benutzerdatei eines anderen Schemas wird beim Laden
  abgelehnt (keine Umwandlung: nur der eingebaute Standard war je in Gebrauch). Sounds: jeder Katalog-Sound bekommt
  `in_project: true` (keiner verlässt sich mehr auf die eingebauten Standardwerte von DLC Builder). Die
  Arrangement-XML einer Variante ist für beide Einträge dieselbe; nur der Sound des Projekts unterscheidet sich.
- Teilweise Neuerzeugung: `sjj_rs.code_hash()` deckt die Pakete nicht ab; die gespeicherten Eingaben des Liedes enthalten
  einen eigenen Hash der Paketkonfiguration, und ein Lied, dessen Eingaben sich nur darin unterscheiden, wird aufgefrischt
  (Save, Schritt 7): jede erzeugte Datei wird nur geschrieben, wenn sich ihr Inhalt geändert hat, die Cover und der
  Gesang nicht mehr konfigurierter Pakete werden entfernt. `build_dlc.py` entscheidet pro Projekt (der Paketname, den es
  bekommt, und die eigenen Eingaben des Projekts), so dass nur die gelöschten oder geänderten Pakete neu gebaut werden.
- Alle Änderungen laufen über das Modell (`tools/sjjgui/packageedit.py`), das beantwortet, welche Zeilen „reach“ oder
  „reserve“ sind, welche Pakete unfertig sind, validiert, die Fingerabdrücke berechnet und die Dateien auflistet, die
  ein Speichern löscht; das Fenster stellt nur dar und leitet Ereignisse weiter, so dass die Fenstertests es mit
  synthetischen Ereignissen in einer versteckten Wurzel steuern können.

---

Ändert sich der Wireframe, müssen alle drei Sprachen angepasst werden: `package-editor-wireframe.html`, `.hu.html`,
`.de.html` und die zugehörigen `.md`-, `.hu.md`- und `.de.md`-Dateien.
