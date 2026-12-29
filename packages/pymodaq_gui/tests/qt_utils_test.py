import gc
import weakref
from pathlib import Path

import qt_themes
import qtpy
import toml
from qtpy import QtCore, QtWidgets

from pymodaq_gui import qt_utils
from pymodaq_gui.managers.action_manager import ActionManager
from pymodaq_gui.qt_utils import mkQApp, STYLED_PROPERTY
from pymodaq_gui.utils.widgets.push import ToolButtonIcon


def test_mkqapp_styles_once(qtbot, monkeypatch):
    app = QtWidgets.QApplication.instance()  # created by pytest-qt, maybe already styled by another test
    app.setProperty(STYLED_PROPERTY, None)

    calls = []
    original = qt_utils.apply_styling_rules
    monkeypatch.setattr(qt_utils, 'apply_styling_rules', lambda a: (calls.append(a), original(a)))

    assert mkQApp('first') is app
    assert len(calls) == 1
    assert qt_themes.get_theme() is not None
    style = app.style()

    for _ in range(3):
        assert mkQApp('again') is app
    assert len(calls) == 1  # the theme is not applied again...
    assert app.style() is style  # ...and the application style is not replaced


def collect_cycles():
    """Free the reference cycles kept by PyQt. PySide6 has none for these objects, and a collection run here
    crashed the CI (Shiboken, "pure virtual method called"): deleted widgets are already freed with their last
    reference once the deferred deletions are sent"""
    if not qtpy.API_NAME.startswith('PySide'):
        gc.collect()


class TestToolbarStyle:
    """A toolbar, or a button following the toolbar style, keeps following the global style, and is freed once
    deleted (with an untyped signal, PyQt kept them alive for ever, with all they referred to)"""

    @staticmethod
    def _targets():
        by_hand = QtWidgets.QToolBar(), QtWidgets.QToolButton()
        for target in by_hand:
            qt_utils.follow_toolbar_style(target)
        return ActionManager().add_toolbar('tools', 'Tools'), ToolButtonIcon(follow_toolbar_style=True), *by_hand

    def test_the_template_gives_a_default_style(self):
        """It was under [style.icons], where nothing reads it"""
        template = toml.load(Path(qt_utils.__file__).parent.joinpath('resources', 'config_template.toml'))
        assert template['style']['toolbar_button_style'][0] == 'icon_only'
        assert 'toolbar_button_style' not in template['style']['icons']

    def test_the_global_style_reaches_them(self, qtbot):
        targets = self._targets()
        for target in targets:
            qtbot.addWidget(target)
        style = QtCore.Qt.ToolButtonStyle.ToolButtonTextUnderIcon
        qt_utils.toolbar_style_signaller.style_changed.emit(style)
        assert all(target.toolButtonStyle() == style for target in targets)

    def test_they_are_freed_once_deleted(self, qtbot):
        targets = self._targets()
        refs = [weakref.ref(target) for target in targets]
        for target in targets:
            target.deleteLater()
        del target, targets
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        collect_cycles()
        assert all(ref() is None for ref in refs)
        qt_utils.toolbar_style_signaller.style_changed.emit(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)  # no error

    def test_a_style_change_after_their_window_is_deleted_raises_nothing(self, qtbot):
        """A window closed for good (a viewer, an extension) took its toolbar with it: changing the style next
        raised 'wrapped C/C++ object of type QToolBar has been deleted' from the slot"""
        window = QtWidgets.QMainWindow()
        manager = ActionManager()
        manager.add_toolbar('tools', 'Tools', parent=window)
        ToolButtonIcon(follow_toolbar_style=True, parent=window)
        window.deleteLater()
        del window, manager
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        collect_cycles()
        qt_utils.toolbar_style_signaller.style_changed.emit(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
