# Color Split: How-to guide

Turn a color-painted model into separate printable parts, one per color. Version 1.5.0, OrcaSlicer 2.5.0 or later.

**Contents:** [1. Install and activate](#1-install-and-activate) · [2. Where the tab is](#2-where-the-tab-is) · [3. Your first split](#3-your-first-split) · [4. Key settings](#4-key-settings) · [5. Printing on an X1C with AMS](#5-printing-on-an-x1c-with-ams) · [6. Troubleshooting](#6-troubleshooting)

The screenshots come from OrcaSlicer 2.5.3 with Color Split 1.5.0 and one of the plugin's own sample models, `mushroom_house.3mf`: a mushroom painted in five colors. Only the picture of the tab bar is older.

**Coming from 1.4.0?** Split no longer puts the parts on the plate by itself. It shows them first, and two buttons bring them in: see [step 4](#3-your-first-split).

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

2. **Open the Color Split tab and pick the object.** Only objects with color painting are listed. The tab shows the model in 3D with its paint, and lists each filament with the share of the surface it covers.

   ![The Color Split tab with the painted mushroom house in 3D and its five colors in a list](03-tab-ready.png)

   *Ready to split.*

3. **Press Split and look at the parts.** The tab names the step it is on, and **Cancel** stops it. When it is done, pull the slider from **Together** to **Apart**. Drag the model to turn it, and point at a color in the list to see its part. Each row says what the color became, how it is joined, or why it stays painted on the base.

   ![The split mushroom house pulled apart, with a numbered part for each piece and the list of colors beside it](05-done.png)

   *The parts pulled apart. Nothing on the plate has changed yet.*

4. **Choose how the parts come in.** There are two ways, and OrcaSlicer asks how to load the file each time.

   **Open as a project** gives each filament a plate of its own, with the dowels on the base's plate. In OrcaSlicer's question choose **Open as project**. This replaces the project you have open, and OrcaSlicer offers to save that one first. Slice all plates and print them one after another, one spool each: no filament changes and nothing flushed.

   ![OrcaSlicer with the parts of the mushroom house on five plates, sliced](11-plates.png)

   *One plate per filament, sliced.*

   **Add to this plate** keeps your project and puts the parts beside the model. In OrcaSlicer's question choose **Import geometry only**. Parts of different colors then share a plate, so an AMS still changes filament. **Delete the original model** before you slice, or it prints together with its parts: select it in the object list and press `Delete`.

   ![The parts of the mushroom house on the plate, beside the painted original](10-parts.png)

   *The parts beside the painted original.*

   Afterwards the tab says what is on the plate and what is left to do.

5. **Save the project.** The parts are not in your project file until you save. The STL files and the ready-made projects also stay in the output folder, which **Open the folder with the STL files** shows.

6. **Print and join.** **Open assembly guide** opens a page in your browser with what to print in which filament, and which part goes where, step by step. It is one file, so you can send it to your phone or print it on paper. Press the dowels into the base, then push the color parts onto them. If a dowel hole has support in it, clear it first. Parts that say they have no dowel are glued.

### Splitting the same model again

Parts of an earlier split stay on the plate until you delete them. This is also true for a project saved with Color Split 1.4.0. The tab says so after the new split. Delete the old parts before you add the new ones, or both print.

## 4. Key settings

| Setting | What it does | Default |
| --- | --- | --- |
| **Surface paint: Cut out** | Painted regions are cut along their paint border and the opening is closed. Flat paint that encloses no volume stays painted on the base. | On |
| **Surface paint: Raise** | Surface paint becomes a part on top of the surface, the set thickness tall. | |
| **Surface paint: Inlay** | Surface paint sinks into the base as a flush inlay. Painted engravings are filled. | |
| **Thickness** | For Raise and Inlay, 0.2 to 5 mm. | 0.6 mm |
| **Take out buried parts whole** | A ball sunk past its middle comes out whole, and the base is cut through it so the ball fits between the two halves of its socket. | Off |
| **Dowels** | Matching blind holes in the base and in each color part, and 3 mm dowels as objects of their own, printed lying down. Snug, Normal and Loose set the play between dowel and hole: 0.10, 0.15 and 0.25 mm on the radius. Off leaves the parts without holes. | Normal |
| **Lay color parts flat** | Turns each color part to print on the flat face that met the base, or on the flat face that needs the least support. The base keeps its orientation. | On |

After a split the settings fold into one line. Click it to open them again.

When the parts are on one plate in two or more filaments and the prime tower is off in the active process preset, the tab offers to turn it on. **Apply** asks first. The preset is changed, not saved.

## 5. Printing on an X1C with AMS

Tested setup: Bambu Lab X1 Carbon, 0.4 mm nozzle, `0.20mm Standard @BBL X1C`, Bambu PLA Basic in two AMS slots, Cool Plate SuperTack, prime tower on.

### One plate per filament

This is what **Open as a project** makes. There are no filament changes, so nothing is flushed and no prime tower is needed. For the sample cactus, `potted_cactus.3mf`, OrcaSlicer reported:

| | Filament | Filament changes | Time |
| --- | --- | --- | --- |
| Painted model with AMS | 41.97 g, of which 19.17 g is waste | 69 | 2 h 47 min |
| Split, one plate per filament | about 24.3 g | 0 | 1 h 19 min |

The times are the slicer's estimates. Changing the spool and the plate between prints is not in them.

### All parts on one plate

This is what **Add to this plate** makes. Each part has its own filament, but parts of different colors share layers, so the AMS still changes filament and flushes. For the small sample `split_test.3mf` in two filaments, that came to 12.27 g of parts, 8.58 g flushed and 3.42 g of prime tower, with 65 filament changes in 2 h 5 min.

![Preview of the small sample's parts on one plate with the prime tower and a filament summary](09-preview.png)

*The small sample on one plate with the prime tower, sliced with Color Split 1.4.0. Its parts are the same in 1.5.0.*

### Tips

- **Prime tower:** keep it on while different colors share a plate. It stabilizes the nozzle after each swap. In this preset it is 35 mm wide with a 3 mm brim and a 45 mm³ prime volume. Leave space on the plate for it.
- **Cool Plate SuperTack:** select it as the plate type, so the bed temperature matches. With Bambu PLA Basic the preset uses 45 °C for every layer, and 220 °C for the nozzle.
- **Supports:** a part that cannot stand on the bed without support gets it switched on for itself. The other parts print without.
- **Small pieces:** a color can come out as several small pieces, like the spots on the mushroom's cap. Check the Preview for pieces that need a brim before printing.
- **Paint that stays on the base** still prints in color, so it still causes filament changes. Raise or Inlay turns it into a part, and the tab has a button for that next to the color.

## 6. Troubleshooting

**The plugin does not activate, or the Color Split tab never appears**

On first activation OrcaSlicer downloads numpy, manifold3d and scipy from the Python Package Index (PyPI) with its bundled `uv`. This needs internet access and takes about 10 to 20 seconds.

> [!NOTE]
> **Known failure mode, not yet confirmed.** Activation can fail when the computer is offline, behind a proxy, or when a firewall blocks `uv`.

What to try:

1. Get online, or allow OrcaSlicer and `uv.exe` (in OrcaSlicer's `resources\tools\uv` folder) through the proxy or firewall.
2. Restart OrcaSlicer and activate the plugin again.
3. If it still fails, open **Help → Show Configuration Folder**, then the `log` folder, and send the newest `debug_…` file, or the lines around “Installing Python packages via uv”.

**“No painted object on the plate.”**
Paint the object with the color painting tool first, then press ↻ next to the object list.

**“The object's mesh is not closed.”**
Repair it first: right-click the object, choose Fix model, and split again.

**A color stays painted on the base**
Its paint encloses no volume, or it is too thin to be a part. The color's row says which. For flat paint, the button next to it makes a raised or inlaid part.

**The dowels are too tight or too loose**
Split again with **Dowels** set to Loose when the dowels are too tight, or to Snug when they fall out. Off gives parts without holes, to glue.

**The parts are not on the plate**
They come in only when you press **Open as a project** or **Add to this plate** after the split. The buttons load files into OrcaSlicer on Windows. On other systems, or when loading failed, open a file from the output folder yourself: `<object>_plates.3mf` with File → Open Project, or `<object>_parts.3mf` with File → Import → Import 3MF/STL (`Ctrl`+`I`).

**Everything came in on one plate**
The question was answered with **Import geometry only**. Press **Open as a project** again and choose **Open as project**.

**OrcaSlicer says an object “has floating regions”**
The notice is about the shape of that part, and the slice still goes through. It appears for the base of the sample cactus, where the only region that starts in mid-air is a sliver of 0.05 mm² at the edge of the mouth. Look at that part's layers in the preview before you turn on supports for it.

**A part says it has no dowel**
The surface where it meets the base is too small or too thin for a dowel. Glue it in place.

---

Color Split is free and open source, GPL-3.0-or-later. Source, issues and releases: [github.com/barismert98/orcaslicer-color-split](https://github.com/barismert98/orcaslicer-color-split).
