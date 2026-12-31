"""Equivalent arrangements: the key of a written Rocksmith arrangement XML and the equivalence classes of a song.

Two arrangements of a song are equivalent (decision 24 of docs/technicalDecisions.md)
when they are for the same instrument class - guitar (the lead and the rhythm path count as one) or
bass - have the same score (tuning, capo, every note and chord note with its time, string, fret, sustain, techniques
and finger) and look the same in Rocksmith (the chord templates with their fingers and names, the hand shapes). What
does not count: the tone (not in the XML at all), the anchors, phrases, sections, events, beats, the title, the
arrangement name and path, the arrangement properties, dates and every other song-level field.

A chord's and a hand shape's `chordId` is replaced by the content of its template, so two arrangements whose
templates are listed in another order but are used the same way are still equivalent.

Of every equivalence class of a song only the first in registry order (`variants.VARIANTS`, the plain variant before
its `_expr`) is kept; the others are dropped (`classes`, `dropped`).
"""
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

from sjjrs import variants as VR

GUITAR, BASS = 'guitar', 'bass'


def instrument_class(root):
    """'bass' for a bass arrangement (its `arrangementProperties pathBass`, else the `arrangement` name), else
    'guitar' (lead and rhythm alike)."""
    props = root.find('arrangementProperties')
    if props is not None and 'pathBass' in props.attrib:
        return BASS if props.get('pathBass') == '1' else GUITAR
    return BASS if (root.findtext('arrangement') or '').strip().lower() == 'bass' else GUITAR


def _attrs(e, leave_out=()):
    return tuple(sorted((k, v) for k, v in e.attrib.items() if k not in leave_out))


def _template(t):
    return _attrs(t)


def _note(e):
    """A note or chord note: every attribute, plus its bend values (children) in order."""
    return (_attrs(e), tuple(_attrs(b) for b in e.iter('bendValue')))


def _templates(root):
    return [_template(t) for t in root.iter('chordTemplate')]


def _by_id(templates, chord_id):
    i = int(chord_id)
    return templates[i] if 0 <= i < len(templates) else ('missing', chord_id)


def _level(level, templates):
    notes = level.find('notes')
    chords = level.find('chords')
    shapes = level.find('handShapes')
    return (
        level.get('difficulty'),
        tuple(_note(n) for n in (notes if notes is not None else ())),
        tuple((_attrs(c, ('chordId',)), _by_id(templates, c.get('chordId', -1)),
               tuple(_note(cn) for cn in c.iter('chordNote')))
              for c in (chords if chords is not None else ())),
        tuple((_attrs(h, ('chordId',)), _by_id(templates, h.get('chordId', -1)))
              for h in (shapes if shapes is not None else ())))


def canonical(root):
    """The parts of an arrangement XML root that make its key (see the module docstring), as nested tuples."""
    templates = _templates(root)
    tuning = root.find('tuning')
    levels = root.find('levels')
    return (instrument_class(root),
            _attrs(tuning) if tuning is not None else (),
            (root.findtext('capo') or '0').strip(),
            tuple(sorted(set(templates))),
            tuple(_level(lv, templates) for lv in (levels if levels is not None else ())))


def key(path):
    """The equivalence key (a sha256 hex digest) of the arrangement XML at `path`: equal keys, equivalent arrangements."""
    return key_of_root(ET.parse(str(path)).getroot())


def key_of_root(root):
    return hashlib.sha256(json.dumps(canonical(root), separators=(',', ':')).encode()).hexdigest()


def registry_order(keys):
    """`keys` (variant keys) in registry order; keys the registry does not know go last, sorted."""
    order = {k: i for i, k in enumerate(VR.VARIANTS)}
    return sorted(keys, key=lambda k: (order.get(k, len(order)), k))


def classes(keys_by_variant):
    """[[kept, dropped...], ...] of {variant: key}: every equivalence class (singletons included) with its members in
    registry order, the classes in the order of their kept member."""
    groups = {}
    for v in registry_order(keys_by_variant):
        groups.setdefault(keys_by_variant[v], []).append(v)
    return list(groups.values())


def dropped(keys_by_variant):
    """{dropped variant: the kept variant it is equivalent to}."""
    return {d: c[0] for c in classes(keys_by_variant) for d in c[1:]}


def song_keys(folder, n):
    """{variant: key} of the instrument XMLs NNN_<variant>.xml of song `n` in `folder` (the vocals are left out)."""
    folder = Path(folder)
    out = {}
    for f in sorted(folder.glob(f'{n:03d}_*.xml')):
        variant = f.stem.removeprefix(f'{n:03d}_')
        if variant in VR.VARIANTS:
            out[variant] = key(f)
    return out
