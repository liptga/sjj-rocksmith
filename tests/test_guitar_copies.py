"""arrange.on_guitar: a bass part on the guitar, an octave higher, fretted on all six strings."""
import copy
import xml.etree.ElementTree as ET

import numpy as np
import pytest

import check_rs
from conftest import make_plan
from sjjrs import arrange as AR
from sjjrs import audio
from sjjrs import chords as CH
from sjjrs import rsxml

KEYS = ['bass', 'bass_dropd', 'bass_chords_low', 'bass_melody_expr', 'bass_expr']


def _source(song, key):
    return AR.build_bass(song, 17, key)


def _sounds(part, octave=0):
    """[(start, pitch)] of every note and double-stop pitch of a part, from the open strings and the frets."""
    out = [(n.start, part.open[n.string] + n.fret + octave) for n in part.notes]
    for st in part.strums:
        out += [(st.start, o + f + octave) for o, f in zip(part.open, part.templates[st.chord].frets) if f >= 0]
    return sorted(out)


@pytest.mark.parametrize('key', KEYS)
def test_copy_goes_up_an_octave_with_the_same_rhythm(song, key):
    src = _source(song, key)
    cp = AR.on_guitar(song, src, 'rhythm_' + key)
    assert cp.name == 'rhythm_' + key
    assert cp.strings == 6
    assert cp.info['source'] == src.name
    assert _sounds(cp) == _sounds(src, 12)
    assert [(n.start, n.end, n.vibrato) for n in cp.notes] == [(n.start, n.end, n.vibrato) for n in src.notes]
    assert all(cp.open[n.string] + n.fret == n.midi for n in cp.notes)
    assert [(s.start, s.end) for s in cp.strums] == [(s.start, s.end) for s in src.strums]
    assert cp.open[4:] == [CH.OPEN[4], CH.OPEN[5]]


def _line(*midis):
    """A bass part with one note per pitch (written for the bass, an octave below the guitar)."""
    part = AR.Part('bass', 4, open=[28, 33, 38, 43], info={})
    part.notes = [AR.Note(i, i + 1, m, 3, max(0, m - 43)) for i, m in enumerate(midis)]
    return part


def test_copy_uses_the_upper_strings_instead_of_going_up_the_neck(song):
    cp = AR.on_guitar(song, _line(43, 48, 50), 'lead_low')               # bass G string frets 0, 5, 7
    assert [(n.string, n.fret) for n in cp.notes] == [(3, 0), (4, 1), (4, 3)]
    assert cp.info['highest_fret'] == 3


def test_copy_raises_the_fret_limit_only_as_far_as_needed(song):
    cp = AR.on_guitar(song, _line(43, 60), 'lead_low')                   # sounding C5: high E string, fret 8
    assert cp.info['highest_fret'] == 8


def test_copy_of_a_note_below_the_low_string_plays_what_the_bass_plays(song):
    part = _line(43)
    part.notes[0] = AR.Note(0, 1, 27, 0, 0)                              # computed D#1, fretted as the open E string
    cp = AR.on_guitar(song, part, 'rhythm_walk')
    assert [(n.string, n.fret, n.midi) for n in cp.notes] == [(0, 0, 40)]


def test_copy_tunings(song):
    assert AR.on_guitar(song, _source(song, 'bass'), 'rhythm_bassline').tuning == [0] * 6
    drop = AR.on_guitar(song, _source(song, 'bass_dropd'), 'rhythm_bassline_dropd')
    assert drop.tuning == [-2, 0, 0, 0, 0, 0]
    assert drop.open[0] == CH.OPEN[0] - 2


def test_copy_leaves_the_source_unchanged(song):
    src = _source(song, 'bass_chords_low')
    before = copy.deepcopy(src)
    cp = AR.on_guitar(song, src, 'rhythm_bassline_chords')
    cp.info['x'] = 1
    cp.templates.append(None)
    assert src == before


@pytest.mark.parametrize('key,path', [('bass', 'rhythm'), ('bass_dropd', 'rhythm'), ('bass_chords_low', 'rhythm'),
                                      ('bass_melody_expr', 'lead'), ('bass_expr', 'rhythm')])
def test_copy_xml_passes_check_rs_as_a_guitar_arrangement(song, tmp_path, key, path):
    cp = AR.on_guitar(song, _source(song, key), f'{path}_{key}')
    tl = rsxml.Timeline(song, make_plan(song))
    text = rsxml.instrument_xml(cp, tl, song, 1, 'Dal', 'Guitar', path, 1, 0)
    root = ET.fromstring(text)
    assert root.find('arrangementProperties').get('pathBass') == '0'
    assert root.find('arrangementProperties').get('dropDPower') == '0'
    p = tmp_path / f'001_{path}.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_copy_check_audio_is_sounding(song):
    tl = rsxml.Timeline(song, make_plan(song))
    for key in ('bass', 'bass_chords_low'):
        src = _source(song, key)
        out = audio.synth_part(AR.on_guitar(song, src, 'rhythm_' + key), tl, 22050)
        assert np.abs(out).max() > 0


# --- the six rhythm bass-line variants of the registry (their builders return None where the source is not kept)

from sjjrs import variants as VR  # noqa: E402
from sjjrs.score import SongScore  # noqa: E402
from test_bass_variants import every_beat, write_lead  # noqa: E402

PAIRS = {'rhythm_bassline': 'bass', 'rhythm_bassline_expr': 'bass_expr', 'rhythm_bassline_dropd': 'bass_dropd', 'rhythm_bassline_chords': 'bass_chords_low',
         'rhythm_walk': 'bass_walk', 'rhythm_hymnbass': 'bass_hymn', 'rhythm_stembass': 'bass_stem'}


def _same_plus_12(cp, src, key):
    assert cp.name == key
    assert cp.info['source'] == src.name
    assert cp.strings == 6
    assert _sounds(cp) == _sounds(src, 12)


def test_bassline_copies_equal_their_source_plus_12(song, monkeypatch):
    monkeypatch.setattr(AR, 'wants_drop_d', lambda *a: True)
    monkeypatch.setattr(song, 'stem_grid', every_beat(song), raising=False)
    for key in ('rhythm_bassline', 'rhythm_bassline_expr', 'rhythm_bassline_dropd', 'rhythm_stembass'):
        cp = VR.VARIANTS[key].build(song)
        _same_plus_12(cp, AR.build_bass(song, 17, PAIRS[key]), key)
        assert cp.notes


def test_bassline_chords_copy_needs_double_stops(song, monkeypatch):
    src = AR.build_bass(song, 17, 'bass_chords_low')
    cp = VR.VARIANTS['rhythm_bassline_chords'].build(song)
    assert (cp is None) == (not src.strums)
    monkeypatch.setattr(AR, '_keep_bass', lambda *a: False)
    assert VR.VARIANTS['rhythm_bassline_chords'].build(song) is None


def test_dropd_copy_only_where_drop_d_is_kept(song, monkeypatch):
    monkeypatch.setattr(AR, 'wants_drop_d', lambda *a: False)
    assert VR.VARIANTS['rhythm_bassline_dropd'].build(song) is None
    assert VR.VARIANTS['rhythm_bassline'].build(song) is not None       # the plain copy has no such rule


def test_walk_copy_is_dropped_without_chord_symbols(song, monkeypatch):
    _same_plus_12(VR.VARIANTS['rhythm_walk'].build(song), AR.build_bass(song, 17, 'bass_walk'), 'rhythm_walk')
    monkeypatch.setattr(song, 'chords', [])
    assert VR.VARIANTS['rhythm_walk'].build(song) is None


TECHNIQUES = ('legato', 'slide', 'fall_off')


def _walk_expr_line():
    """A bass_walk_expr-like part within the guitar copy's fret cap: a hammer-on F-G on the E string, a slide C-C# on the
    A string, a pull-off F#-E on the D string and a falling-off last note."""
    part = AR.Part('bass_walk_expr', 4, open=[28, 33, 38, 43], info={})
    spec = [(29, 0, 1, {}), (31, 0, 3, {'legato': True}), (36, 1, 3, {}), (37, 1, 4, {'slide': True}),
            (42, 2, 4, {}), (40, 2, 2, {'legato': True}), (45, 3, 2, {}), (43, 3, 0, {'fall_off': True})]
    part.notes = [AR.Note(i, i + 1, m, st, fr, **kw) for i, (m, st, fr, kw) in enumerate(spec)]
    return part


def _check_carried(cp, src):
    """Every note the source's + 12, a technique of the copy only where the source has it, and the same technique
    wherever the copy's pair lies on the same strings with the same frets as the source's."""
    assert [(n.start, n.end, n.midi) for n in cp.notes] == [(n.start, n.end, n.midi + 12) for n in src.notes]
    assert _sounds(cp) == _sounds(src, 12)
    same = 0
    for i, (c, s) in enumerate(zip(cp.notes, src.notes)):
        for t in TECHNIQUES:
            assert getattr(c, t) <= getattr(s, t), (i, t)
        if i and all((a.string, a.fret) == (b.string, b.fret) for a, b in ((c, s), (cp.notes[i - 1], src.notes[i - 1]))):
            assert all(getattr(c, t) == getattr(s, t) for t in ('legato', 'slide'))
            same += 1
    for t in TECHNIQUES:
        assert sum(getattr(n, t) for n in cp.notes) <= sum(getattr(n, t) for n in src.notes)
    return same


def test_walk_expr_copy_reads_the_techniques_off_the_notes(song):
    src = _walk_expr_line()
    assert AR._carried_flags(src)
    legato, slides, falls = AR._copy_flags(song, src)
    assert legato == [False, True, False, False, False, True, False, False]
    assert slides == [False, False, False, True, False, False, False, False]
    assert falls == [False] * 7 + [True]
    cp = AR.on_guitar(song, src, 'rhythm_walk_expr')
    _check_carried(cp, src)
    assert [(n.legato, n.slide) for n in cp.notes][1:6:2] == [(True, False), (False, True), (True, False)]
    assert cp.info['legato'] == 2
    assert cp.info['slides'] == 1


def test_carried_hammer_on_three_frets_up_stays_a_hammer_on(song):
    src = _line(45, 48)
    src.name = 'bass_walk_expr'
    src.notes = [AR.Note(0, 1, 34, 1, 1), AR.Note(1, 2, 37, 1, 4, legato=True)]   # A string, frets 1 and 4
    cp = AR.on_guitar(song, src, 'rhythm_walk_expr')
    assert [(n.string, n.fret) for n in cp.notes] == [(1, 1), (1, 4)]
    assert (cp.notes[1].legato, cp.notes[1].slide) == (True, False)   # a known source would slide here (_is_slide)


def test_walk_expr_copy_of_the_registry(song):
    src = AR.build_bass(song, 17, 'bass_walk_expr')
    cp = VR.VARIANTS['rhythm_walk_expr'].build(song)
    assert cp.name == 'rhythm_walk_expr'
    assert cp.info['source'] == 'bass_walk_expr'
    assert cp.strings == 6
    _check_carried(cp, src)


def test_walk_expr_copy_is_dropped_with_its_source(song, monkeypatch):
    monkeypatch.setattr(song, 'chords', [])
    assert VR.VARIANTS['rhythm_walk_expr'].build(song) is None
    monkeypatch.undo()
    monkeypatch.setattr(AR, '_keep_bass', lambda *a: False)
    assert VR.VARIANTS['rhythm_walk_expr'].build(song) is None


@pytest.mark.parametrize('key', ['bass', 'bass_dropd', 'bass_chords_low', 'bass_melody_expr', 'bass_expr',
                                 'bass_high_expr', 'bass_walk'])
def test_known_and_plain_sources_do_not_carry_flags(song, monkeypatch, key):
    src = _source(song, key)
    assert not AR._carried_flags(src)
    cp = AR.on_guitar(song, src, 'x')
    monkeypatch.setattr(AR, '_carried_flags', lambda part: False)
    assert AR.on_guitar(song, src, 'x') == cp


def test_hymn_copy_on_every_song(song, tmp_path):
    lead = SongScore(write_lead(tmp_path / '152_Egy_sav.musicxml'))
    v = VR.VARIANTS['rhythm_hymnbass']
    assert v.available(lead)
    assert v.available(song)
    _same_plus_12(v.build(lead), AR.build_bass(lead, 17, 'bass_hymn'), 'rhythm_hymnbass')


LEAD_PAIRS = dict(lead_low='bass_melody', lead_low_expr='bass_melody_expr',
                  lead_melody_chords_low='bass_melody_chords')


def test_low_lead_registry_entries():
    for key in LEAD_PAIRS:
        v = VR.VARIANTS[key]
        assert v.instrument == 'lead'
        assert v.sections
        assert v.xml_slot == 'main'
        assert v.available(None)
    assert list(VR.of('lead')) == ['lead', 'lead_expr', *LEAD_PAIRS, 'lead_melody_chords', 'lead_harmony', 'lead_ska', 'lead_chord_melody', 'lead_descant', 'lead_tremolo', 'lead_fills']


def test_low_lead_copies_are_plus_12_and_stay_low(song):
    for key, src_key in LEAD_PAIRS.items():
        src = AR.build_bass(song, 17, src_key)
        cp = VR.VARIANTS[key].build(song)
        if cp is None:                               # melody_chords: no double stops in this song
            assert not src.strums
            continue
        _same_plus_12(cp, src, key)
        assert cp.info['highest_fret'] <= AR.GUITAR_FRET_CAP


def test_low_legato_is_fingered_one_finger_per_fret(song):
    cp = VR.VARIANTS['lead_low_expr'].build(song)
    tl = rsxml.Timeline(song, make_plan(song))
    root = ET.fromstring(rsxml.instrument_xml(cp, tl, song, 1, 'Dal', 'Guitar', 'lead', 1, 0))
    anchors = [(float(a.get('time')), int(a.get('fret'))) for a in root.iter('anchor')]
    checked = 0
    for n in root.iter('note'):
        fret, finger = int(n.get('fret')), int(n.get('leftHand', -1))
        if fret > 0 and finger > 0:
            anchor = [f for t, f in anchors if t <= float(n.get('time')) + 1e-6][-1]
            assert finger == min(3, max(0, fret - anchor)) + 1
            checked += 1
    assert checked


def test_stem_copy_only_with_the_stem(song, monkeypatch):
    v = VR.VARIANTS['rhythm_stembass']
    assert not v.available(song)
    monkeypatch.setattr(song, 'stem_grid', every_beat(song), raising=False)
    assert v.available(song)


def _chords_part(song, monkeypatch, stops):
    monkeypatch.setattr(AR, '_melody_stops', lambda s, chords: [[a, b, list(c)] for a, b, c in stops])
    return AR.build_lead_melody_chords(song)


def _sounding(part, i):
    t = part.templates[part.regions[i][2]]
    return sorted(CH.OPEN[k] + f for k, f in enumerate(t.frets) if f >= 0)


def test_melody_chords_fifth_and_octave_are_double_stops(song, monkeypatch):
    part = _chords_part(song, monkeypatch, [(0, 1, [52, 59]), (1, 2, [55, 67]), (2, 3, [64])])
    assert [_sounding(part, i) for i in range(2)] == [[52, 59], [55, 67]]
    assert [n.midi for n in part.notes] == [64]
    assert part.info['chords'] == 2
    assert len(part.strums) == 2


def test_melody_chords_across_g_b_strings_is_fretted_correctly(song, monkeypatch):
    part = _chords_part(song, monkeypatch, [(0, 1, [55, 62])])         # G3 + D4: G string and B string
    assert _sounding(part, 0) == [55, 62]


def test_melody_chords_no_shape_plays_the_melody_alone(song, monkeypatch):
    monkeypatch.setattr(AR, 'double_stop_shape', lambda *a: None)
    part = _chords_part(song, monkeypatch, [(0, 1, [52, 59])])
    assert not part.strums
    assert [n.midi for n in part.notes] == [59]


def test_melody_chords_melody_notes_are_those_of_build_lead(song):
    part = AR.build_lead_melody_chords(song)
    lead = AR.build_lead(song)
    assert sorted([n.start for n in part.notes] + [s.start for s in part.strums]) == [n.start for n in lead.notes]
    top = {n.start: n.midi for n in lead.notes}
    assert all(top[n.start] == n.midi for n in part.notes)


def test_melody_chords_lead_sheet_takes_the_chord_root(tmp_path):
    lead = SongScore(write_lead(tmp_path / '152_Egy_sav.musicxml'))
    part = VR.VARIANTS['lead_melody_chords'].build(lead)
    assert part.name == 'lead_melody_chords'
    assert part.strings == 6
    assert len(part.notes) + len(part.strums) == len(AR.build_lead(lead).notes)
    assert part.info['chords'] == len(part.strums)
