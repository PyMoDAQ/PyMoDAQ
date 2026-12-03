from unittest.mock import MagicMock

from pymodaq_gui.managers.settings.subentries import SubEntry
from pymodaq_gui.managers.settings.runner import SubEntryRunner
from pymodaq_gui.managers.settings.subentries import SubEntryHandlerFactory
from pymodaq_gui.parameter import Parameter
from pymodaq_gui.parameter.utils import ParameterWithPath

from pymodaq.extensions.scan.manager.subentries import ScanSettingsEntryHandler, StartScanEntryHandler


def test_scan_handlers_signal_their_end(qtbot):
    """ The runner waits for executed_signal: the scan handlers must emit it, whatever the number of sub-entries"""
    manager = MagicMock()
    settings = SubEntry('scan_settings', 'daq_scan',
                        ParameterWithPath(Parameter.create(name='nb', type='int', value=3),
                                          path=('a', 'b', 'nb')))
    no_start = SubEntry('StartScanSubType', 'StartScan',
                        ParameterWithPath(Parameter.create(name='start', type='bool', value=False)))

    runner = SubEntryRunner([settings, no_start, settings], SubEntryHandlerFactory(),
                            handler_args=(MagicMock(), MagicMock()), handler_kwargs=lambda ind: dict(manager=manager))
    executed = []
    runner.entry_executed.connect(executed.append)
    with qtbot.waitSignal(runner.finished, timeout=2000):
        runner.start()
    assert executed == [0, 1, 2] and runner.succeeded
    manager.daq_scan.start_scan.assert_not_called()
