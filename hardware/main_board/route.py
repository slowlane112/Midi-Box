#!/usr/bin/env python3
"""Grid autorouter for the MIDI Box main board (2 layers, through-hole).

    python3 route.py midibox_main.kicad_pcb

Based on the SPARX YM2151 card's router (A* on a 0.127 mm grid, top layer
prefers left-right, bottom prefers up-down, vias cost extra, rip-up and
retry), with the rules this board needs:

- FAST nets (the SPI clock and data lines) stay on the top side, no vias.
- Screen 2's lines (GROUP_S2) and the SD card / screen 1 lines (GROUP_BUS)
  keep SEP mm apart, on the same side and across sides, except right at the
  ESP32's pins where they start next to each other.
- Other nets avoid running on the bottom side under a FAST line (they pay a
  big cost for it), so the ground under those lines stays unbroken.
- Wide power tracks; nothing in the antenna keep-out.
Then it adds ground stitching vias and pours ground on both sides.
"""
import heapq, math, os, sys
import numpy as np
from scipy import ndimage
import ctypes
import pcbnew
_HERE = os.path.dirname(os.path.abspath(__file__))
if not os.path.exists(os.path.join(_HERE, "astar.so")):      # build the C search once
    import subprocess
    subprocess.run(["gcc", "-O3", "-shared", "-fPIC", "-o", os.path.join(_HERE, "astar.so"),
                    os.path.join(_HERE, "astar.c")], check=True)
LIB = ctypes.CDLL(os.path.join(_HERE, "astar.so"))
def P(a): return a.ctypes.data_as(ctypes.c_void_p)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen import GROUP_S2, GROUP_BUS, FAST, ANTENNA, OX, OY

G = 0.127                       # grid (mm)
CLR = 0.2                       # copper clearance (mm)
MARGIN = 0.14                   # grid rounding allowance (mm)
EDGE = 0.5                      # copper to board edge (mm)
WIDTH = {"+5V": 1.2, "VUSB": 1.2, "+3V3": 1.0, "GND": 0.8}
NARROW = {"+5V": 0.6, "VUSB": 0.6, "+3V3": 0.5, "GND": 0.5}   # fallback where wide won't fit
DEFAULT_W = 0.25
VIA = (0.8, 0.4)                # signal vias
PVIA = (1.0, 0.5)               # power and ground vias
VIA_COST = 30.0                 # in grid steps
BOTTOM = 3.0                    # cost factor on the bottom side (keep it for ground)
TURN45, TURN90 = 2.0, 6.0       # extra cost for a corner
SEP = 3.0                       # screen 2 <-> SD/screen 1 (mm)
EXEMPT_R = 3.2                  # around the ESP32's pins (mm)
UNDER = 60.0                    # cost factor: bottom side under or beside a FAST line
UNDER_R = 1.0                   # how far beside it (mm)

def mm(v): return pcbnew.FromMM(v)
def tomm(v): return pcbnew.ToMM(v)

def disk(r):
    k = int(math.ceil(r / G))
    yy, xx = np.mgrid[-k:k + 1, -k:k + 1]
    return (xx * xx + yy * yy) * G * G <= r * r + 1e-9

class Router:
    def __init__(self, board):
        self.b = board
        bb = board.GetBoardEdgesBoundingBox()
        # grid lined up with the parts (they sit on 0.127 mm steps from OX, OY)
        self.x0 = OX - G * math.ceil((OX - tomm(bb.GetX())) / G)
        self.y0 = OY - G * math.ceil((OY - tomm(bb.GetY())) / G)
        self.nx = int(math.ceil((tomm(bb.GetRight()) - self.x0) / G)) + 1
        self.ny = int(math.ceil((tomm(bb.GetBottom()) - self.y0) / G)) + 1
        self.N = self.nx * self.ny
        yy, xx = np.mgrid[0:self.ny, 0:self.nx]
        self.X = self.x0 + xx * G
        self.Y = self.y0 + yy * G
        self.owner = np.full((2, self.ny, self.nx), -1, np.int32)
        self.pads = {}
        self.netname = {}
        self.paths = {}
        self.width = {}
        self.base = None

    def disc(self, cx, cy, r):
        return (self.X - cx) ** 2 + (self.Y - cy) ** 2 <= r * r

    def rect(self, cx, cy, hw, hh, ang=0.0, rr=0.0):
        dx, dy = self.X - cx, self.Y - cy
        c, s = math.cos(ang), math.sin(ang)
        u, v = dx * c + dy * s, -dx * s + dy * c
        ax, ay = np.maximum(np.abs(u) - (hw - rr), 0), np.maximum(np.abs(v) - (hh - rr), 0)
        return ax * ax + ay * ay <= rr * rr + 1e-9

    def pad_mask(self, pad):
        p = pad.GetPosition()
        cx, cy = tomm(p.x), tomm(p.y)
        sx, sy = tomm(pad.GetSize().x) / 2, tomm(pad.GetSize().y) / 2
        ang = math.radians(pad.GetOrientationDegrees())
        sh = pad.GetShape()
        if sh == pcbnew.PAD_SHAPE_CIRCLE:
            return self.disc(cx, cy, sx)
        if sh == pcbnew.PAD_SHAPE_OVAL:
            return self.rect(cx, cy, sx, sy, -ang, min(sx, sy))
        if sh == pcbnew.PAD_SHAPE_ROUNDRECT:
            return self.rect(cx, cy, sx, sy, -ang, min(sx, sy) * pad.GetRoundRectRadiusRatio() * 2)
        return self.rect(cx, cy, sx, sy, -ang)

    def setup(self):
        b = self.b
        bb = b.GetBoardEdgesBoundingBox()
        ex0, ey0, ex1, ey1 = tomm(bb.GetX()), tomm(bb.GetY()), tomm(bb.GetRight()), tomm(bb.GetBottom())
        edge = (self.X < ex0 + EDGE) | (self.X > ex1 - EDGE) | (self.Y < ey0 + EDGE) | (self.Y > ey1 - EDGE)
        self.owner[:, edge] = -2
        ax0, ay0, ax1, ay1 = ANTENNA
        ant = (self.X >= OX + ax0) & (self.X <= OX + ax1) & (self.Y >= OY + ay0) & (self.Y <= OY + ay1)
        self.owner[:, ant] = -2
        self.antenna = ant
        exempt = np.zeros((self.ny, self.nx), bool)
        for fp in b.GetFootprints():
            for pad in fp.Pads():
                m = self.pad_mask(pad)
                net = pad.GetNetCode()
                layers = [l for l, lid in ((0, pcbnew.F_Cu), (1, pcbnew.B_Cu)) if pad.IsOnLayer(lid)]
                if fp.GetReference() == "U1":
                    exempt |= self.disc(tomm(pad.GetPosition().x), tomm(pad.GetPosition().y), EXEMPT_R)
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                    hole = self.disc(tomm(pad.GetPosition().x), tomm(pad.GetPosition().y),
                                     tomm(pad.GetDrillSize().x) / 2 + 0.3)
                    self.owner[:, hole] = -2
                    continue
                if net <= 0:
                    for l in layers:
                        self.owner[l][m] = -2
                    continue
                self.netname[net] = pad.GetNetname()
                for l in layers:
                    self.owner[l][m] = net
                self.pads.setdefault(net, []).append((layers, m))
        self.exempt = exempt
        # no vias under silk text (the drill would cut the letters)
        self.novia = np.zeros((self.ny, self.nx), bool)
        boxes = [d.GetBoundingBox() for d in b.GetDrawings()
                 if d.GetClass() == "PCB_TEXT" and d.GetLayer() == pcbnew.F_SilkS]
        boxes += [fp.Reference().GetBoundingBox() for fp in b.GetFootprints() if fp.Reference().IsVisible()]
        for bb in boxes:
            self.novia |= (self.X > tomm(bb.GetX()) - 0.6) & (self.X < tomm(bb.GetRight()) + 0.6) & \
                          (self.Y > tomm(bb.GetY()) - 0.6) & (self.Y < tomm(bb.GetBottom()) + 0.6)
        self.base = self.owner.copy()
        code = {v: k for k, v in self.netname.items()}
        self.s2 = {code[n] for n in GROUP_S2 if n in code}
        self.bus = {code[n] for n in GROUP_BUS if n in code}
        self.fast = {code[n] for n in FAST if n in code}

    def group_mask(self, codes):
        m = np.zeros((self.ny, self.nx), bool)
        for l in range(2):
            m |= np.isin(self.owner[l], list(codes))
        return m

    def blocked(self, net, r):
        """Cells where a track centre of this net may not go (per layer)."""
        st = disk(r)
        out = []
        for l in range(2):
            other = (self.owner[l] != -1) & (self.owner[l] != net)
            out.append(ndimage.binary_dilation(other, structure=st))
        # screen 2 and SD/screen 1 keep SEP apart, across both sides
        far = None
        if net in self.s2:
            far = self.group_mask(self.bus)
        elif net in self.bus:
            far = self.group_mask(self.s2)
        if far is not None and far.any():
            sep = ndimage.binary_dilation(far, structure=disk(SEP + r - CLR)) & ~self.exempt
            out = [o | sep for o in out]
        if net in self.fast:
            out[1] = np.ones_like(out[1])
            # stay well inside the ground pour: clear of the antenna keep-out
            out[0] = out[0] | ndimage.binary_dilation(self.antenna, structure=disk(1.2 + r))
        return out

    def route_net(self, net, w):
        name = self.netname[net]
        vd, vh = PVIA if name in WIDTH else VIA
        blk = self.blocked(net, w / 2 + CLR + MARGIN)
        vblk = self.blocked(net, vd / 2 + CLR + MARGIN + 0.05)
        nx, N = self.nx, self.N
        free = bytearray((~np.stack(blk)).astype(np.uint8).tobytes())
        vfree = bytearray((~(vblk[0] | vblk[1] | self.novia)).astype(np.uint8).tobytes())
        if net in self.fast:
            vfree = bytearray(N)
        # bottom-side cells under a FAST line cost extra for everyone else
        under = bytearray(N)
        if net not in self.fast and self.fast:
            fm = np.isin(self.owner[0], list(self.fast - {net}))
            under = bytearray(ndimage.binary_dilation(fm, structure=disk(UNDER_R)).astype(np.uint8).tobytes())
        pads = self.pads[net]
        groups = []
        for layers, m in pads:
            ys, xs = np.nonzero(m)
            cells = set()
            for l in layers:
                cells.update((l * N + ys * nx + xs).tolist())
            groups.append(cells)
        tree = set(groups[0])
        todo = list(range(1, len(groups)))
        paths = []
        pieces_left = 0
        self.paths[net] = (w, paths)
        srcm = np.zeros(2 * N, np.uint8)
        tgtm = np.zeros(2 * N, np.uint8)
        freea = np.frombuffer(bytes(free), np.uint8)
        va = np.frombuffer(bytes(vfree), np.uint8)
        ua = np.frombuffer(bytes(under), np.uint8)
        out = np.zeros(400000, np.int32)
        cost = np.array([VIA_COST, BOTTOM, UNDER, TURN45, TURN90], np.float32)
        while todo:
            srcm[:] = 0; tgtm[:] = 0
            srcm[list(tree)] = 1
            for i in todo:
                tgtm[list(groups[i])] = 1
            tx = np.array([int(np.mean([c % nx for c in groups[i]])) for i in todo], np.int32)
            ty = np.array([int(np.mean([(c % N) // nx for c in groups[i]])) for i in todo], np.int32)
            n = LIB.astar(nx, self.ny, P(freea), P(va), P(ua), P(srcm), P(tgtm),
                          P(tx), P(ty), len(tx), P(cost), P(out), len(out))
            hit = None
            if n:
                path = out[:n].tolist()
                hit = path[-1]
            if hit is None:
                pieces_left += 1
                tree = set(groups[todo.pop(0)])
                continue
            pieces = self.smooth(path)
            paths.append(pieces)
            cells = self.paint(net, pieces, w, vd)
            tree.update(cells)
            for i in list(todo):
                if hit in groups[i]:
                    todo.remove(i)
                    tree |= groups[i]
        return pieces_left == 0

    def cxy(self, c):
        r = c % self.N
        return (r % self.nx, r // self.nx)

    def los(self, l, a, b, free):
        (x1, y1), (x2, y2) = a, b
        n = int(max(abs(x2 - x1), abs(y2 - y1)) * 3) + 1
        base = l * self.N
        for k in range(n + 1):
            t = k / n
            x = int(round(x1 + (x2 - x1) * t)); y = int(round(y1 + (y2 - y1) * t))
            if not free[base + y * self.nx + x]:
                return False
        return True

    def smooth(self, path):
        """Keep the corners and layer changes of a cell path."""
        N = self.N
        pieces = []
        start = path[0]
        prevd = None
        for a, c in zip(path, path[1:]):
            if a // N != c // N:
                if self.cxy(start) != self.cxy(a):
                    pieces.append(('seg', a // N, self.cxy(start), self.cxy(a)))
                pieces.append(('via', self.cxy(a)))
                start = c; prevd = None
                continue
            (x1, y1), (x2, y2) = self.cxy(a), self.cxy(c)
            d = (x2 - x1, y2 - y1)
            if prevd is not None and d != prevd:
                pieces.append(('seg', a // N, self.cxy(start), self.cxy(a)))
                start = a
            prevd = d
        if self.cxy(start) != self.cxy(path[-1]):
            pieces.append(('seg', path[-1] // N, self.cxy(start), self.cxy(path[-1])))
        return pieces

    def paint(self, net, pieces, w, vd):
        N, nx = self.N, self.nx
        line = [np.zeros((self.ny, nx), bool) for _ in range(2)]
        vias = np.zeros((self.ny, nx), bool)
        cells = []
        for p in pieces:
            if p[0] == 'seg':
                _, l, (x1, y1), (x2, y2) = p
                n = int(max(abs(x2 - x1), abs(y2 - y1)) * 3) + 1
                for k in range(n + 1):
                    t = k / n
                    x = int(round(x1 + (x2 - x1) * t)); y = int(round(y1 + (y2 - y1) * t))
                    line[l][y, x] = True
                    cells.append(l * N + y * nx + x)
            else:
                x, y = p[1]
                vias[y, x] = True
                cells += [y * nx + x, N + y * nx + x]
        vm = ndimage.binary_dilation(vias, structure=disk(vd / 2))
        for l in range(2):
            m = ndimage.binary_dilation(line[l], structure=disk(w / 2)) | vm
            sel = m & ((self.owner[l] == -1) | (self.owner[l] == net))
            self.owner[l][sel] = net
        return cells

    def route_all(self, order):
        self.owner = self.base.copy()
        self.paths = {}
        failed = []
        for net in order:
            name = self.netname[net]
            ok = self.route_net(net, WIDTH.get(name, DEFAULT_W))
            if not ok and name in NARROW:
                # wide copper where it fits: retry this net narrower
                self.unpaint(net)
                ok = self.route_net(net, NARROW[name])
            if not ok:
                failed.append(net)
        return failed

    def unpaint(self, net):
        for l in range(2):
            m = (self.owner[l] == net) & (self.base[l] != net)
            self.owner[l][m] = -1

    # -- ground stitching -------------------------------------------------
    def stitch(self, gnd, pitch=5.08):
        """GND vias on a grid wherever both sides are clear, plus one beside
        every GND pad."""
        vd = VIA[0]
        clear = disk(vd / 2 + CLR + 0.35)
        busy = np.zeros((self.ny, self.nx), bool)
        for l in range(2):
            busy |= (self.owner[l] != -1) & (self.owner[l] != gnd)
        busy |= self.antenna
        busy = ndimage.binary_dilation(busy, structure=clear)
        anyc = ndimage.binary_dilation((self.owner[0] != -1) | (self.owner[1] != -1), structure=disk(vd / 2 + CLR + 0.1))
        spots = []
        k = int(round(pitch / G))
        for y in range(int(2.5 / G), self.ny - int(2.5 / G), k):
            for x in range(int(2.5 / G), self.nx - int(2.5 / G), k):
                if not busy[y, x] and not anyc[y, x]:
                    spots.append((x, y))
        # one next to every GND pad
        for layers, m in self.pads.get(gnd, []):
            ys, xs = np.nonzero(m)
            cy, cx = int(ys.mean()), int(xs.mean())
            done = False
            for rr in (1.9, 2.3, 2.8):
                for a in range(0, 360, 30):
                    x = int(round(cx + rr / G * math.cos(math.radians(a))))
                    y = int(round(cy + rr / G * math.sin(math.radians(a))))
                    if 0 <= x < self.nx and 0 <= y < self.ny and not busy[y, x] and not anyc[y, x]:
                        spots.append((x, y)); done = True
                        break
                if done:
                    break
        placed = []
        taken = np.zeros((self.ny, self.nx), bool)
        sp = disk(vd + CLR)
        for x, y in spots:
            if taken[y, x]:
                continue
            placed.append((x, y))
            k2 = sp.shape[0] // 2
            taken[max(0, y - k2):y + k2 + 1, max(0, x - k2):x + k2 + 1] |= sp[max(0, k2 - y):sp.shape[0] - max(0, y + k2 + 1 - self.ny), max(0, k2 - x):sp.shape[1] - max(0, x + k2 + 1 - self.nx)]
        return placed

    # -- write back -------------------------------------------------------
    def write(self, stitches):
        b = self.b
        for t in list(b.GetTracks()):
            b.Remove(t)
        lay = (pcbnew.F_Cu, pcbnew.B_Cu)
        def gxy(p):
            return pcbnew.VECTOR2I(mm(self.x0 + p[0] * G), mm(self.y0 + p[1] * G))
        for net, (w, paths) in self.paths.items():
            name = self.netname[net]
            ni = b.FindNet(name)
            vd, vh = PVIA if name in WIDTH else VIA
            for pieces in paths:
                for p in pieces:
                    if p[0] == 'seg':
                        _, l, a, c = p
                        t = pcbnew.PCB_TRACK(b)
                        t.SetStart(gxy(a)); t.SetEnd(gxy(c))
                        t.SetWidth(mm(w)); t.SetLayer(lay[l]); t.SetNet(ni)
                        b.Add(t)
                    else:
                        v = pcbnew.PCB_VIA(b)
                        v.SetPosition(gxy(p[1])); v.SetWidth(mm(vd)); v.SetDrill(mm(vh))
                        v.SetNet(ni)
                        b.Add(v)
        gnd = b.FindNet("GND")
        for x, y in stitches:
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(gxy((x, y))); v.SetWidth(mm(VIA[0])); v.SetDrill(mm(VIA[1]))
            v.SetNet(gnd)
            b.Add(v)

def add_zones(b):
    for z in list(b.Zones()):
        if not z.GetIsRuleArea():
            b.Remove(z)
    gnd = b.FindNet("GND")
    bb = b.GetBoardEdgesBoundingBox()
    x0, y0, x1, y1 = bb.GetX(), bb.GetY(), bb.GetRight(), bb.GetBottom()
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(b)
        z.SetLayer(layer)
        z.SetNet(gnd)
        z.SetLocalClearance(mm(0.3))
        z.SetMinThickness(mm(0.25))
        z.SetThermalReliefGap(mm(0.4))
        z.SetThermalReliefSpokeWidth(mm(0.8))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        o = z.Outline()
        o.NewOutline()
        for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]:
            o.Append(x, y)
        b.Add(z)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    # drop stitching vias that ended up outside the pour on either side
    zs = [z for z in b.Zones() if z.GetNetname() == "GND" and not z.GetIsRuleArea()]
    gone = 0
    for t in list(b.GetTracks()):
        if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND":
            p = t.GetPosition()
            if not all(z.HitTestFilledArea(z.GetLayer(), p) for z in zs):
                # keep vias a GND track ends on
                ends = [u for u in b.GetTracks() if u.GetClass() != "PCB_VIA" and u.GetNetname() == "GND"
                        and (u.GetStart() == p or u.GetEnd() == p)]
                if not ends:
                    b.Remove(t); gone += 1
    if gone:
        print(f"removed {gone} stitching vias outside the pour")
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())

def main():
    path = sys.argv[1]
    b = pcbnew.LoadBoard(path)
    r = Router(b)
    r.setup()
    nets = list(r.pads)
    def span(n):
        xs = [np.nonzero(m)[1].mean() for _, m in r.pads[n]]
        ys = [np.nonzero(m)[0].mean() for _, m in r.pads[n]]
        return (max(xs) - min(xs)) + (max(ys) - min(ys))
    power = ("+3V3", "+5V", "VUSB")
    # this order lets every fast line fit on the top side with the shortest
    # SD clock and data (found by trying them all)
    FAST_ORDER = ["GPIO16", "GPIO15", "GPIO7", "GPIO6", "GPIO41", "SCL2", "GPIO42", "SDA2"]
    code = {v: k for k, v in r.netname.items()}
    fast = [code[n] for n in FAST_ORDER if n in code]
    fast += [n for n in nets if n in r.fast and n not in fast]
    groups = sorted([n for n in nets if (n in r.s2 or n in r.bus) and n not in r.fast], key=span)
    rest = sorted([n for n in nets if n not in r.fast and n not in r.s2 and n not in r.bus
                   and r.netname[n] not in power + ("GND",)], key=span)
    # fast lines first (cleanest paths), then the wide power tracks (hardest
    # to fit), then everything else, ground last (the pour does most of it)
    order = fast + [n for n in nets if r.netname[n] in power] + groups + rest \
        + [n for n in nets if r.netname[n] == "GND"]
    def score(failed):
        """Lower is better: failures, then copper beside/under the fast lines
        on the bottom, then vias."""
        fm = np.isin(r.owner[0], list(r.fast))
        band = ndimage.binary_dilation(fm, structure=disk(UNDER_R))
        gnd = [n for n in nets if r.netname[n] == "GND"][0]
        other = (r.owner[1] >= 0) & (r.owner[1] != gnd) & ~np.isin(r.owner[1], list(r.fast))
        under = (band & other & (r.base[1] == -1)).sum() * G * G     # area, mm^2
        vias = sum(1 for _, ps in r.paths.values() for pcs in ps for p in pcs if p[0] == 'via')
        return 1000 * len(failed) + 20 * under + vias, under, vias
    rng = np.random.default_rng(1)
    best = None
    for attempt in range(int(os.environ.get("PASSES", "10"))):
        failed = r.route_all(order)
        sc, und, nv = score(failed)
        names = [r.netname[n] for n in failed]
        print(f"pass {attempt + 1}: {len(failed)} failed {names}, beside fast lines {und:.1f} mm2, "
              f"{nv} vias, score {sc:.0f}", flush=True)
        if best is None or sc < best[0]:
            best = (sc, dict(r.paths), r.owner.copy())
        if failed:
            # failed nets earlier next time, but never ahead of the fast lines
            first = [n for n in order if n in r.fast]
            pw = [n for n in order if r.netname[n] in power]
            f2 = [n for n in failed if n not in first and n not in pw]
            order = first + [n for n in pw if n in failed] + [n for n in pw if n not in failed] + f2 + \
                [n for n in order if n not in failed and n not in first and n not in pw]
        else:
            # try another order for a cleaner result
            head = [n for n in order if n in r.fast or r.netname[n] in power]
            mid = [n for n in order if n not in head and r.netname[n] != "GND"]
            tail = [n for n in order if r.netname[n] == "GND"]
            k = rng.integers(0, len(mid))
            mid = mid[k:] + mid[:k] if rng.random() < 0.5 else list(rng.permutation(mid))
            order = head + mid + tail
    r.paths = best[1]
    r.owner = best[2]
    gnd = [n for n in nets if r.netname[n] == "GND"][0]
    st = r.stitch(gnd)
    print(f"{len(st)} ground stitching vias")
    r.write(st)
    add_zones(b)
    pcbnew.SaveBoard(path, b)
    print("saved", path)

if __name__ == "__main__":
    main()
