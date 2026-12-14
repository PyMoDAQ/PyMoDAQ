"""The lifecycle of a workflow (a scan, a sequence, an optimization...) as a QStateMachine, and actions bound to it

The default :class:`WorkflowChart` has four states::

    IDLE --start--> RUNNING --pause--> PAUSED --resume--> RUNNING
    RUNNING, PAUSED --stop--> STOPPING --finished--> IDLE
    RUNNING, PAUSED --finished--> IDLE          (ended, or stopped with nothing left to wait for)

A chart is declared, not coded: a subclass adds its transition signals and extends :attr:`WorkflowChart.STATES`,
:attr:`WorkflowChart.TRANSITIONS` and :attr:`WorkflowChart.PARENTS` (sub-states)::

    class CalibratedChart(WorkflowChart):
        calibrate = Signal()
        calibrated = Signal()
        STATES = (*WorkflowChart.STATES, 'calibrating')
        TRANSITIONS = (*WorkflowChart.TRANSITIONS,
                       ('idle', 'calibrate', 'calibrating'), ('calibrating', 'calibrated', 'idle'))

:func:`bind_workflow_actions` binds actions to a chart from :class:`ActionRule` s: the default ones for the actions
:meth:`CustomApp.setup_workflow_actions` creates (see :class:`~pymodaq_gui.utils.custom_app.WorkFlowActions`), plus
any an app adds. Each action is enabled, and checked, from the chart's state, never by hand; a click calls the app's
slot, which may refuse, then moves the chart.

Transitions are processed by the Qt event loop: the state changes once control returns to it, not on the line that
emits. Reading the state (:attr:`WorkflowChart.state`) is always current. The machine itself starts at the event loop's
next turn: until then the chart is in its initial state, and a transition emitted meanwhile is applied once it has
started.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, replace
from typing import Callable, Iterable, Mapping, Optional, Union

from qtpy.QtCore import QObject, Signal

from pymodaq_gui.managers.action_manager import ActionManager
from pymodaq_gui.utils.qt_statemachine import QSignalTransition, QState, QStateMachine
from pymodaq_utils.enums import StrEnum

__all__ = ['ActionRule', 'WorkflowBinding', 'WorkflowChart', 'WorkflowStates', 'bind_workflow_actions',
           'workflow_rules']

Guards = Union[Callable[[], bool], Iterable[Callable[[], bool]], None]


class WorkflowStates(StrEnum):
    IDLE = 'idle'
    RUNNING = 'running'
    PAUSED = 'paused'
    STOPPING = 'stopping'


IDLE, RUNNING, PAUSED, STOPPING = WorkflowStates.IDLE, WorkflowStates.RUNNING, WorkflowStates.PAUSED, \
    WorkflowStates.STOPPING


class WorkflowChart(QObject):
    """A state machine declared by :attr:`STATES`, :attr:`TRANSITIONS` and :attr:`PARENTS`; emit a transition signal
    to move it

    Signals
    -------
    start, pause, resume, stop, finished
        The default transitions; one not allowed from the current state does nothing. A subclass adds its own.
    state_changed(str)
        The name of each state entered (a sub-state's parent first).
    """

    start = Signal()
    pause = Signal()
    resume = Signal()
    stop = Signal()
    finished = Signal()
    state_changed = Signal(str)

    #: every state, by name
    STATES: tuple[str, ...] = tuple(WorkflowStates)
    #: the state the chart starts in
    INITIAL: str = IDLE
    #: (source state, transition signal name, target state)
    TRANSITIONS: tuple[tuple[str, str, str], ...] = (
        (IDLE, 'start', RUNNING),
        (RUNNING, 'pause', PAUSED),
        (PAUSED, 'resume', RUNNING),
        (RUNNING, 'stop', STOPPING),
        (PAUSED, 'stop', STOPPING),
        (RUNNING, 'finished', IDLE),
        (PAUSED, 'finished', IDLE),
        (STOPPING, 'finished', IDLE),
    )
    #: sub-state: its parent state. Entering a parent enters its first sub-state (in STATES order); a transition
    #: declared on a parent applies from any of its sub-states
    PARENTS: Mapping[str, str] = {}
    #: state: the status it shows (a :class:`~pymodaq_gui.utils.status_palette.Status` value: its colour in the
    #: status bar); a state not listed shows 'running'
    STATUS: Mapping[str, str] = {IDLE: 'off', RUNNING: 'running', PAUSED: 'warning', STOPPING: 'warning'}
    #: state: its label in the status bar; a state not listed shows its name, capitalized
    LABELS: Mapping[str, str] = {STOPPING: 'Stopping…'}

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._check_declaration()
        self.signal_names: tuple[str, ...] = tuple(dict.fromkeys(name for _, name, _ in self.TRANSITIONS))
        signals = [getattr(self, name) for name in self.signal_names]

        self.machine = QStateMachine(self)
        # the states sit in one that is always active, with a transition doing nothing on each signal: the machine
        # then always listens to every signal, queues them in order and applies each from the state it is in when it
        # gets to it (a state only listens to its own transitions: a pause emitted right after a start, still in IDLE,
        # would be lost)
        self._root = QState()
        self.machine.addState(self._root)
        self.machine.setInitialState(self._root)
        self._ignored: list[QSignalTransition] = []
        for signal in signals:
            ignored = QSignalTransition(signal)
            self._root.addTransition(ignored)  # no target: consumed, nothing changes
            self._ignored.append(ignored)

        self.states: dict[str, QState] = {}
        for name in self.STATES:
            self._make_state(name)
        for name in self.STATES:
            children = self.children_of(name)
            if children:
                self.states[name].setInitialState(self.states[children[0]])
        for source, signal_name, target in self.TRANSITIONS:
            self.states[source].addTransition(getattr(self, signal_name), self.states[target])
        self._root.setInitialState(self.states[self.INITIAL])

        # the machine starts at the event loop's next turn and ignores the signals emitted before: keep them for then
        self._started = False
        self._early: list = []
        for signal in signals:
            signal.connect(lambda signal=signal: self._keep_early(signal))
        self.machine.started.connect(self._on_machine_started)
        self.machine.start()

    def _check_declaration(self) -> None:
        states = set(self.STATES)
        unknown = ({self.INITIAL} | {s for source, _, target in self.TRANSITIONS for s in (source, target)}
                   | set(self.PARENTS) | set(self.PARENTS.values())) - states
        if unknown:
            raise ValueError(f'{type(self).__name__}: states not in STATES: {sorted(unknown)}')
        for _, name, _ in self.TRANSITIONS:
            if not hasattr(getattr(self, name, None), 'emit'):
                raise ValueError(f'{type(self).__name__}: no transition signal named {name!r}')

    def _make_state(self, name: str) -> QState:
        if name not in self.states:
            parent = self._make_state(self.PARENTS[name]) if name in self.PARENTS else self._root
            state = QState(parent)
            state.setObjectName(name)
            state.entered.connect(lambda name=name: self.state_changed.emit(name))
            self.states[name] = state
        return self.states[name]

    def children_of(self, name: str) -> list[str]:
        """The sub-states of *name*, in STATES order"""
        return [state for state in self.STATES if self.PARENTS.get(state) == name]

    def _keep_early(self, signal) -> None:
        if not self._started:
            self._early.append(signal)

    def _on_machine_started(self) -> None:
        self._started = True
        early, self._early = self._early, []
        for signal in early:
            signal.emit()

    def active_states(self) -> set[str]:
        """Every active state: the top-level one and, if any, its active sub-states"""
        if not self._started:  # the initial state and its first sub-states, as the machine will enter them
            active, name = set(), self.INITIAL
            while name is not None:
                active.add(name)
                children = self.children_of(name)
                name = children[0] if children else None
            return active
        configuration = self.machine.configuration()
        return {name for name, state in self.states.items() if state in configuration}

    @property
    def state(self) -> Optional[str]:
        """The active top-level state (the initial one until the machine has started, at the event loop's next turn)"""
        for name in self.active_states():
            if name not in self.PARENTS:
                return name
        return None

    @property
    def substate(self) -> Optional[str]:
        """The deepest active state: :attr:`state` itself when it has no sub-states"""
        active = self.active_states()
        for name in active:
            if not any(child in active for child in self.children_of(name)):
                return name
        return None

    def label(self, state: Optional[str] = None) -> str:
        """The label of *state* (by default the current one, with its sub-state if any)"""
        if state is None:
            state, substate = self.state, self.substate
            if state is None:
                return ''
            if substate != state:
                return f'{self.label(state)}: {self.label(substate).lower()}'
        return self.LABELS.get(state, state.replace('_', ' ').capitalize())

    def is_in(self, *states: str) -> bool:
        """True if any of *states* is active (a parent is active with any of its sub-states)"""
        return bool(self.active_states().intersection(states))


@dataclass(frozen=True)
class ActionRule:
    """How an action follows a chart, and what a click on it does

    Attributes
    ----------
    enabled_in: the states in which the action is enabled (and every *guards* returns True)
    signal: the chart's transition signal a click emits, after *slot*; None: the click moves nothing
    slot: called on a click, before *signal*; returning False refuses the click
    checked_in: the states in which the action is checked (it is made checkable when bound)
    toggle: a click checks or unchecks (Pause): it calls ``slot(checking)``, checking when the chart is not in
        *checked_in*, and emits *signal* when checking, *uncheck_signal* when unchecking
    uncheck_signal: see *toggle*
    filled_in: the states in which the action's icon is shown filled, in its colour even when disabled: its work is
        on (see :meth:`~pymodaq_gui.managers.action_manager.QAction.set_filled`)
    guards: callables that must all return True for the action to be enabled
    """
    enabled_in: tuple[str, ...] = ()
    signal: Optional[str] = None
    slot: Optional[Callable[..., Optional[bool]]] = None
    checked_in: tuple[str, ...] = ()
    toggle: bool = False
    uncheck_signal: Optional[str] = None
    filled_in: tuple[str, ...] = ()
    guards: Guards = None


def workflow_rules(on_start: Optional[Callable[[], Optional[bool]]] = None,
                   on_stop: Optional[Callable[[], Optional[bool]]] = None,
                   on_pause: Optional[Callable[[bool], Optional[bool]]] = None,
                   start_guards: Guards = None) -> dict[str, ActionRule]:
    """The rules of the workflow actions (keyed by :class:`WorkFlowActions` value) on the default chart

    - start: enabled in IDLE when every *start_guards* is True, its icon filled while a run is on (RUNNING, PAUSED,
      STOPPING); a click calls *on_start()* then emits ``start``.
    - stop: enabled in RUNNING and PAUSED; a click calls *on_stop()* then emits ``stop``.
    - pause: enabled in RUNNING and PAUSED, checked in PAUSED; a click calls *on_pause(pausing)* then emits ``pause``
      or ``resume``.
    - log: enabled in IDLE only.
    """
    return {
        'start': ActionRule(enabled_in=(IDLE,), signal='start', slot=on_start, guards=start_guards,
                            filled_in=(RUNNING, PAUSED, STOPPING)),
        'stop': ActionRule(enabled_in=(RUNNING, PAUSED), signal='stop', slot=on_stop),
        'pause': ActionRule(enabled_in=(RUNNING, PAUSED), signal='pause', slot=on_pause, checked_in=(PAUSED,),
                            toggle=True, uncheck_signal='resume'),
        'log': ActionRule(enabled_in=(IDLE,)),
    }


RuleUpdate = Union[ActionRule, Mapping[str, object], None]


def _merge_rules(rules: dict[str, ActionRule], updates: Optional[Mapping[str, RuleUpdate]]) -> dict[str, ActionRule]:
    rule_fields = {field.name for field in fields(ActionRule)}
    for key, update in (updates or {}).items():
        if update is None:
            rules.pop(key, None)
        elif isinstance(update, ActionRule):
            rules[key] = update
        else:
            unknown = set(update) - rule_fields
            if unknown:
                raise ValueError(f'ActionRule has no field {sorted(unknown)}')
            rules[key] = replace(rules.get(key, ActionRule()), **update)
    return rules


class WorkflowBinding:
    """What :func:`bind_workflow_actions` wired: :meth:`resync` recomputes the actions now (a guard's input changed
    with no transition), :meth:`unbind` disconnects it all"""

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
                          names: Optional[Mapping[str, str]] = None,
                          move_chart: bool = True,
                          rules: Optional[Mapping[str, RuleUpdate]] = None) -> WorkflowBinding:
    """Bind the actions of *actions* to *chart*

    The workflow actions follow :func:`workflow_rules` (built from *on_start*, *on_stop*, *on_pause* and
    *start_guards*). *rules* adds or changes some, by key: an :class:`ActionRule` replaces the rule, a dict changes
    only the fields it names (``{'start': dict(enabled_in=('idle', 'calibrated'))}``), None drops it. An action
    *actions* lacks is skipped; *names* maps a key to another action name.

    With *move_chart* False, a click on Start, Stop or Pause only calls the slot, which moves the chart itself (a
    worker running the lifecycle); the rules given in *rules* still emit their signal.
    """
    defaults = workflow_rules(on_start, on_stop, on_pause, start_guards)
    if not move_chart:
        defaults = {key: replace(rule, signal=None, uncheck_signal=None) for key, rule in defaults.items()}
    rules = _merge_rules(defaults, rules)
    for key, rule in rules.items():
        for signal_name in (rule.signal, rule.uncheck_signal):
            if signal_name is not None and signal_name not in chart.signal_names:
                raise ValueError(f'rule {key!r}: {type(chart).__name__} has no transition {signal_name!r}')
    names = {key: names[key] if names and key in names else key for key in rules}
    bound = {key: rule for key, rule in rules.items() if actions.has_action(names[key])}
    for key, rule in bound.items():
        if rule.checked_in:
            actions.get_action(names[key]).setCheckable(True)

    def sync() -> None:
        for key, rule in bound.items():
            actions.set_action_enabled(names[key], chart.is_in(*rule.enabled_in) and _guards_ok(rule.guards))
            if rule.checked_in:
                actions.set_action_checked(names[key], chart.is_in(*rule.checked_in))
            if rule.filled_in:
                action = actions.get_action(names[key])
                if hasattr(action, 'set_filled'):
                    action.set_filled(chart.is_in(*rule.filled_in))

    binding = WorkflowBinding(sync)

    def clicked(rule: ActionRule) -> None:
        if rule.toggle:
            checking = not chart.is_in(*rule.checked_in)
            args, signal_name = (checking,), rule.signal if checking else rule.uncheck_signal
        else:
            args, signal_name = (), rule.signal
        if rule.slot is not None and rule.slot(*args) is False:
            sync()  # refused: show the chart's state again (a checkable action already toggled)
            return
        if signal_name is not None:
            getattr(chart, signal_name).emit()

    for key, rule in bound.items():
        binding.connect(actions.get_action(names[key]).triggered, lambda *_, rule=rule: clicked(rule))
    binding.connect(chart.state_changed, lambda _state: sync())
    sync()
    return binding
