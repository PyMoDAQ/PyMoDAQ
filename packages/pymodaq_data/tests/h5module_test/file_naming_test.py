# -*- coding: utf-8 -*-
import datetime

import pytest

from pymodaq_data.h5modules import file_naming
from pymodaq_data.h5modules.file_naming import CurrentExperiment, clean_name

DAY = datetime.date(2026, 12, 17)


@pytest.fixture(autouse=True)
def default_templates(monkeypatch):
    """The tests do not depend on the templates of the configuration of the computer"""
    values = file_naming.default_templates()
    monkeypatch.setattr(file_naming, '_config_value', lambda key, default: values[key])
    monkeypatch.setattr(CurrentExperiment, '_name', None)
    monkeypatch.setattr(CurrentExperiment, '_date', None)
    return values


@pytest.mark.parametrize('name, cleaned', [
    ('MOKE bench_2', 'mokebench-2'),
    ('  Data Mixer ', 'datamixer'),
    ('Scanner', 'scanner'),
    ('Spectro_Absorption__UV', 'spectro-absorption-uv'),
    ('Expérience Kerr', 'experiencekerr'),
    ('a/b\\c:d*e?f"g<h>i|j', 'abcdefghij'),
    ('viewer-Spectro 1', 'viewer-spectro1'),
    ('_x_', 'x'),
    ('', ''),
    (None, ''),
])
def test_clean_name(name, cleaned):
    assert clean_name(name) == cleaned


def test_clean_name_has_no_separator():
    assert file_naming.FIELD_SEPARATOR not in clean_name('a_b c_d')


def test_folder_path(tmp_path):
    folder = file_naming.folder_path(tmp_path, 'MOKE bench', DAY)
    assert folder == tmp_path / 'mokebench' / '20261217'
    assert folder.is_dir()


def test_folder_without_experiment(tmp_path):
    assert file_naming.folder_path(tmp_path, None, DAY, create=False) == tmp_path / 'noexperiment' / '20261217'
    assert not (tmp_path / 'noexperiment').exists()


def test_legacy_layout(tmp_path, default_templates):
    default_templates.update(folder_template='{year}/{date}', file_template='Dataset_{date}_{index}')
    path = file_naming.new_file_path(tmp_path, 'MOKE', 'Scanner', DAY)
    assert path == tmp_path / '2026' / '20261217' / 'Dataset_20261217_000.h5'


def test_new_file_path_increments(tmp_path):
    first = file_naming.new_file_path(tmp_path, 'MOKE bench', 'Scanner', DAY)
    assert first == tmp_path / 'mokebench' / '20261217' / 'mokebench_scanner_20261217_000.h5'
    assert not first.exists()
    first.touch()
    second = file_naming.new_file_path(tmp_path, 'MOKE bench', 'Scanner', DAY)
    assert second.name == 'mokebench_scanner_20261217_001.h5'


def test_index_is_per_module(tmp_path):
    file_naming.new_file_path(tmp_path, 'MOKE', 'Scanner', DAY).touch()
    assert file_naming.new_file_path(tmp_path, 'MOKE', 'Logger', DAY).name == 'moke_logger_20261217_000.h5'


def test_index_follows_the_largest(tmp_path):
    folder = file_naming.folder_path(tmp_path, 'MOKE', DAY)
    (folder / 'moke_scanner_20261217_004.h5').touch()
    (folder / 'moke_scanner_20261217_001.h5').touch()
    (folder / 'moke_scanner_20261217_notanindex.h5').touch()
    assert file_naming.existing_indexes(folder, 'MOKE', 'Scanner', DAY) == [1, 4]
    assert file_naming.last_file_path(tmp_path, 'MOKE', 'Scanner', DAY).name == 'moke_scanner_20261217_004.h5'
    assert file_naming.new_file_path(tmp_path, 'MOKE', 'Scanner', DAY).name == 'moke_scanner_20261217_005.h5'


def test_last_file_path_none(tmp_path):
    assert file_naming.last_file_path(tmp_path, 'MOKE', 'Scanner', DAY) is None


def test_fields_can_be_parsed_back(tmp_path):
    path = file_naming.new_file_path(tmp_path, 'MOKE bench_2', 'Data Mixer', DAY)
    assert path.stem.split(file_naming.FIELD_SEPARATOR) == ['mokebench-2', 'datamixer', '20261217', '000']


def test_notes_file_path(tmp_path):
    path = file_naming.notes_file_path(tmp_path, 'MOKE bench', DAY)
    assert path == tmp_path / 'mokebench' / '20261217' / 'mokebench_notes_20261217.jsonl'
    assert path.parent.is_dir()


def test_notes_file_path_legacy(tmp_path, default_templates):
    default_templates.update(folder_template='{year}/{date}', file_template='Dataset_{date}_{index}')
    path = file_naming.notes_file_path(tmp_path, 'MOKE', DAY)
    assert path == tmp_path / '2026' / '20261217' / 'Dataset_20261217.jsonl'


def test_template_without_index(tmp_path, default_templates):
    """A new name is always found, even if the index was forgotten in the template"""
    default_templates.update(file_template='{experiment}_{module}_{date}')
    first = file_naming.new_file_path(tmp_path, 'MOKE', 'Scanner', DAY)
    assert first.name == 'moke_scanner_20261217_000.h5'
    first.touch()
    assert file_naming.new_file_path(tmp_path, 'MOKE', 'Scanner', DAY).name == 'moke_scanner_20261217_001.h5'


def test_template_with_escaped_index(tmp_path, default_templates):
    """{{index}} is a literal text, not the field: the field is still added"""
    default_templates.update(file_template='{experiment}_{{index}}')
    first = file_naming.new_file_path(tmp_path, 'MOKE', 'Scanner', DAY)
    first.touch()
    assert first.name == 'moke_{index}_000.h5'
    assert file_naming.last_file_path(tmp_path, 'MOKE', 'Scanner', DAY) == first
    second = file_naming.new_file_path(tmp_path, 'MOKE', 'Scanner', DAY)
    assert second.name == 'moke_{index}_001.h5'
    assert file_naming.notes_file_path(tmp_path, 'MOKE', DAY).name == 'moke_{index}.jsonl'


def test_module_in_folder_template(tmp_path, default_templates):
    default_templates.update(folder_template='{experiment}/{module}/{date}')
    path = file_naming.new_file_path(tmp_path, 'MOKE', 'Scanner', DAY)
    assert path.parent == tmp_path / 'moke' / 'scanner' / '20261217'
    assert file_naming.notes_file_path(tmp_path, 'MOKE', DAY).parent == tmp_path / 'moke' / 'notes' / '20261217'


def test_default_date_read_once(tmp_path, monkeypatch):
    """Across midnight, the folder and the name of a new file still give the same day"""
    days = iter([datetime.date(2026, 12, 17), datetime.date(2026, 12, 18)] * 5)

    class FakeDate(datetime.date):
        @classmethod
        def today(cls):
            return next(days)

    monkeypatch.setattr(file_naming.datetime, 'date', FakeDate)
    path = file_naming.new_file_path(tmp_path, 'MOKE', 'Scanner')
    assert path.parent.name == path.stem.split('_')[2]


def test_current_experiment():
    with pytest.raises(TypeError):
        CurrentExperiment()
    assert CurrentExperiment.name() is None
    assert CurrentExperiment.date() == datetime.date.today()
    CurrentExperiment.set('MOKE', DAY)
    assert CurrentExperiment.name() == 'MOKE'
    assert CurrentExperiment.date() == DAY
    CurrentExperiment.clear()
    assert CurrentExperiment.name() is None
    assert CurrentExperiment.date() == datetime.date.today()
