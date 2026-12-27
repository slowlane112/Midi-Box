#!/usr/bin/env python3
"""Copy tracks, vias and ground pours from a routed board onto a freshly
generated one (same parts and nets), so silk or label changes in gen.py
don't need a new routing run.

    python3 copy_routing.py routed.kicad_pcb midibox_main.kicad_pcb
"""
import sys, pcbnew
src, dst = pcbnew.LoadBoard(sys.argv[1]), pcbnew.LoadBoard(sys.argv[2])
for t in list(dst.GetTracks()):
    dst.Remove(t)
for z in list(dst.Zones()):
    if not z.GetIsRuleArea():
        dst.Remove(z)
for t in src.GetTracks():
    n = t.Duplicate()
    dst.Add(n)
    n.SetNet(dst.FindNet(t.GetNetname()))
for z in src.Zones():
    if not z.GetIsRuleArea():
        n = z.Duplicate()
        dst.Add(n)
        n.SetNet(dst.FindNet(z.GetNetname()))
pcbnew.ZONE_FILLER(dst).Fill(dst.Zones())
pcbnew.SaveBoard(sys.argv[2], dst)
print("copied", len(list(src.GetTracks())), "tracks/vias")
