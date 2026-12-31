import hashlib

import mp3_hashes
from sjjrs import mp3hash


def mp3(tmp_path, data=b'abc', n=7):
    p = tmp_path / f'sjjm_H_{n:03d}.mp3'
    p.write_bytes(data)
    return p


def test_hash_file_is_in_sha256sum_format_next_to_the_recording(tmp_path):
    p = mp3(tmp_path)
    digest = mp3hash.write_hash(p)
    assert digest == hashlib.sha256(b'abc').hexdigest() == mp3hash.sha256(p)
    assert mp3hash.hash_path(p).name == 'sjjm_H_007.mp3.sha256'
    assert mp3hash.hash_path(p).read_text(encoding='utf-8') == f'{digest}  sjjm_H_007.mp3\n'
    assert mp3hash.read_hash(p) == digest


def test_check_tells_ok_changed_no_hash_and_no_mp3(tmp_path):
    p = mp3(tmp_path)
    assert mp3hash.check(p) == mp3hash.NO_HASH
    assert mp3hash.read_hash(p) is None
    assert mp3hash.warning(p) is None
    mp3hash.write_hash(p)
    assert mp3hash.check(p) == mp3hash.OK
    assert mp3hash.warning(p) is None
    p.write_bytes(b'abd')
    assert mp3hash.check(p) == mp3hash.CHANGED
    assert 'sjjm_H_007.mp3 has changed' in mp3hash.warning(p)
    assert 'taps may no longer fit' in mp3hash.warning(p)
    assert mp3hash.check(tmp_path / 'sjjm_H_008.mp3') == mp3hash.NO_MP3


def test_an_empty_hash_file_counts_as_no_hash_value(tmp_path):
    p = mp3(tmp_path)
    mp3hash.hash_path(p).write_text('', encoding='utf-8')
    assert mp3hash.read_hash(p) is None


def run(tmp_path, *args):
    return mp3_hashes.main(['--data', str(tmp_path), '--lang', 'H', *args])


def test_cli_writes_missing_hashes_and_reports_a_changed_recording(tmp_path, capsys):
    folder = tmp_path / 'mp3'
    folder.mkdir()
    a, b = mp3(folder, b'a', 1), mp3(folder, b'b', 2)
    assert run(tmp_path) == 0
    assert mp3hash.check(a) == mp3hash.check(b) == mp3hash.OK
    b.write_bytes(b'bb')
    assert run(tmp_path) == 1
    out = capsys.readouterr().out
    assert 'WARNING' in out
    assert 'sjjm_H_002.mp3' in out
    assert '2 recordings, changed: 1' in out
    assert mp3hash.check(b) == mp3hash.CHANGED                         # reporting does not accept the change
    assert run(tmp_path, '--update', '2') == 0
    assert mp3hash.check(b) == mp3hash.OK


def test_cli_check_writes_nothing_and_selected_songs_may_lack_a_recording(tmp_path, capsys):
    folder = tmp_path / 'mp3'
    folder.mkdir()
    a = mp3(folder, b'a', 1)
    assert run(tmp_path, '--check', '1-2') == 0
    assert not mp3hash.hash_path(a).exists()
    assert 'sjjm_H_002.mp3: no recording' in capsys.readouterr().out


def test_cli_defaults_data_folder_and_configured_language(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(mp3_hashes.config, 'load', lambda *a, **k: {'recordings': {'language': 'Q'}})
    folder = tmp_path / 'data' / 'mp3'
    folder.mkdir(parents=True)
    f = folder / 'sjjm_Q_005.mp3'
    f.write_bytes(b'x')
    (folder / 'sjjm_H_006.mp3').write_bytes(b'y')
    assert mp3_hashes.main([]) == 0
    assert capsys.readouterr().out == 'sjjm_Q_005.mp3: hash written\n1 recordings, changed: 0\n'
    f.write_bytes(b'xx')
    assert mp3_hashes.main(['5', '--update']) == 0
    assert capsys.readouterr().out == 'sjjm_Q_005.mp3: hash updated\n1 recordings, changed: 0\n'


def test_cli_counts_every_changed_recording(tmp_path, capsys):
    folder = tmp_path / 'mp3'
    folder.mkdir()
    files = [mp3(folder, b'a', n) for n in (1, 2, 3)]
    run(tmp_path)
    for f in files:
        f.write_bytes(b'zz')
    capsys.readouterr()
    assert run(tmp_path) == 1
    assert '3 recordings, changed: 3' in capsys.readouterr().out


def test_cli_help_text(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '300')
    try:
        mp3_hashes.main(['--help'])
    except SystemExit:
        pass
    out = capsys.readouterr().out
    assert mp3_hashes.__doc__.strip().splitlines()[3] in out          # raw (unwrapped) description
    for text in ('song numbers / ranges, default: every mp3 of the folder', 'only report, write nothing',
                 'rewrite the hash file of a changed recording'):
        assert any(line.endswith(' ' + text) for line in out.splitlines())    # whole help text, nothing around it
