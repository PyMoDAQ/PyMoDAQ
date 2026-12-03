.. _control_modules:

Control modules
===============

DAQ_Move and DAQ_Viewer can be used as stand alone user
interface to manually control hardware. DAQ_Viewer can be used like this to monitor and/or log data from a specific
detector. However, the main use is through the Dashboard module and its extensions (such as the :ref:`DAQ_Scan_module`
that will be used to perform automatic data acquisition)


.. grid:: 1 1 2 2
   :gutter: 3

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
   :maxdepth: 4

   DAQ_Move
   DAQ_Viewer
