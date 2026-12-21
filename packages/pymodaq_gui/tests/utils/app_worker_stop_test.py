"""ExtensionWorker.stop gives the controls of the modules back before doing anything else, and ends the saving only
once every job sent to the saver is saved"""
import threading
from unittest.mock import MagicMock

from qtpy import QtCore

from pymodaq_data.h5modules.data_saving import DataBundle
from pymodaq_gui.managers.runner_thread_manager import WorkerThreadManager
from pymodaq_gui.utils.app_worker import ExtensionWorker, SaverWorker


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


class _Settings(dict):
    """The settings of the app, keeping the number of jobs the saver has told it has done"""
    def __init__(self):
        super().__init__({(SaverWorker.worker_setting_name, 'worker_tasks'): 0})
        self.n_reports = 0

    def __setitem__(self, key, value):
        if key == (SaverWorker.worker_setting_name, 'worker_tasks'):
            self.n_reports += 1
        super().__setitem__(key, value)


def _worker_with_a_slow_saver():
    """A worker whose saver, in its own thread, saves a bundle only once the returned gate is set"""
    worker = ExtensionWorker.__new__(ExtensionWorker)
    QtCore.QObject.__init__(worker)
    worker._app = MagicMock()
    worker._app.settings = _Settings()
    worker.thread_manager = WorkerThreadManager(parent=worker)
    worker.n_tasks = {}
    worker._n_jobs_done = {}
    worker._processor_worker = None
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
