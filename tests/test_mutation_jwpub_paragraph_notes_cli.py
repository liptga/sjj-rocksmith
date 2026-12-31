"""main() of jwpub_paragraph_notes: argument definitions, song selection, output folder, serial / parallel run."""
import argparse
from types import SimpleNamespace

import pytest

import jwpub_paragraph_notes as JPN

_REAL_AP = argparse.ArgumentParser


class _SpyAP(_REAL_AP):
    made = []

    def __init__(self, *args, **kw):
        self.added = []
        super().__init__(*args, **kw)
        self.init = (args, kw)
        self.added.clear()
        _SpyAP.made.append(self)

    def add_argument(self, *args, **kw):
        self.added.append((args, kw))
        return super().add_argument(*args, **kw)


class _FakeEx:
    inits = []
    maps = []

    def __init__(self, *args, **kw):
        _FakeEx.inits.append((args, kw))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def map(self, *args, **kw):
        _FakeEx.maps.append((args, kw))
        fn, tasks = args
        return [fn(t) for t in tasks]


class _NoEx:
    def __init__(self, *a, **k):
        raise AssertionError('no process pool expected')


def _run(monkeypatch, argv, ex=_NoEx):
    calls = []

    def fake_write(t):
        calls.append(t)
        return t[0], f'T{t[0]}', t[0] + 1, f'path{t[0]}'
    monkeypatch.setattr(JPN, '_write_one', fake_write)
    monkeypatch.setattr(JPN, 'ProcessPoolExecutor', ex)
    monkeypatch.setattr(JPN.sys, 'argv', ['jwpub_paragraph_notes.py'] + argv)
    JPN.main()
    return calls


def test_argument_definitions_are_exact(monkeypatch):
    monkeypatch.setattr(_SpyAP, 'made', [])
    monkeypatch.setattr(JPN, 'argparse', SimpleNamespace(
        ArgumentParser=_SpyAP, RawDescriptionHelpFormatter=argparse.RawDescriptionHelpFormatter))
    _run(monkeypatch, ['3', '--jobs', '1', '--data', 'nonexistent_dir_for_test', '--rs-root', 'r'])
    ap = _SpyAP.made[0]
    args, kw = ap.init
    assert args == ()
    assert kw == {'description': JPN.__doc__, 'formatter_class': argparse.RawDescriptionHelpFormatter}
    added = {a[0]: k for a, k in ap.added}
    assert added['songs'] == {'nargs': '*'}
    assert added['--all'] == {'action': 'store_true', 'help': 'all songs 1-164'}
    assert added['--lang'] == {'default': 'H'}
    assert added['--data'] == {'default': 'data', 'help': 'downloads root (recordings, jwpub files)'}
    assert added['--gen'] == {
        'default': None,
        'help': 'generated-files root the MusicXML lives under (default <data>/V<version>, see sjjrs.config.gen_dir)'}
    assert added['--out'] == {
        'default': None, 'help': 'flat output folder, default <data>/mp3 (ignored with --rs-root)'}
    assert added['--rs-root'] == {
        'default': None,
        'help': "write into <rs-root>/<NNN>/<NNN>_paragraph_notes.json instead, matching an existing "
                "per-song output tree (e.g. data/rs_v6/H) so write_index()'s index.html can link to it"}
    assert added['--jobs'] == {'type': int, 'default': JPN.config.default_jobs()}


def test_defaults_and_all_flag(monkeypatch, tmp_path):
    monkeypatch.setattr(JPN.config, 'default_jobs', lambda: 1)
    data = tmp_path / 'deep' / 'data'
    calls = _run(monkeypatch, ['--all', '--data', str(data)])
    assert [t[0] for t in calls] == list(range(1, 165))         # the score songs and the lead sheets 152-164
    assert calls[0] == (1, 'H', str(data), str(data / 'mp3'), None, None)
    assert (data / 'mp3').is_dir()


def test_songs_out_and_existing_folder(monkeypatch, tmp_path):
    out = tmp_path / 'o'
    out.mkdir()
    calls = _run(monkeypatch, ['2-3', '7', '--jobs', '1', '--lang', 'E', '--out', str(out), '--gen', 'G',
                               '--data', 'D'])
    assert calls == [(n, 'E', 'D', str(out), None, 'G') for n in (2, 3, 7)]
    assert not (tmp_path / 'D').exists()


def test_rs_root_does_not_create_the_flat_folder(monkeypatch, tmp_path):
    data = tmp_path / 'data'
    calls = _run(monkeypatch, ['5', '--jobs', '1', '--data', str(data), '--rs-root', 'RS'])
    assert calls == [(5, 'H', str(data), str(data / 'mp3'), 'RS', None)]
    assert not data.exists()


def test_no_songs_is_a_usage_error(monkeypatch, capsys):
    with pytest.raises(SystemExit) as e:
        _run(monkeypatch, ['--jobs', '1'])
    assert e.value.code == 2
    assert capsys.readouterr().err.strip().endswith(': error: give song numbers or --all')


def test_serial_run_prints_and_uses_no_pool(monkeypatch, tmp_path, capsys):
    _run(monkeypatch, ['4', '--jobs', '1', '--out', str(tmp_path)])
    assert capsys.readouterr().out == '004 T4: 5 lines -> path4\n'


def test_parallel_run_uses_pool_with_jobs(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(_FakeEx, 'inits', [])
    monkeypatch.setattr(_FakeEx, 'maps', [])
    calls = _run(monkeypatch, ['4', '5', '--jobs', '2', '--out', str(tmp_path)], ex=_FakeEx)
    assert _FakeEx.inits == [((2,), {})]
    assert len(_FakeEx.maps) == 1
    (fn, tasks), kw = _FakeEx.maps[0]
    assert kw == {}
    assert tasks == calls
    assert capsys.readouterr().out == '004 T4: 5 lines -> path4\n005 T5: 6 lines -> path5\n'
