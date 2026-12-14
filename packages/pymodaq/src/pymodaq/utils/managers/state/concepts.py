"""The concept of a state: what the state is about, as a term of an ontology or as a free text

A state can be labelled with one concept. The concepts a user can pick come from providers, registered by
the packages knowing a vocabulary (the ontology manager for instance), plus the free texts already used by the
states of the experiment.
"""
from dataclasses import dataclass
from typing import Callable, Optional

from pymodaq_utils.enums import StrEnum
from pymodaq_utils.logger import set_logger, get_module_name

logger = set_logger(get_module_name(__file__))


class ConceptKind(StrEnum):
    CONCEPT = 'concept'  # a term of a vocabulary, identified by its IRI
    TEXT = 'text'  # a free text


@dataclass(frozen=True)
class StateConcept:
    """ The concept of a state

    Parameters
    ----------
    kind: ConceptKind
        A term of a vocabulary or a free text
    value: str
        The IRI of a term, or the short label of a free text (the one shown in the lists)
    label: str
        The name of a term to display. For a free text it holds the longer description, shown in a tooltip
    """
    kind: ConceptKind
    value: str
    label: str = ''

    @classmethod
    def text(cls, label: str, description: str = '') -> 'StateConcept':
        """ A free text: a short label to show in the lists and, optionally, a longer description for a tooltip"""
        return cls(ConceptKind.TEXT, label, description)

    @classmethod
    def term(cls, iri: str, label: str = '') -> 'StateConcept':
        return cls(ConceptKind.CONCEPT, iri, label)

    @property
    def display(self) -> str:
        """ What the user reads"""
        return self.label if self.kind == ConceptKind.CONCEPT and self.label else self.value

    @property
    def tooltip(self) -> str:
        """ What to tell about the concept when the mouse hovers it: the IRI of a term, the description of a text"""
        if self.kind == ConceptKind.CONCEPT:
            return f'{self.display}\n{self.value}' if self.label else self.value
        return self.label or self.value

    def to_list(self) -> list[str]:
        """ How the concept is saved in the state file: kind, value and label"""
        return [str(self.kind), self.value, self.label]

    @classmethod
    def from_list(cls, data: list) -> Optional['StateConcept']:
        """ The concept saved in a state file, None if the data cannot be one"""
        try:
            kind, value, *label = data
            return cls(ConceptKind(kind), str(value), str(label[0]) if label else '')
        except (ValueError, TypeError):
            return None


ConceptProvider = Callable[[], list[StateConcept]]


class ConceptProviders:
    """ The sources of the concepts a state can be labelled with

    A package knowing a vocabulary registers a function returning its concepts, called each time the list of concepts
    is rebuilt (so it can follow the vocabulary loaded at that time).
    """

    def __init__(self):
        self._providers: dict[str, ConceptProvider] = {}

    def register(self, name: str, provider: ConceptProvider) -> None:
        """ Register (or replace) the provider with this name"""
        self._providers[name] = provider

    def unregister(self, name: str) -> None:
        self._providers.pop(name, None)

    @property
    def names(self) -> list[str]:
        return list(self._providers)

    def concepts(self) -> list[StateConcept]:
        """ The concepts of all the providers, without doubles. A failing provider is reported, and ignored"""
        found: dict[tuple[str, str], StateConcept] = {}
        for name, provider in self._providers.items():
            try:
                for concept in provider():
                    found.setdefault((str(concept.kind), concept.value), concept)
            except Exception:
                logger.exception(f'The concepts of {name} cannot be listed')
        return list(found.values())


concept_providers = ConceptProviders()
