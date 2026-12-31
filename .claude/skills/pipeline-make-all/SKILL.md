---
name: pipeline-make-all
description: Details of the one-command pipeline (tools/make_all.py, sjj_config.json, tools/sjjrs/config.py) that runs setup/pdf/jwpub/extract/mp3/beat/taps/align/check/build end to end. Covers the --from-step/--to-step/--force flags, the Stop exception and which config entry each failure points at, and the lessons learned (FirstPhraseNotEmpty, the IdRegenerationHelper console-hang fix, check_rs.py's file glob, the process-kill regex gotcha). Load when running, debugging, or extending make_all.py or sjj_config.json.
---

# One-command pipeline

`python tools/make_all.py [songs] [--lang H] [--from-step X --to-step Y] [--force] [--config file]` runs setup, pdf, jwpub,
extract, mp3, text (lyric lines from the language's EPUB (url from the media API, `text.epub_api`; songs missing from it, e.g. H 159-164, and the ones in `text.page_songs`, H 35 (wrong EPUB line break, docs/technicalDecisions.md section 12), are read from their web page), `sjjrs/webtext.py`, cached as `data/mp3/sjjm_<lang>_NNN_text.json`, config section `text`), beat, taps, align, check, build; steps skip finished work; failures raise `Stop` with a message that names the config
entry to update (PDF url `scores.<lang>.url`, `jwpub.<lang>.url`, `recordings.api`, the clone `rocksmith.rocksmith2014net_*`).
`beat` analyses (one `beat_tightness.py --songs` call, run with the Demucs venv's Python = config `beat.python`;
Windows `Scripts/python.exe` falls back to `bin/python` elsewhere) only the songs whose `data/mp3/sjjm_H_NNN_beat.json`
is missing or has another mp3 SHA-256 (`beat_tightness.read_beat(path, mp3)` is None); all up to date -> no Demucs
needed (the files are committed); missing / non-importing Demucs -> `Stop` with the venv setup lines
(`beat_tightness.VENV_SETUP`); `--force` does not redo it. The same Demucs run keeps the **bass stem** (only when a configured package has a variant made from it, `variants.needs_stem` / `make_all.stem_variants`, and config `beat.bass_stem` is true, the default; `beat_tightness.make_song` / `separate_sources`, cache `data/mp3/sjjm_<lang>_NNN_bass.flac` + `.json`, gitignored): a song with an up-to-date beat file and a missing / outdated stem gets a bass-only run (`make_all.stale_stem_songs`); without the venv and with no stale beat file the step only warns with the missing stems. The venv's Python is `beat.python`, or the environment variable `SJJ_BEAT_PYTHON` (set by the window's optional Demucs requirement row; `make_all.beat_python` reads it first). Generating the book without building: `python tools/make_all.py --lang H --from-step beat --to-step align`.
`taps` only reports; `align`, `check` and `build` work on the songs that have a tap file / were generated. `align` also runs `tap_check.py` on the tapped songs (per-song debug page: mepsParagraphId lines + tap note maps), before raising its own `Stop`, and only warns if that fails; tap_check leaves out the songs whose inputs did not change (only their page is rewritten when a new arrangement preview exists; `--force` is passed on). Config holds the PDF
links (H: sjjls_H.pdf; E: the large-print sjjls_E.pdf with chord symbols), the jwpub links, the media API and the file pattern of
the recordings, the clone path. README has the quick start.

Lessons: (1) the first phrase (COUNT) must not contain notes: a pickup before the first bar line starts the next
phrase (`instrument_xml` in `rsxml.py`; DLC Builder reports FirstPhraseNotEmpty); `RsBuild --check <folders>` runs
DLC Builder's own arrangement checker on all arrangements. (2) `ReleasePackageBuilder` waits for a GUI dialog when the
phrase levels changed (ID regeneration): `RsBuild` subscribes to `IdRegenerationHelper.RequestConfirmation` and
answers yes, else the console build hangs forever. (3) `check_rs.py` only reads `NNN_*.xml` (not the builder's
`auto_showlights.xml`). (4) Do not stop the pipeline with a broad process-name regex (it also matches the shell).
The DLC Builder check of all songs and the packages of the whole batch are still to be produced on the faster machine.

## Progress and parallelism
Under the window (`SJJ_PROGRESS_RANGE` set) `main` gives every step a part of the bar in proportion to `step_weights` (estimated
seconds: `STEP_FIXED` + `STEP_PER_SONG` x songs, beat: only the songs that need work) and puts it into `ENV` / `os.environ`; a
step that starts several children splits its part with `part_env(lo, hi)`. sjj_rs, tap_check, download_mp3 and beat_tightness
report per song, build_dlc per `[i/N]` line of RsBuild (read through a pipe). Without the variable nothing is printed.
The number of processes everywhere is `config.default_jobs(cfg)`: `rocksmith.jobs`, else cores x 1.5 within the free memory.
