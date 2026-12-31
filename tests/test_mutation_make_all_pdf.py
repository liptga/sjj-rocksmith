"""Mutation-testing step 120: exact requests, messages and commands of make_all download/step_pdf/step_jwpub/step_extract."""
import io
from pathlib import Path
from types import SimpleNamespace

import pytest

import make_all as MA


class FakeResp(io.BytesIO):
    def __init__(self, body, part):
        super().__init__(body)
        self.part = part

    def read(self, n=-1):
        assert n == 1 << 20
        assert self.part is None or self.part.exists()  # written to the .part file first
        return super().read(n)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_download_request_and_chunks(monkeypatch, tmp_path):
    dst = tmp_path / 'x.pdf'
    seen = {}

    def fake_urlopen(req, **kw):
        seen['req'], seen['kw'] = req, kw
        return FakeResp(b'%PDF-1.7 body', tmp_path / 'x.part')
    monkeypatch.setattr(MA.urllib.request, 'urlopen', fake_urlopen)
    MA.download('http://h/x.pdf', dst)
    assert seen['req'].full_url == 'http://h/x.pdf'
    assert seen['req'].get_header('User-agent') == MA.UA['User-Agent']
    assert seen['kw'] == {'timeout': 120}
    assert dst.read_bytes() == b'%PDF-1.7 body'
    assert not (tmp_path / 'x.part').exists()


def test_download_not_a_pdf(monkeypatch, tmp_path):
    monkeypatch.setattr(MA.urllib.request, 'urlopen', lambda req, **kw: FakeResp(b'<html>', None))
    with pytest.raises(IOError) as ei:
        MA.download('http://h/x', tmp_path / 'x.pdf')
    assert str(ei.value) == 'the answer is not a PDF'
    assert not (tmp_path / 'x.part').exists()


def _cfg():
    return {'scores': {'A': {'url': 'http://a', 'file': 'a.pdf', 'source_page': 'sp'},
                       'B': {'url': 'http://b', 'file': 'b.pdf', 'source_page': 'sp'}}}


def test_step_pdf_threshold_skip_and_size_message(monkeypatch, tmp_path, capsys):
    data = tmp_path / 'data'
    monkeypatch.setattr(MA.config, 'data_dir', lambda cfg: data)
    got = []

    def fake_dl(url, dst):
        got.append(url)
        dst.write_bytes(b'x' * 1_550_000)
    monkeypatch.setattr(MA, 'download', fake_dl)
    cfg = _cfg()
    data.mkdir()
    (data / 'a.pdf').write_bytes(b'x' * 100_001)  # just above the limit: kept
    MA.step_pdf(cfg, {'langs': ['A', 'B'], 'force': False})
    assert got == ['http://b']  # A skipped with `continue`, B still handled
    out = capsys.readouterr().out
    assert '  A: a.pdf is there' in out
    assert '  B: downloading http://b' in out
    assert '  B: 1.6 MB saved' in out
    # exactly 100000 bytes: downloaded again
    (data / 'a.pdf').write_bytes(b'x' * 100_000)
    got.clear()
    MA.step_pdf(cfg, {'langs': ['A'], 'force': False})
    assert got == ['http://a']


def test_step_pdf_creates_missing_parents(monkeypatch, tmp_path):
    data = tmp_path / 'p' / 'q'
    monkeypatch.setattr(MA.config, 'data_dir', lambda cfg: data)
    MA.step_pdf(_cfg(), {'langs': [], 'force': False})
    assert data.is_dir()


def test_step_jwpub_args_and_message(monkeypatch, tmp_path):
    data = tmp_path / 'd'
    monkeypatch.setattr(MA.config, 'data_dir', lambda cfg: data)
    calls = []
    jw = {'dir': 'jw', 'file_pattern': 'f_{lang}.jwpub', 'A': {'source_page': 'SRC'}}
    cfg = {'jwpub': jw}

    def ok(j, lang, d, force=False):
        calls.append((j, lang, d))
        return Path('f.jwpub')
    monkeypatch.setattr(MA.jwpub_align, 'download_jwpub_for', ok)
    MA.step_jwpub(cfg, {'langs': ['A']})
    assert calls == [(jw, 'A', data)]

    def bad(j, lang, d, force=False):
        raise RuntimeError('boom')
    monkeypatch.setattr(MA.jwpub_align, 'download_jwpub_for', bad)
    with pytest.raises(MA.Stop) as ei:
        MA.step_jwpub(cfg, {'langs': ['A']})
    assert str(ei.value).endswith('or put the file into ' + str(data / 'jw' / 'f_A.jwpub') + ' by hand.')


def test_step_extract_command_and_skip(monkeypatch, tmp_path, capsys):
    data, gen = tmp_path / 'data', tmp_path / 'gen'
    monkeypatch.setattr(MA.config, 'data_dir', lambda cfg: data)
    monkeypatch.setattr(MA.config, 'gen_dir', lambda cfg: gen)
    cfg = {'scores': {'A': {'file': 'a.pdf'}, 'B': {'file': 'b.pdf'}}}
    (gen / 'musicxml_A').mkdir(parents=True)
    (gen / 'musicxml_A' / '1.musicxml').write_text('x')
    cmds = []

    def fake_run(cmd, **kw):
        cmds.append(cmd)
        (gen / 'musicxml_B').mkdir(exist_ok=True)
        (gen / 'musicxml_B' / '1.musicxml').write_text('x')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(MA, 'run', fake_run)
    # A is complete (skipped, B still handled); B's folder does not exist yet (counts 0, not 1)
    MA.step_extract(cfg, {'langs': ['A', 'B'], 'total': 1, 'force': False})
    assert cmds == [[MA.sys.executable, MA.HERE / 'sjj_extract.py', data / 'b.pdf', '-o', gen / 'musicxml_B']]
    assert '  A: 1 MusicXML files are there' in capsys.readouterr().out
