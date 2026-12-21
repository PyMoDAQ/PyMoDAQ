"""Summaries of the data nodes built from their attributes only (nothing is loaded), the explicit names of the nodes
and the Python snippet loading a data of a file."""
import re
from typing import Iterable, List

from pymodaq_data.h5modules.representations.items import DataInfo, NAV_AXES_GROUP

MAX_LABEL = 24  # longest label displayed in a tree: the full one is in the tooltip


def shorten(text: str, max_length: int) -> str:
    """Cut a text to at most max_length characters, ending it with an ellipsis when it has been cut"""
    if max_length and len(text) > max_length:
        return text[:max(max_length - 1, 1)].rstrip() + '…'
    return text


def explicit_node_name(name: str, node, max_label: int = 0) -> str:
    """Name of an h5 node as shown in the standard hierarchy, completed with what the node holds:
    ``Data00`` -> ``Data00 · background [counts]``, ``Axis00`` -> ``Axis00 · Wavelength [nm]`` and a group
    holding data ``CH00`` -> ``CH00 · background``. Other nodes keep their name.

    Parameters
    ----------
    name: the name of the node
    node: a pymodaq_data h5 node (attributes are read, the data are not)
    max_label: if not 0, the labels longer than this number of characters are cut with an ellipsis (the full
        name stays available with ``max_label=0``, e.g. for a tooltip)
    """
    def label_unit(n) -> str:
        attrs = n.attrs
        text = str(attrs['label']) if 'label' in attrs.attrs_name else ''
        unit = str(attrs['units']) if 'units' in attrs.attrs_name else ''
        return text + (f' [{unit}]' if unit and text else '')

    try:
        attrs_name = node.attrs.attrs_name
        if node.attrs['CLASS'] == 'GROUP':
            held = [str(c.attrs['label']) for c in node.children().values()
                    if c.attrs['CLASS'] != 'GROUP' and 'data_type' in c.attrs.attrs_name
                    and c.attrs['data_type'] == 'data' and 'label' in c.attrs.attrs_name]
            return f'{name} · {shorten(", ".join(held), max_label)}' if held else name
        if 'data_type' in attrs_name and node.attrs['data_type'] in ('data', 'axis'):
            text = label_unit(node)
            return f'{name} · {shorten(text, max_label)}' if text else name
    except Exception:  # an explicit name is a convenience, never a reason to fail displaying the tree
        pass
    return name


def main_group(path: str) -> str:
    """The main groups holding a data or axis node: what lies between the root group (RawData...) and the
    data type group (Data0D, Data1D, DataND...), e.g. ``scan_000`` or ``Spectrometer``"""
    parts = [p for p in path.split('/') if p]
    for i, part in enumerate(parts):
        if re.fullmatch(r'Data(\d+D|ND)', part):
            return '/'.join(parts[1:i])
    return '/'.join(parts[1:-2])


def main_group_path(path: str) -> str:
    """h5 path of the group of the module that saved a data or axis node (it holds the settings of the module),
    e.g. ``/RawData/Spectrometer`` for ``/RawData/Spectrometer/Data1D/CH00/Data00``"""
    parts = [p for p in path.split('/') if p]
    for i, part in enumerate(parts):
        if re.fullmatch(r'Data(\d+D|ND)', part):
            return '/' + '/'.join(parts[:i])
    return '/' + '/'.join(parts[:-2])


def _show_groups(infos: List[DataInfo]) -> bool:
    """Tell where data come from only if they do not all come from the same group"""
    return len({main_group(i.path) for i in infos}) > 1


def _axis_summary(attrs: dict, default_label: str):
    """``AxisSummary`` from the attributes of an axis node. The range is unknown (None) for a nonlinear axis,
    that has no offset and scaling: its array is not loaded"""
    from pymodaq_data.summary import AxisSummary
    attrs = {str(k).lower(): v for k, v in attrs.items()}
    size = int(attrs.get('size', 0))
    try:
        offset, scaling = float(attrs['offset']), float(attrs['scaling'])
        start, stop = offset, offset + max(size - 1, 0) * scaling
    except (KeyError, TypeError, ValueError):
        start = stop = None
    return AxisSummary(str(attrs.get('label', default_label)), str(attrs.get('units', '') or ''),
                       int(attrs.get('index', 0)), size, start=start, stop=stop)


def data_summary(info: DataInfo, infos: Iterable[DataInfo] = ()):
    """``DataSummary`` of a data node built from its attributes and those of the axes saved next to it (and of the
    navigation axes saved in the ``NavAxes`` group of an ancestor, as the scan axes of a scan), without loading
    any array (the same summary as the repr of a ``DataWithAxes``)"""
    from pymodaq_data.summary import DataSummary
    infos = [other for other in infos if other.kind == 'axis']
    parent = info.path.rsplit('/', 1)[0]
    axes = [_axis_summary(other.attrs, other.label) for other in infos if other.path.rsplit('/', 1)[0] == parent]
    attrs = {str(k).lower(): v for k, v in info.attrs.items()}
    shape = tuple(int(n) for n in attrs.get('shape', ()))
    nav_indexes = tuple(int(n) for n in attrs.get('nav_indexes', ()))
    ancestor = parent  # the group of the data, then up to the root group (path '', its NavAxes group is '/NavAxes')
    while True:
        nav_axes = [_axis_summary(other.attrs, other.label) for other in infos
                    if other.path.rsplit('/', 1)[0] == f'{ancestor}/{NAV_AXES_GROUP}']
        if nav_axes:  # those shared by the data below: keep the ones that fit this data
            known = {axis.index for axis in axes}
            axes += [axis for axis in nav_axes if axis.index in nav_indexes and axis.index not in known
                     and axis.index < len(shape) and shape[axis.index] == axis.size]
            break
        if not ancestor:
            break
        ancestor = ancestor.rsplit('/', 1)[0]
    axes.sort(key=lambda a: a.index)
    return DataSummary.from_attributes(info.attrs, axes)


def node_summary(node):
    """``DataSummary`` of a data node of an open h5 file (and of the axes saved next to it), from the attributes
    only: nothing is loaded. None if the node is not a data node."""
    if node.attrs['CLASS'] == 'GROUP' or 'data_type' not in node.attrs.attrs_name \
            or str(node.attrs['data_type']) != 'data':
        return None
    def info_of(n, **kwargs):
        return DataInfo(n.path, str(n.attrs['label']) if 'label' in n.attrs.attrs_name else n.name,
                        attrs={name: n.attrs[name] for name in n.attrs.attrs_name}, **kwargs)
    def axis_infos(group):
        return [info_of(n, kind='axis') for n in group.children().values()
                if n.attrs['CLASS'] != 'GROUP' and 'data_type' in n.attrs.attrs_name
                and str(n.attrs['data_type']) == 'axis']
    siblings = axis_infos(node.parent_node)
    ancestor = node.parent_node
    while ancestor is not None:  # the navigation axes (scan axes) are saved in the NavAxes group of an ancestor
        children = ancestor.children() if ancestor.attrs['CLASS'] == 'GROUP' else {}
        if NAV_AXES_GROUP in children:
            siblings += axis_infos(children[NAV_AXES_GROUP])
            break
        ancestor = ancestor.parent_node
    info = info_of(node)
    summary = data_summary(info, siblings)
    # the errors are saved as ErrorBar nodes next to the data (one per data having errors, not linked to a data by
    # an attribute): none means no errors, as many as data means all have some, else the attributes cannot tell
    kinds = [str(n.attrs['data_type']) for n in node.parent_node.children().values()
             if n.attrs['CLASS'] != 'GROUP' and 'data_type' in n.attrs.attrs_name]
    n_errors, n_data = kinds.count('error'), kinds.count('data')
    summary.errors = False if n_errors == 0 else (True if n_errors == n_data else None)
    return summary


def python_snippet(file: str, name: str, origin: str = '', where: str = '') -> str:
    """Python code loading a data of a file by its name and origin, to paste in a script or a notebook. ``where``
    is the h5 path of the group holding the data: the search starts there, so that the right one is loaded if
    several data of the file have the same name and origin."""
    origin_arg = f', {origin!r}' if origin else ''
    where_arg = f', where={where!r}' if where else ''
    return ('from pymodaq_data.h5modules.data_saving import DataLoader\n\n'
            f'with DataLoader({str(file)!r}) as loader:\n'
            f'    dwa = loader.load_dwa_from_name_origin({name!r}{origin_arg}{where_arg})\n')

