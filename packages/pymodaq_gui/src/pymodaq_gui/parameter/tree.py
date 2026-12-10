"""The ParameterTree of PyMoDAQ"""
from pyqtgraph import SpinBox
from pyqtgraph.parametertree import ParameterTree as PyqtgraphParameterTree
from qtpy import QtCore, QtGui, QtWidgets

from pymodaq_utils.config import GlobalConfig

config = GlobalConfig()

NO_MAXIMUM = 16777215  # QWIDGETSIZE_MAX, not exposed by the Qt bindings


def scaled_size(size: QtCore.QSize, factor: float) -> QtCore.QSize:
    """*size* times *factor*, except the dimensions that are not set"""
    return QtCore.QSize(*[round(value * factor) if 0 < value < NO_MAXIMUM else value
                          for value in (size.width(), size.height())])


def point_size(font: QtGui.QFont) -> float:
    """The size asked for, that Qt may round when displaying, or an equivalent if it was given in pixels"""
    return font.pointSizeF() if font.pointSizeF() > 0 else QtGui.QFontInfo(font).pointSizeF()


def scaled_font(font: QtGui.QFont, factor: float) -> QtGui.QFont:
    font = QtGui.QFont(font)
    font.setPointSizeF(point_size(font) * factor)
    return font


def scale_widget(widget: QtWidgets.QWidget, factor: float, is_root: bool = True) -> None:
    """Scale the font, the icon and the fixed sizes of a widget and of its children"""
    for child in widget.children():  # before the font of the widget, that they inherit
        if isinstance(child, QtWidgets.QWidget) and not child.isWindow():
            scale_widget(child, factor, is_root=False)
    if is_root or widget.testAttribute(QtCore.Qt.WidgetAttribute.WA_SetFont):
        widget.setFont(scaled_font(widget.font(), factor))
    if not isinstance(widget, SpinBox):  # it sets its height from its font
        minimum, maximum = scaled_size(widget.minimumSize(), factor), scaled_size(widget.maximumSize(), factor)
        widget.setMaximumSize(maximum)
        widget.setMinimumSize(minimum)
    if isinstance(widget, QtWidgets.QAbstractButton):
        widget.setIconSize(scaled_size(widget.iconSize(), factor))


class ParameterTree(PyqtgraphParameterTree):
    """A pyqtgraph ParameterTree whose entries can have different sizes

    The size of an entry is the font size of the trees (``tree_font_size`` in the ``[style]`` section of the gui
    configuration, by default the one of the system) times the ``scale`` option of its parameter (by default 1). It is set
    once, when the entry is added to the tree.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.header().setVisible(True)
        self.header().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        #self.header().setMinimumSectionSize(150)

        font_size = config.get(('gui', 'style', 'tree_font_size'), 0)
        self._font_factor = font_size / point_size(self.font()) if font_size > 0 else 1
        if self._font_factor != 1:
            self.header().setFont(scaled_font(self.header().font(), self._font_factor))
        self._scaling_timer = QtCore.QTimer(self, singleShot=True, interval=0)
        self._scaling_timer.timeout.connect(self._scale_new_items)

    def rowsInserted(self, parent: QtCore.QModelIndex, start: int, end: int) -> None:
        super().rowsInserted(parent, start, end)
        self._scaling_timer.start()  # later: the widgets of the items are not set yet

    def _scale_new_items(self) -> None:
        with QtCore.QSignalBlocker(self):  # itemChanged would rename the parameters
            for item in self.listAllItems():
                if not getattr(item, 'is_scaled', False):
                    item.is_scaled = True
                    # an item without parameter (a large editor, an Add button) belongs to its parent's
                    param = item.param if hasattr(item, 'param') else item.parent().param
                    factor = self._font_factor * param.opts.get('scale', 1)
                    if factor != 1 and item.sizeHint(0) != QtCore.QSize(1, 1):  # (1, 1): the hidden root
                        self._scale_item(item, factor)

    def _scale_item(self, item: QtWidgets.QTreeWidgetItem, factor: float) -> None:
        for column in (0, 1):
            item.setFont(column, scaled_font(item.font(column), factor))
            widget = self.itemWidget(item, column)
            if widget is not None:
                scale_widget(widget, factor)
            item.setSizeHint(column, scaled_size(item.sizeHint(column), factor))
