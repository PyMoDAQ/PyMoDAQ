import inspect
from pathlib import Path
import sys
from typing import Any, Callable, Union, TYPE_CHECKING, Dict, List, Optional, Iterable
import weakref

import qt_themes
from qt_themes import Theme
from qtpy.QtCore import QObject, QLocale
from qtpy import QtCore, QtWidgets
from pymodaq_gui.utils.enums import MenuToolbarNames

from pymodaq_data.h5modules.data_saving import DataToExportSaver
from pymodaq_data.h5modules.note_events import NoteEvents, NoteInfo
from pymodaq_data.h5modules.saving_events import SavingEventsMixin
from pymodaq_gui.h5modules.saving import H5Saver
from pymodaq_gui.managers.runner_thread_manager import WorkerThreadManager
from pymodaq_gui.managers.h5manager import FileStatus, H5Manager, FileAction
from pymodaq_utils.config import GlobalConfig as Config
from pymodaq_utils.enums import StrEnum
from pymodaq_utils.logger import set_logger, get_module_name
from pymodaq_utils.config import get_set_path, get_set_local_dir
from pymodaq_utils.warnings import deprecation_msg
from pymodaq_utils.help import get_help_text

from pymodaq_gui.utils.dock import DockArea, Dock
from pymodaq_gui.managers.action_manager import ActionManager
from pymodaq_gui.managers.parameter_manager import ParameterManager
from pymodaq_gui.parameter import ParameterTree
from pymodaq_gui.utils.splash import get_splash_sc
from pymodaq_gui.utils.styling import ThemeColor

logger = set_logger(get_module_name(__file__))
config = Config()


class WorkFlowActions(StrEnum):
    """Names of the actions created by :meth:`CustomApp.setup_workflow_actions`"""
    START = 'start'
    STOP = 'stop'
    PAUSE = 'pause'
    LOG = 'log'


JOURNAL_ACTION_NAME = 'Journal/Notes'  # text of the Tools menu entry that shows the Notes


class CustomApp(QObject, ActionManager, ParameterManager):
    """Base Class to ease the implementation of User Interfaces

    Inherits the MixIns ActionManager and ParameterManager classes. You have to subclass some methods and make
    concrete implementation of a given number of methods:

    * setup_docks_and_widgets: to code the widget layout of your Application using Docks (and the DockArea)
      or other widgets
    * setup_menus_and_toolbars: to create the menus and the toolbar associated with actions (see setup_actions)
    * setup_actions:  add actions (see :class:`pymodaq_gui.managers.action_manager.ActionManager`) or widgets and optionally add them
      to toolbar and menu
    * connect_things: to connect signals and slots. Either from actions
      (:meth:`pymodaq_gui.managers.action_manager.ActionManager.connect_action`)
      or direct signal connection

    Other methods to reimplement, related to Parameter management

    * value_changed: non mandatory, see :class:`pymodaq.utils.managers.parameter_manager.ParameterManager`
    * child_added: non mandatory, see :class:`pymodaq.utils.managers.parameter_manager.ParameterManager`
    * param_deleted: non mandatory, see :class:`pymodaq.utils.managers.parameter_manager.ParameterManager`

    Depending on the object type, the mainwindow and dockarea attributes may be None

    if parent is:

    * None or QWidget, the attributes will be
        * parent = QWidget
        * maindow = None
        * dockarea = None
    * DockArea, the attributes will be
        * parent = DockArea
        * maindow = QMainWindow
        * dockarea = DockArea
    * QMainWindow, the attributes will be
        * parent = QMainWindow
        * maindow = QMainWindow
        * dockarea = None


    Attributes
    ----------
    title: str
        Get/set the app title
    parent: QWidget, QMainWindow or DockArea
    mainwindow: QMainWindow
        the parent QMainWindow
    dockarea: DockArea
        The underlying DockArea (as central widget of the QMainWindow)
    menubar: QMenuBar
        The QMainWindow menubar
    statusbar: QStatusBar
        The QMainWindow statusbar
    splash_sc: QtWidgets.QSplashScreen
        A splash screen to be used to display information
    get_theme: method
        Returns the current QApplication theme, see qt_themes package


    Parameters
    ----------
    parent: None, QWidget, QMainWindow or DockArea


    tree: ParameterTree
        an optional Custom ParameterTree
    title: str
        The title of the Application instance
    toolbar: QTtWidgets.QToolbar
        a toolbar from another parent application
    create_app_toolbar: bool
        If True (default) will create a default toolbar with the name of the application as reference and title
    add_toolbar_break: bool
        If True, will add a break in the QToolbarArea before adding the toolbar
    create_app_menu: bool
        If True (default is False) will create a default menu in the menubar with the name of the
        application as reference and title

    See Also
    --------
    :class:`pymodaq.utils.managers.action_manager.ActionManager`,
    :class:`pymodaq.utils.managers.parameter_manager.ParameterManager`,
    """

    log_signal = QtCore.Signal(str)
    _note_signal = QtCore.Signal(object)  # NoteInfo: the notes are written in the thread of the app
    show_h5file_statusbar_widgets = False
    emit_file_events = True  # the h5 files of the app are files of the experiment: announced to the H5FileEvents
    add_notes_to_tools_menu = True  # add the action showing the Notes of the experimenter to the Tools menu
    notes_shortcut: Optional[str] = 'Ctrl+J'  # its shortcut in the window of the app, None for no shortcut
    show_workflow_actions = False

    h5_base_group_name = 'AppData'  # rename that in your app/extension to give a meaningful name to your base group
    params: List[Any] = []  # the parameters (list of dicts) shown in the settings tree

    parent: Any  # DockArea, QMainWindow or QWidget, as given to __init__
    mainwindow: QtWidgets.QMainWindow  # None if the parent is not a DockArea or a QMainWindow
    dockarea: DockArea  # None if the parent is not a DockArea or a QMainWindow

    def __init__(self, parent: Union[DockArea, QtWidgets.QMainWindow, QtWidgets.QWidget, None] = None,
                 tree: Optional[ParameterTree] = None, title: Optional[str] = None,
                 toolbar: Optional[QtWidgets.QToolBar] = None,
                 create_app_toolbar: bool = True, add_toolbar_break: bool = True,
                 create_app_menu: bool = False,
                 h5_actions_not: Iterable[FileAction] = (FileAction.CLOSE_FILE, FileAction.OPEN_FILE)) -> None:

        QObject.__init__(self)
        ActionManager.__init__(self)
        ParameterManager.__init__(self, tree=tree)

        self._splash_sc: Optional[QtWidgets.QSplashScreen] = None

        if not (isinstance(parent, (DockArea, QtWidgets.QMainWindow, QtWidgets.QWidget))):
            parent = QtWidgets.QWidget()

        self.parent = parent
        if isinstance(parent, DockArea):
            self.dockarea = parent
            self.mainwindow = parent.parent()
        elif isinstance(parent, QtWidgets.QMainWindow):
            self.dockarea = None  # type: ignore[assignment]
            self.mainwindow = parent
        else:
            self.dockarea = None  # type: ignore[assignment]
            self.mainwindow = None  # type: ignore[assignment]


        self._title: str = ''
        self.title = title

        # then call self.h5saver property
        self.docks: Dict[str, Dock] = dict([])

        self._menubar: QtWidgets.QMenuBar = None  # type: ignore[assignment]  # None without a main window
        self._statusbar: QtWidgets.QStatusBar = None  # type: ignore[assignment]  # only used without a main window

        if toolbar is not None:
            create_app_toolbar = True  # force the app toolbar to be the given one
        if create_app_toolbar:
            self.add_toolbar(self.__class__.__name__.lower(),
                             self.__class__.__name__,
                             self.mainwindow,
                             toolbar,  # type: ignore[arg-type]
                             add_break=add_toolbar_break)
            self.set_toolbar(toolbar)  # type: ignore[arg-type]

        if self.mainwindow is not None:
            self.mainwindow.setWindowTitle(self.title)
            self._menubar = self.mainwindow.menuBar()  # type: ignore[assignment]
        else:
            parent.setWindowTitle(self.title)
            self._statusbar = QtWidgets.QStatusBar()

        self._status_message_label: QtWidgets.QLabel = None  # type: ignore[assignment]  # set by populate_status_bar

        if create_app_menu:
            self.add_menu(self.__class__.__name__.lower(),
                          self.__class__.__name__,
                          self.menubar if self.mainwindow is not None else None)

        self._h5_manager = H5Manager(self, show_not=h5_actions_not)
        self._worker_thread_manager = WorkerThreadManager(parent=self)

        self._note_writer: Optional[Callable[[NoteInfo], bool]] = None
        self._note_signal.connect(self._write_note_safely)
        self._register_note_listener()
        from pymodaq_gui.utils.notes_manager import NotesManager
        NotesManager()  # the history of the notes and the local notes file are there from the first app on

    def get_help_markdown(self) -> str:
        """Markdown text describing how to use this application, shown by the Help action

        Read from the help.md (or <module>.help.md) next to the module defining the class, else the class docstring
        """
        return get_help_text(self) or inspect.cleandoc(self.__class__.__doc__ or '')

    @property
    def thread_manager(self) -> WorkerThreadManager:
        """The manager of the worker threads of this app"""
        return self._worker_thread_manager

    @property
    def h5_manager(self) -> H5Manager:
        """The manager of the h5 file and of its related actions and status widgets"""
        return self._h5_manager

    @property
    def h5saver(self) -> H5Saver:
        """ Convenience method to access the h5saver and for backcompatibility"""
        return self.h5_manager.h5saver

    @classmethod
    def get_local_folder(cls, user: bool = False) -> Path:
        """ Create a local User or system wide folder to store things about this extension"""
        return get_set_path(get_set_local_dir(user=user), cls.__name__)

    @property
    def menubar(self) -> QtWidgets.QMenuBar:
        """The menubar of the main window, None if there is no main window"""
        return self._menubar

    @property
    def statusbar(self) -> QtWidgets.QStatusBar:
        """The status bar of the main window (or the one of this app if it has no main window)"""
        return self.mainwindow.statusBar() if self.mainwindow is not None else self._statusbar  # type: ignore[return-value]

    def populate_status_bar(self) -> None:
        """Generic method to populate the Status Bar

        for customization, reimplement insert_custom_status_widgets method
        """
        self._status_message_label = QtWidgets.QLabel('')
        self.statusbar.addPermanentWidget(self._status_message_label)

        self.insert_custom_status_widgets()

        if self.show_h5file_statusbar_widgets:
            self.h5_manager.insert_h5stuff_status()

    def set_permanent_status(self, status: str) -> None:
        """ Display a permanent status message

        Method populate_status_bar should have been called beforehand

        """
        self._status_message_label.setText(status)

    def insert_custom_status_widgets(self) -> None:
        """ create here Widgets to be added to the StatusBar
        To be reimplemented

        Examples
        --------
        self._file_open_LED = QLED()
        self.statusbar.addPermanentWidget(self._file_open_LED)
        """
        pass

    def update_status(self, message: str, wait_time: Optional[int] = None) -> None:
        """Show the message in the status bar with a delay of wait_time ms.
        """
        if self.statusbar is not None:
            if wait_time is None:
                wait_time = config('gui', 'message_status_persistence')
            self.statusbar.showMessage(message, wait_time)

    @property
    def splash_sc(self) -> QtWidgets.QSplashScreen:
        """The splash screen to display information, created at the first access"""
        if not hasattr(self, "_splash_sc") or self._splash_sc is None:
            self._splash_sc = get_splash_sc()
        return self._splash_sc

    @property
    def title(self) -> str:
        """The title of the app (the name of the class if it has been set to None)"""
        return self._title

    @title.setter
    def title(self, title: Optional[str]) -> None:
        self._title = title if title is not None else self.__class__.__name__
        if self.mainwindow is not None:
            self.mainwindow.setWindowTitle(self._title)

    def snapshot_widget(self) -> Optional[QtWidgets.QWidget]:
        """The widget that is photographed at the end of a saving (see :meth:`save_snapshot`)

        By default the main window of the app, or its parent widget when there is no main window. Reimplement it
        to choose another widget, for instance the viewer showing the result of the saving. Return None for no picture.
        """
        return self.mainwindow if self.mainwindow is not None else self.parent

    def save_snapshot(self, path: Path) -> Optional[Path]:
        """Save a PNG picture of :meth:`snapshot_widget` and return its path, or None if there is no picture

        It must be called in the thread of the user interface. A failure, even in a reimplemented
        :meth:`snapshot_widget`, is logged and gives None.
        """
        try:
            widget = self.snapshot_widget()
            if widget is None:
                return None
            path = Path(path)
            if widget.grab().save(str(path), 'PNG'):
                return path
            logger.warning(f'The picture of {self.title} could not be saved in {path}')
        except Exception as e:
            logger.warning(f'The picture of {self.title} could not be taken: {e}')
        return None

    def _register_note_listener(self) -> None:
        """Register the app in the :class:`NoteEvents`, so it writes the notes of the experimenter in its h5 file

        The registry only holds a weak reference to the app: an app that is deleted removes itself from it.
        """
        name = f'{self.__class__.__name__}-{id(self)}'
        app_ref = weakref.ref(self)

        def on_note(note: NoteInfo) -> None:
            app = app_ref()
            if app is None:
                NoteEvents.unregister(name)
            else:
                app._note_signal.emit(note)  # queued if the note comes from another thread

        self._note_listener_name = name
        NoteEvents.register(name, on_note=on_note)

    def set_note_writer(self, writer: Optional[Callable[[NoteInfo], bool]]) -> None:
        """Choose who writes the notes in the h5 file while the app is working with a saver worker

        The saver worker owns the file while it runs, so a note has to go through its queue (see
        ``ExtensionWorker.emit_note_to_save``). The writer returns False when it cannot take the note (the worker is not
        running anymore): the note is then written by the app itself, see :meth:`write_note`.
        """
        self._note_writer = writer

    def write_note(self, note: NoteInfo) -> None:
        """Write a note of the experimenter in the h5 file of the app, called for each note sent to the :class:`NoteEvents`

        Nothing is done if the file is not open: the app never opens or creates a file for a note. The choice is made
        when the note is written: if the saver worker of the app runs, the note goes through its queue, after the data
        already sent. Otherwise the app writes it itself, in the thread of the user interface (the file is not
        used by another thread then).
        """
        if self._note_writer is not None and self._note_writer(note):
            return
        h5saver = self.opened_h5saver()
        if h5saver is not None:
            h5saver.add_note(note)

    def opened_h5saver(self):
        """The H5Saver of the app if its file is open, None otherwise. It never opens nor creates a file

        An app that saves through a saver of its own (not the one of its H5Manager) reimplements it, so the notes
        reach its file as well.
        """
        return self.h5_manager.opened_h5saver()

    def _write_note_safely(self, note: NoteInfo) -> None:
        """Slot of the notes: a note that cannot be written in the file must never stop the app"""
        try:
            self.write_note(note)
        except Exception as e:
            logger.warning(f'The note of {note.time} could not be written in the h5 file of {self.title}: {e}')

    def _setup_notes_action(self) -> None:
        """Add the checkable Notes action to the Tools menu of the app, shared with the one of the other apps

        The menu is titled as the Tools menu of :class:`SharedUI` so that they are merged, and an existing Tools menu of
        the window (the one of the Dashboard, when the app lives in its window) is used instead of making a second one.
        """
        if not self.add_notes_to_tools_menu or self.menubar is None:
            return
        tools = MenuToolbarNames.TOOLS
        if not self.has_menu(tools):
            title = tools.capitalize()
            existing = [m for m in self.menubar.findChildren(QtWidgets.QMenu)
                        if m.title() == title and m.parent() is self.menubar]
            if existing:
                self.add_menu(tools, title, menu=existing[0], auto_menu=False)
            else:
                self.add_menu(tools, title, parent_menu=self.menubar)
        menu = self.get_menu(tools)
        if any(action.text() == JOURNAL_ACTION_NAME for tools_menu in self._tools_menus() for action in tools_menu.actions()):
            return  # an app of the same window already gives access to the notes
        shortcut = self.notes_shortcut
        tip = 'Show/hide the Notes of the experiment' + (f' ({shortcut})' if shortcut else '')
        self.add_action('show_notes', JOURNAL_ACTION_NAME, '', tip, checkable=True, auto_toolbar=False, menu=tools,
                        shortcut=shortcut)
        self.connect_action('show_notes', self.show_notes)

    def _tools_menus(self) -> List[QtWidgets.QMenu]:
        """All the Tools menus of the window of the app: the one of the app and the ones of the apps sharing the window"""
        title = MenuToolbarNames.TOOLS.capitalize()
        menus = [self.get_menu(MenuToolbarNames.TOOLS)]
        menus += [m for m in self.menubar.findChildren(QtWidgets.QMenu) if m.title() == title and m not in menus]
        return menus

    def show_notes(self, show: bool = True) -> None:
        """Show or hide the Notes of the experimenter in this app (see :class:`NotesManager`)"""
        from pymodaq_gui.utils.notes_manager import NotesManager
        NotesManager().show_view(self, show)

    def log_note(self, text: str, tag: str = '', author: Optional[str] = None) -> NoteInfo:
        """Log a note: it is written in the ``Logger`` array of the open h5 files and sent to the journal

        This is the same as pressing "Log note" in the Notes dock: the note is sent to the :class:`NoteEvents`, so every
        listener gets it (the apps for their h5 file, the local notes file, a notebook gateway...). The note is linked
        to the saving of this app, if one is running. The author is the one of the notes manager (the user name of the
        preferences, or the one given in a notes widget) unless ``author`` is given.

        Returns
        -------
        NoteInfo
            the note that was sent
        """
        from pymodaq_gui.utils.notes_manager import NotesManager
        manager = NotesManager()  # whoever the author is, the history and the local notes file listen to the note
        saving_id = self.current_saving_id()
        if author is None:
            author = manager.author
        note = NoteInfo(text=text, tag=tag, groups=(saving_id,) if saving_id else (), author=author)
        NoteEvents.notify_note(note)
        return note

    @property
    def saving_reporter(self) -> Optional[SavingEventsMixin]:
        """The saver of the app if it tells the saving events (see :class:`SavingEventsMixin`), else None"""
        saver = self.module_and_data_saver
        return saver if isinstance(saver, SavingEventsMixin) else None

    def current_saving_id(self) -> Optional[str]:
        """The id of the last saving of the app that did not end, None if there is none"""
        if self.opened_h5saver() is None:  # no file is open: no saving, and none is opened to ask
            return None
        reporter = self.saving_reporter
        saving = reporter.saving if reporter is not None else None
        return saving.saving_id if saving is not None else None

    def take_saving_snapshot(self, saving_id: Optional[str] = None) -> Optional[Path]:
        """Take the picture of a saving saved by this app (the last one that did not end if ``saving_id`` is None)

        Returns the path of the picture, or None if the app has no saving, no file or no picture.
        """
        reporter = self.saving_reporter
        path = reporter.snapshot_file_path(saving_id) if reporter is not None else None
        return self.save_snapshot(path) if path is not None else None

    def notify_saving_end(self, snapshot_path: Optional[Path] = None, saving_id: Optional[str] = None):
        """Tell the registered actions that a saving is over (its picture is already taken)

        The saving is the last one that did not end if ``saving_id`` is None. Nothing happens if there is none.
        """
        reporter = self.saving_reporter
        if reporter is not None:
            reporter.end_saving(snapshot_path, saving_id)

    def end_saving(self, saving_id: Optional[str] = None):
        """Take the picture of a saving, then tell the registered actions that it is over (the writing of its group is finished)

        Nothing happens if the app has no such saving.
        """
        if self.saving_reporter is not None:
            self.notify_saving_end(self.take_saving_snapshot(saving_id), saving_id)

    @property
    def extension_name(self) -> str:
        """The name of the app used in the names of the files it saves (see :mod:`pymodaq_data.h5modules.file_naming`)

        The ``EXTENSION_NAME`` of the module defining the class of the app if there is one (the name shown in the
        list of the extensions of the dashboard), else :attr:`h5_base_group_name`.
        """
        name = getattr(sys.modules.get(type(self).__module__), 'EXTENSION_NAME', None)
        return name if isinstance(name, str) and name else self.h5_base_group_name

    def saving_payload(self) -> Dict[str, Any]:
        """Free information on the saving that starts, given to the actions listening to the saving events

        Empty by default. Reimplement it to give what is useful to describe the saving (the scan type for instance).
        The values should be simple (text, numbers, booleans) as they may be written in a notebook.
        """
        return {}

    @staticmethod
    def get_theme(name: Optional[str] = None) -> Theme:
        """Returns the theme named *name*, or the current one if None (see the qt_themes package)"""
        return qt_themes.get_theme(name)

    def _overrides(self, name: str) -> bool:
        """True if the class of this instance (or one of its parents below CustomApp) redefines the method ``name``
        of CustomApp, used to call the deprecated hooks only for the apps that still define them"""
        return getattr(type(self), name) is not getattr(CustomApp, name)

    def setup_ui(self) -> None:
        """Build the UI: docks and widgets, menus, toolbars, actions and connections (calls the hooks in order)"""
        self.setup_docks_and_widgets()

        self.setup_menus_and_toolbars(self.menubar)  # see ActionManager MixIn class

        if self.show_workflow_actions:
            self.setup_workflow_actions()
        self.setup_actions()  # see ActionManager MixIn class
        self._setup_notes_action()

        self.connect_things()

        self.do_things_after_ui_setup()
        self.apply_size_hint()

    def quit_fun(self) -> bool | None:
        """Method to be reimplemented in order to define a custom quit function
        """
        NoteEvents.unregister(self._note_listener_name)
        from pymodaq_gui.utils.notes_manager import NotesManager
        manager = NotesManager.existing()
        if manager is not None:
            manager.show_view(self, False)
        if len(self.thread_manager.worker_threads) > 0:
            self.thread_manager.exit_worker_threads()
        if self.mainwindow is not None:
            self.mainwindow.close()
        self.disconnect_tree()
        self.delete_actions()
        return True

    def delete_actions(self) -> None:
        """Schedule the deletion of the QActions of this app, including the ones of its H5Manager

        See :meth:`ActionManager.delete_actions`

        .. versionadded:: 5.3.9
        """
        super().delete_actions()
        self._h5_manager.delete_actions()
        self._h5_manager.deleteLater()  # unparented: the slots connected to its signals would keep the app alive

    def do_things_after_ui_setup(self) -> None:
        """ Method to be reimplemented in order to do things after the UI setup
        """
        pass

    def apply_size_hint(self) -> None:
        """Resize the main window (or the parent widget) to the size hint of the app"""
        if self.mainwindow is not None:
            self.mainwindow.resize(self._size_hint)
        else:
            self.parent.resize(self._size_hint)

    @property
    def _size_hint(self) -> QtCore.QSize:
        """ property telling the optimal size for your application UI

        To be reimplemented
        """
        return QtCore.QSize(1200, 800)

    def setup_docks_and_widgets(self) -> None:
        """ Method to be reimplemented to set up the docks layout and/or widgets

        Examples
        --------
        >>>self.docks['ADock'] = gutils.Dock('ADock name')
        >>>self.dockarea.addDock(self.docks['ADock'])
        >>>self.docks['AnotherDock'] = gutils.Dock('AnotherDock name')
        >>>self.dockarea.addDock(self.docks['AnotherDock'''], 'bottom', self.docks['ADock'])

        See Also
        --------
        """
        if self._overrides('setup_docks'):
            self.setup_docks()  # for backcompatibility
            deprecation_msg('You should not define setup_docks anymore, use `setup_docks_and_widgets` instead')

    def setup_docks(self) -> None:
        """ deprecated, see setup_docks_and_widgets
        """
        pass

    def setup_menus_and_toolbars(self, menubar: QtWidgets.QMenuBar = None) -> None:  # type: ignore[assignment]
        """Non-mandatory method to be subclassed in order to create menus and toolbars

        create menu and toolbar for actions defined in setup_actions, for instance:

        Examples
        --------
        >>>file_menu = self.add_menu('file_menu', 'File', self.menubar)
        >>>submenu = self.add_menu('submenu', 'ASubMenu', 'file_menu')
        >>>file_toolbar = self.add_toolbar('file_toolbar', 'File', self.mainwindow)


        See Also
        --------
        pymodaq.utils.managers.action_manager.ActionManager
        """
        if self._overrides('setup_menu'):
            self.setup_menu(menubar)  # for back-compatibility
            deprecation_msg('You should not define setup_menu anymore, use `setup_menus_and_toolbars` instead')

    def setup_menu(self, menubar: QtWidgets.QMenuBar = None) -> None:  # type: ignore[assignment]
        """ Deprecated, use `setup_menus_and_toolbars`

        """
        pass

    def setup_actions(self) -> None:
        """Method where to create actions.

        To be reimplemented

        Examples
        --------
        >>> self.add_action('grab', 'Grab', 'camera', "Grab from camera", checkable=True, menu='file_menu')
        >>> self.add_action('load', 'Load', 'Open', "Load target file (.h5, .png, .jpg) or data from camera", checkable=False)
        >>> self.add_action('save', 'Save' 'SaveAs', "Save current data", checkable=False)

        >>>self.affect_to('load', 'file_menu')
        >>>self.affect_to('save', 'file_menu')

        """
        pass

    def setup_workflow_actions(self) -> None:
        """Create the start, stop, pause and log actions (in the actions menu), see :class:`WorkFlowActions`"""
        if 'actions' not in self.menus:
            self.add_menu('actions', 'Actions', parent_menu=self.menubar)

        self.add_action(WorkFlowActions.START, 'Start Workflow', 'motion_play',
                        "Start the workflow",
                        menu='actions', icon_color=ThemeColor.GREEN)
        self.add_action(WorkFlowActions.STOP, 'Stop Workflow', 'stop_circle', "Stop the workflow",
                        menu='actions', icon_color=ThemeColor.RED)
        self.add_action(WorkFlowActions.PAUSE, 'Pause Workflow', 'pause_circle', "Pause/resume the workflow",
                        checkable=True, menu='actions',
                        icon_checked_color=ThemeColor.ORANGE)

        self.toolbar.addSeparator()
        self.add_action(WorkFlowActions.LOG, 'Do Logging', 'home_storage',
                        tip='Log all data generated within the workflow',
                        menu='actions',
                        icon_checked_color=ThemeColor.GREEN,
                        icon_color=ThemeColor.RED,
                        checkable=True,
                        checked=True)
        self.toolbar.addSeparator()

    def enable_workflow_actions(self,
                                enable: bool = True,
                                excepted: Iterable[str | WorkFlowActions] = (),
                                opposite: Iterable[str | WorkFlowActions] = (),
                                other_actions: Iterable[str | WorkFlowActions] = ()) -> None:
        """ Enable/Disable workflow actions (start, stop, pause) + other specified ones

        if an action is specified in excepted, nothing is done on it
        if an action is specified in opposite, the opposite boolean is applied to its enabled status

        Everytime this function is called the Pause action is unchecked

        """
        if not isinstance(excepted, Iterable):
            excepted = [excepted]
        if not isinstance(other_actions, Iterable):
            other_actions = [other_actions]
        if not isinstance(opposite, Iterable):
            opposite = [opposite]

        for action in [WorkFlowActions(value) for value in WorkFlowActions.values()] + list(other_actions):
            if self.has_action(action) and action not in excepted:
                if action in opposite:
                    self.set_action_enabled(action, not enable)
                else:
                    self.set_action_enabled(action, enable)

        self.set_action_checked(WorkFlowActions.PAUSE, False)

    def connect_things(self) -> None:
        """Connect actions and/or other widgets signal to methods

        To be reimplemented
        """
        pass

    @property
    def module_and_data_saver(self) -> DataToExportSaver:
        """A DataToExportSaver using the h5saver of the app"""
        return DataToExportSaver(self.h5_manager.h5saver)
