"""What the modes know about the terms (IRIs) found in the files: the provider classes, their registry and the
ontology excerpt that a file can embed."""
import re
from typing import Callable, Dict, Iterable, List, Optional

from pymodaq_utils.utils import get_entrypoints

from pymodaq_data.h5modules.representations.items import logger

def local_name(iri: str) -> str:
    """Last part of an IRI: ``https://x/spectro#DarkSpectrum`` -> ``DarkSpectrum``;
    ``unit:NUM`` -> ``NUM``."""
    return re.split(r'[#/:]', str(iri).rstrip('/#'))[-1]


def humanize(name: str) -> str:
    """``DarkSpectrum`` -> ``Dark spectrum``."""
    words = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', ' ', name)
    return words[:1].upper() + words[1:].lower() if words else words


class SemanticsBase:
    """What the modes need to know about the terms (IRIs) found in the files. The default one only reads the
    name of the IRI. A richer one (labels, class hierarchy from an ontology) can be registered with
    ``@SemanticsFactory.register('my_name')`` and passed to the modes (``semantics`` argument); PyMoDAQ itself
    needs no RDF library."""

    def knows(self, iri: str) -> bool:
        """True if the provider has its own information on this term (used by :class:`CompositeSemantics`)"""
        return False

    def label(self, iri: str) -> str:
        """Human readable name of a term"""
        return humanize(local_name(iri))

    def parent(self, iri: str) -> Optional[str]:
        """The more general concept of a term, None at the top (or if unknown)"""
        return None

    def canonical(self, iri: str) -> str:
        """The term standing for all the terms declared equivalent to this one (``owl:equivalentClass``), so that
        data annotated with two vocabularies are shown together. The same IRI when there is no equivalent."""
        return iri


class CompositeSemantics(SemanticsBase):
    """Several providers used together (e.g. one ontology per technique): each term is answered by the first
    provider that knows it, otherwise by the default behaviour."""

    def __init__(self, providers: Iterable[SemanticsBase]):
        self.providers = list(providers)

    def _provider_of(self, iri: str) -> Optional[SemanticsBase]:
        return next((p for p in self.providers if p.knows(iri)), None)

    def knows(self, iri: str) -> bool:
        return self._provider_of(iri) is not None

    def label(self, iri: str) -> str:
        provider = self._provider_of(iri)
        return provider.label(iri) if provider else super().label(iri)

    def parent(self, iri: str) -> Optional[str]:
        provider = self._provider_of(iri)
        return provider.parent(iri) if provider else None

    def canonical(self, iri: str) -> str:
        provider = self._provider_of(iri)
        return provider.canonical(iri) if provider else iri


class SemanticsFactory:
    """Registry of the :class:`SemanticsBase` providers, also filled by the ``pymodaq.h5_semantics``
    entry points"""
    providers: Dict[str, type] = {}

    @classmethod
    def register(cls, name: str) -> Callable:
        """Class decorator: ``@SemanticsFactory.register('my_ontology')``"""
        def inner_wrapper(provider: type) -> type:
            if name in cls.providers:
                logger.warning(f'The semantics provider "{name}" is already registered. Replacing it')
            cls.providers[name] = provider
            return provider
        return inner_wrapper

    @classmethod
    def create(cls, name: str, **kwargs) -> SemanticsBase:
        if name not in cls.providers:
            raise ValueError(f'Unknown semantics provider "{name}", registered: {list(cls.providers)}')
        return cls.providers[name](**kwargs)




SemanticsFactory.register('default')(SemanticsBase)
_entry_points_loaded = False


def _load_entry_points():
    """Import the plugins registering modes or semantics providers (once)"""
    global _entry_points_loaded
    if not _entry_points_loaded:
        _entry_points_loaded = True
        for group in ('pymodaq.h5_representations', 'pymodaq.h5_semantics'):
            for entry_point in get_entrypoints(group):
                try:
                    entry_point.load()
                except Exception as e:  # a broken plugin must not break the browser
                    logger.warning(f'Could not load {entry_point.name} from {group}: {e}')


def semantics_names() -> List[str]:
    """Names of the registered semantics providers that can be created without argument, for a selector
    (not 'default', the behaviour without ontology, nor 'rdf' that needs sources)"""
    _load_entry_points()
    return [name for name in SemanticsFactory.providers if name not in ('default', 'rdf')]


def get_semantics(name: str = 'default', **kwargs) -> SemanticsBase:
    """Instance of a registered semantics provider (also loads those declared by entry points).

    ``kwargs`` go to the provider, e.g. ``get_semantics('rdf', sources='my_ontology.ttl')``
    """
    _load_entry_points()
    if name == 'rdf' and name not in SemanticsFactory.providers:
        try:
            from pymodaq_data.h5modules import semantics_rdf  # noqa: F401  (registers the provider)
        except ImportError as e:
            raise ImportError('The "rdf" semantics provider needs rdflib: pip install rdflib') from e
    return SemanticsFactory.create(name, **kwargs)


EMBEDDED_GROUP = 'Ontology'  # group of the root holding the excerpt of the ontology used when saving
EMBEDDED_TEXT = 'excerpt'  # string array of the group: the RDF text (no size limit, unlike an attribute)


def _as_text(item) -> str:
    """A stored string, whichever way the backend gives it (text or the UTF-8 bytes of a string array)"""
    return item if isinstance(item, str) else bytes(item).decode('utf-8')


def embedded_semantics(root, on_error: Optional[Callable[[Exception], None]] = None) -> Optional[SemanticsBase]:
    """The provider built from the excerpt of ontology saved in the file (group ``Ontology`` of the root holding the
    string array ``excerpt``, the RDF text, and optionally the attributes ``format``, ``iri`` and ``version``), None
    if the file has none or if it cannot be read (damaged text...). The file then explains itself, whatever happens
    to the original ontology. ``on_error`` is called with the exception when an excerpt exists but cannot be read."""
    try:
        group = root.children().get(EMBEDDED_GROUP)
        if group is None:
            return None
        text_node = group.children().get(EMBEDDED_TEXT)
        if text_node is None:
            return None
        attrs = {name: str(group.attrs[name]) for name in group.attrs.attrs_name}
        return get_semantics('rdf', text=''.join(_as_text(item) for item in text_node.read()), format=attrs.get('format', 'turtle'))
    except Exception as e:  # the embedded ontology is a help, never an obstacle
        logger.warning(f'Could not read the ontology embedded in the file: {e}')
        if on_error is not None:
            on_error(e)
        return None
