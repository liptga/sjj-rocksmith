"""Mutation-killing tests of sjjrs.rsxml (perf_bars, Timeline, seg_events) with tiny synthetic songs / plans."""
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

import numpy as np
import pytest

from sjjrs import rsxml
from sjjrs.plan import Plan, Segment


def msong(*ms):
    """ms: (start, end, ts) per measure."""
    return NS(measures=[NS(start=Fr(s), end=Fr(e), ts=ts) for s, e, ts in ms])


def mplan(segs, pos=(0., 4.), times=(0., 1.), duration=10.0):
    return Plan(list(segs), np.array(pos), np.array(times), duration)


def seg(a, b, pos=0.0):
    return Segment('verse', Fr(a), Fr(b), pos=pos)


def test_perf_bars_skips_measures_outside_the_segment():
    song = msong((0, 4, (4, 4)), (4, 8, (4, 4)))
    bars = rsxml.perf_bars(song, mplan([seg(4, 8)]))
    assert [(b['pos'], b['len']) for b in bars] == [(0, 4)]


def _two_pieces(first_len, second_len, ts=(4, 4)):
    """A section ending with a piece of first_len, then a segment starting with a piece of second_len."""
    song = msong((0, first_len, ts), (10, Fr(10) + second_len, ts))
    segs = [seg(0, first_len, 0.0), seg(10, Fr(10) + second_len, float(first_len))]
    return rsxml.perf_bars(song, mplan(segs))


def test_perf_bars_merge_thresholds():
    eps = Fr(1, 1000000)
    # the two pieces complete one bar: merged
    assert [b['len'] for b in _two_pieces(3, 1)] == [4]
    # a piece of exactly B - 1e-6 is not "shorter than a bar" (needs a nearly empty partner to complete it)
    assert len(_two_pieces(eps, Fr(4) - eps)) == 2          # the new piece is B - 1e-6 long
    assert len(_two_pieces(Fr(4) - eps, eps)) == 2          # the previous bar is B - 1e-6 long
    # nearly full pieces are not pickups either
    assert len(_two_pieces(Fr(1, 10 ** 9), Fr(4))) == 2
    assert len(_two_pieces(Fr(4), Fr(1, 10 ** 9))) == 2
    # the lengths must add up to a bar (tolerance 1e-6, not 1)
    assert len(_two_pieces(1, Fr(5, 2))) == 2


def test_perf_bars_merge_needs_adjacent_positions():
    song = msong((0, 3, (4, 4)), (10, 11, (4, 4)))
    adjacent = rsxml.perf_bars(song, mplan([seg(0, 3, 0.0), seg(10, 11, 3.0)]))
    assert len(adjacent) == 1
    gap = rsxml.perf_bars(song, mplan([seg(0, 3, 0.0), seg(10, 11, 3.5)]))
    assert len(gap) == 2                                    # a gap of half a quarter is not "adjacent" (tolerance 1e-6)


def test_perf_bars_leading_pickup_uses_the_first_bars_meter_and_thresholds():
    # first (pickup) bar 4/4 of length 2, second bar 3/4: completed to 4 using the first bar's meter
    bars = rsxml.perf_bars(msong((0, 2, (4, 4)), (2, 5, (3, 4))), mplan([seg(0, 5)]))
    assert (bars[0]['pos'], bars[0]['len']) == (-2, 4)
    # a first bar a hair shorter than B (within 1e-6) is left alone ...
    short = Fr(4) - Fr(1, 2000000)
    bars = rsxml.perf_bars(msong((0, short, (4, 4))), mplan([seg(0, short)]))
    assert bars[0]['pos'] == 0
    assert bars[0]['len'] == pytest.approx(float(short))
    # ... and one that is B - 1e-6 long exactly as well
    eps = Fr(1, 1000000)
    bars = rsxml.perf_bars(msong((0, Fr(4) - eps, (4, 4))), mplan([seg(0, Fr(4) - eps)]))
    assert bars[0]['pos'] == 0.0


def test_timeline_meters_of_count_in_and_trailing_bars():
    song = msong((0, 4, (4, 4)), (4, 6, (2, 4)), (6, 9, (3, 4)))
    tl = rsxml.Timeline(song, mplan([seg(0, 9)], pos=(0., 9.), times=(0., 9.), duration=20.0))
    assert tl.bars[0]['ts'] == (4, 4)
    assert tl.bars[0]['len'] == 4
    assert tl.bars[0]['pos'] == -4
    assert [b['ts'] for b in tl.bars[-3:]] == [(3, 4)] * 3     # the tail repeats the last bar's meter
    assert all(b['len'] == 3 for b in tl.bars[4:])
    song2 = msong((0, 3, (3, 4)), (3, 7, (4, 4)))
    tl2 = rsxml.Timeline(song2, mplan([seg(0, 7)], pos=(0., 7.), times=(0., 7.), duration=20.0))
    assert tl2.bars[0]['len'] == 3
    assert tl2.bars[0]['pos'] == -3


def _tail_timeline(duration, times=(0., 0.25)):
    song = msong((0, 4, (4, 4)))
    return rsxml.Timeline(song, mplan([seg(0, 4)], times=times, duration=duration))


def test_timeline_stops_exactly_at_audio_end_plus_half_a_second():
    # 0.25 s per quarter: bars are exactly 1 s long; time_at(end) + shift reaches audio_len + 0.5 exactly
    tl = _tail_timeline(10.5, times=(0., 1.))
    assert len(tl.bars) == 2 + 10
    assert tl.pos_end == 44
    assert tl.t(tl.pos_end) == pytest.approx(tl.audio_len + 0.5)


def test_timeline_degenerate_grid_raises_with_the_limit():
    # a flat grid advances 1 ms per quarter only
    with pytest.raises(ValueError, match=r'more than 1034 trailing bars - the beat grid is degenerate'):
        _tail_timeline(10.0, times=(0., 0.))


def test_timeline_bar_limit_is_inclusive():
    # exactly max_bars + 1 bars are needed: allowed (> not >=); one more would raise
    tl = _tail_timeline(505.5625, times=(0., 0.25))
    assert len(tl.bars) == 2 + int(tl.audio_len / 0.5) + 1000 + 1


def test_timeline_bar_index_tolerance_and_next_bar():
    song = msong((0, 4, (4, 4)), (4, 8, (4, 4)), (8, 12, (4, 4)))
    tl = rsxml.Timeline(song, mplan([seg(0, 12)], pos=(0., 12.), times=(0., 12.), duration=12.0))
    assert tl.bar_index(4.0 - 1e-6) == tl.bar_index(4.0) == 2       # within the tolerance of the bar line
    second_last = tl.bars[-2]['pos']
    assert tl.bar_start_after(second_last + 1) == pytest.approx(tl.t(tl.bars[-1]['pos']))


def test_timeline_one_beat_bars_and_compound_beat_times():
    song = msong((0, 1, (1, 4)), (1, 2, (1, 4)))
    tl = rsxml.Timeline(song, mplan([seg(0, 2)], pos=(0., 2.), times=(0., 2.), duration=6.0))
    n_bars = len(tl.bars)
    assert len(tl.beat_positions()) == n_bars                     # a 1/4 bar has one beat line
    assert len(tl.ebeats()) == n_bars
    song = msong((0, 3, (6, 8)), (3, 6, (6, 8)))
    tl = rsxml.Timeline(song, mplan([seg(0, 6)], pos=(0., 6.), times=(0., 6.), duration=6.0))
    eb = tl.ebeats()
    # the dotted quarter pulse: second beat 1.5 quarters (= 1.5 s here) after the bar line
    assert eb[1][0] - eb[0][0] == pytest.approx(1.5)
    assert [m for _, m in eb[:4]] == [1, -1, 2, -1]


def test_seg_events_offsets_of_a_later_segment():
    plan = mplan([seg(4, 8, pos=10.0)])
    items = [(Fr(5), Fr(20)), (Fr(1), Fr(2))]
    out = list(rsxml.seg_events(items, plan, lambda i: i[0], lambda i: i[1]))
    assert [(ps, pe) for _, _, ps, pe in out] == [(11.0, 14.0)]


# --------------------------------------------------------------------------- _note_attrs / _anchors / _structure

def test_note_attrs_defaults_order_and_overrides():
    assert rsxml._note_attrs() == (
        'linkNext="0" accent="0" bend="0" fret="0" hammerOn="0" harmonic="0" hopo="0" ignore="0" leftHand="-1" '
        'mute="0" palmMute="0" pluck="-1" pullOff="0" slap="-1" slideTo="-1" string="0" sustain="0.000" '
        'tremolo="0" harmonicPinch="0" pickDirection="0" rightHand="-1" slideUnpitchTo="-1" tap="0" vibrato="0"')
    out = rsxml._note_attrs(time='1.500', fret=7, string=2, sustain='0.250')
    assert out.startswith('time="1.500" linkNext="0"')
    assert 'fret="7"' in out
    assert 'string="2"' in out
    assert 'sustain="0.250"' in out


def test_anchors_span_with_open_lowest_fret_and_wide_spans():
    # a span whose lowest fret is 0 (open string) is held by the window of its highest fret
    assert rsxml._anchors([(0, 0, 3)]) == [(0, 1)]
    # a span wider than the window starts the window at its lowest fret, also one exactly 4 frets wider
    assert rsxml._anchors([(0, 2, 6)]) == [(0, 2)]
    # a wide span under a higher window: the window moves to its lowest fret, not below it
    assert rsxml._anchors([(0, 9), (1, 2, 7)]) == [(0, 6), (1, 2)]


def test_anchors_new_window_under_the_old_one_starts_one_fret_below_the_note():
    assert rsxml._anchors([(0, 9), (1, 5)]) == [(0, 6), (1, 4)]


def tl_fake(segments, bars0=1.0):
    return NS(plan=NS(segments=segments), bars=[dict(pos=bars0)], t=lambda x: x, bar_start_after=lambda x: x)


def vseg(a, b, pos, kind='verse'):
    return Segment(kind, a, b, pos=pos)


def test_structure_skips_lines_outside_the_segment_and_offsets_by_segment_start():
    song = NS(lines=[(0, 4), (4, 6), (6, 8), (20, 22)])
    names, pits, secs = rsxml._structure(tl_fake([vseg(4, 8, 10.0)]), song)
    assert names == ['COUNT', 'line2', 'line3', 'END']
    assert pits == [(1.0, 0), (10.0, 1), (12.0, 2), (14.0, 3)]


def test_structure_phrase_times_must_increase_by_more_than_1e_6():
    starts = [1.0 + 1e-6, 1.0 + 5e-7, 1.0, 1.5]
    song = NS(lines=[(a, a + 1) for a in starts])
    segs = [vseg(0, 100, 0.0)]
    names, pits, secs = rsxml._structure(tl_fake(segs), song)
    assert names == ['COUNT', 'line1', 'line2', 'line3', 'line4', 'END']
    assert pits == [(1.0, 0), (1.5, 4), (100.0, 5)]
    # the first time is compared with an initial -1: 0.5 is kept, -1.5 is dropped
    assert rsxml._structure(tl_fake(segs, bars0=0.5), NS(lines=[]))[1][0] == (0.5, 0)
    assert rsxml._structure(tl_fake(segs, bars0=-1.5), NS(lines=[]))[1][0] == (100.0, 1)


def test_structure_section_times_must_increase_by_more_than_1e_6():
    segs = [vseg(0, 1, 0.0), vseg(0, 1, 1.0 + 5e-7), vseg(0, 1, 1.0 + 1e-6), vseg(0, 1, 1.0), vseg(0, 1, 1.5, 'outro')]
    names, pits, secs = rsxml._structure(tl_fake(segs), NS(lines=[]))
    assert [(n, k, t) for n, k, t in secs] == [('verse', 1, 1.0), ('outro', 1, 1.5), ('noguitar', 1, 2.5)]
    secs = rsxml._structure(tl_fake([vseg(0, 1, 3.0)], bars0=0.5), NS(lines=[]))[2]
    assert secs[0] == ('verse', 1, 0.5)
    secs = rsxml._structure(tl_fake([vseg(0, 1, 3.0)], bars0=-1.5), NS(lines=[]))[2]
    assert [n for n, *_ in secs] == ['noguitar']


def test_props_defaults_exact():
    d = rsxml._props('bass', 1, 0)
    zero = ['nonStandardChords', 'barreChords', 'powerChords', 'dropDPower', 'openChords', 'fingerPicking',
            'pickDirection', 'doubleStops', 'palmMutes', 'harmonics', 'pinchHarmonics', 'hopo', 'tremolo', 'slides',
            'unpitchedSlides', 'bends', 'tapping', 'vibrato', 'fretHandMutes', 'slapPop', 'twoFingerPicking',
            'fifthsAndOctaves', 'syncopation', 'bassPick', 'sustain', 'pathLead', 'pathRhythm']
    assert {k: d[k] for k in zero} == dict.fromkeys(zero, 0)
    assert (d['standardTuning'], d['pathBass'], d['routeMask'], d['represent'], d['bonusArr']) == (1, 1, 4, 1, 0)
    assert rsxml._props('lead', 0, 1, hopo=1)['hopo'] == 1


# --------------------------------------------------------------------------- instrument_xml / vocals_xml

import xml.etree.ElementTree as ET

from sjjrs import arrange as AR


def ifake(seg_pos=10.0, bars0=5.0, nxt=1.0, times=(0., 1., 2., 3.), segs=None):
    """A timeline with the identity time function (performance position = seconds)."""
    segs = segs or [Segment('verse', Fr(0), Fr(8), pos=seg_pos)]
    return NS(plan=NS(segments=segs, times=np.array(times)), bars=[dict(pos=bars0)], t=lambda x: x,
              bar_start_after=lambda x: x + nxt, ebeats=lambda: [], audio_len=100.0)


def ixml(part, tl, lines=(), path='lead'):
    text = rsxml.instrument_xml(part, tl, NS(lines=list(lines)), 1, 'T', 'Arr', path)
    return ET.fromstring(text.encode('utf-8'))


def tpl(*frets, barre=False):
    return AR.Template('', tuple(frets) + (-1,) * (6 - len(frets)), (0,) * 6, barre)


def note(s, e, fret=3, string=0):
    return AR.Note(Fr(s), Fr(e), 40, string, fret)


def strum(s, e, chord=0):
    return AR.Strum(Fr(s), Fr(e), chord, 0)


def shapes_of(root):
    return [(float(h.get('startTime')), float(h.get('endTime')), int(h.get('chordId')))
            for h in root.findall('levels/level/handShapes/handShape')]


def anchors_of(root):
    return [(round(float(a.get('time')), 3), a.get('fret')) for a in root.findall('levels/level/anchors/anchor')]


def test_instrument_xml_sustain_threshold_is_inclusive():
    tl = ifake(seg_pos=0.0)
    for path, d in (('lead', Fr(9, 20)), ('bass', Fr(3, 5))):
        part = AR.Part('x', 4)
        part.notes = [note(0, d)]
        n = ixml(part, tl, path=path).find('levels/level/notes/note')
        assert float(n.get('sustain')) == pytest.approx(float(d) * 0.92, abs=1e-3)
    part = AR.Part('x', 4)
    part.templates = [tpl(0, 2, 2)]
    part.strums = [strum(0, Fr(3, 5))]
    cn = ixml(part, tl, path='bass').find('levels/level/chords/chord/chordNote')
    assert float(cn.get('sustain')) == pytest.approx(0.6 * 0.92, abs=1e-3)


def test_instrument_xml_hand_shape_regions_of_later_segments_and_unordered_regions():
    segs = [Segment('verse', Fr(0), Fr(4), pos=0.0), Segment('verse', Fr(4), Fr(8), pos=10.0)]
    part = AR.Part('x', 6)
    part.templates = [tpl(0, 2), tpl(1, 2), tpl(3, 4)]
    # the region of the second segment comes first: it is skipped for the first segment, the others still found
    part.regions = [(Fr(5), Fr(7), 1), (Fr(0), Fr(1), 2), (Fr(1), Fr(2), 0)]
    part.strums = [strum(0, 1, 0), strum(1, 2, 0), strum(5, 6, 1), strum(6, 7, 1)]
    sh = shapes_of(ixml(part, ifake(segs=segs)))
    by = {cid: (s, e) for s, e, cid in sh}
    assert sorted(by) == [0, 1, 2]
    assert by[1] == (pytest.approx(11.0), pytest.approx(12.98))      # offset inside its segment, minus 0.02 at the end
    assert by[2][0] == 0.0
    assert by[0][0] == 1.0


def test_instrument_xml_region_without_strikes_does_not_stop_the_loop():
    part = AR.Part('x', 6)
    part.templates = [tpl(0, 2), tpl(1, 2)]
    part.regions = [(Fr(0), Fr(2), 0), (Fr(4), Fr(6), 1)]
    part.strums = [strum(4, 5, 1)]
    assert [c for _, _, c in shapes_of(ixml(part, ifake(seg_pos=0.0)))] == [1]


BIG = [Segment('verse', Fr(0), Fr(100), pos=0.0)]


def test_instrument_xml_region_strike_window_edges():
    eps = 1e-6
    part = AR.Part('x', 6)
    part.templates = [tpl(0, 2), tpl(1, 2)]
    # a strike exactly 1e-6 before the region start counts
    part.regions = [(Fr(10), Fr(12), 1)]
    part.strums = [strum(Fr(10.0 - eps), 10, 1)]
    assert [c for _, _, c in shapes_of(ixml(part, ifake(segs=BIG)))] == [1]
    # a strike exactly 1e-6 before the region end does not
    part.regions = [(Fr(2), Fr(4), 0)]
    part.strums = [strum(Fr(4.0 - eps), 4, 0)]
    assert shapes_of(ixml(part, ifake(segs=BIG))) == []
    # a strike 0.5 s before the region does not give it a shape
    part.strums = [strum(Fr(3, 2), 2, 0)]
    assert shapes_of(ixml(part, ifake(segs=BIG))) == []


def test_instrument_xml_hand_shape_end_follows_the_last_strike():
    part = AR.Part('x', 6)
    part.templates = [tpl(0, 2)]
    part.regions = [(Fr(2), Fr(4), 0)]
    part.strums = [strum(2, 3, 0), strum(Fr(79, 20), 4, 0)]          # last strike at 3.95
    (s, e, c), = shapes_of(ixml(part, ifake(seg_pos=0.0)))
    assert (s, c) == (2.0, 0)
    assert e == pytest.approx(4.05)


def test_instrument_xml_sorting_keeps_the_input_order_of_simultaneous_events():
    part = AR.Part('x', 6)
    part.notes = [note(1, 2, fret=5, string=1), note(1, 2, fret=3, string=0), note(0, 1, fret=4, string=2)]
    root = ixml(part, ifake(seg_pos=0.0))
    assert [n.get('fret') for n in root.findall('levels/level/notes/note')] == ['4', '5', '3']
    part = AR.Part('x', 6)
    part.templates = [tpl(0, 2), tpl(1, 2)]
    part.strums = [strum(1, 2, 1), strum(1, 2, 0)]
    root = ixml(part, ifake(seg_pos=0.0))
    assert [c.get('chordId') for c in root.findall('levels/level/chords/chord')] == ['1', '0']


def test_instrument_xml_hand_shapes_sorted_by_start_with_ties_in_region_order():
    part = AR.Part('x', 6)
    part.templates = [tpl(0, 2), tpl(0, 3)]
    part.regions = [(Fr(2), Fr(3), 1), (Fr(0), Fr(10), 0)]
    part.strums = [strum(0, 1, 0), strum(2, 3, 1)]
    sh = shapes_of(ixml(part, ifake(seg_pos=0.0)))
    assert [(c, s) for s, e, c in sh] == [(0, 0.0), (1, 2.0)]        # by start, not by end
    assert sh[0][1] == pytest.approx(2.0)                            # clamped to the next start
    assert sh[1][1] == pytest.approx(2.98)
    part.regions = [(Fr(2), Fr(5), 1), (Fr(2), Fr(3), 0)]
    part.strums = [strum(2, 3, 0)]
    sh = shapes_of(ixml(part, ifake(seg_pos=0.0)))
    assert [(c, s, round(e, 3)) for s, e, c in sh] == [(1, 2.0, 2.0), (0, 2.0, 2.98)]


def test_instrument_xml_shape_anchor_uses_the_fretted_span_without_open_strings():
    part = AR.Part('x', 6)
    part.templates = [tpl(0, 1, 3)]
    part.regions = [(Fr(0), Fr(2), 0)]
    part.strums = [strum(0, 1, 0)]
    part.notes = [note(4, 5, fret=5)]
    got = anchors_of(ixml(part, ifake(seg_pos=0.0)))
    assert got == [(5.0, '1')] + [(t, str(f)) for t, f in rsxml._anchors([(0.0, 1, 3), (4.0, 5)])]
    assert rsxml._anchors([(0.0, 3, 3), (4.0, 5)]) != rsxml._anchors([(0.0, 1, 3), (4.0, 5)])


def test_instrument_xml_notes_inside_a_hand_shape_get_no_anchor():
    part = AR.Part('x', 6)
    part.templates = [tpl(2, 3)]
    part.regions = [(Fr(2), Fr(4), 0)]
    part.strums = [strum(2, 3, 0)]
    # the shape runs 2.0 .. 3.95 + 0.1: a note at its start is inside, a note exactly at its end is not
    end = 3.95 + 0.1
    part.notes = [note(2, 3, fret=12), note(Fr(79, 20), 4, fret=12), note(Fr(end), 5, fret=12)]
    root = ixml(part, ifake(seg_pos=0.0))
    assert shapes_of(root)[0][1] == pytest.approx(end)
    got = anchors_of(root)
    assert [f for t, f in got if t == 2.0] == ['1']                  # the shape's only, not the note's 12
    assert [t for t, f in got if t == round(end, 3)] == [round(end, 3)]    # the note at the shape end keeps its own


def test_instrument_xml_first_phrase_stays_empty_before_a_pickup():
    lines = [(0, 4), (4, 8)]
    part = AR.Part('x', 6)

    def its(lines, tl=None):
        return [(float(i.get('time')), i.get('phraseId'))
                for i in ixml(part, tl or ifake(), lines).findall('phraseIterations/phraseIteration')]
    part.notes = [note(0, 1)]                                        # at 10.0, the first line starts at 11.0
    assert its(lines) == [(5.0, '0'), (10.0, '1'), (15.0, '2'), (19.0, '3')]
    part.notes = [note(2, 3)]                                        # after the first line start: unchanged
    assert its(lines) == [(5.0, '0'), (11.0, '1'), (15.0, '2'), (19.0, '3')]
    part.notes = [note(0, 1)]
    assert its([(0, 8)]) == [(5.0, '0'), (10.0, '1'), (19.0, '2')]     # three iterations
    assert its([]) == [(5.0, '0'), (19.0, '1')]                      # two: the end marker stays


def test_instrument_xml_pickup_move_needs_more_than_one_microsecond():
    part = AR.Part('x', 6)
    part.notes = [note(0, 1)]

    def second(pos, nxt):
        segs = [Segment('verse', Fr(0), Fr(8), pos=pos)]
        root = ixml(part, ifake(nxt=nxt, segs=segs), [(0, 8)])
        return root.findall('phraseIterations/phraseIteration')[1].get('time')
    assert second(10.0004995, 1e-6) == '10.001'          # exactly 1e-6 after the note: left alone
    assert second(10.0004997, 5e-7) == '10.001'          # half of it: left alone
    assert second(10.0004, 1e-3) == '10.000'             # later: moved to the note


def test_instrument_xml_properties_from_templates_and_median_tempo():
    part = AR.Part('x', 6)
    part.templates = [tpl(2, 3, barre=True)]
    p = ixml(part, ifake()).find('arrangementProperties')
    assert p.get('barreChords') == '1'
    assert p.get('openChords') == '0'
    part.templates = [tpl(1, 3)]
    p = ixml(part, ifake()).find('arrangementProperties')
    assert p.get('barreChords') == '0'
    assert p.get('openChords') == '0'
    part.templates = [tpl(0, 3)]
    assert ixml(part, ifake()).find('arrangementProperties').get('openChords') == '1'
    assert ixml(part, ifake(times=(0., 1., 2.))).findtext('averageTempo') == '60.000'     # three beats are enough
    assert ixml(part, ifake(times=(0., 1.))).findtext('averageTempo') == '80.000'


def test_vocals_xml_blank_items_do_not_stop_the_list_and_ties_keep_input_order():
    tl = NS(t=lambda x: x)
    text, n = rsxml.vocals_xml([(0, 1, '   '), (1, 2, 'la')], tl)
    assert n == 1
    assert [v.get('lyric') for v in ET.fromstring(text.encode()).findall('vocal')] == ['la']
    text, n = rsxml.vocals_xml([(0, 2, 'long'), (0, 1, 'short')], tl)
    assert [v.get('lyric') for v in ET.fromstring(text.encode()).findall('vocal')] == ['long', 'short']
