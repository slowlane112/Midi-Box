#!/usr/bin/env python3
"""MIDI Box main board, rev 2: one script makes the whole KiCad 7 project.

    python3 gen.py            symbols, footprints, schematic, unrouted board
    ./build.sh                everything: gen.py, route.py, checks, order files

The parts list below (PARTS) is the netlist: the schematic and the board are
both made from it, so they always agree.  Change the design here, not in KiCad.

Rev 2 fixes (see README.md, "The PCB"):
- ESP32-S3-DevKitC-1 rows 25.40 mm apart (rev 1 had 27.94 mm)
- Q1 on KiCad's own SOT-23 footprint (rev 1 had gate and source swapped)
- C1-C3 on 5 mm, R1-R14 on 7.62 mm footprints, like the prototype board
- screen 2's lines kept away from the SD card and screen 1, J8 and J9 apart,
  33 ohm series resistors at the ESP32 on the fast clock and data lines
- solid ground both sides with stitching vias, wider power tracks
"""
import json, os, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "midibox_main"
LIB = "MidiBox"
KFP = "/usr/share/kicad/footprints"
OX, OY = 100.0, 60.0           # board top-left corner on the KiCad page (mm)
W, H = 90.0, 70.0              # board size (mm)

def uid():
    return str(uuid.uuid4())

# ---------------------------------------------------------------- placement
# Board coordinates: mm from the top-left corner, y down.  The ESP32 board's
# pin 1 (3V3) is at the antenna end (right); row 1 = pins 1-22, row 2 = 23-44.
ESP_X, ESP_Y = 60.96, 33.02    # pin 1; 5.08 mm higher than rev 1's bottom row allows, for J7/J8 below
ROW = 25.40                    # row spacing (Espressif drawing: 25.40 mm)
P = 2.54
def esp(pin):
    if pin <= 22:
        return (ESP_X - (pin - 1) * P, ESP_Y)
    return (ESP_X - (pin - 23) * P, ESP_Y + ROW)

# antenna end of the ESP32 board: no copper (both sides)
ANTENNA = (62.6, ESP_Y - 3.0, 71.6, ESP_Y + ROW + 3.0)

R762 = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"
CAP = "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm"
DIO = "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal"
DIP8 = "Package_DIP:DIP-8_W7.62mm_Socket"
DIP14 = "Package_DIP:DIP-14_W7.62mm_Socket"
SOCK = lambda n: f"Connector_PinSocket_2.54mm:PinSocket_1x{n:02d}_P2.54mm_Vertical"

HDR_Y = 25.40                  # the row of lead headers above the ESP32
J8_Y = 30.48                   # screen 2, between the header row and the ESP32
SR_Y = 34.29                   # screen 2's series resistors

# ref, value, footprint, symbol kind, {pad: net}, (x, y) on the board, rotation
PARTS = [
    # --- the ESP32-S3 board (two 1x22 female headers) -------------------
    ("U1", "ESP32-S3 DevKit N16R8", f"{LIB}:ESP32-S3-DevKitC-1_2x22_W25.40mm", "ESP32",
     {1: "+3V3", 2: "+3V3", 4: "GPIO4", 5: "GPIO5", 6: "GPIO6", 7: "GPIO7", 8: "GPIO15",
      9: "GPIO16", 10: "GPIO17", 11: "GPIO18", 12: "GPIO8", 13: "GPIO3", 15: "GPIO9",
      16: "GPIO10", 17: "GPIO11", 18: "GPIO12", 19: "GPIO13", 20: "GPIO14", 21: "+5V",
      22: "GND", 23: "GND", 24: "GPIO43", 25: "GPIO44", 26: "GPIO1", 27: "GPIO2",
      28: "GPIO42", 29: "GPIO41", 30: "GPIO40", 31: "GPIO39", 32: "GPIO38", 36: "GPIO0",
      38: "GPIO48", 40: "GPIO21", 41: "GPIO20", 42: "GPIO19", 43: "GND", 44: "GND"},
     (ESP_X, ESP_Y), 0),

    # --- series resistors, right at the ESP32 pins ---------------------
    # screen 2 (above the ESP32): SCL from pin 12, SDA from pin 7
    # screen 2's series resistors, under the module just below their pins
    ("R11", "33", R762, "R", {1: "GPIO8", 2: "SCL2"}, (esp(12)[0], ESP_Y + 4.0), 270),
    ("R12", "33", R762, "R", {1: "GPIO7", 2: "SDA2"}, (esp(7)[0], ESP_Y + 4.0), 270),
    # SD card and screen 1 (under the ESP32): clock from pin 8, MOSI from pin 6

    # --- screens and SD card ----------------------------------------------
    # J7 screen 1 (ST7789), right-hand side, pin 1 (GND) at the bottom
    ("J7", "Display 1 ST7789", SOCK(8), "CONN8",
     {1: "GND", 2: "+3V3", 3: "SCK", 4: "MOSI", 5: "GPIO13", 6: "GPIO21", 7: "GPIO12", 8: "BL"},
     (80.01, 63.50), 180),
    # J8 screen 2 (NV3007), above the ESP32's left half, pin 1 (GND) on the left
    ("J8", "Display 2 NV3007", SOCK(8), "CONN8",
     {1: "GND", 2: "+3V3", 3: "SCL2", 4: "SDA2", 5: "GPIO14", 6: "GPIO18", 7: "GND", 8: "BL"},
     (30.48, J8_Y), 90),
    # J9 SD card, above the ESP32's antenna end, 10 mm from J8; pin 1 (GND) on the right
    ("J9", "SD card", SOCK(6), "CONN6",
     {1: "GND", 2: "+3V3", 3: "GPIO5", 4: "MOSI", 5: "SCK", 6: "GPIO1"},
     (71.12, J8_Y), 270),
    # Q1 backlight switch (P-channel), R1 holds it off until the ESP32 starts
    ("Q1", "AO3401A", "Package_TO_SOT_SMD:SOT-23", "PMOS",
     {1: "GPIO10", 2: "+3V3", 3: "BL"}, (52.07, 26.67), 0),
    ("R1", "10k", R762, "R", {1: "+3V3", 2: "GPIO10"}, (58.75, 22.55), 180),

    # --- buttons, power (right-hand column, as rev 1) -----------------------
    ("J5", "Power switch", SOCK(2), "CONN2", {1: "+5V", 2: "VUSB"}, (86.36, 10.16), 180),
    ("J4", "Buttons 12-13", SOCK(3), "CONN3", {1: "GPIO42", 2: "GPIO16", 3: "GND"},
     (86.36, 20.32), 180),
    ("J3", "Buttons 9-11", SOCK(4), "CONN4", {1: "GPIO44", 2: "GPIO43", 3: "GPIO48", 4: "GND"},
     (86.36, 33.02), 180),
    ("J2", "Buttons 4-8", SOCK(6), "CONN6",
     {1: "GPIO41", 2: "GPIO40", 3: "GPIO39", 4: "GPIO38", 5: "GPIO3", 6: "GND"},
     (86.36, 50.80), 180),
    ("J1", "Buttons 1-3", SOCK(4), "CONN4", {1: "GPIO0", 2: "GPIO2", 3: "GPIO4", 4: "GND"},
     (86.36, 62.23), 180),
    ("R2", "10k", R762, "R", {1: "+3V3", 2: "GPIO0"}, (20.32, 67.31), 0),

    # --- USB-C, SAM2695 -------------------------------------------------------
    ("J10", "USB-C adapter", SOCK(4), "CONN4", {1: "VUSB", 2: "GND", 3: "GPIO20", 4: "GPIO19"},
     (10.16, HDR_Y), 270),
    ("J6", "SAM2695", SOCK(3), "CONN3", {1: "GND", 2: "+3V3", 3: "GPIO17"}, (76.20, 3.81), 90),

    # --- MIDI out and thru: 74HCT14 ----------------------------------------------
    ("IC3", "74HCT14", DIP14, "74HCT14",
     {1: "GPIO17", 2: "INV_A", 3: "INV_A", 4: "HC_OUT", 5: "GPIO9", 6: "INV_B", 7: "GND",
      8: "HC_THRU", 9: "INV_B", 11: "GND", 13: "GND", 14: "+5V"},
     (6.35, 12.70), 90),
    ("C3", "100n", CAP, "C", {1: "+5V", 2: "GND"}, (3.18, 12.70), 90),
    ("R9", "220", R762, "R", {1: "+5V", 2: "MOUT_SRC"}, (2.54, 16.51), 0),
    ("R7", "220", R762, "R", {1: "HC_OUT", 2: "MOUT_TX"}, (12.70, 16.51), 0),
    ("R10", "220", R762, "R", {1: "+5V", 2: "THRU_SRC"}, (2.54, 20.32), 0),
    ("R8", "220", R762, "R", {1: "HC_THRU", 2: "THRU_TX"}, (12.70, 20.32), 0),
    ("J13", "MIDI Out", SOCK(2), "CONN2", {1: "MOUT_SRC", 2: "MOUT_TX"}, (17.78, HDR_Y), 270),
    ("J12", "MIDI Thru", SOCK(2), "CONN2", {1: "THRU_SRC", 2: "THRU_TX"}, (25.40, HDR_Y), 270),

    # --- MIDI in 1 (back): IC2, MIDI in 2 (front): IC1 ----------------------------
    ("J14", "MIDI In 1 (back)", SOCK(2), "CONN2", {1: "MIDI1_SRC", 2: "MIDI1_K"}, (33.02, HDR_Y), 270),
    ("J11", "MIDI In 2 (front)", SOCK(2), "CONN2", {1: "MIDI2_SRC", 2: "MIDI2_K"}, (40.64, HDR_Y), 270),
    ("IC2", "6N137", DIP8, "6N137",
     {2: "MIDI1_A", 3: "MIDI1_K", 5: "GND", 6: "GPIO9", 7: "+5V", 8: "+5V"},
     (29.85, 12.70), 90),
    ("R5", "220", R762, "R", {1: "MIDI1_SRC", 2: "MIDI1_A"}, (25.40, 20.32), 0),
    ("D2", "1N4148", DIO, "D", {1: "MIDI1_A", 2: "MIDI1_K"}, (25.40, 16.51), 0),
    ("R6", "10k", R762, "R", {1: "+3V3", 2: "GPIO9"}, (27.94, 1.90), 0),
    ("C2", "100n", CAP, "C", {1: "+5V", 2: "GND"}, (26.00, 10.16), 90),
    ("IC1", "6N137", DIP8, "6N137",
     {2: "MIDI2_A", 3: "MIDI2_K", 5: "GND", 6: "GPIO11", 7: "+5V", 8: "+5V"},
     (44.45, 12.70), 90),
    ("R3", "220", R762, "R", {1: "MIDI2_SRC", 2: "MIDI2_A"}, (40.64, 20.32), 0),
    ("D1", "1N4148", DIO, "D", {1: "MIDI2_A", 2: "MIDI2_K"}, (40.64, 16.51), 0),
    ("R4", "10k", R762, "R", {1: "+3V3", 2: "GPIO11"}, (43.18, 1.90), 0),
    ("C1", "100n", CAP, "C", {1: "+5V", 2: "GND"}, (41.00, 10.16), 90),
] + [(f"H{i+1}", "M2", "MountingHole:MountingHole_2.5mm", None, {}, p, 0)
     for i, p in enumerate([(2.0, 2.0), (88.0, 2.0), (2.0, 68.0), (88.0, 68.0)])]
# SCK and MOSI have no series resistors (agreed), so they are GPIO15 / GPIO6
_REN = {"SCK": "GPIO15", "MOSI": "GPIO6"}
PARTS = [(r, v, f, k, {n: _REN.get(net, net) for n, net in pins.items()}, p, rot)
         for r, v, f, k, pins, p, rot in PARTS]

# Rev 2 GPIOs (firmware needs the matching rev 2 pin setting). Each connector
# gets ESP32 pins right next to it:
#   SD card J9 (pins 6..3 straight above ESP32 pins 9..6):
#     CS GPIO1->16, SCK GPIO15 (same), MOSI GPIO6->7, MISO GPIO5->6
#   screen 1 J7: SCK/MOSI shared, pin 5 GPIO13->38, pin 6 GPIO21->39, pin 7 (CS) GPIO12->40
#   screen 2 J8: SCL GPIO8->41 (via R11), SDA GPIO7->42 (via R12), pin 5 GPIO14->5, pin 6 GPIO18->1
#   buttons: J2 pins 1-4 GPIO41/40/39/38 -> 12/13/14/21, J4 pins 1-2 GPIO42/16 -> 18/8
#   unchanged: J1 (GPIO0/2/4), J2 pin 5 (GPIO3), J3 (GPIO44/43/48), MIDI, USB, backlight
REV2_PINS = {
    "J9": {3: "GPIO6", 4: "GPIO7", 5: "GPIO15", 6: "GPIO16"},
    "J7": {3: "GPIO15", 4: "GPIO7", 5: "GPIO38", 6: "GPIO39", 7: "GPIO40"},
    "R11": {1: "GPIO41"},
    "R12": {1: "GPIO42"},
    "J8": {5: "GPIO5", 6: "GPIO1"},
    "J2": {1: "GPIO12", 2: "GPIO13", 3: "GPIO14", 4: "GPIO21"},
    "J4": {1: "GPIO18", 2: "GPIO8"},
}
PARTS = [(r, v, f, k, {**pins, **REV2_PINS.get(r, {})}, p, rot) for r, v, f, k, pins, p, rot in PARTS]

# Router groups (route.py): screen 2's lines keep well away from the SD card's
# and screen 1's, on both sides of the board; the fast ones stay on the top
# side with unbroken ground under them.
GROUP_S2 = ["GPIO41", "SCL2", "GPIO42", "SDA2", "GPIO5", "GPIO1"]          # screen 2
GROUP_BUS = ["GPIO15", "GPIO7", "GPIO6", "GPIO16", "GPIO38", "GPIO39", "GPIO40"]  # SD + screen 1
FAST = ["GPIO41", "SCL2", "GPIO42", "SDA2", "GPIO15", "GPIO7", "GPIO6", "GPIO16"]

# ---------------------------------------------------------------- symbols
ESP_NAMES = {1: "3V3", 2: "3V3", 3: "RST", 4: "4", 5: "5", 6: "6", 7: "7", 8: "15", 9: "16",
             10: "17", 11: "18", 12: "8", 13: "3", 14: "46", 15: "9", 16: "10", 17: "11",
             18: "12", 19: "13", 20: "14", 21: "5V", 22: "GND", 23: "GND", 24: "TX/43",
             25: "RX/44", 26: "1", 27: "2", 28: "42", 29: "41", 30: "40", 31: "39", 32: "38",
             33: "37", 34: "36", 35: "35", 36: "0", 37: "45", 38: "48", 39: "47", 40: "21",
             41: "20", 42: "19", 43: "GND", 44: "GND"}
SYMS = {
    "ESP32": ("U", [(p, ESP_NAMES[p], "L") for p in range(1, 23)] +
                   [(p, ESP_NAMES[p], "R") for p in range(23, 45)], 15.24),
    "6N137": ("IC", [(2, "A", "L"), (3, "K", "L"), (1, "NC", "L"), (4, "NC", "L"),
                     (8, "VCC", "R"), (7, "VE", "R"), (6, "VO", "R"), (5, "GND", "R")], 10.16),
    "74HCT14": ("IC", [(1, "1A", "L"), (3, "2A", "L"), (5, "3A", "L"), (9, "4A", "L"),
                       (11, "5A", "L"), (13, "6A", "L"), (14, "VCC", "L"), (7, "GND", "L"),
                       (2, "1Y", "R"), (4, "2Y", "R"), (6, "3Y", "R"), (8, "4Y", "R"),
                       (10, "5Y", "R"), (12, "6Y", "R")], 10.16),
    "PMOS": ("Q", [(1, "G", "L"), (2, "S", "R"), (3, "D", "R")], 7.62),
}
for n in (2, 3, 4, 6, 8):
    SYMS[f"CONN{n}"] = ("J", [(p, str(p), "R") for p in range(1, n + 1)], 5.08)

def f(v):
    return f"{v:.4f}".rstrip("0").rstrip(".")

FONT = '(effects (font (size 1.27 1.27)))'
HIDE = '(effects (font (size 1.27 1.27)) hide)'

def sym_pins(kind):
    """[(pad, x, y, angle)] in symbol units (y up), pin end points."""
    if kind in ("R", "C", "D"):
        return [(1, 0, 3.81, 270), (2, 0, -3.81, 90)]
    _, pins, w = SYMS[kind]
    out = []
    for side in "LR":
        ps = [p for p in pins if p[2] == side]
        for i, (pad, name, _) in enumerate(ps):
            y = -i * 2.54
            out.append((pad, -w / 2 - 2.54, y, 0) if side == "L" else (pad, w / 2 + 2.54, y, 180))
    return out

def sym_body(kind):
    if kind == "R":
        return '(rectangle (start -1.016 2.54) (end 1.016 -2.54) (stroke (width 0.254) (type default)) (fill (type none)))'
    if kind == "C":
        return ('(polyline (pts (xy -2.032 0.762) (xy 2.032 0.762)) (stroke (width 0.508) (type default)) (fill (type none)))'
                '(polyline (pts (xy -2.032 -0.762) (xy 2.032 -0.762)) (stroke (width 0.508) (type default)) (fill (type none)))')
    if kind == "D":   # pad 1 = cathode (bar), at the top
        return ('(polyline (pts (xy -1.27 1.27) (xy 1.27 1.27)) (stroke (width 0.254) (type default)) (fill (type none)))'
                '(polyline (pts (xy -1.27 -1.27) (xy 1.27 -1.27) (xy 0 1.27) (xy -1.27 -1.27)) (stroke (width 0.254) (type default)) (fill (type none)))')
    _, pins, w = SYMS[kind]
    n = max(len([p for p in pins if p[2] == "L"]), len([p for p in pins if p[2] == "R"]))
    return (f'(rectangle (start {f(-w/2)} 2.54) (end {f(w/2)} {f(-(n - 1) * 2.54 - 2.54)}) '
            '(stroke (width 0.254) (type default)) (fill (type background)))')

def lib_symbol(kind, prefix=""):
    ref = {"R": "R", "C": "C", "D": "D"}.get(kind) or SYMS[kind][0]
    names = {p: n for p, n, _ in SYMS[kind][1]} if kind in SYMS else {}
    hidden = kind in ("R", "C", "D")
    s = [f'(symbol "{prefix}{kind}" '
         + ('(pin_names hide) ' if hidden else '(pin_names (offset 0.762)) ')
         + '(in_bom yes) (on_board yes)',
         f'(property "Reference" "{ref}" (at 0 5.08 0) {FONT})',
         f'(property "Value" "{kind}" (at 0 -5.08 0) {FONT})',
         f'(property "Footprint" "" (at 0 0 0) {HIDE})',
         f'(property "Datasheet" "" (at 0 0 0) {HIDE})',
         f'(symbol "{kind}_0_1" {sym_body(kind)})',
         f'(symbol "{kind}_1_1"']
    for pad, x, y, a in sym_pins(kind):
        nm = names.get(pad, "~")
        s.append(f'(pin passive line (at {f(x)} {f(y)} {a}) (length 2.54) '
                 f'(name "{nm}" {FONT}) (number "{pad}" {FONT}))')
    s.append('))')
    return "\n".join(s)

def write_symbol_lib():
    kinds = list(SYMS) + ["R", "C", "D"]
    body = "\n".join(lib_symbol(k) for k in kinds)
    open(os.path.join(HERE, f"{LIB}.kicad_sym"), "w").write(
        f'(kicad_symbol_lib (version 20220914) (generator gen_py)\n{body}\n)\n')
    return kinds

# ---------------------------------------------------------------- footprints
def write_footprints():
    """ESP32-S3-DevKitC-1: two 1x22 rows, 2.54 mm pitch, 25.40 mm apart
    (Espressif's PCB drawing for the DevKitC-1).  Origin = pin 1 (3V3, antenna
    end); pins 1-22 run to -x, pins 23-44 are the row 25.40 mm below."""
    d = os.path.join(HERE, f"{LIB}.pretty")
    os.makedirs(d, exist_ok=True)
    L = ['(footprint "ESP32-S3-DevKitC-1_2x22_W25.40mm" (version 20221018) (generator gen_py)',
         '  (layer "F.Cu")',
         '  (descr "ESP32-S3-DevKitC-1 on two 1x22 female headers, rows 25.40 mm apart (Espressif PCB drawing)")',
         '  (attr through_hole)',
         '  (fp_text reference "REF**" (at -26.67 6.35) (layer "F.SilkS") hide (effects (font (size 1 1) (thickness 0.15))))',
         '  (fp_text value "ESP32-S3-DevKitC-1" (at -26.67 12.7) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))']
    # the board outline (62.74 mm long), antenna end on the right
    x0, x1, y0, y1 = -53.34 - 4.70, 4.70, -1.30, ROW + 1.30
    L.append(f'  (fp_rect (start {f(x0)} {f(y0)}) (end {f(x1)} {f(y1)}) (stroke (width 0.12) (type solid)) (fill none) (layer "F.SilkS"))')
    L.append(f'  (fp_rect (start {f(x0)} {f(y0)}) (end {f(x1)} {f(y1)}) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))')
    L.append(f'  (fp_rect (start {f(x0-0.25)} {f(y0-0.25)}) (end {f(x1+0.25)} {f(y1+0.25)}) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))')
    L.append('  (fp_text user "ESP32-S3 DevKit N16R8 (antenna ->)" (at -26.67 12.7) (layer "F.SilkS") (effects (font (size 1.2 1.2) (thickness 0.18))))')
    L.append('  (fp_text user "USB" (at -55.5 12.7 90) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))')
    for n in range(1, 45):
        x, y = ((-(n - 1) * P, 0.0) if n <= 22 else (-(n - 23) * P, ROW))
        shape = "rect" if n == 1 else "circle"
        L.append(f'  (pad "{n}" thru_hole {shape} (at {f(x)} {f(y)}) (size 1.7 1.7) (drill 1.0) (layers "*.Cu" "*.Mask"))')
        L.append(f'  (fp_text user "{ESP_NAMES[n]}" (at {f(x)} {f(y + (1.9 if n <= 22 else -1.9))}) (layer "F.Fab") (effects (font (size 0.6 0.6) (thickness 0.1))))')
    L.append(')')
    open(os.path.join(d, "ESP32-S3-DevKitC-1_2x22_W25.40mm.kicad_mod"), "w").write("\n".join(L) + "\n")

# ---------------------------------------------------------------- schematic
SCH_POS = {
    "U1": (150, 60),
    "R11": (95, 40), "R12": (105, 40),
    "J8": (60, 40), "J9": (60, 90), "J7": (60, 130), "Q1": (240, 160), "R1": (265, 160),
    "J1": (240, 50), "J2": (240, 75), "J3": (240, 105), "J4": (240, 125), "J5": (240, 140), "R2": (265, 50),
    "J10": (300, 140), "J6": (300, 160),
    "IC3": (320, 50), "C3": (300, 30), "R9": (360, 30), "R7": (360, 50), "R10": (380, 30), "R8": (380, 50),
    "J13": (395, 40), "J12": (395, 60),
    "J14": (290, 205), "J11": (290, 245), "IC2": (330, 205), "IC1": (330, 245),
    "R5": (305, 200), "D2": (315, 215), "R6": (365, 195), "C2": (380, 200),
    "R3": (305, 240), "D1": (315, 255), "R4": (365, 235), "C1": (380, 240),
}
NOTES = [
    (20, 14, "MIDI Box main board rev 2   (generated by gen.py: edit PARTS there, not here)"),
    (20, 20, "R11 and R12 (33 ohm) sit between the ESP32 and screen 2: they soften the edges of screen 2's SCL and SDA."),
    (20, 26, "Screens and SD card: GND, 3V3 and the SPI lines; BL is the shared backlight, switched by Q1 (low = on)."),
    (230, 275, "MIDI in: 6N137 optocouplers, 1N4148 across each LED (band to the LED's anode)."),
    (300, 20, "MIDI out and thru: 74HCT14, 220 ohm to each DIN pin."),
]

def write_schematic(kinds):
    root = uid()
    out = [f'(kicad_sch (version 20230121) (generator eeschema)',
           f'(uuid {root})', '(paper "A3")',
           '(title_block (title "MIDI Box main board") (date "2026-12-14") (rev "2"))',
           '(lib_symbols']
    for k in kinds:
        out.append(lib_symbol(k, f"{LIB}:"))
    out.append(')')
    sym_uuid = {}
    for ref, val, fp, kind, pins, _, _ in PARTS:
        if kind is None:
            continue
        X, Y = SCH_POS[ref]
        u = uid()
        sym_uuid[ref] = u
        out.append(f'(symbol (lib_id "{LIB}:{kind}") (at {f(X)} {f(Y)} 0) (unit 1) '
                   f'(in_bom yes) (on_board yes) (dnp no) (uuid {u})')
        if kind in SYMS:
            rx, ry, vx, vy, just = X, Y - 7.62, X, Y - 5.08, ""
        else:
            rx, ry, vx, vy, just = X + 2.54, Y - 1.27, X + 2.54, Y + 1.27, " (justify left)"
        out.append(f'(property "Reference" "{ref}" (at {f(rx)} {f(ry)} 0) (effects (font (size 1.27 1.27)){just}))')
        out.append(f'(property "Value" "{val}" (at {f(vx)} {f(vy)} 0) (effects (font (size 1.27 1.27)){just}))')
        out.append(f'(property "Footprint" "{fp}" (at {f(X)} {f(Y)} 0) {HIDE})')
        out.append(f'(property "Datasheet" "" (at {f(X)} {f(Y)} 0) {HIDE})')
        for pad, *_ in sym_pins(kind):
            out.append(f'(pin "{pad}" (uuid {uid()}))')
        out.append(f'(instances (project "{NAME}" (path "/{root}" (reference "{ref}") (unit 1)))))')
        for pad, x, y, a in sym_pins(kind):
            px, py = X + x, Y - y
            net = pins.get(pad)
            if net is None:
                out.append(f'(no_connect (at {f(px)} {f(py)}) (uuid {uid()}))')
                continue
            dx, dy = {0: (-2.54, 0), 180: (2.54, 0), 270: (0, -2.54), 90: (0, 2.54)}[a]
            ex, ey = px + dx, py + dy
            out.append(f'(wire (pts (xy {f(px)} {f(py)}) (xy {f(ex)} {f(ey)})) '
                       f'(stroke (width 0) (type default)) (uuid {uid()}))')
            la, just = {0: (180, "right"), 180: (0, "left"), 270: (90, "left"), 90: (270, "right")}[a]
            out.append(f'(label "{net}" (at {f(ex)} {f(ey)} {la}) '
                       f'(effects (font (size 1.27 1.27)) (justify {just} bottom)) (uuid {uid()}))')
    for x, y, t in NOTES:
        out.append(f'(text "{t}" (at {x} {y} 0) (effects (font (size 1.5 1.5)) (justify left bottom)) (uuid {uid()}))')
    out.append('(sheet_instances (path "/" (page "1")))')
    out.append(')')
    open(os.path.join(HERE, f"{NAME}.kicad_sch"), "w").write("\n".join(out) + "\n")
    return sym_uuid

# ---------------------------------------------------------------- project files
def write_project():
    nc = lambda name, w, vd, vh: {"name": name, "clearance": 0.2, "track_width": w, "via_diameter": vd,
                                  "via_drill": vh, "microvia_diameter": 0.3, "microvia_drill": 0.1,
                                  "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25, "diff_pair_width": 0.2,
                                  "line_style": 0, "pcb_color": "rgba(0, 0, 0, 0.000)",
                                  "schematic_color": "rgba(0, 0, 0, 0.000)", "wire_width": 6, "bus_width": 12}
    pro = {
        "board": {"design_settings": {"rules": {
            "min_clearance": 0.2, "min_track_width": 0.2, "min_via_diameter": 0.6,
            "min_through_hole_diameter": 0.3, "min_copper_edge_clearance": 0.3,
            "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25, "min_silk_clearance": 0.0}}},
        "meta": {"filename": f"{NAME}.kicad_pro", "version": 1},
        "net_settings": {"classes": [nc("Default", 0.25, 0.8, 0.4), nc("Power5V", 1.2, 1.0, 0.5),
                                     nc("Power3V3", 1.0, 1.0, 0.5), nc("GND", 0.8, 1.0, 0.5)],
                         "meta": {"version": 3},
                         "netclass_patterns": [{"netclass": "Power5V", "pattern": "+5V"},
                                               {"netclass": "Power5V", "pattern": "VUSB"},
                                               {"netclass": "Power3V3", "pattern": "+3V3"},
                                               {"netclass": "GND", "pattern": "GND"}]},
        "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
    }
    open(os.path.join(HERE, f"{NAME}.kicad_pro"), "w").write(json.dumps(pro, indent=2) + "\n")
    open(os.path.join(HERE, "sym-lib-table"), "w").write(
        f'(sym_lib_table\n  (lib (name "{LIB}")(type "KiCad")(uri "${{KIPRJMOD}}/{LIB}.kicad_sym")(options "")(descr "MIDI Box"))\n)\n')
    open(os.path.join(HERE, "fp-lib-table"), "w").write(
        f'(fp_lib_table\n  (lib (name "{LIB}")(type "KiCad")(uri "${{KIPRJMOD}}/{LIB}.pretty")(options "")(descr "MIDI Box"))\n)\n')

# ---------------------------------------------------------------- board
def mm(v):
    import pcbnew
    return pcbnew.FromMM(v)

def pt(x, y):
    import pcbnew
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))

# silkscreen: pin names beside every lead header, and the group names
# (text, x, y, angle, size); angle 90 = reads bottom to top
def pin_labels():
    out = []
    rev1 = rev1_positions()
    pos = {}
    for r, _, _, _, _, (x, y), rot in PARTS:
        if r in rev1 and r != "U1":
            x, y, rot = rev1[r]
        if r in MOVED:
            x, y, rot = MOVED[r]
        pos[r] = (x, y, rot)
    def col(ref, names, dx, ang=0, size=0.8):       # vertical header (rot 180): pin n at y - (n-1)*2.54
        x, y, _ = pos[ref]
        for i, n in enumerate(names):
            out.append((n, x + dx, y - i * P, ang, size))
    def row(ref, names, dy, sign=-1, size=0.8):     # horizontal header: pin n at x + sign*(n-1)*2.54
        x, y, _ = pos[ref]
        for i, n in enumerate(names):
            out.append((n, x + sign * i * P, y + dy, 90, size))
    col("J5", ["5V", "USB"], -3.1)
    col("J4", ["G18", "G8", "GND"], -3.1)
    out[-2] = (out[-2][0], out[-2][1] - 1.0) + out[-2][2:]      # G8: 1 mm left, off the via
    col("J3", ["G44", "G43", "G48", "GND"], -3.1)
    col("J2", ["G12", "G13", "G14", "G21", "G3", "GND"], -3.1)
    col("J1", ["G0", "G2", "G4", "GND"], -3.1)
    # bottom connectors: pin names under the pins, flat
    def flat(ref, names, sign, dy=2.15):        # clear of the box (box edge at 1.27)
        x, y, _ = pos[ref]
        for i, n in enumerate(names):
            out.append((n, x + sign * i * P, y + dy, 0, (0.5, 0.8)))     # narrow, fits a 2.54 pitch
    flat("J7", ["GND", "VCC", "SCL", "SDA", "RES", "DC", "CS", "BL"], +1)
    flat("J8", ["GND", "VCC", "SCL", "SDA", "RES", "DC", "CS", "BL"], +1)
    flat("J10", ["5V", "GND", "D+", "D-"], -1)
    flat("J9", ["GND", "3V3", "DO", "DI", "SCK", "CS"], -1)
    flat("J6", ["GND", "3V3", "RX"], +1)
    for ref in ("J13", "J12", "J14", "J11"):
        flat(ref, ["+", "D"], -1)
    # group names on the free side of each header
    jx = lambda r, n: pos[r][0] + (n - 1) * P * (1 if pos[r][2] == 90 else -1)
    # connector names above the pin names (screen 2's sits over pins 6-8,
    # clear of R11/R12)
    out += [("DISPLAY 1", (jx("J7", 1) + jx("J7", 8)) / 2, pos["J7"][1] - 2.65, 0, 1.0),
            ("DISPLAY 2", jx("J8", 8) + 1.0, pos["J8"][1] - 2.65, 0, 1.0),
            ("SD CARD", (jx("J9", 1) + jx("J9", 6)) / 2, pos["J9"][1] - 2.3, 0, 0.9),
            ("USB-C", (jx("J10", 1) + jx("J10", 4)) / 2, pos["J10"][1] - 2.65, 0, 1.0),
            ("BTN 12-13", 88.6, pos["J4"][1] - 2.54, 90, 0.8),
            ("BUTTONS 9-11", 88.6, pos["J3"][1] - 3.81, 90, 0.8),
            ("BUTTONS 4-8", 88.6, pos["J2"][1] - 6.35, 90, 0.8),
            ("BUTTONS 1-3", 88.6, pos["J1"][1] - 3.81, 90, 0.8),
            ("POWER", 88.6, pos["J5"][1] - 1.27, 90, 0.8),
            ("MIDI Box Rev 2", 11.6, 1.6, 0, 1.1)]     # top left, past the hole
    for ref, name in (("J14", "IN 1"), ("J13", "OUT"), ("J12", "THRU"), ("J11", "IN 2")):
        out.append((name, (jx(ref, 1) + jx(ref, 2)) / 2, pos[ref][1] - 2.3, 0, 0.8))
    # "MIDI" above OUT and THRU
    out.append(("MIDI", (jx("J13", 1) + jx("J13", 2) + jx("J12", 1) + jx("J12", 2)) / 4 + 1.5, pos["J13"][1] - 4.1, 0, 0.8))
    out.append(("SAM2695", (jx("J6", 1) + jx("J6", 3)) / 2, pos["J6"][1] - 2.3, 0, 0.8))
    return out

def make_board(sym_uuid):
    import pcbnew
    path = os.path.join(HERE, f"{NAME}.kicad_pcb")
    if os.path.exists(path):
        os.remove(path)
    b = pcbnew.NewBoard(path)
    nets = {}
    for *_, pins, _, _ in PARTS:
        for n in pins.values():
            if n not in nets:
                ni = pcbnew.NETINFO_ITEM(b, n)
                b.Add(ni)
                nets[n] = ni
    rev1 = rev1_positions()
    for ref, val, fpid, kind, pins, (x, y), rot in PARTS:
        if ref in rev1 and ref != "U1":
            x, y, rot = rev1[ref]      # every rev 1 part stays where it was
        if ref in MOVED:
            x, y, rot = MOVED[ref]
        lib, name = fpid.split(":")
        lp = os.path.join(HERE, f"{LIB}.pretty") if lib == LIB else os.path.join(KFP, lib + ".pretty")
        fp = pcbnew.FootprintLoad(lp, name)
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(ref)
        fp.SetValue(val)
        b.Add(fp)
        fp.SetPosition(pt(x, y))
        fp.SetOrientationDegrees(rot)
        if ref in sym_uuid:
            fp.SetPath(pcbnew.KIID_PATH(f"/{sym_uuid[ref]}"))
        r = fp.Reference()
        r.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
        r.SetTextThickness(mm(0.12))
        if ref.startswith("J") or ref.startswith("H"):
            r.SetVisible(False)          # the pin labels and group names say it; no hole labels
        for it in fp.GraphicalItems():
            # no "K" cathode text by the diodes (the band shows it)
            if it.GetClass() == "MGRAPHIC" or not hasattr(it, "GetText"):
                continue
            if it.GetLayer() == pcbnew.F_SilkS and it.GetText() == "K":
                it.SetLayer(pcbnew.F_Fab)        # off the silk
        if ref in REF_LEFT:
            # reference to the left of the part
            xs = [pd.GetPosition().x for pd in fp.Pads()]
            ys = [pd.GetPosition().y for pd in fp.Pads()]
            r.SetTextAngleDegrees(0)
            r.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT)
            r.SetPosition(pcbnew.VECTOR2I(min(xs) - mm(1.3), (min(ys) + max(ys)) // 2))
        if ref == "R2":
            r.SetPosition(r.GetPosition() + pcbnew.VECTOR2I(mm(-1.5), 0))   # off the via
        if ref in REF_RIGHT:
            xs = [pd.GetPosition().x for pd in fp.Pads()]
            ys = [pd.GetPosition().y for pd in fp.Pads()]
            r.SetTextAngleDegrees(0)
            r.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
            r.SetPosition(pcbnew.VECTOR2I(max(xs) + mm(1.3), (min(ys) + max(ys)) // 2))
        for pad in fp.Pads():
            n = pins.get(int(pad.GetNumber())) if pad.GetNumber().isdigit() else None
            if n:
                pad.SetNet(nets[n])
    # sockets: one box round all the pins (KiCad's outline leaves pin 1 out)
    for fp in b.GetFootprints():
        if not fp.GetFPID().GetLibItemName().wx_str().startswith("PinSocket_1x"):
            continue
        for it in fp.GraphicalItems():
            if it.GetLayer() == pcbnew.F_SilkS and not hasattr(it, "GetText"):
                it.SetLayer(pcbnew.F_Fab)        # KiCad's outline moves off the silk
        xs = [pd.GetPosition().x for pd in fp.Pads()]
        ys = [pd.GetPosition().y for pd in fp.Pads()]
        h = mm(1.27)
        box = pcbnew.PCB_SHAPE(b)
        box.SetShape(pcbnew.SHAPE_T_RECT)
        box.SetStart(pcbnew.VECTOR2I(min(xs) - h, min(ys) - h))
        box.SetEnd(pcbnew.VECTOR2I(max(xs) + h, max(ys) + h))
        box.SetLayer(pcbnew.F_SilkS); box.SetWidth(mm(0.12))
        b.Add(box)
    # outline
    for (x1, y1), (x2, y2) in [((0, 0), (W, 0)), ((W, 0), (W, H)), ((W, H), (0, H)), ((0, H), (0, 0))]:
        s = pcbnew.PCB_SHAPE(b)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(x1, y1)); s.SetEnd(pt(x2, y2))
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1))
        b.Add(s)
    # antenna keep-out (no tracks, vias or copper pour, both sides)
    z = pcbnew.ZONE(b)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowCopperPour(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
    ls = pcbnew.LSET(); ls.AddLayer(pcbnew.F_Cu); ls.AddLayer(pcbnew.B_Cu)
    z.SetLayerSet(ls)
    o = z.Outline(); o.NewOutline()
    ax0, ay0, ax1, ay1 = ANTENNA
    for x, y2 in [(ax0, ay0), (ax1, ay0), (ax1, ay1), (ax0, ay1)]:
        o.Append(mm(OX + x), mm(OY + y2))
    z.SetZoneName("ANTENNA")
    b.Add(z)
    t = pcbnew.PCB_TEXT(b)
    t.SetText("ANTENNA"); t.SetPosition(pt(ax1 - 1.4, (ay0 + ay1) / 2)); t.SetLayer(pcbnew.F_SilkS)   # clear of the ESP32 box
    t.SetTextSize(pcbnew.VECTOR2I(mm(1.0), mm(1.0))); t.SetTextThickness(mm(0.15)); t.SetTextAngleDegrees(90)
    b.Add(t)
    for txt, x, y, ang, size in pin_labels():
        t = pcbnew.PCB_TEXT(b)
        t.SetText(txt); t.SetPosition(pt(x, y)); t.SetLayer(pcbnew.F_SilkS)
        w, h = size if isinstance(size, tuple) else (size, size)      # (width, height) or one size
        t.SetTextSize(pcbnew.VECTOR2I(mm(w), mm(h))); t.SetTextThickness(mm(0.15 if h >= 1 else 0.1 if w < 0.7 else 0.12))
        t.SetTextAngleDegrees(ang)
        b.Add(t)
    pcbnew.SaveBoard(path, b)
    return path

NOTE = {"U1": "plugs into two 1x22 female headers, rows 25.40 mm apart",
        "IC1": "+ 8-pin socket", "IC2": "+ 8-pin socket", "IC3": "+ 14-pin socket",
        "Q1": "SOT-23, surface mount, marking up",
        "R11": "series resistor at the ESP32 pin", "J7": "female header", "J8": "female header"}

# The only parts moved from rev 1 (agreed): the SD card (J9) and USB (J10)
# swap places, so J9's SCK/MOSI/CS sit right above ESP32 pins 8/6/5.
MOVED = {
    "J9": (53.34, 27.94, -90),     # pins 1-6 at x 153.34 .. 140.64 (SCK above pin 8)
    # both screens along the bottom edge, pin 1 (GND) leftmost; screen 2 left
    # along the bottom, left to right: USB, screen 1, screen 2 (pin 1 leftmost)
    "J10": (20.32, 67.056, 270),    # pins x 120.32 .. 112.70, GPIO20/19 right under their ESP32 pins
    "J7": (25.40, 67.056, 90),      # screen 1, pins x 125.40 .. 143.18
    "J8": (48.26, 67.056, 90),      # screen 2, pins x 148.26 .. 166.04
    # right column, top to bottom: buttons J4, J3, J2, J1, then power J5
    "J4": (86.36, 12.70, 180),
    "J3": (86.36, 25.40, 180),
    "J2": (86.36, 43.18, 180),
    "J1": (86.36, 55.88, 180),
    "J5": (86.36, 62.484, 180),
    # screen 2's 33 ohm resistors in two rows in the strip between the ESP32 and J8,
    # each running straight from its ESP32 pin (GPIO41 / GPIO42) to its J8 pin
    "R11": (45.72, 61.087, 0),     # straight from GPIO41 to J8 SCL (upper row)
    "R12": (48.26, 64.389, 0),     # straight from GPIO42 to J8 SDA (lower row)
    # backlight switch and its pull-up: in the free space right of the antenna
    # area (where J8/J7 were), close to the screens' BL pins at the bottom
    "R1": (74.168, 41.656, 0),
    "Q1": (78.105, 47.879, 0),
}

# references drawn to the left of their part
REF_LEFT = ("R7", "R8", "R9", "R10", "R3", "R5", "D1", "D2", "R11", "R12")
REF_RIGHT = ()

def rev1_positions():
    """Part positions kept from the first layout, relative to OX, OY."""
    return {
        "IC2": (60.96000000000001, 16.510000000000005, 90.0),
        "IC1": (43.18000000000001, 16.510000000000005, 90.0),
        "J14": (7.6200000000000045, 27.939999999999998, -90.0),
        "R7": (5.079999999999998, 6.349999999999994, 0.0),
        "H1": (2.0, 2.0, 0.0),
        "J7": (80.00999999999999, 63.5, 180.0),
        "R6": (58.41999999999999, 5.079999999999998, 0.0),
        "R9": (5.079999999999998, 10.159999999999997, 0.0),
        "R4": (40.639999999999986, 5.079999999999998, 0.0),
        "J2": (86.36000000000001, 50.8, 180.0),
        "Q1": (74.93, 27.939999999999998, 0.0),
        "U1": (60.96000000000001, 35.56, 0.0),
        "R5": (60.96000000000001, 22.86, 0.0),
        "J10": (50.80000000000001, 27.939999999999998, -90.0),
        "C1": (55.879999999999995, 13.969999999999999, 90.0),
        "R2": (11.430000000000007, 21.590000000000003, 0.0),
        "C3": (22.86, 5.079999999999998, 0.0),
        "J1": (86.36000000000001, 63.5, 180.0),
        "J3": (86.36000000000001, 33.019999999999996, 180.0),
        "J12": (22.86, 27.939999999999998, -90.0),
        "C2": (72.38999999999999, 16.510000000000005, 90.0),
        "D1": (44.44999999999999, 19.685000000000002, 0.0),
        "J8": (80.00999999999999, 40.64, 180.0),
        "J9": (68.58000000000001, 27.939999999999998, -90.0),
        "J4": (86.36000000000001, 20.319999999999993, 180.0),
        "J13": (15.239999999999995, 27.939999999999998, -90.0),
        "R1": (80.00999999999999, 8.254999999999995, -90.0),
        "IC3": (20.319999999999993, 16.510000000000005, 90.0),
        "J11": (30.47999999999999, 27.939999999999998, -90.0),
        "J6": (76.19999999999999, 3.8100000000000023, 90.0),
        "D2": (62.22999999999999, 19.685000000000002, 0.0),
        "R3": (43.18000000000001, 22.86, 0.0),
        "H4": (88.0, 68.0, 0.0),
        "R10": (5.079999999999998, 17.78, 0.0),
        "J5": (86.36000000000001, 10.159999999999997, 180.0),
        "H3": (2.0, 68.0, 0.0),
        "H2": (88.0, 2.0, 0.0),
        "R8": (5.079999999999998, 13.969999999999999, 0.0),
    }

def write_bom():
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    groups = {}
    for ref, val, fp, kind, *_ in PARTS:
        if kind is None:
            continue
        groups.setdefault((val, fp.split(":")[1]), []).append(ref)
    lines = ["Qty,Refs,Value,Footprint,Note"]
    for (val, fp), refs in groups.items():
        note = "; ".join(dict.fromkeys(NOTE[r] for r in refs if r in NOTE))
        lines.append(f'{len(refs)},"{" ".join(refs)}",{val},{fp},"{note}"')
    lines.append('2,"for U1",1x22 female header 2.54 mm,,"rows 25.40 mm apart (10 holes)"')
    lines.append('4,"H1-H4",M2 screw,MountingHole_2.5mm,')
    open(os.path.join(HERE, "out", f"{NAME}-bom.csv"), "w").write("\n".join(lines) + "\n")

def main():
    write_bom()
    kinds = write_symbol_lib()
    write_footprints()
    sym_uuid = write_schematic(kinds)
    write_project()
    path = make_board(sym_uuid)
    print("wrote", path)

if __name__ == "__main__":
    main()
