
from typing import Union, TYPE_CHECKING
from pathlib import Path
import sys

import toml
from qtpy import QtWidgets, QtCore, QtGui
from serializall import SerializableFactory, SerializableBase

from pymodaq.utils.data import DataActuator
from pymodaq.utils.managers.modules import ModuleType
from pymodaq.utils.managers.modules.module_settings_manager import ModulesSettingsManager
from pymodaq.utils.managers.experiment.experiment_manager import ExperimentManager
from pymodaq_utils.logger import set_logger, get_module_name
from pymodaq_utils.config import GlobalConfig as Config, get_set_local_dir

from pymodaq_gui.parameter import Parameter, ioxml
from pymodaq_gui.parameter.pymodaq_ptypes.list import Combo_pb
from pymodaq_gui.parameter.utils import ParameterWithPath


from pymodaq.utils.managers.state.subentries import (
    SubEntryHandlerFactory,
    StateSubEntryHandler,
    SubEntryError,
    StateSubEntryHandlerTypes,
    StateSettingsEntryHandler,
    SubEntry)
from pymodaq.utils.managers.state.state_runner import (
    StateRunner, StateContent, subentries_from_state_data, parse_state_data, serialize_state_header,
    read_state_content)
from pymodaq.utils.managers.state.concepts import StateConcept, ConceptKind, concept_providers
from pymodaq.utils.managers.state.utils import (
    get_module_from_param
    )

from pymodaq_gui.managers.settings.settings_manager import SettingsManager
from pymodaq.utils.dashboard_mixin import DashboardMixin


from pymodaq.utils.config import get_set_state_path
from pymodaq_gui.managers.manager_base import ManagerBase, ManagerActions
from pymodaq.extensions import ExtensionEnum
from pymodaq.launcher import HISTORY_FILE_NAME, HISTORY_FILE_PATH, load_history

from datetime import datetime

from pymodaq_gui.managers.settings.utils import SettingsManagerModel
from pymodaq_utils.utils import read_binary_and_deserialize
from pymodaq_gui.utils.styling import ThemeColor

if TYPE_CHECKING:
    from pymodaq.dashboard import DashBoard

logger = set_logger(get_module_name(__file__))

MAX_CONCEPT_ITEM_LENGTH = 50  # characters of a concept shown in the combo box, the tooltip shows all of it
handler_factory = SubEntryHandlerFactory()
ser_factory = SerializableFactory()
config = Config()


class StateManager(DashboardMixin, SettingsManager):
    """
    Main class managing the configuration of control modules from a Dashboard in terms
    of their settings and actuator's value.

    This class provides a GUI to create, modify and save configurations for different experiments (DashBoard state)
    controlling various modules (actuators, detectors...).

    """

    entry_type = 'state'
    entry_extension ='.state'
    icon_name = 'discover_tune'
    settings_handler = StateSubEntryHandlerTypes.SETTINGS
    actuator_moved = QtCore.Signal(DataActuator)
    concept_changed = QtCore.Signal(object)  # the StateConcept of the state, or None, once the user changed it
    own_modules_manager = False  # only looks modules up: the ones of the dashboard
    blocking_execution = True  # initial state of the 'blocking_execution' action
    _blocking_subentries = True  # whether the sub-entries wait for their modules, see execute_entry
    _requested_blocking: bool | None = None
    _shown_settings_signature: bytes | str | None = None  # settings of the modules the tree was built from
    _blocking_in_parallel = True  # value of the 'blocking_execution' action to restore in parallel mode
    _concept: StateConcept | None = None  # what the state is about, saved in its header

    def __init__(self,
                 dashboard: 'DashBoard' = None):

        self.subentry_handler: StateSubEntryHandler = None
        self.runner: StateRunner | None = None  # applying the sub-entries of the state being executed
        self.config_model = SettingsManagerModel()

        self._own_experiment_manager = dashboard is None
        if dashboard is None:
            self._experiment_manager_local = ExperimentManager()
        else:
            self._experiment_manager_local = dashboard.experiment_manager
        super().__init__(dashboard=dashboard,
                         handler_id=StateSettingsEntryHandler.handler_name)

        self._execution_pending = False

        self.history_file_path: str = HISTORY_FILE_PATH
        self.config_model.save_path = self.get_entry_folder()

        self.update_settings(self.settings)

    @property
    def experiment_manager(self) -> ExperimentManager:
        return self._experiment_manager_local

    def show(self):
        """ Open the StateManager User Interface

        If the Dashboard is not None and has a current experiment set, the state experiment name
        entry will be set as readonly and the settings are taken from the modules
        """
        if self.dashboard is not None:
            settings = ModulesSettingsManager().create_settings_all(
                self.dashboard.modules_manager.actuators_all,
                self.dashboard.modules_manager.detectors_all,
            )
            signature = ioxml.parameter_to_xml_string(settings)
            if signature != self._shown_settings_signature or not self.settings.children():
                # building the tree is what takes time: skip it if the modules did not change since last time
                self.update_settings(settings)
                self._shown_settings_signature = signature
        else:
            self.update_settings(self._experiment_manager_local.entry)

        self.refresh_concepts()  # the vocabularies and the states of the experiment may have changed
        super().show()

    def get_entry_folder(self, **kwargs_to_entry_folder) -> Path:
        """Get the folder path where the managed entries are stored."""
        return get_set_state_path(self.experiment_filename)

    @staticmethod
    def get_module_from_param(param: ParameterWithPath) -> Union[str]:
        """ should return the module name from data bundled in the ParameterWithPath

        To be reimplemented

        Parameters
        ----------
        param: ParameterWithPath

        """
        module_name, module_type = get_module_from_param(param)
        return module_name

    def set_experiment_filename(self, name: str):
        """ convenience method to be used as slot in Qt connection"""
        self.experiment_filename = name

    @property
    def experiment_filename(self) -> str:
        try:
            return self.experiment_manager.entries_sync.value['current']
        except KeyError:  # not yet instantiated but need to be there
            return 'default'

    @experiment_filename.setter
    def experiment_filename(self, experiment_filename: str):
        if experiment_filename in self.experiment_manager.entries:
            self.experiment_manager.entries_sync.update_key('current', experiment_filename)
            self.entries_sync.set_value({**self.entries_sync.value, 'items': self.entries, 'current': self.entry})

    def add_subentry(self, special_entry_name: str):
        self.subentry_handler = handler_factory.get_subentry_handler(special_entry_name)(
            self.config_model,
            self.settings,
            actuators=self.actuators,
            detectors=self.detectors,
            extensions=self.extensions,
            dashboard=self.dashboard,
            entry_folder=self.get_entry_folder(),
            state_stack=(self.entry,))
        self.subentry_handler.show_dialog()

    @staticmethod
    def format_subentries(entries: list[SubEntry]):
        return [(f'{entry.entry_type.capitalize()} for '
                 f'{entry.module_name} - '
                 f'{entry.setting.parameter.title()} '
                 f'{entry.setting.value()}') for entry in entries]

    def can_execute_entry(self) -> bool:
        return self.is_dashboard_available

    def execute_entry(self, entry_path: str | Path = None, blocking: bool = None, block_caller: bool = None,
                      timeout: float = None, **kwargs):
        """ Apply the selected state

        The sub-entries are applied asynchronously: each one signals its end (the next one is then started if the
        execution is sequential), and the end of the whole state is signalled by ``applied_entry``. The caller can
        wait for that signal, see :meth:`_wait_until_applied`.

        Parameters
        ----------
        entry_path: str or Path
            The state to apply, default to the current entry
        blocking: bool
            If True, each sub-entry is over once its module has done what is asked (an actuator reached its target, a
            module is initialized): ``applied_entry`` is then emitted when everything is done. If False, the modules
            are only started, and ``applied_entry`` is emitted right after the last one has been started.
            Default to True for a sequential execution, and to the state of the 'blocking_execution' action
            (hourglass icon, checked by default) for a parallel one.
            This is independent of the sequential/parallel execution of the sub-entries.
        block_caller: bool
            If True, return only once the execution is over (``applied_entry`` emitted): the Qt event loop keeps
            running in the meantime and ``entry_applied`` then reflects this execution. If False, return at once and
            use ``applied_entry``. Default to the value of ``blocking``.
        timeout: float
            When blocking the caller, stop waiting after this number of seconds (the state keeps being applied, a
            warning is logged and ``entry_applied`` stays False until it is). Default to the ``execution_timeout_s``
            entry of the ``state`` section of the configuration (0, the default, means no timeout).
        """
        if self._execution_pending:
            logger.warning(f'The state {self.entry} is still being applied, '
                           f'the new request is ignored')
            return
        self.entry_applied = False
        self._requested_blocking = blocking  # None: resolved once the entry is loaded, see _execute_entry

        try:
            super().execute_entry(entry_path, **kwargs)
        except Exception:
            self._execution_pending = False
            raise
        if block_caller is None:
            block_caller = self._blocking_subentries
        if block_caller and self._execution_pending:
            if timeout is None:
                timeout = config('pymodaq', 'state', 'execution_timeout_s') or None
            self._wait_until_applied(timeout)

    @property
    def blocking_wanted(self) -> bool:
        """ Whether :meth:`execute_entry` waits for the end of the execution when ``blocking`` is not specified

        A sequential execution always waits (each sub-entry waits for the previous one, so does the whole state), the
        'blocking_execution' action only decides it for a parallel execution.
        """
        return not self.is_action_checked('parallel_execution') or self.is_action_checked('blocking_execution')

    def _resolve_blocking(self):
        """ Fix the blocking option of this execution: the requested one, else the one of the loaded entry"""
        self._blocking_subentries = (self.blocking_wanted if self._requested_blocking is None
                                     else self._requested_blocking)

    def _update_blocking_action(self, parallel: bool):
        """ The 'blocking_execution' action is only selectable for a parallel execution, checked (and disabled) otherwise"""
        if parallel:
            self.set_action_checked('blocking_execution', self._blocking_in_parallel)
        else:
            self._blocking_in_parallel = self.is_action_checked('blocking_execution')
            self.set_action_checked('blocking_execution', True)
        self.set_action_enabled('blocking_execution', parallel)

    def _wait_until_applied(self, timeout: float = None):
        """ Return when ``applied_entry`` has been emitted, or after the timeout (in s)

        A function returning only once an asynchronous operation is over needs something to run the events in the
        meantime: a local ``QEventLoop`` is quit by ``applied_entry``, so the GUI (and the signals of the sub-entries
        that make the execution progress) keeps running. This cannot be done from another thread than the one of the
        application, there the call only logs a warning and returns: use ``applied_entry`` instead.
        """
        if QtCore.QThread.currentThread() != QtWidgets.QApplication.instance().thread():
            logger.warning('Cannot wait for the end of the state execution outside of the main thread, '
                           'connect to applied_entry instead')
            return
        loop = QtCore.QEventLoop()
        self.applied_entry.connect(loop.quit)
        timer = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        if timeout is not None:
            timer.start(int(timeout * 1000))
        try:
            loop.exec()
        finally:
            timer.stop()
            self.applied_entry.disconnect(loop.quit)
        if self._execution_pending:
            logger.warning(f'The state {self.entry} is not applied yet after {timeout} s')

    def _execute_entry(self, entry_path: Path = None, **kwargs) -> None | bool:
        """Applies the entry from the given file in the manager.

        Parameters:
        -----------
        file : Path
            The path to the state file to be applied.
        """
        if entry_path is None:
            entry_path = self.entry_filepath

        # the entry has just been loaded: the actions reflect the options stored in it
        self._resolve_blocking()
        self.config_subentries = self._subentries_from_data(read_binary_and_deserialize(entry_path))

        if self.experiment_manager.applied_entry_name != self.experiment_filename:
            logger.warning(f'The current state is referring to the experiment: {self.experiment_filename} '
                           f'while the current applied experiment is: {self.experiment_manager.applied_entry_name}')
            return False

        if len(self.config_subentries) > 0:
            self.show_subentries(self.config_subentries, f'Loading State: {self.entry}')

        self._execution_pending = True
        self.runner = self.create_runner(self.config_subentries)
        self.runner.entry_executed.connect(self._on_executed)
        self.runner.entry_failed.connect(self._on_execution_failed)
        self.runner.finished.connect(self.finalize)
        self.runner.start()
        return None

    def create_runner(self, subentries: list[SubEntry]) -> StateRunner:
        """ The runner applying the sub-entries of the current state, with the options of the manager"""
        return StateRunner(subentries, handler_factory, self.config_model, self.settings,
                           actuators=self.actuators, detectors=self.detectors, extensions=self.extensions,
                           dashboard=self.dashboard, blocking=self._blocking_subentries,
                           parallel=self.is_action_checked('parallel_execution'),
                           state_name=self.entry, entry_folder=self.get_entry_folder())

    @staticmethod
    def _subentries_from_data(data: list) -> list:
        """ Drop the header of an entry file: parallel flag, then the blocking flag (absent in older files)"""
        return subentries_from_state_data(data)

    def _on_execution_failed(self, ind_subentry: int, exception: Exception):
        self.subentries_model.set_status(ind_subentry, False)

    def _on_executed(self, ind_subentry: int):
        entry: SubEntry = self.config_subentries[ind_subentry]
        if entry.entry_type == StateSubEntryHandlerTypes.ACTUATOR_VALUE:
            module = self.modules_manager.get_mod_from_name(entry.module_name,
                                                            mod=ModuleType.Actuator)
            self.actuator_moved.emit(module.target_value)

        self.subentries_model.set_status(ind_subentry, True)

    def finalize(self):
        self._execution_pending = False
        self.close_subentries_display(100)
        self.save_new_history_entry()
        self.set_entry_applied(True)

    def populate_from_settings(self, settings: Parameter):
        """
        Initialize the state from a Parameter settings.

        Parameters
        ----------
        settings : Parameter
            Settings containing all modules configuration
        """
        with self.tree_batch_update():
            self.settings = settings
            self.set_readonly_setting(self.settings)
            self.display_settings(display_all=False,
                                  param=self.settings)
            self.set_drag_mode_recursive(self.settings, movable=True, drop_enabled=True)

    @property
    def actuators(self) -> list[str]:
        if self.dashboard is not None:
            return self.dashboard.modules_manager.actuators_name
        else:
            return [param.opts['title'] for param in self.settings.child(ModuleType.Actuator).children()]

    @property
    def detectors(self) -> list[str]:
        if self.dashboard is not None:
            return self.dashboard.modules_manager.detectors_name
        else:
            return [param.opts['title'] for param in self.settings.child(ModuleType.Detector).children()]

    @property
    def extensions(self) -> list[str]:
        return ExtensionEnum.values()

    def populate_from_file(self, file_path: Path):
        """ for quick testing purpose, not meant to be used at the end"""
        children = ioxml.XML_file_to_parameter(file_path)
        settings = Parameter.create(
            title="Control Modules:", name="control_modules", type="group", children=children,
        )
        self.populate_from_settings(settings)

    def setup_actions(self):
        super().setup_actions()
        self.add_action('parallel_execution', 'Sequential/parallel Execution',
                        'format_list_numbered',
                        tip='if green (unchecked) perform a sequential execution else parallel',
                        checkable=True, icon_color=ThemeColor.GREEN,
                        icon_checked_color=ThemeColor.RED,
                        before=self.get_action(ManagerActions.EXECUTE),)
        self.add_action('blocking_execution', 'Wait for completion',
                        'hourglass_disabled', icon_checked='hourglass',
                        tip='if checked, executing a state returns only once all its sub-entries are completed '
                            '(always the case for a sequential execution)',
                        checkable=True, checked=self.blocking_execution,
                        icon_color=self.get_theme().red,
                        icon_checked_color=self.get_theme().green,
                        before=self.get_action(ManagerActions.EXECUTE),)
        self.create_dashboard_toolbar(add_dashboard=__name__ == '__main__',
                                      add_experiment=True, add_state=False, add_break=False)
        self.experiment_manager.enable_actions(True)
        self.toolbar.addSeparator()

    def connect_things(self):
        super().connect_things()

        self.get_action('parallel_execution').toggled.connect(self._update_blocking_action)
        self.concept_widget.combo.currentIndexChanged.connect(self._on_concept_picked)
        self.concept_widget.add_pb.clicked.connect(self._add_free_text_concept)
        self._update_blocking_action(self.is_action_checked('parallel_execution'))

        if self.dashboard is None:
            self.experiment_manager.enable_actions(True)
            self.experiment_manager.get_action(ManagerActions.EXECUTE).setVisible(False)

        else:
            self.experiment_manager.get_action(ManagerActions.LIST_EXTERNAL).widget.setEnabled(False)
            self.experiment_manager.applied_entry.connect(self.set_experiment_filename)  #action slot from experiment menu need this to update the list onf state entries

        self.experiment_manager.entries_sync.value_changed.connect(lambda value: self.set_experiment_filename(value['current']))

    def quit_fun(self):
        if self._own_experiment_manager:  # else the one of the dashboard, quit by the dashboard
            self._experiment_manager_local.quit_fun()
        return super().quit_fun()

    def update_settings(self, settings: Union[Parameter, Path, str] = None):
        self._shown_settings_signature = None  # the tree no longer reflects the last shown modules
        if settings is None:
            settings = self._get_settings_from_file()
            if settings == '':
                return
        if isinstance(settings, str):
            self._experiment_manager_local.entry = settings
            experiment_settings: Parameter = self._experiment_manager_local.settings
            settings = ModulesSettingsManager().create_settings_all(
                experiment_settings.child(ModuleType.Actuator.value).children(),
                experiment_settings.child(ModuleType.Detector.value).children(),
            )
        if isinstance(settings, Parameter):
            self.populate_from_settings(settings)
        elif isinstance(settings, Path):
            self.populate_from_file(settings)
            self.experiment_filename = settings.stem
        else:
            raise TypeError(f'Cannot load settings from {settings}, should be a Parameter or a Path')

    def save_new_history_entry(self):
        """Implements this method from ManagerBase. Save a new history entry with experiment and state for one time"""

        date = datetime.now().strftime("%Y-%d-%m:%H:%M:%S")

        entry = {date: {'experiment': self.experiment_manager.entry, 'state': self.entry}}

        try:
            existing = load_history(self.history_file_path)
        except (FileNotFoundError, PermissionError, OSError):
            existing = {}

        new_dict = {key: value for i, (key, value) in enumerate(existing.items())
                    if i >= len(existing) - config('pymodaq', 'launcher', 'max_history_size') + 1
                    and (config('pymodaq', 'launcher', 'keep_duplicates')
                         or (value['experiment'] != entry[str(date)]['experiment']
                             or value['state'] != entry[str(date)]['state']))
                    }
        new_dict.update(entry)

        with open(self.history_file_path, "w", encoding="utf-8") as f:
            toml.dump(new_dict, f)

    def _update_entry(self, entry: Union[str, Path] = None, **kwargs):
        # read binary file content and return a list of Serializables
        content: StateContent = parse_state_data(read_binary_and_deserialize(Path(entry)))

        self.set_action_checked('parallel_execution', content.parallel)
        if content.parallel:  # the waiting option is only stored for (and relevant to) a parallel execution
            self._blocking_in_parallel = content.blocking
            self.set_action_checked('blocking_execution', content.blocking)

        self._concept = content.concept
        self.refresh_concepts()

        #populate the Settings Table
        self.config_model.load(content.subentries)

    def save_entries(self, entry_path: Path = None):
        # first save the sequential or parallel execution

        try:
            parallel_execution = self.is_action_checked('parallel_execution')
        except KeyError:
            parallel_execution = False
        blocking = (self.is_action_checked('blocking_execution') if parallel_execution
                    else self._blocking_in_parallel)

        with open(entry_path, mode='wb') as file:
            file.write(serialize_state_header(parallel_execution, blocking, self.concept))

        # then save the various settings about the states
        self.config_model.save(entry_path, mode='ab')

    @property
    def concept(self) -> StateConcept | None:
        """ What the state is about: a concept of a vocabulary or a free text, None if not specified"""
        return self._concept

    def set_concept(self, concept: StateConcept | None):
        """ Set the concept of the state (to be saved with it), as the user does with the concept widget"""
        if concept == self._concept:
            return
        self._concept = concept
        self.refresh_concepts()
        self._announce_concept(concept)
        self.concept_changed.emit(concept)

    def available_concepts(self) -> list[StateConcept]:
        """ The concepts that can be picked: the ones of the registered providers (see
        :data:`~pymodaq.utils.managers.state.concepts.concept_providers`) and the free texts already used by the
        states of the experiment, as well as the concept of the current state"""
        concepts: dict[tuple[str, str], StateConcept] = {}
        for concept in concept_providers.concepts():
            concepts.setdefault((str(concept.kind), concept.value), concept)
        for path in sorted(self.get_entry_folder().glob(f'*{self.entry_extension}')):
            try:
                concept = read_state_content(path).concept
            except Exception:  # a file that cannot be read has nothing to propose
                continue
            if concept is not None and concept.kind == ConceptKind.TEXT:
                concepts.setdefault((str(concept.kind), concept.value), concept)
        if self._concept is not None:
            concepts.setdefault((str(self._concept.kind), self._concept.value), self._concept)
        return list(concepts.values())

    def refresh_concepts(self):
        """ Rebuild the list of the concepts of the widget (it is not saved anywhere) and show the current one"""
        combo = self.concept_widget.combo
        with QtCore.QSignalBlocker(combo):
            combo.clear()
            combo.addItem('', None)  # no concept
            for concept in self.available_concepts():
                # a long text would make the list unreadable: the item is shortened, the tooltip tells everything
                combo.addItem(self._shorten(concept.display), concept)
                tip = concept.display if concept.kind == ConceptKind.TEXT else f'{concept.display}\n{concept.value}'
                combo.setItemData(combo.count() - 1, tip, QtCore.Qt.ItemDataRole.ToolTipRole)
            index = 0
            for ind in range(combo.count()):
                if combo.itemData(ind) == self._concept:
                    index = ind
            combo.setCurrentIndex(index)

    @staticmethod
    def _shorten(text: str, max_length: int = MAX_CONCEPT_ITEM_LENGTH) -> str:
        """ Shorten a text with an ellipsis so that it fits in an item of the concept combo box"""
        text = ' '.join(text.split())  # a text can hold line breaks
        return text if len(text) <= max_length else text[:max_length - 1].rstrip() + '\u2026'

    def _on_concept_picked(self, index: int):
        concept = self.concept_widget.combo.itemData(index)
        if concept != self._concept:
            self._concept = concept
            self._announce_concept(concept)
            self.concept_changed.emit(concept)

    def _announce_concept(self, concept: StateConcept | None):
        """ Tell in the message line what the concept of the state now is"""
        if concept is None:
            self.show_message('This state has no concept')
        else:
            what = 'concept' if concept.kind == ConceptKind.CONCEPT else 'free text'
            self.show_message(f'Concept of this state ({what}): {concept.display}. Save the state to keep it.')

    def _add_free_text_concept(self):
        text, ok = QtWidgets.QInputDialog.getText(self.mainwindow, 'Concept of the state',
                                                  'Describe what the state is about:')
        text = text.strip()
        if ok and text:
            self.set_concept(StateConcept.text(text))

    def show_message(self, message: str, warning: bool = False):
        """ Show a message in the line under the toolbar. A warning is also logged and displayed in a popup

        An empty message hides the line.
        """
        self.message_label.setText(message)
        self.message_label.setVisible(bool(message))
        self.message_label.setStyleSheet(f'color: {self.get_theme().red.name()};' if warning else '')
        if message:
            if warning:
                logger.warning(message)
                QtWidgets.QMessageBox.warning(self.mainwindow, 'State', message)
            else:
                logger.info(message)

    def setup_menus_and_toolbars(self, menubar: QtWidgets.QMenuBar = None):
        super().setup_menus_and_toolbars(menubar)
        # from top to bottom: the toolbar, the concept of the state, the message line, the table of the sub-entries
        self.concept_widget = Combo_pb()
        self.concept_widget.combo.setMinimumWidth(220)
        self.concept_widget.combo.setPlaceholderText('No concept')
        self.concept_widget.setToolTip('What the state is about: a concept, or a free text')
        self.concept_widget.add_pb.setToolTip('Describe what the state is about with a free text')
        concept_row = QtWidgets.QHBoxLayout()
        concept_row.addWidget(QtWidgets.QLabel('Concept:'))
        concept_row.addWidget(self.concept_widget, 1)
        self.vlayout_right.insertLayout(1, concept_row)

        self.message_label = QtWidgets.QLabel()
        self.message_label.setWordWrap(True)
        self.message_label.setVisible(False)
        self.vlayout_right.insertWidget(2, self.message_label)


if __name__ == "__main__":
    from pymodaq_gui.qt_utils import mkQApp
    from pymodaq.dashboard import DashBoard, create_load_dashboard

    app = mkQApp('StateManager')

    shared_ui, dashboard = create_load_dashboard()
    shared_ui.hide()

    prog = StateManager(dashboard)
    prog.update_settings('default')
    prog.mainwindow.show()
    prog.enable_actions(True)
    prog.experiment_manager.enable_actions(True)

    sys.exit(app.exec())