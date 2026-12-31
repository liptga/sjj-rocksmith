"""Mutation step 145: sjj_gui.find_git / wwise_dirs / find_wwise (exact candidates, command and ordering)."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import sjj_gui as g  # noqa: E402
import sjjgui.requirements  # noqa: E402

FIXED_GIT = r'C:\Program Files\Git\cmd\git.exe'


def _remap_paths(monkeypatch, mapping):
    """g.Path that sends the hard-coded Windows locations (exact strings) to test folders; any other
    string (also a wrongly spelled one) stays what it is and does not exist."""
    real = Path
    monkeypatch.setattr(sjjgui.requirements, 'Path', lambda p: real(mapping.get(str(p), str(p))))


def test_find_git_probes_the_exact_candidates_and_command(tmp_path, monkeypatch):
    on_path, fallback = tmp_path / 'onpath' / 'git.exe', tmp_path / 'fb' / 'git.exe'
    for f in (on_path, fallback):
        f.parent.mkdir()
        f.write_text('')
    _remap_paths(monkeypatch, {FIXED_GIT: str(fallback)})
    monkeypatch.setattr(g.shutil, 'which', lambda name: str(on_path) if name == 'git' else None)
    calls = []

    def run(*a, **k):
        calls.append((a, k))
        if len(calls) == 1:
            raise OSError('first one is broken')        # -> the next candidate is tried
        return SimpleNamespace(stdout='git version 1.2.3\n')
    monkeypatch.setattr(g.subprocess, 'run', run)
    assert g.find_git(None) == (FIXED_GIT, (1, 2, 3))
    assert calls[0][0] == ([str(on_path), '--version'],)
    assert calls[1][0] == ([FIXED_GIT, '--version'],)
    for _, k in calls:
        assert k == dict(capture_output=True, text=True, timeout=30, creationflags=g.NOWIN)


def _wwise_tree(tmp_path, monkeypatch, env=None):
    x86, pf = tmp_path / 'x86', tmp_path / 'pf'
    for d in ('Wwise 2019.2.1.7250', 'Wwise 2021.1.0.7575', 'Other 2025.1.0.1'):
        (x86 / d).mkdir(parents=True)
    (x86 / 'Wwise file').write_text('')                 # a file is not a Wwise folder
    (pf / 'Wwise 2020.1.0.1').mkdir(parents=True)
    _remap_paths(monkeypatch, {r'C:\Program Files (x86)\Audiokinetic': str(x86),
                               r'C:\Program Files\Audiokinetic': str(pf)})
    if env is None:
        monkeypatch.delenv('WWISEROOT', raising=False)
    else:
        monkeypatch.setenv('WWISEROOT', str(env))
    return x86, pf


def test_wwise_dirs_order_and_filtering(tmp_path, monkeypatch):
    user = tmp_path / 'user'
    user.mkdir()
    x86, pf = _wwise_tree(tmp_path, monkeypatch)
    assert g.wwise_dirs(str(user)) == [str(user), str(x86 / 'Wwise 2019.2.1.7250'),
                                       str(x86 / 'Wwise 2021.1.0.7575'), str(pf / 'Wwise 2020.1.0.1')]
    env = tmp_path / 'env'
    env.mkdir()
    monkeypatch.setenv('WWISEROOT', str(env))
    got = g.wwise_dirs(str(tmp_path / 'missing'))       # a user path that does not exist is dropped
    assert got[0] == str(env)
    assert len(got) == 4
    assert g.wwise_dirs(None)[0] == str(env)


def test_find_wwise_ties_and_versionless_folders(tmp_path, monkeypatch):
    a, b = tmp_path / 'a' / 'Wwise 2030.1.0.1', tmp_path / 'b' / 'Wwise 2030.1.0.1'
    a.mkdir(parents=True)
    b.mkdir(parents=True)
    _wwise_tree(tmp_path, monkeypatch, env=b)
    assert g.find_wwise(str(a)) == (str(a), (2030, 1, 0, 1))      # equal versions: the first one stays
    # only versionless folders: the first one, without a version
    odd, odd2 = tmp_path / 'odd', tmp_path / 'odd2'
    odd.mkdir()
    odd2.mkdir()
    _remap_paths(monkeypatch, {r'C:\Program Files (x86)\Audiokinetic': str(tmp_path / 'none1'),
                               r'C:\Program Files\Audiokinetic': str(tmp_path / 'none2')})
    monkeypatch.setenv('WWISEROOT', str(odd2))
    assert g.find_wwise(str(odd)) == (str(odd), None)
    monkeypatch.delenv('WWISEROOT')
    assert g.find_wwise(str(odd)) == (str(odd), None)
    assert g.find_wwise(None) == (None, None)
