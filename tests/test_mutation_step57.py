"""Mutation steps 57-59: chord_kind of sjj_extract (every chord suffix and its MusicXML kind)."""
import sjj_extract as X

KINDS = {
    '': 'major', 'm': 'minor', '7': 'dominant-seventh', 'ma7': 'major-seventh', 'maj7': 'major-seventh',
    'm7': 'minor-seventh', '6': 'major-sixth', 'm6': 'minor-sixth', '9': 'dominant-ninth',
    'm9': 'minor-ninth', 'ma9': 'major-ninth', '11': 'dominant-11th', 'm11': 'minor-11th',
    '13': 'dominant-13th', 'dim': 'diminished', 'dim7': 'diminished-seventh', '+': 'augmented',
    '+5': 'augmented', 'aug': 'augmented', '7+5': 'augmented-seventh', '7#5': 'augmented-seventh',
    'sus4': 'suspended-fourth', 'sus': 'suspended-fourth', 'sus2': 'suspended-second',
    '7sus4': 'suspended-fourth-seventh', '9sus4': 'suspended-fourth-seventh',
    '13sus4': 'suspended-fourth-seventh', 'm7b5': 'half-diminished-seventh',
    'mma7': 'minor-major-seventh', 'm6ma7': 'minor-major-seventh', '7b5': 'seventh-flat-five',
    'add9': 'major', 'madd9': 'minor', '6/9': 'major-sixth', 'm6/9': 'minor-sixth',
}


def test_chord_kind_every_suffix():
    for suffix, kind in KINDS.items():
        assert X.chord_kind(suffix) == kind, suffix


def test_chord_kind_parentheses_are_ignored():
    assert X.chord_kind('(m7)') == 'minor-seventh'
    assert X.chord_kind('(sus2)') == 'suspended-second'
    assert X.chord_kind('(6/9)') == 'major-sixth'


FALL_THROUGH = [
    ('maj9', 'major'), ('maj', 'major'), ('ma', 'major'),           # 'ma...' is never minor
    ('m9b5', 'minor-seventh'), ('m11b5', 'minor-seventh'), ('m7b9', 'minor-seventh'),
    ('mb5', 'minor'), ('m#5', 'minor'),
    ('7b9', 'dominant-seventh'), ('9b5', 'dominant-seventh'), ('13b9', 'dominant-seventh'),
    ('7sus', 'suspended-fourth-seventh'), ('sus4add9', 'suspended-fourth-seventh'),
    ('dim9', 'diminished'), ('+7', 'augmented'), ('add11', 'major'), ('b5', 'major'),
]


def test_chord_kind_fall_through_rules():
    for suffix, kind in FALL_THROUGH:
        assert X.chord_kind(suffix) == kind, suffix
