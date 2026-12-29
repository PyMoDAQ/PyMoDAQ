from contextlib import contextmanager
from typing import Iterable, Iterator, Union, TYPE_CHECKING

from pymodaq.control_modules.enums import DAQTypesEnum

from pathlib import Path
import shutil
import sys
import tempfile

from qtpy import QtWidgets

from pymodaq_gui.parameter.utils import iter_children_params
from pymodaq_utils.logger import set_logger, get_module_name
from pymodaq_utils.warnings import deprecation_msg
from pymodaq_gui.messenger import dialog

from pymodaq_gui.parameter import Parameter
from pymodaq_gui.parameter import ioxml

from pymodaq.utils.config import (get_set_experiment_path, get_set_overshoot_path, get_set_state_path,
                                  get_set_remote_path, get_set_roi_manager_path)
from pymodaq_gui.config import get_set_layout_path
from pymodaq_gui.managers.manager_base import ManagerBase
from pymodaq.utils.dashboard_mixin import DashboardMixin
from pymodaq.utils.managers.modules.utils import ModuleType
from pymodaq.utils.managers.modules.loader import PluginInfo, ModuleLoader

from pymodaq.control_modules.utils import ControllerStatus
from pymodaq.utils.daq_utils import copy_experiment
from pymodaq.utils.managers.experiment import utils  # noqa , to register groupemove and groupdet Parameters
from pymodaq.control_modules.daq_move import DAQ_Move
from pymodaq.control_modules.daq_viewer import DAQ_Viewer
if TYPE_CHECKING:
    from pymodaq.dashboard import DashBoard


logger = set_logger(get_module_name(__file__))

# check if experiment directory exists on the drive
experiment_path = get_set_experiment_path()


def _remove(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


@contextmanager
def replaced_by_copies(pairs: Iterable[tuple[Path, Path]]) -> Iterator[None]:
    """All or nothing: the second path of each pair (a file or a folder) replaced by a copy of the first, or removed if
    the first does not exist

    The former ones are given back if a copy, a replacement or what is done in the context fails. Meanwhile they wait
    in a folder made for this beside them, so that only names change; if one cannot be given back, it is left there, and
    the log says where.
    """
    steps: list[tuple[Path, Path]] = []  # (path, the folder where its replacement and the former one wait)
    placed: list[Path] = []
    done = False
    try:
        for origin, path in pairs:
            if origin.exists() and path.exists() and origin.samefile(path):
                continue  # 'foo' and 'Foo' where the file system ignores the case: its own copy
            waiting = Path(tempfile.mkdtemp(prefix=f'.replacing_{path.name}_', dir=path.parent))
            steps.append((path, waiting))
            if origin.exists():
                (shutil.copytree if origin.is_dir() else shutil.copy2)(origin, waiting.joinpath('new'))
        for path, waiting in steps:  # nothing was touched so far
            if path.exists():
                path.rename(waiting.joinpath('former'))
            if waiting.joinpath('new').exists():
                waiting.joinpath('new').rename(path)
                placed.append(path)
        yield
        done = True
    finally:
        for path, waiting in steps:
            former = waiting.joinpath('former')
            if not done:
                try:
                    if path in placed:  # aside, not removed: what cannot be removed does not stop the former one
                        path.rename(waiting.joinpath('new'))
                    if former.exists() or former.is_symlink():  # a relative link points nowhere from there
                        former.rename(path)
                except OSError:
                    logger.exception(f'{path} could not be given back: it is in {former}')
                    continue
            _remove(waiting)


class ExperimentManager(DashboardMixin, ManagerBase):

    params_act = [{'title': 'Actuators:', 'name': ModuleType.Actuator.value, 'type': 'groupmove'}]
    params_det = [{'title': 'Detectors:', 'name': ModuleType.Detector.value, 'type': 'groupdet'}]

    params = params_act + params_det

    entry_type = 'experiment'
    entry_extension ='.xml'
    icon_name = 'experiment'

    def __init__(self,
                 dashboard: 'DashBoard' = None):

        super().__init__(dashboard=dashboard)
        self.actuators_modules: list[DAQ_Move] = []
        self.detector_modules: list[DAQ_Viewer] = []
        self.loader: ModuleLoader = None
        self.is_loaded = False  # False as well during a loading and after a failed one
        self.load_attempted = False  # False only at startup: distinguishes a failed first load from no load yet

    ### Reimplemented Methods ####################################################
    def list_managed_entries_path(self, **kwargs_to_entry_folder) -> list[Path]:
        """Should return a list of Path objects representing managed entries.

        Example:
        --------
        [path for path in get_set_experiment_path().iterdir() if path.suffix == self.entry_extension]
        """
        entry_path = self.get_entry_folder(**kwargs_to_entry_folder)
        if not entry_path.exists():
            entry_path.mkdir(parents=True)
        if not entry_path.joinpath(f'default{self.entry_extension}').exists():
            copy_experiment()
            self.update_entry()
        return [path for path in entry_path.iterdir() if path.suffix == self.entry_extension]

    def do_things_for_new_creation(self):
        for child in self.settings.child(ModuleType.Actuator.value).children():
            child.remove()
        for child in self.settings.child(ModuleType.Detector.value).children():
            child.remove()

    def save_entries(self, entry_path: Path = None):
        """ Particular implementation to save entries for this inherited Manager """

        if entry_path is None:
            entry_path = self.entry_filepath

        ioxml.parameter_to_xml_file(
            self.settings,
            entry_path,
            overwrite=True,
        )

    def get_entry_folder(self, **kwargs_to_entry_folder) -> Path:
        """Get the folder path where the managed entries are stored."""
        return get_set_experiment_path()

    def can_execute_entry(self) -> bool:
        return self.is_dashboard_available

    def _execute_entry(self, entry: Path = None, **kwargs) -> bool:
        """ Execute the selected entry file to the dashboard and adds Control Modules specified in it

        Returns True if the entry has been applied otherwise False

        Should not be called directly, use :attr:`execute_entry` instead.
        """
        try:
            if len(self.dashboard.actuators_modules) != 0 or len(self.dashboard.detector_modules) != 0:
                ret = dialog(title=f'Warning!',
                             message=f'Are you sure you want '
                                     f'to load a new {self.entry_type.capitalize()}: {entry.stem}? \n')
                if ret:
                    # the docks are partly removed from now on: the layout must not be saved as the one of the experiment
                    self.is_loaded = False
                    self.load_attempted = True
                    self.dashboard.remove_actuators(self.dashboard.actuators_modules)
                    self.dashboard.remove_detectors(self.dashboard.detector_modules)
                    for area in self.dashboard.dockarea.tempAreas:
                        area.window().close()
                else:
                    return False

            self.is_loaded = False
            self.load_attempted = True
            plugins_sorted, plugin_list_message = self.list_control_modules_from_experiment()

            self.show_subentries(plugin_list_message, title=f'Loading Experiment: {self.entry}')

            self.dashboard.mainwindow.setVisible(False)
            for area in self.dashboard.dockarea.tempAreas:
                area.window().setVisible(False)

            logger.info(f"Loading {self.entry_type.capitalize()} file: {entry}")

            self.load_control_modules(plugins_sorted)

        except Exception as e:
            self._on_load_failed(e)
            return False

    def finalize_execute(self, modules: list[DAQ_Viewer | DAQ_Move] = None):
        self.close_subentries_display()
        name = self._executing_entry_name or self.entry
        self.dashboard.title = name
        self.dashboard.mainwindow.setWindowTitle(f"PyMoDAQ Dashboard: {self.dashboard.title}")



        self.dashboard.update_status(
            f"{self.entry_type.capitalize()} ({name}) has been loaded",
            log_type="log",
        )

        self.dashboard.modules_manager.add_modules(modules)  # trigger an update of the master list

        self.dashboard.mainwindow.setVisible(True)
        for area in self.dashboard.dockarea.tempAreas:
            area.window().setVisible(True)

        self.dashboard.update_init_tree()

        logger.info(f"{self.entry_type.capitalize()} file: {self.entry_path_from_name(name)} has been loaded")
        self.is_loaded = True
        self.set_entry_applied(True)

    def _on_load_failed(self, message: str):
        self.close_subentries_display()
        self.dashboard.mainwindow.setVisible(True)
        for area in self.dashboard.dockarea.tempAreas:
            area.window().setVisible(True)
        logger.info(message)

    def _update_entry(self, entry: Union[str, Path] = None, **kwargs):
        """ Update the Manager UI after a given entry as been selected/updated """
        if entry.exists():
            self.settings = entry
        else:

            self.settings = Parameter.create(title='Experiment', name='Preset', type='group',
                                             children=self.params)

    def setup_actions(self):
        #  nothing more than the base actions from the base class
        pass

    def connect_things(self):
        self.deleted_entry.connect(self.remove_experiment_related_files)

    def clear_related_files(self, entry: str) -> None:
        self.remove_experiment_related_files(entry)

    def related_files_copied(self, entry: str, source: str):
        return replaced_by_copies(zip(self._related_paths(source), self._related_paths(entry)))

    @staticmethod
    def _related_paths(experiment_name: str) -> list[Path]:
        """The folders and files of the other managers (and the dock layout) attached to an experiment, existing or
        not"""
        return [get_set_state_path().joinpath(experiment_name), get_set_overshoot_path().joinpath(experiment_name),
                get_set_roi_manager_path().joinpath(f'{experiment_name}.rois'),
                get_set_layout_path().joinpath(f'{experiment_name}.dock'),
                get_set_remote_path().joinpath(experiment_name)]

    @staticmethod
    def remove_experiment_related_files(experiment_name: str):
        """Remove the entries of the other managers (and the dock layout) attached to an experiment"""
        for path in ExperimentManager._related_paths(experiment_name):
            _remove(path)

    @staticmethod
    def remove_preset_related_files(preset_name: str):
        deprecation_msg('remove_preset_related_files is deprecated, use remove_experiment_related_files')
        ExperimentManager.remove_experiment_related_files(preset_name)


    @staticmethod
    def _group_plugins_by_id(plugins: list[PluginInfo]) -> list[list[PluginInfo]]:
        """Group a flat list of plugin dicts by their 'ID' key, sorted by 'status' within each group."""
        IDs = list(set(plug.id for plug in plugins))

        plugins_sorted = []
        for id in IDs:
            plug_ids: list[PluginInfo] = [plug for plug in plugins if plug.id == id]  # group plugins having the same id
            plug_ids.sort(key=lambda p: p.is_master, reverse=True)  # sort them with the fist being Master (
            plugins_sorted.append(plug_ids)
        return plugins_sorted

    def list_control_modules_from_preset(self) -> tuple[list[list[PluginInfo]], list[str]]:
        deprecation_msg('list_control_modules_from_preset is deprecated, use list_control_modules_from_experiment')
        return self.list_control_modules_from_experiment()

    def list_control_modules_from_experiment(self) -> tuple[list[list[PluginInfo]], list[str]]:
        # ################################################################

        # ##### sort plugins by IDs and within the same IDs by Master and Slave status
        plugins: list[PluginInfo] = []

        for child in (self.settings.child(ModuleType.Actuator.value).children() +
            self.settings.child(ModuleType.Detector.value).children()):

            if 'axis' in [param.name() for param in child.child('controller').children()]:
                axis_param = child.child("controller", "axis")
                axis_limits = axis_param.opts['limits']
                if isinstance(axis_limits, list):
                    axis_name = axis_param.value()
                else:
                    values = list(axis_limits.values())
                    axis_names = list(axis_limits.keys())
                    axis_name = axis_names[values.index(axis_param.value())]
            else:
                axis_name = None

            plugins.append(
                PluginInfo(
                    id = child['controller', 'controller_ID'],
                    name = child['name'],
                    class_name=child['info', 'type'],
                    type = (ModuleType.Actuator if ModuleType.Actuator.value.lower() == child.parent().name().lower()
                            else ModuleType.Detector),
                    settings=child,
                    is_master=child["controller", "controller_status"] == ControllerStatus.MASTER.value,
                    do_init=child['info', 'init'],
                    ui = child['info', 'ui'] if 'ui' in [ch.name() for ch in child.child('info').children()] else None,
                    daq_type=DAQTypesEnum[child['info', 'dim']] if 'dim' in [
                        ch.name() for ch in child.child('info').children()] else None,
                    axis_name=axis_name,
                )
            )

        plugins_sorted = self._group_plugins_by_id(plugins)

        plugin_list_message = []
        for plug_id in plugins_sorted:
            for plugin in plug_id:
                plugin_list_message.append(
                    f"Initializing {plugin.class_name} {plugin.type.value.capitalize()}:"
                    f" {plugin.name}")

        return plugins_sorted, plugin_list_message

    def load_control_modules(self, plugins_sorted: list[list[PluginInfo]]):
        """
        Load an experiment file and create the corresponding Control Modules in the Dashboard.

        Modules are created/configured/initialized one at a time by :class:`ModuleLoader`,
        which waits on each module's own signals (rather than polling) since hardware
        initialization runs asynchronously on the module's own thread.
        """
        self.actuators_modules: list[DAQ_Move] = []
        self.detector_modules: list[DAQ_Viewer] = []

        self.loader = ModuleLoader(self.dashboard.module_creator, plugins_sorted)
        self.loader.all_instruments_added.connect(self.finalize_execute)
        self.loader.load_failed.connect(self._on_load_failed)
        self.loader.module_index_init.connect(self.subentries_model.set_status)
        self.loader.start()


if __name__ == '__main__':
    from pymodaq_gui.qt_utils import mkQApp

    app = mkQApp('ExperimentManager')

    prog = ExperimentManager()
    external_ui = QtWidgets.QMainWindow()

    toolbar, menu = prog.get_external_toolbar_menu()
    external_ui.addToolBar(toolbar)
    external_ui.menuBar().addMenu(menu)

    prog.update_entry()
    prog.enable_actions(True)
    prog.mainwindow.show()
    external_ui.show()
    sys.exit(app.exec())
