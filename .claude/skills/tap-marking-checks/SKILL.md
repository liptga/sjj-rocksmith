---
name: tap-marking-checks
description: Details of hand-tapped note onsets and the score/tap checks (tools/tap_marker.py = the GUI's tap window, sjjrs/tapedit.py, sjjrs/lyrics.py, sjjrs/spectro.py, the Android tap-marker app, tools/tap_check.py, sjjrs/tap_fix.py, tools/jwpub_paragraph_notes.py, tools/check_verse_notes.py, tools/verse_check_report.py, docs/technicalDecisions.md). Covers the _marks.txt tap files, the stray-tap repair rule, the mepsParagraphId cross-edition instability, and the alignment routes that were tried and dropped. Load when working on tap marking/capture, tap_check reports, paragraph/marker alignment, or verse-note consistency checks.
---

# Hand-tapped note onsets and the checks of the score

The tap window of the GUI (`tools/tap_marker.py`, opened from the Tap File column of `tools/sjj_gui.py`) and the
Android app (`android/`, package `hu.sjj.tapmarker`) let the user tap note onsets by ear/finger, one tap per distinct
onset; see their own module docstrings for the UI and the output-latency compensation (`sjjrs/playpos.py`). The PC
window mirrors the phone's tap screen and is built from pure, separately tested parts: `sjjrs/tapedit.py` (the tap
list and its editing rules: double-tap, selection, scope, shift / delete / jump, resume position, load / save),
`sjjrs/lyrics.py` (the paragraph markers of the recording incl. the retime rule and the borrowed-language fallback
for Hungarian 162 / 164, `data/mp3/media_<lang>.json` cache, the lyric texts from `sjjrs/webtext.py`: EPUB, page fallback) and `sjjrs/spectro.py` (the phone's
spectrogram, vectorized); `TapPlayer` is the playback engine, `TapWindow` the Tk shell. Unlike the phone it saves
only on **Save** (which also closes the window). The window's description: `docs/wireframe-tapping.md`.

**Tap calibration**: both apps measure the user's tap delay per audio output on the
pieces of `calibration/` (PC `tools/tap_calibration.py`, Android `CalibrationFlow.java`) and save every song tap
already corrected ("absolute" tap files, no marker line): the delay is `sjjrs/calibration.tap_offset_ms` (Java twin
`Calibration.tapOffsetMs`) - the calibration's beat line at the song's beat tightness score
(`calibration/song_beat_scores.json`, from the committed `data/mp3/sjjm_H_NNN_beat.json` via
`tools/beat_tightness.py --song-scores`; a test checks the two agree) when the line follows the pieces within
`FIT_MAX_RESID_MS` = 10 ms, otherwise the output's single offset. It is applied in wall-clock time at the tap (so it
holds at any speed). The tap files committed before were migrated once (same rule; the one-off script `tools/migrate_tap_calibration.py` is in the git history only).

Tap files `data/mp3/sjjm_H_NNN_marks.txt` are committed (the only part of `data/` that is); all 164 songs (1-151 plus the lead sheets 152-164) now have one.

`tools/tap_check.py N` (`--with-marks` for all) writes the report the user looks at after tapping into
`data/V<version>/tap_check/H/NNN/`; `sjjrs/tap_fix.py` repairs stray taps (see its module docstring for the
repair rule). Suspicious corrections not resolved: song 27 (para 19), 32 (7 corrections, probably rubato).

`tools/jwpub_paragraph_notes.py`'s `mepsParagraphId` is a per-document running paragraph count, not a stable
id across language editions; `retimed_own_markers` fixes the case where this broke alignment (songs 9, 19 in
English).

`tools/check_verse_notes.py` + `tools/verse_check_report.py` (HTML with PDF crops) check that stacked verse
texts sit on the same note; the lessons from it (shared refrain rows, elided words, stacked verses via
`stack_consensus`) are documented in `sjj_extract.attach_text`'s docstring (English songs 2, 24, 39, 53, 58,
122).

- `docs/technicalDecisions.md` records every alignment route that was tried and dropped (chroma DTW, karaoke video OCR, jwpub
  marker pinning, beat_this, basic-pitch, Demucs, ...); the deleted code is in git (`pre-tap-pipeline` tag).
