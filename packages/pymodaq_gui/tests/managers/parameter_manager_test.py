
1  # -*- coding: utf-8 -*-
"""
Created the 07/11/2023

@author: Sebastien Weber
"""
from collections import OrderedDict
import pint.errors
import pytest
from qtpy import QtWidgets


from pymodaq_gui.parameter import Parameter
from pymodaq_data import Q_

from pymodaq_gui.examples.parameter_ex import ParameterEx
from pymodaq_gui.parameter.utils import (getValues,getStruct,
    iter_children_params, compareParameters,
    compareStructureParameter, compareValuesParameter, getValues)
from pymodaq_gui.utils.widgets.table import TableModel
from pymodaq_gui.managers.parameter_manager import ParameterManager




@pytest.fixture
def ini_qt_widget(init_qt):
    qtbot = init_qt
    widget = QtWidgets.QWidget()
    qtbot.addWidget(widget)
    widget.show()
    yield qtbot, widget
    widget.close()


class RealParameterManager(ParameterManager):
    params = [{'title': 'Numbers:', 'name': 'numbers', 'type': 'group', 'children': [
        {'title': 'Standard float', 'name': 'afloat', 'type': 'float', 'value': 20., 'min': 1.,
         'tip': 'displays this text as a tooltip'},
        {'title': 'Linear Slide float', 'name': 'linearslidefloat', 'type': 'slide', 'value': 50,
         'default': 50, 'min': 0,
         'max': 123, 'subtype': 'linear'},
        {'title': 'Log Slide float', 'name': 'logslidefloat', 'type': 'slide', 'value': 50,
         'default': 50, 'min': 1e-5,
         'max': 1e5, 'subtype': 'log'},
    ]}]



class ActivationParameterManager(ParameterManager):
    params = [{'title': 'Go', 'name': 'go', 'type': 'action'},
              {'title': 'Go with LED', 'name': 'go_led', 'type': 'action_led', 'value': 'false'},
              {'title': 'A value', 'name': 'value', 'type': 'int', 'value': 1}]

    def __init__(self):
        super().__init__()
        self.activated = []
        self.changed = []

    def param_activated(self, param):
        self.activated.append(param.name())

    def value_changed(self, param):
        self.changed.append(param.name())


def test_activation_of_an_action_is_given_to_param_activated(qtbot):
    param_manager = ActivationParameterManager()

    param_manager.settings.child('go').activate()
    param_manager.settings.child('go_led').activate()
    param_manager.settings.child('value').setValue(2)

    assert param_manager.activated == ['go', 'go_led']
    assert param_manager.changed == ['value']  # an activation is not a change of value


def test_parameter_manager_trace(qtbot):
    param_manager = RealParameterManager()
    tree = param_manager.settings_tree
    tree.show()

    # Assertions
    assert hasattr(tree, 'header')
    assert hasattr(tree, 'setMinimumHeight')
    assert hasattr(tree, 'listAllItems')

    # Optional: manually clean up to avoid qtbot deletion issues
    tree.close()
    tree.deleteLater()


def test_save(qtbot, tmp_path):
    ptree = ParameterEx()
    qtbot.addWidget(ptree.settings_tree)
    ptree.settings_tree.show()

    file_path = tmp_path.joinpath('settings.xml')
    ptree.save_settings_slot(file_path)

    ptree.settings_tree.close()
    ptree.settings_tree.deleteLater()


def test_load(qtbot, tmp_path):
    ptree = ParameterEx()
    qtbot.addWidget(ptree.settings_tree)
    ptree.settings_tree.show()

    file_path = tmp_path.joinpath('settings.xml')
    ptree.save_settings_slot(file_path)

    parameter_copy = Parameter.create(name='settings', type='group', children=ParameterEx.params)
    assert compareValuesParameter(ptree.settings, parameter_copy, with_self=False)

    parameters = iter_children_params(ptree.settings, childlist=[])
    parameters_copy = iter_children_params(parameter_copy, childlist=[])

    for parameter in parameters:
        if not parameter.hasChildren() and 'group' not in parameter.opts['type']:
            #default_parameter = Parameter.create(name='settings', type=parameter.opts['type'])
            default_parameter = Parameter.create(**parameter.opts)

            if not 'table' in parameter.opts['type']:
                item = default_parameter.makeTreeItem(0)
                if hasattr(item, 'widget'):
                    parameter.setValue(item.widget.value())
            elif 'tablewidget' == parameter.opts['type']:
                parameter.setValue(OrderedDict(key1='data10', key2='25'))
            elif 'tabular_table' == parameter.opts['type']:
                parameter.setValue(TableModel([[0.5, 0.2, 0.6]], ['value20', 'val2', '555']))

    parameters = iter_children_params(ptree.settings, childlist=[])
    parameters_copy = iter_children_params(parameter_copy, childlist=[])
    for parameter, pcopy in zip(parameters, parameters_copy):
        if 'value' in parameter.opts:
            if parameter.value() != pcopy.value():
                print(parameter)
    assert compareValuesParameter(ptree.settings, parameter_copy, with_self=False)
    assert compareStructureParameter(ptree.settings, parameter_copy)

    ptree.update_settings_slot(file_path)
    parameters = iter_children_params(ptree.settings, childlist=[])

    for parameter, pcopy in zip(parameters, parameters_copy):
        if 'value' in parameter.opts:
            if parameter.value() != pcopy.value():
                print(parameter)

    assert compareValuesParameter(ptree.settings, parameter_copy, with_self=False)
    assert compareStructureParameter(ptree.settings, parameter_copy)

    ptree.settings_tree.close()
    ptree.settings_tree.deleteLater()

def test_tree_shown_with_its_window(qtbot):
    """Settings set before the tree is shown (the usual case) must not leave it hidden when its window is shown"""
    manager = RealParameterManager()
    window = manager.settings_tree
    qtbot.addWidget(window)
    window.show()
    assert manager.tree.isVisible()


def test_batch_update_keeps_a_visible_tree_visible(qtbot):
    manager = RealParameterManager()
    window = manager.settings_tree
    qtbot.addWidget(window)
    window.show()
    with manager.tree_batch_update():
        manager.settings = manager.create_parameter(RealParameterManager.params)
    assert manager.tree.isVisible()


def test_q_from_param_with_a_parameter_or_names():
    class UnitsManager(ParameterManager):
        params = [{'title': 'Ramp', 'name': 'ramp', 'type': 'group', 'children': [
            {'title': 'Length', 'name': 'length', 'type': 'float', 'value': 1.5, 'suffix': 'mm',
             'siPrefix': False}]}]

    manager = UnitsManager()
    by_path = manager.q_from_param('ramp', 'length')
    assert by_path.m_as('um') == pytest.approx(1500.)
    assert manager.q_from_param(manager.settings.child('ramp', 'length')) == by_path
    assert manager.q_from_param(manager.settings.child('ramp'), 'length') == by_path


class UnitsManager(ParameterManager):
    params = [{'title': 'Ramp', 'name': 'ramp', 'type': 'group', 'children': [
        {'title': 'Length', 'name': 'length', 'type': 'float', 'value': 1.5, 'suffix': 'mm', 'siPrefix': False},
        {'title': 'Name', 'name': 'label', 'type': 'str', 'value': 'ramp'}]}]


class TestParamFromQ:
    def test_with_names(self):
        manager = UnitsManager()
        manager.param_from_q(Q_(2, 'cm'), 'ramp', 'length')
        assert manager.settings['ramp', 'length'] == pytest.approx(20.)  # expressed in the suffix: mm
        assert manager.settings.child('ramp', 'length').opts['suffix'] == 'mm'

    def test_with_a_parameter_or_a_parameter_and_names(self):
        manager = UnitsManager()
        manager.param_from_q(Q_(3, 'mm'), manager.settings.child('ramp', 'length'))
        assert manager.settings['ramp', 'length'] == pytest.approx(3.)

        manager.param_from_q(Q_(4, 'mm'), manager.settings.child('ramp'), 'length')
        assert manager.settings['ramp', 'length'] == pytest.approx(4.)

    def test_is_the_inverse_of_q_from_param(self):
        manager = UnitsManager()
        quantity = Q_(12.5, 'um')
        manager.param_from_q(quantity, 'ramp', 'length')
        assert manager.q_from_param('ramp', 'length') == quantity

    def test_update_units(self):
        manager = UnitsManager()
        manager.param_from_q(Q_(2, 'm'), 'ramp', 'length', update_units=True)
        param = manager.settings.child('ramp', 'length')
        assert param.opts['suffix'] == 'm'
        assert param.value() == pytest.approx(2.)

    def test_incompatible_units(self):
        manager = UnitsManager()
        with pytest.raises(pint.errors.DimensionalityError):
            manager.param_from_q(Q_(2, 's'), 'ramp', 'length')
        assert manager.settings['ramp', 'length'] == pytest.approx(1.5)  # untouched

    def test_non_numeric_parameter(self):
        manager = UnitsManager()
        with pytest.raises(pint.errors.PintTypeError):
            manager.param_from_q(Q_(2, 'mm'), 'ramp', 'label')

    def test_unknown_parameter(self):
        manager = UnitsManager()
        with pytest.raises(KeyError):
            manager.param_from_q(Q_(2, 'mm'), 'ramp', 'unknown')

    def test_emits_value_changed(self, qtbot):
        manager = UnitsManager()
        with qtbot.waitSignal(manager.settings.child('ramp', 'length').sigValueChanged, timeout=500):
            manager.param_from_q(Q_(2, 'mm'), 'ramp', 'length')
