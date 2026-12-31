"""Mutation-step 210: attach_text of tools/sjj_extract.py on a hand-made system (staff glyphs, lyric words, notes)."""
from fractions import Fraction as Fr
from types import SimpleNamespace

import pytest

import sjj_extract as X
import sjjpdf.lyrics

HW = 0.341 * 20                      # the staff's note-head width for the 20 pt clef used below
ROW1, ROW2, ROW3 = 120.0, 135.0, 150.0     # lyric rows between the treble (bottom 105) and the bass (top 155) staff


def mk_system(pno=1, lyrics=(), chords=(), texts=(), hlines=()):
    st0 = X.Staff(X.Glyph('&', 50, 100, 20, 'M'), 0)
    st1 = X.Staff(X.Glyph('?', 50, 160, 20, 'M'), 1)
    if not lyrics:       # attach_text needs at least one lyric row per system: a far-away dummy word
        lyrics = [X.Word('zz', -510.0, -490.0, ROW1, 'W', 9.7)]
    page = SimpleNamespace(pno=pno, lyrics=list(lyrics), chords=list(chords), texts=list(texts), hlines=list(hlines))
    return X.System(page, st0, st1, 0)


def word(text, cx=None, y=ROW1, x0=None, width=20.0, font='W', size=9.7):
    if x0 is None:
        x0 = cx - width / 2
    return X.Word(text, x0, x0 + width, y, font, size)


def note_ev(x, onset, voice=1, staff=0, rest=None):
    e = X.Event(staff, x, onset=Fr(onset), voice=voice)
    e.rest = rest
    return e


def center(e):
    return e.x + HW / 2


def meas(events, x0=0.0, x1=400.0):
    return X.Measure(0, x0, x1, events=list(events))


def run(s_list, log=None, number=7):
    """s_list: [(system, [measure, ...]), ...]"""
    song = SimpleNamespace(number=number)
    log = [] if log is None else log
    n = X.attach_text([], s_list, log, song)
    return n, song, log


def row_words(cxs_texts, y=ROW1, **kw):
    return [word(t, cx=c, y=y, **kw) for c, t in cxs_texts]


# ------------------------------------------------------------------ basic placement

def test_single_verse_words_land_on_the_notes_below_them():
    evs = [note_ev(100, 0), note_ev(150, 1), note_ev(200, 2)]
    ws = [word(t, cx=center(e)) for t, e in zip(['La', 'le', 'lo'], evs)]
    s = mk_system(lyrics=ws)
    n, song, log = run([(s, [meas(evs)])])
    assert [e.lyrics for e in evs] == [{1: ('La', 'single')}, {1: ('le', 'single')}, {1: ('lo', 'single')}]
    assert n == 1
    assert song.max_lines == 1
    assert log == []


def test_verse_count_is_the_number_of_rows():
    e = note_ev(100, 0)
    s = mk_system(lyrics=[word('a', cx=center(e), y=ROW1), word('b', cx=center(e), y=ROW2),
                          word('c', cx=center(e), y=ROW3)])
    n, song, log = run([(s, [meas([e])])])
    assert n == 3
    assert song.max_lines == 3
    assert e.lyrics == {1: ('a', 'single'), 2: ('b', 'single'), 3: ('c', 'single')}


def test_nverses_and_max_lines_are_maxima_over_the_systems():
    e1, e2, e3 = note_ev(100, 0), note_ev(100, 0), note_ev(100, 0)
    s1 = mk_system(lyrics=[word('a', cx=center(e1), y=ROW1), word('b', cx=center(e1), y=ROW2)])
    s2 = mk_system(lyrics=[word('c', cx=center(e2), y=ROW1), word('x', cx=center(e2), y=ROW2)])
    s3 = mk_system(lyrics=[word('d', cx=center(e3), y=ROW1), word('y', cx=center(e3), y=ROW2),
                           word('z', cx=center(e3), y=ROW3)])
    n, song, _ = run([(s1, [meas([e1])]), (s2, [meas([e2])]), (s3, [meas([e3])])])
    assert n == 3
    assert song.max_lines == 3
    s4 = mk_system(lyrics=[word('c', cx=center(e2), y=ROW1)])
    e4 = note_ev(100, 0)
    n, song, _ = run([(s3, [meas([e1])]), (s4, [meas([e4])])])
    assert n == 3
    assert song.max_lines == 3


def test_words_outside_the_lyric_band_are_not_lyrics():
    e = note_ev(100, 0)
    ws = [word('in', cx=center(e), y=ROW1), word('above', cx=center(e), y=105.0), word('below', cx=center(e), y=155.0),
          word('far', cx=center(e), y=300.0)]
    n, song, log = run([(mk_system(lyrics=ws), [meas([e])])])
    assert e.lyrics == {1: ('in', 'single')}
    assert n == 1


# ------------------------------------------------------------------ syllables

def syl_run(tokens, **kw):
    """tokens: [(text, gap_after)] laid out left to right with one note per non-dash token."""
    evs, ws, x = [], [], 100.0
    for t in tokens:
        w = word(t, x0=x, width=14.0 if len(t) > 1 else 6.0)
        ws.append(w)
        x += w.x1 - w.x0 + 4
    return ws


def test_hyphen_tokens_make_begin_middle_end():
    evs = [note_ev(100, 0), note_ev(150, 1), note_ev(200, 2), note_ev(250, 3)]
    ws = [word('a', cx=center(evs[0])), word('-', cx=center(evs[0]) + 12, width=4),
          word('b', cx=center(evs[1])), word('-', cx=center(evs[1]) + 12, width=4),
          word('c', cx=center(evs[2])), word('d', cx=center(evs[3]))]
    run([(mk_system(lyrics=ws), [meas(evs)])])
    assert [e.lyrics[1] for e in evs] == [('a', 'begin'), ('b', 'middle'), ('c', 'end'), ('d', 'single')]


def test_hyphen_rules_after_non_letters_and_en_dash():
    evs = [note_ev(100, 0), note_ev(150, 1), note_ev(200, 2), note_ev(250, 3)]
    ws = [word('3', cx=center(evs[0])), word('-', cx=center(evs[0]) + 12, width=4),          # not a letter: no hy
          word('x', cx=center(evs[1])), word('–', cx=center(evs[1]) + 12, width=4),    # en dash: never hy
          word('y', cx=center(evs[2])), word('-', cx=center(evs[2]) + 12, width=4),         # after a letter
          word('z', cx=center(evs[3]))]
    # a lone "-" first in the row and "___" are dropped
    ws.insert(0, word('-', cx=50, width=4))
    ws.insert(0, word('___', cx=60, width=8))
    s = mk_system(lyrics=ws)
    run([(s, [meas(evs)])])
    got = [e.lyrics.get(1) for e in evs]
    assert got[0] == ('3', 'single')
    assert got[1] == ('x', 'single')
    assert got[2] == ('y', 'begin')
    assert got[3] == ('z', 'end')


def test_apostrophe_word_takes_a_hyphen():
    assert X.takes_hyphen('ew’')
    assert X.takes_hyphen("ew'")
    assert X.takes_hyphen('a')
    assert not X.takes_hyphen('3')
    assert not X.takes_hyphen('')
    assert not X.takes_hyphen('a,')
    evs = [note_ev(100, 0), note_ev(150, 1)]
    ws = [word("ew'", cx=center(evs[0])), word('-', cx=center(evs[0]) + 14, width=4), word('ges', cx=center(evs[1]))]
    run([(mk_system(lyrics=ws), [meas(evs)])])
    assert [e.lyrics[1] for e in evs] == [("ew'", 'begin'), ('ges', 'end')]


def test_fused_hyphens_are_stripped_and_linked():
    evs = [note_ev(100, 0), note_ev(150, 1), note_ev(200, 2), note_ev(250, 3)]
    ws = [word('ma-', cx=center(evs[0])), word('-ad-', cx=center(evs[1])), word('sz-', cx=center(evs[2])),
          word('ok', cx=center(evs[3]))]
    run([(mk_system(lyrics=ws), [meas(evs)])])
    assert [e.lyrics[1] for e in evs] == [('ma', 'begin'), ('ad', 'middle'), ('sz', 'middle'), ('ok', 'end')]


def test_fused_hyphen_at_the_start_marks_the_previous_token():
    evs = [note_ev(100, 0), note_ev(150, 1)]
    ws = [word('meg', cx=center(evs[0])), word('-adsz', cx=center(evs[1]))]
    run([(mk_system(lyrics=ws), [meas(evs)])])
    assert [e.lyrics[1] for e in evs] == [('meg', 'begin'), ('adsz', 'end')]


def test_fused_en_dash_is_stripped_but_never_a_continuation():
    evs = [note_ev(100, 0), note_ev(150, 1), note_ev(200, 2)]
    ws = [word('”–', cx=center(evs[0])), word('–x', cx=center(evs[1])), word('z', cx=center(evs[2]))]
    run([(mk_system(lyrics=ws), [meas(evs)])])
    assert [e.lyrics[1] for e in evs] == [('”', 'single'), ('x', 'single'), ('z', 'single')]


def test_punctuation_only_token_stays_with_the_word_before():
    evs = [note_ev(100, 0), note_ev(150, 1)]
    ws = [word('said', cx=center(evs[0])), word('–,', cx=center(evs[0]) + 22, width=6),
          word('and', cx=center(evs[1]))]
    run([(mk_system(lyrics=ws), [meas(evs)])])
    assert [e.lyrics[1] for e in evs] == [('said,', 'single'), ('and', 'single')]
    # ... but a punctuation token that comes first has no word to join and is a token of its own
    e = note_ev(100, 0)
    run([(mk_system(lyrics=[word('!', cx=center(e))]), [meas([e])])])
    assert e.lyrics == {1: ('!', 'single')}


def test_hyphen_glued_to_a_single_character_word_is_part_of_the_word():
    e1, e2 = note_ev(100, 0), note_ev(150, 1)
    ws = [word('-x', cx=center(e1)), word('y', cx=center(e2))]
    run([(mk_system(lyrics=ws), [meas([e1, e2])])])
    assert [e1.lyrics[1], e2.lyrics[1]] == [('x', 'end'), ('y', 'single')]


# ------------------------------------------------------------------ hyphens across systems

def test_pending_hyphen_continues_into_the_next_system():
    e1, e2, e3 = note_ev(100, 0), note_ev(100, 0), note_ev(100, 0)
    s1 = mk_system(lyrics=[word('Meg', cx=center(e1)), word('-', cx=center(e1) + 20, width=4)])
    s2 = mk_system(lyrics=[word('mented', cx=center(e2))])
    s3 = mk_system(lyrics=[word('new', cx=center(e3))])
    run([(s1, [meas([e1])]), (s2, [meas([e2])]), (s3, [meas([e3])])])
    assert e1.lyrics[1] == ('Meg', 'begin')
    assert e2.lyrics[1] == ('mented', 'end')
    assert e3.lyrics[1] == ('new', 'single')


def test_shared_lone_row_after_a_multi_row_system():
    # system 1: two verse rows (verse 1 ends in a hyphen); system 2: one lone row = the refrain of every verse
    e1, e2, e3 = note_ev(100, 0), note_ev(100, 0), note_ev(100, 0)
    s1 = mk_system(lyrics=[word('Meg', cx=center(e1), y=ROW1), word('-', cx=center(e1) + 20, y=ROW1, width=4),
                           word('Two', cx=center(e1), y=ROW2)])
    s2 = mk_system(lyrics=[word('mented', cx=center(e2), y=ROW1)])
    s3 = mk_system(lyrics=[word('solo', cx=center(e3), y=ROW1)])
    run([(s1, [meas([e1])]), (s2, [meas([e2])]), (s3, [meas([e3])])])
    assert e1.lyrics == {1: ('Meg', 'begin'), 2: ('Two', 'single')}
    assert e2.lyrics == {1: ('mented', 'end'), 2: ('mented', 'end')}
    assert e3.lyrics == {1: ('solo', 'single')}          # not shared: the system before had one row
    # one verse only: a lone row after a lone row is an ordinary verse-1 row
    f1, f2 = note_ev(100, 0), note_ev(100, 0)
    run([(mk_system(lyrics=[word('a', cx=center(f1))]), [meas([f1])]),
         (mk_system(lyrics=[word('b', cx=center(f2))]), [meas([f2])])])
    assert f1.lyrics == {1: ('a', 'single')}
    assert f2.lyrics == {1: ('b', 'single')}


def test_lone_row_after_a_multi_row_system_with_a_hyphen_free_pickup():
    e1, e2 = note_ev(100, 0), note_ev(100, 0)
    s1 = mk_system(lyrics=[word('a', cx=center(e1), y=ROW1), word('b', cx=center(e1), y=ROW2),
                           word('c', cx=center(e1), y=ROW3)])
    s2 = mk_system(lyrics=[word('Refrain', cx=center(e2))])
    run([(s1, [meas([e1])]), (s2, [meas([e2])])])
    assert e2.lyrics == {1: ('Refrain', 'single'), 2: ('Refrain', 'single'), 3: ('Refrain', 'single')}


# ------------------------------------------------------------------ the note DP

def test_cost_limit_and_second_voice_penalty():
    e = note_ev(100, 0)
    c = center(e)
    run([(mk_system(lyrics=[word('ok', cx=c + 30)]), [meas([e])])])
    assert e.lyrics == {1: ('ok', 'single')}                 # cost exactly 30 is still placed
    e = note_ev(100, 0)
    log = []
    run([(mk_system(lyrics=[word('far', cx=c + 30.5)]), [meas([e])])], log)
    assert e.lyrics == {}
    assert log == ['song 7 p1: lyric "far" (v1) not placed']
    e = note_ev(100, 0, voice=2)
    run([(mk_system(lyrics=[word('v2', cx=c + 27)]), [meas([e])])])
    assert e.lyrics == {1: ('v2', 'single')}                 # 27 + 3 = 30
    e = note_ev(100, 0, voice=2)
    run([(mk_system(lyrics=[word('v2', cx=c + 27.5)]), [meas([e])])])
    assert e.lyrics == {}


def test_one_slot_per_note_position_prefers_the_lowest_voice():
    hi, lo = note_ev(100, 0, voice=1), note_ev(102, 0, voice=2)
    run([(mk_system(lyrics=[word('x', cx=center(hi))]), [meas([lo, hi])])])
    assert hi.lyrics == {1: ('x', 'single')}
    assert lo.lyrics == {}
    hi, lo = note_ev(100, 0, voice=2), note_ev(102, 0, voice=1)
    run([(mk_system(lyrics=[word('x', cx=center(hi))]), [meas([lo, hi])])])
    assert lo.lyrics == {1: ('x', 'single')}
    assert hi.lyrics == {}
    # the same onset in two different measures are two slots
    a, b = note_ev(100, 0), note_ev(300, 0)
    run([(mk_system(lyrics=[word('p', cx=center(a)), word('q', cx=center(b))]),
          [meas([a], 0, 200), meas([b], 200, 400)])])
    assert a.lyrics == {1: ('p', 'single')}
    assert b.lyrics == {1: ('q', 'single')}


def test_rests_bass_staff_and_unplaced_onsets_never_carry_lyrics():
    rest, bass, lost, real = note_ev(100, 0, rest='r'), note_ev(100, 1, staff=1), note_ev(100, 2), note_ev(120, 3)
    lost.onset = None
    run([(mk_system(lyrics=[word('x', cx=center(rest))]), [meas([rest, bass, lost, real])])])
    assert rest.lyrics == {}
    assert bass.lyrics == {}
    assert lost.lyrics == {}
    assert real.lyrics == {1: ('x', 'single')}


def test_a_word_without_a_free_note_joins_its_neighbour():
    evs = [note_ev(100, 0), note_ev(150, 1)]
    ws = [word('a', cx=center(evs[0])), word('b', cx=center(evs[1])), word('c', cx=center(evs[1]) + 5)]
    log = []
    run([(mk_system(lyrics=ws), [meas(evs)])], log)
    assert evs[0].lyrics[1][0] == 'a'
    assert evs[1].lyrics[1][0] == 'b c'


def test_end_syllable_is_flush_left_with_its_note():
    # a wide word: its x0 + 3 is under note a, but its centre (227) lies nearly under note b
    ws = [word('x', cx=100), word('-', cx=130, width=3), word('gyunk;', x0=197, width=60)]
    a, b = note_ev(200 - HW / 2, 1), note_ev(230 - HW / 2, 2)
    run([(mk_system(lyrics=ws), [meas([note_ev(100 - HW / 2, 0), a, b])])])
    assert a.lyrics == {1: ('gyunk;', 'end')}
    assert b.lyrics == {}
    a, b = note_ev(200 - HW / 2, 0), note_ev(230 - HW / 2, 1)          # centres 200 and 230
    run([(mk_system(lyrics=[word('gyunk;', x0=197, width=60)]), [meas([a, b])])])     # begin/single: centre only
    assert b.lyrics == {1: ('gyunk;', 'single')}
    assert a.lyrics == {}


def test_elided_s_shares_the_note_of_its_nearest_neighbour():
    a, b, c = note_ev(100, 0), note_ev(160, 1), note_ev(220, 2)
    # "s" is close to the word after it
    ws = [word('ne', x0=center(a) - 10, width=20), word('s', x0=center(b) - 12, width=4),
          word('men', x0=center(b) - 6, width=20), word('y', x0=center(c) - 10, width=20)]
    log = []
    run([(mk_system(lyrics=ws), [meas([a, b, c])])], log)
    assert b.lyrics == {1: ('s men', 'single')}
    assert a.lyrics == {1: ('ne', 'single')}
    assert log == []
    # "s" closer to the word before it
    a, b, c = note_ev(100, 0), note_ev(160, 1), note_ev(220, 2)
    ws = [word('ne', x0=center(a) - 10, width=20), word('men', x0=center(b) - 10, width=20),
          word('S', x0=center(b) + 11, width=4), word('y', x0=center(c) - 10, width=20)]
    run([(mk_system(lyrics=ws), [meas([a, b, c])])])
    assert b.lyrics == {1: ('men S', 'single')}
    # equally far: the following word wins
    a, b = note_ev(100, 0), note_ev(160, 1)
    ws = [word('ne', x0=center(a) - 10, width=20), word('s', x0=center(a) + 12, width=4),
          word('men', x0=center(b) - 10 + 0, width=20)]
    ws[1].x0, ws[1].x1 = ws[0].x1 + 5, ws[0].x1 + 9
    ws[2].x0, ws[2].x1 = ws[1].x1 + 5, ws[1].x1 + 25
    run([(mk_system(lyrics=ws), [meas([a, b])])])
    assert a.lyrics == {1: ('ne', 'single')}
    assert b.lyrics == {1: ('s men', 'single')}


def test_unplaced_word_without_any_placed_neighbour_is_logged():
    e = note_ev(100, 0)
    log = []
    run([(mk_system(lyrics=[word('s', cx=center(e)), word('x', cx=400, y=ROW2)]), [meas([e])])], log, number=12)
    assert 'song 12 p1: lyric "s" (v1) not placed' in log


def test_stack_consensus_and_refrain_pickup_hooks(monkeypatch):
    calls = []
    real_sc = X.stack_consensus
    monkeypatch.setattr(sjjpdf.lyrics, 'stack_consensus', lambda staged, cand, lcost: calls.append(('sc', staged, cand)) or
                        real_sc(staged, cand, lcost))
    monkeypatch.setattr(sjjpdf.lyrics, 'share_refrain_pickup', lambda tre, hw, nl: calls.append(('sp', tre, hw, nl)))
    e = note_ev(100, 0)
    r = note_ev(120, 1, rest='r')
    b = note_ev(100, 0, staff=1)
    run([(mk_system(lyrics=[word('a', cx=center(e))]), [meas([e, r, b])])])
    assert [c[0] for c in calls] == ['sc']
    (_, staged, cand) = calls[0]
    assert cand == [e]
    assert staged[0][0] == 1
    assert staged[0][2] == {0: e}
    calls.clear()
    e = note_ev(100, 0)
    r = note_ev(120, 1, rest='r')
    b = note_ev(100, 0, staff=1)
    run([(mk_system(lyrics=[word('a', cx=center(e)), word('b', cx=center(e), y=ROW2)]), [meas([e, r, b])])])
    assert [c[0] for c in calls] == ['sc', 'sp']
    _, tre, hw, nl = calls[1]
    assert tre == [e]
    assert hw == pytest.approx(HW)
    assert nl == 2


# ------------------------------------------------------------------ chords and other texts

def test_chord_symbols_are_attached_by_onset():
    evs = [note_ev(100, 0), note_ev(150, 1)]
    m0 = meas(evs, 0, 200)
    m1 = meas([note_ev(300, 0)], 200, 400)
    ch = [word('C', cx=center(evs[0]) + 1, y=60), word('G', cx=center(evs[1]), y=60),
          word('D', cx=300, y=60),
          word('X1', cx=100, y=90),              # below the top staff line: not a chord symbol of this system
          word('X2', cx=100, y=10),              # above the system
          word('X3', cx=450, y=60),              # beyond the last measure
          ]
    s = mk_system(chords=ch)
    run([(s, [m0, m1])])
    assert [(float(o), t) for o, t in m0.chords] == [(0.0, 'C'), (1.0, 'G')]
    assert [(float(o), t) for o, t in m1.chords] == [(0.0, 'D')]
    assert 'X1' not in [t for _, t in m0.chords + m1.chords]
    assert 'X2' not in [t for _, t in m0.chords + m1.chords]
    assert 'X3' not in [t for _, t in m0.chords + m1.chords]


def test_chord_measure_boundaries():
    m0, m1 = meas([note_ev(100, 0)], 0, 200), meas([note_ev(300, 0)], 200, 400)
    ch = [word('A', cx=200.99, y=60), word('B', cx=201.0, y=60), word('C', cx=197.0, y=60)]
    run([(mk_system(chords=ch), [m0, m1])])
    assert [t for _, t in m0.chords] == ['A', 'C']
    assert [t for _, t in m1.chords] == ['B']
    m0 = meas([note_ev(100, 0)], 10, 200)
    run([(mk_system(chords=[word('L', cx=6.99, y=60), word('M', cx=7.0, y=60), word('T', cx=100, y=85)]), [m0])])
    assert [t for _, t in m0.chords] == ['M', 'T']


def test_other_texts_become_measure_texts():
    e = note_ev(100, 0)
    m0, m1 = meas([e], 0, 200), meas([note_ev(300, 0)], 200, 400)
    tx = [word('Chorus', x0=98, y=60, font='MulberryTextDemi', size=9),
          word('Fine', x0=102, y=120, font='MEPS-Roman', size=11),
          word('rit.', x0=300, y=60, font='Times New Roman', size=9),
          word('(see)', x0=100, y=60, font='Mulberry', size=9),
          word('big', x0=100, y=60, font='Mulberry', size=11.1),
          word('other', x0=100, y=60, font='Arial', size=9),
          word('above', x0=100, y=10, font='Mulberry', size=9),
          word('below', x0=100, y=225, font='Mulberry', size=9)]
    s = mk_system(texts=tx)
    run([(s, [m0, m1])])
    assert [(i, float(o), t, p) for i, o, t, p in m0.texts] == [(0, 0.0, 'Chorus', 'above'), (0, 0.0, 'Fine', 'below')]
    assert [(i, t, p) for i, o, t, p in m1.texts] == [(0, 'rit.', 'above')]


def test_text_falls_back_to_the_first_or_last_measure():
    m0, m1 = meas([note_ev(100, 0)], 10, 100), meas([note_ev(150, 0)], 100, 200)
    tx = [word('R', x0=500, y=60, font='Mulberry', size=9), word('L', x0=-500, y=60, font='Mulberry', size=9)]
    run([(mk_system(texts=tx), [m0, m1])])
    assert [t for _, _, t, _ in m1.texts] == ['R']
    assert [t for _, _, t, _ in m0.texts] == ['L']
    # measure bounds: x0 + 1 in [m.x0 - 3, m.x1 + 1)
    m0, m1 = meas([note_ev(100, 0)], 10, 100), meas([note_ev(150, 0)], 100, 200)
    tx = [word('a', x0=99.0, y=60, font='Mulberry', size=9), word('b', x0=100.0, y=60, font='Mulberry', size=9),
          word('c', x0=6.0, y=60, font='Mulberry', size=9), word('d', x0=5.9, y=60, font='Mulberry', size=9)]
    run([(mk_system(texts=tx), [m0, m1])])
    assert sorted(t for _, _, t, _ in m0.texts) == ['a', 'c', 'd']
    assert [t for _, _, t, _ in m1.texts] == ['b']


def test_text_onset_uses_the_word_start_plus_two():
    m = meas([note_ev(100, 0), note_ev(300, 2)], 0, 400)
    tx = [word(t, x0=x0, y=60, font='Mulberry', size=9) for t, x0 in (('p', 150), ('q', 200), ('r', 290))]
    run([(mk_system(texts=tx), [m])])
    assert [(t, o) for _, o, t, _ in m.texts] == [('p', Fr(1, 2)), ('q', Fr(1)), ('r', Fr(2))]


def test_volta_numbers_and_bracket_extent():
    m = meas([note_ev(100, 0)], 0, 300)
    tx = [word('1.', x0=50, y=60, font='Times New Roman', size=9)]
    hl = [X.Line(40, 50.5, 180, 50.5, 1.0)]                    # y0 = w.y - 9.5 and spans the number
    run([(mk_system(texts=tx, hlines=hl), [m])])
    assert m.volta == ([1], 180)
    assert m.texts == []
    m = meas([note_ev(100, 0)], 0, 300)
    run([(mk_system(texts=[word('1, 2.', x0=50, y=60, font='Times', size=9)], hlines=[]), [m])])
    assert m.volta == ([1, 2], 300)
    # lines that do not count: thin, too far above, or not spanning the number
    for ln in (X.Line(40, 50.5, 180, 50.5, 0.5), X.Line(40, 44.5, 180, 44.5, 1.0), X.Line(40, 56.5, 180, 56.5, 1.0),
               X.Line(60, 50.5, 180, 50.5, 1.0), X.Line(10, 50.5, 44, 50.5, 1.0), X.Line(10, 50.5, 50, 50.5, 1.0)):
        m = meas([note_ev(100, 0)], 0, 300)
        run([(mk_system(texts=[word('3', x0=50, y=60, font='Times', size=9)], hlines=[ln]), [m])])
        assert m.volta == ([3], 300)
    for ln in (X.Line(40, 51.4, 180, 51.4, 1.0), X.Line(40, 45.6, 100, 45.6, 1.0), X.Line(44.1, 50.5, 90, 50.5, 1.0)):
        m = meas([note_ev(100, 0)], 0, 300)
        run([(mk_system(texts=[word('3', x0=50, y=60, font='Times', size=9)], hlines=[ln]), [m])])
        assert m.volta == ([3], ln.x1)
    # the longest of several brackets wins; a Times word that is not a number is an ordinary text
    m = meas([note_ev(100, 0)], 0, 300)
    hls = [X.Line(40, 50.5, 120, 50.5, 1.0), X.Line(40, 50.0, 170, 50.0, 1.0)]
    run([(mk_system(texts=[word('3', x0=50, y=60, font='Times', size=9)], hlines=hls), [m])])
    assert m.volta == ([3], 170)
    m = meas([note_ev(100, 0)], 0, 300)
    run([(mk_system(texts=[word('Fine', x0=50, y=60, font='Times', size=9),
                           word('7', x0=150, y=60, font='Mulberry', size=9)]), [m])])
    assert m.volta is None
    assert [t for _, _, t, _ in m.texts] == ['Fine', '7']
