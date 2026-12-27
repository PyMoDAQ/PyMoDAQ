from unittest import mock

import pytest
from qtpy import QtWidgets

from pymodaq_data.h5modules.saving import H5SaverLowLevel
from pymodaq_gui.h5modules import browsing
from pymodaq_gui.parameter import Parameter, ioxml


def _settings_xml():
    groups = [dict(name=f'group{g}', title=f'Group {g}', type='group',
                   children=[dict(name=f'p{i}', type='int', value=i) for i in range(3)]) for g in range(2)]
    return ioxml.parameter_to_xml_string(Parameter.create(name='main', type='group', children=groups)).decode()


@pytest.fixture
def browser(tmp_path, qtbot):
    path = tmp_path / 'scan.h5'
    saver = H5SaverLowLevel(backend='h5py')
    saver.init_file(file_name=path, new_file=True)
    saver.add_scan_group(title='scan', settings_as_xml=_settings_xml())
    saver.close_file()
    with mock.patch.object(browsing.H5Browser, 'check_version'):
        window = QtWidgets.QMainWindow()
        browser = browsing.H5Browser(window, h5file_path=path)
    qtbot.addWidget(window)
    yield browser
    browser.quit_fun()  # as the application quits it: left to garbage collection, the window of a browser was
    # deleted during the next test and pyqtgraph crashed on a deleted line


def _select(browser, node_path):
    browser.get_tree_node_path = lambda: node_path
    browser.show_h5_attributes()


def _scan_path(browser):
    return '/RawData/' + [n for n in browser.h5utils.get_children(browser.h5utils.get_node('/RawData'))
                          if n.startswith('Scan')][0]


def test_the_groups_below_the_first_level_start_collapsed(browser):
    _select(browser, _scan_path(browser))
    main = browser.settings.children()[0]
    assert main.opts.get('expanded', True)
    inner = [child for child in main.children() if child.hasChildren()]
    assert inner and not any(child.opts.get('expanded', True) for child in inner)


def test_selecting_the_same_node_again_does_not_rebuild_the_trees(browser):
    node = _scan_path(browser)
    _select(browser, node)
    with mock.patch.object(browser.h5utils, 'get_h5_attributes',
                           side_effect=AssertionError('built twice')) as spy:
        _select(browser, node)  # as a double click does after the click
        spy.assert_not_called()
    _select(browser, '/RawData')  # another node does
    assert browser._shown_attributes_key[1] == '/RawData'
    browser.populate_tree()  # a new tree shows its selection again
    assert browser._shown_attributes_key is None
