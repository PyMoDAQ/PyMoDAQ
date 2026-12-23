"""The dock layout is saved on demand, in a file named after the experiment (no Dashboard is needed to test it)"""
from pathlib import Path

import pytest

import pymodaq.dashboard as dashboard_module
from pymodaq.dashboard import DashBoard


class Stub:
    """What the layout methods of the Dashboard use"""
    experiment_layout_file = DashBoard.experiment_layout_file
    save_experiment_layout_state = DashBoard.save_experiment_layout_state
    save_layout_state = DashBoard.save_layout_state

    def __init__(self, experiment_file):
        self.experiment_file = experiment_file
        self.dockarea = object()


@pytest.fixture
def saved(monkeypatch, tmp_path):
    """The files the layout is saved in"""
    files = []
    monkeypatch.setattr(dashboard_module, 'get_set_layout_path', lambda *args, **kwargs: tmp_path)
    monkeypatch.setattr(dashboard_module.layout_mod, 'save_layout_state',
                        lambda dockarea, file=None, **kwargs: files.append(file))
    return files


def test_layout_saved_in_the_file_of_the_experiment(saved, tmp_path):
    Stub(Path('somewhere') / 'my_experiment.xml').save_experiment_layout_state()
    assert saved == [tmp_path / 'my_experiment.dock']


def test_nothing_saved_without_experiment(saved):
    Stub(None).save_experiment_layout_state()
    assert saved == []


def test_the_checked_flag_of_an_action_is_not_a_file(saved):
    Stub(None).save_layout_state(False)  # what a triggered action sends
    assert saved == [None]
