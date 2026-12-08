import warnings

import pytest

from pymodaq_utils import plugin_testing


def test_unknown_attribute_raises():
    with pytest.raises(AttributeError, match='no attribute'):
        plugin_testing.does_not_exist


def test_plugin_package_checks_forwarded():
    pytest.importorskip('pymodaq.utils.plugin_testing')
    from pymodaq.utils.plugin_testing import PluginPackageChecks
    with warnings.catch_warnings(record=True):
        warnings.simplefilter('always')
        assert plugin_testing.PluginPackageChecks is PluginPackageChecks
