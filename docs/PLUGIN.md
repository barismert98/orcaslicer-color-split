# Color Split

Turn a color-painted model into separate parts, one per color, and print each color on its own.
You need no multi-material unit, and there is no purge waste: the parts come with matching
holes and printed dowels to join them.

## How to use
1. Paint the model with OrcaSlicer's color painting tool.
2. Open the **Color Split** tab, pick the object and press **Split**.
   Nothing on the plate changes yet: the tab shows the parts, and says what each color becomes.
3. Press **Open as a project** to get one plate per filament. If OrcaSlicer asks, save your
   project, then choose **Open as project**. Print the plates one after another, with one spool
   each.
   Or press **Add to this plate** to keep working in the open project. If OrcaSlicer asks,
   choose **Import geometry only**. The parts come in next to the original; delete the original
   or move it to another plate, so it does not print with them. Without room beside it, nothing
   is added and the tab says so.
4. The parts are unsaved: save the project to keep them.
5. After printing, press **Open assembly guide**: it shows which part goes where and with which
   dowel. Press the dowels into the holes and push the parts together.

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
  too thin get no dowel and are glued on.
- **Lay color parts flat** (on): each color part is turned to print on the flat face that met
  the base, or on the flat face that needs the least support. The base keeps the model's
  orientation. A part that cannot stand without support gets it switched on for itself.

## Surface paint
Painted regions that wrap a shape (a sleeve, an eye) are cut along their paint border and the
openings closed. For paint on a smooth surface, you can choose:
- **Cut out** along its border (the default); paint that encloses no volume stays painted;
- **Raise** it as a layer on top, 0.2 to 5 mm thick;
- **Inlay** it into the base, flush. Paint inside an engraving fills it.

## Options
**Buried parts, take out whole** (off): a ball sunk past its middle comes out whole, and the
base is cut through it so the ball fits between the two halves of its socket.

## Print settings
When the parts are on one plate in two or more filaments, the tab lists print settings to
change. For now that is the prime tower: when the active process preset has it off, **Apply**
asks first and then turns it on. The preset is changed, not saved. One plate per filament needs
no tower.

## Notes
- Windows is the tested platform. Adding the parts to the plate is Windows only; elsewhere,
  import `<object>_split.3mf` from the plugin's folder with File → Import.
- The plugin installs numpy, manifold3d and scipy. It asks once for permission to start a
  background thread.
- License: GPL-3.0-or-later.
