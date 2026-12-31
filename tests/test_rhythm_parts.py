"""Power chord and fingerstyle rhythm parts, the walking bass line, the minimax fingering and the clean tones."""
import re
import xml.etree.ElementTree as ET
from fractions import Fraction as Fr

import pytest

import check_rs
import score2bass as S2B
from conftest import build_score, default_rhythms, make_plan, package_basses
from sjjrs import arrange as AR
from sjjrs import chords as CH
from sjjrs import packages as PK
from sjjrs import rsxml
from sjjrs import variants as VR
from sjjrs.score import SongScore


def make_song(tmp_path, number, **kw):
    return SongScore(build_score(tmp_path / f'{number:03d}_x.musicxml', **kw), {'title': 'Dal', 'lyric_lines': 2})


@pytest.fixture(scope='module')
def songs(tmp_path_factory):
    d = tmp_path_factory.mktemp('rhythm_parts')
    return {'4/4': make_song(d, 44), '3/4': make_song(d, 34, ts='3/4'), '6/8': make_song(d, 68, ts='6/8'),
            'pickup': make_song(d, 99, pickup=True)}


def test_power_shape_puts_the_root_on_the_lower_neck():
    assert AR.power_shape(0) == ((-1, 3, 5, 5, -1, -1), (-1, 1, 3, 4, -1, -1))      # C on the A string, not fret 8 of the low E
    assert AR.power_shape(4) == ((0, 2, 2, -1, -1, -1), (-1, 1, 2, -1, -1, -1))     # E: the open low string
    assert AR.power_shape(7)[0] == (3, 5, 5, -1, -1, -1)                            # G on the low E
    for root in range(12):
        frets, _ = AR.power_shape(root)
        played = [i for i, f in enumerate(frets) if f >= 0]
        pcs = [(CH.OPEN[i] + frets[i]) % 12 for i in played]
        assert pcs == [root, (root + 7) % 12, root]
        assert max(frets) <= 10


def test_power_chord_part_follows_the_roots_with_one_strum_per_beat(songs):
    part = AR.build_rhythm_power(songs['4/4'])
    assert part.name == 'rhythm_power'
    assert part.capo == 0
    assert [t.name for t in part.templates] == ['C5', 'G5', 'F5']                    # the slash chord F/A is F5, Cmaj7 reuses C5
    assert len(part.strums) == 16
    assert len(part.regions) == 4
    assert [float(s.start) for s in part.strums[:5]] == [0, 1, 2, 3, 4]
    assert part.info['distinct_chords'] == 3


def test_fingerstyle_part_picks_the_bass_first_and_stays_in_the_chord(songs):
    song = songs['4/4']
    part = AR.build_rhythm_finger(song)
    full = AR.build_rhythm(song, False)
    assert part.capo == full.capo
    assert part.strums == []
    assert len(part.regions) == 4
    assert len(part.notes) == 32                                  # two plucks per beat
    first = part.notes[0]
    tpl = part.templates[part.regions[0][2]]
    assert first.start == 0
    assert first.string == min(i for i, f in enumerate(tpl.frets) if f >= 0)    # the bass string
    for n in part.notes:
        assert n.midi == CH.OPEN[n.string] + (n.fret if n.fret else part.capo)
        assert any(r[0] <= n.start < r[1] for r in part.regions)
    # beat 3 of a 4/4 bar plays the alternate bass: a lower string than the pluck before it
    assert part.notes[4].start == 2
    assert part.notes[4].string < part.notes[3].string


@pytest.mark.parametrize('meter,per_beat', [('3/4', 2), ('6/8', 3), ('pickup', 2)])
def test_fingerstyle_grid_follows_the_meter(songs, meter, per_beat):
    grid = AR.finger_grid(songs[meter])
    assert grid[0][3] == per_beat
    assert all(b[0] - a[0] >= 0 and b[0] - a[0] <= Fr(1, 2) for a, b in zip(grid, grid[1:]))
    part = AR.build_rhythm_finger(songs[meter])
    assert part.notes
    assert all(n.end > n.start for n in part.notes)


def test_fingerstyle_pickup_counts_from_the_end_of_the_bar(songs):
    grid = AR.finger_grid(songs['pickup'])
    assert float(grid[0][0]) == 0.0
    assert [g[2] for g in grid[:4]] == [6, 7, 0, 1]      # the pickup is the last beat of a bar


def test_walking_bass_plays_root_fifth_and_an_approach_note(songs):
    part = AR.build_walk(songs['4/4'])
    assert part.name == 'bass_walk'
    assert part.strings == 4
    assert part.open == [28, 33, 38, 43]
    pitches = [n.midi for n in part.notes]
    assert pitches[:4] == [36, 43, 36, 32]                       # C: root, fifth, root, a half step above the next root G (31)
    assert pitches[4:8] == [31, 38, 31, 32]                      # G7: root, fifth, root, a half step below A (F/A)
    assert part.info['approach_notes'] == 3
    assert part.info['drop_d'] is False
    assert part.info['octave_shift'] == 0
    assert all(n.midi >= 28 and n.midi <= 43 + 17 for n in part.notes)
    assert all(a.end <= b.start for a, b in zip(part.notes, part.notes[1:]))


def test_walking_bass_slash_chord_alternates_with_the_chord_root(songs):
    pitches = [n.midi for n in AR.build_walk(songs['4/4']).notes]
    assert pitches[8:12] == [33, 29, 33, 35]                      # F/A: the bass A, the root F below it, ... approach to C


def test_walking_bass_has_no_notes_without_chords():
    class Song:
        chords = []
    part = AR.build_walk(Song)
    assert part.notes == []
    assert part.info['notes'] == 0


def test_red_colour_has_the_walking_bass_as_main_and_drop_d_as_bonus(songs):
    parts = AR.bass_parts(songs['4/4'])
    assert (parts['bass_walk'].info['colour'], parts['bass_walk'].info['slot']) == ('green', 'bonus')   # a reserve
    assert package_basses(list(parts))['red'][0] == 'bass_walk'
    assert PK.keys(_package('red')['bass']) == ['bass_walk', 'bass_dropd', 'bass', 'bass_high']


def test_xml_of_the_new_parts(songs, tmp_path):
    song = songs['4/4']
    tl = rsxml.Timeline(song, make_plan(song))
    power = rsxml.instrument_xml(AR.build_rhythm_power(song), tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    props = re.search(r'<arrangementProperties ([^/]*)/>', power).group(1)
    assert 'powerChords="1"' in props
    assert 'fingerPicking="0"' in props
    finger = rsxml.instrument_xml(AR.build_rhythm_finger(song), tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 0, 1)
    props = re.search(r'<arrangementProperties ([^/]*)/>', finger).group(1)
    assert 'fingerPicking="1"' in props
    assert 'powerChords="0"' in props
    assert 'bonusArr="1"' in props
    root = ET.fromstring(finger)
    assert root.findall('levels/level/handShapes/handShape')
    assert root.findall('levels/level/notes/note')
    assert not root.findall('levels/level/chords/chord')
    for name, text in (('power', power), ('finger', finger)):                     # an arpeggio's hand shape holds notes, not chords
        p = tmp_path / f'001_{name}.xml'
        p.write_text(text, encoding='utf-8')
        assert check_rs.check_instrument(p) == []


def test_arpeggio_part_is_the_fingerstyle_part_with_arp_shapes_and_fingers(songs):
    song = songs['4/4']
    finger, arp = AR.build_rhythm_finger(song), AR.build_rhythm_arp(song)
    assert arp.name == 'rhythm_arp'
    assert [(n.start, n.end, n.midi, n.string, n.fret) for n in arp.notes] == \
        [(n.start, n.end, n.midi, n.string, n.fret) for n in finger.notes]
    assert arp.regions == finger.regions
    assert arp.capo == finger.capo
    assert arp.info == finger.info
    assert all(t.arp for t in arp.templates)
    assert not any(t.arp for t in finger.templates)
    assert all(n.finger == -1 for n in finger.notes)
    for n in arp.notes:
        cid = next(c for s, e, c in arp.regions if s <= n.start < e)
        assert n.finger == arp.templates[cid].fingers[n.string]
        assert (n.finger == -1) == (n.fret == arp.capo)            # an open (capo) string has no finger
    assert {n.finger for n in arp.notes} - {-1}                      # some notes are fretted


def test_xml_of_the_arpeggio_part(songs, tmp_path):
    song = songs['4/4']
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_rhythm_arp(song)
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    assert 'fingerPicking="1"' in re.search(r'<arrangementProperties ([^/]*)/>', text).group(1)
    root = ET.fromstring(text)
    for t, el in zip(part.templates, root.findall('chordTemplates/chordTemplate')):
        assert el.get('chordName') == t.name
        assert el.get('displayName') == t.name + '-arp'
    hands = [int(n.get('leftHand')) for n in root.findall('levels/level/notes/note')]
    one_pass = [n.finger for n in sorted(part.notes, key=lambda n: n.start)]
    assert hands == one_pass * (len(hands) // len(one_pass))        # every verse of the plan
    assert len(hands) >= len(one_pass)
    p = tmp_path / '001_rhythm_arp.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def _stab_pitches(part, strum):
    return [CH.OPEN[s] + f for s, f in enumerate(part.templates[strum.chord].frets) if f >= 0]


def test_walk_comp_plays_the_walking_note_on_beats_1_and_3_and_stabs_between(songs):
    part = AR.build_rhythm_walk_comp(songs['4/4'])
    assert part.name == 'rhythm_walk_comp'
    assert part.strings == 6
    assert part.capo == 0
    assert [float(n.start) for n in part.notes] == [0, 2, 4, 6, 8, 10, 12, 14]
    assert [float(s.start) for s in part.strums] == [1, 3, 5, 7, 9, 11, 13, 15]
    assert all(s.end - s.start <= 1 for s in part.strums)                    # a short stab, one pulse at most
    walk = [n.midi for n in AR.build_walk(songs['4/4']).notes]
    # beat 1: the root; beat 3: the approach note before a different bass note (build_walk's beat 4), an octave up
    assert [n.midi for n in part.notes][:4] == [walk[0] + 12, walk[3] + 12, walk[4] + 12, walk[7] + 12]
    assert [n.midi for n in part.notes][:2] == [48, 44]                      # C, then a half step above the next root G
    events = sorted([(n.start, n.end) for n in part.notes] + [(s.start, s.end) for s in part.strums])
    assert all(a[1] <= b[0] for a, b in zip(events, events[1:]))            # no overlap
    assert part.info['notes'] == 8
    assert part.info['stabs'] == 8
    assert part.info['missing_stabs'] == 0


def test_walk_comp_stabs_are_triads_in_reach_of_the_bass_note(songs):
    part = AR.build_rhythm_walk_comp(songs['4/4'])
    tl = AR.chord_timeline(songs['4/4'], False)
    for st in part.strums:
        spec = next(sp for s, e, sp, _ in tl if s <= st.start < e)
        tpl = part.templates[st.chord]
        assert tpl.name == next(nm for s, e, _, nm in tl if s <= st.start < e)
        assert {p % 12 for p in _stab_pitches(part, st)} == set(AR.triad_pitches(spec))     # root, third, fifth
        assert all(f == -1 for f in tpl.frets[:3])
        assert max(tpl.frets) <= 12               # G-B-E only
        bass = max((n for n in part.notes if n.start < st.start), key=lambda n: n.start)
        assert AR.in_reach(tpl.frets, bass.fret)
        fingers, barre = AR.triad_fingers(tpl.frets)
        assert tpl.fingers == fingers
        assert tpl.barre == barre
    for n in part.notes:
        assert n.string <= 3
        assert n.midi == CH.OPEN[n.string] + n.fret      # E, A, D, G strings
    assert part.info['highest_fret'] <= 12


def test_walk_comp_first_note_of_a_region_is_its_root(songs):
    song = songs['4/4']
    part = AR.build_rhythm_walk_comp(song)
    for s, _e, sp, _ in AR.chord_timeline(song, False):
        first = next(n for n in part.notes if n.start == s)
        assert first.midi == AR._walk_pitch(sp.bass) + 12


def test_walk_comp_meters(songs):
    waltz = AR.build_rhythm_walk_comp(songs['3/4'])
    assert [float(n.start) for n in waltz.notes] == [0, 3, 6, 9]                 # 3/4: beat 1 only
    assert [float(s.start) for s in waltz.strums][:4] == [1, 2, 4, 5]           # stabs on beats 2 and 3
    assert [n.midi for n in waltz.notes] == [48, 43, 45, 48]                    # one bass beat per chord: its root
    jig = AR.build_rhythm_walk_comp(songs['6/8'])
    assert [float(n.start) for n in jig.notes][:1] == [0]
    assert float(jig.strums[0].start) == 1.5   # 6/8: pulse 1, pulse 2
    assert jig.strums[0].end - jig.strums[0].start == Fr(3, 2)
    beats = AR.comp_beats(songs['6/8'])
    assert beats[:2] == [(0, Fr(3, 2), True), (Fr(3, 2), Fr(3, 2), False)]


def test_walk_comp_beats_of_two_and_four_beat_meters():
    def song(ts, length):
        m = type('M', (), {'ts': ts, 'vidx': 0, 'start': Fr(0), 'end': Fr(length), 'length': Fr(length)})
        return type('Song', (), {'measures': [m]})
    assert AR.comp_beats(song((2, 2), 4)) == [(0, 2, True), (2, 2, False)]
    assert AR.comp_beats(song((4, 2), 8)) == [(0, 2, True), (2, 2, False), (4, 2, True), (6, 2, False)]
    assert [b for _t, _l, b in AR.comp_beats(song((2, 4), 2))] == [True, False]
    assert [b for _t, _l, b in AR.comp_beats(song((5, 4), 5))] == [True, False, False, False, False]


def test_walk_comp_pickup_counts_from_the_end_of_the_bar(songs):
    beats = AR.comp_beats(songs['pickup'])
    assert (beats[0][0], beats[0][2]) == (0, False)                     # the pickup beat is beat 4: a stab position
    part = AR.build_rhythm_walk_comp(songs['pickup'])
    assert part.notes[0].start == AR.chord_timeline(songs['pickup'], False)[0][0]


def test_walk_comp_stab_falls_back_to_two_tones_out_of_reach(monkeypatch):
    c = {0, 4, 7}
    shape, tones = AR.comp_stab(c, 3, None)
    assert tones == 3
    assert AR.in_reach(shape, 3)
    assert AR.comp_stab(c, 3, (-1, -1, -1, 5, 5, 3)) == (AR.next_triad((-1, -1, -1, 5, 5, 3),
                                                                     [fr for fr in AR.triad_shapes(c) if AR.in_reach(fr, 3)]), 3)
    dyads = AR.comp_dyads(c)
    assert all(sum(f >= 0 for f in fr) == 2 and max(fr) <= 12 for fr in dyads)
    assert all(len({(CH.OPEN[s] + f) % 12 for s, f in enumerate(fr) if f >= 0}) == 2 for fr in dyads)
    monkeypatch.setattr(AR, 'triad_shapes', lambda pcs, max_fret=12: [])
    shape, tones = AR.comp_stab(c, 7, None)
    assert tones == 2
    assert AR.in_reach(shape, 7)
    assert sum(f >= 0 for f in shape) == 2
    assert AR.comp_stab(set(), 7, None) == (None, 0)


def test_walk_comp_counts_two_tone_and_missing_stabs(songs, monkeypatch):
    monkeypatch.setattr(AR, 'triad_shapes', lambda pcs, max_fret=12: [])
    part = AR.build_rhythm_walk_comp(songs['4/4'])
    assert part.info['two_tone_stabs'] == part.info['stabs'] == 8
    assert all(sum(f >= 0 for f in t.frets) == 2 for t in part.templates)
    monkeypatch.setattr(AR, 'comp_dyads', lambda pcs, max_fret=12: [])
    part = AR.build_rhythm_walk_comp(songs['4/4'])
    assert part.strums == []
    assert part.info['missing_stabs'] == 8
    assert len(part.notes) == 8


def test_walk_comp_raises_the_fret_cap_for_a_high_note(songs, monkeypatch):
    real = AR.comp_events

    def high(song):
        ev = real(song)
        return [(s, e, k, 64 if k == 'bass' and i == 0 else v, sp, nm) for i, (s, e, k, v, sp, nm) in enumerate(ev)]
    monkeypatch.setattr(AR, 'comp_events', high)
    part = AR.build_rhythm_walk_comp(songs['4/4'])
    assert part.notes[0].midi == 64
    assert part.notes[0].string == 3
    assert part.notes[0].fret == 9


def test_walk_comp_needs_chords():
    class Song:
        chords = []
    assert AR.build_rhythm_walk_comp(Song) is None
    assert VR.VARIANTS['rhythm_walk_comp'].build(Song) is None


def test_walk_comp_registry_entry(songs):
    v = VR.VARIANTS['rhythm_walk_comp']
    assert v.instrument == 'rhythm'
    assert v.sections
    assert v.tone == 'lead_jazz'
    assert v.xml_slot == 'main'
    assert v.intro['E'] == 'Rhythm: walking bass with chords'
    assert v.build(songs['4/4']).name == 'rhythm_walk_comp'


def test_xml_and_audio_of_the_walk_comp_part(songs, tmp_path):
    from sjjrs import audio as AU
    song = songs['4/4']
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_rhythm_walk_comp(song)
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    root = ET.fromstring(text)
    assert root.findall('levels/level/notes/note')
    assert root.findall('levels/level/chords/chord')
    p = tmp_path / '001_rhythm_walk_comp.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    out = AU.synth_part(part, tl, 8000)
    t0 = float(tl.plan.time_at(0))
    assert abs(out[int((t0 + 0.02) * 8000):int((t0 + 0.3) * 8000)]).max() > 0.01      # the first walking note sounds
    strum = float(tl.plan.time_at(part.strums[0].start))
    assert abs(out[int((strum + 0.05) * 8000):int((strum + 0.3) * 8000)]).max() > 0.01


def test_fingering_stays_in_one_position_when_the_notes_allow_it():
    pitches = [28, 40, 28, 40, 28, 47, 47, 35]
    path = S2B.assign_frets(pitches, S2B.STD_TUNING, 17)
    assert [S2B.STD_TUNING[s - 1] + f for s, f in path] == pitches
    fretted = [f for _, f in path if f]
    assert max(fretted) - min(fretted) <= S2B.HAND_REACH


def test_clean_tones_are_in_every_project():
    tones = PK.default()['tones']
    clean = [tones['lead_clean']['gear'], tones['rhythm_clean']['gear']]
    assert [t['Key'] for t in clean] == ['lead_clean', 'rhythm_clean']
    for t in clean:      # official clean tones: a clean descriptor, no pedal in front of the amp (no distortion)
        assert t['ToneDescriptors'] == ['$[35720]CLEAN']
        assert set(t['GearList']) >= {'Amp', 'Cabinet'}
        assert not any(k.startswith('PrePedal') and v for k, v in t['GearList'].items())
        amp = t['GearList']['Amp']
        assert all(k.startswith(amp['Key']) for k in amp['KnobValues'])


def _package(pid):
    return next(p for p in PK.default()['packages'] if p['id'] == pid)


def _slots(**keys):
    """Resolved slots {instrument: entries} of the variant keys `keys` per instrument, with their default tones."""
    return {inst: [PK.entry(k) for k in ks] for inst, ks in keys.items()}


def _red_slots():
    return _slots(lead=['lead'], rhythm=['rhythm', 'rhythm_simple'], bass=['bass_walk', 'bass_dropd'])


def test_arrangement_lists_per_colour_name_the_rhythm_parts():
    assert default_rhythms('green') == ('rhythm_power', 'rhythm_bassline_chords')
    assert default_rhythms('blue') == ('rhythm', 'rhythm_simple')
    assert default_rhythms('yellow') == ('rhythm_voices_simple', 'rhythm_voices')     # four-part songs; the lead
    assert default_rhythms('red') == ('rhythm_voices', 'rhythm_voices_bass')          # sheets play the reserves
    assert AR.vocals_file(7, '') == '007_vocals.xml'                # the package in the song folder itself
    assert AR.vocals_file(7, 'green') == '007_vocals_green.xml'
    assert AR.package_file(7, 'cover', 'red', 'png') == '007_cover_red.png'
    lines = AR.intro_lines(_package('red'), _red_slots())
    assert lines[:2] == ['Piros csomag', 'Lead: dallam / indie pop']
    assert lines[-1] == 'Basszus2: mély oktáv, drop D / 70s soft rock'
    assert len(lines) == 6


def test_resolve_gives_a_colour_the_basses_of_blue_when_it_has_none():
    keys = ['bass', 'bass_high', 'bass_melody', 'bass_walk', 'bass_dropd']
    out = package_basses(keys)
    assert out == {'blue': ['bass', 'bass_high'], 'green': ['bass_high', 'bass_walk'], 'yellow': ['bass_melody'],
                   'red': ['bass_walk', 'bass_dropd'], 'purple': ['bass_melody'], 'orange': ['bass_walk', 'bass'],
                   'brown': ['bass', 'bass_high'], 'white': ['bass', 'bass_high'], 'black': ['bass'], 'teal': ['bass', 'bass_high'],
                   'pink': ['bass_walk', 'bass'], 'sky': ['bass', 'bass_high'], 'khaki': ['bass', 'bass_high'],
                   'slate': ['bass', 'bass_high'], 'mint': ['bass', 'bass_high'],
                   'lavender': ['bass', 'bass_high'], 'coral': ['bass_walk', 'bass'], 'olive': ['bass'],
                   'lime': ['bass', 'bass_high']}   # the reserves move up; sky, khaki ... lavender and lime: blue's
    assert package_basses([*keys, 'bass_chords'])['green'] == ['bass_chords', 'bass_high']
    assert package_basses(['bass_high'])['green'] == ['bass_high']
    assert package_basses(['bass_high'])['red'] == ['bass_high']                # no walking line: red's reserve
    assert package_basses(['bass_melody']) == {c: ['bass_melody'] for c in (
        'blue', 'green', 'yellow', 'red', 'purple', 'orange', 'brown', 'white', 'black', 'teal', 'pink', 'sky', 'khaki',
        'slate', 'mint', 'lavender', 'coral', 'olive', 'lime')}   # blue has none: the yellow one
    assert package_basses([]) == {}                                              # nothing to play: no package at all
    one = dict(PK.default(), packages=[_package('red')])                           # another configuration
    assert package_basses(['bass_walk', 'bass_melody'], one) == {'red': ['bass_walk']}


def test_intro_lines_are_in_the_language_of_the_edition():
    red, slots = _package('red'), _red_slots()
    assert AR.intro_lines(red, slots, 'E') == [
        'Red package', 'Lead: melody / indie pop', 'Rhythm: printed chords / 70s reggae', 'Rhythm2: simple chords / 60s folk rock',
        'Bass: fifths, walking line / 70s country rock', 'Bass2: low octave, drop D / 70s soft rock']
    assert AR.intro_lines(red, slots, 'X')[:2] == ['Rotes Paket', 'Lead: Melodie / indie pop']
    assert AR.intro_lines(red, slots) == AR.intro_lines(red, slots, 'H')


def test_intro_lines_follow_the_resolved_slots():
    slots = _slots(lead=['lead'], rhythm=['rhythm_power'], bass=['bass_high', 'bass'])   # order as given
    assert AR.intro_lines(_package('blue'), slots, 'E') == [
        'Blue package', 'Lead: melody / indie pop', 'Rhythm: power chords / 70s hard rock',
        'Bass: written octave / 70s soft rock', 'Bass2: low octave / 70s soft rock']    # the prefix follows the place


def test_every_package_has_a_heading_in_every_edition():
    for p in PK.default()['packages']:
        assert all(p['heading'][lang] for lang in PK.EDITIONS)


# --------------------------------------------------------------------------- rhythm_ska

class _Bar:
    def __init__(self, ts, start, length, vidx):
        self.ts, self.start, self.length, self.vidx = ts, Fr(start), Fr(length), vidx
        self.end = self.start + self.length


def _bars(ts, pickup=False):
    full = Fr(ts[0] * 4, ts[1])
    first = [_Bar(ts, 0, 1, 0)] if pickup else []
    t = Fr(1) if pickup else Fr(0)
    return type('Song', (), {'measures': first + [_Bar(ts, t + i * full, full, len(first) + i) for i in range(2)]})


@pytest.mark.parametrize('ts, mode, first_bar, length', [
    ((4, 4), 'offbeat', [0.5, 1.5, 2.5, 3.5], 0.25),
    ((4, 4), 'backbeat', [1, 3], 0.25),
    ((3, 4), 'offbeat', [0.5, 1.5, 2.5], 0.25),
    ((3, 4), 'backbeat', [1, 2], 0.25),
    ((2, 2), 'offbeat', [1, 3], 0.5),
    ((2, 2), 'backbeat', [2], 0.5),
    ((6, 8), 'offbeat', [0.5, 1, 2, 2.5], 0.375),
    ((6, 8), 'backbeat', [1.5], 0.375),
    ((9, 8), 'backbeat', [1.5, 3], 0.375),
    ((12, 8), 'backbeat', [1.5, 4.5], 0.375),
])
def test_ska_stroke_grid_of_every_meter(ts, mode, first_bar, length):
    song = _bars(ts)
    full = float(Fr(ts[0] * 4, ts[1]))
    strokes = AR.ska_strokes(song, mode)
    assert [float(t) for t, _ln in strokes] == first_bar + [t + full for t in first_bar]
    assert {float(ln) for _t, ln in strokes} == {length}
    if mode == 'offbeat':                                                    # nothing on the beats
        beats = {float(i * AR.pulse_length(ts) if ts[1] == 8 else i * Fr(4, ts[1])) for i in range(8)}
        assert not {float(t) % full for t, _ln in strokes} & beats


def test_ska_strokes_count_a_pickup_from_its_end():
    assert [float(t) for t, _ln in AR.ska_strokes(_bars((4, 4), True), 'offbeat')][:2] == [0.5, 1.5]   # the "and" of 4
    assert [float(t) for t, _ln in AR.ska_strokes(_bars((4, 4), True), 'backbeat')][:2] == [0, 2]      # beat 4, then 2


@pytest.mark.parametrize('ts, seconds, mode', [((4, 4), 0.59, 'offbeat'), ((4, 4), 0.6, 'backbeat'),
                                               ((4, 4), None, 'backbeat'), ((6, 8), 0.85, 'offbeat'),
                                               ((6, 8), 0.95, 'backbeat'), ((2, 2), 0.4, 'offbeat')])
def test_ska_mode_by_the_recording_tempo_per_quarter(ts, seconds, mode):
    assert AR.SKA_OFFBEAT_QUARTER == 0.6
    song = type('Song', (), {'beat_seconds': seconds, 'first_ts': ts})
    assert AR.ska_mode(song) == mode


def _ska_check(part, song):
    assert part.name == 'rhythm_ska'
    assert part.strings == 6
    assert part.capo == 0
    assert not part.sustain
    assert part.notes == []
    assert all(s.up for s in part.strums)
    assert all(s.end - s.start <= Fr(1, 4) for s in part.strums)                       # short: the choked skank
    prev = None
    for s, _e, sp, _nm in AR.chord_timeline(song, False):                              # voice leading: next_triad
        prev = AR.next_triad(prev, AR.triad_shapes(AR.triad_pitches(sp)))
        tpl = part.templates[next(c for rs, _re, c in part.regions if rs == s)]
        assert tpl.frets == prev
        assert max(tpl.frets) <= 12
        assert [i for i, f in enumerate(tpl.frets) if f >= 0] == [3, 4, 5]
    for st in part.strums:
        s, e, cid = part.regions[st.region]
        assert s <= st.start < e
        assert st.end <= e
        assert st.chord == cid


def test_ska_backbeat_on_a_slow_or_unknown_tempo(songs):
    song = songs['4/4']
    assert getattr(song, 'beat_seconds', None) is None
    part = AR.build_rhythm_ska(song)
    _ska_check(part, song)
    assert [float(s.start) for s in part.strums] == [1, 3, 5, 7, 9, 11, 13, 15]
    assert part.info == {'mode': 'backbeat', 'strokes': 8, 'chords': 4, 'skipped': 0}


def test_ska_offbeat_on_a_fast_tempo(songs, monkeypatch):
    song = songs['4/4']
    monkeypatch.setattr(song, 'beat_seconds', 0.45, raising=False)
    part = AR.build_rhythm_ska(song)
    _ska_check(part, song)
    assert [float(s.start) for s in part.strums] == [i + 0.5 for i in range(16)]
    assert part.info == {'mode': 'offbeat', 'strokes': 16, 'chords': 4, 'skipped': 0}
    waltz = AR.build_rhythm_ska(songs['3/4'])
    assert waltz.info['mode'] == 'backbeat'
    assert [float(s.start) for s in waltz.strums][:4] == [1, 2, 4, 5]


def test_ska_region_without_a_grid_stroke_is_not_struck_on_the_beat(songs, monkeypatch):
    song = songs['4/4']
    real = AR.chord_timeline(song, False)
    (s0, e0, sp0, nm0), (_s1, _e1, sp1, nm1) = real[:2]
    short = [(s0, s0 + Fr(1, 2), sp1, nm1), (s0 + Fr(1, 2), s0 + Fr(5, 4), sp0, nm0)] + real[1:]
    monkeypatch.setattr(AR, 'chord_timeline', lambda _song, _simple: short)
    part = AR.build_rhythm_ska(song)
    assert part.regions[0][:2] == (Fr(1, 2), Fr(5, 4))                     # the first chord is skipped
    assert (part.strums[0].start, part.strums[0].end, part.strums[0].region) == (1, Fr(5, 4), 0)   # cut at its end
    assert part.strums[1].start == 5
    assert part.strums[1].region == 1           # beat 4 of bar 1 has no chord here
    assert part.info == {'mode': 'backbeat', 'strokes': 7, 'chords': 4, 'skipped': 1}
    assert part.templates[0].frets == AR.triad_shapes(AR.triad_pitches(sp0))[0]   # voice leading from the first played


def test_ska_strikes_every_region_at_its_start_when_the_grid_leaves_the_song_silent(songs, monkeypatch):
    monkeypatch.setattr(AR, 'ska_strokes', lambda _song, _mode: [])
    part = AR.build_rhythm_ska(songs['4/4'])
    assert [(float(s.start), float(s.end)) for s in part.strums] == [(0, 0.25), (4, 4.25), (8, 8.25), (12, 12.25)]
    assert part.info['chords'] == 4
    assert part.info['skipped'] == 0


def test_ska_needs_chords():
    class Song:
        chords = []
    assert AR.build_rhythm_ska(Song) is None
    assert VR.VARIANTS['rhythm_ska'].build(Song) is None


def test_ska_registry_entry(songs):
    v = VR.VARIANTS['rhythm_ska']
    assert v.instrument == 'rhythm'
    assert v.sections
    assert v.tone == 'rhythm_clean'
    assert v.xml_slot == 'main'
    assert (v.intro['H'], v.intro['E'], v.intro['X']) == ('Ritmus: ska', 'Rhythm: ska', 'Rhythmus: Ska')
    assert list(VR.VARIANTS).index('rhythm_ska') == list(VR.VARIANTS).index('rhythm_walk_comp') + 1
    assert v.build(songs['4/4']).name == 'rhythm_ska'


def test_xml_and_audio_of_the_ska_part(songs, tmp_path):
    from sjjrs import audio as AU
    song = songs['4/4']
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_rhythm_ska(song)
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    chords = ET.fromstring(text).findall('levels/level/chords/chord')
    assert chords
    assert all(c.get('strum') == 'up' for c in chords)
    assert all(float(n.get('sustain', 0)) == 0 for c in chords for n in c.findall('chordNote'))
    p = tmp_path / '001_rhythm_ska.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    out = AU.synth_part(part, tl, 8000)
    t0, t1 = float(tl.plan.time_at(part.strums[0].start)), float(tl.plan.time_at(part.strums[0].end))
    t2 = float(tl.plan.time_at(part.strums[1].start))
    assert abs(out[int((t0 + 0.02) * 8000):int(t1 * 8000)]).max() > 0.01              # the stroke sounds
    assert abs(out[int((t1 + 0.15) * 8000):int(t2 * 8000)]).max() < 1e-6                # and stops: short


# --------------------------------------------------------------------------- rhythm_funk

class _FunkSong:
    """A stand-in of two bars of `ts` (an optional one-quarter pickup): bar 1 'plain', bar 2 'busy' (section_halves of a
    song without sections), the tempo `beat_seconds` per pulse."""
    def __init__(self, ts, beat_seconds=None, pickup=False):
        self.measures = _bars(ts, pickup).measures
        self.beat_seconds = beat_seconds

    def measure_at(self, t):
        return next(vm for vm in self.measures if vm.start <= t < vm.end)


def _funk_bars(song):
    """The pattern string and the up strokes of every bar of funk_grid."""
    out = {}
    for t, mode, kind in AR.funk_grid(song):
        sym, up = AR.funk_symbol(song, mode, kind, t)
        bar = out.setdefault(song.measure_at(t).vidx, ['', ''])
        bar[0] += sym
        bar[1] += 'u' if up else 'd'
    return [tuple(out[k]) for k in sorted(out)]


@pytest.mark.parametrize('ts, seconds, mode, plain, busy', [
    ((4, 4), None, 'sixteenths', 'Sx.xxxSxxS.xx.xx', 'SxxxxxSxxSxSxxSx'),
    ((4, 4), 0.4, 'eighths', 'SxxSx.xx', 'SxxSxSxx'),
    ((3, 4), 0.6, 'sixteenths', 'Sx.xxxSxxS.x', 'SxxxxxSxxSxS'),
    ((3, 4), 0.4, 'eighths', 'SxxSx.', 'SxxSxS'),
    ((2, 4), None, 'sixteenths', 'Sx.xxxSx', 'SxxxxSxS'),
    ((2, 4), 0.4, 'eighths', 'Sxx.', 'SxxS'),
    ((6, 8), 0.9, 'sixteenths', 'S.xx.xxxS.xx', 'SxxSxxxxSx.S'),
    ((6, 8), 0.6, 'eighths', 'SxxxS.', 'SxxSxS'),
    ((12, 8), None, 'sixteenths', 'S.xx.xxxS.xx' * 2, 'SxxSxxxxSx.S' * 2),
    ((5, 4), None, 'sixteenths', 'Sx.xxxSxxS.xx.xxSx.x', 'SxxxxxSxxSxSxxSxSxxx'),   # the 4/4 cells, cycled
])
def test_funk_pattern_of_every_meter_in_both_modes(ts, seconds, mode, plain, busy):
    song = _FunkSong(ts, seconds)
    assert {m for _t, m, _k in AR.funk_grid(song)} == {mode}
    bars = _funk_bars(song)
    assert [b[0] for b in bars] == [plain, busy]
    assert all(b[1] == ('du' * 20)[:len(b[1])] for b in bars)                   # the hand moves down and up
    assert all(b[0][0] == 'S' for b in bars)                                    # the one always


def test_funk_grid_counts_a_pickup_from_its_end():
    song = _FunkSong((4, 4), None, pickup=True)
    assert [float(t) for t, _m, _k in AR.funk_grid(song)][:4] == [0, 0.25, 0.5, 0.75]
    assert _funk_bars(song)[0] == ('x.xx', 'dudu')                              # the fourth beat of the plain bar


def test_funk_shape_plays_a_seventh_only_where_printed():
    g7, c = CH.make_spec(7, 7, '7'), CH.make_spec(0, 0, '')
    frets, seventh = AR.funk_shape(g7, None)
    assert seventh
    assert frets[:2] == (-1, -1)
    assert min(frets[2:]) >= 0
    assert {(CH.OPEN[s] + f) % 12 for s, f in enumerate(frets) if f >= 0} == {7, 11, 2, 5}
    frets, seventh = AR.funk_shape(c, frets)
    assert not seventh
    assert frets[:3] == (-1, -1, -1)
    assert {(CH.OPEN[s] + f) % 12 for s, f in enumerate(frets) if f >= 0} == {0, 4, 7}
    assert AR.funk_shape(CH.make_spec(0, 0, 'add9'), None)[1] is False          # no colour tone
    assert AR.triad_shapes({0, 4, 7}) == AR.triad_shapes({0, 4, 7}, strings=AR.TRIAD_STRINGS)


def test_funk_shape_without_a_shape(monkeypatch):
    monkeypatch.setattr(AR, 'triad_shapes', lambda *_a, **_k: [])
    assert AR.funk_shape(CH.make_spec(7, 7, '7'), None) == (None, False)


def _funk_check(part, song):
    assert part.name == 'rhythm_funk'
    assert part.strings == 6
    assert part.capo == 0
    assert not part.sustain
    assert part.notes == []
    prev = None
    for s, _e, sp, _nm in AR.chord_timeline(song, False):                         # voice leading: funk_shape
        prev, _sev = AR.funk_shape(sp, prev)
        k = next(i for i, (rs, _re, _c) in enumerate(part.regions) if rs == s)
        assert part.templates[part.regions[k][2]].frets == prev
        assert max(prev) <= 12
        first = next(st for st in part.strums if st.region == k)
        assert first.start == s
        assert first.accent
        assert not first.mute                # a new chord: its stab first
    for st in part.strums:
        s, e, cid = part.regions[st.region]
        assert s <= st.start < e
        assert st.end <= e
        assert st.chord == cid
        assert st.accent != st.mute                                                # a stab or a scratch
        step = Fr(1, 4) if part.info['mode'] == 'sixteenths' else Fr(1, 2)
        assert st.end - st.start <= step
        assert st.up == (int((st.start - song.measure_at(st.start).start) / step) % 2 == 1)


def test_funk_sixteenths_on_a_slow_or_unknown_tempo(songs):
    song = songs['4/4']
    part = AR.build_rhythm_funk(song)
    _funk_check(part, song)
    assert part.info == {'mode': 'sixteenths', 'patterns': {'plain': 2, 'busy': 2}, 'stabs': 16, 'scratches': 42,
                         'chords': 4, 'sevenths': 2, 'skipped': 0}
    assert [float(s.start) for s in part.strums if s.accent][:4] == [0, 1.5, 2.25, 4]
    assert sum(s.up for s in part.strums)
    assert sum(not s.up for s in part.strums)
    sevenths = [t for t in part.templates if t.frets[2] >= 0]
    assert [t.name for t in sevenths] == ['G7', 'Cmaj7']


def test_funk_eighths_on_a_fast_tempo(songs, monkeypatch):
    song = songs['3/4']
    monkeypatch.setattr(song, 'beat_seconds', 0.4, raising=False)
    part = AR.build_rhythm_funk(song)
    _funk_check(part, song)
    assert part.info['mode'] == 'eighths'
    assert all(s.start % Fr(1, 2) == 0 for s in part.strums)
    assert [float(s.start) for s in part.strums][:6] == [0, 0.5, 1, 1.5, 2, 3]


def test_funk_mode_mixed_and_a_region_without_a_stroke(songs, monkeypatch):
    song = songs['4/4']
    real = AR.chord_timeline(song, False)
    (s0, _e0, sp0, nm0), (_s1, _e1, sp1, nm1) = real[:2]
    tiny = [(s0 + Fr(1, 16), s0 + Fr(1, 8), sp1, nm1)]                          # between two sixteenths
    monkeypatch.setattr(AR, 'chord_timeline', lambda _song, _simple: real[:1] + tiny + real[1:])
    monkeypatch.setattr(AR, 'sixteenths_fit', lambda _song, t: t < 8)
    part = AR.build_rhythm_funk(song)
    assert part.info['mode'] == 'mixed'
    assert part.info['skipped'] == 1
    assert part.info['chords'] == 4


def test_funk_needs_chords():
    class Song:
        chords = []
    assert AR.build_rhythm_funk(Song) is None
    assert VR.VARIANTS['rhythm_funk'].build(Song) is None


def test_funk_registry_entry(songs):
    v = VR.VARIANTS['rhythm_funk']
    assert v.instrument == 'rhythm'
    assert v.sections
    assert v.tone == 'rhythm_clean'
    assert v.xml_slot == 'main'
    assert (v.intro['H'], v.intro['E'], v.intro['X']) == ('Ritmus: funk', 'Rhythm: funk', 'Rhythmus: Funk')
    assert list(VR.VARIANTS).index('rhythm_funk') == list(VR.VARIANTS).index('rhythm_ska') + 1
    assert v.build(songs['4/4']).name == 'rhythm_funk'


def test_xml_and_audio_of_the_funk_part(songs, tmp_path):
    from sjjrs import audio as AU
    song = songs['4/4']
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_rhythm_funk(song)
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    root = ET.fromstring(text)
    chords = root.findall('levels/level/chords/chord')
    muted = [c for c in chords if c.get('fretHandMute') == '1']
    assert muted
    assert all(n.get('mute') == '1' for c in muted for n in c.findall('chordNote'))
    assert any(c.get('accent') == '1' and c.get('fretHandMute') == '0' for c in chords)
    assert {c.get('strum') for c in chords} == {'up', 'down'}
    assert root.find('arrangementProperties').get('fretHandMutes') == '1'
    p = tmp_path / '001_rhythm_funk.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    out = AU.synth_part(part, tl, 8000)
    for st in (part.strums[0], next(s for s in part.strums if s.mute)):          # a stab and a scratch click sound
        t0 = float(tl.plan.time_at(st.start))
        assert abs(out[int(t0 * 8000):int((t0 + 0.05) * 8000)]).max() > 0.01


# --------------------------------------------------------------------------- rhythm_bossa_expr

BB, F_, CM = CH.make_spec(10, 10, ''), CH.make_spec(5, 5, ''), CH.make_spec(0, 0, '')
BOSSA_VOICINGS = {10: CH.Voicing((-1, 1, 3, 3, 3, 1), (-1, 1, 2, 3, 4, 1), 0, True),     # Bb x13331
                  5: CH.Voicing((1, 3, 3, 2, 1, 1), (1, 3, 4, 2, 1, 1), 0, True),         # F 133211
                  0: CH.Voicing((-1, 3, 2, 0, 1, 0), (-1, 3, 2, 0, 1, 0), 0, False)}      # C x32010 (open strings)


def _bossa_timeline(monkeypatch, song, chords, capo=0):
    """The chord timeline [(spec, bars)] laid out from 0 in bars of `song`, the voicings of BOSSA_VOICINGS."""
    bar = song.measures[0].end - song.measures[0].start
    tl, t = [], Fr(0)
    for sp, bars in chords:
        tl.append((t, t + bars * bar, sp, CH.spec_name(sp)))
        t += bars * bar
    monkeypatch.setattr(AR, 'chord_timeline', lambda s, simple: tl)
    monkeypatch.setattr(AR, '_full_voicing', lambda pairs, i, sp, c, prev: BOSSA_VOICINGS[sp.root])
    monkeypatch.setattr(AR, 'build_rhythm', lambda s, simple, max_capo=5: AR.Part('rhythm', 6, capo=capo))
    return bar


def _shape(frets, treble, capo=0):
    return {'frets': frets, 'absf': CH.absolute_frets(frets, capo), 'treble': treble}


def test_bossa_approach_shape_is_the_next_treble_a_fret_away():
    f = _shape((1, 3, 3, 2, 1, 1), [2, 3, 4, 5])
    assert AR.bossa_approach_shape(f, 0) == ((-1, -1, 4, 3, 2, 2), -1)               # from above, sliding down
    high = _shape((-1, -1, 10, 12, 12, 12), [3, 4, 5])
    assert AR.bossa_approach_shape(high, 0) == ((-1, -1, -1, 11, 11, 11), 1)          # fret 13 is too high: from below
    assert AR.bossa_approach_shape(_shape((-1, 3, 2, 0, 1, 0), [2, 3, 4, 5]), 0) is None   # an open string
    assert AR.bossa_approach_shape(_shape((-1, -1, 1, 5, 1, 1), [2, 3, 4, 5]), 0) is None  # beyond the span
    one = (-1, -1, -1, 1, 1, 1)
    assert AR.bossa_approach_shape(_shape(one, [3, 4, 5]), 0) == ((-1, -1, -1, 2, 2, 2), -1)
    assert AR.bossa_approach_shape(_shape(one, [3, 4, 5], 11), 11) is None          # fret 12 at capo 11: no room


def test_bossa_expr_approach_chord_slides_into_the_next_chord(songs, monkeypatch):
    song = songs['4/4']
    _bossa_timeline(monkeypatch, song, [(BB, 1), (F_, 1), (BB, 1), (F_, 1)])
    plain, part = AR.build_rhythm_bossa(song), AR.build_rhythm_bossa_expr(song)
    assert part.name == 'rhythm_bossa_expr'
    assert part.info['approach_chords'] == 1     # bars 2, 3: within the gap
    assert {k: v for k, v in part.info.items() if not k.startswith(('approach', 'colour'))} == \
        {**plain.info, 'templates': part.info['templates']}
    slid = [st for st in part.strums if st.slide_to]
    assert len(slid) == 1
    assert (slid[0].start, slid[0].end, slid[0].slide_to) == (3, 4, -1)
    tpl = part.templates[slid[0].chord]
    assert tpl.frets == (-1, -1, 4, 3, 2, 2)
    assert tpl.name == 'F#'                    # F's treble a fret up
    assert part.regions[0][1] == 3
    assert part.regions[1] == (3, 4, slid[0].chord)        # its own hand shape
    landing = next(st for st in part.strums if st.start == 4)
    assert part.templates[landing.chord].frets == (1, -1, 3, 2, 1, 1)                 # the thumb and F's treble
    assert all(f - 1 == g for f, g in zip(tpl.frets[2:], part.templates[landing.chord].frets[2:]))
    assert all(n.end <= 3 for n in part.notes if n.start < 3)                         # the hand leaves at the approach
    rest = [(st.start, st.end, part.templates[st.chord].frets) for st in part.strums if st.start != 3]
    assert rest == [(st.start, st.end, plain.templates[st.chord].frets) for st in plain.strums if st.start != 3]


def test_bossa_expr_only_on_fretted_trebles_in_the_last_beat(songs, monkeypatch):
    song = songs['4/4']
    _bossa_timeline(monkeypatch, song, [(BB, 1), (CM, 3)])
    part = AR.build_rhythm_bossa_expr(song)
    assert part.info['approach_chords'] == 0
    assert part.info['approach_open_skips'] == 1   # C has open strings
    assert not any(st.slide_to for st in part.strums)
    _bossa_timeline(monkeypatch, song, [(BB, 2), (F_, 2)])                            # bar B ends on the thumb
    assert AR.build_rhythm_bossa_expr(song).info['approach_chords'] == 0


def test_bossa_expr_without_approaches_is_rhythm_bossa(songs, monkeypatch):
    monkeypatch.setattr(AR, 'bossa_approach_pick', lambda song, shapes, cands: set())
    for key in ('4/4', '3/4', '6/8', 'pickup'):
        plain, part = AR.build_rhythm_bossa(songs[key]), AR.build_rhythm_bossa_expr(songs[key])
        assert part.info['approach_chords'] == 0
        assert (part.templates, part.regions, part.notes, part.strums) == \
            (plain.templates, plain.regions, plain.notes, plain.strums)


def test_bossa_expr_landing_is_struck_with_the_thumb_in_the_jazz_waltz(songs, monkeypatch):
    song = songs['3/4']
    bar = _bossa_timeline(monkeypatch, song, [(BB, 1), (F_, 1)])
    plain, part = AR.build_rhythm_bossa(song), AR.build_rhythm_bossa_expr(song)
    assert part.info['approach_chords'] == 1
    slid = next(st for st in part.strums if st.slide_to)
    assert slid.end == bar
    assert slid.start >= bar - AR.pulse_length(song.measures[0].ts)
    assert not any(n.start == bar for n in part.notes)
    assert any(n.start == bar for n in plain.notes)
    land = next(st for st in part.strums if st.start == bar)
    assert part.templates[land.chord].frets == (1, -1, 3, 2, 1, 1)
    assert all(n.end <= slid.start for n in part.notes if n.start < slid.start and n.fret > 0)


def test_bossa_approach_pick_keeps_the_gap_and_never_two_in_a_row():
    class M:
        def __init__(self, s):
            self.start, self.end = Fr(s), Fr(s + 4)

    class Song:
        measures = [M(4 * i) for i in range(20)]

    def shapes(bars):
        return [{'hits': [(Fr(4 * b + 3), None, True)]} for b in bars]
    bars = (0, 1, 4, 5, 9, 10, 14)
    assert AR.bossa_approach_pick(Song, shapes(bars), dict.fromkeys(range(7))) == {0, 2, 4, 6}   # bars 0, 4, 9, 14
    assert AR.bossa_approach_pick(Song, shapes((0, 4, 8)), dict.fromkeys(range(3))) == {0, 2}    # not in a row
    assert AR.bossa_approach_pick(Song, shapes(bars), {1: None, 5: None}) == {1, 5}


# --------------------------------------------------------------------------- rhythm_bossa_expr: colour tones

def _colour_sh(sp, frets, treble, thumb, barre):
    return {'sp': sp, 'frets': frets, 'treble': treble, 'thumb': thumb, 'barre': barre}


def test_bossa_colour_shape_fingering():
    f = _colour_sh(F_, (1, 3, 3, 2, 1, 1), [2, 3, 4, 5], {'B': (0, 1), 'A': (1, 3)}, True)
    assert AR.bossa_colour_shape(f, 0, 11) == ((1, 3, 2, 2, 1, 1), (1, 4, 2, 3, 1, 1))  # Fmaj7: the D string's F
    assert AR.bossa_colour_shape(f, 0, 9) is None      # the 6th: only the B string's C, a fifth finger over the barre
    assert AR.bossa_colour_shape(f, 0, 2) is None      # the 9th: beyond the span or a fifth finger
    c = _colour_sh(CM, (-1, 3, 2, 0, 1, 0), [3, 4, 5], {'B': (1, 3), 'A': (2, 2)}, False)
    assert AR.bossa_colour_shape(c, 0, 2)[0] == (-1, 3, 2, 0, 3, 0)                    # Cadd9: the doubled root moves
    assert AR.bossa_colour_shape(c, 0, 9) is None      # the 6th: the C would go below the fret; open strings stay
    thirds = _colour_sh(CM, (-1, 3, 2, 0, 1, 0), [2, 3, 4, 5], {'B': (1, 3), 'A': (4, 1)}, False)
    assert AR.bossa_colour_shape(thirds, 0, 2) is None  # the third (D string's E) and the thumb's string never move
    capo = _colour_sh(CH.make_spec(2, 2, ''), (-1, 3, 2, 0, 1, 0), [3, 4, 5], {'B': (1, 3), 'A': (2, 2)}, False)
    assert AR.bossa_colour_shape(capo, 2, 2)[0] == (-1, 3, 2, 0, 3, 0)                 # D at capo 2: the C shape


def test_bossa_colour_kinds_by_quality_and_key():
    class M:
        key = 0

    class Song:
        @staticmethod
        def measure_at(t):
            return M
    sh = lambda sp: {'sp': sp, 's': Fr(0)}
    assert [k for k, *_ in AR.bossa_colour_kinds(Song, sh(CM))] == ['6', '9', 'maj7']     # I
    assert [k for k, *_ in AR.bossa_colour_kinds(Song, sh(F_))] == ['6', '9', 'maj7']     # IV
    assert [k for k, *_ in AR.bossa_colour_kinds(Song, sh(CH.make_spec(7, 7, '')))] == ['6', '9']   # V: no maj7
    assert [k for k, *_ in AR.bossa_colour_kinds(Song, sh(CH.make_spec(9, 9, 'm')))] == ['9', 'm7']
    assert [k for k, *_ in AR.bossa_colour_kinds(Song, sh(CH.make_spec(4, 4, 'm')))] == ['m7']  # F# is not in C
    assert AR.bossa_colour_kinds(Song, sh(CH.make_spec(7, 7, '7'))) == ()                 # only plain triads
    assert AR.bossa_colour_kinds(Song, sh(CH.make_spec(0, 4, ''))) == ()                  # no slash chords
    M.key = -1                                                                            # F major: C is V
    assert [k for k, *_ in AR.bossa_colour_kinds(Song, sh(CM))] == ['6', '9']


def test_bossa_colour_clashes_with_the_melody():
    mel = [(Fr(0), Fr(1), 62), (Fr(1), Fr(2), 67), (Fr(2), Fr(4), 60)]
    clash = lambda strokes, colour, kind='9': AR.bossa_colour_clashes(mel, strokes, 0, colour, kind)
    assert clash([(Fr(0), Fr(1, 2))], 2) is False                       # the melody sings the colour tone itself
    assert clash([(Fr(0), Fr(1, 2))], 4) is True                        # a whole step from it
    assert clash([(Fr(0), Fr(1, 2))], 1) is True                        # a half step
    assert clash([(Fr(1), Fr(3, 2))], 4) is False                       # G is a third away
    assert clash([(Fr(3, 2), Fr(2))], 9, '6') is True                   # G under the 6th A
    assert clash([(Fr(3, 2), Fr(2))], 11, 'maj7') is False              # G under the maj7 B: a third
    assert clash([(Fr(5, 2), Fr(3))], 7, '9') is False                  # C, a fourth from G
    assert clash([(Fr(5, 2), Fr(3))], 7, 'maj7') is True                # a maj7 never over the root
    assert AR.bossa_colour_clashes(mel, [(Fr(4), Fr(5))], 0, 1, '9') is False             # nothing sounds then


def _colour_song(monkeypatch, songs, melody, bars=4):
    song = songs['4/4']
    bar = _bossa_timeline(monkeypatch, song, [(F_, 1)] * bars)
    monkeypatch.setattr(AR, 'melody_events', lambda s: [[Fr(t), Fr(t + 1), p] for t, p in melody])
    monkeypatch.setattr(AR, 'bossa_approach_pick', lambda song, shapes, cands: set())
    return song, bar


def test_bossa_colour_pick_melody_rules(songs, monkeypatch):
    song, _bar = _colour_song(monkeypatch, songs, [(t, 69) for t in range(16)])          # A: no clash with E
    _tl, capo, shapes = AR._bossa_shapes(song, 5)
    assert list(AR.bossa_colour_pick(song, shapes, capo, set()).items()) == \
        [(0, ('maj7', 'maj7', (1, 3, 2, 2, 1, 1), (1, 4, 2, 3, 1, 1)))]                  # one: the gaps
    assert list(AR.bossa_colour_pick(song, shapes, capo, {0})) == [1]                     # not an approach's region
    for p in (65, 66, 63, 62):                     # the root F (maj7 only), F#, D#, D: a step from E
        monkeypatch.setattr(AR, 'melody_events', lambda s, p=p: [[Fr(t), Fr(t + 1), p] for t in range(16)])
        assert AR.bossa_colour_pick(song, shapes, capo, set()) == {}
    monkeypatch.setattr(AR, 'melody_events', lambda s: [[Fr(t), Fr(t + 1), 76] for t in range(16)])
    assert list(AR.bossa_colour_pick(song, shapes, capo, set())) == [0]                   # the melody on the E itself
    monkeypatch.setattr(AR, 'melody_events', lambda s: [])
    assert AR.bossa_colour_pick(song, shapes, capo, set()) == {}                          # no melody: no colour


def test_bossa_colour_pick_density(songs, monkeypatch):
    song, bar = _colour_song(monkeypatch, songs, [(t, 69) for t in range(16)])
    _tl, capo, shapes = AR._bossa_shapes(song, 5)
    monkeypatch.setattr(AR, 'BOSSA_COLOUR_BAR_GAP', 1)
    monkeypatch.setattr(AR, 'BOSSA_COLOUR_GAP', 1)
    monkeypatch.setattr(song, 'lines', [(Fr(0), 2 * bar), (2 * bar, 4 * bar)])
    assert set(AR.bossa_colour_pick(song, shapes, capo, set())) == {0, 2}   # the same colour once per line
    monkeypatch.setattr(song, 'lines', [])
    assert set(AR.bossa_colour_pick(song, shapes, capo, set())) == {0, 1, 2, 3}   # outside the lines: only the gaps
    monkeypatch.setattr(AR, 'BOSSA_COLOUR_GAP', 2)
    assert set(AR.bossa_colour_pick(song, shapes, capo, set())) == {0, 2}   # one region in two
    monkeypatch.setattr(AR, 'BOSSA_COLOUR_GAP', 1)
    monkeypatch.setattr(AR, 'BOSSA_COLOUR_BAR_GAP', 3)
    assert set(AR.bossa_colour_pick(song, shapes, capo, set())) == {0, 3}   # three bars apart


def test_bossa_expr_colour_region_xml_and_audio(songs, monkeypatch, tmp_path):
    from sjjrs import audio as AU
    song, bar = _colour_song(monkeypatch, songs, [(t, 69) for t in range(16)])
    plain, part = AR.build_rhythm_bossa(song), AR.build_rhythm_bossa_expr(song)
    assert part.info['colour_tones'] == {'maj7': 1}
    s, e, cid = part.regions[0]
    assert (s, e) == (0, bar)
    assert part.templates[cid].name == 'Fmaj7'
    assert part.templates[cid].frets == (1, 3, 2, 2, 1, 1)
    chords = [part.templates[st.chord].frets for st in part.strums if st.start < bar]
    assert chords
    assert all(f[2] == 2 for f in chords)                                      # the colour tone is struck
    rest = [(st.start, part.templates[st.chord].frets) for st in part.strums if st.start >= bar]
    assert rest == [(st.start, plain.templates[st.chord].frets) for st in plain.strums if st.start >= bar]
    assert [(n.start, n.midi) for n in part.notes] == [(n.start, n.midi) for n in plain.notes]   # the thumb unchanged
    tl = rsxml.Timeline(song, make_plan(song))
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    p = tmp_path / '001_rhythm_bossa_expr.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    assert abs(AU.synth_part(part, tl, 8000)).max() > 0.01


def test_bossa_expr_registry_entry(songs):
    v = VR.VARIANTS['rhythm_bossa_expr']
    assert v.instrument == 'rhythm'
    assert v.sections
    assert v.tone == 'lead_jazz'
    assert v.xml_slot == 'main'
    assert (v.intro['H'], v.intro['E'], v.intro['X']) == \
        ('Ritmus: bossa nova, díszített', 'Rhythm: bossa nova, expressive', 'Rhythmus: Bossa nova, ausdrucksvoll')
    assert list(VR.VARIANTS).index('rhythm_bossa_expr') == list(VR.VARIANTS).index('rhythm_bossa') + 1
    assert v.build(songs['4/4']).name == 'rhythm_bossa_expr'


def test_xml_and_audio_of_the_bossa_expr_part(songs, monkeypatch, tmp_path):
    from sjjrs import audio as AU
    song = songs['4/4']
    _bossa_timeline(monkeypatch, song, [(BB, 1), (F_, 1), (BB, 1), (F_, 1)])
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_rhythm_bossa_expr(song)
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Rhythm', 'rhythm', 1, 0)
    assert 'slides="1"' in text
    assert 'fingerPicking="1"' in text
    chords = ET.fromstring(text).findall('levels/level/chords/chord')
    slid = [c for c in chords if any(int(n.get('slideTo', -1)) >= 0 for n in c.findall('chordNote'))]
    assert len(slid) == 2
    assert all(c.get('linkNext') == '0' for c in slid)              # one per verse of the plan
    assert sorted(int(n.get('slideTo')) for n in slid[0].findall('chordNote')) == [1, 1, 2, 3]
    p = tmp_path / '001_rhythm_bossa_expr.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    out = AU.synth_part(part, tl, 8000)
    st = next(s for s in part.strums if s.slide_to)
    t1 = float(tl.plan.time_at(st.end))
    assert abs(out[int((t1 - 0.05) * 8000):int(t1 * 8000)]).max() > 0.01            # the sliding chord rings to the change


from old_layout import use_old_layout as _use_old_layout  # noqa: E402


@pytest.fixture(autouse=True)
def _old_package_layout(monkeypatch):
    """These tests were written for the package layout before 2026-12-19 (tests/old_layout.py)."""
    _use_old_layout(monkeypatch)
