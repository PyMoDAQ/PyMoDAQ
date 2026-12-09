from typing import Optional

from qtpy import QtWidgets

from pymodaq.utils.managers.state.concepts import StateConcept


class FreeTextConceptDialog(QtWidgets.QDialog):
    """ Ask for the free text describing what a state is about: a short label, shown in the lists, and an optional
    longer description, shown in a tooltip (as a concept of a vocabulary has a label and an IRI)"""

    def __init__(self, parent: QtWidgets.QWidget = None):
        super().__init__(parent)
        self.setWindowTitle('Concept of the state')

        self.label_edit = QtWidgets.QLineEdit()
        self.label_edit.setPlaceholderText('Short label, shown in the list')
        self.description_edit = QtWidgets.QPlainTextEdit()
        self.description_edit.setPlaceholderText('Description, shown in a tooltip (optional)')
        self.description_edit.setTabChangesFocus(True)

        form = QtWidgets.QFormLayout()
        form.addRow('Label:', self.label_edit)
        form.addRow('Description:', self.description_edit)

        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok |
                                                  QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.buttons)

        self.label_edit.textChanged.connect(self._update_ok)
        self._update_ok()
        self.setMinimumWidth(360)

    def _update_ok(self):
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setEnabled(
            bool(self.label_edit.text().strip()))

    def concept(self) -> Optional[StateConcept]:
        """ The concept typed, None if there is no label"""
        label = ' '.join(self.label_edit.text().split())
        if not label:
            return None
        return StateConcept.text(label, self.description_edit.toPlainText().strip())

    @classmethod
    def ask(cls, parent: QtWidgets.QWidget = None) -> Optional[StateConcept]:
        """ Show the dialog, the concept typed or None if cancelled"""
        dialog = cls(parent)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            return dialog.concept()
        return None
