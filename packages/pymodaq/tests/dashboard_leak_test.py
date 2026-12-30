"""A closed Dashboard leaves nothing behind

On PySide6, a lambda capturing self and connected to a signal of an object that self owns makes a cycle the garbage
collector can't see: the docks and the modules' UIs, with all their menus, stayed in memory after each Dashboard.
"""
import gc
import weakref

import pytest
import qt_themes
from qtpy import QtCore, QtWidgets

import pymodaq.utils.managers.experiment.experiment_manager as experiment_manager_module
from pymodaq.dashboard import create_load_dashboard
from pymodaq.extensions import ExtensionEnum
from pymodaq_utils.config import GlobalConfig

config = GlobalConfig()


@pytest.mark.parametrize('extension', [None, ExtensionEnum.SCANNER, ExtensionEnum.DATAMIXER, ExtensionEnum.SEQUENCER])
def test_a_closed_dashboard_leaves_no_widget(qtbot, monkeypatch, extension):
    monkeypatch.setattr(experiment_manager_module, 'dialog', lambda **kwargs: True)
    qt_themes.set_theme(theme=config('gui', 'style', 'theme')[0], style=config('gui', 'style', 'style')[0])
    widgets_before = len(QtWidgets.QApplication.allWidgets())
    shared_ui, dashboard = create_load_dashboard()
    manager = dashboard.experiment_manager
    with qtbot.waitSignal(manager.applied_entry, timeout=30000):
        manager.execute_entry(manager.entry_path_from_name('default'))
    assert dashboard.actuators_modules and dashboard.detector_modules
    if extension is not None:
        dashboard.extension_manager.load_extension(extension)  # its window is only closed, by the Dashboard
    gone = weakref.ref(dashboard)

    shared_ui.quit_fun()
    shared_ui.mainwindow.close()
    shared_ui.mainwindow.deleteLater()  # as qtbot would, at the end of the test
    del manager, dashboard, shared_ui
    qtbot.wait(1500)  # ManagerBase.close_subentries_display keeps the manager 1 s after a loading (a timer)
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    gc.collect()

    assert gone() is None
    assert len(QtWidgets.QApplication.allWidgets()) < widgets_before + 50  # 285 with the lambdas, 4000 with an extension
