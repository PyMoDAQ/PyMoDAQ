"""ManagerBase.entry_applied tells when it changes, both ways"""
from unittest.mock import MagicMock

from pymodaq_gui.managers.manager_base import ManagerBase


def manager(applied=False):
    stand_in = MagicMock()
    stand_in._entry_applied = applied
    stand_in._executing_entry_name = None  # applied from the entry selected, not one executed meanwhile
    stand_in.entry = 'experiment'
    return stand_in


def set_applied(stand_in, value):
    ManagerBase.entry_applied.fset(stand_in, value)


def test_a_failed_execution_tells_it_is_no_longer_applied():
    stand_in = manager(applied=True)
    set_applied(stand_in, False)
    stand_in.entry_applied_changed.emit.assert_called_once_with(False)
    stand_in.applied_entry.emit.assert_not_called()


def test_applied_tells_both():
    stand_in = manager()
    set_applied(stand_in, True)
    stand_in.entry_applied_changed.emit.assert_called_once_with(True)
    stand_in.applied_entry.emit.assert_called_once_with('experiment')


def test_applied_again_tells_the_entry_only():
    stand_in = manager(applied=True)
    set_applied(stand_in, True)
    stand_in.entry_applied_changed.emit.assert_not_called()
    stand_in.applied_entry.emit.assert_called_once_with('experiment')
