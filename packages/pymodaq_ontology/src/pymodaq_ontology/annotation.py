"""Write the assigned terms in the data to be saved, as the ``semantic_iri`` extra attribute of the arrays"""
from typing import Callable, Iterable, Optional

from pymodaq_utils.logger import set_logger, get_module_name

from pymodaq_data.h5modules.data_saving import DataBundle

from pymodaq_ontology.assignment import Assignment, assignment_text
from pymodaq_ontology.channels import Channel
from pymodaq_ontology.terms import ACTUATOR, DETECTOR

logger = set_logger(get_module_name(__file__))

ATTRIBUTE = 'semantic_iri'
EMBEDDED_TEXT = 'excerpt'  # string array holding the excerpt of the ontology
EMBEDDED_ASSIGNMENT = 'assignment'  # string array holding the assignment (TOML)
EMBEDDED_GROUP = 'Ontology'  # read by pymodaq_data.h5modules.representations.embedded_semantics


def annotate_bundle(bundle: DataBundle, assignment: Assignment,
                    specific: Optional[Callable[[str], str]] = None) -> DataBundle:
    """Add ``semantic_iri`` to each data of the bundle having at least one assigned channel

    The value is one IRI if the same term is assigned to all the arrays of the data, otherwise a list with one IRI
    per array (empty text for an array without term). Only the first bundle of an acquisition is annotated, the
    attributes being written when the arrays are created.

    ``specific`` gives, for the term assigned to a channel, the term to write instead: the kind of measurement the
    extension is taking (a *Dark spectrum* for a channel assigned *Spectrum*). Without it the assigned term is written.
    """
    if bundle.save_index:
        return bundle
    for dwa in bundle.dte.data:
        labels = list(dwa.labels) if getattr(dwa, 'labels', None) else []
        keys = [Channel(module=dwa.origin, kind=DETECTOR, data_name=dwa.name,
                        label=labels[index] if index < len(labels) else f'CH{index:02d}').key
                for index in range(len(dwa.data))]
        iris = [assignment.get(key) or '' for key in keys]
        if not any(iris) and len(iris) == 1:  # an actuator is one channel named after its module
            iris = [assignment.get(Channel(module=dwa.origin, kind=ACTUATOR).key) or '']
        if specific is not None:
            iris = [specific(iri) if iri else '' for iri in iris]
        if any(iris):
            dwa.add_extra_attribute(**{ATTRIBUTE: iris[0] if len(set(iris)) == 1 else iris})
    return bundle


def make_annotator(get_assignment: Callable[[], Assignment],
                   get_specific: Optional[Callable[[], Optional[Callable[[str], str]]]] = None
                   ) -> Callable[[DataBundle], Optional[DataBundle]]:
    """The annotator: a function to give to ``add_data_preparer``, reading the assignment (and the ``specific``
    function of :func:`annotate_bundle`, if given) when called (they can change)"""
    def annotator(bundle: DataBundle) -> DataBundle:
        return annotate_bundle(bundle, get_assignment(), get_specific() if get_specific is not None else None)
    return annotator


def save_ontology_in_file(h5saver, source, assignment: Assignment, extra_iris: Iterable[str] = ()) -> bool:
    """Save in the file what is needed to understand the terms of the data without the manager: group ``Ontology``
    of the root, with

    * the string array ``excerpt``: the part of the ontology describing the assigned terms (Turtle), with the group
      attributes ``format``, and ``iri`` and ``version`` when the source knows them; only if there is a source,
    * the string array ``assignment``: the assignment (TOML: the term of each channel and the states of the actuators).

    Returns False if there is nothing to save or the file cannot be written."""
    iris = sorted({iri for iri in assignment.values.values() if iri} | {s.iri for s in assignment.states}
                  | {iri for iri in extra_iris if iri})
    if not iris or h5saver is None:
        return False
    try:
        group = h5saver.get_set_group('/', EMBEDDED_GROUP)
        h5saver.add_string_array(group, EMBEDDED_ASSIGNMENT).append(assignment_text(assignment))
        text, info = source.excerpt(iris) if source is not None else ('', {})
        if text:
            h5saver.add_string_array(group, EMBEDDED_TEXT).append(text)
            for name, value in {'format': 'turtle', **info}.items():
                h5saver.set_attr(group, name, value)
        return True
    except Exception as e:  # what cannot be written must never stop the saving of the data
        logger.warning(f'Could not save the ontology in the file: {e}')
        return False


def make_ontology_saver(get_source: Callable[[], object], get_assignment: Callable[[], Assignment],
                        get_h5saver: Callable[[], object],
                        get_extra_iris: Callable[[], Iterable[str]] = lambda: ()
                        ) -> Callable[[DataBundle], Optional[DataBundle]]:
    """The ontology saver: a function to give to ``add_data_preparer``. With the first bundle of an acquisition, it
    saves the excerpt of the ontology and the assignment (see :func:`save_ontology_in_file`). The file is then open
    and no other bundle is being saved."""
    def ontology_saver(bundle: DataBundle) -> DataBundle:
        if not bundle.save_index:
            save_ontology_in_file(get_h5saver(), get_source(), get_assignment(), get_extra_iris())
        return bundle
    return ontology_saver
