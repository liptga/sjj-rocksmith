"""Build the built-in tone catalogue from tones of the official game (a developer tool).

The catalogue (`tools/sjjrs/packages_default.json` -> `tones`) holds 22 tones, each taken from a tone of the
official Rocksmith 2014 game: the first tone in the input whose `Name` is the source name of the table below and
whose PSARC file is official (`rs_tones.is_official`: `songs.psarc` or a `<name>_p.psarc` DLC; custom DLC reuse
official tone names, so they are ignored). The source name only builds the catalogue; it is not stored.

Every entry is `{instrument, base_tone (= the catalogue name), in_project: true, title, description, style,
label: {H, E, X}, gear}`. `gear` is the official tone's `GearList`, `ToneDescriptors`, `NameSeparator` and
`Volume`, with `Key` = the catalogue name and `Name` = the display name, and `nudge` applied: so that the tone is
not a byte copy of the official one, one knob of every gear piece and the Volume move by the smallest step.

Knob ranges come from DLC Builder's gear data (`samples/DLCBuilder.Domain/Tones/tone_gear_data.json` of the
Rocksmith2014.NET clone, path in the RS2014NET environment variable, default `data/rs2014net/Rocksmith2014.NET`
beside this repository): `Knobs[].Key/MinValue/MaxValue` of every gear piece.

Usage: `python tools/tone_catalogue.py TONES.json [--gear-data FILE] [--write tools/sjjrs/packages_default.json]`,
TONES.json being the output of `tools/rs_tones.py`. Without `--write` the catalogue is printed as JSON; with it
only the `tones` section of that file is replaced (the rest of the file is kept as it is).
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from pathlib import Path

from rs_tones import is_official

REPO = Path(__file__).resolve().parent.parent
GEAR_DATA_REL = Path('samples') / 'DLCBuilder.Domain' / 'Tones' / 'tone_gear_data.json'
MIN_KNOB_RANGE = 10  # a knob with a smaller range (a switch, a 1-5 selector) is not nudged
VOLUME_STEP = 0.1

# (name, display name, labels H / E / X, source tone Name, style, instrument), in catalogue order
TABLE = [
    ('lead_clean', 'Lead Clean', ('tiszta', 'clean', 'clean'), 'ForAFool_clean', 'indie pop', 'guitar'),
    ('lead_warm', 'Lead Warm', ('meleg', 'warm', 'warm'), 'Jessica_clean',
     '70s southern rock', 'guitar'),
    ('lead_drive', 'Lead Drive', ('overdrive', 'overdrive', 'Overdrive'), 'BlackMagic_dist', '70s Latin rock',
     'guitar'),
    ('lead_echo', 'Lead Echo', ('visszhang', 'echo', 'Echo'), 'EveryBreath_clean', '80s pop rock', 'guitar'),
    ('lead_tremolo', 'Lead Tremolo', ('tremoló', 'tremolo', 'Tremolo'), 'SpaceOddity_lead', '60s folk rock',
     'guitar'),
    ('lead_blues', 'Lead Blues', ('blues', 'blues', 'Blues'), 'TheThrillIsGone_clean', '60s blues', 'guitar'),
    ('lead_twang', 'Lead Twang', ('twang', 'twang', 'Twang'), 'driftaway_twang', '70s soul',
     'guitar'),
    ('lead_jazz', 'Lead Jazz', ('jazz', 'jazz', 'Jazz'), 'SelfDestruct_jazz', 'jazz rock',
     'guitar'),
    ('rhythm_clean', 'Rhythm Clean', ('tiszta', 'clean', 'clean'), 'bobmthre_clean', '70s reggae', 'guitar'),
    ('rhythm_crunch', 'Rhythm Crunch', ('crunch', 'crunch', 'Crunch'), 'WalkThisWay_dist', '70s hard rock',
     'guitar'),
    ('guitar_acoustic', 'Acoustic', ('akusztikus', 'acoustic', 'akustisch'), 'SpaceOddity_acoustic',
     '60s folk rock', 'guitar'),
    ('guitar_12string', 'Acoustic 12-String', ('12 húros', '12-string', '12-saitig'), 'Alive_12str',
     '90s grunge', 'guitar'),
    ('guitar_fingerpick', 'Acoustic Fingerpick', ('akusztikus, pengetve', 'acoustic, picked', 'akustisch, gezupft'),
     'ForAFool_Acoustic', 'indie pop', 'guitar'),
    ('guitar_chorus', 'Clean Chorus', ('chorus', 'chorus', 'Chorus'), 'CureJustLike_chorus', '80s new wave',
     'guitar'),
    ('guitar_tremolo', 'Clean Tremolo', ('tremoló', 'tremolo', 'Tremolo'), 'BornOnTheBayou_trem', '60s swamp rock',
     'guitar'),
    ('bass_default', 'Bass', ('alap', 'standard', 'Standard'), 'TheReaper_bass', '70s soft rock', 'bass'),
    ('bass_vintage', 'Bass Vintage', ('vintage', 'vintage', 'Vintage'), 'CCRHaveYou_bass', '70s country rock',
     'bass'),
    ('bass_mellow', 'Bass Mellow', ('lágy', 'mellow', 'weich'), 'elvisusp_bass', '60s soul pop', 'bass'),
    ('bass_pick', 'Bass Pick', ('pengetős', 'picked', 'Plektrum'), 'Everlong_bass', '90s alternative rock', 'bass'),
    ('bass_chorus', 'Bass Chorus', ('chorus', 'chorus', 'Chorus'), 'CureEndWorld_bass', '80s new wave', 'bass'),
    ('bass_twobeat', 'Bass Two-Beat', ('country', 'country', 'Country'), 'HeavensDoor_bass', '70s folk rock',
     'bass'),
    ('bass_round', 'Bass Round', ('kerek', 'round', 'rund'), 'EveryBreath_bass', '80s pop rock', 'bass'),
]

# the info popup of every tone: (title, text) of the tone tooltips of docs/package-editor-wireframe.html
DESCRIPTIONS = {
    'lead_clean': ('Clean melody',
                   'A clean, round valve-amp tone with a touch of tube spring reverb. Soft attack, no grit: every '
                   'note of the melody stands clear without sounding harsh. Style: indie pop.'),
    'lead_warm': ('Warm clean',
                  'Darker and fuller than lead_clean: the EQ takes off the highs, a plate reverb adds space. Made '
                  'for long, connected legato lines. Style: 70s southern rock.'),
    'lead_drive': ('Singing overdrive',
                   'A germanium drive pedal in front of a British-style amp: light, warm distortion that makes long '
                   'notes sustain and "sing" without getting heavy. Style: 70s Latin rock.'),
    'lead_echo': ('Clean with soft echo',
                  'A compressed clean amp with an analogue delay and hall reverb; every note gets a quiet repeat. '
                  'Spacious and floating. Style: 80s pop rock.'),
    'lead_tremolo': ('Clean with tremolo',
                     'A clean combo with amp tremolo (a gentle, regular pulse in the volume) and spring reverb: '
                     'dreamy and vintage. Style: 60s folk rock.'),
    'lead_blues': ('Warm blues lead',
                   'An almost clean valve combo pushed just to the edge of break-up, with a plate reverb: '
                   'touch-sensitive and warm, made for expressive bends and vibrato. Style: 60s blues.'),
    'lead_twang': ('Bright twang',
                   'A bright, snappy, slightly pushed clean tone with a short plate reverb: the classic country / '
                   'soul guitar sound that cuts through. Style: 70s soul.'),
    'lead_jazz': ('Dark jazz clean',
                  'A solid-state clean amp with the treble rolled off and a digital reverb: dark, mellow, soft '
                  'attack, like a hollow-body jazz guitar. Style: jazz rock.'),
    'rhythm_clean': ('Clean electric strum',
                     'A sparkling clean valve combo with spring and plate reverb: chords ring clearly, the strums '
                     'stay light. Style: 70s reggae.'),
    'rhythm_crunch': ('Crunch',
                      'A British-style amp at medium gain straight into a 4x12 cabinet: chords with bite and body, '
                      'ideal for power chords. Style: 70s hard rock.'),
    'guitar_acoustic': ('Strummed acoustic',
                        'The acoustic emulator with compression: an even, full steel-string sound for strumming and '
                        'for a melody on an acoustic. Style: 60s folk rock.'),
    'guitar_12string': ('12-string acoustic',
                        'An octave-up pedal before the acoustic emulator plus a studio chorus: the shimmering, '
                        'doubled sound of a 12-string guitar. Style: 90s grunge.'),
    'guitar_fingerpick': ('Picked acoustic',
                          'The acoustic emulator into a tube DI and a PA cabinet with a chamber reverb: intimate and '
                          'detailed, every picked string is heard. Style: indie pop.'),
    'guitar_chorus': ('Clean chorus',
                      'A clean combo with compression and chorus: the chorus doubles and slightly detunes every '
                      'note, so simple triads sound wide and shimmering. Style: 80s new wave.'),
    'guitar_tremolo': ('Clean tremolo',
                       'A clean valve combo with a tremolo pedal: chords pulse gently in volume, giving a strummed '
                       'part a swampy, vintage colour. Style: 60s swamp rock.'),
    'bass_default': ('Round finger bass',
                     'A big valve bass head into an 8x10 cabinet with a multi-band compressor: full, round and '
                     'even; the all-round bass sound. Style: 70s soft rock.'),
    'bass_vintage': ('Vintage tube bass',
                     'A small vintage tube bass amp into a 1x15: warm, woody, short notes with a soft attack, the '
                     'sound of old country and gospel records. Style: 70s country rock.'),
    'bass_mellow': ('Soft, warm bass',
                    'A vintage valve bass head into a 2x15 with compression: deep and soft with almost no click, so '
                    'a bass melody can sing. Style: 60s soul pop.'),
    'bass_pick': ('Punchy picked bass',
                  'A modern bass head into a 1x15 with two EQs lifting the upper mids: bright, punchy, a clear '
                  'attack; double stops stay distinct. Style: 90s alternative rock.'),
    'bass_chorus': ('Bass chorus',
                    'A chorus pedal in front of the valve bass head: a wide, shimmering, slightly detuned sheen, '
                    'typical of melodic 80s bass lines. Style: 80s new wave.'),
    'bass_twobeat': ('Two-beat bass',
                     'A compact bass amp into an 8x10 cabinet with a compressor and an EQ: tight, short, punchy notes '
                     'that leave room between the beats, so the root and the fifth bounce. The bass of country and '
                     'gospel bands. Style: 70s folk rock.'),
    'bass_round': ('Round bass',
                   'A clean bass amp into an 8x10 cabinet with only an EQ, no compressor: round, open notes with a '
                   'natural decay, so every note of a broken chord rings evenly. Made for steady ballad arpeggios. '
                   'Style: 80s pop rock.'),
}


class CatalogueError(ValueError):
    pass


def default_gear_data() -> Path:
    """DLC Builder's gear data in the Rocksmith2014.NET clone (RS2014NET, default data/rs2014net/...)."""
    clone = os.environ.get('RS2014NET') or str(REPO / 'data' / 'rs2014net' / 'Rocksmith2014.NET')
    return Path(clone) / GEAR_DATA_REL


def knob_ranges(gear_data: list[dict]) -> dict[str, tuple[float, float]]:
    """`{knob key: (min, max)}` of every knob of DLC Builder's gear data."""
    return {knob['Key']: (knob['MinValue'], knob['MaxValue'])
            for piece in gear_data for knob in piece.get('Knobs') or []}


def _nudge_volume(volume) -> float:
    value = float(volume)
    return min(0.0, round(value + VOLUME_STEP, 6))


def _clamp_knobs(knobs: dict, knob_ranges: dict[str, tuple[float, float]]) -> None:
    """Clamps every knob value with a known range into that range (in place)."""
    for key in knobs:
        if key in knob_ranges:
            low, high = knob_ranges[key]
            knobs[key] = min(max(knobs[key], low), high)


def _nudge_first_knob(knobs: dict, knob_ranges: dict[str, tuple[float, float]]) -> None:
    """Moves the first knob (by name) with a wide enough range by 1, down when +1 would pass its max (in place)."""
    for key in sorted(knobs):
        if key not in knob_ranges:
            continue
        low, high = knob_ranges[key]
        if high - low < MIN_KNOB_RANGE:
            continue
        knobs[key] = knobs[key] + 1 if knobs[key] + 1 <= high else knobs[key] - 1
        return


def nudge(gear: dict, knob_ranges: dict[str, tuple[float, float]]) -> dict:
    """A copy of `gear` with one knob of every gear piece and the Volume moved by the smallest step.

    Per piece of `GearList` with knobs: the knobs sorted by name, the first one whose range (max - min) is at
    least MIN_KNOB_RANGE gets +1, or -1 when +1 would go above its max; a knob missing from the ranges is
    skipped. A knob with an empty key (some official tones have one, DLC Builder's gear data does not) is dropped;
    a knob value outside its range (EveryBreath_bass has an amp LoShift of 2 on a 0-1 switch) is clamped into it first.
    `Volume` (a string or a number) becomes a number moved by VOLUME_STEP toward 0, never above 0.
    """
    gear = copy.deepcopy(gear)
    for piece in (gear.get('GearList') or {}).values():
        knobs = (piece or {}).get('KnobValues') or {}
        knobs.pop('', None)
        _clamp_knobs(knobs, knob_ranges)
        _nudge_first_knob(knobs, knob_ranges)
    if 'Volume' in gear:
        gear['Volume'] = _nudge_volume(gear['Volume'])
    return gear


def find_official(tones: list[dict], source: str) -> dict:
    """The first tone named `source` from an official PSARC file of an `rs_tones.py` record list."""
    for record in tones:
        tone = record.get('tone') or {}
        if tone.get('Name') == source and is_official(record.get('psarc') or ''):
            return tone
    raise CatalogueError(f'source tone {source!r} not found in an official PSARC file')


def build(tones: list[dict], knob_ranges: dict[str, tuple[float, float]]) -> dict[str, dict]:
    """The catalogue `{name: entry}` in table order (see the module docstring for the entry schema)."""
    catalogue = {}
    for name, display, (label_h, label_e, label_x), source, style, instrument in TABLE:
        official = find_official(tones, source)
        gear = {'GearList': official.get('GearList') or {}, 'ToneDescriptors': official.get('ToneDescriptors') or [],
                'NameSeparator': official.get('NameSeparator', ' - '), 'Volume': official.get('Volume', 0),
                'Key': name, 'Name': display}
        title, text = DESCRIPTIONS[name]
        catalogue[name] = {'instrument': instrument, 'base_tone': name, 'in_project': True, 'title': title,
                           'description': text, 'style': style,
                           'label': {'H': label_h, 'E': label_e, 'X': label_x},
                           'gear': nudge(gear, knob_ranges)}
    return catalogue


def write_tones(path: str | Path, catalogue: dict[str, dict]) -> None:
    """Replaces only the `tones` section of a package configuration file."""
    path = Path(path)
    config = json.loads(path.read_text(encoding='utf-8'))
    config['tones'] = catalogue
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='Build the built-in tone catalogue from official Rocksmith tones.')
    ap.add_argument('tones', help='output JSON of rs_tones.py')
    ap.add_argument('--gear-data', default=None, help="DLC Builder's tone_gear_data.json (default: in the "
                                                      'Rocksmith2014.NET clone)')
    ap.add_argument('--write', default=None, help='package configuration file whose tones section is replaced')
    args = ap.parse_args(argv)
    gear_path = Path(args.gear_data) if args.gear_data else default_gear_data()
    ranges = knob_ranges(json.loads(gear_path.read_text(encoding='utf-8-sig')))
    tones = json.loads(Path(args.tones).read_text(encoding='utf-8'))
    try:
        catalogue = build(tones, ranges)
    except CatalogueError as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 1
    if args.write:
        write_tones(args.write, catalogue)
        print(f'{len(catalogue)} tones -> {args.write}')
    else:
        print(json.dumps(catalogue, indent=2))  # ASCII escapes: a Windows console cannot print every label
    return 0


if __name__ == '__main__':  # pragma: no cover
    sys.exit(main())
