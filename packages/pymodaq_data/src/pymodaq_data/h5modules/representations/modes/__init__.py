"""The representation modes: how the data nodes of a file are arranged in a tree.

A mode is a :class:`RepresentationMode`: a class with a ``name``, a ``title`` and a ``build(infos, semantics)``
method returning the tree. Modes are created by name by the :class:`RepresentationModeFactory`, where they register
with a decorator, the same way as the semantics providers::

    @RepresentationModeFactory.register('flat', 'All data')
    class FlatMode(RepresentationMode):
        def build(self, infos, semantics):
            return RepItem('All', children=[RepItem(i.label, i.path) for i in infos if i.kind == 'data'])

A plain function ``builder(infos, semantics) -> RepItem`` can be registered too, with :func:`register_mode`.
Modes from other packages are loaded from the ``pymodaq.h5_representations`` entry points.
"""
from abc import ABC, abstractmethod
from typing import Callable, Dict, List, Optional, Union

from pymodaq_data.h5modules.representations.items import DataInfo, RepItem, logger, SEMANTIC_IRI, QUANTITY_KIND, \
    UNIT_IRI
from pymodaq_data.h5modules.representations.semantics import SemanticsBase, _load_entry_points


class RepresentationMode(ABC):
    """A way to arrange the data nodes of one or several files in a tree"""
    name: str = ''
    title: str = ''
    needs_annotations: bool = False  # True for a mode organising the data by their ontology annotations

    @abstractmethod
    def build(self, infos: List[DataInfo], semantics: SemanticsBase) -> RepItem:
        """The tree. ``infos`` holds the data nodes (``kind == 'data'``) and the axis nodes (``kind == 'axis'``): a
        mode only interested in the data filters on ``kind``."""

    def __call__(self, infos: List[DataInfo], semantics: SemanticsBase) -> RepItem:
        return self.build(infos, semantics)


class _FunctionMode(RepresentationMode):
    """A function registered as a mode"""
    def __init__(self, name: str, title: str, builder: Callable[[List[DataInfo], SemanticsBase], RepItem]):
        self.name, self.title, self._builder = name, title, builder

    def build(self, infos, semantics):
        return self._builder(infos, semantics)


class RepresentationModeFactory:
    """Registry of the representation modes (instances of :class:`RepresentationMode`, by name)"""
    builders: Dict[str, RepresentationMode] = {}
    titles: Dict[str, str] = {}

    @classmethod
    def register(cls, name: str, title: str = '') -> Callable:
        """Decorator of a :class:`RepresentationMode` subclass (or of a function, or of a mode instance)

        Registering an already used name replaces the mode, with a warning.
        """
        def inner_wrapper(mode: Union[type, RepresentationMode, Callable]):
            if isinstance(mode, type) and issubclass(mode, RepresentationMode):
                instance = mode()
            elif isinstance(mode, RepresentationMode):
                instance = mode
            else:
                instance = _FunctionMode(name, title or name, mode)
            instance.name, instance.title = name, title or instance.title or name
            if name in cls.builders:
                logger.warning(f'The representation mode "{name}" is already registered. Replacing it')
            cls.builders[name] = instance
            cls.titles[name] = instance.title
            return mode
        return inner_wrapper

    @classmethod
    def names(cls, infos: Optional[List[DataInfo]] = None) -> List[str]:
        """Names of the registered modes (also loads those declared by entry points).

        If ``infos`` is given, the modes that organise the data by their annotations are left out when no data
        node is annotated (they would show everything as unannotated)"""
        _load_entry_points()
        if infos is None or has_annotations(infos):
            return list(cls.builders)
        return [name for name, mode in cls.builders.items() if not getattr(mode, 'needs_annotations', False)]

    @classmethod
    def title(cls, name: str) -> str:
        return cls.titles.get(name, name)

    @classmethod
    def create(cls, name: str) -> RepresentationMode:
        _load_entry_points()
        if name not in cls.builders:
            raise ValueError(f'Unknown representation mode "{name}", registered: {cls.names()}')
        return cls.builders[name]


def register_mode(name: str, title: str = ''):
    """Decorator registering a function ``builder(infos, semantics) -> RepItem`` as a mode, see
    :meth:`RepresentationModeFactory.register`.

    Examples
    --------
    ::

        @register_mode('flat', 'All data')
        def flat(infos, semantics):
            return RepItem('All', children=[RepItem(i.label, i.path) for i in infos if i.kind == 'data'])
    """
    return RepresentationModeFactory.register(name, title)


def has_annotations(infos: List[DataInfo]) -> bool:
    """Whether at least one data or axis node carries an ontology annotation (concept, quantity kind or unit)"""
    return any(info.attrs.get(key) for info in infos for key in (SEMANTIC_IRI, QUANTITY_KIND, UNIT_IRI))


def mode_names(infos: Optional[List[DataInfo]] = None) -> List[str]:
    """Names of the registered modes (also loads those declared by entry points), without the modes needing
    annotations if ``infos`` is given and none of them is annotated"""
    return RepresentationModeFactory.names(infos)


def mode_title(name: str) -> str:
    return RepresentationModeFactory.title(name)


def build_mode(name: str, infos: List[DataInfo], semantics: Optional[SemanticsBase] = None) -> RepItem:
    """The tree of the data nodes ``infos`` in the mode ``name``"""
    return RepresentationModeFactory.create(name).build(infos, semantics or SemanticsBase())


# the modes of PyMoDAQ register when imported
from pymodaq_data.h5modules.representations.modes import concept, module, quantity  # noqa: E402,F401
