# -*- coding: utf-8 -*-
"""Widget to take notes during an experiment and send them to the h5 files and to the journal"""

import logging
from typing import List

from qtpy import QtCore, QtGui, QtWidgets

from pymodaq_utils.config import GlobalConfig as Config
from pymodaq_data.h5modules.note_events import NoteEvents, NoteInfo
from pymodaq_data.h5modules.saving_events import SavingEvents, SavingInfo

logger = logging.getLogger(__name__)
config = Config()

NO_TAG = ''
ADD_TAG = '+'


class NotesWidget(QtWidgets.QWidget):
    """Text box, tag, "Log note" button and history of the notes of the session

    A note is sent with :meth:`NoteEvents.notify_note`: the apps write it in their h5 file (if one is open),
    and the journal listeners get it. The widget follows the savings that are running (through
    :class:`SavingEvents`) to tell which ones the next note belongs to.
    """
    listener_name = 'NotesWidget'
    note_logged = QtCore.Signal(object)  # NoteInfo
    _saving_changed = QtCore.Signal()  # savings events may come from a thread

    def __init__(self, parent=None):
        super().__init__(parent)
        self._savings: List[SavingInfo] = []
        self._notes: List[NoteInfo] = []
        self._setup_ui()
        self._saving_changed.connect(self._update_status)
        SavingEvents.register(f'{self.listener_name}-{id(self)}', self._on_saving_started, self._on_saving_ended)
        self._update_status()

    def _setup_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        self.history = QtWidgets.QTextBrowser()
        self.history.setPlaceholderText('The notes of this session')
        layout.addWidget(self.history, stretch=2)

        self.text_edit = QtWidgets.QPlainTextEdit()
        self.text_edit.setPlaceholderText('Write a note (Ctrl+Enter to log it)')
        layout.addWidget(self.text_edit, stretch=1)

        row = QtWidgets.QHBoxLayout()
        self.tag_combo = QtWidgets.QComboBox()
        self.tag_combo.setToolTip('Tag of the note. Right click to remove a tag')
        self.tag_combo.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.tag_combo.customContextMenuRequested.connect(self._tag_menu)
        row.addWidget(self.tag_combo, stretch=1)
        self.add_tag_button = QtWidgets.QToolButton()
        self.add_tag_button.setText('+')
        self.add_tag_button.setToolTip('Add a tag')
        self.add_tag_button.clicked.connect(self.add_tag_dialog)
        row.addWidget(self.add_tag_button)
        self.log_button = QtWidgets.QPushButton('Log note')
        self.log_button.clicked.connect(self.log_note)
        row.addWidget(self.log_button)
        layout.addLayout(row)

        self.status_label = QtWidgets.QLabel()
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        for key in ('Ctrl+Return', 'Ctrl+Enter'):
            shortcut = QtGui.QShortcut(QtGui.QKeySequence(key), self.text_edit)
            shortcut.activated.connect(self.log_note)
        self._fill_tags()

    # tags
    @staticmethod
    def stored_tags() -> List[str]:
        try:
            return [str(tag) for tag in config('gui', 'notes', 'tags')]
        except Exception:
            return []

    @staticmethod
    def _store_tags(tags: List[str]):
        try:
            config['gui', 'notes', 'tags'] = tags
        except Exception as e:  # a config problem must not prevent taking notes
            logger.warning(f'Could not store the tags: {e}')

    def tags(self) -> List[str]:
        return [self.tag_combo.itemText(ind) for ind in range(1, self.tag_combo.count())]

    def _fill_tags(self, current: str = NO_TAG):
        self.tag_combo.clear()
        self.tag_combo.addItem('(no tag)', NO_TAG)
        for tag in self.stored_tags():
            self.tag_combo.addItem(tag, tag)
        ind = self.tag_combo.findData(current)
        self.tag_combo.setCurrentIndex(max(ind, 0))

    def add_tag(self, tag: str):
        tag = tag.strip()
        if tag and tag not in self.stored_tags():
            self._store_tags(self.stored_tags() + [tag])
        self._fill_tags(tag)

    def remove_tag(self, tag: str):
        self._store_tags([t for t in self.stored_tags() if t != tag])
        self._fill_tags()

    def add_tag_dialog(self):
        tag, ok = QtWidgets.QInputDialog.getText(self, 'New tag', 'Tag:')
        if ok:
            self.add_tag(tag)

    def _tag_menu(self, pos):
        tag = self.tag_combo.currentData()
        if not tag:
            return
        menu = QtWidgets.QMenu(self)
        action = menu.addAction(f'Remove the tag "{tag}"')
        if menu.exec(self.tag_combo.mapToGlobal(pos)) is action:
            self.remove_tag(tag)

    # savings
    def _on_saving_started(self, info: SavingInfo):
        self._savings = [s for s in self._savings if s.saving_id != info.saving_id] + [info]
        self._saving_changed.emit()

    def _on_saving_ended(self, info: SavingInfo):
        self._savings = [s for s in self._savings if s.saving_id != info.saving_id]
        self._saving_changed.emit()

    def current_groups(self) -> List[str]:
        return [s.group_path for s in self._savings]

    def _update_status(self):
        if self._savings:
            names = ', '.join(f'{s.extension} ({s.group_path})' for s in self._savings)
            self.status_label.setText(f'The next note is linked to: {names}')
        else:
            self.status_label.setText('No saving is running, the next note is linked to no run.')

    # notes
    def log_note(self):
        text = self.text_edit.toPlainText()
        if not text.strip():
            return
        note = NoteInfo(text=text, tag=self.tag_combo.currentData() or '', groups=tuple(self.current_groups()))
        try:
            NoteEvents.notify_note(note)
        except Exception as e:
            logger.exception(f'Could not log the note: {e}')
        self._notes.append(note)
        self._refresh_history()
        self.text_edit.clear()
        self.tag_combo.setCurrentIndex(0)
        self.note_logged.emit(note)

    @staticmethod
    def note_markdown(note: NoteInfo) -> str:
        tag = f' `{note.tag}`' if note.tag else ''
        groups = f'\n\n*{", ".join(note.groups)}*' if note.groups else ''
        return f'**{note.time}**{tag}\n\n{note.text}{groups}'

    def _refresh_history(self):
        self.history.setMarkdown('\n\n---\n\n'.join(self.note_markdown(n) for n in self._notes))
        bar = self.history.verticalScrollBar()
        bar.setValue(bar.maximum())

    def closeEvent(self, event):
        self.unregister()
        super().closeEvent(event)

    def unregister(self):
        SavingEvents.unregister(f'{self.listener_name}-{id(self)}')
