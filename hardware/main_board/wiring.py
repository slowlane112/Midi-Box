#!/usr/bin/env python3
"""Write WIRING.md (every net and the pins on it) from the board.

    python3 wiring.py midibox_main.kicad_pcb > WIRING.md
"""
import sys, pcbnew
b = pcbnew.LoadBoard(sys.argv[1])
nets = {}
for fp in b.GetFootprints():
    for p in fp.Pads():
        if p.GetNetname():
            nets.setdefault(p.GetNetname(), []).append(f"{fp.GetReference()}.{p.GetNumber()}")
key = lambda r: (r.split(".")[0][0], int("".join(c for c in r.split(".")[0] if c.isdigit()) or 0), int(r.split(".")[1]))
print("# Main board wiring\n")
print("Every net on the PCB and the pins it joins (part.pin). Made from `midibox_main.kicad_pcb` by `wiring.py`.\n")
print("| Net | Pins |\n|---|---|")
for n in sorted(nets, key=lambda n: (not n.startswith("GPIO"), int(n[4:]) if n.startswith("GPIO") and n[4:].isdigit() else 0, n)):
    if len(nets[n]) > 1:
        print(f"| `{n}` | {', '.join(sorted(nets[n], key=key))} |")
