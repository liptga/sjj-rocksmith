"""music21 output: pitch names, key-signature alterations, chord symbols, durations, beams and `build_m21`,
which turns the solved measures of a song into a music21 Score (written as MusicXML by the caller)."""
import re
from fractions import Fraction as Fr

from music21 import (articulations, bar, clef, duration, expressions, harmony, instrument, key,
                     layout, metadata, meter, note, chord as m21chord, spanner, stream, tie)

from sjjpdf.model import FLAT_ORDER, LETTERS, SHARP_ORDER


def m21_pitch_name(dia, alter):
    letter = LETTERS[dia % 7]
    octave = dia // 7
    accs = {-2: '--', -1: '-', 0: '', 1: '#', 2: '##'}[alter]
    return f'{letter}{accs}{octave}'


KS_ALTER = {}
for f in range(-7, 8):
    alt = [0] * 7
    if f < 0:
        for li in FLAT_ORDER[:-f]:
            alt[li] = -1
    elif f > 0:
        for li in SHARP_ORDER[:f]:
            alt[li] = 1
    KS_ALTER[f] = alt


def chord_kind(k):
    k0 = k.replace('(', '').replace(')', '')
    # Only the kinds the fall-through rules below would not produce by themselves.
    table = {
        'ma7': 'major-seventh', 'maj7': 'major-seventh',
        '6': 'major-sixth', 'm6': 'minor-sixth', '9': 'dominant-ninth',
        'm9': 'minor-ninth', 'ma9': 'major-ninth', '11': 'dominant-11th', 'm11': 'minor-11th',
        '13': 'dominant-13th', 'dim7': 'diminished-seventh',
        '7+5': 'augmented-seventh', '7#5': 'augmented-seventh', 'aug': 'augmented',
        'sus2': 'suspended-second', 'm7b5': 'half-diminished-seventh',
        'mma7': 'minor-major-seventh', 'm6ma7': 'minor-major-seventh', '7b5': 'seventh-flat-five',
        'madd9': 'minor', '6/9': 'major-sixth', 'm6/9': 'minor-sixth',
    }
    if k0 in table:
        return table[k0]
    if k0.startswith('m') and not k0.startswith('ma'):
        return 'minor-seventh' if '7' in k0 or '9' in k0 or '11' in k0 else 'minor'
    if 'sus' in k0:
        return 'suspended-fourth-seventh' if re.search(r'\d', k0.replace('sus4', '')) else 'suspended-fourth'
    if k0.startswith('dim'):
        return 'diminished'
    if k0.startswith(('7', '9', '13')):
        return 'dominant-seventh'
    if k0.startswith('+'):
        return 'augmented'
    return 'major'


def make_chord_symbol(text):
    t = text.strip()
    mm = re.match(r'^(?P<root>[A-G])(?P<acc>[b#]?)(?P<kind>.*?)(?:/(?P<bass>[A-G])(?P<bacc>[b#]?))?$', t)
    if not mm:
        ms = re.match(r'^/(?P<bass>[A-G])(?P<bacc>[b#]?)$', t)
        if ms:
            return ('slash', ms.group('bass') + {'b': '-', '#': '#', '': ''}[ms.group('bacc')])
        return None
    root = mm.group('root') + {'b': '-', '#': '#', '': ''}[mm.group('acc')]
    kindstr = mm.group('kind')
    bass = None
    if mm.group('bass'):
        bass = mm.group('bass') + {'b': '-', '#': '#', '': ''}[mm.group('bacc')]
    kind = chord_kind(kindstr)
    try:
        cs = harmony.ChordSymbol(root=root, bass=bass, kind=kind, kindStr=kindstr)
    except Exception:
        cs = harmony.ChordSymbol(root=root, bass=bass, kind='major', kindStr=kindstr)
    return cs


def m21_duration(e):
    if e.whole_measure:
        d = duration.Duration('whole')
        d.linked = False
        d.quarterLength = float(e.base)
        return d
    base = e.base
    types = {Fr(4): 'whole', Fr(2): 'half', Fr(1): 'quarter', Fr(1, 2): 'eighth', Fr(1, 4): '16th',
             Fr(1, 8): '32nd'}
    d = duration.Duration(types.get(base, 'quarter'))
    d.dots = e.dots
    if e.tuplet:
        tp = duration.Tuplet(e.tuplet[0], e.tuplet[1], durationNormal=types.get(base, 'quarter'))
        d.appendTuplet(tp)
    return d



FILL = [Fr(4), Fr(3), Fr(2), Fr(3, 2), Fr(1), Fr(3, 4), Fr(1, 2), Fr(3, 8), Fr(1, 4), Fr(1, 8), Fr(1, 16)]


def hidden_rests(vc, start, length):
    """Fill a gap with invisible rests of notatable lengths (incl. triplet values)."""
    t, left = start, length
    while left > 0:
        piece = next((f for f in FILL if f <= left and (left - f).denominator % 3 != 0 or f == left), None)
        if piece is None:
            piece = next((f for f in (Fr(4, 3), Fr(2, 3), Fr(1, 3), Fr(1, 6), Fr(1, 12)) if f <= left), left)
        r = note.Rest(quarterLength=float(piece) if piece.denominator % 3 else piece)
        r.style.hideObjectOnPrint = True
        vc.insert(float(t) if t.denominator % 3 else t, r)
        t += piece
        left -= piece


def _beam_groups(seq_evs):
    """Runs of consecutive events sharing a beam key (shorter than a quarter, not rests), two or longer."""
    groups, cur = [], []
    for e in seq_evs:
        if e.beam_key is not None and not e.is_rest and e.base < 1 and cur and cur[-1].beam_key == e.beam_key:
            cur.append(e)
            continue
        if len(cur) > 1:
            groups.append(cur)
        cur = [e] if e.beam_key is not None and not e.is_rest and e.base < 1 else []
    if len(cur) > 1:
        groups.append(cur)
    return groups


def _second_beam(g, i):
    """The level-2 beam tag (and its direction for a partial beam) of the 16th note g[i]."""
    prev16 = i > 0 and g[i - 1].base <= Fr(1, 4)
    next16 = i < len(g) - 1 and g[i + 1].base <= Fr(1, 4)
    if prev16 and next16:
        return ('continue', None)
    if next16:
        return ('start', None)
    if prev16:
        return ('stop', None)
    return ('partial', 'right' if i == 0 else 'left')


def set_beams(seq_evs):
    """Copy the PDF's beam groups onto the music21 notes (level 1 + 16th level 2)."""
    from music21 import beam as m21beam
    for g in _beam_groups(seq_evs):
        for i, e in enumerate(g):
            el = e.m21
            el.beams = m21beam.Beams()
            if i == 0:
                t1 = 'start'
            else:
                t1 = 'stop' if i == len(g) - 1 else 'continue'
            el.beams.append(t1)
            if e.base <= Fr(1, 4):
                el.beams.append(*_second_beam(g, i))


def _add_text_boxes(sc, song):
    from music21 import text as m21text
    if song.scripture:                       # printed under the title in the book
        tb = m21text.TextBox(song.scripture, 600, 1560)
        tb.style.justify = 'center'
        tb.style.fontSize = 10
        sc.insert(0, tb)
    if song.footer:                          # "(See also ...)" line at the end of the song
        tb = m21text.TextBox(song.footer, 1150, 80)
        tb.style.justify = 'right'
        tb.style.fontSize = 8
        sc.insert(0, tb)


def _set_right_barline(mm, rb, extra):
    if rb == 'end-repeat':
        mm.rightBarline = bar.Repeat(direction='end', times=max(2, extra.get('repeat_times', 2)))
    elif rb in ('final', 'double', 'heavy-light'):
        mm.rightBarline = bar.Barline(rb)


def _insert_measure_header(mm, m, i, stf, measures, extra):
    """Clef, key, time signature, system break and barlines of one measure of one staff."""
    if stf == 0 and (i == 0 or m.sys_id != measures[i - 1].sys_id):
        mm.insert(0, layout.SystemLayout(isNew=True))      # printed line starts here
    if i == 0:
        mm.insert(0, clef.TrebleClef() if stf == 0 else clef.BassClef())
    if m.key is not None:
        mm.insert(0, key.KeySignature(m.key))
    if m.ts is not None:
        mm.insert(0, meter.TimeSignature(f'{m.ts[0]}/{m.ts[1]}'))
    if m.left_bar == 'start-repeat':
        mm.leftBarline = bar.Repeat(direction='start')
    _set_right_barline(mm, m.right_bar, extra)


def _m21_rest(e, m, measure_len):
    el = note.Rest()
    if e.whole_measure and measure_len == Fr(4 * m.ts_eff[0], m.ts_eff[1]):
        el.duration = m21_duration(e)
        el.fullMeasure = True
    elif e.whole_measure:
        el = note.Rest(quarterLength=float(measure_len))
    else:
        el.duration = m21_duration(e)
    return el


def _m21_head(h):
    n = note.Note(m21_pitch_name(h.dia, h.alter))
    if h.acc is not None:
        if n.pitch.accidental is None:     # a printed natural sign (alter 0 gives no accidental)
            n.pitch.accidental = 'natural'
        n.pitch.accidental.displayStatus = True
    elif n.pitch.accidental is not None:
        n.pitch.accidental.displayStatus = False
    if h.tie_start and h.tie_stop:
        n.tie = tie.Tie('continue')
    elif h.tie_start:
        n.tie = tie.Tie('start')
    elif h.tie_stop:
        n.tie = tie.Tie('stop')
    return n


def _m21_notes(e):
    ns = [_m21_head(h) for h in sorted(e.heads, key=lambda h: h.dia)]
    el = ns[0] if len(ns) == 1 else m21chord.Chord(ns)
    el.duration = m21_duration(e)
    if e.up is not None:
        el.stemDirection = 'up' if e.up else 'down'
    for vnum in sorted(e.lyrics):
        txt, syl = e.lyrics[vnum]
        ly = note.Lyric(text=txt, number=vnum, syllabic=syl, applyRaw=True)
        el.lyrics.append(ly)
    if e.arpeggio and isinstance(el, m21chord.Chord):
        el.expressions.append(expressions.ArpeggioMark())
    if e.tenuto:
        el.articulations.append(articulations.Tenuto())
    if e.caesura:
        el.articulations.append(articulations.Caesura())
    return el


def _add_fermata(el, e):
    """Give the music21 element `el` the fermata of event `e` (if any)."""
    if e.fermata:
        f = expressions.Fermata()
        f.type = 'upright' if e.fermata == 'above' else 'inverted'
        el.expressions.append(f)


def _m21_voice(evs, v, m, measure_len):
    """The music21 Voice of voice number `v` of one measure and staff (events `evs`)."""
    vc = stream.Voice(id=str(v))
    t = Fr(0)
    for e in sorted([e for e in evs if e.voice == v], key=lambda e: (e.onset, e.x)):
        hidden_rests(vc, t, e.onset - t)        # no-op for a non-positive gap
        if e.onset < t:
            continue          # overlapping event in same voice - skip (logged elsewhere)
        el = _m21_rest(e, m, measure_len) if e.is_rest else _m21_notes(e)
        _add_fermata(el, e)
        e.m21 = el
        vc.insert(e.onset, el)                  # music21's opFrac normalises the Fraction
        t = e.onset + (e.dur if not e.whole_measure else measure_len)
    hidden_rests(vc, t, measure_len - t)
    set_beams([e for e in sorted([e for e in evs if e.voice == v], key=lambda e: e.onset)
               if hasattr(e, 'm21')])
    return vc


def _insert_chord_symbols(mm, m, song):
    for onset, txt in m.chords:
        cs = make_chord_symbol(txt)
        if cs is None:
            continue
        if isinstance(cs, tuple):      # '/E' : previous chord with new bass
            prev = getattr(song, '_last_cs', None)
            if prev is None:
                continue
            try:
                cs = harmony.ChordSymbol(root=prev.root().name, bass=cs[1], kind=prev.chordKind,
                                         kindStr=prev.chordKindStr)
            except Exception:
                continue
        cs.writeAsChord = False
        song._last_cs = cs
        mm.insert(float(onset), cs)


def _insert_texts(mm, m, stf):
    for (tstf, onset, txt, place) in m.texts:
        if tstf == stf:
            te = expressions.TextExpression(txt)
            te.placement = place
            if txt in ('Chorus', 'Bridge', 'Ending') or txt.startswith('Verse'):
                te.style.fontStyle = 'bolditalic'
            mm.insert(float(onset), te)


def _m21_measure(song, measures, i, stf, extra):
    m = measures[i]
    mm = stream.Measure(number=i + 1)
    _insert_measure_header(mm, m, i, stf, measures, extra)
    evs = [e for e in m.events if e.staff == stf and e.onset is not None]
    voices = sorted({e.voice for e in evs}) or [1]
    L = m.length or Fr(4)
    for v in voices:
        mm.insert(0, _m21_voice(evs, v, m, L))
    if stf == 0:
        _insert_chord_symbols(mm, m, song)
    _insert_texts(mm, m, stf)
    if i == 0 and m.length is not None and m.length < Fr(4 * m.ts_eff[0], m.ts_eff[1]):
        mm.paddingLeft = float(Fr(4 * m.ts_eff[0], m.ts_eff[1]) - m.length)
    return mm


def _add_voltas(measures, m21m, parts):
    i = 0
    while i < len(measures):
        m = measures[i]
        if not m.volta:
            i += 1
            continue
        nums, x_end = m.volta
        span = [i]
        j = i + 1
        while j < len(measures) and measures[j].sys_id == m.sys_id and measures[j].x0 < x_end - 3 and not measures[j].volta:
            span.append(j)
            j += 1
        for stf in (0, 1):
            rb = spanner.RepeatBracket([m21m[stf][k] for k in span], number=','.join(str(n) for n in nums))
            parts[stf].insert(0, rb)
        i = j


def build_m21(song, measures, extra):
    sc = stream.Score()
    md = metadata.Metadata()
    md.title = song.title
    md.number = str(song.number)
    md.movementName = f'{song.number}. {song.title}'
    sc.metadata = md
    _add_text_boxes(sc, song)
    parts = [stream.PartStaff(id='RH'), stream.PartStaff(id='LH')]
    inst = instrument.Piano()
    parts[0].insert(0, inst)
    m21m = {0: [], 1: []}
    for i in range(len(measures)):
        for stf in (0, 1):
            mm = _m21_measure(song, measures, i, stf, extra)
            m21m[stf].append(mm)
            parts[stf].append(mm)
    _add_voltas(measures, m21m, parts)
    # slurs
    for e_pair in extra.get('slurs', []):
        ea, eb = e_pair
        if hasattr(ea, 'm21') and hasattr(eb, 'm21') and ea.staff == eb.staff:
            parts[ea.staff].insert(0, spanner.Slur(ea.m21, eb.m21))
    for p in parts:
        sc.insert(0, p)
    sc.insert(0, layout.StaffGroup(parts, name='Piano', abbreviation='Pno.', symbol='brace'))
    return sc
