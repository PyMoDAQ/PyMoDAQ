.. _user_guide:

User Guide
==========

How to install, use and configure PyMoDAQ. For worked examples, see the :ref:`tutorials`.

Overview
--------

PyMoDAQ is an advanced user interface to control and synchronize detectors and actuators. Each of them has its own
interface, called a *control module*: :ref:`DAQ Viewer <DAQ_Viewer_module>` for a detector and
:ref:`DAQ Move <DAQ_Move_module>` for an actuator.

Detectors and actuators can be gathered in a :ref:`Dashboard <Dashboard_module>`, which implements a particular
experimental setup. The Dashboard lets you configure all its detectors and actuators and save their configuration in an
:term:`experiment` file that will, at startup, load and initialize all the modules.

Once the Dashboard is configured, the :ref:`Dashboard extensions <extensions>` perform advanced and automated tasks on
the detectors and actuators. To introduce a few of them:

* the :ref:`DAQ Scan <DAQ_Scan_module>` is the most common one. It lets you scan one or several actuators while
  acquiring and saving data from the detectors. A very large class of experiments can be performed with this extension;
* the :ref:`DAQ Logger <DAQ_Logger_module>` lets you log all the parameters of an experiment;
* the :ref:`PID extension <PID_module>` lets you lock a parameter of the experiment with a feedback loop on the
  actuators.

.. _overview_submodules:

.. figure:: /image/pymodaq_diagram.png
   :alt: The Dashboard, its control modules and its extensions

   PyMoDAQ's Dashboard and its extensions: DAQ Scan for automated acquisitions, DAQ Logger for data logging and many
   others.

Get set up
----------

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`question;1.5em;sd-text-primary` Common questions
      :link: user_folder/common_questions
      :link-type: doc
      :class-card: sd-p-2

      Short answers to the questions people ask when looking for a Python tool to control instruments.

   .. grid-item-card:: :octicon:`package;1.5em;sd-text-primary` Set up a Python environment
      :link: user_folder/python_environment
      :link-type: doc
      :class-card: sd-p-2

      Set up a dedicated Python environment for PyMoDAQ on Windows, Linux or macOS.

   .. grid-item-card:: :octicon:`alert;1.5em;sd-text-primary` Installation tips and known issues
      :link: user_folder/installation_tips
      :link-type: doc
      :class-card: sd-p-2

      Known installation issues and how to solve them, per operating system.

Run an experiment
-----------------

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`home;1.5em;sd-text-primary` Launcher
      :link: user_folder/launcher
      :link-type: doc
      :class-card: sd-p-2

      The home page of PyMoDAQ: start the Dashboard, a module or an extension, or reopen a recent experiment.

   .. grid-item-card:: :octicon:`apps;1.5em;sd-text-primary` Dashboard and control modules
      :link: user_folder/dashboard_control_modules
      :link-type: doc
      :class-card: sd-p-2

      Gather your actuators and detectors in one window and control them.

   .. grid-item-card:: :octicon:`graph;1.5em;sd-text-primary` Data viewers
      :link: user_folder/viewers_usage
      :link-type: doc
      :class-card: sd-p-2

      Display, explore and analyse 0D, 1D, 2D and ND data, live or from files.

   .. grid-item-card:: :octicon:`plug;1.5em;sd-text-primary` Dashboard extensions
      :link: user_folder/extensions
      :link-type: doc
      :class-card: sd-p-2

      Scans, sequences, logging, feedback loops, optimisation and more, built on the Dashboard.

   .. grid-item-card:: :octicon:`gear;1.5em;sd-text-primary` Configuration
      :link: user_folder/configuration
      :link-type: doc
      :class-card: sd-p-2

      Preferences and saved configurations: where they live and how to edit them.

   .. grid-item-card:: :octicon:`stack;1.5em;sd-text-primary` Dashboard managers
      :link: user_folder/dashboard_manager
      :link-type: doc
      :class-card: sd-p-2

      Create, copy, reload and run experiments, states, scans, sequences and other saved entries.

Work with your data
-------------------

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`database;1.5em;sd-text-primary` Data management
      :link: data_management
      :link-type: doc
      :class-card: sd-p-2

      PyMoDAQ's data objects, how they are saved, browsed and plotted.

Automate and connect
--------------------

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`code;1.5em;sd-text-primary` Scripting PyMoDAQ
      :link: user_folder/scripting
      :link-type: doc
      :class-card: sd-p-2

      Move actuators, acquire data and run experiments from a plain Python script.

   .. grid-item-card:: :octicon:`broadcast;1.5em;sd-text-primary` LECO communication
      :link: user_folder/leco
      :link-type: doc
      :class-card: sd-p-2

      Control instruments remotely, across processes and computers, with the LECO protocol.

Instruments and environment
---------------------------

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`download;1.5em;sd-text-primary` Plugin Manager
      :link: user_folder/plugin_manager
      :link-type: doc
      :class-card: sd-p-2

      Find, install and update the plugins that support your instruments.

   .. grid-item-card:: :octicon:`checklist;1.5em;sd-text-primary` Supported instruments
      :link: https://github.com/PyMoDAQ/pymodaq_plugin_manager/blob/main/README.md
      :link-type: url
      :class-card: sd-p-2

      The list of instruments that already have a PyMoDAQ plugin.

   .. grid-item-card:: :octicon:`history;1.5em;sd-text-primary` Environment backups
      :link: user_folder/backup_environments
      :link-type: doc
      :class-card: sd-p-2

      Automatic backups of your Python environment, to restore or move a working setup.

   .. grid-item-card:: :octicon:`tools;1.5em;sd-text-primary` Other modules
      :link: user_folder/other_modules
      :link-type: doc
      :class-card: sd-p-2

      H5Saver and the other utility modules shipped with PyMoDAQ.

.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Get set up

   user_folder/common_questions
   user_folder/python_environment
   user_folder/installation_tips

.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Run an experiment

   user_folder/launcher
   user_folder/dashboard_control_modules
   user_folder/viewers_usage
   user_folder/extensions
   user_folder/configuration
   user_folder/dashboard_manager

.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Work with your data

   data_management

.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Automate and connect

   user_folder/scripting
   user_folder/leco

.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Instruments and environment

   user_folder/plugin_manager
   Supported instruments <https://github.com/PyMoDAQ/pymodaq_plugin_manager/blob/main/README.md>
   user_folder/backup_environments
   user_folder/other_modules
