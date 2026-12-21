# -*- coding: utf-8 -*-
"""The scan's positions checked against its actuators' bounds before it starts"""
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, call

import numpy as np
import pytest
from qtpy import QtWidgets

from pymodaq.extensions.scan import bounds_check
from pymodaq.extensions.scan.bounds_check import (OutOfBoundsDialog, describe, find_out_of_bounds,
                                                  sends_its_positions)
from pymodaq.extensions.scan.daq_scan import DAQScan
from pymodaq_gui.utils.custom_app import WorkFlowActions
from pymodaq.utils.scanner.scan_factory import ScannerBase
from pymodaq.utils.scanner.scanners._1d_scanners import Scan1DLinear
from pymodaq_utils.utils import ThreadCommand


class Actuator:
    def __init__(self, title, bounds=None):
        self.title = title
        self._bounds = bounds
        self.enabled_calls = []

    def bounds(self):
        return self._bounds

    def set_bounds_enabled(self, enabled):
        self.enabled_calls.append(enabled)


def grid(xs, ys):
    return np.array([[x, y] for x in xs for y in ys], dtype=float)


class TestFindOutOfBounds:
    def test_positions_inside_the_bounds_are_fine(self):
        assert find_out_of_bounds([Actuator('x', (0, 10))], np.linspace(0, 10, 11)) == []

    def test_an_actuator_without_bounds_is_never_out_of_them(self):
        assert find_out_of_bounds([Actuator('x'), SimpleNamespace(title='y')], grid([-5, 50], [1e9])) == []

    def test_the_points_outside_are_counted_per_actuator(self):
        [found] = find_out_of_bounds([Actuator('x', (0, 10)), Actuator('y', (0, 100))],
                                     grid(np.arange(-2, 13), [0, 50]))  # x: -2, -1, 11, 12 outside
        assert (found.title, found.bounds, found.asked) == ('x', (0, 10), (-2.0, 12.0))
        assert (found.n_outside, found.n_points) == (8, 30)

    def test_a_nan_position_is_outside(self):
        [found] = find_out_of_bounds([Actuator('x', (0, 10))], np.array([1.0, np.nan]))
        assert found.n_outside == 1

    @pytest.mark.parametrize('positions', [None, np.zeros((0, 1)), np.zeros((3, 2))])
    def test_positions_not_known_or_not_matching_the_actuators_are_not_checked(self, positions):
        assert find_out_of_bounds([Actuator('x', (1, 2))], positions) == []

    def test_describe_names_the_actuator_its_bounds_and_the_scan_s_range(self):
        text = describe(find_out_of_bounds([Actuator('x', (0, 10))], np.array([-1.0, 5.0, 12.0])))
        assert text == 'x: 2 of 3 points outside its bounds 0 to 10 (the scan asks -1 to 12)'


def test_the_dialog_lists_each_actuator_and_cancel_is_the_default(qtbot):
    found = find_out_of_bounds([Actuator('x', (0, 10)), Actuator('y', (0, 1))], grid([0, 20], [0, 2]))
    dialog = OutOfBoundsDialog(found)
    qtbot.addWidget(dialog)
    assert dialog.table.rowCount() == 2
    assert [dialog.table.item(0, column).text() for column in range(4)] == ['x', '0 to 10', '0 to 20', '2 / 4']
    assert dialog.cancel_button.isDefault()


@pytest.fixture
def scan():
    """What DAQScan._check_bounds uses of a DAQScan"""
    x, y = Actuator('x', (0, 10)), Actuator('y')
    app = SimpleNamespace(modules_manager=SimpleNamespace(actuators=[x, y]),
                          scanner=SimpleNamespace(positions=grid([0, 20], [0, 1]), scanner=SimpleNamespace()),
                          _show_popups=True, batch_started=False, mainwindow=None, _bounds_ignored=[],
                          update_status=Mock())
    app._restore_bounds = lambda: DAQScan._restore_bounds(app)
    app.set_action_enabled, app.dashboard = Mock(), MagicMock()
    app._end_refused_batch = lambda: DAQScan._end_refused_batch(app)
    return app, x, y


def answer(monkeypatch, accepted: bool):
    shown = []

    def exec_(dialog):
        shown.append(dialog)
        return QtWidgets.QDialog.DialogCode.Accepted if accepted else QtWidgets.QDialog.DialogCode.Rejected
    monkeypatch.setattr(OutOfBoundsDialog, 'exec', exec_)
    return shown


class TestCheckBounds:
    def test_a_scan_inside_the_bounds_starts_without_asking(self, scan, monkeypatch):
        app, x, y = scan
        app.scanner.positions = grid([0, 10], [0, 1])
        shown = answer(monkeypatch, False)
        assert DAQScan._check_bounds(app) and shown == []

    def test_cancel_does_not_start_the_scan(self, scan, monkeypatch, qtbot):
        app, x, y = scan
        shown = answer(monkeypatch, False)
        assert not DAQScan._check_bounds(app)
        assert len(shown) == 1 and x.enabled_calls == []
        assert 'Scan cancelled: x: 2 of 4' in app.update_status.call_args[0][0]

    def test_ignoring_unticks_the_bounds_until_the_scan_ends(self, scan, monkeypatch, qtbot):
        app, x, y = scan
        answer(monkeypatch, True)
        assert DAQScan._check_bounds(app)
        assert x.enabled_calls == [False] and y.enabled_calls == []
        DAQScan._restore_bounds(app)  # at Scan_done
        assert x.enabled_calls == [False, True] and app._bounds_ignored == []

    @pytest.mark.parametrize('popups, batch', [(False, False), (True, True)])
    def test_with_nobody_to_ask_the_scan_does_not_start(self, scan, monkeypatch, popups, batch):
        app, x, y = scan
        app._show_popups, app.batch_started = popups, batch
        shown = answer(monkeypatch, True)
        assert not DAQScan._check_bounds(app)
        assert shown == [] and x.enabled_calls == []
        assert 'The scan does not start: x: 2 of 4' in app.update_status.call_args[0][0]

    def test_a_member_refused_after_a_completed_one_ends_the_batch_and_gives_start_back(self, scan, monkeypatch):
        app, x, y = scan
        done = daq_scan(go_to_ini=False, batch=True)  # the first member completes: Start stays disabled
        DAQScan.thread_status(done, ThreadCommand('Scan_done'))
        assert call(WorkFlowActions.START, True) not in done.set_action_enabled.mock_calls
        done.loop_scan_batch.assert_called_once()
        app.batch_started = True  # the next member is out of bounds
        shown = answer(monkeypatch, True)
        assert not DAQScan._check_bounds(app) and shown == []
        assert app.batch_started is False
        app.set_action_enabled.assert_any_call(WorkFlowActions.START, True)
        app.dashboard.remote_manager.activate_all.assert_called_once_with(True)
        app.batch_started = False  # a Start by hand then asks
        assert DAQScan._check_bounds(app) and len(shown) == 1

    def test_a_scanner_sending_other_values_than_its_positions_is_not_checked(self, scan, monkeypatch):
        app, x, y = scan

        class Shaping:
            def data_actuator_at(self, scan_index, axis_index=0):
                ...
        app.scanner.scanner = Shaping()
        shown = answer(monkeypatch, False)
        assert DAQScan._check_bounds(app) and shown == []


def test_only_scanners_keeping_the_base_data_actuator_at_send_their_positions():
    class Shaping(Scan1DLinear):
        def data_actuator_at(self, scan_index, axis_index=0):
            ...
    assert sends_its_positions(Scan1DLinear.__new__(Scan1DLinear))
    assert not sends_its_positions(Shaping.__new__(Shaping))
    assert ScannerBase.data_actuator_at is Scan1DLinear.data_actuator_at


def daq_scan(go_to_ini: bool, batch: bool = False) -> MagicMock:
    app = MagicMock()
    app.settings.__getitem__.side_effect = lambda key: go_to_ini if key == ('scan_options', 'go_to_ini_positions') \
        else MagicMock()
    app.batch_started = batch
    return app


class TestBoundsGivenBack:
    """Ignored bounds are ticked back once the scan's own moves are over, before anybody else can move"""

    def test_at_scan_done_after_the_return_to_the_first_point(self):
        app = daq_scan(go_to_ini=True)
        DAQScan.thread_status(app, ThreadCommand('Scan_done'))
        moves = [c for c in app.mock_calls if c in (call.set_ini_positions(), call._restore_bounds())]
        assert moves == [call.set_ini_positions(), call._restore_bounds()]

    def test_at_scan_done_of_a_batch_member(self):
        app = daq_scan(go_to_ini=False, batch=True)
        DAQScan.thread_status(app, ThreadCommand('Scan_done'))
        app._restore_bounds.assert_called_once()

    def test_at_stop_without_a_return_move_before_the_controls_are_given_back(self):
        app = daq_scan(go_to_ini=False)
        DAQScan.stop_scan(app)
        order = [c for c in app.mock_calls if c in (call._restore_bounds(), call.modules_manager.enable_modules(True))]
        assert order == [call._restore_bounds(), call.modules_manager.enable_modules(True)]

    def test_at_stop_with_a_return_move_they_wait_for_scan_done(self):
        app = daq_scan(go_to_ini=True)
        DAQScan.stop_scan(app)
        app._restore_bounds.assert_not_called()

    def test_at_the_next_start_when_a_scan_did_not_end(self):
        app = daq_scan(go_to_ini=False)
        app.update_average_option.side_effect = RuntimeError('stop here')
        with pytest.raises(RuntimeError):
            DAQScan.start_scan(app)
        app._restore_bounds.assert_called_once()

    def test_when_the_acquisition_fails_to_launch(self):
        app = daq_scan(go_to_ini=False)
        app.is_action_checked.return_value = False
        app.set_scan.return_value = True
        app._launch_acquisition.side_effect = OSError('no file')
        with pytest.raises(OSError):
            DAQScan.start_scan(app)
        assert app._restore_bounds.call_count == 2  # at the start, then after the failure
