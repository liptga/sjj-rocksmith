"""A lead sheet (songs 152-164: one staff, melody and chord symbols) through score.py and arrange.py."""
import json

import pytest
from music21 import expressions, key, layout, meter, note, stream

from conftest import CHORDS, MELODY, make_chord_symbol, package_basses
import sjjrs.arrange as AR
from sjjrs.score import SongScore, locate_song


def write_lead(path, capo=None, slashes=False):
    """Four 4/4 bars of one staff; bar 2 holds rhythm slashes (dotted quarter, eighth, half) instead of notes."""
    sc = stream.Score()
    part = stream.Part()
    for i in range(4):
        m = stream.Measure(number=i + 1)
        if i == 0:
            m.insert(0, meter.TimeSignature('4/4'))
            m.insert(0, key.KeySignature(0))
            m.insert(0, layout.SystemLayout(isNew=True))
            if capo:
                m.insert(0, expressions.TextExpression(f'Capo {capo}'))
        m.insert(0, make_chord_symbol(CHORDS[i]))
        if slashes and i == 1:
            for off, ql in ((0, 1.5), (1.5, 0.5), (2, 2)):
                m.insert(off, note.Rest(quarterLength=ql))
                m.insert(off, expressions.TextExpression('slash'))
        else:
            for k, p in enumerate(MELODY[i]):
                n = note.Note(p, quarterLength=1)
                n.addLyric(f'la{i}{k}', lyricNumber=1)
                m.insert(k, n)
        part.append(m)
    sc.insert(0, part)
    sc.write('musicxml', fp=str(path), makeNotation=False)
    return path


@pytest.fixture(scope='module')
def lead_xml(tmp_path_factory):
    return write_lead(tmp_path_factory.mktemp('lead') / '152_Egy_sav.musicxml')


def test_one_staff_has_no_left_hand(lead_xml):
    s = SongScore(lead_xml)
    assert s.is_lead_sheet
    assert s.lh is None
    assert s.lh_events == []
    assert len(s.rh_events) == 16
    assert len(s.chords) == 4
    assert s.length == 16


def test_two_staves_are_not_a_lead_sheet(song_xml):
    s = SongScore(song_xml)
    assert not s.is_lead_sheet
    assert s.lh_events


def test_verse_count_falls_back_to_the_lead_sheet_report(lead_xml):
    assert SongScore(lead_xml, {'verses': 3}).n_verses == 3
    assert SongScore(lead_xml, {'lyric_lines': 2, 'verses': 3}).n_verses == 2


def test_lead_sheet_bass_parts_are_made_from_the_chords_and_the_melody(lead_xml):
    song = SongScore(lead_xml)
    parts = AR.bass_parts(song)
    assert set(parts) == {'bass', 'bass_high', 'bass_chords_low', 'bass_chords', 'bass_melody', 'bass_melody_chords', 'bass_walk',
                          'bass_boomchick', 'bass_arp', 'bass_melody_expr', 'bass_hymn',
                          'bass_expr', 'bass_high_expr', 'bass_walk_expr', 'bass_arp_high', 'bass_eighths', 'bass_octaves',
                          'bass_slap', 'bass_bossa', 'bass_bossa_expr', 'bass_octaves_expr', 'bass_slap_expr'}
    assert all(p.notes or p.strums for p in parts.values())
    assert package_basses(parts) == {'blue': ['bass', 'bass_high'], 'green': ['bass_chords_low', 'bass_chords'],
                                       'yellow': ['bass_melody', 'bass_melody_chords'], 'red': ['bass_walk', 'bass'],
                                       'purple': ['bass_melody_expr', 'bass_expr'],
                                       'orange': ['bass_boomchick', 'bass_hymn'], 'brown': ['bass_hymn', 'bass'],
                                       'white': ['bass_arp', 'bass_high_expr'], 'black': ['bass'], 'teal': ['bass_hymn', 'bass'],
                                       'pink': ['bass_walk_expr', 'bass_walk'], 'sky': ['bass_arp_high', 'bass_arp'],
                                       'khaki': ['bass_eighths'], 'slate': ['bass_octaves', 'bass_slap'],
                                       'mint': ['bass_bossa_expr', 'bass_bossa'], 'lavender': ['bass_hymn'],
                                       'coral': ['bass_walk_expr', 'bass_walk'], 'olive': ['bass_boomchick'],
                                       'lime': ['bass_slap_expr', 'bass_octaves_expr']}
    assert AR.build_lead(song).notes
    assert AR.build_rhythm(song, False).strums


def test_lead_sheet_melody_gets_the_chord_root_below_its_first_root_or_fifth_note_per_chord(lead_xml):
    stops = AR._melody_stops(SongScore(lead_xml), True)
    doubled = [(float(t), ps) for t, _, ps in stops if len(ps) > 1]
    # C: C5 on the root (octave), G7: G5 (octave), F/A: C5 is the fifth of F (F4 below), Cmaj7: G5 the fifth (C5 below)
    assert doubled == [(0.0, [60, 72]), (4.0, [67, 79]), (8.0, [65, 72]), (12.0, [72, 79])]
    assert AR._lead_sheet_under(64, None) == []
    assert AR._lead_sheet_under(64, AR.CH.make_spec(0, 0, '')) == []  # a third


def test_chord_bass_notes_are_root_fifth_octave_per_bar(lead_xml):
    song = SongScore(lead_xml)
    notes = AR.chord_bass_notes(song)
    first = [(s, e, p) for s, e, p in notes if s == 0]
    assert first == [(0, 4, 48), (0, 4, 60), (0, 4, 55)]                 # C: C3, octave, G (a chord tone)
    assert sorted(p for s, _, p in notes if s == 8) == [45, 57]          # F/A: the slash bass A2 and its octave, no fifth
    assert min(p for _, _, p in AR.chord_bass_notes(song, 0)) >= 33      # shift 0: written A1-G#2
    assert AR.bass_parts(song)['bass'].notes[0].midi == 36                 # C3 an octave lower
    assert min(p for _, _, p in AR.bass_notes(song, shift=0)) >= 33        # bass_notes must pass its own shift on


def test_chord_bass_notes_pluck_again_in_every_bar(tmp_path):
    song = SongScore(write_lead(tmp_path / '152_x.musicxml'))
    song.chords[1:3] = []                                                # one chord over bars 1-3
    cuts = sorted({s for s, _, _ in AR.chord_bass_notes(song)})
    assert cuts == [0, 4, 8, 12]


def test_printed_capo_is_played(tmp_path):
    song = SongScore(write_lead(tmp_path / '152_c.musicxml', capo=2))
    assert song.printed_capo == 2
    part = AR.build_rhythm(song, False)
    assert part.capo == 2
    assert part.info['printed_capo'] == 2
    assert AR.build_rhythm_finger(song).capo == 2
    assert SongScore(write_lead(tmp_path / '152_n.musicxml')).printed_capo is None


def test_rhythm_slashes_are_the_strums(tmp_path):
    song = SongScore(write_lead(tmp_path / '152_s.musicxml', slashes=True))
    assert song.slashes == [(4, 5.5), (5.5, 6), (6, 8)]
    strums = [float(s.start) for s in AR.build_rhythm(song, False).strums if 4 <= s.start < 8]
    assert strums == [4, 5.5, 6]
    power = [float(s.start) for s in AR.build_rhythm_power(song).strums if 4 <= s.start < 8]
    assert power == [4, 5.5, 6]
    plain = [float(s.start) for s in AR.build_rhythm(SongScore(write_lead(tmp_path / '152_p.musicxml')), False).strums
             if 4 <= s.start < 8]
    assert plain == [4, 5, 6, 7]


def test_locate_song_looks_in_both_folders(tmp_path):
    (tmp_path / 'musicxml_H').mkdir()
    (tmp_path / 'musicxml_lead_H').mkdir()
    (tmp_path / 'musicxml_H' / '001_a.musicxml').write_text('x')
    (tmp_path / 'musicxml_H' / 'report.json').write_text(json.dumps([{'number': 1, 'title': 'A'}]))
    (tmp_path / 'musicxml_lead_H' / '152_b.musicxml').write_text('x')
    (tmp_path / 'musicxml_lead_H' / 'report_lead.json').write_text(json.dumps([{'number': 152, 'verses': 2}]))
    assert locate_song(tmp_path, 'H', 1) == (tmp_path / 'musicxml_H' / '001_a.musicxml', {'number': 1, 'title': 'A'})
    assert locate_song(tmp_path, 'H', 152)[1]['verses'] == 2
    with pytest.raises(FileNotFoundError):
        locate_song(tmp_path, 'H', 153)


def test_a_song_with_two_printed_capos_plays_the_cheaper_one(tmp_path):
    song = SongScore(write_lead(tmp_path / '152_t.musicxml', capo=3))
    song._capos = [1, 3, 3, 1]
    assert song.printed_capos == [1, 3]
    assert song.printed_capo == 1
    costs = AR.build_rhythm(song, False).info['cost_by_capo']
    assert AR.build_rhythm(song, False).capo == min((1, 3), key=lambda c: (costs[c], c))


from old_layout import use_old_layout as _use_old_layout  # noqa: E402


@pytest.fixture(autouse=True)
def _old_package_layout(monkeypatch):
    """These tests were written for the package layout before 2026-12-19 (tests/old_layout.py)."""
    _use_old_layout(monkeypatch)
