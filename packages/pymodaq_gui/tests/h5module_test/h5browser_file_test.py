from types import SimpleNamespace
from unittest.mock import Mock, patch

import h5py
import pytest
from qtpy import QtWidgets

from pymodaq_data.h5modules.browsing import H5BrowserUtil
from pymodaq_data.h5modules.saving import H5SaverLowLevel
from pymodaq_gui.h5modules.browsing import H5Browser


@pytest.fixture
def browser(tmp_path):
    path = tmp_path / 'scan.h5'
    saver = H5SaverLowLevel(backend='h5py')
    saver.init_file(file_name=path, new_file=True)
    saver.raw_group.attrs['comments'] = 'first'
    saver.close_file()

    # Use the real reader and loader without constructing the plotting widgets.
    view = SimpleNamespace(h5utils=H5BrowserUtil(backend='h5py'), _swmr=False,
                           get_tree_node_path=lambda: '/RawData', check_version=Mock(),
                           populate_tree=Mock(), view=Mock())
    H5Browser.load_file(view, h5file_path=path)
    yield view
    view.h5utils.close_file()


def test_refresh_keeps_reader_settings(browser):
    original = browser.h5utils.h5file
    H5Browser.refresh_file(browser)
    assert not original.id.valid
    refreshed = browser.h5utils.h5file
    assert refreshed.mode == 'r'
    assert not refreshed.id.get_access_plist().get_file_locking()[0]


def test_comment_only_writes_on_confirmation(browser):
    reader = browser.h5utils.h5file
    with patch.object(QtWidgets.QInputDialog, 'getMultiLineText', return_value=('ignored', False)):
        H5Browser.add_comments(browser, False)
    assert browser.h5utils.h5file is reader
    assert browser.h5utils.get_node('/RawData').attrs['comments'] == 'first'

    with patch.object(QtWidgets.QInputDialog, 'getMultiLineText', return_value=('edited', True)):
        H5Browser.add_comments(browser, False)
    H5Browser.add_comments(browser, False, ' again')
    assert browser.h5utils.h5file.mode == 'r'
    H5Browser.refresh_file(browser)
    assert browser.h5utils.get_node('/RawData').attrs['comments'] == 'edited again'


def test_failed_comment_restores_reader(browser, monkeypatch):
    open_file = browser.h5utils.open_file
    modes = []

    def deny_write(path, mode, **kwargs):
        modes.append(mode)
        if mode == 'r+':
            raise PermissionError('read-only file')
        return open_file(path, mode, **kwargs)

    monkeypatch.setattr(browser.h5utils, 'open_file', deny_write)
    H5Browser.add_comments(browser, False, ' ignored')
    assert modes == ['r+', 'r']
    assert browser.h5utils.h5file.mode == 'r'
    assert browser.h5utils.get_node('/RawData').attrs['comments'] == 'first'


def test_external_handle_stays_open(browser):
    path = browser.h5utils.h5file.filename
    browser.h5utils.close_file()
    with h5py.File(path, 'r+') as shared:
        H5Browser.load_file(browser, h5file=shared)
        H5Browser.refresh_file(browser)
        H5Browser.add_comments(browser, False, ' again')
        assert browser.h5utils.h5file is shared
        assert browser.h5utils.get_node('/RawData').attrs['comments'] == 'first again'


def test_swmr_reader_does_not_reopen_for_comments(browser):
    browser._swmr = True
    H5Browser.load_file(browser, h5file_path=browser.h5utils.h5file.filename)
    reader = browser.h5utils.h5file
    assert reader.swmr_mode
    H5Browser.refresh_file(browser)
    H5Browser.add_comments(browser, False, ' ignored')
    assert reader.id.valid and browser.h5utils.h5file is reader
    assert browser.h5utils.get_node('/RawData').attrs['comments'] == 'first'


def test_append_uses_the_comment_present_when_writing(browser, monkeypatch):
    """another writer may have changed the comment between its reading and the write"""
    open_file = browser.h5utils.open_file

    def concurrent_edit(path, mode, **kwargs):
        if mode == 'r+':
            with h5py.File(path, 'r+') as other:
                other['/RawData'].attrs['comments'] = 'changed elsewhere'
        return open_file(path, mode, **kwargs)

    monkeypatch.setattr(browser.h5utils, 'open_file', concurrent_edit)
    H5Browser.add_comments(browser, False, ' and mine')
    assert browser.h5utils.get_node('/RawData').attrs['comments'] == 'changed elsewhere and mine'


def test_comment_is_not_written_to_a_replaced_file(browser, monkeypatch, tmp_path):
    path = browser.h5utils.h5file.filename
    open_file = browser.h5utils.open_file

    def replace_then_open(path_, mode, **kwargs):
        if mode == 'r+':
            import shutil
            shutil.copy(path, tmp_path / 'copy.h5')
            import os
            os.replace(tmp_path / 'copy.h5', path)  # same path, another file
        return open_file(path_, mode, **kwargs)

    monkeypatch.setattr(browser.h5utils, 'open_file', replace_then_open)
    H5Browser.add_comments(browser, False, ' lost')
    assert browser.h5utils.h5file.mode == 'r'
    assert browser.h5utils.get_node('/RawData').attrs['comments'] == 'first'


def test_refresh_reopens_a_reader_lost_after_a_comment(browser, monkeypatch):
    open_file = browser.h5utils.open_file

    def fail_reader(path, mode, **kwargs):
        if mode == 'r':
            raise PermissionError('file busy')
        return open_file(path, mode, **kwargs)

    monkeypatch.setattr(browser.h5utils, 'open_file', fail_reader)
    H5Browser.add_comments(browser, False, ' saved')
    assert browser._lost_reader_path is not None
    assert not browser.h5utils.isopen()

    monkeypatch.setattr(browser.h5utils, 'open_file', open_file)
    H5Browser.refresh_file(browser)
    assert browser._lost_reader_path is None
    assert browser.h5utils.h5file.mode == 'r'
    assert browser.h5utils.get_node('/RawData').attrs['comments'] == 'first saved'
