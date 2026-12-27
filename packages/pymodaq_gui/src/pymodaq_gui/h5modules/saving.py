# -*- coding: utf-8 -*-
"""
Created the 15/11/2022

@author: Sebastien Weber
"""
from __future__ import annotations

import datetime
import os
from pathlib import Path

import numpy as np
from qtpy.QtCore import QObject, Signal
from qtpy import QtWidgets

from pymodaq_utils.logger import set_logger, get_module_name
from pymodaq_utils import utils
from pymodaq_utils.config import GlobalConfig as Config
from pymodaq_utils.warnings import deprecation_msg

from pymodaq_data.h5modules.backends import (
    backends_available, SaveType,
    GroupType, SWMR_CAPABLE_BACKENDS)
from pymodaq_data.h5modules import file_copy, file_naming
from pymodaq_data.h5modules.saving import H5SaverLowLevel

from pymodaq_gui.parameter import Parameter, ParameterTree
from pymodaq_gui.parameter import utils as putils
from pymodaq_gui.managers.parameter_manager import ParameterManager
from pymodaq_gui.utils.file_io import select_file


config = Config()
logger = set_logger(get_module_name(__file__))


dashboard_submodules_params = [
    {'title': 'Save 2D datas and above:', 'name': 'save_2D', 'type': 'bool', 'value': True},
    {'title': 'Save raw datas only:', 'name': 'save_raw_only', 'type': 'bool', 'value': True, 'tooltip':
        'if True, will not save extracted ROIs used to do live plotting, only raw datas will be saved'},
    {'title': 'Do Save:', 'name': 'do_save', 'type': 'bool', 'default': False, 'value': False},
    {'title': 'N saved:', 'name': 'N_saved', 'type': 'int', 'default': 0, 'value': 0, 'visible': False},
]


class H5SaverBase(H5SaverLowLevel, ParameterManager):
    """Object containing all methods in order to save datas in a *hdf5 file* with a hierarchy
    compatible with the H5Browser. The saving parameters are contained within a **Parameter**
    object: self.settings that can be displayed on a UI using the widget self.settings_tree.
    At the creation of a new file, a node group named **Raw_data** and represented by the attribute
    ``raw_group`` is created and set with a metadata attribute:

    * 'type' given by the **save_type** class parameter

    The root group of the file is then set with a few metadata:

    * 'pymodaq_version' the current pymodaq version, e.g. 1.6.2
    * 'pymodaq_data_version' the current pymodaq_data version, e.g. 0.0.1
    * 'file' the file name
    * 'date' the current date
    * 'time' the current time

    All data will then be saved under this node in various groups

    See Also
    --------
    H5Browser

    Parameters
    ----------
    h5_file: pytables hdf5 file
             object used to save all datas and metadas
    h5_file_path: str or Path
                  Signal signal represented by a float. Is emitted each time the hardware reached the target
                  position within the epsilon precision (see comon_parameters variable)
    save_type: str
       an element of the enum module attribute SaveType
       * 'scan' is used for DAQScan module and should be used for similar application
       * 'detector' is used for DAQ_Viewer module and should be used for similar application
       * 'custom' should be used for customized applications

    Attributes
    ----------

    settings: Parameter
               Parameter instance (pyqtgraph) containing all settings (could be represented using the settings_tree widget)

    settings_tree: ParameterTree
                   Widget representing as a Tree structure, all the settings defined in the class preamble variable ``params``

    """
    settings_name = 'h5saver_settings'
    params = [
        {'title': 'Save type:', 'name': 'save_type', 'type': 'list', 'limits': SaveType.names(),
         'readonly': True},
    ] + dashboard_submodules_params + [
        # Naming / current-file cluster: the most frequently touched settings (deciding
        # whether/how to start a new file), so they come before the rarer Backend/Data format
        # specifics below.
        {'title': 'custom_name?:', 'name': 'custom_name', 'type': 'bool', 'default': False,
         'value': False},
        {'title': 'Close file after scan:', 'name': 'close_after_scan', 'type': 'bool',
         'value': False,
         'tooltip': 'Automatically close the HDF5 file when a scan completes.'},
        {'title': 'Base path:', 'name': 'base_path', 'type': 'browsepath',
         'value': config('data', 'data_saving', 'h5file', 'save_path'), 'filetype': False,
         'readonly': True},
        {'title': 'Base name:', 'name': 'base_name', 'type': 'str', 'value': 'Scan',
         'readonly': True},
        {'title': 'Current scan:', 'name': 'current_scan_name', 'type': 'str', 'value': '',
         'readonly': True},
        {'title': 'Current path:', 'name': 'current_scan_path', 'type': 'text',
         'value': config('data', 'data_saving', 'h5file', 'save_path'), 'readonly': True,
         'visible': False},
        {'title': 'h5file:', 'name': 'current_h5_file', 'type': 'browsepath', 'value': '',
         'filetype': True, 'filter': 'HDF5 Files (*.h5);;All Files (*)', 'readonly': True,
         'tooltip': 'Currently active h5 file. Click the browse button to open a different one.'},
        {'title': 'Browse file content', 'name': 'show_file', 'type': 'action',
         'tip': 'Browse the content of the current HDF5 file with a H5Browser'},
        {'title': 'New file', 'name': 'new_file', 'type': 'action'},

        # Copy of the closed files: shared by all the savers of the process (see file_copy.FileCopier)
        {'title': 'Copy of the closed files:', 'name': 'copy', 'type': 'group', 'children': [
            {'title': 'Copy:', 'name': 'enabled', 'type': 'bool',
             'value': config('data', 'data_saving', 'copy', 'enabled'),
             'tooltip': 'Copy each h5 file to the destination a few seconds after its last close. '
                        'The local file is kept. These settings are shared by all the savers.'},
            {'title': 'Destination:', 'name': 'destination_path', 'type': 'browsepath',
             'value': config('data', 'data_saving', 'copy', 'destination_path'), 'filetype': False,
             'tooltip': 'Folder where the copies are written, as seen from this computer (a NAS already mounted for instance)'},
            {'title': 'Url prefix:', 'name': 'url_prefix', 'type': 'str',
             'value': config('data', 'data_saving', 'copy', 'url_prefix'),
             'tooltip': 'Not used to copy. Put before the path of a copy, relative to the base path, to build its '
                        'address for other people and programs (smb://nas/data)'},
            {'title': 'Delay (s):', 'name': 'delay', 'type': 'float',
             'value': config('data', 'data_saving', 'copy', 'delay'), 'min': 0,
             'tooltip': 'Seconds to wait after the last close of a file before copying it'},
        ]},

        # Backend/Data format: specific, rarely-touched settings, so they go last.
        {'title': 'Backend:', 'name': 'backend', 'type': 'group', 'children': [
            {'title': 'Backend type:', 'name': 'backend_type', 'type': 'list',
             'value': config('data', 'data_saving', 'backend')[0],
             'limits': backends_available},
            {'title': 'SWMR options:', 'name': 'swmr_options', 'type': 'group', 'visible': False,
             'tooltip': 'Single Writer Multiple Reader mode (only available with h5py backend)',
             'children': [
                {'title': 'Enable SWMR:', 'name': 'enable_swmr', 'type': 'bool',
                 'value': config('data', 'data_saving', 'swmr', 'enabled'),
                 'tooltip': 'Enable Single Writer Multiple Reader (h5py only)'},
                {'title': 'Flush interval:', 'name': 'flush_interval', 'type': 'int',
                 'value': config('data', 'data_saving', 'swmr', 'flush_interval'), 'min': 0,
                 'tooltip': 'Flush every N scan steps. 0 = only at end.'},
            ]},
            {'title': 'HSDS Server:', 'name': 'hsds_options', 'type': 'group', 'visible': False,
             'children': [
                {'title': 'Endpoint:', 'name': 'endpoint', 'type': 'str',
                 'value': config('data', 'data_saving', 'hsds', 'root_url'), 'readonly': False},
                {'title': 'User:', 'name': 'user', 'type': 'str',
                 'value': config('data', 'data_saving', 'hsds', 'username'), 'readonly': False},
                {'title': 'password:', 'name': 'password', 'type': 'str',
                 'value': config('data', 'data_saving', 'hsds', 'pwd'), 'readonly': False},
            ]},
        ]},
        {'title': 'Data format:', 'name': 'data_format', 'type': 'group', 'children': [
            {'title': 'Fill value:', 'name': 'fill_value', 'type': 'list',
             'limits': {'0': 0., 'nan': np.nan},
             'value': 0. if config('data', 'data_saving', 'data_type', 'fill_value')[0] == '0' else np.nan,
             'tooltip': 'Value used to pre-fill scan arrays before data is written. '
                        '"nan" is useful to distinguish unvisited points (float arrays only).'},
            {'title': 'Compression:', 'name': 'compression_options', 'type': 'group',
             'children': [
                {'title': 'Library:', 'name': 'h5comp_library', 'type': 'list',
                 'value': 'zlib', 'limits': ['zlib', 'gzip']},
                {'title': 'Level:', 'name': 'h5comp_level', 'type': 'int',
                 'value': config('data', 'data_saving', 'h5file', 'compression_level'), 'min': 0, 'max': 9},
            ]},
        ]},
    ]

    def __init__(self, save_type='scan', backend: str = None, module_name: str = None,
                 experiment_name: str = None, emit_file_events: bool = False):
        """

        Parameters
        ----------
        save_type (str): one of ['scan', 'detector', 'logger', 'custom']
        backend (str): either 'tables' for pytables backend, 'h5py' for h5py backends or 'h5pyd' for HSDS backend.
            Defaults to the first entry of config 'data_saving.backend'.
        module_name (str): the name of what saves (an extension, a control module), used in the file names (see
            :mod:`pymodaq_data.h5modules.file_naming`). Defaults to the ``base_name`` setting.
        experiment_name (str): the name of the experiment used in the folder and file names. Defaults to the
            experiment loaded in the dashboard (:class:`~pymodaq_data.h5modules.file_naming.CurrentExperiment`).
        emit_file_events (bool): True for a file of the experiment, announced to the actions of H5FileEvents (copy of
            the closed files, ...). False by default: temporary files stay unknown

        See Also
        --------
        https://github.com/HDFGroup/hsds
        """
        if backend is None:
            backend = config('data', 'data_saving', 'backend')[0]
        H5SaverLowLevel.__init__(self, save_type, backend, emit_file_events)
        ParameterManager.__init__(self)

        self.current_scan_group = None
        self.current_scan_name = None
        self._module_name = module_name
        self._experiment_name = experiment_name
        self._file_opened = False
        self._experiment_at_open = None  # experiment loaded in the dashboard when the current file was opened

        self.settings.child('save_type').setValue(self.save_type.name)

        # Apply initial SWMR visibility based on the configured backend
        self.settings.child('backend', 'swmr_options').setOpts(visible=self.is_swmr_capable)

        # The copier of the closed files is shared: show what it is currently set to
        copier = file_copy.copier
        for name, value in (('enabled', copier.enabled), ('destination_path', str(copier.destination)),
                            ('url_prefix', copier.url_prefix), ('delay', copier.delay)):
            self.settings.child('copy', name).setValue(value)
        copier.add_source_root(self.settings['base_path'])

    def show_settings(self, show=True):
        self.settings_tree.setVisible(show)

    @property
    def module_name(self) -> str:
        """The name of what saves, used in the file names, the ``base_name`` setting if none was given"""
        return self._module_name if self._module_name else self.settings['base_name']

    @module_name.setter
    def module_name(self, name: str):
        self._module_name = name

    @property
    def experiment_name(self) -> str:
        """The name of the experiment used in the folder and file names, the one loaded in the dashboard
        if none was given (None if no experiment is loaded)"""
        if self._experiment_name:
            return self._experiment_name
        return file_naming.CurrentExperiment.name()

    @experiment_name.setter
    def experiment_name(self, name: str):
        self._experiment_name = name

    def experiment_changed(self) -> bool:
        """True if another experiment was loaded in the dashboard since the current file was opened

        Then the next automatic file should be a new one, in the folder of the new experiment. Always False when
        the experiment was given to this saver (``experiment_name``) or when no file was opened yet. The file may be
        closed meanwhile (closed after a scan for instance): it must then not be reopened.
        """
        if self._experiment_name or not self._file_opened:
            return False
        return file_naming.CurrentExperiment.name() != self._experiment_at_open

    @staticmethod
    def get_params_for_save_type(type : SaveType):
        return [
            {**p, 'value': type.name} if p['name'] == 'save_type' else p for p in H5SaverBase.params
        ]
    def _check_swmr_compatibility(self, fullpathname, update_h5):
        """Check SWMR compatibility of an existing file and prompt user on mismatch.

        Returns
        -------
        tuple: (swmr_mode: bool, update_h5: bool) possibly adjusted values
        """
        swmr_mode = (self.settings['backend', 'swmr_options', 'enable_swmr']
                     and self.is_swmr_capable)

        # Only check existing files
        if update_h5 or not Path(fullpathname).is_file():
            return swmr_mode, update_h5

        # Peek at the file with h5py to check swmr_compatible attribute
        file_is_swmr = False
        try:
            import h5py
            with h5py.File(str(fullpathname), 'r') as f:
                file_is_swmr = bool(f.attrs.get('swmr_compatible', False))
        except Exception:
            return swmr_mode, update_h5

        if file_is_swmr and not swmr_mode:
            # File is SWMR but settings don't match
            ret = QtWidgets.QMessageBox.question(
                None, 'SWMR-compatible file',
                'This file was created with SWMR support.\n'
                'Do you want to switch to h5py backend and enable SWMR?',
            )
            if ret == QtWidgets.QMessageBox.StandardButton.Yes:
                self.settings.child('backend', 'backend_type').setValue('h5py')
                self.settings.child('backend', 'swmr_options', 'enable_swmr').setValue(True)
                swmr_mode = True

        elif not file_is_swmr and swmr_mode:
            # File is not SWMR but SWMR is enabled
            ret = QtWidgets.QMessageBox.question(
                None, 'File not SWMR-compatible',
                'This file was not created with SWMR support and cannot be '
                'opened in SWMR mode.\n\n'
                'Click Yes to disable SWMR and append to this file.\n'
                'Click No to create a new SWMR-compatible file instead.',
            )
            if ret == QtWidgets.QMessageBox.StandardButton.Yes:
                self.settings.child('backend', 'swmr_options', 'enable_swmr').setValue(False)
                swmr_mode = False
            else:
                update_h5 = True  # force new file creation

        return swmr_mode, update_h5

    def init_file(self,
                  update_h5=False,
                  custom_naming=False,
                  addhoc_file_path=None,
                  metadata=dict([]),
                  mode: str = 'a'):
        """Initializes a new h5 file.

        Could set the h5_file attributes as:

        * a file with a name following a template if ``custom_naming`` is ``False`` and ``addhoc_file_path`` is ``None``
        * a file within a name set using a file dialog popup if ``custom_naming`` is ``True``
        * a file with a custom name if ``addhoc_file_path`` is a ``Path`` object or a path string

        Parameters
        ----------
        update_h5: bool
            create a new h5 file with name specified by other parameters
            if false try to open an existing file and will append new data to it or just read it
        custom_naming: bool
            if True, a selection file dialog opens to set a new file name
        addhoc_file_path: Path or str
            supplied name by the user for the new file
        metadata: dict
            dictionnary with pair of key, value that should be saved as attributes of the root group
        mode: str
            valid if update_h5 is False. Then could be 'r' for readonly or 'a' to append data

        Returns
        -------
        bool
            True if new file has been created, False otherwise
        """
        templated = False
        if addhoc_file_path is None:
            if not os.path.isdir(self.settings['base_path']):
                os.mkdir(self.settings['base_path'])

            # set the filename and path
            base_name = self.settings['base_name']

            if not custom_naming:
                custom_naming = self.settings['custom_name']

            if not custom_naming:
                templated = True
                folder, current_scan_name, save_path = self.update_file_paths(update_h5)
                self.current_scan_name = current_scan_name
                self.settings.child('current_scan_name').setValue(current_scan_name)
                self.settings.child('current_scan_path').setValue(str(folder))
                self.h5_file_path = save_path.parent
                self.h5_file_name = save_path.name

            else:
                self.h5_file_name = select_file(start_path=base_name, save=True, ext='h5')
                self.h5_file_path = self.h5_file_name.parent

        else:
            if isinstance(addhoc_file_path, str):
                addhoc_file_path = Path(addhoc_file_path)
            self.h5_file_path = addhoc_file_path.parent
            self.h5_file_name = addhoc_file_path.name

        fullpathname = self.h5_file_path.joinpath(self.h5_file_name)
        self.settings.child('current_h5_file').setValue(str(fullpathname))

        swmr_mode, update_h5 = self._check_swmr_compatibility(fullpathname, update_h5)
        is_new = update_h5 or not Path(fullpathname).is_file()
        self._experiment_at_open = file_naming.CurrentExperiment.name()
        self._file_opened = True
        super().init_file(fullpathname, new_file=update_h5, metadata=metadata,
                          swmr_mode=swmr_mode, mode=mode)
        if is_new and templated:
            # the names as typed: the ones of the file name are cleaned
            self.set_attr(self.root(), 'experiment', self.experiment_name or '')
            self.set_attr(self.root(), 'module', self.module_name)

        if addhoc_file_path is not None:
            # Derive the current scan name from what already exists in the open file
            try:
                scan_index = self.get_scan_index() + 1
                current_scan_name = f'Scan{scan_index:03d}'
                self.current_scan_name = current_scan_name
                self.settings.child('current_scan_name').setValue(current_scan_name)
            except Exception:
                pass

        self.get_set_logger(self.raw_group)

        return update_h5

    def update_file_paths(self, update_h5=False):
        """Get the folder and the path of the file to use, following the templates of the configuration

        See :mod:`pymodaq_data.h5modules.file_naming` for the templates.

        Parameters
        ----------
        update_h5: bool
                   if True, the path of a new file, with the next index, is returned
                   if False, the current file is used if it exists, else the last file of the day of this
                   experiment and module

        Returns
        -------
        folder: Path
            the folder of the file
        current_scan_name: str
            the name of the next scan group, for instance Scan000
        file_path: Path
            the path of the h5 file, with its extension
        """
        try:
            base_path = self.settings['base_path']
            base_name = self.settings['base_name']
            current_scan = self.settings['current_scan_name']
            current_file = self.settings['current_h5_file']
            file_path = None
            if current_scan == '' or update_h5:
                update_h5 = True  # just started the main program so one should create a new h5
                self.file_loaded = False
            elif current_file and Path(current_file).is_file():
                file_path = Path(current_file)
            else:
                file_path = file_naming.last_file_path(base_path, self.experiment_name, self.module_name)

            if file_path is None:
                file_path = file_naming.new_file_path(base_path, self.experiment_name, self.module_name)
                next_scan_index = 0
            else:
                next_scan_index = self.get_scan_index() if self.isopen() else 0

            folder = file_path.parent
            self.settings.child('current_scan_path').setValue(str(folder))
            return folder, f'{base_name}{next_scan_index:03d}', file_path

        except Exception as e:
            logger.exception(str(e))
            raise

    @classmethod
    def find_part_in_path_and_subpath(cls, base_dir, part='', create=False, increment=True):
        """
        Find path from part time.

        =============== ============ =============================================
        **Parameters**  **Type**      **Description**
        *base_dir*      Path object   The directory to browse
        *part*          string        The date of the directory to find/create
        *create*        boolean       Indicate the creation flag of the directory
        =============== ============ =============================================

        Returns
        -------
        Path object
            found path from part
        """
        found_path = None
        if part in base_dir.parts:  # check if current year is in the given base path
            if base_dir.name == part:
                found_path = base_dir
            else:
                for ind in range(len(base_dir.parts)):
                    tmp_path = base_dir.parents[ind]
                    if tmp_path.name == part:
                        found_path = base_dir.parents[ind]
                        break
        else:  # if not check if year is in the subfolders
            subfolders_year_name = [x.name for x in base_dir.iterdir() if x.is_dir()]
            subfolders_found_path = [x for x in base_dir.iterdir() if x.is_dir()]
            if part not in subfolders_year_name:
                if increment:
                    found_path = base_dir.joinpath(part)
                else:
                    found_path = base_dir
                if create:
                    found_path.mkdir(exist_ok=True)
            else:
                ind_path = subfolders_year_name.index(part)
                found_path = subfolders_found_path[ind_path]
        return found_path

    @classmethod
    def get_day_path(cls, base_dir, curr_date=None, experiment: str = None) -> Path:
        """Return (and create if needed) the folder where the files of an experiment are saved on a given day.

        The folder follows the ``folder_template`` of the configuration (see
        :func:`pymodaq_data.h5modules.file_naming.folder_path`). The experiment defaults to the one loaded in the
        dashboard.
        """
        base_dir = Path(base_dir)
        base_dir.mkdir(parents=True, exist_ok=True)  # a note may be logged before any acquisition made the folder
        if experiment is None:
            experiment = file_naming.CurrentExperiment.name()
        return file_naming.folder_path(base_dir, experiment, curr_date, create=True)

    @classmethod
    def set_current_scan_path(cls, base_dir, base_name='Scan', update_h5=False, next_scan_index=0,
                              create_scan_folder=False,
                              create_dataset_folder=True, curr_date=None, ind_dataset=None):
        """

        Parameters
        ----------
        base_dir
        base_name
        update_h5
        next_scan_index
        create_scan_folder
        create_dataset_folder

        Returns
        -------

        """
        deprecation_msg('H5Saver.set_current_scan_path builds the layout of the files before PyMoDAQ 5.4 '
                        '(<year>/<date>/Dataset_<date>_<index>), use the functions of '
                        'pymodaq_data.h5modules.file_naming (new_file_path, folder_path)')
        base_dir = Path(base_dir)
        if curr_date is None:
            curr_date = datetime.date.today()
        year_path = cls.find_part_in_path_and_subpath(base_dir, part=str(curr_date.year), create=True)
        day_path = cls.find_part_in_path_and_subpath(year_path, part=curr_date.strftime('%Y%m%d'), create=True)
        dataset_base_name = curr_date.strftime('Dataset_%Y%m%d')
        dataset_paths = sorted([path for path in day_path.glob(dataset_base_name + "*"+".h5") if path.is_file()])

        if ind_dataset is None:
            if dataset_paths == []:

                ind_dataset = 0
            else:
                if update_h5:
                    ind_dataset = int(dataset_paths[-1].stem.partition(dataset_base_name + "_")[2]) + 1
                else:
                    ind_dataset = int(dataset_paths[-1].stem.partition(dataset_base_name + "_")[2])

        dataset_path = cls.find_part_in_path_and_subpath(day_path,
                                                         part=dataset_base_name + "_{:03d}".format(ind_dataset),
                                                         create=False, increment=True)
        scan_paths = sorted([path for path in dataset_path.glob(base_name + '*') if path.is_dir()])
        ind_scan = next_scan_index
        return dataset_path, base_name + '{:03d}'.format(ind_scan), dataset_path

    def get_last_scan(self):
        """Gets the last scan node within the h5_file and under the **raw_group**

        Returns
        -------
        scan_group: pytables group or None


        """
        return self.get_last_group(self.raw_group, GroupType['scan'])

    def get_scan_groups(self):
        return self.get_groups(self.raw_group, GroupType['scan'])

    def get_scan_index(self):
        """ return the scan group index in the "scan templating": Scan000, Scan001 as an integer
        """

        last_scan = self.get_last_scan()
        return int(last_scan.name[4:]) if last_scan is not None else 0

    def load_file(self, base_path=None, file_path=None):
        """Opens a file dialog to select a h5file saved on disk to be used

        Parameters
        ----------
        base_path
        file_path

        See Also
        --------
        :py:meth:`init_file`

        """
        if base_path is None:
            base_path = self.settings.child('base_path').value()
            if not os.path.isdir(base_path):
                base_path = None

        if file_path is None:
            file_path = select_file(base_path, save=False, ext='h5')

        if not (file_path is None or file_path == ''):
            if not isinstance(file_path, Path):
                file_path = Path(file_path)

            if 'h5' not in file_path.suffix:
                raise IOError('Invalid file type, should be a h5 file')

            self.init_file(addhoc_file_path=file_path)
            self.file_loaded = True

    def save_file(self, filename=None):
        if filename is None:
            filename = select_file(None, save=True, ext='h5')
        if filename != '':
            super().save_file_as(filename)

    def value_changed(self, param):
        if param.name() == 'current_h5_file':
            # Also fires when init_file()/create_new_file() set this param to reflect the file
            # they just opened/created -- only act when the value actually points somewhere
            # else, i.e. the user just picked a new file via the browsepath's browse button.
            new_path = param.value()
            current_path = (str(self.h5_file_path.joinpath(self.h5_file_name))
                            if self.h5_file_path is not None and self.h5_file_name is not None else None)
            if new_path and new_path != current_path:
                self.open_file_dialog_result(new_path)

        elif param.parent() is not None and param.parent().name() == 'copy':
            file_copy.copier.configure(enabled=self.settings['copy', 'enabled'],
                                       destination=self.settings['copy', 'destination_path'],
                                       url_prefix=self.settings['copy', 'url_prefix'],
                                       delay=self.settings['copy', 'delay'])

        elif param.name() == 'base_path':
            file_copy.copier.add_source_root(param.value())
            try:
                if not os.path.isdir(param.value()):
                    os.mkdir(param.value())
            except Exception as e:
                self.update_status(f"The base path couldn't be set, please check your options: {str(e)}")

        elif param.name() in putils.iter_children(self.settings.child('data_format', 'compression_options'), []):
            compression = self.settings.child('data_format', 'compression_options', 'h5comp_library').value()
            compression_opts = self.settings.child('data_format', 'compression_options', 'h5comp_level').value()
            self.define_compression(compression, compression_opts)

        elif param.name() == 'backend_type':
            new_backend = param.value()
            swmr_capable = new_backend in SWMR_CAPABLE_BACKENDS
            self.settings.child('backend', 'swmr_options').setOpts(visible=swmr_capable)
            if not swmr_capable and self.settings['backend', 'swmr_options', 'enable_swmr']:
                self.settings.child('backend', 'swmr_options', 'enable_swmr').setValue(False)
                self.update_status('SWMR is only supported with h5py backend, disabling.')
            self.set_backend(new_backend)

    def update_status(self, status):
        logger.warning(status)

    @property
    def fill_value(self) -> float:
        return self.settings['data_format', 'fill_value']

    @fill_value.setter
    def fill_value(self, value: float):
        # Guard against calls made before ParameterManager.__init__ has run
        if not hasattr(self, 'settings'):
            return
        val = np.nan if (isinstance(value, float) and np.isnan(value)) else 0.
        self.settings.child('data_format', 'fill_value').setValue(val)


class H5Saver(H5SaverBase, QObject):
    """
    status_sig: Signal
                emits a signal of type Threadcommand in order to senf log information to a main UI
    new_file_sig: Signal
                  emitted to let the program know when the user pressed the new file button on the UI
    file_changed_sig: Signal
                      emits a str (file path) whenever the active h5 file changes (browse, new, reopen)
    """

    status_sig = Signal(utils.ThreadCommand)
    new_file_sig = Signal()
    file_changed_sig = Signal(str)

    def __init__(self, *args, **kwargs):
        """

        Parameters
        ----------
        args
        kwargs
        """
        QObject.__init__(self)
        H5SaverBase.__init__(self, *args, **kwargs)

        # methods, not lambdas: a lambda connected to a Parameter would keep this object alive
        self.settings.child('new_file').sigActivated.connect(self._emit_new_file)
        self.settings.child('show_file').sigActivated.connect(self._show_file_content)

    def _emit_new_file(self):
        self.new_file_sig.emit()

    def _show_file_content(self):
        self.show_file_content()

    def close(self):
        self.close_file()

    def open_file_dialog_result(self, file_path: str):
        """Open the h5 file the user just picked via the 'current_h5_file' browsepath's
        browse button (not named open_file: that name is already the inherited low-level
        H5Backend.open_file(fullpathname, mode, ...))."""
        try:
            # Close current file if open
            if self.isopen():
                self.close_file()
            # Open the selected file
            self.init_file(addhoc_file_path=file_path)
            logger.info(f"Opened h5 file: {file_path}")
            self.file_changed_sig.emit(file_path)
        except Exception as e:
            logger.error(f"Could not open file {file_path}: {e}")
            QtWidgets.QMessageBox.warning(
                None, "Error",
                f"Could not open file:\n{file_path}\n\nError: {e}",
            )

    def show_file_content(self):
        from pymodaq_gui.utils.widgets.window import make_window
        from pymodaq_gui.utils.shared_ui import SharedUI
        from pymodaq_gui.h5modules import browsing
        win, area = make_window(area=False, title='H5Browser')

        if not self.isopen():
            if self.h5_file_path is not None and self.h5_file_name is not None:
                full_path = self.h5_file_path / self.h5_file_name
                if full_path.exists():
                    self.analysis_prog = browsing.H5Browser(
                        win, h5file_path=full_path, backend=self.backend)
                else:
                    logger.warning('The h5 file does not exist')
            else:
                logger.warning('The h5 file path has not been defined yet')
        else:
            self.flush()
            self.analysis_prog = browsing.H5Browser(
                win, h5file=self.h5file, backend=self.backend)
        self.shared_ui = SharedUI(win)
        self.shared_ui.affect_application(self.analysis_prog)

        self.shared_ui.show()


