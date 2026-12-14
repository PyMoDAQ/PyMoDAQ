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
            for signal in self._signals(self._chart):
                try:
                    signal.disconnect(self._update)
                except (TypeError, RuntimeError):
                    pass
        self._chart = chart
        for signal in self._signals(chart):
            signal.connect(self._update)
        self._update()

    @staticmethod
    def _signals(chart: WorkflowChart) -> list:
        """Its states, and those of the initializations it requires (they tell whether it is ready)"""
        requirements_changed = getattr(chart, 'requirements_changed', None)
        return [chart.state_changed] + ([requirements_changed] if requirements_changed is not None else [])

    def _update(self, _state: Optional[str] = None) -> None:
        chart = self._chart
        self.led.set_state(chart.status())
        self.label.setText(chart.label())
