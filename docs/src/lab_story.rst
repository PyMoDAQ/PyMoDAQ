.. _lab_story:

Lab stories
===========

Examples of use with real instruments, from the lab: how each one was brought into PyMoDAQ.

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`pulse;1.5em;sd-text-primary` Read voltages on Ubuntu with Arduino
      :link: lab_story_folder/arduino_ubuntu
      :link-type: doc
      :class-card: sd-p-2

      Read an analog input of an Arduino board with PyMoDAQ on Ubuntu, one of the cheapest real setups.

   .. grid-item-card:: :octicon:`device-camera;1.5em;sd-text-primary` Read a Basler camera
      :link: lab_story_folder/basler
      :link-type: doc
      :class-card: sd-p-2

      Interface a Basler camera, commonly used to image a laser beam, with PyMoDAQ.

   .. grid-item-card:: :octicon:`move-to-end;1.5em;sd-text-primary` Move a SmarAct translation stage
      :link: lab_story_folder/smaract
      :link-type: doc
      :class-card: sd-p-2

      Interface a SmarAct linear positioner, with nanometer precision, with PyMoDAQ.


.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Lab stories

   lab_story_folder/arduino_ubuntu
   lab_story_folder/basler
   lab_story_folder/smaract
