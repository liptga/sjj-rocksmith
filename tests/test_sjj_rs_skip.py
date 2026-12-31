"""process_song skips a song whose inputs (taps, MusicXML, recording, jwpub, code, options) did not change."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import sjj_rs  # noqa: E402
from sjjrs import arrange as AR  # noqa: E402
from test_mutation_sjj_rs_process import _Env, _marks  # noqa: E402


def _setup(monkeypatch, tmp_path):
    _Env(monkeypatch, tmp_path)
    d = tmp_path / 'd'
    _marks(d)
    xml = tmp_path / 'g' / '005_x.musicxml'
    xml.parent.mkdir()
    xml.write_text('<a/>', encoding='utf-8')
    monkeypatch.setattr(sjj_rs, 'locate_song', lambda *a: (xml, 'REPORT'))
    monkeypatch.setattr(sjj_rs.taphash, 'sha256', lambda p: Path(p).read_text(encoding='utf-8'))
    monkeypatch.setattr(sjj_rs, '_CODE_HASH', 'CODE1')
    return d, xml


def _run(d, tmp_path, **kw):
    kw.setdefault('audio', False)
    kw.setdefault('check_audio', False)
    return sjj_rs.process_song(5, 'H', d, tmp_path / 'o', gen=tmp_path / 'g', **kw)


def _regenerates(monkeypatch, d, tmp_path, **kw):
    calls = []
    orig = AR.build_lead
    monkeypatch.setattr(AR, 'build_lead', lambda s: calls.append(1) or orig(s))
    rep = _run(d, tmp_path, **kw)
    monkeypatch.setattr(AR, 'build_lead', orig)
    return bool(calls) and not rep.get('skipped')


def test_unchanged_inputs_skip_without_writing_flag(monkeypatch, tmp_path):
    d, xml = _setup(monkeypatch, tmp_path)
    first = _run(d, tmp_path)
    assert set(first['inputs']) >= {'taps', 'musicxml', 'code', 'audio', 'check_audio'}

    def boom(s):
        raise AssertionError('regenerated')
    monkeypatch.setattr(AR, 'build_lead', boom)
    again = _run(d, tmp_path)
    assert again['skipped'] is True
    assert again['inputs'] == first['inputs']
    stored = json.loads((tmp_path / 'o' / 'H' / '005' / '005_report.json').read_text(encoding='utf-8'))
    assert 'skipped' not in stored


def test_changed_inputs_regenerate(monkeypatch, tmp_path):
    d, xml = _setup(monkeypatch, tmp_path)
    _run(d, tmp_path)
    xml.write_text('<b/>', encoding='utf-8')
    assert _regenerates(monkeypatch, d, tmp_path)
    next((d / 'mp3').glob('*_marks.txt')).write_text('y', encoding='utf-8')
    assert _regenerates(monkeypatch, d, tmp_path)
    monkeypatch.setattr(sjj_rs, '_CODE_HASH', 'CODE2')
    assert _regenerates(monkeypatch, d, tmp_path)


def test_force_option_change_and_missing_output_regenerate(monkeypatch, tmp_path):
    d, xml = _setup(monkeypatch, tmp_path)
    _run(d, tmp_path)
    assert _regenerates(monkeypatch, d, tmp_path, force=True)
    assert _regenerates(monkeypatch, d, tmp_path, check_audio=True)       # other options, and its mp3 is missing
    (tmp_path / 'o' / 'H' / '005' / '005_lead.xml').unlink()
    assert _regenerates(monkeypatch, d, tmp_path)


def test_report_without_inputs_regenerates(monkeypatch, tmp_path):
    d, xml = _setup(monkeypatch, tmp_path)
    _run(d, tmp_path)
    p = tmp_path / 'o' / 'H' / '005' / '005_report.json'
    rep = json.loads(p.read_text(encoding='utf-8'))
    del rep['inputs']
    p.write_text(json.dumps(rep), encoding='utf-8')
    assert _regenerates(monkeypatch, d, tmp_path)
    p.write_text('{broken', encoding='utf-8')
    assert _regenerates(monkeypatch, d, tmp_path)


def test_code_hash_is_cached(monkeypatch):
    monkeypatch.setattr(sjj_rs, '_CODE_HASH', None)
    h = sjj_rs.code_hash()
    assert len(h) == 64
    assert sjj_rs.code_hash() == h


def test_line_marks_unchanged():
    r = {'number': 1, 'title': 'T', 'status': 'ok', 'skipped': True, 'why': [],
         'timing': {'n_taps': 1, 'tap_fixes': {'corrected': 0, 'removed': 0}, 'bpm_median': 90},
         'capo': {'rhythm': 0, 'rhythm_simple': 0}}
    assert '(unchanged)' in sjj_rs._line(r)


import pytest
from old_layout import use_old_layout as _use_old_layout  # noqa: E402


@pytest.fixture(autouse=True)
def _old_package_layout(monkeypatch):
    """These tests were written for the package layout before 2026-12-19 (tests/old_layout.py)."""
    _use_old_layout(monkeypatch)
