import numpy as np
import pytest

from pymodaq_data import data as data_mod
from pymodaq_data.summary import DataSummary, AxisSummary


@pytest.fixture
def spectro():
    axes = [data_mod.Axis('pos', units='mm', data=np.linspace(0, 1, 5), index=0),
            data_mod.Axis('wl', units='nm', data=np.linspace(500, 600, 10), index=1),
            data_mod.Axis('t', units='ps', data=np.linspace(0, 10, 20), index=2)]
    return data_mod.DataRaw('spectro', data=[np.random.rand(5, 10, 20)], axes=axes, nav_indexes=(0,),
                            units='V', origin='Spectrometer')


class TestDataSummary:
    def test_one_line_names_the_axes(self, spectro):
        assert repr(spectro) == "<DataRaw 'spectro' [V] (pos: 5 | wl: 10, t: 20)>"

    def test_no_bar_without_navigation_axes(self):
        dwa = data_mod.DataRaw('sp', data=[np.random.rand(10)],
                               axes=[data_mod.Axis('wl', units='nm', data=np.linspace(1, 2, 10), index=0)])
        assert repr(dwa) == "<DataRaw 'sp' (wl: 10)>"

    def test_point_data(self):
        assert repr(data_mod.DataRaw('pd', data=[np.array([1.])], units='mW')) == "<DataRaw 'pd' [mW] (point)>"

    def test_scan_of_points(self):
        axis = data_mod.Axis('pos', units='mm', data=np.linspace(0, 1, 5), index=0)
        dwa = data_mod.DataRaw('pd', data=[np.random.rand(5)], axes=[axis], nav_indexes=(0,))
        assert repr(dwa) == "<DataRaw 'pd' (pos: 5 | point)>"

    def test_text_gives_the_range_of_each_axis(self, spectro):
        text = str(spectro)
        assert text.splitlines()[0] == "DataRaw 'spectro'  from Spectrometer  [V]  raw  DataND  uniform"
        assert '1 channel: CH00' in text
        assert '0 … 1 mm' in text  # the last point of the axis, not one step further
        assert '500 … 600 nm' in text
        assert '0 … 10 ps' in text
        assert 'errors: no' in text

    def test_errors_and_averaging_are_told(self, spectro):
        spectro.errors = [np.ones_like(spectro.data[0])]
        summary = spectro.summary()
        assert summary.errors and 'errors: yes' in summary.to_text()

    def test_repr_never_fails(self):
        dwa = data_mod.DataRaw('x', data=[np.arange(3.)])
        dwa.axes_manager = None
        assert 'x' in repr(dwa)

    def test_html(self, spectro):
        html = spectro._repr_html_()
        assert 'Spectrometer' in html and '<table' in html and 'wl' in html

    def test_summary_from_h5_attributes_reads_no_data(self):
        attrs = dict(title='spectro', origin='Spectrometer', units='V', shape=(5, 10, 20), nav_indexes=(0,),
                     label=['CH00'], dim='DataND', source='raw')
        axes = [AxisSummary('pos', 'mm', 0, 5, 0., 1.), AxisSummary('wl', 'nm', 1, 10, 500., 600.),
                AxisSummary('t', 'ps', 2, 20, 0., 10.)]
        summary = DataSummary.from_attributes(attrs, axes, class_name='DataRaw')
        assert summary.one_line() == "<DataRaw 'spectro' [V] (pos: 5 | wl: 10, t: 20)>"
        assert summary.summary_line() == 'DataND (pos: 5 | wl: 10, t: 20) [V]'

    def test_summary_from_attributes_without_axes(self):
        summary = DataSummary.from_attributes(dict(title='x', shape=(5, 10), nav_indexes=(0,)))
        assert summary.shape_text() == '(axis 0: 5 | axis 1: 10)'


class TestAxisOrderInSummary:
    @staticmethod
    def summary_of(values):
        axis = data_mod.Axis('wl', units='nm', data=np.array(values))
        dwa = data_mod.DataRaw('d', data=[np.arange(len(values), dtype=float)], axes=[axis])
        return DataSummary.from_data(dwa)

    def test_descending_axis_is_told_as_it_is(self):
        text = self.summary_of([4., 3., 2., 1., 0.]).axes[0].range_text
        assert text == '4 … 0 nm (descending)'

    def test_unsorted_axis_tells_its_real_range(self):
        axis = self.summary_of([1., 9., 2.]).axes[0]
        assert axis.unsorted
        assert axis.range_text == '1 … 9 nm (not sorted)'

    def test_sorted_axes_are_not_flagged(self):
        assert not self.summary_of([0., 1., 2.]).axes[0].unsorted


class TestSpreadAxesInSummary:
    def test_spread_axes_tell_their_range_without_the_unsorted_flag(self):
        x, y = np.array([0., 2., 1., 3.]), np.array([5., 1., 4., 2.])
        dwa = data_mod.DataRaw(
            'sp', data=[np.arange(4.)], nav_indexes=(0,), distribution='spread',
            axes=[data_mod.Axis('x', units='mm', data=x, index=0, spread_order=0),
                  data_mod.Axis('y', units='mm', data=y, index=0, spread_order=1)])
        axes = DataSummary.from_data(dwa).axes
        assert [axis.range_text for axis in axes] == ['0 … 3 mm', '1 … 5 mm']
        assert not any(axis.unsorted for axis in axes)
        assert str(dwa).splitlines()[0].endswith('DataND  spread')
        assert repr(dwa) == "<DataRaw 'sp' (x: 4, y: 4 | point) spread>"


class TestDataToExportRepr:
    def test_grouped_by_origin(self, spectro):
        point = data_mod.DataRaw('pd', data=[np.array([1.])], units='mW', origin='Spectrometer')
        other = data_mod.DataRaw('x', data=[np.arange(4.)], origin='Camera')
        lines = repr(data_mod.DataToExport('scan', data=[spectro, point, other])).splitlines()
        assert lines[0] == "DataToExport 'scan' (3)"
        assert lines[1].strip() == 'Spectrometer'
        assert 'DataND (pos: 5 | wl: 10, t: 20) [V]' in lines[2]
        assert lines[4].strip() == 'Camera'

    def test_html(self, spectro):
        assert 'Spectrometer' in data_mod.DataToExport('scan', data=[spectro])._repr_html_()


def test_axes_not_saved_are_named_by_their_index():
    """A scan saves the navigation axes but not always the signal axes: they must still be listed"""
    from pymodaq_data.summary import DataSummary, AxisSummary
    nav = AxisSummary('Temperature', '°C', 0, 21, start=0., stop=100.)
    summary = DataSummary.from_attributes(dict(shape=(21, 512), nav_indexes=(0,), data_dimension='Data1D'), [nav])
    assert [(a.label, a.size, a.navigation) for a in summary.axes] == [('Temperature', 21, True), ('axis 1', 512, False)]
    assert summary.shape_text() == '(Temperature: 21 | axis 1: 512)'
    point = DataSummary.from_attributes(dict(shape=(21,), nav_indexes=(0,), data_dimension='Data0D'), [nav])
    assert point.is_point and point.shape_text() == '(Temperature: 21 | point)'


class TestAxisRepr:
    def test_one_line(self):
        axis = data_mod.Axis('wl', units='nm', data=np.linspace(500, 600, 11), index=1)
        assert repr(axis) == "<Axis 'wl' [nm] (11 pts, 500 … 600, index 1)>"

    def test_no_units_no_brackets(self):
        assert repr(data_mod.Axis('n', data=np.arange(5.))) == "<Axis 'n' (5 pts, 0 … 4, index 0)>"

    def test_linear_axis_is_not_loaded_and_tells_its_step(self):
        axis = data_mod.Axis('t', units='ps', offset=0, scaling=0.5, size=20)
        assert str(axis) == "Axis 't'  [ps]  index 0\n  20 pts   0 … 9.5 ps   linear, step 0.5"

    def test_descending_and_not_sorted_are_told(self):
        descending = data_mod.Axis('n', data=np.array([4., 3., 1., 0.]))
        assert repr(descending) == "<Axis 'n' (4 pts, 4 … 0 (descending), index 0)>"
        unsorted = data_mod.Axis('x', units='mm', data=np.array([1., 9., 2.]), spread_order=1)
        assert repr(unsorted) == "<Axis 'x' [mm] (3 pts, 1 … 9 (not sorted), index 0, spread_order 1)>"
        assert str(unsorted).splitlines()[-1].endswith('1 … 9 mm (not sorted)   array')

    def test_html(self):
        axis = data_mod.Axis('wl', units='nm', data=np.linspace(500, 600, 11), index=1)
        assert '500 … 600 nm' in axis._repr_html_()
