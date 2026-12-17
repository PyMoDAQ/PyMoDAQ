.. _experiment_notes:

Notes of the experimenter
=========================

The metadata of a measurement are mostly captured when it starts, at a time when nobody knows yet how good the data
will be. The **Notes** dock of the dashboard lets the experimenter write a comment while the experiment is going on.
Each comment is sent to every file that is open and to whoever listens, for instance a notebook gateway.

Using the dock
--------------

The dock is closed by default. Open it from the ``Tools > Notes`` menu of the dashboard: it appears on the far left of
the dock area. Like the ROIs panels, its title bar has a button to close it and a button to detach it into a floating
window (and attach it again). The dock is not remembered in the layout files of the dashboard. It holds:

* a history of the notes of the session, shown as Markdown,
* a text box (the text is kept exactly as typed, Markdown is not enforced),
* a tag (chosen in a list, a plus button adds one, a right click on the selected tag removes it). The tags are kept in
  the ``[notes]`` section of the ``pymodaq_gui`` configuration,
* the ``Log note`` button (or ``Ctrl+Enter``) and a line telling which running savings the next note is linked to.

Each press of the button makes one note, that cannot be modified afterwards.

What a note is
--------------

A note is a :class:`~pymodaq_data.h5modules.note_events.NoteInfo`, a frozen dataclass with the text, a tag, the time
(ISO 8601 with the offset to UTC, taken when the button is pressed) and ``groups``: the paths of the groups of the
savings that were running at that moment (an empty tuple if none, see :ref:`saving_events_flow`).

Where a note goes
-----------------

The dock calls :meth:`NoteEvents.notify_note <pymodaq_data.h5modules.note_events.NoteEvents.notify_note>`. This
registry works as the ones of :ref:`saving_events_flow`: it is never instantiated and the listeners are called in the
thread of the sender.

* Every ``CustomApp`` is a listener. If its h5 file is open, it writes the note in the ``/RawData/Logger`` string array
  of the file (:meth:`~pymodaq_data.h5modules.saving.H5SaverLowLevel.add_note`): one JSON text per note, with the time
  inside. The seconds since the epoch (UTC) are added at the same index in the ``Logger_time`` array, used as its time
  axis. Every entry added with ``add_log`` gets its time in the same way. In an old file whose
  ``Logger`` has no such axis, the axis is created at the first entry, with ``NaN`` for the older entries. When the app has a saver thread (``ExtensionWorker``), the note goes through the queue of that thread so
  it never overlaps the writing of data. An app never opens or creates a file for a note, and a file only holds the
  notes typed while it was open.
* :class:`~pymodaq_gui.h5modules.notes_file.NotesFile` writes one JSON line per note, always, in the file
  ``<experiment>_notes_<YYYYMMDD>.jsonl`` of the folder of the data of the experiment loaded in the dashboard, for the
  day it was loaded (the notes of a night stay in one file). The folder and the name come from
  :func:`~pymodaq_data.h5modules.file_naming.notes_file_path`, see :ref:`data_file_layout`.
* Your own listener can be registered with ``NoteEvents.register(name, on_note)``.

From the code of an extension, ``CustomApp.log_note(text, tag='')`` does the same as the "Log note" button: it sends
the note to the registry, linked to the saving of the app if one is running.
