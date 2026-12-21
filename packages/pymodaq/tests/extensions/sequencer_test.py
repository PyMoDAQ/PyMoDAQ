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


class TestSequenceElt:
    def test_sub_sequence_gives_back_control_to_the_parent_sequence(self, qtbot):
        """The element starting a sub sequence must be done when this sub sequence is finished, so that the parent
        sequence goes on (the transition was removed when the parent sequence was started)"""
        from unittest import mock
        import qt_themes
        from qtpy import QtWidgets
        from pymodaq_utils.config import GlobalConfig
        from pymodaq.extensions.sequencer.utilities.sequencer.sequence import Sequence
        from pymodaq.extensions.sequencer.utilities.elements.sequence import SequenceElt
        from pymodaq.extensions.sequencer.utilities.elements.wait import WaitElt

        config = GlobalConfig()
        qt_themes.set_theme(theme=config('gui', 'style', 'theme')[0], style=config('gui', 'style', 'style')[0])

        parent = QtWidgets.QWidget()
        qtbot.addWidget(parent)
        sub = Sequence('sub', parent, mock.MagicMock())
        main = Sequence('main', parent, mock.MagicMock())
        SequenceElt.register_sequence(sub)
        SequenceElt.register_sequence(main)
        try:
            wait_sub = WaitElt(1)
            wait_sub.wait_time = 10
            sub.root_elt.append_child(wait_sub)

            seq_elt = SequenceElt(2)
            main.root_elt.append_child(seq_elt)
            seq_elt.sequence = 'sub'
            wait_main = WaitElt(3)
            wait_main.wait_time = 10
            main.root_elt.append_child(wait_main)

            with qtbot.waitSignal(sub.sequence_finished, timeout=5000):
                with qtbot.waitSignal(main.sequence_finished, timeout=5000):
                    main.start_sequence()
        finally:
            SequenceElt.unregister_sequence(sub)
            SequenceElt.unregister_sequence(main)


class TestSequenceWorker:
    def test_the_end_of_a_sequence_stops_the_run_once_whatever_the_runs_before(self, qtbot, monkeypatch):
        """Each run connected the end of the main sequence to the worker's stop again, never disconnecting it:
        the Nth run was stopped N times"""
        from unittest.mock import MagicMock, Mock
        from qtpy import QtCore
        from pymodaq.extensions.sequencer.sequencer import SequenceWorker

        class MainSequence(QtCore.QObject):
            sequence_finished = QtCore.Signal()

        class App(QtCore.QObject):
            def __init__(self):
                super().__init__()
                self.main_sequence = MainSequence()
                self.main_sequence.get_action = Mock()
                self.main_sequence.recursive_disconnect_elts = Mock()
                self.sequences = [self.main_sequence]
                self.module_and_data_saver = Mock()
                self.is_action_checked = Mock(return_value=False)
                self.enable_workflow_actions = Mock()
                self.update_status = Mock()
                self.status_manager = Mock()
                self.settings = MagicMock()  # read by the base stop (the saver's pending tasks)

        app = App()
        app.main_sequence.set_log_callback = Mock()
        worker = SequenceWorker(app)
        stops = []
        cleanup = SequenceWorker._stop

        def counted_stop(self, msg=None):
            stops.append(msg)
            cleanup(self, msg)
        monkeypatch.setattr(SequenceWorker, '_stop', counted_stop)  # the real base stop calls it

        for _ in range(3):
            worker._start()
            app.main_sequence.sequence_finished.emit()

        assert len(stops) == 3  # once per run, not 1 + 2 + 3
