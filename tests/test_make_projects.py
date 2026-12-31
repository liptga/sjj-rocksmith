import json
import os
import subprocess
import sys
import time

import numpy as np
import pytest

import make_projects as MP
from sjjrs import audio as AU


def test_ascii_sort():
    assert MP.ascii_sort('Énekeskönyv próba') == 'Enekeskonyv proba'
    assert MP.ascii_sort('Próba ének Ő és Ű') == 'Proba enek O es U'


def test_ids_are_stable_and_distinct():
    a = MP.ids('H', 1, 'lead')
    assert MP.ids('H', 1, 'lead') == a
    assert MP.ids('H', 1, 'bass') != a
    assert MP.ids('E', 1, 'lead') != a
    assert MP.ids('H', 2, 'lead') != a
    # the colour packages of a song share the lead / rhythm / vocals files but never their IDs; blue keeps the old ones
    assert MP.ids('H', 1, 'lead', 'blue') == a
    assert len({MP.ids('H', 1, 'vocals', c) for c in ('blue', 'green', 'yellow', 'red')}) == 4
    uid, master = a
    assert len(uid) == 36
    assert master >= 1
    assert master <= 2_000_000_000


def test_instrumental_and_vocals_entries():
    e = MP.instrumental('H', 136, 'rhythm_simple', MP.RHYTHM, MP.ROUTE_RHYTHM, MP.PRIORITY_BONUS, 'rhythm_base')
    f = e['Fields'][0]
    assert e['Case'] == 'Instrumental'
    assert f['XML'] == '136_rhythm_simple.xml'
    assert f['Priority'] == 2
    assert f['RouteMask'] == 2
    assert f['Tuning'] == [0] * 6
    assert f['BaseTone'] == 'rhythm_base'
    assert f['ID'] == f['PersistentID']
    v = MP.vocals('H', 136)
    assert v['Case'] == 'Vocals'
    assert v['Fields'][0]['XML'] == '136_vocals.xml'


def test_ids_exact_values():
    # generation 3 (the package layout of 2026-12-19): every ID is new, Blue's included
    assert MP.ID_GENERATION == 3
    assert MP.ids('H', 1, 'lead') == ('252aeeb5-59fe-577c-b822-e5e067988a91', 1620338322)
    assert MP.ids('H', 1, 'lead', 'blue') == ('252aeeb5-59fe-577c-b822-e5e067988a91', 1620338322)
    assert MP.ids('H', 1, 'lead', 'green') == ('b0a648ba-2aa3-5a4b-b278-1011f8711a67', 787153512)


def test_ids_change_with_the_generation(monkeypatch):
    old = MP.ids('H', 1, 'lead', 'green')
    monkeypatch.setattr(MP, 'ID_GENERATION', 4)
    assert MP.ids('H', 1, 'lead', 'green') != old


def test_six_arrangements_are_refused(folder, monkeypatch):
    six = {'lead': [{'variant': 'lead', 'tone': 'lead_clean'}, {'variant': 'lead', 'tone': 'lead_drive'}],
           'rhythm': [{'variant': 'rhythm', 'tone': 'rhythm_clean'},
                      {'variant': 'rhythm_simple', 'tone': 'guitar_acoustic'}],
           'bass': [{'variant': 'bass', 'tone': 'bass_default'}, {'variant': 'bass', 'tone': 'bass_pick'}]}
    monkeypatch.setattr(MP.PK, 'resolve', lambda cfg, available, dropped=None: {'blue': six})     # bypasses resolve()'s cap
    with pytest.raises(MP.TooManyArrangements) as e:
        MP.make_project(folder, 'H')
    assert str(e.value) == ("song 7, package 'blue': 6 playable arrangements, Rocksmith allows at most 5 in one "
                            "package (more crash the game)")
    assert not (folder / '007.rs2dlc').exists()


def test_five_arrangements_and_vocals_pass_the_check():
    arrs = [{'Case': 'Instrumental'}] * 5 + [{'Case': 'Vocals'}]
    MP.check_arrangements(7, {'id': 'blue'}, arrs)                      # the vocals do not count
    with pytest.raises(MP.TooManyArrangements):
        MP.check_arrangements(7, {'id': 'blue'}, arrs + [{'Case': 'Instrumental'}])


def test_main_exits_with_the_message_on_too_many_arrangements(folder, monkeypatch, capsys):
    def boom(f, lang, suffix):
        raise MP.TooManyArrangements('song 7, package \'blue\': 6 playable arrangements')
    monkeypatch.setattr(MP, 'make_project', boom)
    monkeypatch.setattr(sys, 'argv', ['make_projects.py', '--data', str(folder.parent), '--rs-root', '.',
                                      '--lang', '.', '7'])
    with pytest.raises(SystemExit) as e:
        MP.main()
    assert e.value.code == "cannot write the DLC Builder project: song 7, package 'blue': 6 playable arrangements"


def test_every_written_project_has_at_most_five_playable_arrangements(folder):
    MP.make_project(folder, 'H')
    projects = list(folder.rglob('*.rs2dlc'))
    assert len(projects) > 1
    for p in projects:
        arrs = json.loads(p.read_text(encoding='utf-8'))['Arrangements']
        assert sum(a['Case'] == 'Instrumental' for a in arrs) <= MP.PK.MAX_ARRANGEMENTS


def test_instrumental_exact_entry():
    uid, master = MP.ids('H', 5, 'lead', 'green')
    e = MP.instrumental('H', 5, 'lead', 'Lead', 1, 0, 'lead_base', prefix='p_', package='green')
    assert e == {'Case': 'Instrumental', 'Fields': [{
        'ID': uid, 'XML': 'p_005_lead.xml', 'Name': 'Lead', 'RouteMask': 1, 'Priority': 0,
        'ScrollSpeed': 1.3, 'BassPicked': False, 'Tuning': [0] * 6, 'TuningPitch': 440,
        'BaseTone': 'lead_base', 'Tones': [], 'MasterID': master, 'PersistentID': uid}]}
    # the default package is blue
    d = MP.instrumental('H', 5, 'lead', 'Lead', 1, 0, 'lead_base')['Fields'][0]
    ids_of_d = (d['ID'], d['MasterID'])
    assert ids_of_d == MP.ids('H', 5, 'lead', 'blue')
    assert MP.instrumental('H', 5, 'bass', 'B', 4, 0, 't', tuning=[-2] * 6)['Fields'][0]['Tuning'] == [-2] * 6


def test_vocals_exact_entry():
    uid, master = MP.ids('E', 7, 'vocals', 'green')
    assert MP.vocals('E', 7, prefix='p_', package='green', folder='green') == {'Case': 'Vocals', 'Fields': [{
        'ID': uid, 'XML': 'p_007_vocals_green.xml', 'Japanese': False, 'MasterID': master, 'PersistentID': uid}]}
    uid, master = MP.ids('E', 7, 'vocals')
    assert MP.vocals('E', 7) == {'Case': 'Vocals', 'Fields': [{
        'ID': uid, 'XML': '007_vocals.xml', 'Japanese': False, 'MasterID': master, 'PersistentID': uid}]}


def test_make_preview_command(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(MP.audio, 'ffmpeg_exe', lambda: 'ff')
    monkeypatch.setattr(MP.subprocess, 'run', lambda cmd, *a, **k: calls.append((cmd, a, k)))
    MP.make_preview(tmp_path / 'a.ogg', tmp_path / 'p.wav', 2.0, seconds=5.0)
    cmd, args, kwargs = calls[0]
    assert args == ()
    assert kwargs == {'check': True}
    assert cmd[cmd.index('-af') + 1] == 'afade=t=in:d=1,afade=t=out:st=3.5:d=1.5'


@pytest.fixture
def folder(tmp_path):
    d = tmp_path / '007'
    d.mkdir()
    (d / '007_lead.xml').write_text(
        '<song><title>007 - Dal</title><artistName>Énekeskönyv próba</artistName>'
        '<albumName>Énekeskönyv próba kiadás</albumName><albumYear>2016</albumYear></song>', encoding='utf-8')
    sr = 22050
    y = (0.2 * np.sin(2 * np.pi * 440 * np.arange(sr * 40) / sr)).astype(np.float32)
    AU.encode(d / '007.ogg', np.stack([y, y], axis=1), sr, 'ogg')
    (d / '007_report.json').write_text(json.dumps(
        {'rocksmith_shift_s': 7.5, 'timing': {'verse_spans': [[1.5, 20.0]]}}), encoding='utf-8')
    return d


def test_make_preview(folder, tmp_path):
    out = tmp_path / 'p.wav'
    MP.make_preview(folder / '007.ogg', out, 2.0, seconds=5.0)
    assert AU.duration(out) == pytest.approx(5.0, abs=0.2)


def test_make_project(folder):
    path = MP.make_project(folder, 'H')
    assert path == folder / '007.rs2dlc'
    proj = json.loads(path.read_text(encoding='utf-8'))
    assert proj['DLCKey'] == 'sjjh007'
    assert proj['Title'] == {'Value': '007 - Dal', 'SortValue': '007 - Dal'}
    assert proj['ArtistName']['SortValue'] == 'Enekeskonyv proba'
    assert proj['AlbumName']['Value'] == 'Énekeskönyv próba kiadás'
    assert proj['Year'] == 2016
    assert proj['AlbumArtFile'] == '007_cover.png'
    assert proj['AudioFile']['Path'] == '007.ogg'
    assert proj['AudioFileLength'] == pytest.approx(40.0, abs=0.2)
    assert proj['AudioPreviewFile']['Path'] == '007_preview.wav'
    assert [a['Case'] for a in proj['Arrangements']] == ['Instrumental'] * 4 + ['Vocals']
    assert [a['Fields'][0]['XML'] for a in proj['Arrangements']] == [            # blue: its second (tone-only) lead
        '007_lead.xml', '007_rhythm.xml', '007_rhythm_simple.xml', '007_bass.xml', '007_vocals.xml']   # is skipped
    assert (folder / '007_preview.wav').exists()
    assert AU.duration(folder / '007_preview.wav') == pytest.approx(30.0, abs=0.3)
    # every colour package has its leads (one where the second would be the same lead with another tone), two
    # rhythms, a bass (blue's, the song has no other) and vocals, none of them sharing an ID with another package
    # (Rocksmith would show the shared arrangement in only one of them)
    projects = [proj] + [json.loads((folder / c / f'007{k}.rs2dlc').read_text(encoding='utf-8'))
                         for c, k in (('green', 'g'), ('yellow', 'y'), ('red', 'r'))]
    for p in projects[1:]:
        green = p is projects[1]
        assert [a['Case'] for a in p['Arrangements']] == ['Instrumental'] * (5 if green else 4) + ['Vocals']
        assert p['Arrangements'][0]['Fields'][0]['XML'] == (
            '../007_lead_melody_chords.xml' if green else '../007_lead.xml')   # green's first lead
        assert p['Arrangements'][-2]['Fields'][0]['XML'] == '../007_bass.xml'
    # every catalogue tone is in_project: the base tone of every arrangement is among the project's own tones
    for p, lead in zip(projects, ('lead_clean', 'lead_drive', 'lead_clean', 'lead_twang')):
        assert p['Arrangements'][0]['Fields'][0]['BaseTone'] == lead
        keys = [t['Key'] for t in p['Tones']]
        assert {a['Fields'][0]['BaseTone'] for a in p['Arrangements'][:-1]} == set(keys)
        assert len(keys) == len(set(keys))
    uids = [a['Fields'][0]['PersistentID'] for p in projects for a in p['Arrangements']]
    assert len(uids) == len(set(uids)) == 21


def test_unchanged_project_keeps_its_time_stamp_and_preview(folder):
    path = MP.make_project(folder, 'H')
    preview = folder / '007_preview.wav'
    old = time.time() - 1000
    os.utime(path, (old, old))
    os.utime(preview, (time.time() + 100, time.time() + 100))          # newer than the ogg: not rebuilt
    mtime = preview.stat().st_mtime
    MP.make_project(folder, 'H')
    assert path.stat().st_mtime == pytest.approx(old, abs=1)
    assert preview.stat().st_mtime == mtime
    path.write_text('changed', encoding='utf-8')
    MP.make_project(folder, 'H')
    assert path.read_text(encoding='utf-8').startswith('{')


def test_preview_is_rebuilt_when_the_audio_is_newer(folder):
    MP.make_project(folder, 'H')
    preview = folder / '007_preview.wav'
    os.utime(preview, (1000, 1000))
    MP.make_project(folder, 'H')
    assert preview.stat().st_mtime > 1000


def test_make_project_dlc_suffix_avoids_colliding_with_the_original(folder):
    proj = json.loads(MP.make_project(folder, 'H', dlc_suffix='v2').read_text(encoding='utf-8'))
    assert proj['DLCKey'] == 'sjjh007v2'


def test_project_without_verse_spans_and_short_audio(folder):
    (folder / '007_report.json').write_text(json.dumps({'rocksmith_shift_s': 0, 'timing': {}}), encoding='utf-8')
    proj = json.loads(MP.make_project(folder, 'E').read_text(encoding='utf-8'))
    assert proj['DLCKey'] == 'sjje007'


def test_main_songs_and_all(tmp_path, folder, monkeypatch, capsys):
    root = tmp_path / 'data' / 'rs' / 'H'
    root.mkdir(parents=True)
    (folder.rename(root / '007'))
    (root / 'notasong').mkdir()
    monkeypatch.setattr(sys, 'argv', ['make_projects.py', '--data', str(tmp_path / 'data'), '7'])
    MP.main()
    assert '007.rs2dlc' in capsys.readouterr().out
    monkeypatch.setattr(sys, 'argv', ['make_projects.py', '--data', str(tmp_path / 'data')])
    MP.main()
    assert capsys.readouterr().out.count('.rs2dlc') == 1


def test_main_with_an_alternate_rs_root_and_dlc_suffix(tmp_path, folder, monkeypatch, capsys):
    root = tmp_path / 'data' / 'rs_v2' / 'H'
    root.mkdir(parents=True)
    folder.rename(root / '007')
    monkeypatch.setattr(sys, 'argv', ['make_projects.py', '--data', str(tmp_path / 'data'),
                                      '--rs-root', 'rs_v2', '--dlc-suffix', 'v2', '7'])
    MP.main()
    proj = json.loads((root / '007' / '007.rs2dlc').read_text(encoding='utf-8'))
    assert proj['DLCKey'] == 'sjjh007v2'


def _synthetic(tmp_path, monkeypatch, report, length=100.0):
    """A song folder without real audio: duration is faked and make_preview only records its calls."""
    d = tmp_path / '007'
    d.mkdir()
    (d / '007_lead.xml').write_text('<song><title>Dal</title><artistName>A</artistName>'
                                    '<albumName>B</albumName></song>', encoding='utf-8')
    (d / '007.ogg').write_bytes(b'x')
    (d / '007_report.json').write_text(json.dumps(report, ensure_ascii=False), encoding='utf-8')
    previews = []
    monkeypatch.setattr(MP.audio, 'duration', lambda p: length)
    monkeypatch.setattr(MP, 'make_preview', lambda ogg, out, start: previews.append((ogg, out, start)))
    return d, previews


def test_report_is_read_as_utf8(tmp_path, monkeypatch):
    d, _ = _synthetic(tmp_path, monkeypatch, {'rocksmith_shift_s': 0, 'timing': {}, 'parts': {'bass': {}}, 'x': 'é'})
    seen = []
    orig = MP.Path.read_text

    def spy(self, *a, **k):
        seen.append((self.name, k))
        return orig(self, *a, **k)
    monkeypatch.setattr(MP.Path, 'read_text', spy)
    MP.make_project(d, 'H')
    assert ('007_report.json', {'encoding': 'utf-8'}) in seen


SPANS = {'rocksmith_shift_s': 7.5, 'timing': {'verse_spans': [[1.5, 20.0]]}}


@pytest.mark.parametrize('report, length, expected', [
    (SPANS, 100.0, 9.0),                                                                     # shift + first span start
    ({'rocksmith_shift_s': 3.0, 'timing': {}}, 100.0, 23.0),                                 # default span start 20 s
    ({'rocksmith_shift_s': 3.0, 'timing': {'verse_spans': []}}, 100.0, 23.0),
    (SPANS, 35.0, 5.0),                                                                      # capped to length - 30
    (SPANS, 20.0, 0.0),                                                                      # never negative
])
def test_preview_start(tmp_path, monkeypatch, report, length, expected):
    d, previews = _synthetic(tmp_path, monkeypatch, report, length)
    MP.make_project(d, 'H')
    assert len(previews) == 1
    assert previews[0][2] == pytest.approx(expected)
    assert previews[0][0] == d / '007.ogg'
    assert previews[0][1] == d / '007_preview.wav'


def test_preview_with_equal_time_stamps_is_kept(tmp_path, monkeypatch):
    d, previews = _synthetic(tmp_path, monkeypatch, {'rocksmith_shift_s': 0, 'timing': {}})
    (d / '007_preview.wav').write_bytes(b'p')
    os.utime(d / '007.ogg', (5000, 5000))
    os.utime(d / '007_preview.wav', (5000, 5000))
    MP.make_project(d, 'H')
    assert previews == []
    os.utime(d / '007_preview.wav', (4999, 4999))
    MP.make_project(d, 'H')
    assert len(previews) == 1


def _arr(p):
    return [x['Fields'][0] for x in p['Arrangements']]


def _fields(arrs):
    return [(a['XML'], a['Name'], a['RouteMask'], a['Priority'], a['BaseTone'], a['Tuning'], a['ID']) for a in arrs]


def test_project_arrangements_in_detail(tmp_path, monkeypatch):
    report = {'rocksmith_shift_s': 0, 'timing': {}, 'parts': {
        'bass': {'slot': 'main'}, 'bass_dropd': {'drop_d': True, 'slot': 'bonus'},
        'bass_high': {'drop_d': False, 'slot': 'alternative'}}}
    d, _ = _synthetic(tmp_path, monkeypatch, report)
    blue = json.loads(MP.make_project(d, 'H').read_text(encoding='utf-8'))
    other = {c: json.loads((d / c / f'007{k}.rs2dlc').read_text(encoding='utf-8'))
             for c, k in (('green', 'g'), ('yellow', 'y'), ('red', 'r'))}
    ids = MP.ids
    assert _fields(_arr(blue)[:-1]) == [
        ('007_lead.xml', 0, 1, 0, 'lead_clean', [0] * 6, ids('H', 7, 'lead')[0]),
        ('007_rhythm.xml', 2, 2, 0, 'rhythm_clean', [0] * 6, ids('H', 7, 'rhythm')[0]),
        ('007_rhythm_simple.xml', 2, 2, 2, 'guitar_acoustic', [0] * 6, ids('H', 7, 'rhythm_simple')[0]),
        ('007_bass.xml', 3, 4, 0, 'bass_default', [0] * 6, ids('H', 7, 'bass')[0]),
        ('007_bass_high.xml', 3, 4, 2, 'bass_pick', [0] * 6, ids('H', 7, 'bass_high')[0])]   # 2nd slot: bonus
    # (the lead bonus, the same lead with a 2nd tone, is dropped: two of each would be over PK.MAX_ARRANGEMENTS)
    assert _arr(blue)[-1]['ID'] == ids('H', 7, 'vocals')[0]
    red = _arr(other['red'])
    assert _fields(red[3:5]) == [                         # no walking bass: drop D moves up, the reserve follows
        ('../007_bass_dropd.xml', 3, 4, 0, 'bass_default', [-2, 0, 0, 0, 0, 0], ids('H', 7, 'bass_dropd', 'red')[0]),
        ('../007_bass.xml', 3, 4, 2, 'bass_default', [0] * 6, ids('H', 7, 'bass', 'red')[0])]
    assert _fields(_arr(other['yellow'])[3:5]) == [      # no own variant: yellow plays the bass lines of blue
        ('../007_bass.xml', 3, 4, 0, 'bass_default', [0] * 6, ids('H', 7, 'bass', 'yellow')[0]),
        ('../007_bass_high.xml', 3, 4, 2, 'bass_pick', [0] * 6, ids('H', 7, 'bass_high', 'yellow')[0])]
    assert red[0]['ID'] == ids('H', 7, 'lead', 'red')[0]
    assert red[0]['BaseTone'] == 'lead_twang'
    assert red[-1]['ID'] == ids('H', 7, 'vocals', 'red')[0]
    assert [t['Key'] for t in blue['Tones']] == [
        'lead_clean', 'rhythm_clean', 'guitar_acoustic', 'bass_default', 'bass_pick']
    # the green lead plays the drive tone; every tone the package plays is in its project, in catalogue order
    green = _arr(other['green'])
    assert green[0]['BaseTone'] == 'lead_drive'
    assert [t['Key'] for t in other['green']['Tones']] == [
        'lead_drive', 'rhythm_crunch', 'bass_pick']
    assert [a['Priority'] for a in green[2:4]] == [0, 2]
    assert _fields(green[4:5]) == [                      # green's reserve: the high bass
        ('../007_bass_high.xml', 3, 4, 0, 'bass_pick', [0] * 6, ids('H', 7, 'bass_high', 'green')[0])]
    assert [t['Key'] for t in other['red']['Tones']] == [
        'lead_twang', 'lead_jazz', 'guitar_fingerpick', 'bass_default']    # its lead bonus (clean) is dropped
    # the report names no rhythm, so every rhythm variant counts as built: red plays the inner voices
    assert [(a['XML'], a['BaseTone']) for a in red[1:3]] == [
        ('../007_rhythm_voices.xml', 'guitar_fingerpick'), ('../007_rhythm_voices_bass.xml', 'lead_jazz')]


def test_drop_d_bass_and_slot_priority(tmp_path, monkeypatch):
    # the priority comes from the package's slots (the report's own slot field is not read): drop D is red's second
    report = {'rocksmith_shift_s': 0, 'timing': {}, 'parts': {
        'bass': {'slot': 'main'}, 'bass_walk': {}, 'bass_dropd': {'drop_d': True, 'slot': 'main'}}}
    d, _ = _synthetic(tmp_path, monkeypatch, report)
    MP.make_project(d, 'H')
    red = _arr(json.loads((d / 'red' / '007r.rs2dlc').read_text(encoding='utf-8')))
    drop = [a for a in red if a['XML'] == '../007_bass_dropd.xml']
    assert _fields(drop) == [
        ('../007_bass_dropd.xml', 3, 4, 2, 'bass_default', [-2, 0, 0, 0, 0, 0], MP.ids('H', 7, 'bass_dropd', 'red')[0])]


def test_song_without_a_known_bass_makes_no_package_and_drops_old_colours(tmp_path, monkeypatch):
    d, _ = _synthetic(tmp_path, monkeypatch, {'rocksmith_shift_s': 0, 'timing': {}, 'parts': {'unknown': {}}})
    (d / 'green').mkdir()
    (d / 'green' / 'old.rs2dlc').write_text('x', encoding='utf-8')
    assert MP.make_project(d, 'H') is None
    assert not (d / 'green').exists()
    assert not (d / 'yellow').exists()


def _head(xml):
    import xml.etree.ElementTree as ET
    return ET.fromstring(xml)


def test_write_project_exact_json(tmp_path):
    head = _head('<song><artistName>Énekes</artistName><albumName>Álbum</albumName><albumYear>2020</albumYear></song>')
    ogg, prev = tmp_path / 'a.ogg', tmp_path / 'a_preview.wav'
    path = MP.write_project(tmp_path, 'p.rs2dlc', head, 'H', 7, 'x', 'Címő', [{'k': 1}], ogg, prev, 12.34567, '../',
                            'c.png', [{'t': 1}])
    expected = {
        'Version': '1', 'DLCKey': 'sjjh007x',
        'ArtistName': {'Value': 'Énekes', 'SortValue': 'Enekes'},
        'Title': {'Value': 'Címő', 'SortValue': 'Cimo'},
        'AlbumName': {'Value': 'Álbum', 'SortValue': 'Album'},
        'Year': 2020, 'AlbumArtFile': '../c.png',
        'AudioFile': {'Path': '../a.ogg', 'Volume': -7.0}, 'AudioFileLength': 12.346,
        'AudioPreviewFile': {'Path': '../a_preview.wav', 'Volume': -7.0},
        'IgnoredIssues': [], 'Arrangements': [{'k': 1}], 'Tones': [{'t': 1}],
    }
    raw = path.read_bytes().decode('utf-8').replace('\r\n', '\n')   # Windows text mode writes CRLF
    assert raw == json.dumps(expected, indent=2, ensure_ascii=False)
    assert 'Címő' in raw
    # a missing album year falls back to 2016
    head2 = _head('<song><artistName>A</artistName><albumName>B</albumName></song>')
    p2 = MP.write_project(tmp_path, 'q.rs2dlc', head2, 'H', 7, 'x', 'T', [], ogg, prev, 1.0, '', 'c.png')
    assert json.loads(p2.read_text(encoding='utf-8'))['Year'] == 2016


def test_write_project_keeps_a_crlf_file_with_equal_content(tmp_path):
    head = _head('<song><artistName>A</artistName><albumName>B</albumName></song>')
    ogg, prev = tmp_path / 'a.ogg', tmp_path / 'a_preview.wav'
    path = MP.write_project(tmp_path, 'p.rs2dlc', head, 'H', 7, 'x', 'T', [], ogg, prev, 1.0, '', 'c.png')
    path.write_bytes(path.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
    os.utime(path, (1000, 1000))
    MP.write_project(tmp_path, 'p.rs2dlc', head, 'H', 7, 'x', 'T', [], ogg, prev, 1.0, '', 'c.png')
    assert path.stat().st_mtime == 1000


def _custom_config():
    """The built-in configuration with blue and red only, red renamed to an orange package in its own folder that
    plays the drive lead tone."""
    from sjjrs import packages as PK
    cfg = PK.default()
    blue, red = cfg['packages'][0], cfg['packages'][3]
    red.update(id='orange', colour='orange', folder='orange', dlc_suffix='o',
               title_suffix={'H': ' [narancs]', 'E': ' [orange]', 'X': ' [Orange]'},
               lead=[PK.entry('lead', 'lead_drive')], rhythm=[PK.entry('rhythm_finger'), PK.entry('rhythm')],
               bass=[PK.entry('bass_walk'), PK.entry('bass_dropd')])
    cfg['packages'] = [blue, red]
    PK.validate(cfg)
    return cfg


def test_a_custom_configuration_makes_its_packages_and_removes_the_others(tmp_path, monkeypatch):
    report = {'rocksmith_shift_s': 0, 'timing': {}, 'parts': {
        'lead': {}, 'rhythm': {}, 'rhythm_simple': {}, 'rhythm_finger': {}, 'bass': {}, 'bass_dropd': {'drop_d': True}}}
    d, _ = _synthetic(tmp_path, monkeypatch, report)
    for old in ('green', 'red', 'chords', 'keep'):
        (d / old).mkdir()
    (d / 'red' / '007r.rs2dlc').write_text('x', encoding='utf-8')     # red: a package the configuration lost
    (d / 'green' / '007g.rs2dlc').write_text('x', encoding='utf-8')
    (d / 'keep' / 'notes.txt').write_text('x', encoding='utf-8')        # not a package folder: left alone
    (d / '007g.rs2dlc').write_text('x', encoding='utf-8')               # a project of an earlier layout in the song folder
    path = MP.make_project(d, 'E', cfg=_custom_config())
    assert path == d / '007.rs2dlc'
    assert sorted(p.name for p in d.iterdir() if p.is_dir()) == ['keep', 'orange']
    assert not (d / '007g.rs2dlc').exists()
    orange = json.loads((d / 'orange' / '007o.rs2dlc').read_text(encoding='utf-8'))
    assert orange['DLCKey'] == 'sjje007o'
    assert orange['Title']['Value'] == 'Dal [orange]'
    assert orange['AlbumArtFile'] == '../007_cover_orange.png'
    assert _fields(_arr(orange)[:-1]) == [
        ('../007_lead.xml', 0, 1, 0, 'lead_drive', [0] * 6, MP.ids('E', 7, 'lead', 'orange')[0]),
        ('../007_rhythm_finger.xml', 2, 2, 0, 'guitar_fingerpick', [0] * 6, MP.ids('E', 7, 'rhythm_finger', 'orange')[0]),
        ('../007_rhythm.xml', 2, 2, 2, 'rhythm_clean', [0] * 6, MP.ids('E', 7, 'rhythm', 'orange')[0]),
        ('../007_bass_dropd.xml', 3, 4, 0, 'bass_default', [-2, 0, 0, 0, 0, 0],
         MP.ids('E', 7, 'bass_dropd', 'orange')[0])]
    assert _arr(orange)[-1]['XML'] == '../007_vocals_orange.xml'
    # only the tones the package plays, in catalogue order, each under its base tone name
    assert [t['Key'] for t in orange['Tones']] == ['lead_drive', 'rhythm_clean', 'guitar_fingerpick', 'bass_default']
    assert orange['Tones'][0]['GearList']['PrePedal1']['Key'] == 'Pedal_GermaniumDrive'


def test_the_same_variant_twice_with_two_tones_is_played_once(tmp_path, monkeypatch):
    # decision of 2026-12-19: a tone-only entry is skipped like an equivalent one (packages.slot_entries)
    from sjjrs import packages as PK
    cfg = _custom_config()
    cfg['packages'][1]['lead'] = [PK.entry('lead', 'lead_twang'), PK.entry('lead', 'lead_clean')]
    report = {'rocksmith_shift_s': 0, 'timing': {}, 'parts': {'lead': {}, 'rhythm': {}, 'bass': {}}}
    d, _ = _synthetic(tmp_path, monkeypatch, report)
    MP.make_project(d, 'E', cfg=cfg)
    orange = json.loads((d / 'orange' / '007o.rs2dlc').read_text(encoding='utf-8'))
    leads = [f for f in _fields(_arr(orange)[:-1]) if f[0] == '../007_lead.xml']
    assert [(f[0], f[3], f[4]) for f in leads] == [('../007_lead.xml', 0, 'lead_twang')]
    assert [f[6] for f in leads] == [MP.ids('E', 7, 'lead', 'orange')[0]]
    assert 'lead_twang' in {t['Key'] for t in orange['Tones']}


def test_the_two_beat_and_arpeggio_basses_get_their_own_tones(tmp_path, monkeypatch):
    from sjjrs import packages as PK
    cfg = _custom_config()
    cfg['packages'][1]['bass'] = [PK.entry('bass_boomchick'), PK.entry('bass_arp')]
    report = {'rocksmith_shift_s': 0, 'timing': {}, 'parts': {
        'lead': {}, 'rhythm': {}, 'bass': {}, 'bass_boomchick': {}, 'bass_arp': {}}}
    d, _ = _synthetic(tmp_path, monkeypatch, report)
    MP.make_project(d, 'E', cfg=cfg)
    orange = json.loads((d / 'orange' / '007o.rs2dlc').read_text(encoding='utf-8'))
    basses = [f for f in _fields(_arr(orange)[:-1]) if f[2] == 4]
    assert basses == [
        ('../007_bass_boomchick.xml', 3, 4, 0, 'bass_twobeat', [0] * 6, MP.ids('E', 7, 'bass_boomchick', 'orange')[0]),
        ('../007_bass_arp.xml', 3, 4, 2, 'bass_round', [0] * 6, MP.ids('E', 7, 'bass_arp', 'orange')[0])]
    assert {'bass_twobeat', 'bass_round'} <= {t['Key'] for t in orange['Tones']}


def test_the_new_bass_and_rhythm_variants_get_their_instrument_and_default_tone():
    # the type, route and tuning come from the registry's instrument, the base tone from
    # the entry's (default) tone; none of the six plays drop D
    from sjjrs import packages as PK
    from sjjrs import variants as VR
    cfg = PK.default()
    slots = {'lead': [], 'rhythm': [PK.entry('rhythm_walk_comp'), PK.entry('rhythm_walk_expr')],
             'bass': [PK.entry('bass_arp_high_expr'), PK.entry('bass_walk_expr')]}
    more = {'lead': [], 'rhythm': [], 'bass': [PK.entry('bass_arp_expr'), PK.entry('bass_arp_high')]}
    package = {'id': 'blue', 'folder': ''}
    arrs = [x['Fields'][0] for x in (*MP.package_arrangements('H', 5, cfg, package, slots, {})[:-1],
                                     *MP.package_arrangements('H', 5, cfg, package, more, {})[:-1])]
    keys = ['rhythm_walk_comp', 'rhythm_walk_expr', 'bass_arp_high_expr', 'bass_walk_expr', 'bass_arp_expr',
            'bass_arp_high']
    for a, k in zip(arrs, keys, strict=True):
        v = VR.VARIANTS[k]
        assert a['XML'] == f'005_{k}.xml'
        name, route_mask = MP.INSTRUMENT[v.instrument]
        assert a['Name'] == name
        assert a['RouteMask'] == route_mask
        assert a['Tuning'] == [0] * 6
        assert a['BaseTone'] == cfg['tones'][v.tone]['base_tone']
    assert [a['Priority'] for a in arrs] == [MP.PRIORITY_MAIN, MP.PRIORITY_BONUS] * 3


def test_a_lead_twice_keeps_the_first_ids_and_numbers_the_second():
    # resolve() no longer gives a variant twice (tone-only fillers are skipped); package_arrangements still numbers a
    # repeated one, so that a slot list made by hand can never share an ID
    from sjjrs import packages as PK
    cfg = _custom_config()
    package = cfg['packages'][0]
    pid = package['id']
    slots = {'lead': [PK.entry('lead', 'lead_clean'), PK.entry('lead', 'guitar_12string')],
             'rhythm': [PK.entry('rhythm')], 'bass': [PK.entry('bass')]}
    leads = [x['Fields'][0] for x in MP.package_arrangements('E', 7, cfg, package, slots, {})[:2]]
    assert [a['XML'] for a in leads] == ['007_lead.xml', '007_lead.xml']
    assert [a['BaseTone'] for a in leads] == ['lead_clean', 'guitar_12string']
    assert [a['Priority'] for a in leads] == [MP.PRIORITY_MAIN, MP.PRIORITY_BONUS]
    assert leads[0]['PersistentID'] == MP.ids('E', 7, 'lead', pid)[0]          # unchanged
    assert leads[1]['PersistentID'] == MP.ids('E', 7, 'lead#2', pid)[0]
    assert leads[0]['MasterID'] != leads[1]['MasterID']


def test_a_package_folder_of_a_song_that_no_longer_gets_it_is_removed(tmp_path, monkeypatch):
    cfg = _custom_config()
    from sjjrs import packages as PK
    cfg['packages'][1]['bass'] = [PK.entry('bass_dropd')]
    cfg['packages'][0]['bass'] = [PK.entry('bass_walk')]          # no bass for blue: orange's is the fallback
    d, _ = _synthetic(tmp_path, monkeypatch, {'rocksmith_shift_s': 0, 'timing': {}, 'parts': {'bass': {}}})
    assert MP.make_project(d, 'H', cfg=cfg) is None
    (d / 'orange').mkdir()
    (d / '007.rs2dlc').write_text('x', encoding='utf-8')
    assert MP.make_project(d, 'H', cfg=cfg) is None
    assert not (d / 'orange').exists()
    assert not (d / '007.rs2dlc').exists()


@pytest.mark.parametrize('made, expected', [
    ({}, {'bass', 'lead', 'rhythm', 'rhythm_simple'}),                   # the first version: one bass, every guitar part
    ({'bass': {}, 'bass_high': {}}, {'bass', 'bass_high', 'lead', 'rhythm_power'}),
    ({'lead': {}, 'rhythm': {}, 'bass': {}}, {'lead', 'rhythm', 'bass'}),   # a complete report is taken as it is
])
def test_available_variants(made, expected):
    got = MP.PK.available(made)
    assert set(got) >= expected
    if 'rhythm' in made:
        assert set(got) == expected


def test_project_uses_the_loaded_configuration_once(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(MP, '_PACKAGES', None)
    monkeypatch.setattr(MP.PK, 'load', lambda: calls.append(1) or _custom_config())
    d, _ = _synthetic(tmp_path, monkeypatch, {'rocksmith_shift_s': 0, 'timing': {}, 'parts': {'bass': {}}})
    MP.make_project(d, 'H')
    MP.make_project(d, 'H')
    assert calls == [1]
    assert (d / 'orange' / '007o.rs2dlc').exists()
    assert not (d / 'green').exists()


def test_a_package_the_song_does_not_get_does_not_stop_the_later_ones(folder, monkeypatch):
    real = MP.PK.resolve
    resolved = real(MP.package_config(), MP.PK.available({}))
    assert len(resolved) > 1
    first = next(iter(resolved))
    monkeypatch.setattr(MP.PK, 'resolve', lambda cfg, available: {k: v for k, v in real(cfg, available).items()
                                                                  if k != first})
    written = MP.make_project(folder, 'H')
    assert written is not None
    assert len(list(folder.rglob('*.rs2dlc'))) == len(resolved) - 1


def test_stale_package_folders_are_removed_tolerating_errors(tmp_path, monkeypatch):
    stale = tmp_path / 'old'
    stale.mkdir()
    (stale / '007.rs2dlc').write_text('{}')
    calls = []
    monkeypatch.setattr(MP.shutil, 'rmtree', lambda path, **kw: calls.append((path, kw)))
    MP._remove_stale_packages(tmp_path, 7, {'packages': []}, [])
    assert calls == [(stale, {'ignore_errors': True})]


from old_layout import use_old_layout as _use_old_layout  # noqa: E402


@pytest.fixture(autouse=True)
def _old_package_layout(monkeypatch):
    """These tests were written for the package layout before 2026-12-19 (tests/old_layout.py)."""
    _use_old_layout(monkeypatch)
