"""Mutation step 140: main of leadsheet_pdf_check."""
from pathlib import Path

import pytest

import leadsheet_pdf_check as C


@pytest.fixture
def env(monkeypatch):
    calls = {}

    def load(p):
        calls['load'] = p
        return 'CFG'

    def data_dir(cfg):
        calls['data_cfg'] = cfg
        return Path('DATA')

    def gen_dir(cfg):
        calls['gen_cfg'] = cfg
        return Path('GEN')

    def dl(*args):
        calls['download'] = args
        return ['f1.pdf']

    def chk(*args):
        calls['check'] = args
        return calls.get('result', {})

    monkeypatch.setattr(C.config, 'load', load)
    monkeypatch.setattr(C.config, 'data_dir', data_dir)
    monkeypatch.setattr(C.config, 'gen_dir', gen_dir)
    monkeypatch.setattr(C, 'download', dl)
    monkeypatch.setattr(C, 'check', chk)
    return calls


def test_main_defaults(env, capsys):
    assert C.main([]) == 0
    assert env['load'] is None
    assert env['data_cfg'] == 'CFG'
    assert env['gen_cfg'] == 'CFG'
    songs = list(C.config.LEAD_SHEETS)
    assert env['download'] == (Path('DATA'), songs, ['H', 'E', 'X'])
    assert env['check'] == (Path('DATA'), Path('GEN'), ['H', 'E', 'X'], songs)
    assert capsys.readouterr().out == 'downloaded f1.pdf\n'


def test_main_options(env, capsys):
    assert C.main(['--lang', 'E', 'X', '--songs', '153', '154', '--gen', 'G2', '--config', 'c.json']) == 0
    assert env['load'] == 'c.json'
    assert env['download'] == (Path('DATA'), [153, 154], ['E', 'X'])
    assert env['check'] == (Path('DATA'), Path('G2'), ['E', 'X'], [153, 154])
    env.pop('download')
    C.main(['--no-download'])
    assert 'download' not in env
    assert capsys.readouterr().out.count('downloaded') == 1


def test_main_report(env, capsys):
    env['result'] = {(154, 'H'): ['bad one', 'bad two'], (153, 'E'): []}
    assert C.main(['--no-download']) == 1
    assert capsys.readouterr().out == '153 E: ok\n154 H: \n    bad one\n    bad two\n'


def test_main_help(env, capsys):
    with pytest.raises(SystemExit):
        C.main(['--help'])
    out = ' '.join(capsys.readouterr().out.split())
    assert ' '.join(C.__doc__.split('\n\n')[0].split()) in out
    assert 'check only the PDFs already in data/leadsheet_pdf' in out
    assert 'folder holding musicxml_lead_<lang>/ (default: data/V<version>)' in out
    assert 'XX' not in out                                          # help texts are not decorated
    assert 'The chord symbols' not in out                           # only the first paragraph is the description
