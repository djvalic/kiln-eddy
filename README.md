# kiln-eddy

A BTT Eddy or Eddy Duo on USB (RP2040 + LDC1612) as the printer's probe
and Z endstop on Kiln OS: Z homes on the Eddy, every print start taps the
nozzle on the bed for Z=0, meshes are rapid_scan sweeps, and the setup
wizard's probe step does the Eddy's calibrations.

Status: 0.1.0, not released, not yet run on a printer. Needs Kiln OS with
plugin API 1.23 (probe plugins, wizard steps from plugins). Printers: the
Elegoo Neptune 4 Max (`elegoo,neptune4max`). USB only; the Eddy over CAN
is not supported.

## What it does

- `"provides": ["probe"]`: with the plugin on, Kiln's probe slot
  (`probe-active.cfg`) leaves Kiln's stock probe out and this plugin's
  `plugin.cfg` is the probe. Off again, the stock probe comes back at the
  next Klipper start.
- `"hardware": {"requires": ["probe.eddy"]}`: Kiln OS turns the plugin
  down when no Klipper RP2040 is on USB at boot (an Eddy flashed with
  Klipper shows up as `1d50:614e`, product `rp2040`; any Klipper RP2040
  matches, so the check is a hint, not proof).
- The probe hooks Kiln's `PRINT_START` calls:
  - `KILN_PROBE_PRINT_START`: nothing.
  - `KILN_PROBE_HOME_AND_MESH BED_MESH=adaptive|full|none|<profile>`: `G28`
    (Z homes on the Eddy), a tap at the mesh's zero reference with the
    nozzle at 150 C (`PROBE METHOD=tap SAMPLES=3 SAMPLES_TOLERANCE=0.02
    SAMPLES_TOLERANCE_RETRIES=3`, then `SET_KINEMATIC_POSITION` from
    `printer.probe.last_probe_position.z`), then the mesh.
  - Kiln writes the old names (`_PROBE_PRINT_START_BEGIN`,
    `_PROBE_HOME_AND_MESH`) as aliases, so a `printer.cfg` from Neptune OS
    that calls them keeps working.
- The wizard's probe step (`extras/kiln_eddy.py`, `register_step("probe",
  ..., replaces=True)`): drive current, height (paper test), tap
  threshold, each saved with a Klipper restart, then the wizard offers to
  go on. `PART=current|height|tap` does one part again. While the height
  isn't saved, the wizard knows Z can't home (`register_z_homeable`).
- The Z offset step saves its result as the tap's own offset
  (`Z_OFFSET_APPLY_PROBE METHOD=tap`, `tap_z_offset`, written at Save).

Left out on purpose, compared with the Eddy config Neptune OS and Kiln OS
had before: no `G28` wrapper (Klipper homes Z on the Eddy by itself), no
global `SET_GCODE_OFFSET` or `Z_OFFSET_APPLY_PROBE` wrappers, no
`nvm_offset` variable, no `SCREWS_LIVE` (it may come back as its own
plugin).

## Settings

`[kiln_eddy]` (`printer.kiln_eddy`), all optional:

| Option | Default | What |
|---|---|---|
| `chip` | `btt_eddy` | the `[probe_eddy_current]` name |
| `tap_nozzle_temp` | 150 | nozzle temperature for a tap |
| `tap_bed_temp` | 60 | bed temperature for the tap calibration |
| `tap_samples` | 3 | taps per print start |
| `scan_speed` | 100 | rapid_scan speed, mm/s |

Yours to set, in `/home/klipper/printer_data/config/kiln-eddy.cfg`
(`plugin.cfg` includes it last, so its values win, and only while the
plugin is on; without it Klipper stops asking for the serial):

```
[mcu eddy]
serial: /dev/serial/by-id/usb-Klipper_rp2040_<yours>-if00

[probe_eddy_current btt_eddy]
x_offset: <coil X from the nozzle>
y_offset: <coil Y from the nozzle>

[bed_mesh]
mesh_min: <reachable with your offsets>
mesh_max: <reachable with your offsets>
```

## Calibrated values

The sections keep their names (`[probe_eddy_current btt_eddy]`,
`[temperature_probe btt_eddy]`), so a `printer.cfg` SAVE_CONFIG block
from before (`#*# [probe_eddy_current btt_eddy]` with `reg_drive_current`,
`calibrate`, `tap_threshold`, and `calibration_temp`/`drift_calibration`)
stays valid and the wizard sees those parts as done.

`plugin.json` lists those two sections as the plugin's own
(`"saved_sections"`, plugin API 1.23). Without the plugin nothing reads
them and Klipper wouldn't start, so turning the plugin off
(`DISABLE_PLUGIN` or `REMOVE_PLUGIN`) moves them out of `printer.cfg`'s
SAVE_CONFIG block into `.kiln-saved/kiln-eddy.cfg` in the config folder
(the first time with a copy of `printer.cfg` as it was), and
`ENABLE_PLUGIN NAME=kiln-eddy` puts them back. If `printer.cfg` has them
again by then (calibrated again), those are kept and the old copy stays.
Kiln OS refuses the switch while Klipper has SAVE_CONFIG changes not
saved yet: `SAVE_CONFIG` or `RESTART` first.

A tap threshold saved before Klipper's 2026-05-01 tap change must be
calibrated again (`SETUP_WIZARD_STEP STEP=probe PART=tap`).

## Tests

```
KILN_OS=<kiln-os checkout> tests/test_kiln_eddy.py <klipper>/klippy
KILN_OS=<kiln-os checkout> tests/test_plugin_load.py <klipper>/klippy
```

Kiln OS's `tools/check_plugin.py` and `tools/test_plugin_repos.sh` run them
with `KILN_TOOLS` and `KLIPPY_DIR` set instead; without a Kiln OS checkout
or a klippy folder they fail rather than skip.

The first runs the probe step on the wizard tests' stub printer; the
second loads `plugin.cfg` in Klipper with Kiln OS's Neptune 4 Max config,
and checks that with the calibration in the SAVE_CONFIG block, the plugin
turned off starts on the stock probe and turned on again has its
calibration back byte for byte.
