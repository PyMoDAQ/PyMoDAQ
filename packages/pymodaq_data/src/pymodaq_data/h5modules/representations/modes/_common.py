"""What the modes share: the items standing for a data or an axis node, and the grouping of items."""
from typing import Callable, Dict, List

from pymodaq_data.h5modules.representations.items import DataInfo, RepItem, SEMANTIC_IRI, QUANTITY_KIND, UNIT_IRI, \
    UNANNOTATED
from pymodaq_data.h5modules.representations.semantics import SemanticsBase, local_name
from pymodaq_data.h5modules.representations.summaries import main_group, main_group_path, _show_groups, shorten, \
    MAX_LABEL  # noqa: F401


def leaf(info: DataInfo, multi_file: bool, with_group: bool = False) -> RepItem:
    """The item of a data node"""
    short = shorten(info.label, MAX_LABEL)
    label = short
    group = main_group(info.path) if with_group else ''
    if group:
        label += f' · {group}'
    if multi_file and info.file:
        label += f' [{info.file}]'
    tooltip = info.path if short == info.label else f'{info.label}\n{info.path}'  # full label if cut
    return RepItem(label, info.path, tooltip=tooltip, summary=info.summary, file_path=info.file_path,
                   group_path=main_group_path(info.path))


def unit_of(info: DataInfo) -> str:
    return str(info.attrs.get(UNIT_IRI) or info.attrs.get('units') or '')


def unit_text(info: DataInfo) -> str:
    """Unit as the user knows it (the ``units`` attribute, e.g. nm), else the name of its IRI"""
    unit = unit_of(info)
    return str(info.attrs.get('units') or '') or (local_name(unit) if ':' in unit or '/' in unit else unit)
