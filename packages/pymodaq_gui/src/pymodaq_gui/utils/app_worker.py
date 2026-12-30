import numpy as np
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional
from qtpy import QtCore
from qtpy.QtCore import QObject, Signal

from pymodaq_data import DataToExport, Axis
from pymodaq_data.h5modules.data_saving import DataLoader, DataBundle, DataToExportSaver, DataToExportExtendedSaver, \
    DataToExportEnlargeableSaver, DataToExportTimedSaver
from pymodaq_data.h5modules.note_events import NoteInfo
from pymodaq_gui.h5modules.saving import H5Saver
from pymodaq_gui.managers.h5manager import H5Manager

from pymodaq_gui.managers.runner_thread_manager import WorkerThreadManager, ThreadWorker, DataForProcessor, \
    get_thread_params

from pymodaq_gui.parameter import Parameter
from pymodaq_gui.utils import CustomApp
from pymodaq_gui.utils.custom_app import WorkFlowActions
from pymodaq_utils.logger import set_logger, get_module_name
from pymodaq_utils.utils import ThreadCommand

logger = set_logger(get_module_name(__file__))


# the savers a SaverWorker can use
SaverTypes = (DataToExportSaver | DataToExportExtendedSaver |
              DataToExportEnlargeableSaver | DataToExportTimedSaver)

if TYPE_CHECKING:  # only for the annotations, pymodaq_gui does not depend on pymodaq at run time
    from pymodaq.utils.managers.modules import ModulesManager




class SaverWorker(ThreadWorker):
    """ Worker in separated thread receiving the data ad DataBundle
    and adding them into the extended or enlargeable arrays within a H5file using one of the
    ExtensionSaver module saver

    Note
    ----
    The type of the saver is only hinted with the DataToExport savers (SaverTypes) the worker
    relies on. It can also be an object of a higher level, such as the extension savers of pymodaq
    (ScanSaver, LoggerSaver, OptimizerSaver...), as long as it provides the same saving interface.
    """

    nav_axes_signal = Signal(list)
    note_to_save_signal = Signal(NoteInfo)
    worker_setting_name: str = 'saver_worker'
    name = 'SaverWorker'
    params = get_thread_params(worker_setting_name)

    def __init__(self, saver: SaverTypes, parent = None):
        super().__init__(parent)

        self.saver: SaverTypes = saver
        self.data_to_save_signal.connect(self.save_data, QtCore.Qt.ConnectionType.QueuedConnection)
        self.nav_axes_signal.connect(self.add_nav_axes, QtCore.Qt.ConnectionType.QueuedConnection)
        self.note_to_save_signal.connect(self.save_note, QtCore.Qt.ConnectionType.QueuedConnection)

    @QtCore.Slot(DataBundle)
    def save_data(self, data: DataBundle):
        self.saver.add_data_bundle(data)

        self._n_jobs_done += 1
        self.n_jobs_done_signal.emit(self.name, self._n_jobs_done)

    @QtCore.Slot(NoteInfo)
    def save_note(self, note: NoteInfo):
        """ Write a note of the experimenter in the h5 file, in the order of the data already received

        It counts as one job, as a bundle of data does. A note that cannot be written (the file is closed
        for instance) is logged and lost for the file: the other places where the note is kept do not depend on it.
        """
        try:
            h5saver = self.saver.h5saver
            if h5saver.isopen():
                h5saver.add_note(note)
            else:
                logger.debug(f'The note of {note.time} is not written: the h5 file is closed')
        except Exception as e:
            logger.warning(f'The note of {note.time} could not be written in the h5 file: {e}')

        self._n_jobs_done += 1
        self.n_jobs_done_signal.emit(self.name, self._n_jobs_done)

    @QtCore.Slot(list)
    def add_nav_axes(self, axes: list[Axis]):
        """ Particular case of the ScanSaver where the Navigations axes are the
        same for all nodes and can therefore be added beforehand"""
        self.saver.add_nav_axes(axes)


class ProcessorWorker(ThreadWorker):
    worker_setting_name: str = 'processor_worker'
    name = 'ProcessorWorker'

    params = get_thread_params(worker_setting_name)

    def __init__(self, h5saver: H5Saver, parent = None):
        super().__init__(parent)

        self.h5saver = h5saver
        self._data_loader = DataLoader(h5saver, swmr_mode=True)

        self.data_to_process_signal.connect(self.do_process_data, QtCore.Qt.ConnectionType.QueuedConnection)
        self._n_jobs_done = 0

    def do_process_data(self, info: DataForProcessor):
        """ To be reimplemented to process data before reemission using processed_data_signal"""
        pass
        #todo Add the line below eventually adapted!
        dte_out = DataToExport('processed')
        self._n_jobs_done += 1
        self.n_jobs_done_signal.emit(self.name, self._n_jobs_done)
        self.data_processed_signal.emit(dte_out)



class ExtensionWorker(QObject):
    """
        =========================== ========================================

        =========================== ========================================

    """
    _workers_done = QtCore.Signal()
    workers_terminated = QtCore.Signal()

    has_data_processor = False


    #TODO: add params class attribute of the different ThreadWorker you're using as top children in the extension settings


    def __init__(self, app: CustomApp, parent=None):

        """
        DAQScanAcquisition deal with the acquisition part of daq_scan, that is transferring commands to modules,
        getting back data, saviong and letting know th UI about the scan status

        """

        super().__init__(parent)
        self._app = app

        self.thread_manager = WorkerThreadManager(parent=self)

        self.saver_worker: SaverWorker = None
        self._processor_worker: ProcessorWorker = None
        self._processor_worker_class: type[ProcessorWorker] = ProcessorWorker

        self.n_tasks: dict[str, int] = {}
        self._data_preparers: list[Callable[[DataBundle], DataBundle | None]] = []

        self._running = False
        self.workers_terminated.connect(self._on_workers_terminated)

    @property
    def processor_worker(self) -> ProcessorWorker:
        return self._processor_worker

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def h5_manager(self) -> H5Manager:
        """ Convenience property"""
        return self._app.h5_manager

    @property
    def modules_manager(self) -> 'ModulesManager':
        """ Convenience property"""
        return self._app.modules_manager

    @property
    def settings(self) -> Parameter:
        return self._app.settings

    @property
    def module_and_data_saver(self) -> SaverTypes:
        """ Convenience property"""
        return self._app.module_and_data_saver

    def add_data_preparer(self, preparer: Callable[[DataBundle], DataBundle | None]):
        """ Register a function called by :meth:`run_data_preparers` for every bundle to be saved

        It allows to act on the data without subclassing the worker. The function receives the bundle and returns
        the bundle to be saved, or None if it modified the bundle in place. The functions are called in the order of
        their registration. Do nothing if the function is already registered.
        """
        if preparer not in self._data_preparers:
            self._data_preparers.append(preparer)

    def remove_data_preparer(self, preparer: Callable[[DataBundle], DataBundle | None]):
        """ Unregister a function added with :meth:`add_data_preparer` (ignored if it is not registered)"""
        if preparer in self._data_preparers:
            self._data_preparers.remove(preparer)

    def run_data_preparers(self, bundle: DataBundle) -> DataBundle:
        """ Pass the bundle through the functions registered with :meth:`add_data_preparer`, in order

        Called by :meth:`emit_data_to_save`, not meant to be reimplemented. Returns the resulting bundle (the bundle
        unchanged if there are no functions).
        """
        for preparer in list(self._data_preparers):
            result = preparer(bundle)
            if result is not None:
                bundle = result
        return bundle

    def prepare_data_to_save(self, bundle: DataBundle) -> DataBundle:
        """ Hook called just before a bundle is sent to the SaverWorker, to be reimplemented

        Use it to add metadata (for instance with :meth:`DataWithAxes.add_extra_attribute`), add data or filter
        what is going to be saved. The default implementation does nothing and returns the bundle. There is no need
        to call the parent method: the functions registered with :meth:`add_data_preparer` are run separately by
        :meth:`run_data_preparers`, before this hook.

        Notes
        -----
        * It is called by :meth:`emit_data_to_save`, so for every bundle saved by the extension, and runs in the
          thread of this worker (the GUI thread for most extensions): keep it short.
        * The bundle can be modified in place. Return the bundle to be saved.
        * The attributes of the saved arrays are written when the arrays are created, that is with the first
          bundle of an acquisition: annotating only once is enough (the scan sets ``bundle.save_index``).
        """
        return bundle

    def emit_data_to_save(self, bundle: DataBundle):
        """ Send a bundle to the SaverWorker after :meth:`run_data_preparers` then :meth:`prepare_data_to_save`

        Extensions should use it instead of emitting ``saver_worker.data_to_save_signal`` directly.
        """
        bundle = self.run_data_preparers(bundle)
        self.saver_worker.data_to_save_signal.emit(self.prepare_data_to_save(bundle))

    def emit_note_to_save(self, note: NoteInfo) -> bool:
        """ Send a note of the experimenter to the SaverWorker, to be written in the h5 file after the data sent before

        It is counted as a job of the saver, so the file is not closed before the note is written. It is the function
        used by the app to write the notes (see ``CustomApp.write_note``) while the worker is running.

        Returns
        -------
        bool
            False if the saver worker is not running (not started, or already terminated): the note is not taken
        """
        if self.saver_worker is None or self.thread_manager.get_worker(SaverWorker.name) is not self.saver_worker:
            return False
        thread = self.thread_manager.get_thread(SaverWorker.name)
        if thread is None or not thread.isRunning():  # a thread that could not start would never write the note
            return False
        self.thread_manager.n_jobs[SaverWorker.name] += 1
        # the pending jobs are seen by stop() through the setting of the worker, not only once a job is done
        self.update_worker_ntask(SaverWorker.name, self.saver_worker._n_jobs_done)
        self.saver_worker.note_to_save_signal.emit(note)
        return True

    def start(self):
        self._running = True
        for worker_name in self.thread_manager.n_jobs:
            self.thread_manager.n_jobs[worker_name] = 0

        if self._app.has_action('start'):
            self._app.set_action_enabled('start', False)
        self._init_saver_worker_and_start_it()
        if self.has_data_processor:
            self._init_processor_worker_and_start_it()
        self._start()

    def pause(self, do_pause: bool = True):
        if do_pause:
            self._running = False
        else:
            self._running = True

        if do_pause:
            message = "Extension has been paused"
        else:
            message = "Extension resumed"

        self._update_status(message)
        try:
            self.modules_manager.enable_modules(do_pause)
        except AttributeError:
            pass
        self._pause(do_pause)

    def stop(self, msg: str = None):
        self._running = False

        try:  # 0 give the controls of the modules back to the user as soon as the stop is fired
            self.modules_manager.enable_modules(True)
        except AttributeError:
            pass

        try:  # 1 immediately stop the emission of data to the saver worker
            if self.saver_worker is not None:
                self.saver_worker.data_to_save_signal.disconnect(self.saver_worker.save_data)
        except (TypeError, AttributeError):
            pass

        try:  # 2 immediately stop the emission of data to the processor worker
            if self.has_data_processor:
                self.processor_worker.data_to_process_signal.disconnect(self._processor_worker.do_process_data)
        except (TypeError, AttributeError):
            pass

        self._stop(msg)

        try:
            self.modules_manager.connect_actuators(False)
            self.modules_manager.connect_detectors(False)
        except AttributeError:
            pass

        # 3 terminate the saver worker once its queue is empty
        saving_pending = self.settings[SaverWorker.worker_setting_name, 'worker_tasks'] != 0
        if saving_pending:
            self._workers_done.connect(self.terminate_workers)
        else:
            self.terminate_workers()

        # 4 update the GUI: Start stays disabled while the data are still being saved (see terminate_workers)
        self._app.enable_workflow_actions(True,
                                         excepted=(WorkFlowActions.START,) if saving_pending else (),
                                         opposite=WorkFlowActions.PAUSE)
        self._update_status(msg)
        if saving_pending:
            self._update_status("The run is over, the data are still being saved...")

    def _init_saver_worker_and_start_it(self):
        try:
            self._workers_done.disconnect(self.terminate_workers)
        except TypeError:
            pass

        # managing saver worker
        self.module_and_data_saver.h5saver = self._app.h5saver
        self.n_tasks[SaverWorker.name] = 0
        self.saver_worker = SaverWorker(saver=self.module_and_data_saver, )
        self._app.set_note_writer(self.emit_note_to_save)  # the notes are written by the saver worker while it runs
        self.thread_manager.create_thread_for_worker(SaverWorker.name, self.saver_worker)
        self.saver_worker.n_jobs_done_signal.connect(self.update_worker_ntask)
        self.thread_manager.start_thread(SaverWorker.name)
        self.settings[SaverWorker.worker_setting_name, 'worker_running'] = True

    def _init_processor_worker_and_start_it(self):
        try:
            self._workers_done.disconnect(self.terminate_workers)
        except TypeError:
            pass

        # managing processor worker
        self.module_and_data_saver.h5saver = self._app.h5saver
        self.n_tasks[self._processor_worker_class.name] = 0
        self._processor_worker = self._processor_worker_class(h5saver=self.h5_manager.h5saver, )
        self.thread_manager.create_thread_for_worker(self._processor_worker_class.name, self._processor_worker)
        self._processor_worker.n_jobs_done_signal.connect(self.update_worker_ntask)
        self.thread_manager.start_thread(self._processor_worker_class.name)
        self.settings[self._processor_worker_class.worker_setting_name, 'worker_running'] = True

    @QtCore.Slot(str, int)
    def update_worker_ntask(self, worker_name: str, n_saved: int):
        self.n_tasks[worker_name] = self.thread_manager.n_jobs[worker_name] - n_saved
        if worker_name in self.thread_manager.workers:
            self.settings[self.thread_manager.get_worker(worker_name).worker_setting_name, 'worker_tasks'] = (
                self.n_tasks)[worker_name]

        if np.all([n_task == 0 for n_task in self.n_tasks.values()]):
            self._workers_done.emit()

    def terminate_workers(self):
        """ Will terminate/close/stops a few things when the worker is done working"""
        # stopping the plotting before flushing/closing the file
        # 1 disconnecting the connection to here (fired once)
        try:
            self._workers_done.disconnect(self.terminate_workers)
        except TypeError:
            pass
        if self.saver_worker is None:  # already terminated (a stop after the end of the run): nothing left to do
            return
        # 2 disconnecting the connection to the worker update
        if self.has_data_processor:
            self._processor_worker.n_jobs_done_signal.disconnect(self.update_worker_ntask)
        self.saver_worker.n_jobs_done_signal.disconnect(self.update_worker_ntask)

        # 3 quit the threads managing the data saving and data processing
        self._app.set_note_writer(None)  # from now on, the notes are written by the app itself
        if self.has_data_processor:
            self.thread_manager.exit_worker_thread(ProcessorWorker.name, delete_worker=True)
        self.thread_manager.exit_worker_thread(SaverWorker.name, delete_worker=True)
        # deleted with their threads: a later stop (the end of a batch...) must not touch them
        self.saver_worker = None
        self._processor_worker = None

        # 4 taking a picture of the extension, flushing/closing the file to be able to create new groups...
        saving_id = self._current_saving_id()
        snapshot_path = self._take_snapshot(saving_id)
        self.h5_manager.close_file()
        self.h5_manager.update_file_status_led()
        self._end_saving(snapshot_path, saving_id)

        # 5 updating GUI info
        if self._app.has_action(WorkFlowActions.START):
            self._app.set_action_enabled(WorkFlowActions.START, True)
        self.settings[SaverWorker.worker_setting_name, 'worker_running'] = False
        if self.has_data_processor:
            self.settings[self._processor_worker_class.worker_setting_name, 'worker_running'] = False

        self.workers_terminated.emit()

    def _current_saving_id(self) -> Optional[str]:
        """The id of the last saving of the app that did not end (None if there is none)"""
        return self._app.current_saving_id()

    def _take_snapshot(self, saving_id: Optional[str]) -> Optional[Path]:
        """Save the picture of the extension (see ``CustomApp.snapshot_widget``) and return its path, or None

        The picture is of the given saving, and is taken in the thread of the user interface.
        """
        if saving_id is None:
            return None
        return self._app.take_saving_snapshot(saving_id)

    def _end_saving(self, snapshot_path: Optional[Path], saving_id: Optional[str]):
        """Tell that the given saving of this worker is over (the extension has finished writing it)"""
        if saving_id is not None:
            self._app.notify_saving_end(snapshot_path, saving_id)

    def _on_workers_terminated(self):
        """ Method to reimplement to finalize things after all workers terminated their jobs in their threads

        """
        pass


    def _update_status(self, msg: str):
        """ convenience method to update the status display
        To be reimplemented"""
        pass


    def _start(self):
        """ To be reimplemented with specifics of your Worker

        Is called automatically after self.start
        """
        raise NotImplementedError

    def _pause(self, do_pause: bool = True):
        """ To be reimplemented with specifics of your Worker

        Is called automatically after self.pause
        """
        raise NotImplementedError

    def _stop(self, msg: str = None):
        """ To be reimplemented with specifics of your Worker

        Is called automatically after self.stop

        You should add in here all signal disconnection and other cleaning things. H5 cleaning
        is handled in the self.stop generic method
        """
        raise NotImplementedError