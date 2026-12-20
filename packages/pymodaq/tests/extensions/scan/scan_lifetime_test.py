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


def test_a_stop_after_the_end_of_a_scan_does_nothing_wrong(qtbot):
    """As at the end of a batch: the saver worker of the scan is gone, the stop does not touch it"""
    with loaded_extension(DAQScan) as (dashboard, scan):
        scan.show_file_attributes = lambda *args: True
        run_a_1d_scan(qtbot, dashboard, scan)
        acquisition = scan.scan_acquisition
        qtbot.waitUntil(lambda: not acquisition.settings['saver_worker', 'worker_running'], timeout=10000)

        acquisition.stop()

        assert acquisition.saver_worker is None


def test_a_stop_after_the_end_of_a_scan_ends_the_saving_once(qtbot):
    with loaded_extension(DAQScan) as (dashboard, scan):
        scan.show_file_attributes = lambda *args: True
        run_a_1d_scan(qtbot, dashboard, scan)
        acquisition = scan.scan_acquisition
        qtbot.waitUntil(lambda: not acquisition.settings['saver_worker', 'worker_running'], timeout=10000)
        terminated = []
        acquisition.workers_terminated.connect(lambda: terminated.append(True))

        acquisition.stop()

        assert not terminated
