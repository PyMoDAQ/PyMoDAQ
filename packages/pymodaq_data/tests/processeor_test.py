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
