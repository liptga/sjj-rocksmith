# Tap window and tap calibration - wireframe and interactions

**English** | [Magyar](wireframe-tapping.hu.md) | [Deutsch](wireframe-tapping.de.md)

The wireframe is `docs/wireframe-tapping.html` (open it in a browser; hover or click a red marker for its callout, use
the two buttons above the tap window to switch it between "stopped" and "playing"). This file describes what every part
of it does. The code is `TapWindow`, `ButtonDialog` and `choose_start` in `tools/tap_marker.py`, `CalibrationWindow`,
`OutputGuard` and `CalibrationsDialog` in `tools/tap_calibration.py`, the tap list rules in `tools/sjjrs/tapedit.py`
and the offset computation in `tools/sjjrs/calibration.py`; the main window's side is `App.open_tap_window` /
`App.calibrate` / `App.show_calibrations` in `tools/sjj_gui.py`. The background is in the `tap-marking-checks` skill.

## How tapping works

The user listens to a song's recording and taps every note onset by ear (Space or a mouse button). The taps are the
timing of the song's Rocksmith arrangements: the pipeline lays the score's notes on them (`sjjrs.taps`, `sjjrs.plan`).
A tap takes the position that was **audible** at the moment of the key press, not the position the audio callback has
reached: the stream's DAC times are logged per buffer and interpolated (`sjjrs.playpos.heard_position`), and on Windows
the time the key event waited in Tk's queue is subtracted too. On top of that the user's own reaction delay on the
current audio output is subtracted: the stored **calibration** of the output and the song's beat tightness score
(`calibration/song_beat_scores.json`) give it (`calibration.tap_offset_ms`). The saved tap file therefore holds
absolute note onsets. The same tap screen exists in the Android app (`docs/android-tap-marker.md`); both edit a tap
file by the same rules.

**Stray taps** are not fixed in this window. A tap closer than 20 ms to an existing one is ignored as a double tap
(`tapedit.DOUBLE_TAP_S`); everything else is kept as tapped. The repair happens later in the pipeline
(`sjjrs.tap_fix`): inside one sung line the tempo is almost constant, so a tap that lies far from the line through its
neighbours' taps (by score position) is replaced by that line's value; a late tap on a line's last note is only
reported (it may be a ritardando), and a file with exactly one extra tap gets that tap removed. `tools/tap_check.py`
reports how well the result lines up with the recording. A missing tap, or several extra ones, must be fixed here by
hand.

## The tap window (callouts 1-18)

1. **Title** - "Tap song N: <title>"; after the first Play on a calibrated output it adds "(taps corrected by -38 ms,
   <output>)": the correction subtracted from every tap and the output (`outputdev` key `<host API>: <device>`) it
   belongs to. The window is a modal `tk.Toplevel`, 1200 x 800 the first time, at least 800 x 500.
2. **First button row** - **&#x25C0; Back** (close without saving, callout 18), **Play / Stop**, **Save** (callout 14),
   **Click: on / off** (a short 1.8 kHz click at every earlier tap while playing, on by default: it lets the user hear
   whether the taps sit on the notes), and the **Speed** scale 0.1 - 1.0 in steps of 0.05. A lower speed changes the
   pitch too (plain resampling); taps are still exact, since the position is computed on the wall clock. Play near the
   end starts from the beginning; at the end of the song playback stops and the position goes back to the start.
3. **Second row** - **Continue** (plays from 2 s before the last tap), **Start over** (asks, callout 16, then deletes
   every tap and plays from the start), **&#x23EE; / &#x23ED;** (move to the previous / next tap), **Delete** (the taps
   of the scope, callout 7).
4. **The picture** - the recording's spectrogram (in the wireframe a generic drawing), cut into tiles that are drawn
   once and only moved while scrolling. While stopped, dragging it or the mouse wheel (0.25 s a step) moves the
   position; a mouse button press while playing is a tap.
5. **The green "now" line** - one third from the left; six seconds of the song are visible across the window. What is
   under the line is being heard.
6. **Tap lines** - every tap is a grey line. While stopped, the tap nearest to the now line within 0.5 s is
   **selected** (thick, yellow): the scope "this" acts on it.
7. **Scope and shifting** - "Scope: this" cycles through `this` (the selected tap), `this+next` (it and every later
   tap) and `all`. &minus;50 / &minus;10 / +10 / +50 move the taps of the scope by that many milliseconds; a shifted
   tap never passes its neighbours. Delete with `this` deletes at once; with the other scopes it asks first ("5 taps
   will be deleted. Are you sure?"). Without a selected tap a scope edit shows "Drag the view so that a tap lies on the
   green line." in the hint line.
8. **Hint line** - yellow text under the buttons for 2 s, e.g. "Editing works only while playback is stopped." when an
   edit button is pressed while playing (the "playing" state of the wireframe).
9. **Info box** - the tap count, the position (mm:ss.mmm), "&#x25B6; #87" for the selected tap (stopped only), and the
   last three taps in the tap file's line format.
10. **Lyric lines** - the previous, the current (bold, white) and the next line of the song at the position, from the
    jw.org line markers and the song texts of the GUI language (here dummy syllables). Without marker data: "(no
    paragraph sync data for this song)"; without a text: "(no lyrics text for this song)".
11. **Seek bar** - shows the position; dragging it pauses playback and plays on at the new position when released.
12. **Window size** - position, size and maximized state are remembered (`tap` in the GUI settings). While the window
    is open the program runs at high priority with a 1 ms timer, so the scrolling stays smooth.
13. **Keyboard** - Space is bound on every widget of the window and never presses a focused button: while playing it
    is a tap, while stopped nothing. Escape = &#x25C0; Back.
14. **Save** - stops playback, writes `data/mp3/sjjm_H_NNN_marks.txt` (always the Hungarian recording's tap file, which
    every edition uses) and closes; the main window refreshes its song list and logs "Song N: tap file saved (K
    taps).". Nothing is saved automatically (unlike the phone).
15. **Opening a song with taps** (`choose_start`) - "Song N: K taps / Last tap: ..." with **Continue** (opens 2 s
    before the last tap), **Edit** (opens at the start), **Start over** (asks "All K taps will be deleted (the file
    changes only when you press Save). Are you sure?", Delete / Cancel; the taps are cleared only in the window) and
    **Cancel** (not opened). A song without taps opens at the start without asking.
16. **Start over / Delete questions** - `ButtonDialog`: a small modal question with its own button labels (the first
    one has the focus; closing it or Escape = no choice).
17. **Close button** - the same as &#x25C0; Back.
18. **Discard question** - &#x25C0; Back, Escape or the close button with changed taps asks "Discard the changes of song
    N?" (Discard / Cancel); without changes the window closes at once and the main window logs "Song N: closed without
    saving.".

## Calibrate first (callouts 19-20)

How late a tap lands depends on the user and on the audio output (its latency), so every output is calibrated once
and the result is stored per output (`data/tap_calibration.json`, key `<host API>: <device name>`).

19. **From the main window** - a click on a Tap File mark reads the current output first; when it has no calibration
    the console says so, the calibration window opens, and after a saved calibration the song opens as usual (a
    cancelled one opens nothing).
20. **From the tap window's Play** - every Play re-reads the output (an output can change while the window is open,
    e.g. headphones plugged in). On an output without a calibration nothing plays and the "Audio output changed"
    question offers **Calibrate** (opens the calibration window over the tap window; after it the tap window gets its
    modal grab back and Play works) or **Cancel**.

## The calibration window (callouts 21-28)

The same tap screen, with the editing buttons replaced by the calibration flow. The material is `calibration/`
(`tools/make_calibration.py`): a click track and three short orchestral pieces with exactly known note onsets (their
`_marks.txt`), each with its beat tightness score. The taps are recorded raw (only Tk's queue delay is removed).

21. **Buttons** - **&#x25C0; Cancel** (callout 27), **&#x25B6; Tap / Stop** (Stop drops the run), **Again** (restarts
    the current piece), and the piece buttons **1..4**: `[n]` is the piece on the screen, a &#x2713; marks a piece with a
    result. Any piece can be taken again as often as wished.
22. **Tapping a piece** - Space or &#x25B6; Tap starts the piece from its beginning and every tap counts at once (no
    listening run); speed is 1.00, the click is off, the picture cannot be dragged and the seek bar only shows the
    progress. A piece that reaches its end keeps its taps as its result, and the next piece without a result comes up.
23. **Lyric lines** - "Piece n of 4 (beat tightness b)", "(done - tap it again to replace it)" once it has a result,
    the piece's title, and what to tap ("Tap every note of the melody (clarinet) - Space or a mouse button, from the
    start to the end.").
24. **Result** - when every piece has a result the screen shows the output, "Your tap delay: +38 ms" (positive: the
    user taps after the note), the standard error and the number of matched taps, and per piece its beat score, taps,
    matched / reference notes, coverage, median offset, MAD, SE and whether it is valid.
25. **Good or not** - good = every piece valid (at least 80 % of its notes matched and a MAD of at most 40 ms) and a
    standard error of at most 5 ms: "The calibration is good. Save stores it for this output.". Otherwise the reason is
    shown in yellow (the wireframe shows such a line below as an example) and Save is disabled. When the pieces' offsets
    follow their beat tightness, the line "The delay depends on the beat tightness: ..." shows the fit used for songs.
26. **Result buttons** - **Repeat failing pieces** (or "Repeat all pieces" when none failed but the error is too big;
    only shown when not good) drops those results and goes through them again; **Back to the pieces** returns with
    every result kept; **Save** stores the calibration for the output and closes (the main window logs "Tap
    calibration saved for ..."); **Cancel** (callout 27).
27. **Cancel question** - once something was tapped, &#x25C0; Cancel / Cancel / the close button ask "Cancel the
    calibration? Its taps are lost." (Cancel calibration / Go on).
28. **Output changed during the calibration** - the calibration belongs to one output: the results are dropped and it
    starts again at piece 1 for the new output. If the material cannot be loaded, an error box says so and nothing
    opens.

## The Calibration button (callout 29)

29. **Tap calibrations** (`CalibrationsDialog`, the "Calibration" button of the main window next to the Tap File hint) -
    explains why calibrations exist, names the current output, and lists every stored calibration of this computer
    (Output, Tap delay, SE, Date; the current output's row in bold). **Calibrate the current output** closes the list
    and opens the calibration window; **Close** / Escape close it.

## No copyrighted content

The song title is a dummy ("Song title 012"), the lyric lines are dummy syllables, the pictures are generic drawings
(no spectrogram of a real recording), and the output names are examples. The calibration pieces' titles are the
program's own material (`calibration/`, public-domain melodies synthesized for it). `tests/test_wireframes.py` checks
this for every wireframe.

---

If the wireframe changes, all three languages must be updated: `wireframe-tapping.html`, `.hu.html`, `.de.html` and their `.md`, `.hu.md`, `.de.md` files.
