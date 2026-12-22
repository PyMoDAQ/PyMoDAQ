from types import SimpleNamespace

from pymodaq.extensions.optimizers_base.optimizer import GenericOptimization


def test_optimizer_without_saver_has_no_reporter():
    """A note logged before any saving must not fail on a saver that does not exist yet"""
    optimizer = SimpleNamespace(_module_and_data_saver=None)
    assert GenericOptimization.saving_reporter.fget(optimizer) is None
