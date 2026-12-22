"""The notes of the experimenter are written in the h5 file of the apps and by the saver workers"""
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest
from qtpy import QtWidgets

from pymodaq_data.h5modules.note_events import NoteEvents, NoteInfo
from pymodaq_data.h5modules.saving import H5SaverLowLevel
from pymodaq_gui.managers.runner_thread_manager import ThreadWorker
from pymodaq_gui.utils.app_worker import ExtensionWorker, SaverWorker
from pymodaq_gui.utils.custom_app import CustomApp


@pytest.fixture
def h5saver(tmp_path):
    saver = H5SaverLowLevel()
    saver.init_file(file_name=tmp_path.joinpath('notes.h5'), new_file=True)
    yield saver
    saver.close_file()


class TestSaverWorker:
    def test_note_is_written_and_counted_as_a_job(self, h5saver):
        worker = SaverWorker(saver=SimpleNamespace(h5saver=h5saver))
        done = []
        worker.n_jobs_done_signal.connect(lambda name, n: done.append((name, n)))
        note = NoteInfo('laser unstable')

        worker.save_note(note)

        assert NoteInfo.from_json(h5saver.get_set_logger().read()[0]) == note
        assert done == [('SaverWorker', 1)]

    def test_note_for_a_closed_file_is_counted_but_not_written(self, h5saver):
        worker = SaverWorker(saver=SimpleNamespace(h5saver=h5saver))
        done = []
        worker.n_jobs_done_signal.connect(lambda name, n: done.append(n))
        h5saver.close_file()

        worker.save_note(NoteInfo('too late'))

        assert done == [1]

    def test_failing_write_does_not_stop_the_worker(self):
        broken = SimpleNamespace(h5saver=MagicMock(add_note=MagicMock(side_effect=RuntimeError('boom'))))
        worker = SaverWorker(saver=broken)
        done = []
        worker.n_jobs_done_signal.connect(lambda name, n: done.append(n))

        worker.save_note(NoteInfo('x'))

        assert done == [1]


class TestExtensionWorker:
    def test_emit_note_sends_it_to_the_saver_worker_and_counts_the_job(self):
        settings = {}  # records the pending jobs, as the settings of the app do
        worker = ExtensionWorker(SimpleNamespace(settings=settings))
        worker.thread_manager.n_jobs[SaverWorker.name] = 2
        worker.saver_worker = SaverWorker(saver=SimpleNamespace())
        worker.thread_manager.workers[SaverWorker.name] = worker.saver_worker  # it is running
        worker.thread_manager.worker_threads[SaverWorker.name] = SimpleNamespace(isRunning=lambda: True)
        received = []
        worker.saver_worker.note_to_save_signal.connect(received.append)
        note = NoteInfo('x')

        assert worker.emit_note_to_save(note) is True

        assert received == [note]
        assert worker.thread_manager.n_jobs[SaverWorker.name] == 3
        assert settings[SaverWorker.worker_setting_name, 'worker_tasks'] == 3  # stop() waits for the note

    def test_note_is_not_taken_when_the_thread_of_the_saver_did_not_start(self):
        worker = ExtensionWorker(SimpleNamespace())
        worker.thread_manager.n_jobs[SaverWorker.name] = 2
        worker.saver_worker = SaverWorker(saver=SimpleNamespace())
        worker.thread_manager.workers[SaverWorker.name] = worker.saver_worker
        worker.thread_manager.worker_threads[SaverWorker.name] = SimpleNamespace(isRunning=lambda: False)
        assert worker.emit_note_to_save(NoteInfo('x')) is False
        assert worker.thread_manager.n_jobs[SaverWorker.name] == 2

    def test_note_is_not_taken_when_the_saver_worker_is_not_running(self):
        worker = ExtensionWorker(SimpleNamespace())
        worker.thread_manager.n_jobs[SaverWorker.name] = 2
        assert worker.emit_note_to_save(NoteInfo('never started')) is False
        worker.saver_worker = SaverWorker(saver=SimpleNamespace())  # created, but its thread is gone
        assert worker.emit_note_to_save(NoteInfo('terminated')) is False
        assert worker.thread_manager.n_jobs[SaverWorker.name] == 2


class NotesApp(CustomApp):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setup_ui()

    def setup_docks_and_widgets(self):
        pass

    def setup_menus_and_toolbars(self, menubar=None):
        pass

    def setup_actions(self):
        pass

    def connect_things(self):
        pass


@pytest.fixture
def app(qtbot):
    main_window = QtWidgets.QMainWindow()
    qtbot.addWidget(main_window)
    my_app = NotesApp(main_window)
    yield my_app
    NoteEvents.unregister(my_app._note_listener_name)


class TestCustomApp:
    def test_app_is_registered_in_the_notes_registry(self, app):
        assert app._note_listener_name in NoteEvents.names()

    def test_quit_unregisters_the_app(self, app):
        app.quit_fun()
        assert app._note_listener_name not in NoteEvents.names()

    def test_note_is_not_written_when_no_file_is_open(self, app):
        assert app.h5_manager.opened_h5saver() is None
        NoteEvents.notify_note(NoteInfo('x'))  # nothing opened, nothing created
        assert app.h5_manager.opened_h5saver() is None

    def test_note_is_written_directly_in_the_open_file(self, app, h5saver):
        app.h5_manager._h5saver = h5saver
        note = NoteInfo('laser unstable', tag='bad')

        NoteEvents.notify_note(note)

        assert [NoteInfo.from_json(text) for text in h5saver.get_set_logger().read()] == [note]

    def test_note_goes_to_the_writer_of_a_running_worker(self, app, h5saver):
        app.h5_manager._h5saver = h5saver
        received = []
        app.set_note_writer(lambda note: received.append(note) or True)
        note = NoteInfo('x')

        NoteEvents.notify_note(note)

        assert received == [note]
        assert len(h5saver.get_set_logger()) == 0  # the worker writes it, not the app

        app.set_note_writer(None)
        NoteEvents.notify_note(NoteInfo('y'))
        assert len(h5saver.get_set_logger()) == 1

    def test_note_is_written_by_the_app_when_the_writer_does_not_take_it(self, app, h5saver):
        app.h5_manager._h5saver = h5saver
        app.set_note_writer(lambda note: False)  # the worker is gone but the writer was not reset

        NoteEvents.notify_note(NoteInfo('x'))

        assert len(h5saver.get_set_logger()) == 1

    def test_failing_writer_does_not_stop_the_app(self, app, h5saver):
        app.h5_manager._h5saver = h5saver

        def broken(note):
            raise RuntimeError('boom')

        app.set_note_writer(broken)
        NoteEvents.notify_note(NoteInfo('x'))  # logged, no exception

    def test_log_note_goes_to_the_listeners_and_the_file(self, app, h5saver):
        app.h5_manager._h5saver = h5saver
        received = []
        NoteEvents.register('test', received.append)
        try:
            note = app.log_note('laser back', tag='good')
        finally:
            NoteEvents.unregister('test')

        assert received == [note] and note.tag == 'good' and note.groups == ()
        assert [NoteInfo.from_json(t) for t in h5saver.get_set_logger().read()] == [note]
        assert not np.isnan(np.squeeze(h5saver.get_set_logger_time().read())).any()
