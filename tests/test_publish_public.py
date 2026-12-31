"""tests/publish_public.py on throw-away repositories: copying commits to the public branch, the tags and the guard."""
import subprocess

import pytest

import publish_public as PP


def sh(repo, *args, check=True):
    r = subprocess.run(['git', *args], cwd=repo, capture_output=True, encoding='utf-8')
    assert not check or r.returncode == 0, r.stderr
    return r.stdout.strip() if check else r


def commit(repo, name, text, message):
    (repo / name).write_text(text, encoding='utf-8', newline='\n')
    sh(repo, 'add', '-A')
    sh(repo, 'commit', '-q', '-m', message)
    return sh(repo, 'rev-parse', 'HEAD')


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A private history of two commits; the public branch starts with the content of the second one."""
    r, public = tmp_path / 'work', tmp_path / 'public.git'
    subprocess.run(['git', 'init', '-q', '-b', 'main', str(r)], check=True)
    subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(public)], check=True)
    for key, value in (('user.name', 'A'), ('user.email', 'a@example.org'), ('core.autocrlf', 'false')):
        sh(r, 'config', key, value)
    sh(r, 'remote', 'add', 'public', str(public))
    commit(r, 'a.txt', 'secret\n', 'private start')
    start = commit(r, 'a.txt', 'one\n', 'Release 1')
    sh(r, 'tag', '-a', 'v1', '-m', 'Release 1')
    root = sh(r, 'commit-tree', f'{start}^{{tree}}', '-m', f'Release 1\n\n(cherry picked from commit {start})')
    sh(r, 'branch', 'public', root)
    monkeypatch.setattr(PP, 'ROOT', r)
    return r


def test_pick_copies_in_order_and_leaves_the_working_tree_alone(repo, capsys):
    b = commit(repo, 'b.txt', 'b\n', 'add b')
    c = commit(repo, 'c.txt', 'c\n', 'add c')
    PP.main([])
    assert '2 commits of main are not public' in capsys.readouterr().out
    PP.main(['--pick', c, b])
    assert sh(repo, 'log', '--format=%s', 'public').split('\n') == ['add c', 'add b', 'Release 1']
    assert sh(repo, 'rev-parse', 'public^{tree}') == sh(repo, 'rev-parse', 'main^{tree}')
    assert sh(repo, 'branch', '--show-current') == 'main' and sh(repo, 'status', '--porcelain') == ''
    assert PP.waiting(PP.copied()) == []
    with pytest.raises(SystemExit, match='already public'):
        PP.main(['--pick', b])


def test_a_commit_that_builds_on_a_left_out_one_is_refused(repo):
    commit(repo, 'a.txt', 'two\n', 'left out')
    last = commit(repo, 'a.txt', 'three\n', 'builds on it')
    before = sh(repo, 'rev-parse', 'public')
    with pytest.raises(SystemExit, match='does not fit'):
        PP.main(['--pick', last])
    assert sh(repo, 'rev-parse', 'public') == before


def test_push_sends_the_public_history_only(repo):
    PP.main(['--setup'])
    commit(repo, 'b.txt', 'b\n', 'add b')
    PP.main(['--pick', 'all'])
    assert PP.main(['--push']) == 0
    public = repo.parent / 'public.git'
    assert sh(public, 'log', '--all', '--format=%s').split('\n') == ['add b', 'Release 1']
    assert sh(public, 'rev-parse', 'v1') == sh(repo, 'rev-list', '--max-parents=0', 'public')


@pytest.mark.parametrize('what', [['main'], ['main:refs/heads/x'], ['--tags'], ['v1'], ['--all']])
def test_the_guard_refuses_the_private_history(repo, what):
    PP.main(['--setup'])
    r = sh(repo, 'push', 'public', *what, check=False)
    assert r.returncode != 0 and 'REFUSED' in r.stderr
    assert sh(repo.parent / 'public.git', 'for-each-ref') == ''


def test_the_guard_refuses_a_merged_public_branch_and_lets_other_remotes_pass(repo, tmp_path):
    PP.main(['--setup'])
    sh(repo, 'checkout', '-q', 'public')
    sh(repo, 'merge', '-q', '--allow-unrelated-histories', '-m', 'oops', 'main')
    assert 'private history' in sh(repo, 'push', 'public', 'public:main', check=False).stderr
    subprocess.run(['git', 'init', '-q', '--bare', str(tmp_path / 'other.git')], check=True)
    sh(repo, 'push', str(tmp_path / 'other.git'), 'main')


@pytest.fixture
def gh(monkeypatch):
    """Records the gh calls (nothing reaches GitHub); git still runs."""
    calls, run = [], subprocess.run

    def fake(cmd, **kw):
        if cmd[0] == 'gh.exe':
            calls.append((cmd[1:], kw['input']))
            return subprocess.CompletedProcess(cmd, 0)
        return run(cmd, **kw)
    monkeypatch.setattr(PP.shutil, 'which', lambda name: 'gh.exe')
    monkeypatch.setattr(PP.subprocess, 'run', fake)
    return calls


def test_release_makes_a_draft_with_the_zip_and_the_notes(repo, gh):
    commit(repo, '.gitignore', 'dist/\n', 'ignore dist')
    commit(repo, 'CHANGELOG.md', '# C\n\n## 2.0\n\nnew things\n\n## 1\n\nold things\n', 'notes')
    commit(repo, 'VERSION', '2.0\n', 'version 2.0')
    with pytest.raises(SystemExit, match='make_release.py first'):
        PP.main(['--release'])
    (repo / 'dist').mkdir()
    (repo / 'dist' / 'sjj-rocksmith-2.0.zip').write_bytes(b'zip')
    sh(repo, 'tag', '-a', 'v2.0', '-m', 'Release 2.0')
    PP.main(['--pick', 'all'])
    with pytest.raises(SystemExit, match='does not have the tag v2.0'):
        PP.main(['--release'])
    assert PP.main(['--push']) == 0
    assert gh == []
    assert PP.main(['--release']) == 0
    (args, text), = gh
    assert args[:3] == ['release', 'create', 'v2.0']
    assert args[3].endswith('sjj-rocksmith-2.0.zip')
    assert '--draft' in args and '--verify-tag' in args
    assert args[args.index('--repo') + 1] == 'liptga/sjj-rocksmith'
    assert 'new things' in text and 'old things' not in text


def test_release_without_notes_stops(repo):
    commit(repo, 'CHANGELOG.md', '# C\n\n## 2.0\n\n## 1\n\nold\n', 'notes')
    for version in ('2.0', '3.0'):
        with pytest.raises(SystemExit, match='no "## '):
            PP.notes(version)
