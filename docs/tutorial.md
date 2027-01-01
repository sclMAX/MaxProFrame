---
title: MaxProFrame tutorial
owner: sclMAX
sources:
  - freecad/maxproframe/*.py
verified: 7c27173c
status: current
---

# MaxProFrame Tutorial

MaxProFrame builds structural frames and weldments from profiles placed on a skeleton, and applies operations on them: miters, notches, cuts, holes and folded tubes.

The commands are on the workbench toolbars and in one **MaxProFrame** menu, grouped in submenus (Spanish in italics): **Profiles and Cuts** (*Perfiles y cortes*), **Folded Miters** (*Ingletes plegados*), **Profiles Group** (*Grupos de perfiles*), **Output** (*Salida*: IDs, balloons, piece table, BOM) and **Utilities** (*Utilidades*). Every toolbar name starts with MaxProFrame: **MaxProFrame Drawing Primitives**, **MaxProFrame**, **MaxProFrame Folded Miters**, **MaxProFrame Profiles Group**, **MaxProFrame Part Primitives**, **MaxProFrame Output** and **MaxProFrame Utilities**; FreeCAD shows them translated, but keeps your toolbar placement and customizations under the English names, so they survive a language change. Up to 1.16.1 the names were translated and partly unprefixed: placement or customizations of those toolbars made with an older release are reset once. The Sketcher and Part commands of the **MaxProFrame Drawing Primitives** and **MaxProFrame Part Primitives** toolbars are only on those toolbars.

## Create the skeleton

Beams are mapped onto Edges or ParametricLine (from a Sketch for instance)

For a start, we are going to create a simple frame.

1. In a new file, switch to the MaxProFrame workbench.

2. Create a sketch, and select orientation (XY for instance)

![Create Sketch](images/00-create-sketch.png)

![Select Orientation](images/01-select-orientation.png)


3. Draw a simple square in the sketch... it will be our skeleton

![Create Skeleton](images/02-create-frame-skeleton.png)

4. Close the Sketch edit mode.

## Create the frame

1. Launch the Profile tool.

![profile](images/10-profiles.png)

![profile](images/10-profiles-task.png)
![profile](images/10-profiles-task-2.png)

1. Select a profile from the lists (Material / Family / Size)


You can change the size just below the family, the tool has a lot of predefined profile, you can also change the parameters...


3. In the 3D View, select edges to apply the profile creation:

![Edge Selection](images/13-edge-selection.png)

(You can also select the sketch in the view before launching the create profile tool, it will create profiles for all edges in the profiles)

If the sketch has arcs tangent to its lines (rounded corners, for example), the lines and arcs make one tube bent along them: see [Bent pieces](#bent-pieces).

1. And press OK in the Create Profile Task. Now, you have four profiles !

![Profiles](images/14-profiles-done.png)

![Zoom in profile](images/14-zoom-on-profiles.png)



**And voila ! You have your first frame !**

You can add a Unit Price (per meter), it will be used into the BOM tool


## Going 3D... Making a cube !

We can build more complexe shapes, and there are severals ways of doing it.

### More Sketches !

We can add more sketches into our project:

1. Create a new Sketch
2. Select the same orientation as the previous one (XY)
3. Draw a square the same size and placement as the previous one.


4. Now, change the position of the sketch:

![Base Placement](images/20-sketch-base-placement.png)

![Sketch moved !](images/20-sketch-base-placement-2.png)

And the new sketch is 400mm on top of the first one !

You can therefore use Create Profile Command again to create another square frame !

![Stacked Frames](images/21-stacked-frames.png)

### Parametric Line

You can create parametrics lines for joining two vertices (points), these lines can be used with Warehouse Profile as well...

1. one can hide profiles objects with [Space Bar] (it allows to see the sketches)

![Hide profile](images/22-hide-profiles.png)

2. Selects vertices

![Select Vertices](images/23-select-vertexes.png)


3. Create Parametric Line

![Create parametric line](images/24-create-parametric-line.png)

![Parametric Line](images/25-parametric-line.png)


You can therefore use Create profile again to create the four vertical beams !

1. Open Create Profile, select the profile you want
2. Select the Parametric lines, click OK.

![Cube Done](images/26-cube-done.png)

#### Lines from a vertex along a direction

A parametric line can also start at a vertex and run along a global axis (+X, -X, +Y, -Y, +Z, -Z), an angle in a global plane, or a custom vector, with a length. This draws the legs of a table from the corners of its frame sketch:

1. Run Create a Parametric Line (`M, L`) with nothing selected: the panel opens. (Vertices selected before, one, three or more, or two of the same sketch, open it with a line from each.)
2. Click the four corners of the frame sketch: each click previews a line from that corner. Click a corner again to remove its line; a click on anything that is not a vertex adds nothing.
3. Choose the Direction and the Length. Angle in a plane takes a global plane (XY, XZ or YZ) and an angle, counterclockwise from the first axis of the plane: in XY 0° is +X and 90° is +Y, in XZ 0° is +X and 90° is +Z, in YZ 0° is +Y and 90° is +Z. Custom vector takes X, Y and Z. The Length and Angle fields take an expression (Fx), given to every line.
4. Or draw them by dragging: the 3D view shows the XY, XZ and YZ planes as squares at the start of the last line. Click a square (or press `P` to cycle the planes, or use the Drag in XY / XZ / YZ buttons), move the mouse and click: every line gets the direction and the length. The angle snaps every 15° and the length to 10 mm (1 mm with Shift); on an axis of the plane the line runs along that global axis, otherwise along an angle in the plane. A plane seen almost edge-on cannot be clicked. `Esc` or a right click cancels the drag and puts back the values, with the panel still open.
5. To go on with other lines and other values without running the command again, click Apply and continue: the lines are created in their own Undo step and the panel stays open, empty, with the same values for the next clicks. OK then creates only the newer lines, and Cancel removes only those.
6. Click OK: the lines are created in one Undo step (OK with no line creates nothing). Create Profile then turns them into legs.

The first panel starts at 100 mm along `-Z`; the next ones start with the Direction, custom vector, plane, angle and Length of the last OK. Each line starts at its vertex and follows it when the sketch changes. Double-click a line drawn from a vertex to change its direction or length. Two selected vertices of different objects, or of one object that is not a sketch, are still joined at once. Close any other open task panel first: while one is open the command creates nothing.



### More Sketches / Part2 !

There is another ways to add sketches, that allows to do more complicated stuff...

Sometime you want add a sketch to a specific place, and link it to another sketch. (If you modify the first Sketch, then the second will follow, hopefully)

This is not possible with the Position / Base Placement, that is an absolute position.

We are going to "Map" the sketch to something else.

1. Create a new Sketch, and set orientation to: YZ

I added a circle to the sketch so you can see where it is.. (just for reference !)

![Map Mode Sketch](images/30-mapmode-sketch.png)

2. Click on the map mode property:

![Map mode](images/31-mapmode.png)

![Map Mode dialog](images/32-mapmode-dialog.png)


You can change the map mode, selecting faces, vertices and edges...

![alt text](images/33-mapmode.png)

Here, our circle is in a new plan, the one at the top left of the screen...

There are a lot of options here.

You can then edit the sketch, and create more line and frames...

## Bevels and corners.

As you can see, the junctions are not that good (yet !). The profiles are centered on the skeleton, and stops right at the end of the edges.

We are going to make corners, and bevels. There are two methods for that.


### Via Bevels property

It is my favorite for simple frame..

Let's hide everything except the first frame we made...

![alt text](images/40-show-first-frame.png)

1. Select one of the profile, and in the property section, go for Bevel Start/End Cut 1/2

![alt text](images/41-bevels.png)

There are 4 entries (Start / End Cut1 Cut2)

That allows you to create bevels in the two axis, at the start or end of the profile.

Negative angles works, and must be used to compensate directions.

You can batch-modify that, by selecting all the profiles....

![alt text](images/42-batchs-bevels.png)

**And Voila ! a square frame !**


### Via End Miter Command

Let's show the other base frame ...

![alt text](images/50-base-config.png)

Offsets are optional: with **Extend** (on by default) a profile that stops short of the corner is lengthened up to the miter. You can still add offsets (they add up to the dimension of the edge), one profile at a time or by selecting all the profiles and changing the offset.

![alt text](images/51-add-offset.png)

1. Click on the Create Miter End Command. The button is always active, with or without a selection; profiles already selected are added to the panel.

![alt text](images/53-create-miter-end.png)

2. Click two or more profiles in the 3D view. A click selects the whole profile, not only the face under the cursor. To drop a profile, Ctrl+click it in the 3D view, or select it in the list and press **Remove**.

![alt text](images/52-select-touching-profiles.png)

3. The panel tells how many joints will be created. Every corner formed by the selected profiles is mitered, and a whole frame can be selected at once. Two profiles that meet at both ends, as two bent pieces or a U and the tube that closes it, are mitered only at the corner nearest your clicks (of the two clicks, the one nearest a corner decides). To change the corner, click the two profiles again near the other one. To miter both, use the command once per corner, each with its own Extend and Gap, or select the two profiles in the tree. A point where three or more selected profiles meet is skipped and listed in the panel; it is not mitered. The 3D view marks each joint with a small dot and each skipped point with a red dot.

   Profiles are met where their bodies really end: a profile shortened by [Extend / Cut](#via-extend--cut-command) (or another trim) is mitered at its new end, for example a side cut back to a crossbar and the crossbar form a corner. Selecting a profile together with a trim built on it lists it once, as the trim.

   If a profile has a section of your own drawn with splines, the panel warns that its miters may come out with a wrong length. **OK** still creates them: draw the section with lines and arcs to get the right length.

4. The miters are previewed live in the 3D view, like Create Profile does: the preview replaces the mitered profiles. Clicking a previewed miter stands for its profile, so Ctrl+click on it drops that profile. With **Update automatically** (on by default, remembered between sessions) the preview follows every change: adding or dropping a profile, Extend and Gap. Uncheck it to keep the preview as it is while you change things on a heavy frame; the panel then shows **Pending changes**, and checking it again updates the preview.

5. Set the options and press **OK**:
   - **Extend profiles up to the miter** (on by default): lengthens a profile that does not reach the miter plane. The extension is limited to ten times the section diagonal, to avoid runaway extensions with nearly parallel profiles.
   - **Gap**: distance left between the two cut faces of each joint, for example 0.5 mm. Each profile is cut back half of it.

**OK** always creates the miters for the current profiles and values, even when the preview is out of date; it is disabled while there is no corner to miter. **Cancel** removes the preview and leaves the document as it was.

**And voila !** Each profile gets one "TrimmedProfile" holding all its corners, placed next to the profile, in the same folder or Part. A single Undo removes them all.

![alt text](images/54-miter-end.png)

To change a miter later, double-click it in the tree. The panel lists the profile and its boundaries and shows its current Extend and Gap. **OK** applies the values to this miter and to the miters of its partner profiles that cut against it, in one Undo step, so the gap of the joint stays the value shown; **Cancel** leaves everything unchanged. A partner miter that holds other corners gets the new values at those corners too.

### Via Notch Command

Let's finish the 3 others corners of the second frame...

![alt text](images/60-startwith.png)

![alt text](images/61-bad-joint.png)

When everything is showed again, you can see the vertical profiles are not cut as they should...

**Notch** cuts a profile so it fits against another profile, copying its shape: an I beam ending on another I beam, or a tube ending on a rotated tube, gets the exact outline of the target. It replaces the former Trim Profile command; a straight cut at a plane is made with [Extend / Cut](#via-extend--cut-command). The screenshots of the former Trim Profile panel no longer match the Notch panel and were removed.

1. Click on the **Notch** command (shortcut `M, N`). The button is always active while a document is open.
2. Pick the target first: click any face of the target profile, or select it in the tree. The whole target profile is used, whatever face was clicked.
3. Then click the profiles to notch. A click adds the whole profile; Ctrl+click drops a listed one. The target itself, and the profiles it is built on, cannot be added, and an object that is not a profile is refused: the panel says why.
4. Set **Gap** to leave that clearance all around the target, for example 0.5 mm for a weld seam or a loose fit; 0 (the default) notches flush against it. The target shape is grown by the gap in every direction before cutting, so the mouth of the notch keeps the same clearance everywhere, on flat faces, around the edges of a rotated tube and along a round pipe. The gap does not change which piece is kept.
5. **OK** creates one Notch per profile, each placed next to it in the same folder or Part, in one Undo step. **Cancel** leaves the document unchanged. In the tree each one shows the Notch icon and is labelled after its profile, for example `Profile_TC40x40x1.5_001_Tr`.

While the panel is open the target is outlined in orange, the profiles to notch in blue and, once previewed, the pieces the notches remove in red, as the panel says; the outline is only drawn over the 3D view and never changes the colors of the objects. The notches can be previewed live, as in Extend / Cut below, but **Update automatically** is off by default for Notch (a notch is a heavy boolean operation): check it to see the result before **OK**; the preview then follows the target, the profiles and the Gap. The choice is remembered for Notch on its own.

Each profile keeps the piece that reaches its far end, the end of its axis farthest from the target; everything past the target, and the part inside it, is removed. To notch both ends of a profile, notch the result again against the second target: the two notches are chained. If the target does not touch the profile, the profile is kept uncut and a warning is shown in the Report view.

When the target crosses a profile between its ends, select the profile in the list and press **Flip side** (enabled only while a row of the list is selected), or double-click its row, to keep the other piece instead; the row then reads *side flipped*, and pressing it again goes back. Choosing another target puts every profile back to **Auto**. The choice is made per profile, as in [Extend / Cut](#via-extend--cut-command) below.

You can also select the target and then the profiles before clicking the command: the panel starts with them. To pick another target, press **Change target**: the next click becomes the new target, as in [Extend / Cut](#via-extend--cut-command) below.

To change a Notch later, double-click it in the tree: the panel shows its current Gap; click another profile to change the target, change the Gap, or use **Flip side** to keep the other piece. The panel has the same **Update automatically** check box as when creating a Notch, off by default and remembered: checked, each change is applied to the Notch once you pause (**Flip side** at once), with the removed piece in red; unchecked, the panel shows **Pending changes** and **OK** applies them. **OK** keeps the changes in one Undo step, or none when nothing changed in the end; if the result is invalid the Notch is put back and the panel stays open with the reason and the changes pending. **Cancel**, or closing the panel without **OK**, puts the Notch back unchanged, with no Undo step.

In the BOM, a notched end shows the cutting angle `P`: it follows the target shape instead of a single angle.

### Via Extend / Cut Command

**Extend / Cut** brings the end of one or several profiles to a target: each profile gets one trim object, and its end nearest the target ends exactly on the target plane. A profile that stops short is extended (at most ten times its section diagonal, as End Miter); a profile that goes past is cut.

1. Click on the **Extend / Cut** command. The button is always active while a document is open.
2. Pick the target first: click a planar face (of a profile or of any other object), or select a whole profile in the tree. The target and the profiles can be in different Parts, placed anywhere: each profile ends on the target where it really is in the document. With a whole profile, each profile uses the face of the target it meets first, seen from its other end. If it meets the target at a hole or a cutout, the cut is in error: click the face to end on, outside or inside.
3. Then click the profiles to extend or cut. A click adds the whole profile; Ctrl+click drops a listed one. The target itself, and the profiles it is built on, cannot be added: the panel says why.

   A click that cannot work is ignored and the panel says why in its message line, without a dialog: a curved face (any flat face is a target, also one of a NURBS solid), a click inside a sketch (its inner face, for example the frame's guide sketch between the profiles), or a target face parallel to a listed profile (and, the other way, a profile parallel to the target face). The current target and profiles stay as they were.
4. Set **Gap** to leave that distance between the profile ends and the target plane.
5. **OK** creates the trims, each next to its profile in the same folder or Part, in one Undo step. If one of them cannot be made (for example a profile does not point at the target), nothing is created and the panel stays open with the reason. **Cancel** leaves the document unchanged. In the tree each trim shows the Extend / Cut icon and is labelled after its profile, for example `Profile_TC40x40x1.5_001_Tr` (End Miter uses `_Mt`); trims created before keep their label.

The trims are previewed live in the 3D view: the preview replaces each profile, and clicking a previewed trim stands for its profile, so Ctrl+click on it drops that profile. With **Update automatically** (on by default for Extend / Cut, remembered between sessions) the preview follows every change (target, profiles, Ctrl+click, Gap) once you pause; uncheck it to keep the preview as it is, the panel then shows **Pending changes** and checking it again updates the preview. **OK** always creates the current values, even when the preview is out of date. While the panel is open the target is outlined in orange, the profiles (or their previews) in blue, and the pieces the previews cut off in red, so you see what will disappear before **OK**; the outline is only drawn over the 3D view, so the colors of the objects are never changed.

When the target crosses a profile between its ends, the profile keeps by default the piece reaching its far end. To keep the other piece, select the profile in the list and press **Flip side** (enabled only while a row of the list is selected), or double-click its row: the choice is made per profile, the row then reads *side flipped*, and flipping again goes back. Choosing another target, also when editing, puts every profile back to **Auto**: the side depends on the target. With **Update automatically** checked the preview follows at once; unchecked, the panel shows **Pending changes**, as for any other change. When the target does not cross a profile there is no side to choose: the panel says *the target does not cross the profile, there is no side to choose* and the profile is unchanged. The choice is stored in the **KeepEnd** property of each trim: **Auto** (the default, and the behavior of trims saved before it existed), or **Start** / **End** to keep the piece reaching that end of the profile axis. **Start** and **End** apply only while the target crosses the profile between its ends; otherwise the trim behaves as **Auto**. With a whole profile as the target, the side you choose ends on the face that looks at it. When the target is near the middle, **Auto** may not tell the side: instead of keeping a piece that goes through the target, the panel asks you to choose it with **Flip side**, and pressing it again takes the other side. If no profile is selected in the list, the panel selects those that ask for it. On a [bent profile](#bent-pieces) each end is taken along its own straight run, and there is also a side to choose when both ends can reach the target plane, as the two legs of a U before one beam: both may be cut against it.

You can also select the target and then the profiles before clicking the command: the panel starts with them.

To cut profiles between two others, use **Apply and continue** next to OK and Cancel: it creates the cuts against the first target in their own Undo step and keeps the panel open with the same profiles, now cut, and no target. Click the face of the other profile and press **OK** (or **Apply and continue** again): the other end of the same profiles is cut, built on the first cut. OK after Apply and continue with no new target just closes; Cancel removes only the cuts made since the last Apply. A profile already cut against the same target is not cut again: the panel says so. **Notch** has the same button.

To pick another target while creating, press **Change target** next to the target: the next click becomes the new target, then clicks add profiles again. A click the panel refuses as target (for example a listed profile) keeps it armed, and pressing the button again cancels it. The button is hidden while editing, where every click already changes the target.

To change an Extend / Cut later, double-click it in the tree: click another face to change the target, change the Gap, or use **Flip side** to keep the other piece. The panel has the same **Update automatically** check box as when creating, on by default for Extend / Cut and remembered: checked, each change is applied to the trim once you pause (**Flip side** at once), with the discarded piece in red; unchecked, the panel shows **Pending changes** and **OK** applies them. The target and the edited trim are outlined in orange and blue. **OK** keeps the changes in one Undo step, or none when nothing changed in the end; if the result is invalid the trim is put back and the panel stays open with the reason and the changes pending. **Cancel**, or closing the panel without **OK**, puts the trim back unchanged, with no Undo step.

In the BOM, the cutting angle of the moved end is the angle between the target plane and a square cut.

## Bent pieces

A profile on a sketch arc is bent along it, as a tube goes through a bending machine. Lines and arcs that meet without a corner can be one bent tube, straight ends included. Use it for rounded frames, handrails and chair legs. To bend a tube at a corner by cutting a V notch instead, see [Folded miters](#folded-miters).

This example makes a U with two rounded corners and closes it with a straight tube.

1. Draw the path in a sketch: a 400 mm line, an arc, a 500 mm line, another arc and a 400 mm line, with both arcs of radius 100 mm and 90°. Make each arc tangent to its lines; the **Fillet** tool of the Sketcher rounds a corner that way.

2. Launch the Profile tool, choose Metal, Square Hollow, 40x3.0, and select the sketch. The five edges are one row of the list, *Edges 1-5*, and one preview.

![The Create Profile panel with the five edges as one bent piece](images/bent-piece-panel.png)

3. Choose in **Curved path**, under the list of edges, how it is made in the workshop:
   - **One bent piece** (the default): one tube, cut straight and then bent. Here it is 1614.2 mm long: the three lines and the two bends of 157.1 mm.
   - **One piece per edge**: three straight tubes and two bends, to weld them. The ends match at the joints, and the lengths add up to the same 1614.2 mm.

![The same path as one bent piece, and as one piece per edge](images/readme/bent-piece.png)

4. Press **OK**.

5. Draw a 700 mm line between the two ends of the U in another sketch, and make a straight profile of the same size on it.

6. Click on **Create Miter Ends**, select the bent piece and the straight one in the tree (Ctrl+click), and press **OK**. Both corners are mitered. With clicks in the 3D view, only the corner nearest them is.

![The U closed by a straight tube, with a miter at both corners](images/bent-piece-mitered.png)

7. Run the [BOM Tool](#bom-tool) with the cut list. The bent piece has its length before bending, up to the tips of its miters, its cut angles, and its bends in the last column:

| Length | CutAngle1 | CutAngle2 | Ends | Quantity | Bends |
|--------|-----------|-----------|------|----------|-------|
| 1654.2 | 45.0 <40 | 45.0 <40 | `\_/` | 1 | R100.0 90.0° / R100.0 90.0° |
| 740.0 | 45.0 <40 | 45.0 <40 | `\_/` | 1 | |

### The straight bar to cut

Select the bent piece and click **Unfold Bar**, on the **MaxProFrame Folded Miters** toolbar (Spanish *Desplegar barra*). It makes the straight tube you cut before bending: one solid at the document origin, from X = 0 along X, with end A of the piece at X = 0 and its bevels, miters, trims, holes and cutouts in their place. Export it with **File > Export** for a tube laser (see [Unfold and export](#unfold-and-export)), or dimension it on a drawing.

- You can select the profile or any trim, cutout or hole made on it: the bar always has all of them, and follows the piece when you change it or add a cut.
- A hole or cutout on a bend keeps the shape and size you drew, with its center at its distance along the bend. A round hole is cut round and comes out slightly oval once bent; to have it exactly round, drill it after bending.
- A cutout keeps its drawn length too: a long one that starts on a straight and goes on past a bend is cut whole on the bar. Check it, or draw it on one run only.
- The bar is not counted by the BOM, the cut list or the IDs: it is the same piece.
- **Set the K-factor before you cut.** A bender stretches the metal: with the theoretical length the tube comes out a few mm long, and the holes after a bend shift by as much. See [The K-factor of your bender](#the-k-factor-of-your-bender).

It makes no bar, and says why, when a cut has no one place on it: one that reaches another leg of the piece, one on the joint of a closed piece, or one beside a bend on a side that does not follow it; and when two cuts were made side by side on the same piece instead of one on the other. For a bent tube of a Folded Bar, unfold that bar.

### The K-factor of your bender

By default each bend counts by its length along the center of the section. A real bender stretches the metal, how much depends on the machine, the tube and the radius, and the tube has to be cut shorter. The **K-factor** (Spanish *Factor K*) of the piece is that correction. MaxProFrame does not guess it: you measure it once for each tube and radius.

1. Cut a piece of the tube with square ends and measure it, for example 537 mm.
2. Bend it as the real part, with one bend or more.
3. Lay a tape on its **outer face**, along the bend, from end to end: for example 557 mm. On a round tube draw a line first, so that the tape does not slip.
4. In **Create Profile** or **Edit Profile**, with the bent piece selected, click **Calculator** next to **K-factor**. Type both lengths and the total angle, 90° for one square bend and 180° for two.
5. Click **Use**. With a 20 mm tube the example gives a K-factor of 0.363.

![The K-factor of a bent piece, with its calculator open](images/bent-piece-k-factor.png)

- The length to cut, the BOM, the cut list, the price and the bar of **Unfold Bar** follow it, and so does the length of a Folded Bar with bent tubes. The drawn piece does not change.
- 0.5 is the center of the section, with no correction. A smaller K-factor cuts the tube shorter; it can be under 0 with a large radius.
- It is good for that tube and that radius only, so a new piece always starts at 0.5.
- An error of 1 mm with the tape is 1 mm in each bend of 90°. With two bends in the test piece it is half of that.
- Pieces with another K-factor are cut to another length, so they do not share an ID.

### Bring both legs up to a beam

[Extend / Cut](#via-extend--cut-command) works at the straight ends of a bent piece, one end at a time. Here the U of the example, without its miters, reaches a 40 mm beam whose axis is 100 mm away from its ends:

1. Click on **Extend / Cut**, click the beam and then the U. The leg nearest the beam is previewed; of two as near, the panel takes one.

2. Click on **Apply and continue**, and click the beam again. The U is still in the list.

3. Select the U in the list and press **Flip side**, to move the other leg, and press **OK**.

![The two legs of the U extended up to one beam](images/bent-piece-extend.png)

Each leg is 80 mm longer, up to the face of the beam, and the bends do not change: the piece goes from 1614.2 to 1774.2 mm in the lists. A beam across the legs cuts them in the same way.

To move a leg to another beam, double-click its trim in the tree and click the new beam: the same leg is cut or extended. Only **Flip side** changes the leg.

### End a piece on a bent one

The target of **Extend / Cut** can also be a bent piece: click a flat face of one of its straight runs, not a bend, and then the profile to cut or extend, straight or bent. Two bent pieces make a frame with butt joints this way, when their straight ends cross at two corners: at each corner, cut one piece at the inner face of the other, and then extend the other to the outer face of the first.

When you add or take off lines or arcs of the piece clicked, or change the kind of its section, the cut may not know its face any more. It is then in error and keeps its last shape: double-click it, click the face again and press **OK**.

### What to know

- **Length** is measured on the axis through the section's centroid. When the section is moved off the path with an anchor or an offset, the radius of the bends in the lists is that of this axis, not the one of the sketch.
- **To draw with outside sizes and outer radii**, draw the outer outline and align the profile to its inner side, left or right in the alignment picture as you drew it: the preview shows which. An outline of 200 mm, radius 100, 200 mm, radius 100 and 200 mm gives with a 20 mm tube a U of 400 x 300 mm outside. The lists give the radius on the axis, 90 mm.
- **The lengths and angles are those of the finished piece.** The stretch of the metal is the [K-factor](#the-k-factor-of-your-bender) you set; springback is not added, and the smallest radius your machine can bend is not checked.
- **A sharp corner ends the piece**. The path is split there and the panel names the edges.
- **Only arcs of a circle are followed**. Whole circles, ellipses and splines are left out, and the panel names them.
- **Bevels, miters and Extend / Cut need a straight end** longer than the cut. At an end that finishes in a bend, draw a straight line after the arc.
- **Holes and cutouts**: [Drill Hole](#drill-hole) and [Cutout / Hole](#cutout--hole) work on the flat faces of the straight runs and of the bends, and a pattern on a bend follows it. After adding or removing lines or arcs of the path they are in error until you check them.
- **A bent piece that becomes straight, or a straight one that is bent**: its Extend / Cuts are in error and keep their last shape until you check their side. Double-click the cut and press **OK**, or **Flip side** to keep the other part. If the path goes back to what it was, the cut recovers by itself.
- Other commands may not follow the bends: [Commands](commands.md) says which ones, and they tell you so when you click a bent piece. With **One piece per edge** the straight tubes are ordinary profiles, which every command takes.

See About Bends in the [BOM Tool](#bom-tool) for how the lists tell bent pieces apart, and **Curved path** in [Commands](commands.md) for every message of the panel.


## Organizing Objects

Now, you should have something like this:

![alt text](images/70-startwith.png)


You have Profiles, and TrimmedProfiles object (with two differents icons) TrimmedProfiles have Profiles or other TrimmedProfile as child.

There are three solutions to help organizing the project: (accessible from the **MaxProFrame Profiles Group** toolbar and, for Fusion, the **MaxProFrame Part Primitives** toolbar)


- Part Container
- Fusion
- Group Container

My favorite is Part container because it is very close to the manufacturing process. each profile is a unique item that is manufactured, then assembled into a frame (the Part) then assembled into the full project. But you can keep "access" to the profile, as a specific part (cut, make holes...export to STEP, draw it)

The fusion, on the other way, will lock and "fuse" (well...) everything, making it hard to draw a 2D View for specific Profiles. (But for a long time it was the only way to cut and drill the profiles)

### Part Container

(My favorite solution)

I often use Part container for grouping profiles, sketches, etc.

![alt text](images/70-part-container.png)

![alt text](images/71-part-container.png)

You should drag only one object to the container... start by the first sketch, the rest should follow
... I don't know why, but FreeCAD is not happy about a group drag.

Sometime parts and profile get out of the Part Container. (mainly fixed now !)


It allows to group profiles, in a "light" way. profiles can be updated

### Fusion

One can fuse profiles together.

![alt text](images/72-fusion.png)

![alt text](images/72-fusion-done.png)

It allows to group profiles, in a "strong" way. profiles can be updated.

The fusion can be converted into a baseFeature allowing to be used into a Body (PartDesign) (extrude, etc)


**The profiles MUST BE "closed", without any crossed profiles.** The fusion tool need that. And the Body tool as well. Expect bugs if Profiles are not trimmed correctly.

#### Using the fusion in Part Design... ie, making holes !

To use all of these profiles in PartDesign, for instance, to make holes

you need to use a fusion of the profile, and create a body...

![Body](images/80-body.png)

1. Drag and drop the fusion into the body.

![base feature](images/81-basefeature.png)

2. Now, you have a standard Part design Body...

You can map a sketch to any face, and use Part design to do whatever you want !

![Making Holes](images/82-create-sketch.png)
![Making Holes](images/82-making-holes.png)

![Holes Made](images/83-holes-made.png)

### Group Container

(my least prefered solution)

A group is just a folder. Simply add your objects into the Group. You are done. Can't be used in assembly for instance. 


## Cutout / Hole

**Cutout / Hole** (shortcut `M, H`; Spanish *Calado*) cuts holes, slots and clearances in a profile from a sketch drawn on one of its faces.

1. Click on the **Cutout / Hole** command. The button is always active while a document is open.
2. Click a planar face of a profile, a trimmed profile, an existing cutout or a straight wall of a Folded Bar (see [Tools on a Folded Bar](#tools-on-a-folded-bar)), in the 3D view; a face selected before the command is used too. The end faces (the wall thickness at the profile ends), edges and curved faces cannot be cut: the panel says why. Click another face to change it; with Ctrl+Click on several faces the last one clicked is used, since a cutout takes one face.
3. **OK** creates, in one Undo step, a sketch attached to that face and the cutout, both in the same Part or folder as the profile, and opens the sketch. The cutout and its sketch are labelled after the profile, for example `Profile_TC40x40x1.5_000_Ex` and `Profile_TC40x40x1.5_000_Sketch`. The outline of the face is already in the sketch as construction geometry, so you can dimension the hole against the face edges right away. **Cancel** leaves the document unchanged.
4. Draw closed shapes (circles, rectangles, slots); every sketch tool works, including External Geometry.

![alt text](images/90-draw-sketch.png)

5. Close the sketch: the profile is cut and the **Cutout / Hole** panel opens to set the **Cut type** and the **Depth**. The depth starts at the thickness of the wall under the face and can be changed with **Distance**; every change is previewed. **OK** keeps them in one Undo step. **Cancel** asks whether to delete the new cutout together with its sketch. While the sketch is empty, or a shape is not closed yet, the profile is shown uncut.

The cut types are:

- **One wall** (default of this flow): each closed shape cuts only the wall under the face, as deep as that wall. A hole on the top face of a rectangular tube goes through the top wall and leaves the bottom wall intact. The depth comes from the geometry, so it works on any hollow or open profile.
- **Through All**: the shapes cut through the whole profile, every wall they cross.
- **Distance**: the shapes cut as deep as **Depth** (the **Extrusion Length** property).

The **Pattern** group (Spanish *Patrón*) repeats the sketch in one row along the profile. It is unchecked for a new cutout, which cuts the sketch alone. Checked, it has a row for each side of the sketch, **← Backward** (toward the start of the profile's path) and **Forward →** (toward its end), each with its **Cutouts per side** and **Pitch**. The sketch always stays where you drew it, so "1 every 50 mm backward, the sketch, 2 every 30 mm forward" is one cutout of 4 cuts, and the group title shows the total: **Pattern: 4 cutouts** (Spanish *Patrón: 4 calados*). Each copy cuts like the sketch does, with **One wall** the wall under it. The panel warns, without stopping **OK**, when a cutout reaches past the end of the face. Cutouts may overlap: the preview shows them, and there is no warning for it. Unchecking the group cuts the sketch alone again and keeps the values in the fields; it removes an expression on a **Cutouts per side** field, which **Cancel** brings back. More than 1000 cutouts fail with a message. The pattern needs a face along the profile: an end face has no direction for it, so copies on one fail the cutout with a message, which the panel shows too.

To change the cut type, the depth or the pattern, double-click the cutout: the same panel opens with the stored values, and **Cancel** restores them. To change the holes, press **Edit sketch** in that panel: the cut type and depth shown are kept (one Undo step), the sketch opens, and closing it opens the panel again. **Cancel** there restores the cut type and depth only; the drawing stays as you left it, and **Undo** takes it back. Right-click the cutout in the tree and choose **Edit sketch** to open the sketch alone.

A cutout that cuts nothing of a straight piece stays valid, with the piece uncut, and a warning says so:
- The sketch alone, for example after a trim left the piece shorter than where it is, off its width or inside an older cutout: `Cutout / Hole: the sketch cuts nothing of Profile: check where it is.`
- In a pattern, how many cutouts cut nothing and where they are, by their distance from the sketch along the profile, negative backward: for example `Cutouts that cut nothing of Profile: 2 of 6. Along the profile from the sketch: 180, 240 mm.` It also says when none of them cuts.

It is in the panel, in the **Cutout Warning** property and once in the Report view, and it goes away when they cut again. There is no warning while nothing closed is drawn in the sketch, nor for a cutout that cuts something: only some of its shapes, or half over an edge. A document of an earlier version opens as it was saved; its cutouts are checked when they are recomputed. No cutout changes its shape.

When you move the beam a profile with an **Extend / Cut** ends on, its cutouts stay where they are, on the same face. One is in error when its face cannot be told, or when its sketch is dimensioned from the end that moved and FreeCAD lost that edge (`a dimension of Profile_Sketch is taken from an edge of the piece that moved without it`): this happens when the cut goes from shortening the profile to lengthening it, or the reverse. Dimension the sketch from the other end, or put the beam back. On a profile that also has an **End Miter**, a cutout that loses its face is in error until the pieces are back as they were.

**On a bent piece**, over one arc or over lines and arcs, cutouts go on the flat faces: the sides of its straight runs and the flat sides of its bends. Curved faces and the ends are refused, and the panel says why.
- The sketch is cut straight in from the face, where you drew it, and must be parallel to it.
- The pattern goes along the straight run or the bend the sketch is in, its pitch measured on the axis through the section's centroid, and each cutout turns with the bend. All the shapes of the sketch must be in that one run or bend. A cutout with its middle past the end of that run or bend is an error: the pattern does not go on into the next one.
- **Through All** cuts the walls of its own run or bend, not another leg of the piece behind it. **Distance** does not have that limit.
- When the path changes its lengths, radii or angles, the sketch the command makes stays on its face, at the same distance from the end of the bend next to it; a bevel, a miter or a trim of the ends does not move it. A sketch of your own goes where its attachment takes it.
- When lines or arcs are added to the path or taken away from it, also when a straight profile becomes a piece of several edges, the cutout is in error: double-click it, check where it is now, and press **OK** to leave it there.
- So it is when the section is moved, turned or mirrored on its path (its offsets, anchor or rotation): the sketch goes with the path, not with the section. Move the sketch if you did not dimension it to the outline of the face.
- A path changed in one step for another one with the same order of straights and bends cannot be told apart: check the holes and cutouts of the piece then.
- So it is if FreeCAD gives its face to another side of the piece, as a bevel may do at an end drawn as several lines in a row, or if its sketch goes to another straight or bend.
- A sketch that cuts nothing of the piece is an error too, not a warning as on a straight one.

### With your own sketch

You can still cut with a sketch you made yourself: attach a sketch to a face of the profile (Sketch tool, Attach to "Plane Face") and draw the shapes.

![alt text](images/90-create-sketch-on-face.png)

Select the face and the sketch (in either order) and click **Cutout / Hole**: the cutout is created directly, with **Through All**, the sketch is moved into the profile's Part, and a panel opens to choose the cut type.

![alt text](images/92-extrudedcutout-done.png)


## Drill Hole

**Drill Hole** (Spanish *Agujero*) drills round holes on a planar face of a profile, placed from a corner, the middle of an edge or the center of that face, without drawing a sketch. Use **Cutout / Hole** for slots and free shapes.

1. Click on the **Drill Hole** command, next to **Cutout / Hole**. The button is always active while a document is open.
2. Click a planar face of a profile, a trimmed profile, a cutout or a straight wall of a Folded Bar (see [Tools on a Folded Bar](#tools-on-a-folded-bar)). The face shows nine circles: its four corners, the middle of each straight edge and its center. A curved edge (an arc of a notch, a hole already in the face) has no middle circle. One click on a circle is where the holes are measured from: a corner measures both offsets from it; the middle of an edge along the profile measures **Offset along** from the middle of the face length and **Offset across** from that edge; the middle of an edge across the profile measures **Offset across** from the middle of the face width and **Offset along** from that edge; the center measures both from the middle of the face, so offsets 0 put the hole there. Each click replaces the previous point, nothing is combined. A click on the face takes the circle nearest to the click, so you do not have to hit it, and a click on a vertex of the face takes that corner. The point the offsets are measured from is the one filled orange circle, the others are white, and the vertex line of the panel names it: the vertex, for example `Vertex3`, `Middle of Edge5` or `Center of the face`. A click on a circle selects nothing under it. A face and a vertex selected before the command are used too. A face selected without a click point (from the tree) keeps the vertex only when the vertex is on it. End faces, edges and curved faces (a round tube, the fillets of a beam) are refused, and the panel says why.
3. Set the holes:
   - **Offset along** and **Offset across**: the distance from the clicked point to the origin of the pattern (the hole at the point), along the profile and across it. A new hole starts at 0 mm, on the picked point: from a corner or an edge it then cuts across the border of the face until you type a distance. Measured from a corner or an edge, positive goes into the face, so "25 mm from the corner" keeps its meaning when the profile is rotated. Measured from the middle of the face, **Offset along** is positive toward the end of the profile's path (the end of the sketch edge it was made on) and negative toward its start, and **Offset across** is positive to one fixed side of the face, whatever corner is stored.
   - **Diameter** of the holes. A new drill hole opens with the diameter of the last one confirmed with **OK** or **Apply and continue** (10 mm the first time), also after restarting FreeCAD; **Cancel** does not change it. A double-clicked drill hole shows its own diameter.
   - **Pattern**: check the group to drill more holes in the same object; unchecked (the default for a new hole) it is one hole at the point the offsets give, and its fields are hidden. Each row adds holes on one side of that point: **Along ← backward**, **Along → forward**, **Across ← backward** and **Across → forward**, each a **Holes per side** count (the holes added on that side, not counting the hole at the point) and a **Pitch** (the distance between them, available once the count is above 0). Forward is the direction an offset is positive in: into the face from a corner or an edge, toward the end of the profile's path along and to the fixed side across from the middle. Holes along and across make a grid. **Hole at the point** (on by default) drills the hole at the point itself; off, a pair on each side of the point has no hole in the middle. For example backward 3 every 20 mm and forward 5 every 30 mm drill 9 holes: 3, the one at the point, then 5. The group title shows the total of holes drilled, for example **Pattern: 9 holes** (Spanish *Patrón: 9 agujeros*). While the group is checked, the panel warns when holes overlap: a side whose **Pitch** is smaller than the **Diameter** (one line for the holes along, one for across), or, with **Hole at the point** off, the two holes on each side of the point closer than the diameter. It is only a warning: OK still drills them, in case you want them to overlap. Unchecking the group drills one hole again and keeps the field values for when you check it again. A drill hole has at most 1000 holes, and at least one: with **Hole at the point** off and every count at 0 the panel says so. A drill hole with a pattern opens with the group checked. Drill holes saved by 1.5.0 with **Count** and **Pitch** open with the same holes, as holes forward along; an expression on **Count** or **Pitch** moves to the forward along row.
   - **Cut type** and **Depth**: **One wall** (default) drills only the wall under the face, **Through All** drills every wall the holes cross, and **Distance** drills as deep as **Depth**. With **One wall** and **Through All** the depth box shows the thickness of the wall under the face.
4. With **Update automatically** checked (the default, remembered), the holes are previewed once you stop typing. Uncheck it to change several values on a heavy model; the panel then says **Pending changes**.
5. **OK** creates the drill hole with the panel values, also when the preview is out of date, in one Undo step. It goes in the same Part or folder as the profile and is labelled after it, for example `Profile_TC40x40x1.5_000_Dh`. **Cancel** leaves the document unchanged.
6. To drill several holes without running the command again, click **Apply and continue** (Spanish *Aplicar y seguir*), next to **OK** and **Cancel** in the panel's button row, instead of **OK**, once a face and a point are picked. It creates the drill hole like **OK**, in its own Undo step, and keeps the panel open waiting for a click on a face, with every value kept (offsets, diameter, pattern, cut type and depth): only the face and the point change with the next click. Click a face of another profile, or of the profile you just drilled, for example its other end or another face of the same tube: that profile now shows the drill hole just created, so the next hole is built on it and both stay cut. **Cancel** then drops only the hole in progress, the applied ones stay; **OK** with no face picked since just closes the panel. The button is not shown while editing a drill hole.

To change a drill hole, double-click it: the same panel opens with the stored values, and clicks change the face and the point. **OK** keeps the changes in one Undo step, or none when nothing changed; **Cancel** restores the stored values. When you move the hole to another profile, the profile it left is shown again, and a hole still labelled after its old profile is labelled after the new one.

The hole remembers where its vertex was. When the profile changes and FreeCAD renumbers its vertices, the hole finds its vertex again and stays in place. When an end of the piece moves along the profile (a longer or shorter piece, an end offset, another **Extend / Cut**, or a frame resized from a spreadsheet), a hole measured from a corner of that end follows it and keeps its offsets: 22 mm from the end stays 22 mm. When the vertex is gone (for example the section changed size and no corner is left where it was), the hole keeps its place and its **Reference Warning** property, also shown in the panel, says "The reference vertex changed: check the hole." Double-click the hole and pick a point to place it again; the warning also clears when the vertex comes back.

A hole that cuts nothing of the piece is told:
- One hole alone, or a pattern in which none cuts, is in error: the message says to check the offsets, the face and the vertex, or the offsets and the pattern. Think of a hole typed past the end of the bar, one inside a larger hole, or one whose wall moved away as the section changed.
- A pattern in which some holes cut and others do not (past the end of the bar, off its width, over a miter, a cut or another hole) stays valid, and a warning says how many cut nothing and where they are, along and across from the point: for example `Holes that drill nothing of Profile: 2 of 6. Along and across from the point: (180, 0), (240, 0) mm.` It is in the panel, in **Reference Warning** and once in the Report view, and it goes away when all of them cut.
- A hole partly over an edge cuts what it covers, without a warning.

A document of an earlier version opens as it was saved; its holes are checked when they are recomputed. No hole changes its place.

**On a bent piece**, over one arc or over lines and arcs, holes go on the flat faces: the sides of its straight runs and the flat sides of its bends. Curved faces and the ends are refused, and the panel says why.
- Each straight run and each bend is measured by itself: the nine circles are those of the run or bend you click.
- **Offset along** and the pitch along follow the bend, measured on the axis through the section's centroid, the one its cut length is measured on. A hole near a bevel or a miter is measured from the corner you pick, where the cut leaves it.
- A hole whose center is past the end of its run or bend is an error, also one of a pattern: a pattern does not go on into the next one.
- Holes are round in the bent piece; the change of their shape while bending is not worked out.
- **Through All** drills the walls of its own run or bend, not another leg of the piece behind it. **Distance** does not have that limit.
- When the path changes, the hole keeps its place in its run or bend, from the corner it was measured from. When lines or arcs are added to the path or taken away from it, nothing says which one the hole goes on: it is in error until you double-click it and click its face again.

A slot across the whole width of a face makes two faces of it: a pattern stays on the one you pick.

The cut list and the IDs treat a drill hole like a cutout.


## Profile Pattern

**Profile Pattern** (Spanish *Patrón de perfiles*) repeats a piece along a straight edge, for example the 20 slats of a table top between the two long sides of its frame. The copies are Links to the piece: they are light, a change to the piece (section, length, miters, cutouts, holes) shows on every copy, and the BOM, the Cut List and the Piece Table count each copy as one more piece with the piece's ID.

1. Select the piece to repeat: a profile, a trimmed profile, a cutout, a drill hole or a whole Folded Bar (see [Tools on a Folded Bar](#tools-on-a-folded-bar)). Click on the **Profile Pattern** command, next to **Drill Hole**. Without a piece selected the panel waits for a click on one.
2. Click a straight edge for the direction, for instance an edge of the frame. An edge selected with the piece before the command is used too.
3. Choose the **Mode**:
   - **Count and pitch**: **Copies** is the number of copies, not counting the piece, and **Pitch (center to center)** the distance from one to the next. **Sense** puts them in the sense of the edge (from its first vertex to its last), **Inverted** against it, or **Symmetric (count on each side)**: that many copies on each side of the piece (pattern ← piece → pattern). The piece does not move.
   - **Between faces**: click the two planar faces the pieces go between, for example the inner faces of the two ends of the frame. **Pieces (the original included)** is the total number of pieces, the selected one too. Every piece ends up between the faces with the same free gap between neighbours and between each face and the piece next to it; the pitch follows, and the panel shows the gap and the pitch. The selected piece moves to the slot next to the first face clicked, by its own **Offset X** / **Offset Y** (for a trimmed profile, a cutout or a drill hole, those of its profile), so it stays on its path. That is why the edge has to run across the piece: with an edge along it, or a piece without a path edge, the panel says why **Between faces** cannot be used. When the pieces do not fit, the panel says so.
4. The preview follows the panel while **Update automatically** (in the **Preview** group) is checked; unchecked, it waits for **OK**, which is handy with many copies. The choice is remembered. **OK** creates the pattern and its copies in one Undo step, in the same Part or folder as the piece; **Cancel** leaves the document unchanged, the piece where it was.

To change a pattern, double-click it: the same panel opens with its values. Each reference has a row: **Piece**, **Direction**, **Face 1** and **Face 2** (the faces only for **Between faces**). Long names are shortened in the middle, keeping the face or edge (`Frame_80x40…003 · Face2`); hover over the row for the full name. To replace one, press its **Change** button and click the new piece, the new straight edge, or the two new faces (the button releases itself after the pick, or press it again to give up). A click with no **Change** pressed only fills what is still missing, so a stray click never changes the pattern. With a new piece the copies show it. A piece that **Between faces** moved while the panel is open goes back to where it was (at the next preview, or at **OK** with **Update automatically** unchecked); the former piece of a pattern that was already **Between faces** when you opened it stays where it was placed, and the panel says so: the pattern does not keep where it was before, move it yourself if needed. A copy of a pattern cannot be the piece. The copies are added, removed or moved to match, in one Undo step; **Cancel** puts the pattern back. The Count, Pitch, Sense and Mode can also be changed in the property editor. The copies are listed under the pattern in the tree; hiding the pattern hides its copies, and showing it shows them. They stay in the Part or folder of the piece, so a TechDraw view or an export of that Part includes them. Deleting the pattern deletes its copies and keeps the piece.

A trim, cutout or drill hole made from the piece after the pattern shows on every copy too: at the next recompute the copies follow the last piece built on the piece (a hole on a trim on the profile: the hole), the one shown in the 3D view. **Between faces** still moves the piece by the offsets of its profile.

**Populate IDs** gives the copies the ID of the piece they copy, never one of their own: selecting the copies numbers the piece. With **Include Part count in PID**, the count includes the copies. **Reset IDs** on a copy clears the ID of the piece, of its profile and of every copy, and its confirmation counts them all.


## Folded miters

A **folded corner** joins two tubes without cutting them apart: the tube is one bar, the laser cuts a V notch through the walls on the inside of the corner, and the wall on the outside of the corner stays whole and is bent. Folding the bar closes the V. MaxProFrame draws the folded bar with its real bend radius and unfolds it into one straight solid with every cut, which you export for a CNC tube laser. Each corner chooses how its inner wall is cut: a **Miter**, tilted, for a laser with a bevel head, or a **Stepped** joint made of straight cuts only, for any tube laser (see [Miter or stepped joint](#miter-or-stepped-joint)).

The commands are on the **MaxProFrame Folded Miters** toolbar and in the **MaxProFrame > Folded Miters** menu (Spanish *Ingletes plegados*): **Folded Bar** (*Barra plegada*) and **Unfold Bar** (*Desplegar barra*). **Interlock** (*Encastre*, see [Interlock](#interlock)) is on the **MaxProFrame** toolbar and in **MaxProFrame > Profiles and Cuts**, after **End Miter**, **Extend / Cut** and **Notch**, because it also works on straight tubes.

### Draw the frame

Draw the frame as usual: a sketch with its lines and **Create Profiles** on them, for example a rectangle of four 50x50x2 tubes. The tubes must be **Square Hollow** or **Rectangular Hollow**, the same size and material, and continue each other across every fold: give them the same anchor, offsets and rotation. A square tube may be turned a quarter turn. Corners at any angle fold, from almost straight to almost turning back (less than 180 degrees), and each corner can bend over its own wall, so a zig-zag chain folds too. A corner must bend over a wall of the tube, not across one of its edges.

The wall thickness and the material of the bar are the ones of the profile of its tubes: there is nothing else to set up before folding.

Holes and cutouts made on the profiles (**Cutout / Hole**, **Drill Hole**) and the **End Miter** of the open corner and of the free ends are part of the bar: they are carried to the unfolded bar. An open corner with a **Stepped** joint replaces the End Miter of its two ends with its own cut (see [The open corner of a closed frame](#the-open-corner-of-a-closed-frame)). A corner that folds must have no miter or trim of its own: the panel says which one cuts there, to delete it or to make that corner the open one. Only in a frame of two tubes may the End Miter of the open corner cut at the fold too (see [Tubes with bends in the bar](#tubes-with-bends-in-the-bar)).

### Tubes with bends in the bar

A tube bent over an arc, or over lines and arcs, can be part of a bar, open or closed, at an end or between two others. The bend may be in the plane of the folds or in another one.

1. Draw the path in a sketch: lines, with an arc tangent to its neighbors where the tube bends and a sharp corner where it folds. Leave a straight between each bend and each fold.
2. Run **Create Profiles** on its edges: each run of tangent lines and arcs is one bent tube (see [Bent pieces](#bent-pieces)).
3. Click **Folded Bar** and the tubes in order, as below. The bent tube folds at its straight ends, and its bends stay where you drew them.

In a closed frame of two tubes, join the open corner with **End Miter** or **Extend / Cut**, before or after folding, on the bar or on its tubes. For **End Miter**, click the two tubes near the open corner: only that corner is mitered. A miter that cuts both corners (made with the tubes selected in the tree, or saved before) serves too: the bar takes it at the open corner and leaves it out at the fold.

**Unfold Bar** gives one straight solid with the bends laid out: cut it, bend it at the factory, then fold it. Holes and cutouts can be on the bends too: the folded bar has them where you drew them, and the straight one as in [The straight bar to cut](#the-straight-bar-to-cut), with the shape you drew and the center in its place. The bar is refused, and the panel says which tube or cut is the cause, when:

- a hole or cutout on a bend has no one place on the straight bar, for the same reasons and with the same messages as there;
- a cut on a bend goes as far as the fold: "Profile001 has a cut on a bend that reaches its fold: move it, or leave more straight between them.";
- the open corner of a closed frame has a **Stepped** joint: "Profile001 is bent: the open corner of its frame cannot be Stepped, set its Joint to Miter.". The folded corners can be Stepped;
- the straight is too short: "Profile001 needs at least 20 mm of straight between its fold and its bend: it has 15 mm.".

### Folded and open corners

Every corner where two of the selected tubes meet folds, except one: a closed frame (the rectangle) has to stay open at one corner, where the bar starts and ends. So a rectangle of four tubes has three folded corners and one open corner. An open chain (an L, a U) folds at every corner and has its two free ends.

The first tube you select is where the bar starts. In a closed frame the bar opens, at first, where the first and the last selected tubes meet; **Remove** on another corner opens the frame there instead (see below). A frame of only two tubes, at least one of them bent, has the same two at both corners: click them near the corner to fold, and the other one stays open (**Remove** swaps them). Selected in the tree, without a click, the first one says which corner opens. In an open chain, the first selected tube must be at one end of the chain.

### Create the Folded Bar

1. Click **Folded Bar**: the panel opens at once, as in **Create Miter Ends**.
2. Click the tubes in the 3D view in order around the frame, the first one where the bar starts. Each one clicked joins the end of the bar, and the corners, the messages and the preview follow; a trimmed profile, cutout or drill hole made from a listed tube takes its place. **Ctrl+click** a listed tube (or the preview over it), or deselect it, to drop it. A tube that another Folded Bar folds is not listed, and the panel says why: "Profile004 is folded by FoldedBar: a tube folds into one bar only.". Clicking another Folded Bar extends that bar instead of making a second one: the panel closes and that bar opens for editing (see [Edit the bar](#edit-the-bar)), with the tubes listed so far added at the end of the bar each one meets, in any order; a listed tube that meets neither end is left out, and the panel says why. Clicking anything else that is not a tube does nothing. Tubes selected before clicking **Folded Bar** are listed already, in the order they were selected.
3. The **Corners** group (Spanish *Esquinas*) shows the bar:
   - **Tube**: the material and the wall thickness of the tubes, read from their profile, for example `Steel · 2 mm`. It is only shown: to change it, change the profile.
   - The **corner list**: one row per folded corner, from the start of the bar, naming its two tubes and its values, for example `1 · Profile → Profile001 · R 10 mm · key · clearance 0.5 mm`; a corner with a **Stepped** joint ends its row with `· stepped`. A closed frame ends the list with its open corner, `Open · Profile003 → Profile`, which does not fold: selecting it edits only its **Joint**, **Step depth**, **Flip step** and **Clearance**, the other fields stay disabled. Until two tubes meet end to end the list says what to do: "Click the tube where the bar starts.", then "Click the next tube, after Profile.", or the tubes picked so far when they fold no corner yet, while the bottom of the panel says why (for example "Select at least two profiles that meet end to end.") and **OK** stays disabled.
4. Click a row to select that corner: the 3D view draws it over the preview, in the selection color and semitransparent, so it stays visible behind other shapes: the part of the bar around the corner, the whole bend and a stretch of each tube. The open corner is drawn at both ends of the bar. This drawing is not a FreeCAD selection: nothing is selected while a corner is drawn, and it goes when you select another corner, clear the list selection, or press **OK** or **Cancel**. While the preview does not fold the corner yet, its two tubes are selected instead. The **Corner** group shows its values. A value you change goes to that corner only. **Ctrl+click** or **Shift+click** selects several corners: every selected corner is drawn, a field whose value is the same in all of them shows it, a field that differs shows **Mixed values** (Spanish *Varios*), and a value you type or check goes to every selected corner. To give all the corners the same value, select every row and set it. With no corner selected the fields are disabled.
5. The **Corner** group (Spanish *Esquina*) holds the values of the selected corners. A value you type applies once the field is done, with Enter (the panel stays open: press **OK** to finish), Tab or a click elsewhere; the arrows and the mouse wheel apply it at once.
   - **Outer radius** (Spanish *Radio exterior*): the radius seen outside the bend, the one the design shows. MaxProFrame bends the wall with the inside radius, the outer radius less the wall thickness: an outer radius of 30 mm on a 1.5 mm tube bends with an inside radius of 28.5 mm. The outer radius is at least twice the wall thickness (an inside radius of at least the wall thickness).
   - **Clearance**: the gap between the two flanks of the V and around the key, half on each side, as the **Gap** of **End Miter**. The round cuts of the relief move back the whole clearance, so the folded corner keeps that gap between the side walls and the bent wall too.
   - **Interlocking key**: a half circle centered on the miter line (where the two flanks meet when the corner folds), at the middle of that line as seen on the side of the folded bar, from the gap of the round relief cut to the inside corner. With a large radius that middle falls below the bend axis, inside the round part of the side wall the relief keeps. When the key does not fit at the middle (the V is too narrow there, or the key would reach the relief or the inner wall), it slides along the miter line to the nearest place where it fits. It stands out of one flank of the V and fits a half-circle socket cut into the other flank, so the folded corner locks in place. Uncheck it to cut the V without a key.
   - **Key diameter**: the diameter of the key. **Default** uses a quarter of the tube size across the bent wall; type a value to change it on this corner.
   - **K-factor** (Spanish *Factor K*): where the neutral axis of the wall sits, which gives the length the bend takes (see [Developed length and K-factor](#developed-length-and-k-factor)). **Automatic**, the default, takes it from DIN 6935; a value above 0 up to 1 replaces it on this corner.
   - **Joint** (Spanish *Unión*): how the inner wall is cut, **Miter** (*Inglete*) or **Stepped** (*Escalonada*); see [Miter or stepped joint](#miter-or-stepped-joint).
   - **Step depth** (Spanish *Profundidad del escalón*), only for a Stepped joint: how deep the step goes into the tube, across the bent wall. **Automatic**, the default, is the larger of the wall thickness and the outer corner radius of the tube.
   - **Flip step** (Spanish *Invertir escalón*), only for a Stepped joint: swaps the two tubes, so the other one covers the step.
   - **Hinge at tangent** (Spanish *Bisagra en la tangente*), off by default: starts the V and the relief where the rounded edges of the tube end, instead of at the inside face of the bent wall. Off, on a thin-walled tube whose corner radius is larger than the wall thickness, the cut runs through the rounded edge next to the bent wall: a tube laser tilts its head there, toward the center of the round, and the seam does not close cleanly after bending. On, the rounded edges and the side walls up to where they end bend with the wall, so every cut of the notch crosses flat faces only. The height comes from the profile: the larger of the wall thickness, its outer corner radius and the wall thickness plus its inner corner radius (a 40x40x1.5 tube with radii of 3 and 1.5 mm starts the notch 3 mm from the outer face instead of 1.5). A profile without rounded edges (its **MakeFillet** property false) folds as with the option off. The open corner does not fold, so the check box is disabled while it is selected.

   A new corner starts with the values last set in the panel: if you made a corner with an outer radius of 30 mm and a clearance of 0.2 mm, the next corner you add has them too. The values are remembered when you press **OK**, also after restarting FreeCAD; the first time they are an outer radius of 10 mm, a clearance of 0.5 mm, the key on with its **Default** diameter, an **Automatic** K-factor and a **Miter** joint (with an **Automatic** step depth and the step not flipped), with **Hinge at tangent** off. The open corner of a new frame takes the joint of the first corner until you change it on its own row.

   With one corner selected, **Outer radius**, **Clearance**, **Key diameter**, **K-factor** and **Step depth** take FreeCAD expressions: click the **Fx** icon at the right of the field, or type `=` (see [Expressions in panel fields](#expressions-in-panel-fields)). The expression goes on the Folded Corner object of that corner (see [Folded Corner objects](#folded-corner-objects)), so it appears once the preview exists. With several corners selected the fields take plain values only.

   Every notch also gets a round relief at the bottom of the V, next to the wall that bends, so the walls do not collide while bending. It is always cut and has no setting: its radius is the inside radius of its corner, so the round part of the side wall it keeps folds around the bend axis and meets the bent wall with no gap and no overlap.
6. **Remove** (Spanish *Quitar*) acts on the selected corner:
   - In an open bar, only the first and the last corner can be removed: Remove takes off the tube at that end of the bar. A corner in the middle cannot be removed, and the button is disabled. A bar being edited keeps at least two tubes.
   - In a closed frame, select one folded corner: Remove opens the frame there. That corner becomes the open one, the bar now starts and ends there, and the former open corner folds, with the values last set. In a frame of two tubes the folded corner keeps its values.
7. With **Update automatically** checked (remembered) the preview follows the panel; unchecked, the panel says **Pending changes** and the bar waits for **OK**.
8. **OK** creates the Folded Bar in one Undo step, in the same Part or folder as the first tube; **Cancel** leaves the document unchanged. The tubes are hidden and shown under the bar in the tree, followed by its corners: the bar replaces them.

What keeps the bar from folding is shown at the bottom of the panel, and **OK** stays disabled until it is fixed:

- **Radius limits**: the outer radius of each corner is at least twice the wall thickness and at most the largest radius whose inside of the bend still passes outside the inner corner of the tube, less two wall thicknesses, plus the wall: (tube size across the bent wall − wall thickness) / (1 − cos(angle / 2)) − wall thickness, rounded down to 0.1 mm. It depends on the angle of each corner, and the key takes no room from it. Outside them, the panel names the corner and shows its allowed range, for example "The outer radius of the corner between Profile and Profile001 must be between 4 and 161.8 mm." for a 50x50x2 tube bent at 90 degrees, or up to 129.9 mm for a 40x40x1.5 tube. With **Hinge at tangent** on, the smallest outer radius is the hinge height plus the wall thickness, so the rounded edges that bend keep an inside radius of at least the wall thickness: 6 mm for a 50x50x2 tube with an outer corner radius of 4 mm. With a large radius the bend axis lies past the inner wall: the inner corner stays sharp and the outer wall becomes a wide round. Each tube must also be long enough for the round of its corners.
- **Tube too short**: along the outer wall, each tube must hold the rounds of the folded corners at its ends. Each folded corner takes outer radius × tan(angle / 2) of it, measured from the outer corner of the frame as drawn; an open end of the chain takes nothing. Some straight outer wall must be left between them: when they take the whole tube or more, the panel names the tube, for example "Profile001 is too short for the radius of its corners.": a 50x50x2 frame with 200 mm sides (250 mm outside) holds two 90 degree corners with an outer radius of 122 mm (2 × 122 = 244 mm), not 132 (2 × 132 = 264 mm). Make the outer radius of one of those corners smaller. An end tube of a closed frame must also hold the **Stepped** joint of the open corner: "Profile003 is too short for the stepped joint of the open corner." (see [The open corner of a closed frame](#the-open-corner-of-a-closed-frame)).
- **The key does not fit** anywhere on the miter line: "The key does not fit in the notch between Profile and Profile001: make it smaller." Make it smaller, or turn it off; with a clearance of half the key diameter or more, the key cannot stand out of its flank either. When not even the smallest key fits (its socket taller than the side wall wherever it sits, which a very large clearance causes, or a radius near the largest, where the miter line is only a millimeter or two long), the panel says "The key does not fit in the notch between Profile and Profile001 with this radius: make the radius smaller or turn the key off."
- A **K-factor** set in the property editor out of its range: "The K-factor of the corner between Profile and Profile001 must be between 0 and 1."
- A **step depth** out of its range, on a Stepped corner: "The step depth of the corner between Profile and Profile001 must be between 2 and 24.9 mm." (see [Miter or stepped joint](#miter-or-stepped-joint)), or a step that does not fit at the angle of its corner: "The step of the corner between Profile and Profile001 does not fit at this angle: make the step depth smaller."
- The tubes do not form one chain, are not the same tube, or do not continue each other: the panel names them.

### Miter or stepped joint

The **Joint** of a corner says how the laser cuts its inner wall, the wall opposite the one that bends:

- **Miter** (the default, and the joint of every corner made before): the flanks of the V go through the inner wall too, tilted at half the bend angle. It is a bevel cut: the laser needs a head that tilts.
- **Stepped**: the inner wall gets an interlock made only of straight cuts, square to the tube, so any tube laser cuts it. Below the inner wall the side walls keep their V. Across the inner wall, from the inner face to the step depth, one tube ends straight and covers the step, and the other ends straight past it, so when the corner folds its end rests on the first one. The side walls of the second tube give way where the end of the first one folds into them. The folded corner is one solid with no overlap between the tubes.

The step is computed for the angle of each corner:

- At 90 degrees the end of the covering tube is flush with the inner face of the other one, and the other one rests on it over the whole wall: full contact.
- Under 90 degrees a small wedge-shaped groove opens on the inside of the corner, between the end of one tube and the face of the other, step depth × cot(angle) wide (1.2 mm at 60 degrees with a 2 mm step): a weld groove.
- Over 90 degrees no gap shows: the tip of the covering tube ends hidden inside the other one.

**Step depth** is how deep the step goes into the tube, measured across the bent wall from the inner face. **Automatic** (0) takes the larger of the wall thickness and the outer corner radius of the tube, so the tilted flanks below the step never cross the rounded edge of the stepped wall. A value of your own must be at least the wall thickness and less than half the tube size across the bent wall, and it must leave the relief clear: on a 50x50x2 tube it goes from 2 to 24.9 mm. The relief rises with the outer radius but stays well below it, since its round cuts keep most of it: at 90 degrees an outer radius of 32 mm still allows 24.9 mm, one of 102 mm up to 8.8 mm (automatic K-factor, no clearance). The key stays below the step: with a deep step it slides along the miter line, or does not fit (see the messages above). At a sharp angle a deep step may reach the other tube's side of the V: the panel says "The step of the corner between Profile and Profile001 does not fit at this angle: make the step depth smaller."

**Flip step** swaps the two tubes: by default the tube before the corner (in the order of the bar) covers the step, flipped the tube after it does. The **Clearance** of the corner also opens every pair of faces of the step that meet when folded by all of it, as it opens the flanks of the V: the end of the covering tube and the cut of the other tube under it move back half of it each, and the other tube moves back all of it from the faces of the covering tube that stay (its inner face, and the bottom of its step under 90 degrees). At the open corner the same goes for both steps. With a clearance of 0.2 mm, every face of the joint that rests on another one once folded is 0.2 mm from it.

#### The open corner of a closed frame

The open corner of a closed frame does not fold: the bar starts and ends there. With a **Miter** joint (the default) its two ends keep their own **End Miter**, as before. With a **Stepped** joint MaxProFrame cuts both ends of the bar itself, so they interlock when the frame is closed, and replaces the End Miter of those two ends there. Only the End Miter is replaced: the holes, cutouts and notches you made on the two end tubes stay, also inside the joint and where they touch it.

The joint:

- the inner wall is stepped as at a folded corner, and the outer wall gets a step too, the same depth deep from the outer face, the other way round: the last tube covers the step of the inner wall and the first tube the step of the outer wall, so each end holds the other. **Flip step** swaps both.
- the side walls between the two steps keep the miter.
- at an open corner that is not square, nothing sticks out past the outer faces of the tubes: the step of the outer wall leaves a notch at the outer edge of the corner, a groove for the weld. When the step depth is more than the wall thickness, the outer wall of the tube that covers the step of the inner wall (the last tube, the first one with **Flip step**) goes on into that notch with a second step, the wall thickness deep, as far as it stays clear of the other tube and of the clearance, so the groove is smaller: about 5.8 mm along the outer face of the last tube at 120 degrees with a 4 mm step on a 2 mm wall, about 3.5 mm at 60 degrees (6.9 mm and 4.6 mm without the second step). The second step is a straight cut too, and nothing of it passes the outer faces. A square open corner has no notch and keeps its shape.

Each end tube must be long enough for the joint: where the joint reaches into an end tube, it must stay short of what the folded corner at the other end of that tube cuts into it (its V, its step, its key). When it does not, the Folded Bar panel names the tube, for example "Profile003 is too short for the stepped joint of the open corner.", and **OK** stays disabled, as for the other "too short" messages. Make that tube longer, or the step depth of the open corner or the outer radius of that folded corner smaller.

In the panel, select the open row to set its **Joint**, **Step depth**, **Flip step** and **Clearance**; with folded corners selected too, only those fields can be changed. The row ends with `· stepped` too, for example `Open · Profile003 → Profile · stepped`.

### Interlock

**Interlock** (Spanish *Encastre*) joins two tubes with parts cut by the laser that locate one on the other while they are welded. It has two kinds, and the two faces you click tell which one it makes:

- **Fingers** (*Aletas*), at a folded corner of a Folded Bar: click the inner walls of its two tubes (see [Fingers at a folded corner](#fingers-at-a-folded-corner)).
- **Fingers** too, at an **End Miter corner** (*esquina en inglete*), where two separate tubes are each cut by an End Miter against the other: click the inner walls of the two tubes (see [Fingers at an End Miter corner](#fingers-at-an-end-miter-corner)).
- **Tabs** (*Lengüetas*), at a T joint, where a crossbar ends against a face of a rail: click a wall of the crossbar and the face of the rail it butts against (see [Tabs at a T joint](#tabs-at-a-t-joint)).

Before the first face, the panel says "Click the inner walls of the two tubes at a folded corner of a Folded Bar or at an End Miter corner for fingers, or a wall of a crossbar and the face of the rail it butts against for tabs.". The panel tries the folded corner first, then the End Miter corner, then the T joint: two faces of tubes cut by an End Miter against each other are never taken for a T joint.

To see which corner or joint an Interlock is, select it alone in the tree, or open its panel: the 3D view draws its two faces over the tubes, always visible, and a dot in the selection color at the corner (the inner vertex where the two inner walls meet) or at the T joint (where the crossbar wall meets the rail face). **Orange** is the face of the tube that owns the first finger (**Flip** swaps the colors) or, for Tabs, the rail face the slots go through, as the target of Extend / Cut; **blue** is the other tube's face (for Tabs, the crossbar wall that carries the tabs). The drawing follows every change, in the panel or in the property editor while the Interlock stays selected. The drawing goes away when you deselect the Interlock or close the panel; it changes neither the selection nor what is shown, **Delete** deletes the selected Interlock as before, and it is not part of the document (nothing is saved, nothing goes to TechDraw).

#### Fingers at a folded corner

**Interlock** adds fingers cut by the laser at the inner vertex of a folded corner, where the inner walls of its two tubes meet, so the two tubes locate each other while the corner is folded and welded. Across the inner wall, from its inner face to the finger depth, the wall is split along the bend axis into fingers that belong to one tube and the other in turn: each finger is a step of the [Stepped joint](#miter-or-stepped-joint), covered by the tube before the corner and then by the tube after it. Below the fingers the corner keeps its own joint (Miter or Stepped, with its key and relief). Every cut is straight, square to the tube or to the inner wall, so any tube laser cuts it. The fingers are cut in the Unfolded Bar, the Folded Bar folds into one solid with them, and the developed length does not change.

1. Click **Interlock** on the MaxProFrame toolbar (**MaxProFrame > Profiles and Cuts**).
2. Click the inner wall of each of the two tubes at a folded corner of a Folded Bar: their faces on the inside of the corner. Faces selected before the command count too. The Interlock is made at once and shows on the bar; the **Corner** group (Spanish *Esquina*) names its two tubes, for example `Corner: Profile → Profile001`.
3. The **Fingers** group (Spanish *Aletas*) sets them; each change shows on the bar at once:
   - **Count** (*Cantidad*): the number of fingers, at least 2. The tube before the corner, in the order of the bar, owns the first one.
   - **Finger width** (*Ancho de aleta*): **Even** (*Uniforme*, 0) splits the tube evenly; a value makes every finger but the two outermost that wide, centered, and the two outermost share the rest.
   - **Tip** (*Punta*): **Square** (*Recta*), **Chamfer** (*Biselada*) or **Round** (*Redondeada*) corners at the tip of each finger, to lead it in. **Tip size** (*Tamaño de punta*), for Chamfer and Round only, is the chamfer leg or the radius, in the plane of the inner wall.
   - **Depth** (*Profundidad*): how deep the fingers go across the bent wall from the inner face. **Automatic** (0) is the automatic step depth of a Stepped joint.
   - **Clearance** (*Holgura*): every pair of finger faces that meet once folded, the sides of the fingers included, opens by all of it, half on each side.
   - **Flip** (*Invertir*): the tube after the corner owns the first finger.

   The first Interlock starts with 3 even square fingers, an automatic depth and a clearance of 0.5 mm; the next ones start with the settings last kept with **OK**, also after restarting FreeCAD.
4. **OK** keeps the Interlock in one Undo step; **Cancel** leaves the document as it was.
5. To add Interlocks at more corners without running the command again, press **Apply and continue** (*Aplicar y seguir*), next to OK and Cancel, instead of OK: the Interlock is kept in its own Undo step and the panel stays open with the same settings, waiting for the inner walls of the next folded corner. **OK** then keeps the newer Interlock, or just closes the panel when none was made since; **Cancel** removes only the newer one. Apply and continue shows only while creating, not while editing an Interlock.

The Interlock is an object of its own, shown under the bar in the tree and labelled after its two tubes, for example `Interlock_Profile_Profile001`. Its settings are properties you can change in the property editor too: **Kind**, **Count**, **Finger Width**, **Tip**, **Tip Size**, **Depth**, **Clearance** and **Flip**, and the two tubes (**Piece A**, **Piece B**). Double-click it to edit it in the same panel, without picking: **OK** keeps the changes in one Undo step, **Cancel** puts the values back. Deleting the bar deletes its Interlocks. Documents saved before open with the same shapes.

What the panel refuses, saying it at the bottom with **OK** disabled:

- Faces that are not the inner walls of the two tubes at one folded corner. After the first inner wall it says "Click the inner wall of the other tube at that corner.". An outer or a side wall gives "Click the inner wall of Profile: its face on the inside of the folded corner."; two tubes that do not meet at a folded corner, the open corner of a closed frame (it does not fold), an object that is not a Folded Bar or faces on two bars are named with what to click instead. A corner that has an Interlock already says to double-click it to edit it. Nothing is created.
- Fingers that do not fit, naming the corner's two tubes: fewer than 2 ("The interlock of the corner between Profile and Profile001 needs at least 2 fingers."), fingers too wide for the tube, or not wider than the clearance ("The fingers of the corner between Profile and Profile001 do not fit: make them fewer or narrower."), a tip size over half the narrowest finger less the clearance ("The finger tips of the corner between Profile and Profile001 must be between 0 and 8 mm." for three even fingers on a 50 mm tube with a clearance of 0.5 mm), and a depth or an angle the Stepped joint refuses (the step depth messages of [Miter or stepped joint](#miter-or-stepped-joint)).

There is no dovetail: the corner closes by bending, so an undercut could not pass. Other kinds of interlock may come later, such as hooks, clips or a key across a miter.

#### Fingers at an End Miter corner

Two separate tubes that meet at a corner, each one cut by its own **End Miter** against the other (**Create Miter Ends**, Spanish *Crear ingletes*), can interlock with fingers at the inner vertex of the corner too, as at a folded corner: across the inner walls of the two tubes, from their outer face to the finger depth, the walls are split into fingers that belong to one tube and the other in turn. Below the fingers the corner stays cut by the two End Miters. Every cut is straight, square to the tube or to its inner wall, so any tube laser cuts it. The two tubes may be straight profiles, trimmed profiles or cutouts, at any angle, and either or both may be the free end of a Folded Bar.

1. Miter the corner first: **Create Miter Ends** with the two tubes, so each one has its End Miter against the other. Give both End Miters the same **Gap** (*Separación*).
2. Click **Interlock**.
3. Click the inner wall of each tube: its face on the inside of the corner. Faces selected before the command count too. After the first face the panel says "Click the inner wall of the other tube at the End Miter corner for fingers, or the other face of the T joint for tabs.". The Interlock is made at once; the **Corner** group (*Esquina*) names the two tubes in the order you clicked them, for example `Corner: TubeA → TubeB`.
4. The **Fingers** group (*Aletas*) has the same fields as at a folded corner, and each change shows on both tubes at once:
   - **Count** (*Cantidad*): the number of fingers, at least 2. The tube of the first face you clicked owns the first one.
   - **Finger width**, **Tip** and **Tip size**, **Clearance**: as at a folded corner.
   - **Depth** (*Profundidad*): how deep the fingers go across the inner walls, from their outer face. **Automatic** (0) is the automatic step depth of a Stepped joint. It goes from the thicker wall to just under half the shallower tube.
   - **Flip** (*Invertir*): the tube of the second face you clicked owns the first finger.

   Fingers at a folded corner and at an End Miter corner share their settings: the next one starts with the settings last kept with **OK** or **Apply and continue**.
5. **OK** keeps the Interlock in one Undo step; **Cancel** leaves the document as it was. **Apply and continue** (*Aplicar y seguir*) keeps it in its own Undo step and waits for the inner walls of the next corner, with the same settings.

With a **Gap** on the End Miters, the cut faces of the two tubes stay that far apart and the fingers cross the gap, half of it on each tube, so the two tubes still interlock. The **Clearance** of the fingers is a setting of its own: it opens every pair of finger faces that meet, as at a folded corner. At an oblique corner, as at a folded corner, the straight cuts leave a small notch at the inner vertex.

Two pieces make it real, one on top of each tube, as a cutout is: each one is labelled as the piece under it with `_Fg` added, with its own fingers and the other tube's fingers cut out of it. The Interlock, labelled after its two tubes, for example `Interlock_TubeA_TubeB`, shows under the `_Fg` piece of the first tube in the tree; no Folded Bar lists it. Its settings are properties of the Interlock: **Kind** (`Fingers`, read-only), **Count**, **Finger Width**, **Tip**, **Tip Size**, **Depth**, **Clearance**, **Flip**, the two tubes (**Piece A**, **Piece B**) and the two faces picked (**Face A**, **Face B**). Double-click the Interlock, or either `_Fg` piece, to edit it in the same panel. Changing an End Miter afterwards, its gap for example, recomputes both pieces. Deleting the Interlock deletes both pieces and gives the pieces under them back: whatever was built on them follows those. Undo brings everything back.

The BOM, the **Cut List** and the **Piece Table** give each tube its length up to the tips of its fingers, with the cut angles of its End Miter. At the usual angles, from 60 to 120 degrees, the outer point of the miter reaches farther than the finger tips, so the length is the one of the End Miter; only at a wide corner (150 degrees, for example) can the finger tips make the tube longer.

On a **Folded Bar**, click the bar itself: the face stands for the face of the tube under the click. The fingers go only on a free end of an open bar, its first or its last tube, against a straight tube or the free end of another bar. The bar folds with the fingers and the cuts, its **Unfolded Bar** carries them, and its developed length runs to the finger tips. At a folded corner of the bar, or at the open corner of a closed frame, the panel says so, for example "The End Miter corner between Profile001 and Profile is at a folded corner of FoldedBar: the fingers go on a free end of a Folded Bar.".

What the panel refuses, saying it at the bottom with **OK** disabled and nothing created, naming the two tubes:

- A missing End Miter, saying what makes it: "The fingers of the corner between TubeA and TubeB need an End Miter of TubeB against TubeA: make it with Miter Ends.", or, for two tubes whose ends meet at a corner without any End Miter, "The fingers of the corner between TubeA and TubeB need an End Miter of each tube against the other: make them with Miter Ends.".
- End Miters with different gaps: "The End Miters of TubeA and TubeB have different gaps: give them the same Gap.".
- Faces that are not the inner walls of the corner ("The faces of TubeA and TubeB are not the inner walls of an End Miter corner between them."), two faces of the same tube, a profile that is not a tube, or two tubes that are not the same size along the corner.
- A corner that has fingers already: "The corner between TubeA and TubeB already has fingers: Interlock_TubeA_TubeB."; double-click that Interlock to edit it.
- Fingers that do not fit: the Count, width and tip messages of a folded corner, a depth out of its range, from the thicker wall to just under half the shallower tube ("The finger depth of the corner between TubeA and TubeB must be between 2 and 24.9 mm." for 50 mm tubes with a 2 mm wall), fingers too deep for the angle ("... do not fit at this angle: make the depth smaller.") or too short to cross the gap ("... do not reach across the miter gap: make the gap smaller or the depth larger.").

#### Tabs at a T joint

At a **T joint** a tube, the **crossbar** (*travesaño*), ends against a face of another tube, the **rail** (*larguero*), usually cut against it with **Extend / Cut**. A **Tabs** Interlock makes the wall of the crossbar end in tabs that go through slots cut by the laser in the wall of the rail, so the crossbar sits in its place on the rail before it is welded. Both tubes must be **Square Hollow** or **Rectangular Hollow**; they may be straight profiles, trimmed profiles, cutouts or tubes of a Folded Bar. Every cut is straight and square to the wall it goes through, so any tube laser cuts it.

1. Click **Interlock**.
2. Click a wall of the crossbar, the one that carries the tabs, and the face of the rail it butts against, in either order; faces selected before the command count too. After the first face the panel says "Click the other face of the T joint: the face of the rail the crossbar butts against, or the wall of the crossbar that carries the tabs.". The Interlock is made at once; the **T joint** group (*Unión en T*) names the crossbar and the rail, for example `T joint: Crossbar → Rail`.
3. The **Tabs** group (*Lengüetas*) sets them; each change shows on the tubes at once:
   - **Count** (*Cantidad*): the number of tabs, at least 1, across the flat part of the crossbar wall (outside its rounded edges).
   - **Tab width** (*Ancho de lengüeta*): **Even** (*Uniforme*, 0) splits the flat part of the wall evenly into tabs and gaps of the same width (5 parts for 2 tabs); a value makes every tab that wide, with equal gaps between them and at both ends.
   - **Tip** (*Punta*): **Square** (*Recta*), **Chamfer** (*Biselada*) or **Round** (*Redondeada*) corners at the tip of each tab, to lead it into its slot. **Tip size** (*Tamaño de punta*), for Chamfer and Round only, is the chamfer leg or the radius, in the plane of the crossbar wall.
   - **Length** (*Longitud*): how far the tabs go across the rail wall, measured along the normal of the rail face from its outer face. **Automatic** (*Automático*, 0) is the rail wall thickness: the tabs end flush with the inside face of the rail. A larger value makes them stand out inside the rail, a smaller one keeps them inside its wall.
   - **Clearance** (*Holgura*): the gap around each tab in its slot, half on each side.

   The first Tabs Interlock starts with 2 even square tabs, an automatic length and no clearance; the next ones start with the settings last kept with **OK** or **Apply and continue** for Tabs, also after restarting FreeCAD. Fingers keep their own.
4. **OK** keeps the Interlock in one Undo step; **Cancel** leaves the document as it was. **Apply and continue** (*Aplicar y seguir*) keeps it in its own Undo step and waits for the two faces of the next one, with the same settings: for example the other wall of the same crossbar, or the next crossbar.

The joint may be at **any angle**: on an oblique crossbar the tabs follow its wall, and each slot is the footprint of its tab in the rail wall, along the normal of the rail face, so it is longer than at a square joint. As every cut stays square to its own wall, at an oblique joint the tab passes the inside face of the rail on one side by a little (the crossbar wall thickness times the cosine of the angle between the normals of the two walls: about 0.75 mm for a 1.5 mm wall at 60 degrees).

On a **Folded Bar**, click the bar itself: the face stands for the face of the tube under the click. The rail can be any tube of a bar, on a straight part; the crossbar can be a tube of a bar only at a free end of an open bar, its first or its last tube. At a folded corner or at the open corner of a closed frame the panel says so, for example "The T joint between Profile and Rail is at a folded corner of FoldedBar: the tabs go on a free end of a Folded Bar.". The bar folds with the tabs and the slots, and its **Unfolded Bar** carries them, its developed length up to the tab tips.

Two pieces make it real, each one on top of its tube, as a cutout is: the crossbar gets a piece labelled as the piece under it with `_Tb` added, with the tabs, and the rail a piece with `_Sl` added, with the slots. The Interlock, labelled after its two tubes, for example `Interlock_Crossbar_Rail`, shows under the `_Tb` piece in the tree. The BOM, the **Cut List** and the **Piece Table** give the crossbar its length up to the tips of its tabs: 2 mm more than the trimmed crossbar on a rail with a 2 mm wall and an automatic length. Its settings are properties of the Interlock: **Kind** (`Tabs`), **Count**, **Finger Width** (the tab width), **Tip**, **Tip Size**, **Length**, **Clearance**, the crossbar and the rail (**Piece A**, **Piece B**) and the two faces picked (**Crossbar Face**, **Rail Face**). Double-click the Interlock, or its `_Tb` or `_Sl` piece, to edit it in the same panel. Deleting the Interlock deletes both pieces and gives the pieces under them back: whatever was built on them follows those. Undo brings everything back.

What the panel refuses, saying it at the bottom with **OK** disabled and nothing created (the order you clicked is tried first, then the other way round):

- Faces that make no T joint, naming the tubes: a crossbar that does not end on the rail face, or ends farther from it than the rail wall is thick ("There is no T joint between Crossbar and Rail: Crossbar does not end on the face of Rail."), a crossbar along the rail face, a crossbar face that is not one of its walls, a face that is not flat, two faces of the same tube ("Both faces are on Crossbar: click a wall of the crossbar and the face of the rail it butts against.") or a profile that is not a tube.
- Tabs that do not fit: fewer than 1, too wide for the flat part of the wall ("The tabs of the T joint between Crossbar and Rail do not fit: make them fewer or narrower."), a tip size too large for them, slots that do not fall on the flat part of the rail face, or a negative length.
- Faces that have tabs already: "The T joint between Crossbar and Rail already has tabs on that face: Interlock_Crossbar_Rail."; double-click that Interlock to edit it.

### Developed length and K-factor

The length of the bar is its **developed length**: the straight lengths plus, for each folded corner, the bend allowance, angle × (r + K × t), where r is the inside radius of the corner (its outer radius less the wall thickness), t the wall thickness of the tube and K its K-factor. The outer size of the frame does not change: the fold rounds the outside of the corner inside the frame you drew.

The K-factor says where the neutral axis of the bent wall sits, the line that keeps its length while bending: from 0 (the inside face of the wall) to 1 (its outside face). A tight bend pushes it toward the inside face. With **Automatic** (the default), each corner takes it from the standard **DIN 6935**, by its inside radius and the wall thickness:

- K = 0.325 + 0.25 × log10(r / t) while r / t is less than 5;
- K = 0.5 from r / t = 5 on.

For example r / t = 1 gives 0.325, 2 gives 0.40, 3 gives 0.444, and 5 or more 0.5: an outer radius of 30 mm on a 1.5 mm tube (r = 28.5 mm, r / t = 19) bends with K = 0.5, an outer radius of 3 mm on the same tube (r = 1.5 mm, r / t = 1) with K = 0.325.

Your shop's tools and material may stretch the wall differently. To use your own value, type a K-factor above 0 up to 1 on the corner: it replaces the automatic one on that corner only. A test bend gives the right value: bend a piece of the same tube with the same radius, measure the length the bend took (the bend allowance) and take K = (bend allowance / angle − r) / t, with the angle in radians (1.571 for 90 degrees).

### Folded Corner objects

Each corner of a Folded Bar is a **Folded Corner** object of its own, shown under the bar in the tree after its tubes and labelled after its two tubes, for example `Corner_Profile_Profile001`. A closed frame also has one for its open corner, last, with **Open** set: it does not fold.

Its values are properties you can change in the property editor, or drive with an expression (a **VarSet**, a spreadsheet): **Outer Radius** and **K Factor** (0: automatic) under **Bend**, **Clearance**, **Key**, **Key Diameter** (0: the default one), **Joint** (`Miter` or `Stepped`), **Step Depth** (0: automatic) and **Step Flip** under **Notch**, and under **Corner** the two tubes meeting there (**Piece A**, **Piece B**) and **Open**. Changing one recomputes the bar. A corner is found by its two tubes, so its values and expressions stay with it when other corners are removed or the frame opens at another corner. Removing a corner in the panel deletes its object; deleting the bar deletes its corners.

### Edit the bar

Double-click the Folded Bar: the same panel opens with its corners and their values.

To extend an open bar, click in the 3D view a tube that meets its first or its last tube: it joins the bar at that end, before the first tube or after the last one, and the corners, the messages and the preview follow. A tube that meets both ends closes the frame, and the open corner is where it meets the first tube. The corners already there keep their Folded Corner objects, their values and their Interlocks; a new corner starts with the values last set in the panel. A click the bar cannot take adds nothing, and the bottom of the panel says why, without disabling **OK**:

- a tube that meets neither end: "Profile004 meets neither end of the bar.";
- a tube that another Folded Bar folds: "Profile004 is folded by FoldedBar001: a tube folds into one bar only.";
- another Folded Bar: "FoldedBar001 is another Folded Bar: a tube folds into one bar only.";
- any tube, when the bar is a closed frame: "FoldedBar is a closed frame: it takes no more tubes.".

**Remove** can still take off an end tube or open a closed frame at another corner. **OK** keeps the changes in one Undo step, or none when nothing changed; **Cancel** puts the bar, its corners and its Interlocks back, and a tube clicked into it shows again as it was. A cutout, drill hole, miter or trim made on one of its tubes after the bar shows folded into it at once (see [Tools on a Folded Bar](#tools-on-a-folded-bar)). Deleting the bar shows its tubes again.

### Tools on a Folded Bar

A Folded Bar hides its tubes and shows one solid, but the other tools work on it as on a tube: click the bar in the 3D view, with the tool's panel open or before starting it.

- **Create Miter Ends**, **Extend / Cut** and **Notch**, **Cutout / Hole** and **Drill Hole** take the tube of the bar under the point you click: the panel lists that tube, or its own face, and the cut is made on it, as a click on that tube would. A bar selected before the command gives the tube nearest the point where it was clicked. The **Cutout / Hole** and **Drill Hole** panels ask for "a planar face of a profile, a trimmed profile, a cutout or a folded bar".
- The whole bar, selected in the tree (no point on it) before the command or while the panel is open, stands in **Create Miter Ends**, **Extend / Cut** and **Notch** for the tubes at its two free ends, the ones a miter or a cut is made on: both are added as profiles. A closed frame has no free end: nothing is added, and the panel says "FoldedBar is closed: click its tubes to add them.". The target of **Extend / Cut** and **Notch** is a face of one tube, so the whole bar is refused there with "Click a face of the folded bar.".
- The tools that need a face or a point (**Cutout / Hole**, **Drill Hole**, the target face of **Extend / Cut**) need a click on a straight wall of the bar. A click on a bend adds nothing, and the panel says "Click a straight part of the folded bar.". The tools that take a whole tube (**Create Miter Ends**, the profiles to cut of **Extend / Cut** and **Notch**) take the tube nearest the click there.
- **Profile Pattern** repeats the whole bar, never one of its tubes: its copies are Links to the bar, and the BOM counts each copy as one more folded bar, with the bar's ID. Use **Count and pitch**: **Between faces** moves the piece by the offsets of its profile, which a bar has not, and the panel says so.
- A tube cannot be cut at a folded corner, where the bar bends and keeps both tubes: **Create Miter Ends**, **Extend / Cut** and **Notch** refuse it and name both tubes, for example "Profile001 cannot be cut at its folded corner with Profile002.". Cut the free ends of the bar, or the open corner of a closed frame.
- The bar updates itself: the miter, trim, cutout or hole shows folded into the bar at once, in the preview too, without a recompute, and the tube stays hidden. **Cancel**, or a preview dropped while the panel is open, leaves the bar as it was. The cut is carried to the Unfolded Bar too.
- The bar keeps the tubes it is made from: deleting a miter, trim, cutout or hole made on one of its tubes, or undoing it, also after a recompute of the document, folds that tube again without the cut; the tube stays in the bar. Deleting a tube itself takes it out of the bar. Bars saved by older versions do it too once the document is opened, with the same shape.

### Unfold and export

Select the Folded Bar and click **Unfold Bar**. It creates the Unfolded Bar: one straight solid with every cut (the V notches with their keys and reliefs, or their steps, the holes and cutouts of the tubes and the end miters, or the stepped ends of a Stepped open corner), at the document origin, from X = 0 along X, starting at the open corner (or the free end) of the first tube. It follows the Folded Bar when you change it.

The Unfolded Bar is labelled after its Folded Bar: `Frame_Unfolded` for a bar labelled `Frame`. Renaming the Folded Bar renames it too (`Frame2` gives `Frame2_Unfolded`), unless you renamed the Unfolded Bar yourself: then it keeps your name.

To send it to the tube laser, select the Unfolded Bar and use FreeCAD's **File > Export**, choosing STEP, IGES or BREP (or another format your CAM reads). MaxProFrame does not write a machine format of its own.

### BOM, cut list and IDs

The BOM and the Cut List count a Folded Bar as one piece of its developed length, with its family, size and material, and no cutting angles: its notches are laser cuts. The tubes folded into it and its Unfolded Bar are not counted again. **Populate IDs** gives it one ID, and **Reset IDs** clears it; both take a Folded Bar selected directly. Two bars are the same piece when one can be moved or turned onto the other: the left-hand and the right-hand bar, or two with their holes in other places, have their own ID and row, unless they are the same bar turned over.

When a tube of the bar is bent, the length includes its bends, and the lists show them under **Bends**, from the start of the bar: radius and angle, as for a bent piece. The folds are not listed. Two of these bars share an ID or a row only when one is the other moved or turned: bars bent differently, or left and right hand, are kept apart.

When the developed length is longer than the **Stock Length** of the cut list (set in the **Create BOM** panel, 6000 mm by default), the Report view warns at each recompute of the bar and when the BOM is made, for example "FoldedBar: its developed length (6120.0 mm) is longer than the stock length of the cut list (6000.0 mm)." Use longer stock, or split the frame into two bars.


## Expressions in panel fields

The number fields of the panels that edit one object take FreeCAD expressions, as in the Part Design panels: click the **Fx** icon at the right of the field, or type `=`, and enter a formula such as `VarSet.HoleDiameter`, `Spreadsheet.Pitch * 2` or `20 mm + 5 mm`. The field then shows the value of the expression and the object keeps the expression, so changing the VarSet or the spreadsheet updates the object.

- **Drill Hole**: every field (**Offset along**, **Offset across**, **Diameter**, the **Holes per side** and **Pitch** of each **Pattern** row, **Depth**). When creating a drill hole the **Fx** icon appears once a face and a point are picked and the preview exists; an expression stays when you pick another face or point.
- **Cutout / Hole**: **Depth**, and the **Cutouts per side** and **Pitch** of each **Pattern** row.
- **Profile Pattern**: **Copies** (or **Pieces**) and **Pitch**. When creating, the **Fx** icon appears once the preview exists.
- **Folded Bar**: **Outer radius**, **Clearance**, **Key diameter**, **K-factor** and **Step depth**, with one corner selected in the list; the expression goes on that corner's Folded Corner object. When creating, the **Fx** icon appears once the preview exists. With several corners selected the fields are plain.
- **Extend / Cut** and **Notch**: **Gap**, while editing (double-click the trim). When creating, one trim is made for each profile, so the Gap is a plain field there.
- **Edit Profile**: the section sizes, **Length**, the weight, the price, the offsets and, for a bent piece, the **K-factor**. Choosing another material, family or size fills the section sizes from the catalog again and removes their expressions; the expressions of the other fields stay. The rotation is a list and takes no expression in the panel.

**OK** keeps the expressions with the other values in one Undo step; **Cancel** removes the expressions set in the panel, even with Undo turned off. An expression set before, from the property editor, is shown and kept unless you change or clear it in the panel. The panels that make several objects at once (**Create Profile**, **End Miter**, and **Extend / Cut** and **Notch** while creating) and the **BOM** and **Populate IDs** options have plain fields: set an expression on the created objects from the property editor.

## Units

MaxProFrame shows and takes lengths in the units you chose in FreeCAD (**Edit > Preferences > General > Units**, or the **Unit System** property of the document, which wins while that document is active). Everything is stored in millimeters: changing the units never changes your model, and a length you do not touch in a panel stays exactly as it was.

- **Panel fields**: with inches, feet, centimeters or meters a number alone is in that unit, and you can also write another one: `2 in`, `1' 6"` or `12 mm`. A whole number with a fraction is written `1" + 1/2"`: FreeCAD does not read `1 1/2 in`. In the systems that show millimeters the fields are in mm only.
- **BOM, Cut List and Piece Table**: the titles name the unit, for example `Length (in)` and `ApproxWeight (lb)`. With feet and inches or fractions the lists use decimal inches, so that a column can be added up and sorted. A list keeps the units it was made with: make it again after changing them.
- **Profile Library Manager**: sizes and weights are shown and typed in your units (`Height [in]`, `Weight [lb/ft]`); the library file keeps mm and kg/m, so it can be shared with anyone.
- **Always in mm**: error messages and most warnings, the snap while drawing lines by dragging, names of catalog sizes, the face sizes next to the cut angles (`45.0 <80`), and Python scripts.

Choose the units before opening a panel or the library: one that is open keeps the units it was opened with.

### Profiles of the USA

The library **Metal US** has the sizes sold in the USA, named in inches: `2x2x1/8` or `2x2x11ga` in **Square Tube**, `4x2x1/4` in **Rectangular Tube**, `1-1/2x14ga` in **Round Tube**, `1-1/2 STD` in **Steel Pipe**, `2x2x1/4` in **Equal Angle** and **Unequal Angle**, `S4x7.7` in **S Beam** and `C4x5.4` in **C Channel**. Choose it in **Library** of Create Profiles. You can use it with any units.

- Fractions and `STD`, `XS`, `XXS` are nominal walls; the gauges are 16ga = 0.065 in, 14ga = 0.083 in, 12ga = 0.109 in and 11ga = 0.120 in. Square and rectangular tubes go up to 12 in.
- Weights are the published ones, or for tubes in gauges those of the section with an outer corner radius of twice the wall.
- S beams and C channels are drawn with the flange slope of IPN and UPN, less than the 1:6 of the real ones: their height, width, thicknesses and weight are right, the inside of the flange is not exact.
- To add or remove sizes, duplicate the library in the Profile Library Manager.

## Decimal separator in number fields

The number fields take the decimal separator of the FreeCAD language: a comma in Spanish (`0,2 mm`). There, the period is the thousands separator, so typing `0.2` in a field gives **2 mm**, not 0.2 mm. To type decimals with the period of the numeric keypad, turn on **Edit > Preferences > General > Substitute decimal separator**: FreeCAD then types the decimal separator of the language when you press the keypad period, in every field (MaxProFrame's and FreeCAD's). It does not change the period of the main keyboard, nor the Python console and the macro editor, where a period is always a period.

The lengths MaxProFrame writes in its panels take the same separator: the corner list and the **Tube** line of the Folded Bar panel (`holgura 0,5 mm` in Spanish), the gap and the pitch of **Profile Pattern** and the overlap warnings of **Drill Hole**.


## Add Other elements to your design

Often, when building metallic frames, you will need to add laser-cut parts, or welded nut to your design.

It is addressed in MaxProFrame with the "Attached Link" command.
Mainly it is a "App::Link" object, with an "Attachment" property.

The workflow is the following. 

You have a Part container with your Skeleton Skecths, and your profiles.
Create an object outside the Part, or in another part. (via Part, PartDesign, SheetMetal, whatever)

This is the reference object, that you can send to manufacturer, make nice 2D TechDraw, etc.

Add an object to yout design:
- Select the object in the Tree View
- Click on the "Attached Link" command in the MaxProFrame Part Primitives toolbar.
- It will open the AttachementEditor Task (the same as FreeCAD internal attachement). With several objects selected you get one Link for each, without the editor: attach each one later, with its Attachment property.
- You can then attach your Linked Part to what you want, via Vertexes and Edges of your base sketch.
- Validate the Task
- Then you got a Link to your part that is physically linked to your design.
- Manually move the Link into the Part Container (should be handled automatically)
- et voila ! You've added a Custom part into your design !

If you change the part (the original one) it will update the links automatically 
You can add several links of the same part.

You can add a "Price" property that will be added into the BOM

## Naming/Referencing your Profiles/Links.

When building bigger (> 20 Profiles) designs, it is handy to get ID of the Profiles.

It is addressed as well.

Profiles and MaxProFrame Links, when created, have an "ID" property, that is empty when the element is inserted.

You can use Populate ID and Reset ID to fill them automatically, regarding your selection and the existing design

Workflow:
- Select Profiles, Links, or Part Container/Fusion/Group.
- Click on "Populate IDs" command in the MaxProFrame Output toolbar (or **MaxProFrame > Output** in the menu).
- The Populate ID Task opens, configure it the way you want:
    - Allow Duplicating IDs : Don't check for existing IDs inside the document

    - Keep existing IDs : pieces that already have an ID keep it; only the pieces without one are numbered (their IDs are reserved)

    - Group profiles ID if identical : identical pieces share one ID. Two profiles are identical when they have the same material, family (or custom profile) and size, and their finished solids, with every cut, miter, hole and cutout, are the same shape wherever they are in the assembly: a bar moved, rotated or turned end for end is the same piece; the same bar with a hole somewhere else is another piece. A straight piece and its mirror image (the left-hand and the right-hand version of one piece) count as identical: give them different IDs by hand if you need to tell them apart. Bent profiles are identical when their bends are, as in the BOM (see About Bends below), and there the mirror image is another piece, with its own ID, also when only its holes and cutouts are mirrored, unless it is the same piece turned over. Links are identical when they link the same object at the same price.

    - Include Part count in PID : with Group profiles ID if identical, adds the number of pieces to the ID, for example "3 x4". It counts every piece of the document left with that ID, selected or not: a piece outside the selection that already has the ID gets the new count too (only its " x4" changes, never its ID).

    - IDs numbering type : "All Numbers" / "All Letters" / "Number for profiles, letters for Links", "Letters for profiles, Number for links"

    - IDs numbering scheme : 
        - Fill when available (inside selection): number the selection again from 1 (or A), ignoring the IDs of the rest of the document
        - Fill when available (whole document)
        - Start at current document numbering
        - Start at specific number/letter

    - First Number ID: 1 or more
    - First Letter ID: letters A to Z only. OK refuses an empty letter when the scheme starts at a specific letter.

    - Profiles Prefix / Links Prefix: text put before every ID, for example "P-" gives P-1, P-2 and "L-" gives L-A (empty: no prefix). Spaces around it are removed, and it is remembered for the next time. Gaps, the last ID of the document and the kept IDs are looked for among the IDs that carry the same prefix only: with "P-", the IDs P-1 and P-3 give P-2 (or P-4 to continue) and an ID 7 is ignored; with no prefix, an ID P-3 is ignored. With "All Numbers" or "All Letters", profiles and links with the same prefix share one sequence; with different prefixes each kind has its own (P-1 and L-1). The count goes after the prefixed ID: "P-1 x3". OK refuses a prefix that ends in a letter when its IDs use letters, or in a digit when they use numbers, since "P" + "A" or "1" + "2" could not be told apart from another ID. It also refuses a prefix that ends in " x" when its IDs use numbers, since "P x" + "3" reads back as P with a count of 3 ("P X" is accepted: the count is lowercase).


Validate, and voila !

You can also reset the IDs of the selected pieces with the "Reset IDs" Command: select profiles, links, groups or parts. It first asks for confirmation and tells how many IDs it will clear (a trim or cutout and the profile it is made from count as two, since the trim takes its ID from the profile). After you accept, the status bar shows the count and the Report view lists each piece with the ID it had. Undo (Ctrl+Z) restores them. A selection with no IDs is left as it is, with a message.

## Create Balloons inside TechDraw

Balloons mark each piece of a TechDraw drawing with its ID, the same ID the BOM and the Cut List show, so a piece on the drawing can be found in the lists.

Workflow:
- Number the pieces with "Populate IDs": a piece without ID gets no balloon.
- Create a TechDraw Page and insert a View with Profiles, Links, or Part containers of Profiles and Links. A view of a projection group or a standalone view both work.
- Select the View and click on the "Create Balloons" Command (`M, O`) in the MaxProFrame Output toolbar. Or click the Command first: the status bar asks for a View; click one (any of its edges) on the page. A detail view gets no balloons: the status bar says so and waits for another View. Esc, clicking the Command again or selecting something outside TechDraw cancels.

Each piece of the View gets a balloon with its ID, the arrow on the center of the piece and the bubble 20 mm away on the paper, at any view scale. Move the bubbles where you want them. Pieces that already have a balloon in that View are skipped, so after adding pieces, running it again marks only the new ones. To mark only some pieces, select them with the View, or before clicking the Command and then the View.

The status bar tells how many balloons were created, how many pieces already had one, and how many have no ID; those are named in the Report view.

If you change the design, launch the "Refresh Balloons" Command on selected balloons, on a selected View (all its balloons), or click the Command and then a View: the arrows follow the pieces and the texts their current IDs; the bubbles stay where you put them. A balloon whose piece was deleted is left as it is and counted in the status bar.

## Piece Table inside TechDraw

The "Piece Table" Command puts on the page a table of the pieces shown in one or more TechDraw Views, with the numbers of their balloons:

| ID | Piece | Quantity | Length | CutAngle1 | CutAngle2 |
|----|-------|----------|--------|-----------|-----------|
| 1 | TC80x40x1.5 | 2 | 1442.0 | 45.0 <80 | 0.0 |

Workflow:
- Number the pieces with "Populate IDs": a piece without ID gets no row.
- Select one or more Views and click on the "Piece Table" Command in the MaxProFrame Output toolbar (or **MaxProFrame > Output** in the menu). Or click the Command first, then a View on the page. A detail view gets no table: the status bar says so and waits for another View. Esc, clicking the Command again or selecting something outside TechDraw cancels.

The table lists only the pieces of the selected Views, one row per ID, with how many pieces have that ID: the same numbers as the balloons. A piece shown in several of the Views counts once. Piece is the name of the profile only (`TC80x40x1.5`, not `Profile_TC80x40x1.5_001_Tr`). Length is the longest side of the piece, as in the BOM (see About Length below). The cut angles are written as in the BOM, with the face each one is seen on: `45.0 <80`, or `45.0 <80 + 10.0 <40` for a compound cut. When a piece is bent, a last column gives its **Bends** (see About Bends below). Lengths and angles take the decimal separator of the FreeCAD language (`45,0 <80` in Spanish).

The table is a spreadsheet (Spreadsheet workbench) shown on the page of the first selected View; move it on the page where you want it. The status bar tells how many rows and pieces it lists and how many pieces have no ID; those are named in the Report view. If no piece has an ID, no table is made.

If you change the design, run the Command again on the same Views: their table is refreshed, where you put it, instead of adding another. One Undo (Ctrl+Z) removes a new table, or brings back the previous contents of a refreshed one. What you added beside or below the table in its spreadsheet stays. If you changed the table itself, its sheet stays as it is and the page shows a new one, by the same rule as a BOM made again (see [BOM Tool](#bom-tool)).

## A project saved without MaxProFrame

If FreeCAD opens without MaxProFrame, for example after an update that failed, do not save your projects: close them,
install MaxProFrame again and open them.

If you saved one, its pieces keep their shape but no longer follow your changes. Open it with the MaxProFrame workbench
active, or activate the workbench: it repairs the pieces and tells you how many. Recompute the project, check it and save it
to keep the repair: what you changed while MaxProFrame was missing is only followed then. FreeCAD may show pieces you had hidden. A piece named as not repaired is left as it was: make it again.

## BOM Tool

Another fancy tool is the BOM tool.

You've spend several hours (days ?) to make a nice design, you still have to write the BOM/CutList. That is slow, and error prone.

Just use the BOM tool ! Select the Part Container/Profiles/Links to be taken into account and click on the "Create BOM" Command

It will create a BOM SpreadSheet, and a CutList SpreadSheet.

The BOM contains the Profiles, with their Cut angles, Quantity, Length, Material, ID, Price, Weigth.
It also can contains all the Links, ie the LaserCut Parts for instance.

If selected, you can also create a CutList, **sorted to optimize your work** at the saw.
- Add Kerf and Stock Length. If a piece, plus the kerf, is longer than the stock, the panel names it and makes no list: change the Stock Length and press OK again.
- Identical pieces of one stock bar (same ID, length, angles, ends and bends) take one row, with their Quantity, also when one is turned end for end. Pieces of different bars are never added together, and pieces without ID keep one row each.
- Stock bars of one material cut alike (the same rows, in any order) take one block: its title ends with the number of bars (`×2 bars`) and the Stock column lists their indexes (`0, 2`). Cut the block that many times. The Stock statistics still count every bar.

About Length (the Length property of a piece, in the BOM, the CutList, its stock bars and the Piece Table):
- The length is the longest side of the finished piece along its axis, the one you measure with the tape to cut it: its longest straight edge parallel to the axis, not the tip-to-tip extent.
- Square ends, or cuts converging (`\_/`): the long side runs tip to tip, nothing changes.
- A parallelogram (`/_/`) of 12°/12° on a 40x40 tube: both sides are 40 × tan 12° = 8.5 mm shorter than tip to tip, and the length is that of a side.
- A round tube or bar has no straight side along its axis: its length stays tip to tip.

About Bends (bent pieces, in the BOM, the CutList and the Piece Table):
- A list with a bent piece has one more column at its end, **Bends** (Spanish *Curvas*): the radius on the neutral axis, in the unit of the list, and the angle, in degrees, of each bend, in order from end A of the piece. A list without bent pieces does not have the column. When you update an existing list it is replaced with its bends, or a new sheet is made, by the rule below for every list.
- A bent piece is cut straight at its Length, the developed length on the same axis with its [K-factor](#the-k-factor-of-your-bender), and bent afterwards: it takes that length of the stock bar. Its bevels, miters and Extend / Cuts are cut on that straight bar: its Length is then the longest side of the bar, and CutAngle1, CutAngle2 and Ends are those of the bar, as About Length and About CutAngle say. Its weight and price are those of the developed length. An end takes a bevel, a miter or an Extend / Cut when it finishes in a straight run at least as long as the cut (`OffsetA`/`OffsetB` count in it): on a bend, or on a shorter straight, the profile is in error and asks for a longer one. The two ends of a closed piece meet at its joint and take none.

| Piece | Length | CutAngle1 | CutAngle2 | Bends |
|-------|--------|-----------|-----------|-------|
| straight | 500.0 | 0.0 | 0.0 | |
| one arc | 785.4 | 0.0 | 0.0 | R500.0 90.0° |
| two bends | 864.2 | 0.0 | 0.0 | R100.0 90.0° / R200.0 45.0° |

- Bent pieces are the same piece when their section, straight lengths, radii and angles are the same, and so are the planes of their bends and the way the section sits in them: a U and an S of the same bends are two pieces, and so is an 80x40 tube bent the flat way and the hard way. They are the same when every length, in mm, is within 0.05 mm (each straight, each radius, the developed length of each bend and that of the piece), every angle within 0.05°, and the outline of the section, as it sits in the bend, within 0.05 mm, and so are the cuts of its ends: on a large radius, a few hundredths of a degree are millimeters to cut, and another piece. An arc drawn as several edges is one bend, written once. A piece moved, rotated or turned end for end is the same piece; its mirror image is not, unless it is the same piece turned over, as with a tube bent in one plane. The left-hand and the right-hand version of a tube bent in two planes are two rows with two IDs, and so are, in general, those of an angle section.
- The straight lengths between the bends and the planes of the bends are not in the column: two rows can show the same Length and Bends and be different pieces.
- A cutout or a drill hole on a bent profile is that bent piece. For their IDs, what the cuts take off is compared by itself, however long the bar: its volume, its place, within 0.05 mm, and how it sits there. So is an End Miter or an Extend / Cut of it, whose cuts count as bevels do: a bevel, a miter and a trim that leave the same piece are the same piece.

About Angles (CutAngle1 / CutAngle2, in the BOM and the CutList):
- Each angle is read on the finished piece (bevels, End Miter, Extend / Cut, cutouts, inside a Part too), so a Profile and a TrimmedProfile are written the same way.
- `45.0 <80`: the 45° are seen on the 80 mm faces of the profile, the cut runs across the 80. On a 80x40 tube, `45.0 <40` is the other way round.
- `0.0`: square end.
- In the BOM, CutAngle1 is the start of the profile (the Bevel A side), CutAngle2 its end. In the CutList, the larger angle comes first, whatever end it is on; an angle without number (`@ P`, `?`) comes last.
- `45.0 <80 + 10.0 <40`: compound cut, the angle seen on each face.
- Round Bar and Pipe have one angle, without face.
- A piece with an end that is not one flat cut (a Notch, a cutout reaching the end), or a piece not made from a profile, keeps the old marks on both ends and no Ends symbol: angle prefixed with "@", "P" for a Perfect Cut (Notch), "*" for angles rotated 90°, "?" when the angle can't be computed.

The Ends column tells how both ends sit:
- `\_/`: both ends tilted on the same face in opposite directions (trapezoid, a frame miter).
- `/_/`: both ends tilted on the same face the same way (parallelogram).
- `|_/`: one end square, the other tilted on one face.
- Empty: both ends square, or tilted on different faces, or compound.

Both sheets end with a Legend of these marks.

A piece in error (its recompute failed) is still listed, with the length, the cuts and the bends of its last valid recompute, or 0; the Report view names it and says why. So is a piece that was never recomputed, one whose path (or an edge of it) or custom section was deleted, a cutout or trim whose base was, a trim without what it is trimmed to, a trim whose target is in error (it is not recomputed, so its length may be an old one), a cutout without its sketch, and a Folded Bar when one of its tubes is in error; the Piece Table and Populate IDs name it too, and it gets an ID and a row of its own. Each list names it once, also when a Profile Pattern copies it. Correct it and make the lists again.

A link whose object was deleted, or whose file is not found, does not stop the lists: the Report view names it, and with **Include Links** it is listed, without a Part/Type. So are the copies of a Profile Pattern whose piece was deleted: they are no longer counted as pieces.

The column titles, the section titles, the stock bar titles ("used", "left", "×2 bars"), the "Yes" of Drill/Cutout and the Legend of both sheets follow the FreeCAD language (Spanish is available); the marks and IDs are the same in every language.

The numbers written in a text, the stock bar titles and the angles, take the decimal separator of the FreeCAD language: `used = 1442.0` and `45.0 <80` in English, `usado = 1442,0` and `45,0 <80` in Spanish. Lengths, weights, prices and the Stock statistics stay numbers, shown the way the spreadsheet shows numbers.

To make both lists again after a change of the design, select the BOM sheet first, then the CutList sheet, then the pieces, and click on "Create BOM". The new list takes the place of the whole old one, legend and statistics included. Your notes, formulas and formats beside and below it stay, and so do the format, alias and width you gave to its cells.

A sheet where something of yours could be lost is left exactly as it is, and the list goes to a new sheet. The Report view names both sheets and says why:
- You changed, emptied, moved or sorted cells of the list, or inserted or removed rows or columns in it.
- You wrote where the new list goes, for example below a list that grows, or in one of its blank cells.
- Cells of the old or the new list are merged, or bound to other cells.
- The sheet has cells but no record of a list: it is yours, or an earlier version of MaxProFrame made it.

The BOM and the CutList decide apart: one can be replaced and the other go to a new sheet. To move your notes to the new sheet, copy them; from then on, select the new sheet to make the list again.

Check your BOM for error !
