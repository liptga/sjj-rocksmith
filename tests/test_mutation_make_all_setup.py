"""Mutation tests of make_all: the Rocksmith2014.NET clone, the setup step's builder call, the text fetching."""
from types import SimpleNamespace

import pytest

import make_all as MA

REPO = 'https://git/repo'


@pytest.fixture
def cfg(tmp_path):
    return {'data_dir': str(tmp_path / 'data'), 'languages': ['H'], 'jwpub': {'dir': 'jwpub'},
            'recordings': {'dir': 'mp3', 'source_page': 'https://rec'},
            'rocksmith': {'rocksmith2014net_repo': REPO, 'rocksmith2014net_dir': 'clone'}}


@pytest.fixture
def ctx():
    return {'langs': ['H', 'E'], 'songs': [], 'nums': [1, 2], 'total': 2, 'force': True}


# ------------------------------------------------------------------------------- _warn_clone_commit

@pytest.fixture
def git_head(monkeypatch, tmp_path):
    """A clone with a .git folder, git found only under its own name, `rev-parse HEAD` answering def456."""
    clone = tmp_path / 'clone'
    (clone / '.git').mkdir(parents=True)
    monkeypatch.setattr(MA.shutil, 'which', lambda n: 'C:/git.exe' if n == 'git' else None)
    calls = []

    def fake(cmd, **kw):
        calls.append((cmd, kw))
        return SimpleNamespace(stdout='def456\n', returncode=0)
    monkeypatch.setattr(MA.subprocess, 'run', fake)
    return clone, calls


def test_warn_clone_commit_asks_git_for_head_and_names_the_switch_command(git_head, capsys):
    clone, calls = git_head
    MA._warn_clone_commit(REPO, 'abc123', clone)
    assert calls == [(['git', '-C', str(clone), 'rev-parse', 'HEAD'], {'capture_output': True, 'text': True})]
    out = capsys.readouterr().out
    assert f'clone {clone} is at def456' in out
    assert f'git -C "{clone}" fetch --depth 1 {REPO} abc123' in out


def test_warn_clone_commit_does_nothing_without_git(git_head, monkeypatch, capsys):
    clone, calls = git_head
    monkeypatch.setattr(MA.shutil, 'which', lambda n: None)
    MA._warn_clone_commit(REPO, 'abc123', clone)
    assert calls == []
    assert capsys.readouterr().out == ''


# ------------------------------------------------------------------------------- _ensure_clone

def test_ensure_clone_passes_the_repo_to_the_commit_warning(git_head, capsys):
    clone, _ = git_head
    (clone / 'samples' / 'DLCBuilder.Domain').mkdir(parents=True)
    MA._ensure_clone({'rocksmith2014net_repo': REPO, 'rocksmith2014net_commit': 'abc123'}, clone)
    assert f'fetch --depth 1 {REPO} abc123' in capsys.readouterr().out


def test_ensure_clone_says_what_it_fetches_and_which_git_command_failed(monkeypatch, tmp_path, capsys):
    clone = tmp_path / 'clone'
    monkeypatch.setattr(MA.shutil, 'which', lambda n: 'git')
    monkeypatch.setattr(MA, 'run', lambda cmd: SimpleNamespace(returncode=1))
    with pytest.raises(MA.Stop) as e:
        MA._ensure_clone({'rocksmith2014net_repo': REPO, 'rocksmith2014net_commit': 'abc123'}, clone)
    assert str(e.value).startswith('git fetch failed; ')
    assert f'  fetching {REPO} at abc123 into {clone}\n' in capsys.readouterr().out
    with pytest.raises(MA.Stop) as e:
        MA._ensure_clone({'rocksmith2014net_repo': REPO}, clone)
    assert str(e.value).startswith('git clone failed; ')


# ------------------------------------------------------------------------------- step_setup

def test_step_setup_hands_the_clone_to_the_builder_check(cfg, ctx, monkeypatch, tmp_path):
    clone = tmp_path / 'clone'
    (clone / 'samples' / 'DLCBuilder.Domain').mkdir(parents=True)
    monkeypatch.setenv('RS2014NET', str(clone))
    monkeypatch.setenv('WWISEROOT', 'C:/Wwise')
    monkeypatch.setattr(MA, '_check_python_packages', lambda: None)
    monkeypatch.setattr(MA, 'find_dotnet', lambda: 'dotnet')
    monkeypatch.setattr(MA.subprocess, 'run', lambda *a, **k: SimpleNamespace(stdout='10.0.100 [x]\n'))
    seen = []
    monkeypatch.setattr(MA.rsbuild, 'ensure', lambda dn, env, clone='missing': seen.append((dn, clone)) or 0)
    MA.step_setup(cfg, ctx)
    assert seen == [('dotnet', clone)]


# ------------------------------------------------------------------------------- texts and lead sheets

@pytest.fixture
def fetched(monkeypatch):
    calls = []
    monkeypatch.setattr(MA.webtext, 'fetch_all',
                        lambda cfg, data, lang, nums, force: calls.append((cfg, data, lang, list(nums), force)))
    return calls


def test_step_text_and_lead_texts_pass_the_config_and_data_dir(cfg, ctx, fetched, tmp_path):
    MA.step_text(cfg, ctx)
    data = MA.config.data_dir(cfg)
    assert fetched == [(cfg, data, 'H', [1, 2], True), (cfg, data, 'E', [1, 2], True)]
    fetched.clear()
    MA.lead_texts(cfg, tmp_path, [152])
    assert fetched == [(cfg, tmp_path, lang, [152], False) for lang in 'HEX']


def test_fetch_texts_stop_message_lists_every_failure_on_its_own_line(cfg, monkeypatch):
    def boom(cfg, data, lang, nums, force):
        raise MA.webtext.WebTextError(f'fail {lang}')
    monkeypatch.setattr(MA.webtext, 'fetch_all', boom)
    with pytest.raises(MA.Stop) as e:
        MA.fetch_texts(cfg, 'data', 'HE', [1], False)
    msg = str(e.value)
    assert msg.startswith('the text of some songs could not be fetched from jw.org (EPUB, or the web page for songs '
                          'missing from it):\n  fail H\n  fail E\n  Check the EPUB link (text.epub_api in ')
    assert ('open https://www.jw.org/finder?wtlocale=<lang>&docid=<docid> in a browser;\n  tune "text" (pause_s, '
            'retries) in ') in msg


def test_step_leadsheets_passes_its_arguments_on(cfg, ctx, monkeypatch, tmp_path):
    import svg_lead
    monkeypatch.setattr(svg_lead, 'catalogue_fresh', lambda jwpubs, data=None: True)
    monkeypatch.setattr(MA, 'lead_jwpubs', lambda cfg, data: {})
    texts, langs = [], []
    monkeypatch.setattr(MA, 'lead_texts', lambda *a: texts.append(a))
    monkeypatch.setattr(MA, 'lead_lang', lambda *a: langs.append(a))
    MA.step_leadsheets(cfg, ctx)
    nums, gen = list(range(152, 165)), MA.config.gen_dir(cfg)
    assert texts == [(cfg, MA.config.data_dir(cfg), nums)]
    assert langs == [('H', nums, gen, True), ('E', nums, gen, True)]
