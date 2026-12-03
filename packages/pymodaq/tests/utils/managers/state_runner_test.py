import pytest
from pathlib import Path
from unittest.mock import MagicMock

from serializall import SerializableFactory

from pymodaq_gui.parameter import Parameter
from pymodaq_gui.parameter.utils import ParameterWithPath
from pymodaq_gui.managers.settings.subentries import SubEntry, SubEntryHandlerFactory

from pymodaq.utils.managers.state.subentries import StateSubEntryHandlerTypes, StateEntryHandler
from pymodaq.utils.managers.state.state_runner import StateRunner, read_state_file

ser_factory = SerializableFactory()
factory = SubEntryHandlerFactory()


def wait_entry(seconds=0.01) -> SubEntry:
    return SubEntry(StateSubEntryHandlerTypes.WAIT, 'NONE',
                    ParameterWithPath(Parameter.create(title='Waiting Time', name='WaitingTime', type='float',
                                                       value=seconds)))


def state_entry(name: str) -> SubEntry:
    return SubEntry(StateSubEntryHandlerTypes.STATE, 'NONE',
                    ParameterWithPath(Parameter.create(title='State', name='State', type='str', value=name)))


def write_state(folder: Path, name: str, subentries: list[SubEntry], parallel=False, blocking=True) -> Path:
    path = folder / f'{name}.state'
    with open(path, 'wb') as file:
        file.write(ser_factory.get_apply_serializer(parallel))
        file.write(ser_factory.get_apply_serializer(blocking))
        for entry in subentries:
            file.write(ser_factory.get_apply_serializer(entry))
    return path


def run_state(qtbot, folder: Path, name: str, **kwargs) -> StateRunner:
    parallel, blocking, subentries = read_state_file(folder / f'{name}.state')
    runner = StateRunner(subentries, factory, MagicMock(), MagicMock(), dashboard=MagicMock(),
                         blocking=blocking, parallel=parallel, state_name=name, entry_folder=folder, **kwargs)
    with qtbot.waitSignal(runner.finished, timeout=3000):
        runner.start()
    return runner


class TestReadStateFile:

    @pytest.mark.parametrize('parallel, blocking', [(False, True), (True, True), (True, False)])
    def test_options(self, tmp_path, parallel, blocking):
        write_state(tmp_path, 'a', [wait_entry(), wait_entry()], parallel=parallel, blocking=blocking)
        read_parallel, read_blocking, subentries = read_state_file(tmp_path / 'a.state')
        assert (read_parallel, read_blocking) == (parallel, blocking)
        assert len(subentries) == 2

    def test_file_without_blocking_option(self, tmp_path):
        """ Files written before the blocking option was saved"""
        path = tmp_path / 'old.state'
        with open(path, 'wb') as file:
            file.write(ser_factory.get_apply_serializer(True))
            file.write(ser_factory.get_apply_serializer(wait_entry()))
        parallel, blocking, subentries = read_state_file(path)
        assert parallel and blocking and len(subentries) == 1


class TestStateEntry:

    def test_registered(self):
        assert StateSubEntryHandlerTypes.STATE in factory.entries
        assert factory.get_subentry_handler(StateSubEntryHandlerTypes.STATE) is StateEntryHandler

    def test_composite_state(self, qtbot, tmp_path):
        write_state(tmp_path, 'beam_open', [wait_entry(), wait_entry()])
        write_state(tmp_path, 'solvent', [wait_entry()], parallel=True)
        write_state(tmp_path, 'reference', [state_entry('beam_open'), state_entry('solvent'), wait_entry()])

        runner = run_state(qtbot, tmp_path, 'reference')
        assert runner.succeeded
        assert len(runner.handlers) == 3
        nested = runner.handlers[0]._runner
        assert nested.state_name == 'beam_open'
        assert nested.state_stack == ('reference', 'beam_open')
        assert not nested.parallel and runner.handlers[1]._runner.parallel  # the options of each file are used

    def test_nested_composites(self, qtbot, tmp_path):
        write_state(tmp_path, 'a', [wait_entry()])
        write_state(tmp_path, 'b', [state_entry('a')])
        write_state(tmp_path, 'c', [state_entry('b')])
        assert run_state(qtbot, tmp_path, 'c').succeeded

    def test_state_including_itself(self, qtbot, tmp_path):
        write_state(tmp_path, 'loop', [wait_entry(), state_entry('loop')])
        runner = run_state(qtbot, tmp_path, 'loop')
        assert list(runner.failures) == [1]
        assert 'includes itself' in runner.failures[1].args[0]

    def test_cycle_between_states(self, qtbot, tmp_path):
        write_state(tmp_path, 'a', [state_entry('b')])
        write_state(tmp_path, 'b', [state_entry('a')])
        runner = run_state(qtbot, tmp_path, 'a')
        assert not runner.succeeded  # b fails because of the failure of the inclusion of a, which cannot be run twice

    def test_missing_state(self, qtbot, tmp_path):
        write_state(tmp_path, 'a', [state_entry('nowhere'), wait_entry()])
        runner = run_state(qtbot, tmp_path, 'a')
        assert list(runner.failures) == [0]  # the other sub-entry is applied anyway

    def test_failure_of_an_included_state_is_a_failure(self, qtbot, tmp_path):
        write_state(tmp_path, 'inner', [state_entry('nowhere')])
        write_state(tmp_path, 'outer', [state_entry('inner'), wait_entry()])
        runner = run_state(qtbot, tmp_path, 'outer')
        assert list(runner.failures) == [0]

    def test_available_states_in_dialog(self, qtbot, tmp_path):
        for name in ('a', 'b', 'c'):
            write_state(tmp_path, name, [wait_entry()])
        handler = StateEntryHandler(MagicMock(), MagicMock(), entry_folder=tmp_path, state_stack=('b',))
        assert handler.available_states() == ['a', 'c']  # not the one being edited

        handler.show_dialog()
        entry = handler.get_subentry_from_dialog()
        assert entry.entry_type == StateSubEntryHandlerTypes.STATE
        assert entry.setting.value() == 'a'
        handler.dialog.close()
