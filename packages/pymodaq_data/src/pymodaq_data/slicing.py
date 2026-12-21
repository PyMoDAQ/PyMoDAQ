# -*- coding: utf-8 -*-
"""
Created the 07/11/2022

@author: Sebastien Weber
"""
from typing import Union, List, Optional, TYPE_CHECKING
import numpy as np

if TYPE_CHECKING:
    from pymodaq_data import DataWithAxes, Axis


class SpecialSlicers(object):
    """make it elegant to apply a slice to navigation or signal dimensions"""
    def __init__(self, obj: Union['DataWithAxes', 'Axis'], is_navigation, is_index=True):
        self.is_navigation = is_navigation
        self.is_index = is_index
        self.obj = obj

    def __getitem__(self, slices) -> Union['DataWithAxes', 'Axis']:
        if (hasattr(self.obj, 'axes') and self.obj.distribution.name == 'spread' and not self.is_index
                and self.is_navigation):
            # the navigation axes of spread data hold one value per point, in no order: no value range to slice.
            # Their signal axes are ordinary ones
            raise NotImplementedError('Impossible to slice by value the navigation axes of a spread data object')
        return self.obj._slicer(slices, self.is_navigation, is_index=self.is_index)


class SpecialSlicersData(SpecialSlicers):

    def __setitem__(self, slices, data: Union[np.ndarray, 'DataWithAxes', 'Axis']):
        """x.__setitem__(slices, data) <==> x[slices]=data
        """
        total_slices, slices_index = self.obj._compute_slices(slices, self.is_navigation, is_index=self.is_index)

        if hasattr(self.obj, 'base_type') and self.obj.base_type == 'Axis':
            if isinstance(data, np.ndarray):
                data_to_replace = data
            else:
                data_to_replace = data.get_data()
            if hasattr(self.obj, 'units') and self.obj.data is None:
                self.obj.create_linear_data(len(self.obj))
            self.obj.data[total_slices] = data_to_replace
        else:
            for ind in range(len(self.obj)):
                if isinstance(data, np.ndarray):
                    data_to_replace = data
                else:  # means it's a DataWithAxes
                    data_to_replace = data[ind]
                self.obj[ind][total_slices] = data_to_replace

    def __len__(self):
        return self.obj.axes_manager.sig_shape[0]


class LabelSlicers:
    """Select along the axes of a data object by the label of the axis (``dwa.sel`` by value, ``dwa.isel`` by index)

    Three equivalent ways to write the same selection::

        dwa.sel(pos=2, wl=(512, 535))     # call: a tuple is a range, the end is excluded, None leaves an end open
        dwa.sel.wl[512:535]               # named indexer: an axis label, then a slice
        dwa.sel['wave length', 512:535]   # for a label that is not a valid Python name

    ``sel`` takes values in the units of the axis (or pint quantities) and picks the nearest point for a single value;
    a range ``(start, stop)`` selects the points with ``start <= value < stop``, as ``vsig`` does;
    ``isel`` takes indexes (an int or a slice). Whatever the selection, the result has the same kind as the data and
    keeps its name, origin, units, labels and attributes. The axes selected with a single value are removed.
    """

    def __init__(self, obj: 'DataWithAxes', is_index: bool):
        self._obj = obj
        self._is_index = is_index

    def __call__(self, indexers: Optional[dict] = None, **kwargs) -> 'DataWithAxes':
        indexers = {**(indexers or {}), **kwargs}
        # all the selections are resolved on the original data, then applied at once: the order of the keywords does
        # not matter and an axis of size one is not lost before its own selection
        selections = {}
        for label, selection in indexers.items():
            axis = self._obj.axis[label]
            if (not self._is_index and axis.index in self._obj.nav_indexes
                    and self._obj.distribution.name == 'spread'):
                raise NotImplementedError('Impossible to select by value along the navigation axes of a spread data '
                                          'object, use isel')
            if axis.index in selections:
                raise ValueError(f'Several selections along the same dimension (axis {label})')
            selections[axis.index] = _index_selection(axis, selection, self._is_index)
        if not selections:
            return self._obj
        return self._obj._select_indexes(selections)

    def __getattr__(self, label: str) -> '_LabelIndexer':
        if label.startswith('_'):  # not an axis label: keeps copy, pickle... working
            raise AttributeError(label)
        return _LabelIndexer(self, label)

    def __getitem__(self, key) -> 'DataWithAxes':
        if isinstance(key, tuple) and len(key) == 2 and isinstance(key[0], str):
            return self({key[0]: key[1]})
        raise TypeError("Use sel['axis label', a:b] or sel.label[a:b], or call sel(label=...)")


class _LabelIndexer:
    """``dwa.sel.wl``: waits for the selection to apply along the axis ``wl``"""

    def __init__(self, slicers: LabelSlicers, label: str):
        self._slicers = slicers
        self._label = label

    def __getitem__(self, selection) -> 'DataWithAxes':
        return self._slicers({self._label: selection})


LIST_OF_POINTS_MESSAGE = ('A list of separate points is not supported: use a slice for a range of indexes (isig, inav, isel) '
                          'or a tuple or a slice for a range of values (vsig, vnav, sel)')


def _index_selection(axis: 'Axis', selection, is_index: bool) -> Union[int, slice]:
    """The index (int) or the slice of indexes an axis selection stands for"""
    if isinstance(selection, (list, np.ndarray)):
        raise NotImplementedError(LIST_OF_POINTS_MESSAGE)
    if isinstance(selection, slice) and selection.step not in (None, 1) and not is_index:
        raise ValueError('A step cannot be given in a selection by value')
    if is_index:
        if isinstance(selection, (int, np.integer)):
            return int(selection)
        if isinstance(selection, slice):
            return selection
        raise TypeError(f'isel takes an int or a slice for the axis {axis.label}, not {selection!r}')
    if isinstance(selection, tuple):
        if len(selection) != 2:
            raise ValueError('A range is a tuple (start, stop)')
        selection = slice(*selection)
    if isinstance(selection, slice):
        return value_range_to_slice(axis, selection.start, selection.stop)
    return nearest_index(axis, selection)


def value_range_to_slice(axis: 'Axis', start, stop) -> slice:
    """The slice of indexes of the points of an axis with ``start <= value < stop``

    The bounds are numbers, pint quantities or strings such as ``"512 nm"`` (converted to the units of the axis), in any order, and None leaves an
    end open. It does not depend on the direction of the axis. It is the single resolver of the ranges of values,
    for ``sel`` and for ``vsig``/``vnav``.

    Raises
    ------
    ValueError
        if no point of the axis is in the range
    NotImplementedError
        if the points in the range are not contiguous (the axis is not sorted)
    """
    values = _axis_values(axis)
    low = _as_axis_units(axis, start)
    high = _as_axis_units(axis, stop)
    if low is not None and high is not None and low > high:
        low, high = high, low  # explicit bounds can be given in any order
    mask = np.ones(values.shape, dtype=bool)  # an open end does not bound anything
    if low is not None:
        mask &= values >= low
    if high is not None:
        mask &= values < high  # a range of values is half-open: start <= value < stop
    found = np.flatnonzero(mask)
    if found.size == 0:
        raise ValueError(f'No point of the axis {axis.label} (range: {np.nanmin(values):.4g} - {np.nanmax(values):.4g} '
                         f'{axis.units}) from {low} to {high} (end excluded)')
    if found.size > 1 and np.any(np.diff(found) != 1):
        raise NotImplementedError(f'The points of the axis {axis.label} selected by the range are not contiguous '
                                  f'(axis not sorted), a selection of separate points is not supported yet')
    return slice(int(found[0]), int(found[-1]) + 1)


_EXACT_FLOAT_INTEGER = 2 ** 53  # the integers up to this value are exact as floats


def _axis_values(axis: 'Axis') -> np.ndarray:
    """The values of an axis: integers are kept as integers (exact comparisons), the others are floats"""
    values = np.asarray(axis.get_data())
    if np.issubdtype(values.dtype, np.integer):
        return values
    return values.astype(float)


def nearest_index(axis: 'Axis', value) -> int:
    """Index of the point of an axis the nearest to a value (a number or a pint quantity)

    The distances are exact for integer axes and integer values, even beyond 2**53 (timestamps in ns for instance).
    """
    values = _axis_values(axis)
    target = _as_axis_units(axis, value)
    if target is None:
        raise ValueError('A value is needed to find the nearest point of an axis')
    if np.issubdtype(values.dtype, np.integer):
        if isinstance(target, int) and values.size > 0 and max(abs(int(values.max())), abs(int(values.min()))) > _EXACT_FLOAT_INTEGER:
            return int(np.argmin(np.abs(values.astype(object) - target)))  # python integers: no rounding, no overflow
        return int(np.argmin(np.abs(values.astype(float) - float(target))))  # floats: no overflow with unsigned integers
    return int(np.nanargmin(np.abs(values - float(target))))  # NaN are ignored


def _as_axis_units(axis: 'Axis', value) -> Optional[Union[int, float]]:
    """A number in the units of the axis (a pint quantity or a string such as ``'512 nm'`` is converted), None stays None

    Integers stay integers (exact), the other values are floats.
    """
    if value is None:
        return None
    if isinstance(value, str):
        from pymodaq_data import Q_
        value = Q_(value.strip())  # '512.5 nm' is a quantity, '512.5' is a plain number in the units of the axis
        if value.dimensionless and value.units == Q_(1).units:
            value = value.magnitude
    if hasattr(value, 'm_as'):
        magnitude = value.m_as(axis.units)
        if isinstance(magnitude, (int, np.integer)) and not isinstance(magnitude, (bool, np.bool_)):
            return int(magnitude)  # same units: an integer stays exact
        return float(magnitude)
    if isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_)):
        return int(value)
    return float(value)


class AxisAccessor:
    """Get an axis of a data by its label or by its index, with brackets or with a call

    >>> dwa.axis['wl']      # by label
    >>> dwa.axis[1]         # the axis having index 1 (the dimension of the data it describes)
    >>> dwa.axis('wl')      # same as dwa.axis['wl']

    A KeyError listing the axes is raised if there is none, a ValueError if several axes have the same label (use the
    index then). For spread data, several navigation axes share the same
    index: a list of them is then returned when asking for this index.
    """
    def __init__(self, dwa):
        self._dwa = dwa

    def __getitem__(self, key):
        axes = list(self._dwa.axes)
        if isinstance(key, str):
            found = [axis for axis in axes if axis.label == key]
            if not found:
                raise KeyError(f"No axis labelled '{key}', the axes are: {[axis.label for axis in axes]}")
            if len(found) > 1:
                raise ValueError(f"The label '{key}' is shared by {len(found)} axes (indexes "
                                 f"{[axis.index for axis in found]}): get the axis by its index instead")
            return found[0]
        if isinstance(key, (int, np.integer)):
            found = [axis for axis in axes if axis.index == key]
            if not found:
                raise KeyError(f"No axis with index {key}, the axes are: "
                               f"{[(axis.index, axis.label) for axis in axes]}")
            return found[0] if len(found) == 1 else found
        raise TypeError(f'An axis is got by its label (str) or its index (int), not {key!r}')

    __call__ = __getitem__

    def __repr__(self):
        return f'<axes of {self._dwa.name!r}: {[axis.label for axis in self._dwa.axes]}>'
