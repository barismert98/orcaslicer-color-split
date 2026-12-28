<p align="center"><img src="branding/logo-320.png" width="96" alt="Color Split logo"></p>

# Color Split

An OrcaSlicer 2.5 plugin that turns a color-painted model into separate printable parts, one
per color. You can print each color on its own and join the parts with printed dowels, with no
multi-material unit. With one plate per filament, a plate has no purge waste if none of its
parts keep any paint.

**Already subscribed?** Sign in to OrcaSlicer 2.5.0 or later with the account you used on Orca
Cloud and activate Color Split on the Plugins tab. You do not need to download a wheel. New here?
Press **Subscribe** on the Color Split page on Orca Cloud, or
[install from a wheel](#install-from-a-wheel).

![A split cactus pulled apart in the Color Split tab, with numbered parts and what each color became](docs/images/step2-split.png)

![The parts opened as a project in OrcaSlicer, one plate per filament](docs/images/step3-parts.png)

![The assembly guide: what to print in which filament, and where each part goes](docs/images/step5-guide.png)

Step by step with pictures: [How-to guide](docs/how-to/README.md).

Also on [Orca Cloud](https://cloud.orcaslicer.com/app/plugins/shared-plugins/3f2d8111-07f1-446b-a91e-4dd396d5f47b).

## What it does
Paint the model with OrcaSlicer's color painting tool, open the **Color Split** tab, pick the
object and press **Split**. Nothing lands on the plate yet. The tab shows the parts pulled
apart, numbered, with the dowels that join them, and says for every color what comes off and
which paint stays on the surface. Turn the model, slide it together, and change **How to cut**
if you want something else. Then pick one of two ways on:

- **Open as a project** opens a new project with one plate per filament, each holding only that
  filament's parts. Slice a plate, print it, change the spool, go on to the next. A plate whose
  parts keep no paint prints with one spool, so nothing is purged. Where paint stays on a part,
  its plate still changes filament, and the tab names that plate. For flat details, **Raise** or
  **Inlay** can turn the paint into parts of its own. OrcaSlicer asks about unsaved changes in
  the open project first.
- **Add to this plate** puts the parts beside what already stands on the plate, for a printer
  that changes filament by itself. If OrcaSlicer asks how to load them, choose **Import
  geometry only**. The original stays where it is: delete it or leave it out of the print.
  When there is no room beside it, nothing is added and the tab says so.

**Didn't open automatically?** The tab names the file. Press **Open the folder with the STL
files** to find it, and open it the way you chose:
- **Open as a project:** File → Open Project, and choose `<object>_plates.3mf` to keep the
  plates separate.
- **Add to this plate:** File → Import → Import 3MF/STL… (Ctrl+I), choose `<object>_parts.3mf`,
  then **Import geometry only**.

**Open assembly guide** opens a page in the browser with the same numbered parts, the plate each
one is printed on, and the order to put them together. It is one file that works offline.

- **Painted features come off along the edge they stand on.** A chimney on a roof, a raised
  logo or a ball on a shoulder is cut off where the model turns sharply. The cut follows the
  surface under the feature, however curved, so the parts meet on one shared surface. There
  are no depth or clearance settings to tune.
- **A shell painted on the outside** (a boat's cabin, its door and window frames left bare)
  comes off whole at its foot, inside walls and frames included. A base-color part standing
  on it (a chimney on the roof) comes off as a part of its own.
- **Paint that winds around the model** (a ball sunk into a knee) is cut along a surface
  stretched across its visible border, like a soap film. The part touches the rest only
  through that surface, so it always fits back on.
- **Touching colors** (a tower painted half red, half blue) come off the base as one piece
  and are split between the colors.
- **Separately modeled bodies painted all over** (a stripe made as a slab pushed through a
  bar) are taken as their color's part as they are.
- **Sloppy paint is fine.** Paint that spills over an edge, or stops short of it, by up to
  0.5 mm snaps to the edge. Slivers the brush missed and stray specks are cleaned up.
- **Watertight output, no crumbs.** Every part is a closed mesh. "Split to objects" in
  OrcaSlicer gives no loose fragments. Small mesh defects in the model (duplicate vertices,
  small holes) are repaired first.

### Surface paint
Painted regions that wrap a shape (a sleeve, trousers, an eye) are cut along their paint border
and the openings closed. Paint that encloses no volume (a patch on a flat face) has nothing to
cut off. For that, the tab offers, like OrcaSlicer's text tool:
- **Cut out** (default): it stays on the base, and the slicer prints it in color.
- **Raise**: it becomes a part on top of the surface, the set height thick (0.2 to 5 mm).
- **Inlay**: a pocket the set depth deep, with a part that fills it flush.

With Raise or Inlay, paint inside an engraving (engraved text) fills the engraving flush.

### Take buried parts out whole (option, off)
A round part buried more than halfway, such as a ball joint, normally comes off as its
visible part. With this option on, it comes out whole instead. The base is cut in two through
it, so the ball fits between the two halves of its socket; this leaves a seam on the base.
Only spheres are recognized.

### Dowel joints (option, Normal)
Where a color part sits on the base, both get matching blind holes, and 3 mm dowels are added
as objects of their own in the base's filament. Press the dowels in to join the parts. A
part wide enough gets two dowels, so it cannot turn; parts too small or too thin get none and
are glued on. The dowels print lying down, which makes them strong along their length, and each
hole's mouth is a little wider so the first layers on the bed do not keep the dowel out.
**Snug**, **Normal** and **Loose** set the play between dowel and hole (0.10, 0.15 and
0.25 mm on the radius); **Off** leaves the parts without holes. Which play fits depends on
your printer and filament, so start with Normal. Not tuned on real prints yet.

**Print a fit test** (beta), under the dowel setting, helps you choose. It needs no split. It
writes `color-split-dowel-fit-test.3mf` and opens its folder; nothing is added to your plate.
Import the file into a new project and print it with the filament and settings you plan to use.
It holds two bars, one with its sockets on top and one with them on the bed, and six dowels. Try
a dowel in each socket: **S** = Snug 0.10 mm, **N** = Normal 0.15 mm, **L** = Loose 0.25 mm
(one, two and three notches in the side say the same). Pick the fit you like under **Dowels**,
and if you already split the model, press **Split again**. The fit test is new in 1.6.0 and
has not been checked on real prints yet, so treat its result as a guide.

### Lay color parts flat (option, on)
Each color part is turned to print lying on the bed, on the face that met the base where that
face is flat, otherwise on the flat face that needs the least support. The base keeps the
orientation of the model, and so do the STL files. A part that cannot stand without support
gets it switched on for itself; the other parts keep your process preset.

### Print settings to change
When the parts are on one plate in two or more filaments, the tab lists print settings to
change. For now that is the prime tower: when the active process preset has it off, **Apply**
asks first and then turns it on. The preset is changed, not saved. With one plate per filament
and no paint left on the parts, no tower is needed, so nothing is suggested. A plate with paint
left on a part still changes filament, so the tower is suggested there too.

## Install from a wheel
1. Download the `.whl` file from the [latest release](../../releases/latest) (or build it, see
   below).
2. In OrcaSlicer 2.5: Plugins → install from file, and pick the wheel. OrcaSlicer installs
   `numpy`, `manifold3d` and `scipy`, and asks once for permission to start a background
   thread.
3. The **Color Split** tab appears next to Prepare and Preview. You may need to restart
   OrcaSlicer.

The same split is in the Plugins menu as **Color Split**, which opens a dialog.

## Where the files go
The plugin writes its files to its storage folder
(`%APPDATA%\OrcaSlicer\orca_plugins\plugin_data\`); **Open the folder with the STL files** in
the tab opens it.
- `<object>_base.stl`, `<object>_color<k>.stl`: the parts in the model's own position.
- `<object>_split.3mf`: all parts, the file to import by hand.
- `<object>_plates.3mf`: the project with one plate per filament.
- `<object>_parts.3mf`: the parts placed clear of what stood on the plate.
- `<object>_assembly.html`: the assembly guide.
- `color-split-dowel-fit-test.3mf`: the dowel fit test, one folder up from the parts.

The parts are handed over with the message OrcaSlicer itself uses to pass a file to a running
OrcaSlicer (Windows). If that is not available, the tab says how to open the file by hand and
whether its path was copied to the clipboard.

## Command line (no OrcaSlicer needed)
```
python -m color_split project.3mf --list
python -m color_split project.3mf --object 0 --out parts [--surface paint|raise|inlay] [--thickness 0.6] [--split-joints] [--dowels off|snug|normal|loose] [--keep-orientation]
```

## Limits
- Windows is the tested platform. Handing the parts to OrcaSlicer works on Windows only;
  elsewhere, import the `_split.3mf` or open the `_plates.3mf` by hand.
- A plugin cannot delete or move an object, so the original stays on the plate with **Add to
  this plate**.
- Only color painting is read; support, seam and fuzzy-skin paint are ignored.
- A painted feature is cut where at least 90% of its border is a sharp edge (45° or more,
  measured over 1 mm, so rounded feet count). A border at least 50% sharp is cut at the foot
  of the shell it encloses; partly sharp borders (15% or more) use the film cut.
- When every edge of a painted shell is sharp, a bare frame standing proud of its wall can stay
  on the base.
- A cut that would slice through base geometry joined to the feature (something resting on
  it, a wall touching it) is not made; the tab says why.
- An unpainted patch inside a painted feature is printed in the feature's color; the tab
  says where.

## Development
```
py -V:3.12 -m venv .venv
.venv\Scripts\python -m pip install "numpy>=2.1,<3" "manifold3d>=3.5.4,<4" scipy pytest build
.venv\Scripts\python -m pytest
.venv\Scripts\python tools\build_wheel.py
```
`build_wheel.py` writes the release wheel to `release/`; add `--outdir dist` for a wheel to try
or install before a release. Do not use a bare `python -m build`: on Windows it writes CRLF line
endings in the wheel's METADATA, and OrcaSlicer keeps the CR in the plugin's name and version.

## License
Color Split is free software: you can redistribute it and/or modify it under the terms of the
GNU General Public License as published by the Free Software Foundation, either version 3 of
the License, or (at your option) any later version. It is distributed in the hope that it will
be useful, but WITHOUT ANY WARRANTY; see [LICENSE](LICENSE) for details.

## More from Kobalt
Other OrcaSlicer plugins from the same maker:
- **Articulator** (experimental)
- **QR Studio**

Also in the catalog: Lithophane Studio, Shadow Lamp, Box Shadow Lamp, Flow Line Art, Dot Art,
Song Keychain, Pen Plotter and Motor Music.
