from pathlib import Path

import pytest
from pymodaq_gui.utils.dock import DockArea, Dock
from qtpy import QtWidgets

from pymodaq_data.h5modules.h5_file_events import H5FileEvents
from pymodaq_data.h5modules.note_events import NoteEvents, NoteInfo
from pymodaq_data.h5modules.saving_events import SavingEvents, SavingInfo
from pymodaq_gui.h5modules.notes_file import NotesFile
from pymodaq_gui.utils import notes_manager
from pymodaq_gui.utils.custom_app import CustomApp
from pymodaq_gui.utils.notes_manager import NotesManager, VIEW_TITLE
from pymodaq_gui.utils.widgets.notes_widget import NotesWidget


class FakeConfig:
    """Keeps the tags in memory, not in the user config"""
    def __init__(self):
        self.tags = ['good', 'bad']
        self.fail = False
        self.user = 'Ada'

    def __call__(self, *keys):
        if keys == ('utils', 'user', 'name'):
            return self.user
        return list(self.tags)

    def __setitem__(self, keys, value):
        if self.fail:
            raise OSError('read only')
        self.tags = list(value)


@pytest.fixture
def fake_config(monkeypatch):
    config = FakeConfig()
    monkeypatch.setattr(notes_manager, 'config', config)
    return config


@pytest.fixture
def manager(qtbot, fake_config, tmp_path, monkeypatch):
    monkeypatch.setattr(NotesFile, 'file_path', staticmethod(lambda base_dir=None: tmp_path / 'notes.jsonl'))
    if NotesManager.existing() is not None:
        NotesManager.existing().close()
    manager = NotesManager()
    yield manager
    manager.close()


class Host(CustomApp):
    """An app made of a dockarea in a window, as extensions are"""
    def __init__(self, with_dockarea=True):
        if with_dockarea:
            window = QtWidgets.QMainWindow()
            area = DockArea()
            window.setCentralWidget(area)
            parent = area
        else:
            parent = QtWidgets.QWidget()
        super().__init__(parent)
        self.window, self.area = window if with_dockarea else None, parent  # keep them alive
        self.setup_ui()


@pytest.fixture
def host(qtbot, manager):
    app = Host()
    qtbot.addWidget(app.mainwindow)
    yield app
    app.quit_fun()


class TestNotesManager:
    def test_is_a_singleton(self, manager):
        assert NotesManager() is manager
        assert NotesManager.existing() is manager

    def test_notes_from_any_source_are_in_the_history(self, manager):
        manager.log_note('from a view')
        NoteEvents.notify_note(NoteInfo(text='from code'))
        assert [n.text for n in manager.notes] == ['from a view', 'from code']

    def test_empty_note_is_not_sent(self, manager):
        received = []
        NoteEvents.register('test', received.append)
        try:
            assert manager.log_note('   ') is None
        finally:
            NoteEvents.unregister('test')
        assert received == [] and manager.notes == []

    def test_notes_are_written_in_the_notes_file(self, manager, tmp_path):
        manager.log_note('kept')
        assert 'kept' in (tmp_path / 'notes.jsonl').read_text()

    def test_notes_are_linked_to_the_running_savings(self, manager):
        info = SavingInfo(extension='DAQ_Scan', group_path='/RawData/Scan000')
        SavingEvents.notify_started(info)
        manager.log_note('during')
        SavingEvents.notify_ended(info.ended())
        manager.log_note('after')
        assert [n.groups for n in manager.notes] == [('/RawData/Scan000',), ()]

    def test_same_group_path_in_two_files_are_two_savings(self, manager):
        first = SavingInfo(extension='DAQ_Scan', group_path='/RawData/Scan000', h5_path=Path('a.h5'))
        second = SavingInfo(extension='DAQ_Scan', group_path='/RawData/Scan000', h5_path=Path('b.h5'))
        SavingEvents.notify_started(first)
        SavingEvents.notify_started(second)
        assert manager.status_text() == 'no file open, 2 savings'
        SavingEvents.notify_ended(first.ended())
        assert manager.log_note('still saving in b').groups == ('/RawData/Scan000',)  # the other one goes on
        SavingEvents.notify_ended(second.ended())
        assert manager.status_text() == 'no file open, no saving'

    def test_the_manager_exists_as_soon_as_an_app_does(self, qtbot, fake_config, tmp_path, monkeypatch):
        monkeypatch.setattr(NotesFile, 'file_path', staticmethod(lambda base_dir=None: tmp_path / 'notes.jsonl'))
        if NotesManager.existing() is not None:
            NotesManager.existing().close()
        app = Host()
        try:
            manager = NotesManager.existing()
            assert manager is not None
            note = app.log_note('from the code', author='Ada')  # an author given: still kept and journaled
            assert [n.text for n in manager.notes] == ['from the code'] and note.author == 'Ada'
            assert 'from the code' in (tmp_path / 'notes.jsonl').read_text()
        finally:
            app.quit_fun()
            if NotesManager.existing() is not None:
                NotesManager.existing().close()

    def test_status_follows_files_and_savings(self, manager):
        assert manager.status_text() == 'no file open, no saving'
        H5FileEvents.notify_opened(Path('a.h5'))
        H5FileEvents.notify_opened(Path('b.h5'))
        SavingEvents.notify_started(SavingInfo(extension='DAQ_Scan', group_path='/RawData/Scan000'))
        assert manager.status_text() == '2 files open, 1 saving'
        tooltip = manager.status_tooltip()
        assert 'a.h5' in tooltip and 'b.h5' in tooltip and '/RawData/Scan000' in tooltip
        H5FileEvents.notify_closed(Path('a.h5'))
        assert manager.status_text() == '1 file open, 1 saving'

    def test_tags(self, manager, fake_config):
        assert manager.stored_tags() == ['good', 'bad']
        assert manager.add_tag(' new ') == 'new'
        assert fake_config.tags == ['good', 'bad', 'new']
        manager.remove_tag('good')
        assert fake_config.tags == ['bad', 'new']

    def test_tags_that_cannot_be_saved_show_a_message(self, manager, fake_config):
        fake_config.fail = True
        manager.add_tag('new')
        assert 'could not be saved' in manager.message
        fake_config.fail = False
        manager.add_tag('other')
        assert manager.message == ''


class TestNotesWidget:
    def test_log_note_sends_event_and_clears(self, qtbot, manager):
        widget = NotesWidget(manager=manager)
        qtbot.addWidget(widget)
        received = []
        NoteEvents.register('test', received.append)
        try:
            widget.text_edit.setPlainText('a **note**')
            widget.tag_combo.setCurrentIndex(widget.tag_combo.findData('bad'))
            widget.log_note()
        finally:
            NoteEvents.unregister('test')
        assert (received[0].text, received[0].tag, received[0].groups) == ('a **note**', 'bad', ())
        assert widget.text_edit.toPlainText() == '' and widget.tag_combo.currentIndex() == 0
        assert 'note' in widget.history.toPlainText()

    def test_widgets_show_the_same_history_and_status(self, qtbot, manager):
        first, second = NotesWidget(manager=manager), NotesWidget(manager=manager)
        qtbot.addWidget(first)
        qtbot.addWidget(second)
        first.text_edit.setPlainText('typed in the first')
        first.log_note()
        assert 'typed in the first' in second.history.toPlainText()
        H5FileEvents.notify_opened(Path('a.h5'))
        assert second.status_label.text() == '1 file open, no saving'

    def test_message_is_red_in_every_widget(self, qtbot, manager, fake_config):
        widget = NotesWidget(manager=manager)
        qtbot.addWidget(widget)
        fake_config.fail = True
        manager.add_tag('new')
        assert 'could not be saved' in widget.status_label.text()
        assert 'red' in widget.status_label.styleSheet()

    def test_tags_are_shown_and_follow_the_manager(self, qtbot, manager):
        widget = NotesWidget(manager=manager)
        qtbot.addWidget(widget)
        assert widget.tags() == ['good', 'bad']
        widget.add_tag('new')
        assert widget.tags() == ['good', 'bad', 'new'] and widget.tag_combo.currentData() == 'new'
        widget.remove_tag('good')
        assert widget.tags() == ['bad', 'new']


class TestNotesViews:
    def test_tools_menu_action_opens_and_closes_the_dock(self, host, manager):
        assert host.has_action('show_notes')
        assert host.get_menu('tools').title() == 'Tools'
        assert VIEW_TITLE not in host.area.docks  # not open by default
        host.get_action('show_notes').trigger()
        dock = host.area.docks[VIEW_TITLE]
        assert not dock.isHidden() and dock.area is host.area
        first = host.area.saveState()['main'][1][0]
        assert first[1] == VIEW_TITLE or first[1][0][1] == VIEW_TITLE  # on the far left
        host.get_action('show_notes').trigger()
        assert VIEW_TITLE not in host.area.docks and manager.view_of(host) is None

    def test_ctrl_j_is_the_shortcut_of_the_journal_action(self, host):
        action = host.get_action('show_notes')
        assert action.text() == 'Journal/Notes'
        assert action.shortcut().toString() == 'Ctrl+J'
        assert 'Ctrl+J' in action.toolTip()

    def test_an_app_can_have_no_shortcut(self, qtbot, manager):
        class NoShortcutHost(Host):
            notes_shortcut = None

        app = NoShortcutHost()
        qtbot.addWidget(app.mainwindow)
        try:
            assert app.get_action('show_notes').shortcut().isEmpty()
        finally:
            app.quit_fun()

    def test_close_button_unchecks_the_action(self, host, manager):
        host.get_action('show_notes').trigger()
        manager.view_of(host).panel_widget.close_pb.click()
        assert not host.is_action_checked('show_notes')
        assert VIEW_TITLE not in host.area.docks

    def test_dock_is_left_out_of_the_layout(self, host, tmp_path):
        from pymodaq_gui.utils import layout
        host.area.addDock(Dock('other'), 'right')
        host.get_action('show_notes').trigger()
        file = tmp_path / 'layout.dock'
        layout.save_layout_state(host.area, file)
        assert VIEW_TITLE not in file.read_text() and 'other' in file.read_text()
        layout.load_layout_state(host.area, file)
        assert VIEW_TITLE in host.area.docks

    def test_the_view_has_a_tab_of_the_notes_and_a_tab_of_the_journal(self, host, manager):
        host.get_action('show_notes').trigger()
        view = manager.view_of(host)
        assert [view.tabs.tabText(i) for i in range(view.tabs.count())] == ['Notes', 'Journal']
        assert view.tabs.widget(0) is view.widget and view.tabs.widget(1) is view.journal

    def test_draft_is_given_back_to_the_next_view(self, host, manager):
        host.get_action('show_notes').trigger()
        view = manager.view_of(host)
        view.widget.text_edit.setPlainText('not sent yet')
        view.widget.tag_combo.setCurrentIndex(view.widget.tag_combo.findData('bad'))
        host.get_action('show_notes').trigger()
        host.get_action('show_notes').trigger()
        assert manager.view_of(host).widget.draft() == ('not sent yet', 'bad')

    def test_two_apps_have_their_own_view_of_the_same_notes(self, qtbot, host, manager):
        other = Host()
        qtbot.addWidget(other.mainwindow)
        try:
            host.show_notes(True)
            other.show_notes(True)
            manager.view_of(host).widget.text_edit.setPlainText('hello')
            manager.view_of(host).widget.log_note()
            assert 'hello' in manager.view_of(other).widget.history.toPlainText()
        finally:
            other.quit_fun()

    def test_app_without_dockarea_gets_a_floating_window(self, qtbot, manager):
        app = Host(with_dockarea=False)
        qtbot.addWidget(app.parent)
        try:
            app.show_notes(True)
            view = manager.view_of(app)
            assert view.dock is None and view.panel_widget.isWindow() and not view.panel_widget.isHidden()
            app.show_notes(False)
            assert manager.view_of(app) is None
        finally:
            app.quit_fun()

    def test_app_can_leave_notes_out(self, qtbot, manager):
        class NoNotes(Host):
            add_notes_to_tools_menu = False
        app = NoNotes()
        qtbot.addWidget(app.mainwindow)
        try:
            assert not app.has_action('show_notes')
        finally:
            app.quit_fun()


class TestAuthor:
    def test_author_of_the_preferences_signs_the_notes(self, manager):
        assert manager.author == 'Ada'
        assert manager.log_note('a note').author == 'Ada'
        assert [n.author for n in manager.notes] == ['Ada']

    def test_unknown_user_name_is_no_author(self, qtbot, fake_config, tmp_path, monkeypatch):
        monkeypatch.setattr(NotesFile, 'file_path', staticmethod(lambda base_dir=None: tmp_path / 'notes.jsonl'))
        fake_config.user = notes_manager.NO_USER_NAMES[0]
        if NotesManager.existing() is not None:
            NotesManager.existing().close()
        manager = NotesManager()
        try:
            assert manager.author == ''
            widget = NotesWidget(manager=manager)
            qtbot.addWidget(widget)
            assert not widget.log_button.isEnabled()
            widget.text_edit.setPlainText('no author yet')
            widget.log_note()
            assert manager.notes == []
            widget.author_edit.setText('Grace')  # typed, the field not left yet
            widget.log_note()
            assert [(n.text, n.author) for n in manager.notes] == [('no author yet', 'Grace')]
            assert widget.log_button.isEnabled()
        finally:
            manager.close()

    def test_changed_in_a_widget_for_the_session_only(self, qtbot, manager, fake_config):
        first, second = NotesWidget(manager=manager), NotesWidget(manager=manager)
        qtbot.addWidget(first)
        qtbot.addWidget(second)
        first.author_edit.setText('Grace')
        first.author_edit.editingFinished.emit()
        assert manager.author == 'Grace' and second.author_edit.text() == 'Grace'  # the views agree
        assert manager.log_note('by a guest').author == 'Grace'
        assert fake_config.user == 'Ada'  # the preferences are not changed
        assert 'Grace' in NotesWidget.note_markdown(manager.notes[-1])

    def test_author_is_kept_in_the_json_of_the_note(self):
        note = NoteInfo(text='a note', author='Ada')
        assert NoteInfo.from_json(note.to_json()).author == 'Ada'
        assert NoteInfo.from_json('{"text": "old", "tag": "", "groups": [], "time": "2026-12-10T10:00:00.000+01:00"}'
                                  ).author == ''  # notes written before the author existed


class TestJournal:
    def test_the_manager_knows_when_the_journal_fails(self, manager, monkeypatch, tmp_path, qtbot):
        def failing(base_dir=None):
            raise OSError('disk full')
        monkeypatch.setattr(NotesFile, 'file_path', staticmethod(failing))
        with qtbot.waitSignal(manager.journal_changed):
            manager.log_note('lost')
        assert manager.journal_error == 'disk full'
        monkeypatch.setattr(NotesFile, 'file_path', staticmethod(lambda base_dir=None: tmp_path / 'n.jsonl'))
        with qtbot.waitSignal(manager.journal_changed):
            manager.log_note('kept')
        assert manager.journal_error == ''

    def test_the_widget_shows_it(self, manager, monkeypatch, qtbot):
        widget = NotesWidget(manager=manager)
        qtbot.addWidget(widget)
        assert widget.journal_led.get_state() == 'idle'
        manager._set_journal_error('disk full')
        assert widget.journal_led.get_state() == 'critical'
        assert 'disk full' in widget.journal_led.toolTip()
