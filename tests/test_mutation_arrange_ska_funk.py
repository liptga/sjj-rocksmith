"""Mutation-killing tests of arrange._ska_bar_beats, build_rhythm_ska, funk_symbol, funk_grid, funk_shape,
build_rhythm_funk and hymn_voice_lines."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

from sjjrs import arrange as AR
from sjjrs import chords as CH


class _Bar:
    def __init__(self, ts, start, length, vidx):
        self.ts, self.start, self.length, self.vidx = ts, Fr(start), Fr(length), vidx
        self.end = self.start + self.length


def _beats(bar, bl, nb, several):
    return [(float(t), j) for t, j in AR._ska_bar_beats(bar, Fr(bl), nb, several)]


def test_ska_bar_beats_pickup_counts_from_its_end():
    assert _beats(_Bar((4, 4), 0, 2, 0), 1, 4, True) == [(0, 2), (1, 3)]           # j, step, order, end of the bar
    assert _beats(_Bar((4, 4), 10, 1, 0), 1, 4, True) == [(10, 3)]
    assert _beats(_Bar((4, 4), 0, 3, 0), 1, 4, True) == [(0, 1), (1, 2), (2, 3)]   # no slicing of the order
    assert _beats(_Bar((4, 4), 0, 2, 0), 1, 4, False) == [(0, 0), (1, 1)]          # a lone short bar is no pickup


def test_ska_bar_beats_only_the_first_short_bar_of_a_song_is_a_pickup():
    # not the first bar: forward from its start (a pickup rule would count from the end: 0.5, 1.5)
    assert _beats(_Bar((4, 4), 4, Fr(5, 2), 1), 1, 4, True) == [(4, 0), (5, 1)]
    # the first bar as long as a full bar is no pickup (bl not dividing the bar tells forward from backward)
    assert _beats(_Bar((4, 4), 0, 4, 0), Fr(3, 2), 3, True) == [(0, 0), (1.5, 1), (3, 2)]
    # a full bar of 3/4 is 3 quarters (ts[0] * 4 / ts[1]): a first bar of exactly that is no pickup (bl not dividing it)
    assert _beats(_Bar((3, 4), 0, 3, 0), 2, 2, True) == [(0, 0), (2, 1)]
    assert _beats(_Bar((3, 4), 0, Fr(5, 2), 0), 1, 3, True) == [(0.5, 1), (1.5, 2)]    # shorter than 3: a pickup
    assert _beats(_Bar((4, 4), 0, 2, 0), 1, 4, True) == [(0, 2), (1, 3)]


def test_ska_bar_beats_count_is_length_over_the_beat():
    assert _beats(_Bar((4, 4), 4, 2, 1), Fr(1, 2), 8, False) == [(4, 0), (4.5, 1), (5, 2), (5.5, 3)]


def _region_song():
    return NS(measure_at=lambda t: NS(ts=(4, 4)))


def _spec(root, suffix=''):
    return CH.make_spec(root, root, suffix)


def _tl(*chords):
    return [(Fr(s), Fr(e), _spec(r, suf), nm) for s, e, r, suf, nm in chords]


def test_build_rhythm_ska_regions_strokes_and_state(monkeypatch):
    tl = _tl((0, 4, 2, '', 'D'), (4, 8, 7, '', 'G'), (8, 12, 0, '', 'C'), (12, 16, 5, '', 'F'), (16, 20, 9, '', 'A'))
    monkeypatch.setattr(AR, 'chord_timeline', lambda _s, _simple: tl)
    # strokes on a region's start (belongs to it), inside it, and at its end (belongs to the next one)
    grid = [(Fr(0), Fr(1, 8)), (Fr(1), Fr(1, 8)), (Fr(4), Fr(1, 8)), (Fr(8), Fr(1, 8))]
    monkeypatch.setattr(AR, 'ska_strokes', lambda _s, _m: grid)
    part = AR.build_rhythm_ska(_region_song())
    assert [(float(s.start), float(s.end), s.region) for s in part.strums] == \
        [(0, 0.125, 0), (1, 1.125, 0), (4, 4.125, 1), (8, 8.125, 2)]
    assert part.info == {'mode': 'backbeat', 'strokes': 4, 'chords': 3, 'skipped': 2}     # two regions without a stroke
    # voice leading: every shape nearest to the previous one (the third is not the lowest C)
    prev, want = None, []
    for _s, _e, sp, _n in tl[:3]:
        shapes = AR.triad_shapes(AR.triad_pitches(sp))
        prev = AR.next_triad(prev, shapes)
        want.append((prev, shapes[0]))
    assert want[2][0] != want[2][1]
    assert [t.frets for t in part.templates] == [w[0] for w in want]
    # the barre of a template is the one triad_fingers finds
    assert [t.barre for t in part.templates] == [AR.triad_fingers(t.frets)[1] for t in part.templates]
    assert any(t.barre for t in part.templates)


def test_funk_symbol_unusual_bar_length_uses_the_four_beat_pattern(monkeypatch):
    song = NS(measure_at=lambda t: NS(ts=(4, 4)))
    # slot 12 = the 4th cell of the 4-beat pattern ('x.xx'); the 3-beat pattern would wrap to its 1st ('Sx.x')
    monkeypatch.setattr(AR, '_bar_offset', lambda _s, t: (Fr(3), Fr(7, 2), 4))
    assert AR.funk_symbol(song, 'sixteenths', 'plain', Fr(0)) == ('x', False)
    monkeypatch.setattr(AR, '_bar_offset', lambda _s, t: (Fr(3), Fr(3), 3))
    assert AR.funk_symbol(song, 'sixteenths', 'plain', Fr(0)) == ('S', False)


def _grid(monkeypatch, bars, fit=True):
    monkeypatch.setattr(AR, 'sixteenths_fit', lambda _s, _t: fit)
    return [float(t) for t, _m, _k in AR.funk_grid(NS(measures=bars))]


def test_funk_grid_pickup_from_its_end_and_forward_otherwise(monkeypatch):
    # pickup of a song of several bars: the grid counted back from the bar's end
    assert _grid(monkeypatch, [_Bar((4, 4), 0, Fr(5, 8), 0)] + [_Bar((4, 4), Fr(5, 8), 4, 1)])[:3] == \
        [0.125, 0.375, 0.625]                           # nothing at or after the pickup's end before the next bar
    assert _grid(monkeypatch, [_Bar((4, 4), 0, Fr(5, 8), 0), _Bar((4, 4), 2, 1, 1)]) == [0.125, 0.375, 2, 2.25, 2.5, 2.75]
    # a short bar that is not the first one starts at its start
    assert _grid(monkeypatch, [_Bar((4, 4), 0, 4, 0), _Bar((4, 4), 4, Fr(5, 8), 1)])[-2:] == [4, 4.25]
    # a lone short bar is no pickup
    assert _grid(monkeypatch, [_Bar((4, 4), 0, Fr(5, 8), 0)]) == [0, 0.25]
    # the first bar as long as a full bar (3/16 = 3/4 quarter, eighth grid) is no pickup either
    assert _grid(monkeypatch, [_Bar((3, 16), 0, Fr(3, 4), 0), _Bar((3, 16), Fr(3, 4), Fr(3, 4), 1)], False) == [0, 0.75]


def test_funk_shape_voice_leads_from_the_previous_shape():
    cmaj7, g7, c = _spec(0, 'maj7'), _spec(7, '7'), _spec(0, '')
    first, seventh = AR.funk_shape(cmaj7, None)
    assert seventh is True
    assert AR.funk_shape(g7, first) == ((-1, -1, 3, 4, 3, 3), True)          # nearest, not the lowest
    assert AR.funk_shape(c, first) == ((-1, -1, -1, 5, 5, 3), False)         # triad: nearest, not the lowest


def test_build_rhythm_funk_state_across_regions(monkeypatch):
    tl = _tl((0, 4, 0, 'maj7', 'Cmaj7'), (4, 8, 7, '7', 'G7'), (8, 12, 0, '', 'C'), (12, 16, 5, '', 'F'),
             (16, 20, 9, '', 'A'))
    monkeypatch.setattr(AR, 'chord_timeline', lambda _s, _simple: tl)
    grid = [(Fr(s), 'sixteenths', 'plain') for s in (0, 4, 8)]
    monkeypatch.setattr(AR, 'funk_grid', lambda _s: grid)
    monkeypatch.setattr(AR, 'sixteenths_fit', lambda _s, _t: True)
    bar = _Bar((4, 4), 0, 20, 0)
    song = NS(measures=[bar], measure_at=lambda t: bar)
    part = AR.build_rhythm_funk(song)
    assert part.info['skipped'] == 2
    assert part.info['chords'] == 3
    assert part.info['sevenths'] == 2
    first, _ = AR.funk_shape(tl[0][2], None)
    second, _ = AR.funk_shape(tl[1][2], first)
    third, _ = AR.funk_shape(tl[2][2], second)
    assert second != AR.funk_shape(tl[1][2], None)[0]
    assert [t.frets for t in part.templates] == [first, second, third]
    assert [t.barre for t in part.templates] == [AR.triad_fingers(t.frets)[1] for t in part.templates]
    assert any(t.barre for t in part.templates)


def test_hymn_voice_lines_passes_the_printed_chords_not_triads(monkeypatch):
    chords = [NS(start=Fr(0), root=7, bass=7, suffix='7', name='G7'),
              NS(start=Fr(4), root=0, bass=0, suffix='maj7', name='Cmaj7')]
    song = NS(is_lead_sheet=True, chords=chords, length=Fr(8), measures=[])
    seen = {}
    monkeypatch.setattr(AR, 'hymn_bass', lambda _s: [(Fr(0), Fr(8), 40)])
    monkeypatch.setattr(AR, 'melody_events', lambda _s: [])

    def lines(melody, chs, measures, length, bass):
        seen['chords'] = chs
        return {'alto': [], 'tenor': []}
    monkeypatch.setattr(AR.HV, 'lines', lines)
    out = AR.hymn_voice_lines(song)
    assert out == {'alto': [], 'tenor': [], 'bass': [(Fr(0), Fr(8), 40)]}
    assert seen['chords'] == [(Fr(0), Fr(4), CH.make_spec(7, 7, '7')), (Fr(4), Fr(8), CH.make_spec(0, 0, 'maj7'))]
