from collections import OrderedDict

from qtpy import QtWidgets, QtCore
import numpy as np
import pytest

from pymodaq_utils.math_utils import gauss1D
from pymodaq_gui.plotting.data_viewers.viewer0D import Viewer0D
from pymodaq_data import data as data_mod


@pytest.fixture
def init_viewer0d(qtbot):
    form = QtWidgets.QWidget()
    prog = Viewer0D(form)
    form.show()
    qtbot.addWidget(form)
    yield prog, qtbot
    form.close()


class Data0D:
    num = 0

    def __init__(self, Npts=11):
        self.x = np.linspace(0, 200, Npts)
        self.y1 = gauss1D(self.x, 75, 25)
        self.y2 = gauss1D(self.x, 120, 50, 2)

    def __iter__(self):
        return iter([data_mod.DataRaw('data0D',
                                      data=[np.array((self.y1[ind],)), np.array((self.y2[ind],))])
                     for ind in range(len(self.x))])

    def __next__(self):
        if self.num > len(self.x):
            raise StopIteration
        else:
            self.num += 1
            return self.num - 1


class TestViewer0D:
    def test_init(self, init_viewer0d):
        prog, qtbot = init_viewer0d
        assert isinstance(prog, Viewer0D)
        assert isinstance(prog.parent, QtWidgets.QWidget)
        assert prog.title == 'Viewer0D'
        
        prog = Viewer0D(None)
        assert isinstance(prog.parent, QtWidgets.QWidget)
        prog.parent.deleteLater()

    def test_actions(self, init_viewer0d):
        prog, qtbot = init_viewer0d
        for action_name in ['clear', 'Nhistory', 'show_data_as_list']:
            assert prog.view.has_action(action_name)
        prog.parent.deleteLater()

    def test_clear_action(self, init_viewer0d):
        prog, qtbot = init_viewer0d

        for data in Data0D():
            prog.show_data(data)
            QtWidgets.QApplication.processEvents()

        assert prog.view.data_displayer.axis.size != 0

        prog.view.get_action('clear').trigger()

        assert prog.view.data_displayer.axis.size == 0
        prog.parent.deleteLater()
    def test_show_datalist(self, init_viewer0d):
        prog, qtbot = init_viewer0d

        prog.parent.show()

        prog.view.get_action('show_data_as_list').trigger()
        assert prog.view.values_list.isVisible()
        prog.view.get_action('show_data_as_list').trigger()
        assert not prog.view.values_list.isVisible()
        prog.parent.deleteLater()

    def test_show_datalist_includes_label_and_units(self, init_viewer0d):
        """The numbers list shows each channel's label and unit, not just the bare value
        (see issue #1420)."""
        prog, qtbot = init_viewer0d

        prog.view.get_action('show_data_as_list').trigger()

        prog.show_data(data_mod.DataRaw('data0D', data=[np.array([1.23e-6]), np.array([42.0])],
                                        labels=['Pressure', 'Temperature'], units='mbar'))

        assert prog.view.values_list.count() == 2
        assert prog.view.values_list.item(0).text() == 'Pressure: 1.230e-06 mbar'
        assert prog.view.values_list.item(1).text() == 'Temperature: 4.200e+01 mbar'
        prog.parent.deleteLater()

    def test_clear_data(self, init_viewer0d):
        prog, qtbot = init_viewer0d

        for data in Data0D():
            prog.show_data(data)
            QtWidgets.QApplication.processEvents()
        
        assert prog.view.data_displayer.axis.size != 0
        prog.view.data_displayer.clear_data()
        assert prog.view.data_displayer.axis.size == 0
        prog.parent.deleteLater()
