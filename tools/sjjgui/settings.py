"""Window settings (data/gui_settings.json) and the license page the agreement dialog links to."""
import html
import json
import subprocess

from sjjrs import config

LICENSE = config.ROOT / 'LICENSE.md'
UI_FONT = 'Segoe UI'
CLICK_EVENT = '<Button-1>'
NOWIN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)     # creationflags of console children (no flashing window)


def license_page(lang='en'):
    """The license (LICENSE.md, or its translation LICENSE.hu.md / LICENSE.de.md) as an HTML page (a .md file would
    not open in a browser); returns its path.

    A release zip ships the page instead of the .md (tools/md2html.py, with links to its translations): that one is
    opened. Elsewhere (a git checkout) the .md is rendered into data/LICENSE[.lang].html with md2html, or, when its
    markdown-it-py is not installed, written as plain text."""
    sfx = '' if lang == 'en' else '.' + lang
    source = LICENSE.with_name(f'LICENSE{sfx}.md')
    shipped = source.with_suffix('.html')
    if shipped.is_file():
        return shipped
    page = config.ROOT / 'data' / f'LICENSE{sfx}.html'
    page.parent.mkdir(parents=True, exist_ok=True)
    text = source.read_text(encoding='utf-8')
    try:
        import md2html
        content = md2html.render(text)
    except ImportError:
        content = ('<!doctype html><meta charset="utf-8"><title>sjj-rocksmith license</title>'
                   '<pre style="white-space:pre-wrap;font:11pt Segoe UI,Arial,sans-serif;max-width:50em;margin:2em auto">'
                   + html.escape(text) + '</pre>')
    page.write_text(content, encoding='utf-8')
    return page


# ---------------------------------------------------------------------------------------------- settings
class Settings:
    def __init__(self):
        self.path = config.ROOT / 'data' / 'gui_settings.json'
        try:
            self.d = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            self.d = {}

    def get(self, key, default=None):
        return self.d.get(key, default)

    def set(self, key, value):
        self.d[key] = value
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.d, indent=1), encoding='utf-8')
        except OSError:
            pass
