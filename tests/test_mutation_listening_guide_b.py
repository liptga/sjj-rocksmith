"""tools/listening_guide.py: _colours, _staccato, _patterns and _line_end_fills (mutation step 28)."""
import listening_guide as LG


def build(tmp_path, name, notes=(), chords=(), templates=(), phrases=()):
    """notes: (time, extra attrs); chords: (time, template index, chordNote extra attrs)."""
    beats = ''.join(f'<ebeat time="{i}" measure="{i // 4 if i % 4 == 0 else -1}"/>' for i in range(17))
    ts = ''.join(f'<chordTemplate chordName="{n}"/>' for n in templates)
    ns = ''.join(f'<note time="{t!r}" string="0" fret="1" {x}/>' for t, x in notes)
    cs = ''.join(f'<chord time="{t!r}" chordId="{c}"><chordNote string="0" fret="1" {x}/></chord>'
                 for t, c, x in chords)
    ps = ''.join(f'<phraseIteration time="{p!r}"/>' for p in phrases)
    p = tmp_path / name
    p.write_text(f'<song><chordTemplates>{ts}</chordTemplates><ebeats>{beats}</ebeats>'
                 f'<phraseIterations>{ps}</phraseIterations><levels><level><notes>{ns}</notes>'
                 f'<chords>{cs}</chords></level></levels></song>', encoding='utf-8')
    return LG.Arrangement(p)


def test_colours_pairing_and_conditions(tmp_path):
    plain = build(tmp_path, 'p.xml', templates=['C', 'Cm7', 'D'], chords=[
        (1.4, 0, ''), (2.0, 0, ''), (3.003, 0, ''), (5.0, 2, ''), (6.0, 1, ''), (7.0, 0, ''),
        (8.0, 0, ''), (8.5, 0, '')])
    arr = build(tmp_path, 'a.xml', templates=['Cmaj7', 'Cm7', 'C6', 'C'],
                notes=[(0.5, '')],                      # a single note first must not stop the loop
                chords=[(1.4, 0, ''),                   # whole-second-fraction time: rounded to hundredths
                        (2.003, 1, ''),                 # 2.0 in the plain part
                        (3.0, 2, ''),                   # the plain one is at 3.003
                        (4.0, 1, ''),                   # the plain part has no chord here
                        (5.0, 3, ''),                   # no colour suffix, but a different name
                        (6.0, 1, ''),                   # same name as the plain part
                        (7.0, 1, 'slideTo="3"'),        # a sliding chord
                        (8.0, 1, ''), (8.5, 1, '')])    # consecutive strums of one colour count once
    assert LG._colours(arr, plain) == {'maj7': [1.4], 'm7': [2.003, 8.0], '6': [3.0]}


def test_staccato_runs(tmp_path):
    arr = build(tmp_path, 'a.xml', templates=['C'],
                notes=[(0, ''), (1, ''), (2, 'sustain="0"'), (3, ''),             # run of 4 (no sustain attribute)
                       (4, 'sustain="0.5"'),                                      # a long note ends it
                       (5, ''), (6, ''), (7, ''),
                       (9, ''), (10, ''), (11, ''), (12, '')],
                chords=[(8, 0, 'sustain="1"')])    # long only in its chord note: ends the run of 3, starts nothing
    assert LG._staccato(arr) == [0, 9]
    assert LG._staccato(build(tmp_path, 'b.xml', notes=[(0, ''), (1, ''), (2, ''), (3, '')])) == [0]
    assert LG._staccato(build(tmp_path, 'c.xml', notes=[(0, ''), (1, ''), (2, '')])) == []


def test_patterns_plain_and_busy(tmp_path):
    two_four = build(tmp_path, 'a.xml', notes=[(0, ''), (1, ''), (4, ''), (5, ''), (6, ''), (7, '')])
    assert LG._patterns(two_four) == ([0], [4])                  # exactly BUSY_MORE more: busy
    two_three = build(tmp_path, 'b.xml', notes=[(0, ''), (1, ''), (4, ''), (5, ''), (6, '')])
    assert LG._patterns(two_three) == ([0], [])                  # one more is not enough
    assert LG._patterns(build(tmp_path, 'c.xml')) == ([], [])


def test_line_end_fills_window_edges(tmp_path):
    e = LG.EPS
    notes = [(6.5, ''), (7 - e, ''), (7.3, ''), (7.6, '')]
    # the window starts at the beat before the line end (7 - EPS included), 6.5 is outside
    assert LG._line_end_fills(build(tmp_path, 'a.xml', notes=notes, phrases=[0, 8])) == [7 - e]
    # a line end at the first beat has no window; later ones are still looked at
    arr = build(tmp_path, 'b.xml', notes=[(0.0, ''), (0.1, ''), (0.2, ''), (7.0, ''), (7.3, ''), (7.6, '')],
                phrases=[0, 0.0, 0.5, 8])
    assert LG._line_end_fills(arr) == [0.0, 7.0]
    # the line end (minus EPS) and later notes are outside the window
    arr = build(tmp_path, 'c.xml', notes=[(7.2, ''), (7.5, ''), (8 - e, ''), (8.001, '')], phrases=[0, 8])
    assert LG._line_end_fills(arr) == []
    # too few notes, and a dead note in the window
    assert LG._line_end_fills(build(tmp_path, 'd.xml', notes=[(7.2, ''), (7.5, '')], phrases=[0, 8])) == []
    arr = build(tmp_path, 'e.xml', notes=[(7.2, ''), (7.5, 'mute="1"'), (7.7, '')], phrases=[0, 8])
    assert LG._line_end_fills(arr) == []
    arr = build(tmp_path, 'f.xml', notes=[(7.2, ''), (7.5, 'mute="0"'), (7.7, '')], phrases=[0, 8])
    assert LG._line_end_fills(arr) == [7.2]
