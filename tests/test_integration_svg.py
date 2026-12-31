"""The sheet music of the jwpub (SVG, tools/svg_score.py) against the sheet music of the PDF, in all three editions.

Every song 1-151 has both: the printed PDF page(s) and the SVG of the JW Library publication, which is the same page
graphics with the text turned into outlines. The SVG reader makes the PyMuPDF-like objects of the PDF extractor out of
them (the glyph shapes are identified through a dictionary learned from the PDFs), so both routes must give the same
MusicXML: the same notes, rhythm, voices, chords, lyrics, repeats and directions, in Hungarian (H), English (E) and
German (X). A difference is an error of the SVG reader (a glyph read as another character, a span or a duplicate
handled differently from the PDF text layer) or an instability of the extractor itself (a tie decided by the last
digit of a coordinate): fix it there and reproduce it in tests/test_svg_score.py.

    pytest tests/test_integration_svg.py -m real_data -q

Needs sjjls_<lang>.pdf, jwpub/sjj_<lang>.jwpub and the MusicXML of the current extractor - all downloaded /
extracted when missing, into testData/ (never the real, gitignored data/), like test_integration_score.py. The
glyph dictionary svg_glyphs.json is learned from the PDFs when it is missing (python tools/svg_score.py learn).
"""
import os
import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / 'tools'
sys.path.insert(0, str(TOOLS))

import make_all  # noqa: E402
import svg_score  # noqa: E402
from sjjrs import config, jwpub_align  # noqa: E402

pytestmark = [pytest.mark.real_data, pytest.mark.slow]

LANGS = ['H', 'E', 'X']
DATA = TOOLS.parent / 'testData'      # the real_data tests' own scratch area, never the real data/ (see conftest.py)
GEN = config.gen_dir({'data_dir': str(DATA)})     # where step_extract writes the MusicXML (data/V<version>/...)


# Reviewed differences that are not reader errors: {(language, song file prefix): reason}. The jwpub is a newer revision of
# the book than the PDF: the German song 71 has another scripture reference under the title in the jwpub (Joel 2:7, the PDF
# says Epheser 6:11-14), so the credit text is not compared there.
KNOWN_DIFFERENCES = {('X', '071'): 'the jwpub has another scripture reference than the PDF'}


def normalize(text, credit=True):
    """MusicXML text without what changes from run to run: the encoding date and the random element ids (and the credit
    text, for a song with a known difference there)."""
    text = re.sub(r'<encoding-date>.*?</encoding-date>', '', text)
    if not credit:
        text = re.sub(r'<credit-words[^>]*>.*?</credit-words>', '', text)
    return re.sub(r'"([PI])[0-9a-f]{32}"', r'"\1"', text)


@pytest.fixture(scope='session', params=LANGS, ids=LANGS)
def lang(request):
    return request.param


@pytest.fixture(scope='session')
def sources(lang):
    """The PDF, the jwpub and the PDF's MusicXML of this language (downloaded / extracted when missing), entirely
    in testData/ (cfg['data_dir'] is overridden), never in the real data/."""
    cfg = config.load()
    cfg['data_dir'] = str(DATA)
    DATA.mkdir(parents=True, exist_ok=True)
    pdf = DATA / cfg['scores'][lang]['file']
    if not pdf.exists():
        make_all.step_pdf(cfg, {'langs': [lang], 'force': False})
    xml_dir = GEN / f'musicxml_{lang}'
    total = cfg['recordings']['songs']
    if not xml_dir.exists() or len(list(xml_dir.glob('*.musicxml'))) < total:
        make_all.step_extract(cfg, {'langs': [lang], 'total': total, 'force': False})
    jwpub = jwpub_align.download_jwpub_for(cfg['jwpub'], lang, DATA)
    return cfg, jwpub, xml_dir


@pytest.fixture(scope='session')
def dictionary(sources):
    """The glyph dictionary; built from every language's PDF and jwpub that is available when it is missing."""
    if not svg_score.dict_fresh(LANGS, data=DATA):
        svg_score.learn(LANGS, data=DATA, log=lambda m: None)
    return svg_score.dict_path(DATA)


@pytest.fixture(scope='session')
def svg_dir(sources, dictionary, lang, tmp_path_factory):
    """The songs 1-151 extracted from the jwpub SVGs."""
    cfg, jwpub, _ = sources
    out = tmp_path_factory.mktemp(f'svg_{lang}')
    svg_score.extract_parallel(jwpub, out, range(1, cfg['recordings']['songs'] + 1), max(1, (os.cpu_count() or 2) - 1),
                               dic_path=svg_score.dict_path(DATA))
    return out


def test_every_glyph_of_the_songs_is_in_the_dictionary(sources, dictionary, lang):
    cfg, jwpub, _ = sources
    dic = svg_score.load_dictionary(svg_score.dict_path(DATA))
    unknown = {}
    for n, text in svg_score.jwpub_svgs(jwpub).items():
        if n > cfg['recordings']['songs']:
            continue
        page = svg_score.SvgPage(svg_score.parse_svg(text), dic, n)
        if page.unknown:
            unknown[n] = sum(page.unknown.values())
    assert not unknown, f'{lang}: songs with glyph shapes that are not in the dictionary (song: glyphs): {unknown}'


def test_the_svg_gives_the_same_musicxml_as_the_pdf(sources, svg_dir, lang):
    _, _, xml_dir = sources
    ref = {p.name: p for p in xml_dir.glob('*.musicxml')}
    got = {p.name: p for p in svg_dir.glob('*.musicxml')}
    assert sorted(got) == sorted(ref), f'{lang}: the SVG route made other songs than the PDF route'
    different = []
    for name in sorted(ref):
        credit = (lang, name[:3]) not in KNOWN_DIFFERENCES
        if normalize(ref[name].read_text(encoding='utf-8'), credit) != normalize(got[name].read_text(encoding='utf-8'), credit):
            different.append(name)
    assert not different, (f'{lang}: {len(different)} songs differ between the PDF and the SVG route '
                           f'(is data/musicxml_{lang} from the current extractor?): {different}')
