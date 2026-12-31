"""The slapped melody: bass_melody_slap (the thumb slaps the melody, a long
or stressed note ends in its popped octave) and bass_melody_slap_expr (hammer-ons on slurred pairs, a dead-note line
pick-up, a slide into a section's first note, a fall-off on its last; step 2b: chk-pops, ghost pick-ups and popped
rest answers, limited per bar and by tempo)."""
from fractions import Fraction as Fr

import numpy as np
import pytest

import check_rs
from conftest import make_plan
from sjjrs import arrange as AR
from sjjrs import audio as AU
from sjjrs import rsxml
from sjjrs import variants as VR
from test_melody_octaves import Ev, Song, onsets

KEYS = ('bass_melody_slap', 'bass_melody_slap_expr')


def covered(part, s, e):
    """The notes (dead notes left out) that sound from s to e, checked to follow each other without a gap."""
    notes = sorted((n for n in part.notes if s <= n.start < e and not n.mute), key=lambda n: n.start)
    assert notes[0].start == s
    assert notes[-1].end == e
    assert all(a.end == b.start for a, b in zip(notes, notes[1:]))
    return notes


MELODY = [Ev(0, 1, 60), Ev(1, 2, 64), Ev(2, 4, 67), Ev(4, Fr(9, 2), 72), Ev(Fr(9, 2), 5, 62), Ev(5, 8, 60)]


def test_the_thumb_slaps_the_melody_and_only_long_or_stressed_notes_pop_their_octave():
    song = Song(MELODY)
    part = AR.build_bass(song, variant='bass_melody_slap')
    assert part.name == 'bass_melody_slap'
    assert part.strings == 4
    assert part.open == [28, 33, 38, 43]
    assert part.strums == []
    assert [(n.start, n.end, n.midi, n.slap, n.pop) for n in part.notes] == [
        (0, Fr(1, 2), 36, True, False), (Fr(1, 2), 1, 48, False, True),     # a quarter on the bar's first beat
        (1, 2, 40, True, False),                                             # a quarter on beat 2: whole
        (2, 3, 31, True, False), (3, 4, 43, False, True),                     # a half note pops on its last pulse
        (4, Fr(9, 2), 36, True, False), (Fr(9, 2), 5, 38, True, False),       # eighths: whole
        (5, 7, 36, True, False), (7, 8, 48, False, True)]
    for x in MELODY:                                                         # the total length of every note unchanged
        covered(part, x.start, x.end)
    for n in part.notes:
        assert (n.string <= 1) if n.slap else (n.string >= 2)                # no slapped note above the A string
        assert part.open[n.string] + n.fret == n.midi
        assert n.fret <= AR.SLAP_MAX_FRET
    pops = [n for n in part.notes if n.pop]
    for p in pops:
        low = next(n for n in part.notes if n.end == p.start)
        assert p.midi == low.midi + 12
        assert p.string == low.string + 2
        assert p.fret == low.fret + 2
    assert onsets(part) == sorted({0, Fr(1, 2), 1, 2, 3, 4, Fr(9, 2), 5, 7})
    assert part.info == {'notes': 9, 'chords': 0, 'octave_shift': -24, 'folded': 0, 'events': 6, 'drop_d': False,
                         'highest_fret': 7, 'slaps': 6, 'pops': 3, 'plain': 0, 'splits': 3}


def test_slap_split():
    song = Song([])
    stop = AR.OctaveEvent(Fr(0), Fr(1), 36, 36, 'stop', ((1, 3), (3, 5)))
    assert AR.slap_split(song, stop) == Fr(1, 2)
    assert AR.slap_split(song, AR.OctaveEvent(Fr(0), Fr(3, 2), 36, 36, 'stop', stop.pos)) == 1
    assert AR.slap_split(song, AR.OctaveEvent(Fr(1), Fr(2), 36, 36, 'stop', stop.pos)) is None
    assert AR.slap_split(song, AR.OctaveEvent(Fr(1), Fr(3), 36, 36, 'stop', stop.pos)) == 2
    assert AR.slap_split(song, AR.OctaveEvent(Fr(0), Fr(1, 2), 36, 36, 'single', stop.pos)) is None
    assert AR.slap_split(song, AR.OctaveEvent(Fr(1), Fr(3), 57, 57, 'plain', ((1, 12), None))) is None


def test_a_note_the_shape_cannot_place_stays_plain_and_whole():
    song = Song([Ev(0, 1, 36), Ev(1, 2, 38), Ev(2, 3, 40), Ev(3, 6, 57)])
    part = AR.build_bass_melody_slap(song)
    last = part.notes[-1]
    assert (last.start, last.end, last.midi, last.slap, last.pop) == (3, 6, 57, False, False)
    assert part.open[last.string] + last.fret == 57
    assert part.info['plain'] == 1
    assert part.info['splits'] == 1


MELISMA = [Ev(0, 1, 36), Ev(1, Fr(3, 2), 38, melisma=True), Ev(Fr(3, 2), 2, 40, melisma=True), Ev(2, 4, 36)]


def test_expr_ornaments():
    part = AR.build_bass(Song(MELISMA), variant='bass_melody_slap_expr')
    assert part.name == 'bass_melody_slap_expr'
    got = [(n.start, n.end, n.midi, n.string, n.fret, n.slap, n.pop, n.legato, n.slide, n.fall_off, n.mute)
           for n in part.notes]
    assert got == [
        (0, Fr(1, 4), 34, 1, 1, True, False, False, False, False, False),     # the section's first note: a slapped grace
        (Fr(1, 4), Fr(1, 2), 36, 1, 3, False, False, False, True, False, False),   # ... sliding into it, then the
        (Fr(1, 2), Fr(3, 4), 36, 1, 3, True, False, False, False, False, True),    # chk-pop: a thumbed ghost and its
        (Fr(3, 4), 1, 48, 3, 5, False, True, False, False, False, False),     # popped octave a sixteenth later
        (1, Fr(3, 2), 38, 1, 5, True, False, False, False, False, False),     # after a popped octave: slapped again
        (Fr(3, 2), 2, 40, 1, 7, False, False, True, False, False, False),     # the slurred pair: hammered on, not slapped
        (2, 4, 36, 1, 3, True, False, False, False, True, False)]             # the last note: whole, falling off
    for x in MELISMA[1:]:
        covered(part, x.start, x.end)
    assert part.info['hammer_ons'] == 1
    assert part.info['slides'] == 1
    assert part.info['fall_offs'] == 1
    assert part.info['dead_notes'] == 1
    assert part.info['splits'] == 1
    assert part.info['chk_pops'] == 1
    plain = AR.build_bass_melody_slap(Song(MELISMA))
    assert not any(n.legato or n.slide or n.fall_off or n.mute for n in plain.notes)


def test_expr_slurred_pair_after_a_split_note_is_slapped_again():
    """Nothing may sound between the two notes of a hammer-on: after a popped octave the second note is slapped."""
    part = AR.build_bass_melody_slap_expr(Song([Ev(0, 1, 36), Ev(1, 2, 38, slur=True), Ev(2, 3, 40)]))
    second = next(n for n in part.notes if n.start == 1)
    assert second.slap
    assert not second.legato


def test_expr_fall_off_moves_a_low_a_string_note_to_the_e_string():
    part = AR.build_bass_melody_slap_expr(Song([Ev(0, 1, 36), Ev(1, 3, 34)]))
    last = part.notes[-1]
    assert (last.midi, last.string, last.fret, last.slap, last.fall_off) == (34, 0, 6, True, True)
    low = AR.build_bass_melody_slap_expr(Song([Ev(0, 1, 36), Ev(1, 3, 29)]))
    assert not low.notes[-1].fall_off
    assert low.info['fall_offs'] == 0      # E string fret 1: nothing to slide down


def test_expr_dead_note_pick_up_where_the_melody_rests_before_a_line():
    events = [Ev(1, 2, 36), Ev(2, 3, 40), Ev(4, 5, 38), Ev(5, 6, 36), Ev(6, 7, 38), Ev(Fr(15, 2), 8, 40)]
    part = AR.build_bass_melody_slap_expr(Song(events, lines=[(0, 4), (4, 6), (6, 9)]))
    dead = [n for n in part.notes if n.mute]
    assert [(n.start, n.end, n.slap, n.string, n.fret) for n in dead] == [(Fr(7, 2), 4, True, 1, 5)]
    assert part.info['dead_notes'] == 1           # the first line and a line without a rest before it: none
    assert not any(n.mute for n in AR.build_bass_melody_slap(Song(events, lines=[(0, 4), (4, 6), (6, 9)])).notes)


def test_expr_slide_needs_a_fret_and_room():
    low = AR.build_bass_melody_slap_expr(Song([Ev(0, 2, 29), Ev(2, 3, 33), Ev(3, 4, 36)]))
    assert not any(n.slide for n in low.notes)                              # E string fret 1: no grace below
    one = AR.build_bass_melody_slap_expr(Song([Ev(0, 2, 30), Ev(2, 3, 33), Ev(3, 4, 36)]))
    assert [(n.start, n.fret, n.slide) for n in one.notes[:2]] == [(0, 1, False), (Fr(1, 4), 2, True)]
    short = AR.build_bass_melody_slap_expr(Song([Ev(Fr(1, 2), 1, 36), Ev(1, 3, 33)]))
    assert not any(n.slide for n in short.notes)                            # an eighth: no room for a grace


class BarMeasure:
    ts = (4, 4)
    length = Fr(4)
    key = None

    def __init__(self, q):
        self.start = Fr(q) // 4 * 4
        self.vidx = int(self.start // 4) + 1
        self.end = self.start + 4


class BarSong(Song):
    """Song with 4/4 bars of four quarters (the funk limit counts per bar) and an optional recording tempo."""

    def __init__(self, events, lines=(), beat_seconds=None):
        super().__init__(events, lines)
        self.beat_seconds = beat_seconds

    def measure_at(self, q):
        return BarMeasure(q)


def figure(part):
    return [(n.start, n.end, n.midi, n.string, n.slap, n.pop, n.mute) for n in part.notes]


def melody_kept(part, melody):
    """Every melody note still starts with its own (thumbed) pitch, nothing else starts inside a note's slapped part."""
    for x in melody:
        assert any(n.start == x.start and not n.mute and not n.pop for n in part.notes)


def test_melody_funk_unit_is_a_sixteenth_an_eighth_or_nothing_by_tempo():
    assert AR.melody_funk_unit(BarSong([]), 0) == Fr(1, 4)                          # no tempo: a slow song
    assert AR.melody_funk_unit(BarSong([], beat_seconds=0.6), 0) == Fr(1, 4)        # a sixteenth of 0.15 s
    assert AR.melody_funk_unit(BarSong([], beat_seconds=0.4), 0) == Fr(1, 2)        # 0.1 s: eighths
    assert AR.melody_funk_unit(BarSong([], beat_seconds=0.2), 0) is None            # an eighth of 0.1 s: none


CHK = [Ev(0, 2, 36), Ev(2, 3, 38), Ev(3, 4, 40), Ev(4, 5, 36)]


def test_expr_chk_pop_on_a_split_long_note():
    part = AR.build_bass_melody_slap_expr(BarSong(CHK))
    assert figure(part)[:4] == [
        (0, Fr(1, 4), 34, 1, True, False, False),                          # the section-start slide grace ...
        (Fr(1, 4), 1, 36, 1, False, False, False),                         # ... into the slapped first pulse
        (1, Fr(5, 4), 36, 1, True, False, True),                           # chk: a thumbed ghost on the split
        (Fr(5, 4), Fr(3, 2), 48, 3, False, True, False)]                   # pop: short, a sixteenth after the beat
    plain = AR.build_bass_melody_slap(BarSong(CHK))
    assert [(n.start, n.end, n.pop) for n in plain.notes[:2]] == [(0, 1, False), (1, 2, True)]
    melody_kept(part, CHK)
    assert part.info['chk_pops'] == 2                                       # and the quarter starting bar 2
    fast = AR.build_bass_melody_slap_expr(BarSong(CHK, beat_seconds=0.4))           # eighths: the pop on the offbeat
    assert [(n.start, n.end, n.pop, n.mute) for n in fast.notes[2:4]] == [(1, Fr(3, 2), False, True),
                                                                           (Fr(3, 2), 2, True, False)]
    none = AR.build_bass_melody_slap_expr(BarSong(CHK, beat_seconds=0.2))           # too fast: the plain pop
    assert none.info['chk_pops'] == 0
    assert (1, 2, True, False) in [(n.start, n.end, n.pop, n.mute) for n in none.notes]


def test_expr_chk_pop_needs_two_units_in_the_popped_part():
    """A quarter on the bar's first beat pops on its second eighth: a sixteenth grid fits ghost + pop, eighths do not."""
    events = [Ev(0, 1, 36), Ev(1, 2, 38)]
    assert AR.build_bass_melody_slap_expr(BarSong(events)).info['chk_pops'] == 1
    fast = AR.build_bass_melody_slap_expr(BarSong(events, beat_seconds=0.4))
    assert fast.info['chk_pops'] == 0
    assert fast.info['splits'] == 1


def test_expr_ghost_pick_up_into_a_stressed_note_after_a_rest():
    events = [Ev(0, Fr(1, 2), 36), Ev(1, 2, 38), Ev(Fr(5, 2), 3, 40), Ev(3, Fr(7, 2), 36)]
    part = AR.build_bass_melody_slap_expr(BarSong(events))
    ghosts = [(n.start, n.end, n.midi, n.slap) for n in part.notes if n.mute]
    assert ghosts == [(Fr(3, 4), 1, 38, True)]       # into beat 2; the note on the 'and' of 3 is not stressed
    assert part.info['ghosts'] == 1
    melody_kept(part, events)
    assert not any(n.mute for n in AR.build_bass_melody_slap(BarSong(events)).notes)


def test_expr_rest_answer_pops_the_octave_of_the_note_before_the_rest():
    events = [Ev(0, Fr(1, 2), 36), Ev(Fr(1, 2), 1, 38), Ev(2, 3, 40)]
    part = AR.build_bass_melody_slap_expr(BarSong(events))
    answers = [(n.start, n.end, n.midi, n.string, n.pop) for n in part.notes if n.pop and n.start >= 1]
    assert answers == [(Fr(5, 4), Fr(3, 2), 50, 3, True)]             # the octave of D, a sixteenth after the rest begins
    ghost = next(n for n in part.notes if n.mute)
    assert (ghost.start, ghost.end) == (Fr(7, 4), 2)                  # and the ghost pick-up into beat 3 after it
    assert part.info['answers'] == 1
    assert part.info['ghosts'] == 1
    melody_kept(part, events)


def test_expr_no_answer_in_a_short_rest():
    short = AR.build_bass_melody_slap_expr(BarSong([Ev(Fr(1, 2), 1, 36), Ev(Fr(5, 4), 2, 38)]))
    assert short.info['answers'] == 0                                  # a sixteenth of rest: no room


def test_expr_funk_figures_are_limited_per_bar(monkeypatch):
    """Bar 1 offers a chk-pop and three rest answers: only the first MELODY_FUNK_PER_BAR (in time order) are played."""
    events = [Ev(0, 1, 36), Ev(Fr(3, 2), 2, 38), Ev(Fr(5, 2), 3, 40), Ev(Fr(7, 2), 4, 36)]
    part = AR.build_bass_melody_slap_expr(BarSong(events))
    per_bar = AR.MELODY_FUNK_PER_BAR
    assert per_bar == 2
    assert (part.info['chk_pops'], part.info['answers']) == (1, 1)
    assert not any(n.pop for n in part.notes if n.start >= 2)          # the later answers are left out
    melody_kept(part, events)
    monkeypatch.setattr(AR, 'MELODY_FUNK_PER_BAR', 9)
    free = AR.build_bass_melody_slap_expr(BarSong(events))
    assert (free.info['chk_pops'], free.info['answers']) == (1, 3)
    budget = AR._FunkBudget(BarSong(events))
    monkeypatch.setattr(AR, 'MELODY_FUNK_PER_BAR', 2)
    assert [budget.take('ghosts', t) for t in (0, 1, 2, 4)] == [True, True, False, True]
    assert budget.figures == {'chk_pops': 0, 'ghosts': 3, 'answers': 0}


def test_registry_entries():
    keys = list(VR.of('bass'))
    after_octaves = keys.index('bass_melody_octaves_expr')
    slap_at = keys.index('bass_melody_slap')
    slap_expr_at = keys.index('bass_melody_slap_expr')
    assert slap_at == after_octaves + 1
    assert slap_expr_at == slap_at + 1
    for key, texts in (('bass_melody_slap', ('Basszus: dallam slappel', 'Bass: slapped melody', 'Bass: Melodie mit Slap')),
                       ('bass_melody_slap_expr', ('Basszus: dallam slappel, díszített', 'Bass: slapped melody, expressive',
                                                  'Bass: Melodie mit Slap, ausdrucksvoll'))):
        v = VR.VARIANTS[key]
        assert v.sections
        assert v.tone == 'bass_round'
        intro = (v.intro['H'], v.intro['E'], v.intro['X'])
        assert intro == texts
        flags = AR.BASS_VARIANTS[key]
        assert flags == (None, False, False, True)
        assert key not in AR.NOTES_REQUIRED                                 # melody-built: every song


@pytest.mark.parametrize('key', KEYS)
def test_xml_passes_check_rs_and_audio_renders(song, tmp_path, key):
    part = AR.build_bass(song, variant=key)
    assert part.notes
    assert part.info['slaps']
    assert part.info['pops']
    assert all(n.string <= 1 for n in part.notes if n.slap)
    melody = [e[0] for e in AR.melody_events(song)]
    assert set(melody) <= set(onsets(part))                                 # every melody onset kept
    tl = rsxml.Timeline(song, make_plan(song))
    out = AU.synth_part(part, tl, 22050)
    t0 = float(tl.plan.time_at(onsets(part)[0]))
    assert np.abs(out[int((t0 + 0.02) * 22050):int((t0 + 0.2) * 22050)]).max() > 0.01
    p = tmp_path / f'001_{key}.xml'
    p.write_text(rsxml.instrument_xml(part, tl, song, 1, 'Dal', 'Bass', 'bass'), encoding='utf-8')
    assert check_rs.check_instrument(p) == []
