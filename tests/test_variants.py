"""The variant registry (tools/sjjrs/variants.py): complete entries, derived tables and builders that call arrange."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))

from sjjrs import arrange as AR  # noqa: E402
from sjjrs import variants as VR  # noqa: E402

EXISTING = ['lead', 'rhythm', 'rhythm_simple', 'rhythm_power', 'rhythm_finger', 'bass', 'bass_high', 'bass_dropd',
            'bass_chords', 'bass_chords_low', 'bass_melody', 'bass_melody_chords', 'bass_walk']


def test_every_existing_variant_is_registered_in_order():
    assert [k for k in VR.VARIANTS if k in EXISTING] == EXISTING
    assert [k for k in VR.VARIANTS if k not in EXISTING] == ['lead_expr', 'lead_low', 'lead_low_expr', 'lead_melody_chords_low', 'lead_melody_chords', 'lead_harmony', 'lead_ska', 'lead_chord_melody', 'lead_descant', 'lead_tremolo', 'lead_fills', 'rhythm_chug', 'rhythm_arp', 'rhythm_arp_expr', 'rhythm_travis', 'rhythm_roll', 'rhythm_pattern', 'rhythm_bossa', 'rhythm_bossa_expr',
                                                                     'rhythm_full', 'rhythm_boomchick', 'rhythm_carter', 'rhythm_triads', 'rhythm_harmonics', 'rhythm_voices', 'rhythm_voices_simple', 'rhythm_voices_bass', 'rhythm_bassline', 'rhythm_bassline_expr', 'rhythm_bassline_dropd', 'rhythm_bassline_chords', 'rhythm_walk', 'rhythm_walk_expr', 'rhythm_walk_comp', 'rhythm_ska', 'rhythm_funk', 'rhythm_hymnbass', 'rhythm_stembass', 'bass_walk_expr', 'bass_boomchick', 'bass_eighths', 'bass_octaves', 'bass_octaves_expr', 'bass_slap', 'bass_slap_expr', 'bass_bossa', 'bass_bossa_expr', 'bass_arp', 'bass_arp_high', 'bass_arp_expr', 'bass_arp_high_expr', 'bass_melody_expr', 'bass_melody_octaves', 'bass_melody_octaves_expr', 'bass_melody_slap', 'bass_melody_slap_expr', 'bass_expr', 'bass_high_expr',
                                                                     'bass_hymn', 'bass_stem']
    assert not any(VR.VARIANTS[k].sections for k in EXISTING)          # the existing ones keep their sections


def test_entries_are_complete():
    for k, v in VR.VARIANTS.items():
        assert v.key == k
        assert v.instrument in VR.INSTRUMENTS
        assert v.description
        assert set(v.intro) == {'H', 'E', 'X'}
        assert all(v.intro.values())
        assert v.tone == (v.default_tone or VR.DEFAULT_TONES[v.instrument])   # own tones: test_packages
        if k not in ('bass_stem', 'bass_arp_expr', 'bass_arp_high_expr', 'rhythm_voices', 'rhythm_voices_simple',
                     'rhythm_voices_bass', 'rhythm_stembass'):       # the only ones with an availability rule
            assert v.available(object()) is True
        assert (v.bass is not None) == (v.instrument == 'bass')
        assert (v.xml_slot is None) == (v.instrument == 'bass')


def test_bass_stem_needs_the_stem_values():
    stem = VR.VARIANTS['bass_stem']
    assert stem.available(type('Song', (), {'stem_grid': {0: {}}})) is True
    assert stem.available(type('Song', (), {'stem_grid': None})) is False
    assert stem.available(object()) is False
    assert stem.sections
    assert stem.bass == (-12, False, False, False)


def test_bass_hymn_is_for_every_song():
    for key in ('bass_hymn', 'rhythm_hymnbass'):
        for lead in (True, False):                     # a lead sheet and a four-part song
            assert VR.VARIANTS[key].available(type('Song', (), {'is_lead_sheet': lead})) is True
    hymn = VR.VARIANTS['bass_hymn']
    assert hymn.sections
    assert hymn.bass == (-12, False, False, False)


def test_instrument_views_and_texts():
    assert list(VR.of('rhythm')) == ['rhythm', 'rhythm_simple', 'rhythm_power', 'rhythm_chug', 'rhythm_finger', 'rhythm_arp', 'rhythm_arp_expr', 'rhythm_travis', 'rhythm_roll',
                                      'rhythm_pattern', 'rhythm_bossa', 'rhythm_bossa_expr', 'rhythm_full', 'rhythm_boomchick', 'rhythm_carter', 'rhythm_triads', 'rhythm_harmonics', 'rhythm_voices',
                                      'rhythm_voices_simple', 'rhythm_voices_bass', 'rhythm_bassline', 'rhythm_bassline_expr', 'rhythm_bassline_dropd', 'rhythm_bassline_chords', 'rhythm_walk', 'rhythm_walk_expr', 'rhythm_walk_comp', 'rhythm_ska', 'rhythm_funk', 'rhythm_hymnbass', 'rhythm_stembass']
    assert VR.descriptions('lead') == {k: VR.VARIANTS[k].description for k in ('lead', 'lead_expr', 'lead_low', 'lead_low_expr', 'lead_melody_chords_low', 'lead_melody_chords', 'lead_harmony', 'lead_ska', 'lead_chord_melody', 'lead_descant', 'lead_tremolo', 'lead_fills')}
    assert VR.intro_texts('X')['lead_expr'] == 'Lead: Melodie, ausdrucksvoll'
    assert VR.intro_texts('E')['bass_dropd'] == 'Bonus bass: low octave, drop D'
    assert VR.intro_texts('E')['rhythm_arp'] == 'Rhythm: fingerstyle, chord shapes'
    assert VR.intro_texts('H')['rhythm_pattern'] == 'Ritmus: pengetés'
    assert VR.intro_texts('X')['rhythm_full'] == 'Rhythmus: volle Akkorde'
    assert VR.intro_texts('E')['rhythm_boomchick'] == 'Rhythm: boom-chick'
    assert VR.intro_texts('H')['rhythm_carter'] == 'Ritmus: basszusfutam és pengetés'
    assert VR.intro_texts('X')['rhythm_triads'] == 'Rhythmus: Dreiklänge'
    assert VR.intro_texts('E')['rhythm_chug'] == 'Rhythm: palm-muted power chords'
    assert VR.intro_texts('X')['rhythm_bossa'] == 'Rhythmus: Bossa nova'
    assert VR.intro_texts('H')['rhythm_harmonics'] == 'Ritmus: flageolett'
    assert VR.intro_texts('X')['lead_harmony'] == 'Lead: Melodie in Terzen'
    assert VR.intro_texts('E')['rhythm_arp_expr'] == 'Rhythm: fingerstyle, chord shapes, expressive'
    assert [v.xml_slot for v in VR.of('rhythm').values()] == ['main', 'bonus', 'main', 'main', 'bonus', 'main', 'main', 'main', 'main', 'main', 'main', 'main', 'main', 'main', 'main'] + ['main'] * 16


def test_arrange_tables_are_derived_from_the_registry():
    assert AR.BASS_VARIANTS == {k: v.bass for k, v in VR.of('bass').items()}
    assert AR.BASS_VARIANTS['bass_melody'] == (None, False, False, True)


def test_builders_call_arrange(monkeypatch):
    calls = []
    monkeypatch.setattr(AR, 'build_lead', lambda s: calls.append(('lead', s)))
    monkeypatch.setattr(AR, 'build_lead_expr', lambda s: calls.append(('legato', s)))
    monkeypatch.setattr(AR, 'build_rhythm', lambda s, simple: calls.append(('rhythm', simple)))
    monkeypatch.setattr(AR, 'build_rhythm_power', lambda s: calls.append(('power', s)))
    monkeypatch.setattr(AR, 'build_rhythm_chug', lambda s: calls.append(('chug', s)))
    monkeypatch.setattr(AR, 'build_rhythm_finger', lambda s: calls.append(('finger', s)))
    monkeypatch.setattr(AR, 'build_rhythm_arp', lambda s: calls.append(('arp', s)))
    monkeypatch.setattr(AR, 'build_rhythm_arp_expr', lambda s: calls.append(('arp_expr', s)))
    monkeypatch.setattr(AR, 'build_rhythm_travis', lambda s: calls.append(('travis', s)))
    monkeypatch.setattr(AR, 'build_rhythm_roll', lambda s: calls.append(('roll', s)))
    monkeypatch.setattr(AR, 'build_rhythm_pattern', lambda s: calls.append(('pattern', s)))
    monkeypatch.setattr(AR, 'build_rhythm_bossa', lambda s: calls.append(('bossa', s)))
    monkeypatch.setattr(AR, 'build_rhythm_bossa_expr', lambda s: calls.append(('bossa_expr', s)))
    monkeypatch.setattr(AR, 'build_rhythm_full', lambda s: calls.append(('full', s)))
    monkeypatch.setattr(AR, 'build_rhythm_boomchick', lambda s: calls.append(('boomchick', s)))
    monkeypatch.setattr(AR, 'build_rhythm_carter', lambda s: calls.append(('carter', s)))
    monkeypatch.setattr(AR, 'build_rhythm_triads', lambda s: calls.append(('triads', s)))
    monkeypatch.setattr(AR, 'build_rhythm_harmonics', lambda s: calls.append(('harmonics', s)))
    monkeypatch.setattr(AR, 'build_rhythm_voices', lambda s: calls.append(('voices', s)))
    monkeypatch.setattr(AR, 'build_rhythm_voices_simple', lambda s: calls.append(('voices_simple', s)))
    monkeypatch.setattr(AR, 'build_rhythm_voices_bass', lambda s: calls.append(('voices_bass', s)))
    monkeypatch.setattr(AR, 'build_bass', lambda s, variant: calls.append(('bass', variant)))
    for k in ('lead', 'lead_expr', 'rhythm', 'rhythm_simple', 'rhythm_power', 'rhythm_chug', 'rhythm_finger', 'rhythm_arp', 'rhythm_arp_expr', 'rhythm_travis', 'rhythm_roll', 'rhythm_pattern', 'rhythm_bossa', 'rhythm_bossa_expr',
              'rhythm_full', 'rhythm_boomchick', 'rhythm_carter', 'rhythm_triads', 'rhythm_harmonics', 'rhythm_voices', 'rhythm_voices_simple', 'rhythm_voices_bass', 'bass_walk'):
        VR.VARIANTS[k].build('S')
    assert calls == [('lead', 'S'), ('legato', 'S'), ('rhythm', False), ('rhythm', True), ('power', 'S'), ('chug', 'S'), ('finger', 'S'), ('arp', 'S'),
                     ('arp_expr', 'S'), ('travis', 'S'), ('roll', 'S'), ('pattern', 'S'), ('bossa', 'S'), ('bossa_expr', 'S'), ('full', 'S'), ('boomchick', 'S'), ('carter', 'S'), ('triads', 'S'), ('harmonics', 'S'), ('voices', 'S'), ('voices_simple', 'S'), ('voices_bass', 'S'),
                     ('bass', 'bass_walk')]


def test_guitar_copies_follow_their_sources():
    pairs = {'rhythm_bassline': 'bass', 'rhythm_bassline_expr': 'bass_expr', 'rhythm_bassline_dropd': 'bass_dropd', 'rhythm_bassline_chords': 'bass_chords_low',
             'rhythm_walk': 'bass_walk', 'rhythm_walk_expr': 'bass_walk_expr', 'rhythm_hymnbass': 'bass_hymn', 'rhythm_stembass': 'bass_stem'}
    tones = {'rhythm_bassline_chords': 'rhythm_crunch', 'rhythm_walk': 'lead_jazz', 'rhythm_walk_expr': 'lead_jazz'}
    lead = type('Song', (), {'is_lead_sheet': True, 'stem_grid': {0: {}}})
    plain = type('Song', (), {'is_lead_sheet': False, 'stem_grid': None})
    for k, src in pairs.items():
        v = VR.VARIANTS[k]
        assert v.instrument == 'rhythm'
        assert v.sections
        assert v.xml_slot == 'main'
        assert v.bass is None
        assert v.tone == tones.get(k, 'rhythm_clean')
        assert v.available(lead) == VR.VARIANTS[src].available(lead)
        assert v.available(plain) == VR.VARIANTS[src].available(plain)


def test_guitar_copy_builders_call_build_bassline(monkeypatch):
    calls = []
    monkeypatch.setattr(AR, 'build_bassline', lambda s, source, key: calls.append((source, key)))
    VR.VARIANTS['rhythm_bassline_dropd'].build('S')
    VR.VARIANTS['rhythm_walk'].build('S')
    assert calls == [('bass_dropd', 'rhythm_bassline_dropd'), ('bass_walk', 'rhythm_walk')]
