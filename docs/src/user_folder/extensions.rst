.. _extensions:

Dashboard extensions
====================

The Dashboard module can load extensions to perform dedicated tasks, such as automated data acquisition.

.. _extensions_closing:

Closing an extension
--------------------

An extension can be started from the Dashboard, from the command line (``dashboard -x EXPERIMENT -e EXTENSION``) or
from a script: in all cases the Dashboard knows it. Closing an extension closes only that extension and shows the Dashboard
again, unless the extension refuses to quit (for instance because an acquisition is running). Closing the Dashboard closes
all its extensions, and stays open if one of them refuses.

To close everything at once when an extension is closed, set ``extension_close_all = true`` in the ``[extensions]``
section of the *pymodaq* configuration file (see :ref:`configfile`). The default is ``false``. Closing an extension then
closes the Dashboard and all the other extensions, with the same refusal rule: nothing is closed if one extension
cannot quit.

.. code-block:: toml

    [extensions]
    extension_close_all = false  # if true, closing an extension will close the DashBoard and all the other extensions

Available extensions
--------------------

.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`table;1.5em;sd-text-primary` DAQ Scan
      :link: /extensions_folder/daq_scan/daq_scan
      :link-type: doc
      :class-card: sd-p-2

      Scan one or several actuators over a regular grid, or a list or random set of positions, while acquiring and saving data from the detectors.

   .. grid-item-card:: :octicon:`graph;1.5em;sd-text-primary` Sequencer
      :link: /extensions_folder/sequencer
      :link-type: doc
      :class-card: sd-p-2

      Run an experiment as a procedure: move, wait, grab, test a value and branch or repeat, with sequences saved in editable files.

   .. grid-item-card:: :octicon:`clock;1.5em;sd-text-primary` DAQ Logger
      :link: /extensions_folder/daq_logger
      :link-type: doc
      :class-card: sd-p-2

      Log, as a function of time, the data of selected detectors and the values of selected actuators in an HDF5 file.

   .. grid-item-card:: :octicon:`sliders;1.5em;sd-text-primary` PID module
      :link: /extensions_folder/pid_module
      :link-type: doc
      :class-card: sd-p-2

      Keep a parameter of your experiment at a setpoint with a feedback loop on the actuators.

   .. grid-item-card:: :octicon:`pulse;1.5em;sd-text-primary` Ramping
      :link: /extensions_folder/ramping
      :link-type: doc
      :class-card: sd-p-2

      Fast, live acquisition while an actuator ramps continuously, instead of stopping at each position.

   .. grid-item-card:: :octicon:`search;1.5em;sd-text-primary` Adaptive scanning
      :link: /extensions_folder/adaptive
      :link-type: doc
      :class-card: sd-p-2

      Sample a parameter space adaptively, concentrating the measurements where they bring the most information.

   .. grid-item-card:: :octicon:`light-bulb;1.5em;sd-text-primary` Bayesian optimisation
      :link: /extensions_folder/bayesian
      :link-type: doc
      :class-card: sd-p-2

      Optimise a figure of merit with Bayesian optimisation and Gaussian-process regression.

   .. grid-item-card:: :octicon:`git-merge;1.5em;sd-text-primary` Data Mixer
      :link: /extensions_folder/data_mixer
      :link-type: doc
      :class-card: sd-p-2

      Mix and process unrelated data to produce a brand new source of data.

   .. grid-item-card:: :octicon:`terminal;1.5em;sd-text-primary` Console
      :link: /extensions_folder/console
      :link-type: doc
      :class-card: sd-p-2

      An IPython console inside PyMoDAQ to drive the Dashboard and its modules with Python commands.

.. toctree::
   :hidden:
   :maxdepth: 2

   /extensions_folder/daq_scan/daq_scan
   /extensions_folder/sequencer
   /extensions_folder/daq_logger
   /extensions_folder/pid_module
   /extensions_folder/ramping
   /extensions_folder/adaptive
   /extensions_folder/bayesian
   /extensions_folder/data_mixer
   /extensions_folder/console
