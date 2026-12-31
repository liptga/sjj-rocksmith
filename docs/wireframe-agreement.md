# Personal use agreement - wireframe and interactions

**English** | [Magyar](wireframe-agreement.hu.md) | [Deutsch](wireframe-agreement.de.md)

The wireframe is `docs/wireframe-agreement.html` (open it in a browser; hover or click a red marker for its callout,
click the checkbox to switch the window between its two states). This file describes what every part of it does. The
code is `agreement_dialog` in `tools/sjjgui/dialogs.py`, called by `App.begin` in `tools/sjj_gui.py`.

## When it is shown

At **every start** of the program (`start.cmd` -> `tools/sjj_gui.py`), before anything else happens: the requirements
are checked only after it was accepted. The answer is never stored, so the agreement is asked again at the next start.
It is a modal `tk.Toplevel` (title "Personal use agreement" in English, `transient` + `grab_set` over the main window), and
`agreement_dialog` returns only when it is closed.

## Callouts

1. **The agreement text** - the program's own `AGREEMENT` text (`sjjgui.dialogs.AGREEMENT`), quoted in full in the
   wireframe: what the program reads and generates, that it has no legal connection to jw.org, how it was written, the
   five points of personal use (no sharing of the generated files in any way, also not as videos or streams), that
   sharing the program itself is fine, and the licence. A read-only, word-wrapped `tk.Text`; it takes all the height
   the rows below leave it. The text exists in English, Hungarian and German (`sjjgui.agreement_texts`); the wireframe
   quotes the English one.
2. **Scrollbar** - an auto-hiding vertical scrollbar (`sjjgui.autoscroll.scrolled_text`): shown only while the text
   does not fit the window (as at the first-start size in the wireframe), hidden when the window is tall enough. The
   rows below the text are packed first, so when the window gets smaller the text shrinks and scrolls; the link, the
   checkbox and the buttons always stay visible.
3. **Language dropdown** - "Language / Nyelv / Sprache": English, Magyar or Deutsch. The window opens in the language
   of Windows (`sjjgui.agreement_texts.default_language`): Hungarian or German if Windows is set to one of them, English
   otherwise. Choosing another language at once changes the text above, the window title, the license link, the
   checkbox and the two buttons (the texts are in `sjjgui.agreement_texts`; the English text is the authoritative
   one). Nothing else in the program is translated, and the choice is not stored. The wireframe keeps the English
   texts.
4. **"Read the full license (LICENSE.md)"** - a link-styled label ("LICENSE.hu.md" / "LICENSE.de.md" in the other
   languages); a click opens the license in the chosen language in the default browser: the page `LICENSE.html`
   (`.hu.` / `.de.`) that a release ships next to the `.md` file, or, in a git checkout, the `.md` rendered into
   `data/LICENSE.html` (`sjjgui.settings.license_page`). The agreement stays open.
5. **Checkbox** "I will use the files only personally, and I will not share them with anybody." - not ticked at
   start. Ticking it enables "Accept and continue"; unticking it disables the button again.
6. **Decline** / **Accept and continue** - "Accept and continue" is disabled until the checkbox is ticked. Accept closes
   the window and the program continues: the console logs "Agreement accepted. Generated files are for personal use
   only and must not be shared." and the requirements check starts ("Checking the requirements..."). Decline closes
   the window, the main window is destroyed and the program ends.
7. **The window's close button** - the same as Decline.
8. **Remembered window size** - the first time the window is 720 x 640 (`AGREEMENT_SIZE`), centred on the screen; its
   minimum size is 640 x 600 (`AGREEMENT_MIN`, which also enlarges the 640 x 520 remembered by older versions). On
   every close (Accept, Decline or the close button) its position, size and maximized state are saved in the GUI
   settings (`geometry_agreement` / `state_agreement`, `sjjrs.winpos.save_window`) and restored at the next start
   (`place_window`).

## Keyboard

No shortcuts of its own (Enter and Escape do nothing); Space toggles the focused checkbox or presses the focused
button, as in every ttk widget.

## No copyrighted content

The wireframe shows only the program's own texts. It contains no song title, no lyric and no text, logo or image of
jw.org; `tests/test_wireframes.py` checks this for every wireframe.

---

If the wireframe changes, all three languages must be updated: `wireframe-agreement.html`, `.hu.html`, `.de.html` and their `.md`, `.hu.md`, `.de.md` files.
