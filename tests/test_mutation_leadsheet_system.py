"""Mutation tests of leadsheet.parse_system: the windows, boundaries and defaults of its filters (synthetic glyphs)."""
import leadsheet as LS

PBAND = (100.0, 140.0, 50.0, 500.0)          # top, bottom, x start, x end: sp = 10


def g(kind, ch, x, y, box=(0.0, 0.0, 12.0, 0.0), font=None):
    return (x, y, {'kind': kind, 'char': ch, 'box': box, 'font': font})


def run_system(glyphs, bars=((300.0, 1.0),)):
    lines = [(x, PBAND[0], PBAND[1], w) for x, w in bars]
    return LS.parse_system({'paths': []}, glyphs, PBAND, lines, [], [], 7)


def test_time_signature_digits_and_their_window():
    def ts(*digits):
        _, info = run_system([g('time', ch, x, y) for x, y, ch in digits])
        return [t['ts'] for t in info['tsigs']]
    assert ts((200, 110, '3'), (200, 120, '4')) == [(3, 4)]
    assert ts((200, 110, '3'), (200, 200, '4')) == [(3, 4)]          # inside bottom + 7 * sp
    for edge in (30.0, 25.0):                                       # top - 7 * sp is outside, and so is above it
        assert ts((200, edge, '3'), (200, 120, '4')) == []
    for edge in (210.0, 215.0):
        assert ts((200, 120, '3'), (200, edge, '4')) == []
    assert ts((200, 110, '3')) == []                                  # one digit is no time signature
    assert ts((200, 110, '3'), (200, 120, '4'), (200, 130, '5')) == []
    assert ts((200, 110, '3'), (201, 130, '4')) == []                 # 1.0 apart: two signatures
    assert ts((200, 110, '3'), (201.5, 130, '4')) == []
    assert ts((200, 110, '3'), (200.5, 130, '4')) == [(3, 4)]


def test_clef_window_sets_the_start_of_the_key_signature():
    def fifths(*extra, clef_y=120.0):
        gl = list(extra) + [g('music', '&', 60.0, clef_y), g('music', '#', 75.0, 100.0)]
        return run_system(gl)[1]['fifths']
    for y in (100.5, 120.0, 140.0, 140.5):
        assert fifths(clef_y=y) == 1                                  # the clef at x=60 is found: 75 is 15 after it
    for y in (99.0, 98.5, 141.0, 141.5):
        assert fifths(clef_y=y) == 0                                  # no clef: the start of the staff is 25 before
    assert fifths(g('music', '?', 40.0, 120.0)) == 1                  # only a clef glyph counts as the clef


def test_bar_lines_and_the_measures_between_them():
    def meas(*bars):
        ms, _ = run_system([], bars)
        return [(m.x0, m.x1, m.right_bar) for m in ms]
    assert meas((50.0, 1.0), (300.0, 1.0), (450.0, 2.0)) == [(51.0, 300.0, None), (300.0, 450.0, 'final')]
    assert meas((51.0, 1.0), (300.0, 1.0)) == [(51.0, 300.0, None)]
    assert meas((50.0, 1.0), (55.0, 1.0), (300.0, 1.0)) == [(51.0, 300.0, None)]   # a double bar at the start
    assert meas((51.5, 1.0), (300.0, 1.0)) == [(51.0, 51.5, None), (51.5, 300.0, None)]
    assert meas((300.0, 1.0), (305.0, 1.0)) == [(51.0, 305.0, 'double')]
    assert meas((300.0, 1.0), (305.0, 2.0)) == [(51.0, 305.0, 'final')]
    assert run_system([], ())[0] == []
    assert run_system([], ((300.0, 1.0),))[0][0].system == 7


def test_triplet_numbers():
    def trip(*extra, y=80.0, font='Sans-BoldItalic'):
        digit = g('text', '3', 200.0, y, box=(0.0, 0.0, 6.0, 8.0), font=font)
        return run_system([digit] + list(extra))[1]['triplets']

    def near(dx, dy, ch='a', font=None):
        return g('text', ch, 200.0 + dx, 80.0 + dy, font=font)
    assert trip() == [203.0]                                          # x + half of the box width
    for y in (60.0, 55.0, 190.0, 195.0):
        assert trip(y=y) == []
    for y in (65.0, 180.0):
        assert trip(y=y) == [203.0]
    assert trip(font=None) == []
    assert trip(font='Sans-Bold') == []
    for dx, dy in ((5, 0), (0.5, 0), (5, 1), (8.5, 2.5), (-5, 0), (5, -1)):
        assert trip(near(dx, dy)) == [], (dx, dy)                     # a letter next to it: a verse number or a capo word
    for dx, dy in ((0, 0), (9, 0), (9.5, 0), (5, 3), (5, 3.5), (30, 0)):
        assert trip(near(dx, dy)) == [203.0], (dx, dy)
    assert trip(near(5, 0, ch='2')) == [203.0]                        # a neighbouring digit does not count
    assert run_system([g('time', '3', 200.0, 80.0, font='Sans-BoldItalic')])[1]['triplets'] == []   # only text glyphs


def test_events_window_cue_notes_rests_and_slashes():
    def evs(*glyphs):
        return run_system(list(glyphs))[1]['evs']
    for y in (45.0, 90.0, 190.0):
        assert len(evs(g('music', 'œ', 200.0, y))) == 1, y
    for y in (35.0, 40.0, 200.0, 205.0):
        assert evs(g('music', 'œ', 200.0, y)) == [], y                 # further than 6 * sp from the staff
    assert len(evs(g('music', 'œ', 200.0, 120.0, box=(0.0, 0.0, 1.15 * 10, 0.0)))) == 1
    assert evs(g('music', 'œ', 200.0, 120.0, box=(0.0, 0.0, 11.0, 0.0))) == []     # a small head is a cue note
    assert evs(g('music', 'œ', 200.0, 120.0, box=None)) == []
    sl, = evs(g('music', '◆', 200.0, 120.0, box=None))
    assert (sl.kind, sl.right) == ('slash', 200.0)
    for ch in ('Œ', '∑'):
        rest, = evs(g('music', ch, 100.0, 120.0, box=(0.0, 0.0, 6.0, 8.0)))
        assert (rest.kind, rest.right) == ('rest', 106.0)
    note = g('music', 'œ', 200.0, 120.0)
    assert [e.kind for e in evs(note, g('music', '◆', 201.0, 120.0, box=None))] == ['note']      # the chord mark of the note
    assert [e.kind for e in evs(note, g('music', '◆', 203.0, 120.0, box=None))] == ['note']
    assert [e.kind for e in evs(note, g('music', '◆', 203.5, 120.0, box=None))] == ['note', 'slash']
    assert [e.kind for e in evs(note, g('music', '◆', 203.8, 120.0, box=None))] == ['note', 'slash']


def test_key_change_after_a_bar_line_windows():
    bars = ((300.0, 1.0), (450.0, 1.0))
    courtesy = g('music', '#', 290.0, 100.0)

    def changes(*glyphs, bars=bars):
        return run_system(list(glyphs), bars)[1]['key_changes']
    assert changes(courtesy) == {1: 1}

    # a natural after the bar line (`near`) blocks the courtesy signature: window x0 < x < x0 + 30, top - 3 < y < bottom + 3
    def blocked(x, y):
        return changes(courtesy, g('music', 'n', x, y)) == {}
    for x, y in ((305.0, 100.0), (305.0, 120.0), (305.0, 140.0), (329.0, 100.0)):
        assert blocked(x, y), (x, y)
    for x, y in ((300.0, 100.0), (330.0, 100.0), (330.5, 100.0), (305.0, 96.5), (305.0, 97.0), (305.0, 143.0), (305.0, 143.5)):
        assert not blocked(x, y), (x, y)
    # the courtesy signature starts 3 after the last head (5 right of its x) of the measure before, or 28 before the bar line
    head = g('music', 'œ', 280.0, 120.0)
    assert changes(head, g('music', '#', 288.0, 100.0)) == {}
    assert changes(head, g('music', '#', 288.5, 100.0)) == {1: 1}
    # a head exactly at the start of the measure counts: the accidental right after it is no courtesy signature
    clef = g('music', '&', 30.0, 120.0)
    b2 = ((70.0, 1.0), (300.0, 1.0))
    assert changes(clef, g('music', 'œ', 51.0, 120.0), g('music', '#', 57.0, 100.0), bars=b2) == {}
