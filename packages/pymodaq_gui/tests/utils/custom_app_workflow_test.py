"""CustomApp.bind_workflow_actions without a worker: the app owns the chart, a chart of its own included"""
import pytest
import qt_themes
from qtpy import QtWidgets
from qtpy.QtCore import Signal

from pymodaq_gui.managers.workflow_chart import WorkflowChart, WorkflowStates
from pymodaq_gui.utils.custom_app import CustomApp

IDLE, RUNNING, STOPPING = WorkflowStates.IDLE, WorkflowStates.RUNNING, WorkflowStates.STOPPING


class CalibratedChart(WorkflowChart):
    calibrate = Signal()
    calibrated = Signal()
    STATES = (*WorkflowChart.STATES, 'calibrating')
    TRANSITIONS = (*WorkflowChart.TRANSITIONS,
                   (IDLE, 'calibrate', 'calibrating'), ('calibrating', 'calibrated', IDLE))


class TimerApp(CustomApp):
    """Runs with no worker: a click calls its slots, the app ends the workflow itself"""
    show_workflow_actions = True

    def __init__(self, *args, chart=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.chart, self.calls = chart, []
        self.setup_ui()

    def setup_actions(self):
        self.add_action('calibrate', 'Calibrate')

    def connect_things(self):
        self.bind_workflow_actions(on_start=lambda: self.calls.append('start'),
                                   on_stop=lambda: self.calls.append('stop'), chart=self.chart,
                                   rules=None if self.chart is None else
                                   {'calibrate': dict(enabled_in=(IDLE,), signal='calibrate',
                                                      slot=lambda: self.calls.append('calibrate')),
                                    'start': dict(enabled_in=(IDLE,))})


def make(qtbot, chart=None):
    qt_themes.set_theme('dracula')
    main_window = QtWidgets.QMainWindow()
    qtbot.addWidget(main_window)
    app = TimerApp(parent=main_window, title='Timer', chart=chart)
    qtbot.waitUntil(lambda: app.workflow_chart.state == IDLE, timeout=2000)
    return app


def wait(qtbot, app, state):
    qtbot.waitUntil(lambda: app.workflow_chart.state == state, timeout=2000)


def test_the_app_owns_a_chart_the_clicks_move_and_end_workflow_ends(qtbot):
    app = make(qtbot)
    app.get_action('start').trigger()
    wait(qtbot, app, RUNNING)
    assert not app.is_action_enabled('start') and app.is_action_enabled('stop')
    app.get_action('stop').trigger()
    wait(qtbot, app, STOPPING)
    app.end_workflow()
    wait(qtbot, app, IDLE)
    assert app.is_action_enabled('start')
    assert app.calls == ['start', 'stop']
    app.workflow_chart.machine.stop()


def test_a_chart_of_its_own_with_an_action_of_its_own(qtbot):
    app = make(qtbot, CalibratedChart())
    assert app.is_action_enabled('calibrate')
    app.get_action('calibrate').trigger()
    wait(qtbot, app, 'calibrating')
    # no default rule names the new state: the workflow actions are all off, and so is calibrate
    assert not any(app.is_action_enabled(name) for name in ('start', 'stop', 'pause', 'log', 'calibrate'))
    app.workflow_chart.calibrated.emit()
    wait(qtbot, app, IDLE)
    assert app.is_action_enabled('start') and app.is_action_enabled('calibrate')
    assert app.calls == ['calibrate']
    app.workflow_chart.machine.stop()
