# -*- coding: utf-8 -*-
"""Tests of the events sent when an extension starts and ends a saving"""
import dataclasses
from datetime import datetime
from types import SimpleNamespace

import pytest

from pymodaq_data.h5modules.ext_saving_events import ExtSavingEvents, ExtSavingInfo, SavingEventsMixin


@pytest.fixture(autouse=True)
def clean_registry():
    yield
    for name in ExtSavingEvents.names():
        ExtSavingEvents.unregister(name)


def test_registry_cannot_be_instantiated():
    with pytest.raises(TypeError):
        ExtSavingEvents()


def test_saving_info_is_immutable():
    info = ExtSavingInfo(extension='MyScan')
    with pytest.raises(dataclasses.FrozenInstanceError):
        info.extension = 'other'


def test_times_have_an_offset_to_utc():
    info = ExtSavingInfo(extension='MyScan')
    assert datetime.fromisoformat(info.started_at).utcoffset() is not None
    assert datetime.fromisoformat(info.ended().ended_at).utcoffset() is not None


def test_ended_keeps_the_saving_and_adds_its_end():
    info = ExtSavingInfo(extension='MyScan', payload={'a': 1})
    ended = info.ended()

    assert info.ended_at is None  # the first one is not modified
    assert ended.saving_id == info.saving_id
    assert ended.started_at == info.started_at
    assert ended.payload == {'a': 1}


def test_actions_are_called_in_each_event():
    calls = []
    ExtSavingEvents.register('a', on_started=lambda i: calls.append('a started'), on_ended=lambda i: calls.append('a ended'))
    ExtSavingEvents.register('b', on_ended=lambda i: calls.append('b ended'))
    info = ExtSavingInfo(extension='MyScan')

    ExtSavingEvents.notify_started(info)
    ExtSavingEvents.notify_ended(info)

    assert calls == ['a started', 'a ended', 'b ended']


def test_failing_action_does_not_stop_the_others():
    calls = []
    ExtSavingEvents.register('bad', on_started=lambda i: 1 / 0)
    ExtSavingEvents.register('good', on_started=calls.append)
    info = ExtSavingInfo(extension='MyScan')

    ExtSavingEvents.notify_started(info)

    assert calls == [info]


def test_unregister():
    ExtSavingEvents.register('a', on_started=print)
    ExtSavingEvents.unregister('a')
    ExtSavingEvents.unregister('a')  # unknown names are ignored
    assert ExtSavingEvents.names() == []


class TestPayload:
    def test_payload_cannot_be_modified(self):
        info = ExtSavingInfo(extension='MyScan', payload={'scan_type': 'Scan1D'})
        with pytest.raises(TypeError):
            info.payload['scan_type'] = 'other'

    def test_payload_is_a_copy(self):
        payload = {'scan_type': 'Scan1D', 'detectors': ['a', 'b']}
        info = ExtSavingInfo(extension='MyScan', payload=payload)

        payload['scan_type'] = 'other'
        payload['detectors'].append('c')

        assert info.payload['scan_type'] == 'Scan1D'
        assert info.payload['detectors'] == ('a', 'b')

    def test_nested_values_cannot_be_modified(self):
        info = ExtSavingInfo(extension='MyScan', payload={'nested': {'a': [1, 2]}})

        with pytest.raises(TypeError):
            info.payload['nested']['a'] = 3
        assert info.payload['nested']['a'] == (1, 2)

    def test_ended_saving_keeps_the_payload(self):
        info = ExtSavingInfo(extension='MyScan', payload={'a': {'b': 1}})
        assert dict(info.ended().payload['a']) == {'b': 1}


class FakeNode:
    """A group of an h5 file: a path and attributes"""

    def __init__(self, path='/RawData/Scan000'):
        self.path = path
        self.attrs = {}

    def set_attr(self, key, value):
        self.attrs[key] = value


class TestSavingEventsMixin:
    class Host(SavingEventsMixin):
        """What a saver using the mixin must have: a saver of the h5 file and a module"""

        def __init__(self, tmp_path):
            super().__init__()
            self._h5saver = SimpleNamespace(h5_file_path=tmp_path, h5_file_name='scan.h5')
            self._module = SimpleNamespace(title='Scan', saving_payload=lambda: {'scan_type': 'Scan1D'})

    @pytest.fixture
    def host(self, tmp_path):
        return self.Host(tmp_path)

    @pytest.fixture
    def events(self):
        received = []
        ExtSavingEvents.register('mixin_test', on_started=lambda info: received.append(('started', info)),
                                 on_ended=lambda info: received.append(('ended', info)))
        yield received
        ExtSavingEvents.unregister('mixin_test')

    def test_no_saving_before_it_starts(self, host):
        assert host.saving is None

    def test_started_and_ended_savings_are_told(self, host, events, tmp_path):
        host.saving_started(FakeNode())
        started = host.saving
        host.end_saving()

        assert [name for name, _ in events] == ['started', 'ended']
        assert events[0][1] == started
        assert events[1][1].saving_id == started.saving_id
        assert events[1][1].h5_path == tmp_path / 'scan.h5'
        assert dict(events[1][1].payload) == {'scan_type': 'Scan1D'}
        assert host.saving is None

    def test_picture_is_next_to_the_h5_file(self, host, tmp_path):
        host.saving_started(FakeNode())

        path = host.snapshot_file_path()

        assert path.parent == tmp_path
        assert path.name == 'scan_RawData_Scan000.png'

    def test_start_time_is_written_in_the_group(self, host):
        node = FakeNode()

        host.saving_started(node)

        assert node.attrs['saving_start'] == host.saving.started_at
        assert host.saving.group_path == '/RawData/Scan000'

    def test_a_group_that_cannot_get_the_attribute_does_not_stop_the_saving(self, host, events):
        node = FakeNode()
        node.set_attr = lambda key, value: 1 / 0

        host.saving_started(node)

        assert [name for name, _ in events] == ['started']

    def test_each_host_has_its_own_savings(self, tmp_path):
        first, second = self.Host(tmp_path), self.Host(tmp_path)

        first.saving_started(FakeNode())

        assert second.saving is None
