#!/usr/bin/env python3
"""Post-route area per RTL instance ("scope") of a routed, flattened netlist.

Usage: block_area.py <run_dir> <cell.lef> <top_rtl_file> [--scopes]
  run_dir  : a timing/ flow result directory (netlist_postroute.v, flop_scopes.rtlil)
  --scopes : only print the area per scope (no grouping); used to write the block rules

Output: <run_dir>/scope_area.tsv  (scope, kind, cells, area_um2) where kind is
  seq   flip-flops
  comb  logic from synthesis
  pnr   cells inserted by OpenROAD (repair_design / repair_timing buffers, hold buffers)
and the physical-only cells under the pseudo-scopes <clock_tree>, <tap>, <tie>.

How a cell is attributed:
  1. Cells of a keep_hierarchy instance carry its path in their name ("path/cell"):
     that path is their scope.
  2. A flip-flop's scope comes from Yosys (flop_scopes.rtlil, written by synth.tcl):
     its 'scopename' attribute (flatten -scopename), else top level if its 'src' is
     the top RTL file (registered I/O), else its own name prefix (memories, FSMs).
  3. Every other logic cell belongs to the scope of the nearest register (or
     keep_hierarchy cell) whose input it drives, through combinational logic:
     multi-source breadth-first search backwards from all register inputs (clock pins
     excluded). The logic computing a register's next value is that register's block.
  4. Cells that drive no register (e.g. register -> output-port buffers) take the scope
     of the cell driving their first input.
  5. Clock-tree cells (clkbuf_*/clkload*), well taps, tie cells: own pseudo-scopes.
     Fillers are excluded.
"""
import re
import sys
from collections import defaultdict, deque
from pathlib import Path

SEQ = re.compile(r"^(DFF|SDFF|DLH|DLL|TLAT)")
FILL = re.compile(r"^FILL")
TAP = re.compile(r"^(WELLTAP|TAPCELL)")
TIE = re.compile(r"^(LOGIC[01]_|TIE)")
CTS = re.compile(r"^(clkbuf|clkload|clkinv|cts_)")
SYNTH_NAME = re.compile(r"^(_\d+_|.*_reg)$")       # Yosys cell names; anything else is from P&R
CLOCK_PINS = {"CK", "CLK", "GN", "G"}


def unesc(s):
    s = s.strip()
    return s[1:] if s.startswith("\\") else s


def parse_lef(path):
    area, outputs = {}, defaultdict(set)
    macro = pin = None
    for line in open(path):
        t = line.split()
        if not t:
            continue
        if t[0] == "MACRO":
            macro = t[1]
        elif t[0] == "SIZE" and macro:
            area[macro] = float(t[1]) * float(t[3])
        elif t[0] == "PIN" and macro:
            pin = t[1]
        elif t[0] == "DIRECTION" and macro and pin and t[1] == "OUTPUT":
            outputs[macro].add(pin)
        elif t[0] == "END" and len(t) > 1 and t[1] == macro:
            macro = pin = None
    return area, outputs


def parse_flop_scopes(path, top_file):
    """name -> scope ('' = top level) for every flip-flop Yosys mapped."""
    scopes = {}
    attrs = {}
    for line in open(path):
        line = line.strip()
        if line.startswith("attribute "):
            _, key, val = line.split(" ", 2)
            attrs[key] = val.strip('"')
        elif line.startswith("cell "):
            name = unesc(line.split(" ", 2)[2])
            if "\\scopename" in attrs:
                scope = attrs["\\scopename"].replace(" ", ".")
            elif Path(attrs.get("\\src", ":").split(":")[0]).name == top_file:
                scope = ""
            else:
                scope = name.rsplit(".", 1)[0] if "." in name else ""
            scopes[name] = scope
            attrs = {}
        else:
            attrs = {} if not line.startswith("connect") else attrs
    return scopes


INST = re.compile(r"^\s*([A-Za-z][A-Za-z0-9_]*)\s+(\\\S+|[A-Za-z_][\w$\[\].]*)\s*\((.*)$")
CONN = re.compile(r"\.(\w+)\s*\(\s*([^()]*?)\s*\)")


def parse_netlist(path):
    """[(name, master, {pin: net})] from OpenROAD's flat write_verilog output."""
    insts = []
    cur = None
    buf = ""
    for line in open(path):
        if cur is None:
            m = INST.match(line)
            if not m or m.group(1) in ("module", "input", "output", "wire", "inout", "assign"):
                continue
            cur = (unesc(m.group(2)), m.group(1))
            buf = m.group(3)
        else:
            buf += line
        if buf.rstrip().endswith(");"):
            conns = {p: unesc(n) for p, n in CONN.findall(buf) if n}
            insts.append((cur[0], cur[1], conns))
            cur = None
    return insts


def attribute(run_dir, lef, top_file):
    run_dir = Path(run_dir)
    area, outputs = parse_lef(lef)
    flop_scope = parse_flop_scopes(run_dir / "flop_scopes.rtlil", top_file)
    insts = parse_netlist(run_dir / "netlist_postroute.v")

    driver = {}                     # net -> instance index
    loads = defaultdict(list)       # instance index -> input nets
    for i, (name, master, conns) in enumerate(insts):
        for pin, net in conns.items():
            if pin in outputs[master]:
                driver[net] = i
            elif pin not in CLOCK_PINS:
                loads[i].append(net)

    scope = [None] * len(insts)
    kind = [None] * len(insts)
    queue = deque()
    unknown_flops = 0
    for i, (name, master, _) in enumerate(insts):
        if FILL.match(master):
            kind[i] = "fill"
            continue
        if TAP.match(master):
            scope[i], kind[i] = "<tap>", "phys"
            continue
        if TIE.match(master):
            scope[i], kind[i] = "<tie>", "phys"
            continue
        if CTS.match(name):
            scope[i], kind[i] = "<clock_tree>", "phys"
            continue
        local = name.rsplit("/", 1)[-1]
        if SEQ.match(master):
            kind[i] = "seq"
        else:
            kind[i] = "comb" if SYNTH_NAME.match(local) else "pnr"
        if "/" in name:                              # inside a keep_hierarchy instance
            scope[i] = name.rsplit("/", 1)[0].replace("/", ".")
            queue.append(i)
        elif kind[i] == "seq":
            if name in flop_scope:
                scope[i] = flop_scope[name]
            else:
                unknown_flops += 1
                scope[i] = name.rsplit(".", 1)[0] if "." in name else ""
            queue.append(i)

    # 3. backward BFS from register / keep_hierarchy inputs through logic
    while queue:
        i = queue.popleft()
        for net in loads[i]:
            j = driver.get(net)
            if j is not None and scope[j] is None:
                scope[j] = scope[i]
                queue.append(j)

    # 4. remaining logic: scope of the cell driving its first input (repeat until stable)
    changed = True
    while changed:
        changed = False
        for i in range(len(insts)):
            if scope[i] is None and kind[i] not in (None, "fill"):
                for net in loads[i]:
                    j = driver.get(net)
                    if j is not None and scope[j] is not None and not scope[j].startswith("<"):
                        scope[i] = scope[j]
                        changed = True
                        break
    for i in range(len(insts)):
        if scope[i] is None and kind[i] not in (None, "fill"):
            scope[i] = ""

    tot = defaultdict(lambda: [0, 0.0])
    for i, (name, master, _) in enumerate(insts):
        if kind[i] == "fill":
            continue
        key = (scope[i], kind[i])
        tot[key][0] += 1
        tot[key][1] += area[master]
    with open(run_dir / "scope_area.tsv", "w") as fh:
        fh.write("scope\tkind\tcells\tarea_um2\n")
        for (s, k), (n, a) in sorted(tot.items()):
            fh.write(f"{s}\t{k}\t{n}\t{a:.4f}\n")
    return tot, unknown_flops


def main():
    run_dir, lef, top_file = sys.argv[1:4]
    tot, unknown = attribute(run_dir, lef, top_file)
    total = sum(a for _, a in tot.values())
    print(f"{run_dir}: {total:,.1f} um2 attributed, {unknown} flops not in flop_scopes.rtlil")
    if "--scopes" in sys.argv:
        per = defaultdict(float)
        for (s, _), (_, a) in tot.items():
            per[re.sub(r"\[\d+\]", "[*]", s)] += a
        for s, a in sorted(per.items(), key=lambda x: -x[1]):
            print(f"{a:12,.1f}  {s or '<top>'}")


if __name__ == "__main__":
    main()
