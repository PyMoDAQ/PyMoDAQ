import os
import tempfile
from pathlib import Path

# pytest-xdist: every worker gets its own home and system-wide folders, otherwise the workers create and rewrite the
# same .pymodaq config files at the same time (half-written toml files, files locked by another worker on Windows).
# Done before any pymodaq import: the config folders are found at import time.
if 'PYTEST_XDIST_WORKER' in os.environ:
    _worker_home = Path(tempfile.gettempdir(), 'pymodaq_tests', os.environ.get('PYTEST_XDIST_TESTRUNUID', 'run'),
                        os.environ['PYTEST_XDIST_WORKER'])
    (_worker_home / 'ProgramData').mkdir(parents=True, exist_ok=True)
    os.environ['HOME'] = os.environ['USERPROFILE'] = str(_worker_home)
    os.environ['PROGRAMDATA'] = str(_worker_home / 'ProgramData')


import pytest

os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu"


@pytest.hookimpl(trylast=True)
def pytest_runtest_teardown(item, nextitem):
    """Run the deferred deletions once the fixtures are torn down

    pytest-qt and the fixtures close their widgets with ``deleteLater``, but processEvents does not run deferred
    deletions: without this, the closed windows pile up from test to test and every garbage collection gets slower
    (minutes on PySide6 CI).
    """
    from qtpy import QtCore
    if QtCore.QCoreApplication.instance() is not None:
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


@pytest.fixture(autouse=True)
def isolated_notes(tmp_path, monkeypatch):
    """The notes manager is made with the first app: no test writes in the real notes file of the day, and the
    manager does not outlive the test"""
    from pymodaq_gui.h5modules.notes_file import NotesFile
    from pymodaq_gui.utils.notes_manager import NotesManager
    original = NotesFile.file_path
    monkeypatch.setattr(NotesFile, 'file_path',
                        staticmethod(lambda base_dir=None: original(base_dir) if base_dir else tmp_path / 'notes.jsonl'))
    yield
    manager = NotesManager.existing()
    if manager is not None:
        manager.close()
