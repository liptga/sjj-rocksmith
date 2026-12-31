"""Mutation step 36: bass_stem summary / run_song, stembass grid / bars / pitch, songs, tap_check player and index."""
import copy
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import bass_stem as S  # noqa: E402
import tap_check as TC  # noqa: E402
from sjjgui import songs  # noqa: E402
from sjjrs import stembass as SB  # noqa: E402
from sjjrs import variants  # noqa: E402
from test_mutation_tap_check_process import _Env, _line  # noqa: E402


def test_summary_boundary_and_pitched_share():
    pts = [{'half': 0, 'onset': S.PLAYED, 'midi': 40}, {'half': 0, 'onset': 0.0, 'midi': None},
           {'half': 1, 'onset': S.PLAYED, 'midi': 40}, {'half': 1, 'onset': 0.0, 'midi': 41}]
    assert S.summary(pts) == '4 points, played on beats  50%, on half beats  50%, pitched  75%'


def test_run_song_passes_force_and_names_the_reason(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(S, 'ensure_stem', lambda *a: seen.append(a) or 'unavailable')
    assert S.run_song(tmp_path, tmp_path, 'H', 5, True) == '  5: unavailable (no recording)'
    assert seen[0][3] is True
    S.mp3_path(tmp_path, 'H', 5).write_bytes(b'x')
    assert S.run_song(tmp_path, tmp_path, 'H', 5) == '  5: unavailable (no stem and no Demucs in this Python)'
    assert seen[1][3] is False


def test_beat_index_rounds_to_six_decimals():
    assert SB._beat_index([0.12345649, 1.5]) == {0.123456: 0, 1.5: 1}


def _pt(k, half, onset):
    return {'beat': k, 'half': half, 'onset': onset, 'midi': 40}


def _seg(a, b, pos):
    return SimpleNamespace(a=a, b=b, pos=pos, muted=False)


def test_virtual_grid_segment_end_offset_and_rounding():
    # q == seg.b is outside the segment
    assert SB.virtual_grid([(4.0, 1.0)], [_seg(0.0, 4.0, 0.0)], [0, 1, 2, 3, 4], [_pt(4, 0, 0.9)]) == {}
    # position = pos + (q - a), not + a
    g = SB.virtual_grid([(3.0, 1.0)], [_seg(2.0, 4.0, 10.0)], [10, 11, 12, 13, 14, 15],
                        [_pt(1, 0, 0.7), _pt(5, 0, 0.1)])
    assert g[3.0]['onset'] == 0.7
    # a fractional position is looked up rounded to six decimals, not to an integer
    g = SB.virtual_grid([(0.5, 1.0)], [_seg(0.0, 1.0, 0.0)], [0.0, 0.5], [_pt(0, 0, 0.1), _pt(1, 0, 0.8)])
    assert g[0.5]['onset'] == 0.8
    g = SB.virtual_grid([(0.1234567, 1.0)], [_seg(0.0, 1.0, 0.0)], [0.0, 0.1234567], [_pt(1, 0, 0.8)])
    assert g[0.1234567]['onset'] == 0.8


def test_bar_onsets_edges():
    played = {'onset': 1.0, 'half': 0}

    def chord(s):
        return (s, s + 1, None)
    # a played stem point, a fallback onset and a chord change exactly at the bar's end do not belong to the bar
    assert SB._bar_onsets((0.0, 4.0), {4.0: played}, [4.0], [chord(4.0)]) == ([], False)
    # a chord change at the bar's start does
    assert SB._bar_onsets((0.0, 4.0), {}, [], [chord(0.0)]) == ([0.0], False)


def test_arrangement_text_unknown_key_and_registry_prefix():
    assert songs.arrangement_text({'lead_x_y': 1}) == 'lead, vocal'
    assert songs.arrangement_text({'zzz_lead': 1}) == 'vocal'
    assert all(k.split('_', 1)[0] == v.instrument for k, v in variants.VARIANTS.items())


def test_package_popup_text_uses_the_given_configuration():
    pkgs = copy.deepcopy(songs.PK.default())
    pkgs['packages'][0]['name'] = 'Zed'
    pid = pkgs['packages'][0]['id']
    text = songs.package_popup_text(3, 'T', pid, {'bass_walk': 1}, pkgs)
    assert text.split('\n')[:2] == ['Song 3 - T', 'Zed package']


def test_player_html_groups_joined_and_now_line():
    html = TC._player_html([('A', 'x', 'a.mp3'), ('B', 'y', 'b.mp3'), ('B', 'z', 'c.mp3')])
    assert '<div id="now">A: x</div><div class="grp"><b>A:</b> ' in html
    assert '</div><div class="grp"><b>B:</b> ' in html
    assert 'XX' not in html


def test_write_index_writes_utf8(monkeypatch, tmp_path):
    (tmp_path / 'H').mkdir()
    seen = {}
    real = Path.write_text

    def rec(self, data, encoding=None, **kw):
        seen[self.name] = encoding
        return real(self, data, encoding=encoding, **kw)
    monkeypatch.setattr(Path, 'write_text', rec)
    TC.write_index([{'number': 1, 'status': 'ok', 'title': 'Éé', 'why': ['w'], 'gate2_errors': [], 'verses': {}}],
                   tmp_path, 'H')
    assert seen['index.html'] == 'utf-8'


def test_process_song_hands_the_rs_folder_tracks_to_build_html(monkeypatch, tmp_path):
    env = _Env(monkeypatch, [_line(1, 1, [1], 0.5, 2.0)], [1.0])
    g = tmp_path / 'g'
    rs = g / 'rs' / 'H' / '005'
    rs.mkdir(parents=True)
    (rs / '005_check_vocals.mp3').write_bytes(b'x')
    TC.process_song(5, data=tmp_path, lang='H', out_root=tmp_path / 'o', gen=g)
    args = env.calls['html'][0]
    out = tmp_path / 'o' / 'H' / '005'
    assert len(args[4]) == 4
    assert args[4][3][0] == 'lyrics'
    assert args[4] == TC._song_tracks(5, out, rs)
