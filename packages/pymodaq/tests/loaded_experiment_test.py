"""The loaded experiment is not always the one selected in the list of the experiment manager"""
import os
import shutil

import pytest
import qt_themes

import pymodaq.dashboard as dashboard_module
import pymodaq.utils.managers.experiment.experiment_manager as experiment_manager_module
from pymodaq.dashboard import create_load_dashboard
from pymodaq.utils.config import get_set_experiment_path
from pymodaq_gui.utils.layout import remove_docks_from_state
from pymodaq_utils.config import GlobalConfig

config = GlobalConfig()

# one name per process: test workers running in parallel share the experiment folder
LOADED = f'loaded_experiment_test_loaded_{os.getpid()}'
OTHER = f'loaded_experiment_test_other_{os.getpid()}'


@pytest.fixture
def dashboard(qtbot, tmp_path, monkeypatch):
    """A Dashboard with two more experiments, copies of the default one, and its layouts in tmp_path"""
    qt_themes.set_theme(theme=config('gui', 'style', 'theme')[0], style=config('gui', 'style', 'style')[0])
    monkeypatch.setattr(dashboard_module, 'get_set_layout_path', lambda *args, **kwargs: tmp_path)
    monkeypatch.setattr(experiment_manager_module, 'dialog', lambda **kwargs: True)  # yes, load the new one
    folder = get_set_experiment_path()
    copies = [folder / f'{name}.xml' for name in (LOADED, OTHER)]
    shared_ui, dashboard = create_load_dashboard()  # makes the default experiment if needed
    qtbot.addWidget(shared_ui.mainwindow)
    for copy in copies:
        shutil.copy(folder / 'default.xml', copy)
    dashboard.experiment_manager.update_action_list()
    yield dashboard
    shared_ui.quit_fun()
    for copy in copies:
        copy.unlink(missing_ok=True)
        dashboard.experiment_manager.remove_experiment_related_files(copy.stem)  # states, ROIs...


def load(qtbot, dashboard, name):
    manager = dashboard.experiment_manager
    with qtbot.waitSignal(manager.applied_entry, timeout=30000) as applied:
        manager.execute_entry(manager.entry_path_from_name(name))
    return applied.args[0]


def arrangement(dashboard):
    """The arrangement of the docks the layout files remember, without the sizes"""
    names = {dock.name() for dock in (dashboard.settings_dock, dashboard.rois_dock, dashboard.controls_dock)}
    state = remove_docks_from_state(dashboard.dockarea.saveState(), names)

    def shape(node):
        if node[0] == 'dock':
            return node[1]
        children = [shape(child) for child in node[1]]
        return children[0] if len(children) == 1 else (node[0], children)  # a lone child's container is no layout
    return shape(state['main'])


def move_a_dock(dashboard):
    dashboard.dockarea.moveDock(dashboard.docks_viewer[0], 'top', None)


def test_names_of_the_loaded_experiment(qtbot, dashboard):
    assert dashboard.experiment_name == dashboard.experiment_manager.entry  # nothing loaded: the selected one
    load(qtbot, dashboard, LOADED)
    dashboard.experiment_manager.entry = OTHER  # selected, not loaded
    assert dashboard.experiment_name == LOADED
    assert dashboard.experiment_file.stem == LOADED


def test_moving_a_dock_saves_nothing(qtbot, dashboard, tmp_path):
    load(qtbot, dashboard, LOADED)
    move_a_dock(dashboard)
    assert list(tmp_path.iterdir()) == []


def test_layout_saved_for_the_loaded_experiment(qtbot, dashboard, tmp_path):
    load(qtbot, dashboard, LOADED)
    dashboard.experiment_manager.entry = OTHER  # selected, not loaded
    dashboard.save_experiment_layout_state()
    assert [path.name for path in tmp_path.iterdir()] == [f'{LOADED}.dock']


def test_layout_not_saved_after_a_failed_load(qtbot, dashboard, tmp_path):
    load(qtbot, dashboard, LOADED)
    dashboard.experiment_manager.is_loaded = False  # what a failed (or running) load leaves
    dashboard.save_experiment_layout_state()
    assert list(tmp_path.iterdir()) == []


def test_layout_not_saved_after_a_failed_first_load(qtbot, dashboard, tmp_path):
    manager = dashboard.experiment_manager
    manager.load_attempted = True  # a load started and did not end: nothing was applied
    assert manager.applied_entry_name is None and not manager.is_loaded
    dashboard.save_experiment_layout_state()
    assert list(tmp_path.iterdir()) == []


def test_layout_not_saved_while_the_docks_are_removed(qtbot, dashboard, tmp_path, monkeypatch):
    load(qtbot, dashboard, LOADED)
    manager = dashboard.experiment_manager
    seen = []
    remove_actuators = dashboard.remove_actuators
    monkeypatch.setattr(dashboard, 'remove_actuators',
                        lambda *args, **kwargs: (seen.append(manager.is_loaded), remove_actuators(*args, **kwargs)))
    load(qtbot, dashboard, OTHER)
    assert seen == [False]


def test_layout_saved_before_any_load(qtbot, dashboard, tmp_path):
    assert not dashboard.experiment_manager.load_attempted
    dashboard.save_experiment_layout_state()
    assert [path.name for path in tmp_path.iterdir()] == [f'{dashboard.experiment_name}.dock']


def test_experiment_loaded_even_if_the_layouts_are_unreadable(qtbot, dashboard, monkeypatch):
    monkeypatch.setattr(dashboard_module, 'get_set_layout_path', lambda *args, **kwargs: 1 / 0)
    assert load(qtbot, dashboard, LOADED) == LOADED
    assert dashboard.experiment_manager.is_loaded


def test_saved_layout_restored_with_the_experiment(qtbot, dashboard, tmp_path):
    load(qtbot, dashboard, LOADED)
    move_a_dock(dashboard)
    dashboard.save_experiment_layout_state()
    saved = arrangement(dashboard)
    load(qtbot, dashboard, OTHER)  # no layout saved for this one
    assert not (tmp_path / f'{OTHER}.dock').exists()
    load(qtbot, dashboard, LOADED)
    assert arrangement(dashboard) == saved
    assert (tmp_path / f'{LOADED}.dock').is_file()


def test_loading_keeps_the_saved_layouts(qtbot, dashboard, tmp_path):
    layouts = [tmp_path / f'{name}.dock' for name in (LOADED, OTHER)]
    for layout in layouts:
        layout.write_text('saved before')  # not a valid layout: loading it is reported, not fatal
    load(qtbot, dashboard, LOADED)
    load(qtbot, dashboard, OTHER)
    assert [layout.read_text() for layout in layouts] == ['saved before'] * 2


def test_selection_changed_while_loading(qtbot, dashboard):
    manager = dashboard.experiment_manager
    with qtbot.waitSignal(manager.applied_entry, timeout=30000) as applied:
        manager.execute_entry(manager.entry_path_from_name(LOADED))
        manager.entry = OTHER
    assert applied.args == [LOADED]
    assert manager.applied_entry_name == LOADED
    assert dashboard.title == LOADED


def test_extension_opened_with_another_experiment_selected(qtbot, dashboard):
    load(qtbot, dashboard, LOADED)
    dashboard.experiment_manager.entry = OTHER
    names = []
    dashboard.roi_manager.do_things_after_experiment_set = lambda name, *args: names.append(name)
    dashboard.roi_manager.apply_current_experiment()
    assert names == [LOADED]
