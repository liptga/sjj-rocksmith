import pytest

from sjjrs import chords as CH

C, D, E, F, G, A, B = 0, 2, 4, 5, 7, 9, 11


def roles(suffix):
    minor, tones = CH.parse_suffix(suffix)
    return minor, tones


@pytest.mark.parametrize('suffix, minor, expect', [
    ('', False, {0: 'root', 4: 'third', 7: 'fifth'}),
    (None, False, {0: 'root', 4: 'third', 7: 'fifth'}),
    ('m', True, {0: 'root', 3: 'third', 7: 'fifth'}),
    ('min', True, {3: 'third'}),
    ('7', False, {10: 'seventh', 4: 'third'}),
    ('maj7', False, {11: 'seventh'}),
    ('ma7', False, {11: 'seventh'}),
    ('M7', False, {11: 'seventh'}),
    ('m7', True, {3: 'third', 10: 'seventh'}),
    ('dim', True, {3: 'third', 6: 'fifth'}),
    ('º7', True, {9: 'seventh', 6: 'fifth'}),
    ('dim7', True, {9: 'seventh'}),
    ('aug', False, {8: 'color'}),
    ('+', False, {8: 'color'}),
    ('sus4', False, {5: 'third', 7: 'fifth'}),
    ('sus', False, {5: 'third'}),
    ('sus2', False, {2: 'third'}),
    ('add9', False, {2: 'ext', 4: 'third'}),
    ('aˆˆ9', False, {2: 'ext'}),
    ('add11', False, {5: 'ext'}),
    ('add4', False, {5: 'ext'}),
    ('(add9)', False, {2: 'ext'}),
    ('6', False, {9: 'color'}),
    ('6/9', False, {9: 'color', 2: 'ext'}),
    ('9', False, {10: 'seventh', 2: 'ext'}),
    ('11', False, {10: 'seventh', 5: 'ext'}),
    ('13', False, {10: 'seventh', 9: 'ext'}),
    ('7b9', False, {10: 'seventh', 1: 'ext'}),
    ('7#9', False, {3: 'ext'}),
    ('7#11', False, {6: 'ext'}),
    ('7b13', False, {8: 'ext'}),
    ('7b5', False, {6: 'color'}),
    ('7#5', False, {8: 'color'}),
    ('7+5', False, {8: 'color'}),
    ('9+', False, {8: 'color'}),
])
def test_parse_suffix(suffix, minor, expect):
    got_minor, tones = roles(suffix)
    assert got_minor is minor
    for interval, role in expect.items():
        assert tones.get(interval) == role, (suffix, tones)


def test_make_spec_plain_chord():
    sp = CH.make_spec(C, C, '')
    assert sp.root == C
    assert sp.bass == C
    assert not sp.minor
    assert sp.tones == frozenset({C, E, G})
    assert sp.levels[0] == frozenset({E})                    # only the third is required of a plain triad
    assert len(sp.levels) == 3


def test_make_spec_seventh_and_colour():
    sp = CH.make_spec(G, G, '7')
    assert sp.levels[0] == frozenset({B, F})                 # third + seventh
    sp9 = CH.make_spec(C, C, 'add9')
    assert D in sp9.levels[0]
    assert E in sp9.levels[0]
    sp13 = CH.make_spec(C, C, '13')
    assert A in sp13.levels[0]                               # the characteristic 13th wins over the 9th


def test_make_spec_slash_chord_keeps_bass_longest():
    sp = CH.make_spec(C, G, '')
    assert sp.bass == G
    assert G in sp.tones
    assert len(sp.levels) == 6
    assert G in sp.levels[0]
    assert G not in sp.levels[3]


def test_spec_shifted_and_name():
    sp = CH.make_spec(E, E, 'm')
    sh = sp.shifted(2)
    assert sh.root == D
    assert sh.minor
    assert sh.tones == frozenset((p - 2) % 12 for p in sp.tones)
    assert CH.spec_name(CH.make_spec(C, C, 'm7')) == 'Cm7'
    assert CH.spec_name(CH.make_spec(F, A, '')) == 'F/A'


def test_triad_simplification():
    t = CH.triad(CH.make_spec(G, G, '7'))
    assert t.tones == frozenset({G, B, D})
    assert not t.minor
    assert t.quality == ''
    tm = CH.triad(CH.make_spec(A, E, 'm7'))
    assert tm.minor
    assert tm.quality == 'm'
    assert tm.bass == A
    td = CH.triad(CH.make_spec(B, B, 'dim'))
    assert td.minor
    assert td.tones == frozenset({B, D, 6})


def pcs_of(v):
    return [(CH.OPEN[i] + f) % 12 for i, f in enumerate(v.frets) if f >= 0]


@pytest.mark.parametrize('root, suffix', [(C, ''), (A, 'm'), (G, '7'), (E, ''), (D, 'm'), (F, ''), (B, 'm'),
                                          (C, 'maj7'), (D, 'sus4'), (G, 'add9'), (A, 'dim')])
def test_find_voicing_is_playable_and_correct(root, suffix):
    sp = CH.make_spec(root, root, suffix)
    v = CH.find_voicing(sp)
    assert v is not None
    assert len(v.frets) == 6
    assert len(v.fingers) == 6
    played = pcs_of(v)
    assert len(played) >= 3
    assert set(played) <= sp.tones
    assert root in played
    assert max(v.frets) <= 12
    fretted = [f for f in v.frets if f > 0]
    assert not fretted or max(fretted) - min(fretted) <= 3          # inside a four-fret window
    assert v.cost < 12


def test_open_c_major_is_cheaper_than_f_and_barre_shapes_exist():
    c = CH.find_voicing(CH.make_spec(C, C, ''))
    f = CH.find_voicing(CH.make_spec(F, F, ''))
    assert c.cost < f.cost
    assert not c.barre
    b = CH.find_voicing(CH.make_spec(D, D, 'maj7'))         # xx0222: one finger across three strings
    assert b.barre
    assert b.fingers.count(1) == 3


def test_voicing_bass_is_slash_note_when_possible():
    sp = CH.make_spec(C, G, '')                             # C/G
    v = CH.find_voicing(sp)
    assert pcs_of(v)[0] == G


def test_voicing_falls_back_to_simpler_levels():
    # an impossible stack of extensions loses colour tones until something is playable
    sp = CH.make_spec(F, F, '13b9')
    v = CH.find_voicing(sp, max_fret=5)
    assert v is not None


def test_voicing_none_when_no_shape_exists():
    sp = CH.make_spec(F, F, '')
    assert CH.find_voicing(sp, max_fret=1) is None
    assert CH.chord_cost(sp, 0) >= 0
    assert CH.chord_cost.__wrapped__ if hasattr(CH.chord_cost, '__wrapped__') else True


def test_chord_cost_penalty_for_impossible(monkeypatch):
    monkeypatch.setattr(CH, 'find_voicing', lambda spec, capo=0, max_fret=12: None)
    assert CH.chord_cost(CH.make_spec(C, C, '')) == 12.0


def test_capo_shifts_shapes_and_absolute_frets():
    sp = CH.make_spec(F, F, '')                             # F with the capo on the 1st fret is an open E
    v = CH.find_voicing(sp, capo=1)
    assert v.cost < CH.find_voicing(sp, capo=0).cost
    absf = CH.absolute_frets(v.frets, 1)
    for rel, ab in zip(v.frets, absf):
        assert ab == (rel + 1 if rel > 0 else rel)
    sounding = [(CH.OPEN[i] + (f if f > 0 else 1)) % 12 for i, f in enumerate(absf) if f >= 0 and True]
    assert F in sounding


def test_best_capo_prefers_none_for_easy_chords():
    easy = [(CH.make_spec(C, C, ''), 4.0), (CH.make_spec(G, G, ''), 4.0), (CH.make_spec(A, A, 'm'), 2.0)]
    capo, costs = CH.best_capo(easy)
    assert capo == 0
    assert len(costs) == 6


def test_best_capo_suggests_a_capo_for_hard_chords():
    hard = [(CH.make_spec(r, r, s), 3.0) for r, s in ((6, ''), (11, ''), (1, 'm'), (8, 'm'))]   # F# B C#m G#m
    capo, costs = CH.best_capo(hard)
    assert capo > 0
    assert costs[capo] < costs[0]
    capo_small, _ = CH.best_capo(hard, bias=1e9)             # the gain never reaches the bias
    assert capo_small == 0


def test_best_capo_empty_input():
    capo, costs = CH.best_capo([])
    assert capo == 0
    assert costs == [0.0] * 6


# ------------------------------------------------------------------------------------------- targeted (mutation testing)

def test_parse_suffix_details():
    t = lambda s: CH.parse_suffix(s)[1]
    assert 10 not in t('aˆˆ9')
    assert t('aˆˆ9')[2] == 'ext'          # add9 is no dominant ninth
    assert t('add6')[2] == 'ext'
    assert t('add2')[2] == 'ext'
    assert 5 in t('13add4')
    assert 2 in t('13add4')                      # the extensions add up
    assert 2 not in t('9b9')
    assert t('9b9')[1] == 'ext'                 # a flat ninth replaces the ninth
    assert t('9#9')[2] == 'ext'
    assert t('9#9')[3] == 'ext'
    assert t('m7#5')[8] == 'color'                                    # an altered fifth is the point, also in a minor chord
    assert t('sus4#5')[8] == 'fifth'                                  # but not in a suspended one
    assert CH.parse_suffix('dim7b9')[1][1] == 'ext'
    assert CH.parse_suffix('~m7')[0] is True
    assert CH.parse_suffix('(m7)')[0] is True     # stray characters are dropped


def test_make_spec_normalises_pitch_classes():
    sp = CH.make_spec(19, 21, '')                                     # G / A given as MIDI-like numbers
    assert sp.root == 7
    assert sp.bass == 9
    assert 9 in sp.tones
    assert sp.tones == frozenset({7, 11, 2, 9})
    assert all(9 in lv for lv in sp.levels[:3])
    assert all(lv for lv in sp.levels)
    assert sp.levels[3] == frozenset({11})


def test_triad_details():
    t = CH.triad(CH.make_spec(11, 11, ''))                            # B major: the third is D#
    assert t.levels == (frozenset({3}),) * 3
    assert len(t.levels) == 3
    for q in ('º', '°', 'dim'):
        sp = CH.Spec(2, 2, frozenset({2, 5, 8}), (frozenset({5}),) * 3, q, False)
        assert CH.triad(sp).minor
        assert CH.triad(sp).quality == 'm'


def test_defaults_of_the_voicing_functions():
    import inspect
    assert inspect.signature(CH.find_voicing).parameters['max_fret'].default == 12
    assert inspect.signature(CH.find_voicing).parameters['capo'].default == 0
    f = CH.make_spec(5, 5, '')
    assert CH.chord_cost(f) == CH.chord_cost(f, 0) != CH.chord_cost(f, 1)


def test_best_capo_bias_is_checked_against_the_gain():
    flat = [(CH.make_spec(r, r, s), 3.0) for r, s in ((3, ''), (8, ''), (10, 'm'), (1, ''))]
    capo, costs = CH.best_capo(flat)
    assert capo == 1
    gain = costs[0] - costs[1]
    assert CH.best_capo(flat, bias=gain + 0.1)[0] == 0                # gain too small for the bias
    assert CH.best_capo(flat, bias=gain - 0.1)[0] == 1


def sp(root, bass):
    return CH.Spec(root, bass, frozenset(), (), '', False)


def test_evaluate_exact_costs_and_edge_cases():
    c_major = (-1, 3, 2, 0, 1, 0)
    assert CH._evaluate(c_major, sp(0, 0), frozenset({4})) == (pytest.approx(3.2), False)
    assert CH._evaluate(c_major, sp(0, 4), frozenset({4})) == (pytest.approx(8.2), False)    # the bass note is wrong: +5
    assert CH._evaluate(c_major, sp(0, 0), frozenset({0, 4, 7})) is not None                  # req may equal the played set
    assert CH._evaluate(c_major, sp(0, 0), frozenset({0, 4, 7, 2})) is None
    assert CH._evaluate((-1, -1, 2, 0, -1, -1), sp(0, 0), frozenset()) is None                 # fewer than three strings
    # the root is missing but the slash bass is there, and the other way round
    assert CH._evaluate((-1, -1, 2, 0, 0, -1), sp(0, 4), frozenset({4})) is not None
    assert CH._evaluate((-1, 3, 5, 0, -1, -1), sp(0, 4), frozenset({0})) is not None
    assert CH._evaluate((-1, 2, 0, 0, -1, -1), sp(0, 4), frozenset()) is None                  # neither root nor bass


def test_evaluate_five_fretted_notes_need_a_barre():
    frets = (2, 2, 4, 4, 3, -1)                                       # five fingers' worth, two strings at the lowest fret
    cost, barre = CH._evaluate(frets, sp(6, 6), frozenset())
    assert barre is True
    assert CH._evaluate((2, 3, 4, 4, 3, -1), sp(6, 6), frozenset()) is None     # five fretted, no two at the lowest fret


def test_fingers_never_exceed_four():
    assert max(CH._fingers((1, 2, 3, 4, 5, 6), False)) == 4
    assert CH._fingers((-1, 3, 2, 0, 1, 0), False) == (-1, 3, 2, -1, 1, -1)
    assert CH._fingers((-1, -1, 0, 2, 2, 2), True) == (-1, -1, -1, 1, 1, 1)
    assert CH._fingers((0, 0, 0, 0, 0, 0), False) == (-1,) * 6


@pytest.mark.parametrize('suffix, minor, tones', [
    ('+5b5', False, {0: 'root', 6: 'color', 4: 'third'}),             # '+' prefix removed, then the flat fifth wins
    ('msusaug', True, {0: 'root', 7: 'fifth', 5: 'third'}),           # only the leading 'm' is stripped
    ('susadd4sus2', False, {0: 'root', 7: 'fifth', 5: 'third'}),      # only the first sus is taken
    ('masusdim', False, {0: 'root', 7: 'fifth', 5: 'third'}),
    ('add9maj6', False, {0: 'root', 7: 'fifth', 4: 'third', 11: 'seventh', 2: 'ext'}),
    ('add9M6', False, {0: 'root', 7: 'fifth', 4: 'third', 11: 'seventh', 2: 'ext'}),
    ('6add9+', False, {0: 'root', 8: 'color', 4: 'third', 9: 'color', 2: 'ext'}),
    ('66/9+', False, {0: 'root', 8: 'color', 4: 'third', 9: 'color', 2: 'ext'}),
    ('m+5', True, {0: 'root', 8: 'color', 3: 'third'}),               # '+5' not directly after a digit
])
def test_parse_suffix_odd_combinations(suffix, minor, tones):
    assert CH.parse_suffix(suffix) == (minor, tones)


# --------------------------------------------------------------------------- strummed (textbook) voicings

@pytest.mark.parametrize('root, bass, suffix, frets', [
    (G, G, '', (3, 2, 0, 0, 0, 3)),                         # the general search: 32000x
    (D, D, '', (-1, -1, 0, 2, 3, 2)),                       # general: xx02x2 (a muted string inside)
    (A, A, '', (-1, 0, 2, 2, 2, 0)),                        # general: xxx220
    (A, A, 'sus4', (-1, 0, 0, 2, 3, 0)),
    (F, F, '', (1, 0, 3, 2, 1, -1)),                        # general: 103xxx (no C)
    (B, B, 'm', (-1, -1, -1, 4, 3, 2)),                     # open strings only in the open position
    (C, G, '', (3, 3, 2, 0, 1, 0)),                         # C/G: the printed bass lowest
    (C, C, '', (-1, 3, 2, 0, 1, 0)),
])
def test_strummed_voicings_are_the_textbook_shapes(root, bass, suffix, frets):
    v = CH.find_voicing(CH.make_spec(root, bass, suffix), strummed=True)
    assert v.frets == frets
    played = [i for i, f in enumerate(v.frets) if f >= 0]
    assert all(v.frets[i] >= 0 for i in range(played[0], played[-1] + 1))      # contiguous
    assert (CH.OPEN[played[0]] + v.frets[played[0]]) % 12 == bass               # the bass lowest


def test_the_general_search_is_unchanged():
    assert CH.find_voicing(CH.make_spec(G, G, '')).frets == (3, 2, 0, 0, 0, -1)
    assert CH.find_voicing(CH.make_spec(D, D, '')).frets == (-1, -1, 0, 2, -1, 2)


def test_triad_tones():
    assert CH.triad_tones(CH.make_spec(A, A, 'sus4')) == {A, D, E}
    assert CH.triad_tones(CH.make_spec(B, B, 'dim')) == {B, D, F}              # the diminished fifth
    assert CH.triad_tones(CH.make_spec(C, C, 'aug')) == {C, E, 8}              # the augmented fifth
    assert CH.triad_tones(CH.make_spec(G, G, '7')) == {G, B, D}


def test_strummable_rules():
    sp = CH.make_spec(D, D, '')
    assert CH._strummable((-1, -1, 0, 2, 3, 2), sp)
    assert not CH._strummable((-1, -1, 0, 2, -1, 2), sp)                       # a muted string inside
    assert not CH._strummable((-1, 0, 0, 2, 3, 2), sp)                         # the A lowest, not the D
    assert not CH._strummable((-1, -1, 0, 7, 7, -1), sp)                       # no F#
    assert not CH._strummable((10, 0, 0, 7, 7, 10), sp)                        # open strings in a movable shape
    assert not CH._strummable((-1, -1, -1, -1, 3, 2), sp)                      # two strings only
    assert CH._strum_cost((-1, -1, 0, 2, -1, 2), sp, frozenset()) is None
    assert CH._strum_cost((-1, -1, 0, 2, 3, 2), sp, frozenset({0})) is None    # a required tone missing
    # the general cost plus 0.6 more for each of the two unplayed strings
    assert CH._strum_cost((-1, -1, 0, 2, 3, 2), sp, sp.levels[0])[0] == pytest.approx(
        CH._evaluate((-1, -1, 0, 2, 3, 2), sp, sp.levels[0])[0] + 1.2)


def test_strummed_voicings_slack_capo_and_fallback():
    g = CH.make_spec(G, G, '')
    both = CH.strummed_voicings(g)
    assert [v.frets for v in both] == [(3, 2, 0, 0, 0, 3), (3, 2, 0, 0, 0, -1)]  # 2.35 and 2.4: within the slack
    assert len(CH.strummed_voicings(g, slack=0)) == 1
    assert both[0].fingers == (2, 1, -1, -1, -1, 3)
    assert both[0].level == 0
    # with a capo at 2 an A is played as the G shape
    assert CH.strummed_voicings(CH.make_spec(A, A, ''), capo=2)[0].frets == (3, 2, 0, 0, 0, 3)
    v = CH.find_voicing(CH.make_spec(D, D, '13b9'), max_fret=5, strummed=True)     # loses the colour tones: D7
    assert v.frets == (-1, -1, 0, 2, 1, 2)
    assert v.level == 1
    assert CH.find_voicing(CH.make_spec(F, F, ''), max_fret=1, strummed=True) is None
    assert CH.strummed_voicings(CH.make_spec(F, F, ''), max_fret=1) == []
