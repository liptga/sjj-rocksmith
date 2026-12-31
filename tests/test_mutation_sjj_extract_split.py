"""Mutation-killing tests for sjj_extract.split_span_words and split_chord_tokens."""
import pytest

import sjj_extract as SX



def _approx(v):
    """pytest.approx for nested lists / tuples / dicts (newer pytest rejects nested structures): floats approx, the rest exact."""
    if isinstance(v, dict):
        return {k: _approx(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return type(v)(_approx(x) for x in v)
    return pytest.approx(v) if isinstance(v, float) else v

def _span(text, x0=10.0, step=5.0, y=100.0):
    chars, x = [], x0
    for ch in text:
        chars.append({'c': ch, 'bbox': (x, 1.0, x + step, 7.0), 'origin': (x, y)})
        x += step
    return {'chars': chars, 'font': 'F-Lyr', 'size': 9.5}


def _texts(span, **kw):
    return [w.text for w in SX.split_span_words(span, **kw)]


def test_space_split_and_word_fields():
    ws = SX.split_span_words(_span('ab cd'))
    assert [w.text for w in ws] == ['ab', 'cd']
    assert (ws[0].x0, ws[0].x1) == (10.0, 20.0)
    w = ws[1]
    assert (w.x0, w.x1, w.y, w.font, w.size) == (25.0, 35.0, 100.0, 'F-Lyr', 9.5)


def test_leading_and_double_space():
    assert _texts(_span(' a  b ')) == ['a', 'b']


def test_hyphen_split_only_with_split_gap():
    assert _texts(_span('ab-cd')) == ['ab-cd']
    for h in ('-', '–'):
        ws = SX.split_span_words(_span('ab' + h + 'cd'), split_gap=0.85)
        assert [w.text for w in ws] == ['ab', h, 'cd']
        assert (ws[1].x0, ws[1].x1) == (20.0, 25.0)
    assert _texts(_span('-cd'), split_gap=0.85) == ['-cd']      # nothing before it: stays attached
    assert _texts(_span('a -b'), split_gap=0.85) == ['a', '-b']
    assert _texts(_span('ab+cd'), split_gap=0.85) == ['ab+cd']
    assert _texts(_span('aXb'), split_gap=0.85) == ['aXb']      # only real hyphen glyphs, not a literal 'XX-–XX'


def _gap_span(gap, text='ab'):
    sp = _span(text)
    for c in sp['chars'][-1:]:
        b = c['bbox']
        c['bbox'] = (b[0] + gap, b[1], b[2] + gap, b[3])
    return sp


def test_gap_split_boundary():
    assert _texts(_gap_span(1.0), split_gap=0.85) == ['a', 'b']
    assert _texts(_gap_span(0.85), split_gap=0.85) == ['ab']
    # exactly representable floats: a gap equal to split_gap does not split (strict >)
    assert _texts(_gap_span(0.5), split_gap=0.5) == ['ab']
    assert _texts(_gap_span(0.75), split_gap=0.5) == ['a', 'b']
    assert _texts(_gap_span(1.0)) == ['ab']                      # no split_gap: never split
    # the gap is measured from the previous right edge (bbox[2]), not bbox[3]
    sp = _gap_span(1.0)
    sp['chars'][0]['bbox'] = (10.0, 1.0, 15.0, 0.0)
    assert _texts(sp, split_gap=0.85) == ['a', 'b']
    sp['chars'][0]['bbox'] = (10.0, 1.0, 15.0, 90.0)
    assert _texts(sp, split_gap=0.85) == ['a', 'b']


def test_gap_split_new_word_must_start_with_letter():
    assert _texts(_gap_span(1.0, 'a,B'), split_gap=0.85) == ['a,', 'B']
    assert _texts(_gap_span(1.0, 'a1'), split_gap=0.85) == ['a1']
    ws = SX.split_span_words(_gap_span(1.0, 'a,B'), split_gap=0.85)
    assert ws[1].x0 == 21.0

def _split(text, x0, x1, y=7.0):
    return [(w.text, w.x0, w.x1, w.y, w.font, w.size)
            for w in SX.split_chord_tokens(SX.Word(text, x0, x1, y))]


def test_single_token_keeps_whole_text_and_extents():
    # a leading non-chord character is kept: only the shortcut (one part) returns the normalised text as is
    assert _split('xC', 3.0, 9.0, 2.0) == [('xC', 3.0, 9.0, 2.0, '', 0)]
    assert _split('Am7', 1.5, 8.5, 4.0) == [('Am7', 1.5, 8.5, 4.0, '', 0)]


def test_two_chords_interpolated_by_characters():
    got = _split('D/F#Bm7', 10.0, 80.0)
    assert [g[0] for g in got] == ['D/F#', 'Bm7']
    assert got[0][1:4] == pytest.approx((10.0, 50.0, 7.0))
    assert got[1][1:4] == pytest.approx((50.0, 80.0, 7.0))
    assert got[0][4:] == ('', 0)


def test_three_chords_accumulate_lengths():
    got = _split('CDE7', 0.0, 40.0)
    assert [g[0] for g in got] == ['C', 'D', 'E7']
    assert [g[1] for g in got] == pytest.approx([0.0, 10.0, 20.0])
    assert [g[2] for g in got] == pytest.approx([10.0, 20.0, 40.0])


def test_nonzero_origin_uses_width_difference():
    got = _split('CD', 100.0, 110.0)
    assert [(g[1], g[2]) for g in got] == _approx([(100.0, 105.0), (105.0, 110.0)])


def test_flat_slash_bass_and_uppercase_only_roots():
    assert [g[0] for g in _split('D/BbEm', 0.0, 6.0)] == ['D/Bb', 'Em']
    # lower-case letters are not chord roots
    assert [g[0] for g in _split('Cadd9Dsus', 0.0, 9.0)] == ['Cadd9', 'Dsus']
    assert _split('abc', 0.0, 3.0) == [('abc', 0.0, 3.0, 7.0, '', 0)]
