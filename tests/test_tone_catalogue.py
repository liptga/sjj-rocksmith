"""Tests of tools/tone_catalogue.py (the built-in tone catalogue builder)."""

import json

import pytest

import tone_catalogue as tc

RANGES = {'Amp_X_Gain': (1, 100), 'Amp_X_Bass': (0, 100), 'Amp_X_Switch': (0, 1), 'Ped_Y_Mix': (0, 100)}


def _gear(volume='-12.5'):
    return {'GearList': {'Amp': {'Type': 'Amps', 'Key': 'Amp_X',
                                 'KnobValues': {'Amp_X_Gain': 40, 'Amp_X_Bass': 100, 'Amp_X_Switch': 0}},
                         'Cabinet': {'Type': 'Cabinets', 'Key': 'Cab', 'KnobValues': {}},
                         'PrePedal1': None,
                         'PrePedal2': {'Type': 'Pedals', 'Key': 'Ped_Y', 'KnobValues': {'Ped_Y_Mix': 7}},
                         'PostPedal1': {'Type': 'Pedals', 'Key': 'Ped_Z', 'KnobValues': {'Ped_Z_Unknown': 3}}},
            'ToneDescriptors': ['$[35720]CLEAN'], 'NameSeparator': ' - ', 'Volume': volume,
            'Key': 'src', 'Name': 'src'}


def test_nudge_moves_first_long_range_knob_and_volume():
    gear = _gear()
    out = tc.nudge(gear, RANGES)
    amp = out['GearList']['Amp']['KnobValues']
    # sorted by name: Amp_X_Bass is first and at its max -> -1; the others stay
    assert amp == {'Amp_X_Gain': 40, 'Amp_X_Bass': 99, 'Amp_X_Switch': 0}
    assert out['GearList']['PrePedal2']['KnobValues'] == {'Ped_Y_Mix': 8}
    assert out['GearList']['PostPedal1']['KnobValues'] == {'Ped_Z_Unknown': 3}  # not in the ranges: skipped
    assert out['Volume'] == pytest.approx(-12.4)
    assert isinstance(out['Volume'], float)
    assert gear['Volume'] == '-12.5'
    assert gear['GearList']['Amp']['KnobValues']['Amp_X_Bass'] == 100  # a copy


def test_nudge_skips_short_range_knob():
    gear = {'GearList': {'Amp': {'KnobValues': {'Amp_X_Switch': 0, 'Amp_X_Gain': 50}}}, 'Volume': -3}
    out = tc.nudge(gear, RANGES)
    assert out['GearList']['Amp']['KnobValues'] == {'Amp_X_Switch': 0, 'Amp_X_Gain': 51}


def test_nudge_drops_an_empty_knob_key():
    gear = {'GearList': {'Amp': {'KnobValues': {'': 64, 'Amp_X_Gain': 50}}}}
    out = tc.nudge(gear, RANGES)
    assert out['GearList']['Amp']['KnobValues'] == {'Amp_X_Gain': 51}
    assert '' in gear['GearList']['Amp']['KnobValues']   # the source stays untouched


def test_nudge_clamps_a_knob_outside_its_range():
    gear = {'GearList': {'Amp': {'KnobValues': {'Amp_X_Switch': 2, 'Amp_X_Gain': 0, 'Amp_X_Bass': 50}}}}
    out = tc.nudge(gear, RANGES)
    # Switch 2 -> 1 and Gain 0 -> 1 (clamped into their ranges); Bass sorts first by name and gets the nudge
    assert out['GearList']['Amp']['KnobValues'] == {'Amp_X_Switch': 1, 'Amp_X_Gain': 1, 'Amp_X_Bass': 51}
    assert gear['GearList']['Amp']['KnobValues']['Amp_X_Switch'] == 2   # the source stays untouched


def test_nudge_volume_never_above_zero():
    assert tc.nudge({'Volume': 0}, {})['Volume'] == 0.0
    assert tc.nudge({'Volume': '-0.05'}, {})['Volume'] == 0.0
    assert tc.nudge({'Volume': 2}, {})['Volume'] == 0.0
    assert tc.nudge({'Volume': -19.5}, {})['Volume'] == -19.4
    assert 'Volume' not in tc.nudge({'GearList': {}}, {})


def _records(extra=()):
    records = list(extra)
    for _, _, _, source, _, _ in tc.TABLE:
        gear = _gear()
        gear['Name'] = gear['Key'] = source
        gear['IsCustom'] = False
        records.append({'psarc': 'songs.psarc', 'song': 'x', 'tone': gear})
    return records


def test_build_entries_in_table_order():
    cat = tc.build(_records(), RANGES)
    assert list(cat) == [row[0] for row in tc.TABLE]
    entry = cat['bass_mellow']
    assert entry['instrument'] == 'bass'
    assert cat['lead_clean']['instrument'] == 'guitar'
    assert entry['base_tone'] == 'bass_mellow'
    assert entry['in_project'] is True
    assert entry['title'] == 'Soft, warm bass'
    assert entry['description'].startswith('A vintage valve bass head')
    assert entry['style'] == '60s soul pop'
    assert entry['label'] == {'H': 'lágy', 'E': 'mellow', 'X': 'weich'}
    gear = entry['gear']
    assert set(gear) == {'GearList', 'ToneDescriptors', 'NameSeparator', 'Volume', 'Key', 'Name'}
    assert gear['Key'] == 'bass_mellow'
    assert gear['Name'] == 'Bass Mellow'
    assert gear['Volume'] == pytest.approx(-12.4)
    assert gear['GearList']['Amp']['KnobValues']['Amp_X_Bass'] == 99
    assert set(tc.DESCRIPTIONS) == {row[0] for row in tc.TABLE}
    assert len(tc.TABLE) == 22
    assert [row[0] for row in tc.TABLE[-2:]] == ['bass_twobeat', 'bass_round']
    assert cat['bass_twobeat']['label'] == {'H': 'country', 'E': 'country', 'X': 'Country'}
    assert cat['bass_round']['description'].endswith('Style: 80s pop rock.')


def test_build_official_source_wins_over_custom():
    custom = _gear(volume='-1')
    custom['Name'] = 'ForAFool_clean'
    custom['GearList']['Amp']['Key'] = 'Amp_Custom'
    records = _records([{'psarc': 'someone_cdlc_p_v1.psarc', 'tone': custom},
                        {'psarc': 'fake_m.psarc', 'tone': custom}])
    cat = tc.build(records, RANGES)
    assert cat['lead_clean']['gear']['GearList']['Amp']['Key'] == 'Amp_X'
    # an official DLC file counts too
    official = _gear(volume='-5')
    official['Name'] = 'ForAFool_clean'
    cat = tc.build([{'psarc': 'C:/game/dlc/forafool_p.psarc', 'tone': official}] + _records(), RANGES)
    assert cat['lead_clean']['gear']['Volume'] == pytest.approx(-4.9)


def test_build_missing_source_raises():
    records = [r for r in _records() if r['tone']['Name'] != 'Everlong_bass']
    records.append({'psarc': 'custom.psarc', 'tone': {'Name': 'Everlong_bass'}})
    with pytest.raises(tc.CatalogueError, match='Everlong_bass'):
        tc.build(records, RANGES)


def test_knob_ranges_and_default_gear_data(monkeypatch, tmp_path):
    data = [{'Key': 'Amp_X', 'Knobs': [{'Key': 'Amp_X_Gain', 'MinValue': 1, 'MaxValue': 100}]},
            {'Key': 'Cab', 'Knobs': None}]
    assert tc.knob_ranges(data) == {'Amp_X_Gain': (1, 100)}
    monkeypatch.setenv('RS2014NET', str(tmp_path))
    assert tc.default_gear_data() == tmp_path / tc.GEAR_DATA_REL
    monkeypatch.delenv('RS2014NET')
    assert tc.default_gear_data().parts[-6:-4] == ('rs2014net', 'Rocksmith2014.NET')


def _cli_files(tmp_path, records):
    tones = tmp_path / 'tones.json'
    tones.write_text(json.dumps(records), encoding='utf-8')
    gear = tmp_path / 'gear.json'
    gear.write_text(json.dumps([{'Key': 'Amp_X', 'Knobs': [
        {'Key': k, 'MinValue': lo, 'MaxValue': hi} for k, (lo, hi) in RANGES.items()]}]), encoding='utf-8-sig')
    return tones, gear


def test_main_prints_and_writes(tmp_path, capsys):
    tones, gear = _cli_files(tmp_path, _records())
    assert tc.main([str(tones), '--gear-data', str(gear)]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert list(printed) == [row[0] for row in tc.TABLE]
    config = tmp_path / 'packages.json'
    config.write_text(json.dumps({'_comment': 'c', 'tones': {'old': {}}, 'packages': [1]}), encoding='utf-8')
    assert tc.main([str(tones), '--gear-data', str(gear), '--write', str(config)]) == 0
    written = json.loads(config.read_text(encoding='utf-8'))
    assert list(written) == ['_comment', 'tones', 'packages']
    assert written['packages'] == [1]
    assert written['tones'] == printed
    assert 'lágy' in config.read_text(encoding='utf-8')


def test_main_missing_source(tmp_path, capsys):
    tones, gear = _cli_files(tmp_path, [])
    assert tc.main([str(tones), '--gear-data', str(gear)]) == 1
    assert 'ForAFool_clean' in capsys.readouterr().err
