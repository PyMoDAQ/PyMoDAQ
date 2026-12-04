.. _tutorials:

Tutorials
=========

Learn PyMoDAQ by doing: each tutorial follows a concrete example from start to end. To know how a part of
PyMoDAQ works, see the :ref:`user_guide` and the :doc:`developer`.

Write your own plugin
---------------------

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`rocket;1.5em;sd-text-primary` Your first plugin in 10 minutes
      :link: tutorials/first_plugin
      :link-type: doc
      :class-card: sd-p-2

      One actuator and one detector for a made-up instrument, tested without hardware.

   .. grid-item-card:: :octicon:`cpu;1.5em;sd-text-primary` Story of an instrument plugin development
      :link: tutorials/plugin_development
      :link-type: doc
      :class-card: sd-p-2

      Step by step, from scratch, the plugin of a real piezo controller.

   .. grid-item-card:: :octicon:`upload;1.5em;sd-text-primary` Write and release a new plugin
      :link: tutorials/new_plugin
      :link-type: doc
      :class-card: sd-p-2

      Create a plugin package from the template and publish it on PyPI.

   .. grid-item-card:: :octicon:`pencil;1.5em;sd-text-primary` Writing a PyMoDAQ custom extension
      :link: tutorials/custom_extension_development/custom_extension
      :link-type: doc
      :class-card: sd-p-2

      Turn a simulated spectro-photometer into an absorption spectrometer.


Analyse your data
-----------------

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`book;1.5em;sd-text-primary` Jupyter Lab
      :link: tutorials/jupyter_lab
      :link-type: doc
      :class-card: sd-p-2

      Install Jupyter Lab to practise with PyMoDAQ's notebook tutorials.

   .. grid-item-card:: :octicon:`beaker;1.5em;sd-text-primary` Data manipulation and analysis
      :link: tutorials/data_analysis_tutorial
      :link-type: doc
      :class-card: sd-p-2

      Get data back from a PyMoDAQ h5 file, analyse it and plot it in a notebook.


Connect other programs
----------------------

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`link-external;1.5em;sd-text-primary` Connect a program written outside PyMoDAQ
      :link: tutorials/pluginless_leco_communication
      :link-type: doc
      :class-card: sd-p-2

      Bring a device driven by another program, in any language, into PyMoDAQ without a plugin.


Contribute
----------

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`git-branch;1.5em;sd-text-primary` Git/GitHub
      :link: tutorials/git_github
      :link-type: doc
      :class-card: sd-p-2

      Create a GitHub account and learn the git basics needed to contribute.

   .. grid-item-card:: :octicon:`git-pull-request;1.5em;sd-text-primary` Modify PyMoDAQ's code
      :link: tutorials/contribute_to_pymodaq_code
      :link-type: doc
      :class-card: sd-p-2

      Propose a change to PyMoDAQ's code, from fork to pull request.

   .. grid-item-card:: :octicon:`file;1.5em;sd-text-primary` Contribute to PyMoDAQ's documentation
      :link: tutorials/write_documentation
      :link-type: doc
      :class-card: sd-p-2

      Docstrings, this website, and how to build and improve them.


Lab stories
-----------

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
   :caption: Write your own plugin

   tutorials/first_plugin
   tutorials/plugin_development
   tutorials/new_plugin
   tutorials/custom_extension_development/custom_extension

.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Analyse your data

   tutorials/jupyter_lab
   tutorials/data_analysis_tutorial

.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Connect other programs

   tutorials/pluginless_leco_communication

.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Contribute

   tutorials/git_github
   tutorials/contribute_to_pymodaq_code
   tutorials/write_documentation

.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Lab stories

   lab_story_folder/arduino_ubuntu
   lab_story_folder/basler
   lab_story_folder/smaract
