"""The lifecycle of a workflow (a scan, a sequence, an optimization...) as a QStateMachine, and actions bound to it

A state is what a chart *is* (an adjective: IDLE, RUNNING, INITIALIZED...); a transition is what moves it (a verb:
start, finish, succeed...), done by calling the chart's method of that name: ``chart.start()``. The default
:class:`WorkflowChart` has four states::

    IDLE --start--> RUNNING --pause--> PAUSED --resume--> RUNNING
    RUNNING, PAUSED --stop--> STOPPING --finish--> IDLE
    RUNNING, PAUSED --finish--> IDLE            (ended, or stopped with nothing left to wait for)

A chart is declared, not coded: a subclass declares a Qt signal ``_<transition>`` for each transition of its own (the
machine listens to it; the method ``<transition>()`` is made for it) and extends :attr:`WorkflowChart.STATES`,
:attr:`WorkflowChart.TRANSITIONS` and :attr:`WorkflowChart.PARENTS` (sub-states)::

    class CalibratedChart(WorkflowChart):
        _calibrate = Signal()
        _end_calibration = Signal()
        STATES = (*WorkflowChart.STATES, 'calibrating')
        TRANSITIONS = (*WorkflowChart.TRANSITIONS,
                       ('idle', 'calibrate', 'calibrating'), ('calibrating', 'end_calibration', 'idle'))

    chart.calibrate()

A run that needs initializations first (calibrations, a model...) requires them: each is an :class:`InitChart` of
its own, a small chart beside the workflow's, and the workflow is *ready* (Start enabled) once every one it requires
is initialized (:attr:`WorkflowChart.requires`). An initialization can require others too: it is initialized after
them, and is lost with them::

    UNINITIALIZED, FAILED --initialize--> INITIALIZING (NEW)
    INITIALIZED --initialize--> INITIALIZING (REDO: the previous one still holds)
    INITIALIZING --succeed--> INITIALIZED
    INITIALIZING --fail--> FAILED                  (nothing valid is left)
    REDO --cancel--> INITIALIZED         (cancelled, or failed keeping the previous one)
    INITIALIZING, INITIALIZED, FAILED --deinitialize--> UNINITIALIZED   (lost, or cleared)

    dark = InitChart('Dark calibration')
    wavelength = InitChart('Wavelength calibration', requires=[dark])
    workflow = WorkflowChart(requires=[dark, wavelength])

The charts are stacked rather than merged in one: N initializations would otherwise need a state for each
combination of them. :class:`StateChart` is the machinery they share.

:func:`bind_workflow_actions` binds actions to a chart from :class:`ActionRule` s: the default ones for the actions
:meth:`CustomApp.setup_workflow_actions` creates (see :class:`~pymodaq_gui.utils.custom_app.WorkFlowActions`), plus
any an app adds. Each action is enabled, and checked, from the chart's state, never by hand; a click calls the app's
slot, which may refuse, then moves the chart.

A transition is applied on the line that calls it: the state (:attr:`WorkflowChart.state`), the actions bound and the
status bar have followed it when the call returns. Called from a slot the chart runs for another transition (a
``state_changed`` listener), it is applied once that one is done, still before the outer call returns. The machine
itself starts at the event loop's next turn: until then the chart is in its initial state, and a transition called
meanwhile is applied once it has started.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, replace
from typing import Callable, Iterable, Mapping, Optional, Union

from qtpy.QtCore import QObject, Signal

from pymodaq_gui.managers.action_manager import ActionManager
from pymodaq_gui.utils.qt_statemachine import QSignalTransition, QState, QStateMachine
from pymodaq_utils.enums import StrEnum
from pymodaq_utils.logger import get_module_name, set_logger

logger = set_logger(get_module_name(__file__))

__all__ = ['ActionRule', 'InitChart', 'InitStates', 'StateChart', 'WorkflowBinding', 'WorkflowChart',
           'WorkflowStates', 'bind_init_action', 'bind_workflow_actions', 'workflow_rules']

Guards = Union[Callable[[], bool], Iterable[Callable[[], bool]], None]


class WorkflowStates(StrEnum):
    IDLE = 'idle'  #: no run: Start is enabled if the workflow is ready (see WorkflowChart.ready)
    RUNNING = 'running'
    PAUSED = 'paused'
    STOPPING = 'stopping'


class InitStates(StrEnum):
    UNINITIALIZED = 'uninitialized'
    INITIALIZING = 'initializing'  #: in one of its two sub-states:
    NEW = 'new'  #: initializing with nothing valid before (never done, or failed)
    REDO = 'redo'  #: initializing again, the previous initialization still holds meanwhile
    INITIALIZED = 'initialized'
    FAILED = 'failed'  #: the last initialization failed, nothing valid is left: it can be tried again


IDLE, RUNNING, PAUSED, STOPPING = WorkflowStates.IDLE, WorkflowStates.RUNNING, WorkflowStates.PAUSED, \
    WorkflowStates.STOPPING
UNINITIALIZED, INITIALIZING, NEW, REDO, INITIALIZED, FAILED = (
    InitStates.UNINITIALIZED, InitStates.INITIALIZING, InitStates.NEW, InitStates.REDO,
    InitStates.INITIALIZED, InitStates.FAILED)


def _transition_method(name: str) -> Callable[['StateChart'], None]:
    def transition(self: 'StateChart') -> None:
        self.trigger(name)
    transition.__name__ = name
    transition.__doc__ = f'Take the transition {name!r} (see :meth:`StateChart.trigger`)'
    return transition


class StateChart(QObject):
    """A state machine declared by :attr:`STATES`, :attr:`TRANSITIONS` and :attr:`PARENTS`; call a transition's
    method to move it (``chart.start()``). A transition not allowed from the current state does nothing.

    Each transition *name* needs a Qt signal ``_<name>``, declared on the class: the machine listens to it. A method
    *name* emitting it is made for each transition the class does not define a method for (see :meth:`trigger`).

    Signals
    -------
    state_changed(str)
        The name of each state entered (a sub-state's parent first).
    transition_taken(str, str, str)
        Each transition taken: its source state, name and target state (a declared one, not one ignored).
    """
    state_changed = Signal(str)
    transition_taken = Signal(str, str, str)

    #: every state, by name
    STATES: tuple[str, ...] = ()
    #: the state the chart starts in
    INITIAL: str = ''
    #: (source state, transition name, target state)
    TRANSITIONS: tuple[tuple[str, str, str], ...] = ()
    #: sub-state: its parent state. Entering a parent enters its first sub-state (in STATES order); a transition
    #: declared on a parent applies from any of its sub-states
    PARENTS: Mapping[str, str] = {}
    #: state: the status it shows (a :class:`~pymodaq_gui.utils.status_palette.Status` value: its colour in the
    #: status bar); a state not listed shows 'running'
    STATUS: Mapping[str, str] = {}
    #: state: its label in the status bar; a state not listed shows its name, capitalized
    LABELS: Mapping[str, str] = {}

    def __init_subclass__(cls, **kwargs) -> None:
        super().__init_subclass__(**kwargs)
        for name in dict.fromkeys(name for _, name, _ in cls.TRANSITIONS):
            if not any(name in klass.__dict__ for klass in cls.__mro__ if issubclass(klass, StateChart)):
                setattr(cls, name, _transition_method(name))

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._check_declaration()
        #: the names of its transitions
        self.transition_names: tuple[str, ...] = tuple(dict.fromkeys(name for _, name, _ in self.TRANSITIONS))
        signals = [self._signal(name) for name in self.transition_names]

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
        for source, name, target in self.TRANSITIONS:
            transition = self.states[source].addTransition(self._signal(name), self.states[target])
            transition.triggered.connect(lambda declared=(source, name, target):
                                         self.transition_taken.emit(*declared))
        self._root.setInitialState(self.states[self.INITIAL])

        # the machine starts at the event loop's next turn and ignores the signals emitted before: keep them for then
        self._started = False
        self._early: list = []
        self._held: Optional[list[str]] = None  # see _hold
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
            if not hasattr(getattr(self, f'_{name}', None), 'emit'):
                raise ValueError(f'{type(self).__name__}: no signal _{name} for the transition {name!r}')

    def _signal(self, name: str):
        return getattr(self, f'_{name}')

    def trigger(self, name: str) -> None:
        """Take the transition *name* (what its method does), if allowed from the state the chart is in: at once, or
        once the transition being applied is done (called from one of its slots), or once the machine has started"""
        if name not in self.transition_names:
            raise ValueError(f'{type(self).__name__} has no transition {name!r}')
        if self._held is not None:
            self._held.append(name)
            return
        self._signal(name).emit()

    def _hold(self) -> bool:
        """Keep the transitions triggered from now on until :meth:`_release` (a slot run before the transition of
        its click, which may end what it starts at once). False if they are already kept (by an outer call)"""
        if self._held is not None:
            return False
        self._held = []
        return True

    def _release(self, first: Optional[str] = None) -> None:
        """Trigger *first*, then the transitions kept since :meth:`_hold`, in order"""
        held, self._held = self._held or [], None
        for name in ([first] if first is not None else []) + held:
            self.trigger(name)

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
        # not once it runs: while entering its initial state (a first state_changed listener), before it tells it has
        # started, the machine takes the signals itself, and replaying them would apply them twice
        if not self._started and not self.machine.isRunning():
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

    def status(self) -> str:
        """The status of the current state (:attr:`STATUS`)"""
        return self.STATUS.get(self.state, 'running')


class WorkflowChart(StateChart):
    """The lifecycle of a workflow: IDLE, RUNNING, PAUSED, STOPPING; a subclass adds states and transitions

    Its transitions are :meth:`start`, :meth:`pause`, :meth:`resume`, :meth:`stop` and :meth:`finish`; a subclass
    adds its own.

    Signals
    -------
    state_changed(str)
        The name of each state entered (a sub-state's parent first).
    requirements_changed(str)
        The name of each state entered by one of the initializations it :attr:`requires`.
    """

    _start = Signal()
    _pause = Signal()
    _resume = Signal()
    _stop = Signal()
    _finish = Signal()
    requirements_changed = Signal(str)

    STATES = (IDLE, RUNNING, PAUSED, STOPPING)
    INITIAL = IDLE
    TRANSITIONS = (
        (IDLE, 'start', RUNNING),
        (RUNNING, 'pause', PAUSED),
        (PAUSED, 'resume', RUNNING),
        (RUNNING, 'stop', STOPPING),
        (PAUSED, 'stop', STOPPING),
        (RUNNING, 'finish', IDLE),
        (PAUSED, 'finish', IDLE),
        (STOPPING, 'finish', IDLE),
    )
    STATUS = {IDLE: 'off', RUNNING: 'running', PAUSED: 'warning', STOPPING: 'warning'}
    LABELS = {STOPPING: 'Stopping…'}

    def __init__(self, parent: Optional[QObject] = None, requires: Iterable['InitChart'] = ()) -> None:
        super().__init__(parent)
        self._requires: list[InitChart] = []
        self.requires = requires

    @property
    def requires(self) -> list['InitChart']:
        """The initializations a run needs: Start is enabled once they are all initialized (:attr:`ready`)"""
        return list(self._requires)

    @requires.setter
    def requires(self, charts: Iterable['InitChart']) -> None:
        for chart in self._requires:
            try:
                chart.state_changed.disconnect(self.requirements_changed)
            except (TypeError, RuntimeError):
                pass
        self._requires = list(charts)
        for chart in self._requires:
            chart.state_changed.connect(self.requirements_changed)
        self.requirements_changed.emit('')

    def require(self, chart: 'InitChart') -> None:
        """Add an initialization to :attr:`requires`"""
        if chart not in self._requires:
            self.requires = [*self._requires, chart]

    @property
    def ready(self) -> bool:
        """Every initialization it requires is initialized (True if it requires none)"""
        return all(chart.is_initialized for chart in self._requires)

    def missing(self) -> list['InitChart']:
        """The initializations it requires that are not initialized"""
        return [chart for chart in self._requires if not chart.is_initialized]

    def status(self) -> str:
        """The status shown. In IDLE with requirements: 'error' (orange) if one failed, 'warning' if one is
        initializing or kept after a failed attempt, 'off' if one is missing, else 'idle' (green: ready). Else the
        state's (:attr:`STATUS`)"""
        if self.state == IDLE and self._requires:
            if any(chart.is_in(FAILED) for chart in self._requires):
                return 'error'
            if any(chart.is_in(INITIALIZING) or chart.last_attempt_failed
                   for chart in self._requires):
                return 'warning'
            return 'idle' if self.ready else 'off'
        return super().status()

    def label(self, state: Optional[str] = None) -> str:
        """The label of *state* (by default the current one, with its sub-state if any). In IDLE, by default, it
        tells an initialization in progress or the ones missing (*Not ready: dark calibration failed (no lamp),
        wavelength calibration*)"""
        if state is None and self.state == IDLE and self._requires:
            busy = [chart for chart in self._requires if chart.is_in(INITIALIZING)]
            if busy:
                return f'{busy[0].title}: {busy[0].label().lower()}'
            missing = self.missing()
            if missing:
                return 'Not ready: ' + ', '.join(chart.title.lower() + (f' {chart.label().lower()}'
                                                                       if chart.is_in(FAILED) else '')
                                                 for chart in missing)
            stale = [chart for chart in self._requires if chart.last_attempt_failed]
            if stale:
                return 'Ready, ' + ', '.join(f'{chart.title.lower()}: last attempt failed'
                                             + (f' ({chart.error})' if chart.error else '') for chart in stale)
        return super().label(state)


class InitChart(StateChart):
    """An initialization a workflow needs before running (a calibration, a model, an instrument...), beside its chart

    It starts UNINITIALIZED. :meth:`initialize` goes to INITIALIZING, in its sub-state NEW, or REDO when it
    was INITIALIZED: initialized again, the previous initialization still holds meanwhile. The app then tells the
    outcome:

    - :meth:`succeed`: INITIALIZED;
    - :meth:`fail`: it failed and nothing valid is left, FAILED: shown as an error (orange), with the message; it can
      be tried again. With ``keep_previous`` (in REDO), the previous initialization still holds:
      INITIALIZED, the run allowed, shown as a warning with the message;
    - :meth:`cancel`: in REDO, cancelled: the previous initialization still holds, INITIALIZED.

    :meth:`deinitialize` goes back to UNINITIALIZED: the initialization is lost (a setting it needs changed, an
    instrument disconnected) or cleared.

    With *requires*, it can be initialized only once they all are, and it is deinitialized when one of them is
    deinitialized, fails, or succeeds again (what it was initialized from has changed; not when cancelled).
    Bind an action to it with :func:`bind_init_action` (``CustomApp.add_initialization``), and require it in the
    workflow's chart.
    """
    _initialize = Signal()
    _succeed = Signal()
    _fail = Signal()
    _cancel = Signal()
    _deinitialize = Signal()

    STATES = tuple(InitStates)
    INITIAL = UNINITIALIZED
    PARENTS = {NEW: INITIALIZING, REDO: INITIALIZING}  # entering INITIALIZING enters NEW
    TRANSITIONS = ((UNINITIALIZED, 'initialize', INITIALIZING), (FAILED, 'initialize', INITIALIZING),
                   (INITIALIZED, 'initialize', REDO),
                   # on each sub-state, not on INITIALIZING: what requires it tells a first success from a new one
                   (NEW, 'succeed', INITIALIZED), (REDO, 'succeed', INITIALIZED),
                   (INITIALIZING, 'fail', FAILED), (REDO, 'cancel', INITIALIZED),
                   (INITIALIZING, 'deinitialize', UNINITIALIZED), (INITIALIZED, 'deinitialize', UNINITIALIZED),
                   (FAILED, 'deinitialize', UNINITIALIZED))
    #: a failure is an error (orange: an operation failed, it may recover), not critical (red)
    STATUS = {UNINITIALIZED: 'off', INITIALIZING: 'warning', INITIALIZED: 'idle', FAILED: 'error'}
    LABELS = {UNINITIALIZED: 'Not initialized', INITIALIZING: 'Initializing…', REDO: 'Reinitializing…'}

    def __init__(self, title: str = 'Initialization', requires: Iterable['InitChart'] = (),
                 parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        #: its name, in the status bar
        self.title = title
        #: the message of the last failure (see :meth:`fail`), '' from the next attempt or once deinitialized
        self.error = ''
        self._kept_after_failure = False  # a failed redo kept the previous one, with or without a message
        self.state_changed.connect(self._clear_error)
        self.requires: list[InitChart] = list(requires)
        for chart in self.requires:
            chart.transition_taken.connect(self._on_required_transition)

    @property
    def is_initialized(self) -> bool:
        """It is initialized (not while it is initialized again: a run waits for the outcome)"""
        return self.is_in(INITIALIZED)

    @property
    def ready(self) -> bool:
        """Every initialization it requires is initialized: it can be initialized"""
        return all(chart.is_in(INITIALIZED) for chart in self.requires)

    def trigger(self, name: str) -> None:
        """Take the transition *name* (see :meth:`StateChart.trigger`). ``initialize`` is taken once every
        initialization it requires is initialized (:attr:`ready`): before, however it is called (:meth:`initialize`,
        its action, its name), nothing is done and a warning is logged"""
        if name == 'initialize' and not self.ready:
            logger.warning(f'{self.title} not initialized: it requires '
                           + ', '.join(chart.title.lower() for chart in self.requires if not chart.is_in(INITIALIZED)))
            return
        super().trigger(name)

    def fail(self, message: str = '', keep_previous: bool = False) -> None:
        """The initialization failed, with *message* (its label, the status bar).

        By default nothing valid is left: FAILED, and the workflow cannot run. With *keep_previous*, in
        REDO, the app tells the previous initialization still holds: back to INITIALIZED, the run allowed,
        but shown as a warning (*Initialized, last attempt failed (message)*) until it is initialized again. Called
        when not INITIALIZING (a late report of an attempt already over), it does nothing.
        """
        if not self.is_in(INITIALIZING):
            return  # a late report: that attempt is over (succeeded, cancelled...), nothing failed now
        self.error = message
        keep = keep_previous and self.is_in(REDO)
        self._kept_after_failure = keep
        self.trigger('cancel' if keep else 'fail')

    @property
    def last_attempt_failed(self) -> bool:
        """INITIALIZED, but the last attempt to initialize it again failed (see :meth:`fail`)"""
        return self.is_in(INITIALIZED) and self._kept_after_failure

    def _clear_error(self, state: str) -> None:
        if state in (INITIALIZING, UNINITIALIZED):  # a new attempt, or nothing left
            self.error = ''
            self._kept_after_failure = False

    def status(self) -> str:
        """The state's status (:attr:`STATUS`), 'warning' when INITIALIZED after a failed attempt"""
        return 'warning' if self.last_attempt_failed else super().status()

    def label(self, state: Optional[str] = None) -> str:
        """The label of *state* (by default the current one: *Initializing…* or *Reinitializing…* while
        initializing), with the message of :meth:`fail`"""
        if state is None:
            if self.last_attempt_failed:
                return 'Initialized, last attempt failed' + (f' ({self.error})' if self.error else '')
            state = REDO if self.is_in(REDO) else self.state
        if state == FAILED:
            return f'Failed ({self.error})' if self.error else 'Failed'
        return super().label(INITIALIZING if state == NEW else state)

    def _on_required_transition(self, source: str, name: str, _target: str) -> None:
        if name in ('deinitialize', 'fail') or (source == REDO and name == 'succeed'):
            self.deinitialize()  # what it was initialized from is lost, or has changed (not if cancelled)


@dataclass(frozen=True)
class ActionRule:
    """How an action follows a chart, and what a click on it does

    Attributes
    ----------
    enabled_in: the states in which the action is enabled (and every *guards* returns True)
    transition: the chart's transition a click takes, after *slot*; None: the click moves nothing
    slot: called on a click, before *transition*; returning False refuses the click
    checked_in: the states in which the action is checked (it is made checkable when bound)
    toggle: a click checks or unchecks (Pause): it calls ``slot(checking)``, checking when the chart is not in
        *checked_in*, and takes *transition* when checking, *uncheck_transition* when unchecking
    uncheck_transition: see *toggle*
    filled_in: the states in which the action's icon is shown filled, in its colour even when disabled: its work is
        on (see :meth:`~pymodaq_gui.managers.action_manager.QAction.set_filled`)
    guards: callables that must all return True for the action to be enabled
    """
    enabled_in: tuple[str, ...] = ()
    transition: Optional[str] = None
    slot: Optional[Callable[..., Optional[bool]]] = None
    checked_in: tuple[str, ...] = ()
    toggle: bool = False
    uncheck_transition: Optional[str] = None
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

    :func:`bind_workflow_actions` adds to Start's guards that the chart is ready (:attr:`WorkflowChart.ready`).
    """
    return {
        'start': ActionRule(enabled_in=(IDLE,), transition='start', slot=on_start, guards=start_guards,
                            filled_in=(RUNNING, PAUSED, STOPPING)),
        'stop': ActionRule(enabled_in=(RUNNING, PAUSED), transition='stop', slot=on_stop),
        'pause': ActionRule(enabled_in=(RUNNING, PAUSED), transition='pause', slot=on_pause, checked_in=(PAUSED,),
                            toggle=True, uncheck_transition='resume'),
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


def _guard_tuple(guards: Guards) -> tuple[Callable[[], bool], ...]:
    """*guards* as a tuple, read once: a generator would be used up by the first check"""
    if guards is None:
        return ()
    return (guards,) if callable(guards) else tuple(guards)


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
    *start_guards*); a :class:`WorkflowChart` adds to Start's guards that it is ready (every initialization it
    requires is initialized), and the actions follow its requirements too.

    *rules* adds or changes some, by key: an :class:`ActionRule` replaces the rule, a dict changes
    only the fields it names (``{'start': dict(enabled_in=('idle', 'calibrating'))}``), None drops it. An action
    *actions* lacks is skipped; *names* maps a key to another action name. Start's guards are kept whatever its rule:
    the chart is ready, and every *start_guards*; a rule's own guards are checked on top.

    With *move_chart* False, a click on Start, Stop or Pause only calls the slot, which moves the chart itself (a
    worker running the lifecycle); the rules given in *rules* still take their transition.
    """
    # Start's guards, whatever its rule: kept apart, so that a rule given in *rules* cannot drop them
    start_guards = _guard_tuple(start_guards)
    if isinstance(chart, WorkflowChart):
        start_guards = (lambda: chart.ready, *start_guards)
    defaults = workflow_rules(on_start, on_stop, on_pause)
    if not move_chart:
        defaults = {key: replace(rule, transition=None, uncheck_transition=None) for key, rule in defaults.items()}
    rules = _merge_rules(defaults, rules)
    names = {key: names[key] if names and key in names else key for key in rules}
    bound = {key: replace(rule, guards=(*(start_guards if key == 'start' else ()), *_guard_tuple(rule.guards)))
             for key, rule in rules.items() if actions.has_action(names[key])}
    for key, rule in bound.items():  # an action the app lacks is skipped first: a shared rule map can be given
        for name in (rule.transition, rule.uncheck_transition):
            if name is not None and name not in chart.transition_names:
                raise ValueError(f'rule {key!r}: {type(chart).__name__} has no transition {name!r}')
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
            args, transition = (checking,), rule.transition if checking else rule.uncheck_transition
        else:
            args, transition = (), rule.transition
        # what the slot triggers (a run done at once: finish) is applied after the click's transition; a slot of a
        # rule that moves nothing (a worker running the lifecycle) moves the chart as it goes
        holding = transition is not None and chart._hold()
        try:
            accepted = rule.slot is None or rule.slot(*args) is not False
        except BaseException:
            if holding:
                chart._release()
            raise
        if holding:
            chart._release(transition if accepted else None)
        elif accepted and transition is not None:
            chart.trigger(transition)
        if not accepted:
            sync()  # refused: show the chart's state again (a checkable action already toggled)

    for key, rule in bound.items():
        binding.connect(actions.get_action(names[key]).triggered, lambda *_, rule=rule: clicked(rule))
    binding.connect(chart.state_changed, lambda _state: sync())
    if isinstance(chart, WorkflowChart):
        binding.connect(chart.requirements_changed, lambda _state: sync())
    sync()
    return binding


def bind_init_action(actions: ActionManager, init: InitChart, action_name: str,
                     on_initialize: Optional[Callable[[], object]] = None,
                     workflow: Optional[StateChart] = None, toggle: bool = False,
                     on_deinitialize: Optional[Callable[[], object]] = None) -> WorkflowBinding:
    """Bind the action *action_name* of *actions* to the initialization *init*

    The action is enabled when *init* is not initialized, failed (to try again) or initialized, every initialization it
    requires is initialized, and *workflow* (the chart of the run, if given) is IDLE: no initialization during a run.
    Clicked once initialized, it initializes again (a calibration), or, with *toggle*, it deinitializes (an instrument:
    connect, disconnect). It shows the initialization's state: checked (made checkable) while there is a valid one
    (INITIALIZED, or REDO: the previous one still holds), its icon filled while initializing, and its tooltip
    ends with the state's label. *on_initialize()* is called once *init* has entered NEW or REDO (from the
    action or not), so the outcome it tells is applied after: it can read which one it is in, and call ``succeed()``,
    ``fail(message)`` or ``cancel()`` on *init*, right away or later. *on_deinitialize()* is called once *init* has left
    a valid initialization (INITIALIZED, or the previous one in REDO) for UNINITIALIZED (from the action, the app, or
    a required initialization lost) or FAILED (a redo failed without keeping the previous one): close what was opened.
    """
    action = actions.get_action(action_name)
    action.setCheckable(True)
    tip = action.property('init_base_tooltip')  # bound again (a new workflow chart): not the tooltip with its state
    if tip is None:
        tip = action.toolTip()
        action.setProperty('init_base_tooltip', tip)

    def sync() -> None:
        actions.set_action_enabled(action_name, init.is_in(UNINITIALIZED, FAILED, INITIALIZED) and init.ready
                                   and (workflow is None or workflow.is_in(IDLE)))
        actions.set_action_checked(action_name, init.is_in(INITIALIZED, REDO))
        if hasattr(action, 'set_filled'):
            action.set_filled(init.is_in(INITIALIZING))
        action.setToolTip(f'{tip} ({init.label().lower()})' if tip else init.label())

    def clicked() -> None:
        sync()  # a click toggled the check: the state shows it, not the click
        init.deinitialize() if toggle and init.is_in(INITIALIZED) else init.initialize()

    binding = WorkflowBinding(sync)
    binding.connect(action.triggered, lambda *_: clicked())
    for chart in (init, *init.requires, *([workflow] if workflow is not None else [])):
        binding.connect(chart.state_changed, lambda _state: sync())
    if on_initialize is not None:
        # once in the sub-state, not on the click: the outcome it tells is applied after the initialize transition
        binding.connect(init.state_changed,
                        lambda state: on_initialize() if state in (NEW, REDO) else None)
    if on_deinitialize is not None:
        held = [init.is_in(INITIALIZED, REDO)]  # an initialization holds: INITIALIZED, or in REDO the previous one

        def entered(state: str) -> None:
            if state in (UNINITIALIZED, FAILED) and held[0]:
                on_deinitialize()  # once in the state, as on_initialize once in its sub-state
            if state in (INITIALIZED, REDO):
                held[0] = True
            elif state in (UNINITIALIZED, NEW, FAILED):
                held[0] = False

        binding.connect(init.state_changed, entered)
    sync()
    return binding
