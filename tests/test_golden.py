"""Exact-output (characterization) tests on synthetic input. They pin the numbers and strings of deterministic
code - the voicing costs, the Rocksmith XML, the event lists - so a change of any constant or text is noticed.
Rewrite the files with UPDATE_GOLDEN=1 after an intended change."""
import json
import re

import pytest

from conftest import make_plan, package_basses
from sjjrs import arrange as AR
from sjjrs import chords as CH
from sjjrs import rsxml

SUFFIXES = ['', 'm', '7', 'm7', 'maj7', 'ma7', 'sus4', 'sus2', 'add9', 'dim', 'dim7', 'aug', '+', '6', 'm6', '9', '13',
            '11', '7b9', '7#9', '7b5', '7#5', '6/9', 'madd9', 'm7b5', '7sus4']


def fmt(v):
    return 'None' if v is None else f'{v.frets} {v.fingers} {v.cost:.4f} {int(v.barre)} {v.level}'


def test_parse_suffix_table(golden):
    lines = []
    for s in SUFFIXES + ['(add9)', 'aˆˆ9', 'º7', 'min', 'M7', 'add11', 'add4', '7+5', '9+', '7b13', '7#11', 'b5', '']:
        minor, tones = CH.parse_suffix(s)
        lines.append(f'{s!r} {minor} {sorted(tones.items())}')
    golden('parse_suffix.txt', '\n'.join(lines) + '\n')


def test_specs_table(golden):
    lines = []
    for root, bass, s in [(0, 0, ''), (7, 7, '7'), (5, 9, ''), (0, 7, ''), (2, 2, 'm7'), (9, 4, 'm'), (0, 0, '13'),
                          (0, 0, 'add9'), (4, 8, '7b9'), (11, 5, 'dim'), (10, 3, 'maj7')]:
        sp = CH.make_spec(root, bass, s)
        lines.append(f'{root} {bass} {s!r}: {sorted(sp.tones)} {[sorted(x) for x in sp.levels]} {sp.minor} {sp.quality!r}')
        tr = CH.triad(sp)
        lines.append(f'  triad {sorted(tr.tones)} {tr.minor} {tr.quality!r} {tr.root} {tr.bass} '
                     f'{CH.spec_name(sp)} {CH.spec_name(tr)}')
        lines.append(f'  shifted {sorted(sp.shifted(3).tones)} {sp.shifted(3).root} {sp.shifted(3).bass}')
    golden('specs.txt', '\n'.join(lines) + '\n')


def test_voicing_table(golden):
    lines = []
    for root in range(12):
        for s in SUFFIXES:
            for capo in (0, 2):
                v = CH.find_voicing(CH.make_spec(root, root, s), capo)
                lines.append(f'{root} {s!r} {capo}: {fmt(v)}')
    for root, bass in [(0, 7), (5, 9), (7, 11), (2, 6), (0, 4), (9, 0)]:
        lines.append(f'{root}/{bass}: {fmt(CH.find_voicing(CH.make_spec(root, bass, "")))}')
    lines.append('small neck: ' + fmt(CH.find_voicing(CH.make_spec(5, 5, ''), 0, 5)))
    lines.append('absolute: ' + str(CH.absolute_frets((-1, 0, 2, 3, 1, 0), 3)))
    sets = {'easy': [(0, ''), (7, ''), (9, 'm')], 'sharp': [(6, ''), (11, ''), (1, 'm'), (8, 'm')],
            'flat': [(3, ''), (8, ''), (10, 'm'), (1, '')], 'fsharp': [(6, 'm'), (9, ''), (1, 'm'), (4, '')]}
    for k, v in sets.items():
        capo, costs = CH.best_capo([(CH.make_spec(r, r, s), 3.0) for r, s in v])
        lines.append(f'{k}: {capo} {[round(c, 4) for c in costs]}')
        lines.append(f'{k} chord_cost: {[round(CH.chord_cost(CH.make_spec(r, r, s), 1), 4) for r, s in v]}')
    lines.append('bias: ' + str(CH.best_capo([(CH.make_spec(6, 6, ''), 1.0)], 5, 0.0)[0]))
    golden('voicings.txt', '\n'.join(lines) + '\n')


def dump_events(song):
    out = [f'length={song.length} pickup={song.pickup} first_ts={song.first_ts} repeat={song.has_repeat} '
           f'verses={song.n_verses} lines={song.lines}']
    for m in song.measures:
        out.append(f'M {m.vidx} {m.orig} {m.start} {m.length} {m.ts} {m.key} {m.sys_start} {m.pass_no} {m.end}')
    for name in ('rh_events', 'lh_events'):
        for e in getattr(song, name):
            out.append(f'{name[:2]} {e.start} {e.end} {e.pitches} {e.staff} {e.voice} {e.measure} '
                       f'{sorted(e.lyrics.items())}')
    for c in song.chords:
        out.append(f'C {c.start} {c.root} {c.bass} {c.suffix!r} {c.name!r}')
    return '\n'.join(out) + '\n'


def test_song_model_tables(golden, song, pickup_song, repeat_song, short_pickup_song):
    golden('song_plain.txt', dump_events(song))
    golden('song_pickup.txt', dump_events(pickup_song))
    golden('song_repeat.txt', dump_events(repeat_song))
    golden('song_short_pickup.txt', dump_events(short_pickup_song))


def dump_part(p):
    out = [f'{p.name} strings={p.strings} capo={p.capo} info={sorted(p.info.items())}']
    out += [f'N {n.start} {n.end} {n.midi} {n.string} {n.fret}' for n in p.notes]
    out += [f'S {s.start} {s.end} {s.chord} {s.region}' for s in p.strums]
    out += [f'T {t.name!r} {t.frets} {t.fingers} {t.barre}' for t in p.templates]
    out += [f'R {a} {b} {c}' for a, b, c in p.regions]
    return '\n'.join(out) + '\n'


def test_arrangement_tables(golden, song, short_pickup_song):
    parts = [AR.build_lead(song), AR.build_bass(song), AR.build_rhythm(song, False), AR.build_rhythm(song, True)]
    golden('parts_plain.txt', ''.join(dump_part(p) for p in parts))
    golden('parts_short_pickup.txt',
           dump_part(AR.build_lead(short_pickup_song)) + dump_part(AR.build_bass(short_pickup_song)))
    lines = [str(AR.beat_times(song)[:6]), str(AR.beat_times(short_pickup_song))]
    for simple in (False, True):
        lines += [f'{s} {e} {sp.root} {sp.bass} {n}' for s, e, sp, n in AR.chord_timeline(song, simple)]
    lines += [f'{s} {e} {t!r}' for s, e, t in AR.vocals_for_verse(song, 1)]
    lines += [f'{s} {e} {t!r}' for s, e, t in AR.vocals_for_verse(song, 2)]
    lines += [str(AR.melody_events(song)[:5]), AR.rs_text('Hűség „x” – ’y’ … ő Ű 日')]
    golden('arrange_misc.txt', '\n'.join(lines) + '\n')


def clean(xml):
    return re.sub(r'<lastConversionDateTime>.*?</lastConversionDateTime>', '<lastConversionDateTime/>', xml)


def test_rocksmith_xml_tables(golden, song, short_pickup_song):
    for tag, sg, kinds, muted in (('plain', song, ('verse', 'verse'), ()),
                                  ('structure', song, ('intro', 'verse', 'interlude', 'verse'), (0,)),
                                  ('pickup', short_pickup_song, ('verse', 'verse'), ())):
        plan = make_plan(sg, kinds=kinds, muted=muted)
        tl = rsxml.Timeline(sg, plan)
        golden(f'xml_{tag}_timeline.txt', f'shift={tl.shift:.4f} len={tl.audio_len:.4f}\n' +
               '\n'.join(f'{b["pos"]} {b["len"]} {b["ts"]}' for b in tl.bars) + '\n' +
               '\n'.join(f'{t:.4f} {m}' for t, m in tl.ebeats()) + '\n' + str(tl.beat_positions()) + '\n')
        for key, part, path, rep, bonus in (('lead', AR.build_lead(sg), 'lead', 1, 0),
                                            ('bass', AR.build_bass(sg), 'bass', 1, 0),
                                            ('rhythm', AR.build_rhythm(sg, False), 'rhythm', 1, 0),
                                            ('simple', AR.build_rhythm(sg, True), 'rhythm', 0, 1)):
            xml = rsxml.instrument_xml(part, tl, sg, 7, 'Próba & "dal"', key.capitalize(), path, rep, bonus,
                                      ('Próba', 'Próba & "könyv"'))
            golden(f'xml_{tag}_{key}.xml', clean(xml))
        items = [(0.0, 1.0, 'la'), (1.0, 3.0, 's ne-'), (3.0, 3.0, 'a b c'), (4.0, 5.0, 'x & "y" <z>')]
        golden(f'xml_{tag}_vocals.xml', rsxml.vocals_xml(items, tl)[0])
        names, pits, secs = rsxml._structure(tl, sg)
        golden(f'xml_{tag}_structure.txt', f'{names}\n{pits}\n{secs}\n')
    golden('anchors.txt', str(rsxml._anchors([(0, 0), (1, 3), (2, 5), (3, 2), (4, 9), (5, 7), (6, -1), (7, 1),
                                              (8, 12), (9, 2)])))


# --------------------------------------------------------------------------- the colour-package layout
# These pin the current four packages (blue, green, yellow, red) exactly: the refactor that moves the layout into a
# configuration file must keep every one of these outputs.

ALL_BASSES = {'bass': ('main', False), 'bass_high': ('bonus', False), 'bass_chords_low': ('main', False),
              'bass_chords': ('bonus', False), 'bass_melody': ('main', False), 'bass_melody_chords': ('bonus', False),
              'bass_walk': ('main', False), 'bass_dropd': ('bonus', True)}
BASS_SETS = {'all': list(ALL_BASSES), 'blue only': ['bass', 'bass_high'], 'one': ['bass'],
             'no blue': ['bass_melody', 'bass_walk'], 'dropd only': ['bass_dropd'], 'none': [],
             'unordered': ['bass_dropd', 'bass_chords', 'bass_high', 'bass_melody_chords']}


def _project_folder(root, keys):
    """A synthetic song folder 007 as sjj_rs.py leaves it: the lead XML header, the audio, a report with the bass
    variants `keys` (slot and drop D of ALL_BASSES) besides the lead and the four rhythms."""
    d = root / '007'
    d.mkdir(parents=True)
    (d / '007_lead.xml').write_text('<song><title>007 - Próba dal</title><artistName>Énekeskönyv próba</artistName>'
                                    '<albumName>Énekeskönyv próba kiadás</albumName><albumYear>2016</albumYear></song>',
                                    encoding='utf-8')
    (d / '007.ogg').write_bytes(b'x')
    parts = {k: {} for k in ('lead', 'rhythm', 'rhythm_simple', 'rhythm_power', 'rhythm_finger')}
    parts.update({k: {'slot': ALL_BASSES[k][0], 'drop_d': ALL_BASSES[k][1]} for k in keys})
    report = {'rocksmith_shift_s': 7.5, 'timing': {'verse_spans': [[1.5, 20.0]]}, 'parts': parts}
    (d / '007_report.json').write_text(json.dumps(report), encoding='utf-8')
    return d


def test_package_projects(golden, tmp_path, monkeypatch):
    import make_projects as MP
    monkeypatch.setattr(MP.audio, 'duration', lambda p: 123.456)
    monkeypatch.setattr(MP, 'make_preview', lambda ogg, out, start: None)
    for case in ('all', 'blue only'):
        out = []
        for lang in ('H', 'E', 'X'):
            d = _project_folder(tmp_path / case / lang, BASS_SETS[case])
            MP.make_project(d, lang)
            for p in sorted(d.rglob('*.rs2dlc')):
                out.append(f'=== {lang} {p.relative_to(d).as_posix()}\n' + p.read_text(encoding='utf-8'))
        golden(f'packages_{case.replace(" ", "_")}.txt', '\n'.join(out) + '\n')


def _psarc_folder(cfg, lang):
    from sjjrs import config
    return config.gen_dir(cfg) / 'dlc' / lang


def test_package_tables(golden, tmp_path, monkeypatch):
    import sjj_rs
    from sjjgui import songs
    lines = [f'colour_basses {name}: {package_basses(keys)}' for name, keys in BASS_SETS.items()]
    from sjjrs import packages as PK
    from sjjrs import variants as VR
    cfg = PK.default()
    packages = {p['id']: p for p in cfg['packages']}
    lines += [f'vocals_file {c}: {AR.vocals_file(7, p["folder"])}' for c, p in packages.items()]
    others = [k for k, v in VR.VARIANTS.items() if v.instrument != 'bass']
    for lang in ('H', 'E', 'X'):
        for name in ('all', 'blue only'):
            for c, slots in PK.resolve(cfg, [*BASS_SETS[name], *others]).items():
                lines.append(f'intro_lines {lang} {name} {c}: {AR.intro_lines(packages[c], slots, lang)}')
    lines += [f'cover {c}: {PK.cover_colours(p)}' for c, p in packages.items()]
    made = []
    monkeypatch.setattr(sjj_rs, 'make_cover',
                        lambda path, n, title, package, slots: made.append((path.name, package['id'])))
    sjj_rs._write_covers(tmp_path, 7, 'Dal', [(p, {}) for p in packages.values()])
    lines.append(f'cover files: {made}')
    for name in ('all', 'blue only', 'none'):
        for c, _name, _square in songs.package_columns(cfg):
            lines.append(f'popup {name} {c}: {songs.package_popup_lines(7, "Dal", c, BASS_SETS[name])}')
    lines.append(f'squares: { {c: square for c, _name, square in songs.package_columns(cfg)} }')
    cfg = {'data_dir': str(tmp_path / 'data'), 'rocksmith': {}}
    for lang, green, yellow in (('H', 'akkordos', 'szolo'), ('E', 'chords', 'solo'), ('X', 'Akkorde', 'Solo')):
        dlc = _psarc_folder(cfg, lang)
        dlc.mkdir(parents=True)
        for n, names in ((1, ('', f'-{green}', f'-{yellow}', '-drop-D')), (2, (f'-{yellow}',)), (3, ('', '-drop-D'))):
            for s in names:
                (dlc / f'Enekeskonyv_{n:03d}---Dal{s}_v1_p.psarc').write_bytes(b'x')
        lines += [f'package_colours {lang} {n}: {songs.package_colours(cfg, lang, n, PK.default())}' for n in (1, 2, 3, 4)]
    golden('package_tables.txt', '\n'.join(lines) + '\n')
