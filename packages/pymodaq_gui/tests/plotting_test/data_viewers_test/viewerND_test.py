import numpy as np
import pytest

from qtpy import QtWidgets
from pymodaq_gui.plotting.data_viewers import ViewerND, ViewerError

from pymodaq_data import data as data_mod
from pymodaq_utils import math_utils as mutils


@pytest.fixture
def init_viewernd(qtbot):
    widget = QtWidgets.QWidget()
    prog = ViewerND(widget)
    qtbot.addWidget(widget)
    widget.show()
    yield prog
    widget.close()


class TestSpread:
    """Spread data: the navigator shows the spread points, the signal viewer the data at the selected point"""

    def test_linear_spread(self, init_viewernd):
        """Points on a line cannot be triangulated: the navigator falls back to 1D, along the point index"""
        viewer = init_viewernd
        xaxis = data_mod.Axis(label='xaxis', data=np.array([0., 1, 2]), index=0, spread_order=0)
        yaxis = data_mod.Axis(label='yaxis', data=np.array([0., 1, 2]), index=0, spread_order=1)
        data_spread = data_mod.DataRaw(name='spread', distribution=data_mod.DataDistribution['spread'],
                                       data=[np.array([10, 12, 8])], nav_indexes=(0,), axes=[xaxis, yaxis])

        viewer.show_data(data_spread)

        assert not viewer.data_displayer.triangulation
        assert viewer.navigator1D.parent.isVisible() and not viewer.navigator2D.parent.isVisible()
        assert viewer.navigator1D._raw_data.shape == (3,)
        assert viewer.viewer0D.parent.isVisible()  # a 0D signal at each spread point

    def test_navigator_of_spread_images(self, init_viewernd):
        """Images saved one after the other (continuous saving) are spread along their navigation axis: the
        navigator shows the signal ROI's mean at each point as soon as the data are shown"""
        viewer = init_viewernd
        n_steps = 5
        axes = [data_mod.Axis('time', 's', data=np.linspace(10., 14., n_steps), index=0, spread_order=0),
                data_mod.Axis('y', data=np.arange(8.), index=1),
                data_mod.Axis('x', data=np.arange(16.), index=2)]
        data = data_mod.DataRaw('images', data=[np.stack([np.full((8, 16), float(step)) for step in range(n_steps)])],
                                axes=axes, nav_indexes=(0,), distribution='spread')
        viewer.show_data(data)

        navigator_data = viewer.navigator1D._raw_data
        assert navigator_data is not None
        assert np.allclose(navigator_data.data[0], np.arange(n_steps))
        # the crosshair of the navigator is on the data (time stamps), not at its default position 0
        assert 10. <= viewer.navigator1D.crosshair.get_positions()[0] <= 14.

    def test_2D_spread_1D_signal(self, init_viewernd):
        viewer = init_viewernd
        rng = np.random.default_rng(0)
        n_points = 200
        param = np.linspace(1, 10, 10)
        x_axis_array = rng.integers(-20, 50, size=n_points)
        y_axis_array = rng.integers(20, 40, size=n_points)
        x_axis = data_mod.Axis('xaxis', 'm', data=x_axis_array, index=0, spread_order=0)
        y_axis = data_mod.Axis('yaxis', 'm', data=y_axis_array, index=0, spread_order=1)
        param_axis = data_mod.Axis('Param', 'eV', data=param, index=1)
        # at each spread point, a 1D signal over Param: a 2D gaussian whose centre moves with Param
        data_array = np.array([[mutils.gauss2D(x, 10 + p, 15, y, 30 - p, 5)
                                for x, y in zip(x_axis_array, y_axis_array)] for p in param]).squeeze().T
        data_spread = data_mod.DataRaw('data2DSpread', data=[data_array], axes=[x_axis, y_axis, param_axis],
                                       distribution='spread', nav_indexes=(0,))

        viewer.show_data(data_spread)

        navigator = viewer.navigator2D._raw_data
        assert viewer.data_displayer.triangulation
        assert viewer.navigator2D.parent.isVisible() and not viewer.navigator1D.parent.isVisible()
        assert navigator.distribution == data_mod.DataDistribution.spread
        assert [axis.label for axis in navigator.axes] == ['xaxis', 'yaxis'] and navigator.shape == (n_points,)
        signal = viewer.viewer1D._raw_data
        assert viewer.viewer1D.parent.isVisible()
        assert signal.shape == (len(param),) and signal.get_axis_from_index(0)[0].label == 'Param'


class TestNavIntegrationRoiSelect:
    """Moving a navigator ROIselect refreshes the signal integrated over the selected nav range"""

    @staticmethod
    def integrated_signal(viewer: ViewerND) -> float:
        # the signal viewer gets the data at the crosshair plus the nav integrated data
        return float(np.mean(viewer.viewer1D._raw_data[1]))

    def test_navigator1D(self, init_viewernd):
        viewer = init_viewernd
        data_array = np.repeat(np.arange(10.)[:, None], 5, axis=1)  # value = nav index
        dwa = data_mod.DataRaw('nav1D', data=[data_array], nav_indexes=(0,))
        dwa.create_missing_axes()
        viewer.show_data(dwa)
        viewer.get_action('integrate_nav').trigger()
        assert self.integrated_signal(viewer) == pytest.approx(4.5)  # whole nav range

        viewer.navigator1D.view.get_action('ROIselect').trigger()
        viewer.navigator1D.view.ROIselect.setRegion((2, 5))

        assert self.integrated_signal(viewer) == pytest.approx(3.)  # nav indexes 2 to 4

    def test_navigator2D(self, init_viewernd):
        viewer = init_viewernd
        ind_y, ind_x = np.meshgrid(np.arange(10.), np.arange(10.), indexing='ij')
        data_array = np.repeat((10 * ind_y + ind_x)[:, :, None], 5, axis=2)
        dwa = data_mod.DataRaw('nav2D', data=[data_array], nav_indexes=(0, 1))
        dwa.create_missing_axes()
        viewer.show_data(dwa)
        viewer.get_action('integrate_nav').trigger()
        assert self.integrated_signal(viewer) == pytest.approx(49.5)  # whole nav range

        viewer.navigator2D.view.get_action('ROIselect').trigger()
        viewer.navigator2D.view.ROIselect.setPos((2, 3))
        viewer.navigator2D.view.ROIselect.setSize((3, 4))

        # y nav indexes 3 to 6, x nav indexes 2 to 4
        assert self.integrated_signal(viewer) == pytest.approx(48.)


def test_data_5d(init_viewernd):
    viewer = init_viewernd

    data_array = np.random.rand(5, 11, 15, 6, 20)
    dwa = data_mod.DataRaw('random', data=[data_array])
    dwa.create_missing_axes()

    dwa.nav_indexes = (0, 1, 2, 3)
    viewer.show_data(dwa)

    dwa.nav_indexes = (0, 1, 2, 3, 4)
    viewer.show_data(dwa)

    dwa.nav_indexes = (0, 1)
    with pytest.raises(ViewerError):
        viewer.show_data(dwa)

    dwa.nav_indexes = (0,)
    with pytest.raises(ViewerError):
        viewer.show_data(dwa)



class TestNavigatorFromSignalROI:
    """The signal ROI lives in axis units (not indexes): the navigator must follow it"""

    def test_4d_signal_roi_updates_navigator(self, init_viewernd, qtbot):
        viewer = init_viewernd
        ny, nx, sy, sx = 4, 5, 40, 30
        arr = np.zeros((ny, nx, sy, sx))
        for j in range(ny):
            for i in range(nx):
                arr[j, i, 5:15, 5:15] = 1. * (j * nx + i + 1)  # blob A
                arr[j, i, 25:35, 15:25] = 100. * (j * nx + i + 1)  # blob B
        # signal axes deliberately not starting at zero nor with a unit step
        axes = [data_mod.Axis('ny', 'm', data=np.linspace(0, 3, ny), index=0),
                data_mod.Axis('nx', 'm', data=np.linspace(0, 4, nx), index=1),
                data_mod.Axis('sy', 'px', data=np.linspace(100, 200, sy), index=2),
                data_mod.Axis('sx', 'px', data=np.linspace(-50, 50, sx), index=3)]
        data = data_mod.DataRaw('data4D', data=[arr], nav_indexes=(0, 1), axes=axes)
        viewer.show_data(data)

        sy_axis, sx_axis = axes[2], axes[3]

        def nav_max():
            return np.max(viewer.navigator2D._raw_data.data[0])

        def move_roi(y_idx, x_idx, size=10):
            # ROI position and size in axis units
            viewer.viewer2D.roi.setPos((sx_axis.get_data()[x_idx], sy_axis.get_data()[y_idx]))
            viewer.viewer2D.roi.setSize((size * sx_axis.scaling, size * sy_axis.scaling))

        move_roi(3, 3, 12)  # around blob A
        qtbot.wait(10)
        assert nav_max() == pytest.approx(ny * nx * 100 / 144, rel=0.15)  # mean over the ~12x12 ROI

        move_roi(23, 13, 12)  # around blob B
        qtbot.wait(10)
        assert nav_max() == pytest.approx(100. * ny * nx * 100 / 144, rel=0.15)

    def test_roi_outside_or_tiny(self, init_viewernd, qtbot):
        viewer = init_viewernd
        arr = np.random.rand(4, 5, 40, 30) + 1.
        axes = [data_mod.Axis('ny', data=np.arange(4.), index=0),
                data_mod.Axis('nx', data=np.arange(5.), index=1),
                data_mod.Axis('sy', data=np.linspace(100, 200, 40), index=2),
                data_mod.Axis('sx', data=np.linspace(-50, 50, 30), index=3)]
        viewer.show_data(data_mod.DataRaw('d', data=[arr], nav_indexes=(0, 1), axes=axes))

        def nav():
            return np.asarray(viewer.navigator2D._raw_data.data[0])

        viewer.viewer2D.roi.setPos((-20, 120))
        viewer.viewer2D.roi.setSize((30, 30))
        qtbot.wait(10)
        assert nav().shape == (4, 5) and np.all(np.isfinite(nav()))

        # entirely outside of the signal axes: the navigator is blanked (not left with the old image)
        viewer.viewer2D.roi.setPos((500, 500))
        qtbot.wait(10)
        assert nav().shape == (4, 5) and np.all(np.isnan(nav()))

        # thinner than a pixel but inside: snapped to the closest points
        viewer.viewer2D.roi.setPos((0, 150))
        viewer.viewer2D.roi.setSize((0.1, 0.1))
        qtbot.wait(10)
        assert nav().shape == (4, 5) and np.all(np.isfinite(nav()))
