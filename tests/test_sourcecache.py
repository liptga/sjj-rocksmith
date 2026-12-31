import json

from sjjrs import sourcecache as SC


def test_fresh_is_false_without_the_cache_or_its_sidecar(tmp_path):
    cache = tmp_path / 'c.json'
    src = tmp_path / 'a.txt'
    src.write_text('x', encoding='utf-8')
    assert not SC.fresh(cache, {'a.txt': src})
    cache.write_text('{}', encoding='utf-8')
    assert not SC.fresh(cache, {'a.txt': src})                 # the cache exists, but no sidecar yet


def test_write_then_fresh_roundtrip_and_detects_a_change(tmp_path):
    cache = tmp_path / 'c.json'
    src = tmp_path / 'a.txt'
    src.write_text('x', encoding='utf-8')
    SC.write(cache, {'h': ['F', 'a']}, {'a.txt': src})
    assert json.loads(cache.read_text(encoding='utf-8')) == {'h': ['F', 'a']}        # no stray keys in the data file
    assert SC.fresh(cache, {'a.txt': src})
    src.write_text('y', encoding='utf-8')                      # the source changed
    assert not SC.fresh(cache, {'a.txt': src})


def test_fresh_requires_the_exact_set_of_sources(tmp_path):
    cache = tmp_path / 'c.json'
    a, b = tmp_path / 'a.txt', tmp_path / 'b.txt'
    a.write_text('x', encoding='utf-8')
    b.write_text('y', encoding='utf-8')
    SC.write(cache, {}, {'a.txt': a})
    assert not SC.fresh(cache, {'a.txt': a, 'b.txt': b})        # a source was added
    assert not SC.fresh(cache, {})                              # a source was removed


def test_fresh_tolerates_a_corrupt_sidecar(tmp_path):
    cache = tmp_path / 'c.json'
    cache.write_text('{}', encoding='utf-8')
    sidecar = tmp_path / 'c.json.sources.json'
    sidecar.write_text('not json', encoding='utf-8')
    assert not SC.fresh(cache, {})
