import os
from collections import OrderedDict
import numpy as np

from qtpy import QtWidgets, QtCore
import pytest
from pytest import fixture, approx
import qt_themes
from pymodaq.control_modules import daq_move as daqmv
from pymodaq.control_modules.daq_move import DAQ_Move
from pymodaq.control_modules.move_utility_classes import HW_SETTINGS_KEY as ACTUATOR_SETTINGS_KEY
from pymodaq.control_modules.utils import ControlModule
from pymodaq.control_modules.thread_commands import ControlToHardwareMove

from pymodaq_data import Q_
from pymodaq_utils.config import GlobalConfig

from pymodaq.utils.data import DataActuator

config = GlobalConfig()
config_viewer = config['pymodaq', 'viewer']


@fixture
def init_qt(qtbot):
    return qtbot


@fixture
def ini_daq_move_without_ui(init_qt):
    qtbot = init_qt
    prog = DAQ_Move()
    return prog, qtbot


@fixture
def ini_daq_move_ui(init_qt):
    qtbot = init_qt
    widget = QtWidgets.QWidget()
    qtbot.addWidget(widget)
    qt_themes.set_theme(theme=config('gui', 'style', 'theme')[0],
                        style=config('gui', 'style', 'style')[0])

    prog = DAQ_Move(widget)
    widget.show()
    yield prog, qtbot, widget
    prog.quit_fun()
    widget.close()


class TestMantatoryAttributes:
    def test_methods(self, ini_daq_move_without_ui):
        actuator, qtbot = ini_daq_move_without_ui
        assert 'units' in actuator.__dir__()
        assert hasattr(actuator, 'title')


class TestMethods:
    def test_overriden(self):
        assert ControlModule.stop_grab != DAQ_Move.stop_grab
        assert ControlModule.grab != DAQ_Move.grab
        assert ControlModule.quit_fun != DAQ_Move.quit_fun
        assert ControlModule.init_hardware != DAQ_Move.init_hardware


class TestDAQMove:
    def test_an_exception_of_the_plugin_while_moving_fails_the_move(self, ini_daq_move_without_ui, monkeypatch):
        """The exception is shown as an error of the module and the move is announced as failed, not done"""
        daq_move, qtbot = ini_daq_move_without_ui
        daq_move.actuator = 'Mock'
        plugin_class = daqmv.find_actuator_class_from_name('Mock')

        def refuse(self, value):
            raise ValueError('refused')
        monkeypatch.setattr(plugin_class, 'move_abs', refuse)
        with qtbot.waitSignal(daq_move.init_signal, timeout=10000):
            daq_move.init_hardware(True)
        done = []
        daq_move.move_done_signal.connect(done.append)

        with qtbot.waitSignal(daq_move.move_failed_signal, timeout=5000) as blocker:
            daq_move.move_abs(DataActuator(daq_move.title, data=3.))

        assert blocker.args[0] == daq_move.title
        assert 'refused' in blocker.args[1]
        assert done == []
        assert daq_move._in_error  # the status LED stays in error: the move_failed status does not clear it
        daq_move.quit_fun()

    def test_bounds_are_none_until_set_bounds_is_ticked(self, ini_daq_move_without_ui):
        daq_move, qtbot = ini_daq_move_without_ui
        assert daq_move.bounds() is None
        daq_move.settings.child(ACTUATOR_SETTINGS_KEY, 'bounds', 'min_bound').setValue(-2.)
        daq_move.settings.child(ACTUATOR_SETTINGS_KEY, 'bounds', 'max_bound').setValue(3.)
        daq_move.set_bounds_enabled(True)
        assert daq_move.settings[ACTUATOR_SETTINGS_KEY, 'bounds', 'is_bounds']
        assert daq_move.bounds() == (-2., 3.)
        daq_move.set_bounds_enabled(False)
        assert daq_move.bounds() is None

    def test_current_value_gets_the_title_as_origin(self, ini_daq_move_without_ui):
        """Reading current_value when its origin is empty sets the origin (it used to recurse for ever)"""
        daq_move, qtbot = ini_daq_move_without_ui
        daq_move._current_value.origin = ''

        assert daq_move.current_value.origin == daq_move.title

    def test_a_failed_move_keeps_the_error_of_the_ui(self, ini_daq_move_ui, monkeypatch):
        """The UI is not busy anymore after a failed move, but its status LED stays in error"""
        daq_move, qtbot, widget = ini_daq_move_ui
        daq_move.actuator = 'Mock'
        plugin_class = daqmv.find_actuator_class_from_name('Mock')

        def refuse(self, value):
            raise ValueError('refused')
        monkeypatch.setattr(plugin_class, 'move_abs', refuse)
        with qtbot.waitSignal(daq_move.init_signal, timeout=10000):
            daq_move.init_hardware_ui(True)

        with qtbot.waitSignal(daq_move.move_failed_signal, timeout=5000):
            daq_move.move_abs(DataActuator(daq_move.title, data=3.))

        assert daq_move.ui.move_done
        assert daq_move.ui._in_error
        daq_move.quit_fun()

    def test_buttons_send_one_command(self, ini_daq_move_ui):
        """Changing the actuator rebuilds the UI: buttons must not end up connected twice"""
        daq_move, qtbot, widget = ini_daq_move_ui
        daq_move.actuator = 'Mock'
        with qtbot.waitSignal(daq_move.init_signal, timeout=10000):
            daq_move.init_hardware_ui(True)

        commands = []
        daq_move.command_hardware.connect(lambda cmd: commands.append(cmd.command))
        ui = daq_move.ui
        ui.abs_value_sb_bis.setValue(5.)
        for button, command in ((ui.find_home_pb, ControlToHardwareMove.MOVE_HOME),
                                (ui.move_abs_pb, ControlToHardwareMove.MOVE_ABS),
                                (ui.move_rel_plus_pb, ControlToHardwareMove.MOVE_REL),
                                (ui.move_rel_minus_pb, ControlToHardwareMove.MOVE_REL),
                                (ui.stop_pb, ControlToHardwareMove.STOP_MOTION)):
            commands.clear()
            button.click()
            qtbot.wait(200)
            assert commands.count(command) == 1
        daq_move.quit_fun()

    def test_plugin_sets_default_values(self, ini_daq_move_ui):
        """The plugin can change the red, green and relative values of the UI with set_default_values"""
        daq_move, qtbot, widget = ini_daq_move_ui
        daq_move.actuator = 'Mock'
        with qtbot.waitSignal(daq_move.init_signal, timeout=10000):
            daq_move.init_hardware_ui(True)

        plugin = daq_move.controller_and_thread.thread._hardwares[daq_move.title].plugin
        red_value, green_value, relative_value = -3., 7., 0.25
        plugin.set_default_values(red=red_value, green=green_value, relative=relative_value)
        qtbot.wait(200)

        assert daq_move.settings['main_settings', 'default_value_red'] == red_value
        assert daq_move.settings['main_settings', 'default_value_green'] == green_value
        assert daq_move.settings['main_settings', 'default_value_relative'] == relative_value
        # the UI shows the values in its own unit
        assert daq_move.ui.abs_value_sb_red.value() == approx(Q_(red_value, daq_move.units).m_as(daq_move.ui._unit))
        assert daq_move.ui.abs_value_sb_green.value() == approx(Q_(green_value, daq_move.units).m_as(daq_move.ui._unit))
        daq_move.quit_fun()

    def test_data_emit(self, ini_daq_move_ui):
        daq_move, qtbot, widget = ini_daq_move_ui
        daq_move.actuator = 'Mock'

        with qtbot.waitSignal(daq_move.init_signal, timeout=10000) as blocker:
            daq_move.init_hardware_ui(True)
        assert blocker.args[0] is True

        POSITION = 34.5
        TIMEOUT = int(2 * daq_move.settings[ACTUATOR_SETTINGS_KEY, 'tau'])
        with qtbot.waitSignal(daq_move.move_done_signal, timeout=TIMEOUT) as blocker:
            with qtbot.waitSignal(daq_move.current_value_signal, timeout=1000) as val_blocker:
                daq_move.move_abs(POSITION)
        assert isinstance(val_blocker.args[0], DataActuator)
        assert val_blocker.args[0].name == daq_move.title

        data = blocker.args[0]
        assert isinstance(data, DataActuator)

        assert data.value() == pytest.approx(POSITION,
                                             abs=daq_move.settings[ACTUATOR_SETTINGS_KEY, 'epsilon'])
        assert data.name == daq_move.title

        daq_move.quit_fun()
        leco = getattr(daq_move, '_leco_client', None)
        if leco is not None:
            thread = getattr(leco, 'thread', None)
            if thread is not None:
                thread.join(timeout=5.0)
        QtWidgets.QApplication.processEvents()

    def test_axis_change_reads_the_position_of_the_new_axis(self, ini_daq_move_ui):
        """The position of the new axis is asked after the axis was sent to the plugin thread, without a move

        The hardware thread is not started: the commands are recorded where the module emits them (a real thread
        sends a Parameter through a signal, and PySide6 6.11 aborts at random when its wrapper is deleted there).
        """
        daq_move, qtbot, widget = ini_daq_move_ui
        daq_move.actuator = 'Mock'
        sent = []
        daq_move._update_settings_signal.connect(lambda change: sent.append(('update', change['param'].name())))
        daq_move.command_hardware.connect(lambda cmd: sent.append((cmd.command,)))
        second_axis = daq_move.axis_names[1]

        daq_move.axis_name = second_axis  # not initialized: nothing to read
        assert ('update', 'axis') in sent
        assert (ControlToHardwareMove.GET_ACTUATOR_VALUE,) not in sent

        sent.clear()
        daq_move._controller_and_thread.initialized = True
        try:
            daq_move.axis_name = daq_move.axis_names[0]
        finally:
            daq_move._controller_and_thread.initialized = False
        assert sent == [('update', 'axis'), (ControlToHardwareMove.GET_ACTUATOR_VALUE,)]

    def test_axis_management(self, ini_daq_move_ui):
        daq_move, qtbot, widget = ini_daq_move_ui
        daq_move.actuator = 'Mock'
        pass


def test_continuous_save_toolbar_group(ini_daq_move_ui):
    """DAQ_Move gets the same Continuous Save toolbar group as DAQ_Viewer, in one slot"""
    daq_move, qtbot, widget = ini_daq_move_ui
    ui = daq_move.ui

    button = next(child for child in ui.toolbar.findChildren(QtWidgets.QToolButton)
                  if child.defaultAction() is ui.get_action('continuous_save'))
    assert [action.text() for action in button.menu().actions()] == ['New file', 'Browse file']
    assert ui.get_action('continuous_save').isCheckable()


class TestActuatorSelection:
    @staticmethod
    def menu_tree(menu):
        """The menu as nested lists: the name of an action, or {submenu: [...]}"""
        tree = []
        for action in menu.actions():
            if action.menu() is not None:
                tree.append({action.text(): TestActuatorSelection.menu_tree(action.menu())})
            else:
                tree.append(action.text())
        return tree

    def test_actuators_are_grouped_in_the_menu_as_the_add_menus(self, ini_daq_move_ui):
        actuator, qtbot, widget = ini_daq_move_ui
        ui = actuator.ui
        ui.actuators = ['PI', 'BSPiezoMirror', 'CookbookDll', 'TCPServer', 'Mock']

        assert self.menu_tree(ui.actuator_selector.menu) == [
            {'Remote': ['TCPServer']},
            {'Mock': ['BSPiezoMirror', 'Mock', {'Cookbook': ['CookbookDll']}]},
            {'Plugin': ['PI']},
        ]
        assert sorted(ui.actuators) == ['BSPiezoMirror', 'CookbookDll', 'Mock', 'PI', 'TCPServer']

    def test_the_first_actuator_is_selected_and_shown_by_its_name(self, ini_daq_move_ui):
        actuator, qtbot, widget = ini_daq_move_ui
        ui = actuator.ui
        ui.actuators = ['PI', 'CookbookDll']
        assert ui.actuator == 'CookbookDll'  # the first one of the groups, as the menu shows them
        assert ui.actuator_selector.text() == 'CookbookDll'

    def test_choosing_an_actuator_is_sent_to_the_module(self, ini_daq_move_ui):
        actuator, qtbot, widget = ini_daq_move_ui
        ui = actuator.ui
        ui.actuators = ['PI', 'CookbookDll']
        with qtbot.waitSignal(ui.command_sig, timeout=1000) as blocker:
            ui.actuator = 'PI'
        assert blocker.args[0].attribute == 'PI'

    def test_a_click_in_the_menu_chooses_the_actuator(self, ini_daq_move_ui):
        actuator, qtbot, widget = ini_daq_move_ui
        ui = actuator.ui
        ui.actuators = ['PI', 'CookbookDll']
        plugin_menu = next(action.menu() for action in ui.actuator_selector.menu.actions()
                           if action.text() == 'Plugin')
        with qtbot.waitSignal(ui.command_sig, timeout=1000) as blocker:
            plugin_menu.actions()[0].trigger()
        assert blocker.args[0].attribute == 'PI'
        assert ui.actuator == 'PI'
