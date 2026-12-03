from typing import Callable, Optional, Sequence

from qtpy import QtCore

from pymodaq_utils.logger import set_logger, get_module_name

from pymodaq_gui.managers.settings.subentries import (
    SubEntry, SubEntryError, SubEntryHandler, SubEntryHandlerFactory)

logger = set_logger(get_module_name(__file__))


class SubEntryRunner(QtCore.QObject):
    """ Execute a list of sub-entries, with the handler of the factory for each of them

    This is the mechanism a manager uses to apply an entry made of sub-entries (the settings or the state files): the
    handlers are created from the :class:`SubEntryHandlerFactory`, started one after the other (sequential
    execution) or all at once (parallel execution), and the end of each one is signalled by the signals of the handler
    (``executed_signal`` or ``execution_failed``): a handler can end right away or later, when the module it drives
    is done, and always signals it. A sub-entry that cannot even be started (the handler raises a
    :class:`SubEntryError`, or a ``NotImplementedError``) is a failure like the other ones.

    The runner only runs the sub-entries and reports. Displaying their status, saving a history or any other
    follow-up is up to the manager, which connects to the signals.

    Parameters
    ----------
    entries: list of SubEntry
        The sub-entries to execute, in this order
    handler_factory: SubEntryHandlerFactory
        Where the handler of each sub-entry type is taken from
    handler_args: tuple
        The positional arguments given to the constructor of each handler
    handler_kwargs: callable
        Called with the index of a sub-entry, returns the keyword arguments given to the constructor of its handler
        (``ind_subentry`` is always given by the runner)
    parallel: bool
        If True all the sub-entries are started at once, else each one starts when the previous one is over
    execute_kwargs: dict
        The keyword arguments given to ``execute_subentry`` of each handler

    Attributes
    ----------
    entry_executed: Signal[int]
        Emitted with the index of a sub-entry once it is done
    entry_failed: Signal[int, Exception]
        Emitted with the index of a sub-entry and the error when it failed
    finished: Signal[]
        Emitted when all the sub-entries are over, successfully or not
    """

    entry_executed = QtCore.Signal(int)
    entry_failed = QtCore.Signal(int, Exception)
    finished = QtCore.Signal()

    def __init__(self,
                 entries: Sequence[SubEntry],
                 handler_factory: SubEntryHandlerFactory,
                 handler_args: tuple = (),
                 handler_kwargs: Optional[Callable[[int], dict]] = None,
                 parallel: bool = False,
                 execute_kwargs: Optional[dict] = None):
        super().__init__()
        self.entries = list(entries)
        self.handler_factory = handler_factory
        self.handler_args = handler_args
        self.handler_kwargs = handler_kwargs if handler_kwargs is not None else lambda ind: {}
        self.parallel = parallel
        self.execute_kwargs = execute_kwargs if execute_kwargs is not None else {}

        self.handlers: list[SubEntryHandler] = []
        self.failures: dict[int, Exception] = {}  # index of the failed sub-entries and why
        self._over: set[int] = set()  # indexes of the sub-entries whose end has been counted
        self._ind_started = -1
        self._processed = 0
        self._to_start = 0  # requests to start the next sub-entry, see _request_next
        self._starting = False
        self.running = False

    @property
    def succeeded(self) -> bool:
        """ True if no sub-entry failed (only meaningful once finished)"""
        return not self.failures

    def start(self):
        """ Start the execution, ``finished`` is emitted at the end"""
        self.handlers = []
        self.failures = {}
        self._over = set()
        self._ind_started = -1
        self._processed = 0
        self._to_start = 0
        self._starting = False
        self.running = True
        if not self.entries:
            self._finish()
        elif self.parallel:
            for ind in range(len(self.entries)):
                self._start_entry(ind)
        else:
            self._request_next()

    def _request_next(self):
        """ Start the next sub-entry (sequential execution), without growing the stack

        A handler can signal its end before ``execute_subentry`` returns: starting the next sub-entry from the slot
        would then nest the calls, as many times as there are sub-entries. The requests made while a sub-entry is being
        started are served by the loop that is already running.
        """
        self._to_start += 1
        if self._starting:
            return
        self._starting = True
        try:
            while self._to_start > 0:
                self._to_start -= 1
                self._ind_started += 1
                if self._ind_started == len(self.entries):
                    self._finish()
                else:
                    self._start_entry(self._ind_started)
        finally:
            self._starting = False

    def _start_entry(self, ind: int):
        entry = self.entries[ind]
        handler = self.handler_factory.get_subentry_handler(entry.entry_type)(
            *self.handler_args, ind_subentry=ind, **self.handler_kwargs(ind))
        self.handlers.append(handler)
        try:
            handler.executed_signal.connect(self._on_executed)
            handler.execution_failed.connect(self._on_failed)
            handler.execute_subentry(entry, **self.execute_kwargs)
        except (SubEntryError, NotImplementedError) as e:  # could not even be started
            logger.exception(str(e))
            self._on_failed(SubEntryError(str(e), ind))

    def _count(self, ind: int) -> bool:
        """ Count the end of a sub-entry, once: a handler can signal both a failure and the end of its execution"""
        if ind in self._over:
            return False
        self._over.add(ind)
        self._processed += 1
        return True

    def _on_failed(self, exception: Exception):
        ind = exception.args[1]
        if not self._count(ind):
            return
        logger.warning(exception.args[0])
        self.failures[ind] = exception
        self.entry_failed.emit(ind, exception)
        self._next()

    def _on_executed(self, ind: int):
        if not self._count(ind):
            return
        self.entry_executed.emit(ind)
        self._next()

    def _next(self):
        """ A sub-entry is over: start the next one (sequential), or end if it was the last one (parallel)"""
        if not self.parallel:
            self._request_next()
        elif self._processed == len(self.entries):
            self._finish()

    def _finish(self):
        if not self.running:
            return
        self.running = False
        self.finished.emit()
