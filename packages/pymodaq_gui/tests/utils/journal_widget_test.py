import json
from pathlib import Path

import pytest

from pymodaq_data.h5modules.note_events import NoteInfo
from pymodaq_gui.h5modules.notes_file import NotesFile
from pymodaq_gui.utils.notes_manager import NotesManager
from pymodaq_gui.utils.widgets.journal_widget import JournalWidget


def note(text, time='2026-12-22T10:00:00+01:00', author='Ada'):
    return NoteInfo(text=text, tag='', groups=(), author=author, time=time)


def write(path: Path, *notes, extra_lines=()):
    lines = [n.to_json() for n in notes] + list(extra_lines)
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return path


class TestRead:
    def test_notes_in_the_order_written(self, tmp_path):
        path = write(tmp_path / 'notes_20261222.jsonl', note('first'), note('second'))
        assert [n.text for n in NotesFile.read(path)] == ['first', 'second']

    def test_missing_file_has_no_notes(self, tmp_path):
        assert NotesFile.read(tmp_path / 'nothing.jsonl') == []

    def test_lines_that_are_not_notes_are_skipped(self, tmp_path):
        path = write(tmp_path / 'j.jsonl', note('kept'),
                     extra_lines=['not json at all', json.dumps({'unexpected': 1}), '', '[1, 2]'])
        assert [n.text for n in NotesFile.read(path)] == ['kept']


@pytest.fixture
def manager(qtbot):
    manager = NotesManager()
    yield manager
    manager.close()


@pytest.fixture
def journal(qtbot, manager, tmp_path):
    widget = JournalWidget(manager=manager)
    qtbot.addWidget(widget)
    yield widget
    widget.disconnect_manager()


class TestJournalWidget:
    def test_shows_the_journal_of_the_day_by_default(self, journal):
        assert journal.path == NotesFile.file_path()
        assert journal.is_today() and '(today)' in journal.path_label.text()

    def test_shows_another_journal(self, journal, tmp_path):
        other = write(tmp_path / 'other.jsonl', note('from another day'), note('and more'))
        journal.open_file(other)
        assert journal.path == other and not journal.is_today()
        assert 'from another day' in journal.view.toPlainText() and 'and more' in journal.view.toPlainText()
        assert [n.text for n in journal.notes] == ['from another day', 'and more']

    def test_missing_file_is_said(self, journal, tmp_path):
        journal.open_file(tmp_path / 'missing.jsonl')
        assert 'no such file' in journal.path_label.text() and journal.notes == []

    def test_today_button_comes_back_to_the_day(self, journal, tmp_path):
        journal.open_file(write(tmp_path / 'other.jsonl', note('elsewhere')))
        journal.today_button.click()
        assert journal.is_today()

    def test_never_writes_the_journal_it_shows(self, journal, tmp_path):
        other = write(tmp_path / 'other.jsonl', note('x'))
        before = other.read_bytes()
        journal.open_file(other)
        journal.reload()
        assert other.read_bytes() == before

    def test_follows_the_notes_of_the_session_when_showing_today(self, qtbot, journal, manager):
        manager.author = 'Ada'
        with qtbot.waitSignal(manager.journal_written, timeout=5000):
            manager.log_note('written now', '')
        assert 'written now' in journal.view.toPlainText()

    def test_does_not_follow_the_session_when_showing_another_journal(self, qtbot, journal, manager, tmp_path):
        journal.open_file(write(tmp_path / 'other.jsonl', note('old')))
        manager.author = 'Ada'
        with qtbot.waitSignal(manager.journal_written, timeout=5000):
            manager.log_note('written now', '')
        assert 'written now' not in journal.view.toPlainText()
        assert 'old' in journal.view.toPlainText()

    def test_open_dialog_opens_the_chosen_file(self, journal, tmp_path, monkeypatch):
        from qtpy import QtWidgets
        chosen = write(tmp_path / 'chosen.jsonl', note('chosen note'))
        monkeypatch.setattr(QtWidgets.QFileDialog, 'getOpenFileName', lambda *args, **kwargs: (str(chosen), ''))
        journal.open_dialog()
        assert journal.path == chosen and 'chosen note' in journal.view.toPlainText()

    def test_open_dialog_cancelled_changes_nothing(self, journal, monkeypatch):
        from qtpy import QtWidgets
        path = journal.path
        monkeypatch.setattr(QtWidgets.QFileDialog, 'getOpenFileName', lambda *args, **kwargs: ('', ''))
        journal.open_dialog()
        assert journal.path == path


def test_a_record_with_bad_groups_is_skipped(tmp_path):
    path = tmp_path / 'notes_x.jsonl'
    good = NoteInfo(text='good', time='2026-12-22T10:00:00+00:00')
    path.write_text('{"text": "bad", "groups": [1]}\n' + good.to_json() + '\n', encoding='utf-8')
    assert [n.text for n in NotesFile.read(path)] == ['good']


def test_the_widget_opens_when_the_folder_of_the_day_cannot_be_made(qtbot, monkeypatch):
    def fail(*args, **kwargs):
        raise PermissionError('no folder')
    monkeypatch.setattr(NotesFile, 'file_path', staticmethod(fail))
    widget = JournalWidget()
    qtbot.addWidget(widget)
    assert widget.path is None
    assert not widget.is_today()
