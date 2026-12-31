"""Render one Markdown document into a complete, self-contained HTML page.

`render(text, lang=..., link=...)` turns Markdown (CommonMark as GitHub reads it, plus pipe tables and ~~strikethrough~~)
into an HTML document with an embedded stylesheet: no script, no font, no external resource, so the page opens straight
from the file system. Raw HTML in the Markdown is shown as text, never executed (`html=False`).

- Headings get GitHub-style ids (`slug`: lower case, punctuation dropped, letters of any script kept, spaces to `-`, a
  `-1`, `-2` suffix for repeats), so a `#fragment` link written for GitHub keeps working.
- `link(href) -> str | None` is called for every relative link and image target (never for an absolute URL - one with
  a scheme or `//` - nor for a pure `#fragment`). It gets the target percent-decoded (`docs/a b.md#x`) and returns the
  target to write (re-encoded where needed), or `None` when there is no such file: a link becomes its plain text (no
  `<a>`), an image its alt text. Without `link`, relative targets stay as they are.
- `lang_of(path)`: the page language from the file name (`README.hu.md` -> `hu`, `.de.md` -> `de`, else `en`).

The module knows nothing about the release; tools/make_release.py decides which targets exist. It needs `markdown-it-py`
(a development dependency like pytest: only the release uses it, the program never imports this module).

Command line for looking at one page (relative links left as they are):
    python tools/md2html.py README.md out.html
"""
import html
import re
import sys
from pathlib import Path
from urllib.parse import quote, unquote

from markdown_it import MarkdownIt
from markdown_it.token import Token

ABSOLUTE_RE = re.compile(r'^(?:[a-z][a-z0-9+.-]*:|//)', re.I)
SLUG_DROP_RE = re.compile(r'[^\w\- ]', re.U)
URL_SAFE = "/#?&=+:;@!$'()*,~%-._"

STYLE = """
  :root { --text: #1a1a1a; --muted: #606060; --line: #a0a0a0; --panel: #ffffff; --bg: #f0f0f0; --code: #f3f3f3;
          --link: #1a365d; }
  * { box-sizing: border-box; }
  body { margin: 0; padding: 24px; background: var(--bg); color: var(--text);
         font: 15px/1.5 "Segoe UI", Tahoma, sans-serif; }
  main { max-width: 960px; margin: 0 auto; padding: 24px 32px; background: var(--panel); border: 1px solid var(--line); }
  h1, h2, h3, h4, h5, h6 { line-height: 1.25; margin: 1.4em 0 .6em; }
  h1 { font-size: 26px; margin-top: 0; padding-bottom: .3em; border-bottom: 1px solid var(--line); }
  h2 { font-size: 21px; padding-bottom: .2em; border-bottom: 1px solid #d0d0d0; }
  h3 { font-size: 17px; }
  a { color: var(--link); }
  code, pre { font-family: Consolas, monospace; font-size: 13px; }
  code { background: var(--code); padding: 1px 4px; border-radius: 3px; }
  pre { background: var(--code); padding: 10px 12px; border: 1px solid #d8d8d8; border-radius: 3px; overflow-x: auto; }
  pre code { background: none; padding: 0; }
  table { border-collapse: collapse; margin: 1em 0; display: block; overflow-x: auto; }
  th, td { border: 1px solid var(--line); padding: 4px 8px; text-align: left; vertical-align: top; }
  th { background: #eef0f3; font-weight: 600; }
  img { max-width: 100%; }
  blockquote { margin: 1em 0; padding: 0 1em; color: var(--muted); border-left: 4px solid #d0d0d0; }
  hr { border: 0; border-top: 1px solid var(--line); }
"""

PAGE = """<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{style}</style>
</head>
<body>
<main>
{body}</main>
</body>
</html>
"""


def lang_of(path):
    """`hu` / `de` from a `.hu.md` / `.de.md` file name, else `en`."""
    suffixes = [s.lower() for s in Path(path).suffixes]
    if len(suffixes) >= 2 and suffixes[-2] in ('.hu', '.de'):
        return suffixes[-2][1:]
    return 'en'


def slug(text):
    """GitHub's heading id: lower case, punctuation dropped (letters of any script kept), spaces to `-`."""
    return SLUG_DROP_RE.sub('', text.strip().lower()).replace(' ', '-')


def _parser():
    return MarkdownIt('commonmark', {'html': False}).enable(['table', 'strikethrough'])


def _plain(children):
    """The visible text of an inline token's children (what GitHub slugs)."""
    return ''.join(c.content for c in children if c.type in ('text', 'code_inline'))


def _add_heading_ids(tokens):
    seen = {}
    for i, tok in enumerate(tokens):
        if tok.type != 'heading_open':
            continue
        base = slug(_plain(tokens[i + 1].children or []))
        count = seen.get(base, 0)
        seen[base] = count + 1
        tok.attrSet('id', base if count == 0 else '%s-%d' % (base, count))


def _target(href, link):
    """What the callback makes of a relative target: the href to write, or None (no such file)."""
    if not href or href.startswith('#') or ABSOLUTE_RE.match(href):
        return href
    new = link(unquote(href))
    return None if new is None else quote(new, safe=URL_SAFE)


def _image_as_text(tok):
    """A text token standing in for an image whose file does not exist."""
    text = Token('text', '', 0)
    text.content = _plain(tok.children or []) or tok.content
    return text


def _rewrite_inline(children, link):
    out = []
    drop_close = []                              # one flag per open link: was its <a> dropped?
    for tok in children:
        if tok.type == 'link_open':
            new = _target(tok.attrGet('href'), link)
            drop_close.append(new is None)
            if new is None:
                continue
            tok.attrSet('href', new)
        elif tok.type == 'link_close' and drop_close.pop():
            continue
        elif tok.type == 'image':
            new = _target(tok.attrGet('src'), link)
            if new is None:
                out.append(_image_as_text(tok))
                continue
            tok.attrSet('src', new)
        out.append(tok)
    return out


def _title(tokens):
    """The text of the first level-1 heading, else of the first heading, else 'Document'."""
    heads = [(tok.tag, tokens[i + 1]) for i, tok in enumerate(tokens) if tok.type == 'heading_open']
    for tag, inline in sorted(heads, key=lambda h: h[0] != 'h1'):
        return _plain(inline.children or []).strip() or 'Document'
    return 'Document'


def render(text, *, lang='en', link=None):
    """A complete HTML document of the Markdown `text` (see the module docstring for `link`)."""
    md = _parser()
    tokens = md.parse(text)
    _add_heading_ids(tokens)
    if link is not None:
        for tok in tokens:
            if tok.type == 'inline' and tok.children:
                tok.children = _rewrite_inline(tok.children, link)
    body = md.renderer.render(tokens, md.options, {})
    return PAGE.format(lang=html.escape(lang), title=html.escape(_title(tokens)), style=STYLE, body=body)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print('usage: python tools/md2html.py <file.md> <out.html>', file=sys.stderr)
        return 2
    src, out = Path(args[0]), Path(args[1])
    out.write_text(render(src.read_text(encoding='utf-8'), lang=lang_of(src)), encoding='utf-8')
    print(out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
