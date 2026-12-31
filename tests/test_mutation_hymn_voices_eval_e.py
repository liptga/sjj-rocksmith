"""Mutation step 26: main of tools/hymn_voices_eval.py (command line, defaults, wiring)."""
import pytest

import hymn_voices_eval as HV


def _help(capsys, monkeypatch):
    monkeypatch.setenv('COLUMNS', '300')
    with pytest.raises(SystemExit):
        HV.main(['--help'])
    return ' '.join(capsys.readouterr().out.split())


def test_help_texts(capsys, monkeypatch):
    out = _help(capsys, monkeypatch)
    assert HV.__doc__.split('\n')[0] in out
    for text in ['four-part songs, e.g. 1-151 or 3,17-20', 'settings file (default sjj_config.json)',
                 'MusicXML folder (default: musicxml_<lang> of the current version)',
                 'pickle of the extracted songs (reused when it holds the same songs)',
                 'print the tables of the printed inner voices',
                 'print the recall / precision of the onset rule',
                 'score the generated inner voices (leave-one-out)',
                 'with --score: also search the cost grid (long)']:
        assert text in out
    assert '[songs]' in out  # nargs='?'
    # the texts must stand alone: no marker characters around them, and only the first docstring line is used
    assert 'XX' not in out
    assert HV.__doc__.split('\n')[2].strip() not in out


def test_defaults_and_wiring(monkeypatch, capsys, tmp_path):
    calls = {}

    def load(c):
        calls['cfg'] = c
        return 'CFG'

    def parse_songs(s):
        calls['songs'] = s
        return [1, 2]

    def load_songs(songs, folder, cache):
        calls['load'] = (folder, cache)
        return [{}, {}]

    def score_report(d, jobs, tune):
        calls['score'] = (jobs, tune)
        return 'C'

    monkeypatch.setattr(HV.config, 'default_jobs', lambda: 7)
    monkeypatch.setattr(HV.config, 'load', load)
    monkeypatch.setattr(HV.config, 'gen_dir', lambda cfg: tmp_path / 'gen')
    monkeypatch.setattr(HV.BHE, 'parse_songs', parse_songs)
    monkeypatch.setattr(HV, 'load_songs', load_songs)
    monkeypatch.setattr(HV, 'report', lambda d: 'A')
    monkeypatch.setattr(HV, 'rule_report', lambda d: 'B')
    monkeypatch.setattr(HV, 'score_report', score_report)

    HV.main(['--config', 'x.json', '--cache', 'c.pkl', '--lang', 'E', '--tables', '--rule', '--score'])
    assert capsys.readouterr().out == 'A\nB\nC\n'
    assert calls['cfg'] == 'x.json'
    assert calls['songs'] == '1-151'
    assert calls['load'] == (tmp_path / 'gen' / 'musicxml_E', 'c.pkl')
    assert calls['score'] == (7, False)

    HV.main([])
    assert calls['load'][1] is None
    assert capsys.readouterr().out == '2 songs (add --tables, --rule or --score)\n'
