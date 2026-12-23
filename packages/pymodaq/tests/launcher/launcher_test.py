import sys

import pytest
import toml
from qtpy import QtWidgets

from pymodaq_utils.config import GlobalConfig, get_set_local_dir

config = GlobalConfig()


class TestLauncher:

    @pytest.mark.parametrize('encoding', ['utf-8', 'locale'])
    def test_history_preserves_non_ascii_names(self, launcher, tmp_path, encoding):
        history_path = tmp_path / 'history.toml'
        timestamp = '2001-01-01:01:01:01'
        previous = {'experiment': 'expérience', 'state': 'état'}
        try:
            history_path.write_text(toml.dumps({timestamp: previous}), encoding=encoding)
        except UnicodeEncodeError:
            pytest.skip('The local encoding cannot represent the legacy fixture')
        launcher.history_file_path = history_path
        launcher.state_manager.history_file_path = str(history_path)

        history, keys = launcher.load_history_in_dict()
        assert keys == [timestamp]
        assert history[timestamp] == previous

        launcher.state_manager.save_new_history_entry()
        saved = toml.loads(history_path.read_text(encoding='utf-8'))
        assert saved[timestamp] == previous
        assert len(saved) == 2

    def test_next_arrow_disabled(self, launcher):
        assert launcher.get_action('next_config').isEnabled() == False

    def test_back_arrow_disabled_next_arrow_enabled(self, launcher):
        launcher.do_navigate(len(launcher.history) - 1)
        assert launcher.get_action('next_config').isEnabled() == True
        assert launcher.get_action('back_config').isEnabled() == False

    def test_informations_from_history_file(self, launcher):

        # History size
        assert len(launcher.history) == 2

        # Test ten value
        assert launcher.date_combo_box.currentText() == '2026/04/20 at 10h16'
        assert launcher.experiment_manager.entry == 'exp_test'
        assert launcher.experiment_manager.get_action_list().currentText() == 'exp_test'
        assert launcher.state_manager.entry == 'ten_value'
        QtWidgets.QApplication.processEvents()
        assert launcher.state_manager.get_action_list().currentText() == 'ten_value'

        # Navigate in the back config
        launcher.do_navigate(launcher.history_index + 1)
        QtWidgets.QApplication.processEvents()

        # Test hundred value
        assert launcher.date_combo_box.currentText() == '2026/04/20 at 10h15'
        assert launcher.experiment_manager.entry == 'exp_test'
        assert launcher.experiment_manager.get_action_list().currentText() == 'exp_test'
        assert launcher.state_manager.entry == 'hundred_value'
        assert launcher.state_manager.get_action_list().currentText() == 'hundred_value'


    @pytest.mark.parametrize('launcher', ['history_test_duplicates.toml'], indirect=True)
    def test_history_duplicates_false(self, launcher):
        config['pymodaq', 'launcher', 'keep_duplicates'] = False
        launcher.state_manager.history_file_path = (
            str(get_set_local_dir(user=True).joinpath('history_test_duplicates.toml')))
        launcher.state_manager.save_new_history_entry()
        launcher._on_history_file_modified()
        assert len(launcher.history) == 2

    @pytest.mark.parametrize('launcher', ['history_test_duplicates.toml'], indirect=True)
    def test_history_duplicates_true(self, launcher):
        config['pymodaq', 'launcher', 'keep_duplicates'] = True
        launcher.state_manager.history_file_path = (
            str(get_set_local_dir(user=True).joinpath('history_test_duplicates.toml')))
        launcher.state_manager.save_new_history_entry()
        launcher._on_history_file_modified()
        assert len(launcher.history) == 6 # save_new_history_entry write a new entry in the history file




def test_the_launcher_looks_only_in_the_state_folders_of_existing_experiments(qtbot, copied_data, monkeypatch):
    """While building its ui, the launcher selected a placeholder experiment named 'New ': its state folder was made
    (named 'New' on Windows, where looking into 'New ' then failed with Python 3.11)"""
    import qt_themes
    import pymodaq.utils.managers.state.state_manager as state_manager_module
    from pymodaq.launcher.launcher import Launcher
    qt_themes.set_theme(theme=config('gui', 'style', 'theme')[0], style=config('gui', 'style', 'style')[0])
    asked = []
    original = state_manager_module.get_set_state_path

    def recording(subfolder='', user=False):
        asked.append(str(subfolder))
        return original(subfolder, user)
    monkeypatch.setattr(state_manager_module, 'get_set_state_path', recording)
    mainwindow = QtWidgets.QMainWindow()
    qtbot.addWidget(mainwindow)
    launcher = Launcher(mainwindow, history_file_name='history_test.toml')
    try:
        assert asked and set(asked) <= set(launcher.experiment_manager.entries)
    finally:
        launcher.quit_fun()
