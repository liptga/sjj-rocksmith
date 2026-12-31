import runpy
import sys

from PIL import Image


def test_render_script_writes_pages(song_xml, tmp_path, monkeypatch, capsys):
    prefix = tmp_path / 'page'
    monkeypatch.setattr(sys, 'argv', ['render.py', str(song_xml), str(prefix)])
    import conftest
    runpy.run_path(str(conftest.TOOLS / 'render.py'), run_name='__main__')
    assert 'pages' in capsys.readouterr().out
    img = Image.open(tmp_path / 'page_1.png')
    assert img.width == 1200
    assert img.height > 100
