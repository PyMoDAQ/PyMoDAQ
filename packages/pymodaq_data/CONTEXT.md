# pymodaq_data: domain vocabulary

Vocabulary agreed in the design of the friendlier data objects (2026-10-24).

## Terms

- **DataWithAxes (DWA)**: one or more arrays of the same shape (the *channels*), plus their axes, units and metadata.
  Subclasses: `DataRaw` (from a detector), `DataCalculated` (computed), `DataFromRoi`.
- **Channel**: one array of a DWA, named by its *label* (`CH00`, ...). Get it with `dwa['CH00']`; when there is only one, use `dwa.array`
  (and `dwa.quantity` to get it with units).
- **Axis**: the coordinates of one array dimension, with a *label*, *units* and an *index* (which dimension it
  describes). It is identified by its label: `dwa.axis['wl']` (or `dwa.axis[1]` by index).
- **Navigation axis**: an axis that a scan steps along (`pos` in a 1D scan of spectra). It is written before `|` in the shape.
- **Signal axis**: an axis that is part of what the detector returns (`wl` of a spectrum). It is written after `|`.
- **Shape notation**: `(pos: 5 | wl: 10, t: 20)`: navigation axes on the left of `|`, signal axes on the right.
- **Dim** (`DataDim`): Data0D/1D/2D/ND, the dimensionality of the signal.
- **Distribution**: *uniform* (on a grid: each axis describes one dimension) or *spread* (scattered points:
  several navigation axes share one dimension). xarray can't hold spread data, which is one reason we borrow xarray's API
  rather than wrapping it.
- **Name / origin**: a DWA's own name, and the name of the module that produced it. Together they form the *full name*
  `origin/name`.
- **DataToExport (DTE)**: a collection of DWAs, for instance everything one grab or scan produced. It can be indexed by
  position, `name` or `origin/name`.
- **Axis repr**: `<Axis 'wl' [nm] (11 pts, 500 … 600, index 1)>`, same rules as the DWA (units in brackets only when
  there are some); `print(axis)` adds how it is stored (`linear, step 10` or `array`). `(descending)` or `(not sorted)`
  is added to the range when it is the case (`(not sorted)` shows the real min … max).
- **Summary**: the readable description of a DWA, shown by `print(dwa)`, in Jupyter and in the H5Browser. The *repr* is its
  one-line version.

## Selection vocabulary

- `inav` / `isig`: slice by index along the navigation or signal axes. `vnav` / `vsig`: the same by value as `sel`, `start:stop` being the points with `start <= value < stop`.
- Values given to `vsig`/`vnav`/`sel` are numbers (in the units of the axis), pint quantities or strings with a unit
  (`'512.5 nm'`, `'0.5125 um'`), converted to the units of the axis. A range of values is always read in ascending order
  whatever the direction of the axis (`None` = lowest or highest value, bounds in any order); the points keep the axis order.
- Spread data: the navigation axes share one dimension, so `inav`/`isel` slice all of them together; selecting by value
  along them is refused. The summary always says `uniform` or `spread` (the one-line repr only `spread`).
- `isel(label=i)`: select by index on a named axis. `sel(label=v)`: select by value (nearest point).
- Ranges in the call form: a tuple `(a, b)` (the points with `a <= value < b`, as for a slice or an ROI; `None` leaves an end open) or a `slice(a, b)`.
  A tuple is a range (`None` for an open end): `dwa.sel(pos=2, wl=(512, 535))`. A list of separate points (`isig[[1, 3]]`, `sel(wl=[512, 520])`...) is refused by all of them with a clear `NotImplementedError`.
- Named indexers (call and bracket forms are both available): `dwa.sel.wl[512:535]` by value and `dwa.isel.pos[1:3]` by index.
  A label that is not a valid Python name or clashes with an attribute: `dwa.sel['wave length', 512:535]`.
- `dwa[a:b]` is left as it is (slice of the channel list); it is not used for axis selection.
- All of these keep the name, origin, units, labels, errors and extra attributes. The result is derived data: any
  sliced data (`DataRaw`, `DataFromRoi`...) is a `DataCalculated`.

## Loading and browsing

- **Loading by name/origin**: `DataLoader.load_dwa_from_name_origin(name=None, origin=None)` returns one `DataWithAxes` (the search stops at the first match, in the order of the file tree, `NameError` if there is none: expected, other matches are not looked for) and `DataLoader.load_dte_from_name_origin(name=None, origin=None)` always returns a `DataToExport` (empty if nothing matches). Name and origin are optional (any) and the whole file is searched (recursively, from `where='/'`). Both use the generic `DataLoader.load_data_from_name_origin(..., all_matches=False)`.
- **Representation mode**: a way to organise the data of a file in the H5Browser tree or in `build_tree`: `hdf5` (the file hierarchy), `module`, and `concept` and `quantity` (ontology modes, only offered when some data are annotated). Modes are classes registered in `RepresentationModeFactory`.
- **Summary**: `DataSummary`, what a data holds (class, units, axes, shape). It is built from a loaded object (repr) or from the h5 attributes of a node without loading it (browser summary column and panel).
- **Navigation axes**: `nav_indexes` takes/returns indexes of dimensions only, `nav_labels` labels only (constructor: one or the other, not both; setters the same). `sig_labels` is read-only (the complement).
