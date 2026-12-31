import json
import sys

import pytest
from music21 import chord, note, stream, tie

import compare_editions as CE
import find_suspects as FS
from conftest import custom_score
from sjj_extract import make_chord_symbol


def write(path, rh, lh):
    """Write a two-staff song (SongScore wants a file name that starts with the song number)."""
    if not path.name[:3].isdigit():
        path = path.with_name('001_' + path.name)
    return custom_score(path, rh, lh)


def notes4(*midis, ql=1):
    return [(i * ql, note.Note(m, quarterLength=ql)) for i, m in enumerate(midis)]


def bass_bar():
    return [(0, note.Note(48, quarterLength=4))]


# ------------------------------------------------------------------------------------------- compare_editions

def test_identical_songs_have_no_differences(tmp_path):
    a = write(tmp_path / 'a.musicxml', [notes4(60, 62, 64, 65)], [bass_bar()])
    b = write(tmp_path / 'b.musicxml', [notes4(60, 62, 64, 65)], [bass_bar()])
    assert CE.compare_song(a.path, b.path) == []


def test_a_different_pitch_is_reported_with_the_measure(tmp_path):
    a = write(tmp_path / 'a.musicxml', [notes4(60, 62, 64, 65), notes4(60, 62, 64, 65)], [bass_bar(), bass_bar()])
    b = write(tmp_path / 'b.musicxml', [notes4(60, 62, 64, 65), notes4(60, 62, 66, 65)], [bass_bar(), bass_bar()])
    diffs = CE.compare_song(a.path, b.path)
    assert len(diffs) == 1
    staff, measure, kind, detail = diffs[0]
    assert (staff, measure, kind) == (0, 2, 'notes')
    assert detail['a'] == [('2', (64,), '1', '')]
    assert detail['b'] == [('2', (66,), '1', '')]


def test_duration_tie_and_measure_count_differences(tmp_path):
    tied = notes4(60, 62, 64, 65)
    tied[0][1].tie = tie.Tie('start')
    a = write(tmp_path / 'a.musicxml', [notes4(60, 62, 64, 65)], [bass_bar()])
    b = write(tmp_path / 'b.musicxml', [tied], [bass_bar()])
    d = CE.compare_song(a.path, b.path)
    assert [x[:3] for x in d] == [(0, 1, 'notes')]
    assert d[0][3]['b'][0][3] == 'start'
    short = write(tmp_path / 'c.musicxml', [notes4(60, 62, 64, ql=1)], [[(0, note.Note(48, quarterLength=3))]])
    d = CE.compare_song(a.path, short.path)
    assert any(x[2] == 'length' and x[3] == '4.0 vs 3.0' for x in d)
    two = write(tmp_path / 'd.musicxml', [notes4(60, 62, 64, 65)] * 2, [bass_bar()] * 2)
    d = CE.compare_song(a.path, two.path)
    assert (0, 0, 'measures', '1 vs 2 measures') in d
    assert (1, 0, 'measures', '1 vs 2 measures') in d


def test_different_number_of_parts(tmp_path):
    a = write(tmp_path / 'a.musicxml', [notes4(60, 62, 64, 65)], [bass_bar()])
    sc = stream.Score()
    p = stream.Part()
    m = stream.Measure(number=1)
    m.insert(0, note.Note(60, quarterLength=4))
    p.append(m)
    sc.insert(0, p)
    sc.write('musicxml', fp=str(tmp_path / 'one.musicxml'))
    assert CE.compare_song(a.path, tmp_path / 'one.musicxml') == [(0, 0, 'parts', '2 vs 1 parts')]


def test_same_notes_in_different_voices_are_flagged(tmp_path):
    def voiced(vid_a, vid_b):
        v1, v2 = stream.Voice(id=vid_a), stream.Voice(id=vid_b)
        for i, m in enumerate((72, 74, 76, 77)):
            v1.insert(i, note.Note(m, quarterLength=1))
        v2.insert(0, note.Note(55, quarterLength=4))
        return [(0, v1), (0, v2)]
    a = write(tmp_path / 'a.musicxml', [voiced('1', '2')], [bass_bar()])
    b = write(tmp_path / 'b.musicxml', [voiced('2', '1')], [bass_bar()])
    d = CE.compare_song(a.path, b.path)
    assert d == [(0, 1, 'voices', 'same notes, different voice assignment')]


def test_chords_and_hidden_rests(tmp_path):
    c = chord.Chord([60, 64])
    c.quarterLength = 4
    hidden = note.Rest(quarterLength=1)
    hidden.style.hideObjectOnPrint = True
    a = write(tmp_path / 'a.musicxml', [[(0, c)]], [bass_bar()])
    ev = CE.measure_events(CE.load(a.path)[0][0], False)
    assert ev == [(0, (60, 64), 4, '', 0)]
    ev = CE.measure_events(CE.load(a.path)[0][0], True)
    assert ev[0][4] == 1                                              # with voices: the voice number is part of the event
    m = stream.Measure()
    m.insert(0, hidden)
    m.insert(1, note.Rest(quarterLength=3))
    assert [e[1:3] for e in CE.measure_events(m, False)] == [((), 3)]  # hidden rests are not part of the printed score


def test_main_compares_the_songs_both_folders_have(tmp_path, monkeypatch, capsys):
    da, db = tmp_path / 'E', tmp_path / 'H'
    da.mkdir()
    db.mkdir()
    for d, third in ((da, 64), (db, 66)):
        write(d / '001_x.musicxml', [notes4(60, 62, third, 65)], [bass_bar()])
        write(d / '002_y.musicxml', [notes4(60, 62, 64, 65)], [bass_bar()])
    write(da / '003_only_here.musicxml', [notes4(60, 62, 64, 65)], [bass_bar()])
    out = tmp_path / 'diff.json'
    monkeypatch.setattr(sys, 'argv', ['compare_editions.py', str(da), str(db), '-o', str(out)])
    assert CE.main() is None
    text = capsys.readouterr().out
    assert '001 1 differences' in text
    assert '002 ok' in text
    assert '003' not in text
    assert '1 of 2 songs differ, 1 measure-staves differ (of about 4 measure-staves)' in text
    rep = json.loads(out.read_text(encoding='utf-8'))
    assert list(rep) == ['001']
    assert rep['001'][0][2] == 'notes'
    monkeypatch.setattr(sys, 'argv', ['compare_editions.py', str(da), str(da)])
    CE.main()
    assert '0 of 3 songs differ' in capsys.readouterr().out


# ------------------------------------------------------------------------------------------- find_suspects

def chord_bar(text, bass_midi, ql=4):
    return [(0, make_chord_symbol(text)), (0, note.Note(bass_midi, quarterLength=ql))]


def test_a_bass_that_is_no_chord_tone_is_a_suspect(tmp_path):
    ok = write(tmp_path / 'ok.musicxml', [chord_bar('C', 72)], [[(0, note.Note(48, quarterLength=4))]])
    assert FS.suspects(ok.path) == []
    bad = write(tmp_path / 'bad.musicxml', [chord_bar('C', 72)], [[(0, note.Note(41, quarterLength=4))]])
    s = FS.suspects(bad.path)
    assert len(s) == 1
    assert s[0]['measure'] == 1
    assert s[0]['chord'] == 'C'
    assert s[0]['bass'] == 'F2'
    assert s[0]['bass_midi'] == 41
    assert s[0]['chord_tones'] == ['C', 'E', 'G']


def test_slash_bass_counts_as_a_chord_tone(tmp_path):
    f = write(tmp_path / 'slash.musicxml', [chord_bar('C/F', 72)], [[(0, note.Note(41, quarterLength=4))]])
    assert FS.suspects(f.path) == []


def test_chords_without_a_sounding_bass_are_skipped(tmp_path):
    rest = [(0, note.Rest(quarterLength=4))]
    s = write(tmp_path / 'rest.musicxml', [chord_bar('C', 72)], [rest])
    assert FS.suspects(s.path) == []


def test_sustained_bass_from_an_earlier_measure_counts(tmp_path):
    held = note.Note(41, quarterLength=8)
    held.tie = tie.Tie('start')
    s = write(tmp_path / 'held.musicxml', [chord_bar('C', 72), [(0, make_chord_symbol('G')), (0, note.Note(72, quarterLength=4))]],
              [[(0, note.Note(43, quarterLength=4))], [(0, note.Note(43, quarterLength=4))]])
    assert FS.suspects(s.path) == []


def test_find_suspects_main(tmp_path, monkeypatch, capsys):
    d = tmp_path / 'xml'
    d.mkdir()
    write(d / '001_ok.musicxml', [chord_bar('C', 72)], [[(0, note.Note(48, quarterLength=4))]])
    write(d / '002_bad.musicxml', [chord_bar('C', 72)], [[(0, note.Note(41, quarterLength=4))]])
    out = tmp_path / 's.json'
    monkeypatch.setattr(sys, 'argv', ['find_suspects.py', str(d), '-o', str(out)])
    FS.main()
    text = capsys.readouterr().out
    assert '1 suspicious chord/bass pairs in 1 songs' in text
    assert "002 [(1, 'C', 'F2')]" in text
    assert list(json.loads(out.read_text(encoding='utf-8'))) == ['002']
    monkeypatch.setattr(sys, 'argv', ['find_suspects.py', str(d)])
    FS.main()
    assert '1 suspicious' in capsys.readouterr().out


def test_f_limits_the_denominator_to_96():
    from fractions import Fraction
    assert FS.frac(1 / 97) != Fraction(1, 97)
    assert FS.frac(1 / 96) == Fraction(1, 96)


def test_note_ending_at_the_chord_does_not_sound_and_later_chords_are_still_checked(tmp_path):
    # measure 1: bass F ends exactly where the C chord of measure 2 starts; measure 2 has no bass at all
    f = write(tmp_path / 'ends.musicxml', [chord_bar('F', 72), [(0, make_chord_symbol('C')), (0, note.Note(72, quarterLength=4))]],
              [[(0, note.Note(41, quarterLength=4))], [(0, note.Rest(quarterLength=4))]])
    assert FS.suspects(f.path) == []
    # an earlier, already finished note must not count when the chord has its own bass
    g = write(tmp_path / 'own.musicxml', [chord_bar('F', 72), [(0, make_chord_symbol('C')), (0, note.Note(72, quarterLength=4))]],
              [[(0, note.Note(41, quarterLength=4))], [(0, note.Note(48, quarterLength=4))]])
    assert FS.suspects(g.path) == []
    # a chord without a bass (continue, not break) does not stop the later chords being checked
    h = write(tmp_path / 'later.musicxml', [chord_bar('C', 72), chord_bar('C', 72)],
              [[(0, note.Rest(quarterLength=4))], [(0, note.Note(41, quarterLength=4))]])
    s = FS.suspects(h.path)
    assert [x['measure'] for x in s] == [2]


def test_find_suspects_help_keeps_the_raw_docstring(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['find_suspects.py', '--help'])
    with pytest.raises(SystemExit):
        FS.main()
    out = capsys.readouterr().out
    assert 'List measures where the lowest left-hand note' in out
    assert '\n    python tools/find_suspects.py data/musicxml_E [-o suspects.json]' in out


def test_find_suspects_main_lists_eight_per_song_and_writes_exact_json(tmp_path, monkeypatch, capsys):
    from pathlib import Path
    d = tmp_path / 'xml'
    d.mkdir()
    write(d / '001_bad.musicxml', [chord_bar('C', 72)] * 9, [[(0, note.Note(41, quarterLength=4))]] * 9)
    capsys.readouterr()
    monkeypatch.setattr(sys, 'argv', ['find_suspects.py', str(d)])
    FS.main()
    line = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith('001 ')][0]
    assert line.count("'C'") == 8

    monkeypatch.setattr(FS, 'suspects', lambda fn: [dict(chord='Cé', measure=1, bass='F2')])
    calls = []
    orig = Path.write_text

    def spy(self, data, encoding=None, errors=None, newline=None):
        calls.append(encoding)
        return orig(self, data, encoding=encoding, errors=errors, newline=newline)

    monkeypatch.setattr(Path, 'write_text', spy)
    out = tmp_path / 's.json'
    monkeypatch.setattr(sys, 'argv', ['find_suspects.py', str(d), '-o', str(out)])
    FS.main()
    assert calls == ['utf-8']
    expected = '{\n "001": [\n  {\n   "chord": "Cé",\n   "measure": 1,\n   "bass": "F2"\n  }\n ]\n}'
    raw = out.read_bytes()
    assert 'Cé'.encode('utf-8') in raw
    assert raw.decode('utf-8').replace(chr(13) + chr(10), chr(10)) == expected
