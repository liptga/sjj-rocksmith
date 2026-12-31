"""Mutation tests of leadsheet: the Ev / Measure defaults and the exact filters of vlines and quads."""
from fractions import Fraction as Fr

import leadsheet as LS


def path(pts, fill=False, stroke=True, width=1.0):
    cmds = [('M' if i == 0 else 'L', p) for i, p in enumerate(pts)]
    return {'cmds': cmds, 'fill': fill, 'stroke': stroke, 'width': width}


def test_ev_defaults_and_right_edge():
    e = LS.Ev('note', 1.0, 2.0, 'x')
    assert e.right == 1.0
    assert LS.Ev('note', 1.0, 2.0, 'x', 2.5).right == 3.5
    fields = (e.dia, e.acc, e.stem, e.tuplet, e.base, e.group)
    assert fields == (None,) * 6
    assert e.alter == 0
    assert e.flags == 0
    assert e.beams == 0
    assert e.dots == 0
    assert e.tie_start is False
    assert e.tie_stop is False
    assert e.fermata is False
    assert e.lyrics == {}


def test_measure_defaults():
    m = LS.Measure(1, 2, 3)
    assert m.events == []
    assert m.chords == []
    assert m.texts == []
    assert m.right_bar is None
    assert m.left_bar is None
    assert m.volta is None
    assert m.length is None
    assert m.ts is None
    assert m.key is None
    assert m.ok is True


def vl(*paths):
    return LS.vlines({'paths': list(paths)})


def test_vlines_filters_and_coordinates():
    assert vl(path([(5.0, 20.0), (5.005, 10.0)], width=2.0)) == [(5.0, 10.0, 20.0, 2.0)]
    assert vl(path([(0.0, 0.0), (0.01, 5.0)])) == []             # exactly 0.01 apart is not vertical
    assert vl(path([(0.0, 0.0), (0.5, 5.0)])) == []
    assert vl(path([(5.0, 0.0), (5.0, 5.0)], stroke=False)) == []
    # only M and L commands count as points
    p = path([(5.0, 0.0), (5.0, 5.0)])
    p['cmds'].append(('X', (9.0, 9.0)))
    assert vl(p) == [(5.0, 0.0, 5.0, 1.0)]


def qd(*paths):
    return LS.quads({'paths': list(paths)})


def poly(xl, xr, yl=(0.0, 4.0), yr=(1.0, 5.0), **kw):
    return path([(xl, yl[0]), (xr, yr[0]), (xr, yr[1]), (xl, yl[1])], fill=True, stroke=False, **kw)


def test_quads_averages_each_end_and_rounds_x_to_two_digits():
    assert qd(poly(10.0, 20.0)) == [(10.0, 20.0, 2.0, 3.0)]
    assert qd(poly(10.0, 20.0, yl=(0.0, 2.0), yr=(10.0, 20.0))) == [(10.0, 20.0, 1.0, 15.0)]
    q = path([(10.0, 0.0), (10.001, 4.0), (20.0, 1.0), (20.0, 5.0)], fill=True, stroke=False)
    assert qd(q) == [(10.0, 20.0, 2.0, 3.0)]                     # round(x, 3) would give three x values


def test_quads_point_count_fill_and_stroke_filters():
    p = poly(10.0, 20.0)
    p['stroke'] = True
    assert qd(p) == []
    p = poly(10.0, 20.0)
    p['fill'] = False
    assert qd(p) == []
    p5 = poly(10.0, 20.0)
    p5['cmds'].append(('L', (10.0, 0.0)))
    assert len(qd(p5)) == 1                                      # five points (closed) still count
    p6 = poly(10.0, 20.0)
    p6['cmds'] += [('L', (10.0, 0.0)), ('L', (10.0, 0.0))]
    assert qd(p6) == []
    assert qd(path([(10.0, 0.0), (20.0, 1.0), (20.0, 5.0)], fill=True, stroke=False)) == []
    p = poly(10.0, 20.0)
    p['cmds'].append(('X', (30.0, 0.0)))
    assert len(qd(p)) == 1                                       # only M and L commands count as points


def test_quads_width_rules_and_continue():
    three = path([(10.0, 0.0), (20.0, 1.0), (30.0, 5.0), (30.0, 6.0)], fill=True, stroke=False)
    one = path([(10.0, 0.0), (10.0, 1.0), (10.0, 5.0), (10.0, 6.0)], fill=True, stroke=False)
    assert qd(three) == []
    assert qd(one) == []
    assert qd(poly(10.0, 12.0)) == []                            # width 2 (sum 22 would pass)
    assert qd(poly(10.0, 13.0)) == [(10.0, 13.0, 2.0, 3.0)]      # width exactly 3 passes
    # a rejected polygon does not stop the ones after it
    assert qd(poly(10.0, 11.0), poly(10.0, 20.0)) == [(10.0, 20.0, 2.0, 3.0)]


def cpath(start, end, end2=(0.0, 0.0), extra=(), ncurves=2):
    cmds = [('M', start)]
    for i in range(ncurves):
        cmds.append(('C', (1.0, 1.0), (2.0, 2.0), end if i == 0 else end2))
    cmds.extend(extra)
    cmds.append(('Z',))
    return {'cmds': cmds, 'fill': True, 'stroke': False, 'width': 1.0}


def cv(*paths):
    return LS.curves({'paths': list(paths)})


def test_curves_ends_come_from_the_first_curve_and_the_move():
    assert cv(cpath((10.0, 5.0), (20.0, 6.0), (99.0, 98.0))) == [(10.0, 5.0, 20.0, 6.0)]
    assert cv(cpath((10.0, 5.0), (20.0, 6.0), ncurves=3)) == [(10.0, 5.0, 20.0, 6.0)]


def test_curves_path_filters():
    assert cv(cpath((10.0, 5.0), (20.0, 6.0), ncurves=1)) == []            # one curve is not a slur
    assert cv(cpath((10.0, 5.0), (20.0, 6.0), ncurves=0)) == []
    assert cv(cpath((10.0, 5.0), (20.0, 6.0), extra=[('L', (3.0, 3.0))])) == []   # only M, C, Z commands
    assert cv(cpath((10.0, 5.0), (20.0, 6.0), extra=[('X', (3.0, 3.0))])) == []
    assert len(cv(cpath((10.0, 5.0), (20.0, 6.0), ncurves=2))) == 1


def test_curves_dedupe_key_rounding():
    base = cpath((10.0, 5.0), (20.0, 6.0))
    same = [cpath((10.04, 5.0), (20.0, 6.0)),            # start x: one digit
            cpath((10.0, 5.0), (20.04, 6.0)),            # end x: one digit
            cpath((10.0, 5.4), (20.0, 6.0)),             # start y: whole number
            cpath((10.0, 5.0), (20.0, 9.0))]             # end y is not part of the key
    for v in same:
        assert cv(base, v) == [(10.0, 5.0, 20.0, 6.0)], v
    different = [cpath((10.06, 5.0), (20.0, 6.0)), cpath((10.0, 5.0), (20.06, 6.0)),
                 cpath((10.0, 5.6), (20.0, 6.0)), cpath((10.0, 15.0), (20.0, 6.0))]
    for v in different:
        assert len(cv(base, v)) == 2, v


def test_curves_duplicate_is_skipped_not_the_rest():
    base = cpath((10.0, 5.0), (20.0, 6.0))
    other = cpath((40.0, 5.0), (50.0, 6.0))
    assert cv(base, base, other, other, base) == [(10.0, 5.0, 20.0, 6.0), (40.0, 5.0, 50.0, 6.0)]


def hz(*paths):
    return LS.horizontals({'paths': list(paths)})


def test_horizontals_filters():
    assert hz(path([(10.0, 7.0), (30.0, 7.0)])) == [(10.0, 30.0, 7.0)]
    assert hz(path([(10.0, 7.0), (30.0, 12.0)])) == []
    assert hz(path([(10.0, 0.0), (30.0, 0.01)])) == []          # exactly 0.01 apart is not horizontal
    assert hz(path([(10.0, 7.0), (30.0, 7.5)])) == []
    assert hz(path([(10.0, 5.0), (30.0, 5.0), (40.0, 5.0)])) == []
    assert hz(path([(10.0, 7.0), (30.0, 7.0)], stroke=False)) == []
    p = path([(10.0, 7.0), (30.0, 7.0)])
    p['cmds'].append(('X', (50.0, 7.0)))
    p['cmds'].append(('Z',))
    assert hz(p) == [(10.0, 30.0, 7.0)]            # only M and L commands are points


def test_horizontals_order_and_y_of_the_first_point():
    assert hz(path([(10.0, 7.0), (30.0, 7.005)])) == [(10.0, 30.0, 7.0)]
    assert hz(path([(30.0, 7.0), (10.0, 7.005)])) == [(10.0, 30.0, 7.0)]


# ---- staff_vlines, dedupe_bars, read_keysig ----

def test_staff_vlines_tolerances_and_width():
    band = (0.0, 8.0)
    ok = lambda y0, y1, w=1.0: LS.staff_vlines([(5.0, y0, y1, w)], band) == [(5.0, w)]
    assert ok(0.0, 8.0)
    assert ok(0.3, 8.0)
    assert ok(0.0, 8.3)
    assert ok(-0.3, 7.7)
    assert not ok(0.4, 8.0)
    assert not ok(0.0, 8.4)        # exactly 0.4 off is outside
    assert LS.staff_vlines([(5.0, 0.0, 0.4, 1.0)], (0.0, 0.0)) == []   # exact in floating point: |0.4 - 0| is not < 0.4
    assert not ok(1.0, 8.0)
    assert not ok(0.0, 9.0)        # each end must match (and, not or)
    assert not ok(1.0, 9.0)
    assert not ok(0.0, 8.0, 0.5)
    assert ok(0.0, 8.0, 0.6)  # width must exceed 0.5
    assert LS.staff_vlines([(9.0, 0, 8, 1.0), (3.0, 0, 8, 1.0)], band) == [(3.0, 1.0), (9.0, 1.0)]


def test_dedupe_bars_gap_thick_and_first_x():
    assert LS.dedupe_bars([]) == []
    assert LS.dedupe_bars([(0.0, 1.0), (9.5, 1.0)]) == [(0.0, 0.0, False), (9.5, 9.5, False)]   # default gap is 9
    assert LS.dedupe_bars([(0.0, 1.0), (9.0, 1.0)]) == [(0.0, 0.0, False), (9.0, 9.0, False)]   # exactly the gap: apart
    assert LS.dedupe_bars([(0.0, 1.0), (8.9, 1.0)]) == [(0.0, 8.9, False)]
    assert LS.dedupe_bars([(0.0, 1.2)]) == [(0.0, 0.0, False)]                                   # 1.2 is not thick
    assert LS.dedupe_bars([(0.0, 1.3)]) == [(0.0, 0.0, True)]
    # three bars merge into one that keeps the first x, the last x and any thickness
    assert LS.dedupe_bars([(0.0, 1.0), (5.0, 1.0), (10.0, 2.0)]) == [(0.0, 10.0, True)]
    assert LS.dedupe_bars([(0.0, 2.0), (5.0, 1.0)]) == [(0.0, 5.0, True)]
    assert LS.dedupe_bars([(0.0, 1.0), (20.0, 2.0), (25.0, 1.0)]) == [(0.0, 0.0, False), (20.0, 25.0, True)]


BAND = (0.0, 8.0, 0.0, 100.0)    # spacing 2, so a head at y has dia 30 + round(8 - y)
SHARP_Y = [0, 3, -1, 2, 5, 1, 4]
FLAT_Y = [4, 1, 5, 2, 6, 3, 7]


def sharps(xs, ys=SHARP_Y, ch='#'):
    return [(x, y, ch) for x, y in zip(xs, ys)]


def test_read_keysig_counts_and_signs():
    assert LS.read_keysig([], BAND, 0.0) == (0, 0.0)
    assert LS.read_keysig(sharps([5, 10, 15]), BAND, 0.0) == (3, 15)
    assert LS.read_keysig(sharps([5, 10], FLAT_Y, 'b'), BAND, 0.0) == (-2, 10)
    # an eighth accidental (zip would cut it off, so give it a y) is never looked at: at most seven
    assert LS.read_keysig(sharps([5, 10, 15, 20, 25, 30, 35, 40], SHARP_Y + [0]), BAND, 0.0) == (7, 35)


def test_read_keysig_start_and_stop_rules():
    assert LS.read_keysig(sharps([0.0]), BAND, 0.0) == (1, 0.0)            # at the clef x itself counts
    assert LS.read_keysig([(-5.0, 0, '#')] + sharps([3.0]), BAND, 0.0) == (1, 3.0)   # before the clef is skipped
    assert LS.read_keysig(sharps([20.0]), BAND, 0.0) == (1, 20.0)          # exactly 20 after the clef is still fine
    assert LS.read_keysig(sharps([20.5]), BAND, 0.0) == (0, 0.0)
    assert LS.read_keysig([(5.0, 4, 'X')], BAND, 0.0) == (0, 0.0)          # only # and b are accidentals
    assert LS.read_keysig([(5.0, 0, '#'), (8.0, 3, 'X'), (11.0, -1, '#')], BAND, 0.0) == (1, 5.0)  # a foreign glyph ends it
    assert LS.read_keysig(sharps([5.0, 10.0], [3, 3]), BAND, 0.0) == (0, 0.0)   # wrong place for the first sharp


def test_read_keysig_spacing_and_mixed_kinds():
    assert LS.read_keysig(sharps([18.0, 26.0]), BAND, 0.0) == (2, 26.0)    # 8 apart is allowed (and y is not the gap)
    assert LS.read_keysig(sharps([18.0, 26.5]), BAND, 0.0) == (1, 18.0)    # more than 8 apart is not
    assert LS.read_keysig(sharps([18.0, 27.5]), BAND, 0.0) == (1, 18.0)
    # a flat on the place of the second flat does not continue a run of sharps
    assert LS.read_keysig([(5.0, 0, '#'), (10.0, 1, 'b')], BAND, 0.0) == (1, 5.0)


# ---- step 12: bar_length, event_base, assign_tuplets, solve_system ----

def _evs(*xs, ext=0):
    return [LS.Ev('note', x, 0, 'œ', ext) for x in xs]


def test_bar_length_and_the_deepest_event_base():
    assert LS.bar_length((3, 4)) == 3
    assert LS.bar_length((6, 8)) == 3
    assert LS.bar_length((4, 4)) == 4
    e = LS.Ev('note', 0, 0, 'œ')
    e.flags = 4
    assert LS.event_base(e) == Fr(1, 8)                 # more flags than the table has: capped, not an error


def test_assign_tuplets_picks_the_triple_inside_a_measure_nearest_to_the_number():
    # the triple needs the event on the left edge of the measure, and exactly three events are enough
    log = []
    evs = _evs(0, 10, 20)
    LS.assign_tuplets(evs, [10], [LS.Measure(0, 100, 0)], log, 5)
    assert [e.tuplet for e in evs] == [(3, 2)] * 3
    assert log == []
    # an event on the right edge belongs to the next measure
    log = []
    evs = _evs(80, 90, 100, 110)
    LS.assign_tuplets(evs, [90], [LS.Measure(0, 100, 0), LS.Measure(100, 200, 0)], log, 5)
    assert all(e.tuplet is None for e in evs)
    assert len(log) == 1
    # the number is measured to the right edge of the last head of the triple
    log = []
    evs = _evs(0, 40, 80, ext=5)
    LS.assign_tuplets(evs, [42.5], [LS.Measure(0, 100, 0)], log, 5)
    assert all(e.tuplet == (3, 2) for e in evs)
    assert log == []
    # a tie between two triples goes to the first one
    evs = _evs(0, 10, 20, 30)
    LS.assign_tuplets(evs, [15], [LS.Measure(0, 100, 0)], [], 5)
    assert [e.tuplet for e in evs] == [(3, 2)] * 3 + [None]


def test_assign_tuplets_distance_limit_and_log():
    ms = [LS.Measure(0, 100, 0)]
    evs = _evs(0, 10, 20)
    log = []
    LS.assign_tuplets(evs, [22], ms, log, 7)             # 12 away: still its triple
    assert all(e.tuplet == (3, 2) for e in evs)
    assert log == []
    evs = _evs(0, 10, 20)
    LS.assign_tuplets(evs, [23], ms, log, 7)             # 13 away: no notes
    assert all(e.tuplet is None for e in evs)
    assert log == ['song 7: triplet number at x=23.0 has no notes']
    # no events at all, and the first number without notes does not stop the next one
    log = []
    LS.assign_tuplets([], [5], ms, log, 7)
    assert log == ['song 7: triplet number at x=5.0 has no notes']
    evs = _evs(0, 10, 20)
    log = []
    LS.assign_tuplets(evs, [500, 10], ms, log, 7)
    assert all(e.tuplet == (3, 2) for e in evs)
    assert len(log) == 1


def test_solve_system_splits_events_and_time_signatures_at_the_measure_edges():
    ms = [LS.Measure(0, 100, 0), LS.Measure(100, 200, 0)]
    evs = _evs(0, 50, 100, 150)
    log = []
    info = {'evs': evs, 'triplets': [900],
            'tsigs': [{'x': 0, 'ts': (3, 4)}, {'x': 100, 'ts': (6, 8)}, {'x': 500, 'ts': (2, 2)}]}
    assert LS.solve_system(ms, info, log, 9) is ms
    assert [e.x for e in ms[0].events] == [0, 50]
    assert [e.x for e in ms[1].events] == [100, 150]
    assert ms[0].events == ms[0].all_events
    assert (ms[0].ts, ms[1].ts) == ((3, 4), (6, 8))
    assert log == ['song 9: triplet number at x=900.0 has no notes']


# ---------------------------------------------------------------------------------------------- lyric_lines


def tg(x, y, ch, font='Reg', kind='text'):
    """A text glyph with an exactly representable box (left = x + 0.25, right = x + 1.25)."""
    return (x, y, {'kind': kind, 'char': ch, 'font': font, 'box': (0.25, -5.0, 1.25, 0.0)})


def word_glyphs(y, chars, font='Reg', x0=0.0):
    return [tg(x0 + 1.5 * i, y, c, font) for i, c in enumerate(chars)]


def kept_ys(bands, y):
    return [r[0] for r in LS.lyric_lines(word_glyphs(y, 'a'), bands)]


def test_lyric_rows_are_kept_by_their_place_between_the_staves():
    assert kept_ys([(0, 10)], 30) == [30]
    assert kept_ys([(0, 20)], 50) == [50]                  # y - bottom is compared, not y + bottom
    assert kept_ys([(0, 10)], 70) == [70]
    assert kept_ys([(0, 10)], 71) == []     # 60 is still near enough, 61 is not
    assert kept_ys([(0, 10)], 5) == []                     # nothing above
    assert kept_ys([(0, 30)], 30) == []                    # a band ending at y is not above y
    assert kept_ys([(0, 10), (30, 40)], 30) == [30]        # a band starting at y is not below y
    assert kept_ys([(0, 10), (25, 40)], 30) == [30]        # a band around y is not below y
    assert kept_ys([(0, 10), (40, 100)], 30) == []         # the next staff starts 10 below: its chord row
    assert kept_ys([(0, 10), (52, 60)], 30) == [30]        # exactly LYRIC_ROOM below is room enough
    assert kept_ys([(0, 10), (51, 60)], 30) == []
    # a skipped row does not stop the rows after it
    glyphs = word_glyphs(5, 'a') + word_glyphs(40, 'b')
    assert [r[0] for r in LS.lyric_lines(glyphs, [(10, 20)])] == [40]


def test_only_text_glyphs_count_and_accents_fuse_onto_the_letter_below():
    glyphs = word_glyphs(30, 'a') + [tg(0, 30, 'z', kind='shape')]
    assert [s[0] for s in LS.lyric_lines(glyphs, [(0, 10)])[0][1]] == ['a']

    def texts(dy):
        g = word_glyphs(30, 'a') + [tg(0.5, 30 - dy, '´')]
        return LS.lyric_lines(g, [(0, 10)])[0][1][0][0]
    assert texts(1) == 'á'
    assert texts(11) == 'á'
    assert texts(0) == 'a'
    assert texts(12) == 'a'
    assert texts(-1) == 'a'
    assert LS.lyric_lines([tg(0, 30, '´')], [(0, 10)]) == []       # an accent alone is not a row


def test_rows_that_are_no_lyrics_are_skipped():
    bi = 'Arial-BoldItalicMT'
    glyphs = (word_glyphs(20, '.')                                    # no letters
              + word_glyphs(25, '(a')                                 # a reference line
              + word_glyphs(30, 'aaaaa', bi)[:3] + word_glyphs(30, 'aaaaa')[3:]   # 3 of 5: exactly 60 %
              + word_glyphs(35, 'a' * 14, bi)                         # 14 letters, all bold italic: a label
              + word_glyphs(45, 'aaaaa', 'Reg')[:4] + word_glyphs(45, 'aaaaa', bi)[4:]   # 1 of 5
              + word_glyphs(50, 'a' * 15, bi)                         # too long for a label
              + [tg(0, 55, 'x', None)])                               # a glyph without a font
    out = LS.lyric_lines(glyphs, [(0, 10)])
    assert [r[0] for r in out] == [45, 50, 55]
    assert [r[1][0][0] for r in out] == ['a' * 5, 'a' * 15, 'x']


def test_syllables_hyphens_gaps_and_standalone_marks():
    g = [tg(0, 20, 'a'), tg(1.5, 20, 'ı'), tg(3, 20, '-'), tg(4.5, 20, 'b'), tg(8, 20, 'c'), tg(9.5, 20, 'd'),
         tg(13, 20, '.'),              # 2.5 after d: a punctuation mark still belongs to the word
         tg(16, 20, 'e'),              # exactly 2.0 after it: a letter still belongs to the word
         tg(19.75, 20, '.')]           # further than 2.5: standalone, merged into the syllable before
    assert LS.lyric_lines(g, [(0, 10)]) == [(20, [('ai', 0.25, 2.75, True), ('b', 4.75, 5.75, False),
                                                  ('cd.e .', 8.25, 21.0, False)])]
    # a standalone mark after a hyphen takes the joined flag of the syllable before it
    assert LS.lyric_lines([tg(0, 20, 'a'), tg(2, 20, '-'), tg(5, 20, '.')], [(0, 10)]) == [(20, [('a .', 0.25, 6.25, True)])]
    # a leading mark with nothing before it, and a hyphen with no syllable before it
    assert LS.lyric_lines([tg(0, 20, '.'), tg(5, 20, 'b')], [(0, 10)]) == [(20, [('.', 0.25, 1.25, False), ('b', 5.25, 6.25, False)])]
    assert LS.lyric_lines([tg(0, 20, '-'), tg(2, 20, '-'), tg(4, 20, 'a')], [(0, 10)]) == [(20, [('a', 4.25, 5.25, False)])]
