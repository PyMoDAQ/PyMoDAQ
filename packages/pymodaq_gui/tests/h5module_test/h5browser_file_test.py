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


def _file_with_notes(path, notes=(), logs=()):
    from pymodaq_data.h5modules.note_events import NoteInfo
    saver = H5SaverLowLevel(backend='h5py')
    saver.init_file(file_name=path, new_file=True)
    for text in logs:
        saver.add_log(text)
    for text in notes:
        saver.add_note(NoteInfo(text=text, tag='check', groups=['Scan000'], author='me',
                                time='2026-12-22T10:00:00+00:00'))
    saver.close_file()


def test_read_logger_entries_separates_notes_from_logs(tmp_path):
    from pymodaq_gui.h5modules.logger_entries import read_logger_entries, notes_of
    path = tmp_path / 'notes.h5'
    _file_with_notes(path, notes=['first note'], logs=['plain log'])
    reader = H5BrowserUtil(backend='h5py')
    reader.open_file(path, 'r')
    try:
        entries = read_logger_entries(reader)
    finally:
        reader.close_file()
    assert [e.text for e in entries][0] == 'plain log'
    assert entries[0].note is None
    assert [n.text for n in notes_of(entries)] == ['first note']
    assert entries[1].time == pytest.approx(entries[1].note.epoch)


def test_file_without_logger_has_no_entry(tmp_path):
    from pymodaq_gui.h5modules.logger_entries import read_logger_entries
    path = tmp_path / 'empty.h5'
    saver = H5SaverLowLevel(backend='h5py')
    saver.init_file(file_name=path, new_file=True)
    saver.close_file()
    reader = H5BrowserUtil(backend='h5py')
    reader.open_file(path, 'r')
    try:
        assert read_logger_entries(reader) == []
    finally:
        reader.close_file()


_opened = []


@pytest.fixture(autouse=True)
def quit_browsers():
    """Each browser a test opens is quit at its end, as the application quits it (the Quit action)

    Left to the test's variables, a browser was collected at any time after the test, even during the next one,
    while Qt was still deleting its window: pyqtgraph then used a deleted line or handle and crashed.
    """
    yield
    while _opened:
        _opened.pop().quit_fun()


def _open_browser(qtbot, path, monkeypatch):
    # the version check needs the pymodaq package, not installed when only the gui tests run
    monkeypatch.setattr(H5Browser, 'check_version', lambda self: None)
    window = QtWidgets.QMainWindow()
    qtbot.addWidget(window)
    browser = H5Browser(window, h5file_path=path)
    _opened.append(browser)
    return window, browser


def test_journal_dock_shows_the_entries_as_a_journal(tmp_path, qtbot, monkeypatch):
    with_notes = tmp_path / 'with.h5'
    without = tmp_path / 'without.h5'
    _file_with_notes(with_notes, notes=['a note **bold**'], logs=['plain log'])
    _file_with_notes(without)
    window, browser = _open_browser(qtbot, with_notes, monkeypatch)
    try:
        assert not browser.journal_open and not browser.journal_dock.isVisible()  # closed by default
        action = browser.get_action('show_notes')
        assert action.text() == 'Journal/Notes' and action.shortcut().toString() == 'Ctrl+J'
        tools = [m for m in window.menuBar().findChildren(QtWidgets.QMenu) if m.title() == 'Tools']
        assert [a.text() for menu in tools for a in menu.actions()].count('Journal/Notes') == 1  # no second entry
        action.trigger()
        assert browser.journal_open and action.isChecked()
        assert not browser.journal_dock.isHidden() and browser.journal_widget.parent() is not None
        text = browser.journal_view.toPlainText()
        assert 'a note' in text and 'plain log' in text
        assert '{' not in text  # no raw JSON
        browser.load_file(h5file_path=without)  # the entries of the previous file never stay
        assert browser.journal_view.toPlainText() == ''
        action.trigger()
        assert not browser.journal_open and browser.journal_dock.isHidden() and not action.isChecked()
        action.trigger()  # it can be shown again after it was closed
        assert browser.journal_open and 'a note' not in browser.journal_view.toPlainText()
        browser.journal_widget.close_pb.click()  # the close button of the panel, as in the other apps
        assert not browser.journal_open and not action.isChecked()
        action.trigger()
        browser.journal_widget.attach_pb.click()  # detach: a floating window
        assert browser.journal_panel.detached and browser.journal_widget.isVisible() and action.isChecked()
        browser.journal_widget.attach_pb.click()  # attach again
        assert not browser.journal_panel.detached and not browser.journal_dock.isHidden()
    finally:
        browser.h5utils.close_file()


def test_selecting_the_logger_node_opens_the_journal(tmp_path, qtbot, monkeypatch):
    path = tmp_path / 'logger.h5'
    _file_with_notes(path, notes=['a note to read'], logs=['plain log'])
    window, browser = _open_browser(qtbot, path, monkeypatch)
    try:
        browser.current_node_path = '/RawData/Logger'
        browser.get_tree_node_path = lambda: '/RawData/Logger'
        browser.show_h5_data(None)
        assert browser.journal_open
        assert browser.view.text_list.count() == 0  # not the raw JSON lines
        assert 'a note to read' in browser.journal_view.toPlainText()
    finally:
        browser.h5utils.close_file()


def test_json_log_lines_that_are_not_notes_stay_log_lines():
    from pymodaq_gui.h5modules.logger_entries import parse_entry
    assert parse_entry('{"text": "status"}').note is None
    assert parse_entry('{"text": "x", "tag": "", "groups": [1], "author": "", "time": "2026-12-22T10:00:00+00:00"}'
                       ).note is None
    entry = parse_entry('{"text": "x", "tag": "", "groups": [], "author": "", "time": null}')
    assert entry.note is None


def test_a_note_written_by_an_older_version_is_still_a_note():
    from pymodaq_gui.h5modules.logger_entries import parse_entry
    entry = parse_entry('{"text": "old", "time": "2026-12-22T10:00:00+00:00"}')
    assert entry.note is not None and entry.note.text == 'old'


def test_raw_text_list_only_shows_for_other_string_nodes(tmp_path, qtbot, monkeypatch):
    path = tmp_path / 'strings.h5'
    saver = H5SaverLowLevel(backend='h5py')
    saver.init_file(file_name=path, new_file=True)
    array = saver.add_string_array(saver.raw_group, 'Names')
    array.append('first')
    array.append('second')
    saver.close_file()
    window, browser = _open_browser(qtbot, path, monkeypatch)
    try:
        assert browser.view.text_list.isHidden()  # the settings tree has the full height
        browser.current_node_path = '/RawData/Names'
        browser.get_tree_node_path = lambda: '/RawData/Names'
        browser.show_h5_data(None)
        assert not browser.view.text_list.isHidden() and browser.view.text_list.count() == 2
        browser.current_node_path = '/RawData'
        browser.get_tree_node_path = lambda: '/RawData'
        browser.show_h5_data(None)
        assert browser.view.text_list.isHidden()
    finally:
        browser.h5utils.close_file()


def test_malformed_notes_and_log_text_are_not_misread():
    from pymodaq_gui.h5modules.logger_entries import parse_entry, entries_markdown
    assert parse_entry('{"text": "x", "tag": "", "groups": "Scan000", "author": "", "time": "2026-12-22T10:00:00+00:00"}'
                       ).note is None  # a string would be split in characters
    markdown = entries_markdown([parse_entry('# not a title\n*kept* ```inside```')])
    assert '````\n# not a title' in markdown  # fenced, with a longer fence than the backticks of the text


def test_deeply_nested_json_log_line_stays_a_log_line(tmp_path):
    from pymodaq_gui.h5modules.logger_entries import parse_entry
    assert parse_entry('{"text": ' + '[' * 100000 + ']' * 100000 + '}', float('nan')).note is None


def test_a_logger_of_pickled_objects_is_never_read():
    """The guard is for a PyTables array of pickled objects (an ObjectAtom): the test uses a stand-in for the node, no
    PyTables file, the default backend of the tests is h5py"""
    from pymodaq_gui.h5modules.logger_entries import read_logger_entries, epoch_to_text

    class ObjectAtom:
        pass

    class Node:
        array = SimpleNamespace(atom=ObjectAtom())

        reads = []

        def read(self):
            Node.reads.append(1)
            raise AssertionError('the pickled objects were read')

    class Utils:
        def get_node(self, where, name=None):
            return Node() if name else where

        def get_children(self, group):
            return ['Logger', 'Logger_time']

    assert read_logger_entries(Utils()) == []
    assert Node.reads == []  # never even tried
    assert epoch_to_text(float('inf')) == ''
