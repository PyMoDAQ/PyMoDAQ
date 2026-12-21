"""Reading a file into trees: the data nodes found in it, the standard hierarchy, and the loading of data by concept."""
from pathlib import Path
from typing import List, Optional

from pymodaq_data.h5modules.representations.items import DataInfo, RepItem, HIERARCHY_MODE
from pymodaq_data.h5modules.representations.modes import build_mode
from pymodaq_data.h5modules.representations.semantics import SemanticsBase
from pymodaq_data.h5modules.representations.summaries import data_summary, explicit_node_name, MAX_LABEL


def data_infos(root, file: str = '') -> List[DataInfo]:
    """All data nodes (``data_type == 'data'``) and axis nodes (``'axis'``, ``kind='axis'``) below
    ``root``, a pymodaq_data h5 group (e.g. ``H5BrowserUtil.root()``), and the groups of the modules that saved
    their settings (``kind='module'``: a detector, an actuator, a scan...; their title is their label)."""
    infos: List[DataInfo] = []

    def data_type(node) -> str:
        if node.attrs['CLASS'] != 'GROUP' and 'data_type' in node.attrs.attrs_name:
            return str(node.attrs['data_type'])
        return ''

    def info_of(node, **kwargs) -> DataInfo:
        attrs = {name: node.attrs[name] for name in node.attrs.attrs_name}
        return DataInfo(node.path, str(attrs.get('label', node.name)), file, attrs=attrs, **kwargs)

    def saves_settings(node) -> bool:
        return any('settings' in name and node.attrs[name] not in ('', b'', None) for name in node.attrs.attrs_name)

    def visit(node):
        if node.attrs['CLASS'] == 'GROUP':
            if node is not root and saves_settings(node):  # a module (a detector, an actuator...) saved its settings
                attrs = {name: node.attrs[name] for name in node.attrs.attrs_name}
                infos.append(DataInfo(node.path, str({k.lower(): v for k, v in attrs.items()}.get('title') or node.name), file,
                                      attrs=attrs,
                                      kind='module'))
            children = list(node.children().values())
            owner = next((c for c in children if data_type(c) == 'data'), None)
            for child in children:
                kind = data_type(child)
                if kind == 'data':
                    infos.append(info_of(child))
                elif kind == 'axis':
                    infos.append(info_of(child, kind='axis', **_axis_context(child, owner)))
                else:
                    visit(child)

    visit(root)
    for info in infos:
        if info.kind == 'data':
            try:
                info.summary = data_summary(info, infos).summary_line()
            except Exception:  # an odd file must not prevent the tree from being displayed
                pass
    return infos


def hierarchy_tree(root, file: str = '') -> RepItem:
    """The standard hierarchy of the file (every node, groups included) with the explicit names of the
    h5browser (see :func:`explicit_node_name`); each item keeps the h5 path of its node."""
    def visit(node, name: str) -> RepItem:
        full = explicit_node_name(name, node)
        short = explicit_node_name(name, node, MAX_LABEL)
        item = RepItem(short, node.path, tooltip=f'{full}\n{node.path}' if full != short else node.path)
        if node.attrs['CLASS'] == 'GROUP':
            item.children = [visit(child, child_name) for child_name, child in node.children().items()]
        return item

    top = RepItem(file or 'file', root.path)
    top.children = [visit(child, name) for name, child in root.children().items()]
    return top


def _axis_context(axis, owner) -> dict:
    """Label of the data stored next to an axis and whether it is a signal or a navigation axis"""
    if owner is None:
        return {}
    context = {'owner': str(owner.attrs['label']) if 'label' in owner.attrs.attrs_name else owner.name}
    try:
        if 'nav_indexes' in owner.attrs.attrs_name and 'index' in axis.attrs.attrs_name:
            nav = [int(i) for i in owner.attrs['nav_indexes']]
            context['role'] = 'navigation' if int(axis.attrs['index']) in nav else 'signal'
    except Exception:
        pass
    return context


def build_tree(files, mode: str = 'concept', semantics: SemanticsBase = None) -> RepItem:
    """Tree of one or several PyMoDAQ h5 files in the given mode (see ``mode_names()``), for scripts and
    notebooks. In a notebook, ending a cell with the returned item displays it as a collapsible tree.

    Parameters
    ----------
    files: str, Path or an iterable of them
    mode: name of a registered mode, or 'hdf5' for the standard hierarchy of the h5browser (every node,
        one subtree per file if there are several)
    semantics: provider of labels and concept hierarchy, the default one if None
    """
    from pathlib import Path
    from pymodaq_data.h5modules.browsing import H5BrowserUtil
    if isinstance(files, (str, Path)):
        files = [files]
    infos: List[DataInfo] = []
    hierarchies: List[RepItem] = []
    for file in files:
        h5 = H5BrowserUtil(backend='h5py')
        h5.init_file(file_name=Path(file), new_file=False, mode='r')
        try:
            if mode == HIERARCHY_MODE:
                hierarchies.append(hierarchy_tree(h5.root(), Path(file).stem))
            else:
                new = data_infos(h5.root(), Path(file).stem)
                for info in new:
                    info.file_path = str(file)
                infos += new
        finally:
            h5.close_file()
    if mode == HIERARCHY_MODE:
        if len(hierarchies) == 1:
            return hierarchies[0]
        return RepItem('Files', children=hierarchies)
    return build_mode(mode, infos, semantics)


def load_by_concept(file, concept: str, semantics: SemanticsBase = None):
    """Load from a file all the data annotated with a concept (or one of its narrower concepts), e.g.
    ``load_by_concept('scan_000.h5', 'Spectrum')``. Returns a ``DataToExport``. The concept is given by its label or,
    if several concepts have the same label (a ValueError tells), by its IRI."""
    tree = build_tree(file, 'concept', semantics)
    wanted = concept.lower()
    concepts = [i for i in tree.walk() if not i.path and i is not tree]
    matches = [i for i in concepts if i.tooltip == concept]  # the IRI of a concept identifies it
    if not matches:
        matches = [i for i in concepts if i.label.lower() == wanted]
    if len(matches) > 1:  # distinct concepts can have the same label: do not pick one for the caller
        raise ValueError(f'"{concept}" is the label of several concepts in {file}: '
                         f'{sorted(i.tooltip or i.label for i in matches)}, give the IRI of the one wanted')
    if not matches:
        known = sorted({i.label for i in concepts})
        raise ValueError(f'No data annotated with "{concept}" in {file}, found: {known}')
    item = matches[0]
    loaded = item.load()
    return loaded
