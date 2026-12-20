"""Data grouped by quantity kind then unit, the axes in a separate branch grouped the same way."""
from typing import Callable, Dict, List

from pymodaq_data.h5modules.representations.items import DataInfo, RepItem, QUANTITY_KIND, UNANNOTATED
from pymodaq_data.h5modules.representations.modes import RepresentationMode, RepresentationModeFactory
from pymodaq_data.h5modules.representations.modes._common import leaf, unit_of, unit_text, main_group, _show_groups, shorten, MAX_LABEL
from pymodaq_data.h5modules.representations.semantics import SemanticsBase


def _axis_leaf(info: DataInfo, multi_file: bool, with_group: bool = False) -> RepItem:
    name = info.path.rsplit('/', 1)[-1]
    unit = unit_text(info)
    label = f'{name} · {shorten(info.label, MAX_LABEL)}' + (f' [{unit}]' if unit else '')
    details = [f'of {info.owner}' if info.owner else '', f'{info.role} axis' if info.role else '']
    label += ''.join(f' · {d}' for d in details if d)
    if with_group and main_group(info.path):
        label += f' · {main_group(info.path)}'
    if multi_file and info.file:
        label += f' [{info.file}]'
    tooltip = info.path if label.startswith(f'{name} · {info.label}') else f'{info.label}\n{info.path}'
    return RepItem(label, info.path, tooltip=tooltip)


def _by_quantity_and_unit(infos: List[DataInfo], semantics: SemanticsBase, make_leaf: Callable) -> List[RepItem]:
    by_qk: Dict[str, List[DataInfo]] = {}
    for info in infos:
        qk = str(info.attrs.get(QUANTITY_KIND, ''))
        by_qk.setdefault(semantics.canonical(qk) if qk else qk, []).append(info)
    items = []
    for qk in sorted(by_qk, key=lambda k: (k == '', semantics.label(k))):
        item = RepItem(semantics.label(qk) if qk else UNANNOTATED, tooltip=qk)
        by_unit: Dict[str, RepItem] = {}
        for info in by_qk[qk]:
            unit = unit_of(info)
            if unit not in by_unit:
                by_unit[unit] = RepItem(unit_text(info) if unit else UNANNOTATED, tooltip=unit)
            by_unit[unit].children.append(make_leaf(info))
        item.children = sorted(by_unit.values(), key=lambda g: (g.label == UNANNOTATED, g.label))
        items.append(item)
    return items


@RepresentationModeFactory.register('quantity', 'By quantity and unit')
class QuantityMode(RepresentationMode):
    needs_annotations = True
    """Data grouped by quantity kind, then by unit; the axes are in a separate 'Axes' branch grouped the
    same way, each telling which data it belongs to and whether it is a signal or a navigation axis."""

    def build(self, infos: List[DataInfo], semantics: SemanticsBase) -> RepItem:
        infos = [i for i in infos if i.kind != 'module']
        multi = len({i.file for i in infos}) > 1
        with_group = _show_groups(infos)
        root = RepItem('By quantity and unit')
        root.children = _by_quantity_and_unit([i for i in infos if i.kind == 'data'], semantics,
                                              lambda i: leaf(i, multi, with_group))
        axes = [i for i in infos if i.kind == 'axis']
        if axes:
            axes_item = RepItem('Axes')
            axes_item.children = _by_quantity_and_unit(axes, semantics, lambda i: _axis_leaf(i, multi, with_group))
            root.children.append(axes_item)
        return root


quantity_mode = RepresentationModeFactory.builders['quantity']
