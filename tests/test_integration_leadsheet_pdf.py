"""The lead sheets read from the jwpub SVGs (testData/V<version>/musicxml_lead_<lang>, python tools/leadsheet.py) against the
PDFs jw.org publishes of the same songs (tools/leadsheet_pdf_check.py): the same volta brackets, every lyric word printed.
The PDFs are downloaded into testData/leadsheet_pdf once.

    pytest tests/test_integration_leadsheet_pdf.py -m real_data -q
"""
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / 'tools'
sys.path.insert(0, str(TOOLS))

import leadsheet_pdf_check as C  # noqa: E402
from sjjrs import config  # noqa: E402

pytestmark = pytest.mark.real_data

DATA = TOOLS.parent / 'testData'      # the real_data tests' own scratch area, never the real data/ (see conftest.py)
GEN = DATA / f'V{config.version()}'
SONGS = list(config.LEAD_SHEETS)

if not (GEN / 'musicxml_lead_H' / 'report_lead.json').exists():
    pytest.skip(f'the lead sheet files are missing (python tools/leadsheet.py -o {GEN / "musicxml_lead_H"} --lang H)',
                allow_module_level=True)


@pytest.fixture(scope='module')
def result():
    C.download(DATA, SONGS, 'HEX')
    return C.check(DATA, GEN, 'HEX', SONGS)


@pytest.mark.parametrize('lang', 'HEX')
@pytest.mark.parametrize('n', SONGS)
def test_the_lead_sheet_agrees_with_the_pdf(result, n, lang):
    if (n, lang) not in result:
        pytest.skip(f'{lang} {n}: no MusicXML or no PDF')
    assert result[(n, lang)] == []
