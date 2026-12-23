
.. _H5Browser_module:

Data Browsing: the H5Browser module
===================================

Introduction
++++++++++++

.. include:: ../../../packages/pymodaq_gui/src/pymodaq_gui/h5modules/browsing.help.md
   :parser: myst_parser.sphinx_
   :start-line: 2
   :end-before: <!-- end of intro -->

Exploring data
++++++++++++++

The h5 browser is an object that helps browsing of data and metadata. It asks you to select a h5 file
and then display a window such as :numref:`figure_h5browser`. Depending the element of the file you are
selecting in the h5 file tree, various metadata can be displayed, such as *scan settings* or
*module settings* at the time of saving. When double clicking on data type entries in the tree, the
data viewer (type :ref:`NDviewer` that can display data dimensionality up to 4) will display the selected data
node
.

   .. _figure_h5browser:

.. figure:: /image/Utils/h5browser.PNG
   :alt: h5 browser

   h5 browser to explore saved data

.. :download:`png <h5browser.png>`


Logger and notes of the experimenter
++++++++++++++++++++++++++++++++++++

The ``Logger`` array of a file holds the notes of the experimenter (see :ref:`experiment_notes`) and the ordinary
log lines. The action ``Tools > Journal/Notes`` (``Ctrl+J``, as in the other apps, but read only here) shows them in a dock, closed
by default, in the same format as the journal of the *Journal/Notes* window: a note with its time, tag, author and the savings that were running, then the ordinary log
lines with their time. Double clicking the ``Logger`` node opens the dock too, instead of listing the raw JSON lines.
The dock follows the open file and is only read, the browser never writes in it.


Some options are available when right clicking on a node, see :numref:`figure_h5browser_options`.



   .. _figure_h5browser_options:

.. figure:: /image/Utils/h5browser_right_click.PNG
   :alt: h5 browser

   h5 browser options

* Export as: allow exporting of the data in the selected node to another known file format
* Add Comment: add a comment into the metadata of the node
* Plot Node: plot data (equivalent as double clicking)
* Plot Nodes: plot data hanging from the same channel
* Plot Node with Bkg: plot data with subtracted background (if present)
* Plot Nodes with Bkg: plot data hanging from the same channel with subtracted background (if present)

Associating H5Browser with .h5 files
+++++++++++++++++++++++++++++++++++++

By default, the H5Browser always asks the user to select a file. One can instead open a specified .h5 file directly,
using the --input optional command line argument as follows:

``h5browser --input my_h5_file.h5``.

One can also associate H5Browser to all .h5 file so that it directly opens a file when double clicking on it. Here is
how to do it on Windows. Let us assume that you have a conda environment named *my_env*, in which PyMoDAQ is installed.

In Windows, the path to your conda executable will be something like:

``C:\Miniconda3\condabin\conda.bat``


Now that you have written down this path, open your favorite text editing tool (e.g. notepad) and create a file
called *H5Opener.bat* (for instance) with the following contents:

  .. code-block:: bat

    @ECHO OFF
    call C:\Miniconda3\condabin\conda.bat activate my_env
    h5browser --input %1

.. note::
   The precise path of your environment may be different from the one we wrote just above. Check
   your conda installation to verify this: `conda info` and `conda env list`

After creating the file, simply right click on any .h5 file, choose **Open with**, *Try an app on this PC*, you should see a list of programs, at the bottom
you have to tick *Always use this app to open .h5 files* and then click *Look for another app on this PC*. You can browse to the location
of *H5Opener.bat* and you are done. Double clicking any .h5 file will now open the H5Browser directly loading the selected file.


Representation modes, summary and snippets
------------------------------------------

Besides the HDF5 hierarchy, the tree can be shown *By module* (the detector, viewer or actuator that produced the
data, then the data name) and, when some data of the file carry an ontology annotation, *By concept* and *By quantity
and unit* (these two modes, and the ontology selector, are left out when nothing is annotated). In *By module* the
modules that saved only their settings, such as the actuators, are listed too, and selecting a module or one of its
data shows the settings of the module as a parameter tree.

The labels of the tree are cut to 24 characters; the tooltip of a node gives the full label, the h5 path and a summary
of the data (shape, axes and units, read from the attributes without loading it). The same summary is shown in a panel
under the tree for the selected data. An axis that was not saved in the file (a scan does not always save the signal
axes) is listed by its index (``axis 1``).

The filter box above the tree (the same search box as in the settings trees, with the same rule) shows only the nodes
whose name or summary contains the text, whatever the case, for instance ``spread``, ``Data2D`` or a module name. The
parents of a matching node stay visible and are expanded, and all the content of a matching group is shown. The filter is
kept when the representation mode changes, and an empty box shows everything again.

A right click on a data gives *Copy Python snippet*, the code to load it in a script or a notebook. The search starts
from the group holding the selected data (``where``), so the right one is loaded even if other data of the file have
the same name and origin:

.. code-block:: python

    from pymodaq_data.h5modules.data_saving import DataLoader

    with DataLoader('scan_000.h5') as loader:
        dwa = loader.load_dwa_from_name_origin('spectro', 'Spectrometer', where='/RawData/scan_000/Data0D')

The same trees are available from a script:

>>> from pymodaq_data.h5modules.representations import build_tree
>>> tree = build_tree('scan_000.h5', 'module')
>>> print(tree.to_text(summaries=True))
By module
  Camera
    cam  2 channels
      a  Data2D (axis 0: 4, axis 1: 4)  -> /RawData/Run/Data2D/CH00/Data00
      b  Data2D (axis 0: 4, axis 1: 4)  -> /RawData/Run/Data2D/CH00/Data01
  Spectrometer
    spectro  DataND (pos: 5 | wl: 10) [V]  -> /RawData/Run/DataND/CH00/Data00
>>> dwa = tree.find('Spectrometer').find('spectro').load()

Each mode is a class registered in ``RepresentationModeFactory``. A new one, for instance in a plugin, only has to
build the tree from the data nodes found in the file:

.. code-block:: python

    from pymodaq_data.h5modules.representations import RepItem, RepresentationMode, RepresentationModeFactory

    @RepresentationModeFactory.register('flat', 'All data')
    class FlatMode(RepresentationMode):
        def build(self, infos, semantics):
            return RepItem('All', children=[RepItem(i.label, i.path) for i in infos if i.kind == 'data'])

Set ``needs_annotations = True`` on a mode that only makes sense for annotated data, to hide it otherwise.
