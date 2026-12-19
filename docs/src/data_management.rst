.. _data_management:

Data management
===============
Data are at the center of the PyMoDAQ ecosystem. From their acquisition up to
their saving and plotting, you'll be confronted with them. It is therefore of
paramount importance that data objects be well understood and be used
transparently by all of PyMoDAQ's modules.

.. note::
  Moreover, a proper data management system and tools to manipulate and plot data
  could be very useful for offline data analysis. We invite the reader to look at the
  :ref:`data_analysis_tutorial` tutorial for use case examples and the notebook and
  `video <https://youtu.be/Smlt0VvrNyA>`__ from Aurore Finco, researcher in Montpellier
  who's using it for her everyday data analysis:


.. grid:: 1 1 2 3
   :gutter: 3

   .. grid-item-card:: :octicon:`package;1.5em;sd-text-primary` Data objects
      :link: data_management/data_objects
      :link-type: doc
      :class-card: sd-p-2

      What PyMoDAQ's data are: dimensionality, units, axes and the other metadata they carry.

   .. grid-item-card:: :octicon:`download;1.5em;sd-text-primary` Saving and loading data
      :link: data_management/saving_loading_data
      :link-type: doc
      :class-card: sd-p-2

      How data and metadata are written to, and read back from, hdf5 files.

   .. grid-item-card:: :octicon:`file;1.5em;sd-text-primary` H5 file manager
      :link: data_management/h5manager
      :link-type: doc
      :class-card: sd-p-2

      How the applications and extensions open, create and close their h5 file.

   .. grid-item-card:: :octicon:`file-directory;1.5em;sd-text-primary` H5Browser
      :link: data_management/h5browser
      :link-type: doc
      :class-card: sd-p-2

      Browse the content of a saved file and plot its data.

   .. grid-item-card:: :octicon:`graph;1.5em;sd-text-primary` Plotting data
      :link: data_management/plotting_data_objects
      :link-type: doc
      :class-card: sd-p-2

      Represent and explore data objects interactively, from a script or a notebook.

.. toctree::
   :hidden:
   :maxdepth: 2

   data_management/data_objects
   data_management/saving_loading_data
   data_management/h5manager
   data_management/h5browser
   data_management/plotting_data_objects
