"""Data grouped by what they are (``semantic_iri``)."""
from typing import Dict, List

from pymodaq_data.h5modules.representations.items import DataInfo, RepItem, SEMANTIC_IRI, UNANNOTATED
from pymodaq_data.h5modules.representations.modes import RepresentationMode, RepresentationModeFactory
from pymodaq_data.h5modules.representations.modes._common import leaf, _show_groups
from pymodaq_data.h5modules.representations.semantics import SemanticsBase


@RepresentationModeFactory.register('concept', 'By concept')
class ConceptMode(RepresentationMode):
    needs_annotations = True
    """Data grouped by what they are (``semantic_iri``), under their more general concepts if the active
    semantics provider knows them."""

    def build(self, infos: List[DataInfo], semantics: SemanticsBase) -> RepItem:
        infos = [i for i in infos if i.kind == 'data']
        multi = len({i.file for i in infos}) > 1
        with_group = _show_groups(infos)
        root = RepItem('By concept')
        nodes: Dict[str, RepItem] = {}

        def concept_item(iri: str) -> RepItem:
            if iri not in nodes:
                nodes[iri] = RepItem(semantics.label(iri), tooltip=iri)
                parent = semantics.parent(iri)
                (concept_item(parent) if parent and parent != iri else root).children.append(nodes[iri])
            return nodes[iri]

        unannotated = RepItem(UNANNOTATED)
        for info in infos:
            iri = str(info.attrs.get(SEMANTIC_IRI, ''))
            iri = semantics.canonical(iri) if iri else iri
            (concept_item(iri) if iri else unannotated).children.append(leaf(info, multi, with_group))
        self._sort(root)
        if unannotated.children:
            root.children.append(unannotated)
        return root

    def _sort(self, item: RepItem) -> None:
        """Sub-concepts first, then data, each by label"""
        item.children.sort(key=lambda c: (c.path is not None, c.label))
        for child in item.children:
            self._sort(child)


concept_mode = RepresentationModeFactory.builders['concept']  # callable as ``concept_mode(infos, semantics)``
