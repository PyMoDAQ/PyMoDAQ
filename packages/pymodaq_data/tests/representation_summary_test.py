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


def test_describe_items_can_be_loaded(h5file):
    from pymodaq_data.h5modules.data_saving import DataLoader
    with DataLoader(h5file) as loader:
        tree = loader.describe('module')
        dwa = tree.find('Spectrometer').find('spectro').load()
    assert dwa.name == 'spectro'


def test_load_keeps_the_origins(h5file):
    tree = build_tree(h5file, 'module')
    assert {d.origin for d in tree.load()} == {'Spectrometer', 'Camera'}


def test_summary_of_a_nonlinear_axis():
    from pymodaq_data.h5modules.representations import DataInfo, data_summary
    data = DataInfo('/RawData/Det/Data1D/CH00', 'CH00', attrs={'shape': (6,), 'nav_indexes': (), 'title': 'd'})
    axis = DataInfo('/RawData/Det/Data1D/Axis00', 'wl', kind='axis',
                    attrs={'label': 'wl', 'units': 'nm', 'size': 6, 'index': 0, 'offset': None, 'scaling': None})
    summary = data_summary(data, [axis])
    assert [(a.label, a.size, a.start, a.stop) for a in summary.axes] == [('wl', 6, None, None)]


def test_summary_includes_the_navigation_axes_saved_in_an_ancestor():
    from pymodaq_data.h5modules.representations import DataInfo, data_summary
    data = DataInfo('/RawData/scan/Det/Data1D/CH00', 'CH00',
                    attrs={'shape': (5, 10), 'nav_indexes': (0,), 'title': 'd'})
    local = DataInfo('/RawData/scan/Det/Data1D/Axis00', 'wl', kind='axis',
                     attrs={'label': 'wl', 'size': 10, 'index': 1, 'offset': 0., 'scaling': 1.})
    scan = DataInfo('/RawData/scan/NavAxes/Axis00', 'pos', kind='axis',
                    attrs={'label': 'pos', 'size': 5, 'index': 0, 'offset': 0., 'scaling': 1.})
    summary = data_summary(data, [local, scan])
    assert [(a.label, a.navigation) for a in summary.axes] == [('pos', True), ('wl', False)]


def test_module_summary_counts_the_recordings(tmp_path):
    paths = []
    for i in range(2):
        path = tmp_path / f'scan_{i}.h5'
        cam = DataRaw('cam', data=[np.zeros((2, 2)), np.ones((2, 2))], labels=['a', 'b'], origin='Camera')
        saver = H5SaverLowLevel(backend='h5py')
        saver.init_file(file_name=path, new_file=True)
        with DataToExportSaver(saver) as data_saver:
            data_saver.add_data(saver.get_set_group(saver.raw_group, 'Run'), DataToExport('x', data=[cam]))
        saver.close_file()
        paths.append(path)
    tree = build_tree(paths, 'module')
    assert tree.find('Camera').find('cam').summary == '4 channels in 2 recordings'


def test_python_snippet_where():
    from pymodaq_data.h5modules.representations import python_snippet
    snippet = python_snippet('a.h5', 'spectro', 'Spectrometer', '/RawData/Run/Data0D')
    assert "load_dwa_from_name_origin('spectro', 'Spectrometer', where='/RawData/Run/Data0D')" in snippet


def test_summary_includes_the_navigation_axes_saved_in_the_root_group(tmp_path):
    from pymodaq_data.h5modules.data_saving import DataToExportExtendedSaver, DataLoader
    from pymodaq_data.h5modules.representations import node_summary
    path = tmp_path / 'scan_nav.h5'
    dwa = DataRaw('spec', data=[np.random.rand(5, 10)], origin='S', nav_indexes=(0,),
                  axes=[Axis('wl', index=1, data=np.linspace(500, 600, 10))])
    saver = H5SaverLowLevel(backend='h5py')
    saver.init_file(file_name=path, new_file=True)
    with DataToExportExtendedSaver(saver, extended_shape=(5,)) as data_saver:
        group = saver.get_set_group(saver.raw_group, 'Det')
        data_saver.add_nav_axes(saver.root(), [Axis('pos', index=0, data=np.arange(5.))])
        data_saver.add_data(group, DataToExport('x', data=[dwa]), indexes=(0,))
    saver.close_file()
    tree = build_tree(path, 'module')
    leaf = next(i for i in tree.walk() if i.path and i.file_path and not i.children)
    assert 'pos: 5' in leaf.summary and 'wl' in leaf.summary
    with DataLoader(path) as loader:
        node = next(n for n in loader.walk_nodes('/') if getattr(n, 'attrs', None) is not None
                    and n.attrs['CLASS'] != 'GROUP' and 'data_type' in n.attrs.attrs_name
                    and str(n.attrs['data_type']) == 'data')
        assert 'pos: 5' in node_summary(node).shape_text()


def test_navigation_axes_are_checked_against_the_data():
    from pymodaq_data.h5modules.representations import DataInfo, data_summary
    scan = [DataInfo('/RawData/scan/NavAxes/Axis00', 'pos', kind='axis',
                     attrs={'label': 'pos', 'size': 5, 'index': 0, 'offset': 0., 'scaling': 1.}),
            DataInfo('/RawData/scan/NavAxes/Axis01', 'other', kind='axis',
                     attrs={'label': 'other', 'size': 3, 'index': 1, 'offset': 0., 'scaling': 1.})]
    fits = DataInfo('/RawData/scan/Det/Data1D/CH00/Data00', 'CH00',
                    attrs={'shape': (5, 10), 'nav_indexes': (0,), 'title': 'd'})
    wrong_size = DataInfo('/RawData/scan/Det2/Data1D/CH00/Data00', 'CH00',
                          attrs={'shape': (4, 10), 'nav_indexes': (0,), 'title': 'd2'})
    not_nav = DataInfo('/RawData/scan/Det3/Data1D/CH00/Data00', 'CH00',
                       attrs={'shape': (5, 10), 'nav_indexes': (), 'title': 'd3'})
    assert [a.label for a in data_summary(fits, scan).axes if a.navigation] == ['pos']
    assert not [a for a in data_summary(wrong_size, scan).axes if a.label == 'pos']
    assert not [a for a in data_summary(not_nav, scan).axes if a.label == 'pos']


def test_navigation_axes_saved_in_the_group_of_the_data():
    from pymodaq_data.h5modules.representations import DataInfo, data_summary
    data = DataInfo('/RawData/Det/DataND/CH00/Data00', 'CH00',
                    attrs={'shape': (5, 10), 'nav_indexes': (0,), 'title': 'd'})
    nav = DataInfo('/RawData/Det/DataND/CH00/NavAxes/Axis00', 'pos', kind='axis',
                   attrs={'label': 'pos', 'size': 5, 'index': 0, 'offset': 0., 'scaling': 1.})
    assert [a.label for a in data_summary(data, [nav]).axes if a.navigation] == ['pos']


def test_module_mode_lists_the_modules_that_saved_settings_but_no_data(tmp_path):
    path = tmp_path / 'scan_act.h5'
    saver = H5SaverLowLevel(backend='h5py')
    saver.init_file(file_name=path, new_file=True)
    det = saver.add_det_group(saver.raw_group, title='Spectrometer', settings_as_xml='<settings/>')
    saver.add_act_group(saver.raw_group, title='Stage', settings_as_xml='<settings/>')
    spectro = DataRaw('spectro', data=[np.arange(4.)], origin='Spectrometer')
    with DataToExportSaver(saver) as data_saver:
        data_saver.add_data(det, DataToExport('x', data=[spectro]))
    saver.close_file()
    tree = build_tree(path, 'module')
    assert [m.label for m in tree.children] == ['Spectrometer', 'Stage']
    stage = tree.find('Stage')
    assert stage.path == stage.group_path and stage.path.startswith('/RawData/') and not stage.children
    assert tree.find('Spectrometer').find('spectro').group_path == tree.find('Spectrometer').group_path
    with pytest.raises(ValueError):
        stage.load()  # no data to load below an actuator
    assert tree.find('Spectrometer').load() is not None


def test_other_modes_ignore_the_module_groups(tmp_path):
    path = tmp_path / 'scan_act2.h5'
    saver = H5SaverLowLevel(backend='h5py')
    saver.init_file(file_name=path, new_file=True)
    saver.add_act_group(saver.raw_group, title='Stage', settings_as_xml='<settings/>')
    saver.close_file()
    for mode in ('concept', 'quantity'):
        assert not [i for i in build_tree(path, mode).walk() if i.label == 'Stage']


def test_long_labels_are_shortened_with_the_full_label_in_the_tooltip(tmp_path):
    from pymodaq_data.h5modules.representations import shorten
    from pymodaq_data.h5modules.representations.summaries import MAX_LABEL
    from pymodaq_data.h5modules.representations import HIERARCHY_MODE
    assert shorten('short', 24) == 'short' and shorten('x' * 30, 10) == 'x' * 9 + '…' and shorten('x' * 30, 0) == 'x' * 30
    path = tmp_path / 'long.h5'
    saver = H5SaverLowLevel(backend='h5py')
    saver.init_file(file_name=path, new_file=True)
    det = saver.add_det_group(saver.raw_group, title='Spectrometer', settings_as_xml='<settings/>')
    long_label = 'elapsed time since the start of the scan'
    dwa = DataRaw(long_label, data=[np.arange(4.)], origin='Spectrometer', labels=[long_label])
    with DataToExportSaver(saver) as data_saver:
        data_saver.add_data(det, DataToExport('x', data=[dwa]))
    saver.close_file()
    for mode in ('module', 'concept', 'quantity'):
        leaves = [i for i in build_tree(path, mode).walk() if i.path and i.path.endswith('Data00')]
        assert leaves and all(len(i.label) < len(long_label) for i in leaves)
        if mode != 'module':  # the module mode names the data after the title of the data
            assert all('…' in i.label and long_label in i.tooltip and i.path in i.tooltip for i in leaves)
    hierarchy = [i for i in build_tree(path, HIERARCHY_MODE).walk() if i.path and i.path.endswith('Data00')]
    assert hierarchy and all(len(i.label) <= len('Data00 · ') + MAX_LABEL and long_label in i.tooltip
                             for i in hierarchy)


def test_ontology_modes_are_left_out_when_nothing_is_annotated(tmp_path):
    from pymodaq_data.h5modules.representations import mode_names, data_infos, has_annotations, QUANTITY_KIND
    from pymodaq_data.h5modules.browsing import H5BrowserUtil
    path = tmp_path / 'plain.h5'
    saver = H5SaverLowLevel(backend='h5py')
    saver.init_file(file_name=path, new_file=True)
    det = saver.add_det_group(saver.raw_group, title='Spectrometer', settings_as_xml='<settings/>')
    with DataToExportSaver(saver) as data_saver:
        data_saver.add_data(det, DataToExport('x', data=[DataRaw('a', data=[np.arange(4.)], origin='Spectrometer')]))
    saver.close_file()
    h5 = H5BrowserUtil(backend='h5py')
    h5.init_file(file_name=path, new_file=False, mode='r')
    infos = data_infos(h5.root(), 'plain')
    h5.close_file()
    assert not has_annotations(infos)
    assert mode_names(infos) == ['module'] and set(mode_names()) >= {'concept', 'quantity', 'module'}
    infos[0].attrs[QUANTITY_KIND] = 'qudt:Time'
    assert has_annotations(infos) and set(mode_names(infos)) >= {'concept', 'quantity', 'module'}


def test_summary_tells_if_the_errors_are_saved(tmp_path):
    from pymodaq_data.h5modules.data_saving import DataSaverLoader
    from pymodaq_data.h5modules.representations import node_summary

    def errors_of_first(*data_list):
        saver = H5SaverLowLevel(backend='h5py')
        saver.init_file(file_name=tmp_path / f'errors{len(data_list)}{int(data_list[0].errors is not None)}.h5',
                        new_file=True)
        data_saver = DataSaverLoader(saver)
        group = saver.get_set_group(saver.raw_group, 'Det')
        for dwa in data_list:
            data_saver.add_data(group, dwa)
        node = next(n for n in group.children().values() if n.name == 'Data00')
        errors = node_summary(node).errors
        saver.close_file()
        return errors

    plain = DataRaw('a', data=[np.random.rand(5)])
    with_errors = DataRaw('b', data=[np.random.rand(5)], errors=[np.random.rand(5)])
    assert errors_of_first(plain) is False
    assert errors_of_first(with_errors) is True
    assert errors_of_first(plain, with_errors) is None  # the error nodes are not linked to a data: unknown
    assert 'errors: unknown' in node_summary_text_unknown()


def node_summary_text_unknown():
    from pymodaq_data.summary import DataSummary
    return DataSummary(class_name='DataRaw', name='a', errors=None).to_text()


def test_load_by_concept_with_the_same_label_for_two_concepts(tmp_path):
    dte = DataToExport('test')
    for name, iri in (('first', 'https://x.org/a#Spectrum'), ('second', 'https://x.org/b#Spectrum')):
        dwa = DataRaw(name, data=[np.random.rand(10)], axes=[Axis('x', data=np.arange(10.), index=0)])
        dwa.add_extra_attribute(semantic_iri=iri)
        dte.append(dwa)
    saver = H5SaverLowLevel(backend='h5py')
    path = tmp_path / 'concepts.h5'
    saver.init_file(file_name=path, new_file=True)
    DataToExportSaver(saver).add_data(saver.get_set_group(saver.raw_group, 'Det'), dte)
    saver.close_file()
    with pytest.raises(ValueError, match='several concepts'):
        load_by_concept(path, 'Spectrum')  # the label alone does not tell which one
    loaded = load_by_concept(path, 'https://x.org/b#Spectrum')  # the IRI does
    assert [dwa.name for dwa in loaded] == ['second']


def test_summary_from_attributes_without_errors_attribute_is_unknown():
    from pymodaq_data.summary import DataSummary
    assert DataSummary.from_attributes({'shape': (3,)}).errors is None
    assert DataSummary.from_attributes({'shape': (3,), 'errors': True}).errors is True
    assert DataSummary.from_attributes({'shape': (3,), 'errors': False}).errors is False
