"""Mutation-testing step 182: pins the small details of tools/make_release.py."""
import zipfile
from types import SimpleNamespace

import pytest

import make_release as MR


def test_git_runs_text_utf8_in_the_repo_root(monkeypatch):
    calls = []

    def fake_run(cmd, **kw):
        calls.append((cmd, kw))
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    monkeypatch.setattr(MR.subprocess, 'run', fake_run)
    MR.git('status', '-s')
    assert calls == [(['git', 'status', '-s'],
                      {'cwd': MR.ROOT, 'capture_output': True, 'text': True, 'encoding': 'utf-8'})]


def test_failing_git_message_joins_the_arguments_with_spaces():
    with pytest.raises(SystemExit, match='git no-such-command --x failed'):
        MR.git('no-such-command', '--x')


def test_tracked_keeps_every_file(monkeypatch):
    calls = []
    monkeypatch.setattr(MR, 'git', lambda *a, **k: calls.append(a) or SimpleNamespace(stdout='a.py\0b/c.py\0'))
    assert MR.tracked() == ['a.py', 'b/c.py']
    # untracked files count too (a new file not added yet), but not the gitignored ones
    assert calls == [('ls-files', '-z', '--cached', '--others', '--exclude-standard')]


def test_references_of_a_nested_module():
    tools = {'pkg/__init__.py', 'pkg/sub/__init__.py', 'pkg/sub/m.py', 'pkg/sub/d.py', 'pkg/e.py',
             'pkg/sub/data.json', 'pkg/sub/Native/Program.fs', 'pkg/sub/Native/gen.py'}
    src = 'from . import d\nfrom .. import e\nX = "data.json"\nY = "Native"\n'
    assert MR.references('pkg/sub/m.py', src, tools) == {
        'pkg/__init__.py', 'pkg/sub/__init__.py', 'pkg/sub/d.py', 'pkg/e.py', 'pkg/sub/data.json',
        'pkg/sub/Native/Program.fs'}                          # a folder name takes its non-.py files only


def test_references_package_chain_of_a_named_file():
    tools = {'pkg/__init__.py', 'pkg/sub/__init__.py', 'pkg/sub/data.json', '.py'}
    assert MR.references('top.py', 'Y = "pkg/sub/data.json"\n', tools) == {
        'pkg/__init__.py', 'pkg/sub/__init__.py', 'pkg/sub/data.json'}


def test_references_relative_import_in_a_top_level_file_and_no_self_reference():
    assert MR.references('top.py', 'from .helper import y\n', {'helper.py'}) == {'helper.py'}
    assert MR.references('helper.py', 'import helper\n', {'helper.py'}) == set()


def test_references_syntax_error_names_the_file():
    with pytest.raises(SyntaxError) as e:
        MR.references('bad.py', 'def (\n', set())
    assert e.value.filename == 'bad.py'


def test_several_untracked_entry_scripts_are_listed_with_commas():
    files = ['tools/other.py']
    with pytest.raises(SystemExit, match=r'a\.py, b\.py'):
        MR.python_files(files, lambda f: 'tools\\a.py tools\\b.py')


def test_python_files_go_on_after_a_script_reached_twice(monkeypatch):
    class Refs:
        def __init__(self, items):
            self.items = items

        def __sub__(self, other):
            return [x for x in self.items if x not in other]

    graph = {'b.py': ['x.py', 'c.py'], 'x.py': ['c.py']}      # todo becomes [a, x, c]; x adds c a second time
    monkeypatch.setattr(MR, 'references', lambda rel, src, tools: Refs(graph.get(rel, [])))
    files = ['tools/a.py', 'tools/b.py', 'tools/x.py', 'tools/c.py']
    need = MR.python_files(files, lambda f: 'tools\\a.py tools\\b.py' if f == 'start.cmd' else '')
    assert need == {'a.py', 'b.py', 'x.py', 'c.py'}


def test_write_zip_creates_parents_reuses_them_and_deflates(tmp_path, monkeypatch):
    root = tmp_path / 'r'
    root.mkdir()
    (root / 'a.txt').write_text('a' * 1000)
    monkeypatch.setattr(MR, 'ROOT', root)
    out = tmp_path / 'o' / 'p' / 'x.zip'
    MR.write_zip(out, ['a.txt'], '1')
    MR.write_zip(out, ['a.txt'], '1')                          # the folder exists now
    with zipfile.ZipFile(out) as z:
        info = z.getinfo('sjj-rocksmith-1/a.txt')
        assert info.compress_type == zipfile.ZIP_DEFLATED
        assert info.compress_size < 100


def test_check_releasable_asks_git_for_the_tag_without_failing(tmp_path, monkeypatch):
    (tmp_path / 'CHANGELOG.md').write_text('## 9.9.9\n')
    monkeypatch.setattr(MR, 'ROOT', tmp_path)
    calls = []

    def fake_git(*args, check=True):
        calls.append((args, check))
        return SimpleNamespace(returncode=1, stdout='', stderr='')

    monkeypatch.setattr(MR, 'git', fake_git)
    MR.check_releasable('9.9.9', tmp_path / 'dist' / 'x.zip')
    assert calls[0] == (('rev-parse', '-q', '--verify', 'refs/tags/v9.9.9'), False)
    assert calls[1][0] == ('status', '--porcelain')
