"""Mutation-killing tests of tools/inner_voices_eval.py: defaults, boundaries, report layout, file names."""
from pathlib import Path
from types import SimpleNamespace

import pytest

import inner_voices_eval as IE
from test_inner_voices_eval import _rows, _stats


def test_max_fret_default_and_pass_through(monkeypatch):
    seen = []
    monkeypatch.setattr(IE.AR, '_voice_lines', lambda song: ({'x': 1}, False))
    monkeypatch.setattr(IE.AR, 'bass_voice_events', lambda lines, max_fret=None: seen.append(max_fret) or ([], 0, 0))
    IE.three_note_events(None)
    IE.three_note_events(None, 7)
    assert seen == [12, 7]

    built = []

    def fake_build(song, max_fret=None):
        built.append(max_fret)
        return SimpleNamespace(info={k: 0 for k in IE.COUNTS}, strums=[], notes=[], templates=[])

    monkeypatch.setattr(IE, 'VARIANTS', (('rhythm_voices_bass', fake_build),))
    three = []
    monkeypatch.setattr(IE, 'three_note_events', lambda song, max_fret=None: three.append(max_fret) or 0)
    IE.song_stats(None)
    IE.song_stats(None, 7)
    assert built == [12, 7]
    assert three == [12, 7]

    got = []
    monkeypatch.setattr(IE, 'song_stats', lambda song, max_fret=None: got.append(max_fret) or {})
    songs = [SimpleNamespace(number=1, is_lead_sheet=False), SimpleNamespace(number=152, is_lead_sheet=True)]
    IE.split(songs)
    IE.split(songs, 7)
    assert got == [12, 12, 7, 7]


def test_pct_of_nothing_is_zero():
    assert IE._pct(5, 0) == 0.0
    assert IE._pct(1, 4) == 25.0


def test_totals_defaults_and_worst_limits():
    rows = _rows()
    t = IE.totals(rows, 'rhythm_voices_simple')
    assert (t['bass_moved'], t['bass_dropped'], t['three_note']) == (0, 0, 0)    # absent counts add nothing
    assert IE.totals([], 'rhythm_voices')['highest_fret'] == 0
    assert IE.worst(rows, 'rhythm_voices_simple', 'bass_moved') == []
    many = [(n, {'v': {'c': n}}) for n in range(1, 9)]
    assert IE.worst(many, 'v', 'c') == [(8, 8), (7, 7), (6, 6), (5, 5), (4, 4)]    # five by default


def _bass_rows(dropped, three):
    stats = {'rhythm_voices_simple': _stats(2, 0, [1, 2]), 'rhythm_voices': _stats(2, 0, [1, 2]),
             'rhythm_voices_bass': _stats(2, 0, [1, 2], bass_moved=0, bass_dropped=dropped, three_note=three)}
    return [(1, stats)]


def test_warning_thresholds_are_exclusive_ratios():
    assert IE.warnings(_bass_rows(1, 100)) == []            # 1 %: a ratio, not a product
    assert IE.warnings(_bass_rows(1, 20)) == []             # exactly 5 %: not above the limit
    assert len(IE.warnings(_bass_rows(2, 20))) == 1
    high = [(1, {k: _stats(20, 0, [13] + [1] * 19) for k in ('rhythm_voices_simple', 'rhythm_voices')}
             | {'rhythm_voices_bass': _bass_rows(0, 0)[0][1]['rhythm_voices_bass']})]
    assert IE.warnings(high) == []                          # exactly 5 % above fret 12
    low = [(1, {k: _stats(100, 0, [13] + [1] * 99) for k in ('rhythm_voices_simple', 'rhythm_voices')}
            | {'rhythm_voices_bass': _bass_rows(0, 0)[0][1]['rhythm_voices_bass']})]
    assert IE.warnings(low) == []                           # 1 %


def test_report_lines_and_separators():
    text = IE.report(_rows())
    lines = text.split('\n')
    assert lines[0].startswith('rhythm_voices_simple: songs 3')
    assert lines[0].endswith('dropped_notes 0')
    assert lines[1].startswith('  positions: ')
    assert 'XX' not in text
    simple, rest = text.split('rhythm_voices: songs')
    voices, bass = rest.split('rhythm_voices_bass: songs')
    assert '  worst events: 1 (2), 2 (2), 3 (2)' in simple
    assert '  worst events: 1 (3), 2 (3), 3 (1)' in voices
    for part in (simple, voices, bass):
        assert '  worst templates: 1 (1), 2 (1), 3 (1)' in part
    assert '  worst dropped_notes: 2 (5), 3 (1)' in voices
    assert '  worst highest_fret: 1 (9), 2 (9), 3 (9)' in bass
    assert '  worst highest_fret: 2 (14), 3 (6), 1 (3)' in voices
    assert '  worst events: 1 (4), 2 (4), 3 (4)' in bass
    assert '  worst bass_moved: 1 (1), 2 (1), 3 (1)' in bass
    assert '\n== ' not in text
    text = IE.group_report([('a', _rows()), ('b', _rows())])
    assert '\n== b (3 songs)\n' in text
    assert text.startswith('== a (3 songs)\n')


def _fake_song(monkeypatch, record=None):
    class Fake:
        def __init__(self, path, report=None):
            self.path, self.report = path, report
            self.number = int(path.name[:3])
            self.is_lead_sheet = self.number > 151
            if record is not None:
                record.append(self)

    monkeypatch.setattr(IE, 'SongScore', Fake)


def test_load_songs_reads_the_named_reports(tmp_path, monkeypatch):
    reads = []
    real = Path.read_text
    monkeypatch.setattr(Path, 'read_text',
                        lambda self, encoding=None, **kw: reads.append(encoding) or real(self, encoding=encoding))
    _fake_song(monkeypatch)
    folder = tmp_path / 'musicxml_musicxml_musicxml_H'
    sibling = tmp_path / 'musicxml_lead_musicxml_musicxml_H'      # only the first 'musicxml_' is replaced
    for d in (folder, sibling):
        d.mkdir()
    (folder / '001_A.musicxml').write_text('', encoding='utf-8')
    (sibling / '152_B.musicxml').write_text('', encoding='utf-8')
    (folder / 'report.json').write_text('[{"number": 1, "title": "One"}]', encoding='utf-8')
    (sibling / 'report_lead.json').write_text('[{"number": 152, "title": "Lead"}]', encoding='utf-8')
    (sibling / 'report.json').write_text('[{"number": 152, "title": "Wrong"}]', encoding='utf-8')
    songs = IE.load_songs(folder)
    assert [(s.number, s.report['title']) for s in songs] == [(1, 'One'), (152, 'Lead')]
    assert reads == ['utf-8', 'utf-8']
    songs = IE.load_songs(folder, lead_sheets=False)
    assert [(s.number, s.report['title']) for s in songs] == [(1, 'One')]
    (folder / 'report.json').unlink()
    assert [s.report for s in IE.load_songs(folder, lead_sheets=False)] == [None]    # no report file: no data
    # a lead sheet in the folder itself is skipped without lead_sheets, and no sibling is read then
    (folder / '153_C.musicxml').write_text('', encoding='utf-8')
    assert [s.number for s in IE.load_songs(folder, lead_sheets=False)] == [1]
    assert [s.number for s in IE.load_songs(tmp_path / 'other', lead_sheets=True)] == []

    # the sibling is read only with lead_sheets and a musicxml_<lang> folder name
    (sibling / '002_D.musicxml').write_text('', encoding='utf-8')
    assert [s.number for s in IE.load_songs(folder, lead_sheets=False)] == [1]
    plain = tmp_path / 'plain'
    plain.mkdir()
    (plain / '003_E.musicxml').write_text('', encoding='utf-8')
    assert [s.number for s in IE.load_songs(plain)] == [3]


def test_main_command_line(tmp_path, monkeypatch, capsys):
    """The option defaults and types, the help texts, the config handed on and the folder name main builds."""
    calls = {}
    monkeypatch.setattr(IE.config, 'load', lambda path=None: calls.update(config=path) or {'cfg': 1})
    monkeypatch.setattr(IE.config, 'gen_dir', lambda cfg: tmp_path)
    monkeypatch.setattr(IE, 'load_songs', lambda folder, lead=True: calls.update(folder=folder, lead=lead) or [])
    monkeypatch.setattr(IE, 'split', lambda songs, max_fret=12: calls.update(max_fret=max_fret) or [])
    IE.main(['--config', 'my.json'])
    assert calls == {'config': 'my.json', 'folder': tmp_path / 'musicxml_H', 'lead': True, 'max_fret': 12}
    assert calls['folder'].name == 'musicxml_H'
    calls.clear()
    IE.main(['--max-fret', '10', '--four-part-only'])
    assert calls['max_fret'] == 10
    assert type(calls['max_fret']) is int
    assert calls['lead'] is False
    capsys.readouterr()
    monkeypatch.setenv('COLUMNS', '300')
    with pytest.raises(SystemExit):
        IE.main(['--help'])
    out = capsys.readouterr().out
    assert IE.__doc__.split('\n')[0] in out
    assert IE.__doc__.split('\n')[1] not in out
    for text in ('MusicXML folder (default: musicxml_H of the generated directory)',
                 'settings file (default sjj_config.json)', 'leave the lead sheets out'):
        assert any(line.endswith(' ' + text) for line in out.splitlines()), text   # whole text, no padding
