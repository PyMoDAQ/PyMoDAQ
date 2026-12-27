# -*- coding: utf-8 -*-
"""
Created the 15/11/2022

@author: Sebastien Weber
"""
from typing import Tuple, Optional
import os
from collections import OrderedDict
from typing import List
import warnings
import logging
import webbrowser
import numpy as np
from pathlib import Path
from packaging import version as version_mod

from qtpy import QtGui, QtCore
from qtpy.QtCore import Qt, QObject, Signal, QByteArray
from qtpy import QtWidgets


from pymodaq_utils.logger import set_logger, get_module_name
from pymodaq_utils.config import GlobalConfig as Config
from pymodaq_utils import utils

from pymodaq_data.h5modules import data_saving
from pymodaq_data.h5modules.exporter import ExporterFactory
from pymodaq_data.h5modules.browsing import H5BrowserUtil

from pymodaq_gui.parameter import ioxml
from pymodaq_gui.utils.widgets.tree_layout import TreeLayout
from pymodaq_data.h5modules import representations
from pymodaq_gui.utils.utils import h5tree_to_QTree, pngbinary2Qlabel, clear_layout
from pymodaq_gui.utils.file_io import select_file, select_file_filter
from pymodaq_gui.plotting.data_viewers.viewerND import ViewerND
from pymodaq_gui.managers.action_manager import ActionManager
from pymodaq_gui.managers.parameter_manager import ParameterManager
from pymodaq_gui.messenger import messagebox
from pymodaq_data.h5modules.saving import LOGGER_NAME
from pymodaq_gui.utils.dock import Dock, DockArea
from pymodaq_gui.plotting.utils.plot_utils import DetachablePanel
from pymodaq_gui.utils.widgets.widget_with_label_title import WidgetWithLabelTitle
from pymodaq_gui.utils.custom_app import CustomApp, JOURNAL_ACTION_NAME
from pymodaq_gui.utils.widgets.search_lineedit import SearchLineEdit
from pymodaq_gui.h5modules.logger_entries import read_logger_entries, entries_markdown, RAW_GROUP_PATH
from pymodaq_gui.utils.enums import MenuToolbarNames

config = Config()
logger = set_logger(get_module_name(__file__))


HIERARCHY_MODE = representations.HIERARCHY_MODE
OTHER_FILE = '__other_file__'  # key of the semantics choice asking for an RDF file
NO_SEMANTICS = ''
MAX_ONTOLOGY_FILES = 10


def rep_item_to_qtree(item: representations.RepItem) -> QtWidgets.QTreeWidgetItem:
    """Convert a RepItem tree into a QTreeWidgetItem tree with the same columns as h5tree_to_QTree:
    [name, summary, h5 path], the path being empty for items that do not stand for a node."""
    qitem = QtWidgets.QTreeWidgetItem([item.label, item.summary, item.path or ''])
    qitem.setData(0, Qt.UserRole, item.group_path)  # the group of the module, where its settings are saved
    tooltip = '\n'.join(t for t in (item.tooltip, item.summary) if t)  # the summary is not displayed in the tree
    if tooltip:
        qitem.setToolTip(0, tooltip)
    for child in item.children:
        qitem.addChild(rep_item_to_qtree(child))
    return qitem


def filter_tree_items(item: QtWidgets.QTreeWidgetItem, search_text: str = '') -> bool:
    """Show only the items of a tree matching a text, with the rule of the settings trees
    (:func:`pymodaq_gui.parameter.utils.filter_parameter_tree`): case insensitive; an item is shown if it matches or if one
    of its descendants does (its parents are then expanded); all the descendants of a matching item are shown.
    An item matches if the text is in its name, its summary or its tooltip (full name when the label is shortened, origin). Returns True if the item is shown."""
    def matches(it):
        # the tooltip holds the full name (the label can be shortened) and the origin
        return search_text.lower() in f'{it.text(0)}\n{it.text(1)}\n{it.toolTip(0)}'.lower()

    def show_all(it, expand):
        it.setHidden(False)
        if expand and it.childCount():
            it.setExpanded(True)
        for index in range(it.childCount()):
            show_all(it.child(index), expand)

    if not search_text:
        show_all(item, expand=False)
        return True
    if matches(item):
        show_all(item, expand=True)
        return True
    any_child = False
    for index in range(item.childCount()):
        any_child = filter_tree_items(item.child(index), search_text) or any_child
    item.setHidden(not any_child)
    if any_child:
        item.setExpanded(True)
    return any_child


class View(QObject):
    item_clicked_sig = Signal(object)
    item_double_clicked_sig = Signal(object)
    mode_changed_sig = Signal(str)  # name of the selected representation mode
    semantics_changed_sig = Signal(str)  # key of the selected semantics ('' none, OTHER_FILE, a name...)
    
    def __init__(self, widget: QtWidgets.QWidget, settings_tree, settings_attributes_tree):
        super().__init__()
        self.parent_widget = widget
        self.h5file_tree: TreeLayout = None

        self._viewer_widget: QtWidgets.QWidget = None
        self._text_list: QtWidgets.QListWidget = None
        self._pixmap_widget: QtWidgets.QWidget = None

        self.setup_ui(settings_tree, settings_attributes_tree)

    def setup_ui(self, settings_tree, settings_attributes_tree):
        layout = QtWidgets.QGridLayout()

        v_splitter = QtWidgets.QSplitter(Qt.Vertical)
        v_splitter2 = QtWidgets.QSplitter(Qt.Vertical)
        h_splitter = QtWidgets.QSplitter(Qt.Horizontal)

        widget = QtWidgets.QWidget()
        # self.ui.h5file_tree = TreeLayout(Form,col_counts=2,labels=["Node",'Pixmap'])
        self.h5file_tree = TreeLayout(widget, col_counts=2, labels=["Node", "Summary"])
        self.h5file_tree.tree.setMinimumWidth(300)
        self.h5file_tree.tree.setColumnHidden(1, True)  # the summary is in the tooltip and the summary panel

        self.h5file_tree.item_clicked_sig.connect(self.item_clicked_sig.emit)
        self.h5file_tree.item_double_clicked_sig.connect(self.item_double_clicked_sig.emit)
        
        # selector of the representation mode of the file content (hierarchy, by concept...)
        self.mode_combo = QtWidgets.QComboBox()
        self.mode_combo.setToolTip('How the content of the file is organised in the tree')
        self.mode_combo.currentIndexChanged.connect(
            lambda _: self.mode_changed_sig.emit(self.mode_combo.currentData()))
        tree_container = QtWidgets.QWidget()
        tree_layout = QtWidgets.QVBoxLayout()
        tree_layout.setContentsMargins(0, 0, 0, 0)
        tree_layout.addWidget(self.mode_combo)
        self.semantics_combo = QtWidgets.QComboBox()
        self.semantics_combo.setToolTip('Ontology giving the labels and the hierarchy of the concepts')
        self.semantics_combo.activated.connect(
            lambda _: self.semantics_changed_sig.emit(self.semantics_combo.currentData()))
        tree_layout.addWidget(self.semantics_combo)
        self.search_edit = SearchLineEdit(debounce_ms=200)  # the same search box as the settings trees
        self.search_edit.setPlaceholderText('Filter the tree...')
        self.search_edit.setToolTip('Show only the nodes whose name, summary or origin contains the text')
        self.search_edit.searchTextChanged.connect(self.filter_tree)
        tree_layout.addWidget(self.search_edit)
        tree_layout.addWidget(widget)
        # what the selected data holds, read from its attributes (nothing is loaded)
        self.summary_label = QtWidgets.QLabel()
        self.summary_label.setWordWrap(True)
        self.summary_label.setTextFormat(Qt.RichText)
        self.summary_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.summary_label.setVisible(False)
        tree_layout.addWidget(self.summary_label)
        tree_container.setLayout(tree_layout)

        v_splitter.addWidget(tree_container)
        v_splitter.addWidget(settings_attributes_tree)

        h_splitter.addWidget(v_splitter)
        self._pixmap_widget = QtWidgets.QWidget()
        self._pixmap_widget.setMaximumHeight(100)
        v_splitter2.addWidget(self._pixmap_widget)

        v_splitter2.addWidget(settings_tree)
        self._text_list = QtWidgets.QListWidget()
        self._text_list.setVisible(False)  # only for the string nodes, so the settings tree has the full height

        v_splitter2.addWidget(self._text_list)
        h_splitter.addWidget(v_splitter2)
        self._viewer_widget = QtWidgets.QWidget()
        h_splitter.addWidget(self._viewer_widget)
        layout.addWidget(h_splitter)
        self.parent_widget.setLayout(layout)

    def current_node_path(self):
        return self.h5file_tree.current_node_path()

    def current_group_path(self) -> str:
        """Path of the group of the module that saved the selected item (where its settings are), '' if unknown"""
        item = self.h5file_tree.tree.currentItem()
        return str(item.data(0, Qt.UserRole) or '') if item is not None else ''

    def add_actions(self, actions: List[QtWidgets.QAction]):
        for action in actions:
            self.h5file_tree.tree.addAction(action)
          
    @property  
    def viewer_widget(self):
        return self._viewer_widget

    @property
    def text_list(self):
        return self._text_list

    @property
    def pixmap_widget(self):
        return self._pixmap_widget

    def clear(self):
        self.h5file_tree.tree.clear()

    def set_semantics_choices(self, choices: List[Tuple[str, str]], current: str):
        """Fill the semantics selector with (key, title) pairs, then 'Other file...' (no signal emitted)"""
        self.semantics_combo.blockSignals(True)
        self.semantics_combo.clear()
        for key, title in choices + [(OTHER_FILE, 'Other file...')]:
            self.semantics_combo.addItem(title, key)
        self.semantics_combo.setCurrentIndex(max(self.semantics_combo.findData(current), 0))
        self.semantics_combo.blockSignals(False)

    def set_modes(self, modes: List[Tuple[str, str]], current: str):
        """Fill the mode selector with (identifier, title) pairs, without emitting mode_changed_sig"""
        self.mode_combo.blockSignals(True)
        self.mode_combo.clear()
        for name, title in modes:
            self.mode_combo.addItem(title, name)
        self.mode_combo.setCurrentIndex(max(self.mode_combo.findData(current), 0))
        self.mode_combo.blockSignals(False)

    def add_base_item(self, base_tree_item):
        self.h5file_tree.tree.addTopLevelItem(base_tree_item)
        if self.search_edit.text().strip():  # a new tree (other mode, file refreshed) keeps the filter
            self.filter_tree(self.search_edit.text())

    def filter_tree(self, text: str):
        """Show only the nodes matching the text (all of them if empty)"""
        tree = self.h5file_tree.tree
        for index in range(tree.topLevelItemCount()):
            filter_tree_items(tree.topLevelItem(index), text.strip())

    def add_widget_to_tree(self, pixmap_items):
        for item in pixmap_items:
            widget = QtWidgets.QWidget()

            vLayout = QtWidgets.QVBoxLayout()
            label1D = QtWidgets.QLabel()
            bytes = QByteArray(item['node'].attrs['pixmap1D'])
            im1 = QtGui.QImage.fromData(bytes)
            a = QtGui.QPixmap.fromImage(im1)
            label1D.setPixmap(a)

            label2D = QtWidgets.QLabel()
            bytes = QByteArray(item['node'].attrs['pixmap2D'])
            im2 = QtGui.QImage.fromData(bytes)
            b = QtGui.QPixmap.fromImage(im2)
            label2D.setPixmap(b)

            vLayout.addWidget(label1D)
            vLayout.addwidget(label2D)
            widget.setLayout(vLayout)
            self.h5file_tree.tree.setItemWidget(item['item'], 1, widget)


def _file_identity(filepath: Path):
    """What tells a file from another one created at the same path (None if it does not exist)"""
    try:
        stat = os.stat(filepath)
    except OSError:
        return None
    return stat.st_dev, stat.st_ino


def _restore_reader(browser, filepath: Path):
    """Reopen the file for reading after it has been opened for writing

    A failure is logged and the file is remembered: F5 (refresh) opens it again.
    """
    try:
        browser.h5utils.close_file()
        browser.h5utils.open_file(filepath, 'r', locking=False)
        browser._lost_reader_path = None
    except Exception:
        browser._lost_reader_path = filepath
        logger.exception(f'Could not reopen {filepath} for reading, press F5 once it is available')


class H5Browser(CustomApp):
    """ App used to explore h5 files, plot and export subdatas

    Parameters
    ----------
    parent: QtWidgets container
        either a QWidget or a QMainWindow
    h5file: h5file instance
        exact type depends on the backend
    h5file_path: str or Path
        if specified load the corresponding file, otherwise open a select file dialog
    backend: str
        either 'tables, 'h5py' or 'h5pyd'
    swmr: bool
        if True, open the file in SWMR reading mode (h5py backend only)

    See Also
    --------
    H5Backend, H5Backend
    """
    data_node_signal = Signal(str)  # the path of a node where data should be monitored, displayed...
    # whatever use from the caller
    status_signal = Signal(str)

    def __init__(self, parent: QtWidgets.QMainWindow, h5file=None, h5file_path=None,
                 backend=config('data', 'data_saving', 'backend')[0], swmr=False):
        super().__init__(parent, title='H5Browser')

        self._swmr = swmr
        self._file_is_external = False  # True when h5file was passed by caller (shared handle)
        self._lost_reader_path = None  # file whose read handle could not be restored after adding a comment
        self.current_node_path = None
        self.semantics_key = NO_SEMANTICS  # selected ontology: '' (none), a registered name or a file path
        self._semantics = None  # the corresponding provider (None: default behaviour)
        self._embedded_error_file = None  # file for which an unreadable embedded ontology was reported
        self.mode = HIERARCHY_MODE  # representation of the file content, see pymodaq_data representations

        self._restore_mode()
        self._restore_semantics()

        self.settings_attributes = ParameterManager()

        self.setup_ui()

        # construct the h5 interface and load the file (or open a select file message)
        self.h5utils = H5BrowserUtil(backend=backend)
        self.data_loader = None
        self.load_file(h5file, h5file_path)

    def setup_docks_and_widgets(self):
        self.parent_widget = QtWidgets.QWidget()
        if self.dockarea is None:  # the browser is laid out in docks like the other apps (the journal is one of them)
            self.dockarea = DockArea()
            self.mainwindow.setCentralWidget(self.dockarea)
        self.docks['browser'] = Dock('H5Browser')
        self.docks['browser'].label.setDim(True)  # the main dock has no title bar to show
        self.docks['browser'].addWidget(self.parent_widget)
        self.dockarea.addDock(self.docks['browser'])

        # construct the UI interface
        self.view = View(self.parent_widget, settings_tree=self.settings_tree,
                         settings_attributes_tree=self.settings_attributes.settings_tree)
        self.view.item_clicked_sig.connect(self.show_h5_attributes)
        self.view.item_double_clicked_sig.connect(self.show_h5_data)
        self.view.mode_changed_sig.connect(self.set_mode)
        self.view.semantics_changed_sig.connect(self.set_semantics_choice)
        self.hyper_viewer = ViewerND(self.view.viewer_widget)

    def setup_menus_and_toolbars(self, menubar: QtWidgets.QMenuBar):

        self.add_menu(MenuToolbarNames.FILE, 'File', parent_menu=self.menubar)

    def setup_actions(self):
        self.add_action('export', 'Export as', 'file_export', tip='Export node content (and children) as ',
                        auto_toolbar=False)
        self.add_action('comment', 'Add Comment', 'add_notes', tip='Add comments to the node',
                        auto_toolbar=False)
        self.add_action('plot_node', 'Plot Node', 'color', tip='Plot the current node',
                        auto_toolbar=False)
        self.add_action('plot_nodes', 'Plot Nodes', 'color', tip='Plot all nodes hanging from the same parent',
                        auto_toolbar=False)
        self.add_action('plot_node_with_bkg', 'Plot Node With Bkg', 'color', tip='Plot the current node with background'
                                                                                 ' substraction if possible',
                        auto_toolbar=False)
        self.add_action('plot_nodes_with_bkg', 'Plot Nodes With Bkg', 'color', tip='Plot all nodes hanging from'
                                                                                   ' the same parent with background'
                                                                                   ' substraction if possible',
                        auto_toolbar=False)

        self.add_action('copy_snippet', 'Copy Python snippet', 'file_copy',
                        tip='Copy the Python code loading this data (by name and origin) to the clipboard',
                        auto_toolbar=False)
        self.add_action('copy_path', 'Copy node path', 'file_copy', tip='Copy the full h5 path of the node to the clipboard',
                        auto_toolbar=False)

        self.view.add_actions([self.get_action('export'), self.get_action('comment'),
                               self.get_action('plot_node'), self.get_action('plot_nodes'),
                               self.get_action('plot_node_with_bkg'),
                               self.get_action('plot_nodes_with_bkg'), self.get_action('copy_path'),
                               self.get_action('copy_snippet')])

        self.add_action('load', 'Load File', 'file_open', tip='Open a new file', menu=MenuToolbarNames.FILE)
        self.add_action('save', 'Save File as', 'file_save', tip='Save as another file', menu=MenuToolbarNames.FILE)
        self.add_action('refresh', 'Refresh', 'refresh',
                        tip='Refresh the file view (useful for SWMR live files)',
                        shortcut=QtCore.Qt.Key_F5, menu=MenuToolbarNames.FILE)

    def connect_things(self):
        self.connect_action('export', self.export_data)
        self.connect_action('comment', self.add_comments)
        self.connect_action('load', lambda: self.load_file(None, None))
        self.connect_action('save', self.save_file)
        self.connect_action('refresh', self.refresh_file)
        self.connect_action('copy_path', self.copy_node_path)
        self.connect_action('copy_snippet', self.copy_python_snippet)
        self.view.h5file_tree.tree.currentItemChanged.connect(lambda *_: self._update_copy_path_action())

        self.connect_action('plot_node', lambda: self.get_node_and_plot(False))
        self.connect_action('plot_nodes', lambda: self.get_node_and_plot(False, True))
        self.connect_action('plot_node_with_bkg', lambda: self.get_node_and_plot(True))
        self.connect_action('plot_nodes_with_bkg', lambda: self.get_node_and_plot(True, True))

        self.status_signal.connect(self.add_log)

    def get_node_and_plot(self, with_bkg, plot_all=False):
        self.show_h5_data(item=None, with_bkg=with_bkg, plot_all=plot_all)

    def load_file(self, h5file=None, h5file_path=None, swmr=None):
        if swmr is None:
            swmr = self._swmr
        if h5file is None:
            self._file_is_external = False
            if h5file_path is None:
                filter = "Standard Data files (*.h5 *.hdf5);;Custom Data files (*.*h5*);;All files (*.*)"
                h5file_path = select_file(save=False, filter=filter)
            if Path(h5file_path).is_file():
                if self.h5utils.isopen():
                    self.h5utils.close_file()
                try:
                    self.h5utils.open_file(h5file_path, 'r', swmr_mode=swmr, locking=False)
                except Exception as e:
                    if not swmr:
                        # The file may be locked by an SWMR writer — retry
                        # with h5py backend in SWMR reader mode
                        logger.info(f'Could not open file ({e}), retrying '
                                    f'with h5py SWMR reader mode')
                        self.h5utils.close_file()
                        self.h5utils.set_backend('h5py')
                        self.h5utils.open_file(h5file_path, 'r',
                                               swmr_mode=True, locking=False)
                        self._swmr = True
                    else:
                        raise
            else:
                return
        else:
            self.h5utils.h5file = h5file
            self._file_is_external = True

        self.data_loader = data_saving.DataLoader(self.h5utils)
        self.check_version()
        self.populate_tree()
        self.view.h5file_tree.expand_all()

    def refresh_file(self):
        """Refresh the file view to show newly written data.

        In SWMR reader mode the h5py datasets are refreshed in-place so that
        new data written by the SWMR writer becomes visible.  In non-SWMR mode
        the file is closed and reopened to pick up external changes.

        The tree is then repopulated and expanded.
        """
        try:
            lost_path = getattr(self, '_lost_reader_path', None)
            if lost_path is not None:
                # a previous comment could not restore the reader: open it again
                self.h5utils.close_file()
                self.h5utils.open_file(lost_path, 'r', swmr_mode=self._swmr, locking=False)
                self._lost_reader_path = None
            elif not self.h5utils.isopen():
                return

            filepath = Path(self.h5utils.h5file.filename)

            if self._swmr and self.h5utils.backend == 'h5py':
                # Fast path: refresh datasets in-place then rebuild tree
                from pymodaq_data.h5modules.swmr import refresh_datasets
                refresh_datasets(self.h5utils.h5file)
            elif self._file_is_external:
                # File handle was provided by the caller (e.g. the active scan saver).
                # Do NOT close it — the caller owns the file.  The tree is rebuilt
                # from the already-open handle so any flushed data becomes visible.
                pass
            else:
                # Keep the same reader settings as load_file. A persistent
                # writer here prevents other programs from reading on Windows.
                self.h5utils.close_file()
                self.h5utils.open_file(filepath, 'r', swmr_mode=self._swmr, locking=False)

            self.data_loader = data_saving.DataLoader(self.h5utils)
            self.populate_tree()
            self.view.h5file_tree.expand_all()
            logger.info('File view refreshed')

        except Exception as e:
            logger.exception(str(e))

    def check_version(self):
        """Check version of PyMoDAQ to assert if file is compatible or not with the current version of the Browser"""
        if 'pymodaq_version' in self.h5utils.root().attrs.attrs_name:
            if version_mod.parse(self.h5utils.root().attrs['pymodaq_version']) < version_mod.parse('4.0.0a0'):
                msg_box = messagebox(severity='warning', title='Invalid version',
                                     text=f"Your file has been saved using PyMoDAQ "
                                          f"version {self.h5utils.root().attrs['pymodaq_version']} "
                                          f"while you're using version: {utils.get_version()}\n"
                                          f"Please create and use an adapted environment to use this"
                                          f" version (up to 3.x.y):\n"
                                          f"pip install pymodaq==3.x.y")
                self.quit_fun()

    def add_comments(self, status: bool, comment=''):
        """Add comments to a node

        Parameters
        ----------
        status: bool
        comment: str
            The comment to be appended to the comment attribute of the current node path. If empty, the user edits
            the whole comment

        See Also
        --------
        current_node_path
        """
        try:
            self.current_node_path = self.get_tree_node_path()
            node = self.h5utils.get_node(self.current_node_path)
            if 'comments' in node.attrs.attrs_name:
                tmp = node.attrs['comments']
            else:
                tmp = ''
            append = comment != ''
            if not append:
                text, res = QtWidgets.QInputDialog.getMultiLineText(None, 'Enter comments', 'Enter comments here:', tmp)
                if not res:
                    return
                comment = text
            else:
                comment = tmp + comment

            if self._file_is_external:
                # The caller owns this handle and its access mode.
                node.attrs['comments'] = comment
                self.h5utils.flush()
                return

            if self.h5utils.swmr_mode:
                logger.warning('Cannot add comments while reading a live SWMR file')
                return

            # Reopening invalidates the selected node. Resolve it by path while the file is writable, only if it is
            # still the same file, then restore the reader even on error.
            filepath = Path(self.h5utils.h5file.filename)
            identity = _file_identity(filepath)
            node_path = self.current_node_path
            self.h5utils.close_file()
            try:
                self.h5utils.open_file(filepath, 'r+')
                if _file_identity(filepath) != identity:
                    raise RuntimeError(f'{filepath} has been replaced while editing: the comment was not saved')
                node = self.h5utils.get_node(node_path)
                if append:
                    # another writer may have changed the comment since it was read
                    if 'comments' in node.attrs.attrs_name:
                        comment = node.attrs['comments'] + comment[len(tmp):]
                    else:
                        comment = comment[len(tmp):]
                node.attrs['comments'] = comment
                self.h5utils.flush()
            finally:
                _restore_reader(self, filepath)

        except Exception as e:
            logger.exception(str(e))

    def copy_node_path(self):
        """Copy the full h5 path of the selected node to the clipboard (all representation modes)"""
        path = self.get_tree_node_path()
        if path:
            QtWidgets.QApplication.clipboard().setText(path)

    def copy_python_snippet(self):
        """Copy to the clipboard the Python code loading the selected data by its name and origin"""
        node = self._selected_data_node()
        file = getattr(self.h5utils.h5file, 'filename', None) if self.h5utils.h5file is not None else None
        if node is not None and file:
            attrs = node.attrs
            origin = str(attrs['origin']) if 'origin' in attrs.attrs_name else ''
            QtWidgets.QApplication.clipboard().setText(
                representations.python_snippet(file, str(attrs['title']), origin, node.parent_node.path))

    def _selected_data_node(self):
        """The selected node if it is a data node, else None"""
        path = self.get_tree_node_path()
        if not path:
            return None
        node = self.h5utils.get_node(path)
        if node.attrs['CLASS'] == 'GROUP' or 'data_type' not in node.attrs.attrs_name \
                or str(node.attrs['data_type']) != 'data':
            return None
        return node

    def show_summary(self):
        """Tell what the selected data holds above the tree, without loading it"""
        try:
            node = self._selected_data_node()
            summary = representations.node_summary(node) if node is not None else None
        except Exception as e:
            logger.debug(str(e))
            summary = None
        self.view.summary_label.setVisible(summary is not None)
        if summary is not None:
            self.view.summary_label.setText(summary.to_html())

    def _update_copy_path_action(self):
        # items that only group (a concept, a unit...) do not point to a node
        self.get_action('copy_path').setEnabled(bool(self.get_tree_node_path()))
        self.get_action('copy_snippet').setEnabled(self._selected_data_node() is not None)
        self.show_summary()

    def get_tree_node_path(self):
        """Get the node path of the currently selected node in the UI"""
        return self.view.current_node_path()

    def export_data(self):
        """Opens a dialog to export data

        See Also
        --------
        H5BrowserUtil.export_data
        """
        try:
            file_filter = ExporterFactory.get_file_filters()
            file, selected_filter = select_file_filter(save=True, filter=file_filter)
            self.current_node_path = self.get_tree_node_path()
            if file != '':
                self.h5utils.export_data(self.current_node_path, str(file), selected_filter)

        except Exception as e:
            logger.exception(str(e))

    def save_file(self, filename=None):
        # When used as a slot, for a triggered signal filename becomes a boolean representing the checked state
        # (hence the typecheck)
        if isinstance(filename, str) and filename != '':
            self.h5utils.save_file_as(filename)
        else:
            filename = select_file(save=True, ext=['h5', 'hdf5'])

    def quit_fun(self):
        """
        """
        try:
            if not self._file_is_external:
                self.h5utils.close_file()
            super().quit_fun()
        except Exception as e:
            logger.exception(str(e))

    @staticmethod
    def add_log(txt):
        logger.info(txt)

    def show_h5_attributes(self, item=None):
        try:
            self.current_node_path = self.get_tree_node_path()
            if not self.current_node_path:  # item not standing for a node (a concept, a unit...)
                return

            attr_dict, settings, scan_settings, pixmaps = self.h5utils.get_h5_attributes(self.current_node_path)
            group_path = self.view.current_group_path()
            if not settings and scan_settings is None and group_path and group_path != self.current_node_path:
                # a data (or a representation not showing groups): the settings are those of its module
                _, settings, scan_settings, _ = self.h5utils.get_h5_attributes(group_path)

            for child in self.settings_attributes.settings.children():
                child.remove()
            params = []
            for attr in attr_dict:
                params.append({'title': attr, 'name': attr, 'type': 'str', 'value': attr_dict[attr],
                               'readonly': True})
            self.settings_attributes.settings.addChildren(params)

            for child in self.settings.children():  # those of the previous selection are not the ones of this one
                child.remove()
            for setting in settings:
                param = ioxml.xml_string_to_parameter_dict(setting)
                self.settings.addChild(param)

            if scan_settings is not None:
                params = ioxml.XML_string_to_parameter(scan_settings)
                self.settings.addChildren(params)

            if len(pixmaps) == 0:
                self.view.pixmap_widget.setVisible(False)
            else:
                self.view.pixmap_widget.setVisible(True)
                self.show_pixmaps(pixmaps)

        except Exception as e:
            logger.exception(str(e))

    def show_pixmaps(self, pixmaps=[]):
        if self.view.pixmap_widget.layout() is None:
            self.view.pixmap_widget.setLayout(QtWidgets.QHBoxLayout())
        clear_layout(self.view.pixmap_widget.layout())
        labs = []
        for pix in pixmaps:
            labs.append(pngbinary2Qlabel(pix))
            self.view.pixmap_widget.layout().addWidget(labs[-1])

    def show_h5_data(self, item, with_bkg=False, plot_all=False):
        """

        Parameters
        ----------
        item
        with_bkg
        plot_all

        Returns
        -------

        """
        try:
            if item is None:
                self.current_node_path = self.get_tree_node_path()
            if not self.get_tree_node_path():  # item not standing for a node (a concept, a unit...)
                return
            self.show_h5_attributes()
            node = self.h5utils.get_node(self.current_node_path)
            self.data_node_signal.emit(self.current_node_path)

            is_strings = 'data_type' in node.attrs and node.attrs['data_type'] == 'strings'
            is_logger = is_strings and self.current_node_path.rstrip('/') == f'{RAW_GROUP_PATH}/{LOGGER_NAME}'  # the one the journal reads
            self.view.text_list.clear()
            self.view.text_list.setVisible(is_strings and not is_logger)  # the raw lines of the other string nodes
            if is_logger:
                self.show_notes(True)  # the logger is read as a journal in its dock
            elif is_strings:
                for txt in node.read():
                    self.view.text_list.addItem(txt)
            elif 'data_type' in node.attrs:
                data_with_axes = self.data_loader.load_data(node, with_bkg=with_bkg, load_all=plot_all)
                self.hyper_viewer.show_data(data_with_axes, force_update=True)

        except Exception as e:
            logger.exception(str(e))

    def _embedded_error(self, error: Exception):
        """Tell the user, once per file, that the ontology saved in the file could not be read"""
        name = self.h5utils.h5_file_name
        if name != self._embedded_error_file:
            self._embedded_error_file = name
            messagebox(severity='warning', title='Ontology',
                       text=f'The ontology saved in this file could not be read:\n{error}')

    def set_semantics_choice(self, key: str):
        """Select the ontology used to label and organise the concepts: '' for none, the name of a
        registered provider, a path to an RDF file, or OTHER_FILE to ask for such a file."""
        if key == OTHER_FILE:
            path = select_file(save=False, filter="RDF files (*.ttl *.rdf *.owl *.xml *.jsonld *.nt);;"
                                                   "All files (*.*)")
            key = str(path) if path else self.semantics_key  # cancelled: keep the previous choice
        try:
            if key == NO_SEMANTICS:
                self._semantics = None
            elif key in representations.semantics_names():
                self._semantics = representations.get_semantics(key)
            else:
                self._semantics = representations.get_semantics('rdf', sources=key)
            self.semantics_key = key
            self._remember_semantics(key)
        except Exception as e:  # unreadable file, rdflib missing...
            logger.exception(str(e))
            messagebox(severity='warning', title='Ontology', text=f'Could not use the ontology {key}:\n{e}')
        self.populate_tree()
        self.view.h5file_tree.expand_all()

    def _restore_mode(self):
        """Use the representation mode chosen last time (first of the config list), if still available"""
        try:
            mode = config('gui', 'h5browser', 'representation')[0]
        except Exception:
            return
        if mode == HIERARCHY_MODE or mode in representations.mode_names():
            self.mode = mode

    def _remember_mode(self, mode: str):
        """Put the chosen mode first in the config list, keeping the others (and the modes registered
        since) after it"""
        try:
            names = [HIERARCHY_MODE] + representations.mode_names()
            known = [m for m in config('gui', 'h5browser', 'representation') if m in names]
            others = [m for m in dict.fromkeys(known + names) if m != mode]
            config['gui', 'h5browser', 'representation'] = [mode] + others
        except Exception as e:  # a config problem must not prevent browsing
            logger.warning(f'Could not store the representation mode: {e}')

    def _remember_semantics(self, key: str):
        """Store the choice in the user config: it is selected again at the next start and the files
        chosen are kept in the list"""
        try:
            config['gui', 'h5browser', 'last_ontology'] = key
            if key not in [NO_SEMANTICS] + representations.semantics_names():
                files = [key] + [f for f in self._ontology_files() if f != key]
                config['gui', 'h5browser', 'ontology_files'] = files[:MAX_ONTOLOGY_FILES]
        except Exception as e:  # a config problem must not prevent browsing
            logger.warning(f'Could not store the ontology choice: {e}')

    @staticmethod
    def _ontology_files() -> List[str]:
        """Remembered RDF files that still exist"""
        try:
            return [f for f in config('gui', 'h5browser', 'ontology_files') if Path(f).is_file()]
        except Exception:
            return []

    def _restore_semantics(self):
        """Select again the ontology used last time, if still available"""
        try:
            key = config('gui', 'h5browser', 'last_ontology')
        except Exception:
            return
        if key and (key in representations.semantics_names() or Path(key).is_file()):
            try:
                self._semantics = (representations.get_semantics(key) if key in representations.semantics_names()
                                   else representations.get_semantics('rdf', sources=key))
                self.semantics_key = key
            except Exception as e:  # rdflib missing, file not readable any more...
                logger.warning(f'Could not restore the ontology {key}: {e}')

    def set_mode(self, mode: str):
        """Display the file content with another representation mode (name of a registered mode or
        'hdf5' for the standard hierarchy). Data are still shown as before on double-click."""
        if mode != self.mode:
            self.mode = mode
            self._remember_mode(mode)
            self.populate_tree()
            self.view.h5file_tree.expand_all()

    def do_things_after_ui_setup(self):
        self._setup_journal_dock()

    def _setup_journal_dock(self):
        """The Journal/Notes panel: the ``Logger`` of the open file read as a journal

        Built like the panels of the other apps (a title with the detach and close buttons, a dock that can float), so
        it is detached or closed in the same way. It is hidden until the user asks for it.
        """
        self.journal_view = QtWidgets.QTextBrowser()
        self.journal_view.setPlaceholderText('No entry in the journal of this file')
        self.journal_open = False
        self.journal_dock = Dock(JOURNAL_ACTION_NAME, size=(350, 400))
        self.journal_dock.label.setDim(True)
        self.dockarea.addDock(self.journal_dock, 'left', self.docks['browser'])
        self.journal_dock.setVisible(False)
        self.journal_widget = WidgetWithLabelTitle(JOURNAL_ACTION_NAME, self.journal_view, closable=True,
                                                   attachable=True, expand_subwidget=True)
        self.journal_widget.sig_close.connect(lambda: self.show_notes(False))
        self.journal_widget.closeEvent = lambda event: self.show_notes(False)  # closing the floating window
        self.journal_panel = DetachablePanel(self.journal_widget, self.journal_dock, JOURNAL_ACTION_NAME,
                                             detached=False, is_shown=lambda: self.journal_open,
                                             owner=self.journal_dock)
        self.journal_widget.sig_attach_detach.connect(lambda detached: self._show_journal_panel())

    def show_notes(self, show: bool = True) -> None:
        """The Journal/Notes action of every CustomApp (``Tools > Journal/Notes``, ``Ctrl+J``) shows here, read only,
        the Logger of the open file instead of the notes of the session"""
        self.journal_open = bool(show)
        self._show_journal_panel()
        container = self.journal_dock.container()
        if show and not self.journal_panel.detached and container is not None and container.type() == 'tab':
            self.journal_dock.raiseDock()  # tabbed behind the browser
        self._sync_notes_action(self.journal_open)

    def _show_journal_panel(self) -> None:
        self.journal_panel.show(self.journal_open)
        if not self.journal_panel.detached:
            self.journal_dock.setVisible(self.journal_open)

    def _sync_notes_action(self, visible: bool) -> None:
        if self.has_action('show_notes'):
            self.get_action('show_notes').setChecked(visible)

    def show_journal(self):
        """Fill the Journal/Notes dock with the entries of the open file: notes as notes, ordinary log lines with their time

        The same rendering as the journal of the Journal/Notes window. A failure leaves the dock empty, never the
        entries of the previous file.
        """
        self.journal_view.clear()
        try:
            self.journal_view.setMarkdown(entries_markdown(read_logger_entries(self.h5utils)))
        except Exception as e:
            logger.exception(str(e))

    def populate_tree(self):
        """
            | Init the ui-tree and store data into calling the h5_tree_to_Qtree convertor method

            See Also
            --------
            h5tree_to_QTree, update_status
        """
        try:
            if self.h5utils.h5file is not None:
                self.view.clear()
                self.show_journal()  # first, so that a failure of the tree never leaves the journal of another file
                base_node = self.h5utils.root()
                infos = representations.data_infos(base_node, Path(self.h5utils.h5_file_name or '').stem)
                modes = representations.mode_names(infos)  # no ontology mode if nothing is annotated
                self.view.set_modes([(HIERARCHY_MODE, 'HDF5 hierarchy')] +
                                    [(name, representations.mode_title(name)) for name in modes], self.mode)
                known = [(name, name) for name in representations.semantics_names()]
                files = self._ontology_files()
                if self.semantics_key not in [NO_SEMANTICS] + [name for name, _ in known] + files:
                    files.append(self.semantics_key)  # current choice, even if not stored
                known += [(file, Path(file).name) for file in files]
                self.view.set_semantics_choices([(NO_SEMANTICS, 'No ontology')] + known, self.semantics_key)
                self.view.semantics_combo.setEnabled(  # only the ontology modes use it
                    self.mode in modes and getattr(representations.RepresentationModeFactory.create(self.mode),
                                                   'needs_annotations', False))
                if self.mode == HIERARCHY_MODE or self.mode not in modes:
                    base_tree_item, pixmap_items = h5tree_to_QTree(base_node)
                    self.view.add_base_item(base_tree_item)
                    self.view.add_widget_to_tree(pixmap_items)
                else:
                    embedded = representations.embedded_semantics(base_node, self._embedded_error)  # saved in the file
                    semantics = (representations.CompositeSemantics([p for p in (self._semantics, embedded) if p])
                                 if embedded else self._semantics)
                    self.view.add_base_item(rep_item_to_qtree(representations.build_mode(self.mode, infos, semantics)))

        except Exception as e:
            logger.exception(str(e))


def browse_data(fname=None, ret_all=False, message=None) -> Tuple[data_saving.DataWithAxes, str, str]:
    """Browse data present in any h5 file using the H5Browser within a dialog window
    when the user has selected a given node, return its content

    Parameters
    ----------
    fname: str
    ret_all: bool
    message: str

    Returns
    -------
    data: DataWithAxes
    if argument ret_all is True, returns also:
    fname: the file name
    node_path: hte path of the selected node within the H5 file tree

    """
    if fname is None:
        fname = str(select_file(start_path=config('utils', 'data_saving', 'h5file', 'save_path'), save=False, ext='h5'))

    if type(fname) != str:
        try:
            fname = str(fname)
        except Exception:
            raise Exception('filename in browse data is not valid')
    if fname != '':
        (root, ext) = os.path.splitext(fname)
        if not ('h5' in ext or 'hdf5' in ext):
            warnings.warn('This is not a PyMODAQ h5 file, there could be issues', Warning)

        form = QtWidgets.QMainWindow()
        browser = H5Browser(form, h5file_path=fname)
        dataloader = data_saving.DataLoader(browser.h5utils)
        dialog = QtWidgets.QDialog()
        vlayout = QtWidgets.QVBoxLayout()

        vlayout.addWidget(form)
        dialog.setLayout(vlayout)
        buttonBox = QtWidgets.QDialogButtonBox(parent=dialog)

        buttonBox.addButton("OK", QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        buttonBox.accepted.connect(dialog.accept)
        buttonBox.addButton("Cancel", QtWidgets.QDialogButtonBox.ButtonRole.RejectRole)
        buttonBox.rejected.connect(dialog.reject)
        vlayout.addWidget(buttonBox)

        dialog.setWindowTitle('Select a data node in the tree')
        if message is None or not isinstance(message, str):
            dialog.setWindowTitle('Select a data node in the tree')
        else:
            dialog.setWindowTitle(message)
        res = dialog.exec()

        if res == QtWidgets.QDialog.DialogCode.Accepted:
            node_path = browser.current_node_path
            data = dataloader.load_data(node_path, with_bkg=True)
        else:
            data = None
            node_path = None

        browser.h5utils.close_file()

        if ret_all:
            return data, fname, node_path
        else:
            return data
    return None, '', ''
