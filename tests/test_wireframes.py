"""Checks of the window wireframes (docs/wireframe-*.html and docs/package-editor-wireframe.html) and of the page of the
default packages (docs/default-packages.html): they parse, refer to no external resource and carry only dummy song
titles and lyrics; each wireframe has its Markdown callout file beside it (the default-packages page needs none).
The main window's song list headers are compared with sjj_gui.App's columns and the default package names.
The real_data test compares their visible text with the real song titles of the generated reports in data/."""
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'docs'
WIREFRAMES = sorted(DOCS.glob('wireframe-*.html')) + sorted(DOCS.glob('package-editor-wireframe*.html'))   # + .hu / .de
PAGES = WIREFRAMES + sorted(DOCS.glob('default-packages*.html'))   # every self-contained page the READMEs link
TITLE_RE = re.compile(r'^Song title \d{3}$')
DUMMY_SYLLABLES = ('la', 'le', 'li', 'lo', 'lu')
LYRIC_RE = re.compile(r'^(%s)-?$' % '|'.join(DUMMY_SYLLABLES))     # a syllable, optionally with its hyphen
URL_ATTRS = ('src', 'href', 'action', 'data', 'poster', 'srcset', 'xlink:href')
EXTERNAL_RE = re.compile(r'^\s*(?:[a-z][a-z0-9+.-]*:|//)', re.I)        # a scheme (http:, data:, file:...) or //host
CSS_URL_RE = re.compile(r'url\(\s*[\'"]?([^\'")]*)', re.I)
CSS_IMPORT_RE = re.compile(r'@import\s+[\'"]([^\'"]*)', re.I)
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}


class Page(HTMLParser):
    """Collects the texts of the .songtitle / .lyric elements, every resource reference and the visible text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []                 # [(tag, kind)] kind = 'songtitle' / 'lyric' / None
        self.marked = {'songtitle': [], 'lyric': []}
        self.refs = []
        self.text = []
        self.hidden = 0                 # inside <script> / <style>

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for name in URL_ATTRS:
            if attrs.get(name):
                self.refs.append(attrs[name])
        if attrs.get('style'):
            self.css(attrs['style'])
        if tag in VOID:
            return
        classes = (attrs.get('class') or '').split()
        kind = next((k for k in ('songtitle', 'lyric') if k in classes), None)
        if kind:
            self.marked[kind].append('')
        self.stack.append((tag, kind))
        if tag in ('script', 'style'):
            self.hidden += 1

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        while self.stack:
            top, _ = self.stack.pop()
            if top in ('script', 'style'):
                self.hidden -= 1
            if top == tag:
                break

    def handle_data(self, data):
        if self.stack and self.stack[-1][0] == 'style':
            self.css(data)
        if self.hidden:
            return
        self.text.append(data)
        for kind in ('songtitle', 'lyric'):
            depth = [i for i, (_, k) in enumerate(self.stack) if k == kind]
            if depth:
                self.marked[kind][-1] += data

    def css(self, text):
        self.refs += CSS_URL_RE.findall(text) + CSS_IMPORT_RE.findall(text)


def parse(path):
    page = Page()
    page.feed(path.read_text(encoding='utf-8'))
    page.close()
    return page


def ids(paths):
    return [p.name for p in paths]


def test_the_wireframes_are_found():
    assert (DOCS / 'package-editor-wireframe.html').exists()
    assert DOCS / 'wireframe-agreement.html' in WIREFRAMES
    assert (DOCS / 'default-packages.html').exists()


def test_the_wireframe_links_the_default_packages_page():
    assert 'default-packages.html' in parse(DOCS / 'package-editor-wireframe.html').refs


@pytest.mark.parametrize('path', PAGES, ids=ids(PAGES))
def test_wireframe_parses(path):
    page = parse(path)
    assert ''.join(page.text).strip()
    assert path.read_text(encoding='utf-8').lstrip().lower().startswith('<!doctype html>')


@pytest.mark.parametrize('path', PAGES, ids=ids(PAGES))
def test_wireframe_has_no_external_reference(path):
    external = [r for r in parse(path).refs if EXTERNAL_RE.match(r)]
    assert not external


@pytest.mark.parametrize('path', PAGES, ids=ids(PAGES))
def test_song_titles_and_lyrics_are_dummies(path):
    page = parse(path)
    assert [t for t in page.marked['songtitle'] if not TITLE_RE.match(t.strip())] == []
    assert [t for t in page.marked['lyric'] if not LYRIC_RE.match(t.strip())] == []


@pytest.mark.parametrize('path', WIREFRAMES, ids=ids(WIREFRAMES))
def test_wireframe_has_its_callout_file(path):
    assert path.with_suffix('.md').exists()

ENGLISH_WIREFRAMES = ['wireframe-agreement', 'wireframe-main', 'wireframe-tapping', 'package-editor-wireframe']
CALLOUT_RE = re.compile(r'<span class="(?:pin )?callout[^"]*"[^>]*>(\w+)<')


@pytest.mark.parametrize('lang', ['hu', 'de'])
@pytest.mark.parametrize('stem', ENGLISH_WIREFRAMES)
def test_translated_wireframe_keeps_the_english_markers_and_links_its_own_language(stem, lang):
    """A wireframe exists in three languages (English, .hu, .de): the picture keeps the program's English texts and
    has the same callout markers in the same order; the Markdown files link each other and the picture of their own
    language. A wireframe change must be made in all three."""
    english = (DOCS / f'{stem}.html').read_text(encoding='utf-8')
    page = (DOCS / f'{stem}.{lang}.html').read_text(encoding='utf-8')
    assert f'<html lang="{lang}">' in page
    assert CALLOUT_RE.findall(page) == CALLOUT_RE.findall(english)
    assert f'{stem}.{lang}.md' in page
    if stem == 'package-editor-wireframe':
        assert f'default-packages.{lang}.html' in page
    md = (DOCS / f'{stem}.{lang}.md').read_text(encoding='utf-8')
    assert f'{stem}.{lang}.html' in md
    others = [x for x in ('en', 'hu', 'de') if x != lang]
    for other in others:
        assert (f'({stem}.md)' if other == 'en' else f'({stem}.{other}.md)') in md
    assert f'({stem}.hu.md)' in (DOCS / f'{stem}.md').read_text(encoding='utf-8')


def test_page_parser_catches_what_it_must():
    page = Page()
    page.feed('<style>.a{background:url("https://x.org/a.png")} @import "//cdn.x/y.css";</style>'
              '<img src="data:image/png;base64,AAA"><a href="../LICENSE.md">l</a><p style="background:url(img.png)"></p>'
              '<span class="songtitle">Song title 012</span><b class="songtitle">A real <i>title</i></b>'
              '<span class="lyric x">la</span><span class="lyric">sing</span><script>var t = "hidden";</script>visible')
    page.close()
    assert [r for r in page.refs if EXTERNAL_RE.match(r)] == ['https://x.org/a.png', '//cdn.x/y.css',
                                                               'data:image/png;base64,AAA']
    assert '../LICENSE.md' in page.refs
    assert 'img.png' in page.refs
    assert page.marked == {'songtitle': ['Song title 012', 'A real title'], 'lyric': ['la', 'sing']}
    text = ''.join(page.text)
    assert 'visible' in text
    assert 'hidden' not in text
    assert 'url(' not in text


class Headings(HTMLParser):
    """The texts of the <th> header cells of a page, and which of them carry the class `pkghead`."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cells = []                 # [(text, is package heading)]
        self.inside = False

    def handle_starttag(self, tag, attrs):
        if tag == 'th':
            self.inside = True
            self.cells.append(['', 'pkghead' in (dict(attrs).get('class') or '').split()])

    def handle_endtag(self, tag):
        if tag == 'th':
            self.inside = False

    def handle_data(self, data):
        if self.inside:
            self.cells[-1][0] += data


def test_main_window_shows_the_song_list_columns_of_the_code():
    """The main window's song list has the columns of sjj_gui.App in their order, with one package column per
    package of the built-in default set, headed by its name."""
    import sjj_gui
    from sjjrs import packages as PK
    page = Headings()
    page.feed((DOCS / 'wireframe-main.html').read_text(encoding='utf-8'))
    page.close()
    heads = [text.strip() for text, _ in page.cells]
    names = [p['name'] for p in PK.default()['packages']]
    before = [h for _, h, _ in sjj_gui.App.COLUMNS_BEFORE][1:]         # the checkbox header shows a state character
    after = [h for _, h, _ in sjj_gui.App.COLUMNS_AFTER]
    assert heads[1:] == before + names + after
    assert heads[0] in ('☐', '☑', '⊟')
    assert [text.strip() for text, pkg in page.cells if pkg] == names


def real_titles():
    """Every song title of the generated reports in data/ (all versions and languages)."""
    titles = set()
    for report in (ROOT / 'data').glob('V*/rs/*/[0-9][0-9][0-9]/*_report.json'):
        try:
            title = json.loads(report.read_text(encoding='utf-8')).get('title')
        except (OSError, ValueError):
            continue
        if isinstance(title, str) and title.strip():
            titles.add(' '.join(title.split()).casefold())
    return titles


@pytest.mark.real_data
@pytest.mark.parametrize('path', PAGES, ids=ids(PAGES))
def test_no_real_song_title_in_wireframe(path):
    titles = real_titles()
    if not titles:
        pytest.skip('no generated song report in data/')
    text = ' '.join(' '.join(parse(path).text).split()).casefold()
    assert sorted(t for t in titles if t in text) == []
