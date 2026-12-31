"""Integration test of the score extraction and of its text, for the Hungarian and the English edition.

Everything runs on the real songbook (all 151 songs of each language): the PDF, the JW Library publication
(.jwpub) and the jw.org line markers. Missing PDFs / jwpub files are downloaded and a missing MusicXML folder is
extracted first (sjj_config.json), so a fresh checkout can run it; the mp3 recordings are not needed. Everything
is downloaded/extracted into testData/ (never the real, gitignored data/), so repeated runs stay fast without
ever touching the real pipeline's own files.

    pytest tests/test_integration_score.py -m real_data -q

Per language it checks
  1. the extraction against the PDF (tools/validate.py): bar lengths, every chord symbol and every syllable of
     the PDF present in the MusicXML;
  2. the text: every jwpub paragraph (the exact printed text of one sung line) is found, whole, in the score;
  3. the verses: stacked verse texts sit on the same notes (tools/check_verse_notes.py);
  4. the tapping: the number of notes to tap per sung line is well defined (one tap per distinct onset, every
     sung note in exactly one paragraph);
and across the two editions that they contain the same music (tools/compare_editions.py).
A failure points at an extraction or matching bug; fix its cause in tools/sjj_extract.py, tools/sjjrs/textmatch.py
or tools/jwpub_paragraph_notes.py, reproduce it in a unit test, regenerate data/musicxml_<lang> and run again.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / 'tools'
sys.path.insert(0, str(TOOLS))

import check_verse_notes  # noqa: E402
import compare_editions  # noqa: E402
import jwpub_paragraph_notes as JPN  # noqa: E402
import make_all  # noqa: E402
import validate  # noqa: E402
from sjjrs import config, jwpub_align, webtext  # noqa: E402
from sjjrs.score import SongScore  # noqa: E402
from sjjrs.tap_fix import onset_notes  # noqa: E402
from sjjrs.textmatch import normalize_words  # noqa: E402

pytestmark = pytest.mark.real_data     # every test but the score-model counts at the end is also slow

LANGS = ['H', 'E', 'X']
DATA = TOOLS.parent / 'testData'      # the real_data tests' own scratch area, never the real data/ (see conftest.py)
GEN = config.gen_dir({'data_dir': str(DATA)})     # where step_extract writes the MusicXML (data/V<version>/...)

# Reviewed findings that are not extraction errors, per language: {song number: reason}.
# Song 24 measure 7: the Hungarian PDF has a real half-rest glyph hidden under the chord, the English one does not
# (musically equivalent), so the two editions differ there.
EDITION_DIFFERENCES = {'024': 'hidden half rest in the Hungarian PDF'}
# verse-consistency findings (check_verse_notes kinds other-voice / other-onset) that were reviewed and are the
# engraving's own: {language: {song number: reason}}
VERSE_FINDINGS_OK = {'H': {}, 'E': {}, 'X': {}}


def _normalize(t):
    """Text for comparison - the SAME normalize_words() the real matching layer (jwpub_paragraph_notes.py) uses,
    so this test's pass bar cannot drift from it."""
    return ' '.join(normalize_words(t))


@pytest.fixture(scope='session', params=LANGS, ids=LANGS)
def lang(request):
    return request.param


@pytest.fixture(scope='session')
def ensure_source_data(lang):
    """Downloads this language's PDF and jwpub file if missing, and extracts its MusicXML if missing -
    everything the test needs, nothing it does not (no mp3 audio). Works entirely in testData/ (cfg['data_dir']
    is overridden), never in the real data/."""
    cfg = config.load()
    cfg['data_dir'] = str(DATA)
    DATA.mkdir(parents=True, exist_ok=True)
    pdf_path = DATA / cfg['scores'][lang]['file']
    if not pdf_path.exists():
        make_all.step_pdf(cfg, {'langs': [lang], 'force': False})
    xml_dir = GEN / f'musicxml_{lang}'
    total = cfg['recordings']['songs']
    have = len(list(xml_dir.glob('*.musicxml'))) if xml_dir.exists() else 0
    if have < total:
        make_all.step_extract(cfg, {'langs': [lang], 'total': total, 'force': False})
    jwpub_path = jwpub_align.download_jwpub_for(cfg['jwpub'], lang, DATA)
    webtext.fetch_all(cfg, DATA, lang, range(1, total + 1), log=lambda s: None)       # the cached page text (testData/mp3)
    return cfg, pdf_path, jwpub_path


@pytest.fixture(scope='session')
def xml_dir(ensure_source_data, lang):
    return GEN / f'musicxml_{lang}'


@pytest.fixture(scope='session')
def extraction_report(xml_dir):
    return {r['number']: r for r in json.loads((xml_dir / 'report.json').read_text(encoding='utf-8'))}


@pytest.fixture(scope='session')
def all_markers(ensure_source_data, lang):
    """The jw.org media API's per-line markers are the same recording/timing in every language, so the
    Hungarian-language manifest cache is reused as-is for Hungarian; any other language fetches its own
    markers live."""
    cfg, _, _ = ensure_source_data
    if lang == cfg['recordings']['language']:
        cached = jwpub_align.load_manifest_markers(DATA / 'mp3' / 'manifest.json')
        if cached:
            return cached
    return jwpub_align.fetch_all_markers(cfg['recordings']['api'], lang)


def _song_numbers(ensure_source_data):
    cfg, _, _ = ensure_source_data
    return range(1, cfg['recordings']['songs'] + 1)


@pytest.fixture(scope='session')
def results(ensure_source_data, all_markers, lang):
    """paragraph_notes() once for every song of this language, shared by all the tests below."""
    out = {}
    for n in _song_numbers(ensure_source_data):
        try:
            out[n] = JPN.paragraph_notes(n, lang, str(DATA), markers=all_markers.get(n))
        except Exception as e:
            out[n] = {'number': n, 'lines': [], 'error': repr(e)}
    return out


def _fail(lang, title, items):
    """One readable failure for a list of (song, detail) problems."""
    by_song = {}
    for n, detail in items:
        by_song.setdefault(n, []).append(detail)
    msg = '\n'.join(f'  song {n}: ' + '; '.join(d) for n, d in sorted(by_song.items()))
    pytest.fail(f'[{lang}] {title}: {len(items)} problem(s) in {len(by_song)} song(s):\n{msg}')


# ------------------------------------------------------------------------------------------- 1. extraction

@pytest.fixture(scope='session')
def validation(ensure_source_data, lang, xml_dir, extraction_report):
    """tools/validate.py's check of every song against the PDF."""
    import pymupdf
    _, pdf_path, _ = ensure_source_data
    doc = pymupdf.open(str(pdf_path))
    validate.X.set_german_note_names(validate.X.has_german_note_names(doc))
    cache, out = {}, {}
    for num, r in sorted(extraction_report.items()):
        if 'file' in r:
            out[num] = validate.check_file(xml_dir / r['file'], [p - 1 for p in r['pages']], doc, cache)
    return out


@pytest.mark.slow
def test_every_song_was_extracted(extraction_report, ensure_source_data, lang):
    cfg, _, _ = ensure_source_data
    missing = [n for n in range(1, cfg['recordings']['songs'] + 1) if 'file' not in extraction_report.get(n, {})]
    assert not missing, f'[{lang}] songs without a MusicXML file: {missing}'


@pytest.mark.slow
def test_bar_lengths_are_complete(validation, lang):
    _fail_items = [(num, i) for num, v in validation.items() for i in v['barring_issues']]
    if _fail_items:
        _fail(lang, 'measures with a wrong length', _fail_items)


@pytest.mark.slow
def test_every_chord_symbol_of_the_pdf_is_in_the_score(validation, lang):
    items = [(num, f'{have} chord symbols in the score, {pdf} in the PDF')
             for num, v in validation.items() for have, pdf in [v['chords']] if have != pdf]
    if items:
        _fail(lang, 'chord symbol counts differ', items)


@pytest.mark.slow
def test_every_syllable_of_the_pdf_is_in_the_score(validation, lang):
    # shared syllables (a refrain printed once) are copied into every verse, so the score may hold more; a word
    # without a note of its own (an elided "s" before "ne-") is stored with its neighbour ("s ne"), so the
    # printed words are counted, not the lyric elements
    items = [(num, f"{v['lyric_tokens']} printed words in the score, {v['lyrics'][1]} in the PDF")
             for num, v in validation.items() if v['lyric_tokens'] < v['lyrics'][1]]
    if items:
        _fail(lang, 'lyric syllables of the PDF are missing', items)


# ------------------------------------------------------------------------------------------- 2. text

@pytest.mark.slow
def test_every_song_has_a_usable_marker_chunking(results, lang):
    """paragraph_notes() reports why a song has zero lines (markers don't divide evenly into verses, no jwpub
    document found, ...): never silently skipped."""
    empty = {n: r.get('why') or r.get('error') for n, r in results.items() if not r['lines']}
    assert not empty, f'[{lang}] {len(empty)} song(s) produced no lines at all: {empty}'


@pytest.mark.slow
def test_every_meps_paragraph_matches_the_full_score_text(results, lang):
    failures = []
    for n, r in sorted(results.items()):
        for li in r['lines']:
            if not li['matched']:
                failures.append((n, f"pid={li['mepsParagraphId']} unmatched: {li['jwpub_text']}"))
                continue
            jw, sc = _normalize(li['jwpub_text']), _normalize(li['score_text'] or '')
            if jw != sc:
                failures.append((n, f"pid={li['mepsParagraphId']} text mismatch: {jw!r} != {sc!r}"))
    if failures:
        _fail(lang, 'jwpub paragraphs that do not fully match the score', failures)


# ------------------------------------------------------------------------------------------- 3. verses

@pytest.mark.slow
def test_stacked_verse_texts_sit_on_the_same_notes(xml_dir, lang):
    items = []
    for path in sorted(xml_dir.glob('*.musicxml')):
        num = path.name[:3]
        if num in VERSE_FINDINGS_OK[lang]:
            continue
        for f in check_verse_notes.check_song(path):
            if f['kind'] in ('other-voice', 'other-onset') and not f['hyphen']:
                items.append((int(num), f"measure {f['measure']} verse {f['verse']} {f['kind']} "
                                        f"'{f['text']}' (vs verse {f['ref_verse']})"))
    if items:
        _fail(lang, 'syllables on another note than in a sibling verse', items)


# ------------------------------------------------------------------------------------------- 4. tapping

@pytest.mark.slow
def test_every_line_has_notes_to_tap(results, lang):
    """A matched paragraph without notes cannot be tapped."""
    items = [(n, f"pid={li['mepsParagraphId']} has no notes") for n, r in results.items()
             for li in r['lines'] if li['matched'] and not li['notes']]
    if items:
        _fail(lang, 'paragraphs without notes', items)


@pytest.mark.slow
def test_the_onsets_of_a_line_strictly_increase(results, lang):
    items = []
    for n, r in results.items():
        for li in r['lines']:
            qs = [o['q'] for o in onset_notes(li['notes'])]
            if any(b <= a for a, b in zip(qs, qs[1:])):
                items.append((n, f"pid={li['mepsParagraphId']}: onsets {qs[:6]}... do not increase"))
    if items:
        _fail(lang, 'unordered onsets', items)


@pytest.mark.slow
def test_every_sung_note_is_in_a_paragraph_and_in_one_only(results, extraction_report, xml_dir, lang):
    """The taps are assigned paragraph by paragraph: a sung note that no paragraph covers would leave the tap
    count one short, a note covered by two paragraphs one too long."""
    items = []
    for n, r in sorted(results.items()):
        if not r['lines']:
            continue
        song = SongScore(xml_dir / extraction_report[n]['file'], extraction_report[n])
        lv = song.line_verses()
        # a song with repeat signs is one pass over the unfolded score: the paragraphs of its verses follow each
        # other along that one timeline, so it is checked as a whole
        for v in ([None] if song.has_repeat else range(1, song.n_verses + 1)):
            verse_q = Counter(x['q'] for k in ([1] if v is None else [v])
                              for x in JPN._verse_notes(song, k, lv))
            if v is None:
                for k in range(2, song.n_verses + 1):
                    verse_q.update({x['q'] for x in JPN._verse_notes(song, k, lv)} - set(verse_q))
            line_q = Counter(nt['q'] for li in r['lines'] if (v is None or li['verse'] == v) and li['matched']
                             for nt in li['notes'])
            missing = sorted(q for q in verse_q if q not in line_q)
            doubled = sorted(q for q in line_q if line_q[q] > max(1, verse_q.get(q, 0)) and q in verse_q)
            if missing:
                items.append((n, f'verse {v or "(all)"}: sung notes at q={missing[:6]} are in no paragraph'))
            if doubled:
                items.append((n, f'verse {v or "(all)"}: notes at q={doubled[:6]} are in more than one paragraph'))
    if items:
        _fail(lang, 'notes that are not in exactly one paragraph', items)


# ------------------------------------------------------------------------------------------- editions

@pytest.mark.parametrize('other', [l for l in LANGS if l != 'H'])
@pytest.mark.slow
def test_the_editions_contain_the_same_music(other):
    dirs = {lang: GEN / f'musicxml_{lang}' for lang in ('H', other)}
    missing = [str(d) for d in dirs.values() if not list(d.glob('*.musicxml'))]
    if missing:
        pytest.skip(f'both editions must be extracted first ({missing}); the per-language tests do that')
    fa = {p.name[:3]: p for p in dirs['H'].glob('*.musicxml')}
    fb = {p.name[:3]: p for p in dirs[other].glob('*.musicxml')}
    diff = {}
    for k in sorted(set(fa) & set(fb)):
        if k in EDITION_DIFFERENCES:
            continue
        d = compare_editions.compare_song(fa[k], fb[k])
        if d:
            diff[k] = d
    assert len(set(fa) & set(fb)) == 151
    assert not diff, f'H vs {other}: {len(diff)} song(s) differ between the editions: ' + '; '.join(
        f'{k}: {d[0][:3]}' for k, d in list(diff.items())[:10])


# ------------------------------------------------------------------------------------------- score model counts

def _first_pass_counts(folder):
    """Counter of the Ev flags over the printed music of every song in `folder` (each printed measure once, so a
    repeated section is not counted twice): slurred / fermata / melisma events and the songs that have any, and the
    melody notes reached legato (`melody_slur`: a right-hand slur on a melody note; `legato`: the union of those and
    the melismas, the legato source of the legato variants)."""
    counts = Counter()
    for path in sorted(folder.glob('*.musicxml')):
        song = SongScore(path)
        first = {}
        for vm in song.measures:
            first.setdefault(vm.orig, vm.vidx)
        evs = [e for e in song.rh_events + song.lh_events if e.measure in first.values()]
        melody = [e for e, _ in song._melody_onsets() if e.measure in first.values()]
        found = {flag: sum(getattr(e, flag) for e in evs) for flag in ('slur', 'slur_lh', 'fermata', 'melisma')}
        found['melody_slur'] = sum(e.slur for e in melody)
        found['legato'] = sum(e.slur or e.melisma for e in melody)
        for flag, hits in found.items():
            counts[flag] += hits
            counts[flag + '_songs'] += bool(hits)
    return counts


def test_the_four_part_scores_have_the_measured_slurs_fermatas_and_melismas():
    folder = GEN / 'musicxml_H'
    if len(list(folder.glob('*.musicxml'))) < 151:
        pytest.skip(f'{folder} is not extracted (the slow tests above do that)')
    c = _first_pass_counts(folder)
    assert (c['slur'], c['slur_songs']) == (162, 76)              # right-hand slurs, as notes they lead into
    assert (c['slur_lh'], c['slur_lh_songs']) == (194, 58)        # kept apart, unused
    assert (c['melody_slur'], c['melody_slur_songs']) == (22, 19)  # most slurs are inner-voice passing notes
    assert (c['legato'], c['legato_songs']) == (28, 21)       # 69 / 38 before the melisma audit
    assert c['fermata'] == 16
    assert (c['melisma'], c['melisma_songs']) == (21, 15)   # 62 / 33 before the melisma audit


def test_the_lead_sheets_have_no_slurs_but_melismas_and_one_fermata():
    folder = GEN / 'musicxml_lead_H'
    if len(list(folder.glob('*.musicxml'))) < 13:
        pytest.skip(f'{folder} is not extracted (tests/test_integration_leadsheet_pipeline.py does that)')
    c = _first_pass_counts(folder)
    assert (c['slur'], c['slur_lh'], c['fermata'], c['melisma'], c['legato']) == (0, 0, 1, 9, 9)
