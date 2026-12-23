# -*- coding: utf-8 -*-
"""Read-only view of a journal file: the notes of the day by default, or any other journal file"""

import logging
from pathlib import Path
from typing import List, Optional

from qtpy import QtCore, QtWidgets

from pymodaq_data.h5modules.note_events import NoteInfo
from pymodaq_utils.config import GlobalConfig as Config
from pymodaq_gui.h5modules.notes_file import NotesFile
from pymodaq_gui.utils.widgets.notes_widget import NotesWidget

logger = logging.getLogger(__name__)
config = Config()


class JournalWidget(QtWidgets.QWidget):
    """Shows the notes written in a journal file (see :class:`~pymodaq_gui.h5modules.notes_file.NotesFile`)

    It never writes: the file is only read. It opens the journal of the day, which follows the notes logged during
    the session, and the user can open any other journal file to read it (a day before, the journal of another
    experiment, a file received from a colleague). Changing the file never touches the notes of the session.

    Parameters
    ----------
    manager: NotesManager, optional
        Whose writes in the journal of the day are followed to keep it up to date
    """
    path_changed = QtCore.Signal(object)  # the Path of the journal now shown

    def __init__(self, parent=None, manager=None):
        super().__init__(parent)
        self.manager = manager
        self._path: Optional[Path] = None
        self._notes: List[NoteInfo] = []
        self._following_today = False  # True while the journal of the day is shown, even after midnight
        self._setup_ui()
        if manager is not None:
            manager.journal_written.connect(self._on_session_notes)  # after each write of the journal
        self.show_today()

    def _setup_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        row = QtWidgets.QHBoxLayout()
        self.today_button = QtWidgets.QPushButton('Today')
        self.today_button.setToolTip('Show the journal of the day')
        self.today_button.clicked.connect(self.show_today)
        row.addWidget(self.today_button)
        self.open_button = QtWidgets.QPushButton('Open journal...')
        self.open_button.setToolTip('Read another journal file (it is never modified)')
        self.open_button.clicked.connect(self.open_dialog)
        row.addWidget(self.open_button)
        self.reload_button = QtWidgets.QToolButton()
        self.reload_button.setText('\u21bb')
        self.reload_button.setToolTip('Read the file again')
        self.reload_button.clicked.connect(self.reload)
        row.addWidget(self.reload_button)
        row.addStretch(1)
        layout.addLayout(row)

        self.path_label = QtWidgets.QLabel()
        self.path_label.setWordWrap(True)
        self.path_label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        layout.addWidget(self.path_label)

        self.view = QtWidgets.QTextBrowser()
        self.view.setPlaceholderText('No note in this journal')
        layout.addWidget(self.view, stretch=1)

    @property
    def path(self) -> Optional[Path]:
        """The journal file shown"""
        return self._path

    @property
    def notes(self) -> List[NoteInfo]:
        return list(self._notes)

    def is_today(self) -> bool:
        today = self._today_path()
        return self._path is not None and today is not None and self._same_file(self._path, today)

    @staticmethod
    def _same_file(first: Path, second: Path) -> bool:
        try:
            return first.resolve() == second.resolve()
        except OSError:
            return first == second

    @staticmethod
    def _today_path() -> Optional[Path]:
        """The journal of the day, None if its folder cannot be made (the widget still reads the other journals)"""
        try:
            return NotesFile.file_path()
        except Exception as e:
            logger.warning(f'The journal of the day cannot be located: {e}')
            return None

    # what is shown
    def show_today(self, *args):
        """Show the journal of the day"""
        today = self._today_path()
        if today is None:
            self._following_today = False
            self._notes = []
            self.path_label.setText('The journal of the day cannot be located (see the log)')
            self.view.clear()
            return
        self.open_file(today)

    def open_file(self, path):
        """Show the notes of a journal file"""
        self._path = Path(path)
        self._following_today = self.is_today()
        self.reload()
        self.path_changed.emit(self._path)

    def reload(self, *args):
        """Read the file again"""
        if self._path is None:
            return
        try:
            self._notes = NotesFile.read(self._path)
            problem = '' if self._path.is_file() else ' (no such file)'
        except Exception as e:  # unreadable folder, permission...
            logger.exception(f'The journal {self._path} could not be read: {e}')
            self._notes = []
            problem = f' (could not be read: {e})'
        suffix = ' (today)' if self.is_today() else ''
        self.path_label.setText(f'{self._path}{suffix}{problem}')
        self.view.setMarkdown('\n\n---\n\n'.join(NotesWidget.note_markdown(note) for note in self._notes))
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def open_dialog(self):
        folder = self._path.parent if self._path is not None and self._path.parent.is_dir() \
            else Path(config('data', 'data_saving', 'h5file', 'save_path'))
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'Open a journal', str(folder),
                                                        'Journals (*.jsonl);;All files (*)')
        if path:
            self.open_file(path)

    def _on_session_notes(self, *args):
        """The journal of the day has just got a note of the session"""
        if not self._following_today:
            return
        today = self._today_path()
        if today is not None and not self._same_file(self._path, today):  # the day changed
            self._path = today
            self.path_changed.emit(self._path)
        self.reload()

    def disconnect_manager(self):
        """Stop following the manager, to be called when the widget is not used anymore"""
        if self.manager is not None:
            try:
                self.manager.journal_written.disconnect(self._on_session_notes)
            except (TypeError, RuntimeError):
                pass
            self.manager = None
