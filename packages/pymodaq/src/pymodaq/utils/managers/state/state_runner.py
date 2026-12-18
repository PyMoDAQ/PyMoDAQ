from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Sequence, TYPE_CHECKING

from serializall import SerializableFactory

from pymodaq_utils.utils import read_binary_and_deserialize

from pymodaq_gui.managers.settings.runner import SubEntryRunner
from pymodaq_gui.managers.settings.subentries import SubEntry, SubEntryHandlerFactory
from pymodaq_gui.parameter import Parameter

from pymodaq.utils.managers.state.concepts import StateConcept

ser_factory = SerializableFactory()

if TYPE_CHECKING:
    from pymodaq.dashboard import DashBoard
    from pymodaq_gui.managers.settings.utils import SettingsManagerModel


@dataclass
class StateContent:
    """ What a state file holds: its header (options and concept) and its sub-entries"""
    parallel: bool = False
    blocking: bool = True
    concept: Optional[StateConcept] = None
    subentries: list[SubEntry] = field(default_factory=list)


def parse_state_data(data: list) -> StateContent:
    """ Read the deserialized content of a state file

    The header is the parallel flag, then the blocking flag (absent in older files), then the concept (absent
    when the state has none, and in older files). The sub-entries follow.
    """
    content = StateContent()
    data = list(data)
    if data:
        content.parallel = bool(data.pop(0))
    if data and isinstance(data[0], bool):
        blocking = data.pop(0)
        content.blocking = blocking if content.parallel else True  # only for a parallel execution it is a choice
    if data and isinstance(data[0], list):
        content.concept = StateConcept.from_list(data.pop(0))
    content.subentries = data
    return content


def serialize_state_header(parallel: bool, blocking: bool, concept: Optional[StateConcept] = None) -> bytes:
    """ The header of a state file, to be followed by the sub-entries"""
    header = ser_factory.get_apply_serializer(parallel) + ser_factory.get_apply_serializer(blocking)
    if concept is not None:
        header += ser_factory.get_apply_serializer(concept.to_list())
    return header


def subentries_from_state_data(data: list) -> list[SubEntry]:
    """ The sub-entries of the data of a state file, the header being dropped"""
    return parse_state_data(data).subentries


def read_state_content(path: Path) -> StateContent:
    return parse_state_data(read_binary_and_deserialize(Path(path)))


def read_state_file(path: Path) -> tuple[bool, bool, list[SubEntry]]:
    """ Read a state file

    Returns
    -------
    parallel: bool
        Whether the sub-entries are executed in parallel
    blocking: bool
        Whether, in a parallel execution, each sub-entry waits for its module
    subentries: list of SubEntry
    """
    content = read_state_content(path)
    return content.parallel, content.blocking, content.subentries


class StateRunner(SubEntryRunner):
    """ Apply the sub-entries of one state: the :class:`SubEntryRunner` of the state handlers

    A state can include other ones through its ``State`` sub-entries (composite state), each of them being applied
    by its own StateRunner. The names of the states being applied, from the outermost one, are given to the handlers
    in ``state_stack`` so that a state including itself, directly or not, is refused instead of looping.

    Parameters
    ----------
    entries: list of SubEntry
        The sub-entries of the state
    model, settings: the arguments of all the state sub-entry handlers
    actuators, detectors, extensions: list of str
        Names of the modules, as given to the handlers
    dashboard: DashBoard
    blocking: bool
        If True each sub-entry is over once its module did what is asked, else once it is started
    parallel: bool
    state_name: str
        Name of the state being applied
    entry_folder: Path
        Where the files of the states are, needed to apply the states including other ones
    state_stack: tuple of str
        Names of the states being applied, from the outermost one, this state excluded
    """

    def __init__(self,
                 entries: Sequence[SubEntry],
                 handler_factory: SubEntryHandlerFactory,
                 model: 'SettingsManagerModel',
                 settings: Parameter,
                 actuators: list[str] = None,
                 detectors: list[str] = None,
                 extensions: list[str] = None,
                 dashboard: 'DashBoard' = None,
                 blocking: bool = True,
                 parallel: bool = False,
                 state_name: str = None,
                 entry_folder: Path = None,
                 state_stack: tuple[str, ...] = ()):
        self.state_name = state_name
        self.state_stack = tuple(state_stack) + ((state_name,) if state_name is not None else ())
        self.entry_folder = entry_folder
        self.actuators = actuators
        self.detectors = detectors
        self.extensions = extensions
        self.dashboard = dashboard
        self.blocking = blocking
        super().__init__(entries, handler_factory,
                         handler_args=(model, settings),
                         handler_kwargs=self._handler_kwargs,
                         parallel=parallel,
                         execute_kwargs=dict(dashboard=dashboard))

    def _handler_kwargs(self, ind: int) -> dict:
        return dict(actuators=self.actuators, detectors=self.detectors, extensions=self.extensions,
                    dashboard=self.dashboard, blocking=self.blocking,
                    entry_folder=self.entry_folder, state_stack=self.state_stack)
