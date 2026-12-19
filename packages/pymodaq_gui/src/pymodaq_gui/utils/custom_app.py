import inspect
from pathlib import Path
from typing import Any, Callable, Union, TYPE_CHECKING, Dict, List, Optional, Iterable

import qt_themes
from qt_themes import Theme
from qtpy.QtCore import QObject, QLocale
from qtpy import QtCore, QtWidgets

from pymodaq_data.h5modules.data_saving import DataToExportSaver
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
from pymodaq_gui.managers.workflow_chart import (Guards, InitChart, RuleUpdate, WorkflowBinding, WorkflowChart,
                                                 bind_init_action, bind_workflow_actions)
from pymodaq_gui.utils.widgets.workflow_status import WorkflowStatus

if TYPE_CHECKING:
    from pymodaq_gui.utils.app_worker import ExtensionWorker

logger = set_logger(get_module_name(__file__))
config = Config()


class WorkFlowActions(StrEnum):
    """Names of the actions created by :meth:`CustomApp.setup_workflow_actions`"""
    START = 'start'
    STOP = 'stop'
    PAUSE = 'pause'
    LOG = 'log'


#: the Material Symbols (https://fonts.google.com/icons) of the workflow actions, see CustomApp.workflow_icons
WORKFLOW_ICONS: Dict[str, str] = {WorkFlowActions.START: 'motion_play', WorkFlowActions.STOP: 'stop_circle',
                                  WorkFlowActions.PAUSE: 'pause_circle', WorkFlowActions.LOG: 'home_storage'}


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
    show_h5file_statusbar_widgets = False
    show_workflow_actions = False
    #: icons of the workflow actions replacing the default ones (:data:`WORKFLOW_ICONS`), by action:
    #: ``{'start': 'experiment'}``. A name is one of the Material Symbols bundled with PyMoDAQ (see
    #: ``pymodaq_gui/resources/icons.toml``), or a path to an image
    workflow_icons: Dict[str, Union[str, Path]] = {}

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

        #: the workflow's lifecycle and the actions bound to it, see bind_workflow_actions
        self.workflow_chart: Optional[WorkflowChart] = None
        self.workflow_binding: Optional[WorkflowBinding] = None
        #: the initializations a run needs, by action name (see :meth:`add_initialization`)
        self.initializations: Dict[str, InitChart] = {}
        self._initialization_bindings: Dict[str, WorkflowBinding] = {}
        self._initialization_options: Dict[str, dict] = {}  # the arguments of bind_init_action, by name
        self.workflow_status: Optional[WorkflowStatus] = None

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

    @property
    def saving_reporter(self) -> Optional[SavingEventsMixin]:
        """The saver of the app if it tells the saving events (see :class:`SavingEventsMixin`), else None"""
        saver = self.module_and_data_saver
        return saver if isinstance(saver, SavingEventsMixin) else None

    def current_saving_id(self) -> Optional[str]:
        """The id of the last saving of the app that did not end, None if there is none"""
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

        self.connect_things()

        self.do_things_after_ui_setup()
        self.apply_size_hint()

    def quit_fun(self) -> bool | None:
        """Method to be reimplemented in order to define a custom quit function
        """
        if len(self.thread_manager.worker_threads) > 0:
            self.thread_manager.exit_worker_threads()
        if self.mainwindow is not None:
            self.mainwindow.close()
        self.disconnect_tree()
        if self.workflow_binding is not None:  # its connections would keep the app alive
            self.workflow_binding.unbind()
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

        icons = {**WORKFLOW_ICONS, **self.workflow_icons}
        self.add_action(WorkFlowActions.START, 'Start Workflow', icons[WorkFlowActions.START],
                        "Start the workflow",
                        menu='actions', icon_color=ThemeColor.GREEN)
        self.add_action(WorkFlowActions.STOP, 'Stop Workflow', icons[WorkFlowActions.STOP], "Stop the workflow",
                        menu='actions', icon_color=ThemeColor.RED)
        self.add_action(WorkFlowActions.PAUSE, 'Pause Workflow', icons[WorkFlowActions.PAUSE],
                        "Pause/resume the workflow", checkable=True, menu='actions',
                        icon_checked_color=ThemeColor.ORANGE)

        self.toolbar.addSeparator()
        self.add_action(WorkFlowActions.LOG, 'Do Logging', icons[WorkFlowActions.LOG],
                        tip='Log all data generated within the workflow',
                        menu='actions',
                        icon_checked_color=ThemeColor.GREEN,
                        icon_color=ThemeColor.RED,
                        checkable=True,
                        checked=True)
        self.toolbar.addSeparator()

    def bind_workflow_actions(self, worker: Optional['ExtensionWorker'] = None,
                              on_start: Optional[Callable[[], Optional[bool]]] = None,
                              on_stop: Optional[Callable[[], Optional[bool]]] = None,
                              on_pause: Optional[Callable[[bool], Optional[bool]]] = None,
                              start_guards: Guards = None,
                              chart: Optional[WorkflowChart] = None,
                              rules: Optional[Dict[str, RuleUpdate]] = None,
                              show_status: bool = True) -> WorkflowBinding:
        """Bind the workflow actions (see :meth:`setup_workflow_actions`) to the workflow's lifecycle, a
        :class:`~pymodaq_gui.managers.workflow_chart.WorkflowChart`. Call it in :meth:`connect_things`.

        Start is then enabled in IDLE (when every *start_guards* returns True and every initialization added with
        :meth:`add_initialization` is initialized), Stop and Pause while running or paused, Pause checked while
        paused, Log only in IDLE; never by hand. A click calls
        *on_start()*, *on_stop()* or *on_pause(pausing)*, which may refuse it by returning False, then moves the
        chart. Call ``self.workflow_binding.resync()`` when the input of a start guard changes.

        With a *worker* (an :class:`~pymodaq_gui.utils.app_worker.ExtensionWorker`), the worker runs the lifecycle:
        the slots default to its start, stop and pause methods, which move its chart, and the end of its saving
        finishes it. Without one, the app owns the chart: call :meth:`end_workflow` once the work is over (it ended,
        or a stop has been carried out).

        *chart* replaces the default chart by one with more states or transitions (a WorkflowChart subclass), and
        *rules* binds more actions to it or changes the rule of one, see
        :func:`~pymodaq_gui.managers.workflow_chart.bind_workflow_actions`.

        With *show_status*, the status bar shows the workflow's state (:attr:`workflow_status`): an LED and a label.
        """
        if self.workflow_binding is not None:
            self.workflow_binding.unbind()
        if worker is not None:
            if chart is not None and chart is not worker.chart:
                worker.chart.machine.stop()
                worker.chart = chart
            chart = worker.chart
            on_start = on_start or worker.start
            on_stop = on_stop or worker.stop
            on_pause = on_pause or worker.pause
        elif chart is None:
            chart = WorkflowChart(self)
        self.workflow_chart = chart
        if isinstance(chart, WorkflowChart):
            chart.requires = [*chart.requires, *(init for init in self.initializations.values()
                                                 if init not in chart.requires)]
        self.workflow_binding = bind_workflow_actions(self, chart, on_start=on_start, on_stop=on_stop,
                                                      on_pause=on_pause, start_guards=start_guards,
                                                      move_chart=worker is None, rules=rules)
        for name in self.initializations:  # their actions follow the new chart
            self._bind_initialization(name)
        if worker is not None:
            worker.workflow_binding = self.workflow_binding
        if show_status:
            self._show_workflow_status(chart)
        return self.workflow_binding

    def add_initialization(self, name: str, title: str, on_initialize: Optional[Callable[[], object]] = None,
                           requires: Iterable[Union[str, InitChart]] = (),
                           icon_name: Union[str, Path] = 'tune', icon_color: Optional[ThemeColor] = None,
                           tip: str = '', toggle: bool = False,
                           on_deinitialize: Optional[Callable[[], object]] = None) -> InitChart:
        """Add an initialization a run needs (a calibration, a model...): Start waits for it

        It is an :class:`~pymodaq_gui.managers.workflow_chart.InitChart` (``self.initializations[name]``), and the
        action *name* starts it: created before Start, in the Actions menu if there is one (labelled *title*, its icon
        *icon_name*: a Material Symbol bundled with PyMoDAQ, ``tune`` by default, or a path, coloured *icon_color* if
        given), unless the app already has an action of that name. The action is enabled when the run is IDLE, the
        initializations it *requires* (names or charts) are initialized, and it is not initializing. Clicked once
        initialized, it initializes again (a calibration), or with *toggle* it deinitializes (an instrument: connect,
        disconnect). *on_initialize()* is called once the chart is INITIALIZING, in its sub-state NEW or REDO; it tells
        the outcome on the chart, right away or later: ``succeed()``, ``fail(message)`` (nothing valid is left; with
        ``keep_previous`` the previous one still holds) or ``cancel()``. Call ``deinitialize()`` when it is lost (a
        setting it needs changed, the instrument disconnected); *on_deinitialize()* is called once it is (from the
        action too), or once a redo failed without keeping the previous one: close what was opened. The action shows the
        state: checked (green) once initialized, filled while initializing, the state in its tooltip.

        It can be called before or after :meth:`bind_workflow_actions`, once per *name* (ValueError otherwise). The
        initializations it requires are lost with it: re-initialized or deinitialized, they deinitialize it.
        """
        if name in self.initializations:
            raise ValueError(f'{type(self).__name__} already has an initialization named {name!r}')
        required: List[InitChart] = [self.initializations[item] if isinstance(item, str) else item
                                     for item in requires]
        init = InitChart(title, requires=required, parent=self)
        self.initializations[name] = init
        self._initialization_options[name] = dict(on_initialize=on_initialize, on_deinitialize=on_deinitialize,
                                                  toggle=toggle)
        if not self.has_action(name):
            default_tip = f'{title}: needed before a run, click again to {"undo" if toggle else "redo"} it'
            self.add_action(name, title, icon_name, tip or default_tip,
                            before=WorkFlowActions.START if self.has_action(WorkFlowActions.START) else None,
                            menu='actions' if self.has_menu('actions') else None, icon_color=icon_color,
                            checkable=True, icon_checked_color=ThemeColor.GREEN)  # checked once initialized
        if isinstance(self.workflow_chart, WorkflowChart):
            self.workflow_chart.require(init)
        self._bind_initialization(name)
        return init

    def _bind_initialization(self, name: str) -> None:
        if name in self._initialization_bindings:
            self._initialization_bindings[name].unbind()
        self._initialization_bindings[name] = bind_init_action(self, self.initializations[name], name,
                                                               workflow=self.workflow_chart,
                                                               **self._initialization_options[name])

    def _show_workflow_status(self, chart: WorkflowChart) -> None:
        status: Optional[WorkflowStatus] = getattr(self, 'workflow_status', None)
        if status is not None:
            status.set_chart(chart)
            return
        statusbar = getattr(self, 'statusbar', None)
        if statusbar is None:
            return
        self.workflow_status = WorkflowStatus(chart)
        statusbar.addPermanentWidget(self.workflow_status)

    def end_workflow(self) -> None:
        """The workflow is over (it ended, or a stop has been carried out): its chart goes back to IDLE

        Only for an app owning its chart (:meth:`bind_workflow_actions` without a worker): a worker ends its own.
        """
        if self.workflow_chart is not None:
            self.workflow_chart.finish()

    def enable_workflow_actions(self,
                                enable: bool = True,
                                excepted: Iterable[str | WorkFlowActions] = (),
                                opposite: Iterable[str | WorkFlowActions] = (),
                                other_actions: Iterable[str | WorkFlowActions] = ()) -> None:
        """ Enable/Disable workflow actions (start, stop, pause) + other specified ones

        Legacy: prefer :meth:`bind_workflow_actions`, which enables them from the workflow's state; once bound, do
        not call this one.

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
