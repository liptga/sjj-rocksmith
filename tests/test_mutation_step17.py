"""Mutation step 17: paragraph_notes' missing-text warning, the key changes after barlines of sjjpdf.page, the
lyric number default of SongScore, and the click track handed to sjjrs.audio's check mixes."""
from types import SimpleNamespace

import numpy as np

import jwpub_paragraph_notes as JPN
import sjj_extract as X
from sjjpdf import page as P
from sjjrs import audio as A
from sjjrs.score import SongScore
from test_mutation_jwpub_paragraph_notes_main import PN_MARKERS, _pn_dirs, _pn_jwpub


# ------------------------------------------------------------------ paragraph_notes

def test_paragraph_notes_warns_on_stderr_only_without_texts(tmp_path, monkeypatch, capsys):
    data, gen = _pn_dirs(tmp_path)
    _pn_jwpub(monkeypatch, doc_id=None, markers=PN_MARKERS[:3])
    JPN.paragraph_notes(10, 'H', data, gen=gen)
    out, err = capsys.readouterr()
    assert out == ''
    assert err == ('no web text of song 10 (H); run: python tools/make_all.py 10 --lang H '
                   '--from-step text --to-step text\n')
    _pn_jwpub(monkeypatch, markers=PN_MARKERS[:3])                  # texts present: no warning
    JPN.paragraph_notes(10, 'H', data, gen=gen)
    assert capsys.readouterr() == ('', '')


# ------------------------------------------------------------------ key changes after barlines

TREBLE = X.Staff(X.Glyph('&', 50, 100, 20, 'M'), 0)                 # key signature read from x 67


def _flat(x, k=0):
    """The k-th flat of a key signature on the treble staff at x."""
    return X.Glyph('b', x, TREBLE.yref - (X.KS_T_FLAT[k] - TREBLE.refnum) * TREBLE.sp / 2, 20, 'M')


def _per(flats):
    return {0: {'b': list(flats), '#': [], 'n': [], 'œ': [], '˙': [], 'w': []}}


def _ms(*x0s):
    return [SimpleNamespace(x0=x) for x in x0s]


def test_key_change_candidates_skip_measures_without_one_and_read_from_just_after_the_barline():
    s = SimpleNamespace(st=[TREBLE])
    # measure 1 has no key signature, measure 2 has one flat half a point after its barline
    flat = _flat(200.5)
    assert P._key_change_candidates(s, _per([flat]), _ms(35, 100, 200), {0: set()}) == {(0, 2): (-1, [flat])}


def test_start_key_signature_accidentals_are_not_read_again_as_a_key_change():
    s = SimpleNamespace(st=[TREBLE])
    flat = _flat(70)
    ms = _ms(35, 66)                                                # measure 1 starts right before the start signature
    assert P._key_change_candidates(s, _per([flat]), ms, {0: {id(flat)}}) == {}
    assert P._key_change_candidates(s, _per([flat]), ms, {0: set()}) == {(0, 1): (-1, [flat])}
    ks, n_ks, changes = P._key_info(s, _per([flat]), ms)
    assert (ks[0][:2], n_ks, dict(changes)) == ((-1, [flat]), 1, {})


# ------------------------------------------------------------------ SongScore._add_lyrics

def test_a_lyric_without_a_number_is_verse_1():
    ev = SimpleNamespace(lyrics={})
    el = SimpleNamespace(lyrics=[SimpleNamespace(number=None, text='la', syllabic=None),
                                 SimpleNamespace(number=2, text='', syllabic='begin')])
    SongScore._add_lyrics(ev, el)
    assert ev.lyrics == {1: ('la', 'single')}


# ------------------------------------------------------------------ check mixes and their click track

def test_clicks_for_pads_a_short_track_at_its_end_to_exactly_n():
    got = A._clicks_for(np.array([1.0, 2.0]), None, 4, 5)
    assert got.tolist() == [1.0, 2.0, 0.0, 0.0, 0.0]
    long = np.arange(6.0)
    assert A._clicks_for(long, None, 4, 5) is long                 # long enough: as given


def test_check_mixes_use_the_given_click_track(monkeypatch):
    monkeypatch.setattr(A, 'synth_part', lambda part, tl, sr: np.zeros(4))
    monkeypatch.setattr(A, 'synth_vocals', lambda items, plan, sr: np.zeros(4))
    monkeypatch.setattr(A, 'click_track', lambda tl, sr, n: np.zeros(n))
    clicks = np.array([0.1, 0.0, 0.2])
    tl = SimpleNamespace(plan=None)
    for mix in (A.check_part(4, tl, None, 4, clicks=clicks),
                A.check_vocals(4, tl, [], 4, clicks=clicks)):
        assert mix.tolist() == [0.1, 0.0, 0.2, 0.0]
