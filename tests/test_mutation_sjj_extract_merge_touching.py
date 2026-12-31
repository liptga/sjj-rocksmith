"""Mutation-killing tests for sjj_extract.merge_touching."""
import sjj_extract as SX


def W(text, x0, x1, y=0.0, font='F', size=10.0):
    return SX.Word(text, x0, x1, y, font, size)


def test_merges_accent_piece_into_previous_word_on_same_line():
    words = [W('z', 0, 3, y=20.0, size=7.0), W('a', 0, 10, y=0.0, size=9.0), W('é', 9.5, 9.75, y=0.25, size=5.0)]
    out = SX.merge_touching(words)
    assert [(w.text, w.x0, w.x1, w.y, w.font, w.size) for w in out] == [
        ('aé', 0, 10, 0.0, 'F', 9.0), ('z', 0, 3, 20.0, 'F', 7.0)]
    # the right edge grows when the accent piece reaches further
    out = SX.merge_touching([W('a', 0, 10), W('é', 10.5, 12)])
    assert (out[0].text, out[0].x1) == ('aé', 12)


def test_sort_order_and_vertical_direction():
    # input out of x order is sorted before merging
    out = SX.merge_touching([W('é', 5.5, 6), W('a', 0, 5)])
    assert [w.text for w in out] == ['aé']
    # the later word may sit slightly above or below the earlier one
    assert len(SX.merge_touching([W('a', 0, 5, y=0.5), W('é', 5, 6, y=1.0)])) == 1
    assert len(SX.merge_touching([W('a', 0, 5, y=0.0), W('é', 5, 6, y=0.5)])) == 1
    # rows are sorted by rounded y first, then x
    out = SX.merge_touching([W('b', 0, 1, y=30.0), W('a', 50, 51, y=10.0)])
    assert [w.text for w in out] == ['a', 'b']


def test_boundaries_and_conditions():
    assert len(SX.merge_touching([W('a', 0, 5, y=0.0), W('é', 5, 6, y=0.6)])) == 2   # y gap 0.6 is not < 0.6
    assert len(SX.merge_touching([W('a', -5, 0), W('é', 0.8, 6.5)])) == 2             # gap 0.8 is not < 0.8
    assert len(SX.merge_touching([W('a', 0, 5), W('é', 5.75, 6.5)])) == 1
    assert len(SX.merge_touching([W('a', 0, 5), W('é', 4, 6.5)])) == 1                # overlap merges
    assert len(SX.merge_touching([W('a', 0, 5), W('é', 5, 6, y=50.0)])) == 2          # other line
    assert len(SX.merge_touching([W('a', 0, 5), W('é', 5, 6, font='G')])) == 2        # other font
    assert len(SX.merge_touching([W('a', 0, 5), W('b', 5, 6)])) == 2                  # ascii start
    assert len(SX.merge_touching([W('a', 0, 5), W('aé', 5, 6)])) == 2                 # only first char counts
    assert [w.text for w in SX.merge_touching([W('a', 0, 5), W('éa', 5, 6)])] == ['aéa']
    assert SX.merge_touching([]) == []
