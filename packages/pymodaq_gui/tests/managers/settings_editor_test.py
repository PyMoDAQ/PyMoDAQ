import pytest

from pymodaq_gui.parameter import Parameter
from pymodaq_gui.managers.settings.utils import make_editor_widget, _is_valid_limits


@pytest.mark.parametrize('limits, valid', [
    ((0, 10), True), ([0., 10.], True), ((None, 5), True),
    ([1, 2, 3], False), ('abc', False), (5, False), ({'a': 1, 'b': 2}, False), ([0], False),
    (['a', 'b'], False), (None, False),
])
def test_is_valid_limits(limits, valid):
    assert _is_valid_limits(limits) is valid


@pytest.mark.parametrize('ptype, value', [('float', 1.), ('int', 1)])
@pytest.mark.parametrize('limits', [[0, 5, 10], 'abc', 3, {'a': 1, 'b': 2, 'c': 3}])
def test_numeric_editor_with_bad_limits(qtbot, ptype, value, limits):
    param = Parameter.create(name='p', type=ptype, value=value)
    param.opts['limits'] = limits
    widget = make_editor_widget(param)
    qtbot.addWidget(widget)
    assert param.opts['limits'] == limits  # restored
    assert widget.value() == value


def test_numeric_editor_with_good_limits(qtbot):
    param = Parameter.create(name='p', type='float', value=1., limits=(0, 5))
    widget = make_editor_widget(param)
    qtbot.addWidget(widget)
    assert widget.opts['bounds'] == [0, 5]


def test_coerce_limits_numpy_string():
    import numpy as np
    from pymodaq_gui.managers.settings.utils import _coerce_limits
    assert _coerce_limits(str(np.array([3, 65535.]))) == [3., 65535.]
    assert _coerce_limits(np.array([3, 5])) == [3, 5]
    assert _coerce_limits('not limits') == 'not limits'


def test_numeric_editor_with_numpy_string_limits(qtbot):
    param = Parameter.create(name='p', type='float', value=5.)
    param.opts['limits'] = '[3.0000e+00 6.5535e+05]'
    widget = make_editor_widget(param)
    qtbot.addWidget(widget)
    assert [float(b) for b in widget.opts['bounds']] == [3., 655350.]
    assert param.opts['limits'] == '[3.0000e+00 6.5535e+05]'
