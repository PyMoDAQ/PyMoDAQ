import numpy as np
import pytest

from pymodaq_data.data import DataRaw, DataToExport, Axis
from pymodaq_data.h5modules.data_saving import DataToExportSaver
from pymodaq_data.h5modules.saving import H5SaverLowLevel
from pymodaq_data.h5modules.representations import build_tree, load_by_concept


@pytest.fixture
def h5file(tmp_path):
    path = tmp_path / 'scan.h5'
    spectro = DataRaw('spectro', units='V', data=[np.random.rand(5, 10)], origin='Spectrometer',
                      axes=[Axis('pos', units='mm', data=np.arange(5.)),
                            Axis('wl', units='nm', data=np.linspace(500, 600, 10))], nav_indexes=(0,))
    cam = DataRaw('cam', data=[np.random.rand(4, 4), np.random.rand(4, 4)], labels=['a', 'b'], origin='Camera')
    saver = H5SaverLowLevel(backend='h5py')
    saver.init_file(file_name=path, new_file=True)
    with DataToExportSaver(saver) as data_saver:
        data_saver.add_data(saver.get_set_group(saver.raw_group, 'Run'), DataToExport('x', data=[spectro, cam]))
    saver.close_file()
    return path


def test_tree_items_carry_a_summary_built_from_attributes(h5file):
    tree = build_tree(h5file, 'concept')
    summaries = [i.summary for i in tree.walk() if i.path]
    assert 'DataND (pos: 5 | wl: 10) [V]' in summaries


def test_module_mode(h5file):
    tree = build_tree(h5file, 'module')
    assert [m.label for m in tree.children] == ['Camera', 'Spectrometer']
    spectro = tree.find('Spectrometer').find('spectro')
    assert spectro.path.endswith('Data00') and spectro.summary.startswith('DataND')
    assert tree.find('Camera').find('cam').summary == '2 channels'


def test_item_load(h5file):
    tree = build_tree(h5file, 'module')
    dwa = tree.find('Spectrometer').find('spectro').load()
    assert dwa.name == 'spectro' and dwa.shape == (5, 10)
    cam = tree.find('Camera').find('cam').load()
    assert len(cam) == 1 and len(cam[0].data) == 2  # two channels of one data, loaded once
    assert len(tree.load()) == 2


def test_load_by_concept_unknown(h5file):
    with pytest.raises(ValueError):
        load_by_concept(h5file, 'Spectrum')
