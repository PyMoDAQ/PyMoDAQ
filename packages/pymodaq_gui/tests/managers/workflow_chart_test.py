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


def move(qtbot, chart, signal, state):
    signal.emit()
    qtbot.waitUntil(lambda: chart.state == state, timeout=2000)


def enabled(actions):
    return {name for name in ('start', 'stop', 'pause', 'log') if actions.is_action_enabled(name)}


class TestWorkflowChart:
    def test_it_starts_idle_and_goes_round(self, qtbot, chart):
        move(qtbot, chart, chart.start, RUNNING)
        move(qtbot, chart, chart.pause, PAUSED)
        move(qtbot, chart, chart.resume, RUNNING)
        move(qtbot, chart, chart.stop, STOPPING)
        move(qtbot, chart, chart.finished, IDLE)

    @pytest.mark.parametrize('before', [RUNNING, PAUSED])
    def test_finished_goes_back_to_idle_without_stopping(self, qtbot, chart, before):
        move(qtbot, chart, chart.start, RUNNING)
        if before == PAUSED:
            move(qtbot, chart, chart.pause, PAUSED)
        move(qtbot, chart, chart.finished, IDLE)

    def test_a_transition_not_allowed_does_nothing(self, qtbot, chart):
        chart.pause.emit()
        chart.stop.emit()
        qtbot.wait(20)
        assert chart.state == IDLE

    def test_it_is_idle_before_the_event_loop_turns(self, qtbot):
        chart = WorkflowChart()
        assert chart.state == IDLE
        chart.machine.stop()

    def test_a_transition_emitted_before_the_machine_started_is_applied(self, qtbot):
        chart = WorkflowChart()
        chart.start.emit()
        chart.pause.emit()
        qtbot.waitUntil(lambda: chart.state == PAUSED, timeout=2000)
        chart.machine.stop()

    def test_actions_bound_at_once_show_idle(self, qtbot, actions):
        chart = WorkflowChart()
        bind_workflow_actions(actions, chart)
        assert actions.is_action_enabled('start') and not actions.is_action_enabled('stop')
        chart.machine.stop()

    def test_transitions_emitted_back_to_back_are_all_applied(self, qtbot, chart):
        chart.start.emit()
        chart.pause.emit()  # still IDLE: start is not processed yet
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
        move(qtbot, chart, chart.finished, IDLE)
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
        move(qtbot, chart, chart.finished, IDLE)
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
        bind_workflow_actions(actions, chart, on_start=lambda: chart.start.emit(), on_stop=lambda: None,
                              move_chart=False)
        actions.get_action('start').trigger()
        qtbot.waitUntil(lambda: chart.state == RUNNING, timeout=2000)
        actions.get_action('stop').trigger()  # its slot does not move the chart
        qtbot.wait(20)
        assert chart.state == RUNNING


class CalibratedChart(WorkflowChart):
    """A chart of one's own: one more state and its two transitions"""
    calibrate = Signal()
    calibrated = Signal()
    STATES = (*WorkflowChart.STATES, 'calibrating')
    TRANSITIONS = (*WorkflowChart.TRANSITIONS,
                   (IDLE, 'calibrate', 'calibrating'), ('calibrating', 'calibrated', IDLE))


class PhasedChart(WorkflowChart):
    """RUNNING split into sub-states: the transitions declared on RUNNING apply from either"""
    moved = Signal()
    STATES = (*WorkflowChart.STATES, 'moving', 'acquiring')
    PARENTS = {'moving': RUNNING, 'acquiring': RUNNING}
    TRANSITIONS = (*WorkflowChart.TRANSITIONS, ('moving', 'moved', 'acquiring'))


def make(qtbot, chart_class):
    chart = chart_class()
    qtbot.waitUntil(lambda: chart._started, timeout=2000)
    return chart


class TestChartsOfOnesOwn:
    def test_a_new_state_and_its_transitions(self, qtbot):
        chart = make(qtbot, CalibratedChart)
        move(qtbot, chart, chart.calibrate, 'calibrating')
        chart.start.emit()  # not allowed from calibrating
        move(qtbot, chart, chart.calibrated, IDLE)
        chart.machine.stop()

    def test_new_transitions_back_to_back_and_before_start_are_all_applied(self, qtbot):
        chart = CalibratedChart()
        chart.calibrate.emit()
        chart.calibrated.emit()
        chart.start.emit()
        qtbot.waitUntil(lambda: chart.state == RUNNING, timeout=2000)
        chart.machine.stop()

    def test_sub_states(self, qtbot):
        chart = make(qtbot, PhasedChart)
        move(qtbot, chart, chart.start, RUNNING)
        assert chart.substate == 'moving' and chart.is_in(RUNNING, 'nothing')
        chart.moved.emit()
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
            'calibrate': ActionRule(enabled_in=(IDLE,), signal='calibrate', slot=lambda: calls.append('calibrate'))})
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
            bind_workflow_actions(actions, chart, rules={'log': dict(signal='calibrate')})

    def test_without_move_chart_the_rules_given_still_move_it(self, qtbot, actions):
        chart = make(qtbot, CalibratedChart)
        actions.add_action('calibrate', 'Calibrate')
        bind_workflow_actions(actions, chart, move_chart=False,
                              rules={'calibrate': dict(enabled_in=(IDLE,), signal='calibrate')})
        actions.get_action('start').trigger()
        actions.get_action('calibrate').trigger()
        qtbot.waitUntil(lambda: chart.state == 'calibrating', timeout=2000)
        chart.machine.stop()
