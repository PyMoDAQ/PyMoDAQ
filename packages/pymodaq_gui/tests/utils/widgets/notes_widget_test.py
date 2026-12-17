import datetime
import json
from pathlib import Path

import pytest

from pymodaq_data.h5modules import file_naming
from pymodaq_data.h5modules.note_events import NoteEvents, NoteInfo
from pymodaq_data.h5modules.saving_events import SavingEvents, SavingInfo
from pymodaq_gui.h5modules.notes_file import NotesFile
from pymodaq_gui.h5modules.saving import H5SaverBase
from pymodaq_gui.utils.widgets import notes_widget
from pymodaq_gui.utils.widgets.notes_widget import NotesWidget


@pytest.fixture
def tags(monkeypatch):
    """Keep the tags in memory, not in the user config"""
    store = ['good', 'bad']
    monkeypatch.setattr(NotesWidget, 'stored_tags', staticmethod(lambda: list(store)))
    monkeypatch.setattr(NotesWidget, '_store_tags', staticmethod(lambda t: store.__setitem__(slice(None), t)))
    return store


@pytest.fixture
def widget(qtbot, tags):
    wid = NotesWidget()
    qtbot.addWidget(wid)
    yield wid
    wid.unregister()


class TestNotesWidget:
    def test_log_note_sends_event_and_clears(self, widget):
        received = []
        NoteEvents.register('test', received.append)
        try:
            widget.text_edit.setPlainText('a **note**')
            widget.tag_combo.setCurrentIndex(widget.tag_combo.findData('bad'))
            widget.log_note()
        finally:
            NoteEvents.unregister('test')
        assert len(received) == 1
        assert received[0].text == 'a **note**'
        assert received[0].tag == 'bad'
        assert received[0].groups == ()
        assert widget.text_edit.toPlainText() == ''
        assert widget.tag_combo.currentIndex() == 0
        assert 'a **note**' in widget.history.toPlainText() or 'a note' in widget.history.toPlainText()

    def test_empty_note_is_not_sent(self, widget):
        received = []
        NoteEvents.register('test', received.append)
        try:
            widget.text_edit.setPlainText('   ')
            widget.log_note()
        finally:
            NoteEvents.unregister('test')
        assert received == []

    def test_tags(self, widget, tags):
        assert widget.tags() == ['good', 'bad']
        widget.add_tag('new')
        assert tags == ['good', 'bad', 'new']
        assert widget.tag_combo.currentData() == 'new'
        widget.remove_tag('good')
        assert widget.tags() == ['bad', 'new']

    def test_groups_follow_the_savings(self, widget):
        info = SavingInfo(extension='DAQ_Scan', group_path='/RawData/Scan000')
        SavingEvents.notify_started(info)
        widget._update_status()
        assert widget.current_groups() == ['/RawData/Scan000']
        assert 'DAQ_Scan' in widget.status_label.text()
        received = []
        NoteEvents.register('test', received.append)
        try:
            widget.text_edit.setPlainText('during')
            widget.log_note()
            SavingEvents.notify_ended(info.ended())
            widget.text_edit.setPlainText('after')
            widget.log_note()
        finally:
            NoteEvents.unregister('test')
        assert received[0].groups == ('/RawData/Scan000',)
        assert received[1].groups == ()


class TestNotesFile:
    def test_day_path_is_used(self, tmp_path, monkeypatch, naming_defaults):
        monkeypatch.setattr(file_naming.CurrentExperiment, '_name', 'MOKE bench')
        monkeypatch.setattr(file_naming.CurrentExperiment, '_date', None)
        path = NotesFile.file_path(tmp_path)
        assert path.parent == H5SaverBase.get_day_path(tmp_path)
        assert path.parent.parent.name == 'mokebench'
        assert path.name == f'mokebench_notes_{path.parent.name}.jsonl'

    def test_day_of_the_experiment(self, tmp_path, monkeypatch, naming_defaults):
        """The notes of a night stay in the file of the day the experiment was loaded"""
        monkeypatch.setattr(file_naming.CurrentExperiment, '_name', 'MOKE')
        monkeypatch.setattr(file_naming.CurrentExperiment, '_date', datetime.date(2026, 12, 17))
        assert NotesFile.file_path(tmp_path) == tmp_path / 'moke' / '20261217' / 'moke_notes_20261217.jsonl'

    def test_write_lines(self, tmp_path, monkeypatch, naming_defaults):
        monkeypatch.setattr(file_naming.CurrentExperiment, '_name', 'MOKE bench')
        NotesFile.write(NoteInfo(text='one', tag='good'), tmp_path)
        path = NotesFile.write(NoteInfo(text='two\nlines'), tmp_path)
        lines = path.read_text(encoding='utf-8').splitlines()
        assert [json.loads(l)['text'] for l in lines] == ['one', 'two\nlines']
        assert json.loads(lines[0])['experiment'] == 'MOKE bench'  # as typed, not cleaned

    def test_registered_listener(self, tmp_path, monkeypatch):
        monkeypatch.setattr(NotesFile, 'file_path', staticmethod(lambda base_dir=None: tmp_path / 'n.jsonl'))
        NotesFile.register()
        try:
            NoteEvents.notify_note(NoteInfo(text='hello'))
        finally:
            NotesFile.unregister()
        assert json.loads((tmp_path / 'n.jsonl').read_text().splitlines()[0])['text'] == 'hello'
