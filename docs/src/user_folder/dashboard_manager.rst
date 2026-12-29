.. _dashboard_manager:

Dashboard Managers
==================

.. note::

  Since version 5.2.0 all the *DashBoard Managers* below share the same structure (see API and description
  below).

A Dashboard Manager is a window to create entries for a given task. These entries are
saved (and loaded) as files in the pymodaq system-wide configuration folder. The Manager GUI
allows a unified framework to deal with entry creation, deletion, copy, reloading and execution
(see :numref:`manager_toolbar`).


   .. _manager_toolbar:

.. figure:: /image/dashboard/manager_toolbar.png
   :alt: toolbar

   A toolbar to browse, create, delete, save, reload and execute a given entry managed by the manager.

The arrow of the *Save* button offers two other ways to save:

* **Save as...** saves the current settings under a new name and goes on with that entry. The former one keeps its file
  as it was last saved.
* **Save a copy as...** saves them under a new name too, but stays on the current entry.

For an *Experiment*, what is stored under its name (its States, Overshoots, ROIs and dock layout) is copied with it.

Browsing and executing the entries is also possible from the Dashboard toolbar (see :numref:`dashboard`
 and :numref:`dashboard_manager_toolbar` below)

   .. _dashboard_manager_toolbar:

.. figure:: /image/dashboard/dashboard_manager_toolbar.png
   :alt: toolbar

   Toolbar from the manager incorporated into the Dashboard. The various managers can be opened from there and entries
   can be browsed and directly executed. In red, the Experiment toolbar, in blue the State toolbar, in yellow the
   Overshoot toolbar and in purple the Extension toolbar (see below)


Depending on the task it manages, a manager entry will be different (see below an Experiment entry and a State entry).
An Experiment features a list of actuators and detectors in a Parameter Tree while a State is a list of actions one can
perform on control modules settings for a given *Experiment*, all this in a table.

.. _experiment_manager:

Experiment manager
------------------

The *Experiment manager* is an object that helps to generate, modify and save a set of Control Modules to be displayed
in a :ref:`Dashboard_module`.

An Experiment entry is a set of actuators and detectors represented in a tree like structure, see
:numref:`experiment_fig`.

.. note::
  As of version 5.2.0, PyMoDAQ changed the vocabulary related to presets and split this concept into Experiment
  (a set of instruments: either actuators or detectors) and State (particular values of the instruments settings,
  actuators value...). Both Experiment and State can be loaded at any time


   .. _experiment_fig:

.. figure:: /image/dashboard/preset_fig.png
   :alt: preset_fig

   An example of an Experiment creation named *default* containing 4 actuator modules and 3 detector
   modules.

Only a few options are available for the Experiment. It is merely there to configure the type and list of
control modules to be added in the Dashboard. The only options are related to the master/slave status
(see :ref:`multiple_hardware`) and if it should be initialized at startup. For configuration of
the initial settings of the control modules, see below the :ref:`state_manager`.


.. _state_manager:

StateManager
------------

.. note::

  New in version 5.2.0


   .. _state_fig:

.. figure:: /image/dashboard/state_manager_fig.png
   :alt: state_manager_fig

   An example of a *State* creation named *default* and related to the *beam_steering* Experiment
   This State contains 5 subentries: three to set some specific settings to the Theta and
   Xaxis actuators, one to set the Temperature actuator's value and one to set the Det1D detector's setting.
   This *default* configuration is executed at startup just after the Experiment has been loaded. Each subentry is
   set sequentially in the order displayed in the right table. You can easily drag and drop items.

Once the :ref:`experiment_manager` is done loading its configured control modules, the StateManager
can be opened. In fact, for each Experiment file, a state called *default* (empty by default)
will be created and loaded after the loading of the control modules. But then any predefined State
can be loaded at any time.

A State is made by selecting a given settings (left side of :numref:`state_fig`)
and dragging/dropping it to the table on the right. You can also use double clicking
a setting to move it to a State or use the right arrow in the middle of the window.
If you select a group parameter, all its children will be moved in the State.
All but only the ones that are valid as State allowed settings.

Three special *state* subentries are available from the context menu (right click while
the mouse is hovering the State table), see :numref:`state_context_menu`.

   .. _state_context_menu:

.. figure:: /image/dashboard/state_context_menu.png
   :alt: state_fig

   The StateManager context menu

These let you define:

* the Initialization of a given control module
* the value of an Actuator (an absolute move will be done)
* a Waiting time before moving to the next subentry
* stopping control modules or extensions
* another State of the same Experiment (*State* entry): it is applied as it is saved, with its own options, when this
  entry is reached, and the entry is over when the included State is. A State including others is a *composite* State, a State without such an entry is an
  *elementary* one. A State cannot include itself, directly or through other States: such an entry is reported as
  failed.

Two toolbar actions, next to the execute one, control how a State is executed:

* *Sequential/parallel Execution*: when unchecked (green, the default), each subentry waits for the previous one to be
  completed (for instance an actuator to reach its target) before being executed; when checked, all subentries are
  started at once.
* *Wait for completion* (hourglass icon): when checked (the default), each subentry is over only once its module has
  done what is asked (an actuator reached its target, a module is initialized), so the State is applied when all of
  them are done and code running afterwards, after ``state_manager.execute_entry()``, can rely on it. When unchecked
  (parallel execution only), the modules are just started and the State is considered applied at once: the actuators
  keep moving after that. The action is only selectable for a parallel execution: a sequential execution always waits,
  as each subentry waits for the previous one.

Both options are saved in the State file, so a State is always executed as it was saved (also when executed by name
from the sequencer). States saved before the *Wait for completion* option existed wait for completion.

A State can also say what it is about, with the *Concept* combo box, just below the State toolbar: either a concept of a
vocabulary (for instance an ontology) offered by the installed plugins, or a free text typed with the plus button next to
the list. The free texts already used by the other States of the Experiment are proposed too. The choice is saved in
the header of the State file (States saved without it simply have no concept). The list is rebuilt each time the State
manager is shown, a concept is only a description of the State: it does not change what is executed. A line of messages,
under the concept, reports what the manager has to tell about the State being edited.

The *Execute* action of a manager (also from the toolbar of the Dashboard) runs what is currently set in the manager,
also if it has not been saved: options or subentries changed in the table are used, and the State file is not modified
(use the save action to keep them). Setting ``ask_before_executing_unsaved = true`` in the ``[manager]`` section of
the gui configuration (*gui.toml*) makes the managers (State, Scan, Experiment...) ask, when their settings differ from the saved entry,
whether to save them before executing, to execute without saving or to cancel. Executing a State by its name from code, ``execute_entry('my_state')``, loads the
saved State first.

From code, ``execute_entry(blocking=True)`` or ``execute_entry(blocking=False)`` overrides this action. By default the
call itself returns only once the State is applied, running a local Qt event loop meanwhile (the interface stays
responsive, so this only works from the main thread). ``execute_entry(block_caller=False)`` returns at once instead, the
end of the execution being signalled by ``applied_entry`` (this is what the sequencer does, with the options saved in the State).
``execute_entry(timeout=10)`` stops waiting after 10 s (the State keeps being applied); the default timeout is the
``execution_timeout_s`` entry of the ``[state]`` section of *pymodaq.toml* (0, the default, waits for ever).

There are also many ways to move around and delete the subentries: either using the
arrows in the middle of the window (look at their tooltip) or shortcuts: Ctrl+Up to move up,
Del to delete...


.. _extension_manager:

Extension Manager
-----------------

The Extension Manager is using the Manager Framework to allow the display of all installed Dashboard Extensions. You
cannot really configure Extensions as you do with Experiments or States but the manager framework provides built
in toolbar (see :numref:`dashboard_manager_toolbar` in purple), to be used as a shortcut to quickly load an extension
from the Dashboard or from other Modules (like the launcher).

If loading an Extension from somewhere else than from a Dashboard, an empty Dashboard will be created first.
You'll then have to load first an Experiment before you can use your extension.



.. _overshoot_manager:

Overshoot manager
-----------------

.. note::

  As of version 5.2.0 the overshoot manager has also been rewritten to use the general framework described above and also
  to use entries from the StateManager to trigger a *safe* state of your experiment setup...


The *Overshoot* manager, triggered either from the toolbar or the *Tools* menu (see :numref:`dashboard_manager_toolbar`
in yellow),
is used to configure **safety actions** (for instance the absolute positioning of one or more
actuators, such as a beam block to stop a laser beam) when a detected value (from a running detector module or
actuator's value) gets above or below some predefined threshold, see :numref:`overshoot_manager_fig`. A given Overshoot
is set for a given Experiment and will trigger a predefined State. For one Experiment, one can define several Overshoot
each with their given State. However, only one at a time is activated.



  .. _overshoot_manager_fig:

.. figure:: /image/dashboard/overshooter_fig.png
   :alt: overshoot_fig

   An example of an Overshoot creation named *default* that triggers the *default* State by monitoring if the value of
   the Xpiezo is above 10 or if the Ypiezo is below 50.


.. _roi_manager:

ROI manager
-----------

The *ROI* manager saves and restores in one click the regions of interest (ROIs) defined in the viewers of the
detectors of the Dashboard (see :ref:`viewers_rois` for how to define ROIs in a viewer).

Its entries are attached to the current Experiment: an entry named after the Experiment is created automatically
when the Experiment is loaded. Entries are stored in the *rois* folder of the user *.pymodaq* folder (see
:ref:`section_configuration`).

Its window shows two lists, see :numref:`roi_manager_fig`:

* *Viewers*: the viewers of all the detectors of the Dashboard (use the *Update viewers* button, first of the
  toolbar, to refresh it after adding or removing detectors);
* *ROIs*: the ROIs defined in these viewers, named ``detector/viewer/ROI_xx/type``. The checked ones are the ones
  saved in the entry when saving it.

   .. _roi_manager_fig:

.. figure:: /image/managers/roi_manager_window.png
   :alt: roi_manager_fig

   The ROI manager with the entry of the *default* Experiment. The toolbar gives the usual manager actions
   (refresh the viewers list, browse, copy, create, delete, save, reload and execute an entry). On the left the viewers
   of the Dashboard detectors, on the right the ROIs defined in these viewers.

Executing an entry (from the ROI manager or from the *ROIs* menu and toolbar of the Dashboard) re-creates its ROIs in
the corresponding viewers and shows their ROI panel. Detectors or viewers of the entry that no longer exist in the
Dashboard are skipped.

By default, the ROIs are not restored when an Experiment is loaded. Set ``restore_rois = true`` in the ``[viewer]``
section of the *pymodaq* preferences (see :ref:`configfile`) to execute the ROI manager entry of the Experiment
each time it is loaded.


.. _Remote_module:

Remote Manager
--------------

In construction

