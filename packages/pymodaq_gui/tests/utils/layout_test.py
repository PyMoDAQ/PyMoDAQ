"""Dock layouts are loaded from files that can be exchanged: loading one must never run code.

The payloads below are inert: the only thing they try to do is append to TRIGGERED.
"""
import json
import pickle

import pytest
from pyqtgraph.dockarea import DockArea, Dock

from pymodaq_gui.utils import layout
import warnings

from pymodaq_utils.safe_pickle import UnsafePickleError, LegacyFormatWarning

TRIGGERED = []


def _trigger():
    TRIGGERED.append(True)


class _InertPayload:
    def __reduce__(self):
        return _trigger, ()


def make_dockarea(qtbot, arrangement='right') -> DockArea:
    area = DockArea()
    qtbot.addWidget(area)
    d1 = Dock('dock1', size=(100, 100))
    d2 = Dock('dock2', size=(200, 100))
    d3 = Dock('dock3', size=(100, 50))
    area.addDock(d1, 'left')
    area.addDock(d2, arrangement, d1)
    area.addDock(d3, 'bottom', d2)
    return area


def test_unsafe_legacy_layout_is_refused_and_not_run(qtbot, tmp_path):
    TRIGGERED.clear()
    file = tmp_path / 'unsafe.dock'
    file.write_bytes(pickle.dumps(_InertPayload()))

    with pytest.raises(UnsafePickleError):
        layout.load_layout_state(make_dockarea(qtbot), file)

    assert TRIGGERED == []


def test_legacy_pickled_layout_is_still_loaded(qtbot, tmp_path):
    reference = make_dockarea(qtbot)
    file = tmp_path / 'legacy.dock'
    with open(file, 'wb') as f:
        pickle.dump(reference.saveState(), f, pickle.HIGHEST_PROTOCOL)

    other = make_dockarea(qtbot, arrangement='bottom')
    assert json.dumps(other.saveState()) != json.dumps(reference.saveState())

    layout.load_layout_state(other, file)

    assert json.dumps(other.saveState()) == json.dumps(reference.saveState())


def test_layout_round_trip(qtbot, tmp_path):
    reference = make_dockarea(qtbot)
    file = tmp_path / 'new.dock'
    layout.save_layout_state(reference, file)

    other = make_dockarea(qtbot, arrangement='bottom')
    layout.load_layout_state(other, file)

    assert json.dumps(other.saveState()) == json.dumps(reference.saveState())


def test_new_layout_files_are_plain_json(qtbot, tmp_path):
    file = tmp_path / 'new.dock'
    layout.save_layout_state(make_dockarea(qtbot), file)

    with open(file, 'rb') as f:
        content = json.load(f)

    assert 'main' in content


def test_loading_a_legacy_layout_warns_that_the_file_should_be_migrated(qtbot, tmp_path):
    file = tmp_path / 'legacy.dock'
    with open(file, 'wb') as f:
        pickle.dump(make_dockarea(qtbot).saveState(), f, pickle.HIGHEST_PROTOCOL)

    with pytest.warns(LegacyFormatWarning, match='migrate'):
        layout.load_layout_state(make_dockarea(qtbot), file)


def test_loading_a_new_layout_does_not_warn(qtbot, tmp_path):
    file = tmp_path / 'new.dock'
    layout.save_layout_state(make_dockarea(qtbot), file)

    with warnings.catch_warnings():
        warnings.simplefilter('error', LegacyFormatWarning)
        layout.load_layout_state(make_dockarea(qtbot), file)


class TestExcludedDocks:
    def test_marked_dock_is_not_saved(self, qtbot, tmp_path):
        area = make_dockarea(qtbot)
        tool = layout.exclude_dock_from_layout(Dock('tool', size=(50, 50)))
        area.addDock(tool, 'left')
        file = tmp_path / 'layout.dock'
        layout.save_layout_state(area, file)
        assert 'tool' not in file.read_text()
        assert 'dock1' in file.read_text()

    def test_layout_loads_when_a_marked_dock_is_open(self, qtbot, tmp_path):
        area = make_dockarea(qtbot)
        file = tmp_path / 'layout.dock'
        layout.save_layout_state(area, file)
        tool = layout.exclude_dock_from_layout(Dock('tool', size=(50, 50)))
        area.addDock(tool, 'left')
        layout.load_layout_state(area, file)
        assert set(area.docks) == {'dock1', 'dock2', 'dock3', 'tool'}

    def test_marked_dock_in_a_file_is_ignored(self, qtbot, tmp_path):
        area = make_dockarea(qtbot)
        tool = Dock('tool', size=(50, 50))
        area.addDock(tool, 'left')
        file = tmp_path / 'layout.dock'
        file.write_text(json.dumps(area.saveState()))  # a file that holds the dock
        layout.exclude_dock_from_layout(tool)
        layout.load_layout_state(area, file)
        assert set(area.docks) == {'dock1', 'dock2', 'dock3', 'tool'}

    def test_excluded_names_add_to_the_marked_docks(self, qtbot):
        area = make_dockarea(qtbot)
        layout.exclude_dock_from_layout(area.docks['dock1'])
        assert layout.excluded_dock_names(area, ['dock2']) == {'dock1', 'dock2'}


class TestRemoveDocksFromStateDetails:
    def test_selected_tab_stays_selected(self):
        state = {'main': ('tab', [('dock', 'tool', {}), ('dock', 'A', {}), ('dock', 'B', {})], {'index': 1}),
                 'float': []}
        new = layout.remove_docks_from_state(state, ['tool'])
        assert new['main'] == ('tab', [('dock', 'A', {}), ('dock', 'B', {})], {'index': 0})
        state['main'] = ('tab', [('dock', 'tool', {}), ('dock', 'A', {}), ('dock', 'B', {})], {'index': 2})
        assert layout.remove_docks_from_state(state, ['tool'])['main'][2] == {'index': 1}

    def test_floating_areas_are_filtered(self):
        area = {'main': ('vertical', [('dock', 'tool', {}), ('dock', 'A', {})], {'sizes': [1, 2]}), 'float': []}
        only_tool = {'main': ('dock', 'tool', {}), 'float': []}
        state = {'main': ('dock', 'B', {}), 'float': [(area, (0, 0, 10, 10)), (only_tool, (1, 1, 5, 5))]}
        new = layout.remove_docks_from_state(state, ['tool'])
        assert new['float'] == [({'main': ('vertical', [('dock', 'A', {})], {'sizes': [2]}), 'float': []},
                                 (0, 0, 10, 10))]

    def test_real_floating_dock_can_be_saved(self, qtbot, tmp_path):
        area = make_dockarea(qtbot)
        area.addTempArea()
        floating = area.tempAreas[0]
        floating.addDock(layout.exclude_dock_from_layout(Dock('tool')), 'bottom')
        file = tmp_path / 'layout.dock'
        layout.save_layout_state(area, file)  # does not raise
        assert 'tool' not in file.read_text()

    def test_file_with_only_excluded_docks_restores_nothing(self, qtbot, tmp_path):
        area = make_dockarea(qtbot)
        file = tmp_path / 'layout.dock'
        file.write_text(json.dumps({'main': ['dock', 'dock1', {}], 'float': []}))
        layout.exclude_dock_from_layout(area.docks['dock1'])
        before = area.saveState()
        layout.load_layout_state(area, file)
        assert area.saveState() == before
