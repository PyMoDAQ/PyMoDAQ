"""WorkerThreadManager: the threads of the workers of an app"""
from pymodaq_gui.managers.runner_thread_manager import ThreadWorker, WorkerThreadManager


def is_deleted(worker: ThreadWorker) -> bool:
    try:
        worker.objectName()
    except RuntimeError:  # its C++ object is deleted
        return True
    return False


def started_worker(qtbot) -> tuple[WorkerThreadManager, ThreadWorker]:
    manager = WorkerThreadManager()
    worker = ThreadWorker()
    manager.create_thread_for_worker('worker', worker, start_thread=True)
    qtbot.waitUntil(manager.get_thread('worker').isRunning, timeout=2000)
    return manager, worker


def test_an_exited_worker_is_deleted_when_asked(qtbot):
    """Its thread deletes it while ending: deleted after the thread ended, it never was"""
    manager, worker = started_worker(qtbot)

    manager.exit_worker_thread('worker', delete_worker=True)

    qtbot.waitUntil(lambda: is_deleted(worker), timeout=2000)
    assert manager.get_worker('worker') is None


def test_an_exited_worker_is_kept_by_default(qtbot):
    manager, worker = started_worker(qtbot)

    manager.exit_worker_thread('worker')

    qtbot.wait(200)
    assert not is_deleted(worker)
