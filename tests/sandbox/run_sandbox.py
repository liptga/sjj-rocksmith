"""Installation test of a release zip in Windows Sandbox: a fresh Windows 11 with no Python, no winget, no .NET, no Git,
thrown away when its window closes. It tests what a new user's machine goes through: start.cmd's offer to install
Python (and winget, which the Sandbox lacks), the .venv and requirements.txt, and tools/install_requirements.py (the window's "Install
missing..." button) for the chosen items; then the window's requirement finders say which rows are green.

    python tests/sandbox/run_sandbox.py                       # dist/sjj-rocksmith-<VERSION>.zip, the required items
    python tests/sandbox/run_sandbox.py --items dotnet git wwise jdk demucs --zip other.zip
    python tests/sandbox/run_sandbox.py --no-wait             # start it and return; read the run folder later

The Sandbox runs unattended, so its administrator prompts (UAC) are turned off inside it (the .NET and Python
installers ask for one; a real user confirms them). Smart App Control is turned off in it too: a real user has
to turn it off as well (the README says why), and in the Sandbox its evaluation mode made every MSI's signature check
wait 2 minutes (Python's ten MSIs alone took 20 minutes).

Needs: Windows 10/11 Pro or Enterprise with the Windows Sandbox feature on (`Enable-WindowsOptionalFeature -Online
-FeatureName Containers-DisposableClientVM -All` as administrator, then a restart; virtualization on in the BIOS),
internet, about 10 GB of free disk and memory for the Sandbox, the release zip (`python tools/make_release.py
--no-git`). Only one Sandbox runs at a time. The Sandbox has no GPU (the CUDA Demucs branch cannot be tested in it).

Every run gets its own folder testData/sandbox/<time>/ (gitignored): in/ (the zip, bootstrap.ps1,
check_requirements.py, items.txt; read-only in the Sandbox), out/ (one log per step, result.json, requirements.json,
`done` at the end) and sandbox.wsb. Waiting (the default) prints the steps and the requirement rows when `done`
appears and closes the Sandbox; the exit code is 0 when every step passed and every installed item's row is green.
Wwise itself is never installed (the user accepts its licence), so its row stays red; check_requirements.py's own
"directx" row must be green after the wwise item (its DirectX 9 runtime).
"""
import argparse
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REQUIRED_ITEMS = ['dotnet', 'git', 'wwise']
SANDBOX_EXE = Path(r'C:\Windows\System32\WindowsSandbox.exe')
IN, OUT = r'C:\sjj-in', r'C:\sjj-out'
STEPS = ('prepare', 'unzip', 'startcmd', 'install', 'check')
NOT_INSTALLABLE = {'wwise'}            # only its runtimes are installed: the row stays red
INSTALLED_BY = {'directx': 'wwise'}    # check_requirements.py's own rows: the item that installs them


def wsb(run):
    """The Sandbox configuration of a run folder: in/ read-only, out/ writable, bootstrap.ps1 at logon."""
    cmd = f'powershell.exe -NoProfile -ExecutionPolicy Bypass -File {IN}\\bootstrap.ps1'
    return f"""<Configuration>
  <Networking>Enable</Networking>
  <vGPU>Disable</vGPU>
  <MemoryInMB>8192</MemoryInMB>
  <MappedFolders>
    <MappedFolder><HostFolder>{escape(str(run / 'in'))}</HostFolder><SandboxFolder>{IN}</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>{escape(str(run / 'out'))}</HostFolder><SandboxFolder>{OUT}</SandboxFolder><ReadOnly>false</ReadOnly></MappedFolder>
  </MappedFolders>
  <LogonCommand><Command>{escape(cmd)}</Command></LogonCommand>
</Configuration>
"""


def prepare(zip_path, items, base):
    run = base / datetime.now().strftime('%Y%m%d-%H%M%S')
    (run / 'in').mkdir(parents=True)
    (run / 'out').mkdir()
    shutil.copy2(zip_path, run / 'in' / zip_path.name)
    for f in ('bootstrap.ps1', 'check_requirements.py'):
        shutil.copy2(HERE / f, run / 'in' / f)
    (run / 'in' / 'items.txt').write_text(' '.join(items), encoding='utf-8')
    (run / 'sandbox.wsb').write_text(wsb(run), encoding='utf-8')
    return run


def verdict(out, items):
    """(ok, lines) of a finished run's out/ folder."""
    res = json.loads((out / 'result.json').read_text(encoding='utf-8-sig'))
    lines, ok = [], True
    for name in STEPS:
        st = res['steps'].get(name)
        if st is None:
            lines.append(f'{name:9} not run')
            ok = False
            continue
        lines.append(f'{name:9} {"ok" if st["ok"] else "FAILED"} ({st["seconds"]} s, exit {st["exit"]}, '
                     f'log: out/{name}.log)')
        ok = ok and st['ok']
    reqs = out / 'requirements.json'
    rows = json.loads(reqs.read_text(encoding='utf-8')) if reqs.is_file() else []
    for r in rows:
        key = INSTALLED_BY.get(r['key'], r['key'])
        wanted = key in items and r['key'] not in NOT_INSTALLABLE
        lines.append(f'  {"ok     " if r["ok"] else "MISSING"} {r["status"]}' + ('   <- installed, should be ok'
                                                                              if wanted and not r['ok'] else ''))
        ok = ok and (r['ok'] or not wanted)
    if not rows:
        ok = False
    return ok, lines


def wait(run, items, timeout, proc, poll=10):
    out = run / 'out'
    t0 = time.time()
    while not (out / 'done').exists():
        if time.time() - t0 > timeout:
            print(f'timeout after {timeout} s; the logs so far are in {out}')
            return 1
        time.sleep(poll)
    ok, lines = verdict(out, items)
    print('\n'.join(lines))
    print('PASSED' if ok else 'FAILED', f'- run folder {run}')
    subprocess.run(['taskkill', '/IM', 'WindowsSandboxRemoteSession.exe', '/F'], capture_output=True)
    subprocess.run(['taskkill', '/IM', 'WindowsSandbox.exe', '/F'], capture_output=True)
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--zip', type=Path, help='release zip (default: dist/sjj-rocksmith-<VERSION>.zip)')
    ap.add_argument('--items', nargs='*', default=REQUIRED_ITEMS, help='install_requirements.py items to install '
                    f'(default: {" ".join(REQUIRED_ITEMS)})')
    ap.add_argument('--no-wait', action='store_true', help='start the Sandbox and return')
    ap.add_argument('--timeout', type=int, default=7200, help='seconds to wait (default 7200)')
    ap.add_argument('--base', type=Path, default=ROOT / 'testData' / 'sandbox', help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    zip_path = a.zip or ROOT / 'dist' / f'sjj-rocksmith-{(ROOT / "VERSION").read_text().strip()}.zip'
    if not zip_path.is_file():
        ap.error(f'{zip_path} is missing: python tools/make_release.py --no-git')
    if not SANDBOX_EXE.is_file():
        ap.error('Windows Sandbox is not on: Enable-WindowsOptionalFeature -Online -FeatureName '
                 'Containers-DisposableClientVM -All (as administrator), then restart')
    run = prepare(zip_path, a.items, a.base)
    print(f'run folder {run}; starting Windows Sandbox (close it to stop the test)', flush=True)
    proc = subprocess.Popen([str(SANDBOX_EXE), str(run / 'sandbox.wsb')])
    if a.no_wait:
        return 0
    return wait(run, a.items, a.timeout, proc)


if __name__ == '__main__':
    sys.exit(main())
