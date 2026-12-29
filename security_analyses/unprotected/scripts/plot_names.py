#!/usr/bin/env python3
"""Short file tags and plot titles for the complete-accelerator trace files.
[glitch_]complete_accelerator_<build>[_<acts>][_null | _arm<n>_salt<m>] -> tag, label."""
import os
import re

BUILDS = {"unprotected": "Unprotected",
          "arr": "Masked array only",
          "rq": "Masked requantizer only",
          "both": "Masked array + requantizer",
          "indep": "Independent-mask array + accumulator"}
ARMS = {"0": "normal masks", "1": "zero masks", "2": "frozen masks", "3": "replayed masks"}
RUN = re.compile(r"(glitch_)?complete_accelerator_(unprotected|arr|rq|both|indep)(?:_(random|fixed))?"
                 r"(_null)?(?:_arm(\d)_salt(\d+))?$")


def run_names(path):
    """Return (tag, label) of an .npz path or run name.
    Any other design keeps its own name as tag and gets an empty label."""
    stem = os.path.basename(path)
    stem = stem[:-4] if stem.endswith(".npz") else stem
    m = RUN.match(stem)
    if not m:
        return stem, ""
    glitch, build, acts, null, arm, salt = m.groups()
    parts = [BUILDS[build]] + (["%s activations" % acts] if acts else [])
    if null:
        parts.append("null test")
    if arm:
        parts.append("RNG arm %s (%s)" % (arm, ARMS.get(arm, "?")) + (", salt %s" % salt if salt != "0" else ""))
    parts.append("gate-level + glitches" if glitch else "RTL")
    return stem.replace("complete_accelerator_", ""), " | ".join(parts)


def plot_title(path, test, default=None):
    """Two-line title: '<build> | <case> | <flow>' above the test.
    Other designs get the default title (or name and test) and the PLOT_TITLE_SUFFIX line, if set."""
    tag, label = run_names(path)
    if label or default is None:
        return "%s\n%s" % (label or tag, test)
    sfx = os.environ.get("PLOT_TITLE_SUFFIX")
    return default + ("\n" + sfx if sfx else "")
