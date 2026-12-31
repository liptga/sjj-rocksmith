import json

import compare_gen as CG


def line(pid=5, text='abc def', q0=0.0, q1=2.0, notes=3):
    return {'paragraph_id': pid, 'jwpub_text': text, 'score_text': text, 'q0': q0, 'q1': q1, 'notes': notes}


def write(d, n, lines, title='t'):
    d.mkdir(exist_ok=True)
    (d / f'{n:03d}_paragraph_notes.json').write_text(
        json.dumps({'number': n, 'title': title, 'lines': lines}), encoding='utf-8')


def test_identical(tmp_path, capsys):
    for d in 'ab':
        write(tmp_path / d, 1, [line(), line(6)])
    assert CG.main([str(tmp_path / 'a'), str(tmp_path / 'b')]) == 0
    assert 'compared 1 songs: 1 identical, 0 different' in capsys.readouterr().out


def test_differences_hide_text(tmp_path, capsys):
    write(tmp_path / 'a', 1, [line(), line(6)])
    write(tmp_path / 'b', 1, [line(text='secret words'), line(7, q1=3.0)])
    write(tmp_path / 'a', 2, [line()])
    write(tmp_path / 'b', 2, [line(), line()])
    write(tmp_path / 'a', 3, [])
    assert CG.main([str(tmp_path / 'a'), str(tmp_path / 'b')]) == 1
    out = capsys.readouterr().out
    assert 'secret' not in out
    assert 'abc def' not in out
    assert 'field jwpub_text' in out
    assert 'field paragraph_id' in out
    assert 'field q1' in out
    assert 'line count: 1 -> 2' in out
    assert 'song 3: only in the first folder' in out
    assert 'compared 3 songs: 0 identical, 3 different' in out


def test_title_differs():
    assert CG.diff_song({'title': 'x', 'lines': []}, {'title': 'y', 'lines': []})
