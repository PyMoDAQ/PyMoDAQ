"""The two data classes shared by the whole package: what a mode is given (:class:`DataInfo`) and what it returns
(:class:`RepItem`), with the names of the attributes the modes read."""
import html
from contextlib import ExitStack
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional

from pymodaq_utils.logger import set_logger, get_module_name

NAV_AXES_GROUP = 'NavAxes'  # name of the group holding the navigation axes (see data_saving.SPECIAL_GROUP_NAMES)

logger = set_logger(get_module_name(__file__))

SEMANTIC_IRI = 'semantic_iri'
QUANTITY_KIND = 'quantity_kind'
UNIT_IRI = 'unit_iri'
UNANNOTATED = 'Not annotated'
HIERARCHY_MODE = 'hdf5'  # the standard hierarchy of the file, built by hierarchy_tree, not a registered mode


@dataclass
class DataInfo:
    """What a mode needs to know about one data or axis node of a file."""
    path: str                     # h5 path of the node (what the viewer loads)
    label: str                    # name of the data or of the axis
    file: str = ''                # file name, to tell apart nodes of several open files
    file_path: str = ''           # full path of the file, to load the node from a script
    summary: str = ''             # what the data holds (shape, axes, units), from its attributes only
    attrs: Dict[str, object] = field(default_factory=dict)  # all h5 attributes of the node
    kind: str = 'data'            # 'data', 'axis', or 'module' (a group holding the settings of a module)
    owner: str = ''               # axis only: label of the data stored next to it
    role: str = ''                # axis only: 'signal' or 'navigation' (a scan axis), '' if unknown


@dataclass
class RepItem:
    """A node of the displayed tree."""
    label: str
    path: Optional[str] = None    # h5 path if the item stands for a node (data or group), else None
    tooltip: str = ''
    children: List['RepItem'] = field(default_factory=list)
    summary: str = ''             # what the node holds, e.g. ``Data2D (pos: 5 | wl: 10) [V]``, built without loading it
    file_path: str = ''           # full path of the file the node belongs to
    group_path: str = ''          # h5 path of the group of the module that saved the data: it holds the settings

    def load(self):
        """Load the data of this item from its file: a ``DataWithAxes`` for a data item, a ``DataToExport`` with
        all the data below for a grouping item (a concept, a module...)."""
        from pymodaq_data.h5modules.data_saving import DataLoader
        from pymodaq_data import DataToExport
        leaves, seen = [], set()
        for item in self.walk():  # the channels of one data are loaded together: load their group once
            key = (item.file_path, (item.path or '').rsplit('/', 1)[0])
            if item.path and item.file_path and key not in seen:
                seen.add(key)
                leaves.append(item)
        if not leaves:
            raise ValueError(f'Nothing to load below "{self.label}"')
        loaded = []
        with ExitStack() as stack:
            loaders: Dict[str, DataLoader] = {}
            for leaf in leaves:
                if leaf.file_path not in loaders:
                    loaders[leaf.file_path] = stack.enter_context(DataLoader(leaf.file_path))
                loaded.append(loaders[leaf.file_path].load_data(leaf.path, load_all=True))
        if self.path and len(loaded) == 1 and not self.children:
            return loaded[0]
        origins = [dwa.origin for dwa in loaded]
        dte = DataToExport(self.label, data=loaded)
        for dwa, origin in zip(loaded, origins):  # DataToExport gives its name to data without origin
            dwa.origin = origin
        return dte

    def walk(self) -> Iterator['RepItem']:
        yield self
        for child in self.children:
            yield from child.walk()

    def find(self, label: str) -> Optional['RepItem']:
        return next((c for c in self.children if c.label == label), None)

    def to_text(self, indent: int = 0, summaries: bool = False) -> str:
        lines = ['  ' * indent + self.label + (f'  {self.summary}' if summaries and self.summary else '') +
                 (f'  -> {self.path}' if self.path else '')]
        lines += [c.to_text(indent + 1, summaries) for c in self.children]
        return '\n'.join(lines)

    def to_html(self) -> str:
        """Collapsible HTML tree (``<details>``), data items show their h5 path"""
        label = html.escape(self.label)
        if not self.children:
            path = f' <code>{html.escape(self.path)}</code>' if self.path else ''
            summary = f' <i>{html.escape(self.summary)}</i>' if self.summary else ''
            return f'<div style="margin-left:1.2em">{label}{summary}{path}</div>'
        inner = ''.join(c.to_html() for c in self.children)
        return (f'<details open style="margin-left:1.2em"><summary><b>{label}</b></summary>'
                f'{inner}</details>')

    def __str__(self) -> str:
        return self.to_text()

    def _repr_html_(self) -> str:  # displayed by Jupyter when the item is the last expression of a cell
        return self.to_html()
