import pytest
from qtpy import QtWidgets
from qtpy.QtCore import Signal

from pymodaq_gui.managers.action_manager import ActionManager
from pymodaq_gui.managers.workflow_chart import ActionRule, WorkflowChart, WorkflowStates, bind_workflow_actions
from pymodaq_gui.utils.styling import ThemeColor

IDLE, RUNNING, PAUSED, STOPPING = (WorkflowStates.IDLE, WorkflowStates.RUNNING, WorkflowStates.PAUSED,
                                   WorkflowStates.STOPPING)


@pytest.fixture
def chart(qtbot):
    chart = WorkflowChart()
    qtbot.waitUntil(lambda: chart.state == IDLE, timeout=2000)
    yield chart
    chart.machine.stop()


@pytest.fixture
def actions(qtbot):
    manager = ActionManager(toolbar=QtWidgets.QToolBar(), menu=QtWidgets.QMenu())
    qtbot.addWidget(manager.toolbar)
    for name in ('start', 'stop', 'log'):
        manager.add_action(name, name.title())
    manager.add_action('pause', 'Pause', checkable=True)
    return manager


def move(qtbot, chart, transition, state):
    """Take *transition* and wait for *state*: the top-level state, or a sub-state"""
    transition()
    qtbot.waitUntil(lambda: state in (chart.state, chart.substate), timeout=2000)


def enabled(actions):
    return {name for name in ('start', 'stop', 'pause', 'log') if actions.is_action_enabled(name)}


class TestWorkflowChart:
    def test_it_starts_idle_and_goes_round(self, qtbot, chart):
        move(qtbot, chart, chart.start, RUNNING)
        move(qtbot, chart, chart.pause, PAUSED)
        move(qtbot, chart, chart.resume, RUNNING)
        move(qtbot, chart, chart.stop, STOPPING)
        move(qtbot, chart, chart.finish, IDLE)

    @pytest.mark.parametrize('before', [RUNNING, PAUSED])
    def test_finished_goes_back_to_idle_without_stopping(self, qtbot, chart, before):
        move(qtbot, chart, chart.start, RUNNING)
        if before == PAUSED:
            move(qtbot, chart, chart.pause, PAUSED)
        move(qtbot, chart, chart.finish, IDLE)

    def test_a_transition_not_allowed_does_nothing(self, qtbot, chart):
        chart.pause()
        chart.stop()
        qtbot.wait(20)
        assert chart.state == IDLE

    def test_it_is_idle_before_the_event_loop_turns(self, qtbot):
        chart = WorkflowChart()
        assert chart.state == IDLE
        chart.machine.stop()

    def test_a_transition_emitted_before_the_machine_started_is_applied(self, qtbot):
        chart = WorkflowChart()
        chart.start()
        chart.pause()
        qtbot.waitUntil(lambda: chart.state == PAUSED, timeout=2000)
        chart.machine.stop()

    def test_transitions_before_the_machine_started_are_applied_in_order(self, qtbot):
        chart = WorkflowChart()
        chart.pause()  # not allowed from IDLE: ignored, it does not hold the start back
        chart.start()
        qtbot.waitUntil(lambda: chart.state == RUNNING, timeout=2000)
        qtbot.wait(20)
        assert chart.state == RUNNING
        chart.machine.stop()

    def test_transitions_called_while_the_machine_starts_are_applied_once(self, qtbot):
        """Called from the first state_changed (the machine is entering its initial state): Qt takes them already"""
        chart = WorkflowChart()
        taken = []
        chart.transition_taken.connect(lambda source, name, target: taken.append(name))

        def on_state(state):
            if state == IDLE and not taken:
                chart.start()
                chart.finish()

        chart.state_changed.connect(on_state)
        qtbot.waitUntil(lambda: taken[-1:] == ['finish'], timeout=2000)
        qtbot.wait(50)
        assert taken == ['start', 'finish']
        chart.machine.stop()

    def test_actions_bound_at_once_show_idle(self, qtbot, actions):
        chart = WorkflowChart()
        bind_workflow_actions(actions, chart)
        assert actions.is_action_enabled('start') and not actions.is_action_enabled('stop')
        chart.machine.stop()

    def test_transitions_emitted_back_to_back_are_all_applied(self, qtbot, chart):
        chart.start()
        chart.pause()  # still IDLE: start is not processed yet
        qtbot.waitUntil(lambda: chart.state == PAUSED, timeout=2000)

    def test_state_changed_tells_each_state_entered(self, qtbot, chart):
        seen = []
        chart.state_changed.connect(seen.append)
        move(qtbot, chart, chart.start, RUNNING)
        move(qtbot, chart, chart.stop, STOPPING)
        assert seen == ['running', 'stopping']


class TestBindWorkflowActions:
    def test_the_actions_follow_the_state(self, qtbot, chart, actions):
        bind_workflow_actions(actions, chart)
        assert enabled(actions) == {'start', 'log'}
        move(qtbot, chart, chart.start, RUNNING)
        assert enabled(actions) == {'stop', 'pause'} and not actions.is_action_checked('pause')
        move(qtbot, chart, chart.pause, PAUSED)
        assert enabled(actions) == {'stop', 'pause'} and actions.is_action_checked('pause')
        move(qtbot, chart, chart.stop, STOPPING)
        assert enabled(actions) == set() and not actions.is_action_checked('pause')
        move(qtbot, chart, chart.finish, IDLE)
        assert enabled(actions) == {'start', 'log'}

    def test_clicks_call_the_slots_then_move_the_chart(self, qtbot, chart, actions):
        calls = []
        bind_workflow_actions(actions, chart, on_start=lambda: calls.append('start'),
                              on_stop=lambda: calls.append('stop'),
                              on_pause=lambda paused: calls.append(('pause', paused)))
        actions.get_action('start').trigger()
        qtbot.waitUntil(lambda: chart.state == RUNNING, timeout=2000)
        actions.get_action('pause').trigger()
        qtbot.waitUntil(lambda: chart.state == PAUSED, timeout=2000)
        actions.get_action('pause').trigger()
        qtbot.waitUntil(lambda: chart.state == RUNNING, timeout=2000)
        actions.get_action('stop').trigger()
        qtbot.waitUntil(lambda: chart.state == STOPPING, timeout=2000)
        assert calls == ['start', ('pause', True), ('pause', False), 'stop']

    def test_a_run_ended_within_its_start_slot_goes_back_to_idle(self, qtbot, chart, actions):
        entered = []
        chart.state_changed.connect(entered.append)
        bind_workflow_actions(actions, chart, on_start=chart.finish)  # done at once: ended before start is taken
        actions.get_action('start').trigger()
        qtbot.waitUntil(lambda: entered == [RUNNING, IDLE], timeout=2000)
        assert actions.is_action_enabled('start')

    def test_a_refused_start_still_applies_what_its_slot_asked(self, qtbot, chart, actions):
        calls = []
        chart.transition_taken.connect(lambda source, name, target: calls.append(name))
        bind_workflow_actions(actions, chart, on_start=lambda: chart.start() or False)
        actions.get_action('start').trigger()  # refused, but the slot started the chart itself
        qtbot.waitUntil(lambda: chart.state == RUNNING, timeout=2000)
        assert calls == ['start']

    def test_a_slot_returning_false_refuses_the_click(self, qtbot, chart, actions):
        bind_workflow_actions(actions, chart, on_start=lambda: None, on_pause=lambda paused: False)
        actions.get_action('start').trigger()
        qtbot.waitUntil(lambda: chart.state == RUNNING, timeout=2000)
        actions.get_action('pause').trigger()  # toggles the checkable action, then refused
        qtbot.wait(20)
        assert chart.state == RUNNING and not actions.is_action_checked('pause')

    def test_start_is_filled_while_a_run_is_on(self, qtbot, chart):
        manager = ActionManager(toolbar=QtWidgets.QToolBar(), menu=QtWidgets.QMenu())
        qtbot.addWidget(manager.toolbar)
        manager.add_action('start', 'Start', 'motion_play', icon_color=ThemeColor.GREEN)
        start = manager.get_action('start')
        bind_workflow_actions(manager, chart)
        assert not start.is_filled() and not start.isCheckable()
        for signal, state in ((chart.start, RUNNING), (chart.pause, PAUSED), (chart.stop, STOPPING)):
            move(qtbot, chart, signal, state)
            assert start.is_filled(), state
        move(qtbot, chart, chart.finish, IDLE)
        assert not start.is_filled()

    def test_checked_in_makes_the_action_checkable(self, qtbot, chart, actions):
        bind_workflow_actions(actions, chart, rules={'log': dict(checked_in=(RUNNING,))})
        assert actions.get_action('log').isCheckable() and not actions.is_action_checked('log')
        move(qtbot, chart, chart.start, RUNNING)
        assert actions.is_action_checked('log')

    def test_start_guards_gate_start_and_resync_reads_them_again(self, qtbot, chart, actions):
        ready = []
        binding = bind_workflow_actions(actions, chart, start_guards=lambda: bool(ready))
        assert not actions.is_action_enabled('start')
        ready.append(True)
        binding.resync()
        assert actions.is_action_enabled('start')

    def test_unbind_lets_the_actions_be(self, qtbot, chart, actions):
        binding = bind_workflow_actions(actions, chart)
        binding.unbind()
        actions.get_action('start').trigger()
        qtbot.wait(20)
        assert chart.state == IDLE

    def test_an_action_the_manager_lacks_is_skipped(self, qtbot, chart):
        manager = ActionManager(toolbar=QtWidgets.QToolBar(), menu=QtWidgets.QMenu())
        qtbot.addWidget(manager.toolbar)
        manager.add_action('start', 'Start')
        bind_workflow_actions(manager, chart)
        move(qtbot, chart, chart.start, RUNNING)
        assert not manager.is_action_enabled('start')

    def test_without_move_chart_a_click_only_calls_the_slot(self, qtbot, chart, actions):
        bind_workflow_actions(actions, chart, on_start=lambda: chart.start(), on_stop=lambda: None,
                              move_chart=False)
        actions.get_action('start').trigger()
        qtbot.waitUntil(lambda: chart.state == RUNNING, timeout=2000)
        actions.get_action('stop').trigger()  # its slot does not move the chart
        qtbot.wait(20)
        assert chart.state == RUNNING


class CalibratedChart(WorkflowChart):
    """A chart of one's own: one more state and its two transitions"""
    _calibrate = Signal()
    _end_calibration = Signal()
    STATES = (*WorkflowChart.STATES, 'calibrating')
    TRANSITIONS = (*WorkflowChart.TRANSITIONS,
                   (IDLE, 'calibrate', 'calibrating'), ('calibrating', 'end_calibration', IDLE))


class PhasedChart(WorkflowChart):
    """RUNNING split into sub-states: the transitions declared on RUNNING apply from either"""
    _acquire = Signal()
    STATES = (*WorkflowChart.STATES, 'moving', 'acquiring')
    PARENTS = {'moving': RUNNING, 'acquiring': RUNNING}
    TRANSITIONS = (*WorkflowChart.TRANSITIONS, ('moving', 'acquire', 'acquiring'))


def make(qtbot, chart_class):
    chart = chart_class()
    qtbot.waitUntil(lambda: chart._started, timeout=2000)
    return chart


class TestChartsOfOnesOwn:
    def test_a_new_state_and_its_transitions(self, qtbot):
        chart = make(qtbot, CalibratedChart)
        move(qtbot, chart, chart.calibrate, 'calibrating')
        chart.start()  # not allowed from calibrating
        move(qtbot, chart, chart.end_calibration, IDLE)
        chart.machine.stop()

    def test_new_transitions_back_to_back_and_before_start_are_all_applied(self, qtbot):
        chart = CalibratedChart()
        chart.calibrate()
        chart.end_calibration()
        chart.start()
        qtbot.waitUntil(lambda: chart.state == RUNNING, timeout=2000)
        chart.machine.stop()

    def test_sub_states(self, qtbot):
        chart = make(qtbot, PhasedChart)
        move(qtbot, chart, chart.start, RUNNING)
        assert chart.substate == 'moving' and chart.is_in(RUNNING, 'nothing')
        chart.acquire()
        qtbot.waitUntil(lambda: chart.substate == 'acquiring', timeout=2000)
        assert chart.state == RUNNING
        move(qtbot, chart, chart.pause, PAUSED)  # declared on RUNNING
        assert chart.substate == PAUSED
        chart.machine.stop()

    def test_the_actions_see_running_in_a_sub_state(self, qtbot, actions):
        chart = make(qtbot, PhasedChart)
        bind_workflow_actions(actions, chart)
        move(qtbot, chart, chart.start, RUNNING)
        assert enabled(actions) == {'stop', 'pause'}
        chart.machine.stop()

    def test_labels(self, qtbot):
        chart = make(qtbot, PhasedChart)
        assert chart.label() == 'Idle'
        move(qtbot, chart, chart.start, RUNNING)
        assert chart.label() == 'Running: moving'
        move(qtbot, chart, chart.stop, STOPPING)
        assert chart.label() == 'Stopping…'
        chart.machine.stop()

    @pytest.mark.parametrize('declaration', [dict(STATES=('idle',)),
                                             dict(TRANSITIONS=(('idle', 'nope', 'idle'),))])
    def test_a_wrong_declaration_is_refused(self, qtbot, declaration):
        with pytest.raises(ValueError):
            type('Wrong', (WorkflowChart,), declaration)()


class TestRules:
    def test_an_action_of_ones_own(self, qtbot, actions):
        chart = make(qtbot, CalibratedChart)
        actions.add_action('calibrate', 'Calibrate')
        calls = []
        bind_workflow_actions(actions, chart, rules={
            'calibrate': ActionRule(enabled_in=(IDLE,), transition='calibrate',
                                    slot=lambda: calls.append('calibrate'))})
        assert actions.is_action_enabled('calibrate')
        actions.get_action('calibrate').trigger()
        qtbot.waitUntil(lambda: chart.state == 'calibrating', timeout=2000)
        assert calls == ['calibrate'] and enabled(actions) == set()
        assert not actions.is_action_enabled('calibrate')
        chart.machine.stop()

    def test_a_dict_changes_only_the_fields_it_names(self, qtbot, chart, actions):
        calls = []
        bind_workflow_actions(actions, chart, on_start=lambda: calls.append('start'),
                              rules={'log': dict(enabled_in=(IDLE, RUNNING)), 'stop': None})
        actions.get_action('start').trigger()
        qtbot.waitUntil(lambda: chart.state == RUNNING, timeout=2000)
        assert calls == ['start']
        assert actions.is_action_enabled('log')
        assert actions.is_action_enabled('stop')  # dropped: no longer bound, left as it was

    def test_a_rule_on_a_transition_the_chart_lacks_is_refused(self, qtbot, chart, actions):
        with pytest.raises(ValueError):
            bind_workflow_actions(actions, chart, rules={'log': dict(transition='calibrate')})

    def test_guards_given_as_a_generator_are_read_at_each_sync(self, qtbot, chart, actions):
        binding = bind_workflow_actions(actions, chart, rules={'log': dict(guards=(g for g in [lambda: False]))})
        assert not actions.is_action_enabled('log')
        binding.resync()
        assert not actions.is_action_enabled('log')

    def test_a_rule_for_an_action_the_app_lacks_is_skipped_with_its_transition(self, qtbot, chart, actions):
        rules = {'calibrate': ActionRule(enabled_in=(IDLE,), transition='calibrate')}  # shared with a CalibratedChart
        bind_workflow_actions(actions, chart, rules=rules)  # no 'calibrate' action here: skipped, not refused

    def test_without_move_chart_the_rules_given_still_move_it(self, qtbot, actions):
        chart = make(qtbot, CalibratedChart)
        actions.add_action('calibrate', 'Calibrate')
        bind_workflow_actions(actions, chart, move_chart=False,
                              rules={'calibrate': dict(enabled_in=(IDLE,), transition='calibrate')})
        actions.get_action('start').trigger()
        actions.get_action('calibrate').trigger()
        qtbot.waitUntil(lambda: chart.state == 'calibrating', timeout=2000)
        chart.machine.stop()


from pymodaq_gui.managers.workflow_chart import InitChart, InitStates, bind_init_action  # noqa: E402

UNINITIALIZED, INITIALIZING, NEW, REDO, INITIALIZED, FAILED = (
    InitStates.UNINITIALIZED, InitStates.INITIALIZING, InitStates.NEW, InitStates.REDO,
    InitStates.INITIALIZED, InitStates.FAILED)


@pytest.fixture
def init(qtbot):
    chart = InitChart('Dark calibration')
    qtbot.waitUntil(lambda: chart.state == UNINITIALIZED, timeout=2000)
    yield chart
    chart.machine.stop()


def initialize(qtbot, chart):
    move(qtbot, chart, chart.initialize, INITIALIZING)
    move(qtbot, chart, chart.succeed, INITIALIZED)


class TestInitChart:
    def test_reinitializing_is_a_sub_state_of_initializing(self, qtbot, init):
        move(qtbot, init, init.initialize, NEW)
        assert init.state == INITIALIZING and init.label() == 'Initializing…'
        move(qtbot, init, init.succeed, INITIALIZED)
        move(qtbot, init, init.initialize, REDO)
        assert init.state == INITIALIZING and init.is_in(INITIALIZING, 'nothing')
        assert init.label() == 'Reinitializing…'

    def test_a_transition_is_a_method(self, qtbot, init):
        assert init.transition_names == ('initialize', 'succeed', 'fail', 'cancel', 'deinitialize')
        with pytest.raises(ValueError):
            init.trigger('finish')


    def test_initialized_then_again(self, qtbot, init):
        initialize(qtbot, init)
        move(qtbot, init, init.initialize, REDO)
        move(qtbot, init, init.succeed, INITIALIZED)
        move(qtbot, init, init.deinitialize, UNINITIALIZED)

    def test_a_failed_first_initialization_leaves_nothing(self, qtbot, init):
        move(qtbot, init, init.initialize, INITIALIZING)
        init.cancel()  # nothing to go back to: cancel does nothing
        qtbot.wait(20)
        assert init.state == INITIALIZING
        init.fail('no lamp')
        qtbot.waitUntil(lambda: init.state == FAILED, timeout=2000)
        assert init.label() == 'Failed (no lamp)' and init.status() == 'error' and not init.is_initialized

    def test_a_failed_reinitialization_can_keep_the_previous_one(self, qtbot, init):
        initialize(qtbot, init)
        move(qtbot, init, init.initialize, REDO)
        init.fail('drift', keep_previous=True)
        qtbot.waitUntil(lambda: init.state == INITIALIZED, timeout=2000)
        assert init.is_initialized and init.last_attempt_failed and init.status() == 'warning'
        assert init.label() == 'Initialized, last attempt failed (drift)'
        move(qtbot, init, init.initialize, REDO)
        assert not init.last_attempt_failed  # a new attempt
        move(qtbot, init, init.succeed, INITIALIZED)
        assert init.status() == 'idle'

    def test_keep_previous_needs_a_previous_one(self, qtbot, init):
        move(qtbot, init, init.initialize, INITIALIZING)
        init.fail('no lamp', keep_previous=True)
        qtbot.waitUntil(lambda: init.state == FAILED, timeout=2000)

    def test_a_late_failure_report_changes_nothing(self, qtbot, init):
        initialize(qtbot, init)
        init.fail('timeout')  # from an attempt already over
        qtbot.wait(20)
        assert init.is_initialized and not init.last_attempt_failed and init.status() == 'idle'

    def test_failed_it_can_be_tried_again_or_cleared(self, qtbot, init):
        move(qtbot, init, init.initialize, INITIALIZING)
        move(qtbot, init, init.fail, FAILED)
        assert init.label() == 'Failed'
        move(qtbot, init, init.initialize, INITIALIZING)
        move(qtbot, init, init.fail, FAILED)
        move(qtbot, init, init.deinitialize, UNINITIALIZED)

    def test_a_failed_reinitialization_is_failed(self, qtbot, init):
        initialize(qtbot, init)
        move(qtbot, init, init.initialize, REDO)
        init.fail('overwritten')
        qtbot.waitUntil(lambda: init.state == FAILED, timeout=2000)
        initialize(qtbot, init)
        assert init.error == ''

    def test_a_cancelled_reinitialization_keeps_the_previous_one(self, qtbot, init):
        initialize(qtbot, init)
        move(qtbot, init, init.initialize, REDO)
        assert not init.is_initialized  # a run waits for the outcome
        move(qtbot, init, init.cancel, INITIALIZED)
        assert init.is_initialized

    def test_a_failed_reinitialization_leaves_nothing(self, qtbot, init):
        initialize(qtbot, init)
        move(qtbot, init, init.initialize, REDO)
        move(qtbot, init, init.deinitialize, UNINITIALIZED)

    def test_a_failed_reinitialization_without_a_message_is_still_a_warning(self, qtbot, init):
        initialize(qtbot, init)
        move(qtbot, init, init.initialize, REDO)
        init.fail(keep_previous=True)
        qtbot.waitUntil(lambda: init.state == INITIALIZED, timeout=2000)
        assert init.last_attempt_failed and init.status() == 'warning'
        assert init.label() == 'Initialized, last attempt failed'
        move(qtbot, init, init.initialize, REDO)
        assert not init.last_attempt_failed  # a new attempt
        move(qtbot, init, init.cancel, INITIALIZED)
        assert init.status() == 'idle'


class TestRequirements:
    @pytest.fixture
    def charts(self, qtbot, init):
        wavelength = InitChart('Wavelength calibration', requires=[init])
        workflow = WorkflowChart(requires=[init, wavelength])
        qtbot.waitUntil(lambda: wavelength.state == UNINITIALIZED and workflow.state == IDLE, timeout=2000)
        yield init, wavelength, workflow
        wavelength.machine.stop()
        workflow.machine.stop()

    def test_ready_once_all_are_initialized(self, qtbot, charts):
        dark, wavelength, workflow = charts
        assert not workflow.ready and workflow.missing() == [dark, wavelength]
        assert workflow.label() == 'Not ready: dark calibration, wavelength calibration' and workflow.status() == 'off'
        initialize(qtbot, dark)
        assert workflow.missing() == [wavelength] and wavelength.ready
        move(qtbot, wavelength, wavelength.initialize, INITIALIZING)
        assert workflow.label() == 'Wavelength calibration: initializing…' and workflow.status() == 'warning'
        move(qtbot, wavelength, wavelength.succeed, INITIALIZED)
        assert workflow.ready and workflow.label() == 'Idle' and workflow.status() == 'idle'

    def test_a_failed_requirement_shows_and_deinitializes_what_needs_it(self, qtbot, charts):
        dark, wavelength, workflow = charts
        initialize(qtbot, dark)
        initialize(qtbot, wavelength)
        move(qtbot, dark, dark.initialize, REDO)
        dark.fail('no lamp')
        qtbot.waitUntil(lambda: wavelength.state == UNINITIALIZED, timeout=2000)
        assert workflow.status() == 'error'
        assert workflow.label() == 'Not ready: dark calibration failed (no lamp), wavelength calibration'

    def test_a_kept_requirement_is_a_warning(self, qtbot, charts):
        dark, wavelength, workflow = charts
        initialize(qtbot, dark)
        initialize(qtbot, wavelength)
        move(qtbot, dark, dark.initialize, REDO)
        dark.fail('drift', keep_previous=True)
        qtbot.waitUntil(lambda: dark.state == INITIALIZED, timeout=2000)
        qtbot.wait(20)
        assert wavelength.is_initialized and workflow.ready and workflow.status() == 'warning'
        assert workflow.label() == 'Ready, dark calibration: last attempt failed (drift)'

    def test_a_lost_requirement_deinitializes_what_needs_it(self, qtbot, charts):
        dark, wavelength, workflow = charts
        initialize(qtbot, dark)
        initialize(qtbot, wavelength)
        move(qtbot, dark, dark.deinitialize, UNINITIALIZED)
        qtbot.waitUntil(lambda: wavelength.state == UNINITIALIZED, timeout=2000)
        assert not workflow.ready

    def test_a_requirement_initialized_again_deinitializes_what_needs_it(self, qtbot, charts):
        dark, wavelength, _ = charts
        initialize(qtbot, dark)
        initialize(qtbot, wavelength)
        move(qtbot, dark, dark.initialize, REDO)
        assert wavelength.state == INITIALIZED  # not yet: the outcome is not known
        move(qtbot, dark, dark.cancel, INITIALIZED)
        qtbot.wait(20)
        assert wavelength.state == INITIALIZED  # cancelled: the previous dark calibration is still the one
        move(qtbot, dark, dark.initialize, REDO)
        move(qtbot, dark, dark.succeed, INITIALIZED)
        qtbot.waitUntil(lambda: wavelength.state == UNINITIALIZED, timeout=2000)  # a new one: to redo

    def test_start_waits_for_the_requirements(self, qtbot, charts, actions):
        dark, wavelength, workflow = charts
        bind_workflow_actions(actions, workflow)
        assert enabled(actions) == {'log'}
        initialize(qtbot, dark)
        initialize(qtbot, wavelength)
        assert enabled(actions) == {'start', 'log'}
        move(qtbot, dark, dark.deinitialize, UNINITIALIZED)
        qtbot.waitUntil(lambda: not actions.is_action_enabled('start'), timeout=2000)

    def test_initialized_from_code_it_waits_for_the_requirements(self, qtbot, charts):
        dark, wavelength, _ = charts
        wavelength.initialize()  # not through its action, which is disabled
        qtbot.wait(20)
        assert wavelength.state == UNINITIALIZED
        initialize(qtbot, dark)
        initialize(qtbot, wavelength)
        move(qtbot, dark, dark.initialize, REDO)
        wavelength.initialize()  # the dark one is being redone: not yet
        qtbot.wait(20)
        assert wavelength.state == INITIALIZED

    def test_triggered_by_name_it_waits_for_the_requirements_too(self, qtbot, charts):
        dark, wavelength, _ = charts
        calls = []
        wavelength.state_changed.connect(lambda state: calls.append(state) if state in (NEW, REDO) else None)
        wavelength.trigger('initialize')  # what initialize() does, by its name
        qtbot.wait(20)
        assert wavelength.state == UNINITIALIZED and calls == []  # not entered: an on_initialize is not called
        initialize(qtbot, dark)
        wavelength.trigger('initialize')
        qtbot.waitUntil(lambda: wavelength.is_in(NEW), timeout=2000)

    def test_a_kept_requirement_without_a_message_is_a_warning(self, qtbot, charts):
        dark, wavelength, workflow = charts
        initialize(qtbot, dark)
        initialize(qtbot, wavelength)
        move(qtbot, dark, dark.initialize, REDO)
        dark.fail(keep_previous=True)
        qtbot.waitUntil(lambda: dark.state == INITIALIZED, timeout=2000)
        assert workflow.ready and workflow.status() == 'warning'
        assert workflow.label() == 'Ready, dark calibration: last attempt failed'

    def test_a_start_rule_of_ones_own_keeps_the_start_guards(self, qtbot, charts, actions):
        dark, wavelength, workflow = charts
        guard = []
        for rule in (dict(guards=lambda: True), ActionRule(enabled_in=(IDLE,), transition='start')):
            binding = bind_workflow_actions(actions, workflow, start_guards=lambda: bool(guard), rules={'start': rule})
            assert not actions.is_action_enabled('start')  # neither the start guards nor the requirements are met
            binding.unbind()
        initialize(qtbot, dark)
        initialize(qtbot, wavelength)
        binding = bind_workflow_actions(actions, workflow, start_guards=lambda: bool(guard),
                                        rules={'start': dict(guards=lambda: True)})
        assert not actions.is_action_enabled('start')  # still the start guard
        guard.append(True)
        binding.resync()
        assert actions.is_action_enabled('start')
        binding.unbind()
        binding = bind_workflow_actions(actions, workflow, rules={'start': dict(guards=lambda: False)})
        assert not actions.is_action_enabled('start')  # a guard of the rule's own still restricts Start


class TestInitAction:
    @pytest.fixture
    def bound(self, qtbot, init, actions):
        actions.add_action('dark', 'Dark')
        workflow = WorkflowChart(requires=[init])
        qtbot.waitUntil(lambda: workflow.state == IDLE, timeout=2000)
        calls = []
        bind_workflow_actions(actions, workflow)
        bind_init_action(actions, init, 'dark', on_initialize=lambda: calls.append(init.substate), workflow=workflow)
        yield init, workflow, calls
        workflow.machine.stop()

    def test_the_action_initializes_and_initializes_again(self, qtbot, actions, bound):
        init, _, calls = bound
        assert actions.is_action_enabled('dark')
        actions.get_action('dark').trigger()
        qtbot.waitUntil(lambda: calls == [NEW], timeout=2000)  # called in the sub-state
        assert not actions.is_action_enabled('dark')
        assert not actions.is_action_checked('dark') and actions.get_action('dark').toolTip().endswith('initializing…)')
        move(qtbot, init, init.succeed, INITIALIZED)
        assert actions.is_action_enabled('dark') and actions.is_action_enabled('start')
        assert actions.is_action_checked('dark')  # it shows it is initialized
        actions.get_action('dark').trigger()
        qtbot.waitUntil(lambda: calls == [NEW, REDO], timeout=2000)
        assert not actions.is_action_enabled('start')  # waiting for the outcome
        assert actions.is_action_checked('dark')  # the previous one still holds
        move(qtbot, init, init.deinitialize, UNINITIALIZED)
        assert not actions.is_action_checked('dark')

    def test_toggle_a_click_deinitializes(self, qtbot, actions):
        init = InitChart('Camera')
        actions.add_action('camera', 'Camera')
        closed = []
        bind_init_action(actions, init, 'camera', on_initialize=init.succeed, toggle=True,
                         on_deinitialize=lambda: closed.append(init.state))
        qtbot.waitUntil(lambda: init.state == UNINITIALIZED, timeout=2000)
        actions.get_action('camera').trigger()  # connect
        qtbot.waitUntil(lambda: init.is_initialized, timeout=2000)
        assert actions.is_action_checked('camera') and actions.is_action_enabled('camera')
        actions.get_action('camera').trigger()  # disconnect
        qtbot.waitUntil(lambda: init.state == UNINITIALIZED, timeout=2000)
        assert closed == [UNINITIALIZED] and not actions.is_action_checked('camera')
        init.machine.stop()

    def test_lost_while_redone_the_previous_one_is_closed(self, qtbot, actions):
        init = InitChart('Camera')
        actions.add_action('camera', 'Camera')
        closed = []
        bind_init_action(actions, init, 'camera', toggle=True, on_deinitialize=lambda: closed.append(init.state))
        initialize(qtbot, init)
        move(qtbot, init, init.initialize, REDO)  # from code: the previous connection still holds
        move(qtbot, init, init.deinitialize, UNINITIALIZED)
        assert closed == [UNINITIALIZED]
        move(qtbot, init, init.initialize, NEW)
        move(qtbot, init, init.deinitialize, UNINITIALIZED)  # nothing was opened
        assert closed == [UNINITIALIZED]
        init.machine.stop()

    def test_a_failed_redo_closes_the_previous_one(self, qtbot, actions):
        init = InitChart('Camera')
        actions.add_action('camera', 'Camera')
        closed = []
        bind_init_action(actions, init, 'camera', toggle=True, on_deinitialize=lambda: closed.append(init.state))
        initialize(qtbot, init)
        move(qtbot, init, init.initialize, REDO)
        init.fail('timeout')  # the previous connection is lost too
        qtbot.waitUntil(lambda: init.state == FAILED, timeout=2000)
        assert closed == [FAILED]
        move(qtbot, init, init.deinitialize, UNINITIALIZED)  # already closed
        assert closed == [FAILED]
        init.machine.stop()

    def test_failed_the_action_tries_again(self, qtbot, actions, bound):
        init, _, calls = bound
        actions.get_action('dark').trigger()
        qtbot.waitUntil(lambda: init.state == INITIALIZING, timeout=2000)
        init.fail('no lamp')
        qtbot.waitUntil(lambda: init.state == FAILED, timeout=2000)
        assert actions.is_action_enabled('dark') and not actions.is_action_checked('dark')
        assert actions.get_action('dark').toolTip().endswith('(failed (no lamp))')
        actions.get_action('dark').trigger()
        qtbot.waitUntil(lambda: calls == [NEW, NEW], timeout=2000)

    def test_no_initialization_during_a_run(self, qtbot, actions, bound):
        init, workflow, _ = bound
        initialize(qtbot, init)
        move(qtbot, workflow, workflow.start, RUNNING)
        assert not actions.is_action_enabled('dark')
        move(qtbot, workflow, workflow.finish, IDLE)
        assert actions.is_action_enabled('dark')

    def test_an_initialization_done_at_once_is_applied(self, qtbot, init, actions):
        actions.add_action('dark', 'Dark')
        bind_init_action(actions, init, 'dark', on_initialize=init.succeed)
        actions.get_action('dark').trigger()
        qtbot.waitUntil(lambda: init.state == INITIALIZED, timeout=2000)

    def test_it_waits_for_what_it_requires(self, qtbot, init, actions):
        wavelength = InitChart('Wavelength', requires=[init])
        actions.add_action('wavelength', 'Wavelength')
        bind_init_action(actions, wavelength, 'wavelength')
        qtbot.waitUntil(lambda: wavelength.state == UNINITIALIZED, timeout=2000)
        assert not actions.is_action_enabled('wavelength')
        initialize(qtbot, init)
        assert actions.is_action_enabled('wavelength')
        wavelength.machine.stop()


def test_a_workflow_without_requirements_is_ready(chart):
    assert chart.ready and chart.label() == 'Idle' and chart.status() == 'off'
