# Color Split: How-to guide

Turn a color-painted model into separate printable parts, one per color. Version 1.4.0, OrcaSlicer 2.5.0 or later.

**Contents:** [1. Install and activate](#1-install-and-activate) · [2. Where the tab is](#2-where-the-tab-is) · [3. Your first split](#3-your-first-split) · [4. Key settings](#4-key-settings) · [5. Printing on an X1C with AMS](#5-printing-on-an-x1c-with-ams) · [6. Troubleshooting](#6-troubleshooting)

The screenshots on this page come from OrcaSlicer 2.5.3 with Color Split 1.4.0, using the plugin's own sample model `examples/split_test.3mf`: a plate with a painted chimney, a painted box, a painted stripe and a box under a bridge. The pictures of the tab bar, the painted sample, the progress panel and the import dialog are older, from Color Split 1.3.1 on OrcaSlicer 2.5.2: filament 2 is red in them and black in the newer ones.

## 1. Install and activate

1. Open the Color Split page on Orca Cloud and press **Subscribe**.
2. Sign in to OrcaSlicer 2.5.0 or later with the same account.
3. Activate the plugin on the Plugins tab.
4. On first activation OrcaSlicer installs the libraries the plugin needs (numpy, manifold3d and scipy) with its bundled `uv` tool. This needs internet access and took about 8 seconds in our test. The plugin then asks once for permission to start a background thread, so a split does not freeze the window.

## 2. Where the tab is

A **Color Split** tab appears in OrcaSlicer's top bar, next to Prepare, Preview, Device, Project and Calibration.

![OrcaSlicer's top bar with the Color Split tab after Calibration](01-tab.png)

*The Color Split tab sits at the end of the top bar.*

The same split is also in the Plugins menu as a dialog. This guide uses the tab, which also shows the colors before you split and the result afterwards.

## 3. Your first split

1. **Paint the model.** On the Prepare tab, select the object and use OrcaSlicer's color painting tool (`N`). Give each region the filament it should print in. Unpainted surface stays with the object's own filament and becomes the base.

   ![The sample model on a Cool Plate SuperTack, with red paint on a chimney, a box and a stripe](02-painted.png)

   *The sample: white base (filament 1) with red paint (filament 2).*

2. **Open the Color Split tab and pick the object.** Only objects with color painting are listed. The tab reads the colors straight away: each filament, its real color, and how much of the surface it covers. The right side says what Color Split will try for each color.

   ![The Color Split tab listing Base at 87.6% and Filament 2 at 12.4% of the surface, with settings on the right](03-tab-ready.png)

   *Ready to split: base 87.6% of the surface, filament 2 12.4%.*

   Not every color can become a part. Flat paint that encloses no volume, and colors too thin to stand alone, stay painted. The tab tells you which ones after the split.

3. **Press Split.** The button carries the object's name. Progress shows the real steps: reading the project, decoding paint, building parts, writing files. **Cancel** stops it, and nothing is written.

   <img src="04-splitting.png" alt="The right column during a split: Splitting split_test, Step 1 of 4: Reading project" width="220">

   *Step 1 of 4 while splitting.*

4. **Read the result.** Each row now says what came out: the part written, its pieces and volume, or that the color stayed painted. Notes below explain anything special.

   ![The finished split: a row for the base and one for filament 2 with the parts made, notes, and an Added to the plate panel with the next steps](05-done.png)

   *The sample gives a base, three color pieces and three dowels. The stripe painted on the flat top stays painted on the base. The output folder is hidden here.*

5. **Choose “Import geometry only”.** With **Add parts to the plate** on, OrcaSlicer may ask how to load the parts. Pick **Import geometry only** and press OK. **Open as project** replaces your current project with the parts.

   ![OrcaSlicer's Drop project file dialog with Import geometry only selected](06-import-geometry.png)

   *Keep “Import geometry only”.*

6. **Delete the original first.** The parts land in the middle of the plate, on top of the original, and OrcaSlicer warns that objects are too close. The original would print together with the parts, so delete it: select the entry with your model's name in the object list and press `Delete`. The result panel lists this as its first step.

   ![The parts on top of the original on the plate, with OrcaSlicer's warning that an object is too close to others](08-overlap.png)

   *The parts on top of the original, and OrcaSlicer's collision warning.*

7. **Check the parts.** Each part is now an object of its own, on its own filament: the base, every color piece, and the dowels. The color parts lie flat on the bed, and the parts sit in rows. Slice them together, or give each color a plate of its own (see section 5).

   ![The sample's parts on the plate after the original is deleted: the base, three color pieces and three dowels](10-parts.png)

   *The sample's parts with the original deleted.*

8. **Save the project.** The parts are not saved until you save. The STL files and the split project also stay in the output folder, which **Open folder** shows.

9. **Join the printed parts.** Press a dowel into each hole of the base, then push the color parts onto the dowels. If the dowels are too tight or too loose on your printer, split again with another **Dowel joints** setting.

## 4. Key settings

| Setting | What it does | Default |
| --- | --- | --- |
| **Surface paint: Cut** | Painted regions are cut along their paint border and the opening is closed. Flat paint that encloses no volume stays painted on the base. | On |
| **Surface paint: Raise** | Surface paint becomes a part on top of the surface, the set thickness tall. | |
| **Surface paint: Inlay** | Surface paint sinks into the base as a flush inlay. Painted engravings are filled. | |
| **Thickness** | For Raise and Inlay, 0.2 to 5 mm. | 0.6 mm |
| **Take out buried parts whole** | A ball sunk past its middle comes out whole, and the base is cut through it so the ball fits between the two halves of its socket. | Off |
| **Dowel joints** | Matching blind holes in the base and in each color part, and 3 mm dowels as objects of their own, printed lying down. Snug, Normal and Loose set the play between dowel and hole: 0.10, 0.15 and 0.25 mm on the radius. Off leaves the parts without holes. | Normal |
| **Lay color parts flat** | Turns each color part to print on the flat face that met the base, or on the flat face that needs the least support. The base keeps its orientation. | On |
| **Add parts to the plate** | Places the parts on the plate, each as an object of its own (Windows). Turned off, or on other systems, import `<object>_split.3mf` from the output folder with File → Import → Import 3MF/STL (`Ctrl`+`I`). | On |

After a split the settings fold into one line. Click it to open them again.

After a split that prints in two or more filaments, the result panel also lists **Print settings to change**. For now that is the prime tower: when the active process preset has it off, **Apply** asks first and then turns it on. The preset is changed, not saved.

## 5. Printing on an X1C with AMS

Tested setup: Bambu Lab X1 Carbon, 0.4 mm nozzle, `0.20mm Standard @BBL X1C`, Bambu PLA Basic in two AMS slots, Cool Plate SuperTack, prime tower on.

![Preview of the sliced split parts on a Cool Plate SuperTack with the prime tower and a filament summary](09-preview.png)

*The split parts of the sample, sliced on one plate with the prime tower.*

### The parts together on one plate

Each part is on its own filament, but parts of both colors share layers, so the AMS still swaps filament. For the sample, OrcaSlicer reported:

| | Model | Flushed | Prime tower | Total |
| --- | --- | --- | --- | --- |
| Filament 1 (white) | 10.31 g | 4.23 g | 2.13 g | 16.66 g |
| Filament 2 | 1.96 g | 4.36 g | 1.29 g | 7.61 g |
| **Total** | **12.27 g** | **8.58 g** | **3.42 g** | **24.27 g** |

That is 65 filament changes and 2 h 5 min in total, of which 7 min 15 s is preparation.

### Tips

- **Fewer swaps:** a plate that holds parts of only one color has no filament changes and needs no prime tower. Printing the base on one plate and the colored parts on another trades the flush waste above for a second print. For the sample, the three color parts alone sliced to 1.88 g and 14 min, with no prime tower and nothing flushed. Each part is an object of its own, so add a plate and move the color parts to it. The dowels are in the base's filament and stay with the base. Join the parts afterwards with the dowels.
- **Prime tower:** keep it on while both colors share a plate. It stabilizes the nozzle after each swap. In this preset it is 35 mm wide with a 3 mm brim and a 45 mm³ prime volume. Leave space on the plate for it.
- **Cool Plate SuperTack:** select it as the plate type, so the bed temperature matches. With Bambu PLA Basic the preset uses 45 °C for every layer, and 220 °C for the nozzle.
- **Small pieces:** a color can come out as several small pieces (three in the sample). Check the Preview for pieces that need a brim before printing.
- **Painted stripes:** paint that stays on the base still prints in color, so it still causes swaps. Raise or Inlay turns it into a part.

## 6. Troubleshooting

**The plugin does not activate, or the Color Split tab never appears**

On first activation OrcaSlicer downloads numpy, manifold3d and scipy from the Python Package Index (PyPI) with its bundled `uv`. This needs internet access and takes about 10 to 20 seconds.

> [!NOTE]
> **Known failure mode, not yet confirmed.** Activation can fail when the computer is offline, behind a proxy, or when a firewall blocks `uv`.

What to try:

1. Get online, or allow OrcaSlicer and `uv.exe` (in OrcaSlicer's `resources\tools\uv` folder) through the proxy or firewall.
2. Restart OrcaSlicer and activate the plugin again.
3. If it still fails, open **Help → Show Configuration Folder**, then the `log` folder, and send the newest `debug_…` file, or the lines around “Installing Python packages via uv”.

**“No object on the plate has color painting.”**
Paint the object with the color painting tool first, then press ↻ next to the object list.

**“The object's mesh is not closed.”**
Repair it first: right-click the object, choose Fix model, and split again.

**A color shows “Stayed painted”**
Its paint encloses no volume, or it is too thin to be a part. The notes say which. For flat paint, choose Raise or Inlay and split again.

**The dowels are too tight or too loose**
Split again with **Dowel joints** set to Loose when the dowels are too tight, or to Snug when they fall out. Off gives parts without holes, to glue.

**The parts are not on the plate**
Import `<object>_split.3mf` from the output folder with File → Import → Import 3MF/STL (`Ctrl`+`I`). When adding them failed, the tab says so and puts that path on the clipboard.

---

Color Split is free and open source, GPL-3.0-or-later. Source, issues and releases: [github.com/barismert98/orcaslicer-color-split](https://github.com/barismert98/orcaslicer-color-split).
