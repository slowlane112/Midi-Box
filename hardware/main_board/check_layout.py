#!/usr/bin/env python3
"""Checks the layout rules that matter for the SD card problem.

    python3 check_layout.py midibox_main.kicad_pcb

- Closest copper between screen 2's lines and the SD card / screen 1 lines,
  on the same side and across sides, away from the ESP32's own pins.
- Whether any screen 2 line crosses an SD / screen 1 line (gap 0 across sides).
- How much of each fast line (SPI clock and data, screen 2 clock and data)
  has unbroken ground copper on the bottom side right under it.
- Track widths of the power nets, and how many ground islands there are.
"""
import sys, os, math
import pcbnew
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen import GROUP_S2, GROUP_BUS, FAST

T = pcbnew.ToMM
b = pcbnew.LoadBoard(sys.argv[1])
F, B = pcbnew.F_Cu, pcbnew.B_Cu

def items(nets, layer):
    """(x1, y1, x2, y2, radius) for tracks on a layer and every via."""
    out = []
    for t in b.GetTracks():
        if t.GetNetname() not in nets:
            continue
        if t.GetClass() == "PCB_VIA":
            p = t.GetPosition()
            out.append((T(p.x), T(p.y), T(p.x), T(p.y), T(t.GetWidth()) / 2))
        elif t.GetLayer() == layer:
            s, e = t.GetStart(), t.GetEnd()
            out.append((T(s.x), T(s.y), T(e.x), T(e.y), T(t.GetWidth()) / 2))
    return out

def sample(it, step=0.05):
    x1, y1, x2, y2, r = it
    n = max(1, int(math.hypot(x2 - x1, y2 - y1) / step))
    t = np.linspace(0, 1, n + 1)
    return np.stack([x1 + (x2 - x1) * t, y1 + (y2 - y1) * t], 1), r

u1 = [fp for fp in b.GetFootprints() if fp.GetReference() == "U1"][0]
u1p = np.array([(T(p.GetPosition().x), T(p.GetPosition().y)) for p in u1.Pads()])

def away(pts):
    d = np.min(np.hypot(pts[:, None, 0] - u1p[None, :, 0], pts[:, None, 1] - u1p[None, :, 1]), 1)
    return pts[d > 3.2]

def gap(A, C):
    best = 1e9
    for a in A:
        pa, ra = sample(a); pa = away(pa)
        if not len(pa):
            continue
        for c in C:
            pc, rc = sample(c); pc = away(pc)
            if not len(pc):
                continue
            d = np.min(np.hypot(pa[:, None, 0] - pc[None, :, 0], pa[:, None, 1] - pc[None, :, 1])) - ra - rc
            best = min(best, d)
    return best

ok = True
print("Screen 2 lines vs SD card / screen 1 lines (away from the ESP32 pins):")
for la, na in ((F, "top"), (B, "bottom")):
    for lb, nb in ((F, "top"), (B, "bottom")):
        A, C = items(GROUP_S2, la), items(GROUP_BUS, lb)
        if not A or not C:
            continue
        d = gap(A, C)
        if d > 1e8:
            continue
        cross = la != lb and d < 0
        print(f"  screen 2 on {na:6} to bus on {nb:6}: {max(d, 0):5.2f} mm apart{'  CROSSES' if cross else ''}")
        if d < 2.0:
            ok = False

# bottom-side ground under the fast lines
zb = [z for z in b.Zones() if z.GetNetname() == "GND" and z.GetLayer() == B][0]
zf = [z for z in b.Zones() if z.GetNetname() == "GND" and z.GetLayer() == F][0]
print(f"\nGround pour: {zf.GetFilledPolysList(F).OutlineCount()} piece(s) on top, "
      f"{zb.GetFilledPolysList(B).OutlineCount()} on bottom")
print("\nGround on the bottom side under each fast line (top side):")
for net in FAST:
    tot = cov = 0.0
    for it in items([net], F):
        if it[0] == it[2] and it[1] == it[3]:
            continue
        pts, r = sample(it, 0.1)
        hit = [zb.HitTestFilledArea(B, pcbnew.VECTOR2I(pcbnew.FromMM(float(x)), pcbnew.FromMM(float(y)))) for x, y in pts]
        L = math.hypot(it[2] - it[0], it[3] - it[1])
        tot += L; cov += L * sum(hit) / len(hit)
    onb = sum(1 for t in b.GetTracks() if t.GetNetname() == net and t.GetClass() != "PCB_VIA" and t.GetLayer() == B)
    vias = sum(1 for t in b.GetTracks() if t.GetNetname() == net and t.GetClass() == "PCB_VIA")
    pct = 100 * cov / tot if tot else 100
    print(f"  {net:6} {tot:6.1f} mm, {pct:5.1f}% over bottom ground; bottom tracks {onb}, vias {vias}")
    if onb or vias:
        ok = False

print("\nPower track widths:")
for net in ("+5V", "VUSB", "+3V3", "GND"):
    ws = sorted({round(T(t.GetWidth()), 2) for t in b.GetTracks() if t.GetNetname() == net and t.GetClass() != "PCB_VIA"})
    print(f"  {net:5} {ws}")
print("\nOK" if ok else "\nPROBLEMS FOUND")
