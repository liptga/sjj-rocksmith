"""Mutation step 80: SvgPage._span / get_drawings, collections_deque, jwpub_svgs, open_svg_doc, _learn_lang in svg_score."""
import shutil
import sqlite3
from types import SimpleNamespace

import pytest

import sjj_extract as X
import svg_score as V
from test_svg_score import FILL, KNOLL, dictionary, draw, make_jwpub, svg_of, uses


def test_span_dict_has_exactly_the_five_keys():
    chars = [{'c': 'a', 'origin': (3.0, 7.5)}, {'c': 'b', 'origin': (4.0, 8.0)}]
    s = V.SvgPage._span('F', 9.7, chars)
    assert s == {'font': 'F', 'size': 9.7, 'chars': chars, 'base': 7.5, 'accents_only': False}
    assert s['chars'] is not chars


def test_drawing_points_use_both_scales_and_curve_control_points_stay_in_order():
    y = 100.0
    ds = draw(FILL, '<path class="f" d="M10,100L20,110C30,40 50,60 70,90"/>')
    (m_l, curve) = ds[0]['items']
    assert (m_l[1].x, m_l[1].y) == pytest.approx((10 / V.SX, y / V.SY))
    assert (m_l[2].x, m_l[2].y) == pytest.approx((20 / V.SX, (y + 10) / V.SY))
    kind, p0, p1, p2, p3 = curve
    assert kind == 'c'
    assert (p0.x, p0.y) == (m_l[2].x, m_l[2].y)
    for pt, (x, yy) in zip((p1, p2, p3), ((30, 40), (50, 60), (70, 90))):
        assert (pt.x, pt.y) == pytest.approx((x / V.SX, yy / V.SY))


def items_of(d):
    return draw(FILL, '<path class="f" d="%s"/>' % d)[0]['items']


def test_close_adds_a_line_only_when_end_and_start_differ_in_x_or_in_y():
    assert len(items_of('M0,0L4,0Z')) == 2            # differs in x only
    assert len(items_of('M0,0L0,4Z')) == 2            # differs in y only
    assert len(items_of('M0,0L4,4Z')) == 2
    assert len(items_of('M0,0L4,4L0,0Z')) == 2        # back at the start: no extra line
    it = items_of('M0,0L4,0Z')
    assert it[1][0] == 'l'
    assert (it[1][1].x, it[1][2].x) == (it[0][2].x, 0)
    # after Z the current point is the start: the next line begins there
    it = items_of('M0,0L4,0L4,2ZL8,8')
    assert it[-1][0] == 'l'
    assert (it[-1][1].x, it[-1][1].y) == (0, 0)


def test_closed_curve_pairs_are_fill_and_stroke_only_with_two_curves_closed_and_only_m_c_z():
    def typ(d):
        return draw(FILL, '<path class="f" d="%s"/>' % d)[0]['type']
    assert typ('M0,0C1,1 2,1 3,0C2,-1 1,-1 0,0Z') == 'fs'
    assert typ('M0,0C1,1 2,1 3,0Z') == 'f'                          # one curve only
    assert typ('M0,0C1,1 2,1 3,0C2,-1 1,-1 0,0') == 'f'             # not closed
    assert typ('M0,0C1,1 2,1 3,0C2,-1 1,-1 0,0L5,5Z') == 'f'        # a line in it
    assert typ('M0,0L1,1L2,0Z') == 'f'


def test_collections_deque_is_bounded():
    d = V.collections_deque(3)
    d.extend(range(10))
    assert d.maxlen == 3
    assert list(d) == [7, 8, 9]


def test_jwpub_svgs_reads_the_database_given_as_db(tmp_path):
    text = svg_of('a', uses(('a', 10, 50)))
    jw = make_jwpub(tmp_path, {1: text, 2: text})
    other = tmp_path / 'cache' / 'other.db'
    other.parent.mkdir()
    shutil.copy(tmp_path / 'sjj_H.db', other)
    con = sqlite3.connect(str(other))
    con.execute('delete from Document where DocumentId = 2')
    con.commit()
    con.close()
    assert V.jwpub_svgs(jw, other) == {1: text}
    assert V.jwpub_svgs(jw) == {1: text, 2: text}
    doc = V.open_svg_doc(jw, other, dic=dictionary(a=(KNOLL, 'M', 9.7)))
    assert [p.number for p in doc] == [1]


def test_open_svg_doc_loads_the_dictionary_only_when_none_is_given(tmp_path, monkeypatch):
    text = svg_of('a', uses(('a', 10, 50)))
    jw = make_jwpub(tmp_path, {1: text})
    dic = dictionary(a=(KNOLL, 'M', 9.7))
    calls = []
    monkeypatch.setattr(V, 'load_dictionary', lambda *a: calls.append(a) or dic)
    doc = V.open_svg_doc(jw)
    assert calls == [()]
    assert doc[0].number == 1
    V.open_svg_doc(jw, dic={})
    assert calls == [()]


def test_learn_lang_needs_both_files_and_passes_the_real_arguments(tmp_path, monkeypatch):
    import pymupdf
    (tmp_path / 'jwpub').mkdir()
    pdf, jw = tmp_path / 'sjjls_H.pdf', tmp_path / 'jwpub' / 'sjj_H.jwpub'
    pdf.write_bytes(b'')
    assert V._learn_lang('H', tmp_path) is None                      # the jwpub is missing
    pdf.unlink()
    jw.write_bytes(b'')
    assert V._learn_lang('H', tmp_path) is None                      # the pdf is missing
    pdf.write_bytes(b'')
    seen = {}
    songs = [SimpleNamespace(number=1, pages=[0]), SimpleNamespace(number=2, pages=[1])]
    monkeypatch.setattr(pymupdf, 'open', lambda path: seen.update(open=path) or 'DOC')
    monkeypatch.setattr(X, 'find_songs', lambda doc: seen.update(find=doc) or songs)
    monkeypatch.setattr(V, 'jwpub_svgs', lambda path, *a: seen.update(svgs=path) or {1: 'svg'})

    def learn(lang, doc, sng, svgs, log=print):
        seen['learn'] = (lang, doc, sng, svgs)
        log('msg')
        return 'PART'
    monkeypatch.setattr(V, 'learn_dictionary', learn)
    assert V._learn_lang('H', tmp_path) == ('PART', 2, ['msg'])
    assert seen['open'] == str(pdf)
    assert seen['find'] == 'DOC'
    assert seen['svgs'] == jw
    assert seen['learn'] == ('H', 'DOC', songs, {1: 'svg'})
