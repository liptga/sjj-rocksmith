---
name: rocksmith-arrangements
description: Details of the tap-driven Rocksmith arrangement builder (tools/sjj_rs.py and the tools/sjjrs/ package - score.py, chords.py, arrange.py, taps.py, tap_fix.py, tapsync.py, plan.py, tapcheck.py, rsxml.py, audio.py, textmatch.py, jwpub_align.py, variants.py, packages.py, sections.py, hymnbass.py, innervoices.py, hymnvoices.py, stembass.py). Covers how the instrument parts (lead, two rhythms, bass, from the variant registry) plus vocals are generated per song, the configurable colour-package system, capo suggestions, the tap-to-timing pipeline (Plan/Segment), the ok/check judging thresholds, and known limits. Load when generating, debugging, or changing Rocksmith arrangement content, bass/rhythm/lead/vocals logic, colour packages, or tap-based timing.
---

# Rocksmith arrangements for every song (tap-driven)

Requested by the user: per song four Rocksmith arrangements + vocals, the song number first in every title
(`136 - <title>`), the Hungarian edition first (ő/ű become ö/ü, the Rocksmith font lacks
them), two rhythm guitars accepted by DLC Builder, a capo suggestion where it makes a part easier (the user
owns a capo; short-scale 19-fret bass), check audio with metronome + the part for every song.
`python tools/sjj_rs.py 24 1-23` or `--all --jobs 4` (songs without a tap file are skipped and listed); a song whose inputs (taps, MusicXML + extraction report, recording, jwpub, code hash, audio options, the package configuration's hash `packages`; stored as `rep['inputs']`) did not change is not regenerated (`(unchanged)`; `--force` redoes it); when only `packages` changed (`only_packages_changed`) the song is *refreshed* (`(refreshed)`: no ogg, only missing check mp3s and new / changed covers (`rep['covers']`), the recording decoded only for a missing check mp3 (`rep['signal']`, `rep['onset_parts']` keep what was measured on it), every file through `write_if_changed`, covers / vocals of packages no longer configured removed);
`tools/check_rs.py data/V<version>/rs/H` checks the XML structure. Output in `data/V<version>/rs/H/NNN/`
(see the `version-gen-dir` skill), `summary.md`/`RESULTS.md`/`index.html` one folder up.

Every module documents itself: `score.py`, `chords.py`, `variants.py` (the variant registry `VARIANTS`: every
arrangement variant's instrument, builder, description, intro line per edition, default tone and availability rule;
a new variant is a new registry key with its own builder), `packages.py` (the colour-package configuration, see
below), `sections.py` (named sections for the variants that ask for them), `hymnbass.py` (`bass_hymn`), `innervoices.py` (the alto / tenor / bass voice lines and their guitar shapes for the `rhythm_voices*` variants, see below), `hymnvoices.py` (the generated alto / tenor of a lead sheet, see below), `stembass.py`
(`bass_stem`, from `tools/bass_stem.py`'s separated bass track), `arrange.py` (the builders + vocals - the bass
variants, rhythm variants and package rules are each documented where defined: `BASS_VARIANTS`, `bass_parts`,
`package_file`, `vocals_file`/`intro_lines`,
`paragraph_breaks`/`add_gap_lines` (one lyric line per jwpub paragraph, an empty line between verses and before a
refrain - requested by the user 2026-11-09), `build_walk`,
`double_stop_shape`, `melody_shift`, `build_bass_boomchick`, `build_bass_arp`, `build_rhythm_power`, `build_rhythm_finger`, `finger_grid`), `taps.py`,
`tap_fix.py`, `tapsync.py`, `plan.py`, `tapcheck.py`, `rsxml.py`, `audio.py`, `textmatch.py` /
`jwpub_align.py` (media-API markers, unencrypted jwpub parts); the lyric lines come from `webtext.py` (EPUB, page fallback) (cache `sjjm_<lang>_NNN_text.json`, no network in consumers).

Timing: the note times are the hand taps (see the `tap-marking-checks` skill); `tapsync.plan_from_taps`
builds the `Plan` (a MUTED intro segment, one `Segment` per verse, the beat grid passing through every
tapped note). `sjj_rs.judge()` turns the tap/onset evidence into `ok`/`check` (the thresholds are named
constants at the top of `sjj_rs.py`); `tapcheck` measures how well the parts' notes line up with the
recording's onsets, including a constant shift (a tapping latency; the tap apps already save the taps corrected by
their tap calibration, so the pipeline adds no per-device constant). Interludes (gaps of more than 3 bars, e.g. songs 17, 57, 81) are
only reported, never charted as a real section; the intro is never charted either.

Known limits / things to verify in DLC Builder and the game: (1) the capo encoding (open strings fret 0,
fretted notes absolute) is forum knowledge (customsforge.com), not official documentation; (2) two Rhythm
arrangements per song, the second one Priority Bonus; (3) the check audio is synthesized, only for hearing
the timing; (4) song 18: two sung notes have no lead note (a tied note that carries a syllable), not
investigated.

Chord-built bass variants (from `chord_timeline`, like `bass_walk`, so every song incl. the lead sheets has them):
`bass_boomchick` (two-beat: the root on beat 1, `_twobeat_fifth` - the walking line's other note, below the root when it
stays >= the low E - on the middle beat of an even bar; 3/4 only beat 1, root and fifth alternating bar by bar;
`_twobeat_strokes`, `_bar_beats`, `_bar_offset`; tone `bass_twobeat`) and `bass_arp` (one note per pulse from
`ARP_PATTERNS` by the bar's pulse count - 4: R 5 8 5, 3: R 5 8, 2: R 5 - or `ARP_COMPOUND` per eighth in compound
meters, R 5 8 10 8 5 with `_arp_tenth`; restarted at every chord change and bar line; `part.info['pattern']`;
tone `bass_round`). Both set `sections=True`. The keep rule of `bass_parts`: `bass_walk`,
`bass_boomchick`, `bass_arp`, `bass_hymn`, `bass_stem` are dropped when they have no notes (a song without chord
symbols). Availability (hymn-stem plan, 2026-12-05): `bass_hymn` / `rhythm_hymnbass` are `available=_always` (every song, an alternative to the printed bass; often smoother, e.g. songs 2, 3, 11, 12); `bass_stem` / `rhythm_stembass` need `song.stem_grid`, i.e. the bass stem the `beat` step separates (every song once the stems are separated; the pitches come from the printed bass an octave down, or from the hymn bass on a lead sheet and where the printed bass would fold more than `LOW_MAX_FOLD`, 17 songs, `info['source']`). `tests/fixtures/variant_availability_H.json` is generated by `tools/variant_availability.py`, and a test requires every arrangement of every song to be in some package of that song (hence the Teal package). Default packages: Orange's bass slot `bass_stem`, `bass_boomchick`, `bass_hymn`, `bass_walk` (+ `bass`,
`bass_high`, never reached since every song has `bass_walk`; `bass_boomchick` second so it plays in all 164 songs,
also in 155 and 160, which have both a stem and a hymn bass), White (`w`) `bass_arp`, `bass`, `bass_high`.

Guitar copies of the bass parts (decisions in `docs/technicalDecisions.md` 16 and 19):
`arrange.on_guitar(song, part, key)` turns a bass `Part` into a guitar one - midi + 12, fretted anew
on all six strings within the lowest fret limit from `GUITAR_FRET_CAP` = 4 up that the part allows (`_guitar_cap`), the
expressive sources' technique flags recomputed (`_copy_flags`), `open` = the guitar's open strings (drop D offset kept),
`info` copied + `source`; `audio.synth_part` renders any part whose `info` has `source` as
a guitar copy. rsxml needs nothing (it goes by the `path` argument: `rhythm` / `lead`). Ten variants: the rhythm ones
`rhythm_bassline` (`bass`), `rhythm_bassline_dropd` (`bass_dropd`), `rhythm_bassline_chords` (`bass_chords_low`),
`rhythm_walk`, `rhythm_hymnbass`, `rhythm_stembass` are built by `arrange.build_bassline(song, source, key)`, which
returns None where `_keep_bass` rejects the source (drop D saving too few notes, no notes, no hymn bass / stem): a
non-bass `Variant.build` may return None and `sjj_rs` drops it. The leads `lead_low` (`bass_melody`), `lead_low_expr`
(`bass_melody_expr`, one finger per fret) and `lead_melody_chords_low` (`bass_melody_chords`) always exist;
`lead_melody_chords` has its own builder `arrange.build_lead_melody_chords` (lead melody + `_melody_stops` double stops,
shapes searched on the guitar's tuning). The role decides lead / rhythm. Default packages: Black (`k`, two leads, two
rhythms, one bass, `drop_bonus: "bass"`), Green leads with `lead_melody_chords` (reserve rhythm `rhythm_bassline_chords`),
Purple with `lead_low_expr`. Short-scale bass: `song.bass_short_scale` (also the hand span of the bass fret search, decision 20) (set by `sjj_rs.process_song` from
`--bass-short-scale` / config `rocksmith.bass_short_scale`, read by `rsxml.instrument_xml`) makes `_finger` use one finger
per fret everywhere for the single notes of every part (`rsxml._hand_techniques`); in `input_fingerprint` only when on.

**Expressive (`_expr`) variants** (renamed from `_legato`, no alias for the old keys): `lead_expr` / `bass_melody_expr` (`build_lead_expr` / `build_melody_expr`),
`lead_low_expr` (guitar copy), and the bass-line ones `bass_expr` / `bass_high_expr` (`build_bass_expr`, the events of
`bass` / `bass_high`; `BASS_EXPR_SOURCE`) with the guitar copy `rhythm_bassline_expr`. Techniques go only into these
variants. Flags, all pure functions of `(song, ev)` in `arrange.py`: `legato_flags` (melody slurs / melismas) and
`bass_legato_flags` (bass-voice `Ev.slur_lh`) -> hammer-on / pull-off (`Note.legato`); `slide_flags(song, ev, score,
min_score, candidates)` with `slide_candidates` / `melody_slide_score` (`SLIDE_MIN_SCORE` 6) and `bass_slide_flags`
(`bass_slide_candidates` / `bass_slide_score`, `BASS_SLIDE_MIN_SCORE` 4.5), at most one flag per printed line -> `Note.slide`
when the fret search keeps the pair on one string (`_is_slide`); `fall_off_flags(song, ev, sections)` (last note before a
section change and of the score, >= 2 pulses or a fermata) -> `Note.fall_off` only on fret >= `S2B.FALL_OFF_MIN_FRET`.
`score2bass.assign_frets(..., legato=, slides=, fall_offs=)` takes `LEGATO_REWARD`, `SLIDE_REWARD`, `FALL_OFF_REWARD`
(only the legato reward may bypass the bottleneck move limit, `_best_prev`). rsxml: `_note_events` writes the pairs
(`slideTo` + `linkNext`, never into a phrase start) and `_split_fall_off` the held part + unpitched slide
(`slideUnpitchTo`, `unpitchedSlides`). `tools/technique_songs.py [--xml DIR]` builds the six variants for every song of a
MusicXML folder, counts hammer-ons / pull-offs / slides / fall-offs as rsxml keeps them (`count_techniques`) and prints
the Markdown table of the example songs the READMEs and the arrangement descriptions name (H book: hammer-ons only in
the bass lines, 11-14 songs; pull-offs 38-40 songs there, song 74 in the melody; slides 43-90 songs; fall-offs 64-108).

**Walking / arpeggio family** (decision 21): `bass_arp_high` (`arp_line` = `bass_arp`'s line shared through
`_arp_part`, one octave up, fretted to `arp_high_max_fret(song)` = `ARP_HIGH_MAX_FRET` 21 / 19 on a short-scale bass,
a note above folds an octave down, `info['folded']`, `octave_shift` 12 so `LOW_MAX_FOLD` applies);
`bass_arp_expr` / `bass_arp_high_expr` (`build_bass_arp_expr(song, max_fret, high)` over `arp_stem_events`: the
arpeggio on the stem's rhythm, `stembass.played` onsets per bar + the region start, roles R 5 8 by note index per chord
region, a bar without stem points falls back to `bass_arp`'s onsets; techniques from `arp_expr_candidates` / `_arp_pick`,
`ARP_EXPR_MIN_GAP` 3 bars, two-pass fretting keeps only one-string pairs; `available=_has_stem`); `bass_walk_expr`
(`build_walk_expr` over `walk_fill_events`: `walk_regions` is `build_walk`'s pitch choice, fills on approach beats -
eighth pair `[X, T]` / triplet `[Y, X, T]` from the key's major scale, `WALK_FILL_GAP` 1 bar; hammer-on / pull-off
inside a fill (`walk_legato_flags`), approach slides `walk_slide_candidates` at most one per `WALK_SLIDE_MIN_GAP` 4 bars;
fall-offs never fire on real songs since every walking note lasts one pulse); `rhythm_walk_expr` (guitar copy:
`_carried_flags` makes `_copy_flags` read the techniques off the source's notes for any non-known source that carries
them); `rhythm_walk_comp` (`build_rhythm_walk_comp`: `comp_beats` / `comp_events`, walking note on the odd beats on the
E A D G strings, triad stabs on G B e within `COMP_REACH` 5 frets of the bass note, `comp_dyads` when none, no capo).
`_keep_bass`'s no-notes rule is the tuple `NOTES_REQUIRED`. Default packages: Pink (`m`, jazz: `rhythm_walk_comp`,
`rhythm_walk_expr`, `bass_walk_expr`, `bass_walk`), Sky (`s`, high arpeggio: `bass_arp_high`, `bass_arp_high_expr`,
reserves `bass_arp_expr`, `bass_arp`), Brown's second bass `bass_arp_expr`.

Style arrangements (decision 22 of `docs/technicalDecisions.md`). Techniques are data:
`Note.palm_mute / harmonic / tremolo / slap / pop`, `Strum.palm_mute / harmonic`; rsxml writes them (`technique_flags`:
0/1 arrangement properties; a 7th-fret harmonic gets sustain 0, a tremolo note always a sustain; chord notes carry palm
mute / harmonic only), `audio._note_tone` / `_strum_tone` render them, `check_rs.check_techniques(r, lvl, bass)` adds
NotANaturalHarmonicFret and SlapPopNotOnBass. Builders (all in `arrange.py`, every one with a fallback so the part exists
on every song with chord symbols / a melody): `build_rhythm_travis` (rhythm_finger shapes, `travis_alt` /
`travis_strings` / `travis_role`, pinches as two-string strums), `build_rhythm_carter` (boom-chick shapes via
`_boomchick_shape`, `carter_runs`: 2-4 scale notes on strings 0-2 into a new bass note 1-7 semitones away, gap 3
changes), `build_rhythm_roll` (`roll_groups` 3-3-2, `roll_role`, backward roll on a chord's last bar when it lasts >= 2
bars), `build_rhythm_chug` (rhythm_power templates on `eighth_line`'s grid, first stroke of a region / bar accented, the
rest palm-muted), `build_rhythm_bossa` (rhythm_full shapes, `bossa_comp` / `bossa_hits` / `bossa_treble`, two-bar
figure, 3/4 jazz waltz), `build_rhythm_harmonics` (`harmonic_sets` of 2-3 neighbouring strings at frets 12/7/5/4/9,
else `harmonic_singles`; held per chord, restruck every 2nd bar), `build_rhythm_arp_expr` (rhythm_arp + one ornament a
bar, `ARP_EXPR_GAP` 1: hammer, pull, slide, vibrato), `build_lead_harmony` (`diatonic_below`, `harmony_shape`; third,
sixth as fallback), `build_lead_chord_melody` (`chord_melody_shapes`, `innervoices.finger_layers`), `build_lead_descant`
(`descant_line` -> `hymnvoices.descant`, a counterpoint Viterbi with `DescantCosts`), `build_lead_tremolo`
(`tremolo_flags`: >= 2 pulses, 1 in compound meters, fermatas), `build_lead_fills` (`lick_paths` / `lick_frets`,
pentatonic 3-6 eighths into the next line), `build_bass_eighths` / `build_bass_octaves`
(`eighth_line`, `S2B.assign_frets(octaves=)` with `OCTAVE_REWARD`), `build_bass_bossa` (`bossa_figure` / `bossa_line`),
`build_bass_slap` (`slap_position`). Trap: `audio.synth_part` dispatches by part name; a new note-based variant must be
added to its lists. Default packages: 16; the four style packages Khaki / Slate / Mint / Lavender hold the sixteen.

Inner-voice rhythm variants (decision of the user 2026-11-28; on every song: a four-part song plays its printed voices, its XML unchanged, a lead sheet generated
ones, see below): `innervoices.py` (imports nothing of the package,
`arrange` imports it as `IV`) reads the voices off the sounding pitches, since `Ev.voice` is not stable: `voice_lines(song)`
-> `{'alto', 'tenor', 'bass'}` lists of `(start, end, midi)` (every start *and* end of an `Ev` is a time point; a staff
with one sounding pitch = its two voices in unison, so a resting voice joins the other; a divided chord: alto = second
highest of the right hand, tenor = highest / bass = lowest of the left); `shape_candidates` (standard tuning without
capo, `GUITAR_TUNING`, unisons deduped, fretted frets within `SPAN = 4`, i.e. `max - min < 4`), `finger_shapes` (Viterbi
for the least hand movement, `HIGH_POSITION_COST`; an event with no candidate is `None` and skipped), `shape_fingers`
(barre only on strings contiguous at the lowest fret, fingers squeezed into 1..4). In `arrange`: the shared
`_voices_part(key, song, events, max_fret=12)` turns `[(start, end, pitches high to low)]` into a Part - a one-pitch
event (lone voice, unison) is a `Note` (Rocksmith / check_rs reject a one-note chord), only two- or three-note shapes are
strums / templates / regions (a shape repeated without a gap extends its region); `Part.sustain` makes rsxml write the
chords with their length (0.92 x; a quarter or longer, else from 0.45 s) and set `sustain` / `doubleStops`; chord names `_voices_name` (the chord
symbol or note names like `'E-G'`). Builders: `build_rhythm_voices` (`voice_events(lines)`: every onset of alto or tenor,
tone `guitar_fingerpick`), `build_rhythm_voices_simple` (`beat_voice_events`: sampled on every beat and chord change,
held while equal, struck again on a bar's first beat, the notes in between left out; tone `guitar_acoustic`),
`build_rhythm_voices_bass` (`bass_voice_events`: the bass lifted whole octaves to >= the low E, then an unplayable
three-note event gets its bass an octave up where it stays under the other voices (`info['bass_moved']`) or loses it
(`info['bass_dropped']`); tone `lead_jazz`). `audio.VOICES_PARTS` makes the check audio play their single notes too.
Default packages: yellow rhythm `rhythm_voices_simple`, `rhythm_voices`, red `rhythm_voices`, `rhythm_voices_bass` in
every song, both with `rhythm` and `rhythm_simple` as reserves (for a lead sheet whose voices come out empty). Measured on all 151 songs by the dev tool
`tools/inner_voices_eval.py` (not shipped; max_fret 12, position = highest fret of a shape): `rhythm_voices_simple` 10083
events, highest fret 11, positions 0-4 68 % / 5-8 32 % / 9-12 0.2 %, 627 dropped notes; `rhythm_voices` 15225 events,
highest fret 11, 68 / 32 / 0.4 %, 811 dropped; `rhythm_voices_bass` 15548 events, highest fret 11, 62 / 38 / 0.3 %, 1587
dropped, of 9426 three-note events 12 (0.1 %) bass moved and 76 (0.8 %) bass dropped - far below the plan's 5 % stop
conditions, so `SPAN` and `max_fret` stayed.

Lead sheets: the
builders take `arrange._voice_lines(song)` -> `(lines, generated)`; on a lead sheet `arrange.hymn_voice_lines(song)` gives
the lines (`None` for a four-part song): alto and tenor from `hymnvoices.lines(melody, chords, measures, length, bass)`
over the hymn bass of `hymn_bass` (at written pitch, also the bass of `rhythm_voices_bass`); `_mark_generated` sets
`info['generated']`. `hymnvoices.py` (imports only `hymnbass`) mirrors `hymnbass`: `onsets` (melody and bass onsets on
the grid + every chord change; a same-pitch voice re-strikes only where melody and bass both strike, table `STAY_P`),
`spans`, a pair Viterbi over chord tones / passing tones with unary costs from `ALTO/TENOR_ROLE_P`, transitions from
`*_STEP_P` and `STAY_P`, the counterpoint weights of `Costs` (tuned: interval 4.0, range 2.0, passing 0.5); a held voice
stays between the lowest melody and highest bass note over its span; no passing tone at a chord start. `close_voicing`
is the baseline. Dev tool `tools/hymn_voices_eval.py` (not shipped; `--folder`, `--rule`, `--score`, `--tune --jobs`,
leave-one-out like `bass_hymn_eval.py`): tuned 40.5 % pitch class at the printed onsets (baseline 35.5 %), 0 crossings.
`inner_voices_eval.py` also reads the lead sheets (sibling `musicxml_lead_<lang>`; `--four-part-only`): on the 13 lead
sheets highest fret 9, bass dropped 1.8 %, never moved.

Fret search (decision 20): `score2bass.assign_frets` runs over (string, fret, hand position); `narrow_below` = 7 for a
long-scale bass (`arrange._bass_frets`, off with `song.bass_short_scale`), 0 for guitar parts and a short-scale bass.
Over the 151 songs (a note counts after -12): 92 have a note below the low E, 17 more than 30%, drop D alone
would solve 33 of the 92. Colour packages: the game allows only a main and a bonus arrangement per instrument that are easy to tell apart,
so every song is built once per package, each a complete song (lead, rhythms, bass, vocals) with its own cover, DLC
key and title addition. The layout is configuration, not code (`sjjrs.packages`): the user's `data/packages.json`
(`rocksmith.packages_file`) or the built-in `tools/sjjrs/packages_default.json` (blue, green, yellow, red as before,
plus purple, orange, brown and white for the newer variants; schema `version: 2`). The user file holds only the packages; the
tone catalogue (22 tones, `instrument` guitar or bass, `title` / `description` / `style` / `label` per edition, `gear`)
is built in. Per package: `id` (arrangement IDs; never change the old ones), `name` (unique ignoring case,
`name_key`), `rgb` (no two within `COLOUR_DISTANCE` = 24 on every channel, `too_close`; `cover_colours` gives the cover
/ text colours, the defaults store `text` / `title_text`), folder, DLC-key suffix, title suffix / intro heading per
edition, and ordered `lead`/`rhythm`/`bass` slots of entries `{"variant", "tone"}` (`PK.entry`, `PK.keys`); the same
variant may stand twice with two tones (its second entry gets the IDs of the part `<key>#2`). A user file of another
schema `version` is refused by `load()` (no conversion; `PK.PALETTE`, the nine named colours, only gives the song table's squares).
`packages.resolve` takes per package and instrument the first two available entries (main, bonus); an instrument with
none takes the first package's; then `PK._cap` keeps at most `PK.MAX_ARRANGEMENTS = 5` (Rocksmith's limit per package,
decision 15) by dropping the bonus of the package's `drop_bonus` instrument (`PK.drop_bonus`, missing = `"lead"`, every
default package: lead), then of the next instrument in `VR.INSTRUMENTS` order, never a main; `packages.used(cfg)` = the variants built at all. The configuration's hash
(`PK.config_hash`) is `inputs['packages']`, not part of `sjj_rs.code_hash`; `tests/regress_rs.py` runs with
`SJJ_PACKAGES_DEFAULT=1` (ignores the user file). Every package has its own vocals file whose silent intro names that
package's actual arrangements, each with its tone's `style` ("Basszus: dallam szólóban / 60s soul pop"; a slash, a
lyric word ending in '-' joins the next one), the second of an instrument as "Basszus2" / "Bass2" (the registry's
"Bonus ..." prefix is replaced by `AR.INTRO_WORDS` + the place), a repeated variant also with its tone label;
`sjj_rs.intro_items` allows `INTRO_WORD_SECONDS` = 0.18 s a word and drops the heading first when the text does not fit
(only song 59, a 5.4 s intro, still loses lines). Tones: every
variant has a default catalogue tone (`Variant.tone`) that only a new entry gets; every built-in tone is `in_project`.
The catalogue's gear is regenerated by `tools/tone_catalogue.py` (developer tool, needs the game).

## Ornaments, ska, bossa, funk
The expressive builders share `arrange._techniques` / `_realise` / `_technique_info`; `_with_harmonics` then turns a few
long notes into natural harmonics of the same pitch (`harmonic_flags`: frets 12 / 5 / 4 / 9, one per line, five per
song; `rhythm_arp_expr` has its own 'harmonic' ornament kind). New variants: `build_rhythm_ska` (`ska_mode`: offbeat
below 0.6 s a quarter, else backbeat), `build_lead_ska` (staccato `build_lead_harmony`), `build_bass_bossa_expr`,
`build_rhythm_bossa_expr` (approach chords and colour tones over `_bossa_shapes`), `build_bass_octaves_expr`,
`build_bass_slap_expr`, `build_rhythm_funk`. `Strum.slide_to` is a chord slide without a link (`slideTo` on every
fretted chordNote; the target is a strum of its own); `Note.mute` is a dead note and `Strum.mute` a scratch (all chord
notes muted, never mixed with plain ones). `song.beat_seconds` (seconds per pulse, from the taps, set by
`sjj_rs.process_song`; None without taps) drives the tempo rules. Trap: a slide whose target starts a phrase is dropped
by rsxml.

Check audio: the part tracks are the metronome + the synthesized part only (`audio.check_part` / `check_vocals`); the
recording is written once per song as `NNN_check_recording.mp3` (`audio.check_recording`), on the same timeline, and the
players mix the two. XML time = arrangement-preview time + the report's `rocksmith_shift_s`.

## Melody basses, equivalence drop, the 17 style packages (decision 24)
The "Default packages: ..." mentions above are history: the default is now **17 style packages** (Black and Sky
removed), each 1 lead + 2 rhythm + 2 bass + reserves (`docs/default-packages.html`).
Melody basses `bass_melody_octaves(_expr)` / `bass_melody_slap(_expr)` (base `melody_octave_events`). Every part's
single notes get finger numbers (`rsxml._hand_techniques`; `Part.hand_fingers` is gone). `lead_fills` places one fill
per four lines spread by a score (`_strict_fills`, `_more_fills`, `_best_place`), shapes each with a rhythm figure
(`_shape_fills`), echoes / chord tones (`fill_mode`, `echo_motifs`) and guitar idioms (`_fill_idioms`: blue notes,
double stops, bends with `bendValue`, slides, vibrato). Equivalent arrangements (`sjjrs.equivalence.key`: same
instrument class, tuning, capo, notes, chords, techniques, fingers, templates and hand shapes; tone and anchors excluded;
lead and rhythm are one class, bass another) are dropped per song in every generation (`sjj_rs.drop_equivalent`, report
`dropped`); `packages.resolve` puts the kept one in a dropped one's place after the reserves and plays a variant once
per package; `check_rs` reports two equivalent arrangements in one package. A step that adds or changes a variant
regenerates `tests/fixtures/equivalence_H.json` (`tools/duplicate_arrangements.py <all-variants rs/H> --json -o ...`,
the all-variants build is `tools/sjj_rs.py --all-variants`), as it updates `variant_availability_H.json`.
