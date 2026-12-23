import json
import sys
import tempfile
from pathlib import Path

import pymodaq.dashboard as dashboard_module
from pymodaq_gui.utils import layout as layout_mod
from pymodaq_gui import qt_utils
from pymodaq.utils.config import get_set_experiment_path
from pymodaq_utils.config import GlobalConfig
from pytest import fixture, raises
from pymodaq.dashboard import create_load_dashboard
from pymodaq_gui.utils.notes_manager import VIEW_TITLE

import qt_themes
from pymodaq.utils.dashboard_mixin import DashboardMixin
from pymodaq_gui.managers.manager_base import ManagerBase

experiment_path = get_set_experiment_path()
config = GlobalConfig()


@fixture
def init_qt(qtbot):
    qt_themes.set_theme(theme=config('gui', 'style', 'theme')[0],
                        style=config('gui', 'style', 'style')[0])
    return qtbot


class ExtraManager(DashboardMixin, ManagerBase):
    entry_type = 'extra'
    entry_extension = '.extra'
    icon_name = 'select'
    quit_called = False
    folder = None

    def get_entry_folder(self, **kwargs_to_entry_folder):
        if ExtraManager.folder is None:
            ExtraManager.folder = Path(tempfile.mkdtemp())
        return ExtraManager.folder

    def _update_entry(self, entry: str):
        pass

    def save_entries(self, entry_path=None):
        entry_path.write_text('')

    def quit_fun(self):
        ExtraManager.quit_called = True
        super().quit_fun()


class TestGeneral:
    def test_import(self, init_qt, tmp_path, monkeypatch):
        qtbot = init_qt
        shared_ui, dashboard = create_load_dashboard()
        qtbot.addWidget(shared_ui.mainwindow)
        shared_ui.show()

        # the Settings, ROIs and Controls docks are not remembered by the layout files, and a layout that still
        # names them (written by an older version) loads and leaves them hidden
        file = tmp_path / 'layout.dock'
        dashboard.save_layout_state(file)
        for name in ('Settings', 'ROIs', 'Controls'):
            assert name not in file.read_text()
        file.write_text(json.dumps(dashboard.dockarea.saveState()))
        dashboard.load_layout_state(file)
        for dock in (dashboard.settings_dock, dashboard.rois_dock, dashboard.controls_dock):
            assert dock.isHidden() and dock.area is dashboard.dockarea

        # a dock shown by the user is still shown after a layout is loaded, and not put back at the bottom
        for dock in (dashboard.settings_dock, dashboard.rois_dock, dashboard.controls_dock):
            dock.setVisible(True)
        dashboard.load_layout_state(file)
        for dock in (dashboard.settings_dock, dashboard.rois_dock, dashboard.controls_dock):
            assert not dock.isHidden()
        for dock in (dashboard.settings_dock, dashboard.rois_dock, dashboard.controls_dock):
            dock.setVisible(False)

        # a triggered action sends its checked state: it is not a file, the file dialog is asked for
        asked = []
        monkeypatch.setattr(layout_mod, 'select_file', lambda **kwargs: asked.append(kwargs) or None)
        monkeypatch.chdir(tmp_path)
        dashboard.save_layout_state(False)
        dashboard.load_layout_state(False)
        assert len(asked) == 2 and not (tmp_path / 'False').exists()

        dashboard.experiment_manager.execute_entry()

        shared_ui.quit_fun()  # quits the dashboard too, as its Quit action

    def test_main_preserves_dashboard_visibility_after_loading(
        self, init_qt, monkeypatch
    ):
        qtbot = init_qt
        shared_ui, dashboard = create_load_dashboard()
        qtbot.addWidget(shared_ui.mainwindow)

        class ApplicationStub:
            @staticmethod
            def exec():
                return 0

        try:
            assert shared_ui.mainwindow.isVisible()
            shared_ui.hide()

            monkeypatch.setattr(
                sys, 'argv', ['dashboard', '--experiment', 'test']
            )
            monkeypatch.setattr(
                qt_utils, 'mkQApp', lambda _: ApplicationStub()
            )
            monkeypatch.setattr(
                dashboard_module,
                'load_dashboard_with_experiment',
                lambda **_: (dashboard, None, shared_ui),
            )

            with raises(SystemExit) as exit_info:
                dashboard_module.main()

            assert exit_info.value.code == 0
            assert not shared_ui.mainwindow.isVisible()
        finally:
            shared_ui.quit_fun()  # quits the dashboard too, as its Quit action


def test_quit_while_loading_experiment(init_qt):
    """Quitting during the (asynchronous) loading of an experiment should stop the loading and the hardware
    threads of the modules already created"""
    qtbot = init_qt
    shared_ui, dashboard = create_load_dashboard()
    qtbot.addWidget(shared_ui.mainwindow)

    dashboard.experiment_manager.execute_entry()
    loader = dashboard.experiment_manager.loader
    modules = loader._modules[:]
    assert not loader._finished  # still loading
    threads = [module.controller_and_thread.thread for module in modules]

    shared_ui.quit_fun()  # quits the dashboard too, as its Quit action

    for thread in threads:
        assert thread is None or not thread.isRunning()
    for module in modules:
        thread = module.controller_and_thread.thread
        assert thread is None or not thread.isRunning()

    qtbot.wait(500)  # pending signals should not resume the loading
    assert len(loader._modules) == len(modules)


class TestExtraManagers:
    def test_extra_manager_is_created_and_enabled_with_the_experiment(self, init_qt, monkeypatch):
        qtbot = init_qt
        monkeypatch.setattr(dashboard_module, 'get_extra_managers', lambda: {'extra': ExtraManager})
        monkeypatch.setattr(dashboard_module, 'show_toolbar_in_dashboard', lambda name: True)
        ExtraManager.quit_called = False
        shared_ui, dashboard = create_load_dashboard()
        qtbot.addWidget(shared_ui.mainwindow)
        shared_ui.show()

        manager = dashboard.extra_managers['extra']
        assert isinstance(manager, ExtraManager)
        assert manager.dashboard is dashboard
        assert not dashboard.get_menu('manager_extra').isEnabled()

        dashboard.experiment_manager.execute_entry()
        qtbot.waitUntil(lambda: dashboard.get_menu('manager_extra').isEnabled(), timeout=30000)  # async loading

        assert dashboard.get_toolbar('manager_extra').isEnabled()

        shared_ui.quit_fun()
        assert ExtraManager.quit_called

    def test_toolbar_is_not_added_when_deactivated_in_the_preferences(self, init_qt, monkeypatch):
        qtbot = init_qt
        monkeypatch.setattr(dashboard_module, 'get_extra_managers', lambda: {'extra': ExtraManager})
        monkeypatch.setattr(dashboard_module, 'show_toolbar_in_dashboard', lambda name: False)
        shared_ui, dashboard = create_load_dashboard()
        qtbot.addWidget(shared_ui.mainwindow)
        shared_ui.show()

        assert 'extra' in dashboard.extra_managers
        assert 'manager_extra' not in dashboard._toolbars  # no toolbar in the dashboard
        assert dashboard.get_menu('manager_extra') is not None  # but the menu is there

        dashboard.experiment_manager.execute_entry()
        qtbot.waitUntil(lambda: dashboard.get_menu('manager_extra').isEnabled(), timeout=30000)

        shared_ui.quit_fun()


class TestNotesDock:
    # isHidden() is used, not isVisible(): the latter also depends on the main window being shown, which is not
    # the case on every platform of the CI
    def test_notes_dock_is_not_there_by_default_and_toggled(self, init_qt):
        qtbot = init_qt
        shared_ui, dashboard = create_load_dashboard()
        qtbot.addWidget(shared_ui.mainwindow)
        shared_ui.show()
        try:
            assert not dashboard.is_action_checked('show_notes')
            assert VIEW_TITLE not in dashboard.dockarea.docks
            dashboard.get_action('show_notes').trigger()
            dock = dashboard.dockarea.docks[VIEW_TITLE]
            assert not dock.isHidden() and dock.area is dashboard.dockarea  # in the dock area, not floating
            first = dashboard.dockarea.saveState()['main'][1][0]
            assert first[1] == VIEW_TITLE or first[1][0][1] == VIEW_TITLE  # on the far left
            dashboard.get_action('show_notes').trigger()
            assert VIEW_TITLE not in dashboard.dockarea.docks
        finally:
            shared_ui.quit_fun()

    def test_the_journal_entry_is_once_in_the_tools_menu_of_the_menubar(self, init_qt):
        """The window shell (SharedUI) must not add a second entry, two of them make the shortcut ambiguous"""
        qtbot = init_qt
        shared_ui, dashboard = create_load_dashboard()
        qtbot.addWidget(shared_ui.mainwindow)
        try:
            tools = [a.menu() for a in dashboard.menubar.actions() if a.text() == 'Tools']
            assert len(tools) == 1
            entries = [a for a in tools[0].actions() if a.text() == 'Journal/Notes']
            assert len(entries) == 1
            assert entries[0].shortcut().toString() == 'Ctrl+J'
            assert entries[0] is dashboard.get_action('show_notes')
        finally:
            shared_ui.quit_fun()

    def test_layout_loads_with_and_without_the_notes_dock(self, init_qt, tmp_path):
        import json
        qtbot = init_qt
        shared_ui, dashboard = create_load_dashboard()
        qtbot.addWidget(shared_ui.mainwindow)
        shared_ui.show()
        try:
            old_layout = {'main': ('horizontal', [('dock', 'Settings', {})], {'sizes': [10]}), 'float': []}
            file = tmp_path / 'old.dock'
            file.write_text(json.dumps(old_layout))

            dashboard.load_layout_state(file)
            assert dashboard.settings.child('loaded_files', 'layout_file').value() == 'old.dock'
            assert VIEW_TITLE not in dashboard.dockarea.docks

            dashboard.get_action('show_notes').trigger()
            dashboard.load_layout_state(file)  # with the notes open: they stay open, on the far left
            dock = dashboard.dockarea.docks[VIEW_TITLE]
            assert dock.area is dashboard.dockarea and not dock.isHidden()
        finally:
            shared_ui.quit_fun()

    def test_notes_dock_is_not_saved_in_the_layout(self, init_qt, tmp_path):
        qtbot = init_qt
        shared_ui, dashboard = create_load_dashboard()
        qtbot.addWidget(shared_ui.mainwindow)
        shared_ui.show()
        try:
            dashboard.get_action('show_notes').trigger()
            file = tmp_path / 'layout.dock'
            dashboard.save_layout_state(file)
            assert VIEW_TITLE not in file.read_text()
        finally:
            shared_ui.quit_fun()

    def test_notes_panel_can_be_closed_and_detached(self, init_qt):
        from pymodaq_gui.utils.notes_manager import NotesManager
        qtbot = init_qt
        shared_ui, dashboard = create_load_dashboard()
        qtbot.addWidget(shared_ui.mainwindow)
        shared_ui.show()
        try:
            dashboard.get_action('show_notes').trigger()
            panel_widget = NotesManager().view_of(dashboard).panel_widget
            dock = dashboard.dockarea.docks[VIEW_TITLE]
            assert not dock.isHidden()

            panel_widget.attach_pb.click()  # detached: a floating window, the dock is empty and hidden
            assert panel_widget.isWindow() and not panel_widget.isHidden()
            assert dock.isHidden()

            panel_widget.attach_pb.click()  # attached again
            assert not dock.isHidden() and not panel_widget.isWindow()

            panel_widget.close_pb.click()  # the close button unchecks the Tools menu action
            assert not dashboard.is_action_checked('show_notes')
            assert VIEW_TITLE not in dashboard.dockarea.docks
        finally:
            shared_ui.quit_fun()

    def test_loading_an_experiment_does_not_leave_an_empty_notes_dock(self, init_qt):
        qtbot = init_qt
        shared_ui, dashboard = create_load_dashboard()
        qtbot.addWidget(shared_ui.mainwindow)
        shared_ui.show()
        try:
            assert VIEW_TITLE not in dashboard.dockarea.docks
            dashboard.experiment_manager.execute_entry()  # rebuilds the containers of the dock area
            assert VIEW_TITLE not in dashboard.dockarea.docks
        finally:
            shared_ui.quit_fun()
