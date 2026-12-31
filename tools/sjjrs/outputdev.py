"""The audio output device key of the PC tap window and the calibration store kept per key.

The tap delay measured by a calibration (sjjrs/calibration.py) depends on where the
sound comes out: a Bluetooth headset or a USB DAC adds latency that the API does not always report. So every
calibration is stored under the key of the output it was made on, and the tap window asks for a new calibration
when the current output has none.

Key (`current_key`): `"<host API name>: <device name>"` of the default output device - the one `TapPlayer`
(tools/tap_marker.py) opens its `sounddevice` stream on, e.g. `"MME: Speakers (Realtek(R) Audio)"`. MME, the
default host API on Windows, cuts device names to 31 characters; `full_name` takes the whole name from the
listing of another host API when it is unambiguous.
PortAudio reads the device list once, when it is initialised: without a re-initialisation a change of the Windows
default output (plugging in a headset) is not seen. `current_key(refresh=True)` therefore re-initialises PortAudio
first - which closes every open stream, so it must only be called while nothing plays (before a Play).

Store (`store_path`, `load`, `save`, `put`): `data/tap_calibration.json` (under `config.data_dir`, gitignored: it
belongs to this machine), the JSON format shared with the Android app (which keeps the same JSON in its
SharedPreferences): `{"<output key>": <calibration.entry(...)>, ...}`. A missing, unreadable or corrupt file reads
as an empty store, so a broken file only means "calibrate again".
"""
import json
import os
from pathlib import Path

from sjjrs import config

STORE_NAME = 'tap_calibration.json'
MME_NAME_LEN = 31    # MME device names are cut to this length


def key(hostapi, device):
    """The key of an output device: '<host API name>: <device name>' (blanks squeezed, 'unknown' for empty)."""
    def tidy(s):
        return ' '.join(str(s or '').split()) or 'unknown'
    return f'{tidy(hostapi)}: {tidy(device)}'


def full_name(name, devices):
    """The untruncated device name: MME (the default host API on Windows) cuts names to 31 characters, the other
    host APIs list the same device with its whole name - taken when exactly one longer output name starts with it."""
    if len(name) != MME_NAME_LEN:
        return name
    longer = {d['name'] for d in devices
              if d.get('max_output_channels', 0) > 0 and len(d['name']) > len(name) and d['name'].startswith(name)}
    return longer.pop() if len(longer) == 1 else name


def current_key(refresh=True, sd=None):
    """The key of the default output device that the tap window plays through ('unknown: unknown' if unreadable).

    `refresh` re-initialises PortAudio first so that a changed Windows default output is seen; it closes open
    streams, so call it only while nothing plays. `sd` is the sounddevice module (tests pass a fake)."""
    try:
        if sd is None:  # pragma: no cover - the real module; the tests pass a fake one
            import sounddevice as sd
        if refresh:
            sd._terminate()
            sd._initialize()
        dev = sd.query_devices(kind='output')
        return key(sd.query_hostapis(dev['hostapi'])['name'], full_name(dev['name'], sd.query_devices()))
    except Exception:
        return key(None, None)


def store_path(cfg):
    """data_dir/tap_calibration.json of the configuration."""
    return config.data_dir(cfg) / STORE_NAME


def load(path):
    """The calibration store {key: entry}; empty when the file is missing, unreadable or not a JSON object."""
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, dict)}


def save(path, store):
    """Write the store atomically (a temporary file next to it, then a rename)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(store, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    os.replace(tmp, path)


def put(path, output_key, entry):
    """Store (or replace) the calibration of one output device and return the whole store."""
    store = load(path)
    store[output_key] = entry
    save(path, store)
    return store


def get(path, output_key):
    """The stored calibration of an output device (None when it has none)."""
    return load(path).get(output_key)
