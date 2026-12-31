"""Runs inside Windows Sandbox (tests/sandbox/bootstrap.ps1) with the unpacked program's .venv Python: the window's
requirement finders, as its Requirements box would show them, written to a JSON file.

    python check_requirements.py <program>/tools <out.json>
"""
import json
import sys


def main(tools, out):
    sys.path.insert(0, tools)
    from sjjgui.requirements import directx_ok, requirements, vtext
    rows = []
    for r in requirements():
        r.check(None)
        rows.append({'key': r.key, 'ok': r.ok, 'required': r.required, 'path': r.path,
                     'version': vtext(r.version) if r.version else None, 'status': r.status_text()})
    # the Wwise row stays red without Wwise itself: whether its DirectX runtime was installed is a row of its own
    dx = directx_ok()
    rows.append({'key': 'directx', 'ok': dx, 'required': False, 'path': None, 'version': None,
                 'status': 'DirectX 9 runtime (June 2010) for Wwise: ' + ('installed' if dx else 'missing')})
    for row in rows:
        print(('ok      ' if row['ok'] else 'MISSING ') + row['status'])
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(rows, f, indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:3]))
