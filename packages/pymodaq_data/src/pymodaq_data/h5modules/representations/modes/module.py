"""Data grouped by the module that produced them."""
from typing import Dict, List

from pymodaq_data.h5modules.representations.items import DataInfo, RepItem
from pymodaq_data.h5modules.representations.modes import RepresentationMode, RepresentationModeFactory
from pymodaq_data.h5modules.representations.modes._common import leaf, _show_groups, shorten, MAX_LABEL
from pymodaq_data.h5modules.representations.semantics import SemanticsBase

UNKNOWN_ORIGIN = 'Unknown origin'


@RepresentationModeFactory.register('module', 'By module')
class ModuleMode(RepresentationMode):
    """Data grouped by the module that produced them (``origin``: a detector, a viewer...), then by data name.

    A module item stands for the group of the module (its ``path``), where its settings are saved, so that a viewer
    shows them: the modules that saved no data (actuators) are listed too. Every item tells that group in
    ``RepItem.group_path``.
    """

    def build(self, infos: List[DataInfo], semantics: SemanticsBase) -> RepItem:
        groups = [i for i in infos if i.kind == 'module']
        infos = [i for i in infos if i.kind == 'data']
        multi = len({i.file for i in infos}) > 1
        with_group = _show_groups(infos)
        root = RepItem('By module')
        modules: Dict[str, RepItem] = {}
        for group in groups:  # the modules that saved their settings, even if they saved no data (an actuator)
            module = modules.setdefault(group.label, RepItem(group.label, tooltip=group.label))
            if not module.path:
                module.path = module.group_path = group.path
        for info in infos:
            attrs = {str(k).lower(): v for k, v in info.attrs.items()}
            origin = str(attrs.get('origin', '') or '')
            name = str(attrs.get('title', '') or info.label)
            module = modules.setdefault(origin, RepItem(origin or UNKNOWN_ORIGIN, tooltip=origin))
            data = next((c for c in module.children if c.label == name), None)
            if data is None:
                data = RepItem(name)
                module.children.append(data)
            data.children.append(leaf(info, multi, with_group))
        for module in modules.values():
            for data in module.children:
                self._summarize(data)
            module.children.sort(key=lambda c: c.label)
            if module.children and not module.path:
                module.path = module.group_path = module.children[0].group_path
        root.children = sorted(modules.values(), key=lambda m: (m.label == UNKNOWN_ORIGIN, m.label))
        return root

    @staticmethod
    def _summarize(data: RepItem) -> None:
        """A data of one channel is the leaf itself, else it holds its channels and counts them"""
        first = data.children[0]
        data.group_path = first.group_path
        full, data.label = data.label, shorten(data.label, MAX_LABEL)
        if len(data.children) == 1:
            data.path, data.tooltip, data.summary, data.file_path = first.path, first.tooltip, first.summary, \
                first.file_path
            data.children = []
            if data.label != full:
                data.tooltip = f'{full}\n{data.tooltip}'
        else:
            data.tooltip = full
            recordings = {(c.file_path, (c.path or '').rsplit('/', 1)[0]) for c in data.children}
            data.summary = f'{len(data.children)} channels'
            if len(recordings) > 1:  # the same data recorded several times
                data.summary += f' in {len(recordings)} recordings'


module_mode = RepresentationModeFactory.builders['module']
