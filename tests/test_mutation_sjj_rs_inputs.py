"""Exact behaviour of sjj_rs's skip-check helpers: code_hash, _jwpub_files, input_fingerprint, _outputs_exist,
_stored_if_current, and _write_vocals without any colour."""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import sjj_rs  # noqa: E402


def test_code_hash_covers_the_named_files_and_sjjrs_sorted_by_name(monkeypatch, tmp_path):
    here = tmp_path / 'tools'
    (here / 'sjjrs').mkdir(parents=True)
    files = {'sjj_rs.py': b'main', 'score2bass.py': b'bass', 'jwpub_paragraph_notes.py': b'notes',
             'sjjrs/aaa.py': b'first by name', 'sjjrs/zzz.py': b'last', 'sjjrs/data.json': b'not code'}
    for name, body in files.items():
        (here / name).write_bytes(body)
    monkeypatch.setattr(sjj_rs, '__file__', str(here / 'sjj_rs.py'))
    monkeypatch.setattr(sjj_rs, '_CODE_HASH', None)
    h = hashlib.sha256()
    for name in ['aaa.py', 'jwpub_paragraph_notes.py', 'score2bass.py', 'sjj_rs.py', 'zzz.py']:
        body = files[name] if name in files else files[f'sjjrs/{name}']
        h.update(name.encode() + b'|' + body)
    assert sjj_rs.code_hash() == h.hexdigest()


def test_code_hash_skips_missing_files(monkeypatch, tmp_path):
    here = tmp_path / 'tools'
    here.mkdir()
    (here / 'sjj_rs.py').write_bytes(b'only')
    monkeypatch.setattr(sjj_rs, '__file__', str(here / 'sjj_rs.py'))
    monkeypatch.setattr(sjj_rs, '_CODE_HASH', None)
    assert sjj_rs.code_hash() == hashlib.sha256(b'sjj_rs.py|only').hexdigest()


def test_the_package_configuration_is_an_input_of_its_own_not_part_of_the_code_hash(monkeypatch, tmp_path):
    here = tmp_path / 'tools'
    here.mkdir()
    (here / 'sjj_rs.py').write_bytes(b'only')
    monkeypatch.setattr(sjj_rs, '__file__', str(here / 'sjj_rs.py'))
    g = _fingerprint_env(monkeypatch, tmp_path)
    hashes, inputs = [], []
    default = sjj_rs.PK.default()
    for packages in (default['packages'][:1], default['packages'][:2]):
        cfg = dict(default, packages=packages)
        monkeypatch.setattr(sjj_rs, '_CODE_HASH', None)
        monkeypatch.setattr(sjj_rs, 'package_config', lambda cfg=cfg: cfg)
        hashes.append(sjj_rs.code_hash())
        inputs.append(sjj_rs.input_fingerprint(5, 'E', tmp_path, g / 'm.txt', g / 'x.musicxml', g / 'r.mp3', 1, 0))
        assert inputs[-1]['packages'] == sjj_rs.PK.config_hash(cfg)
    assert hashes[0] == hashes[1]
    assert inputs[0]['packages'] != inputs[1]['packages']
    assert sjj_rs.only_packages_changed(inputs[0], inputs[1])


def test_only_packages_changed():
    old = {'code': 'C', 'taps': 'T', 'packages': 'P1'}
    assert sjj_rs.only_packages_changed(old, dict(old, packages='P2'))
    assert not sjj_rs.only_packages_changed(old, dict(old))                       # nothing changed
    assert not sjj_rs.only_packages_changed(old, dict(old, packages='P2', code='D'))
    assert not sjj_rs.only_packages_changed(old, dict(old, packages='P2', audio=True))    # an input more
    assert not sjj_rs.only_packages_changed({'code': 'C', 'taps': 'T'}, dict(old))   # a report of the older code
    assert not sjj_rs.only_packages_changed(None, old)


def test_package_config_is_loaded_once(monkeypatch):
    loads = []
    monkeypatch.setattr(sjj_rs, '_PACKAGES', None)
    monkeypatch.setattr(sjj_rs.PK, 'load', lambda: loads.append(1) or {'packages': []})
    assert sjj_rs.package_config() is sjj_rs.package_config()
    assert loads == [1]


def test_jwpub_files_of_the_language_and_the_recording_language(tmp_path):
    jw = Path(tmp_path) / 'jwpub'
    assert sjj_rs._jwpub_files('E', tmp_path) == {'E': jw / 'sjj_E.jwpub', 'H': jw / 'sjj_H.jwpub'}
    assert sjj_rs._jwpub_files('H', tmp_path) == {'H': jw / 'sjj_H.jwpub'}


def _fingerprint_env(monkeypatch, tmp_path):
    monkeypatch.setattr(sjj_rs.taphash, 'sha256', lambda p: 'sha:' + Path(p).name)
    monkeypatch.setattr(sjj_rs, '_CODE_HASH', 'CODE')
    monkeypatch.setattr(sjj_rs, 'package_config', lambda: 'CFG')
    monkeypatch.setattr(sjj_rs.PK, 'config_hash', lambda cfg: f'hash of {cfg}')
    g = tmp_path / 'g'
    g.mkdir()
    for name in ['m.txt', 'x.musicxml', 'r.mp3', 'report.json', 'report_lead.json']:
        (g / name).write_text('x', encoding='utf-8')
    (tmp_path / 'jwpub').mkdir()
    for lang in 'EH':
        (tmp_path / 'jwpub' / f'sjj_{lang}.jwpub').write_text('x', encoding='utf-8')
    return g


def test_input_fingerprint_names_every_input(monkeypatch, tmp_path):
    g = _fingerprint_env(monkeypatch, tmp_path)
    got = sjj_rs.input_fingerprint(5, 'E', tmp_path, g / 'm.txt', g / 'x.musicxml', g / 'r.mp3', 1, 0)
    assert got == {'taps': 'sha:m.txt', 'musicxml': 'sha:x.musicxml', 'recording': 'sha:r.mp3',
                   'extraction_report': 'sha:report.json', 'jwpub_E': 'sha:sjj_E.jwpub',
                   'jwpub_H': 'sha:sjj_H.jwpub', 'code': 'CODE', 'packages': 'hash of CFG', 'audio': True, 'check_audio': False}
    assert got['audio'] is True
    assert got['check_audio'] is False
    got = sjj_rs.input_fingerprint(5, 'E', tmp_path, g / 'm.txt', g / 'x.musicxml', g / 'r.mp3', '', 'y')
    assert got['audio'] is False
    assert got['check_audio'] is True


def test_input_fingerprint_lead_sheet_report_and_missing_files(monkeypatch, tmp_path):
    g = _fingerprint_env(monkeypatch, tmp_path)
    got = sjj_rs.input_fingerprint(152, 'H', tmp_path, g / 'none.txt', g / 'x.musicxml', g / 'none.mp3', False, False)
    assert got == {'musicxml': 'sha:x.musicxml', 'extraction_report': 'sha:report_lead.json',
                   'jwpub_H': 'sha:sjj_H.jwpub', 'code': 'CODE', 'packages': 'hash of CFG', 'audio': False, 'check_audio': False}


def test_pick_direction_song_is_an_input_only_of_the_chosen_song(monkeypatch, tmp_path):
    g = _fingerprint_env(monkeypatch, tmp_path)
    cfg = sjj_rs.config.load()
    cfg['rocksmith']['pick_direction_song'] = 5
    monkeypatch.setattr(sjj_rs.config, 'load', lambda: cfg)
    assert sjj_rs.pick_direction_song(5)
    assert not sjj_rs.pick_direction_song(6)
    got = sjj_rs.input_fingerprint(5, 'E', tmp_path, g / 'm.txt', g / 'x.musicxml', g / 'r.mp3', 1, 0)
    assert got['pick_direction'] is True
    assert 'pick_direction' not in sjj_rs.input_fingerprint(6, 'E', tmp_path, g / 'm.txt', g / 'x.musicxml',
                                                            g / 'r.mp3', 1, 0)
    monkeypatch.setattr(sjj_rs.config, 'load', lambda: {})
    assert not sjj_rs.pick_direction_song(5)


def test_pick_direction_is_off_by_default():
    assert sjj_rs.config.load()['rocksmith'].get('pick_direction_song') is None


def _outputs(tmp_path, *names):
    for name in names:
        (tmp_path / name).write_text('x', encoding='utf-8')


def test_outputs_exist_needs_the_audio_files_only_when_asked(tmp_path):
    _outputs(tmp_path, '007_lead.xml')
    assert sjj_rs._outputs_exist(tmp_path, 7, False, False)
    assert not sjj_rs._outputs_exist(tmp_path, 7, True, False)
    assert not sjj_rs._outputs_exist(tmp_path, 7, False, True)
    _outputs(tmp_path, '007.ogg', '007_check_lead.mp3')
    assert not sjj_rs._outputs_exist(tmp_path, 7, True, True)          # no recording file yet
    _outputs(tmp_path, '007_check_recording.mp3')
    assert sjj_rs._outputs_exist(tmp_path, 7, True, True)


def test_stored_if_current_checks_the_audio_outputs(tmp_path):
    _outputs(tmp_path, '007_lead.xml')
    stored = tmp_path / 'rep.json'
    stored.write_text(json.dumps({'inputs': {'a': 'ä'}, 'title': 'Ének'}, ensure_ascii=False), encoding='utf-8')
    assert sjj_rs._stored_if_current(stored, {'a': 'ä'}, tmp_path, 7, True, False) is None
    assert sjj_rs._stored_if_current(stored, {'a': 'ä'}, tmp_path, 7, False, True) is None
    assert sjj_rs._stored_if_current(stored, {'a': 'ä'}, tmp_path, 7, False, False) == {
        'inputs': {'a': 'ä'}, 'title': 'Ének', 'skipped': True}


def test_write_vocals_without_colours_writes_nothing(tmp_path):
    _outputs(tmp_path, '007_vocals.xml', '007_vocals_red.xml', '008_vocals.xml')
    assert sjj_rs._write_vocals(tmp_path, 7, [], {}, None, None, 'H') == (None, 0)
    assert sorted(p.name for p in tmp_path.iterdir()) == ['008_vocals.xml']


def test_bass_short_scale_is_an_input_only_when_on(monkeypatch, tmp_path):
    g = _fingerprint_env(monkeypatch, tmp_path)
    args = (5, 'E', tmp_path, g / 'm.txt', g / 'x.musicxml', g / 'r.mp3', 1, 0)
    assert 'bass_short_scale' not in sjj_rs.input_fingerprint(*args)
    assert 'bass_short_scale' not in sjj_rs.input_fingerprint(*args, bass_short_scale=False)
    assert sjj_rs.input_fingerprint(*args, bass_short_scale=True)['bass_short_scale'] is True


def test_bass_short_scale_setting_is_the_flag_or_the_config(monkeypatch):
    monkeypatch.setattr(sjj_rs.config, 'load', lambda: {})
    assert sjj_rs.bass_short_scale_setting() is False
    assert sjj_rs.bass_short_scale_setting(True) is True
    monkeypatch.setattr(sjj_rs.config, 'load', lambda: {'rocksmith': {'bass_short_scale': True}})
    assert sjj_rs.bass_short_scale_setting() is True
    assert sjj_rs.bass_short_scale_setting(None) is True


def test_bass_short_scale_is_off_by_default_in_the_settings_file():
    assert sjj_rs.config.load()['rocksmith'].get('bass_short_scale', False) is False
