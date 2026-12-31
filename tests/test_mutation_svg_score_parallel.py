"""Mutation step 81: dict_fresh, _learn_sources, learn (pool / defaults) and extract_parallel in svg_score."""
import concurrent.futures
import json
from pathlib import Path

import svg_score as V


class RecordingPool(concurrent.futures.ThreadPoolExecutor):
    """A thread pool standing in for ProcessPoolExecutor that remembers its worker count."""
    created = []

    def __init__(self, max_workers=None):
        super().__init__(max_workers)
        RecordingPool.created.append(max_workers)


def _pool(monkeypatch):
    RecordingPool.created = []
    monkeypatch.setattr(concurrent.futures, 'ProcessPoolExecutor', RecordingPool)


def _files(data, lang, pdf=True, jw=True):
    (data / 'jwpub').mkdir(parents=True, exist_ok=True)
    if pdf:
        (data / f'sjjls_{lang}.pdf').write_bytes(b'pdf')
    if jw:
        (data / 'jwpub' / f'sjj_{lang}.jwpub').write_bytes(b'jw')


def test_learn_sources_needs_both_files(tmp_path):
    _files(tmp_path, 'H')
    _files(tmp_path, 'E', jw=False)
    _files(tmp_path, 'X', pdf=False)
    assert V._learn_sources(['H', 'E', 'X'], tmp_path) == {
        'sjjls_H.pdf': tmp_path / 'sjjls_H.pdf', 'jwpub/sjj_H.jwpub': tmp_path / 'jwpub' / 'sjj_H.jwpub'}


def test_dict_fresh_defaults_for_data_and_out(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(V.sourcecache, 'fresh', lambda path, sources: seen.append((path, sources)) or True)
    _files(tmp_path, 'H')
    # data given as a string, out defaulted: the dictionary of that data dir
    assert V.dict_fresh(['H'], data=str(tmp_path)) is True
    assert seen[-1][0] == V.dict_path(tmp_path)
    assert seen[-1][0] != V.dict_path(V.DATA)
    assert set(seen[-1][1]) == {'sjjls_H.pdf', 'jwpub/sjj_H.jwpub'}
    # data defaulted to DATA, out given as a string
    monkeypatch.setattr(V, 'DATA', tmp_path)
    out = tmp_path / 'elsewhere' / 'd.json'
    V.dict_fresh(['H'], out=str(out))
    assert seen[-1][0] == out
    assert isinstance(seen[-1][0], Path)
    assert set(seen[-1][1]) == {'sjjls_H.pdf', 'jwpub/sjj_H.jwpub'}
    V.dict_fresh(['H'])
    assert seen[-1][0] == V.dict_path(tmp_path)


def test_learn_pool_workers_data_and_skipped_language(tmp_path, monkeypatch):
    _pool(monkeypatch)
    datas = []

    def fake(lang, data):
        datas.append(data)
        return None if lang == 'E' else ({f'h{lang}': {('F', 'a', 9.7, (0, 0, 1, 1)): 1}}, 3, [f'msg {lang}'])

    monkeypatch.setattr(V, '_learn_lang', fake)
    monkeypatch.setattr(V, 'DATA', tmp_path)
    log = []
    # defaults: data = DATA, out = dict_path(data), jobs = number of languages; a skipped language does not stop the rest
    dic = V.learn(['E', 'H', 'X'], log=log.append)
    assert RecordingPool.created == [3]
    assert datas == [tmp_path] * 3
    assert sorted(dic) == ['hH', 'hX']
    assert log[0].startswith('E: needs sjjls_E.pdf')
    assert 'msg H' in log
    assert 'H: 1 glyph shapes from 3 songs' in log
    assert 'msg X' in log
    assert json.loads(V.dict_path(tmp_path).read_text(encoding='utf-8')) == dic
    # two jobs already use the pool (with the given worker count); one job does not
    monkeypatch.setattr(RecordingPool, 'created', [])
    V.learn(['H', 'X'], out=tmp_path / 'o.json', data=tmp_path, log=log.append, jobs=2)
    assert RecordingPool.created == [2]
    monkeypatch.setattr(RecordingPool, 'created', [])
    datas.clear()
    V.learn(['H', 'X'], out=str(tmp_path / 'o.json'), data=str(tmp_path), log=log.append, jobs=1)
    assert RecordingPool.created == []
    assert datas == [tmp_path, tmp_path]


def _fake_chunk(calls):
    def chunk(jwpub, out, numbers, dic_path=None):
        calls.append((jwpub, out, list(numbers), dic_path))
        Path(out).mkdir(parents=True, exist_ok=True)
        for n in numbers:
            (Path(out) / f'{n:03d}.musicxml').write_text('x', encoding='utf-8')
        (Path(out) / 'report.json').write_text(json.dumps([{'number': n, 'title': 'Énekeljünk'} for n in numbers]),
                                               encoding='utf-8')
    return chunk


def test_extract_parallel_runs_in_process_by_default(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(V, '_extract_chunk', _fake_chunk(calls))
    _pool(monkeypatch)
    V.extract_parallel('jw', str(tmp_path / 'a'), [1, 2], dic_path='D')
    assert calls == [('jw', tmp_path / 'a', [1, 2], 'D')]
    assert RecordingPool.created == []
    calls.clear()
    V.extract_parallel('jw', tmp_path / 'b', [7], jobs=4)            # never more processes than songs
    assert calls == [('jw', tmp_path / 'b', [7], None)]
    assert RecordingPool.created == []


def test_extract_parallel_arguments_of_the_chunks_and_report_encoding(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(V, '_extract_chunk', _fake_chunk(calls))
    _pool(monkeypatch)
    enc = []
    orig_read, orig_write = Path.read_text, Path.write_text
    monkeypatch.setattr(Path, 'read_text', lambda self, *a, **k: (
        enc.append(('r', self, k.get('encoding'))), orig_read(self, *a, **k))[1])
    monkeypatch.setattr(Path, 'write_text', lambda self, *a, **k: (
        enc.append(('w', self, k.get('encoding'))), orig_write(self, *a, **k))[1])
    out = tmp_path / 'out'
    V.extract_parallel('jw', out, [5, 1, 4, 2, 3], jobs=2, dic_path='D')
    assert RecordingPool.created == [2]
    assert sorted(calls) == [('jw', str(out / 'part0'), [5, 4, 3], 'D'), ('jw', str(out / 'part1'), [1, 2], 'D')]
    raw = (out / 'report.json').read_bytes()
    expected = json.dumps([{'number': n, 'title': 'Énekeljünk'} for n in range(1, 6)], indent=1, ensure_ascii=False)
    assert raw.decode('utf-8').replace(chr(13) + chr(10), chr(10)) == expected
    assert 'É'.encode('utf-8') in raw
    reads = [e for e in enc if e[0] == 'r' and e[1].name == 'report.json']
    writes = [e for e in enc if e[0] == 'w' and e[1] == out / 'report.json']
    assert len(reads) == 2
    assert all(e[2].lower() == 'utf-8' for e in reads)
    assert len(writes) == 1
    assert all((e[2] or '').lower() == 'utf-8' for e in writes)
    assert len(list(out.glob('*.musicxml'))) == 5


def test_learn_default_out_is_the_dictionary_of_the_given_data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(V, '_learn_lang', lambda lang, data: None)
    monkeypatch.setattr(V, 'DATA', tmp_path / 'other')
    V.learn(['H'], data=tmp_path / 'mine', log=lambda m: None, jobs=1)
    assert V.dict_path(tmp_path / 'mine').exists()
    assert not V.dict_path(tmp_path / 'other').exists()
