"""The compare rules of tests/regress_rs.py on tmp_path folders (no real data)."""
import json

import regress_rs as RR


def ogg_page(serial, crc, body=b'abc'):
    """A minimal Ogg page: header fields at their real offsets, one segment holding `body`."""
    head = b'OggS' + bytes(10) + serial + bytes(4) + crc + bytes([1, len(body)])
    return head + body


def write(root, rel, data):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data if isinstance(data, bytes) else data.encode('utf-8'))


def test_skipped_names():
    assert RR.skipped('017_report.json')
    assert RR.skipped('summary.md')
    assert RR.skipped('summary.json')
    assert RR.skipped('index.html')
    assert not RR.skipped('017_paragraph_notes.json')
    assert not RR.skipped('RESULTS.md')


def test_kept_names():
    for name in ('017_lead.xml', '017_lead_expr.xml', '017_bass_melody_chords.xml', '017.ogg', '017_preview.wav',
                 '017_beatmap.csv', '017_cover.png', '017_cover_green.png', '017_cover_purple.png'):
        assert RR.kept(name), name
    for name in ('017_vocals.xml', '017_vocals_green.xml', '017.rs2dlc', '017g.rs2dlc', '017_paragraph_notes.json',
                 'RESULTS.md', '017_report.json', 'lead.xml', '017_cover.jpg', '017_beatmap.csv.bak'):
        assert not RR.kept(name), name


def test_ogg_masked_blanks_serial_and_crc_of_every_page():
    a = ogg_page(b'1111', b'2222') + ogg_page(b'1111', b'3333', b'xy')
    b = ogg_page(b'9999', b'8888') + ogg_page(b'9999', b'7777', b'xy')
    assert a != b
    assert RR.ogg_masked(a) == RR.ogg_masked(b)
    assert RR.ogg_masked(ogg_page(b'1111', b'2222', b'abc')) != RR.ogg_masked(ogg_page(b'1111', b'2222', b'abd'))
    assert RR.ogg_masked(b'not an ogg') == b'not an ogg'


def test_compare_rules(tmp_path):
    base, check = tmp_path / 'base', tmp_path / 'check'
    for root, date, tone, png, serial in ((base, '01-01-2026 10:00', 'a', b'P1', b'1111'),
                                          (check, '26-11-2026 12:34', 'a', b'P1', b'5555')):
        write(root, '017/017_lead.xml', f'<song><lastConversionDateTime>{date}</lastConversionDateTime><x/></song>')
        write(root, '017/green/017g.rs2dlc', json.dumps({'a': 1, 'Tone': tone}, indent=2 if root is base else None))
        write(root, '017/017_cover.png', png)
        write(root, '017/017.ogg', ogg_page(serial, b'0000'))
        write(root, '017/017_report.json', root.name)
        write(root, 'summary.md', root.name)
    write(base, '017/017_beatmap.csv', '1,2\n')
    write(check, '017/017_beatmap.csv', '1,3\n')
    write(base, '017/017_bass.xml', '<song><a/></song>')
    write(check, '017/017_bass.xml', '<song><b/></song>')
    write(base, '017/017_cover_red.png', b'R')
    write(check, '017/017_bass_new.xml', '<song/>')
    write(check, '017/purple/017p.rs2dlc', '{}')
    write(base, '017/017_vocals.xml', '<vocals><a/></vocals>')
    write(check, '017/017_vocals.xml', '<vocals><b/></vocals>')
    write(base, '017/017_vocals_red.xml', '<vocals/>')
    write(check, '017/017_cover_purple.png', b'P')
    write(check, '017/017_vocals_purple.xml', '<vocals/>')
    changed, missing, new, on_purpose = RR.compare(base, check)
    assert changed == ['017/017_bass.xml', '017/017_beatmap.csv']
    assert missing == ['017/017_cover_red.png']
    assert new == ['017/017_bass_new.xml', '017/017_cover_purple.png']
    assert on_purpose == ['017/017_vocals.xml', '017/017_vocals_purple.xml', '017/017_vocals_red.xml',
                          '017/purple/017p.rs2dlc']


def test_changed_projects_are_on_purpose(tmp_path):
    base, check = tmp_path / 'base', tmp_path / 'check'
    write(base, '017/017.rs2dlc', '{"Tones": ["bass_base"]}')
    write(check, '017/017.rs2dlc', '{"Tones": ["bass_default"]}')
    write(base, '017/017_lead.xml', '<song/>')
    write(check, '017/017_lead.xml', '<song/>')
    assert RR.compare(base, check) == ([], [], [], ['017/017.rs2dlc'])


def test_rs2dlc_compared_as_json(tmp_path):
    a, b = tmp_path / 'a.rs2dlc', tmp_path / 'b.rs2dlc'
    a.write_text('{"x": [1, 2]}', encoding='utf-8')
    b.write_text('{"x": [2, 1]}', encoding='utf-8')
    assert not RR.same_file(a, b)


def test_compare_without_a_check_folder(tmp_path):
    write(tmp_path / 'base', '017/017_lead.xml', '<song/>')
    write(tmp_path / 'base', '017/017_vocals.xml', '<vocals/>')
    assert RR.compare(tmp_path / 'base', tmp_path / 'none') == ([], ['017/017_lead.xml'], [],
                                                               ['017/017_vocals.xml'])


def test_report_exit_codes():
    lines = []
    assert RR.report([], [], ['a'], ['v'], lines.append) == 0
    assert lines == ['changed: 0', 'missing: 0', 'new: 1', '  a', 'changed on purpose (not compared): 1', '  v',
                     'OK: the compared baseline files are unchanged']
    assert RR.report(['c'], [], [], [], lambda s: None) == 1
    assert RR.report([], ['m'], [], [], lambda s: None) == 1
    assert RR.report([], [], [], ['v', 'w'], lambda s: None) == 0


def test_regenerate_uses_the_default_packages(tmp_path):
    calls = []
    RR.regenerate(tmp_path, (17, 160), lambda cmd, **k: calls.append((cmd, k)))
    (rs, rs_k), (mp, mp_k) = calls
    assert rs[1].endswith('sjj_rs.py')
    assert rs[2:] == ['17', '160', '--lang', 'H', '--out', str(tmp_path / 'rs'),
                                                      '--no-check-audio', '--force']
    assert mp[1].endswith('make_projects.py')
    assert mp[2:] == ['17', '160', '--lang', 'H', '--data', str(tmp_path)]
    assert rs_k['env'][RR.PACKAGES_DEFAULT_ENV] == '1'
    assert mp_k['env'][RR.PACKAGES_DEFAULT_ENV] == '1'
    assert rs_k['check']
    assert mp_k['check']


def test_main(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(RR, 'BASELINE', tmp_path / 'base')
    monkeypatch.setattr(RR, 'CHECK', tmp_path / 'check')
    assert RR.main(['--compare']) == 2
    write(tmp_path / 'base', 'rs/H/017/017_lead.xml', '<song/>')
    write(tmp_path / 'check', 'rs/H/017/017_lead.xml', '<song/>')
    regen = []
    monkeypatch.setattr(RR, 'regenerate', lambda: regen.append(1))
    assert RR.main(['--compare']) == 0
    assert not regen
    assert RR.main([]) == 0
    assert regen == [1]
    assert 'OK' in capsys.readouterr().out
