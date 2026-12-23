# -*- coding: utf-8 -*-
"""
Created the 15/11/2022

@author: Sebastien Weber
"""
import copy
import datetime
import enum

from dateutil import parser
from numbers import Number
import os
from pathlib import Path
from typing import Union, Iterable, Optional


import numpy as np

from pymodaq_utils.logger import set_logger, get_module_name

from pymodaq_utils import utils
from pymodaq_utils.config import GlobalConfig as Config
from pymodaq_data.data import DataDim, DataToExport, Axis, DataWithAxes
from pymodaq_utils.enums import BaseEnum, enum_checker
from pymodaq_utils.warnings import deprecation_msg


from .backends import (H5Backend, backends_available, SaveType, InvalidSave, InvalidExport,
                       Node, GroupType, InvalidDataDimension, InvalidScanType,
                       GROUP, VLARRAY, EARRAY, snapshot_path)
from .note_events import NoteInfo
from . import browsing


config = Config()
logger = set_logger(get_module_name(__file__))

LOGGER_NAME = 'Logger'  # the enlargeable array of strings of the raw group, see H5SaverLowLevel.get_set_logger
LOGGER_TIME_NAME = 'Logger_time'  # its time axis, see H5SaverLowLevel.get_set_logger_time


class FileType(BaseEnum):
    detector = 0
    actuator = 1
    axis = 2
    scan = 3
    

class DataType(BaseEnum):
    data = 'Data'
    axis = 'Axis'
    live_scan = 'Live'
    external_h5 = 'ExtData'
    strings = 'Strings'
    bkg = 'Bkg'
    data_enlargeable = 'EnlData'
    error = 'ErrorBar'


class H5SaverLowLevel(H5Backend):
    """Object containing basic methods in order to structure and interact with a h5file compatible
    with the h5browser

    See Also
    --------
    H5Browser

    Attributes
    ----------
    h5_file: pytables hdf5 file
        object used to save all datas and metadas
    h5_file_path: str or Path
        The file path
    """

    def __init__(self, save_type: SaveType = 'scan', backend: str = None, emit_file_events: bool = False):
        if backend is None:
            backend = config('data', 'data_saving', 'backend')[0]
        H5Backend.__init__(self, backend, emit_file_events)

        self.save_type = enum_checker(SaveType, save_type)

        self.h5_file_path = None
        self.h5_file_name = None
        self.file_loaded = False

        self._current_group = None
        self._raw_group: Union[GROUP, str] = '/RawData'
        self._logger_array = None

        self._flush_interval = 0
        self._write_count = 0
        fill_str = config('data', 'data_saving', 'data_type', 'fill_value')[0]
        self.fill_value: float = np.nan if fill_str == 'nan' else float(fill_str)

    @classmethod
    def from_file(cls, path: Union[Path, str], save_type: SaveType = 'scan',
                  new_file: bool = False, metadata: dict = None,
                  swmr_mode: bool = False,
                  mode='a') -> 'H5SaverLowLevel':
        """Create and initialise an H5SaverLowLevel from a file path.

        Convenience factory that combines the constructor and :meth:`init_file`
        call into a single expression.

        Parameters
        ----------
        path: Path or str
            Full path to the HDF5 file.
        save_type: SaveType
            Type label stored in the file (default ``'scan'``).
        new_file: bool
            If ``True`` a new file is created, otherwise the existing file is
            opened for appending.
        metadata: dict or None
            Extra attributes written to the raw-data group on creation.
        swmr_mode: bool
            If True, prepare the file for SWMR (h5py backend only)
        mode: str
            valid if new_file is False. Then could be 'r' for readonly or 'a' to append data


        Returns
        -------
        H5SaverLowLevel
            A fully initialised instance ready for reading/writing.
        """
        h5saver = cls(save_type)
        h5saver.init_file(file_name=Path(path),
                          new_file=new_file,
                          metadata=metadata,
                          swmr_mode=swmr_mode,
                          mode=mode)
        return h5saver

    def set_swmr_flush_interval(self, interval: int):
        """Set how often to flush data for SWMR readers.

        Parameters
        ----------
        interval: int
            0 = flush only at end, N = every N writes
        """
        self._flush_interval = interval
        self._write_count = 0

    def tick_flush(self):
        """Increment the write counter and flush if the interval is reached.

        No-op if SWMR is not active or flush interval is 0.
        To be called by data savers after each logical data write.
        """
        if not self.is_swmr_active or self._flush_interval <= 0:
            return
        self._write_count += 1
        if self._write_count % self._flush_interval == 0:
            self.flush()

    @property
    def raw_group(self):
        return self._raw_group

    @property
    def h5_file(self):
        return self._h5file

    def init_file(self, file_name: Path, raw_group_name='RawData',
                  new_file=False,
                  metadata: dict = None,
                  swmr_mode: bool = False,
                  mode: str = 'a'):
        """Initializes a new h5 file,

        Should have an extension with h5 in it.

        Parameters
        ----------
        file_name: Path
            a complete Path pointing to a h5 file
        raw_group_name: str
            Base node name
        new_file: bool
            If True create a new file, otherwise append to a potential existing one
        metadata: dict
            A dictionary to be saved as attributes
        swmr_mode: bool
            If True, prepare the file for SWMR (h5py backend only)
        mode: str
            valid if new_file is False. Then could be 'r' for readonly or 'a' to append data. In read mode the file
            given is opened as is (a FileNotFoundError is raised if it does not exist)

        Returns
        -------
        bool
            True if new file has been created, False otherwise
        """
        datetime_now = datetime.datetime.now().astimezone()  # timezone aware: the instant stays unambiguous

        if file_name is not None and isinstance(file_name, Path):
            if mode == 'r' and not new_file:
                # a file opened for reading is the one given: it is neither renamed (a .hdf5 file is not its .h5
                # sibling) nor created if it does not exist
                if not file_name.is_file():
                    raise FileNotFoundError(f'The file {file_name} does not exist, it cannot be opened for reading')
                self.h5_file_name = file_name.name
            elif 'h5' not in file_name.suffix:
                self.h5_file_name = file_name.stem + ".h5"
            else:
                self.h5_file_name = file_name.name
            self.h5_file_path = file_name.parent
            fullpath = self.h5_file_path.joinpath(self.h5_file_name)
            if not fullpath.is_file():
                new_file = True
            elif swmr_mode and not new_file and self.is_swmr_capable:
                # SWMR requires the file to have been created with libver='latest'
                # (superblock v3+). Check for the marker attribute.
                try:
                    with self.h5_library.File(str(fullpath), 'r') as tmp:
                        if not tmp.attrs.get('swmr_compatible', False):
                            logger.info('Existing file is not SWMR-compatible, '
                                        'creating a new file')
                            new_file = True
                except Exception:
                    new_file = True

        else:
            return

        self.close_file()
        self.open_file(self.h5_file_path.joinpath(self.h5_file_name), 'w' if new_file else mode,
                       title='PyMoDAQ file', swmr_mode=swmr_mode)

        self._raw_group = self.get_set_group(self.root(), raw_group_name, title='Data from PyMoDAQ modules')
        self.get_set_logger(self._raw_group)

        if new_file:
            self._raw_group.attrs['type'] = self.save_type.name  # first possibility to set a node attribute
            self.root().set_attr('file', self.h5_file_name)  # second possibility

            self.set_attr(self.root(), 'date', datetime_now.date().isoformat())
            self.set_attr(self.root(), 'time', datetime_now.timetz().isoformat())  # with the UTC offset

            if metadata is not None:
                for metadata_key in metadata:
                    self._raw_group.attrs[metadata_key] = metadata[metadata_key]

    def finalize_swmr(self, keep_open=False):
        """Extends H5Backend.finalize_swmr: when keep_open, the file reopened by the
        base implementation is a new h5py file object, so raw_group (cached by
        init_file, used by every saver as the root to resolve nodes from) would
        otherwise keep pointing at a now-closed file and break the next get_set_node.

        Only read raw_group at all when a refresh will actually be needed
        (keep_open and SWMR was active, checked *before* the base implementation
        runs, since it always clears _swmr_enabled): close_file/finalize_swmr are
        routinely called on an already-closed file (e.g. init_file calls
        close_file defensively first) or with a backend that never activates SWMR
        (tables), and raw_group would then be a stale reference from a previous
        session - reading .path off of it raises on tables (ClosedNodeError)
        instead of returning None the way h5py does.

        Parameters
        ----------
        keep_open : bool
            Passed through to H5Backend.finalize_swmr; see there.
        """
        needs_refresh = keep_open and self._swmr_enabled
        raw_group_path = snapshot_path(getattr(self, '_raw_group', None)) if needs_refresh else None
        super().finalize_swmr(keep_open=keep_open)
        if needs_refresh and raw_group_path is not None:
            self._raw_group = self.get_node(raw_group_path)

    def save_file(self, filename=None):
        if isinstance(filename, str) or isinstance(filename, Path) and filename != '':
            file_path = Path(filename)
            if str(file_path) != '':
                super().save_file_as(filename)

    def get_set_logger(self, where: Node = None) -> VLARRAY:
        """ Retrieve or create (if absent) a logger enlargeable array to store logs
        Get attributed to the class attribute ``logger_array``
        Parameters
        ----------
        where: node
               location within the tree where to save or retrieve the array

        Returns
        -------
        vlarray
            enlargeable array accepting strings as elements
        """
        if where is None:
            where = self.raw_group
        if isinstance(where, Node):
            where = where.node
        logger = LOGGER_NAME
        self._logger_where = where
        if logger not in list(self.get_children(where)):
            # check if logger node exist
            self._logger_array = self.add_string_array(where, logger)
            self._logger_array.attrs['type'] = 'log'
        else:
            self._logger_array = self.get_node(where, name=logger)
        return self._logger_array

    def add_log(self, msg, time: Optional[float] = None):
        """Append an ordinary log entry, with its time in the time axis of the logger (see
        :meth:`get_set_logger_time`), so every entry of the logger has a time

        Parameters
        ----------
        msg: str
            The text of the log entry
        time: float, optional
            Time of the entry in seconds since the epoch (UTC), now by default
        """
        if time is None:
            time = datetime.datetime.now(datetime.timezone.utc).timestamp()
        where = getattr(self, '_logger_where', None)
        logger_array = self.get_set_logger(where)
        time_array = self._get_logger_time_if_possible(where)
        logger_array.append(msg)
        if time_array is not None:
            time_array.append(np.array([time]))

    def _get_logger_time_if_possible(self, where: Node = None) -> Optional[EARRAY]:
        """The time axis of the logger, None if it does not exist and cannot be created: no dataset can be
        created once SWMR is active. The entry is then written without its time (the time of a note is also in its
        JSON text), and the axis is completed with NaN if the file is opened again later"""
        if self.is_swmr_active:
            group = self.raw_group if where is None else where
            group = group.node if isinstance(group, Node) else group
            if LOGGER_TIME_NAME not in list(self.get_children(group)):
                return None
        return self.get_set_logger_time(where)

    def get_set_logger_time(self, where: Node = None) -> EARRAY:
        """ Retrieve or create (if absent) the time axis of the logger array

        It is an enlargeable array of floats, next to the logger array, that holds the time of each entry (see
        :meth:`add_note`) in seconds since the epoch (UTC). If the logger array already holds entries without time (a
        file written by an older version), they get NaN.

        Parameters
        ----------
        where: node
            location of the logger array, the raw group by default

        Returns
        -------
        EARRAY
            enlargeable array of floats, of the same length as the logger array
        """
        if where is None:
            where = self.raw_group
        if isinstance(where, Node):
            where = where.node
        if LOGGER_TIME_NAME not in list(self.get_children(where)):
            array = self.add_array(where, LOGGER_TIME_NAME, DataType['axis'], array_type=np.float64,
                                   enlargeable=True, data_dimension=DataDim['Data1D'],
                                   title='time of the entries of the Logger',
                                   metadata=dict(label='time', units='s', index=0, offset=0., scaling=1.,
                                                 distribution='spread', spread_order=0, size=0,
                                                 origin='seconds since the epoch (UTC)',
                                                 axis_of=LOGGER_NAME))
            n_without_time = len(self.get_set_logger(where))
            if n_without_time > 0:
                array.append(np.full((n_without_time,), np.nan), expand=False)  # one value per old entry
        else:
            array = self.get_node(where, name=LOGGER_TIME_NAME)
            n_missing = len(self.get_set_logger(where)) - len(array)
            if n_missing > 0:  # entries written without their time (interrupted write, older version): no time known
                array.append(np.full((n_missing,), np.nan), expand=False)
        return array

    def add_note(self, note: NoteInfo):
        """ Add a note of the experimenter to the logger array, with its time in the time axis of the logger

        The note is one entry of the logger array, a JSON text (see :meth:`NoteInfo.to_json`), and its time, in seconds
        since the epoch (UTC), is added at the same position of the time axis of the logger (see
        :meth:`get_set_logger_time`). Both arrays are created if they are absent.

        Parameters
        ----------
        note: NoteInfo
            The note to write
        """
        previous = (getattr(self, '_logger_where', None), getattr(self, '_logger_array', None))
        try:
            logger_array = self.get_set_logger()
            time_array = self._get_logger_time_if_possible()
            logger_array.append(note.to_json())
            if time_array is not None:
                time_array.append(np.array([note.epoch]))
        finally:  # a note goes to the raw group, whatever group the next ordinary log entry was set to
            self._logger_where, self._logger_array = previous

    def add_string_array(self, where, name, title='', metadata=dict([])):
        array = self.create_vlarray(where, name, dtype='string', title=title)
        array.attrs['shape'] = (0,)
        array.attrs['data_type'] = 'strings'

        for metadat in metadata:
            array.attrs[metadat] = metadata[metadat]
        return array
    
    def add_array(self, where: Union[GROUP, str], name: str, data_type: DataType, array_to_save: np.ndarray = None,
                  data_shape: tuple = None, array_type: np.dtype = None, fill_value=None, data_dimension: DataDim = None,
                  scan_shape: tuple = tuple([]), add_scan_dim=False, enlargeable: bool = False,
                  title: str = '', metadata=dict([])):

        """save data arrays on the hdf5 file together with metadata

        Parameters
        ----------
        where: GROUP
            node where to save the array
        name: str
            name of the array in the hdf5 file
        data_type: DataType
            mandatory so that the h5Browser can interpret correctly the array
        data_shape: Iterable
            the shape of the array to save, mandatory if array_to_save is None
        data_dimension: DataDim
            The data's dimension
        scan_shape: Iterable
            the shape of the scan dimensions
        title: str
            the title attribute of the array node
        array_to_save: ndarray or None
            data to be saved in the array. If None, array_type and data_shape should be specified in order to init
            correctly the memory
        array_type: np.dtype or numpy types
            eg np.float, np.int32 ...
        fill_value: float or int
            value to be used to fill the array if array_to_save is None
        enlargeable: bool
            if False, data are saved as a CARRAY, otherwise as a EARRAY (for ragged data, see add_string_array)
        metadata: dict
            dictionnary whose keys will be saved as the array attributes
        add_scan_dim: bool
            if True, the scan axes dimension (scan_shape iterable) is prepended to the array shape on the hdf5
            In that case, the array is usually initialized as zero and further populated

        Returns
        -------
        CARRAY or EARRAY

        See Also
        --------
        add_data, add_string_array
        """
        if array_type is None:
            if array_to_save is None:
                array_type = config('data', 'data_saving', 'data_type', 'dynamic')[0]
            else:
                array_type = array_to_save.dtype

        data_type = enum_checker(DataType, data_type)
        data_dimension = enum_checker(DataDim, data_dimension)

        if enlargeable:
            # if data_shape == (1,):
            #     data_shape = None
            array = self.create_earray(where, utils.capitalize(name), dtype=np.dtype(array_type),
                                       data_shape=data_shape, title=title)
        else:
            if add_scan_dim:  # means it is an array initialization to zero
                shape = list(scan_shape[:])
                if not(len(data_shape) == 1 and data_shape[0] == 1):  # means data are not ndarrays of scalars
                    shape.extend(data_shape)
                if array_to_save is None:
                    fill_value = self.fill_value if fill_value is None else fill_value
                    array_to_save = np.full(shape, fill_value, dtype=np.dtype(array_type))

            array = self.create_carray(where, utils.capitalize(name), obj=array_to_save, title=title)
        self.set_attr(array, 'data_type', data_type.name)
        self.set_attr(array, 'data_dimension', data_dimension.name)

        for metadat in metadata:
            self.set_attr(array, metadat, metadata[metadat])
        return array

    def get_set_group(self, where, name, title='', **kwargs):
        """Get the group located at where if it exists otherwise creates it

        This also set the _current_group property
        """

        self._current_group = super().get_set_group(where, name, title, **kwargs)
        return self._current_group

    def get_groups(self, where: Union[str, GROUP], group_type: Union[str, GroupType, BaseEnum]):
        """Get all groups hanging from a Group and of a certain type"""
        groups = []
        if isinstance(group_type, enum.Enum):
            group_type = group_type.name
        for node_name in list(self.get_children(where)):
            group = self.get_node(where, node_name)
            if 'type' in group.attrs and group.attrs['type'].lower() == group_type.lower():
                groups.append(group)
        return groups

    def get_last_group(self, where: GROUP, group_type: Union[str, GroupType, enum.Enum]):
        groups = self.get_groups(where, group_type)
        if len(groups) != 0:
            return groups[-1]
        else:
            return None

    def get_node_from_attribute_match(self, where, attr_name, attr_value):
        """Get a Node starting from a given node (Group) matching a pair of node attribute name and value"""
        for node in self.walk_nodes(where):
            if attr_name in node.attrs and node.attrs[attr_name] == attr_value:
                return node

    def get_node_from_title(self, where, title: str):
        """Get a Node starting from a given node (Group) matching the given title"""
        return self.get_node_from_attribute_match(where, 'TITLE', title)

    def add_data_group(self, where, data_dim: DataDim, title='', settings_as_xml='', metadata=None,
                       group_name: str = None):
        """Creates a group node at given location in the tree

        Parameters
        ----------
        where: group node
               where to create data group
        data_dim: DataDim
            the dimensionality of the data group
        title: str, optional
               a title for this node, will be saved as metadata
        settings_as_xml: str, optional
                         XML string created from a Parameter object to be saved as metadata
        metadata: dict, optional
                  will be saved as a new metadata attribute with name: key and value: dict value
        group_name: str, optional
            the name of the group to create if None, the name of the DataDim enum is used (default)

        Returns
        -------
        group: group node

        See Also
        --------
        :py:meth:`add_group`
        """
        data_dim = enum_checker(DataDim, data_dim)
        if group_name is None:
            group_name = data_dim.name
        if metadata is None:
            metadata = {}

        metadata.update(settings=settings_as_xml)
        group = self.add_group(group_name, GroupType.data, where, title, metadata)
        return group

    def add_incremental_group(self, group_type: Union[str, GroupType, enum.Enum], where, title='', settings_as_xml='',
                              metadata=None):
        """
        Add a node in the h5 file tree of the group type with an increment in the given name
        Parameters
        ----------
        group_type: str or GroupType enum
            one of the possible values of **group_types**
        where: str or node
            parent node where to create the new group
        title: str
            node title
        settings_as_xml: str
            XML string containing Parameter representation
        metadata: dict
            extra metadata to be saved with this new group node

        Returns
        -------
        node: newly created group node
        """
        if metadata is None:
            metadata = {}
        if isinstance(group_type, enum.Enum):
            group_type = group_type.name

        nodes = [name for name in self.get_children(self.get_node(where))]
        nodes_tmp = []
        for node in nodes:
            if utils.capitalize(group_type.lower()) in node:
                nodes_tmp.append(node)
        nodes_tmp.sort()
        if len(nodes_tmp) == 0:
            ind_group = -1
        else:
            ind_group = int(nodes_tmp[-1][-3:])
        group = self.get_set_group(where, f'{utils.capitalize(group_type.lower())}{ind_group + 1:03d}', title)
        self.set_attr(group, 'settings', settings_as_xml)
        if group_type.lower() != 'ch':
            self.set_attr(group, 'type', group_type.lower())
        else:
            self.set_attr(group, 'type', '')
        for metadat in metadata:
            self.set_attr(group, metadat, metadata[metadat])
        return group

    def add_act_group(self, where, title='', settings_as_xml='', metadata=None):
        """
        Add a new group of type detector
        See Also
        -------
        add_incremental_group
        """
        if metadata is None:
            metadata = {}
        group = self.add_incremental_group('actuator', where, title, settings_as_xml, metadata)
        return group

    def add_det_group(self, where, title='', settings_as_xml='', metadata=None):
        """
        Add a new group of type detector
        See Also
        -------
        add_incremental_group
        """
        if metadata is None:
            metadata = {}
        group = self.add_incremental_group('detector', where, title, settings_as_xml, metadata)
        return group

    def add_generic_group(self, where='/RawData', title='', settings_as_xml='', metadata=None,
                          group_type=GroupType.scan):
        """Add a new group of type given by the input argument group_type

        At creation adds the attributes description to be used elsewhere

        See Also
        -------
        add_incremental_group
        """
        if metadata is None:
            metadata = {}
        metadata.update(dict(description=''))
        group = self.add_incremental_group(group_type, where, title, settings_as_xml, metadata)
        return group

    def add_scan_group(self, where='/RawData', title='', settings_as_xml='', metadata=None):
        """Add a new group of type scan

        deprecated, use add_generic_group with a group type as GroupType.scan
        """
        if metadata is None:
            metadata = {}
        metadata.update(dict(description=''))
        group = self.add_generic_group(where, title, settings_as_xml, metadata, group_type=GroupType.scan)
        return group

    def add_ch_group(self, where, title='', settings_as_xml='', metadata=None):
        """
        Add a new group of type channel
        See Also
        -------
        add_incremental_group
        """
        if metadata is None:
            metadata = {}
        group = self.add_incremental_group('ch', where, title, settings_as_xml, metadata)
        return group


    def add_move_group(self, where, title='', settings_as_xml='', metadata=None):
        """
        Add a new group of type actuator
        See Also
        -------
        add_incremental_group
        """
        if metadata is None:
            metadata = {}
        group = self.add_incremental_group('actuator', where, title, settings_as_xml, metadata)
        return group


