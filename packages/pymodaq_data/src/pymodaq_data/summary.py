"""Readable summaries of data objects.

One :class:`DataSummary` describes a ``DataWithAxes`` (name, origin, units, channels, axes with their size, range and
units...). It gives the one-line text used by ``repr``, the multi-line text used by ``print`` and an HTML view for
Jupyter. It is built from plain values, so the same summary can be built from the attributes saved in an h5 file
(without loading the data) with :meth:`DataSummary.from_attributes`.

Shape notation: the navigation axes come first, then ``|``, then the signal axes. The bar is only written when there
are navigation axes: ``(pos: 5 | wl: 10, t: 20)`` is 5 positions of a 10 x 20 signal, ``(wl: 10)`` is a spectrum.
"""
from __future__ import annotations

import html
import warnings
from dataclasses import dataclass, field
from typing import Any, Iterable, List, Optional, Sequence, Tuple

import numpy as np

MAX_CHANNELS_SHOWN = 6


def format_number(value: Any) -> str:
    """Short text of a number (4 significant digits), the text of anything else"""
    try:
        return f'{float(value):.4g}'
    except (TypeError, ValueError):
        return str(value)


class _CaseInsensitive(dict):
    """The attributes of the h5 nodes are stored with a mix of cases (``TITLE`` and ``label``)"""
    def __init__(self, attrs):
        super().__init__({str(k).lower(): v for k, v in dict(attrs).items()})

    def get(self, key, default=None):
        return super().get(str(key).lower(), default)


@dataclass
class AxisSummary:
    """What is told of one axis"""
    label: str
    units: str = ''
    index: int = 0
    size: int = 0
    start: Optional[float] = None
    stop: Optional[float] = None
    navigation: bool = False
    order: str = ''  # '' (increasing), 'descending' or 'not sorted' (start and stop are then the min and max)

    @property
    def unsorted(self) -> bool:
        return self.order == 'not sorted'

    def values_text(self) -> str:
        """``0 … 10``, empty if the range is unknown"""
        if self.start is None or self.stop is None:
            return ''
        return f'{format_number(self.start)} … {format_number(self.stop)}'

    @property
    def range_text(self) -> str:
        """``0 … 10 ps``, with ``(descending)`` or ``(not sorted)`` when it is the case, empty if the range is unknown"""
        text = self.values_text()
        if not text:
            return ''
        text = f'{text} {self.units}' if self.units else text
        return f'{text} ({self.order})' if self.order else text

    def short_text(self) -> str:
        """``wl: 10``"""
        return f'{self.label}: {self.size}'


def _yes_no(flag: Optional[bool]) -> str:
    """``yes``, ``no``, or ``unknown`` when the flag is None"""
    return 'unknown' if flag is None else ('yes' if flag else 'no')


@dataclass
class DataSummary:
    """Summary of a DataWithAxes, see the module documentation"""
    class_name: str = 'DataWithAxes'
    name: str = ''
    origin: str = ''
    units: str = ''
    source: str = ''
    dim: str = ''
    spread: bool = False
    labels: List[str] = field(default_factory=list)
    shape: Tuple[int, ...] = ()
    axes: List[AxisSummary] = field(default_factory=list)
    errors: Optional[bool] = False  # None: unknown (an h5 node does not tell, see node_summary)
    averaged: bool = False
    n_averaged: int = 0
    term: str = ''  # label or IRI of the ontology term assigned to the data, if any

    @classmethod
    def from_data(cls, dwa) -> 'DataSummary':
        """Summary of a DataWithAxes object"""
        shape = tuple(int(s) for s in dwa.shape)
        nav_indexes = tuple(dwa.nav_indexes)
        spread = getattr(dwa.distribution, 'name', '') == 'spread'
        axes: List[AxisSummary] = []
        for index in range(len(shape)):
            try:
                with warnings.catch_warnings():  # a dimension without axis is told, not warned about
                    warnings.simplefilter('ignore')
                    found = dwa.get_axis_from_index(index)
            except Exception:
                found = []
            found = [axis for axis in (found or []) if axis is not None] or [None]
            for axis in found:
                axes.append(_axis_summary(axis, index, shape, index in nav_indexes, spread))
        term = getattr(dwa, 'semantic_iri', '')
        return cls(class_name=dwa.__class__.__name__, name=dwa.name, origin=dwa.origin or '', units=dwa.units or '',
                   source=getattr(dwa.source, 'name', str(dwa.source)), dim=getattr(dwa.dim, 'name', str(dwa.dim)),
                   spread=getattr(dwa.distribution, 'name', '') == 'spread',
                   labels=list(dwa.labels), shape=shape, axes=axes,
                   errors=dwa.errors is not None, averaged=bool(dwa.averaged), n_averaged=int(dwa.n_averaged),
                   term=term if isinstance(term, str) else ', '.join(sorted(set(term))))

    @classmethod
    def from_attributes(cls, attrs: dict, axes: Iterable[AxisSummary] = (), class_name: str = '') -> 'DataSummary':
        """Summary from the attributes of a data node of an h5 file (``label``, ``shape``, ``nav_indexes``,
        ``units``, ``origin``...) and, if known, its axes. Nothing is read from the data array."""
        attrs = _CaseInsensitive(attrs)
        shape = tuple(int(s) for s in attrs.get('shape', ()))
        nav_indexes = tuple(int(i) for i in attrs.get('nav_indexes', ()))
        axes = list(axes)
        for axis in axes:
            axis.navigation = axis.index in nav_indexes
        known = {axis.index for axis in axes}
        axes += [AxisSummary(f'axis {index}', '', index, size, navigation=index in nav_indexes)
                 for index, size in enumerate(shape) if index not in known]  # axes not saved: named by their index
        axes.sort(key=lambda axis: axis.index)
        labels = attrs.get('labels', attrs.get('label', ''))
        labels = [str(labels)] if isinstance(labels, str) else [str(lab) for lab in labels]
        term = attrs.get('semantic_iri', '')
        return cls(class_name=class_name or str(attrs.get('CLASS', '') or 'Data'),
                   name=str(attrs.get('title', attrs.get('label', ''))), origin=str(attrs.get('origin', '') or ''),
                   units=str(attrs.get('units', '') or ''), source=str(attrs.get('source', '')),
                   dim=str(attrs.get('data_dimension', attrs.get('dim', ''))), spread=str(attrs.get('distribution', '')) == 'spread',
                   labels=labels, shape=shape, axes=axes, errors=bool(attrs['errors']) if 'errors' in attrs else None,  # unknown without the sibling nodes
                   
                   averaged=bool(attrs.get('averaged', False)), n_averaged=int(attrs.get('n_averaged', 0) or 0),
                   term=term if isinstance(term, str) else ', '.join(str(t) for t in term))

    @property
    def navigation_axes(self) -> List[AxisSummary]:
        return [axis for axis in self.axes if axis.navigation]

    @property
    def signal_axes(self) -> List[AxisSummary]:
        return [axis for axis in self.axes if not axis.navigation]

    @property
    def distribution(self) -> str:
        """``uniform`` (on a grid) or ``spread`` (scattered points), told always as they are read differently"""
        return 'spread' if self.spread else 'uniform'

    @property
    def is_point(self) -> bool:
        """True for the data of a detector giving one value per channel (no signal axis to tell)"""
        if not self.signal_axes:
            return True
        return self.dim == 'Data0D' and all(axis.label.startswith('axis ') for axis in self.signal_axes)

    def shape_text(self) -> str:
        """``(pos: 5 | wl: 10, t: 20)``, the bar only if there are navigation axes"""
        nav = ', '.join(axis.short_text() for axis in self.navigation_axes)
        sig = 'point' if self.is_point else ', '.join(axis.short_text() for axis in self.signal_axes)
        if nav:
            return f'({nav} | {sig})' if sig else f'({nav} |)'
        return f'({sig})'

    def one_line(self) -> str:
        """``<DataRaw 'spectro' [V] (pos: 5 | wl: 10, t: 20)>``"""
        units = f' [{self.units}]' if self.units else ''
        spread = ' spread' if self.spread else ''  # uniform is the default, only the other one is told
        return f"<{self.class_name} '{self.name}'{units} {self.shape_text()}{spread}>"

    def summary_line(self) -> str:
        """``DataND (pos: 5 | wl: 10, t: 20) [V]``: what a tree needs next to the name of a data"""
        units = f' [{self.units}]' if self.units else ''
        spread = ' spread' if self.spread else ''
        return f'{self.dim} {self.shape_text()}{units}{spread}'.strip()

    def _channels_text(self) -> str:
        n = len(self.labels)
        shown = ', '.join(self.labels[:MAX_CHANNELS_SHOWN])
        if n > MAX_CHANNELS_SHOWN:
            shown += f', … ({n} in all)'
        return f'{n} channel{"s" if n != 1 else ""}' + (f': {shown}' if shown else '')

    def _rows(self) -> List[Tuple[str, AxisSummary]]:
        rows = []
        for title, axes in (('navigation', self.navigation_axes),
                            ('signal', [] if self.is_point else self.signal_axes)):
            for ind, axis in enumerate(axes):
                rows.append((title if ind == 0 else '', axis))
        return rows

    def to_text(self) -> str:
        """The multi-line text shown by ``print``"""
        head = f"{self.class_name} '{self.name}'"
        if self.origin:
            head += f'  from {self.origin}'
        if self.units:
            head += f'  [{self.units}]'
        head += '  ' + '  '.join(text for text in (self.source, self.dim, self.distribution) if text)
        lines = [head.rstrip(), '  ' + self._channels_text()]
        rows = self._rows()
        if rows:
            width = max(len(axis.label) for _, axis in rows)
            for title, axis in rows:
                size = f'{axis.size} pts'
                lines.append(f'  {title:<11} {axis.label:<{width}}  {size:>7}   {axis.range_text}'.rstrip())
        if self.term:
            lines.append(f'  term: {self.term}')
        lines.append(f'  errors: {_yes_no(self.errors)}   averaged: '
                     + (f'yes ({self.n_averaged})' if self.averaged else 'no'))
        return '\n'.join(lines)

    def to_html(self) -> str:
        """HTML for Jupyter: a title line and a table of the axes"""
        esc = html.escape
        title = f'<b>{esc(self.class_name)}</b> &lsquo;{esc(self.name)}&rsquo;'
        if self.origin:
            title += f' from {esc(self.origin)}'
        if self.units:
            title += f' [{esc(self.units)}]'
        details = ' &middot; '.join(esc(text) for text in (self.source, self.dim, self.distribution,
                                                          self._channels_text()) if text)
        rows = ''.join(f'<tr><td>{esc(title_)}</td><td>{esc(axis.label)}</td><td align="right">'
                       f'{axis.size}</td><td>{esc(axis.range_text)}</td></tr>' for title_, axis in self._rows())
        table = ('<table cellspacing="0" cellpadding="3"><thead><tr><th align="left"></th><th align="left">axis</th>'
                 '<th align="right">points</th><th align="left">range</th></tr></thead>'
                 f'<tbody>{rows}</tbody></table>') if rows else ''
        extra = []
        if self.term:
            extra.append(f'term: {esc(self.term)}')
        extra.append(f'errors: {_yes_no(self.errors)}')
        extra.append('averaged: ' + (f'yes ({self.n_averaged})' if self.averaged else 'no'))
        return (f'<div>{title}<br><small>{details}</small>{table}<small>{" &middot; ".join(extra)}</small></div>')

    def __str__(self) -> str:
        return self.to_text()

    def _repr_html_(self) -> str:
        return self.to_html()


def _axis_summary(axis, index: int, shape: Sequence[int], navigation: bool, spread: bool = False) -> AxisSummary:
    """Summary of the axis ``axis`` (None if the dimension has no axis) of the dimension ``index``"""
    size = int(shape[index]) if index < len(shape) else 0
    if axis is None:
        return AxisSummary(f'axis {index}', '', index, size, navigation=navigation)
    order = ''
    try:
        if getattr(axis, '_data', None) is None and axis.scaling is not None:  # linear axis, no array stored
            start, stop = float(axis.offset), float(axis.offset + (size - 1) * axis.scaling)
            order = 'descending' if axis.scaling < 0 else ''
        else:
            values = axis.get_data()
            start, stop = float(values[0]), float(values[-1])
            steps = np.diff(values.astype(float))
            if np.all(steps >= 0):
                order = ''
            elif np.all(steps <= 0):
                order = 'descending'
            else:  # first and last values would hide the real range
                start, stop = float(np.nanmin(values)), float(np.nanmax(values))
                order = '' if spread else 'not sorted'  # the points of spread data are not meant to be sorted
    except Exception:
        start = stop = None
    return AxisSummary(axis.label or f'axis {index}', axis.units or '', index, size, start, stop, navigation, order)


def axis_summary(axis) -> AxisSummary:
    """Summary of an axis alone, see :meth:`pymodaq_data.data.Axis.__repr__`"""
    size = int(axis.size) if axis.size is not None else 0
    return _axis_summary(axis, axis.index, [size] * (axis.index + 1), False)


def axis_one_line(axis) -> str:
    """``<Axis 'wl' [nm] (11 pts, 500 … 600 (descending), index 1)>``"""
    summary = axis_summary(axis)
    units = f' [{summary.units}]' if summary.units else ''
    values = summary.values_text()
    if values and summary.order:
        values += f' ({summary.order})'
    details = [f'{summary.size} pts'] + ([values] if values else []) + [f'index {axis.index}']
    if axis.spread_order:
        details.append(f'spread_order {axis.spread_order}')
    return f"<{axis.__class__.__name__} '{summary.label}'{units} ({', '.join(details)})>"


def axis_text(axis) -> str:
    """Multi-line text of an axis: its name, units and index then its size, range and how it is stored"""
    summary = axis_summary(axis)
    head = f"{axis.__class__.__name__} '{summary.label}'"
    if summary.units:
        head += f'  [{summary.units}]'
    head += f'  index {axis.index}'
    if axis.spread_order:
        head += f'  spread_order {axis.spread_order}'
    if getattr(axis, '_data', None) is None and axis.scaling is not None:
        stored = f'linear, step {format_number(axis.scaling)}'
    else:
        stored = 'array'
    return f'{head}\n  {summary.size} pts   {summary.range_text}   {stored}'.rstrip()


def axis_html(axis) -> str:
    """HTML of an axis for Jupyter"""
    esc = html.escape
    summary = axis_summary(axis)
    units = f' [{esc(summary.units)}]' if summary.units else ''
    return (f'<div><b>{esc(axis.__class__.__name__)}</b> &lsquo;{esc(summary.label)}&rsquo;{units} '
            f'&middot; index {axis.index}<br><small>{summary.size} pts &middot; {esc(summary.range_text)}</small></div>')


def group_by_origin(summaries: Iterable[DataSummary]) -> List[Tuple[str, List[DataSummary]]]:
    """The summaries grouped by origin, in order of first appearance"""
    groups: dict = {}
    for summary in summaries:
        groups.setdefault(summary.origin, []).append(summary)
    return list(groups.items())


def dte_text(name: str, summaries: Sequence[DataSummary]) -> str:
    """Text of a DataToExport: its data grouped by origin, one line each"""
    lines = [f"DataToExport '{name}' ({len(summaries)})"]
    for origin, group in group_by_origin(summaries):
        lines.append(f'  {origin or "(no origin)"}')
        width = max(len(summary.name) for summary in group)
        for summary in group:
            lines.append(f'    {summary.name:<{width}}  {summary.summary_line()}')
    return '\n'.join(lines)


def dte_html(name: str, summaries: Sequence[DataSummary]) -> str:
    """HTML of a DataToExport for Jupyter: one table, the data grouped by origin"""
    esc = html.escape
    rows = ''
    for origin, group in group_by_origin(summaries):
        rows += f'<tr><th colspan="3" style="text-align:left">{esc(origin or "(no origin)")}</th></tr>'
        rows += ''.join(f'<tr><td>&nbsp;&nbsp;{esc(s.name)}</td><td>{esc(s.dim)} {esc(s.shape_text())}</td>'
                        f'<td>{esc(s.units)}</td></tr>' for s in group)
    return (f'<div><b>DataToExport</b> &lsquo;{esc(name)}&rsquo; ({len(summaries)})'
            f'<table><tbody>{rows}</tbody></table></div>')
