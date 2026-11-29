"""Read the temperature number back from a calibration tower label mesh (used by test_tower_features.py)."""
from bambu3mf import calibration as cal

STD = {"0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg", "5": "acdfg", "6": "acdefg", "7": "abc", "8": "abcdefg",
       "9": "abcdfg"}                                                                # written out here, not taken from the module


def _inside(mesh, x, z, y0):
    """Winding number around (x, y0, z): a ray along +y through the triangles that lie in planes y = const."""
    w = 0
    v, t = mesh.v, mesh.t
    for i in range(0, len(t), 3):
        a, b, c = [(v[t[i + k] * 3], v[t[i + k] * 3 + 1], v[t[i + k] * 3 + 2]) for k in range(3)]
        if not (a[1] == b[1] == c[1]) or a[1] <= y0:
            continue
        n = (b[0] - a[0]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[0] - a[0])

        def side(p, q):
            return (q[0] - p[0]) * (z - p[2]) - (q[2] - p[2]) * (x - p[0])
        s = (side(a, b), side(b, c), side(c, a))
        if all(q >= 0 for q in s) or all(q <= 0 for q in s):
            w += 1 if n < 0 else -1
    return w


def read_label(mesh, temp, k):
    """The number read from the label mesh of band k, by looking at the seven segment centers of each digit cell."""
    zc = cal.band_bottom(k) + cal.BAND_H / 2
    y = cal.Y0 + cal.CUT_DEPTH / 2
    h, out = cal.STROKE, ""
    for _ch, x0 in cal.digit_cells(str(temp)):
        top, bot, xr = zc + cal.DIGIT_H / 2, zc - cal.DIGIT_H / 2, x0 + cal.DIGIT_W
        pos = {"a": (x0 + cal.DIGIT_W / 2, top - h / 2), "g": (x0 + cal.DIGIT_W / 2, zc), "d": (x0 + cal.DIGIT_W / 2, bot + h / 2),
               "f": (x0 + h / 2, zc + cal.DIGIT_H / 4), "b": (xr - h / 2, zc + cal.DIGIT_H / 4),
               "e": (x0 + h / 2, zc - cal.DIGIT_H / 4), "c": (xr - h / 2, zc - cal.DIGIT_H / 4)}
        on = {s for s in "abcdefg" if _inside(mesh, pos[s][0], pos[s][1], y) != 0}
        out += next((d for d, segs in STD.items() if set(segs) == on), "?")
    return out
