"""A CustomApp whose runs need two calibrations first, the second requiring the first, and a run in two phases

The app owns its chart (no ExtensionWorker): a timer stands for the instrument. Each calibration is an initialization
(``add_initialization``): a small chart of its own beside the workflow's, with its action, created before Start. Start
is enabled once both are done:

* the dark calibration can be done at any time but during a run; clicked again, it calibrates again;
* the wavelength calibration requires the dark one: it is enabled once the dark one is done, and is lost when the
  dark one is lost or done again (what it was calibrated from has changed);
* a calibration that fails ("Calibration fails" setting) is FAILED (orange, with its message, the run blocked;
  click again to retry), unless it was done again and the app keeps the previous one ("Keep previous on failure":
  ``fail(message, keep_previous=True)``), then the run is allowed, with a warning (yellow);
* changing the gain loses the dark calibration, and so the wavelength one.

The run itself is split in two phases, sub-states of RUNNING. The status bar shows the state: "Not ready: dark
calibration, wavelength calibration", "Dark calibration: initializing…", "Idle", "Running: moving"...

Opened in a SharedUI window, it has the Application help action of every PyMoDAQ window (Help menu): it shows
workflow_chart_example.help.md, next to this file. See the "Workflow actions" section of the CustomApp documentation
(custom_app.rst).
"""
from qtpy import QtCore, QtWidgets
from qtpy.QtCore import Signal

from pymodaq_gui.managers.workflow_chart import InitChart, InitStates, WorkflowChart, WorkflowStates
from pymodaq_gui.utils import DockArea, Dock
from pymodaq_gui.utils.custom_app import CustomApp
from pymodaq_gui.utils.widgets.window import make_window

RUNNING = WorkflowStates.RUNNING


class PhasedChart(WorkflowChart):
    """The default workflow chart, with a run split into moving and acquiring"""
    _acquire = Signal()  # a signal _<transition> for each transition: the methods acquire() and move() are made
    _move = Signal()

    STATES = (*WorkflowChart.STATES, 'moving', 'acquiring')
    PARENTS = {'moving': RUNNING, 'acquiring': RUNNING}  # entering RUNNING enters 'moving', the first one
    TRANSITIONS = (*WorkflowChart.TRANSITIONS, ('moving', 'acquire', 'acquiring'), ('acquiring', 'move', 'moving'))


class WorkflowChartApp(CustomApp):
    show_workflow_actions = True

    params = [
        {'title': 'Steps:', 'name': 'n_steps', 'type': 'int', 'value': 10, 'min': 1},
        {'title': 'Step duration:', 'name': 'step_ms', 'type': 'int', 'value': 300, 'suffix': 'ms', 'min': 10},
        {'title': 'Calibration duration:', 'name': 'calibration_ms', 'type': 'int', 'value': 1500, 'suffix': 'ms',
         'min': 0},
        {'title': 'Gain:', 'name': 'gain', 'type': 'float', 'value': 1.,
         'tip': 'Changing it loses the dark calibration'},
        {'title': 'Calibration fails:', 'name': 'calibration_fails', 'type': 'bool', 'value': False},
        {'title': 'Keep previous on failure:', 'name': 'keep_previous', 'type': 'bool', 'value': False,
         'tip': 'A failed recalibration keeps the previous one (a warning), else it blocks the run'},
    ]

    def __init__(self, parent: DockArea):
        super().__init__(parent)
        self.timer = QtCore.QTimer()
        self.timer.setInterval(self.settings['step_ms'])
        self.timer.timeout.connect(self.tick)
        self.step = 0
        self.attempts: dict[str, int] = {}  # each calibration's last attempt: a lost one's timer must not end the next
        self.setup_ui()

    def setup_docks_and_widgets(self):
        settings_dock = Dock('Settings')
        settings_dock.addWidget(self.settings_tree)
        self.dockarea.addDock(settings_dock)
        log_dock = Dock('Log')
        self.log = QtWidgets.QListWidget()
        log_dock.addWidget(self.log)
        self.dockarea.addDock(log_dock, 'right', settings_dock)

    def connect_things(self):
        self.bind_workflow_actions(on_start=self.start_run, on_stop=self.stop_run, on_pause=self.pause_run,
                                   chart=PhasedChart(self))
        # the icons are Material Symbols bundled with PyMoDAQ (pymodaq_gui/resources/icons.toml)
        self.add_initialization('dark', 'Dark calibration', on_initialize=lambda: self.calibrate('dark'),
                                icon_name='brightness_3')
        self.add_initialization('wavelength', 'Wavelength calibration', requires=['dark'],
                                on_initialize=lambda: self.calibrate('wavelength'), icon_name='graphic_eq')
        # every state entered, a parent first: running, then moving
        self.workflow_chart.state_changed.connect(lambda state: self.log.addItem(f'run: {state}'))
        for name, init in self.initializations.items():
            init.state_changed.connect(lambda state, name=name: self.log.addItem(f'{name}: {state}'))

    def value_changed(self, param):
        if param.name() == 'step_ms':
            self.timer.setInterval(param.value())
        elif param.name() == 'gain':
            self.initializations['dark'].deinitialize()  # and so the wavelength calibration

    def calibrate(self, name: str):
        """Called once the calibration's chart is INITIALIZING (NEW or REDO): it takes a while"""
        attempt = self.attempts[name] = self.attempts.get(name, 0) + 1
        QtCore.QTimer.singleShot(self.settings['calibration_ms'], lambda: self.end_calibration(name, attempt))

    def end_calibration(self, name: str, attempt: int):
        if attempt != self.attempts[name]:
            return  # an attempt lost (the gain changed) and made again since: the new one tells its own outcome
        init: InitChart = self.initializations[name]
        if not self.settings['calibration_fails']:
            init.succeed()
        else:  # FAILED (orange), the run blocked, or, if allowed, the previous calibration kept (yellow)
            init.fail('the lamp did not light', keep_previous=self.settings['keep_previous'])

    def start_run(self):
        self.step = 0
        self.timer.start()  # the click then emits start: RUNNING, in its first phase, 'moving'

    def pause_run(self, pausing: bool):
        if pausing:
            self.timer.stop()
        else:
            self.timer.start()  # resuming enters RUNNING again, so its first phase: 'moving'

    def stop_run(self):
        self.timer.stop()
        self.end_workflow()  # nothing to wait for: the chart goes back to IDLE, without STOPPING

    def tick(self):
        """One phase per tick: move, then acquire"""
        if self.workflow_chart.is_in('moving'):
            self.workflow_chart.acquire()
        elif self.workflow_chart.is_in('acquiring'):
            self.step += 1
            self.log.addItem(f'step {self.step} acquired')
            if self.step >= self.settings['n_steps']:
                self.timer.stop()
                self.end_workflow()  # the run is over: back to IDLE, still calibrated
            else:
                self.workflow_chart.move()


def main():
    import sys
    from pymodaq_gui.qt_utils import mkQApp

    from pymodaq_gui.utils.shared_ui import SharedUI

    app = mkQApp('WorkflowChart')
    win, area = make_window(title='Initializations and a workflow chart of its own')
    shared_ui = SharedUI(widget=win, title='Workflow chart example')  # its menus, and the Application help
    shared_ui.affect_application(WorkflowChartApp(area))
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
