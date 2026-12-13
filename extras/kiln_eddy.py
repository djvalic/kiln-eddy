# kiln-eddy: the BTT Eddy's probe step for Kiln OS's setup wizard
#
# Replaces the wizard's "probe" step (plugin API 1.23, register_step) with
# the Eddy's three calibrations, in Klipper's order (docs/Eddy_Probe.md):
#   current  LDC_CALIBRATE_DRIVE_CURRENT, the sensor about place_height
#            over the bed centre
#   height   PROBE_EDDY_CURRENT_CALIBRATE: the paper test, then the
#            probe's own moves
#   tap      PROBE_EDDY_CURRENT_TAP_CALIBRATE guess, refine, verify, the
#            nozzle at tap_nozzle_temp
# Klipper reads each result only at its start, so each one is saved and
# Klipper restarts (save_and_restart); the wizard then offers to go on and
# the step does the next missing part (PART=current|height|tap does one).
# A drive current equal to the one running needs no restart.
#
# Also tells the wizard when Z can't home (register_z_homeable): Z homes
# on the Eddy, which can't before its height calibration is saved.
#
# printer.kiln_eddy: chip, tap_nozzle_temp, tap_bed_temp, tap_samples,
# scan_speed (the plugin's macros read them).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging

PARTS = ("current", "height", "tap")
# ldc1612.py's DRIVECUR: the drive current with none saved
DEFAULT_CURRENT = 15
# The keys each part leaves in [probe_eddy_current <chip>]
PART_KEYS = (("current", 'reg_drive_current'), ("height", 'calibrate'),
             ("tap", 'tap_threshold'))


class KilnEddy:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.chip = config.get('chip', 'btt_eddy')
        self.section = 'probe_eddy_current ' + self.chip
        self.tap_nozzle_temp = config.getfloat('tap_nozzle_temp', 150.,
                                               minval=0.)
        self.tap_bed_temp = config.getfloat('tap_bed_temp', 60., minval=0.)
        self.tap_samples = config.getint('tap_samples', 3, minval=1,
                                         maxval=10)
        self.scan_speed = config.getfloat('scan_speed', 100., above=0.)
        self.setup = None
        # The wizard is [kiln_setup] (setup.cfg, before the plugins); not
        # there yet: at connect
        if not self._register():
            self.printer.register_event_handler("klippy:connect",
                                                self._register)
    def _register(self):
        setup = self.printer.lookup_object('kiln_setup', None)
        if setup is None or not hasattr(setup, 'register_step'):
            return False
        if setup.register_step("probe", "Eddy calibration", self._step,
                               replaces=True):
            setup.register_z_homeable(self._z_homeable)
            self.setup = setup
        return True
    def get_status(self, eventtime):
        return {'chip': self.chip, 'tap_nozzle_temp': self.tap_nozzle_temp,
                'tap_bed_temp': self.tap_bed_temp,
                'tap_samples': self.tap_samples,
                'scan_speed': self.scan_speed}
    # The wizard
    def _z_homeable(self):
        """False while Z homes on the Eddy and its height isn't saved"""
        s = self.setup
        pin = str(s.settings('stepper_z').get('endstop_pin', ''))
        if not pin.replace(' ', '').startswith('probe:'):
            return True
        return 'calibrate' in s.settings(self.section)
    def _step(self, params):
        s = self.setup
        part = str(params.get('PART', 'auto') or 'auto').lower()
        if part not in ('auto',) + PARTS:
            s.step_failed("PART is auto, current, height or tap")
        st, pend = s.settings(self.section), s.pending(self.section)
        running = int(st.get('reg_drive_current', DEFAULT_CURRENT))
        if part == 'auto':
            for p, key in PART_KEYS:
                if key in pend and not (p == "current"
                                        and int(pend[key]) == running):
                    # Done but not saved (Abort after the part, a Save
                    # skipped): save it and go on after the restart
                    s.save_and_restart("The %s calibration waits to be "
                                       "saved: saving, Klipper restarts"
                                       % (p,))
                if key not in st and key not in pend:
                    part = p
                    break
            else:
                s.result("calibrated: drive current %d, tap threshold %s"
                         % (running, st.get('tap_threshold')))
                s.step_done("Already calibrated: PART=current, height or "
                            "tap does one again")
                return
        placed = False
        if part == "current":
            placed = self._to_centre(s, 20.)
            s.status("Measuring the drive current", .2, "probing")
            s.run_gcode("LDC_CALIBRATE_DRIVE_CURRENT CHIP=%s" % (self.chip,))
            cur = s.pending(self.section).get('reg_drive_current')
            if cur is None:
                s.step_failed("LDC_CALIBRATE_DRIVE_CURRENT gave no result")
            s.result("drive current %s" % (cur,))
            if int(cur) != running or 'calibrate' in st \
                    or params.get('PART'):
                s.needs_save()
                s.save_and_restart("Drive current %s: saving, Klipper "
                                   "restarts, then the height calibration"
                                   % (cur,))
            part = "height"     # the same current: on with the nozzle placed
        if part == "height":
            if not placed:
                # A new calibration over an old one: home with it, 5 mm up
                self._to_centre(s, 5.)
            s.paper_test("PROBE_EDDY_CURRENT_CALIBRATE CHIP=%s"
                         % (self.chip,))
            if 'calibrate' not in s.pending(self.section):
                s.step_failed("The height calibration gave no result "
                              "(aborted, accepted without lowering the "
                              "nozzle, or no usable data: see the console)")
            s.run_gcode("G91\nG1 Z10 F600\nG90")
            s.result("height calibrated")
            s.needs_save()
            s.save_and_restart("Height calibrated: saving, Klipper restarts, "
                               "then the tap calibration")
        # tap
        if 'calibrate' not in st:
            s.step_failed("Calibrate the height first (PART=height)")
        self._to_centre(s, 10.)
        targets = {'heater_bed': self.tap_bed_temp}
        if self.tap_nozzle_temp:
            targets['extruder'] = self.tap_nozzle_temp
        s.heat_and_wait(targets, (.05, .3))
        for i, stage in enumerate(("guess", "refine", "verify")):
            s.status("Tap %s: the nozzle touches the bed (M112 stops the "
                     "printer if it doesn't stop)" % (stage,), .35 + .2 * i,
                     "probing")
            s.run_gcode("G90\nG1 Z5 F600\nM400")
            s.run_gcode("PROBE_EDDY_CURRENT_TAP_CALIBRATE TAP=%s" % (stage,))
        s.run_gcode("G90\nG1 Z10 F600\n"
                    "SET_HEATER_TEMPERATURE HEATER=extruder TARGET=0\n"
                    "SET_HEATER_TEMPERATURE HEATER=heater_bed TARGET=0")
        thr = s.pending(self.section).get('tap_threshold')
        if thr is None:
            s.step_failed("The tap calibration gave no threshold (see the "
                          "console)")
        s.result("tap threshold %s" % (thr,))
        s.needs_save()
        s.save_and_restart("Tap threshold %s: saving, Klipper restarts"
                           % (thr,))
    def _to_centre(self, s, z):
        """The nozzle over the calibration spot at Z z: homed when Z can
        home, else placed by hand (True)"""
        if s.z_homeable():
            s.home(z=True)
            x, y = s.centre_xy()
            s.run_gcode("G90\nG1 Z%.1f F600\nG1 X%.2f Y%.2f F6000"
                        % (z, x, y))
            return False
        logging.info("kiln_eddy: Z can't home yet, the nozzle is placed "
                     "by hand")
        s.place_nozzle()
        return True


def load_config(config):
    return KilnEddy(config)
