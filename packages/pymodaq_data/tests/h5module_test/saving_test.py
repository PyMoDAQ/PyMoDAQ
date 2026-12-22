import datetime
# -*- coding: utf-8 -*-
"""
Created the 21/11/2022

@author: Sebastien Weber
"""
import numpy as np
import pytest
from datetime import datetime

from pymodaq_data.h5modules import saving, backends
from pymodaq_utils import utils
from pymodaq_utils.config import GlobalConfig

from pymodaq_data.data import DataDim

config = GlobalConfig()
tested_backend = [b for b in ['tables', 'h5py'] if b in backends.backends_available]


@pytest.fixture(scope="module")
def session_path(tmp_path_factory):
    return tmp_path_factory.mktemp('h5data')


def generate_random_data(shape, dtype=float):
    return (100 * np.random.rand(*shape)).astype(dtype=dtype)


class TestH5SaverLowLevel:

    @pytest.mark.parametrize('backend', tested_backend)
    def test_init_file(self, tmp_path, backend):
        h5saver = saving.H5SaverLowLevel(backend=backend)
        addhoc_file_path = tmp_path.joinpath('h5file.h5')
        metadata = dict(attr1='attr1', attr2=(10, 2))
        h5saver.init_file(file_name=addhoc_file_path, new_file=True, metadata=metadata)

        assert h5saver.h5_file_path == addhoc_file_path.parent
        assert h5saver.h5_file_name == addhoc_file_path.name

        assert h5saver.get_node_path(h5saver.raw_group) == '/RawData'
        assert h5saver.get_node_path(h5saver._logger_array) == '/RawData/Logger'

        for key, value in metadata.items():
            assert key in h5saver.raw_group.attrs
            assert h5saver.raw_group.attrs[key] == value

        h5saver.close_file()

        h5saver.init_file(file_name=addhoc_file_path, new_file=False)
        for key, value in metadata.items():
            assert key in h5saver.raw_group.attrs
            assert h5saver.raw_group.attrs[key] == value
        h5saver.close_file()

    @pytest.mark.parametrize('backend', tested_backend)
    def test_init_file_date_time_have_utc_offset(self, tmp_path, backend):
        """the date and time attributes of the file root give an unambiguous instant"""
        h5saver = saving.H5SaverLowLevel(backend=backend)
        before = datetime.now().astimezone().replace(microsecond=0)
        h5saver.init_file(file_name=tmp_path.joinpath('h5file.h5'), new_file=True)
        after = datetime.now().astimezone()

        date = datetime.fromisoformat(h5saver.get_attr(h5saver.root(), 'date')).date()
        time = datetime.strptime('2000-01-01T' + h5saver.get_attr(h5saver.root(), 'time'),
                                 '%Y-%m-%dT%H:%M:%S.%f%z').timetz()
        assert time.utcoffset() is not None
        instant = datetime.combine(date, time)
        assert before <= instant <= after
        h5saver.close_file()

    def test_logger(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel

        LOGS = ['This', 'is', 'a', 'message']
        for log in LOGS:
            h5saver.add_log(log)

        logger_array = h5saver.get_set_logger()

        assert logger_array.read() == LOGS

    def test_add_string_array(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        array = h5saver.add_string_array(h5saver.raw_group, 'Strings', title='my strings',
                                         metadata=dict(extra='value'))

        assert h5saver.get_node_path(array) == '/RawData/Strings'
        assert h5saver.get_node(h5saver.raw_group, 'Strings') is not None
        assert tuple(array.attrs['shape']) == (0,)
        assert array.attrs['data_type'] == 'strings'
        assert array.attrs['extra'] == 'value'
        assert array.attrs['TITLE'] == 'my strings'

        for msg in ['a', 'bc']:
            array.append(msg)
        assert array.read() == ['a', 'bc']

    def test_add_array_default_fill_is_from_config(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        config_value_str = config('data', 'data_saving', 'data_type', 'fill_value')[0]
        if config_value_str == '0':
            config_value = 0.
            assert h5saver.fill_value == config_value
        elif config_value_str == 'nan':
            config_value = np.nan
            assert h5saver.fill_value is config_value
        else:
            raise ValueError

        array = h5saver.add_array(h5saver.raw_group, 'TestArray', saving.DataType['data'],
                                  data_dimension=DataDim['Data0D'],
                                  data_shape=(4,), array_type=np.float64,
                                  scan_shape=(3,), add_scan_dim=True)
        if config_value_str == 'nan':
            assert np.all(np.isnan(array.read()))
        elif config_value_str == '0':
            assert np.allclose(array.read(), config_value)

    def test_add_array_explicit_fill_value(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        array = h5saver.add_array(h5saver.raw_group, 'TestFill', saving.DataType['data'],
                                  data_dimension=DataDim['Data0D'],
                                  data_shape=(4,), array_type=np.float64,
                                  scan_shape=(3,), add_scan_dim=True,
                                  fill_value=7.5)
        assert np.all(array.read() == pytest.approx(7.5))

    def test_add_array_nan_fill_value(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        array = h5saver.add_array(h5saver.raw_group, 'TestNan', saving.DataType['data'],
                                  data_dimension=DataDim['Data0D'],
                                  data_shape=(4,), array_type=np.float64,
                                  scan_shape=(3,), add_scan_dim=True,
                                  fill_value=np.nan)
        assert np.all(np.isnan(array.read()))

    def test_add_array_instance_fill_value_as_default(self, h5saver_lowlevel):
        """Setting h5saver.fill_value acts as the default for all subsequent add_array calls."""
        h5saver = h5saver_lowlevel
        h5saver.fill_value = np.nan
        array = h5saver.add_array(h5saver.raw_group, 'TestInstanceFill', saving.DataType['data'],
                                  data_dimension=DataDim['Data0D'],
                                  data_shape=(4,), array_type=np.float64,
                                  scan_shape=(3,), add_scan_dim=True)
        assert np.all(np.isnan(array.read()))

    def test_add_array_explicit_fill_overrides_instance(self, h5saver_lowlevel):
        """An explicit fill_value argument takes precedence over h5saver.fill_value."""
        h5saver = h5saver_lowlevel
        h5saver.fill_value = np.nan
        array = h5saver.add_array(h5saver.raw_group, 'TestOverride', saving.DataType['data'],
                                  data_dimension=DataDim['Data0D'],
                                  data_shape=(4,), array_type=np.float64,
                                  scan_shape=(3,), add_scan_dim=True,
                                  fill_value=0.0)
        assert np.allclose(array.read(), 0.0)

    def test_incremental_group(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        settings = '<settings/>'

        first = h5saver.add_incremental_group('detector', h5saver.raw_group, title='first',
                                              settings_as_xml=settings, metadata=dict(extra=3))
        assert h5saver.get_node_path(first) == '/RawData/Detector000'
        assert first.attrs['type'] == 'detector'
        assert first.attrs['settings'] == settings
        assert first.attrs['extra'] == 3
        assert first.attrs['TITLE'] == 'first'

        # the increment follows the last existing group of the same type, via GroupType enum too
        second = h5saver.add_incremental_group(saving.GroupType['detector'], h5saver.raw_group)
        assert h5saver.get_node_path(second) == '/RawData/Detector001'
        assert second.attrs['type'] == 'detector'

        # another type has its own counter
        other = h5saver.add_incremental_group('scan', h5saver.raw_group)
        assert h5saver.get_node_path(other) == '/RawData/Scan000'
        assert other.attrs['type'] == 'scan'

        # 'ch' groups are saved with an empty type
        channel = h5saver.add_incremental_group('ch', first)
        assert h5saver.get_node_path(channel) == '/RawData/Detector000/Ch000'
        assert channel.attrs['type'] == ''

        assert h5saver.get_last_group(h5saver.raw_group, 'detector') == second



class TestNotes:
    """The notes of the experimenter are written in the Logger array, with their time as an axis"""

    @pytest.mark.parametrize('backend', tested_backend)
    def test_log_between_notes_keeps_the_time_axis_aligned(self, tmp_path, backend):
        from pymodaq_data.h5modules.note_events import NoteInfo
        h5saver = saving.H5SaverLowLevel(backend=backend)
        h5saver.init_file(file_name=tmp_path.joinpath('h5file.h5'), new_file=True)
        h5saver.get_set_logger()
        note_a = NoteInfo('A', time='2026-12-10T14:00:00.000+01:00')
        note_b = NoteInfo('B', time='2026-12-10T14:00:05.000+01:00')
        h5saver.add_log('log 1', time=100.)
        h5saver.add_note(note_a)
        h5saver.add_log('log 2')
        h5saver.add_note(note_b)
        times = np.squeeze(h5saver.get_set_logger_time().read())
        assert len(h5saver.get_set_logger()) == len(times) == 4
        assert times[0] == 100.
        assert abs(times[2] - datetime.now().timestamp()) < 60
        assert np.allclose(times[[1, 3]], [note_a.epoch, note_b.epoch], rtol=0, atol=1e-3)
        h5saver.close_file()

    @pytest.mark.parametrize('backend', tested_backend)
    def test_note_keeps_the_group_chosen_for_the_next_log(self, tmp_path, backend):
        from pymodaq_data.h5modules.note_events import NoteInfo
        h5saver = saving.H5SaverLowLevel(backend=backend)
        h5saver.init_file(file_name=tmp_path.joinpath('h5file.h5'), new_file=True)
        group = h5saver.get_set_group(h5saver.raw_group, 'mygroup')
        h5saver.get_set_logger(group)
        h5saver.add_note(NoteInfo('a note'))
        h5saver.add_log('goes to my group')
        assert len(h5saver.get_set_logger(group)) == 1
        assert len(h5saver.get_set_logger(h5saver.raw_group)) == 1  # only the note
        h5saver.close_file()

    def test_note_in_a_swmr_file_without_time_axis_is_kept(self, tmp_path):
        """No dataset can be created once SWMR is on: the note is written, without a time axis"""
        from pymodaq_data.h5modules.note_events import NoteInfo
        h5saver = saving.H5SaverLowLevel(backend='h5py')
        h5saver.init_file(file_name=tmp_path.joinpath('h5file.h5'), new_file=True, swmr_mode=True)
        h5saver.enable_swmr()
        h5saver.add_note(NoteInfo('during a scan'))
        h5saver.add_log('a log')
        assert len(h5saver.get_set_logger()) == 2
        assert saving.LOGGER_TIME_NAME not in list(h5saver.get_children(h5saver.raw_group))
        assert NoteInfo.from_json(h5saver.get_set_logger().read()[0]).text == 'during a scan'
        h5saver.close_file()

    @pytest.mark.parametrize('backend', tested_backend)
    def test_add_note(self, tmp_path, backend):
        from pymodaq_data.h5modules.note_events import NoteInfo
        h5saver = saving.H5SaverLowLevel(backend=backend)
        h5saver.init_file(file_name=tmp_path.joinpath('h5file.h5'), new_file=True)

        notes = [NoteInfo('first', tag='good', time='2026-12-10T14:00:00.000+01:00'),
                 NoteInfo('second *text* --- #1', groups=['/RawData/Scan000'],
                          time='2026-12-10T14:00:05.250+01:00')]
        for note in notes:
            h5saver.add_note(note)

        logger_array = h5saver.get_set_logger()
        time_array = h5saver.get_set_logger_time()
        assert [NoteInfo.from_json(text) for text in logger_array.read()] == notes
        assert np.allclose(np.squeeze(time_array.read()), [note.epoch for note in notes], rtol=0, atol=1e-3)
        assert len(time_array) == len(logger_array) == 2
        assert h5saver.get_node_path(time_array) == '/RawData/Logger_time'
        assert h5saver.get_attr(time_array, 'units') == 's'
        h5saver.close_file()

        # the notes are still there when the file is opened again
        h5saver.init_file(file_name=tmp_path.joinpath('h5file.h5'), new_file=False)
        assert len(h5saver.get_set_logger()) == 2
        h5saver.add_note(NoteInfo('third'))
        assert len(h5saver.get_set_logger()) == len(h5saver.get_set_logger_time()) == 3
        h5saver.close_file()

    @pytest.mark.parametrize('backend', tested_backend)
    def test_old_log_entries_get_nan_as_time(self, tmp_path, backend):
        from pymodaq_data.h5modules.note_events import NoteInfo
        h5saver = saving.H5SaverLowLevel(backend=backend)
        h5saver.init_file(file_name=tmp_path.joinpath('h5file.h5'), new_file=True)
        h5saver.get_set_logger().append('an old entry')  # as written by a version without time axis

        h5saver.add_note(NoteInfo('a note', time='2026-12-10T14:00:00.000+01:00'))

        times = np.squeeze(h5saver.get_set_logger_time().read())
        assert len(times) == 2
        assert np.isnan(times[0])
        assert not np.isnan(times[1])
        h5saver.close_file()

    @pytest.mark.parametrize('backend', tested_backend)
    def test_entry_without_time_in_an_existing_axis_gets_nan(self, tmp_path, backend):
        from pymodaq_data.h5modules.note_events import NoteInfo
        h5saver = saving.H5SaverLowLevel(backend=backend)
        h5saver.init_file(file_name=tmp_path.joinpath('h5file.h5'), new_file=True)
        h5saver.add_note(NoteInfo('first', time='2026-12-10T14:00:00.000+01:00'))
        h5saver.get_set_logger().append('written by something that does not know the axis')

        note = NoteInfo('second', time='2026-12-10T14:00:05.000+01:00')
        h5saver.add_note(note)

        times = np.squeeze(h5saver.get_set_logger_time().read())
        assert len(times) == len(h5saver.get_set_logger()) == 3
        assert np.isnan(times[1])
        assert abs(times[2] - note.epoch) < 1e-3  # the new time is at the index of its entry
        h5saver.close_file()

    @pytest.mark.parametrize('backend', tested_backend)
    def test_several_old_log_entries_get_nan_as_time(self, tmp_path, backend):
        from pymodaq_data.h5modules.note_events import NoteInfo
        h5saver = saving.H5SaverLowLevel(backend=backend)
        h5saver.init_file(file_name=tmp_path.joinpath('h5file.h5'), new_file=True)
        for entry in ('old 1', 'old 2', 'old 3'):
            h5saver.get_set_logger().append(entry)  # as written by a version without time axis

        note = NoteInfo('a note', time='2026-12-10T14:00:00.000+01:00')
        h5saver.add_note(note)
        h5saver.add_note(NoteInfo('another', time='2026-12-10T14:00:01.000+01:00'))

        times = np.squeeze(h5saver.get_set_logger_time().read())
        assert len(times) == len(h5saver.get_set_logger()) == 5
        assert np.all(np.isnan(times[:3]))
        assert np.allclose(times[3:], [note.epoch, note.epoch + 1], rtol=0, atol=1e-3)
        h5saver.close_file()
