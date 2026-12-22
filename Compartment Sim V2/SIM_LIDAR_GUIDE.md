# Simulated LiDAR Scan - Operator Guide

## 1. Purpose

This guide tells you how to make a simulated LiDAR scan. The script `sim_lidar_from_mesh.py` makes the scan. The script scans a mesh of a compartment. The script writes a ROS2 bag. Stage 1 of the pipeline reads this bag. The script `make_demo_compartment.py` makes the compartment meshes, the true damage data, and a sensor path.

Use the simulated scan to test the pipeline when the real sensor is not available.

These helper scripts do the other work:

| Script | Use |
| --- | --- |
| `sim_check_path.py` | Checks a sensor path before the scan. Finds places where SLAM can drift. |
| `sim_check_slam.py` | Runs KISS-ICP on a bag. Compares the SLAM poses with the true poses. |
| `sim_check_map.py` | Compares a SLAM map with the true mesh. |
| `sim_build_map.py` | Builds a map from the bag with the true poses. No SLAM. |
| `sim_score_stage6.py` | Compares the Stage 6 damage sites with the true damage. |
| `sim_fit_noise.py` | Finds the range noise of a real scan. Writes a noise file. |

> **Note:** Simulated data is not real sensor data.

## 2. Install the software

Use Python 3.11, 3.12, or 3.13.

1. Install the necessary packages:\
   python -m pip install numpy scipy open3d trimesh rosbags
2. Install `shapely` and `mapbox-earcut` if you use a room shape other than the box, or a room extra, or `--path coverage`:\
   python -m pip install shapely mapbox-earcut
3. Install `kiss-icp==1.2.3` if you use `sim_check_slam.py`.
4. Install `usd-core` only if you use USD files.
5. Install `plyfile` if you use `--write-ply`, `sim_build_map.py`, or `sim_fit_noise.py`.

## 3. Make the compartment meshes

Use the script `make_demo_compartment.py` if you do not have a compartment mesh. The script makes a baseline mesh and a damaged mesh. The two meshes are the same, except for the damage. The script also writes the true damage data and a sensor path.

### 3.1 Start the script with questions

1. Open a terminal in the folder that has the script.
2. Run this command:\
   python make\_demo\_compartment.py
3. Answer each question. The default answer is in square brackets. Press Enter to use it. When the script shows a numbered list, type the number of your choice. You can also type the name. A capital letter and a small letter are the same. The default answer for a list is a number.

The script asks these questions in this sequence:

| Question | Answer |
| --- | --- |
| Start from | Type 1 to make a new room, or 2 to load a baseline that you made before (section 3.8). Press Enter for a new room. The script does not ask this question if you give the room size on the command line. |
| Room length, width, and height | Type the sizes in meters. The script rejects sizes that are too small. |
| Room shape | Type 1 for `rect`, 2 for `L`, 3 for `T`, 4 for `U`, or 5 for `ellipse`. |
| Stiffener ribs on the port wall | Type a number from 0 to 12. |
| Pipe, locker, and hatch | Type `y` or `n` for each item. For a room that is not a box, the script also asks for the wall of the hatch. It shows a numbered list of the walls with the length and the direction of each wall. |
| Make a damaged mesh too? | Type `y` to add damage. |
| Use the demo damage? | Type `y` for one hole and one raised marker. Type `n` to enter your own damage. |
| Damage type, wall, position along the wall, center height, width, height, and depth | Answer for each damage item. After you choose the type, the script explains the type in 1 or 2 lines. Each question says what the value means for that type. The size questions have a default that fits the type. For `bent_rib`, you choose one of the ribs. For `equipment_missing` and `equipment_moved`, the script uses the place of the locker. Types that need a locker or ribs are not in the list when the room has none. The damage type and the wall are numbered lists. For a room that is not a box, the wall list shows `w0`, `w1`, and so on, with the length and the direction of each wall. The script does not offer the demo damage and `bent_rib` for such a room. The script checks each item at once. |
| Change any of the options of the type? | Before this question, the script shows a list of all options of the type with the default of each one. Press Enter or answer `n` to keep all defaults. Answer `y` to go through the options one by one (see "Options" below). |
| Add another damage? | Type `y` to add more damage items. |
| File format | Type 1 for `ply`, 2 for `obj`, 3 for `stl`, or 4 for `usda`. |
| Output folder | Type a new folder name. |

Before the script makes the meshes, it shows all settings. It also shows one command for the same run. Copy this command to make the same meshes again.

### 3.2 The box room

The default room is a box. The origin is the center of the deck.

| Axis | Direction | Walls |
| --- | --- | --- |
| x | Long side | The `fwd` wall is at +x. The `aft` wall is at -x. |
| y | Short side | The `stbd` wall is at +y. The `port` wall is at -y. |
| z | Up | The deck is at z = 0. The overhead is at z = height. |

The ribs, the pipe, and the locker are in the room by default. You can remove each one. The hatch is not in the room by default. You can add it.

| Item | Position |
| --- | --- |
| Stiffener ribs | On the port wall, with equal spacing. |
| Pipe | Along the overhead. |
| Equipment locker | At the aft wall, near the `stbd` wall. |
| Hatch | An opening in the aft wall. Rays that go through the hatch hit nothing. |

The minimum room size is 3.5 m by 3 m by 2 m. The maximum room size is 40 m.

### 3.3 Other room shapes

Use these options to make a room that is not a box. They need `shapely` and `mapbox-earcut`.

| Option | Effect |
| --- | --- |
| `--plan L`, `T`, `U`, or `ellipse` | Sets the shape of the room. The length and the width are the size of the box around the room. |
| `--polygon "X,Y;X,Y;..."` | A custom room. Give the corners in meters. Use it instead of `--plan`. |
| `--notch A B` | The size of the cut-out of the plans L, T, and U, in meters. |
| `--flare DEGREES` | All walls lean outward at the top. Use 0 to 30 degrees. |
| `--column X,Y,RADIUS` | A round column from the deck to the overhead. |
| `--deck-step X0,Y0,X1,Y1,HEIGHT` | A raised part of the deck. |
| `--bulkhead X0,Y0,X1,Y1` | An inner wall from the deck to the overhead. The names are `b0`, `b1`, and so on. |
| `--door WALL,U,WIDTH,HEIGHT[,SILL]` | An opening in a wall or in a bulkhead. The default sill is 0.1 m. |

You can use `--column`, `--deck-step`, `--bulkhead`, and `--door` more than one time.

> **Note:** If the first number of an option is negative, write the option with an equal sign. Example: `--column=-2,0,0.25`. Without the equal sign, the command line reader takes the number as a new option.

A room that is not a box has one wall for each edge of the plan. The edges go counter-clockwise. The walls are named `w0`, `w1`, and so on. Use these names in the damage text and in `--door`. For the plan `rect`, the old names also work: `port` is `w0`, `fwd` is `w1`, `stbd` is `w2`, and `aft` is `w3`.

On a wall `w<n>`, the position along the wall (u) is the distance from the middle of the edge. It is positive in the direction of the edge. A door at u = 0 is in the middle of the wall.

A room that is not a box has these items:

| Item | Position |
| --- | --- |
| Stiffener ribs | On the longest wall, with equal spacing. |
| Pipe | Along x, below the overhead, where a straight line of 1 m or more fits inside the plan. If no line fits, the room has no pipe. |
| Equipment locker | In the first convex corner of 90 degrees. If there is no such corner, the room has no locker. |
| Hatch | An opening in the wall that faces -x. If more than one wall faces -x, the longest wall is used. The opening is at the middle of the wall. Use `--hatch-wall w<n>` to choose another wall. The script makes the hatch as a door (sill 0.1 m). |

The script shows a warning when an item is not in the room. Use `--no-pipe`, `--no-locker`, and `--ribs 0` to remove the items.

### 3.4 Damage

| Type | Where | Effect | Options |
| --- | --- | --- | --- |
| `hole` | Wall | A rectangular hole through the wall. | None |
| `dent` | Wall | A smooth dent into the wall. | None |
| `raised` | Wall | A box that stands out from the wall. | None |
| `bulge` | Wall | A smooth bump that stands out from the wall. | None |
| `buckle` | Wall | Waves in the wall. | `waves`, `waves_v` |
| `pitting` | Wall | Many small pits. | `count`, `radius`, `seed` |
| `crack` | Wall | A narrow slot through the wall. | `gap`, `seed` |
| `torn` | Wall | A torn opening with bent petals. | `petals`, `bend`, `length`, `toward` |
| `bent_rib` | Port wall | A rib that is bent. | None |
| `debris` | Deck | Loose objects on the deck. The default is a mixed scatter of blocks, flat sheets, pipe pieces, cans, and small chunks. | `shape`, `yaw`, `seed`, `count` |
| `puddle` | Deck | A thin flat layer of water. | None |
| `equipment_missing` | Deck | The locker is not there. | None |
| `equipment_moved` | Deck | The locker is in another place. | `dx`, `dy`, `yaw` |

Each damage item has these values:

1. **Position along the wall (u):** the y value for the `fwd` and `aft` walls. The x value for the `port` and `stbd` walls. For a wall `w<n>`, see section 3.3. Measure from the room center.
2. **Center height (v):** the height of the damage center above the deck.
3. **Width and height:** the size of the damage in meters.
4. **Depth:** for the types that have depth. For a deck type, the depth is the height above the deck.

For a deck type, write `deck` as the wall. The value u is x. The value v is y. For `equipment_missing` and `equipment_moved`, give the place of the locker.

The damage text for the command line has this format:

```
type,wall,u,v,width,height[,depth][,key=value...]
```

Examples:

```
hole,fwd,0.6,1.2,0.4,0.4
raised,stbd,1.0,1.4,0.3,0.3,0.06
pitting,port,0,1.2,0.6,0.6,0.01,count=40,seed=2
debris,deck,1.0,-1.0,0.5,0.5,0.15,shape=pile
```

Every type also accepts `material=NAME`. See section 12.

For a hole, do not set the depth. The default depths are: dent 5 cm, raised 5 cm, bulge 5 cm, buckle 3 cm, pitting 1 cm, bent\_rib 8 cm, debris 15 cm, puddle 3 mm.

#### What the values mean for each type

The width, the height, and the depth have a different meaning for each type. The interactive mode shows this meaning in each question.

| Type | Width | Height | Depth |
| --- | --- | --- | --- |
| `hole` | Width of the hole along the wall. | Height of the hole. | Not used. |
| `dent` | Width of the dent. | Height of the dent. | How far the middle is pushed into the wall. The edge is flush with the wall. A dent deeper than 2 cm goes through the outer face of the wall. |
| `raised` | Width of the box. | Height of the box. | How far the box stands out from the wall. |
| `bulge` | Width of the bump. | Height of the bump. | Height of the bump at the middle. The bump goes into the room. |
| `buckle` | Width of the wavy area. | Height of the wavy area. | Height of the highest wave. The waves go in and out by this value. |
| `pitting` | Width of the pitted area. | Height of the pitted area. | Depth of the deepest pit. |
| `crack` | How far the crack wanders sideways. | Length of the crack up the wall. | Not used. The width of the slot is the option `gap`. |
| `torn` | Width of the opening. | Height of the opening. | Not used. The options set the flaps. |
| `bent_rib` | Not used. | Length of the bent part. The center is at the height v. | How far the rib is bent into the room at most. The value u is the x value of a rib. |
| `debris` | Size of the area in x. | Size of the area in y. | Height of the tallest object. For a pipe, this is the diameter. |
| `puddle` | Size of the puddle in x. | Size of the puddle in y. | Thickness of the water, 1 mm to 20 mm. |
| `equipment_missing`, `equipment_moved` | Not used. Write the size of the locker. | Not used. Write the size of the locker. | Not used. |

#### Options

An option is a `key=value` item at the end of the damage text. Each option has a default. You can keep some defaults and change others.

In the interactive mode, the script does these steps:

1. The script shows a list of the options of the type. The list shows the default of each option.
2. The script asks: "Change any of the options of (type)?" Press Enter or type `n` to keep all defaults.
3. If you type `y`, the script shows one block for each option. The block gives:
    - the number of the option and the name (example: "Option 2 of 5: bend");
    - what the option does;
    - what you can enter: the range and the unit, or a numbered list of choices;
    - the default.
4. Press Enter to keep the default. Type a value to change it.
5. If the value is not valid, the script says "Not valid. You can enter: ..." and asks again.
6. The last block is the material of the damage.
7. At the end, the script shows one line "Changed: ..." with the options that you changed. The other options keep the default.

An option that does not apply to your earlier choice is not asked. Example: `count` is not asked for `shape=box`.

| Type | Option | Default | Meaning |
| --- | --- | --- | --- |
| `buckle` | `waves` | 3 | Number of waves along the wall (1 to 20). |
| `buckle` | `waves_v` | 1 | Number of waves up the wall (1 to 20). |
| `pitting` | `count` | 0 | Number of pits. 0 means that the script chooses from the area (200 pits for each square meter, 5 to 400 pits). |
| `pitting` | `radius` | 0.02 | Radius of one pit in meters. |
| `pitting`, `crack`, `debris` | `seed` | 1 | Seed of the random numbers. The same seed gives the same pits, crack, scatter, or pile. Use another seed to get another random pattern. |
| `crack` | `gap` | 0.02 | Width of the slot in meters. Stage 5 and Stage 6 may not find a slot that is narrower than 0.05. |
| `torn` | `petals` | 4 | Number of bent flaps (2 to 4). The flaps are on the top, left, right, and bottom edge of the opening, in this sequence. |
| `torn` | `bend` | 60 | Bend of each flap in degrees. 0 is flat in the plane of the wall. 90 is at a right angle to the wall. |
| `torn` | `length` | 0 | Length of each flap in meters. 0 means 0.45 times the smaller size of the opening. |
| `torn` | `toward` | `room` | `room`: the flaps point into the room. `wall`: the flaps point away from the room, behind the wall. |
| `debris` | `shape` | `mixed` | `mixed`: a scatter of different pieces (see below). `box`: one box that fills the area. `pipe`: one pipe that lies on the deck. `pile`: several small boxes in the area. |
| `debris` | `yaw` | 0 | Turn of the object about its center in degrees. Only for `shape=box` and `shape=pipe`. |
| `debris` | `count` | 7 | Number of pieces in a scatter or a pile. Only for `shape=mixed` and `shape=pile`. |
| `equipment_moved` | `dx`, `dy` | 0.6, 0 | Move of the locker in x and y in meters. |
| `equipment_moved` | `yaw` | 0 | Turn of the locker about its center in degrees. |

The mixed scatter (`shape=mixed`) has these pieces:

- Blocks (crates) of different sizes and heights.
- Flat sheets on the deck.
- Sometimes a sheet with one edge on the deck, that leans.
- Pieces of pipe that lie on the deck.
- Cans that stand up.
- Small chunks, a little tilted.

Each piece has a different size and a different turn. The pieces are in different places in the area, and some touch each other. All the pieces are inside the area of the item. The first piece is a block with the full height, so the depth is the height of the tallest piece. The same seed gives the same scatter. An area of 1 m by 1 m with 7 pieces (the interactive default) looks like loose debris. A small area gets small pieces. Use `shape=box` for one box that fills the area (the first version of the debris).

Example of a torn wall with 3 flaps that point away from the room:

```
torn,fwd,0,1.25,0.6,0.6,petals=3,bend=45,toward=wall
```

Obey these rules:

1. Each damage item must be inside the wall.
2. Damage items must not touch each other or the hatch.
3. Damage that is smaller than 10 cm gets very few LiDAR points at 3 m range. The script shows a warning.

The script writes the Stage 6 type that it expects for each item into `damage.json`. These types are a best guess from the Stage 6 rules. They are not measured.

| Type | Expected Stage 6 type | Other types that the scorer accepts |
| --- | --- | --- |
| `hole` | hole | - |
| `dent` | removed | changed |
| `raised` | added | changed |
| `bulge` | added | changed |
| `crack` | hole | unmatched |
| `torn` | hole | added, unmatched |
| `debris` | unmatched | added |
| `equipment_missing` | unmatched | removed, hole |
| `equipment_moved` | unmatched | added |
| `buckle`, `pitting`, `bent_rib` | none | Stage 6 can find these as added, removed, or changed. The scorer does not count them as an error. |
| `puddle` | none | The geometry does not show water. The item has `"detectable_in_geometry": false`. |

An item with `"detectable_in_geometry": false` is optional. `sim_score_stage6.py` does not count it as missed.

An `equipment_moved` item has two places: the new place of the locker and the old place. The record has `extra_sites` for the old place.

#### Keys of an item in damage.json

Every item has the same keys. This is also true for `hole`, `dent`, and `raised`. The keys are `options`, `material`, `expected_stage6_type`, `acceptable_stage6_types`, and `detectable_in_geometry`. A `hole` has `"options": {}` and `"material": null`. The script only adds keys. It does not change a key of an earlier version of the file. The scripts read a file that has fewer keys (an earlier `damage.json`) as before.

A `debris` item with more than one piece (`shape=mixed` or `shape=pile`, and `count` more than 1) has `extra_sites`. There is one entry for each piece. An entry has these keys:

| Key | Meaning |
| --- | --- |
| `label` | `piece 1`, `piece 2`, and so on. |
| `center_xyz_m` | The center of the box of the piece, in the mesh frame. |
| `width`, `height` | The size of the box of the piece on the deck. |
| `depth` | The height of the piece above the deck. |
| `expected_stage6_type`, `acceptable_stage6_types` | The same as for the item. |
| `detectable_in_geometry` | `false` if the piece is lower than 2 cm, or if a side is shorter than 5 cm. |

The item has `"pieces_scored_separately": true`. `sim_score_stage6.py` then scores each piece as its own item (section 14). An item with one box or one pipe has no `extra_sites`. The item itself is the site.

### 3.5 Start the script with options

```
python make_demo_compartment.py --output room_a --demo-damage
```

| Option | Effect |
| --- | --- |
| `--output` | The output folder. |
| `--length`, `--width`, `--height` | The room size in meters. The default size is 6, 4, and 2.5. |
| `--thickness` | The wall thickness. The default is 0.02 m. |
| `--ribs` | The number of ribs. The default is 4. |
| `--no-pipe`, `--no-locker` | Remove the pipe or the locker. |
| `--hatch` | Add the hatch. Set the size with `--hatch-width` and `--hatch-height`. |
| `--hatch-wall` | The wall of the hatch for the plans L, T, U, ellipse, and `--polygon` (example: `w3`). Default: the wall that faces -x. |
| `--plan`, `--polygon`, `--notch`, `--flare`, `--column`, `--deck-step`, `--bulkhead`, `--door` | Room shape and extras. See section 3.3. |
| `--path`, `--path-seed`, `--path-clearance`, `--path-range`, `--lane-spacing`, `--path-start` | The sensor path. See section 6. |
| `--baseline` | The output folder of an earlier run. The script keeps its room and makes a new damage version. See section 3.8. |
| `--damage` | One damage item. Use the option more than once for more items. |
| `--damage-file` | A JSON file of damage items, for example `damage.json`. |
| `--demo-damage` | One hole in the fwd wall and one raised marker on the stbd wall. |
| `--materials` | `none` (default) or `ship`. See section 12. |
| `--material PART=NAME` | The material of one part. |
| `--format` | The file format: `ply` (default), `obj`, `stl`, or `usda`. |
| `--interactive` | Ask the questions for all items that you do not give. |
| `--no-prompt` | Never ask questions. Use this option in batch files. |

If you give `--output`, the script does not ask questions. If you do not give a damage option, the script makes only the baseline mesh.

### 3.6 Output files

| File | Content |
| --- | --- |
| `baseline.<format>` | The compartment without damage. |
| `damaged.<format>` | The compartment with damage. |
| `baseline.faces.npz`, `damaged.faces.npz` | The part, the damage item, and the material of each face. The scan script uses them for the labels and the materials. |
| `materials.json` | The material table. |
| `damage.json` | The true damage data: type, wall, position, size, depth, options, material, the expected Stage 6 type, and the center point in mesh coordinates. Debris with many pieces and a moved locker have `extra_sites`. |
| `waypoints.csv` | A sensor path. The first lines are comments. |
| `path_report.json` | Only with `--path coverage` or `--path lawnmower`. See section 6. |
| `compartment.json` | All settings, and the command to make the same meshes again. |

The script does not overwrite files. If a file exists, the script stops. Select a new output folder.

### 3.7 Scan the meshes

The script prints the two commands for the scans. Use the same `waypoints.csv` file for both scans. Use a different seed for each scan. See section 8 for the options.

> **Note:** The printed commands do not have `--write-labels`. Add it yourself if you want the labels (section 13).

### 3.8 Make another damage version of a baseline

Use this to make a new damaged mesh for a room that you made before. The room and the baseline mesh do not change. You can compare the new damaged scan with the baseline scan that you have already.

1. Find the output folder of the earlier run. It must have `compartment.json` and `baseline.<format>`.
2. Start the script with `--baseline` and the damage:\
   python make\_demo\_compartment.py --baseline room\_a --output room\_a\_damage2 \\\
      --damage dent,stbd,1.0,1.4,0.5,0.5,0.06\
   Or run the script and type 2 at the question "Start from". Then type the folder. The script shows the room and asks only for the damage and the output folder.

The script does these steps:

1. It reads the room from `compartment.json`.
2. It builds the room again and compares it with `baseline.<format>`. If they are not the same room, the script stops with a message. This happens if the mesh was changed by hand.
3. It copies `baseline.<format>`, `baseline.faces.npz`, `materials.json`, `waypoints.csv`, and `path_report.json` (if there is one) into the new folder.
4. It makes `damaged.<format>`, `damaged.faces.npz`, and `damage.json` from the new damage.
5. It writes `compartment.json` with the key `baseline_from` (the folder of the baseline) and the command.

Obey these rules:

1. The new folder must be a new folder. The script does not overwrite files.
2. The new version needs damage (`--damage`, `--damage-file`, or `--demo-damage`).
3. Do not use room options with `--baseline`. The room, the format, the materials, and the path come from the baseline. The script stops with a message if you do.
4. The damage of the earlier run is not copied. Use `--damage-file` with its `damage.json` if you want to keep it.
5. Use the `waypoints.csv` of the new folder for the damaged scan. It is a copy of the file of the baseline.
6. The mesh that this script made in an earlier version also works. The first version of the script wrote a `compartment.json` with the room.
7. For the format `usda`, the script does not compare the mesh with the room.

The damaged mesh is the same as the mesh of a full run with the same room and the same damage. The tests check this.

### 3.9 Limits

- A hole is a rectangle. Round holes are not available.
- A dent is a surface only. It has no back face. A dent that is deeper than the wall thickness (2 cm) goes through the outer face of the wall.
- The hatch of a room that is not a box is a door in the wall that faces -x. Use `--hatch-wall` to choose the wall. `--hatch-wall` is not for the box room. The box room has its hatch in the aft wall. For another wall of the box room, use `--door`.
- A bent rib (`bent_rib`) is for the box room without flare only. It is on the port wall.
- Equipment damage (`equipment_missing`, `equipment_moved`) needs a locker in the room.
- The script does not make boolean cuts. A hole is a gap in a grid of faces.
- Water (`puddle`) is a thin flat layer. A LiDAR sensor cannot see it in the geometry. Only the material (wet surface) changes the returns.

## 4. Prepare the mesh

The meshes from `make_demo_compartment.py` follow these rules. Read this section if you use a mesh from another source.

The script reads these file formats:

| Format | File extensions | Reader |
| --- | --- | --- |
| Common mesh | `.ply` `.obj` `.stl` `.glb` `.gltf` `.off` | trimesh |
| USD | `.usd` `.usda` `.usdc` `.usdz` | usd-core |

`sim_check_path.py` does not read USD files. Export the mesh to `.ply` for this script.

Obey these rules:

1. Use a surface mesh. The mesh does not need to be watertight.
2. Make the compartment a closed space. The sensor stays inside it.
3. Use meters. If the mesh uses millimeters, add `--scale 0.001`.
4. Use Z up. If the mesh uses Y up, add `--up-axis y`. GLB files from Blender use Y up.
5. For USD files, do not set the units or the up axis. The script reads them from the file.

The script prints the mesh bounds when it starts. Compare the bounds with the real size of the compartment. If the bounds are wrong, change `--scale` or `--up-axis`.

## 5. Make a waypoint file

A waypoint file is a text file. Each line has an x value and a y value in meters. Lines that start with `#` are comments. The script `make_demo_compartment.py` writes a waypoint file for its room. The waypoints use the same coordinates as the mesh.

```
# x,y waypoints (meters, mesh frame)
-1.8,-1.0
1.8,-1.0
1.8,1.0
```

With `--motion stop` (the default), the sensor does this at each waypoint:

1. The sensor turns in place to face the next waypoint.
2. The sensor stops.
3. The sensor drives straight to the next waypoint.
4. The sensor stops.

This copies the stop-and-pivot motion of the QBot. For the other motion, see section 8.3.

> **Warning:** The scan script does not check for collisions. Keep each path clear of walls and equipment. Use `sim_check_path.py` (section 7) to check the path.

If you do not give a waypoint file, the script uses a rectangular loop inside the mesh bounds.

The sensor height is 0.5 m above the lowest point of the mesh. To change the height, use `--sensor-height`.

## 6. Plan a sensor path

The script `make_demo_compartment.py` plans the path with `--path`.

| Value | Path |
| --- | --- |
| `simple` | A loop at a safe distance from the walls. This is the default. It is the first version of the script. |
| `coverage` | A closed tour. It sees the walls of any room, avoids the equipment, and goes through the doors. It does not run parallel to one wall for long. It starts where the sensor sees structure in front of it. |
| `lawnmower` | Parallel lanes. SLAM does not like parallel lanes. Use this path only to test how bad they are. |

These options change the planner:

| Option | Effect |
| --- | --- |
| `--path-seed` | Another number gives another tour. |
| `--path-clearance` | The distance of the path from walls and equipment. The default is 0.7 m. |
| `--path-range` | A wall point counts as seen up to this range. The default is 12 m. |
| `--lane-spacing` | The distance between the lanes of `lawnmower`. The default is 1.5 m. |
| `--path-start X Y` | Start the tour near this place. |

The planner uses these rules:

1. The path stays at a safe distance from walls, columns, bulkheads, ribs, and the locker.
2. The path goes through a door only if the door is 0.8 m or wider. The path goes through the middle of the door.
3. The path is a closed loop. The last point is the first point. SLAM can close the loop.
4. The planner chooses the start where the sensor sees structure in front of it, and in more than one direction.

The planner writes `path_report.json`. These values are in it:

| Value | Meaning |
| --- | --- |
| `length_m` | The length of the path. |
| `coverage` | The share of the wall points that the sensor sees at least one time. The planner counts only the wall points that a sensor can see from the free floor. |
| `coverage_of_all_targets` | The same share, for all wall points. |
| `min_wall_distance_m` | The shortest distance from the path to a wall or equipment. |
| `parallel_fraction` | The share of the path that runs parallel to a wall. |
| `closure_error_m` | The distance between the last point and the first point. |
| `start_structure_ahead` | `true` if the sensor sees structure in front of it at the start. |

In a room with a dead-end arm, the path goes out and comes back. This increases `parallel_fraction`.

> **Note:** In a small box room, the coverage tour is short (for example 8.6 m in a room of 6 m by 4 m). The tour has only a few corners.

## 7. Check the path before the scan

Use `sim_check_path.py` to find places where SLAM can drift. The script does not run SLAM. It takes a few seconds.

```
python sim_check_path.py --mesh baseline.ply --waypoints waypoints.csv --output path_check.json
```

The script puts a sensor pose every 0.5 m along the path. At each pose it casts a reduced scan. It calculates how well the scene holds the sensor in each direction.

| Value | Meaning |
| --- | --- |
| `trans_min` | The information in the weakest direction. A box room gives 0.15 or more. A long corridor gives a value near 0. |
| `along_travel` | The information in the direction of travel. |
| `rot_min` | The information in the weakest rotation. |
| `hit_fraction` | The share of the rays that hit a surface. |
| `min_range` | The distance to the nearest surface. |

Each pose gets a class:

| Class | Limit |
| --- | --- |
| `high` | `along_travel` or `trans_min` below 0.03, or `hit_fraction` below 0.30. |
| `watch` | `along_travel` or `trans_min` below 0.08, or `hit_fraction` below 0.50. |
| `ok` | All other poses. |

Change the limits with `--high-info` and `--watch-info`.

The script also checks these items:

1. **Start:** The first pose must have a surface ahead. This is a surface that faces the travel direction, inside a cone of 45 degrees, and within `--max-range`. The first 2 m of the path must not be `high`.
2. **Clearance:** The script lists the poses that are closer than 0.4 m to a surface (`--clearance`).
3. **Openings:** The script counts the poses with few returns.
4. **Closure:** The script gives the distance between the last pose and the first pose.

Set `--max-range` to the `max_range` of your KISS-ICP run. The default is 15 m. Use `--fail-on-high` in a batch file. The exit code is 2 if the result is `high`.

The tests of October 2026 compared the result with SLAM runs (see `SIM_AND_SLAM_NOTES.md`). The limit is a guide. It is not a guarantee. The script uses geometry only. It does not know the noise, the surface material, or the speed.

> **Note:** The script casts beams from -45 to +45 degrees only. It does not see a surface that is directly above or below the sensor.

## 8. Start the scan script with questions

The script can ask for the information that it needs. Use this method when you do not know all the options.

1. Open a terminal in the folder that has the script.
2. Run this command:\
   python sim\_lidar\_from\_mesh.py
3. Answer each question. The default answer is in square brackets. Press Enter to use it. When the script shows a numbered list, type the number of your choice. You can also type the name. A capital letter and a small letter are the same.

The script asks these questions in this sequence:

| Question | Answer |
| --- | --- |
| Mesh file | Type the path. Or press Enter to open a file window. |
| Is this the real size of the compartment? | The script shows the size of the mesh in meters. Type `y` if the size is correct. If it is not, type `n`. Then set the scale factor and the up axis (1 for `z`, 2 for `y`). |
| Output folder | Type a new folder name. |
| How does the sensor move? | Type 1 for a waypoint file, 2 to type the waypoints, 3 for a trajectory file, or 4 for the default loop. |
| Start pose offset | Press Enter for none. Use an offset for the second scan. |
| Noise preset | Type 1 for `none`, 2 for `low`, 3 for `medium`, or 4 for `high`. |
| Random seed | Use a different number for each scan. |
| Ouster metadata JSON | Press Enter to skip. |
| Test run with only the first N frames? | Type a number for a short test. Press Enter for all frames. |

Before the script starts, it shows all settings. It also shows one command for the same run. Copy this command. Use it to make the next scan.

Obey these rules:

1. If you type the waypoints, the script saves them as `waypoints.csv` in the output folder. Use this file again for the damaged scan.
2. If the file window does not open, type the path.
3. Quotes around a path are permitted. The script removes them.
4. To stop the script, press Ctrl+C. The script does not make a scan.

The script does not ask for an item that you give on the command line. If you give `--mesh` and `--output`, the script makes the scan and does not ask questions. Add `--interactive` to make it ask the other questions. Add `--no-prompt` to stop all questions. Use this option in batch files.

The interactive mode does not ask for the options of the smooth motion, the labels, the materials, or the point order (section 9.4). Give these options on the command line.

## 9. Make the scans with options

### 9.1 Make the baseline scan

```
python sim_lidar_from_mesh.py --mesh baseline.ply --output sim_baseline --waypoints path.csv --seed 1
```

### 9.2 Make the damaged scan

```
python sim_lidar_from_mesh.py --mesh damaged.ply --output sim_damaged --waypoints path.csv --seed 2 --start-offset 0.15 -0.10 4
```

Use the same waypoint file for both scans. Use a different seed for each scan. Then the noise in the two scans is independent. Use `--start-offset` on the second scan. The values are DX (m), DY (m), and DYAW (degrees). A real second scan never starts at exactly the same pose.

> **Note:** One scan of 500 frames takes about 30 seconds on a normal PC.

### 9.3 Smooth motion

The option `--motion smooth` makes a more realistic motion. The default is `--motion stop`. It gives the same result as the first version of the script.

| Option | Effect |
| --- | --- |
| `--accel` | The largest acceleration along and across the path, in m/s². The default is 0.3. |
| `--corner-radius` | The radius of the round corners in meters. The default is 0.6. A corner between short lines has a smaller radius. |
| `--tilt-gain` | The tilt of the sensor in degrees for each m/s² of acceleration. Pitch follows the acceleration along the path. Roll follows the acceleration across it. The default is 1.5. |
| `--vibration-deg` | The RMS of the random pitch and roll shake, in degrees. The default is 0.1. |
| `--vibration-mm` | The RMS of the random up-and-down shake, in millimeters. The default is 1. |
| `--vibration-hz` | The main frequency of the shake. The default is 8 Hz. |
| `--speed` | The highest speed. The default is 0.3 m/s. |
| `--dwell` | The rest time at the start and at the end. The default is 1 s. |

In a curve, the speed is low enough to keep the acceleration across the path below `--accel`. The shake is smaller when the sensor is at rest. The shake uses its own random numbers. A change of the shake does not change the scan noise. The scan noise only changes with `--seed`.

`--motion smooth` works with `--waypoints`. It does not work with `--trajectory`. The script then uses the trajectory file as it is.

### 9.4 Point order and missing returns

Three options change the order and the number of the points in each message. They do not change the returns, the noise, or the random numbers. A scan with the same seed has the same returns with these options and without them.

| Option | Effect |
| --- | --- |
| `--point-layout firing` | The default. The points are in firing order: column after column. A ray with no return is not in the message. |
| `--point-layout ouster` | The points are in Ouster order: row after row. One row is one beam. The first row is the top beam. The field `ring` is the row number. The field `t` is the same for all points of one column. It rises with the column. The type of `t` is uint32 (nanoseconds). |
| `--zero-dropped` | Every ray has a point in the message. The script writes a ray with no return as exactly (0, 0, 0), with intensity 0. The fields `t` and `ring` stay. The real Hesai driver does this. |
| `--rows 128` or `--rows 64` | The number of beams (rows) of the built-in sensor. The default is 128. With 64, the beams are evenly spaced from +45 to -45 degrees. |

The message is always flat (height 1, width = number of points). Do not use the height to find the rows. Use `ring`, or use the fall of `t` at the start of each row.

If you use `--rows` with `--sensor-meta`, the number must be the same as the number of beams in the metadata. If the numbers are not the same, the script stops with an error.

Choose the options for your test:

| You want to test | Use |
| --- | --- |
| The Stage 1 flying-pixel filter (`slam_kiss_icp.py --flying-pixel-filter`) | `--point-layout ouster`. The filter finds the rows and the columns from the values of `t`. A bag in firing order is not filtered. Stage 1 then shows "were NOT filtered". |
| The removal of the points at (0, 0, 0) by the Stage 1 bag reader | `--zero-dropped` |
| A bag with the full grid of rows and columns | `--point-layout ouster --zero-dropped`. Each message has rows x columns points. The index of a point is `row x columns + column`. |

The number of points at (0, 0, 0) is the number of rays with no return. It depends on the room, the path, and the noise. In one test room (128 beams, ship materials), the share was 2.9 percent with the preset `none`. It was 4.4 percent with `low`, 5.9 percent with `medium`, and 7.1 percent with `high`. A real Hesai XT32 has about 8 percent. To get more points at (0, 0, 0), increase `--dropout-base`. With `medium` and `--dropout-base 0.03`, the share was 8.8 percent. The script shows the share for frame 0 when you use `--zero-dropped`.

Example for the flying-pixel filter:

```
python sim_lidar_from_mesh.py --mesh baseline.ply --output simB --waypoints path.csv --point-layout ouster --zero-dropped --max-frames 20
python slam_kiss_icp.py --input simB/bag --output simB_map.ply --flying-pixel-filter
```

The output of `slam_kiss_icp.py` must show "Removed N points at exactly (0, 0, 0)" and "Flying-pixel filter: removed". It must not show "were NOT filtered".

## 10. Use the bag in the pipeline

The bag has decoded PointCloud2 messages. Do not do the raw-packet decode step.

1. Open Stage 1 (SLAM).
2. Select the KISS-ICP backend.
3. For the input, select the `bag` folder in the output folder.
4. Set the topic to `/ouster/points`.
5. Use the indoor configuration file `kiss_icp_config_indoor.yaml`.
6. Start the run.

The bag has a `t` field for each point. KISS-ICP uses this field to correct motion distortion.

The bag is in firing order by default. The Stage 1 flying-pixel filter needs the Ouster order. To test the filter, make the scan with `--point-layout ouster` (section 9.4).

To test Stages 2 to 8 with no SLAM error, use `sim_build_map.py` (section 14).

## 11. Scan output files

| File | Content |
| --- | --- |
| `bag/` | The ROS2 bag. |
| `ground_truth/poses_world_tum.txt` | Sensor pose at the start of each frame. Frame: mesh frame. |
| `ground_truth/poses_first_frame_tum.txt` | The same poses. The first pose is the origin. KISS-ICP uses this frame. |
| `ground_truth/poses_world_dense_tum.txt` | The sensor pose every 10 ms. `sim_build_map.py` uses it. |
| `ground_truth/map_info.json` | The transform from the mesh frame to the frame of the first sensor pose (`T_map_from_mesh`, 4 x 4). A SLAM map of the bag is in this frame. `sim_score_stage6.py` reads it with `--map-info`. |
| `ground_truth/labels/` | The labels of each point. Only with `--write-labels`. See section 13. |
| `manifest.json` | All settings of the run, including the seed, the motion, the point order (`point_layout`), and `zero_dropped`. |
| `frames_ply/` | One PLY file for each frame. Only with `--write-ply`. The PLY files do not have points at (0, 0, 0). |

The TUM format has these columns: `t x y z qx qy qz qw`.

Use `sim_check_slam.py` to compare the SLAM poses with the true poses:

```
python sim_check_slam.py --bag sim_baseline/bag --ground-truth sim_baseline/ground_truth/poses_first_frame_tum.txt --max-range 10 --max-frames 200
```

SLAM runs are slow. Use `--max-frames` for a test.

> **Note:** At this time, `slam_kiss_icp.py` does not save the trajectory. You cannot compare the Stage 1 trajectory with the ground truth until the script saves it.

## 12. Noise settings and materials

### 12.1 Noise presets

Select a preset with `--noise-preset`. The default preset is `medium`.

| Preset | Range noise (constant) | Dropouts (all returns) | Flying pixels | Backscatter (per ray) |
| --- | --- | --- | --- | --- |
| `none` | 0 | 0 | 0 | 0 |
| `low` | 5 mm | 0.2 % | 15 % | 0.002 % |
| `medium` | 10 mm | 0.5 % | 30 % | 0.01 % |
| `high` | 20 mm | 1 % | 50 % | 0.03 % |

A single option overrides the preset value. These options are available:

| Option | Effect |
| --- | --- |
| `--range-sigma` | Range noise, constant part (m). |
| `--range-sigma-per-m` | Range noise, part for each meter of range. |
| `--dropout-base` | Probability of a missing return. |
| `--dropout-grazing` | Probability of a missing return at a grazing angle. |
| `--flying-prob` | Probability of a false point at a depth edge. |
| `--multipath-prob` | Probability of a late return from a second bounce. |
| `--backscatter-rate` | False returns close to the sensor, for each ray. |
| `--range-drift-mm` | Slow drift of the range bias, as a random walk, in mm per square root of a second. The default is 0 (no drift). |
| `--noise-file` | A JSON file with noise values. It overrides the preset. A single option overrides the file. |

The preset values are starting values. They are not measured values.

### 12.2 Set the noise from real data

Use `sim_fit_noise.py`.

1. Select one real frame that has a large flat wall, deck, or overhead.
2. Save the frame as a PLY or NPY file, in the sensor frame.
3. Run this command:\
   python sim\_fit\_noise.py --cloud wall\_frame.ply --output noise\_fit.json\
   Use `--roi XMIN XMAX YMIN YMAX ZMIN ZMAX` to select the wall.
4. Read the table. The script fits the noise to the range: sigma = a + b × range.
5. Use the file in the scan: `--noise-file noise_fit.json`.

The script uses points with an incidence angle of less than 70 degrees. If the ranges span less than 2 m, the script cannot fit the slope b. It then keeps the slope of the `medium` preset and finds a from the mean noise. The script prints a note when this occurs.

The noise of one frame is not the noise of all surfaces. Use a clean, painted, flat surface for the fit. The script does not fit the flying pixels and the dropouts.

### 12.3 Materials

The scan script reads `materials.json` and `baseline.faces.npz` from the folder of the mesh. Each part of the room has a material.

| Material | Reflectance | Effect |
| --- | --- | --- |
| `default` | 0.70 | The first version of the script. No special effect. |
| `painted_steel` | 0.55 | A normal wall. |
| `bare_steel` | 0.45 | Shiny. 6 times more multipath. |
| `rusted_steel` | 0.20 | Rough and dark. More noise and more dropouts. |
| `glass` | 0.08 | Part of the beams go through (flag 8). 10 times more multipath. |
| `rubber` | 0.05 | Very dark. A weak return is lost more often. |
| `wet_surface` | 0.25 | Shiny. 8 times more multipath. |
| `foam_board` | 0.70 | Light and rough. |
| `pvc` | 0.60 | Slightly shiny. |

Set the material in the room script:

| Option | Effect |
| --- | --- |
| `--materials none` | All parts have the material `default`. This is the default. |
| `--materials ship` | Painted steel walls, ribs, locker, and overhead. A rubber deck. A bare steel pipe. |
| `--material PART=NAME` | The material of one part. Example: `--material wall_port=rusted_steel`. |
| `material=NAME` | In the damage text. It sets the material of one damage item. |

When the preset is not `none`, some damage types have their own material: `pitting` and `debris` get `rusted_steel`, `torn` gets `bare_steel`, and `puddle` gets `wet_surface`. A `puddle` is always `wet_surface`.

The parts are: `deck`, `overhead`, `wall_fwd`, `wall_aft`, `wall_port`, `wall_stbd`, `rib`, `pipe`, `locker`, `debris`, `puddle`, `column`, `deck_step`, `bulkhead`, and `wall_w0` to `wall_w31`.

In the scan script, `--no-materials` gives all surfaces the material `default`. A mesh with no face data file also has the material `default`.

## 13. Labels

Add `--write-labels` to the scan command. The script then writes the true label of each point to `ground_truth/labels/`.

| File | Content |
| --- | --- |
| `frame_000000.npz`, and so on | One file for each frame. Each array has one value for each point of the same frame, in the same order. |
| `legend.json` | What the numbers mean. It has the list of part names. |

Each file has these arrays:

| Array | Meaning |
| --- | --- |
| `part_id` | The index in the list of part names. 0 is unknown. Backscatter points have 0. |
| `damage_id` | The number of the damage item in `damage.json`. 0 is no damage. |
| `material_id` | The index in the material table. |
| `flag` | The type of false return. See the next table. 0 is a true return. |

| Flag bit | Meaning |
| --- | --- |
| 1 | Flying pixel. The point moved between two surfaces. |
| 2 | Multipath. A late return from a second bounce. |
| 4 | Backscatter. A false return close to the sensor. |
| 8 | A real return from the surface behind glass. |
| 16 | No return. The point is at (0, 0, 0). Only with `--zero-dropped`. The other labels of this point are 0. |

A scan of a mesh with no face data file has labels for the flag only. The other labels are 0. The script shows a note.

## 14. Test the pipeline with the true poses

Use `sim_build_map.py` to build a map from the bag with the true poses. The map has no SLAM error. Use it to test Stages 2 to 8 on the damage only.

```
python sim_build_map.py --sim-dir sim_baseline --output baseline_map.ply
python sim_build_map.py --sim-dir sim_damaged --output damaged_map.ply --with-labels
```

| Option | Effect |
| --- | --- |
| `--frame first` | The map is in the frame of the first sensor pose. This is the frame of the Stage 1 map. It is the default. |
| `--frame world` | The map is in the mesh frame. |
| `--voxel`, `--max-points-per-voxel` | The thinning of the map. The defaults are 0.1 m and 20 points. |
| `--min-range`, `--max-range` | Remove points that are too near or too far. |
| `--with-labels` | Add the label fields to the PLY file. |
| `--drop-flagged` | Remove the false returns. Needs the labels. |

The script also writes `<output>.map_info.json`. This file has the transform from the mesh frame to the map frame.

Use `sim_score_stage6.py` to compare the Stage 6 result with the true damage:

```
python sim_score_stage6.py --clusters classify.clusters.json --damage sim_room/damage.json --map-info sim_baseline/ground_truth/map_info.json
```

Use the `map_info.json` file of the baseline scan (`sim_baseline/ground_truth/map_info.json`). The file `baseline_map.ply.map_info.json` of `sim_build_map.py` has the same transform for the same scan. Use it if the map comes from `sim_build_map.py`.

If Stage 2 (Level) moved the cloud, the transform in `map_info.json` is not correct. Use `--align-cloud FILE --mesh baseline.ply` to find the transform with ICP. You can give `--map-info` as the start value.

#### How the scorer matches the sites to the items

Stage 6 can split one large damage into many sites. The scorer gives all of them to the item.

| Term | Meaning |
| --- | --- |
| Sphere of an item | The center is the center of the item. The radius is half the diagonal of the width, the height, and the depth, plus 0.25 m (`--near-margin`). |
| A site belongs to an item | The center of the site is inside the sphere of the item. Or the item center is inside half the larger side of the site (a large site that covers the item). |
| One item for a site | A site belongs to one item only: the item for which the distance is the smallest part of its limit. The limit of a pair is the larger of the radius of the item and half the larger side of the site. |
| found | The item has at least one site. |
| missed | The item has no site. The item is not optional. |
| false site | The site belongs to no item. It is not near an item. |
| Group | A debris item with `pieces_scored_separately`. A piece takes a site before the group does. The group takes the sites in its area that no piece takes. The group is not counted in found or missed. |

The table shows these numbers for each item:

| Column | Meaning |
| --- | --- |
| `error` | The distance between the item and the first site. The first site is the site nearest to the item. If some sites have a correct type, it is the nearest of those. |
| `sites` | The number of sites of the item. |
| `cover` | An estimate of the share of the item area that the sites cover. The script adds the areas of the sites. It does not remove overlap. The value is not more than 100 %. |
| `BIG` | A site is too large. Its larger side is more than 2 times the larger side of the item (`--too-large-factor`). For a small item, the script uses the gate (0.35 m) instead of the item size. |

The summary has the numbers `false_sites`, `false_sites_near_item`, `false_sites_not_near_item`, `sites_in_items`, `sites_beyond_first`, and `too_large`. `--json` saves them with all item numbers.

| Option | Effect |
| --- | --- |
| `--near-margin` | The margin of the sphere in m. The default is 0.25. |
| `--too-large-factor` | The factor for `BIG`. The default is 2. |
| `--gate` | The limit of the first version of the matching. It is also the smallest reference size for `BIG`. The default is 0.35 m. |
| `--one-site-per-item` | The first version of the matching. An item has at most one site. The limit is the larger of `--gate` and 0.75 times the larger size of the item. A site without an item is false. The summary shows how many of the false sites are near an item. |
| `--json` | Saves the result. |
| `--fail-on-error` | The exit code is 2 if an item is missed or a site is false. |

Use `--one-site-per-item` to compare a new result with an old result. Use `--json` to save the numbers. Use `--fail-on-error` in a batch file.

## 15. Scan limits

- The multipath model uses one bounce only.
- A material has fixed values. The script does not model color, wear, or wetness over time.
- The script does not model crosstalk, sensor temperature, or full-waveform returns.
- With `--motion stop`, the motion has segments of constant speed. With `--motion smooth`, the acceleration is limited, but the script does not model wheel slip.
- The script does not make IMU data.
- The script writes decoded PointCloud2 messages only. It does not write raw sensor packets, pcap files, or OSF files.
- All objects in the room are fixed. There are no moving objects, for example a person.
- The message is always flat (height 1), also with `--point-layout ouster`.
- The built-in sensor has no azimuth offset between the beams. A real Ouster sensor has one (the beams of one column are a few columns apart). To get it, use `--sensor-meta`.
- `--rows` gives 64 or 128 beams that are evenly spaced. Other numbers of beams need `--sensor-meta`.
- `--zero-dropped` is one part of the Hesai profile only. The script does not write the Hesai fields (`timestamp` as float64), 32 beams, the frame rate of 4.8 Hz, or the dual return. See `SIM_HESAI_PROFILE.md`.

## 16. Troubleshooting

| Problem | Cause | Action |
| --- | --- | --- |
| Message: fewer than half of the rays hit the mesh | The sensor is outside the compartment, or the mesh has large openings. | Check the waypoints and the mesh bounds. |
| Message: the mesh is larger than 200 m | The mesh units are wrong. | Set `--scale`. |
| The compartment is on its side | The up axis is wrong. | Set `--up-axis y`. |
| Message: the bag folder already exists | The output folder is not new. | Select a new output folder, or delete the old folder. |
| The map in Stage 1 has too few points | Stage 1 does not use the indoor configuration file. | Select `kiss_icp_config_indoor.yaml`. |
| The file window does not open | The file window is not available on this computer. | Type the path. |
| Message: the size is not typical for a compartment | The mesh units are not meters. | Type `n`, and then set the scale factor. |
| Message: it does not fit in the wall | The damage is outside the wall. | Change the position or the size. The message shows the limits. |
| Message: it overlaps | Two damage items touch each other, or one touches the hatch. | Move one item. |
| Message: these files already exist | The output folder has files from an earlier run. | Select a new output folder. |
| The script stops with a USD error | `usd-core` is not installed. | Run `python -m pip install usd-core`. |
| The script asks for shapely or mapbox-earcut | A room shape, a room extra, or the coverage path needs them. | Run `python -m pip install shapely mapbox-earcut`. |
| The command line reader says that a number is not an option | An option value starts with a minus sign. | Use the form with an equal sign. Example: `--column=-2,0,0.25`. |
| The walls in the Stage 1 map are thick, and the scan was made with `--sensor-meta` | The scan script was an old version. The old version made false points on flat walls when the beams were offset in azimuth. | Use the new `sim_lidar_from_mesh.py`. Make the scan again. |
| `sim_check_path.py` says `high`, and the room is a long corridor | The sensor sees no structure along the corridor. SLAM can drift along it. | Move the path so that it ends near a wall. Put objects in the corridor. Make the corridor shorter. |
| `sim_check_slam.py` stops, and the message is about `rosbags.typesys.types` | The `kiss-icp` loader does not work with `rosbags` 0.11. | `sim_check_slam.py` does not use this loader. Use `kiss-icp==1.2.3`. |
| Stage 1 shows "were NOT filtered" for a simulated bag, and the flying-pixel filter is on | The bag is in firing order (the default). The filter needs row order. | Make the scan again with `--point-layout ouster`. |
| Message: `--rows` does not fit the metadata file | The metadata file has another number of beams. | Remove `--rows`, or use another metadata file. |
| A map has a dense group of points at the sensor position, and the bag was made with `--zero-dropped` | The tool that read the bag did not remove the points at (0, 0, 0). | Use `slam_kiss_icp.py` (do not use `--keep-zero-points`), `sim_build_map.py`, or `sim_check_slam.py`. They remove these points. In other tools, remove the points first. |
| SLAM loses the first meter of the motion | The first pose has no structure ahead, or the scene is a long corridor. | Run `sim_check_path.py`. Change the start of the path. |
