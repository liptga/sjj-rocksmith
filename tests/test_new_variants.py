"""The seven ska, bossa and funk variants and the four that play the melody in octaves and slapped reach every consumer of the registry: the index page, the GUI's and the tap debug page's arrangement-preview lists, the popups, the package editor's info text and
the technique table."""
import pytest

import sjj_rs
import tap_check
import technique_songs as TS
from sjjgui import packageedit, packageeditor, playerpanel, songs
from sjjrs import packages as PK
from sjjrs import variants as VR

NEW = ('rhythm_ska', 'lead_ska', 'bass_bossa_expr', 'rhythm_bossa_expr', 'bass_octaves_expr', 'bass_slap_expr',
       'rhythm_funk', 'bass_melody_octaves', 'bass_melody_octaves_expr', 'bass_melody_slap', 'bass_melody_slap_expr')


def test_the_index_and_the_check_track_lists_show_the_new_variants(tmp_path):
    ordered = [k for k in VR.VARIANTS if k in NEW]
    assert [k for k, _label in sjj_rs.index_parts({'parts': dict.fromkeys(NEW, {})})] == [*ordered, 'vocals']
    rs = tmp_path / 'rs'
    rs.mkdir()
    for key in NEW:
        (rs / f'005_check_{key}.mp3').write_bytes(b'')
    gui = playerpanel.check_tracks(5, rs / '005_check_rhythm_ska.mp3')
    assert [f.name for _label, f in gui] == [f'005_check_{k}.mp3' for k in ordered]
    page = tap_check._song_tracks(5, tmp_path / 'out', rs)[3:]          # after the tap check's own three
    assert [(group, src.split('_check_')[1]) for group, _label, src in page] == [
        (VR.VARIANTS[k].instrument, f'{k}.mp3') for k in ordered]


@pytest.mark.parametrize('key', NEW)
def test_the_popups_and_the_editor_know_the_new_variants(key):
    v = VR.VARIANTS[key]
    assert key not in packageedit.AVAILABILITY                          # none is conditional
    assert 'Available: every song' in packageeditor.variant_info(key, {})
    assert songs.arrangement_text({key: {}}) == f'{v.instrument}, vocal'
    cfg = PK.default()
    cfg['packages'] = cfg['packages'][:1]
    package = cfg['packages'][0]
    keys = {inst: inst for inst in VR.INSTRUMENTS} | {v.instrument: key}       # a package needs all three instruments
    for inst, k in keys.items():
        package[inst] = [{'variant': k, 'tone': VR.VARIANTS[k].tone}]
    lines = songs.package_popup_lines(5, 'Song', package['id'], dict.fromkeys(keys.values(), {}), cfg)
    assert (f'{v.instrument.capitalize()}:', v.description) in lines


def test_the_technique_table_counts_the_funk_scratches():
    assert 'rhythm_funk' in TS.STYLE_VARIANTS
    # short strokes and notes, and plain double stops: no technique flag
    assert set(NEW) - set(TS.VARIANTS) == {'rhythm_ska', 'lead_ska', 'bass_melody_octaves'}
