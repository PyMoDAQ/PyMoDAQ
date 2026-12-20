"""A DAQScan that ran a scan lets its Dashboard go once both are quit"""
import gc
import weakref

from qtpy import QtCore

from pymodaq.extensions.scan.daq_scan import DAQScan
from pymodaq.utils.plugin_testing import loaded_extension


def run_a_1d_scan(qtbot, dashboard, scan):
    manager = dashboard.experiment_manager
    with qtbot.waitSignal(manager.applied_entry, timeout=60000):
        manager.execute_entry(manager.entry_path_from_name('default'))
    modules = dashboard.actuators_modules + dashboard.detector_modules
    qtbot.waitUntil(lambda: all(module.initialized_state for module in modules), timeout=30000)
    scan.modules_manager.selected_actuators_name = [dashboard.actuators_modules[0].title]
    scan.modules_manager.selected_detectors_name = [dashboard.detector_modules[0].title]
    scan.scanner.set_scan_type_and_subtypes('Scan1D', 'Linear')
    for name, value in (('start', 0.), ('stop', 2.), ('step', 1.)):
        scan.scanner.scanner.settings.child(name).setValue(value)
    scan.start_scan()
    qtbot.waitUntil(lambda: scan.scan_acquisition.is_running, timeout=5000)
    qtbot.waitUntil(lambda: not scan.scan_acquisition.is_running, timeout=30000)


def test_a_scan_does_not_keep_the_dashboard_alive(qtbot):
    """The saver worker of the scan is deleted with its thread: left alive, it held the scan and its Dashboard"""
    with loaded_extension(DAQScan) as (dashboard, scan):
        scan.show_file_attributes = lambda *args: True  # no dialog asking for the attributes of the file
        run_a_1d_scan(qtbot, dashboard, scan)
        gone = weakref.ref(dashboard)
        del dashboard, scan
    qtbot.wait(500)
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    gc.collect()
    assert gone() is None
