"""Mutation step 28: extract of leadsheet.py (paths, arguments, report and printed line pinned with recorders). The same checks
also run from test_leadsheet.py::test_extract_writes_one_file_per_song_and_a_report."""
import types

import pytest

import leadsheet as LS
import svg_lead
import svg_score as V


# ------------------------------------------------------------------------------------------------ extract, wiring pinned


class _Spies:
    """Replaces everything extract() talks to by recorders, so the exact arguments and the printed/reported values can be checked."""

    def __init__(self, monkeypatch, data, titles=None):
        import json
        from sjjrs import webtext
        self.calls = []
        self.written = []
        self.titles = titles or {}
        rec = self.calls.append
        cat = svg_lead.catalogue_path(data)
        cat.parent.mkdir(parents=True, exist_ok=True)
        cat.write_text(json.dumps({'h': {'char': 'é'}}, ensure_ascii=False), encoding='utf-8')
        self.con, self.ki = object(), object()
        # the default encoding is UTF-8 on Linux, so the explicit encoding of the catalogue read must be seen directly
        import pathlib
        real_read_text = pathlib.Path.read_text
        self.read_encodings = []

        def read_text(path, *a, **kw):
            if path == cat:
                self.read_encodings.append(kw.get('encoding', a[0] if a else None))
            return real_read_text(path, *a, **kw)

        monkeypatch.setattr(pathlib.Path, 'read_text', read_text)

        def svgs(path):
            rec(('svgs', str(path)))
            p = 'e' if str(path).endswith('sjj_E.jwpub') else 'a'
            return {151: p + '151', 152: p + '152', 153: p + '153'}

        def web_load(data_root, lang, n):
            rec(('webtext', str(data_root), lang, n))
            return ('paragraphs', n)

        def labels(paras):
            rec(('labels', paras))
            return ('labels', paras)

        def build_song(*args):
            rec(('build', args))
            n = args[2]
            oks = [True, False, True] if len(args) == 4 else [True]
            return types.SimpleNamespace(
                title=self.titles.get(n, f'Title {n}'), measures=[types.SimpleNamespace(ok=ok) for ok in oks], verses=n % 5,
                log=[f'log{n}'], args=args)

        def reconcile(*args):
            rec(('reconcile', args))

        def build_m21(song):
            rec(('m21', song.args[2]))
            return types.SimpleNamespace(write=lambda *a, **kw: self.written.append((a, kw)))

        monkeypatch.setattr(V, 'jwpub_svgs', svgs)
        monkeypatch.setattr(webtext, 'load', web_load)
        monkeypatch.setattr(LS, 'section_labels', labels)
        monkeypatch.setattr(LS, 'build_song', build_song)
        monkeypatch.setattr(LS, 'reconcile_chords', reconcile)
        monkeypatch.setattr(LS, 'build_m21', build_m21)


def test_extract_passes_exact_paths_and_arguments_and_reports_every_song(tmp_path, monkeypatch, capsys):
    long_title = 'T' * 41 + 'Z'
    sp = _Spies(monkeypatch, tmp_path, {153: long_title})
    jw = tmp_path / 'jwpub'
    jw.mkdir()
    (jw / 'sjj_E.jwpub').write_bytes(b'')
    out = tmp_path / 'deep' / 'er' / 'out'
    report = LS.extract('H', out, data=str(tmp_path))
    assert out.is_dir()
    assert sp.read_encodings == ['utf-8']
    assert sp.calls[0] == ('svgs', str(jw / 'sjj_H.jwpub'))
    assert ('svgs', str(jw / 'sjj_E.jwpub')) in sp.calls
    builds = [c[1] for c in sp.calls if c[0] == 'build']
    d = {'h': {'char': 'é'}}
    assert builds == [('a152', d, 152, ('labels', ('paragraphs', 152))), ('e152', d, 152),
                      ('a153', d, 153, ('labels', ('paragraphs', 153))), ('e153', d, 153)]
    assert ('webtext', str(tmp_path), 'H', 152) in sp.calls
    assert ('webtext', str(tmp_path), 'H', 153) in sp.calls
    rec = [c[1] for c in sp.calls if c[0] == 'reconcile']
    assert [(a[0].args, a[1].args) for a in rec] == [(builds[0], builds[1]), (builds[2], builds[3])]
    names = [r['file'] for r in report]
    assert names == ['152_Title_152.musicxml', '153_' + ('T' * 41 + 'Z') + '.musicxml']
    assert sp.written == [(('musicxml',), {'fp': str(out / n), 'makeNotation': False}) for n in names]
    assert report[0] == {'number': 152, 'title': 'Title 152', 'file': names[0], 'measures': 3, 'verses': 2,
                         'doubtful_measures': [2], 'log': ['log152']}
    assert report[1]['verses'] == 3
    assert report[1]['doubtful_measures'] == [2]
    printed = capsys.readouterr().out.splitlines()
    assert printed[0] == '152 ' + 'Title 152'.ljust(40) + ' m=  3 bad=[2] verses=2'
    assert printed[1] == '153 ' + 'T' * 40 + ' m=  3 bad=[2] verses=3'
    LS.extract('H', out, data=tmp_path)                           # an existing folder is fine


def test_extract_songs_filter_and_the_english_edition_only_for_h(tmp_path, monkeypatch):
    sp = _Spies(monkeypatch, tmp_path)
    jw = tmp_path / 'jwpub'
    jw.mkdir()
    (jw / 'sjj_E.jwpub').write_bytes(b'')
    report = LS.extract('X', tmp_path / 'o', songs=[153], data=tmp_path)
    assert [r['number'] for r in report] == [153]
    assert not [c for c in sp.calls if c[0] == 'reconcile']
    assert ('svgs', str(jw / 'sjj_E.jwpub')) not in sp.calls
    (jw / 'sjj_E.jwpub').unlink()
    sp.calls.clear()
    LS.extract('H', tmp_path / 'o', data=tmp_path)
    assert not [c for c in sp.calls if c[0] == 'reconcile']
    assert ('svgs', str(jw / 'sjj_E.jwpub')) not in sp.calls


def test_extract_default_data_folder_is_data_next_to_tools(monkeypatch, tmp_path):
    seen = []

    class Stop(Exception):
        pass

    def cat(data):
        seen.append(data)
        raise Stop

    monkeypatch.setattr(svg_lead, 'catalogue_path', cat)
    for arg in (None, ''):
        with pytest.raises(Stop):
            LS.extract('H', tmp_path / 'o', data=arg)
    assert seen == [LS.Path(LS.__file__).resolve().parent.parent / 'data'] * 2
