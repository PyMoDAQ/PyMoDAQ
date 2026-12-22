# -*- coding: utf-8 -*-
"""Events sent when the experimenter logs a note while an experiment is going on

A note is a short text, with an optional tag, written by the experimenter (see the notes widget of the dashboard) at
any time, for instance to say that the data being taken look bad. The registered actions receive a
:class:`NoteInfo` and can, for instance, write the note in the h5 file in which the data are saved, or add it to
the journal of an electronic lab notebook. As for the other registries
(:class:`~pymodaq_data.h5modules.saving_events.SavingEvents`,
:class:`~pymodaq_data.h5modules.h5_file_events.H5FileEvents`), an action does not need to know who sends the notes.
"""
import dataclasses
from datetime import datetime
import json
import threading
from typing import Callable, Dict, List, Optional, Tuple

from pymodaq_utils.logger import set_logger, get_module_name

logger = set_logger(get_module_name(__file__))


def iso_now_ms() -> str:
    """The current time in ISO 8601 with the offset to UTC, to the millisecond, for instance
    ``2026-12-10T14:35:01.123+01:00``"""
    return datetime.now().astimezone().isoformat(timespec='milliseconds')


@dataclasses.dataclass(frozen=True)
class NoteInfo:
    """A note of the experimenter. It cannot be modified once created

    Attributes
    ----------
    text: str
        The text, kept exactly as typed (it may be Markdown, it is not enforced)
    tag: str
        An optional short word qualifying the note (good, bad, to redo...), empty if there is none
    groups: tuple of str
        The paths of the groups of the savings that were running when the note was logged, empty if none was
    author: str
        Who wrote the note (the user name of the preferences unless it was changed in the notes widget), empty if unknown
    time: str
        ISO 8601 time with the offset to UTC, taken when the note was logged (not when it is written or sent)
    """
    text: str
    tag: str = ''
    groups: Tuple[str, ...] = ()
    author: str = ''
    time: str = dataclasses.field(default_factory=iso_now_ms)

    def __post_init__(self):
        object.__setattr__(self, 'groups', tuple(self.groups))  # a frozen dataclass is set with object.__setattr__

    @property
    def epoch(self) -> float:
        """The time of the note in seconds since the epoch (UTC), the value of the time axis of the notes in a h5 file"""
        return datetime.fromisoformat(self.time).timestamp()

    def to_json(self) -> str:
        """The note as a JSON text, the way it is written in a h5 file or in the local notes file (one line)"""
        return json.dumps(dataclasses.asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> 'NoteInfo':
        """The note written by :meth:`to_json`"""
        return cls(**json.loads(text))


NoteEvent = Callable[[NoteInfo], None]  # what an action calls: it receives the note


@dataclasses.dataclass(frozen=True)
class NoteListener:
    """What a registered action does with the notes of the experimenter

    Its only function, ``on_note``, receives the :class:`NoteInfo` of each note logged anywhere in the application
    (a notes view, :meth:`CustomApp.log_note`, a script). It can be None for an action that does not care about the
    notes. The listener is frozen so an action cannot be modified once registered: register it again to replace it.
    """
    on_note: Optional[NoteEvent] = None


class NoteEvents:
    """List of the actions to call when the experimenter logs a note, each one has a name

    As :class:`~pymodaq_data.h5modules.saving_events.SavingEvents`, the class is used directly, as a registry, and is
    never instantiated. The functions are called in the thread of the sender (the user interface thread for the
    notes widget), so they should return quickly and give a long work to a thread of their own. If an action fails,
    the error is logged and the others are still called.
    """
    _actions: Dict[str, NoteListener] = {}  # the registered actions, by name
    _lock = threading.RLock()

    def __new__(cls, *args, **kwargs):
        raise TypeError(f'{cls.__name__} is a registry: use its class methods, do not create an instance')

    @classmethod
    def register(cls, name: str, on_note: Optional[NoteEvent] = None):
        """Register (or replace) the action called ``name``"""
        with cls._lock:
            cls._actions[name] = NoteListener(on_note)

    @classmethod
    def unregister(cls, name: str):
        with cls._lock:
            cls._actions.pop(name, None)

    @classmethod
    def names(cls) -> List[str]:
        with cls._lock:
            return list(cls._actions)

    @classmethod
    def notify_note(cls, info: NoteInfo):
        """Run the ``on_note`` functions: the experimenter has just logged a note"""
        with cls._lock:
            actions = list(cls._actions.items())  # a copy: an action may register another one

        for name, action in actions:
            if action.on_note is None:
                continue
            try:
                action.on_note(info)
            except Exception as e:  # an action must not stop the other actions
                logger.warning(f'The action "{name}" failed on a note ({info.time}): {e}')
