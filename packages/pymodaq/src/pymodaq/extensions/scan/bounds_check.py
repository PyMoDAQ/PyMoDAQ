"""The scan's positions checked against its actuators' bounds, before it starts

A DAQ_Move whose Bounds are set (Set Bounds, Min, Max) clips a target outside them, and the Dashboard then stops the
scan: a scan going past them would run until its first point out of bounds. Its positions are all known before Start,
so DAQScan checks them first (see :func:`find_out_of_bounds`) and asks the user (see :class:`OutOfBoundsDialog`): start
with these bounds ignored for this scan, or cancel.

An actuator tells its bounds with a ``bounds()`` method: None, or ``(lo, hi)``, in the units of the scan's positions.
One without the method has none.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np
from qtpy import QtWidgets

__all__ = ['OutOfBounds', 'find_out_of_bounds', 'sends_its_positions', 'OutOfBoundsDialog', 'describe']


@dataclass
class OutOfBounds:
    """An actuator some of whose scan positions are outside its bounds"""
    title: str
    bounds: tuple[float, float]
    asked: tuple[float, float]  # the scan's lowest and highest position for it
    n_outside: int
    n_points: int


def bounds_of(actuator) -> Optional[tuple[float, float]]:
    method = getattr(actuator, 'bounds', None)
    return method() if callable(method) else None


def sends_its_positions(scanner) -> bool:
    """Whether *scanner* sends its actuators its ``positions`` (ScannerBase's ``data_actuator_at``); one that
    reimplements it may send them other values (see ScannerBase.data_actuator_at), so its positions say nothing of
    the moves"""
    from pymodaq.utils.scanner.scan_factory import ScannerBase
    method = getattr(type(scanner), 'data_actuator_at', None)
    return method is None or method is ScannerBase.data_actuator_at


def find_out_of_bounds(actuators: Sequence, positions: Optional[np.ndarray]) -> list[OutOfBounds]:
    """The actuators whose positions in *positions* (a scan's: one row per step, one column per actuator, in
    *actuators*' order) are outside their bounds; none for a scan whose positions are not known in advance"""
    if positions is None:
        return []
    positions = np.asarray(positions, dtype=float)
    if positions.ndim == 1:
        positions = positions[:, np.newaxis]
    if positions.size == 0 or positions.shape[1] != len(actuators):
        return []
    found = []
    for actuator, column in zip(actuators, positions.T):
        bounds = bounds_of(actuator)
        if bounds is None:
            continue
        lo, hi = bounds
        outside = int(np.count_nonzero(~((column >= lo) & (column <= hi))))  # a NaN is outside too
        if outside:
            found.append(OutOfBounds(actuator.title, (lo, hi), (float(np.nanmin(column)), float(np.nanmax(column))),
                                     outside, len(column)))
    return found


def describe(found: Sequence[OutOfBounds]) -> str:
    """One line per actuator, for a status message or a log"""
    return '; '.join(f'{item.title}: {item.n_outside} of {item.n_points} points outside its bounds '
                     f'{item.bounds[0]:g} to {item.bounds[1]:g} (the scan asks {item.asked[0]:g} to {item.asked[1]:g})'
                     for item in found)


class OutOfBoundsDialog(QtWidgets.QDialog):
    """The actuators whose scan positions are outside their bounds, in a table: start with their bounds ignored for
    this scan only, or cancel the scan"""

    COLUMNS = ('Actuator', 'Bounds', 'Scan asks', 'Points outside')

    def __init__(self, found: Sequence[OutOfBounds], parent: Optional[QtWidgets.QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle('Scan outside the actuators\' bounds')
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(
            'Some positions of this scan are outside the bounds set on their actuators.\n'
            'Started as is, the scan would stop at its first point out of bounds.'))
        self.table = QtWidgets.QTableWidget(len(found), len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        for row, item in enumerate(found):
            for column, text in enumerate((item.title, f'{item.bounds[0]:g} to {item.bounds[1]:g}',
                                           f'{item.asked[0]:g} to {item.asked[1]:g}',
                                           f'{item.n_outside} / {item.n_points}')):
                self.table.setItem(row, column, QtWidgets.QTableWidgetItem(text))
        self.table.resizeColumnsToContents()
        layout.addWidget(self.table)
        buttons = QtWidgets.QDialogButtonBox()
        self.start_button = buttons.addButton('Ignore these bounds for this scan and start',
                                              QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.cancel_button = buttons.addButton(QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.cancel_button.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
