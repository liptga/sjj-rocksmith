import io
import re
import subprocess
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import make_all as MA


@pytest.fixture
def cfg(tmp_path):
    return {
        'data_dir': str(tmp_path / 'data'), 'languages': ['H'],
        'scores': {'H': {'file': 'sjjls_H.pdf', 'url': 'https://x/H.pdf', 'source_page': 'https://page'},
                   'E': {'file': 'sjjsm_E.pdf', 'url': 'https://x/E.pdf', 'source_page': 'https://page', 'note': 'no chords'}},
        'recordings': {'dir': 'mp3', 'language': 'H', 'songs': 3, 'file_pattern': 'sjjm_{lang}_{n:03d}.mp3',
                       'api': 'https://api', 'source_page': 'https://rec'},
        'rocksmith': {'rocksmith2014net_repo': 'https://git/repo', 'rocksmith2014net_dir': str(Path('clone')),
                      'jobs': 3},
    }


@pytest.fixture(autouse=True)
def song_scores(tmp_path, monkeypatch):
    """The beat step rewrites the score table of the tap apps: never the committed one in a test."""
    path = tmp_path / 'song_beat_scores.json'
    import beat_tightness
    monkeypatch.setattr(beat_tightness, 'SONG_SCORES', path)
    return path


@pytest.fixture(autouse=True)
def web_texts(monkeypatch):
    """No test downloads the EPUB: the calls of webtext.fetch_all are recorded."""
    calls = []
    monkeypatch.setattr(MA.webtext, 'fetch_all', lambda cfg, data, lang, songs, **kw: calls.append((lang, list(songs), kw)))
    return calls


@pytest.fixture
def ctx():
    return {'langs': ['H'], 'songs': [], 'nums': [1, 2, 3], 'total': 3, 'force': False}


class Recorder:
    def __init__(self, rc=0):
        self.calls, self.rc = [], rc

    def __call__(self, cmd, **kw):
        self.calls.append([str(c) for c in cmd])
        return SimpleNamespace(returncode=self.rc if not callable(self.rc) else self.rc(cmd), stdout='')


def test_songs_arg_and_song_numbers():
    assert MA.songs_arg([1, '2-3']) == ['1', '2-3']
    assert MA.song_numbers([], 4) == [1, 2, 3, 4]
    assert MA.song_numbers(['3', '7-9', '8'], 151) == [3, 7, 8, 9]


def test_run_passes_the_utf8_environment(monkeypatch, capsys):
    seen = {}

    def fake(cmd, **kw):
        seen.update(kw, cmd=cmd)
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(subprocess, 'run', fake)
    MA.run(['prog', 1, Path('x')])
    assert seen['cmd'] == ['prog', '1', 'x']
    assert seen['env']['PYTHONUTF8'] == '1'
    MA.run(['prog'], env={'A': '1'})
    assert seen['env'] == {'A': '1'}
    assert '$ prog 1 x' in capsys.readouterr().out


def test_find_dotnet(monkeypatch):
    monkeypatch.setattr(MA.shutil, 'which', lambda n: 'C:/dotnet')
    assert MA.find_dotnet() == 'C:/dotnet'
    monkeypatch.setattr(MA.shutil, 'which', lambda n: None)
    monkeypatch.setattr(MA.Path, 'exists', lambda self: str(self).endswith('dotnet') and 'share' in str(self))
    assert MA.find_dotnet() is not None
    monkeypatch.setattr(MA.Path, 'exists', lambda self: False)
    assert MA.find_dotnet() is None


# ------------------------------------------------------------------------------------------- setup

@pytest.fixture
def tools_ok(monkeypatch, tmp_path):
    """Everything present: packages, dotnet 10, the clone, the builder dll."""
    monkeypatch.setattr(MA, 'find_dotnet', lambda: 'dotnet')
    clone = tmp_path / 'clone'
    (clone / 'samples' / 'DLCBuilder.Domain').mkdir(parents=True)
    monkeypatch.setenv('RS2014NET', str(clone))
    monkeypatch.setenv('WWISEROOT', 'C:/Wwise')
    dll = tmp_path / 'RsBuild.dll'
    dll.write_text('dll')
    monkeypatch.setattr(MA, 'HERE', tmp_path)
    monkeypatch.setattr(MA.rsbuild, 'PROJ', tmp_path / 'RsBuild')
    monkeypatch.setattr(MA.rsbuild, 'DLL', tmp_path / 'RsBuild' / 'bin' / 'Release' / 'net10.0' / 'RsBuild.dll')
    (tmp_path / 'RsBuild' / 'bin' / 'Release' / 'net10.0').mkdir(parents=True)
    (tmp_path / 'RsBuild' / 'bin' / 'Release' / 'net10.0' / 'RsBuild.dll').write_text('dll')

    class Out:
        stdout = '10.0.100 [C:\\dotnet\\sdk]\n'
        returncode = 0
    monkeypatch.setattr(MA.subprocess, 'run', lambda *a, **k: Out())
    return clone


def test_setup_all_present(cfg, ctx, tools_ok, capsys):
    MA.step_setup(cfg, ctx)
    assert ctx['dotnet'] == 'dotnet'
    assert ctx['env']['RS2014NET'] == str(tools_ok)
    assert ctx['rsbuild'].name == 'RsBuild.dll'
    assert 'Wwise: C:/Wwise' in capsys.readouterr().out


def test_setup_missing_python_package(cfg, ctx, monkeypatch):
    real = __import__

    def fake(name, *a, **k):
        if name == 'librosa':
            raise ImportError(name)
        return real(name, *a, **k)
    monkeypatch.setattr('builtins.__import__', fake)
    with pytest.raises(MA.Stop) as e:
        MA.step_setup(cfg, ctx)
    assert 'librosa' in str(e.value)
    assert 'pip install -r requirements.txt' in str(e.value)


def test_setup_without_dotnet_or_with_an_old_sdk(cfg, ctx, tools_ok, monkeypatch):
    monkeypatch.setattr(MA, 'find_dotnet', lambda: None)
    with pytest.raises(MA.Stop) as e:
        MA.step_setup(cfg, ctx)
    assert '.NET 10 SDK is missing' in str(e.value)
    monkeypatch.setattr(MA, 'find_dotnet', lambda: 'dotnet')

    class Old:
        stdout = '8.0.100 [x]\n'
    monkeypatch.setattr(MA.subprocess, 'run', lambda *a, **k: Old())
    with pytest.raises(MA.Stop) as e:
        MA.step_setup(cfg, ctx)
    assert 'too old' in str(e.value)


def test_setup_clones_the_repository_when_missing(cfg, ctx, tools_ok, monkeypatch, tmp_path):
    import shutil
    shutil.rmtree(tools_ok / 'samples')
    rec = Recorder()
    monkeypatch.setattr(MA, 'run', rec)
    MA.step_setup(cfg, ctx)
    assert rec.calls[0][:4] == ['git', 'clone', '--depth', '1']
    assert rec.calls[0][4] == 'https://git/repo'


def test_setup_fetches_the_pinned_commit_when_missing(cfg, ctx, tools_ok, monkeypatch):
    import shutil
    shutil.rmtree(tools_ok / 'samples')
    cfg['rocksmith']['rocksmith2014net_commit'] = 'abc123'
    rec = Recorder()
    monkeypatch.setattr(MA, 'run', rec)
    MA.step_setup(cfg, ctx)
    c = str(tools_ok)
    assert rec.calls[:4] == [['git', 'init', c], ['git', '-C', c, 'remote', 'add', 'origin', 'https://git/repo'],
                             ['git', '-C', c, 'fetch', '--depth', '1', 'origin', 'abc123'],
                             ['git', '-C', c, 'checkout', '--detach', 'FETCH_HEAD']]
    monkeypatch.setattr(MA, 'run', Recorder(rc=1))
    with pytest.raises(MA.Stop) as e:
        MA.step_setup(cfg, ctx)
    assert 'rocksmith2014net_commit' in str(e.value)
    assert 'rocksmith2014net_repo' in str(e.value)


def _existing_clone_at(monkeypatch, tools_ok, head):
    (tools_ok / '.git').mkdir(exist_ok=True)
    monkeypatch.setattr(MA.shutil, 'which', lambda n: 'git')
    calls = []

    def fake(cmd, **kw):
        calls.append(cmd)
        if cmd[0] == 'git':
            return SimpleNamespace(stdout=head + '\n', returncode=0)
        return SimpleNamespace(stdout='10.0.100 [x]\n', returncode=0)
    monkeypatch.setattr(MA.subprocess, 'run', fake)
    return calls


def test_setup_warns_about_an_existing_clone_at_another_commit(cfg, ctx, tools_ok, monkeypatch, capsys):
    cfg['rocksmith']['rocksmith2014net_commit'] = 'abc123'
    calls = _existing_clone_at(monkeypatch, tools_ok, 'def456')
    MA.step_setup(cfg, ctx)
    out = capsys.readouterr().out
    assert 'WARNING' in out
    assert 'def456' in out
    assert 'abc123' in out
    assert 'checkout --detach FETCH_HEAD' in out
    assert not any(c[:2] == ['git', 'checkout'] or 'checkout' in c for c in calls)


def test_setup_is_silent_for_a_clone_at_the_pinned_commit_or_without_pin(cfg, ctx, tools_ok, monkeypatch, capsys):
    cfg['rocksmith']['rocksmith2014net_commit'] = 'abc123'
    _existing_clone_at(monkeypatch, tools_ok, 'abc123')
    MA.step_setup(cfg, ctx)
    assert 'is at' not in capsys.readouterr().out
    del cfg['rocksmith']['rocksmith2014net_commit']
    _existing_clone_at(monkeypatch, tools_ok, 'def456')
    MA.step_setup(cfg, ctx)
    assert 'is at' not in capsys.readouterr().out


def test_setup_clone_problems(cfg, ctx, tools_ok, monkeypatch):
    import shutil
    shutil.rmtree(tools_ok / 'samples')
    monkeypatch.setattr(MA.shutil, 'which', lambda n: None)
    with pytest.raises(MA.Stop) as e:
        MA.step_setup(cfg, ctx)
    assert 'git is missing' in str(e.value)
    monkeypatch.setattr(MA.shutil, 'which', lambda n: 'git')
    monkeypatch.setattr(MA, 'run', Recorder(rc=1))
    with pytest.raises(MA.Stop) as e:
        MA.step_setup(cfg, ctx)
    assert 'rocksmith.rocksmith2014net_repo' in str(e.value)


def test_setup_relative_clone_dir_and_missing_wwise(cfg, ctx, tools_ok, monkeypatch, capsys):
    monkeypatch.delenv('RS2014NET')
    monkeypatch.delenv('WWISEROOT')
    monkeypatch.setattr(MA.glob, 'glob', lambda p: [])
    cfg['rocksmith']['rocksmith2014net_dir'] = str(tools_ok.relative_to(tools_ok.parent))
    monkeypatch.setattr(MA.config, 'ROOT', tools_ok.parent)
    MA.step_setup(cfg, ctx)
    assert 'WARNING: Wwise' in capsys.readouterr().out


def test_setup_builds_the_console_builder_once(cfg, ctx, tools_ok, monkeypatch, tmp_path):
    (tmp_path / 'RsBuild' / 'bin' / 'Release' / 'net10.0' / 'RsBuild.dll').unlink()
    calls = []

    def fake(cmd, **kw):
        calls.append(cmd)
        return SimpleNamespace(stdout='10.0.1 [x]', returncode=0)
    monkeypatch.setattr(MA.subprocess, 'run', fake)
    MA.step_setup(cfg, ctx)
    assert any(c[1:4] == ['build', '-c', 'Release'] for c in calls)
    monkeypatch.setattr(MA.subprocess, 'run', lambda cmd, **kw: SimpleNamespace(stdout='10.0.1', returncode=1 if cmd[1] == 'build' else 0))
    with pytest.raises(MA.Stop) as e:
        MA.step_setup(cfg, ctx)
    assert 'RsBuild failed' in str(e.value)


# ------------------------------------------------------------------------------------------- pdf

class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_download(tmp_path, monkeypatch):
    monkeypatch.setattr(MA.urllib.request, 'urlopen', lambda req, timeout=None: Resp(b'%PDF-1.7 ' + b'x' * 3_000_000))
    dst = tmp_path / 'a.pdf'
    MA.download('https://x', dst)
    assert dst.read_bytes().startswith(b'%PDF-')
    assert not (tmp_path / 'a.part').exists()
    monkeypatch.setattr(MA.urllib.request, 'urlopen', lambda req, timeout=None: Resp(b'<html>not found</html>'))
    with pytest.raises(IOError):
        MA.download('https://x', tmp_path / 'b.pdf')
    assert not (tmp_path / 'b.part').exists()
    assert not (tmp_path / 'b.pdf').exists()


def test_step_pdf(cfg, ctx, monkeypatch, tmp_path, capsys):
    got = []

    def fake_download(url, dst):
        got.append(url)
        dst.write_bytes(b'%PDF-' + b'x' * 200_000)
    monkeypatch.setattr(MA, 'download', fake_download)
    MA.step_pdf(cfg, ctx)
    assert got == ['https://x/H.pdf']
    assert 'MB saved' in capsys.readouterr().out
    MA.step_pdf(cfg, ctx)                                             # already there
    assert got == ['https://x/H.pdf']
    assert 'is there' in capsys.readouterr().out
    ctx['force'] = True
    MA.step_pdf(cfg, ctx)
    assert len(got) == 2


def test_step_pdf_download_failure_names_the_setting(cfg, ctx, monkeypatch):
    def boom(url, dst):
        raise OSError('404')
    monkeypatch.setattr(MA, 'download', boom)
    with pytest.raises(MA.Stop) as e:
        MA.step_pdf(cfg, ctx)
    assert 'scores.H.url' in str(e.value)
    assert 'https://page' in str(e.value)


# ------------------------------------------------------------------------------------------- extract

def test_step_extract(cfg, ctx, monkeypatch, tmp_path):
    out = tmp_path / 'data' / f'V{MA.config.version()}' / 'musicxml_H'

    def fake_run(cmd, **kw):
        out.mkdir(parents=True, exist_ok=True)
        for n in range(1, 4):
            (out / f'{n:03d}_x.musicxml').write_text('x')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(MA, 'run', fake_run)
    MA.step_extract(cfg, ctx)
    called = []
    monkeypatch.setattr(MA, 'run', lambda *a, **k: called.append(a))
    MA.step_extract(cfg, ctx)                                         # three files are there: skipped
    assert called == []


def test_step_extract_prints_the_edition_note_and_stops_on_a_short_result(cfg, ctx, monkeypatch, capsys):
    ctx['langs'] = ['E']
    monkeypatch.setattr(MA, 'run', lambda *a, **k: SimpleNamespace(returncode=0))
    with pytest.raises(MA.Stop) as e:
        MA.step_extract(cfg, ctx)
    assert 'produced 0 of 3 songs' in str(e.value)
    assert 'NOTE (E): no chords' in capsys.readouterr().out
    monkeypatch.setattr(MA, 'run', lambda *a, **k: SimpleNamespace(returncode=1))
    with pytest.raises(MA.Stop):
        MA.step_extract(cfg, ctx)


# ------------------------------------------------------------------------------------------- leadsheets

@pytest.fixture
def lead(cfg, monkeypatch, tmp_path):
    import svg_lead
    state = {'fresh': False}
    monkeypatch.setattr(svg_lead, 'catalogue_fresh', lambda jwpubs, data=None: state['fresh'])
    cfg['jwpub'] = {'dir': 'jwpub', 'file_pattern': 'sjj_{lang}.jwpub'}
    return state


def test_lead_numbers_are_the_lead_sheets_among_the_selection(ctx):
    assert MA.lead_numbers(ctx) == list(range(152, 165))
    ctx['songs'] = ['136', '150-153', '164']
    assert MA.lead_numbers(ctx) == [152, 153, 164]
    ctx['songs'] = ['5']
    assert MA.lead_numbers(ctx) == []


def test_step_leadsheets_builds_the_catalogue_then_reads_the_songs_and_skips_finished_work(cfg, ctx, lead, monkeypatch, tmp_path, capsys, web_texts):
    got, downloads = [], []
    monkeypatch.setattr(MA.jwpub_align, 'download_jwpub_for', lambda jw, lang, data: downloads.append(lang))

    def fake_run(cmd, **kw):
        got.append(Path(str(cmd[1])).name)
        if Path(str(cmd[1])).name == 'svg_lead.py':
            lead['fresh'] = True
        else:
            out, review = Path(str(cmd[cmd.index('-o') + 1])), Path(str(cmd[cmd.index('--review') + 1]))
            out.mkdir(parents=True, exist_ok=True)
            review.mkdir(parents=True, exist_ok=True)
            for n in range(152, 165):
                (out / f'{n}_x.musicxml').write_text('x')
            (review / 'index.html').write_text('x')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(MA, 'run', fake_run)
    MA.step_leadsheets(cfg, ctx)
    assert downloads == ['H', 'E', 'X']
    assert web_texts == [(lang, list(range(152, 165)), {'force': False}) for lang in 'HEX']
    assert got == ['svg_lead.py', 'leadsheet.py']
    assert 'index.html' in capsys.readouterr().out
    MA.step_leadsheets(cfg, ctx)                                      # everything is there
    assert got == ['svg_lead.py', 'leadsheet.py']
    assert '13 lead sheets are there' in capsys.readouterr().out
    ctx['songs'] = ['5']
    MA.step_leadsheets(cfg, ctx)
    assert 'no lead sheet' in capsys.readouterr().out


def test_step_leadsheets_also_reads_the_hungarian_score_for_another_language(cfg, ctx, lead, monkeypatch, capsys, web_texts):
    """German 156 has another melody than the tapped Hungarian one: a German-only run needs the Hungarian score too."""
    monkeypatch.setattr(MA.jwpub_align, 'download_jwpub_for', lambda *a: None)
    lead['fresh'] = True
    runs = []

    def fake_run(cmd, **kw):
        cmd = [str(c) for c in cmd]
        runs.append((cmd[cmd.index('--lang') + 1], '--review' in cmd, cmd[cmd.index('--songs') + 1:]))
        out = Path(cmd[cmd.index('-o') + 1])
        out.mkdir(parents=True, exist_ok=True)
        (out / '156_x.musicxml').write_text('x')
        if '--review' in cmd:
            review = Path(cmd[cmd.index('--review') + 1])
            review.mkdir(parents=True, exist_ok=True)
            (review / 'index.html').write_text('x')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(MA, 'run', fake_run)
    ctx.update(langs=['X'], songs=['156'], force=False)
    MA.step_leadsheets(cfg, ctx)
    assert runs == [('X', True, ['156']), ('H', False, ['156'])]
    assert 'H: look at' not in capsys.readouterr().out
    MA.step_leadsheets(cfg, ctx)                                      # both are there, H without its pictures
    assert len(runs) == 2
    assert '  H: 1 lead sheets are there\n' in capsys.readouterr().out
    ctx['force'] = True
    MA.step_leadsheets(cfg, ctx)
    assert [r[:2] for r in runs[2:]] == [('X', True), ('H', False)]


def test_step_leadsheets_stops_when_a_jwpub_or_the_reader_fails(cfg, ctx, lead, monkeypatch, tmp_path):
    def boom(jw, lang, data):
        raise OSError('404')
    monkeypatch.setattr(MA.jwpub_align, 'download_jwpub_for', boom)
    with pytest.raises(MA.Stop) as e:
        MA.step_leadsheets(cfg, ctx)
    assert 'jwpub.H.url' in str(e.value)
    monkeypatch.setattr(MA.jwpub_align, 'download_jwpub_for', lambda *a: None)
    monkeypatch.setattr(MA, 'run', lambda *a, **k: SimpleNamespace(returncode=1))
    with pytest.raises(MA.Stop) as e:
        MA.step_leadsheets(cfg, ctx)
    assert 'svg_lead.py' in str(e.value)
    lead['fresh'] = True
    with pytest.raises(MA.Stop) as e:
        MA.step_leadsheets(cfg, ctx)
    assert 'lead sheets of the H jwpub failed' in str(e.value)


def test_step_text_fetches_the_selected_songs_of_every_language(cfg, ctx, web_texts, monkeypatch):
    ctx['langs'] = ['H', 'E']
    MA.step_text(cfg, ctx)
    assert web_texts == [(lang, [1, 2, 3], {'force': False}) for lang in 'HE']
    ctx['force'] = True
    MA.step_text(cfg, ctx)
    assert web_texts[-1][2]['force'] is True


def test_step_text_stops_with_the_failed_songs_and_the_remedy(cfg, ctx, monkeypatch):
    def boom(cfg, data, lang, songs, **kw):
        raise MA.webtext.WebTextError(f'1 song(s) failed for language {lang}: song 2: no docid')
    monkeypatch.setattr(MA.webtext, 'fetch_all', boom)
    ctx['langs'] = ['H', 'E']
    with pytest.raises(MA.Stop) as e:
        MA.step_text(cfg, ctx)
    msg = str(e.value)
    assert 'language H' in msg
    assert 'language E' in msg
    assert 'song 2' in msg
    assert 'EPUB' in msg
    assert 'text.epub_api' in msg
    assert 'sjj_config.json' in msg


def test_text_is_a_step_after_mp3_and_before_align():
    assert MA.STEPS.index('mp3') < MA.STEPS.index('text') < MA.STEPS.index('align')
    assert MA.FUNCS['text'] is MA.step_text


# ------------------------------------------------------------------------------------------- mp3, align, check, build

def test_mp3_dir(cfg, tmp_path):
    assert MA.mp3_dir(cfg) == tmp_path / 'data' / 'mp3'


def test_step_mp3(cfg, ctx, monkeypatch, tmp_path, capsys):
    d = tmp_path / 'data' / 'mp3'
    d.mkdir(parents=True)
    rec = Recorder()
    monkeypatch.setattr(MA, 'run', rec)
    MA.step_mp3(cfg, ctx)                                             # nothing downloaded yet
    assert rec.calls[0][1].endswith('download_mp3.py')
    assert rec.calls[0][2:] == ['--max-song', '3']
    ctx['songs'] = ['2-3']
    ctx['nums'] = [2, 3]
    MA.step_mp3(cfg, ctx)
    assert rec.calls[1][2:] == ['2', '3']
    for n in (2, 3):
        (d / f'sjjm_H_{n:03d}.mp3').write_text('x')
    (d / 'manifest.json').write_text('{}')
    MA.step_mp3(cfg, ctx)
    assert len(rec.calls) == 2
    assert '2 recordings are there' in capsys.readouterr().out
    ctx['force'] = True
    MA.step_mp3(cfg, ctx)
    assert len(rec.calls) == 3


def test_step_mp3_failure(cfg, ctx, monkeypatch):
    monkeypatch.setattr(MA, 'run', Recorder(rc=1))
    with pytest.raises(MA.Stop) as e:
        MA.step_mp3(cfg, ctx)
    assert 'recordings.api' in str(e.value)
    assert 'https://rec' in str(e.value)


def tap_file(cfg, n):
    path = MA.marks_file(cfg, n)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('  1  00:01.000  (1.000 s)' + chr(10), encoding='utf-8')


def generate(cfg, lang, nums):
    for n in nums:
        d = MA.config.gen_dir(cfg) / 'rs' / lang / f'{n:03d}'
        d.mkdir(parents=True, exist_ok=True)
        (d / f'{n:03d}_report.json').write_text('{}', encoding='utf-8')


# ------------------------------------------------------------------------------------------- beat

def beat_files(tmp_path, nums, beat_for=(), stem_for=None):
    """Recordings for `nums`, an up-to-date beat file for the songs of `beat_for` and an up-to-date bass stem for
    the songs of `stem_for` (default: the same songs)."""
    d = tmp_path / 'data' / 'mp3'
    d.mkdir(parents=True, exist_ok=True)
    for n in nums:
        (d / f'sjjm_H_{n:03d}.mp3').write_bytes(b'mp3 %d' % n)
    for n in beat_for:
        write_beat(d, n)
    for n in (beat_for if stem_for is None else stem_for):
        write_stem(d, n)
    return d


def write_stem(d, n):
    import numpy as np
    import bass_stem
    bass_stem.write_stem(d, 'H', n, np.zeros(2205))


def write_beat(d, n):
    import json
    import beat_tightness as BT
    f = {'presence': 0.01, 'rate': 1.0, 'stick': 3.0, 'regularity': 0.5}
    r = {'file': f'sjjm_H_{n:03d}.mp3', 'mp3_sha256': BT.mp3_sha256(d / f'sjjm_H_{n:03d}.mp3'),
         'demucs_model': BT.DEMUCS_MODEL, 'demucs_shifts': BT.DEMUCS_SHIFTS, 'hpss': dict(f), 'demucs': dict(f), 'score': 0}
    BT.beat_path(d, 'H', n).write_text(json.dumps(r), encoding='utf-8')


def test_beat_python(cfg, monkeypatch, tmp_path):
    monkeypatch.setattr(MA.os, 'name', 'nt')
    assert MA.beat_python(cfg) == MA.config.ROOT / MA.DEFAULT_BEAT_PYTHON
    py = tmp_path / 'py.exe'
    cfg['beat'] = {'python': str(py)}
    assert MA.beat_python(cfg) == py
    cfg['beat'] = {'python': 'venv/Scripts/python.exe'}
    monkeypatch.setattr(MA.os, 'name', 'posix')
    assert MA.beat_python(cfg) == MA.config.ROOT / 'venv' / 'bin' / 'python'
    monkeypatch.setattr(MA.os, 'name', 'nt')
    assert MA.beat_python(cfg) == MA.config.ROOT / 'venv' / 'Scripts' / 'python.exe'


def test_stale_beat_songs(cfg, tmp_path):
    d = beat_files(tmp_path, [1, 2, 3], beat_for=[1, 2])
    (d / 'sjjm_H_002.mp3').write_bytes(b'another recording')          # its beat file is outdated now
    (d / 'sjjm_H_003.mp3').unlink()
    assert MA.stale_beat_songs(cfg, [1, 2, 3, 4]) == ([2], [3, 4])


def test_beat_files_and_stems_of_other_demucs_settings_are_outdated(cfg, tmp_path):
    import json
    d = beat_files(tmp_path, [1, 2, 3], beat_for=[1, 2, 3])
    for n, change in ((1, {'demucs_shifts': None}), (2, {'demucs_model': 'mdx_extra'}), (3, {})):
        for f in (d / f'sjjm_H_{n:03d}_beat.json', d / f'sjjm_H_{n:03d}_bass.json'):
            doc = json.loads(f.read_text(encoding='utf-8'))
            doc.update(change)
            doc = {k: v for k, v in doc.items() if v is not None}  # None: the key is missing (made before shifts 0)
            f.write_text(json.dumps(doc), encoding='utf-8')
    assert MA.stale_beat_songs(cfg, [1, 2, 3]) == ([1, 2], [])
    assert MA.stale_stem_songs(cfg, [1, 2, 3]) == [1, 2]


def test_step_beat_all_up_to_date_needs_no_demucs(cfg, ctx, monkeypatch, tmp_path, capsys):
    beat_files(tmp_path, [1, 2, 3], beat_for=[1, 2, 3])
    cfg['beat'] = {'python': str(tmp_path / 'missing.exe')}
    rec = Recorder()
    monkeypatch.setattr(MA, 'run', rec)
    monkeypatch.setattr(MA.subprocess, 'run', rec)
    MA.step_beat(cfg, ctx)
    out = capsys.readouterr().out
    assert rec.calls == []
    assert '3 beat tightness files are up to date' in out
    assert 'song_beat_scores.json (the scores the tap apps correct the taps with) rewritten' in out
    import beat_tightness
    assert set(beat_tightness.load_song_scores()) == {1, 2, 3}
    MA.step_beat(cfg, ctx)
    assert 'rewritten' not in capsys.readouterr().out                 # unchanged: the table is left alone


def test_step_beat_without_the_demucs_python_stops(cfg, ctx, monkeypatch, tmp_path):
    beat_files(tmp_path, [1, 2], beat_for=[1])
    cfg['beat'] = {'python': str(tmp_path / 'missing.exe')}
    monkeypatch.setattr(MA, 'run', Recorder())
    with pytest.raises(MA.Stop) as e:
        MA.step_beat(cfg, ctx)
    msg = str(e.value)
    assert 'missing.exe' in msg
    assert '"beat.python"' in msg
    assert 'pip install demucs' in msg


def test_step_beat_demucs_not_importable_stops(cfg, ctx, monkeypatch, tmp_path):
    beat_files(tmp_path, [1, 2, 3])
    py = tmp_path / 'py.exe'
    py.write_text('')
    cfg['beat'] = {'python': str(py)}
    monkeypatch.setattr(MA.subprocess, 'run',
                        lambda cmd, **kw: SimpleNamespace(returncode=1, stderr='Trace\nModuleNotFoundError: demucs'))
    with pytest.raises(MA.Stop) as e:
        MA.step_beat(cfg, ctx)
    assert 'ModuleNotFoundError: demucs' in str(e.value)
    assert 'venv' in str(e.value)
    monkeypatch.setattr(MA.subprocess, 'run', lambda cmd, **kw: SimpleNamespace(returncode=1, stderr=''))
    with pytest.raises(MA.Stop):
        MA.step_beat(cfg, ctx)


def test_step_beat_analyses_only_the_stale_songs_in_one_call(cfg, ctx, monkeypatch, tmp_path, capsys):
    d = beat_files(tmp_path, [1, 2], beat_for=[2])
    py = tmp_path / 'py.exe'
    py.write_text('')
    cfg['beat'] = {'python': str(py)}
    probe = Recorder()
    monkeypatch.setattr(MA.subprocess, 'run', probe)

    def analyse(cmd, **kw):
        calls.append([str(c) for c in cmd])
        for n in map(int, cmd[cmd.index('--songs') + 1:cmd.index('--data')]):
            write_beat(d, n)
            write_stem(d, n)
        return SimpleNamespace(returncode=0)
    calls = []
    monkeypatch.setattr(MA, 'run', analyse)
    MA.step_beat(cfg, ctx)
    out = capsys.readouterr().out
    assert probe.calls[0][1:] == ['-c', 'import demucs, librosa, soundfile']
    assert len(calls) == 1
    assert calls[0][0] == str(py)
    assert calls[0][1].endswith('beat_tightness.py')
    assert calls[0][2:] == ['--songs', '1', '--data', str(tmp_path / 'data'), '--lang', 'H', '--bass-stem']
    assert 'without a recording (skipped): [3]' in out
    assert '1 beat tightness files written' in out
    assert out.index('Beat tightness analysis of 1 recordings') < out.index('1 beat tightness files written')
    import beat_tightness
    assert set(beat_tightness.load_song_scores()) == {1, 2}


def beat_env(cfg, monkeypatch, tmp_path, python=True, **beat):
    """A Demucs 'venv' (or none) and a recorder of the beat_tightness.py call, which writes what it was asked for."""
    py = tmp_path / 'py.exe'
    if python:
        py.write_text('')
    cfg['beat'] = {'python': str(py), **beat}
    monkeypatch.setattr(MA.subprocess, 'run', Recorder())
    calls = []

    def analyse(cmd, **kw):
        calls.append([str(c) for c in cmd])
        d = tmp_path / 'data' / 'mp3'
        for n in map(int, cmd[cmd.index('--songs') + 1:cmd.index('--data')]):
            if not MA.beat_tightness.beat_path(d, 'H', n).exists():
                write_beat(d, n)
            if '--bass-stem' in cmd:
                write_stem(d, n)
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(MA, 'run', analyse)
    return calls


def test_step_beat_missing_stem_of_an_up_to_date_beat_file_is_made(cfg, ctx, monkeypatch, tmp_path, capsys):
    beat_files(tmp_path, [1, 2], beat_for=[1, 2], stem_for=[2])
    calls = beat_env(cfg, monkeypatch, tmp_path)
    MA.step_beat(cfg, ctx)
    out = capsys.readouterr().out
    assert len(calls) == 1
    assert calls[0][2:4] == ['--songs', '1']
    assert '--bass-stem' in calls[0]
    assert '1 recordings without an up-to-date bass stem' in out
    assert 'and 1 bass stems' in out
    calls.clear()
    MA.step_beat(cfg, ctx)                                    # now everything is up to date: nothing is redone
    assert calls == []
    assert 'up to date' in capsys.readouterr().out


def test_step_beat_outdated_stem_is_made_again(cfg, ctx, monkeypatch, tmp_path):
    d = beat_files(tmp_path, [1], beat_for=[1])
    (d / 'sjjm_H_001.mp3').write_bytes(b'a new recording')    # the stem (and the beat file) belong to the old one
    write_beat(d, 1)
    calls = beat_env(cfg, monkeypatch, tmp_path)
    MA.step_beat(cfg, ctx)
    assert len(calls) == 1


def test_step_beat_bass_stem_false_makes_none(cfg, ctx, monkeypatch, tmp_path, capsys):
    beat_files(tmp_path, [1, 2], beat_for=[1, 2], stem_for=[])
    calls = beat_env(cfg, monkeypatch, tmp_path, bass_stem=False)
    MA.step_beat(cfg, ctx)
    assert calls == []
    assert 'bass stem' not in capsys.readouterr().out
    beat_files(tmp_path, [3])                                 # a stale beat file: analysed without the stem flag
    ctx['nums'] = [1, 2, 3]
    MA.step_beat(cfg, ctx)
    assert len(calls) == 1
    assert '--bass-stem' not in calls[0]


def test_step_beat_without_the_venv_reports_the_missing_stems_and_goes_on(cfg, ctx, monkeypatch, tmp_path, capsys):
    beat_files(tmp_path, [1, 2], beat_for=[1, 2], stem_for=[])
    calls = beat_env(cfg, monkeypatch, tmp_path, python=False)
    MA.step_beat(cfg, ctx)
    out = capsys.readouterr().out
    assert calls == []
    assert '2 recordings without an up-to-date bass stem' in out
    assert 'WARNING' in out
    assert 'the 2 bass stems are not made' in out


def test_stale_stem_songs(cfg, tmp_path):
    beat_files(tmp_path, [1, 2, 3], beat_for=[1, 2], stem_for=[1])
    assert MA.stale_stem_songs(cfg, [1, 2, 3, 4]) == [2, 3]
    assert MA.bass_stem_wanted(cfg) is True
    cfg['beat'] = {'bass_stem': False}
    assert MA.bass_stem_wanted(cfg) is False


def packages_file(cfg, tmp_path, monkeypatch, packages):
    import json
    monkeypatch.delenv(MA.packages.FORCE_DEFAULT_ENV, raising=False)                     # conftest forces the default packages
    f = tmp_path / 'packages.json'
    f.write_text(json.dumps({'version': MA.packages.VERSION, 'packages': packages}), encoding='utf-8')
    cfg.setdefault('rocksmith', {})['packages_file'] = str(f)
    return f


def test_bass_stems_are_made_only_for_packages_that_need_them(cfg, ctx, monkeypatch, tmp_path, capsys):
    beat_files(tmp_path, [1, 2, 3], beat_for=[1, 2, 3])                   # no stem at all
    cfg['beat'] = {'python': str(tmp_path / 'missing.exe')}               # Demucs is not needed either
    minimum = MA.packages.minimum()['packages']
    packages_file(cfg, tmp_path, monkeypatch, minimum)
    assert MA.stem_variants(cfg) == []
    assert MA.bass_stem_wanted(cfg) is False
    MA.step_beat(cfg, ctx)
    out = capsys.readouterr().out
    assert 'no bass stems: no package needs them' in out
    assert 'WARNING' not in out
    minimum[0]['bass'].append({'variant': 'bass_stem', 'tone': 'bass_default'})
    packages_file(cfg, tmp_path, monkeypatch, minimum)                                 # added later: the next run makes them
    assert MA.stem_variants(cfg) == ['bass_stem']
    assert MA.bass_stem_wanted(cfg) is True


def test_the_stem_variants_of_the_default_packages(cfg, monkeypatch, tmp_path):
    packages_file(cfg, tmp_path, monkeypatch, MA.packages.default()['packages'])
    assert {'bass_stem', 'rhythm_stembass'} <= set(MA.stem_variants(cfg))


def test_a_broken_package_file_stops_the_beat_step(cfg, monkeypatch, tmp_path):
    packages_file(cfg, tmp_path, monkeypatch, []).write_text('{', encoding='utf-8')
    with pytest.raises(MA.Stop, match='package configuration'):
        MA.bass_stem_wanted(cfg)


def test_beat_plan_message_estimates_the_time(cfg, monkeypatch, tmp_path):
    beat_files(tmp_path, [1, 2])
    assert MA.audio_minutes(tmp_path / 'data' / 'mp3' / 'sjjm_H_001.mp3') == MA.BEAT_FALLBACK_MIN   # not real audio
    msg = MA.beat_plan_message(cfg, [1, 2])
    assert '2 recordings (6 min of audio)' in msg
    assert 'about 2 min on the CPU, about 1 min on an NVIDIA card' in msg
    assert 'interrupted' in msg
    monkeypatch.setattr(MA, 'audio_minutes', lambda p: 0.01)
    assert 'about 1 min' in MA.beat_plan_message(cfg, [1])


def test_audio_minutes_reads_the_duration(tmp_path):
    import numpy as np
    import soundfile
    f = tmp_path / 'a.wav'
    soundfile.write(str(f), np.zeros(44100 * 6), 44100)
    assert MA.audio_minutes(f) == pytest.approx(0.1)


def test_step_beat_failed_analysis_stops(cfg, ctx, monkeypatch, tmp_path):
    beat_files(tmp_path, [1, 2, 3])
    py = tmp_path / 'py.exe'
    py.write_text('')
    cfg['beat'] = {'python': str(py)}
    monkeypatch.setattr(MA.subprocess, 'run', Recorder())
    monkeypatch.setattr(MA, 'run', Recorder())               # exits 0 but writes nothing
    with pytest.raises(MA.Stop) as e:
        MA.step_beat(cfg, ctx)
    assert 'still missing: [1, 2, 3]' in str(e.value)


# ------------------------------------------------------------------------------------------- taps

def test_marks_file_and_the_song_lists(cfg):
    assert MA.marks_file(cfg, 7).name == 'sjjm_H_007_marks.txt'
    tap_file(cfg, 1)
    tap_file(cfg, 3)
    assert MA.tapped_songs(cfg, [1, 2, 3]) == [1, 3]
    generate(cfg, 'H', [2])
    assert MA.generated_songs(cfg, 'H', [1, 2, 3]) == [2]


def test_step_jwpub(cfg, ctx, monkeypatch, capsys, tmp_path):
    cfg['jwpub'] = {'dir': 'jwpub', 'file_pattern': 'sjj_{lang}.jwpub', 'H': {'url': 'https://j', 'source_page': 'https://p'}}
    got = []
    monkeypatch.setattr(MA.jwpub_align, 'download_jwpub_for', lambda jw, lang, data, force=False: got.append((lang, force)) or tmp_path / 'sjj_H.jwpub')
    MA.step_jwpub(cfg, ctx)
    assert got == [('H', False)]
    assert 'sjj_H.jwpub downloaded' in capsys.readouterr().out
    import io, zipfile
    there = MA.config.data_dir(cfg) / 'jwpub' / 'sjj_H.jwpub'
    there.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(there, 'w') as z:
        z.writestr('contents', b'x')
    MA.step_jwpub(cfg, ctx)
    assert 'sjj_H.jwpub is there' in capsys.readouterr().out
    ctx['force'] = True
    MA.step_jwpub(cfg, ctx)
    assert got[-1] == ('H', True)
    assert 'sjj_H.jwpub downloaded' in capsys.readouterr().out
    ctx['force'] = False

    def boom(jw, lang, data, force=False):
        raise OSError('404')
    monkeypatch.setattr(MA.jwpub_align, 'download_jwpub_for', boom)
    with pytest.raises(MA.Stop) as e:
        MA.step_jwpub(cfg, ctx)
    assert 'jwpub.H.url' in str(e.value)
    assert '404' in str(e.value)


def test_step_taps_reports_the_songs_without_taps(cfg, ctx, capsys):
    tap_file(cfg, 2)
    MA.step_taps(cfg, ctx)
    out = capsys.readouterr().out
    assert '1 of 3 songs have a tap file' in out
    assert 'without taps (skipped by the next steps): [1, 3]' in out
    ctx['nums'] = list(range(1, 100))
    MA.step_taps(cfg, ctx)
    assert '98 songs without taps' in capsys.readouterr().out


def test_step_align_runs_only_the_tapped_songs(cfg, ctx, monkeypatch):
    rec = Recorder()
    monkeypatch.setattr(MA, 'run', rec)
    tap_file(cfg, 1)
    tap_file(cfg, 3)
    MA.step_align(cfg, ctx)
    cmd = rec.calls[0]
    assert cmd[-2:] == ['1', '3']
    assert '--all' not in cmd
    assert cmd[cmd.index('--jobs') + 1] == '3'
    debug = rec.calls[1]                                   # the per-song tap debug pages, same songs
    assert debug[1].endswith('tap_check.py')
    assert debug[-2:] == ['1', '3']
    assert '--with-marks' not in debug
    rec = Recorder(rc=2)
    monkeypatch.setattr(MA, 'run', rec)
    with pytest.raises(MA.Stop) as e:
        MA.step_align(cfg, ctx)
    assert 'RESULTS.md' in str(e.value)
    assert len(rec.calls) == 2                             # debug pages written even when the alignment failed


def test_step_align_passes_force_only_when_forced(cfg, ctx, monkeypatch):
    rec = Recorder()
    monkeypatch.setattr(MA, 'run', rec)
    tap_file(cfg, 1)
    MA.step_align(cfg, ctx)
    assert '--force' not in rec.calls[0]
    ctx['force'] = True
    MA.step_align(cfg, ctx)
    assert '--force' in rec.calls[2]


def test_step_align_without_any_tap_file_explains_how_to_tap(cfg, ctx, monkeypatch):
    rec = Recorder()
    monkeypatch.setattr(MA, 'run', rec)
    with pytest.raises(MA.Stop) as e:
        MA.step_align(cfg, ctx)
    assert 'Tap File column' in str(e.value)
    assert not rec.calls


def test_step_check(cfg, ctx, monkeypatch):
    ctx.update(dotnet='dotnet', rsbuild=Path('RsBuild.dll'), env={})
    generate(cfg, 'H', [1, 2, 3])
    rec = Recorder()
    monkeypatch.setattr(MA, 'run', rec)
    seen = []
    monkeypatch.setattr(MA.subprocess, 'run', lambda cmd, **kw: seen.append(cmd) or SimpleNamespace(returncode=0))
    MA.step_check(cfg, ctx)
    assert rec.calls[0][1].endswith('check_rs.py')
    assert rec.calls[1][1].endswith('make_projects.py')
    assert seen[0][:3] == ['dotnet', 'RsBuild.dll', '--check']
    assert len(seen[0]) == 6


def test_step_check_without_generated_songs_does_nothing(cfg, ctx, monkeypatch, capsys):
    ctx.update(dotnet='dotnet', rsbuild=Path('RsBuild.dll'), env={})
    rec = Recorder()
    monkeypatch.setattr(MA, 'run', rec)
    MA.step_check(cfg, ctx)
    assert not rec.calls
    assert 'nothing to check' in capsys.readouterr().out


def test_step_check_failures(cfg, ctx, monkeypatch):
    ctx.update(dotnet='dotnet', rsbuild=Path('RsBuild.dll'), env={})
    generate(cfg, 'H', [1, 2, 3])
    monkeypatch.setattr(MA.subprocess, 'run', lambda cmd, **kw: SimpleNamespace(returncode=1))
    monkeypatch.setattr(MA, 'run', lambda cmd, **kw: SimpleNamespace(returncode=0))
    with pytest.raises(MA.Stop) as e:
        MA.step_check(cfg, ctx)
    assert 'checks found problems' in str(e.value)
    monkeypatch.setattr(MA, 'run', lambda cmd, **kw: SimpleNamespace(returncode=1 if 'make_projects.py' in str(cmd[1]) else 0))
    with pytest.raises(MA.Stop) as e:
        MA.step_check(cfg, ctx)
    assert 'DLC Builder projects could not be written; the reason is printed above' in str(e.value)


def test_step_build_without_generated_songs_does_nothing(cfg, ctx, monkeypatch, capsys):
    ctx['env'] = {}
    rec = Recorder()
    monkeypatch.setattr(MA, 'run', rec)
    MA.step_build(cfg, ctx)
    assert not rec.calls
    assert 'nothing to build' in capsys.readouterr().out


def test_step_build(cfg, ctx, monkeypatch, capsys):
    ctx['env'] = {'A': '1'}
    generate(cfg, 'H', [1, 2, 3])
    rec = Recorder()
    monkeypatch.setattr(MA, 'run', rec)
    MA.step_build(cfg, ctx)
    assert rec.calls[0][1].endswith('build_dlc.py')
    assert rec.calls[0][-3:] == ['1', '2', '3']
    assert 'packages:' in capsys.readouterr().out
    monkeypatch.setattr(MA, 'run', Recorder(rc=1))
    with pytest.raises(MA.Stop) as e:
        MA.step_build(cfg, ctx)
    assert 'retry only those' in str(e.value)


# ------------------------------------------------------------------------------------------- main

@pytest.fixture
def steps(monkeypatch, cfg, tmp_path):
    import json
    p = tmp_path / 'cfg.json'
    p.write_text(json.dumps(cfg), encoding='utf-8')
    ran = []
    monkeypatch.setenv('SJJ_CONFIG', 'x')                   # main() sets it: setenv first, so that monkeypatch
    monkeypatch.delenv('SJJ_CONFIG')                        # really restores (removes) it afterwards
    monkeypatch.setattr(MA, 'ENV', dict(MA.ENV))
    for name in list(MA.FUNCS):
        monkeypatch.setitem(MA.FUNCS, name, lambda c, x, name=name: ran.append(name))
    return p, ran


def main_with(monkeypatch, *args):
    monkeypatch.setattr(sys, 'argv', ['make_all.py', *args])
    MA.main()


def test_main_runs_all_steps_in_order(steps, monkeypatch, capsys):
    p, ran = steps
    main_with(monkeypatch, '--config', str(p))
    assert ran == MA.STEPS
    assert 'ready in' in capsys.readouterr().out


def test_main_config_reaches_the_sub_scripts(steps, monkeypatch):
    p, ran = steps
    seen = {}
    monkeypatch.setitem(MA.FUNCS, 'setup', lambda c, x: seen.update(env=MA.ENV.get('SJJ_CONFIG'),
                                                                    os=os.environ.get('SJJ_CONFIG')))
    main_with(monkeypatch, '--config', str(p), '--to-step', 'setup')
    assert seen == {'env': str(p.resolve()), 'os': str(p.resolve())}


def test_main_without_config_leaves_the_variable_alone(steps, monkeypatch):
    p, ran = steps
    assert 'SJJ_CONFIG' not in os.environ


def test_main_step_range_adds_setup_for_the_late_steps(steps, monkeypatch):
    p, ran = steps
    main_with(monkeypatch, '--config', str(p), '--from-step', 'align', '--to-step', 'check')
    assert ran == ['setup', 'align', 'check']
    ran.clear()
    main_with(monkeypatch, '--config', str(p), '--from-step', 'pdf', '--to-step', 'mp3')
    assert ran == ['pdf', 'jwpub', 'extract', 'leadsheets', 'mp3']
    ran.clear()
    main_with(monkeypatch, '--config', str(p), '--from-step', 'mp3', '--to-step', 'taps')
    assert ran == ['mp3', 'text', 'beat', 'taps']


def test_main_passes_songs_languages_and_force(steps, monkeypatch):
    p, ran = steps
    seen = {}
    monkeypatch.setitem(MA.FUNCS, 'setup', lambda c, x: seen.update(x))
    main_with(monkeypatch, '--config', str(p), '--lang', 'H', 'E', '--force', '5-6', '9', '--to-step', 'setup')
    assert seen['langs'] == ['H', 'E']
    assert seen['nums'] == [5, 6, 9]
    assert seen['force']
    assert seen['total'] == 3


def test_main_unknown_language(steps, monkeypatch):
    p, _ = steps
    with pytest.raises(SystemExit) as e:
        main_with(monkeypatch, '--config', str(p), '--lang', 'X')
    assert 'language X has no entry' in str(e.value)


def test_main_stops_with_the_message(steps, monkeypatch, capsys):
    p, ran = steps

    def stop(c, x):
        raise MA.Stop('do this first')
    monkeypatch.setitem(MA.FUNCS, 'mp3', stop)
    with pytest.raises(SystemExit) as e:
        main_with(monkeypatch, '--config', str(p))
    assert e.value.code == 1
    err = capsys.readouterr().err
    assert 'STOPPED in step "mp3"' in err
    assert 'do this first' in err
    assert ran == ['setup', 'pdf', 'jwpub', 'extract', 'leadsheets']


def test_main_help_text_and_choices(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '2000')
    with pytest.raises(SystemExit) as e:
        main_with(monkeypatch, '--help')
    assert e.value.code == 0
    out = capsys.readouterr().out
    assert MA.__doc__.strip() in out          # raw description: line breaks kept
    for text in ('song numbers or ranges (default: all)',
                 'languages (default: "languages" in the settings file)',
                 'settings file (default: sjj_config.json); also passed to the sub-scripts via $SJJ_CONFIG',
                 'redo the downloads / extraction even if the files are there'):
        # whole help text: set off by spaces and ending the line (kills XX...XX wrapping)
        assert re.search(r'(?m)\s\s' + re.escape(text) + r'$', out), text
    assert '{' + ','.join(MA.STEPS) + '}' in out


def test_main_help_on_a_console_that_cannot_show_the_check_marks(monkeypatch):
    out = io.TextIOWrapper(io.BytesIO(), encoding='cp1250')      # a Hungarian Windows console or a pipe
    monkeypatch.setattr(sys, 'stdout', out)
    with pytest.raises(SystemExit) as e:
        main_with(monkeypatch, '--help')
    assert e.value.code == 0
    out.flush()
    text = out.buffer.getvalue().decode('cp1250')
    assert 'click ? / ? in the Tap File column' in text


def test_safe_console_skips_streams_without_reconfigure(monkeypatch):
    monkeypatch.setattr(sys, 'stdout', io.StringIO())
    monkeypatch.setattr(sys, 'stderr', io.StringIO())
    MA.safe_console()                                             # no error


def test_main_rejects_an_unknown_step(steps, monkeypatch, capsys):
    p, ran = steps
    for opt in ('--from-step', '--to-step'):
        with pytest.raises(SystemExit) as e:
            main_with(monkeypatch, '--config', str(p), opt, 'bogus')
        assert e.value.code == 2
    assert 'invalid choice' in capsys.readouterr().err
    assert ran == []


def test_main_default_selection_is_all_songs_plus_lead_sheets(steps, monkeypatch):
    p, ran = steps
    seen = {}
    monkeypatch.setitem(MA.FUNCS, 'setup', lambda c, x: seen.update(x, cfg=c))
    main_with(monkeypatch, '--config', str(p), '--to-step', 'setup')
    assert seen['nums'] == [1, 2, 3] + list(MA.LEAD_SONGS)
    assert seen['songs'] == []
    assert seen['total'] == 3
    assert seen['force'] is False
    assert seen['cfg']['languages'] == seen['langs']
    main_with(monkeypatch, '--config', str(p), '--to-step', 'setup', '2')
    assert seen['nums'] == [2]
    assert seen['songs'] == ['2']


def test_main_build_alone_still_runs_setup_first(steps, monkeypatch):
    p, ran = steps
    main_with(monkeypatch, '--config', str(p), '--from-step', 'build')
    assert ran == ['setup', 'build']
    ran.clear()
    main_with(monkeypatch, '--config', str(p), '--from-step', 'check', '--to-step', 'check')
    assert ran == ['setup', 'check']


def test_main_progress_lines_and_timing(steps, monkeypatch):
    p, ran = steps
    clock = iter(range(1000, 100000, 600))
    monkeypatch.setattr(MA.time, 'time', lambda: next(clock))
    printed = []
    monkeypatch.setattr(MA, 'print', lambda *a, **k: printed.append((a, k)), raising=False)
    main_with(monkeypatch, '--config', str(p), '--to-step', 'setup')
    assert printed == [(('\n== setup (600 s)',), {'flush': True}),
                       (('\nready in 20.0 min',), {})]


# ------------------------------------------------------------------------------- --platforms option

def test_step_build_passes_the_platforms_only_when_given(cfg, ctx, monkeypatch):
    ctx.update(env={}, langs=['H'])
    generate(cfg, 'H', [1, 2])
    rec = Recorder()
    monkeypatch.setattr(MA, 'run', rec)
    gen = str(MA.config.gen_dir(cfg))
    head = [sys.executable, str(MA.HERE / 'build_dlc.py'), '--lang', 'H', '--data', gen]
    for platforms, extra in ((None, []), ('', []), ('pc,mac', ['--platforms', 'pc,mac'])):
        rec.calls.clear()
        ctx['platforms'] = platforms
        MA.step_build(cfg, ctx)
        assert rec.calls == [head + extra + ['1', '2']], platforms
    ctx.pop('platforms')                                    # missing key: build_dlc's own default
    rec.calls.clear()
    MA.step_build(cfg, ctx)
    assert rec.calls == [head + ['1', '2']]


def test_main_passes_the_platforms_option(steps, monkeypatch):
    p, ran = steps
    seen = {}
    monkeypatch.setitem(MA.FUNCS, 'setup', lambda c, x: seen.update(x))
    main_with(monkeypatch, '--config', str(p), '--to-step', 'setup', '--platforms', 'mac')
    assert seen['platforms'] == 'mac'
    main_with(monkeypatch, '--config', str(p), '--to-step', 'setup')
    assert seen['platforms'] is None


def test_main_platforms_help_text(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '2000')
    with pytest.raises(SystemExit):
        main_with(monkeypatch, '--help')
    text = ('package platforms of the build step: pc and/or mac, comma-separated '
            '(default: "platforms" under "rocksmith" in the settings file, else pc)')
    assert re.search(r'(?m)^\s+--platforms PLATFORMS\s+' + re.escape(text) + r'$', capsys.readouterr().out)


def test_main_reports_a_bad_song_number_as_a_usage_error(steps, monkeypatch, capsys):
    p, ran = steps
    with pytest.raises(SystemExit) as e:
        main_with(monkeypatch, '--config', str(p), 'x1')
    assert e.value.code == 2
    assert capsys.readouterr().err.endswith(
        'make_all.py: error: "x1" is not a song number or a range (examples: 24, 1-20)\n')
    assert ran == []


def test_main_reads_the_given_settings_file(steps, monkeypatch):
    import json
    p, ran = steps
    data = json.loads(p.read_text(encoding='utf-8'))
    data.update(languages=['E'], recordings={'songs': 2})
    p.write_text(json.dumps(data), encoding='utf-8')
    seen = {}
    monkeypatch.setitem(MA.FUNCS, 'setup', lambda c, x: seen.update(x))
    main_with(monkeypatch, '--config', str(p), '--to-step', 'setup')
    assert seen['langs'] == ['E']
    assert seen['nums'] == [1, 2] + list(MA.LEAD_SONGS)


def test_step_align_passes_the_bass_short_scale_only_when_set(cfg, ctx, monkeypatch):
    rec = Recorder()
    monkeypatch.setattr(MA, 'run', rec)
    tap_file(cfg, 1)
    MA.step_align(cfg, ctx)
    assert '--bass-short-scale' not in rec.calls[0]
    ctx['bass_short_scale'] = True
    MA.step_align(cfg, ctx)
    assert '--bass-short-scale' in rec.calls[2]


def test_main_passes_the_bass_short_scale_option(steps, monkeypatch):
    p, ran = steps
    seen = {}
    monkeypatch.setitem(MA.FUNCS, 'setup', lambda c, x: seen.update(x))
    main_with(monkeypatch, '--config', str(p), '--to-step', 'setup', '--bass-short-scale')
    assert seen['bass_short_scale'] is True
    main_with(monkeypatch, '--config', str(p), '--to-step', 'setup')
    assert seen['bass_short_scale'] is False
    cfg = MA.config.load()
    cfg['rocksmith']['bass_short_scale'] = True
    monkeypatch.setattr(MA.config, 'load', lambda: cfg)
    main_with(monkeypatch, '--config', str(p), '--to-step', 'setup')
    assert seen['bass_short_scale'] is True


def test_beat_python_environment_variable_wins(monkeypatch, tmp_path):
    monkeypatch.setenv('SJJ_BEAT_PYTHON', str(tmp_path / 'py.exe'))
    assert MA.beat_python({'beat': {'python': 'other/python.exe'}}) == tmp_path / 'py.exe'


def test_step_beat_stops_with_the_union_of_the_missing_beat_files_and_stems(cfg, ctx, monkeypatch, tmp_path):
    d = beat_files(tmp_path, [1, 2], beat_for=[], stem_for=[])
    beat_env(cfg, monkeypatch, tmp_path)

    def partial(cmd, **kw):                                   # exits 0: song 2 gets a beat file only, song 1 a stem only
        write_beat(d, 2)
        write_stem(d, 1)
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(MA, 'run', partial)
    ctx['nums'] = [1, 2]
    with pytest.raises(MA.Stop) as e:
        MA.step_beat(cfg, ctx)
    assert 'still missing: [1, 2]' in str(e.value)


def test_step_beat_stops_on_each_kind_of_failure_alone(cfg, ctx, monkeypatch, tmp_path):
    d = beat_files(tmp_path, [1], beat_for=[], stem_for=[])
    beat_env(cfg, monkeypatch, tmp_path)
    ctx['nums'] = [1]

    def made(rc, beat, stem):
        def analyse(cmd, **kw):
            if beat:
                write_beat(d, 1)
            if stem:
                write_stem(d, 1)
            return SimpleNamespace(returncode=rc)
        return analyse
    for rc, beat, stem in ((1, True, True), (0, False, True), (0, True, False)):
        monkeypatch.setattr(MA, 'run', made(rc, beat, stem))
        with pytest.raises(MA.Stop):
            MA.step_beat(cfg, ctx)
        for f in d.glob('*_beat.json'):
            f.unlink()
        for f in d.glob('*_bass*'):
            f.unlink()


def test_step_beat_done_message_mentions_stems_only_when_made(cfg, ctx, monkeypatch, tmp_path, capsys):
    beat_files(tmp_path, [1], beat_for=[], stem_for=[])
    beat_env(cfg, monkeypatch, tmp_path, bass_stem=False)
    ctx['nums'] = [1]
    MA.step_beat(cfg, ctx)
    line = [x for x in capsys.readouterr().out.splitlines() if 'written next to' in x][0]
    assert line.endswith('commit them (*_beat.json)')
    beat_files(tmp_path, [2], beat_for=[], stem_for=[])
    cfg['beat']['bass_stem'] = True
    ctx['nums'] = [2]
    MA.step_beat(cfg, ctx)
    line = [x for x in capsys.readouterr().out.splitlines() if 'written next to' in x][0]
    assert line.endswith('commit them (*_beat.json) and 1 bass stems (data/mp3, not committed)')


def test_main_help_describes_the_bass_short_scale_option(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '300')
    with pytest.raises(SystemExit):
        main_with(monkeypatch, '--help')
    text = ''.join(capsys.readouterr().out.split())
    assert ''.join(('the bass has a short scale: a four-fret hand span in the low positions of the bass parts '
                    '(default: "bass_short_scale" under "rocksmith" in the settings file, else off)').split()) in text


# ------------------------------------------------------------------------------------------- progress bar

def test_step_weights_count_the_songs_that_have_work(cfg, ctx, monkeypatch):
    ctx['nums'] = [1, 2, 3, 4]
    monkeypatch.setattr(MA, 'stale_beat_songs', lambda c, n: ([2, 3], []))
    monkeypatch.setattr(MA, 'bass_stem_wanted', lambda c: True)
    monkeypatch.setattr(MA, 'stale_stem_songs', lambda c, n: [3, 4])
    w = MA.step_weights(cfg, ctx, ['setup', 'beat', 'align'])
    assert list(w) == ['setup', 'beat', 'align']
    assert w['setup'] == MA.STEP_FIXED['setup']
    assert w['align'] == MA.STEP_FIXED['align'] + MA.STEP_PER_SONG['align'] * 4
    assert w['beat'] == MA.STEP_FIXED['beat'] + MA.BEAT_SECONDS_PER_SONG * 3        # songs 2, 3 and 4 need work
    monkeypatch.setattr(MA, 'bass_stem_wanted', lambda c: False)
    assert MA.step_weights(cfg, ctx, ['beat'])['beat'] == MA.STEP_FIXED['beat'] + MA.BEAT_SECONDS_PER_SONG * 2
    monkeypatch.setattr(MA, 'stale_beat_songs', lambda c, n: ([], []))
    assert MA.step_weights(cfg, ctx, ['beat'])['beat'] == MA.STEP_FIXED['beat']      # nothing to analyse


def test_step_weights_survive_a_failing_guess(cfg, ctx, monkeypatch):
    def boom(c, n):
        raise OSError('no folder')
    monkeypatch.setattr(MA, 'stale_beat_songs', boom)
    w = MA.step_weights(cfg, ctx, ['beat'])
    assert w['beat'] == MA.STEP_FIXED['beat'] + MA.BEAT_SECONDS_PER_SONG * len(ctx['nums'])


def test_part_env_narrows_the_running_steps_window(monkeypatch):
    monkeypatch.setattr(MA, 'ENV', {'A': '1', MA.progress.ENV_VAR: '0.2:0.6', MA.progress.LABEL_VAR: 'Step 1/2'})
    env = MA.part_env(0.5, 1.0, 'x')
    assert MA.progress.window(env) == pytest.approx((0.4, 0.6))
    assert env['A'] == '1' and env[MA.progress.LABEL_VAR] == 'x'
    other = MA.part_env(0.0, 1.0, base={'B': '2'})                    # another base env still gets the step's window
    assert other['B'] == '2' and MA.progress.window(other) == pytest.approx((0.2, 0.6))
    monkeypatch.setattr(MA, 'ENV', {'A': '1'})
    assert MA.part_env(0.0, 0.5) == {'A': '1'}                        # no window: unchanged


def test_main_reports_every_step_in_the_window_part_it_was_given(steps, monkeypatch, capsys):
    p, ran = steps
    monkeypatch.setenv(MA.progress.ENV_VAR, '0:0.5')
    monkeypatch.delenv(MA.progress.LABEL_VAR, raising=False)
    monkeypatch.setattr(MA, 'step_weights', lambda c, x, s: {name: 1.0 for name in s})
    monkeypatch.setattr(MA, 'ENV', dict(MA.ENV, **{MA.progress.ENV_VAR: '0:0.5'}))
    windows = []
    for name in list(MA.FUNCS):
        monkeypatch.setitem(MA.FUNCS, name, lambda c, x, name=name: windows.append(
            (name, MA.progress.window(MA.ENV), MA.ENV[MA.progress.LABEL_VAR])))
    main_with(monkeypatch, '--config', str(p), '--from-step', 'mp3', '--to-step', 'beat')
    lines = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith('##PROGRESS')]
    assert lines == ['##PROGRESS 0.0000 Step 1/3: Recordings', '##PROGRESS 0.1667 Step 2/3: Song texts',
                     '##PROGRESS 0.3333 Step 3/3: Beat analysis and bass stems', '##PROGRESS 0.5000 Ready']
    assert [(n, round(lo, 4), round(hi, 4), t) for n, (lo, hi), t in windows] == [
        ('mp3', 0.0, 0.1667, 'Step 1/3: Recordings'), ('text', 0.1667, 0.3333, 'Step 2/3: Song texts'),
        ('beat', 0.3333, 0.5, 'Step 3/3: Beat analysis and bass stems')]


def test_main_prints_no_progress_without_a_window(steps, monkeypatch, capsys):
    p, ran = steps
    monkeypatch.delenv(MA.progress.ENV_VAR, raising=False)
    monkeypatch.setattr(MA, 'ENV', {k: v for k, v in MA.ENV.items() if k != MA.progress.ENV_VAR})
    main_with(monkeypatch, '--config', str(p), '--to-step', 'pdf')
    assert '##PROGRESS' not in capsys.readouterr().out
    assert MA.progress.ENV_VAR not in os.environ
