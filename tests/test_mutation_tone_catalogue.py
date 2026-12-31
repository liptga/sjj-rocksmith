"""Mutation-killing tests of tools/tone_catalogue.py (nudge details, build defaults, write_tones format)."""

import json
import re
from pathlib import Path

import pytest

import tone_catalogue as tc

WIDE = {'A': (0, 100), 'B': (0, 100)}


def test_default_gear_data_default_path(monkeypatch):
    monkeypatch.delenv('RS2014NET', raising=False)
    assert tc.default_gear_data() == tc.REPO / 'data' / 'rs2014net' / 'Rocksmith2014.NET' / tc.GEAR_DATA_REL


def test_volume_rounded_to_six_places():
    assert tc._nudge_volume(-12.3456789) == -12.245679


def test_nudge_first_knob_skips_unknown_and_short_keys_and_keeps_looking():
    knobs = {'A': 5, 'B': 5, 'C': 5}
    tc._nudge_first_knob(knobs, {'B': (0, 100), 'C': (0, 100)})   # 'A' unknown -> skipped, not a stop
    assert knobs == {'A': 5, 'B': 6, 'C': 5}
    knobs = {'A': 5, 'B': 5}
    tc._nudge_first_knob(knobs, {'A': (0, 3), 'B': (0, 100)})     # 'A' too short -> skipped, not a stop
    assert knobs == {'A': 5, 'B': 6}


def test_nudge_first_knob_range_is_a_width_not_a_sum_and_boundary_counts():
    knobs = {'A': 22}
    tc._nudge_first_knob(knobs, {'A': (20, 25)})     # width 5 < MIN_KNOB_RANGE, though low + high is large
    assert knobs == {'A': 22}
    knobs = {'A': 3}
    tc._nudge_first_knob(knobs, {'A': (0, tc.MIN_KNOB_RANGE)})   # width exactly MIN_KNOB_RANGE is wide enough
    assert knobs == {'A': 4}


def test_nudge_first_knob_up_down_at_max():
    rng = {'A': (0, 10)}
    knobs = {'A': 9}
    tc._nudge_first_knob(knobs, rng)                 # +1 reaches the max exactly: allowed
    assert knobs == {'A': 10}
    knobs = {'A': 10}
    tc._nudge_first_knob(knobs, rng)                 # +1 would pass the max: -1
    assert knobs == {'A': 9}
    knobs = {'A': 8}
    tc._nudge_first_knob(knobs, rng)
    assert knobs == {'A': 9}


def _records(official_tone):
    return [{'psarc': 'songs.psarc', 'tone': dict(official_tone, Name=row[3])} for row in tc.TABLE]


def test_build_copies_descriptors_separator_and_defaults():
    full = {'GearList': {}, 'ToneDescriptors': ['$[1]X'], 'NameSeparator': ' / ', 'Volume': -5.0}
    gear = tc.build(_records(full), WIDE)['bass_mellow']['gear']
    assert gear['ToneDescriptors'] == ['$[1]X']
    assert gear['NameSeparator'] == ' / '
    assert gear['Volume'] == pytest.approx(-4.9)
    bare = tc.build(_records({'GearList': {}}), WIDE)['bass_mellow']['gear']
    assert bare['ToneDescriptors'] == []
    assert bare['NameSeparator'] == ' - '
    assert bare['Volume'] == 0.0


def test_write_tones_format_and_encoding(tmp_path, monkeypatch):
    path = tmp_path / 'p.json'
    path.write_text(json.dumps({'packages': {'á': 1}, 'tones': {'old': 1}}), encoding='utf-8')
    seen = []
    orig_read, orig_write = Path.read_text, Path.write_text

    def read_text(self, *a, **kw):
        seen.append(('r', kw.get('encoding')))
        return orig_read(self, *a, **kw)

    def write_text(self, data, *a, **kw):
        seen.append(('w', kw.get('encoding')))
        return orig_write(self, data, *a, **kw)

    monkeypatch.setattr(Path, 'read_text', read_text)
    monkeypatch.setattr(Path, 'write_text', write_text)
    tc.write_tones(path, {'t': {'x': 'é'}})
    assert seen == [('r', 'utf-8'), ('w', 'utf-8')]
    assert orig_read(path, encoding='utf-8') == ('{\n  "packages": {\n    "á": 1\n  },\n  "tones": {\n'
                                                 '    "t": {\n      "x": "é"\n    }\n  }\n}\n')


def test_main_help_texts(monkeypatch, capsys):
    monkeypatch.setenv('COLUMNS', '300')
    with pytest.raises(SystemExit):
        tc.main(['--help'])
    out = ' '.join(capsys.readouterr().out.split())
    for text in ('Build the built-in tone catalogue from official Rocksmith tones.', 'output JSON of rs_tones.py',
                 "DLC Builder's tone_gear_data.json (default: in the Rocksmith2014.NET clone)",
                 'package configuration file whose tones section is replaced'):
        assert re.search(r'(?<!\S)' + re.escape(text) + r'(?!\S)', out), text   # whole words: no XX... padding


def _cli(tmp_path):
    tones = tmp_path / 'tones.json'
    tones.write_text(json.dumps([{'psarc': 'songs.psarc', 'tone': {'Name': row[3]}} for row in tc.TABLE]),
                     encoding='utf-8')
    gear = tmp_path / 'gear.json'
    gear.write_text('[]', encoding='utf-8-sig')
    return tones, gear


def test_main_default_gear_data_used_without_option(tmp_path, monkeypatch, capsys):
    tones, gear = _cli(tmp_path)
    monkeypatch.setattr(tc, 'default_gear_data', lambda: gear)
    assert tc.main([str(tones)]) == 0
    assert list(json.loads(capsys.readouterr().out)) == [row[0] for row in tc.TABLE]


def test_main_reads_files_with_explicit_encodings(tmp_path, monkeypatch):
    tones, gear = _cli(tmp_path)
    seen = {}
    real = Path.read_text

    def spy(self, *a, **kw):
        seen[self.name] = kw.get('encoding')
        return real(self, *a, **kw)

    monkeypatch.setattr(Path, 'read_text', spy)
    tc.main([str(tones), '--gear-data', str(gear)])
    assert seen == {'tones.json': 'utf-8', 'gear.json': 'utf-8-sig'}


def test_main_output_exact(tmp_path, capsys):
    tones, gear = _cli(tmp_path)
    cfg = tmp_path / 'p.json'
    cfg.write_text('{}', encoding='utf-8')
    tc.main([str(tones), '--gear-data', str(gear)])
    printed = capsys.readouterr().out
    assert printed == json.dumps(json.loads(printed), indent=2) + '\n'
    tc.main([str(tones), '--gear-data', str(gear), '--write', str(cfg)])
    assert capsys.readouterr().out == f'{len(tc.TABLE)} tones -> {cfg}\n'
