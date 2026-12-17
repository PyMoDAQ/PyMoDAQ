import time

from collections.abc import Iterable

import copy
from numbers import Number
from typing import Callable, List, Tuple, Union
from typing import Iterable as IterableType

from multipledispatch import dispatch
import numpy as np
import pyqtgraph as pg
from qtpy import QtGui, QtCore, QtWidgets
from pymodaq_gui.utils.dock import Dock
from scipy.spatial import Delaunay as Triangulation

from pymodaq_utils.config import GlobalConfig
from pymodaq_data import data as data_mod

config = GlobalConfig()


def make_dashed_pens(color: tuple, nstyle=3):
    pens = [dict(color=color, width=config('data', 'plotting', 'linewidth'))]
    if nstyle > 1:
        for ind in range(nstyle - 1):
            pens.append(dict(color=color,
                             dash=np.array([5, 5]) * (ind + 1),
                             width=config('data', 'plotting', 'linewidth')))
    return pens


class Point:
    def __init__(self, *elt: IterableType[float]):
        """Initialize a geometric point in an arbitrary number of dimensions

        Parameters
        ----------
        elt: either a tuple of floats, passed as multiple parameters or a single Iterable parameter
        """
        if len(elt) == 1 and isinstance(elt[0], Iterable):
            elt = elt[0]

        self._coordinates: np.ndarray = np.atleast_1d(np.squeeze(elt))
        self._ndim = len(elt)

    @property
    def coordinates(self):
        return self._coordinates

    def copy(self):
        return Point(self.coordinates.copy())

    def __getitem__(self, item: int) -> float:
        return float(self._coordinates[item])

    def __setitem__(self, key: int, value: float):
        self._coordinates[key] = value

    def __len__(self):
        return self._ndim

    def _compare_length(self, other: 'Point'):
        if len(self) != len(other):
            raise ValueError('Those points should be expressed in the same coordinate system and dimensions')

    def __eq__(self, other):
        if isinstance(other, Point):
            return np.allclose(self.coordinates, other.coordinates)
        else:
            return False

    def __add__(self, other: Union['Point', 'Vector']):
        self._compare_length(other)
        return Point(*(self._coordinates + other._coordinates))

    def __sub__(self, other: 'Point'):
        self._compare_length(other)
        return Point(*(self._coordinates - other._coordinates))

    def __repr__(self):
        return f'Point({self.coordinates})'


class Vector:
    def __init__(self, coordinates: Union[Point, np.ndarray], origin: Point = None):
        if isinstance(coordinates, Point):
            self._coordinates = coordinates.coordinates
        else:
            self._coordinates = coordinates

        if origin is None:
            origin = np.zeros((len(coordinates)))
        else:
            self._compare_length(origin)

        self._origin = origin

    def _compare_length(self, other: 'Point'):
        if len(self) != len(other):
            raise ValueError('Those Points/Vectors should be expressed in the same coordinate system and dimensions')

    @property
    def origin(self):
        return self._origin

    @property
    def coordinates(self):
        return self._coordinates

    def copy(self):
        return Vector(self.coordinates.copy(), origin=self.origin.copy())

    def __len__(self):
        return len(self._coordinates)

    def norm(self):
        return np.linalg.norm(self._coordinates)

    def unit_vector(self):
        return self * (1 / self.norm())

    def __add__(self, other: 'Vector'):
        self._compare_length(other)
        return Vector(self.coordinates + other.coordinates, origin=self.origin.copy())

    def __sub__(self, other: 'Vector'):
        self._compare_length(other)
        return Vector(self.coordinates - other.coordinates, origin=self.origin.copy())

    def __mul__(self, other: Number):
        if not isinstance(other, Number):
            raise TypeError(f'Cannot multiply a vector with {other}')
        return Vector(other * self.coordinates, origin=self.origin.copy())

    def dot(self, other: 'Vector'):
        self._compare_length(other)
        return np.dot(self.coordinates, other.coordinates)

    def cross(self, other: 'Vector'):
        self._compare_length(other)
        return np.cross(self.coordinates, other.coordinates)

    def __repr__(self):
        return f'Vector({self.coordinates})/Origin({self.origin.coordinates})'


def get_sub_segmented_positions(spacing: float, points: List[Point]) -> List[np.ndarray]:
    """Get Points coordinates spaced in between subsequent Points

    Parameters
    ----------
    spacing: float
        Distance between two subpoints
    points: List[Point]
        List of Points in arbitrary dimension forming segments one want to sample with a distance equal to spacing

    Returns
    -------
    List[np.ndarray]: The list of the coordinates of the points
    """
    positions = []
    for ind in range(len(points) - 1):
        vect = Vector(points[ind+1]-points[ind], origin=points[ind])
        npts = 0
        while npts * spacing < vect.norm():
            positions.append(
                (vect.origin + vect.unit_vector() * npts * spacing).coordinates)
            npts += 1

    # # add_last point not taken into account
    positions.append(points[-1].coordinates)
    return positions


def get_sub_segmented_n_positions(spacing: float, points: List[Point], limit: int = None) -> int:
    """Number of Points returned by get_sub_segmented_positions, without building them

    Parameters
    ----------
    spacing: float
        Distance between two subpoints
    points: List[Point]
        List of Points in arbitrary dimension forming segments one want to sample with a distance equal to spacing
    limit: int, optional
        If the raw number of positions (total length / spacing) exceeds this limit, it is returned directly
        instead of the exact one (the exact count is then not needed and may be huge to compute)

    Returns
    -------
    int
    """
    norms = [np.linalg.norm((points[ind + 1] - points[ind]).coordinates) for ind in range(len(points) - 1)]
    if limit is not None and sum(norms) / spacing > limit:
        return int(sum(norms) / spacing) + 1
    npts = 1  # the last point
    for norm in norms:
        # same comparison as in get_sub_segmented_positions
        npts += int(np.count_nonzero(np.arange(int(norm / spacing) + 2) * spacing < norm))
    return npts


class QVector(QtCore.QLineF):
    def __init__(self, *elt):
        super().__init__(*elt)

    def __repr__(self):
        return f"PyMoDAQ's QVector({self.x1()}, {self.y1()}, {self.x2()}, {self.y2()})"

    def __add__(self, qvect):
        v = QVector(self.x1() + qvect.x1(), self.y1() + qvect.y1(), self.x2() + qvect.x2(), self.y2() + qvect.y2())
        return v

    def __sub__(self, qvect):
        v = QVector(self.x1() - qvect.x1(), self.y1() - qvect.y1(), self.x2() - qvect.x2(), self.y2() - qvect.y2())
        return v

    def __mul__(self, coeff=float(1)):
        v = QVector(coeff * self.x1(), coeff * self.y1(), coeff * self.x2(), coeff * self.y2())
        return v

    def copy(self):
        vec = QVector()
        vec.setPoints(copy.copy(self.p1()), copy.copy(self.p2()))
        return vec

    def vectorize(self):
        v = QVector(QtCore.QPointF(0, 0), self.p2() - self.p1())
        return v

    def norm(self):
        return self.length()

    def unitVector(self):
        vec = self * (1 / self.length())
        return vec

    def normalVector(self):
        vec = self.vectorize()
        vec = QVector(0, 0, -vec.p2().y(), vec.p2().x())
        return vec

    def normalVector_not_vectorized(self):
        vec = self.vectorize()
        vec = QVector(0, 0, -vec.p2().y(), vec.p2().x())
        vec.translate(self.p1())
        return vec

    def dot(self, qvect):
        """
        scalar product
        """
        v1 = self.vectorize()
        v2 = qvect.vectorize()
        prod = v1.x2() * v2.x2() + v1.y2() * v2.y2()
        return prod

    def prod(self, qvect):
        """
        vectoriel product length along z
        """
        v1 = self.vectorize()
        v2 = qvect.vectorize()
        prod = v1.x2() * v2.y2() - v1.y2() * v2.x2()
        return prod

    def translate_to(self, point=QtCore.QPointF(0, 0)):
        vec = self + QVector(self.p1(), point)
        return vec


def makeAlphaTriangles(data, lut=None, levels=None, scale=None, useRGBA=False):
    """
    Convert an array of values into an ARGB array suitable for building QImages,
    OpenGL textures, etc.

    Returns the ARGB array (unsigned byte) and a boolean indicating whether
    there is alpha channel data. This is a two stage process:

    0) compute the polygons (triangles) from triangulation of the points
    1) Rescale the data based on the values in the *levels* argument (min, max).
    2) Determine the final output by passing the rescaled values through a
       lookup table.

    Both stages are optional.

    ============== ==================================================================================
    **Arguments:**
    data           numpy array of int/float types. If
    levels         List [min, max]; optionally rescale data before converting through the
                   lookup table. The data is rescaled such that min->0 and max->*scale*::

                      rescaled = (clip(data, min, max) - min) * (*scale* / (max - min))

                   It is also possible to use a 2D (N,2) array of values for levels. In this case,
                   it is assumed that each pair of min,max values in the levels array should be
                   applied to a different subset of the input data (for example, the input data may
                   already have RGB values and the levels are used to independently scale each
                   channel). The use of this feature requires that levels.shape[0] == data.shape[-1].
    scale          The maximum value to which data will be rescaled before being passed through the
                   lookup table (or returned if there is no lookup table). By default this will
                   be set to the length of the lookup table, or 255 if no lookup table is provided.
    lut            Optional lookup table (array with dtype=ubyte).
                   Values in data will be converted to color by indexing directly from lut.
                   The output data shape will be input.shape + lut.shape[1:].
                   Lookup tables can be built using ColorMap or GradientWidget.
    useRGBA        If True, the data is returned in RGBA order (useful for building OpenGL textures).
                   The default is False, which returns in ARGB order for use with QImage
                   (Note that 'ARGB' is a term used by the Qt documentation; the *actual* order
                   is BGRA).
    ============== ==================================================================================
    """
    points = data[:, :2]
    values = data[:, 2]

    profile = pg.debug.Profiler()
    if points.ndim not in (2,):
        raise TypeError("points must be 1D sequence of points")

    tri = Triangulation(points)
    tri_data = np.zeros((len(tri.simplices),))
    for ind, pts in enumerate(tri.simplices):
        tri_data[ind] = np.mean(values[pts])
    data = tri_data.copy()
    if lut is not None and not isinstance(lut, np.ndarray):
        lut = np.array(lut)

    if levels is None:
        # automatically decide levels based on data dtype
        if data.dtype.kind == 'u':
            levels = np.array([0, 2 ** (data.itemsize * 8) - 1])
        elif data.dtype.kind == 'i':
            s = 2 ** (data.itemsize * 8 - 1)
            levels = np.array([-s, s - 1])
        elif data.dtype.kind == 'b':
            levels = np.array([0, 1])
        else:
            raise Exception('levels argument is required for float input types')
    if not isinstance(levels, np.ndarray):
        levels = np.array(levels)
    if levels.ndim == 1:
        if levels.shape[0] != 2:
            raise Exception('levels argument must have length 2')
    elif levels.ndim == 2:
        if lut is not None and lut.ndim > 1:
            raise Exception('Cannot make ARGB data when both levels and lut have ndim > 2')
        if levels.shape != (data.shape[-1], 2):
            raise Exception('levels must have shape (data.shape[-1], 2)')
    else:
        raise Exception("levels argument must be 1D or 2D (got shape=%s)." % repr(levels.shape))

    profile()

    # Decide on maximum scaled value
    if scale is None:
        if lut is not None:
            scale = lut.shape[0] - 1
        else:
            scale = 255.

    # Decide on the dtype we want after scaling
    if lut is None:
        dtype = np.ubyte
    else:
        dtype = np.min_scalar_type(lut.shape[0] - 1)

    # Apply levels if given
    if levels is not None:
        if isinstance(levels, np.ndarray) and levels.ndim == 2:
            # we are going to rescale each channel independently
            if levels.shape[0] != data.shape[-1]:
                raise Exception(
                    "When rescaling multi-channel data, there must be the same number of levels as channels (data.shape[-1] == levels.shape[0])")
            newData = np.empty(data.shape, dtype=int)
            for i in range(data.shape[-1]):
                minVal, maxVal = levels[i]
                if minVal == maxVal:
                    maxVal += 1e-16
                newData[..., i] = pg.functions.rescaleData(data[..., i], scale / (maxVal - minVal), minVal, dtype=dtype)
            data = newData
        else:
            # Apply level scaling unless it would have no effect on the data
            minVal, maxVal = levels
            if minVal != 0 or maxVal != scale:
                if minVal == maxVal:
                    maxVal += 1e-16
                data = pg.functions.rescaleData(data, scale / (maxVal - minVal), minVal, dtype=dtype)

    profile()

    # apply LUT if given
    if lut is not None:
        data = pg.functions.applyLookupTable(data, lut)
    else:
        if data.dtype is not np.ubyte:
            data = np.clip(data, 0, 255).astype(np.ubyte)

    profile()

    # this will be the final image array
    imgData = np.empty((data.shape[0],) + (4,), dtype=np.ubyte)

    profile()

    # decide channel order
    if useRGBA:
        order = [0, 1, 2, 3]  # array comes out RGBA
    else:
        order = [2, 1, 0, 3]  # for some reason, the colors line up as BGR in the final image.

    # TODO check this
    # copy data into image array
    if data.ndim == 1:
        # This is tempting:
        #   imgData[..., :3] = data[..., np.newaxis]
        # ..but it turns out this is faster:
        for i in range(3):
            imgData[..., i] = data
    elif data.shape[1] == 1:
        for i in range(3):
            imgData[..., i] = data[..., 0]
    else:
        for i in range(0, data.shape[1]):
            imgData[..., i] = data[..., order[i]]

    profile()

    # add opaque alpha channel if needed
    if data.ndim == 1 or data.shape[1] == 3:
        alpha = False
        imgData[..., 3] = 255
    else:
        alpha = True

    profile()
    return tri, tri_data, imgData, alpha


def makePolygons(tri):
    polygons = []
    for seq in tri.points[tri.simplices]:
        polygons.append(QtGui.QPolygonF([QtCore.QPointF(*s) for s in seq] + [QtCore.QPointF(*seq[0])]))
    return polygons


class Data0DWithHistory:
    """Object to store scalar values and keep a history of a given length to them"""
    def __init__(self, Nsamples=200, sync_x_axis=True):
        super().__init__()
        self._data = dict([])
        self.last_data: data_mod.DataRaw = None
        self._Nsamples = Nsamples
        self._xaxis = None
        self._timestamps: np.ndarray = np.array([])
        self._data_length = 0
        self._sync_x_axis = sync_x_axis

    @property
    def sync_x_axis(self) -> bool:
        return self._sync_x_axis

    @sync_x_axis.setter
    def sync_x_axis(self, value: bool):
        self._sync_x_axis = value

    @property
    def size(self):
        return self._data_length

    @property
    def length(self):
        return self._Nsamples

    @length.setter
    def length(self, history_length: int):
        if history_length > 0:
            self._Nsamples = history_length

    def __len__(self):
        return self.length

    def add_data(self, data: data_mod.DataWithAxes, timestamp: float = None):
        self.last_data = data
        if timestamp is None:
            timestamp = data.timestamp
        datas = {data.labels[ind]: data.data[ind] for ind in range(len(data))}
        self.add_data_dict(datas, timestamp)

    def add_data_list(self, data: list, timestamp: float = None):
        """
        Add datas to the history
        Parameters
        ----------
        data: (list) list of floats or np.array(float)
        """
        self.last_data = data_mod.DataRaw('Data0D', data=[np.array([dat]) for dat in data])
        datas = {f'data_{ind:02d}': data[ind] for ind in range(len(data))}
        self.add_data_dict(datas, timestamp)

    def add_data_dict(self, datas: dict, timestamp: float = None):
        """
        Add datas to the history on the form of a dict of key/data pairs (data is a numpy 0D array)
        Parameters
        ----------
        datas: (dict) dictionaary of floats or np.array(float)
        """
        if timestamp is None:
            timestamp = time.time()
        if datas.keys() != self._data.keys():
            if self._sync_x_axis:
                self.clear_data()
            else:
                # Drop channels that disappeared
                for gone in set(self._data.keys()) - set(datas.keys()):
                    self._data.pop(gone)
                # Pad new channels with NaN so they share the current xaxis
                for new in set(datas.keys()) - set(self._data.keys()):
                    self._data[new] = np.full(self._data_length, np.nan)

        self._data_length += 1

        if self._data_length > self._Nsamples:
            self._xaxis += 1
        else:
            self._xaxis = np.linspace(0, self._data_length, self._data_length, endpoint=False)

        for data_key, data in datas.items():
            if not isinstance(data, np.ndarray):
                data = np.array([data])

            if self._data_length == 1:
                self._data[data_key] = data
            else:
                self._data[data_key] = np.concatenate((self._data[data_key], data))
            if self._data_length > self._Nsamples:
                self._data[data_key] = self._data[data_key][1:]

        if self._data_length == 1:
            self._timestamps = np.atleast_1d(timestamp)
        else:
            self._timestamps = np.concatenate((self._timestamps, np.atleast_1d(timestamp)))
        if self._data_length > self._Nsamples:
            self._timestamps = self._timestamps[1:]

    @property
    def data(self):
        return self._data

    @property
    def xaxis(self):
        return self._xaxis

    @property
    def timestamps(self):
        return self._timestamps

    def clear_data(self):
        self._data = dict([])
        self._data_length = 0
        self._xaxis = np.array([])
        self._timestamps = np.array([])


class ViewBox(pg.ViewBox):
    """Custom ViewBox used to enable other properties compared to parent class: pg.ViewBox

    """
    sig_double_clicked = QtCore.Signal(float, float)

    def __init__(self, parent=None, border=None, lockAspect=False, enableMouse=True, invertY=False,
                 enableMenu=True, name=None, invertX=False):
        super().__init__(parent, border, lockAspect, enableMouse, invertY, enableMenu, name, invertX)

    def mouseClickEvent(self, ev):
        if ev.button() == QtCore.Qt.RightButton and self.menuEnabled():
            ev.accept()
            self.raiseContextMenu(ev)
        if ev.double():
            pos = self.mapToView(ev.pos())
            self.sig_double_clicked.emit(pos.x(), pos.y())


def _next_free_col(dock: Dock, row: int = 0) -> int:
    """ Find the first unoccupied column in the given row of the dock's grid layout

    `layout.count()` isn't reliable for this: removing a widget from the middle of the
    grid drops the item count without freeing up its column index, so appending at
    `count()` can land on top of a widget that kept its original position.
    """
    grid_layout = dock.grid_layout
    occupied = set()
    for ind in range(grid_layout.count()):
        item_row, item_col, _, _ = grid_layout.getItemPosition(ind)
        if item_row == row:
            occupied.add(item_col)
    col = 0
    while col in occupied:
        col += 1
    return col


def display_in_dock(show: bool, widget: QtWidgets.QWidget,
                    dock: Dock,
                    orientation=QtCore.Qt.Orientation.Horizontal):
    if widget not in dock.widgets:
        if orientation == QtCore.Qt.Orientation.Horizontal:
            dock.addWidget(widget,
                           row=0,
                           col=_next_free_col(dock, row=0))
        else:
            dock.addWidget(widget)
    widget.setVisible(show)
    dock.setVisible(True)
    dock.setVisible(
        bool(np.any([widget.isVisible() for widget in dock.widgets])))


class DockLayoutMenu:
    """ Right-click menu on a shared Dock's title bar to choose how the panels docked
    into it (settings, controls, ROIs, ...) are arranged, and remember that choice

    Several unrelated panels (e.g. every actuator's settings widget) can land in the
    same Dock via :func:`display_in_dock`; the arrangement is therefore a property of
    the Dock itself, not of any one panel. One instance is installed per Dock (see
    :func:`get_dock_layout_menu`), and changing the layout reflows every widget
    currently docked into it by removing and re-adding them via `display_in_dock`.

    Parameters
    ----------
    dock: Dock
    config_path: tuple[str, ...]
        Config entry holding the choice, e.g. ('pymodaq', 'control_modules', 'settings_dock_layout').
        Either a legacy bare string ('horizontal'/'vertical') or a [current, ...other_choices] list.
    on_change: Callable[[Qt.Orientation], None] or None
        Replaces the default reflow for docks not managed through :func:`display_in_dock`.
    """
    _orientations = {
        'horizontal': QtCore.Qt.Orientation.Horizontal,
        'vertical': QtCore.Qt.Orientation.Vertical,
    }

    def __init__(self, dock: Dock, config_path: Tuple[str, ...],
                on_change: Union[Callable[[QtCore.Qt.Orientation], None], None] = None):
        self.dock = dock
        self.config_path = config_path
        self._on_change = on_change
        raw = config.get(config_path, None)
        if raw is None:
            # key missing from an older config file
            current = 'horizontal'
            config[config_path] = [current] + [n for n in self._orientations if n != current]
            config.save()
        else:
            current = self._current_choice(raw)
        self.orientation = self._orientations.get(current, QtCore.Qt.Orientation.Horizontal)

        dock.label.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        dock.label.customContextMenuRequested.connect(self._show_menu)

    @staticmethod
    def _current_choice(raw: Union[str, List[str]]) -> str:
        """Active value, from either a list of choices or a legacy bare string."""
        return raw[0] if isinstance(raw, list) else raw

    def _show_menu(self, pos):
        menu = QtWidgets.QMenu()
        action_orientations = {}
        for name, orientation in self._orientations.items():
            action = menu.addAction(name.capitalize())
            action.setCheckable(True)
            action.setChecked(orientation == self.orientation)
            action_orientations[action] = orientation

        chosen = menu.exec(self.dock.label.mapToGlobal(pos))
        if chosen is not None:
            self._set_orientation(action_orientations[chosen])

    def _set_orientation(self, orientation):
        if orientation == self.orientation:
            return
        self.orientation = orientation
        chosen = 'horizontal' if orientation == QtCore.Qt.Orientation.Horizontal else 'vertical'
        others = [name for name in self._orientations if name != chosen]
        config[self.config_path] = [chosen] + others
        config.save()
        if self._on_change is not None:
            self._on_change(orientation)
        else:
            self._reflow()

    def _reflow(self):
        widgets = list(self.dock.widgets)
        was_visible = {widget: widget.isVisible() for widget in widgets}
        for widget in widgets:
            self.dock.removeWidget(widget, close=False)
        for widget in widgets:
            display_in_dock(was_visible[widget], widget, self.dock, orientation=self.orientation)


def get_dock_layout_menu(
        dock: Dock, config_path: Tuple[str, ...],
        on_change: Union[Callable[[QtCore.Qt.Orientation], None], None] = None,
) -> DockLayoutMenu:
    """ Get the :class:`DockLayoutMenu` on this dock's title bar, creating it on first use. """
    menu = getattr(dock, '_pymodaq_layout_menu', None)
    if menu is None:
        menu = DockLayoutMenu(dock, config_path, on_change=on_change)
        dock._pymodaq_layout_menu = menu
    return menu


class DetachablePanel:
    """ Show/hide a :class:`WidgetWithLabelTitle` either docked or floating

    Wraps the show/hide logic shared by every dockable, detachable side-panel
    (settings, controls, ROIs, ...): when detached (or there is no dock at all) the
    widget is a floating top-level window; otherwise it lives inside `dock`.

    Also owns the attach/detach state, which starts from `detached` (typically an
    app-wide config default) but can be overridden live for this instance via the
    widget's `sig_attach_detach` signal (see :class:`WidgetWithLabelTitle`) - if the
    panel is visible when the user toggles attach/detach, it is immediately re-shown
    in the new mode.

    Parameters
    ----------
    widget: WidgetWithLabelTitle
        Created with `attachable=True`; `closable` is up to the caller
    dock: Dock or None
        Dock to host the widget when attached; if None the widget can only float
    title: str
        Window title used while floating
    detached: bool
        Initial attach/detach state
    orientation: Qt.Orientation
        Forwarded to :func:`display_in_dock` while attached; ignored if `layout_config_path`
        is given, in which case the dock's own :class:`DockLayoutMenu` decides instead
    layout_config_path: tuple[str, ...] or None
        If given (and `dock` is not None), installs (or reuses) a :class:`DockLayoutMenu`
        on the dock's title bar, letting the user pick and persist how panels sharing this
        dock are arranged
    is_shown: Callable[[], bool]
        Returns whether the panel is currently supposed to be visible; used to decide
        whether an attach/detach toggle should immediately re-render it
    owner: QWidget or None
        If given, `widget` is released from this panel when the owner is destroyed. A floating (or not yet
        shown) widget has no parent: its signal would keep the panel, and the UI, alive

        .. versionadded:: 5.3.9
    """
    def __init__(self, widget: QtWidgets.QWidget, dock: Union[Dock, None], title: str,
                detached: bool, orientation=QtCore.Qt.Orientation.Horizontal,
                layout_config_path: Union[Tuple[str, ...], None] = None,
                is_shown: Callable[[], bool] = lambda: False,
                owner: Union[QtWidgets.QWidget, None] = None):
        self.widget = widget
        if owner is not None:
            owner.destroyed.connect(self._release_widget)
        self.dock = dock
        self.title = title
        self._orientation = orientation
        self._layout_menu = (get_dock_layout_menu(dock, layout_config_path)
                             if dock is not None and layout_config_path is not None else None)
        self.is_shown = is_shown
        self._detached = detached

        self.widget.set_attached(not detached)
        if self.dock is None and self.widget.attach_pb is not None:
            self.widget.attach_pb.setVisible(False)
        self.widget.sig_attach_detach.connect(self._set_detached)

    @property
    def detached(self) -> bool:
        """True if the panel is shown as a floating window, False if it is docked in its dock"""
        return self._detached or self.dock is None

    @property
    def orientation(self):
        return self._layout_menu.orientation if self._layout_menu is not None else self._orientation

    def _set_detached(self, detach: bool):
        self._detached = detach
        if self.is_shown():
            self.show(True)

    def _release_widget(self):
        """Cut what links the widget to the UI: they would keep the panel and the UI alive

        The widget is not deleted here: it is when nothing refers to it any more (deleting it explicitly makes
        PySide6 free its actions twice in some cases).
        """
        try:
            self.widget.sig_attach_detach.disconnect(self._set_detached)
            self.widget.sig_close.disconnect()
        except (TypeError, RuntimeError):  # already disconnected, or deleted with its parent
            pass
        self.widget.__dict__.pop('closeEvent', None)  # an override defined by the UI

    def show(self, show: bool = True):
        if self._detached or self.dock is None:
            if self.dock is not None:
                self.dock.removeWidget(self.widget, close=False)
                self.dock.setVisible(bool(np.any([w.isVisible() for w in self.dock.widgets])))
            self.widget.setWindowTitle(self.title)
            self.widget.setVisible(show)
        else:
            display_in_dock(show, self.widget, self.dock, orientation=self.orientation)

    def close(self):
        """Close the widget outright, whatever its current attach state

        A detached (floating) widget has no parent: merely closing the window that
        hosts this panel leaves it open and visible, which keeps that window - and the
        whole application, if it is the last one open - from quitting. Call this during
        teardown to actually get rid of it.
        """
        if self.dock is not None:
            self.dock.removeWidget(self.widget, close=False)
        self.widget.close()
        self.widget.deleteLater()
