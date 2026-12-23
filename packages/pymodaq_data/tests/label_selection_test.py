import numpy as np
import pytest

from pymodaq_data import data as data_mod, Q_


@pytest.fixture
def spectro():
    rng = np.random.default_rng(1)
    axes = [data_mod.Axis('pos', units='mm', data=np.linspace(0, 1, 5), index=0),
            data_mod.Axis('wl', units='nm', data=np.linspace(500, 600, 10), index=1),
            data_mod.Axis('t', units='ps', data=np.linspace(0, 10, 20), index=2)]
    dwa = data_mod.DataRaw('spectro', data=[rng.random((5, 10, 20))], axes=axes, nav_indexes=(0,), units='V',
                           origin='Spectrometer', labels=['CH00'])
    dwa.add_extra_attribute(semantic_iri='http://example.org/onto#Spectrum')
    return dwa


class TestSlicingKeepsWhatDescribesTheData:
    def test_kind_name_origin_units_labels(self, spectro):
        for sliced in (spectro.inav[2], spectro.isig[3:6, :], spectro.vsig[510:560, :]):
            assert type(sliced) is data_mod.DataCalculated
            assert (sliced.name, sliced.origin, sliced.units, sliced.labels) == ('spectro', 'Spectrometer', 'V',
                                                                                 ['CH00'])

    def test_extra_attributes_timestamp_averaging(self, spectro):
        spectro.averaged, spectro.n_averaged = True, 4
        sliced = spectro.inav[1]
        assert sliced.semantic_iri == spectro.semantic_iri
        assert sliced.timestamp == spectro.timestamp
        assert sliced.averaged and sliced.n_averaged == 4

    def test_errors_are_sliced_too(self, spectro):
        spectro.errors = [np.ones_like(spectro.data[0])]
        assert spectro.inav[2].errors[0].shape == (10, 20)

    def test_the_other_kinds_stay_themselves(self):
        calc = data_mod.DataCalculated('c', data=[np.arange(6.).reshape(2, 3)], units='mm')
        assert type(calc.isig[0, :]) is data_mod.DataCalculated
        assert calc.isig[0, :].units == 'mm'


class TestSelectionByLabel:
    def test_call_with_a_range_and_a_value(self, spectro):
        selected = spectro.sel(pos=0.5, wl=(512, 535))
        assert repr(selected) == "<DataCalculated 'spectro' [V] (wl: 2, t: 20)>"
        assert np.allclose(selected.axis['wl'].get_data(), [522.2222, 533.3333], atol=1e-3)
        assert np.allclose(selected.data[0], spectro.data[0][2, 2:4, :])

    def test_the_end_is_excluded(self, spectro):
        wl = np.linspace(500, 600, 10)
        assert spectro.sel(wl=(wl[2], wl[5])).shape == (5, 3, 20)  # start <= value < stop

    def test_open_ends(self, spectro):
        assert spectro.sel(wl=(570, None)).shape == (5, 3, 20)
        assert spectro.sel(wl=(None, 520)).shape == (5, 2, 20)

    def test_named_indexer_and_bracket_forms_are_the_same(self, spectro):
        by_call = spectro.sel(wl=(512, 535))
        assert spectro.sel.wl[512:535] == by_call
        assert spectro.sel['wl', 512:535] == by_call

    def test_a_label_that_is_not_a_python_name(self):
        axis = data_mod.Axis('wave length', units='nm', data=np.linspace(500, 600, 10), index=0)
        dwa = data_mod.DataRaw('s', data=[np.arange(10.)], axes=[axis])
        assert dwa.sel['wave length', 500:520].shape == (2,)
        assert dwa.sel({'wave length': (500, 520)}).shape == (2,)

    def test_nearest_point_for_a_single_value(self, spectro):
        assert spectro.sel(pos=0.49).shape == (10, 20)
        assert np.allclose(spectro.sel(pos=0.49).data[0], spectro.data[0][2])

    def test_pint_quantities(self, spectro):
        assert spectro.sel(wl=(Q_(0.52, 'um'), Q_(0.57, 'um'))).shape == (5, 5, 20)

    def test_isel(self, spectro):
        assert spectro.isel(pos=2, t=slice(0, 5)).shape == (10, 5)
        assert spectro.isel.pos[1:3].shape == (2, 10, 20)
        assert np.allclose(spectro.isel(pos=2).data[0], spectro.data[0][2])

    def test_sel_keeps_what_describes_the_data(self, spectro):
        selected = spectro.sel(wl=(512, 535))
        assert type(selected) is data_mod.DataCalculated
        assert selected.units == 'V' and selected.origin == 'Spectrometer'

    def test_unknown_label_lists_the_labels(self, spectro):
        with pytest.raises(KeyError, match="pos.*wl.*t"):
            spectro.sel(wavelength=(1, 2))

    def test_no_point_in_the_range(self, spectro):
        with pytest.raises(ValueError, match='No point'):
            spectro.sel(wl=(1, 2))

    def test_a_list_is_not_supported_yet(self, spectro):
        with pytest.raises(NotImplementedError):
            spectro.sel(wl=[510, 520])

    def test_isel_refuses_floats(self, spectro):
        with pytest.raises(TypeError):
            spectro.isel(pos=0.5)

    def test_bracket_form_needs_a_label(self, spectro):
        with pytest.raises(TypeError):
            spectro.sel[512:535]

    def test_copy_still_works(self, spectro):
        import copy
        assert copy.deepcopy(spectro) == spectro


class TestAxis:
    def test_axis_by_label(self, spectro):
        assert spectro.axis['wl'].units == 'nm'
        assert spectro.axis('wl') is spectro.axis['wl']  # a call does the same

    def test_axis_by_index(self, spectro):
        assert spectro.axis[1].label == 'wl'
        assert spectro.axis[0].label == 'pos'

    def test_unknown_axis(self, spectro):
        with pytest.raises(KeyError):
            spectro.axis['nope']
        with pytest.raises(KeyError):
            spectro.axis[5]
        with pytest.raises(TypeError):
            spectro.axis[1.5]


from pymodaq_data.data import Axis, DataRaw  # noqa: E402


class TestReviewedCases:
    """Cases found while reviewing the selection by label"""
    @staticmethod
    def make(array, labels_nav=(), data=None, axes=None, **kwargs):
        axes = axes or [Axis(label, data=np.arange(size, dtype=float), index=index)
                        for index, (label, size) in enumerate(zip('xy', array.shape))]
        return DataRaw('d', data=[array], axes=axes, nav_indexes=labels_nav, **kwargs)

    def test_slicing_data_from_roi(self):
        from pymodaq_data.data import DataFromRoi, DataCalculated
        sliced = DataFromRoi('r', data=[np.arange(3.)]).isig[:2]
        assert type(sliced) is DataCalculated  # any sliced data is a calculated one

    def test_sliced_data_is_calculated_and_control_attributes_are_not_propagated(self):
        dwa = self.make(np.random.rand(3, 4))
        dwa.add_extra_attribute(do_plot=False, do_save=False, comment='kept')
        sliced = dwa.isel(x=0)
        assert sliced.source.name == 'calculated'  # derived data, as before
        assert sliced.comment == 'kept'
        assert 'do_plot' not in sliced.extra_attributes and 'do_save' not in sliced.extra_attributes

    def test_selection_order_does_not_matter_with_a_singleton_axis(self):
        dwa = self.make(np.random.rand(3, 1))
        assert dwa.isel(x=1, y=0).data[0] == dwa.isel(y=0, x=1).data[0]

    @pytest.mark.parametrize('method, value', [('isel', 1), ('sel', 1.)])
    def test_selection_along_a_navigation_axis_named_by_label(self, method, value):
        dwa = self.make(np.arange(12).reshape(3, 4), labels_nav=(1,))
        assert list(getattr(dwa, method)(y=value).data[0]) == [1, 5, 9]

    def test_open_bounds_stay_open(self):
        dwa = self.make(np.arange(3.))
        for bounds in ((None, -1), (3, None)):
            with pytest.raises(ValueError):
                dwa.sel(x=bounds)
        assert list(dwa.sel(x=(1, None)).data[0]) == [1., 2.]
        assert list(dwa.sel(x=(None, 1)).data[0]) == [0.]  # the end is excluded

    def test_non_contiguous_range_is_refused(self):
        dwa = self.make(np.arange(3.), axes=[Axis('x', data=np.array([1., 9., 2.]), index=0)])
        with pytest.raises(NotImplementedError):
            dwa.sel(x=(1, 3))


class TestSlicingGivesCalculatedData:
    def test_any_sliced_data_is_calculated(self):
        raw = data_mod.DataRaw('r', data=[np.arange(6.).reshape(2, 3)], units='V',
                               axes=[data_mod.Axis('y', data=np.arange(2.)), data_mod.Axis('x', data=np.arange(3.))])
        sliced = raw.isig[:, 1:]
        assert type(raw) is data_mod.DataRaw and raw.source.name == 'raw'
        assert type(sliced) is data_mod.DataCalculated and sliced.source.name == 'calculated'
        roi = data_mod.DataFromRoi('roi', data=[np.arange(6.).reshape(2, 3)])
        assert type(roi.isig[0:1, :]) is data_mod.DataCalculated and type(roi) is data_mod.DataFromRoi
        assert type(sliced.isig[0:1, :]) is data_mod.DataCalculated


class TestValueSlicingSelectsTheSamePointsAsSel:
    @staticmethod
    def make(wl):
        return data_mod.DataRaw('d', data=[np.random.rand(3, len(wl))],
                                axes=[data_mod.Axis('pos', data=np.arange(3.)), data_mod.Axis('wl', data=wl)],
                                nav_labels=('pos',))

    def test_same_points_on_linear_array_and_descending_axes(self):
        for wl in (np.linspace(500, 600, 101), np.array([500, 503, 510, 520, 540, 560, 600.]),
                   np.linspace(600, 500, 101)):
            dwa = self.make(wl)
            for low, high in ((512.5, 535.5), (499, 530.5), (505.5, 700)):  # bounds between points
                by_sel, by_vsig = dwa.sel(wl=(low, high)), dwa.vsig[low:high]
                np.testing.assert_array_equal(by_vsig.data[0].ravel(), by_sel.data[0].ravel())  # slicing drops a dim of 1 point
                inside = (wl >= low) & (wl < high)
                np.testing.assert_array_equal(by_vsig.data[0].reshape(3, -1), dwa.data[0][:, inside])  # one point: dim dropped

    def test_the_end_is_excluded_by_both_even_on_a_point(self):
        dwa = self.make(np.linspace(500, 600, 101))
        for selected in (dwa.sel(wl=(510, 520)), dwa.vsig[510:520], dwa.vsig[520:510], dwa.sel(wl=(520, 510))):
            wl = selected.axis['wl'].get_data()
            assert wl[0] == 510 and wl[-1] == 519

    def test_open_ends_and_single_value(self):
        wl = np.linspace(500, 600, 101)
        dwa = self.make(wl)
        assert dwa.vsig[:].shape == dwa.shape and len(dwa.vsig[550:].axis['wl'].get_data()) == 51
        assert len(dwa.vsig[:550].axis['wl'].get_data()) == 50
        assert dwa.vsig[512.4].shape == (3,)  # the nearest point
        assert dwa.vsig[512.4].data[0][0] == dwa.data[0][0, 12]


class TestOneResolverForValueRanges:
    """sel and vsig/vnav resolve a range of values with the same function"""
    @staticmethod
    def make(wl):
        return data_mod.DataRaw('d', data=[np.arange(len(wl), dtype=float)], axes=[data_mod.Axis('wl', data=wl)])

    def same(self, dwa, low, high):
        by_sel = dwa.sel(wl=(low, high)).data[0]
        np.testing.assert_array_equal(dwa.vsig[low:high].data[0], by_sel)
        return by_sel

    def test_descending_axis_with_bounds_on_points(self):
        dwa = self.make(np.arange(600., 499., -10.))  # 600, 590, ..., 500
        np.testing.assert_array_equal(dwa.vsig[510:550].axis['wl'].get_data(), [540, 530, 520, 510])
        self.same(dwa, 510, 550)

    def test_open_bounds_on_a_descending_axis(self):
        dwa = self.make(np.arange(600., 499., -10.))
        assert list(dwa.vsig[:550].axis['wl'].get_data()) == [540., 530., 520., 510., 500.]
        assert list(dwa.vsig[550:].axis['wl'].get_data())[0] == 600.
        assert list(dwa.vsig[550:].axis['wl'].get_data())[-1] == 550.
        np.testing.assert_array_equal(dwa.vsig[:550].data[0], dwa.sel(wl=(None, 550)).data[0])
        np.testing.assert_array_equal(dwa.vsig[550:].data[0], dwa.sel(wl=(550, None)).data[0])

    def test_unsorted_axis_is_refused_by_both(self):
        dwa = self.make(np.array([1., 9., 2.]))
        with pytest.raises(NotImplementedError):
            dwa.sel(wl=(1, 3))
        with pytest.raises(NotImplementedError):
            dwa.vsig[1:3]

    def test_single_value_with_unsigned_integer_and_nan_axes(self):
        unsigned = self.make(np.array([1, 3, 8], dtype=np.uint8))
        assert unsigned.vsig[-1].data[0].item() == 0.  # the nearest point
        with_nan = self.make(np.array([0., np.nan, 10.]))
        assert with_nan.vsig[10.].data[0].item() == 2.

    def test_range_narrower_than_the_spacing_selects_nothing(self):
        dwa = self.make(np.arange(4.))
        with pytest.raises(ValueError):
            dwa.vsig[0.25:1]


class TestQuantitiesAndStringsAsValues:
    @staticmethod
    def make():
        axis = data_mod.Axis('wl', units='nm', data=np.linspace(500, 600, 101))
        return data_mod.DataRaw('s', units='V', data=[np.random.rand(101)], axes=[axis])

    @pytest.mark.parametrize('start, stop', [
        (512.5, 535.5),
        (Q_(512.5, 'nm'), Q_(535.5, 'nm')),
        (Q_(0.5125, 'um'), Q_(0.5355, 'um')),
        ('512.5 nm', '535.5 nm'),
        ('0.5125 um', '0.5355 um'),
        ('512.5', '535.5'),   # no unit: the unit of the axis
    ])
    def test_the_same_points_with_numbers_quantities_and_strings(self, start, stop):
        dwa = self.make()
        for sub in (dwa.vsig[start:stop], dwa.sel(wl=(start, stop)), dwa.sel.wl[start:stop]):
            assert sub.axes[0].get_data()[0] == 513. and sub.axes[0].get_data()[-1] == 535.

    def test_single_value_as_a_string(self):
        dwa = self.make()
        assert dwa.vsig['520 nm'].data[0].item() == dwa.data[0][20]
        assert dwa.sel(wl='0.52 um').data[0].item() == dwa.data[0][20]


class TestSpreadNavigationAxes:
    """The navigation axes of spread data share one dimension: slicing it slices all of them together"""
    @staticmethod
    def make():
        x = np.array([0., 2., 1., 3., 2.5])
        y = np.array([5., 1., 4., 2., 3.])
        return data_mod.DataRaw(
            'm', data=[np.arange(55.).reshape(5, 11)], distribution='spread', nav_indexes=(0,),
            axes=[data_mod.Axis('x', units='mm', data=x, index=0, spread_order=0),
                  data_mod.Axis('y', units='mm', data=y, index=0, spread_order=1),
                  data_mod.Axis('wl', units='nm', data=np.linspace(500, 600, 11), index=1)])

    @staticmethod
    def nav_values(dwa):
        return {axis.label: axis.get_data().tolist() for axis in dwa.axes if axis.label in ('x', 'y')}

    @pytest.mark.parametrize('slice_it', [
        lambda d: d.inav[1:3],
        lambda d: d.isel.x[1:3],     # by the label of one of the spread axes...
        lambda d: d.isel.y[1:3],     # ...or of the other: same points
        lambda d: d.isel(x=slice(1, 3)),
    ])
    def test_all_the_spread_axes_are_sliced_together(self, slice_it):
        sub = slice_it(self.make())
        assert self.nav_values(sub) == {'x': [2., 1.], 'y': [1., 4.]}
        assert sub.data[0][0, 0] == 11.  # the data are the rows 1 and 2
        assert sub.distribution.name == 'spread'

    def test_one_point_leaves_no_navigation_axis(self):
        for sub in (self.make().inav[2], self.make().isel(x=2)):
            assert self.nav_values(sub) == {}
            assert sub.data[0][0] == 22.
            assert sub.distribution.name == 'uniform'

    def test_selection_by_value_along_spread_axes_is_refused(self):
        dwa = self.make()
        with pytest.raises(NotImplementedError):
            dwa.sel(x=(1, 3))
        with pytest.raises(NotImplementedError):
            dwa.vnav[1:3]

    def test_signal_selection_keeps_the_spread_axes(self):
        sub = self.make().sel(wl=(520, 550))
        assert self.nav_values(sub) == self.nav_values(self.make())
        assert sub.distribution.name == 'spread'


class TestListOfPointsIsRefusedClearly:
    @staticmethod
    def make():
        return data_mod.DataRaw(
            's', data=[np.arange(55.).reshape(5, 11)], nav_indexes=(0,),
            axes=[data_mod.Axis('pos', data=np.arange(5.), index=0),
                  data_mod.Axis('wl', units='nm', data=np.linspace(500, 600, 11), index=1)])

    @pytest.mark.parametrize('select', [
        lambda d: d.isig[[1, 3, 5]],
        lambda d: d.isig[np.array([1, 3, 5])],
        lambda d: d.vsig[[510, 530, 550]],
        lambda d: d.inav[[0, 2]],
        lambda d: d.vnav[[0, 2]],
        lambda d: d.inav[[0, 2],],
        lambda d: d.sel(wl=[510, 530, 550]),
        lambda d: d.isel(pos=[0, 2]),
    ])
    def test_same_clear_error_everywhere(self, select):
        with pytest.raises(NotImplementedError, match='list of separate points'):
            select(self.make())

    def test_slices_and_numbers_still_work(self):
        dwa = self.make()
        assert dwa.inav[1:3].shape == (2, 11)
        assert dwa.isig[2:4].shape == (5, 2)
        assert dwa.inav[2].shape == (11,)
        assert dwa.inav[1:3, ].shape == (2, 11)


class TestNavigationByLabel:
    """nav_indexes takes indexes only, nav_labels labels only (constructor accepts either keyword, and the setters)"""
    @staticmethod
    def _dwa(**nav):
        return DataRaw('d', data=[np.zeros((3, 4))],
                       axes=[Axis('pos', data=np.arange(3.), index=0), Axis('wl', data=np.arange(4.), index=1)],
                       **nav)

    def test_constructor_with_either_keyword(self):
        by_labels = self._dwa(nav_labels=('pos',))
        by_indexes = self._dwa(nav_indexes=(0,))
        assert tuple(by_labels.nav_indexes) == tuple(by_indexes.nav_indexes) == (0,)
        assert by_indexes.nav_labels == by_labels.nav_labels == ['pos']

    def test_constructor_refuses_both_and_mixed_kinds(self):
        with pytest.raises(ValueError):
            self._dwa(nav_labels=('pos',), nav_indexes=(0,))
        with pytest.raises(TypeError):
            self._dwa(nav_indexes=('pos',))

    def test_nav_axes_stays_deprecated_and_takes_indexes(self):
        assert tuple(self._dwa(nav_axes=(1,)).nav_indexes) == (1,)
        with pytest.raises(TypeError):
            self._dwa(nav_axes=('wl',))

    def test_readers(self):
        dwa = self._dwa(nav_labels=('pos',))
        assert dwa.nav_labels == ['pos']
        assert dwa.sig_labels == ['wl']
        assert [axis.label for axis in dwa.get_sig_axes()] == ['wl']

    def test_nav_labels_setter(self):
        dwa = self._dwa(nav_labels=('wl',))
        dwa.nav_labels = ('pos',)
        assert tuple(dwa.nav_indexes) == (0,)
        assert tuple(dwa.sig_indexes) == (1,)
        dwa.nav_labels = 'wl'
        assert tuple(dwa.nav_indexes) == (1,)
        assert dwa.sig_labels == ['pos']

    def test_nav_indexes_setter_takes_indexes_only(self):
        dwa = self._dwa(nav_indexes=(0,))
        dwa.nav_indexes = (1,)
        assert dwa.nav_labels == ['wl']
        with pytest.raises(TypeError):
            dwa.nav_indexes = ('pos',)
        with pytest.raises(TypeError):
            dwa.nav_indexes = 'pos'
        with pytest.raises(TypeError):
            dwa.axes_manager.nav_indexes = ('pos',)
        assert dwa.nav_labels == ['wl']

    def test_nav_labels_setter_takes_labels_only(self):
        dwa = self._dwa(nav_labels=('pos',))
        with pytest.raises(TypeError):
            dwa.nav_labels = (1,)
        with pytest.raises(KeyError):
            dwa.nav_labels = ('nope',)

    def test_spread_labels_round_trip(self):
        dwa = TestSpreadNavigationAxes.make()
        assert dwa.nav_labels == ['x', 'y']
        dwa.nav_labels = dwa.nav_labels
        assert tuple(dwa.nav_indexes) == (0,)
        assert dwa.sig_labels == ['wl']

    def test_sig_axes_include_size_one_axes(self):
        dwa = DataRaw('d', data=[np.zeros((3, 1))],
                      axes=[Axis('pos', data=np.arange(3.), index=0), Axis('one', data=np.array([1.]), index=1)],
                      nav_labels=('pos',))
        assert dwa.sig_labels == ['one']

    def test_label_shared_by_several_dimensions_is_ambiguous(self):
        dwa = DataRaw('d', data=[np.zeros((3, 4))],
                      axes=[Axis('a', data=np.arange(3.), index=0), Axis('a', data=np.arange(4.), index=1)],
                      nav_indexes=(0,))
        with pytest.raises(ValueError):
            dwa.nav_labels = ('a',)


class TestReviewFindings:
    def test_more_axes_than_dimensions_keep_the_shared_default_index(self):
        # several actuators scanned along one dimension (the Bayesian observations): the axes are all on dimension 0
        dwa = DataRaw('obs', data=[np.arange(3.)], axes=[Axis('a', data=np.arange(3.)), Axis('b', data=np.arange(3.))])
        assert [axis.index for axis in dwa.axes] == [0, 0]

    def test_empty_index_selection(self):
        for axis in (Axis('x', data=np.arange(3.)), Axis('x', units='mm', scaling=1., offset=0., size=3)):
            dwa = DataRaw('d', data=[np.arange(3.)], axes=[axis])
            empty = dwa.isel.x[1:1]
            assert empty.shape == (0,)
            assert empty.axis['x'].size == 0 and empty.axis['x'].units == 'mm' * (axis.units == 'mm')

    def test_label_shared_by_two_axes(self):
        dwa = DataRaw('d', data=[np.zeros((3, 4))],
                      axes=[Axis('a', data=np.arange(3.), index=0), Axis('a', data=np.arange(4.), index=1)])
        with pytest.raises(ValueError, match='shared'):
            dwa.axis['a']
        with pytest.raises(ValueError):
            dwa.isel(a=1)
        assert dwa.axis[1].size == 4  # by index still works

    def test_integer_axes_beyond_float_precision(self):
        b = 2 ** 53
        dwa = DataRaw('d', data=[np.array([10., 11., 12.])], axes=[Axis('t', data=np.array([b, b + 1, b + 4], dtype=np.int64))])
        assert dwa.sel(t=(b + 1, b + 4)).data[0].tolist() == [11.]  # b, equal to b + 1 as a float, is below the range
        assert dwa.sel(t=b + 1).data[0].tolist() == [11.]
        assert dwa.vsig[b + 1].data[0].tolist() == [11.]
        assert dwa.sel(t=b + 3).data[0].tolist() == [12.]  # the nearest of b + 4 and b + 1

    def test_data_to_export_full_name_with_a_slash_in_the_origin(self):
        dwa = DataRaw('image', origin='rack/camera', data=[np.zeros(3)])
        dte = data_mod.DataToExport('x', data=[dwa])
        assert dte['rack/camera/image'] is dwa
        assert dte['image'] is dwa


class TestIntegerQuantities:
    def test_quantity_in_the_units_of_the_axis_stays_exact(self):
        from pymodaq_data import Q_
        b = 2 ** 53
        dwa = DataRaw('d', data=[np.array([10., 11., 12.])],
                      axes=[Axis('t', units='ns', data=np.array([b, b + 1, b + 4], dtype=np.int64))])
        assert dwa.sel(t=Q_(b + 1, 'ns')).data[0].tolist() == [11.]
        assert dwa.sel(t=(Q_(b + 1, 'ns'), Q_(b + 4, 'ns'))).data[0].tolist() == [11.]
