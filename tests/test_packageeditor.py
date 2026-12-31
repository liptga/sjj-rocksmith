"""tools/sjjgui/packageeditor.py: the package editor window in a hidden Tk root, driven by direct handler calls with
synthetic events (message boxes monkeypatched); the edits themselves are the model's (test_packageedit.py)."""
from types import SimpleNamespace

import pytest

tk = pytest.importorskip('tkinter')

from sjjgui import packageedit as PEM  # noqa: E402
from sjjgui import packageeditor as PE  # noqa: E402
from sjjrs import packages as PK  # noqa: E402
from sjjrs import variants as VR  # noqa: E402


class FakeSettings(dict):
    def set(self, key, value):
        self[key] = value


@pytest.fixture
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip('no display for Tk')
    r.withdraw()
    yield r
    r.destroy()


@pytest.fixture
def boxes(monkeypatch):
    """Records the message boxes; `answers` is what askyesno returns (default yes)."""
    rec = SimpleNamespace(calls=[], answer=True)

    def ask(title, text, **_kw):
        rec.calls.append(('ask', title, text))
        return rec.answer

    def discard(_parent, text):
        rec.calls.append(('discard', 'Packages', text))
        return rec.answer

    def save(_parent, text):
        rec.calls.append(('save', 'Package layout changed', text))
        return rec.answer

    monkeypatch.setattr(PE.messagebox, 'askyesno', ask)
    monkeypatch.setattr(PE.messagebox, 'showerror', lambda title, text, **_kw: rec.calls.append(('error', title, text)))
    monkeypatch.setattr(PE, 'ask_discard', discard)
    monkeypatch.setattr(PE, 'ask_save', save)
    return rec


@pytest.fixture
def chooser(monkeypatch):
    """Patches colorchooser.askcolor: `colours` are returned in turn (None = cancelled), `calls` records the kwargs."""
    rec = SimpleNamespace(colours=[], calls=[])

    def askcolor(**kw):
        rec.calls.append(kw)
        rgb = rec.colours.pop(0)
        return (None, None) if rgb is None else (tuple(rgb), PE.rgb_hex([int(round(v)) for v in rgb]))

    monkeypatch.setattr(PE.colorchooser, 'askcolor', askcolor)
    return rec


@pytest.fixture
def win(root, boxes):
    saved = []
    w = PE.PackageEditorWindow(root, PK.default(), FakeSettings(), saved.append)
    w.saved = saved
    yield w
    if w.winfo_exists():
        w.destroy()


def children(tree, item=''):
    return list(tree.get_children(item))


def ev(widget, x=0, y=0, x_root=0, y_root=0):
    return SimpleNamespace(widget=widget, x=x, y=y, x_root=x_root, y_root=y_root)


def slot_keys(win, pid, inst):
    return [win.tree.item(i, 'text') for i in children(win.tree, f'slot:{pid}:{inst}')]


# --- helpers ----------------------------------------------------------------------------------------------------

def test_parse_item():
    assert PE.parse_item('') is None
    assert PE.parse_item('pkg:blue') == ('pkg', 'blue')
    assert PE.parse_item('slot:blue:bass') == ('slot', 'blue', 'bass')
    assert PE.parse_item('var:orange2:lead:3') == ('var', 'orange2', 'lead', 3)


def test_info_texts_name_description_rule_and_tone():
    tone = VR.VARIANTS['bass_stem'].tone
    numbers = {tone: 4}
    text = PE.variant_info('bass_stem', numbers)
    assert VR.VARIANTS['bass_stem'].description in text
    assert 'bass stem cache' in text
    assert f'Default tone: 4 ({tone})' in text
    assert 'Available: every song' in PE.variant_info('bass', numbers)
    t = PE.tone_info('lead_drive', {'instrument': 'guitar', 'title': 'Drive', 'description': 'Hot.',
                                    'style': 'rock'}, 3)
    assert t == 'Tone 3: lead_drive - Drive\n\nHot.\n\nStyle: rock\n\nInstrument: guitar'
    vintage = PK.default()['tones']['bass_vintage']
    t = PE.tone_info('bass_vintage', vintage, 17)                           # the style is in the description already
    assert t.startswith(f'Tone 17: bass_vintage - {vintage["title"]}\n\n{vintage["description"]}')
    assert t.count('Style:') == 1
    assert PE.tone_info('x', {'instrument': 'bass'}, 1) == 'Tone 1: x\n\nInstrument: bass'


def test_coverage_helpers():
    assert PE.song_ranges([7, 1, 3, 2, 9, 10]) == '1-3, 7, 9-10'
    assert PE.song_ranges([]) == ''
    assert PE.songs(1) == '1 song'
    assert PE.songs(2) == '2 songs'
    assert PE.used_text(0) == 'never used'
    assert PE.used_text(1) == 'used in 1 song'
    cov = PEM.SlotCoverage
    assert PE.coverage_text(cov(0, 0, 0, []), 0) == ('no song generated yet', None)
    assert PE.coverage_text(cov(164, 0, 0, []), 164) == ('✔ 2 arrangements in all 164 songs', 'cover_ok')
    assert PE.coverage_text(cov(15, 149, 0, []), 164) == ('⚠ only 1 arrangement in 149 songs', 'cover_warn')
    assert PE.coverage_text(cov(0, 1, 2, []), 3) == (
        '⚠ only 1 arrangement in 1 song, no arrangement in 2 songs', 'cover_warn')
    assert PE.rgb_hex([26, 54, 93]) == '#1a365d'


def test_save_message_lists_changed_removed_new_and_kept_packages():
    old = PK.default()
    new = PK.default()
    new['packages'] = [p for p in new['packages'] if p['id'] != 'red']
    new['packages'][1]['name'] = 'Grün'                                      # the new name is shown
    new['packages'].append(dict(new['packages'][2], id='hugo', name='Hugó'))
    changed = [('green', 'colour changed'), ('hugo', 'new package'), ('red', 'removed')]
    text = PE.save_message(old, new, changed)
    assert text.startswith('3 of 20 packages have changed. Their generated Rocksmith files (all languages) are deleted')
    assert '  • Grün - colour changed\n  • Hugó - new package\n  • Red - removed\n' in text
    assert ('Kept: Blue, Yellow, Purple, Orange, Brown, White, Black, Teal, Pink, Sky, Khaki, Slate, Mint, Lavender, Coral, Olive, Lime. '
            'The arrangement files') in text
    assert text.endswith('The next START rebuilds only these packages. Save and delete?')
    one = {'tones': old['tones'], 'packages': old['packages'][:1]}
    text = PE.save_message(one, one, [('blue', 'texts changed')])
    assert text.startswith('The package has changed.')
    assert 'Kept: none.' in text


# --- rendering --------------------------------------------------------------------------------------------------

def test_lists_every_variant_and_numbered_tone(win):
    for inst in VR.INSTRUMENTS:
        assert [win.arr.item(i, 'text') for i in children(win.arr, f'inst:{inst}')] == list(VR.of(inst))
    tones = list(PK.default()['tones'])
    assert [win.tones.item(i, 'values')[1] for i in children(win.tones)] == tones
    assert [int(win.tones.item(i, 'values')[0]) for i in children(win.tones)] == list(range(1, len(tones) + 1))
    cat = PK.default()['tones']
    assert [win.tones.item(i, 'values')[2] for i in children(win.tones)] == [cat[t]['title'] for t in tones]
    assert {win.tones.item(i, 'values')[3] for i in children(win.tones)} == {'ⓘ'}
    numbers = win.model.tone_numbers()
    for key in VR.VARIANTS:                                                 # each variant's default tone number
        assert [str(v) for v in win.arr.item(f'arr:{key}', 'values')] == [str(numbers[VR.VARIANTS[key].tone]), 'ⓘ']


def test_package_tree_has_reach_and_reserve_tags_and_tone_numbers(win):
    cfg = PK.default()
    assert children(win.tree) == [f'pkg:{p["id"]}' for p in cfg['packages']]
    assert win.count.cget('text') == f'{len(cfg["packages"])} packages'
    green = next(p for p in cfg['packages'] if p['id'] == 'green')
    assert slot_keys(win, 'green', 'rhythm') == PK.keys(green['rhythm'])
    assert win.tree.item('var:green:rhythm:0', 'tags')[0] == 'reach'
    assert win.tree.item('var:green:rhythm:0', 'values')[1] == 'main'
    assert win.tree.item('var:green:rhythm:1', 'values')[1] == 'bonus'
    drive = list(cfg['tones']).index('lead_drive') + 1
    assert win.tree.item('var:green:lead:1', 'values')[0] == f'{drive} lead_drive'   # every entry's tone
    assert 'default_tone' not in win.tree.item('var:green:lead:1', 'tags')            # chosen: black
    assert win.tree.item('var:blue:lead:0', 'values')[0] == '1 lead_clean'
    assert win.tree.item('var:blue:lead:0', 'tags') == ('reach', 'default_tone')     # the default: grey
    assert win.tree.item('var:blue:lead:1', 'values')[0] == '12 guitar_12string'      # the same variant twice
    assert win.tree.item('slot:blue:lead', 'values')[1] == ''                # no language: no coverage
    assert win.tree.item('pkg:green', 'values')[1] == f'{green["heading"]["H"]} -{green["title_suffix"]["H"]}'
    assert win.tree.item('pkg:green', 'text') == 'Green'                   # the package's name
    assert win.tree.item('pkg:green', 'image')[0] == str(win.swatch([30, 98, 56]))


def test_reserve_rows_and_conditional_slots(win):
    for key in ('rhythm_simple', 'rhythm_pattern', 'rhythm_triads'):
        win.model.insert_entry('blue', 'rhythm', key)
    win.refresh()
    rows = children(win.tree, 'slot:blue:rhythm')
    assert [win.tree.item(i, 'tags')[0] for i in rows][2:] == ['reserve'] * (len(rows) - 2)
    assert win.tree.item(rows[-1], 'values')[1] == 'reserve'
    win.model.clear_slot('blue', 'bass')
    win.model.insert_entry('blue', 'bass', 'bass_stem')       # a conditional variant (the hymn bass is on every song now)
    win.model.insert_entry('blue', 'bass', 'bass')
    win.refresh()
    assert [win.tree.item(i, 'values')[1] for i in children(win.tree, 'slot:blue:bass')] == ['1st', '2nd']


def test_empty_and_collapsed_slots(win):
    menu = win.context_menu('slot:red:lead')
    menu.invoke(menu.index('Remove all variants'))
    assert win.model.slot('red', 'lead') == []
    assert win.tree.item('slot:red:lead', 'values')[1] == PE.EMPTY_SLOT
    assert win.tree.item('slot:red:lead', 'tags') == ('empty',)
    win.tree.item('slot:green:rhythm', open=False)
    win._slot_text('slot:green:rhythm')
    numbers = win.model.tone_numbers()
    assert win.tree.item('slot:green:rhythm', 'values')[1] == ', '.join(      # the entries with their tone numbers
        f'{e["variant"]} {numbers[e["tone"]]}' for e in win.model.slot('green', 'rhythm'))
    win.refresh()
    assert not win.tree.item('slot:green:rhythm', 'open')                  # the open state survives a rebuild
    win.tree.focus('slot:green:rhythm')
    win.on_toggle()
    win.update()


# --- drag and drop ----------------------------------------------------------------------------------------------

def test_drop_an_arrangement_into_slots(win):
    assert win.drop_action(('arr', 'bass_walk'), 'slot:blue:lead') is None    # wrong instrument
    assert win.drop_action(('arr', 'bass_walk'), None) is None
    win.drop_action(('arr', 'rhythm_triads'), 'var:blue:rhythm:0')()        # before the first row
    assert win.model.slot('blue', 'rhythm')[0] == PK.entry('rhythm_triads')
    assert win.tree.selection() == ('var:blue:rhythm:0',)
    win.drop_action(('arr', 'bass_walk'), 'pkg:red')()                       # package row: append to its slot
    assert win.model.slot('red', 'bass')[-1] == PK.entry('bass_walk', 'bass_mellow')  # red has it: the next free tone
    win.drop_action(('arr', 'rhythm_triads'), 'slot:blue:rhythm')()          # already there: added with another tone
    assert PK.keys(win.model.slot('blue', 'rhythm')).count('rhythm_triads') == 2
    assert win.model.slot('blue', 'rhythm')[-1] == PK.entry('rhythm_triads', 'guitar_tremolo')
    assert win.tree.selection() == (f'var:blue:rhythm:{len(win.model.slot("blue", "rhythm")) - 1}',)


def test_drag_variants_within_and_between_packages(win):
    entries = list(win.model.slot('green', 'rhythm'))
    src = win.source_of(win.tree, 'var:green:rhythm:1')
    assert src == ('var', 'green', 'rhythm', 1, entries[1]['variant'])
    win.drop_action(src, 'var:green:rhythm:0')()
    assert win.model.slot('green', 'rhythm') == [entries[1], entries[0], *entries[2:]]
    assert win.tree.selection() == ('var:green:rhythm:0',)
    assert win.drop_action(src, 'slot:green:bass') is None                  # cannot leave its instrument
    win.drop_action(('var', 'green', 'lead', 1, 'lead'), 'slot:red:lead')()  # moved with its tone
    assert 'lead' not in PK.keys(win.model.slot('green', 'lead'))
    assert win.model.slot('red', 'lead')[-1] == PK.entry('lead', 'lead_drive')
    assert win.model.override('red', 'lead', len(win.model.slot('red', 'lead')) - 1) == 'lead_drive'


def test_drop_tones_on_variant_rows(win):
    assert win.source_of(win.tones, 'tone:bass_vintage') == ('tone', 'bass_vintage')
    assert win.drop_action(('tone', 'bass_vintage'), 'var:blue:lead:0') is None   # a bass tone on a lead
    assert win.drop_action(('tone', 'bass_vintage'), 'slot:blue:bass') is None    # only variant rows
    win.drop_action(('tone', 'bass_vintage'), 'var:blue:bass:0')()
    assert win.model.override('blue', 'bass', 0) == 'bass_vintage'
    number = list(win.model.cfg['tones']).index('bass_vintage') + 1
    assert win.tree.item('var:blue:bass:0', 'values')[0] == f'{number} bass_vintage'
    assert 'default_tone' not in win.tree.item('var:blue:bass:0', 'tags')
    win.drop_action(('tone', 'lead_clean'), 'var:green:lead:1')()           # its default: shown grey
    assert win.model.override('green', 'lead', 1) is None
    assert win.tree.item('var:green:lead:1', 'values')[0] == '1 lead_clean'
    assert 'default_tone' in win.tree.item('var:green:lead:1', 'tags')


def test_drop_a_variant_on_an_entry_of_the_same_variant_adds_a_second_one(win):
    n = len(win.model.slot('green', 'bass'))
    first = win.model.slot('green', 'bass')[0]
    win.drop_action(('arr', first['variant']), 'var:green:bass:0')()
    entries = win.model.slot('green', 'bass')
    assert len(entries) == n + 1
    assert entries[0]['variant'] == first['variant']
    assert entries[0]['tone'] != first['tone']
    assert entries[1] == first
    assert win.tree.selection() == ('var:green:bass:0',)


def test_drag_packages_reorders_them(win):
    assert win.source_of(win.tree, 'pkg:red') == ('pkg', 'red')
    assert win.source_of(win.tree, 'slot:red:lead') is None
    assert win.source_of(win.arr, 'inst:lead') is None
    assert win.source_of(win.tree, '') is None
    assert win.drop_action(('pkg', 'red'), 'slot:blue:lead') is None
    win.drop_action(('pkg', 'red'), 'pkg:blue')()
    assert win.model.ids()[0] == 'red'
    assert children(win.tree)[0] == 'pkg:red'


def test_press_motion_release_drags(win, monkeypatch):
    monkeypatch.setattr(win.arr, 'identify_row', lambda y: 'arr:bass_walk')
    monkeypatch.setattr(win.arr, 'identify_column', lambda x: '#0')
    target = {'item': 'slot:blue:lead'}
    monkeypatch.setattr(win, 'target_at', lambda x, y: target['item'])
    win.on_press(ev(win.arr, x_root=100, y_root=100))
    win.on_motion(ev(win.arr, x_root=102, y_root=101))                     # below the threshold: no drag yet
    assert win._drag is None
    win.on_motion(ev(win.arr, x_root=120, y_root=130))
    assert win._drag is not None
    assert str(win.cget('cursor')) == PE.NO_DROP
    target['item'] = 'slot:blue:bass'
    win.on_motion(ev(win.arr, x_root=121, y_root=140))
    assert str(win.cget('cursor')) == ''
    win.on_release(ev(win.arr, x_root=121, y_root=140))
    assert win._drag is None
    assert win.model.slot('blue', 'bass')[-1] == PK.entry('bass_walk', 'bass_mellow')  # blue has it


def test_a_click_without_motion_and_escape_cancel_nothing_dropped(win, monkeypatch):
    before = win.model.result()
    monkeypatch.setattr(win.tones, 'identify_row', lambda y: 'tone:bass_vintage')
    monkeypatch.setattr(win, 'target_at', lambda x, y: 'var:blue:bass:0')
    win.on_press(ev(win.tones))
    win.on_release(ev(win.tones))                                           # a click is no drop
    win.on_press(ev(win.tones))
    win.on_motion(ev(win.tones, x_root=50, y_root=50))
    win.on_escape()                                                         # Escape cancels the drag
    assert win._drag is None
    assert win._press is None
    win.on_release(ev(win.tones, x_root=50, y_root=50))
    win.on_motion(ev(win.tones, x_root=60, y_root=60))                      # no press: ignored
    assert win.model.result() == before
    assert win.winfo_exists()


def test_target_at_and_insertion_line(win):
    assert win.target_at(-5000, -5000) is None
    win._show_line(None)
    win._show_line('var:blue:lead:0')                                       # unmapped: no bbox, stays hidden
    assert not win.line.winfo_ismapped()


# --- scrollbars (a mapped window: a transient of a withdrawn root is never drawn, so its sizes are meaningless) ------

@pytest.fixture
def shown(boxes):
    """Opens a mapped, topmost editor on a mapped root: `shown(cfg, geometry)` -> the window."""
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip('no display for Tk')
    r.geometry('120x60+0+0')

    def make(cfg=None, geometry='1180x720+40+40'):
        w = PE.PackageEditorWindow(r, cfg or PK.default(), FakeSettings(), lambda _cfg: None)
        w.geometry(geometry)
        w.attributes('-topmost', True)
        w.lift()
        w.update()
        return w

    yield make
    r.destroy()


def _settle(w):
    for _ in range(3):
        w.update()


def test_tree_scrollbar_shows_with_many_packages_and_hides_with_one(shown):
    w = shown()
    _settle(w)
    assert w.tree_scroll.shown
    assert w.tree_scroll.grid_info()['column'] == 1  # seven packages expanded: too long
    assert not w.tree_xscroll.shown                                            # the columns fit
    w.geometry('560x720')                                                      # narrower than the tree's columns
    _settle(w)
    assert w.tree_xscroll.shown
    assert w.tree_xscroll.grid_info()['row'] == 1
    w.destroy()
    cfg = PK.default()
    cfg['packages'] = cfg['packages'][:1]
    w = shown(cfg)
    _settle(w)
    assert children(w.tree) == ['pkg:blue']
    assert not w.tree_scroll.shown  # one package: everything fits
    assert w.tree.yview() == (0.0, 1.0)
    for widget, bar in ((w.arr, w.arr_scroll), (w.tones, w.tones_scroll)):    # the lists have theirs too
        assert bar.master is widget.master
        assert bar['command']
        assert bar.shown == (widget.yview() != (0.0, 1.0))
    w.geometry('1180x300')                                                     # too low for the tone list
    _settle(w)
    assert w.tones_scroll.shown
    assert w.tones.yview() != (0.0, 1.0)


def _row_point(w, item):
    x, y, _w, h = w.tree.bbox(item)
    return w.tree.winfo_rootx() + x + 20, w.tree.winfo_rooty() + y + h // 2


def test_a_drop_onto_a_row_scrolled_into_view_lands_in_its_slot(shown, monkeypatch):
    w = shown()
    _settle(w)
    item = 'var:olive:rhythm:2'
    assert w.tree.bbox(item) == ''                                             # not visible before scrolling
    w.tree.yview_moveto(1.0)
    _settle(w)
    assert w.tree.yview()[0] > 0
    assert w.tree.bbox(item)
    point = _row_point(w, item)
    # the window system's hit test depends on the desktop (None everywhere in a headless session): the pointer is
    # over the tree; the row comes from the tree's real identify_row of its scrolled view
    monkeypatch.setattr(w, 'winfo_containing', lambda x, y: w.tree)
    assert w.target_at(*point) == item
    assert w.target_at(point[0], point[1] - w.tree.bbox(item)[3]) == 'var:olive:rhythm:1'
    monkeypatch.setattr(w, 'winfo_containing', lambda x, y: w.line)          # over the insertion line: still the tree
    assert w.target_at(*point) == item
    monkeypatch.setattr(w, 'winfo_containing', lambda x, y: w.tree)
    monkeypatch.setattr(w.arr, 'identify_row', lambda y: 'arr:rhythm_arp')
    monkeypatch.setattr(w.arr, 'identify_column', lambda x: '#0')
    w.on_press(ev(w.arr, x_root=10, y_root=10))
    w.on_motion(ev(w.arr, x_root=point[0], y_root=point[1]))
    assert w.line.winfo_ismapped() or w.line.place_info()                      # the insertion line is placed
    w.on_release(ev(w.arr, x_root=point[0], y_root=point[1]))
    assert w.model.slot('olive', 'rhythm')[2] == PK.entry('rhythm_arp')
    assert len(w.model.slot('olive', 'rhythm')) == 4


def test_dragging_near_the_tree_edges_scrolls_it(shown, monkeypatch):
    w = shown()
    _settle(w)
    tree = w.tree
    x = tree.winfo_rootx() + 30
    top, height = tree.winfo_rooty(), tree.winfo_height()
    assert w.edge_scroll(x, top + height // 2) == 0
    assert w.edge_scroll(x, top + height - 2) == 1
    assert w.edge_scroll(x, top + height + 5) == 1
    assert w.edge_scroll(x, top + 2) == -1
    assert w.edge_scroll(x, top - 5) == -1  # the heading / just above it
    head = next(y for y in range(60) if tree.identify_region(30, y) == 'tree')  # the first row's top
    assert w.edge_scroll(x, top + head + PE.EDGE_SCROLL - 2) == -1               # the top of the rows
    assert w.edge_scroll(x, top + head + PE.EDGE_SCROLL + 4) == 0
    assert w.edge_scroll(tree.winfo_rootx() - 5, top + 2) == 0                  # beside the tree
    assert w.edge_scroll(x, top + height + 2 * PE.EDGE_SCROLL) == 0
    monkeypatch.setattr(w.arr, 'identify_row', lambda y: 'arr:rhythm_arp')
    monkeypatch.setattr(w.arr, 'identify_column', lambda x: '#0')
    w.on_press(ev(w.arr, x_root=10, y_root=10))
    w.on_motion(ev(w.arr, x_root=x, y_root=top + height - 2))
    assert w._scroll_job is not None  # scrolled down, still going
    w._edge_tick()
    w._edge_tick()
    _settle(w)
    first = tree.yview()[0]
    assert first > 0
    assert w._scroll_job is not None
    w.on_motion(ev(w.arr, x_root=x, y_root=top + 2))                           # at the top edge: back up
    w._edge_tick()
    _settle(w)
    assert tree.yview()[0] < first
    w.on_motion(ev(w.arr, x_root=x, y_root=top + height // 2))                 # away from the edges: stops
    w._edge_tick()
    assert w._scroll_job is None
    w.on_motion(ev(w.arr, x_root=x, y_root=top + height - 2))
    assert w._scroll_job is not None
    w.on_escape()                                                              # ending the drag cancels it
    assert w._scroll_job is None
    assert w._pointer is None
    w._edge_tick()                                                             # a late tick does nothing
    assert w._scroll_job is None


# --- details, toolbar, menus ------------------------------------------------------------------------------------

def test_details_follow_the_selection_and_edit_names(win):
    win.refresh('var:green:bass:0')
    assert win.detail_pid == 'green'
    assert win.name_vars['heading', 'E'].get() == 'Green package'
    key = win.key_label.cget('text')
    assert key.startswith('Folder / file key: green, DLC-key suffix g')
    assert 'renaming does not change it' in key
    win.name_vars['heading', 'E'].set('Chords')
    win.apply_name('heading', 'E')
    assert win.model.package('green')['heading']['E'] == 'Chords'
    win.name_vars['title_suffix', 'H'].set(' [x]')
    win.apply_name('title_suffix', 'H')
    assert ' [x]' in win.tree.item('pkg:green', 'values')[1]
    assert win.name_var.get() == 'Green'
    win.name_var.set('Chords')
    win.apply_package_name()
    assert win.model.package('green')['name'] == 'Chords' == win.tree.item('pkg:green', 'text')
    win.apply_package_name()                                                # unchanged: nothing to do
    win.name_var.set('blue')                                                # taken (ignoring case): shown in red
    win.apply_package_name()
    assert 'already used by "Blue"' in win.missing.cget('text')
    assert 'disabled' in win.save_button.state()
    assert win.reason.cget('text') == 'Cannot save: "Blue" - name: "Blue" is already used by "blue" (and 1 more)'
    win.name_var.set('Chords')
    win.apply_package_name()
    assert win.missing.cget('text') == ''
    assert win.reason.cget('text') == ''
    assert 'disabled' not in win.save_button.state()
    win.detail_pid = 'gone'
    win.apply_package_name()                                                # a removed package: ignored
    win.detail_pid = 'gone'
    win.apply_name('heading', 'E')                                          # a removed package: ignored


def test_drop_bonus_combobox_shows_and_sets_the_packages_value(win):
    assert str(win.drop_combo.cget('state')) == 'readonly'
    assert list(win.drop_combo.cget('values')) == ['Lead', 'Rhythm', 'Bass']
    assert 'crashes' in win.drop_hint.cget('text')
    assert 'at most 5' in win.drop_hint.cget('text')
    win.refresh('pkg:green')
    assert win.drop_var.get() == 'Lead'
    win.drop_var.set('Bass')
    win.drop_combo.event_generate('<<ComboboxSelected>>')
    assert win.model.drop_bonus('green') == 'bass'
    assert win.model.changed()
    assert 'disabled' not in win.save_button.state()
    assert win.key_label.cget('text').startswith('Folder / file key: green')
    assert int(win.key_label.grid_info()['row']) == 6
    assert int(win.drop_combo.grid_info()['row']) == 5
    win.apply_drop_bonus()                                                  # unchanged: nothing to do
    win.refresh('pkg:blue')
    assert win.drop_var.get() == 'Lead'
    win.model.set_drop_bonus('blue', 'rhythm')
    win.refresh('pkg:blue')
    assert win.drop_var.get() == 'Rhythm'
    win.detail_pid = 'gone'
    win.apply_drop_bonus()                                                  # a removed package: ignored
    assert win.model.drop_bonus('green') == 'bass'


def test_colour_rectangle_hover_and_chooser(win, boxes, chooser):
    win.refresh('pkg:green')
    green = win.model.package('green')['rgb']
    c = win.colour_canvas
    assert str(win.colour_box.cget('cursor')) == 'hand2'
    assert c.itemcget(c.find_withtag('hex')[0], 'text') == PE.rgb_hex(green).upper()
    assert not c.find_withtag('hint')
    assert str(c.cget('background')) == PE.rgb_hex(green)
    win.colour_hover(True)                                                  # <Enter>: blue frame and the hint
    assert str(win.colour_box.cget('highlightbackground')) == PE.HOVER
    assert c.itemcget(c.find_withtag('hint')[0], 'text') == 'Click to change'
    win.colour_hover(False)
    assert str(win.colour_box.cget('highlightbackground')) != PE.HOVER
    assert not c.find_withtag('hint')
    for seq in ('<Enter>', '<Leave>', '<Button-1>'):
        assert win.colour_box.bind(seq)
        assert c.bind(seq)
    assert win.colour_box.bind('<space>')
    assert win.colour_box.bind('<Return>')
    blue = win.model.package('blue')['rgb']
    chooser.colours = [[blue[0] + 10, blue[1], blue[2]], (200.4, 10, 220)]  # too close to Blue, then a free one
    assert win.on_colour_key() == 'break'
    assert boxes.calls[-1][0] == 'error'
    assert '"Blue"' in boxes.calls[-1][2]
    assert win.model.package('green')['rgb'] == [200, 10, 220]
    assert chooser.calls[0] == {'initialcolor': PE.rgb_hex(green), 'title': 'Colour of "Green"', 'parent': win}
    assert chooser.calls[1]['initialcolor'] == PE.rgb_hex([blue[0] + 10, blue[1], blue[2]])  # opened again
    assert c.itemcget(c.find_withtag('hex')[0], 'text') == '#C80ADC'
    assert win.tree.selection() == ('pkg:green',)
    chooser.colours = [None]                                                # cancelled: nothing changes
    assert win.pick_colour() is False
    assert win.model.package('green')['rgb'] == [200, 10, 220]
    win.detail_pid = 'gone'
    assert win.pick_colour() is False                                       # a removed package: ignored
    win.colour_hover(True)


def test_new_package_is_unfinished_until_named_and_coloured(win, boxes, chooser):
    win.refresh('pkg:blue')
    win.add_package()
    pid = win.selected_package()
    assert win.model.is_new(pid)
    assert win.tree.item(f'pkg:{pid}', 'text') == PE.NEW_ROW
    assert win.focus_get() in (win.name_entry, None)                       # None: the hidden root has no focus
    c = win.colour_canvas
    assert c.find_withtag('hatch')
    assert 'Pick a' in c.itemcget(c.find_withtag('hint')[0], 'text')
    assert win.missing.cget('text') == 'Name: not given yet. Colour: not chosen yet.'
    assert 'disabled' in win.save_button.state()
    assert win.reason.cget('text') == 'Cannot save: "(new package)" - name: not given yet'
    assert 'made from the name' in win.key_label.cget('text')
    win.name_var.set('Hugó')
    win.apply_package_name()
    assert win.tree.item(f'pkg:{pid}', 'text') == 'Hugó'
    assert win.name_vars['heading', 'H'].get() == 'Hugó'
    assert win.key_label.cget('text').startswith('Folder / file key: hugo (given when')
    assert win.missing.cget('text') == 'Colour: not chosen yet.'
    chooser.colours = [(10, 200, 120)]
    win.pick_colour()
    assert chooser.calls[0]['initialcolor'] is None
    assert chooser.calls[0]['title'] == 'Colour of "Hugó"'
    assert not c.find_withtag('hatch')
    assert win.missing.cget('text') == ''
    assert 'disabled' not in win.save_button.state()
    win.model.add_package()
    win.refresh(f'pkg:{pid}')                                               # another unfinished one: named in the reason
    assert win.reason.cget('text') == 'Cannot save: "(new package)" - name: not given yet'
    win.model.package(pid)['name'] = ''
    win.refresh(f'pkg:{pid}')
    assert win.reason.cget('text').endswith('(and 1 more)')


def test_unfinished_message_names_the_packages_and_what_they_lack(win):
    win.model.add_package()
    pid = win.model.ids()[-1]
    win.model.set_package_name(pid, 'Hugó')
    text = PE.unfinished_message(win.model, win.model.unfinished())
    assert text.startswith('The new package "Hugó" is not finished, so the changes cannot be saved like this.')
    assert '• Colour: not chosen yet' in text
    assert text.endswith('close the editor?')
    win.model.set_package_name('green', 'Blue')
    text = PE.unfinished_message(win.model, win.model.unfinished())
    assert text.startswith('The packages "Blue", "Blue" and "Hugó" are not finished')
    assert '• Hugó: colour: not chosen yet' in text
    assert 'is already used by' in text
    win.model.remove_package(pid)
    win.model.set_package_name('green', '')
    assert PE.unfinished_message(win.model, win.model.unfinished()).startswith('The package "(new package)" is')


def test_discard_dialog_buttons(root, monkeypatch):
    d = PE.DiscardDialog(root, 'not finished')
    assert d.back_button.cget('text') == 'Back to the editor'
    assert str(d.back_button.cget('default')) == 'active'
    assert d.discard_button.cget('text') == 'Discard and close'
    d.discard_button.invoke()
    assert d.answer is True
    assert not d.winfo_exists()
    d = PE.DiscardDialog(root, 'not finished')
    d.event_generate('<Escape>')
    assert d.answer is False
    monkeypatch.setattr(PE.DiscardDialog, 'wait_window', lambda self: self.discard())
    assert PE.ask_discard(root, 'x') is True
    monkeypatch.setattr(PE.DiscardDialog, 'wait_window', lambda self: self.back())
    assert PE.ask_discard(root, 'x') is False


def test_toolbar_add_remove_shift(win, boxes):
    win.refresh('pkg:blue')
    win.buttons['add'].invoke()
    pid = win.selected_package()
    assert win.model.ids()[1] == pid == 'new1'           # a new, unfinished package (its key is given at save time)
    win.shift(1)
    assert win.model.ids()[2] == pid
    boxes.answer = False
    win.buttons['remove'].invoke()
    assert pid in win.model.ids()
    boxes.answer = True
    win.on_delete()                                                         # Del on a package row
    assert pid not in win.model.ids()
    for p in win.model.ids()[1:]:
        win.model.remove_package(p)
    win.refresh('pkg:blue')
    assert 'disabled' in win.buttons['remove'].state()
    win.remove_package('blue')                                              # the last one: refused, shown
    assert boxes.calls[-1][0] == 'error'
    assert win.model.ids() == ['blue']


def test_variant_row_actions(win):
    keys = list(win.model.slot('green', 'rhythm'))
    win.refresh('var:green:rhythm:0')
    assert 'disabled' not in win.buttons['remove_var'].state()
    win.shift(1)
    assert win.model.slot('green', 'rhythm') == [keys[1], keys[0], *keys[2:]]
    assert win.tree.selection() == ('var:green:rhythm:1',)
    win.refresh('var:green:lead:1')
    assert 'disabled' not in win.buttons['default_tone'].state()
    win.buttons['default_tone'].invoke()
    assert win.model.override('green', 'lead', 1) is None
    assert win.model.slot('green', 'lead')[1] == PK.entry('lead')
    assert win.tree.selection() == ('var:green:lead:1',)
    win.refresh('var:green:rhythm:0')
    win.on_delete()
    assert win.model.slot('green', 'rhythm') == [keys[0], keys[2]]
    assert win.selected() == ('slot', 'green', 'rhythm')
    assert 'disabled' in win.buttons['remove_var'].state()
    win.remove_selected_variant()                                           # nothing selected: nothing happens
    win.default_tone()
    win.on_delete()


def test_context_menus(win):
    menu = win.context_menu('var:blue:bass:0')
    labels = [menu.entrycget(i, 'label') for i in range(menu.index('end') + 1)]
    key = win.model.slot('blue', 'bass')[0]['variant']
    assert labels == ['Move up', 'Move down', 'Remove from slot', 'Set tone', 'Default tone', f'About {key}']
    tones = win.nametowidget(menu.entrycget('Set tone', 'menu'))
    names = [tones.entrycget(i, 'label').split()[1] for i in range(tones.index('end') + 1)]
    assert names == win.model.tones_for('bass')
    tones.invoke(names.index('bass_mellow'))
    assert win.model.override('blue', 'bass', 0) == 'bass_mellow'
    menu.invoke(menu.index(f'About {key}'))
    assert win._popup is not None
    assert win._popup.title() == key
    pkg = win.context_menu('pkg:blue')
    assert [pkg.entrycget(i, 'label') for i in range(pkg.index('end') + 1)] == [
        'Add package', 'Remove package', 'Change colour...', 'Move up', 'Move down']


def test_right_click_selects_and_posts(win, monkeypatch):
    posted = []
    monkeypatch.setattr(win.tree, 'identify_row', lambda y: 'pkg:red')
    monkeypatch.setattr(tk.Menu, 'tk_popup', lambda self, x, y: posted.append((x, y)))
    win.on_right_click(ev(win.tree, x_root=5, y_root=6))
    assert win.selected() == ('pkg', 'red')
    assert posted == [(5, 6)]
    monkeypatch.setattr(win.tree, 'identify_row', lambda y: '')
    win.on_right_click(ev(win.tree))
    assert posted == [(5, 6)]


def test_refused_edit_is_shown(win, boxes):
    assert win.edit(win.model.set_rgb, 'blue', 'pink') is None
    assert boxes.calls[-1][0] == 'error'
    assert 'pink' in boxes.calls[-1][2]


# --- info popups and tooltips -----------------------------------------------------------------------------------

def test_info_popup_from_the_info_column_and_keys(win, monkeypatch):
    monkeypatch.setattr(win.arr, 'identify_row', lambda y: 'arr:bass_stem')
    monkeypatch.setattr(win.arr, 'identify_column', lambda x: '#2')
    win.on_press(ev(win.arr))
    assert win._popup.title() == 'bass_stem'
    assert win._press is None
    win.on_escape()                                                         # closes the popup, not the editor
    assert win._popup is None
    assert win.winfo_exists()
    assert 'Tone 1: lead_clean' in win.info_text('tone:lead_clean')
    assert win.info_text('inst:lead') is None
    assert win.info_text(None) is None
    win.info_popup('inst:lead')
    assert win._popup is None
    win.info_popup('tone:bass_vintage')
    win.info_popup('arr:lead')                                              # replaces the open popup
    assert win._popup.title() == 'lead'
    assert win.close_popup()
    assert not win.close_popup()


def test_info_popup_and_question_dialog_are_centred_on_their_parent(win, root, monkeypatch):
    placed = []
    monkeypatch.setattr(PE, 'center_on', lambda w, parent: placed.append((w, parent)))
    win.info_popup('arr:lead')
    assert placed == [(win._popup, win)]
    d = PE.QuestionDialog(root, 'Packages', 'msg', 'Yes', 'No', default_yes=True)
    assert placed[-1] == (d, root)
    d.destroy()


class _Geo:
    """A stand-in window for center_on: fixed root position, size and screen; records the geometry set."""
    def __init__(self, x=0, y=0, w=0, h=0, req=(0, 0), screen=(1920, 1080)):
        self.x, self.y, self.w, self.h, self.req, self.screen, self.geo = x, y, w, h, req, screen, None

    def update_idletasks(self):
        pass

    def winfo_rootx(self):
        return self.x

    def winfo_rooty(self):
        return self.y

    def winfo_width(self):
        return self.w

    def winfo_height(self):
        return self.h

    def winfo_reqwidth(self):
        return self.req[0]

    def winfo_reqheight(self):
        return self.req[1]

    def winfo_screenwidth(self):
        return self.screen[0]

    def winfo_screenheight(self):
        return self.screen[1]

    def geometry(self, value):
        self.geo = value


def test_center_on_places_the_popup_in_the_middle_of_the_parent_and_on_the_screen():
    from sjjrs.winpos import center_on
    parent, popup = _Geo(1000, 200, 800, 600), _Geo(req=(400, 200))
    center_on(popup, parent)
    assert popup.geo == '+1200+400'
    center_on(popup, _Geo(-300, -100, 200, 100))                            # parent off the top left: clamped to 0
    assert popup.geo == '+0+0'
    center_on(popup, _Geo(1800, 1000, 400, 300))                            # off the bottom right: kept on the screen
    assert popup.geo == '+1520+880'
    big = _Geo(req=(3000, 2000))
    center_on(big, parent)                                                  # larger than the screen: at 0
    assert big.geo == '+0+0'


def test_tooltip_over_the_info_column(win, monkeypatch):
    monkeypatch.setattr(win.arr, 'identify_row', lambda y: 'arr:bass')
    col = {'c': '#2'}
    monkeypatch.setattr(win.arr, 'identify_column', lambda x: col['c'])
    win.on_hover(ev(win.arr))
    assert win._tip_job is not None
    win.on_hover(ev(win.arr))                                               # already scheduled: once
    win.hide_tip()
    assert win._tip_job is None
    win.show_tip('arr:bass', 10, 10)
    assert win._tip is not None
    col['c'] = '#0'
    win.on_hover(ev(win.arr))
    assert win._tip is None


def test_tone_info_icon_tooltip_and_popup(win, monkeypatch):
    item = {'i': 'tone:bass_vintage'}
    monkeypatch.setattr(win.tones, 'identify_row', lambda y: item['i'])
    monkeypatch.setattr(win.tones, 'identify_column', lambda x: '#4')
    win.on_hover(ev(win.tones))
    assert win._tip_job is not None
    assert win._tip_item == 'tone:bass_vintage'
    item['i'] = 'tone:bass_pick'                                            # another row: rescheduled for it
    win.on_hover(ev(win.tones))
    assert win._tip_job is not None
    assert win._tip_item == 'tone:bass_pick'
    win.show_tip('tone:bass_pick', 0, 0)
    label = win._tip.winfo_children()[0]
    assert label.cget('text') == win.info_text('tone:bass_pick')
    assert PK.default()['tones']['bass_pick']['description'] in label.cget('text')
    win.hide_tip()
    win.on_press(ev(win.tones))                                             # a click on the icon: the popup
    assert win._popup.title() == 'bass_pick'
    assert win._press is None
    monkeypatch.setattr(win.tones, 'identify_column', lambda x: '#2')
    win.on_press(ev(win.tones))                                             # elsewhere: a drag source
    assert win._press[0] == ('tone', 'bass_pick')


def test_change_colour_from_the_package_menu(win, chooser):
    chooser.colours = [[255, 0, 255]]
    menu = win.context_menu('pkg:red')
    menu.invoke(menu.index('Change colour...'))
    assert win.selected() == ('pkg', 'red')
    assert win.model.package('red')['rgb'] == [255, 0, 255]


@pytest.fixture
def covered(root, boxes):
    """An editor with the coverage of three songs (song 3 lacks bass_stem / bass_hymn ... like most) and two songs
    without a report."""
    every = set(VR.VARIANTS)
    avail = {1: every, 2: every - {'bass_hymn', 'bass_stem', 'bass_dropd'}, 3: every - {'bass_hymn', 'bass_stem'}}
    w = PE.PackageEditorWindow(root, PK.default(), FakeSettings(), lambda cfg: None, availability=avail,
                               missing=[9, 7, 8])
    yield w
    if w.winfo_exists():
        w.destroy()


def test_coverage_texts_follow_the_edits(covered, monkeypatch):
    win = covered
    expected = PEM.coverage(win.model.cfg, win.availability)
    assert win.tree.item('slot:blue:bass', 'values')[1] == '✔ 2 arrangements in all 3 songs'
    assert win.tree.item('slot:blue:bass', 'tags') == ('cover_ok',)
    # two of each would be over PK.MAX_ARRANGEMENTS: blue drops its lead bonus
    assert win.tree.item('slot:blue:lead', 'values')[1] == '⚠ only 1 arrangement in 3 songs'
    used = expected['orange']['bass'].used
    for i, n in enumerate(used):
        assert win.tree.item(f'var:orange:bass:{i}', 'values')[1].endswith(PE.used_text(n))
    assert 'never used' in win.tree.item(f'var:orange:bass:{used.index(0)}', 'values')[1]   # bass_stem
    win.model.clear_slot('blue', 'rhythm')
    win.model.insert_entry('blue', 'rhythm', 'rhythm')
    win.refresh()                                                           # recomputed: one rhythm left
    assert win.tree.item('slot:blue:rhythm', 'values')[1] == '⚠ only 1 arrangement in 3 songs'
    assert win.tree.item('slot:blue:rhythm', 'tags') == ('cover_warn',)
    win.tree.item('slot:blue:rhythm', open=False)
    win._slot_text('slot:blue:rhythm')
    assert win.tree.item('slot:blue:rhythm', 'values')[1] == 'rhythm 9 · ⚠ only 1 arrangement in 3 songs'
    menu = win.context_menu('slot:red:bass')
    menu.invoke(menu.index('Remove all variants'))                          # empty: the first package's
    assert win.tree.item('slot:red:bass', 'values')[1] == f'{PE.EMPTY_SLOT} · ✔ 2 arrangements in all 3 songs'
    assert win.tree.item('slot:red:bass', 'tags') == ('empty',)
    # the tooltip of the description column names the songs without a report
    assert win.tip_text('slot:blue:bass') == win.tip_text('var:blue:bass:0') == (
        'Not counted: 3 songs of this language have no generated report yet (7-9).')
    monkeypatch.setattr(win.tree, 'identify_row', lambda y: 'slot:blue:bass')
    col = {'c': '#2'}
    monkeypatch.setattr(win.tree, 'identify_column', lambda x: col['c'])
    win.on_hover(ev(win.tree))
    assert win._tip_job is not None
    col['c'] = '#1'
    win.on_hover(ev(win.tree))                                              # the tone column: no tooltip
    assert win._tip_job is None
    assert win._tip is None


def test_no_tooltip_without_missing_songs_and_no_generated_song(root, boxes, monkeypatch):
    w = PE.PackageEditorWindow(root, PK.default(), FakeSettings(), lambda cfg: None, availability={})
    assert w.tree.item('slot:blue:lead', 'values')[1] == 'no song generated yet'
    assert not w.tree.item('slot:blue:lead', 'tags')
    assert w.tree.item('var:blue:lead:0', 'values')[1] == 'main · never used'
    assert w.missing_text() is None
    assert w.tip_text('slot:blue:lead') is None
    monkeypatch.setattr(w.tree, 'identify_row', lambda y: 'slot:blue:lead')
    monkeypatch.setattr(w.tree, 'identify_column', lambda x: '#2')
    w.on_hover(ev(w.tree))
    assert w._tip_job is None
    w.destroy()


# --- closing ----------------------------------------------------------------------------------------------------

def test_save_unchanged_just_closes(win, boxes):
    win.save()
    assert not win.winfo_exists()
    assert win.saved == []
    assert boxes.calls == []
    assert 'geometry_packages' in win.settings


def test_save_lists_errors(win, boxes):
    win.model.set_name('green', 'heading', 'H', ' ')
    win.save()
    assert boxes.calls[-1][0] == 'error'
    assert 'green' in boxes.calls[-1][2]
    assert win.winfo_exists()


def test_save_changed_asks_and_hands_over_the_result(win, boxes):
    win.model.set_rgb('green', [60, 60, 60])
    boxes.answer = False
    win.save()
    assert win.winfo_exists()
    assert win.saved == []
    assert boxes.calls[-1][0] == 'save'
    assert '• Green - colour changed' in boxes.calls[-1][2]
    assert ('Kept: Blue, Yellow, Red, Purple, Orange, Brown, White, Black, Teal, Pink, Sky, Khaki, Slate, Mint, '
            'Lavender, Coral, Olive, Lime.') in boxes.calls[-1][2]
    boxes.answer = True
    win.save()
    assert not win.winfo_exists()
    assert [p['rgb'] for p in win.saved[0]['packages'] if p['id'] == 'green'] == [[60, 60, 60]]


def test_save_names_and_order_only_writes_without_a_question(win, boxes):
    win.model.set_package_name('green', 'Grün')
    win.model.shift_package('yellow', 1)
    win.save()
    assert not win.winfo_exists()
    assert boxes.calls == []
    assert [p['name'] for p in win.saved[0]['packages']][1:4] == ['Grün', 'Red', 'Yellow']


def test_save_gives_a_new_package_its_keys(win, boxes):
    pid = win.model.add_package()
    win.model.set_package_name(pid, 'Hugó')
    win.model.set_rgb(pid, [0, 255, 255])
    win.save()
    assert boxes.calls[-1][0] == 'save'
    assert '• Hugó - new package' in boxes.calls[-1][2]
    new = win.saved[0]['packages'][-1]
    assert (new['id'], new['folder'], new['dlc_suffix']) == ('hugo', 'hugo', 'h')


def test_save_dialog_buttons(root, monkeypatch):
    d = PE.QuestionDialog(root, 'Package layout changed', 'msg', 'Save and delete', 'Cancel', default_yes=True)
    assert d.title() == 'Package layout changed'
    assert str(d.yes_button.cget('default')) == 'active'
    assert d.yes_button.cget('text') == 'Save and delete'
    assert d.no_button.cget('text') == 'Cancel'
    assert d.yes_button.winfo_manager() == 'pack'
    assert d.yes_button.pack_info()['padx'] == 0  # rightmost
    d.yes_button.invoke()
    assert d.answer is True
    assert not d.winfo_exists()
    d = PE.QuestionDialog(root, 'Package layout changed', 'msg', 'Save and delete', 'Cancel', default_yes=True)
    d.no_button.invoke()
    assert d.answer is False
    assert not d.winfo_exists()
    monkeypatch.setattr(PE.QuestionDialog, 'wait_window', lambda self: self.yes())
    assert PE.ask_save(root, 'x') is True
    monkeypatch.setattr(PE.QuestionDialog, 'wait_window', lambda self: self.no())
    assert PE.ask_save(root, 'x') is False


def test_minimum_asks_and_leaves_one_package(win, boxes):
    before = len(win.model.packages)
    boxes.answer = False
    win.minimum()
    assert len(win.model.packages) == before > 1
    boxes.answer = True
    win.minimum()
    assert [p['id'] for p in win.model.packages] == ['blue']
    assert win.saved == []                                                  # nothing is written until Save


def test_cancel_and_reset(win, boxes):
    win.model.set_rgb('green', [60, 60, 60])
    boxes.answer = False
    win.reset()
    assert win.model.package('green')['rgb'] == [60, 60, 60]
    win.cancel()
    assert win.winfo_exists()
    boxes.answer = True
    win.reset()
    assert not win.model.changed()
    win.model.set_rgb('green', [60, 60, 60])
    win.on_escape()                                                         # nothing open: cancels the editor
    assert not win.winfo_exists()
    assert win.saved == []
    assert [c[2] for c in boxes.calls if c[0] == 'ask'][-1] == 'Discard your changes?'


def test_cancel_with_an_unfinished_package_asks_the_not_finished_question(win, boxes):
    win.add_package()
    boxes.answer = False                                                    # Back to the editor
    win.cancel()
    assert win.winfo_exists()
    assert boxes.calls[-1][0] == 'discard'
    assert 'cannot be saved like this' in boxes.calls[-1][2]
    assert 'Name: not given yet' in boxes.calls[-1][2]
    assert not [c for c in boxes.calls if c[0] == 'ask']                    # not "Discard your changes?"
    win.protocol('WM_DELETE_WINDOW')                                        # the close button goes the same way
    boxes.answer = True
    win.on_escape()
    assert not win.winfo_exists()
    assert win.saved == []


@pytest.fixture
def files(monkeypatch):
    """Patches the file dialogs: `path` is what both return ('' = cancelled), `calls` records the kwargs."""
    rec = SimpleNamespace(path='', calls=[])

    def ask(**kw):
        rec.calls.append(kw)
        return rec.path

    monkeypatch.setattr(PE.filedialog, 'askopenfilename', ask)
    monkeypatch.setattr(PE.filedialog, 'asksaveasfilename', ask)
    return rec


def test_save_as_writes_the_file_and_leaves_the_editor_open(win, boxes, files, tmp_path):
    files.path = str(tmp_path / 'mine.json')
    win.save_as()
    assert [p['id'] for p in PK.load(files.path, force_default=False)['packages']] == win.model.ids()
    assert win.winfo_exists()
    assert not win.saved
    assert not boxes.calls
    assert win.settings['packages_dir'] == str(tmp_path)
    win.save_as()
    assert files.calls[-1]['initialdir'] == str(tmp_path)


def test_save_as_refuses_the_active_file(win, boxes, files, tmp_path):
    win.active_file = tmp_path / 'packages.json'
    files.path = str(win.active_file)
    win.save_as()
    assert boxes.calls[-1][0] == 'error'
    assert not win.active_file.exists()


def test_save_as_cancelled_unfinished_or_unwritable(win, boxes, files, tmp_path):
    win.save_as()                                                    # cancelled dialog
    assert not boxes.calls
    assert 'packages_dir' not in win.settings
    files.path = str(tmp_path)                                       # a folder
    win.save_as()
    assert boxes.calls[-1][0] == 'error'
    win.add_package()
    assert win.save_as_button.instate(['disabled'])
    files.calls.clear()
    win.save_as()
    assert boxes.calls[-1][0] == 'error'
    assert not files.calls


def test_load_replaces_the_editing_copy(win, boxes, files, tmp_path):
    cfg = PK.default()
    cfg['packages'] = cfg['packages'][:2]
    PK.save(cfg, tmp_path / 'two.json')
    files.path = str(tmp_path / 'two.json')
    win.load_file()
    assert children(win.tree) == [f'pkg:{p["id"]}' for p in cfg['packages']]
    assert win.model.changed()
    assert not win.saved
    assert not boxes.calls


def test_load_asks_before_losing_changes_and_reports_a_bad_file(win, boxes, files, tmp_path):
    win.load_file()                                                  # cancelled dialog
    assert not win.model.changed()
    (tmp_path / 'bad.json').write_text('nonsense', encoding='utf-8')
    files.path = str(tmp_path / 'bad.json')
    win.load_file()
    assert boxes.calls[-1][0] == 'error'
    assert not win.model.changed()
    win.add_package()
    boxes.answer = False
    files.calls.clear()
    win.load_file()
    assert boxes.calls[-1][0] == 'ask'
    assert not files.calls


from old_layout import use_old_layout as _use_old_layout  # noqa: E402


@pytest.fixture(autouse=True)
def _old_package_layout(monkeypatch):
    """These tests were written for the package layout before 2026-12-19 (tests/old_layout.py)."""
    _use_old_layout(monkeypatch)
