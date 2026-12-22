# -*- coding: utf-8 -*-
"""Local text file in which every note of the experimenter is written, whatever the state of the h5 files"""

import logging
from pathlib import Path
from typing import Callable, Optional

from pymodaq_utils.config import GlobalConfig as Config
from pymodaq_data.h5modules.note_events import NoteEvents, NoteInfo
from pymodaq_gui.h5modules.saving import H5SaverBase

logger = logging.getLogger(__name__)
config = Config()


class NotesFile:
    """Write each note as one JSON line in the file ``notes_YYYYMMDD.jsonl`` of the folder of the day

    The folder is given by :meth:`H5SaverBase.get_day_path` from the base saving path of the configuration, so
    the notes follow any change of the way the saving folders are organised. Once :meth:`register` is called, every
    note sent to :class:`~pymodaq_data.h5modules.note_events.NoteEvents` is written.
    """
    listener_name = 'NotesFile'

    @staticmethod
    def file_path(base_dir: Optional[Path] = None) -> Path:
        """Path of the notes file of today, its folder is created if needed"""
        if base_dir is None:
            base_dir = config('data', 'data_saving', 'h5file', 'save_path')
        day_path = H5SaverBase.get_day_path(base_dir)
        return day_path / f'notes_{day_path.name}.jsonl'

    @classmethod
    def write(cls, note: NoteInfo, base_dir: Optional[Path] = None) -> Path:
        path = cls.file_path(base_dir)
        with path.open('a', encoding='utf-8') as file:
            file.write(note.to_json() + '\n')
        return path

    _on_result: Optional[Callable[[str], None]] = None

    @classmethod
    def register(cls, on_result: Optional[Callable[[str], None]] = None):
        """Write every note from now on

        Parameters
        ----------
        on_result: callable, optional
            Called after each note with an empty text if the note was written, else with the error. It is called in
            the thread of the sender of the note.
        """
        cls._on_result = on_result
        NoteEvents.register(cls.listener_name, cls._on_note)

    @classmethod
    def unregister(cls):
        cls._on_result = None
        NoteEvents.unregister(cls.listener_name)

    @classmethod
    def _on_note(cls, note: NoteInfo):
        try:
            cls.write(note)
        except Exception as e:
            if cls._on_result is not None:
                cls._on_result(str(e))
            raise  # the registry logs it, as for any action
        if cls._on_result is not None:
            cls._on_result('')
