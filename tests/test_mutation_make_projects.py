"""Mutation tests of make_projects: the exact tone list of a project, the command line."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import make_projects  # noqa: E402
from sjjrs import packages as PK  # noqa: E402


def test_package_tones_exact():
    cfg = PK.default()
    cfg['tones'] = {'a': {'instrument': 'lead', 'base_tone': 'ka', 'in_project': True, 'gear': {'G': 1, 'Key': 'x'}},
                    'b': {'instrument': 'lead', 'base_tone': 'kb', 'in_project': False, 'gear': {'G': 2}},
                    'c': {'instrument': 'rhythm', 'base_tone': 'kc', 'in_project': True, 'gear': {'G': 3}},
                    'd': {'instrument': 'bass', 'base_tone': 'kd', 'in_project': True, 'gear': {'G': 4}}}
    package = {}
    slots = {'lead': [{'variant': 'lead', 'tone': 'b'}], 'rhythm': [{'variant': 'rhythm', 'tone': 'a'}],
             'bass': [{'variant': 'bass', 'tone': 'd'}]}
    # catalogue order, only used in_project tones, the gear's key replaced by the base tone name
    assert make_projects.package_tones(cfg, slots) == [{'G': 1, 'Key': 'ka'}, {'G': 4, 'Key': 'kd'}]


def test_package_tones_volume_is_a_string():
    # DLC Builder's ToneDto reads Volume as a string: a numeric one stops it loading the project
    cfg = PK.default()
    cfg['tones'] = {'a': {'instrument': 'bass', 'base_tone': 'ka', 'in_project': True,
                          'gear': {'G': 1, 'Volume': -20.326537}}}
    slots = {'bass': [{'variant': 'bass', 'tone': 'a'}]}
    assert make_projects.package_tones(cfg, slots) == [{'G': 1, 'Volume': '-20.326537', 'Key': 'ka'}]
    assert cfg['tones']['a']['gear']['Volume'] == -20.326537  # the catalogue itself is not changed


def _help_text(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['make_projects.py', '--help'])
    monkeypatch.setenv('COLUMNS', '1000')
    try:
        make_projects.main()
    except SystemExit:
        pass
    return capsys.readouterr().out


def test_main_help_texts(monkeypatch, capsys):
    out = _help_text(monkeypatch, capsys)
    flat = ' '.join(out.split())
    assert 'songs song numbers (default: all that have output) ' in flat + ' '
    assert 'RS_ROOT folder under --data holding the song outputs, e.g. rs_v2 --dlc-suffix' in flat
    assert ("the program's generated-files root, not the downloads root (default sjjrs.config.gen_dir of the "
            "settings file, i.e. data/V<version>)") in flat
    assert 'folder under --data holding the song outputs, e.g. rs_v2' in flat
    assert ('appended to the DLC key, so an alternate rs-root does not collide with the original packages '
            '(e.g. v2)') in flat
    # description = module docstring, line breaks kept by RawDescriptionHelpFormatter
    doc_lines = [ln for ln in make_projects.__doc__.strip().splitlines() if ln.strip()]
    assert all(ln in out for ln in doc_lines[:3])


def test_main_default_data_root_and_songs_filter(tmp_path, monkeypatch):
    cfg = dict(marker=1)
    seen = []
    monkeypatch.setattr(make_projects.config, 'load', lambda *a: cfg)
    monkeypatch.setattr(make_projects.config, 'gen_dir', lambda c: seen.append(c) or tmp_path)
    for n in ('007', '008'):
        (tmp_path / 'rs' / 'H' / n).mkdir(parents=True)
    made = []
    monkeypatch.setattr(make_projects, 'make_project',
                        lambda f, lang, suffix: made.append((f.name, lang, suffix)) or f.name)
    monkeypatch.setattr(sys, 'argv', ['make_projects.py', '8'])
    make_projects.main()
    assert seen == [cfg]
    assert made == [('008', 'H', '')]
