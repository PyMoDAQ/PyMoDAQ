.. _saving_loading_data:

Saving and loading data
+++++++++++++++++++++++

Data saved using PyMoDAQ, either the *DAQ_Scan* or the *DAQ_Viewer* modules or others, use a binary format
known as *hdf5*. This format was originally developed to save big volume of data from large instruments.
Its structure is hierarchical (a bit as folder trees) and one can add metadata to all entries in the tree.
For instance, the data type, shape but also some more complex info such as all the settings related to a
module or an instrument plugin. This gives a unique file containing both data and metadata.

Python wrappers around the HDF5 library (hdf5 backends) are available, such as h5py or pytables.
The default backend is configurable (see the ``hdf5_backend`` entry in the configuration).
For an even easier use, PyMoDAQ also has a dedicated object
allowing a transparent use of any hdf5 backend: :ref:`H5BackendClassDescr`. It also has an object used
for saving data: :ref:`H5SaverClassDescr` and browsing data: :ref:`H5Browser_module`.
When using the h5py backend, SWMR (Single Writer Multiple Reader) mode can be enabled to allow
concurrent reading of a file while a scan is writing to it.

These low level objects let you interact with PyMoDAQ's data and hdf5 file but because displaying and loading
correctly data need a specific layout and metadata in the hdf5 file, higher level objects should be systematically
used to save and load data. They insure that any data loaded from the hdf5 file will have a correct type:
:ref:`datawithaxes` or :ref:`datatoexport` and that these data objects will be saved with the appropriate layout
and metadata to insure their reconstruction when loading. These objects are defined in the
``pymodaq_data.h5modules.data_saving`` module. Their specificity is described below but for a more detailed
description, see :ref:`data_saving_loading`.

All these high level saving objects have under the hood a ``H5Saver`` object dealing with the actual saving. User
interface related to saving in PyMoDAQ all use the ``H5Saver`` ParameterTree and settings associated with to control
what/where/how to save data, see :ref:`h5saver_module`.


.. _data_file_layout:

Folders and names of the data files
-----------------------------------

The files saved automatically (by the extensions, the continuous saving of the control modules, and the notes file of
the dashboard) go in one folder per experiment and per day, and their name repeats what they are, so that a file
copied elsewhere (a NAS, an electronic lab notebook) still says where it comes from:

.. code-block:: text

   <base path>/<experiment>/<yyyymmdd>/<experiment>_<module>_<yyyymmdd>_<nnn>.h5
   <base path>/<experiment>/<yyyymmdd>/<experiment>_notes_<yyyymmdd>.jsonl

* ``<experiment>``: the experiment loaded in the dashboard, ``noexperiment`` when none is loaded (a DAQ_Viewer used
  alone for instance)
* ``<module>``: what saves. For an extension, its name as shown in the list of the extensions of the dashboard (the
  ``EXTENSION_NAME`` of its module, or the name of an internal extension: ``scanner``, ``logger``, ``ramping``...). For
  the continuous saving of a control module, ``viewer-<plugin>`` or ``move-<plugin>``, where ``<plugin>`` is the suffix
  of the class of the plugin (``mock`` for ``DAQ_Move_Mock``): the title is not used, a module used alone has none
* ``<yyyymmdd>``: the day the file is created. A file already open keeps being used after midnight. The notes file
  uses the day the experiment was loaded, so that the notes of a night stay in one file
* ``<nnn>``: one more than the largest number already used by the files of the same experiment, module and day

When another experiment is loaded in the dashboard, the next data of an extension go to a new file, in the folder of
that experiment, even if the previous file is still open. Each line of the notes file also holds the name of the
experiment as typed (key ``experiment``).

The names are cleaned to be safe in a file name (:func:`~pymodaq_data.h5modules.file_naming.clean_name`): spaces
removed, lowercase, accents and characters forbidden by Windows removed, and the underscores replaced by hyphens,
because the underscore separates the fields of the name. The experiment ``MOKE bench_2`` and the extension
``Data Mixer`` give ``mokebench-2/20261217/mokebench-2_datamixer_20261217_000.h5``. The names as they were typed are
written in the attributes ``experiment`` and ``module`` of the root of the h5 file.

The folder and the name are set by two templates of the ``data_saving.h5file`` section of the ``pymodaq_data``
configuration, using the fields ``{experiment}``, ``{module}``, ``{date}``, ``{year}`` and ``{index}``:

.. code-block:: toml

   folder_template = "{experiment}/{date}"
   file_template = "{experiment}_{module}_{date}_{index}"
   no_experiment_name = "noexperiment"

The layout used before PyMoDAQ 5.4 is ``folder_template = "{year}/{date}"`` and
``file_template = "Dataset_{date}_{index}"``. The code is in :mod:`pymodaq_data.h5modules.file_naming`.

.. _copy_closed_files:

Copy of the closed files
------------------------

A h5 file can be copied automatically to another folder (a NAS already mounted on the computer for instance) once
it is closed. The copy is set in the ``Copy of the closed files`` group of the ``H5Saver`` settings, or by default in the
``data_saving.copy`` section of the ``pymodaq_data`` configuration:

* ``enabled``: copy the closed files or not
* ``destination_path``: the folder where the copies are written, as seen from this computer (``/mnt/nas/data`` or
  ``Z:\data``). PyMoDAQ does not mount any network share, the folder must be reachable by the operating system
* ``url_prefix``: not used to copy. It only builds the address of a copy, for other people and programs (an electronic
  lab notebook for instance), by being put before the path of the copy relative to the base path of the ``H5Saver``.
  Nothing is built when empty
* ``delay``: seconds to wait after the last close of a file before copying it

For example, with a ``destination_path`` of ``/mnt/nas/data`` and a ``url_prefix`` of ``smb://nas/data``, a file saved
as ``<base path>/moke/20261126/moke_scanner_20261126_000.h5`` is copied to
``/mnt/nas/data/moke/20261126/moke_scanner_20261126_000.h5`` and its address is
``smb://nas/data/moke/20261126/moke_scanner_20261126_000.h5``. Both point to the same place, ``destination_path`` as the computer sees it,
``url_prefix`` as everybody else does.

``url_prefix`` is a free text, PyMoDAQ does not check it. Write the address your colleagues use to reach the same folder.
If your NAS is known by a server alias, a volume and the path of your home folder in the volume, put them one after the
other, for example ``smb://nas-alias/volume/home/me/data`` (or ``\\nas-alias\volume\home\me\data`` on Windows). The
url of a copy is this text followed by the path of the file below the base path.

These settings are shared by all the ``H5Saver`` of the running application. The folder structure of the copy is the one
below the base path of the ``H5Saver`` (or, for a file out of any base path, its last folder and its name).

PyMoDAQ sometimes closes a file and opens it again to write more. The copy is therefore made ``delay`` seconds after
the last close only, and it is cancelled if the file is opened again before. The copies still planned when PyMoDAQ stops are
made at once. The copy runs in a thread of its own (except the ones made when PyMoDAQ stops) and never moves nor
deletes the local file. It goes through a temporary name and replaces the previous copy of the file, so the destination mirrors the last version and does not
keep the history. Two checks are made before the copy replaces the previous one: the sha256 of the copy, computed again
by reading it, must be the one of what was read, and the size and modification time of the file must not have changed
during the copy (otherwise the copy starts again, up to three times).

A copy that fails is logged and the file is kept in a small file of the configuration folder
(``pending_copies.json``): it is tried again the next time the copy is enabled.

Other code can react to the files written by PyMoDAQ with the registry of file events
(:class:`~pymodaq_data.h5modules.h5_file_events.H5FileEvents`): an action is called when a file is opened to write and when
it is really closed (not when the file is kept open by ``finalize_swmr(keep_open=True)``). Files opened only to read, and
the files of an HSDS server, do not trigger them, nor does a saver created without ``emit_file_events=True`` (the default),
so temporary files stay unknown. The savers of the experiment files (the extensions, through the class attribute
``CustomApp.emit_file_events``, and the viewers) ask for it. The copy is one of these actions, named ``copy``.


.. _saving_events:

Events of a saving
------------------

An extension that saves data (the scan, the logger, the sequencer, the ramping or the optimizers) makes one saving
for each scan, logging, ramp... in its own group of the h5 file. Other code can be told when a saving starts and when it ends with the registry of saving events
(:class:`~pymodaq_data.h5modules.saving_events.SavingEvents`), as the file events tell when a file is closed. The time at which the saving really started is also written in its group, as the
``saving_start`` attribute, and ``info.group_path`` is the path of that group: with ``info.h5_path`` it links the
start event and the end event of a saving::

    from pymodaq_data.h5modules.saving_events import SavingEvents

    def saving_started(info):
        print(info.extension, info.started_at, info.payload)

    def saving_ended(info):
        print(info.ended_at, info.h5_path, info.snapshot_path)

    SavingEvents.register('my_action', on_started=saving_started, on_ended=saving_ended)

Both functions receive a :class:`~pymodaq_data.h5modules.saving_events.SavingInfo`:

* the title of the extension, the h5 file in which the data of the saving are written and a free ``payload`` given by the extension
  (for the scan: the scan type, the detectors, the actuators and the average)
* the time of the start and of the end, in ISO 8601 with the offset to UTC, taken when each event happens
* at the end, the path of a PNG picture of the extension, or None

A saving starts when the extension creates a new group in the file, and ends when the extension has finished writing
that group. The h5 file itself may stay open (the restart of an optimizer goes on in the same file):
the closing of the file is told by the file events, see above. The picture is a file written by PyMoDAQ: it is announced to the file events as a closed file, so
the copy of the closed files copies it with the h5 file. A failing action is logged and never stops the saving.

The flow of the two kinds of events, who sends them and when, is explained in :ref:`saving_events_flow` of the developer's guide.

An extension chooses what is photographed by reimplementing ``snapshot_widget`` (the main window by default, the live
plots for the scan; None for no picture) and what it tells about its saving by reimplementing ``saving_payload``.


DataSaver/DataLoader
--------------------

Saving and loading data objects is a symmetrical action,  therefore PyMoDAQ defines objects to do both. These objects
all derive from a base class allowing the manipulation of the node (``DataManagement`` object), then the child class should define a *data type* and
will be responsible for saving and loading such data. Data type means here one of the three main type of
PyMoDAQ's data system: :ref:`data_axis`, :ref:`datawithaxes` or :ref:`datatoexport`. These child objects are respectively:
``AxisSaverLoader``, ``DataSaverLoader`` and ``DataToExportSaver``.

They all take as initial parameter a h5saver object (used to initialize a hdf5 file, see :ref:`H5SaverClassDescr`),
then define specific methods to save their data type. Examples:


AxisSaverLoader
###############

First I create a hdf5 file using the H5Saver (here H5SaverLowLevel because I'm not in a Qt event loop)

>>> import numpy as np
>>> from pathlib import Path
>>> from pymodaq_data.data import Axis
>>> from pymodaq_data.h5modules.saving import H5SaverLowLevel
>>> h5saver = H5SaverLowLevel()
>>> h5saver.init_file(Path('atemporaryfile.h5'))

Then I create the Axis object and its saver/loader

>>> from pymodaq_data.h5modules.data_saving import AxisSaverLoader
>>> axis = Axis('myaxis', units='seconds', data=np.array([3,7,11,15]), index=0)
>>> axis_saver = AxisSaverLoader(h5saver)

I save the Axis object in the /RawData node (always created using H5Saver)

>>> axis_saver.add_axis('/RawData', axis)
/RawData/Axis00 (CARRAY) 'myaxis'
                shape := (4,)
                dtype := float64

I can check the content of the file:

>>> for node in h5saver.walk_nodes('/'):
...     print(node)
/ (GROUP) 'PyMoDAQ file'
/RawData (GROUP) 'Data from PyMoDAQ modules'
/RawData/Axis00 (CARRAY) 'myaxis'
/RawData/Logger (VLARRAY) ''

And load back from it, an Axis object identical to the initial one (but not the same one)

>>> loaded_axis = axis_saver.load_axis('/RawData/Axis00')
>>> loaded_axis
Axis: <label: myaxis> - <units: seconds> - <index: 0>
>>> loaded_axis == axis
True
>>> loaded_axis is axis
False

DataSaverLoader
###############

The ``DataSaverLoader`` object will behave similarly with DataWithAxes objects, introducing the methods:


*  add_data
*  load_data

with a slight asymmetry between the two if one want to load background subtracted data previously saved using the
specialized ``BkgSaver``. This guy is identical to the ``DataSaverLoader`` except it considers the DataWithAxes
to be saved as background data type.

Here I create my data and background object:

>>> from pymodaq_data.data import DataWithAxes, DataSource, DataDim, DataDistribution
>>> data = DataWithAxes('mydata', source=DataSource['raw'], dim=DataDim['Data2D'],
...                     distribution=DataDistribution['uniform'], data=[np.array([[1,2,3], [4,5,6]])],
...                     axes=[Axis('vaxis', index=0, data=np.array([-1, 1])),
...                           Axis('haxis', index=1, data=np.array([10, 11, 12]))])
>>> bkg = data.deepcopy()
>>> data
<DataWithAxes: mydata <u: > <len:1> (|2, 3)>
>>> bkg
<DataWithAxes: mydata <u: > <len:1> (|2, 3)>

I add a *detector* node in the h5file:

>>> h5saver.add_det_group('/RawData', 'Example')
/RawData/Detector000 (GROUP) 'Example'
  children := []

and save in this node the data:

>>> from pymodaq_data.h5modules.data_saving import DataSaverLoader
>>> datasaver = DataSaverLoader(h5saver)
>>> datasaver.add_data('/RawData/Detector000', data)

and check the file content:

>>> for node in h5saver.walk_nodes('/'):
...     print(node)
/ (GROUP) 'PyMoDAQ file'
/RawData (GROUP) 'Data from PyMoDAQ modules'
/RawData/Axis00 (CARRAY) 'myaxis'
/RawData/Detector000 (GROUP) 'Example'
/RawData/Logger (VLARRAY) ''
/RawData/Detector000/Axis00 (CARRAY) 'vaxis'
/RawData/Detector000/Axis01 (CARRAY) 'haxis'
/RawData/Detector000/Data00 (CARRAY) 'mydata'

It saved automatically the Axis objects associated with the data

>>> loaded_data = datasaver.load_data('/RawData/Detector000/Data00')
>>> loaded_data
<DataWithAxes: mydata <u: > <len:1> (|2, 3)>
>>> loaded_data == data
True
>>> loaded_data is data
False

Now about the background:

>>> from pymodaq_data.h5modules.data_saving import BkgSaver
>>> bkgsaver = BkgSaver(h5saver)
>>> bkgsaver.add_data('/RawData/Detector000', data, save_axes=False)

no need to save the axes as they are shared between data and its background

>>> for node in h5saver.walk_nodes('/RawData/Detector000'):
...     print(node)
/RawData/Detector000 (GROUP) 'Example'
/RawData/Detector000/Axis00 (CARRAY) 'vaxis'
/RawData/Detector000/Axis01 (CARRAY) 'haxis'
/RawData/Detector000/Bkg00 (CARRAY) 'mydata'
/RawData/Detector000/Data00 (CARRAY) 'mydata'

I now have a Bkg data type and can load data with or without bkg included:

>>> loaded_data_bkg = datasaver.load_data('/RawData/Detector000/Data00', with_bkg=True)
>>> loaded_data_bkg
<DataWithAxes: mydata <u: > <len:1> (|2, 3)>
>>> loaded_data_bkg == loaded_data
False
>>> loaded_data_bkg.data[0]
array([[0, 0, 0],
       [0, 0, 0]])
>>> loaded_data.data[0]
array([[1, 2, 3],
       [4, 5, 6]])


DataToExportSaver
#################

Finally the same apply for ``DataToExport`` containing multiple DataWithAxes. Its associated
``DataToExportSaver`` will save its data into different channel nodes themselves filtered by dimension.
The only difference here, is that it won't be able to load the data back to a dte


Let's say I create a ``DataToExport`` containing 0D, 1D and 2D DataWithAxes, each with two channels:

>>> from pymodaq_data.data import DataRaw, DataToExport
>>> data2D = DataRaw('mydata2D', data=[np.zeros((2, 3)), np.ones((2, 3))],
...                  axes=[Axis('myaxis0', index=0, data=np.array([0., 1.])),
...                        Axis('myaxis1', index=1, data=np.array([0., 1., 2.]))])
>>> data1D = DataRaw('mydata1D', data=[np.zeros(3), np.ones(3)],
...                  axes=[Axis('myaxis0', index=0, data=np.array([0., 1., 2.]))])
>>> data0D = DataRaw('mydata0D', data=[np.array([1.]), np.array([2.])])
>>> data0Dbis = DataRaw('mydata0Dbis', data=[np.array([3.]), np.array([4.])])
>>> dte = DataToExport(name='mybigdata', data=[data2D, data0D, data1D, data0Dbis])
>>> from pymodaq_data.h5modules.data_saving import DataToExportSaver
>>> dte_saver = DataToExportSaver(h5saver)


>>> h5saver.add_det_group('/RawData', 'Example dte')
/RawData/Detector001 (GROUP) 'Example dte'
  children := []

>>> dte_saver.add_data('/RawData/Detector001', dte)


>>> for node in h5saver.walk_nodes('/RawData/Detector001'):
...     print(node)
/RawData/Detector001 (GROUP) 'Example dte'
/RawData/Detector001/Data0D (GROUP) ''
/RawData/Detector001/Data1D (GROUP) ''
/RawData/Detector001/Data2D (GROUP) ''
/RawData/Detector001/Data0D/CH00 (GROUP) 'mydata0D'
/RawData/Detector001/Data0D/CH01 (GROUP) 'mydata0Dbis'
/RawData/Detector001/Data1D/CH00 (GROUP) 'mydata1D'
/RawData/Detector001/Data2D/CH00 (GROUP) 'mydata2D'
/RawData/Detector001/Data2D/CH00/Axis00 (CARRAY) 'myaxis0'
/RawData/Detector001/Data2D/CH00/Axis01 (CARRAY) 'myaxis1'
/RawData/Detector001/Data2D/CH00/Data00 (CARRAY) 'mydata2D'
/RawData/Detector001/Data2D/CH00/Data01 (CARRAY) 'mydata2D'
/RawData/Detector001/Data1D/CH00/Axis00 (CARRAY) 'myaxis0'
/RawData/Detector001/Data1D/CH00/Data00 (CARRAY) 'mydata1D'
/RawData/Detector001/Data1D/CH00/Data01 (CARRAY) 'mydata1D'
/RawData/Detector001/Data0D/CH00/Data00 (CARRAY) 'mydata0D'
/RawData/Detector001/Data0D/CH00/Data01 (CARRAY) 'mydata0D'
/RawData/Detector001/Data0D/CH01/Data00 (CARRAY) 'mydata0Dbis'
/RawData/Detector001/Data0D/CH01/Data01 (CARRAY) 'mydata0Dbis'

Here a bunch of nodes has been created to store all the data present in the dte object. Once done, close the file:

>>> h5saver.close_file()


DataLoader
##########

If one want to load several nodes at ones or include the navigation axes saved at the root of the nodes, one should
use the ``DataLoader`` that has methods to load one DataWithAxes (including possible navigation axes) or a bunch of it
into a ``DataToExport``:


* load_data -> ``DataWithAxes``
* load_all -> ``DataToExport``

Special DataSaver
#################

Some more dedicated objects are derived from the objects above. They let you add Extended arrays
(arrays that will be populated after creation, for instance for a scan) and Enlargeable arrays (whose final length
is not known at the moment of creation, for instance when logging or continuously saving)
see :ref:`specific_data_saver`.

.. _module_savers:

Module Savers
-------------

Data saved from the various PyMoDAQ's modules should follow a particular layout. For instance grouped in a `Detector`
node for data from the DAQ_Viewer modules or a ``Scan`` node for data from the ``DAQ_Scan`` module. This node also has metadata such as the settings of the DAQ_Viewer
at the time when the data have been saved. Special layouts and special saver objects are available for each module
able to save data: :ref:`DAQ_Viewer_module`, :ref:`DAQ_Move_module`, :ref:`DAQ_Scan_module` and :ref:`DAQ_Logger_module`.
See :ref:`module_savers_api` for the related objects.

All of these objects inherit from the ``ModuleSaver`` base class that implements common methods for all savers. Specific
saver, such as the ``DetectorSaver`` then defines a GroupType:

.. code-block::

    class GroupType(BaseEnum):
        detector = 0
        actuator = 1
        data = 2
        ch = 3
        scan = 4
        external_h5 = 5
        data_dim = 6
        data_logger = 7


This correspond to a particular type of group node in the h5 file. For what we are discussing the relevant group
types are *detector*, *actuator*, *scan* and *data_logger*. For the ``DetectorSaver`` the group type is therefore:
detector. Once instanced these objects can be attributed with a given
``H5Saver`` instance. for instance, when saving snapshots from the ``DAQ_Viewer``, this code is called:

.. code-block::

    path = 'a/custom/path/for/a/hdf5/file.h5'

    h5saver = H5Saver(save_type='detector')
    h5saver.init_file(update_h5=True, custom_naming=False, addhoc_file_path=path)

    self.module_and_data_saver = module_saving.DetectorSaver(self)
    self.module_and_data_saver.h5saver = h5saver

Then ``self.module_and_data_saver`` will automatically create a dedicated group node in the h5 file.
Then it can call specific methods to add properly formatted data in the hdf5 file:

.. code-block::

    detector_node = self.module_and_data_saver.get_set_node(where)
    self.module_and_data_saver.add_data(detector_node, data, **kwargs)

where ``data`` is a ``DataToExport`` object (containing possibly multiple ``DataWithAxes`` objects). The content of such a file
can be displayed using the ``H5Browser`` as shown on :numref:`detector_saver_content`


   .. _detector_saver_content:

.. figure:: /image/Utils/detector_saver_file_content.png
   :alt: detector_saver_content

   HDF5 file content containing a single ``DataWithAxes`` (with two channels) saved using the ``DetectorSaver`` object

One clearly see the layout with the ``Detector000`` group node (with the setting metadata displayed on the right in a
``ParameterTree``), the grouping of data by dimensionality, both channels having the same Axis grouped in the
``CH00`` group node. Both channels are plotted on the right panel in a ``Viewer1D`` object.

If multiple ``DataWithAxes`` where contained in the ``DataToExport`` they would be stored within CH00 and CH01
group nodes as shown in :numref:`detector_saver_content_bis` together with their axes and even here
with their background

   .. _detector_saver_content_bis:

.. figure:: /image/Utils/detector_saver_file_content_bis.png
   :alt: detector_saver_content

   HDF5 file content containing two ``DataWithAxes`` (with one channel each) saved using the ``DetectorSaver`` object.
   They are stored within ``CH00`` and ``CH01`` group nodes each with their axes and even here with their background.

The code used to add the background is:


.. code-block::

    self.module_and_data_saver.add_bkg(detector_node, self._bkg)


where ``self._bkg`` is a ``DataToExport`` similar to the one we saved but containing background data.
