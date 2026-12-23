.. _Dashboard_module:

Dashboard
=========

.. _dashboard_cli_arguments_note:

.. note::

    This module can be started from a terminal, using the command ``dashboard`` in an activated environment where
    PyMoDAQ is installed.

    A list of accepted command-line arguments are available, you can list them using ``dashboard -h``. For now the
    accepted arguments are the following:

    * ``-exp`` or ``--experiment`` followed by an existing experiment name will start the dashboard with the
      selected experiment loaded. For example ``dashboard -exp default`` should start the dashboard with the default
      experiment.

Introduction
------------

.. include:: ../../../packages/pymodaq/src/pymodaq/dashboard.help.md
   :parser: myst_parser.sphinx_
   :start-line: 2
   :end-before: <!-- end of intro -->

This module has one main window,
the dashboard (:numref:`dashboard`) where a log and all declared actuators and detectors
will be loaded as instances of DAQ_Move and DAQ_Viewer.
The dashboard gives you full control for manual adjustments
of each actuator, checking their impact on live data from the detectors. Once all is set, one can move on to
different actions.

  .. _dashboard:

.. figure:: /image/dashboard/dashboard.png
   :alt: dashboard

   Dashboard user interface containing all declared control modules (actuators/detectors) and some initialization info.

.. :download:`png <dashboard.png>`


Menu Bar Description
--------------------

:numref:`dashboard_menu` displays the menu of the *Dashboard* window with access to all the tools useful
within PyMoDAQ and described below:

  .. _dashboard_menu:

.. figure:: /image/dashboard/dashboard_menu.png
   :alt: dashboard_menu

   Dashboard menu bar.

The **File** menu will allow you to:

* create a new Experiment file
* Restart or Quit the Dashboard

The **View** menu is allowing the user to save/load layouts of docked windows within the *Dashboard* and display or not
the various toolbars

.. note::

    Docked Windows Layout: once an *Experiment* has been loaded and the arrangement of the *Control Modules*
    (their docked panels) suits you, **Save Layout** (View menu) saves it in a *layout* file named after the loaded
    experiment, in the layouts folder, without asking for a file name. At each later loading of this experiment, this
    file is loaded again, and only this one: moving docks does not save anything by itself. **Save Layout as...** saves
    the arrangement in any file, and **Load Layout** loads any layout file (the layouts folder is proposed).

    A dock that is only open when the user asks for it (a tool) can be marked with
    :func:`pymodaq_gui.utils.layout.exclude_dock_from_layout`: no layout file remembers it, and loading a layout
    never fails or shows it again because of it.
=======
    The Settings, ROIs and Controls docks of the *Dashboard* are marked this way.


The **Tools** menu will allow you to:

* Open the Experiment Manager (see :ref:`experiment_manager`)
* Open the State Manager
* the Overshoot Manager
* Open the Notes panel to write comments during an experiment (see :ref:`dashboard_notes`)
* Load Extensions of the Dashboard
* Look at the current log file in the default editor. The older logs can be found in the *.pymodaq* folder,
  see :ref:`section_configuration`.
* Open and modify the Preferences related to all pymodaq modules and plugins (see :numref:`dashboard_edit_config`)
* Run the leco Coordinator (see :ref:`leco_communication`)


  .. _dashboard_edit_config:

.. figure:: /image/configuration/edit_config.png
   :alt: config_file

   Preferences popup window.


The **Tools/Experiment** menu lets you create or modify (using the :ref:`experiment_manager`) *experiments* that are XML
files defining a set of actuators and detectors used for a given experiment. Each experiment has therefore a corresponding
experiment file. At startup, the program checks for existing experiment files and creates a menu entry for each of them.

The **State** menu, new from version 5.2.x, lets you create or modify (using the :ref:`state_manager`)
*States* that are binary files defining the values of the settings of all actuators and detectors
declared in the Dashboard (from the loaded experiment). One can therefore easily switch between different states, hence
different settings for the control modules. Special *actions* are also available such as the initialization of control
modules (could be interesting if some settings have to be set before initialization) or defining a value for an actuator.

The **Overshoot** menu is used to configure actions like stopping the acquisition or setting the value of a given
actuator when a detected value (from a running detector module) gets
out of range with respect to some predefined bounds. For details, see :ref:`overshoot_manager`.

The **ROI Modes** menu, see :ref:`roi_manager`, is used to save the state of all regions of interest defined by a user
within the 1D or 2D viewers declared in the *DAQ_Viewers* control modules in the *Dashboard*. You can then, in one go,
recall a particular complex configuration for data acquisition.

The **Remote/Shortcuts Control** menu, see :ref:`Remote_module`, is used to define key sequences on a keyboard or buttons/joysticks on a gamepad to
trigger specific actions from the *Control modules*, for instance jogging of the actuator values using a joystick or grabbing
data from a detector using a button.

The **Journal/Notes** entry shows or hides the panel described in :ref:`dashboard_notes`.

The **Extensions** menu lets the user load an installed extension. Default ones are the *DAQ_Scan* or
*DAQ_Logger* ones. More specific ones can be installed, for instance the package `PyMoDAQ Femto`__

__ https://pymodaq-femto.readthedocs.io/en/latest/


.. _dashboard_notes:

Notes during an experiment
--------------------------

The metadata of a measurement are mostly written when it starts, when nobody knows yet how good the data will turn
out. The **Journal/Notes** panel lets you write a comment *while* the experiment is running, for instance "laser unstable
since 14:10" or "sample moved", and keeps it with the data.

Open it with **Tools / Journal/Notes** or with the shortcut **Ctrl+J** (it is closed by default; the extensions have the same entry in their *Tools* menu, and
all the windows show the same notes). It appears on the far left of the dashboard
(:numref:`dashboard_notes_fig`). As for the ROIs panels, the button at the top right of its title detaches it into a
floating window (and attaches it again), and the cross closes it.

.. _dashboard_notes_fig:

.. figure:: /image/dashboard/notes_dock.png
   :alt: notes_dock

   The Notes panel on the left of the dashboard: the notes of the session (rendered as Markdown), the box where the
   next note is typed, its tag and the *Log note* button.

* Type your comment in the lower text box. It is kept exactly as typed, you can use Markdown if you like.
* The **Author** field shows the user name of the preferences. Change it if somebody else than the user of the
  computer is taking the notes: the change lasts until the application is closed and every Notes panel follows it.
* Optionally choose a **tag** in the list. The **+** button adds a tag to the list, a right click on the selected tag
  removes it. The tags are kept in the preferences (``notes`` section of the ``pymodaq_gui`` configuration).
* Press **Log note** (or ``Ctrl+Enter``). The note gets the current time and cannot be modified afterwards. The text
  box is cleared and the note appears in the history above.
* The line under the button gives the number of open files and of running savings (scan, logger...), and its tooltip
  lists them. The next note belongs to these running savings.

The panel has two tabs. **Notes** is the one described above. **Journal** is a read-only view of a journal file
(see below): it opens on the journal of the day and follows the notes you log. The **Today** button comes back to
the journal of the day, **Open journal...** reads any other journal file (a day before, a file from a colleague), and
the arrow button reads the file again. A journal is never modified from this tab.

Each note is written in three places:

* in the ``/RawData/Logger`` array of every h5 file that is open at that moment, with its time in the
  ``/RawData/Logger_time`` array (a file that is not open is never created or opened for a note, and a file only holds
  the notes typed while it was open),
* in a text file ``notes_<YYYYMMDD>.jsonl`` in the folder of the day, where the data files are saved (one line per
  note, JSON Lines format), so the notes are kept even if no file is open,
* in the notes journal, that other tools, such as a connection to an electronic lab notebook, can follow.

For the developers, how this works and how to log a note from the code (``CustomApp.log_note``) is explained in
:ref:`experiment_notes`.


.. _dashboard_external_toolbar:

The Dashboard toolbar in extensions
-----------------------------------

Most extensions (DAQ_Scan, DAQ_Logger, PID, DataMixer, Sequencer, Ramping, optimizers...) display a *Dashboard
toolbar* (see :numref:`dashboard_external_toolbar_fig`) so you can interact with the Dashboard without leaving the
extension window:

* **Show/Hide Dashboard**: shows or hides the Dashboard window (and its control modules). Closing the Dashboard
  window only hides it, and it is shown again when the extension is closed
* **Experiment**: a button to open the :ref:`experiment_manager`, a list of the available experiments and a button to
  apply the selected one. The list is synchronized with the one of the Dashboard
* **State**: a button to open the :ref:`state_manager`, a list of the states defined for the current experiment and a
  button to apply the selected one

  .. _dashboard_external_toolbar_fig:

.. figure:: /image/dashboard/dashboard_external_toolbar.png
   :alt: dashboard toolbar

   The Dashboard toolbar as displayed in an extension.

When developing an extension deriving from ``CustomExt``, this toolbar is added by calling its
``create_dashboard_toolbar`` method, whose arguments let you show or hide each of the three groups above. See :ref:`customext_experiment_state` for how an extension uses the Experiment and State managers.



.. _multiple_hardware:

Multiple hardware from one controller
-------------------------------------

Sometimes one hardware controller can drive multiple actuators and sometimes detectors (for instance a XY translation stage). For
this particular case the controller should not be initialized multiple times. One should identify one actuator
referred to as *Master* and the other ones will be referred to as *Slave*. They will share the same controller
address represented in the settings tree by the *Controller ID* entry. These settings will be activated
within the plugin script where one can define a unique identifier for each actuator (U or V for the conex
in :numref:`daq_move_gui_settings`). This feature can be enabled for both DAQ_Move and DAQ_Viewer modules but will be
most often encountered with actuators, so see for more details: :ref:`multiaxes_controller`. This has to be done using the Experiment Manager



