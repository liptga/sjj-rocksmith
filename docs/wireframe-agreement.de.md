# Vereinbarung zur persönlichen Nutzung - Wireframe und Abläufe

[English](wireframe-agreement.md) | [Magyar](wireframe-agreement.hu.md) | **Deutsch**

Der Wireframe ist `docs/wireframe-agreement.de.html` (im Browser öffnen; über einer roten Markierung schweben oder sie
anklicken zeigt ihre Anmerkung, ein Klick auf das Kontrollkästchen schaltet das Fenster zwischen seinen zwei Zuständen
um). Diese Datei beschreibt, was jeder Teil davon tut. Der Code ist `agreement_dialog` in `tools/sjjgui/dialogs.py`,
aufgerufen von `App.begin` in `tools/sjj_gui.py`. Die Beschriftungen des Fensters zeigt der Wireframe so, wie das
Programm sie auf Deutsch ausgibt (das Fenster öffnet sich in der Sprache von Windows und lässt sich mit der Sprachauswahl
(Punkt 3) umschalten).

## Wann es erscheint

Bei **jedem Start** des Programms (`start.cmd` -> `tools/sjj_gui.py`), noch bevor irgendetwas anderes geschieht: die
Voraussetzungen werden erst nach der Zustimmung geprüft. Die Antwort wird nie gespeichert, die Vereinbarung wird also
beim nächsten Start erneut abgefragt. Es ist ein modales `tk.Toplevel` (Titel auf Deutsch „Vereinbarung zur persönlichen Nutzung“, `transient` +
`grab_set` über dem Hauptfenster), und `agreement_dialog` kehrt erst zurück, wenn das Fenster geschlossen wird.

## Anmerkungen

1. **Der Text der Vereinbarung** - der programmeigene `AGREEMENT`-Text (`sjjgui.dialogs.AGREEMENT`), im Wireframe
   vollständig zitiert: was das Programm liest und erzeugt, dass es keine rechtliche Verbindung zu jw.org hat, wie es
   entstanden ist, die fünf Punkte der persönlichen Nutzung (die erzeugten Dateien dürfen auf keine Weise weitergegeben
   werden, auch nicht als Videos oder Streams), dass die Weitergabe des Programms selbst in Ordnung ist, und die
   Lizenz. Ein schreibgeschütztes `tk.Text` mit Zeilenumbruch; es nimmt die ganze Höhe ein, die die Zeilen darunter
   übrig lassen. Der Text existiert auf Englisch, Ungarisch und Deutsch (`sjjgui.agreement_texts`); der Wireframe zitiert
   den deutschen.
2. **Bildlaufleiste** - eine sich automatisch ausblendende vertikale Bildlaufleiste
   (`sjjgui.autoscroll.scrolled_text`): sichtbar nur, solange der Text nicht ins Fenster passt (wie bei der Größe des
   ersten Starts im Wireframe), ausgeblendet, wenn das Fenster hoch genug ist. Die Zeilen unter dem Text werden zuerst
   gepackt; wird das Fenster kleiner, schrumpft also der Text und lässt sich scrollen, während der Link, das
   Kontrollkästchen und die Schaltflächen immer sichtbar bleiben.
3. **Sprachauswahl** - „Language / Nyelv / Sprache“: English, Magyar oder Deutsch. Das Fenster öffnet sich in der Sprache
   von Windows (`sjjgui.agreement_texts.default_language`): Ungarisch oder Deutsch, wenn Windows auf eine von beiden
   eingestellt ist, sonst Englisch. Die Wahl einer anderen Sprache ändert sofort den Text darüber, den Fenstertitel,
   den Lizenz-Link, das Kontrollkästchen und die beiden Schaltflächen (die Texte stehen in `sjjgui.agreement_texts`;
   der englische Text ist maßgeblich). Sonst ist im Programm nichts übersetzt, und die Wahl wird nicht gespeichert.
   Der Wireframe zeigt die deutschen Texte.
4. **„Die vollständige Lizenz lesen (LICENSE.de.md)“** - ein als Link gestaltetes Label (auf Englisch „Read the full license (LICENSE.md)“, auf Ungarisch „A teljes licenc elolvasása (LICENSE.hu.md)“); ein Klick öffnet die Lizenz in der gewählten Sprache im Standardbrowser: die Seite `LICENSE.html`
   (`.hu.` / `.de.`), die ein Release neben der `.md`-Datei mitliefert, oder in einem Git-Checkout die nach
   `data/LICENSE.html` gerenderte `.md` (`sjjgui.settings.license_page`). Die Vereinbarung bleibt offen.
5. **Kontrollkästchen** „Ich verwende die Dateien nur persönlich und gebe sie an niemanden weiter.“ - beim Start
   nicht angekreuzt. Das Ankreuzen aktiviert „Zustimmen und weiter“; das Entfernen des Häkchens deaktiviert es wieder.
6. **Ablehnen** / **Zustimmen und weiter** - „Zustimmen und weiter“ ist deaktiviert, bis das Kontrollkästchen angekreuzt
   ist. „Zustimmen und weiter“ schließt das Fenster und das Programm geht weiter: die Konsole schreibt „Agreement accepted. Generated
   files are for personal use only and must not be shared.“ und die Prüfung der Voraussetzungen beginnt („Checking the
   requirements...“). „Ablehnen“ schließt das Fenster, das Hauptfenster wird zerstört und das Programm endet.
7. **Die Schließen-Schaltfläche des Fensters** - dasselbe wie „Ablehnen“.
8. **Gemerkte Fenstergröße** - beim ersten Mal ist das Fenster 720 x 640 (`AGREEMENT_SIZE`), auf dem Bildschirm
   zentriert; seine Mindestgröße ist 640 x 600 (`AGREEMENT_MIN`, was auch die 640 x 520 vergrößert, die ältere
   Versionen gemerkt haben). Bei jedem Schließen („Zustimmen und weiter“, „Ablehnen“ oder die Schließen-Schaltfläche) werden Position,
   Größe und maximierter Zustand in den GUI-Einstellungen gespeichert (`geometry_agreement` / `state_agreement`,
   `sjjrs.winpos.save_window`) und beim nächsten Start wiederhergestellt (`place_window`).

## Tastatur

Keine eigenen Tastenkürzel (Enter und Escape bewirken nichts); die Leertaste schaltet das fokussierte Kontrollkästchen
um oder drückt die fokussierte Schaltfläche, wie bei jedem ttk-Widget.

## Kein urheberrechtlich geschützter Inhalt

Der Wireframe zeigt nur die eigenen Texte des Programms. Er enthält keinen Liedtitel, keinen Liedtext und keinen Text,
kein Logo und kein Bild von jw.org; `tests/test_wireframes.py` prüft das für jeden Wireframe.

---

Ändert sich der Wireframe, müssen alle drei Sprachen angepasst werden: `wireframe-agreement.html`, `.hu.html`,
`.de.html` und die zugehörigen `.md`-, `.hu.md`- und `.de.md`-Dateien.
