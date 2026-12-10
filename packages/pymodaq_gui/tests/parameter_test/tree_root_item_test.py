"""A deleted tree must not leave a stale root item that PySide6 would return in place of a new object"""
import qtpy
import pytest
from qtpy import QtCore, QtWidgets

from pyqtgraph.parametertree import ParameterTree as PyqtgraphTree

from pymodaq_gui.parameter import Parameter, ParameterTree


@pytest.mark.skipif(qtpy.API != 'pyside6', reason='PySide6 only')
@pytest.mark.parametrize('tree_class', [ParameterTree, PyqtgraphTree])
def test_root_item_invalid_once_the_tree_is_deleted(qtbot, tree_class):
    import shiboken6
    tree = tree_class()
    tree.setParameters(Parameter.create(name='settings', type='group',
                                        children=[{'name': 'value', 'type': 'int', 'value': 1}]))
    root = tree.invisibleRootItem()._real_item
    tree.deleteLater()
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    assert not shiboken6.isValid(root)
