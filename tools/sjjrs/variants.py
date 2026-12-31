"""The variant registry: one entry per arrangement variant the pipeline can build.

A variant is one way of turning a song into a Rocksmith instrument part; its key is also the arrangement file name
(NNN_<key>.xml). Each entry says which instrument it is, how it is built, an English description (the info text of
the package popup), its intro-text line per edition (H, E, X; shown as lyrics in the silent intro of a package), its
default tone (a key of the tone catalogue of packages_default.json: the instrument's DEFAULT_TONES entry unless the
variant names its own, e.g. guitar_acoustic for rhythm_simple) and when a song can have it. A new variant is a new entry with its own builder; it never changes the build of an existing one.

The bass variants are built together by arrange.bass_parts, which also drops a built bass that is not worth playing
(e.g. drop D saving too few notes) and gives each its slot; `bass` holds the builder parameters of arrange.build_bass.
The guitar bass-line copies (rhythm_bassline ...) are built by arrange.build_bassline from a bass variant and exist
exactly when that variant is kept: their builder returns None otherwise and the pipeline leaves them out.
This module is data only; the builders import arrange when they run, so arrange can derive its tables from here.
"""
from dataclasses import dataclass, field
from typing import Optional

INSTRUMENTS = ('lead', 'rhythm', 'bass')
ARRANGEMENT_NAMES = {'lead': 'Lead', 'rhythm': 'Rhythm', 'bass': 'Bass'}    # Rocksmith's arrangement / path name
DEFAULT_TONES = {'lead': 'lead_clean', 'rhythm': 'rhythm_clean', 'bass': 'bass_default'}


def _always(_song):
    return True


@dataclass(frozen=True)
class Variant:
    key: str
    instrument: str                    # lead, rhythm or bass
    build: object                      # song -> Part (or None: the song cannot have it after all, e.g. a guitar copy
                                       # of a bass variant that is not kept; the pipeline leaves it out)
    description: str                   # English, for the package popup and the editor
    intro: dict                        # {edition: the intro-text line of this arrangement}
    xml_slot: str = 'main'             # (represent, bonusArr) of the XML: arrange.SLOT_FLAGS key; None = the part's info['slot']
    bass: Optional[tuple] = None                 # arrange.build_bass parameters (octave shift, drop D, double stops, melody)
    available: object = field(default=_always)   # song -> bool: can this song have the variant at all
    sections: bool = False             # split the verses into chorus / bridge / ... sections (sjjrs.sections); every
                                       # new variant sets it, the existing ones keep one section per plan segment
    default_tone: Optional[str] = None           # its own catalogue tone; None = the instrument's DEFAULT_TONES entry

    @property
    def tone(self):
        """The default tone of the variant (a package may override it)."""
        return self.default_tone or DEFAULT_TONES[self.instrument]


def _lead(song):
    from sjjrs import arrange
    return arrange.build_lead(song)


def _lead_expr(song):
    from sjjrs import arrange
    return arrange.build_lead_expr(song)


def _rhythm(song):
    from sjjrs import arrange
    return arrange.build_rhythm(song, False)


def _rhythm_simple(song):
    from sjjrs import arrange
    return arrange.build_rhythm(song, True)


def _rhythm_power(song):
    from sjjrs import arrange
    return arrange.build_rhythm_power(song)


def _rhythm_chug(song):
    from sjjrs import arrange
    return arrange.build_rhythm_chug(song)


def _rhythm_finger(song):
    from sjjrs import arrange
    return arrange.build_rhythm_finger(song)


def _rhythm_arp(song):
    from sjjrs import arrange
    return arrange.build_rhythm_arp(song)


def _rhythm_arp_expr(song):
    from sjjrs import arrange
    return arrange.build_rhythm_arp_expr(song)


def _rhythm_travis(song):
    from sjjrs import arrange
    return arrange.build_rhythm_travis(song)


def _rhythm_roll(song):
    from sjjrs import arrange
    return arrange.build_rhythm_roll(song)


def _rhythm_pattern(song):
    from sjjrs import arrange
    return arrange.build_rhythm_pattern(song)


def _rhythm_bossa(song):
    from sjjrs import arrange
    return arrange.build_rhythm_bossa(song)


def _rhythm_bossa_expr(song):
    from sjjrs import arrange
    return arrange.build_rhythm_bossa_expr(song)


def _rhythm_full(song):
    from sjjrs import arrange
    return arrange.build_rhythm_full(song)


def _rhythm_boomchick(song):
    from sjjrs import arrange
    return arrange.build_rhythm_boomchick(song)


def _rhythm_carter(song):
    from sjjrs import arrange
    return arrange.build_rhythm_carter(song)


def _rhythm_triads(song):
    from sjjrs import arrange
    return arrange.build_rhythm_triads(song)


def _rhythm_harmonics(song):
    from sjjrs import arrange
    return arrange.build_rhythm_harmonics(song)


def _rhythm_walk_comp(song):
    from sjjrs import arrange
    return arrange.build_rhythm_walk_comp(song)


def _rhythm_ska(song):
    from sjjrs import arrange
    return arrange.build_rhythm_ska(song)


def _rhythm_funk(song):
    from sjjrs import arrange
    return arrange.build_rhythm_funk(song)


def _rhythm_voices(song):
    from sjjrs import arrange
    return arrange.build_rhythm_voices(song)


def _rhythm_voices_simple(song):
    from sjjrs import arrange
    return arrange.build_rhythm_voices_simple(song)


def _rhythm_voices_bass(song):
    from sjjrs import arrange
    return arrange.build_rhythm_voices_bass(song)


def _bassline_builder(source, key):
    def build(song):
        from sjjrs import arrange
        return arrange.build_bassline(song, source, key)
    return build


def _lead_melody_chords(song):
    from sjjrs import arrange
    return arrange.build_lead_melody_chords(song)


def _lead_harmony(song):
    from sjjrs import arrange
    return arrange.build_lead_harmony(song)


def _lead_ska(song):
    from sjjrs import arrange
    return arrange.build_lead_ska(song)


def _lead_chord_melody(song):
    from sjjrs import arrange
    return arrange.build_lead_chord_melody(song)


def _lead_descant(song):
    from sjjrs import arrange
    return arrange.build_lead_descant(song)


def _lead_tremolo(song):
    from sjjrs import arrange
    return arrange.build_lead_tremolo(song)


def _lead_fills(song):
    from sjjrs import arrange
    return arrange.build_lead_fills(song)


def _bass_builder(key):
    def build(song):
        from sjjrs import arrange
        return arrange.build_bass(song, variant=key)
    return build


def _has_stem(song):
    """bass_stem: the song has the recording's bass stem values (song.stem_grid, set by sjj_rs from tools/bass_stem.py)."""
    return bool(getattr(song, 'stem_grid', None))


def _bass(key, params, description, h, e, x, sections=False, available=_always, tone=None):
    return Variant(key, 'bass', _bass_builder(key), description, {'H': h, 'E': e, 'X': x}, xml_slot=None, bass=params,
                   sections=sections, available=available, default_tone=tone)


def _bassline(key, source, description, h, e, x, tone=None, available=_always, instrument='rhythm'):
    return Variant(key, instrument, _bassline_builder(source, key), description, {'H': h, 'E': e, 'X': x},
                   sections=True, available=available, default_tone=tone)


# The arrangement lines of the intro: the bonus variants' lines start with "Bonus rhythm" / "Bonus bass" (English in
# every edition, Rocksmith's own "Bonus Arrangement" wording); arrange.intro_lines replaces every line's prefix with
# the instrument word and the place in the package ("Basszus:", "Basszus2:").
_ENTRIES = (
    Variant('lead', 'lead', _lead, 'the top voice of the right hand (the melody), played as single notes.',
            {'H': 'Lead: dallam', 'E': 'Lead: melody', 'X': 'Lead: Melodie'}),
    Variant('lead_expr', 'lead', _lead_expr,
            'the melody with hammer-ons and pull-offs on the slurred notes and on the notes sung to one syllable, '
            'slides, fall-offs at section ends, a few long notes rung as natural harmonics (at most one per line), '
            'fingered one finger per fret. Example songs: slides 132, 137, 60; '
            'fall-offs 60, 141, 27.',
            {'H': 'Lead: dallam, díszített', 'E': 'Lead: melody, expressive', 'X': 'Lead: Melodie, ausdrucksvoll'}, sections=True,
            default_tone='lead_warm'),
    # guitar copies of the bass melody variants (arrange.on_guitar): the melody an octave lower than the lead, fretted on
    # all six strings in the lowest position; fingered as a guitar (rsxml uses Simandl only on the bass path)
    _bassline('lead_low', 'bass_melody',
              'the melody solo of the Bass arrangement on the guitar, an octave below the lead, fretted on all six '
              'strings in the lowest position.',
              'Lead: dallam mélyen', 'Lead: melody, low', 'Lead: Melodie, tief', tone='lead_jazz', instrument='lead'),
    _bassline('lead_low_expr', 'bass_melody_expr',
              'the low melody with hammer-ons, pull-offs and slides on the slurred notes and on the notes sung to one '
              'syllable, the natural harmonics of the bass melody where the guitar has one within reach (else '
              'plain notes), fingered one finger per fret. Example songs: slides 132, 119, 136.',
              'Lead: dallam mélyen, díszített', 'Lead: melody low, expressive', 'Lead: Melodie tief, ausdrucksvoll',
              tone='lead_warm', instrument='lead'),
    _bassline('lead_melody_chords_low', 'bass_melody_chords',
              'the low melody with the fifth or octave the right hand plays under it added as a double stop.',
              'Lead: dallam mélyen, kvint, oktáv', 'Lead: melody low, fifths, octaves',
              'Lead: Melodie tief, Quinte, Oktave', tone='lead_drive', instrument='lead'),
    Variant('lead_melody_chords', 'lead', _lead_melody_chords,
            'the melody at the lead octave with the fifth or octave the right hand plays under it added as a '
            'double stop (on a lead sheet the chord root, once per chord).',
            {'H': 'Lead: dallam, kvint, oktáv', 'E': 'Lead: melody, fifths, octaves',
             'X': 'Lead: Melodie, Quinte, Oktave'}, sections=True, default_tone='lead_drive'),
    Variant('lead_harmony', 'lead', _lead_harmony,
            'the melody with the diatonic third below it as a double stop on the next lower string (country thirds); '
            'the sixth below with one string skipped where the third cannot be fingered, short notes single.',
            {'H': 'Lead: dallam tercekkel', 'E': 'Lead: melody in thirds', 'X': 'Lead: Melodie in Terzen'},
            sections=True, default_tone='lead_twang'),
    Variant('lead_ska', 'lead', _lead_ska,
            'the melody in thirds and sixths of the thirds lead, played like a ska horn section: notes and double '
            'stops shorter than two beats cut short (staccato), a line\'s last note, a fermata and the long notes '
            'held.',
            {'H': 'Lead: dallam tercekkel, staccato', 'E': 'Lead: melody in thirds, staccato',
             'X': 'Lead: Melodie in Terzen, staccato'}, sections=True, default_tone='lead_twang'),
    Variant('lead_chord_melody', 'lead', _lead_chord_melody,
            'chord melody: the melody on top with two or three tones of the printed chord under every melody note that '
            'starts a beat or a chord, on the next lower strings (a dyad where no such shape fits); notes off the beat '
            'single, the melody an octave lower when most of it would lie above the 12th fret.',
            {'H': 'Lead: akkord-dallam', 'E': 'Lead: chord melody', 'X': 'Lead: Akkordmelodie'},
            sections=True, default_tone='lead_jazz'),
    Variant('lead_descant', 'lead', _lead_descant,
            'a descant: a generated second voice a third to a tenth above the melody, chord tones on the chord changes '
            'and the strong beats, at most one note per beat and mostly held, moving against the melody (no parallel '
            'fifths or octaves); on every song, four-part ones too.',
            {'H': 'Lead: felső szólam', 'E': 'Lead: descant', 'X': 'Lead: Oberstimme'},
            sections=True, default_tone='lead_clean'),
    Variant('lead_tremolo', 'lead', _lead_tremolo,
            'the melody (mandolin style) with tremolo picking on its long notes: every note of two beats or more, a '
            'dotted quarter or more in 6/8, and every note under a fermata; the shorter notes plain.',
            {'H': 'Lead: dallam tremolóval', 'E': 'Lead: tremolo melody', 'X': 'Lead: Melodie mit Tremolo'},
            sections=True, default_tone='lead_tremolo'),
    Variant('lead_fills', 'lead', _lead_fills,
            'the melody with short fills (call and response): where a line ends on a long note, a lick of the major '
            'pentatonic leads into the next line, at most one fill in two lines and one before every section change '
            'where it fits; where that gives fewer than one fill in four lines, more after a phrase end or into the '
            'next verse; the fills spread over the song, each in another rhythm (even or dotted eighths, a sixteenth '
            'pair, after a rest, an anticipation, triplets when slow, groups of three in 6/8), the longest at a '
            'section change, the shorter ones at a line end, rising after a falling line and falling after a rising '
            'one, about one in three echoing the last sung notes, chord tones on the beats (over the dominant the '
            'leading tone may pass into the tonic), the lick notes partly hammer-ons and pull-offs; most fills with one '
            'country / gospel guitar idiom in turn: a blue note (the minor third hammered or slid into the major '
            'third), a bend, a slide, or thirds / sixths as double stops; vibrato on a held last note.',
            {'H': 'Lead: dallam kitöltésekkel', 'E': 'Lead: melody with fills', 'X': 'Lead: Melodie mit Fills'},
            sections=True, default_tone='lead_blues'),
    Variant('rhythm', 'rhythm', _rhythm,
            'the chord symbols as printed (slash chords, sevenths, sus, add9, ...), strummed once on every beat.',
            {'H': 'Ritmus: írott akkordok', 'E': 'Rhythm: printed chords', 'X': 'Rhythmus: notierte Akkorde'}),
    Variant('rhythm_simple', 'rhythm', _rhythm_simple,
            'plain major/minor triads with short chord changes merged, using the capo that makes them easiest to play.',
            {'H': 'Bonus rhythm: egyszerű akkordok', 'E': 'Bonus rhythm: simple chords',
             'X': 'Bonus rhythm: einfache Akkorde'}, xml_slot='bonus', default_tone='guitar_acoustic'),
    Variant('rhythm_power', 'rhythm', _rhythm_power,
            'power chords (root, fifth, octave) built on the root of each printed chord, one strum per beat.',
            {'H': 'Ritmus: power chord', 'E': 'Rhythm: power chords', 'X': 'Rhythmus: Powerchords'}, default_tone='rhythm_crunch'),
    Variant('rhythm_chug', 'rhythm', _rhythm_chug,
            'the power chords of the power-chord part strummed palm-muted in eighths (rock); the first strum of every '
            'chord and of every bar rings open and accented.',
            {'H': 'Ritmus: tompított power chord', 'E': 'Rhythm: palm-muted power chords',
             'X': 'Rhythmus: gedämpfte Powerchords'}, sections=True, default_tone='rhythm_crunch'),
    Variant('rhythm_finger', 'rhythm', _rhythm_finger,
            "the printed chords picked fingerstyle as an arpeggio (bass string first, then the upper strings), with "
            "the rhythm part's own best capo.",
            {'H': 'Bonus rhythm: fingerstyle', 'E': 'Bonus rhythm: fingerstyle', 'X': 'Bonus rhythm: Fingerstyle'},
            xml_slot='bonus', default_tone='guitar_fingerpick'),
    Variant('rhythm_arp', 'rhythm', _rhythm_arp,
            "the fingerstyle part (bass string first, then the upper strings) shown as arpeggio hand shapes, with the "
            "shape's finger on every plucked note.",
            {'H': 'Ritmus: fingerstyle, fogásokkal', 'E': 'Rhythm: fingerstyle, chord shapes',
             'X': 'Rhythmus: Fingerstyle, Griffbilder'}, sections=True,
            default_tone='guitar_fingerpick'),
    Variant('rhythm_arp_expr', 'rhythm', _rhythm_arp_expr,
            "the arpeggio part with fingerstyle ornaments, each on one string: a hammer-on from the scale tone below into "
            "a treble note early in a chord or bar (the sus resolution), a pull-off to the scale tone below on a chord's "
            "last treble note, a slide into the bass note at a chord change, a vibrato on a section's last long note, "
            "and now and then an open string closing a section or a long chord rung as its 12th-fret harmonic; "
            "at most one ornament per bar, never in two bars in a row.",
            {'H': 'Ritmus: fingerstyle, fogásokkal, díszített', 'E': 'Rhythm: fingerstyle, chord shapes, expressive',
             'X': 'Rhythmus: Fingerstyle, Griffbilder, ausdrucksvoll'}, sections=True,
            default_tone='guitar_fingerpick'),
    Variant('rhythm_travis', 'rhythm', _rhythm_travis,
            "the printed chords in Travis picking with the fingerstyle part's shapes and capo: the thumb alternates the "
            "shape's bass string (beats 1 and 3) and the alternate bass (the fifth or the root on a neighbouring string; "
            "beats 2 and 4), the fingers pick the two top strings on the off-beats, beat 1 is a pinch with the top string.",
            {'H': 'Ritmus: Travis-pengetés', 'E': 'Rhythm: Travis picking', 'X': 'Rhythmus: Travis-Picking'},
            sections=True, default_tone='guitar_fingerpick'),
    Variant('rhythm_roll', 'rhythm', _rhythm_roll,
            "the printed chords in banjo rolls with the fingerstyle part's shapes and capo: eighths over three strings of "
            'the shape (the thumb on the bass string, two fingers on the top strings), the forward roll in the 3-3-2 '
            "grouping of a 4/4 bar (3/4: T i m T i m), the backward roll in the last bar of a chord held two bars or more.",
            {'H': 'Ritmus: bendzsó-roll', 'E': 'Rhythm: banjo rolls', 'X': 'Rhythmus: Banjo-Rolls'},
            sections=True, default_tone='guitar_12string'),
    # the intro line is followed by the song's own pattern (part info 'intro', e.g. "Rhythm: strumming D-DU-UDU")
    Variant('rhythm_pattern', 'rhythm', _rhythm_pattern,
            'the printed chords strummed in a pattern per meter (4/4: D - D U - U D U, 3/4: D - D U D U, 6/8: D - U D - U; '
            'printed rhythm slashes win), the up strums on the upper strings only, beat 1 accented.',
            {'H': 'Ritmus: pengetés', 'E': 'Rhythm: strumming', 'X': 'Rhythmus: Schlagmuster'}, sections=True,
            default_tone='guitar_acoustic'),
    Variant('rhythm_bossa', 'rhythm', _rhythm_bossa,
            "bossa nova comping of the printed chords in the full shapes: the thumb picks the shape's bass string on "
            'beat 1 and the alternate bass on beat 3, the fingers play short chords on the top strings on the '
            'syncopation of a two-bar figure (1, 2 and, 4 | 1 and, 3), restarted at every chord change; 3/4 as a jazz '
            'waltz (bass on 1, chords on 2 and the "and" of 3).',
            {'H': 'Ritmus: bossa nova', 'E': 'Rhythm: bossa nova', 'X': 'Rhythmus: Bossa nova'}, sections=True,
            default_tone='lead_jazz'),
    Variant('rhythm_bossa_expr', 'rhythm', _rhythm_bossa_expr,
            'the bossa nova comping of the printed chords with, now and then before a chord change, a chromatic approach '
            "chord: the next chord's top strings a fret above (or below), sliding into the next chord on its downbeat, "
            'and here and there a gentle colour tone (a 6th, 9th or major 7th) that never rubs against the melody.',
            {'H': 'Ritmus: bossa nova, díszített', 'E': 'Rhythm: bossa nova, expressive',
             'X': 'Rhythmus: Bossa nova, ausdrucksvoll'}, sections=True, default_tone='lead_jazz'),
    Variant('rhythm_full', 'rhythm', _rhythm_full,
            'the printed chords in the full shapes of the chord books (neighbouring strings only, the bass note lowest, the '
            'whole triad), keeping fingers in place between chords, strummed once on every beat.',
            {'H': 'Ritmus: teljes akkordok', 'E': 'Rhythm: full chords', 'X': 'Rhythmus: volle Akkorde'}, sections=True,
            default_tone='guitar_acoustic'),
    Variant('rhythm_boomchick', 'rhythm', _rhythm_boomchick,
            'a boom-chick accompaniment of the printed chords: the bass note of the shape picked on beat 1, the fifth on '
            'beat 3 (3/4: only the bass note on beat 1), the upper strings strummed on the other beats.',
            {'H': 'Ritmus: váltakozó basszus', 'E': 'Rhythm: boom-chick', 'X': 'Rhythmus: Wechselbass'}, sections=True),
    Variant('rhythm_carter', 'rhythm', _rhythm_carter,
            'the boom-chick in Carter style: before about one chord change in three, and before every change into a '
            'section, the strums of the last beat or two give way to a scale run in eighths on the low strings that '
            "lands on the new chord's bass note on the downbeat (the old and new bass notes at most a fifth apart).",
            {'H': 'Ritmus: basszusfutam és pengetés', 'E': 'Rhythm: bass runs and strums',
             'X': 'Rhythmus: Basslauf und Anschlag'}, sections=True, default_tone='guitar_acoustic'),
    Variant('rhythm_triads', 'rhythm', _rhythm_triads,
            'the three tones of every printed chord on the top three strings (G-B-E), each chord in the inversion nearest '
            'to the previous one (common tones held, the others moving by step), strummed once on every beat.',
            {'H': 'Ritmus: hármashangzatok', 'E': 'Rhythm: triads', 'X': 'Rhythmus: Dreiklänge'}, sections=True,
            default_tone='guitar_chorus'),
    Variant('rhythm_harmonics', 'rhythm', _rhythm_harmonics,
            'natural harmonics of the printed chords (no capo): two or three harmonics at one fret (12, 7, 5, 4 or 9) on '
            'neighbouring strings that sound only tones of the chord, the root among them where possible, struck '
            'together at every chord change and held (again on every second bar of a long chord); a single harmonic '
            'of a chord tone where no such set exists.',
            {'H': 'Ritmus: flageolett', 'E': 'Rhythm: harmonics', 'X': 'Rhythmus: Flageolett'}, sections=True,
            default_tone='guitar_chorus'),
    Variant('rhythm_voices', 'rhythm', _rhythm_voices,
            'the alto and tenor voices of the score, as written: every note of the two inner voices, played as two-note '
            'shapes (one note where only one voice sounds); on a lead sheet the inner voices are generated from the '
            'melody and the chords.',
            {'H': 'Ritmus: alt és tenor szólam', 'E': 'Rhythm: alto and tenor voices', 'X': 'Rhythmus: Alt- und Tenorstimme'},
            sections=True, default_tone='guitar_fingerpick'),
    Variant('rhythm_voices_simple', 'rhythm', _rhythm_voices_simple,
            'the alto and tenor voices of the score, simplified: one two-note shape per beat, held; it changes only on a '
            'beat or at a chord change, the notes in between are left out; on a lead sheet the inner voices are generated '
            'from the melody and the chords.',
            {'H': 'Ritmus: alt és tenor, egyszerűen', 'E': 'Rhythm: alto and tenor, simple',
             'X': 'Rhythmus: Alt und Tenor, einfach'},
            sections=True, default_tone='guitar_acoustic'),
    Variant('rhythm_voices_bass', 'rhythm', _rhythm_voices_bass,
            'the alto, tenor and bass voices of the score as written: the bass on the low strings, the two inner voices '
            'above it; where the three notes cannot be held by one hand the bass moves up an octave or is left out; on a '
            'lead sheet the inner voices are generated from the melody and the chords, the bass is the hymn bass.',
            {'H': 'Ritmus: alt, tenor és basszus', 'E': 'Rhythm: alto, tenor and bass',
             'X': 'Rhythmus: Alt, Tenor und Bass'},
            sections=True, default_tone='lead_jazz'),
    # guitar copies of bass variants (arrange.on_guitar): the notes an octave higher, fretted anew on all six strings;
    # the copy exists exactly when its source is kept (its builder returns None otherwise)
    _bassline('rhythm_bassline', 'bass',
              'the Bass arrangement on the guitar: the lowest left-hand voice, sounding an octave higher than on the '
              'bass, fretted on all six strings in the lowest position.',
              'Ritmus: basszusvonal', 'Rhythm: bass line', 'Rhythmus: Basslinie'),
    _bassline('rhythm_bassline_expr', 'bass_expr',
              'the expressive bass line on the guitar, an octave higher than on the bass, with '
              'its hammer-ons, pull-offs, slides and fall-offs at the ends of sections, fingered one finger per fret.',
              'Ritmus: basszusvonal, díszített', 'Rhythm: bass line, expressive', 'Rhythmus: Basslinie, ausdrucksvoll',
              tone='rhythm_clean'),
    _bassline('rhythm_bassline_dropd', 'bass_dropd',
              'the drop D bass line on the guitar: as the bass line, with the low string tuned down a whole tone to D '
              '(only where drop D saves enough notes).',
              'Ritmus: basszusvonal, drop D', 'Rhythm: bass line, drop D', 'Rhythmus: Basslinie, Drop D'),
    _bassline('rhythm_bassline_chords', 'bass_chords_low',
              'the low-octave bass line on the guitar with the fifth or octave of each note added as a double stop.',
              'Ritmus: basszusvonal, kvint, oktáv', 'Rhythm: bass line, fifths, octaves',
              'Rhythmus: Basslinie, Quinte, Oktave', tone='rhythm_crunch'),
    _bassline('rhythm_walk', 'bass_walk',
              'the walking bass line built from the printed chords (root, fifth, approach note) on the guitar, an octave '
              'above the bass.',
              'Ritmus: sétáló basszus', 'Rhythm: walking bass line', 'Rhythmus: Laufbass', tone='lead_jazz'),
    _bassline('rhythm_walk_expr', 'bass_walk_expr',
              'the expressive walking bass line on the guitar, an octave above the bass: its eighth-note and triplet '
              'runs, approach slides, hammer-ons, pull-offs and fall-offs are kept wherever the guitar fretting keeps '
              'the pair on one string.',
              'Ritmus: sétáló basszus, díszített', 'Rhythm: walking bass line, expressive',
              'Rhythmus: Laufbass, ausdrucksvoll', tone='lead_jazz'),
    Variant('rhythm_walk_comp', 'rhythm', _rhythm_walk_comp,
            'the walking bass line (root, fifth, approach note) an octave above the bass on the E, A, D and G strings on '
            'beats 1 and 3 (beat 1 in other meters), with a short stab of the printed chord on the other beats: its '
            'three tones on the G, B and E strings in the inversion nearest to the previous one, chosen within five '
            'frets of the bass note, so the hand stays in one position (two tones where no triad lies within reach).',
            {'H': 'Ritmus: sétáló basszus akkordokkal', 'E': 'Rhythm: walking bass with chords',
             'X': 'Rhythmus: Laufbass mit Akkorden'}, sections=True, default_tone='lead_jazz'),
    Variant('rhythm_ska', 'rhythm', _rhythm_ska,
            'the ska skank: the triad of every printed chord on the G, B and E strings in the inversion nearest to the '
            'previous one, struck upwards, short and choked, never on the beat: on every offbeat when the recording is '
            'fast, on the backbeat (beats 2 and 4) when it is slow.',
            {'H': 'Ritmus: ska', 'E': 'Rhythm: ska', 'X': 'Rhythmus: Ska'}, sections=True, default_tone='rhythm_clean'),
    Variant('rhythm_funk', 'rhythm', _rhythm_funk,
            'the funk chicken scratch: the printed chord as a small shape on the top strings (its four tones where a '
            'seventh is printed), in the inversion nearest to the previous one, played in sixteenths with the hand '
            'moving down and up all the time: short accented stabs on a few syncopated sixteenths, fret-hand-muted '
            'scratches on most of the others, busier in the second half of a section and in the chorus; eighths when '
            'the recording is too fast for sixteenths.',
            {'H': 'Ritmus: funk', 'E': 'Rhythm: funk', 'X': 'Rhythmus: Funk'}, sections=True,
            default_tone='rhythm_clean'),
    _bassline('rhythm_hymnbass', 'bass_hymn',
              'the hymn-style bass line made from the melody and the chords, on the guitar (an alternative to the printed bass on a four-part song).',
              'Ritmus: korálbasszus', 'Rhythm: hymn bass', 'Rhythmus: Choralbass'),
    _bassline('rhythm_stembass', 'bass_stem',
              "the rhythm of the recording's own bass on the guitar, on the pitches of the printed bass (the hymn bass where that lies too low; only where the "
              'bass track has been separated).',
              'Ritmus: a felvétel basszusa', "Rhythm: the recording's bass", 'Rhythmus: Bass der Aufnahme',
              available=_has_stem),
    # bass parameters: (octave shift, drop D, double stops, melody); the melody variants play the top voice of the right
    # hand as a solo, their shift (None) is the lowest octave in which the notes fit the instrument.
    _bass('bass', (-12, False, False, False),     # an octave lower, the usual bass sound; notes below the low E go up
          'the lowest left-hand voice, moved an octave down (the usual bass sound); a note below the low E is moved up '
          'an octave instead.',
          'Basszus: mély oktáv', 'Bass: low octave', 'Bass: tiefe Oktave'),
    _bass('bass_high', (0, False, False, False),  # as written; the rare note below the low E goes up an octave
          'the lowest left-hand voice exactly as written; only the rare note below the low E is moved up an octave.',
          'Bonus bass: írott oktáv', 'Bonus bass: written octave', 'Bonus bass: notierte Oktave'),
    _bass('bass_dropd', (-12, True, False, False),   # as 'bass', low string tuned to D
          'the same as Bass, but the low string is tuned down a whole tone to D, so fewer notes need to be moved up '
          'an octave.',
          'Bonus bass: mély oktáv, drop D', 'Bonus bass: low octave, drop D', 'Bonus bass: tiefe Oktave, Drop D'),
    _bass('bass_chords', (0, False, True, False),    # 'bass_high' plus fifths / octaves played together
          'the written-octave bass line (as in Bonus bass/written octave) with the fifth or octave of each note added '
          'as a double stop.',
          'Bonus bass: kvint, oktáv, írott', 'Bonus bass: fifths, octaves, written',
          'Bonus bass: Quinte, Oktave, notiert', tone='bass_pick'),
    _bass('bass_chords_low', (-12, False, True, False),   # 'bass' plus fifths / octaves played together
          'the low-octave bass line (as in Bass) with the fifth or octave of each note added as a double stop.',
          'Basszus: kvint, oktáv, mély', 'Bass: fifths, octaves, low', 'Bass: Quinte, Oktave, tief', tone='bass_pick'),
    _bass('bass_melody', (None, False, False, True),   # the melody as a bass solo, as low as it goes
          'the melody (top voice of the right hand) played as a solo on the bass, as low as it fits the instrument.',
          'Basszus: dallam szólóban', 'Bass: melody solo', 'Bass: Melodie solo', tone='bass_mellow'),
    _bass('bass_melody_chords', (None, False, True, True),  # the same with the fifths / octaves the right hand has below
          'the melody solo with the fifth or octave the right hand plays under it added as a double stop.',
          'Bonus bass: dallam, kvint, oktáv', 'Bonus bass: melody, fifths, octaves', 'Bonus bass: Melodie, Quinte, Oktave',
          tone='bass_pick'),
    _bass('bass_walk', (-12, False, False, False),   # a line made from the chords: root, fifth, approach note (build_walk)
          'a walking bass line built from the printed chords: root, fifth, then an approach note into the next chord.',
          'Basszus: kvint, vezetőhang', 'Bass: fifths, walking line', 'Bass: Quinte, Laufbass', tone='bass_vintage'),
    _bass('bass_walk_expr', (-12, False, False, False),   # the walking line with fills and techniques (build_walk_expr)
          'the walking bass with eighth-note and triplet runs into the next chord, the runs played as hammer-ons and '
          'pull-offs, now and then a slide up a half step into the new root (at most one every four bars) and a '
          'fall-off at the end of a section.',
          'Basszus: kvint, vezetőhang, díszített', 'Bass: fifths, walking line, expressive',
          'Bass: Quinte, Laufbass, ausdrucksvoll', sections=True, tone='bass_vintage'),
    _bass('bass_boomchick', (-12, False, False, False),   # root on beat 1, fifth on beat 3 (build_bass_boomchick)
          'a two-beat bass built from the printed chords: the root on beat 1 and the fifth on beat 3, nothing in between '
          '(3/4: only beat 1, root and fifth alternating bar by bar).',
          'Basszus: alaphang-kvint', 'Bass: two-beat', 'Bass: Wechselbass', sections=True,
          tone='bass_twobeat'),
    _bass('bass_eighths', (-12, False, False, False),   # the root in steady eighths (build_bass_eighths)
          'the rock bass basis built from the printed chords: the root of every chord (the bass note of a slash chord) in '
          'steady eighth notes, eight to a 4/4 bar and six to a 6/8 bar, low on the E and A strings.',
          'Basszus: alaphang nyolcadokban', 'Bass: root eighths', 'Bass: Grundton in Achteln', sections=True,
          tone='bass_pick'),
    _bass('bass_octaves', (-12, False, False, False),   # root and octave alternating in eighths (build_bass_octaves)
          'the octave bass (disco / pop) built from the printed chords: the root and its octave alternating in eighth '
          'notes, starting again on the root at every chord and bar; the octave two strings higher and two frets up.',
          'Basszus: oktávok', 'Bass: octaves', 'Bass: Oktaven', sections=True),
    _bass('bass_octaves_expr', (-12, False, False, False),   # the octave bass with fills (build_bass_octaves_expr)
          'the disco octave bass with fills: the root and octave eighths of the octave bass, now and then the octave '
          'doubled with a dead note, a half-step approach into some new roots, a short run from the octave down into '
          'the next line where the melody rests, a slide into the first root of a section, the last note falling off.',
          'Basszus: oktávok, díszített', 'Bass: octaves, expressive', 'Bass: Oktaven, ausdrucksvoll', sections=True),
    _bass('bass_slap', (-12, False, False, False),   # bass_octaves played slap and pop (build_bass_slap)
          'the octave bass played slap and pop: the root slapped with the thumb on the E or A string, its octave popped '
          'with a finger two strings higher and two frets up, in eighth notes starting again on the root at every chord '
          'and bar; everything within the 12th fret.',
          'Basszus: slap és pop', 'Bass: slap and pop', 'Bass: Slap und Pop', sections=True, tone='bass_round'),
    _bass('bass_slap_expr', (-12, False, False, False),   # the funk slap groove (build_bass_slap_expr)
          'the funk slap bass: a sixteenth-note groove of the slapped root, thumbed dead notes and the popped octave '
          'with rests in between, plainer in the first half of a section and busier in its second half and in the '
          'chorus; a half-step approach into some new roots, short slap-and-pop fills into the next line where the '
          'melody rests, now and then a hammer-on from the minor to the major third or a slide up into a new root, the '
          'last note falling off (on fast songs eighth notes with dead notes).',
          'Basszus: funk slap', 'Bass: funk slap', 'Bass: Funk-Slap', sections=True, tone='bass_round'),
    _bass('bass_bossa', (-12, False, False, False),   # root and fifth in the bossa nova figure (build_bass_bossa)
          'the bossa nova bass built from the printed chords: per 4/4 bar the root as a dotted quarter, the fifth below '
          'it on the next eighth and again as a dotted quarter, the root on the last eighth leading into the next bar '
          '(3/4: root, then the fifth on the "and" of 2); a chord change inside the bar starts the figure again.',
          'Basszus: bossa nova', 'Bass: bossa nova', 'Bass: Bossa nova', sections=True, tone='bass_mellow'),
    _bass('bass_bossa_expr', (-12, False, False, False),   # bass_bossa with chromatic approaches (build_bass_bossa_expr)
          'the bossa nova bass with a chromatic approach: before a bar that brings a new bass note, the last note of the '
          'figure moves a half step next to the new root and leads into it, now and then sliding up into it (at most one '
          'slide every four bars); otherwise as plain as the bossa bass.',
          'Basszus: bossa nova, díszített', 'Bass: bossa nova, expressive', 'Bass: Bossa nova, ausdrucksvoll',
          sections=True, tone='bass_mellow'),
    _bass('bass_arp',(-12, False, False, False),   # the chord broken into one note per beat (build_bass_arp)
          'an arpeggio bass built from the printed chords: the chord broken into one note per beat (root, fifth, octave, '
          'fifth; in 6/8 one note per eighth: root, fifth, octave, tenth, octave, fifth), each note ringing into the next.',
          'Basszus: arpeggio', 'Bass: arpeggio', 'Bass: Arpeggio', sections=True, tone='bass_round'),
    _bass('bass_arp_high', (0, False, False, False),   # bass_arp one octave higher (build_bass_arp_high)
          'the arpeggio bass one octave higher, where the chord sings instead of rumbling: at most 21 frets (19 on a '
          'short-scale bass, the window\'s checkbox); a note above that moves down an octave.',
          'Basszus: arpeggio, magas oktáv', 'Bass: arpeggio, high octave', 'Bass: Arpeggio, hohe Oktave', sections=True,
          tone='bass_round'),
    _bass('bass_arp_expr', (-12, False, False, False),   # the arpeggio on the stem's rhythm, expressive (build_bass_arp_expr)
          "the arpeggio bass (root, fifth, octave, fifth) on the rhythm the recording's own bass plays in every bar, with "
          'a few slides up between the chord notes, hammer-ons and pull-offs between neighbouring chord notes and a '
          'fall-off at the end of a section, at most one every three bars (only where the bass track has been separated).',
          'Basszus: arpeggio, a felvétel ritmusa, díszített', "Bass: arpeggio, the recording's rhythm, expressive",
          'Bass: Arpeggio, Rhythmus der Aufnahme, ausdrucksvoll', sections=True, available=_has_stem, tone='bass_round'),
    _bass('bass_arp_high_expr', (0, False, False, False),   # bass_arp_expr one octave higher (build_bass_arp_expr)
          "the expressive arpeggio on the recording's rhythm one octave higher: at most 21 frets (19 on a short-scale "
          'bass), a note above that moves down an octave, a few long notes rung as natural harmonics (only where the bass '
          'track has been separated).',
          'Basszus: arpeggio, magas oktáv, díszített', 'Bass: arpeggio, high octave, expressive',
          'Bass: Arpeggio, hohe Oktave, ausdrucksvoll', sections=True, available=_has_stem, tone='bass_chorus'),
    _bass('bass_melody_expr', (None, False, False, True),   # bass_melody with expressive techniques (build_melody_expr)
          'the melody solo with hammer-ons, pull-offs and slides on the slurred notes and on the notes sung to one '
          'syllable, vibrato on long notes, a few long notes rung as natural harmonics, fingered 1-2-4 in the low '
          'positions and one finger per fret higher up.',
          'Basszus: dallam, díszített', 'Bass: melody, expressive', 'Bass: Melodie, ausdrucksvoll', sections=True,
          tone='bass_chorus'),
    _bass('bass_melody_octaves', (None, False, False, True),   # the melody in octave double stops (build_bass_melody_octaves)
          'the melody played in octaves: every melody note struck together with its upper octave, two strings higher '
          'and two frets up, low on the E and A strings within the 12th fret, in the melody\'s own rhythm; the short '
          'notes sung to one syllable stay single.',
          'Basszus: dallam oktávokkal', 'Bass: melody in octaves', 'Bass: Melodie in Oktaven', sections=True,
          tone='bass_pick'),
    _bass('bass_melody_octaves_expr', (None, False, False, True),   # the same, sparingly ornamented
          'the melody in octaves with a few ornaments: now and then the whole octave shape slides into the next note '
          '(at most once a line), hammer-ons and pull-offs on the notes sung to one syllable, and on a held last note '
          'of a line the low note alone, the upper octave answering it on a later offbeat.',
          'Basszus: dallam oktávokkal, díszített', 'Bass: melody in octaves, expressive',
          'Bass: Melodie in Oktaven, ausdrucksvoll', sections=True, tone='bass_chorus'),
    _bass('bass_melody_slap', (None, False, False, True),   # the melody slapped (build_bass_melody_slap)
          'the melody slapped with the thumb on the E and A strings within the 12th fret, in the melody\'s own rhythm; '
          'only a long note, or a stressed one on the first beat of a bar, ends in its upper octave popped with a '
          'finger, two strings higher and two frets up.',
          'Basszus: dallam slappel', 'Bass: slapped melody', 'Bass: Melodie mit Slap', sections=True,
          tone='bass_round'),
    _bass('bass_melody_slap_expr', (None, False, False, True),   # the same, sparingly ornamented
          'the slapped melody with a few ornaments: hammer-ons and pull-offs on the slurred notes, a thumbed dead note '
          'as a pick-up where the melody rests before a line, a slide into the first note of a section and a fall-off '
          'on its last.',
          'Basszus: dallam slappel, díszített', 'Bass: slapped melody, expressive',
          'Bass: Melodie mit Slap, ausdrucksvoll', sections=True, tone='bass_round'),
    _bass('bass_expr', (-12, False, False, False),   # the bass line with expressive techniques (build_bass_expr)
          'the bass line (as in Bass) with hammer-ons and pull-offs on the left hand\'s slurs, slides up into a chord '
          'root (else another slide up on one string, one per printed line), a hammer-on / pull-off on a step '
          'inside a beat and a fall-off at the end of a section or of a held line, fingered 1-2-4 in the low '
          'positions and one finger per fret higher up. Example songs: hammer-ons 10, 59, 1; pull-offs 15, 97, 28; slides 23, 69, 61; fall-offs 27, 10, 20.',
          'Basszus: díszített', 'Bass: expressive', 'Bass: ausdrucksvoll', sections=True),
    _bass('bass_high_expr', (0, False, False, False),   # the written-octave bass line with expressive techniques
          'the written-octave bass line (as in Bonus bass/written octave) with hammer-ons and pull-offs on the left '
          'hand\'s slurs, slides up into a chord root, a fall-off at the end of a section and a few long notes rung as '
          'natural harmonics, fingered 1-2-4 in the low positions and one finger per fret higher up.',
          'Basszus: magas, díszített', 'Bass: high, expressive', 'Bass: hoch, ausdrucksvoll', sections=True),
    _bass('bass_hymn', (-12, False, False, False),   # a four-part-style bass line from the melody and chords (build_hymn)
          'a hymn-style bass line made from the melody and the chords (an alternative to the printed bass on a four-part song): the bass note of the chord on every chord '
          'change, chord tones and passing notes in between, moving against the melody.',
          'Basszus: korálbasszus', 'Bass: hymn bass', 'Bass: Choralbass', sections=True, tone='bass_vintage'),
    _bass('bass_stem', (-12, False, False, False),   # the recording's bass rhythm on the score's pitches (build_stem)
          "the rhythm the recording's own bass plays in every bar (from its separated bass track), on the pitches of the "
          'printed bass (of the hymn bass on lead sheets and where the printed bass lies too low), snapped to the chord tones (only where the bass track has been '
          'separated).',
          'Basszus: a felvétel ritmusa', "Bass: the recording's rhythm", 'Bass: Rhythmus der Aufnahme', sections=True,
          available=_has_stem),
)
VARIANTS = {v.key: v for v in _ENTRIES}


def needs_stem(key):
    """Whether the variant `key` can only be made from the recording's bass stem (tools/bass_stem.py)."""
    return VARIANTS[key].available is _has_stem


def of(instrument):
    """{key: Variant} of one instrument, in registry order."""
    return {k: v for k, v in VARIANTS.items() if v.instrument == instrument}


def descriptions(instrument):
    """{key: English description} of the variants of one instrument."""
    return {k: v.description for k, v in of(instrument).items()}


def intro_texts(lang):
    """{key: intro-text line} of every variant in the edition `lang` (H, E, X)."""
    return {k: v.intro[lang] for k, v in VARIANTS.items()}
