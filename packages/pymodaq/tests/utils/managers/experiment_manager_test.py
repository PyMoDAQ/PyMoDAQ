# -*- coding: utf-8 -*-
"""
Created the 07/11/2023

@author: Sebastien Weber
"""
from pathlib import Path

import pytest
import qt_themes
from qtpy import QtWidgets
from pymodaq.utils.managers.experiment.experiment_manager import ExperimentManager
from pymodaq_gui.parameter import Parameter
from pymodaq_gui.parameter import utils as putils
from pymodaq_gui.parameter import ioxml
from pymodaq_utils.config import GlobalConfig

config = GlobalConfig()


@pytest.fixture
def init_qt(qtbot):
    qt_themes.set_theme(
        theme=config('gui', 'style', 'theme')[0],
        style=config('gui', 'style', 'style')[0],
    )
    return qtbot


@pytest.fixture
def ini_experiment(init_qt):

    qtbot = init_qt

    external_ui = QtWidgets.QMainWindow()

    experiment_manager = ExperimentManager()
    experiment_manager.update_entry()
    qtbot.addWidget(experiment_manager.mainwindow)
    experiment_manager.mainwindow.show()
    qtbot.addWidget(external_ui)

    yield experiment_manager, qtbot

    experiment_manager.quit_fun()
    external_ui.close()


class TestExperimentManager:

    def test_ini(self, ini_experiment):
        """
        """
        experiment_manager, qtbot = ini_experiment

        assert experiment_manager.entry_type == 'experiment'
        assert experiment_manager.entry_extension == '.xml'

    def test_default(self, ini_experiment):
        """
        """
        experiment_manager, qtbot = ini_experiment
        experiment_manager.entry = 'default'

        path = experiment_manager.get_entry_folder().joinpath('default.xml')
        param_dict = ioxml.xml_file_to_parameter_dict(path)
        pobject = Parameter.create(**param_dict)
        assert putils.compareParameters(pobject, experiment_manager.settings, with_self=False)

    def test_copy(self, ini_experiment):
        experiment_manager, qtbot = ini_experiment
        experiment_manager.entry = 'default'

        # compare the xml serializations: saveState would also compare options added when reading an xml file
        # (e.g. showTop), absent from the default experiment if it comes from an older file
        default_state = ioxml.parameter_to_xml_string(experiment_manager.settings)

        copy_name = 'acopy'

        experiment_manager.copy_entry('acopy', bypass_dialog=True)

        assert copy_name == experiment_manager.entry
        assert copy_name in experiment_manager.list_managed_entries()

        copy_state = ioxml.parameter_to_xml_string(experiment_manager.settings)

        assert default_state == copy_state

        assert copy_name in [
            experiment_manager.get_action_list().itemText(ind) for ind in
            range(experiment_manager.get_action_list().count())]

    def test_delete(self, ini_experiment):
        default_entry = 'default'

        experiment_manager, qtbot = ini_experiment
        experiment_manager.entry = default_entry

        copy_name = 'acopy'
        experiment_manager.copy_entry('acopy', bypass_dialog=True)
        assert copy_name in experiment_manager.list_managed_entries()
        assert default_entry in experiment_manager.list_managed_entries()

        experiment_manager.delete_entry(copy_name, bypass_dialog=True)
        assert copy_name not in experiment_manager.entries
        assert copy_name not in experiment_manager.list_managed_entries()  # should be the same as above
        assert default_entry in experiment_manager.list_managed_entries()

        experiment_manager.delete_entry(default_entry, bypass_dialog=True)
        assert default_entry in experiment_manager.entries  #the default entry is always recreated!


    def test_create(self, ini_experiment):
        default_entry = 'default'

        experiment_manager, qtbot = ini_experiment
        experiment_manager.entry = default_entry

        new_entry = 'anewentry'

        experiment_manager.create_entry(new_entry, bypass_dialog=True)

        assert new_entry in experiment_manager.list_managed_entries()









def test_remove_experiment_related_files():
    from pymodaq.utils.config import (get_set_state_path, get_set_overshoot_path, get_set_roi_manager_path,
                                      get_set_remote_path)
    from pymodaq_gui.config import get_set_layout_path

    name = 'test_remove_experiment_related_files'
    files = [get_set_state_path(name).joinpath(f'{name}.state'),
             get_set_overshoot_path(name).joinpath(f'{name}.xml'),
             get_set_roi_manager_path().joinpath(f'{name}.rois'),
             get_set_layout_path().joinpath(f'{name}.dock'),
             get_set_remote_path().joinpath(name)]
    for file in files:
        file.write_text('')

    ExperimentManager.remove_experiment_related_files(name)

    for file in files:
        assert not file.exists()
    assert not get_set_state_path().joinpath(name).exists()
    assert not get_set_overshoot_path().joinpath(name).exists()


def test_preset_names_still_work_and_warn():
    import pytest
    from pymodaq.utils.config import get_set_state_path

    name = 'test_old_preset_name'
    get_set_state_path(name).joinpath(f'{name}.state').write_text('')

    with pytest.warns(DeprecationWarning, match='remove_experiment_related_files'):
        ExperimentManager.remove_preset_related_files(name)

    assert not get_set_state_path().joinpath(name).exists()
    assert hasattr(ExperimentManager, 'list_control_modules_from_experiment')


class TestReplacingAnExperiment:
    """The experiment applied gates Start (CustomExt.bind_workflow_actions with needs_experiment)"""

    @pytest.fixture
    def manager(self, monkeypatch):
        from unittest.mock import Mock
        from pymodaq.utils.managers.experiment import experiment_manager as module
        manager = Mock()
        manager.entry_applied = True
        manager.dashboard.actuators_modules = ['move']
        manager.dashboard.detector_modules = []
        manager.dashboard.dockarea.tempAreas = []
        manager.list_control_modules_from_experiment.return_value = ([], '')
        manager.applied_during_removal = []
        manager.dashboard.remove_actuators.side_effect = \
            lambda modules: manager.applied_during_removal.append(manager.entry_applied)
        self.answer = True
        monkeypatch.setattr(module, 'dialog', lambda **kwargs: self.answer)
        return manager

    def test_declining_keeps_the_experiment_applied(self, manager):
        from pymodaq.utils.managers.experiment.experiment_manager import ExperimentManager
        self.answer = False
        assert ExperimentManager._execute_entry(manager, Path('B.xml')) is None  # not False: nothing changed
        assert manager.entry_applied is True
        manager.dashboard.remove_actuators.assert_not_called()

    def test_a_confirmed_replacement_unapplies_it_before_removing_the_modules(self, manager):
        from pymodaq.utils.managers.experiment.experiment_manager import ExperimentManager
        ExperimentManager._execute_entry(manager, Path('B.xml'))
        assert manager.applied_during_removal == [False] and manager.entry_applied is False
