"""Mutation-killing tests of check_rs.check_instrument on tiny synthetic XML files (exact error lists)."""
import sys
import xml.etree.ElementTree as ET

import check_rs


def build(tmp_path, name='001_lead.xml', length=10.0, capo=0, ebeats=((1.0, 1), (4.0, -1), (8.0, 2)),
          notes=(), chords=(), anchors=(), shapes=(), templates=1, phrases=1, phrase_iters=((1.0, 0),),
          sections=(('intro', 0.0), ('noguitar', 9.0)), counts=None):
    """notes: (time, string, fret); chords: (time, chordId, [frets]); shapes: (start, end)."""
    counts = counts or {}
    x = [f'<song><songLength>{length}</songLength><capo>{capo}</capo>']
    x.append('<ebeats>' + ''.join(f'<ebeat time="{t!r}" measure="{m}"/>' for t, m in ebeats) + '</ebeats>')
    x.append('<chordTemplates>' + '<chordTemplate/>' * templates + '</chordTemplates>')
    x.append('<phrases>' + '<phrase/>' * phrases + '</phrases>')
    x.append('<phraseIterations>' + ''.join(f'<phraseIteration time="{t!r}" phraseId="{i}"/>'
                                            for t, i in phrase_iters) + '</phraseIterations>')
    x.append('<sections>' + ''.join(f'<section name="{n}" startTime="{t!r}"/>' for n, t in sections) + '</sections>')
    x.append('<levels><level>')
    body = {
        'notes': ''.join(f'<note time="{t!r}" string="{s}" fret="{f}" sustain="0"/>' for t, s, f in notes),
        'chords': ''.join(f'<chord time="{t!r}" chordId="{i}">' + ''.join(f'<chordNote fret="{f}"/>' for f in fr)
                          + '</chord>' for t, i, fr in chords),
        'anchors': ''.join(f'<anchor time="{t!r}"/>' for t in anchors),
        'handShapes': ''.join(f'<handShape startTime="{a!r}" endTime="{b!r}"/>' for a, b in shapes),
    }
    n_items = {'notes': len(notes), 'chords': len(chords), 'anchors': len(anchors), 'handShapes': len(shapes)}
    for k, v in body.items():
        x.append(f'<{k} count="{counts.get(k, n_items[k])}">{v}</{k}>')
    x.append('</level></levels></song>')
    p = tmp_path / name
    p.write_text(''.join(x), encoding='utf-8')
    return p


def errs(tmp_path, **kw):
    return check_rs.check_instrument(build(tmp_path, **kw))


def test_baseline_is_clean(tmp_path):
    assert errs(tmp_path, notes=[(1.0, 0, 0)], anchors=[1.0]) == []


def test_kind_and_string_limits(tmp_path):
    # a stem with a second underscore: only split('_', 1) leaves 'bass_x' (bass: max string 3)
    assert errs(tmp_path, name='001_bass_x.xml', notes=[(1.0, 3, 0)]) == []
    assert errs(tmp_path, name='001_bass_x.xml', notes=[(1.0, 4, 0)]) == ['string 4 at 1.00']
    # non-bass: strings 0-5 are fine, 6 is not
    assert errs(tmp_path, name='001_lead.xml', notes=[(1.0, 5, 0)]) == []
    assert errs(tmp_path, name='001_lead.xml', notes=[(1.0, 6, 0)]) == ['string 6 at 1.00']


def test_beat_lines(tmp_path):
    assert errs(tmp_path, ebeats=[(1.0, 1), (1.0, -1), (8.0, 2)]) == ['beat lines not increasing']
    assert errs(tmp_path, ebeats=[(1.0, 1), (4.0, 3), (8.0, 4)]) == ['measure numbers are not 1, 2, 3 ...']
    # measure 0 is not counted as a measure start
    assert errs(tmp_path, ebeats=[(1.0, 1), (4.0, 0), (8.0, 2)]) == []
    # end exactly 3 s before the song end is fine; only the last beat counts
    assert errs(tmp_path, ebeats=[(1.0, 1), (2.0, 2), (7.0, 3)]) == []
    assert errs(tmp_path, ebeats=[(1.0, 1), (2.0, 2), (9.0, 3)]) == []
    assert errs(tmp_path, ebeats=[(1.0, 1), (2.0, 2), (6.5, 3)]) == ['beat lines end 3.5 s before the song ends']


def test_note_range_and_order(tmp_path):
    # the first beat line is the earliest allowed time (inclusive); the song length too
    eb = [(0.5, 1), (4.0, -1), (9.0, 2)]
    assert errs(tmp_path, ebeats=eb, notes=[(0.5, 0, 0), (0.9, 0, 24), (10.0, 0, 0)]) == []
    assert errs(tmp_path, ebeats=eb, notes=[(0.4, 0, 0)]) == ['note outside the song at 0.40']
    assert errs(tmp_path, ebeats=eb, notes=[(10.5, 0, 0)]) == ['note outside the song at 10.50']
    assert errs(tmp_path, notes=[(1.0, 0, 25)]) == ['fret 25 at 1.00']
    assert errs(tmp_path, notes=[(2.0, 0, 0), (1.0, 0, 0)]) == ['notes not in time order']


def test_chords(tmp_path):
    eb = [(0.5, 1), (4.0, -1), (9.0, 2)]
    assert errs(tmp_path, ebeats=eb, chords=[(0.5, 0, [1, 2]), (10.0, 0, [1, 2])], templates=1) == []
    assert errs(tmp_path, ebeats=eb, chords=[(0.4, 0, [1, 2])]) == ['chord outside the song at 0.40']
    assert errs(tmp_path, ebeats=eb, chords=[(10.5, 0, [1, 2])]) == ['chord outside the song at 10.50']
    assert errs(tmp_path, chords=[(1.0, 1, [1, 2])], templates=1) == ['chordId 1 at 1.00 has no template']
    assert errs(tmp_path, chords=[(1.0, 1, [1, 2])], templates=2) == []
    assert errs(tmp_path, chords=[(2.0, 0, [1, 2]), (1.0, 0, [1, 2])]) == ['chords not in time order']


def test_chord_frets_and_capo(tmp_path):
    assert errs(tmp_path, chords=[(1.0, 0, [0, 24])]) == []
    assert errs(tmp_path, chords=[(1.0, 0, [0, 25])]) == ['chord fret 25 (capo 0) at 1.00']
    # capo 2: open strings and frets >= capo are fine, fret 1 is below the capo
    assert errs(tmp_path, capo=2, chords=[(1.0, 0, [0, 2, 3])]) == []
    assert errs(tmp_path, capo=2, chords=[(1.0, 0, [1, 2])]) == ['chord fret 1 (capo 2) at 1.00']


def test_hand_shapes(tmp_path):
    n = [(2.0, 0, 0)]
    assert errs(tmp_path, notes=n, shapes=[(2.0, 3.0)]) == []
    assert errs(tmp_path, notes=n, shapes=[(1.0, 2.0)]) == []          # the note sits exactly on the end
    assert errs(tmp_path, notes=n, shapes=[(2.0, 2.0)]) == ['hand shape 2.00-2.00']
    assert errs(tmp_path, notes=[(1.5, 0, 0)], shapes=[(2.0, 3.0)]) == ['hand shape at 2.00 holds no chord or note']
    assert errs(tmp_path, notes=[(2.0, 0, 0)], shapes=[(2.5, 3.0)]) == ['hand shape at 2.50 holds no chord or note']
    # tolerance of 1 ms before the start, no more
    inside = 2.5 - 1e-3
    assert errs(tmp_path, notes=[(inside, 0, 0)], shapes=[(2.5, 3.0)]) == []
    assert errs(tmp_path, notes=[(2.5 - 2e-3, 0, 0)], shapes=[(2.5, 3.0)]) == [
        'hand shape at 2.50 holds no chord or note']
    assert errs(tmp_path, notes=[(2.4, 0, 0)], shapes=[(2.5, 3.0)]) == ['hand shape at 2.50 holds no chord or note']


def test_anchors(tmp_path):
    n = [(2.0, 0, 0)]
    assert errs(tmp_path, notes=n, anchors=[3.0, 2.0]) == ['anchors not in time order',
                                                            'the first anchor comes after the first note']
    assert errs(tmp_path, notes=n, anchors=[2.0 + 1e-3]) == []        # 1 ms late is tolerated
    assert errs(tmp_path, notes=n, anchors=[2.0 + 0.0005]) == []
    assert errs(tmp_path, notes=n, anchors=[2.5]) == ['the first anchor comes after the first note']
    assert errs(tmp_path, notes=n, anchors=[2.0 + 2e-3]) == ['the first anchor comes after the first note']
    assert errs(tmp_path, notes=n, anchors=[1.9]) == []


def test_phrases_and_sections(tmp_path):
    assert errs(tmp_path, phrases=2, phrase_iters=[(1.0, 0), (2.0, 1)]) == []
    assert errs(tmp_path, phrases=2, phrase_iters=[(1.0, 0), (2.0, 2)]) == ['phrase id out of range']
    assert errs(tmp_path, phrases=2, phrase_iters=[(1.0, 0), (1.0, 1)]) == ['phrase iterations not increasing']
    assert errs(tmp_path, sections=[('intro', 5.0), ('noguitar', 5.0)]) == ['sections not increasing']
    assert errs(tmp_path, sections=[('intro', 0.0), ('verse', 9.0)]) == ['the last section is not noguitar']


def test_count_attributes(tmp_path):
    n, c = [(2.0, 0, 0)], [(3.0, 0, [1, 2])]
    kw = dict(notes=n, chords=c, anchors=[1.0], shapes=[(2.0, 3.0)])
    for key in ('notes', 'chords', 'anchors', 'handShapes'):
        assert errs(tmp_path, counts={key: 5}, **kw) == [f'{key} count attribute is wrong']
    assert errs(tmp_path, **kw) == []


def vocals(tmp_path, items, count=None, name='001_vocals.xml'):
    body = ''.join(f'<vocal time="{t}" lyric="{ly}" length="{ln}"/>' for t, ly, ln in items)
    p = tmp_path / name
    p.write_text(f'<vocals count="{len(items) if count is None else count}">{body}</vocals>', encoding='utf-8')
    return p


SIX = dict(items=[('2.0', '', '0'), ('1.0', 'ā', '0.5'), ('3.0', 'a', '-1')], count=9)
SIX_ERRS = ['vocal count attribute is wrong', 'vocals not in time order', 'empty lyric at 2.0',
            'length 0 at 2.0', "character outside Latin-1 in 'ā'", 'length -1 at 3.0']


def test_check_vocals_messages_and_limits(tmp_path):
    assert check_rs.check_vocals(vocals(tmp_path, **SIX)) == SIX_ERRS
    # 255 is still Latin-1, 256 is not
    assert check_rs.check_vocals(vocals(tmp_path, [('1.0', 'ÿ', '1')])) == []
    assert check_rs.check_vocals(vocals(tmp_path, [('1.0', 'Ā', '1')])) == ["character outside Latin-1 in 'Ā'"]


def test_main_limits_and_counts(tmp_path, monkeypatch, capsys):
    a, b, c = (tmp_path / n for n in 'abc')
    for d in (a, b, c):
        d.mkdir()
    vocals(a, **SIX)
    vocals(a, name='002_vocals.xml', **SIX)
    (c / 'x.ogg').write_bytes(b'')
    monkeypatch.setattr(sys, 'argv', ['check_rs.py', str(tmp_path)])
    check_rs.main()
    first = [f'001_vocals.xml: {e}' for e in SIX_ERRS[:5]]
    second = [f'002_vocals.xml: {e}' for e in SIX_ERRS[:5]]
    expected = 'a\n   ' + '\n   '.join((first + second)[:8]) + '\nb\n   no ogg\n3 folders checked, 2 with problems\n'
    assert capsys.readouterr().out == expected


# --- the InstrumentalChecker technique rules (check_rs.check_techniques) ---

def note(t, s=0, f=3, sus=0.5, **kw):
    """A <note> element; kw are further attributes (hammerOn, pullOff, linkNext, slideTo, ...), `bends` a list of
    (time, step)."""
    bends = kw.pop('bends', ())
    attrs = ''.join(f' {k}="{v}"' for k, v in kw.items())
    body = ''.join(f'<bendValue time="{bt!r}" step="{st}"/>' for bt, st in bends)
    return (f'<note time="{t!r}" string="{s}" fret="{f}" sustain="{sus!r}"{attrs}>'
            + (f'<bendValues>{body}</bendValues>' if bends else '') + '</note>')


def chord(t, cid=0, notes=(), link=0):
    return f'<chord time="{t!r}" chordId="{cid}" linkNext="{link}">' + ''.join(notes) + '</chord>'


def chord_note(t, s, f, sus=0.5, **kw):
    return note(t, s, f, sus, **kw).replace('<note ', '<chordNote ').replace('</note>', '</chordNote>')


def template(frets, fingers):
    def pad(xs):
        return list(xs) + [-1] * (6 - len(xs))
    return ('<chordTemplate ' + ' '.join(f'fret{i}="{v}"' for i, v in enumerate(pad(frets))) + ' '
            + ' '.join(f'finger{i}="{v}"' for i, v in enumerate(pad(fingers))) + '/>')


def tech(notes=(), chords=(), anchors=((0.0, 1),), shapes=(), templates=(), phrases=(('p', 0.0),)):
    """check_techniques of one level. anchors: (time, fret[, width]); shapes: (start, chordId);
    phrases: (name, time), one phrase per iteration."""
    anc = ''.join(f'<anchor time="{a[0]!r}" fret="{a[1]}" width="{a[2] if len(a) > 2 else 4}.000"/>'
                  for a in anchors)
    x = ('<song><chordTemplates>' + ''.join(templates) + '</chordTemplates><phrases>'
         + ''.join(f'<phrase name="{n}"/>' for n, _ in phrases) + '</phrases><phraseIterations>'
         + ''.join(f'<phraseIteration time="{t!r}" phraseId="{i}"/>' for i, (_, t) in enumerate(phrases))
         + '</phraseIterations><levels><level><notes>' + ''.join(notes) + '</notes><chords>' + ''.join(chords)
         + '</chords><anchors>' + anc + '</anchors><handShapes>'
         + ''.join(f'<handShape chordId="{c}" startTime="{t!r}" endTime="{t + 0.5!r}"/>' for t, c in shapes)
         + '</handShapes></level></levels></song>')
    r = ET.fromstring(x)
    return check_rs.check_techniques(r, r.find('levels/level'))


HOPO = 'HopoIntoSameNote at 1.500'


def test_technique_baseline_is_clean():
    assert tech([note(1.0, f=3), note(1.5, f=5, hammerOn=1), note(2.0, f=3, pullOff=1)]) == []


def test_hopo_into_same_note():
    assert tech([note(1.0, f=3), note(1.5, f=3, hammerOn=1)]) == [HOPO]
    assert tech([note(1.0, f=3), note(1.5, f=3, pullOff=1)]) == [HOPO]
    # a note on another string in between: a hammer-on from nowhere, no issue
    assert tech([note(1.0, f=3), note(1.2, s=1, f=3), note(1.5, f=3, hammerOn=1)]) == []
    # a note at the same time on another string does not count as "in between"
    assert tech([note(1.0, f=3), note(1.5, s=1, f=0), note(1.5, f=3, hammerOn=1)]) == [HOPO]
    # the previous note slides: its slide end fret counts
    assert tech([note(1.0, f=1, slideTo=3), note(1.5, f=3, hammerOn=1)]) == [HOPO]
    assert tech([note(1.0, f=1, slideUnpitchTo=3), note(1.5, f=3, hammerOn=1)]) == [HOPO]
    assert tech([note(1.0, f=3, slideTo=5), note(1.5, f=3, hammerOn=1)]) == []
    # no previous note: a hammer-on from nowhere is fine
    assert tech([note(1.5, f=3, hammerOn=1)]) == []


def test_hopo_after_a_chord():
    t = [template([3, 2], [2, 1])]
    c = [chord(1.0, 0, [chord_note(1.0, 0, 3), chord_note(1.0, 1, 2)])]
    assert tech([note(1.5, f=3, hammerOn=1)], c, templates=t) == [HOPO]
    assert tech([note(1.5, f=5, hammerOn=1)], c, templates=t) == []
    # a chord without chord notes: the template's fret
    assert tech([note(1.5, f=3, hammerOn=1)], [chord(1.0)], templates=t) == [HOPO]
    # a chord note sliding: its slide end
    c2 = [chord(1.0, 0, [chord_note(1.0, 0, 1, slideTo=3), chord_note(1.0, 1, 2)])]
    assert tech([note(1.5, f=3, hammerOn=1)], c2, templates=t) == [HOPO]
    # the chord comes after the previous note on the string: the chord decides
    assert tech([note(0.5, f=5), note(1.5, f=3, hammerOn=1)], c, templates=t) == [HOPO]
    assert tech([note(0.5, f=3), note(1.5, f=5, hammerOn=1)], c, templates=t) == []
    # the previous note comes after the chord: the note decides
    assert tech([note(1.2, f=3), note(1.5, f=3, hammerOn=1)], c, templates=t) == [HOPO]
    assert tech([note(1.2, f=5), note(1.5, f=3, hammerOn=1)], c, templates=t) == []
    # a chord not using the string, or at the same time, is not a previous chord
    assert tech([note(1.5, s=2, f=0, hammerOn=1)], c, templates=t) == []
    assert tech([note(1.0, f=3, hammerOn=1)], c, templates=t) == []


def test_position_shift_into_pull_off():
    n = [note(1.0, f=5), note(1.5, f=3, pullOff=1)]
    assert tech(n, anchors=[(0.0, 1), (1.5, 2)]) == ['PositionShiftIntoPullOff at 1.500']
    assert tech(n, anchors=[(0.0, 1)]) == []
    # the anchor at the note is also the one active 10 ms earlier (the first anchor): no shift
    assert tech(n, anchors=[(1.5, 2)]) == []
    # an anchor exactly 10 ms before the note is the previous one
    assert tech(n, anchors=[(1.49, 2), (1.5, 2)]) == ['PositionShiftIntoPullOff at 1.500']
    # a pull-off to the open string is fine; a hammer-on too
    assert tech([note(1.0, f=5), note(1.5, f=0, pullOff=1)], anchors=[(0.0, 1), (1.5, 2)]) == []
    assert tech([note(1.0, f=3), note(1.5, f=5, hammerOn=1)], anchors=[(0.0, 1), (1.5, 2)]) == []
    # chords: any pulled-off fretted chord note
    t = [template([3, 2], [2, 1])]
    c = [chord(1.5, 0, [chord_note(1.5, 0, 3, pullOff=1), chord_note(1.5, 1, 2)])]
    assert tech(chords=c, templates=t, anchors=[(0.0, 1), (1.5, 2)]) == ['PositionShiftIntoPullOff at 1.500']
    assert tech(chords=c, templates=t, anchors=[(0.0, 1)]) == []


def test_technique_note_without_sustain():
    for kw in (dict(vibrato=80), dict(tremolo=1), dict(slideTo=5), dict(slideUnpitchTo=5)):
        assert tech([note(1.0, sus=0.004, **kw)]) == ['TechniqueNoteWithoutSustain at 1.000'], kw
        assert tech([note(1.0, sus=0.005, **kw)]) == [], kw
    assert tech([note(1.0, sus=0.0)]) == []
    t = [template([3, 2], [2, 1])]
    c = [chord(1.0, 0, [chord_note(1.0, 0, 3, sus=0.0, vibrato=80), chord_note(1.0, 1, 2, sus=0.0)])]
    assert tech(chords=c, templates=t) == ['TechniqueNoteWithoutSustain at 1.000']
    c = [chord(1.0, 0, [chord_note(1.0, 0, 3, sus=0.0), chord_note(1.0, 1, 2, sus=0.0)])]
    assert tech(chords=c, templates=t) == []


def test_finger_change_during_slide():
    # anchor at fret 2: fret 3 = finger 2; the slide ends at fret 7 under the anchor at 6 = finger 2: fine
    n = [note(1.0, f=3, sus=0.5, slideTo=7)]
    assert tech(n, anchors=[(0.0, 2), (1.5, 6)]) == []
    assert tech(n, anchors=[(0.0, 2), (1.5, 5)]) == ['FingerChangeDuringSlide at 1.000']
    # no anchor exactly at the slide's end: nothing to compare
    assert tech(n, anchors=[(0.0, 2), (1.6, 5)]) == []
    # from the low position (anchor fret 1) with a finger > 1 at the end: cannot be told
    assert tech(n, anchors=[(0.0, 1), (1.5, 5)]) == []
    # from the low position ending on finger 1: still checked
    assert tech([note(1.0, f=3, sus=0.5, slideTo=5)], anchors=[(0.0, 1), (1.5, 5)]) == [
        'FingerChangeDuringSlide at 1.000']
    # a wider end anchor not ending at the slide's fret: the finger cannot be determined
    assert tech(n, anchors=[(0.0, 2), (1.5, 6, 5)]) == []
    # ... unless the slide ends on its last fret (6 + 5): finger 4 there, finger 2 at the start
    assert tech([note(1.0, f=3, sus=0.5, slideTo=11)], anchors=[(0.0, 2), (1.5, 6, 5)]) == [
        'FingerChangeDuringSlide at 1.000']
    # equally wide anchors are always compared
    assert tech([note(1.0, f=3, sus=0.5, slideTo=8)], anchors=[(0.0, 2, 5), (1.5, 7, 5)]) == []
    # finger = clamp(1 + fret - (width - 4), 1, 4) for a fret relative to the anchor
    assert check_rs._finger((0, 5, 4), 2) == 3
    assert check_rs._finger((0, 5, 6), 2) == 1
    assert check_rs._finger((0, 5, 4), 9) == 4
    assert check_rs._finger((0, 5, 4), -3) == 1


def test_link_next_rules():
    assert tech([note(1.0, f=3, sus=0.5, linkNext=1), note(1.5, f=3)]) == []
    assert tech([note(1.0, f=3, sus=0.5, linkNext=1), note(1.501, f=3)]) == []
    assert tech([note(1.0, f=3, sus=0.5, linkNext=1), note(1.502, f=3)]) == ['IncorrectLinkNext at 1.000']
    assert tech([note(1.0, f=3, sus=0.5, linkNext=1)]) == ['LinkNextMissingTargetNote at 1.000']
    assert tech([note(1.0, f=3, sus=0.5, linkNext=1), note(1.5, s=1, f=3)]) == ['LinkNextMissingTargetNote at 1.000']
    assert tech([note(1.0, f=3, sus=0.5, linkNext=1), note(1.5, f=4)]) == ['LinkNextFretMismatch at 1.500']
    assert tech([note(1.0, f=3, sus=0.5, linkNext=1, slideTo=5), note(1.5, f=5)]) == []
    assert tech([note(1.0, f=3, sus=0.5, linkNext=1, slideTo=6), note(1.5, f=5)]) == [
        'LinkNextSlideMismatch at 1.000']
    assert tech([note(1.0, f=3, sus=0.5, linkNext=1, slideUnpitchTo=5), note(1.5, f=5)]) == [
        'UnpitchedSlideWithLinkNext at 1.000']
    assert tech([note(1.0, f=3, sus=0.5, linkNext=1, slideUnpitchTo=6), note(1.5, f=5)]) == [
        'UnpitchedSlideWithLinkNext at 1.000', 'LinkNextSlideMismatch at 1.000']


def test_link_next_bends_chords_and_phrases():
    bent = dict(linkNext=1, bends=[(1.0, 0), (1.4, 1)])
    assert tech([note(1.0, sus=0.5, **bent), note(1.5)]) == ['LinkNextBendMismatch at 1.500']
    assert tech([note(1.0, sus=0.5, **bent), note(1.5, bends=[(1.5, 1)])]) == []
    assert tech([note(1.0, sus=0.5, **bent), note(1.5, bends=[(1.6, 1)])]) == ['LinkNextBendMismatch at 1.500']
    assert tech([note(1.0, sus=0.5, linkNext=1, bends=[(1.0, 0)]), note(1.5, bends=[(1.6, 1)])]) == []
    # a note linked into a chord on its string
    t = [template([3, 2], [2, 1])]
    c = [chord(1.5, 0, [chord_note(1.5, 0, 3), chord_note(1.5, 1, 2)])]
    assert tech([note(1.0, sus=0.5, linkNext=1)], c, templates=t) == ['NoteLinkedToChord at 1.000']
    assert tech([note(1.0, s=2, sus=0.5, linkNext=1), note(1.5, s=2)], c, templates=t) == []
    # a linked chord note finds its target among the later notes
    c = [chord(1.0, 0, [chord_note(1.0, 0, 3, linkNext=1), chord_note(1.0, 1, 2)], link=1)]
    assert tech([note(1.5, f=3)], c, templates=t) == []
    assert tech([note(1.5, f=4)], c, templates=t) == ['LinkNextFretMismatch at 1.500']
    c = [chord(1.0, 0, [chord_note(1.0, 0, 3, linkNext=1, slideUnpitchTo=3), chord_note(1.0, 1, 2)], link=1)]
    assert tech([note(1.5, f=3)], c, templates=t) == ['UnpitchedSlideWithLinkNext at 1.000']
    c = [chord(1.0, 0, [chord_note(1.0, 0, 3), chord_note(1.0, 1, 2)], link=1)]
    assert tech(chords=c, templates=t) == ['MissingLinkNextChordNotes at 1.000']
    assert tech(chords=[chord(1.0, 0, [], link=1)], templates=t) == ['MissingLinkNextChordNotes at 1.000']
    # a phrase starting on a linked note's sustain (its end included); mover phrases are allowed
    n = [note(1.0, sus=0.5, linkNext=1), note(1.5)]
    assert tech(n, phrases=[('p', 0.0), ('q', 1.5)]) == ['PhraseChangeOnLinkNextNote at 1.000']
    assert tech(n, phrases=[('p', 0.0), ('q', 1.0)]) == []
    assert tech(n, phrases=[('p', 0.0), ('mover2', 1.2)]) == []


def test_fingering_anchor_mismatch():
    no_first = template([5, 7, 7], [2, 3, 4])             # the anchor fret 5 fretted by finger 2
    with_first = template([5, 7, 7], [1, 3, 4])
    mismatch = ['FingeringAnchorMismatch at 1.000']
    assert tech(shapes=[(1.0, 0)], templates=[no_first], anchors=[(0.0, 5)]) == mismatch
    assert tech(shapes=[(1.0, 0)], templates=[with_first], anchors=[(0.0, 5)]) == []
    assert tech(shapes=[(1.0, 0)], templates=[no_first], anchors=[(0.0, 4)]) == []
    # the thumb (finger 0) used: not checked
    assert tech(shapes=[(1.0, 0)], templates=[template([5, 7], [0, 3])], anchors=[(0.0, 5)]) == []
    # no anchor yet at the shape's start
    assert tech(shapes=[(1.0, 0)], templates=[no_first], anchors=[(2.0, 5)]) == []
    # a neighbouring shape on the same anchor uses the 1st finger
    ts = [no_first, with_first]
    assert tech(shapes=[(1.0, 0), (2.0, 1)], templates=ts, anchors=[(0.0, 5)]) == []
    assert tech(shapes=[(0.0, 1), (1.0, 0)], templates=ts, anchors=[(0.0, 5)]) == []
    assert tech(shapes=[(1.0, 0), (2.0, 1)], templates=ts, anchors=[(0.0, 5), (1.8, 5, 5)]) == mismatch
    assert tech(shapes=[(1.0, 0), (2.0, 0)], templates=ts, anchors=[(0.0, 5)]) == mismatch + [
        'FingeringAnchorMismatch at 2.000']
    # a shape whose chordId has no template is left to the structural check
    assert tech(shapes=[(1.0, 3)], templates=[no_first], anchors=[(0.0, 5)]) == []
    assert tech(shapes=[(1.0, 0), (2.0, 3)], templates=[no_first], anchors=[(0.0, 5)]) == mismatch
