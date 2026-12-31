"""Pinned edges of the beat / strum times, the rhythm builders (capo, templates), the fingerstyle grid, the gap lines
and the vocal syllables (mutation step 157)."""
from fractions import Fraction as Fr

from sjjrs import arrange as AR
from sjjrs import chords as CH
from test_mutation_arrange2 import ChordSong, Ch, VM


class Slashes(ChordSong):
    slashes = [(Fr(1), Fr(2))]


def test_beat_times_of_a_full_first_bar_start_at_its_start():
    # 7/8 has 3.5 quarters: a full bar of a pulse that does not divide it is counted from its start, a pickup from its end
    song = ChordSong([], bars=2, ts=(7, 8))
    assert [float(t) for t in AR.beat_times(song)][:5] == [0, 1, 2, 3, 3.5]
    # 6/8, a bar 3.5 long (only the stub's length): not shorter than the 3 of the meter -> counted from its start
    song = ChordSong([], bars=2, ts=(6, 8))
    song.measures[0] = VM(0, (6, 8), 0, Fr(7, 2))
    assert [float(t) for t in AR.beat_times(song)][:3] == [0, 1.5, 3]


def test_beat_times_of_a_pickup_are_counted_back_from_its_end():
    song = ChordSong([], bars=2)
    song.measures[0] = VM(0, (4, 4), 0, 2)
    song.measures[1] = VM(1, (4, 4), 2, 6)
    assert [float(t) for t in AR.beat_times(song)] == [0, 1, 2, 3, 4, 5]
    song.measures[0] = VM(0, (4, 4), 0, Fr(5, 2))             # a pickup of 2.5 quarters: its beats lie before its end
    song.measures[1] = VM(1, (4, 4), Fr(5, 2), Fr(13, 2))
    assert [float(t) for t in AR.beat_times(song)][:3] == [0.5, 1.5, 2.5]


def test_a_pickup_has_no_beat_past_its_end():
    # the next bar is kept short so that it cannot hide a beat of the pickup that lies beyond the pickup's end
    song = ChordSong([], bars=2)
    song.measures[0] = VM(0, (4, 4), 0, 2)
    song.measures[1] = VM(1, (4, 4), 2, Fr(5, 2))
    assert [float(t) for t in AR.beat_times(song)] == [0, 1, 2]
    song.measures[0] = VM(0, (4, 4), 0, Fr(5, 2))
    song.measures[1] = VM(1, (4, 4), Fr(5, 2), 3)
    assert [float(t) for t in AR.beat_times(song)] == [0.5, 1.5, 2.5]


def test_strums_on_the_edge_of_a_slash_are_kept():
    song = Slashes([Ch(0, 0)], bars=1)
    assert [float(t) for t in AR.strum_times(song, Fr(0), Fr(4), [Fr(1), Fr(2), Fr(3)])] == [0, 1, 2, 3]
    assert [float(t) for t in AR.strum_times(song, Fr(0), Fr(4), [Fr(Fr(3, 2)), Fr(2), Fr(3)])] == [0, 1, 2, 3]


def test_printed_capo_beyond_the_costs_is_ignored():
    song = ChordSong([Ch(0, 0)], bars=1)
    song.printed_capos = [6]                                    # max_capo 5 has the costs of capos 0..5 only
    part = AR.build_rhythm(song, False, 5)
    assert 'printed_capo' not in part.info
    assert part.capo == AR.build_rhythm(ChordSong([Ch(0, 0)], bars=1), False).capo


def test_rhythm_templates_use_the_capo_and_the_chord_name_without_one():
    song = ChordSong([Ch(0, 0)], bars=1)
    song.printed_capos = [3]
    part = AR.build_rhythm(song, False)
    v = CH.find_voicing(CH.make_spec(0, 0, ''), 3)
    t = part.templates[0]
    assert part.capo == 3
    assert t.frets == CH.absolute_frets(v.frets, 3)
    assert t.name == 'A'
    part = AR.build_rhythm(ChordSong([Ch(0, 7)], bars=1), False)
    assert part.capo == 0
    assert part.templates[0].name == '7'      # the chord's own name, not the spec's


def test_power_shape_and_fingers():
    assert AR.power_shape(4) == ((0, 2, 2, -1, -1, -1), (-1, 1, 2, -1, -1, -1))   # E: on the open low E
    assert AR.power_shape(0) == ((-1, 3, 5, 5, -1, -1), (-1, 1, 3, 4, -1, -1))    # C: on the A string
    assert AR.power_shape(5) == ((1, 3, 3, -1, -1, -1), (1, 3, 4, -1, -1, -1))    # F: on the low E


def test_the_fingerstyle_capo_follows_the_full_rhythm_part_and_the_given_limit():
    song = ChordSong([Ch(0, 0, '7'), Ch(4, 5, '7')], bars=2)
    assert AR.build_rhythm(song, False, 5).capo == 1
    assert AR.build_rhythm(song, True, 5).capo == 5
    assert AR.build_rhythm_finger(song).capo == 1
    assert AR.build_rhythm_finger(song, 0).capo == 0
    song = ChordSong([Ch(0, 1), Ch(4, 6)], bars=2)
    assert AR.build_rhythm_finger(song).capo == 2               # a sixth fret is out of the default reach
    assert AR.build_rhythm_finger(song, 6).capo == 6


def test_fingerstyle_templates_carry_names_and_barres():
    part = AR.build_rhythm_finger(ChordSong([Ch(0, 2, 'maj7')], bars=1), 0)
    v = CH.find_voicing(CH.make_spec(2, 2, 'maj7'), 0)
    t = part.templates[0]
    assert part.capo == 0
    assert t.name == '2maj7'
    assert v.barre
    assert t.barre == v.barre   # name = the chord's own, without a capo
    song = ChordSong([Ch(0, 1), Ch(4, 6)], bars=2)
    part = AR.build_rhythm_finger(song)
    assert part.capo == 2
    assert part.templates[0].name == 'B'


def test_a_chord_without_voicing_is_skipped_not_the_rest(monkeypatch):
    real = CH.find_voicing
    monkeypatch.setattr(CH, 'find_voicing', lambda sp, capo=0, max_fret=12: None if sp.root == 0 else real(sp, capo, max_fret))
    part = AR.build_rhythm_finger(ChordSong([Ch(0, 0), Ch(4, 7)], bars=2))
    assert len(part.templates) == 1
    assert [float(r[0]) for r in part.regions] == [4]
    assert part.notes
    assert float(part.notes[0].start) == 4


def test_the_fingerstyle_grid_of_a_full_first_bar_counts_from_its_start():
    song = ChordSong([], bars=2, ts=(7, 8))
    grid = AR.finger_grid(song)
    assert [(float(t), k) for t, nb, k, subs in grid[:4]] == [(0, 0), (0.5, 1), (1, 2), (1.5, 3)]
    assert all(nb == 4 and subs == 2 for t, nb, k, subs in grid)


def test_gap_lines_with_close_positions_and_the_tolerance():
    # two positions in front of the same syllable: the later one is handled first, the earlier one then splits the gap
    items = [(0.0, 1.0, 'aa+'), (5.0, 6.0, 'bb')]
    assert AR.add_gap_lines(items, {3.0, 5.0}, ' +') == [(0.0, 1.0, 'aa+'), (1.5, 3.0, ' +'), (3.0, 5.0, ' +'), (5.0, 6.0, 'bb')]
    # a syllable 1e-6 before the position still counts as at it, one a second before does not
    p = 2.0
    got = AR.add_gap_lines([(0.0, 1.0, 'aa+'), (p - 1e-6, 3.0, 'bb')], {p}, ' +')
    assert len(got) == 3
    assert got[2][2] == 'bb'
    got = AR.add_gap_lines([(0.0, 1.0, 'aa+'), (1.5, 2.5, 'bb'), (3.0, 4.0, 'cc')], {2.0}, ' +')
    assert [t for _, _, t in got] == ['aa+', 'bb', ' +', 'cc']
    assert got[2][0] == 2.25


class VSong:
    def __init__(self, events):
        self.rh_events = events

    def line_verses(self):
        return [{1}]

    def verse_text(self, ev, verse, lv):
        return ev.lyrics.get(1)

    def line_of(self, q):
        return 0


class SylEv:
    def __init__(self, s, e, text, kind='single'):
        self.start, self.end, self.lyrics = Fr(s), Fr(e), {1: (text, kind)}


def test_vocals_skip_an_empty_text_and_keep_a_trailing_capital_x():
    song = VSong([SylEv(0, 1, 'AX'), SylEv(1, 2, ' '), SylEv(2, 3, 'BX', 'end')])
    assert [t for _, _, t in AR.vocals_for_verse(song, 1)] == ['AX', 'BX+']
    song = VSong([SylEv(0, 1, 'AX-', 'begin'), SylEv(1, 2, 'BX-', 'begin')])
    assert [t for _, _, t in AR.vocals_for_verse(song, 1)] == ['AX-', 'BX+']
