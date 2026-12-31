"""sjjrs.equivalence (the key of an arrangement XML, the classes of a song) and tools/duplicate_arrangements.py."""
import pytest

import duplicate_arrangements as DA
from sjjrs import equivalence as EQ
from sjjrs import variants as VR

NOTE = ('<note time="{t}" linkNext="0" accent="0" bend="0" fret="{fret}" hammerOn="0" harmonic="0" hopo="0" '
        'ignore="0" leftHand="{finger}" mute="0" palmMute="0" pluck="-1" pullOff="0" slap="-1" slideTo="-1" '
        'string="{string}" sustain="0.500" tremolo="0" harmonicPinch="0" pickDirection="0" rightHand="-1" '
        'slideUnpitchTo="-1" tap="0" vibrato="0" />')


T_D = ('<chordTemplate chordName="D" displayName="D" finger0="-1" finger1="-1" finger2="-1" finger3="1" '
       'finger4="-1" finger5="2" fret0="-1" fret1="-1" fret2="0" fret3="3" fret4="-1" fret5="3" />')


def arrangement(path='Bass', title='Song', notes=((1.0, 3, 1, 1), (2.0, 5, 2, 3)), anchor_fret=1, capo=0,
                templates=(T_D,),
                chords='<chord time="3.0" chordId="0" strum="down"><chordNote time="3.0" fret="3" string="3" '
                       'leftHand="1" /></chord>',
                shapes='<handShape chordId="0" startTime="3.0" endTime="3.5" />',
                phrase='COUNT', date='1-1-26 12:00', tone='Bass_Base'):
    """A small Rocksmith arrangement XML; `notes` are (time, fret, string, finger)."""
    lead, rhythm, bass = (int(path == p) for p in ('Lead', 'Rhythm', 'Bass'))
    note_xml = ''.join(NOTE.format(t=t, fret=f, string=s, finger=g) for t, f, s, g in notes)
    return f'''<?xml version="1.0" encoding="utf-8"?>
<song version="8">
  <title>{title}</title>
  <arrangement>{path}</arrangement>
  <tuning string0="0" string1="0" string2="0" string3="0" string4="0" string5="0" />
  <capo>{capo}</capo>
  <tonebase>{tone}</tonebase>
  <arrangementProperties pathLead="{lead}" pathRhythm="{rhythm}" pathBass="{bass}" />
  <lastConversionDateTime>{date}</lastConversionDateTime>
  <phrases count="1"><phrase name="{phrase}" /></phrases>
  <chordTemplates count="{len(templates)}">{''.join(templates)}</chordTemplates>
  <ebeats count="1"><ebeat time="1.0" measure="1" /></ebeats>
  <sections count="1"><section name="verse" number="1" startTime="1.0" /></sections>
  <levels count="1">
    <level difficulty="0">
      <notes count="{len(notes)}">{note_xml}</notes>
      <chords count="1">{chords}</chords>
      <anchors count="1"><anchor time="1.0" fret="{anchor_fret}" width="4.000" /></anchors>
      <handShapes count="1">{shapes}</handShapes>
    </level>
  </levels>
</song>
'''


def key_of(tmp_path, name='a', **kw):
    p = tmp_path / f'{name}.xml'
    p.write_text(arrangement(**kw), encoding='utf-8')
    return EQ.key(p)


def test_equal_arrangements_have_equal_keys(tmp_path):
    assert key_of(tmp_path, 'a') == key_of(tmp_path, 'b')


@pytest.mark.parametrize('change', [
    {'anchor_fret': 5}, {'title': 'Other'}, {'phrase': 'VERSE'}, {'date': '2-2-26 13:00'}, {'tone': 'Bass_Other'}])
def test_what_does_not_count(tmp_path, change):
    assert key_of(tmp_path, 'a') == key_of(tmp_path, 'b', **change)


@pytest.mark.parametrize('change', [
    {'notes': ((1.0, 3, 1, 2), (2.0, 5, 2, 3))},            # a finger
    {'notes': ((1.0, 3, 1, 1), (2.5, 5, 2, 3))},            # a time
    {'notes': ((1.0, 3, 0, 1), (2.0, 5, 2, 3))},            # a string
    {'capo': 2},
    {'templates': ('<chordTemplate chordName="D" displayName="D-arp" finger0="-1" finger1="-1" finger2="-1" '
                   'finger3="1" finger4="-1" finger5="2" fret0="-1" fret1="-1" fret2="0" fret3="3" fret4="-1" '
                   'fret5="3" />',)},
    {'chords': '<chord time="3.0" chordId="0" strum="up"><chordNote time="3.0" fret="3" string="3" leftHand="1" /></chord>'},
    {'shapes': '<handShape chordId="0" startTime="3.0" endTime="4.0" />'},
])
def test_what_counts(tmp_path, change):
    assert key_of(tmp_path, 'a') != key_of(tmp_path, 'b', **change)


def test_a_technique_counts(tmp_path):
    a = tmp_path / 'a.xml'
    a.write_text(arrangement(), encoding='utf-8')
    b = tmp_path / 'b.xml'
    b.write_text(arrangement().replace('hammerOn="0"', 'hammerOn="1"', 1), encoding='utf-8')
    assert EQ.key(a) != EQ.key(b)


def test_lead_and_rhythm_paths_are_one_guitar(tmp_path):
    assert key_of(tmp_path, 'a', path='Lead') == key_of(tmp_path, 'b', path='Rhythm')


def test_guitar_and_bass_with_the_same_frets_differ(tmp_path):
    assert key_of(tmp_path, 'a', path='Lead') != key_of(tmp_path, 'b', path='Bass')


def test_the_instrument_class_without_arrangement_properties(tmp_path):
    text = arrangement(path='Bass')
    text = text[:text.index('  <arrangementProperties')] + text[text.index('  <lastConversion'):]
    import xml.etree.ElementTree as ET
    assert EQ.instrument_class(ET.fromstring(text)) == 'bass'
    assert EQ.instrument_class(ET.fromstring(text.replace('>Bass<', '>Lead<'))) == 'guitar'


def test_template_order_does_not_count_only_what_the_chords_use(tmp_path):
    t_d = T_D
    t_e = t_d.replace('chordName="D" displayName="D"', 'chordName="E" displayName="E"')
    same = key_of(tmp_path, 'a', templates=(t_d, t_e))
    swapped = key_of(tmp_path, 'b', templates=(t_e, t_d),
                     chords='<chord time="3.0" chordId="1" strum="down"><chordNote time="3.0" fret="3" string="3" '
                            'leftHand="1" /></chord>',
                     shapes='<handShape chordId="1" startTime="3.0" endTime="3.5" />')
    assert same == swapped
    assert same != key_of(tmp_path, 'c', templates=(t_e, t_d))       # chordId 0 is now E


def test_plain_comes_before_its_expr_in_the_registry():
    order = list(VR.VARIANTS)
    for k in order:
        if k.endswith('_expr') and k[:-5] in VR.VARIANTS:
            assert order.index(k[:-5]) < order.index(k), k


def test_classes_keep_the_first_in_registry_order():
    keys = {'bass_expr': 'x', 'bass': 'x', 'bass_high': 'y', 'lead': 'z', 'unknown': 'z'}
    assert EQ.classes(keys) == [['lead', 'unknown'], ['bass', 'bass_expr'], ['bass_high']]
    assert EQ.dropped(keys) == {'unknown': 'lead', 'bass_expr': 'bass'}


def write_song(rs, n, parts):
    folder = rs / f'{n:03d}'
    folder.mkdir(parents=True)
    for variant, kw in parts.items():
        (folder / f'{n:03d}_{variant}.xml').write_text(arrangement(**kw), encoding='utf-8')
    (folder / f'{n:03d}_vocals.xml').write_text('<vocals count="0" />', encoding='utf-8')
    return folder


@pytest.fixture
def rs(tmp_path):
    rs = tmp_path / 'H'
    other = {'notes': ((1.0, 7, 1, 1),)}
    write_song(rs, 1, {'bass': {}, 'bass_expr': {'anchor_fret': 3}, 'lead': {'path': 'Lead'},
                       'rhythm': {'path': 'Rhythm'}, 'bass_high': other})
    write_song(rs, 2, {'bass': {}, 'bass_expr': {}, 'bass_high': {}})
    write_song(rs, 3, {'bass': {}, 'bass_expr': other})
    (rs / 'summary.md').write_text('not a song', encoding='utf-8')
    return rs


def test_song_keys_read_only_the_instrument_xmls(rs):
    assert set(EQ.song_keys(rs / '001', 1)) == {'bass', 'bass_expr', 'lead', 'rhythm', 'bass_high'}


def test_the_report(rs):
    per_song = DA.analyse(rs)
    assert per_song[1] == [['lead', 'rhythm'], ['bass', 'bass_expr'], ['bass_high']]
    text = DA.report(per_song)
    assert '- 001: lead -> rhythm; bass -> bass_expr' in text
    assert '- 002: bass -> bass_high, bass_expr' in text   # registry order: bass_high before bass_expr
    assert '003' not in text.split('## Variant pairs')[0]
    assert '| bass | bass_expr | 2 | 1, 2 |' in text
    assert '| bass | 3 | 0 | 0 |' in text
    assert '| bass_expr | 1 | 2 | 0 |' in text
    assert '| rhythm | 0 | 1 | 2 |' in text
    assert '| bass_hymn | 0 | 0 | 3 |' in text
    assert text.index('| bass | bass_expr | 2 |') < text.index('| bass | bass_high | 1 |')


def test_the_report_without_duplicates(tmp_path):
    write_song(tmp_path, 1, {'bass': {}})
    assert 'No equivalent arrangements.' in DA.report(DA.analyse(tmp_path))


def test_main_writes_or_prints(rs, tmp_path, capsys):
    out = tmp_path / 'r.md'
    assert DA.main([str(rs), '-o', str(out)]) == 0
    assert out.read_text(encoding='utf-8').startswith('# Duplicate arrangements')
    assert DA.main([str(rs)]) == 0
    assert '## Per variant' in capsys.readouterr().out
    with pytest.raises(SystemExit):
        DA.main([str(tmp_path / 'nowhere')])
