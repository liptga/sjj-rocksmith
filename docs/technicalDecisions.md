# Technical decisions and the history of the proofs of concept

This file records what was tried while aligning the *Sing Out Joyfully* score with the jw.org recordings, why each
route was taken or dropped, and what was learned. The code of the abandoned routes is deleted from the working tree;
it stays available in git:

```
git show pre-tap-pipeline:tools/jwpub_v16_poc.py        # print one old file
git checkout pre-tap-pipeline -- tools/jwpub_v16_poc.py  # restore it into the tree
git ls-tree -r --name-only pre-tap-pipeline tools/       # list what existed
```

`pre-tap-pipeline` is a tag of the developer's private repository (not in the public one) on the last commit that still holds all the old code.

## 1. Overview

| # | Decision / route | Outcome | Status |
|---|---|---|---|
| 1 | Read the score from the PDF's music-font glyphs and vector lines, no image recognition | 151/151 songs, 0 measure-length errors, both editions | kept |
| 2 | Verse-level chroma DTW sync (`sjjrs/sync.py`, "v6") | 91 ok / 58 check / 2 bad of 151; audible only by ear to judge | replaced |
| 3 | Song 136 trial (`experiments/sync136`) | Perfect in Rocksmith; basis of v6 | replaced |
| 4 | Karaoke video as an independent timing source (OCR + frame transitions) | Transitions not a clean reference; pinning the beat grid to them made things worse | dropped |
| 5 | jwpub paragraph markers as sync anchors (`jwpub_resync`, `jwpub_tempo_resync`) | Markers are 200-700 ms early and drift per line; fine pinning regressed songs | dropped (text matching kept) |
| 6 | Per-line estimation PoCs v7-v21 (peak picking, per-paragraph DTW, beat_this, basic-pitch, Demucs, chroma variants) | Best estimators still left hard songs at "check" | dropped |
| 7 | Hand-tapped note onsets (v18) with repair (v22) | Ground truth; song 24 sounds right by ear | **the main pipeline** |
| 8 | Onset + chroma agreement | Kept only as a check that a tap file is plausible | kept (small) |

## 2. Score extraction (kept)

* The PDF is a Sibelius export: noteheads, rests, accidentals, flags, clefs and chord symbols are characters of the
  Opus fonts with exact coordinates (PyMuPDF `rawdict`); stems, beams, barlines, ties are vector lines
  (`page.get_drawings()`). Reading glyphs is exact where image recognition would have been fuzzy. Details are in
  `CLAUDE.md` section 1 and the docstrings of `tools/sjj_extract.py`.
* Rhythm is solved per measure by a beam search over columns (`column_solve`) with hypotheses for one or two voices;
  measures split by a line break must pair up to a full measure.
* Quality checks that stay: `tools/validate.py` (measure lengths, chord symbol count, syllable count, chord-bass
  agreement), `tools/compare_editions.py` (the English and Hungarian editions share the music, so differences are
  extraction errors; it found a key-signature bug), `tools/check_verse_notes.py` + `tools/verse_check_report.py`
  (stacked verse texts sit on the same note; a syllable on another note than in a sibling verse is a placement error),
  and the jwpub text comparison (below).
* Caveat: both editions share the layout, so an error made in both is invisible to the cross-check.

## 3. Verse-level chroma DTW (`sjjrs/sync.py`, "v6")

How it worked (this was the main pipeline until the tap pipeline replaced it):

1. Score chroma: 12 pitch classes per frame, 16 frames per quarter, a decaying note envelope. Audio chroma: CQT chroma
   at 22050 Hz, hop 512.
2. Subsequence DTW (librosa) of each verse against a window of the recording. Lessons: librosa swaps the sequences when
   the query is longer, so the score must be the shorter one (frames per quarter chosen from the tempo); step weights
   (1,1,2) so no tempo is favoured; the DTW tolerates a tempo ratio of only 0.5-2, so very slow songs need a tempo
   estimate from the jw.org line markers.
3. Verse windows from the markers (a verse's first cue is about 1 s before its start).
4. Intro = the score section (starting on a bar line or at 0, ending one pickup before a bar line) whose chroma best
   fits the audio before verse 1, with a tempo-consistency penalty. Intros are ambiguous when several lines sound
   alike (42 songs).
5. Gaps between verses are normally a held final chord; an interlude is looked for only when the gap is longer than
   about 3 bars (found in 17, 57, 81).
6. The beat grid was refined as in the 136 trial (section 4): Viterbi snap to onsets plus phase correction.
7. Quality measures (`NNN_report.json`): DTW cost, share of beats and note onsets that hit recording onsets versus
   chance, tempo spread, marker check, intro ambiguity; status ok / check / bad.

Result on all 151 songs: 91 ok, 58 check, 2 bad (62 and 73: verse starts 2-4 s away from the line cues). The
recordings are in the printed key (checked by transposing the chroma).

Why it was replaced: the status only measures agreement with *estimated* features, so "ok" does not prove the notes
sit on the real onsets; songs 62 and 73 never got right; every refinement (sections 6-7) moved a few songs between
ok and check without a ground truth to say which was right.

## 4. The song 136 trial (`experiments/sync136/`)

The first end-to-end proof, tried in DLC Builder and Rocksmith: perfect. Steps: chroma and onsets of the recording;
subsequence DTW per verse (found 12.6-88.1 s and 89.8-165.6 s); intro identification by DTW cost of candidate score
sections (quarters 0-16 won, confirmed by the bass); complete playing order DTW; raw beat times; smoothing by local
linear fit; **phase correction** (fold the onset energy by the phase within the beat; the peak was -0.11 beat, the beats
were about 80 ms late; after two rounds -7 ms, secondary peak at 0.5 = eighths). `librosa.beat_track` locked onto the
off-beat and is not a reliable reference. Output: Rocksmith 2014 XML (ebeats, phrases, sections, one level, anchors 4
frets wide), OGG with pre-roll, beat map CSV, a check mp3. DLC Builder takes the OGG, not the original MP3. The
Rocksmith XML conventions found here are all kept in `sjjrs/rsxml.py`.

## 5. The video route (dropped)

Idea: the official karaoke videos show the lyrics and change them at times a human editor chose, an independent source
of timing, readable without audio analysis.

Tools: `download_video.py` (720p, jw.org media API), `sjjrs/video_sync.py` (the video's audio track is the same
recording as the mp3 with a title card in front, so audio-to-audio DTW gives the offset with cost near 0; frame-to-frame
pixel differences give the moments the on-screen text changes), `sjjrs/ocr.py` (Tesseract; the Hungarian model had to
be downloaded to `data/tessdata`), `sjjrs/video_align.py` (match the OCR text to the score's word sequence by fuzzy
alignment, word level because the video groups lines differently from song to song), `video_check.py`,
`video_fix.py`, `video_resync.py`, `video_textline.py`, `video_align_check.py`.

Findings: a transition is not a clean "marker + 1 s" (a manual check of song 62 showed that); OCR confused capital I
and lowercase l; pinning the onset-locked beat grid to video anchors swung the phase on the gold-standard song 136
(onset hit 61 % -> 22 %); the dense anchors were still only line-level and noisy. The route needed Tesseract, OpenCV and
hundreds of MB of video for a result that did not beat the other routes. Dropped; `pytesseract` is removed from the
requirements.

What survived from it: `normalize_words`, `join_syllables`, `verse_words`, `match_segments_to_words`,
`match_paragraph_with_borrow` (word-level text matching, now `sjjrs/textmatch.py`).

## 6. The jwpub route

A `.jwpub` file is a zip of a zip; the inner zip holds a SQLite database whose `Document.Content` is the song's HTML
(one `<p data-pid>` per printed line), AES-128-CBC encrypted with a key derived from the publication's language,
symbol and year (algorithm from the open-source jwpub-reader, reimplemented in `sjjrs/jwpub_align.py`). The jw.org
media API returns per recording `{startTime, duration, mepsParagraphId}` markers, one per *sung* printed line; the
`mepsParagraphId` is the `data-pid`. So every sung line has a correct, correctly spelled text and an authored cue.

### 6.1 Text matching to the score (kept, the basis of the tap pipeline)

Each paragraph's text is matched to the words of the score (`textmatch`), which yields the notes of each sung line
(`tools/jwpub_paragraph_notes.py`, `NNN_paragraph_notes.json`). The integration test compares the jwpub text with the
text extracted from the PDF; a mismatch means a wrong extraction or a matching bug. Bugs found this way and fixed
(details in git history before the tag): printed verse numbers inside paragraphs, labels such
as "(Refrén)" without markers, refrains printed once and borrowed by other verses (`match_paragraph_with_borrow`),
digraph doubling across a hyphen ("mesz-sze" must become "messze", not "meszsze"), OCR-style I/l confusion in the PDF
text, paragraphs without lines (songs 19, 65, 148, 149), and three English-specific bugs found when the English edition
was added.

**Dead end to avoid:** normalising the comparison by deleting every `-`. It gave about 250 false positives, because
Hungarian engraving often prints a hyphen *inside* a word on one note ("hagy-lak"), and blind deletion also breaks the
digraph case. Always use `normalize_words` / `join_syllables`.

### 6.2 Markers as timing anchors (dropped)

* `jwpub_resync.py` pinned the beat grid to the marker times ("fine pinning"). It regressed several songs including
  136, because the cue lags (or precedes) the real onset by an amount that varies per line.
* `jwpub_tempo_resync.py` used `verse_tempo_fence`: a robust (Theil-Sen) straight-line trend of tempo over all the
  anchors of a verse, tolerant of a line whose match slipped a couple of quarters, as a plausibility fence rather than
  a pin. Better than pinning, still dependent on the same noisy markers.
* `jwpub_check_tracks.py` mixed a click into the recording at every marker so a listener can check by ear that the
  marker is at the start of the right line (a proxy for correct paragraph identification).
* Measured with hand taps (v18): the markers are consistently 200-700 ms *early* relative to the sung onset, drifting
  within that range, never beyond 700 ms. So song 73's "bad" verdict was a verse-level alignment problem, not a
  marker problem.

## 7. The per-line PoC lineage v7-v21 (dropped)

Question: can every printed line (meps paragraph) be located inside the recording more precisely than the verse-level
DTW? Test songs throughout: 10 (easy), 62 and 73 (the two `bad` songs). Each version was a standalone script
`tools/jwpub_v<N>_poc.py` with its own HTML report and gates (gate 1: start before the line's own marker; gate 2: end
overshoots into the next verse or line; gate 3: DTW cost above 0.5; gate 4: start/end windows violated).

| Version | Idea | 10 | 62 | 73 |
|---|---|---|---|---|
| v6 (main) | verse-level chroma DTW | check | bad | bad |
| v7 | onset strength x chroma-to-first-note peak picking in a marker-bounded window | clean | 1 gate-2 | clean |
| v8 | v7 + backward last-note search for a marker-free tempo estimate | ok | bad (gate 2) | ok |
| v9 | per-line subsequence DTW, window bounded by markers | ok | check (gate 1: 9) | check |
| v10 | v9 + start can never precede the line's own marker | ok | ok | check |
| v11 | v10 + start inside v8's window | ok | ok | check |
| v12 | v11 + end floor + fixed-tempo note placement | ok | ok | check (killed an audible tempo wobble) |
| v13 | v12's end floor, path-based note times again | ok | ok | check |
| v14 | `beat_this` neural beat tracker, one beat = one quarter | ok | ok | **bad** |
| v15 | v13 + audio chroma from `basic-pitch` note events | ok | ok | check |
| v16 | v15 + `basic-pitch` once per paragraph with score-derived pitch range and minimum note length | ok | ok | ok |
| v17 | v16 + Demucs separation (drop drums and bass) first | see below | | |
| v18 | hand-tapped ground truth | - | - | ok |
| v19 | v13 + audio register narrowed to the line's own pitch range | check | ok | check |
| v20 | v13 without any register filter | check | check | check (much worse) |
| v21 | v13 with only the top (melody) note of each chord on both sides | check | check (15/27 lines over cost) | check |

Notes per version:

* **v7/v8**: peak picking needed many iterations to stop the backward search from locking onto the *next* line's onset
  (shared pitch class): clip against the next line's validated start, restrict the pitch match to the right octave
  (plain chroma folds octaves, which hurt on 73's reverberant mix), add an absolute confidence gate.
* **v9-v13**: each fixed something concrete (hard start floor, end floor, fixed-tempo placement), but 73 stayed
  `check`; the ceiling was the audio feature (continuous chroma), not the windowing. v12/v13 are metric-identical by
  construction; they differ in where notes land inside a line.
* **v14**: `beat_this` (CPJKU, ISMIR 2024, checkpoint `final0`, no `dbn` post-processing because madmom was not
  installed). A genuinely different mechanism; it lost: song 73 had 11 lines over the cost threshold and 4 with no beat
  in the window. "One beat = one quarter, uniformly" does not hold on this corpus.
* **v15/v16**: `basic-pitch` (Spotify, polyphonic transcription). Its TensorFlow backend had no wheel for the
  project's Python 3.14, so it lived in a separate venv `.venv_basicpitch` (Python 3.11) and was run through
  `tools/jwpub_export_basicpitch.py` (whole song, or `--per-paragraph`). The biggest single win of the lineage: DTW cost
  fell from 0.314/0.326/0.393 (v13) to 0.198/0.166/0.219 (v15) on 10/62/73; v16 was the first version where both 62
  and 73 reached `ok`.
* **v17**: Demucs through `tools/jwpub_demucs_mix.py`: `htdemucs_6s` lowered the cost but introduced a new gate 2 on
  62 and 73 (timing smear); `htdemucs_ft` (about 4x slower) fixed 73 only; `mdx_extra` (frequency-domain) fixed both,
  the best result of the lineage (all three ok, cost 0.174-0.182). By ear, the recordings contain no human singing (the
  `vocals` stem is unreliable) and are symphonic; Demucs separates by learned instrument category, never by musical
  role, so it cannot help where melody and rhythm section share a category.
* **v18**: see section 8.
* **v19-v21** (register experiments, full 151-song corpus, same 18 `bad` in all, because gate 4 depends only on the
  windows): v13 = 70 ok / 63 check / 18 bad; v19 = 60 / 73 / 18 (16 songs regressed, 6 improved); v20 = 42 / 91 / 18;
  v21 = 32 / 101 / 18. The musically "correct" reduction (melody note only) was the worst: a chord's extra pitch
  classes make the cosine match more robust against reverb, intonation and other instruments. Lesson: check
  musically motivated feature engineering against the actual recordings; v13's fixed C4-C6 band already sat close to
  the optimum.

Conclusions: the markers are good to well under a second even on song 73; peak picking < per-line DTW < discrete note
detection in accuracy; source separation and register tricks added little; no estimator could say with certainty that
the notes sit on the real onsets. Only ground truth removed the doubt, which led to hand tapping.

## 8. Hand-tapped onsets (v18) and the repair (v22): the main pipeline

* **Why**: Sonic Visualiser's click-to-mark workflow was too clumsy; a minimal tool taps by ear and the result is
  exact to a few tens of milliseconds. 240 taps of song 73 matched the 240 notes of the score exactly.
* **`tools/tap_marker.py`** (Tk + sounddevice): playback always from the start, optional slow-down while tapping, the
  mark takes the *audible* position (output-latency compensation through the stream's DAC time), auto-saved at the
  end of a song as `data/mp3/sjjm_<lang>_<NNN>_marks.txt` (`"  N  mm:ss.mmm  (s.sss s)"`). One tap per distinct note
  onset, in singing order (two syllables on one position, such as an elided "s a", are tapped once).
  (Note 2026-11-05: `tap_marker.py` is no longer a separate program but the GUI's tap window; the tap file format is unchanged.)
* **Android app** (`android/`, package `hu.sjj.tapmarker`, plain `android.app.Activity`, no AndroidX): decodes the mp3
  with MediaExtractor/MediaCodec into mono 16-bit PCM in RAM (skips the encoder delay + 529 samples), plays through
  `AudioTrack` in LOW_LATENCY stream mode with 256-frame blocks and linear-resampling speed 0.1-1.0, computes the
  audible position from the block history and `AudioTrack.getTimestamp()`, takes the tap time from the touch event
  timestamp (not from when the handler runs), volume keys also tap, downloads the mp3s from the jw.org media API,
  shares a zip of all tap files. Reason: tapping on the couch is more comfortable than at the PC.
* **Assignment** (`jwpub_v18_poc.py`, now `tools/tap_check.py`): the taps are assigned 1:1, in order, to the score's
  distinct onsets, per jwpub paragraph, flattened across verses in singing order. No DTW, no cost matrix.
* **Repair** (`sjjrs/tap_fix.py`, v22): inside one paragraph the tempo is nearly constant, so the tap time is close
  to a line of the score position. A global Theil-Sen line per paragraph hid stray taps near a ritardando (song 3,
  "Is-te-nem."), so each tap is judged against the line through its own neighbours (WINDOW = 3 on each side, itself left
  out), the worst offender is removed first and the rest re-judged. Thresholds: more than 3.5 robust sigmas (MAD_K) and
  more than 80 ms (MIN_DEV); EDGE_FACTOR 2 for the paragraph ends. A late last note is only reported as `ritardando?`.
  A correction that would break the strict order is dropped. A paragraph with too few notes is skipped.
  `repair_count` repairs exactly one extra tap (the paragraph is found by the marker times; the tap whose removal makes
  the line most like the same line in the other verses is dropped). A missing tap cannot be repaired and raises an
  error naming the paragraphs (songs 26, 31, 40 need re-tapping).
* **Latency**: shift maximising the mean onset strength at tap times is noisy (+-35-40 ms between songs); no systematic
  phone-versus-PC bias is detectable; no global correction was applied. If one song is tapped on both devices a
  per-device constant can be estimated. *Superseded (2026-11-08)*: a device line in every tap file plus per-device
  offsets applied at generation time was tried and reverted (97093e2) - the delay depends on the audio output, not only
  on the device, and an estimate from the songs rests on the onset detector, whose lag on soft attacks the
  calibrations contradicted (the user hears the S22 songs early in Rocksmith, as the calibration says). Instead both
  tap apps **measure** the delay on synthesized pieces with exact reference onsets, per output, and save the taps
  already corrected. The delay of a song is the calibration's line over the beat
  tightness score when that line follows the pieces within 10 ms (S22), otherwise one offset per output (Dell); the
  apps apply it themselves, because the tap files carry no marker of which taps are corrected, so the pipeline could
  not add a beat-dependent remainder later (so none is needed). Song 24 (phone) sounds right by ear. Unresolved: suspicious corrections in
  songs 27 (para 19), 32 (adjacent pairs in paras 10 and 28, probably rubato) and 34 (first-note corrections of -411
  and -292 ms).
* **Onset + chroma kept only as a check** (`tapcheck.py` in the new pipeline): the share of tapped notes that fall on
  an onset of the recording, and the chroma agreement, tell whether a tap file has gone wrong; they no longer
  produce times.

## 9. Decisions of the new pipeline

* Note times come from the tap files; songs without a tap file are skipped and listed.
* The intro is always a muted segment (the lyrics say "no intro"), because nothing identifies the intro's music without
  estimating it; the charted-intro option (`--chart-ambiguous-intro`) is gone.
* Gaps between verses are a held last chord via beat interpolation; long interludes (songs 17, 57, 81) are only
  reported.
* Dropped dependencies: `pytesseract` and the Tesseract binary, Demucs, `beat_this`, `basic-pitch` (and the
  `.venv_basicpitch` Python 3.11 venv with TensorFlow), OpenCV/video decoding. `librosa` stays (audio loading and the
  onset check), `matplotlib` is added for the tap report.
* Local data that can go: videos, `data/rs_v*`, old MusicXML experiments, logs. Recordings, jwpub files, PDFs,
  `musicxml_H/E`, `data/rs` and `data/dlc` stay.

## 11. 2026-11-24, lines from the web pages instead of the decrypted jwpub

**Decision:** the printed lines of every song come from the song's public jw.org page
(`https://www.jw.org/finder?wtlocale=<lang>&docid=<docid>`, `tools/sjjrs/webtext.py`, the `text` pipeline step, cached as
`data/mp3/sjjm_<lang>_NNN_text.json`; Android: `WebText.java`). All jwpub decryption (key/IV derivation, AES, the
third-party algorithm it was ported from) was removed. The jwpub stays only for the SVG graphics of songs 152-164, the
song titles and the book name, which are unencrypted.

**Why:** the pages carry the same paragraph ids (`data-pid` = `mepsParagraphId`) and the same text as the decrypted
jwpub, so nothing downstream changed; fetching public pages
needs no circumvention of the publication's protection.

**Alternatives:** keep decrypting (rejected: the grey area above); read the PDFs' text (the lead sheets' text is
outlines, no paragraph ids); OCR (error-prone). Cost: one request per song and language, about 1 s apart, once.

## 12. 2026-11-24, EPUB instead of the song pages

**Decision:** the printed lines of every song come from the songbook's EPUB (`sjj_<lang>.epub`; the URL from the media
API with `pub=sjj&fileformat=EPUB`, config `text.epub_api`), downloaded once per language to `data/epub/` and split into
the same per-song cache `data/mp3/sjjm_<lang>_NNN_text.json` (`tools/sjjrs/webtext.py`; Android: `WebText.java`, same
rules). A song whose docid has no member in the EPUB (Hungarian 159-164) is read from its public page, as in decision 11.
This supersedes decision 11 for everything but those few songs; the jwpub still serves the graphics, titles and book name.

**Why:** the EPUB's `OEBPS/<docid>.xhtml` has the same `data-pid` paragraphs and text as the page (compared for songs 1
and 24), is unencrypted and is offered by jw.org for download: one file of about 1 MB per language replaces 164 page
requests.

**Alternatives:** the RTF files (no paragraph ids); decrypting the jwpub again (rejected, grey area); keeping the pages
(would work, but 164 requests per language, about 1 s apart).

**Exception (2026-11-25): Hungarian song 35 is read from its page.** A full generation of all three languages with the
old jwpub code and the EPUB code gave identical DLC Builder inputs (`rs/<lang>/NNN/*.xml`: H 2621, E 2625, X 2625 files,
`lastConversionDateTime` ignored) except the four `035_vocals*.xml` files of H. The EPUB's paragraphs 14/15 of song 35
(verse 2) break the printed lines after "hirdetni Isten" / before "szent égi királyságát", while the page, the old jwpub and
the score break before "Isten" (checked against the printed song). Only the line end (`+` of `ni+` / `ten+`) and the
`paragraph_notes` of the two lines differ, the notes and their timing do not. So `text.page_songs` (sjj_config.json,
`{"H": [35]}`; Android: `WebText.pageOnly`) lists the songs that are read from their page although the EPUB has them; a
cache file written from the EPUB for such a song is fetched again. **Remove the entry when jw.org corrects the EPUB**
(compare with `python tests/compare_gen.py`).
The per-song `paragraph_notes` cache is now also rewritten when the song's text file is newer (it was only compared with
the MusicXML, so a re-fetched text kept feeding the old line breaks). After the change all three languages generate
identical DLC Builder inputs to the jwpub version (H, E, X: 2461 arrangement + 164 vocals files each).

## 13. 2026-11-26, configurable colour packages, new variants and the package editor

**Decisions:**
* **Variant registry.** Every arrangement variant is a key of `tools/sjjrs/variants.py` with its instrument, builder,
  description, intro line per edition, default tone and availability rule (e.g. `bass_hymn` only on lead sheets,
  `bass_stem` only with a separated bass track). A new variant never changes the code path of an existing one.
* **Package configuration file.** The colour-package layout is data, not code: the user's `data/packages.json`
  (machine-specific, gitignored; path `rocksmith.packages_file`), or, when it is missing, the built-in
  `tools/sjjrs/packages_default.json` (git-tracked, in the release zip). The default holds the four old packages
  exactly (blue, green, yellow, red, incl. green's drive lead tone) plus purple, orange and brown for the new variants.
* **Package fields.** A stable `id` (the arrangement IDs are derived from it; the four old ones keep `blue`, `green`,
  `yellow`, `red`), folder and DLC-key suffix, colour, title suffix and intro heading per edition (H, E, X), three
  ordered lists `lead`, `rhythm`, `bass` of variant keys, optional tone overrides per variant. Any number of packages,
  at least one. Every package always contains the vocals.
* **Slots.** Per package and instrument the first two available variants of its list go into the song (main, then
  bonus); a missing one is skipped. An instrument list that yields nothing takes what the first package resolved for
  that instrument (the old "blue's basses" rule, generalised); a package still lacking an instrument is not made.
* **Colours.** A fixed palette of nine (blue, green, yellow, red, orange, purple, brown, black, white), each with its
  cover colour and its Unicode square for the song table. Two packages may share a colour.
* **Tones.** A tone catalogue in the same file; every variant has a default tone, a package may override it. Catalogue
  tones marked `in_project: false` (`lead_drive`, `rhythm_crunch`, `bass_default`) are DLC Builder's own defaults, added
  at build time.
* **Changing the layout.** Saving a changed layout in the editor deletes, after a warning, every generated `rs/` and
  `dlc/` folder of the current version (all languages); the next START regenerates them. The effective configuration is
  also part of `sjj_rs.code_hash`, so a hand-edited file forces a rebuild too.
* **The editor** is a modal window over the main screen (`tools/sjjgui/packageeditor.py`, model
  `tools/sjjgui/packageedit.py`), opened by the "⚙ Packages" button above START.
* **Legato source** (lead_expr, bass_melody_expr): the union of melody-note slurs and lyric melismas; left-hand
  slurs and slurs of inner voices are not used (user decision during the plan).

**Why:** Rocksmith shows only a main and a bonus arrangement per instrument clearly, so the many new variants need more
packages; which ones a player wants differs, so the layout must be editable without code changes. A regression
check (`tests/regress_rs.py`, five songs against a baseline from before the plan) kept the old packages byte for byte.

**Alternatives:** per-package XML copies with their own bonus flags (unnecessary: the manifest's `represent`/`bonusArr`
come from the project's `Priority`); more than two arrangements per instrument in one package (the game's selector
makes the third hard to find).

The colours, the tones and the delete on save of this decision were replaced by decision 14.

## 14. 2026-11-27, named packages with free colours, a tone per arrangement, a new tone catalogue, partial regeneration

The window: docs/package-editor-wireframe.html / .md (revision 2, implemented).

**Decisions:**
* **Named packages with free colours.** A package has a `name` (free text, unique ignoring case and surrounding spaces)
  and an `rgb` colour of its own; the fixed palette of nine is gone. Two packages may not have nearly the same colour
  (each of R, G and B within 24), so the covers stay easy to tell apart. The cover's text colours follow from the
  colour (the default packages store them, so their covers did not change). The song table, which cannot colour a cell,
  shows the nearest Unicode coloured square. The `id`, folder and DLC-key suffix are fixed when a package is first
  saved and do not follow later renames, so the arrangement IDs stay stable.
* **A slot entry is a variant and a tone.** Every arrangement has its tone written out (`{"variant": ..., "tone": ...}`),
  and the same variant may stand twice in a slot with two tones (there are only two lead variants, so many packages
  play the same lead notes with two sounds). The per-package tone overrides are gone; a variant's default tone is only
  what a new entry gets. A second entry of the same variant in one package gets the arrangement IDs of `<variant>#2`.
* **A new tone catalogue**, built into the program (`tools/sjjrs/packages_default.json`; the user file holds only the
  packages): 20 tones, 15 for guitar (lead and rhythm) and 5 for bass, each described by its sound, what it suits and a
  general style and decade. Every tone is part of the project (none relies on DLC Builder's built-in defaults).
  **Why:** some of the old hand-made tones were much quieter than the others. A tone's `Volume` is a gain whose
  loudness depends on the whole chain (a clean amp at a low gain is far quieter than a driven one at the same Volume),
  so the volumes cannot be compared by their numbers; the catalogue's tones are level with each other and with the song
  as DLC Builder normalises it.
* **The default package set** fills both slots of all three instruments of every package in all 164 songs: the bass
  slots carry reserves for the songs that lack a variant (`tests/test_default_packages.py` checks it against the
  variants every song has).
* **Old user files** are not converted (changed 2026-12-05, user: only the built-in default was ever in use): `load()`
  refuses a user file whose `version` is not the current schema, with a message to delete it.
* **Partial regeneration.** Saving in the editor compares a fingerprint per package (its colour, texts, slot entries,
  the settings of their tones, and the first package's slots it falls back on; not the name or the order) and deletes,
  after listing the changed packages and why, only their projects, covers, vocals and psarc files in every language;
  the variant XMLs and check audio that the packages share are kept. The package configuration is no longer part of
  `sjj_rs.code_hash()`: a song whose stored inputs differ only in the package hash is refreshed (no new audio
  conversion, the recording is only decoded when a check audio is missing, only new or changed covers are drawn, every
  file rewritten only when its content changed), `tap_check.py` leaves the unchanged songs out, and `build_dlc.py` decides per project whether its
  package is up to date. A hand-edited file is handled the same way.
* **The editor** got the name field, the colour rectangle with the system colour chooser, the tone on every row, info
  popups for tones, per-slot coverage from the songs' reports, the "not finished" question for a new package without a
  name or colour, and a save question that lists the changed packages.

**Why:** a whole-version delete after every small edit forced hours of regeneration and rebuilding; nine colours and one
tone per variant limited the layouts a player could make.

**Alternatives:** keeping the palette and adding colours to it (still a fixed list; a free colour costs only the
distance check); keeping per-package tone overrides beside bare variant keys (cannot express the same variant twice
with two tones).

## 15. 2026-11-28, at most five playable arrangements per package

The window: docs/package-editor-wireframe.html / .md (callout 11).

**How it was found:** on song 11 the Blue package crashed Rocksmith 2014 Remastered when leaving the song after playing
its bass (access violation `c0000005` in `Rocksmith2014.exe`, always at the same offset), and the White package showed no
bonus bass in the song's arrangement list. Since decision 14 every package gives up to two arrangements per instrument,
i.e. six playable arrangements. The game allows at most five per package (the vocals do not count); the CDLC community
knows it as the "Max5 bug" (CustomsForge Song Manager has a "Max Five Arrangements" repair).

**Decisions:**
* **The cap** `PK.MAX_ARRANGEMENTS = 5` is applied in `packages.resolve()`, the one place every consumer (projects,
  vocals intro, song-table popup, editor coverage) takes the arrangements from. When a song would get six, one bonus is
  dropped; a main arrangement never is.
* **Per-package `drop_bonus`** (`"lead"`, `"rhythm"` or `"bass"`): the instrument whose bonus goes, chosen in the package
  editor's Package box ("Over 5 arrangements, drop the bonus of"). When that instrument has only one arrangement in a
  song, the next instrument's bonus goes. It is part of the package's fingerprint, so changing it regenerates only that
  package. A user file without it stays valid: missing means `"lead"` (no schema version bump).
* **The default is the bonus lead**, for every package of the built-in set: there are only two lead variants, so a
  package's bonus lead is mostly the same notes as its main lead with another tone, the arrangement whose loss costs least.
* **A guard in `tools/make_projects.py`** (`check_arrangements`, `TooManyArrangements`): a project with more than five
  arrangements is refused before anything is written, and the `check` step stops with the message, so a future change
  that bypasses the cap cannot ship a crashing package.
* **New arrangement IDs once** (`make_projects.ID_GENERATION = 2`): the game remembers arrangement IDs and may keep
  crashing on the IDs of a package that once crashed it, so every arrangement got new IDs. The game forgets the old
  statistics (scores, mastery); the user accepted that. The old packages of the program should be deleted from the
  game's `dlc` folder before the new ones are copied in.

**Why:** a package that crashes the game on leaving the song makes the whole package unusable, and a hidden arrangement
is silently lost; five arrangements per song is still plenty.

**Alternatives:** one fixed instrument dropped for every package (the user wants to keep the bonus of the instrument a
package is built around, e.g. a bass package's second bass); splitting a package into two (more songs in the game's list
and covers to tell apart); `PK.SLOTS = 2` for only two instruments (the reserves and the editor's slots would differ per
instrument).

## 16. 2026-12-05, guitar arrangements from the bass parts, the short-scale bass setting

A bass guitar's strings (E1 A1 D1 G2) are tuned exactly an octave below
the guitar's four lowest (E2 A2 D3 G3), so a bass part fits the guitar's low strings unchanged (same string, same fret,
every pitch + 12): `arrange.on_guitar(part, key)`. Decisions of the talk with the user:
* **The role decides lead or rhythm, not the number of simultaneous notes**: a bass line is accompaniment (rhythm), a
  melody is lead. So the bass-line copies are rhythm arrangements and the melody copies lead arrangements.
* **Copied** (ten arrangements): `rhythm_bassline` (`bass`), `rhythm_bassline_dropd` (`bass_dropd`),
  `rhythm_bassline_chords` (`bass_chords_low`), `rhythm_walk`, `rhythm_hymnbass`, `rhythm_stembass` (each with the keep
  rule of its source), `lead_low` (`bass_melody`), `lead_low_expr` (`bass_melody_expr`, fingered one finger per fret
  as a guitar), `lead_melody_chords_low` (`bass_melody_chords`). `lead_melody_chords` has its own builder
  (`arrange.build_lead_melody_chords`): the lead melody at the lead's octave with the fifth / octave below as a double
  stop, shapes searched on the guitar's tuning because the G-B major third breaks the fourths on the upper strings.
* **Not copied**: `bass_high` / `bass_chords` (on the guitar they would sound in the tenor / alto range, an octave above
  the left hand), `bass_boomchick` / `bass_arp` (the guitar has `rhythm_boomchick`, `rhythm_finger`, `rhythm_arp`),
  `bass_melody` / `bass_melody_chords` / `bass_melody_expr` as they are (the `lead_low*` ones cover them).
* **Black** is the ninth default package (`k`, " [mély]"): two leads, two rhythms, one bass (`drop_bonus: "bass"`), the
  first package that does not drop the bonus lead (see decision 15); Green and Purple lead with the new arrangements.
* **Short-scale bass**: one checkbox in the window (`--bass-short-scale`, config `rocksmith.bass_short_scale`), **off by
  default** because most players have a standard 34" bass. It changes only the `leftHand` finger numbers of the bass
  parts that write fingers (`hand_fingers`: `bass_melody_expr`, `bass_arp`): one finger per fret everywhere instead of
  Simandl's 1-2-4 below fret 7. The frets never depend on it, and it enters a song's input fingerprint only when on, so
  the other songs are not regenerated.

## 17. 2026-12-05, the legato arrangements become the expressive (`_expr`) ones

The "legato" variants were meant to show hammer-ons, pull-offs and slides, and
the plan makes them also slide and fall off at section ends, for the melody and for the bass line - expression, not
only connected notes, so the name "legato" was too narrow. Renamed: `lead_legato` -> `lead_expr`, `bass_melody_legato`
-> `bass_melody_expr`, `lead_low_legato` -> `lead_low_expr` (visible: H "díszített", E "expressive", X
"ausdrucksvoll"; the Purple package's title suffix follows, its folder and DLC key suffix stay). The words that really
mean legato keep their names (`Note.legato`, `legato_flags`, `legato_onsets`, `LEGATO_REWARD`, `is_hopo_pair`).
* **No aliases** (user, 2026-12-05: only the built-in default package set was ever in use, so no user file names the
  old keys; the first version's `packages.RENAMED` alias was removed). Nothing else a user stores holds variant keys: the window's settings and the tap files do not, and the
  per-song generated files are regenerated under the new file names by the fingerprint (`NNN_lead_expr.xml`).

## 18. 2026-12-05, the hymn bass on every song; the bass stem from the `beat` step

Two bass variants existed only for a few songs: `bass_hymn` / `rhythm_hymnbass` on the
lead sheets (the four-part songs have a printed bass voice) and `bass_stem` / `rhythm_stembass` on the five songs whose
Demucs bass stem was separated by hand.
* **The hymn bass is on every song** (`available=_always`) as an alternative to the printed bass: a different line, often
  a smoother one (median wide leaps 19 vs 22 on the 151 four-part songs; song 2: 25 vs 89, song 3: 17 vs 60, song 11:
  17 vs 41, song 12: 13 vs 39), pitches always E1-F#2.
* **The `beat` step makes the bass stems** (`beat.bass_stem`, default true): the Demucs run that keeps the drums keeps the
  bass too (`beat_tightness.separate_sources`). Recordings with an up-to-date beat file get one bass-only run (a few hours
  for the book, once); without the venv the step warns and goes on. The stems stay local (gitignored, never shipped).
  Beat files and stems record `demucs_shifts` (0: repeatable runs). Where the printed bass would fold more than 30 % of
  its notes below the low E (17 songs), `bass_stem` takes the hymn bass as its pitch source (`info['source']`), so every
  song has the stem bass.
* **Rule: every arrangement a song has is playable in at least one of its default packages**, with and without stems.
  Reordering was not enough, so the package set got a tenth package, Teal (the guitar bass-line parts the others push
  out). The package design rests on the fixture generated from the real H edition (`tools/variant_availability.py`).
* The window's Requirements box has an optional Demucs row; a chosen Python reaches the pipeline as `SJJ_BEAT_PYTHON`.

## 19. 2026-12-08, the guitar copies are fretted on all six strings

Changes the fretting of decision 16, not its notes or roles. A copy kept the string and fret of the bass, so it used
only the four low strings and walked up the neck although the same pitches lie in the first position on the B and high
E strings (song 11, `lead_melody_chords_low`: up to fret 7 instead of 3; of the 164 songs only 11 stayed within frets
0-4). The user chose to give up "the same fingering as on the bass" for all ten copies. `arrange.on_guitar(song, part,
key)` now frets the pitches anew on the guitar's tuning (`score2bass.assign_frets`, double stops
`double_stop_shape`).
* **The fret limit** is the lowest one from 4 up on which every note and double stop of the part can be played
  (`GUITAR_FRET_CAP`, `_guitar_cap`). Without it the search wanders: after an open string a position change costs
  almost nothing (song 110 went to fret 12 on the low E string).
* **Techniques** of the expressive copies are placed by the same flags as on the bass (`_copy_flags`) and realised where
  the new fretting allows them, so their number differs from the bass part's (a slide cannot leave an open string).

## 20. 2026-12-08, the fret search follows the hand position

`score2bass.assign_frets` charged the hand for every fret of difference between two notes, so it did not know that
frets 1-4 lie under one hand: after D string fret 4 it played the next note on D fret 6 (two frets "of movement")
instead of G string fret 1 (song 162). The state of the search is now (string, fret, hand position): inside a position
nothing moves, a shift costs per fret (half next to an open string), and the "no avoidable big jump" minimax applies to
the shift distance. On the H book the position shifts dropped for the bass, the bass melody, the walking bass and the
lead; the walking bass needs none at all.
* **The hand span depends on the instrument**: four frets on a guitar and a short-scale bass, three below the 7th fret
  on a long-scale bass (`narrow_below`; the user, 2026-12-08). So the short-scale setting of decision 16 now changes
  the frets of the bass parts too, not only the finger numbers.
* `FALL_OFF_REWARD` went from 0.4 to 0.5: a change of string inside a position is now cheaper than the old minimum move.
* With it, `build_walk` no longer writes a note below the low E string (83 notes in 38 songs were fretted as the open E
  although their pitch was lower).

## 21. 2026-12-12, six new arrangements: expressive walking bass, stem arpeggio, high arpeggio, jazz comping

From the talk with the user of 2026-12-12.
* **Six variants**: `bass_walk_expr` (the walking line with eighth-note / triplet fills, hammer-ons, pull-offs and
  approach slides), `bass_arp_expr` (the arpeggio's notes on the rhythm of the recording's bass), `bass_arp_high` and
  `bass_arp_high_expr` (the two arpeggios an octave higher), `rhythm_walk_comp` (walking bass with chord stabs on the
  guitar) and `rhythm_walk_expr` (the guitar copy of `bass_walk_expr`). No ghost notes: the game cannot show them.
* **Walking fills**: only an approach beat a whole quarter long, where a key-scale tone lies strictly between the
  previous note and the target root within a minor third; a triplet only before a section change of four bars or more;
  no two fills in neighbouring bars. On songs 1-151 a fill in 815 of 3,563 bars (795 pairs, 20 triplets); slides at most
  one in four bars (315). Fall-offs never fire: every walking note is one pulse long (left so; the user may decide to
  hold the last note).
* **Stem arpeggio roles by note index per chord region**: the stem's onsets (as `bass_stem`) carry the arpeggio's
  roles counted from the start of every chord region (R 5 8 10), not by beat position, so a bar the stem plays sparsely
  still starts on the root. The regions are short, so the root dominates (song 24: R 84, 5 28, 8 8). Techniques at most
  one in three bars: on the low line in 9.3 % of the bars (the low R and 5 seldom share a string), on the high one in 16.1 %.
* **High arpeggio fret limit by the short-scale setting**: at most 19 frets on a short-scale bass, 21 otherwise; a note
  above moves down one octave (songs 1-151: 17 notes of 13,988 folded at 21 frets, 185 at 19; no song loses the part).
  The setting enters the song's input fingerprint only when on, so the default leaves stored fingerprints alone.
* **Comping layout**: the walking note (root, fifth, the approach note on the region's last bass beat) on beats 1 and 3
  on the E-A-D-G strings, a three-tone stab on G-B-E within five frets of it on beats 2 and 4 (a beat is a quarter, a
  half in x/2, a dotted quarter in compound meters); no capo. Songs 1-151: 8,596 walking notes, 4,023 stabs, highest fret 8.
* **The package rule extended**: every arrangement of every song is playable in at least one of its default packages,
  with and without stems. Brown takes `bass_arp_expr` as its second bass; two new packages with **new colours**: Pink
  (rgb 200 44 132, the jazz package: `bass_walk_expr`, `bass_walk`, `rhythm_walk_comp`, `rhythm_walk_expr`) and Sky (rgb
  96 176 228, dark text; the high arpeggios). Twelve default packages.

## 22. 2026-12-13, sixteen style arrangements, four new techniques, four style packages

From the talk with the user of 2026-12-13.
* **Sixteen arrangements**: the established algorithmic playing styles the program lacked, each a separate variant built
  from what the program already knows (chord symbols, beat grid, melody, key, lines and sections): rhythm `rhythm_travis`,
  `rhythm_carter`, `rhythm_roll`, `rhythm_chug`, `rhythm_bossa`, `rhythm_harmonics`, `rhythm_arp_expr` (`rhythm_arp` with
  fingerstyle ornaments); lead `lead_harmony`, `lead_chord_melody`, `lead_descant`, `lead_tremolo`, `lead_fills`; bass
  `bass_eighths`, `bass_octaves`, `bass_bossa`, `bass_slap`. Reggae offbeats, funk sixteenths, sweep picking and tapping
  were left out: algorithmic, but foreign to these songs. Every builder has a fallback, so every song with chord symbols
  (or a melody, for the leads) has every one of them; the existing variants' XML stays byte-identical.
* **Techniques as data**: palm mute, natural harmonics, tremolo, slap and pop are flags on `Note` (`palm_mute`,
  `harmonic`, `tremolo`, `slap`, `pop`) and `Strum` (`palm_mute`, `harmonic`), written by `rsxml` and counted as the
  arrangement's 0/1 technique properties; a builder only sets flags. DLC Builder's rules followed: a 7th-fret harmonic has
  no sustain, a tremolo note gets one, a harmonic carries no bend; `check_rs` adds two own rules (a harmonic only on a
  natural-harmonic fret, slap / pop only on a bass). The check audio plays every technique.
* **Harmonic coverage of triads**: in standard tuning the natural harmonics at frets 12, 7, 5, 4 and 9 give only some
  pitch classes per string (C, F and B-flat none at all), so `rhythm_harmonics` takes the largest set of two or three
  neighbouring strings at one fret that sounds chord tones (the root first), else a single harmonic: on songs 1-151 52 %
  of the strikes are sets, 61 % of the chords have their root among their harmonics.
* **The descant as a generated voice**: there is no printed descant, so `lead_descant` is a counterpoint search over the
  chord tones (`hymnvoices.descant`, the pair Viterbi of the inner voices with its own transition): one note a beat at
  most, chord tones on the beats, contrary motion preferred, a third to a tenth above the melody, no parallel fifths or
  octaves; its weights are hand-set (1.46 notes per bar against the melody's 3.33).
* **The package rule extended**: every arrangement of every song is playable in at least one of its default packages,
  with and without stems. The twelve old packages already used their five places for the variants they are for, so
  four new **style packages with new colours** were added after Sky, each playing all five of its arrangements in every
  song: Khaki (rgb 196 176 126, country), Slate (84 98 114, white text, rock), Mint (122 204 162, Latin) and Lavender
  (176 156 214, chamber music). Every colour keeps its distance from the others and from the song table's squares, its
  text a WCAG contrast of 4.5 or more. No old package changes. Sixteen default packages.

## 23. 2026-12-14, harmonic ornaments, ska, bossa approaches and funk; three new packages

From the talk with the user of 2026-12-14.
* **Harmonic ornaments only pitch-identical and rare**: a long note becomes a natural harmonic only where the harmonic
  sounds the very same pitch (frets 5 and 7 sound higher than the fretted note would), at most one per printed line and
  five per song; the walking and low arpeggio basses get none.
* **Ska by the tempo**: the recordings are slow, so every offbeat is hectic there; `rhythm_ska` plays offbeats above
  100 bpm and the backbeat (2 and 4) below it. A staccato lead in thirds (`lead_ska`); no ska bass (the walking bass is
  the ska bass).
* **The bossa approach**: bass and rhythm lead into the next chord from a half step away. **Colour tones only where the
  melody does not clash** (the recording sings the printed harmony), and rarely.
* **Funk only where the melody rests**: fills at line ends and chord changes, chord tones on the strong sixteenths,
  passing tones only on weak ones; new variants (`bass_octaves_expr`, `bass_slap_expr`, `rhythm_funk`) need a new
  technique, the fret-hand mute. `bass_octaves`, `bass_slap` and Slate are unchanged.
* **Packages**: Mint became the bossa nova package; Coral (ska), Olive (bluegrass) and Lime (funk) are new, so that every
  arrangement of every song is in a package, with and without the bass stems, and the arrangements side by side make
  musical sense. Nineteen default packages.
* **Arrangement previews without the recording**: the recording is written once per song (`NNN_check_recording.mp3`), each check
  track holds the metronome and the part only, and the players mix them with their own volumes (the mixed files are gone).

## 24. 2026-12-19, equivalent arrangements are dropped per song; seventeen style packages

* **Equivalent**: same instrument class (lead and rhythm count as one, bass apart), same score and the same look in
  Rocksmith (`sjjrs.equivalence`; the tone does not count). Of every class of a song only the first in registry order is
  made (`sjj_rs.drop_equivalent`, on the XMLs of every generation, never from a stored table): the others get no XML, no
  arrangement preview, no package slot; the report's `dropped` and the `summary.md` / `index.html` column name them.
* **Fingers everywhere**: every fretted single note of every arrangement gets its finger number
  (`rsxml._hand_techniques`), so whether Rocksmith shows it need not be settled and an un-ornamented `_expr` is strictly
  equal to its plain twin.
* **Stand-ins and fillers** (`packages.slot_entries`): a package that names a dropped arrangement gets the kept one after
  its own reserves; a variant plays at most once per package (a tone-only entry is skipped like an equivalent one).
* **Checks**: a song whose unique arrangement no package plays gets status `check`; `tools/check_rs.py` reports two
  equivalent arrangements in one package; `tests/test_default_packages.py` enforces both on
  `tests/fixtures/equivalence_H.json`.
* **Convention for every future variant plan**: a step that adds or changes a variant regenerates
  `tests/fixtures/equivalence_H.json` (`python tools/sjj_rs.py --all-variants ...`, then
  `python tools/duplicate_arrangements.py <that rs/H> --json -o tests/fixtures/equivalence_H.json`), as it updates
  `tests/fixtures/variant_availability_H.json`; a test fails when a registry variant is missing from it.
* **Packages**: seventeen, one style each (1 lead + 2 rhythm + 2 bass + reserves); Black and Sky are gone, every other
  colour keeps its id, colour and name, the style is in `title_suffix`. Fresh arrangement IDs (`ID_GENERATION` 3).

## 10. Lessons

* Estimation without ground truth cannot validate itself: agreement with estimated features is not correctness.
* Take the cheap ground truth early. Tapping a song by ear costs minutes and removed months of tuning.
* Isolate changes: v12/v13 and v19/v20/v21 were only informative because each differed from a baseline by one thing.
* Check intuition against the data: the "obviously better" melody-only template was the worst.
* Never pin a grid to noisy per-line anchors; use them as a prior or a fence.
* Compare text with the shared normaliser, never with ad-hoc deletion of hyphens.
* A cross-check between two editions finds extractor errors only where they differ.
* Tooling constraints (Python 3.14 versus TensorFlow wheels, GUI-only DLC Builder) are worth documenting where they
  forced a workaround (separate venv, `RsBuild`).
