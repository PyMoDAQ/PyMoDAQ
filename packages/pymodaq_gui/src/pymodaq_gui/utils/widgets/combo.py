from qtpy import QtWidgets, QtCore

class ComboBox(QtWidgets.QComboBox):

    items_changed = QtCore.Signal(list)
    enabled_changed = QtCore.Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)

    def get_items(self) -> list[str]:
        return [self.itemText(index) for index in range(self.count())]

    def set_items(self, items: list[str]):
        """Replace the items; the current one stays selected if it is still among them"""
        current = self.currentText()
        self.clear()
        self.addItems(items)
        if current in items:
            self.setCurrentText(current)
        self.items_changed.emit(items)

    items = QtCore.Property(list, get_items, set_items, notify=items_changed)

    def setEnabled(self, enabled: bool):
        super().setEnabled(enabled)
        self.enabled_changed.emit(enabled)