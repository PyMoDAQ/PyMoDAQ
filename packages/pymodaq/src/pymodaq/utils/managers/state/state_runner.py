from pathlib import Path
from typing import Sequence, TYPE_CHECKING

from pymodaq_utils.utils import read_binary_and_deserialize

from pymodaq_gui.managers.settings.runner import SubEntryRunner
from pymodaq_gui.managers.settings.subentries import SubEntry, SubEntryHandlerFactory
from pymodaq_gui.parameter import Parameter

if TYPE_CHECKING:
    from pymodaq.dashboard import DashBoard
    from pymodaq_gui.managers.settings.utils import SettingsManagerModel


def subentries_from_state_data(data: list) -> list[SubEntry]:
    """ Drop the header of the data of a state file: parallel flag, then the blocking flag (absent in older files)"""
    data = data[1:]
    if data and isinstance(data[0], bool):
        data = data[1:]
    return data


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
    data = read_binary_and_deserialize(Path(path))
    parallel = bool(data[0]) if data else False
    blocking = data[1] if parallel and len(data) > 1 and isinstance(data[1], bool) else True
    return parallel, blocking, subentries_from_state_data(data)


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
