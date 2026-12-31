"""The generated lead sheet files (data/musicxml_lead_<lang>, python tools/leadsheet.py) through the arrangement code of
the pipeline: one staff, no left hand, bass parts from the melody and the chords.

    pytest tests/test_integration_leadsheet_pipeline.py -m real_data -q
"""
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / 'tools'
sys.path.insert(0, str(TOOLS))

from sjjrs import arrange as AR, config  # noqa: E402
from sjjrs.score import SongScore, locate_song  # noqa: E402

pytestmark = pytest.mark.real_data

DATA = TOOLS.parent / 'testData'      # the real_data tests' own scratch area, never the real data/ (see conftest.py)
GEN = DATA / f'V{config.version()}'
CASES = [(lang, n) for lang in 'HEX' for n in range(152, 165)]

if not (GEN / 'musicxml_lead_H' / 'report_lead.json').exists():
    pytest.skip(f'the lead sheet files are missing (python tools/leadsheet.py -o {GEN / "musicxml_lead_H"} --lang H)',
                allow_module_level=True)


@pytest.mark.parametrize('lang,n', CASES)
def test_lead_sheet_gets_every_part_the_pipeline_needs(lang, n):
    try:
        xml, report = locate_song(GEN, lang, n)
    except FileNotFoundError:
        pytest.skip(f'{lang} {n} not generated')
    song = SongScore(xml, report)
    assert song.is_lead_sheet
    assert not song.lh_events
    assert song.rh_events
    assert song.chords
    assert song.n_verses == report['verses']
    assert set(AR.bass_parts(song)) == {'bass', 'bass_high', 'bass_chords_low', 'bass_chords', 'bass_melody',
                                       'bass_melody_chords', 'bass_walk', 'bass_melody_expr', 'bass_hymn'}
    assert AR.build_lead(song).notes
    assert AR.build_rhythm(song, False).strums
