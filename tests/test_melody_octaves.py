"""The melody in octaves: bass_melody_octaves (every melody note with its
upper octave in the thumb-and-pop shape) and bass_melody_octaves_expr (a shape slide per line at most, hammer-ons on
the single melisma notes, the octave answering a held line end)."""
from dataclasses import replace
from fractions import Fraction as Fr

import numpy as np
import pytest

import check_rs
from conftest import make_plan
from sjjrs import arrange as AR
from sjjrs import audio as AU
from sjjrs import rsxml
from sjjrs import variants as VR

KEYS = ('bass_melody_octaves', 'bass_melody_octaves_expr')


class Ev:
    def __init__(self, s, e, p, slur=False, melisma=False):
        self.start, self.end, self.pitches = Fr(s), Fr(e), (p,)
        self.slur, self.melisma, self.fermata = slur, melisma, False


class Measure:
    ts = (4, 4)
    start = Fr(0)
    length = Fr(64)
    vidx = 1
    key = None


class Song:
    """A melody-only stand-in: one long 4/4 measure, printed lines `lines`."""
    is_lead_sheet = False

    def __init__(self, events, lines=()):
        self.rh_events = events
        self.lines = list(lines)

    def _melody_onsets(self):
        return [(e, True) for e in self.rh_events]

    def measure_at(self, q):
        return Measure()


def sounding(part, strum):
    frets = part.templates[strum.chord].frets
    return sorted(o + f for o, f in zip(part.open, frets) if f >= 0)


def onsets(part):
    return sorted([n.start for n in part.notes] + [st.start for st in part.strums])


def test_every_melody_note_is_a_double_stop_with_its_octave_in_the_slap_shape():
    song = Song([Ev(0, 1, 60), Ev(1, 2, 64), Ev(2, 3, 67), Ev(3, 4, 72), Ev(4, 6, 62)])
    part = AR.build_bass(song, variant='bass_melody_octaves')
    assert part.name == 'bass_melody_octaves'
    assert part.strings == 4
    assert part.open == [28, 33, 38, 43]
    assert part.notes == []
    assert [st.start for st in part.strums] == [0, 1, 2, 3, 4]          # the melody's own rhythm
    assert [st.end for st in part.strums] == [1, 2, 3, 4, 6]
    for st in part.strums:
        frets = part.templates[st.chord].frets
        played = [(s, f) for s, f in enumerate(frets) if f >= 0]
        assert len(played) == 2
        (ls, lf), (us, uf) = played
        assert ls <= 1
        assert us == ls + 2
        assert uf == lf + 2
        assert uf <= AR.SLAP_MAX_FRET
        lo, hi = sounding(part, st)
        octave = hi - lo
        assert octave == 12
    # shifted by -24 (36..48: 48 lies above E2 and moves down an octave); every pitch class kept
    assert [sounding(part, st)[0] % 12 for st in part.strums] == [0, 4, 7, 0, 2]
    assert part.info == {'notes': 0, 'chords': 5, 'octave_shift': -24, 'folded': 0, 'events': 5, 'drop_d': False,
                         'highest_fret': 9, 'singles': 0, 'plain': 0}


def test_slap_shape_fits_double_stop_shape():
    """The octave two strings apart is a valid double stop (one note per string, span within CHORD_MAX_SPAN), but
    double_stop_shape alone would rather take the open G: the builders set the shape themselves."""
    pos = AR.slap_position(31)[1]
    shape = AR._octave_shape(pos)
    assert shape == ((4, 3), (2, 5))
    assert AR._shape_cost(shape) is not None
    assert AR.double_stop_shape([31, 43], AR.S2B.STD_TUNING, 17) == ((4, 3), (1, 0))


def test_a_note_the_shape_cannot_place_stays_plain():
    song = Song([Ev(0, 1, 36), Ev(1, 2, 38), Ev(2, 3, 40), Ev(3, 4, 57)])  # 57: A string fret 12 even an octave down
    part = AR.build_bass_melody_octaves(song)
    assert part.info['plain'] == 1
    assert part.info['chords'] == 3
    assert [(n.start, n.midi) for n in part.notes] == [(3, 57)]
    n = part.notes[0]
    assert part.open[n.string] + n.fret == 57
    assert onsets(part) == [0, 1, 2, 3]


MELISMA = [Ev(0, 1, 36), Ev(1, Fr(3, 2), 38, melisma=True), Ev(Fr(3, 2), 2, 40, melisma=True), Ev(2, 4, 36)]


def test_short_slurred_notes_of_a_melisma_stay_single():
    part = AR.build_bass_melody_octaves(Song(MELISMA))
    assert [(n.start, n.midi) for n in part.notes] == [(1, 38), (Fr(3, 2), 40)]
    assert [st.start for st in part.strums] == [0, 2]                       # a whole pulse stays a double stop
    assert not any(n.legato for n in part.notes)
    assert part.info['singles'] == 2


def test_expr_hammers_on_between_the_single_melisma_notes():
    part = AR.build_bass_melody_octaves_expr(Song(MELISMA))
    assert [(n.midi, n.string, n.fret, n.legato) for n in part.notes] == [(38, 1, 5, False), (40, 1, 7, True)]
    assert part.info['legato'] == 1
    assert onsets(part) == [0, 1, Fr(3, 2), 2]


LEAPS = [Ev(0, 1, 35), Ev(1, 3, 40), Ev(3, 4, 36), Ev(4, 6, 40), Ev(6, 10, 36)]


def test_expr_slides_the_shape_at_most_once_a_line():
    part = AR.build_bass_melody_octaves_expr(Song(LEAPS, lines=[(0, 12)]))
    slides = [st for st in part.strums if st.slide_to is not None]
    assert len(slides) == 1                                                 # two equal candidates: the earlier one
    assert slides[0].start == 0
    assert slides[0].slide_to == 5
    assert part.info['slides'] == 1
    twice = [Ev(0, 1, 35), Ev(1, 3, 40), Ev(3, 4, 36), Ev(4, 5, 35), Ev(5, 7, 40), Ev(7, 8, 36)]
    one = AR.build_bass_melody_octaves_expr(Song(twice, lines=[(0, 8)]))
    assert [st.start for st in one.strums if st.slide_to is not None] == [0]
    two = AR.build_bass_melody_octaves_expr(Song(twice, lines=[(0, 4), (4, 8)]))
    assert [st.start for st in two.strums if st.slide_to is not None] == [0, 4]
    plain = AR.build_bass_melody_octaves(Song(LEAPS, lines=[(0, 12)]))
    assert all(st.slide_to is None for st in plain.strums)


def test_expr_never_slides_from_an_open_string_or_across_strings():
    ev = [AR.OctaveEvent(0, 1, 28, 28, 'stop', ((0, 0), (2, 2))), AR.OctaveEvent(1, 2, 31, 31, 'stop', ((0, 3), (2, 5))),
          AR.OctaveEvent(2, 3, 35, 35, 'stop', ((1, 2), (3, 4))), AR.OctaveEvent(4, 5, 36, 36, 'stop', ((1, 3), (3, 5))),
          AR.OctaveEvent(5, 6, 35, 35, 'stop', ((1, 2), (3, 4))), AR.OctaveEvent(6, 7, 36, 36, 'single', ((1, 3), (3, 5)))]
    assert [AR._octave_slide_ok(ev, i) for i in range(1, 6)] == [False, False, False, False, False]
    ev[1] = replace(ev[1], pos=((0, 1), (2, 3)))
    ev.insert(2, AR.OctaveEvent(2, 3, 33, 33, 'stop', ((0, 5), (2, 7))))
    assert AR._octave_slide_ok(ev, 2)


def test_expr_a_held_line_end_answers_with_the_octave_on_an_offbeat():
    part = AR.build_bass_melody_octaves_expr(Song(LEAPS, lines=[(0, 12)]))
    last = [n for n in part.notes if n.start >= 6]
    assert [(n.start, n.end, n.midi, n.string, n.fret) for n in last] == [(6, 10, 36, 1, 3), (Fr(15, 2), 10, 48, 3, 5)]
    assert part.info['answers'] == 1
    assert all(st.start < 6 for st in part.strums)
    plain = AR.build_bass_melody_octaves(Song(LEAPS, lines=[(0, 12)]))
    assert plain.strums[-1].start == 6
    assert plain.notes == []


def test_octave_answer_needs_room_and_a_held_note():
    song = Song([])
    held = AR.OctaveEvent(0, 2, 36, 36, 'stop', ((1, 3), (3, 5)))
    assert AR.octave_answer_time(song, held) == Fr(3, 2)
    assert AR.octave_answer_time(song, replace(held, end=Fr(7, 4))) is None
    short = Song([Ev(0, 1, 36), Ev(1, 2, 40)], lines=[(0, 4)])              # a one-beat line end: no answer
    assert AR.build_bass_melody_octaves_expr(short).info['answers'] == 0
    single = Song([Ev(0, 1, 36), Ev(1, Fr(3, 2), 38, melisma=True)], lines=[(0, 4)])
    assert AR.build_bass_melody_octaves_expr(single).info['answers'] == 0


def test_registry_entries():
    keys = list(VR.of('bass'))
    assert keys.index('bass_melody_octaves') == keys.index('bass_melody_expr') + 1
    assert keys.index('bass_melody_octaves_expr') == keys.index('bass_melody_octaves') + 1
    for key, tone, texts in (('bass_melody_octaves', 'bass_pick', ('Basszus: dallam oktávokkal', 'Bass: melody in octaves',
                                                                    'Bass: Melodie in Oktaven')),
                             ('bass_melody_octaves_expr', 'bass_chorus',
                              ('Basszus: dallam oktávokkal, díszített', 'Bass: melody in octaves, expressive',
                               'Bass: Melodie in Oktaven, ausdrucksvoll'))):
        v = VR.VARIANTS[key]
        assert v.sections
        assert v.tone == tone
        intro = (v.intro['H'], v.intro['E'], v.intro['X'])
        assert intro == texts
        flags = AR.BASS_VARIANTS[key]
        assert flags == (None, False, False, True)
        assert key not in AR.NOTES_REQUIRED                                 # melody-built: every song


@pytest.mark.parametrize('key', KEYS)
def test_xml_passes_check_rs_and_audio_renders(song, tmp_path, key):
    part = AR.build_bass(song, variant=key)
    assert part.strums
    melody = [e[0] for e in AR.melody_events(song)]
    assert set(melody) <= set(onsets(part))                                 # every melody onset kept
    if key.endswith('_expr') and not any(st.slide_to for st in part.strums):
        k = next(i for i, (a, b) in enumerate(zip(part.strums, part.strums[1:])) if a.end == b.start)
        part.strums[k].slide_to = 1                                         # a chord slide must pass check_rs too
    tl = rsxml.Timeline(song, make_plan(song))
    out = AU.synth_part(part, tl, 22050)
    t0 = float(tl.plan.time_at(onsets(part)[0]))
    assert np.abs(out[int((t0 + 0.02) * 22050):int((t0 + 0.2) * 22050)]).max() > 0.01
    p = tmp_path / f'001_{key}.xml'
    p.write_text(rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Bass', 'bass'), encoding='utf-8')
    assert check_rs.check_instrument(p) == []
