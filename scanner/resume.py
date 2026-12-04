"""Scans that stopped before the end: find the last one on the stick, see which
wells it finished, and copy those wells into a continued scan.

Used by plate_scan.py --resume (and sim_job.py), and by the scanner page, which
offers Resume / Start again / Delete for the newest scan if it didn't finish.
The stopped scan itself is only ever read here; Delete is done by the server.
"""
import csv
import io
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "analysis"))
import clonescan  # noqa: E402

CONTINUED = "-continued"
REDO = "-redo"
WELL_ORDER = ["BL", "BR", "MR", "ML", "FL", "FR"]


def plate_of(name):
    """'2026-12-04_101100_Gl261-IS-6gy(.clonescan)' -> 'Gl261-IS-6gy'."""
    base = name[:-len(clonescan.EXT)] if name.endswith(clonescan.EXT) else name
    m = re.match(r"\d{4}-\d{2}-\d{2}_\d{6}_?(.*)$", base)
    return m.group(1) if m else base


def base_plate(plate):
    """The plate name without the '-continued' a resume adds."""
    changed = True
    while changed:
        changed = False
        for suf in (CONTINUED, REDO):
            if plate.endswith(suf):
                plate, changed = plate[:-len(suf)], True
    return plate


def scan_state(path):
    """What a scan holds: wells, photos per well, which wells are finished, and the
    settings it was started with. None if it isn't a readable scan."""
    try:
        s = clonescan.Scan(path)
        info = s.read_json("scan_info.json", {}) or {}
        rows = list(csv.DictReader(io.StringIO(s.read_text("positions.csv")))) \
            if s.has("positions.csv") else []
    except Exception:
        return None
    wells = info.get("wells") or s.manifest.get("wells") or \
        list(dict.fromkeys(r["well"] for r in rows))
    counts = {}
    for r in rows:
        counts[r["well"]] = counts.get(r["well"], 0) + 1
    per = info.get("photos_per_well")
    complete = bool(s.manifest.get("complete")) if s.zip is not None else False
    started = [w for w in wells if counts.get(w)]
    if per:
        done = [w for w in wells if counts.get(w, 0) >= per]
    elif complete:
        done = started
    else:                     # older scans: a well is done if a later well was started
        done = started[:-1]
    name = os.path.basename(path.rstrip("/\\"))
    return {"path": path, "name": name, "plate": plate_of(name), "packed": s.zip is not None,
            "complete": complete, "wells": wells, "counts": counts, "photos_per_well": per,
            "done": done, "cut": next((w for w in wells if w not in done), None),
            "made": info.get("made") or s.manifest.get("made"), "argv": info.get("argv"),
            "photos": len(rows)}


def last_unfinished(root):
    """The newest scan in the stick's Clonetron folder, if it didn't finish."""
    if not root or not os.path.isdir(root):
        return None
    names = sorted((n for n in os.listdir(root)
                    if re.match(r"\d{4}-\d{2}-\d{2}_\d{6}", n) and not n.endswith(".part")),
                   reverse=True)
    for n in names:
        p = os.path.join(root, n)
        if os.path.isdir(p):
            if os.path.exists(p + clonescan.EXT):          # packed already (leftover folder)
                continue
            if not os.path.exists(os.path.join(p, "scan_info.json")):
                continue
        elif not n.endswith(clonescan.EXT):
            continue
        st = scan_state(p)
        if st is None:
            return None
        return None if st["complete"] else st
    return None


def argv_for(st, out, resume, redo=None):
    """plate_scan.py arguments to run a stopped scan again (resume=False), continue
    it (resume=True), or image only the wells in `redo` again, saving to `out`."""
    old = list(st.get("argv") or [])
    if not old:                                            # scans made before argv was saved
        old = ["--wells", ",".join(st["wells"]), "--name", base_plate(st["plate"]),
               "--map-each-well", "--no-recheck"]
    clean, skip = [], False
    for x in old:
        if skip:
            skip = False
            continue
        if x in ("--out", "--resume", "--redo"):
            skip = True
            continue
        clean.append(x)
    if "--name" in clean:                                  # always the plain plate name
        i = clean.index("--name")
        if i + 1 < len(clean):
            clean[i + 1] = base_plate(clean[i + 1])
    clean = ["--out", out] + clean
    if resume or redo:
        clean += ["--resume", st["path"]]
    if redo:
        clean += ["--redo", ",".join(redo)]
    return clean


def copy_wells(path, folder, wells, log=print):
    """Copy the photos, positions.csv rows and focus.csv lines of `wells` from the
    stopped scan into the new scan folder. Returns (position rows, focus lines)."""
    s = clonescan.Scan(path)
    rows = [r for r in csv.DictReader(io.StringIO(s.read_text("positions.csv")))
            if r["well"] in wells]
    focus = []
    if s.has("focus.csv"):
        focus = [ln for ln in s.read_text("focus.csv").splitlines()[1:]
                 if ln.split(",", 1)[0] in wells]
    log(f"Copying {len(rows)} photos of the finished wells ({', '.join(wells)}) "
        f"from {os.path.basename(path)}...")
    for i, r in enumerate(rows, 1):
        with open(os.path.join(folder, r["file"]), "wb") as f:
            f.write(s.read_bytes(r["file"]))
        if i % 200 == 0:
            log(f"  copied {i}/{len(rows)}")
    lines = [f"{r['file']},{r['well']},{r['machine_x_mm']},{r['machine_y_mm']},{r['machine_z_mm']}"
             for r in rows]
    return lines, focus


def delete_scan(path):
    if os.path.isdir(path):
        shutil.rmtree(path)
    else:
        os.remove(path)
