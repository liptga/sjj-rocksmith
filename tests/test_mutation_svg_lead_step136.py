"""Mutation-killing tests of svg_lead (step 136): fix_digit_one (synthetic data)."""
import svg_lead as L


def _e(char, kind='text', src='text', font='Serif', ext=10):
    return {'char': char, 'kind': kind, 'src': src, 'font': font, 'ext': ext}


def _run(dic, uses):
    L.fix_digit_one({'uses': uses}, dic)
    return {h: e['char'] for h, e in dic.items()}


def _single(dist, ext=10):
    dic = {'dot': _e('.'), 'i': _e('I', ext=ext)}
    return _run(dic, {'dot': [('H', 1, 100 + dist, 5)], 'i': [('H', 1, 100, 5)]})['i']


def test_dot_distance_window_is_exclusive_and_scaled_by_ext():
    assert _single(0.5) == '1'
    assert _single(10) == '1'
    assert _single(11.9) == '1'
    assert _single(0) == 'I'       # same x: not "before"
    assert _single(-3) == 'I'
    assert _single(12) == 'I'      # exactly ext * 1.2
    assert _single(15) == 'I'


def test_majority_of_uses_must_be_strictly_more_than_half():
    def run(n_uses, n_dots):
        uses = [('H', 1, 100, 10 * k) for k in range(n_uses)]
        dots = [('H', 1, 105, 10 * k) for k in range(n_dots)]
        return _run({'dot': _e('.'), 'i': _e('I')}, {'dot': dots, 'i': uses})['i']
    assert run(4, 2) == 'I'
    assert run(2, 1) == 'I'
    assert run(4, 3) == '1'
    assert run(1, 1) == '1'
    assert run(3, 2) == '1'


def test_only_serif_I_or_l_that_is_not_hand_labelled_is_converted():
    dic = {
        'dot': _e('.'),
        'hand': _e('I', src='hand'),
        'music': _e('I', kind='music'),
        'x': _e('X'),
        'sans': _e('I', font='Sans'),
        'nofont': _e('I', font=None),
        'serif_l': _e('l', font='Caladea-Regular'),
        'serif_I': _e('I', font='Serif Bold'),
        'cap_c': _e('I', font='caladea'),             # prefix match is case-sensitive
    }
    uses = {h: [('H', 1, 100, 5)] for h in dic}
    uses['dot'] = [('H', 1, 105, 5)]
    got = _run(dic, uses)
    assert [got[h] for h in ('hand', 'music', 'x', 'sans', 'nofont', 'cap_c')] == ['I', 'I', 'X', 'I', 'I', 'I']
    assert got['serif_l'] == '1'
    assert got['serif_I'] == '1'


def test_non_dot_text_and_non_text_dot_do_not_count_as_dots():
    dic = {'a': _e('a'), 'md': _e('.', kind='music'), 'i': _e('I')}
    uses = {'a': [('H', 1, 105, 5)], 'md': [('H', 1, 105, 5)], 'i': [('H', 1, 100, 5)]}
    assert _run(dic, uses)['i'] == 'I'


def test_skipped_entry_does_not_stop_the_loop():
    dic = {'hand': _e('I', src='hand'), 'dot': _e('.'), 'i': _e('I')}
    uses = {'hand': [('H', 1, 100, 5)], 'dot': [('H', 1, 105, 5)], 'i': [('H', 1, 100, 5)]}
    assert _run(dic, uses) == {'hand': 'I', 'dot': '.', 'i': '1'}
