"""svg_lead_text.main (the jwpub check of the lead sheets) wired to fakes: no jwpub, no data/."""
import svg_lead_text as T


def _fake_main(monkeypatch, tmp_path, missing_for=None, problems_for=None):
    """Wire main() to fakes; returns the list of calls made."""
    from sjjrs import webtext
    calls = []

    class Cat:
        def read_text(self, encoding=None):
            assert encoding == 'utf-8'
            return '{"k": 1}'

    cat = Cat()
    monkeypatch.setattr(T.svg_lead, 'catalogue_path', lambda: cat)

    def jwpub_svgs(path):
        calls.append(('svgs', path))
        return {n: f'svg{n}' for n in range(150, 170)}

    monkeypatch.setattr(T.ss, 'jwpub_svgs', jwpub_svgs)
    monkeypatch.setattr(webtext, 'load', lambda root, lang, n: calls.append(('par', root, lang, n)) or {4: 'x'})

    def check_song(svg, dic, paragraphs):
        calls.append(('check', svg, dic, paragraphs))
        return [1, 2, 3], ([7] if missing_for == svg else [])

    monkeypatch.setattr(T, 'check_song', check_song)
    monkeypatch.setattr(T, 'chord_problems', lambda svg, dic: (dic == {'k': 1} and ['bad'] if problems_for == svg else [] if dic == {'k': 1} else ['dic']))
    return calls


def test_main_all_ok(monkeypatch, tmp_path, capsys):
    calls = _fake_main(monkeypatch, tmp_path)
    assert T.main() == 0
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 3 * 13
    assert out[0] == 'H 152: 3 lyric lines found, missing []; chords: ok'
    assert out[13] == 'E 152: 3 lyric lines found, missing []; chords: ok'
    assert out[-1] == 'X 164: 3 lyric lines found, missing []; chords: ok'
    data = T.Path(T.__file__).resolve().parent.parent / 'data' / 'jwpub'
    want = [data / f'sjj_{lang}.jwpub' for lang in 'HEX']
    assert [c[1] for c in calls if c[0] == 'svgs'] == want
    root = data.parent
    pars = [c for c in calls if c[0] == 'par']
    assert pars[0] == ('par', root, 'H', 152)
    assert pars[12] == ('par', root, 'H', 164)
    assert pars[13] == ('par', root, 'E', 152)
    assert len(pars) == 39
    checks = [c for c in calls if c[0] == 'check']
    assert checks[0] == ('check', 'svg152', {'k': 1}, {4: 'x'})
    assert checks[12][1] == 'svg164'


def test_main_counts_missing_and_problems(monkeypatch, tmp_path, capsys):
    _fake_main(monkeypatch, tmp_path, missing_for='svg153')
    assert T.main() == 1
    assert 'H 153: 3 lyric lines found, missing [7]; chords: ok' in capsys.readouterr().out
    _fake_main(monkeypatch, tmp_path, problems_for='svg164')
    assert T.main() == 1
    assert "chords: ['bad']" in capsys.readouterr().out


def test_main_missing_and_problems_add_up(monkeypatch, tmp_path, capsys):
    _fake_main(monkeypatch, tmp_path, missing_for='svg153', problems_for='svg153')
    assert T.main() == 1
    assert "H 153: 3 lyric lines found, missing [7]; chords: ['bad']" in capsys.readouterr().out
