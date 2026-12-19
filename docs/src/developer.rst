Developer Guide
===============

How PyMoDAQ is built, and how to extend it. To learn by example (your first plugin in 10 minutes, a custom
extension, your first pull request), see the :ref:`tutorials`.

Write plugins and extensions
----------------------------

Add instruments and functionalities to PyMoDAQ from your own package.

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`plug;1.5em;sd-text-primary` Plugins
      :link: /developer_folder/plugins
      :link-type: doc
      :class-card: sd-p-2

      What a plugin package is, what it can contain, and how PyMoDAQ discovers it.

   .. grid-item-card:: :octicon:`workflow;1.5em;sd-text-primary` How a Dashboard extension works
      :link: /developer_folder/extension_workflow
      :link-type: doc
      :class-card: sd-p-2

      Follow a Dashboard extension from its start to its end, with the objects involved.

   .. grid-item-card:: :octicon:`list-ordered;1.5em;sd-text-primary` Extending the Sequencer
      :link: /developer_folder/sequencer_development
      :link-type: doc
      :class-card: sd-p-2

      How the Sequencer works under the hood, and how to write your own elements.

   .. grid-item-card:: :octicon:`broadcast;1.5em;sd-text-primary` Making a PyMoDAQ component available through LECO
      :link: /developer_folder/make_component_leco_available
      :link-type: doc
      :class-card: sd-p-2

      Expose a PyMoDAQ component on the LECO network and drive it from a script.


Build your own application
--------------------------

The Qt and Python building blocks PyMoDAQ is made of, to reuse in an extension or in a standalone application.

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`apps;1.5em;sd-text-primary` CustomApp and CustomExt
      :link: /developer_folder/custom_app
      :link-type: doc
      :class-card: sd-p-2

      The base classes of every PyMoDAQ application and Dashboard extension.

   .. grid-item-card:: :octicon:`browser;1.5em;sd-text-primary` Shared UI
      :link: /developer_folder/shared_ui
      :link-type: doc
      :class-card: sd-p-2

      Wrap your application with PyMoDAQ's common menus and actions: preferences, log, documentation.

   .. grid-item-card:: :octicon:`zap;1.5em;sd-text-primary` Action Manager
      :link: action_manager_dev
      :link-type: ref
      :class-card: sd-p-2

      Create and organise the QActions of your toolbars and menus, with icons, tooltips and shortcuts.

   .. grid-item-card:: :octicon:`sliders;1.5em;sd-text-primary` Parameter Manager
      :link: parameter_manager_dev
      :link-type: ref
      :class-card: sd-p-2

      Declare the settings of your application as a parameter tree, and react to their changes.

   .. grid-item-card:: :octicon:`stack;1.5em;sd-text-primary` Modules Manager
      :link: modules_manager
      :link-type: ref
      :class-card: sd-p-2

      List, select, move and grab the actuators and detectors of the Dashboard from an extension.

   .. grid-item-card:: :octicon:`sync;1.5em;sd-text-primary` Widget synchronization
      :link: /developer_folder/widget_sync
      :link-type: doc
      :class-card: sd-p-2

      Keep properties in sync across several Qt widgets, without wiring signals by hand.


Contributing to PyMoDAQ core
----------------------------

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`heart;1.5em;sd-text-primary` Contributing
      :link: /developer_folder/contributing
      :link-type: doc
      :class-card: sd-p-2

      The ways to help, and how the project is organised.

   .. grid-item-card:: :octicon:`tag;1.5em;sd-text-primary` Ontology manager
      :link: /developer_folder/ontology_manager
      :link-type: doc
      :class-card: sd-p-2

      A map of the package that gives each instrument channel a meaning in the saved data.


.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Write plugins and extensions

   /developer_folder/plugins
   /developer_folder/extension_workflow
   /developer_folder/sequencer_development
   /developer_folder/custom_app
   /developer_folder/saving_events
   /developer_folder/make_component_leco_available

.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Build your own application

   /developer_folder/custom_app
   /developer_folder/shared_ui
   /developer_folder/managers
   /developer_folder/widget_sync

.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Contributing to PyMoDAQ core

   /developer_folder/contributing
   /developer_folder/ontology_manager
