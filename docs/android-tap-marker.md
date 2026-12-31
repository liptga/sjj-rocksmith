# SJJ Tap Marker (Android app)

`android/` is a small, dependency-free Android app (package `hu.sjj.tapmarker`, label "SJJ Tap Marker") for
tapping the note onsets of the songs by ear on a phone. The PC has the same tap screen: the tap window of the main window
(`start.cmd`, click ✔ / ✘ in the Tap File column; `tools/tap_marker.py`). The differences there: nothing is saved
automatically (**Save** writes the tap file *and closes the window*, **◀ Back** closes it without saving), the speed
selector is in the tap window itself, and a mouse click or Space is a tap. Both write
the same tap files (`sjjm_H_NNN_marks.txt`, same line format), which the PC pipeline (`tools/tap_check.py`,
`tools/sjj_rs.py`, `tools/make_all.py`) reads from `data/mp3/`.

The rules of *what* to tap (one tap per distinct note onset, no intro/interlude, ...) are in the README, section
"Tapping". This page describes what the app does and how to use it.

## Features at a glance

* Downloads the song list and all recordings (`sjjm_H_NNN.mp3`) from the jw.org media API, with size and MD5 check;
  already downloaded files are skipped.
* Plays a song at any speed from 0.10 to 1.00 (steps of 0.05), with low latency. The speed is changed by simple
  resampling, so a slowed song also sounds lower.
* Takes the tap time from the touch / key event itself and maps it to the position that was *audible* at that moment
  (audio output latency compensated), in seconds of the original recording - so taps made at reduced speed are
  just as valid as taps at full speed.
* Full-screen tap surface with a scrolling spectrogram, the earlier taps drawn as lines and a "click" sounded at
  every earlier tap during playback.
* Tap editing while stopped: move a tap by ±10 / ±50 ms, delete it, jump between taps - for one tap, for it and all
  later ones, or for all taps.
* Continue after the last tap of a song tapped earlier, or start over.
* Lyrics: the previous, current and next printed line (paragraph) of the song, in Hungarian, English or German.
* Exports all tap files as one zip (Downloads folder + share dialog) and imports a zip of tap files.

## Requirements and installation

* Android 10 or later (minSdk 29, targetSdk 34); portrait orientation only. The only permission is Internet access.
* Build (on the PC): needs a Java 17-21 JDK and the Android SDK (platform 34, build-tools 34); the window's
  Requirements box (`start.cmd`) shows both under "Android app (optional)", with install help. Then press
  **Build Android app** (below "Playing Arrangement Preview"), or on the command line (with `JAVA_HOME` and `ANDROID_HOME`
  set):

      python tools/build_apk.py            # --force rebuilds

  It runs `gradlew assembleDebug` in `android/` (the first build downloads Gradle, internet needed, several minutes)
  and copies the APK to `data/V<version>/apk/sjj_tap_marker_V<version>.apk`; the app's versionName is the program
  version. A version is built only once: when its APK exists the button just opens the folder. Install it with
  `adb install -r <apk>` or by copying it to the phone.
* Tests (JVM, Robolectric, JaCoCo): `./gradlew coverageCheck` in `android/`; it fails below the coverage targets of
  `pyproject.toml` (see the `testing` skill).

## Where the files are on the phone

| What | Location |
|---|---|
| Recordings `sjjm_H_NNN.mp3`, tap files `sjjm_H_NNN_marks.txt` | `Android/data/hu.sjj.tapmarker/files/mp3/` (app-specific external storage) |
| Song lists (`index.json`, `index_E.json`, `index_X.json`), lyrics databases (`sjj_<lang>.db` + `.md5` stamp) | the app's private internal storage |
| Exported zip | `Download/sjj_tap_files_YYYYMMDD_HHMM.zip` |

Uninstalling the app deletes the recordings *and the tap files*: export them first.

## Main screen

From top to bottom:

* **Download** - fetches the Hungarian song list (only songs 1-499; higher numbers are narrations), then, if another
  language is selected, that language's song list (titles and paragraph markers) and the song pages
  (`WebText.java`, for the lyrics; cached as `sjjm_<lang>_NNN_text.json`, about 1 s between two pages; no jwpub is downloaded), then every recording that is missing or
  has the wrong size. Progress and the result ("Done: N songs downloaded, failed: M") appear in the status line. The
  button and the language selector are disabled while it runs. On first start the status line says to press Download.
* **Tap files zip** - see [Getting the taps to the PC](#getting-the-taps-to-the-pc).
* **Import (zip)** - see [Importing tap files](#importing-tap-files).
* **Calibration** (next to the language) - lists the stored tap calibrations (output, tap delay, SE, date; the
  current output marked `▶`) and **Calibrate** starts a new one, see [Tap calibration](#tap-calibration).
* **Language** - Hungarian / English / German. It changes only the song titles in the list and the lyrics on the tap
  screen; the recordings and the tap files are always the Hungarian ones (see README, "Which recording"). The choice
  is remembered. After switching to a language that has not been downloaded yet, press Download once more.
* **Status line** - messages (download progress, current speed, ...).
* **Song list** - `✓` in front of a song means it has a tap file; a grey entry marked "(not downloaded)" cannot be
  opened yet. Tap a song to open it: it is decoded and its spectrogram computed (a few seconds, "Loading: ..."), then
  the line below says "Ready: N. title".
* **Play / Stop**, **Save**, and the position (`mm:ss.mmm`).
* **Speed** slider (0.10 - 1.00). It acts immediately, also during playback, and is only on the main screen: set it
  before opening the tap screen.
* The number of taps and the last three taps.
* **TAP (full screen)** - opens the tap screen (enabled once a song is loaded). When the audio output has no
  calibration yet (or, before anything has played, no calibration is stored at all) the calibration comes first.

When a song that already has taps is opened, a dialog asks:

* **Continue** - puts the position two seconds before the last tap (playback is not started yet);
* **Start over** - deletes all taps of the song (after a confirmation) and goes back to the start;
* **Edit** - keeps everything as it is (position at the start).

The volume keys also tap while a song plays, on either screen (holding a key down counts once).

## Tap screen

The whole screen is the tap surface; the system bars are hidden and the screen stays on.

* The **spectrogram** (130-5000 Hz, log frequency) scrolls from right to left, 6 seconds of the song are visible.
  The **green line** at one third of the width is "now": what is on the line is what you hear.
* Earlier taps are thin **white lines**. While stopped, the tap within half a second of the green line is the
  **selected** one, drawn **yellow**; the edit buttons act on it.
* An overlay above the lyrics shows the number of taps, the position, the selected tap (`▶ #n`) and the last three
  taps.
* **While playing**, every finger-down anywhere on the surface is a tap (a second finger counts too, so two fingers
  can alternate on fast notes). A tap within 20 ms of an existing one is ignored as a double tap. A tap between two
  earlier taps is inserted in time order, so a missed note can be added on a second pass.
* **While stopped**, dragging the surface sideways scrolls the song (to put a tap on the green line).
* The bottom panel shows the **lyrics** - the previous (grey), current (white, bold) and next (grey) printed line,
  switched by the paragraph markers of the media API - and a **progress / seek bar**. Dragging the seek bar stops
  playback and starts it again from the new position when released (if it was playing). Without lyrics the panel
  says "(no lyrics for this song: press Download)" or "(the media API has no paragraph sync data for this song)".

Buttons (top left, three rows):

| Button | Action |
|---|---|
| **◀ Back** (or the system Back) | back to the main screen |
| **Play / Stop** | start playback from the current position / stop (the taps are saved) |
| **Save** | write the tap file now |
| **Click: on / off** | a short click (25 ms, 1.8 kHz) at every earlier tap during playback; on by default |
| **Continue** | start playing two seconds before the last tap |
| **Start over** | delete all taps (after a confirmation) and play from the start |
| **⏮ / ⏭** | move the green line to the previous / next tap (stopped only) |
| **Delete** | delete the taps of the scope (a confirmation is asked except for a single tap) |
| **Scope: this / this+next / all** | what Delete and the shift buttons act on: the selected tap; it and every later tap; every tap. Tap to cycle |
| **−50 −10 +10 +50** | move the taps of the scope by that many milliseconds; a tap never passes its neighbour or the start/end of the song, and the moved tap stays under the green line |

Editing works only while playback is stopped; otherwise a hint is shown. With scope "this" or "this+next" a tap must
be on (near) the green line. After deleting with "this+next" or "all" the position is put on the last remaining tap,
ready to continue tapping from there.

Playback that reaches the end of the song stops and the position goes back to the start; Play at the very end also
starts from the beginning.

## Tap calibration

Everybody taps a little late (or early), and the amount depends on the person and on the audio output. The app
measures it once per **audio output** (the output the player is routed to, e.g. `BUILTIN_SPEAKER: SM-S908B` or
`BLUETOOTH_A2DP: Galaxy Buds2`), the same way as the PC tap window (`CalibrationFlow.java`, computation `Calibration.java`, store `CalibrationStore.java`).

* **When**: before the tap screen opens on an output without a calibration, and whenever playback starts on such an
  output (the output is known only once something plays: the song stops and the calibration opens). An output that
  changes *during* playback stops it and removes the taps of the last second (they may have been made on the new
  output); a calibrated new output just plays on at the next Play.
* **The pieces**: the four pieces of `calibration/` (Morse SOS, Fuer Elise, Ode to Joy, Minuet; packaged into the
  APK by `app/build.gradle`), decoded like the songs. The calibration screen is the tap surface with the piece's
  spectrogram; there is no listening run. **▶ Tap** (or a touch / a volume key while stopped) plays the piece from its
  start and every tap counts at once; speed is always 1.00, no clicks. **Stop** and **Again** drop the run; the
  number buttons (`[n]` = on the screen, `✓` = done) start any piece over at any time. A piece played to its end
  keeps its taps as its result and the next piece without a result comes up.
* **The result** (when every piece has one): the tap delay in ms (positive = after the note), its standard error and
  per piece the taps, matched notes, median, MAD, SE and whether it is valid. **Save** (only when the result is
  good) stores it for the output and goes on (to the tap screen when that was asked for); **Repeat failing pieces**
  / **Repeat all pieces** takes them up again; **Back to the pieces** keeps all results; **Cancel** (or Back) asks
  before dropping the taps.
* An output change during the calibration starts it again for the new output.
* The song open before the calibration (its taps, position) comes back afterwards; calibration taps are never
  written to tap files. The calibrations are kept in the app's preferences (lost on uninstall).

**Every tap of a song is corrected** with the calibration of the output it is made on
(`MainActivity.tapOffsetMs`, `Calibration.tapOffsetMs`): the press time is moved by the calibrated delay in wall-clock
time before the audible position is read, so the tap files hold absolute note onsets (at any speed). The delay is the
calibration's beat line at the song's beat tightness score (`calibration/song_beat_scores.json`, packaged as an asset)
when the line follows the four pieces within 10 ms, otherwise the output's single offset. APKs before this change
saved the taps uncorrected (their Calibration list lacks the line "The taps of songs are saved corrected ..."): do
not tap with them any more.

## Saving

The tap file is written automatically whenever something changed and playback stops (Stop, end of the song, seek
bar drag, leaving the app), when another song is opened, and after every edit; **Save** writes it at once. The line
under the song list confirms "(saved, N taps)". When the last tap of a song is deleted, its tap file is deleted.

File format (identical to the PC tool), one line per tap, in ascending time order:

```
  1  00:12.345  (12.345 s)
  2  00:12.861  (12.861 s)
```

Only the seconds in parentheses are read back. The times are in the Hungarian recording as decoded on the PC (the
MP3 encoder delay is trimmed the way libsndfile does it), so phone and PC taps are interchangeable.

## Getting the taps to the PC

**Tap files zip** writes all tap files into `Download/sjj_tap_files_YYYYMMDD_HHMM.zip` and opens the share dialog
(e-mail, Drive, ...). On the PC, press **Import zip** ("Android Tap app:" next to the Tap File hint under the song
list of `start.cmd`'s window): it takes the `sjjm_H_NNN_marks.txt` files from the root of the zip into `data/mp3/`,
after saying how many existing tap files get overwritten (and how many of those change) and asking for
confirmation. Unpacking them into `data/mp3/` by hand works too. No command-line tool is needed from here on: the PC window (`start.cmd`) recognises the new tap files by itself - the song gets a ✔ in its
"Tap File" column, and a song whose tap file changed since its last build is shown as "stale taps". Select the songs
and press **Generate Arrangement Preview** to listen to how the new taps line up with the recording, or **START** to build the
Rocksmith packages (the tap check report of each song is generated along the way).

## Importing tap files

**Import (zip)** opens a file picker for a zip. Every entry named `sjjm_H_NNN_marks.txt` (in any folder of the zip)
**overwrites** the app's tap file of that song without asking; other entries are ignored. The open song's taps are
reloaded. Use it to move tap files from the PC (the window's **Export zip** puts every tap file of `data/mp3/` into
the root of one zip) or from another phone to this one.

## A typical session

1. First time: **Download** (Wi-Fi recommended - it fetches all recordings).
2. Pick the lyrics language, open a song from the list.
3. Set the **Speed** (e.g. 0.6 for a fast song), press **TAP (full screen)**, then **Play**, and tap every note onset.
4. **Stop** when done (or to pause; it saves). To fix a tap: stop, drag it under the green line (or use ⏮ / ⏭),
   then shift it with −10 / +10, or Delete it. **Continue** goes on from the last tap.
5. When some songs are done: **◀ Back**, **Tap files zip**, send the zip to the PC.
6. On the PC: unpack the tap files into `data/mp3/`, open the window (`start.cmd`), select the songs and press
   **Generate Arrangement Preview** or **START**.
