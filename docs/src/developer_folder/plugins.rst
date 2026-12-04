.. _plugins:

Plugins
=======

A :term:`plugin` is a python package whose name is of the type: *pymodaq_plugins_apluginname* containing functionalities
to be added to PyMoDAQ

.. note::
    A plugin may contain added functionalities such as:

    * **Classes to add a given instrument**: allows a given instrument to be added programmatically
      in a :ref:`control_modules` graphical interface
    * **Instrument drivers** located in a `hardware` folder: contains scripts/classes to ease communication
      with the instrument. Could be third party packages such as Pymeasure
    * **PID models** located in a `models` folder: scripts and classes defining the behaviour of a given PID loop
      including several actuators or detectors,
      see :ref:`pid_model`
    * **Extensions** located in an `extensions` folder: scripts and classes to build extensions on top of
      the :ref:`Dashboard_module`, deriving from ``CustomExt`` (see :ref:`custom_app`)

    Entry points python mechanism is used to tell PyMoDAQ about installed Instrument, PID models or extensions plugins

The best way to start creating a PyMoDAQ plugin is to use the template one on `github`__ and read
:ref:`this tutorial <new_plugin>`.
To write the communication with your instrument (serial line, VISA, DLL, .NET assembly...), start from the matching
recipe of the :ref:`plugin cookbook <plugin_cookbook>`.


__ https://github.com/PyMoDAQ/pymodaq_plugins_template

Each new functionality type can be activated within a plugin from the *pyproject.toml* file (see below) within the
features section.

.. figure:: /image/plugin_development/pyproject_toml.png
   :alt: pyproject.toml

   Content of a *pyproject.toml* file



.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`cpu;1.5em;sd-text-primary` Instrument plugins
      :link: /developer_folder/instrument_plugins
      :link-type: doc
      :class-card: sd-p-2

      The classes an actuator or detector plugin derives from, and the methods it must implement.

   .. grid-item-card:: :octicon:`workflow;1.5em;sd-text-primary` How an instrument plugin works with the Dashboard
      :link: /developer_folder/plugin_workflow
      :link-type: doc
      :class-card: sd-p-2

      The objects that talk to an instrument plugin, and which thread each one lives in.

   .. grid-item-card:: :octicon:`book;1.5em;sd-text-primary` Plugin cookbook
      :link: /developer_folder/plugin_cookbook
      :link-type: doc
      :class-card: sd-p-2

      Recipes for the communication with your instrument: text protocol, serial line, VISA, DLL, .NET...

   .. grid-item-card:: :octicon:`plug;1.5em;sd-text-primary` Extension plugins
      :link: /developer_folder/extension_plugins
      :link-type: doc
      :class-card: sd-p-2

      Add a Dashboard extension, or a manager, from your own plugin package.

   .. grid-item-card:: :octicon:`history;1.5em;sd-text-primary` Legacy to current
      :link: /developer_folder/legacy_to_current
      :link-type: doc
      :class-card: sd-p-2

      What is deprecated in PyMoDAQ, and what to use instead.


.. toctree::
   :hidden:
   :maxdepth: 2

   /developer_folder/instrument_plugins
   /developer_folder/plugin_workflow
   /developer_folder/plugin_cookbook
   /developer_folder/extension_plugins
   /developer_folder/legacy_to_current

