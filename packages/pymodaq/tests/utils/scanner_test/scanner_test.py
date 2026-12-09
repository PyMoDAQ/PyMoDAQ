# -*- coding: utf-8 -*-
"""
Created the 08/12/2022

@author: Sebastien Weber
"""

import pytest
from qtpy import QtWidgets

from pymodaq.utils.scanner.scanner import Scanner, scanner_factory
from pymodaq_gui.parameter.utils import compareValuesParameter

units = ['nm', 'kW', 'ms', '°C', ]


class MoveMock:
    def __init__(self, ind: int = 0):
        self.title = f'act_{ind}_{units[ind]}'
        self.units = units[ind]

actuators = [MoveMock(ind) for ind in range(len(units))]


@pytest.fixture()
def scanner(qtbot) -> Scanner:
    widget_scanner = QtWidgets.QWidget()
    qtbot.addWidget(widget_scanner)
    scanner = Scanner(widget_scanner, actuators=actuators)
    return scanner


class TestScanner:
    def test_scanner_changed_signal(self, scanner, qtbot):
        """The signal is emitted each time the scanner implementation changes"""
        scanner.set_scan_type_and_subtypes('Scan2D', 'Linear')
        with qtbot.waitSignal(scanner.scanner_changed_signal, timeout=1000):
            scanner.set_scan_type_and_subtypes('Scan2D', 'RandomSpread')
        assert scanner.scan_sub_type == 'RandomSpread'

    def test_attributes(self, qtbot):
        """test if attributes needed by external objects are present"""
        scanner = Scanner()
        assert hasattr(scanner, 'scan_type')
        assert hasattr(scanner, 'scan_sub_type')
        assert hasattr(scanner, 'get_scan_info')
        assert hasattr(scanner, 'n_steps')
        assert hasattr(scanner, 'n_axes')
        assert hasattr(scanner, 'positions')
        assert hasattr(scanner, 'axes_indexes')
        assert hasattr(scanner, 'axes_unique')

    def test_instantiation(self, scanner):
        scanner = scanner



def test_changing_scanner_does_not_process_events(scanner):
    """Rebuilding the scanner widgets must not spin the event loop or flush the deferred deletions: it is done
    from signal handlers and from popups (sequencer editor) that can be deleted by such a flush"""
    from unittest import mock
    from qtpy import QtCore, QtWidgets

    with mock.patch.object(QtWidgets.QApplication, 'processEvents') as process_events, \
            mock.patch.object(QtCore.QCoreApplication, 'sendPostedEvents') as send_posted:
        scanner.actuators = actuators[:2]
        scanner.settings.child('scan_type').setValue(scanner.settings.child('scan_type').opts['limits'][-1])
        scanner.set_scanner()

    process_events.assert_not_called()
    send_posted.assert_not_called()
    assert scanner._scanner_settings_widget.layout().count() == 1  # only the current scanner's settings
