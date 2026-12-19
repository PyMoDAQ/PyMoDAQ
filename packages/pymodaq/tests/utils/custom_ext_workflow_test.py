"""CustomExt.bind_workflow_actions: Start waits for an applied experiment, the actions follow the worker"""
from types import SimpleNamespace

import pytest
from qtpy import QtCore, QtWidgets

from pymodaq_gui.managers.action_manager import ActionManager
from pymodaq_gui.managers.workflow_chart import WorkflowStates
from pymodaq_gui.utils.app_worker import ExtensionWorker

from pymodaq.utils.custom_ext import CustomExt


class ExperimentManager(QtCore.QObject):
    applied_entry = QtCore.Signal(str)
    entry_applied_changed = QtCore.Signal(bool)

    def __init__(self):
        super().__init__()
        self.entry_applied = False

    def apply(self):
        self.entry_applied = True
        self.applied_entry.emit('experiment')
        self.entry_applied_changed.emit(True)

    def fail_to_apply(self):
        """As ManagerBase when an execution fails: no applied_entry, entry_applied is False"""
        self.entry_applied = False
        self.entry_applied_changed.emit(False)


class Extension(CustomExt):
    """A CustomExt built only as far as the binding needs: its actions and its experiment manager"""

    def __init__(self):
        QtCore.QObject.__init__(self)
        ActionManager.__init__(self, toolbar=QtWidgets.QToolBar(), menu=QtWidgets.QMenu())
        self.workflow_chart = self.workflow_binding = None
        self.initializations = {}
        for name in ('start', 'stop', 'log'):
            self.add_action(name, name.title())
        self.add_action('pause', 'Pause', checkable=True)
        self.dashboard = SimpleNamespace(experiment_manager=ExperimentManager())


@pytest.fixture
def extension(qtbot):
    extension = Extension()
    qtbot.addWidget(extension.toolbar)
    worker = ExtensionWorker(extension)
    yield extension, worker
    worker.chart.machine.stop()


def idle(qtbot, worker):
    qtbot.waitUntil(lambda: worker.chart.state == WorkflowStates.IDLE, timeout=2000)


def test_start_waits_for_an_applied_experiment(qtbot, extension):
    extension, worker = extension
    extension.bind_workflow_actions(worker)
    idle(qtbot, worker)
    assert not extension.is_action_enabled('start')
    extension.experiment_manager.apply()
    assert extension.is_action_enabled('start')


def test_an_experiment_already_applied_enables_start(qtbot, extension):
    extension, worker = extension
    extension.experiment_manager.entry_applied = True
    extension.bind_workflow_actions(worker)
    idle(qtbot, worker)
    assert extension.is_action_enabled('start')


def test_without_needs_experiment_only_the_other_guards_count(qtbot, extension):
    extension, worker = extension
    ready = []
    extension.bind_workflow_actions(worker, needs_experiment=False, start_guards=lambda: bool(ready))
    idle(qtbot, worker)
    assert not extension.is_action_enabled('start')
    ready.append(True)
    extension.workflow_binding.resync()
    assert extension.is_action_enabled('start')


def test_a_failed_re_apply_disables_start(qtbot, extension):
    extension, worker = extension
    extension.bind_workflow_actions(worker)
    idle(qtbot, worker)
    extension.experiment_manager.apply()
    assert extension.is_action_enabled('start')
    extension.experiment_manager.fail_to_apply()
    assert not extension.is_action_enabled('start')
