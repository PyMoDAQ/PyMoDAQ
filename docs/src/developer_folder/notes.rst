.. _experiment_notes:

Notes of the experimenter
=========================

The metadata of a measurement are mostly captured when it starts, at a time when nobody knows yet how good the data
will be. The **Journal/Notes** window lets the experimenter write a comment while the experiment is going on.
Each comment is sent to every file that is open and to whoever listens, for instance a notebook gateway.

The notes belong to one object for the whole process, the :class:`~pymodaq_gui.utils.notes_manager.NotesManager`
(``NotesManager()`` always gives the same one). It holds the history of the notes of the session, the tags, the text
that was left in a window when it was closed, and the status line (open files and running savings). A window
(:class:`~pymodaq_gui.utils.notes_manager.NotesView`) only shows this state, so there can be one in each app and they
all show the same history. The manager also registers the :class:`~pymodaq_gui.h5modules.notes_file.NotesFile`.

Using the dock
--------------

The window is closed by default. Every ``CustomApp`` has a ``Tools > Journal/Notes`` action (the *Tools* menu has the title
of the one of ``SharedUI``, so they are merged). An app that does not want it sets the class attribute
``add_notes_to_tools_menu = False``. The action has the shortcut ``Ctrl+J`` in the window of the app, given by the
class attribute ``notes_shortcut`` (``None`` for no shortcut). The window is a dock created on the far left of the dock area of the app when the
action is checked, and deleted when it is closed. An app that has no dock area gets a floating window. Like the ROIs
panels, its title bar has a button to close it and a button to detach it into a floating window (and attach it again).
The dock is marked with :func:`~pymodaq_gui.utils.layout.exclude_dock_from_layout`, so no layout file remembers it. It
holds:

* a history of the notes of the session, shown as Markdown,
* a text box (the text is kept exactly as typed, Markdown is not enforced),
* a tag (chosen in a list, a plus button adds one, a right click on the selected tag removes it). The tags are kept in
  the ``[notes]`` section of the ``pymodaq_gui`` configuration,
* the author, a field filled with the user name of the preferences (``[user]`` section of the ``pymodaq_utils``
  configuration, the login of the computer user when it was created). It can be changed for the session, for instance
  when somebody else is taking the notes; the preferences are not changed. No note is logged while it is empty,
* the ``Log note`` button (or ``Ctrl+Enter``) and a line giving the number of open files and of running savings
  (the details are in its tooltip: the notes go to every open file and are linked to the running savings). The line
  turns red to tell an error, for instance when the tags cannot be saved in the preferences.

Each press of the button makes one note, that cannot be modified afterwards.

The window has a second tab, **Journal**, a :class:`~pymodaq_gui.utils.widgets.journal_widget.JournalWidget`. It only
reads: :meth:`NotesFile.read <pymodaq_gui.h5modules.notes_file.NotesFile.read>` returns the notes of a journal file
(a line that is not a note is skipped and counted in the log). The tab shows ``NotesFile.file_path()``, the journal of
the day, and follows the manager (``journal_written`` is emitted after each write of the journal); the user can open
any other file, and the notes of the session are never changed by what the tab shows. Since the place of the journal
is given by ``NotesFile.file_path()`` only, the tab follows any change of the organisation of the saving folders.

What a note is
--------------

A note is a :class:`~pymodaq_data.h5modules.note_events.NoteInfo`, a frozen dataclass with the text, a tag, the author, the time
(ISO 8601 with the offset to UTC, taken when the button is pressed) and ``groups``: the paths of the groups of the
savings that were running at that moment (an empty tuple if none, see :ref:`saving_events_flow`).

Where a note goes
-----------------

The manager calls :meth:`NoteEvents.notify_note <pymodaq_data.h5modules.note_events.NoteEvents.notify_note>`. This
registry works as the ones of :ref:`saving_events_flow`: it is never instantiated and the listeners are called in the
thread of the sender.

* Every ``CustomApp`` is a listener. If its h5 file is open, it writes the note in the ``/RawData/Logger`` string array
  of the file (:meth:`~pymodaq_data.h5modules.saving.H5SaverLowLevel.add_note`): one JSON text per note, with the time
  inside. The seconds since the epoch (UTC) are added at the same index in the ``Logger_time`` array, used as its time
  axis. Every entry added with ``add_log`` gets its time in the same way. In an old file whose
  ``Logger`` has no such axis, the axis is created at the first entry, with ``NaN`` for the older entries. The listener only emits a Qt signal, so the note is written in the thread of the app even if it was sent from
  another thread. The choice of how to write is made at that moment: when the app has a running saver thread
  (``ExtensionWorker``) the note goes through the queue of that thread, so it never overlaps the writing of data,
  otherwise the app writes it itself. An app never opens or creates a file for a note, and a file only holds the
  notes typed while it was open.
* :class:`~pymodaq_gui.h5modules.notes_file.NotesFile` writes one JSON line per note, always, in the file
  ``notes_<YYYYMMDD>.jsonl`` of the folder of the day. This folder comes from
  :meth:`~pymodaq_gui.h5modules.saving.H5SaverBase.get_day_path`, the only place that knows how the saving folders
  are organised.
* Your own listener can be registered with ``NoteEvents.register(name, on_note)``.

From the code of an extension, ``CustomApp.log_note(text, tag='', author=None)`` does the same as the "Log note" button: it sends
the note to the registry, linked to the saving of the app if one is running and signed by the author of the session
(or by ``author`` if it is given).
