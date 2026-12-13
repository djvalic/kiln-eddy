#!/usr/bin/env python3
"""kiln-eddy's plugin.cfg in Klipper itself: Kiln OS's Neptune 4 Max
printer.cfg with the plugin on (the probe slot takes it, the wizard has
its probe step, the old hook names are there), without the owner's
serial (Klipper asks for it), and with the Eddy's calibration in
printer.cfg's SAVE_CONFIG block: DISABLE_PLUGIN moves it aside and Klipper
starts on the stock probe, ENABLE_PLUGIN puts it back byte for byte
(plugin.json saved_sections).

usage: KILN_OS=<kiln-os checkout> test_plugin_load.py <path to klipper/klippy>
       (or KILN_TOOLS=<kiln-os>/tools KLIPPY_DIR=<klippy>, as Kiln OS's
       test_plugin_repos.sh runs it)
"""
import sys, os, json, inspect, tempfile, shutil
# Kiln OS checkout: KILN_OS, or the parent of KILN_TOOLS (set by Kiln OS's
# check_plugin.py and test_plugin_repos.sh); klippy: the argument or
# KLIPPY_DIR (check_plugin.py's name). Without them it fails, never skips.
KILN = os.environ.get("KILN_OS") or (os.environ.get("KILN_TOOLS") and os.path.dirname(
    os.path.abspath(os.environ["KILN_TOOLS"])))
KLIPPY = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("KLIPPY_DIR")
if not KILN or not KLIPPY or not os.path.isfile(os.path.join(KLIPPY, "klippy.py")):
    sys.exit("FAIL: needs a Kiln OS checkout (KILN_OS or KILN_TOOLS) and a klippy "
             "folder (argument or KLIPPY_DIR); got %r, %r" % (KILN, KLIPPY))
sys.argv = [sys.argv[0], KLIPPY]
sys.path.insert(0, os.path.join(KILN, "tools"))
import test_kiln_setup as k
src = inspect.getsource(k.stage).replace('"probe.eddy": false', '"probe.eddy": true').replace("d = os.path.join(user, pname)", "d = os.path.join(shipped, pname)")
exec(src, k.__dict__)
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
plug = ("kiln-eddy", json.load(open(D + "/plugin.json")), open(D + "/plugin.cfg").read(),
        {"kiln_eddy.py": open(D + "/extras/kiln_eddy.py").read()})
klippy_src = sys.argv[1]
tmp = tempfile.mkdtemp()
klippy = os.path.join(tmp, "klippy")
shutil.copytree(klippy_src, klippy, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
for fn in os.listdir(os.path.join(k.REPO, "klipper", "extras")):
    if fn.endswith(".py"):
        shutil.copy(os.path.join(k.REPO, "klipper", "extras", fn), os.path.join(klippy, "extras", fn))
sys.path.insert(0, os.path.join(k.REPO, "klipper", "extras"))
sys.path.insert(0, os.path.join(k.REPO, "buildroot", "board", "common"))
default = open(os.path.join(k.NEPTUNE, "printer.cfg")).read()
mine = ("[mcu eddy]\nserial: /dev/serial/by-id/usb-Klipper_rp2040_TEST-if00\n"
        "[probe_eddy_current btt_eddy]\nx_offset: -41.5\ny_offset: 26.5\n")
ok = True
# Kiln's Neptune printer.cfg, the owner's values where kiln-eddy.cfg would be
cfg = default.replace("[include /usr/share/kiln/klipper/kiln.cfg]",
                      "[include /usr/share/kiln/klipper/kiln.cfg]\n" + mine)
r, probe = k.stage(tmp, klippy, "eddy", cfg, plugins=[plug])
print("with serial:", r.get("ok"), r.get("error"), r.get("steps"), r.get("aliases"))
ok &= bool(r.get("ok")) and "probe" in r.get("steps", []) and "_PROBE_HOME_AND_MESH" in r.get("aliases", [])
ok &= "plugin kiln-eddy" in probe and "probe-stock.cfg" not in probe
r, probe = k.stage(tmp, klippy, "eddy2", default, plugins=[plug])
print("without:", r.get("ok"), r.get("error"))
ok &= not r.get("ok") and "serial" in str(r.get("error"))
# The calibration Klipper saved for the Eddy in printer.cfg's SAVE_CONFIG
# block (plugin.json saved_sections), then Kiln's own sections
BLOCK = """
#*# <---------------------- SAVE_CONFIG ---------------------->
#*# DO NOT EDIT THIS BLOCK OR BELOW. The contents are auto-generated.
#*#
#*# [probe_eddy_current btt_eddy]
#*# reg_drive_current = 15
#*# calibrate =
#*# \t0.050000:3328000.000,0.090000:3325500.000,0.130000:3323200.000,
#*# \t0.170000:3320800.000,0.210000:3318600.000,0.250000:3316300.000
#*# tap_threshold = 8400.000
#*#
#*# [temperature_probe btt_eddy]
#*# calibration_temp = 31.500000
#*#
#*# [extruder]
#*# control = pid
#*# pid_kp = 16.707
#*# pid_ki = 1.888
#*# pid_kd = 36.965
"""
saved = cfg.rstrip("\n") + "\n" + BLOCK
r, probe = k.stage(tmp, klippy, "byhand", saved.replace(mine, ""))
print("calibration saved, plugin gone:", r.get("ok"), r.get("error"))
ok &= not r.get("ok")
r, probe = k.stage(tmp, klippy, "saved", saved, plugins=[plug])
print("calibration saved, plugin on:", r.get("ok"), r.get("error"))
ok &= bool(r.get("ok"))
root = os.path.join(tmp, "saved")
pcfg = os.path.join(root, "home/klipper/printer_data/config/printer.cfg")
before = open(pcfg).read()
res, said = k.switch_plugin(root, "DISABLE_PLUGIN", "kiln-eddy")
after = open(pcfg).read()
# the owner's kiln-eddy.cfg lines are read only with the plugin on: as
# kiln-eddy.cfg they'd go with it; here in printer.cfg, out by hand
open(pcfg, "w").write(after.replace(mine, ""))
r, probe = k.load_root(klippy, root, pcfg)
print("DISABLE_PLUGIN:", res, said, r.get("ok"), r.get("error"))
ok &= (res == "ok" and bool(r.get("ok")) and "probe-stock.cfg" in probe
       and "btt_eddy" not in after.split("SAVE_CONFIG")[-1]
       and "#*# [extruder]" in after and "not a valid config section"
       not in str(r.get("error")))
open(pcfg, "w").write(after)
res, said = k.switch_plugin(root, "ENABLE_PLUGIN", "kiln-eddy")
again = open(pcfg).read()
r, probe = k.load_root(klippy, root, pcfg)
print("ENABLE_PLUGIN:", res, said, r.get("ok"), r.get("error"))
ok &= res == "ok" and bool(r.get("ok")) and again == before
shutil.rmtree(tmp)
print("ALL OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
