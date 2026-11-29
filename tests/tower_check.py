"""G-code checks of the calibration tower, used by forward_check.py. Expectations come from the job file:
the M104 of each band is on the band's first layer, and a brim is printed for a warping filament type (or when the job asks for one) and
not otherwise."""
import harness
from bambu3mf import job as jobmod


def checks(jobfile, gcodes):
    """[(name, ok, detail)] for a [temperature_tower] shape = "calibration" job."""
    job = jobmod.load_job(jobfile)
    temps = job.calibration["temps"]
    if not gcodes:
        return [("tower", False, "no G-code (NOT CHECKED)")]
    # band k (2 = second from the bottom) starts at z = 2 + 8 (k - 1); its first 0.2 mm layer prints at that z + 0.2
    want = [(2.0 + 8.0 * (k - 1) + 0.2, temps[k - 1]) for k in range(2, len(temps) + 1)]
    ok, d = harness.check_temps(harness.parse_body(gcodes[0]), want)
    out = [("M104 at each band (%d changes)" % len(want), ok and bool(want), d)]
    brim_z = []
    z = 0.0
    with open(gcodes[0], encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("; Z_HEIGHT:"):
                z = float(line.split(":")[1])
            elif line.startswith("; FEATURE: Brim"):
                brim_z.append(z)
    warping = job.calibration["filament_type"] in jobmod.WARPING_TYPES
    asked = str(job.settings.get("brim_type", "")) in ("outer_only", "inner_only", "outer_and_inner")
    if warping or asked:
        out.append(("brim printed (%s)" % job.calibration["filament_type"], bool(brim_z) and max(brim_z) <= 0.2 + 1e-6,
                    "%d brim feature block(s) at z %s" % (len(brim_z), sorted(set(brim_z))[:3])))
    else:
        out.append(("no brim (%s)" % job.calibration["filament_type"], not brim_z, "%d brim feature block(s)" % len(brim_z)))
    return out
