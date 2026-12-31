"""Mutation-killing tests for sjjrs.sourcecache (exact sidecar name, bytes written, encodings, mkdir parents)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
from sjjrs import mp3hash, sourcecache  # noqa: E402


def _fake_hash(monkeypatch):
    monkeypatch.setattr(mp3hash, 'sha256', lambda p: 'h-' + Path(p).name)


def test_sidecar_name():
    assert sourcecache._sidecar(Path('a') / 'x.json').name == 'x.json.sources.json'


def test_write_exact_bytes_and_nested_dir(tmp_path, monkeypatch):
    _fake_hash(monkeypatch)
    target = tmp_path / 'a' / 'b' / 'c.json'
    sourcecache.write(target, {'z': 'é', 'a': 1}, {'t': 'x/two', 'a': 'x/one'})
    assert target.read_bytes() == '{"a": 1, "z": "é"}'.encode('utf-8')
    side = target.parent / 'c.json.sources.json'
    assert side.read_bytes() == b'{"a": "h-one", "t": "h-two"}'


def test_encodings_passed(tmp_path, monkeypatch):
    _fake_hash(monkeypatch)
    calls = []
    orig_w, orig_r = Path.write_text, Path.read_text

    def w(self, data, *a, **kw):
        calls.append(kw.get('encoding'))
        return orig_w(self, data, *a, **kw)

    def r(self, *a, **kw):
        calls.append(kw.get('encoding'))
        return orig_r(self, *a, **kw)

    monkeypatch.setattr(Path, 'write_text', w)
    monkeypatch.setattr(Path, 'read_text', r)
    target = tmp_path / 'c.json'
    sourcecache.write(target, {}, {'a': 'p'})
    assert calls == ['utf-8', 'utf-8']
    calls.clear()
    assert sourcecache.fresh(target, {'a': 'p'})
    assert calls == ['utf-8']


def test_fresh_needs_both_files(tmp_path, monkeypatch):
    _fake_hash(monkeypatch)
    target = tmp_path / 'c.json'
    sourcecache.write(target, {}, {'a': 'p'})
    assert sourcecache.fresh(target, {'a': 'p'})
    target.unlink()  # sidecar only
    assert not sourcecache.fresh(target, {'a': 'p'})
    target.write_text('{}')
    (tmp_path / 'c.json.sources.json').unlink()  # data only
    assert not sourcecache.fresh(target, {'a': 'p'})
