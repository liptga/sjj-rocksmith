import json
import subprocess
import sys
from dataclasses import replace
from fractions import Fraction as Fr
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

from conftest import make_plan
from sjjrs import arrange as AR
from sjjrs import audio as AU
from sjjrs import config, rsxml
from sjjrs import variants as VR

SR = 22050


# ------------------------------------------------------------------------------------------- config

def test_config_load_and_data_dir(tmp_path, monkeypatch):
    p = tmp_path / 'c.json'
    p.write_text(json.dumps({'data_dir': 'x', 'languages': ['H']}), encoding='utf-8')
    cfg = config.load(p)
    assert cfg['languages'] == ['H']
    assert config.data_dir(cfg) == config.ROOT / 'x'
    assert config.data_dir({'data_dir': str(tmp_path)}) == tmp_path
    assert config.data_dir({}) == config.ROOT / 'data'


def test_config_load_reads_the_file_named_by_the_environment(tmp_path, monkeypatch):
    p = tmp_path / 'other.json'
    p.write_text('{"data_dir": "x"}', encoding='utf-8')
    monkeypatch.setenv('SJJ_CONFIG', str(p))
    assert config.path() == p
    assert config.load() == {'data_dir': 'x'}


def test_config_path_defaults_to_path(monkeypatch):
    monkeypatch.delenv('SJJ_CONFIG', raising=False)
    assert config.path() == config.PATH


def test_config_default_file_is_the_repository_settings(monkeypatch):
    monkeypatch.delenv('SJJ_CONFIG', raising=False)
    cfg = config.load()
    assert cfg['recordings']['songs'] == 151
    assert {'scores', 'recordings', 'rocksmith', 'languages'} <= set(cfg)


def test_config_errors_stop_with_a_message(tmp_path):
    with pytest.raises(SystemExit) as e:
        config.load(tmp_path / 'missing.json')
    assert 'cannot read the settings file' in str(e.value)
    bad = tmp_path / 'bad.json'
    bad.write_text('{not json', encoding='utf-8')
    with pytest.raises(SystemExit):
        config.load(bad)


def test_version_reads_the_version_file(tmp_path):
    p = tmp_path / 'VERSION'
    p.write_text(' 1.2.3 \n', encoding='utf-8')
    assert config.version(p) == '1.2.3'


def test_version_errors_stop_with_a_message(tmp_path):
    with pytest.raises(SystemExit) as e:
        config.version(tmp_path / 'missing')
    assert 'cannot read the version file' in str(e.value)
    empty = tmp_path / 'VERSION'
    empty.write_text('  \n', encoding='utf-8')
    with pytest.raises(SystemExit) as e:
        config.version(empty)
    assert 'is empty' in str(e.value)


def test_gen_dir_is_data_dir_slash_v_version(tmp_path, monkeypatch):
    v = tmp_path / 'VERSION'
    v.write_text('9.9.9', encoding='utf-8')
    monkeypatch.setattr(config, 'VERSION_PATH', v)
    assert config.gen_dir({'data_dir': str(tmp_path)}) == tmp_path / 'V9.9.9'
    assert config.gen_dir({}) == config.ROOT / 'data' / 'V9.9.9'


# ------------------------------------------------------------------------------------------- audio

def test_ffmpeg_exe_found_or_fallback(monkeypatch):
    assert AU.ffmpeg_exe()
    import imageio_ffmpeg
    monkeypatch.setattr(imageio_ffmpeg, 'get_ffmpeg_exe', lambda: (_ for _ in ()).throw(RuntimeError('none')))
    assert AU.ffmpeg_exe() == 'ffmpeg'


def tone(seconds=1.0, f=440, sr=SR):
    k = np.arange(int(seconds * sr)) / sr
    return (0.3 * np.sin(2 * np.pi * f * k)).astype(np.float32)


@pytest.mark.parametrize('kind', ['ogg', 'mp3'])
def test_encode_and_duration(tmp_path, kind):
    y = tone(1.0)
    path = tmp_path / f'a.{kind}'
    AU.encode(path, np.stack([y, y], axis=1), SR, kind)
    assert path.stat().st_size > 500
    assert AU.duration(path) == pytest.approx(1.0, abs=0.1)


def test_encode_accepts_channels_first_and_mono(tmp_path):
    y = tone(0.5)
    AU.encode(tmp_path / 'a.ogg', np.stack([y, y]), SR, 'ogg')          # (channels, samples)
    AU.encode(tmp_path / 'b.ogg', y, SR, 'ogg')                         # one-dimensional
    assert AU.duration(tmp_path / 'a.ogg') == pytest.approx(0.5, abs=0.1)
    assert AU.duration(tmp_path / 'b.ogg') == pytest.approx(0.5, abs=0.1)


def test_load_stereo_duplicates_mono(tmp_path):
    p = tmp_path / 'm.wav'
    sf.write(str(p), tone(0.5), SR)
    y = AU.load_stereo(p, sr=SR)
    assert y.shape[0] == 2
    assert np.allclose(y[0], y[1])
    sf.write(str(tmp_path / 's.wav'), np.stack([tone(0.5), tone(0.5, 880)], axis=1), SR)
    y2 = AU.load_stereo(tmp_path / 's.wav', sr=SR)
    assert y2.shape[0] == 2
    assert not np.allclose(y2[0], y2[1])


def test_rocksmith_ogg_adds_or_cuts_silence(tmp_path):
    src = tmp_path / 'src.wav'
    sf.write(str(src), tone(1.0), SR)
    n = AU.rocksmith_ogg(tmp_path / 'a.ogg', src, 2.0, sr=SR)
    assert n == pytest.approx(3.0, abs=0.01)
    assert AU.duration(tmp_path / 'a.ogg') == pytest.approx(3.0, abs=0.1)
    y = AU.load_stereo(tmp_path / 'a.ogg', sr=SR)
    assert np.abs(y[:, :int(1.9 * SR)]).max() < 0.02                       # the lead-in is silent
    assert np.abs(y[:, int(2.2 * SR):int(2.8 * SR)]).max() > 0.1
    n = AU.rocksmith_ogg(tmp_path / 'b.ogg', src, -0.4, sr=SR)
    assert n == pytest.approx(0.6, abs=0.01)


def test_rocksmith_ogg_uses_a_passed_signal_without_decoding(tmp_path, monkeypatch):
    monkeypatch.setattr(AU, 'load_stereo', lambda *a, **k: pytest.fail('decoded again'))
    y = np.stack([tone(1.0), tone(1.0)])
    n = AU.rocksmith_ogg(tmp_path / 'a.ogg', 'missing.mp3', 1.0, sr=SR, y=y)
    assert n == pytest.approx(2.0, abs=0.01)


def test_encode_leaves_no_partial_file_when_ffmpeg_fails(tmp_path, monkeypatch):
    def boom(*a, **kw):
        raise subprocess.CalledProcessError(1, 'ffmpeg')
    monkeypatch.setattr(subprocess, 'run', boom)
    path = tmp_path / 'a.ogg'
    samples = tone(1.0)
    with pytest.raises(subprocess.CalledProcessError):
        AU.encode(path, samples, SR, 'ogg')
    assert list(tmp_path.iterdir()) == []                 # no final file, no leftover .part file


def test_rocksmith_ogg_retries_a_short_encode_and_succeeds_once_it_is_not(tmp_path, monkeypatch):
    src = tmp_path / 'src.wav'
    sf.write(str(src), tone(5.0), SR)
    calls = []

    def flaky_encode(path, data, sr, kind):
        calls.append(path)
        dur = 0.05 if len(calls) == 1 else data.shape[0] / sr    # the first attempt is a truncated/killed ffmpeg
        sf.write(str(path), tone(dur, sr=sr), sr)
    monkeypatch.setattr(AU, 'encode', flaky_encode)
    n = AU.rocksmith_ogg(tmp_path / 'a.ogg', src, 0.0, sr=SR)
    assert n == pytest.approx(5.0, abs=0.01)
    assert len(calls) == 2


def test_rocksmith_ogg_raises_if_every_attempt_comes_out_too_short(tmp_path, monkeypatch):
    src = tmp_path / 'src.wav'
    sf.write(str(src), tone(5.0), SR)
    calls = []

    def truncated_encode(path, data, sr, kind):
        calls.append(path)
        sf.write(str(path), tone(0.05, sr=sr), sr)         # simulates a crashed/killed ffmpeg under parallel load
    monkeypatch.setattr(AU, 'encode', truncated_encode)
    with pytest.raises(RuntimeError, match='expected'):
        AU.rocksmith_ogg(tmp_path / 'a.ogg', src, 0.0, sr=SR, retries=3)
    assert len(calls) == 3


def test_hz():
    assert AU._hz(69) == pytest.approx(440)
    assert AU._hz(81) == pytest.approx(880)
    assert list(AU._hz([57, 69])) == pytest.approx([220, 440])


def test_tone_is_written_in_place_and_edge_cases_are_ignored():
    out = np.zeros(SR)
    AU._tone(out, SR, 0.1, 0.3, 60, 0.5, 1.0)
    assert np.abs(out[int(0.15 * SR):int(0.3 * SR)]).max() > 0.1
    assert np.abs(out[:int(0.09 * SR)]).max() == 0
    before = out.copy()
    AU._tone(out, SR, -1.0, 0.3, 60, 0.5, 1.0)                              # before the start
    AU._tone(out, SR, 0.5, 0.0, 60, 0.5, 1.0, release=0.0001)                               # too short
    AU._tone(out, SR, 0.99, 5.0, 60, 0.5, 1.0)                              # runs past the end
    assert np.array_equal(out, before)
    long = np.zeros(SR * 10)
    AU._tone(long, SR, 0.0, 7.0, 60, 0.5, 0.1)                              # a very long note has no release ramp
    assert np.abs(long[:int(6 * SR)]).max() > 0


@pytest.fixture
def tl(song):
    return rsxml.Timeline(song, make_plan(song, spq=0.5))


@pytest.mark.parametrize('builder', [lambda s: AR.build_bass(s), lambda s: AR.build_lead(s),
                                     lambda s: AR.build_rhythm(s, False), lambda s: AR.build_rhythm_arp(s)])
def test_synth_part_has_sound_at_the_notes(song, tl, builder):
    part = builder(song)
    out = AU.synth_part(part, tl, SR)
    assert len(out) == int((tl.plan.duration + 2) * SR)
    t_first = float(tl.plan.time_at(0))
    assert np.abs(out[int((t_first + 0.02) * SR):int((t_first + 0.3) * SR)]).max() > 0.01
    assert np.abs(out[:int((t_first - 0.1) * SR)]).max() == 0


def test_synth_part_rhythm_with_a_capo_uses_it_for_open_strings(song, tl):
    part = AR.build_rhythm(song, False)
    part.capo = 2
    out = AU.synth_part(part, tl, SR)
    assert np.abs(out).max() > 0.01


@pytest.mark.parametrize('name', [*VR.of('lead'), *VR.of('rhythm')])
def test_synth_part_every_guitar_variant_plays_its_single_notes(song, tl, name):
    """Every guitar arrangement's check audio sounds its notes (rhythm_finger, all notes, was once silent)."""
    part = AR.Part(name, 6, notes=[AR.Note(Fr(0), Fr(1), 61, 4, 2, hopo_from=3)])    # no strums
    out = AU.synth_part(part, tl, SR)
    t_first = float(tl.plan.time_at(0))
    assert np.abs(out[int((t_first + 0.02) * SR):int((t_first + 0.3) * SR)]).max() > 0.01


def _rendered(tl, name, notes=(), strums=(), templates=()):
    part = AR.Part(name, 6, notes=list(notes), strums=list(strums), templates=list(templates), open=[28, 33, 38, 43])
    return AU.synth_part(part, tl, SR)


def _window(out, tl, a, b):
    t = float(tl.plan.time_at(0))
    return out[int((t + a) * SR):int((t + b) * SR)]


@pytest.mark.parametrize('name', ['lead', 'bass', 'rhythm_full'])
def test_synth_part_a_palm_muted_note_is_short_and_soft(tl, name):
    plain = _rendered(tl, name, [AR.Note(Fr(0), Fr(4), 57, 4, 2)])
    muted = _rendered(tl, name, [AR.Note(Fr(0), Fr(4), 57, 4, 2, palm_mute=True)])
    assert 0.01 < np.abs(_window(muted, tl, 0.0, 0.2)).max() < np.abs(_window(plain, tl, 0.0, 0.2)).max()
    assert np.abs(_window(muted, tl, 1.0, 1.5)).max() == 0 < np.abs(_window(plain, tl, 1.0, 1.5)).max()


@pytest.mark.parametrize('name, info', [('rhythm', {}), ('bass', {}),
                                        ('rhythm_bassline', {'source': 'bass'})])    # a guitar copy of a bass part
def test_synth_part_a_palm_muted_strum_is_short_and_soft(tl, name, info):
    tpl = [AR.Template('E5', (0, 2, 2, -1, -1, -1), (-1, 1, 1, -1, -1, -1))]
    part = AR.Part(name, 6, strums=[AR.Strum(Fr(0), Fr(4), 0, 0)], templates=tpl, open=[40, 45, 50, 55], info=info)
    plain = AU.synth_part(part, tl, SR)
    muted = AU.synth_part(replace(part, strums=[AR.Strum(Fr(0), Fr(4), 0, 0, palm_mute=True)]), tl, SR)
    assert 0 < np.abs(_window(muted, tl, 0.0, 0.2)).max() < np.abs(_window(plain, tl, 0.0, 0.2)).max()
    assert np.abs(_window(muted, tl, 1.0, 1.5)).max() == 0 < np.abs(_window(plain, tl, 1.0, 1.5)).max()


def _peak_hz(x):
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return np.fft.rfftfreq(len(x), 1 / SR)[spec.argmax()]


def test_synth_part_a_harmonic_sounds_its_midi_with_a_bell_like_envelope(tl):
    plain = _rendered(tl, 'lead', [AR.Note(Fr(0), Fr(4), 67, 3, 12)])
    harm = _rendered(tl, 'lead', [AR.Note(Fr(0), Fr(4), 67, 3, 12, harmonic=True)])
    assert _peak_hz(_window(harm, tl, 0.05, 0.45)) == pytest.approx(AU._hz(67), rel=0.02)
    late, early = np.abs(_window(harm, tl, 1.2, 1.4)).max(), np.abs(_window(harm, tl, 0.0, 0.2)).max()
    assert late / early > np.abs(_window(plain, tl, 1.2, 1.4)).max() / np.abs(_window(plain, tl, 0.0, 0.2)).max()


@pytest.mark.parametrize('beat, step', [(0.2, 1 / 12), (1.0, 0.25)])     # 20 a second would be: capped at 12
def test_synth_part_a_tremolo_note_is_re_struck_every_sixteenth(tl, monkeypatch, beat, step):
    starts = []
    monkeypatch.setattr(AU, '_beat_seconds', lambda plan: beat)
    monkeypatch.setattr(AU, '_tone', lambda out, sr, t0, dur, *a, **k: starts.append((t0, dur)))
    _rendered(tl, 'lead', [AR.Note(Fr(0), Fr(2), 57, 4, 2, tremolo=True)])
    t0 = float(tl.plan.time_at(0))
    length = float(tl.plan.time_at(2)) - t0
    first = [round(t - t0, 6) for t, _ in starts if t - t0 < length]                 # the first verse
    assert first == [round(k * step, 6) for k in range(int(length / step + 1e-9))]
    assert all(d <= step + 1e-9 for _, d in starts)


def test_synth_part_a_tremolo_note_sounds(tl):
    out = _rendered(tl, 'lead', [AR.Note(Fr(0), Fr(2), 57, 4, 2, tremolo=True)])
    assert np.abs(_window(out, tl, 0.3, 0.4)).max() > 0.01
    assert AU._beat_seconds(SimpleNamespace(times=[0.0, 0.5])) == 0.75          # too few beats: the default
    assert AU._beat_seconds(SimpleNamespace(times=[0.0, 0.5, 1.0, 1.5])) == 0.5


def test_synth_part_slap_and_pop_are_accented_plain_notes(tl):
    plain = _rendered(tl, 'bass', [AR.Note(Fr(0), Fr(2), 33, 1, 0)])
    for kw in ({'slap': True}, {'pop': True}):
        acc = _rendered(tl, 'bass', [AR.Note(Fr(0), Fr(2), 33, 1, 0, **kw)])
        assert np.allclose(acc, plain * AU.ACCENT_AMP)


def test_synth_part_a_dead_note_is_a_short_pitchless_click(tl):
    plain = _rendered(tl, 'lead', [AR.Note(Fr(0), Fr(4), 57, 4, 2)])
    dead = _rendered(tl, 'lead', [AR.Note(Fr(0), Fr(4), 57, 4, 2, mute=True)])
    assert np.abs(_window(dead, tl, 0.0, AU.MUTE_CLICK)).max() > 0.01
    assert np.abs(_window(dead, tl, AU.MUTE_CLICK + 0.01, 1.0)).max() == 0 < np.abs(_window(plain, tl, 0.1, 1.0)).max()
    assert np.array_equal(dead, _rendered(tl, 'lead', [AR.Note(Fr(0), Fr(4), 60, 4, 5, mute=True)]))   # pitchless


def test_synth_part_a_slapped_dead_note_is_louder(tl):
    dead = _rendered(tl, 'bass', [AR.Note(Fr(0), Fr(2), 33, 1, 3, mute=True)])
    for kw in ({'slap': True}, {'pop': True}):
        acc = _rendered(tl, 'bass', [AR.Note(Fr(0), Fr(2), 33, 1, 3, mute=True, **kw)])
        assert np.allclose(acc, dead * AU.ACCENT_AMP)
        assert np.abs(acc).max() > np.abs(dead).max()


@pytest.mark.parametrize('name, info', [('rhythm', {}), ('bass', {}), ('rhythm_bassline', {'source': 'bass'})])
def test_synth_part_a_scratch_strum_clicks_on_every_string(tl, name, info):
    tpl = [AR.Template('E5', (0, 2, 2, -1, -1, -1), (-1, 1, 1, -1, -1, -1))]
    part = AR.Part(name, 6, strums=[AR.Strum(Fr(0), Fr(4), 0, 0, mute=True, slide_to=1)], templates=tpl,
                   open=[40, 45, 50, 55], info=info)
    out = AU.synth_part(part, tl, SR)
    assert np.abs(_window(out, tl, 0.0, 0.08)).max() > 0
    assert np.abs(_window(out, tl, 0.1, 1.5)).max() == 0


def test_click_is_filtered_noise_that_stays_inside_the_buffer():
    out = np.zeros(SR)
    AU._click(out, SR, 0.1, 1.0)
    burst = out[int(0.1 * SR):int((0.1 + AU.MUTE_CLICK) * SR)]
    assert np.abs(burst).max() == pytest.approx(AU.MUTE_AMP)
    assert not out[:int(0.1 * SR)].any()
    assert not out[int((0.1 + AU.MUTE_CLICK) * SR) + 1:].any()
    spec = np.abs(np.fft.rfft(burst))
    assert spec.max() < 0.2 * spec.sum()                                       # no single pitch dominates
    small = np.zeros(100)
    AU._click(small, SR, 0.0, 1.0)                                             # does not fit: nothing
    AU._click(small, SR, -1.0, 1.0)
    assert not small.any()


def test_synth_part_without_flags_is_unchanged(song, tl):
    for part in (AR.build_lead(song), AR.build_bass(song), AR.build_rhythm(song, False)):
        off = replace(part, notes=[replace(n, palm_mute=False, harmonic=False, tremolo=False, slap=False, pop=False)
                                   for n in part.notes or []],
                      strums=[replace(s, palm_mute=False) for s in part.strums])
        assert np.array_equal(AU.synth_part(part, tl, SR), AU.synth_part(off, tl, SR))


def test_click_track_accents_the_bar_line(tl):
    n = int((tl.plan.duration + 2) * SR)
    c = AU.click_track(tl, SR, n)
    assert len(c) == n
    t0 = float(tl.plan.time_at(0))
    i0 = int(t0 * SR)
    first = np.abs(c[i0:i0 + int(0.03 * SR)]).max()
    second = np.abs(c[i0 + int(0.5 * SR):i0 + int(0.5 * SR) + int(0.03 * SR)]).max()
    assert first > second > 0                                              # accent on beat one
    assert np.abs(c[:int((t0 - 0.2) * SR)]).max() >= 0
    short = AU.click_track(tl, SR, SR)                                     # clicks beyond the buffer are dropped
    assert len(short) == SR


def test_click_track_compound_meter(tmp_path):
    from conftest import build_score
    from sjjrs.score import SongScore
    s = SongScore(build_score(tmp_path / '001_Hat_nyolcad.musicxml', ts='6/8'))
    t = rsxml.Timeline(s, make_plan(s, kinds=('verse',)))
    assert np.abs(AU.click_track(t, SR, int((t.plan.duration + 2) * SR))).max() > 0


def test_check_part_is_normalised_and_as_long_as_asked(song, tl):
    n = int((tl.plan.duration + 2) * SR)
    part = AR.build_bass(song)
    mix = AU.check_part(SR, tl, part, n)
    assert len(mix) == n
    assert 0 < np.abs(mix).max() <= 0.98 + 1e-9                           # the part and the clicks are audible
    assert len(AU.check_part(SR, tl, part, SR)) == SR                      # cut
    longer = AU.check_part(SR, tl, part, n + 3 * SR)                       # padded
    assert len(longer) == n + 3 * SR
    assert np.abs(longer[-SR:]).max() == 0


def test_check_part_has_no_recording_in_it(song, tl):
    """A recording of a sine at a pitch the bass part does not play: it is in the recording file only."""
    n = int((tl.plan.duration + 2) * SR)
    f = 3150.0
    y = 0.4 * np.sin(2 * np.pi * f * np.arange(n) / SR)

    def level(x):
        k = int(round(f * len(x) / SR))
        return np.abs(np.fft.rfft(x))[k - 2:k + 3].max() / len(x)
    assert level(AU.check_recording(y)) > 0.15
    assert level(AU.check_part(SR, tl, AR.build_bass(song), len(y))) < 0.001


def test_check_recording_is_only_attenuated():
    quiet = np.array([0.1, -0.2])
    assert np.array_equal(AU.check_recording(quiet), quiet)
    assert np.abs(AU.check_recording(np.array([0.5, -2.0]))).max() == pytest.approx(0.98)


def test_check_part_with_shared_clicks_equals_own_clicks(song, tl, vocal_items):
    n = int((tl.plan.duration + 2) * SR)
    part = AR.build_bass(song)
    clicks = AU.click_track(tl, SR, n)
    assert np.array_equal(AU.check_part(SR, tl, part, n), AU.check_part(SR, tl, part, n, clicks=clicks))
    assert np.array_equal(AU.check_vocals(SR, tl, vocal_items, n),
                          AU.check_vocals(SR, tl, vocal_items, n, clicks=clicks))
    short = np.zeros(10)                                    # shorter than the track: zero-padded, not an error
    assert len(AU.check_part(SR, tl, part, n, clicks=short)) == n


@pytest.fixture
def vocal_items(song):
    # verse 1 starts at the segment's own q=0, same convention sjj_rs.process_song builds items in
    return [(float(s), float(e), text) for s, e, text in AR.vocals_for_verse(song, 1)]


def test_synth_vocals_has_sound_at_each_syllable(tl, vocal_items):
    out = AU.synth_vocals(vocal_items, tl.plan, SR)
    assert len(out) == int((tl.plan.duration + 2) * SR)
    assert vocal_items                                                     # the fixture song does have lyrics
    t0 = float(tl.plan.time_at(vocal_items[0][0]))
    assert np.abs(out[int(t0 * SR):int((t0 + 0.08) * SR)]).max() > 0.01
    assert np.abs(out[:max(0, int((t0 - 0.1) * SR))]).max() == 0


def test_synth_vocals_without_items_is_silent(tl):
    out = AU.synth_vocals([], tl.plan, SR)
    assert np.abs(out).max() == 0


def test_check_vocals_is_normalised_and_as_long_as_asked(tl, vocal_items):
    n = int((tl.plan.duration + 2) * SR)
    mix = AU.check_vocals(SR, tl, vocal_items, n)
    assert len(mix) == n
    assert 0 < np.abs(mix).max() <= 0.98 + 1e-9                            # the blips and the clicks are audible


def _one_string_strum(name, slide_to, info=None):
    tpl = [AR.Template('C', (-1, -1, -1, 5, -1, -1), (-1, -1, -1, 1, -1, -1))]
    return AR.Part(name, 6, strums=[AR.Strum(Fr(0), Fr(4), 0, 0, slide_to=slide_to)], templates=tpl,
                   open=[40, 45, 50, 55], info=info or {})


@pytest.mark.parametrize('offset', [2, -2])
def test_synth_part_a_sliding_strum_glides_into_the_target_on_time(tl, offset):
    out = AU.synth_part(_one_string_strum('rhythm', offset), tl, SR)
    length = float(tl.plan.time_at(4)) - float(tl.plan.time_at(0))
    assert _peak_hz(_window(out, tl, 0.05, 0.45)) == pytest.approx(AU._hz(60), rel=0.02)
    assert _peak_hz(_window(out, tl, length - 0.012 - 0.0, length + 0.04)) == pytest.approx(AU._hz(60 + offset),
                                                                                           rel=0.02)
    plain = AU.synth_part(_one_string_strum('rhythm', None), tl, SR)
    assert np.abs(_window(plain, tl, length - 0.1, length)).max() == 0     # a plain strum stops after 1.6 s
    assert np.abs(_window(out, tl, length - 0.1, length)).max() > 0.0002   # a sliding one rings into the next


@pytest.mark.parametrize('name, info', [('bass', {}), ('rhythm_bassline', {'source': 'bass'})])
def test_synth_part_a_sliding_strum_glides_on_the_bass_and_its_guitar_copy(tl, name, info):
    out = AU.synth_part(_one_string_strum(name, 2, info), tl, SR)
    plain = AU.synth_part(_one_string_strum(name, None, info), tl, SR)
    assert np.allclose(_window(out, tl, 0.0, 0.3), _window(plain, tl, 0.0, 0.3), atol=1e-6)   # the source pitch
    assert not np.array_equal(out, plain)


def test_synth_part_an_open_string_or_no_offset_does_not_glide(tl):
    plain = AU.synth_part(_one_string_strum('rhythm', None), tl, SR)
    assert np.array_equal(AU.synth_part(_one_string_strum('rhythm', 0), tl, SR), plain)
    tpl = [AR.Template('E', (0, -1, -1, -1, -1, -1), (-1, -1, -1, -1, -1, -1))]
    part = AR.Part('rhythm', 6, strums=[AR.Strum(Fr(0), Fr(4), 0, 0)], templates=tpl, open=[40, 45, 50, 55])
    assert np.array_equal(AU.synth_part(replace(part, strums=[replace(part.strums[0], slide_to=1)]), tl, SR),
                          AU.synth_part(part, tl, SR))
