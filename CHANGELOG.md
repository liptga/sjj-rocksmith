# Changelog

What changed in each release of sjj-rocksmith, the newest first. To use a release, download `sjj-rocksmith-<version>.zip` from the [releases](https://github.com/liptga/sjj-rocksmith/releases), unzip it anywhere and double-click `start.cmd`.

## 1.8.1

### Fixes

* **Song 156 in German no longer stops the run.** Its melody differs from the Hungarian one the taps were made on, so its
  times come from the Hungarian lead sheet, which was missing when only German was chosen. The program now reads the
  Hungarian lead sheets (songs 152-164) for every language. Nothing more is downloaded, and the tap file was right.

## 1.8.0

### New

* **Minimum button in the package editor** (⚙ Packages): one package per song with the basic lead, rhythm and bass
  arrangements, for the least disk space and time.

### Changes

* **The bass stems are made only when a package needs them.** Separating the recordings with Demucs is the longest step; it
  is now skipped when no configured package has an arrangement made from the recording's bass.
* The time estimate printed before the Demucs run tells the CPU and the NVIDIA card apart.
* The READMEs start with the requirements: hardware, disk space and measured times.
* A song that has none of the listed bass arrangements no longer stops with an error.
* The READMEs say that Rocksmith has to be prepared for custom DLC, and that the generated DLC files must not be shared on
  CustomsForge either.

## 1.7.0

This release shows how far a job is, saves a log file for problem reports, and gives the check tracks a clearer name.

### New

* **Progress bar.** One line above the console, over the full width of the window, for Download resources, Generate
  Arrangement Preview and START. It shows the current step and song, the percent of the whole job, the elapsed time and
  a rough estimate of the time left.
* **Log file.** Everything the console shows is also saved with times in `data/logs/` (one file per start, the newest 20
  are kept). When something goes wrong, attach the newest file to your report. The path of your home folder is
  replaced by `~` in it.
* **The first start shows what it installs.** `start.cmd` prints which Python package is being downloaded and installed,
  instead of staying silent for minutes.

### Changes

* **"Check track" is now called "arrangement preview"** in the window, the documentation, the license and the
  agreement text: the buttons are **Generate Arrangement Preview** and **Playing Arrangement Preview**. The names of the
  generated files (`NNN_check_*.mp3`) did not change.
* The number of parallel processes follows one rule in every tool: `rocksmith.jobs` of `sjj_config.json` when it is set,
  otherwise the logical processors x 1.5, limited by the free memory (now also on Linux / WSL). `--jobs` on a command
  line still wins. `tools/beat_tightness.py` and `tools/svg_score.py` used one process by default before.
* **Adding or changing a package is faster.** The `align` step makes only what is new: the recording is read only for a
  new arrangement preview, only new or changed covers are drawn, and the tap check leaves out the songs that did not change.

### Documentation

* The READMEs describe the parallel processing and how long a full run takes on a sample PC.

## 1.6.4

This release only changes how the release notes are kept.

### Documentation

* The release notes of all releases are now one file, `CHANGELOG.md`, the newest release first, instead of one file per
  release in `release-notes/`. The zip holds it (and its page `CHANGELOG.html`) at the top; the READMEs link to it.

## 1.6.3

This release fixes a crash of the alignment step on machines with little free virtual memory.

### Fixes

* The default number of parallel worker processes (`--jobs`, config `rocksmith.jobs`) was the logical core count + 50 %,
  whatever the memory. Every worker loads numpy/scipy/librosa afresh (Windows starts processes, it does not fork), so
  with many cores the page file ran out and the workers died with "DLL load failed ... the paging file is too small".
  The default is now also capped by the free commit memory (about 1 GB per worker, at least one worker). A `jobs`
  value set by hand in `sjj_config.json` still wins.

## 1.6.2

This release only corrects the documentation of the agreement window.

### Documentation

* The Hungarian and the German picture of the agreement window now show the window with its Hungarian and German texts
  (title, agreement, language dropdown, license link, checkbox and buttons); before they showed the English ones. The
  explanations name the buttons as the window of that language does.

## 1.6.1

This release makes the first-start agreement window available in Hungarian and German and fixes the license link.

### New

* **The agreement window speaks three languages.** It opens in the language of Windows when that is Hungarian or
  German, otherwise in English. A dropdown below the text ("Language / Nyelv / Sprache") switches between English,
  Hungarian and German at once: the agreement text, the window title, the license link, the checkbox and the buttons
  change. The rest of the program stays English. The English text is the authoritative one.

### Fixed

* **The license link opens a properly formatted page**, in the language chosen in the window. A release opens its own
  `LICENSE.html` (or `LICENSE.hu.html` / `LICENSE.de.html`); before, the link showed the raw Markdown marks.

### Documentation

* The picture and the description of the agreement window show the language dropdown, in English, Hungarian and
  German.

## 1.6.0

This release brings four new bass arrangements that play the melody, livelier fills and ornaments, and a new set of
seventeen colour packages, one style each, in which no arrangement appears twice under another name.

### New

* **Four melody basses:**
  * `bass_melody_octaves`: the melody on the bass with octave shapes.
  * `bass_melody_octaves_expr`: the same with slides and an upper octave answering on held line ends.
  * `bass_melody_slap`: the melody slapped with the thumb, the longer or downbeat notes popped as octaves.
  * `bass_melody_slap_expr`: a funkier version with slides, fall-offs and dead notes.
* **Equivalent arrangements are dropped.** Two arrangements of a song count as the same when they are for the same
  instrument and Rocksmith shows the same notes, chords, techniques and fingerings (the tone does not count; lead and
  rhythm guitar are one instrument, the bass another). Such a duplicate does not appear in any package of that song;
  the package plays its reserve instead. This is checked on every generation, so later arrangements are covered too.
* **Finger numbers on every arrangement.** The single notes of every arrangement now carry finger numbers, not only
  those of the expressive variants.

### Changed

* **Seventeen style packages** instead of nineteen. Each holds one lead, two rhythm and two bass arrangements (plus
  reserves), and the style shows after the song title:
  * Blue (the printed song), Orange [acoustic], Yellow [choir], Red [organ], Purple [swapped roles],
    Brown [recording], Green [rock], Teal [octaves], White [fingerstyle], Lavender [chamber], Khaki [country],
    Olive [bluegrass], Pink [jazz], Mint [bossa nova], Coral [ska], Lime [funk], Slate [slap].
  * The Black and Sky packages are gone; their arrangements moved to other packages.
  * Every unique arrangement of every song is in at least one package of that song, and no package plays the same
    arrangement twice with two tones.
  * The packages get fresh arrangement IDs, so the game does not mix up old scores with new parts.
* **`lead_fills` sounds more like a guitarist:**
  * about one fill every four lines, spread over the whole song instead of crowding at the start;
  * varied rhythms (a rest first, dotted, sixteenths, anticipations, triplets on slow songs, groups of three in 6/8);
  * fills answer the line's direction, now and then echo the last sung motif, and land on chord tones;
  * country / gospel touches: blue notes, double stops in thirds and sixths, bends, slides and vibrato.
* **The plain-sounding expressive basses got ornaments.** `bass_expr`, `bass_high_expr` and their guitar copy
  `rhythm_bassline_expr` now have about one slide per line, hammer-ons and pull-offs, and fall-offs on held line ends,
  so they differ from the plain version in almost every song.

### Documentation

* The READMEs, the page of the default packages and the package editor picture describe the seventeen packages, in
  English, Hungarian and German.

## 1.5.1

This release brings harmonic ornaments, seven new arrangements in ska, bossa nova and funk styles, three new colour
packages and check tracks whose recording volume you can set.

### New

* **Harmonic ornaments.** A few long notes ring as natural harmonics of the same pitch, at most one per line and five
  per song, in `lead_expr`, `bass_high_expr`, `bass_melody_expr` and `bass_arp_high_expr`. In `rhythm_arp_expr` a
  closing open string now and then rings as its 12th-fret harmonic. Not every song gets one.
* **Seven new arrangements:**
  * Ska:
    * `rhythm_ska`: the skank, short choked upstroke chords off the beat (every offbeat on fast songs, beats 2 and 4
      on slow ones).
    * `lead_ska`: the melody in thirds, staccato like a horn section, with the line ends held.
  * Bossa nova:
    * `bass_bossa_expr`: the bossa bass, leading into a new bass note from a half step away and now and then sliding
      into it.
    * `rhythm_bossa_expr`: the bossa comping. Now and then the next chord is played a fret higher or lower and slides
      into place, and here and there a gentle 6th, 9th or major 7th colours a chord without rubbing against the melody.
  * Funk:
    * `bass_octaves_expr`: the octave bass with ghosted octaves, half-step approaches and short runs into the next line
      where the melody rests.
    * `bass_slap_expr`: a slap-and-pop groove in sixteenths with dead notes and rests, busier in the second half and
      the chorus, with short fills and a hammer-on now and then.
    * `rhythm_funk`: the chicken scratch, short chord stabs with fret-hand-muted scratches between them.
* **New techniques:** the chord slide (in `rhythm_bossa_expr`), dead notes (in `bass_slap_expr`) and muted scratches (in
  `rhythm_funk`). The funk grooves use eighths instead of sixteenths on fast songs.
* **Three new default packages**, nineteen in all:
  * **Coral** (" [ska]"): the staccato and the held thirds lead, the skank and both walking basses.
  * **Olive** (" [bluegrass]"): the tremolo lead, the country thirds, banjo rolls, Carter style and the boom-chick bass.
  * **Lime** (" [funk]"): the staccato lead, the lead with fills, the funk rhythm, the funk slap and octave basses.

  Every arrangement of every song is in at least one package of that song.

### Changed

* **The Mint package is now the bossa nova package** (" [bossa nova]", it was " [latin]"): the chord melody, the plain
  and the expressive bossa comping and the plain and the expressive bossa bass.
* **The check tracks no longer contain the recording.** The recording is written once per song
  (`NNN_check_recording.mp3`), and each arrangement's check track holds the metronome and the synthesized part. The
  player in the window plays the two together, each with its own volume, so you can turn the recording down or off to
  hear an arrangement better. The tap debug page does the same in the browser, where the two tracks may drift slightly;
  the player in the window is the more exact one.

### Documentation

* The annotated pictures of the windows, the page of the default packages, the overview diagram and the license are
  now also available in Hungarian and German. The pictures keep the program's English texts; the explanations are
  translated.
* The main window picture now shows the "Install missing..." button and the dialog it opens.

## 1.5.0

This release brings 22 new arrangements in many guitar and bass styles, six new colour packages and a new album cover.

### New

* **Sixteen style arrangements**, with palm mute, harmonics, tremolo picking, slap and pop as new techniques:
  * Bass:
    * `bass_eighths`: steady rock eighths on the root.
    * `bass_octaves`: root and octave alternating (disco / pop).
    * `bass_slap`: the octave bass slapped and popped.
    * `bass_bossa`: the bossa nova bass, root and fifth.
  * Rhythm guitar:
    * `rhythm_travis`: Travis picking with an alternating thumb.
    * `rhythm_carter`: the boom-chick with bass runs into the chord changes (Carter style).
    * `rhythm_roll`: banjo rolls over three strings.
    * `rhythm_chug`: palm-muted power chords in eighths (rock).
    * `rhythm_bossa`: bossa nova comping, the thumb on the bass and syncopated chords.
    * `rhythm_harmonics`: natural harmonics that sound tones of the chord.
    * `rhythm_arp_expr`: the arpeggio with fingerstyle ornaments (hammer-ons, pull-offs, slides, vibrato).
  * Lead guitar:
    * `lead_harmony`: the melody with the third below it (country thirds).
    * `lead_chord_melody`: the melody on top of the chord.
    * `lead_descant`: a second voice above the melody.
    * `lead_tremolo`: the melody with tremolo picking on its long notes (mandolin style).
    * `lead_fills`: the melody with short pentatonic fills between the lines.
* **Six more arrangements:**
  * `bass_walk_expr`: the walking bass with fills. Before a chord change it plays two eighths or a triplet into the
    next root, with hammer-ons, pull-offs and a slide into the root.
  * `bass_arp_high`: the arpeggio bass one octave higher, where it sings instead of rumbling. It goes up to the 21st
    fret, or the 19th with **Short-scale bass** ticked; a note above that is played an octave lower.
  * `bass_arp_expr`: the arpeggio on the rhythm of the recording's own bass, with a few slides, hammer-ons and
    pull-offs. It needs the bass track separated by Demucs.
  * `bass_arp_high_expr`: the same, one octave higher.
  * `rhythm_walk_expr`: the expressive walking bass on the guitar, an octave above the bass.
  * `rhythm_walk_comp`: jazz comping on the guitar. The walking bass is on the low strings on beats 1 and 3, short
    chords on the top three strings on beats 2 and 4, always within reach of the hand.
* **Six new default packages**, sixteen in all:
  * **Pink** (" [jazz]") holds the walking-bass family and the jazz comping.
  * **Sky** (" [high arpeggio]") holds the high arpeggios.
  * **Khaki** (" [country]"): the country thirds, Travis picking, Carter style, banjo rolls and the rock eighths on the bass.
  * **Slate** (" [rock]"): the lead with fills, palm-muted power chords, the octave and the slap bass.
  * **Mint** (" [latin]"): the tremolo lead, the chord melody, the bossa comping and the bossa bass.
  * **Lavender** (" [chamber]"): the descant, the harmonics, the ornamented arpeggio and fingerstyle, the hymn bass.
  * Brown's second bass is now the arpeggio on the recording's rhythm, where the song has a separated bass track.

  Every arrangement of every song is still in at least one package of that song.

### Changed

* **The album cover lists the package's arrangements.** It has one row per instrument, with an icon and the short names
  of the main and the bonus arrangement. It is drawn at the sizes Rocksmith shows it (64, 128 and 256 pixels), so the
  song list shows it sharp.
* **DLC Builder's sources are downloaded inside the program's folder**, into `data/rs2014net/`, and no longer next to
  it. An earlier download next to the folder is no longer used and can be deleted.

### Fixed

* **The check audio of every guitar arrangement sounds its single notes.** The `_check_rhythm_finger.mp3` files were
  silent, and `_check_lead_melody_chords.mp3` played only the chords, without the melody.

## 1.4.1

This release is about setting the program up on a fresh Windows, tried in Windows Sandbox.

### New

* **`start.cmd` can install winget too.** Where Windows has no winget (Microsoft's package manager, needed to install
  Python and the other requirements), `start.cmd` offers to install it together with Python. It first shows the
  commands it would run, and installs only when you answer Y.
* **Install missing... installs the Android SDK**, without Android Studio (only needed for *Build Android app*). It is
  not ticked by itself: ticking it accepts the Android SDK licence.

### Changed

* **Demucs is ticked in Install missing...** It is optional, but the arrangements that follow the recording's bass need
  it.

### Fixed

* **The package builder compiles on a fresh Windows.** Where the NuGet configuration had no package source, the `setup`
  step stopped with "Unable to find package ...".
* **Downloads no longer fail with `CERTIFICATE_VERIFY_FAILED`** on a Windows that has not fetched a root certificate
  yet.
* The Install missing... window is as high as its items need.

## 1.4.0

### New

* **Keep your own package layouts.** The package editor (**⚙ Packages**) has two new buttons:
  * **Save as...** writes the layout you see in the editor to a file of your choice, so you can keep several layouts or
    give one to someone else;
  * **Load...** brings such a file back into the editor. It takes effect when you press **Save**, which first lists the
    packages that change, as always.

## 1.3.2

This release makes the lead and bass parts easier to play. There are no new arrangements; many of the existing ones
use other frets now.

### Changed

* **The guitar versions of the bass parts use all six strings.** They sound the same as before (an octave above the
  bass), but are no longer tied to the strings and frets of the bass: they stay in frets 0-4 wherever the notes allow
  it. In the Hungarian book every `lead_low` and `lead_low_expr` fits there (before: only about ten songs), and 151 of
  the 161 `lead_melody_chords_low`; the rest of these go up to fret 8 at most, and the drop D line
  (`rhythm_bassline_dropd`) mostly needs frets 5-6.
* **The frets are chosen by the position of the hand.** Notes that the hand reaches without moving count as one
  position, so the hand shifts less often: for example about one sixth fewer shifts in `lead`, and next to none in the
  walking bass.
* **The Short-scale bass checkbox now changes the frets too**, not only the fingering: with it the hand spans four
  frets in the low positions as well. Without it (long scale) the span is narrower below fret 7.

### Fixed

* **The walking bass no longer asks for notes below the low E string** (they were charted as the open E, a wrong
  note).
* **A changed arrangement rebuilds its package.** The `build` step used to keep the old package when only the
  arrangement files of a song had changed.

## 1.3.1

### New

* **Ten guitar arrangements made from the bass parts**: the bass lines and the low melody on the four low strings of
  the guitar, the same strings and frets as on the bass, an octave higher.
  * leads: `lead_low` (the bass melody solo), `lead_low_expr` (the same with expression) and `lead_melody_chords_low`
    (the low melody with a double stop under it); `lead_melody_chords` adds the double stop under the melody at the
    lead octave;
  * rhythms: `rhythm_bassline`, `rhythm_bassline_dropd` (drop D), `rhythm_bassline_chords` (with double stops),
    `rhythm_walk` (walking bass), `rhythm_hymnbass` (the hymn bass) and `rhythm_stembass` (the recording's own bass
    rhythm, see below).
* **Expressive arrangements**: `lead_expr`, `bass_melody_expr`, `bass_expr`, `bass_high_expr`, `lead_low_expr` and
  `rhythm_bassline_expr` (the expressive bass line on the guitar) have hammer-ons and pull-offs on the slurred notes and on the notes sung to one
  syllable, slides where a singer would glide (at most one per printed line), a fall-off at the end of a section and
  vibrato on long bass melody notes.
* **The hymn bass on every song** (`bass_hymn`, and on the guitar `rhythm_hymnbass`): a bass line made from the melody
  and the chords, now on every song.
* **The recording's bass** (`bass_stem`, `rhythm_stembass`): the rhythm the bass of the recording plays in every bar,
  on the pitches of the printed bass, or of the hymn bass on the 17 four-part songs whose printed bass would have to be
  folded up an octave too often. It needs the optional Demucs venv (below); without it these two arrangements are left
  out and everything else is built.
* **Two new default packages**: Black, the "low strings" package (the guitar copies of the bass parts), and Teal, the
  guitar bass-line package. Green and Purple lead with the new guitar arrangements, and every arrangement a song has is
  in at least one of its default packages.
* **How to help** (*Contributing* in the READMEs): correcting tap files where a song runs early or late, reviewing the
  Python code, and a musical review of the arrangements, through GitHub issues and pull requests.
* **Short-scale bass** checkbox (under *Package for*; `--bass-short-scale` on `make_all.py`): the fingered bass parts
  (`bass_melody_expr`, `bass_arp`) use one finger per fret everywhere instead of the 1-2-4 fingering of the low
  positions. The frets do not change.
* **Demucs is an optional requirement** of the window, with its own row and install help (also the CUDA build of
  PyTorch for an NVIDIA card, about five times faster). The `beat` step writes the bass stem from the same Demucs run.
  Demucs runs are now repeatable, and the shipped beat files were made again with them.
* **Install missing...** in the window's Requirements box: it lists exactly what it would download and from where,
  and installs the ticked items by itself: .NET 10 SDK and Git (winget), the Visual C++ and DirectX runtimes Wwise needs,
  the Java JDK and the Demucs venv. Wwise itself you install yourself (its licence): the button opens the
  Audiokinetic download page and the page of CustomsForge's Ignition, which offers Wwise 2021.1 without an account.
* **`start.cmd` offers Python**: when no Python 3.11 or newer is found, it asks and installs Python 3.14 for your
  Windows user with winget.
* **Smart App Control** row in the Requirements box: Windows 11's Smart App Control blocks the package builder (it is
  compiled on your computer, so Microsoft does not know it) and the unsigned Wwise. The row is red while it is on; its
  info says how to turn it off.

### Changed

* **DLC Builder no longer has to be installed.** The packages were always built with its libraries, compiled from
  their sources; the installed program was never used, and DLC Builder 3.5 does not even start without the .NET 8
  runtime. You can still open the `.rs2dlc` projects in it (the READMEs say what it needs).
* **Wwise needs the DirectX 9 runtime of June 2010** (its `d3dx9_43.dll`, which Windows does not have): the Wwise row is
  red without it, and *Install missing...* installs it from Microsoft.

### Fixed

* **The `align` step no longer crashes on a fresh installation.** The parallel worker processes (one per processor core)
  compiled the same audio analysis code at once into librosa's cache and corrupted it ("BrokenProcessPool"). The code is now compiled once
  before the workers start, and a broken cache is rebuilt.
* **DLC Builder's arrangement check finds nothing any more**: no slide from or to an open string
  (FingerChangeDuringSlide), and no tied note whose sustain runs into a new phrase (PhraseChangeOnLinkNextNote).
  The whole Hungarian book now passes the `check` step with 0 issues.
* **The package editor's small windows open in the middle of the editor.** The info window of an arrangement or a
  tone and the two questions (save the changed packages, discard the unfinished changes) used to open at the top left
  of the screen.
* `make_all.py --help` and its messages print on any console code page.
* The default-packages page and the READMEs describe the packages as they are configured (the hymn bass is on every
  song, Brown's bonus rhythm is the walking line, Purple's and Black's rhythm order, the dropped bonuses).

## 1.2.2

changed, everything is generated again into `data/V1.2.2/`. The downloads and your tap files are kept.

The arrangement IDs of the arrangements that were already there are the same as in 1.2.1: replace the 1.2.1 packages
in Rocksmith's `dlc` folder with the new ones, the game keeps their statistics. The new arrangements start from zero.

### New

* **Three rhythm arrangements that play the harmony the book writes**: the two inner voices of the score, alto and
  tenor, on the guitar instead of chords built from the chord symbols. Every song has them: the lead sheets (152-164)
  print no inner voices, so there an alto and a tenor are generated from the melody and the chord symbols, in the
  voice leading of the book's four-part songs (measured and tuned on their printed voices).
  * `rhythm_voices_simple` ("alt és tenor, egyszerűen"): one two-note shape per beat, held; it changes only on a beat
    or at a chord change, the notes in between are left out;
  * `rhythm_voices` ("alt és tenor szólam"): every note of the two voices as written, passing notes too;
  * `rhythm_voices_bass` ("alt, tenor és basszus"): as `rhythm_voices`, plus the bass voice on the low strings (on a lead sheet the generated
    hymn bass of `bass_hymn`).
* **Yellow and red play them**: yellow's rhythm parts are `rhythm_voices_simple` and `rhythm_voices`, red's are
  `rhythm_voices` and `rhythm_voices_bass`, in every song. If you have your own packages (`data/packages.json`), they stay as they are: add the new
  arrangements in the package editor.
* The check audio also plays the single notes of these parts.

## 1.2.1

changed, everything is generated again into `data/V1.2.1/`. The downloads and your tap files are kept.

The arrangement IDs are the same as in 1.2.0: replace the 1.2.0 packages in Rocksmith's `dlc` folder with the new
ones, the game keeps its statistics.

### Changed

* **Every arrangement has a complete description in the intro text.** Four of them said only how they differ from
  another arrangement, so on their own they did not tell what they play:
  * `bass_chords`: "ugyanez magasan" (same, high) is now "kvint, oktáv, írott" (fifths, octaves, written);
  * `bass_dropd`: "drop D" is now "mély oktáv, drop D" (low octave, drop D);
  * `rhythm`: "akkordok" (chords) is now "írott akkordok" (printed chords), so it is told apart from the simple and
    the full chords;
  * `rhythm_arp`: "arpeggio" is now "fingerstyle, fogásokkal" (fingerstyle, chord shapes), so it is told apart from
    the plain fingerstyle part.

  The same descriptions are shown in the package popup and on the page `docs/default-packages.html`.

## 1.2.0

changed, everything is generated again into `data/V1.2.0/`. The downloads and your tap files are kept.

**Before you copy the new packages into the game, delete the old packages of this program from Rocksmith's `dlc`
folder.** Every arrangement has a new ID in this version (see "Fixed"), so the game counts them as new songs: their
statistics start from zero, and old and new packages side by side would show every song twice.

### New

* **Package editor, second version**: a package now has a free name and a free colour (any RGB colour, chosen with the
  colour chooser; colours too close to another package are refused) instead of a fixed palette. Every arrangement in
  a slot has its own tone: drag a tone onto it. The editor shows the tone of every entry, a description of every tone
  and how many songs get each arrangement, and it has auto-hiding scrollbars.
* **Only the changed packages are made again**: saving the editor lists the packages that changed and deletes only
  their generated files; the next START regenerates only those, the rest stays as it is.
* **A tone catalogue of 22 tones** built from the gear of the game's own tones, each described by its musical style
  and decade (e.g. "60s soul pop", "70s hard rock"). The arrangements have default tones from it.
* **New bass arrangements**: `bass_boomchick` (a two-beat bass, root on beat 1 and fifth on beat 3) and `bass_arp`
  (the chord broken into one note per beat), with two new bass tones for them.
* **The default set has eight packages**: blue, green `[akkordos]`, yellow `[szóló]`, red `[drop D]`, purple
  `[legato]`, orange `[pengetés]`, brown `[teljes]` and the new white `[arpeggio]`. The page
  `docs/default-packages.html` describes every package, arrangement and tone.
* **The intro text tells how each arrangement sounds**: the silent intro of every song lists the arrangements of the
  package with the style of their tone, e.g. "Basszus: dallam szólóban / 60s soul pop". The second arrangement of an
  instrument is "Lead2", "Ritmus2", "Basszus2" (English: "Rhythm2", "Bass2") instead of "Bonus ...".
* **Annotated pictures of every window** (`docs/wireframe-*.html`, `docs/package-editor-wireframe.html`), linked
  from the READMEs.
* **The documents of the zip open in a browser**: every Markdown file of the release (READMEs, licence, release notes,
  the pictures' notes) also comes as an HTML page.

### Fixed

* **Rocksmith crashed when leaving a song, or an arrangement was missing from the song's list.** The game allows at most
  five playable arrangements per package (the vocals do not count), and a package could get six (two leads, two
  rhythms, two basses). Now every package has at most five: when it would get six, the second arrangement of one
  instrument is left out. Which instrument is a setting of each package in the editor ("Over 5 arrangements, drop the
  bonus of": Lead, Rhythm or Bass); every default package drops the second lead. Writing the DLC Builder projects
  stops with an error if a package would still get more than five.
* **New arrangement IDs**: the game remembers arrangement IDs and could keep misbehaving on the IDs of a package that
  once crashed it, so every arrangement of every package has new IDs (see the note at the top).
* DLC Builder could not load the projects with the new tones (a tone volume was written as a number, not as text).
* Building many songs at once no longer fails on Windows' command-line length limit.
* `rhythm_triads` no longer asks for a barre across an open string, which DLC Builder rejected.

### Not yet checked in the game

The five-arrangement fix was checked in Rocksmith: leaving a song no longer crashes the game. The new bass arrangements and tones, and the faster
intro text (0.18 s a word, so that the styles fit), still need a listen and a look in the game.

## 1.1.0

changed, everything is generated again into `data/V1.1.0/`. The downloads and your tap files are kept.

### New

* **Configurable colour packages**: which packages a song gets, their colours, names and arrangements now come
  from a configuration file instead of the code. Without your own file (`data/packages.json`) the built-in default is
  used; it keeps the four packages of 1.0.7 (blue, green, yellow, red) exactly as they were.
* **Package editor**: the "⚙ Packages" button above START opens it. On the left are the arrangements of each
  instrument (the "i" tells how each one is made) and the tones, numbered; on the right the packages with their lead,
  rhythm and bass slots. Drag arrangements into a slot in priority order: the first two available ones go into a song
  (green rows), the others (yellow) move up when one of them is missing for a song. Drag a tone onto an arrangement
  to change its tone in that package. Every package always has the vocals. Saving a changed layout deletes, after a
  warning, the generated Rocksmith files of this version; the next START makes them again.
* **Three new packages** in the default: purple `[legato]`, orange `[pengetés]` (strumming) and brown `[teljes]`
  (full).
* **New arrangements**, all of them with sections (verse, chorus, bridge, outro), so the game's Riff Repeater can
  practise only the chorus:
  * Lead: `lead_legato` (hammer-ons and pull-offs on melismas and slurred melody notes, slides, vibrato on
    fermatas and long phrase ends, finger numbers).
  * Rhythm: `rhythm_arp` (fingerstyle shown as arpeggio), `rhythm_pattern` (a strumming pattern per meter, up strums on
    the treble strings), `rhythm_full` (textbook strummed chord shapes, sus-chord resolutions as hammer-on / pull-off),
    `rhythm_boomchick` (alternating bass and strum), `rhythm_triads` (three-note triads on the top strings).
  * Bass: `bass_melody_legato`, `bass_hymn` (a moving hymn bass for the lead sheets 152-164), `bass_stem` (the
    rhythm of the recording's own bass; only where its bass track has been separated with Demucs,
    `tools/bass_stem.py`).
* **Eight new tones** to choose from in the editor (acoustic, chorus, warm jazz, tremolo, crunch, DI bass, mellow
  bass, chorus bass); the new arrangements use some of them by default, the old ones keep their tones.

### Fixed

* `index.html` of the generated songs lists the check audio of every arrangement a song has, and only files that
  exist; a run with `--no-check-audio` no longer deletes the bass check audio.

### Not yet checked in the game

The new packages build without errors in DLC Builder, but they have not been played in Rocksmith yet: the techniques,
the sections, the tones and their loudness need a listen.

## 1.0.7

changed, everything is generated again into `data/V1.0.7/`. The downloads and your tap files are kept.

### Changed

* **Lyric lines from the songbook's EPUB**: the lines now come from the songbook's EPUB that jw.org offers for
  download: one file of about 1 MB per language (`data/epub/sjj_<lang>.epub`) instead of one page request per song.
  The text is the same. The few songs the EPUB lacks (Hungarian 159-164) are still read from their public page, once.
  Hungarian song 35 is also read from its page, because its EPUB line break differs from the printed song (config
  `text.page_songs`). The Android tap app does the same.
* The JW Library file is still used for the sheet-music graphics (songs 152-164), the song titles and the book name.

## 1.0.6

changed, everything is generated again into `data/V1.0.6/`. The downloads and your tap files are kept.

### New

* **Lyric lines from the public pages**: the lyric lines of the songs are now read from the songbook's public pages on
  jw.org instead of the encrypted JW Library file. The first start downloads them once (a few minutes, one page per
  song and language, with a pause between requests) into `data/mp3/sjjm_<lang>_NNN_text.json`; later runs use the
  saved files. The Android tap app fetches the pages itself and no longer downloads the JW Library file.
* The JW Library file is still used for the sheet-music graphics (songs 152-164), the song titles and the book name.
  Nothing in the program decrypts it any more.

## 1.0.5

changed, everything is generated again into `data/V1.0.5/`. The downloads and your tap files are kept.

### New

* **Newest Python**: `start.cmd` now starts the newest installed Python 3 (Python 3.15 works) and builds its own
  `.venv` again when that Python's version differs from the one it was made with. The first start after the update
  therefore installs the packages again (a few hundred megabytes).
* **Unchanged songs are skipped**: the arrangement step remembers what each song was built from (taps, score,
  recording, code, options) and does not rebuild a song when nothing changed. `--force` rebuilds it.
* **Android tap app** rebuilt with current tools (Android Gradle Plugin 9.5, Gradle 9.9, Android 16 / API 36 target);
  it still runs on Android 10 and newer. Building it needs the Android SDK platform 36 and build-tools 36.
* **Songs 1-164** are covered by `--all` (the lead sheets 152-164 were left out before).

### Fixes and robustness

* Closing the window no longer leaves job processes running; worker threads hand their results to the window safely.
* Downloads of the JW Library files are validated and replaced only when complete; a recording list with entries
  without an id no longer stops the download.
* The recording is decoded once per song and the click track computed once, so building is faster.
* `sjj_rs.py` exits with an error when a song fails and no longer shows the stale report of a failed song.
* The Rocksmith2014.NET clone is pinned to a known-good commit; `requirements.txt` has upper bounds; RsBuild reports a
  build without packages as failed.
* The `jwpub` database is extracted again when the jwpub file is newer. Word ordering in lyric matching is
  deterministic.
* Many internal clean-ups found by code review and static analysis; the tests cover 99 % of the code.

### Requirements

Windows, Python 3.11 or newer, git, the .NET 10 SDK, DLC Builder and Wwise 2019-2023. The window's **Requirements**
box checks each of them and explains how to install whatever is missing.

### Not included

The scores, the recordings and everything generated from them are copyrighted. The program downloads them from jw.org
on your own computer. Do not share them, the generated packages, or audio or video recordings made in Rocksmith.

## 1.0.4

changed, everything is generated again into `data/V1.0.4/`. The downloads and your tap files are kept.

### New

* **Tap calibration**: the PC tap window and the Android app now measure how late your audio output plays. You
  calibrate by tapping along with a few short pieces, and each output device keeps its own calibration. Before you tap
  on an output that has no calibration yet, you are asked to calibrate it. Taps are saved with this delay already
  corrected, so a song tapped on headphones and one tapped on the speakers line up the same way.
* **Beat tightness**: the new `beat` step works out how evenly each recording is played and uses this in the tap
  correction. The results for all 164 recordings are already included, so most users never run this step.
* **The existing tap files** have been converted once to corrected times. Songs tapped on the phone were about 30 ms
  early in Rocksmith; this should now be fixed.
* **Smoother tap window**: the spectrogram scrolls more smoothly while you tap.

### Better arrangements

* Tied notes now keep sounding for their full length, including whole-note ties and ties that move to another voice.
* The hand position is chosen by looking at the notes that come next, so the hand moves less. A chord shape's whole
  fret span is kept inside the hand position.
* Lead sheets (songs 152-164): repeat brackets (voltas) are read, a bonus bass part is added, and the gap before the
  intro is shown as its own line.
* Vocals: each paragraph of the JW Library text is one line, with an empty line between verses and before a refrain.

### Other changes

* The agreement window's buttons always stay visible, and the window's minimum size is measured more reliably.
* The README is also available in Hungarian and German, and has an overview diagram and a disclaimer. A license and the
  Git requirement have been added.
* Song titles, book names and lyric fragments are no longer stored in the program itself.
* Many internal fixes found by mutation testing and static analysis.

### Requirements

Windows, Python 3.11 or newer, git, the .NET 10 SDK, DLC Builder and Wwise 2019-2023. The window's **Requirements**
box checks each of them and explains how to install whatever is missing.

### Not included

The scores, the recordings and everything generated from them are copyrighted. The program downloads them from jw.org
on your own computer. Do not share them, the generated packages, or audio or video recordings made in Rocksmith.

## 1.0.2

The first release.

### What it does

It turns the songs of the "Sing Out Joyfully" to Jehovah songbook into Rocksmith 2014 Remastered custom songs (CDLC).
For each song you have tapped, you get a lead part, two rhythm guitar parts, a bass part and vocals, all timed to the
recording.

* **The window (`start.cmd`)** runs everything: the agreement, the requirements check, choosing the language,
  downloading the songbook, the JW Library file and the recordings, the song list, START, and opening the folder of
  the finished `.psarc` files.
* **Score extraction**: the songbook PDF is converted to MusicXML for the Hungarian, English and German editions,
  including the lead sheets of songs 152-164.
* **Arrangements**: there are lead, rhythm, simple rhythm, bass and vocals parts, with capo suggestions and up to four
  colour packages per song (Blue / Green / Yellow / Red). The Green lead uses a distorted tone.
* **Timing from taps**: the notes are placed on the recording from hand-tapped note onsets. The zip already contains
  the taps made so far (`data/mp3/sjjm_H_NNN_marks.txt`). You can tap more songs in the window's tap window, or in the
  Android app and import them as a zip.
* **Check tracks**: each song gets a synthesized track that you can listen to in the window, to check whether the
  parts fit the recording before building the packages.
* **Packaging**: DLC Builder is run in the background to build the `.psarc` packages, which go into
  `data/V1.0.2/dlc/<language>/`.
* **Android tap app**: the *Build Android app* button builds the APK from the included sources (needs a JDK 17-21 and
  the Android SDK 34).

### Requirements

Windows, Python 3.11 or newer, git, the .NET 10 SDK, DLC Builder and Wwise 2019-2023. The window's **Requirements**
box checks each of them and explains how to install whatever is missing.

### Not included

The scores, the recordings and everything generated from them are copyrighted. The program downloads them from jw.org
on your own computer. Do not share them, the generated packages, or audio or video recordings made in Rocksmith.
