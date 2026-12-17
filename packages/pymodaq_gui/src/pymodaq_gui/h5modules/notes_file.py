# -*- coding: utf-8 -*-
"""Local text file in which every note of the experimenter is written, whatever the state of the h5 files"""

import json
import logging
from pathlib import Path
from typing import Optional

from pymodaq_utils.config import GlobalConfig as Config
from pymodaq_data.h5modules import file_naming
from pymodaq_data.h5modules.note_events import NoteEvents, NoteInfo

logger = logging.getLogger(__name__)
config = Config()


class NotesFile:
    """Write each note as one JSON line in the notes file of the current experiment

    One file per experiment and per day, ``<experiment>_notes_<YYYYMMDD>.jsonl``, in the folder of the data of
    this experiment and day (see :func:`pymodaq_data.h5modules.file_naming.notes_file_path`). The day is the one the
    experiment was loaded in the dashboard, so that the notes of a night of measurements stay in one file. Once
    :meth:`register` is called, every note sent to :class:`~pymodaq_data.h5modules.note_events.NoteEvents` is
    written.
    """
    listener_name = 'NotesFile'

    @staticmethod
    def file_path(base_dir: Optional[Path] = None) -> Path:
        """Path of the notes file of the current experiment, its folder is created if needed"""
        if base_dir is None:
            base_dir = config('data', 'data_saving', 'h5file', 'save_path')
        return file_naming.notes_file_path(base_dir, file_naming.CurrentExperiment.name(),
                                           file_naming.CurrentExperiment.date())

    @classmethod
    def write(cls, note: NoteInfo, base_dir: Optional[Path] = None) -> Path:
        """Append the note as one JSON line, with the name of the experiment as typed (key ``experiment``): two
        experiments whose names only differ once cleaned share a file, their notes stay told apart"""
        path = cls.file_path(base_dir)
        record = json.loads(note.to_json())
        record['experiment'] = file_naming.CurrentExperiment.name() or ''
        with path.open('a', encoding='utf-8') as file:
            file.write(json.dumps(record, ensure_ascii=False) + '\n')
        return path

    @classmethod
    def register(cls):
        NoteEvents.register(cls.listener_name, cls._on_note)

    @classmethod
    def unregister(cls):
        NoteEvents.unregister(cls.listener_name)

    @classmethod
    def _on_note(cls, note: NoteInfo):
        cls.write(note)
