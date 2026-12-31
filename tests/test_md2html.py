"""Tests of tools/md2html.py: GitHub-like Markdown rendering, the link callback, heading ids, the page language and the
self-contained page (checked with the resource collector of tests/test_wireframes.py)."""
import re

import pytest

import md2html
from test_wireframes import EXTERNAL_RE, Page


def body(text, **kw):
    page = md2html.render(text, **kw)
    return page.split('<main>', 1)[1].split('</main>', 1)[0]


def refs(page):
    parser = Page()
    parser.feed(page)
    parser.close()
    return parser.refs


def test_pipe_table_becomes_a_table():
    out = body('| a | b |\n|---|---|\n| 1 | 2 |\n')
    assert '<table>' in out
    assert '<th>a</th>' in out
    assert '<td>2</td>' in out


def test_list_right_after_a_paragraph_and_two_space_nesting_render_as_on_github():
    out = body('Intro line:\n- one\n  - nested\n- two\n')
    assert re.sub(r'\s', '', out) == '<p>Introline:</p><ul><li>one<ul><li>nested</li></ul></li><li>two</li></ul>'


def test_strikethrough():
    assert '<s>gone</s>' in body('~~gone~~')


def test_fenced_and_indented_code_blocks():
    out = body('```python\nx = 1 < 2\n```\n\n    indented\n')
    assert '<pre><code class="language-python">x = 1 &lt; 2\n</code></pre>' in out
    assert '<pre><code>indented\n</code></pre>' in out


def test_inline_code_is_escaped():
    assert '<code>a &lt;b&gt;</code>' in body('`a <b>`')


def test_raw_html_is_shown_as_text():
    out = body('<script>alert(1)</script>\n\nsome <b>bold</b>\n')
    assert '<script>' not in out
    assert '<b>' not in out
    assert '&lt;script&gt;' in out
    assert '&lt;b&gt;bold&lt;/b&gt;' in out


def test_link_callback_rewrites_keeps_and_drops():
    seen = []

    def link(href):
        seen.append(href)
        return {'README.hu.md#x': 'README.hu.html#x', 'LICENSE': 'LICENSE', 'docs/a b.md': 'docs/a b.html',
                'docs/overview.png': 'docs/overview.png'}.get(href)

    out = body('[hu](README.hu.md#x) [lic](LICENSE) [gone](dist/) [sp](docs/a%20b.md) '
               '[web](https://example.org/x) [mail](mailto:a@b.c) [proto](//host/x) [frag](#top)\n\n'
               '![pic](docs/overview.png) ![lost](missing.png)\n', link=link)
    assert seen == ['README.hu.md#x', 'LICENSE', 'dist/', 'docs/a b.md', 'docs/overview.png', 'missing.png']
    assert '<a href="README.hu.html#x">hu</a>' in out
    assert '<a href="LICENSE">lic</a>' in out
    assert ' gone ' in out
    assert 'dist/' not in out
    assert '<a href="docs/a%20b.html">sp</a>' in out
    assert '<a href="https://example.org/x">web</a>' in out
    assert '<a href="//host/x">proto</a>' in out
    assert '<a href="#top">frag</a>' in out
    assert '<img src="docs/overview.png" alt="pic" />' in out
    assert 'lost' in out
    assert 'missing.png' not in out


def test_dropped_link_keeps_its_formatted_text_and_nested_links_stay_balanced():
    out = body('[**bold** text](nowhere.md) and [ok](here.md)', link=lambda h: None if h == 'nowhere.md' else h)
    assert out.strip() == '<p><strong>bold</strong> text and <a href="here.md">ok</a></p>'


def test_without_callback_relative_links_stay():
    assert '<a href="README.md">r</a>' in body('[r](README.md)')


def test_heading_ids_github_style():
    out = body('# Áttekintés\n## Step 1: Do it!\n## Step 1: Do it!\n## Step 1: Do it!\n### `code` & C++ 2.0\n')
    assert '<h1 id="áttekintés">' in out
    assert '<h2 id="step-1-do-it">' in out
    assert '<h2 id="step-1-do-it-1">' in out
    assert '<h2 id="step-1-do-it-2">' in out
    assert '<h3 id="code--c-20">' in out


def test_title_is_the_first_h1_heading_and_escaped():
    page = md2html.render('## sub\n\n# Main <x>\n\n# Other\n')
    assert '<title>Main &lt;x&gt;</title>' in page


@pytest.mark.parametrize('text, title', [('## Only sub\n', 'Only sub'), ('no heading\n', 'Document'),
                                         ('#\n', 'Document')])
def test_title_fallbacks(text, title):
    assert '<title>%s</title>' % title in md2html.render(text)


@pytest.mark.parametrize('name, lang', [('README.md', 'en'), ('README.hu.md', 'hu'), ('docs/README.de.md', 'de'),
                                        ('LICENSE.md', 'en'), ('x.fr.md', 'en'), ('README.HU.MD', 'hu')])
def test_lang_of(name, lang):
    assert md2html.lang_of(name) == lang


def test_page_is_complete_and_has_no_external_resource():
    page = md2html.render('# T\n\n[web](https://example.org)\n\n![i](a.png)\n', lang='hu')
    assert page.startswith('<!doctype html>')
    assert '<html lang="hu">' in page
    assert '<meta charset="utf-8">' in page
    assert 'name="viewport"' in page
    assert '<style>' in page
    assert '<script' not in page
    resources = refs(page.replace('href="https://example.org"', ''))
    assert resources == ['a.png']
    assert not [r for r in resources if EXTERNAL_RE.match(r)]


def test_readme_renders_without_external_resource():
    page = md2html.render(md2html.Path(__file__).resolve().parents[1].joinpath('README.md').read_text(encoding='utf-8'))
    hyperlinks = set(re.findall(r'<a href="([^"]*)"', page))
    assert not [r for r in refs(page) if EXTERNAL_RE.match(r) and r not in hyperlinks]


def test_command_line_writes_the_file(tmp_path, capsys):
    src = tmp_path / 'notes.de.md'
    src.write_text('# Hallo\n\n[x](other.md)\n', encoding='utf-8')
    out = tmp_path / 'notes.html'
    assert md2html.main([str(src), str(out)]) == 0
    page = out.read_text(encoding='utf-8')
    assert '<html lang="de">' in page
    assert '<title>Hallo</title>' in page
    assert '<a href="other.md">x</a>' in page
    assert str(out) in capsys.readouterr().out


def test_command_line_usage(capsys):
    assert md2html.main(['only-one']) == 2
    assert 'usage' in capsys.readouterr().err


def test_image_stand_in_is_a_plain_text_token_with_the_visible_alt_text():
    tok = md2html.MarkdownIt('commonmark').parse('![**b** x](m.png)')[1].children[0]
    text = md2html._image_as_text(tok)
    assert (text.type, text.tag, text.nesting, text.content) == ('text', '', 0, 'b x')


def test_missing_image_keeps_formatted_alt_text_and_what_follows():
    out = body('![**b** x](missing.png) after [l](ok.md) end', link=lambda h: None if h == 'missing.png' else h)
    assert out.strip() == '<p>b x after <a href="ok.md">l</a> end</p>'


def test_render_defaults_and_embedded_stylesheet():
    page = md2html.render('# T\n')
    assert '<html lang="en">' in page
    assert 'max-width: 960px' in page
    assert 'None' not in page


def test_main_reads_sys_argv_and_prints_exact_usage(tmp_path, monkeypatch, capsys):
    src, out = tmp_path / 'a.md', tmp_path / 'a.html'
    src.write_text('# Hi\n', encoding='utf-8')
    monkeypatch.setattr(md2html.sys, 'argv', ['md2html.py', str(src), str(out)])
    assert md2html.main() == 0
    assert '<title>Hi</title>' in out.read_text(encoding='utf-8')
    capsys.readouterr()
    assert md2html.main(['x']) == 2
    assert capsys.readouterr().err.strip() == 'usage: python tools/md2html.py <file.md> <out.html>'


def test_main_reads_and_writes_exactly_utf_8(tmp_path, monkeypatch):
    src, out = tmp_path / 'a.md', tmp_path / 'a.html'
    src.write_text('# Áttekintés\n', encoding='utf-8')
    seen = {}
    real_read, real_write = md2html.Path.read_text, md2html.Path.write_text
    monkeypatch.setattr(md2html.Path, 'read_text',
                        lambda self, *a, **k: seen.__setitem__('r', (a, k)) or real_read(self, *a, **k))
    monkeypatch.setattr(md2html.Path, 'write_text',
                        lambda self, *a, **k: seen.__setitem__('w', (a, k)) or real_write(self, *a, **k))
    assert md2html.main([str(src), str(out)]) == 0
    assert seen['r'] == ((), {'encoding': 'utf-8'})
    assert seen['w'][1] == {'encoding': 'utf-8'}
