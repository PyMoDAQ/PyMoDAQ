.. _data_objects:

What is PyMoDAQ's Data?
+++++++++++++++++++++++

Data in PyMoDAQ are objects with many characteristics:


*  a type: float, int, ...
*  a dimensionality: Data0D, Data1D, Data2D and we will discuss about :ref:`DataND <navigation_signal>`
*  units: (new in 4.3.0) dealt with the pint module
*  axes
*  actual data as numpy arrays
*  uncertainty/error bars

.. figure:: /image/data/data.png
   :alt: What is data?

   What is PyMoDAQ's data?.


Because of this variety, PyMoDAQ introduces a set of objects including metadata (for instance the time of acquisition)
and various methods and properties to manipulate those (getting name, slicing, concatenating...). The most basic object
is ``DataLowLevel``, from which all data objects inherit. It is very basic and will only store a name as a string and a
timestamp from its time of creation.

Then there are ``DataBase`` objects, which store homogeneous data (data of same type) having the same shape as a list of numpy arrays.

Numpy is fundamental in python and it was obvious to choose that. However, instruments can acquire data having the same
type and shape but from different channels. It then makes sense to have a list of numpy arrays.

:numref:`zoology` presents the different types of data objects introduced by
PyMoDAQ, which are also described below with examples on how to use them.

  .. _zoology:

.. figure:: /image/data/zoology.png
   :alt: Zoology

   Zoology of PyMoDAQ's data objects.


DataBase
--------

``DataBase``, see :ref:`data_api`, is the most basic object to store data (it should in fact not be used for real cases,
please use DataWithAxes). It takes as argument a name,
a :term:`DataSource`, a :term:`DataDim`, a :term:`DataDistribution`, the actual data
as a list of numpy arrays (even for scalars), labels (a name for each element
in the list) and possibly an origin (a string from which module it originates) and
optional named arguments.


>>> import numpy as np
>>> from pymodaq_data.data import DataBase, DataSource, DataDim, DataDistribution
>>> data = DataBase('mydata', units='ms', source=DataSource['raw'],
...                 distribution=DataDistribution['uniform'], data=[np.array([1,2,3]), np.array([4,5,6])],
...                 labels=['channel1', 'channel2'], origin="documentation's code")

When instantiated, some checks are performed:


*  checking the homogeneity of the data
*  the consistency of the dimensionality and the shape of the numpy arrays
*  if no dimensionality is given, it is inferred from the data's shape
*  check the units are known (from the pint module UnitRegistry)


Useful properties can then be used to check and manipulate the data.
For instance one can check the `length` of the object (number of numpy arrays in the list), the size (number of elements
in the numpy arrays), the shape (shape of the numpy arrays).

>>> data.dim
<DataDim.Data1D: 1>
>>> data.source
<DataSource.raw: 0>
>>> data.shape
(3,)
>>> data.length
2
>>> data.size
3

One can also make mathematical operations between data
objects (sum, subtraction, averaging) or appending numpy arrays (of same type and shape) to the data object and
iterating over the numpy arrays with the standard `for` loop. The summation/subtraction of two data objects first converts them
to the same units (will raise an error if not possible)

>>> for subdata in data:
...     print(subdata)
...     print(subdata.shape)
[1 2 3]
(3,)
[4 5 6]
(3,)

For a full description see :ref:`data_objects`.

Of course for data that are not scalar, a very important information is the axis associated with the data (one axis
for waveforms, two for 2D data or more for hyperspectral data). PyMoDAQ therefore introduces `Axis` and ``DataWithAxes``
objects.

.. _data_axis:

Axis
----

The `Axis` object stores the information about the data's axis

>>> from pymodaq_data.data import Axis
>>> axis = Axis('myaxis', units='seconds', data=np.array([3,7,11,15]), index=0)
>>> axis
<Axis 'myaxis' [seconds] (4 pts, 3 … 15, index 0)>

The repr is one line: the label, the units, then the number of points, the range and the index of the dimension the axis
describes. ``(descending)`` or ``(not sorted)`` is added when it is the case. ``print`` gives more:

>>> print(axis)
Axis 'myaxis'  [seconds]  index 0
  4 pts   3 … 15 seconds   linear, step 4


It has a name, units, actual data as a numpy array and an index referring to which dimension of Data
the axis is referring to. For example, ``index=0`` for the vertical axis of 2D data and ``index=1`` for the
horizontal (or inversely, it's up to you...).

Because there is no need to store a linearly spaced array, when instantiated, the ``Axis`` object will, for linear
axis's data replace it by None but compute an offset and a scaling factor

>>> print(axis.data)
None
>>> print(axis.offset)
3
>>> print(axis.scaling)
4.0
>>> axis.size
4

Axis object has also properties and methods to manipulate the object, for instance to retrieve the
associated numpy array:

>>> axis.get_data()
array([ 3.,  7., 11., 15.])

and mathematical methods:

>>> print(axis.mean())
11.0
>>> axis.find_index(11.0)
2

and a special slicer property to get subparts of the axis's data (but as a new ``Axis`` object):

>>> axis.iaxis[2:].get_data()
array([11., 15.])

.. _datawithaxes:

DataWithAxes
------------

When dealing with data having axes (even 0D data can be defined as DataWithAxes),
the ``DataBase`` object is no more enough to describe the data.
PyMoDAQ therefore introduces ``DataWithAxes`` which inherits from ``DataBase`` and introduces more
metadata and functionalities.

>>> from pymodaq_data.data import DataWithAxes
>>> data = DataWithAxes('mydata', source=DataSource['raw'], dim=DataDim['Data2D'],
...                     distribution=DataDistribution['uniform'], data=[np.array([[1,2,3], [4,5,6]])],
...                     axes=[Axis('vaxis', index=0, data=np.array([-1, 1])),
...                           Axis('haxis', index=1, data=np.array([10, 11, 12]))])
>>> data
<DataWithAxes 'mydata' (vaxis: 2, haxis: 3)>
>>> data.axes
[<Axis 'vaxis' (2 pts, -1 … 1, index 0)>,
 <Axis 'haxis' (3 pts, 10 … 12, index 1)>]

This object has a few more methods and properties related to the presence of axes. It has in particular an
``AxesManager`` attribute that deals with the ``Axis`` objects and the Data's representation ``(|2, 3)``
Here meaning the data has a :term:`signal` shape of ``(2, 3)``. The notion of signal will be highlighted in the next
paragraph.

It also has a slicer property to get subdata:

>>> sub_data = data.isig[1:, 1:]
>>> sub_data.data[0]
array([5, 6])
>>> sub_data = data.isig[:, 1:]
>>> sub_data.data[0]
array([[2, 3],
       [5, 6]])

.. _units:

Units management
----------------

.. note::

  New in 4.3.0.

Units are now fully included in the data objects. It means that operations (like a sum) between data
objects will be done by converting both objects in the same units before doing the operation.

>>> import numpy as np
>>> from pymodaq_data.data import DataRaw
>>> array = np.array([0, 1, 2])
>>> dwa_s = DataRaw('data', units='s', data=[array])
>>> dwa_ms = DataRaw('data', units='ms', data=[array])
>>> (dwa_s + dwa_ms)[0]
array([0.   , 1.001, 2.002])

The same applies when using the append method. Units can also easily be changed using:

.. code-block:: python

  dwa_ms = dwa_s.units_as('ms')
  # or in place
  dwa_s.units = 'ms'


.. _errors:

Uncertainty/error bars
----------------------
The result of a measurement can be captured through averaging of several identical data. This
batch of data can be saved as a higher dimensionality data (see :ref:`DAQ_Scan_module` averaging).
However the data could also be represented by the mean of this average and the standard deviation from
the mean. ``DataWithAxes`` introduces therefore this concept as another object attribute: `errors`.

.. code-block::

  data = DataWithAxes('mydata', source=DataSource['raw'], dim=DataDim['Data1D'],
                      data=[np.array([1,2,3])],
                      axes=[Axis('axis', index=0, data=np.array([-1, 0, 1]))],
                      errors=[np.array([0.01, 0.03, 0.1])])


The `errors` parameter should be either None (default) or a list of numpy arrays (list as long as there are
data numpy arrays) having the same shape as the actual data.

.. _navigation_signal:

DataWithAxes and signal/navigation axes
---------------------------------------

Signal and Navigation is a term taken from the hyperspy package vocabulary. It is useful when dealing with
multidimensional data. Imagine data you obtained from a camera (256x1024 pixels) during a linear 1D scan of one actuator
(100 steps). The final shape of the data would be (100, 256, 1024). The first dimension corresponds to a Navigation axis
(the scan), and the rest to Signal axes (the real detector's data). The corresponding data has a dimensionality of
DataND and a representation of (100|256,1024).

This is why ``DataWithAxes`` can be instantiated with another parameter: ``nav_indexes``. This is a tuple
containing the index of the axes that should be considered as Navigation. For instance:

>>> data = DataWithAxes('mydata', source=DataSource['raw'], dim=DataDim['Data2D'],
...                     distribution=DataDistribution['uniform'], data=[np.array([[1,2,3], [4,5,6]])],
...                     axes=[Axis('vaxis', index=0, data=np.array([-1, 1])),
...                           Axis('haxis', index=1, data=np.array([10, 11, 12]))],
...                     nav_indexes=(1,))

here because I specified nav_indexes as a non-empty tuple, the dimensionality of the data is actually DataND:

>>> data.dim
<DataDim.DataND: 3>

and the representation shows the navigation/signal parts of the data

>>> data
<DataWithAxes 'mydata' (haxis: 3 | vaxis: 2)>

That is completely controlled from the ``nav_indexes`` attribute and the corresponding Axis's attribute: ``ìndex``.

>>> data.nav_indexes = (0,)
>>> data
<DataWithAxes 'mydata' (vaxis: 2 | haxis: 3)>
>>> data.sig_indexes
(np.int64(1),)

>>> data.nav_indexes = (0, 1)
>>> data
<DataWithAxes 'mydata' (vaxis: 2, haxis: 3 | point)>
>>> data.sig_indexes
()

>>> data.nav_indexes = ()
>>> data
<DataWithAxes 'mydata' (vaxis: 2, haxis: 3)>
>>> data.dim
<DataDim.Data2D: 2>
>>> data.sig_indexes
(np.int64(0), np.int64(1))

When using DataND another slicer property can be used:

>>> data.nav_indexes = (0, 1)
>>> sub_data = data.inav[1:, 1:]
>>> sub_data
<DataCalculated 'mydata' (haxis: 2 | point)>
>>> sub_data.data[0]
array([5, 6])

but ``sub_data`` is a ``DataCalculated`` (any sliced data is) so could be further sliced also along the signal dimension:

>>> data.nav_indexes = (0,)
>>> data
<DataWithAxes 'mydata' (vaxis: 2 | haxis: 3)>
>>> data.inav[0]
<DataCalculated 'mydata' (haxis: 3)>
>>> data.inav[0].isig[2]
<DataCalculated 'mydata' (point)>


Uniform and Spread Data
-----------------------

So far, everything we've said can be well understood for data taken on a uniform grid (1D, 2D or more). But
some scanning possibilities of the DAQ_Scan (Tabular) let you scan on specific (and possibly random) values
of the actuators. In that case the distribution is ``DataDistribution['spread']``. Such distribution will be
differently plotted and differently saved in a h5file. It's dimensionality will be DataND and a specific AxesManager
will be used. Let's consider an example:

One can take images data (20x30 pixels) as a function of 2 parameters, say xaxis and yaxis non-uniformly spaced:
150 images, so data of shape (150, 20, 30), with ``nav_indexes=(0,)``.

The first dimension (150) corresponds to the navigation (there are 150 non uniform data points taken)
The  second and third correspond to signal data, here an image of size (20x30 pixels)
so:

* ``nav_indexes`` is (0, )
* ``sig_indexes`` is (1, 2)

.. code-block:: python

    xaxis = Axis(label='xaxis', index=0, data=x_values)  # x_values and y_values: arrays of 150 values
    yaxis = Axis(label='yaxis', index=0, data=y_values)

both of length 150 and both referring to the first index (0) of the shape


In fact from such a data shape the number of navigation axes is unknown . In our example, they are 2. To somehow
keep track of some ordering in these navigation axes, one adds an attribute to the ``Axis`` object: the ``spread_order``

.. code-block:: python

    xaxis = Axis(label='xaxis', index=0, spread_order=0, data=x_values)
    yaxis = Axis(label='yaxis', index=0, spread_order=1, data=y_values)
    data = DataRaw('images', distribution=DataDistribution['spread'], data=[images], nav_indexes=(0,),
                   axes=[xaxis, yaxis])  # images: an array of shape (150, 20, 30)

This ordering will be very important for plotting of the data, see for instance below for an adaptive scan:

.. figure:: /image/DAQ_Scan/nonregular_plot_adaptive.PNG
   :alt: nonregular_plot_adaptive

   Non uniform 2D plotting of Spread ``DataWithAxes``.

The summary tells the distribution and the range (min … max) of each scattered axis:

.. code-block:: python

    print(data)  # the data of the example above, the numbers depend on the points

.. code-block:: text

    DataRaw 'images'  raw  DataND  spread
      1 channel: CH00
      navigation  xaxis   150 pts   0 … 3
                  yaxis   150 pts   1 … 5
      signal      axis 1   20 pts
                  axis 2   30 pts
      errors: no   averaged: no

The spread navigation axes share one dimension, so selecting by index slices all of them together
(``data.inav[1:3]``, ``data.isel.xaxis[1:3]`` and ``data.isel.yaxis[1:3]`` give the same points), and one point leaves
a uniform data without navigation axis. Selecting by value along them (``sel``, ``vnav``) is not possible and raises a
``NotImplementedError``; the signal axes can be selected by value as usual.



Special DataWithAxes
--------------------

For explicit meaning, several classes are inheriting ``DataWithAxes`` with adhoc attributes such as:

* ``DataRaw``: ``DataWithAxes`` with its source set to ``DataSource['raw']``
* ``DataFromPlugins``: explicit ``DataRaw`` to be used within Instrument plugins
* ``DataCalculated``: ``DataWithAxes`` with its source set to ``DataSource['calculated']``
* ``DataFromRoi``: explicit ``DataCalculated`` to be used when processing data using ROI.


.. _datatoexport:

DataToExport
++++++++++++

In general a given instrument (hence its PyMoDAQ's Instrument plugin) will generate similar data (for instance several
Data1D waveforms for each channel of an oscilloscope). Such data can be completely defined using ``DataWithAxes`` as we
saw above.

However, when then plotting such data, the user can decide to use ROI to extract some meaningful information to be
displayed in a live DAQ_Scan plot. This means that the corresponding DAQ_Viewer will produce both Data1D's data but also
several Data0D's ones depending on the number of used ROIs. To export (emit signals) or save (to h5), it would be much
better to have a specialized object to deal with these non-similar data. This is the role of the ``DataToExport``
object.

``DataToExport`` is a ``DataLowLevel`` object with an extra attribute data, that is actually a list of ``DataWithAxes``
objects:

>>> from pymodaq_data.data import DataToExport, DataRaw
>>> dwa0D = DataRaw('dwa0D', data=[np.array([1]), np.array([2]) , np.array([3])])
>>> dwa1D = DataRaw('dwa1D', data=[np.array([1, 2 , 3])])
>>> dte = DataToExport(name='a_lot_of_different_data', data=[dwa0D, dwa1D])
>>> dte
DataToExport 'a_lot_of_different_data' (2)
  a_lot_of_different_data
    dwa0D  Data0D (point)
    dwa1D  Data1D (axis 0: 3)

It has a length of 2 because contains 2 ``DataWithAxes`` objects (dwa). One can then easily get the data from it :

>>> dte[0]
<DataRaw 'dwa0D' (point)>

or get dwa from their dimensionality, their name, the number of axes they have ...

>>> dte.get_data_from_dim('Data1D').data[0]
<DataRaw 'dwa1D' (axis 0: 3)>
>>> dte.get_names()
['dwa0D', 'dwa1D']
>>> dte.get_data_from_name('dwa0D')
<DataRaw 'dwa0D' (point)>

Dwa can also be appended or removed to/from a ``DataToExport``.

For more details see :ref:`datatoexport_api`


Friendlier access to the data
-----------------------------

The objects tell what they are and let you reach their parts by name rather than by index
(the model is `xarray <https://docs.xarray.dev>`_).

Printing
^^^^^^^^

The repr names the axes; the ones before the bar are navigation axes, the others signal axes (``spread`` is added
at the end for spread data, uniform being the default). ``print`` gives the full description, with the distribution
(``uniform`` or ``spread``) in the first line, and a Jupyter notebook shows it as an HTML table. The range of each axis
is its first and last values, with ``(descending)`` or ``(not sorted)`` (then the real min … max) when it is the case.

>>> dwa = DataRaw('spectro', units='V', data=[np.random.rand(5, 10)], origin='Spectrometer',
...               axes=[Axis('pos', units='mm', data=np.arange(5.)),
...                     Axis('wl', units='nm', data=np.linspace(500, 600, 10))],
...               nav_labels=('pos',))
>>> dwa
<DataRaw 'spectro' [V] (pos: 5 | wl: 10)>
>>> print(dwa)
DataRaw 'spectro'  from Spectrometer  [V]  raw  DataND  uniform
1 channel: CH00
navigation  pos    5 pts   0 … 4 mm
signal      wl    10 pts   500 … 600 nm
errors: no   averaged: no

The index of an axis is inferred from the shape of the data and the size of the axes (the position in the list when
several dimensions have the same size). The navigation axes are given either by the index of their dimension
(``nav_indexes=(0,)``) or by label (``nav_labels=('pos',)``), in the constructor and, afterwards, by assigning
``dwa.nav_indexes`` (indexes only) or ``dwa.nav_labels`` (labels only). ``dwa.nav_labels`` and ``dwa.sig_labels`` read
the labels of the navigation and signal axes.

Slicing and selecting by label
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Slicing keeps the units, the name, the origin and the other attributes. The result is derived from the acquisition, so
any sliced data (a ``DataRaw``, a ``DataFromRoi``...) is a ``DataCalculated``.
``isig``/``inav`` select with indexes, ``vsig``/``vnav`` with values, and ``sel``/``isel`` do the same by axis label
(a tuple is a range with its start included and its end excluded, as a slice and as an ROI, ``None`` leaves an end
open; a single value selects the nearest point). A range of values is always read in ascending order, whatever the
direction of the axis: ``None`` stands for the lowest or highest value and the bounds may be given in either order.
The selected points keep the order they have in the axis. Values are numbers (in the units of the axis), pint
quantities or strings with their unit (``'512.5 nm'``, ``'0.5125 um'``), converted to the units of the axis:

>>> sliced = dwa.inav[2]
>>> type(sliced).__name__, sliced.units
('DataCalculated', 'V')
>>> dwa.isig[2:4]                       # by index, the signal axes only
<DataCalculated 'spectro' [V] (pos: 5 | wl: 2)>
>>> dwa.vsig[512:535]                   # by value, the signal axes only
<DataCalculated 'spectro' [V] (pos: 5 | wl: 2)>
>>> dwa.sel(wl=(512, 535))              # by axis label
<DataCalculated 'spectro' [V] (pos: 5 | wl: 2)>
>>> dwa.sel(pos=2.0, wl=(512, 535))     # nearest position, a range of wavelengths
<DataCalculated 'spectro' [V] (wl: 2)>
>>> dwa.sel.wl[512:535]                 # same as dwa.sel(wl=(512, 535))
<DataCalculated 'spectro' [V] (pos: 5 | wl: 2)>
>>> dwa.sel(wl=('512 nm', '0.535 um'))  # values with their unit
<DataCalculated 'spectro' [V] (pos: 5 | wl: 2)>
>>> dwa.isel.pos[1:3]
<DataCalculated 'spectro' [V] (pos: 2 | wl: 10)>
>>> dwa.axis['wl']                      # or dwa.axis[1], the axis with index 1
<Axis 'wl' [nm] (10 pts, 500 … 600, index 1)>

Getting the arrays
^^^^^^^^^^^^^^^^^^

>>> dwa['CH00'].shape       # a channel by its label
(5, 10)
>>> dwa.array.shape         # the first channel
(5, 10)
>>> dwa.quantity.units      # a pint quantity, with the units
Unit("volt")

A ``DataToExport`` is grouped by origin and gives its data by name, or by ``origin/name``:

>>> camera_dwa = DataRaw('cam', data=[np.random.rand(4, 4)], labels=['a'], origin='Camera')
>>> dte = DataToExport('run', data=[dwa, camera_dwa])
>>> dte
DataToExport 'run' (2)
  Spectrometer
    spectro  DataND (pos: 5 | wl: 10) [V]
  Camera
    cam  Data2D (axis 0: 4, axis 1: 4)
>>> dte['spectro']
<DataRaw 'spectro' [V] (pos: 5 | wl: 10)>
>>> dte['Camera/cam']
<DataRaw 'cam' (axis 0: 4, axis 1: 4)>

Loading from a file by name and origin
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Both the name and the origin are optional, and the whole file is searched (recursively, from ``where='/'`` by
default). ``load_dwa_from_name_origin`` returns one ``DataWithAxes``: the search stops at the first matching data, in
the order of the file tree, and a ``NameError`` is raised if there is none. This is expected: it does not look for
other matching data, so give enough information (name and origin) to select the one you want.
``load_dte_from_name_origin`` searches the whole tree and always returns a ``DataToExport`` with none, one or several
data:

.. code-block:: python

    from pymodaq_data.h5modules.data_saving import DataLoader

    with DataLoader('scan_000.h5') as loader:
        dwa = loader.load_dwa_from_name_origin('spectro')
        from_camera = loader.load_dte_from_name_origin(origin='Camera')

A runnable before/now comparison is in ``packages/pymodaq_data/examples/before_now_data_objects.ipynb``.
