"""The state of a workflow in a status bar: an LED and a label, following a WorkflowChart"""
from __future__ import annotations

from typing import Optional

from qtpy import QtWidgets

from pymodaq_gui.managers.workflow_chart import WorkflowChart
from pymodaq_gui.qt_utils import theme_signaller
from pymodaq_gui.utils.status_palette import Status, StatusPalette
from pymodaq_gui.utils.widgets.multistate_led import MultistateLED

__all__ = ['WorkflowStatus']


class WorkflowStatus(QtWidgets.QWidget):
    """An LED, colored from the state's status (:attr:`WorkflowChart.STATUS`), and the state's label
    (:meth:`WorkflowChart.label`, with the sub-state if any). :meth:`set_chart` follows another chart."""

    def __init__(self, chart: Optional[WorkflowChart] = None, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        self.led = MultistateLED(states=self._led_states(), readonly=True, size=14)
        self.label = QtWidgets.QLabel()
        layout.addWidget(self.led)
        layout.addWidget(self.label)
        self.setToolTip('State of the workflow')
        self._chart: Optional[WorkflowChart] = None
        theme_signaller.theme_changed.connect(self._on_theme_changed)
        if chart is not None:
            self.set_chart(chart)

    @staticmethod
    def _led_states() -> list:
        return [(status, StatusPalette.color(status)) for status in Status]

    def _on_theme_changed(self, _theme=None) -> None:
        state = self.led.get_state()
        self.led.set_states(self._led_states())
        self.led.set_state(state)

    @property
    def chart(self) -> Optional[WorkflowChart]:
        return self._chart

    def set_chart(self, chart: WorkflowChart) -> None:
        if self._chart is not None:
            try:
                self._chart.state_changed.disconnect(self._update)
            except (TypeError, RuntimeError):
                pass
        self._chart = chart
        chart.state_changed.connect(self._update)
        self._update()

    def _update(self, _state: Optional[str] = None) -> None:
        chart = self._chart
        state = chart.state
        self.led.set_state(chart.STATUS.get(state, Status.RUNNING))
        self.label.setText(chart.label())
