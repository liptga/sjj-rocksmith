---
name: score-extraction
description: Details of the PDF/SVG score-extraction pipeline (tools/sjj_extract.py, tools/svg_score.py, tools/svg_lead.py, tools/svg_lead_text.py, tools/leadsheet.py, tools/validate.py, tools/compare_editions.py, tools/find_suspects.py, tools/review_crops.py) - the Sibelius PDF/SVG glyph and vector-line parsing, the rhythm solver, per-edition accent/chord/lyric handling, validation and cross-check results, and the lead-sheet (songs 152-164) pipeline. Load when extracting or debugging MusicXML output, editing the extractor's rhythm/voice/lyric/chord logic, or working with the lead-sheet glyph catalogues.
---

# Score extraction from the PDF/SVG to MusicXML

The PDF is a Sibelius export: noteheads, rests, accidentals, flags, clefs and time-signature digits are
characters of the Opus music font with exact coordinates (PyMuPDF `rawdict`); stems, beams, barlines, ties
and slurs are vector lines (`page.get_drawings()`). No image recognition. Three editions, same code:
`--lang H` (Hungarian), the default English (`E`, large print with chord symbols) and `--lang X` (German).
Output: `data/V<version>/musicxml_<lang>/` (151 files) + `report.json` + `validation.json`. Ad hoc
regenerate: `python tools/sjj_extract.py data/sjjls_H.pdf -o out_dir`.

Module map of `tools/sjjpdf/` (bottom-up, a module imports only earlier ones): `model` (constants, `Glyph`/`Event`/`Measure`/`Song`...),
`text` (text spans, accents, `set_german_note_names`), `page` (`Page`, systems, key/time signatures, bars), `events` (stems, heads,
flags, beams, rests, `parse_system`), `rhythm` (voice split and solvers), `curves` (ties/slurs), `lyrics` (lyric rows, chord symbols,
`attach_text`), `m21out` (`build_m21`), `song` (`find_songs`, `build_song`). `sjj_extract.py` is the CLI plus a facade that
re-exports the names other scripts and tests use; tests patch a name on the module where its caller lives.

The geometry/font tables, the rhythm solver (`column_solve`, `assign_voices`, `sanitize_voices`) and the
per-edition specifics - Hungarian accents and lyric placement (`fix_accents`, `attach_text`), German/
Hungarian chord note names (`has_german_note_names`, `norm_chord_text`), deduplication (`dedupe_words`),
German elision hyphens (`takes_hyphen`), title/scripture-reference finding (`find_songs`), key-signature
edge cases (`parse_system`) - are documented in each function's own docstring and inline comments, not
repeated here.

Validation (`tools/validate.py`), all 151 songs, both H and E: 0 measure-length errors, 7501/7501 chord
symbols, all 23132 syllables of the PDF included, chord–bass agreement 93.9% (the rest is arrangement style:
organ point, broken chords); chord symbols (root, bass, kind) are identical between the two editions in all
151 songs. The German edition (`--lang X`) extracts to the same notes as the Hungarian one in all songs
(song 24 m7 included) and is part of the integration test (two small fixes came from it: a differently-sized
song number on song 8, and `takes_hyphen` for German elision hyphens).

Cross-check of the editions (`tools/compare_editions.py`): all 151 songs agree note by note except one
measure (song 24 m7: a hidden half-rest glyph in the Hungarian PDF, musically equivalent). It found and fixed
a key-signature bug (see `parse_system`'s docstring), which also fixed wrong notes shared by both editions
(songs 7, 10, 47, 136). Caveat: an error both editions make the same way is invisible to this check.

Visual review (done once, by eye, against PDF crops and renders): all 28 measures where the lowest left-hand
note is not a chord tone are genuine arrangement features, except song 22 m4 (another key-signature bug,
now fixed). Songs 41, 87 and 130 were compared page by page: no differences. The other ~145 songs were only
checked by the automatic comparisons above, not by eye.

- (Lead-sheet text per language comes from `sjjrs/webtext.py` (EPUB; H 159-164 and H 35 from their pages), not the jwpub.)
- **Score from the jwpub SVGs** (`tools/svg_score.py`): every song (1-164) also has an SVG in the JW Library
  publication; for songs 1-151 it is the same page graphics as the PDF, with the text as outline paths
  instead of font characters. `SvgPage` mimics `pymupdf.Page` so `sjj_extract.extract` runs unchanged on
  either source; the glyph-matching and the PDF text-layer quirks it has to reproduce are documented in the
  module's own docstrings. `tests/test_integration_svg.py` requires identical MusicXML from both routes for
  songs 1-151 in H, E and X.

  Songs 152-164 (lead sheets: one staff, two chord rows with the capo, other fonts) go through a separate,
  5-step pipeline, all done: `tools/svg_lead.py` / `tools/svg_lead_text.py` (glyph catalogue, text/chord
  reading), `tools/leadsheet.py` (MusicXML), wired into the Rocksmith pipeline via `SongScore.is_lead_sheet` /
  `config.LEAD_SHEETS`. Visual check: `tools/leadsheet_review.py` / the `leadsheets` step of
  `make_all.py` -> `data/V<version>/leadsheet_review/<lang>/index.html`. All 13 songs now build in the
  Rocksmith pipeline too (10 good, 3 to check: 155, 156, 163); per-song exceptions live in
  `tools/sjjrs/song_fixes.py`.

## Helper tools
`tools/render.py` (Verovio render of a MusicXML file to PNG; Verovio's font lacks the flat signs and staff
lines, but notes, rhythm, chords and lyrics are readable), `tools/review_crops.py` (crops measures from the
PDF next to a text dump of the XML), `tools/find_suspects.py` (measures where the lowest left-hand note is
not a chord tone), `tools/compare_editions.py`.
