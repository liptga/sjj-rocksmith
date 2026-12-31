"""tools/listening_guide.py: the Arrangement parser, bar starts, pitch, new-note matching, approaches and fills."""
import listening_guide as LG


def write(tmp_path, notes=(), chords=(), templates='', tuning='', name='a.xml'):
    """notes: (time, string, fret, extra attrs); chords: (time, chordId)."""
    beats = ''.join(f'<ebeat time="{i}" measure="{i // 4 if i % 4 == 0 else -1}"/>' for i in range(17))
    ns = ''.join(f'<note time="{t}" string="{s}" fret="{f}" {x}/>' for t, s, f, x in notes)
    cs = ''.join(f'<chord time="{t}" chordId="{c}"><chordNote string="0" fret="1"/></chord>' for t, c in chords)
    p = tmp_path / name
    p.write_text(f'<song>{tuning}<chordTemplates>{templates}</chordTemplates><ebeats>{beats}</ebeats><levels><level>'
                 f'<notes>{ns}</notes><chords>{cs}</chords></level></levels></song>', encoding='utf-8')
    return LG.Arrangement(p)


def test_parser_defaults_tuning_names_order_and_bars(tmp_path):
    a = write(tmp_path, chords=[(1, 0)], templates='<chordTemplate/>')
    assert a.tuning == [0] * 6
    assert a.events[0][1]['name'] == ''
    assert a.bars == [0.0, 4.0, 8.0, 12.0, 16.0]          # the measure="-1" beats are no bars
    a = write(tmp_path, chords=[(1, 0)])                   # no chord templates at all
    assert a.events[0][1]['name'] == ''
    a = write(tmp_path, tuning='<tuning string0="-2" string1="1" string2="0" string3="3"/>')
    assert a.tuning == [-2, 1, 0, 3]
    # a note and a chord at the same time keep their order (no comparing of the attribute dicts)
    a = write(tmp_path, notes=[(2, 0, 0, '')], chords=[(2, 0)], templates='<chordTemplate chordName="C"/>')
    assert [e[2] is None for e in a.events] == [True, False]
    assert a.events[1][1]['name'] == 'C'


def test_starts_bar_and_pitch(tmp_path):
    a = write(tmp_path, tuning='<tuning string0="0" string1="2" string2="0" string3="0"/>')
    assert a.starts_bar(0.0)                 # the first bar
    assert a.starts_bar(0.002)               # exactly EPS away (0.0 and 0.002 are exact in floating point)
    assert not a.starts_bar(4.01)
    assert not a.starts_bar(-1.0)
    assert a.pitch({'string': '1', 'fret': '3'}) == 33 + 2 + 3


def test_on_and_slides():
    assert LG._on({'mute': '1'}, 'mute')
    assert not LG._on({'mute': '0'}, 'mute')
    assert not LG._on({}, 'mute')
    assert LG._slides({'slideTo': '0'})
    assert LG._slides({'slideTo': '1'})
    assert not LG._slides({'slideTo': '-1'})
    assert not LG._slides({})


def test_new_notes_match_on_hundredths(tmp_path):
    plain = write(tmp_path, notes=[(1.001, 0, 3, ''), (2.2, 0, 3, '')], name='p.xml')
    arr = write(tmp_path, notes=[(1.002, 0, 3, ''), (1.2, 0, 3, ''), (2.2, 0, 3, ''), (2.2, 0, 4, '')], name='b.xml')
    assert LG._new_notes(arr, plain) == {1, 3}


def test_approaches_skip_muted_notes(tmp_path):
    plain = write(tmp_path, name='p.xml')
    arr = write(tmp_path, notes=[(3, 0, 3, ''), (4, 0, 4, ''), (7, 0, 3, 'mute="1"'), (8, 0, 4, '')], name='b.xml')
    assert LG._approaches(arr, plain) == [3]


def test_fills_runs_within_a_bar_and_muted_notes(tmp_path):
    plain = write(tmp_path, name='p.xml')
    # muted note inside a run of sounded ones: runs of 2 + 1 -> no fill
    arr = write(tmp_path, notes=[(0, 0, 1, ''), (0.25, 0, 2, ''), (0.5, 0, 3, 'mute="1"'), (0.75, 0, 4, '')],
                name='a.xml')
    assert LG._fills(arr, plain) == []
    # a muted note does not start a run
    arr = write(tmp_path, notes=[(0, 0, 1, 'mute="1"'), (0.25, 0, 2, ''), (0.5, 0, 3, '')], name='b.xml')
    assert LG._fills(arr, plain) == []
    # a note of the next bar starts a new run
    arr = write(tmp_path, notes=[(3.5, 0, 1, ''), (4, 0, 2, ''), (4.25, 0, 3, ''), (4.5, 0, 4, '')], name='c.xml')
    assert LG._fills(arr, plain) == [4]
    arr = write(tmp_path, notes=[(0, 0, 1, ''), (0.25, 0, 2, ''), (0.5, 0, 3, '')], name='d.xml')
    assert LG._fills(arr, plain) == [0]
