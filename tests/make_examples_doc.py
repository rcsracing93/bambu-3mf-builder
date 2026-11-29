#!/usr/bin/env python3
"""Write docs/examples.md from examples/*.toml: what each job shows, the job file, and what the builder prints.
Usage: python3 tests/make_examples_doc.py [--check]   (--check exits 1 if docs/examples.md is out of date)"""
import io, os, sys, tempfile, contextlib
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from bambu3mf.job import load_job            # noqa: E402
from bambu3mf import package, summary        # noqa: E402

ABOUT = {
    "single_p1s": "One part, one filament, P1S. The smallest useful job.",
    "single_p1p": "Same on a P1P.",
    "single_a1": "Same on an A1.",
    "single_x1c": "Same on an X1 Carbon.",
    "colors_2": "Two colors from two parts. Prime tower and purge volumes are added.",
    "colors_4": "Four colors, one part per color.",
    "colors_8": "Eight colors: eight parts, eight filament slots.",
    "modifier_negative": "A modifier part (80% infill in the lower half) and a negative part (a hole) on one body.",
    "inlay_no_penetration": "Studio 2.9.2: a body part and an inlay part with `color_penetration_cross_parts = false` on the object. The setting acts only on painted color, so these unpainted parts slice the same with it on or off (see references/multicolor.md).",
    "multi_plate": "Two objects on two plates.",
    "pause": "A pause at 10 mm (for example to insert a magnet).",
    "per_object_settings": "Two copies of one mesh with different walls and infill.",
    "height_ranges": "Height ranges: 0.12 mm layers for the bottom 2 mm, 0.08 mm layers and 4 walls for the top 3 mm, 0.2 mm in between.",
    "purge_matrix": "Two colors with a hand-set purge matrix: 1200 mm3 from slot 1 to slot 2 (above 900, so Studio 2.9.2) and 300 mm3 back.",
    "effect_plate": "The 3D Effect Plate (Studio 2.9.2 or newer) with a bed temperature of 60 C instead of the preset's 55 C.",
    "temperature_tower": "Temperature changes every 4 mm, 230 C down to 215 C.",
    "calibration_tower": "A ready-made calibration temperature tower, no mesh needed: five 8 mm bands from 230 C (preset 220 C + 10) down to 210 C, "
                         "each with its temperature cut into the front, overhangs at 45, 30 and 20 degrees from horizontal, a 15 mm bridge, a 1.5 mm thin fin and two stringing pins.",
    "calib_flow": "Flow calibration (Studio 2.9.2): five 28 mm pads with object flow ratios 0.90 to 1.10, each with its ratio engraved on the front edge. "
                  "The effective flow is the filament flow ratio times the label. Validated, not print-tested.",
    "ledger_spool": "A spool from a calibration ledger (`examples/ledger/calibration.toml`, made-up values): its flow, pressure advance, speed and temperatures become changed filament settings (see references/job-format.md, \"Calibration ledger\").",
    "calib_pa": "A pressure advance tower, no mesh needed: a hollow square tower of seven 5 mm bands, K 0 to 0.06 in 0.01 steps. Each band starts with a "
                "custom `M900 K<value>` line; the K value is cut into a stair step beside the tower. Studio 2.9.2, validated, not print-tested.",
    "seam_headroom": "Two colors with the embedded seam headroom set to 20 mm (the P1S presets use 10 mm). Needs Studio 2.9.2.",
    "recipe_visible_face": "The `visible-face` recipe (Studio 2.9.2): nine process settings for the best look on visible faces, with one of them (wall order) overridden by the job. "
                           "See references/job-format.md, \"Recipes\". Validated, not print-tested.",
    "calib_tolerance": "A peg and hole fit test: five square holes and five pegs with clearances 0.1 to 0.3 mm, each labelled. The builder makes the "
                       "objects; the clearance is the gap per side between flat faces. Validated, not print-tested.",
    "calib_mvs": "A maximum-volumetric-speed calibration, no mesh needed: one hollow tube in 11 bands of 5 mm. The outer-wall speed rises per band so the flow goes 10, 12 ... 30 mm3/s "
                 "(132.6 to 397.8 mm/s). Each flow is engraved on a front tab. Validated, not print-tested.",
    "clips_two_colors": "Six small parts on one plate (Studio 2.9.2): three in black PETG, three in white PETG, 4 walls and gyroid 20% for all, written as changed settings so Studio keeps them.",
    "petg_brim_lint": "PETG HF with an outer brim and a 0.1 mm brim gap. The builder prints a lint warning on purpose: PETG fuses to a tight brim, set `brim_object_gap = 0.25`. The warning never blocks the build.",
}
ORDER = ["single_p1s", "single_p1p", "single_a1", "single_x1c", "colors_2", "colors_4", "colors_8", "modifier_negative",
         "inlay_no_penetration", "seam_headroom", "multi_plate", "pause", "per_object_settings", "height_ranges", "purge_matrix",
         "effect_plate", "ledger_spool", "temperature_tower", "calibration_tower", "calib_flow", "calib_pa", "calib_mvs", "calib_tolerance",
         "recipe_visible_face", "petg_brim_lint", "clips_two_colors"]


def render():
    out = ["# Examples", "",
           "Generated by `tests/make_examples_doc.py` from `examples/*.toml`; do not edit by hand. Each job is built, sliced in real "
           "headless Bambu Studio and graded in CI, see [support-matrix.md](support-matrix.md). That is CI-verified, not print-tested.", "",
           "Run one: `python3 scripts/build_bambu_3mf.py examples/NAME.toml --out NAME.3mf`", ""]
    for name in ORDER:
        path = os.path.join(ROOT, "examples", name + ".toml")
        job = load_job(path)
        with tempfile.TemporaryDirectory() as d:
            s = package.build(job, os.path.join(d, name + ".3mf"))
        text = summary.format_summary(job, s)
        text = text.split("\n", 1)[1] if text.startswith("Built ") else text
        pics = sorted(f for f in os.listdir(os.path.join(ROOT, "docs", "gallery")) if f == name + ".svg" or f.startswith(name + "_plate")) \
            if os.path.isdir(os.path.join(ROOT, "docs", "gallery")) else []
        shown = ["Top view (left) and front view (right) of what Studio sliced, drawn from the G-code (`tests/make_gallery.py`):", ""] + \
                ["![%s](gallery/%s)" % (f[:-4], f) for f in pics] + [""] if pics else []
        out += ["## " + name, "", ABOUT[name], ""] + shown + ["Job (`examples/%s.toml`):" % name, "", "```toml",
                open(path).read().rstrip(), "```", "", "Builder summary:", "", "```", text.rstrip(), "```", ""]
    return "\n".join(out)


if __name__ == "__main__":
    doc = render()
    target = os.path.join(ROOT, "docs", "examples.md")
    if "--check" in sys.argv:
        sys.exit(0 if os.path.exists(target) and open(target).read() == doc else 1)
    open(target, "w").write(doc)
