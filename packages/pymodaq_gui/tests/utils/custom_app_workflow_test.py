"""CustomApp.bind_workflow_actions without a worker: the app owns the chart, a chart of its own included"""
import pytest
import qt_themes
from qtpy import QtGui, QtWidgets
from qtpy.QtCore import Signal

from pymodaq_gui.managers.workflow_chart import WorkflowChart, WorkflowStates
from pymodaq_gui.utils.custom_app import CustomApp
from pymodaq_gui.utils.styling import ThemeColor, create_color

IDLE, RUNNING, STOPPING = WorkflowStates.IDLE, WorkflowStates.RUNNING, WorkflowStates.STOPPING


class CalibratedChart(WorkflowChart):
    _calibrate = Signal()
    _end_calibration = Signal()
    STATES = (*WorkflowChart.STATES, 'calibrating')
    TRANSITIONS = (*WorkflowChart.TRANSITIONS,
                   (IDLE, 'calibrate', 'calibrating'), ('calibrating', 'end_calibration', IDLE))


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
                                   {'calibrate': dict(enabled_in=(IDLE,), transition='calibrate',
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
    app.workflow_chart.end_calibration()
    wait(qtbot, app, IDLE)
    assert app.is_action_enabled('start') and app.is_action_enabled('calibrate')
    assert app.calls == ['calibrate']
    app.workflow_chart.machine.stop()


def icon_color(action, mode, state):
    image = action.icon().pixmap(32, mode, state).toImage()
    for x in range(image.width()):
        for y in range(image.height()):
            color = image.pixelColor(x, y)
            if color.alpha() == 255:
                return color.name()
    return None


def test_start_is_filled_and_green_while_a_run_is_on(qtbot):
    app = make(qtbot)
    start = app.get_action('start')
    Mode, State = QtGui.QIcon.Mode, QtGui.QIcon.State
    green = create_color(ThemeColor.GREEN).name()
    start.trigger()
    wait(qtbot, app, RUNNING)
    assert start.is_filled() and not start.isEnabled() and not start.isCheckable()
    assert icon_color(start, Mode.Disabled, State.Off) == green  # not greyed
    app.get_action('stop').trigger()
    app.end_workflow()
    wait(qtbot, app, IDLE)
    assert not start.is_filled() and start.isEnabled()
    app.workflow_chart.machine.stop()


def test_the_status_bar_shows_the_state(qtbot):
    app = make(qtbot, CalibratedChart())
    status = app.workflow_status
    assert status is not None and status.parent() is not None  # in the status bar
    assert (status.label.text(), status.led.get_state()) == ('Idle', 'off')
    app.get_action('start').trigger()
    wait(qtbot, app, RUNNING)
    assert (status.label.text(), status.led.get_state()) == ('Running', 'running')
    app.get_action('pause').trigger()
    wait(qtbot, app, WorkflowStates.PAUSED)
    assert (status.label.text(), status.led.get_state()) == ('Paused', 'warning')
    app.get_action('stop').trigger()
    wait(qtbot, app, STOPPING)
    assert status.label.text() == 'Stopping…'
    app.end_workflow()
    wait(qtbot, app, IDLE)
    app.get_action('calibrate').trigger()
    wait(qtbot, app, 'calibrating')
    assert (status.label.text(), status.led.get_state()) == ('Calibrating', 'running')  # a state of its own
    app.workflow_chart.machine.stop()


class InitApp(CustomApp):
    """Two initializations, the second requiring the first; actions created for them"""
    show_workflow_actions = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.calls = []
        self.setup_ui()

    def connect_things(self):
        self.add_initialization('dark', 'Dark calibration', on_initialize=lambda: self.calls.append('dark'))
        self.bind_workflow_actions(on_start=lambda: None)  # before or after the initializations
        self.add_initialization('wavelength', 'Wavelength calibration', requires=['dark'],
                                on_initialize=lambda: self.calls.append('wavelength'))


def test_initializations_have_their_actions_and_start_waits_for_them(qtbot):
    main_window = QtWidgets.QMainWindow()
    qtbot.addWidget(main_window)
    app = InitApp(parent=main_window, title='Init')
    dark, wavelength = app.initializations['dark'], app.initializations['wavelength']
    assert app.workflow_chart.requires == [dark, wavelength]
    actions = app.toolbar.actions()
    assert actions.index(app.get_action('wavelength')) < actions.index(app.get_action('start'))
    wait(qtbot, app, IDLE)
    assert app.is_action_enabled('dark') and not app.is_action_enabled('wavelength')
    assert not app.is_action_enabled('start')
    assert app.workflow_status.label.text() == 'Not ready: dark calibration, wavelength calibration'
    for name in ('dark', 'wavelength'):
        app.get_action(name).trigger()
        qtbot.waitUntil(lambda: app.calls[-1:] == [name], timeout=2000)
        app.initializations[name].succeed()
        qtbot.waitUntil(lambda: app.initializations[name].is_initialized, timeout=2000)
    assert app.is_action_enabled('start') and app.workflow_status.label.text() == 'Idle'
    assert app.workflow_status.led.get_state() == 'idle'
    for chart in (dark, wavelength, app.workflow_chart):
        chart.machine.stop()


def test_the_workflow_icons_can_be_replaced(qtbot, monkeypatch):
    icons = {}
    original = CustomApp.add_action

    def add_action(self, short_name='', name='', icon_name='', *args, **kwargs):
        icons[short_name] = icon_name
        return original(self, short_name, name, icon_name, *args, **kwargs)

    monkeypatch.setattr(CustomApp, 'add_action', add_action)

    class Experiment(InitApp):
        workflow_icons = {'start': 'experiment'}

    main_window = QtWidgets.QMainWindow()
    qtbot.addWidget(main_window)
    app = Experiment(parent=main_window, title='Icons')
    assert icons['start'] == 'experiment' and icons['stop'] == 'stop_circle'
    assert icons['dark'] == 'tune'  # the default icon of an initialization
    for chart in (*app.initializations.values(), app.workflow_chart):
        chart.machine.stop()


def test_an_initialization_bound_again_keeps_one_state_in_its_tooltip(qtbot):
    main_window = QtWidgets.QMainWindow()
    qtbot.addWidget(main_window)
    app = InitApp(parent=main_window, title='Init')  # 'dark' added before bind_workflow_actions: bound twice
    wait(qtbot, app, IDLE)
    assert app.get_action('dark').toolTip().count('(not initialized)') == 1
    for chart in (*app.initializations.values(), app.workflow_chart):
        chart.machine.stop()


def test_an_initialization_name_is_added_once(qtbot):
    main_window = QtWidgets.QMainWindow()
    qtbot.addWidget(main_window)
    app = InitApp(parent=main_window, title='Init')
    with pytest.raises(ValueError):
        app.add_initialization('dark', 'Dark calibration again')
    for chart in (*app.initializations.values(), app.workflow_chart):
        chart.machine.stop()


def test_quitting_unbinds_the_workflow_actions(qtbot):
    """Left bound, the binding's connections keep the app alive after it quit"""
    app = make(qtbot)
    binding = app.workflow_binding
    app.quit_fun()
    assert not binding.bound
    app.workflow_chart.machine.stop()
