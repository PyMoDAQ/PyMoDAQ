.. _saving_events_flow:

Saving events and file events
=============================

PyMoDAQ tells other code what it writes, without that code knowing the extensions. The first user is the copy of the
closed files, the next one is a connection to an electronic lab notebook. This page explains the two channels, who
sends what and when, and what an extension has to do to take part. How to subscribe is in
:ref:`the section of the data management page <saving_events>`.

Two channels
------------

* The **file events** (:class:`~pymodaq_data.h5modules.h5_file_events.H5FileEvents`) tell that an h5 file is opened to
  write or closed for good. They are sent by the h5 backend, so every file written by PyMoDAQ is covered, whoever
  writes it.
* The **saving events** (:class:`~pymodaq_data.h5modules.saving_events.SavingEvents`) tell that an extension starts or
  ends a *saving*: the writing of its own group in a file (one scan, one logging, one ramp...).

They are two channels because a file is not a saving. A file can hold several savings one after the other (an
optimizer that restarts goes on in the same file), and a saving can end before its file is closed.

Both are registries used through their class methods, never instantiated. A listener registers a name and one or two
functions, and is called in the thread of the sender: a slow listener must start a thread of its own. A listener that
fails is logged and does not stop the others, nor the saving.

.. graphviz::
   :caption: Who sends, which registry passes the news on, who listens

   digraph channels {
     rankdir=LR; node [shape=box, fontname="Helvetica", fontsize=10];
     subgraph cluster_senders { label="Who sends"; style=dashed;
       backend [label="h5 backends"]; saver [label="ExtensionSaver\n(scan, logger, ramping, optimizers)"]; }
     subgraph cluster_regs { label="Registries (pymodaq_data)"; style=dashed;
       files [label="H5FileEvents\nfile opened or closed"]; savings [label="SavingEvents\nsaving started or ended"]; }
     subgraph cluster_lis { label="Who listens"; style=dashed;
       copier [label="Copier\n(file_copy.py)"]; eln [label="Your listener,\nfor instance a notebook gateway"]; }
     backend -> files [label="file opened, file closed"];
     saver -> files [label="PNG written"];
     saver -> savings [label="saving started, saving ended"];
     files -> copier [label="on_opened, on_closed"]; files -> eln [label="on_opened, on_closed"];
     savings -> eln [label="on_started, on_ended"];
   }

Text version of the diagram:

* The h5 backend calls ``H5FileEvents.notify_opened(path)`` when a file is opened to write (in ``open_file``) and
  ``notify_closed(path)`` when it is closed for good. Files opened only to read, and the files of an HSDS server, send
  nothing. A saver only sends them if it was created with ``emit_file_events=True``, which is the case of the files of
  the experiment: the saver of the ``H5Manager`` of every ``CustomApp`` (class attribute ``emit_file_events``, True by
  default), and the savers of the viewers. A bare ``H5Saver()`` is silent, so a temporary file (the live plots of the
  scan for instance) is never copied nor counted as an open file.
* The ``ExtensionSaver`` calls ``SavingEvents.notify_started(info)`` when it creates the group of a saving and
  ``notify_ended(info)`` when the saving ends. It also announces the PNG picture of the saving as a closed file.
* The copier registers itself in ``H5FileEvents`` when ``file_copy.py`` is imported (the h5 backends import it), so
  nothing has to be done to have the copy. Another listener registers in the same way, when its package starts.

A scan on the time line
-----------------------

The h5 file, the saving and the events, in the order they happen for a scan:

.. list-table::
   :header-rows: 1
   :widths: 5 45 50

   * - #
     - What happens
     - Event, and what it triggers
   * - 1
     - The file is opened.
     - ``H5FileEvents.on_opened(h5 path)``: the copier cancels a copy planned for this file, if there is one.
   * - 2
     - The scan creates its group (``ExtensionSaver.get_set_node(new=True)``) and writes the start time in it, as the
       ``saving_start`` attribute.
     - ``SavingEvents.on_started(info)``: a notebook gateway creates or updates its entry.
   * - 3
     - The last data is written, then the picture of the live plots is taken, in the thread of the user interface.
     - No event.
   * - 4
     - The file is closed.
     - ``H5FileEvents.on_closed(h5 path)``: the copier plans the copy 30 seconds later (replacing an earlier plan).
   * - 5
     - The picture is announced as a written file.
     - ``H5FileEvents.on_closed(png path)``: the copier plans its copy in the same way.
   * - 6
     - The saving ends.
     - ``SavingEvents.on_ended(info)``, with the end time and the picture path: a notebook gateway adds the picture and
       the journal line.
   * - 7
     - ``Scan_done`` updates the interface, and a next scan can start.
     - Not an event for listeners.

The steps 3 to 7 are in ``ExtensionWorker.terminate_workers``, which runs once the saver worker has written
everything. ``DAQScanAcquisition`` sends ``Scan_done`` from ``_on_workers_terminated``, after them, so a next scan
cannot start before the saving of the previous one has ended.

An optimizer that restarts
--------------------------

The optimizers do not use the ``ExtensionWorker``: they end their saving themselves.

.. list-table::
   :header-rows: 1
   :widths: 5 45 50

   * - #
     - What happens
     - Event
   * - 1
     - The file is opened.
     - ``H5FileEvents.on_opened``
   * - 2
     - The first group is created.
     - ``SavingEvents.on_started(A)``
   * - 3
     - The algorithm restarts (``restart_algo``): the picture is taken and the first saving ends. The file stays open.
     - ``SavingEvents.on_ended(A)``
   * - 4
     - A new group is created.
     - ``SavingEvents.on_started(B)``
   * - 5
     - ``close_file``: the picture is taken, the file is closed.
     - ``H5FileEvents.on_closed(h5 path)``, once for the file
   * - 6
     - The second saving ends.
     - ``SavingEvents.on_ended(B)``

A saving also ends when the saver is replaced (``ini_saver`` closes the file first).

What a saving event carries
---------------------------

Both events receive a :class:`~pymodaq_data.h5modules.saving_events.SavingInfo` that cannot be modified. The start
and the end of the same saving have the same ``h5_path`` and ``group_path``, so a listener matches them with those two.

.. list-table::
   :header-rows: 1
   :widths: 20 55 25

   * - Field
     - Content
     - Known at
   * - ``extension``
     - title of the extension, for instance DAQ_Scan
     - start
   * - ``h5_path``
     - the h5 file written
     - start
   * - ``group_path``
     - path of the group of this saving in the file
     - start
   * - ``started_at``
     - ISO 8601 time with the offset to UTC, taken when the group is created. It is also written in the file, as the
       ``saving_start`` attribute of the group
     - start
   * - ``payload``
     - what the extension says about itself (for the scan: scan type, detectors, actuators, average), a read-only copy
     - start
   * - ``ended_at``
     - ISO 8601 time of the end
     - end
   * - ``snapshot_path``
     - the PNG picture of the extension, or None
     - end

Who starts and ends the saving
------------------------------

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * - Extension
     - The saving starts when
     - The saving ends when
   * - Scan
     - the scan creates its group
     - the scan has stopped, its data are written and the file is closed
   * - Logger
     - the logger creates its group
     - the logger has stopped (as the scan)
   * - Ramping
     - the group is created, a little after the start, once the actuators are at their initial value
     - the ramp has stopped (as the scan)
   * - Optimizers
     - a group is created
     - the file is closed, the algorithm restarts (a new group follows), or the saver is replaced
   * - Sequencer
     - the sequencer creates its group (it saves with a ``LoggerSaver``, an enlargeable saver that stores each
       result with its time stamp)
     - the sequence has stopped (as the scan)

A standalone DAQ_Viewer save is not an extension saving and sends no event.

Taking part with your own extension
-----------------------------------

An extension that saves with an ``ExtensionSaver`` (see :ref:`custom_app`) is already covered: the start event is sent
when the saver creates the group of the saving. What remains to do:

* Reimplement ``CustomApp.saving_payload()`` to return a dict of simple values (text, numbers, booleans) that describes
  the saving. It is empty by default.
* Reimplement ``CustomApp.snapshot_widget()`` if the picture should show something else than the main window. Return
  None for no picture. The picture is written next to the h5 file, ``<h5 name>_<group name>.png``.
* If the extension uses the ``ExtensionWorker``, nothing else: ``terminate_workers`` takes the picture, closes the
  file and ends the saving. Otherwise call ``self.end_saving()`` (it takes the picture, then sends the end event) where
  the group is finished, as the optimizers do before they restart or close their file.
