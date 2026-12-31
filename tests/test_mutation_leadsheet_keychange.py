"""Mutation tests of leadsheet.parse_system, key changes inside a system: the courtesy signature before a bar line, the naturals
and the new signature after it (synthetic glyphs)."""
import leadsheet as LS

PBAND = (100.0, 140.0, 50.0, 500.0)          # top, bottom, x start, x end: sp = 10
SHARP_YS = (100.0, 115.0, 95.0)              # the places of the first three sharps


def g(kind, ch, x, y, box=(0.0, 0.0, 12.0, 0.0)):
    return (x, y, {'kind': kind, 'char': ch, 'box': box, 'font': None})


def acc(ch, x, y):
    return g('music', ch, x, y)


def head(x, y):
    return g('music', 'œ', x, y)


def run(glyphs, bars=(300.0, 450.0)):
    lines = [(x, PBAND[0], PBAND[1], 1.0) for x in bars]
    return LS.parse_system({'paths': []}, glyphs, PBAND, lines, [], [], 7)


def changes(*glyphs, bars=(300.0, 450.0)):
    return run(list(glyphs), bars)[1]['key_changes']


KEY1 = [acc('&', 60.0, 120.0), acc('#', 75.0, 100.0)]          # the system starts in G major


def test_courtesy_signature_window():
    courtesy = acc('#', 290.0, 100.0)
    assert changes(courtesy) == {1: 1}
    assert changes(head(300.0, 120.0), courtesy) == {1: 1}      # a head at the bar line belongs to the next measure
    assert changes(acc('#', 272.0, 100.0)) == {}               # 28 before the bar line is outside, just inside is in
    assert changes(acc('#', 272.5, 100.0)) == {1: 1}
    assert changes(acc('#', 300.0, 100.0)) == {}               # on the bar line is not before it
    for y in (96.5, 97.0, 143.0, 143.5):                       # a stray accidental outside the window does not end the run
        assert changes(acc('#', 280.0, y), courtesy) == {1: 1}, y
    for y in (120.0, 140.0):                                   # a stray accidental inside the window does
        assert changes(acc('#', 280.0, y), courtesy) == {}, y


def test_courtesy_signature_must_differ_from_the_current_key():
    assert changes(*KEY1, acc('#', 290.0, 100.0)) == {}             # the same key again is no change
    assert changes(*KEY1, acc('#', 290.0, 120.0)) == {}             # a stray accidental reads as no key at all


def test_courtesy_accidentals_are_not_note_accidentals_and_later_changes_are_found():
    glyphs = [acc('#', 296.0, 100.0), head(302.0, 100.0), acc('#', 436.0, 100.0), acc('#', 444.0, 115.0)]
    ms, info = run(glyphs, (300.0, 450.0, 600.0))
    assert info['key_changes'] == {1: 1, 2: 2}
    h, = [e for e in info['evs'] if e.x == 302.0]
    assert h.acc is None                                        # the sharp right before it belongs to the key signature


def test_naturals_after_the_bar_line():
    assert changes(*KEY1, acc('n', 305.0, 120.0)) == {1: 0}      # a natural cancels the sharp
    for x in (320.0, 312.0, 312.5):                             # the first natural must be less than 12 after the bar line
        assert changes(*KEY1, acc('n', x, 120.0)) == {}, x
    assert changes(*KEY1, acc('n', 311.5, 120.0)) == {1: 0}

    def head_acc(*glyphs):
        h, = run(list(glyphs))[1]['evs']
        return h.acc
    # two naturals less than 8 apart are both part of the signature, 8 apart the second is a note's accidental
    assert head_acc(*KEY1, acc('n', 305.0, 120.0), acc('n', 311.0, 120.0), head(316.0, 120.0)) is None
    assert head_acc(*KEY1, acc('n', 305.0, 120.0), acc('n', 313.0, 120.0), head(318.0, 120.0)) == 0
    # the new signature starts less than 12 after the last natural
    assert changes(acc('n', 305.0, 120.0), acc('#', 315.0, 100.0)) == {1: 1}
    assert changes(acc('n', 305.0, 120.0), acc('#', 317.0, 100.0)) == {}
    assert changes(acc('n', 305.0, 120.0), acc('#', 317.5, 100.0)) == {}
    assert changes(acc('#', 320.0, 100.0)) == {}                 # without naturals: less than 12 after the bar line


def test_single_accidental_before_a_head_is_not_a_key_change():
    sharp = acc('#', 305.0, 100.0)
    for hx in (310.0, 306.0, 305.5):
        assert changes(sharp, head(hx, 100.0)) == {}, hx
    assert changes(sharp, head(305.0, 100.0)) == {1: 1}         # the head must be right of it
    assert changes(sharp, head(310.0, 130.0)) == {1: 1}         # and on its line
    assert changes(sharp, acc('#', 313.0, 115.0), head(310.0, 100.0)) == {1: 2}    # two sharps are a signature
