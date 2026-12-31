"""config.default_jobs: the one place that decides how many processes / songs run at the same time."""
import os

import pytest

from sjjrs import config


@pytest.fixture(autouse=True)
def no_settings_file(monkeypatch):
    monkeypatch.setattr(config, '_settings_path', lambda: config.ROOT / 'no-such-settings.json')


def test_configured_jobs_reads_rocksmith_jobs_of_the_given_settings():
    assert config.configured_jobs({'rocksmith': {'jobs': 3}}) == 3
    assert config.configured_jobs({'rocksmith': {'jobs': 0}}) is None
    assert config.configured_jobs({'rocksmith': {}}) is None
    assert config.configured_jobs({}) is None
    assert config.configured_jobs({'rocksmith': {'jobs': '2'}}) == 2


def test_configured_jobs_without_settings_reads_the_settings_file(tmp_path, monkeypatch):
    assert config.configured_jobs() is None                     # unreadable settings: not set
    f = tmp_path / 's.json'
    f.write_text('{"rocksmith": {"jobs": 5}}', encoding='utf-8')
    monkeypatch.setattr(config, '_settings_path', lambda: f)
    assert config.configured_jobs() == 5
    f.write_text('not json', encoding='utf-8')
    assert config.configured_jobs() is None


def test_the_setting_beats_the_machine(monkeypatch):
    monkeypatch.setattr(os, 'cpu_count', lambda: 8)
    monkeypatch.setattr(config, 'free_commit_mb', lambda: 100000)
    assert config.default_jobs({'rocksmith': {'jobs': 2}}) == 2
    assert config.default_jobs({'rocksmith': {}}) == 12
    assert config.default_jobs() == 12


def test_meminfo_values_are_in_megabytes(tmp_path, monkeypatch):
    f = tmp_path / 'meminfo'
    f.write_text('MemTotal:       16000000 kB\nMemAvailable:    8192000 kB\nSwapFree:        2048000 kB\n', encoding='ascii')
    real = config.Path
    monkeypatch.setattr(config, 'Path', lambda p: f if p == '/proc/meminfo' else real(p))
    assert config._meminfo_mb('MemAvailable') == 8000
    assert config._meminfo_mb('SwapFree') == 2000
    assert config._meminfo_mb('Nothing') is None


def test_meminfo_is_none_without_proc(tmp_path, monkeypatch):
    real = config.Path
    monkeypatch.setattr(config, 'Path', lambda p: tmp_path / 'missing' if p == '/proc/meminfo' else real(p))
    assert config._meminfo_mb('MemAvailable') is None


def test_free_commit_on_linux_is_available_ram_plus_free_swap(monkeypatch):
    monkeypatch.setattr(config.sys, 'platform', 'linux')
    values = {'MemAvailable': 6000, 'SwapFree': 1000}
    monkeypatch.setattr(config, '_meminfo_mb', values.get)
    assert config.free_commit_mb() == 7000
    values.pop('SwapFree')
    assert config.free_commit_mb() == 6000
    values.clear()
    assert config.free_commit_mb() is None
