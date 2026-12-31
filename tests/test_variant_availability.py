"""tools/variant_availability.py on a fake generated directory."""
import json

import variant_availability as VA
from sjjrs.variants import VARIANTS

KEYS = list(VARIANTS)


def make_gen(tmp_path, songs, noreport=()):
    for n, keys in songs.items():
        d = tmp_path / 'rs' / 'H' / f'{n:03d}'
        d.mkdir(parents=True)
        (d / f'{n:03d}_report.json').write_text(json.dumps({'parts': {k: {} for k in keys}}), encoding='utf-8')
    for n in noreport:
        (tmp_path / 'rs' / 'H' / f'{n:03d}').mkdir(parents=True)
    return tmp_path


def test_collect_registry_order_and_missing(tmp_path):
    gen = make_gen(tmp_path, {2: [KEYS[3], KEYS[0]], 10: [KEYS[1]]}, noreport=[5])
    avail, missing = VA.collect(gen, 'H')
    assert avail == {2: [KEYS[0], KEYS[3]], 10: [KEYS[1]]}
    assert missing == [5]


def test_collect_no_directory(tmp_path):
    assert VA.collect(tmp_path, 'H') == ({}, [])


def test_render_roundtrip():
    avail = {10: [KEYS[1]], 2: [KEYS[0], KEYS[3]]}
    text = VA.render(avail)
    assert json.loads(text) == {'2': [KEYS[0], KEYS[3]], '10': [KEYS[1]]}
    assert text.index('"2"') < text.index('"10"')


def test_write_then_check(tmp_path, capsys):
    gen = make_gen(tmp_path / 'g', {1: KEYS[:2], 2: KEYS[:3]})
    out = tmp_path / 'f.json'
    assert VA.main(['--gen', str(gen), '--out', str(out)]) == 0
    assert VA.main(['--gen', str(gen), '--out', str(out), '--check']) == 0
    assert 'up to date' in capsys.readouterr().out
    out.write_text(VA.render({1: KEYS[:2], 2: [KEYS[0], KEYS[1], KEYS[4]]}), encoding='utf-8')
    assert VA.main(['--gen', str(gen), '--out', str(out), '--check']) == 1
    text = capsys.readouterr().out
    assert f'{KEYS[2]}: +1 [2]  -0 []' in text
    assert f'{KEYS[4]}: +0 []  -1 [2]' in text


def test_warnings(tmp_path, capsys):
    gen = make_gen(tmp_path / 'g', {1: KEYS[:2]}, noreport=[7])
    VA.main(['--gen', str(gen), '--out', str(tmp_path / 'f.json')])
    err = capsys.readouterr().err
    assert 'no report for songs [7]' in err
    assert KEYS[2] in err
    assert 'not built' in err


def test_collect_folder_filter_and_numeric_order(tmp_path):
    gen = make_gen(tmp_path, {}, noreport=[100])
    # unpadded folder names: lexical order (10, 100, 2) differs from numeric order
    for n in (10, 2):
        (tmp_path / 'rs' / 'H' / str(n)).mkdir()
    (tmp_path / 'rs' / 'H' / 'abc').mkdir()
    (tmp_path / 'rs' / 'H' / '7').write_text('x', encoding='utf-8')
    avail, missing = VA.collect(gen, 'H')
    assert avail == {}
    assert missing == [2, 10, 100]


def test_collect_reads_utf8_and_orders_keys(tmp_path, monkeypatch):
    gen = make_gen(tmp_path, {1: ['bass', 'zzz', 'rhythm', 'aaa', 'lead']})
    seen = []
    orig = type(tmp_path).read_text

    def spy(self, *args, **kw):
        seen.append(kw.get('encoding'))
        return orig(self, *args, **kw)

    monkeypatch.setattr(type(tmp_path), 'read_text', spy)
    avail, _ = VA.collect(gen, 'H')
    assert avail == {1: ['lead', 'rhythm', 'bass', 'aaa', 'zzz']}
    assert seen == ['utf-8']


def test_differences_order_and_missing_songs():
    new = {1: ['bass', 'rhythm', 'aaa'], 2: ['bass']}
    old = {1: ['bass'], 3: ['rhythm', 'aaa', 'bass']}
    diff = VA.differences(new, old)
    assert list(diff) == ['rhythm', 'bass', 'aaa']
    assert diff['rhythm'] == ([1], [3])
    assert diff['bass'] == ([2], [3])
    assert diff['aaa'] == ([1], [3])


def test_no_reports_fails(tmp_path):
    assert VA.main(['--gen', str(tmp_path), '--out', str(tmp_path / 'f.json')]) == 1


def test_default_gen_and_fixture_path(tmp_path, monkeypatch):
    gen = make_gen(tmp_path, {1: KEYS[:1]})
    monkeypatch.setattr(VA.config, 'load', lambda: {})
    monkeypatch.setattr(VA.config, 'gen_dir', lambda cfg: gen)
    monkeypatch.setattr(VA, 'FIXTURES', tmp_path / 'fx')
    (tmp_path / 'fx').mkdir()
    assert VA.main([]) == 0
    assert VA.fixture_path('H').exists()


def test_help_texts(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '300')
    try:
        VA.main(['--help'])
    except SystemExit:
        pass
    raw = capsys.readouterr().out
    out = ' '.join(raw.split())
    lines = [' '.join(x.split()) for x in raw.splitlines()]
    assert 'Regenerates tests/fixtures/variant_availability_<lang>.json from a generation.' in out
    # exact help texts: a line starts with the option and ends with the help (catches added markers)
    for opt, text in (('--gen', "generated directory (default: the version's, data/V<version>)"),
                      ('--out', 'fixture file (default tests/fixtures/variant_availability_<lang>.json)'),
                      ('--check', 'compare with the committed fixture, exit 1 on a difference')):
        assert any(x.startswith(opt) and x.endswith(' ' + text) for x in lines), opt
    assert 'The fixture is' not in out


def test_default_gen_gets_loaded_config(tmp_path, monkeypatch):
    gen = make_gen(tmp_path, {1: KEYS[:1]})
    cfg = {'marker': 1}
    seen = []
    monkeypatch.setattr(VA.config, 'load', lambda: cfg)
    monkeypatch.setattr(VA.config, 'gen_dir', lambda c: seen.append(c) or gen)
    assert VA.main(['--out', str(tmp_path / 'f.json')]) == 0
    assert seen == [cfg]


def test_no_reports_message(tmp_path, capsys):
    assert VA.main(['--gen', str(tmp_path), '--out', str(tmp_path / 'f.json')]) == 1
    cap = capsys.readouterr()
    assert cap.err == 'no song reports under ' + str(tmp_path / 'rs' / 'H') + '\n'
    assert cap.out == ''


def test_main_io_arguments_and_messages(tmp_path, monkeypatch, capsys):
    gen = make_gen(tmp_path / 'g', {1: KEYS})
    out = tmp_path / 'f.json'
    calls = []
    orig_r, orig_w = type(out).read_text, type(out).write_text

    def spy_r(self, *a, **kw):
        calls.append(('r', a, kw))
        return orig_r(self, *a, **kw)

    def spy_w(self, *a, **kw):
        calls.append(('w', a, kw))
        return orig_w(self, *a, **kw)

    monkeypatch.setattr(type(out), 'read_text', spy_r)
    monkeypatch.setattr(type(out), 'write_text', spy_w)
    assert VA.main(['--gen', str(gen), '--out', str(out)]) == 0
    assert capsys.readouterr().out == f'{out}: 1 songs\n'
    wr = [c for c in calls if c[0] == 'w'][0]
    assert wr[2] == {'encoding': 'utf-8', 'newline': '\n'}
    calls.clear()
    assert VA.main(['--gen', str(gen), '--out', str(out), '--check']) == 0
    assert capsys.readouterr().out == 'the fixture is up to date\n'
    assert [c for c in calls if c[0] == 'r'][-1][2] == {'encoding': 'utf-8'}
    out.write_text(VA.render({1: KEYS[1:2]}), encoding='utf-8')
    assert VA.main(['--gen', str(gen), '--out', str(out), '--check']) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == f'{len(KEYS) - 1} variants differ'
