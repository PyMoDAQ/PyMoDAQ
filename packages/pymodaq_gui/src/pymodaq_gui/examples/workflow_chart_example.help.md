# Workflow chart example

This application shows how a run can wait for initializations (here two calibrations) and how its actions follow
the state of the workflow. A timer stands for the instrument: nothing is acquired for real.

## Typical workflow

1. Click **Dark calibration** (moon icon). The status bar shows *Dark calibration: initializing…* for a while.
2. Click **Wavelength calibration**: it is enabled once the dark calibration is done, as it requires it.
3. Once both are done, the status bar shows *Idle* with a green LED and **Start** is enabled.
4. Click **Start**: each step moves then acquires (*Running: moving*, *Running: acquiring*), and is listed in the
   *Log* panel. **Pause** and **Stop** work as usual; at the end the run goes back to *Idle*, still calibrated.

## Good to know

- No calibration can be started during a run.
- Clicking a calibration again redoes it. A new dark calibration makes the wavelength one to be done again.
- Check **Calibration fails** to see a failure: the calibration fails (orange LED, *Not ready: dark
  calibration failed (the lamp did not light)*, Start disabled; click it again to retry).
- Check also **Keep previous on failure**: a calibration done again that fails keeps the previous one. Start stays
  enabled, with a yellow LED and *Ready, dark calibration: last attempt failed (…)*.
- Changing the **Gain** loses the dark calibration, and so the wavelength one.
- The code is in `pymodaq_gui/examples/workflow_chart_example.py`; see the *Workflow actions* section of the
  CustomApp documentation.
