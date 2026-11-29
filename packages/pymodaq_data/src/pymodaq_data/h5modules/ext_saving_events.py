# -*- coding: utf-8 -*-
"""Events sent when an extension starts and ends a saving (a scan, a logging, a ramp...)

An extension that saves data (see :class:`~pymodaq.utils.h5modules.module_saving.ExtensionSaver`) tells the
registered actions when a saving starts and when it ends. An action receives a :class:`ExtSavingInfo` and can, for
instance, create an entry in an electronic lab notebook, then update it. The action does not need to know
the extensions: it only reads the information given in the :class:`ExtSavingInfo`.

The end of a saving is the end of the writing of its group: the h5 file may stay open (a restart of an optimizer or a
batch of scans goes on in the same file). The closing of the files is announced by
:class:`~pymodaq_data.h5modules.file_actions.FileActions`, not here.
"""
import dataclasses
from datetime import datetime
from pathlib import Path
import threading
from types import MappingProxyType
from typing import Any, Callable, Dict, List, Mapping, Optional

from pymodaq_data.h5modules.file_actions import FileActions
from pymodaq_utils.logger import set_logger, get_module_name

logger = set_logger(get_module_name(__file__))


def iso_now() -> str:
    """The current time in ISO 8601 with the offset to UTC, for instance ``2026-11-27T15:04:05+01:00``"""
    return datetime.now().astimezone().isoformat(timespec='seconds')


def freeze(value: Any) -> Any:
    """A copy of a value that cannot be modified: dicts become read-only mappings, lists tuples and sets frozensets

    Other values are returned as they are, they should be simple (text, numbers, booleans...).
    """
    if isinstance(value, Mapping):
        return MappingProxyType({key: freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(freeze(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(freeze(item) for item in value)
    return value


@dataclasses.dataclass(frozen=True)
class ExtSavingInfo:
    """What is known about a saving. It cannot be modified: the end of a saving gets a new one, made with :meth:`ended`

    Attributes
    ----------
    group_path: str
        Path of the group of the saving in the h5 file: with ``h5_path`` it identifies the saving, the same one at
        its start and at its end (an action matches the two events with it)
    extension: str
        Title of the extension that does the saving
    h5_path: Path, optional
        The h5 file in which the data of the saving are written
    started_at: str
        ISO 8601 time with the offset to UTC, taken when the saving started. It is also written as the
        ``saving_start`` attribute of the group, so the file itself tells when the saving started
    ended_at: str, optional
        Same, taken when the saving ended. None while the saving is going on
    payload: Mapping
        Free information given by the extension (see ``CustomApp.saving_payload``), for instance the scan type. It is a
        read-only copy, so a listener cannot change what the others receive
    snapshot_path: Path, optional
        A PNG picture of the extension at the end of the saving, None if there is none
    """
    extension: str
    h5_path: Optional[Path] = None
    payload: Mapping[str, Any] = dataclasses.field(default_factory=dict)
    group_path: str = ''
    started_at: str = dataclasses.field(default_factory=iso_now)
    ended_at: Optional[str] = None
    snapshot_path: Optional[Path] = None

    def __post_init__(self):
        object.__setattr__(self, 'payload', freeze(self.payload))  # a frozen dataclass is set with object.__setattr__

    @property
    def saving_id(self) -> str:
        """What identifies the saving in its file: the path of its group"""
        return self.group_path

    def ended(self, snapshot_path: Optional[Path] = None) -> 'ExtSavingInfo':
        """The same saving, with its end time taken now and the picture taken at its end"""
        return dataclasses.replace(self, ended_at=iso_now(), snapshot_path=snapshot_path)


ExtSavingEvent = Callable[[ExtSavingInfo], None]  # what an action calls: it receives the information on the saving


@dataclasses.dataclass(frozen=True)
class ExtSavingAction:
    """The two functions of an action, each of them can be None. It cannot be modified once created"""
    on_started: Optional[ExtSavingEvent] = None
    on_ended: Optional[ExtSavingEvent] = None


class ExtSavingEvents:
    """List of the actions to call when an extension starts or ends a saving, each one has a name

    As :class:`~pymodaq_data.h5modules.file_actions.FileActions`, the class is used directly, as a registry,
    and is never instantiated. The functions are called in the thread of the extension, so they should return
    quickly and give a long work to a thread of their own. If an action fails, the error is logged and the
    saving continues.
    """
    _actions: Dict[str, ExtSavingAction] = {}  # the registered actions, by name
    _lock = threading.RLock()

    def __new__(cls, *args, **kwargs):
        raise TypeError(f'{cls.__name__} is a registry: use its class methods, do not create an instance')

    @classmethod
    def register(cls, name: str, on_started: Optional[ExtSavingEvent] = None, on_ended: Optional[ExtSavingEvent] = None):
        """Register (or replace) the action called ``name``"""
        with cls._lock:
            cls._actions[name] = ExtSavingAction(on_started, on_ended)

    @classmethod
    def unregister(cls, name: str):
        with cls._lock:
            cls._actions.pop(name, None)

    @classmethod
    def names(cls) -> List[str]:
        with cls._lock:
            return list(cls._actions)

    @classmethod
    def notify_started(cls, info: ExtSavingInfo):
        """Run the ``on_started`` functions: a run has just started"""
        cls._notify('on_started', info)

    @classmethod
    def notify_ended(cls, info: ExtSavingInfo):
        """Run the ``on_ended`` functions: a saving is over (its file may stay open)"""
        cls._notify('on_ended', info)

    @classmethod
    def _notify(cls, event: str, info: ExtSavingInfo):
        with cls._lock:
            actions = list(cls._actions.items())  # a copy: an action may register another one

        for name, action in actions:
            fun = getattr(action, event)
            if fun is None:
                continue
            try:
                fun(info)
            except Exception as e:  # an action must not stop the saving, nor the other actions
                logger.warning(f'The action "{name}" failed on the {event} event of the saving of '
                               f'{info.extension}: {e}')


class SavingEventsMixin:
    """Mixin for the savers that tell the :class:`ExtSavingEvents` when a saving starts and when it ends

    The saver using it (the ``ExtensionSaver`` for instance) must have a ``_h5saver`` (the saver of the h5 file) and
    a ``_module`` with a ``title`` and a ``saving_payload()`` method (a ``CustomApp`` for instance). It calls
    :meth:`saving_started` when it creates the group of a new saving, and the app calls :meth:`end_saving` when it has
    finished writing it.
    """
    _h5saver: Any
    _module: Any

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._open_savings: Dict[str, ExtSavingInfo] = {}  # the savings that started and did not end yet, by id

    @property
    def saving(self) -> Optional[ExtSavingInfo]:
        """The last saving that started and did not end yet (see :meth:`saving_started`), None if there is none"""
        return list(self._open_savings.values())[-1] if self._open_savings else None

    def saving_started(self, node: Any):
        """Tell the registered actions (see :class:`ExtSavingEvents`) that a saving starts, in the current h5 file

        Called when the group ``node`` is created for the saving. The start time is written in the group as the
        ``saving_start`` attribute. The information on the saving is given by the module (``saving_payload``).
        """
        h5saver = self._h5saver
        h5_path = None
        if h5saver is not None and h5saver.h5_file_path is not None and h5saver.h5_file_name:
            h5_path = Path(h5saver.h5_file_path).joinpath(h5saver.h5_file_name)
        try:
            payload = dict(self._module.saving_payload())
        except Exception as e:  # a payload that fails must not prevent the saving
            logger.warning(f'The payload of the saving of {self._module.title} could not be read: {e}')
            payload = {}
        info = ExtSavingInfo(extension=self._module.title, h5_path=h5_path, payload=payload,
                             group_path=str(node.path))
        try:
            node.set_attr('saving_start', info.started_at)
        except Exception as e:  # the attribute is a help for who reads the file: it must not prevent the saving
            logger.warning(f'The start time of the saving of {self._module.title} could not be written: {e}')
        self._open_savings[info.saving_id] = info
        ExtSavingEvents.notify_started(info)

    def snapshot_file_path(self, saving_id: Optional[str] = None) -> Optional[Path]:
        """Where the picture of a saving is saved: next to its h5 file. None if there is no such saving or no file

        Parameters
        ----------
        saving_id: str, optional
            The saving, the last one that did not end if None
        """
        saving = self._open_savings.get(saving_id) if saving_id is not None else self.saving
        if saving is None or saving.h5_path is None:
            return None
        group_name = saving.group_path.strip('/').replace('/', '_')
        return saving.h5_path.with_name(f'{saving.h5_path.stem}_{group_name}.png')

    def end_saving(self, snapshot_path: Optional[Path] = None, saving_id: Optional[str] = None):
        """Tell the registered actions that a saving is over: the module has finished writing its group

        The h5 file may stay open, its closing is told by the :class:`FileActions`.

        Nothing happens if the saving is unknown or already ended. A picture of the module, if any, is a file
        written by PyMoDAQ: it is announced to the :class:`FileActions` as a closed file, so it can be copied as the
        h5 files are.

        Parameters
        ----------
        snapshot_path: Path, optional
            The picture of the module at the end of the saving
        saving_id: str, optional
            The saving to end, the last one that did not end if None. A batch of scans gives the id of the scan that is
            over, as the next one may have started already.
        """
        saving = self._open_savings.pop(saving_id, None) if saving_id is not None else None
        if saving_id is None and self._open_savings:
            saving = self._open_savings.pop(list(self._open_savings)[-1])
        if saving is None:
            return
        info = saving.ended(snapshot_path)
        if snapshot_path is not None:
            FileActions.notify_closed(snapshot_path)
        ExtSavingEvents.notify_ended(info)
