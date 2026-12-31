"""Mutation step 79: SvgPage._spans in svg_score (glyphs -> text spans)."""
import svg_score as V

K, M = 'Knoll-R', 'Mulberry-R'
BB = (0, -8, 5, 2)


def G(font, ch, x, y, sz=10.0, bb=BB):
    return (([font, ch, sz, bb]), x, y)


def spans(*glyphs):
    return V.SvgPage._spans(V.SvgPage.__new__(V.SvgPage), list(glyphs))


def texts(*glyphs):
    return [s['text'] for s in spans(*glyphs)]


def test_opus_glyphs_are_one_span_each_but_chord_font_and_other_names_merge():
    assert texts(G('Opus', 'a', 0, 0), G('Opus', 'b', 5, 0)) == ['a', 'b']
    assert texts(G('OpusChords', 'a', 0, 0), G('OpusChords', 'b', 5, 0)) == ['ab']
    assert texts(G('opus', 'a', 0, 0), G('opus', 'b', 5, 0)) == ['ab']
    assert texts(G('OPUS', 'a', 0, 0), G('OPUS', 'b', 5, 0)) == ['ab']


def test_accent_covering_space_appended_to_the_span_of_the_letters():
    acc = G(K, '´', 4, 5, bb=(0, -9, 3, -5))
    out = spans(G(K, 'a', 0, 0), acc)
    assert [s['text'] for s in out] == ['a ', '´']
    assert out[0]['chars'][1] == {'c': ' ', 'origin': (5, 0), 'bbox': (5, -4, 4, 0)}


def test_accent_covering_space_as_own_span_when_the_letters_span_does_not_fit():
    acc = G(K, '´', 4, 11, bb=(0, -9, 3, -5))
    out = spans(G(K, 'a', 0, 0), acc)
    assert [s['text'] for s in out] == ['a', ' ', '´']
    sp = out[1]
    assert (sp['font'], sp['size'], sp['base'], sp['accents_only']) == (K, 10.0, 0, False)
    assert sp['origin'] == (5, 0)
    assert sp['bbox'] == (5, 2, 4, 6)
    assert sp['chars'] == [{'c': ' ', 'origin': (5, 0), 'bbox': (5, 2, 4, 6)}]
    # base difference exactly 1.0 * size is not "close" (the strict '<'); size, base and font must all fit
    assert texts(G(K, 'a', 0, 0), G(K, '´', 4, 10, bb=(0, -9, 3, -5))) == ['a', ' ', '´']
    assert texts(G('Knoll-B', 'a', 0, 0), G(K, '´', 4, 2, bb=(0, -9, 3, -5))) == ['a', ' ', '´']
    assert texts(G(K, 'a', 0, 0), G(K, '´', 4, 0, sz=10.5, bb=(0, -9, 3, -5))) == ['a', ' ', '´']
    assert texts(G(K, 'a', 0, 0, sz=0.0), G(K, '´', 4, 0, sz=0.05, bb=(0, -9, 3, -5))) == ['a', ' ', '´']


def test_accent_covering_space_only_within_12_over_9_7_sizes_of_the_previous_char():
    sz = 9.7
    thr = 12 * sz / 9.7
    bb = (0, -9, 3, -5)
    assert texts(G(K, 'a', 0, 0, sz), G(K, '´', 4, 11.9, sz, bb)) == ['a', ' ', '´']
    assert texts(G(K, 'a', 0, 0, sz), G(K, '´', 4, thr, sz, bb)) == ['a', '´']
    assert texts(G(K, 'a', 0, 0, sz), G(K, '´', 4, 12.5, sz, bb)) == ['a', '´']


def test_accent_head_span_takes_the_base_of_the_letter_below_it():
    acc = G(K, '´', 0, 0, bb=(0, -9, 3, -5))
    out = spans(acc, G(K, 'e', 3, 5))
    assert [s['text'] for s in out] == ['´e']
    assert out[0]['base'] == 5
    assert out[0]['accents_only'] is False
    assert texts(acc, G(K, 'e', 3, 10)) == ['´', 'e']          # exactly 1.0 * size away: not the letter under it
    assert texts(acc, G(K, 'e', 3, 15)) == ['´', 'e']


def test_new_span_on_size_or_base_change_with_exact_thresholds():
    assert texts(G(K, 'a', 0, 0), G(K, 'b', 5, 0, sz=10.5)) == ['a', 'b']
    assert texts(G(K, 'a', 0, 0, sz=0.05), G(K, 'b', 5, 0, sz=0.0)) == ['ab']      # difference exactly 0.05
    assert texts(G(K, 'a', 0, 0), G(K, 'b', 5, 0.5)) == ['a', 'b']
    assert texts(G(K, 'a', 0, 0.0), G(K, 'b', 5, 0.05)) == ['ab']                  # difference exactly 0.05
    # an accent may be raised by up to 1.0 * size on its own baseline (inclusive), not by 2.0
    assert texts(G(M, 'a', 0, 0), G(M, '´', 5, 10)) == ['a´']
    assert texts(G(M, 'a', 0, 0), G(M, '´', 5, 15)) == ['a', '´']


def test_mulberry_gaps():
    def mb(x, y=0, ch='b'):
        return texts(G(M, 'a', 0, 0), G(M, ch, x, y))
    assert mb(17) == ['a b']                      # gap 12 = 1.2 * size: still the same run, with a space
    assert mb(20) == ['a', 'b']                   # gap 15: a new text run
    assert mb(-7) == ['ab']                       # gap -12: not beyond -1.2 * size
    assert mb(-10) == ['a', 'b']
    assert mb(6.5) == ['ab']                      # gap 1.5 = 0.15 * size: no space yet
    assert mb(6) == ['ab']                        # gap 1.0 < 1.5, and the 0.85 rule is not for Mulberry
    out = spans(G(M, 'a', 0, 0), G(M, '´', 20, 0))
    assert out[1]['size'] == 10.0
    assert out[1]['accents_only'] is True
    out = spans(G(M, 'a', 0, 0), G(M, 'b', 8, 0, bb=(0, -9, 5, 3)))
    assert out[0]['chars'][1] == {'c': ' ', 'origin': (5, 0), 'bbox': (5, -9, 8, 3)}


def test_knoll_breaks_and_the_plain_gap_rule():
    assert texts(G(K, 'a', 0, 0), G(K, 'X', 5, 0)) == ['aX']
    assert texts(G(K, 'X', 0, 0), G(K, 'b', 5, 0)) == ['Xb']
    assert texts(G(K, ',', 0, 0), G(K, 'b', 5, 0)) == [',', 'b']
    out = spans(G(K, 'a', 0, 0), G(K, '-', 5, 0))
    assert [s['text'] for s in out] == ['a', '-']
    assert (out[1]['font'], out[1]['size'], out[1]['accents_only']) == (K, 10.0, False)
    out = spans(G(K, 'a', 0, 0), G(K, 'b', 6, 0))                  # gap 1.0 > 0.85
    assert [s['text'] for s in out] == ['a', 'b']
    assert (out[1]['font'], out[1]['size'], out[1]['accents_only']) == (K, 10.0, False)
    z = (0, -8, 0, 2)
    assert texts(G(K, 'a', 0, 0, bb=z), G(K, 'b', 0.85, 0)) == ['ab']          # gap exactly 0.85
    assert texts(G('Other', 'a', 0, 0), G('Other', 'b', 6, 0)) == ['a', 'b']


def test_span_text_bbox_and_origin():
    out = spans(G(K, 'a', 0, 0), G(K, 'b', 5, 0, bb=(1, -9, 7, 3)))
    assert len(out) == 1
    s = out[0]
    assert s['text'] == 'ab'
    assert s['bbox'] == (0, -9, 12, 3)
    assert s['origin'] == (0, 0)
