# -*- coding: utf-8 -*-
"""
Created the 21/11/2022

@author: Sebastien Weber
"""
import numpy as np
import pytest
from pathlib import Path

from pymodaq_data.h5modules import saving, backends
from pymodaq_data.h5modules.data_saving import (
    DataLoader, AxisSaverLoader, DataSaverLoader, DataToExportSaver,
    DataEnlargeableSaver, DataToExportTimedSaver, SPECIAL_GROUP_NAMES, DataToExportExtendedSaver,
    DataToExportEnlargeableSaver, DataExtendedSaver, DataLoader, BkgSaver, squeeze, DataBundle)
from pymodaq_data.data import (Axis, DataWithAxes, DataSource, DataToExport, DataRaw,
                               DataDim, DataDistribution, Averaging)


LABEL = 'A Label'
UNITS = 'um'
OFFSET = -20.4
SCALING = 0.22
SIZE = 20

UNITS_ALL = ['m', 's', 'W', 'K', '°', '°C', 'um', 'J', 'rpm', '']

DATA = OFFSET + SCALING * np.linspace(0, SIZE-1, SIZE)

DATA0D: np.ndarray = np.array([2.7])
DATA1D: np.ndarray = np.arange(0, 10)
DATA2D: np.ndarray = np.arange(0, 5*6).reshape((5, 6))
DATAND: np.ndarray = np.arange(0, 5 * 6 * 3).reshape((5, 6, 3))


def create_axis_array(size):
    return OFFSET + SCALING * np.linspace(0, size-1, size)


def init_axis(data=None, index=0):
    if data is None:
        data = DATA
    return Axis(label=LABEL, units=UNITS, data=data, index=index)


def init_data(data=None, Ndata=1, axes=(), name='myData') -> DataWithAxes:
    if data is None:
        data = DATA2D
    return DataWithAxes(name, DataSource(0), units='mm', data=[data for ind in range(Ndata)],
                                 axes=axes)


@pytest.fixture()
def init_data_to_export():
    Ndata = 2

    data2D = DataWithAxes(name='mydata2D', data=[DATA2D for _ in range(Ndata)],
                          labels=['mylabel1', 'mylabel2'],
                          source='raw',
                          dim='Data2D', distribution='uniform',
                          units='nm',
                          axes=[Axis(data=create_axis_array(DATA2D.shape[0]),
                                     label='myaxis0', units='J',
                                     index=0),
                                Axis(data=create_axis_array(DATA2D.shape[1]),
                                     label='myaxis1', units='rpm',
                                     index=1)],
                          errors=[np.random.random_sample(DATA2D.shape) for _ in range(Ndata)])

    data1D = DataWithAxes(name='mydata1D', data=[DATA1D for _ in range(Ndata)],
                          labels=['mylabel1', 'mylabel2'],
                          source='raw',
                          units='s',
                          dim='Data1D', distribution='uniform',
                          axes=[Axis(data=create_axis_array(DATA1D.shape[0]),
                                     label='myaxis0', units='',
                                     index=0)],
                          errors=None)

    data0D = DataWithAxes(name='mydata0D', data=[DATA0D for _ in range(Ndata)],
                          labels=['mylabel1', 'mylabel2'],
                          source='raw', dim='Data0D', distribution='uniform',
                          units='um',
                          errors=[np.random.random_sample(DATA0D.shape) for _ in range(Ndata)])

    data0Dbis = DataWithAxes(name='mydata0Dbis', data=[DATA0D for _ in range(Ndata)],
                             labels=['mylabel1bis', 'mylabel2bis'], source='raw', dim='Data0D',
                             units='um',
                             distribution='uniform')

    data_to_export = DataToExport(name='mybigdata', data=[data2D, data0D, data1D, data0Dbis])
    return data_to_export

@pytest.fixture()
def h5saver_swmr(tmp_path):
    """H5SaverLowLevel on a fresh file opened with swmr_mode=True (h5py backend only),
    with flushing on every write so tick_flush's effect is observable immediately."""
    h5saver = saving.H5SaverLowLevel(backend='h5py')
    h5saver.init_file(file_name=tmp_path.joinpath('h5file_swmr.h5'), new_file=True,
                      swmr_mode=True)
    h5saver.set_swmr_flush_interval(1)
    yield h5saver
    h5saver.close_file()


@pytest.fixture()
def create_h5_with_data_to_export(h5saver_lowlevel, init_data_to_export):
    dte = init_data_to_export
    data_saver = DataToExportSaver(h5saver_lowlevel)

    det_group = h5saver_lowlevel.get_set_group(h5saver_lowlevel.raw_group, 'MyDet')
    data_saver.add_data(det_group, dte)
    return h5saver_lowlevel


class TestAxisSaverLoader:

    def test_init(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        axis_saver = AxisSaverLoader(h5saver)
        assert axis_saver.data_type.name == 'axis'

    def test_add_axis(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        axis_saver = AxisSaverLoader(h5saver)
        SIZE = 10
        OFFSET = -5.
        SCALING = 0.2
        INDEX = 5
        LABEL = 'myaxis'
        UNITS = 'ms'
        axis = Axis(label=LABEL, units=UNITS,
                    data=OFFSET + SCALING * np.linspace(0, SIZE-1, SIZE), index=INDEX)

        axis_node = axis_saver.add_axis(h5saver.raw_group, axis)

        attrs = ['label', 'units', 'offset', 'scaling', 'index']
        attrs_values = [LABEL, UNITS, OFFSET, SCALING, INDEX]
        for ind, attr in enumerate(attrs):
            assert attr in axis_node.attrs
            if isinstance(attrs_values[ind], float):
                assert axis_node.attrs[attr] == pytest.approx(attrs_values[ind])
            else:
                assert axis_node.attrs[attr] == attrs_values[ind]
        assert axis_node.read() == pytest.approx(axis.get_data())

    def test_axis_extra_attributes(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        axis_saver = AxisSaverLoader(h5saver)
        axis = Axis('Photon energy', 'eV', data=np.linspace(1.5, 4., 20), index=0,
                    quantity_kind='http://qudt.org/vocab/quantitykind/Energy',
                    unit_iri='http://qudt.org/vocab/unit/EV')
        assert axis.extra_attributes == ['quantity_kind', 'unit_iri']

        axis_node = axis_saver.add_axis(h5saver.raw_group, axis)
        assert axis_node.attrs['quantity_kind'] == axis.quantity_kind
        assert axis_node.attrs['unit_iri'] == axis.unit_iri

        loaded = axis_saver.load_axis(axis_node)
        assert loaded.extra_attributes == ['quantity_kind', 'unit_iri']
        assert loaded.quantity_kind == axis.quantity_kind
        assert loaded.unit_iri == axis.unit_iri
        assert loaded == axis

    def test_axis_without_extra_attributes_has_none_after_loading(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        axis_saver = AxisSaverLoader(h5saver)
        axis = Axis('x', 'ms', data=np.linspace(0, 1, 5), index=0)
        loaded = axis_saver.load_axis(axis_saver.add_axis(h5saver.raw_group, axis))
        assert loaded.extra_attributes == []

    def test_axis_extra_attributes_through_data_saver(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        axis = Axis('wavelength', 'nm', data=np.linspace(400, 700, 30), index=0,
                    quantity_kind='Wavelength')
        dwa = DataRaw('spectrum', data=[np.arange(30.)], axes=[axis])
        group = h5saver.get_set_group(h5saver.raw_group, 'det')
        DataToExportSaver(h5saver).add_data(group, DataToExport('dte', data=[dwa]))
        loaded = DataLoader(h5saver).load_all('/RawData', DataToExport('all'))
        assert loaded[0].axes[0].quantity_kind == 'Wavelength'

    def test_load_axis(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        axis_saver = AxisSaverLoader(h5saver)
        SIZE = 10
        OFFSET = -5.
        SCALING = 0.2
        INDEX = 5
        LABEL = 'myaxis'
        UNITS = 'ms'
        axis = Axis(label=LABEL, units=UNITS,
                    data=OFFSET + SCALING * np.linspace(0, SIZE - 1, SIZE), index=INDEX)

        axis_node = axis_saver.add_axis(h5saver.raw_group, axis)

        axis_back = axis_saver.load_axis(axis_node)
        assert isinstance(axis_back, Axis)
        assert axis_back == axis

    def test_add_multiple_axis(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        axis_saver = AxisSaverLoader(h5saver)
        SIZE = 10
        OFFSET = -5.
        SCALING = 0.2
        LABEL = 'myaxis'

        axes_ini = []
        for ind in range(3):
            axes_ini.append(Axis(label=f'LABEL{ind}', units=UNITS_ALL[ind],
                                 data=OFFSET + SCALING * np.linspace(0, SIZE-1, SIZE),
                                 index=ind))
            axis_node = axis_saver.add_axis(h5saver.raw_group, axes_ini[ind])
            assert axis_node.name == axis_saver._format_node_name(ind)
            assert axis_node.attrs['label'] == f'LABEL{ind}'
            assert axis_node.attrs['index'] == ind
            assert axis_node.attrs['data_type'] == axis_saver.data_type

        axes_out = axis_saver.get_axes(h5saver.raw_group)
        for axis_ini, axis_out in zip(axes_ini, axes_out):
            assert axis_ini == axis_out

        for axis_ini, axis_out in zip(axes_ini, axis_saver.get_axes(axis_node)):
            assert axis_ini == axis_out


class TestDataSaverLoader:
    def test_init(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        data_saver = DataSaverLoader(h5saver)
        assert data_saver.data_type.name == 'data'

    def test_add_data(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        data_saver = DataSaverLoader(h5saver)
        Ndata = 2

        data = DataWithAxes(name='mydata', data=[DATA2D for _ in range(Ndata)], labels=['mylabel1', 'mylabel2'],
                            source='raw',
                            dim='Data2D', distribution='uniform',
                            axes=[Axis(data=create_axis_array(DATA2D.shape[0]), label='myaxis0', units='W',
                                       index=0),
                                  Axis(data=create_axis_array(DATA2D.shape[1]), label='myaxis1', units='°C',
                                       index=1)])

        data_saver.add_data(h5saver.raw_group, data)
        assert len(data_saver.get_axes(h5saver.raw_group)) == Ndata
        for axis_in, axis_out in zip(data.axes, data_saver.get_axes(h5saver.raw_group)):
            assert axis_in == axis_out

    def test_add_data_with_errors(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        data_saver = DataSaverLoader(h5saver)
        Ndata = 2

        errors = [np.random.random_sample(DATA2D.shape) for _ in range(Ndata)]

        data = DataWithAxes(name='mydata', data=[DATA2D for _ in range(Ndata)],
                            labels=['mylabel1', 'mylabel2'],
                            source='raw',
                            units='mm',
                            dim='Data2D', distribution='uniform',
                            axes=[Axis(data=create_axis_array(DATA2D.shape[0]),
                                       label='myaxis0', units='K',
                                       index=0),
                                  Axis(data=create_axis_array(DATA2D.shape[1]),
                                       label='myaxis1', units='s',
                                       index=1)],
                            errors=errors)

        data_saver.add_data(h5saver.raw_group, data)
        assert len(data_saver.get_axes(h5saver.raw_group)) == Ndata
        for axis_in, axis_out in zip(data.axes, data_saver.get_axes(h5saver.raw_group)):
            assert axis_in == axis_out

        assert np.all(errors[0] == data_saver._error_saver.get_node_from_index('/RawData', 0).read())
        assert np.all(errors[1] == data_saver._error_saver.get_node_from_index('/RawData', 1).read())

    def test_load_data(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        data_saver = DataSaverLoader(h5saver)
        Ndata = 2
        errors = [np.random.random_sample(DATA1D.shape) for _ in range(Ndata)]

        data = DataWithAxes(name='mydata', data=[DATA1D for _ in range(Ndata)],
                            labels=['mylabel1', 'mylabel2'],
                            source='raw',
                            units='mm',
                            dim='Data2D', distribution='uniform',
                            axes=[Axis(data=create_axis_array(DATA1D.shape[0]),
                                       label='myaxis0', units='mm',
                                       index=0),
                                 ],
                            errors=errors)
        data_saver.add_data(h5saver.raw_group, data)

        loaded_data = data_saver.load_data(h5saver.get_node('/RawData/Data00'), load_all=True)
        assert len(loaded_data) == 2
        assert loaded_data == data
        assert loaded_data.labels == data.labels
        for ind in range(Ndata):
            assert np.all(loaded_data.errors[ind] == errors[ind])

        loaded_data = data_saver.load_data(h5saver.get_node('/RawData/Data01'), load_all=True)
        assert len(loaded_data) == 2
        assert loaded_data == data
        assert loaded_data.labels == data.labels
        for ind in range(Ndata):
            assert np.all(loaded_data.errors[ind] == errors[ind])

        for INDEX in range(2):
            loaded_data = data_saver.load_data(h5saver.get_node(f'/RawData/Data0{INDEX}'), load_all=False)
            assert len(loaded_data) == 1
            assert loaded_data.labels == [data.labels[INDEX]]
            assert np.allclose(loaded_data.data, data[INDEX])
            assert len(loaded_data.errors) == 1
            assert np.allclose(loaded_data.errors[0], errors[INDEX])

    def test_load_with_bkg(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        data_saver = DataSaverLoader(h5saver)
        bkgSaver = BkgSaver(h5saver)

        axes = [Axis(data=create_axis_array(DATA2D.shape[0]), label='myaxis0', units='mm',
                     index=0),
                Axis(data=create_axis_array(DATA2D.shape[1]), label='myaxis1', units='um',
                     index=1)]

        Ndata = 2
        data = DataWithAxes(name='mydata', data=[DATA2D for _ in range(Ndata)], labels=['mylabel1', 'mylabel2'],
                            source='raw',
                            dim='Data2D', distribution='uniform', axes=axes)
        data_saver.add_data(h5saver.raw_group, data)
        bkgSaver.add_data('/RawData', data)

        loaded_data = data_saver.load_data(h5saver.get_node('/RawData/Data01'), load_all=True, with_bkg=True)
        assert len(loaded_data) == 2
        assert loaded_data.labels == data.labels

        for dat in loaded_data:
            assert np.allclose(dat, np.zeros(dat.shape))

        assert loaded_data == data-data


    def test_extra_attributes_and_timestamping(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        data_saver = DataSaverLoader(h5saver)
        Ndata = 2

        data = DataWithAxes(name='mydata', data=[DATA2D for _ in range(Ndata)],
                            labels=['mylabel1', 'mylabel2'],
                            source='raw',
                            dim='Data2D', distribution='uniform',
                            axes=[Axis(data=create_axis_array(DATA2D.shape[0]),
                                       label='myaxis0', units='s',
                                       index=0),
                                  Axis(data=create_axis_array(DATA2D.shape[1]),
                                       label='myaxis1', units='ms',
                                       index=1)],
                            another_attribute='another_attribute',
                            another_other_attribute=123)

        data_saver.add_data(h5saver.raw_group, data)
        loaded_data = data_saver.load_data(h5saver.get_node('/RawData/Data01'), load_all=True, with_bkg=True)
        assert loaded_data == data
        node = h5saver.get_node('/RawData/Data01')
        assert 'another_attribute' in node.attrs
        assert node.attrs['another_attribute'] == 'another_attribute'
        assert 'another_other_attribute' in node.attrs
        assert node.attrs['another_other_attribute'] == 123

        assert loaded_data.another_attribute == 'another_attribute'
        assert 'another_other_attribute' in node.attrs
        assert loaded_data.another_other_attribute == 123
        assert loaded_data.timestamp == data.timestamp

    def test_averaging(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        data_saver = DataSaverLoader(h5saver)
        Ndata = 2
        WEIGHT = 3

        data = DataWithAxes(name='mydata', data=[DATA2D for _ in range(Ndata)],
                            labels=['mylabel1', 'mylabel2'],
                            source='raw',
                            dim='Data2D', distribution='uniform',
                            axes=[Axis(data=create_axis_array(DATA2D.shape[0]),
                                       label='myaxis0', units='s',
                                       index=0),
                                  Axis(data=create_axis_array(DATA2D.shape[1]),
                                       label='myaxis1', units='ms',
                                       index=1)],
                            another_attribute='another_attribute',
                            another_other_attribute=123)
        data = data.average(data, WEIGHT)

        data_saver.add_data(h5saver.raw_group, data)
        node = h5saver.get_node('/RawData/Data01')
        assert Averaging.AVERAGED in node.attrs
        assert Averaging.N_AVERAGED in node.attrs

        assert node.attrs[Averaging.N_AVERAGED] == WEIGHT + 1
        assert node.attrs[Averaging.AVERAGED]

        loaded_data = data_saver.load_data(h5saver.get_node('/RawData/Data01'), load_all=True, with_bkg=True)

        assert Averaging.AVERAGED in loaded_data.extra_attributes
        assert Averaging.N_AVERAGED in loaded_data.extra_attributes

        assert getattr(loaded_data, Averaging.N_AVERAGED) == WEIGHT + 1
        assert getattr(loaded_data, Averaging.AVERAGED)


class TestBkgSaver:
    def test_load_data(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        bkgSaver = BkgSaver(h5saver)

        axes = [Axis(data=create_axis_array(DATA2D.shape[0]), label='myaxis0', units='ms',
                     index=0),
                Axis(data=create_axis_array(DATA2D.shape[1]), label='myaxis1', units='s',
                     index=1)]

        data_bkg = init_data(DATA2D, axes=axes, name='mykbg')
        bkgSaver.add_data(h5saver.raw_group, data_bkg)

        data_bkg_loaded = bkgSaver.load_data('/RawData/Bkg00')
        assert data_bkg_loaded == data_bkg


class TestDataEnlargeableSaver:
    def test_init(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        data_saver = DataEnlargeableSaver(h5saver)
        assert data_saver.data_type.value == 'EnlData'
        assert data_saver.data_type.name == 'data_enlargeable'

    @pytest.mark.parametrize('Nenl', [1, 2, 3])
    @pytest.mark.parametrize('data_array', [DATA0D, DATA1D, DATA2D])
    def test_add_data(self, h5saver_lowlevel, data_array, Nenl):
        h5saver = h5saver_lowlevel

        Ndata = 2

        axis_values = tuple(np.random.randn(Nenl))
        data_saver = DataEnlargeableSaver(h5saver,
                                          enl_axis_names=['ax' for _ in range(Nenl)],
                                          enl_axis_units=['units' for _ in range(Nenl)])

        data = DataWithAxes(name='mydata', data=[data_array for _ in range(Ndata)],
                            labels=['mylabel1', 'mylabel2'],
                            source='raw', distribution='uniform')
        data.create_missing_axes()

        data_saver.add_data(h5saver.raw_group, data, axis_values=axis_values)

        data_node = h5saver.get_node('/RawData/EnlData00')

        ESHAPE = [1]
        ESHAPE += list(data_array.shape)
        assert data_node.attrs['shape'] == tuple(ESHAPE)
        data_saver.add_data(h5saver.raw_group, data, axis_values=axis_values)
        ESHAPE = [2]
        ESHAPE += list(data_array.shape)
        assert data_node.attrs['shape'] == tuple(ESHAPE)

        dwa_back = data_saver.load_data('/RawData/EnlData00')
        assert dwa_back.inav[0] == data.pop(0)
        assert len(dwa_back.get_nav_axes()) == Nenl
        if Nenl > 0:
            assert len(dwa_back.get_nav_axes()[0]) == 2

    def test_add_data_ndviewer_0D(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        Npts = 11
        Ndata = 1
        data_array_0D = np.linspace(0, 100, Npts)
        axis_array = np.linspace(0, 1, Npts)
        axis_values = Axis('enlaxis', units='s', data=axis_array)
        Nenl=1
        data_saver = DataEnlargeableSaver(h5saver)

        data = DataRaw(name='mynddata', data=[data_array_0D for _ in range(Ndata)],
                       labels=['mylabel1'],
                       nav_indexes=(0,),
                       axes=[axis_values])

        data_saver.add_data(h5saver.raw_group, data)

        dwa_back = data_saver.load_data('/RawData/EnlData00')
        for ind in range(len(data_array_0D)):
            assert dwa_back.inav[ind].data[0][0] == data_array_0D[ind]
        assert dwa_back.get_axis_from_index(dwa_back.nav_indexes[0])[0] == axis_values


        data_saver.add_data(h5saver.raw_group, data)
        dwa_back = data_saver.load_data('/RawData/EnlData00')

        assert len(dwa_back.axes[0]) == 2 * len(axis_array)
        assert dwa_back.size == 2 * len(axis_array)


    def test_add_data_ndviewer_1D(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        Npts_nav = 11
        Npts_sig = 21
        Ndata = 1
        data_array_1D_1D = np.arange(Npts_sig*Npts_nav).reshape((Npts_nav, Npts_sig))
        axis_array_sig = np.linspace(0, 100, Npts_sig)
        axis_array_nav = np.linspace(0, 1, Npts_nav)
        axis_nav = Axis('enlaxis', units='s', data=axis_array_nav, index=0)
        axis_sig = Axis('sigaxis', units='m', data=axis_array_sig, index=1)

        data_saver = DataEnlargeableSaver(h5saver)

        data = DataRaw(name='mynddata', data=[data_array_1D_1D for _ in range(Ndata)],
                       labels=['mylabel1'],
                       nav_indexes=(0,),
                       axes=[axis_nav, axis_sig])

        data_saver.add_data(h5saver.raw_group, data)

        dwa_back = data_saver.load_data('/RawData/EnlData00')
        for ind in range(data_array_1D_1D.shape[0]):
            assert np.allclose(dwa_back.inav[ind].data[0], data_array_1D_1D[ind])
        assert dwa_back.get_axis_from_index(0)[0] == axis_nav
        assert dwa_back.get_axis_from_index(1)[0] == axis_sig

        data_saver.add_data(h5saver.raw_group, data)
        dwa_back = data_saver.load_data('/RawData/EnlData00')

        assert len(dwa_back.get_axis_from_index(0)[0]) == 2 * len(axis_nav)
        assert dwa_back.size == 2 * len(axis_nav) * Npts_sig


class TestDataExtendedSaver:
    def test_init(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        EXT_SHAPE = (5, 10)
        data_saver = DataExtendedSaver(h5saver, EXT_SHAPE)
        assert data_saver.data_type.value == 'Data'
        assert data_saver.data_type.name == 'data'
        assert data_saver.extended_shape == EXT_SHAPE

    def test_add_data(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel

        EXT_SHAPE = (5, 10)
        data_saver = DataExtendedSaver(h5saver, EXT_SHAPE)

        Ndata = 2

        data = DataWithAxes(name='mydata', data=[DATA2D for _ in range(Ndata)],
                            labels=['mylabel1', 'mylabel2'],
                            source='raw',
                            dim='Data2D', distribution='uniform',
                            errors = [np.random.random_sample(DATA2D.shape) for _ in range(Ndata)],
                            axes=[Axis(data=create_axis_array(DATA2D.shape[0]), label='myaxis0',
                                       units='ms',
                                       index=0),
                                  Axis(data=create_axis_array(DATA2D.shape[1]), label='myaxis1',
                                       units='s',
                                       index=1)])
        data_ext_shape = list(EXT_SHAPE)
        data_ext_shape.extend(data.shape)

        INDEXES = [4, 3]
        data_saver.add_data(h5saver.raw_group, data, indexes=INDEXES)
        assert len(data_saver.get_axes(h5saver.raw_group)) == Ndata
        for ind in range(len(data)):
            data_node = h5saver.get_node(f'/RawData/Data0{ind}')
            error_node = h5saver.get_node(f'/RawData/ErrorBar0{ind}')
            assert data_node.attrs['shape'] == tuple(data_ext_shape)
            assert np.all(data_node[tuple(INDEXES)] == pytest.approx(data[ind]))
            assert np.all(error_node[tuple(INDEXES)] == pytest.approx(data.errors[ind]))


    @pytest.mark.parametrize('fill_value,checker', [
        (0.0, lambda a: np.all(a == 0.0)),
        (-1.0, lambda a: np.all(a == -1.0)),
        (np.nan, lambda a: np.all(np.isnan(a))),
    ])
    def test_fill_value(self, h5saver_lowlevel, fill_value, checker):
        """Unwritten scan positions contain fill_value; written position has real data."""
        h5saver = h5saver_lowlevel
        EXT_SHAPE = (5,)
        data_saver = DataExtendedSaver(h5saver, EXT_SHAPE, fill_value=fill_value)

        # Use float64 data so NaN can be stored (integer arrays silently cast NaN to 0)
        data_float = DATA1D.astype(np.float64)
        data = DataWithAxes(name='mydata', data=[data_float],
                            source='raw', dim='Data1D', distribution='uniform',
                            axes=[Axis(data=create_axis_array(data_float.shape[0]),
                                       label='myaxis0', units='ms', index=0)])

        WRITE_INDEX = [2]
        data_saver.add_data(h5saver.raw_group, data, indexes=WRITE_INDEX)

        arr = h5saver.get_node('/RawData/Data00').read()
        assert arr.shape == (EXT_SHAPE[0], data_float.shape[0])
        assert np.allclose(arr[WRITE_INDEX[0]], data_float)
        # All other scan positions should contain fill_value
        other = np.delete(arr, WRITE_INDEX[0], axis=0)
        assert checker(other)

    def test_fill_value_defaults_to_h5saver(self, h5saver_lowlevel):
        """When no fill_value given, DataExtendedSaver inherits h5saver.fill_value."""
        h5saver = h5saver_lowlevel
        h5saver.fill_value = np.nan
        data_saver = DataExtendedSaver(h5saver, (3,))

        # Use float64 data so NaN can be stored
        data_float = DATA1D.astype(np.float64)
        data = DataWithAxes(name='mydata', data=[data_float],
                            source='raw', dim='Data1D', distribution='uniform',
                            axes=[Axis(data=create_axis_array(data_float.shape[0]),
                                       label='ax0', units='ms', index=0)])
        data_saver.add_data(h5saver.raw_group, data, indexes=[0])

        arr = h5saver.get_node('/RawData/Data00').read()
        assert np.all(np.isnan(arr[1]))
        assert np.all(np.isnan(arr[2]))


class TestUnitsAndExtraAttributesInAllSavers:
    """The units and the extra attributes of a DataWithAxes must be written by every saver"""

    @staticmethod
    def _get_data():
        data = DataRaw(name='mydata', data=[DATA0D for _ in range(2)], labels=['mylabel1', 'mylabel2'],
                       units='V', dim='Data0D', distribution='uniform')
        data.add_extra_attribute(semantic_iri='https://example.org/term', another=123)
        return data

    @staticmethod
    def _check_attrs(node):
        assert node.attrs['units'] == 'V'
        assert node.attrs['semantic_iri'] == 'https://example.org/term'
        assert node.attrs['another'] == 123

    def test_simple_saver(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        DataSaverLoader(h5saver).add_data(h5saver.raw_group, self._get_data())
        self._check_attrs(h5saver.get_node('/RawData/Data00'))

    def test_extended_saver(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        data_saver = DataExtendedSaver(h5saver, (5,))
        data = self._get_data()
        data_saver.add_data(h5saver.raw_group, data, (0,))
        self._check_attrs(h5saver.get_node('/RawData/Data00'))
        self._check_attrs(h5saver.get_node('/RawData/Data01'))

    def test_enlargeable_saver(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        data_saver = DataEnlargeableSaver(h5saver)
        data_saver.add_data(h5saver.raw_group, self._get_data(), axis_values=(0.,))
        self._check_attrs(h5saver.get_node('/RawData/EnlData00'))
        self._check_attrs(h5saver.get_node('/RawData/EnlData01'))

    def test_extended_saver_load_back(self, h5saver_lowlevel):
        h5saver = h5saver_lowlevel
        data_saver = DataExtendedSaver(h5saver, (3,))
        data = self._get_data()
        for ind in range(3):
            data_saver.add_data(h5saver.raw_group, data, (ind,))
        loaded = DataLoader(h5saver).load_data('/RawData/Data00', load_all=True)
        assert loaded.units == 'V'
        assert loaded.semantic_iri == 'https://example.org/term'
        assert loaded.another == 123


class TestDataToExportSaver:
    def test_save(self, create_h5_with_data_to_export, init_data_to_export):
        h5saver = create_h5_with_data_to_export
        dte = init_data_to_export
        base = '/RawData/MyDet'

        nodes = {node.path: node for node in h5saver.walk_nodes(base)}
        arrays = {path: node for path, node in nodes.items()
                  if 'data_type' in node.attrs and node.attrs['data_type'] in ('data', 'axis', 'error')}
        # the det group, 3 dim groups, 4 channel groups, 15 arrays (data, axes, errors)
        assert len(nodes) == 1 + 3 + 4 + 15
        assert sorted(arrays) == sorted(
            f'{base}/{dim}/{ch}/{name}' for dim, ch, name in [
                ('Data2D', 'CH00', 'Data00'), ('Data2D', 'CH00', 'Data01'),
                ('Data2D', 'CH00', 'Axis00'), ('Data2D', 'CH00', 'Axis01'),
                ('Data2D', 'CH00', 'ErrorBar00'), ('Data2D', 'CH00', 'ErrorBar01'),
                ('Data1D', 'CH00', 'Data00'), ('Data1D', 'CH00', 'Data01'),
                ('Data1D', 'CH00', 'Axis00'),
                ('Data0D', 'CH00', 'Data00'), ('Data0D', 'CH00', 'Data01'),
                ('Data0D', 'CH00', 'ErrorBar00'), ('Data0D', 'CH00', 'ErrorBar01'),
                ('Data0D', 'CH01', 'Data00'), ('Data0D', 'CH01', 'Data01')])

        dwa2d = dte.get_data_from_name('mydata2D')
        dwa1d = dte.get_data_from_name('mydata1D')
        dwa0d = dte.get_data_from_name('mydata0D')
        for ind in range(2):
            node = h5saver.get_node(f'{base}/Data2D/CH00/Data0{ind}')
            assert node.attrs['shape'] == DATA2D.shape
            assert np.array_equal(node.read(), DATA2D)
            err = h5saver.get_node(f'{base}/Data2D/CH00/ErrorBar0{ind}')
            assert err.attrs['shape'] == DATA2D.shape
            assert np.allclose(err.read(), dwa2d.errors[ind])

            node = h5saver.get_node(f'{base}/Data1D/CH00/Data0{ind}')
            assert node.attrs['shape'] == DATA1D.shape
            assert np.array_equal(node.read(), DATA1D)

            node = h5saver.get_node(f'{base}/Data0D/CH00/Data0{ind}')
            assert node.attrs['shape'] == (1,)
            assert np.allclose(node.read(), DATA0D)
            err = h5saver.get_node(f'{base}/Data0D/CH00/ErrorBar0{ind}')
            assert np.allclose(err.read(), dwa0d.errors[ind])

            node = h5saver.get_node(f'{base}/Data0D/CH01/Data0{ind}')
            assert np.allclose(node.read(), DATA0D)

        for ind, axis in enumerate(dwa2d.axes):
            node = h5saver.get_node(f'{base}/Data2D/CH00/Axis0{ind}')
            assert np.allclose(node.read(), axis.get_data())
        assert np.allclose(h5saver.get_node(f'{base}/Data1D/CH00/Axis00').read(),
                           dwa1d.axes[0].get_data())


class TestDataToExportSaverSettings:
    """settings_as_xml of add_data is deprecated and ignored (issue #1489): nothing is written,
    neither on the group nor on the data arrays (it used to land there as 'settings]')"""

    SETTINGS = '<settings>some xml</settings>'

    @staticmethod
    def _data_nodes(h5saver, where):
        return [node for node in h5saver.walk_nodes(where)
                if 'data_type' in node.attrs and
                node.attrs['data_type'] in ('data', 'Data', 'data_enlargeable', 'EnlData')]

    @pytest.mark.parametrize('saver_kind', ['plain', 'enlargeable', 'timed', 'extended', 'bundle'])
    def test_settings_deprecated_and_ignored(self, h5saver_lowlevel, init_data_to_export, saver_kind):
        h5saver = h5saver_lowlevel
        det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')
        with pytest.warns(DeprecationWarning, match='settings_as_xml'):
            if saver_kind == 'plain':
                DataToExportSaver(h5saver).add_data(det_group, init_data_to_export,
                                                    settings_as_xml=self.SETTINGS)
            elif saver_kind == 'enlargeable':
                DataToExportEnlargeableSaver(h5saver).add_data(det_group, init_data_to_export,
                                                               axis_values=[1.],
                                                               settings_as_xml=self.SETTINGS)
            elif saver_kind == 'timed':
                DataToExportTimedSaver(h5saver).add_data(det_group, init_data_to_export,
                                                         settings_as_xml=self.SETTINGS)
            elif saver_kind == 'extended':
                DataToExportExtendedSaver(h5saver, extended_shape=(3,)).add_data(
                    det_group, init_data_to_export, indexes=(0,), settings_as_xml=self.SETTINGS)
            else:
                DataToExportSaver(h5saver).add_data_bundle(
                    DataBundle(dte=init_data_to_export, node=det_group, settings=self.SETTINGS))

        assert 'settings' not in h5saver.get_node(det_group).attrs.attrs_name
        data_nodes = self._data_nodes(h5saver, det_group)
        assert len(data_nodes) > 0
        for node in data_nodes:
            assert 'settings]' not in node.attrs.attrs_name
            assert 'settings' not in node.attrs.attrs_name

    def test_module_settings_untouched(self, h5saver_lowlevel, init_data_to_export):
        h5saver = h5saver_lowlevel
        det_group = h5saver.add_det_group(h5saver.raw_group, title='MyDet',
                                          settings_as_xml='<All_settings/>')
        with pytest.warns(DeprecationWarning):
            DataToExportSaver(h5saver).add_data(det_group, init_data_to_export,
                                                settings_as_xml=self.SETTINGS)
        assert h5saver.get_node(det_group).attrs['settings'] == '<All_settings/>'

    def test_no_warning_without_settings(self, h5saver_lowlevel, init_data_to_export, recwarn):
        h5saver = h5saver_lowlevel
        det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')
        DataToExportSaver(h5saver).add_data(det_group, init_data_to_export)
        assert not [w for w in recwarn if issubclass(w.category, DeprecationWarning)
                    and 'settings_as_xml' in str(w.message)]


class TestDataToExportEnlargeableSaver:

    def test_save(self, h5saver_lowlevel, init_data_to_export):
        h5saver = h5saver_lowlevel
        data_to_export = init_data_to_export
        det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')

        data_saver = DataToExportEnlargeableSaver(h5saver)

        Nadd_data = 2
        for ind in range(Nadd_data):
            data_saver.add_data(det_group, data_to_export, axis_value=27.)

        for node in h5saver.walk_nodes('/'):
            if 'shape' in node.attrs and node.name != 'Logger' and 'data' in node.attrs['data_type']:
                assert node.attrs['shape'][0] == Nadd_data

        data_saver.add_data(det_group, data_to_export, axis_value=72.)
        for node in h5saver.walk_nodes('/'):
            if 'shape' in node.attrs and node.name != 'Logger' and 'data' in node.attrs['data_type']:
                assert node.attrs['shape'][0] == Nadd_data + 1

    @pytest.mark.parametrize('data_array', [DATA0D, DATA1D, DATA2D])
    @pytest.mark.parametrize('Nenl', [1, 2, 3])
    def test_spread_data(self, h5saver_lowlevel, Nenl, data_array):
        h5saver = h5saver_lowlevel

        dte_saver = DataToExportEnlargeableSaver(h5saver,
                                                 enl_axis_names=['ax' for _ in range(Nenl)],
                                                 enl_axis_units=['units' for _ in range(Nenl)],
                                                 )
        dte_loader = DataLoader(h5saver)

        axis_values = list(np.random.randn(Nenl))

        dwa = DataRaw('dwa', data=[data_array],
                      distribution=DataDistribution.spread)
        dwa.create_missing_axes()

        dte = DataToExport('dte', data=[dwa])
        dte_saver.add_data(h5saver.raw_group, data=dte, axis_values=axis_values)

        data_loaded = dte_loader.load_data(
            f'/RawData/{DataDim.from_data_array(data_array).name}/CH00/EnlData00')
        assert data_loaded.inav[0] == dwa


class TestDataToExportTimedSaver:
    def test_save(self, h5saver_lowlevel, init_data_to_export):
        h5saver = h5saver_lowlevel
        data_to_export = init_data_to_export
        det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')

        data_saver = DataToExportTimedSaver(h5saver)
        Nadd_data = 2
        for ind in range(Nadd_data):
            data_saver.add_data(det_group, data_to_export)

        for node in h5saver.walk_nodes('/'):
            if 'shape' in node.attrs and node.name != 'Logger' and 'data' in node.attrs['data_type']:
                assert node.attrs['shape'][0] == Nadd_data

        data_saver.add_data(det_group, data_to_export)
        for node in h5saver.walk_nodes('/'):
            if 'shape' in node.attrs and node.name != 'Logger' and 'data' in node.attrs['data_type']:
                assert node.attrs['shape'][0] == Nadd_data + 1


class TestDataToExportExtendedSaver:
    def test_save(self, h5saver_lowlevel, init_data_to_export):
        h5saver = h5saver_lowlevel
        data_to_export = init_data_to_export
        det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')

        EXT_SHAPE = (5, 10)
        nav_axes = []
        nav_axes.append(Axis('navaxis0', '', data=np.linspace(0, EXT_SHAPE[0]-1, EXT_SHAPE[0]), index=0))
        nav_axes.append(Axis('navaxis1', '', data=np.linspace(0, EXT_SHAPE[1] - 1, EXT_SHAPE[1]), index=1))

        data_saver = DataToExportExtendedSaver(h5saver, extended_shape=EXT_SHAPE)

        INDEXES = [4, 3]
        data_saver.add_nav_axes(det_group, nav_axes)
        data_saver.add_data(det_group, data_to_export, INDEXES)

        base = '/RawData/MyDet'
        nodes = {node.path: node for node in h5saver.walk_nodes(base)}
        arrays = {path: node for path, node in nodes.items()
                  if 'data_type' in node.attrs and node.attrs['data_type'] in ('data', 'axis', 'error')}
        # det group + NavAxes + 3 dim groups + 4 channel groups + 2 nav axes + 15 data/axis/error arrays
        assert len(nodes) == 1 + 1 + 3 + 4 + 2 + 15
        assert len(arrays) == 2 + 15

        for ind, axis in enumerate(nav_axes):
            node = h5saver.get_node(f'{base}/NavAxes/Axis0{ind}')
            assert node.attrs['shape'] == (EXT_SHAPE[ind],)
            assert np.array_equal(node.read(), axis.get_data())

        # shape of every data/error array is the extended shape + the shape of the saved data
        expected = {'Data2D/CH00': DATA2D.shape, 'Data1D/CH00': DATA1D.shape,
                    'Data0D/CH00': (), 'Data0D/CH01': ()}
        n_checked = 0
        for group, data_shape in expected.items():
            for node in [n for n in arrays.values()
                         if n.path.startswith(f'{base}/{group}/')
                         and n.attrs['data_type'] in ('data', 'error')]:
                assert node.attrs['shape'] == EXT_SHAPE + data_shape
                n_checked += 1
        assert n_checked == 12  # 2D data+err (4), 1D data (2), 0D CH00 data+err (4), 0D CH01 data (2)

        for ind in range(2):
            arr = h5saver.get_node(f'{base}/Data2D/CH00/Data0{ind}').read()
            assert np.array_equal(arr[tuple(INDEXES)], DATA2D)
            err = h5saver.get_node(f'{base}/Data2D/CH00/ErrorBar0{ind}').read()
            assert np.allclose(err[tuple(INDEXES)], data_to_export.get_data_from_name('mydata2D').errors[ind])
            arr = h5saver.get_node(f'{base}/Data1D/CH00/Data0{ind}').read()
            assert np.array_equal(arr[tuple(INDEXES)], DATA1D)
            arr = h5saver.get_node(f'{base}/Data0D/CH00/Data0{ind}').read()
            assert np.allclose(arr[tuple(INDEXES)], DATA0D)
            arr = h5saver.get_node(f'{base}/Data0D/CH01/Data0{ind}').read()
            assert np.allclose(arr[tuple(INDEXES)], DATA0D)

    def test_fill_value_nan_unwritten_positions(self, h5saver_lowlevel):
        """NaN fill: positions not yet written contain NaN; written position has real data."""
        h5saver = h5saver_lowlevel
        det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')

        # Use float64 data so NaN can be stored (integer arrays silently cast NaN to 0)
        data_float = DATA1D.astype(np.float64)
        data_to_export = DataToExport(name='mydata', data=[
            DataWithAxes(name='mydata1D', data=[data_float],
                         source='raw', dim='Data1D', distribution='uniform',
                         axes=[Axis(data=create_axis_array(data_float.shape[0]),
                                    label='ax0', units='ms', index=0)]),
        ])

        EXT_SHAPE = (4, 3)
        data_saver = DataToExportExtendedSaver(h5saver, extended_shape=EXT_SHAPE,
                                               fill_value=np.nan)
        INDEXES = [1, 2]
        data_saver.add_data(det_group, data_to_export, INDEXES)

        for node in h5saver.walk_nodes('/RawData/MyDet'):
            if 'data_type' not in node.attrs:
                continue
            if node.attrs['data_type'] not in ('data', 'Data'):
                continue
            arr = node.read()
            # written position should be finite
            assert np.all(np.isfinite(arr[tuple(INDEXES)]))
            # a different position should be NaN
            other_idx = (0, 0)
            assert np.all(np.isnan(arr[other_idx]))


    def test_average_dimension(self, h5saver_lowlevel):
        """As used by the DAQ_Scan with Naverage > 1: the first extended dimension is the averaging one"""
        h5saver = h5saver_lowlevel
        det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')
        NAVERAGE, NSTEPS = 3, 4
        EXT_SHAPE = (NAVERAGE, NSTEPS)
        nav_axes = [Axis('Average', '', data=np.arange(NAVERAGE, dtype=float), index=0),
                    Axis('scan', 'm', data=np.arange(NSTEPS, dtype=float), index=1)]
        data_to_export = DataToExport(name='mydata', data=[
            DataWithAxes(name='mydata0D', data=[np.array([5.])], source='raw', dim='Data0D',
                         distribution='uniform')])
        data_saver = DataToExportExtendedSaver(h5saver, extended_shape=EXT_SHAPE, fill_value=np.nan)

        data_saver.add_nav_axes(det_group, nav_axes)
        data_saver.add_data(det_group, data_to_export, [NAVERAGE - 1, NSTEPS - 1])

        arrays = [node.read() for node in h5saver.walk_nodes('/RawData/MyDet')
                  if node.attrs.get('data_type') in ('data', 'Data') and node.name != 'Logger']
        assert len(arrays) == 1
        assert arrays[0].shape[:2] == EXT_SHAPE
        assert np.all(arrays[0][NAVERAGE - 1, NSTEPS - 1] == 5.)
        assert np.all(np.isnan(arrays[0][0, 0]))

        # an index without the averaging one does not match the declared shape
        with pytest.raises(IndexError):
            data_saver.add_data(det_group, data_to_export, [NSTEPS - 1])


class TestDataLoader:
    def test_load_normal_data(self, create_h5_with_data_to_export):
        h5saver = create_h5_with_data_to_export
        data_loader = DataLoader(create_h5_with_data_to_export)

        data_loaded = data_loader.load_data(h5saver.get_node('/RawData/MyDet/Data2D/CH00/Data00'))
        assert len(data_loaded) == 1
        for ind in range(len(data_loaded)):
            assert np.all(data_loaded[ind] == pytest.approx(DATA2D))

    def test_load_one_node(self, create_h5_with_data_to_export):
        h5saver = create_h5_with_data_to_export
        data_loader = DataLoader(h5saver)

        data_loaded = data_loader.load_data(h5saver.get_node('/RawData/MyDet/Data2D/CH00/Data00'))
        assert len(data_loaded) == 1

        data_loaded = data_loader.load_data(h5saver.get_node('/RawData/MyDet/Data2D/CH00/Data01'), load_all=True)
        assert len(data_loaded) == 2

    def test_load_normal_data_with_bkg(self, h5saver_lowlevel, init_data_to_export):
        h5saver = h5saver_lowlevel
        data_to_export = init_data_to_export
        data_loader = DataLoader(h5saver)

        data_saver = DataToExportSaver(h5saver)
        det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')

        data_saver.add_data(det_group, data_to_export)
        data_saver.add_bkg(det_group, data_to_export)

        data_loaded = data_loader.load_data(h5saver.get_node('/RawData/MyDet/Data2D/CH00/Data00'), with_bkg=True)
        for ind in range(len(data_loaded)):
            assert np.all(data_loaded[ind] == pytest.approx(0 * DATA2D))

    @staticmethod
    def _scan_with_one_more(h5saver, ahead):
        """Three scan points saved, then one more of the data or of the navigation axis only: what a reader sees
        while the writer is between the two appends of a point (the data first, then the axis value)"""
        saver = DataToExportEnlargeableSaver(h5saver, enl_axis_names=['nav'], enl_axis_units=['mm'])
        group = h5saver.get_set_group(h5saver.raw_group, 'Scan')
        for ind in range(3):
            dte = DataToExport('scan', data=[
                DataWithAxes('det0D', source='raw', data=[np.array([float(ind)])]),
                DataWithAxes('det1D', source='raw', data=[np.arange(4.) + ind], errors=[np.full(4, 0.1)],
                             axes=[Axis('signal', units='nm', data=np.linspace(400, 700, 4), index=0)])])
            saver.add_data(group, dte, axis_values=[0.5 * ind])
        data_nodes = [node for node in h5saver.walk_nodes(group)
                      if node.attrs.to_dict().get('data_type') == 'data_enlargeable']
        nav_node = [node for node in h5saver.walk_nodes(group)
                    if node.attrs.to_dict().get('data_type') == 'axis' and node.attrs['label'] == 'nav'][0]
        if ahead == 'data':  # the data, and its error bars when it has some
            for node in [node for node in h5saver.walk_nodes(group)
                         if node.attrs.to_dict().get('data_type') in ('data_enlargeable', 'error')]:
                node.append(np.zeros((1, *node.read().shape[1:])) if node.read().ndim > 1 else np.array([3.]))
        else:
            nav_node.append(np.array([1.5]), expand=False)
        return data_nodes

    @pytest.mark.parametrize('ahead', ['data', 'axis'])
    def test_a_scan_read_while_written_loads_its_complete_points(self, h5saver_lowlevel, ahead):
        data_loader = DataLoader(h5saver_lowlevel)
        for node in self._scan_with_one_more(h5saver_lowlevel, ahead):
            dwa = data_loader.load_data(node)
            nav = dwa.get_axis_from_index(dwa.nav_indexes[0])[0]
            assert dwa.shape[dwa.nav_indexes[0]] == 3 and dwa.source == DataSource.raw
            assert nav.get_data() == pytest.approx([0., 0.5, 1.])
            if dwa.name == 'det1D':
                assert dwa.errors[0].shape == dwa.data[0].shape
            assert dwa.data[0][:3, ...] == pytest.approx(np.array([[ind] if dwa.name == 'det0D' else
                                                                    np.arange(4.) + ind for ind in range(3)]).squeeze())

    def test_load_enlargeable_data(self, h5saver_lowlevel, init_data_to_export):
        h5saver = h5saver_lowlevel
        data_to_export = init_data_to_export
        data_loader = DataLoader(h5saver)

        data_saver = DataToExportTimedSaver(h5saver)
        det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')

        Nadd_data = 3
        for ind in range(Nadd_data):
            data_saver.add_data(det_group, data_to_export)

        assert data_loader.get_nav_group('/RawData/MyDet/Data2D/CH00/EnlData00') == \
               h5saver.get_node(f'/RawData/MyDet/{SPECIAL_GROUP_NAMES["nav_axes"]}')
        nav_axis_node = h5saver.get_node('/RawData/MyDet/NavAxes/Axis00')
        assert nav_axis_node.attrs['shape'] == (Nadd_data,)
        assert nav_axis_node.attrs['index'] == 0

        data_loaded = data_loader.load_data('/RawData/MyDet/Data2D/CH00/EnlData00')
        for ind in range(len(data_loaded)):
            assert np.all(data_loaded[ind][0] == pytest.approx(DATA2D))
            assert np.all(data_loaded[ind][1] == pytest.approx(DATA2D))

    def test_load_all(self, h5saver_lowlevel, init_data_to_export):
        h5saver = h5saver_lowlevel
        data_to_export = init_data_to_export
        data_loader = DataLoader(h5saver)

        data_saver = DataToExportSaver(h5saver)
        det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')

        data_saver.add_data(det_group, data_to_export)
        data_saver.add_bkg(det_group, data_to_export)
        data_all = DataToExport('All')
        data_loader.load_all('/RawData', data_all, with_bkg=True)
        assert len(data_all) == 4

        for dwa in data_all:
            assert len(dwa) == 2
            for data_array in dwa:
                assert np.allclose(data_array, np.zeros(data_array.shape))

    def test_load_data_from_axis_node(self, h5saver_lowlevel):
        """This is what happens in the h5browser to display axes in the viewers"""
        h5saver = h5saver_lowlevel
        data_loader = DataLoader(h5saver)

        axis_saver = AxisSaverLoader(h5saver)
        SIZE = 10
        OFFSET = -5.
        SCALING = 0.2
        INDEX = 5
        LABEL = 'myaxis'
        UNITS = 'ms'
        axis = Axis(label=LABEL, units=UNITS,
                    data=OFFSET + SCALING * np.linspace(0, SIZE - 1, SIZE), index=INDEX)

        axis_node = axis_saver.add_axis(h5saver.raw_group, axis)

        dwa = data_loader.load_data(axis_node.path)

        assert np.allclose(dwa[0], axis.get_data())
        assert dwa.name == LABEL
        #missing handling units?

        assert dwa.axes[0].label == LABEL  # should not be that as the retrieved axis label of an
        # axis node from this type of loading should be 'index'
        assert dwa.axes[0].units == UNITS  # should not be that as the retrieved axis units of an
        # axis node from this type of loading should be ''

    def test_load_data_from_name_origin(self, h5saver_lowlevel, init_data_to_export):
        h5saver = h5saver_lowlevel
        dte = init_data_to_export

        with DataToExportSaver(h5saver) as data_saver:
            det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')
            data_saver.add_data(det_group, dte)

            with DataLoader(h5saver) as data_loader:
                for dwa in dte:
                    dwa_loaded = data_loader.load_data_from_name_origin(
                        name=dwa.name, origin=dwa.origin,
                    )
                    assert dwa_loaded == dwa

                with pytest.raises(NameError):
                    dwa_loaded = data_loader.load_data_from_name_origin(
                        name='aunknown name', origin='and_origin',
                    )

    def test_load_data_from_name_origin_optional_and_all_matches(self, h5saver_lowlevel, init_data_to_export, caplog):
        h5saver = h5saver_lowlevel
        dte = init_data_to_export

        with DataToExportSaver(h5saver) as data_saver:
            det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')
            data_saver.add_data(det_group, dte)

            with DataLoader(h5saver) as data_loader:
                # name only, origin only
                dwa = data_loader.load_data_from_name_origin(name='mydata1D')
                assert dwa.name == 'mydata1D'

                # origin only: all the data of the origin, each loaded once with all its channels
                loaded = data_loader.load_data_from_name_origin(origin=dte[0].origin, all_matches=True)
                assert isinstance(loaded, DataToExport)
                assert sorted(d.name for d in loaded) == sorted(d.name for d in dte)
                for d in loaded:
                    assert d == dte.get_data_from_name(d.name)

                # several matches without all_matches: the search stops at the first one (no warning, it is expected)
                first = data_loader.load_data_from_name_origin(origin=dte[0].origin)
                assert isinstance(first, DataWithAxes)
                assert data_loader._find_data_nodes(None, dte[0].origin, '/', first_only=True) == \
                    data_loader._find_data_nodes(None, dte[0].origin)[:1]

                # an empty origin is kept (not replaced by the name of the container)
                for d in loaded:
                    assert d.origin == dte[0].origin
                # nothing matching
                assert len(data_loader.load_data_from_name_origin('nope', all_matches=True)) == 0
                with pytest.raises(NameError):
                    data_loader.load_data_from_name_origin('nope')

                # the explicit functions: one DataWithAxes, or always a DataToExport (empty if nothing matches)
                dwa = data_loader.load_dwa_from_name_origin('mydata1D', dte[0].origin)
                assert isinstance(dwa, DataWithAxes) and dwa.name == 'mydata1D'
                with pytest.raises(NameError):
                    data_loader.load_dwa_from_name_origin('nope')
                every = data_loader.load_dte_from_name_origin()  # the whole file by default
                assert sorted(d.name for d in every) == sorted(d.name for d in dte)
                one = data_loader.load_dte_from_name_origin('mydata1D')
                assert isinstance(one, DataToExport) and len(one) == 1
                none = data_loader.load_dte_from_name_origin('nope')
                assert isinstance(none, DataToExport) and len(none) == 0


@pytest.mark.skipif('h5py' not in backends.backends_available,
                    reason='SWMR is only supported with the h5py backend')
class TestSWMRActivation:
    """DataToExportEnlargeableSaver/TimedSaver/ExtendedSaver must actually turn on
    SWMR writer mode (via the shared _activate_swmr_and_tick_flush) once their file
    was opened with swmr_mode=True, not just leave it 'prepared' - otherwise a
    concurrent reader opening the file in SWMR mode sees nothing, and periodic
    flushing (tick_flush) never kicks in since it no-ops while SWMR is inactive."""

    def test_enlargeable_saver_activates_swmr(self, h5saver_swmr, init_data_to_export):
        h5saver = h5saver_swmr
        assert not h5saver.is_swmr_active

        det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')
        data_saver = DataToExportEnlargeableSaver(h5saver)
        data_saver.add_data(det_group, init_data_to_export, axis_value=1.)

        assert h5saver.is_swmr_active

    def test_timed_saver_activates_swmr(self, h5saver_swmr, init_data_to_export):
        h5saver = h5saver_swmr
        assert not h5saver.is_swmr_active

        det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')
        data_saver = DataToExportTimedSaver(h5saver)
        data_saver.add_data(det_group, init_data_to_export)

        assert h5saver.is_swmr_active

    def test_extended_saver_activates_swmr(self, h5saver_swmr, init_data_to_export):
        h5saver = h5saver_swmr
        assert not h5saver.is_swmr_active

        det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')
        data_saver = DataToExportExtendedSaver(h5saver, extended_shape=(5,))
        data_saver.add_data(det_group, init_data_to_export, indexes=(0,))

        assert h5saver.is_swmr_active

    def test_not_activated_without_swmr_mode(self, h5saver_lowlevel, init_data_to_export):
        """A file not opened with swmr_mode=True must stay untouched: no attempt to
        enable_swmr (which would raise), tick_flush stays a no-op."""
        h5saver = h5saver_lowlevel
        det_group = h5saver.get_set_group(h5saver.raw_group, 'MyDet')
        data_saver = DataToExportEnlargeableSaver(h5saver)
        data_saver.add_data(det_group, init_data_to_export, axis_value=1.)

        assert not h5saver.is_swmr_active

class TestLoaderOpensTheFileGiven:
    def test_missing_file_is_not_created(self, tmp_path):
        missing = tmp_path / 'missing.h5'
        with pytest.raises(FileNotFoundError):
            DataLoader(missing)
        assert not missing.exists()
        with pytest.raises(FileNotFoundError):
            DataLoader(str(tmp_path / 'missing.hdf5'))
        assert list(tmp_path.iterdir()) == []

    def test_file_with_another_extension_is_not_replaced_by_its_h5_sibling(self, tmp_path):
        data = DataRaw('spec', data=[np.arange(4.)], axes=[Axis('x', data=np.arange(4.))])
        for name, value in (('run.h5', 1.), ('other.h5', 2.)):
            saver = saving.H5SaverLowLevel(backend='h5py')
            saver.init_file(file_name=tmp_path / name, new_file=True)
            dwa = data.deepcopy()
            dwa.data = [np.full(4, value)]
            DataSaverLoader(saver).add_data(saver.raw_group, dwa)
            saver.close_file()
        (tmp_path / 'other.h5').rename(tmp_path / 'run.hdf5')  # next to run.h5, with other data
        with DataLoader(tmp_path / 'run.hdf5') as loader:
            assert loader.load_dwa_from_name_origin('spec').data[0][0] == 2.
        with DataLoader(tmp_path / 'run.h5') as loader:
            assert loader.load_dwa_from_name_origin('spec').data[0][0] == 1.
