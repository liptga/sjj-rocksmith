"""Mutation-killing test for sjj_rs.write_results (exact RESULTS.md)."""
import sjj_rs


def _rep(n, status, rhythm, simple):
    return {'number': n, 'title': 'Tëst%d' % n, 'status': status, 'why': ['w1', 'w2'],
            'structure': [('verse', 1, 0.0, 8.0)], 'capo': {'rhythm': rhythm, 'rhythm_simple': simple},
            'timing': {'n_taps': 40 + n, 'bpm_median': 90 + n,
                       'note_onsets': {k: {'hit_pct': 50, 'random_pct': 20, 'shift_s': 0.0} for k in ('lead', 'bass')}}}


def test_write_results_exact_file(tmp_path, monkeypatch):
    reports = [{'number': 12, 'status': 'error', 'why': ['A' * 300 + 'tail-é']},
               _rep(2, 'check', 0, 0), _rep(1, 'ok', 0, 2),
               {'number': 9, 'status': 'no-taps', 'why': ['x']}, {'number': 8, 'status': 'no-taps', 'why': ['x']}]
    seen = {}
    real = sjj_rs.Path.write_text

    def rec(self, data, *args, **kw):
        seen[self.name] = (args, kw.get('encoding'))
        return real(self, data, *args, **kw)
    monkeypatch.setattr(sjj_rs.Path, 'write_text', rec)
    (tmp_path / 'H').mkdir()
    sjj_rs.write_results(reports, tmp_path, 'H')
    assert seen['RESULTS.md'] == ((), 'utf-8')
    got = (tmp_path / 'H' / 'RESULTS.md').read_bytes().decode('utf-8')
    head = '| # | title | structure | taps | note onsets lead/bass/chance | bpm | capo full / simple |'
    sep = '|---|---|---|---|---|---|---|'
    exp = [
        '# Results of the Rocksmith generation (H, 5 songs)', '',
        '* **1 songs are good**: the taps needed (almost) no repair and the notes fall on onsets of the recording.',
        '* **1 songs need a listen** (see the reasons).',
        '* 2 songs have no tap file yet: [8, 9].',
        '* 1 songs failed.', '',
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
        '## Good (1)', '', head, sep,
        '| 1 | Tëst1 | v1 | 41 | 50/50/20% | 91 | 0 / 2 |',
        '', '## To check (1)', '', head + ' notes |', sep + '---|',
        '| 2 | Tëst2 | v1 | 42 | 50/50/20% | 92 | 0 / 0 | w1; w2 |',
        '', '## Failed', '', '* 12: ' + ('A' * 300 + 'tail-é')[-200:],
        '', '## Other notes', '',
        '* 1 songs have a capo suggestion in at least one rhythm part (the number is in the tables and in '
        'the `<capo>` element of the XML).',
        '* The check MP3 files are synthesized: they are only for judging the timing. In the browser `index.html` has players.',
        '* Not verified in DLC Builder / Rocksmith yet: the capo encoding (open string 0, fretted notes absolute), two Rhythm '
        'arrangements in one song, the strumming feel.']
    assert got.replace('\r\n', '\n') == '\n'.join(exp) + '\n'
    sjj_rs.write_results([reports[2]], tmp_path, 'H')
    got = (tmp_path / 'H' / 'RESULTS.md').read_bytes().decode('utf-8').replace('\r\n', '\n')
    assert '* 0 songs have no tap file yet: none.' in got
    assert '## Failed' not in got
