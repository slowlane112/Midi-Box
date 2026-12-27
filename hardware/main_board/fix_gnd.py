#!/usr/bin/env python3
"""Ground clean-up after routing.

    python3 fix_gnd.py midibox_main.kicad_pcb

- Every piece of ground pour that is held by fewer than 3 GND pads/vias gets
  extra stitching vias inside it (up to 3 in all).
- A piece that is too small for a via, and is held by only one pad or via, is
  not filled (a small keep-out over it), so no slivers or loose patches.
- GND pads whose top-side thermal has only one spoke connect solid instead.
"""
import sys, math
import pcbnew

T, M = pcbnew.ToMM, pcbnew.FromMM
VIA_D, VIA_H = 0.8, 0.4
CLR = 0.2
b = pcbnew.LoadBoard(sys.argv[1])
gnd = b.FindNet("GND")
GC = gnd.GetNetCode()
layers = (pcbnew.F_Cu, pcbnew.B_Cu)


def fill():
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())


def zones():
    return [z for z in b.Zones() if z.GetNetCode() == GC and not z.GetIsRuleArea()]


def ties():
    out = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetCode() == GC:
                out.append(p.GetPosition())
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA" and t.GetNetCode() == GC:
            out.append(t.GetPosition())
    return out


def pieces(z):
    sp = z.GetFilledPolysList(z.GetLayer())
    for i in range(sp.OutlineCount()):
        one = pcbnew.SHAPE_POLY_SET()
        one.AddOutline(sp.Outline(i))
        for h in range(sp.HoleCount(i)):
            one.AddHole(sp.Hole(i, h), 0)
        yield one


def other_copper_near(p, r):
    """Any non-GND copper (either side) within r of p?"""
    for t in b.GetTracks():
        if t.GetNetCode() == GC:
            continue
        if t.GetClass() == "PCB_VIA":
            if (t.GetPosition() - p).EuclideanNorm() < M(r + T(t.GetWidth()) / 2):
                return True
        else:
            s, e = t.GetStart(), t.GetEnd()
            # distance from p to segment s-e
            dx, dy = e.x - s.x, e.y - s.y
            L = dx * dx + dy * dy
            u = 0 if L == 0 else max(0, min(1, ((p.x - s.x) * dx + (p.y - s.y) * dy) / L))
            q = pcbnew.VECTOR2I(int(s.x + u * dx), int(s.y + u * dy))
            if (q - p).EuclideanNorm() < M(r + T(t.GetWidth()) / 2):
                return True
    for fp in b.GetFootprints():
        for pd in fp.Pads():
            if pd.GetNetCode() == GC:
                continue
            if (pd.GetPosition() - p).EuclideanNorm() < M(r + max(T(pd.GetSize().x), T(pd.GetSize().y)) / 2):
                return True
    for z in b.Zones():
        if z.GetIsRuleArea() and z.GetDoNotAllowVias() and z.Outline().Collide(p, M(r)):
            return True
    return False


def in_both_pours(p, margin):
    return all(_deep(z.GetFilledPolysList(z.GetLayer()), p, margin) for z in zones())


def _deep(sp, p, margin):
    # p at least margin inside: check a ring of points
    for a in range(0, 360, 45):
        q = pcbnew.VECTOR2I(int(p.x + M(margin) * math.cos(math.radians(a))),
                            int(p.y + M(margin) * math.sin(math.radians(a))))
        if not sp.Contains(q):
            return False
    return True


def under_text(p, r):
    for d in b.GetDrawings():
        if d.GetClass() == "PCB_TEXT" and d.GetLayer() == pcbnew.F_SilkS:
            bbs = [d.GetBoundingBox()]
        else:
            continue
        for bb in bbs:
            if bb.GetX() - M(r) < p.x < bb.GetRight() + M(r) and bb.GetY() - M(r) < p.y < bb.GetBottom() + M(r):
                return True
    for f in b.GetFootprints():
        if f.Reference().IsVisible():
            bb = f.Reference().GetBoundingBox()
            if bb.GetX() - M(r) < p.x < bb.GetRight() + M(r) and bb.GetY() - M(r) < p.y < bb.GetBottom() + M(r):
                return True
    return False


def add_via(p):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(p)
    v.SetWidth(M(VIA_D))
    v.SetDrill(M(VIA_H))
    v.SetNet(gnd)
    b.Add(v)


def keepout(one):
    bb = one.BBox()
    z = pcbnew.ZONE(b)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowCopperPour(True)
    z.SetDoNotAllowVias(False)
    z.SetDoNotAllowTracks(False)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    z.SetLayer(layer_of[id(one)])
    o = z.Outline()
    o.NewOutline()
    g = M(0.1)
    for x, y in [(bb.GetX() - g, bb.GetY() - g), (bb.GetRight() + g, bb.GetY() - g),
                 (bb.GetRight() + g, bb.GetBottom() + g), (bb.GetX() - g, bb.GetBottom() + g)]:
        o.Append(int(x), int(y))
    b.Add(z)


fill()
layer_of = {}
for rnd in range(4):
    tp = ties()
    added = blocked = 0
    for z in zones():
        for one in pieces(z):
            layer_of[id(one)] = z.GetLayer()
            held = [p for p in tp if one.Collide(p, M(1.3))]
            if len(held) >= 3:
                continue
            # try to place vias inside this piece, on a 0.5 mm grid
            bb = one.BBox()
            spots = []
            step = M(0.5)
            y = bb.GetY()
            while y <= bb.GetBottom():
                x = bb.GetX()
                while x <= bb.GetRight():
                    p = pcbnew.VECTOR2I(int(x), int(y))
                    if _deep(one, p, VIA_D / 2 + 0.05) and in_both_pours(p, VIA_D / 2 + 0.05) \
                            and not other_copper_near(p, VIA_D / 2 + CLR + 0.1) \
                            and not under_text(p, VIA_D / 2 + 0.2) \
                            and all((p - q).EuclideanNorm() > M(2.0) for q in held + spots):
                        spots.append(p)
                    x += step
                y += step
            need = 3 - len(held)
            for p in spots[:need]:
                add_via(p)
                added += 1
            if not spots and len(held) <= 1:
                keepout(one)
                blocked += 1
    print(f"round {rnd + 1}: {added} vias added, {blocked} loose patches not filled")
    fill()
    if not added and not blocked:
        break

# solid top-side connection for GND pads that got a single thermal spoke
for fp in b.GetFootprints():
    for p in fp.Pads():
        if p.GetNetCode() == GC and (fp.GetReference(), p.GetNumber()) in (("J9", "1"), ("J2", "6")):
            p.SetZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
fill()
# drop any GND via that ended up outside the pour on a side (and has no track)
gone = 0
for t in list(b.GetTracks()):
    if t.GetClass() == "PCB_VIA" and t.GetNetCode() == GC:
        p = t.GetPosition()
        if not all(z.HitTestFilledArea(z.GetLayer(), p) for z in zones()):
            if not any(u.GetClass() != "PCB_VIA" and u.GetNetCode() == GC and p in (u.GetStart(), u.GetEnd())
                       for u in b.GetTracks()):
                b.Remove(t); gone += 1
if gone:
    print(f"removed {gone} via(s) outside the pour")
    fill()
pcbnew.SaveBoard(sys.argv[1], b)
print("saved")
