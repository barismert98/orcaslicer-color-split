# Color Split

Turn a color-painted model into separate parts, one per color, and print each color on its own.
You need no multi-material unit, and there is no purge waste: the parts come with matching
holes and printed dowels to join them.

## How to use
1. Paint the model with OrcaSlicer's color painting tool.
2. Open the **Color Split** tab, pick the object and press **Split**.
3. If OrcaSlicer asks how to load the parts, choose **Import geometry only**. **Open as
   project** replaces everything on the plate with the parts.
4. **Delete the original first.** The parts land in the middle of the plate, on top of it, and
   it would print with them. Select it in the object list and delete it.
5. Each part is now an object of its own, on its own filament, set out in rows. Slice them
   together, or move each color to a plate of its own and print the colors apart.
6. The parts are unsaved: save the project to keep them.
7. After printing, press the dowels into the holes and push the parts together.

## What it does
- Painted features come off along the edge they stand on, such as a chimney on a roof or a
  raised logo. The cut follows the surface under the feature, so the parts meet exactly.
- A shell painted on the outside (a boat's cabin, its doors and windows left bare) comes off
  whole at its foot, inside walls and frames included.
- Paint that winds around the model (a ball sunk into a joint) is cut along a surface
  stretched across its border, so the part always fits back on.
- Colors that touch each other come off as one piece and are split between the colors.
- Sloppy paint is fine: paint up to 0.5 mm over or short of an edge snaps to it, and stray
  specks are cleaned up.
- Every part is a closed mesh, and "Split to objects" gives no loose fragments.

## Joining the parts
- **Dowel joints** (Normal): where a color part sits on the base, both get matching blind
  holes, and 3 mm dowels are added as objects of their own, in the base's filament. The dowels
  print lying down. **Snug**, **Normal** and **Loose** set the play between dowel and hole
  (0.10, 0.15 and 0.25 mm on the radius). Which one fits depends on your printer and filament,
  so start with Normal. **Off** leaves the parts without holes, for glue. Parts too small or
  too thin get no dowel.
- **Lay color parts flat** (on): each color part is turned to print on the flat face that met
  the base, or on the flat face that needs the least support. The base keeps the model's
  orientation.

## Surface paint
Painted regions that wrap a shape (a sleeve, an eye) are cut along their paint border and the
openings closed. For paint on a smooth surface, you can choose:
- **Cut** it along its border (the default); paint that encloses no volume stays painted;
- **Raise** it as a layer on top, 0.2 to 5 mm thick;
- **Inlay** it into the base, flush. Paint inside an engraving fills it.

## Options
**Buried parts, take out whole** (off): a ball sunk past its middle comes out whole, and the
base is cut through it so the ball fits between the two halves of its socket.

## Print settings
After a split that prints in two or more filaments, the tab lists print settings to change.
For now that is the prime tower: when the active process preset has it off, **Apply** asks
first and then turns it on. The preset is changed, not saved.

## Notes
- Windows is the tested platform. Adding the parts to the plate is Windows only; elsewhere,
  import `<object>_split.3mf` from the plugin's folder with File → Import.
- The plugin installs numpy, manifold3d and scipy. It asks once for permission to start a
  background thread.
- License: GPL-3.0-or-later.
