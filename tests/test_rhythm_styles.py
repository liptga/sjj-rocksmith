"""The established guitar styles built from the chord symbols: rhythm_travis (Travis
picking), rhythm_roll (banjo rolls), rhythm_carter (the boom-chick with bass runs), rhythm_chug (palm-muted
power chords), rhythm_bossa (bossa nova comping), rhythm_harmonics (natural harmonics) and rhythm_arp_expr (the
arpeggio with fingerstyle ornaments)."""
import bisect
import xml.etree.ElementTree as ET
from dataclasses import replace
from fractions import Fraction as Fr

import pytest

import check_rs
from conftest import build_score, make_plan
from sjjrs import arrange as AR
from sjjrs import audio as AU
from sjjrs import chords as CH
from sjjrs import rsxml
from sjjrs import sections as SEC
from sjjrs import variants as VR
from sjjrs.score import SongScore, bar_length, pulse_length


def make_song(tmp_path, number, **kw):
    return SongScore(build_score(tmp_path / f'{number:03d}_x.musicxml', **kw), {'title': 'Dal', 'lyric_lines': 2})


@pytest.fixture(scope='module')
def songs(tmp_path_factory):
    d = tmp_path_factory.mktemp('rhythm_styles')
    return {'4/4': make_song(d, 44), '3/4': make_song(d, 34, ts='3/4'), '6/8': make_song(d, 68, ts='6/8'),
            'pickup': make_song(d, 99, pickup=True), 'capo': make_song(d, 45, sharps=3)}


def _region(part, t):
    return next((s, e, c) for s, e, c in part.regions if s <= t < e)


def _strings(part, t):
    """The strings plucked at time t (a pinch: both of its strings)."""
    out = {n.string for n in part.notes if n.start == t}
    for st in part.strums:
        if st.start == t:
            out |= {i for i, f in enumerate(part.templates[st.chord].frets) if f >= 0}
    return out


# --------------------------------------------------------------------------- travis_alt / travis_role

def test_travis_alt_takes_the_fifth_on_a_string_of_the_shape():
    c = CH.make_spec(0, 0, '')
    assert AR.travis_alt((-1, 3, 2, 0, 1, 0), c) == (3, 0)          # C: the low E's 3rd fret is not in the shape, the open G is
    d = CH.make_spec(2, 2, '')
    assert AR.travis_alt((-1, -1, 0, 2, 3, 2), d) == (1, 0)         # D: the open A below the shape
    g = CH.make_spec(7, 7, '')
    assert AR.travis_alt((3, 2, 0, 0, 0, 3), g) == (2, 0)           # G: the open D
    e = CH.make_spec(4, 4, 'm')
    assert AR.travis_alt((0, 2, 2, 0, 0, 0), e) == (1, 2)           # Em: the fifth on the A string


def test_travis_alt_falls_back_to_the_root_and_then_to_none():
    no_fifth = CH.Spec(0, 0, frozenset({0, 4}), (frozenset({0, 4}),))
    assert AR.travis_alt((-1, 3, 2, 0, 1, 0), no_fifth) is None     # E and G above the bass: neither root nor fifth
    assert AR.travis_alt((-1, 3, 2, 5, 1, 0), no_fifth) == (3, 5)   # the root C on the G string's 5th fret


@pytest.mark.parametrize('nb,subs,roles', [
    (4, 2, ['B', 'm', 'A', 'h', 'B', 'm', 'A', 'h']),
    (3, 2, ['B', 'm', 'A', 'h', 'B', 'm']),
    (2, 3, ['B', 'm', 'h', 'A', 'm', 'h']),
])
def test_travis_roles_put_the_thumb_on_every_pulse(nb, subs, roles):
    assert [AR.travis_role(nb, k, subs) for k in range(nb * subs)] == roles


# --------------------------------------------------------------------------- the part

def test_travis_thumb_alternates_on_every_beat_and_the_treble_plays_the_ands(songs):
    part = AR.build_rhythm_travis(songs['4/4'])
    assert part.name == 'rhythm_travis'
    for s, e, cid in part.regions:
        played = [i for i, f in enumerate(part.templates[cid].frets) if f >= 0]
        beats = [s + k for k in range(int(e - s))]
        thumbs = [min(_strings(part, t)) for t in beats]
        assert thumbs[0] == thumbs[2] != thumbs[1] == thumbs[3]   # bass string on 1 and 3, alternate bass on 2 and 4
        ands = [min(_strings(part, t + Fr(1, 2))) for t in beats]
        top = [i for i in played if i > max(thumbs[:2])][-2:]
        assert ands == [top[0], top[-1], top[0], top[-1]]           # the top strings above the thumb, alternating
    assert part.info['root_repeats'] == 0
    assert part.info['shapes'] == 4


def test_travis_pinches_the_bass_and_the_top_string_on_beat_1(songs):
    part = AR.build_rhythm_travis(songs['4/4'])
    assert [st.start for st in part.strums] == [0, 4, 8, 12]
    for st in part.strums:
        shape = part.templates[_region(part, st.start)[2]]
        played = [i for i, f in enumerate(shape.frets) if f >= 0]
        pinch = [i for i, f in enumerate(part.templates[st.chord].frets) if f >= 0]
        assert pinch[-1] == played[-1]                               # the top string
        assert pinch[0] == min(_strings(part, st.start + 2))         # the thumb's root, as on beat 3
        assert st.region == part.regions.index(_region(part, st.start))
    assert not any(n.start in (0, 4, 8, 12) for n in part.notes)   # no single note under a pinch


def test_travis_notes_are_in_the_shape_and_ring_to_the_next_note_on_their_string(songs):
    for key in ('4/4', '3/4', '6/8', 'pickup', 'capo'):
        part = AR.build_rhythm_travis(songs[key])
        assert part.notes
        for n in part.notes:
            s, e, cid = _region(part, n.start)
            tpl = part.templates[cid]
            assert n.fret == tpl.frets[n.string]
            assert n.finger == tpl.fingers[n.string]
            assert n.midi == CH.OPEN[n.string] + (n.fret if n.fret else part.capo)
            later = [x.start for x in part.notes if x.string == n.string and x.start > n.start]
            later += [x.start for x in part.strums if x.start > n.start
                      and part.templates[x.chord].frets[n.string] >= 0]
            assert n.end == min(later + [e])
            assert n.start < n.end <= e


def test_travis_capo_is_the_fingerstyle_capo(songs, monkeypatch):
    travis, finger = AR.build_rhythm_travis(songs['4/4']), AR.build_rhythm_finger(songs['4/4'])
    assert travis.capo == finger.capo
    assert [(s, e) for s, e, _ in travis.regions] == [(s, e) for s, e, _ in finger.regions]
    full = AR.build_rhythm
    monkeypatch.setattr(AR, 'build_rhythm', lambda song, simple, max_capo=5: AR.Part('rhythm', 6, capo=2))
    capo, finger = AR.build_rhythm_travis(songs['4/4']), AR.build_rhythm_finger(songs['4/4'])
    monkeypatch.setattr(AR, 'build_rhythm', full)
    assert capo.capo == finger.capo == 2
    assert {t.name for t in capo.templates} == {t.name for t in finger.templates}
    for n in capo.notes:
        assert n.midi == CH.OPEN[n.string] + (n.fret if n.fret else 2)
        assert n.fret == 0 or n.fret > 2


def test_travis_strings_of_shapes():
    c = CH.make_spec(0, 0, '')
    assert AR.travis_strings((-1, 3, 2, 0, 1, 0), (-1, 3, 2, -1, 1, -1), c)[0] == {'B': 1, 'A': 3, 'm': 4, 'h': 5}
    d = CH.make_spec(2, 2, '')
    roles, frets, fingers = AR.travis_strings((-1, -1, 0, 2, 3, 2), (-1, -1, -1, 1, 3, 2), d)
    assert roles == {'B': 2, 'A': 1, 'm': 4, 'h': 5}
    assert frets == (-1, 0, 0, 2, 3, 2)
    assert fingers[1] == -1        # the open A added to the shape
    f_a = CH.make_spec(5, 9, '')
    roles = AR.travis_strings((-1, 0, 3, 2, -1, -1), (-1, -1, 2, 1, -1, -1), f_a)[0]
    assert roles == {'B': 1, 'A': 2, 'm': 3, 'h': 3}                # one string left above the thumb plays both
    assert AR.travis_strings((-1, -1, 3, 2, -1, -1), (-1, -1, 2, 1, -1, -1), f_a)[0] == \
        {'B': 2, 'A': 2, 'm': 3, 'h': 3}                            # no string above the fifth: the root repeats
    assert AR.travis_strings((-1, -1, 3, -1, -1, -1), (-1, -1, 2, -1, -1, -1), c)[0] == \
        {'B': 2, 'A': 2, 'm': 2, 'h': 2}


def test_travis_adds_an_open_alternate_bass_below_the_shape(songs, monkeypatch):
    d = CH.make_spec(2, 2, '')
    monkeypatch.setattr(AR, 'chord_timeline', lambda song, simple: [(Fr(0), Fr(16), d, 'D')])
    monkeypatch.setattr(CH, 'find_voicing', lambda spec, capo=0, **kw:
                        CH.Voicing((-1, -1, 0, 2, 3, 2), (-1, -1, -1, 1, 3, 2), 0, False, 0))
    part = AR.build_rhythm_travis(songs['4/4'])
    shape = part.templates[part.regions[0][2]]
    assert shape.frets == (-1, 0, 0, 2, 3, 2)
    assert {n.string for n in part.notes if n.start == 1} == {1}     # the open A on beat 2
    assert all(n.fret == shape.frets[n.string] for n in part.notes)


def test_travis_mid_bar_chord_change_starts_on_the_root(songs, monkeypatch):
    c, g = CH.make_spec(0, 0, ''), CH.make_spec(7, 7, '')
    monkeypatch.setattr(AR, 'chord_timeline', lambda song, simple: [(Fr(0), Fr(1), c, 'C'), (Fr(1), Fr(16), g, 'G')])
    part = AR.build_rhythm_travis(songs['4/4'])
    g_shape = part.templates[part.regions[1][2]]
    g_bass = min(i for i, f in enumerate(g_shape.frets) if f >= 0)
    assert _strings(part, Fr(1)) == {g_bass}                         # beat 2, but the first thumb of the G is its root
    assert min(_strings(part, Fr(2))) == g_bass                      # beat 3: the root
    assert min(_strings(part, Fr(3))) != g_bass                      # beat 4: the alternate bass
    assert part.strums[1].start == 4                                 # the next bar's pinch


def test_travis_counts_a_repeated_root(songs, monkeypatch):
    monkeypatch.setattr(AR, 'travis_alt', lambda frets, spec: None)
    part = AR.build_rhythm_travis(songs['4/4'])
    assert part.info['root_repeats'] == part.info['shapes'] == 4
    for s, e, cid in part.regions:
        bass = min(i for i, f in enumerate(part.templates[cid].frets) if f >= 0)
        assert all(min(_strings(part, s + k)) == bass for k in range(4))


def test_travis_three_and_compound_meters(songs):
    part = AR.build_rhythm_travis(songs['3/4'])
    s, e, cid = part.regions[0]
    bass = min(i for i, f in enumerate(part.templates[cid].frets) if f >= 0)
    thumbs = [min(_strings(part, s + k)) for k in range(3)]
    assert thumbs[0] == thumbs[2] == bass != thumbs[1]
    assert all(_strings(part, s + k + Fr(1, 2)) for k in range(3))   # a treble pluck on every "and"
    six = AR.build_rhythm_travis(songs['6/8'])
    starts = sorted({n.start for n in six.notes} | {st.start for st in six.strums})
    assert all(b - a == Fr(1, 2) for a, b in zip(starts, starts[1:]))  # the eighths
    s, e, cid = six.regions[0]
    bass = min(i for i, f in enumerate(six.templates[cid].frets) if f >= 0)
    assert min(_strings(six, s)) == bass
    assert min(_strings(six, s + Fr(3, 2))) != bass   # thumb on the two pulses
    assert min(_strings(six, s + Fr(1, 2))) > min(_strings(six, s + Fr(3, 2)))


def test_travis_one_string_shape_plays_single_notes(songs, monkeypatch):
    monkeypatch.setattr(CH, 'find_voicing', lambda spec, capo=0, **kw:
                        CH.Voicing((-1, -1, 3, -1, -1, -1), (-1, -1, 2, -1, -1, -1), 0, False, 0))
    part = AR.build_rhythm_travis(songs['4/4'])
    assert part.strums == []                                         # no pinch on one string
    assert {n.string for n in part.notes} == {2}
    assert part.info['root_repeats'] == part.info['shapes']


def test_travis_skips_a_chord_without_a_voicing(songs, monkeypatch):
    monkeypatch.setattr(CH, 'find_voicing', lambda spec, capo=0, **kw: None)
    part = AR.build_rhythm_travis(songs['4/4'])
    assert part.notes == []
    assert part.regions == []


def test_travis_registry_entry():
    v = VR.VARIANTS['rhythm_travis']
    assert v.instrument == 'rhythm'
    assert v.sections
    assert v.xml_slot == 'main'
    assert v.default_tone == 'guitar_fingerpick'
    assert v.intro == {'H': 'Ritmus: Travis-pengetés', 'E': 'Rhythm: Travis picking', 'X': 'Rhythmus: Travis-Picking'}
    keys = list(VR.VARIANTS)
    assert keys.index('rhythm_travis') == keys.index('rhythm_arp_expr') + 1


def test_xml_and_audio_of_the_travis_part(songs, tmp_path):
    song = songs['4/4']
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_rhythm_travis(song)
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    assert 'fingerPicking="1"' in text
    root = ET.fromstring(text)
    assert root.findall('levels/level/notes/note')
    assert root.findall('levels/level/chords/chord')
    assert root.findall('levels/level/handShapes/handShape')
    p = tmp_path / '001_rhythm_travis.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    out = AU.synth_part(part, tl, 8000)
    note = float(tl.plan.time_at(part.notes[0].start))
    assert abs(out[int((note + 0.02) * 8000):int((note + 0.2) * 8000)]).max() > 0.01      # a pluck sounds
    pinch = float(tl.plan.time_at(part.strums[0].start))
    assert abs(out[int((pinch + 0.02) * 8000):int((pinch + 0.2) * 8000)]).max() > 0.01


# --------------------------------------------------------------------------- rhythm_roll

def _roll_strings(part, cid):
    """{finger: string} of the roll over the template cid: thumb on the bass string, i and m on the two top strings."""
    played = [i for i, f in enumerate(part.templates[cid].frets) if f >= 0]
    return {'T': played[0], 'i': played[-2], 'm': played[-1]}


def _rolled(part, s, n, step=Fr(1, 2)):
    """The fingers of the n plucks from s on, one per eighth."""
    names = {v: k for k, v in _roll_strings(part, _region(part, s)[2]).items()}
    return ''.join(names[x] for k in range(n) for x in _strings(part, s + k * step))


@pytest.mark.parametrize('n,groups', [(8, [3, 3, 2]), (6, [3, 3]), (4, [2, 2]), (2, [2]), (10, [3, 3, 2, 2]),
                                      (14, [3, 3, 3, 3, 2])])
def test_roll_groups(n, groups):
    assert AR.roll_groups(n) == groups


@pytest.mark.parametrize('nb,subs,back,fingers', [
    (4, 2, False, 'TimTimTi'), (4, 2, True, 'miTmiTmi'), (3, 2, False, 'TimTim'), (2, 3, False, 'TimTim'),
    (2, 3, True, 'miTmiT'), (2, 2, False, 'TiTi'),
])
def test_roll_role_patterns(nb, subs, back, fingers):
    assert ''.join(AR.roll_role(nb, k, subs, back) for k in range(nb * subs)) == fingers


def test_roll_forward_roll_in_3_3_2_with_the_thumb_on_eighths_1_4_7(songs):
    part = AR.build_rhythm_roll(songs['4/4'])
    assert part.name == 'rhythm_roll'
    assert part.regions
    assert part.info['backward_rolls'] == 0
    for s, e, cid in part.regions:
        assert e - s == 4
        assert _rolled(part, s, 8) == 'TimTimTi'
        thumb = _roll_strings(part, cid)['T']
        assert [n.start - s for n in part.notes if s <= n.start < e and n.string == thumb] == [0, Fr(3, 2), 3]
        assert {n.string for n in part.notes if s <= n.start < e} == set(_roll_strings(part, cid).values())


def test_roll_backward_roll_in_the_last_bar_of_a_long_chord(songs, monkeypatch):
    _timeline(monkeypatch, [(C, 8), (G, 4), (C, 4)])
    part = AR.build_rhythm_roll(songs['4/4'])
    assert part.info['backward_rolls'] == 1
    assert _rolled(part, Fr(0), 8) == 'TimTimTi'
    assert _rolled(part, Fr(4), 8) == 'miTmiTmi'                        # the last bar of the two-bar C
    assert _rolled(part, Fr(8), 8) == _rolled(part, Fr(12), 8) == 'TimTimTi'   # one-bar chords roll forward


def test_roll_mid_bar_chord_change_starts_with_the_thumb(songs, monkeypatch):
    _timeline(monkeypatch, [(C, 1), (G, 15)])
    part = AR.build_rhythm_roll(songs['4/4'])
    assert _rolled(part, Fr(0), 2) == 'Ti'
    assert _rolled(part, Fr(1), 6) == 'TTimTi'                          # the thumb on the change, then the bar's roll
    assert _rolled(part, Fr(12), 8) == 'miTmiTmi'                       # the G's last bar
    assert part.info['backward_rolls'] == 1


def test_roll_three_and_compound_meters(songs):
    three = AR.build_rhythm_roll(songs['3/4'])
    for s, e, cid in three.regions[:2]:
        assert _rolled(three, s, 6) == 'TimTim'
    six = AR.build_rhythm_roll(songs['6/8'])
    starts = sorted({n.start for n in six.notes})
    assert all(b - a == Fr(1, 2) for a, b in zip(starts, starts[1:]))  # the eighths, one pluck each
    s, e, cid = six.regions[0]
    assert _rolled(six, s, 6) == 'TimTim'


def test_roll_notes_are_in_the_shape_and_ring_to_the_next_note_on_their_string(songs):
    for key in ('4/4', '3/4', '6/8', 'pickup', 'capo'):
        part = AR.build_rhythm_roll(songs[key])
        assert part.notes
        assert part.strums == []
        assert len(part.templates) == len({(t.name, t.frets) for t in part.templates})
        for n in part.notes:
            s, e, cid = _region(part, n.start)
            tpl = part.templates[cid]
            assert n.fret == tpl.frets[n.string]
            assert n.finger == tpl.fingers[n.string]
            assert n.midi == CH.OPEN[n.string] + (n.fret if n.fret else part.capo)
            later = [x.start for x in part.notes if x.string == n.string and x.start > n.start]
            assert n.end == min(later + [e])
            assert n.fret <= 12 + part.capo


def test_roll_capo_and_regions_are_the_fingerstyle_ones(songs, monkeypatch):
    roll, finger = AR.build_rhythm_roll(songs['capo']), AR.build_rhythm_finger(songs['capo'])
    assert roll.capo == finger.capo
    assert [(s, e) for s, e, _ in roll.regions] == [(s, e) for s, e, _ in finger.regions]
    assert [t.frets for t in roll.templates] == [t.frets for t in finger.templates]
    monkeypatch.setattr(CH, 'find_voicing', lambda spec, capo=0, **kw: None)
    assert AR.build_rhythm_roll(songs['4/4']).notes == []


def test_roll_registry_entry():
    v = VR.VARIANTS['rhythm_roll']
    assert v.instrument == 'rhythm'
    assert v.sections
    assert v.xml_slot == 'main'
    assert v.default_tone == 'guitar_12string'
    assert v.intro == {'H': 'Ritmus: bendzsó-roll', 'E': 'Rhythm: banjo rolls', 'X': 'Rhythmus: Banjo-Rolls'}
    keys = list(VR.VARIANTS)
    assert keys.index('rhythm_roll') == keys.index('rhythm_travis') + 1


def test_xml_and_audio_of_the_roll_part(songs, tmp_path):
    song = songs['4/4']
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_rhythm_roll(song)
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    assert 'fingerPicking="1"' in text
    root = ET.fromstring(text)
    assert root.findall('levels/level/notes/note')
    assert root.findall('levels/level/handShapes/handShape')
    p = tmp_path / '001_rhythm_roll.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    out = AU.synth_part(part, tl, 8000)
    for n in part.notes[:3]:
        t = float(tl.plan.time_at(n.start))
        assert abs(out[int((t + 0.02) * 8000):int((t + 0.15) * 8000)]).max() > 0.01


# --------------------------------------------------------------------------- rhythm_carter

C, G = CH.make_spec(0, 0, ''), CH.make_spec(7, 7, '')


def _timeline(monkeypatch, chords):
    """Replace the chord timeline by (spec, beats) pairs laid out from 0."""
    tl, t = [], Fr(0)
    for sp, beats in chords:
        tl.append((t, t + beats, sp, CH.spec_name(sp)))
        t += beats
    monkeypatch.setattr(AR, 'chord_timeline', lambda song, simple: tl)
    return tl


def _carter(song, monkeypatch):
    """(part, {index of the old region: [run notes]}) of build_rhythm_carter, the runs as carter_runs chose them."""
    got, orig = [], AR.carter_runs
    monkeypatch.setattr(AR, 'carter_runs', lambda *a: got.append(orig(*a)) or got[-1])
    part = AR.build_rhythm_carter(song)
    monkeypatch.setattr(AR, 'carter_runs', orig)
    runs = {i: [next(n for n in part.notes if (n.start, n.end, n.string) == (t, z, st)) for t, z, st, _ in run]
            for i, run in got[0][0].items()}
    return part, runs


def _bass_pitch(part, region):
    tpl = part.templates[region[2]]
    st = min(i for i, f in enumerate(tpl.frets) if f >= 0)
    return CH.OPEN[st] + (tpl.frets[st] if tpl.frets[st] > 0 else part.capo)


def _run_ends(runs):
    return sorted(ns[-1].end for ns in runs.values())


C_MAJOR = {0, 2, 4, 5, 7, 9, 11}


def test_carter_run_pitches_step_through_the_scale_from_the_old_bass():
    assert AR.carter_run_pitches(43, 48, C_MAJOR) == [43, 45, 47]          # the G run: G A B -> C
    assert AR.carter_run_pitches(48, 43, C_MAJOR) == [48, 47, 45]          # C B A -> G
    assert AR.carter_run_pitches(48, 55, C_MAJOR) == [48, 50, 52, 53]      # a fifth up: four notes
    assert AR.carter_run_pitches(45, 48, C_MAJOR) == [45, 47]
    assert AR.carter_run_pitches(48, 50, C_MAJOR) is None                  # a single step
    assert AR.carter_run_pitches(48, 48, C_MAJOR) is None
    assert AR.carter_run_pitches(40, 48, C_MAJOR) is None                  # more than a fifth
    assert AR.carter_run_pitches(46, 50, C_MAJOR) is None                  # B flat is off the scale


def test_carter_run_frets_stay_on_the_low_strings_in_position():
    assert AR.carter_run_frets([48, 47, 45], (-1, 3, 2, 0, 1, 0), 0) == [(1, 3), (1, 2), (1, 0)]
    assert AR.carter_run_frets([43, 45, 47], (3, 2, 0, 0, 0, 3), 0) == [(0, 3), (1, 0), (1, 2)]
    assert AR.carter_run_frets([45, 47], (-1, 3, 2, 0, 1, 0), 2) == [(0, 3), (1, 0)]     # above a capo
    assert AR.carter_run_frets([40], (-1, 7, 9, 9, 9, 7), 0) is None      # the open E is out of the barre's position
    assert AR.carter_run_frets([62], (-1, 3, 2, 0, 1, 0), 0) is None      # only on the three low strings


def test_carter_is_the_boomchick_outside_the_runs(songs, monkeypatch):
    for key in ('4/4', '3/4', 'pickup', 'capo'):
        part, runs = _carter(songs[key], monkeypatch)
        boom = AR.build_rhythm_boomchick(songs[key])
        assert part.name == 'rhythm_carter'
        assert part.capo == boom.capo
        assert part.regions == boom.regions
        assert part.templates == boom.templates
        assert len(runs) == part.info['runs'] >= 1
        windows = [(ns[0].start, ns[-1].end) for ns in runs.values()]
        run_notes = [n for ns in runs.values() for n in ns]

        def plain(x, items):
            """x as the boom-chick has it, cut where a run starts; None inside a run."""
            if any(a <= x.start < z for a, z in windows):
                return None
            return AR.replace(x, end=min([x.end] + [a for a, _ in windows if x.start < a < x.end]))
        assert [plain(n, boom.notes) for n in boom.notes if plain(n, boom.notes)] == \
            [n for n in part.notes if n not in run_notes]
        assert [plain(st, boom.strums) for st in boom.strums if plain(st, boom.strums)] == part.strums


def test_carter_run_steps_through_the_key_and_lands_on_the_new_bass(songs, monkeypatch):
    for key in ('4/4', 'pickup', 'capo'):
        song = songs[key]
        part, runs = _carter(song, monkeypatch)
        for i, ns in runs.items():
            s, e, _ = part.regions[i]
            scale = AR._key_scale(song, s)
            pitches = [n.midi for n in ns]
            assert all(p % 12 in scale for p in pitches)
            assert pitches[0] == _bass_pitch(part, part.regions[i])           # it starts on the old bass note
            target = _bass_pitch(part, part.regions[i + 1])
            steps = [b - a for a, b in zip(pitches, pitches[1:] + [target])]
            assert all(0 < d <= 2 for d in steps) or all(-2 <= d < 0 for d in steps)    # stepwise, one way
            assert ns[-1].end == e == part.regions[i + 1][0]
            assert [x for x in part.notes if x.start == e and x.midi == target]      # the new bass note on the downbeat
            assert all(n.end - n.start == Fr(1, 2) for n in ns[1:])             # eighths
            assert all(n.string < 3 for n in ns)                                # the low strings
            assert ns[0].start >= s
            assert all(n.midi == CH.OPEN[n.string] + (n.fret or part.capo) for n in ns)


def test_carter_density_one_run_in_three_changes_never_two_in_a_row(songs, monkeypatch):
    tl = _timeline(monkeypatch, [(C if k % 2 == 0 else G, 2) for k in range(8)])
    part, runs = _carter(songs['4/4'], monkeypatch)
    assert part.info['changes'] == part.info['run_candidates'] == 7
    assert part.info['runs'] == 3
    assert part.info['run_notes'] == 9
    assert part.info['section_runs'] == 0
    assert sorted(runs) == [0, 3, 6]
    assert _run_ends(runs) == [tl[0][1], tl[3][1], tl[6][1]]


def test_carter_always_runs_into_a_section(songs, monkeypatch):
    tl = _timeline(monkeypatch, [(C if k % 2 == 0 else G, 2) for k in range(8)])
    monkeypatch.setattr(SEC, 'score_sections', lambda song: [(Fr(0), 'verse'), (tl[2][0], 'chorus')])
    part, runs = _carter(songs['4/4'], monkeypatch)
    assert sorted(runs) == [1, 4]               # the change into the chorus; not on the change before it nor after it
    assert part.info['section_runs'] == 1


def test_carter_no_run_in_a_region_too_short_or_off_the_beat(songs, monkeypatch):
    _timeline(monkeypatch, [(C if k % 2 == 0 else G, 1) for k in range(16)])
    part = AR.build_rhythm_carter(songs['4/4'])
    assert part.info['run_candidates'] == part.info['runs'] == 0           # a three-note run needs two beats
    _timeline(monkeypatch, [(C, 4), (G, Fr(5, 2)), (C, Fr(19, 2))])
    part, runs = _carter(songs['4/4'], monkeypatch)
    assert part.info['run_candidates'] == 1
    assert sorted(runs) == [0]       # G -> C falls on an "and"
    assert part.info['run_notes'] == len(runs[0])
    assert runs[0][-1].end == 4


def test_carter_registry_entry():
    v = VR.VARIANTS['rhythm_carter']
    assert v.instrument == 'rhythm'
    assert v.sections
    assert v.xml_slot == 'main'
    assert v.default_tone == 'guitar_acoustic'
    assert v.intro == {'H': 'Ritmus: basszusfutam és pengetés', 'E': 'Rhythm: bass runs and strums',
                       'X': 'Rhythmus: Basslauf und Anschlag'}
    keys = list(VR.VARIANTS)
    assert keys.index('rhythm_carter') == keys.index('rhythm_boomchick') + 1


def test_xml_and_audio_of_the_carter_part(songs, tmp_path, monkeypatch):
    song = songs['4/4']
    tl = rsxml.Timeline(song, make_plan(song))
    part, runs = _carter(song, monkeypatch)
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    root = ET.fromstring(text)
    assert root.findall('levels/level/notes/note')
    assert root.findall('levels/level/chords/chord')
    p = tmp_path / '001_rhythm_carter.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    out = AU.synth_part(part, tl, 8000)
    at = float(tl.plan.time_at(runs[min(runs)][-1].start))
    assert abs(out[int((at + 0.02) * 8000):int((at + 0.2) * 8000)]).max() > 0.01      # a run note sounds


# --------------------------------------------------------------------------- rhythm_chug

def _chug_pattern(part, s, n):
    """'A' (open, accented) / 'm' (palm-muted) of the n strums from s on."""
    strums = [st for st in part.strums if st.start >= s][:n]
    assert all(st.accent != st.palm_mute for st in strums)            # every strum is one or the other
    return ''.join('A' if st.accent else 'm' for st in strums)


def test_chug_eight_strums_per_4_4_bar_the_first_open_and_accented(songs):
    part = AR.build_rhythm_chug(songs['4/4'])
    assert part.name == 'rhythm_chug'
    assert part.capo == 0
    assert part.notes == []
    assert part.regions
    for s, e, cid in part.regions:
        assert e - s == 4
        strums = [st for st in part.strums if s <= st.start < e]
        assert [st.start - s for st in strums] == [Fr(k, 2) for k in range(8)]
        assert [st.end - st.start for st in strums] == [Fr(1, 2)] * 8
        assert {st.chord for st in strums} == {cid}
        assert _chug_pattern(part, s, 8) == 'Ammmmmmm'
    assert part.info['strums'] == len(part.strums) == 8 * len(part.regions)
    assert part.info['accents'] == len(part.regions)
    assert part.info['palm_muted'] == 7 * len(part.regions)


def test_chug_a_chord_change_and_a_bar_line_ring_open(songs, monkeypatch):
    _timeline(monkeypatch, [(C, 1), (G, Fr(5, 2)), (C, Fr(25, 2))])
    part = AR.build_rhythm_chug(songs['4/4'])
    opened = [0, 1, Fr(7, 2), 4, 8, 12]
    assert [st.start for st in part.strums if st.accent] == opened
    assert _chug_pattern(part, Fr(0), 9) == 'AmAmmmmAA'                 # the C on 3 1/2 rings open, then the bar line
    assert all(st.palm_mute for st in part.strums if st.start not in opened)
    assert [st.region for st in part.strums][:8] == [0, 0, 1, 1, 1, 1, 1, 2]


def test_chug_shapes_and_regions_are_the_power_chord_ones(songs):
    for key in ('4/4', '3/4', '6/8', 'pickup', 'capo'):
        chug, power = AR.build_rhythm_chug(songs[key]), AR.build_rhythm_power(songs[key])
        assert chug.regions == power.regions
        assert chug.templates == power.templates
        assert chug.capo == power.capo == 0
        assert all(t.frets == AR.power_shape(CH.NAMES.index(t.name[:-1]))[0] for t in chug.templates)
        assert max(f for t in chug.templates for f in t.frets) <= 12
        for st in chug.strums:                                           # the strums lie inside their region
            s, e, cid = chug.regions[st.region]
            assert s <= st.start < st.end <= e
            assert st.chord == cid


def test_chug_three_compound_and_pickup_meters(songs):
    three = AR.build_rhythm_chug(songs['3/4'])
    s, e, _ = three.regions[0]
    assert [st.start - s for st in three.strums if s <= st.start < e] == [Fr(k, 2) for k in range(6)]
    assert _chug_pattern(three, s, 6) == 'Ammmmm'
    six = AR.build_rhythm_chug(songs['6/8'])
    starts = [st.start for st in six.strums]
    assert all(b - a == Fr(1, 2) for a, b in zip(starts, starts[1:]))   # every eighth of the compound meter
    heads = {vm.start for vm in songs['6/8'].measures} | {s for s, _, _ in six.regions}
    assert all(st.accent == (st.start in heads) for st in six.strums)
    pick = AR.build_rhythm_chug(songs['pickup'])
    bars = {vm.start for vm in songs['pickup'].measures}
    assert all(st.accent for st in pick.strums if st.start in bars)
    assert pick.strums[0].accent
    assert pick.strums[0].start == pick.regions[0][0]


def test_chug_without_chords_has_no_strums(songs, monkeypatch):
    monkeypatch.setattr(AR, 'chord_timeline', lambda song, simple: [])
    part = AR.build_rhythm_chug(songs['4/4'])
    assert part.strums == []
    assert part.regions == []
    assert part.info['strums'] == 0


def test_chug_registry_entry():
    v = VR.VARIANTS['rhythm_chug']
    assert v.instrument == 'rhythm'
    assert v.sections
    assert v.xml_slot == 'main'
    assert v.default_tone == 'rhythm_crunch'
    assert v.intro == {'H': 'Ritmus: tompított power chord', 'E': 'Rhythm: palm-muted power chords',
                       'X': 'Rhythmus: gedämpfte Powerchords'}
    keys = list(VR.VARIANTS)
    assert keys.index('rhythm_chug') == keys.index('rhythm_power') + 1


def test_xml_audio_and_technique_counts_of_the_chug_part(songs, tmp_path):
    import technique_songs
    song = songs['4/4']
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_rhythm_chug(song)
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    assert 'palmMutes="1"' in text
    assert 'powerChords="1"' in text
    assert 'fingerPicking="0"' in text
    root = ET.fromstring(text)
    chords = root.findall('levels/level/chords/chord')
    assert chords
    assert root.findall('levels/level/handShapes/handShape')
    muted = [c for c in chords if c.get('palmMute') == '1']
    rung = [c for c in chords if c.get('palmMute') == '0']
    assert muted
    assert rung
    assert all(c.get('accent') == '1' for c in rung)
    assert all(c.get('accent') == '0' for c in muted)
    assert all(cn.get('palmMute') == '1' for c in muted for cn in c.findall('chordNote'))
    assert all(cn.get('palmMute') == '0' and cn.get('accent') == '1' for c in rung for cn in c.findall('chordNote'))
    p = tmp_path / '001_rhythm_chug.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    counts = technique_songs.count_techniques(part)
    assert counts['palm mute'] == part.info['palm_muted'] > 0
    out = AU.synth_part(part, tl, 8000)
    for st in part.strums[:3]:
        t = float(tl.plan.time_at(st.start))
        assert abs(out[int((t + 0.01) * 8000):int((t + 0.08) * 8000)]).max() > 0.01


# --------------------------------------------------------------------------- rhythm_bossa

def _bossa_events(part, s=Fr(0), e=Fr(10 ** 6)):
    """[(time, 'n' / 'c', strings)] of the thumb notes and the chords in [s, e)."""
    out = [(n.start, 'n', {n.string}) for n in part.notes if s <= n.start < e]
    out += [(st.start, 'c', {i for i, f in enumerate(part.templates[st.chord].frets) if f >= 0})
            for st in part.strums if s <= st.start < e]
    return sorted(out, key=lambda x: x[0])


def _bass_string(part, region):
    tpl = part.templates[region[2]]
    return min(i for i, f in enumerate(tpl.frets) if f >= 0)


@pytest.mark.parametrize('ts, second, thumb, chords', [
    ((4, 4), False, [(0, 'B'), (2, 'A')], [0, Fr(3, 2), 3]),
    ((4, 4), True, [(0, 'B'), (2, 'A')], [Fr(1, 2), 2]),
    ((2, 2), False, [(0, 'B'), (2, 'A')], [0, Fr(3, 2), 3]),
    ((3, 4), False, [(0, 'B')], [1, Fr(5, 2)]),
    ((3, 4), True, [(0, 'A')], [1, Fr(5, 2)]),
    ((6, 8), False, [(0, 'B'), (Fr(3, 2), 'A')], [Fr(1, 2), 2]),
    ((12, 8), False, [(0, 'B'), (Fr(3, 2), 'A'), (3, 'B'), (Fr(9, 2), 'A')], [Fr(1, 2), 2, Fr(7, 2), 5]),
    ((2, 4), False, [(0, 'B'), (1, 'A')], [Fr(1, 2), Fr(3, 2)]),
    ((5, 4), False, [(0, 'B')], [Fr(1, 2), Fr(3, 2), Fr(5, 2), Fr(7, 2), Fr(9, 2)]),
])
def test_bossa_comp_figures(ts, second, thumb, chords):
    assert AR.bossa_comp(ts, second) == ([(Fr(o), r) for o, r in thumb], [Fr(c) for c in chords])


def test_bossa_treble_takes_the_top_strings_above_the_thumb():
    assert AR.bossa_treble((-1, 3, 2, 0, 1, 0), 1) == [2, 3, 4, 5]          # C x32010, thumb on A / low E
    assert AR.bossa_treble((3, 2, 0, 0, 0, 3), 0) == [2, 3, 4, 5]          # G 320003: the top four of five
    assert AR.bossa_treble((3, 2, 0, 0, 0, 3), 2) == [3, 4, 5]
    assert AR.bossa_treble((-1, -1, 0, 2, 3, 2), 4) == [4, 5]               # at least the top two
    assert AR.bossa_treble((-1, -1, -1, -1, 3, 2), 5) == [4, 5]


def test_bossa_two_bar_figure_with_the_thumb_on_1_and_3(songs, monkeypatch):
    _timeline(monkeypatch, [(C, 8)])
    part = AR.build_rhythm_bossa(songs['4/4'])
    assert part.name == 'rhythm_bossa'
    assert len(part.regions) == 1
    v = AR._full_voicing({}, 0, C, part.capo, None)
    bass = min(i for i, f in enumerate(v.frets) if f >= 0)
    alt = AR.alternate_bass(v.frets, AR.fifth_of(C.shifted(part.capo)))[0]
    treble = set(AR.bossa_treble(v.frets, max(bass, alt)))
    ev = _bossa_events(part)
    assert [(t, k) for t, k, _ in ev] == [(0, 'c'), (Fr(3, 2), 'c'), (2, 'n'), (3, 'c'),           # bar A: 1, 2&, 4
                                          (4, 'n'), (Fr(9, 2), 'c'), (6, 'c')]                     # bar B: 1&, 3
    strings = {t: st for t, _, st in ev}
    assert strings[0] == treble | {bass}
    assert strings[6] == treble | {alt}   # thumb and fingers together: one chord
    assert strings[2] == {alt}
    assert strings[4] == {bass}
    assert strings[Fr(3, 2)] == strings[3] == strings[Fr(9, 2)] == treble
    assert len(treble) >= 3
    assert all(st.end - st.start == Fr(1, 2) for st in part.strums)       # short chords
    assert [(n.start, n.end) for n in part.notes] == [(2, 4), (4, 6)]       # the thumb rings to the next thumb stroke
    assert part.info['figures'] == 2
    assert part.info['restarts'] == 0


def test_bossa_chord_change_restarts_the_figure_at_bar_a(songs, monkeypatch):
    _timeline(monkeypatch, [(C, 6), (G, 2), (C, 4)])
    part = AR.build_rhythm_bossa(songs['4/4'])
    times = [(t, k) for t, k, _ in _bossa_events(part)]
    assert times[4:] == [(4, 'n'), (Fr(9, 2), 'c'),                        # C's bar B until the change
                         (6, 'c'), (Fr(15, 2), 'c'),                       # G on beat 3: bar A from there, cut at 8
                         (8, 'c'), (Fr(19, 2), 'c'), (10, 'n'), (11, 'c')]  # C again: bar A
    assert _bass_string(part, part.regions[1]) in _bossa_events(part, Fr(6), Fr(7))[0][2]   # the change: its bass
    assert part.info['restarts'] == 1
    assert part.info['figures'] == 4
    assert [n.end for n in part.notes if n.start == 4] == [6]              # the thumb note is cut at the change


def test_bossa_three_and_compound_meters(songs):
    three = AR.build_rhythm_bossa(songs['3/4'])
    for s, e, cid in three.regions:
        ev = _bossa_events(three, s, e)
        assert [(t - s, k) for t, k, _ in ev] == [(0, 'n'), (1, 'c'), (Fr(5, 2), 'c')]   # the jazz waltz
    six = AR.build_rhythm_bossa(songs['6/8'])
    s, e, _ = six.regions[0]
    ev = _bossa_events(six, s, s + 3)
    assert [(t - s, k) for t, k, _ in ev] == [(0, 'n'), (Fr(1, 2), 'c'), (Fr(3, 2), 'n'), (2, 'c')]   # 2nd, 5th eighth


def test_bossa_shapes_and_capo_are_the_full_rhythm_ones(songs):
    for key in ('4/4', 'capo', 'pickup'):
        part, full = AR.build_rhythm_bossa(songs[key]), AR.build_rhythm_full(songs[key])
        assert part.capo == full.capo
        if not full.info['resolutions']:
            assert [part.templates[c].frets for *_x, c in part.regions] == [full.templates[c].frets for *_x, c in full.regions]
        for n in part.notes:                                               # thumb notes inside their region, sounding
            s, e, cid = _region(part, n.start)
            assert n.end <= e
            assert n.midi == CH.OPEN[n.string] + (n.fret if n.fret > 0 else part.capo)
        for st in part.strums:
            s, e, cid = part.regions[st.region]
            assert s <= st.start < st.end <= e
            shape = part.templates[cid].frets
            assert all(f < 0 or shape[i] < 0 or f == shape[i] for i, f in enumerate(part.templates[st.chord].frets))
        assert max(f for t in part.templates for f in t.frets) <= 12 + part.capo


def test_bossa_capo_is_the_full_rhythm_capo(songs, monkeypatch):
    monkeypatch.setattr(AR, 'build_rhythm', lambda song, simple, max_capo=5: AR.Part('rhythm', 6, capo=2))
    part = AR.build_rhythm_bossa(songs['4/4'])
    assert part.capo == 2
    assert all(n.midi == CH.OPEN[n.string] + (n.fret if n.fret > 0 else 2) for n in part.notes)
    assert all(f == 0 or f >= 3 for t in part.templates for f in t.frets if f >= 0)


def test_bossa_skips_a_chord_without_a_voicing_and_empty_songs(songs, monkeypatch):
    monkeypatch.setattr(AR, '_full_voicing', lambda *a: None)
    part = AR.build_rhythm_bossa(songs['4/4'])
    assert part.regions == []
    assert part.notes == []
    assert part.strums == []
    monkeypatch.setattr(AR, 'chord_timeline', lambda song, simple: [])
    assert AR.build_rhythm_bossa(songs['4/4']).info['chords'] == 0


def test_bossa_counts_a_repeated_root_and_a_thin_treble(songs, monkeypatch):
    _timeline(monkeypatch, [(C, 4)])
    monkeypatch.setattr(AR, 'alternate_bass', lambda frets, fifth: None)
    part = AR.build_rhythm_bossa(songs['4/4'])
    assert part.info['root_repeats'] == 1
    assert part.info['thin_treble'] == 0
    assert {n.string for n in part.notes} == {_bass_string(part, part.regions[0])}
    monkeypatch.setattr(AR, 'bossa_treble', lambda frets, below: [4, 5])
    assert AR.build_rhythm_bossa(songs['4/4']).info['thin_treble'] == 1


def test_bossa_registry_entry():
    v = VR.VARIANTS['rhythm_bossa']
    assert v.instrument == 'rhythm'
    assert v.sections
    assert v.xml_slot == 'main'
    assert v.default_tone == 'lead_jazz'
    assert v.intro == {'H': 'Ritmus: bossa nova', 'E': 'Rhythm: bossa nova', 'X': 'Rhythmus: Bossa nova'}
    keys = list(VR.VARIANTS)
    assert keys.index('rhythm_bossa') == keys.index('rhythm_pattern') + 1


def test_xml_and_audio_of_the_bossa_part(songs, tmp_path):
    song = songs['4/4']
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_rhythm_bossa(song)
    assert part.notes
    assert part.strums
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    assert 'fingerPicking="1"' in text
    root = ET.fromstring(text)
    assert root.findall('levels/level/notes/note')
    assert root.findall('levels/level/chords/chord')
    p = tmp_path / '001_rhythm_bossa.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    out = AU.synth_part(part, tl, 8000)
    for n in part.notes[:2]:                                               # the thumb notes sound
        t = float(tl.plan.time_at(n.start))
        assert abs(out[int((t + 0.01) * 8000):int((t + 0.08) * 8000)]).max() > 0.01


# --------------------------------------------------------------------------- rhythm_harmonics

def _chord_song(song, chords):
    """`song` with the chords [(start, root, suffix)] instead of its own."""
    from sjjrs.score import Chord
    song2 = SongScore(song.path, {'title': 'Dal', 'lyric_lines': 2})
    song2.chords = [Chord(Fr(t), r, r, x, f'{CH.NAMES[r]}{x}') for t, r, x in chords]
    return song2


def _harmonic_strikes(part):
    """[(start, [(string, fret)])] of every struck set or single harmonic of `part`."""
    out = [(st.start, [(i, f) for i, f in enumerate(part.templates[st.chord].frets) if f >= 0]) for st in part.strums]
    return sorted(out + [(n.start, [(n.string, n.fret)]) for n in part.notes])


def _triads():
    return [(root, frozenset((root + i) % 12 for i in (0, third, 7))) for root in range(12) for third in (3, 4)]


def test_every_triad_has_a_harmonic_tone():
    """The claim the fallback rests on: every major and minor triad has a tone among the harmonic pitch classes of
    standard tuning (E A D G B F# C# G# D#), so the part never drops a chord."""
    pcs = {AR.harmonic_pcs(f, s) for f in AR.HARMONIC_FRETS for s in range(6)}
    assert pcs == {4, 9, 2, 7, 11, 6, 1, 8, 3}
    for root, tones in _triads():
        assert tones & pcs
        assert AR.harmonic_sets(tones, root) or AR.harmonic_singles(tones, root)


def test_harmonic_sets_sound_only_chord_tones_on_neighbouring_strings_at_one_fret():
    for root, tones in _triads():
        sets = AR.harmonic_sets(tones, root)
        for frets, pcs in sets:
            played = [i for i, f in enumerate(frets) if f >= 0]
            assert 2 <= len(played) <= 3
            assert played == list(range(played[0], played[-1] + 1))
            assert len({frets[i] for i in played}) == 1
            assert frets[played[0]] in AR.HARMONIC_FRETS
            assert {AR.harmonic_pcs(frets[i], i) for i in played} == pcs <= tones
        if any(root in pcs for _f, pcs in sets):                          # the root first where a set has it
            assert root in sets[0][1]
    assert AR.harmonic_sets(frozenset({7, 11, 2}), 7)[0] == ((-1, -1, 12, 12, 12, -1), {2, 7, 11})   # G: D G B at 12
    frets, pcs = AR.harmonic_sets(frozenset({4, 8, 11}), 4)[0]              # E major: two strings with the root
    assert 4 in pcs
    assert len([f for f in frets if f >= 0]) == 2


def test_harmonic_singles_prefer_the_root_and_frets_4_or_9_follow_the_hand():
    assert AR.harmonic_singles(frozenset({0, 4, 7}), 0)[0] == (12, 5)       # C: no C harmonic, the high E's octave
    assert AR.harmonic_singles(frozenset({5, 9, 0}), 5)[0] == (12, 1)       # F: the A string's octave
    assert AR.harmonic_singles(frozenset({1, 5, 8}), 1)[0] == (4, 1)        # Db: C# only at fret 4 / 9 of the A string
    assert AR.harmonic_singles(frozenset({1, 5, 8}), 1, prev=12)[0] == (9, 1)


def test_build_rhythm_harmonics_plays_every_chord(songs):
    for song in songs.values():
        part = AR.build_rhythm_harmonics(song)
        assert part.name == 'rhythm_harmonics'
        assert part.capo == 0
        assert part.sustain
        tl = AR.chord_timeline(song, True)
        strikes = _harmonic_strikes(part)
        assert [t for t, _ in strikes] == [s for s, *_ in tl]             # one strike per region (all short)
        for (t, played), (s, e, sp, _nm) in zip(strikes, tl):
            assert len({f for _i, f in played}) == 1                      # one fret per struck set
            for i, f in played:
                assert f in AR.HARMONIC_FRETS
                assert AR.harmonic_pcs(f, i) in sp.tones
        assert all(st.harmonic for st in part.strums)
        assert all(n.harmonic for n in part.notes)
        assert all(n.midi == AR.natural_harmonic(CH.OPEN[n.string], n.fret) for n in part.notes)
        info = part.info
        assert info['regions'] == len(tl)
        assert info['chords'] + info['singles'] == len(strikes)
        assert info['chords'] == len(part.strums)
        assert info['highest_fret'] <= 12
        assert info['roots'] == sum(sp.root % 12 in {AR.harmonic_pcs(f, i) for i, f in played}
                                    for (_t, played), (_s, _e, sp, _n) in zip(strikes, tl))


def test_harmonics_restrike_a_long_chord_on_every_second_bar(songs):
    song = _chord_song(songs['4/4'], [(0, 4, ''), (14, 9, '')])            # E for three and a half bars, then A
    part = AR.build_rhythm_harmonics(song)
    assert [(st.start, st.end) for st in part.strums if st.region == 0] == [(0, 8), (8, 14)]
    assert part.info['restrikes'] == 1
    two = AR.build_rhythm_harmonics(_chord_song(songs['4/4'], [(0, 4, ''), (8, 9, '')]))    # two bars: no restrike
    assert [st.start for st in two.strums] == [0, 8]
    assert two.info['restrikes'] == 0
    assert AR.harmonic_strikes(song, Fr(2), Fr(15)) == [2, 8]               # from mid-bar: the bar after next
    assert AR.harmonic_strikes(song, Fr(2), Fr(33, 4)) == [2]               # not in the last half beat


def test_harmonics_single_notes_and_the_7th_fret_rule(songs, tmp_path):
    song = _chord_song(songs['4/4'], [(0, 0, ''), (4, 11, ''), (8, 2, ''), (12, 4, 'm')])    # C, B, D, Em
    part = AR.build_rhythm_harmonics(song)
    assert part.info['singles'] >= 1
    assert part.notes
    tl = rsxml.Timeline(song, make_plan(song))
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    root = ET.fromstring(text)
    notes = root.findall('levels/level/notes/note') + root.findall('levels/level/chords/chord/chordNote')
    assert notes
    assert all(n.get('harmonic') == '1' for n in notes)
    assert any(n.get('fret') == '7' for n in notes)
    assert all(float(n.get('sustain')) == 0 for n in notes if n.get('fret') == '7')
    p = tmp_path / '001_rhythm_harmonics.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_harmonics_registry_entry():
    v = VR.VARIANTS['rhythm_harmonics']
    assert v.instrument == 'rhythm'
    assert v.sections
    assert v.xml_slot == 'main'
    assert v.default_tone == 'guitar_chorus'
    assert v.intro == {'H': 'Ritmus: flageolett', 'E': 'Rhythm: harmonics', 'X': 'Rhythmus: Flageolett'}
    keys = list(VR.VARIANTS)
    assert keys.index('rhythm_harmonics') == keys.index('rhythm_triads') + 1


def test_xml_audio_and_technique_counts_of_the_harmonics_part(songs, tmp_path):
    import technique_songs
    song = songs['4/4']
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_rhythm_harmonics(song)
    assert part.notes
    assert part.strums
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    assert 'harmonics="1"' in text
    assert 'sustain="1"' in text
    root = ET.fromstring(text)
    chords = root.findall('levels/level/chords/chord')
    assert chords
    assert all(cn.get('harmonic') == '1' for c in chords for cn in c.findall('chordNote'))
    assert all(n.get('harmonic') == '1' for n in root.findall('levels/level/notes/note'))
    assert root.findall('levels/level/handShapes/handShape')
    p = tmp_path / '001_rhythm_harmonics.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    assert technique_songs.count_techniques(part)['harmonic'] == len(part.strums) + len(part.notes)
    out = AU.synth_part(part, tl, 8000)
    for x in [*part.strums[:1], *part.notes[:2]]:                          # the struck sets and the singles sound
        t = float(tl.plan.time_at(x.start))
        assert abs(out[int((t + 0.03) * 8000):int((t + 0.1) * 8000)]).max() > 0.01


# --------------------------------------------------------------------------- rhythm_arp_expr

ARP_EXPR_CHORDS = [(0, 2, ''), (8, 7, ''), (12, 5, '')]                  # D (two bars), G, F: every ornament with gap 0
ARP_EXPR_HARMONIC_CHORDS = [(0, 0, ''), (4, 7, ''), (8, 9, 'm'), (12, 7, '')]   # C, G, Am, G: open last plucks in bars 1, 3


def _ornaments(arp, expr):
    """[(kind, rhythm_arp's pluck, [the notes that replace it])] of every pluck rhythm_arp_expr changed; asserts that
    every other pluck is rhythm_arp's and that an ornament keeps the pluck's string and span."""
    out, j = [], 0
    for n in arp.notes:
        m = expr.notes[j]
        if m == n:
            j += 1
        elif replace(n, vibrato=True) == m:
            out.append(('vibrato', n, [m]))
            j += 1
        elif m.harmonic:
            assert m == replace(n, fret=arp.capo + 12, midi=n.midi + 12, harmonic=True)
            assert n.fret == arp.capo
            out.append(('harmonic', n, [m]))
            j += 1
        else:
            a, b = expr.notes[j], expr.notes[j + 1]
            j += 2
            assert a.string == b.string == n.string
            assert a.start == n.start
            assert a.end == b.start
            assert b.end == n.end
            assert a.end - a.start == b.end - b.start
            kind = ('pull' if a.fret == n.fret else 'hammer') if b.legato else 'slide'
            out.append((kind, n, [a, b]))
    assert j == len(expr.notes)
    return out


def _arp_expr_cases(songs):
    return [songs['4/4'], songs['3/4'], songs['pickup'], songs['capo'], _chord_song(songs['4/4'], ARP_EXPR_CHORDS),
            _chord_song(songs['4/4'], ARP_EXPR_HARMONIC_CHORDS)]


def test_arp_grace_takes_a_scale_tone_inside_the_shape():
    n = AR.Note(Fr(0), Fr(1), 66, 5, 2)                                    # F# on the high E string
    shape = (-1, -1, 3, 2, 1, 2)
    scale = set(AR.MAJOR_SCALE)                                            # C major
    assert AR._arp_grace(n, scale, shape, 0, False) == 1                   # F, inside the shape
    assert AR._arp_grace(n, scale, shape, 0, True) == 0                    # the open E preferred
    assert AR._arp_grace(n, scale, (-1, -1, 0, 2, 3, 2), 0, False) == 0    # F at fret 1 lies below the D shape
    d = AR.Note(Fr(0), Fr(1), 62, 4, 3)                                    # D on the B string: C# off the scale,
    assert AR._arp_grace(d, scale, (-1, -1, 0, 2, 3, 2), 0, False) is None  # C below the shape
    assert AR._arp_grace(n, scale, (-1, -1, 3, 2, 1, 2), 2, False) is None  # nothing below the capo


def test_arp_expr_keeps_rhythm_arps_part_outside_the_ornaments(songs, monkeypatch):
    for gap in (AR.ARP_EXPR_GAP, 0):
        monkeypatch.setattr(AR, 'ARP_EXPR_GAP', gap)
        for song in _arp_expr_cases(songs):
            arp, expr = AR.build_rhythm_arp(song), AR.build_rhythm_arp_expr(song)
            assert expr.name == 'rhythm_arp_expr'
            assert expr.capo == arp.capo
            assert expr.templates == arp.templates
            assert expr.regions == arp.regions
            orn = _ornaments(arp, expr)
            kinds = [k for k, _n, _ns in orn]
            assert expr.info['ornament_bars'] == len(orn)
            assert expr.info['notes'] == len(expr.notes)
            assert [expr.info[k] for k in ('hammer_ons', 'pull_offs', 'slides', 'vibrato', 'harmonics')] == [
                kinds.count(k) for k in ('hammer', 'pull', 'slide', 'vibrato', 'harmonic')]


def test_arp_expr_ornaments_are_one_string_scale_tone_graces_in_the_shape(songs, monkeypatch):
    monkeypatch.setattr(AR, 'ARP_EXPR_GAP', 0)
    seen = set()
    for song in _arp_expr_cases(songs):
        arp, expr = AR.build_rhythm_arp(song), AR.build_rhythm_arp_expr(song)
        capo = expr.capo
        for kind, n, ns in _ornaments(arp, expr):
            seen.add(kind)
            if kind == 'harmonic':                                         # checked in _ornaments and its own test
                continue
            s, e, cid = _region(expr, n.start)
            assert e - s >= pulse_length(song.measure_at(n.start).ts)
            assert n.fret > capo   # never on an open shape note
            if kind == 'vibrato':
                assert ns[0].vibrato
                continue
            grace = ns[0] if kind in ('hammer', 'slide') else ns[1]
            shape = ns[1] if kind in ('hammer', 'slide') else ns[0]
            assert shape == replace(n, start=shape.start, end=shape.end, legato=kind == 'hammer', slide=kind == 'slide')
            assert grace.midi == n.midi - (n.fret - grace.fret)
            assert grace.finger == (n.finger if grace.fret > capo else -1)
            assert not grace.slide
            assert not grace.vibrato
            assert grace.legato == (kind == 'pull')
            if kind == 'slide':
                assert grace.fret == n.fret - 2 > capo
                assert n.start == s
                continue
            fretted = [f for f in expr.templates[cid].frets if f > capo]
            assert 1 <= n.fret - grace.fret <= 2
            assert grace.midi % 12 in AR._key_scale(song, n.start)
            assert grace.fret == capo or min(fretted) <= grace.fret <= max(fretted)
    assert seen == {'hammer', 'pull', 'slide', 'vibrato', 'harmonic'}


def test_arp_expr_density(songs, monkeypatch):
    for song in _arp_expr_cases(songs):
        arp, expr = AR.build_rhythm_arp(song), AR.build_rhythm_arp_expr(song)
        starts = [vm.start for vm in song.measures]
        bars = [bisect.bisect_right(starts, n.start) - 1 for _k, n, _ns in _ornaments(arp, expr)]
        assert all(b - a > AR.ARP_EXPR_GAP for a, b in zip(bars, bars[1:]))      # one per bar, a plain bar between
    monkeypatch.setattr(AR, 'ARP_EXPR_GAP', 0)
    song = _chord_song(songs['4/4'], ARP_EXPR_CHORDS)
    kinds = [k for k, _n, _ns in _ornaments(AR.build_rhythm_arp(song), AR.build_rhythm_arp_expr(song))]
    assert len(kinds) == 4
    assert all(a != b for a, b in zip(kinds, kinds[1:]))  # another kind where the bar has one
    short = _chord_song(songs['4/4'], [(Fr(k, 2), (2, 7)[k % 2], '') for k in range(32)])
    assert AR.build_rhythm_arp_expr(short).info['ornament_bars'] == 0          # none in a region shorter than a beat


def test_arp_expr_harmonic_candidates_are_open_closing_plucks(songs):
    """A pluck may become a harmonic exactly when it is open and closes a section (or the song), or is the last pluck of
    a chord lasting a bar or more; such a pluck takes no other ornament."""
    seen = 0
    for song in _arp_expr_cases(songs):
        arp = AR.build_rhythm_arp(song)
        ctx = AR._arp_context(song, arp)
        assert ctx['section_last'][-1]
        assert ctx['last_in_region'][-1]
        for i, n in enumerate(arp.notes):
            s, e, _c = _region(arp, n.start)
            nxt = arp.notes[i + 1] if i + 1 < len(arp.notes) else None
            assert ctx['last_in_region'][i] == (nxt is None or _region(arp, nxt.start) != (s, e, _c))
            closing = ctx['section_last'][i] or (ctx['last_in_region'][i]
                                                 and e - s >= bar_length(song.measure_at(n.start).ts))
            cands = AR._arp_candidates(song, arp, i, ctx)
            if n.fret == arp.capo and closing:
                assert cands == [('harmonic', arp.capo + 12)]
                seen += 1
            else:
                assert 'harmonic' not in [k for k, _g in cands]
    assert seen


def test_arp_expr_harmonic_gap(songs, monkeypatch):
    """Harmonics are rarer than the other kinds: ARP_EXPR_HARMONIC_GAP bars at least from one to the next."""
    song = _chord_song(songs['4/4'], ARP_EXPR_HARMONIC_CHORDS)
    counts = {}
    for gap in (0, 3):
        monkeypatch.setattr(AR, 'ARP_EXPR_HARMONIC_GAP', gap)
        part = AR.build_rhythm_arp_expr(song)
        starts = [vm.start for vm in song.measures]
        bars = [bisect.bisect_right(starts, n.start) - 1 for n in part.notes if n.harmonic]
        assert all(b - a >= gap for a, b in zip(bars, bars[1:]))
        assert part.info['harmonics'] == len(bars)
        counts[gap] = len(bars)
    assert counts == {0: 2, 3: 1}


def test_arp_expr_registry_entry():
    v = VR.VARIANTS['rhythm_arp_expr']
    assert v.instrument == 'rhythm'
    assert v.sections
    assert v.xml_slot == VR.VARIANTS['rhythm_arp'].xml_slot
    assert v.default_tone == 'guitar_fingerpick'
    assert v.intro == {'H': 'Ritmus: fingerstyle, fogásokkal, díszített',
                       'E': 'Rhythm: fingerstyle, chord shapes, expressive',
                       'X': 'Rhythmus: Fingerstyle, Griffbilder, ausdrucksvoll'}
    keys = list(VR.VARIANTS)
    assert keys.index('rhythm_arp_expr') == keys.index('rhythm_arp') + 1


def test_xml_and_audio_of_the_arp_expr_part(songs, tmp_path, monkeypatch):
    monkeypatch.setattr(AR, 'ARP_EXPR_GAP', 0)
    song = _chord_song(songs['4/4'], ARP_EXPR_CHORDS)
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_rhythm_arp_expr(song)
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    assert 'fingerPicking="1"' in text
    root = ET.fromstring(text)
    notes = root.findall('levels/level/notes/note')
    assert any(n.get('hammerOn') == '1' for n in notes)
    assert any(n.get('pullOff') == '1' for n in notes)
    assert any(n.get('slideTo') != '-1' for n in notes)
    assert any(n.get('vibrato') != '0' for n in notes)
    assert root.findall('levels/level/handShapes/handShape')
    p = tmp_path / '001_rhythm_arp_expr.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    out = AU.synth_part(part, tl, 8000)
    for n in part.notes[:3]:
        t = float(tl.plan.time_at(n.start))
        assert abs(out[int((t + 0.02) * 8000):int((t + 0.1) * 8000)]).max() > 0.01


def test_xml_and_audio_of_the_arp_expr_harmonics(songs, tmp_path):
    song = _chord_song(songs['4/4'], ARP_EXPR_HARMONIC_CHORDS)
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_rhythm_arp_expr(song)
    harmonics = [n for n in part.notes if n.harmonic]
    assert harmonics
    assert part.info['harmonics'] == len(harmonics)
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    notes = ET.fromstring(text).findall('levels/level/notes/note')
    frets = [n.get('fret') for n in notes if n.get('harmonic') == '1']             # once per verse of the plan
    assert frets
    assert set(frets) == {'12'}
    assert len(frets) % len(harmonics) == 0
    p = tmp_path / '001_rhythm_arp_expr.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    out = AU.synth_part(part, tl, 8000)
    for n in harmonics:
        t = float(tl.plan.time_at(n.start))
        assert abs(out[int((t + 0.02) * 8000):int((t + 0.1) * 8000)]).max() > 0.01
