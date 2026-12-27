# -*- coding: utf-8 -*-
"""The entries of the ``Logger`` array of a h5 file, where the notes of the experimenter are kept"""

import dataclasses
import datetime
import json
import logging
import math
import re
from typing import List, Optional

from pymodaq_data.h5modules.note_events import NoteInfo
from pymodaq_data.h5modules.saving import LOGGER_NAME, LOGGER_TIME_NAME

logger = logging.getLogger(__name__)

RAW_GROUP_PATH = '/RawData'


@dataclasses.dataclass(frozen=True)
class LogEntry:
    """One entry of the ``Logger`` array

    Attributes
    ----------
    text: str
        The entry as written in the file
    time: float, optional
        Its time in seconds since the epoch (UTC) given by the time axis of the logger, None if the file has none
        for this entry (a file written before the time axis existed, or written while it could not be extended)
    note: NoteInfo, optional
        The note this entry is, None for an ordinary log entry
    """
    text: str
    time: Optional[float] = None
    note: Optional[NoteInfo] = None


def _note_from_text(text: str) -> Optional[NoteInfo]:
    """The note a text is, None if it is not the JSON of a saved note (a JSON object of the fields of :meth:`NoteInfo.to_json`)"""
    if not text.lstrip().startswith('{'):
        return None
    try:
        data = json.loads(text)
        fields = {field.name for field in dataclasses.fields(NoteInfo)}
        if not isinstance(data, dict) or not {'text', 'time'} <= set(data) <= fields:
            return None  # an ordinary log line that happens to be JSON (a saved note has at least text and time)
        if not isinstance(data['text'], str) or not isinstance(data['time'], str) \
                or not isinstance(data.get('groups', []), list) \
                or not all(isinstance(group, str) for group in data.get('groups', [])):
            return None  # checked on the JSON itself, a string of groups would be split in characters later
        note = NoteInfo(**data)
    except (ValueError, TypeError, RecursionError):  # RecursionError: JSON nested too deeply, still a plain log line
        return None
    return note


def parse_entry(text, time: Optional[float] = None) -> LogEntry:
    """Make the entry from the text of the file: a JSON text of a note is a note, anything else is a log line"""
    if isinstance(text, bytes):
        text = text.decode('utf-8', errors='replace')
    if time is not None and (isinstance(time, float) and math.isnan(time)):
        time = None
    note = _note_from_text(text)
    if time is None and note is not None:
        try:
            time = note.epoch  # the time of a note is also inside its text
        except (ValueError, TypeError):
            time = None
    return LogEntry(text=text, time=None if time is None else float(time), note=note)


def _object_backed(node) -> bool:
    """True for a PyTables array of pickled objects: reading it would unpickle what the file contains, so it is never
    read here (the logger of PyMoDAQ is an array of plain strings)"""
    try:
        return type(node.array.atom).__name__ == 'ObjectAtom'
    except Exception:
        return False


def read_logger_entries(h5utils, raw_group_path: str = RAW_GROUP_PATH) -> List[LogEntry]:
    """The entries of the logger of a file opened in a :class:`~pymodaq_data.h5modules.browsing.H5BrowserUtil`

    A file without logger, or whose logger cannot be read, has no entry.
    """
    try:
        raw_group = h5utils.get_node(raw_group_path)
        names = list(h5utils.get_children(raw_group))
        if LOGGER_NAME not in names:
            return []
        logger_node = h5utils.get_node(raw_group_path, name=LOGGER_NAME)
        if _object_backed(logger_node):
            logger.warning('The Logger of the file stores objects, it is not read')
            return []
        texts = list(logger_node.read())
    except Exception as e:
        logger.debug(f'The logger of the file could not be read: {e}')
        return []
    times = []
    try:
        if LOGGER_TIME_NAME in names:
            time_node = h5utils.get_node(raw_group_path, name=LOGGER_TIME_NAME)
            if not _object_backed(time_node):
                times = [float(value) for value in time_node.read()]
    except Exception as e:  # the texts are still worth showing without their time axis
        logger.debug(f'The time axis of the logger could not be read: {e}')
    return [parse_entry(text, times[ind] if ind < len(times) else None) for ind, text in enumerate(texts)]


def notes_of(entries: List[LogEntry]) -> List[NoteInfo]:
    """The notes among the entries, in the order of the file"""
    return [entry.note for entry in entries if entry.note is not None]


def epoch_to_text(epoch: Optional[float]) -> str:
    """Time of an entry for display, in the time zone of the computer"""
    if epoch is None:
        return ''
    try:
        return datetime.datetime.fromtimestamp(epoch).astimezone().isoformat(timespec='seconds')
    except (OverflowError, OSError, ValueError):  # an unusable time is shown as no time
        return ''


def longest_backtick_run(text: str) -> int:
    return max((len(run) for run in re.findall('`+', text)), default=0)


def entries_markdown(entries: List[LogEntry]) -> str:
    """The entries as one Markdown text: a note as in the notes history, an ordinary log line with its time"""
    from pymodaq_gui.utils.widgets.notes_widget import NotesWidget
    parts = []
    for entry in entries:
        if entry.note is not None:
            parts.append(NotesWidget.note_markdown(entry.note))
        else:
            when = epoch_to_text(entry.time)
            fence = '`' * max(3, longest_backtick_run(entry.text) + 1)  # the text is shown as it is, not as Markdown
            head = f'{when} `log`' if when else '`log`'
            parts.append(f'{head}\n\n{fence}\n{entry.text}\n{fence}')
    return '\n\n---\n\n'.join(parts)
