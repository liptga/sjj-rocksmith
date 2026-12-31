"""The five bass arrangements: octave shifts, drop D, double stops, slots and the two packages."""
import copy
import json
import re
import xml.etree.ElementTree as ET
from fractions import Fraction as Fr

import numpy as np
import pytest

import check_rs
import make_projects as MP
import score2bass as S2B
from conftest import default_rhythms, default_slots, make_plan
from sjjrs import arrange as AR
from sjjrs import audio as AU
from sjjrs import packages as PK
from sjjrs import rsxml
from sjjrs import stembass as SB
from sjjrs.score import Chord, SongScore
from test_lead_sheet_song import write_lead
from test_make_projects import folder  # noqa: F401  (a song folder with a report, an ogg and a lead file)
from test_mutation_arrange2 import Ch, ChordSong


class Ev:
    def __init__(self, s, e, *pitches):
        self.start, self.end, self.pitches = Fr(s), Fr(e), tuple(pitches)
        self.slur_lh = False


class Stub:
    def __init__(self, *lh, rh=()):
        self.lh_events = list(lh)
        self.rh_events = list(rh)
        self.chords = []
        self.is_lead_sheet = False
        self.lines = []
        self.measures = [type('Measure', (), {'ts': (4, 4), 'start': Fr(0), 'length': Fr(4), 'end': Fr(4), 'vidx': 1, 'key': 0})]
        self.length = Fr(16)

    def _melody_onsets(self):             # no slurs, melismas or fermatas (bass_melody_expr)
        return []

    def measure_at(self, _t):
        return type('Measure', (), {'ts': (4, 4), 'start': Fr(0), 'length': Fr(4), 'vidx': 1, 'key': 0})


def midis(part):
    return [n.midi for n in part.notes]


def test_low_variant_shifts_an_octave_and_folds_what_is_left():
    part = AR.build_bass(Stub(Ev(0, 1, 45), Ev(1, 2, 73), Ev(2, 3, 36)))
    # 45 - 12 = 33 fits; 73 - 12 = 61 is above fret 17 of the G string: down an octave; 36 - 12 = 24 is below the low E: up
    assert midis(part) == [33, 49, 36]
    assert part.info['octave_shift'] == -12
    assert part.info['folded'] == 2
    assert part.info['events'] == 3


def test_high_variant_is_as_written_and_only_moves_what_does_not_fit():
    part = AR.build_bass(Stub(Ev(0, 1, 45), Ev(1, 2, 26)), variant='bass_high')
    assert midis(part) == [45, 38]
    assert part.info['octave_shift'] == 0
    assert part.info['folded'] == 1


def test_drop_d_plays_the_low_d_on_the_open_low_string():
    part = AR.build_bass(Stub(Ev(0, 1, 38)), variant='bass_dropd')
    assert part.tuning == [-2, 0, 0, 0, 0, 0]
    assert part.open == [26, 33, 38, 43]
    n = part.notes[0]
    assert (n.midi, n.string, n.fret) == (26, 0, 0)
    assert part.info['folded'] == 0
    assert part.info['drop_d']
    assert AR.build_bass(Stub(Ev(0, 1, 38))).info['folded'] == 1          # the same note is folded in standard tuning


def test_wants_drop_d_needs_a_few_saved_notes():
    assert AR.wants_drop_d(Stub(Ev(0, 1, 38), Ev(1, 2, 38)))
    assert not AR.wants_drop_d(Stub(Ev(0, 1, 38), Ev(1, 2, 45)))          # one saved note is not worth the retuning
    assert not AR.wants_drop_d(Stub(Ev(0, 1, 45)))
    assert AR.folded_count(Stub(Ev(0, 1, 38), Ev(1, 2, 37)), -12, False) == 2
    assert AR.folded_count(Stub(Ev(0, 1, 38), Ev(1, 2, 37)), -12, True) == 1


def test_double_stop_shape_is_playable_or_none():
    tuning = AR.bass_open()
    shape = AR.double_stop_shape([40, 47, 52], tuning, 17)                 # E2 B2 E3
    assert shape is not None
    assert len(shape) == 3
    assert [tuning[s - 1] + f for s, f in shape] == [40, 47, 52]
    assert [s for s, _ in shape] == sorted((s for s, _ in shape), reverse=True)      # higher pitch, higher string
    frets = [f for _, f in shape if f > 0]
    assert max(frets) - min(frets) <= AR.CHORD_MAX_SPAN
    assert AR.double_stop_shape([28, 70], tuning, 17) is None             # 70 is out of reach
    assert AR.double_stop_shape([28, 43], tuning, 17) is not None
    assert AR.double_stop_shape([28, 47], tuning, 2) is None              # nothing within the first two frets


def test_chord_variant_plays_fifths_and_octaves_together():
    part = AR.build_bass(Stub(Ev(0, 2, 36, 43, 48, 40), Ev(2, 4, 38)), variant='bass_chords')
    assert len(part.strums) == 1
    assert len(part.notes) == 1
    assert part.info['chords'] == 1
    t = part.templates[part.strums[0].chord]
    played = [part.open[s] + f for s, f in enumerate(t.frets[:4]) if f >= 0]
    assert played == [36, 43, 48]                                          # the third (40) is not a fifth / octave
    assert t.frets[4:] == (-1, -1)
    assert part.regions == [(Fr(0), Fr(2), 0)]


def test_chord_variant_moves_the_group_and_drops_what_does_not_fit():
    part = AR.build_bass(Stub(Ev(0, 2, 24, 31, 36)), variant='bass_chords')        # 24 is below the low E: the group goes up
    played = sorted(part.open[s] + f for s, f in enumerate(part.templates[0].frets[:4]) if f >= 0)
    assert played == [36, 43, 48]
    top = AR.build_bass(Stub(Ev(0, 2, 45, 52, 57), Ev(2, 3, 50, 62)), variant='bass_chords')   # 62 is above fret 17: no chord
    assert len(top.strums) == 1
    assert len(top.notes) == 1
    assert top.notes[0].midi == 50


def test_chord_variant_falls_back_to_a_single_note():
    part = AR.build_bass(Stub(Ev(0, 1, 28, 59)), variant='bass_chords')   # 28 and 59 are no fifth or octave
    assert part.strums == []
    assert midis(part) == [28]


def test_bass_parts_keys_and_slots():
    song = Stub(Ev(0, 2, 45, 52), Ev(2, 4, 47), Ev(4, 6, 50), Ev(6, 8, 52), Ev(8, 10, 54), Ev(10, 12, 55),
                Ev(12, 14, 38), Ev(14, 16, 38), rh=[Ev(0, 2, 72), Ev(2, 4, 74)])
    parts = AR.bass_parts(song)
    assert list(parts) == ['bass', 'bass_high', 'bass_chords_low', 'bass_chords', 'bass_melody', 'bass_melody_expr',
                           'bass_dropd', 'bass_expr', 'bass_high_expr']
    assert [(p.info['colour'], p.info['slot']) for p in parts.values()] == [
        ('blue', 'main'), ('blue', 'bonus'), ('green', 'main'), ('green', 'bonus'), ('yellow', 'main'),
        ('yellow', 'bonus'), ('red', 'main'), ('purple', 'bonus'), ('white', 'main')]   # yellow's reserve moves up;
        # red has no walking bass here; purple's main is yellow's bonus, white's bass_arp is not made


def test_bass_parts_follow_the_package_configuration():
    song = Stub(Ev(0, 2, 45, 52), Ev(2, 4, 47), Ev(4, 6, 50), Ev(6, 8, 52), Ev(8, 10, 54), Ev(10, 12, 55),
                Ev(12, 14, 38), Ev(14, 16, 38), rh=[Ev(0, 2, 72), Ev(2, 4, 74)])
    cfg = PK.default()
    blue, green = cfg['packages'][:2]
    slot = lambda *keys: [PK.entry(k) for k in keys]                                # noqa: E731
    cfg['packages'] = [dict(green, bass=slot('bass_walk', 'bass_dropd', 'bass_high', 'bass')),   # walk: not made, moves up
                       dict(blue, bass=slot('bass_high', 'bass', 'bass_melody'))]     # high: green's bonus already
    parts = AR.bass_parts(song, cfg=cfg)
    assert list(parts)[:3] == ['bass_dropd', 'bass_high', 'bass']
    assert [(parts[k].info['colour'], parts[k].info['slot']) for k in list(parts)[:3]] == [
        ('green', 'main'), ('green', 'bonus'), ('blue', 'bonus')]
    rest = list(parts)[3:]                  # blue's reserve: built, no slot; a variant no package lists is not built
    assert rest == ['bass_melody']
    assert not any('slot' in parts[k].info or 'colour' in parts[k].info for k in rest)


def test_bass_parts_without_double_stops_and_drop_d():
    parts = AR.bass_parts(Stub(Ev(0, 1, 45), Ev(1, 2, 47), rh=[Ev(0, 1, 72)]))
    assert list(parts) == ['bass', 'bass_high', 'bass_melody', 'bass_melody_expr', 'bass_expr',
                           'bass_high_expr']


def test_a_low_variant_with_many_folded_notes_is_left_out():
    song = Stub(*[Ev(i, i + 1, 36 + i % 2 * 12, 43 + i % 2 * 12) for i in range(10)])    # most notes fall below the low E
    parts = AR.bass_parts(song)
    assert 'bass' not in parts
    assert 'bass_chords_low' not in parts
    assert parts['bass_high'].info['slot'] == 'main'
    assert parts['bass_chords'].info['slot'] == 'main'
    assert parts['bass_high'].info['colour'] == 'blue'
    assert parts['bass_chords'].info['colour'] == 'green'


def test_the_xml_has_the_tuning_chords_and_properties(song):
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_bass(Stub(Ev(0, 2, 38, 45), Ev(2, 4, 38)), variant='bass_dropd')
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Bass', 'bass', 0, 0)
    assert '<tuning string0="-2" string1="0"' in text
    props = re.search(r'<arrangementProperties ([^/]*)/>', text).group(1)
    assert 'standardTuning="0"' in props
    assert 'dropDPower="1"' in props
    assert 'doubleStops="0"' in props
    chords = AR.build_bass(Stub(Ev(0, 4, 33, 40, 45), Ev(4, 8, 38)), variant='bass_chords')
    text = rsxml.instrument_xml(chords, tl, song, 1, 'Dal', 'Bass', 'bass', 1, 0)
    props = re.search(r'<arrangementProperties ([^/]*)/>', text).group(1)
    assert 'doubleStops="1"' in props
    assert 'fifthsAndOctaves="1"' in props
    assert 'standardTuning="1"' in props
    root = ET.fromstring(text)
    cn = root.findall('levels/level/chords/chord/chordNote')
    n_chords = len(root.findall('levels/level/chords/chord'))                # one per segment of the plan
    assert n_chords >= 1
    assert len(cn) == 3 * n_chords
    assert all(float(c.get('sustain')) > 0 for c in cn)
    assert len(root.findall('levels/level/handShapes/handShape')) == n_chords
    assert root.find('chordTemplates/chordTemplate').get('fret4') == '-1'


def test_check_rs_accepts_the_bass_variants(song, tmp_path):
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_bass(Stub(Ev(0, 2, 33, 45), Ev(2, 4, 38)), variant='bass_chords_low')
    p = tmp_path / '001_bass_chords_low.xml'
    p.write_text(rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Bass', 'bass'), encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_check_rs_accepts_the_expressive_walking_bass(song, tmp_path):
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_bass(song, variant='bass_walk_expr')
    assert any(n.legato for n in part.notes)
    assert any(n.slide for n in part.notes)
    p = tmp_path / '001_bass_walk_expr.xml'
    p.write_text(rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Bass', 'bass'), encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_synth_part_sounds_the_double_stops(song):
    tl = rsxml.Timeline(song, make_plan(song, spq=0.5))
    chords = AR.build_bass(Stub(Ev(0, 2, 33, 45)), variant='bass_chords')
    assert chords.notes == []
    assert len(chords.strums) == 1
    out = AU.synth_part(chords, tl, 22050)
    t0 = float(tl.plan.time_at(0))
    assert np.abs(out[int((t0 + 0.02) * 22050):int((t0 + 0.3) * 22050)]).max() > 0.01


# --------------------------------------------------------------------------------------------- projects

def write_report(d, parts):
    rep = json.loads((d / '007_report.json').read_text(encoding='utf-8'))
    rep['parts'] = parts
    (d / '007_report.json').write_text(json.dumps(rep), encoding='utf-8')


def bass_entries(proj):
    return [a['Fields'][0] for a in proj['Arrangements'] if a['Fields'][0].get('RouteMask') == MP.ROUTE_BASS]


def arr_files(proj):
    return [a['Fields'][0]['XML'] for a in proj['Arrangements']]


def load_project(path):
    return json.loads(path.read_text(encoding='utf-8'))


def test_blue_is_the_song_with_low_and_high_bass(folder):
    write_report(folder, {'lead': {}, 'bass': {'slot': 'main', 'colour': 'blue'},
                          'bass_high': {'slot': 'bonus', 'colour': 'blue'}})
    proj = load_project(MP.make_project(folder, 'H'))
    assert proj['DLCKey'] == 'sjjh007'
    assert proj['AlbumArtFile'] == '007_cover.png'
    assert [(b['XML'], b['Priority']) for b in bass_entries(proj)] == [('007_bass.xml', 0), ('007_bass_high.xml', 2)]
    # six arrangements would be over packages.MAX_ARRANGEMENTS: the lead bonus goes
    assert arr_files(proj)[:3] == ['007_lead.xml', '007_rhythm.xml', '007_rhythm_simple.xml']
    assert arr_files(proj)[-1] == '007_vocals.xml'
    both = [('../007_bass.xml', 0), ('../007_bass_high.xml', 2)]
    for colour, key, basses in (('green', 'g', [('../007_bass_high.xml', 0)]),     # its reserve
                                ('yellow', 'y', both),                             # none of its own: blue's basses
                                ('red', 'r', both)):                               # its reserves
        other = load_project(folder / colour / f'007{key}.rs2dlc')
        assert [(b['XML'], b['Priority']) for b in bass_entries(other)] == basses
        assert [f for f in arr_files(other) if '_rhythm' in f] == [f'../007_{k}.xml' for k in default_rhythms(colour)]


def test_every_colour_is_a_complete_song_in_its_own_folder(folder):
    write_report(folder, {'bass': {'slot': 'main', 'colour': 'blue'}, 'bass_chords_low': {'slot': 'main', 'colour': 'green'},
                          'bass_chords': {'slot': 'bonus', 'colour': 'green'}, 'bass_melody': {'slot': 'main', 'colour': 'yellow'},
                          'bass_dropd': {'slot': 'main', 'colour': 'red', 'drop_d': True}})
    MP.make_project(folder, 'H')
    for colour, key, suffix, bass in (('green', 'g', ' [akkordos]', ['bass_chords_low', 'bass_chords']),
                                       ('yellow', 'y', ' [szóló]', ['bass_melody']),
                                       ('red', 'r', ' [drop D]', ['bass_dropd', 'bass'])):   # bass: red's reserve
        rhythms = default_rhythms(colour)
        proj = load_project(folder / colour / f'007{key}.rs2dlc')
        assert proj['DLCKey'] == f'sjjh007{key}'
        assert proj['Title']['Value'].endswith(suffix)
        assert proj['AudioFile']['Path'] == '../007.ogg'
        assert proj['AlbumArtFile'] == f'../007_cover_{colour}.png'
        leads = list(dict.fromkeys(default_slots(colour, 'lead')))[:1 if len(bass) == 2 else 2]   # a variant once
        # (a tone-only second lead is skipped); 2+2+2: the lead bonus goes (cap)
        assert arr_files(proj) == [f'../007_{k}.xml' for k in (*leads, *rhythms, *bass)] + ['../' + AR.vocals_file(7, colour)]
    red = bass_entries(load_project(folder / 'red' / '007r.rs2dlc'))
    assert [(b['Priority'], b['Tuning'][0]) for b in red] == [(0, -2), (2, 0)]
    green = bass_entries(load_project(folder / 'green' / '007g.rs2dlc'))
    assert [b['Priority'] for b in green] == [0, 2]


def test_a_colour_that_loses_its_bass_plays_blue_and_old_folders_are_removed(folder):
    write_report(folder, {'bass': {'slot': 'main', 'colour': 'blue'}, 'bass_melody': {'slot': 'main', 'colour': 'yellow'}})
    MP.make_project(folder, 'H')
    assert arr_files(load_project(folder / 'yellow' / '007y.rs2dlc'))[-2] == '../007_bass_melody.xml'   # before vocals
    for old in ('chords', 'solo'):                                   # folders of an earlier layout
        (folder / old).mkdir()
        (folder / old / 'x.rs2dlc').write_text('{}', encoding='utf-8')
    write_report(folder, {'bass': {'slot': 'main', 'colour': 'blue'}})
    MP.make_project(folder, 'H')
    assert arr_files(load_project(folder / 'yellow' / '007y.rs2dlc'))[-2] == '../007_bass.xml'
    assert not any((folder / c).exists() for c in ('chords', 'solo'))


# --------------------------------------------------------------------------------------------- melody solos

def test_the_melody_solo_sits_as_low_as_it_fits():
    song = Stub(rh=[Ev(0, 1, 72), Ev(1, 2, 79), Ev(2, 3, 76)])
    part = AR.build_bass(song, variant='bass_melody')
    assert part.info['octave_shift'] == -36
    assert part.info['folded'] == 0       # -48 would put the 72 below the low E
    assert midis(part) == [36, 43, 40]


def test_melody_shift_picks_the_lowest_octave_with_the_fewest_misses():
    stops = [[0, 1, [72]], [1, 2, [79]]]
    assert AR.melody_shift(stops, 28, 60) == -36
    assert AR.melody_shift([[0, 1, [30]]], 28, 60) == 0
    assert AR.melody_shift([[0, 1, [30]], [1, 2, [90]]], 28, 60) in (0, -12, -24, -36, -48, -60)     # nothing fits both


def test_melody_solo_keeps_the_melody_and_folds_it_into_range():
    part = AR.build_bass(Stub(rh=[Ev(0, 1, 60), Ev(1, 2, 100)]), variant='bass_melody')
    assert all(28 <= m <= 60 for m in midis(part))
    assert part.info['folded'] == 1


def test_melody_chords_add_the_fifth_or_octave_below_the_melody():
    song = Stub(rh=[Ev(0, 2, 60, 72), Ev(0, 2, 65), Ev(2, 4, 74, 67)])         # 72 over its octave 60; 74 over a fifth 67
    part = AR.build_bass(song, variant='bass_melody_chords')
    assert part.info['chords'] == 2
    assert part.notes == []
    for strum in part.strums:
        t = part.templates[strum.chord]
        played = sorted(part.open[s] + f for s, f in enumerate(t.frets[:4]) if f >= 0)
        assert played[-1] - played[0] in (7, 12)
    plain = AR.build_bass(song, variant='bass_melody')
    assert plain.strums == []
    assert len(plain.notes) == 2


def test_melody_chords_fall_back_to_the_melody_note():
    song = Stub(rh=[Ev(0, 1, 40, 52)])                                           # an octave that cannot be fingered at max fret 0
    part = AR.build_bass(song, max_fret=0, variant='bass_melody_chords')
    assert part.strums == []
    assert len(part.notes) == 1


def test_melody_variants_only_with_chords_when_the_hand_has_them():
    parts = AR.bass_parts(Stub(Ev(0, 1, 45), rh=[Ev(0, 1, 72), Ev(1, 2, 74)]))
    assert 'bass_melody' in parts
    assert 'bass_melody_chords' not in parts
    parts = AR.bass_parts(Stub(Ev(0, 1, 45), rh=[Ev(0, 1, 72, 60), Ev(1, 2, 74)]))
    assert [(parts[k].info['colour'], parts[k].info['slot']) for k in ('bass_melody', 'bass_melody_chords')] == [
        ('yellow', 'main'), ('green', 'main')]          # no chord basses here: green's reserve comes first


def test_the_title_addition_of_a_colour_package_is_in_the_language_of_the_edition(folder):
    write_report(folder, {'bass': {'slot': 'main', 'colour': 'blue'}, 'bass_melody': {'slot': 'main', 'colour': 'yellow'}})
    for lang, suffix in (('E', ' [solo]'), ('X', ' [Solo]'), ('H', ' [szóló]')):
        MP.make_project(folder, lang)
        assert load_project(folder / 'yellow' / '007y.rs2dlc')['Title']['Value'].endswith(suffix)


def test_hymn_bass_is_the_hymn_line_an_octave_down_fretted_by_the_search(song):
    line = AR.hymn_bass(song)
    part = AR.build_bass(song, variant='bass_hymn')
    assert part.name == 'bass_hymn'
    assert part.strings == 4
    assert not part.strums
    assert [(n.start, n.end, n.midi) for n in part.notes] == [(s, e, m - 12) for s, e, m in line]
    assert all(28 <= n.midi <= 42 and part.open[n.string] + n.fret == n.midi for n in part.notes)   # E1-F#2
    frets = S2B.assign_frets([n.midi for n in part.notes], AR.bass_open(), 17, narrow_below=S2B.LONG_SCALE_NARROW_BELOW)
    assert [(4 - st, fr) for st, fr in frets] == [(n.string, n.fret) for n in part.notes]
    assert part.info == {'notes': len(line), 'chords': 0, 'octave_shift': -12, 'folded': 0, 'events': len(line),
                         'drop_d': False, 'highest_fret': max(n.fret for n in part.notes)}


def test_hymn_bass_without_a_line_is_empty(song, monkeypatch):
    monkeypatch.setattr(AR, 'hymn_bass', lambda _song: [])
    part = AR.build_hymn(song)
    assert part.notes == []
    assert part.info['highest_fret'] == 0


def test_hymn_bass_is_made_only_for_lead_sheets(tmp_path, monkeypatch):
    lead = SongScore(write_lead(tmp_path / '152_Egy_sav.musicxml'))
    parts = AR.bass_parts(lead)
    assert (parts['bass_hymn'].info['colour'], parts['bass_hymn'].info['slot']) == ('orange', 'bonus')
    assert parts['bass_hymn'].notes
    assert 'bass_hymn' not in AR.bass_parts(Stub(Ev(0, 1, 45), rh=[Ev(0, 1, 72)]))       # four-part: not even built
    monkeypatch.setattr(AR, 'hymn_bass', lambda _song: [])
    assert 'bass_hymn' not in AR.bass_parts(lead)                                      # nothing to play: left out


def test_check_rs_accepts_the_hymn_bass(song, tmp_path):
    tl = rsxml.Timeline(song, make_plan(song))
    p = tmp_path / '001_bass_hymn.xml'
    p.write_text(rsxml.instrument_xml(AR.build_hymn(song), tl, song, 1, 'Dal', 'Bass', 'bass'), encoding='utf-8')
    assert check_rs.check_instrument(p) == []


# --------------------------------------------------------------------------- bass_stem

def seg(a, b, pos, muted=False):
    return type('Seg', (), {'a': Fr(a), 'b': Fr(b), 'pos': pos, 'muted': muted})


def pt(beat, half, onset, midi=None):
    return {'beat': beat, 'half': half, 'onset': onset, 'midi': midi}


def spec(*tones):
    return type('Spec', (), {'tones': frozenset(tones)})


def g(onset, pc=None, half=0):
    return {'onset': onset, 'pc': pc, 'half': half}


def test_virtual_grid_takes_the_median_of_the_verses_and_skips_muted_segments():
    beats = [(Fr(0), Fr(1)), (Fr(1), Fr(1))]
    segments = [seg(0, 2, 0.0, muted=True), seg(0, 2, 2.0), seg(0, 2, 4.0), seg(0, 2, 6.0)]
    points = [pt(0, 0, 9.0, 40.2), pt(1, 0, 9.0)]                              # the muted intro: never read
    points += [pt(2, 0, 0.8, 40.2), pt(4, 0, 0.1, 52.0), pt(6, 0, 0.6, 41.0),    # beat 0 in three verses
               pt(2, 1, 0.2), pt(4, 1, 0.4), pt(6, 1, 0.9),                     # the half beat after it
               pt(3, 0, 0.5)]                                                    # beat 1 only in the first verse
    grid = SB.virtual_grid(beats, segments, [float(k) for k in range(8)], points)
    assert grid == {Fr(0): g(0.6, 4), Fr(1, 2): g(0.4, None, 1), Fr(1): g(0.5)}   # E twice (once an octave up), F once


def test_virtual_grid_ties_of_the_pitch_class_go_to_the_lower_one():
    points = [pt(0, 0, 1.0, 45.0), pt(1, 0, 0.0, 43.0)]
    grid = SB.virtual_grid([(Fr(0), Fr(1))], [seg(0, 1, 0.0), seg(0, 1, 1.0)], [0.0, 1.0], points)
    assert grid == {Fr(0): g(0.5, 7)}


def test_played_snap_and_near():
    assert SB.played(g(0.3))
    assert not SB.played(g(0.29))
    assert SB.played(g(0.5, half=1))
    assert not SB.played(g(0.4, half=1))        # a half beat must stand out more
    assert SB.snap(4, {0, 4, 7}) == 4
    assert SB.snap(5, {0, 4, 7}) is None
    assert SB.snap(5, {0, 4, 7}, 1) == 4
    assert SB.snap(2, {0, 4, 7}, 6) == 0        # a tie goes to the lower tone
    assert SB.snap(11, {0, 4, 7}, 1) == 0
    assert SB.snap(3, set(), 6) is None
    assert SB.near(7, 36) == 31
    assert SB.near(0, 36) == 36
    assert SB.near(6, 36) == 30
    assert SB.near(5, 36) == 41


def test_line_takes_the_stem_rhythm_per_bar_and_the_source_pitches():
    source = [(Fr(0), Fr(4), 36), (Fr(4), Fr(6), 43), (Fr(6), Fr(7), 45), (Fr(9), Fr(12), 41)]   # a rest 7-9
    chords = [(Fr(0), Fr(2), spec(0, 4, 7)), (Fr(2), Fr(8), spec(7, 11, 2)), (Fr(8), Fr(12), spec(5, 9, 0))]
    grid = {Fr(0): g(0.9), Fr(1): g(0.4, 7), Fr(3, 2): g(0.6, 5, 1), Fr(3): g(0.2), Fr(5, 2): g(0.4, 7, 1),
            Fr(10): g(0.4, 1), Fr(11): g(0.8)}
    notes, info = SB.line(source, chords, grid, [(Fr(0), Fr(4)), (Fr(4), Fr(8)), (Fr(8), Fr(12))])
    assert notes == [(Fr(0), Fr(1), 36),             # a source onset keeps its pitch
                     (Fr(1), Fr(3, 2), 31),          # the stem's G, a C tone, in the octave nearest the held C
                     (Fr(3, 2), Fr(2), 40),          # the stem's F snaps to the E of C
                     (Fr(2), Fr(4), 35),             # the chord change (no stem point there): the held C snaps to B
                     (Fr(4), Fr(6), 43),             # bar 2: no stem onset, the source's own onsets
                     (Fr(6), Fr(7), 45),             # ... up to the rest; 8 (a chord change in the rest) is silent
                     (Fr(10), Fr(11), 36),           # bar 3: the stem rhythm (not 9); its C# snaps to C
                     (Fr(11), Fr(12), 41)]           # no stem pitch: the held F is a chord tone
    assert info == {'stem_bars': 2, 'fallback_bars': 1, 'stem_pitches': 3}


def every_beat(song, onset=0.9):
    return {q: g(onset) for q, _ in AR.stem_beats(song)}


def test_bass_stem_plays_on_every_played_beat_with_chord_tones(song, monkeypatch):
    monkeypatch.setattr(song, 'stem_grid', every_beat(song))
    source, folded, _ = AR.stem_source(song, 28, 60)
    part = AR.build_bass(song, variant='bass_stem')
    assert part.name == 'bass_stem'
    assert part.strings == 4
    assert not part.strums
    assert folded == part.info['folded']
    starts = {s for s, _, _ in source}
    chords = [(s, e, sp) for s, e, sp, _ in AR.chord_timeline(song, False)]
    for n in part.notes:
        sp = next((sp for s, e, sp in chords if s <= n.start < e), None)
        assert n.start in song.stem_grid or n.start in starts
        assert n.start in starts or sp is None or n.midi % 12 in sp.tones
        assert part.open[n.string] + n.fret == n.midi
        assert 28 <= n.midi <= 60
    assert len(part.notes) >= len(starts)
    assert part.info['stem_bars'] == len(song.measures)
    assert part.info['fallback_bars'] == 0
    assert part.info['events'] == len(source)
    assert part.info['octave_shift'] == -12


def test_bass_stem_without_played_points_is_the_source_line(song, monkeypatch):
    monkeypatch.setattr(song, 'stem_grid', every_beat(song, 0.0))
    source, _, _ = AR.stem_source(song, 28, 60)
    part = AR.build_stem(song)
    assert part.info['fallback_bars'] == len(song.measures)
    assert part.info['stem_pitches'] == 0
    assert [n.start for n in part.notes] == sorted({s for s, _, _ in source} | {
        s for s, e, _, _ in AR.chord_timeline(song, False) if any(a <= s < b for a, b, _ in source)})


def test_stem_source_of_a_lead_sheet_is_the_hymn_bass(tmp_path):
    lead = SongScore(write_lead(tmp_path / '152_Egy_sav.musicxml'))
    source, folded, origin = AR.stem_source(lead, 28, 45)
    assert origin == 'hymn'
    assert source == [(s, e, m - 12) for s, e, m in AR.hymn_bass(lead)]
    assert folded == 0


def test_stem_source_folds_the_printed_bass_into_the_instrument():
    source, folded, origin = AR.stem_source(Stub(Ev(0, 1, 38), Ev(1, 2, 50), Ev(2, 3, 50), Ev(3, 4, 50)), 28, 45)   # D2 -> D1 below E1: up
    assert source == [(Fr(0), Fr(1), 38), (Fr(1), Fr(2), 38), (Fr(2), Fr(3), 38), (Fr(3), Fr(4), 38)]
    assert folded == 1
    assert origin == 'printed'                                  # 1 of 4 is within LOW_MAX_FOLD: the printed bass stays


def lower_bass(song, monkeypatch, by):
    low = []
    for e in song.lh_events:
        c = copy.copy(e)
        c.pitches = tuple(p - by for p in e.pitches)
        low.append(c)
    monkeypatch.setattr(song, 'lh_events', low)


def test_stem_source_takes_the_hymn_bass_where_the_printed_bass_folds_too_often(song, monkeypatch):
    lower_bass(song, monkeypatch, 24)                    # two octaves down: far below the low E even after -12
    source, folded, origin = AR.stem_source(song, 28, 45)
    assert origin == 'hymn'
    assert source == [(s, e, m - 12) for s, e, m in AR.hymn_bass(song)]
    assert folded == 0
    assert all(28 <= m <= 45 for *_, m in source)


def test_bass_stem_on_a_too_low_printed_bass_is_built_from_the_hymn_bass_and_kept(song, monkeypatch):
    lower_bass(song, monkeypatch, 24)
    monkeypatch.setattr(song, 'stem_grid', every_beat(song))
    assert 'bass' not in AR.bass_parts(song)             # the plain bass folds too much and is dropped ...
    part = AR.bass_parts(song)['bass_stem']             # ... the stem bass is kept
    assert part.info['source'] == 'hymn'
    assert part.info['folded'] == 0
    assert part.notes
    assert all(28 <= n.midi <= 45 + 12 for n in part.notes)


def test_bass_stem_with_a_normal_printed_bass_keeps_the_printed_source(song, monkeypatch):
    monkeypatch.setattr(song, 'stem_grid', every_beat(song))
    assert AR.build_stem(song).info['source'] == 'printed'


def test_bass_stem_is_made_only_with_the_stem(song, monkeypatch):
    assert 'bass_stem' not in AR.bass_parts(song)
    monkeypatch.setattr(song, 'stem_grid', every_beat(song))
    parts = AR.bass_parts(song)
    assert (parts['bass_stem'].info['colour'], parts['bass_stem'].info['slot']) == ('orange', 'main')   # no hymn: moves up
    monkeypatch.setattr(SB, 'line', lambda *a: ([], {}))
    assert 'bass_stem' not in AR.bass_parts(song)                                      # nothing to play: left out


def test_check_rs_accepts_the_stem_bass(song, tmp_path, monkeypatch):
    monkeypatch.setattr(song, 'stem_grid', {**every_beat(song), **{q + pl / 2: g(0.9, 2, 1) for q, pl in
                                                                   AR.stem_beats(song)}})
    tl = rsxml.Timeline(song, make_plan(song))
    p = tmp_path / '001_bass_stem.xml'
    p.write_text(rsxml.instrument_xml(AR.build_stem(song), tl, song, 1, 'Dal', 'Bass', 'bass'), encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_sjj_rs_reads_the_stem_on_the_tapped_grid(song, monkeypatch):
    import bass_stem
    import sjj_rs
    plan = make_plan(song)
    tl = rsxml.Timeline(song, plan)
    seen = []
    monkeypatch.setattr(bass_stem, 'song_beats', lambda folder, lang, n, times: seen.append((lang, n, times)))
    assert sjj_rs.stem_grid(song, plan, tl, 'mp3', 1) is None
    assert seen == [('H', 1, [t - tl.shift for t, _ in tl.ebeats()])]
    k0 = tl.beat_positions().index(plan.segments[0].pos)                        # the first beat of verse 1
    monkeypatch.setattr(bass_stem, 'song_beats', lambda *a: [pt(k0, 0, 0.7, 40.0)])
    assert sjj_rs.stem_grid(song, plan, tl, 'mp3', 1) == {song.measures[0].start: g(0.7, 4)}


def test_hymn_bass_builds_on_a_four_part_song():
    song = Stub(Ev(0, 2, 45, 52), Ev(2, 4, 47), Ev(4, 6, 50), Ev(6, 8, 52), rh=[Ev(0, 2, 72), Ev(2, 4, 74)])
    song.chords = [Chord(Fr(0), 0, 0, '', 'C'), Chord(Fr(4), 7, 7, '', 'G')]
    part = AR.build_hymn(song)
    assert part.notes
    assert all(28 <= n.midi <= 42 for n in part.notes)  # E1-F#2, the hymn bass's sounding range


# ---------------------------------------------------------------- the fills of the walking bass (walk_fill_events)


class KeySong(ChordSong):
    """A ChordSong whose measures carry a key signature (sharps > 0) and that has printed sections."""
    section_words = ()

    def __init__(self, chords, bars=2, ts=(4, 4), key=1):
        super().__init__(chords, bars, ts)
        for m in self.measures:
            m.key = key


def plain(events):
    return [(s, e, m) for s, e, m, k in events if k == 'beat']


def walk_notes(song):
    return [(n.start, n.end, n.midi) for n in AR.build_walk(song).notes]


def no_sections(monkeypatch, *qs):
    monkeypatch.setattr(AR.SEC, 'score_sections', lambda _song: [(Fr(0), 'verse')] + [(Fr(q), 'chorus') for q in qs])


def test_walk_regions_are_the_walking_line():
    song = KeySong([Ch(0, 7), Ch(4, 2), Ch(8, 4), Ch(12, 0)], bars=4)
    flat = [(a, b, p) for _s, _e, ps, sps, _ap in AR.walk_regions(song) for (a, b), p in zip(sps, ps)]
    assert flat == walk_notes(song)
    assert [ap for *_, ap in AR.walk_regions(song)] == [True, True, True, False]


def test_an_eighth_pair_replaces_the_approach_note(monkeypatch):
    no_sections(monkeypatch)
    song = KeySong([Ch(0, 7), Ch(4, 2)], bars=2)                        # G major: G | D
    ev = AR.walk_fill_events(song)
    assert ev[:5] == [(0, 1, 31, 'beat'), (1, 2, 38, 'beat'), (2, 3, 31, 'beat'),
                      (3, Fr(7, 2), 36, 'pair'), (Fr(7, 2), 4, 37, 'pair')]   # X = C (in G major) between G1 and C#2
    assert plain(ev) == [n for n in walk_notes(song) if n[0] != 3]


def test_a_section_end_gets_a_triplet_scale_run(monkeypatch):
    no_sections(monkeypatch, 4)
    song = KeySong([Ch(0, 7), Ch(4, 2), Ch(8, 7)], bars=3)
    fills = [x for x in AR.walk_fill_events(song) if x[3] != 'beat']
    assert fills == [(3, Fr(10, 3), 35, 'triplet'), (Fr(10, 3), Fr(11, 3), 36, 'triplet'),
                     (Fr(11, 3), 4, 37, 'triplet')]                    # B C C#: Y and X in the key, then T


def test_the_last_bar_of_a_long_chord_gets_a_triplet(monkeypatch):
    no_sections(monkeypatch)
    song = KeySong([Ch(0, 7), Ch(16, 2)], bars=5)
    fills = [x for x in AR.walk_fill_events(song) if x[3] != 'beat']
    assert [(x[0], x[2], x[3]) for x in fills] == [(15, 35, 'triplet'), (Fr(46, 3), 36, 'triplet'),
                                                   (Fr(47, 3), 37, 'triplet')]


C_MAJOR = {0, 2, 4, 5, 7, 9, 11}


@pytest.mark.parametrize('prev,t,triplet,expected', [
    (36, 40, False, [38, 40]),                    # X: the scale note next to T on the side of P
    (36, 40, True, [36, 38, 40]),                 # Y may land on P, the run starts from it again
    (37, 40, True, [38, 40]),                     # Y = C would pass P (C#): a pair
    (43, 39, False, [40, 39]),                    # from above: X above T
    (36, 37, False, None),                        # |P - T| <= 1
    (38, 40, False, None),                        # X = D is P itself, not between P and T
    (37, 39, False, [38, 39]),
    (30, 37, False, [36, 37]),
    (42, 37, False, [38, 37]),
])
def test_walk_fill_notes(prev, t, triplet, expected):
    assert AR._walk_fill(C_MAJOR, prev, t, triplet) == expected


def test_no_fill_when_no_key_note_is_near():
    assert AR._walk_fill({0}, 30, 40, False) is None                         # nothing within 3 semitones of T
    assert AR._walk_fill({0, 3}, 20, 26, True) == [24 + 12, 26]             # a fill note below the low E moves up;
    #                                                                         no Y within a whole step of X: a pair


ROOTS = [7, 2, 4, 0, 9, 2, 7, 11, 4, 0, 2, 7]                   # a chord change in every bar, G major


@pytest.mark.parametrize('ts', [(4, 4), (3, 4), (2, 4)])
def test_the_fills_keep_the_walking_line_around_them(monkeypatch, ts):
    q = ts[0]
    no_sections(monkeypatch, 6 * q)
    song = KeySong([Ch(i * q, r) for i, r in enumerate(ROOTS)], bars=len(ROOTS), ts=ts)
    ev, walk = AR.walk_fill_events(song), walk_notes(song)
    scale = AR._key_scale(song, 0)
    fill_beats = set()
    for k, (s, e, m, kind) in enumerate(ev):
        assert s < e
        assert k == 0 or ev[k - 1][1] == s  # no overlap, no gap
        assert m >= AR.WALK_LOW
        if kind != 'beat':
            beat = next(n for n in walk if n[0] <= s < n[1])
            assert e <= beat[1]
            assert s - beat[0] in (0, Fr(1, 2), Fr(1, 3), Fr(2, 3))  # inside the approach beat
            assert beat[0] == (s // q + 1) * q - 1                          # the region's last beat, never its first
            fill_beats.add(beat[0])
    assert plain(ev) == [n for n in walk if n[0] not in fill_beats]         # the rest is build_walk's line
    groups = {}
    for s, e, m, kind in ev:
        if kind != 'beat':
            groups.setdefault(s // q, []).append((m, kind))
    bars = sorted(groups)
    assert all(b - a > 1 for a, b in zip(bars, bars[1:]))                   # never two ornament bars in a row
    assert len(bars) >= len(ROOTS) // 3
    assert groups[5][0][1] == 'triplet'                                     # the bar before the section change
    for b, notes in groups.items():
        a = (b + 1) * q - 1
        prev = next(n[2] for n in walk if n[1] == a)                        # the note before the approach beat
        t = next(n[2] for n in walk if n[0] == a)
        assert notes[-1][0] == t                                            # T unchanged
        for m, _k in notes[:-1]:
            assert m % 12 in scale
            assert min(prev, t) <= m <= max(prev, t)
        assert len(notes) == (3 if notes[0][1] == 'triplet' else 2)


def test_every_qualifying_bar_after_a_plain_bar_gets_a_pair(monkeypatch):
    no_sections(monkeypatch)
    song = KeySong([Ch(i * 4, r) for i, r in enumerate([7, 2] * 4)], bars=8)
    bars = sorted({int(s // 4) for s, e, m, k in AR.walk_fill_events(song) if k != 'beat'})
    assert bars == [0, 2, 4, 6]


def test_a_compound_meter_keeps_the_walking_line(monkeypatch):
    no_sections(monkeypatch, 6)
    song = KeySong([Ch(i * 3, r) for i, r in enumerate(ROOTS)], bars=len(ROOTS), ts=(6, 8))
    assert AR.walk_fill_events(song) == [(s, e, m, 'beat') for s, e, m in walk_notes(song)]


def test_a_song_without_chords_has_no_walk_fills():
    assert AR.walk_fill_events(KeySong([], bars=1)) == []


def test_a_song_without_sections_or_key_walks_in_c():
    song = ChordSong([Ch(0, 0), Ch(4, 7)], bars=2)                      # no section words, no key: C major
    assert [x for x in AR.walk_fill_events(song) if x[3] != 'beat'] == [(3, Fr(7, 2), 33, 'pair'),
                                                                       (Fr(7, 2), 4, 32, 'pair')]


# ---------------------------------------------------------------- bass_walk_expr: the walking line with its techniques


def walk_expr(monkeypatch, ts=(4, 4), section=6):
    q = ts[0]
    no_sections(monkeypatch, section * q)
    song = KeySong([Ch(i * q, r) for i, r in enumerate(ROOTS)], bars=len(ROOTS), ts=ts)
    return song, AR.build_walk_expr(song)


def test_walk_expr_plays_the_fill_line_and_bass_walk_outside_the_fills(monkeypatch):
    song, part = walk_expr(monkeypatch)
    ev = AR.walk_fill_events(song)
    assert [(n.start, n.end, n.midi) for n in part.notes] == [x[:3] for x in ev]
    walk = walk_notes(song)
    fill_beats = {n[0] for n in walk if not any(x[0] == n[0] and x[3] == 'beat' for x in ev)}
    assert plain(ev) == [n for n in walk if n[0] not in fill_beats]
    assert part.name == 'bass_walk_expr'
    assert all(AR.bass_open()[3 - n.string] + n.fret == n.midi for n in part.notes)
    kinds = [x[3] for x in ev]
    base = {k: v for k, v in AR.build_walk(song).info.items() if k != 'highest_fret'}
    assert {k: part.info[k] for k in base} == base | {'notes': len(ev), 'events': len(ev)}
    assert part.info['pairs'] == kinds.count('pair') // 2 > 0
    assert part.info['triplets'] == kinds.count('triplet') // 3 == 1
    assert part.info['slurred'] == part.info['pairs'] + 2 * part.info['triplets']
    assert not any(n.vibrato for n in part.notes)


def test_walk_expr_hammers_and_pulls_only_inside_a_fill_on_one_string(monkeypatch):
    song, part = walk_expr(monkeypatch)
    ev = AR.walk_fill_events(song)
    kinds = [x[3] for x in ev]
    hopos = [i for i, n in enumerate(part.notes) if n.legato]
    assert hopos
    assert part.info['legato'] == len(hopos)
    for i in hopos:
        a, b = part.notes[i - 1], part.notes[i]
        assert kinds[i] != 'beat'
        assert kinds[i - 1] == kinds[i]
        assert a.end == b.start
        assert a.string == b.string
        assert 1 <= abs(a.fret - b.fret) <= 4
    assert AR.walk_legato_flags(ev) == [i > 0 and k != 'beat' and kinds[i - 1] == k for i, k in enumerate(kinds)]


def test_walk_expr_slides_a_half_step_into_the_root_on_the_downbeat(monkeypatch):
    song, part = walk_expr(monkeypatch)
    slides = [i for i, n in enumerate(part.notes) if n.slide]
    assert slides
    assert part.info['slides'] == len(slides)
    roots = {Fr(i * 4): AR._walk_pitch(r) for i, r in enumerate(ROOTS)}
    for i in slides:
        a, b = part.notes[i - 1], part.notes[i]
        assert b.start % 4 == 0
        assert roots[b.start] == b.midi  # the root on the downbeat
        assert b.midi - a.midi == 1
        assert a.end == b.start
        assert a.end - a.start <= 1
        assert a.string == b.string
        assert b.fret - a.fret == 1  # one fret up on one string
        assert not b.legato


def test_walk_expr_slides_at_most_one_per_four_bars(monkeypatch):
    no_sections(monkeypatch)
    # every chord a half step above the last: every approach note could slide into the next root
    song = KeySong([Ch(i * 4, (4 + i) % 12) for i in range(16)], bars=16, key=0)
    ev = AR.walk_fill_events(song)
    cands = AR.walk_slide_candidates(song, ev, AR._walk_approach_ends(AR.walk_regions(song)))
    assert len(cands) >= 10
    picked = sorted(AR._walk_slide_pick(song, ev, cands))
    bars = [AR._bar_index(song, ev[i][0]) for i in picked]
    assert len(bars) >= 3
    assert all(b - a >= AR.WALK_SLIDE_MIN_GAP for a, b in zip(bars, bars[1:]))
    part = AR.build_walk_expr(song)
    slid = [int(n.start // 4) for n in part.notes if n.slide]
    assert slid
    assert all(b - a >= AR.WALK_SLIDE_MIN_GAP for a, b in zip(slid, slid[1:]))


def test_walk_slide_candidates_need_an_approach_half_step_up_into_a_downbeat():
    song = KeySong([Ch(0, 7)], bars=2)
    ev = [(0, 1, 31, 'beat'), (1, 2, 30, 'beat'), (2, 3, 31, 'beat'), (3, 4, 32, 'beat'), (4, 5, 33, 'beat')]
    assert AR.walk_slide_candidates(song, ev, {Fr(4)}) == [(4, 'approach')]
    assert AR.walk_slide_candidates(song, ev, {Fr(2)}) == []                # a half step up, but not on a downbeat
    assert AR.walk_slide_candidates(song, ev, set()) == []                  # not an approach note
    down = [(0, 1, 31, 'beat'), (3, 4, 34, 'beat'), (4, 5, 33, 'beat')]
    assert AR.walk_slide_candidates(song, down, {Fr(4)}) == []              # descending
    gap = [(0, 1, 31, 'beat'), (2, 3, 32, 'beat'), (4, 5, 33, 'beat')]
    assert AR.walk_slide_candidates(song, gap, {Fr(3)}) == []               # a gap between the two
    long = [(0, 1, 31, 'beat'), (2, 4, 32, 'beat'), (4, 5, 33, 'beat')]
    assert AR.walk_slide_candidates(song, long, {Fr(4)}) == []              # the approach note lasts two pulses


def test_walk_expr_falls_off_at_the_end_of_the_song(monkeypatch):
    no_sections(monkeypatch)
    song = KeySong([Ch(0, 2), Ch(3, 9), Ch(6, 7)], bars=3, ts=(3, 4))
    song.length = Fr(11)                                    # the last note, G1 (only on the E string, fret 3), lasts three pulses
    part = AR.build_walk_expr(song)
    last = part.notes[-1]
    assert last.end - last.start >= 2
    assert last.fret >= S2B.FALL_OFF_MIN_FRET
    assert last.fall_off
    assert part.info['fall_offs'] == 1
    assert not any(n.fall_off for n in part.notes[:-1])


def test_walk_expr_never_slides_out_of_a_falling_note(monkeypatch):
    song, _part = walk_expr(monkeypatch)
    monkeypatch.setattr(AR, 'fall_off_flags', lambda _s, ev: [True] * len(ev))
    assert not any(n.slide for n in AR.build_walk_expr(song).notes)


def test_walk_expr_in_a_compound_meter_has_no_fills(monkeypatch):
    song, part = walk_expr(monkeypatch, ts=(6, 8))
    assert [(n.start, n.end, n.midi) for n in part.notes] == walk_notes(song)
    assert part.info['pairs'] == part.info['triplets'] == part.info['slurred'] == part.info['legato'] == 0


def test_walk_expr_without_chords_has_no_part():
    song = KeySong([], bars=1)
    part = AR.build_walk_expr(song)
    assert part.notes == []
    assert part.info['highest_fret'] == 0
    assert not AR._keep_bass(song, 17, 'bass_walk_expr', part)


def test_walk_expr_frets_with_the_hand_span_of_the_short_scale_setting(monkeypatch):
    no_sections(monkeypatch)
    song = KeySong([Ch(i * 4, r) for i, r in enumerate(ROOTS)], bars=len(ROOTS))
    seen = []
    real = S2B.assign_frets
    monkeypatch.setattr(S2B, 'assign_frets', lambda *a, **k: seen.append(k.get('narrow_below')) or real(*a, **k))
    for short in (False, True):
        song.bass_short_scale = short
        part = AR.build_walk_expr(song)
        assert part.info['highest_fret'] <= 17
    assert len(seen) == 4
    assert seen[0] == seen[1] != seen[2] == seen[3] == 0


def test_walk_expr_is_dispatched_registered_and_leaves_bass_walk_alone(monkeypatch):
    song, part = walk_expr(monkeypatch)
    built = AR.build_bass(song, variant='bass_walk_expr')
    assert [(n.start, n.midi, n.fret, n.legato, n.slide) for n in built.notes] == \
        [(n.start, n.midi, n.fret, n.legato, n.slide) for n in part.notes]
    walk = AR.build_bass(song, variant='bass_walk')
    assert [(n.start, n.end, n.midi) for n in walk.notes] == walk_notes(song)
    assert not any(n.legato or n.slide or n.fall_off for n in walk.notes)
    keys = list(AR.BASS_VARIANTS)
    assert keys.index('bass_walk_expr') == keys.index('bass_walk') + 1
    v = AR.VR.VARIANTS['bass_walk_expr']
    assert v.tone == 'bass_vintage'
    assert v.sections
    assert v.available(object()) is True
    assert v.intro == {'H': 'Basszus: kvint, vezetőhang, díszített', 'E': 'Bass: fifths, walking line, expressive',
                       'X': 'Bass: Quinte, Laufbass, ausdrucksvoll'}
    assert AR.BASS_VARIANTS['bass_walk_expr'] == (-12, False, False, False)
    assert 'bass_walk_expr' in AR.NOTES_REQUIRED


from old_layout import use_old_layout as _use_old_layout  # noqa: E402


@pytest.fixture(autouse=True)
def _old_package_layout(monkeypatch):
    """These tests were written for the package layout before 2026-12-19 (tests/old_layout.py)."""
    _use_old_layout(monkeypatch)
