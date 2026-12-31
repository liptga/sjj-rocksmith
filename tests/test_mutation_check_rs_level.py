"""Mutation-killing tests of check_rs._note, _level, _active_anchor, _next_on_string, _previous_on_string and
_previous_chord_fret (defaults of missing attributes, boundaries, branch choices)."""
import xml.etree.ElementTree as ET

import check_rs


def nt(t, string=0, fret=0, slide=-1):
    return check_rs._Note(t, string, fret, 0, False, False, False, slide, -1, False, False, [])


def lvl(notes=(), chords=(), anchors=(), templates=()):
    return check_rs._Level(list(notes), list(chords), list(anchors), [], list(templates), [])


def test_note_defaults_of_missing_attributes():
    n = check_rs._note(ET.fromstring('<note time="1.5"/>'))
    assert (n.t, n.string, n.fret) == (1500, 0, 0)
    assert n.pinch is False
    assert n.bend is False
    assert n.harmonic is False
    assert n.slide == -1
    assert n.unpitch == -1
    assert n.slap_pop is False
    # a chord note without its own time takes the chord's
    assert check_rs._note(ET.fromstring('<chordNote string="2" fret="5"/>'), 7).t == 7


def test_level_defaults_and_values():
    r = ET.fromstring(
        '<song><chordTemplates><chordTemplate/><chordTemplate fret0="3" finger1="2"/></chordTemplates>'
        '<phrases><phrase/><phrase name="p"/></phrases>'
        '<phraseIterations><phraseIteration time="0" phraseId="0"/><phraseIteration time="1" phraseId="1"/>'
        '<phraseIteration time="2" phraseId="5"/></phraseIterations>'
        '<levels><level><notes/><chords><chord time="1.0"><chordNote string="1" fret="2"/></chord>'
        '<chord time="2.0" chordId="7"/></chords>'
        '<anchors><anchor time="1.0"/><anchor time="2.0" fret="9" width="7"/></anchors>'
        '<handShapes><handShape startTime="1.0"/><handShape startTime="2.0" chordId="3"/></handShapes>'
        '</level></levels></song>')
    lv = check_rs._level(r, r.find('levels/level'))
    assert [(c[0], c[1], [x.t for x in c[2]]) for c in lv.chords] == [(1000, 0, [1000]), (2000, 7, [])]
    assert lv.anchors == [(1000, 1, 4), (2000, 9, 7)]
    assert lv.shapes == [(1000, 0), (2000, 3)]
    assert lv.templates[0] == ([-1] * 6, [-1] * 6)
    assert lv.templates[1] == ([3, -1, -1, -1, -1, -1], [-1, 2, -1, -1, -1, -1])
    # a phrase without a name is '', phraseId 0 is valid, an id out of range gives ''
    assert lv.phrase_iters == [(0, ''), (1000, 'p'), (2000, '')]
    r2 = ET.fromstring('<song><phrases><phrase name="a"/></phrases><phraseIterations>'
                       '<phraseIteration time="0" phraseId="0"/></phraseIterations><levels><level/></levels></song>')
    assert check_rs._level(r2, r2.find('levels/level')).phrase_iters == [(0, 'a')]


def test_active_anchor_includes_anchor_at_t():
    lv = lvl(anchors=[(0, 1, 4), (1000, 5, 4), (2000, 7, 4)])
    assert check_rs._active_anchor(lv, 1000) == (1000, 5, 4)
    assert check_rs._active_anchor(lv, 1500) == (1000, 5, 4)
    assert check_rs._active_anchor(lvl(anchors=[(500, 3, 4)]), 100) == (500, 3, 4)
    assert check_rs._active_anchor(lvl(), 100) is None


def test_next_on_string():
    a, b, c, d = nt(1, 0, 1), nt(2, 0, 2), nt(2, 0, 9), nt(3, 0, 4)
    # after index i: the slice, even a note at the same time
    assert check_rs._next_on_string(lvl([a, b, c, d]), 1, b) is c
    # i = -1: strictly later on the same string
    assert check_rs._next_on_string(lvl([a, b, c, d]), -1, b) is d
    assert check_rs._next_on_string(lvl([a, b, c, d]), -1, nt(0, 0)) is a
    e = nt(5, 1)
    f = nt(6, 0)
    assert check_rs._next_on_string(lvl([e, f]), -1, nt(4, 0)) is f
    assert check_rs._next_on_string(lvl([e]), -1, nt(4, 0)) is None


def test_previous_on_string_skips_other_strings():
    x, y, z = nt(1, 0), nt(2, 1), nt(3, 0)
    assert check_rs._previous_on_string([x, y, z], 2) == (x, True)
    assert check_rs._previous_on_string([x, nt(1, 1), z], 2) == (x, True)
    assert check_rs._previous_on_string([x, z], 1) == (x, False)


def test_previous_chord_fret():
    def chord(t, cid, notes=()):
        return (t, cid, list(notes), False)
    # an open string (fret 0) of the template counts; the fingers list is not the frets
    lv = lvl(chords=[chord(100, 0)], templates=[([0, -1, -1, -1, -1, -1], [-1, 1, 1, 1, 1, 1])])
    assert check_rs._previous_chord_fret(lv, 0, 200) == (100, 0)
    # a string the template does not use (fret -1) is skipped
    assert check_rs._previous_chord_fret(lv, 1, 200) is None
    # a chordId equal to the number of templates is out of range (skipped, no IndexError)
    assert check_rs._previous_chord_fret(lvl(chords=[chord(100, 1)], templates=[([3] * 6, [1] * 6)]), 0, 200) is None
    # the chord note's own slide end wins over the template fret
    lv = lvl(chords=[chord(100, 0, [nt(100, 0, 3, slide=5)])], templates=[([3] * 6, [1] * 6)])
    assert check_rs._previous_chord_fret(lv, 0, 200) == (100, 5)
    assert check_rs._previous_chord_fret(lv, 1, 200) == (100, 3)
