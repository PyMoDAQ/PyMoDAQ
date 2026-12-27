# -*- coding: utf-8 -*-
"""Where the data files are saved and how they are named

The files written automatically by PyMoDAQ (h5 files of the extensions, continuous saving of the control modules,
notes of the experimenter) are put in a folder and given a name built from two templates of the configuration
(section ``[data_saving.h5file]``)::

    folder_template = "{experiment}/{date}"
    file_template = "{experiment}_{module}_{date}_{index}"

which gives, for the experiment ``MOKE bench`` and the Scanner extension, the file
``<save_path>/mokebench/20261217/mokebench_scanner_20261217_000.h5``.

The fields of the templates are:

* ``experiment``: the cleaned name of the experiment loaded in the dashboard (see :func:`clean_name`), or
  ``no_experiment_name`` of the configuration when none is loaded
* ``module``: the cleaned name of what saves: the name of the extension (its ``EXTENSION_NAME``), or
  ``viewer-<plugin>`` / ``move-<plugin>`` for the saving of a control module (``<plugin>`` is the suffix of the
  class of its plugin, ``mock`` for ``DAQ_Move_Mock``)
* ``date``: the day the file is created, ``YYYYMMDD``
* ``year``: the year of that day, ``YYYY``
* ``index``: a number on three digits, one more than the largest one already used by the files of the same folder
  whose name only differs by it

The underscore separates the fields of a file name, so that a name can be split back into its fields:
:func:`clean_name` replaces the underscores of a name by hyphens. The names as they were typed are kept in the
attributes of the root of the h5 file (``experiment`` and ``module``). The previous layout of PyMoDAQ is
``folder_template = "{year}/{date}"`` and ``file_template = "Dataset_{date}_{index}"``.
"""
import datetime
import re
import string
import unicodedata
from pathlib import Path
from typing import Optional, Union

from pymodaq_utils.config import GlobalConfig as Config
from pymodaq_utils.logger import set_logger, get_module_name

logger = set_logger(get_module_name(__file__))
config = Config()

FIELD_SEPARATOR = '_'
INDEX_DIGITS = 3

_FORBIDDEN = re.compile(r'[^a-z0-9.\-]')
_HYPHENS = re.compile(r'-{2,}')


def clean_name(name: Optional[str]) -> str:
    """Turn a name typed by a person into a part of a file or folder name

    The spaces are removed, the letters are put in lowercase and their accents removed, the underscores are
    replaced by hyphens (the underscore separates the fields of a file name) and any other character that is not a
    letter, a digit, a dot or a hyphen is removed. ``'MOKE bench_2'`` gives ``'mokebench-2'``.

    Parameters
    ----------
    name: str or None

    Returns
    -------
    str: the cleaned name, empty if nothing is left
    """
    if name is None:
        return ''
    name = unicodedata.normalize('NFKD', str(name))
    name = ''.join(char for char in name if not unicodedata.combining(char))
    name = ''.join(name.split()).lower().replace(FIELD_SEPARATOR, '-')
    name = _FORBIDDEN.sub('', name)
    name = _HYPHENS.sub('-', name)
    return name.strip('-.')


def _config_value(key: str, default: str) -> str:
    try:
        value = config('data', 'data_saving', 'h5file', key)
    except KeyError:
        value = None
    return value if value else default


def folder_template() -> str:
    return _config_value('folder_template', '{experiment}/{date}')


def file_template() -> str:
    """The template of the file names. It must hold ``{index}``, otherwise a new file could never get a free name:
    ``_{index}`` is added at its end, with a warning, when it is missing"""
    template = _config_value('file_template', '{experiment}_{module}_{date}_{index}')
    if 'index' not in [field for _, field, _, _ in string.Formatter().parse(template) if field is not None]:
        logger.warning(f'The file_template "{template}" of the configuration has no {{index}} field, '
                       f'"{FIELD_SEPARATOR}{{index}}" is added at its end')
        template = f'{template}{FIELD_SEPARATOR}{{index}}'
    return template


def experiment_field(experiment: Optional[str]) -> str:
    """The cleaned name of the experiment, or the one of the configuration used when no experiment is loaded"""
    cleaned = clean_name(experiment)
    if cleaned == '':
        cleaned = clean_name(_config_value('no_experiment_name', 'noexperiment'))
    return cleaned


def _fields(experiment: Optional[str], module: Optional[str], date: datetime.date) -> dict:
    return dict(experiment=experiment_field(experiment),
                module=clean_name(module) or 'data',
                date=date.strftime('%Y%m%d'),
                year=date.strftime('%Y'))


def folder_path(base_path: Union[str, Path], experiment: Optional[str] = None,
                date: Optional[datetime.date] = None, create: bool = True, module: Optional[str] = None) -> Path:
    """The folder where the files of an experiment are saved on a given day

    Parameters
    ----------
    base_path: str or Path
        The base folder of the saving (``save_path`` of the configuration)
    experiment: str or None
        The name of the experiment, as typed (it is cleaned here)
    date: datetime.date or None
        The day, today if None
    create: bool
        If True, the folder is created if it does not exist
    module: str or None
        What saves, only used if the folder template holds ``{module}``
    """
    if date is None:
        date = datetime.date.today()
    fields = _fields(experiment, module, date)
    relative = folder_template().format(**fields)
    path = Path(base_path).joinpath(*[part for part in re.split(r'[/\\]', relative) if part])
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


# stands for the index field in a pattern: it cannot be in a template, unlike a literal "{{index}}"
_INDEX_MARKER = '\x00'


def file_stem(experiment: Optional[str], module: Optional[str], date: Optional[datetime.date] = None,
              index: Optional[int] = 0) -> str:
    """The name of a file without its extension

    With ``index=None`` the index field is replaced by a marker character, to be used as a pattern.
    """
    if date is None:
        date = datetime.date.today()
    index_text = _INDEX_MARKER if index is None else f'{index:0{INDEX_DIGITS}d}'
    return file_template().format(index=index_text, **_fields(experiment, module, date))


def existing_indexes(folder: Path, experiment: Optional[str], module: Optional[str],
                     date: Optional[datetime.date] = None, suffix: str = '.h5') -> list:
    """The indexes already used in ``folder`` by the files of this experiment, module and day, sorted"""
    pattern = file_stem(experiment, module, date, index=None)
    before, _, after = pattern.partition(_INDEX_MARKER)
    regex = re.compile(re.escape(before) + r'(\d+)' + re.escape(after) + re.escape(suffix) + '$')
    indexes = []
    if Path(folder).is_dir():
        for path in Path(folder).iterdir():
            match = regex.match(path.name)
            if match is not None:
                indexes.append(int(match.group(1)))
    return sorted(indexes)


def last_file_path(base_path: Union[str, Path], experiment: Optional[str], module: Optional[str],
                   date: Optional[datetime.date] = None, suffix: str = '.h5') -> Optional[Path]:
    """The path of the existing file with the largest index for this experiment, module and day, None if none"""
    if date is None:
        date = datetime.date.today()  # read once: a call across midnight stays on one day
    folder = folder_path(base_path, experiment, date, create=False, module=module)
    indexes = existing_indexes(folder, experiment, module, date, suffix)
    if len(indexes) == 0:
        return None
    return folder / (file_stem(experiment, module, date, indexes[-1]) + suffix)


def new_file_path(base_path: Union[str, Path], experiment: Optional[str], module: Optional[str],
                  date: Optional[datetime.date] = None, suffix: str = '.h5') -> Path:
    """The path of a new file, with an index one more than the largest one used, its folder is created

    The returned path does not exist: the index is increased until no file has this name, so two savers of the
    same experiment and module (two dashboards for instance) do not write in the same file.
    """
    if date is None:
        date = datetime.date.today()  # read once: a call across midnight stays on one day
    folder = folder_path(base_path, experiment, date, create=True, module=module)
    indexes = existing_indexes(folder, experiment, module, date, suffix)
    index = indexes[-1] + 1 if len(indexes) > 0 else 0
    path = folder / (file_stem(experiment, module, date, index) + suffix)
    while path.exists():
        index += 1
        path = folder / (file_stem(experiment, module, date, index) + suffix)
    return path


def default_templates() -> dict:
    """The values of the configuration keys of this module when they are not changed, for tests for instance"""
    return dict(folder_template='{experiment}/{date}', file_template='{experiment}_{module}_{date}_{index}',
                no_experiment_name='noexperiment')


def notes_file_path(base_path: Union[str, Path], experiment: Optional[str] = None,
                    date: Optional[datetime.date] = None) -> Path:
    """The path of the notes file of an experiment for a given day, its folder is created

    One file per experiment and per day, in the folder of the data: ``<experiment>_notes_<date>.jsonl``. It uses
    the file template with the ``module`` field set to ``notes`` and the ``index`` field (with the separator before
    it) removed.
    """
    if date is None:
        date = datetime.date.today()
    folder = folder_path(base_path, experiment, date, create=True, module='notes')
    pattern = file_stem(experiment, 'notes', date, index=None)
    stem = re.sub(re.escape(FIELD_SEPARATOR) + '?' + _INDEX_MARKER, '', pattern).strip(FIELD_SEPARATOR)
    return folder / f'{stem}.jsonl'


class CurrentExperiment:
    """The experiment loaded in the dashboard of this process, and the day it was loaded

    The dashboard sets it when an experiment is loaded (:meth:`set`) and clears it when it quits. The savers that are
    not given an experiment name (control modules, extensions) and the notes file use it.
    """
    _name: Optional[str] = None
    _date: Optional[datetime.date] = None

    def __init__(self):
        raise TypeError('CurrentExperiment is not meant to be instantiated, use its class methods')

    @classmethod
    def set(cls, name: Optional[str], date: Optional[datetime.date] = None):
        cls._name = name if name else None
        cls._date = (date if date is not None else datetime.date.today()) if cls._name is not None else None

    @classmethod
    def clear(cls):
        cls.set(None)

    @classmethod
    def name(cls) -> Optional[str]:
        return cls._name

    @classmethod
    def date(cls) -> datetime.date:
        """The day the experiment was loaded, today if none is loaded"""
        return cls._date if cls._date is not None else datetime.date.today()
