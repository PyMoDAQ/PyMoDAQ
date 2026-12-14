import pytest
from qtpy import QtWidgets

from pymodaq_gui.managers.action_manager import ActionManager
from pymodaq_gui.managers.workflow_chart import WorkflowChart, WorkflowStates, bind_workflow_actions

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
