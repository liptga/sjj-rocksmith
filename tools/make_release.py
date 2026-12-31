"""Builds the release zip of the current program version: dist/sjj-rocksmith-<version>.zip.

The zip holds one folder, sjj-rocksmith-<version>/, that runs as soon as it is unpacked (double-click start.cmd).
It is made of git-tracked files only, so nothing gitignored (the copyrighted scores, recordings and everything
generated from them) can ever slip in:

* the Python code the program runs - found by following the imports and the script / data file names (the
  subprocess calls such as `HERE / 'sjj_rs.py'`, `HERE / 'RsBuild'`) from the scripts start.cmd starts; the tests
  and the development-only helpers (render.py, validate.py, ...) are left out;
* the Android app sources without their unit tests (the window's Build Android app button builds the APK);
* start.cmd, requirements.txt, VERSION, sjj_config.json, LICENSE.md with its translations (LICENSE.hu.md, LICENSE.de.md), README.md with its translations (README.hu.md,
  README.de.md), the CHANGELOG.md, the overview diagram it shows (docs/overview.png, and its .hu / .de translations) and the annotated pictures of the windows it links
  (docs/wireframe-*.html / .md, docs/package-editor-wireframe.html / .md, each also as .hu. and .de. translations) and the page of the default packages and
  their tones (docs/default-packages.html);
* the tracked files of data/ (the hand-made tap files and the recordings' hash files) and of calibration/ (the tap
  calibration material the tap apps play, see tools/make_calibration.py);
* generated, not tracked: an HTML page in place of every released Markdown file (tools/md2html.py, so a browser shows
  it; the .md itself is not in the zip): README.html, README.hu.html, README.de.html, CHANGELOG.html, LICENSE.html, calibration/LICENSES.html and
  the window pictures' callout pages. A callout file X.md whose X.html is the (tracked) picture itself gets the page
  X-callouts.html (docs/wireframe-main-callouts.html). The pages link each other: a relative link to a released .md
  points to its page, one to another released file or folder stays, one to anything not released becomes plain text.
  The .md files link the window pictures by their GitHub Pages address (PAGES_URL: GitHub shows a relative .html link as
  source code); in the pages these links are relative again, so they work offline and show this version's pictures.
  The pictures' own references to .md files are turned to the pages too (picture_pages).
  A page name that is a tracked file stops the release. Building needs markdown-it-py (a development dependency).

A release needs its notes, a `## <version>` section in CHANGELOG.md, a clean working tree and a version not released yet (no zip
and no v<version> tag); the last commit is then tagged v<version>. The zip is not committed (dist/ is gitignored): it is
attached to the GitHub release (tests/publish_public.py --release). Nothing is pushed.

    python tools/make_release.py              # build the zip and tag the release of the current VERSION
    python tools/make_release.py --no-git     # only build the zip (to look at it; no checks, no tag)
"""
import argparse
import ast
import posixpath
import re
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sjjrs import config  # noqa: E402

ROOT = config.ROOT
NAME = 'sjj-rocksmith'
DIST = 'dist'
CHANGELOG = 'CHANGELOG.md'
CALIBRATION = 'calibration'
PAGES_URL = 'https://liptga.github.io/sjj-rocksmith/'         # GitHub Pages: the root of the public repository's main
TOP_FILES = ('start.cmd', 'requirements.txt', 'VERSION', 'sjj_config.json', 'LICENSE.md', 'LICENSE.hu.md', 'LICENSE.de.md', 'README.md', 'README.hu.md',
             'README.de.md', CHANGELOG, 'docs/overview.png', 'docs/overview.hu.png', 'docs/overview.de.png')
WIREFRAMES = re.compile(r'docs/((wireframe-[\w-]+|package-editor-wireframe)(\.(hu|de))?\.(html|md)|default-packages(\.(hu|de))?\.html)')
MD_REF = re.compile(r'(href="|<code>)([^"<>:]+\.md)("|</code>)')
ANDROID_TESTS = 'android/app/src/test/'
EXECUTABLE = {'android/gradlew'}


def git(*args, check=True):
    r = subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    if check and r.returncode != 0:
        sys.exit(f'git {" ".join(args)} failed: {r.stderr.strip()}')
    return r


def tracked():
    """Every git-tracked path, plus the untracked ones that are not ignored (a new file not added yet), relative to
    the repo root with forward slashes. A real release needs a clean tree, so there the second part is empty."""
    return git('ls-files', '-z', '--cached', '--others', '--exclude-standard').stdout.split('\0')[:-1]


def entry_scripts(start_cmd):
    """The tools/*.py scripts start.cmd runs."""
    return sorted(set(re.findall(r'tools\\(\w+\.py)', start_cmd)))


def _module_paths(name, tools):
    """tools/-relative candidates of a dotted module name (a module file or a package's __init__)."""
    base = name.replace('.', '/')
    return [p for p in (f'{base}.py', f'{base}/__init__.py') if p in tools]


def _import_refs(node, pkg, tools):
    """The tools/ files an `import` / `from ... import` node names (the module, and each name as a submodule)."""
    found = set()
    if isinstance(node, ast.Import):
        for alias in node.names:
            found.update(_module_paths(alias.name, tools))
        return found
    if node.level:                                              # from . import x / from .score import y
        parts = pkg.split('/') if pkg else []
        parts = parts[:len(parts) - (node.level - 1)]
        mod = '.'.join(parts + ([node.module] if node.module else []))
    else:
        mod = node.module
    found.update(_module_paths(mod, tools))
    for alias in node.names:                                    # from sjjrs import config: a submodule
        found.update(_module_paths(f'{mod}.{alias.name}', tools))
    return found


def _literal_refs(value, pkg, tools):
    """The tools/ files a string literal names next to the file in package pkg (a file, or a folder's non-.py files)."""
    here = f'{pkg}/{value}' if pkg else value
    found = {here} if here in tools else set()
    found.update(t for t in tools if t.startswith(here + '/') and not t.endswith('.py'))   # RsBuild/
    return found


def references(rel, source, tools):
    """The tools/-relative files the tools/ file rel needs: its own imports, and every string literal that names a
    file or folder next to it (a script started as a subprocess, a data file, the RsBuild project)."""
    pkg = rel.rsplit('/', 1)[0] if '/' in rel else ''
    found = set()
    for node in ast.walk(ast.parse(source, filename=rel)):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            found.update(_import_refs(node, pkg, tools))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.update(_literal_refs(node.value, pkg, tools))
    packages = set()
    for p in found:                                             # importing a submodule imports its packages
        parts = p.split('/')[:-1]
        for i in range(1, len(parts) + 1):
            packages.update(_module_paths('.'.join(parts[:i]), tools))
    found |= packages
    found.discard(rel)
    return found


def python_files(files, read):
    """The tracked tools/ files the program needs (tools/-relative), from start.cmd's scripts onwards."""
    tools = {f[len('tools/'):] for f in files if f.startswith('tools/')}
    todo = entry_scripts(read('start.cmd'))
    missing = [t for t in todo if t not in tools]
    if missing:
        sys.exit(f'start.cmd runs scripts that are not tracked: {", ".join(missing)}')
    need = set()
    while todo:
        rel = todo.pop()
        if rel in need:
            continue
        need.add(rel)
        if rel.endswith('.py'):
            todo.extend(references(rel, read(f'tools/{rel}'), tools) - need)
    return need


def release_files(files, read):
    """The repo-relative paths that go into the release, sorted."""
    tools = {f'tools/{t}' for t in python_files(files, read)}
    keep = [f for f in files
            if f in tools or f in TOP_FILES or WIREFRAMES.fullmatch(f)
            or f.startswith(('data/', f'{CALIBRATION}/'))
            or (f.startswith('android/') and not f.startswith(ANDROID_TESTS))]
    return sorted(keep)


def page_names(released, tracked):
    """{released .md: the path of its generated page}; stops when a page name is a tracked file."""
    released, tracked = set(released), set(tracked)
    names = {}
    for f in sorted(released):
        if not f.endswith('.md'):
            continue
        page = f[:-3] + '.html'
        if page in released:                                    # the window picture beside its callout file
            page = f[:-3] + '-callouts.html'
        if page in tracked:
            sys.exit(f'{page} is tracked, but the release generates it from {f}: remove or rename it')
        names[f] = page
    return names


def page_link(page_md, released, names):
    """The md2html link callback of the page made from page_md: a released .md -> its page, another released file
    or a folder of released files -> kept, anything else -> None. Targets are relative to the page's folder."""
    here = posixpath.dirname(page_md)
    dirs = {d for f in released for d in _parents(posixpath.dirname(f))}

    def link(target):
        cut = min((i for i in (target.find('#'), target.find('?')) if i >= 0), default=len(target))
        path, rest = target[:cut], target[cut:]
        if not path:
            return target
        full = posixpath.normpath(posixpath.join(here, path))
        if full in names:
            new = posixpath.relpath(names[full], here or '.')
            return new + rest
        if full in released or full in dirs:
            return target
        return None
    return link


def _parents(d):
    """Every ancestor folder of the folder d ('' excluded, '.' for the root)."""
    out = {'.'}
    while d:
        out.add(d)
        d = posixpath.dirname(d)
    return out


def local_links(text, page_md):
    """The Markdown text of page_md with its links to PAGES_URL made relative to its folder."""
    up = '../' * page_md.count('/')
    return text.replace(f']({PAGES_URL}', f']({up}')


def html_pages(released, read, tracked=None):
    """{page path: HTML} of every released .md (see page_names / page_link); tracked defaults to released."""
    try:
        import md2html
    except ImportError:
        sys.exit('the release renders the Markdown files with markdown-it-py: pip install markdown-it-py')
    released = set(released)
    names = page_names(released, released if tracked is None else tracked)
    return {page: md2html.render(local_links(read(md), md), lang=md2html.lang_of(md), link=page_link(md, released, names))
            for md, page in names.items()}


def picture_pages(released, read, names):
    """{path: HTML} of the released window pictures that name a released .md (a link, or a file name in <code>), with
    the name of its page (names, see page_names) instead."""
    out = {}
    for f in sorted(released):
        if not WIREFRAMES.fullmatch(f) or not f.endswith('.html'):
            continue
        link = page_link(f, released, names)
        text = read(f)
        new = MD_REF.sub(lambda m: m[1] + (link(m[2]) or m[2]) + m[3], text)       # noqa: B023 (used at once)
        if new != text:
            out[f] = new
    return out


def zip_path(version):
    return ROOT / DIST / f'{NAME}-{version}.zip'


def write_zip(out, files, version, pages=None):
    """Writes the files (read from the working tree) and the generated pages ({path: HTML}) under one
    sjj-rocksmith-<version>/ folder."""
    out.parent.mkdir(parents=True, exist_ok=True)
    top = f'{NAME}-{version}'
    with zipfile.ZipFile(out, 'w') as z:                        # every entry sets its own compress_type below
        for f in files:
            info = zipfile.ZipInfo.from_file(ROOT / f, f'{top}/{f}')
            info.compress_type = zipfile.ZIP_DEFLATED
            if f in EXECUTABLE:
                info.external_attr = 0o100755 << 16
            z.writestr(info, (ROOT / f).read_bytes())
        for path, text in sorted((pages or {}).items()):
            z.writestr(f'{top}/{path}', text.encode('utf-8'), compress_type=zipfile.ZIP_DEFLATED)


def has_notes(version):
    """True when CHANGELOG.md has the `## <version>` section."""
    path = ROOT / CHANGELOG
    return path.exists() and re.search(rf'^## {re.escape(version)}\s*$', path.read_text(encoding='utf-8'), re.M) is not None


def check_releasable(version, out):
    """Stops when this version cannot be released (yet)."""
    if not has_notes(version):
        sys.exit(f'write the release notes first: a "## {version}" section in {CHANGELOG}')
    if out.exists():
        sys.exit(f'{out.relative_to(ROOT).as_posix()} already exists: bump VERSION for a new release')
    if git('rev-parse', '-q', '--verify', f'refs/tags/v{version}', check=False).returncode == 0:
        sys.exit(f'the tag v{version} already exists: bump VERSION for a new release')
    dirty = git('status', '--porcelain').stdout.strip()
    if dirty:
        sys.exit(f'the working tree is not clean, commit or stash first:\n{dirty}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--no-git', action='store_true', help='only build the zip: no checks, no tag')
    a = ap.parse_args(argv)
    version = config.version()
    out = zip_path(version)
    if not a.no_git:
        check_releasable(version, out)
    read = lambda f: (ROOT / f).read_text(encoding='utf-8')     # noqa: E731
    every = tracked()
    files = release_files(every, read)
    pages = html_pages(files, read, every)
    pictures = picture_pages(set(files), read, page_names(files, every))
    files = [f for f in files if not f.endswith('.md') and f not in pictures]
    generated = {**pages, **pictures}
    write_zip(out, files, version, generated)
    rel = out.relative_to(ROOT).as_posix()
    print(f'{rel}: {len(files) + len(generated)} files ({len(pages)} generated HTML pages), '
          f'{out.stat().st_size / 1e6:.1f} MB')
    if a.no_git:
        return 0
    git('tag', '-a', f'v{version}', '-m', f'Release {version}')
    print(f'tagged v{version} (push with: git push --follow-tags)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
