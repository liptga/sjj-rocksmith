"""tests/sandbox/run_sandbox.py without a Sandbox: the configuration, the run folder and the verdict of a finished run."""
import importlib.util
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location('run_sandbox', Path(__file__).parent / 'sandbox' / 'run_sandbox.py')
RS = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(RS)


def test_wsb_maps_in_read_only_and_out_writable(tmp_path):
    root = ET.fromstring(RS.wsb(tmp_path / 'a&b'))
    folders = [(m.findtext('HostFolder'), m.findtext('SandboxFolder'), m.findtext('ReadOnly'))
               for m in root.iter('MappedFolder')]
    assert folders == [(str(tmp_path / 'a&b' / 'in'), r'C:\sjj-in', 'true'),
                       (str(tmp_path / 'a&b' / 'out'), r'C:\sjj-out', 'false')]
    assert root.findtext('LogonCommand/Command').endswith(r'-File C:\sjj-in\bootstrap.ps1')
    assert root.findtext('Networking') == 'Enable'


def test_prepare_copies_the_zip_the_scripts_and_the_items(tmp_path):
    z = tmp_path / 'sjj-rocksmith-9.9.9.zip'
    z.write_bytes(b'zip')
    run = RS.prepare(z, ['dotnet', 'git'], tmp_path / 'runs')
    assert sorted(p.name for p in (run / 'in').iterdir()) == ['bootstrap.ps1', 'check_requirements.py', 'items.txt',
                                                              'sjj-rocksmith-9.9.9.zip']
    assert (run / 'in' / 'items.txt').read_text() == 'dotnet git'
    assert (run / 'out').is_dir()
    assert not any((run / 'out').iterdir())
    assert ET.fromstring((run / 'sandbox.wsb').read_text()).tag == 'Configuration'


def _finished(out, steps, rows):
    out.mkdir()
    (out / 'result.json').write_text('\ufeff' + json.dumps({'steps': steps}), encoding='utf-8')
    if rows is not None:
        (out / 'requirements.json').write_text(json.dumps(rows), encoding='utf-8')


def _step(ok=True):
    return {'ok': ok, 'exit': 0 if ok else 1, 'seconds': 3}


def _row(key, ok):
    return {'key': key, 'ok': ok, 'status': f'{key} status'}


def test_verdict_passes_when_every_step_passed_and_the_installed_rows_are_green(tmp_path):
    steps = {s: _step() for s in RS.STEPS}
    _finished(tmp_path / 'out', steps, [_row('dotnet', True), _row('wwise', False), _row('jdk', False)])
    ok, lines = RS.verdict(tmp_path / 'out', ['dotnet', 'wwise'])
    assert ok
    assert lines[0] == 'prepare   ok (3 s, exit 0, log: out/prepare.log)'
    assert '  MISSING wwise status' in lines                         # Wwise itself is never installed


@pytest.mark.parametrize('steps, rows, flag', [
    ({**{s: _step() for s in RS.STEPS}, 'install': _step(False)}, [_row('dotnet', True)], 'install   FAILED'),
    ({s: _step() for s in RS.STEPS if s != 'check'}, None, 'check     not run'),
    ({s: _step() for s in RS.STEPS}, [_row('dotnet', False)], '<- installed, should be ok'),
    ({s: _step() for s in RS.STEPS}, [], None),
])
def test_verdict_fails_on_a_failed_step_a_red_installed_row_or_no_rows(tmp_path, steps, rows, flag):
    _finished(tmp_path / 'out', steps, rows)
    ok, lines = RS.verdict(tmp_path / 'out', ['dotnet'])
    assert not ok
    assert flag is None or any(flag in line for line in lines)


def test_main_needs_the_zip(tmp_path, capsys):
    with pytest.raises(SystemExit):
        RS.main(['--zip', str(tmp_path / 'missing.zip')])
    assert 'make_release.py --no-git' in capsys.readouterr().err


def test_verdict_wants_the_directx_runtime_once_wwise_was_installed(tmp_path):
    steps = {s: _step() for s in RS.STEPS}
    _finished(tmp_path / 'out', steps, [_row('wwise', False), _row('directx', False)])
    assert RS.verdict(tmp_path / 'out', ['dotnet'])[0]                  # not asked for: fine
    ok, lines = RS.verdict(tmp_path / 'out', ['wwise'])
    assert not ok
    assert '  MISSING directx status   <- installed, should be ok' in lines
