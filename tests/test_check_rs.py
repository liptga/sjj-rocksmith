import re
import shutil
import sys
from fractions import Fraction as Fr

import pytest

import check_rs
from conftest import make_plan, module_scope
from sjjrs import arrange as AR
from sjjrs import rsxml


@pytest.fixture(scope=module_scope)
def folder(tmp_path_factory, song):
    """A song folder like sjj_rs.py writes it: lead, rhythm, bass, vocals and an ogg."""
    d = tmp_path_factory.mktemp('rsout') / '001'
    d.mkdir()
    tl = rsxml.Timeline(song, make_plan(song))
    for key, part, path in (('lead', AR.build_lead(song), 'lead'), ('rhythm', AR.build_rhythm(song, False), 'rhythm'),
                            ('bass', AR.build_bass(song), 'bass')):
        (d / f'001_{key}.xml').write_text(
            rsxml.instrument_xml(part, tl, song, 1, 'Dal', key.capitalize(), path), encoding='utf-8')
    items = [(0.0, 1.0, 'la'), (1.0, 2.0, 'le+')]
    (d / '001_vocals.xml').write_text(rsxml.vocals_xml(items, tl)[0], encoding='utf-8')
    (d / '001.ogg').write_bytes(b'OggS')
    return d


@pytest.fixture
def work(folder, tmp_path):
    d = tmp_path / '001'
    shutil.copytree(folder, d)
    return d


def mutate(path, pattern, repl, count=1):
    text = path.read_text(encoding='utf-8')
    new, n = re.subn(pattern, repl, text, count=count)
    assert n >= 1, pattern
    path.write_text(new, encoding='utf-8')


def test_valid_files_have_no_errors(folder):
    for p in sorted(folder.glob('001_*.xml')):
        errs = check_rs.check_vocals(p) if p.stem.endswith('_vocals') else check_rs.check_instrument(p)
        assert errs == [], p.name


@pytest.mark.parametrize('pattern, repl, message', [
    (r'<note time="[\d.]+"', '<note time="9999.000"', 'outside the song'),
    (r'(<note [^>]*?)string="\d"', r'\1string="7"', 'string 7'),
    (r'(<note [^>]*?)fret="\d+"', r'\1fret="40"', 'fret 40'),
    (r'(<note [^>]*?)sustain="[\d.]+"', r'\1sustain="-1.000"', 'negative sustain'),
    (r'<notes count="\d+">', '<notes count="1">', 'notes count attribute is wrong'),
    (r'<anchors count="\d+">', '<anchors count="99">', 'anchors count attribute is wrong'),
    (r'<phrase disparity', '<phrase x="1" disparity', None),
])
def test_instrument_errors_are_found(work, pattern, repl, message):
    p = work / '001_lead.xml'
    mutate(p, pattern, repl)
    errs = check_rs.check_instrument(p)
    if message:
        assert any(message in e for e in errs), errs


def _first_note(path, **attrs):
    """Set attributes of the first single note of `path`, keeping its other attributes."""
    text = path.read_text(encoding='utf-8')
    i = text.index('<note ')
    j = text.index('/>', i)
    note = text[i:j]
    for k, v in attrs.items():
        note = re.sub(rf' {k}="[^"]*"', f' {k}="{v}"', note)
    path.write_text(text[:i] + note + text[j:], encoding='utf-8')


@pytest.mark.parametrize('kind, attrs, message', [
    ('lead', dict(palmMute=1, tremolo=1, sustain='0.500'), None),
    ('lead', dict(harmonic=1, fret=12), None),
    ('lead', dict(harmonic=1, fret=5, harmonicPinch=1), 'DoubleHarmonic'),
    ('lead', dict(harmonic=1, fret=7, sustain='0.500'), 'SeventhFretHarmonicWithSustain'),
    ('lead', dict(harmonic=1, fret=7, sustain='0.000'), None),
    ('lead', dict(harmonic=1, fret=12, bend=1), 'NaturalHarmonicWithBend'),
    ('lead', dict(harmonic=1, fret=6), 'NotANaturalHarmonicFret'),
    ('lead', dict(slap=1), 'SlapPopNotOnBass'),
    ('rhythm', dict(pluck=1), 'SlapPopNotOnBass'),
    ('bass', dict(slap=1), None),
    ('bass', dict(pluck=1), None),
])
def test_technique_flags_are_checked(work, kind, attrs, message):
    p = work / f'001_{kind}.xml'
    if '<note ' not in p.read_text(encoding='utf-8'):          # the rhythm part has strums only: add one note
        mutate(p, r'<notes count="0">\s*</notes>', '<notes count="1">\n        <note time="7.000" fret="2" '
               'string="1" sustain="0.000" slap="-1" pluck="-1" />\n      </notes>')
    _first_note(p, **attrs)
    errs = check_rs.check_instrument(p)
    rule = [e for e in errs if e.split()[0] in ('DoubleHarmonic', 'SeventhFretHarmonicWithSustain',
                                                 'NaturalHarmonicWithBend', 'NotANaturalHarmonicFret',
                                                 'SlapPopNotOnBass', 'TechniqueNoteWithoutSustain')]
    if message:
        assert any(e.startswith(message) for e in rule), errs
    else:
        assert rule == [], errs


def test_notes_out_of_order(work):
    p = work / '001_lead.xml'
    text = p.read_text(encoding='utf-8')
    notes = re.findall(r'        <note [^\n]*\n', text)
    swapped = text.replace(notes[0], '@@A@@').replace(notes[1], notes[0]).replace('@@A@@', notes[1])
    p.write_text(swapped, encoding='utf-8')
    assert any('notes not in time order' in e for e in check_rs.check_instrument(p))


def test_bass_string_limit(work):
    p = work / '001_bass.xml'
    mutate(p, r'(<note [^>]*?)string="\d"', r'\1string="4"')
    assert any('string 4' in e for e in check_rs.check_instrument(p))
    for key in ('bass_boomchick', 'bass_arp'):                  # every bass variant gets the four-string limit
        q = work / f'001_{key}.xml'
        q.write_bytes(p.read_bytes())
        assert any('string 4' in e for e in check_rs.check_instrument(q))


def test_beat_line_problems(work):
    p = work / '001_lead.xml'
    mutate(p, r'<ebeat time="([\d.]+)" measure="(\d+)"', r'<ebeat time="\1" measure="9"')
    errs = check_rs.check_instrument(p)
    assert any('measure numbers' in e for e in errs)
    p2 = work / '001_bass.xml'
    text = p2.read_text(encoding='utf-8')
    beats = re.findall(r'    <ebeat [^\n]*\n', text)
    p2.write_text(text.replace(beats[2], beats[1]), encoding='utf-8')
    assert any('beat lines not increasing' in e for e in check_rs.check_instrument(p2))
    p3 = work / '001_rhythm.xml'
    text = p3.read_text(encoding='utf-8')
    p3.write_text(re.sub(r'<songLength>[\d.]+', '<songLength>9999.000', text), encoding='utf-8')
    assert any('beat lines end' in e for e in check_rs.check_instrument(p3))


def test_no_beat_lines(work):
    p = work / '001_lead.xml'
    text = p.read_text(encoding='utf-8')
    p.write_text(re.sub(r'    <ebeat [^\n]*\n', '', text), encoding='utf-8')
    assert check_rs.check_instrument(p) == ['no beat lines']


def test_chord_problems(work):
    p = work / '001_rhythm.xml'
    mutate(p, r'chordId="\d+"', 'chordId="99"')
    assert any('has no template' in e for e in check_rs.check_instrument(p))
    p2 = work / '001_rhythm.xml'
    text = p2.read_text(encoding='utf-8')
    p2.write_text(re.sub(r'<chordNote [^>]*/>\n', '', text, count=4), encoding='utf-8')
    assert any('chord with' in e for e in check_rs.check_instrument(p2))


def test_barre_over_open_strings():
    no = (-1, -1, -1, -1, -1, -1)
    assert check_rs.barre_over_open_strings((-1, -1, -1, 2, 0, 2), (-1, -1, -1, 1, -1, 1))
    assert not check_rs.barre_over_open_strings((-1, -1, -1, 2, 0, 2), (-1, -1, -1, 1, -1, 2))
    assert not check_rs.barre_over_open_strings((-1, -1, -1, 2, 2, 0), (-1, -1, -1, 1, 1, -1))   # open string outside
    assert not check_rs.barre_over_open_strings((0, 0, 0, 0, 0, 0), no)
    assert check_rs.barre_over_open_strings((-1, 3, 0, 3, -1, -1), (-1, 4, -1, 4, -1, -1))         # any finger


def test_barre_over_open_strings_is_reported_at_the_chords(work):
    p = work / '001_rhythm.xml'
    text = p.read_text(encoding='utf-8')
    bad = ('<chordTemplate chordName="X" displayName="X" finger0="-1" finger1="-1" finger2="-1" finger3="1" '
           'finger4="-1" finger5="1" fret0="-1" fret1="-1" fret2="-1" fret3="2" fret4="0" fret5="2" />')
    p.write_text(re.sub(r'<chordTemplate [^>]*/>', bad, text, count=1), encoding='utf-8')
    assert any(e.startswith('BarreOverOpenStrings at ') for e in check_rs.check_instrument(p))


def test_chord_fret_below_the_capo_and_out_of_range(work):
    p = work / '001_rhythm.xml'
    mutate(p, r'<capo>\d+</capo>', '<capo>3</capo>')
    errs = check_rs.check_instrument(p)
    assert any('capo 3' in e for e in errs)                         # fretted notes below the capo cannot be played
    mutate(p, r'(<chordNote [^>]*?)fret="\d+"', r'\1fret="30"')
    assert any('chord fret 30' in e for e in check_rs.check_instrument(p))


def test_chords_out_of_time_order(work):
    p = work / '001_rhythm.xml'
    text = p.read_text(encoding='utf-8')
    blocks = re.findall(r'        <chord time=.*?</chord>\n', text, flags=re.S)
    p.write_text(text.replace(blocks[0], '@@').replace(blocks[1], blocks[0]).replace('@@', blocks[1]), encoding='utf-8')
    errs = check_rs.check_instrument(p)
    assert any('chords not in time order' in e for e in errs)


def test_chord_outside_the_song(work):
    p = work / '001_rhythm.xml'
    mutate(p, r'<chord time="[\d.]+"', '<chord time="9999.000"')
    assert any('chord outside the song' in e for e in check_rs.check_instrument(p))


def test_hand_shape_problems(work):
    p = work / '001_rhythm.xml'
    mutate(p, r'<handShape chordId="(\d+)" endTime="([\d.]+)" startTime="([\d.]+)"',
           r'<handShape chordId="\1" endTime="\3" startTime="\2"')
    errs = check_rs.check_instrument(p)
    assert any(re.match(r'hand shape [\d.]+-[\d.]+$', e) for e in errs)
    p2 = work / '001_bass.xml'
    text = p2.read_text(encoding='utf-8')
    p2.write_text(text.replace('<handShapes count="0">', '<handShapes count="1">\n<handShape chordId="0" endTime="900.000" startTime="800.000" />')
                  if '<handShapes count="0">' in text else text, encoding='utf-8')
    assert any('holds no chord' in e for e in check_rs.check_instrument(p2))


def test_anchor_problems(work):
    p = work / '001_lead.xml'
    text = p.read_text(encoding='utf-8')
    anchors = re.findall(r'        <anchor [^\n]*\n', text)
    assert len(anchors) >= 2
    p.write_text(text.replace(anchors[0], '@@').replace(anchors[1], anchors[0]).replace('@@', anchors[1]), encoding='utf-8')
    assert any('anchors not in time order' in e for e in check_rs.check_instrument(p))
    p2 = work / '001_bass.xml'
    mutate(p2, r'<anchor time="[\d.]+"', '<anchor time="900.000"')
    assert any('first anchor comes after the first note' in e for e in check_rs.check_instrument(p2))


def test_phrase_and_section_problems(work):
    p = work / '001_lead.xml'
    mutate(p, r'phraseId="\d+"', 'phraseId="99"')
    assert any('phrase id out of range' in e for e in check_rs.check_instrument(p))
    p2 = work / '001_bass.xml'
    text = p2.read_text(encoding='utf-8')
    its = re.findall(r'    <phraseIteration [^\n]*\n', text)
    p2.write_text(text.replace(its[1], its[0]), encoding='utf-8')
    assert any('phrase iterations not increasing' in e for e in check_rs.check_instrument(p2))
    p3 = work / '001_rhythm.xml'
    mutate(p3, r'<section name="noguitar"', '<section name="verse"')
    errs = check_rs.check_instrument(p3)
    assert any('last section is not noguitar' in e for e in errs)
    p4 = work / '001_lead.xml'
    text = p4.read_text(encoding='utf-8')
    secs = re.findall(r'    <section [^\n]*\n', text)
    p4.write_text(text.replace(secs[0], secs[1]), encoding='utf-8')
    assert any('sections not increasing' in e for e in check_rs.check_instrument(p4))


def test_vocals_problems(work):
    p = work / '001_vocals.xml'
    mutate(p, r'<vocals count="\d+"', '<vocals count="9"')
    assert any('vocal count' in e for e in check_rs.check_vocals(p))
    mutate(p, r'lyric="la"', 'lyric=""')
    assert any('empty lyric' in e for e in check_rs.check_vocals(p))
    mutate(p, r'lyric="le\+"', 'lyric="ł"')
    assert any('outside Latin-1' in e for e in check_rs.check_vocals(p))
    mutate(p, r'length="[\d.]+"', 'length="0.000"')
    assert any('length 0.000' in e for e in check_rs.check_vocals(p))
    text = p.read_text(encoding='utf-8')
    rows = re.findall(r'  <vocal [^\n]*\n', text)
    p.write_text(text.replace(rows[0], '@@').replace(rows[1], rows[0]).replace('@@', rows[1]), encoding='utf-8')
    assert any('not in time order' in e for e in check_rs.check_vocals(p))


# ------------------------------------------------------------------------------------------- main

def run(monkeypatch, path):
    monkeypatch.setattr(sys, 'argv', ['check_rs.py', str(path)])
    check_rs.main()


def test_main_on_a_clean_root_and_on_a_single_folder(folder, tmp_path, monkeypatch, capsys):
    root = tmp_path / 'H'
    root.mkdir()
    shutil.copytree(folder, root / '001')
    run(monkeypatch, root)
    assert '1 folders checked, 0 with problems' in capsys.readouterr().out
    run(monkeypatch, root / '001')
    assert '1 folders checked, 0 with problems' in capsys.readouterr().out


def test_main_reports_problems(folder, tmp_path, monkeypatch, capsys):
    root = tmp_path / 'H'
    shutil.copytree(folder, root / '001')
    (root / '001' / '001.ogg').unlink()
    mutate(root / '001' / '001_lead.xml', r'<notes count="\d+">', '<notes count="1">')
    (root / '001' / '001_bass.xml').write_text('<song><broken', encoding='utf-8')
    (root / '001' / 'auto_showlights.xml').write_text('<showlights />', encoding='utf-8')   # not checked
    run(monkeypatch, root)
    out = capsys.readouterr().out
    assert 'no ogg' in out
    assert 'cannot read' in out
    assert 'notes count attribute is wrong' in out
    assert '1 folders checked, 1 with problems' in out


def _chord_slide_file(song, tmp_path):
    """A rhythm file whose first strum (a G barre) slides one fret down into the next strum (Strum.slide_to)."""
    tpl = [AR.Template('G', (3, 5, 5, 4, 3, 3), (1, 3, 4, 2, 1, 1), barre=True),
           AR.Template('F#', (2, 4, 4, 3, 2, 2), (1, 3, 4, 2, 1, 1), barre=True)]
    strums = [AR.Strum(Fr(0), Fr(1), 0, 0, slide_to=-1), AR.Strum(Fr(1), Fr(2), 1, 1)]
    part = AR.Part('rhythm', 6, strums=strums, templates=tpl, regions=[(Fr(0), Fr(1), 0), (Fr(1), Fr(2), 1)])
    p = tmp_path / '001_rhythm.xml'
    p.write_text(rsxml.instrument_xml(part, rsxml.Timeline(song, make_plan(song)), song, 1, 'Dal', 'Rhythm',
                                      'rhythm'), encoding='utf-8')
    return p


def test_a_chord_slide_passes_under_dlc_builders_rules(song, tmp_path):
    p = _chord_slide_file(song, tmp_path)
    assert 'slideTo="2"' in p.read_text(encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_a_chord_slide_without_sustain_or_with_a_link_to_a_chord_is_reported(song, tmp_path):
    p = _chord_slide_file(song, tmp_path)
    good = p.read_text(encoding='utf-8')
    p.write_text(re.sub(r'(slideTo="\d+" string="\d" sustain=")[0-9.]+"', r'\g<1>0.000"', good), encoding='utf-8')
    assert any(e.startswith('TechniqueNoteWithoutSustain') for e in check_rs.check_instrument(p))
    # a linked chord slide needs single notes as its targets (checkLinkNext looks for the next note on the string)
    linked = re.sub(r'linkNext="0"( accent="\d" bend="0" fret="\d+" [^/]*slideTo="\d)', r'linkNext="1"\1', good)
    assert linked.count('linkNext="1"') % 6 == 0 < linked.count('linkNext="1"')      # 6 strings, every verse
    p.write_text(linked, encoding='utf-8')
    assert any(e.startswith('LinkNextMissingTargetNote') for e in check_rs.check_instrument(p))


def _scratch_file(song, tmp_path):
    """A rhythm file whose first strum of the G barre is a scratch (Strum.mute), the second a plain strum."""
    tpl = [AR.Template('G', (3, 5, 5, 4, 3, 3), (1, 3, 4, 2, 1, 1), barre=True)]
    strums = [AR.Strum(Fr(0), Fr(1), 0, 0, mute=True), AR.Strum(Fr(1), Fr(2), 0, 0)]
    part = AR.Part('rhythm', 6, strums=strums, templates=tpl, regions=[(Fr(0), Fr(2), 0)])
    p = tmp_path / '001_rhythm.xml'
    p.write_text(rsxml.instrument_xml(part, rsxml.Timeline(song, make_plan(song)), song, 1, 'Dal', 'Rhythm',
                                      'rhythm'), encoding='utf-8')
    return p


def test_a_scratch_and_dead_notes_pass_under_dlc_builders_rules(song, tmp_path):
    p = _scratch_file(song, tmp_path)
    assert 'fretHandMute="1"' in p.read_text(encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    notes = [AR.Note(Fr(0), Fr(1), 36, 1, 3, mute=True, slap=True), AR.Note(Fr(1), Fr(2), 48, 2, 5, mute=True, pop=True),
             AR.Note(Fr(2), Fr(4), 36, 1, 3)]
    b = tmp_path / '001_bass.xml'
    b.write_text(rsxml.instrument_xml(AR.Part('bass', 4, notes=notes), rsxml.Timeline(song, make_plan(song)), song,
                                      1, 'Dal', 'Bass', 'bass'), encoding='utf-8')
    assert 'mute="1"' in b.read_text(encoding='utf-8')
    assert check_rs.check_instrument(b) == []


def test_a_muted_string_in_a_non_muted_chord_is_reported(song, tmp_path):
    p = _scratch_file(song, tmp_path)
    good = p.read_text(encoding='utf-8')
    p.write_text(good.replace('fretHandMute="1"', 'fretHandMute="0"'), encoding='utf-8')
    assert check_rs.check_instrument(p) == []                     # every chord note muted: DLC Builder accepts it
    plain = re.search(r'<chord [^>]*fretHandMute="0"[^>]*>\s*<chordNote [^/]*/>', good).group(0)
    p.write_text(good.replace(plain, plain.replace(' mute="0"', ' mute="1"', 1)), encoding='utf-8')   # one string
    assert any(e.startswith('MutedStringInNonMutedChord') for e in check_rs.check_instrument(p))
    assert check_rs.muted_string_in_non_muted_chord(_chord_el('0', ('1', '0')))
    assert not check_rs.muted_string_in_non_muted_chord(_chord_el('1', ('1', '0')))
    assert not check_rs.muted_string_in_non_muted_chord(_chord_el('0', ('0', '0')))


def _chord_el(fhm, mutes):
    import xml.etree.ElementTree as ET
    return ET.fromstring(f'<chord fretHandMute="{fhm}">' + ''.join(f'<chordNote mute="{m}" />' for m in mutes)
                         + '</chord>')


# ------------------------------------------------------------------------------------------- packages

def _packages_folder(tmp_path, dropped=None):
    import json
    d = tmp_path / '007'
    d.mkdir()
    same = ('<song><arrangement>Bass</arrangement><levels><level difficulty="0"><notes count="1">'
            '<note time="1.000" string="0" fret="3" /></notes></level></levels></song>')
    other = same.replace('fret="3"', 'fret="5"')
    for k, text in (('lead', other.replace('Bass', 'Lead')), ('rhythm', same.replace('Bass', 'Rhythm')),
                    ('bass', same), ('bass_high', same), ('bass_walk', other)):
        (d / f'007_{k}.xml').write_text(text, encoding='utf-8')
    parts = {k: {} for k in ('lead', 'rhythm', 'bass', 'bass_high', 'bass_walk')}
    (d / '007_report.json').write_text(json.dumps({'parts': parts, 'dropped': dropped or {}}), encoding='utf-8')
    return d


def _cfg(*basses):
    from sjjrs import packages as PK
    cfg = PK.default()
    cfg['packages'] = [dict(cfg['packages'][0], lead=[PK.entry('lead')], rhythm=[PK.entry('rhythm')],
                            bass=[PK.entry(k) for k in basses])]
    return cfg


def test_check_packages_reports_two_equivalent_arrangements_in_one_package(tmp_path):
    d = _packages_folder(tmp_path)
    assert check_rs.check_packages(d, _cfg('bass', 'bass_high')) == [
        'package blue: bass and bass_high are the same arrangement']
    assert check_rs.check_packages(d, _cfg('bass', 'bass_walk')) == []


def test_check_packages_with_the_drop_and_without_a_report(tmp_path):
    d = _packages_folder(tmp_path, {'bass_high': 'bass'})
    (d / '007_bass_high.xml').unlink()                          # a dropped arrangement is not written
    assert check_rs.check_packages(d, _cfg('bass_high', 'bass_walk')) == []   # bass stands in, once
    (d / '007_report.json').unlink()
    assert check_rs.check_packages(d, _cfg('bass', 'bass_high')) == []


def test_main_reports_equivalent_arrangements_in_a_package(tmp_path, monkeypatch, capsys):
    from sjjrs import packages as PK
    d = _packages_folder(tmp_path)
    monkeypatch.setattr(PK, 'load', lambda *a, **k: _cfg('bass', 'bass_high'))
    monkeypatch.setattr(check_rs, 'check_instrument', lambda p: [])
    run(monkeypatch, d)
    assert 'package blue: bass and bass_high are the same arrangement' in capsys.readouterr().out
    monkeypatch.setattr(check_rs, 'check_packages', lambda f: 1 / 0)
    run(monkeypatch, d)
    assert 'packages: cannot check: ZeroDivisionError' in capsys.readouterr().out
