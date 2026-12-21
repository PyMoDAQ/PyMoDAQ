from pathlib import Path
from unittest import mock

import numpy as np
import pytest

from pymodaq_data.data import Axis, DataRaw, DataToExport
from pymodaq_data.h5modules.data_saving import DataToExportSaver
from pymodaq_data.h5modules.saving import H5SaverLowLevel
from pymodaq_gui.h5modules import browsing
from qtpy import QtWidgets


@pytest.fixture
def h5_path(tmp_path):
    dte = DataToExport('test')
    for name, concept in (('background', 'DarkSpectrum'), ('signal', 'SampleSpectrum')):
        data = DataRaw(name, data=[np.random.rand(10)], units='counts', labels=[name],
                       axes=[Axis('x', data=np.arange(10.), index=0)])
        data.add_extra_attribute(semantic_iri='https://x.org/spectro#' + concept,
                                 quantity_kind='qk:Count', unit_iri='unit:NUM')
        dte.append(data)
    h5 = H5SaverLowLevel()
    path = tmp_path / 'file.h5'
    h5.init_file(file_name=path, new_file=True)
    DataToExportSaver(h5).add_data(h5.get_set_group(h5.raw_group, 'Det'), dte)
    h5.close_file()
    return path


def test_modes_show_same_data(qtbot, h5_path, monkeypatch):
    monkeypatch.setattr(browsing, 'config', FakeConfig())
    browser = open_browser(qtbot, h5_path)
    shown = []
    browser.hyper_viewer.show_data = lambda data, **kwargs: shown.append(data)
    tree = browser.view.h5file_tree.tree

    def leaves():
        stack, found = [tree.topLevelItem(0)], []
        while stack:
            item = stack.pop()
            stack += [item.child(i) for i in range(item.childCount())]
            if item.text(2).endswith('Data00'):
                found.append(item)
        return found

    assert [browser.view.mode_combo.itemData(i) for i in range(browser.view.mode_combo.count())] == \
        ['hdf5', 'concept', 'module', 'quantity']

    for mode in ('hdf5', 'concept', 'module', 'quantity'):
        browser.set_mode(mode)
        assert len(leaves()) == 2
        shown.clear()
        for leaf in leaves():
            tree.setCurrentItem(leaf)
            browser.show_h5_data(leaf)
        assert sorted(d.name for d in shown) == ['background', 'signal']

    # an item that is only a grouping label (a concept) does nothing on double-click
    browser.set_mode('concept')
    shown.clear()
    tree.setCurrentItem(tree.topLevelItem(0).child(0))
    browser.show_h5_data(tree.currentItem())
    assert shown == []


def test_semantics_choice(qtbot, h5_path, tmp_path, monkeypatch):
    pytest.importorskip('rdflib')
    monkeypatch.setattr(browsing, 'config', FakeConfig())
    ttl = tmp_path / 'onto.ttl'
    ttl.write_text("""
@prefix : <https://x.org/spectro#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
:Spectrum rdfs:label "Spectrum" .
:DarkSpectrum rdfs:subClassOf :Spectrum ; rdfs:label "Dark" .
""")
    browser = open_browser(qtbot, h5_path)
    tree = browser.view.h5file_tree.tree
    combo = browser.view.semantics_combo
    assert [combo.itemData(i) for i in range(combo.count())] == ['', browsing.OTHER_FILE]
    assert not combo.isEnabled()  # standard hierarchy: no ontology involved

    browser.set_mode('concept')
    assert combo.isEnabled()
    labels = lambda: [tree.topLevelItem(0).child(i).text(0) for i in range(tree.topLevelItem(0).childCount())]
    assert labels() == ['Dark spectrum', 'Sample spectrum']

    with mock.patch.object(browsing, 'select_file', return_value=ttl):  # "Other file..."
        browser.set_semantics_choice(browsing.OTHER_FILE)
    # the ontology only knows the dark spectrum: 'Sample spectrum' stays at the top with its default label
    assert labels() == ['Sample spectrum', 'Spectrum']
    assert tree.topLevelItem(0).child(1).child(0).text(0) == 'Dark'
    assert combo.currentText() == 'onto.ttl'  # the chosen file is now in the list

    with mock.patch.object(browsing, 'select_file', return_value=None):  # cancelled: nothing changes
        browser.set_semantics_choice(browsing.OTHER_FILE)
    assert labels() == ['Sample spectrum', 'Spectrum']

    browser.set_semantics_choice(browsing.NO_SEMANTICS)
    assert labels() == ['Dark spectrum', 'Sample spectrum']


class FakeConfig:
    """Stand-in for the user config, so that tests do not write in the real one"""
    def __init__(self, **values):
        self.values = {'last_ontology': '', 'ontology_files': [], 'representation': ['hdf5', 'concept', 'quantity'],
                       **values}

    def __call__(self, *path):
        return self.values[path[-1]]

    def __setitem__(self, path, value):
        self.values[path[-1]] = value


def make_ttl(path):
    path.write_text('@prefix : <https://x.org/spectro#> . @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .'
                    ' :Spectrum rdfs:label "Spectrum" . :DarkSpectrum rdfs:subClassOf :Spectrum .')
    return path


_opened = []


@pytest.fixture(autouse=True)
def quit_browsers():
    """Each browser a test opens is quit at its end, as the application quits it (the Quit action)

    Left to the test's variables, a browser was collected at any time after the test, even during the next one,
    while Qt was still deleting its window: pyqtgraph then used a deleted legend and crashed.
    """
    yield
    while _opened:
        _opened.pop().quit_fun()


def open_browser(qtbot, h5_path):
    with mock.patch.object(browsing.H5Browser, 'check_version'):
        window = QtWidgets.QMainWindow()
        browser = browsing.H5Browser(window, h5file_path=h5_path)
    qtbot.addWidget(window)
    _opened.append(browser)
    return browser


def test_semantics_choice_is_remembered(qtbot, h5_path, tmp_path):
    pytest.importorskip('rdflib')
    first, second = make_ttl(tmp_path / 'first.ttl'), make_ttl(tmp_path / 'second.ttl')
    fake = FakeConfig()
    with mock.patch.object(browsing, 'config', fake):
        browser = open_browser(qtbot, h5_path)
        browser.set_mode('concept')
        for ttl in (first, second):
            with mock.patch.object(browsing, 'select_file', return_value=ttl):
                browser.set_semantics_choice(browsing.OTHER_FILE)
        assert fake.values['last_ontology'] == str(second)
        assert fake.values['ontology_files'] == [str(second), str(first)]  # most recent first

        # next start: the last ontology is selected again and both files are in the list
        later = open_browser(qtbot, h5_path)
        assert later.semantics_key == str(second)
        later.set_mode('concept')
        combo = later.view.semantics_combo
        assert combo.currentText() == 'second.ttl'
        assert [combo.itemText(i) for i in range(combo.count())] == \
            ['No ontology', 'second.ttl', 'first.ttl', 'Other file...']

    # a remembered file that disappeared is ignored, without error
    second.unlink()
    with mock.patch.object(browsing, 'config', FakeConfig(last_ontology=str(second),
                                                           ontology_files=[str(second), str(first)])):
        browser = open_browser(qtbot, h5_path)
        assert browser.semantics_key == browsing.NO_SEMANTICS
        browser.set_mode('concept')
        assert [browser.view.semantics_combo.itemText(i) for i in range(browser.view.semantics_combo.count())] == \
            ['No ontology', 'first.ttl', 'Other file...']


def test_representation_mode_is_remembered(qtbot, h5_path):
    fake = FakeConfig()
    with mock.patch.object(browsing, 'config', fake):
        browser = open_browser(qtbot, h5_path)
        assert browser.mode == 'hdf5'  # default: first of the list
        browser.set_mode('quantity')
        assert fake.values['representation'] == ['quantity', 'hdf5', 'concept', 'module']
        browser.set_mode('concept')
        assert fake.values['representation'] == ['concept', 'quantity', 'hdf5', 'module']

        later = open_browser(qtbot, h5_path)  # next start
        assert later.mode == 'concept'
        assert later.view.mode_combo.currentData() == 'concept'
        assert later.view.h5file_tree.tree.topLevelItem(0).text(0) == 'By concept'

    # an unknown or removed mode in the config falls back to the standard hierarchy
    with mock.patch.object(browsing, 'config', FakeConfig(representation=['gone', 'hdf5'])):
        assert open_browser(qtbot, h5_path).mode == browsing.HIERARCHY_MODE


def test_copy_node_path_in_every_mode(qtbot, h5_path, monkeypatch):
    monkeypatch.setattr(browsing, 'config', FakeConfig())
    browser = open_browser(qtbot, h5_path)
    tree = browser.view.h5file_tree.tree
    clipboard = QtWidgets.QApplication.clipboard()
    action = browser.get_action('copy_path')
    assert action in tree.actions()  # in the right-click menu

    def items():
        stack, found = [tree.topLevelItem(0)], []
        while stack:
            item = stack.pop()
            stack += [item.child(i) for i in range(item.childCount())]
            found.append(item)
        return found

    for mode in ('hdf5', 'concept', 'quantity'):
        browser.set_mode(mode)
        for item in items():
            clipboard.setText('')
            tree.setCurrentItem(item)
            if item.text(2):  # points to a node: the action copies its full path
                assert action.isEnabled()
                action.trigger()
                assert clipboard.text() == item.text(2)
                assert item.text(2).startswith('/')
            else:  # only a grouping label (concept, unit): nothing to copy
                assert not action.isEnabled()
                action.trigger()
                assert clipboard.text() == ''


def test_standard_hierarchy_names_low_level_nodes(qtbot, h5_path, monkeypatch):
    monkeypatch.setattr(browsing, 'config', FakeConfig())
    browser = open_browser(qtbot, h5_path)
    assert browser.mode == 'hdf5'
    tree = browser.view.h5file_tree.tree
    names = {}
    stack = [tree.topLevelItem(0)]
    while stack:
        item = stack.pop()
        stack += [item.child(i) for i in range(item.childCount())]
        names[item.text(2)] = item.text(0)
    base = '/RawData/Det/Data1D/CH00'
    assert names[base] == 'CH00 · background'
    assert names[base + '/Data00'] == 'Data00 · background [counts]'
    assert names[base + '/Axis00'] == 'Axis00 · x'            # no unit on that axis
    assert names['/RawData/Det/Data1D'] == 'Data1D' and names['/RawData'] == 'RawData'


def test_quantity_mode_shows_axes(qtbot, h5_path, monkeypatch):
    monkeypatch.setattr(browsing, 'config', FakeConfig())
    browser = open_browser(qtbot, h5_path)
    browser.set_mode('quantity')
    tree = browser.view.h5file_tree.tree
    top = tree.topLevelItem(0)
    assert [top.child(i).text(0) for i in range(top.childCount())][-1] == 'Axes'
    axes = top.child(top.childCount() - 1)
    leaf = axes.child(0).child(0).child(0)
    assert leaf.text(0).startswith('Axis00 · x') and leaf.text(2).endswith('/Axis00')
    shown = []
    browser.hyper_viewer.show_data = lambda data, **kwargs: shown.append(data)
    tree.setCurrentItem(leaf)
    browser.show_h5_data(leaf)
    assert len(shown) == 1  # the axis data are shown as in the standard hierarchy


def test_summary_snippet_and_column(qtbot, h5_path, monkeypatch):
    monkeypatch.setattr(browsing, 'config', FakeConfig())
    browser = open_browser(qtbot, h5_path)
    browser.set_mode('module')
    tree = browser.view.h5file_tree.tree

    def data_items():
        found, stack = [], [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
        while stack:
            item = stack.pop()
            stack += [item.child(i) for i in range(item.childCount())]
            if item.text(2).endswith('Data00'):
                found.append(item)
        return found

    items = data_items()
    assert tree.isColumnHidden(1)  # the summary does not take room in the tree...
    assert items and all(item.text(1) and item.text(1) in item.toolTip(0) for item in items)  # ...it is in the tooltip
    tree.setCurrentItem(items[0])
    assert not browser.view.summary_label.isHidden()
    assert browser.get_action('copy_snippet').isEnabled()
    browser.copy_python_snippet()
    snippet = QtWidgets.QApplication.clipboard().text()
    assert 'load_dwa_from_name_origin(' in snippet and repr(str(h5_path)) in snippet  # the path is escaped
    assert 'where=' in snippet  # the search starts from the selected data group
    exec(compile(snippet, 'snippet', 'exec'), {})  # the snippet runs

    tree.setCurrentItem(tree.topLevelItem(0))  # a grouping item: no summary, no snippet
    assert browser.view.summary_label.isHidden()
    assert not browser.get_action('copy_snippet').isEnabled()


def visible_leaves(tree):
    stack, found = [tree.topLevelItem(0)], []
    while stack:
        item = stack.pop()
        stack += [item.child(i) for i in range(item.childCount())]
        if item.text(2).endswith('Data00') and not item.isHidden():
            found.append(item.text(2))
    return sorted(found)


def test_filter_box_follows_the_rule_of_the_settings_trees(qtbot, h5_path, monkeypatch):
    monkeypatch.setattr(browsing, 'config', FakeConfig())
    browser = open_browser(qtbot, h5_path)
    view = browser.view
    tree = view.h5file_tree.tree
    assert len(visible_leaves(tree)) == 2

    view.filter_tree('SIGNAL')  # case insensitive, on the name of a node
    assert len(visible_leaves(tree)) == 1

    view.filter_tree('Det')  # a group matches: all its descendants are shown
    assert len(visible_leaves(tree)) == 2

    view.filter_tree('no such node')
    assert visible_leaves(tree) == []

    view.filter_tree('')  # empty: everything is back
    assert len(visible_leaves(tree)) == 2


def test_filter_is_kept_when_the_mode_changes(qtbot, h5_path, monkeypatch):
    monkeypatch.setattr(browsing, 'config', FakeConfig())
    browser = open_browser(qtbot, h5_path)
    browser.view.search_edit.setText('signal')
    browser.view.filter_tree('signal')
    for mode in ('concept', 'module', 'hdf5'):
        browser.set_mode(mode)
        assert len(visible_leaves(browser.view.h5file_tree.tree)) == 1, mode


def test_filter_finds_the_summary_in_the_hdf5_hierarchy(qtbot, h5_path, monkeypatch):
    monkeypatch.setattr(browsing, 'config', FakeConfig())
    browser = open_browser(qtbot, h5_path)
    tree = browser.view.h5file_tree.tree
    browser.set_mode('hdf5')
    browser.view.filter_tree('x: 10')  # the axis of the data, told by the summary only
    assert len(visible_leaves(tree)) == 2
    browser.view.filter_tree('x: 11')
    assert visible_leaves(tree) == []


def test_filter_finds_the_full_name_of_a_shortened_label(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(browsing, 'config', FakeConfig())
    long_name = 'elapsed time since the start of the scan, in seconds, as measured by the controller'
    dte = DataToExport('test', data=[DataRaw(long_name, data=[np.random.rand(10)], labels=['t'],
                                             axes=[Axis('x', data=np.arange(10.), index=0)])])
    h5 = H5SaverLowLevel()
    path = tmp_path / 'long.h5'
    h5.init_file(file_name=path, new_file=True)
    DataToExportSaver(h5).add_data(h5.get_set_group(h5.raw_group, 'Det'), dte)
    h5.close_file()
    browser = open_browser(qtbot, path)
    tree = browser.view.h5file_tree.tree
    browser.view.filter_tree('as measured by the controller')  # the end is cut in the label, not in the tooltip
    assert len(visible_leaves(tree)) == 1


def test_settings_of_the_previous_selection_are_cleared(qtbot, h5_path, monkeypatch):
    monkeypatch.setattr(browsing, 'config', FakeConfig())
    browser = open_browser(qtbot, h5_path)
    tree = browser.view.h5file_tree.tree
    browser.settings.addChild({'name': 'stale', 'title': 'stale', 'type': 'str', 'value': 'from another module'})
    assert browser.settings.children()
    stack, leaf = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())], None
    while stack and leaf is None:
        item = stack.pop()
        stack += [item.child(i) for i in range(item.childCount())]
        leaf = item if item.text(2).endswith('Data00') else None
    tree.setCurrentItem(leaf)
    browser.show_h5_attributes()  # this data has no settings of its own nor from its module
    assert browser.settings.children() == []
