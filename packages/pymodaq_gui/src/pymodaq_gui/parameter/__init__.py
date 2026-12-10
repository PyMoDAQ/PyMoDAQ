from contextlib import contextmanager
from functools import partial
from typing import Any

import qtpy
from qtpy import QtWidgets

from pyqtgraph.parametertree import parameterTypes, Parameter, ParameterTree
from . import pymodaq_ptypes


__parameter_value_old_fun = Parameter.value
def __parameter_value_monkey_path(self):
    try:
        return __parameter_value_old_fun(self)
    except ValueError:
        return None

Parameter.value = __parameter_value_monkey_path


if qtpy.API == 'pyside6':
    # PySide6 does not see the invisible root item of a QTreeWidget deleted with its tree, and pyqtgraph keeps a
    # reference to it. Once its memory is reused, PySide6 returns this stale item in place of the new object (a
    # QAction returned as a QTreeWidgetItem) or frees it a second time
    import shiboken6
    from pyqtgraph.widgets.TreeWidget import TreeWidget

    def _invalidate(item, *args):
        shiboken6.invalidate(item)

    __tree_widget_old_init = TreeWidget.__init__

    def __tree_widget_init_monkey_patch(self, *args, **kwargs):
        __tree_widget_old_init(self, *args, **kwargs)
        self.destroyed.connect(partial(_invalidate, self.invisibleRootItem()._real_item))

    TreeWidget.__init__ = __tree_widget_init_monkey_patch



class ParameterTree(ParameterTree):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.header().setVisible(True)
        self.header().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        #self.header().setMinimumSectionSize(150)
