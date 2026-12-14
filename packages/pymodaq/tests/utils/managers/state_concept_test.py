import pytest
from pathlib import Path
from unittest.mock import MagicMock

from qtpy import QtWidgets
from serializall import SerializableFactory

from pymodaq_utils.config import GlobalConfig
from pymodaq.utils.managers.state.concepts import (
    StateConcept, ConceptKind, ConceptProviders, concept_providers)
from pymodaq.utils.managers.state.state_runner import (
    parse_state_data, serialize_state_header, read_state_content, read_state_file)
from pymodaq.utils.managers.state.state_manager import StateManager
from pymodaq.utils.managers.state.concept_dialog import FreeTextConceptDialog

import qt_themes
from qtpy import QtCore
from pymodaq_gui.parameter import Parameter
from pymodaq_gui.parameter.utils import ParameterWithPath
from pymodaq_gui.managers.settings.subentries import SubEntry
from pymodaq.utils.managers.state.subentries import StateSubEntryHandlerTypes

config = GlobalConfig()


@pytest.fixture
def init_qt(qtbot):
    qt_themes.set_theme(theme=config('gui', 'style', 'theme')[0], style=config('gui', 'style', 'style')[0])
    return qtbot


@pytest.fixture
def ini_state_manager(init_qt):
    qtbot = init_qt
    external_ui = QtWidgets.QMainWindow()
    state_manager = StateManager()
    state_manager.settings = Path(__file__).parent.joinpath('settings.xml')
    state_manager.update_entry()
    qtbot.addWidget(state_manager.mainwindow)
    state_manager.mainwindow.show()
    qtbot.addWidget(external_ui)
    yield state_manager, qtbot
    state_manager.quit_fun()
    for window in (state_manager.mainwindow, external_ui):
        window.close()
        window.deleteLater()
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    qtbot.wait(10)


def wait_entry(seconds=0.01) -> SubEntry:
    return SubEntry(StateSubEntryHandlerTypes.WAIT, 'NONE',
                    ParameterWithPath(Parameter.create(title='Waiting Time', name='WaitingTime', type='float',
                                                       value=seconds)))


def write_state(folder: Path, name: str, subentries, parallel=False, blocking=True, concept=None) -> Path:
    path = folder / f'{name}.state'
    with open(path, 'wb') as file:
        file.write(serialize_state_header(parallel, blocking, concept))
        for entry in subentries:
            file.write(ser_factory.get_apply_serializer(entry))
    return path

ser_factory = SerializableFactory()
REFERENCE = StateConcept.term('http://example.org/spectro#ReferenceMeasurement', 'Reference measurement')


class TestFreeTextConceptDialog:

    def test_label_is_required(self, qtbot):
        dialog = FreeTextConceptDialog()
        qtbot.addWidget(dialog)
        ok = dialog.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        assert not ok.isEnabled() and dialog.concept() is None
        dialog.label_edit.setText('   ')
        assert not ok.isEnabled() and dialog.concept() is None
        dialog.label_edit.setText('beam open')
        assert ok.isEnabled()

    def test_label_and_description(self, qtbot):
        dialog = FreeTextConceptDialog()
        qtbot.addWidget(dialog)
        dialog.label_edit.setText('  beam   open ')
        dialog.description_edit.setPlainText('\nThe shutter is open.\nThe beam goes through the cell.\n')
        assert dialog.concept() == StateConcept.text('beam open', 'The shutter is open.\nThe beam goes through the cell.')

    def test_description_is_optional(self, qtbot):
        dialog = FreeTextConceptDialog()
        qtbot.addWidget(dialog)
        dialog.label_edit.setText('beam open')
        assert dialog.concept() == StateConcept.text('beam open')


class TestStateConcept:

    def test_display(self):
        assert REFERENCE.display == 'Reference measurement'
        assert StateConcept.term('http://x#a').display == 'http://x#a'  # no label
        assert StateConcept.text('beam open').display == 'beam open'

    def test_free_text_description_is_the_tooltip(self):
        assert StateConcept.text('beam open', 'The shutter is open').tooltip == 'The shutter is open'
        assert StateConcept.text('beam open').tooltip == 'beam open'
        assert REFERENCE.tooltip == 'Reference measurement\nhttp://example.org/spectro#ReferenceMeasurement'
        assert StateConcept.term('http://x#a').tooltip == 'http://x#a'

    def test_list_roundtrip(self):
        for concept in (REFERENCE, StateConcept.text('beam open'), StateConcept.text('beam open', 'shutter open')):
            assert StateConcept.from_list(concept.to_list()) == concept

    @pytest.mark.parametrize('data', [[], ['unknown', 'a', 'b'], 'text', None, [1]])
    def test_unreadable_list_is_no_concept(self, data):
        assert StateConcept.from_list(data) is None


class TestProviders:

    def test_concepts_of_all_providers_without_doubles(self):
        providers = ConceptProviders()
        providers.register('a', lambda: [REFERENCE, StateConcept.text('x')])
        providers.register('b', lambda: [REFERENCE])
        assert providers.concepts() == [REFERENCE, StateConcept.text('x')]

    def test_failing_provider_is_ignored(self):
        providers = ConceptProviders()

        def failing():
            raise RuntimeError('no vocabulary')

        providers.register('failing', failing)
        providers.register('ok', lambda: [REFERENCE])
        assert providers.concepts() == [REFERENCE]

    def test_unregister(self):
        providers = ConceptProviders()
        providers.register('a', lambda: [REFERENCE])
        providers.unregister('a')
        providers.unregister('a')  # not an error
        assert providers.concepts() == [] and providers.names == []


class TestStateFileHeader:

    @pytest.mark.parametrize('parallel, blocking', [(False, True), (True, True), (True, False)])
    @pytest.mark.parametrize('concept', [None, REFERENCE, StateConcept.text('beam open')])
    def test_roundtrip(self, tmp_path, parallel, blocking, concept):
        path = tmp_path / 'a.state'
        path.write_bytes(serialize_state_header(parallel, blocking, concept) +
                         ser_factory.get_apply_serializer(wait_entry()))
        content = read_state_content(path)
        assert (content.parallel, content.blocking, content.concept) == (parallel, blocking, concept)
        assert len(content.subentries) == 1

    def test_file_without_concept_is_unchanged(self):
        """ A state without concept is written as before, files of older versions can read it"""
        assert (serialize_state_header(True, False) ==
                ser_factory.get_apply_serializer(True) + ser_factory.get_apply_serializer(False))

    def test_older_files(self):
        wait = wait_entry()
        content = parse_state_data([True, wait])  # no blocking option
        assert content.parallel and content.blocking and content.concept is None and content.subentries == [wait]
        assert parse_state_data([]).subentries == []

    def test_sequential_always_blocks(self):
        assert parse_state_data([False, False]).blocking

    def test_included_state_is_read_without_its_concept(self, tmp_path):
        path = tmp_path / 'a.state'
        path.write_bytes(serialize_state_header(False, True, REFERENCE) +
                         ser_factory.get_apply_serializer(wait_entry()))
        parallel, blocking, subentries = read_state_file(path)
        assert len(subentries) == 1


class TestStateManagerConcept:

    def combo(self, state_manager):
        return state_manager.concept_widget.combo

    def test_no_concept_by_default(self, ini_state_manager):
        state_manager, qtbot = ini_state_manager
        assert state_manager.concept is None
        assert self.combo(state_manager).currentText() == ''

    def test_concept_saved_and_loaded(self, ini_state_manager, tmp_path):
        state_manager, qtbot = ini_state_manager
        state_manager.set_concept(REFERENCE)
        path = tmp_path / 'reference.state'
        state_manager.save_entries(path)

        state_manager.set_concept(None)
        assert state_manager.concept is None
        state_manager.update_entry(path)
        assert state_manager.concept == REFERENCE
        assert self.combo(state_manager).currentText() == 'Reference measurement'

    def test_state_without_concept_loaded_after_one_with(self, ini_state_manager, tmp_path):
        state_manager, qtbot = ini_state_manager
        with_concept, without = tmp_path / 'with.state', tmp_path / 'without.state'
        state_manager.set_concept(REFERENCE)
        state_manager.save_entries(with_concept)
        state_manager.set_concept(None)
        state_manager.save_entries(without)
        state_manager.update_entry(with_concept)
        state_manager.update_entry(without)
        assert state_manager.concept is None

    def test_concept_picked_in_the_combo(self, ini_state_manager, monkeypatch):
        state_manager, qtbot = ini_state_manager
        monkeypatch.setattr(concept_providers, '_providers', {'test': lambda: [REFERENCE]})
        state_manager.refresh_concepts()
        combo = self.combo(state_manager)
        assert [combo.itemText(i) for i in range(combo.count())] == ['', 'Reference measurement']

        with qtbot.waitSignal(state_manager.concept_changed) as signal:
            combo.setCurrentIndex(1)
        assert signal.args == [REFERENCE] and state_manager.concept == REFERENCE
        with qtbot.waitSignal(state_manager.concept_changed):
            combo.setCurrentIndex(0)
        assert state_manager.concept is None

    def test_free_text_added_with_the_plus_button(self, ini_state_manager, monkeypatch):
        state_manager, qtbot = ini_state_manager
        state_manager.enable_actions(True)  # as the dashboard does
        typed = StateConcept.text('beam open', 'The shutter is open, the beam goes through the cell')
        monkeypatch.setattr(FreeTextConceptDialog, 'ask', classmethod(lambda cls, parent=None: typed))
        with qtbot.waitSignal(state_manager.concept_changed):
            state_manager.concept_widget.add_pb.click()
        assert state_manager.concept == typed
        combo = self.combo(state_manager)
        assert combo.currentText() == 'beam open'
        assert combo.itemData(combo.currentIndex(), QtCore.Qt.ItemDataRole.ToolTipRole) == typed.label
        assert typed.label in state_manager.message_label.text()

    def test_message_tells_the_concept_when_it_changes(self, ini_state_manager, monkeypatch):
        state_manager, qtbot = ini_state_manager
        monkeypatch.setattr(concept_providers, '_providers', {'test': lambda: [REFERENCE]})
        state_manager.refresh_concepts()
        self.combo(state_manager).setCurrentIndex(1)
        assert state_manager.message_label.isVisible()
        assert 'Reference measurement' in state_manager.message_label.text()
        self.combo(state_manager).setCurrentIndex(0)
        assert 'no concept' in state_manager.message_label.text()

    def test_layout_toolbar_then_concept_then_message_then_table(self, ini_state_manager):
        state_manager, qtbot = ini_state_manager
        layout = state_manager.vlayout_right
        assert layout.itemAt(0).widget() is state_manager.toolbar
        assert layout.itemAt(1).layout().itemAt(1).widget() is state_manager.concept_widget
        assert layout.itemAt(2).widget() is state_manager.message_label

    def test_long_free_text_is_shortened_in_the_list_but_complete_in_the_tooltip(self, ini_state_manager):
        state_manager, qtbot = ini_state_manager
        long_text = 'the beam is open and the cuvette holds the pure solvent, ready for the reference spectrum'
        state_manager.set_concept(StateConcept.text(long_text))
        combo = self.combo(state_manager)
        item = combo.currentText()
        assert len(item) <= 50 and item.endswith('\u2026')
        assert combo.itemData(combo.currentIndex(), QtCore.Qt.ItemDataRole.ToolTipRole) == long_text
        assert combo.itemData(combo.currentIndex()) == StateConcept.text(long_text)  # nothing is lost
        assert long_text in state_manager.message_label.text()  # the message line says everything

    def test_cancelled_free_text(self, ini_state_manager, monkeypatch):
        state_manager, qtbot = ini_state_manager
        state_manager.enable_actions(True)  # as the dashboard does
        monkeypatch.setattr(FreeTextConceptDialog, 'ask', classmethod(lambda cls, parent=None: None))
        state_manager.concept_widget.add_pb.click()
        assert state_manager.concept is None

    def test_free_texts_of_the_states_of_the_experiment_are_proposed(self, ini_state_manager, monkeypatch, tmp_path):
        state_manager, qtbot = ini_state_manager
        monkeypatch.setattr(concept_providers, '_providers', {})
        monkeypatch.setattr(state_manager, 'get_entry_folder', lambda **kwargs: tmp_path)
        path = tmp_path / 'other.state'
        path.write_bytes(serialize_state_header(False, True, StateConcept.text('solvent in')))
        (tmp_path / 'broken.state').write_bytes(b'not a state')
        assert state_manager.available_concepts() == [StateConcept.text('solvent in')]

    def test_message_line(self, ini_state_manager, monkeypatch):
        state_manager, qtbot = ini_state_manager
        popups = []
        monkeypatch.setattr(QtWidgets.QMessageBox, 'warning', staticmethod(lambda *args: popups.append(args[2])))
        state_manager.mainwindow.show()
        state_manager.show_message('A concept could be proposed')
        assert state_manager.message_label.isVisible() and not popups
        state_manager.show_message('Beam closed', warning=True)
        assert popups == ['Beam closed']
        state_manager.show_message('')
        assert not state_manager.message_label.isVisible()
