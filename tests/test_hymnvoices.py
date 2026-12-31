"""sjjrs.hymnvoices: the rhythm of the generated inner voices of a lead sheet (synthetic songs)."""
from fractions import Fraction as Fr

import pytest

from sjjrs import chords as CH
from sjjrs import hymnvoices as HV
from sjjrs.score import VMeasure

C, F, G = CH.make_spec(0, 0, ''), CH.make_spec(5, 5, ''), CH.make_spec(7, 7, '')


def _n(*notes):
    return [(Fr(s), Fr(e), m) for s, e, m in notes]


def _measures(n, ts=(4, 4), pickup=None):
    """n bars of `ts`, after a pickup bar of `pickup` quarters when given."""
    bar = Fr(4 * ts[0], ts[1])
    ms, t = [], Fr(0)
    if pickup is not None:
        ms.append(VMeasure(0, 0, t, Fr(pickup), ts, 0, True, 0))
        t += Fr(pickup)
    for i in range(n):
        k = len(ms)
        ms.append(VMeasure(k, k, t, bar, ts, 0, k == 0, 0))
        t += bar
    return ms


def test_melody_beats_half_beats_a_skipped_sixteenth_and_a_chord_change():
    ms = _measures(2)
    melody = _n((0, 1, 72), (1, 1.5, 74), (1.5, 1.75, 76), (1.75, 2, 77), (2, 4, 79), (4, 8, 72))
    bass = _n((0, 2, 48), (2, 3, 53), (3, 4, 55), (4, 8, 48))
    chords = [(Fr(0), Fr(2.5), C), (Fr(2.5), Fr(4), F), (Fr(4), Fr(8), C)]
    t = HV.onsets(melody, chords, ms, bass)
    # 1.75 (a sixteenth) is skipped; 2.5 is the chord change under the held melody, 3 a bass onset
    assert t == [0, 1, Fr(3, 2), 2, Fr(5, 2), 3, 4]


def test_a_chord_change_off_the_grid_is_kept_and_the_subdivision_spacing_applies():
    ms = _measures(1)
    melody = _n((0, 1, 72), (1, 4, 74))
    bass = _n((0, 4, 48))
    chords = [(Fr(0), Fr(5, 4), C), (Fr(5, 4), Fr(4), G)]
    assert HV.onsets(melody, chords, ms, bass) == [0, 1, Fr(5, 4)]
    near = _n((0, 1, 72), (1, 1.5, 74), (1.5, 4, 76))                         # 1.5 is a sixteenth after the change
    assert HV.onsets(near, chords, ms, bass) == [0, 1, Fr(5, 4)]
    assert HV.onsets(melody, [], ms, bass) == []                              # no chords: no onsets


def test_compound_meter_uses_a_third_of_the_beat():
    ms = _measures(1, ts=(6, 8))
    melody = _n((0, 0.5, 72), (0.5, 1, 74), (1, 1.25, 76), (1.25, 1.5, 77), (1.5, 3, 79))
    t = HV.onsets(melody, [(Fr(0), Fr(3), C)], ms, _n((0, 3, 48)))
    assert t == [0, Fr(1, 2), 1, Fr(3, 2)]                                    # the sixteenth at 1.25 is skipped


def test_a_melody_rest_under_a_held_bass_keeps_the_voices_and_a_full_rest_silences_them():
    ms = _measures(2)
    melody = _n((0, 2, 72), (3, 4, 74), (6, 8, 76))                            # rests 2-3 and 4-6
    bass = _n((0, 4, 48))                                                     # held over the first rest only
    chords = [(Fr(0), Fr(2), C), (Fr(2), Fr(5), G), (Fr(5), Fr(8), C)]
    t = HV.onsets(melody, chords, ms, bass)
    assert t == [0, 2, 3, 6]                                                  # the change at 5 sounds over nothing
    assert HV.spans(t, melody, bass, Fr(8)) == [(0, 2), (2, 3), (3, 4), (6, 8)]


def test_a_pickup_bar_has_onsets_only_where_the_melody_strikes():
    ms = _measures(1, pickup=1)
    melody = _n((0, 0.5, 67), (0.5, 1, 69), (1, 5, 72))
    bass = _n((1, 5, 48))
    chords = [(Fr(0), Fr(5), C)]
    assert HV.onsets(melody, chords, ms, bass) == [0, Fr(1, 2), 1]
    late = _n((0.5, 1, 69), (1, 5, 72))                                       # the melody starts on the half beat
    assert HV.onsets(late, chords, ms, bass) == [Fr(1, 2), 1]
    assert HV.onsets(_n((1, 5, 72)), chords, ms, bass) == [1]                 # no melody in the pickup: nothing
    assert HV.onsets(melody, [(Fr(1), Fr(5), C)], ms, bass) == [0, Fr(1, 2), 1]   # before the first chord


def test_nothing_before_the_first_chord_outside_a_pickup():
    ms = _measures(2)
    melody = _n((0, 4, 72), (4, 8, 74))
    assert HV.onsets(melody, [(Fr(4), Fr(8), C)], ms, _n((0, 8, 48))) == [4]


def test_spans_end_at_the_next_onset_or_the_song_end():
    melody = _n((0, 2, 72), (2, 4, 74))
    assert HV.spans([0, 2], melody, [], Fr(4)) == [(0, 2), (2, 4)]
    assert HV.spans([], melody, [], Fr(4)) == []


# ---- pitches ----

G7 = CH.make_spec(7, 7, '7')
AM = CH.make_spec(9, 9, 'm')


def _at(notes, t):
    """The pitch of `notes` sounding at time t, or None."""
    return next((m for s, e, m in notes if s <= t < e), None)


def _four(melody, out, bass, t):
    return [_at(v, t) for v in (melody, out['alto'], out['tenor'], bass)]


def _cadence():
    ms = _measures(2)
    melody = _n((0, 2, 72), (2, 4, 71), (4, 8, 72))
    bass = _n((0, 2, 53), (2, 4, 43), (4, 8, 48))
    return ms, melody, bass


def test_a_cadence_comes_out_in_textbook_voicing_without_parallels():
    ms, melody, bass = _cadence()
    chords = [(Fr(0), Fr(2), F), (Fr(2), Fr(4), G), (Fr(4), Fr(8), C)]
    out = HV.lines(melody, chords, ms, Fr(8), bass)
    assert out == {'alto': [(0, 2, 65), (2, 4, 62), (4, 8, 64)], 'tenor': [(0, 2, 57), (2, 4, 55), (4, 8, 55)]}
    times = [0, 2, 4]
    for t1, t2 in zip(times, times[1:]):
        v1, v2 = _four(melody, out, bass, t1), _four(melody, out, bass, t2)
        for i in range(4):
            for j in range(i + 1, 4):
                assert not HV._parallel(v1[i], v2[i], v1[j], v2[j])
    # the tenor's G repeats at 4, where the melody and the bass both strike again
    assert len(out['tenor']) == 3


def test_parallels_and_leaps_are_detected_and_cost():
    assert HV._parallel(67, 69, 60, 62)
    assert HV._parallel(72, 74, 60, 62)
    assert not HV._parallel(67, 67, 60, 62)
    assert not HV._parallel(67, 69, 60, 61)
    assert not HV._parallel(None, 69, 60, 62)
    a = ((64, 55), 0.0, (False, False))
    b = ((65, 57), 0.0, (False, False))
    far = ((76, 57), 0.0, (False, False))
    ctx = (72, 72, 48, 48, 'both')
    costs = HV.Costs()
    assert HV._pair_transition(a, far, ctx, HV.step_p_default(), costs) > \
        HV._pair_transition(a, b, ctx, HV.step_p_default(), costs) + costs.leap - 1e-9
    par = (72, 74, 48, 50, 'both')                              # soprano and bass in parallel octaves already
    up = ((66, 57), 0.0, (False, False))
    assert HV._pair_transition(((64, 55), 0, (False, False)), up, par, HV.step_p_default(), costs) >= costs.parallel


def test_a_common_tone_is_held_where_only_the_melody_strikes():
    ms = _measures(1)
    melody = _n((0, 2, 76), (2, 4, 77))
    bass = _n((0, 4, 48))
    fc = CH.make_spec(5, 0, '')                                               # F/C: the C is common with C major
    out = HV.lines(melody, [(Fr(0), Fr(2), C), (Fr(2), Fr(4), fc)], ms, Fr(4), bass)
    assert any((s, e) == (0, 4) for v in out.values() for s, e, _ in v)
    assert all(_at(out[v], 2) % 12 in fc.tones for v in HV.VOICES)


def test_the_voices_stay_in_their_hard_ranges_and_below_the_melody():
    ms = _measures(2)
    melody = _n((0, 1, 84), (1, 2, 81), (2, 3, 79), (3, 4, 76), (4, 6, 67), (6, 8, 72))
    bass = _n((0, 2, 48), (2, 4, 53), (4, 6, 55), (6, 8, 48))
    chords = [(Fr(0), Fr(2), C), (Fr(2), Fr(4), F), (Fr(4), Fr(6), G), (Fr(6), Fr(8), C)]
    out = HV.lines(melody, chords, ms, Fr(8), bass)
    assert all(HV.ALTO_RANGE[0] <= m <= HV.ALTO_RANGE[3] for _, _, m in out['alto'])
    assert all(HV.TENOR_RANGE[0] <= m <= HV.TENOR_RANGE[3] for _, _, m in out['tenor'])
    for t in range(8):
        s, a, te, b = _four(melody, out, bass, t)
        assert s >= a >= te >= b
        assert s - a <= 12
        assert a - te <= 12


def test_no_crossing_when_the_melody_dips_low():
    ms = _measures(1)
    melody = _n((0, 1, 67), (1, 2, 60), (2, 3, 57), (3, 4, 60))
    bass = _n((0, 2, 48), (2, 3, 41), (3, 4, 48))
    chords = [(Fr(0), Fr(2), C), (Fr(2), Fr(3), F), (Fr(3), Fr(4), C)]
    out = HV.lines(melody, chords, ms, Fr(4), bass)
    for t in range(4):
        s, a, te, b = _four(melody, out, bass, t)
        assert s >= a >= te >= b
    # a melody under the alto's hard minimum: the hard limits are dropped there, not the order
    low = _n((0, 4, 48))
    out = HV.lines(low, [(Fr(0), Fr(4), C)], ms, Fr(4), _n((0, 4, 36)))
    assert out['alto']
    assert out['alto'][0][2] <= 48
    assert out['tenor'][0][2] >= 36
    # a melody below the bass: no voicing at all, the onset stays silent
    out = HV.lines(_n((0, 4, 40)), [(Fr(0), Fr(4), C)], ms, Fr(4), _n((0, 4, 48)))
    assert out == {'alto': [], 'tenor': []}


def test_a_seventh_chord_is_not_doubled_and_keeps_its_third():
    ms, melody, bass = _cadence()
    chords = [(Fr(0), Fr(2), F), (Fr(2), Fr(4), G7), (Fr(4), Fr(8), C)]
    out = HV.lines(melody, chords, ms, Fr(8), bass)
    pcs = [p % 12 for p in _four(melody, out, bass, 2)]
    assert pcs.count(5) <= 1
    assert 11 in pcs
    assert all(pc in G7.tones for pc in pcs)
    assert HV._doubling((5, 5, 11, 7), G7, HV.Costs()) == HV.Costs().doubled_seventh
    assert HV._doubling((7, 2, 2, 7), G7, HV.Costs()) == HV.Costs().missing_third
    assert HV._doubling((11, 11, 2, 7), G7, HV.Costs()) == HV.Costs().doubled_third
    assert HV._doubling((None, 0, 4, 7), C, HV.Costs()) == 0.0


def test_passing_tones_are_off_the_down_beat_and_move_by_step():
    ms = _measures(2)
    melody = _n(*[(i, i + 1, p) for i, p in enumerate((79, 77, 76, 74, 72, 74, 76, 77))])
    bass = _n((0, 4, 48), (4, 8, 48))
    chords = [(Fr(0), Fr(8), C)]
    eager = {v: {pos: {**t, 'passing': 0.9} for pos, t in tab.items()}
             for v, tab in (('alto', HV.ALTO_ROLE_P), ('tenor', HV.TENOR_ROLE_P))}
    # the step-3 weights: the tuned interval weight (4.0) keeps the voices still, and against these eager tables the
    # tuned passing weight (0.5) is too weak to keep a passing tone off the last onset
    out = HV.lines(melody, chords, ms, Fr(8), bass, costs=HV.Costs(interval=1.0, passing=2.0), role_p=eager)
    found = 0
    for v in HV.VOICES:
        notes = out[v]
        for i, (s, _, p) in enumerate(notes):
            if p % 12 in C.tones:
                continue
            found += 1
            assert s % 4 != 0
            assert 0 < i < len(notes) - 1
            assert abs(p - notes[i - 1][2]) <= 2
            assert abs(notes[i + 1][2] - p) <= 2
    assert found
    # with the printed tables a down beat never offers a passing tone
    layer = HV._layer(C, frozenset(range(12)) & HV.scale(0), 'down', 72, 48, HV.role_p_default(), HV.Costs())
    assert all(a % 12 in C.tones and t % 12 in C.tones for (a, t), _, _ in layer)


def test_the_voices_are_silent_where_the_melody_and_the_bass_both_rest():
    ms = _measures(2)
    melody = _n((0, 2, 72), (2, 4, 74), (6, 8, 72))
    bass = _n((0, 2, 48), (2, 4, 43), (6, 8, 48))
    chords = [(Fr(0), Fr(2), C), (Fr(2), Fr(6), G), (Fr(6), Fr(8), C)]
    out = HV.lines(melody, chords, ms, Fr(8), bass)
    for v in HV.VOICES:
        assert all(e <= 4 or s >= 6 for s, e, _ in out[v])
        assert _at(out[v], 0)
        assert _at(out[v], 6)
    assert HV.lines(melody, [], ms, Fr(8), bass) == {'alto': [], 'tenor': []}


def test_a_pickup_onset_before_the_first_chord_takes_the_first_chord():
    ms = _measures(1, pickup=1)
    melody = _n((0, 1, 67), (1, 5, 72))
    out = HV.lines(melody, [(Fr(1), Fr(5), C)], ms, Fr(5), _n((1, 5, 48)))
    assert _at(out['alto'], 0) % 12 in C.tones
    assert _at(out['tenor'], 0) % 12 in C.tones


def test_close_voicing_takes_the_two_chord_tones_below_the_melody():
    ms, melody, bass = _cadence()
    chords = [(Fr(0), Fr(2), F), (Fr(2), Fr(4), G), (Fr(4), Fr(8), C)]
    out = HV.close_voicing(melody, chords, ms, Fr(8), bass)
    assert out == {'alto': [(0, 2, 69), (2, 4, 67), (4, 8, 67)], 'tenor': [(0, 2, 65), (2, 4, 62), (4, 8, 64)]}
    # a bass onset in a melody rest: silent; a chord of two pitch classes reuses them
    ms1 = _measures(1)
    rest = HV.close_voicing(_n((0, 2, 72)), [(Fr(0), Fr(4), C)], ms1, Fr(4), _n((0, 2, 48), (2, 4, 43)))
    assert rest == {'alto': [(0, 2, 67)], 'tenor': [(0, 2, 64)]}
    fifth = CH.Spec(root=0, bass=0, tones=frozenset({0, 7}), levels=())
    two = HV.close_voicing(_n((0, 4, 72)), [(Fr(0), Fr(4), fifth)], ms1, Fr(4), _n((0, 4, 48)))
    assert two == {'alto': [(0, 4, 67)], 'tenor': [(0, 4, 60)]}
    # a held melody over a moving bass: the same close chord is held, not struck again
    held = HV.close_voicing(_n((0, 4, 72)), [(Fr(0), Fr(4), C)], ms1, Fr(4), _n((0, 2, 48), (2, 4, 43)))
    assert held == {'alto': [(0, 4, 67)], 'tenor': [(0, 4, 64)]}
    assert HV.close_voicing(_n((0, 4, 72)), [], ms1, Fr(4), []) == {'alto': [], 'tenor': []}


def test_a_held_voice_stays_below_a_melody_dip_and_above_a_bass_rise_off_the_grid():
    ms = _measures(1)
    # the sixteenths at 1.75 are no onsets: the alto struck at 0 is held under the melody's 62 there, the tenor
    # over the bass's 55
    melody = _n((0, 1.75, 72), (1.75, 2, 62), (2, 4, 72))
    bass = _n((0, 1.75, 48), (1.75, 2, 55), (2, 4, 48))
    out = HV.lines(melody, [(Fr(0), Fr(4), C)], ms, Fr(4), bass)
    assert _at(out['alto'], Fr(7, 4)) <= 62
    assert _at(out['tenor'], Fr(7, 4)) >= 55
    assert HV._extreme(melody, Fr(0), Fr(2), min) == 62
    assert HV._extreme(melody, Fr(5), Fr(6), max) is None


# --------------------------------------------------------------------------- descant (lead_descant)

Am, Dm = CH.make_spec(9, 9, 'm'), CH.make_spec(2, 2, 'm')
# four bars of 4/4: a hymn-like tune in quarters and halves, a chord on every two beats (one change off the beat)
TUNE = _n((0, 1, 72), (1, 2, 74), (2, 3, 76), (3, 4, 72), (4, 5, 77), (5, 6, 76), (6, 8, 74),
          (8, 9, 72), (9, 10, 71), (10, 11, 69), (11, 12, 71), (12, 14, 72), (14, 16, 67))
TUNE_CHORDS = [(Fr(0), Fr(2), C), (Fr(2), Fr(4), C), (Fr(4), Fr(6), F), (Fr(6), Fr(8), G), (Fr(8), Fr(9.5), C),
               (Fr(9.5), Fr(12), Am), (Fr(12), Fr(14), Dm), (Fr(14), Fr(16), C)]


def _descant_checks(melody, chords, ms, length):
    """The rules of the descant on one song: above the melody within the interval limits, chord tones on the
    chord starts and strong beats, at most one note per beat, no parallel fifths / octaves at consecutive onsets."""
    out = HV.descant(melody, chords, ms, length)
    assert out
    assert len(out) < len(melody)                                   # longer notes than the melody's
    onsets = HV.descant_onsets(chords, ms, length)
    kinds = dict(onsets)
    for s, e, d in out:
        for a, b, m in melody:
            if a < e and b > s:
                assert HV.DESCANT_MIN <= d - m <= HV.DESCANT_MAX
        assert s in kinds
        if kinds[s] != 'weak':
            assert d % 12 in HV._chord_at(chords, s)[2].tones
    beats = [vm.start + k for vm in ms for k in range(int(vm.length))]
    buckets = [max(b for b in beats if b <= s) for s, _, _ in out]
    assert len(buckets) == len(set(buckets))                                 # at most one note per beat
    times = [t for t, _ in onsets]
    for t1, t2 in zip(times, times[1:]):
        x1, x2, m1, m2 = _at(out, t1), _at(out, t2), _at(melody, t1), _at(melody, t2)
        assert not HV._parallel(x1, x2, m1, m2)
    return out


def test_descant_lies_above_the_melody_on_chord_tones_without_parallels():
    out = _descant_checks(TUNE, TUNE_CHORDS, _measures(4), Fr(16))
    top = max(m for _, _, m in TUNE) + HV.DESCANT_CENTRE
    assert all(abs(d - top) <= HV.DESCANT_HALF_RANGE for _, _, d in out)


def test_descant_in_three_four_and_after_a_pickup():
    ms = _measures(2, ts=(3, 4), pickup=1)
    melody = _n((0, 1, 67), (1, 2, 72), (2, 3, 74), (3, 4, 76), (4, 7, 72))
    chords = [(Fr(0), Fr(4), C), (Fr(4), Fr(7), G)]
    _descant_checks(melody, chords, ms, Fr(7))
    assert HV._beats(ms) == [(0, False), (1, True), (2, False), (3, False), (4, True), (5, False), (6, False)]


def test_beats_strong_on_the_bar_line_and_the_middle_of_an_even_bar():
    assert [s for _, s in HV._beats(_measures(1))] == [True, False, True, False]
    assert [s for _, s in HV._beats(_measures(1, ts=(2, 4)))] == [True, False]
    assert [s for _, s in HV._beats(_measures(1, ts=(3, 4)))] == [True, False, False]
    assert HV._beats(_measures(1, ts=(6, 8))) == [(0, True), (Fr(3, 2), False)]
    assert HV._beats(_measures(1, pickup=Fr(3, 2))) == [(Fr(1, 2), False), (Fr(3, 2), True), (Fr(5, 2), False),
                                                         (Fr(7, 2), True), (Fr(9, 2), False)]


def test_descant_onsets_one_per_beat_the_chord_change_first():
    ms = _measures(1)
    chords = [(Fr(1), Fr(1.5), C), (Fr(1.5), Fr(2), F), (Fr(2), Fr(3.5), G), (Fr(3.5), Fr(4), C)]
    # nothing before the first chord; the second change in beat 2 is left out; beat 3 is strong; the change at 3.5
    assert HV.descant_onsets(chords, ms, Fr(4)) == [(1, 'change'), (2, 'change'), (Fr(7, 2), 'change')]
    assert HV.descant_onsets([(Fr(0), Fr(4), C)], ms, Fr(4)) == [(0, 'change'), (1, 'weak'), (2, 'strong'),
                                                                  (3, 'weak')]
    assert HV.descant_onsets([], ms, Fr(4)) == []
    assert HV.descant(TUNE, [], ms, Fr(4)) == []
    assert HV.descant([], TUNE_CHORDS, ms, Fr(4)) == []


def test_descant_rests_with_the_melody():
    ms = _measures(2)
    melody = _n((0, 2, 72), (2, 3, 74), (5, 8, 76))                          # a rest from 3 to 5
    out = HV.descant(melody, [(Fr(0), Fr(8), C)], ms, Fr(8))
    assert out
    assert all(not (s < 5 and e > 3) for s, e, _ in out)


def test_descant_layer_passing_tones_only_on_weak_beats_and_the_loose_fallback():
    keypcs = HV.scale(0)
    costs = HV.DescantCosts()
    weak = HV._descant_layer(C, keypcs, 'weak', 72, (72, 72, 76), costs)
    strong = HV._descant_layer(C, keypcs, 'strong', 72, (72, 72, 76), costs)
    assert any(c[2][0] for c in weak)
    assert not any(c[2][0] for c in strong)
    assert {c[0] % 12 for c in strong} <= C.tones
    assert all(75 <= c[0] <= 88 for c in weak)
    # the melody leaps two octaves within the span: no pitch is a third above the top and a tenth above the bottom
    assert HV._descant_layer(C, keypcs, 'strong', 60, (60, 84, 88), costs) == []
    loose = HV._descant_layer(C, keypcs, 'strong', 60, (60, 84, 88), costs, strict=False)
    assert loose
    assert all(87 <= c[0] <= 100 for c in loose)
    # the melody's own pitch class (an octave doubling) costs DescantCosts.unison more
    other = {c[0]: c[1] for c in HV._descant_layer(C, keypcs, 'strong', 73, (72, 72, 76), costs)}
    assert {c[0]: c[1] for c in strong}[84] - other[84] == pytest.approx(costs.unison)


def test_descant_transition_prefers_contrary_motion_and_forbids_parallels():
    costs = HV.DescantCosts()
    c = lambda p, passing=False: (p, 0.0, (passing,))
    t = lambda a, b, ctx: HV._descant_transition(a, b, ctx, HV.DESCANT_STEP_P, costs)
    contrary = t(c(77), c(76), (72, 74, 'change'))
    oblique = t(c(77), c(76), (72, 72, 'change'))
    similar = t(c(77), c(79), (72, 74, 'change'))                           # fourths: similar, not parallel
    fifths = t(c(79), c(81), (72, 74, 'change'))
    octaves = t(c(84), c(86), (72, 74, 'change'))
    assert contrary == oblique
    assert similar - contrary == pytest.approx(costs.similar)
    assert fifths - similar == pytest.approx(costs.parallel)
    assert octaves == pytest.approx(fifths)
    assert t(c(79), c(79), (72, 74, 'weak')) < t(c(79), c(77), (72, 74, 'weak'))   # held over a weak beat
    assert t(c(79), c(79), (72, 74, 'weak')) < t(c(79), c(79), (72, 74, 'change'))
    assert t(c(76), c(88), (72, 71, 'strong')) > t(c(76), c(79), (72, 71, 'strong')) + costs.leap
    assert t(c(77, True), c(81), (72, 71, 'strong')) > t(c(77, True), c(79), (72, 71, 'strong'))


def test_descant_avoids_the_parallel_octave_a_greedy_choice_would_take():
    ms = _measures(1)
    melody = _n((0, 2, 72), (2, 4, 74))                                      # C5 -> D5 under C -> G
    out = HV.descant(melody, [(Fr(0), Fr(2), C), (Fr(2), Fr(4), G)], ms, Fr(4))
    x1, x2 = _at(out, 0), _at(out, 2)
    assert not HV._parallel(x1, x2, 72, 74)
