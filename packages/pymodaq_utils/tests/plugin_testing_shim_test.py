import pytest

from pymodaq_utils import plugin_testing


def test_unknown_attribute_raises():
    with pytest.raises(AttributeError, match='no attribute'):
        plugin_testing.does_not_exist


def test_plugin_package_checks_forwarded():
    pytest.importorskip('pymodaq.utils.plugin_testing')
    from pymodaq.utils.plugin_testing import PluginPackageChecks
    with pytest.warns(DeprecationWarning, match='pymodaq.utils.plugin_testing'):
        assert plugin_testing.PluginPackageChecks is PluginPackageChecks
