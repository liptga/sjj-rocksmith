"""tools/sjj_gui.py: the logic behind the window (requirements, song rows) and a smoke test of the window itself."""
import subprocess
import io
import json
import sqlite3
import sys
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import sjj_gui as g  # noqa: E402
import sjjgui.dialogs as dialogs  # noqa: E402
import sjjgui.packageeditor as PE  # noqa: E402
import sjjgui.requirements  # noqa: E402
import sjjgui.settings  # noqa: E402
from sjjrs import packages as PK  # noqa: E402
from sjjrs import variants as VR  # noqa: E402
from conftest import write_wav  # noqa: E402


class FakeStream:
    """Stands in for sd.OutputStream: start()/stop() just flip `active`, and the test calls the stored
    callback itself (exactly as tests/test_tap_marker.py already does for the same library)."""

    def __init__(self, **kw):
        self.kw, self.active = kw, False

    def start(self):
        self.active = True

    def stop(self):
        self.active = False

    def close(self):
        pass


def _fake_jwpub(path, titles):
    """A minimal .jwpub (zip of a zip holding a sqlite db) with just the Document.ChapterNumber/Title
    columns g.jwpub_titles() reads - no Content/Publication table, since nothing here decrypts anything."""
    db_path = path.with_suffix('.src.db')
    con = sqlite3.connect(str(db_path))
    con.execute('create table Document (DocumentId integer primary key, ChapterNumber int, Title text)')
    for doc_id, (chapter, title) in enumerate(titles.items(), start=1):
        con.execute('insert into Document values (?, ?, ?)', (doc_id, chapter, title))
    con.commit()
    con.close()
    with zipfile.ZipFile(path, 'w') as outer:
        inner_buf = io.BytesIO()
        with zipfile.ZipFile(inner_buf, 'w') as inner:
            inner.writestr(path.stem + '.db', db_path.read_bytes())
        outer.writestr('manifest.json', '{}')
        outer.writestr('contents', inner_buf.getvalue())
    db_path.unlink()


def test_vtuple_takes_the_dotted_version_not_the_commit_hash():
    assert g.vtuple('3.5.0+f93c274133b1e86ad3f986bed6eab62a4d80de38') == (3, 5, 0)
    assert g.vtuple('Wwise 2021.1.0.7575') == (2021, 1, 0, 7575)
    assert g.vtuple('nothing') == ()
    assert g.vtext((10, 0, 402)) == '10.0.402'


def make_req(version, path='x'):
    r = g.Requirement('k', 'Tool', (2, 0), lambda p: (path, version), 'file', 'h', 'i')
    r.check(None)
    return r


def test_requirement_status():
    assert make_req((2, 1)).ok
    assert make_req((2, 1)).status_text() == 'Tool 2.1'
    assert not make_req((1, 9)).ok
    assert 'too old' in make_req((1, 9)).status_text()
    assert not make_req(None, path=None).ok
    assert 'not found' in make_req(None, path=None).status_text()
    assert 'version unknown' in make_req(None).status_text()
    assert not make_req(None).ok


def test_find_wwise_picks_the_newest_folder(tmp_path, monkeypatch):
    monkeypatch.delenv('WWISEROOT', raising=False)
    old, new = tmp_path / 'Wwise 2019.2.1.7250', tmp_path / 'Wwise 2021.1.0.7575'
    old.mkdir()
    new.mkdir()
    monkeypatch.setenv('WWISEROOT', str(old))
    assert g.find_wwise(str(new)) == (str(new), (2021, 1, 0, 7575))
    odd = tmp_path / 'somewhere'
    odd.mkdir()
    assert g.find_wwise(str(odd))[1] is None or g.find_wwise(str(odd))[0]


def test_find_dotnet_ignores_a_missing_user_path():
    path, version = g.find_dotnet(r'C:\does\not\exist\dotnet.exe')
    assert path is None or version is None or version >= (1, 0)


def test_find_git(tmp_path, monkeypatch):
    exe = tmp_path / 'git.exe'
    exe.write_text('')
    monkeypatch.setattr(g.subprocess, 'run', lambda *a, **k: SimpleNamespace(stdout='git version 2.47.1.windows.1\n'))
    assert g.find_git(str(exe)) == (str(exe), (2, 47, 1))

    def fail(*a, **k):
        raise OSError('broken')
    monkeypatch.setattr(g.subprocess, 'run', fail)
    monkeypatch.setattr(g.shutil, 'which', lambda name: None)
    monkeypatch.setattr(sjjgui.requirements, 'Path', lambda p: tmp_path / 'none' if 'Program Files' in str(p) else Path(p))
    assert g.find_git(str(exe)) == (None, None)


def test_requirement_maximum_and_optional_texts():
    def req(version, path='x'):
        r = g.Requirement('k', 'JDK', (17,), lambda p: (path, version), 'dir', 'h', 'i', required=False,
                          maximum=(22,))
        r.check(None)
        return r
    assert req((17, 0, 12)).ok
    assert req((21, 0, 5)).ok
    assert req((17, 0, 12)).status_text() == 'JDK 17.0.12'
    assert not req((22,)).ok
    assert req((22,)).status_text() == (
        'JDK 22: too new (needs 17 or newer, below 22) - optional, only for the Android app')
    assert not req((11, 0, 2)).ok
    assert 'too old (needs 17 or newer, below 22)' in req((11, 0, 2)).status_text()
    assert req(None, path=None).status_text() == (
        'JDK: not found (needs 17 or newer, below 22) - optional, only for the Android app')
    assert 'version unknown' in req(None).status_text()
    assert make_req(None, path=None).required
    assert not make_req(None, path=None).status_text().endswith('app')


def test_info_segments_split_links_and_commands():
    assert g.info_segments('Install it (https://a.b/c), then:\n    winget install X\n\n   https://d.e/f#g.') == [
        [('text', 'Install it ('), ('url', 'https://a.b/c'), ('text', '), then:')],
        [('command', 'winget install X')],
        [],
        [('text', '   '), ('url', 'https://d.e/f#g'), ('text', '.')],
    ]
    kinds = {r.key: {k for line in g.info_segments(r.info) for k, _ in line} for r in g.requirements()}
    assert all('url' in k for k in kinds.values())                    # every help links its download page
    assert all('command' in kinds[key] for key in ('dotnet', 'git', 'jdk', 'android_sdk'))


def test_info_dialog_links_open_and_commands_copy(gui, monkeypatch):
    opened = []
    monkeypatch.setattr(g.webbrowser, 'open', opened.append)
    clipboard = []                                                      # never touch the real clipboard of the user
    monkeypatch.setattr(g.InfoDialog, 'clipboard_clear', lambda self: clipboard.clear())
    monkeypatch.setattr(g.InfoDialog, 'clipboard_append', lambda self, text: clipboard.append(text))
    dlg = g.InfoDialog(gui, {r.key: r for r in gui.reqs}['android_sdk'])
    try:
        assert dlg.links == ['https://developer.android.com/studio',
                             'https://developer.android.com/studio#command-line-tools-only']
        assert dlg.text.get(*dlg.text.tag_ranges('url1')) == dlg.links[1]
        assert dlg.text.tag_bind('url1', '<Button-1>', None)           # each link has its own click binding
        dlg.open_link(dlg.links[1])
        assert opened == [dlg.links[1]]
        assert len(dlg.copy_buttons) == 1
        dlg.copy_buttons[0].invoke()
        assert clipboard == ['android.exe sdk install "platforms;android-36" "build-tools;36.0.0"']
        assert dlg.copy_buttons[0]['text'] == 'Copied'
    finally:
        dlg.destroy()


def _buttons(widget):
    out = []
    for child in widget.winfo_children():
        out += [child['text']] if isinstance(child, g.ttk.Button) else _buttons(child)
    return out


def test_info_dialog_of_a_setting_has_no_location_chooser(gui):
    by = {r.key: r for r in gui.reqs}
    for key, choose in (('git', True), ('smart_app_control', False)):
        dlg = g.InfoDialog(gui, by[key])
        try:
            assert ('Choose location...' in _buttons(dlg)) == choose
            assert 'Check again' in _buttons(dlg)
        finally:
            dlg.destroy()


class _FakeKey:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _fake_winreg(monkeypatch, value):
    """A winreg whose Smart App Control value is `value` (None: no such key)."""
    def open_key(hive, key):
        assert key == sjjgui.requirements.SAC_KEY
        if value is None:
            raise FileNotFoundError(key)
        assert hive == 'HKLM'
        return fake_key

    def query(k, name):
        assert k is fake_key
        assert name == 'VerifiedAndReputablePolicyState'
        return value, 4
    fake_key = _FakeKey()
    monkeypatch.setitem(sys.modules, 'winreg', SimpleNamespace(
        HKEY_LOCAL_MACHINE='HKLM', OpenKey=open_key, QueryValueEx=query))


@pytest.mark.parametrize('value, state', [(0, 'off'), (1, 'on'), (2, 'evaluation'), (7, 'on'), (None, None)])
def test_find_smart_app_control_reads_the_policy_state(monkeypatch, value, state):
    _fake_winreg(monkeypatch, value)
    assert sjjgui.requirements.find_smart_app_control() == (state, None)


def test_find_smart_app_control_without_winreg_is_not_there(monkeypatch):
    monkeypatch.setitem(sys.modules, 'winreg', None)                   # not Windows: the import fails
    assert sjjgui.requirements.find_smart_app_control() == (None, None)


@pytest.mark.parametrize('state, ok, text', [
    (None, True, 'Smart App Control: not on this Windows'),
    ('off', True, 'Smart App Control: off'),
    ('evaluation', True, 'Smart App Control: evaluation mode (blocks nothing)'),
    ('on', False, 'Smart App Control: on - it blocks the package builder, turn it off (see the info icon)')])
def test_smart_app_control_row_is_met_unless_on(state, ok, text):
    seen = []
    row = sjjgui.requirements.SmartAppControl(lambda p: seen.append(p) or (state, None))
    row.check('ignored')
    assert (row.ok, row.status_text()) == (ok, text)
    assert row.required
    assert row.choose is None
    assert r'tools\RsBuild' in row.info
    assert row.info.endswith(sjjgui.requirements.SAC_URL)


@pytest.mark.parametrize('found, directx, ok, text', [
    (('W', (2021, 1, 0, 7575)), True, True, 'Audiokinetic Wwise 2021.1.0.7575'),
    (('W', (2021, 1, 0, 7575)), False, False,
     'Audiokinetic Wwise 2021.1.0.7575: the DirectX 9 runtime (June 2010) is missing'),
    (('W', (2019, 2)), False, False, 'Audiokinetic Wwise 2019.2: too old (needs 2021.1.0.7575 or newer)'),
    ((None, None), False, False, 'Audiokinetic Wwise: not found (needs 2021.1.0.7575 or newer)')])
def test_wwise_row_needs_the_directx_runtime_too(found, directx, ok, text):
    row = next(r for r in g.requirements() if r.key == 'wwise')
    row.finder, row.directx = (lambda p: found), (lambda: directx)
    row.check(None)
    assert row.ok == ok
    assert row.status_text() == text
    assert sjjgui.requirements.DIRECTX_URL in row.info


def test_directx_ok_looks_for_its_dll_in_system32(tmp_path, monkeypatch):
    monkeypatch.setenv('SystemRoot', str(tmp_path))
    assert not sjjgui.requirements.directx_ok()
    (tmp_path / 'System32').mkdir()
    (tmp_path / 'System32' / 'd3dx9_43.dll').write_bytes(b'')
    assert sjjgui.requirements.directx_ok()


def make_jdk(folder, version=None, java=True):
    (folder / 'bin').mkdir(parents=True)
    if java:
        (folder / 'bin' / 'java.exe').write_bytes(b'')
    if version:
        (folder / 'release').write_text(f'IMPLEMENTOR="x"\nJAVA_VERSION="{version}"\n', encoding='utf-8')
    return str(folder)


@pytest.fixture
def no_jdk_env(monkeypatch):
    monkeypatch.delenv('JAVA_HOME', raising=False)
    monkeypatch.setattr(g.shutil, 'which', lambda name: None)
    monkeypatch.setattr(sjjgui.requirements, 'JDK_ROOTS', ())


def test_java_release_version(tmp_path):
    assert g.java_release_version(make_jdk(tmp_path / 'a', '17.0.12')) == (17, 0, 12)
    assert g.java_release_version(make_jdk(tmp_path / 'b', '21')) == (21,)
    assert g.java_release_version(make_jdk(tmp_path / 'c')) is None              # no release file
    (tmp_path / 'c' / 'release').write_text('IMPLEMENTOR="x"\n', encoding='utf-8')
    assert g.java_release_version(tmp_path / 'c') is None                        # no JAVA_VERSION line


def test_find_jdk_prefers_the_newest_fitting_version(tmp_path, monkeypatch, no_jdk_env):
    assert g.find_jdk() == (None, None)
    root = tmp_path / 'Adoptium'
    j11 = make_jdk(root / 'jdk-11.0.2', '11.0.2')
    j17 = make_jdk(root / 'jdk-17.0.12', '17.0.12')
    j21 = make_jdk(root / 'jdk-21.0.5', '21.0.5')
    make_jdk(root / 'jdk-23', '23')                                              # too new: never preferred
    make_jdk(root / 'jdk-broken', '17.0.1', java=False)                          # no java.exe: not valid
    monkeypatch.setattr(sjjgui.requirements, 'JDK_ROOTS', ((str(root), 'jdk-*'), (str(tmp_path / 'missing'), 'jdk-*')))
    assert g.find_jdk() == (j21, (21, 0, 5))
    monkeypatch.setenv('JAVA_HOME', j11)                                         # an old JAVA_HOME loses too
    assert g.find_jdk(j17) == (j21, (21, 0, 5))


def test_find_jdk_falls_back_to_the_first_valid_folder(tmp_path, monkeypatch, no_jdk_env):
    old = make_jdk(tmp_path / 'old', '11.0.2')
    nover = make_jdk(tmp_path / 'nover')
    monkeypatch.setenv('JAVA_HOME', old)
    assert g.find_jdk(nover) == (nover, None)                                    # user folder first, no version
    assert g.find_jdk() == (old, (11, 0, 2))
    assert g.find_jdk(str(tmp_path / 'nothing')) == (old, (11, 0, 2))


def test_find_jdk_uses_the_java_on_path(tmp_path, monkeypatch, no_jdk_env):
    home = make_jdk(tmp_path / 'jdk', '17.0.12')
    monkeypatch.setattr(g.shutil, 'which', lambda name: str(Path(home) / 'bin' / 'java.exe'))
    assert g.find_jdk() == (str(Path(home).resolve()), (17, 0, 12))


def make_sdk(folder, platform=True, build_tools=()):
    if platform:
        (folder / 'platforms' / 'android-36').mkdir(parents=True)
        (folder / 'platforms' / 'android-36' / 'android.jar').write_bytes(b'')
    for bt in build_tools:
        (folder / 'build-tools' / bt).mkdir(parents=True)
    folder.mkdir(parents=True, exist_ok=True)
    return str(folder)


def test_find_android_sdk(tmp_path, monkeypatch):
    for var in ('ANDROID_HOME', 'ANDROID_SDK_ROOT'):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'local'))
    assert g.find_android_sdk() == (None, None)
    no_platform = make_sdk(tmp_path / 'noplat', platform=False, build_tools=('36.0.0',))
    assert g.find_android_sdk(no_platform) == (None, None)
    no_tools = make_sdk(tmp_path / 'notools', build_tools=('33.0.2', '35.0.0'))
    assert g.find_android_sdk(no_tools) == (no_tools, None)
    good = make_sdk(tmp_path / 'local' / 'Android' / 'Sdk', build_tools=('36.0.0', '36.0.1', '37.0.0'))
    assert g.find_android_sdk() == (good, (36, 0, 1))
    monkeypatch.setenv('ANDROID_SDK_ROOT', no_tools)
    assert g.find_android_sdk() == (no_tools, None)                              # the env var comes first
    monkeypatch.delenv('LOCALAPPDATA')
    monkeypatch.delenv('ANDROID_SDK_ROOT')
    assert g.find_android_sdk() == (None, None)


def test_android_requirements_are_optional(tmp_path, monkeypatch):
    reqs = {r.key: r for r in g.requirements()}
    assert not reqs['jdk'].required
    assert not reqs['android_sdk'].required
    assert reqs['jdk'].maximum == g.MAX_JDK
    assert reqs['android_sdk'].maximum == g.MAX_ANDROID_BUILD_TOOLS
    assert all(reqs[k].required for k in ('wwise', 'dotnet', 'git', 'smart_app_control'))
    assert 'dlcbuilder' not in reqs                  # the pipeline builds from DLC Builder's sources, not the program
    jdk = make_jdk(tmp_path / 'jdk', '17.0.12')
    reqs['jdk'].finder = lambda p: (jdk, (17, 0, 12))
    reqs['jdk'].check(None)
    assert reqs['jdk'].ok
    reqs['android_sdk'].finder = lambda p: ('sdk', (36, 0, 0))
    reqs['android_sdk'].check(None)
    assert reqs['android_sdk'].ok


def test_arrangement_text():
    parts = {'lead': 1, 'rhythm': 1, 'rhythm_simple': 1, 'bass': 1, 'bass_high': 1}
    assert g.arrangement_text(parts) == 'lead, 2*rhythm, 2*bass, vocal'
    assert g.arrangement_text({'lead': 1, 'bass': 1}) == 'lead, bass, vocal'
    assert g.arrangement_text({'bass_walk': 1, 'bass_boomchick': 1, 'bass_arp': 1}) == '3*bass, vocal'
    assert g.arrangement_text({'rhythm_bassline': 1, 'rhythm_walk': 1, 'lead_low': 1, 'lead_melody_chords': 1})         == '2*lead, 2*rhythm, vocal'                      # by the registry's instrument, not by the key's first word
    assert g.arrangement_text(dict.fromkeys(('bass_walk_expr', 'bass_arp_expr', 'bass_arp_high', 'bass_arp_high_expr',
                                             'rhythm_walk_comp', 'rhythm_walk_expr'), 1)) == '2*rhythm, 4*bass, vocal'
    assert g.arrangement_text({'unknown_key': 1}) == 'vocal'
    assert g.arrangement_text({}) == 'vocal'


def fake_project(tmp_path):
    cfg = {'data_dir': str(tmp_path), 'recordings': {'dir': 'mp3', 'language': 'H', 'songs': 151,
                                                    'file_pattern': 'sjjm_{lang}_{n:03d}.mp3'},
           'rocksmith': {'dlc_dir': 'dlc'}, 'scores': {'H': {'file': 'sjjls_H.pdf'}},
           'jwpub': {'dir': 'jwpub', 'file_pattern': 'sjj_{lang}.jwpub'}}
    (tmp_path / 'mp3').mkdir()
    (tmp_path / 'mp3' / 'manifest.json').write_text(json.dumps({'1': {'title': '1. First'}, '2': {'title': '2. Second'}}),
                                                    encoding='utf-8')
    return cfg


def test_song_rows_and_packages(tmp_path):
    cfg = fake_project(tmp_path)
    gen = g.config.gen_dir(cfg)
    song = gen / 'rs' / 'H' / '001'
    song.mkdir(parents=True)
    (song / '001_report.json').write_text(json.dumps({'title': 'First', 'status': 'check', 'why': ['a', 'b'],
                                                      'parts': {'lead': 1, 'bass': 1}}), encoding='utf-8')
    (song / '001_check_lead.mp3').write_bytes(b'x')
    (gen / 'rs' / 'H' / 'index.html').write_text('x')
    (tmp_path / 'mp3' / 'sjjm_H_002_marks.txt').write_text('0')
    dlc = gen / 'dlc' / 'H'
    dlc.mkdir(parents=True)
    for name in ('A_001---First_v1_p.psarc', 'A_001---First-szolo_v1_p.psarc', 'A_001---First-drop-D_v1_p.psarc',
                 'A_001---First-akkordos_v1_p.psarc'):
        (dlc / name).write_bytes(b'x')
    rows = {r['n']: r for r in g.song_rows(cfg, 'H')}
    assert len(rows) == 164
    one = rows[1]
    assert (one['title'], one['status'], one['why'], one['arr']) == ('First', 'check', 'a; b', 'lead, bass, vocal')
    assert one['pkg'] == ['blue', 'green', 'yellow', 'red']
    assert one['play']
    assert one['debug'] is None
    page = gen / 'tap_check' / 'H' / '001' / 'index.html'
    page.parent.mkdir(parents=True)
    page.write_text('x')
    assert g.song_rows(cfg, 'H')[0]['debug'] == page              # the song's own page, never the shared index
    assert rows[2]['title'] == 'Second'
    assert rows[2]['status'] == ''
    assert rows[2]['pkg'] == []
    assert rows[3]['status'] == 'no taps'
    assert rows[2]['taps']
    assert not rows[1]['taps']
    assert not rows[3]['taps']


def test_stale_taps_hide_the_tap_dependent_results(tmp_path):
    cfg = fake_project(tmp_path)
    gen = g.config.gen_dir(cfg)
    song = gen / 'rs' / 'H' / '001'
    song.mkdir(parents=True)
    marks = tmp_path / 'mp3' / 'sjjm_H_001_marks.txt'
    marks.write_text('0.0\t1.0\n', encoding='utf-8')
    (song / '001_report.json').write_text(json.dumps({'title': 'First', 'status': 'ok', 'why': [],
                                                      'parts': {'lead': 1, 'bass': 1},
                                                      'marks_sha256': g.taphash.sha256(marks)}),
                                          encoding='utf-8')
    (song / '001_check_lead.mp3').write_bytes(b'x')
    (gen / 'tap_check' / 'H' / '001').mkdir(parents=True)
    (gen / 'tap_check' / 'H' / '001' / 'index.html').write_text('x')
    dlc = gen / 'dlc' / 'H'
    dlc.mkdir(parents=True)
    (dlc / 'A_001---First_v1_p.psarc').write_bytes(b'x')
    # built while the tap file read "0.0 1.0": still fresh, nothing hidden
    fresh = g.song_rows(cfg, 'H')[0]
    assert fresh['status'] == 'ok'
    assert fresh['pkg'] == ['blue']
    assert fresh['play']
    assert fresh['debug']
    marks.write_text('0.0\t1.0\n2.0\n', encoding='utf-8')          # a retap / tap edit after the build
    stale = g.song_rows(cfg, 'H')[0]
    assert stale['title'] == 'First'                                # not tap-dependent: kept
    assert stale['status'] == 'stale taps'
    assert 'changed' in stale['why']
    assert stale['pkg'] == []
    assert stale['play'] is None
    assert stale['debug'] is None


def test_package_colours_recognises_each_languages_own_title_suffix(tmp_path):
    cfg = fake_project(tmp_path)
    for lang, suffixes in (('H', ('akkordos', 'szolo')), ('E', ('chords', 'solo')), ('X', ('akkorde', 'solo'))):
        dlc = g.config.gen_dir(cfg) / 'dlc' / lang
        dlc.mkdir(parents=True)
        green, yellow = suffixes
        for name in ('A_001---Title_v1_p.psarc', f'A_001---Title-{yellow}_v1_p.psarc',
                     'A_001---Title-drop-D_v1_p.psarc', f'A_001---Title-{green}_v1_p.psarc'):
            (dlc / name).write_bytes(b'x')
        assert g.package_colours(cfg, lang, 1) == ['blue', 'green', 'yellow', 'red'], lang


def _orange_config():
    """The built-in package configuration plus a second orange package ' [Bass szóló]' whose suffix ends like yellow's."""
    import copy
    pkgs = PK.default()
    orange = copy.deepcopy(pkgs['packages'][2])
    orange.update(id='orange2', name='Orange 2', rgb=[230, 140, 60], folder='orange2', dlc_suffix='o2',
                  title_suffix={'H': ' [Bass szóló]', 'E': ' [bass solo]', 'X': ' [Bass-Solo]'},
                  lead=[PK.entry('lead')], rhythm=[PK.entry('rhythm_simple')],
                  bass=[PK.entry('bass_walk'), PK.entry('bass_high')])
    pkgs['packages'].append(orange)
    PK.validate(pkgs)
    return pkgs


def test_file_name_suffix_folds_a_title_suffix_like_the_package_file_name():
    assert g.file_name_suffix(' [szóló]') == 'szolo'
    assert g.file_name_suffix(' [drop D]') == 'drop-d'
    assert g.file_name_suffix(' [Bass-Solo]') == 'bass-solo'
    assert g.file_name_suffix('') == ''


def test_package_colours_follow_the_configured_title_suffixes(tmp_path):
    cfg, pkgs = fake_project(tmp_path), _orange_config()
    dlc = g.config.gen_dir(cfg) / 'dlc' / 'H'
    dlc.mkdir(parents=True)
    for name in ('A_001---Title-bass-szolo_v1_p.psarc', 'A_002---Title-szolo_v1_p.psarc',
                 'A_003---Title-unknown_v1_p.psarc', 'A_003---Title-Bass-Szolo_v1_m.psarc'):
        (dlc / name).write_bytes(b'x')
    assert g.package_colours(cfg, 'H', 1, pkgs) == ['orange2']         # the longer suffix wins over yellow's
    assert g.package_colours(cfg, 'H', 2, pkgs) == ['yellow']
    assert g.package_colours(cfg, 'H', 3, pkgs) == ['blue', 'orange2']  # no suffix matches: the unsuffixed package
    assert [c for c, _, _ in g.package_columns(pkgs)] == ['blue', 'green', 'yellow', 'red', 'purple', 'orange',
                                                          'brown', 'white', 'black', 'teal', 'pink', 'sky',
                                                          'khaki', 'slate', 'mint', 'lavender', 'coral', 'olive',
                                                          'lime', 'orange2']
    assert g.package_columns(pkgs)[-1] == ('orange2', 'Orange 2', '\U0001F7E7')   # the nearest square: orange again


def test_nearest_square_of_a_free_colour():
    from sjjgui.songs import nearest_square
    assert [nearest_square(e['cover']) for e in PK.PALETTE.values()] == [
        e['square'] for e in PK.PALETTE.values()]
    assert nearest_square((20, 60, 120)) == '\U0001F7E6'
    assert nearest_square((250, 250, 200)) == '\u2b1c'
    assert nearest_square((200, 20, 20)) == '\U0001F7E5'
    assert nearest_square((0, 0, 0)) == '\u2b1b'


def test_package_config_reads_the_user_file_and_falls_back_on_a_broken_one(tmp_path, monkeypatch):
    monkeypatch.delenv(PK.FORCE_DEFAULT_ENV, raising=False)
    path = tmp_path / 'packages.json'
    cfg = {'rocksmith': {'packages_file': str(path)}}
    PK.save(_orange_config(), path)
    assert [p['id'] for p in g.package_config(cfg)['packages']][-1] == 'orange2'
    path.write_text('{', encoding='utf-8')
    assert g.package_config(cfg) == PK.default()


def test_package_popup_lists_the_resolved_arrangements_of_a_configured_package():
    pkgs = _orange_config()
    lines = g.package_popup_lines(1, 'My Song', 'orange2', {'bass': 1, 'bass_high': 1, 'bass_walk': 1}, pkgs)
    assert lines[1] == ('', 'Orange 2 package')                        # the package's name
    assert [label for label, _ in lines[3:]] == ['Lead:', 'Rhythm:', 'Bass:', 'Bonus Bass:', 'Vocal:']
    assert lines[5][1] == VR.VARIANTS['bass_walk'].description
    # no walking bass: bass_high moves up to the main slot
    lines = g.package_popup_lines(1, 'My Song', 'orange2', {'bass': 1, 'bass_high': 1}, pkgs)
    assert [label for label, _ in lines[3:]] == ['Lead:', 'Rhythm:', 'Bass:', 'Vocal:']
    # a package the song does not get (not in the configuration) names only the vocals
    assert [label for label, _ in g.package_popup_lines(1, 'S', 'cyan', {'bass': 1})[3:]] == ['Vocal:']


def test_song_rows_title_follows_the_chosen_language_before_any_build(tmp_path):
    cfg = fake_project(tmp_path)
    for lang, title in (('H', 'Magyar cim'), ('E', 'English title')):
        d = g.config.gen_dir(cfg) / f'musicxml_{lang}'
        d.mkdir(parents=True)
        (d / 'report.json').write_text(json.dumps([{'number': 1, 'title': title}]), encoding='utf-8')
    assert g.song_rows(cfg, 'H')[0]['title'] == 'Magyar cim'
    assert g.song_rows(cfg, 'E')[0]['title'] == 'English title'
    # a song without its own extraction report still falls back to the (always Hungarian) manifest title
    assert g.song_rows(cfg, 'E')[1]['title'] == 'Second'


def test_song_rows_title_prefers_the_jwpub_over_the_extraction_report(tmp_path):
    cfg = fake_project(tmp_path)
    (tmp_path / 'jwpub').mkdir()
    _fake_jwpub(tmp_path / 'jwpub' / 'sjj_E.jwpub', {1: 'English title from jwpub', 2: 'Second from jwpub'})
    # an extraction report exists too, with a DIFFERENT title for song 1 - the jwpub wins (it is the
    # earliest, most direct source: available right after "Download resources", before any extraction)
    d = g.config.gen_dir(cfg) / 'musicxml_E'
    d.mkdir(parents=True)
    (d / 'report.json').write_text(json.dumps([{'number': 1, 'title': 'Stale extraction title'}]), encoding='utf-8')
    rows = {r['n']: r for r in g.song_rows(cfg, 'E')}
    assert rows[1]['title'] == 'English title from jwpub'
    assert rows[2]['title'] == 'Second from jwpub'
    # song 3 is in neither source: falls all the way back to the (always Hungarian) manifest title
    assert rows[3]['title'] == ''


def test_bad_report_is_flagged(tmp_path):
    cfg = fake_project(tmp_path)
    song = g.config.gen_dir(cfg) / 'rs' / 'H' / '001'
    song.mkdir(parents=True)
    (song / '001_report.json').write_text('{', encoding='utf-8')
    assert g.song_rows(cfg, 'H')[0]['status'] == 'unreadable report'


def test_package_popup_text_names_every_arrangement_with_rocksmiths_own_track_names():
    text = g.package_popup_text(1, 'My Song', 'blue', {'bass': 1, 'bass_high': 1})
    assert 'Song 1 - My Song' in text
    assert 'Blue package' in text
    assert 'Lead: the top voice of the right hand' in text
    assert 'Rhythm: the chord symbols as printed' in text
    assert 'Bonus Rhythm: plain major/minor triads' in text
    assert 'Bass: the lowest left-hand voice, moved an octave down' in text
    assert 'Bonus Bass: the lowest left-hand voice exactly as written' in text
    assert 'Vocal: the lyrics, syllable by syllable' in text


def test_package_popup_text_has_no_bonus_bass_line_with_only_one_bass_variant():
    text = g.package_popup_text(1, 'My Song', 'blue', {'bass': 1})
    assert 'Bass: the lowest left-hand voice, moved an octave down' in text
    assert 'Bonus Bass' not in text


def test_package_popup_text_green_falls_back_to_blues_bass_but_keeps_its_own_rhythm():
    # song has only the plain bass variants (no fifths/octaves): the green package, always made, plays blue's
    # bass lines but still gets its own (power-chord) rhythm guitars - see packages.resolve (arrange.colour_basses)
    text = g.package_popup_text(1, 'My Song', 'green', {'bass': 1})     # bass_high would be green's own reserve
    assert 'Rhythm: power chords' in text
    assert 'Bonus Rhythm' in text
    assert 'the low-octave bass line on the guitar' in text
    assert 'Bass: the lowest left-hand voice, moved an octave down' in text


def test_resources_ready(tmp_path):
    cfg = fake_project(tmp_path)
    assert not g.resources_ready(cfg, 'H')
    (tmp_path / 'sjjls_H.pdf').write_bytes(b'x' * 200_000)
    (tmp_path / 'jwpub').mkdir()
    (tmp_path / 'jwpub' / 'sjj_H.jwpub').write_bytes(b'x')
    assert not g.resources_ready(cfg, 'H')                     # recordings missing
    for n in g.ALL_SONGS:
        (tmp_path / 'mp3' / f'sjjm_H_{n:03d}.mp3').write_bytes(b'x')
    assert not g.resources_ready(cfg, 'H')                     # text files missing
    for n in g.ALL_SONGS:
        (tmp_path / 'mp3' / f'sjjm_H_{n:03d}_text.json').write_text('{}')
    assert g.resources_ready(cfg, 'H')


def test_settings_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    s = g.Settings()
    assert s.get('a', 5) == 5
    s.set('a', 1)
    assert g.Settings().get('a') == 1


def test_place_window_centers_on_the_screen_the_first_time(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    try:
        settings = g.Settings()
        g.place_window(root, settings, 'test', 400, 300)
        root.update_idletasks()
        assert root.winfo_width() == 400
        assert root.winfo_height() == 300
        want_x = (root.winfo_screenwidth() - 400) // 2
        want_y = (root.winfo_screenheight() - 300) // 2
        assert abs(root.winfo_x() - want_x) <= 1
        assert abs(root.winfo_y() - want_y) <= 1
    finally:
        root.destroy()


def test_place_window_restores_a_previously_saved_geometry(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    try:
        settings = g.Settings()
        settings.set('geometry_test', '555x333+10+20')
        g.place_window(root, settings, 'test', 400, 300)
        root.update_idletasks()
        assert (root.winfo_width(), root.winfo_height()) == (555, 333)
        assert (root.winfo_x(), root.winfo_y()) == (10, 20)
    finally:
        root.destroy()


def test_save_window_records_its_own_current_geometry(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    try:
        settings = g.Settings()
        root.geometry('444x222+15+25')
        root.update_idletasks()
        g.save_window(root, settings, 'test')
        assert settings.get('geometry_test') == root.geometry()
    finally:
        root.destroy()


def test_save_window_remembers_zoomed_state_without_its_bogus_geometry(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    try:
        settings = g.Settings()
        root.geometry('444x222+15+25')
        root.update_idletasks()
        g.save_window(root, settings, 'test')
        assert settings.get('geometry_test') == '444x222+15+25'

        monkeypatch.setattr(root, 'state', lambda *a: 'zoomed')
        g.save_window(root, settings, 'test')
        assert settings.get('state_test') == 'zoomed'
        assert settings.get('geometry_test') == '444x222+15+25'

        root2 = tk.Tk()
        try:
            g.place_window(root2, settings, 'test', 400, 300)
            assert root2.state() == 'zoomed'
        finally:
            root2.destroy()
    finally:
        root.destroy()


def _find_button(widget, text):
    for child in widget.winfo_children():
        if child.winfo_class() == 'TButton' and child['text'] == text:
            return child
        found = _find_button(child, text)
        if found:
            return found
    return None


def test_agreement_dialog_buttons_fit_even_with_an_old_small_remembered_size(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    settings = g.Settings()
    settings.set('geometry_agreement', '640x520+20+20')               # what older versions remembered
    seen = {}
    try:
        def look():
            dlg = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
            dlg.update()
            button = _find_button(dlg, 'Decline')
            seen['size'] = (dlg.winfo_width(), dlg.winfo_height())
            seen['button'] = button.winfo_height(), button.winfo_reqheight()
            seen['bottom'] = button.winfo_rooty() + button.winfo_height() <= dlg.winfo_rooty() + dlg.winfo_height()
            button.invoke()
        root.after(50, look)
        g.agreement_dialog(root, settings)
        assert seen['size'][0] >= g.AGREEMENT_MIN[0]
        assert seen['size'][1] >= g.AGREEMENT_MIN[1]
        assert seen['button'][0] >= seen['button'][1]
        assert seen['bottom']
    finally:
        root.destroy()


def test_agreement_scrollbar_shows_only_while_the_text_does_not_fit(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)               # the root stays mapped, as in the other agreement
    settings = g.Settings()                                          # tests: a transient of a withdrawn root is not drawn
    seen = {}
    try:
        def look():
            dlg = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
            dlg.geometry('%dx%d' % g.AGREEMENT_MIN)                  # the smallest window: the text does not fit
            dlg.update()
            seen['small'] = dlg.scrollbar.shown
            seen['first'] = dlg.text.yview()[0]
            dlg.text.yview_moveto(1.0)                               # scrolling works although the text is read-only
            dlg.update()
            seen['scrolled'] = dlg.text.yview()
            dlg.geometry('1400x2400')                                # resized large: everything fits
            for _ in range(100):                                     # Linux Tk measures the lines in the background and
                dlg.update()                                         # reports an intermediate fraction first (seen
                if not dlg.scrollbar.shown:                          # under Xvfb), so wait for the final one (max 2 s)
                    break
                dlg.after(20)
            seen['large'] = dlg.scrollbar.shown, dlg.text.yview()
            dlg.geometry('%dx%d' % g.AGREEMENT_MIN)                  # and small again
            dlg.update()
            seen['again'] = dlg.scrollbar.shown
            _find_button(dlg, 'Decline').invoke()
        root.after(50, look)
        g.agreement_dialog(root, settings)
        assert seen['small'] is True
        assert seen['first'] == 0.0
        assert seen['scrolled'][0] > 0.0
        assert seen['scrolled'][1] == 1.0
        assert seen['large'] == (False, (0.0, 1.0))
        assert seen['again'] is True
    finally:
        root.destroy()


def test_auto_scrollbar_follows_the_visible_fraction():
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    root.withdraw()
    from sjjgui import autoscroll
    try:
        assert autoscroll.fits('0.0', '1.0')
        assert autoscroll.fits(0, 1)
        assert not autoscroll.fits('0.0', '0.5')
        assert not autoscroll.fits('0.2', '1.0')
        win = tk.Toplevel(root)
        win.geometry('300x200')
        frame, text, bar = autoscroll.scrolled_text(win, wrap='word', height=5)
        frame.pack(fill='both', expand=True)
        win.update()
        assert not bar.shown                                         # empty: hidden from the start
        text.insert('1.0', '\n'.join('line %d' % i for i in range(100)))
        win.update()
        assert bar.shown
        assert bar.grid_info()['column'] == 1
        assert bar['command']
        assert text['yscrollcommand']
        bar.set('0.0', '1.0')
        assert not bar.shown
        assert bar.get() == (0.0, 1.0)
        bar.set('0.25', '0.5')
        assert bar.shown
        assert bar.get() == (0.25, 0.5)
        text.delete('1.0', 'end')
        win.update()
        assert not bar.shown
    finally:
        root.destroy()


def test_agreement_dialog_places_on_open_and_saves_on_decline(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    placed, saved = [], []
    monkeypatch.setattr(dialogs, 'place_window', lambda win, settings, key, w, h: placed.append((key, w, h)))
    monkeypatch.setattr(dialogs, 'save_window', lambda win, settings, key: saved.append(key))
    settings = g.Settings()
    monkeypatch.setattr(dialogs, 'default_language', lambda: 'en')
    lic = tmp_path / 'LICENSE.md'
    lic.write_text('PolyForm <Noncommercial> & Additional Terms', encoding='utf-8')
    monkeypatch.setattr(sjjgui.settings, 'LICENSE', lic)
    opened = []
    monkeypatch.setattr(g.webbrowser, 'open', opened.append)
    try:
        def decline_soon():
            dlg = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
            link = next(w for w in dlg.winfo_children() if isinstance(w, g.ttk.Label) and 'license' in w['text'])
            link.event_generate('<Button-1>')
            _find_button(dlg, 'Decline').invoke()
        root.after(50, decline_soon)
        ok = g.agreement_dialog(root, settings)
        assert ok is False
        assert placed == [('agreement', *g.AGREEMENT_SIZE)]
        assert saved == ['agreement']
        page = tmp_path / 'data' / 'LICENSE.html'                    # the link opens the license as an HTML page
        assert opened == [page.resolve().as_uri()]
        assert 'PolyForm &lt;Noncommercial&gt; &amp; Additional Terms' in page.read_text(encoding='utf-8')
        assert 'LICENSE.md' in g.AGREEMENT
        assert g.LICENSE.name == 'LICENSE.md'
    finally:
        root.destroy()


def test_window_smoke(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(g.App, 'begin', lambda self: None)
    app = g.App(root)
    try:
        root.update()
        assert str(app.btn_start['state']) == 'disabled'
        assert str(app.btn_download['state']) == 'disabled'
        assert str(app.btn_check['state']) == 'disabled'
        assert 'personal' in g.AGREEMENT
    finally:
        root.destroy()


def test_app_places_its_window_on_startup_and_saves_it_on_close(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(g.App, 'begin', lambda self: None)
    placed, saved = [], []
    monkeypatch.setattr(g, 'place_window', lambda win, settings, key, w, h: placed.append((win, key, w, h)))
    app = g.App(root)
    assert placed == [(root, 'main', 1280, 760)]
    monkeypatch.setattr(g, 'save_window', lambda win, settings, key: saved.append((win, key)))
    app.proc = None
    app.on_close()                                                 # destroys root itself
    assert saved == [(root, 'main')]


def test_song_selection_checkboxes(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    cfg = fake_project(tmp_path)
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(g.App, 'begin', lambda self: None)
    app = g.App(root)
    try:
        app.cfg = cfg
        app.lang.set('H')
        app.refresh_list()
        all_n = {r['n'] for r in app.rows}
        # freshly loaded: everything is selected by default
        assert app.selected() == all_n
        assert app.tree.set('1', 'sel') == g.App.sel_char(True)
        assert app.tree.heading('sel')['text'] == '☑'                  # header mirrors: all selected

        app.toggle_selected(1)
        assert app.selected() == all_n - {1}
        assert app.tree.set('1', 'sel') == g.App.sel_char(False)
        assert app.tree.heading('sel')['text'] == '⊟'                  # tri-state: some selected
        app.toggle_selected(1)                                       # toggling again selects it back
        assert app.selected() == all_n
        assert app.tree.heading('sel')['text'] == '☑'

        app.deselect_all()
        assert app.selected() == set()
        assert all(app.tree.set(str(n), 'sel') == g.App.sel_char(False) for n in all_n)
        assert app.tree.heading('sel')['text'] == '☐'                  # none selected

        app.select_all()
        assert app.selected() == all_n
        assert all(app.tree.set(str(n), 'sel') == g.App.sel_char(True) for n in all_n)
        assert app.tree.heading('sel')['text'] == '☑'

        # clicking the header checkbox toggles between all and none selected
        app.toggle_all()
        assert app.selected() == set()
        assert app.tree.heading('sel')['text'] == '☐'
        app.toggle_all()
        assert app.selected() == all_n
        assert app.tree.heading('sel')['text'] == '☑'

        # ...but not while busy
        app.busy = True
        app.toggle_all()
        assert app.selected() == all_n
        app.busy = False

        # a real click on the checkbox cell of row 1 toggles it...
        click = click_cell(app, '1', 'sel')
        app.on_tree_click(click)
        assert app.selected() == all_n - {1}
        # ...but not while busy: the same click is a no-op
        app.busy = True
        app.on_tree_click(click)
        assert app.selected() == all_n - {1}
    finally:
        root.destroy()


def test_package_columns_show_squares_and_are_clickable(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    cfg = fake_project(tmp_path)
    dlc = g.config.gen_dir(cfg) / 'dlc' / 'H'
    dlc.mkdir(parents=True)
    for name in ('A_001---First_v1_p.psarc', 'A_001---First-szolo_v1_p.psarc'):
        (dlc / name).write_bytes(b'x')
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(g.App, 'begin', lambda self: None)
    app = g.App(root)
    try:
        app.cfg = cfg
        app.lang.set('H')
        app.refresh_list()
        root.update()
        # song 1: blue + yellow package -> those two columns show their square, green/red stay empty
        squares = {pid: sq for pid, _name, sq in g.package_columns(app.packages)}
        assert app.tree.set('1', 'blue') == squares['blue'] == '\U0001F7E6'
        assert app.tree.set('1', 'yellow') == squares['yellow']
        assert app.tree.set('1', 'green') == ''
        assert app.tree.set('1', 'red') == ''
        # song 2 has no package yet: every package column is empty
        assert all(app.tree.set('2', c) == '' for c in squares)

        before = set(root.winfo_children())
        ev = click_cell(app, '1', 'yellow')
        app.on_tree_click(ev)
        popup = next(c for c in root.winfo_children() if c not in before)
        assert popup.title() == 'Yellow package'
        assert 'Song 1' in popup.winfo_children()[0].get('1.0', 'end')
        popup.destroy()

        # hovering a filled square shows the hand cursor; an empty one (red, song 1 has none) does not
        app.on_tree_motion(ev)
        assert str(app.tree['cursor']) == 'hand2'
        app.on_tree_motion(click_cell(app, '1', 'red'))
        assert str(app.tree['cursor']) == ''

        # clicking an empty package cell (song 2, blue) does nothing
        before = set(root.winfo_children())
        app.on_tree_click(click_cell(app, '2', 'blue'))
        assert set(root.winfo_children()) == before

        # a changed package configuration rebuilds the package columns at the next refresh
        assert app.reload_packages() is False
        monkeypatch.delenv(PK.FORCE_DEFAULT_ENV, raising=False)
        PK.save(_orange_config(), PK.user_path(app.cfg))
        app.refresh_list()
        assert app.cols[4:24] == ('blue', 'green', 'yellow', 'red', 'purple', 'orange', 'brown', 'white',
                                    'black', 'teal', 'pink', 'sky', 'khaki', 'slate', 'mint', 'lavender', 'coral',
                                    'olive', 'lime', 'orange2')
        assert app.cols[24] == 'title'
        assert app.tree.heading('orange2')['text'] == 'Orange 2'
        assert app.tree.set('1', 'orange2') == ''
        assert app.tree.set('1', 'title') == 'First'
        assert app.reload_packages() is False
    finally:
        root.destroy()


def test_set_busy_disables_the_song_list_visually(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    cfg = fake_project(tmp_path)
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(g.App, 'begin', lambda self: None)
    app = g.App(root)
    try:
        app.cfg = cfg
        app.lang.set('H')
        app.refresh_list()
        assert not app.tree.instate(['disabled'])
        app.set_busy(True)
        assert app.tree.instate(['disabled'])                   # greyed out, matching the other disabled controls
        app.set_busy(False)
        assert not app.tree.instate(['disabled'])
    finally:
        root.destroy()


def _package_files(gen, cfg):
    """Song 001's generated files in H and E: the shared variant files and, per package of `cfg`, its project, cover,
    vocals and psarc. {package id: [its files]}, plus 'shared': the variant files."""
    from sjjgui import songs as SG
    from sjjrs import arrange
    out = {'shared': []}
    for lang in ('H', 'E'):
        song, dlc = gen / 'rs' / lang / '001', gen / 'dlc' / lang
        song.mkdir(parents=True, exist_ok=True)
        dlc.mkdir(parents=True, exist_ok=True)
        out['shared'] += [song / '001_lead.xml', song / '001_bass.xml', song / '001.ogg']
        for p in cfg['packages']:
            suffix = SG.file_name_suffix(p['title_suffix'][lang])
            title = 'Title_001---Song-name' + (f'-{suffix}' if suffix else '')
            out.setdefault(p['id'], []).extend([
                song / p['folder'] / f'001{p["dlc_suffix"]}.rs2dlc', song / arrange.package_file(1, 'cover', p['folder'], 'png'),
                song / arrange.vocals_file(1, p['folder']), dlc / f'{title}_v1_V1.1.0_p.psarc'])
    for f in (f for files in out.values() for f in files):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text('x', encoding='utf-8')
    return out


@pytest.fixture
def package_app(tmp_path, monkeypatch):
    """A window on a fake project (songs listed in H) whose version has generated rs/ and dlc/ folders (song 001 in H
    and E with the default packages' files: app.package_files, by _package_files)."""
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    cfg = fake_project(tmp_path)
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(g.App, 'begin', lambda self: None)
    monkeypatch.delenv(PK.FORCE_DEFAULT_ENV, raising=False)
    gen = g.config.gen_dir(cfg)
    for sub in ('rs/H/001', 'rs/E', 'dlc/H', 'dlc/X'):
        (gen / sub).mkdir(parents=True, exist_ok=True)
        (gen / sub / 'f.txt').write_text('x', encoding='utf-8')
    files = _package_files(gen, PK.default())
    app = g.App(root)
    app.cfg = cfg
    app.lang.set('H')
    app.ready = True                                            # as language_chosen sets it with the resources there
    app.refresh_list()
    app.package_files = files
    yield app
    root.destroy()


def test_package_button_opens_the_editor_only_when_idle(package_app, monkeypatch):
    app = package_app
    opened = []

    class FakeEditor:
        def __init__(self, master, cfg, settings, on_save, availability=None, missing=(), active_file=None):
            opened.append((master, cfg, settings, on_save))
            opened.append((availability, missing))
            assert active_file == g.PK.user_path(app.cfg)

        def wait_window(self):
            opened.append('waited')

    monkeypatch.setattr(g, 'PackageEditorWindow', FakeEditor)
    assert str(app.btn_packages['state']) == 'normal'
    app.set_busy(True)
    assert str(app.btn_packages['state']) == 'disabled'
    app.open_package_editor()                                   # a job runs: nothing opens
    app.set_busy(False)
    assert str(app.btn_packages['state']) == 'normal'
    app.calibrating = True
    app.open_package_editor()
    app.calibrating = False
    assert opened == []
    app.btn_packages.invoke()
    master, cfg, settings, on_save = opened[0]
    assert master is app.root
    assert cfg is app.packages
    assert settings is app.settings
    assert on_save == app.save_packages
    assert opened[1] == app.package_coverage_input()
    assert opened[2] == 'waited'


def test_package_coverage_input_reads_the_reports_of_the_selected_language(package_app):
    app = package_app
    app.lang.set('')
    assert app.package_coverage_input() == (None, [])
    app.lang.set('H')
    app.rows = [{'n': 1}, {'n': 2}, {'n': 3}]
    song = g.config.gen_dir(app.cfg) / 'rs' / 'H' / '002'
    song.mkdir(parents=True)
    (song / '002_report.json').write_text(json.dumps({'parts': {'lead': {}, 'bass': {}}}), encoding='utf-8')
    availability, missing = app.package_coverage_input()
    assert {n: set(av) for n, av in availability.items()} == {2: set(PK.available({'lead': {}, 'bass': {}}))}
    assert availability[2].dropped == {}                    # PK.Available: carries the song's dropped arrangements
    assert missing == [1, 3]


def test_saving_a_changed_layout_deletes_only_the_changed_packages_files(package_app, monkeypatch):
    app = package_app
    gen = g.config.gen_dir(app.cfg)
    (gen / 'apk').mkdir()                                       # other generated folders stay
    asked = []
    monkeypatch.setattr(PE, 'ask_save', lambda parent, text: asked.append(text) or True)

    def edit_and_save(win):                                     # the user recolours green, removes red, adds Hugó
        win.model.set_rgb('green', [60, 60, 60])
        win.model.remove_package('red')
        pid = win.model.add_package()
        win.model.set_package_name(pid, 'Hugó')
        win.model.set_rgb(pid, [0, 255, 255])
        win.save()

    monkeypatch.setattr(g.PackageEditorWindow, 'wait_window', edit_and_save)
    assert 'purple2' not in app.cols
    app.open_package_editor()
    assert len(asked) == 1
    assert '• Green - colour changed' in asked[0]
    assert '• Red - removed' in asked[0]
    assert '• Hugó - new package' in asked[0]
    assert 'Kept: Blue, Yellow, Purple, Orange, Brown, White, Black, Teal, Pink, Sky, Khaki, Slate, Mint, Lavender, Coral, Olive, Lime.' in asked[0]
    files = app.package_files
    assert not [f for pid in ('green', 'red') for f in files[pid] if f.exists()]
    assert all(f.is_file() for pid in ('blue', 'yellow', 'purple', 'orange', 'brown', 'shared') for f in files[pid])
    assert (gen / 'apk').is_dir()
    assert (gen / 'rs' / 'H' / '001' / 'f.txt').is_file()
    saved = json.loads(PK.user_path(app.cfg).read_text(encoding='utf-8'))
    assert 'red' not in [p['id'] for p in saved['packages']]
    added = saved['packages'][-1]['id']
    assert added == 'hugo'
    assert added not in [p['id'] for p in PK.default()['packages']]
    assert app.cols[4 + len(saved['packages']) - 1] == added   # the song table got the new package column
    assert app.tree.set('1', added) == ''
    assert app.tree.exists('1')                                 # the list was refreshed, its rows are back


def test_saving_only_renamed_or_moved_packages_writes_without_a_question(package_app, monkeypatch):
    app = package_app
    monkeypatch.setattr(PE, 'ask_save', lambda *a: pytest.fail('asked'))

    def rename_and_save(win):
        win.model.set_package_name('green', 'Grün')
        win.model.shift_package('yellow', 1)
        win.save()

    monkeypatch.setattr(g.PackageEditorWindow, 'wait_window', rename_and_save)
    app.open_package_editor()
    assert all(f.is_file() for files in app.package_files.values() for f in files)
    assert [p['name'] for p in PK.load(PK.user_path(app.cfg))['packages'] if p['id'] == 'green'] == ['Grün']


def test_saving_cancelled_in_the_confirmation_changes_nothing(package_app, monkeypatch):
    app = package_app
    monkeypatch.setattr(PE, 'ask_save', lambda *a: False)
    closed = []

    def recolour_and_save(win):
        win.model.set_rgb('green', [60, 60, 60])
        win.save()
        closed.append(not win.winfo_exists())
        win.destroy()

    monkeypatch.setattr(g.PackageEditorWindow, 'wait_window', recolour_and_save)
    app.open_package_editor()
    assert closed == [False]
    assert not PK.user_path(app.cfg).exists()
    assert all(f.is_file() for files in app.package_files.values() for f in files)


def test_saving_reports_files_that_could_not_be_deleted(package_app, monkeypatch):
    app = package_app
    warned = []
    real_unlink = Path.unlink

    def unlink(self, *a, **k):                                  # the psarc files are "in use"
        if self.suffix == '.psarc':
            raise PermissionError(self)
        real_unlink(self, *a, **k)

    monkeypatch.setattr(Path, 'unlink', unlink)
    monkeypatch.setattr(g.messagebox, 'showwarning', lambda *a, **k: warned.append(a[1]))
    app.ready = False                                          # no song list: only the package columns are refreshed
    cfg = _orange_config()
    cfg['packages'] = [p for p in cfg['packages'] if p['id'] != 'brown']
    app.save_packages(cfg)
    assert warned
    assert warned[0].startswith('2 generated file(s) could not be deleted')   # brown's psarc, H and E
    brown = app.package_files['brown']
    assert [f.suffix for f in brown if f.exists()] == ['.psarc', '.psarc']
    assert PK.load(PK.user_path(app.cfg))['packages'] == cfg['packages']
    assert 'orange2' in app.cols


def test_start_passes_only_the_selected_songs(tmp_path, monkeypatch):
    cfg = fake_project(tmp_path)
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)

    class FakeApp:
        lang = type('V', (), {'get': staticmethod(lambda: 'H')})()
        rows = [{'n': 1}, {'n': 2}, {'n': 3}]
        selected_by_lang = {'H': {1, 3}}
        finished = None
        short_scale_var = type('V', (), {'get': staticmethod(lambda: True)})()

        def platforms(self):
            return ['pc', 'mac']

        def selected(self):
            return self.selected_by_lang.setdefault(self.lang.get(), {r['n'] for r in self.rows})

        def run_jobs(self, jobs, done):
            self.captured = jobs

        def pipeline_done(self, ok):
            pass

    app = FakeApp()
    g.App.start(app)
    argv = [str(a) for a in app.captured[0][1]]
    assert argv[-2:] == ['1', '3']                                    # sorted, song 2 left out
    assert '--platforms=pc,mac' in argv
    assert '--bass-short-scale' in argv
    # make_all.py's --lang takes nargs='*' (several languages); passed as separate tokens ('--lang', 'H', '1', '3')
    # argparse's own ambiguity resolution swallows the song numbers into --lang too, leaving no songs selected
    # and a bogus language "1" (reproduced below with the same nargs='*'/nargs='*' shape as make_all.py's parser).
    # The '--lang=H' form used here binds exactly one value and avoids it.
    assert argv[1] == '--lang=H'
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('songs', nargs='*')
    ap.add_argument('--lang', nargs='*')
    ap.add_argument('--platforms')
    ap.add_argument('--bass-short-scale', action='store_true')
    parsed = ap.parse_args(argv[1:])
    assert parsed.lang == ['H']
    assert parsed.platforms == 'pc,mac'
    assert parsed.songs == ['1', '3']
    assert len(app.captured) == 1                                     # the debug pages come from make_all's align


def test_generate_check_track_only_realigns_the_selected_songs(tmp_path, monkeypatch):
    """Unlike start(), it must stop before "check"/"build" (no DLC-Builder checks, no packaging)."""
    cfg = fake_project(tmp_path)
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)

    class FakeApp:
        lang = type('V', (), {'get': staticmethod(lambda: 'H')})()
        rows = [{'n': 1}, {'n': 2}, {'n': 3}]
        selected_by_lang = {'H': {1, 3}}

        def selected(self):
            return self.selected_by_lang.setdefault(self.lang.get(), {r['n'] for r in self.rows})

        def run_jobs(self, jobs, done):
            self.captured = jobs

        def check_track_done(self, ok):
            pass

    app = FakeApp()
    g.App.generate_check_track(app)
    assert len(app.captured) == 1                                        # a single job, no tap-reports job
    argv = [str(a) for a in app.captured[0][1]]
    assert argv[-2:] == ['1', '3']
    assert '--to-step' in argv
    assert argv[argv.index('--to-step') + 1] == 'align'


def test_generate_check_track_job_details_and_empty_selection(monkeypatch):
    shown = []
    monkeypatch.setattr(g.messagebox, 'showinfo', lambda *a, **k: shown.append((a, k)))

    class FakeApp:
        lang = type('V', (), {'get': staticmethod(lambda: 'E')})()
        sel = {1}
        captured = None

        def selected(self):
            return self.sel

        def run_jobs(self, jobs, done):
            self.captured = (jobs, done)

        def check_track_done(self, ok):
            pass

    app = FakeApp()
    g.App.generate_check_track(app)
    jobs, done = app.captured
    title, argv, flag = jobs[0]
    assert title == 'Arrangement preview: alignment from the taps'
    assert Path(argv[0]).name == 'make_all.py'
    assert argv[1] == '--lang=E'
    assert flag is True
    assert done == app.check_track_done
    assert shown == []

    app.sel = set()
    app.captured = None
    g.App.generate_check_track(app)
    assert app.captured is None
    assert shown == [(('Nothing selected', 'Select at least one song (checkbox column) before starting.'), {})]


def test_action_buttons_require_resources_and_a_selection(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    cfg = fake_project(tmp_path)
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(g.App, 'begin', lambda self: None)
    monkeypatch.setattr(g, 'resources_ready', lambda cfg, lang: True)
    app = g.App(root)
    try:
        app.cfg = cfg
        for r in app.reqs:
            r.ok = True                                           # all requirements met, as check_requirements() would set it
        app.lang.set('H')
        app.language_chosen()                                     # computes self.ready and refreshes the song list
        assert str(app.btn_start['state']) == 'normal'
        assert str(app.btn_check['state']) == 'normal'

        app.deselect_all()
        assert str(app.btn_start['state']) == 'disabled'
        assert str(app.btn_check['state']) == 'disabled'

        app.select_all()
        assert str(app.btn_start['state']) == 'normal'
        assert str(app.btn_check['state']) == 'normal'

        app.set_busy(True)
        assert str(app.btn_start['state']) == 'disabled'
        assert str(app.btn_check['state']) == 'disabled'
        app.set_busy(False)
        assert str(app.btn_start['state']) == 'normal'
        assert str(app.btn_check['state']) == 'normal'
    finally:
        root.destroy()


def _fake_finders(app, found):
    """Replace each requirement's finder: keys in `found` are met (path, version within bounds), the rest missing."""
    for r in app.reqs:
        ok = r.key in found
        r.finder = lambda p, ok=ok, r=r: (found[r.key], r.minimum) if ok else (None, None)
        if isinstance(r, g.WwiseRequirement):
            r.directx = lambda: True                                  # this machine's DirectX does not matter


def test_language_needs_only_the_required_tools(gui, tmp_path, monkeypatch):
    monkeypatch.setattr(g, 'resources_ready', lambda cfg, lang: False)
    logs = []
    monkeypatch.setattr(gui, 'log', logs.append)
    _fake_finders(gui, {'wwise': 'w', 'dotnet': 'd.exe', 'git': 'g.exe'})
    gui.check_requirements()
    assert gui.required_ok()
    assert not gui.android_ok()
    assert all(str(b['state']) == 'normal' for b in gui.lang_buttons)
    assert any(line.startswith('The Android app cannot be built: Java JDK, Android SDK') for line in logs)
    assert 'All requirements are met. Choose a language.' in logs
    gui.lang.set('H')
    gui.language_chosen()
    assert str(gui.btn_download['state']) == 'normal'
    texts = [w['text'] for w in gui.req_frame.winfo_children() if isinstance(w, g.ttk.Label)]
    assert texts == ['Android app (optional):', "Recording's bass (optional):"]

    logs.clear()
    _fake_finders(gui, {'jdk': 'j', 'android_sdk': 's'})
    gui.check_requirements()
    assert gui.android_ok()
    assert not gui.required_ok()
    assert all(str(b['state']) == 'disabled' for b in gui.lang_buttons)
    assert not any('Android app cannot' in line for line in logs)
    assert gui.lang.get() == ''


def test_tool_env_passes_the_android_tools_only_when_ok(gui, tmp_path, monkeypatch):
    for var in ('JAVA_HOME', 'ANDROID_HOME', 'ANDROID_SDK_ROOT'):
        monkeypatch.delenv(var, raising=False)
    by = {r.key: r for r in gui.reqs}
    for r in gui.reqs:
        r.path, r.ok = None, False
    env = gui.tool_env()
    assert 'JAVA_HOME' not in env
    assert 'ANDROID_HOME' not in env
    jdk, sdk = str(tmp_path / 'jdk'), str(tmp_path / 'sdk')
    by['jdk'].path, by['android_sdk'].path = jdk, sdk                            # found but not ok: not passed
    assert 'JAVA_HOME' not in gui.tool_env()
    assert 'ANDROID_HOME' not in gui.tool_env()
    by['jdk'].ok = by['android_sdk'].ok = True
    env = gui.tool_env()
    assert env['JAVA_HOME'] == jdk
    assert env['PATH'].split(g.os.pathsep)[0] == str(Path(jdk) / 'bin')
    assert env['ANDROID_HOME'] == env['ANDROID_SDK_ROOT'] == sdk


def test_tool_env_puts_the_chosen_git_on_the_path(gui, tmp_path):
    for r in gui.reqs:
        r.path, r.ok = None, False
    git = tmp_path / 'Git' / 'cmd' / 'git.exe'
    next(r for r in gui.reqs if r.key == 'git').path = str(git)
    assert gui.tool_env()['PATH'].split(g.os.pathsep)[0] == str(git.parent)    # make_all.py finds it with which()


def test_apk_button_needs_only_the_android_tools_and_no_job(gui, monkeypatch):
    monkeypatch.setattr(g, 'resources_ready', lambda cfg, lang: False)
    _fake_finders(gui, {'jdk': 'j', 'android_sdk': 's'})              # the Rocksmith tools are missing, no language
    gui.check_requirements()
    assert str(gui.btn_apk['state']) == 'normal'
    gui.set_busy(True)
    assert str(gui.btn_apk['state']) == 'disabled'
    gui.set_busy(False)
    assert str(gui.btn_apk['state']) == 'normal'
    _fake_finders(gui, {'wwise': 'w', 'dotnet': 'd.exe', 'git': 'g.exe', 'jdk': 'j'})
    gui.check_requirements()
    assert str(gui.btn_apk['state']) == 'disabled'


def test_apk_button_opens_the_folder_of_an_existing_apk(gui, monkeypatch):
    shown, jobs = [], []
    monkeypatch.setattr(g, 'show_folder', shown.append)
    monkeypatch.setattr(gui, 'run_jobs', lambda j, done: jobs.append(j))
    apk = g.build_apk.apk_path(gui.cfg)
    apk.parent.mkdir(parents=True)
    apk.write_bytes(b'apk')
    gui.build_android_app()
    assert shown == [apk.parent]
    assert jobs == []


def test_apk_button_builds_a_missing_apk_and_opens_its_folder(gui, monkeypatch):
    shown, logs, jobs = [], [], []
    monkeypatch.setattr(g, 'show_folder', shown.append)
    monkeypatch.setattr(gui, 'log', logs.append)
    monkeypatch.setattr(gui, 'run_jobs', lambda j, done: jobs.append((j, done)))
    gui.build_android_app()
    (job, done), = jobs
    assert job == [('Android app (APK)', [g.HERE / 'build_apk.py'], True)]
    done(False)                                                       # the build failed
    assert shown == []
    assert logs[-1] == 'The APK could not be built, see the messages above.'
    apk = g.build_apk.apk_path(gui.cfg)
    apk.parent.mkdir(parents=True)
    apk.write_bytes(b'apk')
    done(True)
    assert shown == [apk.parent]
    assert str(apk) in logs[-1]


def test_every_language_shows_whether_its_resources_are_downloaded(gui, monkeypatch):
    monkeypatch.setitem(gui.cfg['scores'], 'E', gui.cfg['scores']['H'])
    monkeypatch.setitem(gui.cfg['scores'], 'X', gui.cfg['scores']['H'])
    monkeypatch.setattr(g, 'resources_ready', lambda cfg, lang: lang == 'E')
    gui.language_chosen()
    assert [gui.lang_marks[c]['text'] for c in 'HEX'] == ['✘', '✔', '✘']
    assert gui.lang_tips == {'H': g.NOT_READY_TIP, 'E': g.READY_TIP, 'X': g.NOT_READY_TIP}
    assert 'Download resources' in g.NOT_READY_TIP

    gui.root.update()
    gui.schedule_info_tip(gui.lang_marks['H'], gui.lang_tips['H'])     # hover: the tooltip says what the mark means
    assert gui._info_tip_job is not None
    gui.show_info_tip(gui.lang_marks['H'], gui.lang_tips['H'])
    assert [w.cget('text') for w in gui._info_tip.winfo_children()] == [g.NOT_READY_TIP]
    gui.hide_info_tip()
    gui.schedule_info_tip(gui.lang_marks['H'], None)                   # no text yet: no tooltip
    assert gui._info_tip_job is None


def test_the_apk_button_says_build_until_the_apk_exists_then_show(gui, monkeypatch):
    monkeypatch.setattr(g, 'resources_ready', lambda cfg, lang: False)
    _fake_finders(gui, {})                                             # no Android tools
    gui.check_requirements()
    assert (gui.btn_apk['text'], str(gui.btn_apk['state'])) == ('Build', 'disabled')
    apk = g.build_apk.apk_path(gui.cfg)
    apk.parent.mkdir(parents=True)
    apk.write_bytes(b'apk')
    gui.language_chosen()                                              # showing the folder needs no tools
    assert (gui.btn_apk['text'], str(gui.btn_apk['state'])) == ('Show', 'normal')
    gui.set_busy(True)
    assert str(gui.btn_apk['state']) == 'disabled'


def test_the_controls_and_three_console_lines_always_stay_visible(gui):
    root = gui.root
    root.deiconify()
    root.state('normal')

    def layout():
        return root.winfo_width(), root.winfo_height(), gui.tree.winfo_width(), gui.body.winfo_height()

    def settle():
        """Map / resize, then measure and apply - repeated until the layout stops changing: the window manager
        resizes asynchronously, so a fixed number of rounds is too few on a loaded machine."""
        seen, steady = None, 0
        for _ in range(200):
            root.update()
            gui.keep_controls_visible()
            root.update()
            now = layout()
            steady = steady + 1 if now == seen else 0
            seen = now
            if steady >= 3:
                return
            time.sleep(0.01)

    def check():
        need = gui.controls.winfo_reqheight()
        assert gui.body.winfo_height() >= need
        assert gui.console_frame.winfo_height() >= gui.console_min_h
        assert gui.tree.winfo_width() >= g.App.TREE_MIN_W

    settle()                                                        # measured at the default size first
    root.geometry('300x300')                                        # far below the minimum: clamped to it
    settle()
    assert (root.winfo_width(), root.winfo_height()) == gui.min_size
    check()
    root.geometry(f'{gui.min_size[0] + 400}x{gui.min_size[1] + 160}')
    settle()
    gui.paned.sash_place(0, 0, 10)                                  # the sash stops below the controls
    settle()
    check()
    gui.paned.sash_place(0, 0, 5000)                                # ... and above three console lines
    settle()
    check()
    root.geometry(f'{gui.min_size[0] + 400}x{gui.min_size[1]}')     # shrinking takes from the upper pane, not the console
    settle()
    check()
    assert gui.tree.xview() != (0.0, 1.0)                           # narrower than its columns: scrolls sideways


def test_show_folder(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(g.os, 'startfile', opened.append, raising=False)
    g.show_folder(tmp_path)
    assert opened == [tmp_path]
    monkeypatch.delattr(g.os, 'startfile')
    monkeypatch.setattr(g.webbrowser, 'open', opened.append)
    g.show_folder(tmp_path)
    assert opened[-1] == tmp_path.as_uri()


def test_fmt_mmss():
    assert g.fmt_mmss(0) == '00:00'
    assert g.fmt_mmss(75.6) == '01:16'
    assert g.fmt_mmss(-5) == '00:00'                                  # never negative


def test_check_player_play_pause_seek_and_close(tmp_path, monkeypatch):
    pytest.importorskip('sounddevice')
    monkeypatch.setattr(g.sd, 'OutputStream', FakeStream)
    write_wav(tmp_path / 'song.wav', np.zeros(8000), sr=8000)
    cp = g.CheckPlayer()
    cp.load(tmp_path / 'song.wav')
    assert cp.duration() == pytest.approx(1.0)
    assert cp.position() == 0.0

    cp.play()
    assert cp.active()
    stream = cp.stream
    cb = stream.kw['callback']
    out = np.zeros((256, 1), dtype=np.float32)
    cb(out, 256, None, None)
    assert cp.position() == pytest.approx(256 / 8000)

    cp.seek(0.5)
    assert cp.position() == pytest.approx(0.5)

    cp.pause()
    assert not cp.active()
    cp.play()                                                        # resumes the SAME stream, not a new one
    assert cp.active()
    assert cp.stream is stream

    cp.close()
    assert cp.data is None
    assert cp.path is None
    assert not cp.active()


def test_check_player_callback_stops_at_the_end(tmp_path, monkeypatch):
    monkeypatch.setattr(g.sd, 'OutputStream', FakeStream)
    write_wav(tmp_path / 'song.wav', np.zeros(300), sr=8000)
    cp = g.CheckPlayer()
    cp.load(tmp_path / 'song.wav')
    cp.play()
    cb = cp.stream.kw['callback']
    out = np.zeros((256, 1), dtype=np.float32)
    cb(out, 256, None, None)                                          # first 256 of 300 samples
    assert cp.position() == pytest.approx(256 / 8000)
    with pytest.raises(g.sd.CallbackStop):
        cb(out, 256, None, None)                                      # the last 44 samples finish it
    assert cp.position() == pytest.approx(300 / 8000)


def test_check_player_seek_and_position_without_a_loaded_file():
    cp = g.CheckPlayer()
    cp.seek(1.0)                                                      # no-op: nothing loaded
    assert cp.position() == 0.0
    assert cp.duration() == 0.0
    cp.play()                                                         # no-op too


def _mixing_player(tmp_path, part, recording, sr=8000, rec_sr=8000):
    write_wav(tmp_path / 'part.wav', part, sr=sr)
    cp = g.CheckPlayer()
    if recording is None:
        cp.load(tmp_path / 'part.wav')
    else:
        write_wav(tmp_path / 'rec.wav', recording, sr=rec_sr)
        cp.load(tmp_path / 'part.wav', tmp_path / 'rec.wav')
    cp.play()
    return cp


def _block(cp, frames):
    out = np.zeros((frames, 1), dtype=np.float32)
    cp.stream.kw['callback'](out, frames, None, None)
    return out[:, 0]


def test_check_player_mixes_part_and_recording_with_their_volumes(tmp_path, monkeypatch):
    monkeypatch.setattr(g.sd, 'OutputStream', FakeStream)
    cp = _mixing_player(tmp_path, np.full(1000, 0.25), np.full(1000, 0.5))
    assert (cp.part_gain, cp.recording_gain) == (1.0, 0.7)
    assert _block(cp, 100) == pytest.approx(0.25 + 0.7 * 0.5, abs=1e-3)

    cp.set_part_gain(0.0)                                             # while playing: the recording alone
    cp.set_recording_gain(1.0)
    assert _block(cp, 100) == pytest.approx(0.5, abs=1e-3)
    cp.set_part_gain(1.0)
    cp.set_recording_gain(0.0)
    assert _block(cp, 100) == pytest.approx(0.25, abs=1e-3)

    cp.set_part_gain(9)                                               # limited to 0 .. 1
    cp.set_recording_gain(-1)
    assert (cp.part_gain, cp.recording_gain) == (1.0, 0.0)


@pytest.mark.parametrize('sign', [1, -1])
def test_check_player_clips_the_mix(tmp_path, monkeypatch, sign):
    monkeypatch.setattr(g.sd, 'OutputStream', FakeStream)
    cp = _mixing_player(tmp_path, np.full(100, 0.9 * sign), np.full(100, 0.9 * sign))
    assert _block(cp, 50) == pytest.approx(sign)


def test_check_player_resamples_and_pads_the_shorter_file(tmp_path, monkeypatch):
    monkeypatch.setattr(g.sd, 'OutputStream', FakeStream)
    cp = _mixing_player(tmp_path, np.full(800, 0.25), np.full(3200, 0.5), sr=8000, rec_sr=16000)
    assert len(cp.recording) == len(cp.data) == 1600                  # the recording is the longer one
    assert cp.duration() == pytest.approx(0.2)
    assert _block(cp, 800) == pytest.approx(0.6, abs=1e-3)
    assert _block(cp, 700) == pytest.approx(0.35, abs=1e-3)           # the part has ended

    cp.close()
    cp = _mixing_player(tmp_path, np.full(1600, 0.25), np.full(800, 0.5))
    assert len(cp.recording) == len(cp.data) == 1600
    cp.seek(0.15)
    assert _block(cp, 100) == pytest.approx(0.25, abs=1e-3)


def test_check_player_without_a_recording_plays_the_part_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(g.sd, 'OutputStream', FakeStream)
    cp = _mixing_player(tmp_path, np.full(100, 0.25), None)
    assert cp.recording is None
    assert _block(cp, 50) == pytest.approx(0.25, abs=1e-3)


@pytest.fixture
def gui(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    root.withdraw()
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(g.App, 'begin', lambda self: None)
    monkeypatch.setattr(g.sd, 'OutputStream', FakeStream)
    app = g.App(root)
    yield app
    root.destroy()


def test_player_panel_starts_disabled_with_the_hint(gui):
    assert str(gui.play_scale['state']) == 'disabled'
    assert str(gui.play_pause_btn['state']) == 'disabled'
    assert str(gui.play_stop_btn['state']) == 'disabled'
    assert gui.play_info['text'] == g.App.PLAY_HINT


def test_playing_a_row_shows_its_title_and_enables_the_controls(gui, tmp_path):
    song = tmp_path / 'song.wav'
    write_wav(song, np.zeros(8000), sr=8000)
    gui.play_row({'n': 5, 'title': 'Test Song', 'play': song})
    assert gui.play_info['text'] == '5 - Test Song'
    assert str(gui.play_scale['state']) == 'normal'
    assert gui.check_player.active()

    gui.toggle_pause()                                                 # pauses
    assert gui.player_paused
    assert not gui.check_player.active()
    assert gui.play_pause_btn['text'] == '▶'
    gui.toggle_pause()                                                 # resumes
    assert not gui.player_paused
    assert gui.check_player.active()
    assert gui.play_pause_btn['text'] == '⏸'

    gui.stop_check_player()
    assert gui.check_player.path is None
    assert str(gui.play_scale['state']) == 'disabled'
    assert gui.play_info['text'] == g.App.PLAY_HINT


def write_mp3_named_wav(path, y, sr=8000):
    """A WAV file under an arrangement preview's .mp3 name (soundfile reads it by its content)."""
    write_wav(path.with_suffix('.wav'), y, sr=sr).replace(path)
    return path


def test_check_tracks_lists_the_arrangements_in_registry_order(tmp_path):
    from sjjgui import playerpanel as PP
    for key in ('vocals', 'bass', 'rhythm_walk_comp', 'lead', 'not_a_variant'):
        write_mp3_named_wav(tmp_path / f'005_check_{key}.mp3', np.zeros(800))
    lead = tmp_path / '005_check_lead.mp3'
    assert PP.check_tracks(5, lead) == [('lead', lead), ('rhythm walk comp', tmp_path / '005_check_rhythm_walk_comp.mp3'),
                                        ('bass', tmp_path / '005_check_bass.mp3'),
                                        ('lyrics timing', tmp_path / '005_check_vocals.mp3')]
    other = tmp_path / 'song.wav'                                      # not one of them: put first
    assert PP.check_tracks(5, other)[0] == ('lead', other)
    assert len(PP.check_tracks(5, other)) == 5


def test_the_track_list_switches_arrangement_at_the_same_position(gui, tmp_path):
    lead, bass = tmp_path / '005_check_lead.mp3', tmp_path / '005_check_bass.mp3'
    write_mp3_named_wav(lead, np.zeros(16000))
    write_mp3_named_wav(bass, np.ones(16000) * 0.5)
    box = gui.panel.track_box
    assert str(box['state']) == 'disabled'
    gui.play_row({'n': 5, 'title': 'T', 'play': lead})
    assert list(box['values']) == ['lead', 'bass']
    assert box.get() == 'lead'
    assert str(box['state']) == 'readonly'

    gui.check_player.seek(1.25)
    box.current(1)
    gui.panel.on_track_selected()
    assert gui.check_player.path == bass
    assert gui.check_player.position() == pytest.approx(1.25)
    assert gui.play_scale.get() == pytest.approx(1.25)
    assert gui.check_player.active()                                   # it was playing: it goes on

    gui.toggle_pause()
    box.current(0)
    gui.panel.on_track_selected()
    assert gui.check_player.path == lead
    assert not gui.check_player.active()                               # it was paused: it stays paused
    gui.toggle_pause()
    assert gui.check_player.active()

    gui.stop_check_player()
    assert list(box['values']) == []
    assert box.get() == ''
    assert str(box['state']) == 'disabled'
    gui.panel.on_track_selected()                                      # nothing loaded: a no-op
    assert gui.check_player.path is None


def test_the_volume_scales_start_at_their_defaults_and_act_at_once(gui):
    rec, part = gui.panel.volume_scales['recording_volume'], gui.panel.volume_scales['part_volume']
    assert (rec.get(), part.get()) == (70, 100)
    assert (float(str(rec['from'])), float(str(rec['to']))) == (0, 100)
    rec.set(20)                                                        # runs the scale's command
    part.set(40)
    assert gui.check_player.recording_gain == pytest.approx(0.2)
    assert gui.check_player.part_gain == pytest.approx(0.4)


def test_the_volumes_are_saved_and_restored(gui):
    from sjjgui import playerpanel as PP
    gui.root.deiconify()                                               # key and button events need a mapped window
    gui.root.update()
    for key, value, event in (('recording_volume', 30, '<ButtonRelease-1>'), ('part_volume', 80, '<ButtonRelease-3>')):
        scale = gui.panel.volume_scales[key]
        scale.set(value)
        scale.event_generate(event)
    assert (g.Settings().get('recording_volume'), g.Settings().get('part_volume')) == (30, 80)

    panel = PP.PlayerPanel(gui.root, gui.root.after, gui.log, g.Settings())
    assert panel.volume_scales['recording_volume'].get() == 30
    assert panel.check_player.recording_gain == pytest.approx(0.3)
    assert panel.check_player.part_gain == pytest.approx(0.8)

    bad = g.Settings()
    bad.set('recording_volume', 'loud')
    bad.set('part_volume', 999)
    panel = PP.PlayerPanel(gui.root, gui.root.after, gui.log, bad)
    assert panel.check_player.recording_gain == pytest.approx(0.7)
    assert panel.check_player.part_gain == pytest.approx(1.0)


def test_switching_the_track_keeps_the_recording_and_both_volumes(gui, tmp_path):
    lead = write_mp3_named_wav(tmp_path / '005_check_lead.mp3', np.zeros(8000))
    write_mp3_named_wav(tmp_path / '005_check_vocals.mp3', np.zeros(8000))
    write_mp3_named_wav(tmp_path / '005_check_recording.mp3', np.full(8000, 0.5))
    gui.play_row({'n': 5, 'title': 'T', 'play': lead})
    assert list(gui.panel.track_box['values']) == ['lead', 'lyrics timing']      # the recording is no track
    assert gui.check_player.recording is not None
    gui.panel.volume_scales['recording_volume'].set(40)
    gui.panel.volume_scales['part_volume'].set(80)
    gui.panel.track_box.current(1)
    gui.panel.on_track_selected()
    assert gui.check_player.recording is not None
    assert gui.check_player.recording_gain == pytest.approx(0.4)
    assert gui.check_player.part_gain == pytest.approx(0.8)
    gui.stop_check_player()
    assert gui.check_player.recording_gain == pytest.approx(0.4)


def test_a_song_without_a_recording_file_plays_the_track_alone(gui, tmp_path):
    lead = write_mp3_named_wav(tmp_path / '005_check_lead.mp3', np.zeros(8000))
    gui.play_row({'n': 5, 'title': 'T', 'play': lead})
    assert gui.check_player.path == lead
    assert gui.check_player.recording is None


def test_a_track_that_cannot_be_loaded_stops_the_player(gui, tmp_path):
    lead = write_mp3_named_wav(tmp_path / '005_check_lead.mp3', np.zeros(8000))
    gui.play_row({'n': 5, 'title': 'T', 'play': lead})
    gui.panel.tracks.append(('broken', tmp_path / 'nope.mp3'))
    gui.panel.track_box.configure(values=['lead', 'broken'])
    gui.panel.track_box.current(1)
    gui.panel.on_track_selected()
    assert gui.check_player.path is None
    assert gui.play_info['text'] == g.App.PLAY_HINT


def test_a_row_without_a_playable_file_is_logged_not_crashed(gui, tmp_path):
    gui.play_row({'n': 9, 'title': 'Missing', 'play': tmp_path / 'nope.wav'})
    assert gui.check_player.path is None
    assert str(gui.play_scale['state']) == 'disabled'                  # never got enabled


def test_scrubbing_the_slider_seeks_only_while_dragging(gui, tmp_path):
    song = tmp_path / 'song.wav'
    write_wav(song, np.zeros(8000), sr=8000)
    gui.play_row({'n': 1, 'title': '', 'play': song})

    gui.scrubbing = False
    gui.on_scale('0.5')
    assert gui.check_player.position() == 0.0                         # ignored: not dragging

    gui.scrubbing = True
    gui.on_scale('0.5')
    assert gui.check_player.position() == pytest.approx(0.5)

    gui.play_scale.set(0.75)
    gui.on_scale_release(None)
    assert not gui.scrubbing
    assert gui.check_player.position() == pytest.approx(0.75)


def test_player_tick_is_a_no_op_with_nothing_loaded(gui):
    gui.player_tick()
    assert gui.play_time['text'] == '00:00 / 00:00'


def test_player_tick_does_not_move_the_slider_while_scrubbing(gui, tmp_path):
    song = tmp_path / 'song.wav'
    write_wav(song, np.zeros(8000), sr=8000)
    gui.play_row({'n': 1, 'title': '', 'play': song})
    gui.scrubbing = True
    gui.play_scale.set(0.3)
    gui.player_tick()
    assert gui.play_scale.get() == pytest.approx(0.3)                  # left alone, not reset to the real position


def test_player_tick_detects_a_natural_finish_but_not_a_pause(gui, tmp_path):
    song = tmp_path / 'song.wav'
    write_wav(song, np.zeros(8000), sr=8000)
    gui.play_row({'n': 1, 'title': '', 'play': song})
    gui.player_tick()
    assert gui.player_seen_active

    gui.toggle_pause()                                                 # a user pause: the tick must not reset it
    gui.player_tick()
    assert gui.check_player.path is not None

    gui.toggle_pause()                                                 # resume, then let it end by itself
    gui.check_player.stream.active = False
    gui.player_tick()
    assert gui.check_player.path is None                               # the panel went back to the disabled state


def test_switching_language_stops_the_player_but_reselecting_it_does_not(gui, tmp_path):
    song = tmp_path / 'song.wav'
    write_wav(song, np.zeros(8000), sr=8000)
    gui.play_row({'n': 1, 'title': '', 'play': song})
    gui.last_lang = 'H'
    gui.lang.set('H')
    gui.language_chosen()
    assert gui.check_player.path is not None                           # same language: left alone

    gui.lang.set('E')
    gui.language_chosen()
    assert gui.check_player.path is None                               # switched language: reset


class SyncThread:
    """Stands in for threading.Thread: start() runs the target at once (the result still comes back through
    root.after, so the test calls root.update())."""

    def __init__(self, target, daemon=None):
        self.target = target

    def start(self):
        self.target()


class FakeTapWindow:
    """Records how the GUI opened the tap window; back() closes it like the real one (unless told to refuse)."""

    def __init__(self, parent, settings, loaded, title, start_pos, clear, on_close, guard=None):
        self.args = (loaded, title, start_pos, clear)
        self.guard = guard
        self.n, self.taps, self.on_close = loaded.n, loaded.taps, on_close
        self.refuse = False

    def back(self):
        if self.refuse:
            return False
        self.on_close(False)
        return True


@pytest.fixture
def tap_gui(tmp_path, monkeypatch):
    # not withdrawn like `gui`: identify_region() of a hidden Treeview finds no cell to click
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(g.App, 'begin', lambda self: None)
    monkeypatch.setattr(g.sd, 'OutputStream', FakeStream)
    gui = g.App(root)
    gui.cfg = fake_project(tmp_path)
    gui.lang.set('H')
    gui.refresh_list()
    gui.logged = []
    monkeypatch.setattr(gui, 'log', gui.logged.append)
    monkeypatch.setattr(g.threading, 'Thread', SyncThread)
    monkeypatch.setattr(g.tap_marker, 'TapWindow', FakeTapWindow)
    loaded = type('Loaded', (), {'n': 1, 'taps': type('T', (), {'times': [1.0, 2.0]})()})()
    calls = {'load': [], 'choose': []}

    def load_song(cfg, lang, n):
        calls['load'].append((lang, n))
        return loaded

    monkeypatch.setattr(g.tap_marker, 'load_song', load_song)
    monkeypatch.setattr(g.tap_marker, 'choose_start', lambda parent, n, taps: (calls['choose'].append(n),
                                                                                ('open', 3.5, True))[1])
    gui.tap_calls, gui.loaded = calls, loaded
    store = tmp_path / 'tap_calibration.json'
    g.outputdev.put(store, 'MME: Speakers', {'offset_ms': 40.0, 'se_ms': 2.0, 'date': '2026-11-08T12:00:00'})
    gui.guard = g.tap_calibration.OutputGuard(store, gui.settings, key_fn=lambda: gui.output_key)
    gui.output_key = 'MME: Speakers'
    yield gui
    root.destroy()


def click_cell(app, iid, col):
    """A click (or motion) event on the cell `iid`/`col`. The Treeview's own identify_* answers need the window
    to be mapped and laid out by the window manager, which is timing-dependent under WSLg (the mutation runs),
    so they are replaced by a fixed layout: display column k spans x in [100 (k-1), 100 k), and each row asked
    for gets its own y. The code under test still turns '#k' into the column name itself."""
    tree = app.tree
    rows = tree.__dict__.setdefault('_test_rows', {})
    if not rows:
        tree.identify_region = lambda x, y: 'cell' if y in rows.values() else 'nothing'
        tree.identify_column = lambda x: f'#{x // 100 + 1}'
        tree.identify_row = lambda y: next((i for i, v in rows.items() if v == y), '')
    y = rows.setdefault(iid, 10 + 20 * len(rows))
    return type('Ev', (), {'x': 100 * app.cols.index(col) + 50, 'y': y})()


def test_clicking_the_tap_file_cell_opens_the_tap_window(tap_gui):
    ev = click_cell(tap_gui, '1', 'taps')
    tap_gui.on_tree_motion(ev)
    assert str(tap_gui.tree['cursor']) == 'hand2'                    # the Tap File mark looks clickable
    tap_gui.on_tree_click(ev)
    assert tap_gui.busy
    assert tap_gui.tap_loading == 1                # loading: no job can start meanwhile
    tap_gui.root.update()
    tap_gui.pump_log()
    assert not tap_gui.busy
    assert tap_gui.tap_loading is None
    assert tap_gui.tap_calls == {'load': [('H', 1)], 'choose': [1]}
    win = tap_gui.tap_window
    assert win.args == (tap_gui.loaded, 'First', 3.5, True)
    assert win.guard is tap_gui.guard
    assert 'Loading song 1 for tapping ...' in tap_gui.logged

    tap_gui.on_tree_click(ev)                                       # a second window is not opened
    assert tap_gui.tap_calls['load'] == [('H', 1)]

    refreshed = []
    tap_gui.refresh_list = lambda: refreshed.append(True)
    win.on_close(True)
    assert tap_gui.tap_window is None
    assert refreshed == [True]
    assert tap_gui.logged[-1] == 'Song 1: tap file saved (2 taps).'
    tap_gui.tap_window = win
    win.on_close(False)
    assert tap_gui.logged[-1] == 'Song 1: closed without saving.'


def test_the_tap_window_is_not_opened_while_busy_or_loading(tap_gui):
    ev = click_cell(tap_gui, '1', 'taps')
    tap_gui.busy = True
    tap_gui.on_tree_click(ev)
    assert tap_gui.logged == ['A job is running; tap after it finished.']
    assert not tap_gui.tap_calls['load']
    tap_gui.busy = False
    tap_gui.tap_loading = 2
    tap_gui.on_tree_click(ev)
    assert not tap_gui.tap_calls['load']


def test_a_load_error_is_shown_and_cancel_opens_nothing(tap_gui, monkeypatch):
    errors = []
    monkeypatch.setattr(g.messagebox, 'showerror', lambda title, text: errors.append((title, text)))

    def broken(cfg, lang, n):
        raise FileNotFoundError('sjjm_H_001.mp3 is missing')

    monkeypatch.setattr(g.tap_marker, 'load_song', broken)
    ev = click_cell(tap_gui, '1', 'taps')
    tap_gui.on_tree_click(ev)
    tap_gui.root.update()
    tap_gui.pump_log()
    assert errors
    assert 'sjjm_H_001.mp3 is missing' in errors[0][1]
    assert tap_gui.tap_window is None
    assert not tap_gui.busy
    assert tap_gui.tap_loading is None

    monkeypatch.setattr(g.tap_marker, 'load_song', lambda cfg, lang, n: tap_gui.loaded)
    monkeypatch.setattr(g.tap_marker, 'choose_start', lambda parent, n, taps: None)
    tap_gui.open_tap_window(tap_gui.rows[0])                       # the fake project's tree was emptied by set_busy
    tap_gui.root.update()
    tap_gui.pump_log()
    assert tap_gui.tap_window is None
    assert tap_gui.logged[-1] == 'Song 1: not opened.'


def test_closing_the_main_window_closes_the_tap_window_first(tap_gui, monkeypatch):
    tap_gui.on_tree_click(click_cell(tap_gui, '1', 'taps'))
    tap_gui.root.update()
    tap_gui.pump_log()
    win = tap_gui.tap_window
    destroyed = []
    monkeypatch.setattr(tap_gui.root, 'destroy', lambda: destroyed.append(True))
    monkeypatch.setattr(g, 'save_window', lambda *a: None)
    win.refuse = True                                               # "Discard the changes?" -> Cancel
    tap_gui.on_close()
    assert tap_gui.tap_window is win
    assert not destroyed
    win.refuse = False
    tap_gui.on_close()
    assert tap_gui.tap_window is None
    assert destroyed == [True]


class FakeCalWindow:
    """Stands in for tap_calibration.CalibrationWindow; back() cancels like the real one (unless told to refuse)."""
    made = []

    def __init__(self, parent, settings, pieces, key, store, on_close, key_fn=None):
        self.output_key, self.store, self.on_close, self.refuse = key, store, on_close, False
        self.result = {'offset_ms': 47.25, 'se_ms': 2.0}
        FakeCalWindow.made.append(self)

    def back(self):
        if self.refuse:
            return False
        self.on_close(False)
        return True


@pytest.fixture
def cal_gui(tap_gui, monkeypatch):
    FakeCalWindow.made = []
    monkeypatch.setattr(g.tap_calibration, 'CalibrationWindow', FakeCalWindow)
    monkeypatch.setattr(g.tap_calibration, 'load_material', lambda folder: ['piece'])
    tap_gui.output_key = 'MME: Headset'                                 # no calibration stored for it
    return tap_gui


def test_an_uncalibrated_output_is_calibrated_before_tapping(cal_gui):
    gui = cal_gui
    gui.on_tree_click(click_cell(gui, '1', 'taps'))
    assert gui.calibrating
    assert gui.busy
    assert not gui.tap_calls['load']
    assert gui.guard.loading
    assert gui.logged[:2] == ['The audio output "MME: Headset" has no tap calibration yet: calibrate it first.',
                              'Loading the tap calibration ...']
    gui.root.update()
    gui.pump_log()
    win = FakeCalWindow.made[0]
    assert win.output_key == 'MME: Headset'
    assert gui.guard.window is win
    gui.open_tap_window(gui.rows[0])                                    # ignored while calibrating
    gui.calibrate()
    gui.show_calibrations()
    assert len(FakeCalWindow.made) == 1
    assert not gui.tap_calls['load']
    win.back()
    assert not gui.calibrating
    assert not gui.busy
    assert gui.logged[-1] == 'Tap calibration cancelled.'
    assert gui.tap_window is None
    assert gui.guard.window is None

    gui.open_tap_window(gui.rows[0])
    gui.root.update()
    gui.pump_log()
    win = FakeCalWindow.made[1]
    g.outputdev.put(win.store, 'MME: Headset', {'offset_ms': 47.25})
    win.on_close(True)
    assert 'Tap calibration saved for "MME: Headset": +47.2 ms (SE 2.0 ms).' in gui.logged
    gui.root.update()
    gui.pump_log()
    assert gui.tap_calls['load'] == [('H', 1)]
    assert gui.tap_window is not None


def test_a_calibration_that_cannot_be_loaded_is_logged(cal_gui, monkeypatch):
    gui = cal_gui
    monkeypatch.setattr(g.tap_marker, 'ask_buttons', lambda *a: 'OK')

    def broken(folder):
        raise FileNotFoundError('calibration.json')
    monkeypatch.setattr(g.tap_calibration, 'load_material', broken)
    gui.calibrate()
    gui.root.update()
    gui.pump_log()
    assert gui.logged[-1] == 'The tap calibration cannot be loaded: calibration.json'
    assert not gui.busy


def test_the_calibration_button_lists_and_calibrates(cal_gui, monkeypatch):
    gui = cal_gui
    shown = []
    monkeypatch.setattr(g.tap_calibration, 'CalibrationsDialog',
                        lambda parent, store, key, on_calibrate: shown.append((store, key, on_calibrate)))
    assert str(gui.btn_calib['state']) == 'normal'
    gui.btn_calib.invoke()
    assert shown == [(gui.guard.store, 'MME: Headset', gui.calibrate)]
    gui.set_busy(True)
    assert str(gui.btn_calib['state']) == 'disabled'
    gui.show_calibrations()                                             # busy: nothing
    assert len(shown) == 1


def test_closing_the_main_window_cancels_the_calibration_first(cal_gui, monkeypatch):
    gui = cal_gui
    gui.calibrate()
    gui.root.update()
    gui.pump_log()
    win = FakeCalWindow.made[0]
    destroyed = []
    monkeypatch.setattr(gui.root, 'destroy', lambda: destroyed.append(True))
    monkeypatch.setattr(g, 'save_window', lambda *a: None)
    win.refuse = True
    gui.on_close()
    assert not destroyed
    assert gui.guard.window is win
    win.refuse = False
    gui.on_close()
    assert destroyed == [True]
    assert gui.guard.window is None


def _write_tap(folder, n, text):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f'sjjm_H_{n:03d}_marks.txt').write_text(text, encoding='utf-8')


def test_export_and_import_of_the_tap_files_round_trip(tmp_path):
    cfg = {'data_dir': str(tmp_path / 'data'), 'recordings': {'dir': 'mp3', 'language': 'H'}}
    marks = g.marks_dir(cfg)
    assert g.export_taps(cfg, tmp_path / 'none.zip') == 0
    assert not (tmp_path / 'none.zip').exists()
    _write_tap(marks, 1, 'one')
    _write_tap(marks, 12, 'twelve')
    (marks / 'sjjm_E_001_marks.txt').write_text('other language', encoding='utf-8')
    (marks / 'sjjm_H_001.mp3').write_bytes(b'mp3')
    out = tmp_path / 'taps.zip'
    assert g.export_taps(cfg, out) == 2
    with zipfile.ZipFile(out) as z:
        assert sorted(z.namelist()) == ['sjjm_H_001_marks.txt', 'sjjm_H_012_marks.txt']   # in the root
    assert not out.with_name('taps.zip.part').exists()
    with zipfile.ZipFile(tmp_path / 'in.zip', 'w') as z:
        z.writestr('sjjm_H_001_marks.txt', 'one')                     # unchanged
        z.writestr('sjjm_H_012_marks.txt', 'new twelve')              # changed
        z.writestr('sjjm_H_020_marks.txt', 'twenty')                  # new
        z.writestr('sub/sjjm_H_030_marks.txt', 'not in the root')
        z.writestr('readme.txt', 'ignored')
    taps = g.zip_taps(cfg, tmp_path / 'in.zip')
    assert sorted(taps) == ['sjjm_H_001_marks.txt', 'sjjm_H_012_marks.txt', 'sjjm_H_020_marks.txt']
    assert g.import_plan(cfg, taps) == (['sjjm_H_001_marks.txt', 'sjjm_H_012_marks.txt'], ['sjjm_H_012_marks.txt'])
    g.import_taps(cfg, taps)
    assert (marks / 'sjjm_H_012_marks.txt').read_text(encoding='utf-8') == 'new twelve'
    assert (marks / 'sjjm_H_020_marks.txt').read_text(encoding='utf-8') == 'twenty'
    assert not (marks / 'sjjm_H_030_marks.txt').exists()


def test_tap_zip_buttons_are_disabled_while_a_job_runs(gui):
    gui.set_busy(True)
    assert str(gui.btn_export['state']) == str(gui.btn_import['state']) == 'disabled'
    gui.set_busy(False)
    assert str(gui.btn_export['state']) == str(gui.btn_import['state']) == 'normal'


def test_export_button(gui, tmp_path, monkeypatch):
    logs, infos, errors = [], [], []
    monkeypatch.setattr(gui, 'log', logs.append)
    monkeypatch.setattr(g.messagebox, 'showinfo', lambda title, text, parent=None: infos.append(text))
    monkeypatch.setattr(g.messagebox, 'showerror', lambda title, text, parent=None: errors.append(text))
    out = tmp_path / 'out.zip'
    monkeypatch.setattr(g.filedialog, 'asksaveasfilename', lambda **kw: '')
    gui.export_tap_zip()                                              # cancelled
    assert not out.exists()
    assert not logs
    assert not infos
    monkeypatch.setattr(g.filedialog, 'asksaveasfilename', lambda **kw: str(out))
    gui.export_tap_zip()                                              # nothing to export
    assert 'no tap files' in infos[-1]
    assert not out.exists()
    _write_tap(g.marks_dir(gui.cfg), 3, 'three')
    gui.export_tap_zip()
    assert out.exists()
    assert logs[-1] == f'1 tap files exported to {out}'
    monkeypatch.setattr(g.filedialog, 'asksaveasfilename', lambda **kw: str(tmp_path / 'missing' / 'x.zip'))
    gui.export_tap_zip()
    assert 'cannot be written' in errors[-1]


def test_import_button_asks_how_many_files_get_overwritten(gui, tmp_path, monkeypatch):
    logs, infos, errors, asked = [], [], [], []
    answer = [False]
    monkeypatch.setattr(gui, 'log', logs.append)
    monkeypatch.setattr(gui, 'refresh_list', lambda: logs.append('refreshed'))
    monkeypatch.setattr(g.messagebox, 'showinfo', lambda title, text, parent=None: infos.append(text))
    monkeypatch.setattr(g.messagebox, 'showerror', lambda title, text, parent=None: errors.append(text))
    monkeypatch.setattr(g.messagebox, 'askyesno', lambda title, text, parent=None: (asked.append(text), answer[0])[1])
    marks = g.marks_dir(gui.cfg)
    _write_tap(marks, 1, 'old')
    src = tmp_path / 'in.zip'
    monkeypatch.setattr(g.filedialog, 'askopenfilename', lambda **kw: '')
    gui.import_tap_zip()                                              # cancelled
    monkeypatch.setattr(g.filedialog, 'askopenfilename', lambda **kw: str(src))
    src.write_bytes(b'not a zip')
    gui.import_tap_zip()
    assert 'cannot be read' in errors[-1]
    with zipfile.ZipFile(src, 'w') as z:
        z.writestr('readme.txt', 'x')
    gui.import_tap_zip()
    assert 'no tap files' in infos[-1]
    assert not asked
    with zipfile.ZipFile(src, 'w') as z:
        z.writestr('sjjm_H_001_marks.txt', 'new')
        z.writestr('sjjm_H_002_marks.txt', 'two')
    gui.import_tap_zip()                                              # answered No: nothing written
    assert '2 tap files' in asked[-1]
    assert '1 existing tap files will be overwritten' in asked[-1]
    assert (marks / 'sjjm_H_001_marks.txt').read_text(encoding='utf-8') == 'old'
    answer[0] = True
    gui.import_tap_zip()
    assert (marks / 'sjjm_H_001_marks.txt').read_text(encoding='utf-8') == 'new'
    assert (marks / 'sjjm_H_002_marks.txt').read_text(encoding='utf-8') == 'two'
    assert logs[-2].startswith('2 tap files imported')
    assert logs[-1] == 'refreshed'
    monkeypatch.setattr(g, 'import_taps', lambda cfg, taps: (_ for _ in ()).throw(OSError('disk full')))
    gui.import_tap_zip()
    assert 'disk full' in errors[-1]


def test_the_list_is_not_rebuilt_while_a_tap_or_calibration_window_is_open(tap_gui, monkeypatch):
    # reading all songs takes ~100 ms of the Tk loop and would stop the scrolling spectrogram of the tap window
    reads = []
    monkeypatch.setattr(g, 'song_rows', lambda cfg, lang, pkgs: reads.append(lang) or [])
    tap_gui.tap_window = object()
    tap_gui.refresh_list()
    tap_gui.tap_window, tap_gui.calibrating = None, True
    tap_gui.refresh_list()
    assert reads == []
    tap_gui.calibrating = False
    tap_gui.refresh_list()                                       # the window closed: refreshed again
    assert reads == ['H']


def test_auto_refresh_does_no_file_checks_while_a_tap_or_calibration_window_is_open(tap_gui, monkeypatch):
    # resources_ready() looks at 164 files (5-12 ms of the Tk loop every 5 s): the tap window's picture would stutter
    checks, refreshed = [], []
    monkeypatch.setattr(g, 'resources_ready', lambda cfg, lang: checks.append(lang) or True)
    monkeypatch.setattr(tap_gui.root, 'after', lambda *a, **k: None)
    monkeypatch.setattr(tap_gui, 'refresh_list', lambda: refreshed.append(True))
    tap_gui.busy = True
    tap_gui.tap_window = object()
    tap_gui.auto_refresh()
    tap_gui.tap_window, tap_gui.calibrating = None, True
    tap_gui.auto_refresh()
    assert checks == []
    assert refreshed == []
    tap_gui.calibrating = False
    tap_gui.auto_refresh()                                       # a job running and no window: refreshed as before
    assert checks == ['H']
    assert refreshed == [True]


def test_call_in_ui_from_a_thread_runs_on_the_next_pump_after_the_log_lines(gui):
    import threading
    order = []
    gui.console.configure(state='normal')
    gui.console.delete('1.0', 'end')
    gui.console.configure(state='disabled')

    def work():
        gui.log('job output')
        gui.call_in_ui(lambda: order.append(gui.console.get('1.0', 'end').strip()))

    t = threading.Thread(target=work)
    t.start()
    t.join()
    assert order == []                      # nothing runs outside the Tk thread
    gui.pump_log()
    assert order == ['job output']          # the log line was drained first


def test_start_without_a_platform_runs_nothing(monkeypatch):
    shown = []
    monkeypatch.setattr(g.messagebox, 'showinfo', lambda *a, **k: shown.append(a))

    class FakeApp:
        lang = type('V', (), {'get': staticmethod(lambda: 'H')})()

        def platforms(self):
            return []

        def selected(self):
            return {1}

        def run_jobs(self, jobs, done):
            raise AssertionError('must not start')

    g.App.start(FakeApp())
    assert shown == [('No platform', 'Tick PC and/or Mac at "Package for" before starting.')]


def test_short_scale_checkbox_state_settings_start_and_busy(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    fake_project(tmp_path)
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(g.App, 'begin', lambda self: None)
    app = g.App(root)
    try:
        assert app.short_scale_var.get() is False                      # off by default
        app.short_scale_var.set(True)
        app.short_scale_changed()
        assert app.settings.get('bass_short_scale') is True
        captured = []
        monkeypatch.setattr(app, 'run_jobs', lambda jobs, done: captured.extend(jobs))
        monkeypatch.setattr(app, 'selected', lambda: {1})
        app.start()
        assert '--bass-short-scale' in [str(a) for a in captured[0][1]]
        app.short_scale_var.set(False)
        app.short_scale_changed()
        assert app.settings.get('bass_short_scale') is False
        captured.clear()
        app.start()
        assert '--bass-short-scale' not in [str(a) for a in captured[0][1]]
        app.set_busy(True)
        assert app.btn_short_scale.instate(['disabled'])
        app.set_busy(False)
        assert not app.btn_short_scale.instate(['disabled'])
    finally:
        root.destroy()


def test_short_scale_label_and_its_info_icon(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    fake_project(tmp_path)
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(g.App, 'begin', lambda self: None)
    app = g.App(root)
    try:
        assert app.btn_short_scale.cget('text') == 'Short-scale bass'          # only the name next to the checkbox
        assert app.short_scale_info.cget('text') == 'ⓘ'
        for part in ('four frets', '1-2-4', '19th fret', 'regenerates'):     # where it matters in the generation
            assert part in g.SHORT_SCALE_INFO
        root.update()
        app.schedule_info_tip()                                               # hover: a delayed tooltip
        assert app._info_tip_job is not None
        assert app._info_tip is None
        app.show_info_tip()
        assert app._info_tip.winfo_exists()
        app.hide_info_tip()
        assert app._info_tip is None
        assert app._info_tip_job is None
        app.schedule_info_tip()
        app.hide_info_tip()                                                   # leaving before the delay cancels it
        assert app._info_tip_job is None
        for ev in (g.CLICK_EVENT, '<Return>', '<space>', '<F1>'):              # the popup: click, Enter, Space, F1
            assert app.short_scale_info.bind(ev)
        app.short_scale_info.event_generate(g.CLICK_EVENT, x=2, y=2)
        popup = app._info_popup
        assert popup.winfo_exists()
        assert popup.title() == 'Short-scale bass'
        texts = [w.cget('text') for w in popup.winfo_children()]
        assert g.SHORT_SCALE_INFO in texts
        assert 'Close' in texts
        app.show_short_scale_info()                                           # a second one replaces the first
        assert not popup.winfo_exists()
        assert app._info_popup.winfo_exists()
        app.close_info_popup()
        assert app._info_popup is None
        app.close_info_popup()                                                # closing twice is harmless
    finally:
        root.destroy()


def test_demucs_requirement_finder_and_texts(tmp_path, monkeypatch):
    import beat_tightness
    py = tmp_path / 'python.exe'
    py.write_text('')
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout='4.0.1', stderr='')
    monkeypatch.setattr(subprocess, 'run', run)
    assert g.find_demucs(str(py)) == (str(py), (4, 0, 1))
    assert calls[0][:2] == [str(py), '-c']
    assert 'demucs' in calls[0][2]
    monkeypatch.setattr(subprocess, 'run', lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stdout='', stderr='x'))
    assert g.find_demucs(str(py))[0] is None or g.find_demucs(str(py))[0] != str(py)

    def boom(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 1)
    monkeypatch.setattr(subprocess, 'run', boom)
    assert g.find_demucs(str(py))[0] != str(py)

    req = next(r for r in g.requirements() if r.key == 'demucs')
    assert not req.required
    assert req.group == 'demucs'
    req.path = None
    assert req.status_text().endswith("optional, for the recording's bass arrangements")
    assert all(line in req.info for line in beat_tightness.VENV_SETUP + beat_tightness.VENV_SETUP_CUDA)
    assert 'cu126' in req.info
    assert 'cu126' not in ' '.join(beat_tightness.VENV_SETUP)


def test_tool_env_passes_the_chosen_demucs_python(gui):
    _fake_finders(gui, {'demucs': 'D/python.exe'})
    gui.check_requirements()
    assert gui.tool_env()['SJJ_BEAT_PYTHON'] == 'D/python.exe'


def test_install_button_shows_only_while_something_installable_is_missing(gui, monkeypatch):
    monkeypatch.setattr(g, 'resources_ready', lambda cfg, lang: False)
    _fake_finders(gui, {'wwise': 'w', 'git': 'g.exe'})
    gui.check_requirements()
    assert gui.btn_install.winfo_manager() == 'pack'
    items = gui.installable()
    assert [(k, ticked) for k, _n, _d, ticked in items] == [('dotnet', True), ('jdk', False), ('android_sdk', False),
                                                              ('demucs', True)]
    assert items[0][1] == '.NET 10 SDK'
    assert items[0][2] == 'winget install Microsoft.DotNet.SDK.10 (from Microsoft) (about 250 MB)'
    _fake_finders(gui, {'wwise': 'w', 'git': 'g.exe', 'dotnet': 'd.exe', 'jdk': 'j',
                        'demucs': 'p.exe', 'android_sdk': 's'})
    gui.check_requirements()                                          # nothing installable is missing
    assert gui.installable() == []
    assert gui.btn_install.winfo_manager() == ''
    gui.set_busy(True)
    assert str(gui.btn_install['state']) == 'disabled'
    gui.set_busy(False)
    assert str(gui.btn_install['state']) == 'normal'


def test_install_dialog_runs_the_ticked_items_and_checks_again(gui, monkeypatch):
    _fake_finders(gui, {'wwise': 'w', 'git': 'g.exe', 'android_sdk': 's'})
    gui.check_requirements()
    shown = []
    monkeypatch.setattr(g, 'InstallDialog', lambda root, items, on_install: shown.append((items, on_install)))
    gui.install_missing()
    assert shown[0][0] == gui.installable()
    assert shown[0][1] == gui.run_install
    jobs, checked = [], []
    monkeypatch.setattr(gui.jobs, 'run_jobs', lambda j, done: jobs.append((j, done)))
    monkeypatch.setattr(gui, 'check_requirements', lambda: checked.append(1))
    gui.run_install(['dotnet', 'demucs'])
    assert jobs[0][0] == [('Install requirements', [g.HERE / 'install_requirements.py', 'dotnet', 'demucs'], False)]
    jobs[0][1](False)
    assert checked == [1]


def test_install_dialog_ticks_the_required_items_and_needs_one(gui):
    got = []
    items = [('dotnet', '.NET 10 SDK', 'winget ...', True), ('jdk', 'Java JDK 17', 'winget ...', False)]
    dlg = g.InstallDialog(gui.root, items, got.append)
    assert dlg.chosen() == ['dotnet']
    assert str(dlg.btn_install['state']) == 'normal'
    dlg.vars['dotnet'].set(False)
    dlg.update_button()
    assert str(dlg.btn_install['state']) == 'disabled'
    dlg.vars['jdk'].set(True)
    dlg.update_button()
    dlg.btn_install.invoke()
    assert got == [['jdk']]
    assert not dlg.winfo_exists()


from old_layout import use_old_layout as _use_old_layout  # noqa: E402


@pytest.fixture(autouse=True)
def _old_package_layout(monkeypatch):
    """These tests were written for the package layout before 2026-12-19 (tests/old_layout.py)."""
    _use_old_layout(monkeypatch)


def test_license_page_opens_the_shipped_page(tmp_path, monkeypatch):
    lic = tmp_path / 'LICENSE.md'
    lic.write_text('# License', encoding='utf-8')
    shipped = tmp_path / 'LICENSE.html'                               # a release zip ships the md2html page
    shipped.write_text('<h1>License</h1>', encoding='utf-8')
    monkeypatch.setattr(sjjgui.settings, 'LICENSE', lic)
    monkeypatch.setattr(sjjgui.settings.config, 'ROOT', tmp_path)
    assert sjjgui.settings.license_page() == shipped
    assert not (tmp_path / 'data' / 'LICENSE.html').exists()


def test_license_page_renders_the_markdown(tmp_path, monkeypatch):
    lic = tmp_path / 'LICENSE.md'
    lic.write_text('# License of sjj\n\n**PolyForm** terms', encoding='utf-8')
    monkeypatch.setattr(sjjgui.settings, 'LICENSE', lic)
    monkeypatch.setattr(sjjgui.settings.config, 'ROOT', tmp_path)
    page = sjjgui.settings.license_page()
    assert page == tmp_path / 'data' / 'LICENSE.html'
    text = page.read_text(encoding='utf-8')
    assert '<h1' in text
    assert '<strong>PolyForm</strong>' in text
    assert '**' not in text


def test_license_page_without_markdown_it_is_plain_text(tmp_path, monkeypatch):
    lic = tmp_path / 'LICENSE.md'
    lic.write_text('# A <b> & c', encoding='utf-8')
    monkeypatch.setattr(sjjgui.settings, 'LICENSE', lic)
    monkeypatch.setattr(sjjgui.settings.config, 'ROOT', tmp_path)
    monkeypatch.setitem(sys.modules, 'md2html', None)                 # import md2html raises ImportError
    text = sjjgui.settings.license_page().read_text(encoding='utf-8')
    assert '<pre' in text
    assert '# A &lt;b&gt; &amp; c' in text


def test_agreement_language_dropdown_switches_every_text(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('no display')
    monkeypatch.setattr(g.config, 'ROOT', tmp_path)
    monkeypatch.setattr(dialogs, 'place_window', lambda *a: None)
    monkeypatch.setattr(dialogs, 'save_window', lambda *a: None)
    monkeypatch.setattr(dialogs, 'default_language', lambda: 'de')
    for code in ('en', 'hu', 'de'):
        (tmp_path / ('LICENSE.md' if code == 'en' else f'LICENSE.{code}.md')).write_text(code, encoding='utf-8')
    monkeypatch.setattr(sjjgui.settings, 'LICENSE', tmp_path / 'LICENSE.md')
    opened = []
    monkeypatch.setattr(g.webbrowser, 'open', opened.append)
    seen = {}
    try:
        def drive():
            dlg = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
            try:
                combo = next(w for w in _all_widgets(dlg) if isinstance(w, g.ttk.Combobox))
                link = next(w for w in _all_widgets(dlg) if isinstance(w, g.ttk.Label) and 'LICENSE' in w['text'])
                seen['start'] = (combo.get(), dlg.title(), _find_button(dlg, 'Ablehnen') is not None)
                combo.set('Magyar')
                combo.event_generate('<<ComboboxSelected>>')
                dlg.update()
                seen['hu'] = (dlg.title(), link['text'], dlg.text.get('1.0', '1.40'), _find_button(dlg, 'Elutasítom') is not None,
                              _find_button(dlg, 'Elfogadom, tovább') is not None)
                link.event_generate('<Button-1>')
                combo.set('English')
                combo.event_generate('<<ComboboxSelected>>')
                dlg.update()
                seen['en'] = (dlg.title(), link['text'], dlg.text.get('1.0', '1.24'))
                link.event_generate('<Button-1>')
                _find_button(dlg, 'Decline').invoke()
            except Exception as exc:                                   # never leave the modal dialog open
                seen['error'] = repr(exc)
            finally:
                dlg.destroy()
        root.after(50, drive)
        assert g.agreement_dialog(root, g.Settings()) is False
    finally:
        root.destroy()
    assert 'error' not in seen, seen
    assert seen['start'] == ('Deutsch', 'Vereinbarung zur persönlichen Nutzung', True)
    assert seen['hu'][0] == 'Személyes felhasználási megállapodás'
    assert 'LICENSE.hu.md' in seen['hu'][1]
    assert seen['hu'][2] == 'SZEMÉLYES FELHASZNÁLÁSI MEGÁLLAPODÁS'[:39]
    assert seen['hu'][3]
    assert seen['hu'][4]
    assert seen['en'] == ('Personal use agreement', 'Read the full license (LICENSE.md)', 'PERSONAL USE AGREEMENT')
    names = [Path(u[len('file:///'):]).name if u.startswith('file:///') else u for u in opened]
    assert [Path(n).name for n in names] == ['LICENSE.hu.html', 'LICENSE.html']


def _all_widgets(widget):
    for child in widget.winfo_children():
        yield child
        yield from _all_widgets(child)


def test_license_page_of_a_translation(tmp_path, monkeypatch):
    (tmp_path / 'LICENSE.md').write_text('# License', encoding='utf-8')
    (tmp_path / 'LICENSE.hu.md').write_text('# Licenc **magyarul**', encoding='utf-8')
    monkeypatch.setattr(sjjgui.settings, 'LICENSE', tmp_path / 'LICENSE.md')
    monkeypatch.setattr(sjjgui.settings.config, 'ROOT', tmp_path)
    page = sjjgui.settings.license_page('hu')
    assert page == tmp_path / 'data' / 'LICENSE.hu.html'
    assert '<strong>magyarul</strong>' in page.read_text(encoding='utf-8')
    (tmp_path / 'LICENSE.de.html').write_text('x', encoding='utf-8')          # a shipped page wins
    (tmp_path / 'LICENSE.de.md').write_text('y', encoding='utf-8')
    assert sjjgui.settings.license_page('de') == tmp_path / 'LICENSE.de.html'


def test_default_language_follows_windows(monkeypatch):
    import types
    import sjjgui.agreement_texts as AT
    monkeypatch.setattr(AT.sys, 'platform', 'win32')
    for lang_id, expected in ((0x040E, 'hu'), (0x0407, 'de'), (0x0C07, 'de'), (0x0409, 'en'), (0x041D, 'en')):
        kernel = types.SimpleNamespace(GetUserDefaultUILanguage=lambda lang_id=lang_id: lang_id)
        monkeypatch.setattr(AT.ctypes if hasattr(AT, 'ctypes') else __import__('ctypes'), 'windll',
                            types.SimpleNamespace(kernel32=kernel), raising=False)
        assert AT.default_language() == expected, hex(lang_id)
    monkeypatch.setattr(AT.sys, 'platform', 'linux')
    monkeypatch.setattr(AT.locale, 'getlocale', lambda: ('hu_HU', 'UTF-8'))
    assert AT.default_language() == 'hu'
    monkeypatch.setattr(AT.locale, 'getlocale', lambda: ('German_Germany', '1252'))
    assert AT.default_language() == 'de'
    monkeypatch.setattr(AT.locale, 'getlocale', lambda: (None, None))
    assert AT.default_language() == 'en'


def test_agreement_texts_have_the_same_keys_and_points():
    import sjjgui.agreement_texts as AT
    assert set(AT.TEXTS) == set(AT.LANGUAGES)
    for code, t in AT.TEXTS.items():
        assert set(t) == set(AT.TEXTS['en']), code
        for n in range(1, 6):                                          # the five numbered points
            assert f'\n{n}. ' in t['text'], (code, n)
        assert 'PolyForm Noncommercial License 1.0.0' in t['text']
        assert 'jw.org' in t['text']
