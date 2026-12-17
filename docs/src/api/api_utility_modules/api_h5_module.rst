Hdf5 module and classes
=======================

.. currentmodule:: pymodaq_data.h5modules.backends

.. _H5BackendClassDescr:

Hdf5 backends
-------------

The H5Backend is a wrapper around three hdf5 python packages: pytables, h5py and h5pyd. It allows seamless integration
of any of these with PyMoDAQ features.

.. autoclass:: H5Backend
   :no-index:
   :members:



.. _H5SaverClassDescr:

Low Level saving
----------------

``H5SaverLowLevel`` is the base saving class providing file creation and node management.
``H5SaverBase`` and ``H5Saver`` build on it and integrate with the PyMoDAQ Framework.
``H5SaverBase`` adds a ``ParameterManager`` with settings for backend selection, SWMR options,
file paths and compression. ``H5Saver`` inherits ``H5SaverBase`` and adds Qt signals
(``new_file_sig``, ``file_changed_sig``) and a file browser dialog.
To save and load data, one should use higher level objects, see :ref:`data_saving_loading`.

.. currentmodule:: pymodaq_data.h5modules.saving

.. automodule:: pymodaq_data.h5modules.saving
   :no-index:
   :members: H5SaverLowLevel

.. currentmodule:: pymodaq_gui.h5modules.saving

.. automodule:: pymodaq_gui.h5modules.saving
   :no-index:
   :members: H5SaverBase, H5Saver


They both inherit from the ``ParameterManager`` MixIn class that deals with Parameter and ParameterTree.

.. _swmr_utilities:

SWMR utilities
--------------

When using the h5py backend with SWMR mode enabled, the following utility functions help readers access
the file while a scan is in progress.

.. currentmodule:: pymodaq_data.h5modules

.. autofunction:: open_h5_file_for_reading
   :no-index:

.. autofunction:: is_file_swmr_active
   :no-index:

.. currentmodule:: pymodaq_data.h5modules.swmr

.. automodule:: pymodaq_data.h5modules.swmr
   :no-index:
   :members: collect_datasets, refresh_datasets, refresh_cached


.. currentmodule:: pymodaq_data.h5modules.h5_file_events

.. automodule:: pymodaq_data.h5modules.h5_file_events
   :no-index:
   :members: H5FileEvents

.. currentmodule:: pymodaq_data.h5modules.saving_events

.. automodule:: pymodaq_data.h5modules.saving_events
   :no-index:
   :members: SavingEvents, SavingInfo, SavingEventsMixin

.. currentmodule:: pymodaq_data.h5modules.note_events

.. automodule:: pymodaq_data.h5modules.note_events
   :no-index:
   :members: NoteEvents, NoteInfo

.. currentmodule:: pymodaq_data.h5modules.file_copy

.. automodule:: pymodaq_data.h5modules.file_copy
   :no-index:
   :members: FileCopier, CopyResult

.. currentmodule:: pymodaq_data.h5modules.file_naming

.. automodule:: pymodaq_data.h5modules.file_naming
   :no-index:
   :members: clean_name, folder_path, new_file_path, last_file_path, notes_file_path, CurrentExperiment


.. _data_saving_loading:

High Level saving/loading
-------------------------

Each PyMoDAQ's data type: ``Axis``, ``DataWithAxes``, ``DataToExport`` (see :ref:`data_objects`) is associated
with its saver/loader
counterpart. These objects ensures that all metadata necessary for an exact regeneration of the data is being saved at
the correct location in the hdf5 file hierarchy. The ``AxisSaverLoader``, ``DataSaverLoader``, ``DataToExportSaver``
all derive from an abstract class: ``DataManagement`` allowing the manipulation of the nodes and making sure the data type
is defined.

Base data class saver/loader
****************************

.. currentmodule:: pymodaq_data.h5modules.data_saving

.. automodule:: pymodaq_data.h5modules.data_saving
   :no-index:
   :members: DataManagement, AxisSaverLoader, DataSaverLoader, DataToExportSaver


.. _specific_data_saver:

Specific data class saver/loader
********************************

Some more dedicated objects are derived from the objects above. They allow to add background data, Extended arrays
(arrays that will be populated after creation, for instance for a scan) and Enlargeable arrays (whose final length
is not known at the moment of creation, for instance when logging or continuously saving)


.. currentmodule:: pymodaq_data.h5modules.data_saving

.. automodule:: pymodaq_data.h5modules.data_saving
   :no-index:
   :members: BkgSaver, DataExtendedSaver, DataEnlargeableSaver, DataToExportEnlargeableSaver, DataToExportTimedSaver, DataToExportExtendedSaver


Specialized loading
-------------------

Data saved from a ``DAQ_Scan`` will naturally include navigation axes shared between many different DataWithAxes
(as many as detectors/channels/ROIs). They are therefore saved at the root of the scan node and cannot be retrieved
using the standard data loader. Hence this ``DataLoader`` object.

.. autoclass:: DataLoader
   :no-index:
   :members:

Browsing Data
-------------

Using the `H5Backend` it is possible to write scripts to easily access a hdf5 file content. However, PyMoDAQ includes
a dedicated hdf5 viewer understanding dedicated metadata and therefore displaying nicely the content of the file,
see :ref:`H5Browser_module`. Two objects can be used to browse data: `H5BrowserUtil` and `H5Browser`. `H5BrowserUtil`
gives you methods to quickly (in a script) get info and data from your file while the `H5Browser` adds a UI to interact with the hdf5
file.

.. currentmodule:: pymodaq_gui.h5modules.browsing

.. automodule:: pymodaq_gui.h5modules.browsing
   :no-index:
   :members: H5BrowserUtil, H5Browser


.. _module_savers_api:

Module savers
-------------

.. currentmodule:: pymodaq.utils.h5modules.module_saving

.. automodule:: pymodaq.utils.h5modules.module_saving
   :members: ModuleSaver, ExtensionSaver, DetectorSaver, DetectorEnlargeableSaver, DetectorExtendedSaver, ActuatorSaver, ScanSaver, LoggerSaver