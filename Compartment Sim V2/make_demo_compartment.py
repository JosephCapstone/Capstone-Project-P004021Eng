#!/usr/bin/env python3
"""
make_demo_compartment.py
========================
Makes a ship compartment as a mesh. Makes a second mesh of the same compartment
with damage. Use the two meshes with sim_lidar_from_mesh.py.

PURPOSE
    The real sensor is not available. The simulator needs a compartment mesh.
    This script makes a baseline mesh and a damaged mesh. The damaged mesh
    is the same as the baseline mesh, except for the damage.
    The script writes the true damage data (position, size, depth, and the
    Stage 6 type that is expected). Use this data to check the pipeline results.
    The script also plans a sensor path (waypoints.csv).

THE ROOM
    The default room is a box. The origin is the center of the deck.
        x   long side     (fwd wall at +x, aft wall at -x)
        y   short side    (stbd wall at +y, port wall at -y)
        z   up            (deck at z = 0, overhead at z = height)
    Units: meters. The mesh is a surface. The room is closed.
    The room has stiffener ribs on the port wall, a pipe along the overhead,
    and an equipment locker. You can remove each one.
    A hatch opening in the aft wall is an option.
    Rays that go through the hatch do not hit anything.
    In a room with its own plan (L, T, U, ellipse, polygon) the hatch is a door in the
    wall that faces -x. Use --hatch-wall w<n> to choose another wall.

    OTHER ROOM SHAPES (need: pip install shapely mapbox-earcut)
        --plan L|T|U|ellipse   The length and the width are the box around the room.
        --polygon X,Y;X,Y;...  A custom plan. The corners are in meters.
        --notch A B            Size of the cut-out of L, T and U.
        --flare DEGREES        All walls lean outward at the top (0 to 30).
        --column X,Y,RADIUS    A round column from the deck to the overhead.
        --deck-step X0,Y0,X1,Y1,HEIGHT   A raised part of the deck.
        --bulkhead X0,Y0,X1,Y1 An inner wall from the deck to the overhead (b0, b1, ...).
        --door WALL,U,WIDTH,HEIGHT[,SILL]  An opening in a wall or a bulkhead.
        Use --column, --deck-step, --bulkhead, and --door more than once if
        necessary. If the first number is negative, use the "=" form:
        --column=-2,0,0.25
    A room that is not a box has one wall for each edge of the plan. The edges
    go counter-clockwise. The walls are named w0, w1, ... For the plan rect
    the old names also work (port = w0, fwd = w1, stbd = w2, aft = w3).
    On a wall w<n>, u is the distance along the edge from its middle, in the
    direction of the edge. The old box room keeps its own code, so its files
    do not change.

DAMAGE
    Each damage item has a type, a wall, a position, and a size.
        hole       A through hole in the wall. Rectangular.
        dent       A smooth dent into the wall. The depth is in meters.
        raised     A box that stands out from the wall. The depth is in meters.
        bulge      A smooth bump that stands out from the wall.
        buckle     Waves in the wall (options: waves, waves_v).
        pitting    Many small pits (options: count, radius, seed).
        crack      A narrow through slot (options: gap, seed).
        torn       A torn opening with bent petals (options: petals, bend, length, toward).
        bent_rib   A rib of the port wall that is bent.
        debris     Objects on the deck (options: shape, yaw, seed, count).
        puddle     A thin flat layer of water on the deck.
        equipment_missing   The locker is not there (deck item).
        equipment_moved     The locker is in another place (options: dx, dy, yaw).
    Position along the wall (u): the y value for the fwd and aft walls,
        the x value for the port and stbd walls. Measured from the room center.
    Height (v): the height of the damage center above the deck.
    For the four deck types, the wall is "deck", u is x, and v is y. The depth
    is the height above the deck.
    Damage text for the command line:
        type,wall,u,v,width,height[,depth][,key=value...]
        Example: hole,fwd,0.6,1.2,0.4,0.4
        Example: raised,stbd,1.0,1.4,0.3,0.3,0.06
        Example: pitting,port,0,1.2,0.6,0.6,0.01,count=40,seed=2
        Example: debris,deck,1.0,-1.0,0.5,0.5,0.15,shape=pile,material=rusted_steel
    Damage items must not overlap each other or the hatch.
    Damage smaller than 10 cm gets very few LiDAR points at 3 m range.
    The script checks each item and shows warnings. Some kinds cannot be seen
    in the geometry (for example the puddle). Their records have
    "detectable_in_geometry": false.

MATERIALS
    --materials ship     Painted steel walls and overhead, rubber deck, bare steel pipe.
    --materials none     All parts have the material "default" (default).
    --material PART=NAME Set one part, for example wall_port=rusted_steel.
    Damage kinds have their own material when the preset is not "none"
    (pitting and debris: rusted_steel, torn: bare_steel, puddle: wet_surface).
    Use material=NAME in the damage text to set it by hand.
    The scan script reads baseline.faces.npz and materials.json.

SENSOR PATH
    --path simple      A loop at a safe distance from the walls (default; the first
                       version of the script).
    --path coverage    A closed tour that sees the walls of any room. It avoids the
                       equipment, goes through the doors, does not run parallel to
                       one wall for long, and starts where the sensor sees structure
                       in front of it. It writes path_report.json.
    --path lawnmower   Parallel lanes. SLAM does not like them. Use this only to
                       test how bad parallel lanes are.
    Options: --path-seed, --path-clearance, --path-range, --lane-spacing, --path-start X Y.
    Check the path before you scan: python sim_check_path.py (see its header).

OUTPUT (inside the --output folder)
    baseline.<format>     The compartment without damage.
    baseline.faces.npz    Part, damage, and material of each face (for the labels).
    damaged.<format>      The compartment with damage. Only if damage is set.
    damaged.faces.npz     Same, for the damaged mesh.
    materials.json        The material table.
    damage.json           The true damage data. Only if damage is set.
    waypoints.csv         A sensor path. Use the same file for the baseline scan and
                          the damaged scan.
    path_report.json      Only with --path coverage or lawnmower. Length, coverage,
                          closeness to walls, and the start check.
    compartment.json      All settings of this run, and the command to repeat it.
    Formats: ply (default), obj, stl, usda.
    NOTE: the "Next:" command that the script prints does not have --write-labels.
    Add it to the scan command if you want the labels.

ANOTHER DAMAGE VERSION OF A BASELINE
    --baseline FOLDER   FOLDER is the output folder of an earlier run (it has compartment.json).
                        The script builds the room again from compartment.json, checks that it
                        is the baseline mesh, copies the baseline files and the waypoints into
                        --output, and makes a new damaged mesh from --damage, --damage-file, or
                        --demo-damage. The room options are not allowed with --baseline.
                        compartment.json of the new folder has the key baseline_from.
    Example: python make_demo_compartment.py --baseline room_a --output room_a_damage2 \\
                 --damage dent,stbd,1.0,1.4,0.5,0.5,0.06

INTERACTIVE MODE
    Run the script with no options, or with --interactive.
    The first question is: a new room, or a baseline from an earlier run.
    The script asks for the room size, the room shape, the equipment, the damage,
    the output folder, and the file format. It does not ask for an option that you
    give on the command line. At the end, it prints the full command for the same
    run, and asks you to confirm.
    If you give --output, the script does not ask questions.
    Add --interactive to make it ask the other questions.
    Add --no-prompt to stop all questions (for batch files).

EXAMPLES
    python make_demo_compartment.py
    python make_demo_compartment.py --output room_a --demo-damage
    python make_demo_compartment.py --output room_b --length 8 --width 5 --hatch \\
        --damage hole,fwd,0.6,1.2,0.4,0.4 --damage dent,port,0,1.2,0.5,0.5,0.03
    python make_demo_compartment.py --output room_l --plan L --length 10 --width 7 \\
        --column=-2,0,0.25 --path coverage --materials ship

Requires:
    pip install numpy trimesh
    pip install shapely mapbox-earcut   (only for room shapes, extras, and --path coverage)
    pip install scipy                   (only for --path coverage and lawnmower)
    pip install usd-core                (only for the usda format)
"""

import argparse
import json
import math
import re
import shutil
import sys
import textwrap
from dataclasses import dataclass, asdict, field, fields, replace
from pathlib import Path

try:
    import numpy as np
    import trimesh
except ImportError:
    sys.exit("ERROR: This script needs numpy and trimesh. "
             "Run: python -m pip install numpy trimesh")

WALLS = ("fwd", "aft", "port", "stbd")
SURFACES = WALLS + ("deck",)
OLD_KINDS = ("hole", "dent", "raised")
# Kinds on a wall: u is the position along the wall, v is the height above the deck.
WALL_KINDS = ("hole", "dent", "raised", "bulge", "buckle", "pitting", "crack", "torn", "bent_rib")
# Kinds on the deck: the surface is "deck", u is x, v is y, and depth is the height above the deck.
DECK_KINDS = ("debris", "puddle", "equipment_missing", "equipment_moved")
KINDS = WALL_KINDS + DECK_KINDS
# Kinds that have a depth value (the old kinds keep the old rule: all but "hole").
DEPTH_KINDS = ("dent", "raised", "bulge", "buckle", "pitting", "bent_rib", "debris", "puddle")
DEFAULT_DEPTH = {"dent": 0.05, "raised": 0.05, "bulge": 0.05, "buckle": 0.03, "pitting": 0.01,
                 "bent_rib": 0.08, "debris": 0.15, "puddle": 0.003}
# Options of a kind. They follow the six numbers in --damage as key=value.
# Every kind also accepts material=NAME.
KIND_OPTIONS = {
    "buckle": {"waves": 3, "waves_v": 1},
    "pitting": {"count": 0, "radius": 0.02, "seed": 1},
    "crack": {"gap": 0.02, "seed": 1},
    "torn": {"petals": 4, "bend": 60.0, "length": 0.0, "toward": "room"},
    "debris": {"shape": "mixed", "yaw": 0.0, "seed": 1, "count": 7},
    "equipment_moved": {"dx": 0.6, "dy": 0.0, "yaw": 0.0},
}
OPTION_CHOICES = {"toward": ("room", "wall"), "shape": ("mixed", "box", "pipe", "pile")}
# What Stage 6 is expected to find. (expected type, accepted types). The expected
# types are a best guess from the Stage 6 rules. They are not measured.
EXPECTED_STAGE6 = {
    "hole": ("hole", ("hole",)),
    "dent": ("removed", ("removed", "changed")),
    "raised": ("added", ("added", "changed")),
    "bulge": ("added", ("added", "changed")),
    "buckle": (None, ("added", "removed", "changed")),
    "pitting": (None, ("added", "removed", "changed")),
    "crack": ("hole", ("hole", "unmatched")),
    "torn": ("hole", ("hole", "added", "unmatched")),
    "bent_rib": (None, ("added", "removed", "changed", "unmatched")),
    "debris": ("unmatched", ("unmatched", "added")),
    "puddle": (None, ()),
    "equipment_missing": ("unmatched", ("unmatched", "removed", "hole")),
    "equipment_moved": ("unmatched", ("unmatched", "added")),
}
# The material that a damage kind gets when the preset is not "none".
KIND_MATERIAL = {"pitting": "rusted_steel", "torn": "bare_steel", "debris": "rusted_steel",
                 "puddle": "wet_surface"}
LOCKER_FOOTPRINT = (0.6, 0.7)
FORMATS = ("ply", "obj", "stl", "usda")
# Short notes for the numbered menus in the interactive mode.
WALL_LABELS = {"fwd": "at +x", "aft": "at -x", "port": "at -y", "stbd": "at +y"}
KIND_LABELS = {
    "hole": "rectangular hole through the wall", "dent": "smooth dent into the wall",
    "raised": "box that stands out from the wall", "bulge": "smooth bump out from the wall",
    "buckle": "waves in the wall", "pitting": "many small pits",
    "crack": "narrow slot through the wall", "torn": "torn opening with bent petals",
    "bent_rib": "bent rib (port wall)", "debris": "objects on the deck (deck)",
    "puddle": "thin flat layer of water (deck)", "equipment_missing": "no locker (deck)",
    "equipment_moved": "locker in another place (deck)",
}
PLAN_LABELS = {"rect": "rectangle", "L": "L shape", "T": "T shape", "U": "U shape",
               "ellipse": "ellipse"}

# What the interactive mode tells the user about each damage type.
KIND_HELP = {
    "hole": ["A rectangular hole cut through the wall. LiDAR beams go through it."],
    "dent": ["A smooth dent pushed into the wall. The edge is flush with the wall.",
             "The middle is the deepest point."],
    "raised": ["A flat box that stands out from the wall into the room."],
    "bulge": ["A smooth bump that pushes out from the wall into the room.",
              "The edge is flush with the wall. The middle is the highest point."],
    "buckle": ["The wall plate is wavy, in and out. The waves are zero at the edge of the area."],
    "pitting": ["Many small round pits in the wall (corrosion), at random places in the area."],
    "crack": ["A thin jagged slot through the wall. The slot goes up the wall and wanders",
              "sideways. A beam goes through only if the slot is wide enough."],
    "torn": ["The wall is torn open. The opening is a rectangle. Bent flaps of metal (petals)",
             "stay at the edges of the opening, like a can that is opened."],
    "bent_rib": ["One of the stiffener ribs on the port wall is bent into the room."],
    "debris": ["Loose objects on the deck. The default is a mixed scatter: blocks, flat sheets,",
               "pipe pieces, cans, and small chunks. They have different sizes, heights, and turns."],
    "puddle": ["A thin flat layer of water on the deck. It is almost flat, so a scan difference",
               "may not find it. Only the material shows."],
    "equipment_missing": ["The equipment locker is not in the damaged room."],
    "equipment_moved": ["The equipment locker is in another place in the damaged room."],
}
# Width and height prompts for each damage type.
SIZE_PROMPT = {
    "hole": ("Width of the hole along the wall", "Height of the hole up the wall"),
    "dent": ("Width of the dent", "Height of the dent"),
    "raised": ("Width of the box", "Height of the box"),
    "bulge": ("Width of the bump", "Height of the bump"),
    "buckle": ("Width of the wavy area", "Height of the wavy area"),
    "pitting": ("Width of the pitted area", "Height of the pitted area"),
    "crack": ("Sideways range of the crack (how far it wanders left and right)",
              "Length of the crack up the wall"),
    "torn": ("Width of the opening", "Height of the opening"),
    "bent_rib": (None, "Length of the bent part up the rib"),
    "debris": ("Size of the area in x", "Size of the area in y"),
    "puddle": ("Size of the puddle in x", "Size of the puddle in y"),
}
KIND_SIZE = {"bulge": (0.5, 0.5), "buckle": (0.8, 0.8), "pitting": (0.6, 0.6),
             "crack": (0.3, 1.0), "torn": (0.6, 0.6), "bent_rib": (0.1, 1.0),
             "debris": (1.0, 1.0), "puddle": (0.8, 0.6)}
# Depth prompts: (text, smallest, largest)
DEPTH_PROMPT = {
    "dent": ("How far the middle is pushed into the wall, in meters. A dent deeper than "
             "the wall (0.02 m) goes through the outer face", 0.005, 0.5),
    "raised": ("How far the box stands out from the wall, in meters", 0.005, 0.5),
    "bulge": ("Height of the bump at the middle, in meters", 0.005, 0.5),
    "buckle": ("Height of the highest wave, in meters (the waves go in and out by this much)",
               0.005, 0.5),
    "pitting": ("Depth of the deepest pit, in meters", 0.005, 0.5),
    "bent_rib": ("How far the rib is bent into the room at most, in meters", 0.005, 0.5),
    "debris": ("Height of the tallest object above the deck, in meters (for a pipe: its "
               "diameter)", 0.005, 1.5),
    "puddle": ("Thickness of the water layer, in meters (0.001 to 0.02)", 0.001, 0.02),
}
# The options of each damage type, in the order that the script asks them.
OPTION_HELP = {
    "buckle": {
        "waves": dict(short="Waves along the wall", cast=int, min=1, max=20, unit="waves",
                      text="How many wave crests there are across the width of the area."),
        "waves_v": dict(short="Waves up the wall", cast=int, min=1, max=20, unit="waves",
                        text="How many wave crests there are up the height of the area."),
    },
    "pitting": {
        "count": dict(short="Number of pits", cast=int, min=0, max=400, unit="pits",
                      text="How many pits there are. 0 means the script chooses the number from the "
                           "size of the area (200 for each square meter, at least 5, at most 400)."),
        "radius": dict(short="Pit radius", cast=float, min=0.005, max=0.1, unit="m",
                       text="The radius of one pit."),
        "seed": dict(short="Random seed", cast=int, min=0,
                     text="Starts the random choice of the places and the depths of the pits. The same "
                          "seed gives the same pits. Another seed gives other places."),
    },
    "crack": {
        "gap": dict(short="Slot width", cast=float, min=0.005, max=0.2, unit="m",
                    text="The width of the slot. Stage 5 and Stage 6 may not find a slot that is "
                         "narrower than 0.05 m."),
        "seed": dict(short="Random seed", cast=int, min=0,
                     text="Starts the random path of the crack. The same seed gives the same crack. "
                          "Another seed gives another path."),
    },
    "torn": {
        "petals": dict(short="Number of flaps", cast=int, min=2, max=4, unit="flaps",
                       text="The number of bent flaps (petals). They are on the top, the left, the "
                            "right, and the bottom edge of the opening, in this order. 4 gives a flap "
                            "on each edge."),
        "bend": dict(short="Bend angle", cast=float, min=0.0, max=90.0, unit="degrees",
                     text="How far each flap is bent out of the wall. 0 = flat in the plane of the "
                          "wall. 90 = at a right angle to the wall."),
        "length": dict(short="Flap length", cast=float, min=0.0, max=2.0, unit="m",
                       text="The length of each flap. 0 means that the script chooses 0.45 times the "
                            "smaller size of the opening."),
        "toward": dict(short="Direction", choices=("room", "wall"),
                       text="The direction of the bend.",
                       labels={"room": "the flaps point into the room",
                               "wall": "the flaps point away from the room, behind the wall"}),
    },
    "debris": {
        "shape": dict(short="Shape", choices=("mixed", "box", "pipe", "pile"),
                      text="The shape of the objects.",
                      labels={"mixed": "a scatter of different pieces (blocks, sheets, pipe pieces, "
                                       "cans, chunks)",
                              "box": "one box (the size of the area)",
                              "pipe": "one pipe that lies on the deck (the height is its diameter)",
                              "pile": "a pile of several boxes in the area"}),
        "yaw": dict(short="Turn", cast=float, min=-180.0, max=180.0, unit="degrees",
                    only_if=("shape", ("box", "pipe")),
                    text="The turn of the object about its center. A positive value turns it "
                         "counter-clockwise, seen from above."),
        "seed": dict(short="Random seed", cast=int, min=0, only_if=("shape", ("mixed", "pile")),
                     text="Starts the random choice of the pieces and their places. The same seed "
                          "gives the same pieces in the same places."),
        "count": dict(short="Number of pieces", cast=int, min=1, max=30, unit="pieces",
                      only_if=("shape", ("mixed", "pile")),
                      text="How many pieces there are in the scatter or in the pile."),
    },
    "equipment_moved": {
        "dx": dict(short="Move in x", cast=float, min=-5.0, max=5.0, unit="m",
                   text="How far the locker moves along x. A positive value moves it toward +x (the "
                        "fwd wall). A negative value moves it toward -x."),
        "dy": dict(short="Move in y", cast=float, min=-5.0, max=5.0, unit="m",
                   text="How far the locker moves along y. A positive value moves it toward +y (the "
                        "stbd wall). A negative value moves it toward -y."),
        "yaw": dict(short="Turn", cast=float, min=-180.0, max=180.0, unit="degrees",
                    text="The turn of the locker about its center. A positive value turns it "
                         "counter-clockwise, seen from above."),
    },
}

MIN_LENGTH, MIN_WIDTH, MIN_HEIGHT = 3.5, 3.0, 2.0
MAX_SIZE = 40.0
SMALL_DAMAGE_M = 0.10


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

@dataclass
class Room:
    length: float = 6.0
    width: float = 4.0
    height: float = 2.5
    thickness: float = 0.02
    ribs: int = 4
    pipe: bool = True
    locker: bool = True
    hatch: bool = False
    hatch_width: float = 0.8
    hatch_height: float = 1.6
    # Plan and extras. The default values give the box room of the first version.
    plan: str = "rect"           # rect, L, T, U, ellipse (the length and width are the box around it)
    polygon: tuple = ()          # ((x, y), ...) a custom plan in meters, instead of plan
    notch: tuple = ()            # (a, b) size of the cut-out of L, T and U
    flare: float = 0.0           # degrees. All walls lean outward at the top by this angle.
    columns: tuple = ()          # ((x, y, radius), ...) round columns, deck to overhead
    steps: tuple = ()            # ((x0, y0, x1, y1, height), ...) raised deck sections
    bulkheads: tuple = ()        # ((x0, y0, x1, y1), ...) inner walls
    doors: tuple = ()            # ((wall, u, width, height, sill), ...) openings in walls or bulkheads


ROOM_EXTRAS = dict(plan="rect", polygon=(), notch=(), flare=0.0, columns=(), steps=(),
                   bulkheads=(), doors=())


def room_dict(room):
    """The room for compartment.json. The new keys are in it only when they are used."""
    data = asdict(room)
    for key, default in ROOM_EXTRAS.items():
        if data[key] == default or (isinstance(default, tuple) and not data[key]):
            data.pop(key)
    return data


@dataclass
class Damage:
    kind: str
    wall: str
    u: float
    v: float
    width: float
    height: float
    depth: float = 0.0
    options: dict = field(default_factory=dict)
    material: str = ""

    def option(self, key):
        return self.options.get(key, KIND_OPTIONS.get(self.kind, {}).get(key))

    def rect(self):
        """(u0, u1, v0, v1) of the damage."""
        return (self.u - self.width / 2, self.u + self.width / 2,
                self.v - self.height / 2, self.v + self.height / 2)


DEMO_DAMAGE = [
    Damage("hole", "fwd", 0.6, 1.2, 0.4, 0.4),
    Damage("raised", "stbd", 1.0, 1.4, 0.3, 0.3, 0.06),
]

HATCH_BOTTOM = 0.1


def _number_text(value):
    return f"{value:g}" if isinstance(value, (int, float)) else str(value)


def damage_text(item):
    text = f"{item.kind},{item.wall},{item.u:g},{item.v:g},{item.width:g},{item.height:g}"
    if item.kind in OLD_KINDS:
        if item.kind != "hole":
            text += f",{item.depth:g}"
    elif item.kind in DEPTH_KINDS:
        text += f",{item.depth:g}"
    for key in sorted(item.options):
        text += f",{key}={_number_text(item.options[key])}"
    if item.material:
        text += f",material={item.material}"
    return text


def _option_value(kind, key, text):
    """The value of one key=value option, as a number or a word."""
    if key in OPTION_CHOICES:
        if text not in OPTION_CHOICES[key]:
            raise ValueError(f"the option {key} must be one of {', '.join(OPTION_CHOICES[key])}")
        return text
    try:
        number = float(text)
    except ValueError:
        raise ValueError(f"the option {key} must be a number")
    return int(number) if number == int(number) and key in ("waves", "waves_v", "count",
                                                              "petals", "seed") else number


def parse_damage_text(text):
    """type,surface,u,v,width,height[,depth][,key=value ...]"""
    parts = [p.strip() for p in text.split(",")]
    plain = [p for p in parts if "=" not in p]
    keyed = [p for p in parts if "=" in p]
    if not 6 <= len(plain) <= 7:
        raise ValueError(f"'{text}': use type,wall,u,v,width,height[,depth][,key=value]. "
                         "For a deck kind, use deck as the wall.")
    kind, wall = plain[0].lower(), plain[1].lower()
    if kind not in KINDS:
        raise ValueError(f"'{text}': the type must be one of {', '.join(KINDS)}")
    if wall not in SURFACES and not (wall[:1] == "w" and wall[1:].isdigit()):
        raise ValueError(f"'{text}': the wall must be one of {', '.join(SURFACES)}, "
                         "or w0, w1, ... for a room with a plan")
    try:
        numbers = [float(p) for p in plain[2:]]
    except ValueError:
        raise ValueError(f"'{text}': u, v, width, height, and depth must be numbers")
    if len(numbers) == 5:
        depth = numbers[4]
    else:
        depth = DEFAULT_DEPTH.get(kind, 0.0)
    options, material = {}, ""
    for pair in keyed:
        key, value = [t.strip() for t in pair.split("=", 1)]
        key = key.lower()
        if key == "material":
            material = value.lower()
            continue
        if key not in KIND_OPTIONS.get(kind, {}):
            allowed = ", ".join(list(KIND_OPTIONS.get(kind, {})) + ["material"])
            raise ValueError(f"'{text}': the option {key} is not valid for {kind}. "
                             f"Valid options: {allowed}")
        try:
            options[key] = _option_value(kind, key, value.lower() if key in OPTION_CHOICES else value)
        except ValueError as error:
            raise ValueError(f"'{text}': {error}")
    return Damage(kind, wall, numbers[0], numbers[1], numbers[2], numbers[3], depth,
                  options, material)


def load_damage_file(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Cannot read damage file {path}: {error}")
    if isinstance(data, dict):
        data = data.get("damage", [])
    items = []
    for entry in data:
        try:
            kind = str(entry["kind"]).lower()
            depth = entry.get("depth", entry.get("depth_m", 0.0)) or 0.0
            options = {k: v for k, v in (entry.get("options") or {}).items()
                       if k in KIND_OPTIONS.get(kind, {})}
            items.append(Damage(kind, str(entry["wall"]).lower(),
                                float(entry["u"]), float(entry["v"]),
                                float(entry["width"]), float(entry["height"]),
                                float(depth), options, str(entry.get("material") or "").lower()))
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Bad item in damage file: {entry} ({error})")
    return items


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

def wall_frame(room, wall):
    """Axes and positions of one wall.
    n_axis: axis across the wall. u_axis: axis along the wall.
    n_in: coordinate of the inner face. out: +1 or -1, direction away from the room.
    u_half: half length of the inner face. u_slab: half length of the slab."""
    L, W, T = room.length, room.width, room.thickness
    table = {
        "fwd":  dict(n_axis=0, u_axis=1, n_in=L / 2, out=+1, u_half=W / 2, u_slab=W / 2 + T),
        "aft":  dict(n_axis=0, u_axis=1, n_in=-L / 2, out=-1, u_half=W / 2, u_slab=W / 2 + T),
        "stbd": dict(n_axis=1, u_axis=0, n_in=W / 2, out=+1, u_half=L / 2, u_slab=L / 2),
        "port": dict(n_axis=1, u_axis=0, n_in=-W / 2, out=-1, u_half=L / 2, u_slab=L / 2),
    }
    return table[wall]


def box_minmax(lo, hi):
    lo, hi = np.asarray(lo, dtype=float), np.asarray(hi, dtype=float)
    mesh = trimesh.creation.box(extents=hi - lo)
    mesh.apply_translation((lo + hi) / 2)
    return mesh


def hatch_rect(room):
    return (-room.hatch_width / 2, room.hatch_width / 2,
            HATCH_BOTTOM, HATCH_BOTTOM + room.hatch_height)


def build_wall(room, wall, openings):
    """A wall as boxes. Rectangular openings (u0, u1, v0, v1) are cut out."""
    f = wall_frame(room, wall)
    T, H = room.thickness, room.height
    n0, n1 = sorted((f["n_in"], f["n_in"] + f["out"] * T))
    us = sorted({-f["u_slab"], f["u_slab"]} | {o[0] for o in openings} | {o[1] for o in openings})
    vs = sorted({0.0, H} | {o[2] for o in openings} | {o[3] for o in openings})

    def slab(u0, u1, v0, v1):
        lo, hi = [0.0] * 3, [0.0] * 3
        lo[f["n_axis"]], hi[f["n_axis"]] = n0, n1
        lo[f["u_axis"]], hi[f["u_axis"]] = u0, u1
        lo[2], hi[2] = v0, v1
        return box_minmax(lo, hi)

    boxes = []
    for j in range(len(vs) - 1):
        v0, v1 = vs[j], vs[j + 1]
        if v1 - v0 < 1e-9:
            continue
        run_start, run_end = None, None
        for i in range(len(us) - 1):
            u0, u1 = us[i], us[i + 1]
            if u1 - u0 < 1e-9:
                continue
            uc, vc = (u0 + u1) / 2, (v0 + v1) / 2
            free = not any(o[0] <= uc <= o[1] and o[2] <= vc <= o[3] for o in openings)
            if free:
                if run_start is None:
                    run_start = u0
                run_end = u1
            elif run_start is not None:
                boxes.append(slab(run_start, run_end, v0, v1))
                run_start = None
        if run_start is not None:
            boxes.append(slab(run_start, run_end, v0, v1))
    return boxes


def dent_patch(room, item):
    """A smooth dent. A grid surface that fills the cut in the wall.
    The depth is zero at the edge and largest at the center."""
    f = wall_frame(room, item.wall)
    u0, u1, v0, v1 = item.rect()
    nu = max(9, min(121, int(math.ceil(item.width / 0.04)) + 1))
    nv = max(9, min(121, int(math.ceil(item.height / 0.04)) + 1))
    nu += 1 - nu % 2          # an odd count puts a grid point at the center
    nv += 1 - nv % 2
    us = np.linspace(u0, u1, nu)
    vs = np.linspace(v0, v1, nv)
    wu = np.sin(np.pi * np.linspace(0, 1, nu)) ** 2
    wv = np.sin(np.pi * np.linspace(0, 1, nv)) ** 2
    vertices = np.zeros((nu * nv, 3))
    for i in range(nu):
        for j in range(nv):
            p = [0.0] * 3
            p[f["n_axis"]] = f["n_in"] + f["out"] * item.depth * wu[i] * wv[j]
            p[f["u_axis"]] = us[i]
            p[2] = vs[j]
            vertices[i * nv + j] = p
    faces = []
    for i in range(nu - 1):
        for j in range(nv - 1):
            a, b = i * nv + j, i * nv + j + 1
            c, d = (i + 1) * nv + j, (i + 1) * nv + j + 1
            faces += [(a, b, d), (a, d, c)]
    return trimesh.Trimesh(vertices=vertices, faces=np.asarray(faces), process=False)


def raised_box(room, item):
    f = wall_frame(room, item.wall)
    u0, u1, v0, v1 = item.rect()
    n0, n1 = sorted((f["n_in"] - f["out"] * item.depth, f["n_in"]))
    lo, hi = [0.0] * 3, [0.0] * 3
    lo[f["n_axis"]], hi[f["n_axis"]] = n0, n1
    lo[f["u_axis"]], hi[f["u_axis"]] = u0, u1
    lo[2], hi[2] = v0, v1
    return box_minmax(lo, hi)


def _odd_count(length, cell, minimum=9, maximum=161):
    n = max(minimum, min(maximum, int(math.ceil(length / cell)) + 1))
    return n + 1 - n % 2


def grid_patch(room, item, offset_fn, cell=0.04, maximum=161):
    """A grid surface that fills the cut in the wall. offset_fn(a, b) gives the
    offset of the surface in meters for the numbers a and b (0 to 1 along u and v).
    A positive offset goes into the wall. A negative offset goes into the room."""
    f = wall_frame(room, item.wall)
    u0, u1, v0, v1 = item.rect()
    nu = _odd_count(item.width, cell, maximum=maximum)
    nv = _odd_count(item.height, cell, maximum=maximum)
    a = np.linspace(0.0, 1.0, nu)
    b = np.linspace(0.0, 1.0, nv)
    aa, bb = np.meshgrid(a, b, indexing="ij")
    offset = offset_fn(aa, bb)
    vertices = np.zeros((nu, nv, 3))
    vertices[..., f["n_axis"]] = f["n_in"] + f["out"] * offset
    vertices[..., f["u_axis"]] = u0 + aa * (u1 - u0)
    vertices[..., 2] = v0 + bb * (v1 - v0)
    index = np.arange(nu * nv).reshape(nu, nv)
    a_, b_, c_, d_ = index[:-1, :-1], index[:-1, 1:], index[1:, :-1], index[1:, 1:]
    faces = np.concatenate([np.stack([a_, b_, d_], -1).reshape(-1, 3),
                            np.stack([a_, d_, c_], -1).reshape(-1, 3)])
    return trimesh.Trimesh(vertices=vertices.reshape(-1, 3), faces=faces, process=False)


def bulge_patch(room, item):
    """A smooth bulge. It is a dent that goes into the room."""
    return grid_patch(room, item,
                      lambda a, b: -item.depth * np.sin(np.pi * a) ** 2 * np.sin(np.pi * b) ** 2)


def buckle_patch(room, item):
    """Buckled plate: a wave pattern. The depth is the largest offset. The waves are zero
    at the edge."""
    waves_u = max(1, int(round(item.option("waves"))))
    waves_v = max(1, int(round(item.option("waves_v"))))
    cell = min(0.04, min(item.width / waves_u, item.height / waves_v) / 6)
    return grid_patch(room, item,
                      lambda a, b: item.depth * np.sin(np.pi * waves_u * a) * np.sin(np.pi * waves_v * b),
                      cell=max(cell, 0.005))


def pitting_patch(room, item):
    """Many small round pits (corrosion). The depth is the depth of the deepest pit."""
    radius = float(item.option("radius"))
    sigma = radius / 2.0
    count = int(item.option("count")) or int(np.clip(item.width * item.height * 200, 5, 400))
    rng = np.random.default_rng(int(item.option("seed")))
    margin = 3 * sigma
    centers_u = rng.uniform(margin, max(margin, item.width - margin), count)
    centers_v = rng.uniform(margin, max(margin, item.height - margin), count)
    depths = item.depth * rng.uniform(0.4, 1.0, count)
    width, height = item.width, item.height

    def offset(a, b):
        total = np.zeros_like(a)
        for cu, cv, depth in zip(centers_u, centers_v, depths):
            d2 = (a * width - cu) ** 2 + (b * height - cv) ** 2
            total = np.maximum(total, depth * np.exp(-d2 / (2 * sigma ** 2)))
        edge = np.minimum(np.minimum(a, 1 - a) * width, np.minimum(b, 1 - b) * height)
        ramp = np.clip(edge / (2 * sigma), 0.0, 1.0)
        return total * ramp * ramp * (3 - 2 * ramp)

    return grid_patch(room, item, offset, cell=max(radius / 3, max(width, height) / 200),
                      maximum=201)


def crack_openings(item):
    """A crack is a thin jagged slot through the wall: a list of small rectangles
    (u0, u1, v0, v1). The width of the item is the sideways range of the crack. The
    height of the item is its length. The option gap is the width of the slot."""
    gap = float(item.option("gap"))
    rng = np.random.default_rng(int(item.option("seed")))
    steps = max(3, int(math.ceil(item.height / 0.06)))
    v_edges = np.linspace(item.v - item.height / 2, item.v + item.height / 2, steps + 1)
    limit = max(0.0, item.width / 2 - gap / 2)
    centers = np.empty(steps)
    position = 0.0
    for k in range(steps):
        position = float(np.clip(position + rng.uniform(-1, 1) * max(limit, 1e-9) * 0.7, -limit, limit))
        centers[k] = item.u + position
    rects = []
    for k in range(steps):
        reach = centers[k:k + 2]
        rects.append((float(reach.min() - gap / 2), float(reach.max() + gap / 2),
                      float(v_edges[k]), float(v_edges[k + 1])))
    return rects


def torn_petals(room, item):
    """The petals of a torn plate: triangles that are bent away from the opening. Each
    petal has its base on one edge of the opening."""
    f = wall_frame(room, item.wall)
    u0, u1, v0, v1 = item.rect()
    count = int(np.clip(round(item.option("petals")), 2, 4))
    bend = math.radians(float(item.option("bend")))
    sign = -1.0 if item.option("toward") == "room" else 1.0     # negative offset is into the room
    edges = [((u0, v1), (u1, v1), (0.0, -1.0), item.width),     # top, goes down
             ((u0, v0), (u0, v1), (1.0, 0.0), item.height),     # left, goes right
             ((u1, v0), (u1, v1), (-1.0, 0.0), item.height),    # right, goes left
             ((u0, v0), (u1, v0), (0.0, 1.0), item.width)][:count]
    length = float(item.option("length")) or 0.45 * min(item.width, item.height)
    vertices, faces = [], []

    def point(u, v, offset):
        p = [0.0] * 3
        p[f["n_axis"]], p[f["u_axis"]], p[2] = f["n_in"] + f["out"] * offset, u, v
        return p

    for (a, b), (c, d), (du, dv), _unused in edges:
        extent = item.width if du else item.height              # the size along the petal
        run = min(length * math.cos(bend), 0.45 * extent)
        lift = sign * length * math.sin(bend)
        mid = ((a + c) / 2, (b + d) / 2)
        tip = (mid[0] + du * run, mid[1] + dv * run)
        base = len(vertices)
        vertices += [point(a, b, 0.0), point(c, d, 0.0), point(tip[0], tip[1], lift)]
        faces.append((base, base + 1, base + 2))
    return trimesh.Trimesh(vertices=np.array(vertices), faces=np.array(faces), process=False)


def swept_box(x_lo, x_hi, y_lo, y_hi, levels):
    """A bar along z. levels: list of (z, shift_y). The cross section is a box. The
    box moves by shift_y in y at each level."""
    vertices, faces = [], []
    for z, shift in levels:
        for x, y in ((x_lo, y_lo), (x_hi, y_lo), (x_hi, y_hi), (x_lo, y_hi)):
            vertices.append((x, y + shift, z))
    count = len(levels)
    for k in range(count - 1):
        for i in range(4):
            j = (i + 1) % 4
            a, b = 4 * k + i, 4 * k + j
            c, d = 4 * (k + 1) + i, 4 * (k + 1) + j
            faces += [(a, b, d), (a, d, c)]
    faces += [(0, 2, 1), (0, 3, 2)]
    top = 4 * (count - 1)
    faces += [(top, top + 1, top + 2), (top, top + 2, top + 3)]
    return trimesh.Trimesh(vertices=np.array(vertices, dtype=float), faces=np.array(faces),
                           process=False)


def nearest_rib_index(room, u):
    positions = rib_positions(room)
    if not positions:
        return None
    return int(np.argmin([abs(x - u) for x in positions]))


def bent_rib(room, index, item):
    """A stiffener rib that is bent into the room. The bend is smooth between the
    heights v - height/2 and v + height/2. The depth is the largest shift."""
    x = rib_positions(room)[index]
    _u0, _u1, v0, v1 = item.rect()
    heights = sorted(set(np.linspace(0, room.height, 9)) | set(np.linspace(max(v0, 0), min(v1, room.height), 13)))
    levels = []
    for z in heights:
        if v0 <= z <= v1 and v1 > v0:
            shift = item.depth * math.sin(math.pi * (z - v0) / (v1 - v0)) ** 2
        else:
            shift = 0.0
        levels.append((float(z), shift))
    return swept_box(x - 0.025, x + 0.025, -room.width / 2, -room.width / 2 + 0.08, levels)


def _yaw_about(mesh, center_xy, yaw_deg):
    if yaw_deg:
        mesh.apply_transform(trimesh.transformations.rotation_matrix(
            math.radians(yaw_deg), (0, 0, 1), (center_xy[0], center_xy[1], 0.0)))
    return mesh


def _piece_box(sx, sy, sz):
    return box_minmax((-sx / 2, -sy / 2, 0.0), (sx / 2, sy / 2, sz))


def _lift_to_deck(mesh):
    mesh.apply_translation((0.0, 0.0, -float(mesh.bounds[0][2])))
    return mesh


def _mixed_piece(rng, kind, scale, height):
    """One piece of loose debris, centered on the origin, with its lowest point on the deck.
    scale: the smaller side of the area. height: the largest height."""
    if kind == "box":                                         # a block or a crate
        piece = _piece_box(rng.uniform(0.12, 0.28) * scale, rng.uniform(0.10, 0.22) * scale,
                           rng.uniform(0.3, 1.0) * height)
    elif kind == "plate":                                     # a flat sheet on the deck
        piece = _piece_box(rng.uniform(0.25, 0.45) * scale, rng.uniform(0.15, 0.30) * scale,
                           float(np.clip(rng.uniform(0.015, 0.04), 0.005, height)))
    elif kind == "leaning":                                   # a sheet with one edge on the deck
        length = rng.uniform(0.30, 0.50) * scale
        thickness = float(np.clip(0.02, 0.005, height / 2))
        piece = _piece_box(length, rng.uniform(0.20, 0.30) * scale, thickness)
        limit = math.asin(float(np.clip((height - thickness) / length, 0.05, 1.0)))
        angle = min(math.radians(rng.uniform(15.0, 40.0)), limit)
        piece.apply_transform(trimesh.transformations.rotation_matrix(angle, (0, 1, 0)))
        piece = _lift_to_deck(piece)
    elif kind == "pipe":                                      # a piece of pipe that lies on the deck
        radius = float(np.clip(rng.uniform(0.15, 0.40) * height, 0.01, min(0.06, height / 2)))
        piece = trimesh.creation.cylinder(radius=radius, height=rng.uniform(0.20, 0.45) * scale,
                                          sections=20)
        piece.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, (0, 1, 0)))
        piece = _lift_to_deck(piece)
    elif kind == "can":                                       # a can or a bucket that stands up
        radius = float(np.clip(rng.uniform(0.04, 0.09) * scale, 0.015, 0.10))
        piece = trimesh.creation.cylinder(radius=radius, height=rng.uniform(0.4, 0.9) * height,
                                          sections=20)
        piece = _lift_to_deck(piece)
    else:                                                     # a small chunk, tilted a little
        piece = _piece_box(rng.uniform(0.04, 0.10) * scale, rng.uniform(0.04, 0.10) * scale,
                           rng.uniform(0.2, 0.6) * height)
        for axis in ((1, 0, 0), (0, 1, 0)):
            piece.apply_transform(trimesh.transformations.rotation_matrix(
                math.radians(rng.uniform(-15.0, 15.0)), axis))
        piece = _lift_to_deck(piece)
    return piece


MIXED_KINDS = ("box", "plate", "leaning", "pipe", "can", "chunk")
MIXED_WEIGHTS = (3.0, 2.0, 1.0, 2.0, 1.5, 3.0)


def mixed_debris(item):
    """A scatter of different pieces on the deck: blocks, flat sheets, a leaning sheet, pipe
    pieces, cans, and small chunks. The sizes, the heights, and the turns are different. All the
    pieces are inside the area of the item. The first piece is a block with the full height, so
    the depth is the height of the tallest piece. The seed gives the same scatter every time."""
    rng = np.random.default_rng(int(item.option("seed")))
    count = max(1, int(item.option("count")))
    scale = min(item.width, item.height)
    probability = np.array(MIXED_WEIGHTS) / sum(MIXED_WEIGHTS)
    placed, meshes = [], []
    for number in range(count):
        kind = "box" if number == 0 else str(rng.choice(MIXED_KINDS, p=probability))
        piece = _mixed_piece(rng, kind, scale, item.depth)
        if number == 0:                                       # the tallest piece
            piece = _piece_box(rng.uniform(0.12, 0.25) * scale, rng.uniform(0.10, 0.20) * scale,
                               item.depth)
        piece.apply_transform(trimesh.transformations.rotation_matrix(
            float(rng.uniform(0.0, 2 * np.pi)), (0, 0, 1)))
        radius = float(np.hypot(piece.vertices[:, 0], piece.vertices[:, 1]).max())
        if radius > 0.48 * scale:                             # a piece must fit in the area
            factor = 0.48 * scale / radius
            piece.apply_scale([factor, factor, 1.0])
            radius = 0.48 * scale
        half_u, half_v = item.width / 2 - radius, item.height / 2 - radius
        best = None
        for _try in range(60):
            cx = item.u + rng.uniform(-half_u, half_u) if half_u > 0 else item.u
            cy = item.v + rng.uniform(-half_v, half_v) if half_v > 0 else item.v
            gap = min((math.hypot(cx - x, cy - y) - 0.7 * (radius + r) for x, y, r in placed),
                      default=1.0)
            if best is None or gap > best[0]:
                best = (gap, cx, cy)
            if gap >= 0.0:
                break
        _gap, cx, cy = best
        piece.apply_translation((cx, cy, 0.0))
        placed.append((cx, cy, radius))
        meshes.append(piece)
    return meshes


def debris_meshes(item):
    """Loose objects on the deck: a mixed scatter (default), one box, a pipe that lies on the
    deck, or a pile of boxes."""
    shape = item.option("shape")
    if shape == "mixed":
        return mixed_debris(item)
    yaw = float(item.option("yaw"))
    if shape == "pipe":
        long_x = item.width >= item.height
        length = max(item.width, item.height)
        radius = item.depth / 2
        pipe = trimesh.creation.cylinder(radius=radius, height=length, sections=24)
        if long_x:
            pipe.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, (0, 1, 0)))
        else:
            pipe.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, (1, 0, 0)))
        pipe.apply_translation((item.u, item.v, radius))
        return [_yaw_about(pipe, (item.u, item.v), yaw)]
    if shape == "pile":
        rng = np.random.default_rng(int(item.option("seed")))
        meshes = []
        for _ in range(max(1, int(item.option("count")))):
            size = np.array([rng.uniform(0.25, 0.5) * item.width, rng.uniform(0.25, 0.5) * item.height,
                             rng.uniform(0.3, 1.0) * item.depth])
            cx = item.u + rng.uniform(-0.5, 0.5) * (item.width - size[0])
            cy = item.v + rng.uniform(-0.5, 0.5) * (item.height - size[1])
            box = box_minmax((cx - size[0] / 2, cy - size[1] / 2, 0.0),
                             (cx + size[0] / 2, cy + size[1] / 2, size[2]))
            meshes.append(_yaw_about(box, (cx, cy), float(rng.uniform(0, 90))))
        return meshes
    box = box_minmax((item.u - item.width / 2, item.v - item.height / 2, 0.0),
                     (item.u + item.width / 2, item.v + item.height / 2, item.depth))
    return [_yaw_about(box, (item.u, item.v), yaw)]


def puddle_mesh(item):
    """Water on the deck: a thin flat ellipse."""
    disc = trimesh.creation.cylinder(radius=1.0, height=item.depth, sections=48)
    disc.apply_transform(np.diag([item.width / 2, item.height / 2, 1.0, 1.0]))
    disc.apply_translation((item.u, item.v, item.depth / 2))
    return disc


def locker_center_xy(room):
    info = locker_info(room)
    return info[1] if info else None


def moved_locker(room, item):
    mesh, (cx, cy) = locker_info(room)
    _yaw_about(mesh, (cx, cy), float(item.option("yaw")))
    mesh.apply_translation((float(item.option("dx")), float(item.option("dy")), 0.0))
    return mesh


def rib_positions(room):
    n = room.ribs
    return [-room.length / 2 + (i + 1) * room.length / (n + 1) for i in range(n)]


def locker_box(room):
    size_z = min(1.8, room.height - 0.3)
    center = (-room.length / 2 + 0.6, room.width / 2 - 0.5, size_z / 2)
    return box_minmax(np.array(center) - (0.3, 0.35, size_z / 2),
                      np.array(center) + (0.3, 0.35, size_z / 2))


# ---------------------------------------------------------------------------
# Plans: rooms that are not a box
# ---------------------------------------------------------------------------
# A room with a plan other than "rect", a custom polygon, or a flare is built from
# one wall for each edge of the plan. The edges go counter-clockwise. Wall names are
# w0, w1, ... For the plan "rect" the walls have the old names too (port is w0, fwd is
# w1, stbd is w2, aft is w3), and u runs the same way as in the box room.
# The old box room is not built by this code. It keeps its own code, so its files do
# not change.

PLAN_NAMES = ("rect", "L", "T", "U", "ellipse")
MAX_EDGES = 32
ELLIPSE_EDGES = 24
MIN_EDGE_M = 0.25
RECT_ALIASES = {"port": (0, 1), "fwd": (1, 1), "stbd": (2, -1), "aft": (3, -1)}
RECT_PART_NAMES = ("wall_port", "wall_fwd", "wall_stbd", "wall_aft")
DEFAULT_NOTCH = {"L": (0.4, 0.5), "T": (0.3, 0.5), "U": (0.3, 0.5)}   # fractions of length, width
BULKHEAD_PREFIX = "b"


def uses_plan_path(room):
    return room.plan != "rect" or bool(room.polygon) or room.flare != 0.0


def _signed_area(points):
    x, y = np.asarray(points, dtype=float).T
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def plan_points(room):
    """The corners of the plan, counter-clockwise, as a list of (x, y)."""
    L, W = room.length, room.width
    if room.polygon:
        points = [tuple(map(float, p)) for p in room.polygon]
    elif room.plan == "rect":
        points = [(-L / 2, -W / 2), (L / 2, -W / 2), (L / 2, W / 2), (-L / 2, W / 2)]
    elif room.plan == "ellipse":
        angles = [2 * math.pi * k / ELLIPSE_EDGES for k in range(ELLIPSE_EDGES)]
        points = [(L / 2 * math.cos(t), W / 2 * math.sin(t)) for t in angles]
    else:
        a, b = room.notch or (DEFAULT_NOTCH[room.plan][0] * L, DEFAULT_NOTCH[room.plan][1] * W)
        if room.plan == "L":
            points = [(-L / 2, -W / 2), (L / 2, -W / 2), (L / 2, W / 2 - b), (L / 2 - a, W / 2 - b),
                      (L / 2 - a, W / 2), (-L / 2, W / 2)]
        elif room.plan == "T":
            points = [(-L / 2 + a, -W / 2), (L / 2 - a, -W / 2), (L / 2 - a, -W / 2 + b),
                      (L / 2, -W / 2 + b), (L / 2, W / 2), (-L / 2, W / 2),
                      (-L / 2, -W / 2 + b), (-L / 2 + a, -W / 2 + b)]
        else:                                                     # U
            points = [(-L / 2, -W / 2), (L / 2, -W / 2), (L / 2, W / 2), (a / 2, W / 2),
                      (a / 2, W / 2 - b), (-a / 2, W / 2 - b), (-a / 2, W / 2), (-L / 2, W / 2)]
    cleaned = []
    for p in points:                                              # no repeated points
        if not cleaned or math.hypot(p[0] - cleaned[-1][0], p[1] - cleaned[-1][1]) > 1e-9:
            cleaned.append(p)
    if len(cleaned) > 1 and math.hypot(cleaned[0][0] - cleaned[-1][0], cleaned[0][1] - cleaned[-1][1]) < 1e-9:
        cleaned.pop()
    if _signed_area(cleaned) < 0:
        cleaned.reverse()
    return cleaned


def plan_geometry(room):
    """Numbers of the plan: corners P, edge length and direction, outward normal, and the
    mitre vector m of each corner (the corner moves by d * m when the walls move by d)."""
    P = np.array(plan_points(room), dtype=float)
    edge = np.roll(P, -1, axis=0) - P
    length = np.linalg.norm(edge, axis=1)
    e = edge / length[:, None]
    normal = np.stack([e[:, 1], -e[:, 0]], axis=1)                # outward for a counter-clockwise plan
    previous = np.roll(normal, 1, axis=0)
    m = (previous + normal) / (1.0 + np.sum(previous * normal, axis=1))[:, None]
    return {"P": P, "n": len(P), "length": length, "e": e, "normal": normal, "m": m,
            "t": math.tan(math.radians(room.flare))}


def plan_wall_key(room, name):
    """(edge index, flip) of a wall name. flip is -1 when u runs against the edge."""
    if name in RECT_ALIASES and room.plan == "rect" and not room.polygon:
        return RECT_ALIASES[name]
    if name.startswith("w") and name[1:].isdigit():
        return int(name[1:]), 1
    return None


def plan_wall_names(room):
    count = len(plan_points(room))
    names = [f"w{i}" for i in range(count)]
    if room.plan == "rect" and not room.polygon:
        names = list(RECT_ALIASES) + names
    return names


def is_free_plan(room):
    """True for a room with a plan of its own (L, T, U, ellipse, polygon). Its walls are w0, w1, ..."""
    return room.plan != "rect" or bool(room.polygon)


def facing_text(normal):
    """The direction that a wall faces, from its outward normal."""
    angle = math.degrees(math.atan2(normal[1], normal[0])) % 360.0
    for name, center in (("+x", 0.0), ("+y", 90.0), ("-x", 180.0), ("-y", 270.0), ("+x", 360.0)):
        if abs(angle - center) <= 10.0:
            return name
    return f"{angle:.0f} degrees"


def free_plan_walls(room):
    """For a room with its own plan: a list of (wall name, length, facing text)."""
    g = plan_geometry(room)
    return [(f"w{i}", float(g["length"][i]), facing_text(g["normal"][i])) for i in range(g["n"])]


def wall_facing(room, wanted_x, wanted_y):
    """The wall of a free plan that faces most to (wanted_x, wanted_y). The longer wall wins a tie."""
    g = plan_geometry(room)
    best = max(range(g["n"]), key=lambda i: (round(float(g["normal"][i][0] * wanted_x +
                                                        g["normal"][i][1] * wanted_y), 6),
                                              float(g["length"][i])))
    return f"w{best}"


def hatch_door(room, wall=None):
    """A hatch in a room with its own plan is a door in a wall (an opening at the sill HATCH_BOTTOM).
    The default wall is the one that faces -x, like the aft wall of the box room."""
    names = [name for name, _length, _facing in free_plan_walls(room)]
    wall = wall or wall_facing(room, -1.0, 0.0)
    if wall not in names:
        raise ValueError(f"--hatch-wall '{wall}': the walls of this room are {', '.join(names)}.")
    return (wall, 0.0, room.hatch_width, room.hatch_height, HATCH_BOTTOM)


def surface_names(room):
    """The wall names of the room, and deck."""
    if uses_plan_path(room):
        return tuple(plan_wall_names(room)) + ("deck",)
    return SURFACES


def wall_part_name(room, edge):
    if room.plan == "rect" and not room.polygon:
        return RECT_PART_NAMES[edge]
    return f"wall_w{edge}"


def edge_frame(room, g, edge):
    """The 4 x 4 matrix of an edge wall. It maps the canonical wall frame to the world.
    Canonical: the wall is "fwd" of a box 2 m long. x is across the wall (the inner face
    is at x = 1, and x grows into the wall), y is u along the wall from its middle, z is v
    the height. The matrix also leans the wall when the room has a flare."""
    j = (edge + 1) % g["n"]
    centre = np.append((g["P"][edge] + g["P"][j]) / 2, 0.0)
    e_u = np.append(g["e"][edge], 0.0)
    w = np.array([g["t"] * g["normal"][edge][0], g["t"] * g["normal"][edge][1], 1.0])
    n3 = np.cross(e_u, w)
    n3 /= np.linalg.norm(n3)
    matrix = np.eye(4)
    matrix[:3, 0], matrix[:3, 1], matrix[:3, 2] = n3, e_u, w
    matrix[:3, 3] = centre - n3                                   # canonical (1, 0, 0) is the centre
    return matrix


def canonical_room(room, g, edge):
    """The box room that the builders of damage use for one wall."""
    return Room(length=2.0, width=float(g["length"][edge]), height=room.height,
                thickness=room.thickness)


def canonical_item(item, flip):
    return Damage(item.kind, "fwd", flip * item.u, item.v, item.width, item.height, item.depth,
                  item.options, item.material)


def _hexahedron(vertices):
    """A solid from 8 corners: 4 on the inner face and 4 on the outer face, in the same order."""
    v = np.asarray(vertices, dtype=float)
    quads = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 3, 7, 4), (1, 2, 6, 5), (0, 1, 5, 4), (3, 2, 6, 7)]
    centre = v.mean(axis=0)
    faces = []
    for a, b, c, d in quads:
        for tri in ((a, b, c), (a, c, d)):
            normal = np.cross(v[tri[1]] - v[tri[0]], v[tri[2]] - v[tri[0]])
            middle = v[list(tri)].mean(axis=0)
            faces.append(tri if np.dot(normal, middle - centre) >= 0 else (tri[0], tri[2], tri[1]))
    return trimesh.Trimesh(vertices=v, faces=np.array(faces), process=False)


def wall_cells(length, height, openings):
    """Rectangles (u0, u1, v0, v1) that fill a wall except the openings. u is from the
    middle of the wall. The rectangles are joined along u as far as possible."""
    us = sorted({-length / 2, length / 2} | {min(max(o[0], -length / 2), length / 2) for o in openings}
                | {min(max(o[1], -length / 2), length / 2) for o in openings})
    vs = sorted({0.0, height} | {min(max(o[2], 0.0), height) for o in openings}
                | {min(max(o[3], 0.0), height) for o in openings})
    cells = []
    for j in range(len(vs) - 1):
        v0, v1 = vs[j], vs[j + 1]
        if v1 - v0 < 1e-9:
            continue
        run_start = run_end = None
        for i in range(len(us) - 1):
            u0, u1 = us[i], us[i + 1]
            if u1 - u0 < 1e-9:
                continue
            uc, vc = (u0 + u1) / 2, (v0 + v1) / 2
            free = not any(o[0] <= uc <= o[1] and o[2] <= vc <= o[3] for o in openings)
            if free:
                if run_start is None:
                    run_start = u0
                run_end = u1
            elif run_start is not None:
                cells.append((run_start, run_end, v0, v1))
                run_start = None
        if run_start is not None:
            cells.append((run_start, run_end, v0, v1))
    return cells


def plan_wall_mesh(room, g, edge, cells):
    """The wall of one edge. cells: rectangles (u0, u1, v0, v1) of the solid part."""
    j = (edge + 1) % g["n"]
    P, m, t, T, length = g["P"], g["m"], g["t"], room.thickness, g["length"][edge]

    def inner(s, h):
        p = (1 - s) * (P[edge] + h * t * m[edge]) + s * (P[j] + h * t * m[j])
        return (p[0], p[1], h)

    def outer(s, h):
        p = (1 - s) * (P[edge] + (h * t + T) * m[edge]) + s * (P[j] + (h * t + T) * m[j])
        return (p[0], p[1], h)

    solids = []
    for u0, u1, v0, v1 in cells:
        ring = [(0.5 + u0 / length, v0), (0.5 + u1 / length, v0),
                (0.5 + u1 / length, v1), (0.5 + u0 / length, v1)]
        solids.append(_hexahedron([inner(*q) for q in ring] + [outer(*q) for q in ring]))
    return solids


def _extrude(points, z0, z1):
    try:
        from shapely.geometry import Polygon
    except ImportError:
        sys.exit("ERROR: A plan other than rect needs shapely and mapbox-earcut. "
                 "Run: python -m pip install shapely mapbox-earcut")
    mesh = trimesh.creation.extrude_polygon(Polygon(points), z1 - z0)
    mesh.apply_translation((0, 0, z0))
    return mesh


def corner_outline(g, offset):
    return [tuple(p) for p in g["P"] + offset * g["m"]]


def rib_edge(room, g):
    if room.plan == "rect" and not room.polygon:
        return 0
    return int(np.argmax(g["length"]))


def locker_corner(room, g):
    """The corner for the locker: the first convex corner of 90 degrees. None if there is none."""
    if room.plan == "rect" and not room.polygon:
        return 3
    for i in range(g["n"]):
        d_in, d_out = g["e"][i - 1], g["e"][i]
        turn = d_in[0] * d_out[1] - d_in[1] * d_out[0]
        if turn > 0 and abs(float(np.dot(d_in, d_out))) < math.sin(math.radians(1.0)):
            return i
    return None


def locker_info(room):
    """The locker: (mesh, centre xy). None if the room has no place for it."""
    size_z = min(1.8, room.height - 0.3)
    if not uses_plan_path(room):
        mesh = locker_box(room)
        lo, hi = mesh.bounds
        return mesh, (float((lo[0] + hi[0]) / 2), float((lo[1] + hi[1]) / 2))
    g = plan_geometry(room)
    corner = locker_corner(room, g)
    if corner is None:
        return None
    a, b = -g["e"][corner - 1], g["e"][corner]
    centre = g["P"][corner] + 0.6 * a + 0.5 * b
    mesh = box_minmax((-0.3, -0.35, 0.0), (0.3, 0.35, size_z))
    yaw = math.atan2(a[1], a[0])
    mesh.apply_transform(trimesh.transformations.rotation_matrix(yaw, (0, 0, 1)))
    mesh.apply_translation((centre[0], centre[1], 0.0))
    return mesh, (float(centre[0]), float(centre[1]))


def pipe_segment(room, g):
    """The pipe of a plan room: a line along x, inside the plan. Returns (x0, x1, y) or None."""
    from shapely.geometry import LineString, Polygon
    inside = Polygon(g["P"]).buffer(-0.35)
    if inside.is_empty:
        return None
    best = None
    lo, hi = g["P"].min(axis=0), g["P"].max(axis=0)
    for y in np.linspace(lo[1] + 0.5, hi[1] - 0.5, 41):
        cut = inside.intersection(LineString([(lo[0] - 1, y), (hi[0] + 1, y)]))
        pieces = list(cut.geoms) if hasattr(cut, "geoms") else [cut]
        for piece in pieces:
            if piece.is_empty or piece.length < 1.0:
                continue
            x0, x1 = sorted((piece.coords[0][0], piece.coords[-1][0]))
            score = (x1 - x0) - 0.01 * abs(y - 0.3 * room.width)
            if best is None or score > best[0]:
                best = (score, x0, x1, float(y))
    return None if best is None else best[1:]


def bulkhead_frame(bulkhead):
    x0, y0, x1, y1 = bulkhead
    length = math.hypot(x1 - x0, y1 - y0)
    angle = math.atan2(y1 - y0, x1 - x0)
    return length, angle, ((x0 + x1) / 2, (y0 + y1) / 2)


def door_rect(door):
    _wall, u, width, height, sill = door
    return (u - width / 2, u + width / 2, sill, sill + height)


def extras_parts(room):
    """Columns, raised deck sections and bulkheads. They are the same for every plan."""
    parts = []
    H, T = room.height, room.thickness
    for x, y, radius in room.columns:
        column = trimesh.creation.cylinder(radius=radius, height=H, sections=24)
        column.apply_translation((x, y, H / 2))
        parts.append((column, "column", 0))
    for x0, y0, x1, y1, height in room.steps:
        parts.append((box_minmax((min(x0, x1), min(y0, y1), 0.0),
                                 (max(x0, x1), max(y0, y1), height)), "deck_step", 0))
    for k, bulkhead in enumerate(room.bulkheads):
        length, angle, centre = bulkhead_frame(bulkhead)
        openings = [door_rect(d) for d in room.doors if d[0] == f"{BULKHEAD_PREFIX}{k}"]
        for u0, u1, v0, v1 in wall_cells(length, H, openings):
            mesh = box_minmax((u0, -T / 2, v0), (u1, T / 2, v1))
            mesh.apply_transform(trimesh.transformations.rotation_matrix(angle, (0, 0, 1)))
            mesh.apply_translation((centre[0], centre[1], 0.0))
            parts.append((mesh, "bulkhead", 0))
    return parts


def build_plan_parts(room, items):
    """The parts of a room with a plan (see Plans above)."""
    g = plan_geometry(room)
    H, T = room.height, room.thickness
    parts = [(_extrude(corner_outline(g, T), -T, 0.0), "deck", 0),
             (_extrude(corner_outline(g, H * g["t"] + T), H, H + T), "overhead", 0)]
    items = items or []

    openings = {i: [] for i in range(g["n"])}
    for door in room.doors:
        key = plan_wall_key(room, door[0])
        if key is not None:
            edge, flip = key
            u0, u1, v0, v1 = door_rect(door)
            openings[edge].append((min(flip * u0, flip * u1), max(flip * u0, flip * u1), v0, v1))
    if room.hatch and room.plan == "rect" and not room.polygon:
        openings[3].append(hatch_rect(room))                      # aft, symmetric in u
    cut_kinds = ("hole", "dent", "bulge", "buckle", "pitting", "torn")
    canon = {}
    for number, item in enumerate(items, 1):
        if item.wall == "deck":
            continue
        edge, flip = plan_wall_key(room, item.wall)
        canon[number] = (edge, canonical_item(item, flip))
        if item.kind in cut_kinds:
            openings[edge].append(canon[number][1].rect())
        elif item.kind == "crack":
            openings[edge] += crack_openings(canon[number][1])
    for edge in range(g["n"]):
        cells = wall_cells(float(g["length"][edge]), H, openings[edge])
        parts += [(mesh, wall_part_name(room, edge), 0)
                  for mesh in plan_wall_mesh(room, g, edge, cells)]

    patch_builders = {"dent": dent_patch, "bulge": bulge_patch, "buckle": buckle_patch,
                      "pitting": pitting_patch, "raised": raised_box, "torn": torn_petals}
    locker_item = None
    for number, item in enumerate(items, 1):
        if item.kind in patch_builders:
            edge, canonical = canon[number]
            mesh = patch_builders[item.kind](canonical_room(room, g, edge), canonical)
            mesh.apply_transform(edge_frame(room, g, edge))
            parts.append((mesh, wall_part_name(room, edge), number))
        elif item.kind == "debris":
            parts += [(mesh, "debris", number) for mesh in debris_meshes(item)]
        elif item.kind == "puddle":
            parts.append((puddle_mesh(item), "puddle", number))
        elif item.kind in ("equipment_missing", "equipment_moved"):
            locker_item = (number, item)

    rib_wall = rib_edge(room, g)
    length = float(g["length"][rib_wall])
    for k in range(room.ribs):                                    # ribs on one wall
        u = -length / 2 + (k + 1) * length / (room.ribs + 1)
        rib = box_minmax((1.0 - 0.08, u - 0.025, 0.0), (1.0, u + 0.025, H))
        rib.apply_transform(edge_frame(room, g, rib_wall))
        parts.append((rib, "rib", 0))
    if room.pipe:
        if room.plan == "rect" and not room.polygon:
            pipe = trimesh.creation.cylinder(radius=0.05, height=room.length - 0.4)
            pipe.apply_transform(trimesh.transformations.concatenate_matrices(
                trimesh.transformations.translation_matrix((0, 0.3 * room.width, H - 0.15)),
                trimesh.transformations.rotation_matrix(np.pi / 2, (0, 1, 0))))
            parts.append((pipe, "pipe", 0))
        else:
            segment = pipe_segment(room, g)
            if segment is not None:
                x0, x1, y = segment
                pipe = trimesh.creation.cylinder(radius=0.05, height=x1 - x0 - 0.2)
                pipe.apply_transform(trimesh.transformations.concatenate_matrices(
                    trimesh.transformations.translation_matrix(((x0 + x1) / 2, y, H - 0.15)),
                    trimesh.transformations.rotation_matrix(np.pi / 2, (0, 1, 0))))
                parts.append((pipe, "pipe", 0))
    if room.locker:
        info = locker_info(room)
        if info is not None:
            if locker_item is None:
                parts.append((info[0], "locker", 0))
            elif locker_item[1].kind == "equipment_moved":
                parts.append((moved_locker(room, locker_item[1]), "locker", locker_item[0]))
    parts += extras_parts(room)
    return parts


def build_room_parts(room, items=None):
    """The parts of the compartment mesh, in mesh order.
    Returns a list of (mesh, part_name, damage_id). The damage_id is the number
    of the damage item in damage.json (1, 2, ...), or 0 for no damage."""
    if uses_plan_path(room):
        return build_plan_parts(room, items)
    L, W, H, T = room.length, room.width, room.height, room.thickness
    parts = [(box_minmax((-L / 2 - T, -W / 2 - T, -T), (L / 2 + T, W / 2 + T, 0)), "deck", 0),
             (box_minmax((-L / 2 - T, -W / 2 - T, H), (L / 2 + T, W / 2 + T, H + T)),
              "overhead", 0)]

    openings = {wall: [] for wall in WALLS}
    if room.hatch:
        openings["aft"].append(hatch_rect(room))
    for door in room.doors:
        if door[0] in WALLS:
            openings[door[0]].append(door_rect(door))
    for item in items or []:
        if item.kind in ("hole", "dent", "bulge", "buckle", "pitting", "torn"):
            openings[item.wall].append(item.rect())
        elif item.kind == "crack":
            openings[item.wall] += crack_openings(item)
    for wall in WALLS:
        parts += [(box, f"wall_{wall}", 0) for box in build_wall(room, wall, openings[wall])]

    patch_builders = {"dent": dent_patch, "bulge": bulge_patch, "buckle": buckle_patch,
                      "pitting": pitting_patch, "raised": raised_box, "torn": torn_petals}
    bent = {}                                    # rib index -> (damage number, item)
    locker_item = None
    for number, item in enumerate(items or [], 1):
        if item.kind in patch_builders:
            parts.append((patch_builders[item.kind](room, item), f"wall_{item.wall}", number))
        elif item.kind == "bent_rib":
            bent[nearest_rib_index(room, item.u)] = (number, item)
        elif item.kind == "debris":
            parts += [(mesh, "debris", number) for mesh in debris_meshes(item)]
        elif item.kind == "puddle":
            parts.append((puddle_mesh(item), "puddle", number))
        elif item.kind in ("equipment_missing", "equipment_moved"):
            locker_item = (number, item)

    for index, x in enumerate(rib_positions(room)):                 # ribs on the port wall
        if index in bent:
            parts.append((bent_rib(room, index, bent[index][1]), "rib", bent[index][0]))
            continue
        parts.append((box_minmax((x - 0.025, -W / 2, 0), (x + 0.025, -W / 2 + 0.08, H)),
                      "rib", 0))
    if room.pipe:                                                   # pipe along the overhead
        pipe = trimesh.creation.cylinder(radius=0.05, height=L - 0.4)
        pipe.apply_transform(trimesh.transformations.concatenate_matrices(
            trimesh.transformations.translation_matrix((0, 0.3 * W, H - 0.15)),
            trimesh.transformations.rotation_matrix(np.pi / 2, (0, 1, 0))))
        parts.append((pipe, "pipe", 0))
    if room.locker:
        if locker_item is None:
            parts.append((locker_box(room), "locker", 0))
        elif locker_item[1].kind == "equipment_moved":
            parts.append((moved_locker(room, locker_item[1]), "locker", locker_item[0]))
        # equipment_missing: the locker is not in the damaged mesh
    parts += extras_parts(room)
    return parts


def build_room(room, items=None):
    """The compartment mesh. With items, the damage is in the mesh."""
    return trimesh.util.concatenate([mesh for mesh, _name, _damage in build_room_parts(room, items)])


# Part names. The number of a part is its place in this list. New parts are
# added at the end, so the numbers of old parts do not change.
PART_NAMES = ("unknown", "deck", "overhead", "wall_fwd", "wall_aft", "wall_port",
              "wall_stbd", "rib", "pipe", "locker", "debris", "puddle", "column",
              "deck_step", "bulkhead") + tuple(f"wall_w{i}" for i in range(MAX_EDGES))


# Materials. The number of a material is its place in this list. New materials are
# added at the end. The values are starting values. They are not measured.
#   reflectance   Diffuse reflectance at the wavelength of the sensor (0 to 1).
#   roughness     0 (smooth) to 1 (very rough). Adds range noise (8 mm at 1).
#   specular      0 (matt) to 1 (mirror). A mirror-like surface loses its return
#                 at an oblique angle and gives more multipath.
#   dropout_mult  Factor on the probability of a missing return.
#   multipath_mult  Factor on the probability of a second-bounce return.
#   noise_mult    Factor on the range noise.
#   transmission  Probability that the beam goes through (glass). The sensor then
#                 sees the surface behind.
#   signal_dropout  true: a weak return (dark surface, long range) can be lost.
MATERIALS = [
    dict(id=0, name="default", reflectance=0.70, roughness=0.00, specular=0.00,
         dropout_mult=1.0, multipath_mult=1.0, noise_mult=1.0, transmission=0.0,
         signal_dropout=False),
    dict(id=1, name="painted_steel", reflectance=0.55, roughness=0.05, specular=0.05,
         dropout_mult=1.0, multipath_mult=1.0, noise_mult=1.0, transmission=0.0,
         signal_dropout=True),
    dict(id=2, name="bare_steel", reflectance=0.45, roughness=0.10, specular=0.60,
         dropout_mult=1.5, multipath_mult=6.0, noise_mult=1.0, transmission=0.0,
         signal_dropout=True),
    dict(id=3, name="rusted_steel", reflectance=0.20, roughness=0.45, specular=0.02,
         dropout_mult=1.3, multipath_mult=1.0, noise_mult=1.2, transmission=0.0,
         signal_dropout=True),
    dict(id=4, name="glass", reflectance=0.08, roughness=0.02, specular=0.90,
         dropout_mult=2.0, multipath_mult=10.0, noise_mult=1.5, transmission=0.85,
         signal_dropout=True),
    dict(id=5, name="rubber", reflectance=0.05, roughness=0.20, specular=0.00,
         dropout_mult=1.5, multipath_mult=0.5, noise_mult=1.3, transmission=0.0,
         signal_dropout=True),
    dict(id=6, name="wet_surface", reflectance=0.25, roughness=0.05, specular=0.70,
         dropout_mult=2.0, multipath_mult=8.0, noise_mult=1.0, transmission=0.0,
         signal_dropout=True),
    dict(id=7, name="foam_board", reflectance=0.70, roughness=0.15, specular=0.00,
         dropout_mult=1.0, multipath_mult=1.0, noise_mult=1.0, transmission=0.0,
         signal_dropout=True),
    dict(id=8, name="pvc", reflectance=0.60, roughness=0.05, specular=0.25,
         dropout_mult=1.0, multipath_mult=2.0, noise_mult=1.0, transmission=0.0,
         signal_dropout=True),
]
MATERIAL_NAMES = [m["name"] for m in MATERIALS]

# Which material each part has. "none": every part has the material "default" (the
# model of the scan script before materials existed). "ship": a ship compartment.
MATERIAL_PRESETS = {
    "none": {},
    "ship": {"deck": "rubber", "overhead": "painted_steel", "wall_fwd": "painted_steel",
             "wall_aft": "painted_steel", "wall_port": "painted_steel",
             "wall_stbd": "painted_steel", "rib": "painted_steel", "pipe": "bare_steel",
             "locker": "painted_steel"},
}


def parse_part_material(text):
    if "=" not in text:
        raise ValueError(f"'{text}': use PART=MATERIAL, for example wall_port=rusted_steel")
    part, material = [t.strip().lower() for t in text.split("=", 1)]
    if part not in PART_NAMES:
        raise ValueError(f"'{text}': the part must be one of {', '.join(PART_NAMES[1:])}")
    if material not in MATERIAL_NAMES:
        raise ValueError(f"'{text}': the material must be one of {', '.join(MATERIAL_NAMES)}")
    return part, material


def part_materials(preset, overrides):
    """The material of each part: the preset, then the overrides (PART=MATERIAL)."""
    table = dict(MATERIAL_PRESETS[preset])
    for text in overrides:
        part, material = parse_part_material(text)
        table[part] = material
    return table


def damage_material_table(items, preset):
    """The material of each damage item: {damage number: material name}. An item has
    the material of its option material=. If it has none, a kind can have its own
    material (KIND_MATERIAL). That default is used when the preset is not "none".
    A puddle always has the material wet_surface."""
    table = {}
    for number, item in enumerate(items or [], 1):
        if item.material:
            table[number] = item.material
        elif item.kind == "puddle":
            table[number] = KIND_MATERIAL["puddle"]
        elif preset != "none" and item.kind in KIND_MATERIAL:
            table[number] = KIND_MATERIAL[item.kind]
    return table


def face_data(parts, materials=None, damage_materials=None):
    """Per-face labels for the mesh that build_room makes from these parts.
    materials: {part name: material name}. A part that is not in it has the
    material "default". damage_materials: {damage number: material name}. It wins
    over materials for the parts of that damage item.
    Returns a dict of arrays: part_id (uint16), damage_id (uint16),
    material_id (uint8), and part_names (the PART_NAMES table)."""
    materials = materials or {}
    damage_materials = damage_materials or {}
    part_id, damage_id, material_id = [], [], []
    for mesh, name, damage in parts:
        count = len(mesh.faces)
        part_id.append(np.full(count, PART_NAMES.index(name), dtype=np.uint16))
        damage_id.append(np.full(count, damage, dtype=np.uint16))
        material = damage_materials.get(damage) or materials.get(name, "default")
        material_id.append(np.full(count, MATERIAL_NAMES.index(material), dtype=np.uint8))
    return {"part_id": np.concatenate(part_id), "damage_id": np.concatenate(damage_id),
            "material_id": np.concatenate(material_id), "part_names": np.array(PART_NAMES)}


def write_materials_json(path):
    """The materials table. The scan script reads it. You can edit the values."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"version": 1,
                   "note": "Starting values. They are not measured. Change them to fit "
                           "your surfaces. Do not change the id numbers of the materials "
                           "that the face data files use.",
                   "materials": MATERIALS}, handle, indent=2)


def face_data_path(mesh_path):
    """The face data file of a mesh: baseline.ply -> baseline.faces.npz."""
    return Path(mesh_path).with_suffix(".faces.npz")


def safe_loop(room):
    """Corners of a sensor path that stays clear of the walls and the locker."""
    mx = min(1.2, 0.3 * room.length)
    my = min(1.0, 0.3 * room.width)
    x0, x1 = -room.length / 2 + mx, room.length / 2 - mx
    y0, y1 = -room.width / 2 + my, room.width / 2 - my
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def plan_loop(room):
    """A simple sensor path for a plan room: a loop around the largest free area, at a
    safe distance from the walls and the things on the deck. (The path planner of the
    next version replaces it.) Returns a closed list of (x, y)."""
    shapes = _need_shapely()
    plan = shapes.Polygon(plan_points(room))
    obstacles = [shape for name, shape in room_obstacles(room).items()]
    for margin, around in ((1.2, 0.9), (0.9, 0.7), (0.6, 0.5)):
        free = plan.buffer(-margin)
        for shape in obstacles:
            free = free.difference(shape.buffer(around))
        pieces = list(free.geoms) if hasattr(free, "geoms") else [free]
        pieces = [piece for piece in pieces if not piece.is_empty and piece.area > 0.5]
        if not pieces:
            continue
        ring = max(pieces, key=lambda piece: piece.area).exterior.simplify(0.15)
        points = [(float(x), float(y)) for x, y in ring.coords]
        if len(points) >= 4:
            return points
    raise ValueError("No free area for a sensor path. The room is too small or has too many "
                     "things in it.")


# ---------------------------------------------------------------------------
# Path planning
# ---------------------------------------------------------------------------
# The planner works in 2D at the height of the sensor. It makes a closed tour that
# sees all walls, avoids the things on the deck, goes through the doors of the
# bulkheads, and starts where there is structure in front of the sensor.
# (needs: pip install shapely scipy)

PATH_STYLES = ("simple", "coverage", "lawnmower")
SENSOR_HEIGHT_M = 0.5          # the default height of the sensor in the scan script
TARGET_SPACING_M = 0.3         # distance between the wall points that must be seen
GRAPH_SPACING_M = 0.25         # grid of the route graph
VIEW_SPACING_M = 0.5           # grid of the places where the sensor can look
MAX_VIEWPOINTS = 40
ROBOT_HALF_WIDTH_M = 0.35      # the carrier of the sensor is 0.7 m wide. A door must be 0.8 m or wider


@dataclass
class PathOptions:
    style: str = "coverage"
    clearance: float = 0.7          # distance from walls and things (m)
    max_range: float = 12.0         # a wall point is seen up to this range (m)
    max_incidence: float = 70.0     # and up to this angle from the wall normal (degrees)
    target_coverage: float = 0.98
    lane_spacing: float = 1.5
    seed: int = 0
    start: tuple = ()               # (x, y) to force the start


def _scipy_graph():
    try:
        from scipy.sparse import csr_matrix
        from scipy.sparse.csgraph import dijkstra
        return csr_matrix, dijkstra
    except ImportError:
        sys.exit("ERROR: The path planner needs scipy. Run: python -m pip install scipy")


def _split_by_gaps(length, gaps):
    """The parts (a, b) of 0..length (from the start of the wall) that are not in a gap
    (u from the middle of the wall)."""
    cuts = sorted((max(0.0, length / 2 + g0), min(length, length / 2 + g1)) for g0, g1 in gaps)
    pieces, position = [], 0.0
    for a, b in cuts:
        if a - position > 1e-6:
            pieces.append((position, a))
        position = max(position, b)
    if length - position > 1e-6:
        pieces.append((position, length))
    return pieces


def rib_footprints(room, g):
    """The 4 corners of each rib at the height of the sensor, counter-clockwise, as a list of
    lists of (x, y). The side that touches the wall is the second one (index 1)."""
    result = []
    if room.ribs <= 0:
        return result
    if not uses_plan_path(room):
        y0 = -room.width / 2
        for x in rib_positions(room):
            result.append([(x - 0.025, y0 + 0.08), (x - 0.025, y0), (x + 0.025, y0),
                           (x + 0.025, y0 + 0.08)])
        return result
    edge = rib_edge(room, g)
    length = float(g["length"][edge])
    matrix = edge_frame(room, g, edge)
    for k in range(room.ribs):
        u = -length / 2 + (k + 1) * length / (room.ribs + 1)
        canonical = [(1.0 - 0.08, u - 0.025), (1.0, u - 0.025), (1.0, u + 0.025), (1.0 - 0.08, u + 0.025)]
        result.append([tuple((matrix @ np.array([x, y, SENSOR_HEIGHT_M, 1.0]))[:2])
                       for x, y in canonical])
    return result


def planner_scene(room, options):
    """The 2D world of the planner.
    Returns a dict:
      plan      shapely polygon of the room at the height of the sensor
      segments  array (n, 2, 2) of the lines that block the sensor: walls, bulkheads,
                columns, and the locker
      targets   (points, normals) of the wall points that must be seen
      free      shapely shape of the places where the sensor can go
      gaps      list of ((x, y), (x, y)) of the outer doors"""
    shapes = _need_shapely()
    g = plan_geometry(room)
    P = g["P"] + SENSOR_HEIGHT_M * g["t"] * g["m"]               # the walls at the height of the sensor
    plan = shapes.Polygon(P)
    outer_gaps = {i: [] for i in range(g["n"])}
    for door in room.doors:
        key = plan_wall_key(room, door[0])
        if key is None:
            continue
        edge, flip = key
        u0, u1, v0, v1 = door_rect(door)
        if v0 <= SENSOR_HEIGHT_M <= v1:                          # the door is open at the sensor
            outer_gaps[edge].append(tuple(sorted((flip * u0, flip * u1))))
    if room.hatch and room.plan == "rect" and not room.polygon and \
            HATCH_BOTTOM <= SENSOR_HEIGHT_M <= HATCH_BOTTOM + room.hatch_height:
        outer_gaps[3].append((-room.hatch_width / 2, room.hatch_width / 2))

    segments, target_points, target_normals, gap_lines = [], [], [], []

    def add_wall(start, end, normal_sign_into_room, normal):
        segments.append((start, end))
        length = float(np.hypot(*(end - start)))
        count = max(1, int(round(length / TARGET_SPACING_M)))
        for k in range(count):
            s = (k + 0.5) / count
            target_points.append(start + s * (end - start))
            target_normals.append(normal * normal_sign_into_room)

    for i in range(g["n"]):
        j = (i + 1) % g["n"]
        start, end = P[i], P[j]
        length = float(np.hypot(*(end - start)))
        direction = (end - start) / length
        inward = np.array([-direction[1], direction[0]])
        for a, b in _split_by_gaps(length, outer_gaps[i]):
            add_wall(start + a * direction, start + b * direction, 1.0, inward)
        for a, b in outer_gaps[i]:
            gap_lines.append((tuple(start + (length / 2 + a) * direction),
                              tuple(start + (length / 2 + b) * direction)))

    for k, bulkhead in enumerate(room.bulkheads):
        length, _angle, centre = bulkhead_frame(bulkhead)
        start = np.array(bulkhead[:2], dtype=float)
        direction = (np.array(bulkhead[2:], dtype=float) - start) / length
        side = np.array([-direction[1], direction[0]])
        gaps = [tuple(sorted((door[1] - door[2] / 2, door[1] + door[2] / 2)))
                for door in room.doors if door[0] == f"{BULKHEAD_PREFIX}{k}"
                and door[4] <= SENSOR_HEIGHT_M <= door[4] + door[3]]
        for a, b in _split_by_gaps(length, gaps):
            for sign in (1.0, -1.0):                             # the two faces of the bulkhead
                shift = side * sign * room.thickness / 2
                add_wall(start + a * direction + shift, start + b * direction + shift, 1.0,
                         side * sign)

    for x, y, radius in room.columns:
        angles = np.linspace(0, 2 * np.pi, 24, endpoint=False)
        ring = np.column_stack([x + radius * np.cos(angles), y + radius * np.sin(angles)])
        for a in range(24):
            segments.append((ring[a], ring[(a + 1) % 24]))
            middle = (ring[a] + ring[(a + 1) % 24]) / 2
            target_points.append(middle)
            target_normals.append((middle - (x, y)) / radius)

    if room.locker and locker_info(room) is not None:
        lo, hi = locker_info(room)[0].bounds[0][:2], locker_info(room)[0].bounds[1][:2]
        corners = [np.array([lo[0], lo[1]]), np.array([hi[0], lo[1]]), np.array([hi[0], hi[1]]),
                   np.array([lo[0], hi[1]])]
        for a in range(4):
            start, end = corners[a], corners[(a + 1) % 4]
            direction = (end - start) / np.hypot(*(end - start))
            add_wall(start, end, 1.0, np.array([direction[1], -direction[0]]))   # outward of the box

    for corners in rib_footprints(room, g):                      # the ribs stand out of the wall
        corners = np.array(corners)
        for a in range(4):
            start, end = corners[a], corners[(a + 1) % 4]
            if a == 1:                                              # this side is on the wall
                continue
            direction = (end - start) / np.hypot(*(end - start))
            add_wall(start, end, 1.0, np.array([direction[1], -direction[0]]))

    free = plan.buffer(-options.clearance)
    for name, shape in room_obstacles(room).items():
        free = free.difference(shape.buffer(options.clearance if name != "locker" else
                                            options.clearance))
    # Doors of the bulkheads are passages.
    for k, bulkhead in enumerate(room.bulkheads):
        length, _angle, centre = bulkhead_frame(bulkhead)
        start = np.array(bulkhead[:2], dtype=float)
        direction = (np.array(bulkhead[2:], dtype=float) - start) / length
        side = np.array([-direction[1], direction[0]])
        for door in room.doors:
            if door[0] != f"{BULKHEAD_PREFIX}{k}":
                continue
            width = door[2] - 2 * ROBOT_HALF_WIDTH_M              # the path goes through the middle
            if width < 0.1:
                continue
            middle = start + (length / 2 + door[1]) * direction
            reach = options.clearance + 0.3
            corners = [middle - direction * width / 2 - side * reach,
                       middle + direction * width / 2 - side * reach,
                       middle + direction * width / 2 + side * reach,
                       middle - direction * width / 2 + side * reach]
            free = free.union(shapes.Polygon(corners).intersection(plan.buffer(-options.clearance)))
    return {"plan": plan, "segments": np.array(segments, dtype=float).reshape(-1, 2, 2),
            "targets": (np.array(target_points, dtype=float).reshape(-1, 2),
                        np.array(target_normals, dtype=float).reshape(-1, 2)),
            "free": free, "gaps": gap_lines}


def _blocked(origin, points, segments):
    """For one origin and many points: True where the line from the origin to the point
    crosses a segment (touching at an end does not count). Shapes: points (m, 2),
    segments (s, 2, 2). Returns (m,)."""
    if len(segments) == 0:
        return np.zeros(len(points), dtype=bool)
    c, d = segments[:, 0, :], segments[:, 1, :]
    cd = d - c
    ab = points - origin                                           # (m, 2)

    def cross(u, v):
        return u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]

    c_side = cross(ab[:, None, :], c[None, :, :] - origin)          # (m, s)
    d_side = cross(ab[:, None, :], d[None, :, :] - origin)
    a_side = cross(cd, origin - c)                                  # (s,)
    b_side = cross(cd[None, :, :], points[:, None, :] - c[None, :, :])   # (m, s)
    eps = 1e-9
    crossing = (c_side * d_side < -eps) & (a_side[None, :] * b_side < -eps)
    return crossing.any(axis=1)


def cast_2d(origin, directions, segments, max_range=60.0):
    """Rays in 2D. directions (n, 2) unit. Returns (distance (n,), normal (n, 2)); distance is
    inf when nothing is hit. The normal looks toward the origin."""
    n = len(directions)
    best = np.full(n, np.inf)
    normal = np.zeros((n, 2))
    if len(segments) == 0:
        return best, normal
    c, d = segments[:, 0, :], segments[:, 1, :]
    cd = d - c
    denominator = directions[:, None, 0] * cd[None, :, 1] - directions[:, None, 1] * cd[None, :, 0]
    diff = c[None, :, :] - origin
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (diff[..., 0] * cd[None, :, 1] - diff[..., 1] * cd[None, :, 0]) / denominator
        s = (diff[..., 0] * directions[:, None, 1] - diff[..., 1] * directions[:, None, 0]) / denominator
    valid = (np.abs(denominator) > 1e-12) & (t > 1e-9) & (s >= -1e-9) & (s <= 1 + 1e-9) & (t < max_range)
    t = np.where(valid, t, np.inf)
    index = np.argmin(t, axis=1)
    best = t[np.arange(n), index]
    seg_dir = cd[index] / np.maximum(np.linalg.norm(cd[index], axis=1), 1e-12)[:, None]
    n_raw = np.stack([-seg_dir[:, 1], seg_dir[:, 0]], axis=1)
    flip = np.sum(n_raw * directions, axis=1) > 0                  # the normal must face the origin
    normal = np.where(flip[:, None], -n_raw, n_raw)
    return best, normal


def info_2d(scene, point, count=360):
    """How well do the walls fix the position at this point? Returns a dict:
    hit_fraction, weak (the smallest eigenvalue of sum(n n^T) divided by the number of hits;
    0.5 is the best, 0 means that the position can slide), and weak_direction."""
    angles = np.linspace(0, 2 * np.pi, count, endpoint=False)
    directions = np.stack([np.cos(angles), np.sin(angles)], axis=1)
    distance, normal = cast_2d(np.asarray(point, dtype=float), directions, scene["segments"])
    hit = np.isfinite(distance)
    if hit.sum() < 10:
        return {"hit_fraction": float(hit.mean()), "weak": 0.0, "weak_direction": (1.0, 0.0)}
    m = normal[hit].T @ normal[hit] / hit.sum()
    values, vectors = np.linalg.eigh(m)
    return {"hit_fraction": float(hit.mean()), "weak": float(values[0]),
            "weak_direction": (float(vectors[0, 0]), float(vectors[1, 0]))}


def ahead_2d(scene, point, heading, window_deg=20.0):
    """The structure in front of the sensor. Returns (distance, cos of the angle between
    the direction of travel and the wall normal). inf distance: nothing in front."""
    angles = heading + np.radians(np.linspace(-window_deg, window_deg, 9))
    directions = np.stack([np.cos(angles), np.sin(angles)], axis=1)
    distance, normal = cast_2d(np.asarray(point, dtype=float), directions, scene["segments"])
    middle = len(angles) // 2
    if not np.isfinite(distance[middle]):
        return float("inf"), 0.0
    travel = np.array([math.cos(heading), math.sin(heading)])
    return float(distance[middle]), float(abs(np.dot(travel, normal[middle])))


def route_graph(scene, spacing=GRAPH_SPACING_M):
    """A grid graph over the free space. Returns (nodes (n, 2), matrix). Two nodes are joined
    when the straight line between them is in the free space. The matrix has the lengths."""
    shapes = _need_shapely()
    import shapely
    csr_matrix, _ = _scipy_graph()
    free = scene["free"]
    area = free.buffer(1e-9)
    lo = np.array(free.bounds[:2])
    hi = np.array(free.bounds[2:])
    xs = np.arange(lo[0], hi[0] + 1e-9, spacing)
    ys = np.arange(lo[1], hi[1] + 1e-9, spacing)
    grid = np.array([(x, y) for x in xs for y in ys])
    inside = shapely.contains_xy(area, grid[:, 0], grid[:, 1])
    nodes = grid[inside]
    index = {(int(round((x - lo[0]) / spacing)), int(round((y - lo[1]) / spacing))): k
             for k, (x, y) in enumerate(nodes)}
    pairs = []
    for (i, j), k in index.items():
        for di, dj in ((1, 0), (0, 1), (1, 1), (1, -1)):
            other = index.get((i + di, j + dj))
            if other is not None:
                pairs.append((k, other))
    rows, cols, weights = [], [], []
    if pairs:
        lines = np.array([shapes.LineString([nodes[a], nodes[b]]) for a, b in pairs], dtype=object)
        ok = shapely.contains(area, lines)
        for (a, b), good in zip(pairs, ok):
            if good:
                weight = float(np.hypot(*(nodes[a] - nodes[b])))
                rows += [a, b]
                cols += [b, a]
                weights += [weight, weight]
    return nodes, csr_matrix((weights, (rows, cols)), shape=(len(nodes), len(nodes)))


def visibility_matrix(scene, viewpoints, options):
    """(viewpoints, targets) boolean: the wall point is seen from the place."""
    points, normals = scene["targets"]
    shifted = points + 0.03 * normals                              # the point is a little in front of the wall
    seen = np.zeros((len(viewpoints), len(points)), dtype=bool)
    cos_limit = math.cos(math.radians(options.max_incidence))
    for k, view in enumerate(viewpoints):
        to_view = view - shifted
        distance = np.linalg.norm(to_view, axis=1)
        cosine = np.sum(to_view * normals, axis=1) / np.maximum(distance, 1e-9)
        candidate = (distance <= options.max_range) & (cosine >= cos_limit) & (distance > 0.3)
        if candidate.any():
            blocked = _blocked(view, shifted[candidate], scene["segments"])
            seen[k, np.nonzero(candidate)[0][~blocked]] = True
    return seen


def _two_opt(order, distance):
    best = list(order)
    improved = True
    while improved:
        improved = False
        for i in range(1, len(best) - 1):
            for j in range(i + 1, len(best)):
                a, b = best[i - 1], best[i]
                c, d = best[j], best[(j + 1) % len(best)]
                if distance[a][c] + distance[b][d] < distance[a][b] + distance[c][d] - 1e-9:
                    best[i:j + 1] = reversed(best[i:j + 1])
                    improved = True
    return best


def _shorten(points, free):
    """Remove waypoints that the straight line can skip."""
    shapes = _need_shapely()
    area = free.buffer(1e-9)
    result = [points[0]]
    i = 0
    while i < len(points) - 1:
        j = len(points) - 1
        while j > i + 1 and not area.contains(shapes.LineString([points[i], points[j]])):
            j -= 1
        result.append(points[j])
        i = j
    return result


def path_statistics(scene, points, room, options, step=0.25, observable=None):
    """Numbers about a path (a list of (x, y)): coverage of the wall points along the path,
    length, clearance, how parallel the path is, and the closure."""
    shapes = _need_shapely()
    line = shapes.LineString(points)
    length = float(line.length)
    count = max(2, int(length / step))
    samples = np.array([line.interpolate(d).coords[0] for d in np.linspace(0, length, count)])
    seen = visibility_matrix(scene, samples, options)
    covered = seen.any(axis=0)
    twice = seen.sum(axis=0) >= 2
    if observable is None:
        observable = np.ones(len(covered), dtype=bool)
    observable = np.asarray(observable, dtype=bool)
    pieces = np.diff(np.asarray(points), axis=0)
    seg_len = np.hypot(pieces[:, 0], pieces[:, 1])
    angle = np.degrees(np.arctan2(pieces[:, 1], pieces[:, 0])) % 180.0
    best_parallel = 0.0
    for centre in np.arange(0, 180, 5.0):
        difference = np.minimum(np.abs(angle - centre), 180 - np.abs(angle - centre))
        best_parallel = max(best_parallel, float(seg_len[difference <= 15].sum() / max(seg_len.sum(), 1e-9)))
    walls = shapes.MultiLineString([[tuple(a), tuple(b)] for a, b in scene["segments"]])
    return {"length_m": length, "waypoints": len(points),
            "coverage": float(covered[observable].mean()) if observable.any() else 0.0,
            "coverage_twice": float(twice[observable].mean()) if observable.any() else 0.0,
            "coverage_of_all_targets": float(covered.mean()),
            "targets": int(len(covered)), "observable_targets": int(observable.sum()),
            "min_wall_distance_m": float(walls.distance(line)),
            "parallel_fraction": best_parallel,
            "closure_error_m": float(np.hypot(*(np.asarray(points[0]) - np.asarray(points[-1])))),
            "inside_free_space": bool(scene["free"].buffer(1e-6).contains(line))}


def plan_coverage(room, options):
    """The coverage tour. Returns (waypoints list of (x, y), report dict)."""
    import shapely
    shapes = _need_shapely()
    _csr, dijkstra = _scipy_graph()
    scene = planner_scene(room, options)
    free = scene["free"]
    if free.is_empty:
        raise ValueError("No free area for a sensor path. Use a smaller --path-clearance.")
    nodes, matrix = route_graph(scene)
    if len(nodes) < 4:
        raise ValueError("The free area is too small for a sensor path. Use a smaller "
                         "--path-clearance.")
    # Keep the part of the free space with the largest area. Rooms that the sensor cannot
    # reach (a door that is too narrow) are dropped.
    from scipy.sparse.csgraph import connected_components
    count, labels = connected_components(matrix, directed=False)
    sizes = np.bincount(labels)
    main = int(np.argmax(sizes))
    dropped = int((labels != main).sum())
    reachable = labels == main
    node_index = np.nonzero(reachable)[0]

    # Places where the sensor can look from: every second node of the graph.
    lo = nodes.min(axis=0)
    on_view_grid = (np.round((nodes - lo) / GRAPH_SPACING_M).astype(int) % 2 == 0).all(axis=1)
    viewpoints_idx = np.array([k for k in node_index if on_view_grid[k]], dtype=int)
    if len(viewpoints_idx) < 2:
        viewpoints_idx = node_index
    viewpoints = nodes[viewpoints_idx]
    seen = visibility_matrix(scene, viewpoints, options)

    # Greedy cover: first view of a wall point counts 1, second view counts 0.5. The places
    # are apart from each other (a part of the size of the room), so that the sensor moves between them.
    counts = np.zeros(seen.shape[1])
    chosen = []
    rng = np.random.default_rng(options.seed)
    reachable_targets = seen.any(axis=0)
    needed = max(1, int(np.ceil(options.target_coverage * reachable_targets.sum())))
    needed_twice = int(np.ceil(0.8 * reachable_targets.sum()))
    allowed = np.ones(len(viewpoints), dtype=bool)
    separation = float(np.clip(0.3 * math.sqrt(max(free.area, 1.0)), 1.0, 2.5))
    while len(chosen) < MAX_VIEWPOINTS:
        gain = (seen * (np.where(counts == 0, 1.0, np.where(counts == 1, 0.5, 0.0)))).sum(axis=1)
        gain = np.where(allowed, gain, -1.0) + 1e-6 * rng.random(len(gain))   # a small random tie-break
        best = int(np.argmax(gain))
        if gain[best] < 0.5:
            break
        chosen.append(best)
        counts += seen[best]
        allowed &= np.linalg.norm(viewpoints - viewpoints[best], axis=1) >= separation
        if (counts > 0).sum() >= needed and (counts > 1).sum() >= needed_twice and len(chosen) >= 3:
            break
    # A tour needs places that are spread over the room. Add the place that is farthest from
    # the chosen places until there are 4 places and they enclose a part of the free area.
    def spread(indices):
        if len(indices) < 3:
            return 0.0
        return shapes.MultiPoint([tuple(viewpoints[k]) for k in indices]).convex_hull.area / free.area

    while len(chosen) < 4 or (spread(chosen) < 0.25 and len(chosen) < 8):
        if len(chosen) >= len(viewpoints):
            break
        far = np.min(np.linalg.norm(viewpoints[:, None, :] - viewpoints[chosen][None, :, :], axis=2), axis=1)
        far[chosen] = -1
        chosen.append(int(np.argmax(far)))
    selected = viewpoints_idx[chosen]                                # graph node numbers

    # Shortest routes between the places.
    distance_all, predecessors = dijkstra(matrix, directed=False, indices=selected,
                                          return_predecessors=True)
    d = distance_all[:, selected]
    order = [0]
    remaining = set(range(1, len(selected)))
    while remaining:
        nearest = min(remaining, key=lambda k: d[order[-1]][k])
        order.append(nearest)
        remaining.remove(nearest)
    order = _two_opt(order, d) if len(order) > 3 else order

    def route(a, b):
        """The graph nodes from selected[a] to selected[b]."""
        chain, node = [], int(selected[b])
        while node != int(selected[a]) and node >= 0:
            chain.append(node)
            node = int(predecessors[a][node])
        chain.append(int(selected[a]))
        return chain[::-1]

    # The start: the place and the direction of travel with the best structure around and in front.
    best_start, best_score = None, -1.0
    options_tried = []
    for shift in range(len(order)):
        rotated = order[shift:] + order[:shift]
        for direction in (1, -1):
            cycle = rotated if direction == 1 else [rotated[0]] + rotated[:0:-1]
            first_leg = route(cycle[0], cycle[1])
            leg_points = _shorten([tuple(nodes[k]) for k in first_leg], free)
            if len(leg_points) < 2:
                continue
            start = np.array(leg_points[0])
            heading = math.atan2(leg_points[1][1] - start[1], leg_points[1][0] - start[0])
            around = info_2d(scene, start)
            front_distance, front_cos = ahead_2d(scene, start, heading)
            ahead_ok = (front_distance <= 8.0) and (front_cos >= math.cos(math.radians(60)))
            along = abs(float(np.dot(around["weak_direction"], (math.cos(heading), math.sin(heading)))))
            score = around["weak"] + (0.5 if ahead_ok else 0.0) + 0.1 * (1.0 - min(front_distance, 8.0) / 8.0) \
                - 0.2 * (along if around["weak"] < 0.1 else 0.0)
            options_tried.append(score)
            if options.start:
                score = -float(np.hypot(*(start - np.array(options.start)))) + 10.0
            if score > best_score:
                best_score, best_start = score, (cycle, ahead_ok, around, front_distance, front_cos)
    cycle, ahead_ok, around, front_distance, front_cos = best_start
    points = []
    for a, b in zip(cycle, cycle[1:] + cycle[:1]):
        leg = _shorten([tuple(map(float, nodes[k])) for k in route(a, b)], free)
        points += leg if not points else leg[1:]
    stats = path_statistics(scene, points, room, options, observable=reachable_targets)
    stats.update({"style": "coverage", "viewpoints": int(len(selected)),
                  "start_xy": [round(points[0][0], 3), round(points[0][1], 3)],
                  "start_weak_direction_strength": round(around["weak"], 4),
                  "start_front_distance_m": None if not np.isfinite(front_distance) else round(front_distance, 2),
                  "start_front_cos": round(front_cos, 3), "start_structure_ahead": bool(ahead_ok),
                  "unreachable_graph_nodes": dropped,
                  "options": {"clearance": options.clearance, "max_range": options.max_range,
                              "max_incidence": options.max_incidence, "seed": options.seed}})
    return [(float(x), float(y)) for x, y in points], stats


def plan_lawnmower(room, options):
    """Parallel lanes in x. This is the path that SLAM does not like. It is here to compare."""
    shapes = _need_shapely()
    scene = planner_scene(room, options)
    free = scene["free"]
    if free.is_empty:
        raise ValueError("No free area for a sensor path. Use a smaller --path-clearance.")
    lo_x, lo_y, hi_x, hi_y = free.bounds
    points, flip = [], False
    for y in np.arange(lo_y + 0.2, hi_y, options.lane_spacing):
        cut = free.intersection(shapes.LineString([(lo_x - 1, y), (hi_x + 1, y)]))
        pieces = list(cut.geoms) if hasattr(cut, "geoms") else [cut]
        pieces = sorted((p for p in pieces if not p.is_empty and p.length > 0.5),
                        key=lambda p: p.coords[0][0])
        if flip:
            pieces = [shapes.LineString(list(p.coords)[::-1]) for p in pieces[::-1]]
        for piece in pieces:
            points += [tuple(piece.coords[0]), tuple(piece.coords[-1])]
        flip = not flip
    if len(points) < 2:
        raise ValueError("No lane fits in the free area. Use a smaller --lane-spacing.")
    stats = path_statistics(scene, points, room, options)
    stats.update({"style": "lawnmower"})
    return [(float(x), float(y)) for x, y in points], stats


def plan_path(room, options):
    if options.style == "lawnmower":
        return plan_lawnmower(room, options)
    return plan_coverage(room, options)


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def validate_room(room):
    errors = []
    if not (MIN_LENGTH <= room.length <= MAX_SIZE):
        errors.append(f"The length must be {MIN_LENGTH:g} to {MAX_SIZE:g} m.")
    if not (MIN_WIDTH <= room.width <= MAX_SIZE):
        errors.append(f"The width must be {MIN_WIDTH:g} to {MAX_SIZE:g} m.")
    if not (MIN_HEIGHT <= room.height <= 8.0):
        errors.append(f"The height must be {MIN_HEIGHT:g} to 8 m.")
    if not (0.005 <= room.thickness <= 0.2):
        errors.append("The wall thickness must be 0.005 to 0.2 m.")
    if not (0 <= room.ribs <= 12):
        errors.append("The number of ribs must be 0 to 12.")
    if room.hatch:
        if room.hatch_width <= 0.2 or room.hatch_width > room.width - 0.4:
            errors.append("The hatch width is not valid for this room.")
        if room.hatch_height <= 0.2 or HATCH_BOTTOM + room.hatch_height > room.height - 0.2:
            errors.append("The hatch height is not valid for this room.")
    if not errors:
        errors += plan_errors(room)
    return errors


def _need_shapely():
    try:
        import shapely.geometry
        return shapely.geometry
    except ImportError:
        sys.exit("ERROR: This room needs shapely and mapbox-earcut. "
                 "Run: python -m pip install shapely mapbox-earcut")


def wall_half_length(room, name):
    if uses_plan_path(room):
        edge, _flip = plan_wall_key(room, name)
        return float(plan_geometry(room)["length"][edge]) / 2
    return wall_frame(room, name)["u_half"]


def wall_rect_key(room, wall, rect):
    """(key, rect) to compare things on the same wall. A plan room can call one wall by two
    names (port and w0) and u can run both ways. The key is the edge, and the rectangle is
    in the direction of the edge."""
    if uses_plan_path(room):
        key = plan_wall_key(room, wall)
        if key is not None:
            edge, flip = key
            if flip < 0:
                rect = (-rect[1], -rect[0], rect[2], rect[3])
            return edge, rect
    return wall, rect


def room_obstacles(room, with_locker=True):
    """Shapely shapes of the things on the deck: {name: shape}. The shapes are the
    footprints of columns, raised sections, bulkheads and the locker."""
    shapes = _need_shapely()
    found = {}
    for k, (x, y, radius) in enumerate(room.columns):
        found[f"column {k + 1}"] = shapes.Point(x, y).buffer(radius)
    for k, (x0, y0, x1, y1, _h) in enumerate(room.steps):
        found[f"raised section {k + 1}"] = shapes.box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
    for k, bulkhead in enumerate(room.bulkheads):
        found[f"bulkhead {k}"] = shapes.LineString([bulkhead[:2], bulkhead[2:]]).buffer(
            room.thickness / 2, cap_style=2)
    if with_locker and room.locker:
        info = locker_info(room)
        if info is not None:
            lo, hi = info[0].bounds[0][:2], info[0].bounds[1][:2]
            found["locker"] = shapes.box(lo[0], lo[1], hi[0], hi[1])
    return found


def plan_errors(room):
    """Checks of the plan and of columns, raised sections, bulkheads and doors."""
    errors = []
    if room.plan not in PLAN_NAMES:
        return [f"The plan must be one of {', '.join(PLAN_NAMES)}."]
    if not (0.0 <= room.flare <= 30.0):
        errors.append("The flare must be 0 to 30 degrees.")
    if room.hatch and (room.plan != "rect" or room.polygon):
        errors.append("The hatch is only for the plan rect. Use --door for other plans.")
    if room.polygon and len(room.polygon) < 3:
        return errors + ["A polygon needs 3 corners or more."]
    if room.notch:
        a, b = room.notch
        if room.plan not in DEFAULT_NOTCH or room.polygon:
            errors.append("The notch is only for the plans L, T and U.")
        elif not (0.5 <= a <= room.length - 0.5 and 0.5 <= b <= room.width - 0.5):
            errors.append("The notch must be 0.5 m or more, and 0.5 m smaller than the room.")
        elif room.plan == "T" and a > room.length / 2 - 0.5:
            errors.append("For the plan T, the notch length must be less than half of the length "
                          "minus 0.5 m.")
    extras = room.columns or room.steps or room.bulkheads or room.doors
    if not (uses_plan_path(room) or extras):
        return errors
    if errors:
        return errors
    shapes = _need_shapely()
    points = plan_points(room)
    if len(points) > MAX_EDGES:
        return [f"The plan has {len(points)} corners. The largest number is {MAX_EDGES}."]
    plan = shapes.Polygon(points)
    if not plan.is_valid:
        return ["The plan is not valid. The edges must not cross each other."]
    if plan.area < 4.0:
        errors.append("The plan must be 4 m2 or more.")
    g = plan_geometry(room)
    if g["length"].min() < MIN_EDGE_M:
        errors.append(f"Every wall must be {MIN_EDGE_M:g} m or longer. The shortest wall is "
                      f"{g['length'].min():.2f} m.")
    lo, hi = np.min(points, axis=0), np.max(points, axis=0)
    if max(hi - lo) > MAX_SIZE:
        errors.append(f"The plan must be {MAX_SIZE:g} m or smaller.")
    turn = np.einsum("ij,ij->i", np.roll(g["normal"], 1, axis=0), g["normal"])
    if turn.min() < -0.94:
        errors.append("A corner of the plan is too sharp (less than 20 degrees).")
    if errors:
        return errors

    for k, (x, y, radius) in enumerate(room.columns, 1):
        if not (0.05 <= radius <= 1.0):
            errors.append(f"Column {k}: the radius must be 0.05 to 1 m.")
        elif not plan.buffer(-(radius + 0.1)).contains(shapes.Point(x, y)):
            errors.append(f"Column {k}: it must be inside the room, and 0.1 m from the walls.")
    for k, (x0, y0, x1, y1, height) in enumerate(room.steps, 1):
        if not (0.05 <= height <= 1.0):
            errors.append(f"Raised section {k}: the height must be 0.05 to 1 m.")
        elif abs(x1 - x0) < 0.2 or abs(y1 - y0) < 0.2:
            errors.append(f"Raised section {k}: each side must be 0.2 m or more.")
        elif not plan.buffer(1e-6).contains(shapes.box(min(x0, x1), min(y0, y1), max(x0, x1),
                                                       max(y0, y1))):
            errors.append(f"Raised section {k}: it must be inside the room.")
    for k, bulkhead in enumerate(room.bulkheads):
        line = shapes.LineString([bulkhead[:2], bulkhead[2:]])
        if line.length < 0.5:
            errors.append(f"Bulkhead {k}: it must be 0.5 m or longer.")
        elif not plan.buffer(0.05).contains(line):
            errors.append(f"Bulkhead {k}: it must be inside the room. Its ends can touch the walls.")
    if errors:
        return errors
    obstacles = room_obstacles(room)
    names = list(obstacles)
    for i, first in enumerate(names):
        for second in names[i + 1:]:
            if first.startswith("bulkhead") and second.startswith("bulkhead"):
                continue
            if obstacles[first].distance(obstacles[second]) < 0.05:
                errors.append(f"The {first} and the {second} are too near each other (0.05 m).")
    for first in names:
        if not first.startswith("bulkhead") and not plan.buffer(1e-6).contains(obstacles[first]):
            errors.append(f"The {first} is not inside the room.")

    seen = {}
    for door in room.doors:
        wall, u, width, height, sill = door
        if wall.startswith(BULKHEAD_PREFIX) and wall[1:].isdigit():
            index = int(wall[1:])
            if index >= len(room.bulkheads):
                errors.append(f"Door on {wall}: there is no such bulkhead.")
                continue
            half = bulkhead_frame(room.bulkheads[index])[0] / 2
        elif (uses_plan_path(room) and plan_wall_key(room, wall) is not None and
              plan_wall_key(room, wall)[0] < g["n"]):
            half = float(g["length"][plan_wall_key(room, wall)[0]]) / 2
        elif not uses_plan_path(room) and wall in WALLS:
            half = wall_frame(room, wall)["u_half"]
        else:
            errors.append(f"Door on {wall}: the wall name is not valid for this room.")
            continue
        label = f"Door on {wall}"
        if width < 0.4 or height < 0.4 or sill < 0.0:
            errors.append(f"{label}: the width and the height must be 0.4 m or more, and the "
                          "sill 0 m or more.")
        elif u - width / 2 < -half + 0.05 or u + width / 2 > half - 0.05:
            errors.append(f"{label}: it must be inside the wall. The wall is {2 * half:g} m long.")
        elif sill + height > room.height - 0.2:
            errors.append(f"{label}: it must be 0.2 m lower than the overhead.")
        else:
            key, rect = wall_rect_key(room, wall, door_rect(door))
            for other in seen.get(key, []):
                if _overlap(rect, other):
                    errors.append(f"{label}: it overlaps another door.")
            if wall == "aft" and room.hatch and _overlap(rect, hatch_rect(room)):
                errors.append(f"{label}: it overlaps the hatch.")
            seen.setdefault(key, []).append(rect)
    return errors


def room_warnings(room):
    warnings = []
    if room.locker and uses_plan_path(room) and locker_info(room) is None:
        warnings.append("The plan has no convex corner of 90 degrees. The room has no locker.")
    if room.pipe and uses_plan_path(room) and not (room.plan == "rect" and not room.polygon):
        if pipe_segment(room, plan_geometry(room)) is None:
            warnings.append("No straight line of 1 m or more fits inside the plan. "
                            "The room has no pipe.")
    if room.flare:
        warnings.append(f"All walls lean outward by {room.flare:g} degrees. The height v and "
                        "the size of a damage item are measured in the vertical direction.")
    if room.ribs and uses_plan_path(room) and not (room.plan == "rect" and not room.polygon):
        warnings.append("The ribs are on the longest wall.")
    return warnings


def _overlap(a, b):
    return a[0] < b[1] and b[0] < a[1] and a[2] < b[3] and b[2] < a[3]


def locker_rect(room):
    lo, hi = locker_info(room)[0].bounds
    return (float(lo[0]), float(hi[0]), float(lo[1]), float(hi[1]))


def deck_footprint(room, item):
    """(u0, u1, v0, v1) of a deck item on the deck. A locker: its place after the damage."""
    if item.kind == "equipment_moved":
        lo, hi = moved_locker(room, item).bounds
        return (float(lo[0]), float(hi[0]), float(lo[1]), float(hi[1]))
    if item.kind == "equipment_missing":
        return locker_rect(room)
    return item.rect()


def _check_options(label, item):
    errors = []
    allowed = KIND_OPTIONS.get(item.kind, {})
    for key, value in item.options.items():
        if key not in allowed:
            errors.append(f"{label}: the option {key} is not valid for {item.kind}.")
        elif key in OPTION_CHOICES and value not in OPTION_CHOICES[key]:
            errors.append(f"{label}: the option {key} must be one of "
                          f"{', '.join(OPTION_CHOICES[key])}.")
        elif key not in OPTION_CHOICES and not isinstance(value, (int, float)):
            errors.append(f"{label}: the option {key} must be a number.")
    if item.material and item.material not in MATERIAL_NAMES:
        errors.append(f"{label}: the material must be one of {', '.join(MATERIAL_NAMES)}.")
    if errors:
        return errors
    ranges = {"waves": (1, 12), "waves_v": (1, 12), "count": (0, 500), "radius": (0.005, 0.2),
              "gap": (0.005, 0.2), "petals": (2, 4), "bend": (5, 85), "length": (0.0, 2.0),
              "yaw": (-360, 360), "dx": (-10, 10), "dy": (-10, 10)}
    for key, value in item.options.items():
        if key in ranges and not (ranges[key][0] <= value <= ranges[key][1]):
            errors.append(f"{label}: the option {key} must be {ranges[key][0]:g} to "
                          f"{ranges[key][1]:g}.")
    return errors


def validate_damage(room, items):
    errors = []
    for n, item in enumerate(items, 1):
        label = f"Damage {n} ({item.kind} on the {item.wall} wall)"
        if item.wall == "deck":
            label = f"Damage {n} ({item.kind} on the deck)"
        if item.kind not in KINDS or item.wall not in surface_names(room):
            errors.append(f"{label}: the type or the wall is not valid.")
            if uses_plan_path(room) and item.kind in KINDS:
                errors.append(f"{label}: the walls of this room are "
                              f"{', '.join(surface_names(room))}.")
            continue
        if (item.kind in DECK_KINDS) != (item.wall == "deck"):
            errors.append(f"{label}: " + (f"{item.kind} is a deck kind. Use deck as the wall."
                                          if item.kind in DECK_KINDS else
                                          f"{item.kind} is a wall kind. Use one of "
                                          f"{', '.join(WALLS)} as the wall."))
            continue
        if item.width < 0.02 or item.height < 0.02:
            errors.append(f"{label}: the size must be 0.02 m or more.")
            continue
        option_errors = _check_options(label, item)
        if option_errors:
            errors += option_errors
            continue
        if item.kind in DEPTH_KINDS:
            low, high = (0.001, 0.02) if item.kind == "puddle" else (0.005, 0.5)
            if item.kind == "debris":
                high = 1.5
            if not (low <= item.depth <= high):
                errors.append(f"{label}: the depth must be {low:g} to {high:g} m.")
                continue
        if item.kind == "crack" and item.width < float(item.option("gap")):
            errors.append(f"{label}: the width must be the gap of the crack or more.")
            continue
        if item.kind == "bent_rib":
            if uses_plan_path(room):
                errors.append(f"{label}: a bent rib is only for the box room without flare.")
                continue
            if item.wall != "port":
                errors.append(f"{label}: the ribs are on the port wall.")
                continue
            index = nearest_rib_index(room, item.u)
            if index is None or abs(rib_positions(room)[index] - item.u) > 0.3:
                errors.append(f"{label}: no rib is within 0.3 m of u = {item.u:g}. "
                              f"The ribs are at x = "
                              f"{', '.join(f'{x:.2f}' for x in rib_positions(room)) or 'none'}.")
                continue
        if item.wall == "deck":
            if item.kind in ("equipment_missing", "equipment_moved"):
                if not room.locker or locker_info(room) is None:
                    errors.append(f"{label}: the room has no locker.")
                    continue
                cx, cy = locker_center_xy(room)
                if math.hypot(item.u - cx, item.v - cy) > 0.2:
                    errors.append(f"{label}: u and v must be the center of the locker "
                                  f"({cx:.2f}, {cy:.2f}).")
                    continue
            u0, u1, v0, v1 = deck_footprint(room, item)
            if uses_plan_path(room) or room.columns or room.steps or room.bulkheads:
                shapes = _need_shapely()
                footprint = shapes.box(u0, v0, u1, v1)
                if not shapes.Polygon(plan_points(room)).buffer(-0.03).contains(footprint):
                    errors.append(f"{label}: it does not fit on the deck. The deck has the shape "
                                  "of the plan of the room.")
                    continue
                skip = ("locker",) if item.kind in ("equipment_missing", "equipment_moved") else ()
                for name, shape in room_obstacles(room).items():
                    if name not in skip and shape.intersects(footprint):
                        errors.append(f"{label}: it overlaps the {name}.")
            elif (u0 < -room.length / 2 + 0.03 or u1 > room.length / 2 - 0.03 or
                    v0 < -room.width / 2 + 0.03 or v1 > room.width / 2 - 0.03):
                errors.append(f"{label}: it does not fit on the deck. The deck is "
                              f"{room.length:g} m (x) by {room.width:g} m (y). The center is the "
                              "origin.")
                continue
            if (item.kind in ("debris", "puddle") and room.locker and locker_info(room) is not None
                    and not uses_plan_path(room) and
                    _overlap((u0, u1, v0, v1), locker_rect(room))):
                errors.append(f"{label}: it overlaps the locker.")
            for m, other in enumerate(items[:n - 1], 1):
                if other.wall == "deck" and _overlap((u0, u1, v0, v1), deck_footprint(room, other)):
                    errors.append(f"{label}: it overlaps damage {m}.")
            continue
        u_half = wall_half_length(room, item.wall)
        u0, u1, v0, v1 = item.rect()
        if u0 < -u_half or u1 > u_half or v0 < 0 or v1 > room.height:
            errors.append(f"{label}: it does not fit in the wall. The wall is "
                          f"{2 * u_half:g} m long and {room.height:g} m high. "
                          f"The position along the wall is from {-u_half:g} to "
                          f"{u_half:g} m.")
            continue
        if item.wall == "aft" and room.hatch and _overlap(item.rect(), hatch_rect(room)):
            errors.append(f"{label}: it overlaps the hatch.")
        my_key, my_rect = wall_rect_key(room, item.wall, item.rect())
        for door in room.doors:
            door_key, door_box = wall_rect_key(room, door[0], door_rect(door))
            if door_key == my_key and _overlap(my_rect, door_box):
                errors.append(f"{label}: it overlaps a door.")
        for m, other in enumerate(items[:n - 1], 1):
            if other.wall == "deck" or other.wall not in surface_names(room):
                continue
            other_key, other_rect = wall_rect_key(room, other.wall, other.rect())
            if other_key == my_key and _overlap(my_rect, other_rect):
                errors.append(f"{label}: it overlaps damage {m}.")
    return errors


def damage_warnings(room, items):
    warnings = []
    for n, item in enumerate(items, 1):
        label = f"Damage {n} ({item.kind} on the {item.wall} wall)"
        if item.wall == "deck":
            label = f"Damage {n} ({item.kind} on the deck)"
        if min(item.width, item.height) < SMALL_DAMAGE_M and item.kind not in ("crack",):
            warnings.append(f"{label}: it is smaller than {SMALL_DAMAGE_M * 100:g} cm. "
                            "It gets very few LiDAR points at 3 m range.")
        if item.wall == "port" and item.kind != "bent_rib" and not uses_plan_path(room):
            u0, u1 = item.rect()[:2]
            if any(u0 - 0.025 < x < u1 + 0.025 for x in rib_positions(room)):
                warnings.append(f"{label}: a stiffener rib crosses it.")
        if item.kind == "crack" and float(item.option("gap")) < 0.05:
            warnings.append(f"{label}: the slot is narrower than 5 cm. Stage 5 and Stage 6 "
                            "may not find it.")
        if item.kind == "puddle":
            warnings.append(f"{label}: water is almost flat ({item.depth * 1000:g} mm). The "
                            "shape does not show in a difference of the scans. Only the "
                            "material (dropouts, multipath) shows.")
        if item.kind == "pitting" and item.depth < 0.02:
            warnings.append(f"{label}: the pits are shallower than 2 cm. M3C2 may not find them.")
    return warnings


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def export_usd(mesh, path):
    try:
        from pxr import Usd, UsdGeom, Gf
    except ImportError:
        sys.exit("ERROR: The usda format needs usd-core. Run: python -m pip install usd-core")
    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    UsdGeom.Xform.Define(stage, "/Compartment")
    usd_mesh = UsdGeom.Mesh.Define(stage, "/Compartment/Hull")
    usd_mesh.GetPointsAttr().Set([Gf.Vec3f(*map(float, p)) for p in mesh.vertices])
    usd_mesh.GetFaceVertexCountsAttr().Set([3] * len(mesh.faces))
    usd_mesh.GetFaceVertexIndicesAttr().Set([int(i) for i in np.asarray(mesh.faces).flatten()])
    usd_mesh.GetSubdivisionSchemeAttr().Set("none")
    stage.GetRootLayer().Save()


def export_mesh(mesh, path, fmt):
    if fmt == "usda":
        export_usd(mesh, path)
    else:
        mesh.export(str(path))


def output_paths(out_dir, fmt, with_damage):
    paths = {"baseline": out_dir / f"baseline.{fmt}",
             "compartment": out_dir / "compartment.json",
             "waypoints": out_dir / "waypoints.csv"}
    paths["baseline_faces"] = face_data_path(paths["baseline"])
    paths["materials"] = out_dir / "materials.json"
    if with_damage:
        paths["damaged"] = out_dir / f"damaged.{fmt}"
        paths["damage"] = out_dir / "damage.json"
        paths["damaged_faces"] = face_data_path(paths["damaged"])
    return paths


def _effective_options(item):
    options = dict(KIND_OPTIONS.get(item.kind, {}))
    options.update(item.options)
    return options


def damage_record(room, item, number):
    if item.wall == "deck":
        return _deck_record(room, item, number)
    if uses_plan_path(room):
        edge, flip = plan_wall_key(room, item.wall)
        matrix = edge_frame(room, plan_geometry(room), edge)
        center = list(matrix @ np.array([1.0, flip * item.u, item.v, 1.0]))[:3]
        normal = [float(-c) for c in matrix[:3, 0]]
    else:
        f = wall_frame(room, item.wall)
        center = [0.0] * 3
        center[f["n_axis"]], center[f["u_axis"]], center[2] = f["n_in"], item.u, item.v
        normal = [0.0] * 3
        normal[f["n_axis"]] = -float(f["out"])
    record = {
        "id": number, "kind": item.kind, "wall": item.wall,
        "u": item.u, "v": item.v, "width": item.width, "height": item.height,
        "depth": item.depth if item.kind != "hole" else None,
        "area_m2": round(item.width * item.height, 6),
        "center_on_inner_face_xyz_m": [round(c, 6) for c in center],
        "wall_normal_into_room": [round(float(c), 6) for c in normal] if uses_plan_path(room) else normal,
    }
    _add_new_keys(record, item)                 # the same keys for every kind (also hole, dent, raised)
    return record


def _add_new_keys(record, item):
    """The keys that only the new kinds (or an item with options) have."""
    if item.kind not in OLD_KINDS:
        record["depth"] = item.depth if item.kind in DEPTH_KINDS else None
    record["options"] = _effective_options(item)
    record["material"] = item.material or None
    if item.kind in EXPECTED_STAGE6:
        expected, accepted = EXPECTED_STAGE6[item.kind]
        record["expected_stage6_type"] = expected
        record["acceptable_stage6_types"] = list(accepted)
        record["detectable_in_geometry"] = _detectable(item)


def _detectable(item):
    """False if the damage is too small or too flat for a difference of the scans."""
    if item.kind == "puddle":
        return False
    if item.kind == "crack":
        return float(item.option("gap")) >= 0.05
    if item.kind in ("pitting", "bent_rib", "buckle"):
        return item.depth >= 0.02
    return True


def _deck_record(room, item, number):
    if item.kind in ("equipment_missing", "equipment_moved"):
        cx, cy = locker_center_xy(room)
        size_z = locker_info(room)[0].bounds[1][2]
        old_center = [cx, cy, size_z / 2]
        if item.kind == "equipment_moved":
            new_center = [cx + float(item.option("dx")), cy + float(item.option("dy")), size_z / 2]
        else:
            new_center = old_center
        top = size_z
    else:
        new_center = [item.u, item.v, item.depth / 2]
        old_center = None
        top = item.depth
    record = {
        "id": number, "kind": item.kind, "wall": "deck",
        "u": item.u, "v": item.v,
        "width": item.width, "height": item.height,
        "depth": item.depth if item.kind in DEPTH_KINDS else None,
        "area_m2": round(item.width * item.height, 6),
        "center_on_inner_face_xyz_m": [round(new_center[0], 6), round(new_center[1], 6), 0.0],
        "center_xyz_m": [round(c, 6) for c in new_center],
        "top_above_deck_m": round(top, 6),
        "wall_normal_into_room": [0.0, 0.0, 1.0],
    }
    _add_new_keys(record, item)
    if item.kind == "debris":
        pieces = debris_pieces(item)
        if len(pieces) > 1:             # each piece is its own site for the scorer
            record["extra_sites"] = pieces
            record["pieces_scored_separately"] = True
    if item.kind == "equipment_moved":
        expected, accepted = ("unmatched", ("unmatched", "removed", "hole"))
        record["extra_sites"] = [{
            "label": "old position of the locker", "center_xyz_m": [round(c, 6) for c in old_center],
            "width": LOCKER_FOOTPRINT[0], "height": LOCKER_FOOTPRINT[1], "depth": round(top, 6),
            "expected_stage6_type": expected, "acceptable_stage6_types": list(accepted)}]
    return record


PIECE_MIN_TOP_M = 0.02      # a piece lower than this is too flat for a difference of the scans
PIECE_MIN_SIDE_M = 0.05     # a piece with a shorter side than this is too small for Stage 6


def debris_pieces(item):
    """The pieces of a debris item as scoring sites: the box of each piece (center, footprint,
    height). A piece that is too low or too small is "optional" (detectable_in_geometry false).
    One piece (one box or one pipe) gives an empty list: the item itself is the site."""
    meshes = debris_meshes(item)
    if len(meshes) < 2:
        return []
    expected, accepted = EXPECTED_STAGE6["debris"]
    pieces = []
    for number, mesh in enumerate(meshes, 1):
        low, high = np.asarray(mesh.bounds[0], float), np.asarray(mesh.bounds[1], float)
        width, height, top = float(high[0] - low[0]), float(high[1] - low[1]), float(high[2])
        center = (low + high) / 2.0
        pieces.append({
            "label": f"piece {number}",
            "center_xyz_m": [round(float(c), 6) for c in center],
            "width": round(width, 6), "height": round(height, 6), "depth": round(top, 6),
            "expected_stage6_type": expected, "acceptable_stage6_types": list(accepted),
            "detectable_in_geometry": bool(top >= PIECE_MIN_TOP_M
                                           and min(width, height) >= PIECE_MIN_SIDE_M)})
    return pieces


def damage_dict(item):
    """The item for compartment.json. The new keys are in it only when they are used."""
    data = asdict(item)
    if not item.options:
        data.pop("options")
    if not item.material:
        data.pop("material")
    return data


# ---------------------------------------------------------------------------
# Interactive mode
# ---------------------------------------------------------------------------

def _ask(question, default=None):
    suffix = f" [{default}]" if default not in (None, "") else ""
    try:
        answer = input(f"{question}{suffix}: ").strip()
    except EOFError:
        sys.exit("\nERROR: No input is available. Give the options on the command line.")
    if answer:
        return answer
    return "" if default is None else str(default)


def _ask_yes_no(question, default=True):
    hint = "Y/n" if default else "y/N"
    while True:
        answer = _ask(f"{question} [{hint}]").lower()
        if not answer:
            return default
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("  Type y or n.")


def _ask_number(question, default, cast=float, minimum=None, maximum=None):
    while True:
        text = _ask(question, default)
        try:
            value = cast(text)
        except ValueError:
            print("  Type a number.")
            continue
        if minimum is not None and value < minimum:
            print(f"  The value must be {minimum:g} or more.")
            continue
        if maximum is not None and value > maximum:
            print(f"  The value must be {maximum:g} or less.")
            continue
        return value


def _ask_choice(question, choices, default, labels=None):
    """Shows a numbered list. The answer is the number.
    The name of a choice is also accepted, in any case. The first letters are enough if they
    are unique. An empty answer gives the default."""
    choices = list(choices)
    print(question)
    wide = max(len(choice) for choice in choices)
    for number, choice in enumerate(choices, 1):
        note = f"   {labels[choice]}" if labels and choice in labels else ""
        print(f"  {number:>2}  {choice:<{wide}}{note}".rstrip())
    default_number = choices.index(default) + 1
    while True:
        text = _ask(f"Choose 1 to {len(choices)}", default_number).strip()
        if text.isdigit():
            if 1 <= int(text) <= len(choices):
                return choices[int(text) - 1]
        else:
            low = text.lower()
            matches = ([c for c in choices if c.lower() == low]
                       or [c for c in choices if c.lower().startswith(low)])
            if len(matches) == 1:
                return matches[0]
        print(f"  Type a number from 1 to {len(choices)}.")


def _quote(text):
    text = str(text)
    return f'"{text}"' if " " in text else text


def build_command_text(args):
    if getattr(args, "baseline", None):
        parts = ["python", "make_demo_compartment.py", "--baseline", _quote(args.baseline),
                 "--output", _quote(args.output)]
        for item in args.damage_items:
            parts += ["--damage", damage_text(item)]
        return " ".join(parts)
    parts = ["python", "make_demo_compartment.py", "--output", _quote(args.output),
             "--length", f"{args.length:g}", "--width", f"{args.width:g}",
             "--height", f"{args.height:g}", "--ribs", str(args.ribs)]
    if abs(args.thickness - 0.02) > 1e-9:
        parts += ["--thickness", f"{args.thickness:g}"]
    if not args.pipe:
        parts.append("--no-pipe")
    if not args.locker:
        parts.append("--no-locker")
    if args.hatch:
        parts += ["--hatch", "--hatch-width", f"{args.hatch_width:g}",
                  "--hatch-height", f"{args.hatch_height:g}"]
        if getattr(args, "hatch_wall", None):
            parts += ["--hatch-wall", args.hatch_wall]
    if getattr(args, "plan", "rect") != "rect":
        parts += ["--plan", args.plan]
    if getattr(args, "polygon", None):
        parts.append(f"--polygon={_quote(args.polygon)}")
    if getattr(args, "notch", None):
        parts += ["--notch", f"{args.notch[0]:g}", f"{args.notch[1]:g}"]
    if getattr(args, "flare", 0.0):
        parts += ["--flare", f"{args.flare:g}"]
    for option, key in (("--column", "column"), ("--deck-step", "deck_step"),
                        ("--bulkhead", "bulkhead"), ("--door", "door")):
        for text in getattr(args, key, []):
            parts.append(f"{option}={_quote(text)}")      # "=" is needed for a negative first number
    for item in args.damage_items:
        parts += ["--damage", damage_text(item)]
    if getattr(args, "path", "simple") != "simple":
        parts += ["--path", args.path]
        if args.path_seed:
            parts += ["--path-seed", str(args.path_seed)]
        if abs(args.path_clearance - 0.7) > 1e-9:
            parts += ["--path-clearance", f"{args.path_clearance:g}"]
        if abs(args.path_range - 12.0) > 1e-9:
            parts += ["--path-range", f"{args.path_range:g}"]
        if abs(args.lane_spacing - 1.5) > 1e-9:
            parts += ["--lane-spacing", f"{args.lane_spacing:g}"]
        if args.path_start:
            parts += ["--path-start", f"{args.path_start[0]:g}", f"{args.path_start[1]:g}"]
    if getattr(args, "materials", "none") != "none":
        parts += ["--materials", args.materials]
    for text in getattr(args, "material", []):
        parts += ["--material", text]
    parts += ["--format", args.format]
    return " ".join(parts)


def _existing_outputs(args):
    paths = output_paths(Path(args.output), args.format, bool(args.damage_items))
    return [p for p in paths.values() if p.exists()]


def _ask_output_folder(args, default="compartment"):
    while True:
        args.output = str(Path(_ask("Output folder", default).strip("\"'")).expanduser())
        taken = _existing_outputs(args)
        if not taken:
            return args.output
        print(f"  {taken[0]} already exists. Choose a new folder.")


def _locker_available(room):
    return bool(room.locker) and locker_info(room) is not None


def _kinds_for_room(room):
    """The damage types that this room can have."""
    kinds = []
    for kind in KINDS:
        if kind == "bent_rib" and (uses_plan_path(room) or room.ribs < 1):
            continue
        if kind in ("equipment_missing", "equipment_moved") and not _locker_available(room):
            continue
        kinds.append(kind)
    return kinds


def _say(text, indent=2):
    """Prints text in lines of 88 characters or less, with an indent."""
    print(textwrap.fill(text, width=88, initial_indent=" " * indent, subsequent_indent=" " * indent))


def _allowed_text(spec):
    """What the user can enter for a number option."""
    low, high, unit = spec.get("min"), spec.get("max"), spec.get("unit", "")
    text = "a whole number" if spec["cast"] is int else "a number"
    if low is not None and high is not None:
        text += f" from {low:g} to {high:g}"
    elif low is not None:
        text += f", {low:g} or more"
    return text + (f" ({unit})" if unit else "")


def _value_text(value, spec):
    unit = spec.get("unit", "")
    return f"{value:g}" + (f" {unit}" if unit else "") if isinstance(value, (int, float)) else str(value)


def _read_number_option(spec, default):
    while True:
        text = _ask("  " + spec["short"], f"{default:g}").strip()
        try:
            value = float(text)
            if spec["cast"] is int and not value.is_integer():
                raise ValueError
            value = spec["cast"](value)
        except ValueError:
            print(f"  Not valid. You can enter: {_allowed_text(spec)}.")
            continue
        if (spec.get("min") is not None and value < spec["min"]) or \
                (spec.get("max") is not None and value > spec["max"]):
            print(f"  Not valid. You can enter: {_allowed_text(spec)}.")
            continue
        return value


def _ask_option(spec, default, number=None, total=None, key=""):
    """One option: a heading, what it does, what you can enter, the default, and the question."""
    if number is not None:
        print(f"\nOption {number} of {total}: {key}  ({spec['short']})")
    _say(spec["text"])
    if "choices" in spec:
        print(f"  Default: {default} (press Enter to keep it)")
        return _ask_choice("  " + spec["short"] + ":", spec["choices"], default, spec.get("labels"))
    print(f"  You can enter: {_allowed_text(spec)}")
    print(f"  Default: {_value_text(default, spec)} (press Enter to keep it)")
    return _read_number_option(spec, default)


def _ask_material(number=None, total=None):
    if number is not None:
        print(f"\nOption {number} of {total}: material  (Material of the damage)")
    _say("The material changes how the surface returns the LiDAR pulses (reflectance, dropouts, "
         "noise). The scan script reads it from materials.json. auto = no special material "
         "(a puddle gets wet_surface).")
    print("  Default: auto (press Enter to keep it)")
    labels = {"auto": "no special material"}
    choice = _ask_choice("  Material:", ["auto"] + MATERIAL_NAMES, "auto", labels)
    return "" if choice == "auto" else choice


def _applies(spec, kind, options):
    condition = spec.get("only_if")
    if not condition:
        return True
    allowed = condition[1] if isinstance(condition[1], tuple) else (condition[1],)
    return options.get(condition[0], KIND_OPTIONS[kind][condition[0]]) in allowed


def _show_option_overview(kind, specs):
    print(f"\nOptions of {kind}. Each option has a default. You can change some of them and keep "
          "the others.")
    width = max([len(key) for key in specs] + [8])
    for number, (key, spec) in enumerate(specs.items(), 1):
        note = "  (only for some shapes)" if spec.get("only_if") else ""
        print(f"  {number}  {key:<{width}}  {spec['short']:<24} default {_value_text(KIND_OPTIONS[kind][key], spec)}{note}")
    print(f"  {len(specs) + 1}  {'material':<{width}}  {'Material of the damage':<24} default auto")


def _ask_options(kind):
    """Asks the options of a damage type one by one. Returns (options, material).
    Only the values that are not the default are in options."""
    specs = OPTION_HELP.get(kind, {})
    _show_option_overview(kind, specs)
    if not _ask_yes_no(f"Change any of the options of {kind}?", False):
        return {}, ""
    options = {}
    total = len(specs) + 1
    for number, (key, spec) in enumerate(specs.items(), 1):
        if not _applies(spec, kind, options):
            continue
        default = KIND_OPTIONS[kind][key]
        value = _ask_option(spec, default, number, total, key)
        if value != default:
            options[key] = value
    material = _ask_material(total, total)
    changed = [f"{key}={_number_text(value)}" for key, value in options.items()]
    if material:
        changed.append(f"material={material}")
    print("\n  Changed: " + (", ".join(changed) if changed else "nothing")
          + ". The other options keep the default.")
    return options, material


def _ask_damage_item(room, existing):
    while True:
        kind = _ask_choice("Damage type:", _kinds_for_room(room), "hole", KIND_LABELS)
        print()
        for line in KIND_HELP[kind]:
            print("  " + line)
        print()
        if kind in DECK_KINDS:
            item = _ask_deck_item(room, kind)
        else:
            item = _ask_wall_item(room, kind)
        options, material = _ask_options(kind)
        if options or material:
            item = Damage(item.kind, item.wall, item.u, item.v, item.width, item.height,
                          item.depth, options, material)
        errors = validate_damage(room, existing + [item])
        if errors:
            for text in errors:
                print(f"  {text}")
            print("  Enter this damage again.")
            continue
        return item


def _ask_depth(kind, default=None):
    text, low, high = DEPTH_PROMPT[kind]
    return _ask_number(text, DEFAULT_DEPTH[kind] if default is None else default,
                       minimum=low, maximum=high)


def _ask_deck_item(room, kind):
    if kind in ("equipment_missing", "equipment_moved"):
        cx, cy = locker_center_xy(room)
        print(f"  The locker is at x = {cx:.2f}, y = {cy:.2f}. The script uses these values.")
        x0, x1, y0, y1 = locker_rect(room)
        return Damage(kind, "deck", round(cx, 3), round(cy, 3),
                      round(x1 - x0, 3), round(y1 - y0, 3), 0.0)
    print("  The deck is the floor. x is along the room, y is across it. 0 is the middle of "
          "the room.")
    size = KIND_SIZE.get(kind, (0.4, 0.4))
    text = SIZE_PROMPT[kind]
    u = _ask_number("x of the center in meters", 0.0, minimum=-room.length / 2, maximum=room.length / 2)
    v = _ask_number("y of the center in meters", 0.0, minimum=-room.width / 2, maximum=room.width / 2)
    width = _ask_number(text[0] + " in meters", size[0], minimum=0.02)
    height = _ask_number(text[1] + " in meters", size[1], minimum=0.02)
    return Damage(kind, "deck", u, v, width, height, _ask_depth(kind))


def _ask_wall_item(room, kind):
    text = SIZE_PROMPT[kind]
    size = KIND_SIZE.get(kind, (0.4, 0.4))
    if kind == "bent_rib":
        ribs = rib_positions(room)
        labels = {str(i): f"at x = {x:.2f}" for i, x in enumerate(ribs, 1)}
        number = _ask_choice("Rib to bend (the ribs are on the port wall):",
                             [str(i) for i in range(1, len(ribs) + 1)], "1", labels)
        wall, u, width = "port", ribs[int(number) - 1], 0.1
    elif is_free_plan(room):
        names, labels = _wall_menu(room)
        wall = _ask_choice("Wall:", names, wall_facing(room, 1.0, 0.0), labels)
        half = wall_half_length(room, wall)
        u = _ask_number(f"Position along the wall: the distance of the center from the middle of "
                        f"the wall in meters ({-half:g} to {half:g}). The numbers grow "
                        "counter-clockwise, seen from above", 0.0, minimum=-half, maximum=half)
    else:
        wall = _ask_choice("Wall:", WALLS, "fwd", WALL_LABELS)
        f = wall_frame(room, wall)
        axis = "y" if f["u_axis"] == 1 else "x"
        u = _ask_number(f"Position along the wall: the {axis} value of the center in meters "
                        f"({-f['u_half']:g} to {f['u_half']:g}, 0 is the middle)", 0.0,
                        minimum=-f["u_half"], maximum=f["u_half"])
    v = _ask_number("Height of the center above the deck in meters", round(room.height / 2, 2),
                    minimum=0.0, maximum=room.height)
    if kind != "bent_rib":
        width = _ask_number(text[0] + " in meters", size[0], minimum=0.02)
    height = _ask_number(text[1] + " in meters", size[1], minimum=0.02)
    depth = _ask_depth(kind) if kind in DEPTH_KINDS else 0.0
    return Damage(kind, wall, u, v, width, height, depth)


def _probe_room(args):
    """The room of the answers so far, without a hatch. It is used to list the walls."""
    probe = argparse.Namespace(**vars(args))
    probe.hatch = False
    return room_from_args(probe, quiet=True)


def _wall_menu(room):
    """(names, labels) for a menu of the walls of a room with its own plan."""
    walls = free_plan_walls(room)
    return ([name for name, _length, _facing in walls],
            {name: f"{length:.2f} m long, faces {facing}" for name, length, facing in walls})


def _ask_hatch_wall(args):
    names, labels = _wall_menu(_probe_room(args))
    default = wall_facing(_probe_room(args), -1.0, 0.0)
    return _ask_choice("Wall for the hatch. It is at the middle of the wall:", names, default, labels)


def _ask_damage(args, room, required=False):
    print("\nDamage. The damaged mesh is the same room with the damage in it.")
    print("For each damage you choose a type, the place, the size, and then the options that are")
    print("special for the type. The value in square brackets is the default. Press Enter to use it.")
    if is_free_plan(room):
        print("The walls are w0, w1, ... counter-clockwise, seen from above. "
              "The wall menu shows the length and the direction of each wall. "
              "Some kinds are on the deck.")
    else:
        print("Walls: fwd is at +x, aft is at -x, stbd is at +y, port is at -y. "
              "Some kinds are on the deck.")
    if not required and not _ask_yes_no("Make a damaged mesh too?"):
        return []
    if not is_free_plan(room) and _ask_yes_no(
            "Use the demo damage (one hole in the fwd wall and one raised marker "
            "on the stbd wall)?", False):
        items = [Damage(**asdict(d)) for d in DEMO_DAMAGE]
        errors = validate_damage(room, items)
        if not errors:
            return items
        print("  The demo damage does not fit in this room:")
        for text in errors:
            print(f"  {text}")
    items = []
    while True:
        item = _ask_damage_item(room, items)
        items.append(item)
        print(f"  Added damage {len(items)}: {damage_text(item)}")
        for text in damage_warnings(room, items):
            if text.startswith(f"Damage {len(items)} "):
                print(f"  WARNING: {text}")
        if not _ask_yes_no("Add another damage?", False):
            return items


def _ask_start(args):
    """Asks if the room is new or comes from a baseline folder. Sets args.baseline if it does."""
    if args.baseline or args.length is not None or args.width is not None or args.polygon:
        return
    choice = _ask_choice("Start from:", ("new", "baseline"), "new",
                         {"new": "make a new room",
                          "baseline": "load a baseline that I made before, and make another "
                                      "damage version of it"})
    if choice == "new":
        return
    while True:
        folder = _ask("Folder of the baseline (the output folder of an earlier run, with "
                      "compartment.json)").strip("\"'")
        if not folder:
            continue
        try:
            args.baseline_info = load_baseline(folder)
        except BaselineError as error:
            print(f"  {error}")
            continue
        args.baseline = str(args.baseline_info["folder"])
        return


def _next_free_folder(folder):
    """A new folder name next to the baseline: NAME_damage2, NAME_damage3, ..."""
    number = 2
    while (folder.parent / f"{folder.name}_damage{number}").exists():
        number += 1
    return str(folder.parent / f"{folder.name}_damage{number}")


def run_interactive_baseline(args):
    info = getattr(args, "baseline_info", None) or prepare_baseline(args)
    room = info["room"]
    given = _baseline_conflicts(args, info)
    if given:
        sys.exit("ERROR: " + ", ".join(given) + " cannot be used with --baseline.")
    args.format, args.materials, args.material = info["format"], info["materials"], list(info["material"])
    print(f"\nBaseline: {info['folder']}")
    print(f"  Room: {baseline_room_text(room)}")
    print("  The new folder gets a copy of the baseline and of the waypoints. "
          "Only the damage is new.")
    if args.demo_damage or args.damage or args.damage_file:
        args.damage_items = collect_damage(args)
        errors = validate_damage(room, args.damage_items)
        if errors:
            sys.exit("ERROR: " + " ".join(errors))
    else:
        args.damage_items = _ask_damage(args, room, required=True)
    if not args.output:
        args.output = _ask_output_folder(args, _next_free_folder(info["folder"]))
    else:
        taken = _existing_outputs(args)
        if taken:
            sys.exit(f"ERROR: {taken[0]} already exists. Choose a new --output.")
    print("\nSettings:")
    print(f"  Baseline:   {info['folder']}")
    for n, item in enumerate(args.damage_items, 1):
        print(f"  Damage {n}:   {damage_text(item)}")
    print(f"  Output:     {args.output}   Format: {args.format}")
    print("\nThe same run as one command:")
    print("  " + build_command_text(args) + "\n")
    if not _ask_yes_no("Make the new damaged mesh?"):
        sys.exit("Stopped. No mesh was made.")


def run_interactive(args):
    print("Compartment mesh maker - setup. Press Ctrl+C to stop.\n")
    _ask_start(args)
    if args.baseline:
        run_interactive_baseline(args)
        return
    print("The room is a box. x is the long side, y is the short side, z is up.")
    print("The center of the deck is the origin. Sizes are in meters.\n")

    if args.length is None:
        args.length = _ask_number("Room length (x)", 6.0, minimum=MIN_LENGTH, maximum=MAX_SIZE)
    if args.width is None:
        args.width = _ask_number("Room width (y)", 4.0, minimum=MIN_WIDTH, maximum=MAX_SIZE)
    if args.height is None:
        args.height = _ask_number("Room height (z)", 2.5, minimum=MIN_HEIGHT, maximum=8.0)
    if args.plan == "rect" and not args.polygon:
        args.plan = _ask_choice("Room plan. For L, T, U and ellipse the length and width are "
                                "the box around the room:", PLAN_NAMES, "rect", PLAN_LABELS)
    if args.ribs is None:
        args.ribs = _ask_number("Stiffener ribs on the port wall (0 to 12)", 4, cast=int,
                                minimum=0, maximum=12)
    if args.pipe is None:
        args.pipe = _ask_yes_no("Add a pipe along the overhead?")
    if args.locker is None:
        args.locker = _ask_yes_no("Add an equipment locker?")
    if args.hatch is None:
        if args.plan == "rect" and not args.polygon:
            args.hatch = _ask_yes_no("Add a hatch opening in the aft wall? "
                                     "(Rays through it hit nothing.)", False)
        else:
            args.hatch = _ask_yes_no("Add a hatch opening in a wall? "
                                     "(Rays through it hit nothing.)", False)

    format_given = args.format          # the format is asked later, if it is not given
    apply_defaults(args)
    args.format = format_given
    if args.hatch and args.hatch_wall is None and (args.plan != "rect" or args.polygon):
        args.hatch_wall = _ask_hatch_wall(args)
    room = room_from_args(args, quiet=True)
    errors = validate_room(room)
    if errors:
        sys.exit("ERROR: " + " ".join(errors))

    if args.demo_damage or args.damage or args.damage_file:
        args.damage_items = collect_damage(args)
        errors = validate_damage(room, args.damage_items)
        if errors:
            sys.exit("ERROR: " + " ".join(errors))
    else:
        args.damage_items = _ask_damage(args, room)

    if args.format is None:
        args.format = _ask_choice("\nFile format:", FORMATS, "ply")
    if not args.output:
        args.output = _ask_output_folder(args)
    else:
        taken = _existing_outputs(args)
        if taken:
            sys.exit(f"ERROR: {taken[0]} already exists. Choose a new --output.")

    print("\nSettings:")
    print(f"  Room:       {args.length:g} x {args.width:g} x {args.height:g} m")
    print(f"  Equipment:  {args.ribs} ribs, pipe {'yes' if args.pipe else 'no'}, "
          f"locker {'yes' if args.locker else 'no'}, hatch {'yes' if args.hatch else 'no'}")
    if args.damage_items:
        for n, item in enumerate(args.damage_items, 1):
            print(f"  Damage {n}:   {damage_text(item)}")
    else:
        print("  Damage:     none (only the baseline mesh)")
    print(f"  Output:     {args.output}   Format: {args.format}")
    print("\nThe same run as one command:")
    print("  " + build_command_text(args) + "\n")
    if not _ask_yes_no("Make the meshes?"):
        sys.exit("Stopped. No mesh was made.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def parse_args():
    p = argparse.ArgumentParser(
        description="Make a baseline compartment mesh and a damaged compartment mesh.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="See the top of this file for the full description.")
    p.add_argument("--output", help="Output folder. If missing, the script asks for it.")
    p.add_argument("--baseline", metavar="FOLDER",
                   help="The output folder of an earlier run (it has compartment.json). The script "
                        "keeps its room, copies the baseline files and the waypoints into --output, "
                        "and makes a new damaged mesh. The room options are not allowed with it. "
                        "Give the damage with --damage, --damage-file, or --demo-damage.")

    g = p.add_argument_group("room (meters)")
    g.add_argument("--length", type=float, help="Room length, x (default 6).")
    g.add_argument("--width", type=float, help="Room width, y (default 4).")
    g.add_argument("--height", type=float, help="Room height, z (default 2.5).")
    g.add_argument("--thickness", type=float, default=0.02, help="Wall thickness (default 0.02).")
    g.add_argument("--ribs", type=int, help="Stiffener ribs on the port wall (default 4).")
    g.add_argument("--pipe", action=argparse.BooleanOptionalAction, default=None,
                   help="Pipe along the overhead (default yes).")
    g.add_argument("--locker", action=argparse.BooleanOptionalAction, default=None,
                   help="Equipment locker (default yes).")
    g.add_argument("--hatch", action=argparse.BooleanOptionalAction, default=None,
                   help="Hatch opening in the aft wall (default no).")
    g.add_argument("--hatch-wall", metavar="WALL",
                   help="Wall of the hatch for the plans L, T, U, ellipse and --polygon, for "
                        "example w3 (default: the wall that faces -x). The plan rect has its "
                        "hatch in the aft wall.")
    g.add_argument("--hatch-width", type=float, default=0.8, help="Hatch width (default 0.8).")
    g.add_argument("--hatch-height", type=float, default=1.6, help="Hatch height (default 1.6).")

    g = p.add_argument_group("plan and extras (these need: pip install shapely mapbox-earcut)")
    g.add_argument("--plan", choices=PLAN_NAMES, default="rect",
                   help="Shape of the room. rect: a box (default). L, T, U, ellipse: the length "
                        "and the width are the box around the room. Walls are w0, w1, ... "
                        "counter-clockwise.")
    g.add_argument("--polygon", metavar="X,Y;X,Y;...",
                   help="A custom plan: the corners in meters. Use it instead of --plan.")
    g.add_argument("--notch", nargs=2, type=float, metavar=("A", "B"),
                   help="Size of the cut-out of the plans L, T and U in meters "
                        "(default 0.4 x length by 0.5 x width for L, 0.3 and 0.5 for T and U).")
    g.add_argument("--flare", type=float, default=0.0, metavar="DEGREES",
                   help="All walls lean outward at the top by this angle (0 to 30).")
    g.add_argument("--column", action="append", default=[], metavar="X,Y,RADIUS",
                   help="A round column from the deck to the overhead. Use it more than once. "
                        "If the first number is negative, write --column=-2,0,0.25")
    g.add_argument("--deck-step", action="append", default=[], metavar="X0,Y0,X1,Y1,HEIGHT",
                   help="A raised deck section. Use it more than once.")
    g.add_argument("--bulkhead", action="append", default=[], metavar="X0,Y0,X1,Y1",
                   help="An inner wall from deck to overhead. They are named b0, b1, ... Use it "
                        "more than once.")
    g.add_argument("--door", action="append", default=[], metavar="WALL,U,WIDTH,HEIGHT[,SILL]",
                   help="An opening in a wall or a bulkhead (for example fwd,0,0.9,1.9 or "
                        "b0,0,0.9,1.9). Sill default 0.1 m. Use it more than once.")

    g = p.add_argument_group("sensor path (waypoints.csv)")
    g.add_argument("--path", choices=PATH_STYLES, default="simple",
                   help="simple: a loop at a safe distance from the walls (default, the first "
                        "version). coverage: a closed tour that sees all walls, avoids the things "
                        "on the deck, goes through doors, and starts where there is structure in "
                        "front of the sensor. lawnmower: parallel lanes (SLAM does not like them).")
    g.add_argument("--path-seed", type=int, default=0,
                   help="Random seed of the planner. Another seed gives another tour.")
    g.add_argument("--path-clearance", type=float, default=0.7,
                   help="Distance of the path from walls and things in m (default 0.7).")
    g.add_argument("--path-range", type=float, default=12.0,
                   help="Range in m up to which a wall point counts as seen (default 12).")
    g.add_argument("--lane-spacing", type=float, default=1.5,
                   help="Distance between the lanes of the lawnmower path in m (default 1.5).")
    g.add_argument("--path-start", nargs=2, type=float, metavar=("X", "Y"),
                   help="Start the coverage tour near this place.")

    g = p.add_argument_group("damage")
    g.add_argument("--damage", action="append", default=[], metavar="TEXT",
                   help="type,wall,u,v,width,height[,depth][,key=value...]. Use it more than "
                        "once for more damage. Types: " + ", ".join(KINDS) + ". For a deck type "
                        "(" + ", ".join(DECK_KINDS) + ") the wall is deck, u is x, and v is y.")
    g.add_argument("--damage-file", help="JSON file of damage items (for example damage.json).")
    g.add_argument("--demo-damage", action="store_true",
                   help="One 0.4 x 0.4 m hole in the fwd wall and one raised marker on the stbd wall.")

    g = p.add_argument_group("materials")
    g.add_argument("--materials", choices=list(MATERIAL_PRESETS), default="none",
                   help="Material of each part. none: all parts have the material default "
                        "(default). ship: painted steel walls, rubber deck, bare steel pipe.")
    g.add_argument("--material", action="append", default=[], metavar="PART=MATERIAL",
                   help="Set the material of one part, for example wall_port=rusted_steel. "
                        "Parts: " + ", ".join(PART_NAMES[1:]) + ". Materials: "
                        + ", ".join(MATERIAL_NAMES) + ". Use it more than once.")

    g = p.add_argument_group("output")
    g.add_argument("--format", choices=FORMATS, help="Mesh file format (default ply).")

    g = p.add_argument_group("questions")
    g.add_argument("--interactive", action="store_true",
                   help="Ask for each item that is not on the command line.")
    g.add_argument("--no-prompt", action="store_true",
                   help="Never ask questions. Stop with an error if the output folder is missing.")
    return p.parse_args()


def apply_defaults(args):
    defaults = dict(length=6.0, width=4.0, height=2.5, ribs=4, pipe=True,
                    locker=True, hatch=False, format="ply")
    for key, value in defaults.items():
        if getattr(args, key) is None:
            setattr(args, key, value)


def _numbers(text, counts, what):
    try:
        values = [float(v) for v in text.replace(";", ",").split(",") if v.strip()]
    except ValueError:
        raise ValueError(f"{what} '{text}': use numbers.")
    if len(values) not in counts:
        raise ValueError(f"{what} '{text}': use {' or '.join(str(c) for c in counts)} numbers "
                         "with commas.")
    return tuple(values)


def parse_extras(args):
    """Columns, deck sections, bulkheads, doors and the polygon from the command line."""
    extras = {}
    extras["columns"] = tuple(_numbers(t, (3,), "--column") for t in args.column)
    extras["steps"] = tuple(_numbers(t, (5,), "--deck-step") for t in args.deck_step)
    extras["bulkheads"] = tuple(_numbers(t, (4,), "--bulkhead") for t in args.bulkhead)
    doors = []
    for text in args.door:
        parts = [t.strip() for t in text.split(",")]
        if len(parts) not in (4, 5):
            raise ValueError(f"--door '{text}': use WALL,U,WIDTH,HEIGHT[,SILL].")
        try:
            numbers = [float(t) for t in parts[1:]]
        except ValueError:
            raise ValueError(f"--door '{text}': U, WIDTH, HEIGHT and SILL must be numbers.")
        doors.append((parts[0].lower(), numbers[0], numbers[1], numbers[2],
                      numbers[3] if len(numbers) == 4 else HATCH_BOTTOM))
    extras["doors"] = tuple(doors)
    polygon = ()
    if args.polygon:
        pairs = [p.strip() for p in args.polygon.split(";") if p.strip()]
        try:
            polygon = tuple(tuple(float(v) for v in pair.replace(" ", ",").split(",") if v)
                            for pair in pairs)
        except ValueError:
            raise ValueError(f"--polygon '{args.polygon}': use X,Y;X,Y;X,Y with numbers.")
        if any(len(pair) != 2 for pair in polygon):
            raise ValueError(f"--polygon '{args.polygon}': each corner needs an x and a y.")
    extras["polygon"] = polygon
    return extras


def room_from_args(args, quiet=False):
    try:
        extras = parse_extras(args)
    except ValueError as error:
        sys.exit(f"ERROR: {error}")
    length, width = args.length, args.width
    if extras["polygon"]:
        xs, ys = zip(*extras["polygon"])
        length, width = max(xs) - min(xs), max(ys) - min(ys)
    room = Room(length=length, width=width, height=args.height,
                thickness=args.thickness, ribs=args.ribs, pipe=args.pipe,
                locker=args.locker, hatch=args.hatch,
                hatch_width=args.hatch_width, hatch_height=args.hatch_height,
                plan=args.plan, notch=tuple(args.notch or ()), flare=args.flare, **extras)
    hatch_wall = getattr(args, "hatch_wall", None)
    if room.hatch and is_free_plan(room):
        # A hatch in a room with its own plan is a door. The rest of the script handles doors.
        try:
            door = hatch_door(room, hatch_wall)
        except ValueError as error:
            sys.exit(f"ERROR: {error}")
        room = replace(room, hatch=False, doors=tuple(room.doors) + (door,))
        if not quiet:
            print(f"The hatch is in wall {door[0]} (an opening {room.hatch_width:g} m wide and "
                  f"{room.hatch_height:g} m high, at the middle of the wall).")
    elif hatch_wall and not is_free_plan(room):
        sys.exit("ERROR: --hatch-wall is only for the plans L, T, U, ellipse and --polygon. "
                 "The hatch of the plan rect is in the aft wall. Use --door for another wall.")
    return room


def collect_damage(args):
    items = []
    try:
        if args.demo_damage:
            items += [Damage(**asdict(d)) for d in DEMO_DAMAGE]
        if args.damage_file:
            items += load_damage_file(args.damage_file)
        for text in args.damage:
            items.append(parse_damage_text(text))
    except ValueError as error:
        sys.exit(f"ERROR: {error}")
    return items


# ---------------------------------------------------------------------------
# Load a baseline
# ---------------------------------------------------------------------------
# A baseline is the output folder of an earlier run. compartment.json has the room. The script
# builds the room again, checks that it is the same as baseline.<format>, and makes a new damaged
# mesh. The new folder gets copies of the baseline files and the waypoints.

class BaselineError(Exception):
    pass


def _tuplify(value):
    if isinstance(value, (list, tuple)):
        return tuple(_tuplify(v) for v in value)
    return value


def _same_mesh(a, b):
    """A check that two meshes are the same room (not a check of every vertex)."""
    if len(a.faces) != len(b.faces):
        return False
    if not np.allclose(a.bounds, b.bounds, atol=1e-4):
        return False
    if abs(float(a.area) - float(b.area)) > 1e-4 * max(float(a.area), 1.0):
        return False
    return bool(np.allclose(a.triangles_center.sum(axis=0), b.triangles_center.sum(axis=0), atol=1e-2))


def load_baseline(folder):
    """Reads the room from a baseline folder. Returns a dict with the room, the format, the
    material settings, and the folder. Raises BaselineError with a message for the user."""
    folder = Path(str(folder).strip().strip("\"'")).expanduser()
    if not folder.is_dir():
        raise BaselineError(f"{folder} is not a folder.")
    meta_path = folder / "compartment.json"
    if not meta_path.is_file():
        raise BaselineError(f"{folder} has no compartment.json. Choose the output folder of "
                            "make_demo_compartment.py.")
    try:
        with open(meta_path, "r", encoding="utf-8") as handle:
            meta = json.load(handle)
        data = meta["room"]
        names = {f.name for f in fields(Room)}
        room = Room(**{key: _tuplify(value) for key, value in data.items() if key in names})
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise BaselineError(f"Cannot read the room from {meta_path}: {error}")
    fmt = meta.get("format", "ply")
    if fmt not in FORMATS:
        raise BaselineError(f"{meta_path}: the format '{fmt}' is not known.")
    mesh_path = folder / f"baseline.{fmt}"
    if not mesh_path.is_file():
        raise BaselineError(f"{mesh_path} does not exist.")
    errors = validate_room(room)
    if errors:
        raise BaselineError("The room in compartment.json is not valid: " + " ".join(errors))
    command = str(meta.get("command", ""))
    found = re.findall(r"--materials\s+(\S+)", command)
    preset = found[-1] if found else "none"
    overrides = re.findall(r"--material\s+(\S+)", command)
    try:
        part_materials(preset, overrides)
    except ValueError as error:
        raise BaselineError(f"The material settings of the baseline are not valid: {error}")
    if fmt != "usda":
        try:
            rebuilt = trimesh.util.concatenate([m for m, _n, _d in build_room_parts(room)])
            loaded = trimesh.load(str(mesh_path), process=False, force="mesh")
        except Exception as error:
            raise BaselineError(f"Cannot compare the baseline mesh with the room: {error}")
        if not _same_mesh(rebuilt, loaded):
            raise BaselineError(
                f"The mesh {mesh_path} is not the room that compartment.json describes "
                f"({len(loaded.faces)} triangles in the file, {len(rebuilt.faces)} from the room). "
                "Was the mesh changed by hand, or made by another script? Make the room again with "
                "this script.")
    return {"folder": folder, "room": room, "format": fmt, "materials": preset,
            "material": overrides, "format_checked": fmt != "usda"}


def _baseline_conflicts(args, info):
    """The room options that cannot be used together with --baseline."""
    given = []
    for key, flag in (("length", "--length"), ("width", "--width"), ("height", "--height"),
                      ("ribs", "--ribs"), ("pipe", "--pipe"), ("locker", "--locker"),
                      ("hatch", "--hatch"), ("hatch_wall", "--hatch-wall"), ("polygon", "--polygon"),
                      ("notch", "--notch"), ("path_start", "--path-start")):
        if getattr(args, key) is not None:
            given.append(flag)
    for key, flag in (("column", "--column"), ("deck_step", "--deck-step"),
                      ("bulkhead", "--bulkhead"), ("door", "--door"), ("material", "--material")):
        if getattr(args, key):
            given.append(flag)
    for key, default, flag in (("plan", "rect", "--plan"), ("thickness", 0.02, "--thickness"),
                               ("flare", 0.0, "--flare"), ("path", "simple", "--path"),
                               ("hatch_width", 0.8, "--hatch-width"),
                               ("hatch_height", 1.6, "--hatch-height"),
                               ("materials", "none", "--materials")):
        if getattr(args, key) != default:
            given.append(flag)
    if args.format not in (None, info["format"]):
        given.append("--format")
    return given


def prepare_baseline(args):
    """Loads --baseline and sets the format and the materials from it. Exits with a message
    if something is wrong. Returns the info of load_baseline."""
    try:
        info = load_baseline(args.baseline)
    except BaselineError as error:
        sys.exit(f"ERROR: {error}")
    given = _baseline_conflicts(args, info)
    if given:
        sys.exit("ERROR: " + ", ".join(given) + " cannot be used with --baseline. The room, the "
                 "format, the materials, and the path come from the baseline. Only the damage "
                 "options and --output are for a new damage version.")
    args.format = info["format"]
    args.materials = info["materials"]
    args.material = list(info["material"])
    return info


def baseline_room_text(room):
    parts = [f"{room.length:g} x {room.width:g} x {room.height:g} m"]
    if room.plan != "rect" or room.polygon:
        parts.append("polygon plan" if room.polygon else f"plan {room.plan}")
    parts.append(f"{room.ribs} ribs, pipe {'yes' if room.pipe else 'no'}, "
                 f"locker {'yes' if room.locker else 'no'}")
    if room.hatch:
        parts.append("hatch")
    extras = [f"{len(v)} {name}" for name, v in (("column(s)", room.columns), ("deck step(s)", room.steps),
                                                 ("bulkhead(s)", room.bulkheads),
                                                 ("door(s) or hatch", room.doors)) if v]
    return ", ".join(parts + extras)


def main():
    args = parse_args()
    missing = not args.output
    if args.no_prompt:
        if missing:
            sys.exit("ERROR: --output is necessary when --no-prompt is set.")
    elif args.interactive or missing:
        if not args.interactive and not sys.stdin.isatty():
            sys.exit("ERROR: --output is necessary. Add it, or run the script in a "
                     "terminal to answer questions.")
        try:
            run_interactive(args)
        except KeyboardInterrupt:
            sys.exit("\nStopped. No mesh was made.")
    baseline_info = getattr(args, "baseline_info", None)
    if args.baseline and baseline_info is None:
        baseline_info = prepare_baseline(args)
    apply_defaults(args)
    if not hasattr(args, "damage_items"):
        args.damage_items = collect_damage(args)
    if baseline_info and not args.damage_items:
        sys.exit("ERROR: A new damage version needs damage. Add --damage, --damage-file, or "
                 "--demo-damage.")

    room = baseline_info["room"] if baseline_info else room_from_args(args)
    errors = validate_room(room) + validate_damage(room, args.damage_items)
    try:
        part_materials(args.materials, args.material)
    except ValueError as error:
        errors.append(str(error))
    if errors:
        sys.exit("ERROR:\n  " + "\n  ".join(errors))
    for text in damage_warnings(room, args.damage_items):
        print(f"WARNING: {text}")

    for text in room_warnings(room):
        print(f"WARNING: {text}")
    path_stats = None
    try:
        if baseline_info:
            loop = None                         # the waypoints of the baseline are copied
        elif args.path != "simple":
            loop, path_stats = plan_path(room, PathOptions(
                style=args.path, clearance=args.path_clearance, max_range=args.path_range,
                lane_spacing=args.lane_spacing, seed=args.path_seed,
                start=tuple(args.path_start or ())))
        else:
            loop = (plan_loop(room) if uses_plan_path(room) or room.columns or room.steps or
                    room.bulkheads else safe_loop(room))
    except ValueError as error:
        sys.exit(f"ERROR: {error}")

    out_dir = Path(args.output)
    paths = output_paths(out_dir, args.format, bool(args.damage_items))
    if path_stats is not None:
        paths["path_report"] = out_dir / "path_report.json"
    if baseline_info and (baseline_info["folder"] / "path_report.json").is_file():
        paths["path_report"] = out_dir / "path_report.json"
    taken = [str(p) for p in paths.values() if p.exists()]
    if taken:
        sys.exit("ERROR: These files already exist: " + ", ".join(taken) +
                 ". Choose a new --output or delete the files.")
    out_dir.mkdir(parents=True, exist_ok=True)

    materials = part_materials(args.materials, args.material)
    if baseline_info:
        source = baseline_info["folder"]
        shutil.copy2(source / f"baseline.{args.format}", paths["baseline"])
        faces_source = face_data_path(source / f"baseline.{args.format}")
        if faces_source.is_file():
            shutil.copy2(faces_source, paths["baseline_faces"])
        else:
            np.savez_compressed(paths["baseline_faces"], **face_data(build_room_parts(room), materials))
        write_materials_json(paths["materials"])
        print(f"Baseline: {paths['baseline']}  (copied from {source})")
        if not baseline_info["format_checked"]:
            print("  The baseline mesh is in the format usda. The script did not compare it with "
                  "the room.")
    else:
        baseline_parts = build_room_parts(room)
        baseline = trimesh.util.concatenate([mesh for mesh, _n, _d in baseline_parts])
        export_mesh(baseline, paths["baseline"], args.format)
        np.savez_compressed(paths["baseline_faces"], **face_data(baseline_parts, materials))
        write_materials_json(paths["materials"])
        print(f"Baseline: {paths['baseline']}  ({len(baseline.faces)} triangles)")
    if args.damage_items:
        damaged_parts = build_room_parts(room, args.damage_items)
        damaged = trimesh.util.concatenate([mesh for mesh, _n, _d in damaged_parts])
        export_mesh(damaged, paths["damaged"], args.format)
        np.savez_compressed(paths["damaged_faces"], **face_data(
            damaged_parts, materials, damage_material_table(args.damage_items, args.materials)))
        print(f"Damaged:  {paths['damaged']}  ({len(damaged.faces)} triangles)")
        with open(paths["damage"], "w", encoding="utf-8") as handle:
            json.dump([damage_record(room, d, n) for n, d in enumerate(args.damage_items, 1)],
                      handle, indent=2)
        print(f"Damage data: {paths['damage']}")
    else:
        print("No damage was set. Only the baseline mesh was made. "
              "Add --damage or --demo-damage for a damaged mesh.")

    if baseline_info:
        waypoints_source = baseline_info["folder"] / "waypoints.csv"
        if waypoints_source.is_file():
            shutil.copy2(waypoints_source, paths["waypoints"])
        else:
            with open(paths["waypoints"], "w", encoding="utf-8") as handle:
                handle.write("# x,y waypoints (meters, mesh frame). Same file for every scan of this room.\n")
                for x, y in (plan_loop(room) if uses_plan_path(room) or room.columns or room.steps
                             or room.bulkheads else safe_loop(room)):
                    handle.write(f"{x:.3f},{y:.3f}\n")
            print("  The baseline folder has no waypoints.csv. The script made a simple path.")
        if "path_report" in paths:
            shutil.copy2(baseline_info["folder"] / "path_report.json", paths["path_report"])
    else:
        with open(paths["waypoints"], "w", encoding="utf-8") as handle:
            handle.write("# x,y waypoints (meters, mesh frame). Same file for every scan of this room.\n")
            if path_stats is not None:
                handle.write(f"# Path: {path_stats['style']} (make_demo_compartment.py --path). "
                             f"Length {path_stats['length_m']:.1f} m, "
                             f"{100 * path_stats['coverage']:.1f} percent of the wall points seen.\n")
            for x, y in loop:
                handle.write(f"{x:.3f},{y:.3f}\n")
    record = {"script": "make_demo_compartment.py", "room": room_dict(room),
              "damage": [damage_dict(d) for d in args.damage_items],
              "format": args.format, "command": build_command_text(args)}
    if baseline_info:
        record["baseline_from"] = str(baseline_info["folder"])
    with open(paths["compartment"], "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2)
    print(f"Sensor path: {paths['waypoints']}")
    if baseline_info:
        print("  The waypoints are a copy of the waypoints of the baseline.")
    if path_stats is not None:
        with open(paths["path_report"], "w", encoding="utf-8") as handle:
            json.dump(path_stats, handle, indent=2)
        print(f"  {path_stats['style']} path: {path_stats['waypoints']} waypoints, "
              f"{path_stats['length_m']:.1f} m, {100 * path_stats['coverage']:.1f} percent of the wall "
              f"points seen, parallel share {100 * path_stats['parallel_fraction']:.0f} percent, "
              f"closure error {path_stats['closure_error_m']:.2f} m. Report: {paths['path_report']}")
        if not path_stats["inside_free_space"]:
            print("  WARNING: a part of the path is outside the free space.")
        if path_stats.get("start_structure_ahead") is False:
            print("  WARNING: no start with structure in front of the sensor was found.")

    def scan_command(mesh, name, seed, extra=""):
        return (f"python sim_lidar_from_mesh.py --mesh {_quote(mesh)} --output {name} "
                f"--waypoints {_quote(paths['waypoints'])} --seed {seed}{extra}")

    if baseline_info:
        print("\nNext: scan the damaged mesh with the same waypoint file as the baseline scan. "
              "If you scanned the baseline before, use that scan again.")
    else:
        print("\nNext: scan the meshes. Use the same waypoint file for both scans.")
    print("  " + scan_command(paths["baseline"], "sim_baseline", 1))
    if args.damage_items:
        print("  " + scan_command(paths["damaged"], "sim_damaged", 2,
                                  " --start-offset 0.15 -0.10 4"))

if __name__ == "__main__":
    main()
