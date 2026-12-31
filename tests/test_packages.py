"""The colour-package configuration (tools/sjjrs/packages.py): the default keeps the old in-code packaging, loading,
validation errors, saving, hashing and the slot / fallback rules of resolve()."""
import copy
import itertools
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))

from sjjrs import config  # noqa: E402
from sjjrs import packages as PK  # noqa: E402
from sjjrs import variants as VR  # noqa: E402


# The 19 default packages before the layout of 2026-12-19 (decision 24), as a user file: the
# slot, fallback, cap and validation rules below are tested on it; the new default layout itself is pinned by
# tests/test_default_packages.py.
OLD_LAYOUT = Path(__file__).parent / 'fixtures' / 'packages_before_2026-12-19.json'


@pytest.fixture
def cfg():
    return PK.load(OLD_LAYOUT, force_default=False)


# The layout of the four packages as it was hard-coded in arrange.py / sjj_rs.py before the configuration file: the
# built-in default keeps their names, folders, suffixes, headings and colours (its slots are the default package set,
# tested in test_default_packages.py); `_old_packages` rebuilds the old slots.
OLD_BASSES = {'blue': ('bass', 'bass_high'), 'green': ('bass_chords_low', 'bass_chords'),
              'yellow': ('bass_melody', 'bass_melody_chords'), 'red': ('bass_walk', 'bass_dropd')}
OLD_RHYTHMS = {'blue': ('rhythm', 'rhythm_simple'), 'green': ('rhythm_power', 'rhythm_finger'),
               'yellow': ('rhythm', 'rhythm_simple'), 'red': ('rhythm', 'rhythm_simple')}
OLD_HEADINGS = {
    'H': {'blue': 'Kék csomag', 'green': 'Zöld csomag', 'yellow': 'Sárga csomag', 'red': 'Piros csomag'},
    'E': {'blue': 'Blue package', 'green': 'Green package', 'yellow': 'Yellow package', 'red': 'Red package'},
    'X': {'blue': 'Blaues Paket', 'green': 'Grünes Paket', 'yellow': 'Gelbes Paket', 'red': 'Rotes Paket'}}
# (folder, DLC-key suffix, title suffix H / E / X) and the drive-lead packages of the old make_projects.py
OLD_PACKAGING = {'blue': ('', '', ('', '', '')), 'green': ('green', 'g', (' [akkordos]', ' [chords]', ' [Akkorde]')),
                 'yellow': ('yellow', 'y', (' [szóló]', ' [solo]', ' [Solo]')),
                 'red': ('red', 'r', (' [drop D]', ' [drop D]', ' [Drop D]'))}
OLD_DRIVE_LEAD = ('green',)
OLD_COVERS = {'blue': ((26, 54, 93), (255, 255, 255), (220, 230, 245)),
              'green': ((30, 98, 56), (255, 255, 255), (220, 240, 225)),
              'yellow': ((232, 190, 40), (40, 30, 0), (60, 45, 0)),
              'red': ((150, 36, 36), (255, 255, 255), (250, 225, 225))}


def _pkg(cfg, pid):
    return next(p for p in cfg['packages'] if p['id'] == pid)


def _old_packages(cfg):
    """`cfg` with only the four packages of the old in-code layout (the default's first four, with their old slots)."""
    old = copy.deepcopy(cfg['packages'][:len(OLD_BASSES)])
    for p in old:
        c = p['id']
        p['lead'] = [PK.entry('lead', 'lead_drive' if c in OLD_DRIVE_LEAD else 'lead_clean')]
        p['rhythm'] = [PK.entry(k) for k in OLD_RHYTHMS[c]]
        p['bass'] = [PK.entry(k) for k in OLD_BASSES[c]]
    return dict(cfg, packages=old)


def test_default_keeps_the_old_packaging(cfg):
    assert [p['id'] for p in cfg['packages'][:4]] == list(OLD_BASSES) == list(OLD_PACKAGING)
    for p in _old_packages(cfg)['packages']:
        c = p['id']
        assert p['name'] == c.capitalize()
        folder, suffix, titles = OLD_PACKAGING[c]
        assert (p['folder'], p['dlc_suffix']) == (folder, suffix)
        assert tuple(p['title_suffix'][lang] for lang in PK.EDITIONS) == titles
        assert p['heading'] == {lang: OLD_HEADINGS[lang][c] for lang in PK.EDITIONS}
        assert PK.cover_colours(p) == OLD_COVERS[c]
        pal = PK.PALETTE[c]
        actual_cover = (tuple(pal['cover']), tuple(pal['text']), tuple(pal['title_text']))
        assert actual_cover == OLD_COVERS[c]



# The packages added
# after the four old ones (their slots: the default package
# set, tested in test_default_packages.py).
NEW_PACKAGES = {
    'purple': ('p', (' [díszített]', ' [expressive]', ' [ausdrucksvoll]'), ('Lila csomag', 'Purple package', 'Lila Paket')),
    'orange': ('o', (' [pengetés]', ' [strumming]', ' [Anschlag]'),
               ('Narancs csomag', 'Orange package', 'Oranges Paket')),
    'brown': ('b', (' [teljes]', ' [full]', ' [voll]'), ('Barna csomag', 'Brown package', 'Braunes Paket')),
    'white': ('w', (' [arpeggio]', ' [arpeggio]', ' [Arpeggio]'), ('Fehér csomag', 'White package', 'Weißes Paket'))}


def test_default_adds_the_new_packages(cfg):
    assert [p['id'] for p in cfg['packages'][4:8]] == list(NEW_PACKAGES)
    for p in cfg['packages'][4:8]:
        suffix, titles, headings = NEW_PACKAGES[p['id']]
        assert (p['name'], p['folder'], p['dlc_suffix'], 'tones' in p) == (p['id'].capitalize(), p['id'], suffix, False)
        pal = PK.PALETTE[p['id']] if p['id'] != 'white' else {   # White: an off-white of its own
            'cover': (236, 234, 226), 'text': (30, 30, 30), 'title_text': (70, 70, 70)}
        assert PK.cover_colours(p) == (pal['cover'], pal['text'], pal['title_text'])
        assert tuple(p['title_suffix'][lang] for lang in PK.EDITIONS) == titles
        assert tuple(p['heading'][lang] for lang in PK.EDITIONS) == headings


def test_default_goes_on_with_black_and_the_teal_package_of_the_guitar_bass_lines(cfg):
    """Teal holds the guitar bass-line parts the other packages push out."""
    black, teal = cfg['packages'][8:10]
    assert (black['id'], teal['id']) == ('black', 'teal')
    assert (teal['name'], teal['folder'], teal['dlc_suffix']) == ('Teal', 'teal', 't')
    assert tuple(teal['title_suffix'][lang] for lang in PK.EDITIONS) == (' [gitárbasszus]', ' [bassline]', ' [Basslinie]')
    assert tuple(teal['heading'][lang] for lang in PK.EDITIONS) == ('Kékeszöld csomag', 'Teal package', 'Türkises Paket')
    assert PK.cover_colours(teal) == ((16, 148, 152), (255, 255, 255), (215, 242, 242))


def test_default_goes_on_with_the_jazz_and_the_high_arpeggio_packages(cfg):
    """Pink and Sky: the walking family and the high arpeggios, in colours
    clearly apart from every other package and from the song table's squares."""
    pink, sky = cfg['packages'][10:12]
    assert [(p['id'], p['name'], p['folder'], p['dlc_suffix']) for p in (pink, sky)] == [
        ('pink', 'Pink', 'pink', 'm'), ('sky', 'Sky', 'sky', 's')]
    assert tuple(pink['title_suffix'][lang] for lang in PK.EDITIONS) == (' [jazz]', ' [jazz]', ' [Jazz]')
    assert tuple(sky['title_suffix'][lang] for lang in PK.EDITIONS) == (
        ' [magas arpeggio]', ' [high arpeggio]', ' [hohes Arpeggio]')
    assert tuple(pink['heading'][lang] for lang in PK.EDITIONS) == ('Rózsaszín csomag', 'Pink package', 'Rosa Paket')
    assert tuple(sky['heading'][lang] for lang in PK.EDITIONS) == (
        'Égszínkék csomag', 'Sky package', 'Himmelblaues Paket')
    assert PK.cover_colours(pink) == ((200, 44, 132), (255, 255, 255), (250, 222, 238))
    assert PK.cover_colours(sky) == ((96, 176, 228), (20, 36, 56), (24, 52, 80))
    for p in (pink, sky):
        assert not any(PK.too_close(p['rgb'], q['rgb']) for q in cfg['packages'] if q is not p), p['id']
        assert not any(PK.too_close(p['rgb'], e['cover']) for e in PK.PALETTE.values()), p['id']


# The style packages: country, rock, latin and chamber
STYLE_PACKAGES = {
    'khaki': ('a', (' [country]', ' [country]', ' [Country]'), ('Khaki csomag', 'Khaki package', 'Khakifarbenes Paket'),
              ((196, 176, 126), (40, 32, 12), (64, 52, 24))),
    'slate': ('l', (' [rock]', ' [rock]', ' [Rock]'), ('Palaszürke csomag', 'Slate package', 'Schiefergraues Paket'),
              ((84, 98, 114), (255, 255, 255), (222, 228, 236))),
    'mint': ('n', (' [bossa nova]', ' [bossa nova]', ' [Bossa nova]'), ('Mentazöld csomag', 'Mint package', 'Mintgrünes Paket'),
             ((122, 204, 162), (16, 48, 32), (24, 64, 44))),
    'lavender': ('v', (' [kamara]', ' [chamber]', ' [Kammermusik]'),
                 ('Levendula csomag', 'Lavender package', 'Lavendelfarbenes Paket'),
                 ((176, 156, 214), (36, 24, 60), (52, 38, 84))),
    # ska, bluegrass and funk (Mint above became the bossa nova package)
    'coral': ('c', (' [ska]', ' [ska]', ' [Ska]'), ('Korallpiros csomag', 'Coral package', 'Korallrotes Paket'),
              ((240, 112, 96), (40, 16, 12), (64, 28, 24))),
    'olive': ('e', (' [bluegrass]', ' [bluegrass]', ' [Bluegrass]'), ('Olívzöld csomag', 'Olive package', 'Olivgrünes Paket'),
              ((110, 110, 30), (255, 255, 255), (233, 233, 221))),
    'lime': ('i', (' [funk]', ' [funk]', ' [Funk]'), ('Limezöld csomag', 'Lime package', 'Limettengrünes Paket'),
             ((150, 200, 40), (24, 40, 0), (38, 50, 10))),
}


def test_default_ends_with_the_seven_style_packages(cfg):
    """Khaki, Slate, Mint, Lavender, Coral, Olive and Lime, in colours clearly apart from every other package and from
    the song table's squares, with readable text."""
    assert [p['id'] for p in cfg['packages'][12:]] == list(STYLE_PACKAGES)
    for p in cfg['packages'][12:]:
        suffix, titles, headings, colours = STYLE_PACKAGES[p['id']]
        assert (p['name'], p['folder'], p['dlc_suffix']) == (p['id'].capitalize(), p['id'], suffix)
        assert tuple(p['title_suffix'][lang] for lang in PK.EDITIONS) == titles
        assert tuple(p['heading'][lang] for lang in PK.EDITIONS) == headings
        assert PK.cover_colours(p) == colours
        assert not any(PK.too_close(p['rgb'], q['rgb']) for q in cfg['packages'] if q is not p), p['id']
        assert not any(PK.too_close(p['rgb'], e['cover']) for e in PK.PALETTE.values()), p['id']
        lum = sorted((PK.luminance(p['rgb']), PK.luminance(p['text'])))
        assert (lum[1] + 0.05) / (lum[0] + 0.05) >= 4.5, p['id']          # WCAG AA contrast of the number


def test_every_variant_is_in_some_default_package(cfg):
    assert PK.used(PK.default()) == set(VR.VARIANTS)
    assert PK.used(_old_packages(cfg)) == {'lead', *itertools.chain(*OLD_RHYTHMS.values(), *OLD_BASSES.values())}

# the built-in tone catalogue: name -> (display name, instrument)
CATALOGUE = {
    'lead_clean': ('Lead Clean', 'guitar'), 'lead_warm': ('Lead Warm', 'guitar'), 'lead_drive': ('Lead Drive', 'guitar'),
    'lead_echo': ('Lead Echo', 'guitar'), 'lead_tremolo': ('Lead Tremolo', 'guitar'),
    'lead_blues': ('Lead Blues', 'guitar'), 'lead_twang': ('Lead Twang', 'guitar'), 'lead_jazz': ('Lead Jazz', 'guitar'),
    'rhythm_clean': ('Rhythm Clean', 'guitar'), 'rhythm_crunch': ('Rhythm Crunch', 'guitar'),
    'guitar_acoustic': ('Acoustic', 'guitar'), 'guitar_12string': ('Acoustic 12-String', 'guitar'),
    'guitar_fingerpick': ('Acoustic Fingerpick', 'guitar'), 'guitar_chorus': ('Clean Chorus', 'guitar'),
    'guitar_tremolo': ('Clean Tremolo', 'guitar'), 'bass_default': ('Bass', 'bass'),
    'bass_vintage': ('Bass Vintage', 'bass'), 'bass_mellow': ('Bass Mellow', 'bass'), 'bass_pick': ('Bass Pick', 'bass'),
    'bass_chorus': ('Bass Chorus', 'bass'), 'bass_twobeat': ('Bass Two-Beat', 'bass'),
    'bass_round': ('Bass Round', 'bass')}

# the variants whose default tone is not their instrument's DEFAULT_TONES entry
OWN_DEFAULT_TONES = {
    'lead_expr': 'lead_warm', 'rhythm_simple': 'guitar_acoustic', 'rhythm_power': 'rhythm_crunch',
    'rhythm_finger': 'guitar_fingerpick', 'rhythm_arp': 'guitar_fingerpick', 'rhythm_arp_expr': 'guitar_fingerpick', 'rhythm_travis': 'guitar_fingerpick', 'rhythm_roll': 'guitar_12string', 'rhythm_chug': 'rhythm_crunch', 'rhythm_pattern': 'guitar_acoustic', 'rhythm_bossa': 'lead_jazz', 'rhythm_bossa_expr': 'lead_jazz',
    'rhythm_carter': 'guitar_acoustic',
    'rhythm_full': 'guitar_acoustic', 'rhythm_triads': 'guitar_chorus', 'rhythm_harmonics': 'guitar_chorus', 'rhythm_voices': 'guitar_fingerpick',
    'rhythm_voices_simple': 'guitar_acoustic', 'rhythm_voices_bass': 'lead_jazz',
    'bass_chords_low': 'bass_pick',
    'bass_chords': 'bass_pick', 'bass_melody_chords': 'bass_pick', 'bass_melody': 'bass_mellow',
    'bass_melody_expr': 'bass_chorus', 'bass_melody_octaves': 'bass_pick', 'bass_melody_octaves_expr': 'bass_chorus', 'bass_melody_slap': 'bass_round', 'bass_melody_slap_expr': 'bass_round', 'bass_walk': 'bass_vintage', 'bass_walk_expr': 'bass_vintage', 'bass_hymn': 'bass_vintage',
    'bass_boomchick': 'bass_twobeat', 'bass_eighths': 'bass_pick', 'bass_slap': 'bass_round', 'bass_slap_expr': 'bass_round', 'bass_bossa': 'bass_mellow', 'bass_bossa_expr': 'bass_mellow', 'bass_arp': 'bass_round', 'bass_arp_high': 'bass_round', 'bass_arp_expr': 'bass_round', 'bass_arp_high_expr': 'bass_chorus',
    'rhythm_bassline_chords': 'rhythm_crunch', 'rhythm_walk': 'lead_jazz', 'rhythm_walk_expr': 'lead_jazz', 'rhythm_walk_comp': 'lead_jazz',
    'lead_low': 'lead_jazz', 'lead_low_expr': 'lead_warm', 'lead_melody_chords_low': 'lead_drive',
    'lead_melody_chords': 'lead_drive', 'lead_harmony': 'lead_twang', 'lead_ska': 'lead_twang', 'lead_tremolo': 'lead_tremolo', 'lead_fills': 'lead_blues',
    'lead_chord_melody': 'lead_jazz'}


def test_default_tone_catalogue(cfg):
    tones = cfg['tones']
    assert list(tones) == list(CATALOGUE)
    for name, (display, inst) in CATALOGUE.items():
        t = tones[name]
        assert (t['instrument'], t['base_tone'], t['in_project']) == (inst, name, True)
        assert t['title']
        assert t['description']
        assert t['style']
        assert set(t['label']) == {'H', 'E', 'X'}
        assert (t['gear']['Key'], t['gear']['Name']) == (name, display)
        assert {'Amp', 'Cabinet'} <= set(t['gear']['GearList'])
        assert t['gear']['ToneDescriptors']
        assert float(t['gear']['Volume']) < 0


def test_variant_default_tones():
    assert VR.DEFAULT_TONES == {'lead': 'lead_clean', 'rhythm': 'rhythm_clean', 'bass': 'bass_default'}
    assert {k: v.tone for k, v in VR.VARIANTS.items() if v.tone != VR.DEFAULT_TONES[v.instrument]} == OWN_DEFAULT_TONES


def test_tone_fits_its_instruments(cfg):
    tones = cfg['tones']
    assert [PK.fits(tones['lead_warm'], i) for i in VR.INSTRUMENTS] == [True, True, False]
    assert [PK.fits({'instrument': 'lead'}, i) for i in VR.INSTRUMENTS] == [True, False, False]
    assert [PK.fits(tones['bass_vintage'], i) for i in VR.INSTRUMENTS] == [False, False, True]
    for key, v in VR.VARIANTS.items():
        assert PK.fits(tones[v.tone], v.instrument), key


def _gear_data():
    """DLC Builder's gear list (tone_gear_data.json of the Rocksmith2014.NET clone) by key; skips without the clone."""
    import os
    rs = config.load()['rocksmith']
    clone = Path(os.environ.get('RS2014NET') or rs['rocksmith2014net_dir'])
    if not clone.is_absolute():
        clone = Path(__file__).resolve().parents[1] / clone
    path = clone / 'samples' / 'DLCBuilder.Domain' / 'Tones' / 'tone_gear_data.json'
    if not path.is_file():
        pytest.skip('the Rocksmith2014.NET clone is missing')
    return {g['Key']: g for g in json.loads(path.read_text(encoding='utf-8-sig'))}


def test_catalogue_tones_use_valid_gear(cfg):
    gear = _gear_data()
    for name, t in cfg['tones'].items():
        for slot, unit in t['gear']['GearList'].items():
            g = gear.get(unit['Key'])
            assert g is not None, f'{name} {slot}: unknown gear {unit["Key"]}'
            assert unit['Type'] == g['Type'], f'{name} {slot}'
            knobs = {k['Key']: k for k in g.get('Knobs') or []}
            for key, value in unit['KnobValues'].items():
                assert key in knobs, f'{name} {slot}: knob {key} is not one of {unit["Key"]}'
                assert knobs[key]['MinValue'] <= value <= knobs[key]['MaxValue'], f'{name} {slot}: {key} = {value}'


def test_palette_has_the_nine_colours(cfg):
    assert 'palette' not in cfg
    pal = PK.PALETTE
    assert list(pal) == ['blue', 'green', 'yellow', 'red', 'orange', 'purple', 'brown', 'black', 'white']
    assert ''.join(c['square'] for c in pal.values()) == '🟦🟩🟨🟥🟧🟪🟫⬛⬜'
    assert all(PK.is_rgb(c[k]) for c in pal.values() for k in ('cover', 'text', 'title_text'))


def test_cover_colours_computed_from_rgb():
    assert PK.cover_colours({'rgb': [20, 40, 100]}) == ((20, 40, 100), (255, 255, 255), (220, 223, 232))
    assert PK.cover_colours({'rgb': [240, 220, 120]}) == ((240, 220, 120), (30, 30, 30), (60, 55, 30))
    assert PK.cover_colours({'rgb': [240, 220, 120], 'text': [1, 2, 3]})[1:] == ((1, 2, 3), (60, 55, 30))
    assert PK.cover_colours({'rgb': [0, 0, 0], 'title_text': [9, 9, 9]})[2] == (9, 9, 9)
    assert PK.luminance((0, 0, 0)) == 0
    assert PK.luminance((255, 255, 255)) == pytest.approx(1)
    assert PK.luminance((10, 10, 10)) == pytest.approx(10 / 255 / 12.92)
    # just above / below LIGHT_LUMINANCE: grey 170 is light (0.402), 169 dark (0.397)
    assert PK.cover_colours({'rgb': [170] * 3})[1] == PK.DARK_TEXT
    assert PK.cover_colours({'rgb': [169] * 3})[1] == (255, 255, 255)


def test_is_rgb_and_too_close():
    assert PK.is_rgb([0, 128, 255])
    assert PK.is_rgb((1, 2, 3))
    assert not any(PK.is_rgb(v) for v in ([0, 0], [0, 0, 0, 0], [0, 0, 256], [-1, 0, 0], [0, 0, 1.0], [True, 0, 0],
                                          '000', None))
    assert PK.too_close([100, 100, 100], [124, 76, 124])
    assert not PK.too_close([100, 100, 100], [125, 100, 100])
    assert not PK.too_close([100, 100, 100], [100, 100, 75])


def _old_colour_basses(keys):
    """arrange.colour_basses as it was before the configuration file (blue's basses, else the first colour's)."""
    out = {c: [k for k in ks if k in keys] for c, ks in OLD_BASSES.items()}
    fallback = out['blue'] or next((v for v in out.values() if v), [])
    out = {c: ks or list(fallback) for c, ks in out.items()}
    return {c: ks for c, ks in out.items() if ks}


def test_resolve_matches_the_old_colour_basses(cfg):
    """Every subset of the old packages' basses, alone and with every other bass of the registry added (those are in no
    old slot, so they must change nothing): a fixed number of cases however many bass variants the registry gains."""
    old = list(dict.fromkeys(itertools.chain(*OLD_BASSES.values())))
    others = set(VR.of('bass')) - set(old)
    assert others                                       # the registry has basses the old packages did not know
    full = {'lead', 'rhythm', 'rhythm_simple', 'rhythm_power', 'rhythm_finger'}
    for r in range(len(old) + 1):
        for keys, extra in itertools.product(itertools.combinations(old, r), (set(), others)):
            got = PK.resolve(_old_packages(cfg), full | set(keys) | extra)
            assert {pid: PK.keys(s['bass']) for pid, s in got.items()} == _old_colour_basses(keys)
            for pid, s in got.items():
                assert PK.keys(s['lead']) == ['lead']
                assert tuple(PK.keys(s['rhythm'])) == OLD_RHYTHMS[pid]
                assert all(e['tone'] for inst in s.values() for e in inst)


def test_resolve_moves_up_and_falls_back(cfg):
    cfg = _old_packages(cfg)                                        # the default's reserves would leave no gap
    cfg['packages'][1]['rhythm'] = [PK.entry('rhythm_power'), PK.entry('rhythm_simple', 'lead_echo'),
                                    PK.entry('rhythm')]
    got = PK.resolve(cfg, {'lead', 'rhythm', 'rhythm_simple', 'bass_high', 'bass_walk'})
    assert got['green']['rhythm'] == [PK.entry('rhythm_simple', 'lead_echo'), PK.entry('rhythm')]   # the 3rd moves up
    assert PK.keys(got['blue']['bass']) == ['bass_high'] == PK.keys(got['green']['bass'])   # fallback: first package
    assert PK.keys(got['red']['bass']) == ['bass_walk']


def test_resolve_skips_a_tone_only_filler(cfg):
    """The same variant with another tone is skipped like an equivalent one (decision of 2026-12-19): never played
    twice in one package, but the next entry moves up."""
    cfg['packages'][0]['lead'] = [PK.entry('lead_expr'), PK.entry('lead', 'lead_twang'), PK.entry('lead'),
                                  PK.entry('lead_low')]
    got = PK.resolve(cfg, {'lead', 'lead_low', 'rhythm', 'bass'})
    assert got['blue']['lead'] == [PK.entry('lead', 'lead_twang'), PK.entry('lead_low')]   # the plain lead once
    got['blue']['lead'][0]['tone'] = 'x'                                    # a copy: the configuration is untouched
    assert cfg['packages'][0]['lead'][1]['tone'] == 'lead_twang'
    assert PK.used(cfg) >= {'lead', 'lead_expr'}
    entries = cfg['packages'][0]['lead']
    assert PK.keys(PK.slot_entries(entries, {'lead', 'lead_low'})) == ['lead', 'lead_low']


def test_slot_entries_put_a_dropped_ones_stand_in_after_the_reserves():
    entries = [PK.entry('bass_walk_expr'), PK.entry('bass_eighths'), PK.entry('bass_hymn', 'bass_round')]
    avail = {'bass_walk', 'bass_eighths', 'bass_hymn'}
    got = PK.slot_entries(entries, avail, {'bass_walk_expr': 'bass_walk'})
    assert got == [PK.entry('bass_eighths'), PK.entry('bass_hymn', 'bass_round'),
                   {'variant': 'bass_walk', 'tone': VR.VARIANTS['bass_walk_expr'].tone}]   # the dropped entry's tone
    # a stand-in already listed is not played twice, a dropped one never
    entries = [PK.entry('bass_walk_expr'), PK.entry('bass_walk', 'bass_pick')]
    assert PK.slot_entries(entries, avail | {'bass_walk_expr'}, {'bass_walk_expr': 'bass_walk'}) == \
        [PK.entry('bass_walk', 'bass_pick')]
    # a stand-in the song does not have stays out
    assert PK.slot_entries([PK.entry('bass_walk_expr')], set(), {'bass_walk_expr': 'bass_walk'}) == []


def test_resolve_takes_the_dropped_ones_from_available(cfg):
    avail = PK.available(['lead', 'rhythm', 'bass_high'], {'bass': 'bass_high'})
    assert avail.dropped == {'bass': 'bass_high'}
    assert 'bass' not in avail
    got = PK.resolve(cfg, avail)
    assert PK.keys(got['blue']['bass']) == ['bass_high']
    assert PK.resolve(cfg, ['lead', 'rhythm', 'bass_high'], {'bass': 'bass_high'}) == got
    assert PK.unplayed(cfg, avail) == []


def test_unplayed_names_a_unique_arrangement_no_package_plays(cfg):
    for p in cfg['packages']:
        p['bass'] = [PK.entry('bass')]
    assert PK.unplayed(cfg, ['lead', 'rhythm', 'bass', 'bass_high']) == ['bass_high']
    assert PK.unplayed(cfg, ['lead', 'rhythm', 'bass', 'bass_high'], {'bass_high': 'bass'}) == []


def test_equivalent_in_package():
    slots = {'lead': [PK.entry('lead')], 'bass': [PK.entry('bass'), PK.entry('bass_high')]}
    assert PK.equivalent_in_package(slots, {}) == []
    assert PK.equivalent_in_package(slots, {'bass_high': 'bass'}) == [('bass', 'bass_high')]
    assert PK.equivalent_in_package({'lead': [PK.entry('lead'), PK.entry('lead', 'lead_twang')]}, {}) == \
        [('lead', 'lead')]


def test_resolve_fallback_takes_the_first_package_that_has_any(cfg):
    got = PK.resolve(cfg, {'lead', 'rhythm', 'bass_walk'})
    assert {pid: PK.keys(s['bass']) for pid, s in got.items()} == {p['id']: ['bass_walk'] for p in cfg['packages']}


def test_resolve_drops_a_package_without_an_instrument(cfg):
    assert PK.resolve(cfg, {'lead', 'bass'}) == {}
    cfg['packages'] = [_pkg(cfg, 'green')]
    cfg['packages'][0]['lead'] = []
    assert PK.resolve(cfg, {'lead', 'rhythm', 'bass'}) == {}


def _two_each(cfg):
    """`cfg` with only blue, which lists two variants of each instrument; and a song that has them all."""
    blue = _pkg(cfg, 'blue')
    blue.update(lead=[PK.entry('lead'), PK.entry('lead_expr')], rhythm=[PK.entry('rhythm'), PK.entry('rhythm_simple')],
                bass=[PK.entry('bass'), PK.entry('bass_high')])
    cfg['packages'] = [blue]
    return cfg, {'lead', 'lead_expr', 'rhythm', 'rhythm_simple', 'bass', 'bass_high'}


def test_drop_bonus_defaults_to_lead(cfg):
    assert PK.MAX_ARRANGEMENTS == 5
    assert PK.DROP_BONUS_DEFAULT == 'lead'
    assert PK.drop_bonus({}) == 'lead'
    assert PK.drop_bonus({'drop_bonus': 'bass'}) == 'bass'
    own = {'black': 'bass', 'olive': 'bass', 'coral': 'rhythm', 'lime': 'rhythm'}   # these keep both leads / basses
    assert all(PK.drop_bonus(p) == own.get(p['id'], 'lead') for p in cfg['packages'])


@pytest.mark.parametrize('drop', [None, *VR.INSTRUMENTS])
def test_resolve_drops_the_chosen_bonus_over_the_cap(cfg, drop):
    cfg, song = _two_each(cfg)
    blue = cfg['packages'][0]
    blue.pop('drop_bonus', None)
    if drop:
        blue['drop_bonus'] = drop
    got = PK.resolve(cfg, song)['blue']
    assert sum(map(len, got.values())) == PK.MAX_ARRANGEMENTS
    for inst in VR.INSTRUMENTS:
        assert got[inst] == blue[inst][:1 if inst == (drop or 'lead') else 2], inst


def test_resolve_drops_nothing_under_the_cap(cfg):
    cfg, song = _two_each(cfg)
    cfg['packages'][0]['drop_bonus'] = 'rhythm'
    got = PK.resolve(cfg, song - {'lead_expr'})['blue']
    assert [len(got[inst]) for inst in VR.INSTRUMENTS] == [1, 2, 2]          # the lead had no bonus: nothing more goes
    got = PK.resolve(cfg, song - {'bass_high'})['blue']
    assert [len(got[inst]) for inst in VR.INSTRUMENTS] == [2, 2, 1]


@pytest.mark.parametrize('drop', VR.INSTRUMENTS)
def test_resolve_never_exceeds_the_cap(cfg, monkeypatch, drop):
    monkeypatch.setattr(PK, 'SLOTS', 3)                     # more to drop than one bonus: the next instruments follow
    cfg, song = _two_each(cfg)
    blue = cfg['packages'][0]
    blue.update(drop_bonus=drop, lead=blue['lead'] + [PK.entry('lead_low')],
                rhythm=blue['rhythm'] + [PK.entry('rhythm_power')], bass=blue['bass'] + [PK.entry('bass_walk')])
    got = PK.resolve(cfg, song | {'rhythm_power', 'bass_walk', 'lead_low'})['blue']
    assert sum(map(len, got.values())) == PK.MAX_ARRANGEMENTS
    order = list(VR.INSTRUMENTS)
    first = order.index(drop)
    assert [len(got[order[(first + i) % 3]]) for i in range(3)] == [1, 1, 3]   # the chosen one first, then the next
    monkeypatch.setattr(PK, 'MAX_ARRANGEMENTS', 2)          # unreachable without dropping a main: mains stay
    got = PK.resolve(cfg, song | {'rhythm_power', 'bass_walk', 'lead_low'})['blue']
    assert [len(got[inst]) for inst in VR.INSTRUMENTS] == [1, 1, 1]


def test_load_accepts_a_user_file_without_drop_bonus(tmp_path, cfg, monkeypatch):
    monkeypatch.delenv(PK.FORCE_DEFAULT_ENV, raising=False)
    for p in cfg['packages']:
        p.pop('drop_bonus', None)
    cfg['packages'][1]['drop_bonus'] = 'bass'
    path = tmp_path / 'packages.json'
    path.write_text(json.dumps({'version': PK.VERSION, 'packages': cfg['packages']}), encoding='utf-8')
    got = PK.load(path)
    assert [PK.drop_bonus(p) for p in got['packages']][:3] == ['lead', 'bass', 'lead']
    assert 'drop_bonus' not in got['packages'][0]


def test_load_prefers_the_user_file(tmp_path, cfg, monkeypatch):
    monkeypatch.delenv(PK.FORCE_DEFAULT_ENV, raising=False)
    user = {'version': 2, 'tones': {'x': {}}, 'packages': [_pkg(cfg, 'yellow')]}
    path = tmp_path / 'packages.json'
    path.write_text(json.dumps(user), encoding='utf-8')
    got = PK.load(path)
    assert [p['id'] for p in got['packages']] == ['yellow']
    assert got['tones'] == cfg['tones']                                  # the tone catalogue is built in
    assert PK.load(path, force_default=True) == PK.load(force_default=True)
    monkeypatch.setenv(PK.FORCE_DEFAULT_ENV, '1')
    assert PK.load(path) == PK.load(force_default=True)


def test_load_without_a_user_file_uses_the_default(tmp_path, cfg, monkeypatch):
    monkeypatch.delenv(PK.FORCE_DEFAULT_ENV, raising=False)
    assert PK.load(tmp_path / 'missing.json') == PK.load(force_default=True)
    monkeypatch.setattr(PK, 'user_path', lambda: tmp_path / 'none.json')
    assert PK.load() == PK.load(force_default=True)


def test_load_reports_an_unreadable_file(tmp_path, monkeypatch):
    monkeypatch.delenv(PK.FORCE_DEFAULT_ENV, raising=False)
    path = tmp_path / 'packages.json'
    path.write_text('{broken', encoding='utf-8')
    with pytest.raises(PK.ConfigError, match='cannot read'):
        PK.load(path)


def test_user_path():
    assert PK.user_path({}) == config.ROOT / 'data' / 'packages.json'
    assert PK.user_path({'rocksmith': {'packages_file': 'x/p.json'}}) == config.ROOT / 'x' / 'p.json'
    assert PK.user_path() == config.ROOT / config.load()['rocksmith']['packages_file']


def test_save_round_trip(tmp_path, cfg):
    cfg['packages'] = cfg['packages'][:2]
    path = tmp_path / 'sub' / 'packages.json'
    PK.save(cfg, path)
    saved = json.loads(path.read_text(encoding='utf-8'))
    assert set(saved) == {'version', 'packages'}
    assert saved['version'] == PK.VERSION == 2
    assert PK.load(path, force_default=False) == cfg


def test_load_refuses_a_file_of_another_schema(tmp_path, cfg, monkeypatch):
    """Only the built-in default was ever in use: no conversion of older layouts, a clear error instead."""
    monkeypatch.delenv(PK.FORCE_DEFAULT_ENV, raising=False)
    path = tmp_path / 'packages.json'
    for user in ({'packages': cfg['packages']}, {'version': 1, 'packages': cfg['packages']}, ['x']):
        path.write_text(json.dumps(user), encoding='utf-8')
        with pytest.raises(PK.ConfigError, match='not a package file of schema version 2 '
                                                 r'\(delete it to use the default packages\)'):
            PK.load(path)
    path.write_text(json.dumps({'version': PK.VERSION}), encoding='utf-8')
    assert PK.load(path) == PK.load(force_default=True)                                            # no packages key: the default ones


def test_save_refuses_an_invalid_configuration(tmp_path, cfg):
    cfg['packages'] = []
    with pytest.raises(PK.ConfigError, match='at least one package'):
        PK.save(cfg, tmp_path / 'p.json')
    assert not (tmp_path / 'p.json').exists()


def test_hash_is_stable_and_sensitive(cfg):
    h = PK.config_hash(cfg)
    reordered = {k: cfg[k] for k in reversed(list(cfg))}
    reordered['_comment'] = 'other'
    assert PK.config_hash(reordered) == h
    assert len(h) == 64
    cfg['packages'][0]['bass'] = [PK.entry('bass_high'), PK.entry('bass')]
    assert PK.config_hash(cfg) != h
    h = PK.config_hash(cfg)
    cfg['packages'][0]['bass'][0]['tone'] = 'bass_pick'
    assert PK.config_hash(cfg) != h


def _broken(cfg, change):
    bad = copy.deepcopy(cfg)
    change(bad)
    return bad


@pytest.mark.parametrize('change, message', [
    (lambda c: c.pop('tones'), "missing 'tones'"),
    (lambda c: c.update(packages={}), 'at least one package'),
    (lambda c: c['packages'][1].pop('heading'), "package 'green': missing heading"),
    (lambda c: c['packages'].append('odd'), "package 'odd': missing"),
    (lambda c: c['packages'][2].pop('rgb'), "package 'yellow': missing rgb"),
    (lambda c: c['packages'][2].pop('name'), "package 'yellow': missing name"),
    (lambda c: c['packages'][2].update(name=' '), "package 'yellow': the name must not be empty"),
    (lambda c: c['packages'][2].update(name=3), "package 'yellow': the name must not be empty"),
    (lambda c: c['packages'][2].update(rgb=[1, 2]), "package 'yellow': rgb must be three whole numbers"),
    (lambda c: c['packages'][2].update(text=[1, 2, 300]), "package 'yellow': text must be three whole numbers"),
    (lambda c: c['packages'][2].update(title_text='x'), "package 'yellow': title_text must be three whole numbers"),
    (lambda c: c['packages'][2].update(name=' blue '), "package 'yellow': duplicate name ' blue '"),
    (lambda c: c['packages'][3].update(rgb=[40, 70, 110]),
     "package 'red': colour .40, 70, 110. is too close to the colour .26, 54, 93. of package 'blue'"),
    (lambda c: c['packages'][0]['title_suffix'].pop('X'), "package 'blue': title_suffix needs"),
    (lambda c: c['packages'][0]['heading'].update(D='x'), "package 'blue': heading needs"),
    (lambda c: c['packages'][3]['bass'].append({'variant': 'bass_nope', 'tone': 'bass_default'}),
     "package 'red': unknown variant 'bass_nope' in bass"),
    (lambda c: c['packages'][3]['rhythm'].append({'variant': 'bass', 'tone': 'rhythm_clean'}),
     "variant 'bass' is a bass variant, listed under rhythm"),
    (lambda c: c['packages'][3]['bass'].append('bass_walk'), "package 'red': bass entry 'bass_walk' must be"),
    (lambda c: c['packages'][3]['bass'].append({'variant': 'bass'}), "package 'red': bass entry"),
    (lambda c: c['packages'][3].update(bass='bass'), "package 'red': bass must be a list of slot entries"),
    (lambda c: c['packages'][0].update(tones={}), "package 'blue': per-package tone overrides are gone"),
    (lambda c: c['packages'][2].update(drop_bonus='vocals'), "package 'yellow': drop_bonus must be one of lead, rhythm"),
    (lambda c: c['packages'][2].update(drop_bonus=None), "package 'yellow': drop_bonus must be one of"),
    (lambda c: c['packages'][0]['lead'][0].update(tone='lead_fuzz'), "unknown tone 'lead_fuzz' for 'lead'"),
    (lambda c: c['packages'][0]['bass'][0].update(tone='lead_drive'), "'lead_drive' is a guitar tone, 'bass' a bass"),
    (lambda c: c['packages'][0]['lead'][0].update(tone='bass_vintage'), "'bass_vintage' is a bass tone, 'lead' a lead"),
    (lambda c: c['packages'][0]['bass'].append(dict(c['packages'][0]['bass'][0])),
     "package 'blue': 'bass' with the tone 'bass_default' stands twice in bass"),
    (lambda c: c['tones']['guitar_acoustic'].update(instrument='bass'),
     "default tone 'guitar_acoustic' of variant 'rhythm_simple' is a bass tone"),
    (lambda c: c['packages'][1].update(id='blue'), "package 'blue': duplicate id 'blue'"),
    (lambda c: c['packages'][2].update(folder='green'), "package 'yellow': duplicate folder 'green'"),
    (lambda c: c['packages'][2].update(dlc_suffix='r'), "package 'red': duplicate dlc_suffix 'r'"),
    (lambda c: c['tones']['lead_clean'].update(instrument='drums'), "tone 'lead_clean': instrument"),
    (lambda c: c['tones']['lead_drive'].pop('gear'), "tone 'lead_drive': missing 'gear'"),
    (lambda c: c['tones'].pop('rhythm_clean'), "default tone 'rhythm_clean' of variant 'rhythm'"),
])
def test_validate_names_the_entry(cfg, change, message):
    broken = _broken(cfg, change)
    with pytest.raises(PK.ConfigError, match=message.replace('(', r'\(')):
        PK.validate(broken)
