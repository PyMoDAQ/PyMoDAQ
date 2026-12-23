"""addText, the label of a group's Add button, is a plain string: it is saved and restored as one."""
import logging

from pymodaq_gui.parameter import Parameter
from pymodaq_gui.parameter import ioxml


def addable_group() -> Parameter:
    return Parameter.create(name='root', type='group', children=[
        {'name': 'devices', 'type': 'group', 'addText': 'Add', 'addList': ['a', 'b'], 'children': []}])


def test_add_text_survives_a_save_and_load_without_a_warning(caplog):
    xml = ioxml.parameter_to_xml_string(addable_group())
    with caplog.at_level(logging.WARNING):
        restored = ioxml.XML_string_to_pobject(xml)
    assert restored.child('devices').opts['addText'] == 'Add'
    assert 'could not restore setting option' not in caplog.text


def test_a_file_saved_before_the_fix_loads_its_add_text():
    # what parameter_to_xml_string wrote before: the bare label, as for every string option
    xml = b'<root type="group" title="root"><devices type="group" title="devices" addText="Add device" /></root>'
    assert ioxml.XML_string_to_pobject(xml).child('devices').opts['addText'] == 'Add device'


def test_the_add_list_is_still_evaluated():
    restored = ioxml.XML_string_to_pobject(ioxml.parameter_to_xml_string(addable_group()))
    assert restored.child('devices').opts['addList'] == ['a', 'b']
