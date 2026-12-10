"""The ParameterTree of PyMoDAQ"""
from __future__ import annotations

from pyqtgraph.parametertree import ParameterTree as PyqtgraphParameterTree
from qtpy import QtCore, QtWidgets

from pymodaq_gui.parameter.tree_scaling import TreeScaler
from pymodaq_gui.qt_utils import get_tree_font_size, tree_font_signaller


class ParameterTree(PyqtgraphParameterTree):
    """A pyqtgraph ParameterTree whose entries can be given different sizes

    The size of an entry is the font size of the trees (``tree_font_size`` in the ``[style]`` section of the gui
    configuration, the one of the system by default) times the ``scale`` option of its parameter (1 by default), see
    :mod:`~pymodaq_gui.parameter.tree_scaling`.
    """

    def __init__(self, *args, **kwargs):
        self._scaler: TreeScaler | None = None  # events and clear() may come before it is created
        super().__init__(*args, **kwargs)

        self.header().setVisible(True)
        self.header().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        #self.header().setMinimumSectionSize(150)
        self._scaler = TreeScaler(self)
        self._scaler.set_font_size(get_tree_font_size())
        tree_font_signaller.size_changed.connect(self._scaler.set_font_size)

    def addParameters(self, param, root=None, depth=0, showTop=True):
        super().addParameters(param, root=root, depth=depth, showTop=showTop)
        if root is None and self._scaler is not None:
            self._scaler.follow(param)

    def rowsInserted(self, parent: QtCore.QModelIndex, start: int, end: int) -> None:
        # not the signal of model(): PySide6 may return a stale object instead of the model
        super().rowsInserted(parent, start, end)
        if getattr(self, '_scaler', None) is not None:
            self._scaler.apply_later()

    def clear(self):
        if self._scaler is not None:
            self._scaler.unfollow_all()
        super().clear()

    def event(self, event: QtCore.QEvent) -> bool:
        if event.type() != QtCore.QEvent.Type.FontChange or getattr(self, '_scaler', None) is None:
            return super().event(event)
        self._scaler.restore()  # pyqtgraph updates the fonts of the groups: from the original ones
        try:
            return super().event(event)
        finally:
            self._scaler.apply()
