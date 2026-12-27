#!/usr/bin/env python3
"""DRC report for the board (KiCad 7's kicad-cli has no drc command)."""
import collections, re, sys, pcbnew
b = pcbnew.LoadBoard(sys.argv[1])
out = sys.argv[2]
pcbnew.WriteDRCReport(b, out, pcbnew.EDA_UNITS_MILLIMETRES, True)
txt = open(out).read()
c = collections.Counter(re.findall(r'^\[(\w+)\]', txt, re.M))
print(dict(c))
