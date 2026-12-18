"""The workflow chart example runs: two calibrations required, one requiring the other, a run in two phases"""
import pytest

from pymodaq_gui.examples.workflow_chart_example import WorkflowChartApp
from pymodaq_gui.managers.workflow_chart import InitStates, WorkflowStates
from pymodaq_gui.utils.widgets.window import make_window

IDLE, PAUSED = WorkflowStates.IDLE, WorkflowStates.PAUSED
UNINITIALIZED, INITIALIZED = InitStates.UNINITIALIZED, InitStates.INITIALIZED


@pytest.fixture
def app(qtbot):
    win, area = make_window(title='test')
    qtbot.addWidget(win)
    example = WorkflowChartApp(area)
    example.settings['step_ms'] = 10
    example.settings['calibration_ms'] = 50
    example.settings['n_steps'] = 3
    qtbot.waitUntil(lambda: example.workflow_chart.state == IDLE, timeout=2000)
    yield example
    example.timer.stop()
    for chart in (example.workflow_chart, *example.initializations.values()):
        chart.machine.stop()


def calibrate(qtbot, app, name):
    """Click the calibration's action and wait for its outcome"""
    init = app.initializations[name]
    outcomes = []
    init.transition_taken.connect(lambda source, signal, target: outcomes.append(signal))
    app.get_action(name).trigger()
    qtbot.waitUntil(lambda: any(signal in ('succeed', 'fail', 'deinitialize', 'cancel') for signal in outcomes),
                    timeout=2000)


def test_start_waits_for_both_calibrations_in_order(qtbot, app):
    assert not app.is_action_enabled('start') and app.is_action_enabled('dark')
    assert not app.is_action_enabled('wavelength')  # requires the dark one
    assert app.workflow_status.label.text() == 'Not ready: dark calibration, wavelength calibration'
    app.get_action('dark').trigger()
    qtbot.waitUntil(lambda: app.workflow_status.label.text() == 'Dark calibration: initializing…', timeout=2000)
    qtbot.waitUntil(lambda: app.initializations['dark'].is_initialized, timeout=2000)
    assert app.is_action_enabled('wavelength') and not app.is_action_enabled('start')
    assert app.is_action_checked('dark') and not app.is_action_checked('wavelength')  # done, not done
    assert app.workflow_status.label.text() == 'Not ready: wavelength calibration'
    calibrate(qtbot, app, 'wavelength')
    assert app.is_action_enabled('start') and app.workflow_status.label.text() == 'Idle'
    assert app.workflow_status.led.get_state() == 'idle'


def test_changing_the_gain_loses_both(qtbot, app):
    calibrate(qtbot, app, 'dark')
    calibrate(qtbot, app, 'wavelength')
    app.settings['gain'] = 2.
    qtbot.waitUntil(lambda: app.initializations['wavelength'].state == UNINITIALIZED, timeout=2000)
    assert app.initializations['dark'].state == UNINITIALIZED and not app.is_action_enabled('start')


def test_a_failed_recalibration_blocks_the_run(qtbot, app):
    calibrate(qtbot, app, 'dark')
    calibrate(qtbot, app, 'wavelength')
    app.settings['calibration_fails'] = True
    calibrate(qtbot, app, 'dark')
    qtbot.waitUntil(lambda: app.initializations['dark'].state == InitStates.FAILED, timeout=2000)
    assert app.initializations['wavelength'].state == UNINITIALIZED and not app.is_action_enabled('start')
    assert app.workflow_status.led.get_state() == 'error'


def test_a_failed_recalibration_can_keep_the_previous_ones(qtbot, app):
    calibrate(qtbot, app, 'dark')
    calibrate(qtbot, app, 'wavelength')
    app.settings['calibration_fails'] = True
    app.settings['keep_previous'] = True
    calibrate(qtbot, app, 'dark')  # still calibrated, and so is the wavelength one, with a warning
    qtbot.waitUntil(lambda: app.initializations['dark'].is_initialized, timeout=2000)
    assert app.initializations['wavelength'].is_initialized and app.is_action_enabled('start')
    assert app.workflow_status.led.get_state() == 'warning'
    assert app.workflow_status.label.text() == 'Ready, dark calibration: last attempt failed (the lamp did not light)'
    app.settings['calibration_fails'] = False
    calibrate(qtbot, app, 'dark')  # a success clears the warning, and the wavelength one is to be done again
    qtbot.waitUntil(lambda: app.initializations['wavelength'].state == UNINITIALIZED, timeout=2000)
    assert app.initializations['dark'].status() == 'idle'
    assert app.workflow_status.label.text() == 'Not ready: wavelength calibration'


def test_a_failed_first_calibration_is_shown_and_can_be_retried(qtbot, app):
    app.settings['calibration_fails'] = True
    calibrate(qtbot, app, 'dark')
    qtbot.waitUntil(lambda: app.initializations['dark'].state == InitStates.FAILED, timeout=2000)
    assert not app.is_action_enabled('wavelength') and app.is_action_enabled('dark')  # to try again
    assert app.workflow_status.label.text() == ('Not ready: dark calibration failed (the lamp did not light), '
                                                'wavelength calibration')
    assert app.workflow_status.led.get_state() == 'error'
    app.settings['calibration_fails'] = False
    calibrate(qtbot, app, 'dark')
    qtbot.waitUntil(lambda: app.initializations['dark'].is_initialized, timeout=2000)
    assert app.initializations['dark'].error == ''


def test_a_new_dark_calibration_needs_a_new_wavelength_one(qtbot, app):
    calibrate(qtbot, app, 'dark')
    calibrate(qtbot, app, 'wavelength')
    calibrate(qtbot, app, 'dark')
    qtbot.waitUntil(lambda: app.initializations['wavelength'].state == UNINITIALIZED, timeout=2000)
    assert not app.is_action_enabled('start') and app.is_action_enabled('wavelength')


def test_a_run_goes_through_its_phases_and_no_calibration_meanwhile(qtbot, app):
    calibrate(qtbot, app, 'dark')
    calibrate(qtbot, app, 'wavelength')
    phases = []
    app.workflow_chart.state_changed.connect(phases.append)
    app.settings['n_steps'] = 1000
    app.get_action('start').trigger()
    qtbot.waitUntil(lambda: app.workflow_chart.is_in('acquiring'), timeout=2000)
    assert phases[:3] == ['running', 'moving', 'acquiring']
    assert app.workflow_status.label.text() == 'Running: acquiring'
    assert not app.is_action_enabled('dark') and not app.is_action_enabled('wavelength')
    app.get_action('pause').trigger()
    qtbot.waitUntil(lambda: app.workflow_chart.state == PAUSED, timeout=2000)
    app.get_action('stop').trigger()
    qtbot.waitUntil(lambda: app.workflow_chart.state == IDLE, timeout=2000)
    assert app.is_action_enabled('start') and app.is_action_enabled('dark')


def test_a_run_ends_still_calibrated(qtbot, app):
    calibrate(qtbot, app, 'dark')
    calibrate(qtbot, app, 'wavelength')
    app.get_action('start').trigger()
    qtbot.waitUntil(lambda: app.step == 3 and app.workflow_chart.state == IDLE, timeout=5000)
    assert app.is_action_enabled('start')


def test_it_has_its_help(app):
    assert app.get_help_markdown().startswith('# Workflow chart example')


def test_a_lost_calibration_does_not_end_the_next_attempt(qtbot, app):
    """The timer of a calibration lost (gain changed) still runs: it must not end the attempt made after it"""
    dark = app.initializations['dark']
    app.settings['calibration_ms'] = 1000
    app.get_action('dark').trigger()
    qtbot.waitUntil(lambda: dark.is_in(InitStates.INITIALIZING), timeout=2000)
    app.settings['gain'] = 2.
    qtbot.waitUntil(lambda: dark.state == UNINITIALIZED, timeout=2000)
    qtbot.wait(500)
    app.get_action('dark').trigger()  # a new attempt, 1000 ms long, while the lost one ends in ~500 ms
    qtbot.wait(700)
    assert dark.is_in(InitStates.INITIALIZING)
    qtbot.waitUntil(lambda: dark.is_initialized, timeout=2000)
