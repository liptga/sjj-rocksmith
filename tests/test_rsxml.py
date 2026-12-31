import re
import xml.etree.ElementTree as ET
from dataclasses import replace
from fractions import Fraction as Fr

import pytest

import check_rs
from conftest import make_plan
from sjjrs import arrange as AR
from sjjrs import rsxml


@pytest.fixture
def plan(song):
    return make_plan(song)


@pytest.fixture
def tl(song, plan):
    return rsxml.Timeline(song, plan)


def test_rs_title():
    assert rsxml.rs_title(7, 'Hűség') == '007 - Hüség'


def test_perf_bars_plain(song, plan):
    bars = rsxml.perf_bars(song, plan)
    assert len(bars) == 8
    assert [b['pos'] for b in bars] == [0, 4, 8, 12, 16, 20, 24, 28]
    assert all(b['len'] == 4 and b['ts'] == (4, 4) for b in bars)


def test_perf_bars_pickup_completes_the_last_bar_of_the_verse(short_pickup_song):
    plan = make_plan(short_pickup_song)
    bars = rsxml.perf_bars(short_pickup_song, plan)
    # the leading pickup becomes the end of a bar starting 3 beats earlier; the second verse's pickup completes
    # the 3-beat last bar of the first one
    assert [(b['pos'], b['len']) for b in bars] == [(-3, 4), (1, 4), (5, 4), (9, 4), (13, 3)]


def test_perf_bars_empty_plan(song):
    plan = make_plan(song, kinds=())
    assert rsxml.perf_bars(song, plan) == []


def test_timeline_count_in_and_shift(song, plan, tl):
    assert tl.bars[0]['pos'] == -4                               # the empty count-in bar
    assert tl.t(tl.bars[0]['pos']) == pytest.approx(rsxml.LEAD)
    assert tl.shift == pytest.approx(rsxml.LEAD - (2.0 - 4 * 0.5))
    assert tl.audio_len == pytest.approx(plan.duration + tl.shift)
    last = tl.bars[-1]
    assert tl.t(last['pos'] + last['len']) >= tl.audio_len + 0.5 - 1e-9     # the beats keep going to the end
    assert tl.t(0) == pytest.approx(2.0 + tl.shift)


def test_timeline_bar_lookup(tl):
    assert tl.bar_index(-100) == 0
    assert tl.bar_index(0) == 1
    assert tl.bar_index(3.99) == 1
    assert tl.bar_index(4) == 2
    assert tl.bar_start_after(4) == pytest.approx(tl.t(4))
    assert tl.bar_start_after(5) == pytest.approx(tl.t(8))        # inside a bar: the next bar line
    last = tl.bars[-1]['pos']
    assert tl.bar_start_after(last + 1) == pytest.approx(tl.t(last))   # no later bar: stays


def test_timeline_ebeats_and_positions(tl):
    eb = tl.ebeats()
    assert eb[0] == (pytest.approx(rsxml.LEAD), 1)
    assert [m for _, m in eb[:6]] == [1, -1, -1, -1, 2, -1]
    assert all(b[0] < c[0] for b, c in zip(eb, eb[1:]))
    pos = tl.beat_positions()
    assert len(pos) == len(eb)
    assert pos[:3] == [-4, -3, -2]


def test_timeline_compound_meter_beats(tmp_path):
    from conftest import build_score
    from sjjrs.score import SongScore
    s = SongScore(build_score(tmp_path / '001_Hat_nyolcad.musicxml', ts='6/8'))
    t = rsxml.Timeline(s, make_plan(s, kinds=('verse',)))
    pos = t.beat_positions()
    assert pos[1] - pos[0] == pytest.approx(1.5)
    assert [m for _, m in t.ebeats()[:4]] == [1, -1, 2, -1]        # two beats per 6/8 bar


def test_seg_events_skips_muted_segments(song, plan):
    items = [(Fr(0), Fr(1)), (Fr(5), Fr(20))]
    out = list(rsxml.seg_events(items, plan, lambda i: i[0], lambda i: i[1]))
    assert [(si, ps, pe) for si, _, ps, pe in out] == [(0, 0, 1), (0, 5, 16), (1, 16, 17), (1, 21, 32)]
    plan.segments[0].muted = True
    out = list(rsxml.seg_events(items, plan, lambda i: i[0], lambda i: i[1]))
    assert {si for si, *_ in out} == {1}


def test_anchors_follow_the_four_fret_window():
    pts = [(0, 0), (1, 3), (2, 5), (3, 2), (4, 9), (5, 7), (6, -1)]
    a = rsxml._anchors(pts)
    assert a[0] == (1, 2)               # open strings never move the hand; frets 2-5 hold 3, 5 and 2
    assert rsxml._anchors([(0, 2), (1, 3), (2, 0), (3, 5), (4, 4)]) == [(0, 2)]   # song 144: no shift at the 5
    assert a == [(1, 2), (4, 6)]                                 # the 5 fits the first window: no move there
    for t, f in a:
        window = [fr for tt, fr in pts if tt >= t and fr > 0][0]
        assert f <= window <= f + 3
    assert rsxml._anchors([]) == []
    assert rsxml._anchors([(0, 0), (1, 0)]) == []


def test_anchor_windows_hold_the_whole_chord_shape():
    # song 140, bass_melody_chords: the octave C at frets 3 and 5 does not fit the window 1-4 of the notes before it
    a = rsxml._anchors([(0, 1, 3), (1, 3), (2, 3, 5), (3, 2, 4), (4, 2)])
    assert a == [(0, 1), (2, 2)]
    assert rsxml._anchors([(0, 3, 5), (1, 1)]) == [(0, 2), (1, 1)]
    assert rsxml._anchors([(0, 2, 7)]) == [(0, 2)]               # wider than the window: from its lowest fret


def test_anchor_windows_cover_all_notes():
    pts = [(i, f) for i, f in enumerate([12, 14, 15, 7, 8, 2, 3, 22, 20, 5, 1, 1])]
    anchors = rsxml._anchors(pts)
    cur = None
    ai = 0
    for t, fr in pts:
        while ai < len(anchors) and anchors[ai][0] <= t:
            cur = anchors[ai][1]
            ai += 1
        assert cur <= fr <= cur + 3


def test_structure_names_and_sections(song):
    plan = make_plan(song, kinds=('intro', 'verse', 'verse'))
    tl = rsxml.Timeline(song, plan)
    names, pits, secs = rsxml._structure(tl, song)
    assert names[0] == 'COUNT'
    assert names[-1] == 'END'
    assert 'intro1' in names
    assert 'line1' in names
    assert 'line2' in names
    assert all(a[0] < b[0] for a, b in zip(pits, pits[1:]))
    assert [(n, k) for n, k, _ in secs] == [('intro', 1), ('verse', 1), ('verse', 2), ('noguitar', 1)]
    assert secs[0][2] == pytest.approx(tl.t(tl.bars[0]['pos']))    # the first section starts with the count-in
    assert all(a[2] < b[2] for a, b in zip(secs, secs[1:]))


def test_structure_with_interlude_and_outro(song):
    plan = make_plan(song, kinds=('verse', 'interlude', 'verse', 'outro'))
    tl = rsxml.Timeline(song, plan)
    names, pits, secs = rsxml._structure(tl, song)
    assert any(n.startswith('inter') for n in names)
    assert any(n.startswith('outro') for n in names)
    assert [n for n, *_ in secs] == ['verse', 'interlude', 'verse', 'outro', 'noguitar']


def parse(text):
    return ET.fromstring(text.encode('utf-8'))


def write_and_check(tmp_path, name, text):
    folder = tmp_path / 'song'
    folder.mkdir(exist_ok=True)
    p = folder / name
    p.write_text(text, encoding='utf-8')
    return check_rs.check_instrument(p)


@pytest.mark.parametrize('kind, path, builder', [
    ('lead', 'lead', lambda s: AR.build_lead(s)),
    ('bass', 'bass', lambda s: AR.build_bass(s)),
    ('rhythm', 'rhythm', lambda s: AR.build_rhythm(s, False)),
    ('rhythm_simple', 'rhythm', lambda s: AR.build_rhythm(s, True)),
])
def test_instrument_xml_is_valid(song, plan, tl, tmp_path, kind, path, builder):
    part = builder(song)
    text = rsxml.instrument_xml(part, tl, song, 1, 'Egyszerű & "dal"', kind.split('_')[0].capitalize(), path)
    root = parse(text)
    assert root.tag == 'song'
    assert root.get('version') == '8'
    assert root.findtext('title') == '001 - Egyszerü & "dal"'
    assert float(root.findtext('songLength')) == pytest.approx(tl.audio_len, abs=1e-3)
    assert write_and_check(tmp_path, f'001_{kind}.xml', text) == []
    lvl = root.find('levels/level')
    if part.notes:
        assert int(lvl.find('notes').get('count')) == len(part.notes) * 2        # two verses
    if part.strums:
        assert int(lvl.find('chords').get('count')) == len(part.strums) * 2
        assert len(root.findall('chordTemplates/chordTemplate')) == len(part.templates)
        assert int(lvl.find('handShapes').get('count')) > 0
    first_phrase = root.findall('phrases/phrase')[0]
    assert first_phrase.get('name') == 'COUNT'


def test_instrument_xml_last_conversion_date_time(song, tl):
    text = rsxml.instrument_xml(AR.build_lead(song), tl, song, 1, 'T', 'Lead', 'lead')
    stamp = parse(text).findtext('lastConversionDateTime')
    assert re.fullmatch(r'\d{2}-\d{2}-\d{2} \d{2}:\d{2}', stamp)


def test_instrument_xml_represent_and_bonus_defaults(song, tl):
    text = rsxml.instrument_xml(AR.build_lead(song), tl, song, 1, 'T', 'Lead', 'lead')
    p = parse(text).find('arrangementProperties')
    assert p.get('represent') == '1'
    assert p.get('bonusArr') == '0'


def test_instrument_xml_clamps_overlapping_widened_hand_shapes(song, tmp_path):
    """A hand shape widened to cover its last strike must not run past the next shape's start (the fix for
    DLC Builder's AnchorInsideHandShape check): with three back-to-back regions, each one's last strike sits
    just before its own nominal end, which would widen it past the next region's start without the clamp."""
    plan = make_plan(song, kinds=('verse',))
    tl3 = rsxml.Timeline(song, plan)
    part = AR.Part('rhythm', 6)
    part.templates = [AR.Template('A', (0, 2, 2, -1, -1, -1), (0, 1, 2, -1, -1, -1)),
                      AR.Template('B', (1, 3, 3, -1, -1, -1), (0, 1, 2, -1, -1, -1)),
                      AR.Template('C', (2, 4, 4, -1, -1, -1), (0, 1, 2, -1, -1, -1))]
    part.regions = [(Fr(0), Fr(2), 0), (Fr(2), Fr(4), 1), (Fr(4), Fr(6), 2)]
    part.strums = [AR.Strum(Fr(0), Fr(2), 0, 0), AR.Strum(Fr(19, 10), Fr(2), 0, 0),
                   AR.Strum(Fr(2), Fr(4), 1, 1), AR.Strum(Fr(39, 10), Fr(4), 1, 1),
                   AR.Strum(Fr(4), Fr(6), 2, 2), AR.Strum(Fr(59, 10), Fr(6), 2, 2)]
    text = rsxml.instrument_xml(part, tl3, song, 1, 'T', 'Rhythm', 'rhythm')
    assert write_and_check(tmp_path, '001_rhythm.xml', text) == []
    shapes = sorted((float(h.get('startTime')), float(h.get('endTime')), int(h.get('chordId')))
                    for h in parse(text).findall('levels/level/handShapes/handShape'))
    assert [cid for _, _, cid in shapes] == [0, 1, 2]
    for (s0, e0, _), (s1, e1, _) in zip(shapes, shapes[1:]):
        assert e0 <= s1 + 1e-6          # a widened shape may not run into the next one


def test_instrument_xml_properties_by_path(song, tl):
    bass = rsxml.instrument_xml(AR.build_bass(song), tl, song, 1, 'T', 'Bass', 'bass')
    p = parse(bass).find('arrangementProperties')
    assert p.get('pathBass') == '1'
    assert p.get('pathLead') == '0'
    assert p.get('routeMask') == '4'
    assert p.get('fingerPicking') == '1'
    assert p.get('sustain') == '1'
    rhy = rsxml.instrument_xml(AR.build_rhythm(song, True), tl, song, 1, 'T', 'Rhythm', 'rhythm', 0, 1,
                               ('Könyv', 'Könyv & dal'))
    p = parse(rhy).find('arrangementProperties')
    assert p.get('bonusArr') == '1'
    assert p.get('represent') == '0'
    assert p.get('routeMask') == '2'
    assert parse(rhy).findtext('artistName') == 'Könyv'
    assert parse(rhy).findtext('albumName') == 'Könyv & dal'
    assert parse(bass).findtext('albumName') == rsxml.BOOK[1]
    assert parse(rhy).findtext('capo') == str(AR.build_rhythm(song, True).capo)


def test_instrument_xml_sustain_rules(song, tl):
    # the bass half notes last 1.0 s (0.5 s per quarter): sustained at 92 %
    text = rsxml.instrument_xml(AR.build_bass(song), tl, song, 1, 'T', 'Bass', 'bass')
    notes = parse(text).findall('levels/level/notes/note')
    assert all(float(n.get('sustain')) == pytest.approx(1.0 * 0.92, abs=1e-3) for n in notes)
    lead = rsxml.instrument_xml(AR.build_lead(song), tl, song, 1, 'T', 'Lead', 'lead')
    assert all(float(n.get('sustain')) == pytest.approx(0.5 * 0.92, abs=1e-3)
               for n in parse(lead).findall('levels/level/notes/note'))
    fast = rsxml.Timeline(song, make_plan(song, spq=0.4))                   # a quarter keeps its tail at any tempo
    lead = rsxml.instrument_xml(AR.build_lead(song), fast, song, 1, 'T', 'Lead', 'lead')
    assert all(float(n.get('sustain')) == pytest.approx(0.4 * 0.92, abs=1e-3)
               for n in parse(lead).findall('levels/level/notes/note'))


def test_a_note_shorter_than_a_quarter_is_sustained_only_when_long_in_seconds():
    assert rsxml._keeps_sustain(0.3, 1.0, 0.6)                              # a quarter, however short
    assert not rsxml._keeps_sustain(0.59, 0.5, 0.6)                         # an eighth under the threshold
    assert rsxml._keeps_sustain(0.6, 0.5, 0.6)                              # an eighth of a slow song


def test_instrument_xml_bass_chord_sustain_rule(song, tl):
    """A struck bass chord is sustained at 92 % by the same rule as single bass notes."""
    part = AR.Part('bass_chords', 4)
    part.templates = [AR.Template('', (0, 2, 2, -1, -1, -1), (-1,) * 6)]
    part.strums = [AR.Strum(Fr(0), Fr(1), 0, 0)]             # a quarter = 0.5 s
    text = rsxml.instrument_xml(part, tl, song, 1, 'T', 'Bass', 'bass')
    note = parse(text).find('levels/level/chords/chord/chordNote')
    assert float(note.get('sustain')) == pytest.approx(0.5 * 0.92, abs=1e-3)
    part.strums = [AR.Strum(Fr(0), Fr(1, 2), 0, 0)]          # an eighth of 0.25 s: no sustain
    text = rsxml.instrument_xml(part, tl, song, 1, 'T', 'Bass', 'bass')
    note = parse(text).find('levels/level/chords/chord/chordNote')
    assert float(note.get('sustain')) == 0.0


def test_instrument_xml_muted_intro_has_no_notes(song):
    plan = make_plan(song, kinds=('intro', 'verse'), muted=(0,))
    tl = rsxml.Timeline(song, plan)
    part = AR.build_lead(song)
    text = rsxml.instrument_xml(part, tl, song, 1, 'T', 'Lead', 'lead')
    root = parse(text)
    assert int(root.find('levels/level/notes').get('count')) == len(part.notes)     # only the verse
    names = [p.get('name') for p in root.findall('phrases/phrase')]
    assert 'intro1' in names                                     # the bars and phrases remain


def test_instrument_xml_pickup_before_the_first_bar_starts_the_next_phrase(short_pickup_song, tmp_path):
    song = short_pickup_song
    plan = make_plan(song)
    tl = rsxml.Timeline(song, plan)
    text = rsxml.instrument_xml(AR.build_lead(song), tl, song, 4, 'Rövid', 'Lead', 'lead')
    root = parse(text)
    its = root.findall('phraseIterations/phraseIteration')
    first_note = min(float(n.get('time')) for n in root.findall('levels/level/notes/note'))
    assert float(its[1].get('time')) == pytest.approx(first_note)
    assert write_and_check(tmp_path, '004_lead.xml', text) == []


def test_instrument_xml_without_notes(song, tl, tmp_path):
    empty = AR.Part('lead', 6)
    text = rsxml.instrument_xml(empty, tl, song, 1, 'T', 'Lead', 'lead')
    root = parse(text)
    assert root.find('levels/level/notes').get('count') == '0'
    anchors = root.findall('levels/level/anchors/anchor')
    assert len(anchors) == 1
    assert anchors[0].get('fret') == '1'


def test_instrument_xml_short_plan_median_tempo(song):
    plan = make_plan(song, kinds=('verse',))
    plan.times = plan.times[:2]
    plan.pos = plan.pos[:2]
    tl = rsxml.Timeline(song, plan)
    text = rsxml.instrument_xml(AR.build_bass(song), tl, song, 1, 'T', 'Bass', 'bass')
    assert parse(text).findtext('averageTempo') == '80.000'


def test_vocals_xml(song, plan, tl):
    items = [(0.0, 1.0, 'la'), (1.0, 2.0, 's ne-'), (2.0, 2.0, 'rövid"'), (3.0, 4.0, '   '), (4.0, 5.0, 'a & b <c>')]
    text, n = rsxml.vocals_xml(items, tl)
    root = parse(text)
    vs = root.findall('vocal')
    assert n == len(vs) == int(root.get('count'))
    lyrics = [v.get('lyric') for v in vs]
    assert lyrics == ['la', 's', 'ne-', 'rövid"', 'a', '&', 'b', '<c>'] or lyrics[:3] == ['la', 's', 'ne-']
    times = [float(v.get('time')) for v in vs]
    assert times == sorted(times)
    assert all(float(v.get('length')) > 0 for v in vs)
    assert all(v.get('note') == '254' for v in vs)


def test_vocals_xml_elided_word_takes_a_little_time(tl):
    text, n = rsxml.vocals_xml([(0.0, 2.0, 's ne-')], tl)
    vs = parse(text).findall('vocal')
    assert [v.get('lyric') for v in vs] == ['s', 'ne-']
    t0, t1 = float(vs[0].get('time')), float(vs[1].get('time'))
    assert 0 < t1 - t0 <= 0.4 * 1.0 + 1e-6 + 0.2                 # a short lead-in, not half the note
    assert t1 + float(vs[1].get('length')) == pytest.approx(tl.t(2.0), abs=1e-3)


def test_vocals_xml_three_words_and_empty(tl):
    text, n = rsxml.vocals_xml([(0.0, 1.0, 'a b c')], tl)
    assert [v.get('lyric') for v in parse(text).findall('vocal')] == ['a', 'b', 'c']
    text, n = rsxml.vocals_xml([], tl)
    assert n == 0
    assert parse(text).get('count') == '0'
    text, n = rsxml.vocals_xml([(0.0, 1.0, ' +'), (1.0, 2.0, '  ')], tl)      # the intro's empty line stays, a blank goes
    assert [v.get('lyric') for v in parse(text).findall('vocal')] == [' +']


def test_finger_one_per_fret_on_a_short_scale_bass():
    assert [rsxml._finger(f, 1, True) for f in (1, 2, 3, 4)] == [1, 2, 4, 4]          # Simandl in the low positions
    assert [rsxml._finger(f, 1, True, True) for f in (1, 2, 3, 4)] == [1, 2, 3, 4]    # short scale: one per fret
    assert [rsxml._finger(f, 8, True) for f in (8, 9, 10, 11)] == [1, 2, 3, 4]
    assert [rsxml._finger(f, 1, False, True) for f in (1, 2, 3, 4)] == [1, 2, 3, 4]


@pytest.mark.parametrize('variant', ['bass_melody_expr', 'bass_arp'])
def test_short_scale_bass_fingers_below_fret_7(song, plan, tl, variant):
    part = AR.build_bass(song, variant=variant)

    def fingers(short):
        song.bass_short_scale = short
        try:
            text = rsxml.instrument_xml(part, tl, song, 1, 'T', 'Bass', 'bass')
        finally:
            song.bass_short_scale = False
        return text, re.findall(r'leftHand="(\d)"', text)
    plain, f_plain = fingers(False)
    short, f_short = fingers(True)
    assert plain == rsxml.instrument_xml(part, tl, song, 1, 'T', 'Bass', 'bass')       # default byte-identical
    assert f_plain
    assert len(f_plain) == len(f_short)
    if f_plain != f_short:
        assert set(f_short) - set(f_plain) == {'3'}


# --------------------------------------------------------------------------- fall-offs

def _fall_part(fret=5, fall=True, end=5):
    notes = [AR.Note(Fr(0), Fr(1), 55 + 2, 3, 2),
             AR.Note(Fr(1), Fr(end), 55 + fret, 3, fret, vibrato=True, fall_off=fall),
             AR.Note(Fr(end), Fr(end + 1), 55 + 3, 3, 3)]                    # the chorus's pickup right after
    return AR.Part('lead_expr', 6, notes=notes)


def _fall_xml(song, part):
    tl = rsxml.Timeline(song, make_plan(song))
    sections = [(Fr(0), 'verse'), (Fr(5), 'chorus')]
    text = rsxml.instrument_xml(part, tl, song, 1, 'T', 'Lead', 'lead', sections=sections)
    return text, parse(text).findall('levels/level/notes/note')


def test_a_fall_off_note_is_split_into_the_held_part_and_the_unpitched_slide(song):
    text, xs = _fall_xml(song, _fall_part())
    assert len(xs) == 2 * 4                                               # two verses, three notes + the slide part
    held, slide = xs[1], xs[2]
    t0, t1 = float(held.get('time')), float(slide.get('time'))
    for k in ('fret', 'string', 'leftHand'):
        assert held.get(k) == slide.get(k)
    assert held.get('linkNext') == '1'
    assert held.get('vibrato') == '80'
    assert slide.get('linkNext') == '0'
    assert float(held.get('sustain')) == pytest.approx(t1 - t0, abs=2e-3)          # ends exactly at the slide part
    assert float(held.get('sustain')) == pytest.approx(1.5, abs=2e-3)              # 2 s note, last quarter = 0.5 s
    assert slide.get('slideUnpitchTo') == '1'                                      # 5 - 5 = 0 -> 1
    assert slide.get('slideTo') == '-1'
    assert slide.get('vibrato') == '0'
    assert float(slide.get('sustain')) == pytest.approx(0.5 * 0.92, abs=2e-3)
    assert t1 + 0.5 == pytest.approx(t0 + 2.0, abs=2e-3)
    props = parse(text).find('arrangementProperties')
    assert props.get('unpitchedSlides') == '1'
    assert props.get('slides') == '0'                                              # no pitched slide
    assert xs[6].get('slideUnpitchTo') == '1'                                      # the second verse falls off too


def test_a_fall_off_slides_down_five_frets(song):
    _, xs = _fall_xml(song, _fall_part(fret=9))
    assert xs[2].get('slideUnpitchTo') == '4'


def test_a_fall_off_below_fret_3_or_without_the_flag_stays_plain(song):
    for part in (_fall_part(fret=2), _fall_part(fall=False)):
        text, xs = _fall_xml(song, part)
        assert len(xs) == 2 * 3
        assert all(x.get('slideUnpitchTo') == '-1' and x.get('linkNext') == '0' for x in xs)
        assert parse(text).find('arrangementProperties').get('unpitchedSlides') == '0'


def test_a_too_short_fall_off_note_is_not_split():
    attrs = {'time': '1.000', 'fret': 5, 'sustain': '0.230', 'linkNext': 0, 'vibrato': 80}
    assert rsxml._split_fall_off(attrs, 1.25, 0.5) == [attrs]                 # a quarter of 0.25 s is 0.06 s
    plain = {**attrs, 'sustain': '0.000'}
    assert rsxml._split_fall_off(plain, 3.0, 0.5) == [plain]
    held, slide = rsxml._split_fall_off({**attrs, 'sustain': '1.840', 'pickDirection': 1, 'hopo': 1, 'pullOff': 1}, 3.0, 0.5)
    assert held['pickDirection'] == 1
    assert held['pullOff'] == 1
    assert not {'vibrato', 'pickDirection', 'pullOff', 'hopo'} & set(slide)


def test_the_fall_off_xml_passes_check_rs_over_two_verses(song, tmp_path):
    text, _ = _fall_xml(song, _fall_part())
    assert write_and_check(tmp_path, '001_lead_expr.xml', text) == []


def test_other_notes_are_untouched_by_the_fall_off_split(song):
    flagged = _fall_xml(song, _fall_part())[1]
    plain = _fall_xml(song, _fall_part(fall=False))[1]
    assert [x.attrib for x in flagged[:1] + flagged[3:4]] == [x.attrib for x in plain[:1] + plain[2:3]]


# --------------------------------------------------------------------------- palm mute, harmonics, tremolo, slap / pop

FLAGS_OFF = dict(palm_mute=False, harmonic=False, tremolo=False, slap=False, pop=False)


def test_natural_harmonic_sounds_above_the_open_string():
    assert [AR.natural_harmonic(40, f) for f in (12, 7, 19, 5, 24, 4, 9, 16)] == [52, 59, 59, 64, 64, 68, 68, 68]
    assert AR.HARMONIC_FRETS == (12, 7, 5, 4, 9)
    assert all(f in AR.HARMONIC_INTERVAL for f in AR.HARMONIC_FRETS)
    assert set(AR.HARMONIC_INTERVAL) <= check_rs.NATURAL_HARMONIC_FRETS


def test_new_technique_flags_are_off_by_default():
    n = AR.Note(Fr(0), Fr(1), 60, 3, 5)
    assert not n.palm_mute
    assert not n.harmonic
    assert not n.tremolo
    assert not n.slap
    assert not n.pop
    assert not AR.Strum(Fr(0), Fr(1), 0, 0).palm_mute


@pytest.mark.parametrize('builder, path', [(lambda s: AR.build_lead(s), 'lead'), (lambda s: AR.build_bass(s), 'bass'),
                                           (lambda s: AR.build_rhythm(s, False), 'rhythm')])
def test_flags_off_leave_the_xml_unchanged(song, tl, builder, path):
    part = builder(song)
    text = rsxml.instrument_xml(part, tl, song, 1, 'T', 'X', path)
    off = replace(part, notes=[replace(n, **FLAGS_OFF) for n in part.notes or []],
                  strums=[replace(s, palm_mute=False) for s in part.strums])
    assert rsxml.instrument_xml(off, tl, song, 1, 'T', 'X', path) == text
    for on in ('palmMute="1"', 'harmonic="1"', 'tremolo="1"', 'slap="1"', 'pluck="1"'):
        assert on not in text
    props = parse(text).find('arrangementProperties')
    assert [props.get(k) for k in ('palmMutes', 'harmonics', 'tremolo', 'slapPop')] == ['0'] * 4
    assert rsxml.technique_flags(part) == {}


def _notes_of(song, part, path):
    text = rsxml.instrument_xml(part, rsxml.Timeline(song, make_plan(song)), song, 1, 'T', 'X', path)
    return text, parse(text).findall('levels/level/notes/note')


def test_guitar_techniques_are_written_and_counted(song, tmp_path):
    notes = [AR.Note(Fr(0), Fr(1), 57, 4, 2, palm_mute=True),
             AR.Note(Fr(1), Fr(3), 67, 3, 12, harmonic=True),
             AR.Note(Fr(3), Fr(5), 74, 3, 7, harmonic=True),               # the 7th fret: no sustain
             AR.Note(Fr(5), Fr(21, 4), 62, 3, 7, tremolo=True)]            # short, but a tremolo needs a sustain
    text, xs = _notes_of(song, AR.Part('lead', 6, notes=notes), 'lead')
    pm, h12, h7, tr = xs[:4]
    assert pm.get('palmMute') == '1'
    assert pm.get('harmonic') == '0'
    assert h12.get('harmonic') == '1'
    assert h12.get('fret') == '12'
    assert float(h12.get('sustain')) > 0
    assert h7.get('harmonic') == '1'
    assert h7.get('sustain') == '0.000'
    assert tr.get('tremolo') == '1'
    assert float(tr.get('sustain')) > 0
    assert all(x.get('slap') == '-1' and x.get('pluck') == '-1' for x in xs)
    props = parse(text).find('arrangementProperties')
    assert [props.get(k) for k in ('palmMutes', 'harmonics', 'tremolo', 'slapPop')] == ['1', '1', '1', '0']
    assert write_and_check(tmp_path, '001_lead.xml', text) == []


def test_slap_and_pop_are_written_on_the_bass(song, tmp_path):
    notes = [AR.Note(Fr(0), Fr(1), 33, 1, 0, slap=True), AR.Note(Fr(1), Fr(2), 45, 2, 2, pop=True)]
    text, xs = _notes_of(song, AR.Part('bass', 4, notes=notes), 'bass')
    assert (xs[0].get('slap'), xs[0].get('pluck')) == ('1', '-1')
    assert (xs[1].get('slap'), xs[1].get('pluck')) == ('-1', '1')
    assert parse(text).find('arrangementProperties').get('slapPop') == '1'
    assert write_and_check(tmp_path, '001_bass.xml', text) == []


def test_a_palm_muted_strum_writes_palm_mute_on_the_chord_and_its_notes(song, tl, tmp_path):
    part = AR.build_rhythm(song, False)
    part.strums[0].palm_mute = True
    text = rsxml.instrument_xml(part, tl, song, 1, 'T', 'Rhythm', 'rhythm')
    chords = parse(text).findall('levels/level/chords/chord')
    assert chords[0].get('palmMute') == '1'
    assert {c.get('palmMute') for c in chords[0].findall('chordNote')} == {'1'}
    assert chords[1].get('palmMute') == '0'
    assert parse(text).find('arrangementProperties').get('palmMutes') == '1'
    assert rsxml.technique_flags(part) == {'palmMutes': 1}
    assert write_and_check(tmp_path, '001_rhythm.xml', text) == []


def test_a_dead_note_writes_mute_without_sustain_and_keeps_slap(song, tmp_path):
    notes = [AR.Note(Fr(0), Fr(2), 36, 1, 3, mute=True, slap=True),           # long: still no sustain
             AR.Note(Fr(2), Fr(3), 48, 2, 5, mute=True, pop=True), AR.Note(Fr(3), Fr(5), 36, 1, 3)]
    text, xs = _notes_of(song, AR.Part('bass', 4, notes=notes), 'bass')
    dead, popped, plain = xs[:3]
    assert (dead.get('mute'), dead.get('sustain'), dead.get('fret'), dead.get('slap')) == ('1', '0.000', '3', '1')
    assert (popped.get('mute'), popped.get('pluck')) == ('1', '1')
    assert plain.get('mute') == '0'
    assert float(plain.get('sustain')) > 0
    props = parse(text).find('arrangementProperties')
    assert (props.get('fretHandMutes'), props.get('slapPop')) == ('1', '1')
    assert rsxml.technique_flags(AR.Part('bass', 4, notes=notes)) == {'slapPop': 1, 'fretHandMutes': 1}
    assert write_and_check(tmp_path, '001_bass.xml', text) == []


def test_a_scratch_strum_mutes_the_chord_and_every_chord_note(song, tl, tmp_path):
    part = AR.build_rhythm(song, False)
    part.strums[0].mute = True
    part.strums[0].slide_to = -1                                               # a scratch never slides
    text = rsxml.instrument_xml(part, tl, song, 1, 'T', 'Rhythm', 'rhythm')
    chords = parse(text).findall('levels/level/chords/chord')
    assert chords[0].get('fretHandMute') == '1'
    assert chords[0].get('chordId') == str(part.strums[0].chord)
    cns = chords[0].findall('chordNote')
    assert {c.get('mute') for c in cns} == {'1'}
    assert {c.get('sustain') for c in cns} == {'0.000'}
    assert {c.get('slideTo') for c in cns} == {'-1'}
    assert chords[1].get('fretHandMute') == '0'
    assert {c.get('mute') for c in chords[1].findall('chordNote')} == {'0'}
    assert parse(text).find('arrangementProperties').get('fretHandMutes') == '1'
    assert parse(text).find('fretHandMuteTemplates').get('count') == '0'
    assert rsxml.technique_flags(part) == {'fretHandMutes': 1}
    assert write_and_check(tmp_path, '001_rhythm.xml', text) == []


def test_mute_flags_off_leave_the_xml_unchanged(song, tl):
    assert not AR.Note(Fr(0), Fr(1), 60, 3, 5).mute
    assert not AR.Strum(Fr(0), Fr(1), 0, 0).mute
    for builder, path in ((AR.build_bass, 'bass'), (lambda s: AR.build_rhythm(s, False), 'rhythm')):
        text = rsxml.instrument_xml(builder(song), tl, song, 1, 'T', 'X', path)
        assert 'mute="1"' not in text
        assert 'fretHandMute="1"' not in text
        assert parse(text).find('arrangementProperties').get('fretHandMutes') == '0'


def test_a_slide_into_a_note_after_a_fall_off_leaves_the_fall_off_alone(song):
    part = _fall_part()
    part.notes[2].slide = True
    _, xs = _fall_xml(song, part)
    assert xs[2].get('slideTo') == '-1'
    assert xs[2].get('linkNext') == '0'


def _xml(song, part, sections):
    tl = rsxml.Timeline(song, make_plan(song))
    text = rsxml.instrument_xml(part, tl, song, 1, 'T', 'Lead', 'lead', sections=sections)
    return text, parse(text).findall('levels/level/notes/note')


def test_a_phrase_starting_during_the_held_part_keeps_the_fall_off_whole(song, tmp_path):
    """Song 26: the second line's phrase (quarter 8) starts inside the held part of a fall-off (6-10), DLC Builder's
    PhraseChangeOnLinkNextNote."""
    notes = [AR.Note(Fr(5), Fr(6), 57, 3, 2), AR.Note(Fr(6), Fr(10), 60, 3, 5, vibrato=True, fall_off=True)]
    text, xs = _xml(song, AR.Part('lead_expr', 6, notes=notes), [(Fr(0), 'verse')])
    assert len(xs) == 2 * 2
    assert all(x.get('slideUnpitchTo') == '-1' and x.get('linkNext') == '0' for x in xs)
    assert write_and_check(tmp_path, '001_lead_expr.xml', text) == []


def _slide_part(src_fret, dst_fret):
    notes = [AR.Note(Fr(0), Fr(1), 55 + src_fret, 3, src_fret),
             AR.Note(Fr(1), Fr(2), 55 + dst_fret, 3, dst_fret, slide=True),
             AR.Note(Fr(2), Fr(3), 55 + 3, 3, 3)]
    return AR.Part('lead_expr', 6, notes=notes)


def test_a_slide_links_two_fretted_notes(song, tmp_path):
    text, xs = _xml(song, _slide_part(2, 5), [(Fr(0), 'verse')])
    assert xs[0].get('slideTo') == '5'
    assert xs[0].get('linkNext') == '1'
    assert write_and_check(tmp_path, '001_lead_expr.xml', text) == []


@pytest.mark.parametrize('src, dst', [(0, 5), (5, 0)])
def test_no_slide_from_or_to_an_open_string(song, tmp_path, src, dst):
    """Songs 23, 61, 129: a slide from the open string has no finger (FingerChangeDuringSlide in DLC Builder)."""
    text, xs = _xml(song, _slide_part(src, dst), [(Fr(0), 'verse')])
    assert all(x.get('slideTo') == '-1' and x.get('linkNext') == '0' for x in xs)
    assert write_and_check(tmp_path, '001_lead_expr.xml', text) == []


def test_a_phrase_starting_during_the_slide_keeps_the_notes_apart(song, tmp_path):
    notes = [AR.Note(Fr(6), Fr(10), 57, 3, 2), AR.Note(Fr(10), Fr(11), 60, 3, 5, slide=True)]   # line 2 at quarter 8
    text, xs = _xml(song, AR.Part('lead_expr', 6, notes=notes), [(Fr(0), 'verse')])
    assert all(x.get('slideTo') == '-1' and x.get('linkNext') == '0' for x in xs)
    assert write_and_check(tmp_path, '001_lead_expr.xml', text) == []


def test_phrase_inside_is_after_the_linked_note_up_to_its_target():
    assert rsxml._phrase_inside('1.000', '2.000', {'1.500'})
    assert rsxml._phrase_inside('1.000', '2.000', {'2.000'})
    assert not rsxml._phrase_inside('1.000', '2.000', {'1.000', '2.001', '0.500'})
    assert not rsxml._phrase_inside('1.000', '2.000', frozenset())


# --------------------------------------------------------------------------- chord slides (Strum.slide_to)

def _slide_rhythm(offset, capo=0):
    """A rhythm part: an F (or G) barre shape slides by `offset` into a strum of the shape it lands on, then an Em
    slides too."""
    shape = (1, 3, 3, 2, 1, 1) if offset > 0 else (3, 5, 5, 4, 3, 3)
    tpl = [AR.Template('F', shape, (1, 3, 4, 2, 1, 1), barre=True),
           AR.Template('X', tuple(f + offset for f in shape), (1, 3, 4, 2, 1, 1), barre=True),
           AR.Template('Em', (0, 2, 2, 0, 0, 0), (-1, 2, 3, -1, -1, -1))]
    strums = [AR.Strum(Fr(0), Fr(1), 0, 0, slide_to=offset), AR.Strum(Fr(1), Fr(2), 1, 1),
              AR.Strum(Fr(2), Fr(3), 2, 2, slide_to=offset)]
    regions = [(Fr(0), Fr(1), 0), (Fr(1), Fr(2), 1), (Fr(2), Fr(3), 2)]
    return AR.Part('rhythm', 6, capo=capo, strums=strums, templates=tpl, regions=regions)


def test_the_chord_slide_is_off_by_default():
    assert AR.Strum(Fr(0), Fr(1), 0, 0).slide_to is None


@pytest.mark.parametrize('offset', [1, -1])
def test_a_chord_slide_writes_slide_to_on_every_fretted_chord_note(song, tl, tmp_path, offset):
    text = rsxml.instrument_xml(_slide_rhythm(offset), tl, song, 1, 'T', 'Rhythm', 'rhythm')
    chords = parse(text).findall('levels/level/chords/chord')
    slid, target, em = (c.findall('chordNote') for c in chords[:3])
    assert [x.get('slideTo') for x in slid] == [str(int(x.get('fret')) + offset) for x in slid]
    assert all(float(x.get('sustain')) > 0.005 for x in slid)
    assert {x.get('linkNext') for x in slid} == {'0'}
    assert chords[0].get('linkNext') == '0'   # the target is struck
    assert {x.get('slideTo') for x in target} == {'-1'}
    assert {x.get('sustain') for x in target} == {'0.000'}
    assert [x.get('slideTo') for x in em] == ['-1', str(2 + offset), str(2 + offset), '-1', '-1', '-1']   # open: no
    assert parse(text).find('arrangementProperties').get('slides') == '1'
    assert write_and_check(tmp_path, '001_rhythm.xml', text) == []


def test_a_chord_slide_lands_above_the_capo_and_on_the_neck():
    assert rsxml._chord_slide(1, -1, 0, 1.0) == {}                          # fret 0 is no slide target
    assert rsxml._chord_slide(3, -1, 2, 1.0) == {}                          # nor the capo fret
    assert rsxml._chord_slide(2, 1, 2, 1.0) == {}                           # the capo fret itself is "open"
    assert rsxml._chord_slide(24, 1, 0, 1.0) == {}
    assert rsxml._chord_slide(0, 1, 0, 1.0) == {}
    assert rsxml._chord_slide(3, None, 0, 1.0) == rsxml._chord_slide(3, 0, 0, 1.0) == {}
    assert rsxml._chord_slide(4, -1, 2, 1.0) == {'slideTo': 3, 'sustain': '0.920'}
    assert rsxml._chord_slide(23, 1, 0, 1.0)['slideTo'] == 24
    assert rsxml._chord_slide(4, 1, 0, 0.001) == {'slideTo': 5, 'sustain': '0.005'}   # never without a sustain


def test_without_a_chord_slide_the_xml_is_unchanged(song, tl):
    part = AR.build_rhythm(song, False)
    text = rsxml.instrument_xml(part, tl, song, 1, 'T', 'X', 'rhythm')
    assert rsxml.instrument_xml(replace(part, strums=[replace(s, slide_to=0) for s in part.strums]),
                                tl, song, 1, 'T', 'X', 'rhythm') == text
    assert 'slideTo="-1"' in text
    assert not re.search(r'slideTo="\d', text)
    assert parse(text).find('arrangementProperties').get('slides') == '0'
    assert not rsxml.chord_slides([(0.0, text)])
    assert rsxml.chord_slides([(0.0, '<chordNote slideTo="5" />')])


def test_a_bass_chord_slide_is_written_and_checked(song, tl, tmp_path):
    tpl = [AR.Template('A5', (-1, 0, 2, -1), (-1, -1, 1, -1)), AR.Template('B5', (-1, 2, 4, -1), (-1, 1, 3, -1))]
    strums = [AR.Strum(Fr(0), Fr(2), 0, 0, slide_to=2), AR.Strum(Fr(2), Fr(4), 1, 1)]
    part = AR.Part('bass', 4, strums=strums, templates=tpl, regions=[(Fr(0), Fr(2), 0), (Fr(2), Fr(4), 1)])
    text = rsxml.instrument_xml(part, tl, song, 1, 'T', 'Bass', 'bass')
    first = parse(text).findall('levels/level/chords/chord')[0].findall('chordNote')
    assert [x.get('slideTo') for x in first] == ['-1', '4']                 # the open A string stays
    assert parse(text).find('arrangementProperties').get('slides') == '1'
    assert write_and_check(tmp_path, '001_bass.xml', text) == []
