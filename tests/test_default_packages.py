"""The built-in default package set against the arrangements the 164 Hungarian songs have.

`tests/fixtures/equivalence_H.json` (written by `tools/duplicate_arrangements.py --json` from a `--all-variants`
generation of the H book) is {"songs": {NNN: [[kept, dropped...], ...]}}: every equivalence class of every song
(sjjrs.equivalence; singletons included), so the built variants are the union and the dropped ones are the classes'
later members. Keys and song numbers only. A step that adds or changes a variant regenerates it, as it updates
`tests/fixtures/variant_availability_H.json` ({song number: [variant keys]}, the `parts` keys of the song reports).

The rules (decision 24 of docs/technicalDecisions.md):
every unique arrangement of every song is in at least one package of that song, and no package plays two equivalent
arrangements.
"""
import json
from collections import Counter
from pathlib import Path

import pytest

import sjjrs.packages as PK
import sjjrs.variants as VR

FIXTURE = Path(__file__).parent / 'fixtures' / 'variant_availability_H.json'
EQUIVALENCE = Path(__file__).parent / 'fixtures' / 'equivalence_H.json'

# the variants a song has only with a bass stem (registry: available=_has_stem)
STEM_VARIANTS = {'bass_stem', 'rhythm_stembass', 'bass_arp_expr', 'bass_arp_high_expr'}

# Songs (of the equivalence fixture, with stems) in which a bass slot entry is one of the chosen ones, in slot order;
# a dropped entry's kept stand-in counts for the stand-in.
BASS_COUNTS = {
    'blue': [('bass', 147), ('bass_high', 164), ('bass_hymn', 17)],
    'orange': [('bass_expr', 143), ('bass_high_expr', 163), ('bass_high', 21)],
    'yellow': [('bass_hymn', 164), ('bass_dropd', 70), ('bass', 87)],
    'red': [('bass_chords', 148), ('bass_chords_low', 131), ('bass_hymn', 33)],
    'purple': [('bass_melody', 164), ('bass_melody_expr', 163)],
    'brown': [('bass_stem', 163), ('bass_arp_expr', 164), ('bass_hymn', 1), ('bass_arp', 0)],
    'green': [('bass_octaves', 164), ('bass_slap', 164), ('bass_eighths', 0)],
    'teal': [('bass_melody_octaves', 164), ('bass_melody_octaves_expr', 152), ('bass_melody_chords', 12),
             ('bass_octaves', 0)],
    'white': [('bass_arp', 164), ('bass_arp_high', 164)],
    'lavender': [('bass_arp_high_expr', 164), ('bass_melody_chords', 161), ('bass_arp_high', 3), ('bass_melody', 0)],
    'khaki': [('bass_walk', 164), ('bass_walk_expr', 148), ('bass_boomchick', 15)],
    'olive': [('bass_boomchick', 163), ('bass_walk', 164)],
    'pink': [('bass_walk_expr', 148), ('bass_walk', 164)],
    'mint': [('bass_bossa', 149), ('bass_bossa_expr', 149), ('bass_boomchick', 22)],
    'coral': [('bass_walk_expr', 148), ('bass_eighths', 164), ('bass_walk', 16)],
    'lime': [('bass_slap_expr', 164), ('bass_octaves_expr', 164)],
    'slate': [('bass_melody_slap', 164), ('bass_melody_slap_expr', 162), ('bass_slap', 2)],
}


@pytest.fixture(scope='module')
def availability():
    return {int(n): keys for n, keys in json.loads(FIXTURE.read_text(encoding='utf-8')).items()}


@pytest.fixture(scope='module')
def classes():
    return {int(n): c for n, c in json.loads(EQUIVALENCE.read_text(encoding='utf-8'))['songs'].items()}


def song(classes_of_song, stems=True):
    """(PK.Available of the song's kept variants carrying its dropped ones, {dropped: kept}); without `stems` the stem
    variants are not built (a user without the Demucs venv), so a class keeps its first non-stem member."""
    cls = [[k for k in c if stems or k not in STEM_VARIANTS] for c in classes_of_song]
    cls = [c for c in cls if c]
    dropped = {d: c[0] for c in cls for d in c[1:]}
    return PK.available([c[0] for c in cls], dropped), dropped


@pytest.fixture(scope='module')
def resolved(classes):
    cfg = PK.default()
    return {n: PK.resolve(cfg, song(c)[0]) for n, c in classes.items()}


def test_fixture_holds_variant_keys_of_all_songs(availability):
    assert sorted(availability) == list(range(1, 165))
    assert all(keys and set(keys) <= set(VR.VARIANTS) for keys in availability.values())


def test_equivalence_fixture_covers_every_song_and_every_registry_variant(classes):
    """A registry variant missing here was added or renamed without regenerating the fixture
    (tools/duplicate_arrangements.py --json on a --all-variants generation)."""
    assert sorted(classes) == list(range(1, 165))
    built = {k for cs in classes.values() for c in cs for k in c}
    assert built == set(VR.VARIANTS)
    for n, cs in classes.items():
        keys = [k for c in cs for k in c]
        assert len(keys) == len(set(keys)), n
        for c in cs:
            assert c == sorted(c, key=list(VR.VARIANTS).index), (n, c)      # the first in registry order is kept


def test_every_package_is_made_in_every_song_within_the_cap(resolved):
    ids = [p['id'] for p in PK.default()['packages']]
    for n, packages in resolved.items():
        assert list(packages) == ids, n
        for pid, slots in packages.items():
            assert sum(map(len, slots.values())) <= PK.MAX_ARRANGEMENTS, (n, pid)
            assert all(slots[inst] for inst in VR.INSTRUMENTS), (n, pid)
            assert len(slots['lead']) == 1 or pid == 'purple', (n, pid)    # only Swapped roles lists a reserve lead


def test_bass_slot_counts(resolved):
    cfg = PK.default()
    for package in cfg['packages']:
        pid = package['id']
        counts = Counter(e['variant'] for packages in resolved.values() for e in packages[pid]['bass'])
        assert [e['variant'] for e in package['bass']] == [k for k, _ in BASS_COUNTS[pid]], pid
        assert [(k, counts[k]) for k, _ in BASS_COUNTS[pid]] == BASS_COUNTS[pid], pid


def test_choir_and_organ_play_the_inner_voices(resolved, classes):
    for n, packages in resolved.items():
        _, dropped = song(classes[n])
        if not {'rhythm_voices', 'rhythm_voices_simple', 'rhythm_voices_bass'} & set(dropped):
            assert [e['variant'] for e in packages['yellow']['rhythm']] == ['rhythm_voices', 'rhythm_voices_simple'], n
            assert [e['variant'] for e in packages['red']['rhythm']][0] == 'rhythm_voices_bass', n
        assert [e['variant'] for e in packages['blue']['rhythm']] == ['rhythm', 'rhythm_simple'], n


def test_default_set_is_the_planned_one():
    cfg = PK.default()
    assert [p['name'] for p in cfg['packages']] == ['Blue', 'Orange', 'Yellow', 'Red', 'Purple', 'Brown', 'Green', 'Teal',
                                                    'White', 'Lavender', 'Khaki', 'Olive', 'Pink', 'Mint', 'Coral',
                                                    'Lime', 'Slate']
    assert [p['dlc_suffix'] for p in cfg['packages']] == ['', 'o', 'y', 'r', 'p', 'b', 'g', 't', 'w', 'v', 'a', 'e',
                                                          'm', 'n', 'c', 'i', 'l']
    assert all('drop_bonus' not in p for p in cfg['packages'])                # the lead's reserve goes first
    tones = cfg['tones']
    for package in cfg['packages']:
        for inst in VR.INSTRUMENTS:
            for e in package[inst]:
                assert VR.VARIANTS[e['variant']].instrument == inst
                assert e['tone'] in tones
    got = {p['id']: tuple(', '.join(f"{e['variant']}:{e['tone']}" for e in p[inst]) for inst in VR.INSTRUMENTS)
           for p in cfg['packages']}
    assert got == PLANNED
    assert {p['id']: p['title_suffix']['E'] for p in cfg['packages']} == STYLES


def test_no_package_lists_a_variant_twice():
    for p in PK.default()['packages']:
        listed = [e['variant'] for inst in VR.INSTRUMENTS for e in p[inst]]
        assert len(listed) == len(set(listed)), p['id']


# The table of the default layout (approved 2026-12-19): lead, rhythm, bass entries (variant:tone), main,
# bonus, then the reserves.
PLANNED = {
    'blue': ('lead:lead_clean', 'rhythm:rhythm_clean, rhythm_simple:guitar_acoustic',
             'bass:bass_default, bass_high:bass_pick, bass_hymn:bass_vintage'),
    'orange': ('lead_expr:lead_warm', 'rhythm_pattern:guitar_acoustic, rhythm_full:guitar_12string',
               'bass_expr:bass_default, bass_high_expr:bass_round, bass_high:bass_default'),
    'yellow': ('lead:guitar_fingerpick',
               'rhythm_voices:guitar_fingerpick, rhythm_voices_simple:guitar_acoustic, rhythm_voices_bass:lead_jazz',
               'bass_hymn:bass_vintage, bass_dropd:bass_default, bass:bass_default'),
    'red': ('lead_harmony:guitar_chorus',
            'rhythm_voices_bass:guitar_tremolo, rhythm_hymnbass:rhythm_clean, rhythm_voices:guitar_fingerpick',
            'bass_chords:bass_round, bass_chords_low:bass_pick, bass_hymn:bass_vintage'),
    'purple': ('lead_melody_chords_low:lead_drive, lead_low:lead_jazz',
               'rhythm_bassline:rhythm_clean, rhythm_bassline_dropd:rhythm_clean, rhythm_hymnbass:rhythm_clean',
               'bass_melody:bass_mellow, bass_melody_expr:bass_chorus'),
    'brown': ('lead_low_expr:lead_warm',
              'rhythm_stembass:rhythm_clean, rhythm_bassline_expr:rhythm_clean, rhythm_hymnbass:rhythm_clean',
              'bass_stem:bass_default, bass_arp_expr:bass_round, bass_hymn:bass_vintage, bass_arp:bass_round'),
    'green': ('lead_fills:lead_blues', 'rhythm_power:rhythm_crunch, rhythm_chug:rhythm_crunch',
              'bass_octaves:bass_default, bass_slap:bass_round, bass_eighths:bass_pick'),
    'teal': ('lead_melody_chords:lead_drive', 'rhythm_bassline_chords:rhythm_crunch, rhythm_power:rhythm_crunch',
             'bass_melody_octaves:bass_pick, bass_melody_octaves_expr:bass_chorus, bass_melody_chords:bass_pick, '
             'bass_octaves:bass_default'),
    'white': ('lead_expr:lead_echo', 'rhythm_finger:guitar_fingerpick, rhythm_arp:guitar_12string',
              'bass_arp:bass_round, bass_arp_high:bass_round'),
    'lavender': ('lead_descant:lead_clean', 'rhythm_arp_expr:guitar_fingerpick, rhythm_harmonics:guitar_chorus',
                 'bass_arp_high_expr:bass_chorus, bass_melody_chords:bass_pick, bass_arp_high:bass_round, '
                 'bass_melody:bass_mellow'),
    'khaki': ('lead_harmony:lead_twang',
              'rhythm_travis:guitar_fingerpick, rhythm_carter:guitar_acoustic, rhythm_boomchick:rhythm_clean',
              'bass_walk:bass_vintage, bass_walk_expr:bass_vintage, bass_boomchick:bass_twobeat'),
    'olive': ('lead_tremolo:lead_tremolo', 'rhythm_roll:guitar_12string, rhythm_boomchick:rhythm_clean',
              'bass_boomchick:bass_twobeat, bass_walk:bass_vintage'),
    'pink': ('lead_low:lead_jazz', 'rhythm_walk:lead_jazz, rhythm_walk_comp:lead_jazz, rhythm_walk_expr:lead_jazz',
             'bass_walk_expr:bass_vintage, bass_walk:bass_vintage'),
    'mint': ('lead_chord_melody:lead_jazz', 'rhythm_bossa:lead_jazz, rhythm_bossa_expr:lead_jazz',
             'bass_bossa:bass_mellow, bass_bossa_expr:bass_mellow, bass_boomchick:bass_twobeat'),
    'coral': ('lead_ska:lead_twang', 'rhythm_ska:rhythm_clean, rhythm_walk_expr:lead_jazz, rhythm_walk:lead_jazz',
              'bass_walk_expr:bass_vintage, bass_eighths:bass_pick, bass_walk:bass_vintage'),
    'lime': ('lead_fills:lead_echo', 'rhythm_funk:rhythm_clean, rhythm_triads:guitar_chorus',
             'bass_slap_expr:bass_round, bass_octaves_expr:bass_default'),
    'slate': ('lead_ska:lead_clean', 'rhythm_funk:rhythm_clean, rhythm_ska:rhythm_clean',
              'bass_melody_slap:bass_round, bass_melody_slap_expr:bass_round, bass_slap:bass_round'),
}

STYLES = {'blue': '', 'orange': ' [acoustic]', 'yellow': ' [choir]', 'red': ' [organ]', 'purple': ' [swapped roles]',
          'brown': ' [recording]', 'green': ' [rock]', 'teal': ' [octaves]', 'white': ' [fingerstyle]',
          'lavender': ' [chamber]', 'khaki': ' [country]', 'olive': ' [bluegrass]', 'pink': ' [jazz]',
          'mint': ' [bossa nova]', 'coral': ' [ska]', 'lime': ' [funk]', 'slate': ' [slap]'}


def test_every_variant_is_played_by_some_default_package_in_some_song(resolved):
    """Listed is not enough: a variant behind two that every song has would never reach a package."""
    played = {e['variant'] for packages in resolved.values() for slots in packages.values()
              for entries in slots.values() for e in entries}
    assert played == set(VR.VARIANTS)


def test_stem_variants_are_the_ones_the_registry_makes_only_with_a_stem():
    assert {k for k, v in VR.VARIANTS.items() if v.available is VR._has_stem} == STEM_VARIANTS


@pytest.mark.parametrize('stems', [True, False], ids=['with_stems', 'without_stems'])
def test_every_unique_arrangement_of_every_song_is_in_some_package_of_that_song(classes, stems):
    """The coverage rule (2026-12-19); the second case is a user without the Demucs venv (no bass stems)."""
    cfg = PK.default()
    for n, cs in sorted(classes.items()):
        avail, dropped = song(cs, stems)
        assert PK.unplayed(cfg, avail) == [], n
        for slots in PK.resolve(cfg, avail).values():
            played = [e['variant'] for es in slots.values() for e in es]
            assert not set(played) & set(dropped), n


@pytest.mark.parametrize('stems', [True, False], ids=['with_stems', 'without_stems'])
def test_no_package_plays_two_equivalent_arrangements(classes, stems):
    cfg = PK.default()
    for n, cs in sorted(classes.items()):
        avail, dropped = song(cs, stems)
        for pid, slots in PK.resolve(cfg, avail).items():
            assert PK.equivalent_in_package(slots, dropped) == [], (n, pid)
