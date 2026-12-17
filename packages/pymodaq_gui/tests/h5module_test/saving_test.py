# -*- coding: utf-8 -*-
"""
Created the 21/11/2022

@author: Sebastien Weber
"""
from pathlib import Path

import numpy as np
import pytest
from datetime import datetime

from pymodaq_utils import utils
from pymodaq_data.data import DataDim
from pymodaq_data.h5modules import backends, file_naming

from pymodaq_gui.h5modules import saving


tested_backend = [b for b in ['tables', 'h5py'] if b in backends.backends_available]


@pytest.fixture(params=tested_backend)
def h5saver(request, qtbot):
    h5saver = saving.H5Saver(backend=request.param)
    yield h5saver
    h5saver.close_file()


@pytest.fixture(params=tested_backend)
def h5saver_scan(request, qtbot):
    saver = saving.H5Saver(save_type='scan', backend=request.param)
    yield saver
    saver.close_file()


@pytest.fixture(scope="module")
def session_path(tmp_path_factory):
    return tmp_path_factory.mktemp('h5data')


def generate_random_data(shape, dtype=float):
    return (100 * np.random.rand(*shape)).astype(dtype=dtype)


class TestH5Saver:

    def test_init_file_addhoc(self, h5saver, tmp_path):
        h5saver = h5saver
        addhoc_file_path = tmp_path.joinpath('h5file.h5')
        h5saver.init_file(update_h5=True, addhoc_file_path=addhoc_file_path,
                          metadata=dict(attr1='attr1', attr2=(10, 2)))
        assert h5saver.h5_file_path == addhoc_file_path.parent
        assert h5saver.h5_file_name == addhoc_file_path.name
        assert h5saver.settings['current_h5_file'] == str(addhoc_file_path)
        assert h5saver.current_scan_group is None
        assert h5saver.get_node_path(h5saver.raw_group) == '/RawData'
        logger_array = h5saver.get_set_logger()
        assert h5saver.get_node_path(logger_array) == '/RawData/Logger'
        assert h5saver.get_attr(logger_array, 'type') == 'log'
        assert h5saver.get_attr(logger_array, 'data_type') == 'strings'
        assert h5saver.get_attr(logger_array, 'dtype') == np.dtype(np.uint8).name
        assert h5saver.get_attr(logger_array, 'subdtype') == 'string'
        assert h5saver.get_last_scan() is None
        assert h5saver.get_attr(h5saver.raw_group, 'type') == h5saver.settings['save_type']
        assert h5saver.get_attr(h5saver.root(), 'date') == datetime.now().date().isoformat()
        assert h5saver.get_attr(h5saver.raw_group, 'attr1') == 'attr1'
        utils.check_vals_in_iterable(h5saver.get_attr(h5saver.raw_group, 'attr2'), (10, 2))

    def test_init_file(self, h5saver_scan, tmp_path, naming_defaults):
        h5saver = h5saver_scan
        today = datetime.now().date().strftime('%Y%m%d')
        base_path = tmp_path
        h5saver.settings.child(('base_path')).setValue(str(base_path))
        update_h5 = True
        folder, current_scan_name, save_path = h5saver.update_file_paths(update_h5)
        experiment = file_naming.experiment_field(None)
        assert folder == tmp_path / experiment / today
        assert current_scan_name == 'Scan000'
        assert save_path == folder / f'{experiment}_scan_{today}_000.h5'

        h5saver.init_file(update_h5=update_h5)
        assert h5saver.h5_file is h5saver._h5file
        # assert h5saver.h5_file_path.joinpath(f'Dataset_{today}_001.h5').is_file()
        assert h5saver.get_scan_index() == 0

        h5saver.init_file(update_h5=update_h5)
        assert h5saver.h5_file_path.joinpath(f'{experiment}_scan_{today}_001.h5').is_file()
        scan_group = h5saver.add_scan_group()
        assert h5saver.get_node_name(h5saver.get_last_scan()) == 'Scan000'
        assert h5saver.get_scan_index() == 0
        scan_group1 = h5saver.add_scan_group()

        utils.check_vals_in_iterable(sorted(list(h5saver.get_children(h5saver.raw_group))),
                                     sorted(['Logger', 'Scan000', 'Scan001']))
        h5saver.init_file(update_h5=False)
        utils.check_vals_in_iterable(sorted(list(h5saver.get_children(h5saver.raw_group))),
                                     sorted(['Logger', 'Scan000', 'Scan001']))

    def test_file_names_follow_experiment_and_module(self, tmp_path, monkeypatch, qtbot, naming_defaults):
        monkeypatch.setattr(file_naming.CurrentExperiment, '_name', 'MOKE bench_2')
        today = datetime.now().date().strftime('%Y%m%d')
        saver = saving.H5Saver(save_type='logger', module_name='Data Mixer')
        try:
            saver.settings.child('base_path').setValue(str(tmp_path))
            saver.init_file(update_h5=True)
            expected = tmp_path / 'mokebench-2' / today / f'mokebench-2_datamixer_{today}_000.h5'
            assert Path(saver.settings['current_h5_file']) == expected
            assert expected.is_file()
            assert saver.get_attr(saver.root(), 'experiment') == 'MOKE bench_2'
            assert saver.get_attr(saver.root(), 'module') == 'Data Mixer'
            saver.init_file(update_h5=True)
            assert Path(saver.settings['current_h5_file']).name == f'mokebench-2_datamixer_{today}_001.h5'
        finally:
            saver.close_file()

    def test_new_file_when_experiment_changes(self, tmp_path, monkeypatch, qtbot, naming_defaults):
        monkeypatch.setattr(file_naming.CurrentExperiment, '_name', 'A')
        saver = saving.H5Saver(module_name='Scanner')
        try:
            assert not saver.experiment_changed()  # no file yet
            saver.settings.child('base_path').setValue(str(tmp_path))
            saver.init_file(update_h5=True)
            assert not saver.experiment_changed()
            saver.close_file()
            monkeypatch.setattr(file_naming.CurrentExperiment, '_name', 'B')
            assert saver.experiment_changed()  # even with the file closed
            saver.init_file(update_h5=True)
            assert not saver.experiment_changed()
            assert Path(saver.settings['current_h5_file']).parent.parent.name == 'b'
            saver.experiment_name = 'fixed'
            monkeypatch.setattr(file_naming.CurrentExperiment, '_name', 'C')
            assert not saver.experiment_changed()
        finally:
            saver.close_file()

    def test_explicit_experiment_name(self, tmp_path, monkeypatch, qtbot):
        monkeypatch.setattr(file_naming.CurrentExperiment, '_name', 'other')
        saver = saving.H5Saver(experiment_name='Kerr', module_name='Scanner')
        assert saver.experiment_name == 'Kerr'
        saver.experiment_name = None
        assert saver.experiment_name == 'other'
        saver.module_name = None
        assert saver.module_name == saver.settings['base_name']

    def test_load_file(self, h5saver_scan, tmp_path):
        h5saver = h5saver_scan
        h5saver.settings.child(('base_path')).setValue(str(tmp_path))
        h5saver.init_file(update_h5=True)
        h5saver.close_file()
        file_path = h5saver.settings.child(('current_h5_file')).value()

        h5saver.load_file(file_path=file_path)
        assert h5saver.file_loaded

    def test_groups(self, h5saver_scan, tmp_path):
        h5saver = h5saver_scan
        base_path = tmp_path
        h5saver.settings.child(('base_path')).setValue(base_path)
        update_h5 = True
        h5saver.init_file(update_h5=update_h5)
        scan_group = h5saver.add_scan_group(settings_as_xml='this is a setting',
                                            metadata=dict(attr1='blabla', attr2=1.1, pixmap2D='invalid pixmap'))
        assert h5saver.get_scan_index() == 0
        assert h5saver.get_node_name(h5saver.get_last_scan()) == 'Scan000'
        scan_group = h5saver.add_scan_group()
        assert h5saver.get_scan_index() == 1
        assert h5saver.get_node_name(h5saver.get_last_scan()) == 'Scan001'

        ch1_group = h5saver.add_ch_group(scan_group)
        assert h5saver.get_node_path(ch1_group) == '/RawData/Scan001/Ch000'
        assert h5saver.get_set_group(scan_group, 'Ch000') == h5saver._current_group
        assert h5saver.get_scan_index() == 1

        scan_group_1 = h5saver.add_scan_group()
        assert h5saver.get_scan_index() == 2

    def test_hierarchy(self, h5saver_scan, tmp_path):
        h5saver = h5saver_scan
        base_path = tmp_path
        h5saver.settings.child('base_path').setValue(base_path)
        h5saver.init_file(update_h5=True)
        scan_group = h5saver.add_scan_group()
        h5saver.add_det_group(scan_group)
        h5saver.add_det_group(scan_group)
        move_group = h5saver.add_move_group(scan_group)
        assert h5saver.get_node_path(move_group) == '/RawData/Scan000/Actuator000'
        det_group = h5saver.add_det_group(scan_group)
        for data_dim in DataDim.names():
            data_group = h5saver.add_data_group(det_group, data_dim)
            assert h5saver.get_node_name(data_group) == utils.capitalize(data_dim)
            CH_group0 = h5saver.add_ch_group(data_group)
            assert h5saver.get_node_path(CH_group0) ==\
                   f'/RawData/Scan000/Detector002/{utils.capitalize(data_dim)}/Ch000'
            CH_group1 = h5saver.add_ch_group(data_group)
            assert h5saver.get_node_path(CH_group1) ==\
                   f'/RawData/Scan000/Detector002/{utils.capitalize(data_dim)}/Ch001'



class TestCopySettings:
    """The settings of the copy of the closed files drive the copier shared by the savers"""

    @pytest.fixture
    def copier(self):
        from pymodaq_data.h5modules import file_copy
        before = (file_copy.copier.enabled, file_copy.copier.destination, file_copy.copier.url_prefix,
                  file_copy.copier.delay)
        yield file_copy.copier
        file_copy.copier.configure(enabled=False, destination=before[1], url_prefix=before[2], delay=before[3])
        file_copy.copier.enabled = before[0]

    def test_settings_change_the_copier(self, qtbot, copier, tmp_path, monkeypatch):
        monkeypatch.setattr(copier, 'retry_pending_in_thread', lambda: None)
        saver = saving.H5Saver(backend=saving.backends_available[0])
        saver.settings.child('copy', 'destination_path').setValue(str(tmp_path))
        saver.settings.child('copy', 'url_prefix').setValue('smb://nas/data')
        saver.settings.child('copy', 'delay').setValue(5.)
        saver.settings.child('copy', 'enabled').setValue(True)
        assert copier.enabled is True
        assert str(copier.destination) == str(tmp_path)
        assert copier.url_prefix == 'smb://nas/data'
        assert copier.delay == 5.

    def test_another_saver_shows_what_the_copier_is_set_to(self, qtbot, copier, tmp_path, monkeypatch):
        monkeypatch.setattr(copier, 'retry_pending_in_thread', lambda: None)
        copier.configure(destination=str(tmp_path), url_prefix='smb://nas', delay=12., enabled=True)
        saver = saving.H5Saver(backend=saving.backends_available[0])
        assert saver.settings['copy', 'enabled'] is True
        assert saver.settings['copy', 'destination_path'] == str(tmp_path)
        assert saver.settings['copy', 'url_prefix'] == 'smb://nas'
        assert saver.settings['copy', 'delay'] == 12.

    def test_base_path_of_the_saver_becomes_a_source_root(self, qtbot, copier):
        saver = saving.H5Saver(backend=saving.backends_available[0])
        assert Path(saver.settings['base_path']).resolve() in copier.source_roots
