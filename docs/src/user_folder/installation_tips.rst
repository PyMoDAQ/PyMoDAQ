.. _installation_tips:

Installation tips and known issues
==================================


.. _linux_installation_section:


Linux installation
------------------
For Linux installation, only Ubuntu operating system are currently being tested. In particular, one needs to make sure
that the QT environment can be used. Running the following command should be sufficient to start with:

``sudo apt install libxkbcommon-x11-0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-xinerama0 libxcb-xfixes0 x11-utils  libgl1 libegl1``

It is also necessary to give some reading and writing permission access to some specific folders. In particular,
PyMoDAQ creates two folders that are used to store configurations files, one assigned to the system in /etc/.pymodaq/
and one assigned to the user ~/.pymodaq/. We need to give reading/writing permission access to the system folder.
One should then run before/after installing pymodaq:

* ``sudo mkdir /etc/.pymodaq/``
* ``sudo chmod uo+rw /etc/.pymodaq``

As a side note, these files are shared between the PyMoDAQ versions installed in different environments. When
you set up an environment with a different major version of PyMoDAQ (going from 4 to 5 for example), it is
suggested to start from an empty folder.

.. warning::

   This folder also holds your saved experiments, states, scans and sequences (see :ref:`section_configuration`).
   Back it up before emptying or deleting it.


.. _qtbackend:

Qt backend
-----------

PyMoDAQ source code uses a python package called `qtpy`__ that add an abstraction layer between PyMoDAQ's code
and the actual Qt python implementation: either PyQt6 or PySide6, which are the two backends PyMoDAQ is tested
against (PyQt5 is no longer supported). PyMoDAQ loads the first backend of the ``backend`` list of the ``[qtbackend]``
section of its configuration that is installed in your environment: PyQt6 by default, then PySide6 (see the
:ref:`configfile` to change this default behaviour).

This means you have to install one of these backends on your environment, with PyMoDAQ, using either:

* ``pip install "pymodaq[pyside6]"``
* ``pip install "pymodaq[pyqt6]"``

The extras (between brackets) install a version of the binding that PyMoDAQ supports: some releases are excluded
because they break PyMoDAQ.


__ https://pypi.org/project/QtPy/


.. _load_installed_tips:

Loading modules
---------------

During its installation, a few scripts have been installed within your environment directory, this means you can start
PyMoDAQ's main functionalities directly writing in your console either:

*  ``pymodaq`` => to start the PyMoDAQ Launcher, see :ref:`launcher_section` (as of version 5.2.x, should be preferred)
*  ``dashboard``
*  ``daq_viewer``
*  ``daq_move``

*  ``daq_scan``
*  ``daq_logger``
*  ``h5browser``
*  ``plugin_manager``

This is allowed thanks to the following lines of code of the pyproject.toml file:

.. figure:: /image/write_documentation/projects_scripts.png
    :width: 600

    Caption of the pyproject.toml file. The red box contains the part that makes possible
    the execution of a given Python file by using your console.

The Fig. 2.1 shows the script which allows you to launch PyMoDAQ's main modules.
In orange we have the file name and in green between ``""`` the path of the file followed by ``:main``.
In fact, ``[Project.scripts]`` can execute any function (replace ``main`` by the name of the other function) but ``main``
is the function that launches the module.

Most PyMoDAQ's modules are Python files with an entry point so each of them can be launched directly with your console.
For PyMoDAQ's main modules, you can also run them by entering the following commands:

*  ``python -m pymodaq.launcher.launcher``
*  ``python -m pymodaq.dashboard``
*  ``python -m pymodaq.extensions.scan.daq_scan``
*  ``python -m pymodaq.extensions.daq_logger.daq_logger``
*  ``python -m pymodaq.control_modules.daq_viewer``
*  ``python -m pymodaq.control_modules.daq_move``
*  ``python -m pymodaq_gui.h5modules.h5browser``
*  ``python -m pymodaq_plugin_manager.manager``

The *-m* option tells Python to look within its *site-packages* folder (where you've just
installed pymodaq) and necessarily starts the main function. This can be useful if you create your own extension
(see :ref:`Extension Plugins <extension_plugins>`) for example.


.. _shortcut_section:

Creating shortcuts on **Windows**
---------------------------------

Python packages can easily be started from the command line (see :ref:`load_installed_tips`). However, Windows users
will probably prefer using shortcuts on the desktop. Here is how to do it (Thanks to Christophe Halgand for the
procedure):

* First create a shortcut (see :numref:`shortcut_create`) on your desktop (pointing to any file or program, it doesn't
  matter)
* Right click on it and open its properties (see :numref:`shortcut_prop`)
* On the *Start in* field ("Démarrer dans" in french and in the figure), enter the path to the condabin folder of your
  miniconda or
  anaconda distribution, for instance: ``C:\Miniconda3\condabin``
* On the *Target* field, ("Cible" in french and in the figure), enter this string:
  ``C:\Windows\System32\cmd.exe /k conda activate my_env & python -m pymodaq.dashboard``. This means that
  your shortcut will open the windows's command line, then execute your environment activation (*conda activate my_env*
  bit),
  then finally execute and start **Python**, opening the correct pymodaq file (here *dashboard.py*,
  starting the Dashboard module, *python -m pymodaq.dashboard* bit)
* You're done!
* Do it again for each PyMoDAQ's module you want (to get the correct python file and it's path, see :ref:`load_installed_tips`).

.. _shortcut_create:

.. figure:: /image/installation/shortcut_creation.png
   :alt: shortcut

   Create a shortcut on your desktop

.. _shortcut_prop:

.. figure:: /image/installation/shortcut_prop.PNG
   :alt: shortcut properties

   Shortcut properties
