"""Strings stored in .h5 files must never be able to run code when read back.

The payloads below are inert: the only thing they try to do is append to TRIGGERED.
"""
import pickle

import numpy as np
import pytest

from pymodaq_data.h5modules import backends, saving
import warnings

from pymodaq_utils.safe_pickle import UnsafePickleError, LegacyFormatWarning

tested_backend = [b for b in ['tables', 'h5py'] if b in backends.backends_available]

TRIGGERED = []


def _trigger():
    TRIGGERED.append(True)


class _InertPayload:
    def __reduce__(self):
        return _trigger, ()


@pytest.fixture(params=tested_backend)
def string_array(request, tmp_path):
    bck = backends.H5Backend(request.param)
    bck.open_file(tmp_path.joinpath('h5file.h5'), 'w', 'test file')
    group = bck.get_set_group(bck.root(), 'g1')
    yield bck.create_vlarray(group, 'strings', dtype='string', title='strings')
    bck.close_file()


def _append_raw(string_array, raw: bytes):
    """Write raw bytes in the node, bypassing StringARRAY.append, as a foreign file would"""
    backends.VLARRAY.append(string_array, np.frombuffer(raw, np.uint8))


def test_unsafe_legacy_content_is_refused_and_not_run(string_array):
    TRIGGERED.clear()
    _append_raw(string_array, pickle.dumps(_InertPayload()))

    with pytest.raises(UnsafePickleError):
        string_array.read()
    with pytest.raises(UnsafePickleError):
        string_array[0]

    assert TRIGGERED == []


@pytest.mark.parametrize('text', ['this is a string', '', 'héllo wörld, 温度 (°C)', 'line1\nline2'])
def test_legacy_pickled_strings_are_still_readable(string_array, text):
    for protocol in (2, 4, pickle.HIGHEST_PROTOCOL):
        _append_raw(string_array, pickle.dumps(text, protocol=protocol))

    assert string_array.read() == [text] * 3
    assert string_array[0] == text


@pytest.mark.parametrize('text', ['this is a string', '', 'héllo wörld, 温度 (°C)', 'line1\nline2'])
def test_new_strings_round_trip(string_array, text):
    string_array.append(text)
    string_array.append(text + '!')

    assert string_array[0] == text
    assert string_array.read() == [text, text + '!']


def test_new_strings_are_stored_as_plain_utf8(string_array):
    string_array.append('héllo')

    raw = bytes(backends.VLARRAY.read(string_array)[0])
    assert raw == 'héllo'.encode('utf-8')


def test_reading_a_legacy_string_warns_that_the_file_should_be_migrated(string_array):
    _append_raw(string_array, pickle.dumps('a legacy string'))

    with pytest.warns(LegacyFormatWarning, match='migrate'):
        string_array.read()


def test_reading_new_strings_does_not_warn(string_array):
    string_array.append('a new string')

    with warnings.catch_warnings():
        warnings.simplefilter('error', LegacyFormatWarning)
        assert string_array.read() == ['a new string']


@pytest.fixture
def h5py_saver(tmp_path):
    """H5SaverLowLevel on the h5py backend: the half-written VLARRAY bug is h5py-specific."""
    if 'h5py' not in backends.backends_available:
        pytest.skip('h5py backend not available')
    h5saver = saving.H5SaverLowLevel(backend='h5py')
    h5saver.init_file(file_name=tmp_path / 'h5file.h5', new_file=True)
    yield h5saver
    h5saver.close_file()


def test_string_array_with_nul_in_title_raises_before_creating_node(h5py_saver):
    """A TITLE holding a NUL cannot be stored as an HDF5 attribute: the ValueError
    must be raised before the dataset exists, so the group stays readable (#1634)."""
    with pytest.raises(ValueError, match='NUL'):
        h5py_saver.add_string_array(h5py_saver.raw_group, 'bad_strings', title='bad\x00title')

    assert 'bad_strings' not in h5py_saver.get_children(h5py_saver.raw_group)
    with pytest.raises(backends.NodeError):
        h5py_saver.get_node(h5py_saver.raw_group, 'bad_strings')
    h5py_saver.get_groups(h5py_saver.raw_group, 'data')
    h5py_saver.get_last_group(h5py_saver.raw_group, 'data')


def test_vlarray_without_subdtype_is_a_plain_vlarray(h5py_saver):
    """Files written while the bug was present hold VLARRAY datasets without a
    subdtype attribute; they must still load as plain VLARRAY (#1634)."""
    h5py = pytest.importorskip('h5py')
    h5py_saver.raw_group.node.create_dataset(
        'legacy_vlarray', (0,), dtype=h5py.vlen_dtype(np.uint8), maxshape=(None,))

    node = h5py_saver.get_node(h5py_saver.raw_group, 'legacy_vlarray')
    assert isinstance(node, backends.VLARRAY)
    assert not isinstance(node, backends.StringARRAY)
    h5py_saver.get_groups(h5py_saver.raw_group, 'data')
    h5py_saver.get_last_group(h5py_saver.raw_group, 'data')


def test_has_attr_accepts_path_string_and_node(h5saver_lowlevel):
    """has_attr takes a node path or a node object, as on 5.3.x (#1634)."""
    assert h5saver_lowlevel.has_attr('/RawData', 'TITLE')
    assert h5saver_lowlevel.has_attr(h5saver_lowlevel.raw_group, 'TITLE')
    assert h5saver_lowlevel.has_attr(h5saver_lowlevel.raw_group.node, 'TITLE')


def test_logger_without_subdtype_is_refused_as_log_sink(h5py_saver):
    """An interrupted h5py write can leave a Logger VLARRAY without subdtype: reopening
    must refuse it as log sink instead of appending unencoded messages to it (#1634)."""
    h5py = pytest.importorskip('h5py')
    # init_file created a proper Logger: replace it with the subdtype-less VLARRAY left by an interrupted write
    del h5py_saver.raw_group.node['Logger']
    h5py_saver.raw_group.node.create_dataset(
        'Logger', (0,), dtype=h5py.vlen_dtype(np.uint8), maxshape=(None,))

    with pytest.raises(ValueError, match='not a string array'):
        h5py_saver.get_set_logger(h5py_saver.raw_group)
