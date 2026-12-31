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
