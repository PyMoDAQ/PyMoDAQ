"""ExtensionWorker moves its workflow chart; bound, the app's workflow actions follow it"""
from types import SimpleNamespace

import pytest
from qtpy import QtWidgets

from pymodaq_gui.managers.action_manager import ActionManager
from pymodaq_gui.managers.workflow_chart import WorkflowStates
from pymodaq_gui.utils.app_worker import ExtensionWorker

IDLE, RUNNING, PAUSED, STOPPING = (WorkflowStates.IDLE, WorkflowStates.RUNNING, WorkflowStates.PAUSED,
                                   WorkflowStates.STOPPING)


class App(ActionManager):
    def __init__(self):
        super().__init__(toolbar=QtWidgets.QToolBar(), menu=QtWidgets.QMenu())
        for name in ('start', 'stop', 'log'):
            self.add_action(name, name.title())
        self.add_action('pause', 'Pause', checkable=True)
        self.enable_workflow_actions = lambda *args, **kwargs: pytest.fail('a bound worker leaves the actions be')


class Worker(ExtensionWorker):
    """Its saving is faked: stop() leaves it pending until done() terminates it"""

    def __init__(self, app):
        super().__init__(app)
        self.calls = []

    def start(self):  # the saver threads are not started here
        self._running = True
        self.chart.start.emit()
        self.calls.append('start')

    def stop(self, msg=None):
        self._running = False
        self.chart.stop.emit()
        self.calls.append(('stop', msg))

    def _pause(self, do_pause=True):
        self.calls.append(('pause', do_pause))

    def _update_status(self, msg):
        pass

    def done(self):
        self.chart.finished.emit()


@pytest.fixture
def bound(qtbot):
    app = App()
    qtbot.addWidget(app.toolbar)
    worker = Worker(app)
    ready = []
    binding = worker.bind_workflow_actions(start_guards=lambda: bool(ready), on_stop=lambda: worker.stop('by the user'))
    qtbot.waitUntil(lambda: worker.chart.state == IDLE, timeout=2000)
    yield app, worker, binding, ready
    worker.chart.machine.stop()


def wait(qtbot, worker, state):
    qtbot.waitUntil(lambda: worker.chart.state == state, timeout=2000)


def test_start_waits_for_its_guards(qtbot, bound):
    app, _, binding, ready = bound
    assert not app.is_action_enabled('start')
    ready.append(True)
    binding.resync()
    assert app.is_action_enabled('start') and app.is_action_enabled('log')


def test_the_actions_drive_the_worker_and_follow_its_chart(qtbot, bound):
    app, worker, binding, ready = bound
    ready.append(True)
    binding.resync()
    app.get_action('start').trigger()
    wait(qtbot, worker, RUNNING)
    assert not app.is_action_enabled('log')
    app.get_action('pause').trigger()
    wait(qtbot, worker, PAUSED)
    app.get_action('pause').trigger()
    wait(qtbot, worker, RUNNING)
    app.get_action('stop').trigger()
    wait(qtbot, worker, STOPPING)
    assert not app.is_action_enabled('start')  # the data are still being saved
    worker.done()
    wait(qtbot, worker, IDLE)
    assert app.is_action_enabled('start')
    assert worker.calls == ['start', ('pause', True), ('pause', False), ('stop', 'by the user')]


def test_an_unbound_worker_still_moves_its_chart(qtbot):
    worker = ExtensionWorker(SimpleNamespace(has_action=lambda name: False))
    wait(qtbot, worker, IDLE)
    worker.chart.start.emit()
    wait(qtbot, worker, RUNNING)
    worker.chart.machine.stop()
