"""ExtensionWorker.stop gives the controls of the modules back before doing anything else, and ends the saving only
once every job sent to the saver is saved"""
import threading
from unittest.mock import MagicMock

from qtpy import QtCore

from pymodaq_data.h5modules.data_saving import DataBundle
from pymodaq_gui.managers.runner_thread_manager import DataForProcessor, ThreadWorker, WorkerThreadManager
from pymodaq_gui.utils.app_worker import ExtensionWorker, ProcessorWorker, SaverWorker
from pymodaq_gui.utils.custom_app import WorkFlowActions


def _worker_with_calls():
    worker = ExtensionWorker.__new__(ExtensionWorker)
    QtCore.QObject.__init__(worker)
    calls = []
    manager = MagicMock()
    manager.enable_modules.side_effect = lambda enable: calls.append(('enable_modules', enable))
    worker._app = MagicMock()
    worker._app.modules_manager = manager
    worker._app.settings.__getitem__.return_value = 0
    worker.saver_worker = None
    worker.thread_manager = WorkerThreadManager(parent=worker)
    worker._n_jobs_done = {}
    worker._stop = lambda msg=None: calls.append(('_stop', msg))
    worker.terminate_workers = lambda: calls.append(('terminate_workers',))
    worker._update_status = lambda msg: calls.append(('status', msg))
    return worker, calls


def test_stop_unlocks_the_modules_first():
    worker, calls = _worker_with_calls()
    worker.stop('stopped')
    assert calls[0] == ('enable_modules', True)
    assert ('_stop', 'stopped') in calls
    assert [c for c in calls if c[0] == 'enable_modules'] == [('enable_modules', True)]


def _start_is_excepted(worker):
    kwargs = worker._app.enable_workflow_actions.call_args.kwargs
    return WorkFlowActions.START in kwargs.get('excepted', ())


def test_start_stays_disabled_while_the_data_are_being_saved():
    worker, calls = _worker_with_calls()
    worker.thread_manager.n_jobs[SaverWorker.name] = 3  # sent to the saver, none told saved
    worker.stop('stopped')
    assert ('terminate_workers',) not in calls
    assert _start_is_excepted(worker)
    assert calls[-1][0] == 'status' and 'saved' in calls[-1][1]


def test_start_is_enabled_when_nothing_is_left_to_save():
    worker, calls = _worker_with_calls()
    worker.stop('stopped')
    assert ('terminate_workers',) in calls
    assert not _start_is_excepted(worker)


class _Settings(dict):
    """The settings of the app, keeping how many times the saver (n_reports) and the processor have reported"""
    def __init__(self):
        super().__init__({(SaverWorker.worker_setting_name, 'worker_tasks'): 0})
        self.n_reports = 0
        self.n_processor_reports = 0

    def __setitem__(self, key, value):
        if key == (SaverWorker.worker_setting_name, 'worker_tasks'):
            self.n_reports += 1
        elif key == (ProcessorWorker.worker_setting_name, 'worker_tasks'):
            self.n_processor_reports += 1
        super().__setitem__(key, value)


class _Processor(ProcessorWorker):
    """A processor that processes at once, with no file to read; *processed* is set once it has done a job"""
    def __init__(self, h5saver, parent=None):
        ThreadWorker.__init__(self, parent)
        self.processed = threading.Event()
        self.data_to_process_signal.connect(self.do_process_data, QtCore.Qt.ConnectionType.QueuedConnection)

    @QtCore.Slot(object)  # a Qt slot: run in the thread of the processor whatever the binding
    def do_process_data(self, info):
        super().do_process_data(info)
        self.processed.set()


def _worker_with_a_slow_saver(with_a_processor: bool = False):
    """A worker whose saver, in its own thread, saves a bundle only once the returned gate is set"""
    worker = ExtensionWorker.__new__(ExtensionWorker)
    QtCore.QObject.__init__(worker)
    worker._app = MagicMock()
    worker._app.settings = _Settings()
    worker.thread_manager = WorkerThreadManager(parent=worker)
    worker.n_tasks = {}
    worker._n_jobs_done = {}
    worker._processor_worker = None
    worker._processor_worker_class = _Processor
    worker.has_data_processor = with_a_processor
    worker._stop = lambda msg=None: None
    worker._update_status = lambda msg: None
    terminated = []
    worker.terminate_workers = lambda: terminated.append(len(saved))
    gate = threading.Event()
    saved = []

    def save(bundle):
        assert gate.wait(5)
        saved.append(bundle)
    worker._app.module_and_data_saver.add_data_bundle.side_effect = save
    worker._init_saver_worker_and_start_it()
    if with_a_processor:
        worker._init_processor_worker_and_start_it()
    return worker, gate, saved, terminated


def _send(worker):
    """As an extension sends a bundle to save: the signal, then the count of the jobs"""
    worker.saver_worker.data_to_save_signal.emit(DataBundle(dte=None))
    worker.thread_manager.n_jobs[SaverWorker.name] += 1


def test_stop_waits_for_the_bundle_sent_just_before(qtbot):
    """The last point of a scan is sent just before the stop, while the saver has told it has saved all the others:
    the saving must not end before it is saved (it was lost, its data left at NaN in the file)"""
    worker, gate, saved, terminated = _worker_with_a_slow_saver()
    try:
        gate.set()
        _send(worker)
        qtbot.waitUntil(lambda: worker._app.settings.n_reports == 1, timeout=5000)  # it told it saved it
        gate.clear()

        _send(worker)
        worker.stop('done')

        assert terminated == []  # the second bundle is not saved yet
        gate.set()
        qtbot.waitUntil(lambda: bool(terminated), timeout=5000)
        assert terminated == [2]  # ended once both bundles are saved, and only once
    finally:
        gate.set()
        worker.thread_manager.exit_worker_threads(delete_worker=True)


def test_stop_ends_the_saving_at_once_when_everything_is_saved(qtbot):
    worker, gate, saved, terminated = _worker_with_a_slow_saver()
    try:
        gate.set()
        _send(worker)
        qtbot.waitUntil(lambda: worker._app.settings.n_reports == 1, timeout=5000)  # it told it saved it

        worker.stop('done')

        assert terminated == [1]
    finally:
        worker.thread_manager.exit_worker_threads(delete_worker=True)


def test_a_processor_done_first_does_not_end_the_saving(qtbot):
    """The processor reports its last job while the saver still has one: the saving goes on until it is saved"""
    worker, gate, saved, terminated = _worker_with_a_slow_saver(with_a_processor=True)
    try:
        gate.set()
        _send(worker)
        qtbot.waitUntil(lambda: worker._app.settings.n_reports == 1, timeout=5000)
        gate.clear()

        _send(worker)
        worker.processor_worker.data_to_process_signal.emit(DataForProcessor(node_path="/"))
        worker.thread_manager.n_jobs[_Processor.name] += 1
        assert worker.processor_worker.processed.wait(5)  # done, its report not yet received (no event processed)
        worker.stop('done')
        qtbot.waitUntil(lambda: worker._app.settings.n_processor_reports == 1, timeout=5000)

        assert terminated == []  # the second bundle is not saved yet
        gate.set()
        qtbot.waitUntil(lambda: bool(terminated), timeout=5000)
        assert terminated == [2]
    finally:
        gate.set()
        worker.thread_manager.exit_worker_threads(delete_worker=True)


def test_start_stays_disabled_until_the_data_are_saved(qtbot):
    """No new run can start (and reuse the saver) while the bundle sent just before the stop is being saved"""
    worker, gate, saved, terminated = _worker_with_a_slow_saver()
    del worker.terminate_workers  # the real one: it closes the file and enables Start
    app = worker._app
    try:
        _send(worker)
        worker.stop('done')

        assert WorkFlowActions.START in app.enable_workflow_actions.call_args.kwargs['excepted']
        app.set_action_enabled.assert_not_called()
        app.h5_manager.close_file.assert_not_called()
        gate.set()
        qtbot.waitUntil(lambda: app.set_action_enabled.called, timeout=5000)
        app.set_action_enabled.assert_called_once_with(WorkFlowActions.START, True)
        assert len(saved) == 1
        app.h5_manager.close_file.assert_called_once()
    finally:
        gate.set()
        worker.thread_manager.exit_worker_threads(delete_worker=True)
