# -*- coding: utf-8 -*-
"""
Created the 28/10/2022

@author: Sebastien Weber
"""
import numpy as np
import pint.errors
import pytest
from qtpy import QtWidgets
from pymodaq_gui.parameter import Parameter, ParameterTree
from pymodaq_gui.parameter import utils as putils
from pymodaq_utils.utils import find_objects_in_list_from_attr_name_val
from pymodaq_data import Q_


params = [
    {'title': 'Main Settings:', 'name': 'main_settings', 'expanded': False, 'type': 'group', 'children': [
        {'title': 'DAQ type:', 'name': 'DAQ_type', 'type': 'list', 'limits': ['DAQ0D', 'DAQ1D', 'DAQ2D', 'DAQND'],
         'readonly': True},
        {'title': 'axis names:', 'name': 'axis', 'type': 'list',
         'limits': {'DAQ0D': 0, 'DAQ1D': 1, 'DAQ2D': 2, 'DAQND': 3}, 'readonly': True},
        {'title': 'Detector type:', 'name': 'detector_type', 'type': 'str', 'value': '', 'readonly': True},
        {'title': 'Nviewers:', 'name': 'Nviewers', 'type': 'int', 'value': 1, 'min': 1, 'default': 1,
         'readonly': True},
    ]},
]
params1 = [
    {'title': 'Numbers:', 'name': 'numbers', 'type': 'group', 'children': [
        {'title': 'Standard float', 'name': 'afloat', 'type': 'float', 'value': 20., 'min': 1.,
            'tip': 'displays this text as a tooltip','children':
                [{'title': 'Standard int:', 'name': 'aint', 'type': 'int', 'value': 20}]},
        ]},
]
# No min for afloat ==) False, True, True
params2 = [
    {'title': 'Numbers:', 'name': 'numbers', 'type': 'group', 'children': [
        {'title': 'Standard float', 'name': 'afloat', 'type': 'float', 'value': 20.,
            'tip': 'displays this text as a tooltip','children':
                [{'title': 'Standard int:', 'name': 'aint', 'type': 'int', 'value': 20}]},
    ]},
]
# No children in afloat ==) False, False, False
params3 = [
    {'title': 'Numbers:', 'name': 'numbers', 'type': 'group', 'children': [
        {'title': 'Standard float', 'name': 'afloat', 'type': 'float', 'value': 20., 'min': 1.,
            'tip': 'displays this text as a tooltip','children':
                []},
    ]},
]
# Different value in afloat ==) False, False, True
params4 = [
    {'title': 'Numbers:', 'name': 'numbers', 'type': 'group', 'children': [
        {'title': 'Standard float', 'name': 'afloat', 'type': 'float', 'value': 10., 'min': 1.,
            'tip': 'displays this text as a tooltip','children':
                [{'title': 'Standard int:', 'name': 'aint', 'type': 'int', 'value': 20}]},
    ]},
]    

P1 = Parameter.create(name='settings1', type='group', children=params1)
P2 = Parameter.create(name='settings2', type='group', children=params2)
P3 = Parameter.create(name='settings3', type='group', children=params3)
P4 = Parameter.create(name='settings4', type='group', children=params4)
P1_bool = Parameter.create(name='settings1', type='bool', children=params1)
P1_noedit = Parameter.create(name='settings1', type='group', children=params1, editable=False)

def test_iter_children_params():
    settings = Parameter.create(name='settings', type='group', children=params)
    param_list = putils.iter_children_params(settings,childlist=[],filter_type=['group'])
    assert all([p.type() != 'group' for p in param_list])
    param_list = putils.iter_children_params(settings,childlist=[],filter_name=['axis'])
    assert all([p.name() != 'axis' for p in param_list])
    param_list = putils.iter_children_params(settings,childlist=[],filter_name=['axis'],select_filter=True)
    assert all([p.name() == 'axis' for p in param_list])
    param_list = putils.iter_children_params(settings,childlist=[],filter_type=['group'],select_filter=True)
    assert all([p.type() == 'group' for p in param_list])

def test_iter_children_params_new_list_each_call():
    settings = Parameter.create(name='settings', type='group', children=params)
    first = putils.iter_children_params(settings)
    second = putils.iter_children_params(settings)
    assert first is not second
    assert len(first) == len(second) > 0
    assert putils.iter_children(settings) is not putils.iter_children(settings)


def test_iter_children_filters():
    settings = Parameter.create(name='settings', type='group', children=params)
    names = putils.iter_children(settings)
    assert 'axis' in names
    names = putils.iter_children(settings, filter_name=['axis'])
    assert 'axis' not in names
    names = putils.iter_children(settings, filter_name=['axis'], select_filter=True)
    assert names and all(name == 'axis' for name in names)
    types = putils.iter_children_params(settings, output_type='type', filter_type=['group'], select_filter=True)
    assert types and all(type_ == 'group' for type_ in types)


def test_iter_children_params_unknown_attribute_is_skipped():
    settings = Parameter.create(name='settings', type='group', children=params)
    assert putils.iter_children_params(settings, output_type='not_an_attribute') == []


def test_iter_children_attributes():
    settings = Parameter.create(name='settings', type='group', children=params)
    param_name = putils.iter_children_params(settings, childlist=[], output_type='name')
    param_type = putils.iter_children_params(settings, childlist=[], output_type='type')
    param_list = putils.iter_children_params(settings, childlist=[])
    for p_name,p_type,p in zip(param_name,param_type,param_list):
        assert p_name == p.name()      
        assert p_type == p.type()        


def test_get_param_path():
    settings = Parameter.create(name='settings', type='group', children=params)

    assert putils.get_param_path(settings) == ['settings']
    path = putils.get_param_path(settings.child('main_settings', 'DAQ_type'))
    assert path == ['settings', 'main_settings', 'DAQ_type']


def test_get_param_from_name():
    settings = Parameter.create(name='settings', type='group', children=params)
    assert putils.get_param_from_name(settings, 'DAQ_type') is settings.child('main_settings', 'DAQ_type')
    assert putils.get_param_from_name(settings, 'noname') is None


def test_is_name_in_dict():
    dict = {'name': 'test', 'parameter': 'gaussian', 'value': 5}
    assert putils.is_name_in_dict(dict, 'test')
    assert not putils.is_name_in_dict(dict, 'gaussian')


def test_get_param_dict_from_name():
    parent_list = []
    for ind in range(5):
        parent_dict = {'name': ind, 'value': ind*5}
        parent_list.append(parent_dict)

    children = []
    for ind in range(5):
        parent_dict = {'name': ind*5, 'value': ind*10}
        children.append(parent_dict)

    parent_dict = {'name': 'test', 'children': children}
    parent_list.append(parent_dict)

    result = putils.get_param_dict_from_name(parent_list, 4)

    assert result['value'] == 20

    result = putils.get_param_dict_from_name(parent_list, 20, pop=True)

    assert result['value'] == 40
    
def test_getOpts():
    opts = putils.getOpts(P1)
    assert [len(opts['numbers'][0])==13,
            len(opts['numbers'][1]['afloat'][0])==15,
            len(opts['numbers'][1]['afloat'][1]['aint'][0])==13]            
    
def test_getStruct():
    struc = putils.getStruct(P1)
    assert [struc['numbers'][0]==None,
            struc['numbers'][1]['afloat'][0]==None,
            struc['numbers'][1]['afloat'][1]['aint'][0]==None]                   

def test_getValues():
    val = putils.getValues(P1)
    assert [val['numbers'][0]==None,
            val['numbers'][1]['afloat'][0]==20.0,
            val['numbers'][1]['afloat'][1]['aint'][0]==20]             


def test_compareParameters():      
    assert [putils.compareParameters(param1=P1,param2=P1) == True,
            putils.compareParameters(param1=P1,param2=P2) == False,
            putils.compareParameters(param1=P1,param2=P3) == False,
            putils.compareParameters(param1=P1,param2=P4) == False, 
            putils.compareParameters(param1=P1,param2=P1_bool) == False,
            putils.compareParameters(param1=P1,param2=P1_bool, with_self=False) == True,
            putils.compareParameters(param1=P1,param2=P1_noedit) == False,
            putils.compareParameters(param1=P1,param2=P1_noedit, with_self=False) == True]
    

def test_compareStructureParameter():  
    assert [putils.compareStructureParameter(param1=P1,param2=P1) == True,
            putils.compareStructureParameter(param1=P1,param2=P2) == True,
            putils.compareStructureParameter(param1=P1,param2=P3) == False,
            putils.compareStructureParameter(param1=P1,param2=P4) == True]    

def test_compareValuesParameter():  
    assert [putils.compareValuesParameter(param1=P1,param2=P1) == True,
            putils.compareValuesParameter(param1=P1,param2=P2) == True,
            putils.compareValuesParameter(param1=P1,param2=P3) == False,
            putils.compareValuesParameter(param1=P1,param2=P4) == False,
            putils.compareValuesParameter(param1=P1,param2=P1_bool) == False,
            putils.compareValuesParameter(param1=P1,param2=P1_bool, with_self=False) == True]


class TestScroll:
    def test_scroll_log(self):
        min_val = 50
        max_val = 51
        for scroll_val in range(101):
            assert putils.scroll_log(scroll_val, min_val, max_val) == \
                   pytest.approx(10 ** (scroll_val * (np.log10(max_val) - np.log10(min_val)) / 100 + np.log10(min_val)),
                                 rel=1e-4)

    def test_scroll_linear(self):
        min_val = 50
        max_val = 51
        for scroll_val in range(101):
            assert putils.scroll_linear(scroll_val, min_val, max_val) == \
                   pytest.approx(scroll_val * (max_val - min_val) / 100 + min_val)


def test_set_param_from_param(qtbot):
    params = [
        {'title': 'Main Settings:', 'name': 'main_settings', 'expanded': False, 'type': 'group', 'children': [
            {'title': 'DAQ type:', 'name': 'DAQ_type', 'type': 'list', 'limits': ['DAQ0D', 'DAQ1D', 'DAQ2D', 'DAQND'],
             'readonly': True},
            {'title': 'axis names:', 'name': 'axis', 'type': 'list',
             'limits': {'DAQ0D': 0, 'DAQ1D': 1, 'DAQ2D': 2, 'DAQND': 3}, 'value': 'DAQ1D',' readonly': True},
            {'title': 'Detector type:', 'name': 'detector_type', 'type': 'str', 'value': '', 'readonly': True},
            {'title': 'Nviewers:', 'name': 'Nviewers', 'type': 'int', 'value': 1, 'min': 1, 'default': 1,
             'readonly': True},
        ]},
    ]
    settings = Parameter.create(name='settings', type='group', children=params)
    settings_old = Parameter.create(name='settings', type='group', children=params)

    settings.child('main_settings', 'detector_type').setValue('new string')
    putils.set_param_from_param(param_old=settings_old, param_new=settings)
    assert settings_old.child('main_settings', 'detector_type').value() == 'new string'

    settings = Parameter.create(name='settings', type='group', children=params)
    settings_old = Parameter.create(name='settings', type='group', children=params)

    settings.child('main_settings', 'DAQ_type').opts['limits'].append('new type')
    settings.child('main_settings', 'DAQ_type').setValue('new type')
    putils.set_param_from_param(param_old=settings_old, param_new=settings)
    assert settings_old.child('main_settings', 'DAQ_type').value() == 'new type'

    settings = Parameter.create(name='settings', type='group', children=params)
    settings_old = Parameter.create(name='settings', type='group', children=params)

    settings.child('main_settings', 'detector_type').setValue('new string')
    putils.set_param_from_param(param_old=settings_old, param_new=settings)
    assert settings_old.child('main_settings', 'detector_type').value() == 'new string'

    settings = Parameter.create(name='settings', type='group', children=params)
    settings_old = Parameter.create(name='settings', type='group', children=params)

    tree = ParameterTree()
    tree.setParameters(settings_old, showTop=False)

    dict_item, _ = find_objects_in_list_from_attr_name_val(tree.listAllItems(), 'param',
                                                           settings_old.child('main_settings', 'axis'))
    dict_widget: QtWidgets.QComboBox = dict_item.widget.combo

    settings.child('main_settings', 'axis').setLimits({'DAQ4D': 4})
    settings.child('main_settings', 'axis').setValue(4)
    putils.set_param_from_param(param_old=settings_old, param_new=settings)

    assert settings_old.child('main_settings', 'axis').value() == 4
    assert dict_widget.currentText() == 'DAQ4D'

    settings_old.child('main_settings', 'axis').setValue(2)

    assert settings_old.child('main_settings', 'axis').value() == 2
    assert dict_widget.currentText() == 'DAQ2D'


def test_ParameterWithPath_serialize():

    p1_with_path = putils.ParameterWithPath(P1.child('numbers', 'afloat', 'aint'))
    assert isinstance(putils.ser_factory.get_apply_serializer(p1_with_path), bytes)

    param_back: putils.ParameterWithPath = putils.ser_factory.get_apply_deserializer(
        putils.ser_factory.get_apply_serializer(p1_with_path))
    assert param_back.path == p1_with_path.path
    assert putils.compareParameters(param_back.parameter, p1_with_path.parameter, with_self=False)
    assert type(p1_with_path.parameter) == type(param_back.parameter)



@pytest.mark.parametrize('has_keep', [True, False])
@pytest.mark.parametrize('keep, expected', [(None, {'value', 'limits'}), (set(), set()), ({'value'}, {'value'})])
def test_tree_change_blocker(monkeypatch, has_keep, keep, expected):
    if has_keep and not putils._TREE_CHANGE_BLOCKER_HAS_KEEP:
        pytest.skip('installed pyqtgraph has no keep argument')
    monkeypatch.setattr(putils, '_TREE_CHANGE_BLOCKER_HAS_KEEP', has_keep)
    settings = Parameter.create(name='settings', type='group', children=[
        {'name': 'a_list', 'type': 'list', 'limits': ['a', 'b']},
        {'name': 'a_float', 'type': 'float', 'value': 0.}])
    emitted = []
    settings.sigTreeStateChanged.connect(lambda param, changes: emitted.extend(changes))

    with putils.tree_change_blocker(settings, keep=keep):
        settings.child('a_list').setLimits(['a', 'b', 'c'])
        settings['a_float'] = 1.
    assert {change[1] for change in emitted} == expected
    assert settings['a_float'] == 1.


def _settings_for_set_values():
    return Parameter.create(name='settings', type='group', children=[
        {'name': 'a_float', 'type': 'float', 'value': 0.},
        {'name': 'group', 'type': 'group', 'children': [
            {'name': 'an_int', 'type': 'int', 'value': 0},
            {'name': 'sub', 'type': 'group', 'children': [
                {'name': 'a_str', 'type': 'str', 'value': ''}]}]},
        {'name': 'a/slash', 'type': 'bool', 'value': False},
        {'name': 'a_list', 'type': 'list', 'limits': {'one': {'x': 1}, 'two': {'x': 2}}},
    ])


def test_set_param_values_leaves_and_nested_dicts():
    settings = _settings_for_set_values()
    putils.set_param_values(settings, {'a_float': 1.5, 'group': {'an_int': 3, 'sub': {'a_str': 'hello'}}})
    assert settings['a_float'] == 1.5
    assert settings['group', 'an_int'] == 3
    assert settings['group', 'sub', 'a_str'] == 'hello'


def test_set_param_values_paths():
    settings = _settings_for_set_values()
    putils.set_param_values(settings, {'group/an_int': 4, ('group', 'sub', 'a_str'): 'path'})
    assert settings['group', 'an_int'] == 4
    assert settings['group', 'sub', 'a_str'] == 'path'
    putils.set_param_values(settings, {'group/sub': {'a_str': 'path then dict'}})
    assert settings['group', 'sub', 'a_str'] == 'path then dict'
    putils.set_param_values(settings.child('group'), {'sub/a_str': 'relative'})
    assert settings['group', 'sub', 'a_str'] == 'relative'


def test_set_param_values_name_with_a_slash_wins_over_a_path():
    settings = _settings_for_set_values()
    putils.set_param_values(settings, {'a/slash': True})
    assert settings['a/slash'] is True


def test_set_param_values_dict_value_of_a_leaf_is_set_as_is():
    settings = _settings_for_set_values()
    putils.set_param_values(settings, {'a_list': {'x': 2}})
    assert settings['a_list'] == {'x': 2}


@pytest.mark.parametrize('values, missing', [({'not_there': 1}, 'not_there'),
                                             ({'group': {'nope': 1}}, 'nope'),
                                             ({'group/sub/nope': 1}, 'nope')])
def test_set_param_values_unknown_name(values, missing):
    settings = _settings_for_set_values()
    with pytest.raises(KeyError, match=missing) as excinfo:
        putils.set_param_values(settings, values)
    assert 'valid children' in str(excinfo.value)
    putils.set_param_values(settings, {**values, 'a_float': 2.}, ignore_unknown=True)
    assert settings['a_float'] == 2.


def test_q_from_param():
    settings = Parameter.create(name='settings', type='group', children=[
        {'title': 'Length:', 'name': 'length', 'type': 'float', 'value': 1.5, 'suffix': 'mm'},
        {'title': 'Velocity:', 'name': 'velocity', 'type': 'float', 'value': 2., 'suffix': 'mm/s'},
        {'title': 'Number:', 'name': 'number', 'type': 'int', 'value': 3},
    ])
    assert putils.q_from_param(settings.child('length')).m_as('um') == pytest.approx(1500.)
    assert putils.q_from_param(settings.child('velocity')).m_as('um/s') == pytest.approx(2000.)
    number = putils.q_from_param(settings.child('number'))
    assert number.dimensionless and number.magnitude == 3


def test_param_from_q():
    settings = Parameter.create(name='settings', type='group', children=[
        {'title': 'Length:', 'name': 'length', 'type': 'float', 'value': 1.5, 'suffix': 'mm'},
        {'title': 'Velocity:', 'name': 'velocity', 'type': 'float', 'value': 2., 'suffix': 'mm/s'},
        {'title': 'Number:', 'name': 'number', 'type': 'int', 'value': 3},
        {'title': 'bool:', 'name': 'bool', 'type': 'bool', 'value': True},
    ])

    LENGTH = Q_(23, 'km')
    VELOCITY = Q_('78m/s')
    VELOCITY2 = Q_('78µm/s')

    putils.param_from_q(settings.child('length'), LENGTH)
    assert putils.q_from_param(settings.child('length')) == LENGTH

    putils.param_from_q(settings.child('velocity'), VELOCITY)
    assert putils.q_from_param(settings.child('velocity')) == VELOCITY

    putils.param_from_q(settings.child('velocity'), VELOCITY2, update_units=True)
    assert putils.q_from_param(settings.child('velocity')) == VELOCITY2

    with pytest.raises(pint.errors.PintTypeError):
        putils.param_from_q(settings.child('bool'), VELOCITY2)

    with pytest.raises(pint.errors.DimensionalityError):
        putils.param_from_q(settings.child('length'), VELOCITY)

    # changing the units to another dimension is allowed with update_units
    putils.param_from_q(settings.child('length'), VELOCITY, update_units=True)
    assert putils.q_from_param(settings.child('length')) == VELOCITY


def test_param_from_q_suffix_is_a_string():
    param = Parameter.create(name='velocity', type='float', value=2., suffix='mm/s')

    putils.param_from_q(param, Q_('78um/s'), update_units=True)

    # displayed and serialized: must not be a pint Unit
    assert isinstance(param.opts['suffix'], str)
    assert putils.q_from_param(param) == Q_('78um/s')  # the suffix can be parsed back by pint
    assert param.value() == pytest.approx(78.)


def test_param_from_q_without_suffix_is_dimensionless():
    param = Parameter.create(name='number', type='float', value=3.)

    putils.param_from_q(param, Q_(5, ''))
    assert param.value() == 5

    with pytest.raises(pint.errors.DimensionalityError):
        putils.param_from_q(param, Q_(5, 'mm'))
