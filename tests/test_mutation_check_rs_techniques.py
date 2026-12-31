"""Mutation-killing tests of the technique rules of check_rs (hopo, slide fingers, pull-off shifts, flags, link next of
chords, fingering anchors, barres, muted chord notes, the bass default)."""
import xml.etree.ElementTree as ET

import check_rs


def nt(t, string=0, fret=0, **kw):
    f = dict(sus=0, hopo=False, pull=False, link=False, slide=-1, unpitch=-1, vibrato=False, tremolo=False,
             bends=[], harmonic=False, pinch=False, bend=False, slap_pop=False)
    f.update(kw)
    return check_rs._Note(t, string, fret, f['sus'], f['hopo'], f['pull'], f['link'], f['slide'], f['unpitch'],
                          f['vibrato'], f['tremolo'], f['bends'], f['harmonic'], f['pinch'], f['bend'], f['slap_pop'])


def lvl(notes=(), chords=(), anchors=(), shapes=(), templates=()):
    return check_rs._Level(list(notes), list(chords), list(anchors), list(shapes), list(templates), [])


def test_hopo_string_range_and_chord_time_boundary():
    tpl = ([3] * 6, [1] * 6)
    # a string outside 0..5 never looks at the chord templates (no IndexError)
    for s in (6, 7):
        hop = nt(200, s, 5, hopo=True)
        assert check_rs._hopo_into_same_note(lvl([hop], [(100, 0, [], False)], templates=[tpl]), 0, hop) is False
    # a chord at the very time of the previous note does not win over the previous note's own fret
    prev, hop = nt(100, 0, 5), nt(200, 0, 5, hopo=True)
    lv = lvl([prev, hop], [(100, 0, [], False)], templates=[tpl])
    assert check_rs._hopo_into_same_note(lv, 1, hop) is True


def test_finger_change_during_slide():
    # end anchor of width 4 (not > 4) with another width: the finger is still determined
    lv = lvl(anchors=[(0, 2, 5), (1000, 5, 4)])
    assert check_rs._finger_change_during_slide(lv, nt(0, 0, 5, sus=1000, slide=6)) is True
    # a slide that starts in the low position (anchor fret 1) is exempt even with another finger
    lv = lvl(anchors=[(0, 1, 4), (1000, 1, 4)])
    assert check_rs._finger_change_during_slide(lv, nt(0, 0, 1, sus=1000, slide=3)) is False


def test_position_shift_into_pull_off():
    pull = nt(1000, 0, 1, pull=True)
    # the active anchor is looked up exactly 10 ms before (list deliberately unsorted)
    lv = lvl(anchors=[(1000, 5, 4), (990, 3, 4)])
    assert check_rs._position_shift_into_pull_off(lv, 1000, [pull]) is True
    # a pull-off onto fret 1 counts, an open-string one does not
    lv = lvl(anchors=[(0, 3, 4), (1000, 5, 4)])
    assert check_rs._position_shift_into_pull_off(lv, 1000, [pull]) is True
    assert check_rs._position_shift_into_pull_off(lv, 1000, [nt(1000, 0, 0, pull=True)]) is False


def test_seventh_fret_harmonic_with_one_ms_sustain():
    assert 'SeventhFretHarmonicWithSustain at 0.000' in check_rs.check_note_flags(
        nt(0, 0, 7, sus=1, harmonic=True), False)
    assert not any('Seventh' in e for e in check_rs.check_note_flags(nt(0, 0, 7, harmonic=True), False))


def test_chord_note_link_next_looks_for_the_first_later_note():
    cn = [nt(1000, 0, 5, sus=1000, link=True)]
    lv = lvl([nt(2000, 0, 5), nt(3000, 0, 9)], [(1000, 0, cn, False)])
    assert check_rs._check_technique_chord(lv, 1000, cn, False) == []


def test_same_anchor_with_first_finger_template_range():
    lv = lvl(anchors=[(0, 3, 4)], templates=[([3] * 6, [1] * 6)])
    anchor = (0, 3, 4)
    assert check_rs._same_anchor_with_first_finger(lv, (100, 0), anchor) is True      # chordId 0 is valid
    assert check_rs._same_anchor_with_first_finger(lv, (100, 1), anchor) is False     # == len: out of range
    assert check_rs._same_anchor_with_first_finger(lv, None, anchor) is False


def _anchor_level(shape_ids):
    a = ([3, -1, -1, -1, -1, -1], [2, -1, -1, -1, -1, -1])      # frets the anchor with the 2nd finger
    c = ([-1] * 6, [-1] * 6)                                      # helps nobody
    b = ([3, -1, -1, -1, -1, -1], [1, -1, -1, -1, -1, -1])      # the 1st finger on the anchor
    return lvl(anchors=[(0, 3, 4)], shapes=[(i * 1000, cid) for i, cid in enumerate(shape_ids)],
               templates=[a, c, b])


def test_fingering_anchor_mismatch_neighbours():
    # first shape: no previous neighbour (not the last one wrapped around), the next one does not help
    assert check_rs._fingering_anchor_mismatch(_anchor_level([0, 1, 2]), 0) is True
    # middle shape: the next neighbour (not the previous one) has the 1st finger
    assert check_rs._fingering_anchor_mismatch(_anchor_level([1, 0, 2]), 1) is False
    # the previous neighbour helps
    assert check_rs._fingering_anchor_mismatch(_anchor_level([2, 0, 1]), 1) is False


def test_barre_over_open_strings_fingers_and_span():
    assert check_rs.barre_over_open_strings([0, 0, -1, -1, -1, -1], [0, 0, -1, -1, -1, -1]) is False  # finger 0
    assert check_rs.barre_over_open_strings([0, 0, -1, -1, -1, -1], [5, 5, -1, -1, -1, -1]) is False  # finger 5
    assert check_rs.barre_over_open_strings([2, 2, 0, -1, -1, -1], [1, 1, 1, -1, -1, -1]) is True     # up to the last
    assert check_rs.barre_over_open_strings([2, 0, 2, -1, -1, -1], [1, 1, 1, -1, -1, -1]) is True


def test_muted_string_defaults():
    c = ET.fromstring('<chord><chordNote mute="1"/><chordNote/></chord>')
    assert check_rs.muted_string_in_non_muted_chord(c) is True
    assert check_rs.muted_string_in_non_muted_chord(
        ET.fromstring('<chord fretHandMute="1"><chordNote mute="1"/><chordNote/></chord>')) is False
    assert check_rs.muted_string_in_non_muted_chord(
        ET.fromstring('<chord><chordNote mute="1"/><chordNote mute="1"/></chord>')) is False


def test_check_techniques_defaults_to_non_bass():
    r = ET.fromstring('<song><levels><level><notes><note time="1" slap="1"/></notes></level></levels></song>')
    lv = r.find('levels/level')
    assert 'SlapPopNotOnBass at 1.000' in check_rs.check_techniques(r, lv)
    assert 'SlapPopNotOnBass at 1.000' not in check_rs.check_techniques(r, lv, True)
