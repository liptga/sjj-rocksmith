"""Mutation step 04: sjj_rs.process_song passes the song's own arguments to the input fingerprint and the skip check;
main's --force flag, its error text, the summary's no-taps rows and the 'unchanged' count; _line's unchanged mark."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import sjj_rs  # noqa: E402
from test_mutation_sjj_rs_process import _Env, _marks  # noqa: E402
from test_sjj_rs import report, run_main, stub_process  # noqa: E402


def test_fingerprint_gets_song_language_and_audio_options(monkeypatch, tmp_path):
    _Env(monkeypatch, tmp_path)
    d = tmp_path / 'd'
    _marks(d, n=152)
    (d / 'jwd').mkdir()
    (d / 'jwd' / 'f_E.jwpub').write_text('e', encoding='utf-8')
    xml = tmp_path / 'g' / '152_x.musicxml'
    xml.parent.mkdir()
    xml.write_text('<a/>', encoding='utf-8')
    (xml.parent / 'report_lead.json').write_text('{}', encoding='utf-8')     # a lead sheet's extraction report
    monkeypatch.setattr(sjj_rs, 'locate_song', lambda *a: (xml, 'REPORT'))
    rep = sjj_rs.process_song(152, 'E', d, tmp_path / 'o', gen=tmp_path / 'g', audio=True, check_audio=True)
    inputs = rep['inputs']
    assert 'extraction_report' in inputs
    assert 'jwpub_E' in inputs
    assert inputs['audio'] is True
    assert inputs['check_audio'] is True


def test_skip_check_needs_the_ogg_and_the_check_mp3_of_the_options(monkeypatch, tmp_path):
    _Env(monkeypatch, tmp_path)                        # the ogg and the check mp3 files are faked: never written
    _marks(tmp_path)
    out = tmp_path / 'o' / 'H' / '005'

    def run():
        return sjj_rs.process_song(5, 'H', tmp_path, tmp_path / 'o', gen=tmp_path / 'g')
    run()
    (out / '005_check_recording.mp3').write_bytes(b'')
    (out / '005_check_lead.mp3').write_bytes(b'')
    assert not run().get('skipped')                    # the ogg is missing
    (out / '005_check_lead.mp3').unlink()
    (out / '005.ogg').write_bytes(b'')
    assert not run().get('skipped')                    # the check mp3 is missing
    (out / '005_check_lead.mp3').write_bytes(b'')
    assert run()['skipped'] is True


def test_main_force_flag_and_its_help(tmp_path, monkeypatch, capsys):
    seen = stub_process(monkeypatch, tmp_path)
    run_main(monkeypatch, '1', '--force', '--out', str(tmp_path), '--jobs', '1')
    run_main(monkeypatch, '1', '--out', str(tmp_path), '--jobs', '1')
    assert [kw['force'] for _, kw in seen] == [True, False]
    monkeypatch.setenv('COLUMNS', '400')
    capsys.readouterr()
    with pytest.raises(SystemExit):
        run_main(monkeypatch, '--help')
    assert 'regenerate songs whose inputs did not change' in ' '.join(capsys.readouterr().out.split())


def test_main_reports_the_song_list_error(monkeypatch, capsys):
    def bad(args):
        raise ValueError('bad song x9')
    monkeypatch.setattr(sjj_rs, 'parse_songs', bad)
    with pytest.raises(SystemExit):
        run_main(monkeypatch, 'x9')
    assert capsys.readouterr().err.rstrip().endswith('error: bad song x9')


def test_main_no_taps_row_only_without_a_report_on_disk_and_unchanged_count(tmp_path, monkeypatch, capsys):
    def fake(n, **kw):
        folder = tmp_path / 'H' / f'{n:03d}'
        folder.mkdir(parents=True, exist_ok=True)
        if n == 3:          # no tap file now, but a report of an earlier run is on disk
            (folder / '003_report.json').write_text(json.dumps(report(number=3)), encoding='utf-8')
            return {'number': 3, 'status': 'no-taps', 'why': ['none']}
        if n == 4:          # an ok report not on disk is not listed
            return report(number=4)
        r = report(number=n, skipped=True) if n in (1, 2) else report(number=n)
        (folder / f'{n:03d}_report.json').write_text(json.dumps(r), encoding='utf-8')
        return r
    monkeypatch.setattr(sjj_rs, 'process_song', fake)
    run_main(monkeypatch, '1-5', '--out', str(tmp_path), '--jobs', '1')
    summary = json.loads((tmp_path / 'H' / 'summary.json').read_text(encoding='utf-8'))
    assert [(r['number'], r['status']) for r in summary] == [(1, 'ok'), (2, 'ok'), (3, 'ok'), (5, 'ok')]
    assert capsys.readouterr().out.rstrip().endswith('without taps (skipped): [3]; unchanged: 2')


def test_line_unchanged_mark_exact():
    r = report(number=1, title='T', skipped=True)
    assert f"{'T':30s} ok    (unchanged) taps 120 " in sjj_rs._line(r)
    del r['skipped']
    assert f"{'T':30s} ok    taps 120 " in sjj_rs._line(r)
