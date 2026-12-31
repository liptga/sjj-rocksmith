"""Mutation-testing step 176: pulse_length, play_order, locate_song and SongScore._build of sjjrs.score."""
import json
from pathlib import Path

import pytest
from music21 import bar, key, layout, meter, note, spanner, stream

from conftest import build_score
from sjjrs import score as SC
from sjjrs import song_fixes
from sjjrs.score import SongScore


def test_pulse_length_is_a_dotted_quarter_only_in_compound_meters():
    assert SC.pulse_length((6, 8)) == SC.Fr(3, 2)
    assert SC.pulse_length((12, 8)) == SC.Fr(3, 2)
    assert SC.pulse_length((3, 8)) == 1                 # a single group of three eighths
    assert SC.pulse_length((6, 4)) == 1
    assert SC.pulse_length((5, 8)) == 1


def test_play_order_resets_the_pass_number_for_a_later_repeat_that_starts_with_a_bracket_group():
    first_ending, second_ending = {1}, {2}
    meta = [(True, 0, None), (False, 2, first_ending), (False, 0, second_ending),
            (True, 0, None), (False, 2, first_ending), (False, 0, second_ending)]
    assert SC.play_order(meta) == [(0, 1), (1, 1), (0, 2), (2, 0), (3, 2), (5, 0)]


def test_locate_song_reads_the_report_as_utf8_and_names_the_missing_song(tmp_path, monkeypatch):
    folder = tmp_path / 'musicxml_H'
    folder.mkdir()
    (folder / '007_x.musicxml').write_text('<x/>', encoding='utf-8')
    (folder / 'report.json').write_text(json.dumps([{'number': 7, 'title': 'Égi'}]), encoding='utf-8')
    seen = []
    real = Path.read_text

    def spy(self, *args, **kw):
        seen.append(kw.get('encoding', args[0] if args else None))
        return real(self, *args, **kw)

    monkeypatch.setattr(Path, 'read_text', spy)
    path, report = SC.locate_song(tmp_path, 'H', 7)
    assert path.name == '007_x.musicxml'
    assert report['title'] == 'Égi'
    assert seen == ['utf-8']
    with pytest.raises(FileNotFoundError, match=r'no MusicXML of song 8 \(H\) in '):
        SC.locate_song(tmp_path, 'H', 8)


def _bracket_score(path, n=4, left_at=None, right_at=None, brackets=()):
    """One staff of n whole-note measures; `brackets`: (measure index, number text) volta brackets."""
    sc = stream.Score()
    p = stream.PartStaff()
    ms = []
    for i in range(n):
        m = stream.Measure(number=i + 1)
        if i == 0:
            m.insert(0, meter.TimeSignature('4/4'))
            m.insert(0, key.KeySignature(0))
            m.insert(0, layout.SystemLayout(isNew=True))
        m.insert(0, note.Note(60 + i, quarterLength=4))
        if left_at == i:
            m.leftBarline = bar.Repeat(direction='start')
        if right_at == i:
            m.rightBarline = bar.Repeat(direction='end', times=2)
        p.append(m)
        ms.append(m)
    for i, number in brackets:
        p.insert(0, spanner.RepeatBracket([ms[i]], number=number))
    sc.insert(0, p)
    sc.write('musicxml', fp=str(path), makeNotation=False)
    return SongScore(path)


def test_a_bracket_covers_exactly_its_measures_and_only_a_repeat_makes_it_count(tmp_path):
    # first ending on measure 2 only: pass 2 skips it, the measures after it are not part of the bracket
    s = _bracket_score(tmp_path / '001_a.musicxml', left_at=0, right_at=1, brackets=[(1, '1')])
    assert [m.orig for m in s.measures] == [0, 1, 0, 2, 3]
    # a bracket without any repeat sign never skips a measure
    plain = _bracket_score(tmp_path / '002_b.musicxml', n=3, brackets=[(1, '2')])
    assert not plain.has_repeat
    assert [m.orig for m in plain.measures] == [0, 1, 2]


def test_a_bracket_without_measures_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(spanner.RepeatBracket, 'getSpannedElements', lambda self: [])
    path = tmp_path / '001_a.musicxml'
    build_score(path, repeat=True, volta=True)
    s = SongScore(path)
    assert [m.orig for m in s.measures] == [0, 1, 2, 3, 0, 1, 2, 3]


def test_a_repeat_of_a_single_measure_starts_a_new_text_line(tmp_path):
    s = _bracket_score(tmp_path / '001_a.musicxml', n=3, left_at=1, right_at=1)
    assert [m.orig for m in s.measures] == [0, 1, 1, 2]
    assert [m.sys_start for m in s.measures] == [True, False, True, False]


def test_syllabic_fix_touches_only_the_named_note_of_the_named_verse(tmp_path, monkeypatch):
    def make(lang):
        path = tmp_path / f'musicxml_{lang}' / '010_dal.musicxml'
        path.parent.mkdir(exist_ok=True)
        build_score(path, verses=2)
        return SongScore(path)

    base = make('H')
    ev = next(e for e in base.rh_events if e.lyrics)
    verse = min(ev.lyrics)
    kind = 'end' if ev.lyrics[verse][1] != 'end' else 'begin'
    monkeypatch.setitem(song_fixes.SYLLABIC_FIXES, 10, {'H': {(verse, float(ev.start)): kind}})
    fixed = make('H')
    expect = [dict(e.lyrics) for e in base.rh_events]
    for e, d in zip(fixed.rh_events, expect):
        if float(e.start) == float(ev.start):
            d[verse] = (d[verse][0], kind)
        assert e.lyrics == d
    assert fixed.rh_events[base.rh_events.index(ev)].lyrics[verse][1] == kind
    other = make('X')                                          # another edition: not touched
    assert [e.lyrics for e in other.rh_events] == [e.lyrics for e in base.rh_events]
