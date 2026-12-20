"""Alternative representations (modes) of the content of a PyMoDAQ h5 file.

A *mode* turns the list of data nodes found in one or several h5 files into a tree to display.
Items of that tree that stand for a node carry its h5 path (``RepItem.path``), the others
(a concept, a unit...) have ``path=None`` and are only grouping labels. A viewer therefore only has
to display the tree and, on double-click of an item having a path, show the same node as in the
standard hierarchical view: the data loading and display stay unchanged.

This module has no Qt and no RDF dependency: the grouping is read from the attributes already
saved on each data node (``semantic_iri``, ``quantity_kind``, ``unit_iri``, ``units``, see
``DataWithAxes.add_extra_attribute``).


The package is organised as follows (everything public is importable from here):

* ``items``: :class:`DataInfo` and :class:`RepItem`, the input and the output of a mode
* ``semantics``: the providers of labels and concept hierarchy, and the ontology excerpt embedded in a file
* ``summaries``: summaries built from the attributes of the nodes, explicit node names, Python snippet
* ``modes``: the :class:`RepresentationModeFactory` and the modes (``concept``, ``quantity``, ``module``)
* ``building``: reading files into trees, :func:`build_tree` and :func:`load_by_concept`
"""
from pymodaq_data.h5modules.representations.items import (  # noqa: F401
    DataInfo, RepItem, logger, NAV_AXES_GROUP, SEMANTIC_IRI, QUANTITY_KIND, UNIT_IRI, UNANNOTATED, HIERARCHY_MODE)
from pymodaq_data.h5modules.representations.semantics import (  # noqa: F401
    SemanticsBase, CompositeSemantics, SemanticsFactory, local_name, humanize, semantics_names, get_semantics,
    EMBEDDED_GROUP, EMBEDDED_TEXT, embedded_semantics, _load_entry_points)
from pymodaq_data.h5modules.representations.summaries import (  # noqa: F401
    explicit_node_name, shorten, main_group, main_group_path, data_summary, node_summary, python_snippet)
from pymodaq_data.h5modules.representations.modes import (  # noqa: F401
    RepresentationMode, RepresentationModeFactory, register_mode, mode_names, mode_title, build_mode, has_annotations)
from pymodaq_data.h5modules.representations.modes.concept import ConceptMode, concept_mode  # noqa: F401
from pymodaq_data.h5modules.representations.modes.quantity import QuantityMode, quantity_mode  # noqa: F401
from pymodaq_data.h5modules.representations.modes.module import ModuleMode, module_mode  # noqa: F401
from pymodaq_data.h5modules.representations.building import (  # noqa: F401
    data_infos, hierarchy_tree, build_tree, load_by_concept)
