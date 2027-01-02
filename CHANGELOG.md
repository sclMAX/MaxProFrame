## Changelog

* Unreleased

  - **FreeCAD 1.1.4 is safer when something else closes a MaxProFrame panel.** Extend / Cut, Notch, Interlock, Folded Bar, Profile Pattern and Drill Hole recomputed the project while FreeCAD was deleting their panel, the cause of the crash that 1.23.1 fixed in End Miter. They now wait until the panel is gone.
  - **Manage Profile Libraries opens at once.** The window waited for every library to be read and every custom profile to be drawn, a second or more with a library in a cloud or network folder. Now it shows first and then reads them; each custom profile has a gray block until its section is drawn. Opening it again draws only the sections that changed.

* v1.23.1 (2027-01-01)

  This version fixes three errors and makes End Miter faster. The pieces of the projects you already have do not change, but for a Notch left at the origin, which goes back to its place.

  - **A size with an unknown value no longer blocks Create Profile.** When a size of a library of your own, or one you were given, had a value MaxProFrame does not use, or a text where a number goes, choosing it left the panel without answering. The size is now used without that value, and the Report view names it.
  - **End Miter is more than twice as fast, and holds on better to what you draw on it.** A miter you make from now on takes about 40 % of the time to recompute and gives the same piece. Sketches on its faces no longer lose them when the frame gets longer or the gap changes, and an Extend / Cut or a Profile Pattern that goes by one of its faces follows it when its section gets wider, where before it went in error. The miters you already have keep their way, for the holes and cutouts made on them not to move, and are a little faster too.
  - **FreeCAD 1.1.4 no longer closes by itself when something else closes the End Miter panel** while it shows a miter on a Folded Bar.
  - **Profiles recompute a little faster**, more so with many edges, such as the V-slot: the length of each piece is found in half the time.
  - **Recompute MaxProFrame objects recomputes each piece once.** A piece that others are made from was recomputed again for each of them.
  - **A Notch whose target does not reach the profile leaves it in its place.** The piece stayed whole, but it was drawn turned at the origin. Recompute the project to put back one you already have.

* v1.23.0 (2026-12-31)

  This version repairs the projects that were saved while MaxProFrame was not loaded, and makes Create Profile and Notch faster. Nothing changes in the projects you already have, but for the damaged ones it repairs.

  - **Projects saved while MaxProFrame was not loaded are repaired.** When an update of the addon failed, FreeCAD opened your projects without it, and saving one left its pieces dead: they kept their shape but no longer followed your changes. Now MaxProFrame repairs them when you open the project with the workbench active, or activate it, and tells you how many it repaired: recompute the project, check it and save it to keep the repair. A piece it does not recognize for sure is left as it is and named. Pieces you had hidden may show again.
  - **Create Profile is much faster with many edges.** Each edge you picked made every preview again, and so did each value you changed, so picking 40 edges one by one added up to more than half a minute of waiting. Now only the new or changed pieces are made: the same 40 edges take a few seconds.
  - **Notch is several times faster.** Each notch took from half a second to about two seconds on a tube every time it was recomputed. A notch you make from now on takes a fraction of that and gives the same piece. The notches you already have stay as they were, for the holes and cutouts made on them not to move.

* v1.22.0 (2026-12-30)

  This version folds bars and frames that have bent tubes, gives the straight bar to cut of any bent piece, and corrects its length for the stretch of your bender. **Two things can change in projects you already have**: folded bars that are left and right hand, or have their holes in other places, get their own ID, so run Populate IDs and make their lists again; and a Folded Bar that was in error because one of its tubes was bent now folds.

  - **Folded Bar takes bent tubes.** A bar, open or a closed frame, can now have tubes bent over arcs, folded at their straight ends, with the bends in any plane. In a frame of two tubes the corner nearest your click folds and the other one stays open; **Remove** swaps them. Holes and cutouts can be on the bends too: the folded bar has them where you drew them, and the straight one with the shape you drew and their center in place. Unfold Bar lays the bends out too, and the length, the BOM, the cut list and the Piece Table include them, with the radius and angle of each. Bars bent differently, or left and right hand, get their own ID and row. Fingers also work next to a bend. **A Folded Bar that was in error because one of its tubes was bent now folds when it is recomputed.** Refused, with a message that names the tube: a cut on a bend that has no one place on the straight bar or reaches a fold, a **Stepped** open corner in a closed frame with a bent tube, and too little straight between a fold and a bend. See [Tubes with bends in the bar](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md#tubes-with-bends-in-the-bar).
  - **K-factor for bent pieces, with a calculator.** Your bender stretches the metal, so a tube cut to the theoretical length comes out long. Create Profile and Edit Profile now have a K-factor for each bent piece, and a calculator that gives it from a test piece: the length you cut, the length of its outer face measured with a tape, and the angle. It corrects the length to cut, the lists and the straight bar of Unfold Bar, holes included; the drawing does not change. It is 0.5, the center of the tube, until you change it, so no project changes. See [The K-factor of your bender](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md#the-k-factor-of-your-bender).
  - **Unfold Bar gives the straight bar of a bent piece.** Select a profile bent over arcs, or its last trim, cutout or hole, and it makes the tube to cut before bending, with its end cuts, holes and cutouts in their place, to export for a tube laser. A cut on a bend keeps the shape you drew, with its center in place. The bar follows the piece when you change it. See [The straight bar to cut](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md#the-straight-bar-to-cut).
  - **End Miter cuts only the corner you click.** Two pieces that meet at both of their ends, as two bent tubes or a U and the tube that closes it, were mitered at both corners. Now only the corner nearest your click gets the miter; click the pieces near the other corner in a second End Miter to do that one too, with its own Gap. Selected in the tree, both corners are mitered, as before. A corner that a Folded Bar folds is refused with a message; before, the miter cut the fold. The miters you already have do not change.
  - **Left and right Folded Bars no longer share an ID.** Two folded bars that were mirror images had the same ID and one row in the BOM and the cut list, and bars of the same length with their holes in other places shared the row, so one could be cut as the other. Each now has its own. **Projects with such bars change**: run Populate IDs again and make the BOM, cut list and Piece Table again.
  - **Create BOM says which piece is longer than the stock.** With a cut list and a piece that did not fit in the bar, OK wrote only the BOM, showed a Python error in the Report view, and each new OK added another BOM sheet. The panel now names the piece and its length, writes nothing and stays open, so you can change the Stock Length and press OK again.
  - **Attached Link works with several pieces selected.** It made the links and ended in an error. It now makes one link per piece, and Undo removes them together; the attachment editor opens only when you link one piece. The command is also disabled while a panel is open: using it then left an extra link and an error.
  - **AI agents know that Extend / Cut goes up to a bent piece.** The description of the tools still said that it refused one, so an agent could rule out a cut that works since 1.19.0. It now says to give a flat face of one of its straight runs.

* v1.21.0 (2026-12-29)

  This version brings the profiles sold in the USA, in inch sizes. Nothing changes in the projects you already have.

  - **Profiles in inch sizes: the library Metal US.** Square, rectangular and round tube, steel pipe, angles, S beams and C channels with the sizes sold in the USA (`2x2x1/8`, `2x2x11ga`, `1-1/2 STD`, `C4x5.4`), 667 in all. Choose it in Library of Create Profiles, with any units. See [Profiles of the USA](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md#profiles-of-the-usa).

* v1.20.0 (2026-12-29)

  This version works in the units you chose in FreeCAD, inches and feet included, keeps cutouts in place when the beam a profile ends on moves, and warns about lists whose lengths may be old.

  - **MaxProFrame works in the units you chose in FreeCAD.** With inches, feet, centimeters or meters, the length fields of the panels show and take that unit, and also others (`2 in`, `1' 6"`, `12 mm`). The BOM, the cut list and the Piece Table name it in their titles, with weights in lb in the imperial systems, and the Profile Library Manager shows sizes and weights in it (`lb/ft`). Everything is still stored in mm, libraries included, and a length you do not touch stays exactly as it was. In the systems that show mm nothing changes, and Python scripts keep writing lists in mm unless they ask for `user_units=True`. Error messages stay in mm. See [Units](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md#units).
  - **Cutouts on a profile with an Extend / Cut no longer go in error when you move the beam it ends on.** It happened when the cut went from shortening the profile to lengthening it, or the reverse, and went away on putting the beam back. The cutout now stays on its face, in the same place. If its sketch is dimensioned from the end that moved, it is still in error until the beam is back, and the message says so: FreeCAD does not move the sketch with that end. **A cutout that was already repaired by hand can show this error too**: its hole was at the old distance; take the dimension again from the end that stays. Profiles that also have an End Miter work as before.
  - **BOM, cut list, Piece Table and Populate IDs warn when the target of a cut is in error.** FreeCAD does not recompute an End Miter, Extend / Cut or Notch while the piece it is cut against is in error, so its length could be an old one and nothing said so. The Report view now names the cut piece and its target, and the piece gets an ID and a row of its own until you correct the target and make the lists again.

* v1.19.0 (2026-12-28)

  This version cuts and extends profiles up to a bent piece, and corrects cuts, lists and libraries that came out wrong without a warning. **One of those corrections can put a cut of your projects in error: see Extend / Cut to a whole beam, below.**

  - **Extend / Cut up to a bent piece**: click a flat face of one of its straight runs as the target, and the profile, straight or bent, ends there. Two bent pieces can close a frame with butt joints. The whole bent piece, its bends and its ends are not a target, and the panel says what to pick. If the lines or arcs of that piece, or the kind of its section, change so that the face cannot be told, the cut is in error with its last shape until you edit it and pick the face again.
  - **End Miter warns about sections of your own drawn with splines.** Their miters may come out with a wrong length. The panel now says which profiles have one, and to draw the section with lines and arcs. The miters are created as before.
  - **Library Manager: deleting a library of your own could delete another one.** It happened only with libraries saved by old versions, as single `.json` files, after renaming those files by hand. The file name no longer counts: only the name of the library does.
  - **BOM and cut list: the turned sides of a mitered frame of round tube are now in one row.** A side turned about its own axis had its angle written as `@ 45.0` instead of `45.0`, in a row of its own, and could share it with a piece whose ends lean the other way. Sides that are cut the same now share a row, and the **Ends** column shows how both ends lean. A tube whose two ends are cut in different planes keeps its marks. Make your BOM, cut list and Piece Table again to see it.
  - **Extend / Cut to a whole beam with a drill hole or a cutout where the profile meets it.** The profile went in through the opening and ended on the wall behind, inside the beam, without a warning. **This changes projects that have the case when they are recomputed**: the cut is now in error, keeping its shape until you edit it and pick the face to end on: the outer one, or the inner one if the profile does go in. Cuts to a picked face do not change.

* v1.18.0 (2026-12-28)

  This version bends profiles along the arcs of a sketch, tells you in the panel why a piece cannot be made, and can be used from Python scripts and by AI agents. It also corrects cuts and holes that came out wrong without a warning. **Some of those corrections change projects you already have: read the first section before you update.**

  **What changes in projects you already have**

  Only the length of the oval sections named below changes when you open a project; the rest changes when its pieces are recomputed. Keep a copy of the ones that matter, and make their BOM and cut list again after updating.

  - **Before you update: drill holes over a cut piece.** This is for holes made on a trim, a cutout or another hole, on a profile with a bevel. In earlier versions such a hole could jump to the other end of the piece, or go into error, when the bevel or the length changed. If it is in its right place and not in error, there is nothing to do. If not, set the bevel to 0 with the version you have, recompute and save; after updating, set the bevel again. If you have already updated, pick the point of the hole again.
  - **Extend / Cut: profiles that went through the piece they are cut against.** It happened when that piece, selected whole, crossed the profile near its middle.
    - **To find them before you update**: look in the 3D view for profiles that go through their target.
    - **If you never chose the side** (**KeepEnd** on Auto): the cut is in error, "the side to keep is not clear", and asks you to press **Flip side**. Its shape and length do not change until you do, nor does what is made over it.
    - **If you had chosen the side** (**KeepEnd** on Start or End): the profile now ends on the near face, so **its length changes**, usually by the thickness of the target, or more if the target leans.
  - **Extend / Cut to a tube with rounded edges, turned on its own axis.** The profile could end inside the tube or beyond it. It now ends on its outside, so **it gets shorter**, by about the size of the tube. Some of these cuts were in error and now come out.
  - **Extend / Cut with the side chosen and a Gap larger than what it meets**: the whole target if it is a tube or a bar, or the flange if it is an angle, a channel or a beam. The gap was measured from the far face: 51 mm to a 50 mm tube, or 4 mm to a 3 mm flange, left 1 mm. It is now measured from the near face, so **the profile gets shorter by that thickness**: 50 mm or 3 mm in those examples. Check the holes and cuts made near that end: they may be left without material.
  - **The length of oval and other curved sections of your own.** Pieces whose section has no straight side outside (an ellipse, a circle drawn as a spline, curves that meet) and that have a bevel, a miter, a slanted Extend / Cut or a Notch could say too short a length: 300 for an oval bar of 310. They are now measured tip to tip, as round tubes are since v1.17.5. The right length shows as soon as you open the project; make its BOM, cut list and Piece Table again before you cut. Sections with a straight side do not change.
  - **Profiles on an arc become bent.** They were a straight bar of the length of the arc. Now they follow it, and their length is that of the axis through the center of the section.
  - **Drill holes that drill nothing are in error.** They were valid without a word, for example off the piece or inside a larger hole. If only some holes of a pattern miss the piece, it stays valid with a warning. No hole moves or changes its shape.
  - **Cutouts that cut nothing have a warning.** Their shape does not change.
  - **`CuttingAngleA` and `CuttingAngleB` are now those of ends A and B** ([#221](https://github.com/sclMAX/MaxProFrame/issues/221)). On mitered or cut pieces the two values could be swapped. The cut list was right.
  - **The first BOM or cut list you make again goes to a new sheet.** The old one is left as it is, because earlier versions did not record which cells were theirs.

  **New: bent pieces**

  See the [bent pieces tutorial](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md#bent-pieces).

  - **One tube bent over lines and arcs**: select in Create Profile straight lines and arcs that meet without a corner, and choose under the list **One bent piece**, one tube with its bends, or **One piece per edge**, to weld them. The panel tells you where a sharp corner or a fork splits the path. Whole circles, ellipses and splines are still left out, by name.
  - **It follows its sketch**: change a length, a radius or an angle and the piece follows. If the path is broken, crosses itself, or has a bend too tight for the section, the piece is in error, says why, and keeps its last shape.
  - **Bevels, End Miter and Extend / Cut** work at the ends that finish in a straight line, if it is longer than the cut. Both legs of a U can end on one beam, as long as the beam is straight.
  - **Drill Hole and Cutout / Hole** work on the flat faces of the straight lines and of the bends. Distances and patterns follow the bend.
  - **In the lists**: the length is that of the bar before bending, and a new last column, **Bends**, gives the radius and the angle of each bend. Populate IDs tells a left-hand piece from a right-hand one. Lists without bent pieces do not change.
  - **Not yet**: Notch and Interlock on a bent piece, Extend / Cut up to one, and Folded Bar. They tell you so.
  - **A cut asks for its side when a bent piece becomes straight, or a straight one is bent**: the Extend / Cut is in error and keeps its last shape until you check it. Edit it and press OK, press **Flip side**, or change its **KeepEnd**. If the path goes back to what it was, the cut recovers by itself.
  - **Look at the cuts after drawing a line again from its other end, or reversing a wire**: a cut goes with the start or the end of the path, so it may move to the other end of the piece.

  **Panels and messages**

  - **Create Profile and Edit Profile say why a profile cannot be made**, in the panel and until you correct it. For a bend too tight it gives the radius and how far the section reaches.
  - **Extend / Cut, Notch and Drill Hole scroll to their errors and warnings**, which were below the part of the panel you could see.
  - **Extend / Cut selects the profiles that ask for their side**, if you have none selected, so that **Flip side** is ready.
  - **Fewer windows to close**: one opens only when you have to decide something or changes were lost. Other messages are shown in the panel or as a FreeCAD notification.
  - **The orange messages can be read on dark themes.**
  - **Create Profile keeps working after an OK that failed.** The panel stayed open but did not react.
  - **Changing the language right after closing the attachment editor of Attached Link no longer can crash FreeCAD.**

  **Holes and cuts**

  - **Drill holes stay measured from their corner** when the piece under them is cut, drilled, beveled or saved and opened again. Only picking another face or point changes that corner.
  - **Extend / Cut and End Miter leave no slot when they extend a beveled end.** A triangular slot stayed where the bevel had been. Lengths and weights do not change.
    - **Pieces already made** keep the slot until you change them in the panel. If they have a cutout or a drill hole on them, they keep it also then: make the cut again to take it out.
    - **The slot still stays** on a short piece whose two bevels overlap, and on some pipes and round bars beveled at both ends, when one end is cut back first and the other one is then extended.
  - **Extending a beveled pipe no longer fails without a message.** It depended on its size and place.
  - **A pattern says how many of its holes or cutouts miss the piece, and where.** The warning is in the panel and in the **Reference Warning** or **Cutout Warning** of the object.

  **Lists**

  - **Making a BOM or a cut list again replaces the whole old list.** With fewer pieces, old rows were left below the new ones. Your notes and formats beside and below the list stay. If something of yours could be lost, the list goes to a new sheet and the Report view says why.
  - **Refreshing a Piece Table keeps what you wrote in its spreadsheet.**
  - **Populate IDs does not stop at a piece it cannot measure**: it gives it an ID of its own.

  **Faster**

  - **End Miters**: tests with many miters and joints went from 191 s to 88 s.
  - **Populate IDs with bent pieces**: 400 different bent tubes with a hole take about 1 s.

  **Scripts and AI agents**

  - **Every command can be called from Python**, without selecting anything or opening a panel, and also without the FreeCAD window (`freecadcmd`). `describe` tells what a piece, a face, an edge or a vertex is. See the [scripting guide](https://github.com/sclMAX/MaxProFrame/blob/main/docs/scripting.md).
  - **AI agents** such as [MaxFCAgent](https://github.com/sclMAX/MaxFCAgent) can build frames with MaxProFrame, through [AGENT_API v1](https://github.com/sclMAX/MaxFCAgent/blob/main/docs/adr/0001-agent-api-v1.md) (`agent_tools.py`).
  - **Projects made without the window open as any other**: with their icons, their tree and their colors. On FreeCAD 1.1.4, Folded Bars and Profile Patterns also follow there the cuts and holes made on their pieces.
  - **If you already call the functions of MaxProFrame**, this changes:
    - `make_profile` makes a bent profile on an arc, and one bent piece of lines and arcs that meet without a corner; `one_piece=False` gives one profile per edge. It refuses other curves before creating anything. Edges without arcs give the same profiles as before.
    - `populate_ids` refuses, before writing any ID, a prefix that would read back as part of the ID, and a start that is not a whole number from 1 or letters from A to Z.
    - `make_bom` and `make_cut_list` return the sheet they wrote.
    - `make_interlock` leaves the document as it was when it refuses its values.
    - `make_profile_pattern` makes the pattern in the document of the piece, and refuses a piece that is not in `doc`.
    - The functions of End Miter, Notch, Extend / Cut, Drill Hole, Interlock and Folded Corner refuse wrong values with `ValueError` and create nothing.

  **Known limits**

  - **Extend / Cut to a whole beam with a hole or a slot just where the profile meets it**: the piece may end inside the beam. Pick the outer face of the beam as the target instead.
  - **Miters of your own sections drawn with splines** may give a wrong length: draw them with lines and arcs.

* v1.17.5 (2026-12-28)

  **Fixes**
  - **The length of round tubes and bars is right: make the lists of your round pipe again.** Every **Pipe**, **Round Bar** and round section of your own, on a straight path, is now measured tip to tip in the piece, the BOM, the cut list, its stock bars and the Piece Table.
    - **Who it affects**: projects with round pieces that have a bevel, a miter, a slanted Extend / Cut or a Notch. Round pieces with square cuts were right. No other section changes its length.
    - **Bevel, miter or slanted Extend / Cut, since v1.0.0**: at 45°, up to half a diameter short for each beveled end and up to one diameter for each mitered end, and more at steeper angles. The side of a frame of 48 mm pipe that is 448 could say 358. It depended on how each piece was turned, so in one frame some sides were right and others short.
    - **Notch, with or without a bevel, since v1.0.0**: from some millimetres to a few centimetres short; since v1.12.0 it could be far too short: 22.5 for a pipe of 324.
    - **Bevel and Extend / Cut, since v1.12.0**: it could be far too short, about what the piece was extended by: 75 for a pipe of 484.
    - **What to do**: a saved project shows the right lengths as soon as you open it, without a recompute; its file keeps the old ones until you save it. The lists already made keep the old lengths too, also after a recompute: **make the BOM and the cut list again and refresh the Piece Table before you cut**. The pieces are longer, so they may need more bars.
    - The shapes, the weight and the price do not change.

* v1.17.4 (2026-12-12)

  **Documentation**
  - **README screenshots fit the Addon Manager**: each screenshot is shown full width with its own caption. The Addon Manager cut off the screenshots that were side by side in a table.

* v1.17.3 (2026-12-12)

  **Documentation**
  - **New README**: install from the Addon Manager (MaxProFrame is in FreeCAD's Addon Index), a short "Why MaxProFrame", features grouped by what they do, and new screenshots of the Folded Bar and its unfolded bar, a folded corner, Interlock fingers and tabs, the cut list and a TechDraw page with balloons and the Piece Table. The main image and the demo now show in the Addon Manager too; before, they appeared there as text.
  - **Addon Manager listing**: a clearer description, search tags such as Weldment, Cut list, BOM, Tube laser and Woodworking, and a link to the tutorial.
  - **Tutorial**: its title and text name MaxProFrame instead of FrameForge.

* v1.17.2 (2026-12-12)

  Closes the security gaps found in the library threat model (`docs/security/threat-model.md`): files that come from other people.

  **Security**
  - **A shared folder library can no longer take the place of a stock or user library**: when its name is already used (also when it only differs in case, spaces, invisible characters or Unicode form), it is listed as "Name (Folder)" everywhere, and the Library Manager says which library was renamed and why. Its `library.json` keeps its own name.
  - **Section files from a library are checked before FreeCAD opens them**: a `.FCStd` section must hold one native sketch and nothing else, no Python objects and no links to other files; FreeCAD then opens a clean copy MaxProFrame writes from the checked content, never the library file itself. A refused section is not opened, and the message says which one and why. Sections captured by MaxProFrame work as before.
  - **Size limits on library and DXF files**: a DXF, a library catalog (`library.json`, user catalogs, the registry) or a file inside a section larger than 64 MiB, the limit library ZIPs already had, is refused before it is read. FreeCAD's DXF reader now reads a private copy of the file MaxProFrame checked.
  - **Projects no longer carry the path of your library folder**: a section sketch imported from a library remembers a fingerprint of the library folder instead of its full path (which included your user name). Projects saved before keep the old value until MaxProFrame imports or reuses a section in them, when it is replaced.
  - **A damaged library registry no longer hides every library**: the stock and user libraries stay available, the Library Manager and the Report view say the registry cannot be read, and the file is left as it is.

* v1.17.1 (2026-12-10)

  Answers the [FreeCAD/Addons#220](https://github.com/FreeCAD/Addons/issues/220) review of the addon.

  **Changes**
  - **Toolbars keep their place when you change the language**: the toolbars and menus are registered under fixed English names, all starting with "MaxProFrame" ("MaxProFrame Drawing Primitives", "MaxProFrame Profiles Group", "MaxProFrame Part Primitives", "MaxProFrame Folded Miters"...), and FreeCAD translates them only to show them. Before, a toolbar was saved under its translated name, so changing the language lost its place and customization. Once, after this update, the MaxProFrame toolbars go back to their default place.
  - **Preferences move to `Preferences/Mod/MaxProFrame`**, where FreeCAD keeps the settings of its addons. The first time the workbench reads them, it copies every value saved under the old `Preferences/MaxProFrame` that the new place does not have yet; the old values are kept.
  - **Manage Profile Libraries and Export TechDraw stay usable while a task panel is open**: they do not change the document. Every command now declares what it does to FreeCAD (`CmdType`).
  - **No messages in the Report view on every workbench switch.**

  **Fixes**
  - **Folded Bars and Profile Patterns no longer touch every open document before each recompute**: they follow a new piece only in the document where pieces changed, and the document observers are installed when their object is first created or opened and removed when the last document closes, instead of at import. Tools that recompute inside their own step keep the bar's relink in the same Undo.
  - **Library files are read safely**: the `Document.xml` of a library `.FCStd` is refused when it declares a DTD or entities, whatever its encoding (`defusedxml` is used when it is installed).
  - **Edit from the tree of a profile or a cutout no longer fails** with `name 'FreeCADGui' is not defined`.

  **Packaging**
  - The `release` branch the Addon Manager installs holds only the addon (`package.xml`, `freecad/`, `README.md`, `CHANGELOG.md`, licenses), built by `tools/build_release_branch.py`; the demo video and the documentation are linked from `main`.
  - `package.xml` names its author, Python 3.11, its Sketcher, Part, PartDesign and TechDraw dependencies, and two licenses: `LICENSE-Code` and `LICENSE-Assets` (both LGPL-3.0-only). One `pyproject.toml` replaces `setup.py`, `MANIFEST.in`, `poetry.lock` and `CMakeLists.txt`.
  - CI lints the runtime package with ruff and scans it with bandit.

* v1.17.0 (2026-12-10)

  **Improvements**
  - **Hinge at tangent on Folded Corners**: a new per-corner option, off by default, starts the notch and the relief where the rounded edges of the tube end instead of at the inside face of the bent wall. On thin-walled tube, whose corner radius is larger than the wall thickness, the cut ran through the rounded edge next to the bent wall: a tube laser tilts its head there and the seam did not close cleanly after bending. With the option on, the rounded edges bend with the wall and every cut of the notch crosses flat faces only; the outer radius of that corner is then at least the hinge height plus the wall thickness. Corners saved before keep it off and fold as before. Suggested on the [FreeCAD forum](https://forum.freecad.org/viewtopic.php?p=917026#p917026).

* v1.16.1 (2026-12-04)

  **Fixes**
  - **The workbench no longer hides Python modules of the same name**: FreeCAD now loads MaxProFrame as the `freecad.maxproframe` package, as the Addon Manager asks ([FreeCAD/Addons#220](https://github.com/FreeCAD/Addons/issues/220)). Before, FreeCAD put the folder of the package on Python's search path, so its `profile.py` hid Python's own `profile` module (used by `cProfile`) and its other modules could clash with modules of other addons. The workbench, its commands and its translations load as before.

* v1.16.0 (2026-11-18)

  **Improvements**
  - **Profile Pattern lists its copies again**: the copies of a pattern are listed under it in the tree again, instead of loose next to the piece, and hiding or showing the pattern hides or shows its copies, as a folder does. The pattern is no longer greyed out in the tree while it is shown. A TechDraw view or an export of the Part still shows every copy: the Part reaches them through the pattern. A pattern saved hidden with its copies shown opens shown, so its copies stay in the Part.

* v1.15.3 (2026-11-18)

  **Fixes**
  - **Profile Pattern copies in TechDraw and exports**: a TechDraw view or an export of a Part now shows every copy of a pattern, not only its piece. The tree listed the copies under the pattern, and FreeCAD leaves what is listed that way out of the shape of the Part. The copies are now listed next to the piece, in its Part or folder; files saved before are fixed when they open.

* v1.15.2 (2026-11-18)

  **Improvements**
  - **Russian translation for v1.15**: every text of the workbench is in Russian, the Interlock (Fingers at a folded or End Miter corner, Tabs at a T joint), extending a Folded Bar and the submenus of the one MaxProFrame menu included, which showed in English until now. Contributed by [@c0n5t](https://github.com/c0n5t). Every translation now keeps the placeholders of its text, checked by a test of every catalog: a translated field name such as `{crossbar}` would have made the message fail instead of showing.

* v1.15.1 (2026-11-17)

  **Fixes**
  - **Drill Hole follows the end of its piece**: when an end of the piece moves along the profile, for example a frame resized from a spreadsheet (width, depth), another **Extend / Cut** or an end offset, a hole measured from a corner of that end now keeps its offsets from it: 22 mm from the end stays 22 mm, also from the **Middle of** an end edge. It kept the old place of the corner, so it was no longer at its distance, with "The reference vertex changed: check the hole." The warning is left for a corner that is really gone, for example when the section changes size. Holes saved before take the end their corner is on when the document opens.

* v1.15.0 (2026-11-16)

  **Improvements**
  - **Interlock at an End Miter corner**: the **Interlock** command (Spanish *Encastre*) makes **Fingers** (*Aletas*) at the inner vertex of a corner between two separate tubes, each one cut by its own **End Miter** against the other (**Create Miter Ends**), as it does at a folded corner of a Folded Bar. Click the inner walls of the two tubes: the tube of the first face clicked owns the first finger, **Flip** swaps. The fingers take only the band of the inner walls, to the finger depth, and the rest of the corner stays cut by the End Miters; every cut is straight, so any tube laser cuts it. With a **Gap** on the End Miters (both must have the same one) the fingers cross it and still interlock; the finger **Clearance** stays a setting of its own. The panel has the Fingers fields of a folded corner (**Count**, **Finger width**, **Tip**, **Tip size**, **Depth**, **Clearance**, **Flip**), one Interlock per corner, **Apply and continue** and editing by double click. Two pieces make it real, `_Fg` on each tube; the BOM, the Cut List and the Piece Table give each tube its length up to the tips of its fingers, which at the usual angles is the length of its End Miter. Either tube can be the free end of an open Folded Bar: the bar folds with the fingers and its Unfolded Bar carries them. Such a corner is never taken for a T joint any more (it said "The slots of the T joint ... do not fall on the flat part of the face of ..."): a missing End Miter, End Miters with different gaps or a corner that has fingers already say what to do, for example "The fingers of the corner between TubeA and TubeB need an End Miter of each tube against the other: make them with Miter Ends.", also for two tubes whose ends meet without any End Miter. The new texts are in Spanish; in Russian they show in English until they are translated. See the [tutorial](docs/tutorial.md#fingers-at-an-end-miter-corner).
  - **Interlock at a T joint**: the **Interlock** command (Spanish *Encastre*) makes a second kind, **Tabs** (*Lengüetas*): at a T joint, where a crossbar ends against a face of a rail (usually cut with Extend / Cut), the crossbar wall ends in tabs that go through slots cut in the rail wall, so the crossbar sits in its place before it is welded. Click a wall of the crossbar and the face of the rail it butts against, in either order: the two faces tell the kind, the inner walls at a folded corner still make Fingers. One Interlock per pair of faces; **Apply and continue** repeats it on other faces (the other wall of the crossbar, the next crossbar) with the same settings. The panel reuses the Fingers fields, **Count** (at least 1), **Tab width** (**Even** by default), **Tip** with **Tip size** and **Clearance** (around each tab, in its slot), without Depth and Flip, and adds **Length**: **Automatic** is the rail wall thickness, the tabs ending flush with its inside face; a value makes them longer or shorter. Each kind starts with the settings last kept for it. Every cut is straight and square to its wall, so any tube laser cuts it; at any angle, the slots are the footprint of the tabs on the rail wall, longer at an oblique joint. Two pieces make it real, `_Tb` on the crossbar and `_Sl` on the rail, and the BOM, the Cut List and the Piece Table give the crossbar its length up to the tab tips. The crossbar, the rail or both can be tubes of a Folded Bar (the rail anywhere on a straight part, the crossbar on a free end of an open bar): the bar folds with the tabs and the slots and the Unfolded Bar carries them. Faces that make no T joint, tabs that do not fit and faces that have tabs already create nothing and the panel says why, naming the tubes, for example "The tabs of the T joint between Crossbar and Rail do not fit: make them fewer or narrower.". Double-click the Interlock or one of its pieces to edit it; deleting it deletes both pieces and gives back the pieces under them. The new texts are in Spanish; in Russian they show in English until they are translated. See the [tutorial](docs/tutorial.md#interlock).
  - **Interlock at a T joint with a gap**: when the Extend / Cut of the crossbar has a **Gap**, the crossbar ends that far before the rail face and its tabs cross the gap: each tab is still measured from the rail face (with **Length** on Automatic it ends flush with the inside face of the rail wall), the slots stay where they are, and the BOM, the Cut List and the Piece Table still give the crossbar its length up to the tab tips (the gap included). Changing the Gap after the Interlock exists recomputes the tabs. A gap wider than the rail wall was refused with "There is no T joint between ... does not end on the face of ...".
  - **Where an Interlock is**: selecting an **Interlock** alone in the tree, or editing or creating it in its panel, draws its two faces over the 3D view, always visible, with a dot in the selection color at the inner vertex of its corner or at its T joint: orange the face of the tube that owns the first finger (Flip swaps the colors) or, for Tabs, the rail face, as the Extend / Cut target, blue the other one; it follows changes made in the panel or in the property editor. Before, nothing showed which corner or joint was selected. It works for the three kinds (Fingers at a folded corner, Fingers at an End Miter corner, Tabs) and goes away on deselecting or closing the panel; the selection, the visibility of the objects and Delete are unchanged, and nothing is added to the document. See the [tutorial](docs/tutorial.md#interlock).
  - **One MaxProFrame menu**: the menu bar shows one **MaxProFrame** menu instead of seven, with the submenus **Profiles and Cuts**, **Folded Miters**, **Profiles Group**, **Output** and **Utilities** (Spanish *Perfiles y cortes*, *Ingletes plegados*, *Salida*, *Utilidades*); the **Drawing Primitives** and **Part Primitives** menus are gone, their commands stay on their toolbars, and every toolbar and command is unchanged. In Russian the new submenu names show in English until they are translated. See the [tutorial](docs/tutorial.md).
  - **Interlock moves next to the joint commands**: the **Interlock** command is now on the **MaxProFrame** toolbar and in **MaxProFrame > Profiles and Cuts**, right after **End Miter**, **Extend / Cut** and **Notch**, since its Tabs work on straight tubes; the **Folded Miters** toolbar keeps **Folded Bar** and **Unfold Bar**.

  **Fixes**
  - **Interlock and Stepped joint on a wide bend**: a folded corner whose outer radius was larger than the tube size across the bent wall less the wall thickness, usual on an open angle, refused any **Fingers** (*Aletas*) and any **Stepped** joint with an impossible range, for example "The step depth of the corner between Profile_004 and Profile_005 must be between 1.5 and -40 mm." The step depth limit took the relief as high as the inside radius, but its round cuts keep most of it; it now takes the height the relief really reaches, so such a corner gets its fingers or its step (on a 50x50x2 tube at 90 degrees an outer radius of 32 mm allowed up to 18 mm, now 24.9 mm).
  - **Interlock**: editing an Interlock whose pieces have others built on them, for example flipping or recounting the **Fingers** of an End Miter corner with **Tabs** slots on that tube, or recounting the tabs at one end of a crossbar with tabs at both ends, filled the Report view with warnings such as "Profile_002_Mt_Fg_Sl.baseObject missing element reference" and "Interlock001.RailFace missing element reference", one pair for every piece stacked on it, and the links kept the old face names. The shapes were right; the links now name the face found again and nothing is reported.
  - **Unfolded Bar**: unfolding a Folded Bar that is inside a Part made FreeCAD report "UnfoldedBar links are out of scope. Out of scope links to: FoldedBar" on every recompute of the Unfolded Bar. It stays at the document root, from X = 0, and links its bar without the warning; documents saved before open with the new link.
  - **Unfolded Bar**: it was shifted along X by how far the first tube of its Folded Bar reached past the start of its path, for example after an Extend / Cut past a free end of the bar. It starts at X = 0 again.
  - **Extend / Cut, Notch, Create Miter Ends and Drill Hole**: typing in a field (the Gap, while editing a trim), clicking or pressing OK or Cancel while the preview was recomputing could freeze FreeCAD; the panel now waits for the recompute to end before it previews, draws or takes the click, and the preview then shows the last values.
  - **Interlock at a T joint**: a crossbar whose wall is flush with the end of the rail, or with its top or bottom wall, on sharp-cornered tubes (corner radius 0) was refused with "The slots of the T joint between ... do not fall on the flat part of the face of ..." as soon as the Clearance was above 0. The tabs themselves must still fall on the flat part of the rail face, but the clearance around them may now run past its edge; on tubes with corner radii a flush wall is still refused, the flat face ending where the radius starts.

* v1.14.0 (2026-11-15)

  **Improvements**
  - **Folded miters**: a new **Folded Miters** toolbar and menu join tubes at their corners by folding them, as a CNC tube laser and a bender do: the laser cuts a V notch through the walls on the inside of the corner and the wall on the outside is bent. **Folded Bar** works like **Create Miter Ends**: press it, then click two or more Square Hollow or Rectangular Hollow tubes (or pieces made from them) that meet end to end (Ctrl+click or deselect one to drop it); it folds them, at any angle, into one bar drawn with its real bend radius; the outer size of the frame stays as drawn. The panel lists the corners of the bar from its start, each row naming its two tubes and its values (`1 · Profile → Profile001 · R 10 mm · key · clearance 0.5 mm`), and says which tube to click next until two of them meet. Selecting a corner draws it over the 3D view, the bend and a stretch of each tube in the selection color, always visible (the open corner at both ends of the bar; its two tubes are selected instead while the preview does not fold it yet), and shows its values; Ctrl+click or Shift+click selects several, a field that differs between them shows **Mixed values**, and a value typed goes to every selected corner once the field is done (Enter, which keeps the panel open, Tab or leaving it; the arrows and the mouse wheel apply at once). Each corner has its own **Outer radius** (the radius seen outside the bend; it bends with the outer radius less the wall thickness inside, 28.5 mm for 30 mm on a 1.5 mm tube), **Clearance** of the notch, **Interlocking key** (a half circle centered on the miter line, at its middle from the relief gap to the inside corner, or slid along it to the nearest place where it fits, standing out of one flank into a half-circle socket in the other; on by default, it can be turned off) with its **Key diameter** (**Default**: a quarter of the tube size across the bent wall) and **K-factor**. The K-factor is **Automatic** by default, from DIN 6935 by the inside radius r and the wall thickness t: K = 0.325 + 0.25 log10(r / t), 0.5 from r / t = 5; a value above 0 up to 1 replaces it on that corner. The developed length adds, for each folded corner, angle × (r + K t). A new corner starts with the values last set, remembered between sessions. With one corner selected the number fields take expressions (**Fx**). The wall thickness and the material are the profile's, shown read-only in the panel. **Remove** takes off the end tube of the first or last corner of an open bar, or opens a closed frame at the selected corner, which becomes the open one where the bar starts and ends. Each corner is a **Folded Corner** object under its bar in the tree, whose properties (outer radius, clearance, key, key diameter, K-factor) can be changed in the property editor or driven by expressions, recomputing the bar; deleting the bar deletes its corners. Every notch also gets a round relief next to the bent wall, always cut, whose radius is the inside radius of its corner, so the folded corner closes around the bend with no gap and no overlap; the clearance also moves back the round cuts of the relief, so the folded corner keeps it there too. Whatever keeps the bar from folding is shown and keeps OK disabled: an outer radius out of its limits (at least twice the wall thickness, at most the largest radius whose inside of the bend still passes outside the inner corner, less two wall thicknesses, plus the wall, so it depends on the corner angle: 161.8 mm on a 50x50x2 tube at 90 degrees, 129.9 mm on a 40x40x1.5 tube; the message names the corner and shows the allowed range), a key that does not fit anywhere on the miter line, a tube too short for the rounds of the corners at its ends (named in the message), a miter or trim at a folded corner, tubes that are not one chain of the same tube. Double-click the bar to edit it. **Unfold Bar** makes its straight solid with every cut (notches, keys, reliefs, the holes and cutouts of the tubes, the end miters), from X = 0 along X, to export with File > Export (STEP, IGES, BREP). The BOM and the Cut List count a Folded Bar as one piece of its developed length; the Report view warns when it is longer than the stock length; Populate IDs and Reset IDs take a selected Folded Bar. The texts are in Spanish and Russian. See the [tutorial](docs/tutorial.md#folded-miters).
  - **Tools on a Folded Bar**: **Create Miter Ends**, **Extend / Cut**, **Notch**, **Cutout / Hole** and **Drill Hole** accept a click on a Folded Bar and work on the tube under the clicked point (its face, for the tools that cut a face), as a click on that tube would; a bar selected before the command gives the tube nearest the point where it was clicked. Before, they took only loose profiles. A click on a bend adds nothing where a face or a point is needed, and the panel says "Click a straight part of the folded bar."; the tools that take a whole tube take the nearest one. **Profile Pattern** repeats the whole bar (Count and pitch; Between faces says to use Count and pitch), and the BOM counts each copy as one more folded bar. Extend / Cut and Notch refuse to cut a tube at a folded corner ("Profile001 cannot be cut at its folded corner with Profile002."). The miter, trim, cutout or hole shows folded into the bar at once, in the preview too, without a recompute; Cancel leaves the bar as it was. The new texts, and the Drill Hole and Profile Pattern tooltips and prompts that now name the Folded Bar, are in Spanish and Russian. See the [tutorial](docs/tutorial.md#tools-on-a-folded-bar).
  - **Stepped joint for folded corners**: each **Folded Corner** has a **Joint**, **Miter** (as before, and the default: the inner wall is cut at half the bend angle, which needs a laser with a bevel head) or **Stepped**: the inner wall gets an interlock made only of straight cuts, square to the tube, so any tube laser cuts it, while the side walls keep their V. One tube covers the step and the other ends past it and rests on it once folded; the step is computed for the angle of each corner: full contact at 90 degrees, a small weld groove on the inside under 90 degrees (step depth × cot(angle) wide), nothing showing over 90 degrees. **Step depth** goes across the bent wall from the inner face; **Automatic** (0) is the larger of the wall thickness and the outer corner radius of the tube. **Flip step** swaps the tube that covers the step, and the corner's **Clearance** also opens the faces of the step, by all of it like the flanks of the V. A step depth out of its range (from the wall thickness to under half the tube size, clear of the relief) or a step that does not fit at the angle of its corner is refused naming the corner's two tubes. With **Stepped** the open corner of a closed frame gets the joint at both ends of the bar, generated by MaxProFrame instead of the End Miter of those ends: the inner wall and the outer wall are both stepped, one end covering each, so the ends interlock; at an open corner that is not square nothing sticks out past the outer faces and a notch is left at the outer edge for the weld. The Folded Bar panel shows **Joint**, **Step depth** (with **Fx**) and **Flip step** for the selected corners with the same Mixed values and remembered-value rules as the other fields, rows of stepped corners end with `· stepped`, and selecting the open corner edits its Joint, Step depth, Flip step and Clearance. Existing documents open with every corner as **Miter** and the same shapes. The new texts are in Spanish and Russian. See the [tutorial](docs/tutorial.md#miter-or-stepped-joint).
  - **Unfolded Bar name**: a new Unfolded Bar is labelled after its Folded Bar, for example `Frame_Unfolded`, and follows when the Folded Bar is renamed, unless it was renamed by hand.
  - **Stepped open corner**: at an open corner that is not square, with a step depth larger than the wall thickness, the outer wall of the tube that covers the step of the inner wall goes on into the weld notch with a second step, the wall thickness deep, so the groove is smaller: 5.8 mm instead of 6.9 mm along the outer face at 120 degrees with a 4 mm step on a 2 mm wall, 3.5 mm instead of 4.6 mm at 60 degrees. Nothing passes the outer faces of the tubes, every cut is still straight, and a square open corner keeps its shape. See the [tutorial](docs/tutorial.md#the-open-corner-of-a-closed-frame).
  - **Interlock**: a new **Interlock** command (Spanish *Encastre*) on the **Folded Miters** toolbar adds fingers cut by the laser at the inner vertex of a folded corner, so the two tubes locate each other: click the inner walls of the two tubes at a folded corner of a Folded Bar and the inner wall band is split along the bend axis into fingers that belong to one tube and the other in turn, each one a step of the Stepped joint, while the corner keeps its own joint below them. Every cut is straight, so any tube laser cuts it; the Unfolded Bar carries the fingers and the developed length stays. The panel sets **Count** (at least 2), **Finger width** (**Even** by default), **Tip** (**Square**, **Chamfer** or **Round**, with **Tip size**, to lead the fingers in), **Depth** (**Automatic**: the automatic step depth), **Clearance** (every pair of mating finger faces, half on each side) and **Flip**; each change shows on the bar at once and the settings last kept start the next Interlock. **Apply and continue**, next to OK and Cancel, keeps the Interlock in its own Undo step and leaves the panel open with the same settings for the next folded corner; Cancel then removes only the newer one. Faces that are not the inner walls of one folded corner (an outer or side wall, the open corner, tubes that do not meet, a corner that has an Interlock already) create nothing and the panel says what to click; fingers that do not fit are refused naming the corner's two tubes, for example "The interlock of the corner between Profile and Profile001 needs at least 2 fingers.". The Interlock is an object under the bar, edited with a double click and deleted with the bar; older documents open unchanged. Fingers are its first **Kind**; hooks, clips, a tab and slot for a T joint or a key across a miter may follow. The new texts are in Spanish; in Russian they show in English until they are translated. See the [tutorial](docs/tutorial.md#interlock).
  - **Extend a Folded Bar**: a Folded Bar can take more tubes after it is made. While editing it (double-click), a click in the 3D view on a tube that meets its first or its last tube adds it at that end, before the first tube or after the last one; a tube that meets both ends closes the frame, with the open corner where it meets the first tube. The corners already there keep their Folded Corner objects, their values and their Interlocks, and a new corner starts with the values last set. **OK** keeps the change in one Undo step; **Cancel** puts the bar back and shows the added tube again. In the panel of a new bar, a click on an existing Folded Bar extends that bar instead of making a second one: the panel closes and that bar opens for editing with the tubes already listed that meet one of its ends, in any order. A tube folds into one bar only: the panel of a new bar no longer lists a tube that another Folded Bar folds. Before, those clicks were ignored without a word; now the panel says why it takes nothing, for example "Profile004 meets neither end of the bar.", "Profile004 is folded by FoldedBar001: a tube folds into one bar only.", "FoldedBar001 is another Folded Bar: a tube folds into one bar only." or "FoldedBar is a closed frame: it takes no more tubes.", and **OK** stays as it was. The new texts are in Spanish; in Russian they show in English until they are translated. See the [tutorial](docs/tutorial.md#edit-the-bar).

  **Fixes**
  - **Stepped joint**: the clearance now opens the step faces by all of it, like the ends; they only got half.
  - **Language change**: the **Create Miter Ends**, **Cutout / Hole**, **Populate IDs**, **BOM** and **Create Profile** / **Edit Profile** panels kept showing their English form texts after FreeCAD applied a language (in the Preferences, or a language switch delivered while the panel was open), over the translated texts and over what the panel showed (the edit title, the clicked face); they now keep what they show, like **Extend / Cut**.
  - **Stepped open corner**: the holes, cutouts and notches made on the two end tubes of the bar stay when they are inside the joint or touch it; only the End Miter of those ends is replaced. A cut close to an open corner at a sharp angle was lost.
  - **Stepped open corner**: an end tube too short for the joint, which then reaches into what the folded corner at its other end cuts, is refused naming the tube, "Profile003 is too short for the stepped joint of the open corner.", like the other "too short" messages: the Folded Bar panel shows it and keeps OK disabled. Nothing checked it before. The new text is in Spanish; in Russian it shows in English until it is translated.
  - **Cutout / Hole**: the prompt, the "Select a planar face ..." message and the tooltip name the Folded Bar, which Cutout / Hole accepts, as Drill Hole does: "Click a planar face of a profile, a trimmed profile, a cutout or a folded bar.". Drill Hole says "Select a planar face of a profile, a trimmed profile, a cutout or a folded bar." too. The new texts are in Spanish and Russian.
  - **Decimal separator**: the lengths written in a text (the corner list and the Tube line of the Folded Bar panel, the gap and the pitch of Profile Pattern, the overlap warnings of Drill Hole) take the decimal separator of the FreeCAD language, as the number fields do: `holgura 0,5 mm` in Spanish. They always had a point.
  - **Folded Bar**: deleting a miter, trim, cutout or hole made on one of its tubes, or undoing it, could take that tube out of the bar, for example an Undo after a recompute of the document. The bar now keeps the tubes it is made from and folds that tube again without the cut; deleting the tube itself still takes it out. Bars saved before get their tubes when the document opens, with the same shape. The new property text is in Spanish; in Russian it shows in English until it is translated.
  - **Create Miter Ends**, **Extend / Cut**, **Notch**: a whole Folded Bar selected in the tree, before the command or while the panel is open, stayed selected without giving its tubes; it now adds the tubes at its two free ends as profiles. A closed frame has no free end: the panel says "FoldedBar is closed: click its tubes to add them.". As the target of Extend / Cut or Notch the whole bar is refused with "Click a face of the folded bar." instead of "Click a straight part of the folded bar.". The new texts are in Spanish and Russian. See the [tutorial](docs/tutorial.md#tools-on-a-folded-bar).
  - **Folded Bar**: typing in a corner field while the preview was recomputing could freeze FreeCAD; the panel now waits for the recompute to end before checking or drawing the corners.
  - **Mixed values**: closing a panel while a field showing **Mixed values** had the focus printed `Internal C++ object already deleted` and could crash FreeCAD.
  - **Dark themes**: the number fields of the MaxProFrame panels show their values in light text in FreeCAD Dark; their text was black on the dark field once FreeCAD laid them out or bound them to an expression, so the fields of a selected corner looked empty. A field whose value differs between the selected items (Create Profile, Edit Profile, Folded Bar) shows only **Mixed values**, in every FreeCAD theme; the value used to show through under it.
  - **Spanish translation**: it now ships once, as `maxproframe_es*.qm`, instead of four copies left from the FrameForge name (`frameforge_es*`, `FrameForge_es*`, `MaxProFrame_es*`) that FreeCAD loaded one over another; nothing changes on screen.

* v1.13.1 (2026-11-11)

  **Fixes**
  - **Russian translation** updated by [@c0n5t](https://github.com/c0n5t) ([#130](https://github.com/sclMAX/MaxProFrame/issues/130)): with FreeCAD in Russian every text of v1.13.0 shows in Russian, Piece Table, Balloons and Profile Pattern included. Reset IDs and its messages used to show in Spanish.

* v1.13.0 (2026-11-11)

  **Improvements**
  - **Profile Pattern panel**: each reference (piece, direction, face 1, face 2) has its own row with a **Change** button, so an existing pattern can repeat another piece (its copies follow it; a former piece that Between faces moved while the panel is open goes back to where it was, while the former piece of a pattern already Between faces stays where it was placed, as the panel says), follow another edge or go between two other faces. A click with no **Change** pressed only fills what is still missing, so a pattern is never changed by a stray click. Long names are shortened in the middle, keeping the face or edge, with the full name as tooltip: the panel no longer widens. A **Preview** group adds **Update automatically** (remembered): unchecked, the changes wait for **OK**. **Copies** / **Pieces** and **Pitch** take expressions (**Fx**).

  **Fixes**
  - **Profile Pattern**: a double-click on the pattern in the tree opens its panel; it used to start renaming it.

* v1.12.0 (2026-11-10)

  **Improvements**
  - **Russian translation**, contributed by [@c0n5t](https://github.com/c0n5t) ([#130](https://github.com/sclMAX/MaxProFrame/issues/130)): with FreeCAD in Russian the commands, panels and messages of v1.11.1 show in Russian. Texts added after v1.11.1 (Piece Table, Balloons changes) show in English until they are translated.
  - **Profile Pattern**: a new command (MaxProFrame toolbar, next to Drill Hole) repeats a profile, trimmed profile, cutout or drill hole along a straight edge clicked in the 3D view. The copies are Links to the piece, so a change to it shows on every copy. **Count and pitch** places the copies center to center in the edge's sense, inverted, or symmetric (the count on each side); **Between faces** spreads a total count, the piece included, between two planar faces with equal gaps, moving the piece by its own offsets (the edge must run across it, otherwise the panel explains why). Live preview, one Undo step, Cancel leaves nothing; double-click the pattern to change it, delete it to remove its copies. A trim, cutout or drill hole made from the piece after the pattern shows on every copy too: the copies follow the last piece built on it. The pattern follows the frame when it changes size (for example a table sized by a VarSet): FreeCAD loses the names of its edge and faces ("?Edge1", "?Face2") or gives them to others, and the pattern finds them again at the same place on their profile, as Extend / Cut does, links them by their new names, and keeps the equal gaps or its copies; Undo / Redo, and documents opened again, do it too. When no face of the object is there any more (for example a larger section), it fails naming the object. The BOM, the Cut List and the Piece Table count each copy as a piece of the original with its ID, in one row with it, and Populate IDs gives the copies that ID; Reset IDs on a copy clears, and counts, the piece, its profile and every copy.
  - **Piece Table**: a new command (MaxProFrame Output toolbar) puts on a TechDraw page a table of the pieces shown in the selected views: ID, Piece (the profile name only, e.g. `TC80x40x1.5`), Quantity, Length and both cut angles with their faces, as the BOM writes them (`45.0 <80`). One row per ID, so the numbers match the balloons; pieces without ID get no row and are counted in the status bar and named in the Report view. The table is a spreadsheet shown on the page of the first view; running it again on the same views refreshes it. Lengths and angles take the decimal separator of the FreeCAD language (`45,0 <80` in Spanish). Select the views, or click the button and then a view; Esc cancels.
  - **Length** (BOM, Cut List and its stock bars, Piece Table): the length of a piece is its longest side along its axis, the one a tape measures to cut it, not the tip-to-tip extent. Square ends and cuts converging (`\_/`) keep their length; a parallelogram cut 12°/12° on a 40x40 tube is 40 × tan 12° = 8.5 mm shorter than before, the length of its sides. A round tube or bar, with no straight side, keeps its tip-to-tip length. A document saved before opens with the new length of every piece (profiles, trimmed profiles, cutouts and drill holes) at once, without editing or recomputing them; a BOM, Cut List or Piece Table already in the document keeps the numbers it was made with until it is made or refreshed again.

  **Fixes**
  - **Trimmed profiles** and **cutouts** of a custom profile inside a Part no longer make FreeCAD report "links are out of scope" on every recompute: they link the library section from anywhere, as the profile does. Documents saved before, profiles included, open with the new link; a link that cannot be turned is named in the Report view.
  - **Parametric lines** saved by older versions can be deleted after opening without crashing FreeCAD.
  - **Create Balloons** and **Refresh Balloons** are enabled whenever a document is open. Select a TechDraw view, or click the button and then a view; Esc cancels. Before, Create Balloons stayed disabled until a view and pieces were both selected, without telling why.
  - **Create Balloons** marks every piece of the view, or only the pieces selected with it, and skips the pieces that already have a balloon in that view: running it again creates no duplicates.
  - **Create Balloons** accepts a standalone TechDraw view, not only a view of a projection group.
  - **Create Balloons**: a piece without ID gets no balloon; the status bar counts them and the Report view names them, so they can be numbered with Populate IDs. The bubble sits 20 mm from its arrow on the paper at any view scale; at a small scale it lay on the arrow.
  - **Refresh Balloons** refreshes the selected balloons or every balloon of a view, reports how many it refreshed, and skips the ones whose piece was deleted.
  - **Create Balloons** puts the balloons on the page of the view, even when a detail view of it sits on another page.
  - **Create Balloons** / **Refresh Balloons**: a click on a detail view, which gets no balloons, says so in the status bar and waits for another view. A failure leaves the document unchanged, with no Undo step, and shows its reason in the status bar and the Report view instead of the click prompt.
  - **Drill Hole** / **Cutout**: a hole or cutout on a profile trimmed against profiles of other Parts (for example a back rest profile on a parametric line between two side frames) no longer moves every profile of those Parts into its own Part. The hole or cutout joins its profile's Part before it links to the profile. With a face and a sketch selected, **Cutout** puts the sketch and the cutout in the profile's nearest Part or folder, not the outermost Part, and leaves a sketch already there in place.
  - **Extend / Cut**: a piece cut against a face of a mitered profile (or any trimmed piece) follows the frame when the base sketch changes size, for example a slat between the sides of a table whose width and length come from a VarSet. FreeCAD lost the name of that face ("?Face2") and the trim stopped with "the target face ?Face2 ... is not planar", keeping its old shape. The trim now finds its face again, the one at the same place on its profile (same side, same distance from the axis), links it again by its new name, and ends on it; the Length follows. The same holds when FreeCAD gives the name to another face of the piece (the outer face of the side, when the frame shrinks): the trim keeps the face it was placed on. Documents saved before do it too, from the first change after opening, and so does a trim deleted and brought back with Undo. When no face of the target is there any more (for example a larger section), it fails as before, naming the target.

  **Contributors**
  - [@c0n5t](https://github.com/c0n5t): Russian translation ([#130](https://github.com/sclMAX/MaxProFrame/issues/130)).

* v1.11.1 (2026-11-09)

  **Improvements**
  - **Cut List**: stock bars of one material cut alike (the same rows, in any order) take one block. Its title ends with the number of bars (`×2 bars`, `×2 barras` in Spanish) and the Stock column lists their indexes (`0, 2`), so the list is shorter and the bars can be cut in one batch. The Stock statistics still count every bar.
  - **BOM / Cut List**: the numbers written in a text, the stock bar titles (used, left) and the angles, take the decimal separator of the FreeCAD language: `usado = 1442,0` and `45,0 <80` with FreeCAD in Spanish, `used = 1442.0` and `45.0 <80` in English. Before, they always had a point, while the lengths showed a comma in Spanish. Lengths, weights, prices and the Stock statistics stay numbers.

  **Fixes**
  - **Drill Hole**: changing the anchor of the profile (Anchor X / Anchor Y in Edit Profile) moves its section, and the holes now move with it. They kept the old place of the section, so some or all of them fell off the piece, with "The reference vertex changed". Holes saved before take the anchor their profile is saved with, read when the document opens, so the first anchor change moves them too.
  - **Reset IDs**: a selection with a link that Populate IDs never numbered stopped with an error halfway, inside an unfinished Undo step. The link is skipped and the other IDs are cleared and reported.
  - **BOM**: with **Group Profiles / Links** unchecked and **Include Links** checked, a plain Part or PartDesign object in the selection stopped the BOM with an error. It is listed without ID.
  - **BOM**: a grouped row lists its IDs in the order of the pieces, the same every time. The order changed from one BOM to the next.
  - **Drill Hole**: a hole drilled on another hole no longer fails with "Invalid shape name ?Face3" after an edit of the profile (shorter, beveled, another size). FreeCAD loses track of the face of the first hole and names it "?Face3"; the hole now finds its face again where it was placed, and warns as usual when the corner it is measured from is gone.

* v1.11.0 (2026-11-09)

  **Improvements**
  - **Reset IDs** asks before clearing, with the number of IDs it will clear, and reports what it cleared: the count in the status bar and each piece with its old ID in the Report view. Undo (Ctrl+Z) restores them. A selection without IDs is left alone, with a message. Before, it cleared at once and showed nothing.
  - **BOM / Cut List**: every cut angle tells the face of the profile it is seen on: `45.0 <80` on a 80x40 tube means the 45° run across the 80 mm faces; a compound cut gives both, `45.0 <80 + 10.0 <40`. The angles are read on the finished piece, so a bevel, an End Miter, an Extend / Cut or a cutout give the same text, inside a Part too. CutAngle1 is the start of the profile (the Bevel A side) and CutAngle2 its end, also for a trimmed end, which always went to CutAngle2. An end that is not one flat cut (Notch) keeps its "@" / "P" marks.
  - **BOM / Cut List**: a new **Ends** column shows how both ends sit: `\_/` (trapezoid), `/_/` (parallelogram) or `|_/` (one end square).
  - **Cut List**: identical pieces of one stock bar (same ID, length, angles and ends) take one row with their Quantity, instead of one row each (pieces without ID keep one row each).
  - **Cut List**: a piece turned end for end shares the row of the same piece: the Cut List prints the larger angle first, in CutAngle1. The BOM keeps CutAngle1 at the start of the profile.
  - **BOM / Cut List**: the column titles, section titles and legends follow the FreeCAD language, with a Spanish translation, and so does the **Create BOM** panel. The marks, IDs, lengths and angles are not translated.

  **Fixes**
  - **BOM / Cut List**: the legends list the marks that are printed. The Cut List legend explained "~" while the angles of a TrimmedProfile are printed with "@", and both legends listed "-", which was never printed.

* v1.10.5 (2026-11-09)

  **Fixes**
  - **Populate IDs**: OK refuses a prefix that ends in " x" when its IDs use numbers, with a message in the panel. "P x" + "3" read back as P with a count of 3, so the 3 was not reserved and the next OK gave it again.

* v1.10.4 (2026-11-09)

  **Fixes**
  - **Cutout / Hole**: a count of the **Pattern** driven by an expression that gives 0 (for example a VarSet set to 0 for now) opens the panel with the Pattern checked. It opened unchecked, and the next change or OK removed the expression.
  - **Cutout / Hole**: a value changed while OK recomputes the cutout is kept, in the same Undo step, without a recompute inside another.
  - **Populate IDs**: **Fill when available (inside selection)** numbers an already numbered selection from 1 again (1, 2, 3 stay 1, 2, 3). It moved them past their own IDs (4, 5, 6).
  - **Populate IDs**: the first number starts at 1 and cannot be 0, which made OK fail. An empty first letter is refused with a message in the panel instead of an error, and the field takes letters only.
  - **Populate IDs** panel is translated: title, options and lists follow the FreeCAD language.
  - **Populate IDs**: **Keep existing IDs** replaces **Reset existing selection numbering**: pieces that already have an ID keep it and only the others are numbered. Before, every selected piece was numbered again, checked or not.
  - **Populate IDs**: **Group profiles ID if identical** compares the finished solid of each piece, wherever it is placed. Two bars of the same length with holes in different places got the same ID, and a bar turned end for end (its cutting angles swapped) got another ID. A piece and its mirror image still share an ID.
  - **Populate IDs**: **Include Part count in PID** counts every piece of the document left with the ID, also the ones outside the selection, which get the new count. It counted the selected pieces only, so two pieces with one ID could show different counts.
  - **Populate IDs**: the **Profiles Prefix** and **Links Prefix** fields work and are remembered ("P-" gives P-1, P-2): gaps and the next ID are looked for among the IDs with that prefix. They were disabled and did nothing.

* v1.10.3 (2026-11-07)

  **Fixes**
  - **Notch** sees the target and the profile where they really are in the document: a profile or a target inside a placed **Part** is no longer cut where the target would be without its Part placement. The gap, Keep end and Flip side follow the real target too.
  - **Extend / Cut** and **Notch** follow a moved **Part**: changing the placement of a Part that holds the trimmed profile or its target (but not both) now recomputes the trim at the next recompute, without editing it, Undo and Redo of the move included. A Part placed by an expression no longer leaves its trims to recompute again at every recompute.
  - **Extend / Cut** reads the plane of a flat NURBS target face the right way round whatever its surface parameters: a face whose parameters start past zero no longer makes the profile end on the far side of the target.

* v1.10.2 (2026-11-07)

  **Fixes**
  - **Extend / Cut** sees the target and the profiles where they really are in the document: a profile or a target inside a placed **Part** no longer ends offset from the target face (or fails in a rotated Part). Nested Parts add up. An existing Extend / Cut across Parts placed differently moves, at its next recompute, to end on its target.
  - **Extend / Cut** takes any flat face as target, also a flat face of a NURBS solid; only a click inside a sketch is refused, not a flat face of another 2D object. The panel tells a profile parallel to the target where it really is, as the recompute does.

* v1.10.1 (2026-11-07)

  **Fixes**
  - **Extend / Cut** refuses a click that cannot work and says why in the panel, without a dialog, keeping the current target and profiles: a click inside a sketch (for example the frame's guide sketch, between the profiles), a curved face, or a target face parallel to a listed profile (and a profile parallel to the target face). A click inside a sketch made the outline fail with **Invalid shape name InternalFace…** and the trims fail with *the target plane is parallel to the profile axis*.

* v1.10.0 (2026-11-07)

  - **Create a Parametric Line** (**M, L**) also draws lines from vertices along a direction, with a length that takes expressions (Fx): one line from each vertex, for example the legs of a table from the corners of its frame sketch. The direction is a global axis (+X, -X, +Y, -Y, +Z, -Z), an **angle in a global plane** (XY, XZ or YZ, counterclockwise from the first axis of the plane, with Fx), or a custom vector. The command is always enabled: with no vertex selected the panel opens and each click on a vertex adds a previewed line (a second click removes it). Two selected vertices of different objects are still joined at once. A new panel starts at 100 mm along -Z, then with the values of the last OK. Double-click a line drawn from a vertex to edit it.
  - In that panel the lines can be **drawn by dragging** in a global plane: the 3D view shows the XY, XZ and YZ planes as squares at the start of the last line. Click a square (or press **P**, or use the **Drag in** buttons), move the mouse and click: every line of the panel gets the direction and the length, the angle snapping every 15° and the length to 10 mm (1 mm with Shift). **Esc** or a right click cancels the drag.
  - **Apply and continue** in the Parametric Line, **Extend / Cut** and **Notch** panels: the result is created in its own Undo step and the panel stays open. In Parametric Line the next clicks keep the same values. In Extend / Cut and Notch the same profiles stay, now cut, and the next target cuts their other end: profiles between two others are cut at both ends in one run. A profile already cut against a target is not cut against it again.

  **Fixes**
  - Create Miter Ends no longer leaves its profiles selected after OK or Cancel.

* v1.9.1 (2026-11-06)

  **Fixes**
  - Creating profiles on a **Parametric Line** with **Create a Part** no longer moves into the new Part every profile the line's vertices depend on, out of the Parts that held them: the line links its two vertices globally. Its ends sit on the vertices wherever the line and the profiles are, also when their Parts are placed elsewhere; after moving a Part, a recompute of the line follows it. Lines saved before keep their vertices. If an old line was drawn off them because its vertices or the line itself are in a placed Part, its next recompute moves it onto them, along with the profiles on it.

* v1.9.0 (2026-11-05)

  - Every MaxProFrame shortcut is now **M** and one letter, none shared, and the README lists them (see [Keyboard shortcuts](README.md#keyboard-shortcuts)): **M, P** Create Profiles (was Shift+S), **M, M** End Miter and **M, N** Notch (both were M, C, so neither ran), **M, H** Cutout / Hole (was E, C), **M, O** Create Balloons and **M, U** Populate IDs (were M, B with Create BOM, which keeps it), and new **M, E** Extend / Cut, **M, D** Drill Hole, **M, L** Create a Parametric Line and **M, K** Attached Link. Manage Profile Libraries, Reset IDs and Refresh Balloons have none, and no command of another workbench shipped with FreeCAD uses one of them. Shortcuts changed in Tools → Customize → Keyboard are kept.

  **Fixes**
  - Switching to MaxProFrame first after starting FreeCAD no longer prints **Unknown command** for **Sketcher_NewSketch**, **Part_Fuse**, **Part_Cut** and **PartDesign_Body**, and their toolbar buttons show: the workbench loads Part, Sketcher and PartDesign.
  - After **Apply and continue**, the **Drill Hole** fields show no **Fx** icon and `=` opens no expression editor until the next hole is previewed: an expression set then went on the hole just created, in an Undo step of its own, and not on the next one.
  - A **Cutout / Hole** or **Drill Hole** whose link to its profile names no face now fails the recompute with a message, **Cutout / Hole: no face to cut.** (Spanish *Calado: no hay ninguna cara para calar.*) or **Drill Hole: no face to drill.**, instead of a raw error.

* v1.8.0 (2026-11-05)

  - Drill several holes without running **Drill Hole** again: **Apply and continue** (Spanish *Aplicar y seguir*), next to **OK** and **Cancel**, creates the hole in its own Undo step and keeps the panel open, waiting for a click on a face, with every value kept; only the face and the point change (see the [tutorial](docs/tutorial.md#drill-hole)). Click another profile, or the one just drilled, for example its other end: the next hole is built on the drill hole just created and both stay cut. **Cancel** then drops only the hole in progress, and **OK** with no face picked since just closes the panel. The button is only shown while creating a drill hole.
  - **Drill Hole** remembers the last diameter: a new drill hole opens with the **Diameter** of the last one confirmed with **OK** or **Apply and continue**, also after restarting FreeCAD (see the [tutorial](docs/tutorial.md#drill-hole)). **Cancel** leaves it unchanged, the first drill hole opens with 10 mm as before, and a double-clicked drill hole shows its own diameter.

  **Fixes**
  - A **Cutout / Hole** drawn on a face the profile no longer has, after a change of its shape, now fails the recompute with a message naming the profile and the face (Spanish *Calado: Perfil ya no tiene la cara Face12.*) instead of a raw error.

* v1.7.0 (2026-11-05)

  - Show only the total of holes in the **Drill Hole** **Pattern** title, for example **Pattern: 9 holes** (Spanish *Patrón: 9 agujeros*), as the **Cutout / Hole** pattern does; the fields below it show each side.
  - Repeat a **Cutout / Hole** along the profile with the new **Pattern** group of its panel (Spanish *Patrón*), unchecked for a new cutout (see the [tutorial](docs/tutorial.md#cutout--hole)). Checked, **← Backward** and **Forward →** each set **Cutouts per side** and **Pitch**, measured from the sketch, which always stays where it was drawn: "1 every 50 mm backward, the sketch, 2 every 30 mm forward" is one cutout of 4 cuts, and the group title shows the total, **Pattern: 4 cutouts** (Spanish *Patrón: 4 calados*). Each copy cuts like the sketch, with **One wall** the wall under it. The panel warns, without stopping **OK**, when a cutout reaches past the end of the face, and lets cutouts overlap; more than 1000 cutouts fail with a message, and so do copies on an end face of the profile, which gives the pattern no direction; the panel names that one too. The fields take expressions (**Fx**) and keep their width beside the **Fx** icon. Cutouts saved before open unchanged, with no pattern.

* v1.6.0 (2026-11-04)

  - Drill a pattern of holes with **Drill Hole**: the **Count** and **Pitch** rows are now a checkable **Pattern** group (Spanish *Patrón*), unchecked for a new hole, one hole at the point (see the [tutorial](docs/tutorial.md#drill-hole)). Checked, it adds holes on each side of the point, along and across the profile, each side with its own **Holes per side** and **Pitch**, so "3 every 20 mm backward, the hole at the point, 5 every 30 mm forward" is one drill hole of 9 holes; holes along and across make a grid. **Hole at the point** (Spanish *Agujero en el punto*, on by default) can leave out the middle hole of a centered pair. The group title sums up the pattern, starting with the total of holes, for example **Pattern: 9 holes, ← 3 × 20 mm | 5 × 30 mm →** (Spanish *Patrón: 9 agujeros, …*). The panel warns, without stopping OK, when a used **Pitch** is smaller than the **Diameter** or, without the hole at the point, the pair on each side of it overlaps. Every new field takes expressions (**Fx**); the count and pitch fields keep their width, so a narrow panel does not hide their values under the **Fx** icon and a wide one does not stretch them. A drill hole with no hole at all, or more than 1000, fails with a message.
  - Drill holes saved by 1.5.0 open with the same holes: their **Count** and **Pitch** become holes forward along the profile, and expressions on them move to the new properties.
  - The **Drill Hole** tooltip, the **Offset along** and **Offset across** property descriptions and the README describe the pattern and measure the offsets to its origin (the hole at the point).

* v1.5.0 (2026-11-04)

  - Drill round holes without a sketch with the new **Drill Hole** command (Spanish *Agujero*), next to **Cutout / Hole** (see the [tutorial](docs/tutorial.md#drill-hole)). Click a planar face of a profile, a trimmed profile or a cutout: the face shows nine clickable circles, its corners, the middle of every straight edge and its center. One click on a circle sets where the holes are measured from, and a click on the face takes the nearest circle. A corner measures both offsets from it; the middle of an edge measures one offset from the middle of the face and the other from that edge; the center measures both from the middle of the face. The one filled orange circle is the point the offsets are measured from, and the panel names it.
    - Set **Offset along** and **Offset across** (0 mm for a new hole, so it sits on the picked point), the **Diameter**, a **Count** and **Pitch** for a row of holes, and the **Cut type** (**One wall**, **Through All** or **Distance**) with its **Depth**. From a corner or an edge the offsets are positive into the face; from the middle, **Offset along** is positive toward the end of the profile's path and **Offset across** to a fixed side of the face.
    - The holes are previewed under **Update automatically**; **OK** creates them in one Undo step and **Cancel** leaves the document unchanged. Double-clicking a drill hole opens the same panel.
    - The hole keeps its place when the profile changes and its vertices are renumbered; when its vertex is gone it stays where it was and its **Reference Warning** says so. Curved faces are refused with a message. A hole moved to another profile shows the profile it left again and is labelled after the new one. The cut list and the IDs treat a drill hole like a cutout.
  - Use FreeCAD expressions in the number fields of the panels that edit one object (see the [tutorial](docs/tutorial.md#expressions-in-panel-fields)): the **Fx** icon at the right of the field, or typing `=`, opens FreeCAD's expression editor, so a field can follow a **VarSet**, a spreadsheet or a formula. It is available in every **Drill Hole** field (once the preview exists when creating), the **Cutout / Hole** depth, the **Extend / Cut** and **Notch** **Gap** while editing, and the **Edit Profile** sizes, length, weight, price and offsets. **OK** keeps the expressions in one Undo step and **Cancel** removes those set in the panel; expressions set before from the property editor are shown and kept, and the panels no longer write a typed value over them. In **Edit Profile** a material, family or size change fills the section sizes from the catalog and removes their expressions.

* v1.4.1 (2026-11-03)

  **Fixes**
  - Fix FreeCAD crashing now and then when an **Extend / Cut** or **Notch** is deleted while its edit panel is open. The deletion closes the panel, and the panel no longer puts the trim back or recomputes the document while FreeCAD is still removing the trim. The trim stays deleted.

* v1.4.0 (2026-11-03)

  - Leave a **Gap** around the target of a **Notch**: the panel has the same **Gap** box as **Extend / Cut**, 0 mm by default, and the target shape is grown by the gap in every direction before cutting, so the mouth of the notch keeps the same clearance on flat faces, around the edges of a rotated tube and along a round pipe (see the [tutorial](docs/tutorial.md#via-notch-command)). Double-clicking a Notch shows its Gap; the preview, **OK** (one Undo step) and **Cancel** treat it like the other values. The value is stored in the existing **TrimGap** property, so notches saved before keep a gap of 0 and are unchanged. A target that cannot be grown by the gap (for example a single face) makes the Notch fail with the reason.

  **Fixes**
  - Build **HEA**, **HEB** and **HEM** beams with their fillets: the catalog has fillets on for them, and creating one failed with `cannot access local variable 'wire1'`. They now get a root fillet at each web corner, like **IPE**. Beams created without fillets are unchanged.
  - Stop the **Create Profiles** and **Edit Profile** panels from printing `QAbstractItemView::commitData called with an editor that does not belong to this view` and `QAbstractItemView::closeEditor called with an editor that does not belong to this view` when the **Family** list loses focus or gets Tab, Enter or Escape. With the focus on that list, Tab moves to the next field again and Escape reaches the panel.

* v1.3.0 (2026-11-03)

  - Choose which piece **Extend / Cut** and **Notch** keep when the target crosses a profile between its ends: select profiles in the list and press **Flip side**, or double-click a row, to keep the other piece of each one, also when editing an existing trim (see the [tutorial](docs/tutorial.md#via-extend--cut-command)). The choice is stored in the new **KeepEnd** property (**Auto**, **Start** or **End**); **Auto** keeps the current behavior and is the default, so existing documents are unchanged. Choosing another target puts every profile back to **Auto**. When the target does not cross the profile the panel says there is no side to choose. The live preview draws the pieces that will be discarded in red.
  - Change the target of a new **Extend / Cut** or **Notch** without closing the panel: press **Change target** and the next click becomes the new target, then clicks add profiles again (see the [tutorial](docs/tutorial.md#via-extend--cut-command)). A click refused as target keeps it armed. While editing the button is hidden, since every click already changes the target.
  - Enable **Flip side** in the **Extend / Cut** and **Notch** panels only while a row of the profiles list is selected.
  - Preview edits of an **Extend / Cut** or **Notch**: the edit panel has the same **Update automatically** check box as creating (on for Extend / Cut, off for Notch, remembered), and the target, Gap and **Flip side** apply to the trim as you change them, with the discarded piece in red. **OK** keeps them in one Undo step, or none when nothing changed; an invalid result puts the trim back and keeps the panel open. **Cancel**, or closing the panel without **OK**, puts the trim back unchanged, with no Undo step.
  - Show the icon of its command for each trim in the tree (**Extend / Cut**, **Notch** or **End Miter**) and label new trims after their profile, for example `Profile_TC40x40x1.5_001_Tr` (`_Mt` for End Miter); the cut list shows the same labels. Existing trims keep their label.
  - New **Cutout / Hole** icon, a standing tube with a cutout in its wall, also shown for each cutout in the tree, and new cutouts are labelled after their profile, for example `Profile_TC40x40x1.5_000_Ex` (they showed the internal name, `Profile_000_Ex`). Existing cutouts keep their label.
  - The **Cutout / Hole** panel says that a click on another face changes it, and when Ctrl+Click selects several faces it says that only the last one clicked is used (see the [tutorial](docs/tutorial.md#cutout--hole)).
  - Edit the sketch of a **Cutout / Hole** from its panel: **Edit sketch** keeps the cut type and depth shown, opens the sketch, and closing it brings the panel back. The cutout's right-click menu in the tree also has **Edit sketch**.
  - Label the sketch of a new **Cutout / Hole** after its profile too, for example `Profile_TC40x40x1.5_000_Sketch` (it showed the internal name, `Profile_000_Sketch`). Existing sketches keep their label.

  **Fixes**
  - Fix **End Miter** finding no joint (0 joints) for a profile shortened by **Extend / Cut**: joints and miter planes now use where the trimmed body really ends, so the shortened profile and the profile it now ends on are mitered. Profiles without trims are mitered as before.
  - List a profile and a trim built on it only once in the **End Miter** panel, as the trim.
  - Fix **Extend / Cut** and **End Miter** failing with "the profile does not cross its own path" on a profile whose end offset shortens it past the middle of its path.

* v1.2.0 (2026-11-02)

  - Edit a single **Side** for *Square*, *Square Hollow* and *Equal Leg Angles* in the profile library manager: the width column is hidden and follows the side, so these families can no longer hold a size with different sides by mistake. The library format is unchanged. A size saved earlier with a different height and width keeps both columns visible, with a note on the width cell, and is never corrected without an edit.
  - Set the depth of a new **Cutout / Hole** right after drawing it: closing the sketch opens the cutout panel with the **Cut type** and a **Depth** that starts at the thickness of the wall under the face, previewed live (see the [tutorial](docs/tutorial.md#cutout--hole)). **Cancel** asks whether to delete the new cutout with its sketch, in one Undo step. Double-clicking a cutout opens the same panel, translated, and **Cancel** there restores the stored values.

  **Fixes**
  - Show the stored depth in the cutout panel opened by double-click; it always showed 500.
  - Draw the section and its placement points in the placement preview of **Create Profiles** and **Edit Profile** on themes whose text color is unreadable on the preview background: with a white background and light text only the selected point was visible. They now fall back to black or white.
  - Keep **Create Profiles** working when its preview profiles are removed outside the panel, with **Undo** or **Delete**: every selection failed with `Object has been removed from document` and **OK** created nothing. The panel now rebuilds the previews of the edges still selected. When FreeCAD closes the panel without **OK** or **Cancel** (for example when the library manager opens a section in Sketcher), the panel stops listening to the selection and removes its previews instead of leaving them in the project.

* v1.1.1 (2026-11-02)

  **Fixes**
  - Keep the label in step with the family in **Edit Profile**: changing the family now also replaces the old family in the label, as Create Profiles writes it with spaces as `_` (for example `Profile_Square_Hollow_40x40x2_001` becomes `Profile_Rectangular_Hollow_30x10x1.5_001`), when the label holds it as a whole part; a label written by hand without it is left as it is. Cancelling the panel restores the previous label.
  - Rebuild the profile only once, with the new family and its size, when the family changes in **Edit Profile**. Switching to a family with rounded corners, such as Rectangular Hollow, first rebuilt it with the old size and logged `gp_Dir2d() - input vector has zero norm`.
  - Keep the width and height of V-Slot and T-Slot profiles locked to their catalog size in **Create Profiles** and **Edit Profile**: their sections exist only in those sizes, and an internal update with another width or height failed with `Unknown V-Slot H/W`.

* v1.1.0 (2026-11-02)

  - Rework **Extruded Cutout** into **Cutout / Hole** (Spanish *Calado*), with a new icon: a tube with a hole and a slot (see the [tutorial](docs/tutorial.md#cutout--hole)). The command is always active and opens a panel asking for one planar face of a profile, trim or cutout, explaining every selected item it cannot use. OK creates, in one Undo step, a sketch attached to the face in the profile's Part or folder, with the face outline as construction geometry to dimension against, plus the cutout, and opens the sketch; closing it cuts the profile. An empty or unfinished sketch, or cancelling the sketch, leaves the profile uncut and in place instead of failing. The new **One wall** cut type, the default of this flow, cuts only the wall under the face, as deep as that wall: a hole on the top of a rectangular tube no longer goes through the bottom wall. Selecting one face and one sketch still creates the cutout directly, with **Through All**.
  - Add a demo of the whole workflow to the README: an animated GIF and an MP4, recorded by `tools/record_demo_video.py`, which drives the workbench in a full-screen FreeCAD with a throwaway profile and encodes the frames with `ffmpeg`.

  **Fixes**
  - Store sections captured into folder libraries as `sections/<file>` on every operating system. On Windows they were stored as `sections\<file>`, so the library could not be exported to ZIP and its custom profiles did not open on Linux or macOS. Libraries already saved that way are read as `sections/<file>` everywhere: they open, export to ZIP and duplicate on every operating system, and saving the library or duplicating it writes `asset_path` with `/` without changing any other value. Deleting a profile from such a library on Linux or macOS now also removes its unused section file on save (see [folder libraries](docs/folder-libraries.md)).
  - Keep profile names in the tree in step with their size in **Create Profiles**: changing the size of a profile now renames its label (for example from `Profile_V-Slot_20x20_000` to `Profile_V-Slot_40x40_000`), and the cut list follows it. The size is no longer part of the internal object name, which FreeCAD cannot change later; the label still shows it when **Size in profile name** is checked. **Edit Profile** also follows a size change in the label (for example `Profile_TC80x40x1.5_000` becomes `Profile_TC40x40x1.5_000`) when the label holds the old size as a whole part; a label written by hand without it is left as it is.
  - Show custom profile card thumbnails on Windows without opening each section document: the section shape is now read in memory instead of through a temporary file that Windows cannot reopen while it is open.

* v1.0.0 (2026-11-01)

  First release of MaxProFrame as an independent workbench. It can be installed side by side with FrameForge; neither replaces the other's modules, commands or settings.

  **Coming from FrameForge**
  - Documents created with FrameForge store their objects under `freecad.frameforge`: they open with FrameForge, and in MaxProFrame their profiles keep their shape but do not recompute. There is no migration.
  - Personal libraries are read only from `<FreeCAD user data>/MaxProFrame/profiles` (or `MAXPROFRAME_USER_PROFILES_DIR`). Move any libraries kept in `<FreeCAD user data>/FrameForge/profiles` to that folder.
  - Commands are registered only as `MaxProFrame_*`, and preferences are read only from the `MaxProFrame` group.

  **Changes**
  - Remove the FrameForge compatibility layer: the `freecad.frameforge` module redirect and package, the `FrameForge_*` command aliases, the `Frameforge` preference fallback and the `FrameForge` workbench alias. Install lists (setup.py, pyproject.toml, MANIFEST.in, CMakeLists.txt) no longer ship FrameForge files or missing files, and CMake installs to `Mod/MaxProFrame`.
  - Package metadata for the FreeCAD Addon Manager: one repository URL on the `release` branch, bugtracker and readme URLs.
  - Rewrite the README for GitHub with current screenshots, installation through the Addon Manager, updating and a quick start.
  - Record the MaxProFrame version on every profile, trim, cutout and link as `MaxProFrameVersion` (1.0.0) instead of `FrameforgeVersion` (0.2.1), and show MaxProFrame instead of FrameForge in property groups (links, balloons, captured library sections) and console messages. Profiles and cutouts no longer run the FrameForge 0.1.7 and 0.1.8 migrations: documents made with FrameForge are not supported. Documents created before this change keep showing the old `FrameforgeVersion` property.
  - Order the joint buttons **End Miter**, **Extend / Cut**, **Notch** on the toolbar and menu. Extend / Cut now uses the former Notch icon, and Notch has its own icon: an I beam coped to frame into another.
  - Remove the FrameForge-era migrations of trims and miters: End Trim and End Miter objects no longer upgrade versionless objects, accept the old `Coped cut` / `Simple cut` cut types or add missing `MiterExtend` / `MiterGap` properties on recompute.
  - Make the **Trim Profile** command always available with an open document instead of depending on the selection: the panel explains every selected item it cannot use (not a profile, not a face, a whole object as a boundary, the trimmed profile itself) and keeps the valid ones, and the profile to trim can be picked whole in the tree. **OK** is one Undo step and **Cancel**, also when editing a trim, leaves no Undo step. Editing a trim shows its own cut type instead of the last one used. Trims recompute without the GUI, and a trim whose faces cut nothing keeps the profile uncut with a warning (see the [tutorial](docs/tutorial.md#via-notch-command)).
  - Add the **Extend / Cut** command: pick a target (a planar face, or a whole profile) and then several profiles; each profile gets one trim whose end nearest the target is extended or cut onto the target plane, with an optional **Gap**. Clicks add whole profiles and Ctrl+click drops one; OK creates every trim in one Undo step, a failure creates nothing and explains why in the panel, and double-clicking a trim edits its target and gap (see the [tutorial](docs/tutorial.md#via-extend--cut-command)).
  - Replace **Trim Profile** with **Notch** (Spanish *Encastrar*, same icon and `M, C` shortcut): pick one target profile and then several profiles, each gets one Notch that copies the target shape, all in one Undo step, with the Extend / Cut panel (Ctrl+click drops a profile, double-click edits the target, Cancel leaves no Undo step). The kept piece is now the one that reaches the profile's far end instead of the one holding the center of gravity, which kept the wrong piece when most of the profile lay inside or past the target. Simple fit and the `CutType` property are removed: a straight cut at a plane is made with **Extend / Cut**. Notched ends keep the `P` cutting angle in the BOM (see the [tutorial](docs/tutorial.md#via-notch-command)).
  - Preview the trims live in the **Extend / Cut** and **Notch** panels, as End Miter does: the preview objects are the trims OK keeps, a click or Ctrl+click on a previewed trim stands for its profile, and changes (target, profiles, Gap) update the preview once you pause. An **Update automatically** check box, remembered separately for each tool (on by default for Extend / Cut, off for Notch because a notch is a heavy boolean), shows **Pending changes** while unchecked; OK always creates the current values in one Undo step and Cancel, or closing the panel any other way, leaves the document unchanged. While the panel is open the target is outlined in orange and the profiles in blue, drawn over the 3D view without changing any object color or adding Undo steps (see the [tutorial](docs/tutorial.md#via-extend--cut-command)).
  - Translate the MaxProFrame toolbar and menu commands into Spanish: their names and tool tips now follow the FreeCAD language, including a language switch while FreeCAD is running. Fix the **Refresh Balloons** and **Recursively recompute** command names.
  - Add a built-in English and Spanish guide to the **Profile Library Manager**: **?** or **F1** opens it inside FreeCAD, offline and in FreeCAD's language, at the section for the focused area or current selection; **New Library**, **Duplicate Library** and **Add Family** have their own **Help** button. Controls without a tooltip now have one, and empty libraries and families say what to do next (see the [guide](freecad/maxproframe/resources/help/library-manager.md)).
  - Show thumbnails for the aluminium T-Slot and V-Slot families instead of the generic placeholder (#25).
  - Ctrl+click a listed profile in the 3D view to drop it from the **End Miter** panel (see the [tutorial](docs/tutorial.md#via-end-miter-command)).
  - Preview the miters live in the **End Miter** panel, like Create Profile: the miters for the current joints are shown in the 3D view, and a click or Ctrl+click on a previewed miter stands for its profile. The new **Update automatically** check box (on by default, remembered between sessions) recalculates the preview on every change; unchecked, the panel shows **Pending changes** until it is checked again. OK always creates the current miters in one Undo step and Cancel leaves the document unchanged. Markers in the 3D view show each joint, and in red each point where three or more profiles meet (see the [tutorial](docs/tutorial.md#via-end-miter-command)).
  - Rework **End Miter** around the real profile axes and add a miter panel (see [Quick start](README.md#quick-start) and the [tutorial](docs/tutorial.md#via-end-miter-command)). The miter plane now passes through the crossing of both member axes, so joints are face to face for start-to-start edges, `OffsetX` on one profile and in-plane rotations, and resolving the target of an unsupported object raises an error instead of hanging. The command is always active and opens a panel where clicks select whole profiles; two or more profiles are mitered at every corner they form (one miter object per profile), and points where three or more profiles meet are skipped and reported. New `MiterExtend` (on by default, bounded at ten section diagonals) lengthens profiles up to the miter plane, and `MiterGap` leaves a gap between the cut faces, half on each side. Double-clicking an End Miter opens the panel to edit Extend and Gap on both sides of its joints in one Undo step. End Miter and End Trim objects are placed in the profile's own folder or Part instead of the outermost Part, which shifted them inside nested Parts, and trims and miters of an Extruded Cutout recompute.
  - Remember the **In place** / **Create a Part** choice between Create Profile sessions, and reuse the Part that already holds a sketch instead of nesting it in a new one, so later sessions add profiles to the same component. **Create a Part** no longer pulls a sketch out of its PartDesign Body, which emptied the Body's shape; the whole Body is placed in the Part instead. Switching to **In place** after previews were placed in a Part now re-places them live: moved sketches and Bodies return to their original group or the document root, profiles sit next to their sketch, and the Part created by the session is deleted, so OK commits what the preview shows. Selecting a whole Part, Body, group, solid or profile no longer creates dozens of broken profiles from its combined edges; it is ignored with a notice, while individually picked edges on a solid still work (see [Profile task panel](docs/commands.md)).
  - Create **In place** profiles in the sketch's own Part or folder instead of the outermost Part (a sketch inside a Body places them beside the Body), and warn on OK when the selection holds only ignored containers or solids instead of closing without creating anything (see [Profile task panel](docs/commands.md)).
  - Keep the alignment preview readable with large profile offsets: the section no longer shrinks below half its fitted size, and an off-view edge is shown as a border arrow labelled with the typed X/Y offset, drawn in a theme color with readable contrast (see [Profile task panel](docs/commands.md)).
  - Remove the legacy **Create Custom Profile** command (`Shift+C`) and its task panel. Custom sections are now created from the `Custom Profile` family of a folder library in the Create Profile tool; existing custom profiles in saved documents keep working (see [Custom Profiles](docs/custom-profiles.md)).
  - Add per-edge Offset X/Y controls to the profile task panel (S1, S2, S5, S6): displace profiles from their path edge in the edge frame (X in the sketch plane, Y along the sketch normal) through `OffsetX` / `OffsetY`, independent of rotation and mirrors; show **Mixed values** for differing selected edges; and mark the edge position relative to the displaced section in the alignment preview (see [Profile task panel](docs/commands.md)).
  - Add Custom Profile cards view to Profile Library Manager (T1 / S1-S4): display selectable cards with 2D sketch silhouette thumbnails derived from native face geometry instead of table view when Custom Profile family is selected, displaying editable code and weight (kg/m) without dimensions; preserve standard parameter tables for standard families (S1, S4); validate manual positive finite weights and duplicate codes before saving while protecting non-column metadata (S2); recalculate weight from geometry and density upon applying sketch edits while preserving manual weights across normal edits/save (S3); isolate open documents and selection during thumbnail generation without writing thumbnail files to libraries (S4); and support seamless card selection routing for capture, edit, apply, and delete operations (see [Folder Libraries](docs/folder-libraries.md)).
  - Fix Custom Profile selected import, sketch naming, and tree visibility in Create Profile tool (T7 / S11-S13): import only the selected section sketch without accumulating unselected catalog sketches during combo initialization or size switching (S11), prune unreferenced session-imported sketches upon size or family changes while preserving external/InList references and pre-existing project sketches, assign the exact selected catalog profile code as the visible `Label` of newly imported auxiliary section sketches (S12), and initialize newly imported auxiliary sketches hidden by default in the project tree (`ShowInTree=False`) and viewport (`Visibility=False`) (S13) while maintaining valid profile solids and standard parametric workflows (see [Folder Libraries](docs/folder-libraries.md)).
  - Fix Profile Library Manager window lifecycle and modality (S10): open modelessly from the start via `show()` with single persistent FreeCAD main window ownership, preventing modal blocking of the FreeCAD interface during section editing; re-invoking the command while open raises and focuses the live manager instance without creating duplicate dialogs or losing unsaved edits; cleanly retire persistent references upon closing so subsequent activations create a fresh manager; eliminate mid-exec modality mutations; and ensure closing the dialog properly discards active working copies and uncommitted staged assets (S9) leaving no lingering modal widget blocker in `QApplication.activeModalWidget` (see [Folder Libraries](docs/folder-libraries.md)).
  - Add complete folder library duplication and native relocation portability to Profile Library Manager and LibraryManager backend (T6), copying declared section assets exclusively to user-selected empty destination roots, materializing internal symlinks as standalone portable files, recalculating Custom Profile weights from actual disk asset native face geometry and target density, enforcing root confinement and atomic rollback without deleting pre-existing empty directories, enabling GUI duplicate workflow with dirty-state cancellation guards, and verifying end-to-end relocation and offline project independence without library dependencies (see [Folder Libraries](docs/folder-libraries.md) and [Section Capture](docs/section-capture.md); verification pending).
  - Instantiate folder library Custom Profile sections in Create Profile tool, importing exact sketch objects as autonomous document-local sources, reusing unchanged local sketches across instances for unified BOM quantity and PID grouping, preserving container placement, anchors, and mirror semantics, isolating project documents from library deletion or subsequent section edits, filtering geometry metadata while preserving strict legacy unknown-setting validation, and protecting user-owned open documents (see [Folder Libraries](docs/folder-libraries.md)).
  - Add Custom Profile section capture, autonomous working-copy editing, catalog code renaming, and S9 deferred deletion to Profile Library Manager for folder libraries, binding edit sessions to stable persistent row model indices, locking geometry-derived dimensions against silent divergence, preserving arbitrary row metadata across table lifecycle, validating canonical asset and sections directory confinement, and purging unreferenced .FCStd files only upon successful manifest save while preserving shared references (see [Folder Libraries](docs/folder-libraries.md) and [Section Capture](docs/section-capture.md)).
  - Add portable folder library support to Profile Library Manager dialog, exposing explicit compact actions for creating empty-folder libraries and registering existing bundles in place, distinguishing folder catalogs with `[Folder]` tags, folder path banners, tooltips, and contextual non-destructive unregistration, while guarding unsaved changes with Save/Discard/Cancel semantics, preserving existing legacy New/Duplicate/Delete workflows, and disabling folder duplication with informative diagnostics pending complete asset copying in T6 (see [Folder Libraries](docs/folder-libraries.md)).
  - Add autonomous section sketch capture and serialization for portable folder libraries, materializing external geometry, remapping constraints, freezing external parameter expressions to typed Quantity values, preserving internal formulas, detaching 3D attachments to local identity coordinates, extracting stateless single-connected-region validator, and saving isolated native .FCStd assets with root confinement, exclusive private temporary workspace isolation, and atomic publication (see [Section Capture](docs/section-capture.md)).
  - Add portable folder library support to Profile Library Manager backend, enabling user-selected self-contained library roots with fixed library.json catalogs, dedicated local registry persistence, canonical path idempotence, root-confinement symlink safety, unpredictable atomic temporary writes, fail-closed corrupted registry protection, preflight type/density validation, collision-safe renaming, and non-destructive unregistration alongside existing catalogs (see [Folder Libraries](docs/folder-libraries.md)).
  - Accept multi-wire sketches with holes and curved contours in Create Custom Profile as a single connected material region, rejecting disconnected regions, open contours, and self-intersections with clear diagnostics while maintaining parametric recomputation and shape preservation (see [Custom Profiles](docs/custom-profiles.md)).
  - Group direct-source custom profiles by source section label in BOM and populated IDs, matching linked profile behavior.
  - Validate filleted Equal and Unequal Leg Angles before geometry generation, rejecting negative, zero, non-finite, oversized tip radii, and overlapping root/tip fillets with clear diagnostics while preserving last valid shapes and tube family controls (see [Angle Fillet Validation](docs/angle-fillet-validation.md)).
  - Assign populated IDs to both selected trimmed profiles or extruded cutouts and their source profiles, so BOM IDs are current immediately and survive recomputation.
  - Reserve existing numeric and letter IDs with an Include Count suffix when continuing numbering, filling gaps, or numbering from a fixed start.
  - Keep compact icon buttons in the Profile Library Manager at 26x26 pixels under FreeCAD stylesheets.
  - Align V-Slot and T-Slot aluminium profile sections to the selected path anchor (`AnchorX` / `AnchorY`).
  - Skip visual profile helper updates for edges with fewer than two vertices, avoiding an additional attachment error without changing model geometry or circular-path support.
  - Allow versionless trimmed-profile migrations to use native trimming boundaries and retain existing migration properties instead of adding them again.
  - Center end-miter cuts on the profile intersection for different anchor modes, while retaining endpoint-based cuts for matching anchors. Mixed-anchor profiles must intersect; otherwise add offsets.
  - Report unavailable standard cutting angles as N/A so combined-bevel profiles recompute without a formatting error.
  - Copy legacy numeric profile IDs as text when recomputing extruded cutouts, without changing the source ID.
  - Copy legacy numeric profile IDs as text when recomputing trimmed profiles, without changing the source ID.
  - Load linear weight correctly when editing a profile and leave stored profile data unchanged on opening.
  - Preserve the original profile color and transparency when accepting edits; cancellation still rolls back changes.

* v0.2.1
  - Adding pre-extend profile to create profile
  - revert PR #112, causing problems with standards mitter cut.
  - use linkedobject label for custom profile in bom
  - avoid creating negative angles if other is zero
  - remove debug prints
  - fix #115

* v0.2.0
  - Rework internal data, handles angles and length as method
  - Add preview for Profiles
  - Add markers A/B to profile when selecting
  - Add Anchor Mode
  - Add PID (Profile IDs) and UI to generate them
  - Add an automatic way to add/replace Balloons to TechDraw pages (from PID)
  - Improve BOM tool (internal mainly, and add PID as main identifier instead of long names)
  - Fix misleading behaviour with length #71
  - Add "mirror" property (X and Y axes) #82
  - fix Can't open Trim dialog on trimmed part #74
  - Fix Pipe profiles have wrong inner diameter #64
  - Fix Proper place of cutplane on miter ends #112

* v0.1.7
  - Fix BOM Generation
  - Implement CutList
  - Add Other object (parts, body) Links 
  - Fix Custom Profile BoundingBox
  - use cut angle for trimmedprofile in BOM
  - add cutout info in BOM

* v0.1.6
  - Fix #67
  - Merge Alu extrusions
  - Merge Custom Profile
  - Save checkbox values and add a way to remove prefix "Profile"

* v0.1.5
  - Add ExtrudedCutout
  - Add BOM
  - Add linting
  - Fix typo

* v0.1.4
  - Split UI for create_profiles
  - Rename Profile CutType 
  - Edit Profile
  - Add size, family, material in obj
  - fix #28, center offset on circular profile
  - Add wood profiles

* v0.1.3
  - Fix #10, Non attached profile (move profile inside the sketch 's parent)
  - Fix #27, Link to object go out of the allowed scope
  - Implement #23 Allow profile creation with selection of a whole sketch
  - Allows to create a Part to group all the Profile
  - Profile Naming Option

* v0.1.2
  - Fix recursive import
* v0.1.1
  - remove f-string with quote and double quote
* v0.1.0
  - Porting code from MetalWB
  - Improving UI
  - Split Corners into EndTrim and EndMiter

