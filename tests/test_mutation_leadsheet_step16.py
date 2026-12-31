"""Mutation step 16: tie_notes of leadsheet.py (synthetic notes and curves)."""
import leadsheet as LS


def _note(x, y, dia=5, ext=8):
    e = LS.Ev('note', x, y, 'h', ext)
    e.dia = dia
    return e


def _system(*events, band=(100, 140)):
    m = LS.Measure(0, 1000, 0)
    m.events = list(events)
    return [m], {'sp': 10}, band


def _pair(curve, a_y=120, dia_b=5):
    a, b = _note(50, a_y), _note(100, 120, dia_b)       # a.right = 58
    LS.tie_notes([_system(a, b)], [curve])
    return a, b


def test_tie_between_two_neighbouring_heads_needs_every_condition_exactly():
    a, b = _pair((58, 121, 100, 125))
    assert a.tie_start is True
    assert b.tie_stop is True
    assert not a.tie_stop
    assert not b.tie_start
    assert _pair((63, 121, 100, 125))[0].tie_start
    assert _pair((58, 121, 105, 125))[0].tie_start
    assert _pair((58, 140, 100, 125))[0].tie_start                       # |dy| 20 < 25
    for bad in [(64, 121, 100, 125),       # start 6 away from the right edge of the head
                (58, 121, 106, 125),       # end 6 away from the next head
                (58, 145, 100, 125),       # |dy| exactly 25 = 2.5 * sp
                (70, 121, 100, 125), (58, 121, 110, 125), (58, 150, 100, 125),   # one failing condition each
                (58, 121, 200, 125)]:      # the end is far, the y of the end is near
        a, b = _pair(bad)
        assert not a.tie_start
        assert not b.tie_stop, bad
    a, b = _pair((58, 121, 100, 125), dia_b=6)                          # different pitch: no tie, whatever the curve
    assert not a.tie_start
    assert not b.tie_stop


def test_tie_needs_two_notes_and_ignores_rests():
    a, b = _note(50, 120), _note(100, 120)
    r = LS.Ev('rest', 75, 120, 'r')
    LS.tie_notes([_system(a, r, b)], [(58, 121, 100, 125)])
    assert a.tie_start
    assert b.tie_stop
    lone = _note(50, 120)
    LS.tie_notes([_system(lone)], [(58, 121, 100, 125)])       # a lone note: nothing to pair
    assert not lone.tie_start


def test_only_curves_near_the_staff_band_are_candidates():
    # band (100, 140), sp 10 -> y must lie strictly within (50, 190)
    for y, tied in [(52, True), (180, True), (50, False), (190, False), (300, False), (0, False)]:
        a, _ = _pair((58, y, 100, y), a_y=y)
        assert bool(a.tie_start) is tied, y
    assert not _pair((58, 45, 100, 55), a_y=45)[0].tie_start             # the upper end is outside
    assert not _pair((58, 195, 100, 185), a_y=195)[0].tie_start          # the lower end is outside
    assert not _pair((58, 195, 100, 195), a_y=195)[0].tie_start


def _across(out=(502, 121, 516, 130), recv=(10, 321, 21, 321), dia2=5, third=False):
    last = _note(492, 120)                                             # right edge 500
    first = _note(20, 320, dia2)
    systems = [_system(last), _system(first, band=(300, 340))]
    curves = [out, recv]
    third_note = None
    if third:
        third_note = _note(20, 520)
        systems.append(_system(third_note, band=(500, 540)))
        curves.append((10, 521, 21, 521))
    LS.tie_notes(systems, curves)
    return last, first, third_note


def test_tie_across_a_system_break():
    last, first, _ = _across()
    assert last.tie_start is True
    assert first.tie_stop is True
    assert not last.tie_stop
    assert not first.tie_start
    last, first, _ = _across(dia2=6)
    assert not last.tie_start
    assert not first.tie_stop


def test_the_leaving_curve_conditions():
    assert _across(out=(505, 140, 516, 130))[0].tie_start                 # 5 away, |dy| 20
    for bad in [(506, 121, 560, 130),      # start 6 away
                (502, 145, 560, 130),      # |dy| exactly 25
                (502, 121, 515, 130),      # ends only 15 right of the head
                (502, 121, 500, 130),
                (510, 121, 560, 130), (502, 121, 510, 130), (502, 150, 560, 130)]:
        last, first, _ = _across(out=bad)
        assert not last.tie_start
        assert not first.tie_stop, bad


def test_the_arriving_curve_conditions():
    for ok in [(10, 321, 21, 321), (18.5, 321, 21, 321), (10, 321, 25, 321), (10, 321, 21, 340), (10, 321, 15, 321)]:
        last, first, _ = _across(recv=ok)
        assert last.tie_start
        assert first.tie_stop, ok
    for bad in [(19, 321, 21, 321),        # starts exactly 1 left of the head
                (20, 321, 21, 321), (30, 321, 21, 321),
                (10, 321, 26, 321),        # ends 6 away
                (10, 321, 21, 345),        # |dy| exactly 25
                (10, 321, 40, 321), (10, 321, 21, 380)]:
        last, first, _ = _across(recv=bad)
        assert not last.tie_start
        assert not first.tie_stop, bad


def test_the_carry_is_used_up_by_the_next_system_only():
    last, first, third = _across(third=True)
    assert last.tie_start
    assert first.tie_stop
    assert not third.tie_stop
    assert not first.tie_start
