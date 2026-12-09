import numpy as np
import pytest

from pymodaq_data.post_treatment.process_to_scalar import DataProcessorFactory
from pymodaq_data.data import DataRaw, Axis

from pymodaq_utils import math_utils as mutils

Nsigx = 200
Nsigy = 100
Nnav = 10


@pytest.fixture
def processors():
    return DataProcessorFactory()


@pytest.fixture
def signals():
    x = np.linspace(-Nsigx / 2, Nsigx / 2 - 1, Nsigx)
    y = np.linspace(-Nsigy / 2, Nsigy / 2 - 1, Nsigy)
    dat = np.zeros((Nnav, Nsigy, Nsigx))
    for ind in range(Nnav):
        dat[ind] = ind * mutils.gauss2D(x, 10 * (ind - Nnav / 2), 25 / np.sqrt(2),
                                        y, 2 * (ind - Nnav / 2), 10 / np.sqrt(2))
    data = DataRaw('mydata', data=[dat], nav_indexes=(0,),
                   axes=[Axis('nav', data=np.linspace(0, Nnav - 1, Nnav), index=0),
                         Axis('sigy', data=y, index=1),
                         Axis('sigx', data=x, index=2)])
    return dat, data


def test_builders_and_functions(processors):
    assert len(processors.builders) > 0
    assert 'sum' in processors.builders['DataProcessorFactory']
    assert len(processors.functions) > 0
    assert 'sum' in processors.functions


def test_sum_processor_on_cropped_2d_signal(processors, signals):
    dat, data = signals
    new_data = processors.get('sum').operate(data.isig[25:75, 75:125])

    expected = np.sum(dat[:, 25:75, 75:125], axis=(1, 2))
    assert len(new_data) == 1
    assert new_data.data[0].shape == (Nnav,)
    assert new_data.shape == (Nnav,)
    assert new_data.nav_indexes == (0,)
    np.testing.assert_allclose(new_data.data[0], expected)


@pytest.mark.parametrize('name, func', [('mean', np.mean), ('std', np.std),
                                        ('max', np.max), ('min', np.min),
                                        ('sum', np.sum)])
def test_scalar_processors_match_numpy(processors, signals, name, func):
    dat, data = signals
    new_data = processors.get(name).operate(data)
    assert new_data.shape == (Nnav,)
    np.testing.assert_allclose(new_data.data[0], func(dat, axis=(1, 2)))


@pytest.mark.parametrize('name, func', [('argmax', np.argmax), ('argmin', np.argmin)])
def test_argmax_argmin_return_signal_axis_values(processors, signals, name, func):
    dat, data = signals
    x = data.get_axis_from_index(2)[0].get_data()
    y = data.get_axis_from_index(1)[0].get_data()
    new_data = processors.get(name).operate(data)
    flat = func(dat.reshape(Nnav, -1), axis=1)
    iy, ix = np.unravel_index(flat, (Nsigy, Nsigx))
    assert len(new_data) == 2
    np.testing.assert_allclose(new_data.data[0], y[iy])
    np.testing.assert_allclose(new_data.data[1], x[ix])


def test_argmean_argstd_on_1d_signal_without_navigation(processors):
    # with a navigation axis argmean/argstd raise AxisError (np.average on 1D values, 2D weights)
    x = np.linspace(-10, 10, 201)
    dat = np.exp(-(x - 3.) ** 2 / (2 * 2.0 ** 2))
    data = DataRaw('d1', data=[dat], axes=[Axis('x', data=x, index=0)])
    mean = processors.get('argmean').operate(data)
    std = processors.get('argstd').operate(data)
    np.testing.assert_allclose(mean.data[0], [3.], atol=1e-6)
    np.testing.assert_allclose(std.data[0], [2.0], atol=1e-3)
