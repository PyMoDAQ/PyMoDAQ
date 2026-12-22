import json
import os
import warnings
from pathlib import Path
from typing import Iterable, Optional, Union

from pymodaq_gui.config import get_set_layout_path
from pymodaq_gui.utils.file_io import select_file
from pymodaq_utils.safe_pickle import restricted_loads, warn_legacy_format, LegacyFormatWarning


def read_layout_file(file) -> dict:
    """Read the dockarea state stored in a layout file

    New files are json. Files written by older versions are pickles (they start with the 0x80 protocol
    byte): these are read by a restricted loader that only rebuilds plain data and never runs code.
    """
    with open(str(file), 'rb') as f:
        content = f.read()
    if content[:1] == b'\x80':
        warn_legacy_format(f'The layout file {file}')
        return restricted_loads(content)
    return json.loads(content.decode('utf-8'))


EXCLUDE_FROM_LAYOUT = 'exclude_from_layout'


def exclude_dock_from_layout(dock):
    """Mark a dock so that no layout file remembers it

    A layout file is a state of a dockarea. A dock that is only there when the user asks for it (a tool, a notebook)
    must not be in it: loading such a file would raise if the dock is gone, or show it again if it is hidden.
    Layouts saved with :func:`save_layout_state` leave the marked docks out, and :func:`load_layout_state` ignores
    them if a file holds them while they are in the dockarea. A dock that was removed from the dockarea can no
    longer be recognized: give its name in the ``excluded`` argument if a file may still name it.
    Returns the dock to be used in an expression.
    """
    setattr(dock, EXCLUDE_FROM_LAYOUT, True)
    return dock


def excluded_dock_names(dockarea, names: Iterable[str] = ()) -> set:
    """Names of the docks of the dockarea marked by :func:`exclude_dock_from_layout`, plus the given ``names``"""
    marked = {name for name, dock in getattr(dockarea, 'docks', {}).items()
              if getattr(dock, EXCLUDE_FROM_LAYOUT, False)}
    return marked | set(names)


def remove_docks_from_state(state, names: Iterable[str]):
    """Remove the docks called ``names`` from a dockarea state (as given by ``DockArea.saveState``)

    The containers that become empty are removed too, the sizes of the others are kept consistent and a tab container
    keeps the same tab selected. The floating areas of the state are filtered in the same way. The state is not
    modified, a new one is returned. Used for the docks that must not be remembered in a layout file.
    """
    names = set(names)

    def prune(node):
        kind, content, options = node
        if kind == 'dock':
            return None if content in names else node
        kept, sizes = [], list((options or {}).get('sizes', []))
        new_sizes = []
        selected = (options or {}).get('index')  # the selected tab of a tab container
        new_selected = 0
        for ind, child in enumerate(content):
            new_child = prune(child)
            if new_child is not None:
                if ind == selected:
                    new_selected = len(kept)
                kept.append(new_child)
                if ind < len(sizes):
                    new_sizes.append(sizes[ind])
        if not kept:
            return None
        new_options = dict(options or {})
        if 'sizes' in new_options:
            new_options['sizes'] = new_sizes
        if 'index' in new_options:
            new_options['index'] = new_selected
        return (kind, kept, new_options)

    new_state = dict(state)
    if state.get('main') is not None:
        new_state['main'] = prune(state['main'])
    floating = []
    for area_state, geometry in state.get('float', []):  # each one is the state of a floating area and its geometry
        pruned = remove_docks_from_state(area_state, names)
        if pruned.get('main') is not None:
            floating.append((pruned, geometry))
    new_state['float'] = floating
    return new_state


def load_layout_state(dockarea, file=None, user=False, excluded: Iterable[str] = ()):
    """
        Load and restore a dockarea layout state from the select_file obtained pathname file. The docks marked by
        :func:`exclude_dock_from_layout` and the ones called ``excluded`` are left out of the state.
    """
    if file is None:
        file = select_file(start_path=get_set_layout_path(user=user), save=False, ext='dock')
    if file is not None:
        state = remove_docks_from_state(read_layout_file(file), excluded_dock_names(dockarea, excluded))
        if state.get('main') is not None or state['float']:  # a file that only held excluded docks restores nothing
            dockarea.restoreState(state)
    file = file.name
    return file


def save_layout_state(dockarea, file=None, user=False, excluded: Iterable[str] = ()):
    """
        Save the current layout state in the select_file obtained pathname file (as json). The docks marked by
        :func:`exclude_dock_from_layout` and the ones called ``excluded`` are not saved
        (see :func:`remove_docks_from_state`).
    """

    dockstate = remove_docks_from_state(dockarea.saveState(), excluded_dock_names(dockarea, excluded))
    if 'float' in dockstate:
        dockstate['float'] = []
    if file is None:
        file = select_file(start_path=get_set_layout_path(user=user), save=True, ext='dock')
    if file is not None:
        with open(str(file), 'w', encoding='utf-8') as f:
            json.dump(dockstate, f)



def migrate_layout_file(source: Union[str, Path], destination: Optional[Union[str, Path]] = None) -> Path:
    """Write a copy of a layout file written by an older version (a pickle) as a json file

    The source file is never modified, and an existing destination file is never overwritten.

    Returns
    -------
    Path: the migrated file, by default named as the source followed by _migrated

    Raises
    ------
    FileExistsError
        if the destination exists
    UnsafePickleError
        if the file contains anything else than plain data, in this case nothing is written
    """
    source = Path(source)
    destination = source.with_name(f'{source.stem}_migrated{source.suffix}') if destination is None \
        else Path(destination)
    if destination.exists():
        raise FileExistsError(f'{destination} already exists, it will not be overwritten')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', LegacyFormatWarning)  # migrating is the answer to this warning
        state = read_layout_file(source)
    part = destination.with_name(destination.name + '.part')
    try:
        with open(part, 'w', encoding='utf-8') as f:
            json.dump(state, f)
        os.replace(part, destination)
    finally:
        if part.exists():
            part.unlink()
    return destination
