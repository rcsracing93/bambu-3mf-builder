#!/usr/bin/env python3
"""Calibration tower features (1.4.0): bridge span, overhang angles, thin fin and pins measured from the mesh; no shared vertices;
digit labels for several 3-digit ranges; the brim and seam object settings per material class, and job values that win.
Run: python3 -I tests/test_tower_features.py"""
import json, math, os, sys, tempfile, zipfile
import xml.etree.ElementTree as ET
H = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(H)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, H)
os.environ["SOURCE_DATE_EPOCH"] = "1700000000"
from bambu3mf.job import load_job
from bambu3mf import package, calibration as cal, validate, summary

fails = []
count = [0]


def check(name, cond, extra=""):
    count[0] += 1
    print(("ok   " if cond else "FAIL ") + name + ((" - " + str(extra)[:300]) if (extra and not cond) else ""))
    if not cond:
        fails.append(name)


# ---- geometry, measured from the finished mesh ------------------------------------------------
def verts(m):
    return [(m.v[i], m.v[i + 1], m.v[i + 2]) for i in range(0, len(m.v), 3)]


def tris(m):
    v = verts(m)
    return [(v[m.t[i]], v[m.t[i + 1]], v[m.t[i + 2]]) for i in range(0, len(m.t), 3)]


def shells(m):
    """Connected components: [(vertex list, triangle list)]."""
    parent = list(range(len(m.v) // 3))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for i in range(0, len(m.t), 3):
        r = find(m.t[i])
        for j in (1, 2):
            parent[find(m.t[i + j])] = r
    v = verts(m)
    out = {}
    for i in range(0, len(m.t), 3):
        r = find(m.t[i])
        e = out.setdefault(r, (set(), []))
        e[0].update(m.t[i:i + 3])
        e[1].append(tuple(v[k] for k in m.t[i:i + 3]))
    return [([v[k] for k in sorted(ids)], t) for ids, t in out.values()]


def bbox(pts):
    return tuple(min(p[i] for p in pts) for i in range(3)), tuple(max(p[i] for p in pts) for i in range(3))


def ray_x_hits(t_list, y, z):
    """x of every crossing of the line (y, z) = const with the triangles, with the x sign of the normal."""
    out = []
    for a, b, c in t_list:
        u = [b[i] - a[i] for i in range(3)]
        w = [c[i] - a[i] for i in range(3)]
        n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
        if abs(n[0]) < 1e-12:
            continue
        s = []
        for p, q in ((a, b), (b, c), (c, a)):
            s.append((q[1] - p[1]) * (z - p[2]) - (q[2] - p[2]) * (y - p[1]))
        if all(x > 0 for x in s) or all(x < 0 for x in s):
            x = a[0] - (n[1] * (y - a[1]) + n[2] * (z - a[2])) / n[0]
            out.append((x, 1 if n[0] > 0 else -1))
    return sorted(out)


def solid_spans(shell_list, y, z):
    """Merged x intervals that are inside any shell, on the line (y, z)."""
    spans = []
    for _v, t in shell_list:
        hits = ray_x_hits(t, y, z)
        xs = []
        for x, _s in hits:                                    # a shared diagonal can report one crossing twice
            if not xs or x - xs[-1] > 1e-7:
                xs.append(x)
        spans += [(xs[i], xs[i + 1]) for i in range(0, len(xs) - 1, 2)]
    merged = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1] + 1e-9:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


for temps in ([280, 275, 270, 265, 260, 255, 250], [230, 225, 220, 215, 210], [240], [300 - 5 * i for i in range(20)]):
    n = len(temps)
    body, labels = cal.build_tower(temps)
    tag = "%d bands" % n
    sl = shells(body)
    check("%s: body is closed manifold, no degenerate triangle, positive volume" % tag,
          body.edge_report() == (0, 0, 0) and body.degenerate() == 0 and body.volume() > 0, body.edge_report())
    keys = verts(body)
    check("%s: no two vertices at one place (shells share no vertex), %d vertices" % (tag, len(keys)),
          len({tuple(round(c, 4) for c in p) for p in keys}) == len(keys))
    check("%s: %d shells = base, wall, support, wedge + (roof, 2 pins, fin) per band" % (tag, len(sl)), len(sl) == 4 + 4 * n, len(sl))
    measured = 0
    for k in range(1, n + 1):
        zb = 2.0 + 8.0 * (k - 1)
        # bridge: just under the roof slab (above the pins and fin), the open span between label wall and support wall
        sp = solid_spans(sl, 5.5, zb + 6.0)
        gaps = [(sp[i][1], sp[i + 1][0]) for i in range(len(sp) - 1)]
        widest = max((b - a for a, b in gaps), default=0)
        check("%s band %d: bridge span is 15.0 mm (%.4f)" % (tag, k, widest), abs(widest - 15.0) < 1e-6, gaps)
        under = solid_spans(sl, 5.5, zb + 8.0 - 1.2 + 0.05)
        check("%s band %d: the roof slab closes the span, 1.2 mm thick" % (tag, k),
              any(a < -4.2 and b > 10.8 for a, b in under) and not any(a < -4.2 and b > 10.8 for a, b in solid_spans(sl, 5.5, zb + 6.75)),
              under)
        measured += 1
    check("%s: bridge measured in %d bands" % (tag, measured), measured == n)
    # pins and fin: the shells inside the slot that are not roof slabs
    pins = [bbox(v) for v, _t in sl if len(v) == 34]
    check("%s: %d pins of 3 mm" % (tag, len(pins)), len(pins) == 2 * n and all(abs((hi[0] - lo[0]) - 3.0) < 1e-6 for lo, hi in pins))
    xs = sorted({round((lo[0] + hi[0]) / 2, 4) for lo, hi in pins})
    check("%s: pin pair is 6 mm apart in x, 3 mm clear gap facing the front" % tag, len(xs) == 2 and abs(xs[1] - xs[0] - 6.0) < 1e-6, xs)
    fins = [bbox(v) for v, _t in sl if len(v) == 8 and abs((bbox(v)[1][0] - bbox(v)[0][0]) - 1.5) < 1e-6]
    check("%s: %d fins of 1.5 mm, one per band" % (tag, len(fins)), len(fins) == n, len(fins))
    for k, (lo, hi) in enumerate(sorted(fins, key=lambda b: b[0][2]), 1):
        zb = 2.0 + 8.0 * (k - 1)
        check("%s band %d: fin stands on the floor (0.4 mm into it), ends 1.2 mm under the roof" % (tag, k),
              abs(lo[2] - (zb - 0.4)) < 1e-6 and abs(hi[2] - (zb + 5.6)) < 1e-6 and abs((zb + 6.8) - hi[2] - 1.2) < 1e-6, (lo, hi))
        check("%s band %d: fin is 1.5 mm from the right pin and the support wall" % (tag, k),
              abs(lo[0] - (xs[1] + 1.5) - 1.5) < 1e-6 and abs(10.8 - hi[0] - 1.5) < 1e-6, (lo[0], hi[0]))
    check("%s: the fin is right of both pins, so it hides neither the pin gap nor the label wall" % tag,
          min(lo[0] for lo, _h in fins) > max(hi[0] for _l, hi in pins) and min(lo[0] for lo, _h in fins) > cal.WALL_X[1])
    # overhang angles: the downward faces of the wedge, measured from their normals
    wedge = [(v, t) for v, t in sl if abs(bbox(v)[1][0] - 20.8) < 1e-6 and bbox(v)[0][0] > 10.0 and bbox(v)[0][2] >= 2.0 - 1e-9]
    check("%s: one wedge shell" % tag, len(wedge) == 1, len(wedge))
    angles = []
    for a, b, c in wedge[0][1]:
        u = [b[i] - a[i] for i in range(3)]
        w = [c[i] - a[i] for i in range(3)]
        nx, ny, nz = u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]
        if nz < -1e-9 and nx > 1e-9 and abs(ny) < 1e-9:
            angles.append((min(p[0] for p in (a, b, c)), math.degrees(math.atan2(nx, -nz))))
    for x0, want in ((14.8, 45.0), (16.8, 30.0), (18.8, 20.0)):
        got = [g for x, g in angles if abs(x - x0) < 1e-6]
        check("%s: step at x %.1f is %.0f degrees from horizontal, 2 mm long, %d faces measured" % (tag, x0, want, len(got)),
              len(got) >= n and all(abs(g - want) < 1e-3 for g in got), got[:4])
    tip = [p for p in wedge[0][0] if abs(p[0] - 20.8) < 1e-6]
    tops = sorted({p[2] for p in tip})
    want_tops = sorted([2.0 + 8.0 * k for k in range(1, n + 1)])
    check("%s: the wedge top is flat at each band top, and 4.1 mm of material stays at the tip" % tag,
          all(any(abs(t - w) < 1e-6 for t in tops) for w in want_tops)
          and abs((10.0 - min(tops)) - (8.0 - 2 * sum(math.tan(math.radians(d)) for d in (45, 30, 20)))) < 1e-5, tops[:4])
    lo, hi = body.bbox()
    check("%s: footprint 42.2 x 20 mm, height %d mm" % (tag, 2 + 8 * n),
          abs((hi[0] - lo[0]) - 42.2) < 1e-6 and abs((hi[1] - lo[1]) - 20.0) < 1e-6 and abs(hi[2] - (2 + 8 * n)) < 1e-6, (lo, hi))

# ---- labels: 3-digit temperatures read back -------------------------------------------------------
from tower_read import read_label    # noqa: E402
for temps in ([280, 275, 270, 265, 260, 255, 250], [230, 225, 220, 215, 210, 205, 200, 195, 190], [199, 188, 177, 166, 144, 133, 111]):
    _body, labels = cal.build_tower(temps)
    read = [read_label(m, t, k) for k, (t, m) in enumerate(labels, 1)]
    check("labels %d-%d: %d numbers read back" % (temps[0], temps[-1], len(read)), read == [str(t) for t in temps], read)

# ---- object settings per material class ------------------------------------------------------------
tmp = tempfile.mkdtemp()


def make(preset, extra="", filament_extra="", version="2.9.2", name="t"):
    p = os.path.join(tmp, name + ".toml")
    with open(p, "w") as fh:
        fh.write('studio = "%s"\nprinter = "Bambu Lab P1S 0.4 nozzle"\nprocess = "0.20mm Standard @BBL X1C"\n'
                 'plate_type = "Textured PEI Plate"\n[[filament]]\npreset = "%s"\ncolor = "#000000"\n%s%s[temperature_tower]\nshape = "calibration"\n'
                 % (version, preset, filament_extra, extra))
    j = load_job(p)
    out = os.path.join(tmp, name + ".3mf")
    s = package.build(j, out)
    with zipfile.ZipFile(out) as z:
        root = ET.fromstring(z.read("Metadata/model_settings.config"))
        cfg = json.loads(z.read("Metadata/project_settings.config"))
    obj = {m.get("key"): m.get("value") for m in root.find("object").findall("metadata") if m.get("key")}
    return j, s, out, obj, cfg


SEAM = {"override_filament_scarf_seam_setting": "1", "seam_slope_type": "none", "alternate_extra_wall": "0"}
CASES = [("Bambu PLA Basic @BBL P1S 0.4 nozzle", "PLA", None), ("Bambu PETG Basic @BBL X1C", "PETG", None),
         ("Bambu TPU 95A @BBL X1C", "TPU", None), ("Bambu PLA-CF @BBL X1C", "PLA-CF", None),
         ("Bambu ASA @BBL X1C 0.4 nozzle", "ASA", "0.1"), ("Bambu ABS @BBL P1S 0.4 nozzle", "ABS", "0.1"),
         ("Bambu PC @BBL P1S", "PC", "0.1"), ("Bambu PAHT-CF @BBL X1C", "PA-CF", "0.1"), ("Bambu PA6-GF @BBL X1C", "PA-GF", "0.1"),
         ("Bambu PET-CF @BBL X1C", "PET-CF", "0.1"), ("Bambu PETG-CF @BBL X1C 0.4 nozzle", "PETG-CF", "0.25")]
for ver in ("2.8.2", "2.9.1", "2.9.2"):
    for preset, ftype, gap in CASES:
        j, s, out, obj, cfg = make(preset, version=ver)
        tag = "%s %s" % (ver, ftype)
        check("%s: filament type read as %s" % (tag, ftype), j.calibration["filament_type"] == ftype, j.calibration["filament_type"])
        check("%s: scarf seam off and alternate extra wall off on the object" % tag, all(obj.get(k) == v for k, v in SEAM.items()), obj)
        if gap is None:
            check("%s: no brim keys" % tag, not [k for k in obj if k.startswith("brim")], obj)
            check("%s: summary says the builder adds no brim" % tag, "the builder adds none" in summary.format_summary(j, s))
        else:
            got = (obj.get("brim_type"), obj.get("brim_width"), obj.get("brim_object_gap"))
            check("%s: brim outer_only 5 mm gap %s" % (tag, gap), got == ("outer_only", "5", gap), got)
            for text in (summary.format_summary(j, s), summary.format_summary_md(j, s)):
                check("%s: brim in the summary" % tag, "outer_only, 5 mm wide, gap %s mm (added for %s)" % (gap, ftype) in text)
        rep = validate.validate(out, mode="strict")
        check("%s: validates strict, no error" % tag, not rep.errors, [str(f) for f in rep.errors][:3])

# no brim lint for the PETG-CF tower at the builder's 0.25 mm
_j, s, _o, _obj, _c = make("Bambu PETG-CF @BBL X1C 0.4 nozzle")
check("PETG-CF: no PETG brim lint", not [w for w in s.warnings if "PETG fuses" in w], s.warnings)

# ---- the job wins ------------------------------------------------------------------------------
ASA = "Bambu ASA @BBL X1C 0.4 nozzle"


def proc_diff(cfg):
    return cfg["different_settings_to_system"][0].split(";")


_j, s, _o, obj, cfg = make(ASA, '[settings]\nbrim_width = 8\nbrim_object_gap = 0.2\n')
check("job brim_width and gap win: not on the object", "brim_width" not in obj and "brim_object_gap" not in obj and obj.get("brim_type") == "outer_only", obj)
check("job brim values are in the project and in different_settings_to_system",
      cfg["brim_width"] == "8" and cfg["brim_object_gap"] == "0.2" and "brim_object_gap" in proc_diff(cfg), (cfg.get("brim_width"), proc_diff(cfg)))
_j, s, _o, obj, cfg = make(ASA, '[settings]\nbrim_type = "no_brim"\n')
check("job no_brim: no brim keys at all on the object", not [k for k in obj if k.startswith("brim")] and cfg["brim_type"] == "no_brim", obj)
check("job no_brim: summary", "Tower brim: no_brim (from the job" in summary.format_summary(_j, s))
_j, s, _o, obj, cfg = make(ASA, '[settings]\nbrim_type = "outer_and_inner"\n')
check("job brim_type wins, width and gap still filled in", "brim_type" not in obj and obj.get("brim_width") == "5" and cfg["brim_type"] == "outer_and_inner", obj)
_j, _s, _o, obj, cfg = make("Bambu PLA Basic @BBL P1S 0.4 nozzle", '[settings]\nbrim_type = "outer_only"\nbrim_width = 4\n')
check("a job brim on PLA is kept and listed", cfg["brim_type"] == "outer_only" and "brim_type" in proc_diff(cfg) and "brim_type" not in obj, proc_diff(cfg))
for key, val in (("seam_slope_type", '"external"'), ("override_filament_scarf_seam_setting", "true")):
    _j, _s, _o, obj, cfg = make(ASA, '[settings]\n%s = %s\n' % (key, val))
    check("job %s wins: neither scarf key on the object" % key,
          "seam_slope_type" not in obj and "override_filament_scarf_seam_setting" not in obj and key in proc_diff(cfg), (obj, proc_diff(cfg)))
_j, _s, _o, obj, cfg = make(ASA, '[settings]\nalternate_extra_wall = true\n')
check("job alternate_extra_wall wins", "alternate_extra_wall" not in obj and cfg["alternate_extra_wall"] == "1", obj)
_j, _s, _o, obj, cfg = make(ASA, filament_extra='[filament.settings]\nfilament_scarf_seam_type = "external"\n')
check("a filament scarf setting in the job wins", "override_filament_scarf_seam_setting" not in obj and obj.get("alternate_extra_wall") == "0", obj)
_j, _s, _o, obj, cfg = make("Bambu PLA Basic @BBL P1S 0.4 nozzle", name="plain")
check("PLA tower has exactly the three seam and wall keys besides name and extruder",
      sorted(k for k in obj if k not in ("name", "extruder")) == sorted(SEAM), obj)
_j, _s, _o, obj, cfg = make("Bambu PLA Basic @BBL P1S 0.4 nozzle", '[settings]\nseam_slope_type = "all"\n', version="2.9.1", name="w")
check("recipe and job scarf keys stay process settings", cfg["seam_slope_type"] == "all", cfg["seam_slope_type"])

# ---- P1S placement and the 20-band tower ------------------------------------------------------------
for version in ("2.8.2", "2.9.2"):
    p = os.path.join(tmp, "big.toml")
    with open(p, "w") as fh:
        fh.write('studio = "%s"\nprinter = "Bambu Lab P1S 0.4 nozzle"\nprocess = "0.20mm Standard @BBL X1C"\n[[filament]]\n'
                 'preset = "%s"\ncolor = "#000000"\n[temperature_tower]\nshape = "calibration"\nstart = 300\nend = 205\nstep = 5\n' % (version, ASA))
    s = package.build(load_job(p), os.path.join(tmp, "big.3mf"))
    ob = s.objects[0]
    x, y = ob.inst[0]
    x0, y0 = x - ob.w / 2, y - ob.d / 2
    check("%s 20 bands: %g x %g x %g mm" % (version, ob.w, ob.d, ob.h), abs(ob.w - 42.2) < 1e-3 and abs(ob.h - 162) < 1e-3)
    check("%s: front edge Y %.1f >= 16 and clear of X 0-18 / Y 0-28, brim included" % (version, y0),
          y0 - 5.0 >= 16 and not (x0 - 5 < 18 and y0 - 5 < 28))

print("%d checks" % count[0])
print("%d failed" % len(fails) if fails else "all ok")
sys.exit(1 if fails else 0)
