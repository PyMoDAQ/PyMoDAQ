# -*- coding: utf-8 -*-
"""The notes of the experimenter: one manager for the whole process, and as many views of it as needed"""

import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from qtpy import QtCore, QtWidgets
from pymodaq_gui.utils.dock import Dock

from pymodaq_utils.config import GlobalConfig as Config
from pymodaq_utils.singleton import Singleton
from pymodaq_data.h5modules.h5_file_events import H5FileEvents
from pymodaq_data.h5modules.note_events import NoteEvents, NoteInfo
from pymodaq_data.h5modules.saving_events import SavingEvents, SavingInfo
from pymodaq_gui.h5modules.notes_file import NotesFile
from pymodaq_gui.plotting.utils.plot_utils import DetachablePanel
from pymodaq_gui.utils.layout import exclude_dock_from_layout
from pymodaq_gui.utils.widgets.notes_widget import NotesWidget
from pymodaq_gui.utils.widgets.journal_widget import JournalWidget
from pymodaq_gui.utils.widgets.widget_with_label_title import WidgetWithLabelTitle

logger = logging.getLogger(__name__)
config = Config()
NO_USER_NAMES = ('User name', 'unknown_user')  # the template value, and the one of an unknown login (utils config)

NO_TAG = ''
VIEW_TITLE = 'Journal/Notes'


class _QObjectSingleton(type(QtCore.QObject), Singleton):
    """Metaclass of a QObject that exists once in the process"""


class NotesManager(QtCore.QObject, metaclass=_QObjectSingleton):
    """The one place that knows the notes of the session, the tags, the savings and the open files

    The notes are never held by a window: a window (see :class:`NotesView`) only shows the state of the manager, so
    any number of them can be open (one per app that has a dockarea or a window) and they all show the same
    history, tags and status. A note logged anywhere (a view, :meth:`CustomApp.log_note`, any code that calls
    :meth:`NoteEvents.notify_note`) is received by the manager through :class:`NoteEvents`, and the apps write it in
    their open h5 file, each by its own listener. The manager also registers the :class:`NotesFile`, so every note is
    kept in the local notes file of the day.

    The manager is created the first time it is asked for, ``NotesManager()``. The events may come from a thread:
    they are turned into Qt signals, so the state and the views only change in the user interface thread.
    """
    listener_name = 'NotesManager'

    notes_changed = QtCore.Signal()  # a note was added to the history
    tags_changed = QtCore.Signal()
    status_changed = QtCore.Signal()  # a file was opened/closed or a saving started/ended
    message_changed = QtCore.Signal(str)  # an error to show, an empty text clears it
    author_changed = QtCore.Signal(str)
    journal_written = QtCore.Signal()  # a note has just been written in the daily journal
    journal_changed = QtCore.Signal(str)  # the daily journal did not accept a note (the error), or accepts again ('')

    _note_event = QtCore.Signal(object)  # NoteInfo
    _status_event = QtCore.Signal()
    _journal_event = QtCore.Signal(str)

    def __init__(self):
        super().__init__()
        self._notes: List[NoteInfo] = []
        self._savings: Dict[str, SavingInfo] = {}
        self._files: List[Path] = []
        self._message = ''
        self._journal_error = ''
        self._draft: Tuple[str, str] = ('', NO_TAG)  # the text and the tag typed in a view that was closed
        self._views: Dict[object, 'NotesView'] = {}
        self._author = self.preferences_author()

        self._note_event.connect(self._add_note)
        self._status_event.connect(self.status_changed)
        self._journal_event.connect(self._on_journal_result)
        NoteEvents.register(self.listener_name, self._on_note)
        SavingEvents.register(self.listener_name, self._on_saving_started, self._on_saving_ended)
        H5FileEvents.register(self.listener_name, on_closed=self._on_file_closed, on_opened=self._on_file_opened)
        NotesFile.register(self._journal_event.emit)  # may come from a thread: the signal queues it

    @classmethod
    def existing(cls) -> Optional['NotesManager']:
        """The manager if it was already created, else None (it is not created by this call)"""
        return Singleton._instances.get(cls)

    def close(self):
        """Remove the manager from the registries and close its views. A new manager is made when asked for again"""
        for view in list(self._views.values()):
            view.close()
        NoteEvents.unregister(self.listener_name)
        SavingEvents.unregister(self.listener_name)
        H5FileEvents.unregister(self.listener_name)
        NotesFile.unregister()
        Singleton.unregister(type(self))

    # notes
    @property
    def notes(self) -> List[NoteInfo]:
        """All the notes of the session, from any source"""
        return list(self._notes)

    # the author
    @staticmethod
    def preferences_author() -> str:
        """The user name of the preferences (the login of the computer user when the preferences were created), empty if
        it is unknown"""
        try:
            name = str(config('utils', 'user', 'name')).strip()
        except Exception:
            return ''
        return '' if name in NO_USER_NAMES else name

    @property
    def author(self) -> str:
        """Who writes the notes of this session: the user name of the preferences, or the one given in a notes widget

        Changing it does not change the preferences: it lasts until the application is closed.
        """
        return self._author

    @author.setter
    def author(self, name: str):
        name = name.strip()
        if name != self._author:
            self._author = name
            self.author_changed.emit(name)

    def log_note(self, text: str, tag: str = NO_TAG, author: Optional[str] = None) -> Optional[NoteInfo]:
        """Send a note to every listener: the apps (h5 files), the local notes file, a notebook gateway...

        It is linked to the savings that are running and signed by the author of the session (unless ``author`` is
        given). Nothing is done for an empty text.
        """
        if not text.strip():
            return None
        note = NoteInfo(text=text, tag=tag, groups=tuple(s.group_path for s in self._savings.values()),
                        author=self._author if author is None else author)
        NoteEvents.notify_note(note)  # this manager gets it back as every listener, and adds it to the history
        return note

    def _on_note(self, note: NoteInfo):
        self._note_event.emit(note)

    def _add_note(self, note: NoteInfo):
        self._notes.append(note)
        self.notes_changed.emit()

    # the draft of a view
    @property
    def draft(self) -> Tuple[str, str]:
        """Text and tag that were being typed when a view was closed, given back to the next view that opens"""
        return self._draft

    @draft.setter
    def draft(self, value: Tuple[str, str]):
        self._draft = value

    # tags
    @staticmethod
    def stored_tags() -> List[str]:
        try:
            return [str(tag) for tag in config('gui', 'notes', 'tags')]
        except Exception:
            return []

    def _store_tags(self, tags: List[str]):
        try:
            config['gui', 'notes', 'tags'] = tags
            self.message = ''
        except Exception as e:  # a config problem must not prevent taking notes, but it must be seen
            logger.warning(f'Could not store the tags: {e}')
            self.message = f'The tags could not be saved in the preferences: {e}'
        self.tags_changed.emit()

    def add_tag(self, tag: str) -> str:
        """Add a tag to the stored ones, returns it cleaned"""
        tag = tag.strip()
        if tag and tag not in self.stored_tags():
            self._store_tags(self.stored_tags() + [tag])
        return tag

    def remove_tag(self, tag: str):
        self._store_tags([t for t in self.stored_tags() if t != tag])

    # status
    @property
    def message(self) -> str:
        """The last error to show, empty if there is none"""
        return self._message

    @message.setter
    def message(self, text: str):
        if text != self._message:
            self._message = text
            self.message_changed.emit(text)

    @property
    def journal_error(self) -> str:
        """Why the last note could not be written in the daily journal, empty if it could"""
        return self._journal_error

    def _on_journal_result(self, error: str):
        self._set_journal_error(error)
        if not error:
            self.journal_written.emit()

    def _set_journal_error(self, error: str):
        if error != self._journal_error:
            self._journal_error = error
            self.journal_changed.emit(error)

    @property
    def savings(self) -> List[SavingInfo]:
        return list(self._savings.values())

    @property
    def open_files(self) -> List[Path]:
        return list(self._files)

    def status_text(self) -> str:
        """Short text: how many files are open and how many savings are running"""
        n_files, n_savings = len(self._files), len(self._savings)
        files = f'{n_files} file{"s" if n_files > 1 else ""} open' if n_files else 'no file open'
        savings = f'{n_savings} saving{"s" if n_savings > 1 else ""}' if n_savings else 'no saving'
        return f'{files}, {savings}'

    def status_tooltip(self) -> str:
        """Details of the destinations of the next note: the open files and the savings that it will be linked to"""
        lines = ['The next note goes to the journal and to every open file:']
        lines += [f'  {path}' for path in self._files] or ['  (no file open)']
        lines.append('It is linked to the running savings:')
        lines += [f'  {s.extension} ({s.group_path})' for s in self._savings.values()] or ['  (no saving running)']
        return '\n'.join(lines)

    @staticmethod
    def _saving_key(info: SavingInfo):
        """A saving id is only unique in its file: two files may both have a /RawData/Scan000"""
        return str(info.h5_path), info.saving_id

    def _on_saving_started(self, info: SavingInfo):
        self._savings[self._saving_key(info)] = info
        self._status_event.emit()

    def _on_saving_ended(self, info: SavingInfo):
        self._savings.pop(self._saving_key(info), None)
        self._status_event.emit()

    def _on_file_opened(self, path: Path):
        if path not in self._files:
            self._files.append(path)
        self._status_event.emit()

    def _on_file_closed(self, path: Path):
        if path in self._files:
            self._files.remove(path)
        self._status_event.emit()

    # views
    def view_of(self, host) -> Optional['NotesView']:
        return self._views.get(host)

    def show_view(self, host, show: bool = True):
        """Open the view of an app (a :class:`CustomApp`), or close it. An app has at most one view"""
        if show:
            if host not in self._views:
                self._views[host] = NotesView(self, host)
            self._views[host].open()
        elif host in self._views:
            self._views[host].close()

    def place_view(self, host):
        """Put the view of an app back at its place (far left of its dockarea) after the docks were moved"""
        view = self._views.get(host)
        if view is not None:
            view.place()

    def _view_closed(self, host):
        self._views.pop(host, None)
        if host.has_action('show_notes') and host.is_action_checked('show_notes'):
            host.set_action_checked('show_notes', False)


class NotesView(QtCore.QObject):
    """The window of the notes of an app: a dock on the far left of its dockarea, a floating window if it has none

    The dock exists only while the view is open and is left out of the layout files, so a layout never holds it.
    The panel has the title and the buttons of the ROIs panel: close, and attach/detach.
    """

    def __init__(self, manager: NotesManager, host):
        super().__init__()
        self.manager = manager
        self.host = host
        self.widget = NotesWidget(manager=manager)
        self.journal = JournalWidget(manager=manager)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(self.widget, 'Notes')
        self.tabs.addTab(self.journal, 'Journal')
        self.dock: Optional[Dock] = None
        self.is_open = False
        dockarea = getattr(host, 'dockarea', None)
        if dockarea is not None:
            self.dock = exclude_dock_from_layout(Dock(VIEW_TITLE, size=(350, 400)))
            self.dock.label.setDim(True)
        self.panel_widget = WidgetWithLabelTitle(VIEW_TITLE, self.tabs, closable=True, attachable=True,
                                                 expand_subwidget=True)
        self.panel_widget.sig_close.connect(self.close)
        self.panel_widget.closeEvent = lambda event: self.close()  # closing the floating window
        self.panel = DetachablePanel(self.panel_widget, self.dock, VIEW_TITLE, detached=False,
                                     is_shown=lambda: self.is_open, owner=self.dock)
        self.panel_widget.sig_attach_detach.connect(lambda detached: self._show(self.is_open))

    def open(self):
        if self.is_open:
            return
        self.is_open = True
        self.widget.set_draft(*self.manager.draft)
        if self.dock is not None:
            self.host.dockarea.addDock(self.dock, position='left')
        self._show(True)

    def place(self):
        if self.is_open and self.dock is not None:
            self.host.dockarea.moveDock(self.dock, 'left', None)
            self._show(True)

    def _show(self, show: bool):
        self.panel.show(show)
        if self.dock is not None and not self.panel.detached:
            self.dock.setVisible(show)

    def close(self):
        if not self.is_open:
            return
        self.is_open = False
        self.manager.draft = self.widget.draft()
        self.panel.show(False)
        if self.dock is not None:
            area = self.host.dockarea
            try:
                self.dock.close()
            except Exception as e:
                logger.debug(f'The notes dock could not be closed: {e}')
            area.docks.pop(self.dock.name(), None)
        self.widget.disconnect_manager()
        self.journal.disconnect_manager()
        self.manager._view_closed(self.host)
        self.panel_widget.deleteLater()
        self.deleteLater()
