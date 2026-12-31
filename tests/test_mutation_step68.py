"""Mutation step 68: small pins in chords, make_release and the other modules of the step."""
import sys
from fractions import Fraction as Fr
from types import SimpleNamespace as NS

import io
from pathlib import Path
import zipfile

import pytest

import build_dlc as BD
import leadsheet as LS
import make_release as MR
from sjjrs import chords as CH
from sjjrs import jwpub_align as JA
from sjjrs import textmatch as TM
from sjjrs import webtext as WT


def _c_major():
    return CH.Spec(0, 0, frozenset({0, 4, 7}), (frozenset({0, 4, 7}),))


def test_triad_tones_takes_only_the_first_fifth():
    spec = CH.Spec(0, 0, frozenset({0, 4, 6, 7}), (frozenset({4}),))
    assert CH.triad_tones(spec) == frozenset({0, 4, 7})         # the perfect fifth wins over the diminished one


def test_a_shape_on_three_strings_is_strummable_with_its_bass_on_the_lowest():
    spec = _c_major()
    assert CH._strummable((-1, 3, 2, 0, -1, -1), spec)          # exactly 3 played strings, bass C = A string fret 3
    assert not CH._strummable((-1, 3, 2, -1, -1, -1), spec)     # 2 played strings
    assert not CH._strummable((-1, 3, -1, 0, 1, -1), spec)      # a hole inside the played strings
    assert not CH._strummable((-1, 2, 2, 0, -1, -1), spec)      # lowest string is not the bass (45 + 2 = B)


def test_strummed_voicings_default_max_fret_is_12(monkeypatch):
    seen = []
    monkeypatch.setattr(CH, '_strum_voicings', lambda spec, max_fret: seen.append(max_fret) or ())
    assert CH.strummed_voicings(_c_major()) == []
    assert seen == [12]


def test_page_link_cuts_at_the_first_fragment_or_query_mark():
    link = MR.page_link('README.md', {'README.md', 'docs/a.md'},
                        {'docs/a.md': 'docs/a.html', 'README.md': 'README.html'})
    assert link('docs/a.md#x#y') == 'docs/a.html#x#y'
    assert link('docs/a.md?x?y') == 'docs/a.html?x?y'
    assert link('docs/a.md?x#y') == 'docs/a.html?x#y'


def test_parents_lists_every_ancestor_folder():
    assert MR._parents('a/b/c') == {'.', 'a', 'a/b', 'a/b/c'}
    assert MR._parents('') == {'.'}


def test_html_pages_without_markdown_it_stops_with_its_message(monkeypatch):
    monkeypatch.setitem(sys.modules, 'md2html', None)           # `import md2html` raises ImportError
    with pytest.raises(SystemExit) as e:
        MR.html_pages({'README.md'}, lambda f: '')
    assert str(e.value) == 'the release renders the Markdown files with markdown-it-py: pip install markdown-it-py'


def test_set_lengths_a_whole_measure_rest_takes_the_bar_length():
    rest = lambda: NS(kind='rest', char='\u2211', dots=0, tuplet=False, flags=0, beams=0)      # noqa: E731
    note = lambda: NS(kind='note', char='\u2669', dots=0, tuplet=False, flags=0, beams=0)      # noqa: E731
    ms = [NS(ts=(3, 4), all_events=[rest()]), NS(ts=None, all_events=[note(), note()])]
    LS._set_lengths(ms)
    assert ms[0].length == Fr(3)                       # the bar of the 3/4 measure, not the length of a rest glyph
    assert ms[1].ts_eff == (3, 4)                      # the time signature carries on
    assert ms[1].length == 2 * ms[1].all_events[0].base


def test_download_jwpub_reads_in_one_mebibyte_chunks(tmp_path, monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('contents', b'x')
    sizes = []

    class Resp(io.BytesIO):
        def read(self, n=-1):
            sizes.append(n)
            return super().read(n)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(JA.urllib.request, 'urlopen', lambda req, timeout=120: Resp(buf.getvalue()))
    JA.download_jwpub('http://example/x.jwpub', tmp_path / 'x.jwpub')
    assert set(sizes) == {1 << 20}


def test_redo_span_matches_without_the_repair_pass(monkeypatch):
    seen = []
    monkeypatch.setattr(TM, 'match_segments_to_words', lambda *a, **kw: seen.append(kw) or [None])
    TM._redo_span(['w1', 'w2'], [{'text': 'a'}], [None], set(), [['a']], 0)
    assert seen == [{'repair': False}]


def _spy_encodings(monkeypatch):
    seen = {'read': [], 'write': []}
    real_read, real_write = Path.read_text, Path.write_text

    def read_text(self, *a, **kw):
        seen['read'].append(kw.get('encoding'))
        return real_read(self, *a, **kw)

    def write_text(self, *a, **kw):
        seen['write'].append(kw.get('encoding'))
        return real_write(self, *a, **kw)
    monkeypatch.setattr(Path, 'read_text', read_text)
    monkeypatch.setattr(Path, 'write_text', write_text)
    return seen


def test_webtext_cache_is_written_and_read_as_utf8(tmp_path, monkeypatch):
    seen = _spy_encodings(monkeypatch)
    WT._write(tmp_path, 'H', 7, 'doc', 'src \u0151', {1: 'x'})
    assert WT.cached_source(tmp_path, 'H', 7) == 'src \u0151'
    assert seen == {'read': ['utf-8'], 'write': ['utf-8']}


def test_build_dlc_reads_the_project_as_utf8(tmp_path, monkeypatch):
    seen = _spy_encodings(monkeypatch)
    proj = tmp_path / '007.rs2dlc'
    proj.write_text('{}', encoding='utf-8')
    seen['read'].clear()
    BD._up_to_date(proj, tmp_path, '1.0')
    assert seen['read'][0] == 'utf-8'
