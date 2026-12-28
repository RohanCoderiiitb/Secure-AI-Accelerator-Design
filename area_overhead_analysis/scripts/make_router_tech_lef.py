#!/usr/bin/env python3
"""Copy the GPDK045 tech LEF without the VIARULE blocks that make TritonRoute abort.
Usage: make_router_tech_lef.py <gsclib045_tech.lef> <output.lef>"""
import re
import sys

FRONT_END_RULES = ["M1_PO", "M1_DIFF", "M1_PSUB", "M1_PIMP", "M1_NIMP", "M1_NWELL"]


def main(src, dst):
    text = open(src).read()
    removed = []
    for rule in FRONT_END_RULES:
        pat = re.compile(rf"^VIARULE {rule} GENERATE\n.*?^END {rule}\n\n?", re.S | re.M)
        text, n = pat.subn("", text)
        if n:
            removed.append(rule)
        text = re.sub(rf"^\s*USEVIARULE {rule} ;\n", "", text, flags=re.M)
    text, n_cut = re.subn(r"^\s*MINIMUMCUT 1 .*;\n", "", text, flags=re.M)
    header = ("# Derived from %s by make_router_tech_lef.py:\n"
              "# removed front-end VIARULEs %s (router cannot load them) and\n"
              "# %d single-cut MINIMUMCUT statements (always met; mis-applied by DRT).\n"
              % (src, " ".join(removed), n_cut))
    open(dst, "w").write(header + text)
    print("removed:", " ".join(removed), "+", n_cut, "MINIMUMCUT 1 lines")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
