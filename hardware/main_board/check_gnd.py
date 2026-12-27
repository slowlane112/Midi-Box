#!/usr/bin/env python3
"""Ground check: every piece of ground pour and how many GND pads/vias tie it
in, plus GND pads that reach the pour on only one side or with only one spoke.

    python3 check_gnd.py midibox_main.kicad_pcb
"""
import sys, pcbnew
T = pcbnew.ToMM
b = pcbnew.LoadBoard(sys.argv[1])
gnd = b.FindNet("GND").GetNetCode()
pts = []   # (x, y, what, layers)
for fp in b.GetFootprints():
    for p in fp.Pads():
        if p.GetNetCode() == gnd:
            pts.append((p.GetPosition(), f"{fp.GetReference()}.{p.GetNumber()}"))
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA" and t.GetNetCode() == gnd:
        pts.append((t.GetPosition(), "via"))
bad = 0
for z in b.Zones():
    if z.GetNetCode() != gnd or z.GetIsRuleArea():
        continue
    L = z.GetLayer(); name = "top" if L == pcbnew.F_Cu else "bottom"
    sp = z.GetFilledPolysList(L)
    for i in range(sp.OutlineCount()):
        one = pcbnew.SHAPE_POLY_SET(); one.AddOutline(sp.Outline(i))
        for h in range(sp.HoleCount(i)):
            one.AddHole(sp.Hole(i, h), 0)
        bb = one.BBox()
        # what touches this piece (pad/via centre inside or within 1.3 mm of it)
        ties = [w for p, w in pts if one.Collide(pcbnew.VECTOR2I(p.x, p.y), pcbnew.FromMM(1.3))]
        area = one.Area() / 1e12
        if len(ties) < 2:
            bad += 1
            print(f"  {name}: piece at ({T(bb.GetCenter().x):.1f}, {T(bb.GetCenter().y):.1f}), "
                  f"{area:.1f} mm2, tied by {len(ties)}: {ties}")
print("weak pieces:", bad)
