"""Mutation-killing tests for sjj_extract.fix_accents (windows, geometry boundaries, rejoin) and merge_text_runs."""
import sjj_extract as SX

MUL = 'WtMulberryTextRegular01A'


def ch(c, x0, x1, y0=43.0, y1=52.0, oy=50.0):
    return {'c': c, 'origin': (x0, oy), 'bbox': (x0, y0, x1, y1)}


def sp(chars, font=MUL, size=10.0, bbox=None):
    return {'font': font, 'size': size, 'chars': chars, 'text': ''.join(c['c'] for c in chars),
            'origin': chars[0]['origin'] if chars else (0.0, 50.0),
            'bbox': bbox or ((chars[0]['bbox'][0], 43.0, chars[-1]['bbox'][2], 52.0) if chars else (0, 0, 0, 0))}


def run(*spans):
    raw = SX.fix_accents({'blocks': [{'lines': [{'spans': list(spans)}]}]})
    return raw['blocks'][0]['lines'][0]['spans']


def text(spans):
    return ''.join(c['c'] for s in spans for c in s['chars'])


def test_blocks_without_lines_are_skipped():
    raw = {'blocks': [{'type': 1}, {'lines': [{'spans': [sp([ch('a', 0, 5)])]}]}]}
    out = SX.fix_accents(raw)
    assert out['blocks'][1]['lines'][0]['spans'][0]['text'] == 'a'


def test_accent_looks_only_three_characters_ahead():
    s = run(sp([ch('´', 10, 10.2), ch(' ', 10, 12), ch(' ', 12, 14), ch(' ', 14, 16), ch('o', 8, 13)]))
    assert text(s) == '´   o'
    s = run(sp([ch('´', 10, 10.2), ch(' ', 10, 12), ch(' ', 12, 14), ch('o', 8, 13)]))
    assert text(s) == 'ó  ' or text(s) == ' ' * 2 + 'ó'


def _accent_case(letter, acc_y0=43.0, o_y1=52.0, acc_x=(10.0, 10.2), o_x=(8.0, 13.0)):
    s = run(sp([ch('´', acc_x[0], acc_x[1], y0=acc_y0), ch(letter, o_x[0], o_x[1], y1=o_y1)]))
    return text(s)


def test_accent_fusing_conditions():
    assert _accent_case('o') == 'ó'
    assert _accent_case('x') == '´x'                      # no accented form: untouched even when the geometry fits
    assert _accent_case('o', acc_y0=60.0) == '´o'         # accent below the letter's top edge
    assert _accent_case('o', acc_y0=52.0) == '´o'         # touching exactly: not fused
    # horizontal distance of the centres: exactly the font size is too far, just below it is fine
    assert _accent_case('o', acc_x=(0.0, 0.0), o_x=(10.0, 10.0)) == '´o'
    assert _accent_case('o', acc_x=(0.0, 0.0), o_x=(9.0, 9.0)) == 'ó'


def test_covering_space_handling_edge_cases():
    # a space as the very last character
    assert text(run(sp([ch('a', 0, 5), ch(' ', 5, 7)]))) == 'a '
    # no letter before the covering space: it is kept
    assert text(run(sp([ch(' ', 0, 4), ch('´', 6, 6.2), ch('o', 6, 11)]))) == ' ó'
    # gap to the previous letter of exactly 1.5: a real word gap, the space stays
    assert text(run(sp([ch('a', 0, 5), ch(' ', 5, 7), ch('´', 6, 6.2), ch('o', 6.5, 11.5)]))) == 'a ó'
    # a smaller gap: kerning, the space goes
    assert text(run(sp([ch('a', 0, 5), ch(' ', 5, 7), ch('´', 6, 6.2), ch('o', 6.4, 11.4)]))) == 'aó'


def test_neighbouring_spans_are_not_joined_without_a_cut_accent_span():
    spans = [sp([ch('a', 0, 5)]), sp([ch('b', 5, 10)]), sp([ch('c', 10, 15)])]
    out = run(*spans)
    assert [s['text'] for s in out] == ['a', 'b', 'c']


def test_empty_spans_without_a_previous_text_are_skipped():
    out = run(sp([]), sp([]), sp([ch('a', 0, 5)]))
    assert [s['text'] for s in out] == ['', '', 'a']


def _join_case(nxt_oy, prev_oy=0.0):
    prev = sp([ch('a', 0, 5, oy=prev_oy), ch('b', 5, 10, oy=prev_oy)])
    nxt = sp([ch('c', 20, 25, oy=nxt_oy)])
    out = run(prev, sp([]), nxt)
    return out


def test_rejoin_baseline_threshold():
    assert text(_join_case(3.0)[:1]) == 'abc'
    thr = 0.6 * 10.0
    assert text(_join_case(thr)[:1]) == 'ab'              # exactly 0.6 * size: not on the same baseline
    assert text(_join_case(10.0)[:1]) == 'ab'


def test_rejoin_uses_last_char_of_prev_and_first_of_next_and_merges_geometry():
    prev = sp([ch('a', 10, 12, oy=80.0), ch('b', 12, 15, oy=80.0), ch('c', 15, 20, oy=50.0)], bbox=(10.0, 43.0, 20.0, 52.0))
    nxt = sp([ch('d', 30, 35, oy=50.0), ch('e', 35, 40, oy=90.0)], bbox=(30.0, 41.0, 40.0, 55.0))
    out = run(prev, sp([]), nxt)
    assert out[0]['text'] == 'abcde'
    assert len(out[0]['chars']) == 5
    assert out[0]['bbox'] == (10.0, 41.0, 40.0, 55.0)
    assert out[2]['chars'] == []
    assert out[2]['text'] == ''


def test_merge_text_runs_boundaries():
    def merged(o, w):
        return [x.text for x in SX.merge_text_runs([o, w])]
    W = SX.Word
    # size difference exactly 0.05 is too different, 0.5 certainly
    assert merged(W('a', 0, 5, 0.0, 'f', 0.0), W('b', 5, 9, 0.0, 'f', 0.05)) == ['a', 'b']
    assert merged(W('a', 0, 5, 0.0, 'f', 8.0), W('b', 6, 9, 0.0, 'f', 8.5)) == ['a', 'b']
    assert merged(W('a', 0, 5, 0.0, 'f', 8.0), W('b', 6, 9, 0.0, 'f', 8.04)) == ['a b']
    # baseline distance exactly 0.6 / 1.0
    assert merged(W('a', 0, 5, 0.0, 'f', 8.0), W('b', 6, 9, 0.6, 'f', 8.0)) == ['a', 'b']
    assert merged(W('a', 0, 5, 0.0, 'f', 8.0), W('b', 6, 9, 1.0, 'f', 8.0)) == ['a', 'b']
    assert merged(W('a', 0, 5, 0.0, 'f', 8.0), W('b', 6, 9, 0.5, 'f', 8.0)) == ['a b']
    # horizontal gap: overlap of 0.5 * size (exactly) / 0.8 * size too much; gap of exactly 0.6 * size / 1.0 * size too far
    assert merged(W('a', 0, 20, 0.0, 'f', 8.0), W('b', 16, 20, 0.0, 'f', 8.0)) == ['a', 'b']
    assert merged(W('a', 0, 20, 0.0, 'f', 8.0), W('b', 13.6, 20, 0.0, 'f', 8.0)) == ['a', 'b']
    assert merged(W('a', 0, 20, 0.0, 'f', 8.0), W('b', 17, 20, 0.0, 'f', 8.0)) == ['a b']
    assert merged(W('a', 0, 0, 0.0, 'f', 8.0), W('b', 0.6 * 8.0, 20, 0.0, 'f', 8.0)) == ['a', 'b']
    assert merged(W('a', 0, 0, 0.0, 'f', 8.0), W('b', 8.0, 20, 0.0, 'f', 8.0)) == ['a', 'b']


def test_merge_text_runs_keeps_geometry_font_and_size_of_the_first_word():
    out = SX.merge_text_runs([SX.Word('a', 1.0, 5.0, 7.0, 'fnt', 8.0), SX.Word('b', 6.0, 9.0, 7.2, 'fnt', 8.0)])
    assert len(out) == 1
    w = out[0]
    assert (w.text, w.x0, w.x1, w.y, w.font, w.size) == ('a b', 1.0, 9.0, 7.0, 'fnt', 8.0)
