#!/usr/bin/env python3
"""Rocksmith 2014 arrangements for the songbook recordings.

For every song that has a hand-tapped note-onset file (the GUI's tap window, the Android app) it places the
extracted score on the recording's timeline from the taps (sjjrs/taps.py, sjjrs/tapsync.py) and writes, into
<out>/<lang>/<NNN>/ :
    NNN_lead.xml            lead guitar: the top voice of the right hand (the melody)
    NNN_rhythm.xml          rhythm guitar with the chords as printed in the score
    NNN_rhythm_simple.xml   rhythm guitar with plain triads (and a capo where it makes them easier)
    NNN_bass.xml            bass: the lowest voice of the left hand
    NNN_vocals.xml          the lyrics
    NNN.ogg                 the audio for DLC Builder (the recording with a leading silence)
    NNN_check_recording.mp3 the recording, once per song
    NNN_check_<part>.mp3    metronome + the synthesized part (lead/rhythm/rhythm_simple/bass) or the vocal syllable
                            blips (vocals), without the recording but of its length and on its timeline: listen to it
                            together with the recording to see whether it fits
    NNN_cover.png           a plain album cover with the song number per package (in its colour; _<folder> for every
                            package but the one in the song folder itself), NNN_vocals_<folder>.xml likewise
    NNN_beatmap.csv, NNN_report.json
and summary.json / summary.md / index.html (status table with audio players) over all processed songs.

A song is regenerated only when its inputs changed (`rep['inputs']`: the input files, the code, the audio flags and a
hash of the package configuration under `packages`). When only `packages` changed, the song is refreshed without
redoing its audio: the parts are built again, but the Rocksmith ogg is kept and only the check audio that is missing
(of a variant some package newly lists) is made; the per-package files (covers, vocals) are written and those of
packages that no longer exist are removed. Every text / PNG / CSV file is written only when its content differs
(write_if_changed), so an unchanged file keeps its modification time (tools/build_dlc.py decides by it).

    python tools/sjj_rs.py 136                    # one song
    python tools/sjj_rs.py 1-20 136 --jobs 4      # several songs, 4 in parallel
    python tools/sjj_rs.py --all --jobs 4         # all 164 songs (those without taps are skipped and listed)
Inputs (not in the repository): data/V<version>/musicxml_<lang>/ (tools/sjj_extract.py), data/mp3/
(tools/download_mp3.py, the tap files sjjm_H_NNN_marks.txt), the jwpub file (tools/jwpub_paragraph_notes.py reads it).
"""
import argparse
import hashlib
import io
import json
import re
import sys
import time
import traceback
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import librosa
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sjjrs import arrange as AR                     # noqa: E402
from sjjrs import audio as AU                       # noqa: E402
from sjjrs import config                            # noqa: E402
from sjjrs import equivalence as EQ                 # noqa: E402
from sjjrs import jwpub_align                       # noqa: E402
from sjjrs import mp3hash                           # noqa: E402
from sjjrs import packages as PK                    # noqa: E402
from sjjrs import progress                          # noqa: E402
from sjjrs import rsxml                             # noqa: E402
from sjjrs import sections as SEC                   # noqa: E402
from sjjrs import songsel                          # noqa: E402
from sjjrs import stembass as SB                    # noqa: E402
from sjjrs import tapcheck                          # noqa: E402
from sjjrs import taphash                           # noqa: E402
from sjjrs import taps as TAPS                      # noqa: E402
from sjjrs import tapsync                           # noqa: E402
from sjjrs import variants as VR                    # noqa: E402
from sjjrs import webtext                           # noqa: E402
from sjjrs.score import SongScore, locate_song                   # noqa: E402
import bass_stem                                    # noqa: E402
import jwpub_paragraph_notes                        # noqa: E402


def parse_songs(args):
    return songsel.parse(args)


MAX_CORRECTIONS = 5          # more repaired taps than this make a song worth a listen
MIN_SHIFT_S = 0.12           # a best-fitting shift of the notes to the onsets beyond this (the onset peaks themselves lag by ~40 ms) ...
SHIFT_GAIN_PCT = 25          # ... that raises the onset hit share by this many points hints at a tapping latency


def judge(rep):
    """Traffic light from the tap evidence: ok / check, with the reasons."""
    s = rep['timing']
    why = []
    fixes = s['tap_fixes']
    if fixes['corrected'] > MAX_CORRECTIONS:
        why.append(f'{fixes["corrected"]} stray taps were corrected')
    if fixes['ritardando?']:
        why.append(f'{fixes["ritardando?"]} line end(s) tapped late (ritardando?)')
    if fixes['kept']:
        why.append(f'{fixes["kept"]} stray tap(s) could not be corrected without breaking the order')
    nh = s.get('note_onsets')
    if nh:
        for key, h in nh.items():
            if h['shift_s'] is not None and abs(h['shift_s']) >= MIN_SHIFT_S and h['shift_hit_pct'] - h['zero_hit_pct'] >= SHIFT_GAIN_PCT:
                why.append(f'{key} notes fit the onsets of the recording {h["shift_hit_pct"]}% at a shift of '
                           f'{h["shift_s"] * 1000:+.0f} ms but {h["zero_hit_pct"]}% as tapped (tapping latency?)')
    lo, hi = s['bpm_p10_p90']
    if lo and hi > 1.7 * lo:
        why.append(f'tempo varies {lo}-{hi} bpm')
    why.extend(s['log'])
    why.extend(rep.get('sections', {}).get('why', []))     # the score's section words disagree with the text labels
    return ('check' if why else 'ok'), why


# the conversion time rsxml stamps into every arrangement XML (to the minute): not a change of the content
_STAMP = re.compile(r'<lastConversionDateTime>[^<]*</lastConversionDateTime>')


def _same_text(old, new):
    return old == new or _STAMP.sub('', old) == _STAMP.sub('', new)


def write_if_changed(path, content, encoding='utf-8'):
    """Write `content` (str or bytes) to `path` unless the file already holds exactly that, so an unchanged file keeps
    its modification time; returns True when it was written. Text that differs only in the XML's
    lastConversionDateTime stamp counts as unchanged (the old file, with its old stamp, is kept)."""
    path = Path(path)
    if isinstance(content, bytes):
        if path.is_file() and path.read_bytes() == content:
            return False
        path.write_bytes(content)
        return True
    if path.is_file() and _same_text(path.read_text(encoding=encoding), content):
        return False
    path.write_text(content, encoding=encoding)
    return True


COVER_FONT_BOLD = 'arialbd.ttf'                               # the cover's bold font file
COVER_W = 512                                                 # the size of the PNG (the DLC Builder's own picture)
COVER_DDS = ((64, 'DXT1'), (128, None), (256, 'DXT1'))        # the sizes Rocksmith has; the song list shows the 128 one
                                                              # (about 3 x enlarged on a 4K screen), so that one is not
                                                              # compressed (None); the DLC Builder picks the files up
                                                              # next to the PNG (<name>64.dds, ...)
COVER_NAME_FONTS = (9.5, 9, 8.5, 8, 7.5, 7, 6.5)              # arrangement name sizes tried, in units of a 128 cover (the
                                                              # glyph widths of a small size jump, so the sizes go down to 7.5;
                                                              # 7 and 6.5 only for "melody octaves expr" in the right column)


def cover_label(key, instrument):
    """The short name of variant `key` on a cover: the instrument word dropped, `_` as a space, the plain variant
    (key == instrument) "default" (lead_expr -> "expr", bass_melody_expr -> "melody expr")."""
    if key == instrument:
        return 'default'
    return (key[len(instrument) + 1:] if key.startswith(instrument + '_') else key).replace('_', ' ')


def _cover_font(name, size):
    for candidate in (name, 'DejaVuSans-Bold.ttf', 'DejaVuSans.ttf'):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _cover_icon(img, kind, cx, cy, size, fill):
    """The icon of an instrument centred on (cx, cy): the treble clef (lead), the bass clef (bass) or a rounded
    triangle, a guitar pick (rhythm)."""
    if kind == 'rhythm':
        k, box = 4, int(size * 1.4) + 2                              # drawn 4 x larger, then scaled down: smooth edges
        layer = Image.new('L', (box * k, box * k), 0)
        r, c = size * 0.12 * k, box * k / 2
        w, top, tip = size * 0.33 * k, size * 0.30 * k, size * 0.40 * k     # the corner centres of the inset triangle
        pts = [(c - w, c - top), (c + w, c - top), (c, c + tip)]
        dl = ImageDraw.Draw(layer)
        dl.polygon(pts, fill=255)
        dl.line(pts + [pts[0], pts[1]], fill=255, width=int(2 * r), joint='curve')
        for x, y in pts:
            dl.ellipse((x - r, y - r, x + r, y + r), fill=255)
        mask = layer.resize((box, box), Image.LANCZOS)
        img.paste(Image.new('RGB', (box, box), fill), (round(cx - box / 2), round(cy - box / 2)), mask)
        return
    glyph = '\U0001D11E' if kind == 'lead' else '\U0001D122'
    ImageDraw.Draw(img).text((cx, cy), glyph, font=_cover_font('seguisym.ttf', size * 1.25), fill=fill, anchor='mm')


def _cover_wrap(d, text, font, width):
    """`text` broken at spaces into lines at most `width` wide (a single longer word stays on a line of its own)."""
    lines, cur = [], ''
    for word in text.split():
        t = (cur + ' ' + word).strip()
        if d.textlength(t, font=font) > width and cur:
            lines.append(cur)
            cur = word
        else:
            cur = t
    return lines + [cur]


def cover_name_lines(d, text, width, u=1.0):
    """(font size in units, lines) of an arrangement name: the largest of COVER_NAME_FONTS at which the name, broken at
    its spaces, fits `width` units (u = pixels per unit) in two lines (the smallest size when none does)."""
    for size in COVER_NAME_FONTS:
        lines = _cover_wrap(d, text, _cover_font(COVER_FONT_BOLD, size * u), width * u)
        if len(lines) <= 2 and all(d.textlength(ln, font=_cover_font(COVER_FONT_BOLD, size * u)) <= width * u for ln in lines):
            break
    return size, lines


def _draw_cover_entry(img, d, u, fgs, inst, y, entry, i, alone):
    """One arrangement of a cover row: the optional "+", the instrument icon and the name lines (see render_cover)."""
    fg, fg2 = fgs

    def font(units):
        return _cover_font(COVER_FONT_BOLD, units * u)
    x0, x1 = (4, 124) if alone else ((4, 63), (65, 124))[i]
    plus = 5 if i else 0
    units, lines = cover_name_lines(d, cover_label(entry['variant'], inst), x1 - x0 - 10.5 - plus, u)
    x = x0
    if alone:
        x = 64 - (10.5 + max(d.textlength(ln, font=font(units)) for ln in lines) / u) / 2
    if plus:
        d.text((x * u, y * u), '+', font=font(11), fill=fg2, anchor='lm')
        x += plus
    _cover_icon(img, inst, (x + 4.2) * u, y * u, 8.5 * u, fg)
    x += 10.5
    top = y - (len(lines) - 1) * 4.9
    for k, ln in enumerate(lines):
        d.text((x * u, (top + k * 9.8) * u), ln, font=font(units), fill=fg, anchor='lm')


def render_cover(size, number, title, colours, slots):
    """The cover as a size x size RGB image, laid out on a grid of 128 units (the size the song list shows, so the
    letters are drawn at the pixel size they are seen at): the number, the title (up to three lines), a rule and
    one row per instrument with its icon and the short names of its arrangements (cover_label; `slots` is
    {instrument: [main, bonus]}): the main on the left, the bonus on the right behind a "+", a lone arrangement in
    the middle. A name too wide for its column is broken into two lines (cover_name_lines)."""
    bg, fg, fg2 = colours
    u = size / 128
    img = Image.new('RGB', (size, size), bg)
    d = ImageDraw.Draw(img)

    def font(units):
        return _cover_font(COVER_FONT_BOLD, units * u)
    d.text((64 * u, 15 * u), str(number), font=font(30 if number < 100 else 27), fill=fg, anchor='mm')
    for units in (9.5, 9, 8.5, 8):                                    # the title is made smaller to fit three lines
        lines = _cover_wrap(d, title, font(units), 118 * u)
        if len(lines) <= 3:
            break
    first, step = (31, 9.2) if len(lines) > 2 else (34, 9.8)          # three lines start higher and stay clear of the rule
    for i, ln in enumerate(lines[:3]):
        d.text((64 * u, (first + i * step) * u), ln, font=font(units), fill=fg2, anchor='mm')
    d.line((10 * u, 58 * u, 118 * u, 58 * u), fill=fg2, width=max(1, round(u)))
    for inst, y in (('lead', 72), ('rhythm', 93), ('bass', 114)):
        entries = (slots.get(inst) or [])[:2]
        for i, entry in enumerate(entries):
            _draw_cover_entry(img, d, u, (fg, fg2), inst, y, entry, i, len(entries) == 1)
    return img


def _png_bytes(img):
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()


def _dds_bytes(img, compression):
    buf = io.BytesIO()
    img.save(buf, format='DDS', **({'pixel_format': compression} if compression else {}))
    return buf.getvalue()


def make_cover(path, number, title, package=None, slots=None):
    """A cover with the song number and title, so the song is easy to find in the Rocksmith list. The background
    colour (the package's colour, PK.cover_colours; default: the built-in first package) tells the packages of a song
    apart. Without `slots` a plain 512 x 512 PNG with the number. With `slots` ({instrument: [main, bonus]} of
    PK.resolve) the picture of render_cover: a 512 PNG and next to it the three DDS files Rocksmith has (COVER_DDS,
    <name>64.dds ...), each drawn at its own size. Written only when the image differs (write_if_changed)."""
    colours = PK.cover_colours(package or PK.default()['packages'][0])
    path = Path(path)
    if slots is not None:
        write_if_changed(path, _png_bytes(render_cover(COVER_W, number, title, colours, slots)))
        for size, compression in COVER_DDS:
            write_if_changed(path.with_name(f'{path.stem}{size}.dds'),
                             _dds_bytes(render_cover(size, number, title, colours, slots), compression))
        return
    bg, fg, fg2 = colours
    img = Image.new('RGB', (COVER_W, COVER_W), bg)
    d = ImageDraw.Draw(img)
    d.text((COVER_W // 2, 150), str(number), font=_cover_font(COVER_FONT_BOLD, 220 if number < 100 else 190), fill=fg,
           anchor='mm')
    f = _cover_font(COVER_FONT_BOLD, 34)
    lines = _cover_wrap(d, title, f, COVER_W - 60)
    for i, ln in enumerate(lines[:4]):
        d.text((COVER_W // 2, 300 + i * 46), ln, font=f, fill=fg2, anchor='mm')
    write_if_changed(path, _png_bytes(img))


CAPO_PARTS = ('rhythm', 'rhythm_simple', 'rhythm_finger')    # the parts whose capo the report keeps (those built)
INTRO_WORD_SECONDS = 0.18   # the intro text needs at least this long per word (Rocksmith shows the next line ahead,
                            # so a line can be read before its words are lit; 0.18 fits the whole text into the silent
                            # intro of every song but one, song 59 with its 5.4 s intro)


INTRO_GAP_LINE = rsxml.EMPTY_LINE    # an empty lyric line after the intro text


def intro_items(seg, tl, lines):
    """Vocal items [(start, end, word)] that spread the lines over the (silent) intro. `lines` are AR.intro_lines: the
    package heading, then one line per arrangement. When they do not all fit, the heading goes first (the least needed
    line: the song list shows the package too), then the arrangement lines that still do not fit are left out from the
    end (the first one always stays). An empty line closes them: Rocksmith shows the next lyric line under the current
    one, so without it the last line of the arrangements and the first sung line stood together as one block of text."""
    words = []
    for line in lines:
        ws = AR.rs_text(line).split()
        words.append([w + ('+' if i == len(ws) - 1 else '') for i, w in enumerate(ws)])
    start, span = seg.pos + 0.5, max(1.0, seg.length - 1.5)
    per_q = (tl.t(seg.pos + seg.length) - tl.t(seg.pos)) / seg.length          # seconds per quarter
    room = int(span * per_q / INTRO_WORD_SECONDS)
    if len(words) > 1 and sum(map(len, words)) > room:
        words = words[1:]
    keep, used = [], 0
    for i, ws in enumerate(words):
        if i and used + len(ws) > room:
            break
        keep += ws
        used += len(ws)
    keep.append(INTRO_GAP_LINE)
    step = span / len(keep)
    return [(start + k * step, start + (k + 0.9) * step, w) for k, w in enumerate(keep)]


def _verse_items(plan, pn, song):
    """The vocal items (start, end, text) of the verse segments and the positions of the blank lines: one lyric line
    per jwpub paragraph, an empty line between verses and before a refrain."""
    items, blank_at = [], set()
    for seg in plan.segments:
        if seg.kind != 'verse':
            continue
        starts, blank = AR.paragraph_breaks(pn['lines'], seg.verse, song.has_repeat)
        if items:                                       # the first line of every further verse segment
            blank.add(next((q for q in starts if seg.a <= q < seg.b), float(seg.a)))
        blank_at |= {seg.pos + float(q - seg.a) for q in blank if seg.a <= q < seg.b}
        items.extend((seg.pos + float(s - seg.a), seg.pos + float(min(e, seg.b) - seg.a), text)
                     for s, e, text in AR.vocals_for_verse(song, seg.verse, starts or None) if seg.a <= s < seg.b)
    return items, blank_at


def _write_beatmap(path, tl):
    write_if_changed(path, 'beat;bar;time_in_recording;time_in_rocksmith_ogg\n' + ''.join(
        f'{k + 1};{m};{t - tl.shift:.3f};{t:.3f}\n' for k, (t, m) in enumerate(tl.ebeats())))


def _check_audio_complete(out, n, parts):
    """True when every check mp3 of the song exists: a refresh then has nothing to make from the recording."""
    return all((out / f'{n:03d}_check_{k}.mp3').exists() for k in ('recording', *parts, 'vocals'))


def _write_check_audio(out, n, parts, y22, sr, tl, items_check, only_missing=False):
    """The check mp3 of the recording, of every part and of the vocals; with `only_missing` (a refresh after a package
    change) only those that do not exist yet."""
    recording = out / f'{n:03d}_check_recording.mp3'
    if not (only_missing and recording.exists()):
        AU.encode(recording, AU.check_recording(y22), sr, 'mp3')
    todo = [k for k in parts if not (only_missing and (out / f'{n:03d}_check_{k}.mp3').exists())]
    vocals = not (only_missing and (out / f'{n:03d}_check_vocals.mp3').exists())
    if not todo and not vocals:
        return
    clicks = AU.click_track(tl, sr, len(y22))      # identical for every part: computed once
    for key in todo:
        mix = AU.check_part(sr, tl, parts[key], len(y22), clicks=clicks)
        AU.encode(out / f'{n:03d}_check_{key}.mp3', mix, sr, 'mp3')
    if vocals:
        mix = AU.check_vocals(sr, tl, items_check, len(y22), clicks=clicks)
        AU.encode(out / f'{n:03d}_check_vocals.mp3', mix, sr, 'mp3')


def _onset_parts(parts):
    """{'lead': variant, 'bass': variant}: the parts whose notes _note_hits compares with the recording, the first
    variant of each the song has ('lead' unless the packages do not build it; the onsets are the same in every bass
    variant). An instrument without a part is left out: the packages may list only variants this song cannot have."""
    first = {'lead': next((k for k in VR.of('lead') if k in parts), None),
             'bass': next((k for k in AR.BASS_VARIANTS if k in parts), None)}
    return {inst: k for inst, k in first.items() if k}


def _note_hits(plan, parts, y22, sr):
    from sjjrs.rsxml import seg_events
    note_hits = {}
    for key, pk in _onset_parts(parts).items():
        ts = [float(plan.time_at(ps)) for _, _, ps, _ in seg_events(parts[pk].notes, plan, lambda x: x.start, lambda x: x.end)]
        note_hits[key] = tapcheck.check_notes(y22, ts, sr)
    return note_hits


def _instrument_texts(parts, tl, song, n, lang, data, song_sections=None):
    """{variant: the XML text of its part}; a variant that asks for sections (Variant.sections) gets `song_sections`."""
    jw = config.load()['jwpub']
    book = jwpub_align.book_names(data / jw['dir'] / jw['file_pattern'].format(lang=lang))
    texts = {}
    for key, part in parts.items():
        v = VR.VARIANTS[key]
        # DLC Builder takes a package's priorities from its project, not from these flags (Rocksmith2014.NET reads
        # them only when an XML is added to a project by hand), so one file serves every package that uses it
        rep, bonus = AR.SLOT_FLAGS[v.xml_slot or part.info.get('slot', 'main')]
        texts[key] = rsxml.instrument_xml(part, tl, song, n, song.title, VR.ARRANGEMENT_NAMES[v.instrument],
                                          v.instrument, rep, bonus, book, song_sections if v.sections else None)
    return texts


def drop_equivalent(texts, keep_all=False):
    """{dropped variant: the kept one} of the arrangement XML texts {variant: text}: of every class of equivalent
    arrangements (sjjrs.equivalence) only the first in registry order is kept (none dropped when `keep_all`, the
    --all-variants analysis run). Computed from what was just written, never from a stored table."""
    if keep_all:
        return {}
    return EQ.dropped({k: _text_key(t) for k, t in texts.items()})


def _text_key(text):
    """The equivalence key of an arrangement XML text; a text that is no XML is compared as it is."""
    try:
        return EQ.key_of_root(ET.fromstring(text))
    except ET.ParseError:
        return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _write_instruments(out, n, parts, tl, song, lang, data, song_sections=None, keep_all=False):
    """One NNN_<key>.xml per part that is not dropped as equivalent to another (drop_equivalent(); returns {dropped:
    kept}, whose XML and check audio are removed)."""
    texts = _instrument_texts(parts, tl, song, n, lang, data, song_sections)
    dropped = drop_equivalent(texts, keep_all)
    parts = {k: p for k, p in parts.items() if k not in dropped}
    for stale in [*out.glob(f'{n:03d}_bass*.xml'), *out.glob(f'{n:03d}_check_bass*.mp3')]:   # variants of an earlier run
        if stale.stem.removeprefix(f'{n:03d}_').removeprefix('check_') not in parts:   # (a --no-check-audio run
            stale.unlink()                                                             # keeps the made ones' audio)
    for key in VR.VARIANTS.keys() - parts.keys():       # a variant the package configuration no longer builds
        for stale in (out / f'{n:03d}_{key}.xml', out / f'{n:03d}_check_{key}.mp3'):
            stale.unlink(missing_ok=True)
    for key in parts:
        write_if_changed(out / f'{n:03d}_{key}.xml', texts[key])
    return dropped


def _write_vocals(out, n, items, packages, plan, tl, lang, details=None, tones=None):
    """One vocals file per package of `packages` [(package, its resolved slots)]; returns the items of the first one
    (for the check audio) and the syllable count. `details`: the song's own intro details, `tones`: the tone catalogue
    (labels of a variant standing twice; see AR.intro_lines). The vocals of packages that no longer exist are removed."""
    keep = {AR.vocals_file(n, package['folder']) for package, _ in packages}
    for stale in out.glob(f'{n:03d}_vocals*.xml'):
        if stale.name not in keep:
            stale.unlink()
    items_check = None
    n_vocals = 0
    for package, slots in packages:                 # the silent intro tells what the arrangements of the package are
        intro = [it for seg in plan.segments if seg.kind == 'intro' and seg.muted
                 for it in intro_items(seg, tl, AR.intro_lines(package, slots, lang, details, tones))]
        vtext, n_vocals = rsxml.vocals_xml(items + intro, tl)
        write_if_changed(out / AR.vocals_file(n, package['folder']), vtext)
        if items_check is None:
            items_check = items + intro
    return items_check, n_vocals


def _cover_key(n, title, package, slots):
    """A hash of everything the picture of a cover shows (the drawing code is an input of the song, code_hash)."""
    shown = [n, title, PK.cover_colours(package), slots]
    return hashlib.sha256(json.dumps(shown, sort_keys=True, default=str).encode('utf-8')).hexdigest()


def _write_covers(out, n, title, packages, made=None):
    """One cover per package of `packages` ((package dict, its resolved slots) pairs), in the package's colour and
    with its arrangements; the covers of packages that no longer exist are removed. Returns {file name: _cover_key};
    a cover whose key is the one in `made` (the stored keys, for a refresh) and whose files exist is not drawn again."""
    names = [AR.package_file(n, 'cover', package['folder'], 'png') for package, _ in packages]
    for stale in out.glob(f'{n:03d}_cover*.*'):                         # packages of an earlier run
        if stale.suffix in ('.png', '.dds') and re.sub(r'(64|128|256)\.dds$', '.png', stale.name) not in names \
                and stale.name not in names:
            stale.unlink()
    keys = {}
    for name, (package, slots) in zip(names, packages):
        keys[name] = _cover_key(n, title, package, slots)
        files = [out / name, *(out / f'{Path(name).stem}{size}.dds' for size, _ in COVER_DDS)]
        if (made or {}).get(name) != keys[name] or not all(f.exists() for f in files):
            make_cover(out / name, n, title, package, slots)
    return keys


_PACKAGES = None


def package_config():
    """The effective package configuration (sjjrs.packages.load: the user file or the built-in default); loaded once
    per process."""
    global _PACKAGES
    if _PACKAGES is None:
        _PACKAGES = PK.load()
    return _PACKAGES


_CODE_HASH = None


def code_hash():
    """One sha256 over the code the output depends on (this file, score2bass, jwpub_paragraph_notes, sjjrs/*.py);
    computed once per process. The package configuration is an input of its own (input_fingerprint's `packages`)."""
    global _CODE_HASH
    if _CODE_HASH is None:
        here = Path(__file__).resolve().parent
        h = hashlib.sha256()
        for f in sorted([here / 'sjj_rs.py', here / 'score2bass.py', here / 'jwpub_paragraph_notes.py', here / 'bass_stem.py',
                         *(here / 'sjjrs').glob('*.py')], key=lambda f: f.name):
            if f.exists():
                h.update(f.name.encode() + b'|' + f.read_bytes())
        _CODE_HASH = h.hexdigest()
    return _CODE_HASH


def _jwpub_files(lang, data):
    cfg = config.load()
    return {l: Path(data) / cfg['jwpub']['dir'] / cfg['jwpub']['file_pattern'].format(lang=l)
            for l in dict.fromkeys((lang, TAPS.REC_LANG))}


def stem_grid(song, plan, tl, folder, n):
    """The recording's bass stem per virtual beat and half beat (stembass.virtual_grid) on the song's tapped beat grid,
    or None when the recording has no up-to-date stem (tools/bass_stem.py; the bass_stem variant is then not made)."""
    points = bass_stem.song_beats(folder, TAPS.REC_LANG, n, [t - tl.shift for t, _ in tl.ebeats()])
    if points is None:
        return None
    return SB.virtual_grid(AR.stem_beats(song), plan.segments, tl.beat_positions(), points)


def pick_direction_song(n):
    """True for the one song whose lead_expr gets pick directions (config rocksmith.pick_direction_song, default
    none: an experiment to look at in the game before anything else uses it, analysis 6 / item 11)."""
    return config.load().get('rocksmith', {}).get('pick_direction_song') == n


def bass_short_scale_setting(value=None):
    """Whether the user's bass has a short scale: the run's `--bass-short-scale` (`value` True), else the config
    `rocksmith.bass_short_scale` (default false)."""
    return bool(value) or bool(config.load().get('rocksmith', {}).get('bass_short_scale', False))


def recording_beat_seconds(song, tl):
    """Seconds per beat of the recording (the tap plan's median beat over the sung part, rsxml.Timeline.beat_seconds),
    else the score's fallback `song.beat_seconds` (its tempo mark or None). It is derived from the taps, the recording
    and the score alone, which input_fingerprint already hashes, so it needs no entry of its own there."""
    measured = tl.beat_seconds()
    return measured if measured is not None else song.beat_seconds


def input_fingerprint(n, lang, data, marks, xml, mp3, audio, check_audio, bass_short_scale=False, all_variants=False):
    """name -> sha256 of everything a song's output depends on (files that do not exist are left out); `packages` is
    the hash of the effective package configuration (a change of it alone only refreshes the song, process_song)."""
    files = {'taps': marks, 'musicxml': xml, 'recording': mp3, 'text': webtext.cache_path(data, lang, n),
             'bass_stem': bass_stem.stem_path(Path(data) / 'mp3', TAPS.REC_LANG, n),
             'extraction_report': Path(str(xml)).parent / ('report_lead.json' if n in config.LEAD_SHEETS else 'report.json')}
    inputs = {}
    for name, f in {**files, **{f'jwpub_{l}': f for l, f in _jwpub_files(lang, data).items()}}.items():
        if Path(str(f)).is_file():
            inputs[name] = taphash.sha256(f)
    inputs['code'] = code_hash()
    inputs['packages'] = PK.config_hash(package_config())
    if pick_direction_song(n):                          # only then, so the other songs' stored inputs stay as they were
        inputs['pick_direction'] = True
    if bass_short_scale:                                # likewise: the default leaves every stored report current
        inputs['bass_short_scale'] = True
    if all_variants:                                    # likewise (--all-variants writes more XMLs than the packages use)
        inputs['all_variants'] = True
    inputs['audio'] = bool(audio)
    inputs['check_audio'] = bool(check_audio)
    return inputs


def _outputs_exist(out, n, audio, check_audio):
    need = [f'{n:03d}_lead.xml'] + ([f'{n:03d}.ogg'] if audio else []) + (
        [f'{n:03d}_check_recording.mp3', f'{n:03d}_check_lead.mp3'] if check_audio else [])
    return all((out / f).exists() for f in need)


def _stored_report(stored, out, n, audio, check_audio):
    """The stored report when it can be read and its outputs exist, else None."""
    if not (stored.exists() and _outputs_exist(out, n, audio, check_audio)):
        return None
    try:
        return json.loads(stored.read_text(encoding='utf-8'))
    except ValueError:
        return None


def _stored_if_current(stored, inputs, out, n, audio, check_audio):
    """The stored report (with `skipped` set) when it was made from the same `inputs` and its outputs exist, else None."""
    old = _stored_report(stored, out, n, audio, check_audio)
    if old is None or old.get('inputs') != inputs:
        return None
    old['skipped'] = True
    return old


def _without_packages(inputs):
    return {k: v for k, v in inputs.items() if k != 'packages'}


def only_packages_changed(old_inputs, inputs):
    """True when the stored inputs `old_inputs` differ from `inputs` in the package configuration's hash alone."""
    if not isinstance(old_inputs, dict) or old_inputs.get('packages') in (None, inputs.get('packages')):
        return False
    return _without_packages(old_inputs) == _without_packages(inputs)


def _load_signals(mp3, audio):
    """(y44, y22, sr): with `audio` the recording is decoded once, the 44.1 kHz stereo for the ogg and the analysis
    signal derived from it; otherwise y44 is None and only the analysis signal is loaded."""
    if audio:
        y44 = AU.load_stereo(str(mp3))
        sr = tapcheck.SR
        return y44, librosa.resample(librosa.to_mono(y44), orig_sr=44100, target_sr=sr), sr
    y22, sr = librosa.load(str(mp3), sr=tapcheck.SR, mono=True)
    return None, y22, sr


UNPLAYED_WHY = 'in no package (add them to one): '


def dropped_text(r):
    """The song's equivalent arrangements that were not made, 'dropped -> kept, ...' ('' when none)."""
    return ', '.join(f'{d} -> {k}' for d, k in (r.get('dropped') or {}).items())


def _add_warnings(rep, cfg, parts, dropped, all_variants, tp, mp3):
    """Turn the report's status to 'check' (with the reason in `why`) for unplayed arrangements, mapped taps and a changed mp3."""
    unplayed = [] if all_variants else PK.unplayed(cfg, parts, dropped)
    if unplayed:                                # a unique arrangement no package of the song plays
        rep['status'] = 'check'
        rep['why'].append(UNPLAYED_WHY + ', '.join(unplayed))
    if tp.mapped:
        rep['status'] = 'check'
        rep['why'].append(TAPS.MAPPED_WHY)
    changed = mp3hash.warning(mp3)
    if changed:
        rep['status'] = 'check'
        rep['why'].insert(0, changed)


def process_song(n, lang='H', data='data', out_root='data/rs', audio=True, check_audio=True,
                 marks_root=None, gen=None, force=False, bass_short_scale=None, all_variants=False):
    """`data` is the downloads root (recordings, tap files, jwpub); `gen` is the program's own generated-files
    root the MusicXML lives under (default data/V<version>, see sjjrs.config.gen_dir). Unless `force`, a song whose
    inputs (`rep['inputs']`) equal those of its stored report and whose output files exist is not regenerated:
    the stored report comes back with `skipped` set (in memory only). When only the package configuration changed
    (only_packages_changed), the song is refreshed: the ogg is not written again, only missing check audio and new or
    changed covers are made, and what was measured on the recording comes from the stored report, so the recording is
    only decoded for a missing check audio; the report then has `refreshed` set. With `all_variants` every registry variant the song can have is built and
    written, whatever the package configuration lists (for the analysis of tools/duplicate_arrangements.py)."""
    t0 = time.time()
    data, out_root = Path(data), Path(out_root)
    gen = Path(gen) if gen else data / f'V{config.version()}'
    marks = TAPS.marks_path(marks_root or data / 'mp3', TAPS.REC_LANG, n)
    if not marks.exists():
        return {'number': n, 'status': 'no-taps', 'why': [f'no tap file {marks.name}']}
    xml, report = locate_song(gen, lang, n)
    mp3 = TAPS.recording_path(data / 'mp3', TAPS.REC_LANG, n)
    out = out_root / lang / f'{n:03d}'
    short = bass_short_scale_setting(bass_short_scale)
    inputs = input_fingerprint(n, lang, data, marks, xml, mp3, audio, check_audio, short, all_variants)
    stored = out / f'{n:03d}_report.json'
    refresh, old = False, None
    if not force:
        old = _stored_if_current(stored, inputs, out, n, audio, check_audio)
        if old:
            return old
        old = _stored_report(stored, out, n, audio, check_audio)
        refresh = old is not None and only_packages_changed(old.get('inputs'), inputs)
    song = SongScore(xml, report)
    out.mkdir(parents=True, exist_ok=True)
    pn = jwpub_paragraph_notes.cached_paragraph_notes(n, lang, data, out_root / lang, gen)
    reference = None if lang == TAPS.REC_LANG else (
        lambda: jwpub_paragraph_notes.cached_paragraph_notes(n, TAPS.REC_LANG, data, out_root / TAPS.REC_LANG, gen))
    tp = TAPS.load_taps(n, pn, marks, reference)
    signal = old.get('signal') if refresh else None      # what the plan needs of the recording, measured by an earlier run
    y44 = y22 = sr = None
    if signal is None:
        y44, y22, sr = _load_signals(mp3, audio)
        signal = {'seconds': len(y22) / sr, 'active_start': float(tapcheck.active_start(y22, sr))}
    plan = tapsync.plan_from_taps(song, pn, tp.taps, signal['seconds'], signal['active_start'], tp.fixes)
    tl = rsxml.Timeline(song, plan)
    song.stem_grid = stem_grid(song, plan, tl, data / 'mp3', n)
    song.pick_direction = pick_direction_song(n)
    song.bass_short_scale = short
    song.beat_seconds = recording_beat_seconds(song, tl)       # the tempo-dependent builders (rhythm_ska)

    cfg = package_config()
    listed = set(VR.VARIANTS) if all_variants else PK.used(cfg)   # else only the variants some package lists
    built = {k: v.build(song) for k, v in VR.VARIANTS.items()
             if v.instrument != 'bass' and k in listed and v.available(song)}
    parts = {**{k: p for k, p in built.items() if p is not None},     # a builder's None: the song cannot have it
             **AR.bass_parts(song, cfg=cfg, everything=all_variants)}            # the basses are built together (bass_parts drops and slots them)
    song_sections, sec_source, sec_why = SEC.song_sections(song, pn['lines'], webtext.load(data, lang, n))
    dropped = _write_instruments(out, n, parts, tl, song, lang, data, song_sections, keep_all=all_variants)
    parts = {k: p for k, p in parts.items() if k not in dropped}       # an equivalent arrangement is not made at all
    items, blank_at = _verse_items(plan, pn, song)
    items = AR.add_gap_lines(sorted(items), blank_at, rsxml.EMPTY_LINE)
    resolved = PK.resolve(cfg, parts, dropped)
    packages = [(p, resolved[p['id']]) for p in cfg['packages'] if p['id'] in resolved]
    details = {k: p.info['intro'] for k, p in parts.items() if 'intro' in p.info}
    items_check, n_vocals = _write_vocals(out, n, items, packages, plan, tl, lang, details, cfg['tones'])
    _write_beatmap(out / f'{n:03d}_beatmap.csv', tl)
    covers = _write_covers(out, n, song.title, packages, old.get('covers') if refresh else None)
    onset_parts = _onset_parts(parts)
    same_onsets = refresh and old.get('onset_parts') == onset_parts
    need_check = check_audio and not (refresh and _check_audio_complete(out, n, parts))
    if y22 is None and (need_check or not same_onsets):
        y44, y22, sr = _load_signals(mp3, audio)
    if audio and not refresh:                   # a refresh keeps the ogg: the recording and the timing are the same
        AU.rocksmith_ogg(out / f'{n:03d}.ogg', str(mp3), tl.shift, y=y44)
    if need_check:
        _write_check_audio(out, n, parts, y22, sr, tl, items_check, only_missing=refresh)
    plan.report['note_onsets'] = old['timing']['note_onsets'] if same_onsets else _note_hits(plan, parts, y22, sr)
    rep = {'number': n, 'title': song.title, 'lang': lang, 'seconds': round(time.time() - t0, 1),
           'timing': plan.report,
           'structure': [(s.kind, s.verse, float(s.a), float(s.b)) for s in plan.segments],
           'rocksmith_shift_s': round(tl.shift, 3), 'time_signature': song.first_ts, 'pickup': float(song.pickup),
           'parts': {k: p.info for k, p in parts.items()}, 'dropped': dropped, 'vocal_syllables': n_vocals,
           'capo': {k: parts[k].capo for k in CAPO_PARTS if k in parts},
           'marks_sha256': taphash.sha256(marks), 'inputs': inputs,
           'signal': signal, 'onset_parts': onset_parts, 'covers': covers,
           'sections': {'source': sec_source, 'list': [(float(q), name) for q, name in song_sections], 'why': sec_why}}
    rep['intro_silent'] = any(seg.muted for seg in plan.segments)
    if refresh:
        rep['refreshed'] = True
    rep['status'], rep['why'] = judge(rep)
    _add_warnings(rep, cfg, parts, dropped, all_variants, tp, mp3)
    (out / f'{n:03d}_report.json').write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=float), encoding='utf-8')
    return rep


def _worker(a):
    n, kw = a
    try:
        return process_song(n, **kw)
    except Exception:
        # a report of an earlier successful run must not outlive the failure (make_all.generated_songs looks for it)
        (Path(kw['out_root']) / kw['lang'] / f'{n:03d}' / f'{n:03d}_report.json').unlink(missing_ok=True)
        return {'number': n, 'status': 'error', 'why': [traceback.format_exc(limit=3)[-600:]]}


def structure_text(r):
    return ' + '.join(f"{k[0]}{'' if not v else v}" for k, v, a, b in r['structure'])


def capo_text(r, sep=' / '):
    """The capos of the full and the simple rhythm; '-' for one the package configuration does not build."""
    return sep.join(str(r['capo'].get(k, '-')) for k in ('rhythm', 'rhythm_simple'))


def onset_text(s):
    nh = s.get('note_onsets') or {}
    return '/'.join(f"{nh[k]['hit_pct']}" for k in ('lead', 'bass') if k in nh) + (
        f"/{nh['lead']['random_pct']}%" if 'lead' in nh else '') + (
        f" (shift {nh['lead']['shift_s'] * 1000:+.0f} ms)" if 'lead' in nh and nh['lead']['shift_s'] else '')


def write_summary(reports, out_root, lang):
    reports = sorted(reports, key=lambda r: r['number'])
    d = Path(out_root) / lang
    d.mkdir(parents=True, exist_ok=True)
    (d / 'summary.json').write_text(json.dumps(reports, ensure_ascii=False, indent=1, default=float), encoding='utf-8')
    lines = ['| # | title | status | structure | taps fixed | note onsets lead/bass/chance | bpm | capo rhythm / simple | '
             'dropped (equivalent -> kept) | notes |',
             '|---|---|---|---|---|---|---|---|---|---|']
    for r in reports:
        if r['status'] in ('error', 'no-taps'):
            lines.append(f"| {r['number']} | | **{r['status']}** | | | | | | | {r['why'][0][-120:]} |")
            continue
        s = r['timing']
        fx = s['tap_fixes']
        lines.append(f"| {r['number']} | {r['title']} | {r['status']} | {structure_text(r)} | "
                     f"{fx['corrected']}c {fx['removed']}r {fx['ritardando?']}rit | {onset_text(s)} | {s['bpm_median']} | "
                     f"{capo_text(r)} | {dropped_text(r)} | {'; '.join(r['why'])} |")
    (d / 'summary.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    write_index(reports, out_root, lang)
    write_results(reports, out_root, lang)


def write_results(reports, out_root, lang):
    """RESULTS.md: how every song turned out - good, to check, no taps yet, failed."""
    reps = sorted((r for r in reports if r['status'] in ('ok', 'check')), key=lambda r: r['number'])
    errs = [r for r in reports if r['status'] == 'error']
    notaps = sorted(r['number'] for r in reports if r['status'] == 'no-taps')
    good = [r for r in reps if r['status'] == 'ok']
    check = [r for r in reps if r['status'] == 'check']

    def row(r, why=True):
        s = r['timing']
        extra = f" | {'; '.join(r['why'])}" if why else ''
        return (f"| {r['number']} | {r['title']} | {structure_text(r)} | {s['n_taps']} | {onset_text(s)} | "
                f"{s['bpm_median']} | {capo_text(r)}{extra} |")
    head = '| # | title | structure | taps | note onsets lead/bass/chance | bpm | capo full / simple |'
    sep = '|---|---|---|---|---|---|---|'
    lines = [f'# Results of the Rocksmith generation ({lang}, {len(reports)} songs)', '',
             f'* **{len(good)} songs are good**: the taps needed (almost) no repair and the notes fall on onsets of the recording.',
             f'* **{len(check)} songs need a listen** (see the reasons).',
             f'* {len(notaps)} songs have no tap file yet: {notaps or "none"}.',
             f'* {len(errs)} songs failed.', '',
             'Structure: `i` intro (always silent: the bars and beat lines are there, no notes; the lyrics say "no intro"), '
             '`v1` verse 1. Taps fixed: `c` corrected, `r` extra tap removed, `rit` possible ritardando left as tapped. '
             'Note onsets: share of the lead / bass notes within 50 ms of an onset of the recording, against random times. '
             'Capo: the suggestion for the rhythm part with the printed chords / with plain triads.', '',
             '## How the status is decided',
             '* **taps**: the time of every note is a hand tap (the tap window of the GUI or the Android app); stray taps '
             'are repaired from their neighbours (sjjrs/tap_fix.py). Many corrections, an uncorrectable tap or a late line end make a song "check".',
             '* **note onsets**: the notes of the parts should fall on onsets of the recording clearly more often than random '
             'times; a large median offset hints at a tapping latency.',
             '* **tempo spread** and long gaps between verses (an interlude?) are reported.', '',
             f'## Good ({len(good)})', '', head, sep] + [row(r, False) for r in good]
    lines += ['', f'## To check ({len(check)})', '', head + ' notes |', sep + '---|'] + [row(r) for r in check]
    if errs:
        lines += ['', '## Failed', ''] + [f"* {r['number']}: {r['why'][0][-200:]}" for r in errs]
    caps = [r['number'] for r in reps if r['capo'].get('rhythm') or r['capo'].get('rhythm_simple')]
    lines += ['', '## Other notes', '',
              f'* {len(caps)} songs have a capo suggestion in at least one rhythm part (the number is in the tables and in '
              'the `<capo>` element of the XML).',
              '* The check MP3 files are synthesized: they are only for judging the timing. In the browser `index.html` has players.',
              '* Not verified in DLC Builder / Rocksmith yet: the capo encoding (open string 0, fretted notes absolute), two Rhythm '
              'arrangements in one song, the strumming feel.']
    (Path(out_root) / lang / 'RESULTS.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


INDEX_LABELS = {'rhythm_simple': 'simple', 'rhythm_power': 'power', 'rhythm_finger': 'finger'}
OLD_REPORT_PARTS = ('lead', 'rhythm', 'rhythm_simple', 'rhythm_power', 'rhythm_finger', 'bass')   # a report without 'parts'


def index_parts(r):
    """(key, label) of the check-audio players of a song in index.html: every variant the song's report lists, in the
    registry's order (lead, rhythm, bass variants), then the vocals."""
    made = r.get('parts') or OLD_REPORT_PARTS
    return [*((k, INDEX_LABELS.get(k, k.replace('_', ' '))) for k in VR.VARIANTS if k in made), ('vocals', 'vocals')]


def write_index(reports, out_root, lang):
    """index.html: every song with its status and audio players for the check files."""
    import html
    rows = []
    colors = {'ok': '#2e7d32', 'check': '#ef6c00', 'error': '#c62828', 'no-taps': '#777'}
    for r in sorted(reports, key=lambda r: r['number']):
        n = r['number']
        pn_path = Path(out_root) / lang / f'{n:03d}' / f'{n:03d}_paragraph_notes.json'
        pn_link = (f'<br><a href="{n:03d}/{n:03d}_paragraph_notes.json">paragraph notes</a>'
                  if pn_path.exists() else '')
        if r['status'] in ('error', 'no-taps'):
            rows.append(f'<tr><td>{n}{pn_link}</td><td colspan="7" style="color:{colors[r["status"]]}">'
                       f'{r["status"]}: {html.escape(r["why"][0][-200:])}</td></tr>')
            continue
        s = r['timing']
        folder = Path(out_root) / lang / f'{n:03d}'
        players = ''.join(
            f'<div class="p">{lab}<br><audio controls preload="none" src="{n:03d}/{n:03d}_check_{key}.mp3"></audio></div>'
            for key, lab in index_parts(r) if (folder / f'{n:03d}_check_{key}.mp3').exists())
        if (folder / f'{n:03d}_check_recording.mp3').exists():     # the arrangement previews do not hold the recording
            players = (f'<div class="p">recording<br><audio controls preload="none" '
                       f'src="{n:03d}/{n:03d}_check_recording.mp3"></audio></div>{players}')
        players = players or 'no check audio (made with --no-check-audio)'
        fx = s['tap_fixes']
        rows.append(
            f'<tr><td><a href="{n:03d}/{n:03d}_report.json">{n}</a>{pn_link}</td><td>{html.escape(r["title"])}</td>'
            f'<td style="color:{colors[r["status"]]};font-weight:bold">{r["status"]}</td>'
            f'<td>{structure_text(r)}<br>taps fixed {fx["corrected"]}c {fx["removed"]}r {fx["ritardando?"]}rit, '
            f'note onsets {onset_text(s)}<br>{s["bpm_median"]} bpm, capo {capo_text(r)}</td>'
            f'<td>{players}</td><td>{html.escape(dropped_text(r))}</td>'
            f'<td>{html.escape("; ".join(r["why"]))}</td></tr>')
    doc = ('<!doctype html><meta charset="utf-8"><title>Rocksmith check</title>'
           '<style>body{font:14px sans-serif;margin:16px}td,th{border-bottom:1px solid #ccc;padding:4px 8px;vertical-align:top}'
           '.p{display:inline-block;margin-right:6px;font-size:11px}audio{height:28px;width:150px}</style>'
           f'<h2>Rocksmith arrangements ({lang}): {len(reports)} songs</h2>'
           '<p>Listen to the check files per song (recording + metronome + the synthesized part). '
           'Start with the songs marked <b>check</b>.</p>'
           '<table><tr><th>#</th><th>title</th><th>status</th><th>timing</th><th>check audio</th><th>dropped (equivalent -&gt; kept)</th><th>notes</th></tr>'
           + ''.join(rows) + '</table>')
    (Path(out_root) / lang / 'index.html').write_text(doc, encoding='utf-8')


def _disk_reports(out, lang):
    """The reports on disk; those of an older pipeline version (no 'timing') are ignored."""
    return [r for r in (json.loads(p.read_text(encoding='utf-8')) for p in sorted((Path(out) / lang).glob('*/*_report.json')))
            if 'timing' in r]


def _build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('songs', nargs='*', help='song numbers or ranges, e.g. 136 1-20')
    ap.add_argument('--all', action='store_true', help='all songs 1-164 (152-164 are lead sheets)')
    ap.add_argument('--lang', default='H', help='edition of the score and the lyrics (H or E)')
    ap.add_argument('--data', default='data', help='downloads root (recordings, tap files, jwpub)')
    ap.add_argument('--gen', default=None, help='generated-files root the MusicXML lives under '
                    '(default <data>/V<version>, see sjjrs.config.gen_dir)')
    ap.add_argument('--out', default=None, help='default <gen>/rs')
    ap.add_argument('--marks-root', default=None, help='folder of the tap files sjjm_<lang>_<NNN>_marks.txt (default <data>/mp3)')
    ap.add_argument('--jobs', type=int, default=config.default_jobs())
    ap.add_argument('--no-audio', action='store_true', help='skip the Rocksmith OGG')
    ap.add_argument('--no-check-audio', action='store_true', help='skip the check MP3 files')
    ap.add_argument('--force', action='store_true', help='regenerate songs whose inputs did not change')
    ap.add_argument('--summary', action='store_true', help='only rebuild summary.md / summary.json / index.html from the existing reports')
    ap.add_argument('--bass-short-scale', action='store_true', help='the bass has a short scale: a four-fret hand '
                    'span in the low positions of the bass parts (default: rocksmith.bass_short_scale of the settings file)')
    ap.add_argument('--all-variants', action='store_true', help='build every registry variant the song can have, '
                    'whatever the package configuration lists (for tools/duplicate_arrangements.py)')
    return ap


def _progress(done, total, report):
    """Tells the window how many songs are finished (nothing when it is run from the command line)."""
    progress.report(done / total, f"song {report['number']} ({done}/{total})")


def _run_songs(songs, kw, jobs):
    """Build the songs (in a process pool when jobs > 1), print one line per finished song, return the reports."""
    reports = []
    if jobs > 1:
        AU.warm_numba()
        with ProcessPoolExecutor(jobs) as ex:
            results = ex.map(_worker, [(n, kw) for n in songs])
            for r in results:
                reports.append(r)
                print(_line(r), flush=True)
                _progress(len(reports), len(songs), r)
    else:
        for n in songs:
            r = _worker((n, kw))
            reports.append(r)
            print(_line(r), flush=True)
            _progress(len(reports), len(songs), r)
    return reports


def main():
    ap = _build_parser()
    a = ap.parse_args()
    gen = a.gen or str(Path(a.data) / f'V{config.version()}')
    out = a.out or str(Path(gen) / 'rs')
    if a.summary:
        reps = _disk_reports(out, a.lang)
        write_summary(reps, out, a.lang)
        print(f'summary of {len(reps)} songs written to {Path(out) / a.lang}')
        return 0
    try:
        songs = list(config.ALL_SONGS) if a.all else parse_songs(a.songs)
    except ValueError as e:
        ap.error(str(e))
    if not songs:
        ap.error('give song numbers or --all')
    kw = {'lang': a.lang, 'data': a.data, 'out_root': out, 'audio': not a.no_audio, 'check_audio': not a.no_check_audio,
              'marks_root': a.marks_root, 'gen': gen, 'force': a.force,
          'bass_short_scale': a.bass_short_scale or None, 'all_variants': a.all_variants}
    t0 = time.time()
    reports = _run_songs(songs, kw, a.jobs)
    on_disk = _disk_reports(out, a.lang)
    failed = {r['number'] for r in reports if r['status'] == 'error'}
    on_disk = [r for r in on_disk if r['number'] not in failed]     # a result of this run wins over an old report
    have = {r['number'] for r in on_disk}
    notes = [r for r in reports if r['status'] == 'error' or (r['status'] == 'no-taps' and r['number'] not in have)]
    write_summary(on_disk + notes, out, a.lang)
    chk = [r['number'] for r in reports if r['status'] == 'check']
    err = [r['number'] for r in reports if r['status'] == 'error']
    skipped = [r['number'] for r in reports if r['status'] == 'no-taps']
    n_done = sum(1 for r in reports if r['status'] in ('ok', 'check'))
    unchanged = sum(1 for r in reports if r.get('skipped'))
    print(f'\n{n_done} songs in {time.time() - t0:.0f} s; check: {chk}; error: {err}; without taps (skipped): {skipped}; unchanged: {unchanged}')
    return 1 if err else 0


def _line(r):
    if r['status'] in ('error', 'no-taps'):
        return f"{r['number']:3d} {r['status'].upper()} {r['why'][0][-200:]}"
    s = r['timing']
    fx = s['tap_fixes']
    if r.get('skipped'):
        mark = ' (unchanged)'
    elif r.get('refreshed'):
        mark = ' (refreshed)'
    else:
        mark = ''
    return (f"{r['number']:3d} {r['title'][:30]:30s} {r['status']:5s}{mark} taps {s['n_taps']} fixed {fx['corrected']}c/{fx['removed']}r "
            f"onsets {onset_text(s)} bpm {s['bpm_median']} capo {capo_text(r, '/')} "
            f"{'; '.join(r['why'])[:120]}")


if __name__ == '__main__':
    sys.exit(main())
