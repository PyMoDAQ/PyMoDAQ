import numpy as np
import pytest

from pymodaq_data import data as data_mod, Q_


class TestArrayAccess:
    def test_by_channel_label(self):
        dwa = data_mod.DataRaw('d', data=[np.arange(3.), np.arange(3.) + 10], labels=['a', 'b'], units='V')
        assert np.allclose(dwa['b'], [10, 11, 12])
        assert np.allclose(dwa[0], [0, 1, 2])  # indexes still work

    def test_unknown_channel_lists_the_labels(self):
        dwa = data_mod.DataRaw('d', data=[np.arange(3.)], labels=['a'])
        with pytest.raises(KeyError, match="'a'"):
            dwa['nope']

    def test_array_and_quantity_of_a_single_channel(self):
        dwa = data_mod.DataRaw('d', data=[np.arange(3.)], units='mV')
        assert np.allclose(dwa.array, [0, 1, 2])
        assert dwa.quantity.units == Q_(1, 'mV').units
        assert np.allclose(dwa.quantity.m_as('V'), [0, 0.001, 0.002])

    def test_array_of_several_channels_points_to_the_labels(self):
        dwa = data_mod.DataRaw('d', data=[np.arange(3.), np.arange(3.)], labels=['a', 'b'])
        with pytest.raises(ValueError, match='dwa\\[label\\]'):
            dwa.array


class TestDataToExportByName:
    @pytest.fixture
    def dte(self):
        return data_mod.DataToExport('scan', data=[
            data_mod.DataRaw('spectro', data=[np.arange(4.)], origin='Spectrometer'),
            data_mod.DataRaw('pd', data=[np.array([1.])], origin='Spectrometer'),
            data_mod.DataRaw('pd', data=[np.array([2.])], origin='Camera')])

    def test_by_name(self, dte):
        assert dte['spectro'].origin == 'Spectrometer'

    def test_by_full_name(self, dte):
        assert dte['Camera/pd'].array[0] == 2.

    def test_same_name_for_two_origins_is_ambiguous(self, dte):
        with pytest.raises(KeyError, match='Spectrometer/pd.*Camera/pd'):
            dte['pd']

    def test_unknown_name_lists_the_names(self, dte):
        with pytest.raises(KeyError, match='Spectrometer/spectro'):
            dte['nope']

    def test_integers_and_slices_still_work(self, dte):
        assert dte[0].name == 'spectro'
        assert len(dte[0:2]) == 2


class TestEasierConstruction:
    def test_axes_indexes_follow_the_order_of_the_axes(self):
        axes = [data_mod.Axis('x', data=np.arange(5.)), data_mod.Axis('y', data=np.arange(4.))]
        dwa = data_mod.DataRaw('d', data=[np.zeros((5, 4))], axes=axes)
        assert [axis.index for axis in dwa.axes] == [0, 1]
        assert repr(dwa) == "<DataRaw 'd' (x: 5, y: 4)>"

    def test_explicit_indexes_are_respected(self):
        axes = [data_mod.Axis('y', data=np.arange(4.), index=1), data_mod.Axis('x', data=np.arange(5.), index=0)]
        dwa = data_mod.DataRaw('d', data=[np.zeros((5, 4))], axes=axes)
        assert dwa.axis('y').index == 1 and dwa.axis('x').index == 0

    def test_a_given_index_zero_is_not_replaced(self):
        axes = [data_mod.Axis('x', data=np.arange(5.), index=0), data_mod.Axis('y', data=np.arange(4.))]
        dwa = data_mod.DataRaw('d', data=[np.zeros((5, 4))], axes=axes)
        assert dwa.axis('y').index == 0  # mixed: nothing is inferred

    def test_navigation_axes_by_label(self):
        axes = [data_mod.Axis('pos', data=np.arange(3.)), data_mod.Axis('wl', data=np.arange(8.))]
        dwa = data_mod.DataRaw('d', data=[np.zeros((3, 8))], axes=axes, nav_labels=['pos'])
        assert dwa.nav_indexes == (0,)
        assert repr(dwa) == "<DataRaw 'd' (pos: 3 | wl: 8)>"

    def test_navigation_indexes_by_label(self):
        axes = [data_mod.Axis('wl', data=np.arange(8.)), data_mod.Axis('pos', data=np.arange(3.))]
        dwa = data_mod.DataRaw('d', data=[np.zeros((8, 3))], axes=axes, nav_labels=('pos',))
        assert dwa.nav_indexes == (1,)

    def test_unknown_navigation_label(self):
        axes = [data_mod.Axis('pos', data=np.arange(3.)), data_mod.Axis('wl', data=np.arange(8.))]
        with pytest.raises(KeyError, match='nope'):
            data_mod.DataRaw('d', data=[np.zeros((3, 8))], axes=axes, nav_labels=['nope'])

    def test_old_navigation_indexes_keep_working(self):
        axes = [data_mod.Axis('pos', data=np.arange(3.), index=0), data_mod.Axis('wl', data=np.arange(8.), index=1)]
        assert data_mod.DataRaw('d', data=[np.zeros((3, 8))], axes=axes, nav_indexes=(0,)).nav_indexes == (0,)


class TestAxesIndexFromShape:
    def test_index_follows_the_size_of_the_axes_not_their_order(self):
        # the axes are given in the opposite order of the dimensions of the data
        dwa = data_mod.DataRaw('d', data=[np.zeros((5, 10))],
                               axes=[data_mod.Axis('wl', data=np.arange(10.)), data_mod.Axis('pos', data=np.arange(5.))],
                               nav_labels=('pos',))
        assert dwa.axis['wl'].index == 1 and dwa.axis['pos'].index == 0
        assert dwa.nav_indexes == (0,)

    def test_same_sizes_use_the_position(self):
        dwa = data_mod.DataRaw('d', data=[np.zeros((4, 4))],
                               axes=[data_mod.Axis('a', data=np.arange(4.)), data_mod.Axis('b', data=np.arange(4.))])
        assert (dwa.axis['a'].index, dwa.axis['b'].index) == (0, 1)


class TestReviewedInference:
    def test_array_data_not_in_a_list(self):
        dwa = data_mod.DataRaw('d', data=np.zeros((5, 10)),
                               axes=[data_mod.Axis('wl', data=np.arange(10.)), data_mod.Axis('pos', data=np.arange(5.))])
        assert dwa.axis['wl'].index == 1 and dwa.axis['pos'].index == 0
        assert len(dwa.axis['wl']) == 10  # calibration kept

    def test_single_axis_on_a_2d_data(self):
        dwa = data_mod.DataRaw('d', data=[np.zeros((5, 10))], axes=[data_mod.Axis('wl', data=np.arange(10.))])
        assert dwa.axis['wl'].index == 1 and len(dwa.axis['wl']) == 10

    def test_given_axes_are_not_modified(self):
        wl, pos = data_mod.Axis('wl', data=np.arange(10.)), data_mod.Axis('pos', data=np.arange(5.))
        data_mod.DataRaw('d', data=[np.zeros((5, 10))], axes=[wl, pos])
        assert wl.index == 0 and pos.index == 0  # still the default: reusable for another data
        other = data_mod.DataRaw('d2', data=[np.zeros(10)], axes=[wl])
        assert other.axis['wl'].index == 0

    def test_duplicated_full_name_is_ambiguous(self):
        a = data_mod.DataRaw('x', data=[np.zeros(2)], origin='O')
        b = data_mod.DataRaw('x', data=[np.ones(2)], origin='O')
        dte = data_mod.DataToExport('t', data=[a, b])
        with pytest.raises(KeyError):
            dte['O/x']


class TestNameLookupSideEffects:
    def test_lookup_keeps_iteration(self):
        dte = data_mod.DataToExport('scan', data=[data_mod.DataRaw(n, data=[np.arange(3.)], origin='o') for n in ('a', 'b', 'c')])
        seen = []
        for item in dte:
            dte['a']
            seen.append(item.name)
        assert seen == ['a', 'b', 'c']

    def test_lookup_keeps_empty_origin(self):
        dte = data_mod.DataToExport('scan')
        dte.append(data_mod.DataRaw('a', data=[np.arange(3.)]))
        full = dte.data[0].get_full_name()
        dte['a']
        assert dte.data[0].get_full_name() == full
        assert dte[full] is dte.data[0]
