# Package editor - what every part does

**English** | [Magyar](package-editor-wireframe.hu.md) | [Deutsch](package-editor-wireframe.de.md)

**Revision 2 is implemented** (2026-11-27); this file and the picture describe
the real window (`tools/sjjgui/packageeditor.py`, model `tools/sjjgui/packageedit.py`).

The annotated picture of the window is [package-editor-wireframe.html](https://liptga.github.io/sjj-rocksmith/docs/package-editor-wireframe.html) (open it in a
browser - GitHub shows only its source; hover an "i" for a variant's description or a tone's style, hover the colour
rectangle for its hover state). This file describes what every part of it does.

Revision 2 (2026-11-26) changed the first version in five points:

1. A package has a **name** (free text, e.g. "Hugó"; the defaults are named after their colours) and a **free RGB
   colour** instead of one of 9 fixed palette colours. The colour is a large rectangle right of the input fields; a
   click opens an RGB colour chooser.
2. **Every arrangement row shows its tone**, and the default package set fills both slots of all three instruments of
   every package and writes a tone out for every arrangement, chosen to fit the arrangement's style (callout 10). A slot
   entry is a variant and a tone, so the same variant may stand twice in a slot with two tones.
3. **A new tone catalogue**: 22 tones described by their sound and style, level with each other, replacing the
   hand-made tones of which some were too quiet (callout 2).
4. A **new package must get a unique name and a unique colour**; until it has them the changes cannot be saved.
5. **Save deletes only the generated files of the packages that changed**; the others are kept and are not rebuilt.

## Opening and closing

- The "⚙ Packages" button of the main window opens the editor as a modal `tk.Toplevel` (`transient` + `grab_set`),
  disabled while a job runs. The editor loads the effective configuration (`data/packages.json`, or the built-in
  default when that file is missing) into an editing copy; nothing is written until Save.
- Window geometry is remembered like the main window's (`gui_settings.json`).
- Cancel, Escape and the window's close button discard the editing copy; when it differs from the loaded configuration
  a "Discard your changes?" question comes first. While a package has no name or no colour, or a name or colour another
  package has, that question is the "not finished" message of the picture instead: it names the package and what it
  lacks, says that the changes cannot be saved like this, and asks whether to discard them ("Discard and close" /
  "Back to the editor", the latter the default; Escape and the question's close button go back to the editor).

## Callouts

1. **Arrangements (left, top).** Every variant of the registry (`sjjrs/variants.py`), grouped Lead / Rhythm / Bass in
   registry order, each with the number of its own default tone and an info icon (hover: tooltip; click, Enter or F1:
   a small popup with the same text) giving the registry's English description, its availability rule and its default
   tone. The list is a drag source only; it never changes.
2. **Tones (left, bottom).** The tone catalogue, numbered 1..22 (guitar tones 1-15, bass tones 16-22), each with a short
   description of its sound and an info icon. Hovering the icon shows a tooltip, a click (or Enter / F1 on a selected
   tone) a small popup, describing the tone's style in a few sentences: what the signal chain does (amp, pedals,
   reverb), how it sounds and what it suits, and the style of song it suits (e.g. "Vintage tube bass:
   a small vintage tube bass amp into a 1x15: warm, woody, short notes with a soft attack, the sound of old country and
   gospel records. Style: 70s country rock."). The text is the tone's `description` in the catalogue. Dragging a tone onto a variant row of the tree sets that package's tone for the variant;
   dropping it on a variant of the other instrument does nothing (guitar tones fit lead and rhythm, bass tones bass).
   The page [the default packages and their tones](https://liptga.github.io/sjj-rocksmith/docs/default-packages.html) (linked from the end of the picture) lists
   every tone with its signal chain, Volume and style (no song names).
   A tone's `Volume` is a gain in dB that the game applies to the tone's output, and how loud a tone is depends on the
   whole chain (a clean amp at gain 1-2 is far quieter than a driven one at the same Volume); the catalogue's volumes
   keep its tones level with each other and with the song, normalised to -16 LUFS by DLC Builder. The tone's in-game
   name is the catalogue name.
3. **Toolbar.** Add package (appends a new, unfinished package after the selected one, see callout 8), Remove package
   (with a confirmation; disabled when only one is left), Up / Down (move the selected package; package rows can also be
   dragged among each other), Remove variant (also Del and the context menu), Default tone (sets the selected variant
   back to its own default tone). The number of packages is shown at the right end.
4. **Package details.** For the selected package (or the package of the selected slot / variant row):
   - **Name**: one free text, shown in the tree, in the song table's column header and in the editor's messages. It must
     be unique (compared trimmed and case-insensitive) and not empty. Renaming does not change the package's folder and
     file key (see below), so a rename alone regenerates nothing.
   - **Colour rectangle**, right of the input fields, the height of the four rows: filled with the package's colour, its
     hex code small at the top. Hover: a blue frame, the hand cursor (`cursor='hand2'`) and the text "Click to change";
     a click (or Space / Enter when it has the keyboard focus) opens the colour chooser (callout 5).
   - **Title suffix** and **intro heading** for H, E and X, as before.
   - **Over 5 arrangements, drop the bonus of**: a read-only drop-down (Lead / Rhythm / Bass, callout 11) with a grey
     hint beside it.
   - Below: the package's folder / file key, read only. It is fixed when the package is first saved: the name made
     ASCII and lower case ("Hugó" -> `hugo`, a number appended when taken); its DLC-key suffix is the shortest unused
     prefix of it, as before. The arrangement IDs are derived from it, so they stay stable when the name changes.
   Edits apply when a field loses focus or on Enter and update the package row's text at once.
5. **Colour chooser.** `tkinter.colorchooser.askcolor(initialcolor=..., title='Colour of "<name>"')`, which on Windows
   is the system colour dialog with Red / Green / Blue (and Hue / Sat / Lum) fields and the spectrum; any colour can be
   picked. A colour too close to another package's (each of R, G, B within 24 of it) is refused with a message naming
   that package, and the dialog opens again. From the colour the cover's text colours follow automatically (white or
   dark text by the colour's luminance, the title text a light / dark tint of the colour), so they are not edited.
6. **Tree (right).** Three levels: package (colour square, name, the H heading and title suffix in the description
   column) -> its three instrument slots Lead, Rhythm, Bass -> the variants dropped there, in priority order. The **Tone
   column shows every variant's tone** (number and name). A row that plays its variant's own default tone is grey, one
   whose tone was chosen for this package black (a `ttk.Treeview` cannot colour a single cell, so the whole row is
   grey). The same variant may appear twice in a slot with two tones (Blue's lead slot: `lead`
   with `lead_clean` and `lead` with `guitar_12string`); a variant dropped into a slot that has it already is added
   with the next tone of its instrument that the slot does not use. A collapsed slot lists its variants inline with their tone numbers. Row colours as
   before: the first two rows of a slot green (they reach the song: main, bonus; 1st / 2nd where availability is
   conditional), the rest yellow ("reserve", moves up when a variant above is missing for a song). An empty slot reads
   "(empty - uses the first package's)" in grey.
   **Coverage:** not every song has every variant (lead and rhythm variants: all 164 songs; `bass_stem` 4, `bass_hymn`
   13, `bass_dropd` 70, `bass_chords_low` 131, `bass` 147, `bass_chords` 148, `bass_melody_chords` 161). So every slot row
   says in how many songs it gets two arrangements ("✔ 2 arrangements in all 164 songs", the row green, or e.g. "⚠ only 1
   arrangement in 149 songs", the row orange), and every variant row in how many songs it is actually used ("used in 149
   songs"; a reserve that is never reached reads "never used"). The numbers come from the songs' `NNN_report.json` of the
   language selected in the main window (the `parts` each song has) and are recomputed after every edit; songs not
   generated yet are left out and named in the tooltip. Without a language chosen in the main window no coverage is
   shown. A slot that falls short is a warning, not an error: Save still
   works (the package then has one arrangement fewer for those songs, or falls back to the first package's). The slot
   whose bonus the package drops (callout 11) counts that bonus as missing, so with the defaults the Lead slot of most
   packages reads "⚠ only 1 arrangement in 164 songs".
7. **Bottom buttons.** Reset to default (replaces the editing copy with the built-in default after a confirmation;
   nothing is written until Save), Load..., Save as..., Cancel, Save (the default button). Save and Save as... are
   disabled while a package is unfinished (callout 8); the reason stands left of Cancel in red.
   - **Minimum** replaces the editing copy, after a confirmation, with a single package holding only the basic lead,
     rhythm and bass arrangement (the bass also in the high octave, which stands in for the low one where a song does not
     have it): one file per song, the least disk space and time, and the bass stems (Demucs) are not
     needed. Nothing is written until Save.
   - **Load...** replaces the editing copy with a package file of your own (after a question when there are unsaved
     changes). A file that is not a valid package file is refused with the reason and nothing changes. Nothing is written
     until Save, which then lists the changed packages as usual.
   - **Save as...** writes the editing copy to a file of your choice, so you can keep several layouts or give one to
     someone else. The editor stays open and the program's packages do not change; the program's own file
     (`data/packages.json`) cannot be chosen, only Save writes it. The tones are not in the file (they are built in).
8. **New package.** Add package inserts "(new package - needs a name and a colour)" with a hatched square, selects it
   and puts the focus into its empty Name field; the colour rectangle is hatched with a red dashed frame and reads
   "Pick a colour". Typing a name fills the empty title suffixes ("[<name>]") and headings ("<name>") as a starting
   point. Under the name a red line says what is still missing ('Name: "green" is already used by "Green"', "Colour: not
   chosen yet", 'Colour: too close to the colour of "Blue"'). The folder / file key line shows the key the package will
   get when saved. Its slots start empty, so it plays the first package's arrangements until variants are dropped in.
9. **Save confirmation**, see Save below.
10. **The default package set**: the table of [the default packages and their tones](https://liptga.github.io/sjj-rocksmith/docs/default-packages.html), linked
    from the end of the picture. Seventeen packages named after their colours, one per style (Blue, Orange, Yellow, Red, Purple, Brown, Green, Teal, White, Lavender, Khaki, Olive, Pink, Mint, Coral, Lime, Slate). Each lists one lead,
    two rhythm and two bass arrangements (main and bonus) and reserves after them, used where a main or bonus is not
    built for a song or was dropped as equivalent to another arrangement of the song. No package plays the same
    arrangement twice: an entry that would only repeat one with another tone is skipped. A tone is written out for every
    arrangement, chosen for the style of the part. Every default package builds five arrangements per song, so none has
    to drop a bonus (callout 11); the Lead slot shows "only 1 arrangement".
11. **Drop the bonus of** (Package box, below the intro headings).
    Rocksmith 2014 Remastered allows at most **five playable arrangements per package** (the vocals do not count); with
    six it crashes when leaving the song (access violation `c0000005`) or hides one of them from the song's list (seen
    on song 11). A package gives up to two arrangements per instrument, i.e. six, so when a song would get six the
    package drops the bonus arrangement of the instrument chosen here: **Lead** (the default, also of every built-in
    package and of a user file without the setting), Rhythm or Bass. A main arrangement is never dropped; when the
    chosen instrument has only one arrangement in a song the next instrument's bonus goes. The choice is saved as the
    package's `drop_bonus` and is part of its fingerprint, so changing it regenerates that package (reason "the dropped
    bonus changed" in the Save confirmation). `tools/make_projects.py` refuses to write a project with more than five
    arrangements, as a safety net.

## Context menu

Right click on a variant row: Move up, Move down, Remove from slot (Del), Set tone (a submenu listing the numbered tones
of the variant's instrument), Default tone, About <variant>. On a package row: Add package, Remove package, Change
colour..., Move up / down. On a slot row: Remove all variants of the slot.

## Drag and drop

- From the arrangement list into the tree: the drop target is the slot row, a variant row inside a slot (insert before
  it), or a package row (append to that package's slot of the dragged variant's instrument). Only the slot of the
  matching instrument accepts a variant: over any other row the cursor shows "not allowed" and releasing does nothing.
  A blue insertion line shows where the variant will land. A dropped variant gets its own default tone.
- Dragging a variant row of a slot to another position in the same slot moves it; dropping a variant from the list into
  a slot that has it already adds a second entry with another tone (callout 6). The same variant may be in any number of
  packages, with a different tone in each.
- Inside a slot: dragging a variant row reorders it (it keeps its tone); dropping into another package's slot of the
  same instrument moves it there.
- Package rows dragged among package rows reorder the packages. The order matters: the first package is the source of
  the fallback for empty slots, and the song table's columns follow it.
- Tones from the tone list onto variant rows, see callout 2.
- Escape during a drag cancels it.

## Keyboard

Del removes the selected variant (or, on a package row, asks to remove the package); Ctrl+Up / Ctrl+Down move the
selected variant or package; Enter on an arrangement / tone row opens its info popup; Escape closes popups, cancels a
drag, then cancels the editor (subject to the "not finished" rule).

## Save

1. Validation: at least one package; every name non-empty and unique; every colour set and not too close to another;
   folders, DLC-key suffixes unique; title suffixes unique per edition (the psarc file name is built from the title); no
   empty heading; the first package has at least one variant in each of the three slots. Errors are listed in one
   message box naming the package and the field; nothing is saved.
2. When the result equals the loaded configuration the window just closes.
3. Otherwise the editor works out **which packages changed**, by comparing a fingerprint per package of the loaded and
   the edited configuration. A package's fingerprint covers what goes into its generated files: its colour, title
   suffixes and headings, the variants of its slots (in order) and the tone of each, the full settings of those tones,
   and the first package's slots for every slot of its own that is empty (the fallback). Not in it: the name and the
   package order (they only show in the editor and the song table). Changed packages are the new ones, the removed ones
   and those whose fingerprint differs.
4. When no package changed (only names or the order did), the file is written without a question.
5. Otherwise the confirmation (the "Package layout changed" dialog of the picture) lists the changed packages with the reason (new, removed, colour
   changed, tone of <variant> changed, arrangements changed, texts changed, file key changed: possible after Load), names the kept ones, and asks "Save and
   delete?" (Cancel returns to the editor).
6. Save and delete removes, in every language, only the files of the changed packages: per song in `rs/<lang>/NNN/` the
   package's project (`<folder>/NNN<suffix>.rs2dlc`, or `NNN.rs2dlc` for the package in the song folder), its cover
   (`NNN_cover_<folder>.png`) and vocals (`NNN_vocals_<folder>.xml`), and its psarc files in `dlc/<lang>/` (found by the
   old title suffix, the same rule the song table uses). The variant XMLs and check audio, which packages share, are
   kept; a variant that no package used before is generated by the next START. Empty package sub-folders are left
   behind. Then `data/packages.json` is written and the song table's package columns are refreshed.
7. The next START regenerates only what is missing or changed: a song whose inputs differ only in the package
   configuration is *refreshed* (the recording is not converted again, every part is built again but a file whose
   content did not change is not rewritten, only missing check audio is made; the report says "refreshed"), and
   `build_dlc.py` builds only the projects whose package is missing or older than the project's inputs.

## Implementation notes (Tkinter and the pipeline)

- Layout as before: a `ttk.PanedWindow` with the left frame (two `ttk.Treeview`s: arrangements and tones) and the right
  frame (toolbar, the package `ttk.Treeview` with the columns `('tone', 'desc')`, the details `ttk.LabelFrame`); the
  bottom button row below.
- Scrollbars: the package tree and both lists get auto-hiding vertical scrollbars (`sjjgui/autoscroll.py`; drawn as
  the thin bar at the tree's right edge), shown only while their rows do not fit; the tree also gets a horizontal one
  under it when its columns no longer fit. Drag and drop works while scrolled: the target row is `identify_row` of the
  visible part, and a drag held within a few pixels of the tree's top (or its heading) / bottom edge scrolls it a row
  at a time.
- The colour rectangle is a `tk.Frame` holding a `tk.Canvas` (the colour, the hex code, the hint, the hatching of a
  package without a colour) right of the four detail rows, `cursor='hand2'`; `<Enter>` / `<Leave>` switch its frame and
  show / hide the hint; `<Button-1>`, `<space>` and `<Return>` call `colorchooser.askcolor`. The tree's colour square is
  a 12x12 `tk.PhotoImage` per RGB value, cached by hex code.
- The song table cannot colour single cells of a `ttk.Treeview`; its package column shows the package's name in the
  header and, in the cells, the nearest of the Unicode coloured squares (blue, green, yellow, red, orange, purple, brown,
  black, white) to the package's RGB colour.
- Schema (`sjjrs/packages.py`, `version: 2`): there is no fixed palette; a package has `name` and `rgb` ([r, g, b]) instead of
  a palette colour; a slot is a list of `{variant, tone}` entries (no per-package `tones` overrides), and the arrangement
  IDs of a second entry of the same variant are those of the part `<variant>#2`; the cover's `text` / `title_text` are computed from `rgb`. A user file of another schema is refused when
  loaded (no conversion: only the built-in default was ever in use). Tones: every catalogue tone gets
  `in_project: true` (none relies on DLC Builder's built-in defaults any more). The arrangement XML of a variant is the
  same for both entries; only the project's tone differs.
- Partial regeneration: `sjj_rs.code_hash()` does not cover the packages; the song's stored inputs hold a hash of the
  package configuration of their own, and a song whose inputs differ only there is refreshed (Save step 7): every
  generated file is written only when its content changed, the covers and vocals of packages no longer configured are
  removed. `build_dlc.py` decides per project (the package name it will get and the project's own inputs), so only the
  deleted or changed packages are built again.
- All edits go through the model (`tools/sjjgui/packageedit.py`), which answers which rows are "reach" or "reserve",
  which packages are unfinished, validates, computes the fingerprints and lists the files a save deletes; the window
  only renders and forwards events, so the window tests can drive it with synthetic events in a hidden root.

---

If the wireframe changes, all three languages must be updated: `package-editor-wireframe.html`, `.hu.html`, `.de.html` and their `.md`, `.hu.md`, `.de.md` files.
