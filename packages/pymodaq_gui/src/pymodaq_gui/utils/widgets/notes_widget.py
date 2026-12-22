# -*- coding: utf-8 -*-
"""Widget to take notes during an experiment and send them to the h5 files and to the journal"""

import logging
from typing import List, Tuple

from qtpy import QtCore, QtGui, QtWidgets

from pymodaq_data.h5modules.note_events import NoteInfo
from pymodaq_gui.utils.status_palette import Status, StatusPalette
from pymodaq_gui.utils.widgets.multistate_led import MultistateLED

logger = logging.getLogger(__name__)

NO_TAG = ''
ADD_TAG = '+'


class NotesWidget(QtWidgets.QWidget):
    """Text box, tag, "Log note" button, status line and history of the notes of the session

    The widget only shows the state of a :class:`~pymodaq_gui.utils.notes_manager.NotesManager` (the history of all
    the notes, the tags, the open files and the savings) and sends it what is typed, so several widgets can be
    open at the same time and always agree. Only the text being typed and the chosen tag belong to the widget (the
    manager keeps them when a widget is closed, see :meth:`draft`).
    """
    note_logged = QtCore.Signal(object)  # NoteInfo

    def __init__(self, parent=None, manager=None):
        super().__init__(parent)
        if manager is None:
            from pymodaq_gui.utils.notes_manager import NotesManager
            manager = NotesManager()
        self.manager = manager
        self._setup_ui()
        self._connections = [
            (manager.notes_changed, self._refresh_history),
            (manager.tags_changed, self._fill_tags),
            (manager.status_changed, self._update_status),
            (manager.message_changed, self._update_status),
            (manager.journal_changed, self._update_journal_led),
            (manager.author_changed, self._show_author),
        ]
        for signal, slot in self._connections:
            signal.connect(slot)
        self._fill_tags()
        self._show_author()
        self._refresh_history()
        self._update_status()

    def disconnect_manager(self):
        """Stop following the manager, to be called when the widget is not used anymore"""
        for signal, slot in self._connections:
            try:
                signal.disconnect(slot)
            except (TypeError, RuntimeError):
                pass
        self._connections = []

    def _setup_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        self.history = QtWidgets.QTextBrowser()
        self.history.setPlaceholderText('The notes of this session')
        layout.addWidget(self.history, stretch=2)

        self.text_edit = QtWidgets.QPlainTextEdit()
        self.text_edit.setPlaceholderText('Write a note (Ctrl+Enter to log it)')
        layout.addWidget(self.text_edit, stretch=1)

        author_row = QtWidgets.QHBoxLayout()
        author_row.addWidget(QtWidgets.QLabel('Author:'))
        self.author_edit = QtWidgets.QLineEdit()
        self.author_edit.setPlaceholderText('Who writes? (the user name of the preferences is the default)')
        self.author_edit.setToolTip('Author of the notes. Change it if somebody else than the user of the computer '
                                    'is taking the notes: this lasts until the application is closed')
        self.author_edit.editingFinished.connect(self._author_edited)
        author_row.addWidget(self.author_edit, stretch=1)
        layout.addLayout(author_row)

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

        status_row = QtWidgets.QHBoxLayout()
        self.journal_led = MultistateLED(states=StatusPalette.subset(Status.IDLE, Status.CRITICAL), size=12)
        status_row.addWidget(self.journal_led)
        self.status_label = QtWidgets.QLabel()
        self.status_label.setWordWrap(True)
        status_row.addWidget(self.status_label, 1)
        layout.addLayout(status_row)
        self._update_journal_led()

        for key in ('Ctrl+Return', 'Ctrl+Enter'):
            shortcut = QtGui.QShortcut(QtGui.QKeySequence(key), self.text_edit)
            shortcut.activated.connect(self.log_note)

    # draft
    def draft(self) -> Tuple[str, str]:
        """The text being typed and the tag chosen"""
        return self.text_edit.toPlainText(), self.tag_combo.currentData() or NO_TAG

    def set_draft(self, text: str, tag: str = NO_TAG):
        self.text_edit.setPlainText(text)
        self.tag_combo.setCurrentIndex(max(self.tag_combo.findData(tag), 0))

    # tags
    @staticmethod
    def stored_tags() -> List[str]:
        from pymodaq_gui.utils.notes_manager import NotesManager
        return NotesManager.stored_tags()

    def tags(self) -> List[str]:
        return [self.tag_combo.itemText(ind) for ind in range(1, self.tag_combo.count())]

    def _fill_tags(self, current: str = None):
        if current is None:
            current = self.tag_combo.currentData() or NO_TAG
        self.tag_combo.blockSignals(True)
        self.tag_combo.clear()
        self.tag_combo.addItem('(no tag)', NO_TAG)
        for tag in self.manager.stored_tags():
            self.tag_combo.addItem(tag, tag)
        self.tag_combo.setCurrentIndex(max(self.tag_combo.findData(current), 0))
        self.tag_combo.blockSignals(False)

    def add_tag(self, tag: str):
        tag = self.manager.add_tag(tag)
        self._fill_tags(tag)

    def remove_tag(self, tag: str):
        self.manager.remove_tag(tag)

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

    # author
    def _show_author(self, *args):
        if self.author_edit.text() != self.manager.author:
            self.author_edit.setText(self.manager.author)
        self._update_log_button()

    def _author_edited(self):
        self.manager.author = self.author_edit.text()
        self._update_log_button()

    def _update_log_button(self):
        """A note needs an author: until one is given (the preferences still hold the default name) nothing is logged"""
        has_author = bool(self.manager.author)
        self.log_button.setEnabled(has_author)
        self.log_button.setToolTip('' if has_author else 'Write your name in the Author field first')

    # status
    def _update_journal_led(self, *args):
        """Green while the daily journal takes the notes, red with the error as tooltip if it does not"""
        error = self.manager.journal_error
        self.journal_led.set_state(Status.CRITICAL if error else Status.IDLE)
        self.journal_led.setToolTip(f'The note could not be written in the daily journal: {error}' if error
                                    else 'The notes are written in the daily journal')

    def _update_status(self, *args):
        message = self.manager.message
        if message:
            self.status_label.setStyleSheet('color: red')
            self.status_label.setText(message)
            self.status_label.setToolTip(self.manager.status_tooltip())
        else:
            self.status_label.setStyleSheet('')
            self.status_label.setText(self.manager.status_text())
            self.status_label.setToolTip(self.manager.status_tooltip())

    # notes
    def log_note(self):
        text, tag = self.draft()
        self._author_edited()  # the name being typed counts even if the field was not left
        if not text.strip() or not self.manager.author:
            return
        try:
            note = self.manager.log_note(text, tag)
        except Exception as e:
            logger.exception(f'Could not log the note: {e}')
            return
        self.text_edit.clear()
        self.tag_combo.setCurrentIndex(0)
        self.note_logged.emit(note)

    @staticmethod
    def note_markdown(note: NoteInfo) -> str:
        tag = f' `{note.tag}`' if note.tag else ''
        author = f' {note.author}' if note.author else ''
        groups = f'\n\n*{", ".join(note.groups)}*' if note.groups else ''
        return f'**{note.time}**{author}{tag}\n\n{note.text}{groups}'

    def _refresh_history(self):
        self.history.setMarkdown('\n\n---\n\n'.join(self.note_markdown(n) for n in self.manager.notes))
        bar = self.history.verticalScrollBar()
        bar.setValue(bar.maximum())

    def closeEvent(self, event):
        self.disconnect_manager()
        super().closeEvent(event)
