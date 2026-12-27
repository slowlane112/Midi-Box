#!/bin/sh
# Order files for the main board (Gerbers + drill, zipped for JLCPCB / PCBWay).
# Run after gen.py, route.py and fix_gnd.py. Needs KiCad 7's kicad-cli.
set -e
cd "$(dirname "$0")"
mkdir -p build out
G=$(mktemp -d build/gerbers.XXXX)
kicad-cli pcb export gerbers -o "$G/" --layers F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts \
    --subtract-soldermask --no-x2 --use-drill-file-origin midibox_main.kicad_pcb >/dev/null
kicad-cli pcb export drill -o "$G/" --format excellon --excellon-separate-th --generate-map --map-format gerberx2 \
    midibox_main.kicad_pcb >/dev/null
rm -f out/midibox_main_gerbers.zip
(cd "$G" && zip -q ../../out/midibox_main_gerbers.zip ./*)
ls -l out/midibox_main_gerbers.zip
