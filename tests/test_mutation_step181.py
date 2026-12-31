"""Mutation step 181: download_mp3.main (argument parser, request details, output lines, manifest)."""
import hashlib
import io
import json
import os
import re
import sys
from pathlib import Path

import pytest

import download_mp3 as D

BODY = b'x' * 1_450_001                      # > 1 MiB (several reads); 1.450001 MB rounds to 1.5, /1000001 to 1.4
CHUNK = 1 << 20


class Resp(io.BytesIO):
    def __init__(self, data, log, check=None):
        super().__init__(data)
        self.log, self.check = log, check

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        self.log['reads'].append(n)
        if self.check:
            self.check()
        return super().read(n)


@pytest.fixture
def env(monkeypatch, tmp_path):
    out = tmp_path / 'data' / 'mp3'
    log = {'reads': [], 'reqs': [], 'sleeps': [], 'prints': [], 'writes': [], 'partdir': []}
    api = {'files': {'H': {'MP3': [
        {'title': 'Énekeljünk', 'filesize': len(BODY),
         'file': {'url': 'https://cdn.example/x1/sjjm_H_001.mp3', 'checksum': hashlib.md5(BODY).hexdigest()}},
        {'title': 'Second', 'filesize': len(BODY),
         'file': {'url': 'https://cdn.example/x2/sjjm_H_002.mp3', 'checksum': hashlib.md5(BODY).hexdigest()}},
        {'title': 'Third', 'filesize': len(BODY),
         'file': {'url': 'https://cdn.example/x3/sjjm_H_003.mp3', 'checksum': hashlib.md5(BODY).hexdigest()}},
    ]}}}

    def urlopen(req, timeout=None):
        log['reqs'].append((req.full_url, timeout, req.get_header('User-agent')))
        if 'GETPUBMEDIALINKS' in req.full_url:
            return Resp(json.dumps(api).encode(), log)
        return Resp(BODY, log, lambda: log['partdir'].append(sorted(os.listdir(log['watch']))))

    monkeypatch.setattr(D.urllib.request, 'urlopen', urlopen)
    monkeypatch.setattr(D.time, 'sleep', lambda s: log['sleeps'].append(s))
    cfg = {'data_dir': str(tmp_path / 'data'),
           'recordings': {'dir': 'mp3', 'language': 'H', 'songs': 3, 'file_pattern': 'sjjm_{lang}_{n:03d}.mp3',
                          'api': 'https://api.example/GETPUBMEDIALINKS?lang={lang}', 'source_page': 'https://page'}}
    monkeypatch.setattr(D.config, 'load', lambda: cfg)
    real_print = print

    def fake_print(*a, **kw):
        log['prints'].append((a, kw))
        real_print(*a, **kw)
    monkeypatch.setattr(D, 'print', fake_print, raising=False)
    real_write = Path.write_text

    def write_text(self, data, *a, **kw):
        log['writes'].append((self.name, kw))
        return real_write(self, data, *a, **kw)
    monkeypatch.setattr(Path, 'write_text', write_text)
    log['out'] = log['watch'] = out
    return log


def run(monkeypatch, *args):
    monkeypatch.setattr(sys, 'argv', ['download_mp3.py', *args])
    return D.main()


def test_help_text(env, monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '300')
    with pytest.raises(SystemExit):
        run(monkeypatch, '-h')
    out = capsys.readouterr().out
    assert 'Download the song recordings' in out                              # description given
    assert '    python tools/download_mp3.py                      # songs 1-164 into data/mp3' in out   # raw format
    assert '[-o OUT]' in out
    for text in ('song numbers or ranges (default: 1-164)', 'language code of the recordings (all are identical)',
                 'highest song number of the default selection', 'print the list only'):
        assert re.search(r'(?<=\s)' + re.escape(text) + r'(?=\n)', out), text      # whole help, no XX wrapping


def test_options_and_request_details(env, monkeypatch, capsys):
    out = env['out'].parent / 'other'
    env['watch'] = out
    assert run(monkeypatch, '-o', str(out), '--max-song', '2') == 0
    assert sorted(n for n in os.listdir(out) if n.endswith(('.json', '.mp3'))) == [
        'manifest.json', 'sjjm_H_001.mp3', 'sjjm_H_002.mp3']   # int max-song, -o
    reqs = env['reqs']
    assert reqs[0][0].startswith('https://api.example/')
    assert reqs[0][1] == 60
    media = [r for r in reqs if 'GETPUBMEDIALINKS' not in r[0]]
    assert [r[0] for r in media] == ['https://cdn.example/x1/sjjm_H_001.mp3', 'https://cdn.example/x2/sjjm_H_002.mp3']
    assert all(r[1] == 120 and r[2] == D.UA['User-Agent'] for r in media)
    chunks = [n for n in env['reads'] if n != -1]                                      # -1: the json.load of the index
    assert chunks
    assert set(chunks) == {CHUNK}
    assert len(chunks) == 2 * 3
    assert env['sleeps'] == [0.3, 0.3]
    assert any('sjjm_H_001.part' in names for names in env['partdir'])                 # exact '.part' name
    assert not any('sjjm_H_001.PART' in names for names in env['partdir'])
    text = capsys.readouterr().out
    assert '  1 downloaded 1.5 MB  Énekeljünk\n' in text
    dl = [p for p in env['prints'] if p[0] and 'downloaded' in str(p[0][0])]
    assert len(dl) == 2
    assert all(kw == {'flush': True} for _, kw in dl)
    assert 'done: 2 of 2 songs, failed: none' in text


def test_only_the_requested_songs_are_taken(env, monkeypatch):
    run(monkeypatch, '2')
    assert sorted(n for n in os.listdir(env['out']) if n.endswith(('.json', '.mp3'))) == ['manifest.json', 'sjjm_H_002.mp3']


def test_list_line_format(env, monkeypatch, capsys):
    run(monkeypatch, '--list', '1')
    assert capsys.readouterr().out == '  1    1.5 MB  Énekeljünk  https://cdn.example/x1/sjjm_H_001.mp3\n'


def test_failed_count_and_manifest_format(env, monkeypatch, capsys):
    orig = D.urllib.request.urlopen

    def urlopen(req, timeout=None):
        if 'x2/' in req.full_url:
            raise OSError('reset')
        return orig(req, timeout=timeout)
    monkeypatch.setattr(D.urllib.request, 'urlopen', urlopen)
    assert run(monkeypatch) == 1
    assert 'done: 2 of 3 songs, failed: [2]' in capsys.readouterr().out
    assert [kw for name, kw in env['writes'] if name == 'manifest.json'] == [{'encoding': 'utf-8'}]
    text = (env['out'] / 'manifest.json').read_text(encoding='utf-8')
    assert text.startswith('{\n "1": {\n  "title": "Énekeljünk",')
