"""Mutation step 78: build_dictionary, dict_path, load_dictionary and the glyph filtering of SvgPage in svg_score."""
import collections
import json

import svg_score as V
from sjjrs import config


def counter(items):
    return collections.Counter(dict(items))


def build(items):
    out, conflicts = V.build_dictionary({'h': counter(items)} if isinstance(items, list) else items)
    return out['h'], conflicts


BB_A, BB_B, BB_C = (0, -1, 2, 3), (0, -2, 2, 3), (0, -3, 2, 3)


def test_build_dictionary_sums_counts_of_sizes_that_round_to_one_decimal():
    # G/b is inserted first with 1; F/a gets 1 + 1 from two sizes that both round to 9.7 -> F/a wins only when summed
    c = collections.Counter()
    c[('G', 'b', 9.7, BB_A)] = 1
    c[('F', 'a', 9.7, BB_A)] = 1
    c[('F', 'a', 9.71, BB_B)] = 1
    e, conflicts = build({'h': c})
    assert e[:2] == ['F', 'a']
    assert conflicts['h'] == {('G', 'b', 9.7): 1, ('F', 'a', 9.7): 2}


def test_build_dictionary_conflict_keeps_the_counts_per_reading():
    c = collections.Counter()
    c[('F', 'a', 9.7, BB_A)] = 3
    c[('F', 'b', 9.7, BB_A)] = 1
    out, conflicts = V.build_dictionary({'h': c})
    assert conflicts == {'h': {('F', 'a', 9.7): 3, ('F', 'b', 9.7): 1}}
    assert out['h'][:2] == ['F', 'a']


def test_build_dictionary_only_the_winning_reading_decides_box_and_size():
    c = collections.Counter()
    c[('F', 'a', 9.7, BB_A)] = 1
    c[('F', 'a', 9.71, BB_B)] = 2
    c[('F', 'z', 9.7, BB_C)] = 2
    e, _ = build({'h': c})
    # F/a sums to 3 (> 2); the 9.71 entry is part of it (rounded to one decimal), so its box and size win
    assert e == ['F', 'a', 9.71, list(BB_B), []]


def test_build_dictionary_sums_the_counts_of_one_box_and_of_one_size():
    c = collections.Counter()
    c[('F', 'a', 9.7, BB_A)] = 2
    c[('F', 'a', 9.71, BB_A)] = 2
    c[('F', 'a', 9.7, BB_B)] = 3
    e, _ = build({'h': c})
    assert e[2] == 9.7
    assert e[3] == list(BB_A)        # box A: 2 + 2 > 3
    c = collections.Counter()
    c[('F', 'a', 9.7, BB_A)] = 2
    c[('F', 'a', 9.7, BB_B)] = 2
    c[('F', 'a', 9.71, BB_C)] = 3
    e, _ = build({'h': c})
    assert e[2] == 9.7                                # size 9.7: 2 + 2 > 3


def test_build_dictionary_alternative_fonts_of_the_same_outline_and_size():
    c = collections.Counter()
    c[('F', 'a', 9.7, BB_A)] = 5
    c[('G', 'a', 9.7, BB_A)] = 1      # same char, same size, other font
    c[('H', 'a', 9.8, BB_A)] = 1      # a tenth bigger: no alternative
    c[('I', 'b', 9.7, BB_A)] = 1      # other char: no alternative
    e, _ = build({'h': c})
    assert e[4] == ['G']


def test_dict_path_lives_under_the_data_dir_of_the_version(tmp_path):
    assert V.dict_path(tmp_path) == tmp_path / f'V{config.version()}' / 'svg_glyphs.json'


def test_load_dictionary_reads_utf8(tmp_path, monkeypatch):
    p = tmp_path / 'd.json'
    p.write_text(json.dumps({'h': ['F', 'Œ']}, ensure_ascii=False), encoding='utf-8')
    assert V.load_dictionary(p) == {'h': ['F', 'Œ']}
    seen = []
    real = V.Path

    class Spy(type(real(''))):
        def read_text(self, encoding=None, **kw):
            seen.append(encoding)
            return super().read_text(encoding='utf-8')

    monkeypatch.setattr(V, 'Path', Spy)
    V.load_dictionary(str(p))
    assert seen == ['utf-8']


# ------------------------------------------------------------------------------------------------- SvgPage glyphs

def dic(font='Foo'):
    return {'a': [font, 'a', 9.7, [0, -7, 5, 2]], 'b': ['Foo', 'b', 9.7, [0, -7, 5, 2]]}


def count(glyphs, d=None):
    pg = V.SvgPage({'glyphs': glyphs, 'paths': []}, d or dic())
    return sum(len(s['chars']) for s in pg.spans)


def test_recent_window_holds_exactly_sixty_glyphs():
    others = lambda n: [('b', 100 + 10 * i, 5.0) for i in range(n)]
    # the repeat of 'a' on the same spot is dropped while the first one is still among the last 60 glyphs
    assert count([('a', 10.0, 5.0)] + others(59) + [('a', 10.0, 5.0)]) == 60
    assert count([('a', 10.0, 5.0)] + others(60) + [('a', 10.0, 5.0)]) == 62


def test_repeat_on_the_same_spot_key_is_rounded_to_two_decimals():
    music = dic('Opus')
    assert count([('a', 10.0, 5.0), ('a', 10.001, 5.0)], music) == 1
    assert count([('a', 10.0, 5.0), ('a', 10.4, 5.0)], music) == 2
    assert count([('a', 10.0, 5.0), ('a', 10.0, 5.001)], music) == 1
    assert count([('a', 10.0, 5.0), ('a', 10.0, 5.4)], music) == 2


def test_music_glyphs_are_not_dropped_for_repeating_text_glyphs_are_but_chord_font_is_text():
    seq = [('a', 10.0, 5.0), ('b', 30.0, 5.0), ('a', 10.0, 5.0)]
    assert count(seq, dic('Opus')) == 3
    assert count(seq, dic('OpusText')) == 3
    assert count(seq, dic('OpusChords')) == 2
    assert count(seq, dic('Foo')) == 2


def test_repeat_distance_threshold_is_below_a_twentieth():
    def seq(dx, dy):
        return [('a', 10.0, 5.0), ('b', 30.0, 5.0), ('a', 10.0 + dx, 5.0 + dy)]
    assert count(seq(0.0, 0.0)) == 2
    assert count([('a', 0.05, 5.0), ('b', 30.0, 5.0), ('a', 0.0, 5.0)]) == 3       # exactly 0.05 apart: a new glyph
    assert count([('a', 10.0, 0.05), ('b', 30.0, 5.0), ('a', 10.0, 0.0)]) == 3
    assert count(seq(0.5, 0.0)) == 3
    assert count(seq(0.0, 0.5)) == 3
    assert count(seq(0.01, 0.01)) == 2


def test_major_seventh_turns_m_into_ma_and_keeps_the_alternative_fonts():
    e = lambda ch: ['Chords', ch, 9.7, [0, 0, 1, 1], ['Alt']]
    glyphs = [(e('‹'), 1, 2), (e('„'), 3, 2)]          # the 'm' is the last-but-one glyph
    V.SvgPage._major_seventh(glyphs)
    assert glyphs[0] == (['Chords', 'Œ', 9.7, [0, 0, 1, 1], ['Alt']], 1, 2)
    assert glyphs[1][0][1] == '„'
    glyphs = [(e('‹'), 1, 2), (e('„'), 3, 2), (e('ˆ'), 4, 2)]   # 'madd'-like: unchanged
    V.SvgPage._major_seventh(glyphs)
    assert glyphs[0][0][1] == '‹'


def test_char_box_is_the_origin_plus_the_dictionary_box():
    c = V.SvgPage._char(['F', 'x', 9.7, (1, 2, 4, 8)], 10, 20)
    assert c == {'c': 'x', 'origin': (10, 20), 'bbox': (11, 22, 14, 28)}
