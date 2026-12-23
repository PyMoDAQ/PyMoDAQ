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

import gc
import pytest


def pytest_configure(config):
    """Run the garbage collection from the main thread only

    The automatic garbage collection runs in whichever thread allocates. With the hardware threads of the control
    modules it destroyed Qt objects owned by the main thread (parameter trees, timers) from another thread
    ("QObject::killTimer: Timers cannot be stopped from another thread"), which corrupted the heap and made the
    PySide6 CI crash at random. It is run explicitly at the end of each test instead.
    """
    gc.disable()


def pytest_collection_finish(session):
    """Leave the objects made by the imports out of the garbage collections run after each test

    Everything imported to collect the tests lives until the end of the session: without the freeze, the full
    collection at the end of each test went through all of it again (0.12 s a test, half the time of the suite).
    """
    gc.freeze()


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
    gc.collect()


#
# def _cleanup_qt_core():
#     """
#     Dynamically detects the active Qt backend in the current matrix run
#     and aggressively flushes/destroys remaining C++ environments.
#     """
#     # Supported Qt backends across the testing matrix
#     backends = ['PySide6', 'PyQt6', 'PyQt5']
#
#     for backend in backends:
#         try:
#             # Dynamically import the core module of the active backend
#             mod = __import__(f"{backend}.QtCore", fromlist=["QCoreApplication"])
#             app = mod.QCoreApplication.instance()
#
#             if app is not None:
#                 # Flush any pending events or delayed signals in the main event loop
#                 app.processEvents()
#
#
#                 # Attempt to safely close and destroy lingering UI widgets (ParameterTrees, Windows, etc.)
#                 try:
#                     widgets_mod = __import__(f"{backend}.QtWidgets", fromlist=["QApplication"])
#                     for widget in widgets_mod.QApplication.topLevelWidgets():
#                         if hasattr(widget, 'close'):
#                             try:
#                                 widget.close()
#                             except Exception:
#                                 pass
#                         if hasattr(widget, 'deleteLater'):
#                             widget.deleteLater()  # Schedule full C++ memory deletion
#
#                     # Process the deleteLater events immediately while the loop is still alive
#                     app.processEvents()
#                 except Exception:
#                     pass
#
#                 # Signal the application loop to quit and remove the reference
#                 app.quit()
#                 del app
#                 break  # Stop checking once the active backend is processed
#         except ImportError:
#             continue
#
#
# @pytest.fixture(autouse=True)
# def per_test_cleaner():
#     """
#     Runs automatically after EVERY single test case.
#     Prevents the 'snowball effect' where lingering references trigger random crashes mid-suite.
#     """
#     yield
#     # Force immediate garbage collection of temporary domain models and parameters
#     gc.collect()
#     try:
#         _cleanup_qt_core()
#     except Exception:
#         pass
#
#
# def pytest_sessionfinish(session, exitstatus):
#     """
#     Pytest lifecycle hook executed right BEFORE the coverage report is processed.
#     Breaks global registries that pytest-cov would otherwise trap in memory.
#     """
#     try:
#         from pyqtgraph.parametertree import Parameter
#         # Clear pyqtgraph's global dictionary cache containing your custom registered parameters
#         Parameter.PARAM_TYPES = {}
#     except Exception:
#         pass
#
#     # Flush memory before coverage locks the thread context
#     gc.collect()
#     _cleanup_qt_core()
#
#
# def pytest_unconfigure(config):
#     """
#     Final ultimate safety net executed right before the Python interpreter exits.
#     Ensures PySide/PyQt and Python close down in an orderly chronological sequence.
#     """
#     _cleanup_qt_core()
#     gc.collect()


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
