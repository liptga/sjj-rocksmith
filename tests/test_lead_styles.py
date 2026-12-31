"""The lead styles: lead_harmony (the melody in diatonic thirds / sixths), lead_ska
(lead_harmony with horn-section staccato),
lead_chord_melody (two or three chord tones under the melody), lead_tremolo and lead_fills (pentatonic licks at the
line ends)."""
import xml.etree.ElementTree as ET
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

import check_rs
from conftest import build_score, make_plan
from sjjrs import arrange as AR
from sjjrs import audio as AU
from sjjrs import chords as CH
from sjjrs import rsxml
from sjjrs import variants as VR
from sjjrs.score import SongScore, pulse_length

OPEN_LOW_TO_HIGH = AR.GUITAR_HIGH_TO_LOW[::-1]
C_MAJOR = {0, 2, 4, 5, 7, 9, 11}


def make_song(tmp_path, number, **kw):
    return SongScore(build_score(tmp_path / f'{number:03d}_x.musicxml', **kw), {'title': 'Dal', 'lyric_lines': 2})


@pytest.fixture(scope='module')
def songs(tmp_path_factory):
    d = tmp_path_factory.mktemp('lead_styles')
    return {'4/4': make_song(d, 44), '3/4': make_song(d, 34, ts='3/4'), 'D': make_song(d, 45, sharps=2)}


def _sounding(part, st):
    """{string index (0 = low E): pitch} of a strum's double stop."""
    frets = part.templates[st.chord].frets
    return {i: OPEN_LOW_TO_HIGH[i] + f for i, f in enumerate(frets) if f >= 0}


def _events(part):
    """[(start, end, [pitches ascending])] of every note and double stop, in time order."""
    out = [(n.start, n.end, [n.midi]) for n in part.notes]
    out += [(st.start, st.end, sorted(_sounding(part, st).values())) for st in part.strums]
    return sorted(out)


# --------------------------------------------------------------------------- diatonic_below / harmony_shape

def test_diatonic_below_counts_scale_steps():
    assert AR.diatonic_below(C_MAJOR, 72, 2) == 69          # C -> A: a minor third
    assert AR.diatonic_below(C_MAJOR, 76, 2) == 72          # E -> C: a major third
    assert AR.diatonic_below(C_MAJOR, 71, 2) == 67          # B -> G: a major third
    assert AR.diatonic_below(C_MAJOR, 77, 5) == 69          # F -> A: a minor sixth
    assert AR.diatonic_below(C_MAJOR, 79, 5) == 71          # G -> B: a minor sixth
    assert AR.diatonic_below(C_MAJOR, 74, 5) == 65          # D -> F: a major sixth
    assert AR.diatonic_below(C_MAJOR, 73, 2) is None        # C#: outside the key, no harmony
    for p in range(60, 84):
        if p % 12 in C_MAJOR:
            assert p - AR.diatonic_below(C_MAJOR, p, 2) in (3, 4)
            assert p - AR.diatonic_below(C_MAJOR, p, 5) in (8, 9)


def test_harmony_shape_puts_the_third_on_the_next_lower_string():
    shape = AR.harmony_shape(72, 69, 1, AR.GUITAR_HIGH_TO_LOW, 22, prefer=2)      # melody on the B string
    assert shape == ((3, 14), (2, 13))
    (sq, fq), (sp, fp) = AR.harmony_shape(72, 69, 1, AR.GUITAR_HIGH_TO_LOW, 22)    # cheapest: low on the neck
    assert sq == sp + 1
    assert abs(fq - fp) <= AR.CHORD_MAX_SPAN
    assert AR.GUITAR_HIGH_TO_LOW[sp - 1] + fp == 72
    assert AR.GUITAR_HIGH_TO_LOW[sq - 1] + fq == 69


def test_harmony_shape_skips_one_string_for_the_sixth():
    (sq, fq), (sp, fp) = AR.harmony_shape(69, 60, 2, AR.GUITAR_HIGH_TO_LOW, 5)
    assert (sq, sp) == (3, 1)
    assert (fq, fp) == (5, 5)
    # A4 at the 5th fret of the high E string: its third F4 would need the 6th fret of the B string
    assert AR.harmony_shape(69, 65, 1, AR.GUITAR_HIGH_TO_LOW, 5) is None
    assert AR.harmony_shape(43, 40, 1, AR.GUITAR_HIGH_TO_LOW, 22) is None         # no string below the low E


# --------------------------------------------------------------------------- build_lead_harmony

@pytest.mark.parametrize('name', ['4/4', '3/4', 'D'])
def test_the_melody_is_the_top_note_of_every_event(songs, name):
    song = songs[name]
    lead = AR.build_lead(song)
    part = AR.build_lead_harmony(song)
    ev = _events(part)
    assert [(s, e, ps[-1]) for s, e, ps in ev] == [(n.start, n.end, n.midi) for n in lead.notes]
    assert part.info['thirds'] + part.info['sixths'] + part.info['single'] == len(lead.notes)
    assert part.info['chords'] == len(part.strums) == part.info['thirds'] + part.info['sixths']
    assert part.info['single'] == len(part.notes)


@pytest.mark.parametrize('name', ['4/4', '3/4', 'D'])
def test_thirds_are_diatonic_on_neighbouring_strings(songs, name):
    song = songs[name]
    part = AR.build_lead_harmony(song)
    assert part.info['thirds'] > 0
    assert part.info['sixths'] == 0
    for st in part.strums:
        snd = _sounding(part, st)
        (lo, q), (hi, p) = sorted(snd.items())
        assert hi - lo == 1
        assert q == AR.diatonic_below(AR._key_scale(song, st.start), p, 2)
        assert p - q in (3, 4)
        frets = [f for f in part.templates[st.chord].frets if f > 0]
        assert not frets or max(frets) - min(frets) <= AR.CHORD_MAX_SPAN
    assert {r[2] for r in part.regions} == {st.chord for st in part.strums}
    assert [(s, e) for s, e, _ in part.regions] == [(st.start, st.end) for st in part.strums]


def test_sixths_skip_one_string_where_the_third_does_not_fit(songs, monkeypatch):
    song = songs['4/4']
    shape = AR.harmony_shape
    monkeypatch.setattr(AR, 'harmony_shape', lambda p, q, gap, *a: None if gap == 1 else shape(p, q, gap, *a))
    part = AR.build_lead_harmony(song)
    assert part.info['thirds'] == 0
    assert part.info['sixths'] == len(part.strums) > 0
    for st in part.strums:
        (lo, q), (hi, p) = sorted(_sounding(part, st).items())
        assert hi - lo == 2
        assert lo + 1 not in _sounding(part, st)          # the string between stays silent
        assert q == AR.diatonic_below(AR._key_scale(song, st.start), p, 5)
        assert p - q in (8, 9)


def test_neither_fits_or_outside_the_key_the_melody_plays_alone(songs, monkeypatch):
    song = songs['4/4']
    lead = AR.build_lead(song)
    monkeypatch.setattr(AR, '_key_scale', lambda s, t: set())
    part = AR.build_lead_harmony(song)
    assert not part.strums
    assert not part.templates
    assert not part.regions
    assert [(n.start, n.end, n.midi, n.string, n.fret) for n in part.notes] == \
        [(n.start, n.end, n.midi, n.string, n.fret) for n in lead.notes]
    monkeypatch.undo()
    monkeypatch.setattr(AR, 'harmony_shape', lambda *a: None)
    assert AR.build_lead_harmony(song).info['single'] == len(lead.notes)


def test_a_note_shorter_than_half_a_pulse_stays_single(songs, monkeypatch):
    song = songs['4/4']
    pulse = pulse_length(song.measure_at(Fr(0)).ts)
    events = AR._lead_events

    def short(s, mf):
        ev, folded = events(s, mf)
        ev[0][1] = ev[0][0] + pulse / 4                      # a sixteenth
        ev[1][1] = ev[1][0] + pulse / 2                      # an eighth: still harmonized
        return ev, folded
    monkeypatch.setattr(AR, '_lead_events', short)
    part = AR.build_lead_harmony(song)
    first = _events(part)[:2]
    assert len(first[0][2]) == 1
    assert len(first[1][2]) == 2
    assert part.notes[0].start == 0
    assert part.notes[0].end == pulse / 4


def test_lead_harmony_registry_entry():
    v = VR.VARIANTS['lead_harmony']
    assert v.instrument == 'lead'
    assert v.sections
    assert v.xml_slot == 'main'
    assert v.default_tone == 'lead_twang'
    assert v.available(object()) is True
    assert v.intro == {'H': 'Lead: dallam tercekkel', 'E': 'Lead: melody in thirds', 'X': 'Lead: Melodie in Terzen'}
    keys = list(VR.VARIANTS)
    assert keys.index('lead_harmony') == keys.index('lead_melody_chords') + 1


def test_lead_harmony_builder_calls_arrange(monkeypatch):
    monkeypatch.setattr(AR, 'build_lead_harmony', lambda s: ('harmony', s))
    assert VR.VARIANTS['lead_harmony'].build('S') == ('harmony', 'S')


@pytest.mark.parametrize('sixths', [False, True])
def test_xml_and_audio_of_the_harmony_part(songs, tmp_path, monkeypatch, sixths):
    song = songs['4/4']
    if sixths:                                               # two-note chords on non-neighbouring strings
        shape = AR.harmony_shape
        monkeypatch.setattr(AR, 'harmony_shape', lambda p, q, gap, *a: None if gap == 1 else shape(p, q, gap, *a))
    events = AR._lead_events

    def with_short(s, mf):                                   # a short note: the part has single notes too
        ev, folded = events(s, mf)
        ev[0][1] = ev[0][0] + Fr(1, 4)
        return ev, folded
    monkeypatch.setattr(AR, '_lead_events', with_short)
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_lead_harmony(song)
    assert part.notes
    assert part.strums
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Lead', 'lead', 1, 0)
    root = ET.fromstring(text)
    assert root.findall('levels/level/notes/note')
    assert root.findall('levels/level/chords/chord')
    assert root.findall('levels/level/handShapes/handShape')
    for chord in root.findall('levels/level/chords/chord'):
        assert len(chord.findall('chordNote')) == 2
    p = tmp_path / '001_lead_harmony.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    out = AU.synth_part(part, tl, 8000)
    note = float(tl.plan.time_at(part.notes[0].start))
    assert abs(out[int((note + 0.02) * 8000):int((note + 0.1) * 8000)]).max() > 0.01      # a single note sounds
    stop = float(tl.plan.time_at(part.strums[0].start))
    assert abs(out[int((stop + 0.02) * 8000):int((stop + 0.2) * 8000)]).max() > 0.01      # a double stop sounds


# --------------------------------------------------------------------------- build_lead_ska

def _stand_in(fermata_at=None, lines=(), beat_seconds=None):
    """A song stand-in for staccato_flags / staccato_length: 4/4 throughout."""
    from types import SimpleNamespace as NS
    onsets = [] if fermata_at is None else [(NS(start=fermata_at, fermata=True), True)]
    return NS(_melody_onsets=lambda: onsets, measure_at=lambda t: NS(ts=(4, 4)), lines=list(lines),
              first_ts=(4, 4), beat_seconds=beat_seconds)


def test_staccato_flags_keep_line_ends_fermatas_and_long_events():
    ev = [(Fr(0), Fr(1)), (Fr(1), Fr(3)), (Fr(3), Fr(4)), (Fr(4), Fr(5)), (Fr(5), Fr(6)), (Fr(6), Fr(7))]
    song = _stand_in(fermata_at=Fr(4), lines=[(Fr(0), Fr(4)), (Fr(4), Fr(10))])
    #                  short  two pulses  line end  fermata  short  the song's last
    assert AR.staccato_flags(song, ev) == [True, False, False, False, True, False]
    assert AR.staccato_flags(_stand_in(), [(Fr(0), Fr(3, 2)), (Fr(2), Fr(3))]) == [True, False]   # no lines
    assert AR.staccato_flags(_stand_in(), []) == []


def test_staccato_length_is_half_at_most_an_eighth_and_short_in_seconds():
    song = _stand_in()
    assert AR.staccato_length(song, Fr(0), Fr(1, 2)) == Fr(1, 4)          # an eighth: half of it
    assert AR.staccato_length(song, Fr(0), Fr(3, 2)) == Fr(1, 2)          # a dotted quarter: an eighth
    assert AR.staccato_length(_stand_in(beat_seconds=0.5), Fr(0), Fr(1)) == Fr(1, 2)     # 0.25 s: kept
    assert AR.staccato_length(_stand_in(beat_seconds=1.0), Fr(0), Fr(1)) == Fr(2, 5)     # 0.5 s -> 0.4 s
    compound = _stand_in(beat_seconds=1.5)                                 # a dotted quarter of 1.5 s = 1 s a quarter
    compound.first_ts = (6, 8)
    assert AR.staccato_length(compound, Fr(0), Fr(1)) == Fr(2, 5)


@pytest.mark.parametrize('name', ['4/4', '3/4', 'D'])
def test_lead_ska_shortens_the_short_events_and_keeps_the_long_ones(songs, name):
    song = songs[name]
    harmony = AR.build_lead_harmony(song)
    before = repr(harmony)
    part = AR.build_lead_ska(song)
    assert repr(AR.build_lead_harmony(song)) == before                    # lead_harmony itself unchanged
    assert part.name == 'lead_ska'
    assert part.sustain
    assert not harmony.sustain
    old, new = _events(harmony), _events(part)
    assert [(s, ps) for s, _e, ps in new] == [(s, ps) for s, _e, ps in old]
    assert (part.templates, [n.fret for n in part.notes]) == (harmony.templates, [n.fret for n in harmony.notes])
    flags = AR.staccato_flags(song, old)
    for (s, e, _ps), (_s, e2, _p), flag in zip(old, new, flags):
        assert e2 == (s + AR.staccato_length(song, s, e) if flag else e)
        assert e2 > s
    shortened = sum(e2 < e for (_s, e, _p), (_s2, e2, _p2) in zip(old, new))
    assert part.info['staccato'] == sum(flags) == shortened > 0
    assert sum(flags) < len(flags)                                        # the line ends are held
    assert {k: v for k, v in part.info.items() if k != 'staccato'} == harmony.info
    assert [(s, e) for s, e, _ in part.regions] == [(st.start, st.end) for st in part.strums]


def test_lead_ska_registry_entry(monkeypatch):
    v = VR.VARIANTS['lead_ska']
    assert v.instrument == 'lead'
    assert v.sections
    assert v.xml_slot == 'main'
    assert v.default_tone == 'lead_twang'
    assert v.available(object()) is True
    assert v.intro == {'H': 'Lead: dallam tercekkel, staccato', 'E': 'Lead: melody in thirds, staccato',
                       'X': 'Lead: Melodie in Terzen, staccato'}
    keys = list(VR.VARIANTS)
    assert keys.index('lead_ska') == keys.index('lead_harmony') + 1
    monkeypatch.setattr(AR, 'build_lead_ska', lambda s: ('ska', s))
    assert v.build('S') == ('ska', 'S')


def test_xml_and_audio_of_the_ska_part(tmp_path, monkeypatch):
    song = make_song(tmp_path, 46)
    song.beat_seconds = 1.0                                               # a quarter of 1 s: the seconds cap applies
    events = AR._lead_events

    def with_short(s, mf):                                   # a short note: the part has single notes too
        ev, folded = events(s, mf)
        ev[0][1] = ev[0][0] + Fr(1, 4)
        return ev, folded
    monkeypatch.setattr(AR, '_lead_events', with_short)
    tl = rsxml.Timeline(song, make_plan(song, spq=1.0))
    part = AR.build_lead_ska(song)
    harmony = AR.build_lead_harmony(song)
    assert part.notes
    assert part.strums
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Lead', 'lead', 1, 0)
    p = tmp_path / '001_lead_ska.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    root = ET.fromstring(text)
    sustains = {round(float(c.get('time')), 3): max(float(n.get('sustain')) for n in c.findall('chordNote'))
                for c in root.findall('levels/level/chords/chord')}
    flags = dict(zip([e[0] for e in _events(harmony)], AR.staccato_flags(song, _events(harmony))))
    first = [st for st in part.strums if st.start < song.length]
    assert {flags[st.start] for st in first} == {True, False}
    for st in first:                                          # a staccato double stop: no tail; a held one: its tail
        sus = sustains[round(tl.t(st.start), 3)]
        assert (sus == 0) if flags[st.start] else (sus > 0)
    # the check audio: silence after a staccato event's end (+ the strum's string spread and the release), where
    # lead_harmony still rings
    ska, held = AU.synth_part(part, tl, 8000), AU.synth_part(harmony, tl, 8000)
    gaps = [(float(tl.plan.time_at(e2)) + 0.15, float(tl.plan.time_at(e)) - 0.01)
            for (_s, e, _p), (_s2, e2, _p2) in zip(_events(harmony), _events(part)) if e2 < e]
    gaps = [(a, b) for a, b in gaps if b - a > 0.05]
    assert gaps
    for a, b in gaps:
        assert abs(ska[int(a * 8000):int(b * 8000)]).max() < 1e-9
        assert abs(held[int(a * 8000):int(b * 8000)]).max() > 0.001


# --------------------------------------------------------------------------- build_lead_chord_melody

def _region(song, t):
    return next(r for r in AR.chord_timeline(song, False) if r[0] <= t < r[1])


def _melody(song, max_fret=15):
    """The melody pitches of build_lead_chord_melody (octave and folding as the builder does them)."""
    part = AR.build_lead_chord_melody(song, max_fret)
    low, high = AR.IV.GUITAR_TUNING[0], AR.IV.GUITAR_TUNING[-1] + max_fret
    return [(s, e, AR._fold(p + part.info['octave_shift'], low, high)) for s, e, p in AR.melody_events(song)]


def _split(events):
    """A melody_events replacement: the first note as two eighths, the second off the beat."""
    def split(s):
        ev = events(s)
        a, b, p = ev[0]
        return [[a, a + Fr(1, 2), p], [a + Fr(1, 2), b, p - 1], *ev[1:]]
    return split


def test_chord_melody_shapes_put_chord_tones_under_the_melody_on_the_next_strings():
    tuning = AR.IV.GUITAR_TUNING
    for k in (1, 2, 3):
        shapes = AR.chord_melody_shapes(72, {0, 4, 7}, k, 12)
        assert shapes
        for frets in shapes:
            played = [i for i, f in enumerate(frets) if f >= 0]
            assert played == list(range(played[0], played[0] + k + 1))      # consecutive strings
            pitches = [tuning[i] + frets[i] for i in played]
            assert pitches[-1] == 72
            assert all(q % 12 in {0, 4, 7} for q in pitches[:-1])
            assert len({q % 12 for q in pitches[:-1]}) == k
            assert pitches == sorted(pitches)
            fretted = [f for f in frets if f > 0]
            assert max(frets) <= 12
            assert (not fretted or max(fretted) - min(fretted) < AR.IV.SPAN)
    assert (-1, -1, 10, 9, 8, 8) in AR.chord_melody_shapes(72, {0, 4, 7}, 3, 12)     # C E G under C5
    assert AR.chord_melody_shapes(41, {0, 4, 7}, 1, 12) == []                        # nothing below the low E
    assert AR.chord_melody_shapes(73, {0, 4, 7}, 1, 12)                               # a colour note gets them too


@pytest.mark.parametrize('name', ['4/4', '3/4', 'D'])
@pytest.mark.parametrize('max_fret', [12, 15])
def test_chord_melody_keeps_the_melody_on_top_of_chord_tones(songs, name, max_fret):
    song = songs[name]
    part = AR.build_lead_chord_melody(song, max_fret)
    assert [(s, e, ps[-1]) for s, e, ps in _events(part)] == _melody(song, max_fret)
    assert part.info['chords'] == len(part.strums) > 0
    assert part.info['single'] == len(part.notes)
    assert part.info['dyads'] == 0
    assert part.info['octave_shift'] == 0
    for st in part.strums:
        snd = _sounding(part, st)
        strings = sorted(snd)
        assert strings == list(range(strings[0], strings[-1] + 1))
        assert len(strings) in (3, 4)
        region = _region(song, st.start)
        assert all(q % 12 in region[2].tones for q in sorted(snd.values())[:-1])
        frets = part.templates[st.chord].frets
        fretted = [f for f in frets if f > 0]
        assert max(frets) <= max_fret
        assert (not fretted or max(fretted) - min(fretted) < AR.IV.SPAN)
        assert part.templates[st.chord].name == region[3]
    assert part.info['highest_fret'] <= max_fret
    assert [(s, e) for s, e, _ in part.regions] == [(st.start, st.end) for st in part.strums]


def test_chord_melody_off_the_beat_and_outside_a_chord_stays_single(songs, monkeypatch):
    song = songs['4/4']
    split = _split(AR.melody_events)
    monkeypatch.setattr(AR, 'melody_events', split)
    part = AR.build_lead_chord_melody(song)
    ev = _events(part)
    assert len(ev[0][2]) > 1
    assert ev[1][0] == Fr(1, 2)
    assert len(ev[1][2]) == 1
    assert part.info['single'] == 1
    monkeypatch.setattr(song, 'chords', [])                  # no chord symbols: the melody alone
    part = AR.build_lead_chord_melody(song)
    assert not part.strums
    assert not part.templates
    assert part.info['single'] == len(part.notes) == len(split(song))


def test_chord_melody_falls_back_to_a_dyad_then_to_the_note(songs, monkeypatch):
    song = songs['4/4']
    shapes = AR.chord_melody_shapes
    monkeypatch.setattr(AR, 'chord_melody_shapes', lambda p, t, k, mf: [] if k > 1 else shapes(p, t, k, mf))
    part = AR.build_lead_chord_melody(song)
    assert part.info['chords'] == 0
    assert part.info['dyads'] == len(part.strums) > 0
    assert all(len(_sounding(part, st)) == 2 for st in part.strums)
    monkeypatch.setattr(AR, 'chord_melody_shapes', lambda *a: [])
    part = AR.build_lead_chord_melody(song)
    assert not part.strums
    assert part.info['single'] == len(part.notes) == len(AR.melody_events(song))


def test_chord_melody_goes_down_an_octave_when_most_of_it_is_high(songs, monkeypatch):
    song = songs['4/4']
    events = AR.melody_events
    monkeypatch.setattr(AR, 'melody_events', lambda s: [[a, b, p + 12] for a, b, p in events(s)])
    part = AR.build_lead_chord_melody(song)
    assert part.info['octave_shift'] == -12
    assert [ps[-1] for _, _, ps in _events(part)] == [p for _, _, p in events(song)]
    # exactly half above the 12th fret of the high e (E5 = 76): kept
    monkeypatch.setattr(AR, 'melody_events', lambda s: [[a, b, 77 if i % 2 else 76] for i, (a, b, _) in enumerate(events(s))])
    assert len(events(song)) % 2 == 0
    assert AR.build_lead_chord_melody(song).info['octave_shift'] == 0


def test_lead_chord_melody_registry_entry(monkeypatch):
    v = VR.VARIANTS['lead_chord_melody']
    assert v.instrument == 'lead'
    assert v.sections
    assert v.xml_slot == 'main'
    assert v.default_tone == 'lead_jazz'
    assert v.available(object()) is True
    assert v.intro == {'H': 'Lead: akkord-dallam', 'E': 'Lead: chord melody', 'X': 'Lead: Akkordmelodie'}
    keys = list(VR.VARIANTS)
    assert keys.index('lead_chord_melody') == keys.index('lead_ska') + 1
    monkeypatch.setattr(AR, 'build_lead_chord_melody', lambda s: ('chord melody', s))
    assert v.build('S') == ('chord melody', 'S')


def test_xml_and_audio_of_the_chord_melody(songs, tmp_path, monkeypatch):
    song = songs['4/4']
    monkeypatch.setattr(AR, 'melody_events', _split(AR.melody_events))     # an off-beat note: single notes too
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_lead_chord_melody(song)
    assert part.notes
    assert part.strums
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Lead', 'lead', 1, 0)
    root = ET.fromstring(text)
    assert root.findall('levels/level/notes/note')
    assert root.findall('levels/level/handShapes/handShape')
    assert {len(c.findall('chordNote')) for c in root.findall('levels/level/chords/chord')} <= {3, 4}
    p = tmp_path / '001_lead_chord_melody.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    out = AU.synth_part(part, tl, 8000)
    note = float(tl.plan.time_at(part.notes[0].start))
    assert abs(out[int((note + 0.02) * 8000):int((note + 0.1) * 8000)]).max() > 0.01      # a single note sounds
    chord = float(tl.plan.time_at(part.strums[0].start))
    assert abs(out[int((chord + 0.02) * 8000):int((chord + 0.2) * 8000)]).max() > 0.01    # a chord sounds


# --------------------------------------------------------------------------- build_lead_descant

@pytest.mark.parametrize('name', ['4/4', '3/4', 'D'])
@pytest.mark.parametrize('max_fret', [17, 22])
def test_descant_part_lies_above_the_melody_and_is_fretted(songs, name, max_fret):
    song = songs[name]
    part = AR.build_lead_descant(song, max_fret)
    assert part.name == 'lead_descant'
    assert part.notes
    assert not part.strums
    assert part.info['generated'] is True
    assert part.info['fallback'] is False
    melody = AR.melody_events(song)
    assert len(part.notes) < len(melody)                                     # longer notes than the melody
    line, _ = AR.descant_line(song)
    for n, (s, e, p) in zip(part.notes, line):
        assert (n.start, n.end) == (s, e)
        assert n.midi % 12 == p % 12
        assert OPEN_LOW_TO_HIGH[n.string] + n.fret == n.midi
        assert 0 <= n.fret <= max_fret
        if n.midi == p:                                                      # not folded: above the melody
            for a, b, m in melody:
                if a < e and b > s:
                    assert AR.HV.DESCANT_MIN <= p - m <= AR.HV.DESCANT_MAX
    assert part.info['highest_fret'] == max(n.fret for n in part.notes) <= max_fret
    timeline = AR.chord_timeline(song, False)
    strong = {t for t, kind in AR.HV.descant_onsets([(s, e, sp) for s, e, sp, _ in timeline], song.measures,
                                                    song.length) if kind != 'weak'}
    for n in part.notes:
        if n.start in strong:
            assert n.midi % 12 in _region(song, n.start)[2].tones             # chord tones on the beats
    beats = AR.beat_times(song)
    starts = [max(b for b in beats if b <= n.start) for n in part.notes]
    assert len(starts) == len(set(starts))                                   # at most one note per beat


def test_descant_folds_into_a_low_max_fret(songs):
    part = AR.build_lead_descant(songs['4/4'], 12)
    assert part.info['folded'] > 0
    assert part.info['highest_fret'] <= 12


def test_descant_without_chord_symbols_takes_the_tonic(songs, monkeypatch):
    song = songs['D']
    monkeypatch.setattr(song, 'chords', [], raising=False)
    line, fallback = AR.descant_line(song)
    assert fallback
    assert line
    assert all(p % 12 in {2, 6, 9} for _, _, p in line)    # D major's tonic triad
    part = AR.build_lead_descant(song)
    assert part.notes
    assert part.info['fallback'] is True
    monkeypatch.setattr(AR, 'melody_events', lambda s: [])
    assert AR.build_lead_descant(song).notes == []


def test_lead_descant_registry_entry(monkeypatch):
    v = VR.VARIANTS['lead_descant']
    assert v.instrument == 'lead'
    assert v.sections
    assert v.xml_slot == 'main'
    assert v.tone == 'lead_clean'
    assert v.available(object()) is True
    assert v.intro == {'H': 'Lead: felső szólam', 'E': 'Lead: descant', 'X': 'Lead: Oberstimme'}
    keys = list(VR.VARIANTS)
    assert keys.index('lead_descant') == keys.index('lead_chord_melody') + 1
    monkeypatch.setattr(AR, 'build_lead_descant', lambda s: ('descant', s))
    assert v.build('S') == ('descant', 'S')


def test_xml_and_audio_of_the_descant(songs, tmp_path):
    song = songs['4/4']
    tl = rsxml.Timeline(song, make_plan(song))
    part = AR.build_lead_descant(song)
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Lead', 'lead', 1, 0)
    root = ET.fromstring(text)
    assert root.findall('levels/level/notes/note')
    assert not root.findall('levels/level/chords/chord')
    p = tmp_path / '001_lead_descant.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    out = AU.synth_part(part, tl, 8000)
    note = float(tl.plan.time_at(part.notes[0].start))
    assert abs(out[int((note + 0.02) * 8000):int((note + 0.1) * 8000)]).max() > 0.01


# --------------------------------------------------------------------------- build_lead_tremolo

def test_tremolo_min_length_is_two_pulses_or_one_compound_pulse():
    assert AR.tremolo_min_length((4, 4)) == AR.tremolo_min_length((3, 4)) == AR.tremolo_min_length((2, 2)) == 2
    assert AR.tremolo_min_length((6, 8)) == AR.tremolo_min_length((12, 8)) == Fr(3, 2)


def _with_long_notes(monkeypatch):
    """The synthetic songs' melody is all quarters: every fourth note is held over the next one (a half note)."""
    real = AR.melody_events

    def events(song):
        ev = real(song)
        out = []
        for i, e in enumerate(ev):
            if i % 4 == 1:
                out[-1][1] = e[1]
            else:
                out.append(e)
        return out

    monkeypatch.setattr(AR, 'melody_events', events)


@pytest.mark.parametrize('name', ['4/4', '3/4', 'D'])
def test_tremolo_part_is_the_lead_with_its_long_notes_flagged(songs, name, monkeypatch):
    song = songs[name]
    assert not any(n.tremolo for n in AR.build_lead_tremolo(song).notes)      # quarters only: all plain
    _with_long_notes(monkeypatch)
    part = AR.build_lead_tremolo(song)
    lead = AR.build_lead(song)
    assert 0 < part.info['tremolo'] < len(part.notes)
    assert part.name == 'lead_tremolo'
    assert not part.strums
    assert not part.templates
    assert [(n.start, n.end, n.midi, n.string, n.fret) for n in part.notes] == \
        [(n.start, n.end, n.midi, n.string, n.fret) for n in lead.notes]
    for n in part.notes:
        assert n.tremolo == (n.end - n.start >= 2 * pulse_length(song.measure_at(n.start).ts))
        assert not n.legato
        assert not n.slide
        assert not n.vibrato
        assert not n.fall_off
        assert not n.palm_mute
        assert not n.harmonic
        assert not n.slap
        assert not n.pop
    assert part.info['tremolo'] == sum(n.tremolo for n in part.notes)
    assert {k: v for k, v in part.info.items() if k != 'tremolo'} == lead.info


class _Onset:
    def __init__(self, start, fermata):
        self.start, self.fermata = start, fermata


def test_tremolo_flags_long_notes_and_fermatas_not_short_ones(songs, monkeypatch):
    song = songs['4/4']
    monkeypatch.setattr(song, '_melody_onsets', lambda: [(_Onset(Fr(3), True), True), (_Onset(Fr(5), False), True)])
    ev = [(Fr(0), Fr(2), 72), (Fr(2), Fr(3), 71), (Fr(3), Fr(4), 69), (Fr(4), Fr(9, 2), 67), (Fr(9, 2), Fr(8), 65)]
    assert AR.tremolo_flags(song, ev) == [True, False, True, False, True]    # half, quarter, fermata, eighth, long


def test_tremolo_in_a_compound_meter_takes_the_dotted_quarter(tmp_path):
    song = make_song(tmp_path, 68, ts='6/8')
    ev = [(Fr(0), Fr(3, 2), 72), (Fr(3, 2), Fr(5, 2), 71)]
    assert AR.tremolo_flags(song, ev) == [True, False]


def test_lead_tremolo_registry_entry(monkeypatch):
    v = VR.VARIANTS['lead_tremolo']
    assert v.instrument == 'lead'
    assert v.sections
    assert v.xml_slot == 'main'
    assert v.tone == 'lead_tremolo'
    assert v.available(object()) is True
    assert v.intro == {'H': 'Lead: dallam tremolóval', 'E': 'Lead: tremolo melody', 'X': 'Lead: Melodie mit Tremolo'}
    keys = list(VR.VARIANTS)
    assert keys.index('lead_tremolo') == keys.index('lead_descant') + 1
    monkeypatch.setattr(AR, 'build_lead_tremolo', lambda s: ('tremolo', s))
    assert v.build('S') == ('tremolo', 'S')


def test_xml_and_audio_of_the_tremolo_melody(songs, tmp_path, monkeypatch):
    song = songs['4/4']
    tl = rsxml.Timeline(song, make_plan(song))
    _with_long_notes(monkeypatch)
    part = AR.build_lead_tremolo(song)
    assert 0 < part.info['tremolo'] < len(part.notes)
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Lead', 'lead', 1, 0)
    root = ET.fromstring(text)
    notes = root.findall('levels/level/notes/note')
    trem = [n for n in notes if n.get('tremolo') == '1']
    assert trem
    assert len(trem) < len(notes)
    assert all(float(n.get('sustain')) > 0 for n in trem)
    assert root.find('arrangementProperties').get('tremolo') == '1'
    p = tmp_path / '001_lead_tremolo.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    strikes = []
    real_tone = AU._tone

    def tone(out, sr, t0, dur, midi, *a, **k):
        strikes.append((t0, midi))
        real_tone(out, sr, t0, dur, midi, *a, **k)

    monkeypatch.setattr(AU, '_tone', tone)
    out = AU.synth_part(part, tl, 8000)
    assert abs(out).max() > 0.01

    def struck(n):
        t0, t1 = float(tl.plan.time_at(n.start)), float(tl.plan.time_at(n.end))
        return [t for t, m in strikes if m == n.midi and t0 - 1e-6 <= t < t1 - 1e-6]

    assert len(struck(next(n for n in part.notes if n.tremolo))) > 2         # re-struck, not one long note
    assert len(struck(next(n for n in part.notes if not n.tremolo))) == 1


# --------------------------------------------------------------------------- build_lead_fills

def test_pentatonic_is_the_major_scale_without_its_fourth_and_seventh(songs):
    assert AR._pentatonic(songs['4/4'], 0) == {0, 2, 4, 7, 9}
    assert AR._pentatonic(songs['D'], 0) == {2, 4, 6, 9, 11}


def test_lick_paths_walk_the_scale_from_a_start_to_an_end():
    pitches = [60, 62, 64, 67, 69, 72]
    paths = AR.lick_paths(pitches, [62], [67], 3)
    assert paths[0] == (0, [62, 64, 67])                     # a straight run first
    costs = [c for c, _ in paths]
    assert costs == sorted(costs)
    for _c, lick in paths:
        idx = [pitches.index(p) for p in lick]
        assert lick[0] == 62
        assert lick[-1] == 67
        assert all(1 <= abs(b - a) <= 2 for a, b in zip(idx, idx[1:]))
    assert AR.lick_paths(pitches, [61], [67], 3) == []       # a start outside the scale
    plain = {tuple(p): c for c, p in AR.lick_paths(pitches, [62], [64, 67], 4)}
    marked = {tuple(p): c for c, p in AR.lick_paths(pitches, [62], [64, 67], 4, repeat=67)}
    assert plain
    assert all(marked[p] == plain[p] + (0.5 if p[-1] == 67 else 0) for p in plain)


def test_lick_frets_stay_in_the_held_notes_position():
    lick = [69, 67, 64]
    frets = AR.lick_frets(lick, (2, 8), 22)                  # held on the B string, fret 8 (G)
    assert all(abs(f - 8) <= AR.FILL_POSITION for _s, f in frets)
    assert all(AR.GUITAR_HIGH_TO_LOW[s - 1] + f == p for (s, f), p in zip(frets, lick))
    assert AR.lick_frets([88], (6, 1), 22) is None           # no place within three frets of fret 1
    assert AR.lick_frets([64], (1, 2), 22) == [(1, 0)]       # the open string counts when the position reaches it
    assert AR.lick_frets([64], (1, 5), 22) == [(2, 5)]


def test_fill_without_chord_symbols_ends_on_a_neighbour_of_the_next_note(songs):
    song = songs['4/4']
    held, nxt = AR.Note(Fr(0), Fr(4), 72, 4, 13), AR.Note(Fr(4), Fr(5), 76, 4, 17)
    lick = AR._fill(song, held, nxt, 22, [])                 # no chord: any pentatonic neighbour of E (D, G) or E
    assert len(lick) == 6
    assert lick[-1][0] + AR.FILL_EIGHTH == 4
    assert lick[-1][1] in (74, 76, 79)
    assert AR._fill(song, AR.Note(Fr(0), Fr(2), 72, 4, 13), AR.Note(Fr(2), Fr(3), 76, 4, 17), 22, []) is None


LINE_BEATS = {'4/4': 4, '3/4': 6, 'D': 4}


def _held_line_ends(monkeypatch, song, name):
    """Lines of LINE_BEATS quarters, each sung as its first quarter and one note held to the line's end."""
    n = LINE_BEATS[name]
    monkeypatch.setattr(song, 'lines', [(Fr(a), Fr(a + n)) for a in range(0, int(song.length), n)])
    real = AR.melody_events

    def events(s):
        out = []
        for e in real(s):
            if e[0] % n > 1:                                 # held over: the line's second note goes on
                out[-1][1] = e[1]
            else:
                out.append(e)
        return out

    monkeypatch.setattr(AR, 'melody_events', events)


def _even_shapes(monkeypatch):
    """The place rules alone: every fill keeps its place's own even lick (the figures of _shape_fills are tested
    below) and no guitar idiom (_fill_idioms, tested below)."""
    monkeypatch.setattr(AR, '_shape_fills', lambda song, notes, cands, licks, mf, tl, tonic=None, names=None: {
        i: (0, [(s, s + u, p, st, fr) for s, p, st, fr in lick]) for i, (lick, _line, u) in licks.items()})
    _no_idioms(monkeypatch)


def _no_idioms(monkeypatch):
    """Every fill keeps its lick as _shape_fills gave it (no guitar idiom of _fill_idioms)."""
    monkeypatch.setattr(AR, '_fill_idioms', lambda song, held, rest, lick, *a: (lick, []))


def _fill_split(part, lead):
    """(the part's notes that are the lead's, the licks as lists of notes in time order): a lick note never starts
    where a lead note does."""
    starts = {n.start for n in lead.notes}
    melody, licks = [], []
    for n in part.notes:
        if n.start in starts:
            melody.append(n)
        elif licks and licks[-1][-1].end == n.start:
            licks[-1].append(n)
        else:
            licks.append([n])
    return melody, licks


def test_no_fill_where_no_line_ends_on_a_long_note(songs):
    for song in songs.values():
        part = AR.build_lead_fills(song)
        lead = AR.build_lead(song)
        assert part.info['fills'] == part.info['fill_notes'] == 0
        assert part.name == 'lead_fills'
        assert [(n.start, n.end, n.midi, n.string, n.fret) for n in part.notes] == \
            [(n.start, n.end, n.midi, n.string, n.fret) for n in lead.notes]


@pytest.mark.parametrize('name', ['4/4', '3/4', 'D'])
def test_fills_lead_from_a_held_line_end_into_the_next_line(songs, name, monkeypatch):
    """The strict rule alone (the widened one, _more_fills, is tested below)."""
    song = songs[name]
    _held_line_ends(monkeypatch, song, name)
    monkeypatch.setattr(AR, '_more_fills', lambda *a: None)
    _even_shapes(monkeypatch)
    part = AR.build_lead_fills(song)
    lead = AR.build_lead(song)
    assert part.name == 'lead_fills'
    assert not part.strums
    assert not part.templates
    melody, licks = _fill_split(part, lead)
    assert len(melody) == len(lead.notes)
    assert part.info['fills'] == len(licks) > 0
    assert part.info['fill_notes'] == sum(map(len, licks))
    assert part.info['notes'] == len(part.notes)
    lines = [song.line_of(n.start) for n in lead.notes]
    filled = []
    for k, (m, n) in enumerate(zip(melody, lead.notes)):
        assert (m.start, m.midi, m.string, m.fret) == (n.start, n.midi, n.string, n.fret)
        nxt = melody[k + 1] if k + 1 < len(melody) else None
        lick = next((li for li in licks if m.start < li[0].start and (nxt is None or li[0].start < nxt.start)), None)
        if lick is None:
            assert m.end == n.end                            # the melody unchanged outside the fills
            continue
        pulse = pulse_length(song.measure_at(n.start).ts)
        assert lines[k + 1] != lines[k]
        assert n.end - n.start >= 2 * pulse     # only at a line end on a long note
        assert m.end == lick[0].start
        assert m.end - m.start >= pulse            # the held note cut, one pulse kept
        assert lick[-1].end == nxt.start                                      # into the next line, no overlap
        assert AR.FILL_NOTES[0] <= len(lick) <= AR.FILL_NOTES[1]
        scale = AR._pentatonic(song, n.start)
        chord = next(sp for a, b, sp, _ in AR.chord_timeline(song, False) if a <= lick[-1].start < b)
        assert lick[-1].midi == nxt.midi or (abs(lick[-1].midi - nxt.midi) <= 2 and lick[-1].midi % 12 in chord.tones)
        assert 1 <= abs(lick[0].midi - m.midi) <= 3                           # a scale step from the held note
        for i, x in enumerate(lick):
            assert x.end - x.start == AR.FILL_EIGHTH
            assert x.midi % 12 in scale
            assert abs(x.midi - m.midi) <= AR.FILL_RANGE
            assert abs(x.fret - m.fret) <= AR.FILL_POSITION
            assert OPEN_LOW_TO_HIGH[x.string] + x.fret == x.midi
            prev = lick[i - 1] if i else None
            hopo = prev is not None and AR.S2B.is_hopo_pair((6 - prev.string, prev.fret), (6 - x.string, x.fret))
            assert x.legato == hopo
            assert not x.slide
            assert not x.vibrato
            assert not x.tremolo
            assert not x.palm_mute
            assert not x.harmonic
        filled.append(lines[k])
    assert all(b - a >= AR.FILL_LINE_GAP for a, b in zip(filled, filled[1:]))     # at most one fill per two lines
    timeline = AR.chord_timeline(song, False)
    for k, n in enumerate(lead.notes[:-1]):                  # a line end left out: next to a fill, or no lick fits
        if lines[k + 1] != lines[k] and lines[k] not in filled:
            assert (any(abs(lines[k] - f) < AR.FILL_LINE_GAP for f in filled)
                    or AR._fill(song, n, lead.notes[k + 1], 22, timeline) is None)
    if name != 'D':                                          # in D the first line's G7 has no pentatonic tone next to G
        assert filled[0] == 0


def test_a_section_change_always_gets_its_fill(songs, monkeypatch):
    song = songs['4/4']
    _held_line_ends(monkeypatch, song, '4/4')
    monkeypatch.setattr(AR, '_more_fills', lambda *a: None)  # the strict rule alone
    melody, licks = _fill_split(AR.build_lead_fills(song), AR.build_lead(song))
    assert [song.line_of(li[0].start) for li in licks] == [0, 2]                 # without sections
    monkeypatch.setattr(AR.SEC, 'score_sections', lambda s: [(Fr(0), 'verse'), (Fr(8), 'chorus')])
    part = AR.build_lead_fills(song)
    melody, licks = _fill_split(part, AR.build_lead(song))
    assert part.info['fills'] == len(licks) == 1
    assert licks[0][-1].end == 8       # before the chorus; lines 0, 2 left out


def test_wide_fill_takes_two_eighths_or_sixteenths(songs, monkeypatch):
    song = songs['4/4']
    held, nxt = AR.Note(Fr(0), Fr(2), 72, 4, 13), AR.Note(Fr(2), Fr(3), 76, 4, 17)
    lick, unit = AR._wide_fill(song, held, nxt, 22, [])      # a half note: one pulse kept, two eighths after it
    assert unit == AR.FILL_EIGHTH
    assert [(s, p) for s, p, _st, _f in lick] == [(1, 74), (Fr(3, 2), 76)]
    assert AR._fill(song, held, nxt, 22, []) is None         # the strict rule wants three eighths
    held = AR.Note(Fr(0), Fr(1), 72, 4, 13)
    nxt = AR.Note(Fr(3, 2), Fr(3), 76, 4, 17)                # a quarter and an eighth rest: two sixteenths
    lick, unit = AR._wide_fill(song, held, nxt, 22, [])
    assert unit == AR.FILL_SIXTEENTH
    assert [(s, p) for s, p, _st, _f in lick] == [(1, 74), (Fr(5, 4), 76)]
    assert all(OPEN_LOW_TO_HIGH[st] + f == p for _s, p, st, f in lick)
    monkeypatch.setattr(AR, 'sixteenths_fit', lambda s, t: False)
    assert AR._wide_fill(song, held, nxt, 22, []) is None    # too fast for sixteenths
    short = AR.Note(Fr(0), Fr(1, 2), 72, 4, 13)
    monkeypatch.setattr(AR, 'sixteenths_fit', lambda s, t: True)
    assert AR._wide_fill(song, short, AR.Note(Fr(3), Fr(4), 76, 4, 17), 22, []) is None   # held less than a pulse


def test_wide_candidates_line_ends_then_long_notes_then_the_last_note():
    notes = [AR.Note(Fr(a), Fr(b), 60 + k, 3, 5 + k)
             for k, (a, b) in enumerate([(0, 2), (2, 3), (3, Fr(9, 2)), (Fr(9, 2), 5), (5, 7)])]
    out = AR._wide_candidates(None, notes, {1})
    assert [i for i, _n in out] == [1, 0, 2, 3, 4]
    assert [n for _i, n in out[:4]] == [notes[2], notes[1], notes[3], notes[4]]
    last = out[-1][1]                                        # the turnaround: back into the last note itself
    assert (last.start, last.midi, last.string, last.fret) == (7, 64, 3, 9)
    assert AR._wide_candidates(None, [], set()) == []


def _two_beat_song(lines=8):
    """Lines of four quarters, a half note on every second beat: (song, notes, the line-end candidates)."""
    song = SimpleNamespace(lines=[(Fr(a), Fr(a + 4)) for a in range(0, 4 * lines, 4)])
    notes = [AR.Note(Fr(a), Fr(a + 2), 60, 3, 5) for a in range(0, 4 * lines, 2)]
    return song, notes, [(i, i // 2, False) for i in range(1, len(notes) - 1, 2)]


def test_fill_unit_is_the_mean_line():
    assert AR._fill_unit(SimpleNamespace(lines=[(Fr(0), Fr(4)), (Fr(4), Fr(10))])) == 5
    assert AR._fill_unit(SimpleNamespace(lines=[])) == AR._fill_unit(None) == 4


def test_fill_weights_verse_end_middle_line_end(monkeypatch):
    song, notes, cands = _two_beat_song()
    w = AR._fill_weights(song, notes, cands)
    assert w[15] == AR.FILL_WEIGHT_TURN                      # the song's last note: the turnaround
    assert w[7] == AR.FILL_WEIGHT_MIDDLE                     # the line end at the middle (into bar 16 of 32)
    assert all(w[i] == AR.FILL_WEIGHT_LINE for i, _l, _s in cands if i != 7)
    assert set(w) == {i for i, _l, _s in cands} | {15}       # a phrase end inside a line weighs nothing
    song.section_words = []
    monkeypatch.setattr(AR.SEC, 'score_sections', lambda s: [(Fr(0), 'verse'), (Fr(16), 'chorus')])
    cands[3] = (7, 3, True)                                  # the last note before the chorus
    w = AR._fill_weights(song, notes, cands)
    assert w[7] == w[15] == AR.FILL_WEIGHT_TURN
    assert w[3] == w[11] == AR.FILL_WEIGHT_MIDDLE            # each section's middle (into 8 and 24)
    assert AR._fill_weights(song, [], []) == {}


def test_place_score_spread_first_then_weight_and_comfort():
    held, nxt = AR.Note(Fr(6), Fr(8), 60, 3, 5), AR.Note(Fr(8), Fr(9), 62, 3, 7)
    assert AR._place_score(held, nxt, 0, [], 4) == 2 + AR.FILL_COMFORT        # 8 from the song start, two lines
    assert AR._place_score(held, nxt, 0.5, [10], 4) == 0.5 + 0.5 + AR.FILL_COMFORT
    whole = AR.Note(Fr(2), Fr(8), 60, 3, 5)                  # held six quarters: counted as a whole note
    assert AR._place_score(whole, nxt, 0, [], 4) == 2 + 2 * AR.FILL_COMFORT


def test_best_place_takes_the_best_scored_place_whose_lick_fits():
    song, notes, cands = _two_beat_song(4)
    places = [(i, notes[i + 1], 0) for i, _l, _s in cands]   # landing on 4, 8, 12
    tried = []

    def find(i, nxt):
        tried.append(i)
        return None if i == 5 else 'lick'
    assert AR._best_place(notes, places, [], 4, find) == (3, notes[4], 'lick')   # 12 failed, then 8
    assert tried == [5, 3]
    tried.clear()
    assert AR._best_place(notes, places, [8], 4, find)[0] == 1    # 4 and 12 equally far from 0 and 8: the earlier
    assert tried == [1]
    assert AR._best_place(notes, [places[2]], [], 4, find) is None


def test_strict_fills_spread_over_the_song_not_in_time_order(monkeypatch):
    song, notes, cands = _two_beat_song(5)                   # line ends into 4, 8, 12, 16 (lines 0-3)
    fail = set()
    monkeypatch.setattr(AR, '_fill', lambda s, held, nxt, mf, tl: None if held.start in fail else ['lick', held.start])
    assert list(AR._strict_fills(song, notes, cands, 22, [])) == [7, 3]    # time order would give 1, 5
    assert all(v == (['lick', notes[i].start], i // 2, AR.FILL_EIGHTH)
               for i, v in AR._strict_fills(song, notes, cands, 22, []).items())
    fail.add(Fr(14))                                         # the last line end has no lick
    assert list(AR._strict_fills(song, notes, cands, 22, [])) == [5, 1]
    fail.clear()
    cands[1] = (3, 1, True)                                  # a section change: first, whatever the spread
    assert list(AR._strict_fills(song, notes, cands, 22, [])) == [3, 7]


def test_more_fills_one_per_four_lines_spread_over_the_song(monkeypatch):
    song, notes, cands = _two_beat_song()                    # 8 lines: two fills
    seen = []

    def wide(s, held, nxt, max_fret, timeline):
        seen.append(held.start)
        return None if held.start == 14 else (['lick'], AR.FILL_SIXTEENTH)

    monkeypatch.setattr(AR, '_wide_fill', wide)
    licks = {}
    AR._more_fills(song, notes, cands, licks, 22, [])
    # first the turnaround (farthest from the start), then the middle line end (index 7, held at 14) finds no lick;
    # the line end into 12 ties with the places into 14, 18 and 20 (weight and spread balance out): the earliest wins
    assert licks == {15: (['lick'], 7, AR.FILL_SIXTEENTH), 5: (['lick'], 2, AR.FILL_SIXTEENTH)}
    assert seen == [30, 14, 10]
    strict = [(Fr(27) + k * AR.FILL_EIGHTH, 62, 3, 7) for k in range(2)]       # lands on 28
    licks = {13: (strict, 6, AR.FILL_EIGHTH)}
    seen.clear()
    AR._more_fills(song, notes, cands, licks, 22, [])
    # the turnaround is too near the strict fill: the middle (no lick), then the line end into 12 (ties with 14)
    assert list(licks) == [13, 5]
    assert seen == [14, 10]
    licks = {}
    AR._more_fills(SimpleNamespace(lines=[]), notes, [], licks, 22, [])
    assert list(licks) == [15]                               # at least one fill
    licks = {k: (strict, k, AR.FILL_EIGHTH) for k in (0, 1)}
    seen.clear()
    AR._more_fills(song, notes, cands, licks, 22, [])
    assert seen == []                                        # the strict rule already gave one per four lines


@pytest.mark.parametrize('name', ['4/4', '3/4', 'D'])
@pytest.mark.parametrize('share', [None, 2])                # the real share; one fill per two lines (the short songs)
def test_the_widened_rule_keeps_the_strict_licks(songs, name, share, monkeypatch):
    song = songs[name]
    _held_line_ends(monkeypatch, song, name)
    if share:
        monkeypatch.setattr(AR, 'FILL_WIDE_SHARE', share)
    _even_shapes(monkeypatch)
    lead = AR.build_lead(song)
    full = AR.build_lead_fills(song)
    real = AR._more_fills
    monkeypatch.setattr(AR, '_more_fills', lambda *a: None)
    strict = AR.build_lead_fills(song)
    monkeypatch.setattr(AR, '_more_fills', real)
    _m, strict_licks = _fill_split(strict, lead)
    melody, licks = _fill_split(full, lead)
    key = lambda li: [(n.start, n.end, n.midi, n.string, n.fret, n.legato) for n in li]
    assert all(key(li) in [key(x) for x in licks] for li in strict_licks)
    assert full.info['fills'] == len(licks) >= len(strict_licks)
    target = max(1, len(song.lines) // AR.FILL_WIDE_SHARE)
    if len(licks) > len(strict_licks):
        assert len(strict_licks) < target
        assert len(licks) <= target
    if name == 'D' and share == 2:
        assert len(licks) > len(strict_licks)                # the first line's end needs the shorter lick
    lines = [song.line_of(li[0].start - Fr(1, 64)) for li in licks]
    assert len(set(lines)) == len(lines)                      # one fill per line at most
    starts = sorted(n.start for n in lead.notes)
    for li in licks:
        unit = li[0].end - li[0].start
        assert unit in (AR.FILL_EIGHTH, AR.FILL_SIXTEENTH)
        assert all(x.end - x.start == unit for x in li)
        assert AR.FILL_SHORT_NOTES <= len(li) <= AR.FILL_NOTES[1]
        k = max(i for i, m in enumerate(melody) if m.start < li[0].start)
        m, n = melody[k], lead.notes[k]
        pulse = pulse_length(song.measure_at(n.start).ts)
        assert m.end == li[0].start
        assert m.end - m.start >= pulse
        assert li[-1].end == (starts[k + 1] if k + 1 < len(starts) else n.end)   # never over a sung onset
        assert all(OPEN_LOW_TO_HIGH[x.string] + x.fret == x.midi for x in li)


def _meter(ts, beat_seconds=None):
    song = SimpleNamespace(measure_at=lambda q: SimpleNamespace(ts=ts, key=0))
    if beat_seconds:
        song.beat_seconds = beat_seconds
    return song


def test_fill_figures_by_meter_and_tempo():
    names = lambda song: {f.name for f in AR._fill_figures(song, 0)}
    assert names(_meter((4, 4))) == {'even', 'rest', 'dotted', 'sixteenths', 'anticipation', 'triplet'}
    assert names(_meter((4, 4), 0.5)) == {'even', 'rest', 'dotted', 'sixteenths', 'anticipation'}   # 0.125 s: no triplets
    assert names(_meter((4, 4), 0.4)) == {'even', 'rest', 'dotted', 'anticipation'}                # no sixteenths
    compound = AR._fill_figures(_meter((6, 8)), 0)
    assert {f.name for f in compound} == {'even', 'rest', 'lilt', 'sixteenths'}
    assert all(f.length % Fr(3, 2) == 0 for f in compound)           # the meter's groups of three eighths
    assert AR.FillFigure('rest', (Fr(1, 2),) * 2, Fr(1, 2)).length == Fr(3, 2)


def test_answer_direction_and_lick_contour():
    notes = [AR.Note(Fr(k), Fr(k + 1), m, 4, 13) for k, m in enumerate([60, 64, 64, 67, 64])]
    assert AR.answer_direction(notes, 2) == -1               # the line rose into its end: the answer falls
    assert AR.answer_direction(notes, 4) == 1
    assert AR.answer_direction(notes, 0) == 0
    assert AR.lick_contour(72, [74, 76, 74]) == 1
    assert AR.lick_contour(72, [69, 67, 69]) == -1
    assert AR.lick_contour(72, [74, 72]) == 0


def test_figure_lick_rhythm_and_answer():
    song = _meter((4, 4))
    held, nxt = AR.Note(Fr(0), Fr(4), 72, 4, 13), AR.Note(Fr(4), Fr(5), 72, 4, 13)
    dotted = AR.FillFigure('dotted', (Fr(3, 4), Fr(1, 4), Fr(1, 2)))
    for direction, target in ((1, 72), (-1, 69)):
        nxt = AR.Note(Fr(4), Fr(5), target, 4, target - 59)
        cost, lick = AR._figure_lick(song, held, nxt, dotted, direction, 22, [])
        assert [(s, e) for s, e, *_ in lick] == [(Fr(5, 2), Fr(13, 4)), (Fr(13, 4), Fr(7, 2)), (Fr(7, 2), 4)]
        assert AR.lick_contour(72, [p for _s, _e, p, _st, _f in lick]) == direction
        assert cost < AR.FILL_CONTOUR_COST
        assert all(OPEN_LOW_TO_HIGH[st] + f == p for _s, _e, p, st, f in lick)
    falling = AR.Note(Fr(4), Fr(5), 67, 3, 12)               # the target lies below: the rising answer must turn
    even = AR.FillFigure('even', (Fr(1, 2),) * 3)
    cost, lick = AR._figure_lick(song, held, falling, even, 1, 22, [])
    assert cost >= AR.FILL_CONTOUR_COST
    assert abs(lick[-1][2] - 67) <= 2
    anticipation = AR.FillFigure('anticipation', (Fr(1), Fr(1, 2)))
    _cost, lick = AR._figure_lick(song, held, AR.Note(Fr(4), Fr(5), 76, 4, 17), anticipation, 1, 22, [])
    assert lick[-1][2] == 76
    assert lick[-1][1] == 4
    assert lick[0][:2] == (Fr(5, 2), Fr(7, 2))
    low = AR.Note(Fr(0), Fr(4), 40, 0, 0)                    # no place on the neck for a lick into E1
    assert AR._figure_lick(song, low, AR.Note(Fr(4), Fr(5), 28, 0, 0), even, 0, 22, []) is None


def test_shape_options_longest_at_a_turn_short_at_a_line_end():
    song = _meter((4, 4))
    held, nxt = AR.Note(Fr(0), Fr(4), 72, 4, 13), AR.Note(Fr(4), Fr(5), 76, 4, 17)
    long = AR._shape_options(song, held, nxt, True, 1, 22, [])
    short = AR._shape_options(song, held, nxt, False, 1, 22, [])
    assert long
    assert short
    assert min(f.length for _c, f, _n in long) >= 3 - Fr(1, 2)        # three quarters free: within an eighth of it
    assert max(f.length for _c, f, _n in short) <= AR.FILL_SHORT_PULSES
    assert {f.name for _c, f, _n in short} >= {'even', 'rest', 'dotted', 'sixteenths', 'anticipation', 'triplet'}
    for _c, f, lick in long + short:
        assert lick[-1][1] == 4
        assert lick[0][0] - f.rest >= 1
        assert all(a[1] == b[0] for a, b in zip(lick, lick[1:]))
    assert AR._shape_options(song, held, AR.Note(Fr(1), Fr(2), 76, 4, 17), True, 1, 22, []) == []
    six = AR._shape_options(_meter((6, 8)), AR.Note(Fr(0), Fr(6), 72, 4, 13), AR.Note(Fr(6), Fr(7), 76, 4, 17),
                            False, 1, 22, [])
    assert six
    assert all(f.length % Fr(3, 2) == 0 for _c, f, _n in six)


def test_shape_fills_vary_rhythm_and_contour_and_keep_the_place(monkeypatch):
    song = _meter((4, 4))
    song.lines = [(Fr(a), Fr(a + 4)) for a in range(0, 32, 4)]
    notes = [AR.Note(Fr(a), Fr(a + 4), 72, 4, 13) for a in range(0, 32, 4)]
    cands = [(i, i, False) for i in range(len(notes) - 1)]
    licks = {}
    for i in (0, 2, 4, 6, 7):
        nxt = AR._fill_target(notes, i)
        licks[i] = (AR._fill(song, notes[i], nxt, 22, []), i, AR.FILL_EIGHTH)
    shaped = AR._shape_fills(song, notes, cands, licks, 22, [])
    assert list(shaped) == [0, 2, 4, 6, 7]
    shapes = []
    for i, (rest, lick) in shaped.items():
        end = notes[i + 1].start if i + 1 < len(notes) else notes[i].end
        assert lick[-1][1] == end
        assert lick[0][0] - rest >= notes[i].start + 1
        assert all(a[1] == b[0] for a, b in zip(lick, lick[1:]))
        shapes.append(([e - s for s, e, *_ in lick], rest, AR.lick_contour(72, [x[2] for x in lick])))
    assert all(a != b for a, b in zip(shapes, shapes[1:]))   # never the previous fill's rhythm and contour
    assert len({(tuple(d), r) for d, r, _c in shapes}) == len(shapes)       # here even every rhythm differs
    assert sum(shapes[-1][0]) + shapes[-1][1] >= 3 - Fr(1, 2)  # the turnaround (the song's last note): the longest
    assert all(sum(d) + r <= AR.FILL_SHORT_PULSES for d, r, _c in shapes[:-1])
    monkeypatch.setattr(AR, '_shape_options', lambda *a: [])  # no figure fits: the place's own even lick
    own = AR._shape_fills(song, notes, cands, licks, 22, [])
    assert own[0] == (0, [(s, s + AR.FILL_EIGHTH, p, st, f) for s, p, st, f in licks[0][0]])


def _chord(root, suffix=''):
    return CH.make_spec(root, root, suffix)


def test_fill_mode_and_its_tonic_triad_without_chords():
    song = _meter((4, 4))
    song.length = Fr(8)
    ends_on = lambda m: [AR.Note(Fr(0), Fr(4), 72, 4, 13), AR.Note(Fr(4), Fr(8), m, 4, m - 59)]
    assert AR.fill_mode(song, ends_on(72), []) == (0, False)
    assert AR.fill_mode(song, ends_on(69), []) == (9, True)                  # ends on the relative minor's tonic
    assert AR.fill_mode(song, ends_on(72), [(0, 8, _chord(9, 'm'), 'Am')]) == (9, True)
    assert AR.fill_mode(song, ends_on(72), [(0, 8, _chord(9), 'A')]) == (9, True)    # a Picardy third
    assert AR.fill_mode(song, ends_on(69), [(0, 8, _chord(0), 'C')]) == (0, False)
    assert AR.fill_mode(song, [], []) == (0, False)
    tl = [(0, 8, _chord(0), 'C')]
    assert AR.fill_timeline(song, ends_on(72), tl) is tl
    assert AR.fill_timeline(song, [], []) == []
    (a, b, spec, name), = AR.fill_timeline(song, ends_on(69), [])
    assert (a, b, name) == (0, 8, '')
    assert spec.root == 9
    assert spec.minor
    assert spec.tones == {9, 0, 4}
    (_a, b, spec, _n), = AR.fill_timeline(song, [AR.Note(Fr(0), Fr(12), 72, 4, 13)], [])
    assert b == 12
    assert spec.tones == {0, 4, 7}


def test_on_beat_and_dominant():
    assert AR._on_beat(_meter((4, 4)), Fr(1))
    assert not AR._on_beat(_meter((4, 4)), Fr(1, 2))
    assert AR._on_beat(_meter((6, 8)), Fr(3, 2))
    assert not AR._on_beat(_meter((6, 8)), Fr(1))
    assert AR._dominant(_chord(7), 0)
    assert AR._dominant(_chord(7, '7'), 0)
    assert not AR._dominant(_chord(7, 'm'), 0)
    assert not AR._dominant(_chord(0), 0)
    assert not AR._dominant(None, 0)
    assert AR._dominant(_chord(4), 9)                                         # E major in A minor


def test_lick_harmony_ok():
    c, g, scale = _chord(0), _chord(7), {0, 2, 4, 7, 9}
    assert not AR.lick_harmony_ok([74, 72], [c, c], [True, False], 72)     # D on the beat over C
    assert AR.lick_harmony_ok([74, 72], [c, c], [False, True], 72)         # passing D, C on the beat
    assert AR.lick_harmony_ok([74, 72], [None, None], [True, True], 72)    # no chord: no wish
    assert AR.lick_harmony_ok([71], [g], [False], 72, 0, scale)            # the leading tone passes into the tonic
    assert not AR.lick_harmony_ok([71], [g], [False], 74, 0, scale)        # ... only into the tonic
    assert not AR.lick_harmony_ok([71], [g], [True], 72, 0, scale)         # ... only off the beat
    assert not AR.lick_harmony_ok([71], [c], [False], 72, 0, scale)        # ... only over the dominant
    assert not AR.lick_harmony_ok([71], [g], [False], 72, None, scale)
    assert AR.lick_harmony_ok([71, 72], [g, c], [False, True], 74, 0, scale)
    assert not AR.lick_harmony_ok([71, 72], [g, g], [False, True], 74, 0, scale)   # C on the beat over G


def test_fill_and_figure_lick_put_chord_tones_on_the_beats():
    song = _meter((4, 4))
    held, nxt = AR.Note(Fr(0), Fr(4), 72, 4, 13), AR.Note(Fr(4), Fr(5), 72, 4, 13)
    tl = [(0, 8, _chord(0), 'C')]
    lick = AR._fill(song, held, nxt, 22, tl)
    assert lick
    assert all(p % 12 in {0, 4, 7} for s, p, _st, _f in lick if s % 1 == 0)
    even = AR.FillFigure('even', (Fr(1, 2),) * 3)
    _cost, lick = AR._figure_lick(song, held, nxt, even, 0, 22, tl)
    assert [p % 12 in {0, 4, 7} for s, _e, p, _st, _f in lick if s % 1 == 0] == [True]
    four = AR.FillFigure('even', (Fr(1, 2),) * 4)               # starts on a beat: neither scale neighbour A / D fits C
    assert AR._figure_lick(song, held, nxt, four, 0, 22, tl) is None
    odd = [(0, 8, _chord(6), 'F#')]                                     # no pentatonic note is a tone of F#
    assert AR._figure_lick(song, held, nxt, even, 0, 22, odd) is None
    assert AR._fill(song, held, nxt, 22, odd) is not None                 # the place keeps its (unharmonic) lick


def test_figure_lick_leading_tone_over_the_dominant():
    song = _meter((4, 4))
    held = AR.Note(Fr(0), Fr(4), 72, 4, 13)
    g7 = [(0, 4, _chord(7, '7'), 'G7'), (4, 8, _chord(0), 'C')]
    pitches, scale = AR._lick_pitches(song, held, [_chord(7)], 0)
    assert 71 in pitches
    assert 71 % 12 not in scale
    assert 71 not in AR._lick_pitches(song, held, [_chord(0)], 0)[0]
    assert 71 not in AR._lick_pitches(song, held, [_chord(7)], None)[0]
    seen = False
    for durs in ((Fr(1, 2),) * 2, (Fr(1, 2),) * 4, (Fr(1, 2),) * 6):
        fig = AR.FillFigure('even', durs)
        for target in (72, 74, 76):
            nxt = AR.Note(Fr(4), Fr(5), target, 4, target - 59)
            found = AR._figure_lick(song, held, nxt, fig, 0, 22, g7, tonic=0)
            if found is None:
                continue
            ps = [p for _s, _e, p, _st, _f in found[1]]
            for k, p in enumerate(ps):
                if p % 12 not in scale:
                    seen = True
                    assert p % 12 == 11
                    assert (ps + [target])[k + 1] == p + 1
                    assert found[1][k][0] % 1 != 0
    assert seen


def _echo_song():
    song = _meter((4, 4))
    song.lines = [(Fr(0), Fr(1)), (Fr(1), Fr(8))]
    notes = [AR.Note(Fr(0), Fr(1), 64, 4, 5), AR.Note(Fr(1), Fr(2), 67, 4, 8), AR.Note(Fr(2), Fr(5, 2), 69, 4, 10),
             AR.Note(Fr(5, 2), Fr(6), 72, 4, 13)]
    return song, notes


def test_echo_motifs_are_the_lines_last_sung_notes():
    song, notes = _echo_song()
    assert AR.echo_motifs(song, notes, 3) == [([67, 69, 72], (Fr(1), Fr(1, 2), Fr(1))),
                                              ([69, 72], (Fr(1, 2), Fr(1, 2)))]   # the first note is another line
    same = [AR.Note(Fr(k), Fr(k + 1), 72, 4, 13) for k in range(4)]
    assert AR.echo_motifs(song, same, 3) == []                                    # no pitch change: nothing to echo
    assert AR.echo_motifs(song, notes, 0) == []


def test_echo_lick_keeps_rhythm_and_contour_and_the_target():
    song = _meter((4, 4))
    held = AR.Note(Fr(0), Fr(4), 72, 4, 13)
    motif = ([67, 69, 72], (Fr(1, 2), Fr(1, 2), Fr(1)))
    cost, fig, lick = AR._echo_lick(song, held, AR.Note(Fr(4), Fr(5), 72, 4, 13), motif, 22, [])
    assert cost == 0
    assert fig == AR.FillFigure('echo', motif[1])
    assert [(s, e, p) for s, e, p, _st, _f in lick] == [(Fr(2), Fr(5, 2), 67), (Fr(5, 2), Fr(3), 69), (Fr(3), Fr(4), 72)]
    assert all(OPEN_LOW_TO_HIGH[st] + f == p for _s, _e, p, st, f in lick)
    cost, _fig, lick = AR._echo_lick(song, held, AR.Note(Fr(4), Fr(5), 79, 3, 20), motif, 22, [])
    ps = [p for _s, _e, p, _st, _f in lick]
    assert cost > 0
    assert ps[0] < ps[1] < ps[2]
    assert ps[-1] in (76, 79)
    assert all(p % 12 in {0, 2, 4, 7, 9} for p in ps)
    assert AR._echo_lick(song, held, AR.Note(Fr(2), Fr(3), 72, 4, 13), motif, 22, []) is None    # no room
    quick = ([67, 69, 72], (Fr(1, 4), Fr(1, 4), Fr(1, 2)))
    assert AR._echo_lick(song, held, AR.Note(Fr(4), Fr(5), 72, 4, 13), quick, 22, []) is not None
    assert AR._echo_lick(_meter((4, 4), 0.4), held, AR.Note(Fr(4), Fr(5), 72, 4, 13), quick, 22, []) is None
    on_d = [(0, 8, _chord(2, 'm'), 'Dm')]                                          # the beat note must be D, F or A
    found = AR._echo_lick(song, held, AR.Note(Fr(4), Fr(5), 72, 4, 13), motif, 22, on_d)
    assert found is None or found[2][-1][2] % 12 in {2, 5, 9}


def test_shape_fills_prefer_an_echo_about_one_fill_in_three():
    song = _meter((4, 4))
    song.lines = [(Fr(a), Fr(a + 8)) for a in range(0, 48, 8)]
    notes = []
    for a in range(0, 48, 8):
        notes += [AR.Note(Fr(a), Fr(a + 1), 67, 4, 8), AR.Note(Fr(a + 1), Fr(a + 2), 69, 4, 10),
                  AR.Note(Fr(a + 2), Fr(a + 8), 72, 4, 13)]
    cands = [(i, i // 3, False) for i in range(2, len(notes) - 1, 3)]
    licks = {i: (AR._fill(song, notes[i], AR._fill_target(notes, i), 22, []), line, AR.FILL_EIGHTH)
             for i, line, _s in cands}
    names = {}
    shaped = AR._shape_fills(song, notes, cands, licks, 22, [], 0, names)
    assert list(names) == list(shaped) == sorted(licks)
    echoes = [i for i in names if names[i] == 'echo']
    assert echoes[0] == 2
    assert len(echoes) == 2
    rest, lick = shaped[2]
    ps = [p for _s, _e, p, _st, _f in lick]
    assert rest == 0
    assert len(ps) in (2, 3)
    assert ps == sorted(set(ps))
    assert abs(ps[-1] - 67) <= 2
    assert [e - s for s, e, *_ in lick] == [1] * len(ps)                          # the sung quarters
    monkeypatch_free = AR._shape_fills(song, notes, cands, licks, 22, [])       # names and tonic are optional
    assert monkeypatch_free == shaped


@pytest.mark.parametrize('name', ['4/4', '3/4', 'D'])
def test_lead_fills_figures_in_the_part(songs, name, monkeypatch):
    song = songs[name]
    _held_line_ends(monkeypatch, song, name)
    _no_idioms(monkeypatch)                                  # the figures alone (the idioms: tested below)
    lead = AR.build_lead(song)
    part = AR.build_lead_fills(song)
    starts = sorted(n.start for n in lead.notes)
    melody, licks = _fill_split(part, lead)
    assert part.info['fills'] == len(licks) > 0
    assert part.info['fill_notes'] == sum(map(len, licks))
    assert 0 <= part.info['fill_echoes'] <= part.info['fills']
    for li in licks:
        k = max(i for i, m in enumerate(melody) if m.start < li[0].start)
        pulse = pulse_length(song.measure_at(melody[k].start).ts)
        assert melody[k].start + pulse <= melody[k].end <= li[0].start       # cut, maybe a rest, one pulse kept
        assert li[0].start - melody[k].end <= Fr(1, 2)
        assert li[-1].end == (starts[k + 1] if k + 1 < len(starts) else lead.notes[k].end)
        assert all(OPEN_LOW_TO_HIGH[x.string] + x.fret == x.midi for x in li)


def test_lead_fills_registry_entry(monkeypatch):
    v = VR.VARIANTS['lead_fills']
    assert v.instrument == 'lead'
    assert v.sections
    assert v.xml_slot == 'main'
    assert v.tone == 'lead_blues'
    assert v.available(object()) is True
    assert v.intro == {'H': 'Lead: dallam kitöltésekkel', 'E': 'Lead: melody with fills', 'X': 'Lead: Melodie mit Fills'}
    keys = list(VR.VARIANTS)
    assert keys.index('lead_fills') == keys.index('lead_tremolo') + 1
    monkeypatch.setattr(AR, 'build_lead_fills', lambda s: ('fills', s))
    assert v.build('S') == ('fills', 'S')


def test_xml_and_audio_of_the_fills(songs, tmp_path, monkeypatch):
    song = songs['4/4']
    tl = rsxml.Timeline(song, make_plan(song))
    _held_line_ends(monkeypatch, song, '4/4')
    part = AR.build_lead_fills(song)
    assert part.info['fills'] > 0
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Lead', 'lead', 1, 0)
    root = ET.fromstring(text)
    notes = root.findall('levels/level/notes/note')
    assert len(notes) % len(part.notes) == 0                 # every note in every pass of the plan
    hopos = sum(n.legato for n in part.notes)                # written unless the hand moves into a pull-off
    assert hopos
    assert 0 < sum(n.get('hopo') == '1' for n in notes) <= hopos * len(notes) // len(part.notes)
    assert all(n.get('leftHand') != '-1' for n in notes if n.get('fret') != '0')
    p = tmp_path / '001_lead_fills.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    out = AU.synth_part(part, tl, 8000)
    lick = next(n for n in part.notes if n.end - n.start == AR.FILL_EIGHTH)
    t0 = float(tl.plan.time_at(lick.start))
    assert abs(out[int((t0 + 0.02) * 8000):int((t0 + 0.1) * 8000)]).max() > 0.01


# --------------------------------------------------------------------------- lead_fills: guitar idioms (step 7g)

def _n(s, e, midi, string, fret, **kw):
    """A lick Note from quarter numbers (string 0 = low E)."""
    return AR.Note(Fr(s), Fr(e), midi, string, fret, **kw)


def test_blue_note_hammers_or_slides_the_minor_third_into_the_major_third(songs, monkeypatch):
    song = songs['4/4']                                      # C major
    monkeypatch.setattr(AR, 'sixteenths_fit', lambda s, t: True)
    lick = [_n(0, '1/2', 62, 4, 3), _n('1/2', 1, 64, 4, 5, legato=True), _n(1, '3/2', 67, 4, 8)]
    bonus, out = AR._blue_note(song, lick, 0, False, [], False)
    assert bonus == 0
    grace, main = out[1], out[2]
    assert (grace.start, grace.end, grace.midi, grace.string, grace.fret) == (Fr(1, 2), Fr(3, 4), 63, 4, 4)
    assert grace.legato                                      # from fret 3 on the same string
    assert (main.start, main.end, main.midi, main.fret, main.legato, main.slide) == (Fr(3, 4), 1, 64, 5, True, False)
    assert out[0] is lick[0]
    assert out[3] is lick[2]
    _bonus, out = AR._blue_note(song, lick, 0, False, [], True)
    assert (out[2].legato, out[2].slide) == (False, True)
    tonic = [(Fr(0), Fr(4), CH.make_spec(0, 0, ''), '')]
    assert AR._blue_note(song, lick, 0, False, tonic, False)[0] == AR.FILL_BLUE_TONIC_BONUS
    assert AR._blue_note(song, lick, 0, True, [], False) is None                 # not in a minor key
    assert AR._blue_note(song, [_n(0, '1/4', 64, 4, 5)], 0, False, [], False) is None   # too short to split
    monkeypatch.setattr(AR, 'sixteenths_fit', lambda s, t: False)
    assert AR._blue_note(song, lick, 0, False, [], False) is None                 # too fast for the grace


def test_bend_of_keeps_to_comfortable_strings_and_frets():
    assert AR._bend_of(_n(0, 1, 64, 3, 9), 0, False) == 2      # E on the G string: from D, a whole tone
    assert AR._bend_of(_n(0, 1, 69, 3, 14), 0, False) == 2     # A (the sixth) from G
    assert AR._bend_of(_n(0, 1, 64, 2, 14), 0, False) == 1     # on the D string only the half tone from E flat
    assert AR._bend_of(_n(0, 1, 64, 2, 14), 0, True) == 0      # ... and not in a minor key
    assert AR._bend_of(_n(0, 1, 57, 3, 2), 0, False) == 0      # A at fret 2: the bend would start on the open string
    assert AR._bend_of(_n(0, 1, 52, 1, 7), 0, False) == 0      # the A string: no bend
    assert AR._bend_of(_n(0, '1/4', 64, 3, 9), 0, False) == 0  # a sixteenth: too short
    assert AR._bend_of(_n(0, 1, 62, 3, 7), 0, False) == 0      # D: not a bend target


def test_bend_takes_the_longest_note_and_picks_the_note_after_it():
    lick = [_n(0, '1/2', 62, 3, 7), _n('1/2', '3/2', 64, 3, 9, legato=True), _n('3/2', 2, 62, 3, 7, legato=True)]
    bonus, out = AR._bend(lick, 0, False)
    assert bonus == 0.25
    b = out[1]
    assert (b.midi, b.fret, b.bend, b.legato) == (62, 7, 2, False)
    assert not out[2].legato
    assert AR._bend([_n(0, 1, 62, 3, 7)], 0, False) is None


def test_double_stops_put_the_key_third_under_the_last_notes(songs):
    song = songs['4/4']
    lick = [_n(0, '1/2', 67, 4, 8), _n('1/2', 1, 62, 4, 3), _n(1, '3/2', 64, 4, 5)]
    assert AR._stop_of(song, lick[2], 22) == (((3, 5), (2, 5)), 'thirds')
    assert AR._stop_of(song, lick[2], 22, 'sixths')[1] == 'sixths'
    _bonus, keep, stops = AR._double_stops(song, lick, 22)
    assert keep == lick[:1]                                  # a figure in parallel thirds
    assert [(s, e) for s, e, _ in stops] == [(Fr(1, 2), 1), (1, Fr(3, 2))]
    assert stops[0][2] == ((3, 4), (2, 3))
    _bonus, keep, stops = AR._double_stops(song, lick[1:], 22)
    assert keep == lick[1:2]
    assert len(stops) == 1
    assert AR._double_stops(song, [_n(0, 1, 61, 4, 2)], 22) is None              # C sharp: not in the key


def test_slide_into_the_first_lick_note_or_between_two(songs):
    held = _n(0, 2, 60, 4, 1)
    lick = [_n(2, '5/2', 62, 4, 3), _n('5/2', 3, 67, 4, 8)]
    bonus, out = AR._slide(held, 0, lick)
    assert bonus == AR.FILL_SLIDE_INTO_BONUS
    assert out[0].slide
    assert not out[0].legato
    assert not out[1].slide
    bonus, out = AR._slide(held, Fr(1, 2), lick)             # after a rest: between the lick notes
    assert out[1].slide
    assert not out[0].slide
    assert bonus == 5 / 20
    assert AR._slide(held, Fr(1, 2), [_n(2, 3, 62, 4, 3), _n(3, 4, 64, 5, 0)]) is None


def test_open_pull_off_where_the_position_allows_it():
    lick = [_n(0, '1/2', 61, 4, 2), _n('1/2', 1, 59, 3, 4), _n(1, '3/2', 61, 4, 2)]
    out, done = AR._open_pull_off(lick)
    assert done
    assert (out[1].string, out[1].fret, out[1].midi, out[1].legato) == (4, 0, 59, True)
    assert out[2].legato                                     # hammered on from the open B string
    high = [_n(0, '1/2', 66, 4, 7), _n('1/2', 1, 59, 3, 4)]
    assert AR._open_pull_off(high) == (high, False)          # from fret 7: no


def test_fill_idioms_rotate_and_count(songs, monkeypatch):
    song = songs['4/4']
    monkeypatch.setattr(AR, 'sixteenths_fit', lambda s, t: True)
    held = _n(0, 2, 60, 4, 1)

    def lick():
        return [_n(2, '5/2', 62, 4, 3), _n('5/2', 3, 64, 4, 5, legato=True), _n(3, 4, 67, 4, 8)]
    used, counts, kinds = {}, {}, []
    for _ in range(5):
        before = dict(used)
        notes, stops = AR._fill_idioms(song, held, 0, lick(), (0, False), 22, [], used, counts)
        kinds.append(next(k for k in used if used[k] != before.get(k, 0)))
    assert kinds == ['slide', 'bend', 'blue', 'double', 'none']   # by score, each used once before any again
    assert counts['blue_notes'] == counts['slides'] == counts['bends'] == 1
    assert counts['double_stops'] == 2                       # the last two notes in parallel thirds
    assert counts['vibrato'] == 4                            # the held last quarter, unless it is a double stop
    assert counts['open_pull_offs'] == 0
    notes, stops = AR._fill_idioms(song, held, 0, lick(), (0, True), 22, [], {}, {})
    assert notes[-1].vibrato
    assert all(x.midi in (62, 64, 67) for x in notes)


def test_lead_fills_idioms_in_the_part_and_its_xml(songs, monkeypatch, tmp_path):
    song = songs['4/4']
    _held_line_ends(monkeypatch, song, '4/4')
    part = AR.build_lead_fills(song)
    for k in AR.FILL_IDIOM_INFO:
        assert part.info[f'fill_{k}'] >= 0
    assert part.info['fill_double_stops'] == len(part.strums) == len(part.regions)
    bent = AR.Note(Fr(0), Fr(2), 62, 3, 7, bend=2)
    part.notes = [n for n in part.notes if n.start >= 2]
    part.notes.insert(0, bent)
    tl = rsxml.Timeline(song, make_plan(song))
    text = rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Lead', 'lead', 1, 0)
    root = ET.fromstring(text)
    assert root.find('arrangementProperties').get('bends') == '1'
    first = root.find('levels/level/notes/note')
    assert (first.get('bend'), first.get('fret')) == ('2', '7')
    values = first.findall('bendValues/bendValue')
    assert len(values) == 1
    assert values[0].get('step') == '2.000'
    assert float(first.get('time')) < float(values[0].get('time')) < float(first.get('time')) + float(first.get('sustain'))
    p = tmp_path / '001_lead_fills.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    assert rsxml.technique_flags(part)['bends'] == 1


def test_a_bent_note_glides_up_in_the_check_audio():
    sr = 8000
    plain, bent = AU.np.zeros(sr * 2), AU.np.zeros(sr * 2)
    AU._tone(plain, sr, 0.1, 1.0, 62, 1.0, 0.0, harm=(1.0,))
    AU._tone(bent, sr, 0.1, 1.0, 62, 1.0, 0.0, harm=(1.0,), bend=2)
    head = slice(int(0.1 * sr), int(0.1 * sr) + 16)                     # the first 2 ms
    assert AU.np.allclose(plain[head], bent[head], atol=0.05)          # starts at the fretted pitch
    tail = slice(int(0.8 * sr), int(1.0 * sr))
    zero = lambda y: AU.np.sum(AU.np.diff(AU.np.sign(y[tail])) != 0)
    assert zero(bent) > zero(plain) * 1.1                     # ends a whole tone higher
