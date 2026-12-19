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
            assert type(sliced) is data_mod.DataRaw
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
        assert repr(selected) == "<DataRaw 'spectro' [V] (wl: 2, t: 20)>"
        assert np.allclose(selected.axis['wl'].get_data(), [522.2222, 533.3333], atol=1e-3)
        assert np.allclose(selected.data[0], spectro.data[0][2, 2:4, :])

    def test_both_ends_are_included(self, spectro):
        wl = np.linspace(500, 600, 10)
        assert spectro.sel(wl=(wl[2], wl[5])).shape == (5, 4, 20)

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
        assert type(selected) is data_mod.DataRaw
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
