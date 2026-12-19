"""ExtensionWorker moves its workflow chart; bound by the app, the app's workflow actions follow it"""
from types import SimpleNamespace

import pytest
from qtpy import QtWidgets

from pymodaq_gui.managers.action_manager import ActionManager
from pymodaq_gui.managers.workflow_chart import WorkflowStates
from pymodaq_gui.utils.app_worker import ExtensionWorker
from pymodaq_gui.utils.custom_app import CustomApp

IDLE, RUNNING, PAUSED, STOPPING = (WorkflowStates.IDLE, WorkflowStates.RUNNING, WorkflowStates.PAUSED,
                                   WorkflowStates.STOPPING)


class App(ActionManager):
    """The part of a CustomApp the binding uses: its actions"""
    bind_workflow_actions = CustomApp.bind_workflow_actions
    _show_workflow_status = CustomApp._show_workflow_status  # no status bar here: nothing shown

    def __init__(self):
        super().__init__(toolbar=QtWidgets.QToolBar(), menu=QtWidgets.QMenu())
        self.workflow_chart = self.workflow_binding = None
        self.initializations = {}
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
        self.chart.start()
        self.calls.append('start')

    def stop(self, msg=None):
        self._running = False
        self.chart.stop()
        self.calls.append(('stop', msg))

    def _pause(self, do_pause=True):
        self.calls.append(('pause', do_pause))

    def _update_status(self, msg):
        pass

    def done(self):
        self.chart.finish()


@pytest.fixture
def bound(qtbot):
    app = App()
    qtbot.addWidget(app.toolbar)
    worker = Worker(app)
    ready = []
    binding = app.bind_workflow_actions(worker, start_guards=lambda: bool(ready), on_stop=lambda: worker.stop('by the user'))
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
    worker.chart.start()
    wait(qtbot, worker, RUNNING)
    worker.chart.machine.stop()


def test_the_app_shares_the_worker_chart_and_the_worker_knows_it_is_bound(qtbot, bound):
    app, worker, binding, _ = bound
    assert app.workflow_chart is worker.chart and worker.workflow_binding is binding


class FailingStartWorker(ExtensionWorker):
    """Its saving cannot start (the h5 file cannot be opened, say)"""

    def _init_saver_worker_and_start_it(self):
        raise OSError('the file cannot be opened')

    def _update_status(self, msg):
        pass


def test_a_failed_start_goes_back_to_idle(qtbot):
    app = App()
    qtbot.addWidget(app.toolbar)
    worker = FailingStartWorker(app)
    app.bind_workflow_actions(worker)
    wait(qtbot, worker, IDLE)
    worker.start()  # logged, not raised: start runs in a slot, where PyQt aborts on an exception
    assert not worker.busy
    qtbot.wait(50)  # start then finished applied
    assert worker.chart.state == IDLE and app.is_action_enabled('start')
    worker.chart.machine.stop()


def test_start_is_disabled_on_the_line_that_starts_the_worker(qtbot):
    app = App()
    qtbot.addWidget(app.toolbar)
    worker = ExtensionWorker(app)
    worker._init_saver_worker_and_start_it = lambda: None
    worker._start = lambda: None
    app.bind_workflow_actions(worker)
    wait(qtbot, worker, IDLE)
    worker.start()
    assert worker.busy and not app.is_action_enabled('start')  # before the chart has moved
    worker.chart.machine.stop()


def test_a_failed_start_undoes_its_setup_and_tells_it(qtbot):
    from pymodaq_gui.utils.app_worker import SaverWorker
    app = App()
    qtbot.addWidget(app.toolbar)
    closed, exited, failures = [], [], []
    app.h5_manager = SimpleNamespace(close_file=lambda: closed.append(True), update_file_status_led=lambda: None)
    worker = ExtensionWorker(app)
    worker._init_saver_worker_and_start_it = lambda: None  # the saver started...
    worker._start = lambda: (_ for _ in ()).throw(RuntimeError('no initial position'))  # ...then the run's setup fails
    worker.thread_manager.exit_worker_thread = lambda name, **kwargs: exited.append(name)
    worker.start_failed.connect(failures.append)
    app.bind_workflow_actions(worker)
    wait(qtbot, worker, IDLE)
    worker.start()
    assert SaverWorker.name in exited and closed == [True]  # no saver thread nor file left behind
    assert failures == ['no initial position'] and not worker.busy
    wait(qtbot, worker, IDLE)
    worker.chart.machine.stop()


@pytest.mark.parametrize('end_raises', [False, True])
def test_a_failed_start_ends_the_saving_it_announced(qtbot, end_raises):
    app = App()
    qtbot.addWidget(app.toolbar)
    ended, failures = [], []

    def notify_saving_end(snapshot_path, saving_id):
        ended.append((snapshot_path, saving_id))
        if end_raises:
            raise OSError('listener failed')

    app.h5_manager = SimpleNamespace(close_file=lambda: None, update_file_status_led=lambda: None)
    app.notify_saving_end = notify_saving_end
    worker = ExtensionWorker(app)
    worker._current_saving_id = lambda: 'scan-1'  # announced by the app before it starts the worker (DAQScan)
    worker._init_saver_worker_and_start_it = lambda: None
    worker._start = lambda: (_ for _ in ()).throw(RuntimeError('no initial position'))
    worker.thread_manager.exit_worker_thread = lambda name, **kwargs: None
    worker.start_failed.connect(failures.append)
    app.bind_workflow_actions(worker)
    wait(qtbot, worker, IDLE)
    worker.start()
    assert ended == [(None, 'scan-1')]  # no snapshot: nothing was acquired
    assert failures == ['no initial position'] and not worker.busy  # an error while ending it does not escape
    wait(qtbot, worker, IDLE)
    worker.chart.machine.stop()


def test_a_run_started_when_the_previous_one_goes_idle_stays_busy(qtbot):
    """The chart is IDLE on the line that finishes it: a listener may start the next run right then"""
    app = App()
    qtbot.addWidget(app.toolbar)
    worker = ExtensionWorker(app)
    worker._init_saver_worker_and_start_it = lambda: None
    worker._start = lambda: None
    worker.saver_worker = SimpleNamespace(n_jobs_done_signal=SimpleNamespace(disconnect=lambda slot: None))
    worker.thread_manager.exit_worker_thread = lambda name, **kwargs: None
    worker._current_saving_id = lambda: None
    worker._take_snapshot = lambda saving_id: None
    app.h5_manager = SimpleNamespace(close_file=lambda: None, update_file_status_led=lambda: None)
    app.settings = {}
    app.bind_workflow_actions(worker)
    wait(qtbot, worker, IDLE)
    worker.start()
    wait(qtbot, worker, RUNNING)
    restarted = []
    worker.chart.state_changed.connect(lambda state: (restarted.append(True), worker.start())
                                       if state == IDLE and not restarted else None)
    worker.terminate_workers()
    assert restarted and worker.busy and worker.chart.state == RUNNING
    worker.chart.machine.stop()


def test_the_run_ends_even_if_the_end_of_its_saving_raises(qtbot):
    app = App()
    qtbot.addWidget(app.toolbar)
    worker = ExtensionWorker(app)
    worker._init_saver_worker_and_start_it = lambda: None
    worker._start = lambda: None
    worker.saver_worker = SimpleNamespace(n_jobs_done_signal=SimpleNamespace(disconnect=lambda slot: None))
    worker.thread_manager.exit_worker_thread = lambda name, **kwargs: None
    worker._current_saving_id = lambda: 'scan-1'
    worker._take_snapshot = lambda saving_id: None
    ended, terminated = [], []
    app.notify_saving_end = lambda snapshot_path, saving_id: ended.append(saving_id)
    app.h5_manager = SimpleNamespace(close_file=lambda: (_ for _ in ()).throw(OSError('disk full')))
    app.settings = {}
    worker.workers_terminated.connect(lambda: terminated.append(worker.saving_error))
    app.bind_workflow_actions(worker)
    wait(qtbot, worker, IDLE)
    worker.start()
    wait(qtbot, worker, RUNNING)
    worker.terminate_workers()  # not raised: it runs in a slot, where PyQt aborts the application on an exception
    assert terminated == ['disk full']  # the app is told, in _on_workers_terminated (DAQScan ends its batch)
    assert ended == ['scan-1']  # the saving is over all the same: no listener waits for it forever
    assert not worker.busy  # a later scan can start
    wait(qtbot, worker, IDLE)
    worker.start()
    assert worker.saving_error == ''  # a new run
    worker.chart.machine.stop()


def test_the_file_is_closed_even_if_the_picture_fails(qtbot):
    app = App()
    qtbot.addWidget(app.toolbar)
    worker = ExtensionWorker(app)
    worker._init_saver_worker_and_start_it = lambda: None
    worker._start = lambda: None
    worker.saver_worker = SimpleNamespace(n_jobs_done_signal=SimpleNamespace(disconnect=lambda slot: None))
    worker.thread_manager.exit_worker_thread = lambda name, **kwargs: None
    worker._current_saving_id = lambda: 'scan-1'
    worker._take_snapshot = lambda saving_id: (_ for _ in ()).throw(OSError('no picture'))
    closed, ended = [], []
    app.notify_saving_end = lambda snapshot_path, saving_id: ended.append((snapshot_path, saving_id))
    app.h5_manager = SimpleNamespace(close_file=lambda: closed.append(True), update_file_status_led=lambda: None)
    app.settings = {}
    app.bind_workflow_actions(worker)
    wait(qtbot, worker, IDLE)
    worker.start()
    wait(qtbot, worker, RUNNING)
    worker.terminate_workers()
    assert closed == [True] and ended == [(None, 'scan-1')] and worker.saving_error == 'no picture'
    assert not worker.busy
    worker.chart.machine.stop()


def test_a_second_start_while_a_run_is_on_does_nothing(qtbot):
    """Also from a listener of the chart, where the chart has not moved yet"""
    app = App()
    qtbot.addWidget(app.toolbar)
    worker = ExtensionWorker(app)
    setups = []
    worker._init_saver_worker_and_start_it = lambda: setups.append(True)
    worker._start = lambda: None
    app.bind_workflow_actions(worker)
    wait(qtbot, worker, IDLE)
    worker.start()
    worker.start()
    assert setups == [True] and worker.busy
    worker.chart.machine.stop()
