from pymodaq_gui.managers.settings.subentries import SubEntry, SubEntryHandlerTypes
from pymodaq_gui.managers.settings.utils import SettingsManagerModel
from pymodaq_gui.parameter import Parameter
from pymodaq_gui.parameter.utils import ParameterWithPath


def entry(entry_type, value, path=('settings', 'param')) -> SubEntry:
    return SubEntry(entry_type, 'module',
                    ParameterWithPath(Parameter.create(title='title', name='name', type='float', value=value),
                                      path=path))


class TestAddData:

    def test_a_setting_is_added_once(self, qtbot):
        model = SettingsManagerModel()
        model.add_data(model.rowCount(), entry(SubEntryHandlerTypes.SETTINGS, 1.))
        model.add_data(model.rowCount(), entry(SubEntryHandlerTypes.SETTINGS, 2.))
        assert model.rowCount() == 1

    def test_special_entries_can_be_added_several_times(self, qtbot, monkeypatch):
        """ They are steps of a state: the second State, the second waiting time, are not duplicates"""
        from pymodaq_gui.managers.settings import subentries
        from pymodaq_gui.managers.settings.utils import special_entry_factory

        class Special(subentries.SubEntryHandler):
            handler_name = 'TestSpecial'
            use_dialog = True

        monkeypatch.setitem(special_entry_factory.handlers_registry, 'TestSpecial', Special)
        model = SettingsManagerModel()
        for value in (1., 2., 1.):
            model.add_data(model.rowCount(), entry('TestSpecial', value))
        assert model.rowCount() == 3
