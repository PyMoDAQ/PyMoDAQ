"""Tests of the ROIManager of the Dashboard: saving ROIs of the viewers in an entry and restoring them"""
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest
import qt_themes

from pymodaq_data import DataRaw, Axis
from pymodaq_gui.plotting.data_viewers import Viewer1D

from pymodaq_utils.config import GlobalConfig
from pymodaq.utils.managers.roi_manager.roi_manager import ROIManager


config = GlobalConfig()


@pytest.fixture(autouse=True)
def init_qt(qtbot):
    qt_themes.set_theme(
        theme=config('gui', 'style', 'theme')[0],
        style=config('gui', 'style', 'style')[0],
    )
    return qtbot


@pytest.fixture
def viewer(qtbot):
    viewer = Viewer1D()
    viewer.title = 'Viewer1D'
    qtbot.addWidget(viewer.parent)
    viewer.show_data(DataRaw('data', data=[np.random.rand(50)], axes=[Axis('x', data=np.arange(50))]))
    viewer.get_action('do_math').trigger()
    return viewer


@pytest.fixture
def roi_manager(qtbot, viewer, tmp_path, monkeypatch):
    detector = SimpleNamespace(title='Det', viewers=[viewer])
    modules_manager = MagicMock()
    modules_manager.detectors_all = [detector]
    modules_manager.get_mod_from_name.side_effect = lambda name: detector if name == 'Det' else None
    dashboard = SimpleNamespace(modules_manager=modules_manager, experiment_manager=None)

    manager = ROIManager(dashboard=dashboard)
    monkeypatch.setattr(manager, 'get_entry_folder', lambda **kw: tmp_path)
    yield manager
    manager.quit_fun()


def test_save_then_restore_rois(roi_manager, viewer, tmp_path):
    viewer.roi_manager.add_roi_programmatically()
    viewer.roi_manager.add_roi_programmatically()
    names = [roi.param.name() for roi in viewer.roi_manager.ROIs]
    assert len(names) == 2

    path = tmp_path / 'test.rois'
    roi_manager.save_entries(path)
    assert path.stat().st_size > 0

    viewer.roi_manager.clear_settings_slot()
    assert len(viewer.roi_manager.ROIs) == 0

    assert roi_manager._execute_entry(path)
    assert [roi.param.name() for roi in viewer.roi_manager.ROIs] == names


def test_unchecked_roi_is_not_saved(roi_manager, viewer, tmp_path):
    viewer.roi_manager.add_roi_programmatically()
    viewer.roi_manager.add_roi_programmatically()
    roi_manager.update_roi_list()
    roi_list = roi_manager.saved_rois.settings.child('rois')
    value = roi_list.value()
    assert len(value['all_items']) == 2
    roi_list.setValue({'all_items': value['all_items'], 'selected': value['all_items'][:1]})

    viewer.roi_manager.add_roi_programmatically()  # new ROI: checked, the unchecked one stays unchecked
    path = tmp_path / 'test.rois'
    roi_manager.save_entries(path)

    selected = roi_manager.saved_rois.settings['rois']['selected']
    assert [item.split('/')[2] for item in selected] == ['ROI_00', 'ROI_02']


def test_removed_detector_and_viewer_are_skipped(roi_manager, viewer, tmp_path):
    viewer.roi_manager.add_roi_programmatically()
    path = tmp_path / 'test.rois'
    roi_manager.save_entries(path)

    detector = roi_manager.modules_manager.get_mod_from_name('Det')
    # the viewer is removed from its detector
    detector.viewers = []
    roi_manager.save_entries(path)  # nothing raises, the ROI of the removed viewer is not saved
    assert roi_manager.saved_rois.settings['rois']['selected'] == []
    assert roi_manager._execute_entry(path)  # nothing raises either

    # the whole detector is removed from the Dashboard
    roi_manager.modules_manager.get_mod_from_name.side_effect = lambda name: None
    roi_manager.save_entries(path)
    assert roi_manager._execute_entry(path)
