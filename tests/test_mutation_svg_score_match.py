"""Mutation step 76: the defs cache of svg_score._in_defs and the voting / pairing of svg_score.match_page."""
import xml.etree.ElementTree as ET

import pytest

import svg_score as V

NS = 'xmlns="http://www.w3.org/2000/svg"'


def test_in_defs_caches_per_root_and_finds_paths_in_every_container():
    V._DEFS.clear()
    root = ET.fromstring(
        f'<svg {NS}><defs><path id="d"/><g id="notpath"/></defs>'
        '<clipPath><path id="c"/></clipPath><symbol><path id="s"/></symbol><path id="free"/></svg>')
    by_id = {e.get('id'): e for e in root.iter()}
    assert V._in_defs(by_id['d'], root)
    assert V._in_defs(by_id['c'], root)
    assert V._in_defs(by_id['s'], root)
    assert not V._in_defs(by_id['free'], root)
    assert not V._in_defs(by_id['notpath'], root)          # only <path> elements are collected
    assert V._DEFS['root'] is root
    ids = V._DEFS['ids']
    assert V._in_defs(by_id['d'], root)
    assert V._DEFS['ids'] is ids      # same root: cached, not rebuilt
    other = ET.fromstring(f'<svg {NS}><symbol><path id="o"/></symbol></svg>')
    assert V._in_defs(other.find(f'.//{V.NS}path'), other)
    assert V._DEFS['root'] is other
    assert V._DEFS['ids'] is not ids      # another root: rebuilt
    V._DEFS.clear()


def ch(x, y=0.0):
    return ('f', 'c', 10, x, y, None)


def test_match_page_offset_vote_sampling_and_counting():
    g1, g2 = ('a', 10.0, 0.0), ('b', 100.0, 0.0)
    # every char samples (fewer than 120): the offset seen by two chars wins over the first-inserted one
    off, pairs, miss = V.match_page([ch(0), ch(40), ch(40)], [g1, g2])
    assert off == (-30.0, 0.0)
    # 120 chars: every second one is sampled (the even ones: offsets +10 and -10, 30 votes each -> first wins)
    chars = [ch(0 if (i // 2) % 2 == 0 else 20) if i % 2 == 0 else ch(40) for i in range(120)]
    off, pairs, miss = V.match_page(chars, [('g', 10.0, 0.0)])
    assert off == (10.0, 0.0)


def anchored(extra_chars, extra_glyphs):
    anchors = [ch(100), ch(200), ch(300)]
    glyphs = [('h%d' % i, V.SX * c[3], 0.0) for i, c in enumerate(anchors)] + extra_glyphs
    res = V.match_page(anchors + extra_chars, glyphs)
    assert res[0] == (0.0, 0.0)
    return res


@pytest.mark.parametrize('gx,gy', [(-1.6, 0), (-1.0, 0), (1.0, 0), (1.6, 0), (0, -1.6), (0, -1.0), (0, 1.0), (0, 1.6)])
def test_match_page_searches_the_neighbour_cells_on_both_sides(gx, gy):
    g = ('x', gx, float(gy))
    _, pairs, miss = anchored([ch(0)], [g])
    assert miss == 0
    assert pairs[-1][1] is g


def test_match_page_distance_limit_and_reuse():
    _, pairs, miss = anchored([ch(0)], [('x', 1.0, 1.0)])           # distance exactly 2.0: too far
    assert miss == 1
    assert len(pairs) == 3
    _, pairs, miss = anchored([ch(0)], [('x', 1.0, 1.5)])           # 2.5 (a subtraction would give -0.5)
    assert miss == 1
    g = ('x', 0.2, 0.0)
    _, pairs, miss = anchored([ch(0), ch(0)], [g])                  # one glyph serves one char only
    assert miss == 1
    assert len(pairs) == 4
    _, pairs, miss = anchored([ch(500), ch(700)], [])              # misses add up
    assert miss == 2


@pytest.mark.parametrize('lo,hi', [((-1.0, 0.0), (1.0, 0.0)), ((0.0, -1.0), (0.0, 1.0))])
def test_match_page_tie_goes_to_the_first_cell_in_scan_order(lo, hi):
    a, b = ('lo',) + lo, ('hi',) + hi          # equally far: the cell with the lower dx / dy is scanned first
    _, pairs, miss = anchored([ch(0)], [b, a])
    assert miss == 0
    assert pairs[-1][1] is a


def test_match_page_taken_glyphs_are_skipped_and_updated():
    a = [ch(100), ch(200), ch(300)]
    gl = [('h%d' % i, V.SX * c[3], 0.0) for i, c in enumerate(a)]
    taken = {id(gl[2])}
    off, pairs, miss = V.match_page(a, gl, taken)
    assert miss == 1
    assert [p[1] for p in pairs] == gl[:2]
    assert taken == {id(g) for g in gl}
