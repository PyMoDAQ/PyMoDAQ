"""ExtensionWorker.stop gives the controls of the modules back before doing anything else"""
from unittest.mock import MagicMock

from qtpy import QtCore

from pymodaq_gui.managers.workflow_chart import WorkflowChart
from pymodaq_gui.utils.app_worker import ExtensionWorker
from pymodaq_gui.utils.custom_app import WorkFlowActions


def _worker_with_calls():
    worker = ExtensionWorker.__new__(ExtensionWorker)
    QtCore.QObject.__init__(worker)
    calls = []
    manager = MagicMock()
    manager.enable_modules.side_effect = lambda enable: calls.append(('enable_modules', enable))
    worker._app = MagicMock()
    worker.chart = WorkflowChart(worker)
    worker._workflow_binding = None
    worker._app.modules_manager = manager
    worker._app.settings.__getitem__.return_value = 0
    worker.saver_worker = None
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
    worker._app.settings.__getitem__.return_value = 3
    worker.stop('stopped')
    assert ('terminate_workers',) not in calls
    assert _start_is_excepted(worker)
    assert calls[-1][0] == 'status' and 'saved' in calls[-1][1]


def test_start_is_enabled_when_nothing_is_left_to_save():
    worker, calls = _worker_with_calls()
    worker.stop('stopped')
    assert ('terminate_workers',) in calls
    assert not _start_is_excepted(worker)
