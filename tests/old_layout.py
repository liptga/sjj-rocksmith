"""The 19 default packages before the layout of 2026-12-19 (decision 24).

Tests of the slot, fallback, bass-slot and project rules that were written for that layout run on it
(`use_old_layout`): PK.default() then returns the old packages with the built-in tone catalogue. The new default
layout itself is pinned by tests/test_default_packages.py.
"""
import json
import sys
from pathlib import Path

import sjjrs.packages as PK

OLD_LAYOUT = Path(__file__).parent / 'fixtures' / 'packages_before_2026-12-19.json'
_real_default = PK.default


def old_default():
    """The built-in default configuration with the old packages."""
    cfg = _real_default()
    cfg['packages'] = json.loads(OLD_LAYOUT.read_text(encoding='utf-8'))['packages']
    return cfg


def use_old_layout(monkeypatch):
    monkeypatch.setattr(PK, 'default', old_default)
    # make_projects and sjj_rs load the configuration once per process: a copy of the old layout cached during a test
    # would leak into the tests that follow it in the same worker (test_golden's package projects)
    for name in ('make_projects', 'sjj_rs'):
        module = sys.modules.get(name)
        if module is not None and hasattr(module, '_PACKAGES'):
            monkeypatch.setattr(module, '_PACKAGES', None)
