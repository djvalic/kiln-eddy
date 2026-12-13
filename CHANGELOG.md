# Changelog

## kiln-eddy 0.1.0 (unreleased)

- First version: a BTT Eddy or Eddy Duo on USB as the printer's probe and Z endstop on Kiln OS
  (plugin API 1.23), for the Elegoo Neptune 4 Max. Z homes on the Eddy, every print start taps
  the nozzle on the bed for Z=0 (three samples, median), meshes are rapid_scan sweeps.
- The setup wizard's probe step does the Eddy's calibrations: drive current, height map (paper
  test) and tap threshold, each saved with a Klipper restart and resumed after it.
- Calibration saved by SAVE_CONFIG (`probe_eddy_current btt_eddy`, `temperature_probe
  btt_eddy`) moves aside when the plugin is turned off and comes back when it is turned on.
- Moved out of Kiln OS's core (the Neptune's `eddy.cfg` and the wizard's Eddy steps), cleaned
  up for current Klipper: no `G28`, `SET_GCODE_OFFSET` or `Z_OFFSET_APPLY_PROBE` wrappers;
  `last_probe_position` instead of the deprecated `last_z_result`.
