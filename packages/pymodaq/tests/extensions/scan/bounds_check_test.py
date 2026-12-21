# -*- coding: utf-8 -*-
"""The scan's positions checked against its actuators' bounds before it starts"""
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from qtpy import QtWidgets

from pymodaq.extensions.scan import bounds_check
from pymodaq.extensions.scan.bounds_check import OutOfBoundsDialog, describe, find_out_of_bounds
from pymodaq.extensions.scan.daq_scan import DAQScan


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
                          scanner=SimpleNamespace(positions=grid([0, 20], [0, 1])),
                          _show_popups=True, batch_started=False, mainwindow=None, _bounds_ignored=[],
                          update_status=Mock())
    app._restore_bounds = lambda: DAQScan._restore_bounds(app)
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

    def test_bounds_left_unticked_by_a_scan_that_did_not_end_are_ticked_back_at_the_next_start(
            self, scan, monkeypatch, qtbot):
        app, x, y = scan
        answer(monkeypatch, True)
        DAQScan._check_bounds(app)
        app.scanner.positions = grid([0, 10], [0, 1])
        assert DAQScan._check_bounds(app)
        assert x.enabled_calls == [False, True]

    @pytest.mark.parametrize('popups, batch', [(False, False), (True, True)])
    def test_with_nobody_to_ask_the_scan_does_not_start(self, scan, monkeypatch, popups, batch):
        app, x, y = scan
        app._show_popups, app.batch_started = popups, batch
        shown = answer(monkeypatch, True)
        assert not DAQScan._check_bounds(app)
        assert shown == [] and x.enabled_calls == []
        assert 'The scan does not start: x: 2 of 4' in app.update_status.call_args[0][0]
