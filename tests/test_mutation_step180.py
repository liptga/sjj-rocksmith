"""Mutation step 180: download_mp3 (fetch_index, md5), make_release.main, sjjrs.taps.mapped_taps, sjjrs.mp3hash."""
import hashlib
import io
import json
import sys
from fractions import Fraction
from pathlib import Path

import pytest

import download_mp3 as D
import make_release as MR
from sjjrs import filehash
from sjjrs import mp3hash as H
from sjjrs import taps as T


# ---- download_mp3.fetch_index ------------------------------------------------------------------------------------

def test_fetch_index_requests_the_formatted_url_with_user_agent_and_60s_timeout(monkeypatch):
    seen = {}

    class Req:
        def __init__(self, url, headers=None):
            seen['url'], seen['headers'] = url, headers

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout=None):
        seen['req'], seen['timeout'] = req, timeout
        return Resp(json.dumps({'files': {'H': {'MP3': []}}}).encode())

    monkeypatch.setattr(D.urllib.request, 'Request', Req)
    monkeypatch.setattr(D.urllib.request, 'urlopen', urlopen)
    assert D.fetch_index('H', api='http://x/{lang}/y') == {}
    assert seen['url'] == 'http://x/H/y'
    assert seen['headers'] is D.jwpub_align.UA == D.UA      # the request is made by jwpub_align.fetch_media_json
    assert seen['timeout'] == 60


# ---- chunked hashing (download_mp3.md5, mp3hash.sha256) -----------------------------------------------------------

class FakeFile:
    def __init__(self, sizes, data):
        self.sizes, self.data, self.pos = sizes, data, 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        self.sizes.append(n)
        if n is None or n < 0:
            n = len(self.data)
        chunk = self.data[self.pos:self.pos + n]
        self.pos += len(chunk)
        return chunk


@pytest.mark.parametrize('mod,fn,algo', [(D, 'md5', hashlib.md5), (H, 'sha256', hashlib.sha256)])
def test_hashes_read_one_mebibyte_chunks(monkeypatch, mod, fn, algo):
    data = b'ab' * (1 << 20) + b'tail'          # 2 MiB + 4 bytes: three reads of data, one empty
    sizes = []
    where = filehash if mod is H else mod               # mp3hash.sha256 is filehash.sha256: `open` is looked up there
    monkeypatch.setattr(where, 'open', lambda p, m='r': FakeFile(sizes, data), raising=False)
    assert getattr(mod, fn)('whatever') == algo(data).hexdigest()
    assert sizes == [1 << 20] * 4


# ---- mp3hash read/write ---------------------------------------------------------------------------------------------

def test_hash_file_is_utf8_with_lf_and_read_back_as_utf8(tmp_path, monkeypatch):
    mp3 = tmp_path / 'sjjm_H_001é.mp3'
    mp3.write_bytes(b'abc')
    calls = []
    orig_write, orig_read = Path.write_text, Path.read_text

    def write_text(self, data, encoding=None, errors=None, newline=None):
        calls.append(('w', encoding, newline))
        return orig_write(self, data, encoding=encoding, errors=errors, newline=newline)

    def read_text(self, encoding=None, errors=None):
        calls.append(('r', encoding))
        return orig_read(self, encoding=encoding, errors=errors)

    monkeypatch.setattr(Path, 'write_text', write_text)
    monkeypatch.setattr(Path, 'read_text', read_text)
    digest = H.write_hash(mp3)
    assert H.read_hash(mp3) == digest
    assert ('w', 'utf-8', '\n') in calls
    assert ('r', 'utf-8') in calls
    assert H.hash_path(mp3).read_bytes() == f'{digest}  {mp3.name}\n'.encode('utf-8')


# ---- make_release.main ----------------------------------------------------------------------------------------------

def test_main_help_shows_module_doc_verbatim_and_no_git_help(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '300')
    with pytest.raises(SystemExit):
        MR.main(['--help'])
    out = capsys.readouterr().out
    doc_lines = [l.strip() for l in MR.__doc__.strip().splitlines() if l.strip()]
    assert doc_lines[0] in out
    assert any(l.startswith('  ') or '\n' + l in out for l in doc_lines[1:])
    # RawDescriptionHelpFormatter keeps the doc's line breaks (no re-wrapping into one paragraph)
    assert MR.__doc__.strip().splitlines()[0] + '\n' in out
    help_line = next(l for l in out.splitlines() if l.lstrip().startswith('--no-git'))
    assert help_line.split('  ')[-1].strip() == 'only build the zip: no checks, no commit, no tag'


def _prepare_main(monkeypatch, tmp_path, size, git_calls):
    monkeypatch.setattr(MR, 'ROOT', tmp_path)
    monkeypatch.setattr(MR.config, 'version', lambda: '9.9.9')
    monkeypatch.setattr(MR, 'check_releasable', lambda v, o: None)
    monkeypatch.setattr(MR, 'tracked', lambda: ['a.txt'])
    seen = {}

    def release_files(tracked, reader):
        seen['reader'] = reader
        return ['a.txt']

    def write_zip(out, files, version, pages):
        seen['pages'] = pages
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, 'wb') as f:
            f.truncate(size)

    monkeypatch.setattr(MR, 'release_files', release_files)
    monkeypatch.setattr(MR, 'write_zip', write_zip)
    monkeypatch.setattr(MR, 'git', lambda *a, **k: git_calls.append(a))
    return seen


def test_main_reads_with_utf8_prints_megabytes_and_commits_quiet_and_tags_annotated(monkeypatch, tmp_path, capsys):
    calls = []
    seen = _prepare_main(monkeypatch, tmp_path, 1_250_001, calls)
    (tmp_path / 'a.txt').write_bytes('árvíztűrő'.encode('utf-8'))
    reads = []
    orig = Path.read_text
    monkeypatch.setattr(Path, 'read_text', lambda self, encoding=None, **k: (reads.append(encoding),
                                                                              orig(self, encoding=encoding, **k))[1])
    assert MR.main([]) == 0
    assert seen['reader']('a.txt') == 'árvíztűrő'
    assert reads == ['utf-8']
    out = capsys.readouterr().out
    assert out.splitlines()[0] == 'dist/sjj-rocksmith-9.9.9.zip: 1 files (0 generated HTML pages), 1.3 MB'
    assert seen['pages'] == {}
    assert calls == [('add', 'dist/sjj-rocksmith-9.9.9.zip'),
                     ('commit', '-q', '-m', 'Release 9.9.9'),
                     ('tag', '-a', 'v9.9.9', '-m', 'Release 9.9.9')]


def test_main_no_git_only_builds_the_zip(monkeypatch, tmp_path, capsys):
    calls = []
    _prepare_main(monkeypatch, tmp_path, 3_000_000, calls)
    assert MR.main(['--no-git']) == 0
    assert calls == []
    assert '3.0 MB' in capsys.readouterr().out


# ---- taps.mapped_taps ----------------------------------------------------------------------------------------------

def _line(qs, pid=1):
    return {'mepsParagraphId': pid, 'verse': 1, 'jwpub_text': 't', 'marker_start_s': 0.0,
            'notes': [{'q': q, 'pitches': [60], 'text': f'n{i}'} for i, q in enumerate(qs)]}


def test_mapped_taps_sets_onsets_returns_ulines_and_converts_to_float():
    ref_pn = {'lines': [_line([Fraction(0), Fraction(1), Fraction(2)])]}
    ref = T.Taps([Fraction(10), Fraction(11), Fraction(12)], [Fraction(10), Fraction(11), Fraction(12)], [],
                 T.onset_lines(ref_pn['lines']))
    pn = {'lines': [_line([Fraction(0), Fraction(1, 2), Fraction(2)])]}
    got = T.mapped_taps(pn, ref)
    assert got.mapped is True
    assert got.taps == [10.0, 10.5, 12.0]
    assert got.raw == [10.0, 10.5, 12.0]
    assert all(isinstance(t, float) for t in got.taps + got.raw)
    assert got.ulines is not None
    assert len(got.ulines) == 1
    assert pn['lines'][0]['onsets'] is got.ulines[0]['notes']
