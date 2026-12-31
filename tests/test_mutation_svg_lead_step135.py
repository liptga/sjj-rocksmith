"""Mutation-killing tests of svg_lead (step 135): iou, is_mark, catalogue_path, resolve_hand, fix_case (synthetic data)."""
import svg_lead as L


def test_iou_union_counts_both_bitmaps():
    import numpy as np
    a = np.array([1, 1, 0, 0], bool)
    b = np.array([1, 0, 0, 0], bool)
    assert L.iou(a, b) == 0.5
    assert L.iou(a, a) == 1.0
    assert L.iou(a & ~a, a & ~a) == 0.0


def test_is_mark_threshold_is_inclusive():
    assert L.is_mark([(L.MARK_IOU, 'Carlito', '.')])
    assert not L.is_mark([(L.MARK_IOU - 0.01, 'Carlito', '.')])
    assert not L.is_mark([(0.99, 'Carlito', 'a')])
    assert not L.is_mark([])


def test_catalogue_path_uses_given_data_dir_and_version(tmp_path):
    from sjjrs import config
    assert L.catalogue_path(tmp_path) == tmp_path / ('V' + config.version()) / 'svg_glyphs_lead.json'
    assert L.catalogue_path() == L.DATA / ('V' + config.version()) / 'svg_glyphs_lead.json'


def test_resolve_hand_dot_inside_or_outside_staff():
    cat = {'bands': {('H', 1): [(0, 10, 0, 100)]},
           'uses': {'h': [('H', 1, 50, 5), ('H', 1, 50, 500)],
                    'm': [('H', 1, 50, 500), ('H', 1, 50, 500), ('H', 1, 50, 5)]}}
    # exactly half inside: stays an augmentation dot (no override)
    assert L.resolve_hand(cat, 'h', {'char': '™'}, (0, 0, 0, 0)) == {}
    # fewer than half inside: a full stop
    assert L.resolve_hand(cat, 'm', {'char': '™'}, (0, 0, 0, 0)) == {'kind': 'text', 'char': '.'}


def test_resolve_hand_quotes_by_bottom_of_box_and_other_chars_untouched():
    cat = {'bands': {}, 'uses': {}}

    def r(ch, b3):
        return L.resolve_hand(cat, 'h', {'char': ch}, (0, 0, 0, b3))
    assert r('„', 1) == {'char': '„'}
    assert r('”', 0.5) == {'char': '„'}
    assert r('„', 0) == {'char': '”'}
    assert r('”', -1) == {'char': '”'}
    assert r('X', 1) == {}
    assert r('.', 1) == {}


def _ent(char, size, box1=0, ext=1, src='text', kind='text'):
    return {'char': char, 'size': size, 'src': src, 'kind': kind, 'box': [0, box1, 5, 0], 'ext': ext}


def test_fix_case_decides_by_height_over_row_size(monkeypatch):
    monkeypatch.setattr(L, 'CAP_RATIO', 0.5)
    dic = {
        'ref': _ent('a', 10),
        # entries that must not count as the row's size
        'g': _ent('a', 1000, src='guess'), 'mu': _ent('a', 1000, kind='music'),
        'sc': _ent('v', 1000), 'z1': _ent('a', 0), 'z2': _ent('a', 0), 'z3': _ent('a', 0),
        'neg': _ent('O', 10, box1=-8, ext=1),       # height 8 -> capital (ext 1 would not)
        'small': _ent('O', 10, box1=-1, ext=9),     # height 1 -> small
        'pos': _ent('o', 10, box1=2, ext=9),        # box top below the baseline: ext 9 -> capital
        'zero': _ent('o', 10, box1=0, ext=9),
        'half': _ent('o', 10, box1=0.5, ext=9),
        'edge': _ent('O', 10, box1=-5, ext=1),      # height / median == CAP_RATIO exactly: small
        'hand': _ent('O', 10, src='hand', box1=-1),
    }
    cat = {'uses': {h: [('H', 1, 0, 5.41)] for h in dic}}
    L.fix_case(cat, dic)
    got = [dic[h]['char'] for h in ('neg', 'small', 'pos', 'zero', 'half', 'edge', 'hand')]
    assert got == ['O', 'o', 'O', 'O', 'O', 'o', 'O']
    assert dic['ref']['char'] == 'a'


def test_fix_case_rows_match_by_one_decimal_and_empty_rows_keep_the_char():
    def run(ref_use, o_use):
        dic = {'ref': _ent('a', 10, box1=-8), 'o': _ent('o', 10, box1=-8)}
        L.fix_case({'uses': {'ref': [ref_use], 'o': [o_use]}}, dic)
        return dic['o']['char']
    # same y at 0.1 -> a reference row: height 8 / 10 > ratio -> capital
    assert run(('H', 1, 0, 10.41), ('H', 1, 0, 10.44)) == 'O'
    assert run(('H', 1, 0, 10.41), ('H', 1, 0, 10.41)) == 'O'
    # a row without reference glyphs / another song / another y: unchanged
    assert run(('H', 1, 0, 10.41), ('H', 1, 0, 30.0)) == 'o'
    assert run(('H', 1, 0, 10.41), ('H', 2, 0, 10.41)) == 'o'
    assert run(('H', 1, 0, 10.4), ('H', 1, 0, 10.0)) == 'o'
