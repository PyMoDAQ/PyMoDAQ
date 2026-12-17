# -*- coding: utf-8 -*-
"""The name of each extension used in the names of the files it saves (see pymodaq_data.h5modules.file_naming)"""
import pytest

from pymodaq_data.h5modules.file_naming import clean_name
from pymodaq.utils.custom_ext import CustomExt
from pymodaq.extensions import (DAQScan, DAQLogger, Sequencer, RampExtension, DataMixer, BayesianOptimization,
                                AdaptiveOptimisation)


def name_of(klass) -> str:
    """extension_name only depends on the class: no need to build the extension"""
    return CustomExt.extension_name.fget(klass.__new__(klass))


@pytest.mark.parametrize('klass, expected', [
    (DAQScan, 'scanner'),
    (DAQLogger, 'logger'),
    (Sequencer, 'sequencer'),
    (RampExtension, 'ramping'),
    (DataMixer, 'datamixer'),
    (BayesianOptimization, 'bayesianoptimization'),
    (AdaptiveOptimisation, 'adaptivescan'),
])
def test_extension_names(klass, expected):
    assert clean_name(name_of(klass)) == expected


def test_internal_extension_started_as_main():
    """python -m pymodaq.extensions.ramping.ramping puts the class in __main__"""
    Main = type('RampExtension', (RampExtension,), {'__module__': '__main__'})
    Main.__qualname__ = 'RampExtension'
    assert clean_name(name_of(Main)) == 'ramping'


def test_external_extension_without_name():
    class MyExt(CustomExt):
        h5_base_group_name = 'MyData'

    assert name_of(MyExt) == 'MyData'
