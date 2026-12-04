#!/usr/bin/env python3
"""
ColonyScope full-plate scan, version 9: "map once, scan fast", with tiles lined
up by their overlapping cells when stitching.

STEP 1, once (and again only if the plate holder or stage is changed):
  python3 plate_scan.py --make-map
  Autofocuses 19 spots in every well (centre + rings of 6 at 8, 14 and 15.5 mm)
  and saves the shape of the plate surface to ~/scans/focus_map.json.
  Takes about 9 min for the whole plate.
  Use a plate with plenty of stained cells everywhere (a dense control plate is
  ideal): spots with nothing on them can't be focused and are skipped.

STEP 2, every scan:
  python3 plate_scan.py                 # all 6 wells
  python3 plate_scan.py --wells FR      # one well
  For each well it does ONE quick focus check at the centre to find how far
  this plate sits above/below the map (plates differ a little), then takes
  every photo at the height the map gives, with no focusing in between.
  After each well it checks every photo for blur and re-shoots only the
  blurry ones (with a quick re-focus), so misses are fixed straight away.

Other options:
  --z 19.6            rough focus height to start from (default: from the focus map)
  --rotate 180        turn the stitched pictures (default 180; camera is turned 180)
  --calibrate         re-measure the camera first (after the camera was moved/turned)
  --af-every 10       also re-focus every 10th photo (slower; only if a plate is very wavy)
  --no-recheck        skip the blur check / re-shoots
  --no-af             no focusing at all, every photo at --z
  --focus-once        one autofocus at the first well centre, everything at that height
  --stitch-only FOLDER   re-stitch an earlier scan (works on v8 scans too)
  --no-align          stitch by stage positions only (the old way)
  --radius 19         mm around each well centre to photograph (default 19)
Ctrl+C stops the scan and still stitches the photos taken so far.

Output: one file, <out>/<date>_<time>_<name>.clonescan (see analysis/clonescan.py).
  The photos go into a folder first and are packed into the file when the scan
  ends (also when it is stopped early). --keep-folder leaves them as a folder.

Why it is faster than v7: v7 spent most of its time focusing (5 full focus
searches per well plus a re-focus every 5 photos). v8 does that work once in
the map, focuses once per well, and saves photos in the background while the
stage is already moving to the next spot.

2026-11-30 (focus fix, after BR/FR/ML came out soft):
- Focus spots vote. No more "must be within 0.2 mm of the last well": that threw
  away BR's and FR's real focus (the right-hand wells sit ~0.45 mm higher). The
  plane most spots agree with (within 80 um) wins; spots off it are dropped.
- Curved surface only with 7+ agreeing spots including 3 of the 4 rim spots;
  otherwise a flat tilted plane (ML had 3 corners missing on one side).
- Blur score = cell edges / coarse contrast (was / medium detail, which rated very
  blurry photos about as sharp as good ones). Yardstick = the score of an in-focus
  photo at the well's own focus spots, so a well that's soft all over is caught
  (was: 70% of the well's own average).
- Re-shoots: no 10% cap; each searches wider (+-0.5 mm, further if needed) when
  focus isn't close by. Over 20% soft: the well's focus is measured again first.

2026-12-04 (Redo wells):
- --resume <scan> --redo BL,FR: image just those wells (again, or for the first
  time); every other finished well is copied from <scan>. Saved as a new
  '<plate>-redo' scan; the original is only read.

2026-12-04 (Resume a stopped scan):
- --resume <stopped scan>: wells that have all their photos are copied from the
  stopped scan; the rest (starting with the one that was cut off, from its start)
  are scanned. Saved as a new '<plate>-continued' scan; the stopped one is only read.
- scan_info.json keeps the settings (argv) and photos per well, so the scanner
  page can offer Resume / Start again with the same settings.

2026-12-04 (camera stopped mid-scan: "Camera frontend has timed out"):
- Every photo is taken with a time limit. If the camera sends nothing for 8 s it is
  restarted (stop/start, then fully reopened if that doesn't help) with the same
  locked exposure and colour, and the photo is taken again. After 3 failed
  restarts in a row the scan stops with a message to check the ribbon cable.

2026-12-02 afternoon (FR focused on dust under the plate; scan took 96 min):
- First spot of each well: one +-0.8 mm sweep; if a clear peak sits a layer
  (>0.4 mm) above the strongest, that one is taken (cells sit above the plate's
  underside, dust/scratches ~0.7 mm below).
- Each well starts from the last well in the same column (L/R): the right-hand
  wells sit ~0.6 mm higher.
- Focus spots that split into two layers >0.4 mm apart: the lower layer is dropped.
- Re-shoots off by default in the app (tick "Re-shoot blurry photos" to use them).

2026-12-02 (speed fix: the 30 Nov evening scan took 124 min instead of 47):
- Re-shoots stop when they aren't helping: checked every 8 tries; if fewer than
  2 of the last 8 came out clearly sharper (+20%), the rest are kept as they are.
- Re-measure only when re-shoots find focus consistently off the map (>25 um),
  and if the new map comes out the same as the old one it isn't used.
- Wide focus search only when the small one shows focus is further away (not on
  empty spots), one +-0.6 mm window (first well of a plate: up to 3).
- GRBL silent with no ok: ask its state; paused -> resume; alive -> soft reset
  (keeps position) and send the line again, no re-homing. Waits 8 s, not 90.
- Log prints the sharpness yardstick for each well.

Version 9 (2026-11-23):
- Z slack allowance raised from 0.05 to 0.25 mm. Every Z move now finishes by
  coming UP from 0.25 mm below, so the Z screw's slack can't leave photos a bit
  too low after the height goes down between rows (the banded blur in v8).
- Up to 25% of a well can be re-shot (was 10%).
- Stitching: each photo is lined up with its neighbours using the cells in the
  10% overlap, all corrections are solved together, and seams are blended.

Version 14 (2026-11-24): scan only, stitch later.
- No stitching on the Pi (use --stitch if you want it there anyway). Each scan
  folder gets its own copy of calibration.json, flat.npy, camera.json,
  focus_map.json and a scan_info.json, so it can be stitched anywhere with
  stitch_scan.py (on the laptop, much faster than the Pi).
- 5 focus check points per well (centre + 4 of the map's 14 mm ring); --check-points 7
  for the old 7.
- Re-shoots capped at 10% of a well (--reshoot-max 0.25 for the old cap).
- Well centres: if ~/scans/well_offsets.json exists (the stitching script
  suggests one), the well centres are corrected with it and the default scan
  radius drops from 19 to 18 mm (fewer photos).

Version 13 (2026-11-23):
- Tilt check re-measures 7 of the focus MAP'S OWN spots in each well (centre +
  6 around it) and compares each with what the map found at that very spot,
  so an odd spot (thick colony, debris) fools the map and the check equally and
  cancels out. A point that disagrees with the rest by more than 25 um is
  thrown out before fitting, so one bad reading can't tilt the whole well.
- Map has an extra ring at 15.5 mm (19 spots per well), so the edge of the well
  isn't guessed. Remake the map once with --make-map.
- Blur check also re-shoots edge photos that are at least 40% inside the well.
- Run without --settle: 0.3 s is the default (0.1 s smears photos).

Version 12 (2026-11-23):
- Z slack allowance 0.5 mm (was 0.25): Z now lands within a few um every time.
- Per-well tilt check: 5 quick focus points (centre + 4 at 11 mm) measure how
  high AND how tilted this plate sits compared with the map (a plate reloaded
  in the clip can sit at a slightly different tilt), and every photo's height
  is corrected for both. Replaces the single centre check.
- Blur check / re-shoots only for photos inside the well, never on the rim.
- --z is optional: the start height now comes from the focus map.
- --rotate (default 180, because the camera was turned 180 degrees): turns the
  stitched pictures so they match the plate's real orientation.

Version 11 (2026-11-23): --focus-once test mode: one autofocus at the first
well centre, then every photo at that same height (no map, no re-focusing,
no blur check). Prints how long each part took (homing, focus, photos,
stitching) so the time can be compared with the other modes.

Version 10 (2026-11-23): scans a 19 mm radius around each well centre (was
17.4 mm, the well itself) so the whole rim is in the picture even when the
plate sits 1-2 mm off in the holder. Change with --radius.
"""
import argparse
import json
import shutil
import math
import os
import queue
from concurrent.futures import ThreadPoolExecutor
import re
import signal
import sys
import threading
import time

import cv2
import numpy as np
import serial
from picamera2 import Picamera2

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "analysis"))
import clonescan  # noqa: E402  (shared with the laptop app: the .clonescan file format)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import resume as resume_mod  # noqa: E402  (stopped scans: Resume / Start again)


# ---------------------------------------------------------------- ColonyScope colour setup
# Shared by the calibrate, live and scan scripts (same code in each file).
# The camera's own lens-shading correction is switched off ("neutral" tuning),
# white balance + exposure are locked to the values measured by
# flatfield_calibrate.py, and the pink corners are removed in
# software by dividing every image by a flat-field image of the blank light pad.
SCANS_DIR = os.path.expanduser("~/scans")
CAMERA_FILE = os.path.join(SCANS_DIR, "camera.json")
FLAT_NPY = os.path.join(SCANS_DIR, "flat.npy")
BG_LEVEL = 225.0                     # corrected background brightness (0-255)


def neutral_tuning():
    """Stock IMX219 tuning with the built-in lens-shading correction switched off."""
    import glob
    pi5 = "Raspberry Pi 5" in open("/proc/device-tree/model").read()
    src = glob.glob("/usr/share/libcamera/ipa/rpi/" + ("pisp" if pi5 else "vc4")
                    + "/imx219.json")[0]
    with open(src) as f:
        t = json.load(f)
    for a in t["algorithms"]:
        if "rpi.alsc" in a:
            al = a["rpi.alsc"]
            al["n_iter"] = 0
            al["luminance_strength"] = 0.0
            al.pop("calibrations_Cr", None)
            al.pop("calibrations_Cb", None)
    return t


def open_camera():
    return Picamera2(tuning=neutral_tuning())


def load_camera_settings():
    try:
        with open(CAMERA_FILE) as f:
            return json.load(f)
    except Exception:
        return None


def apply_camera_settings(cam, s):
    """Lock exposure and white balance to the calibrated values."""
    cam.set_controls({"AeEnable": False, "AwbEnable": False,
                      "ExposureTime": int(s["ExposureTime"]),
                      "AnalogueGain": float(s["AnalogueGain"]),
                      "ColourGains": tuple(float(v) for v in s["ColourGains"])})


class FlatField:
    """Divides images by the flat-field so the background is even and white."""

    def __init__(self):
        self.flat = None
        if os.path.exists(FLAT_NPY):
            self.flat = np.load(FLAT_NPY).astype(np.float32)
        self._gain = {}

    def gain(self, w, h):
        if (w, h) not in self._gain:
            f = cv2.resize(self.flat, (w, h), interpolation=cv2.INTER_AREA)
            self._gain[(w, h)] = BG_LEVEL / np.maximum(f, 1.0)
        return self._gain[(w, h)]

    def apply(self, img):
        if self.flat is None:
            return img
        g = self.gain(img.shape[1], img.shape[0])
        return np.clip(img.astype(np.float32) * g, 0, 255).astype(np.uint8)

PORT = "/dev/ttyACM0"
SIZE = (1640, 1232)                    # photo size (use --full for 3280x2464)
SCANS = os.path.expanduser("~/scans")
CALIB_FILE = os.path.join(SCANS, "calibration.json")
MAP_FILE = os.path.join(SCANS, "focus_map.json")
WELLS = {  # mm from home, as the jog tool shows (X "left", Y "towards")
    "BL": (66.0, 42.3), "BR": (66.0, 81.4),
    "ML": (105.1, 42.3), "MR": (105.1, 81.4),
    "FL": (144.2, 42.3), "FR": (144.2, 81.4),
}
WELL_OFFSETS = {}                      # filled from well_offsets.json, mm
ORDER = ["BL", "BR", "MR", "ML", "FL", "FR"]   # snake through the plate
WELL_RADIUS = 17.4
WELL_MAX = 6000                        # longest side of each well stitch, px
PLATE_MAX = 8000                       # longest side of the plate stitch, px
Z_DEFAULT = 18.0                       # usual focus height, mm up from home
Z_LIMIT = 28.0                         # never go above this (soft limit 30 minus pull-off)
Z_FEED = 200                           # mm/min for focus moves
BACKLASH = 0.50                        # mm: Z always finishes moving upwards from this far below
TILT_R = 11.0                          # mm from the well centre for the 4 tilt-check points
TILT_MAX = 0.02                        # mm per mm: ignore tilt fits steeper than this (20 um/mm)
CHECK = ThreadPoolExecutor(max_workers=1)  # photo sharpness checks while the stage moves on
LAYER_GAP_MM = 0.40                    # focus spots this far apart in height: two layers
SPOT_AGREE_MM = 0.08                   # focus spots further than this from the well's surface are dropped
WIDE_HALF = 0.60                       # mm either side of the guess for a wide focus search
MAX_RECOVER = 5                        # GRBL restarts/alarms a scan re-homes after before giving up
OUTPUT_ROTATE = 180                    # degrees; camera was turned 180 on 2026-11-23
MAP_SPOTS = [(0.0, 0.0)] + [                 # centre, inner ring (8 mm), outer ring (14 mm)
    (round(r * math.cos(math.radians(a)), 1), round(r * math.sin(math.radians(a)), 1))
    for r, a0 in ((8.0, 0), (14.0, 30), (15.5, 0)) for a in range(a0, a0 + 360, 60)]
DARK_LEVEL = 205                       # smoothed pixel darker than this = stained stuff
CONTENT_MIN = 0.01                     # >1% such pixels: tile has something to judge focus on
BLUR_RATIO = 0.70                      # sharpness below 70% of the well's typical = blurry
SHARP_RATIO = 0.65                     # ... or below 65% of the well's in-focus spots = blurry
REMEASURE_FRAC = 0.20                  # more than this share of a well soft: measure its focus again
OUTLIER_UM = 0.025                     # check point this far off the others is thrown out
RESHOOT_MAX = 1.0                      # share of a well's photos that may be re-shot (1.0 = all)
RESHOOT_SAMPLE = 8                     # re-shoots tried before deciding whether to go on
OFFSETS_FILE = os.path.join(SCANS, "well_offsets.json")
_FLAT = None


# ---------------------------------------------------------------- machine settings
# Values that differ between Clonetron builds can be overridden in a settings
# file, so another lab edits one file instead of this script. The file is
# ~/clonetron.json (or the path in the CLONETRON_CONFIG environment variable).
# Anything left out keeps the default above. See config/clonetron.example.json.
SETTINGS_FILE = os.environ.get("CLONETRON_CONFIG",
                               os.path.expanduser("~/clonetron.json"))


def load_settings(path=SETTINGS_FILE):
    global PORT, WELLS, ORDER, WELL_RADIUS, Z_DEFAULT, Z_LIMIT, BACKLASH, OUTPUT_ROTATE
    if not os.path.exists(path):
        return
    try:
        with open(path) as f:
            cfg = json.load(f)
    except Exception as e:
        print(f"(couldn't read settings file {path}: {e}; using built-in defaults)")
        return
    PORT = cfg.get("serial_port", PORT)
    if "wells_mm" in cfg:
        WELLS = {k: (float(v[0]), float(v[1])) for k, v in cfg["wells_mm"].items()}
    ORDER = cfg.get("scan_order", ORDER)
    WELL_RADIUS = float(cfg.get("well_radius_mm", WELL_RADIUS))
    Z_DEFAULT = float(cfg.get("z_default_mm", Z_DEFAULT))
    Z_LIMIT = float(cfg.get("z_limit_mm", Z_LIMIT))
    BACKLASH = float(cfg.get("z_backlash_mm", BACKLASH))
    OUTPUT_ROTATE = int(cfg.get("output_rotate_deg", OUTPUT_ROTATE))
    print(f"Settings loaded from {path}")


load_settings()


def even_out(img):
    global _FLAT
    if _FLAT is None:
        _FLAT = FlatField()
    return _FLAT.apply(img)


# ---------------------------------------------------------------- GRBL
def open_grbl():
    s = serial.Serial(PORT, 115200, timeout=0.1)
    time.sleep(2)
    s.reset_input_buffer()
    return s


class GrblStopped(RuntimeError):
    """GRBL restarted or went into alarm mid-run: the scan re-homes and carries on."""


def grbl_status(s, wait=1.0):
    """GRBL's one-word state ('Idle', 'Run', 'Hold:0', 'Alarm'...) or None if silent.
    '?' is answered straight away even when GRBL is stuck on a half-received line."""
    s.write(b"?")
    buf, t = "", time.time()
    while time.time() - t < wait:
        buf += s.read(s.in_waiting or 1).decode(errors="ignore")
        m = re.search(r"<([\w:]+)[|,]", buf)
        if m:
            return m.group(1)
    return None


def send(s, line, timeout=None, retry=True):
    """Send one line and wait for GRBL's ok.

    If no ok comes (it happened mid-scan, 2026-11-30, about once an hour: GRBL alive
    but silent, most likely a command garbled by electrical noise), ask GRBL what
    state it is in. Paused ('Hold') -> resume. Otherwise alive -> a soft reset clears
    the half-received line (GRBL keeps its position when reset while standing
    still, so no re-homing) and the line is sent again. Only if that fails, or GRBL
    is in ALARM or says nothing, is GrblStopped raised (-> re-home and carry on)."""
    homing = line.startswith("$H")
    timeout = timeout or (240 if homing else 8)
    s.write((line + "\n").encode())
    buf, t = "", time.time()
    while True:
        while time.time() - t < timeout:
            buf += s.read(s.in_waiting or 1).decode(errors="ignore")
            if "Grbl " in buf:                     # its start-up message: it has just reset
                raise GrblStopped(f"{line} -> GRBL restarted (said: {' '.join(buf.split())[-80:]})")
            if "ok" in buf:
                return
            if "ALARM" in buf:
                raise GrblStopped(f"{line} -> {buf.strip()}")
            if "error" in buf:
                raise RuntimeError(f"{line} -> {buf.strip()}")
        st = None if homing else grbl_status(s)
        if st and st.startswith("Hold"):           # paused itself (Hold pin noise?): go on
            print(f"  (GRBL paused itself during '{line}'; resumed)", flush=True)
            s.write(b"~")
            t = time.time()
            continue
        break
    said = " ".join(buf.split())[-80:] or "nothing"
    if st and not st.startswith("Alarm") and retry:
        s.write(b"\x18")                           # clear the half-received line
        time.sleep(2.0)
        s.reset_input_buffer()
        st2 = grbl_status(s)
        if st2 and st2.startswith("Idle"):
            print(f"  (GRBL missed '{line}' [state {st}, said {said}]; cleared and resent it, "
                  f"no re-homing needed)", flush=True)
            _zpos[0] = None                        # make the next Z move a full one
            return send(s, line, retry=False)
        st = f"{st}, then {st2 or 'silent'} after a reset"
    raise GrblStopped(f"{line} -> no reply in {timeout:.0f} s (GRBL state: {st or 'no answer'}; "
                      f"it said: {said})")


def recover(s, home):
    """After a GRBL restart/alarm: reset, home again (machine coordinates come back
    the same, since homing defines them), and check we're where we were."""
    s.write(b"\x18")                              # soft reset: clean state
    time.sleep(2.0)
    s.reset_input_buffer()
    send(s, "$H")
    hx, hy, hz = position(s)
    send(s, "G21")
    _xy[0] = _xy[1] = None                         # forget where we were: next moves are full
    _zpos[0] = None
    off = max(abs(hx - home[0]), abs(hy - home[1]), abs(hz - home[2]))
    print(f"  re-homed (home differs by {1000 * off:.0f} um)", flush=True)


def grbl_z_top(s, margin=0.3):
    """Highest Z above home that GRBL's soft limits allow ($132 travel - $27 pull-off,
    less a margin). A move above it stops the stage with an alarm (2026-11-27)."""
    s.reset_input_buffer()
    s.write(b"$$\n")
    buf, t = "", time.time()
    while time.time() - t < 3 and "ok" not in buf:
        buf += s.read(s.in_waiting or 1).decode(errors="ignore")
    travel = re.search(r"\$132=([\d.]+)", buf)
    pull = re.search(r"\$27=([\d.]+)", buf)
    if not travel:
        return None
    return float(travel.group(1)) - (float(pull.group(1)) if pull else 1.0) - margin


def position(s):
    """Wait until the stage has stopped, return machine X, Y, Z."""
    for _ in range(1200):
        s.write(b"?")
        time.sleep(0.05)
        r = s.read(s.in_waiting or 1).decode(errors="ignore")
        m = re.search(r"<(\w+)[|:].*?MPos:(-?[\d.]+),(-?[\d.]+),(-?[\d.]+)", r)
        if m and m.group(1) == "Idle":
            return tuple(float(v) for v in m.groups()[1:])
        if m and m.group(1) == "Alarm":
            pn = re.search(r"Pn:([XYZ]+)", r)
            raise GrblStopped(
                "the stage stopped with an ALARM"
                + (f": the {' and '.join(pn.group(1))} endstop switch is pressed. Is the stage "
                   f"against it, or is that switch's wire loose?" if pn else
                   ". An endstop switch flickered during a move (loose wire or electrical "
                   "noise). Check the switch wires, then home the stage again."))
    raise RuntimeError("stage did not become idle")


XY_OVERSHOOT = [0.5]                   # mm; set from the measured slack after calibration
_xy = [None, None]


def move(s, x, y, feed):
    """XY move that always arrives travelling in +X and +Y (takes up belt slack)."""
    ox = XY_OVERSHOOT[0] if _xy[0] is None or x < _xy[0] - 1e-6 else 0.0
    oy = XY_OVERSHOOT[0] if _xy[1] is None or y < _xy[1] - 1e-6 else 0.0
    if ox or oy:
        send(s, f"G53 G1 X{x - ox:.3f} Y{y - oy:.3f} F{feed:.0f}")
    send(s, f"G53 G1 X{x:.3f} Y{y:.3f} F{feed:.0f}")
    position(s)
    _xy[0], _xy[1] = x, y


# ---------------------------------------------------------------- camera frames
HAS_LORES = [False]


def grab(cam, stream="main"):
    """A frame that started after this call (so never one taken while moving).
    If the camera stops sending pictures it is restarted and the photo taken again."""
    if not isinstance(cam, Camera):
        return _grab(cam, stream)
    fails = 0
    while True:
        try:
            return _timed(lambda: _grab(cam.real, stream), GRAB_TIMEOUT, raise_on_timeout=True)
        except CameraStuck:
            pass
        except Exception as e:                     # e.g. the pipeline reports an error
            print(f"  !! camera error: {e}", flush=True)
        fails += 1
        if fails > CAM_RESTARTS:
            raise RuntimeError("the camera stopped sending pictures and restarting it didn't "
                               "help. Turn the Pi off, reseat the camera ribbon cable at both "
                               "ends, and start the scan again.")
        try:
            cam.restart()
        except Exception as e:
            print(f"  !! {e}", flush=True)


def _grab(cam, stream="main"):
    try:
        req = cam.capture_request(flush=True)
    except TypeError:                              # older picamera2: drop one frame instead
        cam.capture_array("main")
        req = cam.capture_request()
    try:
        return req.make_array(stream)
    finally:
        req.release()


def focus_image(cam):
    """Small grey picture for judging focus (uses the camera's small stream if possible)."""
    if HAS_LORES[0]:
        a = grab(cam, "lores")
        return a[:480, :640]
    a = grab(cam)
    return cv2.resize(a[..., 1], (640, 480), interpolation=cv2.INTER_AREA)


class Writer:
    """Saves photos in the background while the stage moves on."""

    def __init__(self):
        self.q = queue.Queue(maxsize=6)
        self.error = None                   # first photo that couldn't be saved
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()

    def _run(self):
        while True:
            item = self.q.get()
            if item is None:
                return
            path, img = item
            try:
                ok = cv2.imwrite(path, img, [cv2.IMWRITE_JPEG_QUALITY, 95])
            except Exception:
                ok = False
            if not ok and self.error is None:
                self.error = path

    def put(self, path, img):
        if self.error:
            raise OSError(f"couldn't save {os.path.basename(self.error)} "
                          f"(USB stick removed or full?)")
        self.q.put((path, img))

    def close(self):
        self.q.put(None)
        self.t.join()


def tile_quality(img):
    """(fraction of dark stained pixels, sharpness score) for one photo.
    The score is fine detail (cell edges) divided by coarse contrast (how much
    stained stuff there is). Blur removes the first but keeps the second, so the
    score falls the further out of focus a photo is, whatever the number of cells.
    (Until 2026-11-30 it divided by medium detail, which blur also removes: very
    blurry photos then scored about as high as sharp ones. On the 30 Nov scan
    that version rated BR 0.8x as sharp as BL; this one 0.3x, matching the photos.)"""
    small = even_out(cv2.resize(img, (640, 480), interpolation=cv2.INTER_AREA))
    g = small[48:432, 64:576, 1].astype(np.float32)
    # judged on a smoothed copy, so a badly blurred photo still counts as "has cells"
    dark = float((cv2.GaussianBlur(g, (0, 0), 6) < DARK_LEVEL).mean())
    hp = float(cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), 1.5), cv2.CV_32F).var())
    coarse = float(cv2.GaussianBlur(g, (0, 0), 4).var())
    return dark, hp / max(coarse, 1e-3)


# ---------------------------------------------------------------- focus
_zpos = [None]


def move_z(s, z):
    """Machine Z move. Downward moves overshoot and come back up (backlash)."""
    if _zpos[0] is not None and abs(z - _zpos[0]) < 0.002:
        return
    if _zpos[0] is None or z < _zpos[0]:
        send(s, f"G53 G1 Z{z - BACKLASH:.4f} F{Z_FEED}")
    send(s, f"G53 G1 Z{z:.4f} F{Z_FEED}")
    position(s)
    _zpos[0] = z


def sharpness(cam, fine=False):
    """Cell-sized detail in the middle of the picture (band-pass). A plain
    Laplacian is mostly sensor noise, nearly the same in and out of focus, so a
    search starting 0.5 mm off couldn't see which way focus was (2026-11-27)."""
    g = focus_image(cam).astype(np.float32)
    h, w = g.shape[:2]
    g = g[h // 5: 4 * h // 5, w // 5: 4 * w // 5]
    if fine:
        # finest detail (cell edges), pixel noise smoothed away first. Peaks sharply at
        # true focus; the band-pass below can peak a little off focus on big dense
        # colonies (brightfield edges look most contrasty slightly defocused)
        return float(cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), 1.0), cv2.CV_32F).var())
    return float((cv2.GaussianBlur(g, (0, 0), 1.5) - cv2.GaussianBlur(g, (0, 0), 6)).var())


def peak(zs, vals):
    """Best Z: parabola through the highest point and its neighbours."""
    i = int(np.argmax(vals))
    if 0 < i < len(vals) - 1:
        y0, y1, y2 = vals[i - 1], vals[i], vals[i + 1]
        d = y0 - 2 * y1 + y2
        if d < 0:
            return zs[i] + 0.5 * (y0 - y2) / d * (zs[1] - zs[0]), i
    return zs[i], i


def sweep(s, cam, centre, half, step, zmin, zmax, fine=False):
    zs = np.arange(centre - half, centre + half + step / 2, step)
    zs = zs[(zs >= zmin) & (zs <= zmax)]
    vals = []
    for z in zs:                                   # always upwards
        move_z(s, float(z))
        time.sleep(0.05)
        vals.append(sharpness(cam, fine))
    return zs, np.array(vals)


def autofocus(s, cam, z_start, zmin, zmax, half=0.30, moves=4):
    """Full search. Returns (best machine Z, contrast ratio) or (None, ratio).
    moves: how many windows it may try, moving towards the sharper side. With
    moves=1 a sharpest point at the window's edge counts as "not found"."""
    centre = z_start
    for _ in range(moves):                         # coarse, moving the window if needed
        zs, v = sweep(s, cam, centre, half, 0.05, zmin, zmax)
        if len(zs) < 3:
            return None, 0.0
        best, i = peak(zs, v)
        if 0 < i < len(zs) - 1:
            break
        centre = zs[i]                             # peak at the edge: look further
    else:
        if moves == 1:
            return None, 0.0
    ratio = float(v.max() / max(np.median(v), 1e-6))
    if ratio < 1.15:
        return None, ratio
    zs, v = sweep(s, cam, best, 0.06, 0.015, zmin, zmax, fine=True)   # fine, on cell edges
    best, _ = peak(zs, v)
    return float(best), ratio


def fine_focus(s, cam, z_pred, zmin, zmax, strict=False, why=None):
    """Quick local focus around z_pred. Returns best Z or None (nothing to focus on).
    strict: also None when focus is further away than this small search reaches
    (sharpest point still at the edge), so the caller can search wider; then
    why["far"] is set (if a dict is given)."""
    centre = z_pred
    for _ in range(2):
        zs, v = sweep(s, cam, centre, 0.09, 0.015, zmin, zmax)
        if len(zs) < 3:
            return None
        best, i = peak(zs, v)
        if 0 < i < len(zs) - 1:
            break
        centre = zs[i]                             # sharpest at the edge: look further
    else:
        if strict:
            if why is not None:
                why["far"] = True
            return None
    if v.max() / max(np.median(v), 1e-6) < 1.08:
        return None
    zs, v = sweep(s, cam, best, 0.045, 0.015, zmin, zmax, fine=True)   # settle it on cell edges
    if len(zs) >= 3:
        best = peak(zs, v)[0]
    return float(best)


def first_spot_focus(s, cam, z_start, zmin, zmax, half=0.80):
    """Focus for the first spot of a well, when the height may be well off (the
    right-hand wells sit ~0.6 mm higher than the left) and there may be a second,
    wrong layer ~0.7 mm lower: dust/scratches under the plate (FR, 2026-12-02).
    One sweep of +-0.8 mm in 50 um steps finds every peak; if a clear one sits a
    layer (> LAYER_GAP_MM) above the strongest, that one is taken, because the
    cells always sit above the plate's underside.
    Then the usual fine search there. Best Z or None."""
    zs, v = sweep(s, cam, z_start, half, 0.05, zmin, zmax)
    if len(zs) < 5:
        return None
    base = float(np.median(v))
    if v.max() / max(base, 1e-6) < 1.15:
        return None                                # nothing here to focus on
    i = int(np.argmax(v))                          # the strongest peak...
    above = [k for k in range(len(v))              # ...unless a clear one sits a layer higher
             if zs[k] > zs[i] + LAYER_GAP_MM and v[k] - base >= 0.4 * (v[i] - base)
             and (k == 0 or v[k] >= v[k - 1]) and (k == len(v) - 1 or v[k] >= v[k + 1])]
    if above:
        i = max(above, key=lambda k: v[k])
    z, _ = autofocus(s, cam, float(zs[i]), zmin, zmax, half=0.10, moves=2)
    return z if z is not None else float(zs[i])


def spot_focus(s, cam, z_pred, zmin, zmax, moves=1):
    """Focus here, starting near z_pred: a quick local search first. Only if that
    shows focus is further away (sharpest at its edge, not just "nothing here") a
    wide search, +-WIDE_HALF in one window: enough for a well 0.45 mm higher than
    the last, not far enough to lock onto dust on the plate's underside ~0.8 mm
    away (FR, 2026-11-30). moves>1 lets it walk further (first well of a plate).
    Best Z or None."""
    why = {}
    z = fine_focus(s, cam, z_pred, zmin, zmax, strict=True, why=why)
    if z is None and why.get("far"):
        z, _ = autofocus(s, cam, z_pred, zmin, zmax, half=WIDE_HALF, moves=moves)
    return z


class Surface:
    """Smooth shape of the plate bottom from the focus map, plus the small
    local bumps the map measured. Coordinates: mm from home (X, Y, Z)."""

    def __init__(self, pts):
        P = np.array(pts, dtype=float)
        X, Y, Z = P[:, 0], P[:, 1], P[:, 2]
        self.xm, self.ym = float(X.mean()), float(Y.mean())
        self.lo, self.hi = float(Z.min()) - 0.15, float(Z.max()) + 0.15
        A = self._terms(X, Y, len(P))
        self.coef, *_ = np.linalg.lstsq(A, Z, rcond=None)
        self.n = len(P)
        fit = A @ self.coef
        self.res = [(x, y, z - f) for x, y, z, f in zip(X, Y, Z, fit)]

    def _terms(self, X, Y, n):
        u, v = np.asarray(X) - self.xm, np.asarray(Y) - self.ym
        one = np.ones_like(u, dtype=float)
        if n >= 10:
            return np.column_stack([one, u, v, u * u, u * v, v * v])
        if n >= 3:
            return np.column_stack([one, u, v])
        return one[:, None]

    def __call__(self, x, y):
        z = float((self._terms(np.array([x]), np.array([y]), self.n) @ self.coef)[0])
        near = [(math.hypot(x - rx, y - ry), r) for rx, ry, r in self.res]
        near = [(d, r) for d, r in near if d < 14.0]
        if near:
            w = np.array([1.0 / (d * d + 1.0) for d, _ in near])
            z += float(np.dot(w, [r for _, r in near]) / (w.sum() + 1.0 / 36.0))
        return float(np.clip(z, self.lo, self.hi))


class FocusMap:
    """Map height for each tile + local corrections from re-focusing (--af-every)."""

    def __init__(self, base):
        self.base = base
        self.fixes = []                            # (dx, dy, residual)

    def add(self, dx, dy, z):
        r = z - self.base(dx, dy)
        self.fixes.append((dx, dy, r))
        return r

    def __call__(self, dx, dy):
        z = self.base(dx, dy)
        near = [(np.hypot(dx - fx, dy - fy), r) for fx, fy, r in self.fixes]
        near = [(d, r) for d, r in near if d < 8.0]
        if near:
            w = np.array([1.0 / (d * d + 0.25) for d, _ in near])
            z += float(np.dot(w, [r for _, r in near]) / w.sum())
        return z


def load_map():
    try:
        with open(MAP_FILE) as f:
            return json.load(f)
    except Exception:
        return None


# ---------------------------------------------------------------- tiles
def tiles_for_well(step_x, step_y, r=WELL_RADIUS):
    """Same path as the dry run: serpentine, every tile touching the well."""
    nx, ny = math.ceil(r / step_x), math.ceil(r / step_y)
    rows = []
    for j in range(-ny, ny + 1):
        dy = j * step_y
        row = []
        for i in range(-nx, nx + 1):
            dx = i * step_x
            cx, cy = max(abs(dx) - step_x / 2, 0), max(abs(dy) - step_y / 2, 0)
            if cx * cx + cy * cy <= r * r:
                row.append((dx, dy))
        if row:
            rows.append(row if len(rows) % 2 == 0 else row[::-1])
    return [t for row in rows for t in row]


# ---------------------------------------------------------------- camera
class Camera:
    """The Picamera2 camera plus what's needed to bring it back if it stops sending
    pictures (loose ribbon cable, 'Camera frontend has timed out')."""

    def __init__(self, size):
        self.size = size
        self.controls = {}
        self.restarts = 0
        self.real = _start_picamera(size)

    def __getattr__(self, name):                   # anything else goes to Picamera2
        return getattr(self.real, name)

    def set_controls(self, ctl):
        self.controls.update(ctl)                  # remembered for a restart
        self.real.set_controls(ctl)

    def stop(self):                                # never hang at the end of a scan
        _timed(lambda: self.real.stop(), 5)

    def close(self):
        _timed(lambda: self.real.close(), 5)

    def restart(self):
        self.restarts += 1
        old = self.real
        print(f"  !! camera stopped sending pictures; restarting it (restart {self.restarts})",
              flush=True)
        if _timed(lambda: (old.stop(), old.start()), 8) is not _TIMEOUT:
            try:
                if self.controls:
                    old.set_controls(self.controls)
                time.sleep(1)
                _timed(lambda: _grab(old), GRAB_TIMEOUT, raise_on_timeout=True)
                return                             # a stop/start was enough
            except Exception:
                pass
        _timed(lambda: old.stop(), 5)              # fully close and open again
        _timed(lambda: old.close(), 5)
        err = None
        for _ in range(3):
            try:
                self.real = _start_picamera(self.size)
                if self.controls:
                    self.real.set_controls(self.controls)
                    time.sleep(1)
                return
            except Exception as e:
                err = e
                time.sleep(3)
        raise RuntimeError(f"camera could not be reopened ({err})")


_TIMEOUT = object()
GRAB_TIMEOUT = 8          # s without a picture before the camera is restarted
CAM_RESTARTS = 3          # failed restarts in a row before the scan stops


class CameraStuck(Exception):
    pass


def _timed(fn, timeout, raise_on_timeout=False):
    """Run fn in a helper thread; give up waiting after `timeout` s (the thread is
    left behind: a stuck camera call can't be cancelled). Errors are re-raised."""
    box = {}

    def run():
        try:
            box["v"] = fn()
        except BaseException as e:                 # noqa: BLE001
            box["e"] = e
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        if raise_on_timeout:
            raise CameraStuck()
        return _TIMEOUT
    if "e" in box:
        raise box["e"]
    return box.get("v")


def start_camera(size):
    return Camera(size)


def _start_picamera(size):
    cam = open_camera()
    try:                                            # small extra stream for fast focusing
        cfg = cam.create_still_configuration(main={"size": size, "format": "RGB888"},
                                             lores={"size": (640, 480), "format": "YUV420"},
                                             buffer_count=3)
        cam.configure(cfg)
        cam.start()
        HAS_LORES[0] = True
    except Exception as e:
        print(f"(small focus stream not available: {e}; using the normal one)")
        try:
            cam.stop()
        except Exception:
            pass
        cam.configure(cam.create_still_configuration(main={"size": size, "format": "RGB888"},
                                                     buffer_count=2))
        cam.start()
        HAS_LORES[0] = False
    time.sleep(2)                                   # let exposure settle
    return cam


def lock_exposure(cam):
    """Freeze exposure and colour so every tile has the same brightness."""
    md = cam.capture_metadata()
    ctl = {"AeEnable": False, "AwbEnable": False,
           "ExposureTime": md["ExposureTime"], "AnalogueGain": md["AnalogueGain"]}
    if "ColourGains" in md:
        ctl["ColourGains"] = md["ColourGains"]
    cam.set_controls(ctl)
    time.sleep(0.5)
    print(f"Exposure locked: {md['ExposureTime']} us, gain {md['AnalogueGain']:.2f}")


def gray(cam):
    a = grab(cam).astype(np.float32).mean(axis=2)
    return cv2.resize(a, (a.shape[1] // 2, a.shape[0] // 2))


def calibrate(s, cam, size, dist=1.0):
    """Pixels the picture moves per +1 mm of machine X and Y, measured with the
    belt slack already taken up, plus how much slack each axis has."""
    def jog(axis, d):
        send(s, f"$J=G91 G21 {axis}{d:.3f} F1000")
        position(s)
        time.sleep(0.4)

    cols, resp, slack = [], [], {}
    for axis in "XY":
        jog(axis, -1.0)
        jog(axis, +1.0)                 # now arriving in + direction: slack taken up
        a = gray(cam)
        jog(axis, +dist)
        b = gray(cam)
        jog(axis, -dist)                # direction change: slack shows up here
        c = gray(cam)
        jog(axis, -1.0)
        jog(axis, +1.0)                 # back to start, slack taken up again
        win = cv2.createHanningWindow(a.shape[::-1], cv2.CV_32F)
        (dx, dy), r = cv2.phaseCorrelate(a, b, win)
        (ex, ey), _ = cv2.phaseCorrelate(a, c, win)
        col = np.array([dx, dy]) * 2 / dist
        cols.append(col)
        resp.append(r)
        slack[axis] = float(np.hypot(ex, ey) * 2 / max(np.linalg.norm(col), 1e-6))
        print(f"  {axis}: {np.linalg.norm(col):.0f} px per mm, slack {slack[axis]:.3f} mm")
    M = np.column_stack(cols)
    c = {"M": M.tolist(), "size": list(size), "response": resp, "slack_mm": slack,
         "um_per_px": 1000 / float(np.mean(np.linalg.norm(M, axis=0))),
         "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    os.makedirs(SCANS, exist_ok=True)
    with open(CALIB_FILE, "w") as f:
        json.dump(c, f, indent=1)
    print(f"Calibrated: {c['um_per_px']:.2f} um per pixel, "
          f"match quality {min(resp):.2f} (want > 0.1)")
    return c


def field_of_view(calib, size):
    """Field of view in mm along machine X and Y, from the calibration.
    Uses the largest axis-aligned rectangle that fits inside the (maybe
    slightly rotated) camera picture."""
    if not calib:
        return 2.8, 2.8                            # safe guess without calibration
    w, h = size
    M = np.array(calib["M"]) * (w / calib["size"][0])   # px per mm, columns = X, Y
    Minv = np.linalg.inv(M)                        # mm per px
    # image edges expressed in machine mm: half-extent along X and Y of the picture
    ux = Minv @ np.array([w, 0.0])                 # picture width as a machine vector
    uy = Minv @ np.array([0.0, h])                 # picture height as a machine vector
    # the picture is a parallelogram spanned by ux, uy; for small rotations the
    # inscribed axis-aligned box is about (|a|-|b|) along each axis
    fx = max(abs(ux[0]), abs(uy[0])) - min(abs(ux[0]), abs(uy[0]))
    fy = max(abs(ux[1]), abs(uy[1])) - min(abs(ux[1]), abs(uy[1]))
    return float(fx), float(fy)


def load_calib():
    try:
        with open(CALIB_FILE) as f:
            return json.load(f)
    except Exception:
        return None


# ---------------------------------------------------------------- stitch
# Version 9: the stage positions only give a first guess. Each photo is then
# lined up with its neighbours using the cells in the overlap (phase
# correlation), all the small corrections are solved together so they agree,
# and the seams are blended.
REG_SCALE = 0.5                 # match at half size (fast, still ~2 px accurate)
REG_MIN_RESPONSE = 0.12         # weaker matches (blank overlap) are ignored
REG_MAX_SHIFT = 80              # px (full size): bigger corrections are rejected


def _tile_offsets(tiles, calib, w):
    M = np.array(calib["M"]) * (w / calib["size"][0])   # scale if photo size differs
    x0, y0 = tiles[0][1], tiles[0][2]
    return np.array([-(M @ np.array([x - x0, y - y0])) for _, x, y in tiles], dtype=float)


def refine_offsets(tiles, P, w, h):
    """Line up neighbouring photos by their overlapping cells.
    P = stage-based offsets (n x 2, px). Returns improved offsets."""
    n = len(tiles)
    if n < 2:
        return P
    sw, sh = int(w * REG_SCALE), int(h * REG_SCALE)
    small = []
    for path, _, _ in tiles:                        # small grey copies, kept in memory
        img = cv2.imread(path)
        if img is None:
            small.append(None)
            continue
        g = even_out(img)[..., 1]
        small.append(cv2.resize(g, (sw, sh), interpolation=cv2.INTER_AREA))
    pairs = []
    for i in range(n):
        for j in range(i + 1, n):
            d = P[j] - P[i]
            ow, oh = w - abs(d[0]), h - abs(d[1])
            if ow < 0.04 * w or oh < 0.04 * h:      # not touching / just a corner
                continue
            if ow < w * 0.5 and oh < h * 0.5:       # diagonal neighbours: skip
                continue
            if small[i] is None or small[j] is None:
                continue
            x0, x1 = max(0.0, d[0]), min(float(w), w + d[0])
            y0, y1 = max(0.0, d[1]), min(float(h), h + d[1])
            s = REG_SCALE
            ax0, ax1, ay0, ay1 = (int(round(v * s)) for v in (x0, x1, y0, y1))
            bx0, by0 = int(round((x0 - d[0]) * s)), int(round((y0 - d[1]) * s))
            a = small[i][ay0:ay1, ax0:ax1].astype(np.float32)
            b = small[j][by0:by0 + (ay1 - ay0), bx0:bx0 + (ax1 - ax0)].astype(np.float32)
            if a.shape != b.shape or min(a.shape) < 16:
                continue
            if a.std() < 6 or b.std() < 6:          # blank background: nothing to match
                continue
            win = cv2.createHanningWindow((a.shape[1], a.shape[0]), cv2.CV_32F)
            (sx, sy), r = cv2.phaseCorrelate(a, b, win)
            corr = -np.array([sx, sy]) / s          # true offset = predicted + corr
            if r < REG_MIN_RESPONSE or np.hypot(*corr) > REG_MAX_SHIFT:
                continue
            pairs.append((i, j, d + corr, r))
    if not pairs:
        print("  (no overlaps with enough cells to line up; using stage positions)")
        return P
    # least squares: Q_j - Q_i = measured offset (weighted), Q_i ~ P_i (weak)
    Q = P.copy()
    keep = list(range(len(pairs)))
    for _ in range(3):
        A = np.zeros((n, n))
        bx, by = np.zeros(n), np.zeros(n)
        prior = 0.02
        for k in range(n):
            A[k, k] += prior
            bx[k] += prior * P[k, 0]
            by[k] += prior * P[k, 1]
        for idx in keep:
            i, j, m, r = pairs[idx]
            wgt = min(1.0, r * 3)
            A[i, i] += wgt; A[j, j] += wgt; A[i, j] -= wgt; A[j, i] -= wgt
            bx[j] += wgt * m[0]; bx[i] -= wgt * m[0]
            by[j] += wgt * m[1]; by[i] -= wgt * m[1]
        Q = np.column_stack([np.linalg.solve(A, bx), np.linalg.solve(A, by)])
        res = [np.hypot(*((Q[pairs[k][1]] - Q[pairs[k][0]]) - pairs[k][2])) for k in keep]
        good = [k for k, e in zip(keep, res) if e < 6.0]
        if len(good) == len(keep):
            break
        keep = good
    moved = np.hypot(*(Q - P - (Q - P).mean(axis=0)).T)
    print(f"  lined up {len(keep)} overlaps; photos moved by up to {moved.max():.0f} px "
          f"(median {np.median(moved):.0f} px) from the stage positions")
    return Q


def _feather(tw, th, ramp):
    """Weight map: 0 at the photo edge rising to 1 'ramp' pixels in."""
    x = np.minimum(np.arange(tw), np.arange(tw)[::-1]).astype(np.float32)
    y = np.minimum(np.arange(th), np.arange(th)[::-1]).astype(np.float32)
    wgt = np.minimum.outer(y, x) / max(ramp, 1.0)
    return np.clip(wgt, 0.0, 1.0)[..., None]


def render(tiles, offs, w, h, out_path, max_side, rotate=0):
    mn = offs.min(axis=0)
    W, H = offs[:, 0].max() - mn[0] + w, offs[:, 1].max() - mn[1] + h
    sc = min(1.0, max_side / max(W, H))
    tw, th = max(1, round(w * sc)), max(1, round(h * sc))
    canvas = np.zeros((int(H * sc) + th + 2, int(W * sc) + tw + 2, 3), np.uint8)
    filled = np.zeros(canvas.shape[:2], np.uint8)
    feather = _feather(tw, th, 0.06 * min(tw, th))
    for (path, _, _), o in zip(tiles, offs):
        img = cv2.imread(path)
        if img is None:
            continue
        img = cv2.resize(even_out(img), (tw, th), interpolation=cv2.INTER_AREA)
        px, py = int(round((o[0] - mn[0]) * sc)), int(round((o[1] - mn[1]) * sc))
        reg = canvas[py:py + th, px:px + tw]
        f = filled[py:py + th, px:px + tw][..., None].astype(np.float32)
        a = np.where(f > 0, feather, 1.0)                # blend only where already painted
        canvas[py:py + th, px:px + tw] = (reg * (1 - a) + img * a).astype(np.uint8)
        filled[py:py + th, px:px + tw] = 1
    canvas = canvas[:int(H * sc), :int(W * sc)]
    rot = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180,
           270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(int(rotate) % 360)
    if rot is not None:
        canvas = cv2.rotate(canvas, rot)
    cv2.imwrite(out_path, canvas, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(f"  saved {os.path.basename(out_path)}  {canvas.shape[1]} x {canvas.shape[0]} px")


def stitch_folder(folder, calib, align=True, rotate=OUTPUT_ROTATE):
    rows = []
    with open(os.path.join(folder, "positions.csv")) as f:
        next(f)
        for line in f:
            name, well, x, y = line.strip().split(",")[:4]
            rows.append((well, os.path.join(folder, name), float(x), float(y)))
    if not rows:
        print("No photos to stitch.")
        return
    print("Stitching..." + (" (with flat-field correction)" if os.path.exists(FLAT_NPY)
                            else " (no flat.npy yet, so no flat-field correction)"))
    first = cv2.imread(rows[0][1])
    h, w = first.shape[:2]
    all_tiles, all_offs = [], []
    ref = None
    for wl in dict.fromkeys(r[0] for r in rows):
        tiles = [(p, x, y) for ww, p, x, y in rows if ww == wl]
        P = _tile_offsets(tiles, calib, w)
        print(f" {wl}: {len(tiles)} photos")
        Q = refine_offsets(tiles, P, w, h) if align else P
        render(tiles, Q, w, h, os.path.join(folder, f"{wl}_stitched.jpg"), WELL_MAX, rotate)
        # for the whole-plate picture: keep each well's internal fix, place wells by stage
        if ref is None:
            ref = tiles[0]
        Pp = _tile_offsets([ref] + tiles, calib, w)[1:]
        all_tiles += tiles
        all_offs.append(Q - Q[0] + Pp[0])
    if len({r[0] for r in rows}) > 1:
        render(all_tiles, np.vstack(all_offs), w, h, os.path.join(folder, "plate_stitched.jpg"),
               PLATE_MAX, rotate)


# ---------------------------------------------------------------- setup shared by map + scan
def prepare(a, size):
    """Home, raise the objective, set colour/exposure. Returns (serial, camera, home)."""
    s = open_grbl()
    cam = start_camera(size)
    print("Homing...")
    send(s, "$H")
    hx, hy, hz = position(s)
    send(s, "G21")
    global Z_LIMIT
    top = grbl_z_top(s)
    if top is not None and top < Z_LIMIT:
        Z_LIMIT = top
        print(f"Z limit {Z_LIMIT:.2f} mm above home (GRBL's Z travel minus pull-off)")
    if not 0.5 <= a.z <= Z_LIMIT:
        raise SystemExit(f"--z {a.z} is outside 0.5 to {Z_LIMIT} mm")
    print(f"Raising the objective to {a.z:.2f} mm...")
    move_z(s, hz + a.z)
    return s, cam, (hx, hy, hz)


def set_colour(cam, full):
    settings = load_camera_settings()
    if settings and not full:
        apply_camera_settings(cam, settings)
        time.sleep(1)
        print(f"Colour calibration from {settings.get('made', '?')} loaded")
        return
    if settings:          # full-size photos: keep the white balance, re-measure exposure
        cam.set_controls({"AwbEnable": False, "ColourGains": tuple(settings["ColourGains"])})
        time.sleep(1.5)
    else:
        print("WARNING: no colour calibration (run flatfield_calibrate.py)")
    lock_exposure(cam)


def well_centre(w, home):
    hx, hy, _ = home
    return hx - WELLS[w][0], hy + WELLS[w][1]


# ---------------------------------------------------------------- make the map
def make_map(a, wells, size):
    s, cam, home = prepare(a, size)
    hx, hy, hz = home
    zmin, zmax = hz + max(0.5, a.z - 3), hz + Z_LIMIT
    pts, t0 = [], time.time()
    try:
        move(s, *well_centre(wells[0], home), a.feed)
        time.sleep(0.5)
        set_colour(cam, a.full)
        z_guess = hz + a.z
        with open(os.path.join(SCANS, "focus_map.csv"), "w") as f:
            f.write("well,dx_mm,dy_mm,z_mm_from_home\n")
            for w in wells:
                cx, cy = well_centre(w, home)
                print(f"\n{w}:")
                found = []
                for dx, dy in MAP_SPOTS:
                    move(s, cx + dx, cy + dy, a.feed)
                    if not found:                    # first good spot in this well: full search
                        z, ratio = autofocus(s, cam, z_guess, zmin, zmax)
                    else:                            # then a quick search near it
                        z = fine_focus(s, cam, float(np.mean([p[2] for p in found])) + hz,
                                       zmin, zmax)
                        ratio = None
                    where = "centre" if (dx, dy) == (0.0, 0.0) else f"({dx:+.0f},{dy:+.0f}) mm"
                    if z is None:
                        print(f"  {where:14s} skipped (nothing sharp here)")
                        continue
                    found.append((dx, dy, z - hz))
                    pts.append([w, cx + dx - hx, cy + dy - hy, z - hz])
                    f.write(f"{w},{dx},{dy},{z - hz:.4f}\n")
                    f.flush()
                    print(f"  {where:14s} Z {z - hz:6.3f} mm")
                    z_guess = z
                if len(found) >= 2:
                    zz = [p[2] for p in found]
                    print(f"  {len(found)} spots, range {1000 * (max(zz) - min(zz)):.0f} um")
                else:
                    print(f"  only {len(found)} spot(s) focused in this well")
                print(f"  ({(time.time() - t0) / 60:.1f} min so far)")
    except KeyboardInterrupt:
        print("\nStopped. Halting the stage...")
        s.write(b"!"); time.sleep(0.3); s.write(b"\x18"); time.sleep(1)
    finally:
        cam.stop(); cam.close(); s.close()

    if len(pts) < 3:
        sys.exit("\nFewer than 3 spots focused, so no map was saved. Use a plate with "
                 "stained cells spread across the wells, and check focus with the live tool.")
    zz = [p[3] for p in pts]
    m = {"made": time.strftime("%Y-%m-%d %H:%M:%S"), "points": pts,
         "note": "X, Y, Z in mm from home; Z = focus height"}
    os.makedirs(SCANS, exist_ok=True)
    with open(MAP_FILE, "w") as f:
        json.dump(m, f, indent=1)
    print(f"\nFocus map saved: {len(pts)} spots, whole plate range "
          f"{1000 * (max(zz) - min(zz)):.0f} um (depth of focus is ~55 um)")
    print(f"  {MAP_FILE}\n  {os.path.join(SCANS, 'focus_map.csv')}  (open in Excel to look at it)")
    print(f"Took {(time.time() - t0) / 60:.1f} min. Now scan with:  "
          f"python3 {os.path.basename(sys.argv[0])}")


# ---------------------------------------------------------------- scan
def check_offset(s, cam, surf, w, home, offset, first, a, zmin, zmax, mp):
    """One quick focus at the well centre (or a nearby map spot) to find how far
    this plate sits from the map. Returns the new offset (mm) or None."""
    hx, hy, hz = home
    cx, cy = well_centre(w, home)
    spots = [(0.0, 0.0)] + [(p[1] - (cx - hx), p[2] - (cy - hy)) for p in mp
                            if p[0] == w and (abs(p[1] - (cx - hx)) > 1 or abs(p[2] - (cy - hy)) > 1)][:2]
    for dx, dy in spots:
        X, Y = cx + dx - hx, cy + dy - hy
        pred = hz + surf(X, Y) + offset
        move(s, cx + dx, cy + dy, a.feed)
        if first:
            z, _ = autofocus(s, cam, pred, zmin, zmax)
        else:
            z = fine_focus(s, cam, pred, zmin, zmax)
        if z is not None:
            new = (z - hz) - surf(X, Y)
            where = "centre" if (dx, dy) == (0.0, 0.0) else f"({dx:+.0f},{dy:+.0f}) mm"
            print(f"  focus check at {where}: map {surf(X, Y):.3f} mm, here {z - hz:.3f} mm "
                  f"-> offset {1000 * new:+.0f} um")
            return new
    return None


def inside_fraction(dx, dy, fx, fy, r=WELL_RADIUS - 0.3):
    """Fraction of a photo (centre dx, dy; size fx x fy mm) that lies inside the well."""
    gx, gy = np.meshgrid(np.linspace(-fx / 2, fx / 2, 7), np.linspace(-fy / 2, fy / 2, 7))
    return float((np.hypot(dx + gx, dy + gy) <= r).mean())


def check_spots(mp_points, w, home, n=5):
    """Pick the centre + the 6 map spots of the 14 mm ring of this well.
    Returns [(dx, dy, map_z)], dx/dy in mm from the well centre."""
    hx, hy, _ = home
    cx, cy = well_centre(w, home)
    pts = [(p[1] - (cx - hx), p[2] - (cy - hy), p[3]) for p in mp_points if p[0] == w]
    centre = [p for p in pts if math.hypot(p[0], p[1]) < 2]
    ring = [p for p in pts if 11 < math.hypot(p[0], p[1]) < 15]     # the 14 mm ring
    if len(ring) < 4:
        ring = [p for p in pts if 6 < math.hypot(p[0], p[1]) < 15]
    out = centre[:1]
    for ang in ((30, 150, 90, 270) if n <= 5 else range(30, 390, 60)):
        if not ring:
            break
        best = min(ring, key=lambda p: abs((math.degrees(math.atan2(p[1], p[0])) - ang + 180)
                                           % 360 - 180))
        ring.remove(best)
        out.append(best)
    return out


def fit_plane(pts, b, c):
    """pts = [(dx, dy, r)]. Plane fit, dropping points that disagree.
    Returns (a0, b, c, kept, dropped)."""
    keep, dropped = list(pts), []
    while True:
        if len(keep) >= 3:
            A = np.array([[1.0, dx, dy] for dx, dy, _ in keep])
            rr = np.array([r for _, _, r in keep])
            coef, *_ = np.linalg.lstsq(A, rr, rcond=None)
            if abs(coef[1]) > TILT_MAX or abs(coef[2]) > TILT_MAX:
                coef = np.array([np.median(rr - b * A[:, 1] - c * A[:, 2]), b, c])
        else:
            coef = np.array([np.median([r - b * dx - c * dy for dx, dy, r in keep]), b, c])
        if len(keep) < 4:
            return (*map(float, coef), keep, dropped)
        res = [abs(coef[0] + coef[1] * dx + coef[2] * dy - r) for dx, dy, r in keep]
        k = int(np.argmax(res))
        if res[k] <= OUTLIER_UM:
            return (*map(float, coef), keep, dropped)
        dropped.append(keep.pop(k))


def check_plane(s, cam, surf, w, home, corr, a, zmin, zmax, fcsv=None, mp_points=()):
    """Re-measure 7 of the map's own spots in this well and fit how this plate
    sits compared with the map: residual = a0 + b*dx + c*dy (mm)."""
    hx, hy, hz = home
    cx, cy = well_centre(w, home)
    a0, b, c = corr
    spots = check_spots(mp_points, w, home, getattr(a, "check_points", 7))
    if len(spots) < 3:                             # map has too few spots here: use the surface
        spots = [(dx, dy, surf(cx + dx - hx, cy + dy - hy))
                 for dx, dy in ((0, 0), (11, 0), (-11, 0), (0, 11), (0, -11))]
    pts = []
    for k, (dx, dy, zmap) in enumerate(spots):
        pred = hz + zmap + a0 + b * dx + c * dy
        move(s, cx + dx, cy + dy, a.feed)
        z = fine_focus(s, cam, pred, zmin, zmax)
        if z is None and k == 0:                   # centre missed: full search there
            z, _ = autofocus(s, cam, pred, zmin, zmax)
        if z is None:
            continue
        r = (z - hz) - zmap
        pts.append((dx, dy, r))
        if k == 0:
            a0 = r                                 # aim the rest from the centre
        if fcsv:
            fcsv.write(f"{w},check-point,{dx:.1f},{dy:.1f},{z - hz:.4f},"
                       f"{1000 * r:+.0f} um from this spot in the map\n")
    if not pts:
        print("  focus check: nothing sharp at any check point, keeping the previous correction")
        return corr
    a0n, bn, cn, keep, dropped = fit_plane(pts, b, c)
    if fcsv:
        for dx, dy, r in dropped:
            fcsv.write(f"{w},check-dropped,{dx:.1f},{dy:.1f},,{1000 * r:+.0f} um "
                       f"(disagreed with the others)\n")
    res = [abs(a0n + bn * dx + cn * dy - r) for dx, dy, r in keep]
    print(f"  focus check ({len(keep)} of {len(spots)} points used"
          + (f", {len(dropped)} thrown out" if dropped else "") + f"): height "
          f"{1000 * a0n:+.0f} um, tilt {1000 * bn:+.1f} across / {1000 * cn:+.1f} up-down um/mm, "
          f"points fit within {1000 * max(res):.0f} um")
    return a0n, bn, cn


WELL_SPOTS = [(0.0, 0.0)] + [(round(12 * math.cos(math.radians(t)), 1),
                               round(12 * math.sin(math.radians(t)), 1)) for t in range(0, 360, 60)]


PROBE_STEP = 3.0                       # mm between places tried when a focus spot is empty
PROBES = [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)]
CONTENT_GOOD = 0.02                    # >2% stained pixels (even blurred): enough to focus on


def find_cells(s, cam, cx, cy, dx, dy, a):
    """Sparse plates: the planned spot may be empty background, which the autofocus
    can't lock onto. Look around it (up to 3 mm away, staying inside the well) for
    the place with the most stained material; blurred colonies still show as dark.
    Returns (dx, dy, dark fraction) of the best place found."""
    best = (dx, dy, -1.0)
    for px, py in PROBES:
        tx, ty = dx + px * PROBE_STEP, dy + py * PROBE_STEP
        if math.hypot(tx, ty) > 15.5:
            continue
        move(s, cx + tx, cy + ty, a.feed)
        dark, _ = tile_quality(grab(cam))
        if dark > best[2]:
            best = (tx, ty, dark)
        if dark >= CONTENT_GOOD:
            break
    return best


def spiral_order(tiles, sx, sy):
    """The well's photo positions from the middle outwards, ring by ring, going
    round each ring, so each photo is next to the last and focus changes slowly."""
    def key(t):
        dx, dy = t
        ring = max(abs(round(dx / sx)), abs(round(dy / sy)))
        ang = math.atan2(dy, dx) % (2 * math.pi)
        return ring, ang
    return sorted(tiles, key=key)


def find_focus_spiral(s, cam, cx, cy, order, z_guess, a, zmin, zmax, hz, tries=8):
    """Walk the spiral from the middle without taking photos, looking for stained
    cells (blurred colonies still show as dark); autofocus at the first places
    that have some, starting near the last well's height but accepting focus
    wherever it really is. Returns (z, (dx, dy)) or (None, None)."""
    attempts = 0
    for dx, dy in order:
        move(s, cx + dx, cy + dy, a.feed)
        dark, _ = tile_quality(grab(cam))
        if dark < CONTENT_GOOD:
            continue
        attempts += 1
        print(f"  focus try {attempts} at ({dx:+.1f},{dy:+.1f}) mm, "
              f"{100 * dark:.0f}% stained", flush=True)
        z = spot_focus(s, cam, z_guess, zmin, zmax)
        if z is None:                              # cells here but focus far off: look wider
            zs, v = sweep(s, cam, z_guess, 1.5, 0.1, zmin, zmax)
            if len(zs) >= 3 and v.max() / max(np.median(v), 1e-6) >= 1.15:
                z, _ = autofocus(s, cam, float(peak(zs, v)[0]), zmin, zmax)
        if z is not None:
            print(f"  focused at Z {z - hz:.3f} mm", flush=True)
            return z, (dx, dy)
        if attempts >= tries:
            break
    return None, None


FOCUS_SPOTS_9 = [(0.0, 0.0)] + \
    [(round(7.5 * math.cos(math.radians(t)), 1), round(7.5 * math.sin(math.radians(t)), 1))
     for t in (0, 90, 180, 270)] + \
    [(round(14 * math.cos(math.radians(t)), 1), round(14 * math.sin(math.radians(t)), 1))
     for t in (45, 135, 225, 315)]


def measure_well(s, cam, w, home, z_guess, a, zmin, zmax, fcsv=None, refs=None, first_moves=1):
    """Focus at 9 spots: centre, 4 at 7.5 mm, 4 near the rim at 14 mm (an empty spot
    looks up to 3 mm around for cells). Each spot starts near the spots already
    found (the first near the last well's height) and searches wider when focus
    isn't close by, so a well sitting higher or lower than the last is still
    found. Which spots to trust is decided afterwards by fit_surface (they vote).
    refs: if given, the sharpness of an in-focus photo at each spot is added to it
    (the blur check's yardstick). Returns [(dx, dy, z)] for the spots that focused."""
    hz = home[2]
    cx, cy = well_centre(w, home)
    pts = []
    for dx0, dy0 in FOCUS_SPOTS_9:
        dx, dy, dark = find_cells(s, cam, cx, cy, dx0, dy0, a)
        move(s, cx + dx, cy + dy, a.feed)
        start = float(np.median([p[2] for p in pts])) if pts else z_guess
        z = (spot_focus(s, cam, start, zmin, zmax) if pts
             else first_spot_focus(s, cam, start, zmin, zmax))
        moved = "" if (dx, dy) == (dx0, dy0) else f"  (cells {dx - dx0:+.0f},{dy - dy0:+.0f} mm away)"
        where = f"({dx0:+5.1f},{dy0:+5.1f})"
        if z is None:
            print(f"  focus spot {where} skipped{moved}", flush=True)
            continue
        pts.append((dx, dy, z))
        print(f"  focus spot {where} Z {z - hz:6.3f} mm{moved}", flush=True)
        if fcsv:
            fcsv.write(f"{w},well-focus,{dx:.1f},{dy:.1f},{z - hz:.4f},stained {100 * dark:.1f}%\n")
        if refs is not None:                       # what "sharp" looks like in this well
            move_z(s, z)
            time.sleep(a.settle)
            d, q = tile_quality(grab(cam))
            if d >= CONTENT_GOOD:
                refs.append(q)
    if pts:
        zz = [p[2] for p in pts]
        print(f"  focused {len(pts)} of {len(FOCUS_SPOTS_9)} spots, "
              f"range {1000 * (max(zz) - min(zz)):.0f} um", flush=True)
    return pts


def fit_surface(pts, prefer=None):
    """Height z(dx, dy) through the focused spots. Returns (z_at, info).

    1. The spots vote: every tilted plane through 3 of them is tried, and the one
       that the most spots agree with (within SPOT_AGREE_MM) wins. Spots that
       disagree (a dark colony, debris) are dropped. A tie between two different
       heights goes to the one nearer `prefer` (the last well's height).
    2. A gently curved surface (tilt plus bowl/dome) only when 7+ spots agree AND
       at least 3 of the 4 rim spots are among them; otherwise a flat tilted
       plane, which can't bend off where there were no spots (ML, 2026-11-30).
    3. Never predicts outside the agreeing heights +-60 um."""
    P = np.array(pts, float)[:, :3]
    # Two layers? Spots more than LAYER_GAP_MM apart in height mean some focused on
    # dust or scratches under the plate (~0.7 mm below the cells, FR 2026-12-02).
    # Cells always sit above the plate's underside: keep the upper layer.
    under = np.empty((0, 3))
    zs = np.sort(P[:, 2])
    if len(zs) >= 3 and np.diff(zs).max() > LAYER_GAP_MM:
        cut = zs[int(np.argmax(np.diff(zs)))]
        upper = P[:, 2] > cut
        if upper.sum() >= 2:
            under, P = P[~upper], P[upper]
    if len(P) < 3:                                 # too few left for a tilt: one height
        zc = float(np.median(P[:, 2]))
        return (lambda dx, dy: zc), {"kind": "flat", "used": len(P), "dropped": [],
                                     "underside": [tuple(p) for p in under], "centre": zc}
    n = len(P)
    best = None
    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                T = P[[i, j, k]]
                A = np.c_[np.ones(3), T[:, 0], T[:, 1]]
                if abs(np.linalg.det(A)) < 1.0:      # three spots nearly in a line
                    continue
                c = np.linalg.solve(A, T[:, 2])
                if abs(c[1]) > TILT_MAX or abs(c[2]) > TILT_MAX:
                    continue
                res = np.abs(np.c_[np.ones(n), P[:, 0], P[:, 1]] @ c - P[:, 2])
                agree = res <= SPOT_AGREE_MM
                key = (-int(agree.sum()),
                       round(abs(c[0] - prefer) / SPOT_AGREE_MM) if prefer is not None else 0,
                       float(res[agree].sum()))
                if best is None or key < best[0]:
                    best = (key, agree)
    keep = best[1] if best is not None else np.ones(n, bool)
    if keep.sum() < 3:
        keep = np.ones(n, bool)
    rim = int(sum(1 for p in P[keep] if math.hypot(p[0], p[1]) > 10))
    curved = keep.sum() >= 7 and rim >= 3

    def design(x, y):
        cols = [np.ones_like(x), x, y]
        if curved:
            cols += [x * x, y * y, x * y]
        return np.stack(cols, -1)

    for _ in range(2):                              # then drop one spot > 30 um off the curve
        coef = np.linalg.lstsq(design(P[keep, 0], P[keep, 1]), P[keep, 2], rcond=None)[0]
        res = np.abs(design(P[:, 0], P[:, 1]) @ coef - P[:, 2])
        worst = int(np.argmax(np.where(keep, res, -1)))
        if res[worst] > 0.03 and keep.sum() > (7 if curved else 4):
            keep[worst] = False
        else:
            break
    lo, hi = P[keep, 2].min() - 0.06, P[keep, 2].max() + 0.06

    def z_at(dx, dy):
        z = float(design(np.array([float(dx)]), np.array([float(dy)]))[0] @ coef)
        return min(max(z, lo), hi)
    info = {"kind": "curved" if curved else "flat tilted", "used": int(keep.sum()),
            "dropped": [tuple(p) for p in P[~keep]], "centre": float(np.median(P[keep, 2])),
            "underside": [tuple(p) for p in under]}
    return z_at, info


def report_fit(info, hz):
    for p in info.get("underside", []):
        print(f"  (spot at ({p[0]:+.1f},{p[1]:+.1f}) Z {p[2] - hz:.3f} mm is a lower layer: dust "
              f"or scratches under the plate; not used)", flush=True)
    for p in info["dropped"]:
        print(f"  (spot at ({p[0]:+.1f},{p[1]:+.1f}) Z {p[2] - hz:.3f} mm disagrees with the "
              f"others; not used)", flush=True)
    print(f"  surface: {info['kind']}, through {info['used']} spots", flush=True)


def focus_well(s, cam, w, home, guess, a, zmin, zmax, fcsv=None):
    """--map-each-well: focus 7 spots in this well (centre + 6 at 12 mm) just before
    scanning it. Each spot first looks nearby for cells to focus on (sparse plates).
    Returns (z0, b, c) for z = z0 + b*(dx) + c*(dy) (machine mm), or None."""
    hx, hy, hz = home
    cx, cy = well_centre(w, home)
    z0, b, c = guess
    pts = []
    for k, (dx0, dy0) in enumerate(WELL_SPOTS):
        dx, dy, dark = find_cells(s, cam, cx, cy, dx0, dy0, a)
        move(s, cx + dx, cy + dy, a.feed)
        pred = z0 + b * dx + c * dy
        if not pts:                                # first spot found: full search
            z, _ = autofocus(s, cam, pred, zmin, zmax)
            if z is None and dark >= CONTENT_GOOD:  # cells here but focus far off: look wider
                zs, v = sweep(s, cam, pred, 1.5, 0.1, zmin, zmax)
                if len(zs) >= 3 and v.max() / max(np.median(v), 1e-6) >= 1.15:
                    z, _ = autofocus(s, cam, float(peak(zs, v)[0]), zmin, zmax)
        else:
            z = fine_focus(s, cam, pred, zmin, zmax)
        where = "centre" if k == 0 else f"({dx0:+.0f},{dy0:+.0f}) mm"
        moved = "" if (dx, dy) == (dx0, dy0) else f"  (cells found {dx - dx0:+.0f},{dy - dy0:+.0f} mm away)"
        if z is None:
            why = "nothing sharp here" if dark >= CONTENT_GOOD else "no cells nearby"
            print(f"  focus {where:12s} skipped ({why}){moved}", flush=True)
            continue
        pts.append((dx, dy, z))
        if len(pts) == 1:
            z0 = z - b * dx - c * dy                # aim the rest from this first spot
        print(f"  focus {where:12s} Z {z - hz:6.3f} mm{moved}", flush=True)
        if fcsv:
            fcsv.write(f"{w},well-focus,{dx:.1f},{dy:.1f},{z - hz:.4f},stained {100 * dark:.1f}%\n")
    if not pts:
        return None
    if len(pts) < 3:                               # too few to see a tilt: keep the old one
        zc = float(np.mean([p[2] - b * p[0] - c * p[1] for p in pts]))
        print(f"  focused only {len(pts)} of {len(WELL_SPOTS)} spots: height from those, "
              f"tilt from before", flush=True)
        return zc, b, c
    a0, bn, cn, keep, dropped = fit_plane(pts, b, c)
    if abs(bn) > TILT_MAX or abs(cn) > TILT_MAX:   # implausibly steep: flat
        bn, cn = 0.0, 0.0
        a0 = float(np.median([p[2] for p in keep]))
    zz = [p[2] for p in keep]
    print(f"  focused {len(keep)} of {len(WELL_SPOTS)} spots"
          + (f" ({len(dropped)} thrown out)" if dropped else "")
          + f", range {1000 * (max(zz) - min(zz)):.0f} um, tilt {1000 * bn:+.1f} / "
          f"{1000 * cn:+.1f} um/mm", flush=True)
    return a0, bn, cn


def saved_argv(wells=None):
    """This run's settings, for Start again / Resume: no --resume, plain plate name."""
    out, skip = [], False
    for x in sys.argv[1:]:
        if skip:
            skip = False
            continue
        if x in ("--resume", "--redo"):
            skip = True
            continue
        out.append(x)
    if "--name" in out and out.index("--name") + 1 < len(out):
        i = out.index("--name") + 1
        out[i] = resume_mod.base_plate(out[i])
    if wells and "--wells" in out and out.index("--wells") + 1 < len(out):
        out[out.index("--wells") + 1] = ",".join(wells)   # every well the scan holds
    return out


def scan(a, wells, size, resume=None):
    """resume: {"path", "kept", "all"}: copy the kept wells from a stopped scan and
    scan `wells` (the rest)."""
    T0 = time.time()
    mp = None if (a.no_af or a.focus_once or a.map_each_well) else load_map()
    if not (a.no_af or a.focus_once or a.map_each_well) and not mp:
        sys.exit("No focus map yet. Make one first (once, ~10-15 min):\n"
                 f"  python3 {os.path.basename(sys.argv[0])} --make-map")
    surf = Surface([p[1:] for p in mp["points"]]) if mp else None
    if mp:
        print(f"Focus map from {mp['made']} ({len(mp['points'])} spots)")

    label = re.sub(r"[^A-Za-z0-9_-]+", "-", (a.name or "").strip()).strip("-")[:40]
    folder = os.path.join(os.path.expanduser(a.out or SCANS),
                          time.strftime("%Y-%m-%d_%H%M%S") + ("_" + label if label else "")
                          if a.out else time.strftime("plate_%Y-%m-%d_%H%M%S"))
    os.makedirs(folder, exist_ok=True)
    print(f"SCAN_FOLDER: {folder}", flush=True)
    for f in ("camera.json", "flat.npy", "focus_map.json"):
        if os.path.exists(os.path.join(SCANS, f)):
            shutil.copy2(os.path.join(SCANS, f), folder)
    t_home = time.time()
    s, cam, home = prepare(a, size)
    t_home = time.time() - t_home
    hx, hy, hz = home
    zmin, zmax = hz + max(0.5, a.z - 3), hz + Z_LIMIT
    writer = Writer()
    save_error = None
    finished = False
    taken, offset = 0, 0.0
    z_fixed = hz + a.z                         # height used when there is no map
    t_focus, t_photos, t_stitch = 0.0, 0.0, 0.0
    try:
        move(s, *well_centre(wells[0], home), a.feed)
        time.sleep(0.5)
        set_colour(cam, a.full)

        print(f"\n{wells[0]}:")
        if a.focus_once:
            tf = time.time()
            print("  focusing once at the well centre...")
            z, ratio = autofocus(s, cam, z_fixed, zmin, zmax)
            if z is None:
                print(f"  WARNING: nothing sharp to focus on (contrast {ratio:.2f}); "
                      f"using --z {a.z:.2f}")
            else:
                z_fixed = z
                print(f"  focus at Z {z - hz:.3f} mm (contrast {ratio:.1f})")
            move_z(s, z_fixed)
            t_focus = time.time() - tf
        first_offset = None
        if surf:
            first_offset = check_offset(s, cam, surf, wells[0], home, 0.0, True, a, zmin, zmax,
                                        mp["points"])
            c0 = np.array(well_centre(wells[0], home)) - [hx, hy]
            if first_offset is None and abs(surf(*c0) - a.z) > 0.3:
                print("  not found near the map height, trying from --z ...")
                first_offset = check_offset(s, cam, surf, wells[0], home, a.z - surf(*c0),
                                            True, a, zmin, zmax, mp["points"])
            if first_offset is None:
                print("  WARNING: couldn't focus at the first well; using the map as it is.\n"
                      "  If the photos are blurry, find focus in the live tool and pass --z.")
            offset = first_offset or 0.0
            move_z(s, hz + surf(*c0) + offset)
        corr = (offset, 0.0, 0.0)
        well_plane = (z_fixed, 0.0, 0.0)          # (older 7-spot mode, unused)
        z_track = [z_fixed]                        # --map-each-well: current focus, carried well to well
        recoveries = 0                             # GRBL restarts survived (MAX_RECOVER allowed)
        well_ok = False                            # a well has focused: later wells start near it
        plate_refs = []                            # in-focus sharpness from every well so far
        col_z = {}                                 # last good height per column ("L", "R")
        if resume:                                 # carried over from the stopped scan's wells
            col_z.update({k: hz + v for k, v in resume.get("col_from_home", {}).items()})
            if col_z:
                print("Focus heights from the earlier scan: " + ", ".join(
                    f"{'left' if k == 'L' else 'right'} {v - hz:.2f} mm" for k, v in col_z.items()))

        calib = calibrate(s, cam, size) if a.calibrate else load_calib()
        if calib and calib.get("slack_mm"):
            XY_OVERSHOOT[0] = float(min(1.5, max(0.3, 2 * max(calib["slack_mm"].values()))))
            print(f"Belt slack X {calib['slack_mm'].get('X', 0):.2f} mm, "
                  f"Y {calib['slack_mm'].get('Y', 0):.2f} mm -> overshoot {XY_OVERSHOOT[0]:.2f} mm")
        if not calib:
            print("WARNING: no calibration.json, photos will be taken but not stitched.")
        fx, fy = field_of_view(calib, size)
        fx, fy = a.fov_x or fx, a.fov_y or fy
        sx, sy = fx * (1 - a.overlap), fy * (1 - a.overlap)
        tiles = tiles_for_well(sx, sy, a.radius)
        all_wells = resume["all"] if resume else wells
        info = {"script": os.path.basename(sys.argv[0]), "made": time.strftime("%Y-%m-%d %H:%M:%S"),
                "wells": all_wells, "radius_mm": a.radius, "rotate": a.rotate,
                "size": list(size), "field_of_view_mm": [fx, fy],
                "well_offsets_mm": WELL_OFFSETS, "photos_per_well": len(tiles),
                "argv": saved_argv(all_wells),
                "well_centres_machine_mm": {w: list(well_centre(w, home)) for w in all_wells}}
        if resume:
            info["resumed_from"] = os.path.basename(resume["path"])
            info["kept_wells"] = resume["kept"]
        with open(os.path.join(folder, "scan_info.json"), "w") as f:
            json.dump(info, f, indent=1)
        total = len(tiles) * len(wells)
        print(f"Field of view {fx:.2f} x {fy:.2f} mm (X x Y), step {sx:.2f} x {sy:.2f} mm, "
              f"{len(tiles)} photos per well, {total} in total.")

        t0 = time.time()
        fcsv = open(os.path.join(folder, "focus.csv"), "w")
        fcsv.write("well,what,dx_mm,dy_mm,z_mm_from_home,note\n")
        with open(os.path.join(folder, "positions.csv"), "w") as csv:
            csv.write("file,well,machine_x_mm,machine_y_mm,machine_z_mm\n")
            if resume and resume["kept"]:
                rows_k, focus_k = resume_mod.copy_wells(resume["path"], folder, resume["kept"],
                                                        log=lambda m: print(m, flush=True))
                for ln in rows_k:
                    csv.write(ln + "\n")
                for ln in focus_k:
                    fcsv.write(ln + "\n")
                csv.flush()
                fcsv.flush()
            for wi, w in enumerate(wells):
                tw = time.time()
                cx, cy = well_centre(w, home)
                if surf and wi > 0:                # the tilt is the whole plate's: carry it over
                    pcx, pcy = well_centre(wells[wi - 1], home)
                    corr = (corr[0] + corr[1] * (cx - pcx) + corr[2] * (cy - pcy),
                            corr[1], corr[2])
                if wi > 0:
                    print(f"\n{w}:")
                order = tiles
                refs = None if a.no_recheck else []   # in-focus sharpness at the focus spots
                if a.map_each_well:                # 9 focus spots -> curved surface, then photos
                    tf = time.time()
                    pts = []
                    # Start from the last well in the same column (L or R): the right-hand
                    # wells sit ~0.6 mm higher than the left (2026-11-30/12-02), and
                    # starting FR from FL's height let it lock onto dust under the plate.
                    if w[1:] in col_z:
                        z_track[0] = col_z[w[1:]]
                    for attempt in range(2):
                        try:
                            if refs:
                                refs.clear()
                            pts = measure_well(s, cam, w, home, z_track[0], a, zmin, zmax,
                                               fcsv=fcsv, refs=refs,
                                               first_moves=3)
                            break
                        except GrblStopped as e:
                            recoveries += 1
                            print(f"  GRBL stopped while focusing ({e}); re-homing", flush=True)
                            if recoveries > MAX_RECOVER or attempt:
                                raise
                            recover(s, home)
                    plate_refs.extend(refs or [])
                    surf_w = None
                    if len(pts) >= 3:
                        surf_w, finfo = fit_surface(pts, prefer=z_track[0] if well_ok else None)
                        report_fit(finfo, hz)
                        z_track[0] = finfo["centre"]
                        col_z[w[1:]] = finfo["centre"]
                        well_ok = True
                    else:                          # sparse well: find any cells, focus there
                        zfound, where = find_focus_spiral(s, cam, cx, cy,
                                                          spiral_order(tiles, sx, sy), z_track[0],
                                                          a, zmin, zmax, hz)
                        if zfound is None:
                            print(f"  focused: WARNING nothing to focus on; using Z "
                                  f"{z_track[0] - hz:.3f} mm (last good height)", flush=True)
                        else:
                            z_track[0] = zfound
                            well_ok = True
                    t_focus += time.time() - tf
                    since, refocused, zs_seen = 0, 0, [z_track[0]]
                    prev = (0.0, 0.0)
                    fpts = []

                    def base(dx, dy, sw=surf_w):
                        return sw(dx, dy) if sw is not None else z_track[0]
                elif surf:
                    corr = check_plane(s, cam, surf, w, home, corr, a, zmin, zmax, fcsv,
                                       mp["points"])
                    a0, bt, ct = corr
                    fcsv.write(f"{w},correction,0,0,,height {1000 * a0:+.0f} um tilt "
                               f"{1000 * bt:+.1f}/{1000 * ct:+.1f} um/mm\n")
                    base = lambda dx, dy, cx=cx, cy=cy, a0=a0, bt=bt, ct=ct: (
                        hz + surf(cx + dx - hx, cy + dy - hy) + a0 + bt * dx + ct * dy)
                elif not a.map_each_well:
                    base = lambda dx, dy, zf=z_fixed: zf
                zf = FocusMap(base)
                done = []                          # (i, dx, dy, x, y, z, name, dark, q)
                for i, (dx, dy) in enumerate(order):
                    x, y = cx + dx, cy + dy
                    while True:                    # GRBL restarted? re-home and redo this photo
                        try:
                            move(s, x, y, a.feed)
                            z = zf(dx, dy)
                            if surf and a.af_every > 0 and i % a.af_every == 0:
                                zl = fine_focus(s, cam, z, zmin, zmax)
                                if zl is not None:
                                    r = zf.add(dx, dy, zl)
                                    z = zl
                                    fcsv.write(f"{w},refocus,{dx:.2f},{dy:.2f},{zl - hz:.4f},"
                                               f"{1000 * r:+.0f} um from map\n")
                            move_z(s, z)
                            time.sleep(a.settle)
                            img = grab(cam)
                            name = f"{w}_{i:04d}.jpg"
                            writer.put(os.path.join(folder, name), img)
                            if a.map_each_well and a.refocus_every <= 0:
                                dark, q = None, CHECK.submit(tile_quality, img)   # in the background
                            else:
                                dark, q = tile_quality(img)
                            if a.map_each_well:            # refocus about every 10th photo with cells
                                since += 1
                                if math.hypot(dx - prev[0], dy - prev[1]) > 2.5 * max(sx, sy):
                                    since = a.refocus_every    # long jump across the well: refocus soon
                                prev = (dx, dy)
                                if a.refocus_every > 0 and since >= a.refocus_every \
                                        and dark is not None and dark >= CONTENT_GOOD:
                                    since = 0
                                    zl = fine_focus(s, cam, z, zmin, zmax)
                                    if zl is not None:
                                        refocused += 1
                                        zs_seen.append(zl)
                                        if abs(zl - z) > 0.02:     # moved noticeably: retake this one
                                            move_z(s, zl)
                                            time.sleep(a.settle)
                                            img = grab(cam)
                                            writer.put(os.path.join(folder, name), img)
                                            dark, q = tile_quality(img)
                                            fcsv.write(f"{w},refocus,{dx:.2f},{dy:.2f},{zl - hz:.4f},"
                                                       f"{1000 * (zl - z):+.0f} um, photo retaken\n")
                                            z = zl
                                        z_track[0] = zl
                                        fpts.append((dx, dy, zl))
                            break
                        except GrblStopped as e:
                            recoveries += 1
                            print(f"  GRBL stopped at photo {taken + 1} ({e}); re-homing and "
                                  f"carrying on (recovery {recoveries} of {MAX_RECOVER})", flush=True)
                            if recoveries > MAX_RECOVER:
                                raise
                            recover(s, home)
                    done.append((i, dx, dy, x, y, z, name, dark, q))
                    csv.write(f"{name},{w},{x:.3f},{y:.3f},{z:.4f}\n")
                    csv.flush()
                    taken += 1
                    if taken % 20 == 0:
                        el = time.time() - t0
                        print(f"  {taken}/{total}  {el / 60:4.1f} min, "
                              f"~{el / taken * (total - taken) / 60:.1f} min left", flush=True)

                if a.map_each_well and a.refocus_every > 0:
                    print(f"  refocused {refocused} times while scanning, focus range "
                          f"{1000 * (max(zs_seen) - min(zs_seen)):.0f} um", flush=True)
                done = [d if d[7] is not None else d[:7] + tuple(d[8].result()) for d in done]
                # ---- blur check: re-shoot only the photos that came out soft
                cont = [d for d in done if d[7] >= CONTENT_MIN
                        and inside_fraction(d[1], d[2], fx, fy) >= 0.4]   # mostly in the well
                checked = surf or a.map_each_well
                if checked and not a.no_recheck and len(cont) >= 4:
                    # Yardstick: how sharp this well's photos are when truly in focus (taken
                    # at the focus spots), not the well's average, which is itself blurry
                    # when the whole well is off (BR, 2026-11-30). Falls back to the other
                    # wells' spots, then to the old "70% of the well's average".
                    med = float(np.median([d[8] for d in cont]))
                    spot_ref = (float(np.median(refs)) if len(refs) >= 3 else
                                float(np.median(plate_refs)) if len(plate_refs) >= 3 else None)
                    if spot_ref:
                        ref = max(med, spot_ref)
                        thr = SHARP_RATIO * ref
                    else:
                        ref, thr = med, BLUR_RATIO * med
                    soft = sorted([d for d in cont if d[8] < thr], key=lambda d: d[8])
                    cap = max(3, int(a.reshoot_max * len(tiles)))
                    if spot_ref:
                        print(f"  sharpness: in-focus spots {spot_ref:.4f}, typical photo here "
                              f"{med:.4f}, 'soft' below {thr:.4f}", flush=True)
                    if soft:
                        print(f"  {len(soft)} of {len(cont)} photos with cells look soft, "
                              f"re-shooting up to {min(len(soft), cap)}...", flush=True)
                    # Re-shoot worst first. After SAMPLE tries, look at what happened:
                    # hardly any got clearly sharper -> they were as sharp as they get (on
                    # 2026-11-30 most "soft" photos were; re-shooting them all doubled the
                    # scan time) -> stop. Sharper, and focus consistently off the map ->
                    # the map is off: measure the well again, retake the rest at its height.
                    fixed = still = tried = 0
                    offs, gains = [], []             # focus offsets found; 1 = came out sharper
                    surf_w2 = None
                    z_taken = {d[0]: d[5] for d in done}
                    try:
                        for i, dx, dy, x, y, z, name, dark, q in soft[:cap]:
                            if tried and tried % RESHOOT_SAMPLE == 0:
                                recent = sum(gains[-RESHOOT_SAMPLE:])
                                if recent < 0.25 * RESHOOT_SAMPLE:
                                    print(f"  re-shooting isn't helping ({recent} of the last "
                                          f"{RESHOOT_SAMPLE} came out clearly sharper); keeping "
                                          f"the rest", flush=True)
                                    break
                                off = float(np.median(offs)) if offs else 0.0
                                if (tried == RESHOOT_SAMPLE and a.map_each_well and len(cont) >= 10
                                        and abs(off) >= 0.025
                                        and len(soft) > REMEASURE_FRAC * len(cont)):
                                    print(f"  focus is {1000 * off:+.0f} um off the map here: "
                                          f"measuring this well's focus again", flush=True)
                                    pts2 = measure_well(s, cam, w, home, z_track[0] + off, a,
                                                        zmin, zmax, fcsv=fcsv)
                                    if len(pts2) >= 3:
                                        surf_w2, finfo2 = fit_surface(pts2, prefer=z_track[0] + off)
                                        report_fit(finfo2, hz)
                                        moved = np.median([abs(surf_w2(d[1], d[2]) - z_taken[d[0]])
                                                           for d in soft])
                                        if moved < 0.02:   # same map as before: it wasn't the map
                                            print("  (the map came out the same; carrying on "
                                                  "photo by photo)", flush=True)
                                            surf_w2 = None
                            if surf_w2 is not None:
                                z = surf_w2(dx, dy)
                            move(s, x, y, a.feed)
                            tried += 1
                            z0 = z_taken[i]                # height it was first taken at
                            img = None
                            if abs(z - z0) >= 0.02:        # re-measured surface: try its height first
                                move_z(s, z)
                                time.sleep(a.settle)
                                img = grab(cam)
                                _, q2 = tile_quality(img)
                                zl = z
                                if q2 < thr:
                                    img = None
                            if img is None:
                                zl = spot_focus(s, cam, z, zmin, zmax)
                                if zl is None or abs(zl - z0) < 0.02:
                                    gains.append(0)
                                    continue               # it was in focus; just faint cells
                                offs.append(zl - z0)
                                move_z(s, zl)
                                time.sleep(a.settle)
                                img = grab(cam)
                                _, q2 = tile_quality(img)
                            if q2 < thr:                   # still soft: one wide search from here
                                zw, _ = autofocus(s, cam, zl, zmin, zmax, half=WIDE_HALF, moves=1)
                                if zw is not None and abs(zw - zl) >= 0.02:
                                    move_z(s, zw)
                                    time.sleep(a.settle)
                                    img2 = grab(cam)
                                    _, q3 = tile_quality(img2)
                                    if q3 > q2:
                                        img, q2, zl = img2, q3, zw
                            gains.append(int(q2 >= 1.2 * q))
                            if q2 <= q:
                                continue                   # no better than the first photo: keep it
                            writer.put(os.path.join(folder, name), img)
                            fixed += 1
                            still += q2 < thr
                            fcsv.write(f"{w},reshoot,{dx:.2f},{dy:.2f},{zl - hz:.4f},"
                                       f"{name} was {1000 * (z0 - zl):+.0f} um off, sharpness "
                                       f"{q / ref:.2f}->{q2 / ref:.2f}\n")
                    except GrblStopped as e:          # skip the rest of the re-shoots
                        recoveries += 1
                        print(f"  GRBL stopped during re-shoots ({e}); re-homing", flush=True)
                        if recoveries > MAX_RECOVER:
                            raise
                        recover(s, home)
                    if soft:
                        print(f"  re-shot {fixed} of {tried} tried"
                              + (f" ({still} still a bit soft)" if still else ""), flush=True)
                elif checked and not a.no_recheck:
                    print("  blur check skipped (too few photos with cells in them)")
                fcsv.flush()
                print(f"  {w} done in {(time.time() - tw) / 60:.1f} min")
        fcsv.close()
        t_photos = time.time() - t0
        print(f"\nScan done: {taken} photos in {t_photos / 60:.1f} min")
        finished = True
        send(s, f"G53 G0 X{hx:.3f} Y{hy:.3f}")
        position(s)
    except KeyboardInterrupt:
        print("\nStopped. Halting the stage...")
        s.write(b"!"); time.sleep(0.3); s.write(b"\x18"); time.sleep(1)
    except OSError as e:
        save_error = str(e)
        print(f"\nSAVE FAILED: {e}. Halting the stage...")
        s.write(b"!"); time.sleep(0.3); s.write(b"\x18"); time.sleep(1)
    finally:
        writer.close()
        cam.stop()
        cam.close()
        s.close()
    if save_error or writer.error:
        print(f"Scan stopped because a photo couldn't be saved. Photos up to that point "
              f"are in {folder}")
        sys.exit(3)

    calib = load_calib()
    if os.path.exists(CALIB_FILE):
        shutil.copy2(CALIB_FILE, folder)
    if taken and calib and a.stitch:
        ts = time.time()
        stitch_folder(folder, calib, align=not a.no_align, rotate=a.rotate)
        t_stitch = time.time() - ts
    t_pack = time.time()
    result = folder
    if taken and not a.keep_folder:
        print("PACKING", flush=True)
        old = signal.signal(signal.SIGINT, signal.SIG_IGN)   # a Stop now would only spoil the file
        try:
            result = clonescan.pack(folder, complete=finished,
                                    log=lambda m: print(m, flush=True))
            print(f"SCAN_FILE: {result}", flush=True)
        except OSError as e:
            print(f"Couldn't pack the scan into one file ({e}). "
                  f"The photos are safe in {folder}", flush=True)
        finally:
            signal.signal(signal.SIGINT, old)
    t_pack = time.time() - t_pack
    print("\nTime taken:")
    print(f"  homing + camera start  {t_home / 60:5.1f} min")
    if a.focus_once:
        print(f"  focusing (once)        {t_focus / 60:5.1f} min")
    print(f"  photos                 {t_photos / 60:5.1f} min   ({taken} photos, "
          f"{t_photos / max(taken, 1):.2f} s each)")
    if a.stitch:
        print(f"  stitching              {t_stitch / 60:5.1f} min")
    if result != folder:
        print(f"  packing into one file  {t_pack / 60:5.1f} min")
    print(f"  TOTAL                  {(time.time() - T0) / 60:5.1f} min")
    print(f"\nEverything is in {result}")
    if a.out:
        print("It's on the USB stick: press Eject in the app, then plug the stick into the laptop.")
    else:
        print("Copy to the laptop (in Windows PowerShell):")
        ip = (os.popen("hostname -I").read().split() or ["<Pi IP>"])[0]
        print(f'  scp -r geofreyjohn@{ip}:~/scans/{os.path.basename(result)} '
              f'"C:\\My Documents\\Incubot\\scans"')
    if not a.stitch:
        print("Then stitch it on the laptop:  python analysis\\stitch_scan.py <scan file>")


# ---------------------------------------------------------------- main
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--make-map", action="store_true",
                   help="focus 19 spots per well and save the plate shape (do once)")
    p.add_argument("--wells", default=",".join(ORDER), help="e.g. FR or BL,BR")
    p.add_argument("--fov-x", type=float, default=None,
                   help="mm, field of view along X (default: from calibration)")
    p.add_argument("--fov-y", type=float, default=None,
                   help="mm, field of view along Y (default: from calibration)")
    p.add_argument("--overlap", type=float, default=0.10, help="0.10 = 10%%")
    p.add_argument("--settle", type=float, default=0.3, help="s wait before each photo")
    p.add_argument("--feed", type=float, default=3000, help="mm/min between tiles")
    p.add_argument("--full", action="store_true", help="3280x2464 photos (slower, 4x bigger)")
    p.add_argument("--calibrate", action="store_true",
                   help="measure the camera at the first well before scanning")
    p.add_argument("--stitch-only", metavar="FOLDER", help="just stitch an earlier scan")
    p.add_argument("--no-align", action="store_true",
                   help="stitch by stage positions only, no image matching")
    p.add_argument("--radius", type=float, default=None,
                   help="mm around each well centre to photograph (default 19, or 18 once "
                        "well_offsets.json exists; the well itself is 17.4)")
    p.add_argument("--stitch", action="store_true", help="also stitch on the Pi (slow)")
    p.add_argument("--map-each-well", action="store_true",
                   help="per well: find focus spiralling out from the middle, photograph in a "
                        "spiral, refocus every --refocus-every photos that have cells (no map needed)")
    p.add_argument("--refocus-every", type=int, default=0,
                   help="with --map-each-well: also refocus after this many photos "
                        "(default 0 = never: the 9-spot surface was as sharp, and much faster)")
    p.add_argument("--check-points", type=int, default=5, choices=(5, 7),
                   help="focus check points per well (default 5)")
    p.add_argument("--reshoot-max", type=float, default=RESHOOT_MAX,
                   help="largest fraction of a well that may be re-shot (default 1.0 = all)")
    p.add_argument("--z", type=float, default=None,
                   help="rough focus height, mm up from home (default: from the focus map)")
    p.add_argument("--rotate", type=int, default=OUTPUT_ROTATE, choices=(0, 90, 180, 270),
                   help="turn the stitched pictures (default 180: camera is turned 180)")
    p.add_argument("--no-af", action="store_true", help="no focusing, scan everything at --z")
    p.add_argument("--focus-once", action="store_true",
                   help="one autofocus at the first well centre, every photo at that height")
    p.add_argument("--af-every", type=int, default=0,
                   help="also re-focus every N photos (0 = never, default)")
    p.add_argument("--no-recheck", action="store_true", help="skip the blur check and re-shoots")
    p.add_argument("--out", default=None,
                   help="save the scan folder here (e.g. the USB stick) instead of ~/scans")
    p.add_argument("--name", default="", help="plate name, added to the scan folder name")
    p.add_argument("--resume", metavar="SCAN", default=None,
                   help="continue a stopped scan (.clonescan or folder): its finished wells "
                        "are kept, the rest scanned; saved as a new <plate>-continued scan")
    p.add_argument("--redo", metavar="WELLS", default=None,
                   help="with --resume: image just these wells (e.g. BL,FR) and copy the "
                        "other finished wells; saved as a new <plate>-redo scan")
    p.add_argument("--keep-folder", action="store_true",
                   help="leave the photos as a folder instead of packing them into one "
                        ".clonescan file")
    a = p.parse_args()
    if os.path.exists(OFFSETS_FILE):
        try:
            with open(OFFSETS_FILE) as f:
                offs = json.load(f)
            for w, (ox, oy) in offs.items():
                if w in WELLS and abs(ox) < 4 and abs(oy) < 4:
                    WELLS[w] = (WELLS[w][0] + ox, WELLS[w][1] + oy)
                    WELL_OFFSETS[w] = [ox, oy]
            print(f"Well centres corrected from {OFFSETS_FILE}")
        except Exception as e:
            print(f"(couldn't read {OFFSETS_FILE}: {e})")
    if a.radius is None:
        a.radius = 18.0 if WELL_OFFSETS else 19.0

    if a.stitch_only:
        calib = load_calib()
        if not calib:
            sys.exit("No calibration.json yet. Run with --calibrate first.")
        stitch_folder(os.path.expanduser(a.stitch_only), calib, align=not a.no_align,
                      rotate=a.rotate)
        return

    wells = [w.strip().upper() for w in a.wells.split(",") if w.strip()]
    bad = [w for w in wells if w not in WELLS]
    if bad:
        sys.exit(f"Unknown well {bad[0]}. Use: {', '.join(WELLS)}")
    size = (3280, 2464) if a.full else SIZE
    resume = None
    if a.resume:
        resume, wells = plan_resume(a, size)
    if a.z is None:                        # start height: from the focus map if there is one
        m = load_map()
        zs = [p[3] for p in (m or {}).get("points", []) if p[0] == wells[0]] or \
             [p[3] for p in (m or {}).get("points", [])]
        a.z = float(np.median(zs)) if zs else Z_DEFAULT
        print(f"Start height {a.z:.2f} mm" + (" (from the focus map)" if zs else " (default)"))
    if a.make_map:
        make_map(a, wells, size)
    else:
        scan(a, wells, size, resume)


def plan_resume(a, size):
    """Which wells of the stopped scan are finished (kept) and which to scan."""
    st = resume_mod.scan_state(os.path.expanduser(a.resume))
    if st is None:
        sys.exit(f"Can't read the stopped scan {a.resume}")
    calib = load_calib()
    fx, fy = field_of_view(calib, size)
    fx, fy = a.fov_x or fx, a.fov_y or fy
    n = len(tiles_for_well(fx * (1 - a.overlap), fy * (1 - a.overlap), a.radius))
    all_w = [w for w in st["wells"] if w in WELLS]
    if a.redo:                                 # chosen wells only, the rest copied
        redo = [w.strip().upper() for w in a.redo.split(",") if w.strip()]
        bad = [w for w in redo if w not in WELLS]
        if bad or not redo:
            sys.exit(f"--redo: unknown well {bad[0] if bad else '(none given)'}")
        kept = [w for w in all_w if w not in redo and st["counts"].get(w, 0) == n]
        todo = [w for w in WELLS if w in redo]
        all_w = [w for w in WELLS if w in kept or w in todo]
        a.name = resume_mod.base_plate(st["plate"]) + resume_mod.REDO
        dropped = [w for w in st["wells"] if w not in kept and w not in todo]
        print(f"Redoing {', '.join(todo)} of {st['name']}; keeping {', '.join(kept) or 'no wells'}"
              + (f"; leaving out unfinished {', '.join(dropped)}" if dropped else ""), flush=True)
    else:
        kept = [w for w in all_w if st["counts"].get(w, 0) == n]
        todo = [w for w in all_w if w not in kept]
        if not todo:                           # nothing left: take the last well again
            todo = [all_w[-1]]
            kept = all_w[:-1]
        a.name = resume_mod.base_plate(st["plate"]) + resume_mod.CONTINUED
        print(f"Resuming {st['name']}: keeping {', '.join(kept) or 'no wells'} "
              f"({n} photos each), scanning {', '.join(todo)}", flush=True)
    col = {}                                   # focus height per column from the old scan
    try:
        sc = clonescan.Scan(st["path"])
        for ln in sc.read_text("focus.csv").splitlines()[1:]:
            f = ln.split(",")
            if len(f) > 4 and f[1] == "well-focus" and f[4]:
                col.setdefault(f[0][1:], []).append(float(f[4]))
    except Exception:
        pass
    col = {k: float(np.median(v)) for k, v in col.items() if v}
    return {"path": st["path"], "kept": kept, "all": all_w, "col_from_home": col}, todo


if __name__ == "__main__":
    main()
