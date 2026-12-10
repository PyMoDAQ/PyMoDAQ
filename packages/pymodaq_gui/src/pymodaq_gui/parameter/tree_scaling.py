"""Sizes of the entries of a ParameterTree

The size of an entry is the font size of the tree times the ``scale`` option of its parameter. Fonts, icons, line heights
and the fixed sizes of the widgets all follow.

An entry whose factor is 1 is left untouched. The sizes of the others are computed from the ones they had before being
scaled, so going back to a factor of 1 gives back the original sizes.

This module only relies on Qt and pyqtgraph, nothing of PyMoDAQ.
"""
from __future__ import annotations

import math
import warnings
import weakref
from typing import Any

from pyqtgraph import SpinBox
from qtpy import QtCore, QtGui, QtWidgets

SCALE_OPTION = 'scale'
NO_MAXIMUM = 16777215  # QWIDGETSIZE_MAX, not exposed by the Qt bindings
SCROLL_BAR_CONTAINERS = ('qt_scrollarea_hcontainer', 'qt_scrollarea_vcontainer')  # Qt sets their sizes
_PROPERTY = '_tree_scaling'


def _scaled(value: int, factor: float) -> int:
    return max(1, round(value * factor))


def _scaled_size(size: QtCore.QSize, factor: float) -> QtCore.QSize:
    """*size* times *factor*, the dimensions left to Qt (negative or null) and the absence of maximum being kept"""
    return QtCore.QSize(*[_scaled(value, factor) if 0 < value < NO_MAXIMUM else value
                          for value in (size.width(), size.height())])


def _scaled_font(font: QtGui.QFont, factor: float) -> QtGui.QFont:
    font = QtGui.QFont(font)
    if font.pointSizeF() > 0:
        font.setPointSizeF(font.pointSizeF() * factor)
    else:  # defined in pixels
        font.setPixelSize(_scaled(font.pixelSize(), factor))
    return font


class _Size:
    """An original size and the scaled one that replaced it"""

    def __init__(self) -> None:
        self.original: QtCore.QSize | None = None
        self.applied: QtCore.QSize | None = None

    def scale(self, current: QtCore.QSize, factor: float) -> QtCore.QSize:
        """The size to set. If *current* isn't the one set last, something else changed it: it is the new original"""
        if self.original is None or current != self.applied:
            self.original = QtCore.QSize(current)
        assert self.original is not None
        self.applied = _scaled_size(self.original, factor)
        return self.applied


class _WidgetScaling:
    """The original sizes of a widget, stored in one of its properties"""

    def __init__(self, widget: QtWidgets.QWidget) -> None:
        self.has_font = widget.testAttribute(QtCore.Qt.WidgetAttribute.WA_SetFont)
        self.font = QtGui.QFont(widget.font())
        self.minimum = _Size()
        self.maximum = _Size()
        self.icon = _Size()


def scale_widget(widget: QtWidgets.QWidget, factor: float, is_root: bool = True) -> None:
    """Scale the font, the icon and the minimum and maximum sizes of a widget and of its children

    The children inherit the font of the widget, except the ones having their own, scaled too.
    """
    # the methods of QObject: pyqtgraph's SpinBox has its own setProperty
    scaling: _WidgetScaling | None = QtCore.QObject.property(widget, _PROPERTY)
    if scaling is None and factor != 1:
        scaling = _WidgetScaling(widget)
        QtCore.QObject.setProperty(widget, _PROPERTY, scaling)
    if scaling is not None:
        if is_root or scaling.has_font:
            if factor == 1 and not scaling.has_font:
                widget.setFont(QtGui.QFont())  # inherited again
            else:
                widget.setFont(_scaled_font(scaling.font, factor))
        if not isinstance(widget, SpinBox):  # it sets its maximum height from its font
            minimum = scaling.minimum.scale(widget.minimumSize(), factor)
            maximum = scaling.maximum.scale(widget.maximumSize(), factor)
            widget.setMinimumSize(0, 0)  # or Qt would adjust one limit to the other, not changed yet
            widget.setMaximumSize(maximum)
            widget.setMinimumSize(minimum)
        if isinstance(widget, QtWidgets.QAbstractButton):
            widget.setIconSize(scaling.icon.scale(widget.iconSize(), factor))
    for child in widget.children():
        if (isinstance(child, QtWidgets.QWidget) and not child.isWindow()  # menus and popups are windows
                and child.objectName() not in SCROLL_BAR_CONTAINERS):
            scale_widget(child, factor, is_root=False)


class _ItemScaling:
    """The original sizes of an item of the tree"""

    def __init__(self, item: QtWidgets.QTreeWidgetItem) -> None:
        self.factor = 1.
        self.fonts = [item.data(column, QtCore.Qt.ItemDataRole.FontRole) for column in (0, 1)]  # None: the tree's
        self.hints = [_Size(), _Size()]


class TreeScaler(QtCore.QObject):
    """Sets the sizes of the entries of a ParameterTree, as they are added and as the options change

    Parameters
    ----------
    tree : pyqtgraph.parametertree.ParameterTree
        The tree, also the parent of this object.
    """

    def __init__(self, tree) -> None:
        super().__init__(tree)
        # no reference cycle: the tree would wait for the garbage collector to be deleted, PySide6 may then crash
        self._tree_ref = weakref.ref(tree)
        self._font_size: float | None = None
        self._params: list = []  # the parameters given to the tree
        self._has_scaled = False  # then going back to 1 is also to be applied
        self._timer = QtCore.QTimer(self)  # the widgets of an item are set after it is inserted
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self.apply)

    @property
    def _tree(self):
        return self._tree_ref()

    @property
    def font_size(self) -> float | None:
        """The font size (pt) of the entries without ``scale`` option, None for the one of the tree"""
        return self._font_size

    def set_font_size(self, size: float | None) -> None:
        if size != self._font_size:
            self._font_size = size
            self.apply()

    def follow(self, param) -> None:
        """Follow the ``scale`` options of a parameter given to the tree and of its children"""
        param.sigTreeStateChanged.connect(self._on_tree_state_changed)
        self._params.append(param)

    def unfollow_all(self) -> None:
        for param in self._params:
            try:
                param.sigTreeStateChanged.disconnect(self._on_tree_state_changed)
            except (TypeError, RuntimeError):  # already disconnected or deleted
                pass
        self._params = []

    def apply_later(self) -> None:
        """Call :meth:`apply` once back in the event loop: to be called by the tree when items are inserted"""
        self._timer.start()

    def _on_tree_state_changed(self, _param, changes) -> None:
        if any(change == 'options' and SCALE_OPTION in data for _, change, data in changes):
            self.apply()

    def font_factor(self) -> float:
        """The factor between the font size asked and the one of the tree"""
        if self._font_size is None:
            return 1.
        return self._font_size / QtGui.QFontInfo(self._tree.font()).pointSizeF()

    @staticmethod
    def scale_of(item: QtWidgets.QTreeWidgetItem) -> float:
        """The ``scale`` option of an item; the items without parameter (an editor, an Add button) use their parent's"""
        param = getattr(item, 'param', None)
        if param is None:
            parent = item.parent()
            return 1. if parent is None else TreeScaler.scale_of(parent)
        scale: Any = param.opts.get(SCALE_OPTION)
        if scale is None:
            return 1.
        if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not 0 < scale < math.inf:
            warnings.warn(f'The scale option of {param.name()!r} should be a positive number, not {scale!r}: ignored')
            return 1.
        return float(scale)

    def apply(self) -> None:
        """Set the sizes of the items whose factor changed"""
        self._timer.stop()
        if self._has_scaled or self._font_size is not None or any(map(self._has_scale_option, self._params)):
            self._has_scaled = True
            self._apply(self.font_factor())

    def restore(self) -> None:
        """Give their original sizes back to all the items, until the next :meth:`apply`"""
        if self._has_scaled:
            self._apply(1., use_scale=False)

    @staticmethod
    def _has_scale_option(param) -> bool:
        return SCALE_OPTION in param.opts or any(map(TreeScaler._has_scale_option, param.children()))

    def _apply(self, font_factor: float, use_scale: bool = True) -> None:
        tree = self._tree
        scale_widget(tree.header(), font_factor)
        changed = False
        blocker = QtCore.QSignalBlocker(tree)  # itemChanged is for the renaming of the parameters
        try:
            for item in tree.listAllItems():
                changed |= self._scale_item(item, font_factor * (self.scale_of(item) if use_scale else 1.))
        finally:
            blocker.unblock()
        if changed:
            tree.scheduleDelayedItemsLayout()
            tree.resizeColumnToContents(0)
            tree.updateGeometry()

    def _scale_item(self, item: QtWidgets.QTreeWidgetItem, factor: float) -> bool:
        scaling: _ItemScaling | None = getattr(item, '_scaling', None)
        if factor == (1. if scaling is None else scaling.factor):
            return False
        if item.sizeHint(0) == QtCore.QSize(1, 1):  # the hidden root, see ParameterTree.addParameters
            return False
        if scaling is None:
            scaling = item._scaling = _ItemScaling(item)  # type: ignore[attr-defined]
        scaling.factor = factor

        for column, font in enumerate(scaling.fonts):
            item.setData(column, QtCore.Qt.ItemDataRole.FontRole,
                         font if factor == 1 else _scaled_font(self._tree.font() if font is None else font, factor))
            widget = self._tree.itemWidget(item, column)
            if widget is not None:
                scale_widget(widget, factor)
                wrapper = widget.parentWidget()
                if getattr(wrapper, 'realChild', None) is widget:  # see pyqtgraph's TreeWidget.setItemWidget
                    wrapper.setMinimumSize(widget.minimumSize())

        if hasattr(item, 'titleChanged'):
            item.titleChanged()  # computes the size of the first column from the font (or from the button)
        else:
            item.setSizeHint(0, scaling.hints[0].scale(item.sizeHint(0), factor))
        item.setSizeHint(1, scaling.hints[1].scale(item.sizeHint(1), factor))
        return True
