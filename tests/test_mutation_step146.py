"""Mutation step 146: sjj_gui java_release_version / find_jdk / find_android_sdk / resources_ready /
package_popup_text / App.start (exact arguments, boundaries and untaken branches)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sjj_gui as g  # noqa: E402
import sjjgui.requirements  # noqa: E402
from conftest import write_web_text  # noqa: E402
from test_sjj_gui import fake_project, make_jdk, make_sdk  # noqa: E402


def _no_jdk_env(monkeypatch):
    monkeypatch.delenv('JAVA_HOME', raising=False)
    monkeypatch.setattr(g.shutil, 'which', lambda name: None)
    monkeypatch.setattr(sjjgui.requirements, 'JDK_ROOTS', ())


def test_java_release_version_reads_utf8_and_tolerates_bad_bytes(tmp_path, monkeypatch):
    home = make_jdk(tmp_path / 'j', '17.0.1')
    (Path(home) / 'release').write_bytes(b'IMPLEMENTOR="\xff\xfe"\nJAVA_VERSION="17.0.1"\n')
    assert g.java_release_version(home) == (17, 0, 1)             # undecodable bytes are replaced, not raised
    seen = {}
    real = Path.read_text

    def spy(self, *a, **k):
        seen.update(k)
        return real(self, *a, **k)

    monkeypatch.setattr(Path, 'read_text', spy)
    g.java_release_version(home)
    assert seen == {'encoding': 'utf-8', 'errors': 'replace'}


def test_find_jdk_asks_for_java_and_keeps_user_and_env_candidates(tmp_path, monkeypatch):
    _no_jdk_env(monkeypatch)
    asked = []
    home = make_jdk(tmp_path / 'onpath', '17.0.12')
    monkeypatch.setattr(g.shutil, 'which',
                        lambda name: (asked.append(name), str(Path(home) / 'bin' / 'java.exe'))[1]
                        if name == 'java' else None)
    assert g.find_jdk() == (str(Path(home).resolve()), (17, 0, 12))
    assert asked == ['java']
    # JDK_ROOTS candidates are appended to (not replacing) JAVA_HOME / user folder
    _no_jdk_env(monkeypatch)
    root = tmp_path / 'root'
    make_jdk(root / 'jdk-a', None)                                # valid, no version
    old = make_jdk(tmp_path / 'old', '11.0.2')
    monkeypatch.setenv('JAVA_HOME', old)
    monkeypatch.setattr(sjjgui.requirements, 'JDK_ROOTS', ((str(root), 'jdk-*'),))
    assert g.find_jdk() == (old, (11, 0, 2))


def test_find_jdk_reads_each_folder_once_and_uses_exact_version_bounds(tmp_path, monkeypatch):
    _no_jdk_env(monkeypatch)
    j11 = make_jdk(tmp_path / 'j11', '11.0.2')
    j17 = make_jdk(tmp_path / 'j17', '17')
    j22 = make_jdk(tmp_path / 'j22', '22')
    monkeypatch.setenv('JAVA_HOME', j11)
    calls = []
    real = g.java_release_version
    monkeypatch.setattr(sjjgui.requirements, 'java_release_version', lambda h: (calls.append(h), real(h))[1])
    assert g.find_jdk(j11) == (j11, (11, 0, 2))                   # duplicate candidate deduplicated
    assert calls == [j11]
    monkeypatch.setattr(sjjgui.requirements, 'java_release_version', real)
    monkeypatch.setattr(sjjgui.requirements, 'JDK_ROOTS', ((str(tmp_path), 'j1*'),))
    assert g.find_jdk(j11) == (j17, (17,))                        # MIN_JDK itself fits
    monkeypatch.setattr(sjjgui.requirements, 'JDK_ROOTS', ((str(tmp_path), 'j22'),))
    assert g.find_jdk(j11) == (j11, (11, 0, 2))                   # MAX_JDK itself does not fit
    assert Path(j22).is_dir()


def test_find_android_sdk_reads_android_home(tmp_path, monkeypatch):
    for var in ('ANDROID_SDK_ROOT', 'LOCALAPPDATA'):
        monkeypatch.delenv(var, raising=False)
    sdk = make_sdk(tmp_path / 'sdk', build_tools=('36.0.0',))
    monkeypatch.setenv('ANDROID_HOME', sdk)
    assert g.find_android_sdk() == (sdk, (36, 0, 0))


def test_resources_ready_pdf_size_boundary_and_missing_jwpub(tmp_path):
    cfg = fake_project(tmp_path)
    pdf = tmp_path / 'sjjls_H.pdf'
    pdf.write_bytes(b'x' * 100_001)
    (tmp_path / 'jwpub').mkdir()
    assert g.resources_ready(cfg, 'H') is False                   # jwpub missing (not even the recordings count)
    (tmp_path / 'jwpub' / 'sjj_H.jwpub').write_bytes(b'x')
    for n in g.ALL_SONGS:
        (tmp_path / 'mp3' / f'sjjm_H_{n:03d}.mp3').write_bytes(b'x')
        write_web_text(tmp_path, 'H', n, {3: 'x'})
    assert g.resources_ready(cfg, 'H')                            # 100001 bytes is enough
    pdf.write_bytes(b'x' * 100_000)                               # everything else present: only the size decides
    assert g.resources_ready(cfg, 'H') is False                   # exactly 100000 bytes is too small


def test_package_popup_text_joins_lines_with_newline_and_no_blank_label_space():
    lines = g.package_popup_lines(1, 'T', 'blue', {'bass': 1})
    text = g.package_popup_text(1, 'T', 'blue', {'bass': 1})
    assert text == '\n'.join(f'{label} {t}' if label else t for label, t in lines)
    assert text.split('\n')[:3] == ['Song 1 - T', 'Blue package', '']
    assert text.split('\n')[3].startswith('Lead: ')


def test_start_without_selection_shows_the_exact_message(monkeypatch):
    shown = []
    monkeypatch.setattr(g.messagebox, 'showinfo', lambda *a, **k: shown.append((a, k)))

    class FakeApp:
        lang = type('V', (), {'get': staticmethod(lambda: 'H')})()

        def selected(self):
            return set()

        def run_jobs(self, jobs, done):
            raise AssertionError('must not run')

    g.App.start(FakeApp())
    assert shown == [(('Nothing selected', 'Select at least one song (checkbox column) before starting.'), {})]


def test_start_job_definition_is_exact():
    class FakeApp:
        lang = type('V', (), {'get': staticmethod(lambda: 'H')})()
        finished = None
        short_scale_var = type('V', (), {'get': staticmethod(lambda: False)})()

        def platforms(self):
            return ['pc']

        def selected(self):
            return {2, 1}

        def run_jobs(self, jobs, done):
            self.jobs, self.done = jobs, done

        def pipeline_done(self, ok):
            pass

    app = FakeApp()
    g.App.start(app)
    assert app.finished is False
    assert len(app.jobs) == 1
    title, argv, flag = app.jobs[0]
    assert title == 'Pipeline: scores, alignment from the taps, checks, Rocksmith packages'
    assert argv == [g.HERE / 'make_all.py', '--lang=H', '--platforms=pc', '1', '2']
    assert flag is True
    assert app.done == app.pipeline_done
