"""The package editor's model (tools/sjjgui/packageedit.py): package and slot-entry editing, reach / reserve rows, the
entries' tones, validation before save, change detection and the generated folders a save deletes."""
import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from sjjgui import packageedit as PE  # noqa: E402
from sjjgui import songs  # noqa: E402
from sjjrs import arrange, config  # noqa: E402
from sjjrs import packages as PK  # noqa: E402
from sjjrs import variants as VR  # noqa: E402


@pytest.fixture
def ed():
    return PE.PackageEditor(PK.load(force_default=True))


def _key(instrument, n=0):
    return list(VR.of(instrument))[n]


def test_editing_works_on_a_copy(ed):
    ed.set_rgb('blue', [60, 60, 60])
    assert ed.saved['packages'][0]['rgb'] == [26, 54, 93]
    assert ed.package('blue')['rgb'] == [60, 60, 60]
    assert ed.result() == ed.cfg
    assert ed.result() is not ed.cfg
    assert ed.changed()


def test_unchanged_after_load_and_after_undoing_an_edit(ed):
    assert not ed.changed()
    assert ed.errors() == []
    ed.set_name('blue', 'heading', 'E', 'X')
    ed.set_name('blue', 'heading', 'E', ed.saved['packages'][0]['heading']['E'])
    assert not ed.changed()


def test_a_name_change_counts_as_a_change(ed):
    ed.set_name('green', 'title_suffix', 'X', ' [neu]')
    assert ed.changed()
    assert ed.package('green')['title_suffix']['X'] == ' [neu]'


def test_set_name_rejects_unknown_fields(ed):
    with pytest.raises(PE.EditError):
        ed.set_name('blue', 'folder', 'H', 'x')
    with pytest.raises(PE.EditError):
        ed.set_name('blue', 'heading', 'Z', 'x')


def test_errors_name_a_colour_too_close_to_another(ed):
    ed.package('green')['rgb'] = list(ed.package('blue')['rgb'])      # set behind set_rgb's back (e.g. a user file)
    assert "package 'Green': colour: too close to the colour of \"Blue\"" in ed.errors()


def test_set_rgb(ed):
    ed.set_rgb('green', (10, 200, 10))
    p = ed.package('green')
    assert p['rgb'] == [10, 200, 10]
    assert 'text' not in p
    assert 'title_text' not in p   # cover_colours computes them
    assert ed.errors() == []
    assert ed.changed()


def test_set_rgb_refusals(ed):
    with pytest.raises(PE.EditError, match='too close .* of package "Blue"'):
        ed.set_rgb('green', [26 + 24, 54 - 24, 93])     # within 24 of blue on each channel
    ed.set_rgb('green', [26 + 25, 54, 93])              # 25 away on one channel: fine
    ed.set_rgb('green', [26 + 25, 54, 93])              # its own colour does not count
    for bad in ([1, 2], [1, 2, 256], [1, 2, -1], 'pink', [1.0, 2, 3], [True, 2, 3], None):
        with pytest.raises(PE.EditError, match='not a colour'):
            ed.set_rgb('green', bad)
    ed.add_package()                                    # a package without a colour is never too close
    ed.set_rgb('green', [70, 70, 70])


def test_set_package_name(ed):
    ed.set_package_name('green', 'Chords')
    assert ed.package('green')['name'] == 'Chords'
    assert ed.changed()
    assert ed.errors() == []
    p = ed.package('green')
    assert (p['id'], p['folder'], p['dlc_suffix'], p['title_suffix']['H']) == ('green', 'green', 'g', ' [akkordos]')
    ed.set_package_name('green', ' BLUE ')
    assert ed.unfinished() == [('blue', ['name: "Blue" is already used by "BLUE"']),
                               ('green', ['name: "BLUE" is already used by "Blue"'])]
    assert ed.errors() == ["package 'Blue': name: \"Blue\" is already used by \"BLUE\"",
                           "package 'BLUE': name: \"BLUE\" is already used by \"Blue\""]
    ed.set_package_name('green', '  ')
    assert ed.unfinished() == [('green', ['name: not given yet'])]
    assert ed.errors() == ["package '(new package)': name: not given yet"]
    assert not ed.can_save()


def test_unknown_package(ed):
    with pytest.raises(PE.EditError):
        ed.package('nope')
    with pytest.raises(PE.EditError):
        ed.slot('blue', 'drums')


def test_add_package_is_unfinished(ed):
    pid = ed.add_package()
    p = ed.package(pid)
    assert pid == 'new1'
    assert ed.ids()[-1] == pid
    assert ed.is_new(pid)
    assert not ed.is_new('blue')
    assert p['name'] == ''
    assert p['rgb'] is None
    assert p['folder'] is None
    assert p['dlc_suffix'] is None
    assert all(p[f][e] == '' for f in PE.NAME_FIELDS for e in PK.EDITIONS)
    assert all(p[inst] == [] for inst in VR.INSTRUMENTS)
    assert 'tones' not in p
    assert ed.label(pid) == PE.NEW_LABEL
    assert ed.unfinished() == [(pid, ['name: not given yet', 'colour: not chosen yet'])]
    errs = ed.errors()
    assert errs[:2] == ["package '(new package)': name: not given yet", "package '(new package)': colour: not chosen yet"]
    assert not any('folder' in e or 'dlc_suffix' in e for e in errs)   # given at save time, not checked before
    assert not ed.can_save()
    assert ed.add_package(after='blue') == 'new2'
    assert ed.ids()[1] == 'new2'


def test_add_package_skips_a_taken_temporary_id(ed):
    ed.package('red')['id'] = 'new1'
    assert ed.add_package() == 'new2'


def test_typing_a_name_fills_the_new_packages_texts(ed):
    pid = ed.add_package()
    ed.set_name(pid, 'heading', 'E', 'Own heading')
    ed.set_package_name(pid, 'H')
    p = ed.package(pid)
    assert p['title_suffix'] == {e: ' [H]' for e in PK.EDITIONS}
    assert p['heading'] == {'H': 'H', 'E': 'Own heading', 'X': 'H'}
    ed.set_package_name(pid, ' Hugó ')                   # texts still as the old name filled them follow the name
    assert p['title_suffix']['X'] == ' [Hugó]'
    assert p['heading']['H'] == 'Hugó'
    assert p['heading']['E'] == 'Own heading'
    ed.set_name(pid, 'title_suffix', 'H', ' [mine]')
    ed.set_package_name(pid, 'Hugo')
    assert p['title_suffix'] == {'H': ' [mine]', 'E': ' [Hugo]', 'X': ' [Hugo]'}
    ed.set_package_name(pid, '')
    assert p['title_suffix'] == {'H': ' [mine]', 'E': '', 'X': ''}
    assert p['heading']['X'] == ''
    ed.set_package_name('blue', 'Navy')                  # a loaded package's texts never follow its name
    assert ed.package('blue')['title_suffix']['H'] == ''
    assert ed.package('blue')['heading']['H'] != 'Navy'


def test_new_colour_and_name_clashes(ed):
    pid = ed.add_package()
    ed.set_package_name(pid, 'green')
    ed.package(pid)['rgb'] = [30, 98, 56]                 # as if set before green got its colour
    assert ed.unfinished() == [('green', ['name: "Green" is already used by "green"',
                                          'colour: too close to the colour of "green"']),
                               (pid, ['name: "green" is already used by "Green"',
                                      'colour: too close to the colour of "Green"'])]
    with pytest.raises(PE.EditError, match='"Green"'):
        ed.set_rgb(pid, [40, 100, 60])
    ed.set_package_name(pid, 'Hugo')
    ed.set_rgb(pid, [0, 255, 255])
    assert ed.unfinished() == []
    assert ed.can_save()


def test_unfinished_ignores_invalid_names_and_colours(ed):
    ed.package('green')['name'] = None                    # validation names these
    ed.package('red')['rgb'] = 'pink'
    assert ed.unfinished() == [('green', ['name: not given yet'])]
    assert ed.label('green') == PE.NEW_LABEL


def test_file_key_and_new_suffix():
    assert PE.file_key('Hugó') == 'hugo'
    assert PE.file_key(' Dark Blue 2! ') == 'darkblue2'
    assert PE.file_key('Ünnepi Ének') == 'unnepienek'
    assert PE.file_key('???') == PE.FALLBACK_KEY == 'package'
    assert PE.new_suffix('green', {'g', ''}) == 'gr'
    assert PE.new_suffix('hugo', set()) == 'h'
    taken = {'y', 'ye', 'yel', 'yell', 'yello', 'yellow', 'yellow2'}
    assert PE.new_suffix('yellow', taken) == 'yellow3'


def test_result_gives_new_packages_their_keys(ed):
    a, b, c = ed.add_package(), ed.add_package(), ed.add_package()
    ed.set_package_name(a, 'Green Tea')                   # greentea: green has the suffix 'g', so 'gr'
    ed.set_package_name(b, 'green')                       # the key green is taken: green2
    ed.set_package_name(c, 'Hugó')
    assert ed.planned_key(a) == 'greentea'
    assert ed.planned_key(b) == 'green2'
    assert ed.planned_key(c) == 'hugo'
    assert ed.planned_key('blue') == 'blue'
    assert ed.ids()[-3:] == [a, b, c]   # the editing copy keeps the temporary ids
    new = ed.result()['packages'][-3:]
    assert [(p['id'], p['folder'], p['dlc_suffix']) for p in new] == [('greentea', 'greentea', 'gr'),
                                                                      ('green2', 'green2', 'gre'),
                                                                      ('hugo', 'hugo', 'h')]
    ed.package('blue')['folder'] = 'hugo'                 # a folder of a loaded package is taken too
    assert ed.planned_key(c) == 'hugo2'
    ed.set_package_name(a, '')
    assert ed.planned_key(a) == 'package'
    ed.package(a)['name'] = None
    assert ed.planned_key(a) == 'package'


def test_removing_or_resetting_forgets_new_packages(ed):
    pid = ed.add_package()
    ed.remove_package(pid)
    assert not ed.is_new(pid)
    pid = ed.add_package()
    ed.reset_to_default()
    assert not ed.is_new(pid)
    assert ed.new == set()


def test_remove_package_but_never_the_last(ed):
    ed.remove_package('green')
    assert 'green' not in ed.ids()
    for pid in ed.ids()[1:]:
        ed.remove_package(pid)
    with pytest.raises(PE.EditError):
        ed.remove_package('blue')


def test_reorder_packages(ed):
    ed.shift_package('green', -1)
    assert ed.ids()[:2] == ['green', 'blue']
    ed.shift_package('green', -1)
    assert ed.ids()[0] == 'green'
    ed.move_package('green', 99)
    assert ed.ids()[-1] == 'green'
    ed.shift_package('green', 1)
    assert ed.ids()[-1] == 'green'
    ed.move_package('green', 2)
    assert ed.ids()[2] == 'green'


def test_insert_checks_the_instrument(ed):
    bass = _key('bass')
    assert ed.accepts('bass', bass)
    assert not ed.accepts('lead', bass)
    assert not ed.accepts('lead', 'nope')
    with pytest.raises(PE.EditError):
        ed.insert_entry('blue', 'lead', bass)


def _keys(ed, pid, inst):
    return PK.keys(ed.slot(pid, inst))


def _tone(key):
    return VR.VARIANTS[key].tone


def test_insert_appends_inserts_and_moves_an_existing_one(ed):
    pid = ed.add_package()
    a, b, c = (_key('rhythm', i) for i in range(3))
    assert ed.insert_entry(pid, 'rhythm', a) == 0
    assert ed.insert_entry(pid, 'rhythm', b) == 1
    assert ed.insert_entry(pid, 'rhythm', c, 0) == 0
    assert _keys(ed, pid, 'rhythm') == [c, a, b]
    assert ed.insert_entry(pid, 'rhythm', c, 3, _tone(c)) == 2   # the same entry below the last row: moved, not twice
    assert _keys(ed, pid, 'rhythm') == [a, b, c]
    ed.insert_entry(pid, 'rhythm', b, 0, _tone(b))
    assert _keys(ed, pid, 'rhythm') == [b, a, c]
    ed.insert_entry(pid, 'rhythm', b, tone=_tone(b))
    assert _keys(ed, pid, 'rhythm') == [a, c, b]
    ed.insert_entry(pid, 'rhythm', a, -5, _tone(a))
    assert _keys(ed, pid, 'rhythm') == [a, c, b]
    assert ed.slot(pid, 'rhythm')[0] == PK.entry(a)                       # with the variant's default tone


def test_a_variant_dropped_again_gets_the_next_unused_tone(ed):
    assert PK.keys(ed.slot('blue', 'lead')) == ['lead', 'lead']             # lead_clean and guitar_12string
    assert ed.insert_entry('blue', 'lead', 'lead') == 2
    assert ed.slot('blue', 'lead')[2] == PK.entry('lead', 'lead_warm')       # the next guitar tone after lead_clean
    ed.insert_entry('blue', 'lead', 'lead', 0)
    assert ed.slot('blue', 'lead')[0] == PK.entry('lead', 'lead_drive')
    ed.slot('blue', 'lead')[:] = [PK.entry('lead')]
    ed.slot('blue', 'lead')[1:] = [PK.entry('lead_expr', t) for t in ed.tones_for('lead') if t != 'lead_clean']
    ed.insert_entry('blue', 'lead', 'lead')                                  # every tone used by the slot: the next
    assert ed.slot('blue', 'lead')[-1] == PK.entry('lead', 'lead_warm')      # one lead itself does not play
    ed.slot('blue', 'lead')[:] = [PK.entry('lead', t) for t in ed.tones_for('lead')]
    with pytest.raises(PE.EditError, match='every lead tone'):
        ed.insert_entry('blue', 'lead', 'lead')
    ed.slot('blue', 'bass')[:] = [PK.entry('bass', 'bass_chorus'), PK.entry('bass')]
    ed.insert_entry('blue', 'bass', 'bass')                                  # the order wraps after the last tone
    assert ed.slot('blue', 'bass')[-1] == PK.entry('bass', 'bass_vintage')
    ed.slot('blue', 'bass')[:] = [PK.entry('bass_walk', 'bass_chorus')]
    ed.insert_entry('blue', 'bass', 'bass_walk')                             # its default tone is free: taken as is
    assert ed.slot('blue', 'bass')[-1] == PK.entry('bass_walk')


def test_the_same_variant_twice_with_two_tones(ed):
    pid = ed.add_package()
    key = _key('lead')
    other = _other_tone(ed, key)
    ed.insert_entry(pid, 'lead', key)
    assert ed.insert_entry(pid, 'lead', key, tone=other) == 1           # another tone: a second entry
    assert ed.slot(pid, 'lead') == [PK.entry(key), PK.entry(key, other)]
    assert ed.insert_entry(pid, 'lead', key, 0, tone=other) == 0        # the same tone again: moved, not added
    assert ed.slot(pid, 'lead') == [PK.entry(key, other), PK.entry(key)]
    with pytest.raises(PE.EditError):
        ed.set_entry_tone(pid, 'lead', 1, other)                                # would stand twice with the same tone
    bass_tone = ed.tones_for('bass')[0]
    with pytest.raises(PE.EditError):
        ed.insert_entry(pid, 'lead', key, tone=bass_tone)
    nums = ed.tone_numbers()
    assert ed.rows(pid, 'lead') == [(key, other, nums[other], False, 'reach'),
                                    (key, _tone(key), nums[_tone(key)], True, 'reach')]
    assert ed.override(pid, 'lead', 0) == other
    assert ed.override(pid, 'lead', 1) is None


def test_the_same_variant_may_be_in_several_packages(ed):
    key = ed.slot('blue', 'lead')[0]['variant']
    ed.insert_entry('green', 'lead', key)
    assert key in _keys(ed, 'blue', 'lead')
    assert key in _keys(ed, 'green', 'lead')


def test_reach_and_reserve_rows(ed):
    pid = ed.add_package()
    keys = list(VR.of('rhythm'))[:4]
    for k in keys:
        ed.insert_entry(pid, 'rhythm', k)
    rows = ed.rows(pid, 'rhythm')
    assert [(r.variant, r.reach) for r in rows] == [(keys[0], 'reach'), (keys[1], 'reach'), (keys[2], 'reserve'),
                                                    (keys[3], 'reserve')]
    assert all(r.default and r.tone == _tone(r.variant) and r.number == ed.tone_numbers()[r.tone] for r in rows)
    ed.set_entry_tone(pid, 'rhythm', 3, 'guitar_tremolo')
    assert ed.rows(pid, 'rhythm')[3] == (keys[3], 'guitar_tremolo', 15, False, 'reserve')
    assert ed.rows(pid, 'lead') == []


def test_shift_and_remove_entry(ed):
    pid = ed.add_package()
    a, b = _key('lead', 0), _key('lead', 1)
    ed.insert_entry(pid, 'lead', a)
    ed.insert_entry(pid, 'lead', b)
    assert ed.shift_entry(pid, 'lead', 1, -1) == 0
    assert _keys(ed, pid, 'lead') == [b, a]
    assert ed.shift_entry(pid, 'lead', 0, -1) == 0
    assert ed.shift_entry(pid, 'lead', 1, 1) == 1
    assert _keys(ed, pid, 'lead') == [b, a]
    ed.set_entry_tone(pid, 'lead', 0, _other_tone(ed, b))
    ed.remove_entry(pid, 'lead', 0)
    assert ed.slot(pid, 'lead') == [PK.entry(a)]


def test_clear_slot(ed):
    ed.set_entry_tone('blue', 'bass', 0, _other_tone(ed, ed.slot('blue', 'bass')[0]['variant']))
    ed.clear_slot('blue', 'bass')
    assert ed.slot('blue', 'bass') == []
    assert 'tones' not in ed.package('blue')


def test_move_entry_to_another_package_keeps_its_tone(ed):
    key = ed.slot('yellow', 'lead')[0]['variant']
    tone = _other_tone(ed, key)
    ed.set_entry_tone('yellow', 'lead', 0, tone)
    rest = ed.slot('yellow', 'lead')[1:]                                    # the same variant with another tone stays
    pid = ed.add_package()
    assert ed.move_entry('yellow', 'lead', 0, pid) == 0
    assert ed.slot('yellow', 'lead') == rest
    assert ed.slot(pid, 'lead') == [PK.entry(key, tone)]


def test_move_entry_onto_the_same_entry_of_the_target(ed):
    key = ed.slot('blue', 'lead')[0]['variant']
    tone = _other_tone(ed, key)
    ed.insert_entry('green', 'lead', key, 0, tone)
    ed.set_entry_tone('blue', 'lead', 0, tone)
    rest = ed.slot('blue', 'lead')[1:]
    assert ed.move_entry('blue', 'lead', 0, 'green', 2) == 1               # the same entry there moves, not twice
    assert ed.slot('blue', 'lead') == rest
    assert ed.slot('green', 'lead').count(PK.entry(key, tone)) == 1
    assert ed.slot('green', 'lead')[1] == PK.entry(key, tone)


def test_move_entry_keeps_a_target_entry_with_another_tone(ed):
    key = ed.slot('blue', 'lead')[0]['variant']
    ed.insert_entry('green', 'lead', key, 0, _other_tone(ed, key))
    ed.move_entry('blue', 'lead', 0, 'green')
    assert ed.slot('green', 'lead')[0] == PK.entry(key, _other_tone(ed, key))
    assert ed.slot('green', 'lead')[-1] == PK.entry(key)


def test_move_entry_inside_its_own_package(ed):
    pid = ed.add_package()
    a, b, c = _key('bass', 0), _key('bass', 1), _key('bass', 2)
    for k in (a, b, c):
        ed.insert_entry(pid, 'bass', k)
    assert ed.move_entry(pid, 'bass', 1, pid, 0) == 0
    assert _keys(ed, pid, 'bass') == [b, a, c]
    assert ed.move_entry(pid, 'bass', 0, pid, 3) == 2                     # below the last row
    assert _keys(ed, pid, 'bass') == [a, c, b]
    assert ed.move_entry(pid, 'bass', 0, pid) == 2
    assert _keys(ed, pid, 'bass') == [c, b, a]


def _other_tone(ed, key):
    v = VR.VARIANTS[key]
    return next(t for t in ed.tones_for(v.instrument) if t != v.tone)


def test_tone_numbers_and_fitting_tones(ed):
    nums = ed.tone_numbers()
    assert list(nums.values()) == list(range(1, len(ed.cfg['tones']) + 1))
    assert list(nums) == list(ed.cfg['tones'])
    for inst in VR.INSTRUMENTS:
        names = ed.tones_for(inst)
        assert names
        assert all(PK.fits(ed.cfg['tones'][n], inst) for n in names)
    assert not set(ed.tones_for('bass')) & set(ed.tones_for('lead'))


def test_the_two_beat_and_arpeggio_basses_need_no_special_handling(ed):
    nums = ed.tone_numbers()
    for key, tone in (('bass_boomchick', 'bass_twobeat'), ('bass_arp', 'bass_round')):
        assert ed.accepts('bass', key)
        assert not ed.accepts('rhythm', key)
        assert PE.availability(key) is None                 # built from the chords like bass_walk: no AVAILABILITY entry
        i = ed.insert_entry('blue', 'bass', key)
        assert ed.rows('blue', 'bass')[i] == PE.Row(key, tone, nums[tone], True, PE.RESERVE)
        assert tone in ed.tones_for('bass')


def test_set_tone_and_clear_tone(ed):
    key = ed.slot('blue', 'lead')[0]['variant']
    tone = _other_tone(ed, key)
    ed.set_entry_tone('blue', 'lead', 0, tone)
    assert ed.override('blue', 'lead', 0) == tone
    assert ed.slot('blue', 'lead')[0]['tone'] == tone
    assert ed.changed()
    ed.set_entry_tone('blue', 'lead', 0, VR.VARIANTS[key].tone)
    assert ed.override('blue', 'lead', 0) is None
    assert not ed.changed()
    ed.set_entry_tone('blue', 'lead', 0, tone)
    ed.default_entry_tone('blue', 'lead', 0)
    assert ed.slot('blue', 'lead')[0] == PK.entry(key)
    assert ed.override('blue', 'lead', 0) is None


def test_set_tone_refusals(ed):
    bass_tone = ed.tones_for('bass')[0]
    lead_tone = ed.tones_for('lead')[0]
    with pytest.raises(PE.EditError):
        ed.set_entry_tone('blue', 'lead', 0, bass_tone)
    with pytest.raises(PE.EditError):
        ed.set_entry_tone('blue', 'lead', 0, 'nope')
    with pytest.raises(IndexError):
        ed.set_entry_tone('blue', 'lead', 99, lead_tone)


def test_reset_to_default(ed):
    ed.remove_package('green')
    ed.reset_to_default()
    assert ed.packages == PK.default()['packages']
    assert not ed.changed()


def test_reset_to_minimum_is_one_valid_package_with_the_basic_arrangements(ed):
    ed.reset_to_minimum()
    p, = ed.packages
    assert {i: [(e['variant'], e['tone']) for e in p[i]] for i in ('lead', 'rhythm', 'bass')} == {
        'lead': [('lead', 'lead_clean')], 'rhythm': [('rhythm', 'rhythm_clean')], 'bass': [('bass', 'bass_default'), ('bass_high', 'bass_pick')]}   # the high one: songs without the first
    assert ed.changed()
    assert ed.errors() == []
    PK.validate(PK.minimum())
    assert len(PK.default()['packages']) > 1                               # the default itself is untouched


def test_errors_name_package_and_field(ed):
    ed.package('green')['dlc_suffix'] = 'y'
    ed.package('red')['folder'] = 'yellow'
    ed.set_name('purple', 'title_suffix', 'E', ed.package('yellow')['title_suffix']['E'])
    ed.set_name('orange', 'heading', 'X', '  ')
    errs = ed.errors()
    assert any("'yellow'" in e and 'dlc_suffix' in e for e in errs)
    assert any("'red'" in e and 'folder' in e for e in errs)
    assert any("'purple'" in e and 'title suffix (E)' in e for e in errs)
    assert "package 'orange': empty heading (X)" in errs


def test_first_package_must_fill_every_slot(ed):
    ed.clear_slot('blue', 'rhythm')
    assert ed.errors() == ["package 'blue': the first package needs a rhythm variant (the others fall back to it)"]
    ed.shift_package('green', -1)
    assert ed.errors() == []


def test_duplicate_ids(ed):
    ed.package('green')['id'] = 'blue'
    assert any('duplicate id' in e for e in ed.errors())


def test_no_package_at_all(ed):
    ed.packages.clear()
    assert ed.errors() == ['at least one package is needed']


def test_errors_include_the_loaders_validation(ed):
    ed.package('green')['rgb'] = 'pink'
    errs = ed.errors()
    assert len(errs) == 1
    assert 'pink' in errs[0]


def test_a_new_package_once_named_and_coloured_saves(ed, tmp_path):
    pid = ed.add_package()
    assert not ed.can_save()
    ed.set_package_name(pid, 'Hugó')
    ed.set_rgb(pid, [200, 200, 255])
    assert ed.errors() == []
    assert ed.can_save()
    result = ed.result()
    PK.save(result, tmp_path / 'p.json')
    loaded = PK.load(tmp_path / 'p.json', force_default=False)['packages']
    assert loaded == result['packages']
    assert loaded[-1]['id'] == 'hugo'
    assert [p['id'] for p in loaded[:-1]] == ed.ids()[:-1]


def test_availability_names_every_conditional_variant():
    always = VR.Variant.__dataclass_fields__['available'].default
    conditional = {k for k, v in VR.VARIANTS.items() if v.available is not always}
    assert conditional == set(PE.AVAILABILITY)
    assert PE.availability('bass_hymn') is None                     # on every song since the hymn bass is made everywhere
    assert PE.availability('rhythm_stembass') == PE.availability('bass_stem')
    for key in ('bass_arp_expr', 'bass_arp_high_expr'):            # the stem arpeggios: only with a bass stem
        assert PE.availability(key) == PE.availability('bass_stem')
    for key in ('bass_walk_expr', 'rhythm_walk_expr', 'rhythm_walk_comp', 'bass_arp_high'):   # like bass_walk / bass_arp:
        assert PE.availability(key) is PE.availability('bass_walk') is None            # built wherever the song has chords
    assert PE.availability(_key('lead')) is None


def test_generated_folders(tmp_path):
    cfg = {'data_dir': str(tmp_path), 'rocksmith': {'dlc_dir': 'out'}}
    gen = config.gen_dir(cfg)
    assert PE.generated_folders(cfg) == [gen / 'rs', gen / 'out']
    assert PE.generated_folders({'data_dir': str(tmp_path)})[1] == gen / 'dlc'


# --- coverage, fingerprints, changed packages, files a save deletes ---------------------------------------------------

def _report(root, lang, n, parts):
    song = root / 'rs' / lang / f'{n:03d}'
    song.mkdir(parents=True, exist_ok=True)
    (song / f'{n:03d}_report.json').write_text(json.dumps({'parts': {k: {} for k in parts}}), encoding='utf-8')
    return song


def test_report_availability_reads_the_parts_and_skips_songs_without_a_report(tmp_path):
    _report(tmp_path, 'H', 7, ['lead', 'rhythm', 'bass'])
    (tmp_path / 'rs' / 'H' / '008').mkdir()                      # not generated yet
    (tmp_path / 'rs' / 'H' / 'notes').mkdir()
    av = PE.report_availability(tmp_path, 'H')
    assert list(av) == [7]
    assert set(av[7]) == set(PK.available({'lead': {}, 'rhythm': {}, 'bass': {}}))
    assert av[7].dropped == {}                              # a report without `dropped`: nothing equivalent
    assert PE.report_availability(tmp_path, 'E') == {}


def test_coverage_counts_songs_per_slot_and_entry(ed):
    every = set(VR.VARIANTS)
    no_basses = every - set(VR.of('bass'))
    cov = PE.coverage(ed.cfg, {1: every, 2: every - {'bass_dropd', 'bass_walk', 'bass_high'}, 3: no_basses})
    red = cov['red']['bass']                       # bass_walk, bass_dropd, bass, bass_high
    assert (red.two, red.one, red.none) == (1, 1, 1)
    assert red.used == [1, 1, 1, 0]
    blue = cov['blue']['bass']                     # bass, bass_high, bass_dropd, bass_walk
    assert blue == PE.SlotCoverage(1, 1, 1, [2, 1, 0, 0])
    assert cov['green']['lead'] == PE.SlotCoverage(0, 2, 1, [2, 0, 0])     # no bass at all: no package in song 3;
    assert cov['green']['rhythm'] == PE.SlotCoverage(2, 0, 1, [2, 2, 0])   # the lead bonus goes (MAX_ARRANGEMENTS)


def test_coverage_counts_a_slot_with_one_arrangement_and_a_fallback(ed):
    ed.clear_slot('green', 'rhythm')
    ed.insert_entry('green', 'bass', 'bass_stem')
    cov = PE.coverage(ed.cfg, {1: {'lead', 'rhythm', 'bass', 'bass_stem'}})
    assert cov['green']['rhythm'] == PE.SlotCoverage(0, 1, 0, [])          # the first package's rhythm only
    assert cov['green']['bass'].one == 1
    assert cov['green']['bass'].used[-1] == 1


def test_fingerprint_ignores_name_and_order(ed):
    before = {pid: PE.fingerprint(ed.cfg, pid) for pid in ed.ids()}
    assert len(set(before.values())) == len(before)
    ed.set_package_name('green', 'Zöld')
    ed.move_package('green', 4)
    ed.move_package('red', 1)
    assert {pid: PE.fingerprint(ed.cfg, pid) for pid in ed.ids()} == before


@pytest.mark.parametrize('edit', [
    lambda ed: ed.set_rgb('green', [0, 200, 0]),
    lambda ed: ed.package('green').update(text=[1, 2, 3]),
    lambda ed: ed.package('green').update(title_text=[1, 2, 3]),
    lambda ed: ed.set_name('green', 'title_suffix', 'E', ' [x]'),
    lambda ed: ed.set_name('green', 'heading', 'X', 'Y'),
    lambda ed: ed.shift_entry('green', 'lead', 1, -1),
    lambda ed: ed.set_entry_tone('green', 'lead', 0, 'lead_clean'),
    lambda ed: ed.cfg['tones']['lead_drive']['gear'].update(Volume=-3.0),
    lambda ed: ed.package('green').update(drop_bonus='bass'),
])
def test_fingerprint_follows_what_goes_into_the_files(ed, edit):
    before = PE.fingerprint(ed.cfg, 'green')
    edit(ed)
    assert PE.fingerprint(ed.cfg, 'green') != before


def test_fingerprint_of_an_empty_slot_follows_the_first_package(ed):
    ed.clear_slot('green', 'rhythm')
    green, red = PE.fingerprint(ed.cfg, 'green'), PE.fingerprint(ed.cfg, 'red')
    ed.shift_entry('blue', 'rhythm', 1, -1)
    assert PE.fingerprint(ed.cfg, 'green') != green
    assert PE.fingerprint(ed.cfg, 'red') == red
    ed.shift_entry('blue', 'lead', 1, -1)                       # green's own lead slot is not empty
    assert PE.fingerprint(ed.cfg, 'red') == red


def test_changed_packages_names_the_reasons(ed):
    ed.set_package_name('blue', 'Kék')
    ed.move_package('brown', 0)
    assert PE.changed_packages(ed.saved, ed.cfg) == []
    ed.set_entry_tone('green', 'lead', 0, 'lead_clean')
    ed.set_rgb('orange', [250, 120, 0])
    ed.remove_package('red')
    ed.shift_entry('purple', 'bass', 1, -1)
    ed.set_name('yellow', 'heading', 'E', 'Solo!')
    pid = ed.add_package()
    assert PE.changed_packages(ed.saved, ed.cfg) == [
        ('green', 'the tone of lead_melody_chords changed'), ('yellow', 'texts changed'), ('purple', 'arrangements changed'),
        ('orange', 'colour changed'), (pid, 'new package'), ('red', 'removed')]


def test_fingerprint_and_changed_packages_follow_the_dropped_bonus(ed):
    before = PE.fingerprint(ed.cfg, 'green')
    ed.package('green').pop('drop_bonus', None)                 # missing means the default, lead: nothing changes
    assert PE.fingerprint(ed.cfg, 'green') == before
    ed.package('green')['drop_bonus'] = 'rhythm'
    ed.package('red')['drop_bonus'] = 'bass'
    ed.set_rgb('red', [250, 20, 20])
    assert PE.changed_packages(ed.saved, ed.cfg) == [
        ('green', 'the dropped bonus changed'), ('red', 'colour changed, the dropped bonus changed')]


def test_changed_packages_follows_a_changed_tone_setting(ed):
    ed.cfg['tones']['bass_vintage']['gear'].update(Volume=-1.0)
    ed.set_rgb('green', [0, 200, 0])
    changed = dict(PE.changed_packages(ed.saved, ed.cfg))
    users = {p['id'] for p in ed.packages if 'bass_vintage' in {e['tone'] for e in p['bass']}}
    assert set(changed) == users | {'green'}
    assert changed['green'] == 'colour changed, the tone of bass_walk changed'
    assert changed['orange'] == 'the tone of bass_hymn changed, the tone of bass_walk changed'


def test_changed_packages_follows_the_first_package_into_an_empty_slot(ed):
    ed.clear_slot('green', 'rhythm')
    old = copy.deepcopy(ed.cfg)
    ed.shift_entry('blue', 'rhythm', 1, -1)
    assert PE.changed_packages(old, ed.cfg) == [('blue', 'arrangements changed'), ('green', 'arrangements changed')]


def _tree(tmp_path, cfg):
    """A generated tree of two languages and songs 7 and 8 with every package's files, plus shared variant files."""
    gen, dlc = tmp_path / 'gen', tmp_path / 'gen' / 'dlc'
    for lang in ('H', 'E'):
        (dlc / lang).mkdir(parents=True)
        for n in (7, 8):
            song = _report(gen, lang, n, ['lead'])
            for f in (f'{n:03d}_lead.xml', f'{n:03d}.ogg'):
                (song / f).write_text('x')
            for p in cfg['packages']:
                (song / p['folder']).mkdir(exist_ok=True)
                for f in (song / p['folder'] / f'{n:03d}{p["dlc_suffix"]}.rs2dlc',
                          song / arrange.package_file(n, 'cover', p['folder'], 'png'),
                          song / arrange.vocals_file(n, p['folder'])):
                    f.write_text('x')
                suffix = songs.file_name_suffix(p['title_suffix'][lang])
                title = f'Title_{n:03d}---Song-name' + (f'-{suffix}' if suffix else '')
                (dlc / lang / f'{title}_v1_V1.1.0_p.psarc').write_text('x')
    return gen, dlc


def test_files_to_delete_lists_only_the_changed_packages_files(ed, tmp_path):
    gen, dlc = _tree(tmp_path, ed.saved)
    ed.set_rgb('blue', [0, 0, 200])
    ed.remove_package('yellow')
    ed.add_package()
    files = PE.files_to_delete(ed.saved, PE.changed_packages(ed.saved, ed.cfg), gen, dlc)
    rel = {f.relative_to(gen).as_posix() for f in files}
    assert files == sorted(files)
    assert len(files) == 2 * 2 * 2 * (3 + 1)  # languages x songs x packages x files
    for lang in ('H', 'E'):
        assert {f'rs/{lang}/007/007.rs2dlc', f'rs/{lang}/007/007_cover.png', f'rs/{lang}/007/007_vocals.xml',
                f'rs/{lang}/008/yellow/008y.rs2dlc', f'rs/{lang}/008/008_cover_yellow.png',
                f'rs/{lang}/008/008_vocals_yellow.xml',
                f'dlc/{lang}/Title_007---Song-name_v1_V1.1.0_p.psarc'} <= rel
    assert 'dlc/H/Title_008---Song-name-szolo_v1_V1.1.0_p.psarc' in rel
    assert 'dlc/E/Title_008---Song-name-solo_v1_V1.1.0_p.psarc' in rel
    assert not any('green' in r or 'akkordos' in r or r.endswith(('_lead.xml', '.ogg', '.json')) for r in rel)


def test_files_to_delete_uses_the_old_suffixes_and_takes_package_ids(ed, tmp_path):
    gen, dlc = _tree(tmp_path, ed.saved)
    ed.set_name('red', 'title_suffix', 'H', ' [új]')
    files = PE.files_to_delete(ed.saved, ['red'], gen, dlc)
    assert {f.relative_to(dlc).as_posix() for f in files if f.suffix == '.psarc'} == {
        f'{lang}/Title_{n:03d}---Song-name-drop-d_v1_V1.1.0_p.psarc' for lang in ('H', 'E') for n in (7, 8)}
    assert PE.files_to_delete(ed.saved, [], gen, dlc) == []
    assert PE.files_to_delete(ed.saved, ['red'], tmp_path / 'none', tmp_path / 'none') == []


def test_drop_bonus_set_validated_and_counted_as_a_change(ed):
    assert ed.drop_bonus('blue') == 'lead'
    ed.set_drop_bonus('blue', 'bass')
    assert ed.package('blue')['drop_bonus'] == 'bass' == ed.drop_bonus('blue')
    assert ed.changed()
    assert ed.result()['packages'][0]['drop_bonus'] == 'bass'
    with pytest.raises(PE.EditError, match='no instrument'):
        ed.set_drop_bonus('blue', 'vocals')
    with pytest.raises(PE.EditError, match='no package'):
        ed.set_drop_bonus('gone', 'lead')
    ed.set_drop_bonus('blue', 'lead')
    assert not ed.changed()
    ed.set_drop_bonus('green', 'rhythm')
    ed.reset_to_default()
    assert ed.drop_bonus('green') == 'lead'
    assert not ed.changed()


def test_a_new_package_drops_the_bonus_lead(ed):
    pid = ed.add_package()
    assert ed.package(pid)['drop_bonus'] == PK.DROP_BONUS_DEFAULT == 'lead'


def test_a_loaded_package_without_drop_bonus_gets_it_written_and_is_unchanged():
    cfg = PK.load(force_default=True)
    for p in cfg['packages']:
        p.pop('drop_bonus', None)
    ed = PE.PackageEditor(cfg)
    assert not ed.changed()
    assert ed.drop_bonus('blue') == 'lead'
    assert all(p['drop_bonus'] == 'lead' for p in ed.result()['packages'])
    assert 'drop_bonus' not in ed.package('blue')                      # the editing copy itself is untouched
    ed.set_drop_bonus('blue', 'lead')                                  # explicit default: still no change
    assert not ed.changed()
    ed.set_drop_bonus('blue', 'rhythm')
    assert ed.changed()


def test_export_and_load_file_round_trip(tmp_path):
    ed = PE.PackageEditor(PK.default())
    ed.set_package_name('blue', 'Mine')
    path = tmp_path / 'mine.json'
    ed.export_file(path)
    other = PE.PackageEditor(PK.default())
    other.load_file(path)
    assert other.package('blue')['name'] == 'Mine'
    assert other.changed()
    assert other.saved['packages'][0]['name'] == 'Blue'            # a save still compares with what was loaded first
    assert other.result()['packages'] == ed.result()['packages']


def test_export_file_gives_a_new_package_its_keys_and_refuses_an_unfinished_one(tmp_path):
    ed = PE.PackageEditor(PK.default())
    pid = ed.add_package()
    path = tmp_path / 'x.json'
    with pytest.raises(PE.EditError, match='name'):
        ed.export_file(path)
    assert not path.exists()
    ed.set_package_name(pid, 'Hugo')
    ed.set_rgb(pid, [1, 200, 200])
    ed.export_file(path)
    assert 'hugo' in [p['id'] for p in PK.load(path, force_default=False)['packages']]
    assert pid in ed.ids()                                          # the editing copy keeps its temporary id


def test_export_file_that_cannot_be_written(tmp_path):
    ed = PE.PackageEditor(PK.default())
    with pytest.raises(PE.EditError, match='cannot write'):
        ed.export_file(tmp_path)                                    # a folder


@pytest.mark.parametrize('text', [None, 'not json', '{"version": 1, "packages": []}', '{"version": 2, "packages": []}',
                                  '{"version": 2, "packages": [5]}', '[]'])
def test_load_file_refuses_a_bad_file_and_changes_nothing(tmp_path, text):
    path = tmp_path / 'bad.json'
    if text is not None:
        path.write_text(text, encoding='utf-8')
    ed = PE.PackageEditor(PK.default())
    with pytest.raises(PE.EditError):
        ed.load_file(path)
    assert not ed.changed()


def test_changed_packages_lists_another_file_key():
    old = PK.default()
    new = PK.default()
    new['packages'][1]['dlc_suffix'] = 'zz'
    assert PE.changed_packages(old, new) == [(new['packages'][1]['id'], 'file key changed')]


from old_layout import use_old_layout as _use_old_layout  # noqa: E402


@pytest.fixture(autouse=True)
def _old_package_layout(monkeypatch):
    """These tests were written for the package layout before 2026-12-19 (tests/old_layout.py)."""
    _use_old_layout(monkeypatch)
