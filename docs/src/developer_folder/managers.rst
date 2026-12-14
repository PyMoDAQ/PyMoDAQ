.. _managers:

Managers and Mixin Objects
==========================


Action Manager
++++++++++++++


Overview
--------

The Action Manager provides a convenient way to manage QActions and widgets in PyQt/PySide applications. It simplifies the creation, organization, and management of toolbar actions and menu items through a unified interface.

Key Features
~~~~~~~~~~~~

* Centralized action management through a dictionary-based system
* Easy creation of actions with icons, tooltips, and shortcuts
* Support for both actions and custom widgets in toolbars
* Built-in methods for controlling action visibility, enabled state, and checked state
* Multiple dispatch support for operating on single or multiple actions at once

Getting Started
---------------

Basic Usage
~~~~~~~~~~~

To use the ActionManager, create a class that inherits from it and implement the ``setup_actions`` method:

.. code-block:: python

    from pymodaq_gui.managers.action_manager import ActionManager
    from qtpy import QtWidgets
    
    class MyWidget(QtWidgets.QWidget, ActionManager):
        def __init__(self):
            QtWidgets.QWidget.__init__(self)
            ActionManager.__init__(self)
            
            # Create toolbar
            self.set_toolbar(QtWidgets.QToolBar())
            
            # Setup actions
            self.setup_actions()
        
        def setup_actions(self):
            """Define all actions here"""
            self.add_action('quit', 'Quit', 'close2', 
                          tip='Quit the application',
                          shortcut='Ctrl+Q')
            
            self.add_action('save', 'Save', 'SaveAs',
                          tip='Save current data',
                          checkable=False)
            
            self.add_action('grab', 'Grab', 'camera',
                          tip='Grab from camera',
                          checkable=True)

Creating Actions
~~~~~~~~~~~~~~~~

Actions can be created with various properties:

.. code-block:: python

    # Simple action with icon and tooltip
    self.add_action('open', 'Open File', 'Open', 
                   tip='Open a file')
    
    # Checkable action (toggle button)
    self.add_action('live_view', 'Live View', 'camera',
                   tip='Toggle live view',
                   checkable=True,
                   checked=False)
    
    # Action with keyboard shortcut
    self.add_action('save', 'Save', 'SaveAs',
                   tip='Save data',
                   shortcut='Ctrl+S')
    
    # Initially disabled action
    self.add_action('export', 'Export', 'export',
                   tip='Export data',
                   enabled=False)

Connecting Actions to Slots
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Connect actions to methods that will be called when triggered:

.. code-block:: python

    def setup_actions(self):
        self.add_action('quit', 'Quit', 'close2')
        self.add_action('save', 'Save', 'SaveAs')
        
        # Connect actions after creation
        self.connect_action('quit', self.on_quit)
        self.connect_action('save', self.on_save)
    
    def on_quit(self):
        """Called when quit action is triggered"""
        self.close()
    
    def on_save(self):
        """Called when save action is triggered"""
        # Save logic here
        print("Saving data...")

Adding Widgets to Toolbars
~~~~~~~~~~~~~~~~~~~~~~~~~~~

Beyond actions, you can add custom widgets to toolbars:

.. code-block:: python

    def setup_actions(self):
        # Add a spinbox
        self.add_widget('exposure_time', 'QSpinBox',
                       tip='Set exposure time (ms)',
                       signal_str='valueChanged',
                       slot=self.on_exposure_changed)
        
        # Add a combobox
        self.add_widget('mode_selector', 'QComboBox',
                       tip='Select acquisition mode')
        
        # Configure the combobox
        combo = self.get_action('mode_selector')
        combo.addItems(['Single', 'Continuous', 'Burst'])
    
    def on_exposure_changed(self, value):
        print(f"Exposure time changed to {value} ms")

Working with Icons
~~~~~~~~~~~~~~~~~~

The ActionManager supports multiple ways to specify icons:

.. code-block:: python

    # Built-in PyMoDAQ icon
    self.add_action('save', 'Save', 'SaveAs')
    
    # Custom icon from file path
    self.add_action('custom', 'Custom', '/path/to/icon.png')
    
    # QIcon instance
    from qtpy.QtGui import QIcon
    icon = QIcon('/path/to/icon.png')
    self.add_action('with_qicon', 'Action', icon)
    
    # Qt theme icon (Qt >= 6.7)
    self.add_action('theme_icon', 'Open', 'folder-open')

From PyMoDAQ 5.2, Material Icons from Google (https://fonts.google.com/icons) are available easily. You can browse
on the website for an icon and should add its name in the `pymodaq_gui/resources/icons.toml` file. Then, as a developer
(using the ./install_packages.py shortcut for installing) execute:
``python -m pymodaq_gui.resources.check_icons_dev``.

This will fetch and copy the full list of icons and add them as binary resource files. A specified icon name from this
list will then be used in priority. To display MaterialIcons already included in PyMoDAQ, run:

``python -m pymodaq_gui.examples.material_icon_ex``

Managing Action States
~~~~~~~~~~~~~~~~~~~~~~

Control action visibility, enabled state, and checked state:

.. code-block:: python

    # Single action
    self.set_action_visible('save', False)  # Hide action
    self.set_action_enabled('export', True)  # Enable action
    self.set_action_checked('live_view', True)  # Check action
    
    # Multiple actions at once
    self.set_action_visible(['save', 'export'], False)
    self.set_action_enabled(['open', 'save'], True)
    
    # Query action state
    if self.is_action_checked('live_view'):
        print("Live view is active")
    
    if self.is_action_enabled('save'):
        print("Save is enabled")

Grouping Actions Under One Button
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

A toolbar with one button per option quickly becomes too wide. ``add_action_group`` puts several related actions
under a **single toolbar button**: the actions (the *entries* of the group) are listed in a dropdown menu opened from
that button.

Vocabulary
++++++++++

.. list-table::
    :widths: 20 80

    * - **entry**
      - One of the actions listed in the dropdown (given in ``secondary_actions``). Entries are regular actions,
        registered with their ``short_name``: ``connect_action``, ``is_action_checked``, ``set_action_enabled``...
        work on them as on any other action. An entry is added to the dropdown only, never to a toolbar.
    * - **primary action**
      - The action shown on the button itself and triggered when the button is clicked (by default, ``primary=True``).
        It is a regular action, created from the arguments of ``add_action_group`` (``name``, ``icon_name``,
        ``checkable``...) and registered under the ``short_name`` of the group. The dropdown is then opened with
        the small arrow next to the button.
    * - **face**
      - The action that gives the button its icon, text and tooltip: the primary action if there is one, otherwise
        an internal action that is not registered. Use ``get_action_group(short_name).face`` to show, hide or
        disable the button of a group without primary.
    * - **key**
      - The identifier of an entry *within its group*. It defaults to the ``short_name`` of the entry and is what
        ``entry_toggled`` reports. It only differs from ``short_name`` for dynamic entries, see below.

Checkable entries do not close the dropdown when clicked, so several of them can be toggled in a row.

The basic case: a primary action with its options
+++++++++++++++++++++++++++++++++++++++++++++++++

.. code-block:: python

    self.add_action_group(
        'transform', 'Transform', 'flip', checkable=True,
        secondary_actions=[
            dict(short_name='flip_ud', name='Flip up/down', icon_name='flip', checkable=True),
            dict(short_name='rotate', name='Rotate', icon_name='rotate_90_degrees_cw', checkable=True),
        ])

    self.connect_action('transform', self.apply_transforms)   # the primary action: the master switch
    self.connect_action('rotate', self.apply_transforms)      # an entry: same call as for any action

Clicking the button toggles the primary action ``transform``; the arrow opens the list of transforms. Typically the
primary action switches the feature on and off while the entries choose what it does.

No primary action: a button that opens a menu
+++++++++++++++++++++++++++++++++++++++++++++

With ``primary=False`` there is nothing to trigger on the button: clicking it opens the entries directly. ``name``,
``icon_name``, ``tip`` and the other arguments then only describe the button, and **nothing is registered** under
``short_name``.

``exclusive=True`` makes the entries a radio choice: checking one unchecks the others. Without primary, the button then
shows the icon of the checked entry, so the current choice is visible without opening the menu.

.. code-block:: python

    self.add_action_group(
        'x_axis', 'X axis', 'function', primary=False, exclusive=True,
        secondary_actions=[
            dict(short_name='x_samples', name='Samples', icon_name='format_list_numbered', checkable=True,
                 checked=True),     # the initially checked entry
            dict(short_name='x_timestamps', name='Timestamps', icon_name='timer', checkable=True),
        ])

    self.get_action_group('x_axis').face.setVisible(False)   # hides the whole button

Exclusivity applies to the entries of one group: nested groups (below) have their own.

Nested groups: a submenu
++++++++++++++++++++++++

An entry spec with a ``group`` key (instead of ``short_name``) is not an action but another group, displayed as a
**submenu** of the dropdown. The rest of its keys are the arguments of ``add_action_group``: ``secondary_actions``,
``primary``, ``exclusive``... With a primary action, it is the first entry of the submenu, followed by the entries.

.. code-block:: python

    self.add_action_group(
        'view', 'View', 'visibility', primary=False,
        secondary_actions=[
            dict(short_name='aspect_ratio', name='Lock aspect ratio', checkable=True),
            dict(group='grid', name='Grid', icon_name='grid_on', checkable=True,   # submenu "Grid"
                 secondary_actions=[dict(short_name='minor_ticks', name='Minor ticks', checkable=True)]),
        ])

    self.get_action_group('grid')   # a nested group is reached by its name like any other

Dynamic entries: one entry per channel, per ROI...
++++++++++++++++++++++++++++++++++++++++++++++++++

When the entries depend on the data, create the group (with or without entries) once, then replace the entries when
the data changes with ``set_action_group_entries``:

.. code-block:: python

    self.add_action_group('channels', 'Legend', 'layers', checkable=True, checked=True)

    def on_data(self, data):
        self.set_action_group_entries('channels', [
            dict(short_name=f'channel_{ind}', key=label, name=label, checkable=True, checked=True)
            for ind, label in enumerate(data.labels)])

The previous entries are removed (and their ``short_name`` unregistered). To keep what the user chose, an entry
takes the checked state of the former entry **with the same** ``key``, whatever its position: a channel the user
hid stays hidden when the next data arrive, even if channels were added before it. This is why the ``key`` is the
label of the channel (stable) and the ``short_name`` its index (not). Nested groups are not replaced: they stay,
after the new entries.

Reading and reacting to the state of a group
++++++++++++++++++++++++++++++++++++++++++++

The state of a group is held by an ``ActionGroup``, returned by ``get_action_group`` (it is also the ``action_group``
attribute of the button returned by ``add_action_group``):

.. code-block:: python

    group = self.get_action_group('transform')
    group.entry_toggled.connect(self.on_transform_changed)   # slot(key: str, checked: bool)
    group.keys()                       # keys of the entries, in order
    group.is_checked('rotate')         # state of an entry
    group.set_checked('rotate', True)  # change it (entry_toggled is emitted, as for a click)

``entry_toggled`` is a single signal for all the entries of a group, handy for dynamic entries that have no fixed
``short_name`` to ``connect_action`` to. It is emitted for changes made by code as well as for user clicks.

Connecting the entries to slots
+++++++++++++++++++++++++++++++

There are two ways to react to an entry, and they differ on *when* they fire:

.. code-block:: python

    # 1. as any action: the entry is registered under its short_name
    self.connect_action('rotate', self.on_rotate)                           # 'triggered': user clicks only
    self.connect_action('rotate', self.on_rotate, signal_name='toggled')    # also when changed by code

    # 2. through the group: one slot for all the entries, receiving their key
    self.get_action_group('transform').entry_toggled.connect(self.on_transform_changed)

* ``triggered`` (the default of ``connect_action``) is emitted only when the user clicks the entry. Setting the
  state from code (``set_action_checked``, ``group.set_checked``) does not emit it. In an exclusive group, only the entry
  clicked emits it, not the one that gets unchecked.
* ``toggled`` and ``entry_toggled`` are emitted for every change of the checked state, from the user or from code, and
  for both entries of an exclusive group (the one unchecked, then the one checked).
* Entries of fixed groups (declared in ``secondary_actions``) are best connected once, with ``connect_action``. The
  primary action is connected the same way, with its own ``short_name``.
* Entries given to ``set_action_group_entries`` are **new actions each time**: the previous ones are deleted with their
  connections. Either connect the group's ``entry_toggled`` once (it survives the replacement), or call
  ``connect_action`` again after each replacement.

The indicator: telling about what is hidden in the dropdown
+++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

Entries inside a dropdown are out of sight: the user cannot tell that a channel is hidden or that a transform is
applied. ``set_action_group_indicator`` colours the icon of the group button (and adds a line to its tooltip) to
signal it. The colours are the status ones of the application (``StatusPalette``), red being kept for real faults:

.. list-table::
    :widths: 20 15 65

    * - ``Indicator.DEFAULT``
      - neutral
      - Everything is in its default state. The icon and tooltip are restored.
    * - ``Indicator.ACTIVE``
      - green
      - The group is actively changing something (e.g. a transform is applied).
    * - ``Indicator.PARTIAL``
      - yellow
      - Part of what the group controls is hidden (e.g. some channels).
    * - ``Indicator.EMPTY``
      - orange
      - Nothing the group controls is shown (e.g. no channel visible).

The indicator is only set when you call it: update it from ``entry_toggled``.

.. code-block:: python

    def update_indicator(self, *args):
        group = self.get_action_group('channels')
        hidden = [key for key in group.keys() if not group.is_checked(key)]
        if hidden:
            self.set_action_group_indicator('channels', Indicator.PARTIAL, f'Hidden: {", ".join(hidden)}')
        else:
            self.set_action_group_indicator('channels', Indicator.DEFAULT)

    self.get_action_group('channels').entry_toggled.connect(self.update_indicator)

(``from pymodaq_gui.managers.action_manager import Indicator``.) On an exclusive group without primary, the icon is
the one of the checked entry and is not coloured: only the tooltip is updated.

Try it
++++++

``python -m pymodaq_gui.examples.action_group_example`` shows one group of each kind above (Transform: primary +
entries + indicator, X axis: exclusive without primary, Legend: dynamic entries, View: nested group) and logs every
``entry_toggled``. Change the number of channels while hiding one to see the state being kept.

Complete Example
----------------

Here's a complete example showing a simple image viewer application:

.. code-block:: python

    from pymodaq_gui.managers.action_manager import ActionManager
    from qtpy import QtWidgets, QtCore
    
    class ImageViewer(QtWidgets.QMainWindow, ActionManager):
        def __init__(self):
            QtWidgets.QMainWindow.__init__(self)
            ActionManager.__init__(self)
            
            self.setWindowTitle("Image Viewer")
            
            # Setup UI
            self.setup_ui()
            self.setup_actions()
            self.connect_actions()
        
        def setup_ui(self):
            """Create the user interface"""
            # Central widget
            self.image_label = QtWidgets.QLabel()
            self.setCentralWidget(self.image_label)
            
            
            self.set_toolbar(QtWidgets.QToolBar())
            
            # Create menu
            menubar = self.menuBar()
            self.file_menu = menubar.addMenu('File')
            self.set_menu(self.file_menu)
        
        def setup_actions(self):
            """Define all actions"""
            self.add_action('open', 'Open', 'Open',
                          tip='Open image file',
                          shortcut='Ctrl+O')
            
            self.add_action('save', 'Save', 'SaveAs',
                          tip='Save current image',
                          shortcut='Ctrl+S',
                          enabled=False)
            
            self.add_action('zoom_in', 'Zoom In', 'zoom_in',
                          tip='Zoom in',
                          shortcut='+')
            
            self.add_action('zoom_out', 'Zoom Out', 'zoom_out',
                          tip='Zoom out',
                          shortcut='-')
            
            self.add_action('fit_window', 'Fit to Window', 'fit',
                          tip='Fit image to window',
                          checkable=True,
                          checked=True)
            
            self.toolbar.addSeparator()
            
            self.add_action('quit', 'Quit', 'close2',
                          tip='Quit application',
                          shortcut='Ctrl+Q')
        
        def connect_actions(self):
            """Connect actions to their slots"""
            self.connect_action('open', self.on_open)
            self.connect_action('save', self.on_save)
            self.connect_action('zoom_in', self.on_zoom_in)
            self.connect_action('zoom_out', self.on_zoom_out)
            self.connect_action('fit_window', self.on_fit_window)
            self.connect_action('quit', self.close)
        
        def on_open(self):
            """Open an image file"""
            filename, _ = QtWidgets.QFileDialog.getOpenFileName(
                self, "Open Image", "",
                "Images (*.png *.jpg *.bmp)")
            
            if filename:
                # Load and display image
                print(f"Opening {filename}")
                self.set_action_enabled('save', True)
        
        def on_save(self):
            """Save the current image"""
            print("Saving image...")
        
        def on_zoom_in(self):
            """Zoom in the image"""
            print("Zooming in...")
        
        def on_zoom_out(self):
            """Zoom out the image"""
            print("Zooming out...")
        
        def on_fit_window(self, checked):
            """Toggle fit to window mode"""
            if checked:
                print("Fit to window enabled")
            else:
                print("Fit to window disabled")
    
    
    if __name__ == '__main__':
        import sys
        app = QtWidgets.QApplication(sys.argv)
        viewer = ImageViewer()
        viewer.show()
        sys.exit(app.exec_())

Advanced Topics
---------------

Working with Custom Widgets
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

You can add custom widget classes to your toolbar:

.. code-block:: python

    from qtpy import QtWidgets
    
    class CustomSlider(QtWidgets.QSlider):
        def __init__(self):
            super().__init__(QtCore.Qt.Horizontal)
            self.setRange(0, 100)
    
    # In setup_actions:
    self.add_widget('custom_slider', CustomSlider,
                   tip='Adjust value',
                   signal_str='valueChanged',
                   slot=self.on_slider_changed)

Dynamic Action Management
~~~~~~~~~~~~~~~~~~~~~~~~~

Actions can be managed dynamically at runtime:

.. code-block:: python

    def update_ui_state(self, has_data):
        """Update UI based on application state"""
        # Enable/disable groups of actions
        data_actions = ['save', 'export', 'analyze']
        self.set_action_enabled(data_actions, has_data)
        
        # Show/hide actions based on mode
        if self.advanced_mode:
            self.set_action_visible(['debug', 'settings'], True)
        else:
            self.set_action_visible(['debug', 'settings'], False)

Accessing Actions
~~~~~~~~~~~~~~~~~

Retrieve action objects when needed:

.. code-block:: python

    # Get single action
    save_action = self.get_action('save')
    save_action.setText('Save All')
    
    # Check if action exists
    if self.has_action('export'):
        print("Export action is available")
    
    # Get all action names
    print(self.actions_names)
    
    # Get all action objects
    all_actions = self.actions

Best Practices
--------------

1. **Organize actions logically**: Group related actions together in your ``setup_actions`` method
2. **Use meaningful short names**: Choose clear, descriptive short names for easy reference. Even better, is to list the action names within a StrEnum. This avoids mistakes when writing strings while giving access to automatic autocompletion when calling the action name (see extensions/optimizers_base/optimizer.py for an example).
3. **Provide tooltips**: Always add helpful tooltips to guide users
4. **Use keyboard shortcuts**: Add shortcuts for frequently used actions
5. **Manage state appropriately**: Keep enabled/disabled state in sync with application logic
6. **Separate concerns**: Keep action creation, connection, and business logic separate
7. **Use icons consistently**: Maintain a consistent icon style throughout your application

See Also
--------


* :ref:`Action Manager API <api-managers_action_manager>`
* Qt Documentation on QAction
* PyMoDAQ Icon Library


Parameter Manager
+++++++++++++++++


Overview
--------

The ``ParameterManager`` serves as a layer on top of the Parameter and ParameterTree helping classes to handle changes in the settings and providing a unique interface for all modules in PyMoDAQ dealing with Parameters.
The Parameter Manager is built on top of `pyqtgraph's Parameter system <https://pyqtgraph.readthedocs.io/en/latest/parametertree/index.html>`_, extending it with additional functionality for application settings management. It provides a complete UI widget that combines pyqtgraph's ParameterTree with a toolbar (inherited from the ``ActionManager``) for common operations like saving, loading, and searching. If you're not familiar with pyqtgraph Parameters, please first read the `pyqtgraph Parameter documentation <https://pyqtgraph.readthedocs.io/en/latest/parametertree/index.html>`_ to understand the underlying system.
To find an example of the different parameter types available in PyMoDAQ, look at the ``parameter_ex.py`` in the examples folder.



Key Additional Features
~~~~~~~~~~~~~~~~~~~~~~~

Beyond pyqtgraph's Parameter system, this module adds:

* **Integrated toolbar** with save, load, and update buttons
* **XML persistence** for saving/loading parameter trees
* **Search functionality** with real-time filtering and keyboard shortcuts (Ctrl+F, Esc)
* **Collapsible toolbar** to maximize screen space
* **Automatic callback routing** to simplified handler methods
* **Structure validation** when updating settings from files

Getting Started
---------------

Basic Usage
~~~~~~~~~~~

Create a subclass of ParameterManager and define your parameter structure using pyqtgraph's parameter dictionary format:

.. code-block:: python

    from pymodaq_gui.managers.parameter_manager import ParameterManager
    
    class MySettings(ParameterManager):
        settings_name = 'my_app_settings'
        params = [
            {'title': 'General:', 'name': 'general', 'type': 'group', 'children': [
                {'title': 'Name:', 'name': 'name', 'type': 'str', 'value': 'Default'},
                {'title': 'Value:', 'name': 'value', 'type': 'int', 'value': 42},
            ]},
        ]
    
    # Create instance
    settings = MySettings()
    
    # Get the widget to display in your UI
    widget = settings.settings_tree  # This is a QWidget with toolbar + tree

**Note:** The ``params`` list uses pyqtgraph's parameter dictionary format. See `pyqtgraph parameter types <https://pyqtgraph.readthedocs.io/en/latest/parametertree/parametertypes.html>`_ for all available parameter types and options.

Toolbar Actions
~~~~~~~~~~~~~~~

Control which toolbar actions are displayed:

.. code-block:: python

    # Include all actions (default)
    settings = MySettings(action_list=('search', 'save', 'update', 'load'))
    
    # Only save and load
    settings = MySettings(action_list=('save', 'load'))
    
    # No toolbar actions
    settings = MySettings(action_list=())

Available actions:

* ``'search'``: Search field with debounced input and keyboard shortcuts
* ``'save'``: Save current settings to XML file
* ``'update'``: Update settings from XML (validates structure matches)
* ``'load'``: Load settings from XML (replaces current structure)

Accessing Parameters
~~~~~~~~~~~~~~~~~~~~

Use pyqtgraph's standard Parameter methods to access and modify values:

.. code-block:: python

    # Access nested parameters using child(), or with a tuple of names
    value = settings.settings.child('general', 'value').value()
    value = settings.settings['general', 'value']

    # Set value
    settings.settings.child('general', 'value').setValue(2000)
    settings.settings['general', 'value'] = 2000

    # Access parameter objects
    param = settings.settings.child('general', 'name')
    print(param.name())   # 'name'
    print(param.title())  # 'Name:'
    print(param.type())   # 'str'

For complete details on Parameter methods, see `pyqtgraph Parameter API <https://pyqtgraph.readthedocs.io/en/latest/parametertree/parameter.html>`_.

Novel Features
--------------

Simplified Change Callbacks
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The Parameter Manager simplifies pyqtgraph's change handling by routing different change types to dedicated methods:

.. code-block:: python

    class MySettings(ParameterManager):
        params = [
            {'title': 'Settings:', 'name': 'settings', 'type': 'group', 'children': [
                {'title': 'Mode:', 'name': 'mode', 'type': 'list',
                 'values': ['A', 'B'], 'value': 'A'},
                {'title': 'Value:', 'name': 'value', 'type': 'int', 'value': 10},
            ]},
        ]
        
        def value_changed(self, param):
            """Called when any parameter value changes"""
            if param.name() == 'mode':
                print(f"Mode changed to: {param.value()}")
        
        def child_added(self, param, data):
            """Called when a child parameter is added"""
            print(f"Child {data.name()} added to {param.name()}")
        
        def param_deleted(self, param):
            """Called when a parameter is removed"""
            print(f"Parameter {param.name()} was deleted")
        
        def options_changed(self, param, data):
            """Called when parameter options change (visible, enabled, etc.)"""
            if 'visible' in data:
                print(f"{param.name()} visibility changed to {data['visible']}")
        
        def limits_changed(self, param, data):
            """Called when parameter limits change"""
            min_val, max_val = data
            print(f"{param.name()} limits changed to [{min_val}, {max_val}]")

        def param_activated(self, param):
            """Called when the button of an 'action' or 'action_led' parameter is clicked"""
            if param.name() == 'start':
                print("Start button clicked")

The activation of an ``action`` or ``action_led`` parameter (a click on its button) is not a change of value: it is
routed to ``param_activated``, and not to ``value_changed``. The ``action_led`` type adds a LED to the button, as does
the ``multistate_led`` type alone. The LED is set with ``param.setValue(state_name)``, and its states are the ``limits``
of the parameter (the former ``states`` option is deprecated): either a list of ``(name, color)`` pairs, or ``'status'``
/ a list of names of the ``Status`` workflow (``pymodaq_gui.utils.status_palette``), coloured by the ``StatusPalette``
(``param.setValue(Status.RUNNING)``). They can be changed with ``param.setLimits``. With ``checkable=True`` the button of
an ``action_led`` is a toggle: ``param.opts['checked']`` tells whether the activation is a press or a release, and
``param.setOpts(checked=False)`` releases it.

**Comparison to pyqtgraph:** Instead of handling all changes in a single ``sigTreeStateChanged`` handler, the Parameter Manager automatically routes changes to specific methods based on type.

XML Persistence
~~~~~~~~~~~~~~~

Built-in methods for saving and loading parameter trees to/from XML:

.. code-block:: python

    from pathlib import Path
    
    settings = MySettings()
    
    # Save settings
    settings.save_settings_slot(Path('my_settings.xml'))
    
    # Load settings (replaces tree structure)
    settings.load_settings_slot(Path('my_settings.xml'))
    
    # Update settings (requires matching structure)
    settings.update_settings_slot(Path('compatible_settings.xml'))

**Key difference between load and update:**

* ``load_settings_slot()``: Completely replaces the parameter tree with the loaded structure
* ``update_settings_slot()``: Only updates values; validates that the loaded tree has the same structure (parameter names and hierarchy) as the current tree

Search Functionality
~~~~~~~~~~~~~~~~~~~~

The search feature filters parameters in real-time:

.. code-block:: python

    # Enable search in toolbar
    settings = MySettings(action_list=('search', 'save', 'load'))
    
    # Keyboard shortcuts automatically available:
    # Ctrl+F: Activate search field
    # Esc: Clear search and collapse toolbar
    
    # Programmatic search
    settings.search_settings_slot('exposure')  # Shows only matching parameters

The search is implemented with:

* **Debounced input** (200ms delay) to avoid excessive filtering during typing
* **Case-insensitive matching** against parameter titles
* **Tree visibility management** using pyqtgraph's parameter options

The search is only active when the widget containing the line edit is expanded (i.e. after pressing Ctrl+F or pressing the push button).
Pressing again Ctrl + F / Esc / push button will collapse the widget and restore the tree. 
The search currently only acts on the setOpts at the parameter level and not on the tree itself. This aspect could be change in the future.

Creating Parameters from Different Sources
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The static ``create_parameter()`` method creates Parameter objects from various inputs:

.. code-block:: python

    from pymodaq_gui.managers.parameter_manager import ParameterManager
    from pathlib import Path
    
    # From dictionary list (standard pyqtgraph format)
    params_list = [
        {'title': 'Value:', 'name': 'val', 'type': 'int', 'value': 5}
    ]
    param = ParameterManager.create_parameter(params_list)
    
    # From XML file
    param = ParameterManager.create_parameter(Path('settings.xml'))
    
    # From existing Parameter (creates copy)
    existing_param = Parameter.create(name='test', type='group')
    param_copy = ParameterManager.create_parameter(existing_param)

This is useful when you need to create parameter objects outside of a ParameterManager instance.

Quantities from Numeric Parameters
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

A numeric parameter can carry its unit in its ``suffix`` option. :func:`pymodaq_gui.parameter.utils.q_from_param`
builds the `pint <https://pint.readthedocs.io>`_ quantity (``Q_`` of ``pymodaq_data``) of such a parameter, and
``ParameterManager.q_from_param`` does the same for a Parameter **or** for the names of the successive children (as ``Parameter.child``) leading to a
parameter of ``self.settings``, so that units can be converted without writing the conversion factors:

.. code-block:: python

    class Ramp(ParameterManager):
        params = [{'title': 'Length:', 'name': 'length', 'type': 'float', 'value': 1.5,
                   'suffix': 'mm', 'siPrefix': False}]

    ramp = Ramp()
    ramp.q_from_param('length').m_as('um')   # 1500.0
    ramp.q_from_param(ramp.settings.child('length'))   # the same, from the Parameter

The opposite operation is :func:`pymodaq_gui.parameter.utils.param_from_q` (and ``ParameterManager.param_from_q``): it sets
the value of a numeric parameter from a quantity, converted to the unit of the parameter's suffix. The quantity comes
first, then the parameter (given as a Parameter or, in the manager, as the names of the successive children):

.. code-block:: python

    from pymodaq_data import Q_

    ramp.param_from_q(Q_(2, 'cm'), 'length')   # the suffix is 'mm': the value is now 20.0
    ramp.settings['length']                    # 20.0

    # with update_units=True the suffix of the parameter first takes the unit of the quantity
    ramp.param_from_q(Q_(2, 'm'), 'length', update_units=True)
    ramp.settings.child('length').opts['suffix']   # 'm'
    ramp.settings['length']                        # 2.0

A ``pint.errors.DimensionalityError`` is raised, and the parameter left untouched, if the quantity cannot be converted
to the suffix unit (for instance ``Q_(2, 's')`` for a length) and a ``TypeError`` if the parameter is not an ``int``
or a ``float`` one. A parameter without suffix is dimensionless. Note that the ``limits`` of the parameter are not
converted when the units are updated.

Complete Examples
-----------------

Example 1: Camera Settings with Dynamic UI
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: python

    from pymodaq_gui.managers.parameter_manager import ParameterManager
    from qtpy import QtWidgets
    import sys
    
    class CameraSettings(ParameterManager):
        settings_name = 'camera'
        params = [
            {'title': 'Acquisition:', 'name': 'acquisition', 'type': 'group', 'children': [
                {'title': 'Mode:', 'name': 'mode', 'type': 'list',
                 'values': ['Auto', 'Manual'], 'value': 'Auto'},
                {'title': 'Exposure (ms):', 'name': 'exposure', 'type': 'int',
                 'value': 100, 'min': 1, 'max': 10000, 'readonly': True},
                {'title': 'Gain:', 'name': 'gain', 'type': 'float',
                 'value': 1.0, 'min': 0.1, 'max': 10.0, 'readonly': True},
            ]},
        ]
        
        def value_changed(self, param):
            """Enable/disable manual controls based on mode"""
            if param.name() == 'mode':
                is_manual = param.value() == 'Manual'
                self.settings.child('acquisition', 'exposure').setOpts(readonly=not is_manual)
                self.settings.child('acquisition', 'gain').setOpts(readonly=not is_manual)
    
    
    if __name__ == '__main__':
        app = QtWidgets.QApplication(sys.argv)
        settings = CameraSettings()
        settings.settings_tree.show()
        sys.exit(app.exec_())

Example 2: Application with Persistent Settings
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: python

    from pymodaq_gui.managers.parameter_manager import ParameterManager
    from qtpy import QtWidgets
    from pathlib import Path
    import sys
    
    class AppSettings(ParameterManager):
        settings_name = 'myapp'
        params = [
            {'title': 'Preferences:', 'name': 'prefs', 'type': 'group', 'children': [
                {'title': 'Theme:', 'name': 'theme', 'type': 'list',
                 'values': ['Light', 'Dark'], 'value': 'Light'},
                {'title': 'Auto-save:', 'name': 'autosave', 'type': 'bool', 'value': True},
                {'title': 'Save Interval (min):', 'name': 'save_interval', 'type': 'int',
                 'value': 5, 'min': 1, 'max': 60},
            ]},
        ]
        
        def __init__(self):
            super().__init__(action_list=('search', 'save', 'load'))
            self.config_file = Path.home() / '.myapp' / 'config.xml'
            self.load_config()
        
        def load_config(self):
            """Load config on startup if it exists"""
            if self.config_file.exists():
                self.load_settings_slot(self.config_file)
        
        def save_config(self):
            """Save config"""
            self.config_file.parent.mkdir(parents=True, exist_ok=True)
            self.save_settings_slot(self.config_file)
        
        def value_changed(self, param):
            """Auto-save on any change"""
            if param.name() in ['theme', 'autosave', 'save_interval']:
                self.save_config()
    
    
    if __name__ == '__main__':
        app = QtWidgets.QApplication(sys.argv)
        
        window = QtWidgets.QMainWindow()
        settings = AppSettings()
        window.setCentralWidget(settings.settings_tree)
        window.setWindowTitle('App Settings')
        window.show()
        
        sys.exit(app.exec_())

Example 3: Using ParameterTreeWidget Standalone
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Use ParameterTreeWidget without subclassing ParameterManager:

.. code-block:: python

    from pymodaq_gui.managers.parameter_manager import ParameterTreeWidget
    from pymodaq_gui.parameter import Parameter
    from qtpy import QtWidgets
    
    app = QtWidgets.QApplication([])
    
    # Create widget with toolbar
    tree_widget = ParameterTreeWidget(action_list=('save', 'load', 'search'))
    
    # Create parameters using pyqtgraph
    params = [
        {'title': 'Settings:', 'name': 'settings', 'type': 'group', 'children': [
            {'title': 'Value:', 'name': 'value', 'type': 'int', 'value': 42},
        ]},
    ]
    root_param = Parameter.create(name='root', type='group', children=params)
    
    # Set parameters in tree
    tree_widget.tree.setParameters(root_param, showTop=False)
    
    # Show widget
    tree_widget.widget.show()
    app.exec_()

Best Practices
--------------

1. **Use pyqtgraph parameter types**: Leverage the full range of pyqtgraph's parameter types (int, float, str, bool, list, color, file, etc.)

2. **Structure validation**: Use ``update_settings_slot()`` instead of ``load_settings_slot()`` when loading user-provided settings files to ensure structure compatibility

3. **Efficient filtering**: The search feature uses ``treeChangeBlocker()`` for efficient batch updates when filtering large trees

4. **Keyboard shortcuts**: Enable the search action to provide users with Ctrl+F and Esc shortcuts for better UX

5. **Separate concerns**: Override only the callback methods you need (``value_changed``, ``child_added``, etc.)

6. **XML file management**: Store settings in a user config directory using ``pymodaq_utils.config.get_set_config_dir()``

Common Patterns
---------------

Conditional Visibility
~~~~~~~~~~~~~~~~~~~~~~

Show/hide parameters based on other parameter values:

.. code-block:: python

    def value_changed(self, param):
        if param.name() == 'enable_advanced':
            self.settings.child('advanced_group').setOpts(
                visible=param.value()
            )

Dynamic Parameter Creation
~~~~~~~~~~~~~~~~~~~~~~~~~~

Add/remove parameters dynamically:

.. code-block:: python

    def value_changed(self, param):
        if param.name() == 'num_channels':
            parent = self.settings.child('channels')
            # Remove existing children
            parent.clearChildren()
            # Add new children
            for i in range(param.value()):
                parent.addChild({
                    'title': f'Channel {i}:', 
                    'name': f'ch_{i}', 
                    'type': 'bool', 
                    'value': True
                })

Cascading Updates
~~~~~~~~~~~~~~~~~

Update related parameters when one changes:

.. code-block:: python

    def value_changed(self, param):
        if param.name() == 'sample_rate':
            max_freq = param.value() / 2  # Nyquist
            self.settings.child('filter', 'cutoff').setLimits((0, max_freq))

See Also
--------

* :ref:`Parameter Manager API <api-managers_parameter_manager>`
* `pyqtgraph Parameter documentation <https://pyqtgraph.readthedocs.io/en/latest/parametertree/index.html>`_
* `pyqtgraph ParameterTree documentation <https://pyqtgraph.readthedocs.io/en/latest/parametertree/parametertree.html>`_

.. _modules_manager:

Modules Manager
+++++++++++++++

``ModulesManager`` (``pymodaq.utils.managers.modules.modules_manager``) is how an extension reaches the actuators
(``DAQ_Move``) and detectors (``DAQ_Viewer``) of the Dashboard: it lists them, remembers which of them are *selected*,
moves the selected actuators, grabs the selected detectors, and tells you when they are done. An extension never creates
control modules (see :ref:`custom_app`), it uses them through its ``ModulesManager``.

.. contents::
   :local:
   :depth: 2

Where you get one
-----------------

* ``self.modules_manager`` in a ``CustomExt`` (and in any object using ``DashboardMixin``). By default it is a
  ``ModulesManager`` created for this object by ``init_dashboard``: its lists hold the same ``DAQ_Move`` and ``DAQ_Viewer``
  objects as the Dashboard, but **its selection is its own**, so two extensions can work with different instruments at
  the same time. Give another class with the ``module_manager_class`` argument of ``CustomExt.__init__`` if you need one.
* ``dashboard.modules_manager``, the manager of the Dashboard. A class with ``own_modules_manager = False`` (the State
  and ROI managers) gets this one as its ``modules_manager``. Its selection is shared by everything using it: the *Move* and
  *Scanner* elements of the Sequencer move through it (the *Grab* and *Choice* elements have a manager of their own).
* ``ModulesManager(detectors=..., actuators=...)`` for tests or scripts: it takes lists of modules, and selects none.

The lists are filled by the Dashboard when an experiment is applied, and an extension refreshes its own copy in
``do_things_after_experiment_set`` (see :ref:`customext_experiment_state`). **Setting the lists empties the selection**
(``actuators_all = ...``, ``detectors_all = ...``, and so ``do_things_after_experiment_set``): choose the modules again
after a new experiment.

What it holds
-------------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Attribute
     - Content
   * - ``detectors_all``, ``actuators_all``, ``modules_all``
     - all the ``DAQ_Viewer``, all the ``DAQ_Move``, both
   * - ``detectors``, ``actuators``, ``modules``
     - the selected ones
   * - ``detectors_name``, ``actuators_name``, ``modules_name``
     - the titles of all of them (``modules_name`` is all the modules)
   * - ``selected_detectors_name``, ``selected_actuators_name``
     - the titles of the selected ones. Can be set (see below)
   * - ``Ndetectors``, ``Nactuators``
     - the number of selected modules
   * - ``get_mod_from_name(name, mod)``, ``get_mods_from_names(names, mod)``
     - the module(s) of this title, ``mod`` is a ``ModuleType`` (``Detector`` by default, ``Actuator`` or ``Control`` for
       both). ``get_mod_from_name`` returns ``None`` and logs a warning if the title is unknown
   * - ``settings_tree``, ``settings``
     - the parameter tree to put in your UI: two lists with check boxes, to select the modules, and the *probe* actions
       below. It is a ``ParameterManager``: the selection made by the user is the one of ``selected_*_name``

The module titles are the identifiers: they are unique, they are what you give to select a module, and they are stamped as
the ``origin`` of the data coming back from a module.

Selecting modules
-----------------

Everything below acts on the **selected** modules. Select by title::

    self.modules_manager.selected_detectors_name = ['Det1', 'Det3']
    self.modules_manager.selected_actuators_name = ['X_axis']

The selection can also be made by the user in ``settings_tree``. Two traps:

* A name that is not in the list of the manager is not an error: **the whole assignment is ignored** and the selection
  stays as it was (``['X', 'unknown']`` selects nothing new). Check ``selected_*_name`` if the names come from a
  settings file.
* The selection starts empty, and is emptied each time the lists are set (new experiment).

Signals
-------

.. list-table::
   :header-rows: 1
   :widths: 30 30 40

   * - Signal
     - Emits
     - When
   * - ``detectors_changed``, ``actuators_changed``
     - the list of the selected titles
     - the selection changed (by the user, by code, or because the lists were set)
   * - ``det_done_signal``
     - a ``DataToExport`` with the data of all the selected detectors
     - all of them have answered a grab
   * - ``move_done_signal``
     - a ``DataToExport`` of ``DataActuator``, one per selected actuator
     - all of them have reached their target (or ``move_actuators`` has ended, on a timeout too)
   * - ``timeout_signal``
     - the list of the titles that did not answer
     - a grab or a move was not completed in time (see below)
   * - ``modules_added_signal``
     - nothing
     - ``add_modules`` was called

Grabbing data
-------------

The detectors have to be *connected* to the manager for it to count their answers: ``connect_detectors()`` connects the
``grab_done_signal`` of the selected detectors to the manager, ``connect_detectors(False)`` disconnects them. The
``*_with_callback`` methods do it for you.

``grab_data_with_callback(callback=..., Naverage=None, check_do_override=True, do_connect_modules=True, detach_after_callback=True)``
    Asks each selected detector for a snap and returns immediately. ``callback(dte)`` is called with the data of all of
    them when the last one has answered. It is connected to ``det_done_signal``. With ``detach_after_callback=True``
    (the default) the manager calls ``forget_callback`` on your behalf right before running the callback, which
    disconnects the callback and the detectors. With ``detach_after_callback=False`` the callback **stays connected**:
    call ``forget_callback(callback, module_type=ModuleType.Detector)`` yourself in the callback (or when a timeout is
    reported).

``grab_data(...)``
    The same, blocking: it waits for the answers, processing the Qt events in a loop, and returns the ``DataToExport``.
    You have to call ``connect_detectors()`` before and ``connect_detectors(False)`` after: without it nothing counts the
    answers and the call returns an empty ``DataToExport`` after the timeout.

``Naverage`` overrides the number of averages of each detector for this grab (otherwise the one of the module is used).
``check_do_override`` skips the detectors that a ``DataMixer`` detector is computing from.

The data of the detectors are told apart by their ``origin``, the title of the detector (a detector with several channels
sends one ``DataWithAxes`` per channel, all with the same ``origin``).

Moving actuators
----------------

The positions are given in a ``DataToExport`` holding one ``DataActuator`` per actuator, **named like the actuator**
(a ``DataToActuators`` also carries the mode). Their number has to be the number of selected actuators.

``move_actuators_with_callback(dte_act, mode=MoveType.ABS, callback=None, do_connect_modules=True, detach_after_callback=True)``
    Selects the actuators named in ``dte_act``, starts the moves and returns immediately. ``callback(dte)`` is called with
    the positions reached when all the actuators have told they are done. Same rule as for the grab: with
    ``detach_after_callback=False`` call ``forget_callback(callback, module_type=ModuleType.Actuator)`` yourself. The
    default mode is absolute, give ``mode=MoveType.REL`` for relative moves (a ``DataToActuators`` brings its own mode, which is then used). Older
    versions of this method defaulted to relative moves: give the mode explicitly in code that has to run on them.

``move_actuators(dte_act, mode=MoveType.ABS, polling=True)``
    Starts the moves and, with ``polling=True``, waits for them in a loop (blocking, as ``grab_data``). The actuators
    have to be connected (``connect_actuators()``) and selected beforehand. Deprecated in favour of the callback version,
    which does not run a nested event loop.

``connect_and_move_actuators(dte_act, mode, polling, slot, signal)``
    Selects the actuators of ``dte_act``, connects them, calls ``move_actuators`` and disconnects them.

An actuator is *done* when its plugin has called ``move_done`` (see :ref:`move_home` for the homing), so that a move is as slow
as the slowest actuator.

``connect_actuators(connect=True, slot=None, signal='move_done')`` and ``connect_detectors(connect, slot)`` can also be
used to follow the modules continuously, with your own slot: ``signal='current_value'`` connects the
``current_value_signal`` of the selected actuators, and ``slot`` receives the data of each detector, as the DAQ_Logger does.

Timeouts
--------

A grab or a move that is not completed in time does not raise: the manager logs an error and emits
``timeout_signal`` with the titles of the modules it did not hear from. The duration is read from the configuration at
each call: ``[viewer] timeout`` for the detectors (in ms, 10000 by default) and ``[actuator] polling_timeout_s`` for the
actuators (in s, 20 by default). A blocking call returns at the timeout (with the data received so far); with a callback,
the callback is never called and the timeout only tells you. Connect ``timeout_signal`` to stop what you were doing. With
``detach_after_callback=True`` (the default) the manager also forgets the callback (and disconnects the modules) by
itself at the timeout; with ``detach_after_callback=False`` call ``forget_callback`` yourself.

Probing
-------

The two actions of ``settings_tree`` (*Probe detectors* and *Probe actuators*) are a quick check for the user. The first
snaps the selected detectors and lists the channels they send in the tree below (``get_probed_data_full_names(dim)``
returns their names, to offer them in a list); the second asks for target positions in a dialog, moves the selected
actuators and shows the positions reached. ``probe_detectors()`` and ``probe_actuators()`` can be called from code.
``get_det_data_list`` and ``test_move_actuators`` are the deprecated names of these methods.

Use cases
---------

Each snippet is run by ``tests/utils/managers/modules_manager_use_cases_test.py`` on mock modules.

Move, then grab, without blocking the GUI
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The chain of callbacks used by the Sequencer elements (``sequencer/utilities/elements/move.py``, ``grab.py`` and
``scanner.py``) and by the ramping extension (``ramping/ramping.py``, ``go_to_ini_ramp``):

.. code-block:: python

    from pymodaq.control_modules.enums import MoveType
    from pymodaq.utils.data import DataActuator
    from pymodaq_data.data import DataToExport

    def start(self, positions: dict[str, float], detectors: list[str]):
        dte_move = DataToExport('targets', data=[DataActuator(name, data=value)
                                                 for name, value in positions.items()])
        self.modules_manager.selected_detectors_name = detectors
        self.modules_manager.move_actuators_with_callback(dte_move, mode=MoveType.ABS,
                                                          callback=self._on_move_done)

    def _on_move_done(self, dte_positions: DataToExport):
        self.modules_manager.grab_data_with_callback(callback=self._on_grab_done)

    def _on_grab_done(self, dte: DataToExport):
        ...  # use the data: dte.get_data_from_name(...), dte.get_origins()

``move_actuators_with_callback`` selects the actuators, ``grab_data_with_callback`` uses the detectors selected before. Both detach their callback by themselves before calling it
(``detach_after_callback=True``), so there is no ``forget_callback`` to write.
Nothing waits: the GUI stays alive during the moves and the grabs.

A loop that blocks until each step is done
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The optimizers (``optimizers_base/optimizer.py``, ``run_opti``), the PID (``pid/pid_controller.py``) and the Data Mixer
(``data_mixer/data_mixer.py``, ``snap``) use the blocking calls, each step needing the result of the previous one
(``grab_datas`` in the PID is the old name of ``grab_data``). They will be progressively moved to the ``*_with_callback``
sequences, which do not run a polling loop in the GUI thread: prefer those in new code.

.. code-block:: python

    self.modules_manager.selected_actuators_name = ['X_axis']
    self.modules_manager.selected_detectors_name = ['Det1']
    self.modules_manager.connect_actuators()
    self.modules_manager.connect_detectors()
    try:
        while self.running:
            positions = self.modules_manager.move_actuators(dte_targets, mode=MoveType.ABS)
            dte = self.modules_manager.grab_data()
            ...
    finally:
        self.modules_manager.connect_actuators(False)
        self.modules_manager.connect_detectors(False)

Connect once before the loop, disconnect after it (in a ``finally``). Disconnect before you change the selection:
``connect_detectors(False)`` and ``connect_actuators(False)`` disconnect the modules **selected at that time**, the ones
unselected since stay connected. Prefer the callbacks when the GUI has to stay responsive.

Choose the modules, and follow the user
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Put ``self.modules_manager.settings_tree`` in your UI to let the user select, as ``daq_logger`` does (``daq_scan`` puts
the parameters of the manager in its own trees), and
react to ``actuators_changed`` and ``detectors_changed`` (``daq_scan.py``: ``clear_plot_from``, ``update_actuators``).
Or select from your own settings with ``selected_*_name``, as the optimizers do from their model
(``optimizers_base/models.py``).

React to a new experiment
~~~~~~~~~~~~~~~~~~~~~~~~~

The modules are destroyed and created again with each experiment: the objects you kept (a ``DAQ_Move``, a list, a signal
connection) are gone and the selection is empty. Reimplement ``do_things_after_experiment_set``, call ``super()``
first, and rebuild from ``self.modules_manager``:

.. code-block:: python

    def do_things_after_experiment_set(self, experiment_name: str, show_dashboard: bool = None):
        super().do_things_after_experiment_set(experiment_name, show_dashboard)
        self.settings.child('actuator').setLimits(self.modules_manager.actuators_name)
        self.settings.child('detectors').setValue(dict(all_items=self.modules_manager.detectors_name,
                                                       selected=[]))

(``ramping/ramping.py`` does this for its actuator and detector lists.)

Rules
-----

* Never create control modules in an extension, use the ones of ``self.modules_manager``.
* Select the modules before moving or grabbing; give one position per selected actuator, named like it.
* Connect before a blocking call and disconnect after it; the ``*_with_callback`` calls detach their callback by
  themselves when it runs or at the timeout (``detach_after_callback=True``), otherwise call ``forget_callback`` yourself.
* Handle ``timeout_signal``: a missing answer is reported by it only.
* Start again from an empty selection after a new experiment.
* Do not share a ``ModulesManager`` between extensions, unless it is on purpose the one of the Dashboard.

.. _roi_manager_dev:

ROI Manager
+++++++++++

``ROIManager`` (``pymodaq.utils.managers.roi_manager.roi_manager``) saves and restores the regions of interest (ROIs)
defined in the viewers of the Dashboard detectors. Users see it as described in :ref:`roi_manager`; this section is
for code that needs to use it.

* The Dashboard creates it: ``dashboard.roi_manager``. It is a ``ManagerBase`` (see the sections above) with
  ``entry_type = 'roi'``: an entry is a ``.rois`` file in the ``rois`` folder of the user configuration folder
  (``pymodaq.utils.config.get_set_roi_manager_path``). Do not confuse it with the ROI manager of a single viewer
  (``viewer.roi_manager``), which is where the ROIs actually live.
* Like the State manager it uses the ``ModulesManager`` of the Dashboard (``own_modules_manager = False``) and cannot
  execute an entry without a Dashboard (``can_execute_entry``).
* An entry holds the checked ROIs of the *ROIs* list: for each of them the parameter of the ROI in its viewer,
  with its path ``[detector title, viewer title, ROI name]``, serialized with the ``SerializableFactory``.
* When an experiment is set (``do_things_after_experiment_set``), the manager refreshes its list of viewers, creates
  an entry named after the experiment if there is none, and loads it. It executes it only if ``restore_rois`` is true
  in the ``[viewer]`` section of the preferences.
* Executing an entry clears the ROIs of each viewer it mentions and adds the saved ones; detectors that are no longer
  in the Dashboard are skipped with a warning.

From an extension or a script, use the usual ``ManagerBase`` methods on ``dashboard.roi_manager``:

.. code-block:: python

    roi_manager = dashboard.roi_manager
    roi_manager.update_viewer_list_from_dashboard()   # after adding or removing detectors
    roi_manager.update_roi_list()                      # list the ROIs of the selected viewers
    roi_manager.save_check(bypass_dialog=True)        # save the checked ROIs in the current entry, without asking
    roi_manager.execute_entry('my_experiment')         # re-create the ROIs of an entry in the viewers

Rules:

* The list of viewers is not updated by itself when you add detectors to a running Dashboard: refresh it before
  saving.
* ROIs are saved by viewer title, so renaming a detector or a viewer makes its saved ROIs unusable.




.. _state_concept:

The concept of a State
~~~~~~~~~~~~~~~~~~~~~~

The :class:`~pymodaq.utils.managers.state.state_manager.StateManager` lets a State state what it is about, through a
:class:`~pymodaq.utils.managers.state.concepts.StateConcept`: a *concept* (a ``value``, generally an :term:`IRI`, and a
``label`` to display) or a free *text* (a short label shown in the lists, and an optional description shown in a
tooltip, in the same fields of the file). It is stored in the header of the ``.state`` file, after the *parallel* and
*blocking* flags and before the sub-entries, and only when set: files without a concept are unchanged. It is read with
:func:`~pymodaq.utils.managers.state.state_runner.read_state_content`.

Plugins, in particular DashBoard extensions, propose concepts by registering a provider, a callable returning a list
of ``StateConcept``:

.. code-block:: python

    from pymodaq.utils.managers.state.concepts import StateConcept, concept_providers

    def my_concepts():
        return [StateConcept.term('http://example.org/spectro#ReferenceMeasurement', 'Reference measurement')]

    concept_providers.register('my_plugin', my_concepts)

A provider that raises is logged and ignored. The manager emits ``concept_changed`` when the concept changes (picked by
the user, loaded with a State or set with ``set_concept``), ``updated_entry`` after a State is loaded, and
``show_message(message, warning=False)`` displays a line under its toolbar (a warning is also logged and shown in a
popup). The ontology manager is reachable from a plugin with ``dashboard.extra_managers['ontology']``.
