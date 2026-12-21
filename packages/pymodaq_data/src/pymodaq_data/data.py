# -*- coding: utf-8 -*-
"""
Created the 28/10/2022

@author: Sebastien Weber
"""
from __future__ import annotations

from abc import ABCMeta, abstractmethod
from copy import deepcopy
import numbers
import re

import numpy as np
from numpy.lib.mixins import NDArrayOperatorsMixin
from typing import List, Tuple, Union, Any, Callable, Type, Optional, cast, Dict
from typing import Iterable as IterableType
from collections.abc import Iterable, Sequence
from collections import OrderedDict
import logging

import warnings
from time import time
import copy
import pint
from pint.compat import upcast_type_map

from multipledispatch import dispatch


from pymodaq_utils.enums import BaseEnum, enum_checker, StrEnum
from pymodaq_utils.warnings import deprecation_msg, user_warning
from pymodaq_utils.utils import find_objects_in_list_from_attr_name_val, JsonConverter
from pymodaq_utils.logger import set_logger, get_module_name

from pymodaq_utils import math_utils as mutils
from pymodaq_utils.config import GlobalConfig as Config

from pymodaq_data.plotting.plotter.plotter import PlotterFactory
from pymodaq_data.numpy_func import HANDLED_FUNCTIONS, HANDLED_UFUNCS, process_arguments_for_ufuncs
from pymodaq_data import Q_, ureg, Unit
from pymodaq_data.slicing import LIST_OF_POINTS_MESSAGE, SpecialSlicersData, LabelSlicers, AxisAccessor, value_range_to_slice, nearest_index
from pymodaq_data.summary import DataSummary, dte_text, dte_html
from serializall import SerializableFactory, SerializableBase

config = Config()
plotter_factory = PlotterFactory()
ser_factory = SerializableFactory()
logger = set_logger(get_module_name(__file__))




def parse_quantity(quantity: str) -> pint.Quantity:
    """
    Converts a string into a Pint Quantity object using
    a regex to split it in two parts and force usage of
    Q_(value, unit) constructor as Q_(value_unit_str)
    induces some errors.
    Parameters
    ----------
    quantity: The string to convert

    Returns
    -------
    The Quantity object

    """
    match = re.match(r'^([+-]?\d*\.?\d*(?:[eE][+-]?\d+)?)\s*(.*)$', quantity.strip())
    if match:
        value, unit = float(match.group(1)), match.group(2).strip()
        value = float(value)
        unit = unit.strip() or 'dimensionless'
        return Q_(value, unit)
    return Q_(quantity)

def dimensionless_aware_reduce_units(q: pint.Quantity) -> pint.Quantity:
    """
    Take a quantity q and converts it to its reduced units.
    For dimensionless units it compact them

    Parameters
    ----------
    q: The quantity to be reduced

    Returns
    -------
    The reduced quantity
    """
    # this may fire a pint.errors.UndefinedBehavior warning when the magnitude is a numpy array
    # but pint https://github.com/hgrecco/pint/issues/2274 fixed this in July 2026
    # at the moment, it just returns the same quantity layout
    return q.to_compact() if q.dimensionless else q.to_reduced_units()  # type: ignore[return-value]  # pint types

def check_units(units: str):
    """Return `units` if it is defined in the pint registry, else log a warning and return '' (dimensionless)"""
    try:
        Unit(units)
        return units
    except pint.errors.UndefinedUnitError:
        logger.warning(f'The unit "{units}" is not defined in the pint registry, switching to'
                       f'dimensionless')
    return ''


def squeeze(data_array: Union[np.ndarray, np.generic], do_squeeze=True, squeeze_indexes: Optional[Tuple[int, ...]] = None) -> np.ndarray:
    """ Squeeze numpy arrays return at least 1D arrays except if do_squeeze is False"""
    if do_squeeze:
        return np.atleast_1d(np.squeeze(data_array, axis=squeeze_indexes))
    else:
        return np.atleast_1d(data_array)


class DataIndexWarning(Warning):
    """Warning about an invalid index in a data object"""
    pass


class DataTypeWarning(Warning):
    """Warning about an unexpected type of data"""
    pass


class DataDimWarning(Warning):
    """Warning about an unexpected dimension of data"""
    pass


class DataSizeWarning(Warning):
    """Warning about an unexpected size of data"""
    pass


IndexType = Union[int, np.integer]  # indexes may be numpy integers when computed from the shape


WARNINGS = [DataIndexWarning, DataTypeWarning, DataDimWarning, DataSizeWarning]

if logging.getLevelName(logger.level) == 'DEBUG':
    for warning in WARNINGS:
        warnings.filterwarnings('default', category=warning)
else:
    for warning in WARNINGS:
        warnings.filterwarnings('ignore', category=warning)


class DataKeyError(KeyError, IndexError):
    """A channel or a data was asked by a name that does not exist (or is ambiguous). It is also an IndexError, as
    asking by something else than an index used to be"""
    def __str__(self):
        return str(self.args[0]) if self.args else ''


class DataShapeError(Exception):
    """Raised when the shapes of data arrays are not compatible"""
    pass


class DataLengthError(Exception):
    """Raised when the lengths of data arrays or lists are not compatible"""
    pass


class DataDimError(Exception):
    """Raised when the dimension of data is not the expected one"""
    pass


class DataUnitError(Exception):
    """Raised when units are not compatible"""
    pass


class Averaging(StrEnum):
    """ Keywords to describe averaging in Data objects"""
    AVERAGED = 'averaged'
    N_AVERAGED = 'n_averaged'



class DwaType(BaseEnum):
    """Different types of `DataWithAxes`."""
    DataWithAxes = 0
    DataRaw = 1
    DataActuator = 2
    DataFromPlugins = 3
    DataCalculated = 4


class DataDim(BaseEnum):
    """Enum for dimensionality representation of data"""
    Data0D = 0
    Data1D = 1
    Data2D = 2
    DataND = 3

    def __le__(self, other_dim: 'DataDim'):
        other_dim = enum_checker(DataDim, other_dim)
        return self.value.__le__(other_dim.value)

    def __lt__(self, other_dim: 'DataDim'):
        other_dim = enum_checker(DataDim, other_dim)
        return self.value.__lt__(other_dim.value)

    def __ge__(self, other_dim: 'DataDim'):
        other_dim = enum_checker(DataDim, other_dim)
        return self.value.__ge__(other_dim.value)

    def __gt__(self, other_dim: 'DataDim'):
        other_dim = enum_checker(DataDim, other_dim)
        return self.value.__gt__(other_dim.value)

    @property
    def dim_index(self):
        """int: the integer value of this dimension (0 for Data0D, 1 for Data1D, ...)"""
        return self.value

    @staticmethod
    def from_data_array(data_array: np.ndarray):
        """Get the DataDim corresponding to the shape of a numpy array

        A 1D array of size 1 is Data0D, other 1D arrays are Data1D, 2D arrays are Data2D and any array with
        more dimensions is DataND.
        """
        if len(data_array.shape) == 1 and data_array.size == 1:
            return DataDim['Data0D']
        elif len(data_array.shape) == 1 and data_array.size > 1:
            return DataDim['Data1D']
        elif len(data_array.shape) == 2:
            return DataDim['Data2D']
        else:
            return DataDim['DataND']


class DataSource(BaseEnum):
    """Enum for source of data"""
    raw = 0
    calculated = 1


class DataDistribution(BaseEnum):
    """Enum for distribution of data"""
    uniform = 0
    spread = 1


def _holds_labels(items) -> bool:
    """True if ``items`` is a (non empty) sequence of axis labels"""
    return isinstance(items, (list, tuple)) and len(items) > 0 and all(isinstance(item, str) for item in items)


def _infer_axes_indexes(axes: Iterable[Axis], distribution, data=None) -> List[Axis]:
    """The axes with the index of the dimension of the data they describe, when none of them was given an index

    The dimension is the one whose size is the size of the axis (the first free one, in the order of the axes, if
    several have it); without data, or if no dimension has the size of the axis, the position of the axis in the list
    is used. Only for uniform data, where each axis describes its own dimension (the navigation axes of spread data
    share one dimension).

    The axes given are left untouched (they can be used by other data): when an index is inferred, copies of the axes
    are returned.
    """
    axes = list(axes) if axes is not None else []
    if (len(axes) >= 1 and enum_checker(DataDistribution, distribution) == DataDistribution.uniform
            and all(isinstance(axis, Axis) and getattr(axis, '_index_is_default', False) for axis in axes)):
        # the data is a list of arrays, or an array (or a quantity) that will be put in a list
        first = data[0] if isinstance(data, (list, tuple)) and len(data) > 0 else data
        shape = tuple(np.shape(first)) if first is not None else ()
        free = list(range(max(len(shape), len(axes))))
        new_axes = []
        for position, axis in enumerate(axes):
            matching = [dim for dim in free if dim < len(shape) and shape[dim] == axis.size]
            if matching:
                dim = matching[0]
            else:  # nothing to match: the position if it is free, else the first free dimension
                dim = position if position in free else free[0]
            free.remove(dim)
            new_axis = copy.deepcopy(axis)
            new_axis.index = dim
            new_axis._index_is_default = False
            new_axes.append(new_axis)
        return new_axes
    return axes


def _labels_to_indexes(labels, axes) -> Tuple[int, ...]:
    """The indexes of the dimensions described by the axes labelled ``labels``

    A label that is not the one of an axis raises a KeyError, one shared by axes of several dimensions a ValueError
    (use the indexes then). The navigation axes of spread data share one dimension, which is returned once.
    """
    if isinstance(labels, str):
        labels = (labels,)
    indexes: List[int] = []
    for label in labels:
        if not isinstance(label, str):
            raise TypeError(f"Labels of axes are expected (strings), got {label!r}: use indexes with nav_indexes")
        found = sorted({int(axis.index) for axis in (axes or []) if getattr(axis, 'label', None) == label})
        if not found:
            raise KeyError(f"No axis labelled '{label}', the axes are: "
                           f"{[getattr(axis, 'label', None) for axis in (axes or [])]}")
        if len(found) > 1:
            raise ValueError(f"The label '{label}' is shared by axes of several dimensions {found}: "
                             f"use nav_indexes with the index of the dimension instead")
        if found[0] not in indexes:
            indexes.append(found[0])
    return tuple(indexes)


def _check_indexes(indexes):
    """Indexes (not labels) are expected: raise a TypeError helping to use nav_labels if labels were given"""
    if isinstance(indexes, str) or (isinstance(indexes, (list, tuple)) and any(isinstance(i, str) for i in indexes)):
        raise TypeError(f"nav_indexes expects indexes of dimensions, not labels ({indexes!r}): use nav_labels")
    return indexes


def _compute_slices_from_axis(axis: Axis, _slice, *ignored, is_index=True, **ignored_also):
    """Convert, if needed, a slice (or a number) defined on axis values into a slice (or an int) of indexes

    Value limits of slices are clipped to the axis range, can be given in any order and the axis can be ascending or
    descending.

    Raises
    ------
    ValueError
        if the slice defined by values does not select any point of the axis
    """
    if not is_index:
        if isinstance(_slice, (numbers.Number, Q_, str)):
            _slice = nearest_index(axis, _slice)
        elif _slice is Ellipsis:
            return _slice
        elif isinstance(_slice, slice) and not (_slice.start is None and
                _slice.stop is None and _slice.step is None):
            _slice = value_range_to_slice(axis, _slice.start, _slice.stop)  # the points with start <= value < stop
    return _slice


# extra attributes telling the modules what to do with a data (display, save): not propagated to the data derived from it
NOT_PROPAGATED_EXTRAS = ('do_plot', 'do_save')


class ExtraAttributesMixin:
    """Mixin for objects holding named extra attributes next to their regular ones

    The classes using it must set ``self.extra_attributes = []`` in their ``__init__`` before
    calling :meth:`add_extra_attribute`. The names listed in ``extra_attributes`` are the ones the
    serializers and the h5 savers write and read back (see :class:`Axis`, :class:`DataBase` and
    :class:`DataToExport`).

    Attributes
    ----------
    extra_attributes: list of str
        The names of the extra attributes
    """
    extra_attributes: List[str]

    def add_extra_attribute(self, **kwargs):
        """Add named attributes to this object, and remember their names in `extra_attributes`

        A warning is emitted for a value (or an item it holds) whose type cannot be saved in a h5 file,
        read back and transmitted: see :meth:`pymodaq_utils.utils.JsonConverter.trusted_types` for the
        supported types. The attribute is added anyway.
        """
        for key in kwargs:
            unsupported = JsonConverter.unsupported_type(kwargs[key])
            if unsupported is not None:
                user_warning(f'The extra attribute {key} of type {unsupported} cannot be saved and read back '
                             f'or transmitted, supported types are: {", ".join(JsonConverter.trusted_types())}',
                             stacklevel=3)
            if key not in self.extra_attributes:
                self.extra_attributes.append(key)
            setattr(self, key, kwargs[key])

    def _record_units_change(self, old_units: str, new_units: str):
        """Keep track of a conversion in the extra attribute ``units_history`` (for instance ``'nm->eV->THz'``)

        The extra attributes are kept by a conversion, but the ones that depend on the units (for instance the
        IRI of the unit in an ontology) were set for the units before the conversion. ``units_history`` tells
        that they may not describe the current units anymore.
        """
        if old_units == new_units:
            return
        history = getattr(self, UNITS_HISTORY, None) or old_units
        self.add_extra_attribute(**{UNITS_HISTORY: f'{history}->{new_units}'})


UNITS_HISTORY = 'units_history'  # name of the extra attribute listing the conversions of units


@ser_factory.register_decorator()
class Axis(ExtraAttributesMixin, SerializableBase):
    """Object holding info and data about physical axis of some data

    In case the axis's data is linear, store the info as a scale and offset else store the data

    Parameters
    ----------
    label: str
        The label of the axis, for instance 'time' for a temporal axis
    units: str
        The units of the data in the object, for instance 's' for seconds
    data: ndarray
        A 1D ndarray holding the data of the axis
    index: int
        an integer representing the index of the Data object this axis is related to
    scaling: float
        The scaling to apply to a linspace version in order to obtain the proper scaling
    offset: float
        The offset to apply to a linspace/scaled version in order to obtain the proper axis
    size: int
        The size of the axis array (to be specified if data is None)
    spread_order: int
        An integer needed in the case where data has a spread DataDistribution. It refers to the index along the data's
        spread_index dimension
    kwargs: named parameters
        All other parameters are stored dynamically using the name/value pair. The name of these
        extra parameters are added into the extra_attributes attribute (same pattern as
        :class:`DataWithAxes`). They are saved with the axis in the h5 files.

    Examples
    --------
    >>> axis = Axis('myaxis', units='seconds', data=np.array([1,2,3,4,5]), index=0)
    >>> axis = Axis('wavelength', 'nm', data=np.linspace(400, 700, 100),
    ...             quantity_kind='http://qudt.org/vocab/quantitykind/Wavelength')
    """

    base_type = 'Axis'

    def __new__(cls, *args, **kwargs):
        ser_factory.register_from_type(cls,
                                       cls.serialize,
                                       cls.deserialize)
        return super().__new__(cls)

    def __init__(self, label: str = '', units: str = '', data: Optional[Union[np.ndarray, pint.Quantity]] = None, index: Optional[int] = None,
                 scaling=None, offset=None, size=None, spread_order: int = 0, **kwargs):
        super().__init__()

        self.iaxis: SpecialSlicersData = SpecialSlicersData(self, False)
        self.vaxis: SpecialSlicersData = SpecialSlicersData(self, False, False)

        self._size = size
        self._data: Optional[np.ndarray] = None
        self._index: int = None  # type: ignore[assignment]  # set just below
        self._label: str = None  # type: ignore[assignment]  # set just below
        self._units: str = None  # type: ignore[assignment]  # set just below
        self._scaling = scaling
        self._offset = offset

        self.units = units
        self.label = label
        self.data = data
        self.index = 0 if index is None else index
        self._index_is_default = index is None  # not given: a DataWithAxes may infer it from the position of the axis
        self.spread_order = spread_order
        if (scaling is None or offset is None or size is None) and data is not None:
            self.get_scale_offset_from_data(data)
        self.extra_attributes: List[str] = []
        self.add_extra_attribute(**kwargs)

    @staticmethod
    def serialize(axis: Axis):
        """ Convert an Axis object into a bytes message together with the info to convert it back

        Parameters
        ----------
        axis: Axis

        Returns
        -------
        bytes: the total bytes message to serialize the Axis

        Notes
        -----

        The bytes sequence is constructed as:

        * serialize the axis label
        * serialize the axis units
        * serialize the axis array
        * serialize the axis
        * serialize the axis spread_order
        * serialize the dict of the extra attributes of the axis (name: value)

        The extra attributes were added at the end of the sequence: a message holding an axis can only be read
        by the same version of PyMoDAQ (the format has no version or length for the axis).
        """
        if not isinstance(axis, Axis):
            raise TypeError(f'{axis} should be a list, not a {type(axis)}')

        bytes_string = b''
        bytes_string += ser_factory.get_apply_serializer(axis.label)
        bytes_string += ser_factory.get_apply_serializer(axis.units)
        bytes_string += ser_factory.get_apply_serializer(axis.get_data())
        bytes_string += ser_factory.get_apply_serializer(axis.index)
        bytes_string += ser_factory.get_apply_serializer(axis.spread_order)
        bytes_string += ser_factory.get_apply_serializer(
            {name: getattr(axis, name) for name in axis.extra_attributes})
        return bytes_string

    @staticmethod
    def deserialize(bytes_str) -> Tuple[Axis, bytes]:
        """Convert bytes into an Axis object

        Convert the first bytes into an Axis reading first information about the Axis

        Returns
        -------
        Axis: the decoded Axis
        bytes: the remaining bytes string if any
        """
        axis_label, remaining_bytes = ser_factory.get_apply_deserializer(bytes_str, False)
        axis_units, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
        axis_array, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
        axis_index, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
        axis_spread_order, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes,
                                                                                False)
        extra_attributes, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)

        axis = Axis(axis_label, axis_units, data=axis_array, index=axis_index,
                    spread_order=axis_spread_order, **extra_attributes)
        return axis, remaining_bytes

    @staticmethod
    def from_quantity(quantity: pint.Quantity, label='axis', index=0) -> Axis:
        """Create an Axis whose data and units are those of a pint Quantity"""
        return Axis(label, str(quantity.units), data=quantity.magnitude,
                    index=index)

    def copy(self):
        """Return a shallow copy of this axis (its extra attributes are copied too)"""
        new_axis = copy.copy(self)
        new_axis.extra_attributes = list(self.extra_attributes)
        return new_axis

    def as_dwa(self, set_itself_as_axis=False) -> DataWithAxes:
        """Convert this axis to a DataRaw whose data are the axis values

        If `set_itself_as_axis` is False, the axes of the returned object are created with default values.
        """
        dwa = DataRaw(self.label, units=self.units,
                      data=[self.get_data()],
                      labels=[f'{self.label}_{self.units}'])
        if not set_itself_as_axis:
            dwa.create_missing_axes()
        else:
            dwa.axes = [self.copy()]
        return dwa

    @property
    def label(self) -> str:
        """str: get/set the label of this axis"""
        return self._label

    @label.setter
    def label(self, lab: str):
        if not isinstance(lab, str):
            raise TypeError('label for the Axis class should be a string')
        self._label = lab

    @property
    def units(self) -> str:
        """str: get/set the units for this axis without conversion (equivalent to
        force_units)"""
        return self._units

    @units.setter
    def units(self, units: str):
        self.force_units(units)

    def force_units(self, units: str):
        """ Change immediately the units to whatever else. Use this with care!"""
        units = check_units(units)
        self._units = units

    def _converted(self, units: str, data) -> 'Axis':
        """New axis in the given units: it has the extra attributes of this one, and the conversion is
        recorded in its ``units_history``"""
        new_axis = Axis(self.label, units, data=data)
        new_axis.index = self.index
        new_axis.spread_order = self.spread_order
        for name in self.extra_attributes:
            new_axis.add_extra_attribute(**{name: copy.deepcopy(getattr(self, name))})
        new_axis._record_units_change(self.units, units)
        return new_axis

    def units_as(self, units: str, inplace=True, context: Optional[str] = None, **context_kwargs):
        """Convert the axis to other units, optionally using a pint context

        If `inplace` is True the axis is modified and None is returned, else a new Axis is returned.
        The extra attributes are kept, and the conversion is added to the extra attribute `units_history`
        (for instance 'nm->eV'), as the extra attributes depending on the units may not describe the new units.
        """
        old_units = self.units
        if context is None:
            quantity = self.get_quantity().to(units)
        else:
            quantity = self.get_quantity().to(units, context, **context_kwargs)
        if inplace:
            self.data = quantity.magnitude
            self.force_units(units)
            self._record_units_change(old_units, units)
        else:
            return self._converted(units, quantity.magnitude)

    def to_reduced_units(self, inplace=False):
        """Convert the axis to reduced units (see :func:`dimensionless_aware_reduce_units`)

        If `inplace` is True the axis is modified and None is returned, else a new Axis is returned.
        The conversion is recorded as in :meth:`units_as`.
        """
        quantity = dimensionless_aware_reduce_units(self.get_quantity())
        if inplace:
            old_units = self.units
            self.data = quantity.magnitude
            self.force_units(str(quantity.units))
            self._record_units_change(old_units, self.units)
        else:
            return self._converted(str(quantity.units), quantity.magnitude)

    def to_base_units(self, inplace=False):
        """Convert the axis to pint base units

        If `inplace` is True the axis is modified and None is returned, else a new Axis is returned.
        The conversion is recorded as in :meth:`units_as`.
        """
        quantity = self.get_quantity().to_base_units()
        if inplace:
            old_units = self.units
            self.data = quantity.magnitude
            self.force_units(str(quantity.units))
            self._record_units_change(old_units, self.units)
        else:
            return self._converted(str(quantity.units), quantity.magnitude)

    @property
    def index(self) -> int:
        """int: get/set the index this axis corresponds to in a DataWithAxis object"""
        return self._index

    @index.setter
    def index(self, ind: int):
        self._check_index_valid(ind)
        self._index = ind
        self._index_is_default = False

    @property
    def data(self) -> Optional[np.ndarray]:
        """np.ndarray: get/set the data of Axis (None if the axis is linear, see :meth:`get_data`)"""
        return self._data

    @data.setter
    def data(self, data: Optional[Union[np.ndarray, pint.Quantity]]):
        if data is not None:
            data = self._check_data_valid(data)
            self.get_scale_offset_from_data(data)
            self._size = data.size
        elif self._size is None:
            self._size = 0
        self._data = data

    def get_data(self) -> np.ndarray:
        """Convenience method to obtain the axis data (usually None because scaling and offset are used)"""
        return self._data if self._data is not None else self._linear_data(self.size)

    def get_quantity(self) -> pint.Quantity:
        """ Convenience method to obtain the numerical data as a quantity array"""
        return Q_(self.get_data(), self.units)

    def get_data_at(self, indexes: Union[int, IterableType, slice]) -> Union[np.ndarray, np.generic]:
        """ Get data at specified indexes

        Parameters
        ----------
        indexes:
        """
        if not (isinstance(indexes, (np.ndarray, slice, int))):
            indexes = np.array(indexes)
        return self.get_data()[indexes]

    def get_scale_offset_from_data(self, data: Optional[Union[np.ndarray, pint.Quantity]] = None):
        """Get the scaling and offset from the axis's data

        If data is not None, extract the scaling and offset

        Parameters
        ----------
        data: ndarray
        """
        if data is None and self._data is not None:
            data = self._data
        data = cast(np.ndarray, data)  # as in the original code, None is not handled below

        if self.is_axis_linear(data):
            if len(data) == 1:
                self._scaling = 1
            else:
                self._scaling = np.mean(np.diff(data))
            self._offset = data[0]
            self._data = None
            self._size = len(data)

    def is_axis_linear(self, data=None):
        """Check if the axis values are linearly spaced

        Uses `data` if given, else the axis data. Returns False if there is no data.
        """
        if data is None:
            data = self.get_data()
        if data is not None:
            return np.allclose(np.diff(data), np.mean(np.diff(data)))
        else:
            return False

    @property
    def scaling(self):
        return self._scaling

    @scaling.setter
    def scaling(self, _scaling: float):
        self._scaling = _scaling

    @property
    def offset(self):
        return self._offset

    @offset.setter
    def offset(self, _offset: float):
        self._offset = _offset

    @property
    def size(self) -> int:
        """int: get/set the size/length of the 1D ndarray"""
        return self._size

    @size.setter
    def size(self, _size: int):
        if self._data is None:
            self._size = _size

    @property
    def axis_width(self) -> pint.Quantity:
        """get the width of the axis in axis unit

        That is the difference between the max value and the min value of the axis
        """
        if self.scaling is not None:
            return Q_(self.size * self.scaling, self.units)
        else:
            return Q_(self.get_data().max() - self.get_data().min(), self.units)
    @staticmethod
    def _check_index_valid(index: int):
        if not isinstance(index, int):
            raise TypeError('index for the Axis class should be a positive integer')
        elif index < 0:
            raise ValueError('index for the Axis class should be a positive integer')

    def _check_data_valid(self, data: Union[np.ndarray, pint.Quantity]) -> np.ndarray:
        if isinstance(data, Q_):
            self.units = str(data.units)
            data = data.magnitude
        if not isinstance(data, np.ndarray):
            raise TypeError(f'data for the Axis class should be a 1D numpy array')
        elif len(data.shape) != 1:
            raise ValueError(f'data for the Axis class should be a 1D numpy array')
        return data

    def _linear_data(self, nsteps: int):
        """create axis data with a linear version using scaling and offset"""
        return self._offset + self._scaling * np.linspace(0, nsteps-1, nsteps)

    def create_linear_data(self, nsteps:int):
        """replace the axis data with a linear version using scaling and offset"""
        self.data = self._linear_data(nsteps)

    @staticmethod
    def create_simple_linear_data(nsteps: int):
        """Return the array [0, 1, ..., nsteps-1]"""
        return np.linspace(0, nsteps-1, nsteps)

    def __len__(self):
        return self.size

    def _compute_slices(self, _slice, *ignored, is_index=True, **ignored_also):
        _slice = _compute_slices_from_axis(self, _slice, is_index=is_index)
        return _slice, _slice

    def _slicer(self, _slice, *ignored, is_index=True, **ignored_also):
        ax: Axis = copy.deepcopy(self)
        _slice, _slice = self._compute_slices(_slice, is_index=is_index)
        if isinstance(_slice, numbers.Number):
            ax.data = np.array([ax.get_data()[_slice]])
            return ax
        elif _slice is Ellipsis:
            return ax
        elif isinstance(_slice, slice):
            if ax.is_axis_linear():
                ax.get_scale_offset_from_data(ax.get_data().__getitem__(_slice))
            else:
                ax.data = ax.get_data().__getitem__(_slice)
            return ax

    def __getitem__(self, item):
        if hasattr(self, item):
            # for when axis was a dict
            deprecation_msg('attributes from an Axis object should not be fetched using __getitem__')
            return getattr(self, item)

    def __repr__(self):
        from pymodaq_data.summary import axis_one_line
        return axis_one_line(self)

    def __str__(self):
        from pymodaq_data.summary import axis_text
        return axis_text(self)

    def _repr_html_(self):
        from pymodaq_data.summary import axis_html
        return axis_html(self)

    def __mul__(self, scale: numbers.Real):
        if isinstance(scale, numbers.Real):
            ax = copy.deepcopy(self)
            if self.data is not None:
                ax.data *= scale  # type: ignore[assignment]
            else:
                ax._offset *= scale
                ax._scaling *= scale
            return ax

    def __add__(self, offset: numbers.Real):
        if isinstance(offset, numbers.Real):
            ax = copy.deepcopy(self)
            if self.data is not None:
                ax.data += offset  # type: ignore[assignment]
            else:
                ax._offset += offset
            return ax

    def __eq__(self, other: object):
        if isinstance(other, Axis):
            eq = self.label == other.label
            eq = eq and (Unit(self.units).is_compatible_with(other.units))
            eq = eq and (self.index == other.index)
            if self.data is not None and other.data is not None:
                eq = eq and (np.allclose(Q_(self.data, self.units),
                                         Q_(other.data, other.units)))
            else:
                eq = eq and (np.allclose(Q_(self.offset, self.units),
                                         Q_(other.offset, other.units)))
                eq = eq and (np.allclose(Q_(self.scaling, self.units),
                                         Q_(other.scaling, other.units)))

            return eq
        else:
            return False

    def mean(self):
        """Mean value of the axis (for linear axes, the value at the middle of the axis)"""
        if self._data is not None:
            return np.mean(self._data)
        else:
            return self.offset + self.size / 2 * self.scaling

    def flip(self):
        """ flip the direction of the axis"""
        self.data = self.get_data()[::-1]


    def min(self):
        """Minimum value of the axis"""
        if self._data is not None:
            return np.min(self._data)
        else:
            return self.offset + (self.size * self.scaling if self.scaling < 0 else 0)

    def max(self):
        """Maximum value of the axis"""
        if self._data is not None:
            return np.max(self._data)
        else:
            return self.offset + (self.size * self.scaling if self.scaling > 0 else 0)

    def find_index(self, threshold: Union[float, numbers.Number, pint.Quantity]) -> int:
        """find the index of the threshold value within the axis"""
        if isinstance(threshold, Q_):
            threshold = threshold.m_as(self.units)
        if threshold <= self.min():
            return 0
        elif threshold >= self.max():
            return len(self)
        elif self._data is not None:
            return mutils.find_index(self._data, threshold)[0][0]  # type: ignore[arg-type]  # a Quantity is converted above
        else:
            return int((threshold - self.offset) / self.scaling)

    def find_indexes(self, thresholds: Union[numbers.Number, IterableType[Union[float, numbers.Number, pint.Quantity]]]
                     ) -> IterableType[int]:
        """Find the indexes of several values within the axis, see :meth:`find_index`"""
        if isinstance(thresholds, numbers.Number):
            thresholds = [thresholds]
        return [self.find_index(threshold) for threshold in thresholds]


@ser_factory.register_decorator()
class NavAxis(Axis):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        deprecation_msg('NavAxis should not be used anymore, please use Axis object with correct index.'
                        'The navigation index should be specified in the Data object')


class DataLowLevel:
    """Abstract object for all Data Object

    Parameters
    ----------
    name: str
        the identifier of the data

    Attributes
    ----------
    name: str
    timestamp: float
        Time in seconds since epoch. See method time.time()
    """

    def __init__(self, name: str):
        self._timestamp = time()
        self._name = name

    @property
    def name(self):
        """Get/Set the identifier of the data"""
        return self._name

    @name.setter
    def name(self, other_name: str):
        self._name = str(other_name)

    @property
    def timestamp(self):
        """Get/Set the timestamp of when the object has been created"""
        return self._timestamp

    @timestamp.setter
    def timestamp(self, timestamp: float):
        """The timestamp of when the object has been created"""
        self._timestamp = timestamp


class DataBase(ExtraAttributesMixin, DataLowLevel, NDArrayOperatorsMixin):
    """Base object to store homogeneous data and metadata generated by pymodaq's objects.

    To be inherited for real data

    Parameters
    ----------
    name: str
        the identifier of these data
    source: DataSource or str
        Enum specifying if data are raw or processed (for instance from roi)
    dim: DataDim or str
        The identifier of the data type
    distribution: DataDistribution or str
        The distribution type of the data: uniform if distributed on a regular grid or spread if on
        specific unordered points
    data: list of ndarray or Quantities
        The data the object is storing. In case of Quantities, the object units attribute will
        be forced to the unit of this quantity, ignoring the units argument.
    labels: list of str
        The labels of the data nd-arrays
    origin: str
        An identifier of the element where the data originated, for instance the DAQ_Viewer's name.
        Used when appending DataToExport in DAQ_Scan to disintricate from which origin data comes
        from when scanning multiple detectors.
    units: str
        A unit string identifier as specified in the UnitRegistry of the pint module

    kwargs: named parameters
        All other parameters are stored dynamically using the name/value pair. The name of these
        extra parameters are added into the extra_attributes attribute

    Attributes
    ----------
    name: str
        the identifier of these data
    source: DataSource or str
        Enum specifying if data are raw or processed (for instance from roi)
    dim: DataDim or str
        The identifier of the data type
    distribution: DataDistribution or str
        The distribution type of the data: uniform if distributed on a regular grid or spread if on specific
        unordered points
    data: list of ndarray
        The data the object is storing
    labels: list of str
        The labels of the data nd-arrays
    origin: str
        An identifier of the element where the data originated, for instance the DAQ_Viewer's name. Used when appending
        DataToExport in DAQ_Scan to disintricate from which origin data comes from when scanning multiple detectors.
    shape: Tuple[int, ...]
        The shape of the underlying data
    size: int
        The size of the ndarrays stored in the object
    length: int
        The number of ndarrays stored in the object
    extra_attributes: List[str]
        list of string giving identifiers of the attributes added dynamically at the initialization (for instance
        to save extra metadata using the DataSaverLoader

    See Also
    --------
    DataWithAxes, DataFromPlugins, DataRaw, DataSaverLoader

    Examples
    --------
    >>> import numpy as np
    >>> from pymodaq.utils.data import DataBase, DataSource, DataDim, DataDistribution
    >>> data = DataBase('mydata', source=DataSource['raw'], dim=DataDim['Data1D'], \
    distribution=DataDistribution.uniform, data=[np.array([1.,2.,3.]), np.array([4.,5.,6.])],\
    labels=['channel1', 'channel2'], origin='docutils code')
    >>> data.dim
    <DataDim.Data1D: 1>
    >>> data.source
    <DataSource.raw: 0>
    >>> data.shape
    (3,)
    >>> data.length
    2
    >>> data.size
    3
    """

    base_type = 'Data'

    def __new__(cls, *args, **kwargs):
        if not pint.compat.is_upcast_type(cls):
            upcast_type_map.update({f'{cls.__module__}.{cls.__name__}': None})
            # this will make sure, these
            # objects are not wrapped by pint
        return super().__new__(cls)

    def __init__(self, name: str,
                 source: Union[DataSource, str] = None,  # type: ignore[assignment]  # required: None raises a ValueError
                 dim: Optional[Union[DataDim, str]] = None,
                 distribution: Union[DataDistribution, str] = DataDistribution.uniform,
                 data: Optional[List[np.ndarray]] = None,
                 labels: Optional[List[str]] = None, origin: str = '',
                 units: str = '',
                 **kwargs):

        super().__init__(name=name)
        self._iter_index = 0
        self._shape: Tuple[int, ...] = None  # type: ignore[assignment]  # set by the data setter
        self._size: int = None  # type: ignore[assignment]  # set by the data setter
        self._data: List[np.ndarray] = None  # type: ignore[assignment]  # set by the data setter
        self._length: int = None  # type: ignore[assignment]  # set by the data setter
        self._labels: List[str] = None  # type: ignore[assignment]  # set by _check_labels
        self._dim = dim
        self._units = check_units(units)
        self._errors: Optional[Sequence[np.ndarray]] = None
        self.origin = origin
        self._averaged = False
        self._n_averaged = 0

        source = enum_checker(DataSource, source)
        self._source = source

        distribution = enum_checker(DataDistribution, distribution)
        self._distribution = distribution

        self.data = data  # dim consistency is actually checked within the setter method

        self._check_labels(labels)
        self.extra_attributes: List[str] = []
        self.add_extra_attribute(**kwargs)

    @property
    def units(self):
        return self._units

    @units.setter
    def units(self, units: str):
        units = check_units(units)
        self.units_as(units, inplace=True)

    def units_as(self, units: str, inplace=True, context: Optional[str] = None,
                 **context_kwargs) -> 'DataBase':
        """ Set the object units to the new one (if possible)

        Parameters
        ----------
        units: str
            The new unit to convert the data to
        inplace: bool
            default True.
            If True replace the data's arrays by array in the new units
            If False, return a new data object
        context: str
            See pint documentation
        """
        arrays = []
        try:
            for ind_array in range(len(self)):
                if context is None:
                    arrays.append(
                        self.quantities[ind_array].to(units).magnitude)
                else:
                    arrays.append(
                        self.quantities[ind_array].to(units, context, **context_kwargs).magnitude)

        except pint.errors.DimensionalityError as e:
            raise DataUnitError(
                f'Cannot change the Data units to {units} \n'
                f'{e}')

        if inplace:
            old_units = self._units
            self.data = arrays
            self._units = units
            self._record_units_change(old_units, units)
            return self
        else:
            new_data = copy.deepcopy(self)
            new_data.data = arrays
            new_data._units = units
            new_data._record_units_change(self._units, units)
            return new_data

    def force_units(self, units: str):
        """ Change immediately the units to whatever else. Use this with care!"""
        self._units = units

    def to_base_units(self):
        dwa = self.deepcopy()
        data_quantities = [quantity.to_base_units() for quantity in self.quantities]
        dwa.data = [quantity.magnitude for quantity in data_quantities]
        dwa.force_units(str(data_quantities[0].units))
        dwa._record_units_change(self.units, dwa.units)
        return dwa

    def value(self, units: Optional[str] = None) -> float:
        """Returns the underlying float value (of the first elt in the data list) if this data
        holds only a float otherwise returns a mean of the underlying data

        Parameters
        ----------

        units: str
            if unit is compatible with self.units, convert the data to these new units before
            getting the value


        """
        if self.length == 1 and self.size == 1:
            if units is not None:
                data = Q_(float(self.data[0][0]), self.units)
                return data.m_as(units)
            else:
                return float(self.data[0][0])
        else:
            if units is not None:
                data = Q_(float(np.mean(self.data[0])), self.units)
                return data.m_as(units)
            else:
                return float(np.mean(self.data[0]))

    def values(self, units: Optional[str] = None) -> List[float]:
        """Returns the underlying float value (for each data array in the data list) if this data
        holds only a float otherwise returns a mean of the underlying data"""
        if self.length == 1 and self.size == 1:
            if units is not None:
                return [float(Q_(data_array[0], self.units).m_as(units))
                        for data_array in self.data]
            else:
                return [float(data_array[0])
                        for data_array in self.data]
        else:
            if units is not None:
                return [float(Q_(np.mean(data_array), self.units).m_as(units))
                        for data_array in self.data]
            else:
                return [float(np.mean(data_array)) for data_array in self.data]

    def equal_to(self, other: 'DataBase', epsilon: Union[float, pint.Quantity])-> bool:
        """ Check if two data object are equal within epsilon

        Two data objects that do not have the same number of arrays or arrays of the same shapes are never equal
        """
        if isinstance(epsilon, numbers.Number):
            epsilon = Q_(epsilon, self.units)
        if len(self) != len(other) or any(np.shape(mine) != np.shape(theirs)
                                          for mine, theirs in zip(self.data, other.data)):
            return False
        try:
            # using below epsilon - Q_(0, self.units) to handle units with offset/scaling like
            # °C and °F where the diff produce a derived unit (delta_degree_Celsius) that do
            # not compare well to epsilon itself. While epsilon - Q_(0, self.units) is not changing
            # the value but produce similar delta units!
            return bool(np.all([np.abs(self.quantities[ind] - other.quantities[ind])
                                <= (epsilon - Q_(0, self.units)) for ind in range(len(self))]))
        except pint.errors.DimensionalityError as e:
            return False

    def as_dte(self, name: str = 'mydte') -> DataToExport:
        """Convenience method to wrap the DataWithAxes object into a DataToExport"""
        return DataToExport(name, data=[self])  # type: ignore[list-item]  # a DataWithAxes in practice

    def split_as_dte(self, name: str = 'mydte') -> DataToExport:
        """ Convenience method to split each ndarray into a DataWithAxes object """
        return DataToExport(name, data=[type(self)(self.labels[ind],  # type: ignore[misc]  # a DataWithAxes in practice
                                                   source=self.source,
                                                   dim=self.dim,
                                                   data=[array],
                                                   labels=[self.labels[ind]],
                                                   axes=deepcopy(self.axes),  # type: ignore[attr-defined]
                                                   units=self.units,
                                                   ) for ind, array in enumerate(self)])

    def get_full_name(self) -> str:
        """Get the data ful name including the origin attribute into the returned value

        Returns
        -------
        str: the name of the ataWithAxes data constructed as : origin/name

        Examples
        --------
        d0 = DataBase(name='datafromdet0', origin='det0')
        """
        return f'{self.origin}/{self.name}'

    @staticmethod
    def get_origin_name_from_full_name(full_name: str):
        """ Standardize the obtention of the origin and name from the full name expression

        Origin is always the first bit before the first '/' character while the name will be the remaining characters
        """
        name_bits = full_name.split('/')
        origin = name_bits[0]
        name = full_name.split(f'{origin}/')[1]
        return origin, name

    def __repr__(self):
        return (f'{self.__class__.__name__} <{self.name}> '
                f'<u: {self.units}> '
                f'<{self.dim}> <{self.source}> <{self.shape}>')

    def __len__(self):
        return self.length

    def __iter__(self):
        self._iter_index = 0
        return self

    def __next__(self):
        if self._iter_index < len(self):
            self._iter_index += 1
            return self.data[self._iter_index-1]
        else:
            raise StopIteration

    def __getitem__(self, item) -> np.ndarray:
        if (isinstance(item, int) and item < len(self)) or isinstance(item, slice):
            return self.data[item]  # type: ignore[return-value]  # a list for a slice
        elif isinstance(item, str):
            if item in self.labels:
                return self.data[self.labels.index(item)]
            raise DataKeyError(f"No channel labelled '{item}', the channels are: {self.labels}")
        else:
            raise IndexError(f'The index should be an integer lower than the data length or the label of a channel')

    @property
    def array(self) -> np.ndarray:
        """The numpy array of the data when it holds a single one (``dwa.data[0]``)

        Raises
        ------
        ValueError
            If there are several arrays (channels): use ``dwa['label']`` or ``dwa.data``
        """
        if len(self.data) != 1:
            raise ValueError(f'{self.name} holds {len(self.data)} arrays, get one with dwa[label] '
                             f'(labels: {self.labels}) or dwa.data[index]')
        return self.data[0]

    @property
    def quantity(self) -> Any:
        """The single array of the data with its units, as a pint quantity (see :attr:`array`)"""
        return Q_(self.array, self.units)

    def __setitem__(self, key, value):
        if isinstance(key, int) and key < len(self) and isinstance(value, np.ndarray) and value.shape == self.shape:
            self.data[key] = value
        else:
            raise IndexError(f'The index should be an positive integer lower than the data length')

    def __array_ufunc__(self, ufunc, method, *inputs, **kwargs):
        ufunc_name = ufunc.__name__
        if ufunc_name not in HANDLED_UFUNCS:
            raise NotImplementedError
        else:
            ufunc = HANDLED_UFUNCS[ufunc_name]
        if method == '__call__':
            elts = process_arguments_for_ufuncs(self, inputs)
            dwa = self.deepcopy()
            dwa.name = f'{self.name}_{ufunc_name}'
            units = dwa.units
            ufunc_results = [ufunc(*zipped, **kwargs) for zipped in list(zip(*elts))]
            if isinstance(ufunc_results[0], Q_):
                ufunc_results = [dimensionless_aware_reduce_units(ufunc_result) for ufunc_result in ufunc_results]
                units = str(ufunc_results[0].units)
                ufunc_results = [ufunc_result.magnitude for ufunc_result in ufunc_results]
            dwa.data = ufunc_results
            dwa.force_units(units)
            return dwa
        else:
            return NotImplemented

    def __array_function__(self, func, types, args, kwargs):
        func_name = func.__name__
        if func_name not in HANDLED_FUNCTIONS:
            return NotImplemented
        else:
            func = HANDLED_FUNCTIONS[func_name]
        if not all(issubclass(t, self.__class__) for t in types):
            return NotImplemented
        return func(*args, **kwargs)

    def _comparison_common(self, other, operator='__eq__'):
        if isinstance(other, DataBase):
            if not (  # no more checking for name equality but take care ot the pop/remove methods
                    len(self) == len(other) and
                    Unit(self.units).is_compatible_with(other.units)):
                return False
            if self.dim != other.dim:
                return False
            eq = True
            for ind in range(len(self)):
                if self[ind].shape != other[ind].shape:
                    eq = False
                    break
                if operator == '__eq__':
                    eq = eq and np.allclose(self.quantities[ind], other.quantities[ind], equal_nan=True)
                else:
                    eq = eq and np.all(getattr(self.quantities[ind], operator)(other.quantities[ind]))
            # extra attributes are not relevant as they may contain module specific data...
            # eq = eq and (self.extra_attributes == other.extra_attributes)
            # for attribute in self.extra_attributes:
            #     eq = eq and (getattr(self, attribute) == getattr(other, attribute))
            return eq
        elif isinstance(other, numbers.Number):
            return np.all(getattr(self[0], operator)(other))
        else:
            raise TypeError()

    def __bool__(self):
        return all([np.all(array) for array in self])

    def __eq__(self, other):
        return self._comparison_common(other, '__eq__')

    def __ne__(self, other):
        return not self.__eq__(other)

    def __le__(self, other):
        return self._comparison_common(other, '__le__')

    def __lt__(self, other):
        return self._comparison_common(other, '__lt__')

    def __ge__(self, other):
        return self._comparison_common(other, '__ge__')

    def __gt__(self, other):
        return self._comparison_common(other, '__gt__')

    def deepcopy(self):
        """Return a deep copy of this object"""
        return copy.deepcopy(self)

    @property
    def averaged(self) -> bool:
        """ Get/Set a boolean depending if self is the result of an average operation

        See Also
        --------
        n_averaged
        average
        """
        return self._averaged

    @averaged.setter
    def averaged(self, status: bool):
        self._averaged = status

    @property
    def n_averaged(self) -> int:
        """ Get/set the number of averaging that resulted in this data

        See Also
        --------
        averaged
        average
        """
        return self._n_averaged

    @n_averaged.setter
    def n_averaged(self, n_data: int):
        """ Return the number of averaging that resulted in this data

        See Also
        --------
        averaged
        """
        self._n_averaged = n_data

    def average(self, other: 'DataBase', weight: int) -> 'DataBase':
        """ Compute the weighted average between self and other DataBase

        Parameters
        ----------
        other_data: DataBase
        weight: int
            The weight the 'other' holds with respect to self
        Returns
        -------
        DataBase: the averaged DataBase object
        """
        if isinstance(other, DataBase) and len(other) == len(self) and isinstance(weight, numbers.Number):
            # the operators are inherited from NDArrayOperatorsMixin, untyped for mypy
            averaged_data = cast(DataBase, (other * weight + self) / (weight + 1))
            averaged_data.name = self.name
            averaged_data.add_extra_attribute(**{Averaging.AVERAGED: True,
                                                 Averaging.N_AVERAGED: weight + 1})
            return averaged_data
        else:
            raise TypeError(f'Could not average a {other.__class__.__name__} or a {self.__class__.__name__} '
                            f'of a different length')

    def abs(self):
        """ Take the absolute value of itself"""
        return np.abs(self)

    def angle(self):
        """ Take the phase value of itself"""
        dwa_angle = np.angle(self)
        dwa_angle.force_units('rad')
        return dwa_angle

    def unwrap(self):
        """ unwrap the underlying array (should be angles otherwise meaningless)"""
        return np.unwrap(self)

    def real(self):
        """ Take the real part of itself"""
        return np.real(self)

    def imag(self):
        """ Take the imaginary part of itself"""
        return np.imag(self)

    def flipud(self):
        """Reverse the order of elements along axis 0 (up/down)"""
        new_data = copy.copy(self)
        new_data.data = [np.flipud(dat) for dat in new_data]
        return new_data

    def fliplr(self):
        """Reverse the order of elements along axis 1 (left/right)"""
        new_data = copy.copy(self)
        new_data.data = [np.fliplr(dat) for dat in new_data]
        return new_data


    def append(self, data: DataWithAxes):
        """Append data content if the underlying arrays have the same shape and compatible units"""
        for dat in data:
            if dat.shape != self.shape:
                raise DataShapeError('Cannot append those ndarrays, they don\'t have the same shape'
                                     ' as self')
        self.data += [Q_(data_array, data.units).m_as(self.units) for data_array in data.data]
        self.labels.extend(data.labels)

    def pop(self, index: int) -> DataBase:
        """ Returns a copy of self but with data taken at the specified index"""
        dwa = self.deepcopy()
        dwa.data = [dwa.data[index]]
        dwa.labels = [dwa.labels[index]]
        return dwa

    @property
    def shape(self):
        """The shape of the nd-arrays"""
        return self._shape

    def stack_as_array(self, axis=0, dtype=None) -> np.ndarray:
        """ Stack all data arrays in a single numpy array

        Parameters
        ----------
        axis: int
            The new stack axis index, default 0
        dtype: str or np.dtype
            the dtype of the stacked array

        Returns
        -------
        np.ndarray

        See Also
        --------
        :meth:`np.stack`
        """

        return np.stack(self.data, axis=axis, dtype=dtype)

    @property
    def size(self):
        """The size of the nd-arrays"""
        return self._size

    @property
    def dim(self):
        """DataDim: the enum representing the dimensionality of the stored data"""
        return self._dim

    def set_dim(self, dim: Union[DataDim, str]):
        """Addhoc modification of dim independantly of the real data shape,
        should be used with extra care"""
        self._dim = enum_checker(DataDim, dim)

    @property
    def source(self):
        """DataSource: the enum representing the source of the data"""
        return self._source

    @source.setter
    def source(self, source_type: Union[str, DataSource]):
        """DataSource: the enum representing the source of the data"""
        source_type = enum_checker(DataSource, source_type)
        self._source = source_type

    @property
    def distribution(self):
        """DataDistribution: the enum representing the distribution of the stored data"""
        return self._distribution

    @property
    def length(self):
        """The length of data. This is the length of the list containing the nd-arrays"""
        return self._length

    @property
    def labels(self):
        return self._labels

    @labels.setter
    def labels(self, labels: Optional[List[str]]):
        self._check_labels(labels)

    def _check_labels(self, labels: Optional[List[str]]):
        if labels is None:
            labels = []
        else:
            labels = labels[:]
        while len(labels) < self.length:
            labels.append(f'CH{len(labels):02d}')
        self._labels = labels

    def get_data_index(self, index: int = 0) -> np.ndarray:
        """Get the data by its index in the list, same as self[index]"""
        return self.data[index]

    def _check_data_type(self, data: Any) -> List[np.ndarray]:
        """Make sure data is a list of non-empty nd-arrays.

        A single ndarray, quantity or number is wrapped in a list (with a warning), quantities are
        converted to arrays (and set the units of the object). A TypeError is raised otherwise.
        """
        if data is None:
            raise TypeError('Data should be a non-empty list of non-empty numpy arrays')

        # Convert single Q_, ndarray, or Number to a list
        if not isinstance(data, list):
            if isinstance(data, Q_):
                self.force_units(str(data.units))
                data = [data.magnitude]
            elif isinstance(data, np.ndarray):
                warnings.warn(DataTypeWarning('Your data should be a list of numpy arrays, not just a single numpy array. Wrapping it in a list.'))
                data = [data]
            elif isinstance(data, numbers.Number):
                warnings.warn(DataTypeWarning('Your data should be a list of numpy arrays, not just a single number. Wrapping it in a list.'))
                data = [np.array([data])]
            else:
                raise TypeError('Data should be a non-empty list of non-empty numpy arrays')

        # Validate the list
        if not data or not all(isinstance(item, (np.ndarray, Q_)) for item in data):
            raise TypeError('Data should be a non-empty list of non-empty numpy arrays')

        # Check for non-empty arrays
        if any(len(item.shape) == 0 for item in data):
            raise TypeError('Data should be a non-empty list of non-empty numpy arrays')

        # Convert Q_ to magnitude
        if isinstance(data[0], Q_):
            self.force_units(str(data[0].units))
            data = [array.magnitude for array in data]

        return data

    def check_shape_from_data(self, data: List[np.ndarray]):
        """Set the shape of the object from the first array of `data`"""
        self._shape = data[0].shape

    @staticmethod
    def _get_dim_from_data(data: List[np.ndarray]) -> DataDim:
        shape = data[0].shape
        size = data[0].size
        if len(shape) == 1 and size == 1:
            dim = DataDim['Data0D']
        elif len(shape) == 1 and size > 1:
            dim = DataDim['Data1D']
        elif len(shape) == 2:
            dim = DataDim['Data2D']
        else:
            dim = DataDim['DataND']
        return dim

    def get_dim_from_data(self, data: List[np.ndarray]):
        """Get the dimensionality DataDim from data"""
        self.check_shape_from_data(data)
        self._size = data[0].size
        self._length = len(data)
        if len(self._shape) == 1 and self._size == 1:
            dim = DataDim['Data0D']
        elif len(self._shape) == 1 and self._size > 1:
            dim = DataDim['Data1D']
        elif len(self._shape) == 2:
            dim = DataDim['Data2D']
        else:
            dim = DataDim['DataND']
        return dim

    def _check_shape_dim_consistency(self, data: List[np.ndarray]):
        """Process the dim from data or make sure data and DataDim are coherent"""
        dim = self.get_dim_from_data(data)
        if self._dim is None:
            self._dim = dim
        else:
            self._dim = enum_checker(DataDim, self._dim)
            if self._dim != dim:
                warnings.warn(
                    DataDimWarning('The specified dimensionality is not coherent with the data '
                                   'shape, replacing it'))
                self._dim = dim

    def _check_same_shape(self, data: List[np.ndarray]):
        """Check that all nd-arrays have the same shape"""
        for dat in data:
            if dat.shape != self.shape:
                raise DataShapeError('The shape of the ndarrays in data is not the same')

    @property
    def quantities(self) -> list[pint.Quantity]:
        """ Get the arrays as pint quantities (with units)"""
        return [Q_(array, self.units) for array in self.data]

    @property
    def data(self) -> List[np.ndarray]:
        """List[np.ndarray]: get/set (and check) the data the object is storing"""
        return self._data

    @data.setter
    def data(self, data: Optional[List[Any]]):
        arrays = self._check_data_type(data)
        self._check_shape_dim_consistency(arrays)
        self._check_same_shape(arrays)
        self._data = arrays

    def to_dict(self):
        """ Get the data arrays into dictionary whose keys are the labels"""
        data_dict = OrderedDict([])
        for ind in range(len(self)):
            data_dict[self.labels[ind]] = self[ind]
        return data_dict

    def to_dB(self) -> DataBase:
        """ Get a new data object in decibels

        new in 4.3.0
        """
        return 10 * np.log10(self / np.max(self))  # type: ignore[call-overload]


class AxesManagerBase:
    def __init__(self, data_shape: Tuple[int, ...], axes: List[Axis], nav_indexes=None, sig_indexes=None, **kwargs):
        self._data_shape = data_shape[:]  # initial shape needed for self._check_axis
        self._axes = axes[:]
        self._nav_indexes = nav_indexes
        self._sig_indexes = sig_indexes if sig_indexes is not None else self.compute_sig_indexes()

        self._check_axis(self._axes)
        self._manage_named_axes(self._axes, **kwargs)

    @property
    def axes(self):
        return self._axes

    @axes.setter
    def axes(self, axes: List[Axis]):
        self._axes = axes[:]
        self._check_axis(self._axes)

    @abstractmethod
    def _check_axis(self, axes):
        ...

    @abstractmethod
    def get_sorted_index(self, axis_index: int = 0, spread_index=0
                         ) -> Tuple[Optional[np.ndarray], Optional[Tuple[Any, ...]]]:
        """ Get the index to sort the specified axis

        Parameters
        ----------
        axis_index: int
            The index along which one should sort the data
        spread_index: int
            for spread data only, specifies which spread axis to use

        Returns
        -------
        np.ndarray: the sorted index from the specified axis
        tuple of indexes (arrays and Ellipsis):
            used to slice the underlying data

        Both are None if the axis is absent
        """
        ...

    def compute_sig_indexes(self):
        _shape = list(self._data_shape)
        indexes = list(np.arange(len(self._data_shape)))
        for index in self.nav_indexes:
            if index in indexes:
                indexes.pop(indexes.index(index))
        return tuple(indexes)

    def _has_get_axis_from_index(self, index: int):
        """Check if the axis referred by a given data dimensionality index is present

        Returns
        -------
        bool: True if the axis has been found else False
        Axis or None: return the axis instance if has the axis else None
        """
        if index > len(self._data_shape) or index < 0:
            raise IndexError('The specified index does not correspond to any data dimension')
        for axis in self.axes:
            if axis.index == index:
                return True, axis
        return False, None

    def _manage_named_axes(self, axes, x_axis=None, y_axis=None, nav_x_axis=None, nav_y_axis=None):
        """This method make sur old style Data is still compatible, especially when using x_axis or y_axis parameters"""
        modified = False
        if x_axis is not None:
            modified = True
            index = 0
            if len(self._data_shape) == 1 and not self._has_get_axis_from_index(0)[0]:
                # in case of Data1D the x_axis corresponds to the first data dim
                index = 0
            elif len(self._data_shape) == 2 and not self._has_get_axis_from_index(1)[0]:
                # in case of Data2D the x_axis corresponds to the second data dim (columns)
                index = 1
            axes.append(Axis(x_axis.label, x_axis.units, x_axis.data, index=index))

        if y_axis is not None:

            if len(self._data_shape) == 2 and not self._has_get_axis_from_index(0)[0]:
                modified = True
                # in case of Data2D the y_axis corresponds to the first data dim (lines)
                axes.append(Axis(y_axis.label, y_axis.units, y_axis.data, index=0))

        if nav_x_axis is not None:
            if len(self.nav_indexes) > 0:
                modified = True
                # in case of DataND the y_axis corresponds to the first data dim (lines)
                axes.append(Axis(nav_x_axis.label, nav_x_axis.units, nav_x_axis.data, index=self._nav_indexes[0]))

        if nav_y_axis is not None:
            if len(self.nav_indexes) > 1:
                modified = True
                # in case of Data2D the y_axis corresponds to the first data dim (lines)
                axes.append(Axis(nav_y_axis.label, nav_y_axis.units, nav_y_axis.data, index=self._nav_indexes[1]))

        if modified:
            self._check_axis(axes)

    @property
    def shape(self) -> Tuple[int, ...]:
        # self._data_shape = self.compute_shape_from_axes()
        return self._data_shape

    @abstractmethod
    def compute_shape_from_axes(self):
        ...

    @property
    def sig_shape(self) -> tuple:
        return tuple([self.shape[ind] for ind in self.sig_indexes])

    @property
    def nav_shape(self) -> tuple:
        return tuple([self.shape[ind] for ind in self.nav_indexes])

    def append_axis(self, axis: Axis):
        """Append an axis to the axes and check that the resulting axes are valid"""
        self._axes.append(axis)
        self._check_axis([axis])

    @property
    def nav_indexes(self) -> Tuple[int, ...]:
        return self._nav_indexes

    @nav_indexes.setter
    def nav_indexes(self, nav_indexes: IterableType[int]):
        if isinstance(nav_indexes, Iterable):
            nav_indexes = tuple(_check_indexes(nav_indexes))
            valid = True
            for index in nav_indexes:
                if index not in self.get_axes_index():
                    logger.warning('Could not set the corresponding nav_index into the data object, not enough'
                                   ' Axis declared')
                    valid = False
                    break
            if valid:
                self._nav_indexes = nav_indexes
        else:
            logger.warning('Could not set the corresponding sig_indexes into the data object, should be an iterable')
        self.sig_indexes = self.compute_sig_indexes()
        self.shape

    @property
    def sig_indexes(self) -> Tuple[IndexType, ...]:  # numpy integers if computed from the shape
        return self._sig_indexes

    @sig_indexes.setter
    def sig_indexes(self, sig_indexes: IterableType[int]):
        if isinstance(sig_indexes, Iterable):
            sig_indexes = tuple(sig_indexes)
            valid = True
            for index in sig_indexes:
                if index in self._nav_indexes:
                    logger.warning('Could not set the corresponding sig_index into the axis manager object, '
                                   'the axis is already affected to the navigation axis')
                    valid = False
                    break
                if index not in self.get_axes_index():
                    logger.warning('Could not set the corresponding nav_index into the data object, not enough'
                                   ' Axis declared')
                    valid = False
                    break
            if valid:
                self._sig_indexes = sig_indexes
        else:
            logger.warning('Could not set the corresponding sig_indexes into the data object, should be an iterable')

    @property
    def nav_axes(self) -> List[int]:
        deprecation_msg('nav_axes parameter should not be used anymore, use nav_indexes')
        return self._nav_indexes

    @nav_axes.setter
    def nav_axes(self, nav_indexes: List[int]):
        deprecation_msg('nav_axes parameter should not be used anymore, use nav_indexes')
        self.nav_indexes = nav_indexes

    @abstractmethod
    def get_shape_from_index(self, index: IndexType) -> int:
        """Get the data shape at the given index"""
        ...

    def get_axes_index(self) -> List[int]:
        """Get the index list from the axis objects"""
        return [axis.index for axis in self._axes]

    @abstractmethod
    def get_axis_from_index(self, index: IndexType, create: bool = False) -> List[Optional[Axis]]:
        ...

    def get_axis_from_index_spread(self, index: int, spread_order: int) -> Optional[Axis]:
        """Only valid for Spread data

        In spread mode, different nav axes have the same index (but not the same spread_order integer value)
        """
        ...

    def get_nav_axes(self) -> List[Axis]:
        """Get the navigation axes corresponding to the data

        Use get_axis_from_index for all index in self.nav_indexes, but in spread distribution, one index may
        correspond to multiple nav axes, see Spread data distribution


        """
        return list(mutils.flatten([copy.copy(self.get_axis_from_index(index, create=True))
                                    for index in self.nav_indexes]))

    def get_signal_axes(self):
        """Get the signal axes (axes whose index is not a navigation one) of size larger than 1"""
        if self.sig_indexes is None:
            self._sig_indexes = tuple([int(axis.index) for axis in self.axes if axis.index not in self.nav_indexes])
        axes = []
        for index in self._sig_indexes:
            axes_tmp = copy.copy(self.get_axis_from_index(index, create=True))
            for ax in axes_tmp:
                if ax.size > 1:
                    axes.append(ax)
        return axes

    def is_axis_signal(self, axis: Axis) -> bool:
        """Check if an axis is a signal one (its index is not a navigation index)"""
        return axis.index not in self._nav_indexes

    def is_axis_navigation(self, axis: Axis) -> bool:
        """Check if an axis is a navigation one (its index is a navigation index)"""
        return axis.index in self._nav_indexes

    def __repr__(self):
        return self._get_dimension_str()

    @abstractmethod
    def _get_dimension_str(self):
        ...


class AxesManagerUniform(AxesManagerBase):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def compute_shape_from_axes(self):
        if len(self.axes) != 0:
            shape = []
            for ind in range(len(self.axes)):
                shape.append(len(self.get_axis_from_index(ind, create=True)[0]))
        else:
            shape = self._data_shape
        return tuple(shape)

    def get_shape_from_index(self, index: IndexType) -> int:
        """Get the data shape at the given index"""
        if index > len(self._data_shape) or index < 0:
            raise IndexError('The specified index does not correspond to any data dimension')
        return self._data_shape[index]

    def _check_axis(self, axes: List[Axis]):
        """Check all axis to make sure of their type and make sure their data are properly referring to the data index

        See Also
        --------
        :py:meth:`Axis.create_linear_data`
        """
        for ind, axis in enumerate(axes):
            if not isinstance(axis, Axis):
                raise TypeError(f'An axis of {self.__class__.__name__} should be an Axis object')
            if self.get_shape_from_index(axis.index) != axis.size:
                warnings.warn(DataSizeWarning('The size of the axis is not coherent with the shape of the data. '
                                              'Replacing it with a linspaced version: np.array([0, 1, 2, ...])'))
                axis.size = self.get_shape_from_index(axis.index)
                axis.scaling = 1
                axis.offset = 0
                axes[ind] = axis
        self._axes = axes

    def get_axis_from_index(self, index: IndexType, create: bool = False) -> List[Optional[Axis]]:
        """Get the axis referred by a given data dimensionality index

        If the axis is absent, create a linear one to fit the data shape if parameter create is True

        Parameters
        ----------
        index: int
            The index referring to the data ndarray shape
        create: bool
            If True and the axis referred by index has not been found in axes, create one

        Returns
        -------
        List[Axis] or None: return the list of axis instance if Data has the axis (or it has been created) else None

        See Also
        --------
        :py:meth:`Axis.create_linear_data`
        """
        index = int(index)
        has_axis, axis = self._has_get_axis_from_index(index)
        if not has_axis:
            if create:
                warnings.warn(DataIndexWarning(f'The axis requested with index {index} is not present, '
                                               f'creating a linear one...'))
                axis = Axis(index=index, offset=0, scaling=1)
                axis.size = self.get_shape_from_index(index)
            else:
                warnings.warn(DataIndexWarning(f'The axis requested with index {index} is not present, returning None'))
        return [axis]

    def get_axis_from_index_spread(self, index: int, spread_order: int) -> Optional[Axis]:
        """in spread mode, different nav axes have the same index (but not
        the same spread_order integer value)

        """
        return None

    def get_sorted_index(self, axis_index: int = 0, spread_index=0
                         ) -> Tuple[Optional[np.ndarray], Optional[Tuple[Any, ...]]]:
        """ Get the index to sort the specified axis

        Parameters
        ----------
        axis_index: int
            The index along which one should sort the data
        spread_index: int
            for spread data only, specifies which spread axis to use

        Returns
        -------
        np.ndarray: the sorted index from the specified axis
        tuple of indexes (arrays and Ellipsis):
            used to slice the underlying data

        Both are None if the axis is absent
        """

        axes = self.get_axis_from_index(axis_index)
        if axes[0] is not None:
            sorted_index = np.argsort(axes[0].get_data())
            axes[0].data = axes[0].get_data()[sorted_index]
            slices: List[Any] = []
            for ind in range(len(self.shape)):
                if ind == axis_index:
                    slices.append(sorted_index)
                else:
                    slices.append(Ellipsis)
            slices_tuple = tuple(slices)
            return sorted_index, slices_tuple
        else:
            return None, None

    def _get_dimension_str(self):
        string = "("
        for nav_index in self.nav_indexes:
            string += str(self._data_shape[nav_index]) + ", "
        string = string.rstrip(", ")
        string += "|"
        for sig_index in self.sig_indexes:
            string += str(self._data_shape[sig_index]) + ", "
        string = string.rstrip(", ")
        string += ")"
        return string


class AxesManagerSpread(AxesManagerBase):
    """For this particular data category, some explanation is needed, see example below:

    Examples
    --------
    One take images data (20x30) as a function of 2 parameters, say xaxis and yaxis non-linearly spaced on a regular
    grid.

    data.shape = (150, 20, 30)
    data.nav_indexes = (0,)

    The first dimension (150) corresponds to the navigation (there are 150 non uniform data points taken)
    The  second and third could correspond to signal data, here an image of size (20x30)
    so:
    * nav_indexes is (0, )
    * sig_indexes are (1, 2)

    xaxis = Axis(name=xaxis, index=0, data...) length 150
    yaxis = Axis(name=yaxis, index=0, data...) length 150

    In fact from such a data shape the number of navigation axes in unknown . In our example, they are 2. To somehow
    keep track of some ordering in these navigation axes, one adds an attribute to the Axis object: the spread_order 
    xaxis = Axis(name=xaxis, index=0, spread_order=0, data...) length 150
    yaxis = Axis(name=yaxis, index=0, spread_order=1, data...) length 150
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def _check_axis(self, axes: List[Axis]):
        """Check all axis to make sure of their type and make sure their data are properly referring to the data index

        """
        for axis in axes:
            if not isinstance(axis, Axis):
                raise TypeError(f'An axis of {self.__class__.__name__} should be an Axis object')
            elif len(self.nav_indexes) != 1:
                raise ValueError('Spread data should have only one specified index in self.nav_indexes')
            elif axis.index in self.nav_indexes:
                if axis.size != 1 and (axis.size != self._data_shape[self.nav_indexes[0]]):
                    raise DataLengthError('all navigation axes should have the same size')

    def compute_shape_from_axes(self):
        """Get data shape from axes

        First get the nav length from one of the navigation axes
        Then check for signal axes
        """
        if len(self.axes) != 0:

            axes = sorted(self.axes, key=lambda axis: axis.index)

            shape = []
            for axis in axes:
                if axis.index in self.nav_indexes:
                    shape.append(axis.size)
                    break
            for axis in axes:
                if axis.index not in self.nav_indexes:
                    shape.append(axis.size)
        else:
            shape = self._data_shape
        return tuple(shape)

    def get_shape_from_index(self, index: IndexType) -> int:
        """Get the data shape at the given index"""
        if index > len(self._data_shape) or index < 0:
            raise IndexError('The specified index does not correspond to any data dimension')
        return self._data_shape[index]

    def get_axis_from_index(self, index: IndexType, create: bool = False) -> List[Optional[Axis]]:
        """in spread mode, different nav axes have the same index (but not
        the same spread_order integer value) so may return multiple axis

        No possible "linear" creation in this mode except if the index is a signal index

        """
        if index in self.nav_indexes:
            axes = []
            for axis in self.axes:
                if axis.index == index:
                    axes.append(axis)
            return axes
        else:
            index = int(index)
            try:
                has_axis, axis = self._has_get_axis_from_index(index)
            except IndexError:
                axis = [None]
                has_axis = False
                return axis

            if not has_axis and index in self.sig_indexes:
                if create:
                    warnings.warn(DataIndexWarning(f'The axis requested with index {index} is not present, '
                                                   f'creating a linear one...'))
                    axis = Axis(index=index, offset=0, scaling=1)
                    axis.size = self.get_shape_from_index(index)
                else:
                    warnings.warn(DataIndexWarning(f'The axis requested with index {index} is not present, returning None'))

            return [axis]

    def get_sorted_index(self, axis_index: int = 0, spread_index=0
                         ) -> Tuple[Optional[np.ndarray], Optional[Tuple[Any, ...]]]:
        """ Get the index to sort the specified axis

        Parameters
        ----------
        axis_index: int
            The index along which one should sort the data
        spread_index: int
            for spread data only, specifies which spread axis to use

        Returns
        -------
        np.ndarray: the sorted index from the specified axis
        tuple of indexes (arrays and Ellipsis):
            used to slice the underlying data

        Both are None if the axis is absent
        """

        if axis_index in self.nav_indexes:
            axis = self.get_axis_from_index_spread(axis_index, spread_index)
        else:
            axis = self.get_axis_from_index(axis_index)[0]

        if axis is not None:
            sorted_index = np.argsort(axis.get_data())
            slices: List[Any] = []
            for ind in range(len(self.shape)):
                if ind == axis_index:
                    slices.append(sorted_index)
                else:
                    if slices[-1] is Ellipsis:  # only one ellipsis
                        slices.append(Ellipsis)
            slices_tuple = tuple(slices)

            for nav_index in self.nav_indexes:
                for axis in self.get_axis_from_index(nav_index):
                    axis.data = axis.get_data()[sorted_index]  # type: ignore[union-attr]  # axes of nav indexes are expected to exist

            return sorted_index, slices_tuple
        else:
            return None, None

    def get_axis_from_index_spread(self, index: int, spread_order: int) -> Optional[Axis]:
        """in spread mode, different nav axes have the same index (but not
        the same spread_order integer value)

        """
        for axis in self.axes:
            if axis.index == index and axis.spread_order == spread_order:
                return axis
        return None

    def _get_dimension_str(self):
        try:
            string = "("
            for nav_index in self.nav_indexes:
                string += str(self._data_shape[nav_index]) + ", "
                break
            string = string.rstrip(", ")
            string += "|"
            for sig_index in self.sig_indexes:
                string += str(self._data_shape[sig_index]) + ", "
            string = string.rstrip(", ")
            string += ")"
        except Exception as e:
            string = f'({self._data_shape})'
        finally:
            return string


@ser_factory.register_decorator()
class DataWithAxes(DataBase, SerializableBase):
    """Data object with Axis objects corresponding to underlying data nd-arrays

    Parameters
    ----------
    axes: list of Axis
        the list of Axis object for proper plotting, calibration ...
    nav_indexes: tuple of int
        highlight which Axis in axes is Signal or Navigation axis depending on the content:
        For instance, nav_indexes = (2,), means that the axis with index 2 in a at least 3D ndarray data is the first
        navigation axis
        For instance, nav_indexes = (3,2), means that the axis with index 3 in a at least 4D ndarray data is the first
        navigation axis while the axis with index 2 is the second navigation Axis. Axes with index 0 and 1 are signal
        axes of 2D ndarray data
    errors: list of ndarray.
        The list should match the length of the data attribute while the ndarrays
        should match the data ndarray
    """
    def __new__(cls, *args, **kwargs):
        ser_factory.register_from_type(cls, cls.serialize,
                                       cls.deserialize)  # implement
        # serialization/deserialization to all subtypes of DataBase but only when first instantiated hence the decorator
        return super().__new__(cls)

    def __init__(self, name: str,
                 source: Union[DataSource, str] = None,  # type: ignore[assignment]  # required: None raises a ValueError
                 dim: Optional[Union[DataDim, str]] = None,
                 distribution: Union[DataDistribution, str] = DataDistribution.uniform,
                 data: Optional[List[np.ndarray]] = None,
                 labels: Optional[List[str]] = None, origin: str = '',
                 units: str = '',
                 axes: List[Axis] = [],
                 nav_indexes: Tuple[int, ...] = (),
                 errors: Optional[Iterable[np.ndarray]] = None,
                 **kwargs):

        nav_labels = kwargs.pop('nav_labels', None)
        if 'nav_axes' in kwargs:
            nav_axes = kwargs.pop('nav_axes')
            if _holds_labels(nav_axes):
                nav_labels = nav_axes
            else:
                deprecation_msg('nav_axes parameter should only be used with the labels of the axes, '
                                'use nav_indexes for indexes')
                nav_indexes = nav_axes

        axes = _infer_axes_indexes(axes, distribution, data)
        if nav_labels is not None:
            if nav_indexes is not None and not (isinstance(nav_indexes, Iterable) and len(tuple(nav_indexes)) == 0):
                raise ValueError('Give either nav_indexes or nav_labels, not both')
            nav_indexes = _labels_to_indexes(nav_labels, axes)
        else:
            nav_indexes = _check_indexes(nav_indexes)

        x_axis = kwargs.pop('x_axis') if 'x_axis' in kwargs else None
        y_axis = kwargs.pop('y_axis') if 'y_axis' in kwargs else None

        nav_x_axis = kwargs.pop('nav_x_axis') if 'nav_x_axis' in kwargs else None
        nav_y_axis = kwargs.pop('nav_y_axis') if 'nav_y_axis' in kwargs else None

        super().__init__(name, source=source, dim=dim,
                         distribution=distribution,
                         data=data,
                         labels=labels,
                         origin=origin,
                         units=units,
                         **kwargs)

        self._axes = axes

        other_kwargs = dict(x_axis=x_axis, y_axis=y_axis, nav_x_axis=nav_x_axis, nav_y_axis=nav_y_axis)

        self.set_axes_manager(self.shape, axes=axes, nav_indexes=nav_indexes, **other_kwargs)

        self.inav = SpecialSlicersData(self, True)
        self.isig = SpecialSlicersData(self, False)

        self.vnav = SpecialSlicersData(self, True, is_index=False)
        self.vsig = SpecialSlicersData(self, False, is_index=False)

        self.get_dim_from_data_axes()  # in DataBase, dim is processed from the shape of data, but if axes are provided
        #then use get_dim_from axes
        self._check_errors(errors)

    @staticmethod
    def serialize(dwa: DataWithAxes):
        """ Convert a DataWithAxes into a bytes string

        Parameters
        ----------
        dwa: DataWithAxes

        Returns
        -------
        bytes: the total bytes message to serialize the DataWithAxes

        Notes
        -----
        The bytes sequence is constructed as:

        * serialize the timestamp: float
        * serialize the name
        * serialize the source enum as a string
        * serialize the dim enum as a string
        * serialize the distribution enum as a string
        * serialize the list of numpy arrays
        * serialize the units
        * serialize the list of labels
        * serialize the origin
        * serialize the nav_index tuple as a list of int
        * serialize the list of axis
        * serialize the errors attributes (None or list(np.ndarray))
        * serialize the list of names of extra attributes
        * serialize the extra attributes
        """

        bytes_string = b''
        bytes_string += ser_factory.get_apply_serializer(dwa.timestamp)
        bytes_string += ser_factory.get_apply_serializer(dwa.name)
        bytes_string += ser_factory.get_apply_serializer(dwa.source.name)
        bytes_string += ser_factory.get_apply_serializer(dwa.dim.name)
        bytes_string += ser_factory.get_apply_serializer(dwa.distribution.name)
        bytes_string += ser_factory.get_apply_serializer(dwa.data)
        bytes_string += ser_factory.get_apply_serializer(dwa.units)
        bytes_string += ser_factory.get_apply_serializer(dwa.labels)
        bytes_string += ser_factory.get_apply_serializer(dwa.origin)
        bytes_string += ser_factory.get_apply_serializer(list(dwa.nav_indexes))
        bytes_string += ser_factory.get_apply_serializer(dwa.axes)
        errors: Sequence[np.ndarray]
        if dwa.errors is None:
            errors = []  # have to use this extra attribute as if I force dwa.errors = [], it will be
            # internally modified as None again
        else:
            errors = dwa.errors
        bytes_string += ser_factory.get_apply_serializer(errors)
        bytes_string += ser_factory.get_apply_serializer(dwa.extra_attributes)
        for attribute in dwa.extra_attributes:
            bytes_string += ser_factory.get_apply_serializer(
                getattr(dwa, attribute))
        return bytes_string

    @classmethod
    def deserialize(cls, bytes_str: bytes) -> Tuple[DataWithAxes, bytes]:
        """Convert bytes into a DataWithAxes object

        Convert the first bytes into a DataWithAxes reading first information about the underlying
        data

        Returns
        -------
        DataWithAxes: the decoded DataWithAxes
        bytes: the remaining bytes string if any
        """
        timestamp, remaining_bytes = ser_factory.get_apply_deserializer(bytes_str, False)
        name, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
        source, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
        dim, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
        distribution, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
        data, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
        units, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
        labels, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
        origin, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
        nav_index_list, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
        nav_indexes = tuple(nav_index_list)
        axes, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)

        errors, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
        extra_attributes, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes,
                                                                               False)

        dwa = cls(name, source=source, dim=dim, distribution=distribution,
                  data=data, units=units, labels=labels, origin=origin, nav_indexes=nav_indexes,
                  axes=axes)
        if len(errors) != 0:
            dwa.errors = errors
        dwa.extra_attributes = extra_attributes
        for attribute in dwa.extra_attributes:
            attr_value, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
            setattr(dwa, attribute, attr_value)

        dwa.timestamp = timestamp
        return dwa, remaining_bytes

    def get_axes_sizes(self) -> Iterable[pint.Quantity]:
        """Get the width (as a pint Quantity) of each axis, creating the missing axes if needed"""
        self.create_missing_axes()
        return [self.get_axis_from_index(index)[0].axis_width for index in range(len(self.axes))]

    def check_axes_linear(self, axes: Optional[List[Axis]] = None) -> bool:
        """ Check if any axis may be non linear

        Should trigger a spread like distribution except id dim is Data1D, in which cas, it doesn't
        matter
        """
        if axes is None:
            axes = self._axes
        are_axes_linear = True
        for axis in axes:
            are_axes_linear = are_axes_linear and axis.is_axis_linear()
        return are_axes_linear

    def _check_errors(self, errors: Optional[Iterable[np.ndarray]]):
        """ Make sure the errors object is adapted to the len/shape of the dwa object

        new in 4.2.0
        """
        check = False
        if errors is None:
            self._errors = None
            return
        if isinstance(errors, (tuple, list)) and len(errors) == len(self):
            if np.all([isinstance(error, np.ndarray) for error in errors]):
                if np.all([error_array.shape == self.shape for error_array in errors]):
                    check = True
                else:
                    logger.warning(f'All error objects should have the same shape as the data'
                                   f'objects')
            else:
                logger.warning(f'All error objects should be np.ndarray')

        if not check:
            logger.warning('the errors field is incompatible with the structure of the data')
            self._errors = None
        else:
            self._errors = cast(Sequence[np.ndarray], errors)

    @property
    def errors(self) -> Optional[Sequence[np.ndarray]]:
        """ Get/Set the errors bar values as a list of np.ndarray

        new in 4.2.0
        """
        return self._errors

    @errors.setter
    def errors(self, errors: Optional[Iterable[np.ndarray]]):
        self._check_errors(errors)

    def get_error(self, index):
        """ Get a particular error ndarray at the given index in the list

        new in 4.2.0
        """
        if self._errors is not None:  #because to the initial check we know it is a list of ndarrays
            return self._errors[index]
        else:
            return np.array([0])  # this could be added to any numpy array of any shape

    def errors_as_dwa(self):
        """ Get a dwa from self replacing the data content with the error attribute (if not None)

        New in 4.2.0
        """
        if self.errors is not None:
            dwa = self.deepcopy_with_new_data(self.errors)
            dwa.name = f'{self.name}_errors'
            dwa.errors = None
            return dwa
        else:
            raise ValueError(f'Cannot create a dwa from a None, should be a list of ndarray')

    def plot(self, plotter_backend: str = config('data', 'plotting', 'backend')[0], *args, viewer=None,
             **kwargs):
        """ Call a plotter factory and its plot method over the actual data"""
        return plotter_factory.get(plotter_backend).plot(self, *args, viewer=viewer, **kwargs)

    def set_axes_manager(self, data_shape, axes, nav_indexes, **kwargs):
        """Create the axes manager (uniform or spread, depending on the distribution) of this object"""
        if self.distribution == DataDistribution.uniform or len(nav_indexes) == 0:
            self._distribution = DataDistribution.uniform
            self.axes_manager = AxesManagerUniform(data_shape=data_shape, axes=axes,
                                                   nav_indexes=nav_indexes,
                                                   **kwargs)
        elif self.distribution == DataDistribution.spread:
            self.axes_manager = AxesManagerSpread(data_shape=data_shape, axes=axes,
                                                  nav_indexes=nav_indexes,
                                                  **kwargs)
        else:
            raise ValueError(f'Such a data distribution ({data.distribution}) has no AxesManager')

    def __eq__(self, other):
        is_equal = super().__eq__(other)
        if not is_equal:
            return is_equal
        if isinstance(other, self.__class__):
            for ind in list(self.nav_indexes) + list(self.sig_indexes):
                axes_self = self.get_axis_from_index(ind)
                axes_other = other.get_axis_from_index(ind)
                if len(axes_other) != len(axes_self):
                    return False
                for ind_ax in range(len(axes_self)):
                    if axes_self[ind_ax] != axes_other[ind_ax]:
                        return False
            if self.errors is None:
                is_equal = is_equal and other.errors is None
            else:
                for ind_error in range(len(self.errors)):
                    if not np.allclose(self.errors[ind_error], other.errors[ind_error], equal_nan=True):
                        return False
        return is_equal

    def summary(self) -> DataSummary:
        """The readable description of this data: one-line text (``repr``), multi-line text (``print``), HTML

        See Also
        --------
        pymodaq_data.summary.DataSummary
        """
        return DataSummary.from_data(self)

    def __repr__(self):
        """One line naming the axes: ``<DataRaw 'spectro' [V] (pos: 5 | wl: 10, t: 20)>``"""
        try:
            return self.summary().one_line()
        except Exception:  # a repr must never fail, even on a data being built
            return f'<{self.__class__.__name__}: {self.name}>'

    def __str__(self):
        """Several lines: name, origin, units, channels, and each axis with its size, range and units"""
        try:
            return self.summary().to_text()
        except Exception:
            return repr(self)

    def _repr_html_(self):  # displayed by Jupyter when the data is the last expression of a cell
        return self.summary().to_html()

    def sort_data(self, axis_index: int = 0, spread_index=0, inplace=False) -> DataWithAxes:
        """ Sort data along a given axis, default is 0

        Parameters
        ----------
        axis_index: int
            The index along which one should sort the data
        spread_index: int
            for spread data only, specifies which spread axis to use
        inplace: bool
            modify in place or not the data (and its axes)

        Returns
        -------
        DataWithAxes
        """
        if inplace:
            data = self
        else:
            data = self.deepcopy()
        sorted_index, slices = data._am.get_sorted_index(axis_index, spread_index)
        if sorted_index is not None:
            for ind in range(len(data)):
                data.data[ind] = data.data[ind][slices]
        return data

    def transpose(self):
        """replace the data by their transposed version

        Valid only for 2D data
        """
        if self.dim == 'Data2D':
            self.data[:] = [data.T for data in self.data]
            for axis in self.axes:
                axis.index = 0 if axis.index == 1 else 1

    def crop_at_along(self, coordinates_tuple: Tuple):
        slices = []
        for coordinates in coordinates_tuple:
            axis = self.get_axis_from_index(0)[0]
            indexes = axis.find_indexes(coordinates)
            slices.append(slice(indexes))

        return self._slicer(slices, False)

    def accumulate(self, other: DataWithAxes, weight: int) -> DataWithAxes:
        """ Compute the weighted average as :meth:`average` does, and set the standard error of the mean as the
        ``errors`` of the result

        It is meant to be used to average step by step N acquisitions, ``self`` being the new acquisition and ``other``
        the average of the ``weight`` previous ones, as returned by this method (the first acquisition is just a copy of
        itself). The standard error of the mean is updated from the one of ``other`` (Welford's algorithm), so no more
        than the averaged data is needed to follow the statistics.

        Parameters
        ----------
        other: DataWithAxes
            The average of the ``weight`` previous acquisitions. If ``weight`` is larger than 1, it should carry the
            ``errors`` set by the previous call, else the result has no ``errors``. The ``errors`` of the first
            acquisition (``weight`` equal to 1) are not taken into account.
        weight: int
            The number of acquisitions averaged in ``other``

        Returns
        -------
        DataWithAxes: the averaged data, its ``errors`` being sqrt(sum((x_i - mean)^2) / (N (N - 1))), with N = weight + 1

        See Also
        --------
        average

        Notes
        -----
        The update of the sum of squared deviations from the mean is Welford's online algorithm [Welford1962]_
        [Knuth1998]_, with
        ``S_N = S_(N-1) + (x_N - mean_(N-1)) * (x_N - mean_N)`` (complex conjugate on the second factor for complex
        data). The errors are then ``sqrt(S_N / (N (N - 1)))``, i.e. the sample standard deviation (``ddof=1``)
        divided by ``sqrt(N)``.

        ``self`` is taken as a single acquisition without errors (weight one). To combine two measurements that each
        carry an error (inverse-variance weighting), see :meth:`combine_with_errors`.

        References
        ----------
        .. [Welford1962] B. P. Welford, "Note on a method for calculating corrected sums of squares and products",
           Technometrics 4 (1962) 419-420.
        .. [Knuth1998] Donald E. Knuth, The Art of Computer Programming, vol. 2, section 4.2.2.
        """
        averaged_data = cast(DataWithAxes, self.average(other, weight))
        n_data = weight + 1
        if weight > 1 and other.errors is None:
            averaged_data.errors = None
            return averaged_data

        errors = []
        for ind, (new_array, old_mean, new_mean) in enumerate(zip(self.data, other.data, averaged_data.data)):
            if weight > 1:
                sum_sq_dev = other.errors[ind] ** 2 * weight * (weight - 1)  # type: ignore[index]
            else:
                sum_sq_dev = 0.
            sum_sq_dev = sum_sq_dev + np.real((new_array - old_mean) * np.conj(new_array - new_mean))
            errors.append(np.sqrt(sum_sq_dev / (n_data * (n_data - 1))))
        averaged_data.errors = errors
        return averaged_data

    def combine_with_errors(self, other: DataWithAxes) -> DataWithAxes:
        """ Combine two measurements of the same quantity, each carrying its own ``errors``, with an inverse-variance
        weighted mean

        With ``w_i = 1 / e_i**2``, the result is, for each point of each array::

            mean = (w_1 * x_1 + w_2 * x_2) / (w_1 + w_2) = (x_1 * e_2**2 + x_2 * e_1**2) / (e_1**2 + e_2**2)
            error = 1 / sqrt(w_1 + w_2) = e_1 * e_2 / sqrt(e_1**2 + e_2**2)

        Use :meth:`accumulate` instead to average successive acquisitions into a running mean and its standard error.

        Parameters
        ----------
        other: DataWithAxes
            The other measurement, with the same shape, units and number of arrays as ``self``

        Returns
        -------
        DataWithAxes: a copy of ``self`` holding the combined data and errors

        Raises
        ------
        ValueError
            If one of the two objects has no ``errors`` or if some of them are not strictly positive
        DataUnitError
            If the units of ``self`` and ``other`` differ
        DataShapeError
            If the arrays of ``self`` and ``other`` have different shapes

        Notes
        -----
        The errors are taken as the standard deviations of independent, normally distributed measurements. The
        weights are the inverse of their variances, the minimum-variance unbiased estimator [Bevington]_
        [Taylor1997]_.

        References
        ----------
        .. [Bevington] P. R. Bevington and D. K. Robinson, Data Reduction and Error Analysis for the Physical
           Sciences, McGraw-Hill, section on the weighted average.
        .. [Taylor1997] J. R. Taylor, An Introduction to Error Analysis, University Science Books, section on the
           weighted average.
        """
        if self.errors is None or other.errors is None:
            raise ValueError('Both data should carry errors to be combined')
        if self.units != other.units:
            raise DataUnitError(f'Cannot combine data in {self.units} with data in {other.units}')
        if len(self) != len(other) or self.shape != other.shape:
            raise DataShapeError('Cannot combine data of different shapes')

        arrays = []
        errors = []
        for x_1, x_2, e_1, e_2 in zip(self.data, other.data, self.errors, other.errors):
            if np.any(e_1 <= 0) or np.any(e_2 <= 0):
                raise ValueError('The errors should be strictly positive to be used as weights')
            w_1 = 1 / e_1 ** 2
            w_2 = 1 / e_2 ** 2
            arrays.append((w_1 * x_1 + w_2 * x_2) / (w_1 + w_2))
            errors.append(1 / np.sqrt(w_1 + w_2))
        combined = self.deepcopy_with_new_data(arrays)
        combined.errors = errors
        return combined

    def mean(self, axis: int = 0) -> DataWithAxes:
        """Process the mean of the data on the specified axis and returns the new data

        Parameters
        ----------
        axis: int

        Returns
        -------
        DataWithAxes
        """
        dat_mean = []
        for dat in self.data:
            mean = np.mean(dat, axis=axis)
            if isinstance(mean, numbers.Number):
                mean = np.array([mean])
            dat_mean.append(mean)
        return self.deepcopy_with_new_data(dat_mean, remove_axes_index=axis)

    def mean_with_errors(self, axis: int = 0) -> DataWithAxes:
        """ Process the mean of the data on the specified axis, as :meth:`mean` does, and set the standard error of the
        mean as the ``errors`` of the result

        It is meant for a buffer that gives a series of N acquisitions at once (as the first axis of the data, a
        navigation axis for instance), when :meth:`accumulate` which averages them one after the other is not needed.
        The errors are the sample standard deviation (``ddof=1``) divided by ``sqrt(N)``, as :meth:`accumulate` gives.

        Parameters
        ----------
        axis: int
            The axis of the acquisitions

        Returns
        -------
        DataWithAxes: the mean, its ``n_averaged`` being N. Its ``errors`` are None if N is 1

        See Also
        --------
        mean, accumulate
        """
        means = []
        errors = []
        n_data = 1
        for dat in self.data:
            n_data = dat.shape[axis]
            mean = np.mean(dat, axis=axis)
            if n_data > 1:
                error = np.sqrt(np.var(dat, axis=axis, ddof=1) / n_data)  # real, also for complex data
            else:
                error = None
            if isinstance(mean, numbers.Number):
                mean = np.array([mean])
                if error is not None:
                    error = np.array([error])
            means.append(mean)
            errors.append(error)
        averaged_data = self.deepcopy_with_new_data(means, remove_axes_index=axis)
        averaged_data.errors = errors if n_data > 1 else None
        averaged_data.add_extra_attribute(**{Averaging.AVERAGED: True, Averaging.N_AVERAGED: n_data})
        return averaged_data

    def moment(self) -> Tuple[DataWithAxes, DataWithAxes]:
        """ returns the two first moments of the data over the axis

        only valid for Data1D data

        Returns
        -------
        DataCalculated: containing the moment of order 0 (mean)
        DataCalculated: containing the moment of order 1 (std)
        """
        if self.dim != DataDim.Data1D:
            raise DataDimError('the moment method is only valid for 1D data')
        arrays_mean = []
        arrays_std = []
        for data in self:
            mean, std = mutils.my_moment(self.axes[0].get_data(), data)
            arrays_mean.append(np.array([mean]))
            arrays_std.append(np.array([std]))

        return (DataCalculated('mean', data=arrays_mean),
                DataCalculated('std', data=arrays_std))




    def sum(self, axis: int = 0) -> DataWithAxes:
        """Process the sum of the data on the specified axis and returns the new data

        Parameters
        ----------
        axis: int

        Returns
        -------
        DataWithAxes
        """
        dat_sum = []
        for dat in self.data:
            dat_sum.append(np.atleast_1d(np.sum(dat, axis=axis)))
        return self.deepcopy_with_new_data(dat_sum, remove_axes_index=axis)

    def interp(self, new_axis_data: Union[Axis, np.ndarray], **kwargs) -> DataWithAxes:
        """Performs linear interpolation for 1D data only.
        
        For more complex ones, see :py:meth:`scipy.interpolate`

        Parameters
        ----------
        new_axis_data: Union[Axis, np.ndarray]
            The coordinates over which to do the interpolation
        kwargs: dict
            extra named parameters to be passed to the :py:meth:`~numpy.interp` method

        Returns
        -------
        DataWithAxes

        See Also
        --------
        :py:meth:`~numpy.interp`
        :py:meth:`~scipy.interpolate`
        """
        if self.dim != DataDim['Data1D']:
            raise ValueError('For basic interpolation, only 1D data are supported')

        data_interpolated = []
        axis_obj = self.get_axis_from_index(0)[0]
        if isinstance(new_axis_data, np.ndarray):
            new_axis_data = Axis(axis_obj.label, axis_obj.units, data=new_axis_data)

        for dat in self.data:
            data_interpolated.append(np.interp(new_axis_data.get_data(), axis_obj.get_data(), dat,
                                               **kwargs))
        new_data = DataCalculated(f'{self.name}_interp', data=data_interpolated,
                                  axes=[new_axis_data],
                                  labels=self.labels)
        return new_data

    def pad(self, pad_width: Union[int, Tuple[int, int], Iterable[Tuple[int, int]]], **kwargs):
        """ Pad the data arrays using the numpy pad function

        The accepted pad_witdh type is the same than the numpy pad function


        see numpy.pad method for the signature and possible named arguments
        """
        return np.pad(self, pad_width, **kwargs)  # type: ignore[arg-type]

    def ft(self, axis: int = 0, axis_label: Optional[str] = None,
           axis_units: Optional[str] = None, labels: Optional[List[str]] = None) -> DataWithAxes:
        """Process the Fourier Transform of the data on the specified axis and returns the new data

        Parameters
        ----------
        axis: int
            Apply the FT on this axis index
        axis_label: str
            A new label for the FT computed axis
        axis_units: str
            New units (without conversion on top of the one from the FT) for the computed axis
        labels: List[str]
            list of string for new labels

        Returns
        -------
        DataWithAxes

        See Also
        --------
        :py:meth:`~pymodaq.utils.math_utils.ft`, :py:meth:`~numpy.fft.fft`
        """
        dat_ft = []
        axis_obj = self.get_axis_from_index(axis)[0].copy()
        omega_grid, time_grid = mutils.ftAxis_time(len(axis_obj),
                                                   np.abs(axis_obj.max() - axis_obj.min()))
        for dat in self.data:
            dat_ft.append(mutils.ft(dat, dim=axis))
        new_data = self.deepcopy_with_new_data(dat_ft)
        if labels is not None:
            new_data.labels = labels
        axis_obj = new_data.get_axis_from_index(axis)[0]
        axis_obj.data = omega_grid
        if axis_label is not None:
            axis_obj.label = axis_label
        else:
            axis_obj.label = f'ft({axis_obj.label})'
        if axis_units is not None:
            axis_obj.force_units(axis_units)
        else:
            axis_obj.units = f'rad/{axis_obj.units}'
        return new_data

    def ift(self, axis: int = 0, axis_label: Optional[str] = None,
           axis_units: Optional[str] = None, labels: Optional[List[str]] = None) -> DataWithAxes:
        """Process the inverse Fourier Transform of the data on the specified axis and returns the
        new data

        Parameters
        ----------
        axis: int
        axis_label: str
            A new label for the FT computed axis
        axis_units: str
            New units (without conversion on top of the one from the FT) for the computed axis
        labels: List[str]
            list of string for new labels

        Returns
        -------
        DataWithAxes

        See Also
        --------
        :py:meth:`~pymodaq.utils.math_utils.ift`, :py:meth:`~numpy.fft.ifft`
        """
        dat_ift = []
        axis_obj = self.get_axis_from_index(axis)[0].copy()
        omega_grid, time_grid = mutils.ftAxis_time(len(axis_obj),
                                                   np.abs(axis_obj.max() - axis_obj.min()))
        for dat in self.data:
            dat_ift.append(mutils.ift(dat, dim=axis))
        new_data = self.deepcopy_with_new_data(dat_ift)
        if labels is not None:
            new_data.labels = labels
        axis_obj = new_data.get_axis_from_index(axis)[0]
        axis_obj.data = omega_grid
        if axis_label is not None:
            axis_obj.label = axis_label
        else:
            axis_obj.label = f'ift({axis_obj.label})'
        if axis_units is not None:
            axis_obj.force_units(axis_units)
        else:
            axis_obj.units = str(Unit(f'rad/({axis_obj.units})'))
        return new_data

    def fit(self, function: Callable, initial_guess: IterableType, data_index: Optional[int] = None,
            axis_index: int = 0, **kwargs) -> DataCalculated:
        """ Apply 1D curve fitting using the scipy optimization package

        Parameters
        ----------
        function: Callable
            a callable to be used for the fit
        initial_guess: Iterable
            The initial parameters for the fit
        data_index: int
            The index of the data over which to do the fit, if None apply the fit to all
        axis_index: int
            the axis index to use for the fit (if multiple) but there should be only one
        kwargs: dict
            extra named parameters applied to the curve_fit scipy method

        Returns
        -------
        DataCalculated containing the evaluation of the fit on the specified axis

        See Also
        --------
        :py:meth:`~scipy.optimize.curve_fit`
        """
        import scipy.optimize as opt
        if self.dim != DataDim['Data1D']:
            raise ValueError('Integrated fitting only works for 1D data')
        axis = self.get_axis_from_index(axis_index)[0].copy()
        axis_array = axis.get_data()
        if data_index is None:
            datalist_to_fit = self.data
            labels = [f'{label}_fit' for label in self.labels]
        else:
            datalist_to_fit = [self.data[data_index]]
            labels = [f'{self.labels[data_index]}_fit']

        datalist_fitted = []
        fit_coeffs = []
        for data_array in datalist_to_fit:
            popt, pcov = opt.curve_fit(function, axis_array, data_array, p0=initial_guess, **kwargs)
            datalist_fitted.append(function(axis_array, *popt))
            fit_coeffs.append(popt)

        return DataCalculated(f'{self.name}_fit', data=datalist_fitted,
                              labels=labels,
                              axes=[axis], fit_coeffs=fit_coeffs)

    def find_peaks(self, height=None, threshold=None, **kwargs) -> DataToExport:
        """ Apply the scipy find_peaks method to 1D data

        Parameters
        ----------
        height: number or ndarray or sequence, optional
        threshold: number or ndarray or sequence, optional
        kwargs: dict
            extra named parameters applied to the find_peaks scipy method

        Returns
        -------
        DataCalculated

        See Also
        --------
        :py:meth:`~scipy.optimize.find_peaks`
        """
        if self.dim != DataDim['Data1D']:
            raise ValueError('Finding peaks only works for 1D data')
        from scipy.signal import find_peaks
        peaks_indices = []
        dte = DataToExport('peaks')
        for ind in range(len(self)):
            peaks, properties = find_peaks(self[ind], height, threshold, **kwargs)
            peaks_indices.append(peaks)

            dte.append(DataCalculated(f'{self.labels[ind]}',
                                      data=[self[ind][peaks_indices[-1]],
                                            peaks_indices[-1],
                                            ],
                                      labels=['peak value', 'peak indexes'],
                                      axes=[Axis('peak position', self.axes[0].units,
                                                 data=self.axes[0].get_data_at(peaks_indices[-1]))]),
                       )
        return dte

    def get_dim_from_data_axes(self) -> DataDim:
        """Get the dimensionality DataDim from data taking into account nav indexes
        """
        if len(self.axes) != len(self.shape):
            self._dim = self.get_dim_from_data(self.data)
        else:
            if len(self.nav_indexes) > 0:
                self._dim = DataDim['DataND']
            else:
                if len(self.axes) == 0:
                    self._dim = DataDim['Data0D']
                elif len(self.axes) == 1:
                    self._dim = DataDim['Data1D']
                elif len(self.axes) == 2:
                    self._dim = DataDim['Data2D']
        if len(self.nav_indexes) > 0:
            self._dim = DataDim['DataND']
        return self._dim  # type: ignore[return-value]  # processed from the data and axes above


    @property
    def n_axes(self):
        """Get the number of axes (even if not specified)"""
        return len(self.axes)

    @property
    def axes(self):
        """convenience property to fetch attribute from axis_manager"""
        return self._am.axes

    @axes.setter
    def axes(self, axes: List[Axis]):
        """convenience property to set attribute from axis_manager"""
        self.set_axes_manager(self.shape, axes=axes, nav_indexes=self.nav_indexes)
        self._axes = axes

    def axes_limits(self, axes_indexes: Optional[Sequence[IndexType]] = None) -> List[Tuple[float, float]]:
        """Get the limits of specified axes (all if axes_indexes is None)"""
        if axes_indexes is None:
            return [(axis.min(), axis.max()) for axis in self.axes]
        else:
            return [(axis.min(), axis.max()) for axis in self.axes if axis.index in axes_indexes]

    @property
    def sig_indexes(self):
        """convenience property to fetch attribute from axis_manager"""
        return self._am.sig_indexes

    @property
    def nav_indexes(self):
        """convenience property to fetch attribute from axis_manager"""
        return self._am.nav_indexes

    @nav_indexes.setter
    def nav_indexes(self, indexes: IterableType[IndexType]):
        """create new axis manager with new navigation indexes (indexes of dimensions, see `nav_labels` for labels)"""
        indexes = _check_indexes(indexes)
        self.set_axes_manager(self.shape, axes=self.axes, nav_indexes=indexes)
        self.get_dim_from_data_axes()

    def get_nav_axes(self) -> List[Axis]:
        return self._am.get_nav_axes()

    def get_sig_axes(self) -> List[Axis]:
        """All the signal axes (the ones that are not navigation axes, whatever their size), counterpart of `get_nav_axes`"""
        axes = []
        for index in self.sig_indexes:
            axes.extend(self._am.get_axis_from_index(index, create=True))
        return [copy.copy(axis) for axis in axes if axis is not None]

    @property
    def nav_labels(self) -> List[str]:
        """Labels of the navigation axes, they can be set (the labels only, see `nav_indexes` for indexes)"""
        return [axis.label for axis in self.get_nav_axes()]

    @nav_labels.setter
    def nav_labels(self, labels: Union[str, IterableType[str]]):
        self.nav_indexes = _labels_to_indexes(labels, self.axes)

    @property
    def sig_labels(self) -> List[str]:
        """Labels of the signal axes"""
        return [axis.label for axis in self.get_sig_axes()]

    def get_sig_index(self) -> List[Axis]:
        return self._am.get_signal_axes()

    def get_nav_axes_with_data(self) -> List[Axis]:
        """Get the data's navigation axes making sure there is data in the data field"""
        axes = self.get_nav_axes()
        for axis in axes:
            if axis.get_data() is None:
                axis.create_linear_data(self.shape[axis.index])
        return axes

    def get_axis_indexes(self) -> List[int]:
        """Get all present different axis indexes"""
        return sorted(list(set([axis.index for axis in self.axes])))

    def get_axis_from_index(self, index, create=False):
        return self._am.get_axis_from_index(index, create)

    def get_axis_from_index_spread(self, index: int, spread: int):
        return self._am.get_axis_from_index_spread(index, spread)

    @property
    def axis(self) -> AxisAccessor:
        """Get an axis by label or by index: ``dwa.axis['wl']``, ``dwa.axis[1]`` or ``dwa.axis('wl')``

        Not to be mixed with :attr:`axes`, the plain list of the axes, in the order they were given, that is
        indexed by *position* in that list. Here:

        * a string is the *label* of the axis (``dwa.axis['wl']``);
        * an integer is the ``index`` attribute of the axis, that is the dimension of the data it describes, which
          is not always its position in ``dwa.axes`` (axes given in another order, spread data);
        * a missing axis raises a ``KeyError`` listing the axes, instead of an ``IndexError`` or a ``None``.

        For uniform data with its axes in order, ``dwa.axis[1] is dwa.axes[1]``.

        See Also
        --------
        pymodaq_data.slicing.AxisAccessor
        """
        return AxisAccessor(self)

    @property
    def sel(self) -> LabelSlicers:
        """Select by the value of the axes, given by label: ``dwa.sel(pos=2, wl=(512, 535))``, ``dwa.sel.wl[512:535]``

        See Also
        --------
        pymodaq_data.slicing.LabelSlicers
        """
        return LabelSlicers(self, is_index=False)

    @property
    def isel(self) -> LabelSlicers:
        """Select by the index along the axes, given by label: ``dwa.isel(pos=2)``, ``dwa.isel.pos[1:3]``"""
        return LabelSlicers(self, is_index=True)

    def get_axis_from_label(self, label: str) -> Optional[Axis]:
        """Get the axis referred by a given label

        Parameters
        ----------
        label: str
            The label of the axis

        Returns
        -------
        Axis or None: return the axis instance if it has the right label else None
        """
        for axis in self.axes:
            if axis.label == label:
                return axis
        return None

    def create_missing_axes(self):
        """Check if given the data shape, some axes are missing to properly define the data
        (especially for plotting)"""
        axes = self.axes[:]
        for index in self.nav_indexes + self.sig_indexes:
            if (len(self.get_axis_from_index(index)) != 0 and
                    self.get_axis_from_index(index)[0] is None):
                axes_tmp = self.get_axis_from_index(index, create=True)
                for ax in axes_tmp:
                    if ax.size > 1:
                        axes.append(ax)
        self.axes = axes

    def rot90(self, k=1, axes=(0, 1)):
        """ Rotate an array by 90 degrees in the plane specified by axes.

        Valid only for 2D data
        """
        if self.dim == DataDim.Data2D:
            new_data: DataWithAxes = copy.copy(self)
            new_data.data = [np.rot90(dat, k, axes) for dat in new_data]
            new_axes = []
            axis = new_data.get_axis_from_index(0)[0]
            axis.index = 1
            new_axes.append(axis)
            axis = new_data.get_axis_from_index(1)[0]
            axis.index = 0
            new_data.axes = new_axes
            return new_data
        else:
            return self

    def _compute_slices(self, slices, is_navigation=True, is_index=True):
        """Compute the total slice to apply to the data

        Filling in Ellipsis when no slicing should be done
        Parameters
        ----------
        slices: List of slice
        is_navigation: bool
        is_index: bool
            if False, the slice are on the values of the underlying axes
        Returns
        -------
        list(slice): the computed slices as index (eventually for all axes)
        list(slice): a version as index of the input argument
        """
        _slices_as_index = []
        if isinstance(slices, (numbers.Number, Q_, str, slice)):
            slices = [slices]
        if is_navigation:
            indexes = self._am.nav_indexes
        else:
            indexes = self._am.sig_indexes
        total_slices = []
        slices = list(slices)
        for ind in range(len(self.shape)):
            if ind in indexes:
                _slice = slices.pop(0)
                if not is_index:
                    axis = self.get_axis_from_index(ind)[0]
                    _slice = _compute_slices_from_axis(axis, _slice, is_index=is_index)
                _slices_as_index.append(_slice)
                total_slices.append(_slice)
            elif len(total_slices) == 0:
                total_slices.append(Ellipsis)
            elif not (Ellipsis in total_slices and total_slices[-1] is Ellipsis):
                total_slices.append(slice(None))
            if len(slices) == 0 and self.distribution == DataDistribution.uniform and is_navigation:
                if total_slices[-1] is Ellipsis:
                    for ind in range(len(total_slices), len(indexes)):
                        _slices_as_index.append(slice(None))
                else:
                    for ind in range(len(total_slices), len(indexes)):
                        _slices_as_index.insert(0, Ellipsis)
                    for ind in range(len(indexes), len(self.shape)):
                        total_slices.append(slice(None))

                break
        total_slices = tuple(total_slices)
        return total_slices, _slices_as_index

    def check_squeeze(self, total_slices: Tuple[Any, ...], is_navigation: bool):

        do_squeeze = True
        if 1 in self.data[0][total_slices].shape:
            if not is_navigation and self.data[0][total_slices].shape.index(1) in self.nav_indexes:
                do_squeeze = False
            elif is_navigation and self.data[0][total_slices].shape.index(1) in self.sig_indexes:
                do_squeeze = False
        return do_squeeze

    def _slicer(self, slices, is_navigation=True, is_index=True):
        """Apply a given slice to the data either navigation or signal dimension

        Parameters
        ----------
        slices: tuple of slice or int
            the slices to apply to the data
        is_navigation: bool
            if True apply the slices to the navigation dimension else to the signal ones
        is_index: bool
            if True the slices are indexes otherwise the slices are axes values (float or quantities) to be indexed first

        Returns
        -------
        DataWithAxes
            Object of the same type as the initial data, derived from DataWithAxes. But with lower
            data size due to the slicing and with eventually less axes.
        """
        if isinstance(slices, (list, np.ndarray)):  # one selection per dimension is given as a tuple, not as a list
            raise NotImplementedError(LIST_OF_POINTS_MESSAGE)
        if isinstance(slices, tuple) and any(isinstance(_slice, (list, np.ndarray)) for _slice in slices):
            raise NotImplementedError(LIST_OF_POINTS_MESSAGE)
        if isinstance(slices, (numbers.Number, Q_, str, slice)):
            slices = [slices]

        total_slices, slices = self._compute_slices(slices, is_navigation, is_index=is_index)

        do_squeeze = self.check_squeeze(total_slices, is_navigation)
        new_arrays_data = [squeeze(dat[total_slices], do_squeeze) for dat in self.data]
        if self.errors is not None:
            new_errors_data = [squeeze(dat[total_slices], do_squeeze) for dat in self.errors]
        else:
            new_errors_data = None
        tmp_axes = self._am.get_signal_axes() if is_navigation else self._am.get_nav_axes()
        axes_to_append = [copy.deepcopy(axis) for axis in tmp_axes]

        # axes_to_append are the axes to append to the new produced data
        # (basically the ones to keep)

        indexes_to_get = self.nav_indexes if is_navigation else self.sig_indexes
        # indexes_to_get are the indexes of the axes where the slice should be applied

        _indexes = list(self.nav_indexes)
        _indexes.extend(self.sig_indexes)
        lower_indexes = dict(zip(_indexes, [0 for _ in range(len(_indexes))]))
        # lower_indexes will store for each *axis index* how much the index should be reduced
        # because one axis has
        # been removed

        axes = []
        nav_indexes = [] if is_navigation else list(self._am.nav_indexes)
        for ind_slice, _slice in enumerate(slices):
            if ind_slice < len(indexes_to_get):
                ax = self._am.get_axis_from_index(indexes_to_get[ind_slice])
                if len(ax) != 0 and ax[0] is not None:
                    for ind in range(len(ax)):
                        ax[ind] = ax[ind].iaxis[_slice]

                    if not(ax[0] is None or ax[0].size <= 1):  # means the slice kept part of the axis
                        if is_navigation:
                            nav_indexes.append(self._am.nav_indexes[ind_slice])
                        axes.extend(ax)
                    else:
                        for axis in axes_to_append:  # means we removed one of the axes (and data dim),
                            # hence axis index above current index should be lowered by 1
                            if axis.index > indexes_to_get[ind_slice]:
                                lower_indexes[axis.index] += 1
                        for index in indexes_to_get[ind_slice+1:]:
                            lower_indexes[index] += 1

        axes.extend(axes_to_append)
        for axis in axes:
            axis.index -= lower_indexes[axis.index]
        for ind in range(len(nav_indexes)):
            nav_indexes[ind] -= lower_indexes[nav_indexes[ind]]

        if len(nav_indexes) != 0:
            distribution = self.distribution
        else:
            distribution = DataDistribution.uniform

        return self._derived_from_slicing(new_arrays_data, new_errors_data, axes, tuple(nav_indexes), distribution)

    def _derived_from_slicing(self, arrays, errors, axes, nav_indexes, distribution) -> 'DataWithAxes':
        """The data obtained by slicing this one. It is derived from the data, not an acquisition: whatever the kind
        of this data (``DataRaw``, ``DataFromPlugins``, ``DataFromRoi``...), the result is a ``DataCalculated``. It
        keeps what describes the data: name, origin, units, labels, timestamp, averaging and the extra attributes.

        The extra attributes controlling the plotting and the saving by the modules (do_plot, do_save) are not
        propagated.
        """
        data = DataCalculated(self.name,
                              data=arrays,
                              errors=errors,
                              nav_indexes=tuple(nav_indexes),
                              axes=axes,
                              origin=self.origin,
                              labels=self.labels[:],
                              units=self.units,
                              distribution=distribution)
        data.timestamp = self.timestamp
        data.averaged = self.averaged
        data.n_averaged = self.n_averaged
        data.add_extra_attribute(**{name: copy.deepcopy(getattr(self, name))
                                    for name in self.extra_attributes
                                    if hasattr(self, name) and name not in NOT_PROPAGATED_EXTRAS})
        return data

    def _select_indexes(self, selections: Dict[int, Union[int, slice]]) -> 'DataWithAxes':
        """Select along some dimensions of the data at once: ``selections`` maps the index of an axis (the dimension
        of the data it describes) to an int (the dimension is removed) or a slice (the dimension is kept)"""
        index = tuple(selections.get(dim, slice(None)) for dim in range(len(self.shape)))
        removed = sorted(dim for dim, selection in selections.items() if not isinstance(selection, slice))

        def new_index(dim: int) -> int:
            return dim - sum(1 for other in removed if other < dim)

        arrays = [np.atleast_1d(np.asarray(array[index])) for array in self.data]
        errors = ([np.atleast_1d(np.asarray(array[index])) for array in self.errors]
                  if self.errors is not None else None)
        axes = []
        for axis in self.axes:
            if axis.index in removed:
                continue
            selection = selections.get(axis.index)
            new_axis = axis.iaxis[selection] if isinstance(selection, slice) else copy.deepcopy(axis)
            new_axis.index = new_index(axis.index)
            axes.append(new_axis)
        nav_indexes = tuple(new_index(i) for i in self.nav_indexes if i not in removed)
        distribution = self.distribution if nav_indexes else DataDistribution.uniform
        return self._derived_from_slicing(arrays, errors, axes, nav_indexes, distribution)

    def deepcopy_with_new_data(self,  # type: ignore[return]  # None if an exception occurs
                               data: List[np.ndarray] = None,  # type: ignore[assignment]  # required
                               remove_axes_index: Optional[Union[IndexType, List[IndexType], Tuple[IndexType, ...]]] = None,
                               source: Union[DataSource, str] = DataSource.calculated,
                               keep_dim=False,
                               errors: Optional[List[np.ndarray]] = None,
                               ) -> DataWithAxes:
        """deepcopy without copying the initial data (saving memory)

        The new data, may have some axes stripped as specified in remove_axes_index

        Parameters
        ----------
        data: list of numpy ndarray
            The new data
        remove_axes_index: tuple of int
            indexes of the axis to be removed
        source: DataSource
        keep_dim: bool
            if False (the default) will calculate the new dim based on the data shape
            else keep the same (be aware it could lead to issues)
        errors: list of numpy ndarray
            The new errors corresponding to the new data

        Returns
        -------
        DataWithAxes
        """
        def check_errors(data: list[np.ndarray], errors: list[np.ndarray]) -> bool:
            for data_array, error_array in zip(data, errors):
                if data_array.shape != error_array.shape:
                    return False
            return True
        try:
            if errors is not None and not check_errors(data, errors):
                errors = None
            old_data = self.data
            self._data = None  # type: ignore[assignment]  # restored at the end, avoids copying the old data
            new_data = self.deepcopy()
            new_data._data = data
            new_data.errors = errors
            new_data.get_dim_from_data(data)

            if source is not None:
                source = enum_checker(DataSource, source)
                new_data._source = source

            if remove_axes_index is not None:
                if not isinstance(remove_axes_index, Iterable):
                    remove_axes_index = [remove_axes_index]
                    
                lower_indexes = dict(zip(new_data.get_axis_indexes(),
                                         [0 for _ in range(len(new_data.get_axis_indexes()))]))
                # lower_indexes will store for each *axis index* how much the index should be reduced because one axis has
                # been removed

                nav_indexes = list(new_data.nav_indexes)
                sig_indexes = list(new_data.sig_indexes)
                for index in remove_axes_index:
                    for axis in new_data.get_axis_from_index(index):
                        if axis is not None:
                            new_data.axes.remove(axis)

                    if index in new_data.nav_indexes:
                        nav_indexes.pop(nav_indexes.index(index))
                    if index in new_data.sig_indexes:
                        sig_indexes.pop(sig_indexes.index(index))

                    # for ind, nav_ind in enumerate(nav_indexes):
                    #     if nav_ind > index and nav_ind not in remove_axes_index:
                    #         nav_indexes[ind] -= 1

                    # for ind, sig_ind in enumerate(sig_indexes):
                    #     if sig_ind > index:
                    #         sig_indexes[ind] -= 1
                    for axis in new_data.axes:
                        if axis.index > index and axis.index not in remove_axes_index:
                            lower_indexes[axis.index] += 1

                for axis in new_data.axes:
                    axis.index -= lower_indexes[axis.index]
                for ind in range(len(nav_indexes)):
                    nav_indexes[ind] -= lower_indexes[nav_indexes[ind]]

                new_data.nav_indexes = tuple(nav_indexes)
                # new_data._am.sig_indexes = tuple(sig_indexes)

            new_data._shape = data[0].shape
            if not keep_dim:
                new_data._dim = self._get_dim_from_data(data)
            return new_data

        except Exception as e:
            pass
        finally:
            self._data = old_data

    @property
    def _am(self) -> AxesManagerBase:
        return self.axes_manager

    def get_data_dimension(self) -> str:
        """Get the string describing the dimensions of the data, e.g. (nav0, nav1|sig0)"""
        return str(self._am)

    def get_data_as_dwa(self, index: int = 0) -> DataWithAxes:
        """ Get the underlying data selected from the list at index, returned as a DataWithAxes"""
        return self.deepcopy_with_new_data([self[index]])

    def to_xarray(self):
        """Convert this DataWithAxes to an xarray.Dataset.

        Each array in self.data becomes a data variable (keyed by its label).
        Each Axis becomes a coordinate on the corresponding dimension.
        Error arrays (if present) are stored as ``<label>_error`` data variables.

        Returns
        -------
        xr.Dataset

        Raises
        ------
        ImportError
            If xarray is not installed.
        """
        try:
            import xarray as xr
        except ImportError:
            raise ImportError(
                "xarray is required for to_xarray(). "
                "Install it with: pip install 'pymodaq_data[xarray]'",
            )

        ndim = len(self.shape)

        # --- build dim names (one per shape dimension) ---
        dim_names = []
        seen_dim_names = {}
        for i in range(ndim):
            axes_at_i = self.get_axis_from_index(i)
            if axes_at_i and axes_at_i[0] is not None and axes_at_i[0].label:
                base = axes_at_i[0].label
            else:
                base = f'dim_{i}'
            # deduplicate
            if base in seen_dim_names:
                seen_dim_names[base] += 1
                name = f'{base}_{seen_dim_names[base]}'
            else:
                seen_dim_names[base] = 0
                name = base
            dim_names.append(name)

        # --- build coordinates ---
        coords = {}
        spread_dim_names = []
        for axis in self.axes:
            dim_name = dim_names[axis.index]
            axis_data = axis.get_data()
            if axis_data is None:
                continue
            if axis.spread_order > 0:
                coord_name = f'{axis.label}_{axis.spread_order}' if axis.label else f'{dim_name}_{axis.spread_order}'
                coord_attrs = {
                    'units': axis.units,
                    'pymodaq_label': axis.label,
                    'spread_order': axis.spread_order,
                }
                if dim_name not in spread_dim_names:
                    spread_dim_names.append(dim_name)
            else:
                coord_name = axis.label if axis.label else dim_name
                coord_attrs = {
                    'units': axis.units,
                    'pymodaq_label': axis.label,
                }
            coords[coord_name] = xr.Variable(dim_name, axis_data, attrs=coord_attrs)

        # --- build data variables ---
        data_vars = {}
        label_list = list(self.labels)
        error_var_names = []
        for i, (array, label) in enumerate(zip(self.data, label_list)):
            var_name = label if label else f'data_{i}'
            data_vars[var_name] = xr.Variable(dim_names, array)
            if self.errors is not None:
                err_name = f'{var_name}_error'
                data_vars[err_name] = xr.Variable(dim_names, self.errors[i])
                error_var_names.append(err_name)

        # --- dataset attrs ---
        attrs = {
            'pymodaq_name': self.name,
            'pymodaq_origin': self.origin,
            'pymodaq_source': self.source.name,
            'pymodaq_distribution': self.distribution.name,
            'pymodaq_units': self.units,
            'pymodaq_nav_indexes': list(self.nav_indexes),
            'pymodaq_labels': label_list,
        }
        if error_var_names:
            attrs['pymodaq_error_vars'] = error_var_names
        if spread_dim_names:
            attrs['pymodaq_spread_dim_names'] = spread_dim_names

        return xr.Dataset(data_vars, coords=coords, attrs=attrs)

    @classmethod
    def from_xarray(cls, ds) -> 'DataWithAxes':
        """Construct a DataWithAxes from an xarray Dataset (or DataArray).

        Parameters
        ----------
        ds : xr.Dataset or xr.DataArray

        Returns
        -------
        DataWithAxes

        Raises
        ------
        ImportError
            If xarray is not installed.
        """
        try:
            import xarray as xr
        except ImportError:
            raise ImportError(
                "xarray is required for from_xarray(). "
                "Install it with: pip install 'pymodaq_data[xarray]'",
            )

        if isinstance(ds, xr.DataArray):
            var_name = ds.name if ds.name else 'data'
            ds = ds.to_dataset(name=var_name)

        attrs = ds.attrs
        name = attrs.get('pymodaq_name', 'from_xarray')
        origin = attrs.get('pymodaq_origin', '')
        source_str = attrs.get('pymodaq_source', 'raw')
        distribution_str = attrs.get('pymodaq_distribution', 'uniform')
        units = attrs.get('pymodaq_units', '')
        nav_indexes = tuple(attrs.get('pymodaq_nav_indexes', []))
        stored_labels = list(attrs.get('pymodaq_labels', []))
        error_var_names = list(attrs.get('pymodaq_error_vars', []))

        # separate error vars from regular data vars
        regular_vars = {k: v for k, v in ds.data_vars.items() if k not in error_var_names}
        error_vars = {k: v for k, v in ds.data_vars.items() if k in error_var_names}

        # reconstruct data arrays and labels
        data_arrays = []
        labels = []
        for i, (var_name, var) in enumerate(regular_vars.items()):
            data_arrays.append(var.values)
            label = stored_labels[i] if i < len(stored_labels) else var_name
            labels.append(label)

        # reconstruct error arrays (matched by position in error_var_names)
        errors = None
        if error_vars:
            errors = [error_vars[err_name].values for err_name in error_var_names]

        # reconstruct Axis objects from dims and coords
        dim_names = list(ds.dims)
        axes = []
        for i, dim_name in enumerate(dim_names):
            # find coords that live on this dimension
            dim_coords = [
                (cname, cvar) for cname, cvar in ds.coords.items()
                if list(cvar.dims) == [dim_name]
            ]
            if dim_coords:
                # primary coord: spread_order == 0 (or missing) comes first
                primary = None
                secondary = []
                for cname, cvar in dim_coords:
                    spread_order = int(cvar.attrs.get('spread_order', 0))
                    axis_label = cvar.attrs.get('pymodaq_label', cname)
                    axis_units = cvar.attrs.get('units', '')
                    axis = Axis(
                        label=axis_label,
                        units=axis_units,
                        data=cvar.values,
                        index=i,
                        spread_order=spread_order,
                    )
                    if spread_order == 0:
                        primary = axis
                    else:
                        secondary.append(axis)
                if primary is not None:
                    axes.append(primary)
                axes.extend(secondary)
            else:
                # no coord: create size-only axis
                dim_size = ds.sizes[dim_name]
                axes.append(Axis(label=dim_name, index=i, size=dim_size))

        try:
            source = DataSource[source_str]
        except KeyError:
            source = DataSource.raw
        try:
            distribution = DataDistribution[distribution_str]
        except KeyError:
            distribution = DataDistribution.uniform

        return cls(
            name=name,
            source=source,
            distribution=distribution,
            data=data_arrays,
            labels=labels,
            units=units,
            axes=axes,
            nav_indexes=nav_indexes,
            origin=origin,
            errors=errors,
        )


@ser_factory.register_decorator()
class DataRaw(DataWithAxes):
    """Specialized DataWithAxes set with source as 'raw'. To be used for raw data"""
    def __init__(self, name: str,
                 dim: Optional[Union[DataDim, str]] = None,
                 distribution: Union[DataDistribution, str] = DataDistribution.uniform,
                 data: Optional[List[np.ndarray]] = None,
                 labels: Optional[List[str]] = None, origin: str = '',
                 units: str = '',
                 axes: List[Axis] = [],
                 nav_indexes: Tuple[int, ...] = (),
                 errors: Optional[Iterable[np.ndarray]] = None,
                 **kwargs):
        if 'source' in kwargs:
            kwargs.pop('source')

        super().__init__(name, source=DataSource.raw,
                         dim=dim,
                         distribution=distribution,
                         data=data,
                         labels=labels,
                         origin=origin,
                         units=units,
                         axes=axes,
                         nav_indexes=nav_indexes,
                         errors=errors,
                         **kwargs,
                         )


@ser_factory.register_decorator()
class DataCalculated(DataWithAxes):
    """Specialized DataWithAxes set with source as 'calculated'. To be used for
    processed/calculated data"""
    def __init__(self, name: str,
                 dim: Optional[Union[DataDim, str]] = None,
                 distribution: Union[DataDistribution, str] = DataDistribution.uniform,
                 data: Optional[List[np.ndarray]] = None,
                 labels: Optional[List[str]] = None, origin: str = '',
                 units: str = '',
                 axes: List[Axis] = [],
                 nav_indexes: Tuple[int, ...] = (),
                 errors: Optional[Iterable[np.ndarray]] = None,
                 **kwargs):

        if 'source' in kwargs:
            kwargs.pop('source')
        super().__init__(name, source=DataSource.calculated,
                         dim=dim,
                         distribution=distribution,
                         data=data,
                         labels=labels,
                         origin=origin,
                         units=units,
                         axes=axes,
                         nav_indexes=nav_indexes,
                         errors=errors,
                         **kwargs)


@ser_factory.register_decorator()
class DataFromRoi(DataCalculated):
    """Specialized DataWithAxes set with source as 'calculated'.
    To be used for processed data from region of interest"""
    def __init__(self, name: str,
                 dim: Optional[Union[DataDim, str]] = None,
                 distribution: Union[DataDistribution, str] = DataDistribution.uniform,
                 data: Optional[List[np.ndarray]] = None,
                 labels: Optional[List[str]] = None, origin: str = '',
                 units: str = '',
                 axes: List[Axis] = [],
                 nav_indexes: Tuple[int, ...] = (),
                 errors: Optional[Iterable[np.ndarray]] = None,
                 **kwargs):
        kwargs.pop('source', None)  # always calculated

        super().__init__(name, source=DataSource.calculated,
                         dim=dim,
                         distribution=distribution,
                         data=data,
                         labels=labels,
                         origin=origin,
                         units=units,
                         axes=axes,
                         nav_indexes=nav_indexes,
                         errors=errors,
                         **kwargs)


@ser_factory.register_decorator()
class DataToExport(ExtraAttributesMixin, DataLowLevel, SerializableBase):
    """Object to store all raw and calculated DataWithAxes data for later exporting, saving, sending signal...

    Includes methods to retrieve data from dim, source...
    Stored data have a unique identifier their name. If some data is appended with an existing name, it will replace
    the existing data. So if you want to append data that has the same name

    Parameters
    ----------
    name: str
        The identifier of the exporting object
    data: list of DataWithAxes
        All the raw and calculated data to be exported

    Attributes
    ----------
    name
    timestamp
    data
    """
    def __new__(cls, *args, **kwargs):
        ser_factory.register_from_type(cls, cls.serialize,
                                       cls.deserialize)  # implement
        # serialization/deserialization to all subtypes of DataToExport
        return super().__new__(cls)

    def __init__(self, name: str, data: List[DataWithAxes] = [], **kwargs):
        """

        Parameters
        ----------
        name
        data
        """
        super().__init__(name)
        if not isinstance(data, list):
            raise TypeError('Data stored in a DataToExport object should be as a list of objects'
                            ' inherited from DataWithAxis')
        self._data: List[DataWithAxes] = []
        self._iter_index = 0

        self.data = data

        self.extra_attributes: List[str] = []
        self.add_extra_attribute(**kwargs)

    @staticmethod
    def serialize(dte: DataToExport):
        """ Convert a DataToExport into a bytes string

        Parameters
        ----------
        dte: DataToExport

        Returns
        -------
        bytes: the total bytes message to serialize the DataToExport

        Notes
        -----
        The bytes sequence is constructed as:

        * serialize the timestamp: float
        * serialize the name
        * serialize the list of DataWithAxes
        * serialize the list of names of extra attributes
        * serialize the extra attributes
        """
        bytes_string = b''
        bytes_string += ser_factory.get_apply_serializer(dte.timestamp)
        bytes_string += ser_factory.get_apply_serializer(dte.name)
        bytes_string += ser_factory.get_apply_serializer(dte.data)
        bytes_string += ser_factory.get_apply_serializer(dte.extra_attributes)
        for attribute in dte.extra_attributes:
            bytes_string += ser_factory.get_apply_serializer(
                getattr(dte, attribute))
        return bytes_string

    @classmethod
    def deserialize(cls, bytes_str) -> Tuple[DataToExport, bytes]:
        """Convert bytes into a DataToExport object

        Convert the first bytes into a DataToExport reading first information about the underlying data

        Returns
        -------
        DataToExport: the decoded DataToExport
        bytes: the remaining bytes if any
        """
        timestamp, remaining_bytes = ser_factory.get_apply_deserializer(bytes_str, False)
        name, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
        data, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)

        extra_attributes, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes,
                                                                               False)
        dte = cls(name, data=data)
        dte.timestamp = timestamp

        dte.extra_attributes = extra_attributes
        for attribute in dte.extra_attributes:
            attr_value, remaining_bytes = ser_factory.get_apply_deserializer(remaining_bytes, False)
            setattr(dte, attribute, attr_value)

        return dte, remaining_bytes

    def plot(self, plotter_backend: str = config('data', 'plotting', 'backend')[0], *args, **kwargs):
        """ Call a plotter factory and its plot method over the actual data"""
        return plotter_factory.get(plotter_backend).plot(self, *args, **kwargs)

    def affect_name_to_origin_if_none(self):
        """Affect self.name to all DataWithAxes children's attribute origin if this origin is not defined"""
        for dat in self.data:
            if dat.origin is None or dat.origin == '':
                dat.origin = self.name

    def _combine(self, other: object, op: Callable, reflected: bool = False) -> 'DataToExport':
        """Combine self and other elementwise, applying ``op`` to every element.

        *other* may be:

        - a plain number: broadcast to every element. Whether this is
          actually valid is decided by DataWithAxes/pint arithmetic itself,
          not pre-judged here — e.g. adding a bare number only makes sense
          for dimensionless data (pint raises otherwise), while multiplying
          by one is always valid regardless of units.
        - another DataToExport of the same length: paired by list position
          (index i of self with index i of other), not by name.
          DataToExport is used to combine structurally-parallel containers
          (e.g. successive snapshots from the same DAQ_Scan/ModulesManager
          run, always iterated in the same order), and existing callers rely
          on being able to combine elements whose *names* legitimately
          differ between the two operands (e.g. a signal container and a
          differently-named background container). Only the count and,
          per-pair, the array shapes/units need to match — the latter
          enforced by DataWithAxes arithmetic itself.

        Parameters
        ----------
        other: DataToExport or numbers.Number
        op: Callable
            Binary operation applied to each pair, e.g. ``np.subtract``. Its
            ``__name__`` is used in error messages.
        reflected: bool
            If True, apply ``op(other_i, self_i)`` instead of
            ``op(self_i, other_i)``, for the non-commutative ``__r*__`` methods.
        """
        if isinstance(other, numbers.Number):
            others = [other] * len(self)
        elif not isinstance(other, DataToExport):
            raise TypeError(f'Could not {op.__name__} a {self.__class__.__name__} and a '
                            f'{other.__class__.__name__}: only a number or another '
                            f'{self.__class__.__name__} is supported')
        elif len(other) != len(self):
            raise TypeError(f'Could not {op.__name__} a {other.__class__.__name__} with a '
                            f'{self.__class__.__name__} of a different length')
        else:
            others = other
        new_data = copy.deepcopy(self)
        for ind_dfp, (dwa, other_dwa) in enumerate(zip(self, others)):
            new_data[ind_dfp] = op(other_dwa, dwa) if reflected else op(dwa, other_dwa)
        return new_data

    def __sub__(self, other: object):
        return self._combine(other, np.subtract)

    def __rsub__(self, other: object):
        return self._combine(other, np.subtract, reflected=True)

    def __eq__(self, other):
        if not isinstance(other, DataToExport):
            return False
        if len(self) != len(other):
            # zip() below would otherwise silently truncate to the shorter of
            # the two, letting a DataToExport compare equal to a strict
            # superset of itself.
            return False

        for dwa, other_dwa in zip(self, other):
            if dwa != other_dwa:
                return False

        for extra_arg in self.extra_attributes:
            if extra_arg not in other.extra_attributes:
                return False
            elif getattr(self, extra_arg) != getattr(other, extra_arg):
                return False
        return True


    def __add__(self, other: object):
        return self._combine(other, np.add)

    __radd__ = __add__  # addition is commutative

    def __mul__(self, other: object):
        return self._combine(other, np.multiply)

    __rmul__ = __mul__  # multiplication is commutative

    def __truediv__(self, other: object):
        return self._combine(other, np.true_divide)

    def __rtruediv__(self, other: object):
        return self._combine(other, np.true_divide, reflected=True)

    def average(self, other: DataToExport, weight: int) -> DataToExport:
        """ Compute the weighted average between self and other DataToExport and attributes it to self

        Parameters
        ----------
        other: DataToExport
        weight: int
            The weight the 'other_data' holds with respect to self

        """
        def average(dwa: DataWithAxes, other_dwa: DataWithAxes) -> DataWithAxes:
            return dwa.average(other_dwa, weight)  # type: ignore[return-value]

        return self._combine(other, average)

    def accumulate(self, other: DataToExport, weight: int) -> DataToExport:
        """ Same as :meth:`average` but the standard error of the mean is also set as the ``errors`` of each averaged
        DataWithAxes, see :meth:`DataWithAxes.accumulate`

        Parameters
        ----------
        other: DataToExport
            The average of the ``weight`` previous acquisitions
        weight: int
            The weight the 'other_data' holds with respect to self
        """
        def average(dwa: DataWithAxes, other_dwa: DataWithAxes) -> DataWithAxes:
            return dwa.accumulate(other_dwa, weight)  # type: ignore[return-value]

        return self._combine(other, average)

    def mean_with_errors(self, axis: int = 0) -> DataToExport:
        """ Apply :meth:`DataWithAxes.mean_with_errors` to each DataWithAxes: the mean on ``axis`` of a buffer of
        acquisitions given at once, with the standard error of the mean as ``errors``

        The acquisitions have to be stacked on the same ``axis`` in all the DataWithAxes.

        Parameters
        ----------
        axis: int
            The axis of the acquisitions
        """
        return DataToExport(self.name, data=[dwa.mean_with_errors(axis) for dwa in self.data])

    def merge_as_dwa(self, dim: Union[str, DataDim], name: Optional[str] = None) -> Optional[DataWithAxes]:
        """ attempt to merge filtered dwa into one

        Only possible if all filtered dwa and underlying data have same shape

        Parameters
        ----------
        dim: DataDim or str
            will only try to merge dwa having this dimensionality
        name: str
            The new name of the returned dwa
        """
        dim = enum_checker(DataDim, dim)

        filtered_data = self.get_data_from_dim(dim)
        if len(filtered_data) != 0:
            dwa = filtered_data[0].deepcopy()
            for dwa_tmp in filtered_data[1:]:
                if dwa_tmp.shape == dwa.shape and dwa_tmp.distribution == dwa.distribution:
                    dwa.append(dwa_tmp)
            if name is None:
                name = self.name
            dwa.name = name
            return dwa
        return None

    def __repr__(self):
        """The data grouped by origin, one line each: name, dim, named shape and units"""
        try:
            return dte_text(self.name, [dwa.summary() for dwa in self.data])
        except Exception:
            return f'DataToExport: {self.name} <len:{len(self)}>'

    def _repr_html_(self):  # displayed by Jupyter when the object is the last expression of a cell
        return dte_html(self.name, [dwa.summary() for dwa in self.data])

    def __len__(self):
        return len(self.data)

    def __iter__(self):
        self._iter_index = 0
        return self

    def __next__(self) -> DataWithAxes:
        if self._iter_index < len(self):
            self._iter_index += 1
            return self.data[self._iter_index-1]
        else:
            raise StopIteration

    def __getitem__(self, item) -> Union[DataWithAxes, DataToExport]:
        if isinstance(item, str):
            return self._get_by_name(item)
        if isinstance(item, int) and 0 <= item < len(self):
            return self.data[item]
        elif isinstance(item, slice):
            return DataToExport(self.name, data=[self[ind] for ind in list(range(len(self))[item])])
        else:
            raise IndexError(f'The index should be a positive integer lower than the data length')

    def _get_by_name(self, key: str) -> DataWithAxes:
        """The data of the given name (``'spectro'``) or full name (``'Spectrometer/spectro'``), found with
        :meth:`get_data_from_name` and :meth:`get_data_from_full_name`

        Raises
        ------
        KeyError
            If there is none, or if several data have this name (then give the full name): the message lists the
            full names
        """
        names = [dwa.get_full_name() for dwa in self.data]
        if key in names:
            if names.count(key) > 1:
                raise DataKeyError(f"Several data have the full name '{key}' in {self.name}")
            return self.get_data_from_full_name(key)
        # matches are collected directly in self.data: get_data_from_names would build a DataToExport (changing the
        # origin of members without one) and would reset the container's iterator
        matches = [dwa for dwa in self.data if dwa.name == key]
        if len(matches) > 1:
            raise DataKeyError(f"Several data are named '{key}' in {self.name}, use the full name: "
                               f"{[dwa.get_full_name() for dwa in matches]}")
        if not matches:
            raise DataKeyError(f"No data named '{key}' in {self.name}, the data are: {names}")
        return matches[0]

    def __setitem__(self, key, value: DataWithAxes):
        if isinstance(key, int) and 0 <= key < len(self) and isinstance(value, DataWithAxes):
            self.data[key] = value
        else:
            raise IndexError(f'The index should be a positive integer lower than the data length')

    def get_names(self, dim: Optional[Union[DataDim, str]] = None) -> List[str]:
        """Get the names of the stored DataWithAxes,  eventually filtered by dim

        Parameters
        ----------
        dim: DataDim or str

        Returns
        -------
        list of str: the names of the (filtered) DataWithAxes data
        """
        if dim is None:
            return [data.name for data in self.data]
        else:
            return [data.name for data in self.get_data_from_dim(dim).data]

    def get_full_names(self, dim: Optional[Union[DataDim, str]] = None):
        """Get the ful names including the origin attribute into the returned value,  eventually filtered by dim

        Parameters
        ----------
        dim: DataDim or str

        Returns
        -------
        list of str: the names of the (filtered) DataWithAxes data constructed as : origin/name

        Examples
        --------
        d0 = DataWithAxes(name='datafromdet0', origin='det0')
        """
        if dim is None:
            return [data.get_full_name() for data in self.data]
        else:
            return [data.get_full_name() for data in self.get_data_from_dim(dim).data]

    def get_origins(self, dim: Optional[Union[DataDim, str]] = None):
        """Get the origins of the underlying data into the returned value,  eventually filtered by dim

        Parameters
        ----------
        dim: DataDim or str

        Returns
        -------
        list of str: the origins of the (filtered) DataWithAxes data

        Examples
        --------
        d0 = DataWithAxes(name='datafromdet0', origin='det0')
        """
        if dim is None:
            return list({dwa.origin for dwa in self.data})
        else:
            return list({dwa.origin for dwa in self.get_data_from_dim(dim).data})


    def get_data_from_full_name(self, full_name: str, deepcopy=False) -> DataWithAxes:
        """Get the DataWithAxes with matching full name"""
        if deepcopy:
            data = self.get_data_from_name_origin('/'.join(full_name.split('/')[1:]), full_name.split('/')[0]).deepcopy()  # type: ignore[union-attr]
        else:
            data = self.get_data_from_name_origin('/'.join(full_name.split('/')[1:]), full_name.split('/')[0])
        return data

    def get_data_from_full_names(self, full_names: List[str], deepcopy=False) -> DataToExport:
        """Get the data matching the given full names (see :meth:`get_data_from_full_name`) as a new DataToExport"""
        data = [self.get_data_from_full_name(full_name, deepcopy) for full_name in full_names]
        return DataToExport(name=self.name, data=data)

    def get_dim_presents(self) -> List[str]:
        """Get the names of the dimensions (Data0D, Data1D, ...) for which at least one data is present"""
        dims = []
        for dim in DataDim.names():
            if len(self.get_data_from_dim(dim)) != 0:
                dims.append(dim)

        return dims

    def get_data_from_source(self, source: Union[DataSource, str], deepcopy=False, sort_by_name=False) -> DataToExport:
        """Get the data matching the given DataSource

        Returns
        -------
        DataToExport: filtered with data matching the dimensionality
        """
        source = enum_checker(DataSource, source)
        return self.get_data_from_attribute('source', source, deepcopy=deepcopy, sort_by_name=sort_by_name)

    def get_data_from_missing_attribute(self, attribute: str, deepcopy=False) -> DataToExport:
        """ Get the data matching a given attribute value

        Parameters
        ----------
        attribute: str
            a string of a possible attribute
        deepcopy: bool
            if True the returned DataToExport will contain deepcopies of the DataWithAxes
        Returns
        -------
        DataToExport: filtered with data missing the given attribute
        """
        if deepcopy:
            return DataToExport(self.name, data=[dwa.deepcopy() for dwa in self if not hasattr(dwa, attribute)])
        else:
            return DataToExport(self.name, data=[dwa for dwa in self if not hasattr(dwa, attribute)])

    def get_data_from_attribute(self, attribute: str,
                                attribute_value: Any,
                                deepcopy=False,
                                sort_by_name=False) -> DataToExport:
        """Get the data matching a given attribute value

        Parameters
        ----------
        attribute: str
            The name of the attribute to sort data with
        attribute_value: Any
            The value of the attribute
        deepcopy: bool
            If True, the returned data are deepcopied from the original
        sort_by_name: bool
            If True the returned data are sorted alphabetically using their name, default is False

        Returns
        -------
        DataToExport: filtered with data matching the attribute presence and value
        """
        selection = find_objects_in_list_from_attr_name_val(self.data, attribute, attribute_value,
                                                            return_first=False)
        if sort_by_name:
            selection.sort(key=lambda elt: elt[0].name)
        if deepcopy:
            data = [sel[0].deepcopy() for sel in selection]
        else:
            data = [sel[0] for sel in selection]
        return DataToExport(name=self.name, data=data)

    def get_data_from_dim(self, dim: Union[DataDim, str], deepcopy=False, sort_by_name=False) -> DataToExport:
        """Get the data matching the given DataDim

        Returns
        -------
        DataToExport: filtered with data matching the dimensionality
        """
        dim = enum_checker(DataDim, dim)
        return self.get_data_from_attribute('dim', dim, deepcopy=deepcopy, sort_by_name=sort_by_name)

    def get_data_from_dims(self, dims: List[DataDim], deepcopy=False, sort_by_name=False) -> DataToExport:
        """Get the data matching the given DataDim

        Returns
        -------
        DataToExport: filtered with data matching the dimensionality
        """
        data = DataToExport(name=self.name)
        for dim in dims:
            data.append(self.get_data_from_dim(dim, deepcopy=deepcopy, sort_by_name=sort_by_name))
        return data

    def get_data_from_sig_axes(self, Naxes: int, deepcopy: bool = False) -> DataToExport:
        """Get the data matching the given number of signal axes

        Parameters
        ----------
        Naxes: int
            Number of signal axes in the DataWithAxes objects

        Returns
        -------
        DataToExport: filtered with data matching the number of signal axes
        """
        data = DataToExport(name=self.name)
        for _data in self:
            if len(_data.sig_indexes) == Naxes:
                if deepcopy:
                    data.append(_data.deepcopy())
                else:
                    data.append(_data)
        return data

    def get_data_from_Naxes(self, Naxes: int, deepcopy: bool = False) -> DataToExport:
        """Get the data matching the given number of axes

        Parameters
        ----------
        Naxes: int
            Number of axes in the DataWithAxes objects

        Returns
        -------
        DataToExport: filtered with data matching the number of axes
        """
        data = DataToExport(name=self.name)
        for _data in self:
            if len(_data.shape) == Naxes:
                if deepcopy:
                    data.append(_data.deepcopy())
                else:
                    data.append(_data)
        return data

    def get_data_with_naxes_lower_than(self, n_axes=2, deepcopy: bool = False) -> DataToExport:
        """Get the data with n axes lower than the given number

        Parameters
        ----------
        Naxes: int
            Number of axes in the DataWithAxes objects

        Returns
        -------
        DataToExport: filtered with data matching the number of axes
        """
        data = DataToExport(name=self.name)
        for _data in self:
            if _data.n_axes <= n_axes:
                if deepcopy:
                    data.append(_data.deepcopy())
                else:
                    data.append(_data)
        return data

    def get_data_from_name(self, name: str) -> DataWithAxes:
        """Get the data matching the given name"""
        data, _ = find_objects_in_list_from_attr_name_val(self.data, 'name', name, return_first=True)
        return data

    def get_data_from_names(self, names: List[str] | str) -> DataToExport:
        """Get the data whose name is in `names` as a new DataToExport"""
        if isinstance(names, str):
            names = [names]
        return DataToExport(self.name, data=[dwa for dwa in self if dwa.name in names])

    def get_data_from_origins(self, origins: list[str] | str) -> DataToExport:
        """Get the data whose origin is in `origins` as a new DataToExport"""
        if isinstance(origins, str):
            origins = [origins]
        return DataToExport(self.name, data=[dwa for dwa in self if dwa.origin in origins])

    def get_data_from_name_origin(self, name: str, origin: str = '') -> Optional[DataWithAxes]:
        """Get the data matching the given name and the given origin"""
        if origin == '':
            data, _ = find_objects_in_list_from_attr_name_val(self.data, 'name', name, return_first=True)
        else:
            selection = find_objects_in_list_from_attr_name_val(self.data, 'name', name, return_first=False)
            selection = [sel[0] for sel in selection]
            data, _ = find_objects_in_list_from_attr_name_val(selection, 'origin', origin)
        return data

    def index(self, data: DataWithAxes):
        """ Here use a comparison to assert data is equal to one element in the list

        But the __eq__ method is not checking the name while it is the main issue for elt finding
        Hence here I'm doing both checks
        """
        for ind, dwa in enumerate(self.data):
            if dwa.name == data.name and dwa == data:
                return ind
        raise ValueError

    def index_from_name_origin(self, name: str, origin: str = '') -> int:
        """Get the index of a given DataWithAxes within the list of data"""
        if origin == '':
            _, index = find_objects_in_list_from_attr_name_val(self.data, 'name', name, return_first=True)
        else:
            selection = find_objects_in_list_from_attr_name_val(self.data, 'name', name, return_first=False)
            data_selection = [sel[0] for sel in selection]
            index_selection = [sel[1] for sel in selection]
            _, index = find_objects_in_list_from_attr_name_val(data_selection, 'origin', origin)
            index = index_selection[index]
        return index

    def pop(self, index: int) -> DataWithAxes:
        """return and remove the DataWithAxes referred by its index

        Parameters
        ----------
        index: int
            index as returned by self.index_from_name_origin

        See Also
        --------
        index_from_name_origin
        """
        return self.data.pop(index)

    def remove(self, dwa: DataWithAxes):
        """ Use the DataWithAxes object comparison __eq__ to retrieve the elt to remove

        Parameters
        ----------
        dwa: DataWithAxes
            The da to remove from the list
        """
        for ind, dwa_tmp in enumerate(self):
            if dwa_tmp == dwa and dwa_tmp.name == dwa.name:
                return self.data.pop(ind)
        raise ValueError()

    @property
    def data(self) -> List[DataWithAxes]:
        """List[DataWithAxes]: get the data contained in the object"""
        return self._data

    @data.setter
    def data(self, new_data: List[DataWithAxes]):
        for dat in new_data:
            self._check_data_type(dat)
        self._data[:] = [dat for dat in new_data]  # shallow copyto make sure that if the original
        # list is changed, the change will not be applied in here

        self.affect_name_to_origin_if_none()

    @staticmethod
    def _check_data_type(data: DataWithAxes):
        """Make sure data is a DataWithAxes object or inherited"""
        if not isinstance(data, DataWithAxes):
            raise TypeError('Data stored in a DataToExport object should be objects inherited from DataWithAxis')

    def deepcopy(self):
        """Return a deep copy of this object, named 'Copy', with deep copies of its data"""
        return DataToExport('Copy', data=[data.deepcopy() for data in self])

    @dispatch(list)
    def append(self, data_list: List[DataWithAxes]):
        """Append each DataWithAxes of the list, see the DataWithAxes version"""
        for dwa in data_list:
            self.append(dwa)

    @dispatch(DataWithAxes)  # type: ignore[no-redef]  # multipledispatch
    def append(self, dwa: DataWithAxes):
        """Append/replace DataWithAxes object to the data attribute

        Make sure only one DataWithAxes object with a given name is in the list except if they don't
        have the same
        origin identifier
        """
        dwa = dwa.deepcopy()
        self._check_data_type(dwa)
        obj = self.get_data_from_name_origin(dwa.name, dwa.origin)
        if obj is not None:
            self._data.pop(self.data.index(obj))
        self._data.append(dwa)

    @dispatch(object)  # type: ignore[no-redef]  # multipledispatch
    def append(self, dte: DataToExport):
        """Append the data of another DataToExport (other objects are ignored)"""
        if isinstance(dte, DataToExport):
            self.append(dte.data)

    def to_xarray(self):
        """Convert this DataToExport to an xarray.DataTree.

        The root node carries ``pymodaq_name`` in its attrs. Each DataWithAxes
        becomes a child node whose dataset is produced by
        ``DataWithAxes.to_xarray()``.

        Returns
        -------
        xr.DataTree

        Raises
        ------
        ImportError
            If xarray is not installed.
        """
        try:
            import xarray as xr
        except ImportError:
            raise ImportError(
                "xarray is required for to_xarray(). "
                "Install it with: pip install 'pymodaq_data[xarray]'",
            )

        children = {dwa.name: xr.DataTree(dataset=dwa.to_xarray()) for dwa in self}
        root_ds = xr.Dataset(attrs={'pymodaq_name': self.name})
        return xr.DataTree(dataset=root_ds, children=children)

    @classmethod
    def from_xarray(cls, dt, name: Optional[str] = None) -> 'DataToExport':
        """Construct a DataToExport from an xarray.DataTree or a dict of Datasets.

        Parameters
        ----------
        dt : xr.DataTree or dict[str, xr.Dataset]
        name : str, optional
            Override the name; if None, read from ``dt.attrs['pymodaq_name']``.

        Returns
        -------
        DataToExport

        Raises
        ------
        ImportError
            If xarray is not installed.
        """
        try:
            import xarray as xr
        except ImportError:
            raise ImportError(
                "xarray is required for from_xarray(). "
                "Install it with: pip install 'pymodaq_data[xarray]'",
            )

        if isinstance(dt, xr.DataTree):
            root_attrs = dt.dataset.attrs if dt.dataset is not None else {}
            dte_name = name or root_attrs.get('pymodaq_name', 'from_xarray')
            data_list = [
                DataWithAxes.from_xarray(child.dataset)
                for child in dt.children.values()
            ]
        else:
            # dict[str, xr.Dataset] fallback
            dte_name = name or 'from_xarray'
            data_list = [DataWithAxes.from_xarray(ds) for ds in dt.values()]

        return cls(name=dte_name, data=data_list)


if __name__ == '__main__':
    d = DataRaw('hjk', units='m', data=[np.array([0, 1, 2])])
    dm = DataRaw('hjk', units='mm', data=[np.array([0, 1, 2])])
    d + d
    d - d

    d1 = DataFromRoi(name=f'Hlineout_', data=[np.zeros((24,))],
                     x_axis=Axis(data=np.zeros((24,)), units='myunits', label='mylabel1'))
    d2 = DataFromRoi(name=f'Hlineout_', data=[np.zeros((12,))],
                     x_axis=Axis(data=np.zeros((12,)),
                                 units='myunits2',
                                 label='mylabel2'))

    Nsig = 200
    Nnav = 10
    x = np.linspace(-Nsig/2, Nsig/2-1, Nsig)

    dat = np.zeros((Nnav, Nsig))
    for ind in range(Nnav):
        dat[ind] = mutils.gauss1D(x, 50 * (ind -Nnav / 2), 25 / np.sqrt(2))

    data = DataRaw('mydata', data=[dat], nav_indexes=(0,),
                   axes=[Axis('nav', data=np.linspace(0, Nnav-1, Nnav), index=0),
                         Axis('sig', data=x, index=1)])

    data + data

    data2 = copy.copy(data)

    data3 = data.deepcopy_with_new_data([np.sum(dat, 1)], remove_axes_index=(1,))

    print('done')

