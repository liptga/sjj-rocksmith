"""Mutation step 82: the command line of svg_score.main (help texts, defaults, required options, the jobs boundary)."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import sjj_extract as X  # noqa: E402
import svg_score as V  # noqa: E402


def _help(capsys, argv):
    with pytest.raises(SystemExit) as e:
        V.main(argv)
    assert e.value.code == 0
    return ' '.join(capsys.readouterr().out.split())


def test_main_help_texts(capsys):
    top = _help(capsys, ['--help'])
    assert 'build the glyph dictionary from the PDFs and jwpubs in data/' in top
    assert 'extract the songs of a jwpub to MusicXML' in top
    # exact boundaries: nothing glued before / after the help strings
    assert 'learn build the glyph dictionary from the PDFs and jwpubs in data/ extract extract the songs of a ' \
           'jwpub to MusicXML' in top
    assert re.search(r'MusicXML (options|optional arguments):', top)
    ext = _help(capsys, ['extract', '--help'])
    assert 'processes (each reads the whole jwpub first)' in ext
    assert ext.endswith('--jobs JOBS processes (each reads the whole jwpub first)')


def test_main_help_keeps_the_module_doc_verbatim(capsys):
    with pytest.raises(SystemExit):
        V.main(['--help'])
    out = capsys.readouterr().out
    assert V.__doc__.strip() in out


def test_main_requires_a_command_and_the_out_option(capsys):
    with pytest.raises(SystemExit) as e:
        V.main([])
    assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        V.main(['extract', 'x.jwpub'])
    assert e.value.code == 2


def test_main_learn_default_langs(monkeypatch):
    seen = {}
    monkeypatch.setattr(V, 'learn', lambda langs: seen.update(langs=langs))
    V.main(['learn'])
    assert seen['langs'] == ['H', 'E', 'X']


def test_main_jobs_boundary_and_parallel_arguments(monkeypatch):
    calls = {}
    monkeypatch.setattr(V, 'extract_parallel',
                        lambda jw, out, numbers, jobs: calls.update(par=(jw, out, list(numbers), jobs)))
    monkeypatch.setattr(V, 'open_svg_doc', lambda jw, **kw: 'doc')
    monkeypatch.setattr(X, 'extract', lambda doc, out, songs: calls.update(single=(out, songs)))
    V.main(['extract', 'x.jwpub', '-o', 'o', '--jobs', '2'])
    jw, out, numbers, jobs = calls.pop('par')
    assert (jw, out, jobs) == ('x.jwpub', 'o', 2)
    assert numbers == list(range(1, 152))
    V.main(['extract', 'x.jwpub', '-o', 'o', '--jobs', '1'])
    assert 'par' not in calls
    assert calls['single'] == ('o', None)
