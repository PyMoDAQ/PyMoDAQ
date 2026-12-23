"""Loaded by pytest before the conftest files of the packages, for the tests of every package"""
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
