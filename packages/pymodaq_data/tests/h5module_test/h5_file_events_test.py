# -*- coding: utf-8 -*-
"""Tests of the actions run when a file written with a backend is opened or closed"""
import dataclasses
from pathlib import Path

import pytest

from pymodaq_data.h5modules import backends
from pymodaq_data.h5modules.h5_file_events import H5FileListener, H5FileEvents

tested_backend = [b for b in ['tables', 'h5py'] if b in backends.backends_available]


@pytest.fixture(params=tested_backend)
def backend_name(request):
    return request.param


@pytest.fixture
def events():
    """Register an action recording the events and removes it afterwards"""
    recorded = []
    H5FileEvents.register('recorder',
                         on_opened=lambda path: recorded.append(('opened', path)),
                         on_closed=lambda path: recorded.append(('closed', path)))
    yield recorded
    H5FileEvents.unregister('recorder')


def test_registry():
    H5FileEvents.register('some_action', on_closed=lambda path: None)
    assert 'some_action' in H5FileEvents.names()
    H5FileEvents.unregister('some_action')
    assert 'some_action' not in H5FileEvents.names()
    H5FileEvents.unregister('some_action')  # unknown names are ignored


def test_failing_action_does_not_stop_the_others(events):
    def failing(path):
        raise RuntimeError('boom')

    H5FileEvents.register('failing', on_closed=failing)
    try:
        H5FileEvents.notify_closed(Path('a.h5'))
    finally:
        H5FileEvents.unregister('failing')
    assert events == [('closed', Path('a.h5'))]


def test_written_file_is_notified_once_when_closed(backend_name, tmp_path, events):
    path = tmp_path / 'file.h5'
    bck = backends.H5Backend(backend_name, emit_file_events=True)
    bck.open_file(path, 'w')
    assert events == [('opened', path)]
    bck.close_file()
    assert events == [('opened', path), ('closed', path)]
    bck.close_file()  # closing a closed file is not a new event
    assert len(events) == 2


def test_file_is_not_notified_unless_asked(backend_name, tmp_path, events):
    """Temporary files, among others, are never announced: only the files of the experiment ask for it"""
    bck = backends.H5Backend(backend_name)
    assert bck.emit_file_events is False
    bck.open_file(tmp_path / 'temp.h5', 'w')
    bck.close_file()
    assert events == []


def test_file_opened_to_read_is_not_notified(backend_name, tmp_path, events):
    path = tmp_path / 'file.h5'
    bck = backends.H5Backend(backend_name, emit_file_events=True)
    bck.open_file(path, 'w')
    bck.close_file()
    events.clear()

    reader = backends.H5Backend(backend_name, emit_file_events=True)
    reader.open_file(path, 'r')
    reader.close_file()
    assert events == []


def test_file_kept_open_is_not_notified_as_closed(tmp_path, events):
    if 'h5py' not in backends.backends_available:
        pytest.skip('h5py is needed for SWMR')
    path = tmp_path / 'file.h5'
    bck = backends.H5Backend('h5py', emit_file_events=True)
    bck.open_file(path, 'w', swmr_mode=True)
    bck._swmr_enabled = True
    bck.finalize_swmr(keep_open=True)
    assert ('closed', path) not in events
    assert bck.isopen()
    bck.close_file()
    assert events[-1] == ('closed', path)


def test_registry_cannot_be_instantiated():
    with pytest.raises(TypeError):
        H5FileEvents()


def test_file_action_is_immutable():
    action = H5FileListener(on_closed=print)
    with pytest.raises(dataclasses.FrozenInstanceError):
        action.on_closed = None
