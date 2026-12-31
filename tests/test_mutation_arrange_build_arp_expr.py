"""Mutation tests of sjjrs.arrange: build_bass_arp_expr (the fret limit, the fretting calls, the part and its info)
and stem_source (the fold boundaries and the LOW_MAX_FOLD threshold)."""
from fractions import Fraction as Fr

import pytest

from sjjrs import arrange as AR
from test_bass_arp import _expr_song, _halves
from test_bass_variants import Ev, Stub


def _song():
    return _expr_song((4, 4), 4, [(0, 5, 5, ''), (8, 7, 7, '')], _halves(4))


def _spy_frets(monkeypatch):
    calls = []
    real = AR._bass_frets

    def spy(song, pitches, tuning, max_fret, **flags):
        calls.append((song, tuple(tuning), max_fret, flags))
        return real(song, pitches, tuning, max_fret, **flags)

    monkeypatch.setattr(AR, '_bass_frets', spy)
    return calls


def test_arp_expr_frets_the_song_on_the_standard_tuning_with_the_default_limit_and_the_fall_offs(monkeypatch):
    song = _song()
    calls = _spy_frets(monkeypatch)
    part = AR.build_bass_arp_expr(song)
    assert len(calls) == 2
    for s, tuning, limit, _ in calls:
        assert s is song
        assert tuning == tuple(AR.bass_open(False))
        assert limit == 17
    assert set(calls[0][3]) == {'legato', 'slides'}
    assert set(calls[1][3]) == {'legato', 'slides', 'fall_offs'}
    falls = calls[1][3]['fall_offs']
    assert isinstance(falls, list)
    assert len(falls) == len(part.notes)
    assert falls[-1] is True


def test_arp_expr_high_takes_the_limit_of_the_scale_and_the_normal_one_stays_at_the_argument(monkeypatch):
    calls = _spy_frets(monkeypatch)
    AR.build_bass_arp_expr(_song(), high=True)
    assert {c[2] for c in calls} == {21}
    del calls[:]
    AR.build_bass_arp_expr(_song(), max_fret=15)
    assert {c[2] for c in calls} == {15}


def test_arp_expr_info_and_string_count():
    part = AR.build_bass_arp_expr(_song())
    assert part.strings == 4
    assert part.info['notes'] == part.info['events'] == len(part.notes) > 0
    assert part.info['chords'] == 0
    assert part.info['drop_d'] is False
    assert part.info['octave_shift'] == 0
    assert part.info['folded'] == 0
    assert part.info['highest_fret'] == max(n.fret for n in part.notes) > 0
    high = AR.build_bass_arp_expr(_song(), high=True)
    assert high.strings == 4
    assert high.info['chords'] == 0
    assert high.info['drop_d'] is False


def test_arp_expr_without_events_has_highest_fret_zero(monkeypatch):
    monkeypatch.setattr(AR, 'arp_stem_events', lambda song: ([], {}))
    part = AR.build_bass_arp_expr(_song())
    assert part.notes == []
    assert part.info == {'notes': 0, 'chords': 0, 'octave_shift': 0, 'folded': 0, 'events': 0, 'drop_d': False,
                         'highest_fret': 0, 'slurred': 0, 'legato': 0, 'slides': 0, 'fall_offs': 0}


def test_arp_expr_high_folds_up_to_the_lowest_string_not_to_a_higher_one(monkeypatch):
    # 18 + 12 = 30 lies on the E string (open 28): kept; a fold floor of the A or D string would lift it
    monkeypatch.setattr(AR, 'arp_stem_events', lambda song: ([(Fr(0), Fr(1), 18, 'R', 0)], {}))
    part = AR.build_bass_arp_expr(_song(), high=True)
    assert [n.midi for n in part.notes] == [30]
    assert part.info['folded'] == 0


# ---- stem_source ----

def _printed(*printed_pitches):
    return Stub(*[Ev(k, k + 1, p) for k, p in enumerate(printed_pitches)])


def test_stem_source_counts_notes_on_the_range_ends_as_inside():
    # printed 40 / 57 sound 28 / 45: exactly the lowest and highest note of the range
    source, folded, origin = AR.stem_source(_printed(40, 57), 28, 45)
    assert [m for *_, m in source] == [28, 45]
    assert folded == 0
    assert origin == 'printed'


@pytest.mark.parametrize('low_notes,expected', [(3, 'printed'), (4, 'hymn')])
def test_stem_source_switches_to_the_hymn_bass_only_above_the_low_max_fold_share(low_notes, expected):
    # ten notes: three folded notes are exactly LOW_MAX_FOLD (0.3), four are more
    stub = _printed(*([38] * low_notes + [57] * (10 - low_notes)))
    _, _, origin = AR.stem_source(stub, 28, 45)
    assert origin == expected
