"""The glyph catalogue of the lead sheets (songs 152-164 of the jwpub SVGs, tools/svg_lead.py) on the real publications.

The three editions (H, E, X) hold the same music and the same chords, so the chord rows read through the catalogue must be
the same in the English and the German edition, and in the Hungarian one apart from the German note names (H for B, B for Bb).
A difference is a glyph read as another character (the catalogue is built from raster guesses, the text of the jwpub and some
hand labels in tools/svg_lead_labels.json).

    pytest tests/test_integration_svg_lead.py -m real_data -q
"""
import collections
import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / 'tools'
sys.path.insert(0, str(TOOLS))

import svg_lead  # noqa: E402
import svg_score  # noqa: E402

pytestmark = [pytest.mark.real_data, pytest.mark.slow]

DATA = TOOLS.parent / 'testData'      # the real_data tests' own scratch area, never the real data/ (see conftest.py)
JWPUBS = {lang: DATA / 'jwpub' / f'sjj_{lang}.jwpub' for lang in 'HEX'}
SONGS = range(152, 165)
CHORD = re.compile(r'^[A-H](#|b)?(m|ma|dim|sus|add|aug|°|\+)?[0-9]*(sus[0-9]*)?(add[0-9]+)?(/[A-H](#|b)?)?$')

if not all(p.exists() for p in JWPUBS.values()):
    pytest.skip(f'the jwpub files are missing in {DATA / "jwpub"}', allow_module_level=True)


@pytest.fixture(scope='module')
def catalogue(tmp_path_factory):
    from sjjrs import config, webtext
    cfg = config.load()
    for lang in JWPUBS:                     # the lyric text of the lead sheets comes from the cached EPUB texts
        webtext.fetch_all(cfg, DATA, lang, SONGS, log=lambda s: None)
    out = tmp_path_factory.mktemp('lead') / 'glyphs.json'
    dic, unknown, cat = svg_lead.learn(JWPUBS, out=out, log=lambda *a: None)
    return dic, unknown


def chord_rows(dic, lang, n):
    """{y: [chord symbol]} of the rows of the song whose glyphs read as chord symbols only; the rows are the glyphs within
    2.6 of each other vertically (a sharp or a flat is raised against its letter)."""
    shapes, uses = svg_lead.read_shapes(svg_score.jwpub_svgs(JWPUBS[lang])[n])
    ys = sorted({round(y, 1) for h, x, y in uses})
    group, cur, prev = {}, None, None
    for y in ys:
        if prev is None or y - prev > 2.6:
            cur = y
        group[y], prev = cur, y
    rows = collections.defaultdict(list)
    for h, x, y in uses:
        rows[round(group[round(y, 1)])].append((x, h))
    out = {}
    for y, glyphs in rows.items():
        tokens, cur, last = [], '', None
        for x, h in sorted(glyphs):
            e = dic[h]
            if e['kind'] == 'music' and e['char'] not in '#b':
                break
            if last is not None and x - last > 3.0:
                tokens.append(cur)
                cur = ''
            cur += e['char']
            last = x + e['box'][2]
        else:
            tokens = [t for t in tokens + [cur] if t]
            if tokens and all(CHORD.match(t) for t in tokens):
                out[y] = tokens
    return out


def test_every_glyph_of_the_lead_sheets_is_known(catalogue):
    dic, unknown = catalogue
    assert unknown == []


def english(symbol):
    """A chord symbol of the Hungarian edition (German note names: H is B, B is B flat) in English note names."""
    def note(part):
        return 'B' + part[1:] if part[0] == 'H' else 'Bb' + part[1:] if part[0] == 'B' else part
    return '/'.join(note(p) for p in symbol.split('/'))


def test_the_chord_rows_agree_between_the_editions(catalogue):
    """The rows of chord symbols of the three editions are the same, bar the rows that the text of the capo or of a verse label
    sits in (a row is the glyphs within 2.6 of each other: such a row is no chord row in that edition, so it is missing there).
    B and B flat are not told apart: song 162 and 163 print the English B in the Hungarian edition (where a German B is B flat)."""
    dic, _ = catalogue
    loose = lambda t: t.replace('Bb', 'B')
    total = apart_x = apart_h = 0
    for n in SONGS:
        rows = {lang: [tuple(loose(t) for t in row) for y, row in sorted(chord_rows(dic, lang, n).items())] for lang in 'HEX'}
        hungarian = [tuple(loose(english(t)) for t in row) for row in rows['H']]
        e, x, h = (collections.Counter(r) for r in (rows['E'], rows['X'], hungarian))
        total += sum(e.values())
        apart_x += sum(((e - x) + (x - e)).values())
        apart_h += sum(((e - h) + (h - e)).values())
    assert total > 200
    assert apart_x <= 2
    assert apart_h <= 10


def test_the_lyrics_are_read_as_the_text_of_the_jwpub(catalogue):
    """Most rows of lyrics must be the letters of the song's text (an accent is a glyph of its own, a hyphen has no letter)."""
    import unicodedata
    import numpy as np
    dic, _ = catalogue
    texts = svg_lead.song_texts(JWPUBS)
    cat = svg_lead.build_catalogue(JWPUBS)
    fold = lambda t: ''.join(c for c in unicodedata.normalize('NFD', t) if not unicodedata.combining(c))
    good = total = 0
    for (lang, n, y), hs in svg_lead.rows(cat['uses']).items():
        es = [dic[h] for h in hs]
        if any(e['kind'] != 'text' for e in es) or sum(svg_lead.family(e['font'] or 'Serif') == 'sans' for e in es) <= len(es) / 2:
            continue
        total += 1
        low = fold(texts[(lang, n)]['lyric'].lower())
        arr = np.array(list(low))
        chars = [fold(e['char'].lower()) for e in es]
        cost, pairs = svg_lead.align(list(range(len(es))), low, lambda i: np.where(arr == chars[i], 0.0, 1.0))
        if all(chars[g] == low[p] for g, p in pairs):
            good += 1
    assert total > 700
    assert good / total > 0.9


def test_the_lyric_rows_and_chord_rows_hold_every_paragraph_and_chord_of_the_lead_sheets(catalogue):
    """tools/svg_lead_text.py reads the lyric rows and the chord rows of songs 152-164 in the three editions: every sung line of the
    jwpub is printed in the lyric rows, the chord rows come in pairs of equal length (capo shapes, sounding chords) or alone, and
    the editions have the same number of chords."""
    import svg_lead_text
    from sjjrs import webtext
    dic, _ = catalogue          # learned by the fixture: nothing writes testData/V<version>/svg_glyphs_lead.json
    counts = {}
    for lang, path in JWPUBS.items():
        svgs = svg_score.jwpub_svgs(path)
        counts[lang] = []
        for n in SONGS:
            paragraphs = webtext.load(DATA, lang, n)
            found, missing = svg_lead_text.check_song(svgs[n], dic, paragraphs)
            assert found
            assert not missing, (lang, n, missing)
            assert svg_lead_text.chord_problems(svgs[n], dic) == [], (lang, n)
            counts[lang].append(sum(len(r[1]) for r in svg_lead_text.chord_rows(svgs[n], dic)))
    assert counts['H'] == counts['E'] == counts['X']
