"""Mutation step 56: m21_pitch_name / parse_songs_arg / safe_name of sjj_extract, judge / intro_items / _line of sjj_rs."""
from types import SimpleNamespace

import pytest

import sjj_extract as X
import sjj_rs


def test_m21_pitch_name_octave_and_every_accidental():
    L0, L1 = X.LETTERS[0], X.LETTERS[1]
    assert X.m21_pitch_name(28, 0) == L0 + '4'
    assert X.m21_pitch_name(56, 0) == L0 + '8'
    assert X.m21_pitch_name(29, -2) == L1 + '--4'
    assert X.m21_pitch_name(29, -1) == L1 + '-4'
    assert X.m21_pitch_name(29, 1) == L1 + '#4'
    assert X.m21_pitch_name(29, 2) == L1 + '##4'
    with pytest.raises(KeyError):
        X.m21_pitch_name(29, 3)


def test_parse_songs_arg():
    assert X.parse_songs_arg(None, 5) == [1, 2, 3, 4, 5]
    assert X.parse_songs_arg([], 3) == [1, 2, 3]
    assert X.parse_songs_arg(['1-2', '5-6', '9'], 99) == [1, 2, 5, 6, 9]


def test_safe_name_strips_punctuation_joins_words_and_cuts_at_60():
    assert X.safe_name('„Hi“, you: "all"! ’x’ a.b;c?') == 'Hi_you_all_x_abc'
    assert X.safe_name('  a \t b  ') == 'a_b'
    assert X.safe_name('x' * 70) == 'x' * 60


def _rep(shift=None, hit=0, zero=0, bpm=(0, 0), log=()):
    nh = {'lead': {'shift_s': shift, 'shift_hit_pct': hit, 'zero_hit_pct': zero},
          'bass': {'shift_s': None, 'shift_hit_pct': 0, 'zero_hit_pct': 0}}
    return {'timing': {'tap_fixes': {'corrected': 0, 'ritardando?': 0, 'kept': 0}, 'note_onsets': nh,
                       'bpm_p10_p90': bpm, 'log': list(log)}}


def test_judge_shift_thresholds_are_inclusive():
    status, why = sjj_rs.judge(_rep(0.12, 60, 35))
    assert status == 'check'
    assert len(why) == 1
    assert why[0].startswith('lead notes fit')
    assert sjj_rs.judge(_rep(0.119, 60, 35))[0] == 'ok'
    assert sjj_rs.judge(_rep(0.12, 59, 35))[0] == 'ok'


def test_judge_message_shows_the_shift_in_ms():
    _, why = sjj_rs.judge(_rep(-2.0, 70, 10))
    assert why == ['lead notes fit the onsets of the recording 70% at a shift of -2000 ms '
                   'but 10% as tapped (tapping latency?)']


def test_judge_tempo_spread_limit_is_exclusive():
    assert sjj_rs.judge(_rep(bpm=(10, 17)))[0] == 'ok'
    assert sjj_rs.judge(_rep(bpm=(10, 18))) == ('check', ['tempo varies 10-18 bpm'])


class _Tl:
    def t(self, q):
        return 0.5 * q


def test_intro_items_spreads_words_exactly(monkeypatch):
    monkeypatch.setattr(sjj_rs, 'INTRO_WORD_SECONDS', 0.4)
    seg = SimpleNamespace(pos=2.0, length=11.5)          # start 2.5, span 10, room int(10 * 0.5 / 0.4) = 12 words
    lines = ['a b c d e f', 'g h i j k l']                 # the two lines fill the room exactly: the heading stays
    items = sjj_rs.intro_items(seg, _Tl(), lines)
    words = list('abcde') + ['f+'] + list('ghijk') + ['l+', sjj_rs.INTRO_GAP_LINE]
    step = 10 / 13
    assert [w for _, _, w in items] == words
    for k, (s, e, _) in enumerate(items):
        assert s == pytest.approx(2.5 + k * step)
        assert e == pytest.approx(2.5 + (k + 0.9) * step)
    # one word more than the room: the heading goes first, then the lines that still do not fit
    items = sjj_rs.intro_items(seg, _Tl(), ['x', *lines])
    assert [w for _, _, w in items] == words
    items = sjj_rs.intro_items(seg, _Tl(), ['x', *lines, 'm n'])
    assert [w for _, _, w in items] == words


def test_intro_items_short_intro_keeps_the_first_line_and_min_span(monkeypatch):
    monkeypatch.setattr(sjj_rs, 'INTRO_WORD_SECONDS', 0.4)
    seg = SimpleNamespace(pos=0.0, length=2.0)            # span max(1, 0.5) = 1, room 1
    tl = SimpleNamespace(t=lambda q: 0.4 * q)
    items = sjj_rs.intro_items(seg, tl, ['a b'])          # a lone line always stays, even over the room
    assert [w for _, _, w in items] == ['a', 'b+', sjj_rs.INTRO_GAP_LINE]
    assert items[0][0] == pytest.approx(0.5)
    assert items[1][0] == pytest.approx(0.5 + 1 / 3)
    assert items[2][1] == pytest.approx(0.5 + 2.9 / 3)
    # the heading goes, the first arrangement line stays although it does not fit either
    assert [w for _, _, w in sjj_rs.intro_items(seg, tl, ['a b', 'c d', 'e'])] == ['c', 'd+', sjj_rs.INTRO_GAP_LINE]


def test_intro_word_seconds():
    assert sjj_rs.INTRO_WORD_SECONDS == 0.18


def test_line_of_error_and_normal_reports():
    why = ''.join(chr(65 + i % 26) for i in range(250))
    assert sjj_rs._line({'status': 'error', 'number': 7, 'why': [why]}) == '  7 ERROR ' + why[-200:]
    r = {'status': 'check', 'number': 12, 'title': 'T' * 40, 'why': ['x' * 70, 'y' * 70, 'z'],
         'timing': {'n_taps': 9, 'tap_fixes': {'corrected': 2, 'removed': 1}, 'bpm_median': 90},
         'capo': {'rhythm': 3, 'rhythm_simple': 0}}
    assert sjj_rs._line(r) == (' 12 ' + 'T' * 30 + ' check taps 9 fixed 2c/1r onsets  bpm 90 capo 3/0 '
                               + ('x' * 70 + '; ' + 'y' * 70 + '; z')[:120])
