"""The output device key and the calibration store of the PC tap window (sjjrs/outputdev.py)."""
import json

from sjjrs import outputdev as O


class FakeSd:
    """The bits of sounddevice that current_key uses; records the PortAudio re-initialisation."""

    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def _terminate(self):
        self.calls.append('terminate')

    def _initialize(self):
        self.calls.append('initialize')

    def query_devices(self, kind=None):
        if kind is None:
            return [{'name': 'x', 'max_output_channels': 2}]
        if self.fail:
            raise RuntimeError('no device')
        return {'name': ' Speakers  (Realtek(R) Audio) ', 'hostapi': 2}

    def query_hostapis(self, index):
        return {'name': ['MME', 'Windows DirectSound', 'Windows WASAPI'][index]}


def test_key_formatting():
    assert O.key('Windows WASAPI', 'Speakers (Realtek(R) Audio)') == 'Windows WASAPI: Speakers (Realtek(R) Audio)'
    assert O.key(' MME ', 'Headset\n(BT)') == 'MME: Headset (BT)'
    assert O.key(None, '') == 'unknown: unknown'


def test_current_key_reinitialises_portaudio_first():
    sd = FakeSd()
    assert O.current_key(sd=sd) == 'Windows WASAPI: Speakers (Realtek(R) Audio)'
    assert sd.calls == ['terminate', 'initialize']
    sd = FakeSd()
    assert O.current_key(refresh=False, sd=sd) == 'Windows WASAPI: Speakers (Realtek(R) Audio)'
    assert sd.calls == []


def test_full_name_undoes_the_mme_truncation():
    cut = 'DELL C5519Q (NVIDIA High Defini'
    assert len(cut) == O.MME_NAME_LEN
    devices = [{'name': cut, 'max_output_channels': 2},
               {'name': 'DELL C5519Q (NVIDIA High Definition Audio)', 'max_output_channels': 2},
               {'name': 'DELL C5519Q (NVIDIA High Definition Audio)', 'max_output_channels': 8},
               {'name': 'DELL C5519Q (NVIDIA High Definition Audio) mic', 'max_output_channels': 0},
               {'name': 'Speakers (Realtek(R) Audio)'}]
    assert O.full_name(cut, devices) == 'DELL C5519Q (NVIDIA High Definition Audio)'
    assert O.full_name(cut, devices + [{'name': cut + 'X', 'max_output_channels': 2}]) == cut     # ambiguous
    assert O.full_name(cut, []) == cut
    assert O.full_name('Speakers', devices) == 'Speakers'                                       # not cut


def test_current_key_unreadable_device():
    assert O.current_key(sd=FakeSd(fail=True)) == 'unknown: unknown'


def test_store_path_is_under_the_data_dir(tmp_path):
    assert O.store_path({'data_dir': str(tmp_path)}) == tmp_path / 'tap_calibration.json'


def test_store_round_trip(tmp_path):
    p = tmp_path / 'sub' / 'tap_calibration.json'
    assert O.load(p) == {}
    assert O.get(p, 'k') is None
    e1 = {'offset_ms': 47.3, 'se_ms': 2.1, 'pieces': {'cal_01_click': {'n_ref': 10}}, 'fit': None,
          'date': '2026-11-08', 'app_version': '1.0.3', 'device': 'Dell Inc. Latitude 5410'}
    O.put(p, 'MME: Speakers', e1)
    store = O.put(p, 'MME: Headset (Bluetooth)', dict(e1, offset_ms=210.0))
    assert set(store) == {'MME: Speakers', 'MME: Headset (Bluetooth)'}
    assert O.load(p) == store
    assert O.get(p, 'MME: Speakers') == e1
    O.put(p, 'MME: Speakers', dict(e1, offset_ms=50.0))
    assert O.get(p, 'MME: Speakers')['offset_ms'] == 50.0
    assert not (tmp_path / 'sub' / 'tap_calibration.json.tmp').exists()


def test_missing_or_corrupt_file_is_an_empty_store(tmp_path):
    p = tmp_path / 'tap_calibration.json'
    assert O.load(p) == {}
    p.write_text('{not json', encoding='utf-8')
    assert O.load(p) == {}
    p.write_text('[1, 2]', encoding='utf-8')
    assert O.load(p) == {}
    p.write_text(json.dumps({'good': {'offset_ms': 1.0}, 'bad': 3}), encoding='utf-8')
    assert O.load(p) == {'good': {'offset_ms': 1.0}}
    p.write_bytes(b'\xff\xfe\x00')
    assert O.load(p) == {}
