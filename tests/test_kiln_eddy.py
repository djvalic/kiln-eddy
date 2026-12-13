#!/usr/bin/env python3
"""kiln-eddy's wizard step on Kiln OS's stub printer (the setup wizard
tests' NeptuneRig, tools/test_kiln_setup.py of a Kiln OS checkout at
plugin API 1.23 or later).

usage: KILN_OS=<kiln-os checkout> test_kiln_eddy.py <path to klipper/klippy>
       (or KILN_TOOLS=<kiln-os>/tools KLIPPY_DIR=<klippy>, as Kiln OS's
       test_plugin_repos.sh runs it)

The first calibration with the nozzle placed by hand and the paper test,
Save and restart, resumed into the tap, everything calibrated, the Z gate
in the self-check, a new drive current saved before the height.
"""
import sys, os, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__))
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
t = k.t
spec = importlib.util.spec_from_file_location("kiln_eddy", os.path.join(HERE, "..", "extras", "kiln_eddy.py"))
ke = importlib.util.module_from_spec(spec); spec.loader.exec_module(ke)
SEC = 'probe_eddy_current btt_eddy'
class Cfg:
    def __init__(s, p): s.p = p
    def get_printer(s): return s.p
    def get(s, n, d=None): return d
    def getfloat(s, n, d=None, **kw): return d
    def getint(s, n, d=None, **kw): return d
def rig(settings=None, variables=None):
    r = k.NeptuneRig(variables=variables)
    r.cf.settings[SEC] = dict(settings or {})
    r.printer.objects["kiln_setup"] = r.mod
    r.eddy = ke.KilnEddy(Cfg(r.printer))
    r.mod._kiln_connect()
    h = r.gcode.handlers
    h['LDC_CALIBRATE_DRIVE_CURRENT'] = lambda l: r.cf.set(SEC, 'reg_drive_current', r.cur)
    def paper(l):
        r.mp.active = True
    h['PROBE_EDDY_CURRENT_CALIBRATE'] = paper
    def acc(l):
        r.mp.active = False
        r.cf.set(SEC, 'calibrate', '0.05:1,...')
    h['ACCEPT'] = acc
    def tap(l):
        if l.endswith('verify'): r.cf.set(SEC, 'tap_threshold', '8400')
    h['PROBE_EDDY_CURRENT_TAP_CALIBRATE'] = tap
    h['RESTART'] = lambda l: None
    r.cur = 15
    return r
ok = True
# 1. first run: place nozzle, current same -> height, paper test, save+restart
r = rig()
def first(r):
    r.gc("SETUP_WIZARD_STEP STEP=probe")
    r.wait_prompt("place_nozzle"); r.api(action="accept")
    r.wait_prompt("paper_test"); r.api(action="adjust", delta=-1.)
    r.react.pause(r.react.monotonic()+.2); r.api(action="accept")
    return r.wait_state(("done","failed"))
st = r.run(first)
print("first:", st['state'], st['message'], r.saved().get('resume'), r.lines("LDC"), r.lines("SAVE_CONFIG"))
ok &= st['state'] == 'done' and r.saved().get('resume', {}).get('step') == 'probe'
# 2. after restart: calibrate saved; resume -> tap
vars2 = dict(r.sv.allVariables)
r2 = rig({'calibrate': '0.05:1,...', 'reg_drive_current': '15'}, vars2)
def second(r):
    r.mod._handle_ready(); r.react.pause(r.react.monotonic()+.1)
    s1 = r.status()
    r.api(action="accept")
    return s1, r.wait_state(("done","failed"), timeout=60)
s1, st = r2.run(second)
print("resume:", s1['prompt'], st['state'], st['message'], r2.lines("PROBE_EDDY_CURRENT_TAP"), [l for l in r2.lines("SET_HEATER")])
ok &= s1['prompt'] == 'resume' and st['state'] == 'done' and len(r2.lines("PROBE_EDDY_CURRENT_TAP")) == 3
# 3. all calibrated
r3 = rig({'calibrate': 'x', 'reg_drive_current': '15', 'tap_threshold': '8412.391'})
st = r3.run(lambda r: (r.gc("SETUP_WIZARD_STEP STEP=probe"), r.wait_state(("done","failed")))[1])
print("all:", st['state'], st['message'], st['results'].get('probe'))
ok &= st['state'] == 'done' and 'Already' in st['message']
# 4. z gate: selfcheck G28 X Y when uncalibrated
r4 = rig()
st = r4.run(lambda r: (r.gc("SETUP_WIZARD_STEP STEP=selfcheck"), r.wait_state(("done","failed")))[1])
print("selfcheck:", r4.lines("G28"))
ok &= r4.lines("G28") == ["G28 X Y"]
# 5. new drive current -> save+restart before height
r5 = rig(); r5.cur = 22
def cur(r):
    r.gc("SETUP_WIZARD_STEP STEP=probe"); r.wait_prompt("place_nozzle"); r.api(action="accept")
    return r.wait_state(("done","failed"))
st = r5.run(cur)
print("current:", st['state'], st['message'], r5.lines("PROBE_EDDY_CURRENT_CALIBRATE"), r5.lines("SAVE_CONFIG"))
ok &= st['state'] == 'done' and not r5.lines("PROBE_EDDY_CURRENT_CALIBRATE") and bool(r5.lines("SAVE_CONFIG"))
print("ALL OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
