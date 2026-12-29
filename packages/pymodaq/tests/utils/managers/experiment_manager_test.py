# -*- coding: utf-8 -*-
"""
Created the 07/11/2023

@author: Sebastien Weber
"""
import os
import shutil
from pathlib import Path

import pytest
import qt_themes
from qtpy import QtWidgets
from pymodaq.utils.managers.experiment import experiment_manager as experiment_manager_module
from pymodaq.utils.managers.experiment.experiment_manager import ExperimentManager
from pymodaq.utils.config import (get_set_experiment_path, get_set_overshoot_path, get_set_roi_manager_path,
                                  get_set_state_path)
from pymodaq_gui.config import get_set_layout_path
from pymodaq_gui.managers.manager_base import ManagerActions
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


class TestSaveAs:
    """Save, Save as... and Save a copy as... under one button"""

    SOURCE = f'save_as_test_source_{os.getpid()}'  # test workers running in parallel share the experiment folder
    TARGET = f'save_as_test_target_{os.getpid()}'

    @pytest.fixture
    def manager(self, ini_experiment):
        manager, qtbot = ini_experiment
        manager.enable_actions(True)
        manager.create_entry(self.SOURCE, bypass_dialog=True)
        manager.settings.child('actuator').addChild({'name': 'edited', 'type': 'int', 'value': 1})  # not saved
        yield manager
        for name in (self.SOURCE, self.TARGET):
            manager.entry_path_from_name(name).unlink(missing_ok=True)
            manager.remove_experiment_related_files(name)

    @staticmethod
    def is_edited(manager, name):
        settings = manager.create_parameter(manager.entry_path_from_name(name))
        return 'edited' in [child.name() for child in settings.child('actuator').children()]

    def test_save_as_goes_on_with_the_new_one(self, manager):
        assert manager.save_as(self.TARGET, bypass_dialog=True)
        assert manager.entry == self.TARGET
        assert self.is_edited(manager, self.TARGET) and not self.is_edited(manager, self.SOURCE)

    def test_save_a_copy_stays_on_the_current_one(self, manager):
        assert manager.save_copy_as(self.TARGET, bypass_dialog=True)
        assert manager.entry == self.SOURCE and self.TARGET in manager.entries
        assert manager.get_action_list().currentText() == self.SOURCE  # its list too, not the first entry
        assert 'edited' in [child.name() for child in manager.settings.child('actuator').children()]
        assert self.is_edited(manager, self.TARGET) and not self.is_edited(manager, self.SOURCE)

    @pytest.mark.parametrize('method', ['save_as', 'save_copy_as'])
    def test_what_goes_with_the_experiment_is_copied(self, manager, method):
        files = [lambda name: get_set_state_path(name).joinpath('a.state'),
                 lambda name: get_set_overshoot_path(name).joinpath('an.overshoot'),
                 lambda name: get_set_roi_manager_path().joinpath(f'{name}.rois'),
                 lambda name: get_set_layout_path().joinpath(f'{name}.dock')]
        for file in files:
            file(self.SOURCE).write_text('of the source')
        stale = get_set_state_path(self.TARGET).joinpath('of_a_former_one.state')
        stale.write_text('')
        seen = []  # by whoever follows the selection
        manager.updated_entry.connect(lambda name: seen.append(files[0](name).is_file()))

        getattr(manager, method)(self.TARGET, bypass_dialog=True)
        assert [file(self.TARGET).read_text() for file in files] == ['of the source'] * 4
        assert [file(self.SOURCE).read_text() for file in files] == ['of the source'] * 4
        assert not stale.exists()
        assert seen == ([True] if method == 'save_as' else [])  # a copy selects nothing

    def test_under_its_own_name_it_is_a_save(self, manager):
        state = get_set_state_path(self.SOURCE).joinpath('a.state')
        state.write_text('')
        manager.save_as(self.SOURCE, bypass_dialog=True)
        assert self.is_edited(manager, self.SOURCE)
        assert state.exists()  # was removed, with everything stored under this name
        assert manager.entries.count(self.SOURCE) == 1

    @pytest.mark.parametrize('method', ['save_as', 'save_copy_as'])
    def test_another_name_of_the_same_file_is_a_save(self, manager, method):
        """'Foo' for 'foo' where the file system ignores the case (Windows): one file, and one folder of states"""
        state = get_set_state_path(self.SOURCE).joinpath('a.state')
        state.write_text('')
        alias = manager.entry_path_from_name(self.TARGET)
        try:
            alias.symlink_to(manager.entry_path_from_name(self.SOURCE))
            get_set_state_path().joinpath(self.TARGET).symlink_to(state.parent)
        except OSError as error:
            if getattr(error, 'winerror', None) != 1314:
                raise
            pytest.skip('this Windows account cannot make symbolic links')
        try:
            assert getattr(manager, method)(self.TARGET, bypass_dialog=True)
            assert state.exists() and self.is_edited(manager, self.SOURCE)
            assert manager.entry == self.SOURCE
        finally:
            get_set_state_path().joinpath(self.TARGET).unlink(missing_ok=True)

    @pytest.mark.parametrize('failing', ['.state', '.dock'])  # the first thing copied, a later one
    def test_a_copy_that_fails_changes_nothing_and_is_told(self, manager, monkeypatch, failing):
        manager.save_copy_as(self.TARGET, bypass_dialog=True)
        before = manager.entry_path_from_name(self.TARGET).read_bytes()
        for name, text in ((self.TARGET, 'former'), (self.SOURCE, 'new')):
            get_set_state_path(name).joinpath('a.state').write_text(text)
            get_set_layout_path().joinpath(f'{name}.dock').write_text(text)
        manager.settings.child('actuator').addChild({'name': 'edited_again', 'type': 'int', 'value': 1})
        told, copy2 = [], shutil.copy2

        def fail(origin, *args, **kwargs):
            if os.fspath(origin).endswith(failing):
                raise OSError('disk full')
            return copy2(origin, *args, **kwargs)
        monkeypatch.setattr(manager, 'tell_problem', lambda title, text: told.append(text))
        # copytree took copy2 as a default when it was defined
        copytree = shutil.copytree
        monkeypatch.setattr(experiment_manager_module.shutil, 'copy2', fail)
        monkeypatch.setattr(experiment_manager_module.shutil, 'copytree',
                            lambda origin, path: copytree(origin, path, copy_function=fail))

        assert manager.save_as(self.TARGET, bypass_dialog=True) is False
        assert len(told) == 1 and 'disk full' in told[0]
        assert manager.entry == self.SOURCE
        assert manager.entry_path_from_name(self.TARGET).read_bytes() == before
        assert get_set_state_path(self.TARGET).joinpath('a.state').read_text() == 'former'
        assert get_set_layout_path().joinpath(f'{self.TARGET}.dock').read_text() == 'former'
        assert self.left_beside() == []

    def left_beside(self):
        """What a copy makes for a while beside the files it replaces (of this test only: others may run at once)"""
        return [path for folder in (get_set_experiment_path(), get_set_state_path(), get_set_overshoot_path(), get_set_roi_manager_path(),
                                    get_set_layout_path())
                for path in folder.iterdir() if path.name.startswith('.replacing_') and self.TARGET in path.name]

    def write_related(self):
        """States and a layout for both, saying whose they are"""
        for name, text in ((self.TARGET, 'former'), (self.SOURCE, 'new')):
            get_set_state_path(name).joinpath('a.state').write_text(text)
            get_set_layout_path().joinpath(f'{name}.dock').write_text(text)

    def related_of(self, name):
        return (get_set_state_path(name).joinpath('a.state').read_text(),
                get_set_layout_path().joinpath(f'{name}.dock').read_text())

    @pytest.mark.parametrize('restored', [True, False])
    def test_a_replacement_that_fails_halfway_loses_nothing(self, manager, monkeypatch, caplog, restored):
        """A file held open by another program (Windows) cannot be renamed; the worst is that the former ones cannot
        be put back either"""
        self.write_related()
        monkeypatch.setattr(manager, 'tell_problem', lambda title, text: None)
        rename = Path.rename

        def refuse(path, target):
            if path.name == f'{self.TARGET}.dock' or (not restored and path.name == 'former'):
                raise PermissionError('in use')
            return rename(path, target)
        with monkeypatch.context() as patch:
            patch.setattr(Path, 'rename', refuse)
            assert manager.save_as(self.TARGET, bypass_dialog=True) is False
        if restored:
            assert self.related_of(self.TARGET) == ('former', 'former') and self.left_beside() == []
        else:
            [left] = self.left_beside()
            assert left.joinpath('former', 'a.state').read_text() == 'former' and str(left) in caplog.text
            shutil.rmtree(left)

    def test_the_former_files_are_kept_until_the_experiment_is_written(self, manager, monkeypatch):
        self.write_related()
        told = []
        monkeypatch.setattr(manager, 'tell_problem', lambda title, text: told.append(text))

        def refuse(*args, **kwargs):
            raise PermissionError('read-only')
        with monkeypatch.context() as patch:
            patch.setattr(manager, 'save_entries', refuse)
            assert manager.save_as(self.TARGET, bypass_dialog=True) is False
        assert self.related_of(self.TARGET) == ('former', 'former') and self.left_beside() == []
        assert manager.entry == self.SOURCE and 'read-only' in told[0]

    def test_a_write_that_fails_halfway_leaves_the_former_experiment_whole(self, manager, monkeypatch):
        manager.save_copy_as(self.TARGET, bypass_dialog=True)
        self.write_related()
        former = manager.entry_path_from_name(self.TARGET).read_bytes()
        monkeypatch.setattr(manager, 'tell_problem', lambda title, text: None)

        def cut_short(path):
            Path(path).write_text('<Preset')
            raise OSError('disk full')
        with monkeypatch.context() as patch:
            patch.setattr(manager, 'save_entries', cut_short)
            assert manager.save_as(self.TARGET, bypass_dialog=True) is False
        assert manager.entry_path_from_name(self.TARGET).read_bytes() == former
        assert self.related_of(self.TARGET) == ('former', 'former') and self.left_beside() == []

    def test_a_link_replaced_is_given_back(self, manager, monkeypatch):
        """The states of the former one kept elsewhere, behind a relative link"""
        self.write_related()
        states, elsewhere = get_set_state_path(self.TARGET), get_set_state_path().joinpath(f'{self.TARGET}_archive')
        states.rename(elsewhere)
        try:
            states.symlink_to(elsewhere.name, target_is_directory=True)
        except OSError as error:
            shutil.rmtree(elsewhere)
            if getattr(error, 'winerror', None) != 1314:
                raise
            pytest.skip('this Windows account cannot make symbolic links')
        monkeypatch.setattr(manager, 'tell_problem', lambda title, text: None)

        def refuse(*args, **kwargs):
            raise PermissionError('read-only')
        try:
            with monkeypatch.context() as patch:
                patch.setattr(manager, 'save_entries', refuse)
                assert manager.save_as(self.TARGET, bypass_dialog=True) is False
            assert states.is_symlink() and self.related_of(self.TARGET) == ('former', 'former')
        finally:
            states.unlink(missing_ok=True)
            shutil.rmtree(elsewhere)

    @pytest.mark.parametrize('suffix', ['.new', '.former', '.replaced', '.dock', '.rois'])
    def test_no_name_of_an_experiment_is_mistaken_for_a_copy_under_way(self, manager, suffix):
        self.write_related()
        other = self.TARGET + suffix
        try:
            assert manager.save_as(other, bypass_dialog=True)  # a name ending like a file of its own
            assert manager.save_as(self.TARGET, bypass_dialog=True)
            for name in (self.SOURCE, other, self.TARGET):
                assert self.related_of(name) == ('new', 'new'), name
        finally:
            manager.entry_path_from_name(other).unlink(missing_ok=True)
            manager.remove_experiment_related_files(other)

    def test_a_folder_shared_by_both_names_is_left_as_it_is(self, manager):
        """'Foo' for 'foo' (Windows), the file of 'foo' being gone: the states are the same folder"""
        self.write_related()
        shutil.rmtree(get_set_state_path(self.TARGET))
        try:
            get_set_state_path().joinpath(self.TARGET).symlink_to(get_set_state_path(self.SOURCE))
        except OSError as error:
            if getattr(error, 'winerror', None) != 1314:
                raise
            pytest.skip('this Windows account cannot make symbolic links')
        try:
            assert manager.save_copy_as(self.TARGET, bypass_dialog=True)
            assert self.related_of(self.SOURCE) == ('new', 'new')
        finally:
            get_set_state_path().joinpath(self.TARGET).unlink()

    def test_a_new_one_is_listed_even_if_former_files_stay(self, manager, monkeypatch):
        told = []
        monkeypatch.setattr(manager, 'tell_problem', lambda title, text: told.append(text))

        def refuse(name):
            raise PermissionError('in use')
        with monkeypatch.context() as patch:
            patch.setattr(manager, 'remove_experiment_related_files', refuse)
            manager.create_entry(self.TARGET, bypass_dialog=True)
        assert manager.entry == self.TARGET and len(told) == 1 and 'in use' in told[0]

    def test_cancelled(self, manager, monkeypatch):
        monkeypatch.setattr(QtWidgets.QInputDialog, 'getText', lambda *args, **kwargs: ('', False))
        manager.get_action(ManagerActions.SAVE_AS).trigger()
        assert manager.entry == self.SOURCE

    def test_the_actions_are_under_the_save_button(self, manager, monkeypatch):
        group = manager.get_action_group(ManagerActions.SAVE)
        assert group.face is manager.get_action(ManagerActions.SAVE)
        assert manager.get_action(ManagerActions.COPY) is manager.get_action(ManagerActions.SAVE_AS)  # its former name
        monkeypatch.setattr(QtWidgets.QInputDialog, 'getText', lambda *args, **kwargs: (self.TARGET, True))
        manager.get_action(ManagerActions.SAVE_COPY_AS).trigger()
        assert manager.entry == self.SOURCE and self.TARGET in manager.entries
        manager.delete_entry(self.TARGET, bypass_dialog=True)
        manager.entry = self.SOURCE
        manager.get_action(ManagerActions.SAVE_AS).trigger()
        assert manager.entry == self.TARGET
