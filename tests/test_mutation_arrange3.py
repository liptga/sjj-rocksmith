"""Pinned edges of the lead-sheet bass notes, the double-stop cost and the melody stops (mutation step 155)."""
from fractions import Fraction as Fr

from sjjrs import arrange as AR
from test_mutation_arrange2 import ChordSong, Ch


class LeadSong(ChordSong):
    is_lead_sheet = True

    def __init__(self, chords, rh=(), **kw):
        super().__init__(chords, **kw)
        self.rh_events = list(rh)


class PlainSong(LeadSong):
    is_lead_sheet = False


class Ev:
    def __init__(self, s, e, *pitches):
        self.start, self.end, self.pitches = Fr(s), Fr(e), tuple(pitches)


def pitches(notes):
    return [n[2] for n in notes]


def test_fold_keeps_the_limits_themselves():
    assert AR._fold(28, 28, 60) == 28
    assert AR._fold(60, 28, 60) == 60
    assert AR._fold(27, 28, 60) == 39
    assert AR._fold(61, 28, 60) == 49


def test_chord_bass_notes_take_the_fifth_only_when_it_is_a_chord_tone():
    song = LeadSong([Ch(0, 7)], bars=1)          # G: the fifth D is a chord tone (fifth of 7 is 2, not 1)
    assert pitches(AR.chord_bass_notes(song, 0)) == [43, 55, 50]
    assert pitches(AR.chord_bass_notes(LeadSong([Ch(0, 7, 'sus4')], bars=1), 0))[:2] == [43, 55]


def test_bass_notes_pass_the_shift_on_for_a_lead_sheet():
    song = LeadSong([Ch(0, 0)], bars=1)
    assert pitches(AR.bass_notes(song, 0)) == [36, 48, 43]
    assert pitches(AR.bass_notes(song)) == [48, 60, 55]


def test_folded_count_and_bass_stops_use_the_shift_of_a_lead_sheet():
    song = LeadSong([Ch(0, 0)], bars=1)
    assert AR.folded_count(song, -12, False) == 0        # E2-D#3 shifted down lands on E1-D#2
    assert AR.folded_count(song, 0, False, 4) == 0       # A1-G#2 as written: 36 fits under the 47 of 4 frets
    stops = AR._bass_stops(song, 0)
    assert [(float(s), float(e), p) for s, e, p in stops] == [(0.0, 4.0, [36, 43, 48])]
    assert AR._bass_stops(song)[0][2] == [48, 55, 60]


def test_double_stop_span_and_open_strings():
    t = AR.bass_open()
    assert AR.double_stop_shape([28, 37], t, 17) == ((4, 0), (3, 4))       # an open string does not count in the span
    assert AR.double_stop_shape([29, 48], t, 17) is None                   # frets 1 and 5 are four apart
    assert AR.double_stop_shape([29, 37], t, 17) == ((4, 1), (3, 4))       # three apart is still a hand position


def test_double_stop_cost_terms():
    t = AR.bass_open()
    assert AR.double_stop_shape([40, 49], [35, 28, 26], 17) == ((2, 12), (1, 14))              # string span is a cost
    assert AR.double_stop_shape([31, 54], [36, 34, 31], 20) == ((3, 0), (2, 20))               # 0.15 per fret, span +
    assert AR.double_stop_shape([33, 45], [40, 37, 33], 17) == ((3, 0), (1, 5))                # no penalty at fret 5
    assert AR.double_stop_shape([29, 48], [44, 41, 24], 17) == ((3, 5), (2, 7))                # fret 7 is not high yet
    assert AR.double_stop_shape([56, 65], [57, 55, 45], 17) == ((3, 11), (2, 10))              # fret 8 is high
    assert AR.double_stop_shape([39, 51], [44, 42, 41, 29], 20) == ((4, 10), (1, 7))           # low frets cost nothing extra
    assert AR.double_stop_shape([30, 58], [51, 50, 50, 50, 50, 50, 30], 17) == ((7, 0), (6, 8))   # the penalty is 1.5
    assert AR.double_stop_shape([45], [40, 40], 17) == ((1, 5),)                                # a tie keeps the first
    assert AR.double_stop_shape([38, 45], t, 17) == ((2, 0), (1, 2))


def test_wants_drop_d_passes_max_fret_to_both_counts():
    low = [Ev(0, 1, 38), Ev(1, 2, 38)]
    assert AR.wants_drop_d(type('S', (), {'lh_events': low + [Ev(2, 3, 72)], 'rh_events': [], 'chords': [],
                                         'is_lead_sheet': False}), 5)       # the 72 folds in both tunings
    assert not AR.wants_drop_d(type('S', (), {'lh_events': low, 'rh_events': [], 'chords': [],
                                             'is_lead_sheet': False}), -20)  # nothing fits any more


def test_melody_stops_chord_regions_and_conditions():
    two = [Ch(0, 0), Ch(4, 0, '7')]
    song = LeadSong(two, [Ev(0, 1, 60), Ev(4, 5, 60)])
    got = [(float(a), float(b), p) for a, b, p in AR._melody_stops(song, True)]
    assert got == [(0.0, 1.0, [48, 60]), (4.0, 5.0, [48, 60])]               # the chords are not merged to triads
    got = [p for _, _, p in AR._melody_stops(song, False)]
    assert got == [[60], [60]]                                               # no chords, no double stops
    far = LeadSong([Ch(0, 0)], [Ev(9, 10, 60)])
    assert [p for _, _, p in AR._melody_stops(far, True)] == [[60]]          # a note after the last chord stays alone
    plain = PlainSong([Ch(0, 0)], [Ev(0, 1, 55, 67)])
    assert [p for _, _, p in AR._melody_stops(plain, True)] == [[55, 67]]    # a four-part song takes its right hand


# --- build_bass / build_walk / bass_parts (mutation step 156)

def test_bass_walk_variant_passes_the_fret_limit_on():
    song = ChordSong([Ch(0, 3), Ch(4, 8)], bars=2)
    part = AR.build_bass(song, 5, 'bass_walk')
    assert part.info['highest_fret'] == 4                              # 6 with the default limit of 17
    assert [(n.string, n.fret) for n in part.notes] == [(n.string, n.fret) for n in AR.build_walk(song, 5).notes]


def test_lead_sheet_bass_variants_use_the_shift_of_the_variant():
    song = LeadSong([Ch(0, 0)], bars=1)
    chords = AR.build_bass(song, 17, 'bass_chords')                    # shift 0: the C triad A1.. as written
    assert chords.info['folded'] == 0
    assert chords.templates[0].frets == (-1, 3, 5, 5, -1, -1)
    high = AR.build_bass(song, 17, 'bass_high')
    assert [(n.midi, n.string, n.fret) for n in high.notes] == [(36, 1, 3)]
    assert high.info['folded'] == 0


def test_double_stops_drop_the_highest_note_first_and_the_melody_chord_the_lowest():
    song = PlainSong([], bars=1)
    song.lh_events = [Ev(0, 4, 28, 35, 52)]                            # no triple shape; the lower pair fits
    part = AR.build_bass(song, 17, 'bass_chords')
    assert part.notes == []
    assert part.templates[0].frets == (0, 2, -1, -1, -1, -1)
    song = PlainSong([], bars=1)
    song.rh_events = [Ev(0, 1, 29, 36, 48)]                            # melody 48: the upper pair fits, the lowest goes
    part = AR.build_bass(song, 17, 'bass_melody_chords')
    assert part.notes == []
    assert part.templates[0].frets == (-1, 3, -1, 5, -1, -1)


def test_melody_pair_without_shape_falls_back_to_the_melody_note():
    song = PlainSong([], bars=1)
    song.rh_events = [Ev(0, 1, 29, 36, 48), Ev(1, 2, 29, 48)]          # [29, 48] has no hand position
    part = AR.build_bass(song, 17, 'bass_melody_chords')
    assert part.info['chords'] == 1
    assert [(float(n.start), n.midi, n.string, n.fret) for n in part.notes] == [(1.0, 48, 3, 5)]


def test_chords_get_templates_strums_and_regions():
    song = PlainSong([], bars=1)
    song.lh_events = [Ev(0, 2, 28, 35), Ev(2, 4, 29, 36)]
    part = AR.build_bass(song, 17, 'bass_chords')
    assert [(t.name, t.frets, t.fingers) for t in part.templates] == [
        ('', (0, 2, -1, -1, -1, -1), (-1,) * 6), ('', (1, 3, -1, -1, -1, -1), (-1,) * 6)]
    assert [(float(s.start), float(s.end), s.chord, s.region) for s in part.strums] == [(0, 2, 0, 0), (2, 4, 1, 1)]
    assert [(float(s), float(e), c) for s, e, c in part.regions] == [(0, 2, 0), (2, 4, 1)]


def test_a_note_on_the_highest_fret_is_not_folded():
    song = PlainSong([], bars=1)
    song.lh_events = [Ev(0, 4, 60)]
    part = AR.build_bass(song, 17, 'bass_high')
    assert part.info['folded'] == 0
    assert [n.midi for n in part.notes] == [60]


def test_bass_parts_default_fret_limit_is_17():
    song = PlainSong([], bars=1)
    song.lh_events = [Ev(0, 4, 61)]
    assert AR.bass_parts(song)['bass_high'].info['folded'] == 1        # fret 18 does not exist; with 18 it would stay
