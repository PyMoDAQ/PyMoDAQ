import datetime
import json
from pathlib import Path

import pytest

from pymodaq_data.h5modules import file_naming
from pymodaq_data.h5modules.note_events import NoteEvents, NoteInfo
from pymodaq_gui.h5modules.notes_file import NotesFile
from pymodaq_gui.h5modules.saving import H5SaverBase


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

    def test_the_saving_folder_is_made_when_needed(self, tmp_path):
        base = tmp_path / 'not' / 'made' / 'yet'
        assert NotesFile.file_path(base).parent.is_dir()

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

    def test_failure_of_the_journal_is_reported(self, tmp_path, monkeypatch):
        results = []

        def failing(base_dir=None):
            raise OSError('disk full')
        monkeypatch.setattr(NotesFile, 'file_path', staticmethod(failing))
        NotesFile.register(results.append)
        try:
            NoteEvents.notify_note(NoteInfo(text='lost'))  # the registry logs the error, nothing is raised
            monkeypatch.setattr(NotesFile, 'file_path', staticmethod(lambda base_dir=None: tmp_path / 'n.jsonl'))
            NoteEvents.notify_note(NoteInfo(text='kept'))
        finally:
            NotesFile.unregister()
        assert results == ['disk full', '']
