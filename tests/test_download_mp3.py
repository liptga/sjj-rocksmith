import hashlib
import io
import json
import sys

import pytest

import download_mp3 as DM

FILES = {
    1: b'first recording' * 50,
    2: b'second recording' * 50,
    3: b'third recording' * 50,
}


def api_json(lang='H', files=FILES, bad_md5=()):
    items = []
    for n, body in files.items():
        md5 = '0' * 32 if n in bad_md5 else hashlib.md5(body).hexdigest()
        items.append({'title': f'Énekeljünk ő{n}', 'filesize': len(body),
                      'file': {'url': f'https://cdn.example/x{n}/sjjm_{lang}_{n:03d}.mp3', 'checksum': md5},
                      'markers': {'markers': [{'startTime': '00:00:01.000', 'duration': '00:00:02.000',
                                               'mepsParagraphId': 4}]} if n == 1 else None})
    items.append({'title': 'booklet', 'filesize': 1, 'file': {'url': 'https://cdn.example/other.mp3', 'checksum': None}})
    return {'files': {lang: {'MP3': items}}}


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def net(monkeypatch, tmp_path):
    state = {'api': api_json(), 'fail': set(), 'requested': []}

    def urlopen(req, timeout=None):
        url = req.full_url
        state['requested'].append(url)
        if 'GETPUBMEDIALINKS' in url:
            return Response(json.dumps(state['api']).encode())
        n = int(url.split('_')[-1][:3])
        if n in state['fail']:
            raise OSError('connection reset')
        return Response(FILES[n] if n not in state.get('short', ()) else b'short')
    monkeypatch.setattr(DM.urllib.request, 'urlopen', urlopen)
    monkeypatch.setattr(DM.time, 'sleep', lambda s: None)
    cfg = {'data_dir': str(tmp_path / 'data'),
           'recordings': {'dir': 'mp3', 'language': 'H', 'songs': 3, 'file_pattern': 'sjjm_{lang}_{n:03d}.mp3',
                          'api': 'https://api.example/GETPUBMEDIALINKS?lang={lang}', 'source_page': 'https://page'}}
    monkeypatch.setattr(DM.config, 'load', lambda: cfg)
    return state


def run(monkeypatch, *args):
    monkeypatch.setattr(sys, 'argv', ['download_mp3.py', *args])
    return DM.main()


def test_parse_songs():
    assert DM.parse_songs([], 4) == {1, 2, 3, 4}
    assert DM.parse_songs(['2', '5-6'], 10) == {2, 5, 6}


def test_md5(tmp_path):
    p = tmp_path / 'f'
    p.write_bytes(b'abc')
    assert DM.md5(p) == hashlib.md5(b'abc').hexdigest()


def test_fetch_index(net):
    idx = DM.fetch_index('H', 'https://api.example/GETPUBMEDIALINKS?lang={lang}')
    assert sorted(idx) == [1, 2, 3]                                   # files that are not songs are ignored
    assert idx[1]['markers'] == [('00:00:01.000', '00:00:02.000', 4)]
    assert idx[2]['markers'] == []
    assert idx[1]['size'] == len(FILES[1])
    assert idx[1]['md5'] == hashlib.md5(FILES[1]).hexdigest()


def test_downloads_everything_and_writes_the_manifest(net, monkeypatch, tmp_path, capsys):
    rc = run(monkeypatch)
    out = tmp_path / 'data' / 'mp3'
    assert rc == 0
    assert sorted(p.name for p in out.glob('*.mp3')) == ['sjjm_H_001.mp3', 'sjjm_H_002.mp3', 'sjjm_H_003.mp3']
    assert (out / 'sjjm_H_002.mp3').read_bytes() == FILES[2]
    assert not list(out.glob('*.part'))
    manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    assert sorted(manifest) == ['1', '2', '3']
    assert manifest['1']['title'] == 'Énekeljünk ő1'
    assert 'done: 3 of 3 songs, failed: none' in capsys.readouterr().out


def test_existing_files_are_not_downloaded_again(net, monkeypatch, tmp_path, capsys):
    out = tmp_path / 'data' / 'mp3'
    out.mkdir(parents=True)
    (out / 'sjjm_H_001.mp3').write_bytes(FILES[1])
    run(monkeypatch, '1-2')
    assert not any('x1/' in u for u in net['requested'])
    assert any('x2/' in u for u in net['requested'])
    assert '1 ok (already there)' in capsys.readouterr().out


def test_corrupt_file_is_downloaded_again(net, monkeypatch, tmp_path):
    out = tmp_path / 'data' / 'mp3'
    out.mkdir(parents=True)
    (out / 'sjjm_H_001.mp3').write_bytes(b'x' * len(FILES[1]))        # right size, wrong checksum
    run(monkeypatch, '1')
    assert (out / 'sjjm_H_001.mp3').read_bytes() == FILES[1]


def test_file_without_a_checksum_is_accepted_by_size(net, monkeypatch, tmp_path):
    net['api'] = api_json()
    for item in net['api']['files']['H']['MP3']:
        item['file']['checksum'] = None
    out = tmp_path / 'data' / 'mp3'
    out.mkdir(parents=True)
    (out / 'sjjm_H_001.mp3').write_bytes(b'y' * len(FILES[1]))
    run(monkeypatch, '1')
    assert (out / 'sjjm_H_001.mp3').read_bytes() == b'y' * len(FILES[1])


def test_failures_are_reported_and_do_not_stop_the_rest(net, monkeypatch, tmp_path, capsys):
    net['fail'] = {2}
    net['short'] = {3}
    rc = run(monkeypatch)
    cap = capsys.readouterr()
    assert rc == 1
    assert 'FAILED' in cap.err and '2 FAILED' in cap.err.replace('  ', ' ') or ' 2 FAILED' in cap.err
    assert 'size/checksum mismatch' in cap.err
    assert 'failed: [2, 3]' in cap.out
    out = tmp_path / 'data' / 'mp3'
    assert (out / 'sjjm_H_001.mp3').exists()
    assert not (out / 'sjjm_H_003.mp3').exists()


def test_bad_checksum_after_download_is_a_failure(net, monkeypatch, tmp_path, capsys):
    net['api'] = api_json(bad_md5=(1,))
    assert run(monkeypatch, '1') == 1
    assert not (tmp_path / 'data' / 'mp3' / 'sjjm_H_001.mp3').exists()


def test_list_only_downloads_nothing(net, monkeypatch, tmp_path, capsys):
    assert run(monkeypatch, '--list', '2-3') is None
    out = capsys.readouterr().out
    assert 'Énekeljünk ő2' in out
    assert 'sjjm_H_003.mp3' in out
    assert not (tmp_path / 'data' / 'mp3').exists()


def test_songs_missing_from_the_media_list(net, monkeypatch, capsys):
    run(monkeypatch, '--list', '3-9')
    assert 'not in the media list: [4, 5, 6, 7, 8, 9]' in capsys.readouterr().err


def test_unreadable_media_list_stops_with_advice(net, monkeypatch):
    net['api'] = {'files': {}}
    with pytest.raises(SystemExit) as e:
        run(monkeypatch)
    assert 'recordings.api' in str(e.value)
    assert 'https://page' in str(e.value)


def test_a_bad_song_argument_is_named(net, monkeypatch, capsys):
    with pytest.raises(SystemExit):
        run(monkeypatch, 'x')
    assert '"x" is not a song number or a range' in capsys.readouterr().err


def test_manifest_is_utf8_even_when_the_locale_is_not(net, monkeypatch, tmp_path):
    run(monkeypatch, '1')
    raw = (tmp_path / 'data' / 'mp3' / 'manifest.json').read_bytes()
    assert 'Énekeljünk ő1'.encode('utf-8') in raw


def test_a_changed_recording_gives_a_warning_and_a_new_one_gets_a_hash_file(net, monkeypatch, tmp_path, capsys):
    from sjjrs import mp3hash
    out = tmp_path / 'data' / 'mp3'
    out.mkdir(parents=True)
    (out / 'sjjm_H_001.mp3').write_bytes(b'old recording')
    mp3hash.write_hash(out / 'sjjm_H_001.mp3')                         # the hash of the recording the taps were made on
    run(monkeypatch, '1-2')                                            # 1 is corrupt -> downloaded again, now different
    assert 'WARNING' in capsys.readouterr().err
    assert mp3hash.check(out / 'sjjm_H_002.mp3') == mp3hash.OK         # a new recording gets its hash file
    assert mp3hash.check(out / 'sjjm_H_001.mp3') == mp3hash.CHANGED


def test_the_download_reports_its_progress_to_the_window(net, monkeypatch, capsys):
    monkeypatch.setenv('SJJ_PROGRESS_RANGE', '0.5:1')
    run(monkeypatch)
    lines = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith('##PROGRESS')]
    assert lines == ['##PROGRESS 0.5000 recording 1 (1/3)', '##PROGRESS 0.6667 recording 2 (2/3)',
                     '##PROGRESS 0.8333 recording 3 (3/3)']


def test_the_download_prints_no_progress_lines_without_a_window(net, monkeypatch, capsys):
    monkeypatch.delenv('SJJ_PROGRESS_RANGE', raising=False)
    run(monkeypatch)
    assert '##PROGRESS' not in capsys.readouterr().out
