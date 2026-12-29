# -*- coding: utf-8 -*-
"""
Created the 21/11/2022

@author: Sebastien Weber
"""
from __future__ import annotations

from dataclasses import dataclass, field

from time import time
from typing import Union, List, Tuple, Iterable, Optional
from pathlib import Path

import numpy as np

from pymodaq_utils.abstract import ABCMeta, abstract_attribute
from pymodaq_utils.enums import enum_checker
from pymodaq_utils.warnings import deprecation_msg
from pymodaq_data.data import (Axis, DataDim, DataWithAxes, DataToExport, DataDistribution,
                               DataDimError, squeeze)
from .saving import DataType, H5SaverLowLevel
from .backends import GROUP, CARRAY, Node, EARRAY, NodeError, GroupType  # noqa: F401
from pymodaq_utils.utils import capitalize
from pymodaq_utils.logger import set_logger, get_module_name
from pymodaq_data.h5modules.saving import SaveType
from .. import DataToExport, DataDistribution

logger = set_logger(get_module_name(__file__))

SPECIAL_GROUP_NAMES = dict(nav_axes='NavAxes')


class AxisError(Exception):
    pass


@dataclass
class DataBundle:
    """Convenience class to hold data to be saved or plotted"""
    dte: DataToExport
    node: str = None
    settings: str = ''  # deprecated and ignored: settings are written when the group is created
    indexes: list[int] = None  # indexes within an eventual Extended array (see DAQ_Scan)
    axis_values: list[float | np.ndarray] = None  # axis values within an eventual Enlargeable array (see Optimizers)
    distribution: DataDistribution = field(
        default_factory=lambda: DataDistribution.uniform
    )  # type of data to be saved
    save_index: int = 0  # an index to know what step in the saving process we're in (see DAQ_Scan)



class DataManagement(metaclass=ABCMeta):
    """Base abstract class to be used for all specialized object saving and loading data to/from a h5file

    Attributes
    ----------
    data_type: DataType
        The enum for this type of data, here abstract and should be redefined
    """
    data_type: DataType = abstract_attribute()
    _h5saver: H5SaverLowLevel = abstract_attribute()

    @classmethod
    def _format_node_name(cls, ind: int) -> str:
        """ Format the saved node following the data_type attribute and an integer index

        Parameters
        ----------
        ind: int

        Returns
        -------
        str: the future name of the node
        """
        return f'{capitalize(cls.data_type.value)}{ind:02d}'

    @property
    def raw_group(self) -> Node:
        """ Get the base RawGroup where raw data should be saved"""
        return self._h5saver.raw_group

    def __getattr__(self, item):
        """ Allows to call attributes of the underlying H5Saver object"""

        if hasattr(self._h5saver, item):
            return getattr(self._h5saver, item)
        else:
            raise AttributeError(item)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close_file()

    def close_file(self):
        self._h5saver.flush()
        self._h5saver.close_file()

    def close(self):
        self.close_file()

    def _get_next_node_name(self, where: Union[str, Node]) -> str:
        """Get the formatted next node name given the ones already saved

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself

        Returns
        -------
        str: the future name of the node
        """
        return self._format_node_name(self._get_next_data_type_index_in_group(where))

    def get_last_node_name(self, where: Union[str, Node]) -> Union[str, None]:
        """Get the last node name among the ones already saved

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself

        Returns
        -------
        str: the name of the last saved node or None if none saved
        """
        index = self._get_next_data_type_index_in_group(where) - 1
        if index == -1:
            return None
        else:
            return self._format_node_name(index)

    def get_node_from_index(self, where: Union[str, Node], index: int) -> Node:
        return self._h5saver.get_node(where, self._format_node_name(index))

    def get_index_from_node_name(self, where: Union[str, Node]):
        node = self._h5saver.get_node(where)
        try:
            index = int(node.name.split(self.data_type.value)[1])
        except IndexError:
            return None
        return index

    def _get_next_data_type_index_in_group(self, where: Union[Node, str]) -> int:
        """Check how much node with a given data_type are already present within the GROUP where
        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself

        Returns
        -------
        int: the next available integer to index the node name
        """
        ind = 0
        for node in self._h5saver.walk_nodes(where):
            if 'data_type' in node.attrs:
                if node.attrs['data_type'] == self.data_type.name:
                    ind += 1
        return ind

    def _is_node_of_data_type(self, where: Union[str, Node]) -> bool:
        """Check if a given node is of the data_type of the real class implementation
        
        eg 'axis' for the AxisSaverLoader
        
        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself

        Returns
        -------
        bool
        """
        node = self._get_node(where)
        return 'data_type' in node.attrs and node.attrs['data_type'] == self.data_type

    def _get_node(self, where: Union[str, Node]) -> Node:
        """Utility method to get a node from a node or a string"""
        return self._h5saver.get_node(where)

    def _get_nodes(self, where: Union[str, Node]) -> List[Node]:
        """Get Nodes hanging from where including where

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself

        Returns
        -------
        List[Node]
        """
        node = self._get_node(where)
        if isinstance(node, GROUP):
            return [child_node for child_node in self._h5saver.walk_nodes(node)]
        else:
            return [node]

    def _get_nodes_from_data_type(self, where: Union[str, Node]) -> List[Node]:
        """Get the node list hanging from a parent and having the same data type as self
        
        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node

        Returns
        -------
        list of Nodes
        """
        node = self._get_node(where)
        if isinstance(node, GROUP):
            parent_node = node
        else:
            parent_node = node.parent_node

        nodes = []
        for child_node in self._h5saver.walk_nodes(parent_node):
            if self._is_node_of_data_type(child_node):
                nodes.append(child_node)
        return nodes


#: attributes written by PyMoDAQ on an axis node; any other attribute is an extra attribute of the Axis
AXIS_NODE_ATTRIBUTES = ('TITLE', 'CLASS', 'VERSION', 'backend', 'data_dimension', 'data_type',
                        'distribution', 'dtype', 'subdtype', 'shape', 'size', 'EXTDIM', 'path',
                        'timestamp', 'label', 'units', 'index', 'offset', 'scaling',
                        'spread_order')


class AxisSaverLoader(DataManagement):
    """Specialized Object to save and load Axis object to and from a h5file

    Parameters
    ----------
    h5saver: H5SaverLowLevel

    Attributes
    ----------
    data_type: DataType
        The enum for this type of data, here 'axis'
    """
    data_type = DataType['axis']

    def __init__(self, h5saver: H5SaverLowLevel):
        self._h5saver = h5saver
        self.data_type = enum_checker(DataType, self.data_type)

    def add_axis(self, where: Union[Node, str], axis: Axis, enlargeable=False):
        """Write Axis info at a given position within a h5 file

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself
        axis: Axis
            the Axis object to add as a node in the h5file
        enlargeable: bool
            Specify if the underlying array will be enlargebale
        """
        metadata = dict(size=axis.size, label=axis.label, units=axis.units,
                        index=axis.index, offset=axis.offset, scaling=axis.scaling,
                        distribution='uniform' if axis.is_axis_linear() else 'spread',
                        spread_order=axis.spread_order)
        for name in axis.extra_attributes:
            metadata[name] = getattr(axis, name)
        array = self._h5saver.add_array(where, self._get_next_node_name(where), self.data_type, title=axis.label,
                                        array_to_save=axis.get_data(), data_dimension=DataDim['Data1D'],
                                        enlargeable=enlargeable, metadata=metadata)
        return array

    def load_axis(self, where: Union[Node, str]) -> Axis:
        """create an Axis object from the data and metadata at a given node if of data_type: 'axis

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself

        Returns
        -------
        Axis
        """
        axis_node = self._get_node(where)
        if not self._is_node_of_data_type(axis_node):
            raise AxisError(f'Could not create an Axis object from this node: {axis_node}')
        extra_attributes = axis_node.attrs.to_dict()
        for name in AXIS_NODE_ATTRIBUTES:
            extra_attributes.pop(name, None)
        return Axis(label=axis_node.attrs['label'], units=axis_node.attrs['units'],
                    data=squeeze(axis_node.read()), index=axis_node.attrs['index'],
                    spread_order=axis_node.attrs['spread_order'], **extra_attributes)

    def get_axes(self, where: Union[Node, str]) -> List[Axis]:
        """Return a list of Axis objects from the Axis Nodes hanging from (or among) a given Node

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself

        Returns
        -------
        List[Axis]: the list of all Axis object
        """
        axes = []
        for node in self._get_nodes_from_data_type(where):
            axis = self.load_axis(node)
            # if axis.size > 1:
            #     axes.append(axis)
            axes.append(axis)
        return axes


class DataSaverLoader(DataManagement):
    """Specialized Object to save and load DataWithAxes object to and from a h5file

    Parameters
    ----------
    h5saver: H5SaverLowLevel or Path or str

    Attributes
    ----------
    data_type: DataType
        The enum for this type of data, here 'data'
    """
    data_type = DataType['data']

    def __init__(self, h5saver: Union[H5SaverLowLevel, Path],
                 new_file: bool = False,
                 metadata: dict = None,
                 save_type=SaveType.custom,
                 swmr_mode=False):
        self.data_type = enum_checker(DataType, self.data_type)

        if isinstance(h5saver, (Path, str)):
            h5saver = H5SaverLowLevel.from_file(h5saver, save_type,
                                                new_file=new_file,
                                                metadata=metadata,
                                                swmr_mode=swmr_mode)

        self._h5saver = h5saver
        self._axis_saver = AxisSaverLoader(self._h5saver)
        if not isinstance(self, ErrorSaverLoader):
            self._error_saver = ErrorSaverLoader(self._h5saver)

    def isopen(self) -> bool:
        """ Get the opened status of the underlying hdf5 file"""
        return self._h5saver.isopen()

    @staticmethod
    def _get_data_metadata(data: DataWithAxes, ind_data: int, **metadata) -> dict:
        """Metadata saved as attributes of the h5 array holding the ind_data-th array of a DataWithAxes

        Common to all the savers so that they all write the same attributes: the ones listed below, the
        ``units`` of the data and the values of its ``extra_attributes`` (see
        :meth:`DataWithAxes.add_extra_attribute`).

        Parameters
        ----------
        data: DataWithAxes
        ind_data: int
            index of the array within the data
        metadata: dict
            specific entries (``nav_indexes``, ``distribution``...), they take precedence over the defaults
        """
        meta = dict(timestamp=data.timestamp, label=data.labels[ind_data],
                    source=data.source.name, distribution=data.distribution.name,
                    origin=data.origin, units=data.units,
                    nav_indexes=tuple(data.nav_indexes) if data.nav_indexes is not None else None)
        meta.update(metadata)
        for name in data.extra_attributes:
            meta[name] = getattr(data, name)
        return meta

    def add_data(self, where: Union[Node, str], data: DataWithAxes, save_axes=True, **kwargs):
        """Adds Array nodes to a given location adding eventually axes as others nodes and metadata

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself
        data: DataWithAxes
        save_axes: bool
        """

        for ind_data in range(len(data)):
            metadata = self._get_data_metadata(data, ind_data, **kwargs)
            self._h5saver.add_array(where, self._get_next_node_name(where), self.data_type,
                                    title=data.name, array_to_save=data[ind_data],
                                    data_dimension=data.dim.name, metadata=metadata)

        if save_axes:
            for axis in data.axes:
                self._axis_saver.add_axis(where, axis)

        if data.errors is not None:
            self._error_saver.add_data(where, data.errors_as_dwa(), save_axes=False)

    def get_axes(self, where: Union[Node, str]) -> List[Axis]:
        """

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself

        Returns
        -------

        """
        return self._axis_saver.get_axes(where)

    def get_bkg_nodes(self, where: Union[Node, str]):
        bkg_nodes = []
        for node in self._h5saver.walk_nodes(where):
            if 'data_type' in node.attrs and node.attrs['data_type'] == 'bkg':
                bkg_nodes.append(node)
        return bkg_nodes

    def get_data_arrays(self, where: Union[Node, str], with_bkg=False,
                        load_all=False) -> List[np.ndarray]:
        """

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself
        with_bkg: bool
            If True try to load background node and return the array with background subtraction
        load_all: bool
            If True load all similar nodes hanging from a parent

        Returns
        -------
        list of ndarray
        """
        where = self._get_node(where)
        if with_bkg:
            bkg_nodes = []
            if with_bkg:
                bkg_nodes = self.get_bkg_nodes(where.parent_node)
            if len(bkg_nodes) == 0:
                with_bkg = False

        if load_all:
            getter = self._get_nodes_from_data_type
        else:
            getter = self._get_nodes

        if with_bkg:
            return [squeeze(array.read()-bkg.read(),
                            squeeze_indexes=self._get_signal_indexes_to_squeeze(array))
                    for array, bkg in zip(getter(where), bkg_nodes)]
        else:
            return [squeeze(array.read(),
                            squeeze_indexes=self._get_signal_indexes_to_squeeze(array))
                    for array in getter(where)]

    def _get_signal_indexes_to_squeeze(self, array: Union[CARRAY, EARRAY]):
        """ Get the tuple of indexes in the array shape that are not navigation and should be
        squeezed"""
        sig_indexes = []
        for ind in range(len(array.attrs['shape'])):
            if ind not in array.attrs['nav_indexes'] and array.attrs['shape'][ind] == 1:
                sig_indexes.append(ind)
        return tuple(sig_indexes)

    def load_data(self, where, with_bkg=False, load_all=False) -> DataWithAxes:
        """Return a DataWithAxes object from the Data and Axis Nodes hanging from (or among) a
        given Node

        Does not include navigation axes stored elsewhere in the h5file. The node path is stored in
        the DatWithAxis using the attribute path

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself
        with_bkg: bool
            If True try to load background node and return the data with background subtraction
        load_all: bool
            If True, will load all data hanging from the same parent node

        See Also
        --------
        load_data
        """

        data_node = self._get_node(where)

        if load_all:
            parent_node = data_node.parent_node
            data_nodes = self._get_nodes_from_data_type(parent_node)
            data_node = data_nodes[0]
            error_nodes = self._error_saver._get_nodes_from_data_type(parent_node)
            if len(error_nodes) > 0:
                error_node = error_nodes[0]
            else:
                error_node = None
        else:
            parent_node = data_node.parent_node
            if not isinstance(data_node, CARRAY):
                return
            data_nodes = [data_node]
            error_node = None
            try:
                error_node_index = self.get_index_from_node_name(data_node)
                if error_node_index is not None:
                    error_node = self._error_saver.get_node_from_index(parent_node, error_node_index)
            except NodeError as e:
                pass

        if 'axis' in self.data_type.name:
            ndarrays = [squeeze(data_node.read()) for data_node in data_nodes]
            axes = [Axis(label=data_node.attrs['label'], units=data_node.attrs['units'],
                         data=np.linspace(0, ndarrays[0].size-1, ndarrays[0].size-1))]
            error_arrays = None
        else:
            ndarrays = self.get_data_arrays(data_node, with_bkg=with_bkg, load_all=load_all)
            axes = self.get_axes(parent_node)
            if error_node is not None and self.data_type != DataType.error:
                error_arrays = self._error_saver.get_data_arrays(error_node, load_all=load_all)
                if len(error_arrays) == 0:
                    error_arrays = None
            else:
                error_arrays = None

        extra_attributes = data_node.attrs.to_dict()
        for name in ['TITLE', 'CLASS', 'VERSION', 'backend', 'source', 'data_dimension',
                     'distribution', 'label', 'origin', 'nav_indexes', 'dtype', 'data_type',
                     'subdtype', 'shape', 'size', 'EXTDIM', 'path', 'timestamp', 'units']:
            extra_attributes.pop(name, None)

        data = DataWithAxes(data_node.attrs['TITLE'],
                            source=data_node.attrs['source'] if 'source' in data_node.attrs
                            else 'raw',
                            dim=data_node.attrs['data_dimension'],
                            units=data_node.attrs['units'] if 'units' in data_node.attrs else '',
                            distribution=data_node.attrs['distribution'],
                            data=ndarrays,
                            labels=[node.attrs['label'] for node in data_nodes],
                            origin=data_node.attrs['origin'] if 'origin' in data_node.attrs else '',
                            nav_indexes=data_node.attrs['nav_indexes'] if 'nav_indexes' in
                                                                          data_node.attrs else (),
                            axes=axes,
                            errors=error_arrays,
                            path=data_node.path,
                            **extra_attributes)
        if 'axis' not in self.data_type.name:
            data.timestamp = data_node.attrs['timestamp']
        return data


class BkgSaver(DataSaverLoader):
    """Specialized Object to save and load DataWithAxes background object to and from a h5file

    Parameters
    ----------
    hsaver: H5SaverLowLevel

    Attributes
    ----------
    data_type: DataType
        The enum for this type of data, here 'bkg'
    """
    data_type = DataType['bkg']

    def __init__(self, h5saver: H5SaverLowLevel):
        super().__init__(h5saver)


class ErrorSaverLoader(DataSaverLoader):
    """Specialized Object to save and load DataWithAxes errors bars to and from a h5file

    Parameters
    ----------
    hsaver: H5SaverLowLevel

    Attributes
    ----------
    data_type: DataType
        The enum for this type of data, here 'error'
    """
    data_type = DataType['error']

    def __init__(self, h5saver: H5SaverLowLevel):
        super().__init__(h5saver)


class DataEnlargeableSaver(DataSaverLoader):
    """ Specialized Object to save and load enlargeable DataWithAxes saved object to and from a
    h5file

    Particular case of DataND with a single *nav_indexes* parameter will be appended as chunks
    of signal data

    Parameters
    ----------
    h5saver: H5SaverLowLevel

    Attributes
    ----------
    data_type: DataType
        The enum for this type of data, here 'data_enlargeable'

    Notes
    -----
    To be used to save data from a timed logger (DAQViewer continuous saving or DAQLogger extension) or from an
    adaptive scan where the final shape is unknown or other module that need this feature
    """
    data_type = DataType['data_enlargeable']

    def __init__(self, h5saver: Union[H5SaverLowLevel, Path],
                 enl_axis_names: Iterable[str] = ('nav axis',),
                 enl_axis_units: Iterable[str] = ('',)):
        super().__init__(h5saver)

        self._n_enl_axes = len(enl_axis_names)
        self._enl_axis_names = enl_axis_names
        self._enl_axis_units = enl_axis_units

    def _create_data_arrays(self, where: Union[Node, str], data: DataWithAxes, save_axes=True,
                            add_enl_axes=True):
        """ Create enlargeable array to store data

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself
        data: DataWithAxes
        save_axes: bool
            if True, will save signal axes as data nodes
        add_enl_axes: bool
            if True, will save enlargeable axes as data nodes (depending on the self._enl_axis_names
            field)

        Notes
        -----
        Because data will be saved at a given index in the enlargeable array, related signal axes
        will have their index increased by 1)
        """

        if self.get_last_node_name(where) is None:
            for ind_data in range(len(data)):
                nav_indexes = list(data.nav_indexes)
                nav_indexes = ([0] +
                               list(np.array(nav_indexes, dtype=int) + 1))

                self._h5saver.add_array(where,
                                        self._get_next_node_name(where),
                                        self.data_type,
                                        title=data.name,
                                        array_to_save=data[ind_data],
                                        data_shape=data[ind_data].shape,
                                        array_type=data[ind_data].dtype,
                                        enlargeable=True,
                                        data_dimension=data.dim.name,
                                        metadata=self._get_data_metadata(data, ind_data,
                                                                         distribution='spread',
                                                                         nav_indexes=tuple(nav_indexes)))
                if data.errors is not None:
                    error_dwa = data.errors_as_dwa()
                    self._h5saver.add_array(where,
                                            self._error_saver._get_next_node_name(where),
                                            self._error_saver.data_type,
                                            title=error_dwa.name,
                                            array_to_save=error_dwa[ind_data],
                                            data_shape=error_dwa[ind_data].shape,
                                            array_type=error_dwa[ind_data].dtype,
                                            enlargeable=True,
                                            data_dimension=error_dwa.dim.name,
                                            metadata=self._get_data_metadata(error_dwa, ind_data,
                                                                             distribution='spread',
                                                                             nav_indexes=tuple(nav_indexes)))

            if add_enl_axes:
                for ind_enl_axis in range(self._n_enl_axes):
                    self._axis_saver.add_axis(where,
                                              Axis(self._enl_axis_names[ind_enl_axis],
                                                   self._enl_axis_units[ind_enl_axis],
                                                   data=np.array([0., 1.]),
                                                   index=0, spread_order=ind_enl_axis),
                                              enlargeable=True)
            if save_axes:
                for axis in data.axes:
                    axis = axis.copy()
                    axis.index += 1  # because of enlargeable data will have an extra shape
                    self._axis_saver.add_axis(where, axis)

    def add_data(self, where: Union[Node, str], data: DataWithAxes,
                 axis_values: Iterable[float] = None, **kwargs):
        """ Append data to an enlargeable array node

        Data of dim (0, 1 or 2) will be just appended to the enlargeable array.

        Uniform DataND with one navigation axis of length (Lnav) will be considered as a collection
        of Lnav signal data of dim (0, 1 or 2) and will therefore be appended as Lnav signal data

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself
        data: DataWithAxes
        axis_values: optional, list of floats
            the new spread axis values added to the data
            if None the axes are not added to the h5 file


        """
        add_enl_axes = axis_values is not None

        if self.get_last_node_name(where) is None:
            if len(data.nav_indexes) == 0:
                data_init = data
            elif len(data.nav_indexes) == 1:  # special case of DataND data
                data_init = data.inav[0]
                add_enl_axes = True
                axis = data.get_axis_from_index(data.nav_indexes[0])[0]
                axis_values = (axis.get_data(),)
                self._enl_axis_names = (axis.label,)
                self._enl_axis_units = (axis.units,)
            else:
                raise DataDimError('It is not possible to append DataND')
            self._create_data_arrays(where, data_init, save_axes=True, add_enl_axes=add_enl_axes)
        elif len(data.nav_indexes) == 1:  # special case of DataND data
            add_enl_axes = True
            axis = data.get_axis_from_index(data.nav_indexes[0])[0]
            axis_values = (axis.get_data(),)

        for ind_data in range(len(data)):
            array: EARRAY = self.get_node_from_index(where, ind_data)
            array.append(data[ind_data])

            if data.errors is not None:
                error_array: EARRAY = self._error_saver.get_node_from_index(where, ind_data)
                error_array.append(data.errors[ind_data])


        if add_enl_axes:
            for ind_axis in range(self._n_enl_axes):
                axis_array: EARRAY = self._axis_saver.get_node_from_index(where, ind_axis)
                if not isinstance(axis_values[ind_axis], np.ndarray):
                    axis_array.append(np.array([axis_values[ind_axis]]))
                else:
                    axis_array.append(axis_values[ind_axis], expand=False)


class DataExtendedSaver(DataSaverLoader):
    """Specialized Object to save and load DataWithAxes saved object to and from a h5file in extended arrays

    Parameters
    ----------
    h5saver: H5SaverLowLevel
    extended_shape: Iterable[int]
        the extra shape compared to the data the h5array will have

    Attributes
    ----------
    data_type: DataType
        The enum for this type of data, here 'data'
    """
    data_type = DataType['data']

    def __init__(self, h5saver: H5SaverLowLevel,
                 extended_shape: Iterable[int],
                 fill_value=None):
        super().__init__(h5saver)
        self.extended_shape = extended_shape
        self.fill_value = fill_value

    def _create_data_arrays(self, where: Union[Node, str], data: DataWithAxes, save_axes=True,
                            distribution=DataDistribution['uniform']):
        """ Create array with extra dimensions (from scan) to store data

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself
        data: DataWithAxes
        save_axes: bool

        Notes
        -----
        Because data will be saved at a given index in the "scan" array, related axes will have their index
        increased by the length of the scan dim (1 for scan1D, 2 for scan2D, ...)
        """
        if self.get_last_node_name(where) is None:
            for ind_data in range(len(data)):
                nav_indexes = list(data.nav_indexes)
                nav_indexes = [ind for ind in range(len(self.extended_shape))] +\
                              list(np.array(nav_indexes, dtype=int) + len(self.extended_shape))

                self._h5saver.add_array(where,
                                        self._get_next_node_name(where),
                                        self.data_type,
                                        title=data.name,
                                        data_shape=data[ind_data].shape,
                                        array_type=data[ind_data].dtype,
                                        fill_value=self.fill_value,
                                        scan_shape=self.extended_shape,
                                        add_scan_dim=True,
                                        data_dimension=data.dim.name,
                                        metadata=self._get_data_metadata(data, ind_data,
                                                                         distribution=distribution.name,
                                                                         nav_indexes=tuple(nav_indexes)))

                if data.errors is not None:
                    error_dwa = data.errors_as_dwa()
                    self._h5saver.add_array(where,
                                            self._error_saver._get_next_node_name(where),
                                            self._error_saver.data_type,
                                            title=error_dwa.name,
                                            data_shape=error_dwa[ind_data].shape,
                                            array_type=error_dwa[ind_data].dtype,
                                            fill_value=self.fill_value,
                                            scan_shape=self.extended_shape,
                                            add_scan_dim=True,
                                            data_dimension=error_dwa.dim.name,
                                            metadata=self._get_data_metadata(error_dwa, ind_data,
                                                                             distribution=distribution.name,
                                                                             nav_indexes=tuple(nav_indexes)))


            if save_axes:
                for axis in data.axes:
                    axis.index += len(self.extended_shape)
                    # because there will be len(self.extended_shape) extra navigation axes
                    self._axis_saver.add_axis(where, axis)

    def add_data(self, where: Union[Node, str],
                 data: DataWithAxes,
                 indexes: Iterable[int],
                 distribution=DataDistribution['uniform']):
        """Adds given DataWithAxes at a location within the initialized h5 array

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself
        data: DataWithAxes
        indexes: Iterable[int]
            indexes where to save data in the init h5array (should have the same length as extended_shape and with values
            coherent with this shape
        """
        if len(indexes) != len(self.extended_shape):
            raise IndexError(f'Cannot put data into the h5array with extended indexes {indexes}')
        for ind in range(len(indexes)):
            if indexes[ind] > self.extended_shape[ind]:
                raise IndexError(f'Indexes cannot be higher than the array shape')

        if self.get_last_node_name(where) is None:
            self._create_data_arrays(where, data, save_axes=True, distribution=distribution)

        for ind_data in range(len(data)):

            array: CARRAY = self.get_node_from_index(where, ind_data)
            array[tuple(indexes)] = data[ind_data]
            # maybe use array.__setitem__(indexes, data[ind_data]) if it's not working
            if data.errors is not None:
                error_array: CARRAY = self._error_saver.get_node_from_index(where, ind_data)
                error_array[tuple(indexes)] = data.errors[ind_data]


class DataToExportSaver:
    """Object used to save DataToExport object into a h5file following the PyMoDAQ convention

    Parameters
    ----------
    h5saver: H5SaverLowLevel

    """
    def __init__(self, h5saver: Union[H5SaverLowLevel, Path, str], save_type=SaveType.custom,
                 new_file: bool = False, metadata: dict = None):

        if isinstance(h5saver, (Path, str)):
            h5saver = H5SaverLowLevel.from_file(h5saver, save_type,
                                                new_file=new_file, metadata=metadata)

        self._h5saver = h5saver
        self._data_saver = DataSaverLoader(self._h5saver)
        self._bkg_saver = BkgSaver(self._h5saver)
        self._swmr_activated = False

    @property
    def h5saver(self) -> H5SaverLowLevel:
        return self._h5saver

    @h5saver.setter
    def h5saver(self, h5saver: H5SaverLowLevel):
        self._h5saver = h5saver

    def __getattr__(self, item):
        """ Allows to call attributes of the underlying H5Saver object"""

        if hasattr(self._h5saver, item):
            return getattr(self._h5saver, item)
        else:
            raise AttributeError(item)

    def _get_node(self, where: Union[Node, str]) -> Node:
        return self._h5saver.get_node(where)

    def close(self):
        self.close_file()

    def close_file(self):
        self._h5saver.close_file()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close_file()

    def isopen(self) -> bool:
        """ Get the opened status of the underlying hdf5 file"""
        return self._h5saver.isopen()

    @staticmethod
    def channel_formatter(ind: int):
        """All DataWithAxes included in the DataToExport will be saved into a channel group indexed
        and formatted as below"""
        return f'CH{ind:02d}'

    def add_data_bundle(self, data: DataBundle):
        self.add_data(data.node, data.dte, data.settings)

    @staticmethod
    def _warn_settings_deprecated(settings_as_xml=''):
        """Warn if settings are given to ``add_data``: they are ignored

        The settings of a module, a scan or an extension are written as the ``settings`` attribute
        of its group when this group is created (``add_det_group``, ``add_act_group``,
        ``add_scan_group``, ``add_incremental_group``...), not when data is added.
        """
        if settings_as_xml not in ('', b'', None):
            deprecation_msg('The settings_as_xml argument of DataToExportSaver.add_data (and '
                            'DataBundle.settings) is deprecated and ignored: give the settings '
                            'when creating the group, with the settings_as_xml argument of '
                            'H5SaverLowLevel.add_incremental_group (add_det_group, add_act_group, '
                            'add_scan_group...)', stacklevel=4)

    def add_data(self, where: Union[Node, str], data: DataToExport, settings_as_xml='', **kwargs):
        """

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself
        data: DataToExport
        settings_as_xml: str
            deprecated and ignored, settings are written when the group is created
        Keyword Arguments:
            all extra metadata to be saved as attributes of each data array

        """

        self._warn_settings_deprecated(settings_as_xml)
        dims = data.get_dim_presents()
        for dim in dims:
            dim_group = self._h5saver.get_set_group(where, dim)
            for ind, dwa in enumerate(data.get_data_from_dim(dim)):
                # dwa: DataWithAxes filtered by dim
                dwa_group = self._h5saver.get_set_group(dim_group, self.channel_formatter(ind),
                                                        dwa.name, origin=dwa.origin)
                # dwa_group = self._h5saver.add_ch_group(dim_group, dwa.name)

                self._data_saver.add_data(dwa_group, dwa, **kwargs)

    def add_bkg(self, where: Union[Node, str], data: DataToExport):
        dims = data.get_dim_presents()
        for dim in dims:
            dim_group = self._h5saver.get_set_group(where, dim)
            for ind, dwa in enumerate(data.get_data_from_dim(dim)):
                # dwa: DataWithAxes filtered by dim
                dwa_group = self._h5saver.get_set_group(dim_group,
                                                        self.channel_formatter(ind), dwa.name)
                # dwa_group = self._get_node_from_title(dim_group, dwa.name)
                if dwa_group is not None:
                    self._bkg_saver.add_data(dwa_group, dwa, save_axes=False)

    def _activate_swmr_and_tick_flush(self):
        """Turn on SWMR writer mode on the first call once the file structure exists,
        then perform a periodic flush, so concurrently-opened readers (another
        process's H5Browser, for instance) see data as it's written instead of only
        once the file is closed.

        Subclasses used for continuous/ongoing saving (DataToExportEnlargeableSaver,
        DataToExportExtendedSaver, and their subclasses) must call this at the end of
        their own add_data, after all data/structure for that write has been created:
        h5py requires the relevant datasets to already exist before SWMR can be
        enabled. Not called by the base add_data: a one-shot save that closes its file
        right after writing has no concurrent reader to serve.
        """
        if (self._h5saver._swmr_mode and not self._swmr_activated
                and self._h5saver.is_swmr_capable):
            self._h5saver.flush()
            self._h5saver.enable_swmr()
            self._swmr_activated = True

        self._h5saver.tick_flush()

    def add_error(self, where: Union[Node, str], data: DataToExport):
        dims = data.get_dim_presents()
        for dim in dims:
            dim_group = self._h5saver.get_set_group(where, dim)
            for ind, dwa in enumerate(data.get_data_from_dim(dim)):
                # dwa: DataWithAxes filtered by dim
                dwa_group = self._h5saver.get_set_group(dim_group,
                                                        self.channel_formatter(ind), dwa.name)
                # dwa_group = self._get_node_from_title(dim_group, dwa.name)
                if dwa_group is not None:
                    self._bkg_saver.add_data(dwa_group, dwa, save_axes=False)


class DataToExportEnlargeableSaver(DataToExportSaver):
    """Generic object to save DataToExport objects in an enlargeable h5 array

    The next enlarged value should be specified in the add_data method

    Parameters
    ----------
    h5saver: H5SaverLowLevel
    enl_axis_names: Iterable[str]
        The names of the enlargeable axis, default ['nav_axis']
    enl_axis_units: Iterable[str]
        The names of the enlargeable axis, default ['']
    axis_name: str, deprecated use enl_axis_names
        the name of the enlarged axis array
    axis_units: str, deprecated use enl_axis_units
        the units of the enlarged axis array
    """
    def __init__(self, h5saver: Union[Path, H5SaverLowLevel],
                 enl_axis_names: Iterable[str] = None,
                 enl_axis_units: Iterable[str] = None,
                 axis_name: str = 'nav axis', axis_units: str = ''):

        super().__init__(h5saver)
        if enl_axis_names is None:  # for backcompatibility
            enl_axis_names = (axis_name,)
        if enl_axis_units is None:  # for backcompatibilitu
            enl_axis_units = (axis_units,)

        if len(enl_axis_names) != len(enl_axis_units):
            raise ValueError('Both enl_axis_names and enl_axis_units should have the same length')

        self._enl_axis_names = enl_axis_names
        self._enl_axis_units = enl_axis_units
        self._n_enl = len(enl_axis_names)

        self._data_saver = DataEnlargeableSaver(self._h5saver)
        self._nav_axis_saver = AxisSaverLoader(self._h5saver)

    def add_data_bundle(self, data: DataBundle):
        self.add_data(data.node, data.dte, axis_values=data.axis_values, settings_as_xml=data.settings)

    def add_data(self, where: Union[Node, str], data: DataToExport,
                 axis_values: List[Union[float, np.ndarray]] = None,
                 axis_value: Union[float, np.ndarray] = None,
                 settings_as_xml='', **kwargs,
                 ):
        """

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself
        data: DataToExport
            The data to be saved into an enlargeable array
        axis_values: iterable float or np.ndarray
            The next value (or values) of the enlarged axis
        axis_value: float or np.ndarray #deprecated in 4.2.0, use axis_values
            The next value (or values) of the enlarged axis
        settings_as_xml: str
            deprecated and ignored, settings are written when the group is created
        Keyword Arguments:
            all extra metadata to be saved as attributes of each data array
        """

        if axis_values is None and axis_value is not None:
            axis_values = [axis_value]

        super().add_data(where, data, settings_as_xml, **kwargs)
        # a parent navigation group (same for all data nodes)

        where = self._get_node(where)
        nav_group = self._h5saver.get_set_group(where, SPECIAL_GROUP_NAMES['nav_axes'])
        if self._nav_axis_saver.get_last_node_name(nav_group) is None:
            for ind in range(self._n_enl):
                axis = Axis(label=self._enl_axis_names[ind],
                            units=self._enl_axis_units[ind], data=np.array([0., 1.]),
                            index=0, spread_order=ind)
                axis_array = self._nav_axis_saver.add_axis(nav_group, axis, enlargeable=True)
                axis_array.attrs['size'] = 0

        for ind in range(self._n_enl):
            axis_array: EARRAY = self._nav_axis_saver.get_node_from_index(nav_group, ind)
            axis_array.append(squeeze(np.array([axis_values[ind]])),
                              expand=False)

        self._activate_swmr_and_tick_flush()


class DataToExportTimedSaver(DataToExportEnlargeableSaver):
    """Specialized DataToExportEnlargeableSaver to save data as a function of a time axis

    Only one element ca be added at a time, the time axis value are enlarged using the data to be
    added timestamp

    Notes
    -----
    This object is made for continuous saving mode of DAQViewer and logging to h5file for DAQLogger
    """
    def __init__(self, h5saver: H5SaverLowLevel):
        super().__init__(h5saver, enl_axis_names=('time',), enl_axis_units=('s',))

    def add_data(self, where: Union[Node, str], data: DataToExport, settings_as_xml='', **kwargs):
        super().add_data(where, data, axis_values=[data.timestamp], settings_as_xml=settings_as_xml, **kwargs)

    def add_data_bundle(self, data: DataBundle):
        self.add_data(data.node, data.dte, settings_as_xml=data.settings)


class DataToExportExtendedSaver(DataToExportSaver):
    """Object to save DataToExport at given indexes within arrays including extended shape

    Mostly used for data generated from the DAQScan

    Parameters
    ----------
    h5saver: H5SaverLowLevel
    extended_shape: Tuple[int]
        the extra shape compared to the data the h5array will have
    """

    def __init__(self,
                 h5saver: H5SaverLowLevel,
                 extended_shape: Iterable[int],
                 fill_value=None):
        super().__init__(h5saver)
        self._data_saver = DataExtendedSaver(h5saver, extended_shape, fill_value=fill_value)
        self._nav_axis_saver = AxisSaverLoader(h5saver)

    def add_nav_axes(self, where: Union[Node, str], axes: List[Axis]):
        """Used to add navigation axes related to the extended array

        Notes
        -----
        For instance the scan axes in the DAQScan
        """
        where = self._get_node(where)
        nav_group = self._h5saver.get_set_group(where, SPECIAL_GROUP_NAMES['nav_axes'])
        if self._nav_axis_saver.get_last_node_name(nav_group) is None:
            for axis in axes:
                self._nav_axis_saver.add_axis(nav_group, axis)

    def add_data_bundle(self, data: DataBundle):
        self.add_data(data.node, data.dte, data.indexes, data.distribution, data.settings)

    def add_data(self, where: Union[Node, str],
                 data: DataToExport,
                 indexes: Iterable[int],
                 distribution=DataDistribution.uniform,
                 settings_as_xml='', **kwargs):

        """

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself
        data: DataToExport
        indexes: List[int]
            indexes where to save data in the init h5array (should have the same length as
            extended_shape and with values coherent with this shape
        settings_as_xml: str
            deprecated and ignored, settings are written when the group is created
        Keyword Arguments:
            not used by this saver

        """
        self._warn_settings_deprecated(settings_as_xml)
        dims = data.get_dim_presents()
        for dim in dims:
            dim_group = self._h5saver.get_set_group(where, dim)
            for ind, dwa in enumerate(data.get_data_from_dim(dim)):
                # dwa: DataWithAxes filtered by dim
                dwa_group = self._h5saver.get_set_group(dim_group,
                                                        self.channel_formatter(ind), dwa.name, origin=dwa.origin)
                self._data_saver.add_data(dwa_group, dwa, indexes=indexes,
                                          distribution=distribution)

        self._activate_swmr_and_tick_flush()


class DataLoader:
    """Specialized Object to load DataWithAxes / DataToExport objects from a h5file

    On the contrary to DataSaverLoader, does include navigation axes stored elsewhere in the h5file
    (for instance if saved from the DAQ_Scan)

    Parameters
    ----------
    h5saver: H5SaverLowLevel or Path
    """

    def __init__(self, h5saver: Union[H5SaverLowLevel, Path],
                 swmr_mode = False):
        self._axis_loader: AxisSaverLoader = None
        self._data_loader: DataSaverLoader = None

        if isinstance(h5saver, (Path, str)):
            h5saver = H5SaverLowLevel.from_file(h5saver,
                                                swmr_mode=swmr_mode,
                                                mode='r')

        self.h5saver = h5saver

    @property
    def h5saver(self):
        return self._h5saver

    @h5saver.setter
    def h5saver(self, h5saver: H5SaverLowLevel):
        self._h5saver = h5saver
        self._axis_loader = AxisSaverLoader(h5saver)
        self._data_loader = DataSaverLoader(h5saver)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close_file()

    @property
    def raw_group(self) -> Node:
        """ Get the base RawGroup where raw data should be saved

        Convenience method
        """
        return self._h5saver.raw_group

    def close_file(self):
        self._h5saver.close_file()

    def walk_nodes(self, where: Union[str, Node] = '/', depth: int = None,
                   only_groups=False) -> Iterable[Node]:
        """Return a Node generator iterating over the h5file content"""
        return self.h5saver.walk_nodes(where, depth=depth,
                                       only_groups=only_groups)

    def get_node(self, where: Union[Node, str], name: str = None) -> Node:
        """ Convenience method to get node"""
        return self.h5saver.get_node(where, name)

    def get_nav_group(self, where: Union[Node, str]) -> Union[Node, None]:
        """

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself

        Returns
        -------
        GROUP
            the group named ``SPECIAL_GROUP_NAMES['nav_axes']`` holding all NavAxis for those data

        See Also
        --------
        SPECIAL_GROUP_NAMES
        """
        node = self._h5saver.get_node(where)
        while node is not None:  # means we reached the root level
            if isinstance(node, GROUP) and self._h5saver.is_node_in_group(node, SPECIAL_GROUP_NAMES['nav_axes']):
                    return self._h5saver.get_node(node, SPECIAL_GROUP_NAMES['nav_axes'])
            node = node.parent_node

    def load_data(self, where: Union[Node, str], with_bkg=False, load_all=False) -> DataWithAxes:
        """Load data from a node (or channel node)

        Loaded data contains also nav_axes if any and with optional background subtraction

        Parameters
        ----------
        where: Union[Node, str]
            the path of a given node or the node itself
        with_bkg: bool
            If True will attempt to substract a background data node before loading
        load_all: bool
            If True, will load all data hanging from the same parent node

        Returns
        -------

        """
        node_data_type = DataType[self._h5saver.get_node(where).attrs['data_type']]
        self._data_loader.data_type = node_data_type
        data = self._data_loader.load_data(where, with_bkg=with_bkg, load_all=load_all)
        if 'axis' not in node_data_type.name:
            nav_group = self.get_nav_group(where)
            if nav_group is not None:
                nav_axes = self._axis_loader.get_axes(nav_group)
                data = self._complete_points(data, nav_axes)
                axes = data.axes[:]
                axes.extend(nav_axes)
                data.axes = axes
                data.get_dim_from_data_axes()
        data.create_missing_axes()
        return data

    @staticmethod
    def _complete_points(data: DataWithAxes, nav_axes: List[Axis]) -> DataWithAxes:
        """Keep the points that have both their data and their navigation axis values: a file read while it is
        written (SWMR) may hold a point of one and not yet of the other, the writer appending them one after the
        other. The navigation axes are trimmed in place, the data is returned trimmed"""
        for nav_index in {axis.index for axis in nav_axes}:
            dim = data.nav_indexes[nav_index]
            length = min([data.shape[dim]] + [axis.size for axis in nav_axes if axis.index == nav_index])
            for axis in nav_axes:
                if axis.index == nav_index and axis.size > length:
                    axis.data = axis.get_data()[:length]
            if data.shape[dim] > length:
                points = tuple(slice(0, length) if ind == dim else slice(None) for ind in range(len(data.shape)))
                errors = None if data.errors is None else [error[points] for error in data.errors]
                data = data.deepcopy_with_new_data([array[points] for array in data.data], source=data.source,
                                                   keep_dim=True)
                data.errors = errors  # once the data has its new shape: given to the copy, they would be dropped
        return data

    def describe(self, mode: str = 'concept', semantics=None):
        """Tree of the data nodes of the file in a representation mode, without loading the data

        See Also
        --------
        pymodaq_data.h5modules.representations
        """
        from pymodaq_data.h5modules import representations
        name = Path(self.h5saver.h5_file_name).stem if self.h5saver.h5_file_name else ''
        if mode == representations.HIERARCHY_MODE:
            return representations.hierarchy_tree(self.h5saver.root(), name)
        infos = representations.data_infos(self.h5saver.root(), name)
        for info in infos:  # so that the items of the tree can be loaded
            info.file_path = str(self.h5saver.h5_file_path.joinpath(self.h5saver.h5_file_name)) \
                if self.h5saver.h5_file_name and self.h5saver.h5_file_path else ''
        return representations.build_mode(mode, infos, semantics)

    def load_all(self, where: GROUP | str, data: DataToExport = None, with_bkg=False) -> DataToExport:
        if data is None:
            data = DataToExport('Loaded data')
        where = self._h5saver.get_node(where)
        try:
            children_dict = where.children()
        except AttributeError:
            children_dict = {where.name: where}
        data_list = []
        for child in children_dict:
            if isinstance(children_dict[child], GROUP):
                self.load_all(children_dict[child], data, with_bkg=with_bkg)
            elif ('data_type' in children_dict[child].attrs and 'data' in
                  children_dict[child].attrs['data_type']):

                data_list.append(self.load_data(children_dict[child].path,
                                                with_bkg=with_bkg, load_all=True))
                break
        data_tmp = DataToExport(name=where.name, data=data_list)
        data.append(data_tmp)
        return data

    def _find_data_nodes(self, name: Optional[str] = None, origin: Optional[str] = None,
                         where: Union[Node, str] = '/', first_only=False) -> List[Node]:
        """The data nodes of the file below ``where`` (the whole file by default) with the given name (stored in
        their ``title`` attribute) and origin; ``None`` stands for any name or origin. The search is recursive:
        :meth:`walk_nodes` goes down the whole tree starting from ``where``. If ``first_only`` is True the search
        stops at the first match"""
        nodes: List[Node] = []
        for node in self.h5saver.walk_nodes(where):
            if isinstance(node, GROUP):
                continue
            attrs = node.attrs
            try:
                if 'data' not in str(attrs['data_type']):
                    continue  # axes, background, errors, strings...
                if name is not None and attrs['title'] != name:
                    continue
                if origin is not None and attrs['origin'] != origin:
                    continue
            except (KeyError, AttributeError, NodeError):
                continue  # a node without these attributes is not a data node
            nodes.append(node)
            if first_only:
                break
        return nodes

    def load_data_from_name_origin(self, name: Optional[str] = None, origin: Optional[str] = None,
                                   where: Union[GROUP, Node, str] = '/',
                                   with_bkg=False, load_all=True,
                                   all_matches=False) -> Union[DataWithAxes, DataToExport]:
        """ Load data from a node if this data as the given name and origin

        Parameters
        ----------
        name: str
            The name of the data (stored in the title attribute), any name if None
        origin: str
            The origin of the data, any origin if None (``''`` only matches data without origin)
        where: Node or str
            Where to start looking for matching data (recursively), the whole file ('/') by default
        with_bkg: bool
            If True load with bkg substraction if any
        load_all: bool
            if True load all channels of the parent node
        all_matches: bool
            If False (the default) the search stops at the first matching data (found in the order of the file
            tree), which is returned, and a NameError is raised if there is none. This is expected: there is no check
            that other data would match too, use ``all_matches=True`` for that. If True the whole tree is searched and
            a DataToExport with all the matching data is returned: it is empty if there is none.

        Returns
        -------
        DataWithAxes, or DataToExport if ``all_matches`` is True

        Examples
        --------
        >>> with DataLoader('scan_000.h5') as loader:
        ...     dwa = loader.load_dwa_from_name_origin('spectro', 'Spectrometer')
        ...     everything_from_the_camera = loader.load_dte_from_name_origin(origin='Camera')
        """
        if where is None:
            where = '/'
        where = self._h5saver.get_node(where)

        # where itself is checked if it is not a group. A single data is asked: stop at the first match
        nodes = self._find_data_nodes(name, origin, where, first_only=not all_matches)
        if load_all:  # the channels of one data are saved in nodes of the same group: load them once
            seen = set()
            unique = []
            for node in nodes:
                parent = node.parent_node.path
                if parent not in seen:
                    seen.add(parent)
                    unique.append(node)
            nodes = unique

        if all_matches:
            loaded = [self.load_data(node, with_bkg=with_bkg, load_all=load_all) for node in nodes]
            origins = [dwa.origin for dwa in loaded]
            dte = DataToExport('Loaded data', data=loaded)
            for dwa, origin_ in zip(loaded, origins):  # DataToExport gives its name to data without origin
                dwa.origin = origin_
            return dte
        if not nodes:
            raise NameError(f'No dwa matching this name: {name} and origin: {origin} hanging from {where}')
        return self.load_data(nodes[0], with_bkg=with_bkg, load_all=load_all)

    def load_dwa_from_name_origin(self, name: Optional[str] = None, origin: Optional[str] = None,
                                  where: Union[GROUP, Node, str] = '/',
                                  with_bkg=False, load_all=True) -> DataWithAxes:
        """ Load one data (a DataWithAxes) from its name and/or origin, see :meth:`load_data_from_name_origin`

        The search stops at the first matching data (in the order of the file tree), which is returned: this is
        expected, other data matching too are not looked for. Use :meth:`load_dte_from_name_origin` to get all the
        matching data.

        Raises
        ------
        NameError
            If no data matches

        Examples
        --------
        >>> dwa = loader.load_dwa_from_name_origin('spectro', 'Spectrometer')
        """
        return self.load_data_from_name_origin(name, origin, where, with_bkg=with_bkg, load_all=load_all,
                                               all_matches=False)  # type: ignore[return-value]

    def load_dte_from_name_origin(self, name: Optional[str] = None, origin: Optional[str] = None,
                                  where: Union[GROUP, Node, str] = '/',
                                  with_bkg=False, load_all=True) -> DataToExport:
        """ Load all the data matching a name and/or origin as a DataToExport, see
        :meth:`load_data_from_name_origin`

        The DataToExport is always returned, it is empty if no data matches.

        Examples
        --------
        >>> everything_from_the_camera = loader.load_dte_from_name_origin(origin='Camera')
        """
        return self.load_data_from_name_origin(name, origin, where, with_bkg=with_bkg, load_all=load_all,
                                               all_matches=True)  # type: ignore[return-value]
