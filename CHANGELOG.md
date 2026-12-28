# Changelog

## 1.6.0 (2026-12-29)
The fit test is new and in beta: it has not been printed yet, and the dowel numbers are still
those of 1.4.0.

- **Print a fit test (beta).** A button under the dowel setting writes
  `color-split-dowel-fit-test.3mf` and opens its folder. It needs no split, and nothing is added
  to your plate. The file holds two bars, one with its sockets on top and one with them on the
  bed, and six dowels. Each socket is marked **S**, **N** or **L** (Snug 0.10 mm, Normal
  0.15 mm, Loose 0.25 mm), and one, two or three notches in the side say the same. Print it
  with the filament and settings you plan to use, pick the fit you like, and split again. Tell
  us how it fits: the three values are not tuned on real prints yet.
- **The tab says which plates change filament.** With "Open as a project", a plate whose parts
  keep no paint prints with one spool. A plate with paint left on a part still changes
  filament; the tab now names it ("Check plate 2 before printing") instead of promising one
  filament on every plate. The note stays after the parts have landed.
- **When the file does not open by itself**, the tab says how to open it the way you chose:
  File → Open Project for the plates, or File → Import and "Import geometry only" for one
  plate. It names the file that was really written and says whether its path was copied to the
  clipboard.
- After "Add to this plate", the tab speaks of one plate and its filament changes, not of
  several plates.

## 1.5.0 (2026-12-25)
Checked in OrcaSlicer 2.5.3; the dowel fit has not been tried in a real print, and its numbers
are those of 1.4.0.

Pressing Split now shows the result first. What goes on the plate, and how, is the next step.

- **See the split before anything lands.** The tab shows the model in 3D with its paint. After
  Split, the parts come apart with a slider, each numbered; pointing at a color in the list
  shows its part. Nothing on the plate changes until you choose how the parts come in.
- **One plate per filament.** "Open as a project" opens the parts as a project with a named
  plate for each filament, the base's first with the dowels on it. Print the plates one after
  another with one spool each: no filament changes, nothing flushed. OrcaSlicer asks to save an
  unsaved project before it opens this one.
- **Or beside your model.** "Add to this plate" places the parts clear of the original instead
  of on top of it, and leaves the prime tower its room. When there is no room beside what
  stands on the plate, nothing is sent and the tab says so. After it lands, the tab says what
  really arrived, read from OrcaSlicer's object list, and what is left to do.
- **An assembly guide** with every split: one HTML file that opens in any browser, also on a
  phone. It lists what to print in which filament and shows, step by step, which part goes
  where and with which dowel. It can be printed on paper.
- **Every color says what happens to it.** Which part it becomes, how it is joined, or why it
  stays painted on the base. Where Raise or Inlay would make a part of it, a button next to
  the color does it.
- **Supports only where a part needs them.** A part that cannot stand on the bed without
  support gets it switched on for itself. Before, such a part could stop the whole slice.
- **About a third faster**: 20.6 s instead of 30.7 s for the sample cactus, with the same STL
  files byte for byte. The tab names the step, counts the cuts and can cancel between them.
- The prime tower is suggested only where filament really changes: when the parts are on one
  plate.
- OrcaSlicer no longer asks whether a tiny part "is in inches" when the parts join a plate.
- Hair-thin slivers of a removed color (under 0.2 mm wide) and specks of it (under 1 mm²) no
  longer stay painted along the seam. Each one made the slicer change filament on the base.
  The shape of the parts does not change.
- The setting "Add parts to the plate" is gone: the two buttons after the split replace it.
  "Cut" for surface paint is now called "Cut out". All other settings keep their meaning.
- **Every patch of a color is cut out.** A color painted as several separate spots on another
  color's part (the white spots of a mushroom's red cap) was dropped: no part, and no paint on
  the red one either. Each spot is a piece now; one that cannot be cut out stays painted,
  also when larger patches of the same color do come out.
- **No loose bits of the wrong color.** A thin rim or a tip that a cut leaves hanging on nothing
  joins the color it is painted in. It used to be left in the base part.
- The colors stay on screen while a model is split again. The tab went gray and said "No painted object
  on the plate" until the split was done.
- Pieces are numbered 1, 2, 3 without gaps, also where cutting leaves empty shells behind.
- **No endless split.** A model with triangles that have no area could keep the split running
  until the memory was full. A flat, empty shell no longer stops a whole model either.
- **It says what the plate holds.** After a split the tab says that the new parts are not on the
  plate yet, or that parts of an earlier split, such as those in a project saved with 1.4.0, are
  still there and would print twice.

## 1.4.0 (2026-12-10)
Published on Orca Cloud (review: Low risk) and on GitHub as release v1.4.0. Checked in
OrcaSlicer 2.5.3; the dowel fit has not been tried in a real print.

Color Split now makes parts to print apart and join.

- **Each part is an object of its own**, on its own filament, resting on the bed. The parts are
  set out in rows, 5 mm apart, as wide as the printer's bed. Before, all parts came as one
  object, aligned.
- **Dowel joints** (setting, Normal). Where a color part sits on the base, both get matching
  blind holes, and 3 mm dowels are added as objects of their own in the base's filament. A
  part wide enough gets two, so it cannot turn; parts too small or too thin get none. The
  holes are 2.5 to 4 mm deep, as deep as the thinner part allows, with 1.2 mm of wall kept
  around them and mouths 0.3 mm wider. The dowels print lying down, on a flat cut along them.
  Snug, Normal and Loose set the play between dowel and hole (0.10, 0.15 and 0.25 mm on the
  radius); Off leaves the parts without holes. Which play fits depends on the printer and the
  filament.
- **Lay color parts flat** (setting, on). In the project, each color part is turned to print
  on the flat face that met the base, or on the flat face that needs the least support. The
  base and the STL files keep the model's orientation.
- **Print settings to change.** After a split that prints in two or more filaments, the
  result card lists print settings to change. The only one so far is the prime tower: it is
  suggested when the active process preset has it off. Apply asks yes or no, naming the
  preset, then turns it on. The preset is changed, not saved. No filament settings are written.
- **The result card's first step is to delete the original.** OrcaSlicer centers every
  imported file on the bed, so with "Import geometry only" the parts lie on top of the
  original, and it would print with them. With "Open as project" they replace the plate.
- Adding the parts no longer opens OrcaSlicer's "generated by an old OrcaSlicer version" box:
  the project names the running OrcaSlicer's version.
- Fix: adding the parts to the plate no longer clears the result card, neither while
  OrcaSlicer's load dialog is open nor when the parts replace the plate.
- Fix: a fresh install could not split a painted feature. The plugin asked for any manifold3d.
  On 2026-12-10 a fresh install took 4.0.0, which has dropped an option the cutter uses; on
  2026-12-07 it still took a 3.x. The wheel now asks for manifold3d 3.5.4 or later, below 4.
- The note about dowels no longer says that no glue is needed: the fit is not tried in a print.
- The command line gains `--dowels off|snug|normal|loose` and `--keep-orientation`.
- The logo and the tab icon use the Kobalt palette shared by the plugin family.
- The wheel to try before a release is built by `tools/build_wheel.py --outdir dist`, so its
  METADATA has LF line endings like the release wheel's.

Tests on 2026-12-10: 163 passed, 1 skipped, 1 expected failure (manifold3d 3.5.4).

Checked on 2026-12-10 in OrcaSlicer 2.5.3, in a throwaway copy that installs the release wheel
and its packages anew (the package index gives manifold3d 3.5.5 for the new requirement):
- `tests/inapp/print-ready-parts.json`, once per load choice. "Open as project": no notice, 7
  objects (base, 3 color pieces, 3 dowels) replace the plate, and the result card with its
  prime tower row stays. "Import geometry only": no dialog at all, the 7 parts land centered
  on the bed on top of the original, and OrcaSlicer warns that objects are too close until
  the original is deleted.
- `tests/inapp/apply-prime-tower.json`: the row appears after a two-filament split, Apply then
  No changes nothing, Apply then Yes turns the tower on.
- `tests/inapp/plate-keeps-advice.json`: the card and its suggestions stay while the parts load.
- `tests/inapp/release-shots.json`: the pictures for the listing and the guide. The sample's
  seven parts slice together on one plate: 65 filament changes, 24.27 g, 2 h 5 min. Its three
  color parts alone, on a plate of their own: one filament, 1.88 g, 14 min, no prime tower.
- `tests/inapp/fit-plate.json`: the fit test plate in `prints/` opens and slices (4.96 g,
  18 min).

Not verified: the dowel fit in a real print; the lay-flat turn inside OrcaSlicer (the sample's
parts already stand flat; unit tests cover the turn); anything with manifold3d 4.

## How-to guide (2026-11-26)
- A step-by-step guide with screenshots, `docs/how-to/` (README.md and index.html), is on GitHub
  at https://github.com/barismert98/orcaslicer-color-split/blob/main/docs/how-to/README.md and linked from the Orca Cloud description. No plugin change; still 1.3.1.

## 1.3.1 (2026-11-10)
Published on Orca Cloud (review: Low risk) and on GitHub as release v1.3.1.

- American English throughout the tab, messages and documents. Nothing else changed.

## 1.3.0 (2026-11-09)
Published on Orca Cloud (review: Low risk). The user tried it in OrcaSlicer and liked it.

- New tab design: one row per color found on the model, with its real filament color and its
  measured share of the surface, next to what Color Split will try. After the split the same row
  says what came out: the part written, or that the color stayed painted.
- The tab reads the object's colors before the split, so you see them before pressing Split.
- The finished view leads with the next step; settings fold away after a split.
- The tab icon is the slid-disc logo.
- Fix: a failed read no longer leaves the temporary project locked on Windows.

## 1.2.0 (2026-11-08)
- New default: painted regions on smooth surfaces (sleeves, trousers, eyes) are cut along their
  paint border and the openings closed, instead of staying on the base as surface paint. Paint
  that encloses no volume (a flat patch) or whose border does not close stays on the base.
- A color too thin to be a part stays painted on the part around it, with a note.

## 1.1.1 (2026-11-08)
- Fix: paint that stays on the base (surface paint) was lost in the split project, so the copy
  added to the plate came out in one color. The base now keeps it, brush detail included.
- Fix: models with heavily subdivided paint ran out of memory while the mesh was prepared; that
  step now uses far less memory and is much faster.
- The wheel's METADATA has LF line endings, so OrcaSlicer stores a clean name and version.

## 1.1.0 (2026-11-08)
- New: a shell painted on the outside (a boat's cabin with bare door and window frames) comes
  off whole at its foot, with its inside walls and frames, instead of staying on the base as
  surface paint.
- A base-color part standing on a cut-off part (a chimney on the cabin roof) comes off as a
  part of its own.
- Paint on the inside of a cut-off part is no longer reported as surface paint left on the base.
- Known limit: when every edge of such a shell is sharp, a bare frame standing proud of its
  wall can stay on the base.

## 1.0.1 (2026-11-07)
- Fix: with Raise or Inlay, thin color layers that touch along an edge (a Benchy cabin painted
  outside) failed to export ("open or shared edges would remain"). The export now separates
  such copies until the STL is watertight.

## 1.0.0 (2026-11-07)
First public release.

- **Color Split tab**, next to Prepare and Preview. It has the object, surface paint and
  buried-part options, progress with cancel, and a result panel with each part's filament,
  pieces and size. The same split is in the Plugins menu as a dialog.
- **Parts added to the plate** as one object, each part on its own filament, unsaved
  (Windows). Elsewhere, or if that is not available, import `<object>_split.3mf` with Ctrl+I.
- **Feature cut**: a painted feature comes off along the sharp edge it stands on. The cap
  follows the base surface under it, however curved.
- **Film cut**: paint that winds around the model is cut along a surface stretched across its
  border; the part is never trapped.
- **Touching colors** come off as one feature and are split between the colors.
- **Separately modeled bodies** painted all over are taken as they are.
- **Surface paint**: keep painted, raise, or inlay, 0.2 to 5 mm. Painted engravings are filled
  flush.
- **Buried parts** (option): a ball sunk past its middle comes out whole, and the base is cut
  through it.
- **Robust to real paint and meshes**: paint snaps to edges within 0.5 mm, specks are cleaned,
  small mesh defects are repaired, and parts keep their own filaments.
- **Output**: watertight parts with no loose fragments, plus STLs and a project 3MF in the
  plugin's folder.
