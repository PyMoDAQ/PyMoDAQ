import pytest

from pymodaq.extensions.sequencer.utilities.element_factory import SeqEltFactory

seq_factory = SeqEltFactory()


class TestElements:

    def test_registered_elements(self, ):
        for elt in ('button', 'choice', 'grab', 'move', 'repeat', 'root', 'scanner', 'sequence', 'state', 'wait'):
            assert elt in seq_factory.elements




class TestGrabElt:
    def test_creation(self, qtbot):
        """Creating the element hides the actuator related parameters of the ModulesManager"""
        from pymodaq.extensions.sequencer.utilities.elements.grab import GrabElt
        from pymodaq.utils.managers.modules_manager import ModulesManagerParam

        elt = GrabElt(1)
        settings = elt.modules_manager.settings
        for name in (ModulesManagerParam.ACTUATORS, ModulesManagerParam.PROBE_ACTUATORS,
                     ModulesManagerParam.PROBE_ACTUATORS_RESULTS):
            assert not settings.child(name).opts['visible']
        assert settings.child(ModulesManagerParam.DETECTORS).opts['visible']


class TestScannerElt:
    def test_editor_keeps_scanner_alive_and_syncs_back(self, qtbot):
        """The editor scanner must not be garbage collected after the widget is created (its widgets would
        stop reacting) and the edits made in the editor must be copied back into the element on closing"""
        import gc
        import qt_themes
        from qtpy import QtWidgets
        from pymodaq_utils.config import GlobalConfig
        from pymodaq.extensions.sequencer.utilities.elements.scanner import ScannerElt
        from pymodaq.extensions.sequencer.utilities.sequencer.model_view import FrameClosing
        from pymodaq.utils.scanner.scanner import scanner_factory

        config = GlobalConfig()
        qt_themes.set_theme(theme=config('gui', 'style', 'theme')[0], style=config('gui', 'style', 'style')[0])

        elt = ScannerElt(1)
        container = FrameClosing()
        qtbot.addWidget(container)
        widget = elt.create_widget(container)
        QtWidgets.QVBoxLayout(container).addWidget(widget)

        gc.collect()
        assert elt._editor_scanner is not None  # was a dead weakref before

        editor = elt._editor_scanner
        new_type = [t for t in scanner_factory.scan_types() if t != editor.scan_type][0]
        editor.settings.child('scan_type').setValue(new_type)  # the editor must react to its widgets
        assert editor.scan_type == new_type
        assert editor.scan_sub_type in scanner_factory.scan_sub_types(new_type)
        edited_sub_type = editor.scan_sub_type

        container.show()
        container.deleteLater()  # the delegate deletes the popup when it closes
        container.hide()  # emits popup_hiding: must not make Qt delete the popup while in its hideEvent

        assert elt._editor_scanner is None
        qtbot.waitUntil(lambda: elt.scanner.scan_type == new_type)  # the copy back is deferred
        assert elt.scanner.scan_sub_type == edited_sub_type

    def test_move_done_saves_the_reached_step(self, qtbot):
        """The callback of a step must save the positions of that step, not of the next one (and must not
        fail on the last step)"""
        from unittest import mock
        import qt_themes
        from pymodaq_utils.config import GlobalConfig
        from pymodaq.extensions.sequencer.utilities.elements.scanner import ScannerElt

        class MoveMock:
            title = 'act_0'
            units = 'nm'

        config = GlobalConfig()
        qt_themes.set_theme(theme=config('gui', 'style', 'theme')[0], style=config('gui', 'style', 'style')[0])

        elt = ScannerElt(1)
        actuator = MoveMock()
        elt.scanner.actuators_all = [actuator]
        elt.scanner.actuators = [actuator]
        elt.scanner.set_scan()
        n_steps = elt.scanner.n_steps
        assert n_steps > 1

        callbacks = []
        modules_manager = mock.Mock()
        modules_manager.move_actuators_with_callback.side_effect = (
            lambda **kwargs: callbacks.append(kwargs['callback']))
        elt._dashboard = mock.Mock(modules_manager=modules_manager)
        elt._parent_sequence = mock.Mock()
        saved = []
        elt.save_data = lambda dte, done=True: saved.append(dte)

        for step in range(n_steps):
            elt._execute()
            callbacks[-1](None)  # the move of this step is done
            assert saved[-1].data[0].data[0] == elt.scanner.positions[step][0]
