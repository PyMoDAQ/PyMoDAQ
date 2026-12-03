import pytest
from qtpy import QtCore

from pymodaq_gui.managers.settings.runner import SubEntryRunner
from pymodaq_gui.managers.settings.subentries import SubEntryError, SubEntryHandlerFactory


class FakeEntry:
    def __init__(self, entry_type, delay=None):
        self.entry_type = entry_type
        self.delay = delay  # ms before the end, None: ends before execute_subentry returns


class FakeHandler(QtCore.QObject):
    executed_signal = QtCore.Signal(int)
    execution_failed = QtCore.Signal(Exception)

    def __init__(self, *args, ind_subentry=None, **kwargs):
        super().__init__()
        self._ind = ind_subentry

    def execute_subentry(self, entry, **kwargs):
        if entry.entry_type == 'raise':
            raise SubEntryError('cannot start', self._ind)
        if entry.entry_type == 'fail':
            self.execution_failed.emit(SubEntryError('failed', self._ind))
        elif entry.entry_type == 'fail_and_end':  # signals both, as some handlers do
            self.execution_failed.emit(SubEntryError('failed', self._ind))
            self.executed_signal.emit(self._ind)
        elif entry.delay is None:
            self.executed_signal.emit(self._ind)
        else:
            QtCore.QTimer.singleShot(entry.delay, lambda: self.executed_signal.emit(self._ind))


class FakeFactory(SubEntryHandlerFactory):
    def get_subentry_handler(self, subentry_name):
        return FakeHandler


def run(qtbot, entries, parallel):
    runner = SubEntryRunner(entries, FakeFactory(), parallel=parallel)
    executed, failed = [], []
    runner.entry_executed.connect(executed.append)
    runner.entry_failed.connect(lambda ind, exc: failed.append(ind))
    with qtbot.waitSignal(runner.finished, timeout=2000):
        runner.start()
    return runner, executed, failed


@pytest.mark.parametrize('parallel', [False, True])
class TestSubEntryRunner:

    def test_empty(self, qtbot, parallel):
        runner, executed, failed = run(qtbot, [], parallel)
        assert runner.succeeded and not runner.running

    def test_synchronous_handlers(self, qtbot, parallel):
        runner, executed, failed = run(qtbot, [FakeEntry('ok') for _ in range(3)], parallel)
        assert sorted(executed) == [0, 1, 2]
        assert runner.succeeded and not failed

    def test_asynchronous_handlers(self, qtbot, parallel):
        entries = [FakeEntry('ok', 60), FakeEntry('ok', 10), FakeEntry('ok', 30)]
        runner, executed, failed = run(qtbot, entries, parallel)
        assert executed == ([1, 2, 0] if parallel else [0, 1, 2])  # in parallel, in the order they end
        assert runner.succeeded

    def test_failures_do_not_stop_the_other_entries(self, qtbot, parallel):
        entries = [FakeEntry('fail'), FakeEntry('ok', 10), FakeEntry('raise'), FakeEntry('ok')]
        runner, executed, failed = run(qtbot, entries, parallel)
        assert sorted(executed) == [1, 3]
        assert sorted(failed) == [0, 2]
        assert not runner.succeeded
        assert sorted(runner.failures) == [0, 2]

    def test_last_entry_cannot_start(self, qtbot, parallel):
        """ The end is signalled when the last one fails without having been started"""
        runner, executed, failed = run(qtbot, [FakeEntry('ok', 10), FakeEntry('raise')], parallel)
        assert executed == [0] and failed == [1]

    def test_can_be_started_again(self, qtbot, parallel):
        runner, executed, failed = run(qtbot, [FakeEntry('fail'), FakeEntry('ok')], parallel)
        runner.entries = [FakeEntry('ok')]
        with qtbot.waitSignal(runner.finished, timeout=2000):
            runner.start()
        assert runner.succeeded

    def test_an_entry_is_counted_once(self, qtbot, parallel):
        """ A handler signalling both its failure and its end must not end the run before the other entries"""
        entries = [FakeEntry('fail_and_end'), FakeEntry('ok', 50)]
        runner, executed, failed = run(qtbot, entries, parallel)
        assert failed == [0]
        assert executed == [1]  # the end of the failed one is ignored



@pytest.mark.parametrize('parallel', [False, True])
def test_many_synchronous_entries_do_not_nest_the_calls(qtbot, parallel):
    """ A sub-entry signalling its end when started must not start the next one from inside its own call"""
    import sys
    count = 3 * sys.getrecursionlimit()
    runner, executed, failed = run(qtbot, [FakeEntry('ok') for _ in range(count)], parallel)
    assert len(executed) == count and runner.succeeded


@pytest.mark.parametrize('parallel', [False, True])
def test_many_failing_entries_do_not_nest_the_calls(qtbot, parallel):
    import sys
    count = 3 * sys.getrecursionlimit()
    runner, executed, failed = run(qtbot, [FakeEntry('raise') for _ in range(count)], parallel)
    assert len(failed) == count and not runner.succeeded
