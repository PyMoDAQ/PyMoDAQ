import numpy as np

from pymodaq_gui.parameter import Parameter
from pymodaq_gui.parameter import ioxml


def test_numpy_limits_roundtrip():
    param = Parameter.create(name='p', type='float', value=5.)
    param.opts['limits'] = np.array([3., 65535.])
    xml = ioxml.parameter_to_xml_string(param)
    restored = ioxml.XML_string_to_parameter(xml)[0]
    assert list(restored['limits']) == [3., 65535.]
