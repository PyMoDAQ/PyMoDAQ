# -*- coding: utf-8 -*-
"""Tests of the events sent when the experimenter logs a note"""
import dataclasses
from datetime import datetime

import pytest

from pymodaq_data.h5modules.note_events import NoteEvents, NoteInfo


@pytest.fixture(autouse=True)
def clean_registry():
    yield
    for name in NoteEvents.names():
        NoteEvents.unregister(name)


def test_registry_cannot_be_instantiated():
    with pytest.raises(TypeError):
        NoteEvents()


def test_note_is_immutable():
    note = NoteInfo('laser unstable')
    with pytest.raises(dataclasses.FrozenInstanceError):
        note.text = 'other'


def test_time_has_an_offset_to_utc_and_milliseconds():
    note = NoteInfo('laser unstable')
    time = datetime.fromisoformat(note.time)
    assert time.utcoffset() is not None
    assert note.time.split('+')[0].split('-')[-1].count('.') <= 1  # a fraction of second is there


def test_epoch_is_the_time_in_utc_seconds():
    note = NoteInfo('x', time='2026-12-10T14:00:00.500+01:00')
    assert note.epoch == pytest.approx(datetime.fromisoformat('2026-12-10T13:00:00.500+00:00').timestamp(), rel=0, abs=1e-3)


def test_groups_are_a_tuple_even_if_a_list_is_given():
    note = NoteInfo('x', groups=['/RawData/Scan000', '/RawData/Logger000'])
    assert note.groups == ('/RawData/Scan000', '/RawData/Logger000')


def test_json_round_trip_keeps_the_text_as_typed():
    text = '* laser unstable --- redo #2 éè "quoted"\nsecond line'
    note = NoteInfo(text, tag='bad', groups=['/RawData/Scan000'])
    back = NoteInfo.from_json(note.to_json())
    assert back == note
    assert '\n' not in note.to_json()  # one line, whatever the text holds


def test_actions_are_called_with_the_note():
    received = []
    NoteEvents.register('a', on_note=received.append)
    NoteEvents.register('empty')  # no function: ignored
    note = NoteInfo('x')
    NoteEvents.notify_note(note)
    assert received == [note]


def test_a_failing_action_does_not_stop_the_others():
    received = []

    def failing(note):
        raise RuntimeError('boom')

    NoteEvents.register('a', on_note=failing)
    NoteEvents.register('b', on_note=received.append)
    NoteEvents.notify_note(NoteInfo('x'))
    assert len(received) == 1


def test_unregister():
    received = []
    NoteEvents.register('a', on_note=received.append)
    NoteEvents.unregister('a')
    NoteEvents.unregister('unknown')  # no error
    NoteEvents.notify_note(NoteInfo('x'))
    assert received == []
    assert NoteEvents.names() == []
