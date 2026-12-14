"""The lifecycle of a workflow (a scan, a sequence, an optimization...) as a QStateMachine, and its actions bound to it

A :class:`WorkflowChart` has four states::

    IDLE --start--> RUNNING --pause--> PAUSED --resume--> RUNNING
    RUNNING, PAUSED --stop--> STOPPING --finished--> IDLE
    RUNNING, PAUSED --finished--> IDLE          (ended, or stopped with nothing left to wait for)

:func:`bind_workflow_actions` binds the actions :meth:`CustomApp.setup_workflow_actions` creates (see
:class:`~pymodaq_gui.utils.custom_app.WorkFlowActions`): each is enabled, and Pause checked, from the chart's state,
never by hand; a click calls the app's slot, which may refuse, then moves the chart.

Transitions are processed by the Qt event loop: the state changes once control returns to it, not on the line that
emits. Reading the state (:attr:`WorkflowChart.state`) is always current. The machine itself starts at the event loop's
next turn: until then the chart is IDLE, and a transition emitted meanwhile is applied once it has started.
"""
from __future__ import annotations

from typing import Callable, Iterable, Optional, Union

from qtpy.QtCore import QObject, Signal

from pymodaq_gui.managers.action_manager import ActionManager
from pymodaq_gui.utils.qt_statemachine import QSignalTransition, QState, QStateMachine
from pymodaq_utils.enums import StrEnum

__all__ = ['WorkflowBinding', 'WorkflowChart', 'WorkflowStates', 'bind_workflow_actions']

Guards = Union[Callable[[], bool], Iterable[Callable[[], bool]], None]


class WorkflowStates(StrEnum):
    IDLE = 'idle'
    RUNNING = 'running'
    PAUSED = 'paused'
    STOPPING = 'stopping'


class WorkflowChart(QObject):
    """The IDLE / RUNNING / PAUSED / STOPPING machine; emit a transition signal to move it

    Signals
    -------
    start, pause, resume, stop, finished
        The transitions; one not allowed from the current state does nothing.
    state_changed(str)
        A :class:`WorkflowStates` value, each time a state is entered.
    """

    start = Signal()
    pause = Signal()
    resume = Signal()
    stop = Signal()
    finished = Signal()
    state_changed = Signal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.machine = QStateMachine(self)
        # the four states sit in one that is always active, with a transition doing nothing on each signal: the
        # machine then always listens to every signal, queues them in order and applies each from the state it is in
        # when it gets to it (a state only listens to its own transitions: a pause emitted right after a start, still
        # in IDLE, would be lost)
        self._root = QState()
        self.machine.addState(self._root)
        self.machine.setInitialState(self._root)
        self._ignored: list[QSignalTransition] = []
        for transition in (self.start, self.pause, self.resume, self.stop, self.finished):
            ignored = QSignalTransition(transition)
            self._root.addTransition(ignored)  # no target: consumed, nothing changes
            self._ignored.append(ignored)
        self.states: dict[str, QState] = {}
        for name in WorkflowStates:
            state = QState(self._root)
            state.setObjectName(str(name))
            state.entered.connect(lambda name=name: self.state_changed.emit(str(name)))
            self.states[name] = state
        idle, running, paused, stopping = (self.states[name] for name in WorkflowStates)
        idle.addTransition(self.start, running)
        running.addTransition(self.pause, paused)
        paused.addTransition(self.resume, running)
        for state in (running, paused):
            state.addTransition(self.stop, stopping)
            state.addTransition(self.finished, idle)
        stopping.addTransition(self.finished, idle)
        self._root.setInitialState(idle)
        # the machine starts at the event loop's next turn and ignores the signals emitted before: keep them for then
        self._started = False
        self._early: list = []
        for transition in (self.start, self.pause, self.resume, self.stop, self.finished):
            transition.connect(lambda transition=transition: self._keep_early(transition))
        self.machine.started.connect(self._on_machine_started)
        self.machine.start()

    def _keep_early(self, transition) -> None:
        if not self._started:
            self._early.append(transition)

    def _on_machine_started(self) -> None:
        self._started = True
        early, self._early = self._early, []
        for transition in early:
            transition.emit()

    @property
    def state(self) -> Optional[WorkflowStates]:
        """The current state: IDLE until the machine has started (at the event loop's next turn)"""
        if not self._started:
            return WorkflowStates.IDLE
        active = self.machine.configuration()
        for name, state in self.states.items():
            if state in active:
                return name
        return None

    def is_in(self, *states: str) -> bool:
        return self.state in states


class WorkflowBinding:
    """What :func:`bind_workflow_actions` wired: :meth:`resync` recomputes the actions now (a start guard's input
    changed with no transition), :meth:`unbind` disconnects it all"""

    def __init__(self, sync: Callable[[], None]) -> None:
        self._sync = sync
        self._connections: list[tuple[object, Callable]] = []
        self.bound = True

    def connect(self, signal, slot: Callable) -> None:
        signal.connect(slot)
        self._connections.append((signal, slot))

    def resync(self) -> None:
        if self.bound:
            self._sync()

    def unbind(self) -> None:
        for signal, slot in self._connections:
            try:
                signal.disconnect(slot)
            except (TypeError, RuntimeError):
                pass
        self._connections = []
        self.bound = False


def _guards_ok(guards: Guards) -> bool:
    if guards is None:
        return True
    if callable(guards):
        return bool(guards())
    return all(guard() for guard in guards)


def bind_workflow_actions(actions: ActionManager, chart: WorkflowChart,
                          on_start: Optional[Callable[[], Optional[bool]]] = None,
                          on_stop: Optional[Callable[[], Optional[bool]]] = None,
                          on_pause: Optional[Callable[[bool], Optional[bool]]] = None,
                          start_guards: Guards = None,
                          names: Optional[dict[str, str]] = None,
                          move_chart: bool = True) -> WorkflowBinding:
    """Bind the workflow actions of *actions* to *chart*

    - Start: enabled in IDLE when every *start_guards* is True; a click calls *on_start()* then emits ``start``.
    - Stop: enabled in RUNNING and PAUSED; a click calls *on_stop()* then emits ``stop``.
    - Pause: enabled in RUNNING and PAUSED, checked in PAUSED; a click calls *on_pause(paused)* then emits ``pause``
      or ``resume``.
    - Log, if there: enabled in IDLE only.

    A slot returning False refuses the click: the chart does not move, the actions show its state again. With
    *move_chart* False, a click only calls the slot, which moves the chart itself (a worker running the lifecycle). An
    action *actions* lacks is skipped. *names* maps 'start', 'stop', 'pause', 'log' to other action names.
    """
    names = {'start': 'start', 'stop': 'stop', 'pause': 'pause', 'log': 'log', **(names or {})}
    idle, running, paused = WorkflowStates.IDLE, WorkflowStates.RUNNING, WorkflowStates.PAUSED

    def has(key: str) -> bool:
        return actions.has_action(names[key])

    def sync() -> None:
        state = chart.state
        if has('start'):
            actions.set_action_enabled(names['start'], state == idle and _guards_ok(start_guards))
        for key in ('stop', 'pause'):
            if has(key):
                actions.set_action_enabled(names[key], state in (running, paused))
        if has('pause'):
            actions.set_action_checked(names['pause'], state == paused)
        if has('log'):
            actions.set_action_enabled(names['log'], state == idle)

    binding = WorkflowBinding(sync)

    def clicked(slot: Optional[Callable], transition, *args) -> None:
        if slot is not None and slot(*args) is False:
            sync()  # refused: show the chart's state again (a checkable action already toggled)
            return
        if move_chart:
            transition.emit()

    if has('start'):
        binding.connect(actions.get_action(names['start']).triggered, lambda *_: clicked(on_start, chart.start))
    if has('stop'):
        binding.connect(actions.get_action(names['stop']).triggered, lambda *_: clicked(on_stop, chart.stop))
    if has('pause'):
        def pause_clicked(*_) -> None:
            pausing = chart.state == running
            clicked(on_pause, chart.pause if pausing else chart.resume, pausing)
        binding.connect(actions.get_action(names['pause']).triggered, pause_clicked)
    binding.connect(chart.state_changed, lambda _state: sync())
    sync()
    return binding
