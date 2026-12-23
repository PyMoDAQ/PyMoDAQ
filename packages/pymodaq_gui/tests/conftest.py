import os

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
