Dashboard and control modules
=============================

The Dashboard gathers the instruments of your experiment; each instrument is driven by a *control module*,
DAQ_Move for an actuator, DAQ_Viewer for a detector.

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`apps;1.5em;sd-text-primary` Dashboard
      :link: /modules/DashBoard
      :link-type: doc
      :class-card: sd-p-2

      Gather actuators and detectors in one window, save them as an experiment, and start the extensions.

   .. grid-item-card:: :octicon:`arrow-switch;1.5em;sd-text-primary` DAQ Move
      :link: /modules/DAQ_Move
      :link-type: doc
      :class-card: sd-p-2

      Control any actuator: a motor, a voltage, a wavelength... any parameter you vary during an experiment.

   .. grid-item-card:: :octicon:`eye;1.5em;sd-text-primary` DAQ Viewer
      :link: /modules/DAQ_Viewer
      :link-type: doc
      :class-card: sd-p-2

      Interface any detector: its settings, and the display and saving of its data.


.. toctree::
   :hidden:
   :maxdepth: 5

   /modules/DashBoard
   /modules/Control_Modules
