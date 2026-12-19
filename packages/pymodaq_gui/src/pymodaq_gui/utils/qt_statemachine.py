"""Qt's state machine classes, from wherever the active Qt binding keeps them

PyQt5 has them in QtCore; PyQt6 and PySide6 in a QtStateMachine module of their own, which qtpy maps for PySide6
only: PyQt6's is imported directly. Import them from here: ``from pymodaq_gui.utils.qt_statemachine import QStateMachine, QState``.
"""
import qtpy

if qtpy.PYQT6:
    from PyQt6.QtStateMachine import (QAbstractTransition, QFinalState, QHistoryState, QSignalTransition, QState,
                                      QStateMachine)
elif qtpy.PYSIDE6:
    from qtpy.QtStateMachine import (QAbstractTransition, QFinalState, QHistoryState, QSignalTransition, QState,
                                     QStateMachine)
elif qtpy.PYQT5:
    from PyQt5.QtCore import (QAbstractTransition, QFinalState, QHistoryState, QSignalTransition, QState,
                              QStateMachine)
else:  # pragma: no cover
    raise ImportError(f'No QStateMachine known for the Qt binding {qtpy.API_NAME}')

__all__ = ['QAbstractTransition', 'QFinalState', 'QHistoryState', 'QSignalTransition', 'QState', 'QStateMachine']
