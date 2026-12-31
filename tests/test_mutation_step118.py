"""Mutation step 118: make_all.run/find_dotnet, svg_lead.in_staff, audio.check_part, spectro.view_image, build_dlc.dotnet."""
import subprocess
from pathlib import Path

import numpy as np
import pytest

import build_dlc as BD
import make_all as MA
import svg_lead as L
from sjjrs import audio as AU
from sjjrs import spectro as S


def test_run_prints_the_command_flushed(monkeypatch):
    calls = []
    monkeypatch.setattr(MA, 'print', lambda *a, **k: calls.append((a, k)), raising=False)
    monkeypatch.setattr(subprocess, 'run', lambda cmd, **kw: None)
    MA.run(['prog', 1])
    assert calls == [(('  $', 'prog 1'), {'flush': True})]


def test_find_dotnet_looks_up_the_name_and_each_known_path(monkeypatch):
    asked = []
    monkeypatch.setattr(MA.shutil, 'which', lambda n: asked.append(n) or ('found' if n == 'dotnet' else None))
    assert MA.find_dotnet() == 'found'
    assert asked == ['dotnet']
    monkeypatch.setattr(MA.shutil, 'which', lambda n: None)
    for c in (r'C:\Program Files\dotnet\dotnet.exe', '/usr/share/dotnet/dotnet', '/usr/local/share/dotnet/dotnet'):
        monkeypatch.setattr(MA.Path, 'exists', lambda self, c=c: self == Path(c))
        assert MA.find_dotnet() == c


def test_build_dlc_dotnet_names_and_message(monkeypatch):
    monkeypatch.setattr(BD.rsbuild, 'find_dotnet', lambda: 'found')
    assert BD.dotnet() == 'found'
    monkeypatch.setattr(BD.rsbuild, 'find_dotnet', lambda: None)
    with pytest.raises(SystemExit) as e:
        BD.dotnet()
    assert str(e.value) == 'dotnet not found: install the .NET 10 SDK (winget install Microsoft.DotNet.SDK.10)'


def test_in_staff_exact_margins():
    bands = [(10, 26, 5, 300)]
    for x, y, want in ((100, 8, True), (100, 7.9, False), (100, 28, True), (100, 28.1, False),
                       (1, 18, True), (0.9, 18, False), (304, 18, True), (304.1, 18, False)):
        assert L.in_staff(bands, x, y) is want, (x, y)


def test_check_part_exact_sum_and_normalisation(monkeypatch):
    monkeypatch.setattr(AU, 'synth_part', lambda part, tl, sr: np.array([0.5, -2.0, 9.0]))
    monkeypatch.setattr(AU, 'click_track', lambda tl, sr, n: np.array([0.25, 0.0, 9.0]))
    loud = AU.check_part(100, None, None, 2)
    assert len(loud) == 2
    assert loud[0] == pytest.approx(0.75 / 2.0 * 0.98)
    assert loud[1] == pytest.approx(-0.98)
    monkeypatch.setattr(AU, 'synth_part', lambda part, tl, sr: np.array([0.1]))
    monkeypatch.setattr(AU, 'click_track', lambda tl, sr, n: np.array([0.05, 0.04]))
    quiet = AU.check_part(100, None, None, 2)
    assert quiet[0] == pytest.approx(0.15)
    assert quiet[1] == pytest.approx(0.04)                     # the short part is padded


def test_view_image_dtype_and_first_frame():
    rgb = np.zeros((2, S.ROWS, 3), dtype=np.uint8)
    rgb[0, 0] = (4, 5, 6)
    img = S.view_image(rgb, np.array([0, -1]))
    assert img.dtype == np.uint8
    assert tuple(img[-1, 0]) == (4, 5, 6)
    assert not img[:, 1].any()
