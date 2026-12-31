"""rhythm_voices (arrange.build_rhythm_voices): the alto and tenor voices of the score as two-note shapes."""
import xml.etree.ElementTree as ET
from fractions import Fraction as Fr
from types import SimpleNamespace

from music21 import chord, note

import check_rs
import pytest
from conftest import custom_score, make_chord_symbol, make_plan
from test_lead_sheet_song import write_lead
from sjjrs import arrange as AR
from sjjrs import innervoices as IV
from sjjrs import rsxml
from sjjrs import variants as VR
from sjjrs.score import Ev, SongScore


def ev(s, e, staff, *pitches, voice=1):
    return Ev(Fr(s), Fr(e), tuple(pitches), staff, voice, 0)


def song(rh, lh, chords=(), length=8, lead=False):
    return SimpleNamespace(rh_events=rh, lh_events=lh, is_lead_sheet=lead, length=Fr(length),
                           chords=[SimpleNamespace(start=Fr(s), root=r, bass=r, suffix='', name=nm) for s, r, nm in chords])


# beat 0-2: the alto held (G4) while the tenor moves E4 -> F4 (the four-part song of innervoices' first test)
# beat 2-3: a rest of both staves
# beat 3-4: alto and tenor in unison (C4): one note
# beat 4-5: the right hand rests: the tenor (A3) alone
# beat 5-7: the alto held (E4) over a repeated tenor (C4): the same shape twice, one hand shape
# beat 7-8: E5 over F2: no shape holds both, the higher note stays
RH = [ev(0, 1, 0, 72), ev(1, 2, 0, 74), ev(0, 2, 0, 67, voice=2), ev(3, 4, 0, 72, 60), ev(5, 7, 0, 76, 64),
      ev(7, 8, 0, 76)]
LH = [ev(0, 1, 1, 64), ev(1, 2, 1, 65), ev(0, 2, 1, 48, voice=2), ev(3, 4, 1, 60, 48), ev(4, 5, 1, 57, 45),
      ev(5, 6, 1, 60, 48), ev(6, 7, 1, 60, 48), ev(7, 8, 1, 41)]


def test_voice_events():
    lines = {'alto': [(Fr(0), Fr(2), 67), (Fr(3), Fr(4), 60)], 'tenor': [(Fr(0), Fr(1), 64), (Fr(1), Fr(5), 57)]}
    # a shape lasts until the next onset or until both voices are silent (the tenor holds on alone: no new event)
    assert AR.voice_events(lines) == [(0, 1, (67, 64)), (1, 3, (67, 57)), (3, 5, (60, 57))]
    lines = {'alto': [(Fr(0), Fr(1), 67)], 'tenor': [(Fr(0), Fr(1), 67), (Fr(2), Fr(3), 60)]}
    assert AR.voice_events(lines) == [(0, 1, (67,)), (2, 3, (60,))]          # unison: one pitch; the rest stays silent


def test_events_and_shapes():
    part = AR.build_rhythm_voices(song(RH, LH, chords=[(1, 0, 'C')]))
    assert part.name == 'rhythm_voices'
    assert part.capo == 0
    assert part.sustain
    # before the first chord symbol the shape is named by its notes; then by the printed chord
    assert [(t.name, t.frets, t.fingers, t.barre) for t in part.templates] == [
        ('E-G', (-1, -1, -1, -1, 5, 3), (-1, -1, -1, -1, 3, 1), False),
        ('C', (-1, -1, -1, -1, 6, 3), (-1, -1, -1, -1, 4, 1), False),        # the tenor moves, the alto stays on E 3
        ('C', (-1, -1, 10, 9, -1, -1), (-1, -1, 2, 1, -1, -1), False)]
    assert [(st.start, st.end, st.chord, st.region) for st in part.strums] == [
        (0, 1, 0, 0), (1, 2, 1, 1), (5, 6, 2, 2), (6, 7, 2, 2)]              # nothing in the rest at 2-3
    assert part.regions == [(0, 1, 0), (1, 2, 1), (5, 7, 2)]                 # the repeated shape is one hand shape
    assert [(n.start, n.end, n.midi, n.string, n.fret, n.finger) for n in part.notes] == [
        (3, 4, 60, 3, 5, 1),                                                  # the unison: one note
        (4, 5, 57, 2, 7, 1),                                                  # the tenor alone
        (7, 8, 76, 5, 12, 1)]                                                 # E5 kept, F2 dropped
    assert part.info == {'capo': 0, 'events': 7, 'templates': 3, 'highest_fret': 12, 'dropped_notes': 1}


def test_unplayable_lone_note():
    part = AR.build_rhythm_voices(song([ev(0, 1, 0, 90, 86)], [ev(0, 1, 1, 84, 48)]))
    assert part.notes == []
    assert part.strums == []
    assert part.info['dropped_notes'] == 2
    assert 'generated' not in part.info                                       # a four-part song: printed voices


# --------------------------------------------------------------------------- lead sheets: generated inner voices

@pytest.fixture(scope='module')
def lead(tmp_path_factory):
    """The four-bar lead sheet of test_lead_sheet_song (melody C5-G5, chords C, G7, F/A, Cmaj7)."""
    return SongScore(write_lead(tmp_path_factory.mktemp('lead') / '152_Egy_sav.musicxml'))


def test_hymn_voice_lines_of_a_lead_sheet(lead):
    lines = AR.hymn_voice_lines(lead)
    assert set(lines) == {'alto', 'tenor', 'bass'}
    assert all(lines.values())
    assert lines['bass'] == AR.hymn_bass(lead)                                # the hymn bass at its written pitch
    melody = [tuple(m) for m in AR.melody_events(lead)]
    for t in sorted({s for line in lines.values() for s, _e, _m in line}):
        sop, alto, tenor, bass = (AR._sounding(x, t) for x in (melody, lines['alto'], lines['tenor'], lines['bass']))
        assert sop[0] >= alto[0] >= tenor[0] >= bass[0]                      # soprano >= alto >= tenor >= bass
    assert AR.hymn_voice_lines(song(RH, LH)) is None                          # a four-part song has printed voices
    assert AR._voice_lines(song(RH, LH)) == (IV.voice_lines(song(RH, LH)), False)


@pytest.mark.parametrize('build', [AR.build_rhythm_voices, AR.build_rhythm_voices_simple,
                                   AR.build_rhythm_voices_bass])
def test_lead_sheet_plays_the_generated_voices(lead, build, tmp_path):
    part = build(lead)
    assert part.strums
    assert part.info['generated'] is True
    assert part.info['dropped_notes'] == 0
    lines = AR.hymn_voice_lines(lead)
    melody = [tuple(m) for m in AR.melody_events(lead)]
    low = min(m for _s, _e, m in lines['bass'])
    for st in part.strums:                                                    # every struck pitch between bass and melody
        t = part.templates[st.chord]
        pitches = [IV.GUITAR_TUNING[i] + f for i, f in enumerate(t.frets) if f >= 0]
        assert max(pitches) <= AR._sounding(melody, st.start)[0]
        assert min(pitches) >= min(low, AR.LOW_E)
    text = rsxml.instrument_xml(part, rsxml.Timeline(lead, make_plan(lead)), lead, 152, 'Dal', 'Rhythm', 'rhythm')
    p = tmp_path / f'152_{part.name}.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_registry_entry():
    v = VR.VARIANTS['rhythm_voices']
    assert v.instrument == 'rhythm'
    assert v.sections
    assert v.tone == 'guitar_fingerpick'
    assert v.xml_slot == 'main'
    keys = list(VR.VARIANTS)
    assert keys.index('rhythm_voices') == keys.index('rhythm_harmonics') + 1
    assert v.intro == {'H': 'Ritmus: alt és tenor szólam', 'E': 'Rhythm: alto and tenor voices',
                       'X': 'Rhythmus: Alt- und Tenorstimme'}
    assert v.description.startswith('the alto and tenor voices of the score, as written')
    assert v.available(SimpleNamespace(is_lead_sheet=False)) is True
    assert v.available(SimpleNamespace(is_lead_sheet=True)) is True      # generated voices on a lead sheet


def _ch(*pitches, ql=1.0):
    return chord.Chord(list(pitches), quarterLength=ql)


def test_xml_of_the_voices_rhythm(tmp_path):
    rh = [[(0, make_chord_symbol('C')), (0, _ch(72, 67, ql=2)), (2, _ch(74, 65)), (3, _ch(72, 64))],
          [(0, make_chord_symbol('G7')), (0, _ch(71, 62, ql=2)), (2, note.Rest(quarterLength=1)), (3, _ch(72, 60))]]
    lh = [[(0, _ch(60, 48)), (1, _ch(59, 43)), (2, _ch(57, 41)), (3, _ch(55, 48))],
          [(0, _ch(55, 43, ql=2)), (2, note.Rest(quarterLength=1)), (3, _ch(60, 48))]]       # a unison at the end: one note
    sg = custom_score(tmp_path / '001_Dal.musicxml', rh, lh)
    part = AR.build_rhythm_voices(sg)
    assert part.strums
    assert [n.midi for n in part.notes] == [60]
    assert part.info['dropped_notes'] == 0
    text = rsxml.instrument_xml(part, rsxml.Timeline(sg, make_plan(sg)), sg, 1, 'Dal', 'Rhythm', 'rhythm')
    p = tmp_path / '001_rhythm_voices.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []
    root = ET.fromstring(text)
    chords = root.findall('levels/level/chords/chord')
    assert chords
    assert all(len(c.findall('chordNote')) == 2 for c in chords)
    assert len(chords) == 2 * len(part.strums)                               # make_plan: two verses
    assert len(root.findall('levels/level/notes/note')) == 2 * len(part.notes)
    first = chords[0].findall('chordNote')                                    # C4 E4 held for two beats: sustained
    assert all(float(n.get('sustain')) > 0 for n in first)
    assert root.find('arrangementProperties').get('sustain') == '1'


# --------------------------------------------------------------------------- rhythm_voices_simple

def bars(sg, n=2):
    """Gives the test song `n` bars of 4/4 (beat_times needs the measures)."""
    sg.measures = [SimpleNamespace(ts=(4, 4), start=Fr(4 * i), end=Fr(4 * i + 4), length=Fr(4), vidx=i) for i in range(n)]
    return sg


# beat 0-2: G4 over E4, the tenor's passing F4 at 1.5 (between beats); beat 2: G4 over C4; a chord change at 2.5 where
# the alto moves to F4 (not on a beat); F4 over C4 held across the bar line at 4 until 5; then silence
SIMPLE_RH = [ev(0, 2, 0, 72, 67), ev(2, 2.5, 0, 72, 67), ev(2.5, 5, 0, 72, 65)]
SIMPLE_LH = [ev(0, 1.5, 1, 64, 48), ev(1.5, 2, 1, 65, 48), ev(2, 5, 1, 60, 48)]
SIMPLE_CHORDS = [(0, 0, 'C'), (2.5, 5, 'F')]


def test_beat_voice_events():
    sg = bars(song(SIMPLE_RH, SIMPLE_LH, chords=SIMPLE_CHORDS))
    assert AR.beat_voice_events(sg, IV.voice_lines(sg)) == [
        (0, 2, (67, 64)),         # held through beat 1, the passing F4 at 1.5 left out
        (2, 2.5, (67, 60)),       # beat 2
        (2.5, 4, (65, 60)),       # the chord change between beats makes an event, held through beat 3
        (4, 5, (65, 60))]         # the same shape struck again on the first beat of the bar; nothing in the silence


def test_simple_part():
    sg = bars(song(SIMPLE_RH, SIMPLE_LH, chords=SIMPLE_CHORDS))
    part = AR.build_rhythm_voices_simple(sg)
    assert part.name == 'rhythm_voices_simple'
    assert part.capo == 0
    assert part.sustain
    assert [(st.start, st.end) for st in part.strums] == [(0, 2), (2, 2.5), (2.5, 4), (4, 5)]
    assert [t.name for t in part.templates] == ['C', 'C', 'F']
    assert part.regions[-1] == (2.5, 5, 2)                                    # struck again, still one hand shape
    assert part.notes == []
    assert part.info == {'capo': 0, 'events': 4, 'templates': 3, 'highest_fret': part.info['highest_fret'],
                         'dropped_notes': 0}
    full = AR.build_rhythm_voices(sg)                                         # the full part plays the passing note
    assert 1.5 in [st.start for st in full.strums]
    assert 1.5 not in [st.start for st in part.strums]


def test_simple_lone_voice():
    # the right hand rests from beat 1: the tenor (A3) alone is a note, held over beat 2
    sg = bars(song([ev(0, 1, 0, 72, 67)], [ev(0, 1, 1, 64, 48), ev(1, 3, 1, 57, 45)]), n=1)
    part = AR.build_rhythm_voices_simple(sg)
    assert [(n.start, n.end, n.midi) for n in part.notes] == [(1, 3, 57)]
    assert [(st.start, st.end) for st in part.strums] == [(0, 1)]
    assert 'generated' not in part.info


def test_xml_of_the_simple_voices_rhythm(tmp_path):
    rh = [[(0, make_chord_symbol('C')), (0, _ch(72, 67, ql=2)), (2, _ch(74, 65)), (3, _ch(72, 64))],
          [(0, make_chord_symbol('G7')), (0, _ch(71, 62, ql=2)), (2, note.Rest(quarterLength=1)), (3, _ch(72, 60))]]
    lh = [[(0, _ch(60, 48)), (1, _ch(59, 43)), (2, _ch(57, 41)), (3, _ch(55, 48))],
          [(0, _ch(55, 43, ql=2)), (2, note.Rest(quarterLength=1)), (3, _ch(60, 48))]]
    sg = custom_score(tmp_path / '001_Dal.musicxml', rh, lh)
    part = AR.build_rhythm_voices_simple(sg)
    assert part.strums
    assert part.info['dropped_notes'] == 0
    text = rsxml.instrument_xml(part, rsxml.Timeline(sg, make_plan(sg)), sg, 1, 'Dal', 'Rhythm', 'rhythm')
    p = tmp_path / '001_rhythm_voices_simple.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_simple_registry_entry():
    v = VR.VARIANTS['rhythm_voices_simple']
    assert v.instrument == 'rhythm'
    assert v.sections
    assert v.tone == 'guitar_acoustic'
    assert v.xml_slot == 'main'
    keys = list(VR.VARIANTS)
    assert keys.index('rhythm_voices_simple') == keys.index('rhythm_voices') + 1
    assert v.intro == {'H': 'Ritmus: alt és tenor, egyszerűen', 'E': 'Rhythm: alto and tenor, simple',
                       'X': 'Rhythmus: Alt und Tenor, einfach'}
    assert v.description.startswith('the alto and tenor voices of the score, simplified: one two-note shape per beat')
    assert v.available(SimpleNamespace(is_lead_sheet=False)) is True
    assert v.available(SimpleNamespace(is_lead_sheet=True)) is True      # generated voices on a lead sheet


# --------------------------------------------------------------------------- rhythm_voices_bass (alto, tenor and bass)

def test_bass_shapes_on_the_e_and_a_string():
    for bass, tenor, alto, frets in ((43, 50, 59, (3, -1, 0, -1, 0, -1)),     # G2 on the low E string, D3 and B3 open
                                     (45, 52, 57, (-1, 0, 2, 2, -1, -1))):    # A2 on the open A string
        part = AR.build_rhythm_voices_bass(song([ev(0, 1, 0, 67, alto)], [ev(0, 1, 1, tenor, bass)], length=1))
        assert part.name == 'rhythm_voices_bass'
        assert part.capo == 0
        assert part.sustain
        assert part.notes == []
        assert [t.frets for t in part.templates] == [frets]
        assert [(st.start, st.end, st.chord) for st in part.strums] == [(0, 1, 0)]
        assert part.info['bass_moved'] == part.info['bass_dropped'] == part.info['dropped_notes'] == 0


def test_bass_voice_events_move_drop_and_lift():
    rh = [ev(0, 1, 0, 76, 72), ev(1, 2, 0, 74, 69), ev(2, 3, 0, 67, 64), ev(3, 4, 0, 67, 64)]
    lh = [ev(0, 1, 1, 64, 41), ev(1, 2, 1, 52, 41), ev(2, 3, 1, 57, 38), ev(3, 4, 1, 64)]
    events, moved, dropped = AR.bass_voice_events(IV.voice_lines(song(rh, lh, length=4)))
    assert events == [(0, 1, (72, 64, 53)),        # F2 under E4-C5 fits no hand: F3, still below the tenor
                      (1, 2, (69, 52)),            # F3 would not be below the tenor E3: the bass is left out
                      (2, 3, (64, 57, 50)),        # D2 is below the low E: it sounds an octave higher
                      (3, 4, (64,))]               # the left hand in unison with the alto: one pitch
    assert (moved, dropped) == (1, 1)


def test_bass_part_info():
    rh = [ev(0, 1, 0, 76, 72), ev(1, 2, 0, 74, 69)]
    lh = [ev(0, 1, 1, 64, 41), ev(1, 2, 1, 52, 41)]
    part = AR.build_rhythm_voices_bass(song(rh, lh, length=2))
    assert [t.frets for t in part.templates] == [(-1, 8, -1, -1, 5, 8), (-1, 7, -1, -1, -1, 5)]
    assert part.info == {'capo': 0, 'events': 2, 'templates': 2, 'highest_fret': 8, 'dropped_notes': 0,
                         'bass_moved': 1, 'bass_dropped': 1}


def test_xml_of_the_bass_voices_rhythm(tmp_path):
    rh = [[(0, make_chord_symbol('C')), (0, _ch(72, 67, ql=2)), (2, _ch(74, 65)), (3, _ch(72, 64))],
          [(0, make_chord_symbol('G7')), (0, _ch(71, 62, ql=2)), (2, note.Rest(quarterLength=1)), (3, _ch(72, 60))]]
    lh = [[(0, _ch(60, 48)), (1, _ch(59, 43)), (2, _ch(57, 41)), (3, _ch(55, 48))],
          [(0, _ch(55, 43, ql=2)), (2, note.Rest(quarterLength=1)), (3, _ch(60, 48))]]
    sg = custom_score(tmp_path / '001_Dal.musicxml', rh, lh)
    part = AR.build_rhythm_voices_bass(sg)
    assert any(len([f for f in t.frets if f >= 0]) == 3 for t in part.templates)
    text = rsxml.instrument_xml(part, rsxml.Timeline(sg, make_plan(sg)), sg, 1, 'Dal', 'Rhythm', 'rhythm')
    p = tmp_path / '001_rhythm_voices_bass.xml'
    p.write_text(text, encoding='utf-8')
    assert check_rs.check_instrument(p) == []


def test_bass_registry_entry():
    v = VR.VARIANTS['rhythm_voices_bass']
    assert v.instrument == 'rhythm'
    assert v.sections
    assert v.tone == 'lead_jazz'
    assert v.xml_slot == 'main'
    keys = list(VR.VARIANTS)
    assert keys.index('rhythm_voices_bass') == keys.index('rhythm_voices_simple') + 1
    assert v.intro == {'H': 'Ritmus: alt, tenor és basszus', 'E': 'Rhythm: alto, tenor and bass',
                       'X': 'Rhythmus: Alt, Tenor und Bass'}
    assert v.description.startswith('the alto, tenor and bass voices of the score as written: the bass on the low')
    assert v.available(SimpleNamespace(is_lead_sheet=False)) is True
    assert v.available(SimpleNamespace(is_lead_sheet=True)) is True      # generated voices on a lead sheet
