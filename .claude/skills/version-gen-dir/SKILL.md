---
name: version-gen-dir
description: Details of the program-version / per-version generated-directory scheme (VERSION file, tools/sjjrs/config.py's gen_dir/data_dir). Covers which paths live under data/V<version>/ vs. directly under data/, how scripts that touch both a download and a generated path take separate --data/--gen arguments, the sha256-stamped glyph-cache freshness check (sjjrs/sourcecache.py), and why only the final .psarc file name carries the version. Load when adding a path that the program generates, bumping VERSION, or touching gen_dir/data_dir/sourcecache.py.
---

# Program version and the per-version generated directory

`VERSION` at the repo root (plain text, e.g. `1.0.0`) is the program's own version (`config.version()`).
Everything the program *generates* - as opposed to what it downloads (`sjjls_<lang>.pdf`, `jwpub/`, `mp3/` incl. the `sjjm_*_text.json` page texts)
or what the user hand-makes (the tap `_marks.txt` files) - is written under `data/V<version>/`
(`config.gen_dir(cfg)` = `data_dir(cfg) / f'V{version}'`) instead of directly under `data/`:
`musicxml_<lang>/`, `musicxml_lead_<lang>/`, `svg_glyphs.json`, `svg_glyphs_lead.json`,
`leadsheet_review/`, `rs/`, `tap_check/`, `dlc/`, `apk/` (the Android app, `tools/build_apk.py`; like the psarc
files its name carries the version, `sjj_tap_marker_V<version>.apk`, and a version is built only once).
`make_all.py` and `sjj_gui.py` only ever look inside the *current* version's directory to decide what is already done, so bumping `VERSION` leaves an earlier
version's files on disk untouched and makes every step regenerate fresh output; the GUI's title bar also
shows the version. Scripts that handle both a download (mp3/jwpub/taps) and a generated (MusicXML/`rs`)
path take both roots separately (`--data` for downloads, `--gen` for the generated root, default
`<data>/V<version>`): `sjj_rs.py`, `tap_check.py`, `jwpub_paragraph_notes.py`
(`paragraph_notes`/`cached_paragraph_notes`/`fallback_markers` all take an explicit `gen`).
`make_projects.py` and `build_dlc.py` only ever touch generated content, so their single `--data` argument
*is* the generated root (default `sjjrs.config.gen_dir` of the settings file, i.e. `data/V<version>`) -
`make_all.py` passes `config.gen_dir(cfg)` to them, not `config.data_dir(cfg)`.

The two learned glyph caches (`svg_score.dict_path`/`svg_lead.catalogue_path`) live under the version
directory too (so a bug fix in a new version is never masked by a stale cache reused across versions), but
within one version are additionally stamped with the sha256 of the files they were learned from
(`sjjrs/sourcecache.py`: a sidecar `<name>.sources.json` next to the cache file, `fresh()`/`write()`,
reusing `mp3hash.sha256`) so an unchanged PDF/jwpub does not force a pointless relearn when the step runs
again; `dict_fresh`/`catalogue_fresh` check it.

Only the final `.psarc` file names carry the version (`build_dlc.py`'s move step renames `*_p.psarc` to
`*_V<version>_p.psarc` - the name must still END in `_p.psarc` or Rocksmith will not list the package;
its own "already built" glob follows suit) - the DLC key and the in-game title stay exactly
as they are, so an existing save/profile is not invalidated by a version bump.
