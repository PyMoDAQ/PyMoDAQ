"""Sizes of the entries of the parameter trees: font size of the configuration times the scale option"""
import gc
import os
import subprocess
import sys
import weakref

import pytest
from qtpy import QtWidgets

from pymodaq_gui.examples.parameter_ex import ParameterEx
from pymodaq_gui.parameter import Parameter, ParameterTree, ioxml
from pymodaq_gui.parameter import tree as tree_module

PARAMS = [{'title': 'Group', 'name': 'group', 'type': 'group', 'children': [
    {'title': 'Plain', 'name': 'plain', 'type': 'int', 'value': 1},
    {'title': 'Large', 'name': 'large', 'type': 'float', 'value': 1.5, 'scale': 1.5},
    {'title': 'Led', 'name': 'led', 'type': 'led', 'value': True, 'scale': 2},
    {'title': 'Choice', 'name': 'choice', 'type': 'list', 'limits': ['a', 'b'], 'scale': 2}]}]


@pytest.fixture(autouse=True)
def font_size(monkeypatch):
    """Set the font size of the configuration (0 at first), without touching the one of the user"""
    values = {('gui', 'style', 'tree_font_size'): 0}
    monkeypatch.setattr(tree_module, 'config', values)
    return lambda size: values.update({('gui', 'style', 'tree_font_size'): size})


def settle(qtbot, tree):
    """Wait for the new entries to be scaled and displayed"""
    qtbot.waitUntil(lambda: not tree._scaling_timer.isActive())
    for _ in range(3):
        QtWidgets.QApplication.processEvents()


def make_tree(qtbot, params):
    tree = ParameterTree()
    qtbot.addWidget(tree)
    settings = Parameter.create(name='settings', type='group', children=params)
    tree.setParameters(settings, showTop=False)
    tree.resize(500, 800)
    tree.show()
    settle(qtbot, tree)
    return tree, settings


def item_of(tree, param):
    return next(item for item in tree.listAllItems() if getattr(item, 'param', None) is param)


def point_size(tree, param):
    return item_of(tree, param).font(0).pointSizeF()


def height(tree, param):
    return tree.visualItemRect(item_of(tree, param)).height()


def test_scale_applies_to_its_entry_only(qtbot):
    tree, settings = make_tree(qtbot, PARAMS)
    system = tree.font().pointSizeF()
    group = settings.child('group')
    assert point_size(tree, group.child('plain')) == system
    assert point_size(tree, group.child('large')) == pytest.approx(1.5 * system)
    assert height(tree, group.child('large')) > height(tree, group.child('plain'))
    assert tree.itemWidget(item_of(tree, group.child('large')), 1).font().pointSizeF() == pytest.approx(1.5 * system)
    assert item_of(tree, group.child('led')).widget.width() == 40  # 20 px by default
    assert item_of(tree, group.child('choice')).widget.maximumHeight() == 40


def test_font_size_is_combined_with_the_scale(qtbot, font_size):
    font_size(18)
    tree, settings = make_tree(qtbot, PARAMS)
    assert point_size(tree, settings.child('group', 'plain')) == pytest.approx(18)
    assert point_size(tree, settings.child('group', 'large')) == pytest.approx(27)


def test_every_type_of_parameter_is_scaled(qtbot, font_size):
    tree, settings = make_tree(qtbot, ParameterEx.params)
    default = [tree.visualItemRect(item).height() for item in tree.listAllItems()]
    font_size(2 * tree.font().pointSizeF())
    tree, settings = make_tree(qtbot, ParameterEx.params)
    for item, height_before in zip(tree.listAllItems(), default, strict=True):
        if height_before > 1:  # neither hidden nor the root
            assert tree.visualItemRect(item).height() > 1.5 * height_before, item.text(0)


def test_entry_added_later(qtbot):
    tree, settings = make_tree(qtbot, PARAMS)
    large = height(tree, settings.child('group', 'large'))
    added = settings.child('group').addChild({'title': 'Added', 'name': 'added', 'type': 'int', 'value': 1, 'scale': 2})
    settle(qtbot, tree)
    assert point_size(tree, added) == pytest.approx(2 * tree.font().pointSizeF())
    assert height(tree, settings.child('group', 'large')) == large  # not scaled twice


def test_scale_is_kept_in_xml():
    settings = Parameter.create(name='settings', type='group', children=PARAMS)
    restored = Parameter.create(name='settings', type='group',
                                children=ioxml.XML_string_to_parameter(ioxml.parameter_to_xml_string(settings)))
    assert restored.child('group', 'large').opts['scale'] == 1.5
    assert 'scale' not in restored.child('group', 'plain').opts


@pytest.mark.parametrize('first', ['pymodaq_gui.parameter', 'pymodaq_gui.managers.parameter_manager'])
def test_parameter_manager_uses_the_pymodaq_tree(first):
    """Whatever is imported first: in a new process, the modules being already imported in this one"""
    code = (f'import {first}, pymodaq_gui.parameter as parameter, pymodaq_gui.managers.parameter_manager as manager; '
            f'assert manager.ParameterTree is parameter.ParameterTree')
    env = {**os.environ, 'PYTHONPATH': os.pathsep.join(path for path in sys.path if path)}
    subprocess.run([sys.executable, '-c', code], check=True, env=env, timeout=120)


def test_tree_is_freed_without_the_garbage_collector(qtbot):
    """A reference cycle leaves the deletion of the tree to the garbage collector, which crashes PySide6 at random"""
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
