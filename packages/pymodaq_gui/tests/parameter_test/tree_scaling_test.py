"""Sizes of the entries of the parameter trees: font size of the configuration times the scale option"""
import gc
import os
import subprocess
import sys
import weakref

import pytest
from qtpy import QtCore, QtGui, QtWidgets

from pymodaq_gui import qt_utils
from pymodaq_gui.examples.parameter_ex import ParameterEx
from pymodaq_gui.parameter import Parameter, ParameterTree, ioxml
from pymodaq_gui.parameter.tree_scaling import SCROLL_BAR_CONTAINERS
from pymodaq_gui.qt_utils import get_tree_font_size, tree_font_signaller
from pymodaq_gui.utils.widgets.tree_toml import TreeFromToml

PARAMS = [{'title': 'Group', 'name': 'group', 'type': 'group', 'children': [
    {'title': 'Plain', 'name': 'plain', 'type': 'int', 'value': 1},
    {'title': 'Large', 'name': 'large', 'type': 'float', 'value': 1.5, 'scale': 1.5},
    {'title': 'Led', 'name': 'led', 'type': 'led', 'value': True, 'scale': 2},
    {'title': 'Choice', 'name': 'choice', 'type': 'list', 'limits': ['a', 'b'], 'scale': 2},
    {'title': 'Push', 'name': 'push', 'type': 'action'}]}]


@pytest.fixture
def font_size(monkeypatch):
    """Set the font size of the configuration, without touching the one of the user"""
    sizes = {'size': 0}

    class FakeConfig:
        def get(self, key, default=None):
            assert key == ('gui', 'style', 'tree_font_size')
            return sizes['size']

    monkeypatch.setattr(qt_utils, 'config', FakeConfig())

    def set_size(size):
        sizes['size'] = size
        tree_font_signaller.refresh()
    return set_size


def make_tree(qtbot, params):
    tree = ParameterTree()
    qtbot.addWidget(tree)
    settings = Parameter.create(name='settings', type='group', children=params)
    tree.setParameters(settings, showTop=False)
    tree.resize(500, 800)
    tree.show()
    settle()
    return tree, settings


def settle():
    for _ in range(3):
        QtWidgets.QApplication.processEvents()


def item_of(tree, param):
    return next(item for item in tree.listAllItems() if getattr(item, 'param', None) is param)


def height(tree, param):
    return tree.visualItemRect(item_of(tree, param)).height()


def point_size(tree, param):
    item = item_of(tree, param)
    font = item.data(0, QtCore.Qt.ItemDataRole.FontRole)
    return (tree.font() if font is None else font).pointSizeF()


def sizes(tree):
    """All that the scaling changes, for all the items and their widgets"""
    found = []
    for item in tree.listAllItems():
        found.append((item.text(0), item.sizeHint(0), item.sizeHint(1), tree.visualItemRect(item).height()))
        for column in (0, 1):
            font = item.data(column, QtCore.Qt.ItemDataRole.FontRole)
            found.append(None if font is None else font.toString())
            root = tree.itemWidget(item, column)
            widgets = [] if root is None else [root] + root.findChildren(QtWidgets.QWidget)
            found.append(sorted(  # Qt reorders the children of the tables
                (type(widget).__name__, widget.font().toString(), str(widget.minimumSize()), str(widget.maximumSize()),
                 str(widget.iconSize()) if isinstance(widget, QtWidgets.QAbstractButton) else '')
                for widget in widgets if widget.objectName() not in SCROLL_BAR_CONTAINERS))
    return found


def test_nothing_is_touched_by_default(qtbot, font_size):
    font_size(0)
    tree, settings = make_tree(qtbot, [{'title': 'A', 'name': 'a', 'type': 'int', 'value': 1}])
    for item in tree.listAllItems():
        assert not hasattr(item, '_scaling')


def test_scale_option_applies_to_its_entry_only(qtbot, font_size):
    font_size(0)
    tree, settings = make_tree(qtbot, PARAMS)
    system = tree.font().pointSizeF()
    group = settings.child('group')
    assert point_size(tree, group.child('plain')) == system
    assert point_size(tree, group.child('large')) == pytest.approx(1.5 * system)
    assert height(tree, group.child('large')) > height(tree, group.child('plain'))
    widget = tree.itemWidget(item_of(tree, group.child('large')), 1)
    assert widget.font().pointSizeF() == pytest.approx(1.5 * system)
    assert item_of(tree, group.child('led')).widget.width() == 40  # 20 px by default
    assert item_of(tree, group.child('choice')).widget.maximumHeight() > 20


def test_font_size_is_applied_live_and_combined_with_the_scale(qtbot, font_size):
    font_size(0)
    tree, settings = make_tree(qtbot, PARAMS)
    group = settings.child('group')
    plain = height(tree, group.child('plain'))
    font_size(18)
    settle()
    assert point_size(tree, group.child('plain')) == pytest.approx(18)
    assert point_size(tree, group.child('large')) == pytest.approx(27)
    assert height(tree, group.child('plain')) > plain
    assert item_of(tree, group.child('push')).button.font().pointSizeF() == pytest.approx(18)
    other, other_settings = make_tree(qtbot, PARAMS)  # a tree created afterwards
    assert point_size(other, other_settings.child('group', 'plain')) == pytest.approx(18)


def test_every_type_gets_its_size_back(qtbot, font_size):
    font_size(0)
    tree, settings = make_tree(qtbot, ParameterEx.params)
    tree.doItemsLayout()  # the first layout of pyqtgraph's tree makes a few lines (slide, date...) 2-3 px higher
    settle()
    before = sizes(tree)
    for size in (14, 20, 7):
        font_size(size)
        settle()
        assert sizes(tree) != before
    font_size(0)
    settle()
    assert sizes(tree) == before


def test_entries_added_later_and_scale_changed_live(qtbot, font_size):
    font_size(0)
    tree, settings = make_tree(qtbot, PARAMS)
    system = tree.font().pointSizeF()
    added = settings.child('group').addChild({'title': 'Added', 'name': 'added', 'type': 'int', 'value': 1, 'scale': 2})
    settle()
    assert point_size(tree, added) == pytest.approx(2 * system)
    large = height(tree, added)
    added.setOpts(scale=1)
    settle()
    assert point_size(tree, added) == system
    assert height(tree, added) < large


def test_renaming_a_scaled_entry(qtbot, font_size):
    font_size(0)
    tree, settings = make_tree(qtbot, [{'name': 'untitled', 'type': 'int', 'value': 1, 'scale': 2}])
    param = settings.child('untitled')
    assert param.name() == 'untitled'
    param.setOpts(title='A much longer title')
    item = item_of(tree, param)
    metrics = QtGui.QFontMetrics(item.font(0))
    assert item.sizeHint(0).width() >= metrics.horizontalAdvance('A much longer title')


def test_font_of_the_tree_changed(qtbot, font_size):
    font_size(0)
    tree, settings = make_tree(qtbot, PARAMS)
    font = QtGui.QFont(tree.font())
    font.setPointSizeF(12)
    tree.setFont(font)
    settle()
    assert point_size(tree, settings.child('group', 'large')) == pytest.approx(18)


@pytest.mark.parametrize('scale', [0, -1, 'big', True, float('nan'), float('inf')])
def test_invalid_scale_is_ignored(qtbot, font_size, scale):
    font_size(0)
    with pytest.warns(UserWarning, match='scale option'):
        tree, settings = make_tree(qtbot, [{'title': 'A', 'name': 'a', 'type': 'int', 'value': 1, 'scale': scale}])
    assert point_size(tree, settings.child('a')) == tree.font().pointSizeF()


def test_cleared_tree_stops_following(qtbot, font_size):
    font_size(0)
    tree, settings = make_tree(qtbot, PARAMS)
    tree.clear()
    settings.child('group', 'plain').setOpts(scale=3)
    tree.setParameters(settings, showTop=False)
    settle()
    assert point_size(tree, settings.child('group', 'plain')) == pytest.approx(3 * tree.font().pointSizeF())


def test_scale_is_kept_in_xml():
    settings = Parameter.create(name='settings', type='group', children=PARAMS)
    restored = Parameter.create(name='settings', type='group',
                                children=ioxml.XML_string_to_parameter(ioxml.parameter_to_xml_string(settings)))
    assert restored.child('group', 'large').opts['scale'] == 1.5
    assert 'scale' not in restored.child('group', 'plain').opts


@pytest.mark.parametrize('value, expected', [(0, None), (-3, None), ('12', None), (True, None), (11, 11), (10.5, 10.5),
                                             (2, 6), (200, 32)])
def test_font_size_of_the_configuration(font_size, value, expected):
    font_size(value)
    assert get_tree_font_size() == expected


def test_preferences_apply_the_font_size(qtbot, tmp_path):
    class Saved:
        config_path = tmp_path

        def __init__(self):
            self.values = {'style': {'tree_font_size': 0}}

        def __call__(self, *path):
            return self.values

        def __setitem__(self, path, value):
            self.values[path[0]][path[1]] = value

        def save(self):
            pass

    config = Saved()
    preferences = TreeFromToml(config)
    qtbot.addWidget(preferences.settings_tree)
    preferences.settings.child('style', 'tree_font_size').setValue(14)
    with qtbot.waitSignal(tree_font_signaller.size_changed, timeout=1000):
        preferences.commit_config_changes_cache()
    assert config.values['style']['tree_font_size'] == 14


@pytest.mark.parametrize('first', ['pymodaq_gui.parameter', 'pymodaq_gui.managers.parameter_manager'])
def test_parameter_manager_uses_the_pymodaq_tree(first):
    """Whatever is imported first: in a new process, the modules being already imported in this one"""
    code = (f'import {first}, pymodaq_gui.parameter as parameter, pymodaq_gui.managers.parameter_manager as manager; '
            f'assert manager.ParameterTree is parameter.ParameterTree')
    env = {**os.environ, 'PYTHONPATH': os.pathsep.join(path for path in sys.path if path)}
    subprocess.run([sys.executable, '-c', code], check=True, env=env, timeout=120)


def test_tree_is_freed_without_the_garbage_collector(qtbot, font_size):
    """A reference cycle leaves the deletion of the tree to the garbage collector, which crashes PySide6 at random"""
    font_size(0)
    gc.collect()
    gc.disable()
    try:
        tree = ParameterTree()
        tree.setParameters(Parameter.create(name='settings', type='group', children=PARAMS), showTop=False)
        reference = weakref.ref(tree)
        del tree
        assert reference() is None
    finally:
        gc.enable()
