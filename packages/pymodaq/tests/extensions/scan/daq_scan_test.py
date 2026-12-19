# -*- coding: utf-8 -*-
"""Tests for pymodaq.extensions.scan.daq_scan"""
from unittest.mock import MagicMock, Mock

import numpy as np
from dataclasses import dataclass
import pytest
from qtpy import QtCore

from pymodaq_data.data import Axis, DataRaw, DataToExport
from pymodaq_gui.parameter import Parameter

from pymodaq.extensions.scan.daq_scan import DAQScan, DAQScanAcquisition
from pymodaq.utils.managers.modules import ModulesManager
from pymodaq_utils.utils import ThreadCommand


@pytest.fixture
def scan_settings():
    return Parameter.create(name='settings', type='group', children=DAQScan.params)


@pytest.fixture
def scan_acquisition(qtbot, scan_settings, monkeypatch):
    scanner = Mock()
    scanner.get_scan_shape.return_value = []
    modules_manager = ModulesManager()
    status_manager = Mock()
    status_manager.set_permanent_status.return_value = None

    class DAQScan(QtCore.QObject):
        status_sig = QtCore.Signal(ThreadCommand)


        def __init__(self, settings: Parameter,
                     scanner: Mock,
                     modules_manager: ModulesManager,
                     module_and_data_saver: Mock = None):
            super().__init__()
            self.settings = settings
            self.scanner = scanner
            self.modules_manager = modules_manager
            self.module_and_data_saver = module_and_data_saver
            self.status_manager = status_manager
            self.has_action = Mock(return_value=False)

        def set_action_checked(self, action: str, status: bool):
            pass

        def set_action_enabled(self, action: str, enabled: bool = True):
            pass

        def enable_workflow_actions(self, *args, **kwargs):
            pass

        def current_saving_id(self):
            return None

    def terminate_workers(obj):
        return



    scan = DAQScan(scan_settings, scanner, modules_manager)
    monkeypatch.setattr(DAQScanAcquisition, "terminate_workers", terminate_workers)

    return DAQScanAcquisition(daq_scan=scan)


class TestMoveFailed:
    def test_stops_scan_when_a_move_fails(self, qtbot, scan_acquisition):
        scan_acquisition._running = True
        scan_acquisition.init_things()
        scan_acquisition.scan_step_failed_signal.disconnect(scan_acquisition._on_scan_step_failed)

        scan_acquisition.modules_manager.move_failed_signal.emit('X_axis', 'the board refused the position')

        assert not scan_acquisition.is_running

    def test_stops_scan_when_the_move_to_initial_positions_fails(self, qtbot, scan_acquisition, monkeypatch):
        scan_acquisition._running = True
        monkeypatch.setattr(scan_acquisition, 'set_ini_positions', lambda: None)
        scan_acquisition._start()

        scan_acquisition.modules_manager.move_failed_signal.emit('X_axis', 'the board refused the position')

        assert not scan_acquisition.is_running

    def test_a_failed_move_ends_the_batch(self, qtbot, scan_acquisition):
        scan_acquisition._running = True
        scan_acquisition.app.batch_started = True
        scan_acquisition.init_things()
        scan_acquisition.scan_step_failed_signal.disconnect(scan_acquisition._on_scan_step_failed)

        scan_acquisition.modules_manager.move_failed_signal.emit('X_axis', 'the board refused the position')

        assert not scan_acquisition.app.batch_started

    def test_a_step_failure_ends_the_batch(self, qtbot, scan_acquisition):
        scan_acquisition._running = True
        scan_acquisition.app.batch_started = True
        scan_acquisition._on_scan_step_failed(Exception('the detector did not answer'))

        assert not scan_acquisition.app.batch_started and not scan_acquisition.is_running


@pytest.mark.skip
class TestTimeout:
    def test_stops_scan_when_stop_on_timeout_enabled(self, qtbot, scan_acquisition, scan_settings):
        scan_settings.child('scan_options', 'stop_on_timeout').setValue(True)
        scan_acquisition._running = True
        scan_acquisition.init_things()
        scan_acquisition.scan_step_failed_signal.disconnect(scan_acquisition._on_scan_step_failed)

        with qtbot.waitSignal(scan_acquisition._app.status_sig, timeout=500):
            scan_acquisition.timeout(['Det1'])

        assert scan_acquisition.timeout_scan_flag
        assert not scan_acquisition.is_running

    def test_does_not_stop_scan_when_stop_on_timeout_disabled(self, qtbot, scan_acquisition,
                                                                scan_settings):
        scan_settings.child('scan_options', 'stop_on_timeout').setValue(False)
        scan_acquisition._running = True
        scan_acquisition.init_things()
        scan_acquisition.scan_step_failed_signal.disconnect(scan_acquisition._on_scan_step_failed)

        with qtbot.waitSignal(scan_acquisition._app.status_sig, timeout=500):
            scan_acquisition.timeout(['Det1'])

        assert scan_acquisition.timeout_scan_flag
        assert scan_acquisition.is_running

    def test_message_includes_missing_modules(self, qtbot, scan_acquisition):
        messages = []
        scan_acquisition.init_things()
        def append_msg(msg: str):
            messages.append(msg)

        scan_acquisition._app.status_sig.connect(append_msg)

        with qtbot.waitSignal(scan_acquisition._app.status_sig, timeout=500):
            scan_acquisition.timeout(['Det1', 'X_axis'])

        timeout_cmds = [cmd for cmd in messages if cmd.command == 'Timeout']
        assert len(timeout_cmds) == 1
        assert 'Det1' in timeout_cmds[0].attribute
        assert 'X_axis' in timeout_cmds[0].attribute

    def test_message_without_missing_modules(self, qtbot, scan_acquisition):
        messages = []
        scan_acquisition.init_things()
        def append_msg(msg: str):
            messages.append(msg)

        scan_acquisition._app.status_sig.connect(append_msg)

        with qtbot.waitSignal(scan_acquisition._app.status_sig, timeout=500):
            scan_acquisition.timeout()

        timeout_cmds = [cmd for cmd in messages if cmd.command == 'Timeout']
        assert len(timeout_cmds) == 1
        assert timeout_cmds[0].attribute == 'Timeout during acquisition'


class TestNaverage:
    def test_naverage_is_read_when_the_scan_starts(self, scan_acquisition, scan_settings):
        """The number of averages set after the creation of the acquisition must be used by the scan"""
        scan_settings.child('scan_options', 'scan_average').setValue(3)

        scan_acquisition.init_things()

        assert scan_acquisition.Naverage == 3

    def test_indexes_and_nav_axes_include_the_average(self, scan_acquisition, scan_settings):
        scan_settings.child('scan_options', 'scan_average').setValue(3)
        for name in ('plot_0d', 'plot_1d'):
            scan_settings.child('plot_options', name).setValue(dict(all_items=[], selected=[]))
        scan_acquisition.init_things()
        scan_acquisition.saver_worker = Mock()
        scan_acquisition.thread_manager = Mock()
        scan_acquisition.thread_manager.n_jobs = {'SaverWorker': 0}
        scan_acquisition._on_scan_step_done = Mock()

        scanner = scan_acquisition.scanner
        scanner.get_indexes_from_scan_index.return_value = (0,)
        scanner.get_nav_axes.return_value = [Axis('x', 'm', data=np.arange(4.), index=0)]
        scanner.scanner.do_process_data = False

        scan_acquisition._ind_average = 1
        scan_acquisition._ind_scan = 0
        dte = DataToExport('dte', data=[DataRaw('det', data=[np.zeros((1,))], origin='Det0D')])

        scan_acquisition.det_done(dte)

        bundle = scan_acquisition.saver_worker.data_to_save_signal.emit.call_args[0][0]
        assert bundle.indexes == [1, 0]  # [average index, scan index]
        nav_axes = scan_acquisition.saver_worker.nav_axes_signal.emit.call_args[0][0]
        assert {axis.label: axis.index for axis in nav_axes} == {'Average': 0, 'x': 1}


class TestScannerProcessData:
    """The stage of the scanner adding processed data to what is saved (``do_process_data``/``process_data``)"""

    @pytest.fixture
    def acquisition(self, scan_acquisition, scan_settings):
        for name in ('plot_0d', 'plot_1d'):
            scan_settings.child('plot_options', name).setValue(dict(all_items=[], selected=[]))
        scan_acquisition.init_things()
        scan_acquisition.saver_worker = Mock()
        scan_acquisition.thread_manager = Mock()
        scan_acquisition.thread_manager.n_jobs = {'SaverWorker': 0}
        scan_acquisition._on_scan_step_done = Mock()
        scanner = scan_acquisition.scanner
        scanner.get_indexes_from_scan_index.return_value = (0,)
        scanner.get_nav_axes.return_value = [Axis('x', 'm', data=np.arange(4.), index=0)]
        scan_acquisition._ind_average = 0
        scan_acquisition._ind_scan = 1  # not the first step: only the data are sent
        return scan_acquisition

    @staticmethod
    def grabbed():
        return DataToExport('dte', data=[DataRaw('det', data=[np.zeros((1,))], origin='Det0D')])

    @staticmethod
    def saved_bundle(acquisition):
        return acquisition.saver_worker.data_to_save_signal.emit.call_args[0][0]

    def test_data_are_saved_unchanged_without_processing(self, acquisition):
        acquisition.scanner.scanner.do_process_data = False
        dte = self.grabbed()

        acquisition.det_done(dte)

        acquisition.scanner.scanner.process_data.assert_not_called()
        assert [dwa.name for dwa in self.saved_bundle(acquisition).dte] == ['det']

    def test_processed_data_are_added_to_the_saved_data(self, acquisition):
        acquisition.scanner.scanner.do_process_data = True
        processed = DataToExport('processed', data=[DataRaw('calibration', data=[np.ones((1,))], origin='Scan')])
        acquisition.scanner.scanner.process_data.return_value = processed
        dte = self.grabbed()

        acquisition.det_done(dte)

        acquisition.scanner.scanner.process_data.assert_called_once()
        assert acquisition.scanner.scanner.process_data.call_args[0][0] is dte
        saved = self.saved_bundle(acquisition)
        assert saved.indexes == [0]
        assert [dwa.name for dwa in saved.dte] == ['det', 'calibration']

    def test_processed_data_can_be_plotted(self, acquisition, scan_settings):
        acquisition.scanner.scanner.do_process_data = True
        processed = DataToExport('processed', data=[DataRaw('calibration', data=[np.ones((1,))], origin='Scan')])
        acquisition.scanner.scanner.process_data.return_value = processed
        dte = self.grabbed()
        full_names = [dwa.get_full_name() for dwa in (dte[0], processed[0])]
        scan_settings.child('plot_options', 'plot_0d').setValue(dict(all_items=full_names, selected=full_names))
        plotted = []
        acquisition.scan_data_tmp.connect(plotted.append)

        acquisition.det_done(dte)

        assert len(plotted) == 1
        assert [dwa.name for dwa in plotted[0].dte] == ['det', 'calibration']


class TestDoScan:
    """do_scan must not raise whatever the state of the scan (issue #1503), and reads the worker, not the START
    action, which follows the workflow chart: it may not have moved yet"""

    @pytest.fixture
    def scan(self):
        scan = Mock()
        scan.get_action.side_effect = lambda name: self.actions[name]
        scan.scan_acquisition.busy = False
        scan.batch_started = False
        scan._experiment_applied.return_value = True
        scan.scan_acquisition.chart.ready = True
        scan.is_action_enabled.return_value = False  # e.g. the previous scan has just ended: not re-enabled yet
        return scan

    @pytest.fixture(autouse=True)
    def actions(self):
        from pymodaq_gui.utils.custom_app import WorkFlowActions
        self.actions = {WorkFlowActions.START: Mock(), WorkFlowActions.STOP: Mock()}
        self.workflow = WorkFlowActions

    def test_starts_once_the_previous_scan_is_saved(self, scan):
        DAQScan.do_scan(scan, True)
        scan.start_scan.assert_called_once()

    @pytest.mark.parametrize('refusal', ['busy', 'batch', 'not initialized', 'no experiment'])
    def test_does_nothing_while_it_cannot_start(self, scan, refusal):
        if refusal == 'busy':
            scan.scan_acquisition.busy = True
        elif refusal == 'batch':
            scan.batch_started = True
        elif refusal == 'not initialized':  # an initialization added with add_initialization is not done
            scan.scan_acquisition.chart.ready = False
        else:
            scan._experiment_applied.return_value = False
        DAQScan.do_scan(scan, True)
        scan.start_scan.assert_not_called()

    def test_a_direct_start_waits_for_the_initializations(self, scan):
        """A batch and the sequencer call start_scan directly, not through do_scan"""
        scan.scan_acquisition.chart.ready = False
        assert DAQScan.start_scan(scan) is False
        scan.set_scan.assert_not_called()

    def test_stop_at_once_not_through_the_action(self, scan):
        scan.scan_acquisition.busy = True  # started on this very turn: the Stop action is not enabled yet
        DAQScan.do_scan(scan, False)
        scan.stop_scan.assert_called_once()

    def test_stop_with_no_scan_running_does_nothing(self, scan):
        DAQScan.do_scan(scan, False)
        scan.stop_scan.assert_not_called()


class TestBatch:
    @pytest.fixture
    def scan(self):
        scan = MagicMock()
        scan.batcher.scans_names = ['first', 'second']
        scan.batcher.get_act_dets.return_value = ({name: ['X'] for name in ('first', 'second')},
                                                  {name: ['det'] for name in ('first', 'second')})
        scan.batch_started = True
        scan.end_scan_batch.side_effect = lambda: DAQScan.end_scan_batch(scan)
        return scan

    def test_a_refused_scan_ends_the_batch(self, scan):
        scan.ind_batch = 0
        scan.start_scan.return_value = False
        DAQScan.loop_scan_batch(scan)
        assert not scan.batch_started
        scan.workflow_binding.resync.assert_called_once()  # Start enabled again

    def test_a_started_scan_goes_on_with_the_batch(self, scan):
        scan.ind_batch = 0
        scan.start_scan.return_value = True
        DAQScan.loop_scan_batch(scan)
        assert scan.batch_started

    def test_the_batch_ends_after_its_last_scan_without_stopping_again(self, scan):
        scan.ind_batch = 2
        DAQScan.loop_scan_batch(scan)
        assert not scan.batch_started
        scan.start_scan.assert_not_called()
        scan.stop_scan.assert_not_called()  # the last scan has already stopped

    def test_a_stop_ends_the_batch(self, scan):
        DAQScan.stop_scan(scan)
        assert not scan.batch_started

    def test_a_scan_that_could_not_start_ends_the_batch_and_gives_the_controls_back(self, scan):
        scan._give_controls_back.side_effect = lambda: DAQScan._give_controls_back(scan)
        DAQScan._on_scan_start_failed(scan, 'the file cannot be opened')
        assert not scan.batch_started
        scan.workflow_binding.resync.assert_called_once()  # Start enabled again
        scan._set_selection_enabled.assert_called_once_with(True)
        scan.dashboard.remote_manager.activate_all.assert_called_once_with(True)
        scan.status_manager.set_permanent_status.assert_called_once_with(
            'The scan could not start: the file cannot be opened')


class TestScanDone:
    def test_scan_done_signal_comes_after_the_end_of_the_scan(self):
        """A script may start the next scan from it: nothing of this scan's end must come after"""
        scan = MagicMock()
        scan.batch_started = False
        scan.scan_acquisition.saving_error = ''
        DAQScan.thread_status(scan, ThreadCommand('Scan_done'))
        names = [call[0] for call in scan.mock_calls]
        assert names.index('scan_done_signal.emit') > names.index('_give_controls_back')
        assert names.index('scan_done_signal.emit') > names.index('h5_manager.close_file')


    def test_a_scan_whose_saving_failed_ends_the_batch(self):
        scan = MagicMock()
        scan.batch_started = True
        scan.ind_batch = 0
        scan.scan_acquisition.saving_error = 'disk full'
        scan.end_scan_batch.side_effect = lambda: DAQScan.end_scan_batch(scan)
        DAQScan.thread_status(scan, ThreadCommand('Scan_done'))
        assert not scan.batch_started
        scan.loop_scan_batch.assert_not_called()  # not the next scan on a file in an unknown state
        scan.status_manager.set_permanent_status.assert_called_with('The saving of the scan failed: disk full')
        scan.scan_done_signal.emit.assert_called_once()  # a script waiting for the scan is told all the same


class TestStartScan:
    @pytest.fixture
    def scan(self):
        scan = MagicMock()
        scan.scan_acquisition.busy = False
        scan.settings = {('scan_options', 'scan_average'): 1}
        return scan

    def test_a_scan_the_worker_could_not_start_is_not_started(self, scan):
        assert DAQScan.start_scan(scan) is False  # the worker stayed not busy: start_failed told the rest
        scan.status_manager.set_permanent_status.assert_not_called()

    def test_a_started_scan(self, scan):
        scan.command_daq_signal.emit.side_effect = lambda command: setattr(scan.scan_acquisition, 'busy', True)
        assert DAQScan.start_scan(scan) is True
        scan.status_manager.set_permanent_status.assert_called_once_with('Running acquisition')


class TestFailedStart:
    def test_the_run_signals_and_timers_are_undone(self, qtbot, scan_acquisition):
        scan_acquisition._step_timer.start(10_000)
        scan_acquisition._abort_start()
        assert not scan_acquisition._step_timer.isActive()

    def test_the_worker_tells_the_scan(self, qtbot, scan_acquisition):
        with qtbot.waitSignal(scan_acquisition.start_failed, timeout=1000) as blocker:
            scan_acquisition._start = lambda: (_ for _ in ()).throw(OSError('the file cannot be opened'))
            scan_acquisition._init_saver_worker_and_start_it = lambda: None
            scan_acquisition.start()
        assert blocker.args == ['the file cannot be opened'] and not scan_acquisition.busy


class TestSaveMetadata:
    def test_date_time_attribute_keeps_month_and_minutes_in_place(self, scan):
        # Qt: 'MM' is the month and 'mm' the minutes, they were swapped in the saved string
        node = Mock()
        node.attrs = {}
        date_time = QtCore.QDateTime(QtCore.QDate(2026, 11, 26), QtCore.QTime(22, 14, 3))
        scan.scan_attributes.child('scan_info', 'date_time').setValue(date_time)

        scan.save_metadata(node, 'scan_info')

        assert node.attrs['date_time'] == '26/11/2026 22:14:03'


class TestSavingEvents:
    def test_payload_describes_the_scan(self, scan):
        payload = scan.saving_payload()

        assert set(payload) == {'scan_type', 'scan_sub_type', 'detectors', 'actuators', 'scan_average'}
        assert payload['scan_type'] == scan.scanner.scan_type

    def test_picture_shows_the_live_plots(self, scan):
        assert scan.snapshot_widget() is scan.live_plot_dockarea


class TestStepTimers:
    """Pending step/grab callbacks must be cancelled when the scan is stopped or paused"""

    def test_stop_cancels_pending_timers(self, qtbot, scan_acquisition):
        scan_acquisition._grab_timer.start(10000)
        scan_acquisition._step_timer.start(10000)

        scan_acquisition._stop()

        assert not scan_acquisition._grab_timer.isActive()
        assert not scan_acquisition._step_timer.isActive()

    def test_stale_step_does_not_fire_after_stop(self, qtbot, scan_acquisition, monkeypatch):
        advance = Mock()
        monkeypatch.setattr(scan_acquisition, 'advance', advance)
        scan_acquisition._step_timer.start(50)

        scan_acquisition._stop()
        qtbot.wait(150)

        advance.assert_not_called()

    def test_pause_cancels_pending_step_only(self, qtbot, scan_acquisition):
        scan_acquisition._step_timer.start(10000)
        scan_acquisition._grab_timer.start(10000)

        scan_acquisition._pause(True)

        assert not scan_acquisition._step_timer.isActive()
        assert scan_acquisition._grab_timer.isActive()
        scan_acquisition._grab_timer.stop()
