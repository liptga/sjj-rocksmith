import html
import os
import posixpath
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import unquote

import pytest

import make_release as MR

START_CMD = 'rem x\r\n%PY% tools\\make_all.py %1\r\n%PY% tools\\sjj_gui.py\r\n%PY% tools\\make_all.py\r\n'

FAKE = {
    'start.cmd': START_CMD,
    'README.md': '# fake\n',
    'VERSION': '9.9.9\n',
    'requirements.txt': 'numpy\n',
    'sjj_config.json': '{}\n',
    'CLAUDE.md': 'not released\n',
    'tools/sjj_gui.py': 'import os\nimport helper\nfrom pkg import a\nrun(HERE / "worker.py")\n',
    'tools/make_all.py': 'from pkg.b import thing\nX = HERE / "Native"\n',
    'tools/helper.py': 'LABELS = "labels.json"\n',
    'tools/labels.json': '{}\n',
    'tools/worker.py': 'import pkg\n',
    'tools/dev_only.py': 'import helper\n',
    'tools/pkg/__init__.py': '',
    'tools/pkg/a.py': 'from . import c\nfrom .b import thing\n',
    'tools/pkg/b.py': 'thing = 1\n',
    'tools/pkg/c.py': '',
    'tools/pkg/unused.py': '',
    'tools/Native/Program.fs': 'x\n',
    'tools/Native/Native.fsproj': 'x\n',
    'tests/test_x.py': 'import helper\n',
    'android/gradlew': '#!/bin/sh\n',
    'android/app/src/main/Main.java': 'class Main {}\n',
    'android/app/src/test/MainTest.java': 'class MainTest {}\n',
    'data/mp3/sjjm_H_001_marks.txt': '1.0\n',
    'calibration/calibration.json': '{}\n',
}


def test_entry_scripts_are_read_from_start_cmd():
    assert MR.entry_scripts(START_CMD) == ['make_all.py', 'sjj_gui.py']


def test_references_follow_imports_strings_and_packages():
    tools = {f[len('tools/'):] for f in FAKE if f.startswith('tools/')}
    assert MR.references('sjj_gui.py', FAKE['tools/sjj_gui.py'], tools) == {
        'helper.py', 'pkg/__init__.py', 'pkg/a.py', 'worker.py'}
    assert MR.references('make_all.py', FAKE['tools/make_all.py'], tools) == {
        'pkg/__init__.py', 'pkg/b.py', 'Native/Program.fs', 'Native/Native.fsproj'}
    assert MR.references('pkg/a.py', FAKE['tools/pkg/a.py'], tools) == {'pkg/__init__.py', 'pkg/b.py', 'pkg/c.py'}
    assert MR.references('helper.py', FAKE['tools/helper.py'], tools) == {'labels.json'}


def test_python_files_reach_only_what_start_cmd_needs():
    need = MR.python_files(list(FAKE), FAKE.__getitem__)
    assert need == {'sjj_gui.py', 'make_all.py', 'helper.py', 'labels.json', 'worker.py', 'pkg/__init__.py',
                    'pkg/a.py', 'pkg/b.py', 'pkg/c.py', 'Native/Program.fs', 'Native/Native.fsproj'}


def test_an_untracked_entry_script_stops():
    files = [f for f in FAKE if f != 'tools/sjj_gui.py']
    with pytest.raises(SystemExit, match='sjj_gui.py'):
        MR.python_files(files, FAKE.__getitem__)


def test_release_files_of_the_fake_tree():
    files = MR.release_files(list(FAKE) + ['CHANGELOG.md'], FAKE.get)
    assert 'tools/dev_only.py' not in files
    assert 'tools/pkg/unused.py' not in files
    assert 'tests/test_x.py' not in files
    assert 'CLAUDE.md' not in files
    assert 'android/app/src/test/MainTest.java' not in files
    assert {'android/gradlew', 'android/app/src/main/Main.java', 'data/mp3/sjjm_H_001_marks.txt', 'start.cmd',
            'CHANGELOG.md', 'tools/labels.json', 'calibration/calibration.json'} <= set(files)
    assert files == sorted(files)


def test_release_files_take_the_wireframes_and_no_other_document():
    docs = ['docs/wireframe-main.html', 'docs/wireframe-main.md', 'docs/package-editor-wireframe.html',
            'docs/package-editor-wireframe.md', 'docs/overview.png', 'docs/default-packages.html', 'docs/plan.md',
            'docs/wireframe-main.png', 'docs/old/wireframe-x.html', 'docs/package-editor-wireframe.md.bak',
            'docs/default-packages.md', 'docs/default-packages.html.bak', 'docs/wireframe-main.hu.html',
            'docs/wireframe-main.de.md', 'docs/package-editor-wireframe.hu.md', 'docs/wireframe-main.fr.md']
    files = MR.release_files(list(FAKE) + docs, FAKE.get)
    assert [f for f in files if f.startswith('docs/')] == sorted(docs[:6] + docs[-4:-1])    # the translations too, no .fr


def test_release_files_of_the_real_repository():
    files = set(MR.release_files(MR.tracked(), lambda f: (MR.ROOT / f).read_text(encoding='utf-8')))
    for f in ('start.cmd', 'requirements.txt', 'VERSION', 'sjj_config.json', 'LICENSE.md', 'README.md',
              'README.hu.md', 'README.de.md', 'tools/sjj_gui.py',
              'tools/make_all.py', 'tools/sjj_rs.py', 'tools/build_dlc.py', 'tools/build_apk.py',
              'tools/sjj_extract.py', 'tools/download_mp3.py', 'tools/tap_marker.py', 'tools/sjjrs/config.py',
              'tools/sjjrs/webtext.py', 'tools/sjjrs/packages.py', 'tools/sjjrs/packages_default.json',
              'tools/sjjrs/variants.py', 'tools/sjjrs/sections.py', 'tools/sjjrs/hymnbass.py', 'tools/sjjrs/stembass.py',
              'tools/bass_stem.py', 'tools/sjjgui/packageedit.py', 'tools/sjjgui/packageeditor.py',
              'tools/svg_lead_labels.json', 'tools/RsBuild/Program.fs', 'tools/RsBuild/RsBuild.fsproj',
              'android/gradlew.bat', 'android/app/build.gradle', 'data/mp3/sjjm_H_001_marks.txt',
              'calibration/calibration.json', 'calibration/cal_01_morse.mp3'):
        assert f in files, f
    assert {'docs/overview.png', 'docs/overview.hu.png', 'docs/overview.de.png'} <= set(files)                     # the README's diagram and the wireframes it links
    wireframes = {f for f in MR.tracked() if MR.WIREFRAMES.fullmatch(f)}
    for f in ('docs/package-editor-wireframe.html', 'docs/package-editor-wireframe.md', 'docs/wireframe-main.html',
              'docs/wireframe-main.md', 'docs/wireframe-agreement.html', 'docs/wireframe-tapping.md',
              'docs/default-packages.html'):
        assert f in wireframes
        assert f in files, f
    assert not any(f.startswith(('tests/', '.claude/', 'docs/', 'dist/', 'android/app/src/test/')) for f in files
                   if not f.startswith('docs/overview') and f not in wireframes)
    assert 'docs/technicalDecisions.md' not in files
    assert 'docs/android-tap-marker.md' not in files
    for f in ('tests/web_text_vectors.json', 'tools/render.py', 'tools/validate.py', 'tools/make_release.py', 'CLAUDE.md', 'pyproject.toml',
              'tools/bass_hymn_eval.py', 'tools/inner_voices_eval.py', 'tools/hymn_voices_eval.py'):
        assert f not in files, f


def git(repo, *args):
    return subprocess.run(['git', *args], cwd=repo, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A git repository made of FAKE, with MR and its config pointed at it."""
    empty = tmp_path / 'gitconfig'
    empty.write_text('')
    for var, value in (('GIT_CONFIG_GLOBAL', str(empty)), ('GIT_CONFIG_NOSYSTEM', '1'),
                       ('GIT_AUTHOR_NAME', 't'), ('GIT_AUTHOR_EMAIL', 't@t'),
                       ('GIT_COMMITTER_NAME', 't'), ('GIT_COMMITTER_EMAIL', 't@t')):
        monkeypatch.setenv(var, value)
    root = tmp_path / 'repo'
    for f, text in FAKE.items():
        (root / f).parent.mkdir(parents=True, exist_ok=True)
        (root / f).write_bytes(text.encode())
    git(root, 'init', '-q')
    git(root, 'add', '-A')
    git(root, 'commit', '-q', '-m', 'init')
    monkeypatch.setattr(MR, 'ROOT', root)
    monkeypatch.setattr(MR.config, 'version', lambda: '9.9.9')
    return root


def add_notes(repo):
    (repo / 'CHANGELOG.md').write_text('# Changelog\n\n## 9.9.9\n\nx\n\n## 9.9.8\n\ny\n')
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '-m', 'notes')


def test_missing_release_notes_stop(repo):
    with pytest.raises(SystemExit, match='CHANGELOG.md'):
        MR.main([])


def test_a_changelog_without_the_version_stops(repo):
    (repo / 'CHANGELOG.md').write_text('# Changelog\n\n## 9.9.99\n\nx\n')
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '-m', 'notes')
    with pytest.raises(SystemExit, match='## 9.9.9" section'):
        MR.main([])


def test_a_dirty_working_tree_stops(repo):
    add_notes(repo)
    (repo / 'README.md').write_text('changed\n')
    with pytest.raises(SystemExit, match='not clean'):
        MR.main([])
    assert not MR.zip_path('9.9.9').exists()


def test_release_builds_the_zip_and_tags_without_a_commit(repo, capsys):
    (repo / '.gitignore').write_text('dist/\n')
    add_notes(repo)
    assert MR.main([]) == 0
    out = repo / 'dist' / 'sjj-rocksmith-9.9.9.zip'
    with zipfile.ZipFile(out) as z:
        names = set(z.namelist())
        assert z.read('sjj-rocksmith-9.9.9/start.cmd') == START_CMD.encode()     # CRLF kept for cmd.exe
        assert z.getinfo('sjj-rocksmith-9.9.9/android/gradlew').external_attr >> 16 == 0o100755
    assert 'sjj-rocksmith-9.9.9/tools/sjj_gui.py' in names
    assert {'sjj-rocksmith-9.9.9/README.html', 'sjj-rocksmith-9.9.9/CHANGELOG.html'} <= names
    assert not any(n.endswith('.md') for n in names)                                 # the pages replace them
    assert not any('dev_only' in n or '/tests/' in n for n in names)
    assert git(repo, 'log', '-1', '--format=%s').strip() == 'notes'                  # no commit of its own
    assert git(repo, 'ls-files', 'dist') == ''
    assert git(repo, 'rev-parse', 'v9.9.9^{commit}') == git(repo, 'rev-parse', 'HEAD')
    assert git(repo, 'status', '--porcelain') == ''
    assert 'tagged v9.9.9' in capsys.readouterr().out
    with pytest.raises(SystemExit, match='already exists: bump VERSION'):
        MR.main([])


def test_an_existing_tag_stops(repo):
    add_notes(repo)
    git(repo, 'tag', 'v9.9.9')
    with pytest.raises(SystemExit, match='tag v9.9.9 already exists'):
        MR.main([])


def test_no_git_only_builds_the_zip(repo, capsys):
    (repo / 'README.md').write_text('dirty is fine\n')
    assert MR.main(['--no-git']) == 0
    with zipfile.ZipFile(MR.zip_path('9.9.9')) as z:
        names = set(z.namelist())
        total = len(z.namelist())
        page = z.read('sjj-rocksmith-9.9.9/README.html').decode()
        assert z.getinfo('sjj-rocksmith-9.9.9/README.html').compress_type == zipfile.ZIP_DEFLATED
    assert 'sjj-rocksmith-9.9.9/README.md' not in names
    assert page.startswith('<!doctype html>')
    assert 'dirty is fine' in page
    assert git(repo, 'log', '--format=%s').split('\n')[0] == 'init'
    assert git(repo, 'tag') == ''
    out = capsys.readouterr().out
    assert 'dist/sjj-rocksmith-9.9.9.zip' in out
    assert '(1 generated HTML pages)' in out
    assert f': {total} files (' in out                  # files + pages, not their difference


def test_failing_git_command_stops(repo):
    with pytest.raises(SystemExit, match='git no-such-command failed'):
        MR.git('no-such-command')


@pytest.mark.slow
def test_every_released_module_imports_from_the_unpacked_zip(tmp_path):
    """The real release, unpacked on its own: no module may miss a file that was left out."""
    files = MR.release_files(MR.tracked(), lambda f: (MR.ROOT / f).read_text(encoding='utf-8'))
    MR.write_zip(tmp_path / 'r.zip', files, 'test')
    with zipfile.ZipFile(tmp_path / 'r.zip') as z:
        z.extractall(tmp_path)
    tools = tmp_path / f'{MR.NAME}-test' / 'tools'
    mods = sorted(p.relative_to(tools).with_suffix('').as_posix().replace('/', '.').removesuffix('.__init__')
                  for p in tools.rglob('*.py'))
    code = 'import importlib, sys\nfor m in sys.argv[1:]:\n    importlib.import_module(m)\n'
    r = subprocess.run([sys.executable, '-c', code, *mods], cwd=tools, capture_output=True, text=True,
                       env={**os.environ, 'PYTHONPATH': str(tools)})
    assert r.returncode == 0, r.stderr
    assert Path(tools / 'svg_lead_labels.json').exists()


# --- the generated HTML pages -------------------------------------------------------------------------------------

DOCS = {
    'README.md': '# Read me\n\nSee [the picture](docs/wireframe-main.html), [its notes](docs/wireframe-main.md#flow),\n'
                 '[licences](calibration/LICENSES.md?x=1), [notes](release-notes/), [zips](dist/), '
                 '[source](tools/x.py) and ![diagram](docs/overview.png).\n',
    'docs/wireframe-main.md': '# Main\n\nBack to [the README](../README.md#read-me) and [the picture](wireframe-main.html);'
                              ' [the plan](plan.md) is not released.\n',
    'docs/wireframe-main.html': '<html></html>',
    'docs/overview.png': '',
    'calibration/LICENSES.md': '# Licences\n\n[Home](../README.hu.md) [top](#licences)\n',
    'README.hu.md': '# Olvass\n',
    'release-notes/1.0.0.md': '# 1.0.0\n\n[README](../README.md)\n',
}


def test_the_fake_tree_gets_pages_for_its_md_files_only():
    every = list(FAKE) + ['CHANGELOG.md']
    files = MR.release_files(every, FAKE.get)
    pages = MR.html_pages(files, {**FAKE, 'CHANGELOG.md': '# Changelog\n'}.get, every)
    assert set(pages) == {'README.html', 'CHANGELOG.html'}
    assert '<title>fake</title>' in pages['README.html']


def test_page_names_avoid_the_window_pictures():
    assert MR.page_names(DOCS, DOCS) == {
        'README.md': 'README.html', 'README.hu.md': 'README.hu.html',
        'calibration/LICENSES.md': 'calibration/LICENSES.html',
        'docs/wireframe-main.md': 'docs/wireframe-main-callouts.html',
        'release-notes/1.0.0.md': 'release-notes/1.0.0.html'}


def test_links_are_rewritten_across_directories():
    pages = MR.html_pages(DOCS, DOCS.get)
    readme = pages['README.html']
    for ref in ('href="docs/wireframe-main.html"', 'href="docs/wireframe-main-callouts.html#flow"',
                'href="calibration/LICENSES.html?x=1"', 'href="release-notes/"', 'src="docs/overview.png"'):
        assert ref in readme, ref
    main = pages['docs/wireframe-main-callouts.html']
    assert 'href="../README.html#read-me"' in main
    assert 'href="wireframe-main.html"' in main
    lic = pages['calibration/LICENSES.html']
    assert 'href="../README.hu.html"' in lic
    assert 'href="#licences"' in lic
    assert 'lang="en"' in lic
    assert 'href="../README.html"' in pages['release-notes/1.0.0.html']
    assert 'lang="hu"' in pages['README.hu.html']


def test_github_pages_links_are_relative_in_the_pages():
    docs = {**DOCS, 'README.md': f'[picture]({MR.PAGES_URL}docs/wireframe-main.html#a)\n',
            'docs/wireframe-main.md': f'[picture]({MR.PAGES_URL}docs/wireframe-main.html)\n'}
    pages = MR.html_pages(docs, docs.get)
    assert 'href="docs/wireframe-main.html#a"' in pages['README.html']
    assert 'href="../docs/wireframe-main.html"' in pages['docs/wireframe-main-callouts.html']


def test_pictures_name_the_pages_instead_of_the_md_files():
    docs = {**DOCS, 'docs/wireframe-main.html': '<a href="../README.md">r</a> <code>wireframe-main.md</code> '
                                                '<code>plan.md</code>',
            'docs/wireframe-tapping.html': '<p>nothing to change</p>'}
    assert MR.picture_pages(set(docs), docs.get, MR.page_names(docs, docs)) == {
        'docs/wireframe-main.html': '<a href="../README.html">r</a> <code>wireframe-main-callouts.html</code> '
                                    '<code>plan.md</code>'}


def test_markdown_links_html_files_by_their_github_pages_address():
    """GitHub shows a relative link to an .html file as source code, so it must be a PAGES_URL link to a tracked file."""
    every = set(MR.tracked())
    assert '.nojekyll' in every                                     # Pages serves the files as they are
    found = 0
    for md in (f for f in every if re.fullmatch(r'(README|docs/).*\.md', f)):
        for target in re.findall(r'\]\(([^)\s]+)\)', (MR.ROOT / md).read_text(encoding='utf-8')):
            path = target.split('#')[0]
            if path.startswith(MR.PAGES_URL):
                assert path[len(MR.PAGES_URL):] in every, (md, target)
                found += 1
            else:
                assert ABSOLUTE.match(path) or not path.endswith('.html'), (md, target)
    assert found


def test_a_dead_link_becomes_text():
    pages = MR.html_pages(DOCS, DOCS.get)
    readme = pages['README.html']
    assert 'dist/' not in readme
    assert 'tools/x.py' not in readme
    assert ', zips, source and' in readme.replace('\n', ' ')
    main = pages['docs/wireframe-main-callouts.html']
    assert 'plan.md' not in main
    assert 'the plan is not released' in main


def test_page_link_keeps_odd_targets():
    link = MR.page_link('docs/a.md', {'docs/a.md', 'b.txt'}, {'docs/a.md': 'docs/a.html'})
    assert link('?q') == '?q'
    assert link('..') == '..'
    assert link('../b.txt') == '../b.txt'
    assert link('../../b.txt') is None
    assert link('a.md') == 'a.html'


def test_a_tracked_page_name_stops():
    with pytest.raises(SystemExit, match='README.html is tracked'):
        MR.page_names(['README.md'], ['README.md', 'README.html'])
    with pytest.raises(SystemExit, match='docs/w-callouts.html is tracked'):
        MR.page_names(['docs/w.md', 'docs/w.html'], ['docs/w.md', 'docs/w.html', 'docs/w-callouts.html'])


def test_missing_markdown_it_stops(monkeypatch):
    monkeypatch.setitem(sys.modules, 'md2html', None)
    with pytest.raises(SystemExit, match='pip install markdown-it-py'):
        MR.html_pages(['README.md'], DOCS.get)


def test_a_tracked_page_name_stops_the_release(repo):
    (repo / 'README.html').write_text('<p>committed</p>\n')
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '-m', 'html')
    with pytest.raises(SystemExit, match='README.html is tracked'):
        MR.main(['--no-git'])
    assert not MR.zip_path('9.9.9').exists()


TABLE_RULE = re.compile(r'^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?\s*$')
REF = re.compile(r'\b(?:href|src)="([^"]*)"')
ABSOLUTE = re.compile(r'^(?:[a-z][a-z0-9+.-]*:|//)', re.I)


def table_blocks(md):
    """The pipe tables of a Markdown text: its delimiter rows outside code fences."""
    count, fence = 0, False
    for line in md.splitlines():
        if line.lstrip().startswith(('```', '~~~')):
            fence = not fence
        elif not fence and TABLE_RULE.match(line):
            count += 1
    return count


def test_pages_of_the_real_repository():
    every = MR.tracked()
    read = lambda f: (MR.ROOT / f).read_text(encoding='utf-8')     # noqa: E731
    files = set(MR.release_files(every, read))
    pages = MR.html_pages(files, read, every)
    mds = {f for f in files if f.endswith('.md')}
    assert len(pages) == len(mds)
    for md in mds:
        assert md[:-3] + ('-callouts.html' if md[:-3] + '.html' in files else '.html') in pages, md
    assert {'README.html', 'README.hu.html', 'README.de.html', 'LICENSE.html', 'calibration/LICENSES.html',
            'docs/wireframe-main-callouts.html', 'docs/package-editor-wireframe-callouts.html'} <= set(pages)
    pictures = MR.picture_pages(files, read, MR.page_names(files, every))
    assert 'href="../LICENSE.html"' in pictures['docs/wireframe-agreement.html']
    assert not any(MR.PAGES_URL in text for text in pages.values())
    files -= mds                                                    # not in the zip: nothing may link them
    dirs = {d for f in files for d in MR._parents(posixpath.dirname(f))}
    shown = {**{f: read(f) for f in files if MR.WIREFRAMES.fullmatch(f)}, **pages, **pictures}
    for page, text in shown.items():
        here = posixpath.dirname(page)
        for ref in REF.findall(text):
            ref = unquote(html.unescape(ref)).split('#')[0].split('?')[0]
            if not ref or ABSOLUTE.match(ref):
                continue
            full = posixpath.normpath(posixpath.join(here, ref))
            assert full in files or full in dirs or full in pages, (page, ref)
    for name in ('README', 'README.hu', 'README.de'):
        assert pages[f'{name}.html'].count('<table>') == table_blocks(read(f'{name}.md')), name
